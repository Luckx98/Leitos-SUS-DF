-- Uma linha por estabelecimento, ano e capítulo da CID-10: os paciente-dias de
-- cada capítulo nas semanas em que o hospital passou do limiar de ocupação.
-- Parte de causa_semana_estabelecimento, já com a supressão de células pequenas (LGPD).
with excesso as (
    select
        c.cnes,
        c.cod_regiao_saude,
        o.cod_uf,
        c.ano,
        c.semana,
        c.capitulo_cid,
        c.capitulo_nome,
        c.paciente_dias
    from {{ ref('causa_semana_estabelecimento') }} as c
    inner join {{ ref('ocupacao_semana_estabelecimento') }} as o
        on o.cnes = c.cnes
       and o.cod_regiao_saude = c.cod_regiao_saude
       and o.semana = c.semana
    where o.acima_de_85
),
capitulo as (
    select
        cnes,
        cod_regiao_saude,
        cod_uf,
        ano,
        capitulo_cid,
        any_value(capitulo_nome) as capitulo_nome,
        count(distinct semana)::bigint as semanas_acima_de_85,
        sum(paciente_dias)::bigint as paciente_dias_excesso
    from excesso
    group by cnes, cod_regiao_saude, cod_uf, ano, capitulo_cid
)
select
    cnes,
    cod_regiao_saude,
    cod_uf,
    ano,
    capitulo_cid,
    capitulo_nome,
    semanas_acima_de_85,
    paciente_dias_excesso,
    cast(paciente_dias_excesso as double)
        / sum(paciente_dias_excesso) over (partition by cnes, cod_regiao_saude, ano) as parcela_excesso,
    {{ limiar_ocupacao() }} as limiar_ocupacao,
    current_timestamp as construida_em
from capitulo
