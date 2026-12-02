"""Mede as formas de entregar o dado comparadas no ADR 0005, na carga publicada.

    python -m reverso.medir_opcoes      (no orquestrador, com o perfil e3 no ar)

A. Opção nula: CSV agendado. Exporta, como o painel exportaria, as tabelas
   que o painel lê e a janela de alertas. Mede tempo e bytes, e quantas
   regiões quem recebe o arquivo passa a ver (o arquivo não tem RLS).
B. O destino puxa: a fila consultaria o warehouse com login próprio. Mede a
   consulta da janela, a mesma que o ETL reverso faz.
C. O ETL reverso empurra (escolhida): mede o envio inteiro (ler, montar,
   POST, registrar) e se reenviar cria alerta novo.

Grava em medicoes/e4/disponibilizacao_AAAA-MM-DD.txt.
"""

from __future__ import annotations

import io
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

import psycopg

from reverso.enviar import CONSULTA, enviar
from transformacao.caminhos import pasta_medicoes

HOST = os.environ.get("PGHOST", "postgres")
BANCO = os.environ.get("POSTGRES_DB", "leitos")
SENHAS = {
    "painel_leitor": os.environ.get("PAINEL_PASSWORD", "painel"),
    "gestor_central": os.environ.get("GESTOR_PASSWORD", "gestor"),
    "etl_reverso": os.environ.get("ETL_REVERSO_PASSWORD", "reverso"),
}
TABELAS_PAINEL = (
    "ocupacao_semana_regiao", "ocupacao_semana_estabelecimento", "metrica_regiao_ano",
    "metrica_estabelecimento_ano", "metrica_causa_excesso_regiao_ano",
    "metrica_causa_excesso_estabelecimento_ano", "metrica_definicao", "dim_regiao_saude",
)
REPETICOES = 5


def _conectar(papel: str) -> psycopg.Connection:
    return psycopg.connect(host=HOST, dbname=BANCO, user=papel, password=SENHAS[papel])


def _mediana_ms(funcao, n: int = REPETICOES) -> tuple[float, object]:
    tempos, resultado = [], None
    for _ in range(n):
        inicio = time.perf_counter()
        resultado = funcao()
        tempos.append((time.perf_counter() - inicio) * 1000)
    return statistics.median(tempos), resultado


def _exportar_csv(con: psycopg.Connection, sql: str) -> bytes:
    saida = io.BytesIO()
    with con.cursor().copy(f"COPY ({sql}) TO STDOUT WITH (FORMAT csv, HEADER)") as copia:
        for bloco in copia:
            saida.write(bloco)
    return saida.getvalue()


def main() -> int:
    linhas = [f"Formas de entregar o dado (ADR 0005) — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", ""]

    # ── A. CSV agendado ────────────────────────────────────────────────
    with _conectar("painel_leitor") as con:
        def exportar_painel():
            return {t: _exportar_csv(con, f"SELECT * FROM consumo.{t}") for t in TABELAS_PAINEL}
        ms_painel, arquivos = _mediana_ms(exportar_painel)
        fim = con.execute("SELECT max(semana) FROM consumo.ocupacao_semana_regiao").fetchone()[0]
        janela = CONSULTA.replace("%(dias)s", f"interval '{8 * 7} days'")
        ms_alertas, csv_alertas = _mediana_ms(lambda: _exportar_csv(con, janela))
        regioes_arquivo = con.execute(
            "SELECT count(DISTINCT cod_regiao_saude) FROM consumo.ocupacao_semana_estabelecimento"
        ).fetchone()[0]
    linhas_alertas = csv_alertas.count(b"\n") - 1
    bytes_painel = sum(len(v) for v in arquivos.values())
    linhas_painel = sum(v.count(b"\n") - 1 for v in arquivos.values())
    with _conectar("gestor_central") as con:
        regioes_gestor = con.execute(
            "SELECT count(DISTINCT cod_regiao_saude) FROM consumo.ocupacao_semana_estabelecimento"
        ).fetchone()[0]
    linhas += [
        "A. Opção nula: CSV agendado (COPY ... TO STDOUT como painel_leitor, mediana de 5)",
        f"   tabelas do painel: {len(arquivos)} arquivos, {linhas_painel} linhas, {bytes_painel / 1024:.1f} KiB, {ms_painel:.1f} ms",
        f"   janela de alertas (8 semanas até {fim}): {linhas_alertas} linhas, "
        f"{len(csv_alertas) / 1024:.1f} KiB, {ms_alertas:.1f} ms",
        f"   regiões no arquivo de hospitais: {regioes_arquivo}; o gestor_central lê no banco (RLS): {regioes_gestor}",
        "   o arquivo não diz se foi lido, não devolve o andamento do regulador e reentregue não se deduplica sozinho",
        "",
    ]

    # ── B. O destino puxa ─────────────────────────────────────────────
    with _conectar("etl_reverso") as con:
        ms_puxar, linhas_janela = _mediana_ms(
            lambda: con.execute(CONSULTA, {"dias": timedelta(weeks=8)}).fetchall(), n=20
        )
    linhas += [
        "B. O destino puxa: a fila consultaria o warehouse (consulta da janela, mediana de 20)",
        f"   {len(linhas_janela)} alertas, {ms_puxar:.1f} ms; exige login da fila no Postgres e acopla a fila ao esquema de consumo",
        "",
    ]

    # ── C. O ETL reverso empurra ──────────────────────────────────────
    resultados = []
    def empurrar():
        resultados.append(enviar())
    ms_empurrar, _ = _mediana_ms(empurrar)
    novos = [r["novos"] for r in resultados]
    linhas += [
        "C. O ETL reverso empurra (escolhida): ler + montar + POST + registrar, mediana de 5",
        f"   {resultados[-1]['alertas']} alertas, {ms_empurrar:.1f} ms; alertas novos por envio: {novos} "
        "(o primeiro cria, os seguintes só atualizam)",
        "",
    ]

    texto = "\n".join(linhas)
    pasta = pasta_medicoes().parent / "e4"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"disponibilizacao_{datetime.now():%Y-%m-%d}.txt"
    destino.write_text(texto + "\n", encoding="utf-8")
    print(texto)
    print(f"Gravado em {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
