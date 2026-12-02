# ETL reverso: alertas para a Central de Regulação

O painel responde à pergunta de gestão para quem abre o painel. A Central de Regulação trabalha numa fila: alguém pega o caso, decide e encerra. O ETL reverso leva a métrica tratada, a semana em que um hospital ou uma região passou de 85% de ocupação, para essa fila, onde alguém age. Fora da plataforma, o número continua o mesmo do painel.

## O caminho

```
consumo.ocupacao_semana_regiao ──┐
consumo.ocupacao_semana_estabelecimento ──┤  (acima_de_85, últimas 8 semanas com dado)
consumo.metrica_definicao (limiar, fórmula)┘
        │  login etl_reverso (migração 0013)
        ▼
reverso/enviar.py  ── asset alertas_regulacao do Dagster, depois de publicar_consumo
        │  POST /alertas  (JSON, Bearer token)       cada tentativa → reverso.envio
        ▼
regulacao  ── fila da Central de Regulação: outro serviço, banco próprio (SQLite)
        │
        ▼
regulador: GET /  → assume, encerra
```

- **Destino.** `regulacao` é um serviço separado no perfil `e3`, porta 8600. Tem banco próprio, fora do warehouse. Ele não lê o `consumo` e não sabe calcular ocupação: recebe alertas prontos e guarda o andamento que o regulador registra (aberto, assumido, encerrado). É o sistema operacional do enunciado. Não é uma tabela que ninguém lê, porque a fila é a tela de trabalho de alguém.
- **Origem.** O asset lê só o que a [camada semântica](03-camada-semantica.md) publicou: `ocupacao`, `acima_de_85`, `leitos_sus`, `leitos_ocupados_estimados`, `provisoria` e, do catálogo, o limiar e a fórmula. O ETL reverso não tem fórmula, então não existe "o painel calcula de um jeito e o ETL reverso de outro".
- **Chave.** `nível|região[/CNES]|semana`. A semana provisória vai marcada, porque a AIH daquele mês ainda pode chegar.

## As decisões que o enunciado pede

| Pergunta | Decisão | Por quê |
| --- | --- | --- |
| Empurra ou o destino puxa? | **Empurra.** O Dagster chama a API da fila. | A plataforma sabe quando o consumo mudou (fim de `publicar_consumo`). Se a fila puxasse, ela precisaria de login no warehouse e conheceria o esquema do `consumo`: a fronteira entre os sistemas ficaria no banco, e não no contrato da API. |
| Com que frequência? | **Uma vez por dia**, no job `pipeline_analitico` (06:00), logo depois da publicação. | O consumo é refeito uma vez por dia e o SIH é mensal. Enviar mais vezes repetiria o mesmo dado. Também há o job `enviar_alertas`, para reenviar à mão. |
| E se o destino estiver fora do ar? | **3 tentativas** (`RetryPolicy`, espera de 5 s e 15 s). Esgotadas, o asset falha e aparece vermelho no Dagster. O `consumo`, o painel e o `freshness` não esperam a fila. A rodada seguinte reenvia. | Cada envio leva a janela inteira, e a fila é idempotente pela chave. Uma rodada perdida é coberta pela próxima, sem fila de pendências para administrar. O `orquestrador` não depende da fila no Compose: o ETL reverso tem de aguentar o destino caído. |
| E se o número mudar depois? | Reenviar atualiza os números e **preserva o andamento**. Uma semana da janela que deixou de passar do limiar (AIH atrasada que muda a conta, por exemplo) vira **retirada pela fonte**. | O regulador não perde o que já fez, e não fica um alerta que a plataforma já não sustenta. |
| Até onde vai para trás? | As **últimas 8 semanas com dado** (`REVERSO_JANELA_SEMANAS`). | Fila de trabalho não é histórico. Cinco anos de semanas despejados na fila seriam ruído; o histórico está no painel. |

Cada tentativa, com sucesso ou não, vira uma linha em `reverso.envio`: quando, janela, quantos alertas, o que a fila respondeu e o erro. O `etl_reverso` só insere ali, não apaga nem reescreve.

## Privilégio mínimo

| Quem | Pode | Não pode |
| --- | --- | --- |
| `etl_reverso` (Postgres) | ler `ocupacao_semana_regiao` e `ocupacao_semana_estabelecimento` (todas as regiões: a Central regula o DF inteiro), `dim_regiao_saude` e `metrica_definicao`; inserir em `reverso.envio` | ler causas, o fato por AIH ou a origem; apagar o próprio registro |
| ETL reverso → fila | `POST /alertas` com o token `REGULACAO_TOKEN` (sem ele, 401) | ler ou mudar o andamento do regulador |
| fila | guardar o que recebe | conectar no warehouse (não tem login) |

A fila não recebe dado pessoal: cada alerta é um agregado de hospital ou região por semana. O formulário do regulador, na operação real, ficaria atrás do login da SES. Na demonstração ele é aberto, e o token protege só a entrada de dados.

## Demonstração

Com o perfil `e3` no ar:

```bash
scripts/demo_etl_reverso.sh
```

O script envia com a fila no ar e assume um alerta como regulador. Depois derruba a fila (`docker compose stop regulacao`), envia de novo, religa a fila, reenvia e confere. A saída vai para `medicoes/e4/etl_reverso_AAAA-MM-DD.txt`. A fila fica em <http://localhost:8600>.

Na amostra (DF, 01/2025), medição de 02/12/2026:

| Etapa | Resultado |
| --- | --- |
| 1. envio | 2 alertas (hospital DOMED, semanas de 06/01 e 13/01, 86,7%), 2 novos |
| 2. regulador | assumiu o alerta de 13/01 |
| 3. fila fora do ar | Dagster: tentativa 1, espera de 5 s, tentativa 2, espera de 15 s, tentativa 3, falha; 3 linhas com falha em `reverso.envio` |
| 4. fila de volta | 2 alertas, 0 novos, 2 atualizados |
| 5. conferência | 2 chaves distintas; ocupação, leitos SUS e leitos ocupados iguais ao `consumo` em 2 de 2; o alerta assumido continua assumido |
| 6. limiar a 50% e de volta a 85% pelo job diário inteiro | 33 alertas (31 novos); depois 2 atualizados e **31 retirados**, com o assumido preservado |

Também verificado: o envio sem token ou com token errado recebe 401. O controle de acesso dá 28 de 28, com 6 verificações do `etl_reverso`. Os 58 testes unitários passam, 6 deles da fila. A migração `0013` vai e volta sem resto.

## Alternativas

Comparadas e medidas no [ADR 0005](../adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md):

- **O destino puxa** de uma API ou de uma visão no `consumo`. Pede login da fila no warehouse e acopla a fila ao esquema.
- **Opção nula: CSV agendado** numa pasta compartilhada. Basta a quem só lê, mas não devolve o andamento, não reenvia com segurança e não diz se a outra ponta recebeu.
- **Gravar numa tabela do Postgres** que a fila leria. Seria "um SELECT que grava numa tabela", que o enunciado descarta se nenhuma aplicação a usa. Aqui ela seria usada, mas a fronteira entre os sistemas continuaria no banco.

## Limites conhecidos

- A fila é uma demonstração: SQLite, sem login do regulador e sem notificação (e-mail, mensagem). O contrato (`POST /alertas` idempotente por chave, com janela) é o que um sistema real da SES receberia.
- Rodar um job do Dagster em processo logo depois de o orquestrador subir, antes de o daemon criar o armazenamento, corrompeu o banco de agendas do Dagster no teste. O script de demonstração espera a interface responder. A agenda diária não tem esse risco, porque roda no próprio daemon.
