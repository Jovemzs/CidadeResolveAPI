# CidadeResolve v2 — prompt de evolução

> Cole isto no Claude Code aberto em `C:\Projetos\Faculdade\Cidaderesolve`
> (ou diga: "Leia docs/v2/PROMPT-EVOLUCAO.md e execute").

---

Você vai **evoluir** o CidadeResolve (não reescrever). Leia antes `README.md`, `docs/02-requisitos.md`,
`docs/03-modelo-de-dados.md` e `app/` inteiro. A arquitetura em camadas (routers → services →
repositories → models, schemas em Pydantic), o formato de erro `{"erro": {"codigo", "mensagem"}}`,
os nomes em português e o estilo do código atual **continuam valendo**. Stack mantida: Python 3.12,
FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, PostgreSQL 16, Docker, Render, pytest.

## Prazo e modo de trabalho

- **Entrega hoje, 13/12/2026, 23:59 (horário de Brasília).** Trabalhe sem parar para pedir confirmação.
  Quando algo for ambíguo, decida pelo mais simples e seguro e registre em `docs/v2/decisoes.md`.
- Antes de tudo: `git tag v1-entrega-outubro` e crie a branch `v2`. Commit pequeno ao final de **cada fase**,
  com `pytest` verde. Se o tempo acabar, o último commit precisa estar entregável.
- Ordem de prioridade: Fases 1–4 são obrigatórias. 5 e 6 entram se der tempo, nessa ordem.
- Rode os testes com o banco do docker compose (`docker compose up -d db`). Atualize os testes
  existentes que quebrarem pela mudança de regra e escreva testes novos para cada regra nova.

## Consulta ao CardonHUB (somente leitura, até 10 minutos)

Em `C:\Projetos\CardonHUB` existe um hub com padrões de segurança e front-end. **Não instale, não rode
`/cardon`, não copie o hub para cá.** Leia e aplique o que couber nesta stack (FastAPI/Python):

- Segurança (prioridade): `operadores/seguranca/OPERADOR.md` (os quatro pilares: Security by Design,
  Defense in Depth, Least Privilege, Fail Secure), `operadores/seguranca/playbooks/_padroes-seguros.md`,
  `02-seguranca-identidade.md`, `03-seguranca-acesso.md`, `04-seguranca-entrada.md`,
  `05-seguranca-dados.md`, `06-seguranca-plataforma.md`, e `skills/security/*`.
- Modelo de documento de segurança: `sentinela/docs/SECURITY.md` (regra: nunca dizer "está seguro";
  listar controle → como funciona → ameaça que reduz → como foi testado → risco que permanece).
  Use esse formato para criar `docs/10-seguranca.md`.
- Front-end (uso leve): `skills/frontend/anti-ui-slop` e `skills/frontend/web-design-guidelines`.
  A interface deve continuar **simples**, em HTML/CSS/JS puro. De `skills/motion` use no máximo
  microinterações discretas (transição do termômetro, feedback de envio), respeitando
  `prefers-reduced-motion`. Nada de framework novo.

## Visão do produto (o que muda)

Cidadãos reportam problemas do bairro (buraco, poste apagado, lixo). Várias pessoas reportando o
**mesmo** problema viram **um** problema com um **contador**, que mostra pressão popular.
**Uma pessoa (um CPF) só pode reportar o mesmo problema uma única vez.** O público vê só o problema
agregado e o contador, nunca quem reportou nem as fotos.

Vocabulário: no código, `Ocorrencia` continua sendo o **problema agregado** (para reduzir a mudança).
A entidade nova `Reporte` é o relato de um cidadão. Na interface, use "Problema" e "Reporte".

---

## Fase 1 — Identidade do cidadão

**Cadastro (`POST /api/v1/auth/registro`, agora `multipart/form-data`)**, sempre papel CIDADAO:
nome completo, e-mail, senha (mín. 8), **CPF**, **telefone celular**, CEP, logradouro, número,
complemento (opcional), bairro, cidade, UF, **foto de perfil (obrigatória)**, `aceite_termos=true`
(obrigatório, grava `aceite_termos_em`, base LGPD).

- CPF: validar dígitos verificadores e rejeitar sequências repetidas. Aceitar com ou sem máscara.
  **Nunca guardar em texto puro**:
  - `cpf_hash` = HMAC-SHA256(`CPF_PEPPER`, só dígitos) → `UNIQUE`, usado para unicidade e busca.
  - `cpf_cifrado` = Fernet (lib `cryptography`), com chave derivada de `CPF_CHAVE` via SHA-256 →
    base64 urlsafe (assim qualquer string aleatória do Render serve).
  - CPF nunca aparece em resposta. O gestor vê mascarado (`***.456.789-**`). Conflito → 409 `CPF_JA_CADASTRADO`.
- Telefone: normalizar para E.164 (+55…), `UNIQUE` (um telefone por conta, anti-contas falsas),
  409 `TELEFONE_JA_CADASTRADO`.
- **Verificação por SMS simulada**, atrás da interface `EnvioSms` (`app/services/sms.py`), com
  implementação `SmsSimulado` que registra o código em log. Endpoints:
  `POST /auth/telefone/enviar-codigo` (logado) e `POST /auth/telefone/confirmar {codigo}`.
  Código de 6 dígitos gerado com `secrets`, guardado **só como hash**, expira em 10 min, máx. 5 tentativas,
  uso único, reenvio no máx. 1 por minuto. Só quando `AMBIENTE=dev` a resposta de `enviar-codigo`
  traz `codigo_dev` (para teste no Postman). Em produção, nunca. Grava `telefone_verificado_em`.
- **E-mail e gov.br ficam fora** (decisão do dono do projeto). Registre em `docs/07` que validar o CPF
  não prova que a pessoa é dona dele. Isso fica como risco aceito e limitação.
- Foto de perfil: mesmas validações de foto (Fase 5 endurece). É **privada**.
- **Arquivos privados**: remova o `StaticFiles` público em `/uploads`. Todo arquivo passa a ser servido
  por endpoint autenticado com checagem de permissão: `GET /api/v1/auth/eu/foto` (dono),
  `GET /api/v1/fotos/{id}/arquivo` (autor do reporte ou gestor). Resposta com
  `Cache-Control: private, no-store` e `X-Content-Type-Options: nosniff`. No front, busque com o token
  e exiba via `URL.createObjectURL`.
- Gestor: criado pela carga inicial como antes. CPF, telefone e endereço podem ser nulos no banco
  só para o GESTOR. O serviço exige tudo para CIDADAO.
- `GET /auth/eu` devolve os dados do próprio usuário (CPF mascarado, `telefone_verificado`).
- Login continua por e-mail e senha.

## Fase 2 — Problema agregado, reporte único, termômetro

**Modelo** (migração Alembic `0002`). Os dados atuais são de demonstração: a migração pode recriar
`ocorrencia`, `foto` e `historico_status` (descartando o conteúdo), mas **preserva `usuario` e `categoria`**.
Atualize `app/demo.py` e `app/seed.py`.

- `ocorrencia` (o problema): título, descrição, categoria, endereço, bairro, **latitude e longitude
  obrigatórias**, status, `criado_por_id` (interno, nunca público), datas. Índice em (latitude, longitude)
  e em bairro.
- `reporte`: id, `ocorrencia_id`, `usuario_id`, descrição (mín. 20), `criado_em`.
  **`UNIQUE (ocorrencia_id, usuario_id)` no banco**: é a garantia real da regra "um CPF, um reporte".
  Trate `IntegrityError` → 409 `REPORTE_DUPLICADO`.
- `foto`: passa a pertencer ao **reporte** (`reporte_id`). **Mínimo 1 e máximo 5 por reporte.**
- `historico_status`: igual, no nível da ocorrência.

**Regras**

- Só **CIDADAO com telefone verificado** cria problema ou reporte (403 `TELEFONE_NAO_VERIFICADO`).
  O gestor **não** reporta (ele não é voz do cidadão).
- **Duplicidade por proximidade**: raio `RAIO_DUPLICIDADE_METROS` (padrão 50), mesma categoria e status não
  final. Sem PostGIS: pré-filtro por caixa delimitadora (bounding box) em lat/lon e distância exata por Haversine em SQL.
  - `GET /api/v1/ocorrencias/proximas?latitude&longitude&categoria_id` (público) → problemas candidatos com
    distância em metros e contador.
  - `POST /api/v1/ocorrencias` (multipart: título, descrição, categoria_id, endereço, bairro, latitude,
    longitude, `arquivos` 1–5, `forcar_nova` opcional) cria o problema **e** o primeiro reporte numa transação.
    - Se o usuário já reportou um problema próximo e não finalizado da mesma categoria → **409
      `REPORTE_DUPLICADO` sempre** (anti-trapaça: não dá para "criar outro" colado ao seu).
    - Se existem problemas próximos de outras pessoas e `forcar_nova` não veio → 409
      `PROBLEMA_PROXIMO_EXISTENTE` com a lista dos candidatos em `erro.candidatos`.
  - `POST /api/v1/ocorrencias/{id}/reportes` (multipart: descrição, `arquivos` 1–5) junta o reporte a um problema
    existente. Só em status não final.
- Problema em RESOLVIDA ou REJEITADA não recebe reporte. Se o buraco voltar, nasce um problema novo
  (a busca por proximidade ignora os finais).
- Reporte: o autor pode editar a descrição, gerenciar as fotos (sem ficar com zero: 409 `FOTO_OBRIGATORIA`) e
  excluir **enquanto o problema estiver ABERTA**. Excluir o único reporte exclui o problema.
  Problema: só o gestor edita título, descrição, categoria e endereço, ou exclui.
- `PATCH /ocorrencias/{id}/status`: igual ao atual (gestor, transições, comentário obrigatório para rejeitar,
  `SELECT … FOR UPDATE`).
- **Contador** = número de reportes (que já é o número de cidadãos distintos, por causa do UNIQUE).
  Calcule por subconsulta agregada na listagem, sem N+1.
- **Termômetro**: faixas por **pressão absoluta**, configuráveis por `TERMOMETRO_FAIXAS` (padrão `50,100,200`):
  VERDE < 50 ≤ AMARELO < 100 ≤ LARANJA < 200 ≤ **VERMELHO**. Motivo, que deve constar em `docs/v2/decisoes.md`:
  num bairro de ~600 moradores, 15 reportes não indicam pressão real, e acima de 200 sim.
  Resposta: `termometro: {nivel, total, proximo_limite, percentual_ate_vermelho}`. Também exponha `dias_em_aberto`.

**Privacidade das respostas públicas** (`GET /ocorrencias`, `GET /ocorrencias/{id}`, histórico):
só o problema e o contador. **Sem** autor, nomes, fotos ou reportes. O comentário do gestor no histórico
pode aparecer, mas sem nome nem e-mail de quem alterou (ex.: "Equipe de gestão").
Se houver token de cidadão: `eu_reportei: true/false`.
- `GET /api/v1/auth/eu/reportes`: os reportes do próprio cidadão, com fotos.
- `GET /api/v1/ocorrencias/{id}/reportes`: **só gestor**. Reportes com primeiro nome + inicial do sobrenome,
  bairro do morador e fotos.
- Listagem: filtros atuais, mais `nivel_termometro`, e `ordem=recentes|mais_reportadas|mais_antigas_abertas`.

**Indicadores** (gestor): os atuais, mais total de reportes, média de reportes por problema, distribuição
por nível do termômetro, top 10 problemas mais reportados ainda abertos e top bairros por reportes.

## Fase 3 — Site

Atualize `frontend/` mantendo o visual simples e o hash routing:

- Cadastro: máscara de CPF e telefone, CEP com preenchimento automático (ViaCEP, chamado pelo navegador),
  foto de perfil com pré-visualização, checkbox de aceite com link para `#/termos` (página curta de termos e
  privacidade em linguagem simples). Depois do cadastro, a tela de verificação do código (em dev mostra o
  `codigo_dev`).
- Novo reporte: o cidadão marca o ponto no mapa e escolhe a categoria. O site chama `/proximas` e mostra
  *"Já existem N reportes deste problema aqui. É este?"* com os botões **Reportar também** e **É outro problema**.
  Fotos obrigatórias (`accept="image/*" capture="environment"`).
- Lista e mapa: cartão com **termômetro** (barra colorida e número de reportes), marcadores coloridos por nível
  no mapa e a ordenação por mais reportadas.
- Detalhe público: problema, termômetro, dias em aberto, linha do tempo. Sem fotos e sem nomes.
  "Você já reportou" quando for o caso.
- "Meus reportes": os reportes do cidadão, com fotos e edição enquanto ABERTA.
- Gestor: no detalhe, a lista de reportes com fotos e a mudança de status. Painel com os indicadores novos.
- Acessibilidade: a cor do termômetro nunca é a única informação (sempre com texto e número).

## Fase 4 — Documentação, Postman e deploy (obrigatória)

- `docs/02-requisitos.md`: reescreva com os RFs novos. Marque os que mudaram desde a v1 (RF01, RF09, RF13–RF15,
  RF22–RF24) e explique a evolução num parágrafo no topo.
- `docs/03-modelo-de-dados.md` (diagrama mermaid novo), `docs/01-problema.md` (escopo),
  `docs/07-resultados-e-impacto.md` (limitações novas: SMS simulado, CPF sem prova de titularidade,
  fotos no Render), `docs/10-seguranca.md` (formato da Sentinela) e `README.md`.
- `docs/v2/decisoes.md`: cada decisão tomada, com o motivo.
- `.env.example` e `render.yaml`: `CPF_PEPPER` e `CPF_CHAVE` (`generateValue: true`), `AMBIENTE`,
  `RAIO_DUPLICIDADE_METROS`, `TERMOMETRO_FAIXAS`. No Render, `AMBIENTE=producao`. Avise no README que trocar
  `CPF_PEPPER` ou `CPF_CHAVE` depois de ter dados torna os CPFs ilegíveis.
- **Postman** (`postman/`): atualize a coleção com todos os endpoints novos (form-data com arquivo usando
  `postman/exemplo.png`). Refaça a pasta **"Fluxo de demonstração"** encadeada com scripts que salvam
  token, ids e `codigo_dev` em variáveis:
  cadastro da cidadã A → login → enviar código → confirmar → criar problema com foto → cidadão B (cadastro,
  verificação) → `proximas` → B reporta o mesmo problema (contador = 2) → **B tenta de novo → 409
  REPORTE_DUPLICADO** → visitante sem token vê só o problema e o contador → gestor muda status → indicadores.
  Cada requisição com teste (`pm.test`) do status e do corpo esperados. CPFs de teste válidos gerados por script
  de pré-requisição (função de dígito verificador), para o fluxo rodar várias vezes.

## Fase 5 — Endurecimento de segurança (se der tempo)

Aplique os padrões do CardonHUB (identidade, acesso, entrada, plataforma):

- Fotos: além da assinatura de bytes, **re-codifique com Pillow** (descarta conteúdo embutido), **remova o EXIF**
  e limite as dimensões (ex.: 4096 px). Lembre de limitar a descompressão (`Image.MAX_IMAGE_PIXELS`).
- **Rate limiting** (em memória, por IP e por usuário) em login, registro, enviar-codigo e criação de reporte →
  429 `MUITAS_TENTATIVAS`. Adicione 429 ao formato de erro.
- Bloqueio temporário da conta após 5 logins errados. A mensagem de login não diz se o e-mail existe.
- Cabeçalhos de segurança (middleware): CSP restrita (permitindo o Leaflet/OSM e o ViaCEP usados), `X-Frame-Options: DENY`,
  `Referrer-Policy`, `Permissions-Policy` (câmera e geolocalização só `self`) e HSTS quando `AMBIENTE=producao`.
- Teste de **IDOR/BOLA**: cidadão B não acessa fotos, reportes nem a foto de perfil de A (testes automatizados).
- JWT: adicione `iat`, `jti` e `papel`. A validação exige `exp`.
- Auditoria: tabela `auditoria` (quem, ação, alvo, quando, IP) para mudança de status, mesclagem, exclusão e
  leitura de reportes pelo gestor.
- **Mesclar duplicados** (gestor): `POST /ocorrencias/{id}/mesclar {origem_id}` move os reportes da origem para o
  destino. Se o mesmo usuário estiver nos dois, mantém o reporte mais antigo e junta as fotos até 5. Exclui a
  origem e registra no histórico e na auditoria. Tudo numa transação com lock nas duas linhas (ordem por id,
  para evitar deadlock).
- `pip-audit` no `requirements-dev.txt` e um workflow `.github/workflows/ci.yml` com pytest e pip-audit.

## Fase 6 — PWA (se der tempo)

- **PWA**: `frontend/manifest.webmanifest` (nome, ícones, `display: standalone`, cor), `service-worker.js` que
  guarda **apenas** o shell estático (nunca `/api/`) e registro no `index.html`. Deve ser instalável no Android e
  no iPhone pelo navegador.
- **Não** faça o `.exe` nesta entrega (decisão do dono do projeto: fica para depois).

## Fora do escopo desta entrega (listar como próximos passos em `docs/07`)

Executável `.exe` para Windows (cliente pywebview + PyInstaller que abre a API hospedada; banco e regras ficam
no servidor), dossiê em PDF do problema para enviar à prefeitura, integração com a prefeitura (interface `IntegracaoPrefeitura`
mais webhook assinado), SMS real, refresh token e 2FA do gestor, notificações por e-mail, moderação e denúncia,
exportar e excluir dados (LGPD), termômetro proporcional aos moradores cadastrados no bairro, armazenamento em
S3 ou Cloudinary.

## Critério de pronto

- `docker compose up --build` sobe tudo, aplica `0002` e a carga inicial. `python -m app.demo` cria dados com
  pelo menos 2 cidadãos e problemas em níveis diferentes do termômetro (use um gerador para simular volume).
- `pytest` verde, incluindo testes de: CPF inválido, CPF e telefone repetidos, CPF nunca na resposta,
  verificação de código (expirado, tentativas, uso único), reporte sem foto, **reporte duplicado (409)**,
  proximidade (dentro e fora de 50 m, outra categoria), anti-trapaça de criar problema colado ao seu, faixas do
  termômetro, respostas públicas sem dados pessoais, arquivos privados e permissões.
- O fluxo do Postman roda inteiro sem erro contra o ambiente Local.
- Ao terminar, responda com: o que foi feito por fase, o que ficou de fora, como rodar e como testar no Postman.
