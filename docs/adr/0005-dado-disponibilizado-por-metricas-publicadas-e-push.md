# ADR 0005 — O dado sai por métricas publicadas no consumo e por ETL reverso que empurra

- **Status:** Aceito
- **Data:** 2026-12-02
- **Decisores:** Squad Grupo 01 (Leitos SUS-DF)

## Contexto

A E4 entrega o dado para dois usos: o painel do gestor da SES-DF, que pergunta quais semanas passaram de 85% e por quais causas, e a Central de Regulação, que precisa agir na semana crítica. Duas telas mostrando a mesma ocupação com valores diferentes tiram a autoridade da plataforma. Até a E3, a fórmula estava escrita à mão em 7 lugares, espalhados por 4 arquivos.

**Carga de trabalho:**

| Aspecto | Medida |
| --- | --- |
| Volume no consumo | amostra: 702 linhas nas 8 tabelas do painel (45 KiB). Série DF e GO: 7.500 semanas × região, 128.515 linhas de causa (E3) |
| Atualização | a fonte é mensal; o consumo é refeito uma vez por dia (SLA de 24 h) |
| Consumidores | 4, cada um com login próprio: painel, fila de regulação, gestor regional (só a sua região, RLS) e analista (fato generalizado) |
| Ação na ponta | a fila tem de devolver o andamento (assumido, encerrado) e aguentar o destino fora do ar |

**Restrições:** máquina de 8 CPUs e cerca de 6 GB; software livre; nada por AIH sai da plataforma (LGPD); a equipe domina SQL, dbt e Python.

## Alternativas consideradas

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| A | **Opção nula: CSV agendado.** O dbt exporta, todo dia, as tabelas do painel e a janela de alertas para uma pasta compartilhada | o mais barato de todos; não há serviço, login nem API; quem só lê fica bem atendido | o arquivo não tem recorte por região; a ponta não diz se recebeu e não devolve o andamento; um reenvio não se deduplica sozinho |
| B | **Métricas em ferramenta (MetricFlow) e o destino puxa** | métrica declarada em YAML, consultada por qualquer combinação de dimensão e período | consulta o DuckDB, sem papéis nem RLS; a fila precisa de login no warehouse e passa a depender do esquema |
| C | **Macros dbt, tabelas de métrica publicadas no `consumo` e ETL reverso que empurra** | uma fórmula, testada no `dbt build`; os consumidores leem com a RLS que já existe; a fila recebe por um contrato de API | combinar anos fica no consumidor (`painel/metricas.py`); mais um serviço (a fila); a linhagem das fontes é declarada à mão |
| D | **Visões escritas à mão no Postgres** | consulta flexível no próprio `consumo` | a publicação recria as tabelas, e a visão dependente impede o `DROP TABLE`; a fórmula ficaria fora dos testes do dbt |

## Medição

Na amostra (DF, 01/2025), com o perfil `e3` subido do zero, rodando `scripts/medir_disponibilizacao.sh`. Saída em `medicoes/e4/disponibilizacao_2026-12-02.txt`; o restante está em `medicoes/e4/camada_semantica_*` e `etl_reverso_*`.

| Pergunta | Medida |
| --- | --- |
| A fórmula num lugar só? | eram 7 ocorrências em 4 arquivos; agora são 0 fora de `macros/metricas.sql`. Trocar só a variável do limiar para 0,5 mudou juntos as tabelas semanais, as anuais, o catálogo e o painel. Com 0,85, os números publicados foram iguais byte a byte aos de antes |
| CSV agendado (A) | as tabelas do painel exportam em **2,2 ms** (45 KiB); a janela de alertas em 0,4 ms. O arquivo de hospitais tem as **7 regiões**; o `gestor_central`, lendo no banco, vê **1** |
| O destino puxa (B) | a consulta da janela leva **0,3 ms**, mas exige um login da fila no Postgres |
| O ETL reverso empurra (C) | um envio completo leva **26,8 ms** (mediana de 5). Alertas novos por envio: 2, 0, 0, 0, 0. Com a fila fora do ar: 3 tentativas (espera de 5 s e 15 s) e falha registrada; o reenvio seguinte não duplica e preserva o "assumido" |
| MetricFlow (B) | instala sem conflito com as versões fixadas (+10 pacotes, +34 MB). O impedimento não é instalação: ele consulta o DuckDB, que não tem a RLS |
| Visão à mão (D) | com uma visão sobre `ocupacao_semana_regiao`, a publicação falha: `cannot drop table ... because other objects depend on it` |

Todas as opções são rápidas nesse volume, então custo não decide. O que separa as alternativas é o que cada uma preserva: a RLS, a definição única e o retorno da ponta.

## Decisão

As métricas são definidas uma vez, em macros do dbt (`transformacao/macros/metricas.sql`), e publicadas no `consumo` como tabelas semanais, tabelas anuais e o catálogo `metrica_definicao`. Painel, gestor e analista leem do warehouse com os papéis e a RLS das migrações 0009 a 0013. A fila da Central de Regulação recebe por **empurrão**: o asset `alertas_regulacao` do Dagster roda uma vez por dia, depois da publicação, e manda a janela das últimas 8 semanas, de forma idempotente, com 3 tentativas. Os detalhes estão em [Camada semântica](../e4/03-camada-semantica.md) e [ETL reverso](../e4/04-etl-reverso.md).

## Consequências

**O que ganhamos:** a mesma ocupação no painel, na fila e no SQL do gestor, conferida por teste; o recorte por região vale em todo lugar que lê o dado; a fila diz o que recebeu e guarda o andamento; com o destino fora do ar, a perda é de no máximo um dia, sem duplicar alertas.

**O que perdemos:** consulta livre por dimensão (só existem os grãos semanal e anual, e qualquer outro pede um modelo novo); a regra de juntar anos fica escrita em `painel/metricas.py`, fora do dbt; um serviço a mais para manter (a fila); a linhagem anterior ao dbt é declarada no `meta` das fontes, não capturada em execução; quem só quer ler um arquivo precisa de um login.

**O que se torna irreversível:** o contrato de `POST /alertas` (chave `nível|lugar|semana`, janela, retirado pela fonte). Mudá-lo exige mudar a fila junto. Trocar macros por MetricFlow mais tarde é barato: as tabelas e os testes continuam, muda só quem calcula.

## Gatilho de revisão

Revisar se ocorrer qualquer uma destas condições:

- **3 ou mais pedidos de métrica** num grão que não existe (mês, tipo de unidade, faixa etária) em um semestre: a consulta livre passa a valer o MetricFlow, com a RLS resolvida antes;
- a fila precisar de alerta **mais de uma vez por dia**, ou um envio passar de **10 s** (hoje 26,8 ms com 2 alertas): envio por evento, depois de cada publicação, ou incremental;
- **mais de 2 falhas seguidas** do envio em `reverso.envio` num mês: o destino passa a puxar de uma API da plataforma;
- surgir um consumidor que **só lê**, nunca devolve andamento e não precisa de recorte por região: para ele, a opção nula (CSV agendado) basta, e deve ser usada.
