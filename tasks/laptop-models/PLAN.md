# laptop-models plan: Qwen3.5 4B and 9B on the laptop

Goal behind it: find the smallest open model that is good and fast enough for the "Ask about this item" box. Rented models are Johnny's later decision (2026-12-26).

Exam: 80 questions (10 tuned, 30 held-out, 20 sealed, 20 new sealed), 3 runs each. Suggested pass mark: 95% right and a median under 10 seconds.

## Chunks

- [x] **laptop-models-C1 Clear tool rule.** `price_change` and `price_graph` no longer compete: a graph open or named means `price_graph`, any other change over days means `price_change`. Verify: `uv run pytest`.
- [x] **laptop-models-C2 Second sealed set.** `tests/eval/graph_sealed_2.yaml`, 20 questions, committed (19262f8) before any model saw them. Verify: `uv run pytest tests/test_graph_questions.py`.
- [ ] **laptop-models-C3 Practice runs.** Each model with thinking on and off, on the practice set and the tuned questions only; pick one way per model. Verify: saved attempts in `results/`.
- [ ] **laptop-models-C4 Exam.** 240 answers per model in the picked way. Verify: 480 saved attempts in `results/`, table in `README.md`.

## Autonomy
Johnny 2026-12-26: "go test the two laptop models", "keep going until both models are fully tested".
- scope: `personal\osrs-market-agent`, branch `claude/laptop-models` (stacked on `claude/graph-reading`); the website is not touched
- no merge, no deploy, no spending; rented models wait for Johnny
