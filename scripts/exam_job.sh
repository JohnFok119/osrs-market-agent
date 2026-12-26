#!/bin/bash
# exam_job.sh <practice|exam> <model> <GB free needed> <runs> <think:tag>...
# One bounded job: starts the benchmark server, runs each way in turn, stops the server at the end.
# Stops early when a run fails, memory falls under 2 GB, or the server is lost. Saved answers are kept.
cd "$(dirname "$0")/.." || exit 1
kind=$1 model=$2 need=$3 runs=$4; shift 4
D=traces/laptop-models
free_mb() { awk '/^MemFree/ {print int($2/1024)}' /proc/meminfo; }
winkill() { [ -r "/proc/$1/winpid" ] && taskkill //F //T //PID "$(cat "/proc/$1/winpid")" >/dev/null 2>&1; }

if curl -s -m 2 http://127.0.0.1:11435/api/version >/dev/null; then echo "NOT STARTED: port 11435 is in use"; exit 5; fi
f=$(free_mb)
if [ "$f" -lt $((need * 1024)) ]; then echo "NOT STARTED $model: only $f MB free"; exit 3; fi
OLLAMA_HOST=127.0.0.1:11435 LLAMA_ARG_CACHE_RAM=512 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 \
  OLLAMA_KEEP_ALIVE=30m ollama serve >>$D/server.log 2>&1 &
server=$!
run=
trap 'winkill "$run"; winkill "$server"' EXIT
trap 'exit 6' INT TERM
for _ in $(seq 30); do curl -s -m 2 http://127.0.0.1:11435/api/version >/dev/null && break; sleep 1; done

for way in "$@"; do
  think=${way%%:*} tag=${way##*:}
  echo "START $kind $model think=$think $tag, $(free_mb) MB free, $(date +%H:%M)"
  bash scripts/run_exam.sh "$kind" "$model" "$think" "$tag" "$runs" 2>&1 &
  run=$!
  while kill -0 $run 2>/dev/null; do
    f=$(free_mb)
    if [ "$f" -lt 2048 ]; then echo "LOW MEMORY $f MB: stopping $tag"; exit 4; fi
    sleep 10
  done
  wait $run || { echo "JOB STOPPED at $tag"; exit 2; }
done
echo "JOB DONE $(date +%H:%M)"
