select cnes, cod_regiao_saude, semana, sum(parcela) as total
from {{ ref('causa_semana_estabelecimento') }}
group by 1, 2, 3
having abs(sum(parcela) - 1) > 0.000001
