select cnes, cod_regiao_saude, semana, paciente_dias, leitos_sus, ocupacao
from {{ ref('ocupacao_semana_estabelecimento') }}
where leitos_sus <= 0
   or ocupacao is null
   or abs(ocupacao - paciente_dias / (leitos_sus * 7.0)) > 0.000001
