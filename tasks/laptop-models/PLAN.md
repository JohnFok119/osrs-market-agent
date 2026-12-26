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
- standing go (Admiral on Johnny's word, 2026-12-26 night): local commits, push this feature branch, draft pull request; never main
- gate: C4 does not start before the Admiral's message about the Gemini Neon review of pull request 3 (fixes to agent code land first). C3 may start when the card is free and cool
- stop when: C3 and C4 ticked and `uv run pytest` passes
- ping the Admiral for: a blocker, a resource conflict, or all work done

## Handoff (2026-12-26, about 3:00 AM local)

**Done:** C1 and C2, plus the exam now saves tokens read and written per answer. Tests: 164 passed after the tool rule (full offline suite, 7 live tests deselected); after the token change the full offline suite was rerun (165 passed, 7 live tests deselected). Everything is committed and pushed on `claude/laptop-models`; no pull request opened yet for this branch.

**Not done:** no Qwen3.5 answer exists yet. The new tool rule has not been tried on any model either: a trial on `qwen3:4b` was stopped before its first answer because the card was running at a fifth of its speed.

**Models (in Ollama, Q4_K_M):**
- `qwen3.5-precise:4b` from `qwen3.5:4b` (3.3 GB), `qwen3.5-precise:9b` from `qwen3.5:9b`. The only difference is `presence_penalty` 0 instead of Ollama's 1.5.
- The agent sends temperature 0.6, top_p 0.95, top_k 20, 8192 context (`config.py`). With penalty 0 this is the model card's "thinking, precise" set. Thinking off uses the same numbers (the card suggests 0.7 and 0.8 there).
- To make them again: `POST http://127.0.0.1:11434/api/create {"model":"qwen3.5-precise:4b","from":"qwen3.5:4b","parameters":{"presence_penalty":0},"stream":false}`.

**Waiting for:** the `gpu` lease (holder name `osrs-website`; requested again 2026-12-26 11:28 UTC, first in the queue behind `android-night-wide`), the Android build and emulator tests to end (`cpu` and `ram` leases not held by `android-night`), and the card back at normal speed. On 2026-12-26 it sat at 300 of 1560 MHz with thermal slowdown active and wrote 2 to 3 tokens a second.
- Check: `node C:\Users\johnn\personal\fleet\lease.mjs status`, and under load `nvidia-smi --query-gpu=clocks.sm,temperature.gpu,clocks_throttle_reasons.sw_thermal_slowdown --format=csv`.
- Wait with a `Monitor` (30 min, start it again when it expires) that ends when gpu is held by `osrs-website` and neither cpu nor ram is held by `android-night`. If the queue entry is gone, `lease.mjs request gpu --holder osrs-website --what "<what>" --peak "<peak>"`.

**Next step, once the card is free:**
1. Start the benchmark server in the background, on its own port so Johnny's Ollama app on 11434 stays as it is: `OLLAMA_HOST=127.0.0.1:11435 LLAMA_ARG_CACHE_RAM=512 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_KEEP_ALIVE=30m ollama serve`. Look at `tg = ... t/s` in its output before trusting any speed.
2. Practice, C3, one run each: `scripts/run_exam.sh practice qwen3.5-precise:4b 1 4b-think 1`, then the same with `0 4b-nothink`, then both for 9b. Pick thinking on or off per model from these only. Agent changes are allowed here, never after seeing sealed answers.
3. Exam, C4, three runs: `scripts/run_exam.sh exam <model> <0|1> <new tag> 3` (use a new tag: the tuned file name is shared with practice). 80 questions: `tests/eval/graph_sealed_2.yaml` (20, new and unseen by any model), `graph_sealed.yaml` (20), `heldout.yaml` (30), `questions.yaml` (10).
4. A background command stops at 2 hours: run the same line again and it resumes. One model at a time.
5. 9b is 6.6 GB and the desktop already uses 2 to 3 GB of the 8 GB card, so part of it may land in normal memory. Check free memory first and report the split.
6. `uv run python scripts/summarize_results.py results/<name>.csv <jsonl files>`, README table, tick chunks, draft pull request on `claude/graph-reading`, day log. Then stop the server and release the `gpu` lease.

**Say in the report:** held-out 21 and 22 are no longer a clean test, because the tool rule was written after seeing them fail; the new sealed set is the clean one.
