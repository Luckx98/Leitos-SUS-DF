{#
  Supressão de células pequenas (LGPD). Numa célula de causa (região ou
  hospital, semana, capítulo da CID-10) com menos de k internações distintas,
  o capítulo identificaria a doença de poucas pessoas num lugar e numa semana
  conhecidos. Essas células são somadas num único grupo, "capítulos
  suprimidos": o total de paciente-dias da semana fica igual, a parcela continua
  somando 1, e o capítulo deixa de ser publicado.

  k vem da variável `k_minimo_internacoes` (padrão 5). Medição em
  medicoes/e4/reidentificacao_*.txt; decisão em docs/e4/02-lgpd.md.
#}

{% macro k_minimo() -%}
    {{ var('k_minimo_internacoes', 5) }}
{%- endmacro %}

{% macro capitulo_suprimido() -%}
    'SUP'
{%- endmacro %}

{% macro causa_com_supressao(chaves) -%}
{%- set k = k_minimo() -%}
base as (
    select
        {{ chaves | join(', ') }},
        semana,
        capitulo_cid,
        any_value(capitulo_nome) as capitulo_nome,
        count(*)::bigint as paciente_dias,
        count(distinct n_aih)::bigint as internacoes
    from {{ ref('int_paciente_dia') }}
    group by {{ chaves | join(', ') }}, semana, capitulo_cid
),
protegida as (
    select
        {{ chaves | join(', ') }},
        semana,
        case when internacoes < {{ k }} then {{ capitulo_suprimido() }} else capitulo_cid end as capitulo_cid,
        case
            when internacoes < {{ k }} then 'Capítulos com menos de {{ k }} internações (suprimidos)'
            else capitulo_nome
        end as capitulo_nome,
        paciente_dias,
        internacoes
    from base
),
celula as (
    select
        {{ chaves | join(', ') }},
        semana,
        capitulo_cid,
        any_value(capitulo_nome) as capitulo_nome,
        sum(paciente_dias)::bigint as paciente_dias,
        -- Uma AIH tem um só CID principal: a soma por capítulo não conta duas vezes.
        sum(internacoes)::bigint as internacoes
    from protegida
    group by {{ chaves | join(', ') }}, semana, capitulo_cid
)
{%- endmacro %}
