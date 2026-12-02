-- LGPD: no mart do analista, toda combinação de quase-identificadores tem pelo
-- menos k internações. O GROUP BY junta os nulos da generalização num grupo só,
-- como a partição do modelo.
select semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid, count(*) as internacoes
from {{ ref('fato_internacao_analista') }}
group by semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid
having count(*) < {{ k_minimo() }}
