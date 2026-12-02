"""Descarte por prazo de retenção (LGPD), em todas as camadas que guardam a internação.

    python -m governanca.descarte --ate 2021-12              # mostra o que sairia
    python -m governanca.descarte --ate 2021-12 --executar   # apaga e registra
    python -m governanca.descarte --rotina-bruto --executar  # rotina mensal do bruto

`--ate AAAA-MM` é inclusivo: sai tudo com competência até aquele mês.

| Camada      | O que sai                                                              |
| ----------- | ---------------------------------------------------------------------- |
| `origem`    | `internacao` e as rejeições do SIH (`lgpd.descartar_origem`)           |
| `lakehouse` | `lote.internacao` e `cdc.internacao`, os snapshots anteriores e os     |
|             | arquivos Parquet e manifestos que nenhum snapshot restante referencia  |
| `bruto`     | os arquivos RD (com NASC e CEP) no bucket `bruto` e no volume local    |
| `consumo`   | as linhas de `consumo.fato_internacao` (uma por AIH)                   |

Sem `--executar` nada é apagado. Com `--executar`, cada camada grava uma linha em
`lgpd.descarte`; o loader e o lote leem esse registro e não trazem o RD de volta.

O fato por AIH no `consumo` sai direto, sem esperar o pipeline: se o `dbt build`
seguinte falhar, a publicação não acontece e a tabela antiga ficaria lá. Os
agregados semanais ficam; com a supressão de células pequenas eles não
identificam ninguém. As tabelas do DuckDB (volume `analitico`) são reconstruídas
do lakehouse na próxima rodada do pipeline.

Pare o consumidor de CDC (`docker compose stop cdc`) antes de descartar o
lakehouse: um arquivo que ele estiver gravando ainda não é referenciado.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import psycopg
from pyarrow import fs
from pyiceberg.exceptions import NoSuchTableError
from pyiceberg.expressions import LessThan

from governanca.retencao import corte_bruto_rotina, descartado, menos_meses

log = logging.getLogger("governanca.descarte")

CAMADAS = ("origem", "lakehouse", "bruto", "consumo")
TABELAS_ICEBERG = ("lote.internacao", "cdc.internacao")


@dataclass
class Item:
    camada: str
    objeto: str
    itens: int


def _corte(ate: str) -> date:
    ano, mes = (int(p) for p in ate.split("-"))
    return menos_meses(date(ano, mes, 1), -1)


# ── origem ─────────────────────────────────────────────────────────

def planejar_origem(con: psycopg.Connection, corte: date) -> list[Item]:
    internacoes = con.execute("SELECT count(*) FROM internacao WHERE competencia < %s", (corte,)).fetchone()[0]
    rejeicoes = con.execute(
        """
        SELECT count(*) FROM carga_rejeicao r JOIN carga c USING (id_carga)
        WHERE c.fonte = 'SIH_RD' AND c.competencia < %s
        """,
        (corte,),
    ).fetchone()[0]
    return [Item("origem", "internacao", internacoes), Item("origem", "carga_rejeicao (SIH)", rejeicoes)]


def executar_origem(con: psycopg.Connection, corte: date, motivo: str) -> None:
    with con.transaction():
        con.execute("SELECT * FROM lgpd.descartar_origem(%s, %s)", (corte, motivo)).fetchall()


# ── consumo ────────────────────────────────────────────────────────

def _tem_fato(con: psycopg.Connection) -> bool:
    return con.execute("SELECT to_regclass('consumo.fato_internacao')").fetchone()[0] is not None


def planejar_consumo(con: psycopg.Connection, corte: date) -> list[Item]:
    linhas = 0
    if _tem_fato(con):
        linhas = con.execute(
            "SELECT count(*) FROM consumo.fato_internacao WHERE competencia < %s", (corte,)
        ).fetchone()[0]
    return [Item("consumo", "consumo.fato_internacao", linhas)]


def executar_consumo(con: psycopg.Connection, corte: date) -> None:
    if _tem_fato(con):
        con.execute("DELETE FROM consumo.fato_internacao WHERE competencia < %s", (corte,))


# ── lakehouse ──────────────────────────────────────────────────────

def _tabelas(catalogo):
    for nome in TABELAS_ICEBERG:
        try:
            yield nome, catalogo.load_table(nome)
        except NoSuchTableError:
            log.info("%s não existe neste lakehouse; ignorada", nome)


def planejar_lakehouse(catalogo, corte: date) -> list[Item]:
    itens = []
    for nome, tabela in _tabelas(catalogo):
        if tabela.current_snapshot() is None:
            itens.append(Item("lakehouse", nome, 0))
            continue
        linhas = tabela.scan(
            row_filter=LessThan("competencia", corte.isoformat()), selected_fields=("competencia",)
        ).to_arrow().num_rows
        itens.append(Item("lakehouse", nome, linhas))
    return itens


def _sem_esquema(caminho: str) -> str:
    return caminho.split("://", 1)[-1]


def limpar_arquivos(tabela, s3: fs.S3FileSystem, inicio: datetime) -> tuple[int, int]:
    """Expira os snapshots anteriores ao atual e apaga o que ficou sem referência.

    Sem isso o DELETE do Iceberg só esconde a linha: o Parquet antigo continua no
    bucket e a viagem no tempo ainda o lê. Os manifestos também saem, porque
    guardam o mínimo e o máximo de cada coluna por arquivo.
    """
    tabela.maintenance.expire_snapshots().older_than(datetime.now(timezone.utc)).commit()
    tabela = tabela.refresh()

    referenciados = {_sem_esquema(p) for p in tabela.inspect.all_files().column("file_path").to_pylist()}
    referenciados |= {_sem_esquema(p) for p in tabela.inspect.all_manifests().column("path").to_pylist()}
    referenciados |= {_sem_esquema(s.manifest_list) for s in tabela.snapshots()}

    raiz = _sem_esquema(tabela.location())
    apagados = bytes_apagados = 0
    for info in s3.get_file_info(fs.FileSelector(raiz, recursive=True, allow_not_found=True)):
        if info.type != fs.FileType.File or info.path in referenciados:
            continue
        # metadata.json fica: não tem valor de linha e é o histórico do catálogo.
        if not (info.path.endswith(".parquet") or info.path.endswith(".avro")):
            continue
        # Arquivo criado durante esta execução pode ser de outro escritor em andamento.
        if info.mtime is not None and info.mtime.replace(tzinfo=timezone.utc) >= inicio:
            continue
        s3.delete_file(info.path)
        apagados += 1
        bytes_apagados += info.size or 0
    return apagados, bytes_apagados


def executar_lakehouse(catalogo, s3, corte: date, inicio: datetime) -> list[Item]:
    feitos = []
    for nome, tabela in _tabelas(catalogo):
        if tabela.current_snapshot() is not None:
            tabela.delete(
                LessThan("competencia", corte.isoformat()),
                snapshot_properties={"lgpd.descarte.corte": corte.isoformat()},
            )
        apagados, tamanho = limpar_arquivos(tabela, s3, inicio)
        log.info("%s: %d arquivo(s) sem referência apagados (%.1f MB)", nome, apagados, tamanho / 1e6)
        feitos.append(Item("lakehouse", f"{nome}: arquivos apagados", apagados))
    return feitos


# ── bruto ──────────────────────────────────────────────────────────

def _brutos_bucket(s3: fs.S3FileSystem, corte: date) -> list[str]:
    from lakehouse.config import BUCKET_BRUTO

    infos = s3.get_file_info(fs.FileSelector(f"{BUCKET_BRUTO}/SIH_RD", recursive=True, allow_not_found=True))
    return [i.path for i in infos if i.type == fs.FileType.File and descartado(i.path, corte)]


def _brutos_locais(corte: date) -> list[Path]:
    diretorio = Path(os.environ.get("DIR_BRUTOS", "/dados/brutos"))
    if not diretorio.is_dir():
        return []
    return sorted(p for p in diretorio.rglob("*") if p.is_file() and descartado(p.name, corte))


def planejar_bruto(s3, corte: date) -> list[Item]:
    itens = [Item("bruto", "volume local (RD)", len(_brutos_locais(corte)))]
    if s3 is not None:
        itens.append(Item("bruto", "bucket bruto/SIH_RD", len(_brutos_bucket(s3, corte))))
    return itens


def executar_bruto(s3, corte: date) -> None:
    for caminho in _brutos_locais(corte):
        caminho.unlink()
    if s3 is not None:
        for chave in _brutos_bucket(s3, corte):
            s3.delete_file(chave)


# ── execução ───────────────────────────────────────────────────────

def _lakehouse():
    """Catálogo e S3, ou (None, None) se o lakehouse não estiver configurado."""
    if not os.environ.get("CATALOGO_URL"):
        return None, None
    from lakehouse.catalogo import abrir_catalogo, sistema_de_arquivos
    from lakehouse.config import ConfigLakehouse

    config = ConfigLakehouse.do_ambiente()
    return abrir_catalogo(config), sistema_de_arquivos(config)


def descartar(corte: date, camadas: set[str], executar: bool, motivo: str) -> list[Item]:
    inicio = datetime.now(timezone.utc)
    catalogo, s3 = _lakehouse()
    if "lakehouse" in camadas and catalogo is None:
        raise SystemExit("camada lakehouse pedida, mas CATALOGO_URL não está definido")

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as con:
        plano: list[Item] = []
        if "origem" in camadas:
            plano += planejar_origem(con, corte)
        if "lakehouse" in camadas:
            plano += planejar_lakehouse(catalogo, corte)
        if "bruto" in camadas:
            plano += planejar_bruto(s3, corte)
        if "consumo" in camadas:
            plano += planejar_consumo(con, corte)

        print(f"Descarte LGPD — competências anteriores a {corte:%Y-%m} "
              f"({'EXECUTADO' if executar else 'simulação; nada foi apagado'})")
        for item in plano:
            print(f"  {item.camada:<10} {item.objeto:<32} {item.itens:>10}")
        if not executar:
            return plano

        if "origem" in camadas:
            executar_origem(con, corte, motivo)
        feitos = []
        if "lakehouse" in camadas:
            feitos = executar_lakehouse(catalogo, s3, corte, inicio)
        if "bruto" in camadas:
            executar_bruto(s3, corte)
        if "consumo" in camadas:
            executar_consumo(con, corte)

        registro = [i for i in plano if i.camada in {"lakehouse", "bruto", "consumo"}] + feitos
        with con.cursor() as cur:
            cur.executemany(
                "INSERT INTO lgpd.descarte (camada, objeto, corte, itens, motivo) VALUES (%s, %s, %s, %s, %s)",
                [(i.camada, i.objeto, corte, i.itens, motivo) for i in registro],
            )
        for item in feitos:
            print(f"  {item.camada:<10} {item.objeto:<32} {item.itens:>10}")
        print("Registrado em lgpd.descarte. O DuckDB acompanha na próxima rodada do pipeline.")
        return plano + feitos


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--ate", help="última competência descartada, AAAA-MM (inclusiva)")
    grupo.add_argument("--rotina-bruto", action="store_true",
                       help="só o bruto, com o prazo da política (6 meses)")
    parser.add_argument("--camadas", default=",".join(CAMADAS),
                        help="subconjunto de origem,lakehouse,bruto (padrão: todas)")
    parser.add_argument("--executar", action="store_true", help="apaga de fato; sem isto, só simula")
    parser.add_argument("--motivo", default="prazo de retenção vencido (docs/e4/02-lgpd.md)")
    args = parser.parse_args(argv)

    if args.rotina_bruto:
        corte, camadas = corte_bruto_rotina(date.today()), {"bruto"}
        motivo = "rotina mensal: arquivo bruto com NASC e CEP além de 6 meses"
    else:
        corte, camadas, motivo = _corte(args.ate), set(args.camadas.split(",")), args.motivo
        if not camadas <= set(CAMADAS):
            parser.error(f"camadas válidas: {','.join(CAMADAS)}")
        # O microdado não sai da origem e fica no lakehouse, no bruto ou no consumo.
        if "origem" in camadas and not {"lakehouse", "bruto", "consumo"} <= camadas:
            parser.error("descartar a origem exige descartar também lakehouse, bruto e consumo")
    descartar(corte, camadas, args.executar, motivo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
