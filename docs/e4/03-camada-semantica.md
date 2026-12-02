# Camada semântica e métrica única

A E4 pede consumo duplo: o painel e uma camada semântica onde cada métrica tem uma definição versionada num lugar só. O teste é ver duas telas mostrando o mesmo número com valores diferentes. Até a E3, a ocupação era escrita em dois modelos dbt, o limiar de 85% aparecia em três lugares e o painel contava semanas e calculava parcelas em pandas. O ETL reverso seria o quarto lugar.

## Onde estava cada métrica

| Métrica | Antes | Agora |
| --- | --- | --- |
| ocupação = paciente-dias ÷ (leitos SUS × 7) | `int_semana.sql` e `ocupacao_semana_estabelecimento.sql`, cada um com a sua fórmula | macro `ocupacao()` |
| limiar de 85% | os dois modelos (`> 0.85`) e o painel (linha do gráfico, textos) | macro `limiar_ocupacao()`, variável `limiar_ocupacao` |
| leitos da semana (competência da segunda-feira) | grade semanal copiada nos dois modelos | macro `grade_semanal_leitos()` |
| semana provisória | regra copiada nos dois modelos | macros `juntar_maturidade()` e `semana_provisoria()` |
| leitos ocupados estimados = paciente-dias ÷ 7 | pandas, no painel | macro `leitos_ocupados_estimados()` |
| semanas acima de 85% e pico, por hospital | SQL do painel (`count(*) FILTER`, `max`) e depois pandas | `consumo.metrica_estabelecimento_ano` |
| região-semanas acima de 85% e maior ocupação | pandas, no painel | `consumo.metrica_regiao_ano` |
| paciente-dias e parcela da causa nas semanas críticas | pandas (região) e SQL do painel (hospital) | `consumo.metrica_causa_excesso_*_ano` |

## Como ficou

```
transformacao/macros/metricas.sql   ← a definição (fórmula, limiar, grão, regra de combinação)
        │
        ├── int_semana → ocupacao_semana_regiao             (semanal)
        ├── ocupacao_semana_estabelecimento                 (semanal)
        ├── metrica_regiao_ano, metrica_estabelecimento_ano (anual)
        ├── metrica_causa_excesso_regiao_ano / _estabelecimento_ano
        └── metrica_definicao                               (catálogo)
                 │
          publicar → consumo.*  (RLS e GRANT da migração 0012)
                 │
          painel/app.py  ·  ETL reverso (reverso/enviar.py)  ·  gestor e analista em SQL
```

- **Definição.** `transformacao/macros/metricas.sql` é o único arquivo com fórmula. Os modelos chamam as macros; o SQL compilado mostra a mesma expressão em todos.
- **Grão anual.** `metrica_regiao_ano` e `metrica_estabelecimento_ano` têm semanas, semanas acima do limiar, paciente-dias, leito-dias, ocupação do período e pico. As tabelas de causa têm os paciente-dias de cada capítulo nas semanas acima do limiar e a parcela. São anuais porque a publicação por ano (backfill) mescla por `ano`. Uma tabela por intervalo de anos ficaria errada depois de um backfill parcial.
- **Catálogo.** `consumo.metrica_definicao` tem uma linha por métrica (13): definição, unidade, grão, a fórmula SQL gerada pelas mesmas macros e a regra de combinação. O painel mostra o catálogo em "Sobre a estimativa de ocupação". Painel, gestor e analista podem lê-lo.
- **Combinação.** Quando o filtro do painel cobre vários anos, ou "Todas" as regiões, `painel/metricas.py` junta as linhas anuais pela regra da coluna `combinacao`: contagens e paciente-dias somam, o pico é o máximo, e ocupação e parcela são refeitas a partir das somas. A média de percentuais nunca é usada: uma semana de hospital pequeno pesaria o mesmo que uma de hospital grande.
- **Limiar.** O painel lê `limiar_ocupacao` de `consumo.metrica_regiao_ano` e não tem mais `0.85` no código. A coluna continua chamada `acima_de_85` porque é a pergunta de gestão da E1. Trocar a variável serve para análise de sensibilidade, não para mudar a pergunta.

## Região e hospital

Os dois grãos usam as mesmas macros, e `teste_metrica_regiao_bate_com_hospitais` confere isso a cada `dbt build`. Em cada semana, os leitos SUS da região são exatamente a soma dos leitos dos hospitais dela. Os paciente-dias da região podem passar da soma dos hospitais, nunca ficar abaixo. Isso acontece quando há AIH de estabelecimento sem leito SUS naquele mês (a verificação Q10 do loader): ela entra na região, que tem leito, mas não tem linha no hospital, cuja ocupação não se define. Na amostra a diferença é zero. Quando aparecer na série, é uma diferença de definição, não um erro, e fica visível no teste.

`teste_metrica_anual_bate_com_semanal` confere que as tabelas anuais repetem as semanas: mesma contagem acima do limiar, mesmos totais, e a ocupação do período igual à razão das somas.

## Por que macros dbt e não MetricFlow

| Alternativa | O que resolve | Por que não |
| --- | --- | --- |
| **Macros dbt e tabelas de métrica publicadas** (escolhida) | uma fórmula, testada no `dbt build`, publicada no `consumo` com a RLS que já existe | a regra de combinação de anos fica no consumidor (`painel/metricas.py`), escrita uma vez |
| MetricFlow (Semantic Layer do dbt) | métrica declarada em YAML, consulta por dimensão e período sem tabela pré-calculada | consulta o DuckDB, não o Postgres `consumo`: painel e ETL reverso passariam por fora dos papéis e da RLS das migrações 0009 a 0012. Outro serviço para subir na máquina de referência |
| Visões escritas à mão no Postgres | consulta flexível no próprio `consumo` | `publicar` recria as tabelas a cada rodada, e `DROP TABLE` falha com visão dependente. A fórmula ficaria em SQL fora do dbt, sem os testes |

A comparação, com a opção nula (CSV agendado) e a medição, está no [ADR 0005](../adr/0005-dado-disponibilizado-por-metricas-publicadas-e-push.md).

## Verificação

Medição completa em `medicoes/e4/camada_semantica_2026-12-02.txt`. Na amostra, perfil `e3` subido do zero:

- **Nada mudou para quem lê.** O consumo semanal (região, hospital, causas) e as contas que o painel antigo fazia são iguais byte a byte à linha de base do commit anterior, com a ocupação comparada em 12 casas decimais.
- **Um lugar só.** Com `--vars '{"limiar_ocupacao": 0.5}'` e nenhuma outra mudança, as tabelas semanais e anuais passam juntas para 7 semanas de região e 26 de hospital acima do limiar. O catálogo publica `> 0.5`, e o painel mostra "acima de 50%".
- **O painel.** O `AppTest` do Streamlit rodou 8 cenários sem exceção: gráfico e tabela, todas as regiões, uma região, um hospital detalhado e Goiás. Os números batem com uma conta independente feita direto nas tabelas semanais.
- **Acesso.** `scripts/demo_acesso.sh` dá 22 de 22. O gestor vê só a sua região nas tabelas de métrica, e o analista lê o catálogo, não os agregados.
- `dbt build` com 142 passos e 52 testes unitários.

## Mudar uma métrica

1. Mude a macro em `transformacao/macros/metricas.sql` e, se for o caso, a entrada de `catalogo_metricas()`.
2. Rode `dbt build`: os testes de região × hospital e anual × semanal conferem a mudança nos dois grãos.
3. Se a mudança cria ou remove coluna, publique o consumo inteiro antes de um backfill. A publicação por ano recusa mesclar com esquema diferente e avisa.
