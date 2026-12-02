-- LGPD: nenhum capítulo publicado identifica menos de k internações numa célula.
-- Só o grupo suprimido pode ter menos de k.
select 'regiao' as grao, cod_regiao_saude as chave, semana, capitulo_cid, internacoes
from {{ ref('causa_semana_regiao') }}
where capitulo_cid <> {{ capitulo_suprimido() }} and internacoes < {{ k_minimo() }}
union all
select 'estabelecimento', cnes, semana, capitulo_cid, internacoes
from {{ ref('causa_semana_estabelecimento') }}
where capitulo_cid <> {{ capitulo_suprimido() }} and internacoes < {{ k_minimo() }}
