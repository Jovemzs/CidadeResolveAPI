# 2. Requisitos

## Evolução para a v2 (dezembro de 2026)

Na v1, cada aviso virava uma ocorrência isolada: dez moradores reclamando do mesmo buraco geravam dez registros e nenhum sinal de que o problema incomodava muita gente. A v2 troca essa lógica por **problema agregado**: cada problema existe uma vez só, e cada cidadão pode somar **um reporte** a ele, com descrição e fotos próprias. O número de reportes alimenta um **termômetro de pressão popular** (verde, amarelo, laranja, vermelho). Para que cada pessoa conte uma vez só, o cadastro passou a pedir CPF, celular verificado por SMS, endereço e foto de perfil, que ficam privados. Os requisitos alterados estão marcados com **(alterado na v2)**; os novos começam em RF30. As escolhas feitas no caminho estão em [v2/decisoes.md](v2/decisoes.md) e os controles de segurança em [10-seguranca.md](10-seguranca.md).

Papéis: **público** (sem login), **cidadão** e **gestor**. Na v2, "ocorrência" e "problema" são a mesma coisa: o problema agregado.

## Requisitos funcionais

### Usuários e autenticação

| Id | Requisito |
|---|---|
| RF01 | O sistema deve permitir o cadastro de cidadãos com nome completo, e-mail, senha, CPF válido, celular, endereço (CEP, logradouro, número, complemento opcional, bairro, cidade e UF), foto de perfil obrigatória e aceite dos termos de uso. O cadastro é enviado como `multipart/form-data` e sempre cria um usuário com papel cidadão. **(alterado na v2)** |
| RF02 | O sistema não deve permitir dois usuários com o mesmo e-mail, o mesmo CPF ou o mesmo celular. |
| RF03 | O sistema deve autenticar o usuário por e-mail e senha e devolver um token JWT. |
| RF04 | O sistema deve permitir que o usuário logado consulte os próprios dados. |
| RF05 | O gestor inicial deve ser criado pela carga inicial, a partir de variáveis de ambiente. |

### Categorias

| Id | Requisito |
|---|---|
| RF06 | Qualquer pessoa pode listar e detalhar categorias. A listagem traz, por padrão, só as ativas. |
| RF07 | O gestor pode criar, alterar e excluir categorias. |
| RF08 | Uma categoria com ocorrências vinculadas não pode ser excluída; o gestor deve desativá-la. |

### Problemas (ocorrências)

| Id | Requisito |
|---|---|
| RF09 | Só o cidadão com celular verificado pode criar um problema, com título, descrição, categoria ativa, endereço, bairro, latitude e longitude obrigatórias e de 1 a 5 fotos. A criação já registra o primeiro reporte, do próprio autor. O gestor não reporta. **(alterado na v2)** |
| RF10 | Todo problema nasce com status `ABERTA`. |
| RF11 | Qualquer pessoa pode listar problemas com filtros por bairro (sem diferenciar maiúsculas), categoria, status e nível do termômetro, com paginação e ordem `recentes`, `mais_reportadas` ou `mais_antigas_abertas`. |
| RF12 | O cidadão logado pode filtrar a lista para ver só os problemas que reportou. |
| RF13 | Qualquer pessoa pode detalhar um problema: título, descrição, categoria, local, status, contador de reportes, termômetro e dias em aberto. Fotos e nomes não aparecem no detalhe público. **(alterado na v2)** |
| RF14 | O cidadão altera e exclui apenas o próprio reporte, e só enquanto o problema está `ABERTA`; excluir o único reporte de um problema exclui o problema. Alterar e excluir o problema em si é tarefa do gestor. **(alterado na v2)** |
| RF15 | As respostas públicas não trazem nenhum dado pessoal (nome, e-mail, CPF, celular, endereço ou foto). Para o cidadão logado, o problema informa `eu_reportei`. **(alterado na v2)** |

### Status e histórico

| Id | Requisito |
|---|---|
| RF16 | Apenas o gestor pode mudar o status de uma ocorrência. |
| RF17 | As mudanças seguem o fluxo `ABERTA → EM_ANALISE → EM_ATENDIMENTO → RESOLVIDA`, com `ABERTA → REJEITADA` e `EM_ANALISE → REJEITADA`. `RESOLVIDA` e `REJEITADA` são estados finais. Qualquer outra transição é recusada. |
| RF18 | Rejeitar uma ocorrência exige comentário. |
| RF19 | Toda mudança de status, inclusive a criação, gera um registro de histórico com status anterior, status novo, responsável, comentário e data. |
| RF20 | Ao entrar em `RESOLVIDA`, a ocorrência registra a data e a hora da resolução. |
| RF21 | Qualquer pessoa pode consultar o histórico de status de uma ocorrência. |

### Fotos

| Id | Requisito |
|---|---|
| RF22 | As fotos pertencem ao reporte. O autor do reporte (com o problema `ABERTA`) pode enviar e excluir fotos; a última foto de um reporte não pode ser excluída. Só o autor e o gestor baixam o arquivo, por endpoint autenticado. **(alterado na v2)** |
| RF23 | São aceitos arquivos JPEG, PNG e WebP, identificados pelo conteúdo, com até 5 MB cada. Vale também para a foto de perfil. **(alterado na v2)** |
| RF24 | Cada reporte tem de 1 a 5 fotos. **(alterado na v2)** |
| RF25 | Excluir a foto, o reporte ou o problema remove os arquivos armazenados. |

### Indicadores

| Id | Requisito |
|---|---|
| RF26 | O gestor pode consultar: total de problemas e de reportes, média de reportes por problema, quantidade por status, por categoria, por bairro e por nível do termômetro, os problemas abertos mais reportados, os bairros com mais reportes, taxa de resolução e tempo médio de resolução em horas. |
| RF27 | Os indicadores podem ser filtrados por período (data de criação). |

### Interface web

| Id | Requisito |
|---|---|
| RF28 | O sistema deve oferecer um site, servido pela própria API, com lista de ocorrências filtrável e mapa, detalhe com andamento e histórico, registro com ponto no mapa e fotos, e área do cidadão com as próprias ocorrências. |
| RF29 | O site deve oferecer ao gestor a mudança de status, a gestão de categorias, a lista de reportes de cada problema com fotos e um painel com os indicadores. |
| RF46 | O site pode ser instalado como PWA (manifesto e service worker). O service worker guarda só os arquivos estáticos do site, nunca respostas da API. |

### Identidade do cidadão (novo na v2)

| Id | Requisito |
|---|---|
| RF30 | O CPF é validado pelos dígitos verificadores e guardado só como hash (HMAC-SHA256 com segredo) e cifrado (Fernet). As respostas mostram apenas `***.456.789-**`. Validar o CPF não prova que ele pertence a quem se cadastrou. |
| RF31 | O celular é normalizado para o formato E.164 (`+55DD9XXXXXXXX`). |
| RF32 | O cidadão confirma o celular com um código de 6 dígitos enviado por SMS (simulado nesta versão). O código vale 10 minutos, aceita 5 tentativas, é de uso único e pode ser reenviado no máximo uma vez por minuto. Fica guardado só como hash. Em `AMBIENTE=dev` a resposta traz o código (`codigo_dev`). |
| RF33 | A foto de perfil é privada: só o próprio cidadão a baixa, por endpoint autenticado. |
| RF34 | O gestor é criado pela carga inicial e não precisa de CPF, celular nem endereço. |

### Problema agregado e termômetro (novo na v2)

| Id | Requisito |
|---|---|
| RF35 | Cada cidadão pode reportar cada problema uma única vez (restrição única no banco). Uma segunda tentativa devolve 409 `REPORTE_DUPLICADO`. |
| RF36 | O cidadão verificado pode juntar o próprio reporte (descrição e 1 a 5 fotos) a um problema `ABERTA`, `EM_ANALISE` ou `EM_ATENDIMENTO`. Problemas finalizados não recebem reportes. |
| RF37 | O sistema lista problemas da mesma categoria a até `RAIO_DUPLICIDADE_METROS` (padrão 50 m) de um ponto, com a distância em metros (`GET /ocorrencias/proximas`). |
| RF38 | Criar um problema perto de outro que o próprio cidadão já reportou devolve 409 `REPORTE_DUPLICADO` (impede contar duas vezes). Criar perto de problema de outra pessoa devolve 409 `PROBLEMA_PROXIMO_EXISTENTE` com os candidatos, a menos que o cidadão confirme `forcar_nova`. |
| RF39 | O termômetro classifica o problema pelo número de reportes, com limites configuráveis em `TERMOMETRO_FAIXAS` (padrão `50,100,200`): verde abaixo de 50, amarelo de 50 a 99, laranja de 100 a 199 e vermelho a partir de 200. |
| RF40 | O cidadão consulta os próprios reportes, com fotos (`GET /auth/eu/reportes`). |
| RF41 | O gestor consulta os reportes de um problema com nome abreviado do autor (ex.: "Maria S."), bairro onde mora, descrição e fotos (`GET /ocorrencias/{id}/reportes`). |

### Proteções e gestão (novo na v2, Fase 5)

| Id | Requisito |
|---|---|
| RF42 | O gestor pode mesclar dois problemas abertos que são o mesmo: os reportes da origem passam para o destino, quem reportou os dois conta uma vez e a origem é excluída. |
| RF43 | O sistema registra numa trilha de auditoria os logins (com sucesso, com falha e bloqueios) e as ações do gestor sobre problemas (status, alteração com antes e depois, exclusão, mesclagem). O gestor consulta a trilha em `GET /auditoria`. |
| RF44 | Depois de 5 senhas erradas seguidas, a conta fica bloqueada por 15 minutos. |
| RF45 | Login, cadastro, envio e confirmação de código e criação de reportes têm limite de requisições por IP e por usuário; o excesso devolve 429 `MUITAS_TENTATIVAS`. |

## Requisitos não funcionais

| Id | Categoria | Requisito |
|---|---|---|
| RNF01 | Arquitetura | API REST com JSON, prefixo `/api/v1`, organizada em camadas (rotas, serviços, repositórios, modelos e schemas). |
| RNF02 | Tecnologia | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 e PostgreSQL 16. |
| RNF03 | Segurança | Senhas guardadas apenas como hash bcrypt. Autenticação por token JWT com validade configurável. |
| RNF04 | Segurança | Arquivos enviados são gravados com nome gerado pelo servidor (UUID), nunca com o nome enviado pelo cliente. |
| RNF05 | Privacidade | Nenhum dado pessoal aparece em respostas públicas. CPF nunca é guardado em texto puro. Fotos e foto de perfil são servidas só por endpoints autenticados, com `Cache-Control: private, no-store` e `X-Content-Type-Options: nosniff`; não existe mais pasta pública `/uploads`. |
| RNF06 | Usabilidade da API | Erros seguem um formato único: `{"erro": {"codigo": "...", "mensagem": "..."}}`, com os códigos HTTP 400, 401, 403, 404, 409 e 422. |
| RNF07 | Documentação | Documentação interativa (Swagger) em `/docs` e coleção Postman com todos os endpoints. |
| RNF08 | Qualidade | Testes automatizados com pytest cobrindo autenticação, verificação do celular, categorias, problemas, reportes, termômetro, status, fotos e indicadores, em banco PostgreSQL isolado. |
| RNF09 | Portabilidade | Execução local com um comando (`docker compose up`), incluindo migrações e carga inicial. |
| RNF10 | Implantação | A mesma imagem Docker é publicada em serviço gratuito (Render) com PostgreSQL gerenciado. |
| RNF11 | Configuração | Toda configuração sensível vem de variáveis de ambiente; nenhum segredo fica no repositório. |
| RNF12 | Manutenibilidade | O armazenamento de fotos fica atrás de uma interface, permitindo trocar o disco por um serviço externo sem alterar as regras de negócio. |
| RNF13 | Desempenho | Com 200 usuários simultâneos, 95% das respostas em menos de 200 ms (medido: 83 ms; ver [06-testes.md](06-testes.md)). |
| RNF14 | Integridade | Mudanças de status simultâneas no mesmo problema são serializadas; só a primeira é aceita. Reportes simultâneos da mesma pessoa no mesmo problema resultam em um único reporte. |
| RNF16 | Segurança | Fotos recodificadas sem metadados (EXIF), com no máximo 4096 px; cabeçalhos de segurança (CSP, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS em produção) em todas as respostas; JWT com `iat`, `exp` obrigatório e `jti`; dependências verificadas com `pip-audit` no CI. |
| RNF15 | Usabilidade e acessibilidade | Site responsivo (celular e computador), navegável por teclado, com mensagens de erro em português junto do campo com problema. |

## Regras de permissão

| Ação | Público | Cidadão | Gestor |
|---|---|---|---|
| Listar e ver problemas (sem dados pessoais), categorias e histórico | sim | sim | sim |
| Criar problema ou reportar também | não | sim, com celular verificado, uma vez por problema | não |
| Editar ou excluir reporte | não | só o próprio, com o problema em `ABERTA` | não |
| Enviar ou excluir foto de reporte | não | só do próprio reporte, com o problema em `ABERTA` | não |
| Baixar foto de reporte | não | só das próprias | sim |
| Ver reportes de um problema (nome abreviado e fotos) | não | não | sim |
| Editar, excluir ou mesclar problema | não | não | sim |
| Ver a trilha de auditoria | não | não | sim |
| Mudar status | não | não | sim |
| Criar, editar e excluir categoria | não | não | sim |
| Ver indicadores | não | não | sim |
