-- Uma linha por estabelecimento com leitos SUS por semana ISO.
-- Mesma definição da região (macros/metricas.sql): leitos do mês da segunda-feira,
-- ocupação = paciente-dia ÷ (leitos SUS × 7), excesso acima do limiar.
with
{{ grade_semanal_leitos(
    'int_leito_estabelecimento_mes',
    ['cnes', 'cod_regiao_saude', 'cod_uf', 'nome_fantasia', 'tipo_unidade']
) }},
{{ paciente_dias_semanais(['cnes', 'cod_regiao_saude']) }},
medida as (
    select
        s.cnes,
        s.cod_regiao_saude,
        s.cod_uf,
        s.nome_fantasia,
        s.tipo_unidade,
        s.semana,
        s.leitos_sus,
        coalesce(d.paciente_dias, 0) as paciente_dias
    from semanas as s
    left join dias as d
        on d.cnes = s.cnes
       and d.cod_regiao_saude = s.cod_regiao_saude
       and d.semana = s.semana
)
select
    m.cnes,
    coalesce(nullif(trim(m.nome_fantasia), ''), 'CNES ' || m.cnes) as estabelecimento,
    m.cod_regiao_saude,
    m.cod_uf,
    m.tipo_unidade,
    m.semana,
    year(m.semana) as ano,
    m.leitos_sus,
    m.paciente_dias,
    {{ leitos_ocupados_estimados('m.paciente_dias') }} as leitos_ocupados_estimados,
    {{ ocupacao('m.paciente_dias', 'm.leitos_sus') }} as ocupacao,
    {{ acima_do_limiar(ocupacao('m.paciente_dias', 'm.leitos_sus')) }} as acima_de_85,
    {{ semana_provisoria('m.semana') }} as provisoria,
    current_timestamp as construida_em
from medida as m
{{ juntar_maturidade('m.cod_uf', 'm.semana') }}
where true
{{ filtrar_anos('m.semana') }}
