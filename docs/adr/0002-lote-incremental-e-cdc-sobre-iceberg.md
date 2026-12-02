# ADR 0002 — O lakehouse ingere por lote incremental e por CDC, sobre Iceberg

- **Status:** Aceito; revisto em 2026-12-02
- **Data:** 2026-10-19
- **Decisores:** Squad Grupo 01 (Leitos SUS-DF)

## Contexto

A E2 pede um lakehouse alimentado pela origem da E1 (insert-only, `wal_level=logical`; [ADR 0001](0001-origem-insert-only-versionada-por-competencia.md)). O lakehouse precisa de formato aberto, de um fluxo de mudanças a partir do OLTP, de semântica de entrega demonstrada e de reprocessamento do dado atrasado.

**Carga de trabalho** (DF e GO, 01/2021 a 08/2026; `medicoes/e2/`):

| Aspecto | Medida |
| --- | --- |
| Volume na origem | 3,73 milhões de internações, 243 mil leitos, 26 mil estabelecimentos; cerca de 200 MB por ano |
| Escrita | uma competência nova: 60.723 internações em 34 s de carga |
| Leitura | analítica, pelo DuckDB; na origem, a pergunta de gestão já levava 7,5 s para um ano |
| Latência tolerada | horas, desde a entrada na origem |

**Restrições:** `docker compose --profile e2 up` numa máquina de 8 CPUs e 5,7 a 7,3 GB; software livre e sem cluster JVM (Spark, Kafka Connect); a equipe domina SQL e Python; o formato precisa ser lido pelo DuckDB.

## Alternativas consideradas

**Ingestão**

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| 0 | **Opção nula: recarga completa agendada** | simples, sem estado | o custo cresce com o volume total (103 s e 1,5 GiB a cada vez) |
| 1 | **Lote incremental** por marca d'água de `id_carga`, reprocessando a janela de 3 meses | custo do incremento (18 s); idempotente | latência do agendamento |
| 2 | **CDC:** Debezium → Redpanda → consumidor Python | latência de segundos | três serviços a mais; snapshot inicial caro e disputando memória |

Kafka com Kafka Connect foi descartado antes de medir: a memória dos dois não cabe na máquina, e o Debezium Server fala a API Kafka do Redpanda sem o Connect.

**Formato**

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| 0 | **Opção nula: Parquet solto** | menos dependências | sem transação, viagem no tempo nem evolução de partição |
| 1 | **Delta Lake** (`delta-rs`, sem JVM) | ecossistema maduro | a partição é física: mudá-la reescreve a tabela |
| 2 | **Iceberg** (`pyiceberg`) | partição oculta; catálogo SQL no mesmo Postgres | `pyiceberg` 0.12 não escreve em fluxo em tabela particionada (`delete` + `append` em bloco) |

## Medição

**1. Ingestão,** carga completa, `scripts/medir_ingestao.sh` (`medicoes/e2/ingestao_2026-10-19.txt`):

| Fase | Tempo | Pico de memória |
| --- | ---: | ---: |
| Lote inicial = opção nula | 103 s | 1.501 MiB |
| Snapshot do CDC (origem inteira) | 919 s | 1.024 MiB, no limite |
| Competência nova: o CDC alcança a origem | 4 s depois da carga | 553 MiB |
| Competência nova: lote incremental | 18 s | 664 MiB |

O consumidor do CDC encostou no limite no fim do snapshot, nas duas máquinas, mesmo com lote menor (50.000 → 20.000 linhas) e filtro de deduplicação mais estreito. O `mem_limit` subiu de `1g` para `1536m`.

**2. Iceberg × Delta,** 696.700 internações de 2024, `python -m lakehouse.medir_iceberg_delta` (`medicoes/e2/iceberg_delta_2026-10-19.txt`):

| | Escrita | Tamanho | Leitura | Partição de mês para ano |
| --- | ---: | ---: | ---: | --- |
| Iceberg | 0,5 s | 13,1 MB | 7,8 ms | **0,01 s, só metadado** |
| Delta | 0,7 s | 16,6 MB | 11,6 ms | **0,42 s, reescreve a tabela** |

A evolução de partição decidiu. A própria E2 precisou mudar a partição de mês para ano, e no Delta a reescrita cresce com a tabela.

**3. Semântica de entrega,** amostra, `scripts/demo_semantica.sh` (`medicoes/e2/semantica_2026-10-19.txt`). Relidos 34.052 eventos desde o offset 0: com deduplicação, 0 gravados e `cdc.*` igual à origem; sem deduplicação, todas as tabelas dobram; a viagem no tempo ao snapshot anterior restaura o estado. O Debezium entrega pelo menos uma vez. O offset vai no mesmo commit do snapshot, e cada lote é deduplicado pela chave: no Iceberg, o resultado é **efetivamente exatamente uma vez**.

## Decisão

Os dois caminhos ficam, com papéis distintos, ambos em **Iceberg**:
- **lote:** é o caminho principal. É o mais barato, é idempotente e é o único que reprocessa a janela de dado atrasado e compacta os arquivos pequenos;
- **CDC:** cobre a latência de segundos. Não é usado para carga inicial nem para reprocessamento em massa;
- **`cdc.*`:** existe em paralelo a `lote.*`, com o mesmo esquema, para medir e reconciliar os dois caminhos;
- o `cdc` fica com `mem_limit: 1536m`.

## Consequências

**O que ganhamos:** o lote atende à latência tolerada, e o CDC demonstra a entrega em segundos que a E2 pede. A mudança de partição custou só metadado. Com dois caminhos no mesmo esquema, dá para reconciliar origem × lote × CDC por carga (`lakehouse/reconciliar.py`).

**O que perdemos:** três serviços e ao menos 1,9 GiB reservados, mais o consumidor (até 1.536 MiB). O SeaweedFS reiniciou duas vezes sob pressão de memória na carga completa. A janela é reprocessada com `delete` + `append`. Os snapshots antigos não expiram sozinhos.

**O que se torna irreversível:** desistir do CDC é barato (parar o serviço, apagar `cdc.*`). Desistir do lote não é: a janela e a compactação teriam de ser reescritas dentro do consumidor.

## Gatilho de revisão

Revisar se ocorrer qualquer uma destas condições:
- a memória do `cdc` passar de **1.536 MiB**. A correção passa a ser compactar manifests durante o snapshot, não subir o limite de novo;
- o SeaweedFS voltar a reiniciar sob carga. Troca-se o armazenamento de objetos;
- uma pergunta da plataforma exigir latência de segundos de forma sistemática. O CDC vira candidato a caminho único;
- o `pyiceberg` escrever em fluxo em tabela particionada. Simplifica-se `lakehouse/janela.py`.

## Revisão em 2026-12-02 (E4)

- **Memória do `cdc`:** não medida de novo. O perfil `e2` não rodou desde 19/10; a E3 e a E4 usam o `e3`, que não sobe o CDC.
- **SeaweedFS:** não disparou no `e3`. Na subida do zero de 02/12, `RestartCount = 0` em todos os serviços.
- **Latência de segundos:** não disparou. O consumidor mais rápido, a fila de regulação, recebe uma vez por dia ([ADR 0005](0005-dado-disponibilizado-por-metricas-publicadas-e-push.md)).
- **`pyiceberg`:** não verificado.
- **Consequência alterada:** o descarte da LGPD expira os snapshots e apaga Parquet e manifestos órfãos. A viagem no tempo passa a ir só até o corte de retenção.
