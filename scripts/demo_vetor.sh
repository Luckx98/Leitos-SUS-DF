#!/bin/sh
# Compara a busca por cosseno com o limiar de 85%. Exige o perfil e3 no ar.
set -eu
cd "$(dirname "$0")/.."
# COMPOSE troca o comando do Compose (ex.: um projeto de teste isolado).
C=${COMPOSE:-docker compose --profile e3}
$C run --rm --no-deps transformar python -m semantico
