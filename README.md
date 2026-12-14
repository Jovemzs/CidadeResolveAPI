# CidadeResolve

> Nunca usou FastAPI, Docker ou Postman? Comece pelo [guia passo a passo](docs/05-guia-passo-a-passo.md).

Web Service REST, com site próprio, para registrar e acompanhar problemas urbanos (buracos, iluminação pública, descarte irregular de lixo) e consultar indicadores de atendimento.

Protótipo acadêmico do Projeto Integrador Web Services. Não há integração oficial com nenhuma prefeitura.

## Versão 2: problema agregado e pressão popular

Na v1 cada aviso virava uma ocorrência solta. Na v2 cada problema existe **uma vez** e cada cidadão soma **um reporte** a ele, com descrição e fotos próprias. O número de reportes vira um **termômetro** (verde, amarelo, laranja, vermelho) que mostra quanto o problema pesa no bairro. Para que cada pessoa conte uma vez só, o cadastro pede CPF, celular confirmado por código e foto de perfil, que ficam privados. Detalhes em [docs/02-requisitos.md](docs/02-requisitos.md), decisões em [docs/v2/decisoes.md](docs/v2/decisoes.md) e segurança em [docs/10-seguranca.md](docs/10-seguranca.md). A entrega anterior está na tag `v1-entrega-outubro`.

## O que a API faz

- Cadastro do cidadão em `multipart/form-data`: nome, e-mail, senha, CPF, celular, endereço, foto de perfil e aceite dos termos. CPF guardado só como hash e cifrado, exibido como `***.456.789-**`.
- Confirmação do celular por código de 6 dígitos (SMS simulado): 10 minutos de validade, 5 tentativas, uso único, 1 reenvio por minuto.
- Problemas com categoria, endereço, bairro, ponto no mapa e de 1 a 5 fotos. Antes de criar, a API procura problemas iguais a até 50 m e oferece juntar o reporte.
- Um reporte por pessoa por problema, garantido no banco (409 `REPORTE_DUPLICADO`).
- Termômetro por número de reportes, com faixas configuráveis.
- Fotos privadas: só o autor do reporte e o gestor as baixam, por endpoint autenticado. Não existe pasta pública de uploads.
- Fluxo de status com histórico: `ABERTA → EM_ANALISE → EM_ATENDIMENTO → RESOLVIDA`, ou `REJEITADA` a partir de `ABERTA` e `EM_ANALISE`.
- Consulta pública sem dados pessoais, com filtros por bairro, categoria, status e nível do termômetro, e ordem por recentes, mais reportadas ou mais antigas abertas.
- Proteções: limite de requisições por IP e por usuário, bloqueio de 15 minutos após 5 senhas erradas, fotos recodificadas sem EXIF (GPS), cabeçalhos de segurança (CSP e outros), JWT com `jti` e trilha de auditoria das ações do gestor.
- Mesclagem de problemas duplicados pelo gestor, sem contar ninguém duas vezes.
- Indicadores para o gestor: totais de problemas e reportes, distribuição por nível, problemas abertos mais reportados, bairros com mais reportes, taxa e tempo médio de resolução.

O site, servido pela própria API, traz cadastro com máscaras e preenchimento do endereço pelo CEP (ViaCEP), confirmação do celular, lista e mapa com o termômetro, novo reporte pelo mapa com a pergunta "É este?", página "Meus reportes" e, para o gestor, os reportes com fotos, mudança de status, categorias e painel.

Stack: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, PostgreSQL 16, JWT, cryptography (Fernet), Pillow, pytest, Locust e Docker. Site em HTML, CSS e JavaScript, com mapa Leaflet e OpenStreetMap.

## Rodar localmente

Requisito: Docker com Docker Compose.

```bash
docker compose up --build
```

O comando sobe o PostgreSQL e a API, aplica as migrações (inclusive a `0002`, que cria o modelo da v2) e executa a carga inicial (um gestor e três categorias). O compose roda com `AMBIENTE=dev`, então o código do SMS volta na resposta.

| O quê | Onde |
|---|---|
| Site | http://localhost:8000 |
| Swagger | http://localhost:8000/docs |
| API | http://localhost:8000/api/v1 |
| Verificação | http://localhost:8000/saude |
| PostgreSQL (acesso pelo host) | `localhost:5440`, usuário, senha e banco `cidaderesolve` |

Para ter dados de exemplo, com a API ligada:

```bash
docker compose exec api python -m app.demo
```

Cria dois cidadãos verificados (Maria e João), cerca de 240 moradores fictícios e 8 problemas com 3 a 236 reportes, em todos os níveis do termômetro e em situações diferentes. Pode ser rodado de novo sem duplicar nada.

| Conta | E-mail | Senha |
|---|---|---|
| Gestor | `gestor@cidaderesolve.com` | `gestor12345` |
| Cidadã | `maria.demo@cidaderesolve.com` | `demo12345` |
| Cidadão | `joao.demo@cidaderesolve.com` | `demo12345` |

Para mudar segredo, credenciais do gestor ou portas, copie `.env.example` para `.env` e ajuste. O compose também aceita `API_PORT` e `DB_PORT` se as portas 8000 ou 5440 estiverem ocupadas.

Para parar: `docker compose down`. Para apagar também o banco e as fotos: `docker compose down -v`.

### Instalar no celular (PWA)

O site é um PWA: no Chrome ou no Edge do celular, abra o endereço e use **Adicionar à tela inicial** (ou **Instalar app**). O service worker (`frontend/sw.js`) guarda só os arquivos estáticos do site, para ele abrir rápido; **nunca guarda respostas da API**, que têm dados pessoais e fotos privadas. Sem rede, o site abre, mas não carrega problemas nem o mapa. Não há versão `.exe`. Ao mudar arquivos do site, troque `VERSAO` em `sw.js`.

### Usar o Swagger com login

1. Em `POST /api/v1/auth/login`, envie e-mail e senha e copie o `access_token`.
2. Clique em **Authorize**, cole o token e confirme.

### Rodar a API fora do Docker

```bash
docker compose up -d db
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Linux/macOS: cp .env.example .env
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

## Testes

Os testes usam um banco PostgreSQL separado (`cidaderesolve_test`), recriado a cada execução, e uma pasta temporária para as fotos. O banco de desenvolvimento não é tocado.

```bash
docker compose up -d db
pip install -r requirements-dev.txt
pytest
```

Para usar outro servidor PostgreSQL, defina `TEST_DATABASE_URL`.

No GitHub, `.github/workflows/ci.yml` roda o pytest contra um PostgreSQL 16 e o `pip-audit` (vulnerabilidades conhecidas nas dependências) a cada push.

Teste de performance (com a API ligada), simulando 200 usuários por 90 segundos:

Como os 200 usuários simulados saem do mesmo IP, suba a API com o limite de requisições desligado (`LIMITES_ATIVOS=false docker compose up -d`) antes do teste de carga.

```bash
locust -f tests/performance/locustfile.py --host http://localhost:8000 --headless -u 200 -r 20 -t 90s --html docs/performance/relatorio.html
```

Resultados e análise em [docs/06-testes.md](docs/06-testes.md).

## Postman

Arquivos em `postman/`:

- `CidadeResolve.postman_collection.json`: todos os endpoints e a pasta **Fluxo de demonstração**.
- `CidadeResolve-Local.postman_environment.json`: ambiente local.
- `CidadeResolve-Render.postman_environment.json`: ambiente público (troque `base_url` pela URL do seu serviço).

Como usar:

1. No Postman, clique em **Import** e selecione os três arquivos.
2. Escolha o ambiente **CidadeResolve - Local**.
3. Em **Settings > General > Working directory**, aponte para a raiz do repositório: os campos de arquivo usam `postman/exemplo.png`.
4. Rode a pasta **Fluxo de demonstração** pelo **Runner** (32 requisições, em ordem). Ela:
   - cadastra a cidadã A com CPF válido gerado na hora (*pre-request script* com dígito verificador), faz login, recebe o código e confirma o celular;
   - cria um problema com foto e mostra que a mesma pessoa não abre outro no mesmo ponto (409 `REPORTE_DUPLICADO`);
   - cadastra e verifica o cidadão B, consulta `proximas`, reporta o mesmo problema (contador = 2) e tenta de novo (409 `REPORTE_DUPLICADO`);
   - mostra que o visitante vê só o problema e o contador, sem fotos nem dados pessoais, e não baixa a foto (401);
   - entra como gestor, vê os reportes com nome abreviado e fotos, muda o status até `RESOLVIDA` e consulta os indicadores.

   Tokens, ids e códigos são salvos sozinhos nas variáveis do ambiente.

Pela linha de comando, a partir da raiz do projeto:

```bash
npx newman run postman/CidadeResolve.postman_collection.json -e postman/CidadeResolve-Local.postman_environment.json --folder "Fluxo de demonstração"
```

No Render (`AMBIENTE=producao`) o código do SMS não volta na resposta: leia-o no log do serviço e preencha `codigo_a`/`codigo_b` à mão.

## Endpoints

Prefixo `/api/v1`.

| Método | Rota | Descrição | Acesso |
|---|---|---|---|
| POST | `/auth/registro` | Cria cidadão (multipart, foto no campo `foto`) | público |
| POST | `/auth/login` | Devolve token JWT | público |
| GET | `/auth/eu` | Dados do usuário logado (CPF mascarado) | logado |
| GET | `/auth/eu/foto` | Foto de perfil | o próprio |
| GET | `/auth/eu/reportes` | Meus reportes, com fotos | cidadão |
| POST | `/auth/telefone/enviar-codigo` | Envia o código por SMS (simulado) | cidadão |
| POST | `/auth/telefone/confirmar` | Confirma o código (`{"codigo": "123456"}`) | cidadão |
| GET | `/categorias` | Lista categorias (`incluir_inativas` opcional) | público |
| GET | `/categorias/{id}` | Detalha categoria | público |
| POST | `/categorias` | Cria categoria | gestor |
| PUT | `/categorias/{id}` | Altera categoria | gestor |
| DELETE | `/categorias/{id}` | Exclui categoria sem problemas | gestor |
| GET | `/ocorrencias` | Lista com filtros, termômetro e paginação | público |
| GET | `/ocorrencias/proximas` | Problemas da categoria a até `RAIO_DUPLICIDADE_METROS` de um ponto | público |
| GET | `/ocorrencias/{id}` | Detalha, sem fotos nem dados pessoais | público |
| POST | `/ocorrencias` | Cria problema com o primeiro reporte (multipart, fotos em `arquivos`) | cidadão verificado |
| POST | `/ocorrencias/{id}/reportes` | Reporta também (multipart, fotos em `arquivos`) | cidadão verificado |
| GET | `/ocorrencias/{id}/reportes` | Reportes com nome abreviado, bairro e fotos | gestor |
| PUT | `/ocorrencias/{id}` | Altera o problema | gestor |
| DELETE | `/ocorrencias/{id}` | Exclui o problema e todos os reportes | gestor |
| PATCH | `/ocorrencias/{id}/status` | Muda status | gestor |
| GET | `/ocorrencias/{id}/historico` | Histórico de status | público |
| PUT | `/reportes/{id}` | Altera a descrição do meu reporte | autor |
| DELETE | `/reportes/{id}` | Exclui meu reporte (o único reporte leva o problema junto) | autor |
| POST | `/reportes/{id}/fotos` | Adiciona foto ao meu reporte (campo `arquivo`) | autor |
| GET | `/fotos/{id}/arquivo` | Baixa a foto (`Cache-Control: private, no-store`) | autor ou gestor |
| DELETE | `/fotos/{id}` | Exclui foto (não a última do reporte) | autor |
| POST | `/ocorrencias/{id}/mesclar` | Junta outro problema (`{"origem_id": 7}`) a este | gestor |
| GET | `/indicadores` | Indicadores (`data_inicio` e `data_fim` opcionais) | gestor |
| GET | `/auditoria` | Trilha de auditoria (`acao`, `pagina`, `tamanho`) | gestor |

Filtros de `GET /ocorrencias`: `bairro`, `categoria_id`, `status`, `nivel_termometro` (`VERDE`, `AMARELO`, `LARANJA`, `VERMELHO`), `ordem` (`recentes`, `mais_reportadas`, `mais_antigas_abertas`), `minhas` (problemas que eu reportei; exige login), `pagina` (padrão 1) e `tamanho` (padrão 20, máximo 100).

Cada problema traz `total_reportes`, `termometro` (`nivel`, `total`, `proximo_limite`, `percentual_ate_vermelho`), `dias_em_aberto` e, para cidadão logado, `eu_reportei`.

Ao criar um problema perto de outro da mesma categoria, a API responde 409 `PROBLEMA_PROXIMO_EXISTENTE` com `erro.candidatos`; reenvie com `forcar_nova=true` se for outro problema. Se o problema próximo já tem reporte seu, a resposta é 409 `REPORTE_DUPLICADO` com `erro.ocorrencia_id`.

Erros seguem um formato único:

```json
{ "erro": { "codigo": "TRANSICAO_INVALIDA", "mensagem": "Não é possível ir de RESOLVIDA para ABERTA." } }
```

| Situação | HTTP |
|---|---|
| Arquivo inválido (tipo ou tamanho) | 400 |
| Sem token ou token inválido | 401 |
| Sem permissão, celular não verificado, gestor tentando reportar | 403 |
| Recurso não encontrado (inclusive dado de outra pessoa) | 404 |
| E-mail, CPF ou celular já cadastrado, reporte repetido, problema próximo, transição inválida, limite de fotos, categoria em uso | 409 |
| Dados inválidos, código errado ou expirado | 422 |
| Reenvio de código antes de 1 minuto, tentativas do código esgotadas, conta bloqueada (5 senhas erradas: 15 min), limite de requisições (`MUITAS_TENTATIVAS`, com `tentar_novamente_em_segundos`) | 429 |

## Configuração

| Variável | Uso | Padrão |
|---|---|---|
| `DATABASE_URL` | Conexão com o PostgreSQL | obrigatória |
| `JWT_SECRET` | Chave de assinatura do token | obrigatória |
| `JWT_EXPIRA_MINUTOS` | Validade do token | 60 |
| `UPLOAD_DIR` | Pasta das fotos | `uploads` |
| `GESTOR_EMAIL`, `GESTOR_SENHA` | Credenciais do gestor da carga inicial | sem gestor se ausentes |
| `CORS_ORIGENS` | Outros endereços autorizados a chamar a API pelo navegador, separados por vírgula. O site da própria API não precisa disso | `http://localhost:5173,http://localhost:3000` |
| `AMBIENTE` | `dev` devolve o código do SMS na resposta (`codigo_dev`); `producao` não | `producao` |
| `CPF_PEPPER` | Segredo do hash do CPF (16+ caracteres) | obrigatória |
| `CPF_CHAVE` | Segredo da cifra do CPF (16+ caracteres) | obrigatória |
| `RAIO_DUPLICIDADE_METROS` | Raio em que dois problemas da mesma categoria são considerados o mesmo | 50 |
| `TERMOMETRO_FAIXAS` | Limites de reportes para AMARELO, LARANJA e VERMELHO | `50,100,200` |
| `LIMITES_ATIVOS` | Limite de requisições por IP e por usuário. Use `false` só no teste de carga | `true` |

> **Atenção com `CPF_PEPPER` e `CPF_CHAVE`.** Gere uma vez, guarde e nunca troque depois que houver usuários. Trocar o pepper faz a checagem de CPF repetido parar de funcionar; trocar a chave torna os CPFs gravados ilegíveis. Eles não têm rotação. No Render, o `render.yaml` gera os dois automaticamente.

## Estrutura

```
app/
  main.py          cria a aplicação e registra rotas e handlers de erro
  core/            config, segurança (JWT, hash), dependências, exceções
  db/              sessão e base do SQLAlchemy
  models/          entidades ORM
  schemas/         contratos de entrada e saída (Pydantic)
  repositories/    acesso ao banco, sem regra de negócio
  services/        regras de negócio (identidade, SMS, permissões, reportes, termômetro, imagens, indicadores)
  routers/         HTTP, sem regra de negócio
  seed.py          carga inicial
  demo.py          dados de demonstração
frontend/          site (HTML, CSS e JavaScript), servido na raiz
alembic/           migrações
tests/             testes automatizados (performance/ com o teste de carga)
docs/              documentação do projeto
postman/           coleção e ambientes
```

Cada camada só conhece a imediatamente abaixo: rotas → serviços → repositórios → modelos. Os serviços não conhecem HTTP; as exceções de negócio viram respostas nos handlers de `app/main.py`.

## Deploy no Render

O repositório traz um `render.yaml` que descreve o serviço web (Docker) e o PostgreSQL, ambos no plano gratuito.

1. Envie o repositório para o GitHub.
2. No Render, escolha **New > Blueprint** e selecione o repositório.
3. Informe `GESTOR_EMAIL` e `GESTOR_SENHA` quando solicitado. `DATABASE_URL`, `JWT_SECRET`, `CPF_PEPPER` e `CPF_CHAVE` são preenchidos sozinhos, e `AMBIENTE` fica em `producao`.
4. Aguarde o deploy. A cada início, o contêiner aplica as migrações e a carga inicial.
5. Acesse `https://SEU-SERVICO.onrender.com` (site) e `/docs` (Swagger), e atualize `base_url` no ambiente **CidadeResolve - Render** do Postman.

Sem o Blueprint: crie um PostgreSQL e um Web Service com runtime Docker, e configure as variáveis da tabela acima no painel.

## Limitações

- **Fotos em produção.** O disco do plano gratuito do Render é apagado a cada deploy ou reinício, então as fotos enviadas no ambiente público se perdem. No Docker local elas persistem em volume. Melhoria futura: outra implementação de `ArmazenamentoFotos` usando armazenamento de objetos (S3, Cloudinary).
- **Validar o CPF não prova que ele pertence a quem se cadastrou.** O celular verificado e a unicidade dificultam contas falsas, mas não as impedem.
- **SMS simulado**: o código vai para o log (e para a resposta, só em `AMBIENTE=dev`).
- Sem notificações ao cidadão. Lista completa de limitações e melhorias em [docs/07-resultados-e-impacto.md](docs/07-resultados-e-impacto.md).

## Documentação do projeto

- [Problema](docs/01-problema.md)
- [Requisitos](docs/02-requisitos.md)
- [Modelo de dados](docs/03-modelo-de-dados.md)
- [Cronograma](docs/04-cronograma.md)
- [Guia passo a passo para iniciantes](docs/05-guia-passo-a-passo.md)
- [Testes (funcionais, performance e usabilidade)](docs/06-testes.md)
- [Resultados, impacto e melhorias](docs/07-resultados-e-impacto.md)
- [Boas práticas (camadas, SOLID, segurança, Git)](docs/08-boas-praticas.md)
- [Roteiro de apresentação e vídeo](docs/09-apresentacao.md)
- [Segurança e privacidade](docs/10-seguranca.md)
- [Decisões da v2](docs/v2/decisoes.md)
- [Especificação de design](docs/superpowers/specs/2026-10-13-cidaderesolve-api-design.md)
