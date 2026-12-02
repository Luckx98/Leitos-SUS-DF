# Catálogo e linhagem

A E4 pede catálogo e linhagem publicados, da fonte ao consumo, e aponta como erro a linhagem que para no meio, sem voltar ao banco de origem e à fonte pública. A plataforma tem cinco trechos: arquivo do DATASUS, loader, Postgres de origem, lakehouse e dbt, e depois o consumo com quatro consumidores. Até a E3, só o trecho do dbt tinha linhagem, e ela começava em `bronze`, sem dizer de onde `bronze` vinha.

## Onde está cada coisa

| O quê | Onde se lê | De onde vem |
| --- | --- | --- |
| **Catálogo do dbt:** modelos, colunas, descrições, testes e grafo modelo a modelo | <https://luckx98.github.io/Leitos-SUS-DF/dbt/> | `dbt docs generate` no deploy do GitHub Pages |
| **Linhagem da fonte ao consumidor:** diagrama e tabelas | [Linhagem (gerada)](linhagem.md) | `python -m governanca.linhagem`, a partir do `manifest.json` do dbt |
| **Dicionário de dados**, camada a camada, com tipos e domínios | [Dicionário de dados](../dicionario-de-dados.md) | escrito à mão desde a E1 |

O catálogo e a página de linhagem saem do mesmo manifesto. O que o dbt não sabe sozinho está declarado no projeto dbt, versionado junto com os modelos:

- **Antes do dbt**, no `meta` de cada fonte (`transformacao/models/staging/_fontes.yml`): o arquivo público (`fonte_publica`), a função do loader que o lê (`carregado_por`), a tabela de origem (`origem_oltp`), a tabela Iceberg (`lakehouse`) e, quando a tabela é calculada no lakehouse, de qual ela deriva (`derivada_de`). Exemplo: `bronze.internacao` ← `lote.internacao` ← `public.internacao` ← `loader/sih.py` ← `RD{UF}{AAMM}.dbc` no FTP do DATASUS.
- **Depois do dbt**, nos `exposures` (`transformacao/models/_exposicoes.yml`): o painel, a fila da Central de Regulação (ETL reverso), o gestor regional e o analista. Cada um lista as tabelas de `consumo` que lê e o login com que conecta.
- **Colunas**, em doc blocks (`transformacao/models/_colunas.md`). Cada coluna de consumo é descrita uma vez e reaproveitada em todos os modelos onde aparece: `ocupacao` tem o mesmo texto no mart semanal da região, no do hospital e nas tabelas de métrica. É a mesma ideia da [camada semântica](03-camada-semantica.md), aplicada à descrição.

## Como se mantém em dia

O deploy do site (`.github/workflows/pages.yml`) roda em todo push na `main` que mexa em `docs/`, no projeto dbt ou no gerador:

1. `dbt parse` e `python -m governanca.linhagem --conferir`. **Se a página de linhagem não bater com o manifest, o deploy para.** Quem muda uma fonte, um modelo ou um consumidor gera a página de novo (`python -m governanca.linhagem`) no mesmo commit.
2. `mkdocs build --strict`.
3. `dbt docs generate --static --empty-catalog`, copiado para `site/dbt/`.

O CI não tem dados, por isso o catálogo publicado sai sem os tipos das colunas (`--empty-catalog`). Descrições, testes e grafo saem completos. A versão com tipos, lida do DuckDB construído, sai de `scripts/gerar_catalogo.sh` com o perfil `e3` no ar.

## Medição

Gerado em 02/12/2026, num Python limpo só com o dbt, sem banco de dados, como no CI:

| Item | Antes (E3) | Agora |
| --- | --- | --- |
| Fontes do dbt com caminho até a fonte pública | 0 de 9 | 9 de 9 |
| Modelos com descrição | 16 de 32 (só os marts) | 32 de 32 (staging e intermediate ganharam YAML) |
| Colunas com descrição | 6 | 81, a partir de 21 doc blocks |
| Consumidores declarados | 0 | 4 exposures (painel, fila de regulação, gestor, analista) |
| Trechos cobertos | dbt | FTP do DATASUS → loader → `public` → `lote` → dbt → `consumo` → consumidor |

## Limites conhecidos

- **A linhagem é por tabela, não por coluna.** O grafo do dbt mostra que `ocupacao_semana_regiao` depende de `int_semana`, mas não que a coluna `ocupacao` vem de `paciente_dias` e `leitos_sus`. A fórmula está na camada semântica (`metrica_definicao.formula_sql`), que cobre essa pergunta para as métricas.
- **O caminho de CDC (`cdc.*`, E2) não aparece.** O dbt lê só o caminho de lote (ADR 0003). O CDC é o caminho paralelo medido na E2 e não alimenta o consumo.
- **A linhagem é declarada, não capturada em execução.** O `meta` das fontes é escrito à mão. Se o loader passar a gravar outra tabela, alguém precisa atualizar o `_fontes.yml`. A captura em execução (OpenLineage com Marquez) registraria isso sozinha, mas seriam mais dois serviços na máquina de referência. O [ADR 0005](../adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md) registra isso entre as perdas.
- O dicionário de dados ainda repete parte do que o catálogo do dbt descreve. Unificar, gerando o dicionário a partir do manifest, fica para depois da E4.
