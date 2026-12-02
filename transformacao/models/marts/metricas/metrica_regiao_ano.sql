-- Uma linha por região de saúde e ano: as métricas anuais da camada semântica
-- (macros/metricas.sql), calculadas das semanas de ocupacao_semana_regiao.
-- O painel e o ETL reverso leem estas colunas; não refazem a conta.
select
    cod_regiao_saude,
    cod_uf,
    ano,
    {{ metricas_anuais() }},
    current_timestamp as construida_em
from {{ ref('ocupacao_semana_regiao') }}
group by cod_regiao_saude, cod_uf, ano
