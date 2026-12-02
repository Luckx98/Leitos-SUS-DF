#!/bin/sh
# Mede as formas de entregar o dado do ADR 0005: CSV agendado (opção nula),
# destino puxando do warehouse e ETL reverso empurrando. Exige o perfil e3 no
# ar com a fila de regulação. Grava em medicoes/e4/disponibilizacao_AAAA-MM-DD.txt.
set -eu
cd "$(dirname "$0")/.."
C=${COMPOSE:-docker compose --profile e3}
$C exec -T orquestrador python -m reverso.medir_opcoes
