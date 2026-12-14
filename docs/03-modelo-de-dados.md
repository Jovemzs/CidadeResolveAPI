# 3. Modelo de dados

Banco: PostgreSQL 16. O esquema é criado pelas migrações do Alembic (`alembic/versions/`):

- `0001`: esquema da v1 (usuário, categoria, ocorrência, foto, histórico).
- `0003_seguranca`: acrescenta `falhas_login` e `bloqueado_ate` a `usuario` e cria `auditoria`.
- `0002_identidade_e_reportes`: acrescenta a identidade do cidadão a `usuario`, cria `codigo_verificacao` e **recria** `ocorrencia`, `foto` e `historico_status` no modelo de problema agregado, com a nova tabela `reporte`. `usuario` e `categoria` são preservadas; as ocorrências da v1 são descartadas (decisão A22 em [v2/decisoes.md](v2/decisoes.md)).

## Diagrama (v2)

```mermaid
erDiagram
    USUARIO ||--o{ CODIGO_VERIFICACAO : "recebe"
    USUARIO ||--o{ OCORRENCIA : "cria"
    USUARIO ||--o{ REPORTE : "faz (1 por problema)"
    CATEGORIA ||--o{ OCORRENCIA : "classifica"
    OCORRENCIA ||--|{ REPORTE : "agrega"
    REPORTE ||--|{ FOTO : "tem de 1 a 5"
    OCORRENCIA ||--o{ HISTORICO_STATUS : "possui"
    USUARIO ||--o{ HISTORICO_STATUS : "altera"
    USUARIO |o--o{ AUDITORIA : "age"

    USUARIO {
        int id PK
        string nome
        string email UK
        string senha_hash
        enum papel
        string cpf_hash UK "HMAC-SHA256"
        text cpf_cifrado "Fernet"
        string telefone UK "E.164"
        timestamptz telefone_verificado_em
        string cep
        string logradouro
        string numero
        string complemento
        string bairro
        string cidade
        string uf
        string foto_arquivo "privada"
        string foto_tipo_conteudo
        timestamptz aceite_termos_em
        int falhas_login
        timestamptz bloqueado_ate
        timestamptz criado_em
    }
    AUDITORIA {
        int id PK
        int usuario_id FK "nulo se desconhecido"
        string acao
        string alvo_tipo
        int alvo_id
        jsonb detalhes
        string ip
        timestamptz criado_em
    }
    CODIGO_VERIFICACAO {
        int id PK
        int usuario_id FK
        string codigo_hash "HMAC"
        int tentativas
        timestamptz criado_em
        timestamptz expira_em
        timestamptz encerrado_em
    }
    CATEGORIA {
        int id PK
        string nome UK
        string descricao
        boolean ativa
    }
    OCORRENCIA {
        int id PK
        string titulo
        text descricao
        int categoria_id FK
        int criado_por_id FK
        enum status
        string endereco
        string bairro
        decimal latitude
        decimal longitude
        timestamptz criado_em
        timestamptz atualizado_em
        timestamptz resolvido_em
    }
    REPORTE {
        int id PK
        int ocorrencia_id FK "UK com usuario_id"
        int usuario_id FK
        text descricao
        timestamptz criado_em
        timestamptz atualizado_em
    }
    FOTO {
        int id PK
        int reporte_id FK
        string nome_arquivo
        string tipo_conteudo
        int tamanho_bytes
        timestamptz criado_em
    }
    HISTORICO_STATUS {
        int id PK
        int ocorrencia_id FK
        enum status_anterior
        enum status_novo
        int alterado_por_id FK
        string comentario
        timestamptz criado_em
    }
```

O contador de reportes e o nível do termômetro **não são colunas**: são calculados na consulta (`COUNT` de `reporte` agrupado por problema). Assim não existe contador que possa divergir dos reportes reais (decisão A23).

## Relacionamentos

| Relacionamento | Cardinalidade | Ao excluir |
|---|---|---|
| usuario → ocorrencia (quem criou) | 1 para N | Restrito |
| usuario → reporte | 1 para N, **no máximo 1 por problema** (`uq_reporte_ocorrencia_usuario`) | Restrito |
| usuario → codigo_verificacao | 1 para N | Em cascata |
| usuario → auditoria | 1 para N | O registro fica, com `usuario_id` nulo |
| categoria → ocorrencia | 1 para N | Restrito: categoria em uso não é excluída, é desativada |
| ocorrencia → reporte | 1 para N (pelo menos 1) | Em cascata |
| reporte → foto | 1 para N (de 1 a 5) | Em cascata; o arquivo também é removido do disco |
| ocorrencia → historico_status | 1 para N | Em cascata |
| usuario → historico_status (responsável) | 1 para N | Restrito |

## Entidades

### usuario

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| nome | texto (120) | obrigatório; no cadastro, nome e sobrenome |
| email | texto (255) | obrigatório, único |
| senha_hash | texto | obrigatório (bcrypt) |
| papel | enum `papel` | `CIDADAO` ou `GESTOR`; padrão `CIDADAO` |
| cpf_hash | texto (64) | único; HMAC-SHA256 do CPF com `CPF_PEPPER`; nulo para o gestor |
| cpf_cifrado | texto | CPF cifrado com Fernet (chave derivada de `CPF_CHAVE`); usado só para mostrar o CPF mascarado |
| telefone | texto (20) | único, formato E.164 (`+5511987654321`); nulo para o gestor |
| telefone_verificado_em | data e hora | preenchido ao confirmar o código |
| cep, logradouro, numero, complemento, bairro, cidade, uf | texto | endereço do cidadão; complemento opcional; nulos para o gestor |
| foto_arquivo, foto_tipo_conteudo | texto | foto de perfil privada (nome gerado pelo servidor) |
| aceite_termos_em | data e hora | momento do aceite dos termos |
| falhas_login | inteiro | senhas erradas seguidas; zera no acerto e no bloqueio |
| bloqueado_ate | data e hora | fim do bloqueio de 15 minutos após 5 falhas |
| criado_em | data e hora | automático |

### codigo_verificacao

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| usuario_id | FK usuario | exclusão em cascata, indexado |
| codigo_hash | texto (64) | HMAC-SHA256 de `usuario_id:código`; o código em si nunca é gravado |
| tentativas | inteiro | erros de digitação; no 5º, o código é encerrado |
| criado_em | data e hora | usado para o limite de 1 reenvio por minuto |
| expira_em | data e hora | criação + 10 minutos |
| encerrado_em | data e hora | preenchido ao acertar, esgotar tentativas ou pedir novo código (uso único) |

### auditoria

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| usuario_id | FK usuario | quem agiu; nulo em login com e-mail inexistente |
| acao | texto (40) | `LOGIN`, `LOGIN_FALHOU`, `CONTA_BLOQUEADA`, `STATUS_ALTERADO`, `PROBLEMA_ALTERADO`, `PROBLEMA_EXCLUIDO`, `PROBLEMA_MESCLADO`; indexado |
| alvo_tipo, alvo_id | texto, inteiro | sobre o que foi a ação (ex.: `ocorrencia`, 12) |
| detalhes | JSONB | o que mudou (antes e depois, origem da mesclagem); nunca senha, token, CPF ou código |
| ip | texto (45) | IP de quem chamou |
| criado_em | data e hora | automático, indexado |

### categoria

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| nome | texto (80) | obrigatório, único |
| descricao | texto (255) | opcional |
| ativa | booleano | padrão verdadeiro |

### ocorrencia (o problema agregado)

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| titulo | texto (120) | obrigatório, mínimo 5 caracteres |
| descricao | texto | obrigatório, mínimo 20 caracteres na criação |
| categoria_id | FK categoria | obrigatório; a categoria deve estar ativa |
| criado_por_id | FK usuario | quem abriu o problema (também é o autor do primeiro reporte); nunca aparece em respostas públicas |
| status | enum `status_ocorrencia` | padrão `ABERTA` |
| endereco | texto (255) | obrigatório |
| bairro | texto (80) | obrigatório, indexado |
| latitude | decimal (9,6) | obrigatório, entre -90 e 90 |
| longitude | decimal (9,6) | obrigatório, entre -180 e 180 |
| criado_em | data e hora | automático |
| atualizado_em | data e hora | automático a cada alteração |
| resolvido_em | data e hora | preenchido ao entrar em `RESOLVIDA` |

Latitude e longitude ficam num índice composto (`ix_ocorrencia_latitude_longitude`). A busca de problemas próximos filtra primeiro por uma caixa (*bounding box*) em volta do ponto, que usa o índice, e depois calcula a distância exata pela fórmula de Haversine no próprio SQL.

### reporte

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| ocorrencia_id | FK ocorrencia | exclusão em cascata, indexado |
| usuario_id | FK usuario | indexado |
| descricao | texto | obrigatório, mínimo 20 caracteres |
| criado_em | data e hora | automático |
| atualizado_em | data e hora | automático a cada alteração |

`UNIQUE (ocorrencia_id, usuario_id)`: a mesma pessoa não conta duas vezes no mesmo problema, mesmo com requisições simultâneas.

### foto

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| reporte_id | FK reporte | exclusão em cascata, indexado |
| nome_arquivo | texto | nome gerado (UUID + extensão) |
| tipo_conteudo | texto | `image/jpeg`, `image/png` ou `image/webp` |
| tamanho_bytes | inteiro | máximo 5 MB |
| criado_em | data e hora | automático |

### historico_status

| Campo | Tipo | Regras |
|---|---|---|
| id | inteiro | chave primária |
| ocorrencia_id | FK ocorrencia | exclusão em cascata, indexado |
| status_anterior | enum `status_ocorrencia` | nulo no registro de criação |
| status_novo | enum `status_ocorrencia` | obrigatório |
| alterado_por_id | FK usuario | obrigatório |
| comentario | texto (500) | opcional; obrigatório ao rejeitar |
| criado_em | data e hora | automático |

## Status do problema

```mermaid
stateDiagram-v2
    [*] --> ABERTA
    ABERTA --> EM_ANALISE
    EM_ANALISE --> EM_ATENDIMENTO
    EM_ATENDIMENTO --> RESOLVIDA
    ABERTA --> REJEITADA
    EM_ANALISE --> REJEITADA
    RESOLVIDA --> [*]
    REJEITADA --> [*]
```

`RESOLVIDA` e `REJEITADA` são estados finais. Qualquer transição fora do diagrama é recusada com 409.

## Observações

- As regras de tamanho mínimo, faixa de coordenadas, limite de fotos e transições de status são aplicadas pela aplicação (schemas e serviços). As unicidades (e-mail, CPF, celular, um reporte por pessoa e problema) também são garantidas pelo banco.
- O nível do termômetro sai do total de reportes e dos limites em `TERMOMETRO_FAIXAS` (padrão `50,100,200`): `VERDE` < 50 ≤ `AMARELO` < 100 ≤ `LARANJA` < 200 ≤ `VERMELHO`.
- Datas são gravadas com fuso horário (UTC).
- Os arquivos das fotos e da foto de perfil não ficam no banco: as tabelas guardam apenas o nome gerado, e o arquivo fica na pasta definida em `UPLOAD_DIR`, que **não** é servida publicamente. Os arquivos saem só por endpoints autenticados.
