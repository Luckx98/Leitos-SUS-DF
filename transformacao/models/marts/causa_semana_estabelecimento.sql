-- Uma linha por estabelecimento, semana ISO e capítulo da CID-10.
with base as (
    select
        cnes,
        cod_regiao_saude,
        semana,
        capitulo_cid,
        any_value(capitulo_nome) as capitulo_nome,
        count(*)::bigint as paciente_dias
    from {{ ref('int_paciente_dia') }}
    group by 1, 2, 3, 4
)
select
    cnes,
    cod_regiao_saude,
    semana,
    year(semana) as ano,
    capitulo_cid,
    capitulo_nome,
    paciente_dias,
    paciente_dias / sum(paciente_dias) over (partition by cnes, cod_regiao_saude, semana) as parcela,
    current_timestamp as construida_em
from base
where true
{{ filtrar_anos('semana') }}
