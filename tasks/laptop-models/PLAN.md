# laptop-models plan: Qwen3.5 4B and 9B on the laptop

Goal behind it: find the smallest open model that is good and fast enough for the "Ask about this item" box. Rented models are Johnny's later decision (2026-12-26).

Exam: 80 questions (10 tuned, 30 held-out, 20 sealed, 20 new sealed), 3 runs each. Suggested pass mark: 95% right and a median under 10 seconds.

## Chunks

- [x] **laptop-models-C1 Clear tool rule.** `price_change` and `price_graph` no longer compete: a graph open or named means `price_graph`, any other change over days means `price_change`. Verify: `uv run pytest`.
- [x] **laptop-models-C2 Second sealed set.** `tests/eval/graph_sealed_2.yaml`, 20 questions, committed (19262f8) before any model saw them. Verify: `uv run pytest tests/test_graph_questions.py`.
- [x] **laptop-models-C3 Practice runs.** Each model with thinking on and off, on the practice set and the tuned questions only; pick one way per model. Verify: saved attempts in `results/`.
- [x] **laptop-models-C4 Exam.** 240 answers per model in the picked way. Verify: 480 saved attempts in `results/`, table in `README.md`.
- [ ] **laptop-models-C5 Speed.** When the card is back at normal speed, `scripts/measure_speed.sh` for each model on practice questions; then pass or fail. Verify: `card while working` shows far more than 300 MHz.

## Autonomy
Johnny 2026-12-26: "go test the two laptop models", "keep going until both models are fully tested".
- scope: `personal\osrs-market-agent`, branch `claude/laptop-models` (stacked on `claude/graph-reading`); the website is not touched
- no merge, no deploy, no spending; rented models wait for Johnny
- standing go (Admiral on Johnny's word, 2026-12-26 night): local commits, push this feature branch, draft pull request; never main
- gate: opened by the Admiral 2026-12-26 after the pull request 3 review. C4 may start once the review fixes are in, the full offline suite passes, C3 is done and the card is free and cool
- stop when: C3 and C4 ticked and `uv run pytest` passes
- ping the Admiral for: a blocker, a resource conflict, or all work done

## For Johnny

1. **Get the card back to speed:** unplug the charger and plug it back in, then restart the laptop if that does not help (only when no other chat has a long run going).
2. **4b's answer kinds:** 10 of its 12 misses say the right number and fill in the wrong kind of form. A fix is likely small, but it comes after seeing the exam, so it needs a new sealed set to prove it. Yes or no?
3. **9b mixes up price graph and daily averages** when a question fits both (3 of its 6 misses). Same rule: a fix needs a new sealed set.
4. Rented models: still his decision.

## Practice (C3)

The Admiral allowed practice at the slow speed (2026-12-26): every practice second is worthless, tokens count. No time limit exists in the agent, the Ollama client or `run_exam.sh`. Runs start with enough free memory (4b: 3 GB, 9b: 5 GB) and stop under 2 GB; a stopped run resumes.

**Round 1** found faults in the agent, all fixed with a failing test first. Results kept in `traces/laptop-models/round1/`.

| Way | Graph practice | Tuned | Why answers were lost |
|---|---|---|---|
| 4b, thinking off | 19/20 | 9/10 | minus sign dropped; same tool call repeated to the limit |
| 4b, thinking on | 20/20 | 10/10 | after the form fix; before it, question 20 was lost |
| 9b, thinking off | 17/20 | 7/10 | value left out of the form (2), minus sign dropped, garbled tool calls (3) |
| 9b, thinking on | not run | not run | stopped for the fixes |

- **Form step:** never thinks (qwen3.5 thought there until its context was full), and always carries a value (it was optional).
- **Garbled tool call:** Ollama answers 500 "expected element type"; now tried again, up to two times. The tokens of the garbled try are not counted.
- **Repeated tool call:** goes straight to the answer.
- **Rules text:** keep the minus sign.

**Round 2** asks all four ways again on the fixed agent; the pick comes from round 2 only.

| Way | Graph practice | Tuned | Total | Tokens written per answer (mean) |
|---|---|---|---|---|
| 4b, thinking off | 19/20 | 8/10 | 27/30 | 131 |
| **4b, thinking on (picked)** | 20/20 | 10/10 | 30/30 | 382 |
| **9b, thinking off (picked)** | 20/20 | 10/10 | 30/30 | 122 |
| 9b, thinking on | 20/20 | 10/10 | 30/30 | 364 |

A tie goes to thinking off, because it writes less: that decided 9b. Attempts: `results/laptop-practice-qwen3.5-*-runs1.csv`; their seconds are worthless. **Exam size** for 240 answers: 4b about 92,000 tokens written, 9b about 29,000; at the throttled speed 3.7 and 3.0 hours. The normal speed is not measured yet.

**One job:** `scripts/exam_job.sh <practice|exam> <model> <GB free needed> <runs> <think:tag>...` starts its own server and stops it at the end (a background command is stopped after 2 hours; the same line again resumes).

## Exam rules (C4), agreed with the Admiral 2026-12-26, before any sealed question

1. **Freeze: commit `4a85260`** (4b thinking on, 9b thinking off). Agent, prompts and the thinking choice per model are committed first, and that commit goes in the report. After it no agent change. A fault found during the exam is written down, the exam finishes, Johnny decides.
2. **Window.** Request `cpu` too (holder `osrs-website`) when practice has ended. First window 9b, second 4b, one model each. Release `cpu` after each. The two short alaya-granary test parts (M10, M13) go first.
3. **Speed first.** Let the laptop cool a few minutes, then measure on practice questions only; note clock, watts and processor load next to it. About two hours or less for three runs: do all three. Longer: one run of 80, then release `cpu`.
4. **Still slow with cpu and gpu held:** release `cpu`, tell the Admiral the numbers, and run the exam slowly on the `gpu` lease alone. The seconds then do not count: write "speed not measured" and measure later on practice questions.
5. **Pass mark** stays 95% right and a median under 10 seconds. Without a real speed the answer is "not decided", never "pass". If the speed comes from other questions than the exam, say so plainly.
6. **Say in the report:** thinking on or off was chosen from one run of 30 questions, so 30 against 27 is a small difference.
7. **After each window** one message to the Admiral: right answers per question set, median seconds, clock speed, whether `cpu` is released.

## Exam log (C4)

- **Window 1, 9b, 2026-12-26 9:00 AM, cpu and gpu both held:** still slow. 10 practice questions: 10 right, median 33.9 s, 240 answers would take 2.3 h; card 300 of 1560 MHz, 32 W against a 30 W limit, 66 C; processor load median 55%, and at 12 to 25% in the calm moments the card was no faster. So the busy processor is **not** the cause, as first guessed here.
- **What fits the facts:** the card's own counter shows 19 hours 12 minutes of slowdown at 9:11 AM, which is all the time since the laptop restarted on 2026-12-25 at 1:59 PM; Windows logged the power source changing at 2:04 and 2:05 PM. The runs before the restart were fast. Not proven.
- **For Johnny:** unplug the charger, plug it back in, then restart the laptop if that does not help. Then `scripts/measure_speed.sh qwen3.5-precise:9b 0 9b` and `... qwen3.5-precise:4b 1 4b` give the real seconds.
- **9b, thinking off: 234 of 240 right (97.5%), speed not measured, so not decided.** Newest sealed set 56/60 (93.3%), first sealed set 59/60, held-out 89/90, tuned 30/30; runs 76, 80 and 78 of 80. Attempts: `results/laptop-exam-qwen3.5-9b-nothink-runs3.csv`. Ran 9:10 to about 11:25 AM on the `gpu` lease alone, frozen commit `4a85260`.
- **4b, thinking on: 228 of 240 right (exactly 95.0%), speed not measured, so not decided.** Newest sealed set 59/60 (98.3%), first sealed set 59/60, held-out 83/90, tuned 27/30; 76 of 80 in every run. Right tool in all 240. Attempts: `results/laptop-exam-qwen3.5-4b-think-runs3.csv`. Ran 11:26 AM to about 2:35 PM, same frozen commit.
- **4b misses, nothing changed:** right number said, wrong kind of form in 10 (held-out 4 three times: refusal for a margin of 0; held-out 6 three times: percent instead of -81 gp; tuned 2 once: percent; tuned 4: refusal; sealed2 14 and sealed1 14: the time instead of the price); tuned 2 once more with only the percent; held-out 13 asked for volumes until the call limit.
- **9b misses, for Johnny to decide on, nothing changed:** price graph and daily averages mixed up (sealed2 5 twice, sealed2 6); 110 instead of 112 for a 90-day high (sealed2 9); price graph opened for a trade amount (sealed1 10); a tool call Ollama could not read three times in a row (held-out 4).

## Review of pull request 3 (Gemini Neon, 2026-12-26): fixed on this branch

- **Start, end and percent change** use the first and last moment when both sides traded. Before, a one-sided live point moved the price by half the spread: Magic logs 6H said 686 and +0.3%, now 700 and +2.3%.
- **Biggest rise and drop: my call, only neighbours one step apart count** (a live price inside the next step counts too). The other way was to say so in the tool's description, but then a slow change over missing steps still poses as a sudden one. When no neighbours exist the field is left out: Twisted bow 6H now has no biggest drop.
- **Live high and low** keep their own times.
- **Time answers** with a zone other than UTC are graded wrong; UTC, Z, +00:00 and seconds are fine.
- **Price outages** come back from every tool as an error the model can read, and the live price is not fetched for 7D and longer.
- **Command line** prints numbers without "gp" (it cannot tell a price from a count) and never "UTC UTC".
- **Exam answers: none of the 60 graph questions changed.** Recomputed from the raw saved prices by `scripts/make_graph_questions.py`, with the same rules written a second time. Only a `tool_field` line was added to each. The other 40 questions do not use these tools' changed sums.
- **Against the website:** its own chart code (`web/lib/chart.ts`) run on the saved prices gives the same highest, lowest and change for all 144 graphs (24 items, 6 ranges).
- **For Johnny, small:** the website draws a live high and low both at the later of their two times, and a candle can close on a one-sided price. The agent no longer does either, so the last few minutes of a 6H or 1D graph can differ slightly from what it says.
- **Not fixed, seen on the way:** `price_change` (daily averages) also accepts a one-sided first or last day. No day of any item the exam asks it about is one-sided.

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

**Measured 2026-12-26, 4:05 AM, holding the gpu lease:** with the processor at 96% from other sessions' jobs the card is held to 30 of 90 W and 300 of 1560 MHz, and `qwen3.5-precise:4b` writes 9.7 tokens a second. Check `nvidia-smi --query-gpu=enforced.power.limit,clocks.sm --format=csv` while a model writes. The exam's seconds only count with a quiet processor (no `cpu` lease holder). Asked the Admiral for that window, and whether practice may run slowly before it.

**Next step, once the card is free:**
1. Start the benchmark server in the background, on its own port so Johnny's Ollama app on 11434 stays as it is: `OLLAMA_HOST=127.0.0.1:11435 LLAMA_ARG_CACHE_RAM=512 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_KEEP_ALIVE=30m ollama serve`. Look at `tg = ... t/s` in its output before trusting any speed.
2. Practice, C3, one run each: `scripts/run_exam.sh practice qwen3.5-precise:4b 1 4b-think 1`, then the same with `0 4b-nothink`, then both for 9b. Pick thinking on or off per model from these only. Agent changes are allowed here, never after seeing sealed answers.
3. Exam, C4, three runs: `scripts/run_exam.sh exam <model> <0|1> <new tag> 3` (use a new tag: the tuned file name is shared with practice). 80 questions: `tests/eval/graph_sealed_2.yaml` (20, new and unseen by any model), `graph_sealed.yaml` (20), `heldout.yaml` (30), `questions.yaml` (10).
4. A background command stops at 2 hours: run the same line again and it resumes. One model at a time.
5. 9b is 6.6 GB and the desktop already uses 2 to 3 GB of the 8 GB card, so part of it may land in normal memory. Check free memory first and report the split.
6. `uv run python scripts/summarize_results.py results/<name>.csv <jsonl files>`, README table, tick chunks, draft pull request on `claude/graph-reading`, day log. Then stop the server and release the `gpu` lease.

**Say in the report:** held-out 21 and 22 are no longer a clean test, because the tool rule was written after seeing them fail; the new sealed set is the clean one.
