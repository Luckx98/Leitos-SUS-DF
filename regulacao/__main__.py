"""Servidor da fila de alertas da Central de Regulação.

    POST /alertas                 recebe a janela de alertas do ETL reverso (Bearer token)
    GET  /alertas[?status=...]    a fila em JSON
    GET  /recebimentos            os últimos recebimentos
    GET  /                        a fila de trabalho do regulador (HTML)
    POST /alertas/<chave>/status  o regulador assume ou encerra (formulário)
    GET  /saude                   verificação do Compose

Só a biblioteca padrão. O token protege a entrada de dados; o formulário do
regulador ficaria atrás do login da SES, que a demonstração não tem.
"""

from __future__ import annotations

import hmac
import html
import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from regulacao.fila import ErroDeEntrada, Fila

log = logging.getLogger("regulacao")

FILA = Fila(Path(os.environ.get("REGULACAO_DB", "/app/var/regulacao.db")))
TOKEN = os.environ.get("REGULACAO_TOKEN", "")
LIMITE_CORPO = 5_000_000

ROTULO_STATUS = {"aberto": "aberto", "assumido": "assumido", "encerrado": "encerrado", "retirado": "retirado pela fonte"}


def _linhas(alertas: list[dict]) -> str:
    linhas = []
    for a in alertas:
        lugar = html.escape(a["estabelecimento"] or "") + (f" · CNES {html.escape(a['cnes'])}" if a["cnes"] else "")
        lugar = lugar or "(região inteira)"
        acoes = ""
        if a["status"] in ("aberto", "assumido"):
            botoes = []
            if a["status"] == "aberto":
                botoes.append("<button name='status' value='assumido'>Assumir</button>")
            botoes.append("<button name='status' value='encerrado'>Encerrar</button>")
            acoes = (
                f"<form method='post' action='/alertas/{quote(a['chave'], safe='')}/status'>"
                "<input name='responsavel' placeholder='seu nome' size='10'>"
                f"{''.join(botoes)}</form>"
            )
        linhas.append(
            "<tr>"
            f"<td>{html.escape(a['semana'])}{' <small>(provisória)</small>' if a['provisoria'] else ''}</td>"
            f"<td>{html.escape(a['regiao'])}</td><td>{lugar}</td>"
            f"<td class='n'><b>{a['ocupacao']:.1%}</b></td>"
            f"<td class='n'>{a['leitos_ocupados_estimados']:.1f} / {a['leitos_sus']}</td>"
            f"<td>{ROTULO_STATUS[a['status']]}{' · ' + html.escape(a['responsavel']) if a['responsavel'] else ''}</td>"
            f"<td>{acoes}</td></tr>"
        )
    return "".join(linhas) or '<tr><td colspan="7">Nenhum alerta.</td></tr>'


def _pagina(alertas: list[dict], recebimentos: list[dict]) -> str:
    ativos = [a for a in alertas if a["status"] in ("aberto", "assumido")]
    fechados = [a for a in alertas if a["status"] not in ("aberto", "assumido")]
    ultimo = recebimentos[0] if recebimentos else None
    rodape = (
        f"Último recebimento do ETL reverso: {html.escape(ultimo['recebido_em'])} — "
        f"{ultimo['recebidos']} alertas ({ultimo['novos']} novos, {ultimo['retirados']} retirados), "
        f"semanas {html.escape(ultimo['janela_inicio'])} a {html.escape(ultimo['janela_fim'])}."
        if ultimo else "Nenhum recebimento ainda."
    )
    # O limiar é o dos alertas ativos, que vieram do envio mais recente; um
    # alerta retirado ou encerrado guarda o limiar do envio em que chegou.
    limiar = f"{ativos[0]['limiar']:.0%}" if ativos else "85%"
    cabecalho = "<tr><th>Semana</th><th>Região</th><th>Hospital</th><th>Ocupação</th><th>Leitos</th><th>Situação</th><th></th></tr>"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fila de regulação</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 1.5rem; color: #1d2733; background: #f6f8fa; }}
 table {{ border-collapse: collapse; width: 100%; background: #fff; }}
 th, td {{ padding: .45rem .6rem; border-bottom: 1px solid #dde3ea; text-align: left; vertical-align: top; }}
 th {{ background: #e9eef4; font-size: .85rem; }} td.n {{ text-align: right; white-space: nowrap; }}
 small, .rodape {{ color: #5b6878; }} form {{ display: flex; gap: .3rem; }}
</style></head><body>
<h1>Central de Regulação — semanas acima de {limiar}</h1>
<p class="rodape">Ocupação estimada = paciente-dias ÷ (leitos SUS × 7), como publicada pela plataforma Leitos SUS-DF.
Leitos ocupados estimados / leitos SUS cadastrados.</p>
<h2>Em aberto ({len(ativos)})</h2>
<table>{cabecalho}{_linhas(ativos)}</table>
<p class="rodape">{rodape}</p>
<h2>Encerrados e retirados pela fonte ({len(fechados)})</h2>
<table>{cabecalho}{_linhas(fechados)}</table></body></html>"""


class Pedido(BaseHTTPRequestHandler):
    server_version = "regulacao/1"

    def log_message(self, formato: str, *args) -> None:
        log.info("%s %s", self.address_string(), formato % args)

    def _responder(self, codigo: int, corpo: str | dict | list, tipo: str = "application/json") -> None:
        dados = corpo if isinstance(corpo, str) else json.dumps(corpo, ensure_ascii=False)
        bruto = dados.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(bruto)))
        self.end_headers()
        self.wfile.write(bruto)

    def _ler_corpo(self) -> bytes:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho > LIMITE_CORPO:
            raise ErroDeEntrada("corpo grande demais")
        return self.rfile.read(tamanho)

    def do_GET(self) -> None:  # noqa: N802
        url = urlsplit(self.path)
        if url.path == "/saude":
            self._responder(200, {"ok": True})
        elif url.path == "/alertas":
            status = parse_qs(url.query).get("status", [None])[0]
            self._responder(200, FILA.listar(status))
        elif url.path == "/recebimentos":
            self._responder(200, FILA.recebimentos())
        elif url.path == "/":
            self._responder(200, _pagina(FILA.listar(), FILA.recebimentos(1)), "text/html")
        else:
            self._responder(404, {"erro": "rota não existe"})

    def do_POST(self) -> None:  # noqa: N802
        url = urlsplit(self.path)
        try:
            if url.path == "/alertas":
                fornecido = self.headers.get("Authorization", "").removeprefix("Bearer ")
                if not TOKEN or not hmac.compare_digest(fornecido, TOKEN):
                    self._responder(401, {"erro": "token inválido"})
                    return
                resultado = FILA.receber(json.loads(self._ler_corpo() or b"{}"))
                log.info("recebimento %s", resultado)
                self._responder(200, resultado)
            elif url.path.startswith("/alertas/") and url.path.endswith("/status"):
                chave = unquote(url.path[len("/alertas/"):-len("/status")])
                campos = parse_qs(self._ler_corpo().decode("utf-8"))
                FILA.mudar_status(chave, campos.get("status", [""])[0], campos.get("responsavel", [""])[0])
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
            else:
                self._responder(404, {"erro": "rota não existe"})
        except (ErroDeEntrada, json.JSONDecodeError) as erro:
            self._responder(400, {"erro": str(erro)})
        except KeyError as erro:
            self._responder(404, {"erro": f"alerta {erro} não existe"})


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not TOKEN:
        log.error("REGULACAO_TOKEN vazio: o recebimento recusaria todo envio")
        return 1
    porta = int(os.environ.get("REGULACAO_PORTA", "8600"))
    servidor = ThreadingHTTPServer(("0.0.0.0", porta), Pedido)
    log.info("fila de regulação ouvindo na porta %d", porta)
    try:
        servidor.serve_forever()
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
