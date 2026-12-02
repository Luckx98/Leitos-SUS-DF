#!/bin/sh
# Esvazia o consumo e preenche, ano a ano, os anos que a carga tem. Exige o perfil e3 no ar.
set -eu
cd "$(dirname "$0")/.."
# COMPOSE troca o comando do Compose (ex.: um projeto de teste isolado).
C=${COMPOSE:-docker compose --profile e3}
$C exec -T orquestrador python -m orquestracao.demo_backfill
