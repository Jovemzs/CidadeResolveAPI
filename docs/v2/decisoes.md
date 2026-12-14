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
