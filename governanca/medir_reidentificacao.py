"""Mede o risco de reidentificação em cada camada, com os dados do próprio domínio.

Para uma combinação de atributos (quase-identificadores), conta quantas
internações ficam sozinhas (k = 1) ou em grupos com menos de 5 (k < 5). Quem
conhece esses atributos de uma pessoa (vizinho, colega, empregador) acha a
internação dela quando k = 1, e com ela o diagnóstico.

Também conta as células de causa com menos de k internações antes da supressão
e quanto do paciente-dia ficou no grupo suprimido depois.

    python -m governanca.medir_reidentificacao     # grava em medicoes/e4/
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import psycopg

from loader.config import DIR_AMOSTRA
from loader.dbf import ler

K = 5


def _linha(nome: str, chaves: list[tuple]) -> str:
    grupos = Counter(chaves)
    total = len(chaves)
    unicos = sum(1 for c in chaves if grupos[c] == 1)
    abaixo = sum(1 for c in chaves if grupos[c] < K)
    return f"  {nome:<62} {total:>9} {unicos / total:>8.1%} {abaixo / total:>8.1%}"


def _cabecalho() -> str:
    return f"  {'combinação':<62} {'registros':>9} {'k = 1':>8} {'k < 5':>8}"


COMBOS_BRUTO = {
    "NASC + SEXO + CEP": ("NASC", "SEXO", "CEP"),
    "NASC + SEXO + MUNIC_RES": ("NASC", "SEXO", "MUNIC_RES"),
    "NASC + SEXO + CNES (hospital)": ("NASC", "SEXO", "CNES"),
    "IDADE + SEXO + RACA_COR + MUNIC_RES": ("IDADE", "COD_IDADE", "SEXO", "RACA_COR", "MUNIC_RES"),
    "  + CNES + DT_INTER": ("IDADE", "COD_IDADE", "SEXO", "RACA_COR", "MUNIC_RES", "CNES", "DT_INTER"),
    "  + DT_SAIDA (o que o recorte ainda tem)": (
        "IDADE", "COD_IDADE", "SEXO", "RACA_COR", "MUNIC_RES", "CNES", "DT_INTER", "DT_SAIDA"),
}


def _medir_arquivo(saida: list[str], titulo: str, arquivo: Path) -> None:
    linhas = list(ler(arquivo))
    colunas = set(linhas[0])
    saida += [f"{titulo} ({arquivo.name}, {len(linhas)} AIHs, {len(colunas)} colunas)", _cabecalho()]
    for nome, campos in COMBOS_BRUTO.items():
        if set(campos) <= colunas:
            saida.append(_linha(nome, [tuple(r[c] for c in campos) for r in linhas]))
        else:
            saida.append(f"  {nome:<62} {'coluna ausente no arquivo':>27}")
    for campo in ("NASC", "CEP", "RACA_COR"):
        preenchido = sum(1 for r in linhas if r.get(campo, "").strip())
        saida.append(f"  {campo} preenchido em {preenchido} de {len(linhas)}"
                     + ("" if campo in colunas else " (coluna ausente)"))


def medir_bruto(saida: list[str]) -> None:
    # Opcional: o .dbc original do FTP, para comparar com o recorte (governanca/gerar_amostra.py).
    original = os.environ.get("RD_ORIGINAL")
    if original:
        _medir_arquivo(saida, "1a. Arquivo original do DATASUS, fora do repositório", Path(original))
        saida.append("")
    _medir_arquivo(saida, "1b. Recorte versionado no git", DIR_AMOSTRA / "RDDF2501.dbf")


def _medir_sql(con, saida: list[str], titulo: str, tabela: str, combos: dict[str, str]) -> None:
    total = con.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]
    saida += ["", f"{titulo} ({tabela}, {total} registros)", _cabecalho()]
    for nome, colunas in combos.items():
        chaves = [tuple(r) for r in con.execute(f"SELECT {colunas} FROM {tabela}")]
        saida.append(_linha(nome, chaves))


CELULAS = """
WITH dia AS (
    SELECT n_aih, cnes, cod_regiao_saude, capitulo_cid,
           generate_series(dt_saida - dias_permanencia, dt_saida - 1, interval '1 day')::date AS d
    FROM consumo.fato_internacao
    WHERE dias_permanencia > 0 AND cod_regiao_saude IS NOT NULL
), celula AS (
    SELECT {chave}, date_trunc('week', d) AS semana, capitulo_cid, count(DISTINCT n_aih) AS n
    FROM dia GROUP BY {chave}, 2, 3
)
SELECT count(*), count(*) FILTER (WHERE n < %(k)s), count(*) FILTER (WHERE n = 1) FROM celula
"""

SUPRIMIDO = """
SELECT count(*) FILTER (WHERE capitulo_cid = 'SUP'),
       count(*),
       coalesce(sum(paciente_dias) FILTER (WHERE capitulo_cid = 'SUP'), 0)::numeric
         / nullif(sum(paciente_dias), 0)
FROM consumo.{tabela}
"""


def medir_celulas(con, saida: list[str]) -> None:
    saida += ["", f"4. Células de causa (lugar × semana × capítulo da CID-10), k mínimo = {K}"]
    for grao, chave, tabela in (
        ("região", "cod_regiao_saude", "causa_semana_regiao"),
        ("hospital", "cnes", "causa_semana_estabelecimento"),
    ):
        total, abaixo, uma = con.execute(CELULAS.format(chave=chave), {"k": K}).fetchone()
        saida.append(f"  sem supressão, grão {grao:<8}: {total:>6} células; {abaixo:>6} com menos de {K} "
                     f"internações ({abaixo / total:.1%}); {uma:>6} com uma só ({uma / total:.1%})")
        sup, linhas, parcela = con.execute(SUPRIMIDO.format(tabela=tabela)).fetchone()
        saida.append(f"  publicado,      grão {grao:<8}: {linhas:>6} linhas; {sup:>6} grupos suprimidos; "
                     f"{float(parcela or 0):.1%} do paciente-dia no grupo suprimido")


def main() -> int:
    saida = [f"Risco de reidentificação — {date.today():%Y-%m-%d}", ""]
    medir_bruto(saida)
    with psycopg.connect(os.environ["DATABASE_URL"]) as con:
        _medir_sql(con, saida, "2. Origem", "public.internacao", {
            "idade + sexo + raça/cor + município de residência": "idade, cod_idade, sexo, raca_cor, municipio_residencia",
            "  + hospital + data de internação": "idade, cod_idade, sexo, raca_cor, municipio_residencia, cnes, dt_internacao",
            "  + data de saída (o que a origem guarda)": "idade, cod_idade, sexo, raca_cor, municipio_residencia, cnes, dt_internacao, dt_saida",
        })
        _medir_sql(con, saida, "3a. Fato por AIH no consumo (só o dono lê)", "consumo.fato_internacao", {
            "município + hospital + saída + permanência": "municipio_residencia, cnes, dt_saida, dias_permanencia",
            "hospital + saída + permanência (o que o analista lia até a 0010)": "cnes, dt_saida, dias_permanencia",
            "hospital + saída + permanência + CID": "cnes, dt_saida, dias_permanencia, cid_principal",
        })
        _medir_sql(con, saida, "3b. Fato generalizado do analista", "consumo.fato_internacao_analista", {
            "hospital + semana": "cnes, semana_saida",
            "hospital + semana + faixa + capítulo (chave do k-anonimato)":
                "semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid",
        })
        publicadas = con.execute("SELECT count(*) FROM consumo.fato_internacao_analista").fetchone()[0]
        total = con.execute("SELECT count(*) FROM consumo.fato_internacao").fetchone()[0]
        niveis = dict(con.execute(
            "SELECT nivel_generalizacao, count(*) FROM consumo.fato_internacao_analista GROUP BY 1"
        ).fetchall())
        saida.append(
            "  generalização: " + ", ".join(f"nível {n}: {niveis.get(n, 0)}" for n in range(4))
            + f"; não publicadas: {total - publicadas} de {total} ({(total - publicadas) / total:.1%})"
        )
        medir_celulas(con, saida)

    texto = "\n".join(saida) + "\n"
    print(texto, end="")
    destino = Path(os.environ.get("DIR_MEDICOES", "medicoes")) / "e4" / f"reidentificacao_{date.today():%Y-%m-%d}.txt"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")
    print(f"Gravado em {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
