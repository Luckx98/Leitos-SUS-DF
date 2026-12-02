# Entrega 4 — plataforma governada

A E4 fecha a plataforma: quem lê o quê, o que é dado pessoal, de onde vem cada número do painel e para onde ele volta.

## Onde está cada requisito

| Requisito da E4 | Onde está | Evidência no repositório | Situação |
| --- | --- | --- | --- |
| Consumo duplo: painel e camada semântica | [Camada semântica](03-camada-semantica.md) | `transformacao/macros/metricas.sql`, `transformacao/models/marts/metricas/`, `consumo.metrica_definicao`, `painel/metricas.py`, `alembic/versions/0012_camada_semantica.py`, `medicoes/e4/camada_semantica_*.txt` | pronto |
| ETL reverso | [ETL reverso](04-etl-reverso.md) | `reverso/enviar.py`, `regulacao/`, asset `alertas_regulacao` em `orquestracao/definicoes.py`, `alembic/versions/0013_etl_reverso.py`, `scripts/demo_etl_reverso.sh`, `medicoes/e4/etl_reverso_*.txt` | pronto |
| Catálogo e linhagem | [Catálogo e linhagem](05-catalogo-e-linhagem.md), [linhagem gerada](linhagem.md), [catálogo do dbt](https://luckx98.github.io/Leitos-SUS-DF/dbt/) | `transformacao/models/staging/_fontes.yml` (meta), `transformacao/models/_exposicoes.yml`, `transformacao/models/_colunas.md`, `governanca/linhagem.py`, `.github/workflows/pages.yml` | pronto |
| Análise de LGPD | [LGPD](02-lgpd.md) | `alembic/versions/0010_lgpd.py`, `governanca/descarte.py`, `transformacao/macros/supressao.sql`, `medicoes/e4/reidentificacao_*.txt` | pronto |
| Controle de acesso por linha e coluna | [Controle de acesso](01-controle-de-acesso.md) | `alembic/versions/0009_controle_de_acesso.py`, `scripts/demo_acesso.sh`, `alembic/versions/0011_analista_generalizado.py`, `medicoes/e4/acesso_*.txt` | pronto |
| Portfólio dos 5 ADRs com gatilhos | E1 [0001](../adr/0001-origem-insert-only-versionada-por-competencia.md), E2 [0002](../adr/0002-lote-incremental-e-cdc-sobre-iceberg.md), E3 [0003](../adr/0003-estrela-semanal-sobre-dbt.md) e [0004](../adr/0004-cosseno-nao-e-o-limiar.md), E4 [0005](../adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md), livre [0006](../adr/0006-trocar-de-tema-para-fontes-publicas-sem-login.md) | `medicoes/e4/disponibilizacao_*.txt`, `medicoes/e4/backfill_ano_*.txt`, `scripts/medir_disponibilizacao.sh` | todos com gatilho; 0001 a 0004 revistos (o gatilho novo do 0003 disparou) |
| Retrospectiva no diário | [Retrospectiva E1–E4](../diario/retrospectiva.md), [semana da E4](../diario/2026-12-02.md) | `docs/diario/` | pronto (revisado pela Squad) |
