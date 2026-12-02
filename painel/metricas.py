"""Junta anos ou lugares das métricas publicadas, sem redefini-las.

As métricas são calculadas no dbt (transformacao/macros/metricas.sql) e
publicadas por ano em `consumo.metrica_*_ano`. Quando o filtro do painel cobre
vários anos, ou "Todas" as regiões, estas funções aplicam a regra da coluna
`combinacao` de `consumo.metrica_definicao`: contagens somam, o pico é o
máximo, e as razões são refeitas a partir das somas, nunca pela média.
"""

from __future__ import annotations

import pandas as pd


def _razao(numerador: pd.Series, denominador: pd.Series) -> pd.Series:
    return (numerador / denominador).where(denominador > 0)


def combinar_ocupacao(anual: pd.DataFrame, chaves: list[str]) -> pd.DataFrame:
    """Linhas de metrica_regiao_ano ou metrica_estabelecimento_ano, juntadas por `chaves`."""
    if anual.empty:
        return anual.assign(ocupacao_periodo=pd.Series(dtype=float))
    juntas = anual.groupby(chaves, as_index=False, dropna=False).agg(
        semanas=("semanas", "sum"),
        semanas_acima_de_85=("semanas_acima_de_85", "sum"),
        paciente_dias=("paciente_dias", "sum"),
        leito_dias=("leito_dias", "sum"),
        pico_ocupacao=("pico_ocupacao", "max"),
    )
    juntas["ocupacao_periodo"] = _razao(juntas["paciente_dias"], juntas["leito_dias"])
    return juntas


def combinar_causas(anual: pd.DataFrame) -> pd.DataFrame:
    """Linhas de metrica_causa_excesso_*_ano juntadas por capítulo, com a parcela refeita."""
    if anual.empty:
        return pd.DataFrame(columns=["capitulo_cid", "capitulo_nome", "paciente_dias_excesso", "parcela_excesso"])
    juntas = anual.groupby(["capitulo_cid", "capitulo_nome"], as_index=False).agg(
        paciente_dias_excesso=("paciente_dias_excesso", "sum"),
    )
    total = juntas["paciente_dias_excesso"].sum()
    juntas["parcela_excesso"] = juntas["paciente_dias_excesso"] / total if total > 0 else 0.0
    return juntas.sort_values("paciente_dias_excesso", ascending=False, ignore_index=True)
