-- Catálogo da camada semântica: uma linha por métrica, com a fórmula que as
-- macros de macros/metricas.sql geram. Publicado em consumo.metrica_definicao
-- para quem consome (painel, ETL reverso, analista) ler a definição no banco.
{%- set metricas = catalogo_metricas() %}
select * from (
    values
    {%- for m in metricas %}
    (
        '{{ m.nome }}',
        '{{ m.descricao | replace("'", "''") }}',
        '{{ m.unidade }}',
        '{{ (m.formula | string).split() | join(' ') | replace("'", "''") }}',
        '{{ m.grao }}',
        '{{ m.combinacao }}',
        '{{ m.onde }}'
    ){{ "," if not loop.last }}
    {%- endfor %}
) as metrica(nome, descricao, unidade, formula_sql, grao, combinacao, tabelas)
