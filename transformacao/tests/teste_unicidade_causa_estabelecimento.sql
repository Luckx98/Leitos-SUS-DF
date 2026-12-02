select cnes, cod_regiao_saude, semana, capitulo_cid
from {{ ref('causa_semana_estabelecimento') }}
group by 1, 2, 3, 4
having count(*) > 1
