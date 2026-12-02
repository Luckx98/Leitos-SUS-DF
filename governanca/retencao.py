"""Regras de retenção compartilhadas pelo loader, pelo lote e pelo descarte (LGPD).

O registro de cada descarte fica em `lgpd.descarte` (migração 0010). O loader e
o lote consultam esse registro para não trazer de volta o que já foi apagado:
um arquivo RD descartado não é baixado de novo nem reenviado ao bucket.
"""

from __future__ import annotations

import re
from datetime import date

import psycopg

# Prazos da política (docs/e4/02-lgpd.md).
MESES_RETENCAO_BRUTO = 6  # 3 meses da janela de maturidade + 3 de folga
ANOS_COMPLETOS_MICRODADO = 5  # horizonte da pergunta de gestão, mais o ano corrente

# RDDF2501.dbc, e também a chave do bucket: bruto/SIH_RD/<hash>_RDDF2501.dbc
_RD = re.compile(r"(?:^|[/_])RD([A-Z]{2})(\d{2})(\d{2})\.(?:dbc|dbf)$", re.IGNORECASE)


def competencia_rd(nome: str) -> date | None:
    """Competência de um arquivo RD do SIH pelo nome; None se não for RD."""
    encontrado = _RD.search(nome)
    if not encontrado:
        return None
    return date(2000 + int(encontrado[2]), int(encontrado[3]), 1)


def descartado(nome: str, corte: date | None) -> bool:
    """O arquivo RD é de competência anterior ao corte já descartado."""
    competencia = competencia_rd(nome)
    return corte is not None and competencia is not None and competencia < corte


def menos_meses(dia: date, meses: int) -> date:
    total = dia.year * 12 + (dia.month - 1) - meses
    return date(total // 12, total % 12 + 1, 1)


def corte_bruto_rotina(hoje: date) -> date:
    """Corte da rotina mensal: arquivo RD de competência anterior a este mês sai."""
    return menos_meses(date(hoje.year, hoje.month, 1), MESES_RETENCAO_BRUTO)


def corte_microdado(hoje: date) -> date:
    """Primeiro dia da janela do microdado: 5 anos completos antes do ano corrente."""
    return date(hoje.year - ANOS_COMPLETOS_MICRODADO, 1, 1)


def corte_registrado(conexao: psycopg.Connection, camada: str) -> date | None:
    """Maior corte já executado na camada, ou None (sem descarte ou banco antigo)."""
    if conexao.execute("SELECT to_regclass('lgpd.descarte')").fetchone()[0] is None:
        return None
    return conexao.execute(
        "SELECT max(corte) FROM lgpd.descarte WHERE camada = %s", (camada,)
    ).fetchone()[0]


def corte_bruto(database_url: str) -> date | None:
    with psycopg.connect(database_url) as conexao:
        return corte_registrado(conexao, "bruto")


def rd_ja_descartados(database_url: str) -> set[str]:
    """Arquivos RD já carregados cujo bruto passou do corte e foi descartado.

    O loader não os baixa de novo: a carga ignoraria o arquivo (mesmo sha256) e o
    bruto, com NASC e CEP, voltaria ao volume só para esperar a próxima rotina.
    Um RD que nunca foi carregado não entra aqui, mesmo antes do corte: ele é
    baixado, carregado, e a rotina seguinte apaga o bruto.
    """
    with psycopg.connect(database_url) as conexao:
        corte = corte_registrado(conexao, "bruto")
        if corte is None:
            return set()
        carregados = conexao.execute(
            "SELECT DISTINCT arquivo FROM carga WHERE fonte = 'SIH_RD' AND status = 'concluida'"
        ).fetchall()
    return {nome.upper() for (nome,) in carregados if descartado(nome, corte)}
