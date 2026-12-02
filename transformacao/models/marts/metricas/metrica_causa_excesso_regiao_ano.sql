-- Uma linha por região de saúde, ano e capítulo da CID-10: os paciente-dias de
-- cada capítulo nas semanas em que a região passou do limiar de ocupação.
-- Parte de causa_semana_regiao, que já suprimiu capítulos com menos de k
-- internações (grupo SUP, LGPD): somar semanas não reabre a célula pequena.
with excesso as (
    select
        c.cod_regiao_saude,
        o.cod_uf,
        c.ano,
        c.semana,
        c.capitulo_cid,
        c.capitulo_nome,
        c.paciente_dias
    from {{ ref('causa_semana_regiao') }} as c
    inner join {{ ref('ocupacao_semana_regiao') }} as o
        on o.cod_regiao_saude = c.cod_regiao_saude
       and o.semana = c.semana
    where o.acima_de_85
),
capitulo as (
    select
        cod_regiao_saude,
        cod_uf,
        ano,
        capitulo_cid,
        any_value(capitulo_nome) as capitulo_nome,
        count(distinct semana)::bigint as semanas_acima_de_85,
        sum(paciente_dias)::bigint as paciente_dias_excesso
    from excesso
    group by cod_regiao_saude, cod_uf, ano, capitulo_cid
)
select
    cod_regiao_saude,
    cod_uf,
    ano,
    capitulo_cid,
    capitulo_nome,
    semanas_acima_de_85,
    paciente_dias_excesso,
    cast(paciente_dias_excesso as double)
        / sum(paciente_dias_excesso) over (partition by cod_regiao_saude, ano) as parcela_excesso,
    {{ limiar_ocupacao() }} as limiar_ocupacao,
    current_timestamp as construida_em
from capitulo
