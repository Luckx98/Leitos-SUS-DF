-- A ocupação publicada é a da camada semântica (macros/metricas.sql) e o
-- excesso segue o limiar, nos dois grãos.
select 'hospital' as nivel, cnes as chave, semana, paciente_dias, leitos_sus, ocupacao, acima_de_85
from {{ ref('ocupacao_semana_estabelecimento') }}
where leitos_sus <= 0
   or ocupacao is null
   or abs(ocupacao - {{ ocupacao('paciente_dias', 'leitos_sus') }}) > 0.000001
   or acima_de_85 <> {{ acima_do_limiar('ocupacao') }}
union all
select 'regiao', cod_regiao_saude, semana, paciente_dias, leitos_sus, ocupacao, acima_de_85
from {{ ref('ocupacao_semana_regiao') }}
where abs(ocupacao - {{ ocupacao('paciente_dias', 'leitos_sus') }}) > 0.000001
   or acima_de_85 <> {{ acima_do_limiar('ocupacao') }}
