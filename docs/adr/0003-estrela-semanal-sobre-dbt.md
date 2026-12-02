# ADR 0003 — Estrela semanal, construída com dbt, publicada no Postgres

- **Status:** Aceito; revisto em 2026-12-02
- **Data:** 2026-11-04
- **Decisores:** Squad Grupo 01 (Leitos SUS-DF)

## Contexto

A pergunta da E1 pede as semanas de 2021 a 2025 em que a ocupação estimada (paciente-dia ÷ leitos SUS × 7) passou de 85% em cada região de saúde do DF, e os capítulos da CID nesse excesso. A consulta L4 calcula isso na origem e leva **6,4 s para um único ano**, porque espalha cada internação em dias ([caracterização da carga](../e1/05-caracterizacao-da-carga.md)). A E2 deixou o dado em `lote.*`, o caminho que reprocessa o dado atrasado ([ADR 0002](0002-lote-incremental-e-cdc-sobre-iceberg.md)).

| Aspecto | Medida |
| --- | --- |
| Leitura que a pergunta repete | expansão de paciente-dia na origem: 6,4 s para 2024 |
| Grão da resposta | região × semana ISO; região × semana × capítulo da CID |
| Latência tolerada | horas; a fonte é mensal |
| Máquina | 8 CPUs, cerca de 6 GB; o perfil `e3` não sobe o CDC |

**Restrições:** software livre, SQL e Python, o DuckDB 1.5.6 da imagem, e a amostra (DF, 01/2025) sobe sem rede.

## Alternativas consideradas

**Modelo**

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| 0 | **Tabela única no grão paciente-dia × CID** | uma consulta, sem junção | o leito não tem CID; o volume explode, e a pergunta é semanal |
| 1 | **Data Vault** | aguenta uma terceira fonte sem reescrever o fato | SIH e CNES já foram conciliados na E1; o hub não responde semana e região |
| 2 | **Estrela no grão da semana**, com o estabelecimento em variação lenta | o painel lê a linha que a pergunta pede; o cadastro novo não reescreve o passado | dois fatos; o paciente-dia segue na transformação, sem ser publicado |

**Ferramenta**

| | Alternativa | Prós | Custos |
| --- | --- | --- | --- |
| 0 | **Opção nula: um SQL no cron** (`sql/e3/opcao_nula.sql`, a L4 na origem) | nenhum projeto a mais | sem camada nem teste; o `DISTINCT ON` usa a gestão de hoje para toda a série |
| 1 | **SQLMesh** | declarativo, com plano e teste | a equipe não tem projeto SQLMesh; o DuckDB da imagem já é o motor do dbt-duckdb |
| 2 | **dbt (dbt-duckdb)** | camadas, testes de esquema e singulares, grafo | mais um processo; o mart é copiado para o Postgres |

O orquestrador segue a mesma conta: a opção nula é o cron, e o Dagster acrescenta agenda, retry de uma etapa e backfill por ano.

## Medição

**Amostra** (perfil `e3`, 11/11; `medicoes/e3/amostra/`): 20.995 internações, 122.450 paciente-dias e 28 semanas. O `dbt build` levou 6,5 s. A opção nula na origem levou 1,0 s. Ler a semana no mart levou 0,5 ms, e agregar o paciente-dia já materializado, 4,0 ms. Antes, com 20 AIHs sintéticas, a versão de cadastro vigente em janeiro (gestão M) não foi trocada pela de março (`medicoes/e3/granularidade_2026-11-04.txt`).

**Série completa**, DF e GO (`medicoes/e3/granularidade_2026-11-11.txt`, `explain_*.txt`):

| Medida | Valor |
| --- | ---: |
| Internações no fato | 3.796.467 |
| Paciente-dias (não publicados) | 19.091.193 |
| Semanas × região / semanas acima de 85% | 7.500 / 207 |
| Ler as semanas acima de 85% no Postgres | 41,8 ms |
| Agregar o paciente-dia já materializado | 177 ms |
| Opção nula na origem | 55,5 s (206 semanas: usa o cadastro de hoje) |
| `dbt build` | 21,4 s |

O primeiro build da série falhou no `teste_serie_completa`: o DF ficou sem cadastro em 2023–2024 e 122 semanas passaram de 500%. O loader descartava versões anteriores à da amostra. `loader.repor_versoes` repôs 7.623 versões.

Índice `(cnes, dt_saida)`: na amostra, 2,51 ms com varredura contra 1,16 ms com índice. Na série, com cerca de 132 mil linhas no CNES filtrado, a varredura paralela (204,5 ms) ganhou do índice (376,0 ms).

## Decisão

Estrela no grão da semana, construída com dbt em três camadas sobre `lote.*` e publicada no schema `consumo`. O paciente-dia fica como view. O estabelecimento é variação lenta tipo 2, ligada pelo mês da saída. O Dagster agenda, repete a publicação que falha e preenche um ano por vez.

## Consequências

**O que ganhamos:** a pergunta é respondida em 41,8 ms em vez de 55,5 s; uma gestão que muda em março não altera janeiro (`teste_scd_sem_sobreposicao`); a L4 fica no repositório como o plano da origem, para comparar; SLA de 24 h com agenda às 06:00.

**O que perdemos:** dois fatos e uma cópia do mart no Postgres; o perfil `e3` não sobe o CDC; o grão é fixo na semana. O loader passou a gravar a primeira competência conhecida mesmo quando uma versão futura tem os mesmos atributos.

**O que se torna irreversível:** o modelo é barato de mudar, porque qualquer grão sai de `int_paciente_dia`. Caro é o contrato com quem lê o `consumo`: na E4, o painel, a fila de regulação e os papéis com RLS dependem dos nomes e do grão das tabelas semanais.

## Gatilho de revisão

Revisar se ocorrer qualquer uma destas condições:
- o `dbt build` da série passar de **10 min** (hoje 21,4 s) ou o `transformar` encostar no `mem_limit` de 2 GB. Nesse caso, entra a materialização incremental;
- ler as semanas acima de 85% passar de **1 s** (hoje 41,8 ms);
- `consumo.controle_freshness` ficar fora do SLA em **mais de 2 dias num mês**;
- uma pergunta de gestão exigir grão diário ou por tipo de leito (a AIH não diz que tipo de leito ocupou);
- **reconstruir o consumo pelo backfill der contagem diferente da construção completa.**

## Revisão em 2026-12-02 (E4)

- **O último gatilho disparou e foi corrigido.** Na amostra, esvaziar o consumo e reconstruí-lo ano a ano (`orquestracao.demo_backfill`) deixava 14.970 AIHs em vez de 20.995. Os anos vinham só das semanas com leito, e as 6.025 AIHs de 01/2025 com saída em 2024 ficavam de fora, assim como as causas de 2024. Na série, o caso equivalente seriam as saídas de 2020. O backfill de um ano só não perdia nada. A correção: a lista de anos vai do primeiro dia de internação à última saída, e as partições do Dagster começam em 2020 (`medicoes/e4/backfill_ano_2026-12-02.txt`).
- Os outros gatilhos não foram medidos de novo na série; na amostra, o build tem 142 passos.
- A E4 pôs a camada semântica sobre esta estrela ([ADR 0005](0005-dado-disponibilizado-por-metricas-publicadas-e-push.md)), sem mudar nenhum número publicado.
