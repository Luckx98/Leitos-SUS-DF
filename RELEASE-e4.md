# Release Notes 4 — Banco de Dados 2

Nome do grupo: Grupo 01 — Leitos SUS-DF
Integrantes:

| Nome                              | Matrícula |
| --------------------------------- | --------- |
| Lucas Macedo Barboza              | 190091720 |
| Caetano Santos Lucio              | 180144979 |
| Cairo Florenço                    | 222014975 |
| Leonardo Sobrinho                 | 200022199 |
| Carlos Eduardo Mendes de Mesquita | 190085584 |
| Bruna de Lima                     | 211041105 |
| Lais Cecília                      | 211029512 |

Data: 02/12/2026
Domínio: capacidade de leitos e internações do SUS no Distrito Federal e em Goiás
Entrega: E4 — plataforma governada (14% da nota)

A Release 3 deixou a pergunta da E1 respondida no `consumo` e no painel. Esta release governa esse consumo. Ela define quem lê o quê, o que é dado pessoal e por quanto tempo ele fica, dá a cada número uma definição só, de onde ele vem e para onde volta, e leva a semana crítica até quem age sobre ela.

---

## 1. Controle de acesso

Cada consumidor tem login próprio com privilégio mínimo: `painel_leitor`, `gestor_central`, `analista` e `etl_reverso`. O gestor vê só a sua região de saúde, por RLS. O analista não lê o fato por AIH: lê um fato generalizado com k-anonimato (k = 5). `PUBLIC` perde o `CONNECT` padrão. As regras são reaplicadas no fim de toda publicação, porque ela recria as tabelas.

Evidência: migrações `0009`, `0011` a `0013`, `scripts/demo_acesso.sh` (28 de 28), [docs/e4/01-controle-de-acesso.md](docs/e4/01-controle-de-acesso.md).

## 2. LGPD

O documento faz o inventário do dado pessoal por camada, registra a base legal, a retenção (bruto do RD: 6 meses; microdado: 5 anos completos mais o corrente) e o descarte da origem ao consumo, com expiração dos snapshots do Iceberg. Capítulos da CID com menos de 5 internações vão para um grupo suprimido. A amostra no git é um recorte só com as colunas que o loader lê. O risco residual foi medido e aceito pela Squad.

Evidência: migração `0010`, `governanca/`, `transformacao/macros/supressao.sql`, [docs/e4/02-lgpd.md](docs/e4/02-lgpd.md).

## 3. Camada semântica: uma definição por métrica

A ocupação, o limiar de 85%, os leitos da semana, a semana provisória e as métricas anuais estão definidos só em `transformacao/macros/metricas.sql`. Eles são publicados em tabelas semanais, em tabelas por ano e no catálogo `consumo.metrica_definicao`. O painel lê essas colunas e não calcula. Antes, a fórmula estava escrita à mão em 7 lugares. Na troca, os números publicados não mudaram.

Evidência: [docs/e4/03-camada-semantica.md](docs/e4/03-camada-semantica.md), `medicoes/e4/camada_semantica_2026-12-02.txt`.

## 4. ETL reverso

Depois de cada publicação, o Dagster empurra as semanas acima de 85% das últimas 8 semanas para a fila da Central de Regulação, onde o regulador assume e encerra. A fila é um serviço com banco próprio, na porta 8600. O envio é idempotente e preserva o andamento. Com a fila fora do ar, são 3 tentativas, e a rodada seguinte reenvia.

Evidência: `scripts/demo_etl_reverso.sh`, [docs/e4/04-etl-reverso.md](docs/e4/04-etl-reverso.md), `medicoes/e4/etl_reverso_2026-12-02.txt`.

## 5. Catálogo e linhagem

A linhagem vai do arquivo no FTP do DATASUS, passando pelo loader, `public`, `lote` e dbt, até o `consumo` e os 4 consumidores. Ela é gerada do manifest do dbt, e o deploy do site para se estiver desatualizada. O catálogo do dbt é publicado em <https://luckx98.github.io/Leitos-SUS-DF/dbt/>, com 81 colunas descritas.

Evidência: [docs/e4/05-catalogo-e-linhagem.md](docs/e4/05-catalogo-e-linhagem.md), [docs/e4/linhagem.md](docs/e4/linhagem.md).

## 6. Decisões registradas

➡️ [ADR 0005 — O dado sai por métricas publicadas no consumo e por ETL reverso que empurra](docs/adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md)

➡️ [ADR 0006 — Trocar de tema para um domínio com fonte pública, sem login e com histórico](docs/adr/0006-trocar-de-tema-para-fontes-publicas-sem-login.md) (ADR livre)

Os ADRs 0001 a 0004 foram relidos, e todos têm gatilho de revisão. O gatilho novo do 0003 disparou: a reconstrução do consumo pelo backfill perdia as AIHs de saída num ano sem semana de leito. Foi corrigido nesta entrega (`medicoes/e4/backfill_ano_2026-12-02.txt`).

## 7. Retrospectiva

[docs/diario/retrospectiva.md](docs/diario/retrospectiva.md) e o diário da semana, [docs/diario/2026-12-02.md](docs/diario/2026-12-02.md).

## 8. Pipeline de dados (versão da E4)

```text
FONTES → ORIGEM → LOTE → dbt (marts + métricas) → consumo ─┬→ painel, gestor (RLS), analista (k = 5)
                             ↑                             └→ ETL reverso → fila da Central de Regulação
                Dagster (agenda, retry, backfill, envio, descarte do bruto)
```

| Etapa | O que faz | Onde |
| --- | --- | --- |
| Métricas | definição única e catálogo | `transformacao/macros/metricas.sql`, `transformacao/models/marts/metricas/` |
| Acesso | logins, RLS, generalização | `alembic/versions/0009`–`0013` |
| LGPD | retenção, descarte, supressão | `governanca/`, perfil `lgpd` |
| ETL reverso | envio para a fila | `reverso/`, `regulacao/` |
| Linhagem | fonte → consumidor | `governanca/linhagem.py`, `.github/workflows/pages.yml` |

Status atual:

- **Sobe do clone, sem rede, na amostra:** `docker compose --profile e3 up --build`. Medido em 2026-12-02 num `git clone` da branch `e4` (`d2197d2`), sem `.env` e em volumes novos: `dbt build` com 142 passos sem erro; painel, Dagster e fila respondendo (HTTP 200); `scripts/demo_acesso.sh` 28 de 28; `scripts/demo_etl_reverso.sh` com a fila derrubada e religada, 2 de 2 alertas iguais ao consumo; reconstrução pelo backfill com as 20.995 AIHs; descarte da LGPD simulado; 62 testes unitários; nenhum serviço reiniciou.
- **Medições:** `dbt build` com 142 passos; controle de acesso 28 de 28; 62 testes unitários; reconstrução pelo backfill igual à construção completa.
- **Diário de bordo:** `docs/diario/2026-12-02.md` e a retrospectiva.

Documentação da entrega: [docs/e4/](docs/e4/index.md).
