#!/bin/sh
# Gera a página de linhagem (docs/e4/linhagem.md) a partir do manifest do dbt e,
# sem --so-linhagem, o catálogo do dbt com os tipos das colunas lidos do DuckDB
# construído (exige o perfil e3 no ar). O GitHub Pages publica o catálogo sem
# tipos (--empty-catalog), gerado no CI sem dados.
#
#   scripts/gerar_catalogo.sh                # linhagem + medicoes/catalogo_dbt.html
#   scripts/gerar_catalogo.sh --so-linhagem  # só a página; não precisa de dados
set -eu
cd "$(dirname "$0")/.."
C=${COMPOSE:-docker compose --profile e3}
# No Git Bash (Windows), pwd devolve /c/... e o MSYS reescreve /app/docs; o Docker precisa de C:/...
export MSYS_NO_PATHCONV=1
RAIZ=$(pwd -W 2>/dev/null || pwd)
DBT="--project-dir transformacao --profiles-dir transformacao"

if [ "${1:-}" = "--so-linhagem" ]; then
  $C run --rm --no-deps -T -v "$RAIZ/docs:/app/docs" transformar sh -c "
    dbt parse $DBT && python -m governanca.linhagem"
else
  $C run --rm --no-deps -T -v "$RAIZ/docs:/app/docs" transformar sh -c "
    dbt docs generate $DBT --static &&
    python -m governanca.linhagem &&
    cp transformacao/target/static_index.html /app/medicoes/catalogo_dbt.html"
  echo "Catálogo: medicoes/catalogo_dbt.html (abra no navegador; não é versionado)"
fi
echo "Linhagem: docs/e4/linhagem.md (commite junto com a mudança no dbt)"
