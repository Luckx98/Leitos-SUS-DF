"""Demonstra o controle de acesso das migrações 0009, 0011, 0012 e 0013 com logins reais.

Cada verificação conecta com o papel, executa uma consulta e compara com o
esperado: a leitura que deve passar passa, e a que deve ser negada recebe
`permission denied`. O dono do banco (superusuário) dá a contagem de
referência para conferir o recorte de linha.

Termina com código 1 se alguma verificação falhar.

    python -m governanca.demo_acesso
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

import psycopg
from psycopg import errors

HOST = os.environ.get("PGHOST", "postgres")
PORTA = os.environ.get("PGPORT", "5432")
BANCO = os.environ.get("POSTGRES_DB", "leitos")

LOGINS = {
    "leitos": os.environ.get("POSTGRES_PASSWORD", "leitos"),
    "painel_leitor": os.environ.get("PAINEL_PASSWORD", "painel"),
    "gestor_central": os.environ.get("GESTOR_PASSWORD", "gestor"),
    "analista": os.environ.get("ANALISTA_PASSWORD", "analista"),
    "etl_reverso": os.environ.get("ETL_REVERSO_PASSWORD", "reverso"),
}
REGIAO_DO_GESTOR = "53006"  # Central (DF), migração 0009


def _conectar(papel: str) -> psycopg.Connection:
    return psycopg.connect(
        host=HOST, port=PORTA, dbname=BANCO, user=papel, password=LOGINS[papel], autocommit=True
    )


def _consultar(papel: str, sql: str) -> list[tuple]:
    with _conectar(papel) as con:
        return con.execute(sql).fetchall()


@dataclass
class Resultado:
    papel: str
    acao: str
    esperado: str
    obtido: str
    ok: bool


resultados: list[Resultado] = []


def deve_ler(papel: str, acao: str, sql: str, conferir=None) -> list[tuple] | None:
    try:
        linhas = _consultar(papel, sql)
    except errors.InsufficientPrivilege as erro:
        resultados.append(Resultado(papel, acao, "lê", f"negado: {erro.diag.message_primary}", False))
        return None
    obtido = f"{len(linhas)} linha(s)" if len(linhas) != 1 else f"{linhas[0]}"
    ok = True
    if conferir is not None:
        ok, obtido = conferir(linhas)
    resultados.append(Resultado(papel, acao, "lê", obtido, ok))
    return linhas


def deve_negar(papel: str, acao: str, sql: str) -> None:
    try:
        _consultar(papel, sql)
    except errors.InsufficientPrivilege as erro:
        resultados.append(Resultado(papel, acao, "negado", f"negado: {erro.diag.message_primary}", True))
        return
    resultados.append(Resultado(papel, acao, "negado", "LEU — o acesso deveria ter sido negado", False))


def main() -> int:
    referencia = {
        tabela: dict(
            _consultar(
                "leitos",
                f"SELECT cod_regiao_saude::text, count(*) FROM consumo.{tabela} GROUP BY 1",
            )
        )
        for tabela in ("ocupacao_semana_regiao", "ocupacao_semana_estabelecimento",
                       "metrica_estabelecimento_ano")
    }
    if not referencia["ocupacao_semana_regiao"]:
        print("consumo.ocupacao_semana_regiao está vazio: suba o perfil e3 antes.", file=sys.stderr)
        return 1

    # ── painel_leitor: lê os agregados, nada da origem nem do fato por AIH ──
    total_regiao = sum(referencia["ocupacao_semana_regiao"].values())

    def todas_as_regioes(linhas):
        regioes, total = linhas[0]
        esperado = len(referencia["ocupacao_semana_regiao"])
        return (regioes == esperado and total == total_regiao,
                f"{regioes} regiões, {total} linhas (dono: {esperado} regiões, {total_regiao})")

    deve_ler(
        "painel_leitor", "SELECT em consumo.ocupacao_semana_regiao (todas as regiões)",
        "SELECT count(DISTINCT cod_regiao_saude), count(*) FROM consumo.ocupacao_semana_regiao",
        todas_as_regioes,
    )
    deve_ler("painel_leitor", "SELECT em consumo.metrica_regiao_ano (camada semântica)",
             "SELECT count(*) FROM consumo.metrica_regiao_ano")
    deve_ler("painel_leitor", "SELECT em consumo.metrica_definicao (catálogo)",
             "SELECT count(*) FROM consumo.metrica_definicao")
    deve_ler("painel_leitor", "SELECT em consumo.controle_freshness",
             "SELECT tabela, dentro_do_sla FROM consumo.controle_freshness")
    deve_negar("painel_leitor", "SELECT em public.internacao (origem)",
               "SELECT count(*) FROM public.internacao")
    deve_negar("painel_leitor", "SELECT em consumo.fato_internacao (por AIH)",
               "SELECT count(*) FROM consumo.fato_internacao")
    deve_negar("painel_leitor", "SELECT em semantico.trecho",
               "SELECT count(*) FROM semantico.trecho")
    deve_negar("painel_leitor", "DELETE em consumo.ocupacao_semana_regiao",
               "DELETE FROM consumo.ocupacao_semana_regiao")

    # ── gestor_central: recorte de linha (RLS) na região 53006 ──────────
    for tabela in ("ocupacao_semana_regiao", "ocupacao_semana_estabelecimento",
                   "metrica_estabelecimento_ano"):
        esperado_linhas = referencia[tabela].get(REGIAO_DO_GESTOR, 0)

        def so_a_regiao(linhas, esperado_linhas=esperado_linhas, tabela=tabela):
            regioes = {r for r, _ in linhas}
            total = sum(n for _, n in linhas)
            outras = sum(n for r, n in referencia[tabela].items() if r != REGIAO_DO_GESTOR)
            return (regioes <= {REGIAO_DO_GESTOR} and total == esperado_linhas,
                    f"regiões {sorted(regioes)}, {total} linhas (dono: {esperado_linhas} na 53006, "
                    f"{outras} nas outras)")

        deve_ler(
            "gestor_central", f"SELECT em consumo.{tabela} (RLS)",
            f"SELECT cod_regiao_saude::text, count(*) FROM consumo.{tabela} GROUP BY 1",
            so_a_regiao,
        )

    def outra_regiao_vazia(linhas):
        return linhas[0][0] == 0, f"{linhas[0][0]} linhas"

    deve_ler(
        "gestor_central", "WHERE cod_regiao_saude = '53002' (Oeste, outra região)",
        "SELECT count(*) FROM consumo.ocupacao_semana_regiao WHERE cod_regiao_saude = '53002'",
        outra_regiao_vazia,
    )
    deve_negar("gestor_central", "SELECT em acesso.gestor_regiao (mapeamento dos outros)",
               "SELECT * FROM acesso.gestor_regiao")
    deve_negar("gestor_central", "SELECT em public.internacao (origem)",
               "SELECT count(*) FROM public.internacao")
    deve_negar("gestor_central", "UPDATE em consumo.ocupacao_semana_regiao",
               "UPDATE consumo.ocupacao_semana_regiao SET ocupacao = 0")

    # ── analista: fato generalizado com k-anonimato, nada do fato por AIH ──
    def menor_grupo_k(linhas):
        menor, grupos = linhas[0]
        return (menor is not None and menor >= 5,
                f"{grupos} grupos de quase-identificadores, o menor com {menor} internações")

    deve_ler(
        "analista", "consumo.fato_internacao_analista: menor grupo (k >= 5)",
        "SELECT min(n), count(*) FROM (SELECT count(*) AS n FROM consumo.fato_internacao_analista "
        "GROUP BY semana_saida, cod_regiao_saude, cnes, faixa_permanencia, capitulo_cid) g",
        menor_grupo_k,
    )
    deve_negar("analista", "SELECT n_aih em consumo.fato_internacao",
               "SELECT n_aih FROM consumo.fato_internacao LIMIT 1")
    deve_negar("analista", "SELECT dt_saida em consumo.fato_internacao",
               "SELECT dt_saida FROM consumo.fato_internacao LIMIT 1")
    deve_negar("analista", "SELECT em consumo.ocupacao_semana_regiao",
               "SELECT count(*) FROM consumo.ocupacao_semana_regiao")
    deve_negar("analista", "SELECT em consumo.metrica_estabelecimento_ano",
               "SELECT count(*) FROM consumo.metrica_estabelecimento_ano")
    deve_ler("analista", "SELECT em consumo.metrica_definicao (catálogo)",
             "SELECT count(*) FROM consumo.metrica_definicao")
    deve_negar("painel_leitor", "SELECT em consumo.fato_internacao_analista",
               "SELECT count(*) FROM consumo.fato_internacao_analista")

    # ── etl_reverso: lê a ocupação de todas as regiões, escreve só o registro de envios ──
    deve_ler(
        "etl_reverso", "SELECT em consumo.ocupacao_semana_regiao (todas as regiões)",
        "SELECT count(DISTINCT cod_regiao_saude), count(*) FROM consumo.ocupacao_semana_regiao",
        todas_as_regioes,
    )
    deve_ler("etl_reverso", "INSERT em reverso.envio (registro de tentativa)",
             "INSERT INTO reverso.envio (destino, sucesso, erro, duracao_s) "
             "VALUES ('demo_acesso', false, 'verificação de privilégio, não é envio', 0) RETURNING id")
    deve_negar("etl_reverso", "DELETE em reverso.envio (apagar histórico)",
               "DELETE FROM reverso.envio")
    deve_negar("etl_reverso", "SELECT em consumo.causa_semana_regiao",
               "SELECT count(*) FROM consumo.causa_semana_regiao")
    deve_negar("etl_reverso", "SELECT em consumo.fato_internacao (por AIH)",
               "SELECT count(*) FROM consumo.fato_internacao")
    deve_negar("etl_reverso", "SELECT em public.internacao (origem)",
               "SELECT count(*) FROM public.internacao")

    print(f"Controle de acesso — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, banco {BANCO}")
    print()
    largura = max(len(r.acao) for r in resultados)
    for r in resultados:
        marca = "OK    " if r.ok else "FALHOU"
        print(f"{marca} {r.papel:<15} {r.acao:<{largura}}  esperado: {r.esperado:<6}  obtido: {r.obtido}")
    falhas = sum(not r.ok for r in resultados)
    print()
    print(f"{len(resultados) - falhas} de {len(resultados)} verificações conferem.")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
