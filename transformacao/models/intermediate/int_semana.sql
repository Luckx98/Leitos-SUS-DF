-- Uma linha por região de saúde por semana ISO (a segunda-feira).
-- O leito é o do mês dessa segunda-feira. Semana sem leito não entra:
-- a ocupação não se define. Paciente-dia ausente vale zero.
-- As métricas vêm de macros/metricas.sql, a definição única da camada semântica.
with
{{ grade_semanal_leitos('int_leito_regiao_mes', ['cod_regiao_saude', 'cod_uf']) }},
{{ paciente_dias_semanais(['cod_regiao_saude']) }},
medida as (
    select
        s.cod_regiao_saude,
        s.cod_uf,
        s.semana,
        s.leitos_sus,
        coalesce(d.paciente_dias, 0) as paciente_dias
    from semanas as s
    left join dias as d
        on d.cod_regiao_saude = s.cod_regiao_saude
       and d.semana = s.semana
)
select
    m.cod_regiao_saude,
    m.cod_uf,
    m.semana,
    year(m.semana) as ano,
    cast(date_trunc('month', m.semana) as date) as mes,
    week(m.semana) as semana_iso,
    isoyear(m.semana) as ano_iso,
    m.leitos_sus,
    m.paciente_dias,
    {{ leitos_ocupados_estimados('m.paciente_dias') }} as leitos_ocupados_estimados,
    {{ ocupacao('m.paciente_dias', 'm.leitos_sus') }} as ocupacao,
    {{ acima_do_limiar(ocupacao('m.paciente_dias', 'm.leitos_sus')) }} as acima_de_85,
    {{ semana_provisoria('m.semana') }} as provisoria
from medida as m
{{ juntar_maturidade('m.cod_uf', 'm.semana') }}
