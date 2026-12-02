#!/bin/sh
# Conecta com cada papel das migrações 0009 a 0013 e confere o que cada um lê e o que é negado.
# Exige o perfil e3 no ar (consumo publicado). Grava a saída em medicoes/e4/.
set -eu
cd "$(dirname "$0")/.."
# COMPOSE troca o comando do Compose (ex.: um projeto de teste isolado).
C=${COMPOSE:-docker compose --profile e3}
mkdir -p medicoes/e4
saida="medicoes/e4/acesso_$(date +%Y-%m-%d).txt"
set +e
$C run --rm --no-deps \
  -e POSTGRES_DB="${POSTGRES_DB:-leitos}" \
  -e POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-leitos}" \
  -e PAINEL_PASSWORD="${PAINEL_PASSWORD:-painel}" \
  -e GESTOR_PASSWORD="${GESTOR_PASSWORD:-gestor}" \
  -e ANALISTA_PASSWORD="${ANALISTA_PASSWORD:-analista}" \
  -e ETL_REVERSO_PASSWORD="${ETL_REVERSO_PASSWORD:-reverso}" \
  painel python -m governanca.demo_acesso > "$saida"
status=$?
set -e
cat "$saida"
echo "Gravado em $saida"
exit "$status"
