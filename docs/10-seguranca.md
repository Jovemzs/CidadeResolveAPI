# 10. Segurança e privacidade

> Regra deste documento: **nunca dizer "está seguro"**. Para cada controle, a tabela diz como ele funciona, que ameaça reduz, como foi testado e o que continua como risco. O formato segue o `SECURITY.md` da Sentinela (CardonHUB).

O CidadeResolve guarda dados de cidadãos (CPF, celular, endereço, foto do rosto) e fotos de lugares onde moram. Um vazamento expõe pessoas reais; uma fraude de contagem desacredita o termômetro, que é o que o sistema tem de mais valioso.

## Ativos, atores e fronteiras

| Ativo | Por que vale |
|---|---|
| CPF, celular, endereço e foto de perfil | Dados pessoais (LGPD); permitem identificar e localizar a pessoa |
| Fotos dos reportes | Mostram a rua e às vezes a casa de quem reportou |
| Contagem de reportes (termômetro) | É o argumento do bairro diante da prefeitura; se puder ser inflada, perde o valor |
| Conta do gestor | Muda status, edita e apaga problemas, vê os reportes com fotos |
| `JWT_SECRET`, `CPF_PEPPER`, `CPF_CHAVE` | Com eles se forja token, se testa CPF contra a base ou se decifra CPF |

Atores: visitante (sem login) · cidadão sem celular verificado · cidadão verificado · gestor · alguém com a base de dados copiada.

Fronteiras: navegador → API (HTTPS no Render) · API → PostgreSQL · API → disco de uploads · navegador → ViaCEP, OpenStreetMap e unpkg (Leaflet).

## Controles e como foram testados

Os testes citados estão em `tests/` e rodam com `pytest` contra um PostgreSQL isolado (`cidaderesolve_test`).

### Identidade e contas

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Senha com bcrypt | Só o hash é gravado | Base copiada revela senhas | `test_login_valido_devolve_token_utilizavel` | Senha fraca escolhida pela pessoa (mínimo de 8 caracteres, sem checagem contra listas de senhas vazadas) |
| Resposta única no login | Mesmo 401 para e-mail inexistente e senha errada; o e-mail inexistente também passa por um bcrypt (hash falso), para a demora não denunciar a conta | Descobrir quem tem conta | `test_login_senha_errada`, `test_login_usuario_inexistente`, `test_email_inexistente_nao_e_bloqueado_nem_revelado` | O cadastro responde 409 para e-mail, CPF ou celular já usados, o que permite testar se um dado está cadastrado |
| CPF só como hash + cifra | `cpf_hash` = HMAC-SHA256 com `CPF_PEPPER` (para unicidade); `cpf_cifrado` = Fernet com chave derivada de `CPF_CHAVE` (para mostrar mascarado). Nunca em texto puro | Base copiada revela CPFs | `test_cpf_nunca_e_guardado_em_texto_puro` (procura o CPF em todas as colunas) | Quem obtiver o pepper testa os ~10⁹ CPFs possíveis em pouco tempo; quem obtiver a chave decifra todos. Os dois ficam só em variáveis de ambiente, sem rotação |
| CPF mascarado | Respostas mostram `***.456.789-**` | Exposição em telas e logs do cliente | `test_registro_cria_cidadao_sem_expor_cpf` | O gestor vê a parte central do CPF |
| Validação do CPF | Dígitos verificadores; sequências repetidas recusadas | Cadastro com número inventado | `test_cpf_invalido` | **Não prova titularidade.** Um CPF válido de outra pessoa é aceito. Sem consulta à Receita ou gov.br |
| CPF e celular únicos | Restrições `uq_usuario_cpf_hash` e `uq_usuario_telefone` no banco; celular normalizado para E.164 antes de comparar | Uma pessoa com várias contas | `test_cpf_repetido`, `test_telefone_repetido_em_outro_formato` | Quem tem vários chips e CPFs de terceiros ainda cria várias contas |
| Celular verificado por código | Código de 6 dígitos com `secrets`, guardado só como HMAC; vale 10 min, 5 tentativas, uso único, 1 reenvio por minuto | Conta com celular de outra pessoa; adivinhar o código | `test_fluxo_de_verificacao`, `test_codigo_guardado_so_como_hash`, `test_codigo_errado_conta_tentativas_e_bloqueia`, `test_codigo_expirado`, `test_codigo_de_uso_unico`, `test_reenvio_no_maximo_um_por_minuto` | **O SMS é simulado**: o código vai para o log. Depois de esgotar as tentativas a pessoa pode pedir outro código, então são 5 chances por minuto (1 em 200 mil por rodada) |
| `codigo_dev` só em dev | O código volta na resposta só com `AMBIENTE=dev`; o padrão da variável é `producao` (*fail secure*) | Código vazando em produção | `test_codigo_dev_nao_aparece_em_producao` | Um deploy com `AMBIENTE=dev` por engano expõe o código. O `render.yaml` fixa `producao` |
| Bloqueio de conta | 5 falhas seguidas bloqueiam a conta por 15 minutos (429 `CONTA_BLOQUEADA`, mesmo com a senha certa); acerto zera a contagem; a linha do usuário é travada para contar falhas simultâneas | Adivinhar a senha de uma conta | `test_cinco_falhas_bloqueiam_a_conta`, `test_bloqueio_expira`, `test_login_certo_zera_as_falhas` | Quem sabe o e-mail de alguém pode bloquear a conta dessa pessoa de propósito (negação de serviço dirigida); a resposta 429 confirma que o e-mail existe |
| Limite de requisições | Janela deslizante em memória, por IP e por usuário: login 10/min por IP; cadastro 10 a cada 10 min por IP; envio de código 20 a cada 10 min por IP e 5/hora por usuário; confirmação 30 a cada 10 min por IP; criar problema ou reportar 30/hora por usuário e 60 a cada 10 min por IP. Excesso → 429 `MUITAS_TENTATIVAS` com `tentar_novamente_em_segundos` | Força bruta em volume, cadastro em massa, abuso do SMS, inundação de reportes | `test_limitador_janela_deslizante`, `test_login_limitado_por_ip`, `test_registro_limitado_por_ip`, `test_envio_de_codigo_limitado_por_usuario`, `test_criacao_de_reportes_limitada_por_usuario` | Fica na memória de um processo: reiniciar zera, e várias instâncias contariam separado (precisaria de Redis). Quem troca de IP (rede móvel, VPN) contorna o limite por IP; o por usuário continua valendo |
| Papel fixo no cadastro | O cadastro público sempre cria `CIDADAO`, mesmo que o corpo mande `papel` | Virar gestor pelo cadastro | `test_registro_ignora_papel_enviado` | — |
| Aceite dos termos | Obrigatório e com data gravada | Uso de dados sem informar a pessoa | `test_aceite_dos_termos_e_obrigatorio` | Os termos são de protótipo, sem revisão jurídica |

### Autorização e privacidade das respostas

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Token JWT | HS256 com algoritmo fixo; carrega `sub`, `papel`, `iat`, `exp` e `jti`; `exp`, `iat` e `sub` são obrigatórios. A autorização relê o papel no banco, não confia no do token | Token forjado, `alg=none`, token sem validade | `test_rota_protegida_sem_token`, `test_rota_protegida_com_token_invalido`, `test_token_tem_iat_jti_papel_e_exp`, `test_token_sem_claims_obrigatorias_e_recusado`, `test_token_alg_none_e_recusado`, `test_token_expirado_e_recusado` | Sem revogação: o `jti` existe, mas não há lista de tokens revogados; um token roubado vale até expirar (60 min). Fica no `localStorage`, alcançável por XSS |
| Só cidadão verificado reporta; gestor não reporta | `exigir_cidadao_verificado` no serviço | Contas descartáveis inflando o termômetro; gestor manipulando a contagem | `test_reportar_exige_telefone_verificado`, `test_criar_exige_telefone_verificado`, `test_gestor_nao_reporta` | — |
| Um reporte por pessoa por problema | `UNIQUE (ocorrencia_id, usuario_id)` + trava `FOR SHARE` no problema; `IntegrityError` vira 409 | Contar duas vezes, inclusive com envios simultâneos | `test_reporte_duplicado`, `test_reportes_simultaneos_da_mesma_pessoa_contam_uma_vez` (8 threads) | — |
| Anti-trapaça na criação | Criar problema a até 50 m de outro que a pessoa já reportou devolve 409 `REPORTE_DUPLICADO`; a linha do usuário é travada | Abrir "outro" problema no mesmo lugar para contar de novo | `test_anti_trapaca_nao_cria_problema_colado_ao_seu`, `test_anti_trapaca_vale_para_problema_onde_voce_so_reportou` | A 51 m ou em outra categoria a pessoa consegue abrir um problema paralelo |
| Respostas públicas sem dados pessoais | Esquemas públicos não têm campo de nome, e-mail, CPF, celular, endereço ou foto; histórico mostra "Cidadão" ou "Equipe de gestão" | Exposição de quem reclamou | `test_respostas_publicas_sem_dados_pessoais` | O endereço **do problema** é público e pode ser a porta de quem reportou |
| Dono na consulta (IDOR → 404) | Reporte, foto e arquivo de outra pessoa são buscados já filtrando pelo dono; não achar devolve 404 | Ler ou alterar dado alheio trocando o id; descobrir quais ids existem | `test_cidadao_b_nao_acessa_nada_de_a`, `test_foto_de_perfil_so_pelo_dono` | — |
| Mesclagem sem dupla contagem | `POST /ocorrencias/{id}/mesclar` move os reportes da origem; quem reportou os dois fica só com o reporte do destino. Os dois problemas são travados em ordem de id | Gestor juntar duplicatas e inflar (ou perder) a contagem; *deadlock* em mesclagens cruzadas | `test_mesclar_move_reportes_e_exclui_a_origem`, `test_mesclar_quem_reportou_os_dois_conta_uma_vez` | O reporte descartado e as fotos dele são apagados (fica só o registro na auditoria) |
| Trilha de auditoria | Tabela `auditoria` só recebe inserções: `LOGIN`, `LOGIN_FALHOU`, `CONTA_BLOQUEADA`, `STATUS_ALTERADO`, `PROBLEMA_ALTERADO` (com antes e depois), `PROBLEMA_EXCLUIDO`, `PROBLEMA_MESCLADO`, com usuário e IP. Gravada na mesma transação da ação. Nunca guarda senha, token, CPF ou código | Ação do gestor sem rastro; ataque de senha sem registro | `test_auditoria_registra_login_sem_senha`, `test_auditoria_registra_bloqueio`, `test_acoes_do_gestor_ficam_na_auditoria`, `test_auditoria_so_para_gestor` | Quem tem acesso ao banco pode apagar registros (não há assinatura nem cópia externa). Gestão de categorias não é auditada |
| Rotas de gestor | `exigir_gestor` no serviço; cidadão recebe 403 | Escalonamento vertical | `test_so_gestor_muda_status`, `test_reportes_do_problema_so_para_gestor`, `test_cidadao_nao_altera_nem_exclui_problema` | A conta do gestor não tem 2FA |
| Minimização na visão do gestor | Autor como "Ana S." e só o bairro de quem reportou | Gestor (ou quem roubar a conta dele) montando cadastro de moradores | `test_gestor_ve_reportes_com_nome_abreviado_e_fotos` | As fotos podem mostrar rosto ou fachada |

### Arquivos

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Sem pasta pública | O `/uploads` da v1 foi removido. Arquivos saem só por `GET /fotos/{id}/arquivo` e `GET /auth/eu/foto`, com token | Foto acessível por quem adivinhar a URL | `test_pasta_de_uploads_nao_e_publica`, `test_visitante_nao_acessa_fotos` | O disco do servidor guarda os arquivos sem cifra |
| Cabeçalhos dos arquivos | `Cache-Control: private, no-store` e `X-Content-Type-Options: nosniff` | Foto em cache compartilhado; navegador interpretando arquivo como HTML | `test_arquivo_privado_tem_cabecalhos_de_protecao` | — |
| Tipo pelo conteúdo | JPEG, PNG e WebP reconhecidos pelos bytes iniciais, não pela extensão; até 5 MB | Upload de script disfarçado de imagem | `test_tipo_invalido_mesmo_com_extensao_de_imagem`, `test_tamanho_excedido`, `test_foto_de_perfil_precisa_ser_imagem` | — |
| Recodificação pelo Pillow | Toda imagem é decodificada e gravada de novo: sai o EXIF (GPS, modelo do celular), sai o que estiver escondido depois da imagem, a rotação é aplicada, o lado maior fica em até 4096 px e imagens acima de 50 megapixels são recusadas | Foto que revela onde a pessoa mora; arquivo poliglota; bomba de descompressão | `test_exif_com_gps_e_removido`, `test_foto_baixada_pela_api_nao_tem_exif`, `test_conteudo_escondido_depois_da_imagem_e_descartado`, `test_imagem_maior_que_4096_px_e_reduzida`, `test_bomba_de_descompressao_e_recusada`, `test_assinatura_certa_mas_conteudo_quebrado` | O conteúdo visível da foto (rosto, placa, fachada) continua lá. Uma falha no próprio Pillow ao decodificar afetaria a API; o `pip-audit` no CI avisa de vulnerabilidades conhecidas |
| Nome gerado pelo servidor | UUID + extensão; o armazenamento recusa caminhos fora da pasta | *Path traversal*, sobrescrever arquivo | `test_foto_invalida_nao_deixa_nada_para_tras` | — |
| Tudo ou nada | Fotos validadas antes de gravar; falha na transação apaga os arquivos já gravados | Arquivo órfão no disco | `test_foto_invalida_nao_deixa_nada_para_tras` | Uma queda do processo no meio da gravação ainda pode deixar órfãos |

### Configuração e infraestrutura

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Segredos obrigatórios | A API não sobe sem `CPF_PEPPER` e `CPF_CHAVE` com pelo menos 16 caracteres; no Render são gerados (`generateValue`) | Deploy com segredo vazio ou de exemplo | Validação em `app/core/config.py` (a suíte sobe com valores de teste) | O `docker-compose.yml` traz valores de desenvolvimento fixos; servem só para a máquina local |
| CORS restrito | Só as origens de `CORS_ORIGENS` | Outro site usando a API com o token da pessoa | `test_cors_libera_o_front_end_local`, `test_cors_bloqueia_origem_desconhecida` | — |
| Erro em formato único | `{"erro": {"codigo", "mensagem"}}`, sem pilha de chamadas | Vazamento de detalhes internos | `test_rota_inexistente_usa_formato_unico_de_erro` | — |
| Site sem `innerHTML` com dado do usuário | O site monta HTML com uma *tag* que escapa cada valor | XSS armazenado via título, descrição ou nome | Revisão de código (`frontend/js/html.js`) | Um XSS que escapasse leria o token do `localStorage` |
| Cabeçalhos de segurança | Em todas as respostas, inclusive as de erro: CSP (scripts só do próprio site e do unpkg/Leaflet; imagens do OpenStreetMap; conexão só com a API e o ViaCEP; `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy` (só geolocalização, do próprio site), `Cross-Origin-Opener-Policy`; HSTS fora de `AMBIENTE=dev` | XSS por script injetado, *clickjacking*, vazamento de URL pelo *referer* | `test_cabecalhos_em_todas_as_respostas`, `test_swagger_continua_funcionando`, `test_hsts_em_producao`, `test_sem_hsts_em_dev`; site conferido no navegador com a CSP ativa | `style-src` aceita `'unsafe-inline'` (o Leaflet e as barras usam `style=""`). O `/docs` (Swagger) fica sem CSP porque carrega scripts de CDN. O Leaflet vem do unpkg com SRI no `index.html`, mas depende da disponibilidade do CDN |
| Service worker só com a casca | O `sw.js` guarda apenas HTML, CSS, JS e ícones listados; pedidos a `/api/`, `/docs`, `/saude`, a outros sites e que não são GET vão direto à rede | Dados pessoais ou fotos privadas ficando no cache do aparelho (celular compartilhado) | `test_service_worker_guarda_so_a_casca_e_nunca_a_api`, `test_service_worker_lista_todos_os_scripts_do_site` | O token continua no `localStorage` do aparelho até a pessoa sair |
| Dependências auditadas | `pip-audit -r requirements.txt` no CI a cada push (`.github/workflows/ci.yml`), junto com o pytest em PostgreSQL 16 | Biblioteca com vulnerabilidade conhecida | Rodado localmente em 13/12/2026: nenhuma vulnerabilidade conhecida | Só encontra o que já foi publicado; não cobre as bibliotecas JavaScript carregadas por CDN |
| Banco de teste isolado | A suíte recria `cidaderesolve_test` a cada execução | Apagar dado real ao testar | `tests/conftest.py` | — |

## Risco residual: o que continua aberto

Nomeado é melhor que escondido.

1. **Validar CPF não prova titularidade.** É o limite mais importante do modelo "uma pessoa, um voto". Celular verificado e unicidade encarecem a fraude, mas quem tem CPFs e chips de terceiros consegue inflar o termômetro.
2. **SMS simulado.** Em produção o código aparece só no log do servidor; sem provedor real, a verificação do celular é demonstrativa.
3. **Limites em memória.** Somem a cada reinício e não valem entre instâncias; o limite por IP é contornável trocando de rede. O IP vem do cabeçalho do proxy (`--forwarded-allow-ips='*'`), confiável no Render, mas forjável se a API for exposta sem proxy na frente.
4. **Bloqueio de conta pode ser usado contra a vítima**: basta errar a senha dela 5 vezes para travá-la por 15 minutos.
5. **JWT sem revogação** e sem *refresh token*; o token fica no `localStorage`. O gestor não tem 2FA.
6. **Auditoria apagável** por quem tem acesso ao banco; não cobre a gestão de categorias.
7. **Pepper e chave sem rotação.** Trocar qualquer um torna os CPFs gravados inúteis (o hash não bate, a cifra não abre).
8. **Sem exportação e exclusão dos próprios dados** pela pessoa (direitos do titular na LGPD).
9. **Disco do Render gratuito é temporário e sem cifra**; fotos se perdem a cada deploy.
10. **`'unsafe-inline'` em estilos** e Swagger sem CSP.

Próximos passos para esses itens estão em [07-resultados-e-impacto.md](07-resultados-e-impacto.md), seção 4.
