# ADR 0001 — A origem OLTP é insert-only e versionada por competência

- **Status:** Aceito; revisto em 2026-12-02
- **Data:** 2026-10-13
- **Decisores:** Squad Grupo 01 (Leitos SUS-DF)

## Contexto

A pergunta de gestão compara cinco anos de ocupação por semana e região de saúde. As fontes do DATASUS chegam como **retratos periódicos**. O SIH/SUS (RD) traz uma linha por AIH paga, por UF e competência: 65% das AIHs chegam no mês da saída, 99,5% em até 3 meses, e a longa permanência reaparece a cada mês cobrado. O CNES (ST e LT) traz o retrato mensal completo do cadastro e dos leitos. A E2 (CDC) e a E3 (variação lenta) dependem desse histórico.

**Carga de trabalho** (DF e GO, 01/2021 a 07/2026; detalhes em [Caracterização da carga](../e1/05-caracterizacao-da-carga.md)):

| Aspecto | Medida |
| --- | --- |
| Volume | 3,67 milhões de internações, 240 mil linhas de leito, 26 mil estabelecimentos; 1,16 GB |
| Escrita | lote mensal: cerca de 55 mil internações, 3,5 mil leitos e 840 versões de cadastro |
| Leitura | analítica, por semana, região e CID sobre anos completos; pontual por hospital |
| Latência tolerada | horas; o dado já chega com 1 a 3 meses de atraso |

**Restrições:** `docker compose up` numa máquina de 8 CPUs e 6 GB; software livre; a equipe domina SQL e Python; licença CC BY-ND 3.0; AIH é dado de saúde (LGPD); Postgres pronto para CDC (`wal_level=logical`).

## Alternativas consideradas

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| 0 | **Opção nula: espelhar os arquivos** como vieram | trivial; guarda tudo | repete o cadastro inteiro todo mês; sem chave natural; toda análise recalcula diferenças |
| 1 | **CRUD com upsert** por chave de negócio | menor volume; estado atual direto | apaga o passado: leitos anteriores, mudanças de gestão, competência de chegada |
| 2 | **Híbrido:** cadastro em CRUD, fatos insert-only | cadastro pequeno; série de fatos mantida | perde a história do cadastro, a que compara um hospital antes e depois de mudar de gestão |
| 3 | **Insert-only versionado por competência** | histórico preservado; CDC e SCD diretos; republicação vira nova carga | mais volume; o estado atual exige filtrar a versão mais recente |

## Medição

Com os dados reais carregados; as alternativas 1 e 2 foram montadas em tabelas temporárias. Para reproduzir: `docker compose exec -T postgres psql -U leitos -d leitos < sql/adr/0001_medicao.sql`. Resultado em `sql/adr/resultados/0001_2026-10-13.txt`.

| Linhas guardadas | Espelho (0) | CRUD (1) | Insert-only (3) |
| --- | ---: | ---: | ---: |
| CNES-ST (estabelecimentos) | 1.278.737 | 26.048 | 56.967 |
| CNES-LT (leitos) | 240.132 | 4.471 | 240.132 |
| SIH-RD (internações) | 3.670.019 | 3.612.699 | 3.669.874 |

O CRUD (e, no cadastro, o híbrido) apagaria:
- 4.871 mudanças de cadastro, 44 delas de gestão municipal ↔ estadual;
- 235.661 retratos de leito de competências anteriores;
- 57.175 registros de longa permanência;
- a competência de chegada de 1.194.613 internações.

Consultar o estado atual custa mais no insert-only, com mediana de 5 execuções: de 0,04 contra 0,02 ms (cadastro de um hospital) a 209 contra 6 ms (leitos SUS por UF).

## Decisão

A origem é **insert-only e versionada por competência**:
- trigger rejeita `UPDATE` e `DELETE`;
- o cadastro ganha versão nova só quando algum atributo muda;
- cada linha guarda a data do evento, a competência e a data de ingestão;
- a republicação de uma competência entra como carga nova, e as visões `*_vigente` mostram a mais recente.

A origem fica normalizada (região, CID e município são referências). A desnormalização é papel da E3.

## Consequências

**O que ganhamos:** as perguntas de histórico e o "o que se sabia em cada mês" ([Histórico da origem](../e1/06-historico-da-origem.md)); o represamento mensurável, que fixou a janela de maturidade em 3 meses; o CDC lendo só inserções e o SCD partindo de `estabelecimento_versao`. No cadastro, guardamos 4,5% das linhas do espelho.

**O que perdemos:** 2,2 vezes as linhas do CRUD no cadastro e 54 vezes nos leitos; estado atual de 11 a 34 vezes mais caro; toda consulta precisa das visões `*_vigente`; o fechamento de um estabelecimento não é registrado (a última versão segue vigente); o ruído da fonte vira versão (799 numa só competência, 12/2022).

**O que se torna irreversível:** do insert-only sempre se obtém o CRUD (a medição saiu de um `DISTINCT ON`). Do CRUD não se recupera o que foi sobrescrito.

## Gatilho de revisão

Revisar se ocorrer qualquer uma destas condições:
- o banco passar de **10 GB** no recorte DF e GO (hoje 1,16 GB, crescendo cerca de 200 MB por ano);
- uma consulta de estado atual passar de **1 s** de mediana com índice (hoje no máximo 209 ms);
- o histórico no Iceberg (viagem no tempo) cobrir as perguntas de histórico, tornando redundante guardá-lo na origem;
- o descarte por prazo (acrescentado na E4) precisar de outra tabela além de `internacao` e das rejeições, ou de frequência maior que anual.

## Revisão em 2026-12-02 (E4)

- **10 GB e 1 s:** não medidos de novo; valem os números da E1.
- **Iceberg:** não disparou, e ficou menos provável. O descarte da LGPD expira os snapshots e apaga os arquivos antigos, então a viagem no tempo deixa de cobrir o período descartado.
- **Exceção registrada:** a migração `0010` criou `lgpd.descartar_origem(corte)`. Ela apaga `internacao` e as rejeições do SIH anteriores ao corte de retenção (5 anos completos mais o corrente), com a trigger desligada só dentro da própria transação, e cada descarte fica em `lgpd.descarte`. Fora do descarte por prazo, nenhuma linha é corrigida ou sobrescrita ([LGPD](../e4/02-lgpd.md)).
