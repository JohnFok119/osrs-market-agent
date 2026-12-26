#!/bin/bash
# measure_speed.sh <model> <think 0|1> <tag>
# How fast one model answers right now, on 10 practice questions (never exam questions), with the
# card's clock and watts and the processor load sampled next to it. Starts and stops its own server.
cd "$(dirname "$0")/.." || exit 1
D=traces/laptop-models
OUT=$D/speed-$3-$(date +%m%d-%H%M)
mkdir -p "$D"
winkill() { [ -r "/proc/$1/winpid" ] && taskkill //F //T //PID "$(cat "/proc/$1/winpid")" >/dev/null 2>&1; }

if curl -s -m 2 http://127.0.0.1:11435/api/version >/dev/null; then echo "NOT STARTED: port 11435 is in use"; exit 5; fi
export OLLAMA_HOST=127.0.0.1:11435 PYTHONIOENCODING=utf-8 OSRS_MODEL="$1" OSRS_REASONING="$2"
LLAMA_ARG_CACHE_RAM=512 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_KEEP_ALIVE=30m \
  ollama serve >"$OUT.server.log" 2>&1 &
server=$!
card= cpu=
trap 'winkill "$card"; winkill "$cpu"; winkill "$server"' EXIT
trap 'exit 6' INT TERM
for _ in $(seq 30); do curl -s -m 2 http://127.0.0.1:11435/api/version >/dev/null && break; sleep 1; done

E="uv run --no-sync python -m osrs_agent.eval"
$E --only 2 --results "$OUT.warmup.jsonl" >/dev/null 2>&1  # loads the model; not counted
nvidia-smi --query-gpu=clocks.sm,power.draw,enforced.power.limit,temperature.gpu,utilization.gpu \
  --format=csv,noheader,nounits -l 2 >"$OUT.card.csv" &
card=$!
node -e 'const os=require("os");const t=()=>os.cpus().reduce((a,c)=>{const v=Object.values(c.times);return [a[0]+c.times.idle,a[1]+v.reduce((x,y)=>x+y)]},[0,0]);let p=t();setInterval(()=>{const n=t();console.log((100*(1-(n[0]-p[0])/(n[1]-p[1]))).toFixed(1));p=n},2000)' >"$OUT.cpu.csv" &
cpu=$!
$E --snapshot graph --questions tests/eval/graph_practice.yaml --only 2,4,5,9,13,16,18 --results "$OUT.jsonl"
$E --only 3,5,9 --results "$OUT.jsonl"
winkill "$card"; winkill "$cpu"

uv run --no-sync python - "$OUT" <<'PY'
import json
import re
import sys
from pathlib import Path
from statistics import mean, median

out = sys.argv[1]
rows = [json.loads(line) for line in Path(out + ".jsonl").read_text("utf-8").splitlines()]
seconds = [r["seconds"] for r in rows]
card = [[float(v) for v in line.split(",")] for line in Path(out + ".card.csv").read_text().splitlines()
        if re.fullmatch(r"[\d., ]+", line)]
busy = [c for c in card if c[4] >= 50]
load = [float(v) for v in Path(out + ".cpu.csv").read_text().split()]
speeds = [float(v) for v in re.findall(r"tg = +([\d.]+) t/s", Path(out + ".server.log").read_text(errors="ignore"))]
print(f"SPEED {out}")
print(f"  {len(rows)} answers, {sum(r['pass'] for r in rows)} right, median {median(seconds):.1f} s, "
      f"mean {mean(seconds):.1f} s, 240 answers in {mean(seconds) * 240 / 3600:.1f} h")
if speeds:
    print(f"  writes {median(speeds):.1f} tokens a second")
if busy:
    clock, watts, limit, heat, _ = (median(c) for c in zip(*busy))
    print(f"  card while working: {clock:.0f} MHz, {watts:.0f} of {limit:.0f} W, {heat:.0f} C")
if load:
    print(f"  processor load: median {median(load):.0f}%, highest {max(load):.0f}%")
PY
