#!/usr/bin/env bash
# Uso: REPLICAS=3 ./run_tests.sh load|ramp [node go python]
#   ramp   : estresse em UMA execucao por API, de 0 a 800 usuarios em 300 s (+30 s)
#   load   : 100 usuarios, subida 30 s + 30 s medidos, 3 repeticoes (mediana)
#   stress : 50..800 usuarios (dobrando), subida 30 s + 30 s medidos;
#            para se erro > 5% ou a vazao cair
# REPLICAS = quantas replicas estao no ar (so serve para nomear os arquivos).
# Variaveis: HOST PORT JMETER PYTHON COOLDOWN REPLICAS
set -euo pipefail
cd "$(dirname "$0")"

MODE=${1:?uso: ./run_tests.sh load|stress [apis]}; shift || true
APIS=${*:-node go python}
HOST=${HOST:-localhost}; PORT=${PORT:-8080}
JMETER=${JMETER:-jmeter}; PYTHON=${PYTHON:-python3}
COOLDOWN=${COOLDOWN:-10}; REPLICAS=${REPLICAS:-3}

case "$MODE" in
  load)   STEPS="100";                     RAMP=30;  MEASURE=30;  REPS=3 ;;
  stress) STEPS="50 100 200 400 800";      RAMP=30;  MEASURE=30;  REPS=1 ;;
  ramp)   STEPS="800";                     RAMP=300; MEASURE=30;  REPS=1 ;;
  *) echo "modo invalido: $MODE"; exit 1 ;;
esac
DURATION=$((RAMP + MEASURE))
OUT=results
mkdir -p "$OUT"

sample_stats() {  # $1 = arquivo de saida
  echo "ts,name,cpu,mem" > "$1"
  while true; do
    docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' | sed "s/^/$(date +%s),/" >> "$1"
  done
}

for api in $APIS; do
  for rep in $(seq 1 $REPS); do
    prev=0
    for t in $STEPS; do
      P="$OUT/${api}_${MODE}_r${REPLICAS}_u${t}_n${rep}"
      echo ">>> $MODE | api=$api | replicas=$REPLICAS | usuarios=$t | repeticao=$rep"
      # zera as tabelas (sem lixo de linhas apagadas) para cada degrau partir do mesmo estado
      docker exec users-benchmark-postgres-1 psql -U app -d usersdb -qc \
        "TRUNCATE node_api.users, go_api.users, python_api.users RESTART IDENTITY" > /dev/null
      sleep 5
      sample_stats "${P}_stats.csv" & SPID=$!
      "$JMETER" -n -t jmeter/users_api.jmx \
        -Jhost="$HOST" -Jport="$PORT" -Japi="$api" \
        -Jthreads="$t" -Jramp="$RAMP" -Jduration="$DURATION" \
        -l "$P.jtl" > "${P}_jmeter.log" 2>&1 || echo "jmeter retornou erro"
      kill "$SPID" 2>/dev/null || true; wait "$SPID" 2>/dev/null || true
      CR=$RAMP; [ "$MODE" = ramp ] && CR=0
      read -r rps err stop < <("$PYTHON" summarize.py check "$P.jtl" "$CR" "$prev" | tr -d '\r')
      echo "    vazao=$rps req/s  erros=$err%"
      prev=$rps
      sleep "$COOLDOWN"
      if [ "$MODE" = stress ] && [ "$stop" = 1 ]; then echo "    parando (erro>5% ou vazao caiu)"; break; fi
    done
  done
done

"$PYTHON" summarize.py
