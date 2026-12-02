-- Uma linha por estabelecimento, região de saúde e ano: as mesmas métricas
-- anuais da região (macros/metricas.sql), das semanas de ocupacao_semana_estabelecimento.
select
    cnes,
    max(estabelecimento) as estabelecimento,
    max(tipo_unidade) as tipo_unidade,
    cod_regiao_saude,
    cod_uf,
    ano,
    {{ metricas_anuais() }},
    current_timestamp as construida_em
from {{ ref('ocupacao_semana_estabelecimento') }}
group by cnes, cod_regiao_saude, cod_uf, ano
