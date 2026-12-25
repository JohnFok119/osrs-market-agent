# graph-reading plan: the agent reads the website's price graphs

Goal behind it: an "Ask about this item" box beside the graphs on the Flip Assistant website. This task makes the agent able to read a graph and measures how well it does. Where the model runs on the website is decided later (Johnny, 2026-12-25).

## Chunks

- [x] **graph-reading-C1 Graph tools.** `history.py` (pure sums), tools `price_graph` and `volume_graph` over the website's ranges (6H, 1D, 7D, 30D, 90D, 1Y), answer kind `time`, and a "Graph open" line that tells the agent what the visitor is looking at. Verify: `uv run pytest tests/test_history.py tests/test_graph_tools.py`.
- [x] **graph-reading-C2 Bond fix.** `top_margins` leaves the Old school bond out; `flip_margin` keeps its numbers and adds the 10% fee warning. This changes the right answer of held-out question 16 (the bond was first). Verify: `uv run pytest tests/test_tools.py`.
- [x] **graph-reading-C3 Graph questions.** 20 practice and 20 sealed, on their own snapshot (`tests/fixtures/graph`, 24 items, 2026-12-25). Answers come from `scripts/make_graph_questions.py`, which shares no code with the agent. Sealed set committed before any model run. Verify: `uv run pytest tests/test_graph_questions.py`.
- [x] **graph-reading-C4 Benchmark on `qwen3:4b`.** Practice set first (tuning allowed on it only), then the old 40 and the sealed 20, 3 runs each. Verify: 180 saved attempts in `results/`, table in `README.md`. Done 2026-12-25: 177 of 180, sealed set 60 of 60.
- [x] **graph-reading-C5 If time is left: `qwen3:8b`** on the same 60 questions. Not part of the stop condition. Done 2026-12-25: 30 of 60, then 56 of 60 after fixing our answer form; `qwen3:4b` on the same final code: 57 of 60.

## Autonomy
Answered by Johnny 2026-12-25 ("go").
- scope: `personal\osrs-market-agent`; branch `claude/graph-reading`; never main; the website is not touched
- standing go: commit and push this branch, open a draft pull request, use the local graphics card, download `qwen3:8b`; no merge, no deploy, no spending
- models: this session, crew Sonnet if needed
- stop when: C1 to C4 ticked AND `uv run pytest` passes; low scores are reported, not hidden
- caps: 40 turns per chunk
- ping me for: something only Johnny can decide; done
- milestones: none
- cloud: not for this run

## Open for later (Johnny)
- `qwen3:8b` sometimes repeats the same tool call with the same input until the limit. Handing back "you already have this" on a repeat would stop it.
- Causes 2 of the 3 `qwen3:4b` misses: two tools can answer "how much did it change over 7 days": `price_change` uses whole-day averages, `price_graph` uses the graph's own points, so they can differ a little. On the website the graph's number should win.
- Times are UTC. The website shows the visitor's own time zone, so the site must convert.
