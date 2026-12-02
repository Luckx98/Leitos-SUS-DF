"""Empurra as semanas acima do limiar para a fila da Central de Regulação.

Lê o que a camada semântica já publicou em `consumo` (ocupação, limiar,
leitos ocupados estimados, semana provisória) e não recalcula nada: o número
que chega à fila é o mesmo do painel. Conecta como `etl_reverso` (migração
0013), que só lê esses agregados e só escreve no próprio registro de envios.

A janela são as últimas `REVERSO_JANELA_SEMANAS` semanas com dado. Cada envio
manda a janela inteira e a fila é idempotente pela chave, então reenviar não
duplica, e uma rodada que falhou é coberta pela seguinte. Toda tentativa,
com sucesso ou não, fica em `reverso.envio`.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta

import psycopg

log = logging.getLogger("reverso.enviar")

JANELA_PADRAO = 8
TIMEOUT_S = 10

CONSULTA = """
WITH limite AS (
    SELECT max(semana) AS fim FROM consumo.ocupacao_semana_regiao
)
SELECT
    'regiao' AS nivel, o.cod_regiao_saude::text, r.nome AS regiao, NULL::text AS cnes,
    NULL::text AS estabelecimento, o.semana, o.ocupacao, o.leitos_sus, o.leitos_ocupados_estimados,
    o.paciente_dias, o.provisoria, o.construida_em
FROM consumo.ocupacao_semana_regiao o
JOIN consumo.dim_regiao_saude r USING (cod_regiao_saude), limite
WHERE o.acima_de_85 AND o.semana > limite.fim - %(dias)s
UNION ALL
SELECT
    'hospital', o.cod_regiao_saude::text, r.nome, trim(o.cnes), o.estabelecimento, o.semana, o.ocupacao,
    o.leitos_sus, o.leitos_ocupados_estimados, o.paciente_dias, o.provisoria, o.construida_em
FROM consumo.ocupacao_semana_estabelecimento o
JOIN consumo.dim_regiao_saude r USING (cod_regiao_saude), limite
WHERE o.acima_de_85 AND o.semana > limite.fim - %(dias)s
ORDER BY 6, 1, 2, 4
"""


class DestinoIndisponivel(RuntimeError):
    """A fila não respondeu ou recusou o envio; a rodada falha e o retry tenta de novo."""


@dataclass
class Janela:
    inicio: date
    fim: date
    alertas: list[dict]
    limiar: float
    definicao: str


def _url_banco() -> str:
    return os.environ["REVERSO_DATABASE_URL"]


def ler_janela(semanas: int) -> Janela:
    with psycopg.connect(_url_banco()) as con:
        fim = con.execute("SELECT max(semana) FROM consumo.ocupacao_semana_regiao").fetchone()[0]
        if fim is None:
            raise RuntimeError("consumo.ocupacao_semana_regiao vazio: publique o consumo antes")
        # O limiar é o que o dbt usou; o ETL reverso não tem o seu.
        limiar = con.execute(
            "SELECT formula_sql::numeric FROM consumo.metrica_definicao WHERE nome = 'limiar_ocupacao'"
        ).fetchone()[0]
        definicao = con.execute(
            "SELECT formula_sql FROM consumo.metrica_definicao WHERE nome = 'ocupacao'"
        ).fetchone()[0]
        linhas = con.execute(CONSULTA, {"dias": timedelta(weeks=semanas)}).fetchall()
    inicio = fim - timedelta(weeks=semanas - 1)
    alertas = []
    for (nivel, regiao_cod, regiao, cnes, estabelecimento, semana, ocupacao, leitos, ocupados,
         paciente_dias, provisoria, construida_em) in linhas:
        lugar = f"{regiao_cod}/{cnes}" if cnes else regiao_cod
        alertas.append({
            "chave": f"{nivel}|{lugar}|{semana.isoformat()}",
            "nivel": nivel,
            "cod_regiao_saude": regiao_cod,
            "regiao": regiao,
            "cnes": cnes,
            "estabelecimento": estabelecimento,
            "semana": semana.isoformat(),
            "ocupacao": float(ocupacao),
            "limiar": float(limiar),
            "leitos_sus": int(leitos),
            "leitos_ocupados_estimados": float(ocupados),
            "paciente_dias": int(paciente_dias),
            "provisoria": bool(provisoria),
            "definicao": definicao,
            "publicado_em": construida_em.isoformat() if construida_em else None,
        })
    return Janela(inicio, fim, alertas, float(limiar), definicao)


def _postar(janela: Janela) -> dict:
    corpo = json.dumps({
        "janela_inicio": janela.inicio.isoformat(),
        "janela_fim": janela.fim.isoformat(),
        "alertas": janela.alertas,
    }).encode("utf-8")
    pedido = urllib.request.Request(
        os.environ.get("REGULACAO_URL", "http://regulacao:8600").rstrip("/") + "/alertas",
        data=corpo,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ.get('REGULACAO_TOKEN', '')}",
        },
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT_S) as resposta:
            return json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        raise DestinoIndisponivel(f"fila respondeu {erro.code}: {erro.read()[:200]!r}") from erro
    except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
        raise DestinoIndisponivel(f"fila fora do ar: {erro}") from erro


def _registrar(janela: Janela | None, inicio: float, resultado: dict | None, erro: str | None) -> None:
    """Grava a tentativa. Se nem o registro der certo, só registra no log: não esconde o erro original."""
    try:
        with psycopg.connect(_url_banco(), autocommit=True) as con:
            con.execute(
                """
                INSERT INTO reverso.envio
                    (destino, janela_inicio, janela_fim, alertas, sucesso, novos, atualizados,
                     retirados, erro, duracao_s)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    os.environ.get("REGULACAO_URL", "http://regulacao:8600"),
                    janela.inicio if janela else None,
                    janela.fim if janela else None,
                    len(janela.alertas) if janela else None,
                    erro is None,
                    (resultado or {}).get("novos"),
                    (resultado or {}).get("atualizados"),
                    (resultado or {}).get("retirados"),
                    erro,
                    round(time.perf_counter() - inicio, 3),
                ),
            )
    except psycopg.Error as falha:
        log.error("não gravou reverso.envio: %s", falha)


def enviar(semanas: int | None = None) -> dict:
    """Uma tentativa de envio. Levanta DestinoIndisponivel se a fila não receber."""
    semanas = semanas or int(os.environ.get("REVERSO_JANELA_SEMANAS", JANELA_PADRAO))
    inicio = time.perf_counter()
    janela = None
    try:
        janela = ler_janela(semanas)
        resultado = _postar(janela)
    except Exception as erro:
        _registrar(janela, inicio, None, f"{type(erro).__name__}: {erro}")
        raise
    _registrar(janela, inicio, resultado, None)
    log.info(
        "fila recebeu %d alertas (%s a %s): %s",
        len(janela.alertas), janela.inicio, janela.fim, resultado,
    )
    return {"alertas": len(janela.alertas), "janela_inicio": str(janela.inicio),
            "janela_fim": str(janela.fim), **resultado}
