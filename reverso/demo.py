"""Etapas da demonstração do ETL reverso (scripts/demo_etl_reverso.sh).

    python -m reverso.demo enviar     roda o job enviar_alertas do Dagster e mostra as tentativas
    python -m reverso.demo assumir    o regulador assume o primeiro alerta aberto
    python -m reverso.demo conferir   a fila tem os mesmos números do consumo, sem chave repetida

Roda no container do orquestrador (tem o Dagster e o login etl_reverso).
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request

import psycopg

URL = os.environ.get("REGULACAO_URL", "http://regulacao:8600").rstrip("/")


def _get(caminho: str):
    with urllib.request.urlopen(URL + caminho, timeout=10) as resposta:
        return json.loads(resposta.read())


def _ultimos_envios(n: int) -> None:
    with psycopg.connect(os.environ["REVERSO_DATABASE_URL"]) as con:
        linhas = con.execute(
            "SELECT tentado_em, sucesso, alertas, novos, atualizados, retirados, erro "
            "FROM reverso.envio WHERE destino <> 'demo_acesso' ORDER BY id DESC LIMIT %s",
            (n,),
        ).fetchall()
    print("reverso.envio (mais recente primeiro):")
    for tentado, sucesso, alertas, novos, atualizados, retirados, erro in linhas:
        situacao = "ok    " if sucesso else "FALHOU"
        detalhe = f"{alertas} alertas, {novos} novos, {atualizados} atualizados, {retirados} retirados" \
            if sucesso else (erro or "")[:110]
        print(f"  {tentado:%H:%M:%S} {situacao} {detalhe}")


def enviar() -> int:
    from orquestracao.definicoes import defs

    job = defs.resolve_job_def("enviar_alertas")
    # O log do Dagster vai para stderr em DEBUG; os eventos abaixo bastam.
    silencioso = {"loggers": {"console": {"config": {"log_level": "CRITICAL"}}}}
    resultado = job.execute_in_process(run_config=silencioso, raise_on_error=False)
    for evento in resultado.all_events:
        tipo = evento.event_type_value
        if tipo in ("STEP_START", "STEP_UP_FOR_RETRY", "STEP_RESTARTED", "STEP_FAILURE", "STEP_SUCCESS"):
            mensagem = (evento.message or "").splitlines()[0][:140]
            print(f"  dagster {tipo}: {mensagem}")
    print(f"  job sucesso={resultado.success}")
    tentativas = sum(e.event_type_value in ("STEP_START", "STEP_RESTARTED") for e in resultado.all_events)
    _ultimos_envios(max(tentativas, 1))
    return 0 if resultado.success else 3


def assumir() -> int:
    abertos = _get("/alertas?status=aberto")
    if not abertos:
        print("nenhum alerta aberto")
        return 1
    alvo = abertos[0]
    corpo = urllib.parse.urlencode({"status": "assumido", "responsavel": "regulador-demo"}).encode()
    pedido = urllib.request.Request(
        f"{URL}/alertas/{urllib.parse.quote(alvo['chave'], safe='')}/status", data=corpo, method="POST"
    )
    urllib.request.urlopen(pedido, timeout=10).close()
    print(f"  regulador-demo assumiu {alvo['chave']} (ocupação {alvo['ocupacao']:.1%})")
    return 0


def conferir() -> int:
    fila = _get("/alertas")
    chaves = [a["chave"] for a in fila]
    with psycopg.connect(os.environ["REVERSO_DATABASE_URL"]) as con:
        consumo = {}
        for nivel, tabela, lugar in (
            ("regiao", "ocupacao_semana_regiao", "cod_regiao_saude::text"),
            ("hospital", "ocupacao_semana_estabelecimento", "cod_regiao_saude::text || '/' || trim(cnes)"),
        ):
            for chave, ocupacao, leitos, ocupados in con.execute(
                f"SELECT '{nivel}|' || {lugar} || '|' || semana, ocupacao, leitos_sus, leitos_ocupados_estimados "
                f"FROM consumo.{tabela}"
            ):
                consumo[chave] = (ocupacao, leitos, ocupados)
    divergentes = [
        a["chave"] for a in fila
        if a["status"] != "retirado"
        and consumo.get(a["chave"]) != (a["ocupacao"], a["leitos_sus"], a["leitos_ocupados_estimados"])
    ]
    por_status: dict[str, int] = {}
    for a in fila:
        por_status[a["status"]] = por_status.get(a["status"], 0) + 1
    print(f"  alertas na fila: {len(fila)}, chaves distintas: {len(set(chaves))}, por situação: {por_status}")
    print(f"  ocupação, leitos SUS e leitos ocupados iguais ao consumo: {len(fila) - len(divergentes)} de {len(fila)}")
    for a in fila:
        lugar = a["estabelecimento"] or a["regiao"]
        print(f"    {a['semana']} {lugar[:38]:<38} {a['ocupacao']:.4%}  {a['status']}"
              f"{' (' + a['responsavel'] + ')' if a['responsavel'] else ''}")
    recebimentos = _get("/recebimentos")
    print(f"  recebimentos registrados pela fila: {len(recebimentos)}")
    ok = not divergentes and len(chaves) == len(set(chaves))
    return 0 if ok else 1


if __name__ == "__main__":
    etapa = sys.argv[1] if len(sys.argv) > 1 else ""
    acoes = {"enviar": enviar, "assumir": assumir, "conferir": conferir}
    if etapa not in acoes:
        print(__doc__)
        sys.exit(2)
    sys.exit(acoes[etapa]())
