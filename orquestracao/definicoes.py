"""Grafo da E3 e da E4: lote, marts, publicação com retry, freshness, backfill por ano,
ETL reverso para a fila da Central de Regulação e descarte do bruto (LGPD)."""

from dagster import (
    AssetExecutionContext,
    AssetSelection,
    Backoff,
    DefaultScheduleStatus,
    Definitions,
    Failure,
    RetryPolicy,
    ScheduleDefinition,
    StaticPartitionsDefinition,
    asset,
    define_asset_job,
    MaterializeResult,
)

# Desde 2020: as competências de 2021 trazem AIHs com saída (e paciente-dia) em 2020.
PARTICOES_ANO = StaticPartitionsDefinition([str(ano) for ano in range(2020, 2027)])


@asset(group_name="e3", description="O lakehouse de lote tem snapshot de internação.")
def lote_conferido() -> None:
    from transformacao.fontes import conferir_lote

    conferir_lote()


@asset(deps=[lote_conferido], group_name="e3", description="dbt build das camadas staging, intermediate e marts.")
def marts() -> None:
    from transformacao.pipeline import construir

    construir()


def _falhar_se_marcado() -> None:
    from transformacao.caminhos import caminho_duckdb

    flag = caminho_duckdb().parent / "falhar_publicacao"
    if flag.exists():
        flag.unlink()
        raise Failure(
            "Publicação indisponível: a dependência foi derrubada de propósito. "
            "O retry publica em seguida."
        )


@asset(
    deps=[marts],
    group_name="e3",
    retry_policy=RetryPolicy(max_retries=1, delay=1),
    description="Copia os marts para o schema consumo. A primeira tentativa falha se o arquivo de falha existir.",
)
def publicar_consumo() -> None:
    _falhar_se_marcado()
    from transformacao.publicar import publicar

    publicar()


@asset(deps=[publicar_consumo], group_name="e3", description="Confere o SLA de 24 horas da ocupação semanal.")
def freshness() -> dict:
    from transformacao.publicar import ler_freshness

    linha = ler_freshness()
    if not linha["dentro_do_sla"]:
        raise Failure(f"fora do SLA de {linha['sla_horas']} h: atraso {linha['atraso_horas']}")
    return linha


@asset(
    deps=[publicar_consumo],
    group_name="e3",
    # Destino fora do ar: 3 tentativas (espera de 5 s e depois 15 s). Esgotadas, o asset
    # fica com falha e o envio seguinte manda a janela inteira de novo.
    retry_policy=RetryPolicy(max_retries=2, delay=5, backoff=Backoff.EXPONENTIAL),
    description=(
        "ETL reverso: empurra as semanas acima do limiar (últimas 8 com dado) para a fila "
        "da Central de Regulação. Idempotente; cada tentativa fica em reverso.envio."
    ),
)
def alertas_regulacao() -> MaterializeResult:
    from reverso.enviar import enviar

    resultado = enviar()
    return MaterializeResult(metadata={chave: str(valor) for chave, valor in resultado.items()})


@asset(
    partitions_def=PARTICOES_ANO,
    group_name="backfill",
    description="Reconstrói um ano e publica só esse ano no consumo, sem apagar os outros.",
)
def consumo_ano(context: AssetExecutionContext) -> None:
    from transformacao.pipeline import construir
    from transformacao.publicar import publicar

    ano = int(context.partition_key)
    construir([ano], serie_completa=False)
    publicar([ano], substituir=False)


pipeline_analitico = define_asset_job("pipeline_analitico", selection=AssetSelection.groups("e3"))
republicar = define_asset_job("republicar", selection=AssetSelection.assets(publicar_consumo))
backfill_ano = define_asset_job("backfill_ano", selection=AssetSelection.assets(consumo_ano))
enviar_alertas = define_asset_job("enviar_alertas", selection=AssetSelection.assets(alertas_regulacao))

agenda_diaria = ScheduleDefinition(
    job=pipeline_analitico,
    cron_schedule="0 6 * * *",
    execution_timezone="America/Sao_Paulo",
    default_status=DefaultScheduleStatus.RUNNING,
)

@asset(
    group_name="lgpd",
    description="Apaga do volume e do bucket o arquivo RD (com NASC e CEP) com mais de 6 meses.",
)
def descarte_bruto() -> None:
    from datetime import date

    from governanca.descarte import descartar
    from governanca.retencao import corte_bruto_rotina

    descartar(
        corte_bruto_rotina(date.today()),
        {"bruto"},
        executar=True,
        motivo="rotina mensal: arquivo bruto com NASC e CEP além de 6 meses",
    )


rotina_descarte_bruto = define_asset_job("descarte_bruto", selection=AssetSelection.assets(descarte_bruto))

# O microdado (origem e lakehouse) não tem agenda: o descarte anual é
# irreversível e passa por simulação e revisão humana (docs/e4/02-lgpd.md).
agenda_descarte_bruto = ScheduleDefinition(
    job=rotina_descarte_bruto,
    cron_schedule="0 4 1 * *",
    execution_timezone="America/Sao_Paulo",
    default_status=DefaultScheduleStatus.RUNNING,
)

defs = Definitions(
    assets=[lote_conferido, marts, publicar_consumo, freshness, alertas_regulacao, consumo_ano, descarte_bruto],
    jobs=[pipeline_analitico, republicar, backfill_ano, enviar_alertas, rotina_descarte_bruto],
    schedules=[agenda_diaria, agenda_descarte_bruto],
)
