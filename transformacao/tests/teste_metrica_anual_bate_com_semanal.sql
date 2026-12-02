-- As tabelas anuais repetem o que as semanas dizem: mesma contagem de semanas
-- acima do limiar, mesmos totais, e ocupação do período igual à razão das
-- somas (não à média das ocupações semanais).
with semanal as (
    select
        'regiao' as nivel, cod_regiao_saude as chave, ano,
        count(*) filter (where acima_de_85) as acima,
        sum(paciente_dias) as paciente_dias,
        sum({{ leito_dias('leitos_sus') }}) as leito_dias,
        max(ocupacao) as pico
    from {{ ref('ocupacao_semana_regiao') }}
    group by 1, 2, 3
    union all
    select
        'hospital', cnes || '/' || cod_regiao_saude, ano,
        count(*) filter (where acima_de_85),
        sum(paciente_dias),
        sum({{ leito_dias('leitos_sus') }}),
        max(ocupacao)
    from {{ ref('ocupacao_semana_estabelecimento') }}
    group by 1, 2, 3
),
anual as (
    select 'regiao' as nivel, cod_regiao_saude as chave, ano,
           semanas_acima_de_85, paciente_dias, leito_dias, pico_ocupacao, ocupacao_periodo
    from {{ ref('metrica_regiao_ano') }}
    union all
    select 'hospital', cnes || '/' || cod_regiao_saude, ano,
           semanas_acima_de_85, paciente_dias, leito_dias, pico_ocupacao, ocupacao_periodo
    from {{ ref('metrica_estabelecimento_ano') }}
)
select s.*, a.*
from semanal as s
full outer join anual as a using (nivel, chave, ano)
where a.ano is null
   or s.ano is null
   or s.acima <> a.semanas_acima_de_85
   or s.paciente_dias <> a.paciente_dias
   or s.leito_dias <> a.leito_dias
   or abs(s.pico - a.pico_ocupacao) > 1e-9
   or abs(cast(s.paciente_dias as double) / s.leito_dias - a.ocupacao_periodo) > 1e-9
