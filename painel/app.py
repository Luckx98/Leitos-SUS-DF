"""Painel de ocupação estimada por região de saúde e estabelecimento."""

from __future__ import annotations

import os
from datetime import date

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

st.set_page_config(page_title="Leitos SUS-DF", layout="wide")
st.markdown(
    """
    <style>
    div[data-testid="stMetric"] {
        background: var(--secondary-background-color);
        padding: 0.75rem 1rem;
        border-radius: 0.75rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _consultar(sql: str, parametros: tuple = ()) -> pd.DataFrame:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conexao, conexao.cursor() as cursor:
        cursor.execute(sql, parametros)
        colunas = [item.name for item in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=colunas)


@st.cache_data(ttl=300)
def carregar(uf: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ocupacao = _consultar(
        """
        SELECT r.nome AS regiao, o.cod_regiao_saude, o.semana, o.ano, o.paciente_dias,
               o.leitos_sus, o.ocupacao, o.acima_de_85, o.provisoria
        FROM consumo.ocupacao_semana_regiao o
        JOIN consumo.dim_regiao_saude r USING (cod_regiao_saude)
        WHERE r.cod_uf = %s
        ORDER BY o.semana, r.nome
        """,
        (uf,),
    )
    causas = _consultar(
        """
        SELECT o.cod_regiao_saude, c.semana, c.capitulo_cid, c.capitulo_nome,
               c.paciente_dias, c.parcela
        FROM consumo.causa_semana_regiao c
        JOIN consumo.ocupacao_semana_regiao o USING (cod_regiao_saude, semana)
        JOIN consumo.dim_regiao_saude r ON r.cod_regiao_saude = o.cod_regiao_saude
        WHERE o.acima_de_85 AND r.cod_uf = %s
        """,
        (uf,),
    )
    hospitais = _consultar(
        """
        SELECT
            o.ano,
            o.cnes,
            max(o.estabelecimento) AS estabelecimento,
            max(o.tipo_unidade) AS tipo_unidade,
            o.cod_regiao_saude,
            max(r.nome) AS regiao,
            count(*) FILTER (WHERE o.acima_de_85) AS semanas_acima,
            count(*) AS semanas_observadas,
            max(o.ocupacao) AS pico_ocupacao
        FROM consumo.ocupacao_semana_estabelecimento o
        JOIN consumo.dim_regiao_saude r USING (cod_regiao_saude)
        WHERE r.cod_uf = %s
        GROUP BY o.ano, o.cnes, o.cod_regiao_saude
        ORDER BY o.ano, semanas_acima DESC, pico_ocupacao DESC, estabelecimento
        """,
        (uf,),
    )
    freshness = _consultar(
        """
        SELECT construida_em, atraso_horas, sla_horas, dentro_do_sla
        FROM consumo.controle_freshness
        WHERE tabela = 'ocupacao_semana_regiao'
        """
    )
    return ocupacao, causas, hospitais, freshness


@st.cache_data(ttl=300)
def carregar_hospital(
    uf: str,
    cnes: str,
    cod_regiao: str,
    inicio_periodo: date,
    fim_periodo: date,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    ocupacao = _consultar(
        """
        SELECT estabelecimento, tipo_unidade, semana, paciente_dias, leitos_sus,
               ocupacao, acima_de_85, provisoria
        FROM consumo.ocupacao_semana_estabelecimento o
        JOIN consumo.dim_regiao_saude r USING (cod_regiao_saude)
        WHERE r.cod_uf = %s AND o.cnes = %s AND o.cod_regiao_saude = %s
          AND o.semana >= %s AND o.semana < %s
        ORDER BY semana
        """,
        (uf, cnes, cod_regiao, inicio_periodo, fim_periodo),
    )
    causas = _consultar(
        """
        SELECT c.capitulo_cid, c.capitulo_nome, sum(c.paciente_dias)::bigint AS paciente_dias
        FROM consumo.causa_semana_estabelecimento c
        JOIN consumo.ocupacao_semana_estabelecimento o
          USING (cnes, cod_regiao_saude, semana)
        WHERE c.cnes = %s AND c.cod_regiao_saude = %s AND o.acima_de_85
          AND o.semana >= %s AND o.semana < %s
        GROUP BY c.capitulo_cid, c.capitulo_nome
        ORDER BY paciente_dias DESC
        """,
        (cnes, cod_regiao, inicio_periodo, fim_periodo),
    )
    return ocupacao, causas


def _rotulo_hospital(linha: pd.Series) -> str:
    cnes = str(linha["cnes"]).strip()
    nome = str(linha["estabelecimento"]).strip()
    if nome.startswith("CNES "):
        return nome
    return f"{nome} · CNES {cnes}"


def _eixo_semana(semanas: pd.Series) -> alt.Axis:
    datas = pd.to_datetime(semanas).dropna().drop_duplicates().sort_values().tolist()
    return alt.Axis(
        values=datas,
        format="%d %b %Y",
        labelAngle=-45,
        labelOverlap="greedy",
    )


def _escolher_visualizacao(chave: str, padrao: str = "Gráfico") -> bool:
    modo = st.segmented_control(
        "Exibir como",
        options=["Gráfico", "Tabela"],
        default=padrao,
        key=f"visualizacao-{chave}",
        label_visibility="collapsed",
    )
    return modo == "Gráfico"


def _tabela_ocupacao(serie: pd.DataFrame) -> pd.DataFrame:
    tabela = serie.copy()
    tabela["semana"] = pd.to_datetime(tabela["semana"]).dt.strftime("%d/%m/%Y")
    tabela["ocupação"] = tabela["ocupacao"].map(lambda valor: f"{valor:.1%}")
    tabela["situação"] = tabela["provisoria"].map(
        lambda valor: "provisória" if valor else "madura"
    )
    colunas = ["semana", "ocupação", "paciente_dias", "leitos_sus", "situação"]
    if "regiao" in tabela.columns:
        colunas.insert(0, "regiao")
    return tabela[colunas].rename(
        columns={
            "regiao": "Região",
            "semana": "Semana",
            "paciente_dias": "Paciente-dias",
            "leitos_sus": "Leitos SUS",
        }
    )


def _mostrar_tabela(dados: pd.DataFrame) -> None:
    st.dataframe(dados, hide_index=True, width="stretch")


def _grafico_regional(recorte: pd.DataFrame, todas_regioes: bool) -> None:
    serie = (
        alt.Chart(recorte)
        .mark_line(point=True)
        .encode(
            x=alt.X("semana:T", title="Semana", axis=_eixo_semana(recorte["semana"])),
            y=alt.Y(
                "ocupacao:Q",
                title="Ocupação estimada",
                axis=alt.Axis(format="%"),
                scale=alt.Scale(zero=True),
            ),
            tooltip=[
                "regiao",
                alt.Tooltip("semana:T", title="Semana"),
                alt.Tooltip("ocupacao:Q", title="Ocupação", format=".1%"),
                "paciente_dias",
                "leitos_sus",
            ],
        )
    )
    if todas_regioes:
        serie = serie.encode(
            color=alt.Color(
                "regiao:N",
                title="Região de saúde",
                legend=alt.Legend(labelLimit=0),
                scale=alt.Scale(
                    domain=sorted(recorte["regiao"].unique()),
                    scheme="tableau20",
                ),
            )
        )
    limite = alt.Chart(pd.DataFrame({"ocupacao": [0.85]})).mark_rule(
        strokeDash=[6, 4], color="#b45309"
    ).encode(y="ocupacao:Q")
    st.altair_chart(serie + limite, use_container_width=True)


def _grafico_demanda_capacidade(serie: pd.DataFrame) -> None:
    ocupacao_estimada = serie[["semana", "paciente_dias"]].assign(
        serie="Leitos ocupados (estimativa)",
        leitos=serie["paciente_dias"] / 7,
    )
    capacidade = serie[["semana", "leitos_sus"]].rename(
        columns={"leitos_sus": "leitos"}
    ).assign(serie="Leitos cadastrados (CNES)")
    comparacao = pd.concat([ocupacao_estimada[["semana", "serie", "leitos"]], capacidade])
    grafico = (
        alt.Chart(comparacao)
        .mark_line(point=True)
        .encode(
            x=alt.X(
                "semana:T",
                title="Semana",
                scale=alt.Scale(domain=[serie["semana"].min(), serie["semana"].max()]),
                axis=_eixo_semana(serie["semana"]),
            ),
            y=alt.Y("leitos:Q", title="Leitos", scale=alt.Scale(zero=True)),
            color=alt.Color(
                "serie:N",
                title=None,
                legend=alt.Legend(orient="bottom", direction="horizontal", labelLimit=0),
                scale=alt.Scale(
                    domain=["Leitos ocupados (estimativa)", "Leitos cadastrados (CNES)"],
                    range=["#3B82F6", "#F59E0B"],
                ),
            ),
            tooltip=[
                alt.Tooltip("semana:T", title="Semana"),
                alt.Tooltip("serie:N", title="Série"),
                alt.Tooltip("leitos:Q", title="Leitos", format=",.1f"),
            ],
        )
        .properties(
            title="Leitos ocupados estimados e capacidade cadastrada",
            height=300,
        )
    )
    st.altair_chart(grafico, use_container_width=True)
    st.caption(
        "Leitos ocupados estimados = paciente-dias da semana ÷ 7. A capacidade cadastrada vem "
        "do CNES mensal associado à segunda-feira da semana. As duas séries usam a mesma escala; "
        "a comparação não identifica a causa operacional da pressão."
    )


def _grafico_causas(causas: pd.DataFrame, contexto: str) -> None:
    if causas.empty:
        st.write("Sem semanas acima de 85%, não há excesso para abrir por causa.")
        return
    resumo = causas.groupby("capitulo_nome", as_index=False)["paciente_dias"].sum().sort_values(
        "paciente_dias", ascending=False
    )
    total_paciente_dias = resumo["paciente_dias"].sum()
    if total_paciente_dias > 0:
        principal = resumo.iloc[0]
        parcela_principal = principal["paciente_dias"] / total_paciente_dias
        st.caption(
            f"Maior participação: {principal['capitulo_nome']} — "
            f"{parcela_principal:.1%} dos paciente-dias por capítulo neste recorte. "
            "Isso não indica causalidade."
        )
    else:
        st.caption("Não há paciente-dias positivos por capítulo neste recorte.")
    if _escolher_visualizacao(contexto):
        barras = (
            alt.Chart(resumo)
            .mark_bar(color="#426F9B")
            .encode(
                x=alt.X("paciente_dias:Q", title="Paciente-dias nas semanas acima de 85%"),
                y=alt.Y(
                    "capitulo_nome:N",
                    sort="-x",
                    title=None,
                    axis=alt.Axis(labelLimit=0),
                ),
                tooltip=["capitulo_nome", "paciente_dias"],
            )
            .properties(height=max(280, len(resumo) * 30))
        )
        st.altair_chart(barras, use_container_width=True)
    else:
        tabela = resumo.rename(
            columns={"capitulo_nome": "Capítulo CID-10", "paciente_dias": "Paciente-dias"}
        )
        _mostrar_tabela(tabela)
cabecalho, filtro_uf = st.columns([3, 1])
with cabecalho:
    st.title("Ocupação de leitos SUS")
    st.caption(
        "Acompanhe a pressão nas regiões e hospitais e investigue as semanas críticas."
    )
with filtro_uf:
    uf_nome = st.selectbox("UF", ["Distrito Federal", "Goiás"], key="uf")
uf = "53" if uf_nome.startswith("Distrito") else "52"

with st.expander("Sobre a estimativa de ocupação"):
    st.write(
        "A ocupação é estimada por paciente-dias ÷ (leitos SUS cadastrados × 7). "
        "Os dados não identificam o tipo de leito ocupado por cada AIH; por isso, "
        "o painel não apresenta uma taxa de ocupação por tipo de leito."
    )

try:
    ocupacao, causas, hospitais, freshness = carregar(uf)
except psycopg.Error as erro:
    st.error(f"Não foi possível consultar os dados publicados no schema consumo ({erro}).")
    st.stop()

if ocupacao.empty:
    st.warning("Não há semanas com leito SUS para esta UF no recorte carregado.")
    st.stop()

ocupacao["semana"] = pd.to_datetime(ocupacao["semana"])
if not causas.empty:
    causas["semana"] = pd.to_datetime(causas["semana"])

anos_disponiveis = sorted(ocupacao["semana"].dt.year.unique().tolist())
regioes = ocupacao[["cod_regiao_saude", "regiao"]].drop_duplicates().sort_values("regiao")
opcoes_regiao = [("Todas", "Todas")] + list(regioes.itertuples(index=False, name=None))

if len(anos_disponiveis) > 1:
    ano_inicial, ano_final = st.select_slider(
        "Período (anos)",
        options=anos_disponiveis,
        value=(anos_disponiveis[0], anos_disponiveis[-1]),
    )
else:
    ano_inicial = ano_final = anos_disponiveis[0]
    st.caption(f"Período disponível: {ano_inicial}")

inicio_periodo = date(ano_inicial, 1, 1)
fim_periodo = date(ano_final + 1, 1, 1)
ocupacao = ocupacao[ocupacao["semana"].dt.year.between(ano_inicial, ano_final)].copy()
if not causas.empty:
    causas = causas[causas["semana"].dt.year.between(ano_inicial, ano_final)].copy()
hospitais = hospitais[hospitais["ano"].between(ano_inicial, ano_final)]
hospitais = (
    hospitais.groupby(
        ["cnes", "estabelecimento", "tipo_unidade", "cod_regiao_saude", "regiao"],
        as_index=False,
    )
    .agg(
        semanas_acima=("semanas_acima", "sum"),
        semanas_observadas=("semanas_observadas", "sum"),
        pico_ocupacao=("pico_ocupacao", "max"),
    )
    .sort_values(["semanas_acima", "pico_ocupacao", "estabelecimento"], ascending=[False, False, True])
)

if (ocupacao["semana"].max() - ocupacao["semana"].min()).days < 40:
    st.info(
        "Este recorte é a amostra versionada (uma competência, sem rede). "
        "A série de 2021 a 2025 sobe com MODO=completo."
    )

if not freshness.empty:
    linha = freshness.iloc[0]
    texto = f"Tabela de consumo construída em {linha['construida_em']}. SLA de {int(linha['sla_horas'])} horas."
    if bool(linha["dentro_do_sla"]):
        st.success(texto)
    else:
        st.warning(texto + " Fora do SLA.")

escolha_regiao = st.selectbox(
    "Região de saúde",
    opcoes_regiao,
    format_func=lambda item: item[1],
)
codigo_regiao = escolha_regiao[0]
recorte = ocupacao if codigo_regiao == "Todas" else ocupacao[ocupacao["cod_regiao_saude"] == codigo_regiao]
excesso = recorte[recorte["acima_de_85"]]

st.header("Visão geral")
colunas = st.columns(3)
pico = recorte["ocupacao"].max()
metricas = [
    ("Semanas no recorte", f"{recorte['semana'].nunique()}"),
    ("Região-semanas acima de 85%", f"{len(excesso):,}".replace(",", ".")),
    ("Maior ocupação regional", "—" if pd.isna(pico) else f"{pico:.0%}"),
]
for coluna, (rotulo, valor) in zip(colunas, metricas, strict=True):
    with coluna:
        st.metric(rotulo, valor, border=True)

if recorte["provisoria"].any():
    st.caption(
        "Semanas marcadas como provisórias: a AIH desse mês ainda pode chegar "
        "(menos de 3 competências observadas)."
    )
if (recorte["ocupacao"] > 1).any():
    st.caption(
        "Ocupações estimadas acima de 100% podem ocorrer porque paciente-dias e leitos "
        "cadastrados são agregados; não significam uma contagem física de leitos ocupados."
    )

st.subheader("Ocupação semanal por região")
if _escolher_visualizacao("ocupacao-regional"):
    _grafico_regional(recorte, codigo_regiao == "Todas")
else:
    tabela_regional = _tabela_ocupacao(recorte)
    _mostrar_tabela(tabela_regional)
st.header("Hospitais")
st.subheader("Hospitais com semanas acima de 85%")
hospitais_recorte = hospitais if codigo_regiao == "Todas" else hospitais[
    hospitais["cod_regiao_saude"] == codigo_regiao
]
hospitais_criticos = hospitais_recorte[hospitais_recorte["semanas_acima"] > 0].head(10).copy()
if hospitais_criticos.empty:
    st.write("Nenhum hospital deste recorte teve semana acima de 85%.")
else:
    hospitais_criticos["rotulo"] = hospitais_criticos.apply(_rotulo_hospital, axis=1)
    ranking = (
        alt.Chart(hospitais_criticos)
        .mark_bar(color="#8F614B")
        .encode(
            x=alt.X(
                "semanas_acima:Q",
                title="Semanas acima de 85%",
                axis=alt.Axis(tickMinStep=1, format="d"),
                scale=alt.Scale(domainMin=0, nice=False),
            ),
            y=alt.Y(
                "rotulo:N",
                sort="-x",
                title=None,
                axis=alt.Axis(labelLimit=0),
            ),
            tooltip=[
                "rotulo",
                "regiao",
                "tipo_unidade",
                "semanas_acima",
                alt.Tooltip("pico_ocupacao:Q", title="Pico de ocupação", format=".1%"),
            ],
        )
    )
    tabela_hospitais = hospitais_criticos[
        [
            "estabelecimento",
            "cnes",
            "regiao",
            "tipo_unidade",
            "semanas_acima",
            "semanas_observadas",
            "pico_ocupacao",
        ]
    ].copy()
    tabela_hospitais["pico_ocupacao"] = tabela_hospitais["pico_ocupacao"].map(
        lambda valor: f"{valor:.1%}"
    )
    tabela_hospitais = tabela_hospitais.rename(
        columns={
            "estabelecimento": "Hospital",
            "cnes": "CNES",
            "regiao": "Região",
            "tipo_unidade": "Tipo de unidade",
            "semanas_acima": "Semanas acima de 85%",
            "semanas_observadas": "Semanas observadas",
            "pico_ocupacao": "Pico de ocupação",
        }
    )
    if _escolher_visualizacao("ranking-hospitais", padrao="Tabela"):
        st.altair_chart(ranking, use_container_width=True)
        st.caption("Cada barra representa a quantidade de semanas em que a ocupação estimada passou de 85%.")
    else:
        _mostrar_tabela(tabela_hospitais)

hospitais_opcoes = hospitais_recorte.sort_values(
    ["semanas_acima", "pico_ocupacao", "estabelecimento"], ascending=[False, False, True]
)
chaves_hospital = [
    (str(linha.cnes).strip(), str(linha.cod_regiao_saude).strip())
    for linha in hospitais_opcoes.itertuples(index=False)
]
rotulos_hospital = {
    chave: _rotulo_hospital(linha)
    for chave, (_, linha) in zip(chaves_hospital, hospitais_opcoes.iterrows(), strict=True)
}
hospital_selecionado = st.selectbox(
    "Detalhar hospital",
    [None, *chaves_hospital],
    format_func=lambda chave: "Selecione um hospital" if chave is None else rotulos_hospital[chave],
)

if hospital_selecionado is not None:
    try:
        serie_hospital, causas_hospital = carregar_hospital(
            uf,
            *hospital_selecionado,
            inicio_periodo,
            fim_periodo,
        )
    except psycopg.Error as erro:
        st.error(f"Não foi possível consultar a série do hospital ({erro}).")
        st.stop()

    serie_hospital["semana"] = pd.to_datetime(serie_hospital["semana"])
    hosp_excesso = serie_hospital[serie_hospital["acima_de_85"]]
    unidade = serie_hospital["tipo_unidade"].iloc[0]
    st.markdown(f"**Tipo de unidade CNES:** {unidade}")
    st.subheader("Histórico do hospital")
    if _escolher_visualizacao("historico-hospital"):
        _grafico_regional(
            serie_hospital.assign(regiao=rotulos_hospital[hospital_selecionado]),
            todas_regioes=False,
        )
        st.subheader("Demanda e capacidade ao longo do tempo")
        _grafico_demanda_capacidade(serie_hospital)
    else:
        tabela_hospital = _tabela_ocupacao(serie_hospital)
        _mostrar_tabela(tabela_hospital)
    if hosp_excesso.empty:
        st.info("Este hospital não teve semana acima de 85% no período selecionado.")
    st.subheader("Causas nas semanas críticas do hospital")
    _grafico_causas(causas_hospital, "hospital")

st.header("Causas")
st.subheader("Capítulos da CID nas semanas críticas da região")
if codigo_regiao != "Todas" and not causas.empty:
    causas_regiao = causas[causas["cod_regiao_saude"] == codigo_regiao]
else:
    causas_regiao = causas
_grafico_causas(causas_regiao, "regiao")

st.caption(f"Consulta em {date.today():%d/%m/%Y}. Fonte: SIH/SUS e CNES, agregados no schema consumo.")
