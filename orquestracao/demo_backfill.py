"""Backfill por ano: esvazia o consumo, reconstrói ano a ano e recria os índices.

Os anos vão do primeiro dia de internação ao último dia de saída da carga, não só
os anos com semana de leito: uma AIH de 01/2025 com saída em 2024 entra no fato de
2024, e o paciente-dia de dezembro entra na causa daquele ano. Com a lista só das
semanas com leito, reconstruir o consumo perdia essas linhas (ADR 0003, revisão da E4).
"""

from __future__ import annotations

import os
import sys
from datetime import datetime

import duckdb
import psycopg
from dagster import materialize

from orquestracao.definicoes import consumo_ano
from transformacao.caminhos import caminho_duckdb, pasta_medicoes
from transformacao.explicar import explicar
from transformacao.fontes import configurar_s3
from transformacao.pipeline import construir
from transformacao.publicar import publicar


def _contar() -> tuple[int, int]:
    with psycopg.connect(os.environ["DATABASE_URL"]) as pg:
        total, anos = pg.execute(
            "SELECT count(*), count(DISTINCT ano) FROM consumo.ocupacao_semana_regiao"
        ).fetchone()
    return int(total), int(anos)


def anos_com_dado() -> list[int]:
    """Todo ano em que a carga tem saída, paciente-dia ou semana com leito."""
    try:
        con = duckdb.connect(str(caminho_duckdb()), read_only=True)
    except duckdb.IOException:
        con = duckdb.connect(str(caminho_duckdb()))
    configurar_s3(con)
    primeiro, ultimo = con.execute(
        """
        SELECT min(ano), max(ano) FROM (
            SELECT year(date_trunc('week', cast(dt_saida - dias_permanencia AS date))) AS ano
            FROM intermediate.int_internacao
            UNION ALL SELECT year(dt_saida) FROM intermediate.int_internacao
            UNION ALL SELECT ano FROM intermediate.int_semana
        )
        """
    ).fetchone()
    con.close()
    return list(range(primeiro, ultimo + 1)) if primeiro is not None else []


def main() -> int:
    linhas = [f"# Backfill por ano — {datetime.now():%Y-%m-%d %H:%M}", ""]
    construir([2020], serie_completa=False)
    publicar([2020], substituir=True)
    total, distintos = _contar()
    linhas.append(f"depois de publicar só 2020 (ano sem competência nesta carga): {total} linhas, {distintos} anos")

    for ano in anos_com_dado():
        resultado = materialize([consumo_ano], partition_key=str(ano), raise_on_error=False)
        total, distintos = _contar()
        linhas.append(
            f"backfill {ano}: sucesso={resultado.success} → {total} linhas, {distintos} anos no consumo"
        )
        if not resultado.success:
            destino = pasta_medicoes() / f"backfill_{datetime.now():%Y-%m-%d}.txt"
            destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
            print("\n".join(linhas))
            return 1

    explicar()
    linhas.append("índices recriados e planos atualizados")
    destino = pasta_medicoes() / f"backfill_{datetime.now():%Y-%m-%d}.txt"
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
