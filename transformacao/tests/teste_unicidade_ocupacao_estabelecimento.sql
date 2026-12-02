select cnes, cod_regiao_saude, semana
from {{ ref('ocupacao_semana_estabelecimento') }}
group by 1, 2, 3
having count(*) > 1
