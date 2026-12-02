{# Descrição de cada coluna de consumo, escrita uma vez e usada em todos os
   modelos onde a coluna aparece ({{ doc('nome') }} no YAML). A fórmula de
   cada métrica está em macros/metricas.sql; aqui fica o que ela significa. #}

{% docs cod_regiao_saude %}
Código da região de saúde (5 dígitos). No DF vem da tabela curada da Squad, porque o CNES
trata o DF como um município só; em Goiás, do município do estabelecimento.
{% enddocs %}

{% docs cod_uf %}
Código IBGE da UF: `53` (DF) ou `52` (GO).
{% enddocs %}

{% docs cnes %}
Código CNES do estabelecimento (7 dígitos).
{% enddocs %}

{% docs semana %}
Segunda-feira da semana ISO. Os leitos da semana são os da competência do mês dessa segunda-feira.
{% enddocs %}

{% docs ano %}
Ano civil da segunda-feira da semana. É a chave do backfill: a publicação por ano apaga e regrava só esse ano.
{% enddocs %}

{% docs leitos_sus %}
Leitos SUS cadastrados no CNES na competência do mês da segunda-feira, pela versão do cadastro vigente.
Sempre maior que zero: semana sem leito não entra, porque a ocupação não se define.
{% enddocs %}

{% docs paciente_dias %}
Dias de internação SUS na semana: cada AIH conta um dia por dia de permanência, da véspera da alta para trás.
{% enddocs %}

{% docs leitos_ocupados_estimados %}
`paciente_dias ÷ 7`: quantos leitos a demanda da semana ocuparia em média, na mesma escala de `leitos_sus`.
{% enddocs %}

{% docs ocupacao %}
Ocupação estimada da semana, `paciente_dias ÷ (leitos_sus × 7)` (macro `ocupacao()`). Pode passar de 1:
paciente-dias e leitos cadastrados são agregados, não contagem física.
{% enddocs %}

{% docs acima_de_85 %}
A ocupação passou do limiar (macro `acima_do_limiar()`, variável `limiar_ocupacao`, padrão 0,85).
É a pergunta de gestão da E1.
{% enddocs %}

{% docs provisoria %}
A AIH do mês da semana ainda pode chegar: mês provisório na maturidade da UF, ou menos de 3 competências
observadas depois dele. O número da semana pode mudar.
{% enddocs %}

{% docs construida_em %}
Instante em que o dbt construiu a linha. A freshness (SLA de 24 h) é medida sobre ele.
{% enddocs %}

{% docs semanas %}
Semanas com leito SUS no ano.
{% enddocs %}

{% docs semanas_acima_de_85 %}
Semanas do ano em que `acima_de_85`. Para juntar anos ou lugares, soma.
{% enddocs %}

{% docs leito_dias %}
Soma de `leitos_sus × 7` no ano: a capacidade do período em dias de leito.
{% enddocs %}

{% docs ocupacao_periodo %}
Ocupação do período: total de paciente-dias ÷ total de leito-dias. Razão das somas, não média das
ocupações semanais. Para juntar anos ou lugares, refazer a razão com as somas.
{% enddocs %}

{% docs pico_ocupacao %}
Maior ocupação semanal do ano. Para juntar anos ou lugares, o máximo.
{% enddocs %}

{% docs limiar_ocupacao %}
Limiar usado no build (variável `limiar_ocupacao` do dbt, padrão 0,85).
{% enddocs %}

{% docs capitulo_cid %}
Capítulo da CID-10 (`01` a `22`, `99` fora das faixas), ou `SUP`: capítulos com menos de 5 internações
na célula, somados para não identificar ninguém (LGPD).
{% enddocs %}

{% docs paciente_dias_excesso %}
Paciente-dias do capítulo nas semanas acima do limiar. Para juntar anos ou lugares, soma.
{% enddocs %}

{% docs parcela_excesso %}
Fração dos paciente-dias em excesso do ano que coube ao capítulo. Não indica causalidade.
Para juntar anos ou lugares, refazer com a soma de `paciente_dias_excesso`.
{% enddocs %}
