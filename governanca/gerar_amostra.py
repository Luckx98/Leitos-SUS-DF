"""Gera o recorte mínimo versionado em dados/amostra/ a partir dos originais do DATASUS.

O repositório é público. O RD original traz data de nascimento e CEP em todas
as linhas, e o ST traz o CPF do titular dos estabelecimentos de pessoa física.
O recorte guarda só as colunas que o loader lê, com os bytes do original, e
deixa raça/cor vazia (o consumo não usa). Ver docs/e4/02-lgpd.md.

    python -m governanca.gerar_amostra                 # baixa os originais do FTP
    python -m governanca.gerar_amostra --origem DIR    # usa os .dbc já baixados

O sha256 do original é conferido antes: se o DATASUS republicar a competência,
o recorte não é gerado de um arquivo diferente do que foi medido.
"""

from __future__ import annotations

import argparse
import struct
import sys
import tempfile
from pathlib import Path

from datasus_dbc import decompress

from loader.config import DIR_AMOSTRA
from loader.dbf import ler_dbf
from loader.ftp import sha256

ORIGINAIS = {
    "RDDF2501.dbc": ("SIH_RD", "54f3118f3bc1152b3ff71d0ab187108be1ccf0feb074898de61569564e883b9a"),
    "STDF2501.dbc": ("CNES_ST", "9e195ac35e94d8a4f108b16a00324f63945b546eed8da3bacc8999e628a1dd1c"),
}

# Só o que loader/sih.py e loader/cnes.py leem.
CAMPOS = {
    "RDDF2501.dbc": (
        "ANO_CMPT", "MES_CMPT", "N_AIH", "IDENT", "CNES", "DIAG_PRINC", "DIAG_SECUN", "PROC_REA",
        "MUNIC_RES", "MUNIC_MOV", "MORTE", "DT_INTER", "DT_SAIDA", "DIAS_PERM", "QT_DIARIAS", "ESPEC",
        "CAR_INT", "COMPLEX", "UTI_MES_TO", "MARCA_UTI", "VAL_TOT", "VAL_UTI", "IDADE", "COD_IDADE",
        "SEXO", "RACA_COR", "GESTAO",
    ),
    "STDF2501.dbc": (
        "CNES", "CODUFMUN", "TP_UNID", "TPGESTAO", "NAT_JUR", "CNPJ_MAN", "VINC_SUS", "ATENDHOS",
        "URGEMERG", "COMPETEN",
    ),
}

# Lidas pelo loader, mas opcionais e sem uso no consumo: ficam em branco.
EM_BRANCO = {"RDDF2501.dbc": {"RACA_COR"}}


def _descritores(dbf: Path) -> tuple[bytes, list[tuple[bytes, int, int]]]:
    """Cabeçalho e (descritor de 32 bytes, deslocamento no registro, tamanho) de cada coluna."""
    with dbf.open("rb") as arquivo:
        cabecalho = arquivo.read(32)
        tamanho_cabecalho = struct.unpack("<H", cabecalho[8:10])[0]
        blocos = arquivo.read(tamanho_cabecalho - 32)
    colunas, deslocamento = [], 1
    for inicio in range(0, len(blocos) - 31, 32):
        bloco = blocos[inicio : inicio + 32]
        if bloco[0] in (0x0D, 0x00):
            break
        colunas.append((bloco, deslocamento, bloco[16]))
        deslocamento += bloco[16]
    return cabecalho, colunas


def recortar(dbf: Path, destino: Path, campos: tuple[str, ...], em_branco: set[str]) -> int:
    """Escreve um DBF (dBase III) só com `campos`, copiando os bytes do original."""
    cabecalho, colunas = _descritores(dbf)
    por_nome = {bloco[:11].split(b"\0")[0].decode("ascii"): (bloco, inicio, tamanho)
                for bloco, inicio, tamanho in colunas}
    faltando = [c for c in campos if c not in por_nome]
    if faltando:
        raise SystemExit(f"{dbf.name}: colunas ausentes no original: {faltando}")
    escolhidas = [(nome, *por_nome[nome]) for nome in campos]

    total, tamanho_cabecalho, tamanho_registro = struct.unpack("<IHH", cabecalho[4:12])
    novo_registro = 1 + sum(tamanho for _, _, _, tamanho in escolhidas)
    registros = []
    with dbf.open("rb") as arquivo:
        arquivo.seek(tamanho_cabecalho)
        for _ in range(total):
            registro = arquivo.read(tamanho_registro)
            if len(registro) < tamanho_registro or registro[:1] == b"\x1a":
                break
            if registro[:1] == b"*":
                continue
            partes = [b" "]
            for nome, _bloco, inicio, tamanho in escolhidas:
                partes.append(b" " * tamanho if nome in em_branco else registro[inicio : inicio + tamanho])
            registros.append(b"".join(partes))

    descritores = b""
    for _nome, bloco, _inicio, _tamanho in escolhidas:
        descritores += bloco[:12] + b"\0" * 4 + bloco[16:18] + b"\0" * 14
    novo_cabecalho = (
        bytes([0x03]) + cabecalho[1:4]  # versão dBase III e a data do original
        + struct.pack("<IHH", len(registros), 32 + len(descritores) + 1, novo_registro)
        + b"\0" * 20
    )
    with destino.open("wb") as saida:
        saida.write(novo_cabecalho + descritores + b"\x0d" + b"".join(registros) + b"\x1a")
    return len(registros)


def conferir(dbf_original: Path, recorte: Path, campos: tuple[str, ...], em_branco: set[str]) -> None:
    """O recorte devolve, linha a linha, os mesmos valores que o loader leria do original."""
    originais = list(ler_dbf(dbf_original))
    lidos = list(ler_dbf(recorte))
    if len(originais) != len(lidos):
        raise SystemExit(f"{recorte.name}: {len(lidos)} linhas, o original tem {len(originais)}")
    for numero, (a, b) in enumerate(zip(originais, lidos), start=1):
        for campo in campos:
            esperado = "" if campo in em_branco else a[campo]
            if b[campo] != esperado:
                raise SystemExit(f"{recorte.name}, linha {numero}, {campo}: {b[campo]!r} != {esperado!r}")
        if set(b) != set(campos):
            raise SystemExit(f"{recorte.name}: colunas {sorted(set(b) - set(campos))} a mais")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origem", type=Path, help="pasta com os .dbc originais (padrão: baixa do FTP)")
    parser.add_argument("--destino", type=Path, default=DIR_AMOSTRA)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as temporario:
        pasta = Path(temporario)
        for nome, (fonte, esperado) in ORIGINAIS.items():
            if args.origem:
                original = args.origem / nome
            else:
                from loader.ftp import ClienteFTP

                ftp = ClienteFTP()
                try:
                    original = ftp.baixar(fonte, nome, pasta)
                finally:
                    ftp.fechar()
            obtido = sha256(original)
            if obtido != esperado:
                raise SystemExit(f"{nome}: sha256 {obtido} difere do original medido ({esperado})")

            dbf = pasta / (Path(nome).stem + "_original.dbf")
            decompress(str(original), str(dbf))
            destino = args.destino / (Path(nome).stem + ".dbf")
            linhas = recortar(dbf, destino, CAMPOS[nome], EM_BRANCO.get(nome, set()))
            conferir(dbf, destino, CAMPOS[nome], EM_BRANCO.get(nome, set()))
            print(f"{destino}: {linhas} linhas, {len(CAMPOS[nome])} colunas, "
                  f"{destino.stat().st_size / 1e6:.2f} MB; conferido contra o original (sha256 {esperado[:12]}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
