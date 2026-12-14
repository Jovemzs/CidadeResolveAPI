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
| Resposta única no login | Mesmo 401 para e-mail inexistente e senha errada | Descobrir quem tem conta | `test_login_senha_errada`, `test_login_usuario_inexistente` | O cadastro responde 409 para e-mail, CPF ou celular já usados, o que permite testar se um dado está cadastrado |
| CPF só como hash + cifra | `cpf_hash` = HMAC-SHA256 com `CPF_PEPPER` (para unicidade); `cpf_cifrado` = Fernet com chave derivada de `CPF_CHAVE` (para mostrar mascarado). Nunca em texto puro | Base copiada revela CPFs | `test_cpf_nunca_e_guardado_em_texto_puro` (procura o CPF em todas as colunas) | Quem obtiver o pepper testa os ~10⁹ CPFs possíveis em pouco tempo; quem obtiver a chave decifra todos. Os dois ficam só em variáveis de ambiente, sem rotação |
| CPF mascarado | Respostas mostram `***.456.789-**` | Exposição em telas e logs do cliente | `test_registro_cria_cidadao_sem_expor_cpf` | O gestor vê a parte central do CPF |
| Validação do CPF | Dígitos verificadores; sequências repetidas recusadas | Cadastro com número inventado | `test_cpf_invalido` | **Não prova titularidade.** Um CPF válido de outra pessoa é aceito. Sem consulta à Receita ou gov.br |
| CPF e celular únicos | Restrições `uq_usuario_cpf_hash` e `uq_usuario_telefone` no banco; celular normalizado para E.164 antes de comparar | Uma pessoa com várias contas | `test_cpf_repetido`, `test_telefone_repetido_em_outro_formato` | Quem tem vários chips e CPFs de terceiros ainda cria várias contas |
| Celular verificado por código | Código de 6 dígitos com `secrets`, guardado só como HMAC; vale 10 min, 5 tentativas, uso único, 1 reenvio por minuto | Conta com celular de outra pessoa; adivinhar o código | `test_fluxo_de_verificacao`, `test_codigo_guardado_so_como_hash`, `test_codigo_errado_conta_tentativas_e_bloqueia`, `test_codigo_expirado`, `test_codigo_de_uso_unico`, `test_reenvio_no_maximo_um_por_minuto` | **O SMS é simulado**: o código vai para o log. Depois de esgotar as tentativas a pessoa pode pedir outro código, então são 5 chances por minuto (1 em 200 mil por rodada) |
| `codigo_dev` só em dev | O código volta na resposta só com `AMBIENTE=dev`; o padrão da variável é `producao` (*fail secure*) | Código vazando em produção | `test_codigo_dev_nao_aparece_em_producao` | Um deploy com `AMBIENTE=dev` por engano expõe o código. O `render.yaml` fixa `producao` |
| Papel fixo no cadastro | O cadastro público sempre cria `CIDADAO`, mesmo que o corpo mande `papel` | Virar gestor pelo cadastro | `test_registro_ignora_papel_enviado` | — |
| Aceite dos termos | Obrigatório e com data gravada | Uso de dados sem informar a pessoa | `test_aceite_dos_termos_e_obrigatorio` | Os termos são de protótipo, sem revisão jurídica |

### Autorização e privacidade das respostas

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Token JWT | HS256 assinado com `JWT_SECRET`, com expiração | Acesso sem login | `test_rota_protegida_sem_token`, `test_rota_protegida_com_token_invalido` | Sem revogação: um token roubado vale até expirar. Fica no `localStorage`, alcançável por XSS |
| Só cidadão verificado reporta; gestor não reporta | `exigir_cidadao_verificado` no serviço | Contas descartáveis inflando o termômetro; gestor manipulando a contagem | `test_reportar_exige_telefone_verificado`, `test_criar_exige_telefone_verificado`, `test_gestor_nao_reporta` | — |
| Um reporte por pessoa por problema | `UNIQUE (ocorrencia_id, usuario_id)` + trava `FOR SHARE` no problema; `IntegrityError` vira 409 | Contar duas vezes, inclusive com envios simultâneos | `test_reporte_duplicado`, `test_reportes_simultaneos_da_mesma_pessoa_contam_uma_vez` (8 threads) | — |
| Anti-trapaça na criação | Criar problema a até 50 m de outro que a pessoa já reportou devolve 409 `REPORTE_DUPLICADO`; a linha do usuário é travada | Abrir "outro" problema no mesmo lugar para contar de novo | `test_anti_trapaca_nao_cria_problema_colado_ao_seu`, `test_anti_trapaca_vale_para_problema_onde_voce_so_reportou` | A 51 m ou em outra categoria a pessoa consegue abrir um problema paralelo |
| Respostas públicas sem dados pessoais | Esquemas públicos não têm campo de nome, e-mail, CPF, celular, endereço ou foto; histórico mostra "Cidadão" ou "Equipe de gestão" | Exposição de quem reclamou | `test_respostas_publicas_sem_dados_pessoais` | O endereço **do problema** é público e pode ser a porta de quem reportou |
| Dono na consulta (IDOR → 404) | Reporte, foto e arquivo de outra pessoa são buscados já filtrando pelo dono; não achar devolve 404 | Ler ou alterar dado alheio trocando o id; descobrir quais ids existem | `test_cidadao_b_nao_acessa_nada_de_a`, `test_foto_de_perfil_so_pelo_dono` | — |
| Rotas de gestor | `exigir_gestor` no serviço; cidadão recebe 403 | Escalonamento vertical | `test_so_gestor_muda_status`, `test_reportes_do_problema_so_para_gestor`, `test_cidadao_nao_altera_nem_exclui_problema` | A conta do gestor não tem 2FA |
| Minimização na visão do gestor | Autor como "Ana S." e só o bairro de quem reportou | Gestor (ou quem roubar a conta dele) montando cadastro de moradores | `test_gestor_ve_reportes_com_nome_abreviado_e_fotos` | As fotos podem mostrar rosto ou fachada |

### Arquivos

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Sem pasta pública | O `/uploads` da v1 foi removido. Arquivos saem só por `GET /fotos/{id}/arquivo` e `GET /auth/eu/foto`, com token | Foto acessível por quem adivinhar a URL | `test_pasta_de_uploads_nao_e_publica`, `test_visitante_nao_acessa_fotos` | O disco do servidor guarda os arquivos sem cifra |
| Cabeçalhos dos arquivos | `Cache-Control: private, no-store` e `X-Content-Type-Options: nosniff` | Foto em cache compartilhado; navegador interpretando arquivo como HTML | `test_arquivo_privado_tem_cabecalhos_de_protecao` | — |
| Tipo pelo conteúdo | JPEG, PNG e WebP reconhecidos pelos bytes iniciais, não pela extensão; até 5 MB | Upload de script disfarçado de imagem | `test_tipo_invalido_mesmo_com_extensao_de_imagem`, `test_tamanho_excedido`, `test_foto_de_perfil_precisa_ser_imagem` | A imagem não é recodificada: metadados EXIF (inclusive GPS) seguem no arquivo |
| Nome gerado pelo servidor | UUID + extensão; o armazenamento recusa caminhos fora da pasta | *Path traversal*, sobrescrever arquivo | `test_foto_invalida_nao_deixa_nada_para_tras` | — |
| Tudo ou nada | Fotos validadas antes de gravar; falha na transação apaga os arquivos já gravados | Arquivo órfão no disco | `test_foto_invalida_nao_deixa_nada_para_tras` | Uma queda do processo no meio da gravação ainda pode deixar órfãos |

### Configuração e infraestrutura

| Controle | Como funciona | Ameaça que reduz | Teste | Risco que permanece |
|---|---|---|---|---|
| Segredos obrigatórios | A API não sobe sem `CPF_PEPPER` e `CPF_CHAVE` com pelo menos 16 caracteres; no Render são gerados (`generateValue`) | Deploy com segredo vazio ou de exemplo | Validação em `app/core/config.py` (a suíte sobe com valores de teste) | O `docker-compose.yml` traz valores de desenvolvimento fixos; servem só para a máquina local |
| CORS restrito | Só as origens de `CORS_ORIGENS` | Outro site usando a API com o token da pessoa | `test_cors_libera_o_front_end_local`, `test_cors_bloqueia_origem_desconhecida` | — |
| Erro em formato único | `{"erro": {"codigo", "mensagem"}}`, sem pilha de chamadas | Vazamento de detalhes internos | `test_rota_inexistente_usa_formato_unico_de_erro` | — |
| Site sem `innerHTML` com dado do usuário | O site monta HTML com uma *tag* que escapa cada valor | XSS armazenado via título, descrição ou nome | Revisão de código (`frontend/js/html.js`) | Não há CSP; um XSS que escapasse leria o token do `localStorage` |
| Banco de teste isolado | A suíte recria `cidaderesolve_test` a cada execução | Apagar dado real ao testar | `tests/conftest.py` | — |

## Risco residual: o que continua aberto

Nomeado é melhor que escondido.

1. **Validar CPF não prova titularidade.** É o limite mais importante do modelo "uma pessoa, um voto". Celular verificado e unicidade encarecem a fraude, mas quem tem CPFs e chips de terceiros consegue inflar o termômetro.
2. **SMS simulado.** Em produção o código aparece só no log do servidor; sem provedor real, a verificação do celular é demonstrativa.
3. **Sem limite de requisições** (*rate limit*) nem bloqueio de conta após falhas de login: senha e código podem ser tentados em volume, limitado só pelas 5 tentativas por código.
4. **Sem cabeçalhos de segurança no site** (CSP, `X-Frame-Options`, HSTS). O token no `localStorage` fica exposto a qualquer XSS.
5. **EXIF não é removido** das fotos: uma foto tirada no celular pode carregar o GPS de onde foi tirada (geralmente o próprio problema, às vezes a casa de quem reportou). Só o autor e o gestor baixam as fotos.
6. **Sem trilha de auditoria** das ações do gestor além do histórico de status.
7. **JWT sem revogação**, sem `jti` e sem *refresh token*; o gestor não tem 2FA.
8. **Pepper e chave sem rotação.** Trocar qualquer um torna os CPFs gravados inúteis (o hash não bate, a cifra não abre).
9. **Sem exportação e exclusão dos próprios dados** pela pessoa (direitos do titular na LGPD).
10. **Disco do Render gratuito é temporário e sem cifra**; fotos se perdem a cada deploy.

Os itens 3 a 6 e parte do 7 estão planejados como Fase 5 do [prompt de evolução](v2/PROMPT-EVOLUCAO.md); os demais estão em [07-resultados-e-impacto.md](07-resultados-e-impacto.md), seção 4.
