-- Uma linha por região de saúde, por semana ISO e por capítulo da CID-10.
-- A parcela é a fração dos paciente-dias daquela semana. O painel filtra as
-- semanas em que a ocupação passou de 85%. Capítulos com menos de k internações
-- na célula entram no grupo suprimido (macros/supressao.sql, LGPD).
with {{ causa_com_supressao(['cod_regiao_saude']) }}
select
    cod_regiao_saude,
    semana,
    year(semana) as ano,
    capitulo_cid,
    capitulo_nome,
    paciente_dias,
    internacoes,
    paciente_dias / sum(paciente_dias) over (partition by cod_regiao_saude, semana) as parcela,
    current_timestamp as construida_em
from celula
where true
{{ filtrar_anos('semana') }}
