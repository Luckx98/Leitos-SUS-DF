"""Banco próprio da fila de alertas (SQLite) e as regras de recebimento.

A fila é de outro sistema: não lê o warehouse e não sabe calcular ocupação.
Recebe os alertas prontos do ETL reverso e guarda o andamento que o regulador
registra. Receber de novo o mesmo alerta atualiza os números e preserva o
andamento; um alerta que some da janela enviada (a semana deixou de passar do
limiar, por exemplo com AIH atrasada) é marcado como retirado pela fonte.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS alerta (
    chave                      TEXT PRIMARY KEY,
    nivel                      TEXT NOT NULL CHECK (nivel IN ('regiao', 'hospital')),
    cod_regiao_saude           TEXT NOT NULL,
    regiao                     TEXT NOT NULL,
    cnes                       TEXT,
    estabelecimento            TEXT,
    semana                     TEXT NOT NULL,
    ocupacao                   REAL NOT NULL,
    limiar                     REAL NOT NULL,
    leitos_sus                 INTEGER NOT NULL,
    leitos_ocupados_estimados  REAL NOT NULL,
    paciente_dias              INTEGER NOT NULL,
    provisoria                 INTEGER NOT NULL,
    definicao                  TEXT NOT NULL,
    publicado_em               TEXT,
    status                     TEXT NOT NULL DEFAULT 'aberto'
                               CHECK (status IN ('aberto', 'assumido', 'encerrado', 'retirado')),
    responsavel                TEXT,
    recebido_em                TEXT NOT NULL,
    atualizado_em              TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recebimento (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    recebido_em    TEXT NOT NULL,
    janela_inicio  TEXT NOT NULL,
    janela_fim     TEXT NOT NULL,
    recebidos      INTEGER NOT NULL,
    novos          INTEGER NOT NULL,
    atualizados    INTEGER NOT NULL,
    retirados      INTEGER NOT NULL
);
"""

CAMPOS = (
    "chave", "nivel", "cod_regiao_saude", "regiao", "cnes", "estabelecimento", "semana",
    "ocupacao", "limiar", "leitos_sus", "leitos_ocupados_estimados", "paciente_dias",
    "provisoria", "definicao", "publicado_em",
)
OBRIGATORIOS = set(CAMPOS) - {"cnes", "estabelecimento", "publicado_em"}
TRANSICOES = {"assumido": {"aberto"}, "encerrado": {"aberto", "assumido"}}


class ErroDeEntrada(ValueError):
    """O pedido não segue o contrato; a resposta é 400."""


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Fila:
    def __init__(self, caminho: Path) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(caminho), check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._trava = threading.Lock()
        with self._trava:
            self._con.executescript(ESQUEMA)

    def receber(self, corpo: dict) -> dict:
        try:
            inicio, fim, alertas = corpo["janela_inicio"], corpo["janela_fim"], corpo["alertas"]
        except (KeyError, TypeError) as erro:
            raise ErroDeEntrada(f"faltou {erro}") from erro
        if not isinstance(alertas, list):
            raise ErroDeEntrada("alertas deve ser uma lista")
        for alerta in alertas:
            faltando = OBRIGATORIOS - set(alerta)
            if faltando:
                raise ErroDeEntrada(f"alerta {alerta.get('chave')!r} sem {sorted(faltando)}")
            if not inicio <= alerta["semana"] <= fim:
                raise ErroDeEntrada(f"alerta {alerta['chave']!r} fora da janela {inicio}..{fim}")

        agora = _agora()
        novos = atualizados = 0
        with self._trava, self._con:
            for alerta in alertas:
                valores = {c: alerta.get(c) for c in CAMPOS}
                valores["provisoria"] = int(bool(valores["provisoria"]))
                existe = self._con.execute(
                    "SELECT status FROM alerta WHERE chave = ?", (valores["chave"],)
                ).fetchone()
                if existe is None:
                    self._con.execute(
                        f"INSERT INTO alerta ({', '.join(CAMPOS)}, recebido_em, atualizado_em) "
                        f"VALUES ({', '.join('?' * len(CAMPOS))}, ?, ?)",
                        (*valores.values(), agora, agora),
                    )
                    novos += 1
                else:
                    # Números novos, andamento do regulador preservado. Um alerta
                    # retirado que volta a passar do limiar reabre.
                    sets = ", ".join(f"{c} = ?" for c in CAMPOS if c != "chave")
                    self._con.execute(
                        f"UPDATE alerta SET {sets}, atualizado_em = ?, "
                        "status = CASE status WHEN 'retirado' THEN 'aberto' ELSE status END "
                        "WHERE chave = ?",
                        (*(valores[c] for c in CAMPOS if c != "chave"), agora, valores["chave"]),
                    )
                    atualizados += 1
            chaves = [a["chave"] for a in alertas] or [""]
            retirados = self._con.execute(
                f"UPDATE alerta SET status = 'retirado', atualizado_em = ? "
                f"WHERE semana BETWEEN ? AND ? AND status IN ('aberto', 'assumido') "
                f"AND chave NOT IN ({', '.join('?' * len(chaves))})",
                (agora, inicio, fim, *chaves),
            ).rowcount
            self._con.execute(
                "INSERT INTO recebimento (recebido_em, janela_inicio, janela_fim, recebidos, novos, "
                "atualizados, retirados) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (agora, inicio, fim, len(alertas), novos, atualizados, retirados),
            )
        return {"recebidos": len(alertas), "novos": novos, "atualizados": atualizados, "retirados": retirados}

    def mudar_status(self, chave: str, status: str, responsavel: str) -> None:
        if status not in TRANSICOES:
            raise ErroDeEntrada(f"status {status!r} não existe")
        with self._trava, self._con:
            linha = self._con.execute("SELECT status FROM alerta WHERE chave = ?", (chave,)).fetchone()
            if linha is None:
                raise KeyError(chave)
            if linha["status"] not in TRANSICOES[status]:
                raise ErroDeEntrada(f"alerta {linha['status']} não pode passar a {status}")
            self._con.execute(
                "UPDATE alerta SET status = ?, responsavel = ?, atualizado_em = ? WHERE chave = ?",
                (status, responsavel or None, _agora(), chave),
            )

    def listar(self, status: str | None = None) -> list[dict]:
        sql = "SELECT * FROM alerta"
        parametros: tuple = ()
        if status:
            sql += " WHERE status = ?"
            parametros = (status,)
        sql += " ORDER BY semana DESC, ocupacao DESC"
        with self._trava:
            return [dict(linha) for linha in self._con.execute(sql, parametros)]

    def recebimentos(self, limite: int = 10) -> list[dict]:
        with self._trava:
            return [
                dict(linha)
                for linha in self._con.execute("SELECT * FROM recebimento ORDER BY id DESC LIMIT ?", (limite,))
            ]
