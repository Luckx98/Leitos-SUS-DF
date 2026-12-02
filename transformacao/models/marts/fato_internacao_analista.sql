-- Uma linha por AIH, generalizada para o analista (LGPD, docs/e4/02-lgpd.md).
--
-- O fato por AIH deixava 22% das internações únicas por hospital, data de saída
-- e permanência. Aqui a data vira a semana, a permanência vira faixa, o CID vira
-- capítulo, e saem n_aih, município de residência e competência.
--
-- k-anonimato sobre (semana, região, hospital, faixa, capítulo): toda
-- combinação publicada tem pelo menos k linhas. O capítulo entra na chave,
-- senão a contagem por hospital, semana e capítulo refaria a célula que
-- causa_semana_estabelecimento suprimiu. Quem fica num grupo menor que k sobe
-- um degrau de generalização, e só esse grupo:
--   1. capítulo vira o grupo suprimido ('SUP')
--   2. o hospital sai (fica a região)
--   3. a faixa de permanência sai
--   4. se ainda faltar, a linha não é publicada
{%- set k = k_minimo() %}
with base as (
    select
        cast(date_trunc('week', dt_saida) as date) as semana_saida,
        cod_uf,
        cod_regiao_saude,
        cnes,
        case
            when dias_permanencia = 0 then '0'
            when dias_permanencia <= 3 then '1-3'
            when dias_permanencia <= 7 then '4-7'
            when dias_permanencia <= 14 then '8-14'
            when dias_permanencia <= 30 then '15-30'
            else '31+'
        end as faixa_permanencia,
        capitulo_cid,
        capitulo_nome,
        valor_total
    from {{ ref('int_internacao') }}
    where cod_regiao_saude is not null
),
n0 as (
    select *, count(*) over (
        partition by semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid
    ) as n
    from base
),
g1 as (
    select
        semana_saida, cod_uf, cod_regiao_saude, cnes, faixa_permanencia, valor_total,
        case when n < {{ k }} then {{ capitulo_suprimido() }} else capitulo_cid end as capitulo_cid,
        case when n < {{ k }} then 'Capítulos com menos de {{ k }} internações (suprimidos)' else capitulo_nome end
            as capitulo_nome,
        case when n < {{ k }} then 1 else 0 end as nivel
    from n0
),
n1 as (
    select *, count(*) over (
        partition by semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid
    ) as n
    from g1
),
g2 as (
    select
        semana_saida, cod_uf, cod_regiao_saude, faixa_permanencia, valor_total, capitulo_cid, capitulo_nome,
        case when n < {{ k }} then null else cnes end as cnes,
        case when n < {{ k }} then 2 else nivel end as nivel
    from n1
),
n2 as (
    select *, count(*) over (
        partition by semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid
    ) as n
    from g2
),
g3 as (
    select
        semana_saida, cod_uf, cod_regiao_saude, cnes, valor_total, capitulo_cid, capitulo_nome,
        case when n < {{ k }} then null else faixa_permanencia end as faixa_permanencia,
        case when n < {{ k }} then 3 else nivel end as nivel
    from n2
),
n3 as (
    select *, count(*) over (
        partition by semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid
    ) as n
    from g3
)
select
    semana_saida,
    year(semana_saida) as ano,
    cod_uf,
    cod_regiao_saude,
    cnes,
    faixa_permanencia,
    capitulo_cid,
    capitulo_nome,
    valor_total,
    nivel as nivel_generalizacao,
    current_timestamp as construida_em
from n3
where n >= {{ k }}
{{ filtrar_anos('semana_saida') }}
