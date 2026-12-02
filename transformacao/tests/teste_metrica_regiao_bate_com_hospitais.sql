-- Região e hospital usam a mesma definição: na mesma semana, os leitos SUS da
-- região são a soma dos leitos dos hospitais dela, e a ocupação de cada um sai
-- da mesma fórmula. Os paciente-dias da região podem passar da soma dos
-- hospitais (AIH de estabelecimento sem leito SUS naquele mês entra na região
-- e não tem linha no hospital), nunca ficar abaixo.
with hospitais as (
    select cod_regiao_saude, semana, sum(leitos_sus) as leitos_sus, sum(paciente_dias) as paciente_dias
    from {{ ref('ocupacao_semana_estabelecimento') }}
    group by 1, 2
)
select
    r.cod_regiao_saude,
    r.semana,
    r.leitos_sus as leitos_regiao,
    h.leitos_sus as leitos_hospitais,
    r.paciente_dias as paciente_dias_regiao,
    h.paciente_dias as paciente_dias_hospitais
from {{ ref('ocupacao_semana_regiao') }} as r
full outer join hospitais as h
    on h.cod_regiao_saude = r.cod_regiao_saude
   and h.semana = r.semana
where r.semana is null
   or h.semana is null
   or r.leitos_sus <> h.leitos_sus
   or r.paciente_dias < h.paciente_dias
