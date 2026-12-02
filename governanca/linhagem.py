"""Gera a linhagem da fonte pública ao consumidor a partir do manifest.json do dbt.

O dbt conhece o meio (bronze → staging → intermediate → marts). O começo
está no `meta` de cada fonte (transformacao/models/staging/_fontes.yml): arquivo
do DATASUS, função do loader, tabela da origem e tabela do lakehouse. O fim está
nos `exposures` (transformacao/models/_exposicoes.yml): painel, fila da
regulação, gestor e analista. Tudo isso vai para o manifest, e esta página é
derivada dele; não se edita à mão.

    dbt parse --project-dir transformacao --profiles-dir transformacao
    python -m governanca.linhagem              # escreve docs/e4/linhagem.md
    python -m governanca.linhagem --conferir   # falha se a página estiver desatualizada
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MANIFESTO = RAIZ / "transformacao" / "target" / "manifest.json"
DESTINO = RAIZ / "docs" / "e4" / "linhagem.md"


@dataclass(frozen=True)
class Fonte:
    nome: str
    fontes_publicas: tuple[str, ...]
    carregado_por: str
    origem_oltp: str
    lakehouse: str | None
    derivada_de: str | None = None

    @property
    def publicas_curtas(self) -> tuple[str, ...]:
        return tuple(f.split(" — ")[0] for f in self.fontes_publicas)


def _id(texto: str) -> str:
    return re.sub(r"\W", "_", texto)


def _ler(manifesto: dict) -> tuple[dict[str, Fonte], dict[str, dict], dict[str, list[str]], int]:
    fontes = {}
    for chave, no in manifesto["sources"].items():
        meta = no.get("meta") or no.get("config", {}).get("meta") or {}
        faltando = {"fonte_publica", "carregado_por", "origem_oltp", "lakehouse"} - set(meta)
        if faltando:
            raise SystemExit(f"fonte {no['name']} sem {sorted(faltando)} no meta (_fontes.yml)")
        publicas = meta["fonte_publica"]
        publicas = tuple(publicas) if isinstance(publicas, list) else (publicas,)
        fontes[chave] = Fonte(no["name"], publicas, meta["carregado_por"], meta["origem_oltp"],
                              meta["lakehouse"], meta.get("derivada_de"))
    exposicoes = {chave: no for chave, no in manifesto["exposures"].items()}
    pais = manifesto["parent_map"]
    modelos = sum(1 for no in manifesto["nodes"].values() if no["resource_type"] == "model")
    return fontes, exposicoes, pais, modelos


def _fontes_acima(no: str, pais: dict[str, list[str]], fontes: dict[str, Fonte]) -> set[str]:
    vistos, pilha, achadas = set(), [no], set()
    while pilha:
        atual = pilha.pop()
        if atual in vistos:
            continue
        vistos.add(atual)
        if atual in fontes:
            achadas.add(atual)
        pilha.extend(pais.get(atual, []))
    return achadas


def _nome_modelo(chave: str) -> str:
    return chave.rsplit(".", 1)[-1]


def gerar(manifesto: dict) -> str:
    fontes, exposicoes, pais, modelos = _ler(manifesto)
    consumidas: dict[str, set[str]] = {}  # tabela de consumo → exposures
    for chave, exp in exposicoes.items():
        for pai in exp["depends_on"]["nodes"]:
            consumidas.setdefault(pai, set()).add(chave)

    m = ["flowchart LR"]
    m.append('  subgraph F["Fonte pública"]')
    for publica in sorted({p for f in fontes.values() for p in f.publicas_curtas}):
        m.append(f'    {_id("f_" + publica)}["{publica}"]')
    m.append("  end")
    m.append('  subgraph O["Origem OLTP (Postgres, public)"]')
    for origem in sorted({f.origem_oltp for f in fontes.values()}):
        m.append(f'    {_id("o_" + origem)}["{origem}"]')
    m.append("  end")
    m.append('  subgraph L["Lakehouse (Iceberg, caminho de lote)"]')
    for lake in sorted({x for f in fontes.values() for x in (f.lakehouse, f.derivada_de) if x}):
        m.append(f'    {_id("l_" + lake)}["{lake}"]')
    m.append("  end")
    m.append('  subgraph D["dbt (DuckDB)"]')
    for chave in sorted(fontes):
        m.append(f'    {_id("b_" + chave)}["bronze.{fontes[chave].nome}"]')
    m.append(f'    dbt_modelos["{modelos} modelos: staging → intermediate → marts"]')
    m.append("  end")
    m.append('  subgraph C["Consumo (Postgres, schema consumo)"]')
    for tabela in sorted(consumidas):
        m.append(f'    {_id("c_" + tabela)}["consumo.{_nome_modelo(tabela)}"]')
    m.append("  end")
    m.append('  subgraph U["Consumidores"]')
    for chave in sorted(exposicoes):
        exp = exposicoes[chave]
        papel = (exp.get("meta") or exp.get("config", {}).get("meta") or {}).get("papel", "")
        m.append(f'    {_id("u_" + chave)}["{exp.get("label") or exp["name"]}<br/><small>{papel}</small>"]')
    m.append("  end")

    arestas = set()
    for chave, f in fontes.items():
        if f.derivada_de:
            # Calculada no lakehouse: a ligação é com a tabela de que deriva.
            arestas.add((_id("l_" + f.derivada_de), _id("l_" + f.lakehouse)))
            arestas.add((_id("l_" + f.lakehouse), _id("b_" + chave)))
            arestas.add((_id("b_" + chave), "dbt_modelos"))
            continue
        for publica in f.publicas_curtas:
            arestas.add((_id("f_" + publica), _id("o_" + f.origem_oltp)))
        if f.lakehouse:
            arestas.add((_id("o_" + f.origem_oltp), _id("l_" + f.lakehouse)))
            arestas.add((_id("l_" + f.lakehouse), _id("b_" + chave)))
        else:
            arestas.add((_id("o_" + f.origem_oltp), _id("b_" + chave)))
        arestas.add((_id("b_" + chave), "dbt_modelos"))
    for tabela, consumidores in consumidas.items():
        arestas.add(("dbt_modelos", _id("c_" + tabela)))
        for consumidor in consumidores:
            arestas.add((_id("c_" + tabela), _id("u_" + consumidor)))
    m.extend(f"  {a} --> {b}" for a, b in sorted(arestas))

    linhas = [
        "# Linhagem da fonte ao consumo",
        "",
        "<!-- Gerado por `python -m governanca.linhagem` a partir do manifest.json do dbt. Não editar à mão. -->",
        "",
        "Página gerada do `manifest.json` do dbt: o meta das fontes (`transformacao/models/staging/_fontes.yml`) "
        "dá o caminho antes do dbt, e os exposures (`transformacao/models/_exposicoes.yml`) dão o depois. "
        "O meio, modelo a modelo e coluna a coluna, está no [catálogo do dbt](https://luckx98.github.io/Leitos-SUS-DF/dbt/). "
        "A explicação está em [Catálogo e linhagem](05-catalogo-e-linhagem.md).",
        "",
        "```mermaid",
        *m,
        "```",
        "",
        "## De cada consumidor até a fonte pública",
        "",
        "| Consumidor | Login | Tabela de consumo | Entradas do dbt | Origem OLTP | Fonte pública |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for chave in sorted(exposicoes):
        exp = exposicoes[chave]
        papel = (exp.get("meta") or exp.get("config", {}).get("meta") or {}).get("papel", "")
        for tabela in sorted(exp["depends_on"]["nodes"]):
            acima = sorted(_fontes_acima(tabela, pais, fontes))
            entradas = ", ".join(f"`bronze.{fontes[f].nome}`" for f in acima)
            origens = ", ".join(sorted({f"`{fontes[f].origem_oltp}`" for f in acima}))
            publicas = ", ".join(sorted({p for f in acima for p in fontes[f].publicas_curtas}))
            if not acima:
                # Sem dado de entrada: a tabela vem só do código (ex.: o catálogo das métricas).
                entradas, origens, publicas = "— (gerada pelo código dbt, sem fonte de dados)", "—", "—"
            linhas.append(
                f"| {exp.get('label') or exp['name']} | `{papel}` | `consumo.{_nome_modelo(tabela)}` "
                f"| {entradas} | {origens} | {publicas} |"
            )
    linhas += [
        "",
        "## Antes do dbt",
        "",
        "| Entrada do dbt | Lakehouse | Origem OLTP | Carregado por | Fonte pública |",
        "| --- | --- | --- | --- | --- |",
    ]
    for chave in sorted(fontes):
        f = fontes[chave]
        lake = f"`{f.lakehouse}`" if f.lakehouse else "— (copiada da origem por `transformacao/fontes.py`)"
        if f.derivada_de:
            lake += f", calculada de `{f.derivada_de}`"
        publicas = "<br>".join(f.fontes_publicas)
        linhas.append(f"| `bronze.{f.nome}` | {lake} | `{f.origem_oltp}` | `{f.carregado_por}` | {publicas} |")
    linhas.append("")
    return "\n".join(linhas)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifesto", type=Path, default=MANIFESTO)
    parser.add_argument("--destino", type=Path, default=DESTINO)
    parser.add_argument("--conferir", action="store_true", help="falha se o destino estiver desatualizado")
    args = parser.parse_args()
    if not args.manifesto.exists():
        print(f"{args.manifesto} não existe: rode `dbt parse` antes", file=sys.stderr)
        return 2
    texto = gerar(json.loads(args.manifesto.read_text(encoding="utf-8")))
    if args.conferir:
        # O git no Windows pode entregar CRLF; a comparação é do conteúdo.
        atual = args.destino.read_text(encoding="utf-8").replace("\r\n", "\n") if args.destino.exists() else ""
        if atual != texto:
            print(f"{args.destino} está desatualizada: rode python -m governanca.linhagem", file=sys.stderr)
            return 1
        print(f"{args.destino} confere com o manifest")
        return 0
    args.destino.write_text(texto, encoding="utf-8", newline="\n")
    print(f"{args.destino} gerada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
