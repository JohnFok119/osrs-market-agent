#!/bin/bash
# Ask one local model the practice questions or the whole exam. Finished attempts are saved in
# traces/laptop-models/ and skipped on the next start, so a cut-off run resumes.
# run_exam.sh <practice|exam> <model> <think 0|1> <tag> <runs>
# Needs a benchmark Ollama server on port 11435 (see tasks/laptop-models/PLAN.md, Handoff).
cd "$(dirname "$0")/.." || exit 1
R=traces/laptop-models
mkdir -p "$R"
export OLLAMA_HOST=127.0.0.1:11435 PYTHONIOENCODING=utf-8 OSRS_MODEL="$2" OSRS_REASONING="$3"
E="uv run --no-sync python -m osrs_agent.eval --runs $5"
# Exit code 1 only means some answers were wrong; 2 means the model server is gone, so stop.
run() { $E "$@"; [ $? -le 1 ] || { echo "STOPPED $TAG"; exit 2; }; }
TAG=$4
if [ "$1" = practice ]; then
  run --snapshot graph --questions tests/eval/graph_practice.yaml --results "$R/$4-practice.jsonl"
  run --results "$R/$4-tuned.jsonl"
else
  run --snapshot graph --questions tests/eval/graph_sealed_2.yaml --results "$R/$4-sealed2.jsonl"
  run --snapshot graph --questions tests/eval/graph_sealed.yaml --results "$R/$4-sealed1.jsonl"
  run --questions tests/eval/heldout.yaml --results "$R/$4-heldout.jsonl"
  run --results "$R/$4-tuned.jsonl"
fi
echo "FINISHED $4"
