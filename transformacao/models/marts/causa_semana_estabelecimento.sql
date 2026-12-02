-- Uma linha por estabelecimento, semana ISO e capítulo da CID-10.
-- Capítulos com menos de k internações na célula entram no grupo suprimido
-- (macros/supressao.sql, LGPD): no grão do hospital, a célula pequena é a regra.
with {{ causa_com_supressao(['cnes', 'cod_regiao_saude']) }}
select
    cnes,
    cod_regiao_saude,
    semana,
    year(semana) as ano,
    capitulo_cid,
    capitulo_nome,
    paciente_dias,
    internacoes,
    paciente_dias / sum(paciente_dias) over (partition by cnes, cod_regiao_saude, semana) as parcela,
    current_timestamp as construida_em
from celula
where true
{{ filtrar_anos('semana') }}
