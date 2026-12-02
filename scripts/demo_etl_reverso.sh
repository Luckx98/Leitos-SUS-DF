#!/bin/sh
# ETL reverso: envio, ação do regulador, fila fora do ar, retomada e conferência.
# Exige o perfil e3 no ar. Grava a saída em medicoes/e4/.
# COMPOSE troca o comando do Compose (ex.: um projeto de teste isolado).
set -u
cd "$(dirname "$0")/.."
C=${COMPOSE:-docker compose --profile e3}
mkdir -p medicoes/e4
saida="medicoes/e4/etl_reverso_$(date +%Y-%m-%d).txt"
etapa() { $C exec -T orquestrador python -m reverso.demo "$@"; }

# O Dagster cria o próprio armazenamento na primeira subida. Rodar um job antes
# de o daemon terminar corrompe o banco de agendas (duas versões gravadas ao
# mesmo tempo); por isso a demonstração espera a interface responder.
for _ in $(seq 1 60); do
  $C exec -T orquestrador python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/server_info', timeout=2)" >/dev/null 2>&1 && break
  sleep 2
done

{
  echo "ETL reverso — $(date -u '+%Y-%m-%d %H:%M') UTC"
  echo
  echo "1. Envio com a fila no ar"
  etapa enviar; echo "   saída=$?"
  echo
  echo "2. O regulador assume um alerta na fila"
  etapa assumir; echo "   saída=$?"
  echo
  echo "3. Fila fora do ar (docker compose stop regulacao)"
  $C stop regulacao >/dev/null 2>&1
  etapa enviar; echo "   saída=$? (esperado: falha depois das tentativas)"
  echo
  echo "4. Fila de volta; a rodada seguinte reenvia a janela"
  $C start regulacao >/dev/null 2>&1
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    $C exec -T regulacao python -c "import urllib.request; urllib.request.urlopen('http://localhost:8600/saude', timeout=2)" >/dev/null 2>&1 && break
    sleep 1
  done
  etapa enviar; echo "   saída=$?"
  echo
  echo "5. Conferência: mesmos números do consumo, sem chave repetida, andamento preservado"
  etapa conferir; echo "   saída=$?"
} 2>&1 | grep -v "^ Container " | tee "$saida"
echo "Gravado em $saida"
grep -q "5. Conferência" "$saida" && tail -1 "$saida" | grep -q "saída=0"
