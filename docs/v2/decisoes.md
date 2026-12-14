# CidadeResolve v2: decisões tomadas

Cada decisão que o prompt de evolução deixou em aberto (ou que precisou de ajuste), com o motivo.
Quando duas opções eram razoáveis, valeu a mais simples e segura.

## Processo

| # | Decisão | Motivo |
|---|---|---|
| P1 | A v1 ficou marcada com a tag `v1-entrega-outubro`; a v2 foi feita na branch `v2`, um commit por fase. | Dá para voltar à entrega de outubro a qualquer momento e revisar a v2 fase a fase. |
| P2 | Uma única migração `0002` cobre identidade (Fase 1) e problema agregado (Fase 2). Ela nasceu no commit da Fase 1 e foi completada no da Fase 2. | A v2 ainda não tinha sido publicada em nenhum banco, então editar a migração antes do deploy não quebra ninguém, e o prompt pede uma `0002`. As mudanças de segurança da Fase 5 ficaram numa `0003` separada. |

## Identidade (Fase 1)

| # | Decisão | Motivo |
|---|---|---|
| I1 | `AMBIENTE` tem padrão `producao`. O `docker compose` e o `.env.example` definem `dev`. | *Fail secure*: se alguém esquecer a variável no servidor, o código de verificação **não** vaza na resposta. |
| I2 | `CPF_PEPPER` e `CPF_CHAVE` são obrigatórios e exigem 16+ caracteres; a API não sobe sem eles. | Melhor não subir do que subir guardando CPF com chave fraca ou vazia. |
| I3 | `cpf_hash` = HMAC-SHA256 com pepper (e não SHA-256 puro). | Só existem 10⁹ CPFs-base possíveis; um SHA-256 sem segredo se quebra por força bruta em minutos. Com o pepper fora do banco, o vazamento só do banco não revela os CPFs. |
| I4 | O código SMS é guardado como HMAC-SHA256 de `usuario_id:codigo`, com o mesmo pepper. | Um código de 6 dígitos tem só 10⁶ valores; o HMAC com segredo impede que alguém com acesso só ao banco descubra o código. O `usuario_id` na mensagem impede reaproveitar o hash entre contas. |
| I5 | Código errado responde 422 `CODIGO_INVALIDO` com as tentativas restantes; a 5ª tentativa errada encerra o código e responde 429 `TENTATIVAS_ESGOTADAS`. Pedir novo código encerra o anterior. | Deixa claro ao cidadão o que fazer (pedir outro código) e mantém um único código válido por vez. |
| I6 | Reenvio antes de 1 minuto responde 429 `AGUARDE_REENVIO`, com os segundos que faltam. | O 429 é o status HTTP de "devagar"; a mensagem diz quanto esperar. |
| I7 | Uso único: depois de confirmar, nova confirmação responde 409 `TELEFONE_JA_VERIFICADO`. | O código já foi encerrado e o celular já está verificado, então o conflito é de estado. |
| I8 | Nome do cadastro exige nome e sobrenome (mínimo 5 caracteres, 2 palavras). | O gestor vê "primeiro nome + inicial do sobrenome"; sem sobrenome isso não existe. |
| I9 | Telefone aceito só como **celular** brasileiro (DDD válido + 9 + 8 dígitos), em qualquer formato; guardado em E.164 (`+55DD9XXXXXXXX`). | O código vai por SMS, que fixo não recebe. Normalizar antes do `UNIQUE` impede a mesma linha cadastrada como `(11) 9…` e `+55 11 9…`. |
| I10 | A foto de perfil fica dentro do mesmo formulário do cadastro, num modelo `RegistroFormulario` definido no router. | O FastAPI só "achata" um modelo de formulário quando ele é o único parâmetro; colocar o arquivo no modelo mantém os erros de validação no formato único (`campo: foto`). O schema de domínio continua sem saber de HTTP. |
| I11 | Foto alheia responde **404**, não 403. | Para quem não pode ver, o recurso não existe: não confirma que o id é válido (padrão do CardonHUB contra enumeração/BOLA). |
| I12 | O gestor da carga inicial continua sem CPF, celular, endereço e foto. `GET /auth/eu` devolve `cpf_mascarado: null` para ele. | O prompt permite nulo só para o gestor; o serviço de cadastro exige tudo para o cidadão. |
| I13 | E-mail e gov.br ficam fora (decisão do dono do projeto). Validar o dígito do CPF não prova que a pessoa é dona dele: risco aceito, registrado em `docs/07`. | Escopo da entrega. |

## Problema agregado, reporte único e termômetro (Fase 2)

| # | Decisão | Motivo |
|---|---|---|
| A1 | **Faixas do termômetro por pressão absoluta**, configuráveis em `TERMOMETRO_FAIXAS` (padrão `50,100,200`): VERDE < 50 ≤ AMARELO < 100 ≤ LARANJA < 200 ≤ VERMELHO. | Num bairro de ~600 moradores, 15 reportes não indicam pressão real; acima de 200, sim. Uma faixa proporcional aos moradores cadastrados no bairro fica como próximo passo (precisaria de base de moradores confiável). |
| A2 | `percentual_ate_vermelho` = total ÷ limite do VERMELHO, com teto de 100 e uma casa decimal; `proximo_limite` é `null` no VERMELHO. | A barra do termômetro precisa de um número entre 0 e 100; no topo não há próximo degrau. |
| A3 | A descrição do problema é a do primeiro reporte (mínimo 20 caracteres). O gestor pode reescrevê-la depois (mínimo 10). | Evita pedir duas descrições ao cidadão no mesmo formulário. |
| A4 | Duplicidade: caixa delimitadora em latitude/longitude (usa o índice) + Haversine em SQL, com `least(1, …)` para evitar erro de arredondamento no `asin`. | Sem PostGIS, como pedido. A caixa corta quase tudo pelo índice; a distância exata decide no que sobrou. |
| A5 | Ao criar problema, os candidatos próximos vão em `erro.candidatos`, cada um com `distancia_metros`. O anti-trapaça (409 `REPORTE_DUPLICADO`) traz `erro.ocorrencia_id`, o problema que a pessoa já reportou. | O site usa esses campos para oferecer "Reportar também" sem nova chamada. |
| A6 | A criação de problema trava a linha do **usuário** (`SELECT … FOR UPDATE`). | Dois envios simultâneos da mesma pessoa poderiam passar os dois pela checagem de proximidade. O UNIQUE não cobre esse caso (são problemas diferentes); a trava cobre. |
| A7 | O novo reporte trava o **problema** em modo compartilhado (`FOR SHARE`); mudança de status e exclusão usam trava exclusiva. | Vários cidadãos reportam ao mesmo tempo sem fila, mas o status não muda no meio de um reporte. Entre dois reportes da mesma pessoa, quem decide é o `UNIQUE (ocorrencia_id, usuario_id)`; o `IntegrityError` vira 409 `REPORTE_DUPLICADO` (teste com 8 envios simultâneos). |
| A8 | Reporte em problema RESOLVIDA ou REJEITADA → 409 `PROBLEMA_ENCERRADO`. Problemas finais ficam fora da busca por proximidade, então o buraco que volta vira problema novo. | Regra do prompt. |
| A9 | Editar, excluir ou mexer nas fotos do reporte fora de ABERTA → 409 `PROBLEMA_NAO_ESTA_ABERTO` (na v1 era 403). | É conflito de estado, não falta de permissão: o autor continua sendo o autor. |
| A10 | Mais de 5 fotos na criação → 422 `LIMITE_DE_FOTOS`; sexta foto num reporte existente → 409 `LIMITE_DE_FOTOS`; nenhuma foto → 422 (campo `arquivos` obrigatório); remover a última → 409 `FOTO_OBRIGATORIA`. | Na criação o pedido em si é inválido; no reporte existente é o estado que impede. |
| A11 | Todas as fotos são validadas antes de gravar qualquer arquivo; se a transação falha, os arquivos já gravados são apagados. | Ou entram todas, ou nenhuma: não sobra arquivo órfão no disco. |
| A12 | Excluir o único reporte exclui o problema; o gestor também pode excluir o problema inteiro (fotos de todos os reportes saem do disco). | Problema sem reporte não tem quem o sustente. |
| A13 | Reporte, foto ou arquivo de outra pessoa → **404** (o dono entra na consulta, como no padrão do CardonHUB). Rota só de gestor chamada por cidadão → 403. | 404 não confirma que o id existe; 403 para rota de papel é o esperado e não vaza nada. |
| A14 | O gestor não pode editar o reporte de um cidadão nem apagar fotos individuais (só o problema inteiro). | Menor privilégio: o reporte é a voz do cidadão. Moderação e denúncia ficaram como próximo passo. |
| A15 | Histórico público mostra `responsavel` ("Cidadão" na criação, "Equipe de gestão" nas mudanças), nunca nome ou e-mail. | Privacidade das respostas públicas. |
| A16 | `eu_reportei` é `true/false` só com token de **cidadão**; para visitante e gestor é `null`. | O gestor não reporta, então "eu reportei" não se aplica a ele. |
| A17 | Na lista do gestor, o autor aparece como "primeiro nome + inicial do último sobrenome" (Ana Cidadã Souza → "Ana S.") e o bairro do morador. | Minimização de dados (LGPD): o suficiente para o atendimento, sem expor o nome todo. |
| A18 | `minhas=true` na listagem passa a trazer os problemas que **eu reportei** (criados ou juntados). | Na v2 o cidadão participa de problemas que não abriu. |
| A19 | `dias_em_aberto` conta da criação até agora; para problema encerrado, até `resolvido_em` (ou a última atualização, na rejeição). | Para um problema encerrado, o número útil é quanto tempo ele ficou aberto. |
| A20 | O `app/demo.py` cria as cidadãs pelas regras da API e o volume (≈240 moradores fictícios) direto no banco, com o mesmo hash de senha para todos. | bcrypt por morador levaria minutos; o objetivo do volume é mostrar o termômetro nos quatro níveis. |
| A21 | URLs de foto são relativas (`/api/v1/fotos/{id}/arquivo`). | O arquivo exige token: o cliente sempre monta a chamada com o próprio endereço e o cabeçalho de autorização. |
| A22 | A migração `0002` apaga e recria `ocorrencia`, `foto` e `historico_status`; as ocorrências da v1 não são convertidas. `usuario` e `categoria` são preservadas. | Pedido no prompt. Converter exigiria inventar coordenadas e fotos para ocorrências da v1 que não tinham. O downgrade recria as tabelas da v1 vazias. |
| A23 | O total de reportes e o nível do termômetro não são colunas: saem de um `COUNT` agrupado por problema em cada consulta. | Não existe contador que possa divergir dos reportes reais, nem trava extra para mantê-lo. Com índice em `reporte.ocorrencia_id` a consulta segue rápida no volume do protótipo; um contador materializado fica para quando houver volume real. |

## Site e entrega (Fases 3 e 4)

| # | Decisão | Motivo |
|---|---|---|
| S1 | O nível do termômetro aparece sempre como texto ("Pressão alta"), número de reportes e barra; a cor é reforço. Os marcadores do mapa têm `title` com nível e contagem, e a legenda do mapa é uma lista em texto. | Cor nunca é a única informação (daltonismo, leitor de tela). |
| S2 | A barra do termômetro anima a largura de 0 até o valor uma vez, e o botão "respira" durante o envio. Com `prefers-reduced-motion: reduce`, nenhuma animação roda. | Micro-interação discreta, como pedido, sem framework. |
| S3 | Se o ViaCEP não responder ou o CEP não existir, o site só avisa e deixa os campos editáveis. | O endereço não pode depender de um serviço externo para o cadastro funcionar. |
| S4 | A tela de verificação mostra o `codigo_dev` num aviso amarelo quando a API o devolve. | Sem SMS real, é a única forma de demonstrar o fluxo pelo site. Em produção o campo não vem e o aviso não aparece. |
| S5 | Fotos privadas são baixadas com `fetch` + token e exibidas por `URL.createObjectURL`. | Um `<img src>` não manda o cabeçalho `Authorization`, e token em query string vazaria em logs. |
| S6 | No Postman, o problema do fluxo nasce num ponto aleatório de São Paulo a cada execução. | O fluxo pode ser repetido sem cair no raio de 50 m de problemas de execuções anteriores. |
| S7 | O Swagger descreve os formulários com arquivo como `application/x-www-form-urlencoded` (comportamento do FastAPI com modelos de formulário). A API aceita `multipart/form-data`, que é o que o site, o Postman e os testes usam. | Limitação de documentação do framework; registrada no README e coberta pela coleção Postman. |

## Proteções (Fase 5)

| # | Decisão | Motivo |
|---|---|---|
| F1 | Imagens recodificadas no mesmo formato em que chegaram (JPEG 85, PNG otimizado, WebP 85), com a rotação do EXIF aplicada antes de descartá-lo. Teto de 50 megapixels (`Image.MAX_IMAGE_PIXELS`) e lado maior de 4096 px. Imagem com assinatura certa mas ilegível → 400 `IMAGEM_ILEGIVEL`; resolução acima do teto → 400 `IMAGEM_GRANDE_DEMAIS`. | Tirar o GPS sem deitar a foto tirada em pé; 50 MP cobre câmeras de celular comuns e barra bombas de descompressão. |
| F2 | Limite de requisições em memória, janela deslizante, por IP e por usuário. Valores: login 10/min/IP; cadastro 10/10 min/IP; envio de código 20/10 min/IP e 5/h/usuário; confirmação 30/10 min/IP; criar ou reportar 30/h/usuário e 60/10 min/IP. | O Render gratuito roda uma instância só; um Redis seria infraestrutura extra. Os valores deixam o fluxo do Postman rodar várias vezes seguidas e ainda cortam automação. |
| F3 | `LIMITES_ATIVOS` (padrão `true`) desliga o limitador. Os testes começam com ele desligado e o ligam com a fixture `limites`; o teste de carga sobe a API com `false`. | Os testes e o Locust cadastram centenas de pessoas do mesmo IP. |
| F4 | Bloqueio de 15 minutos após 5 falhas seguidas, por conta, com 429 `CONTA_BLOQUEADA`. E-mail inexistente não bloqueia nada, mas passa por um bcrypt com hash falso. | Bloqueio por conta impede a força bruta lenta, que o limite por IP não pega. O bcrypt falso evita descobrir contas pela demora. O risco de alguém bloquear a conta alheia ficou registrado em `10-seguranca.md`. |
| F5 | JWT ganha `papel`, `iat` e `jti`; `exp`, `iat` e `sub` são obrigatórios na leitura. A autorização continua lendo o papel do banco. | O papel no token é só informação para o cliente: rebaixar um gestor vale na hora. O `jti` prepara uma futura lista de revogação. |
| F6 | Auditoria em tabela própria, gravada na mesma transação da ação; só o gestor lê (`GET /auditoria`). Ficaram de fora a gestão de categorias e as ações do cidadão sobre o próprio reporte. | Cobre o que muda a vida de outras pessoas (status, edição, exclusão, mesclagem) e os ataques de senha. |
| F7 | Mesclagem: só problemas não encerrados; o destino fica com título, local e histórico; quem reportou os dois fica com o reporte do destino e o da origem é apagado com as fotos. Os dois problemas são travados em ordem de id. | Manter "uma pessoa, um reporte" sem escolha manual; travar sempre na mesma ordem evita *deadlock* entre mesclagens cruzadas. |
| F8 | CSP sem `'unsafe-inline'` para scripts, mas com ele para estilos; `/docs` e `/redoc` sem CSP (os demais cabeçalhos valem). HSTS só fora de `AMBIENTE=dev`. | O Leaflet e as barras do painel usam `style=""`; o Swagger usa scripts de CDN e inline; HSTS em `http://localhost` atrapalharia o desenvolvimento. |
| F9 | CI no GitHub Actions: pytest contra PostgreSQL 16 e `pip-audit -r requirements.txt`. | Mesmo banco do projeto; o `pip-audit` olha só as dependências de produção. |

## PWA (Fase 6)

| # | Decisão | Motivo |
|---|---|---|
| W1 | Manifesto em `manifest.json` (não `.webmanifest`) com ícones PNG 192, 512 e 512 *maskable* gerados pelo Pillow a partir do desenho do favicon. | `.json` sai com `Content-Type` correto do `StaticFiles` em qualquer sistema; Chrome exige PNG 192 e 512 para instalar. |
| W2 | Service worker com lista fechada (`CASCA`) e estratégia rede-primeiro com cópia de reserva. API, Swagger, `/saude`, outras origens e métodos que não são GET nunca passam pelo cache. Um teste garante que todo `.js` do site está na lista. | Dado pessoal não pode ficar no cache do aparelho; rede-primeiro evita servir versão velha do site depois de um deploy. |
| W3 | O registro do service worker fica em `js/app.js`, não num `<script>` inline. | A CSP proíbe script inline. |
| W4 | Leaflet, fontes e mapa (outros domínios) não são guardados. Sem rede o site abre a casca, mas avisa o erro ao buscar dados. | Fora do escopo pedido ("só a casca estática"); guardar o mapa exigiria cache de terceiros. |
