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
