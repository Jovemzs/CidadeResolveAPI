# 7. Resultados, impacto e melhorias

## 1. Como a solução ataca cada causa do problema

Em [01-problema.md](01-problema.md) foram identificadas quatro causas. A tabela mostra o que o sistema faz contra cada uma e como dá para verificar.

| Causa | O que o CidadeResolve faz | Como verificar |
|---|---|---|
| Canais dispersos e informais | Um único ponto de registro (site e API) com campos padronizados: categoria, endereço, bairro, ponto no mapa e fotos | Toda ocorrência tem os mesmos campos obrigatórios; dados fora do padrão são recusados com mensagem explicando o motivo |
| Falta de um ciclo de vida definido | Cinco situações com fluxo fixo (Aberta → Em análise → Em atendimento → Resolvida, ou Rejeitada); transições fora do fluxo são bloqueadas | A linha de andamento no detalhe mostra ao cidadão em que etapa está; 25 testes automatizados cobrem as transições |
| Falta de registro das mudanças | Histórico com quem mudou, quando e por quê; comentário obrigatório para rejeitar | Qualquer pessoa consulta o histórico, sem login |
| Dados não estruturados | Dados no PostgreSQL, prontos para consulta | Painel com totais por situação, categoria e bairro, taxa de resolução e tempo médio |
| (v2) Avisos repetidos sem peso | Problema agregado: reportes do mesmo problema se somam e o termômetro mostra a pressão popular | Contador e nível em cada cartão e no mapa; painel com os problemas abertos mais reportados |
| (v2) Mesma pessoa contando várias vezes | CPF e celular únicos, celular verificado, um reporte por pessoa por problema garantido no banco | Teste com 8 envios simultâneos da mesma pessoa resulta em 1 reporte; Postman recebe 409 `REPORTE_DUPLICADO` |

## 2. Impacto esperado

**Para o cidadão**

- Registrar um problema leva poucos minutos e pode ser feito do celular, com foto e localização.
- Não precisa mais perguntar "e aí, alguém viu?": a página da ocorrência mostra a etapa, as datas e os comentários da equipe.
- Antes de registrar, o sistema mostra os problemas iguais a até 50 m e oferece "Reportar também": o aviso soma ao dos vizinhos em vez de se perder como duplicata.
- Vê quantas pessoas reportaram e quanto tempo o problema está aberto, o que dá argumento concreto para cobrar.
- A transparência é pública: o histórico e a lista podem ser consultados por qualquer pessoa, sem conta.

**Para o gestor**

- Uma lista única, filtrável por bairro, categoria e situação, no lugar de mensagens espalhadas.
- Números prontos para decidir prioridades: quais problemas abertos têm mais reportes, qual bairro concentra mais reclamações, quanto tempo leva para resolver, que parte das demandas foi resolvida.
- Cada reporte traz foto e descrição próprias, com o nome abreviado e o bairro de quem reportou, sem expor CPF, e-mail ou celular.
- Regras que evitam erros: não dá para pular etapas, nem rejeitar sem justificativa.

**Indicadores para medir o impacto em uso real**

| Indicador | Onde ver | Sinal de melhora |
|---|---|---|
| Taxa de resolução | Painel do gestor | Aumenta ao longo dos meses |
| Tempo médio de resolução | Painel do gestor | Diminui |
| Ocorrências aguardando solução | Painel do gestor | Não acumula |
| Concentração por bairro | Painel do gestor | Orienta onde agir primeiro |
| Problemas no vermelho ainda abertos | Painel do gestor (por nível do termômetro) | Diminui |
| Média de reportes por problema | Painel do gestor | Sobe no começo (menos duplicatas soltas) e estabiliza |
| Nota de usabilidade (SUS) | [06-testes.md](06-testes.md), seção 4 | Acima de 68 |

## 3. Limitações conhecidas

| Limitação | Por que existe | Contorno atual |
|---|---|---|
| **Validar o CPF não prova que ele pertence a quem se cadastrou** | Os dígitos verificadores só dizem que o número é bem formado. Sem consulta à Receita ou login gov.br, alguém pode usar o CPF de outra pessoa | O celular confirmado por código e a unicidade de CPF e celular encarecem contas falsas, mas não as impedem. Se o dono real tentar se cadastrar, recebe 409 e precisa de atendimento (não há fluxo de contestação) |
| O SMS é simulado | Não há provedor de SMS no protótipo | O código vai para o log da API; em `AMBIENTE=dev` volta também na resposta (`codigo_dev`). Em produção (`AMBIENTE=producao`) não volta. A interface `EnvioSms` permite trocar por um provedor real |
| Um chip pré-pago por conta ainda permite várias contas | Celular confirma posse do número, não identidade | Limites de reenvio e tentativas tornam a fraude em escala mais lenta |
| Termômetro por número absoluto | Não há base confiável de moradores por bairro | Faixas configuráveis em `TERMOMETRO_FAIXAS` |
| Fotos se perdem no Render gratuito a cada novo deploy | O disco do plano gratuito é temporário | No ambiente local as fotos ficam em volume do Docker; o armazenamento está isolado numa interface (`ArmazenamentoFotos`), pronto para trocar |
| Trocar `CPF_PEPPER` ou `CPF_CHAVE` torna os CPFs guardados inúteis | O hash e a cifra dependem desses segredos | Os segredos são gerados uma vez no Render e nunca trocados; não há rotação de chave |
| Fotos não passam por moderação | Fora do escopo | Fotos são privadas: só o autor e o gestor as veem |
| Sem aviso ao cidadão quando o status muda | Fora do escopo do protótipo | O cidadão acompanha pela página "Meus reportes" |
| Serviço gratuito "dorme" após inatividade | Regra do plano gratuito do Render | Acessar `/saude` antes de usar |
| Teste de performance feito só no ambiente local | Evitar esgotar o plano gratuito | Mesmo script pode ser rodado contra o Render |

Os controles de segurança, com o risco que sobra em cada um, estão em [10-seguranca.md](10-seguranca.md).

## 4. Próximos passos

Ordenados por impacto para o usuário em relação ao esforço. Os itens de 1 a 10 ficaram fora da v2 de propósito.

| Prioridade | Melhoria | Benefício | Esforço |
|---|---|---|---|
| 1 | Guardar fotos em armazenamento de objetos (S3, Cloudinary) | Fotos persistem em produção | Baixo: basta uma nova classe de `ArmazenamentoFotos` |
| 2 | SMS real (provedor como Zenvia ou Twilio) | Verificação do celular de verdade | Baixo: nova classe de `EnvioSms` |
| 3 | Notificar por e-mail quem reportou, a cada mudança de status | Retorno ativo, sem precisar entrar no site | Médio |
| 4 | *Refresh token* e segundo fator (2FA) para o gestor | Sessões curtas sem pedir senha a toda hora; conta do gestor protegida contra senha vazada | Médio |
| 5 | Exportar e excluir os próprios dados (LGPD) | Direitos do titular atendidos pelo próprio site | Médio |
| 6 | Moderação e denúncia de reportes e fotos | Remove conteúdo abusivo | Médio |
| 7 | Dossiê em PDF do problema (fotos, reportes, linha do tempo) | Documento para levar à prefeitura ou à imprensa | Médio |
| 8 | Termômetro proporcional aos moradores do bairro | 50 reportes pesam diferente num bairro de 500 e num de 50 mil | Médio: precisa de base populacional confiável |
| 9 | Integração com o sistema da prefeitura (156, ouvidoria) | O problema chega a quem resolve sem intermediário | Alto: depende de convênio |
| 10 | Cliente instalável (.exe) | Uso fora do navegador | Alto; o site já funciona no celular |
| 11 | Mapa de calor no painel do gestor | Mostra visualmente onde os problemas se concentram | Médio |
| 12 | Prazo esperado por categoria, com alerta de atraso | Cobra o cumprimento de prazos | Médio |
| 13 | Avaliação do atendimento pelo cidadão após a resolução | Mede a satisfação com o serviço | Baixo |

## 5. Coleta de feedback dos usuários

Para aprimorar o sistema com base em quem usa:

1. **Teste de usabilidade** com 3 a 5 pessoas, usando o roteiro de tarefas e o questionário SUS de [06-testes.md](06-testes.md). Registrar onde cada pessoa travou.
2. **Perguntas abertas** ao final do teste:
   - O que foi mais fácil?
   - O que foi mais difícil ou confuso?
   - Faltou alguma informação na página da ocorrência?
   - Você usaria isso no seu bairro? Por quê?
3. **Formulário online** (por exemplo, Google Forms) com as mesmas perguntas, divulgado com o link do sistema publicado.
4. **Transformar o feedback em melhorias**: cada dificuldade relatada por mais de uma pessoa vira um item da lista de melhorias, com a prioridade revista.

### Registro do feedback

| Data | Quem (perfil) | O que relatou | Melhoria gerada |
|---|---|---|---|
| | | | |
