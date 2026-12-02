{#
  Camada semântica: a definição única de cada métrica do consumo (E4).

  Os modelos de ocupação (região e hospital), as tabelas de métrica por ano e
  o catálogo publicado em `consumo.metrica_definicao` chamam estas macros. Nenhum
  outro lugar escreve a fórmula: o painel e o ETL reverso leem as colunas já
  calculadas. Mudar uma métrica é mudar este arquivo, e o `dbt build` refaz
  todas as tabelas que a usam. Decisão em docs/e4/03-camada-semantica.md.

  O limiar vem da variável `limiar_ocupacao` (padrão 0,85, a pergunta da E1).
#}

{% macro limiar_ocupacao() -%}
    {{ var('limiar_ocupacao', 0.85) }}
{%- endmacro %}

{# Capacidade da semana: cada leito SUS cadastrado oferece 7 leito-dias. #}
{% macro leito_dias(leitos_sus) -%}
    ({{ leitos_sus }} * 7)
{%- endmacro %}

{# Ocupação de qualquer recorte: paciente-dias ÷ leito-dias. Sem leito, não se define. #}
{% macro razao_ocupacao(paciente_dias, leito_dias) -%}
    case when {{ leito_dias }} > 0 then cast({{ paciente_dias }} as double) / {{ leito_dias }} end
{%- endmacro %}

{# Ocupação semanal: paciente-dias ÷ (leitos SUS × 7). #}
{% macro ocupacao(paciente_dias, leitos_sus) -%}
    {{ razao_ocupacao(paciente_dias, leito_dias(leitos_sus)) }}
{%- endmacro %}

{# Leitos ocupados estimados: paciente-dias da semana ÷ 7, na mesma escala de leitos_sus. #}
{% macro leitos_ocupados_estimados(paciente_dias) -%}
    cast({{ paciente_dias }} as double) / 7
{%- endmacro %}

{# Excesso: ocupação estritamente acima do limiar. Ocupação indefinida não é excesso. #}
{% macro acima_do_limiar(ocupacao) -%}
    coalesce(({{ ocupacao }}) > {{ limiar_ocupacao() }}, false)
{%- endmacro %}

{% macro uf_sigla(cod_uf) -%}
    case {{ cod_uf }} when '53' then 'DF' when '52' then 'GO' else {{ cod_uf }} end
{%- endmacro %}

{#
  Grade semanal de leitos: uma linha por chave e por semana ISO (segunda-feira),
  com os leitos SUS da competência do mês dessa segunda-feira. Semana sem leito
  não entra: a ocupação não se define. Gera as CTEs `limites` e `semanas`.
#}
{% macro grade_semanal_leitos(origem, chaves) -%}
limites as (
    select
        {{ chaves | join(', ') }},
        competencia,
        leitos_sus,
        cast(date_trunc('week', competencia) as date) as primeira,
        cast(date_trunc('week', competencia + interval 1 month - interval 1 day) as date) as ultima
    from {{ ref(origem) }}
    where leitos_sus > 0
),
semanas as (
    select
        {%- for c in chaves %}
        l.{{ c }},
        {%- endfor %}
        l.leitos_sus,
        cast(s.semana as date) as semana
    from limites as l,
    lateral generate_series(l.primeira, l.ultima, interval 7 day) as s(semana)
    where cast(date_trunc('month', cast(s.semana as date)) as date) = l.competencia
)
{%- endmacro %}

{# Paciente-dias por chave e semana: uma linha de int_paciente_dia é um paciente-dia. Gera a CTE `dias`. #}
{% macro paciente_dias_semanais(chaves) -%}
dias as (
    select {{ chaves | join(', ') }}, semana, count(*)::bigint as paciente_dias
    from {{ ref('int_paciente_dia') }}
    group by {{ chaves | join(', ') }}, semana
)
{%- endmacro %}

{#
  Semana provisória: a AIH do mês ainda pode chegar. Vale a tabela de
  maturidade da UF; sem ela, menos de 3 competências observadas depois do mês.
  `juntar_maturidade` faz os joins (aliases `mat` e `ref`) que
  `semana_provisoria` usa.
#}
{% macro juntar_maturidade(cod_uf, semana) -%}
left join {{ ref('stg_maturidade') }} as mat
    on mat.uf = {{ uf_sigla(cod_uf) }}
   and mat.mes_saida = cast(date_trunc('month', {{ semana }}) as date)
left join (
    select uf, max(competencia) as competencia
    from {{ ref('stg_carga_vigente') }}
    where fonte = 'SIH_RD'
    group by 1
) as ref
    on ref.uf = {{ uf_sigla(cod_uf) }}
{%- endmacro %}

{% macro semana_provisoria(semana) -%}
    coalesce(
        mat.status = 'provisório',
        date_diff('month', cast(date_trunc('month', {{ semana }}) as date), ref.competencia) < 3,
        true
    )
{%- endmacro %}

{#
  Métricas por ano (tabelas metrica_*_ano). `combinacao` diz como juntar anos
  ou lugares sem redefinir a métrica: o painel segue essa regra, e a média de
  percentuais nunca é uma delas.
#}
{% macro metricas_anuais() -%}
    count(*)::bigint as semanas,
    count(*) filter (where acima_de_85)::bigint as semanas_acima_de_85,
    sum(paciente_dias)::bigint as paciente_dias,
    sum({{ leito_dias('leitos_sus') }})::bigint as leito_dias,
    {{ razao_ocupacao('sum(paciente_dias)', 'sum(' ~ leito_dias('leitos_sus') ~ ')') }} as ocupacao_periodo,
    max(ocupacao) as pico_ocupacao,
    bool_or(provisoria) as tem_semana_provisoria,
    {{ limiar_ocupacao() }} as limiar_ocupacao
{%- endmacro %}

{#
  Catálogo: nome, definição, fórmula (o SQL que as macros geram), unidade, grão
  e regra de combinação. Vira a tabela consumo.metrica_definicao.
#}
{% macro catalogo_metricas() -%}
    {{ return([
        {
            'nome': 'paciente_dias',
            'descricao': 'Dias de internação SUS na semana: cada AIH conta um dia por dia de permanência, da véspera da alta para trás.',
            'unidade': 'paciente-dia',
            'formula': 'count(*) sobre int_paciente_dia',
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'soma',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento, metrica_*_ano',
        },
        {
            'nome': 'leitos_sus',
            'descricao': 'Leitos SUS cadastrados no CNES na competência do mês da segunda-feira da semana, pela versão do cadastro vigente.',
            'unidade': 'leito',
            'formula': 'sum(qt_sus) da competência',
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'soma entre lugares na mesma semana; entre semanas, usar leito_dias',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento',
        },
        {
            'nome': 'leito_dias',
            'descricao': 'Capacidade da semana em dias de leito.',
            'unidade': 'leito-dia',
            'formula': leito_dias('leitos_sus') | trim,
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'soma',
            'onde': 'metrica_*_ano',
        },
        {
            'nome': 'ocupacao',
            'descricao': 'Ocupação estimada da semana. Pode passar de 1: paciente-dias e leitos cadastrados são agregados, não contagem física.',
            'unidade': 'fração (0,85 = 85%)',
            'formula': ocupacao('paciente_dias', 'leitos_sus') | trim,
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'não se combina: refazer pela razão das somas (ocupacao_periodo)',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento',
        },
        {
            'nome': 'leitos_ocupados_estimados',
            'descricao': 'Leitos que a demanda da semana ocuparia em média, para comparar com leitos_sus na mesma escala.',
            'unidade': 'leito',
            'formula': leitos_ocupados_estimados('paciente_dias') | trim,
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'soma entre lugares na mesma semana',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento',
        },
        {
            'nome': 'limiar_ocupacao',
            'descricao': 'Limiar de excesso da pergunta de gestão (E1).',
            'unidade': 'fração',
            'formula': limiar_ocupacao() | trim,
            'grao': 'plataforma',
            'combinacao': 'constante',
            'onde': 'todas as tabelas de métrica',
        },
        {
            'nome': 'acima_de_85',
            'descricao': 'A semana passou do limiar de ocupação.',
            'unidade': 'booleano',
            'formula': acima_do_limiar('ocupacao') | trim,
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'contar (semanas_acima_de_85)',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento',
        },
        {
            'nome': 'provisoria',
            'descricao': 'A AIH do mês da semana ainda pode chegar: mês provisório na maturidade da UF ou menos de 3 competências observadas depois dele.',
            'unidade': 'booleano',
            'formula': semana_provisoria('semana') | trim,
            'grao': 'região ou hospital × semana ISO',
            'combinacao': 'ou lógico (tem_semana_provisoria)',
            'onde': 'ocupacao_semana_regiao, ocupacao_semana_estabelecimento, metrica_*_ano',
        },
        {
            'nome': 'semanas_acima_de_85',
            'descricao': 'Quantas semanas do ano passaram do limiar.',
            'unidade': 'semana',
            'formula': 'count(*) filter (where acima_de_85)',
            'grao': 'região ou hospital × ano',
            'combinacao': 'soma',
            'onde': 'metrica_regiao_ano, metrica_estabelecimento_ano',
        },
        {
            'nome': 'pico_ocupacao',
            'descricao': 'Maior ocupação semanal do ano.',
            'unidade': 'fração',
            'formula': 'max(ocupacao)',
            'grao': 'região ou hospital × ano',
            'combinacao': 'máximo',
            'onde': 'metrica_regiao_ano, metrica_estabelecimento_ano',
        },
        {
            'nome': 'ocupacao_periodo',
            'descricao': 'Ocupação de um período: total de paciente-dias sobre total de leito-dias. Não é a média das ocupações semanais.',
            'unidade': 'fração',
            'formula': razao_ocupacao('sum(paciente_dias)', 'sum(leito_dias)') | trim,
            'grao': 'região ou hospital × ano',
            'combinacao': 'refazer a razão com a soma de paciente_dias e de leito_dias',
            'onde': 'metrica_regiao_ano, metrica_estabelecimento_ano',
        },
        {
            'nome': 'paciente_dias_excesso',
            'descricao': 'Paciente-dias de um capítulo da CID-10 nas semanas acima do limiar. Capítulos com menos de k internações na semana estão no grupo SUP (LGPD).',
            'unidade': 'paciente-dia',
            'formula': 'sum(paciente_dias) where acima_de_85',
            'grao': 'região ou hospital × ano × capítulo',
            'combinacao': 'soma',
            'onde': 'metrica_causa_excesso_regiao_ano, metrica_causa_excesso_estabelecimento_ano',
        },
        {
            'nome': 'parcela_excesso',
            'descricao': 'Fração dos paciente-dias em excesso que coube ao capítulo. Não indica causalidade.',
            'unidade': 'fração',
            'formula': 'paciente_dias_excesso / sum(paciente_dias_excesso) no recorte',
            'grao': 'região ou hospital × ano × capítulo',
            'combinacao': 'refazer com a soma de paciente_dias_excesso',
            'onde': 'metrica_causa_excesso_regiao_ano, metrica_causa_excesso_estabelecimento_ano',
        },
    ]) }}
{%- endmacro %}
