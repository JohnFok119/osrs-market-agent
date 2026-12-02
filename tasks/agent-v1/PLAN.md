# agent-v1 plan: OSRS market analyst agent (LangChain)

Design: `ARCHITECTURE.md`. Findings and decisions: `private\projects\osrs-market-agent\`.
Approved by Johnny 2026-11-30 (pass bar 10 of 10, night runs yes). Johnny moved the start to now (2026-12-01), before the usage reset.
**Finish line:** `uv run pytest` is green AND `uv run python -m osrs_agent.eval` exits 0 (10 of 10 known answers on the local model).

## Chunks

- [x] **agent-v1-C1 Scaffold + model pick.**
  - `uv init --package`, Python 3.11, pinned: langchain==1.5.2, langgraph==1.2.24, langchain-core==1.8.5, langchain-ollama==1.2.0, httpx, pytest. `.gitignore`: `.env`, `.venv/`, `traces/`, `watchlist.json`.
  - pytest markers `live` and `eval` registered in `pyproject.toml`; plain `uv run pytest` skips both unless asked (`-m live`, `-m eval`).
  - `tests/test_smoke.py -m live`: `create_agent` + `ChatOllama(temperature=0)` + one dummy tool `add(a, b)`; 3 questions, the tool must be called with the right numbers.
  - Candidates: installed `qwen2.5-coder:7b` plus up to two tools-capable models under 6 GB from ollama.com/search?c=tools. Keep the one that passes most; tie goes to the smaller. Record the pick in `src/osrs_agent/config.py` (`MODEL = ...`) and in decisions.
  - verify: `uv run pytest tests/test_smoke.py -m live` passes and `ollama show <model>` lists `tools`.
- [x] **agent-v1-C2 Price data + snapshot.**
  - `prices.py`: `PriceSource` protocol with `mapping()`, `latest()`, `one_hour()`, `timeseries(item_id, lookback)`. `LivePriceSource` (httpx, base `https://prices.runescape.wiki/api/v2/osrs`, User-Agent `osrs-market-agent-learning-project`, `/mapping` cached a day). `FixturePriceSource(dir)`.
  - `scripts/save_snapshot.py`: saves one snapshot, trimmed to the ~50 items the tests and eval use, into `tests/fixtures/snapshot/` with a `meta.json` (UTC time taken).
  - Must include: a normal item, a tax-exempt item, an item over 250M gp (tax cap), an item under 50 gp, members and free items, items with a null `high` or `low`.
  - verify: `uv run pytest tests/test_prices.py` (offline; one optional `-m live` test hits the real API once).
- [x] **agent-v1-C3 Tools + market math.**
  - `market.py` (pure functions): `ge_tax(sell, item_name)`, `flip_margin(buy, sell, name)`, `roi(...)`; exempt list in `market.py` with its OSRS Wiki source in a comment.
  - `tools.py`: `find_item(name)` (case-insensitive, closest match, returns id or "not found" with 3 suggestions), `get_latest_price`, `get_volume` (from `/1h` `highPriceVolume`/`lowPriceVolume`), `flip_margin`, `top_margins(n, members, min_volume)`, `price_change(item, lookback)`, `add_to_watchlist(item)`.
  - Tests use numbers worked out by hand from the snapshot, written into the test file with the arithmetic shown in a comment, never computed by the code under test.
  - verify: `uv run pytest tests/test_tools.py tests/test_market.py`.
- [x] **agent-v1-C4 Agent + structured answers + CLI.**
  - `agent.py`: `build_agent(model, source)` using `create_agent(model, tools, system_prompt, response_format=ToolStrategy(MarketAnswer))`. `MarketAnswer`: `kind` (number, list, refusal), `value_gp` (int or null), `items` (list of names), `summary` (one sentence).
  - `cli.py` + `[project.scripts] osrs-agent`: `uv run osrs-agent "question"` prints the summary and the exact value.
  - Fake-model tests: a `GenericFakeChatModel` subclass with `bind_tools` returning self, scripted tool call then answer; assert the tool ran and the structured answer carries the tool's number.
  - verify: `uv run pytest -m "not live and not eval"`.
- [x] **agent-v1-C5 Guardrails + approval + tracing.**
  - From `langchain.agents.middleware` (docs check 2026-11-30): `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")` and `HumanInTheLoopMiddleware(interrupt_on={"add_to_watchlist": {"allowed_decisions": ["approve", "reject"]}})`, with `checkpointer=InMemorySaver()` and a `thread_id` in every call's config.
  - Pause and resume: invoke with `version="v2"`, read `result.interrupts`; resume with `Command(resume={"decisions": [{"type": "approve"}]})` or `{"type": "reject", "message": ...}` (`from langgraph.types import Command`). The CLI asks "Add <item> to watchlist? y/n".
  - System prompt rules: market questions only, never claims to buy or sell, says "not found" instead of guessing an item.
  - `trace.py`: `BaseCallbackHandler` subclass (`langchain_core.callbacks.base`) with `on_chat_model_start`, `on_llm_end`, `on_tool_start`, `on_tool_end`, writing to `traces/<run-id>.jsonl`; passed as `config={"callbacks": [handler]}`. The docs do not show callbacks on `create_agent`, so the first trace test proves it before anything relies on it.
  - Tests (fake model): approve path writes `watchlist.json`; reject path does not; cap hit ends the run cleanly; trace file has one line per tool call.
  - verify: `uv run pytest tests/test_guardrails.py tests/test_trace.py`.
- [x] **agent-v1-C6 Known-answer eval.**
  - `tests/eval/questions.yaml`: 10 questions, each with `expected` (int or ordered list) and the hand arithmetic. Question shapes:
    1. flip margin of a normal item
    2. flip margin of a tax-exempt item
    3. flip margin of an item over 250M gp (tax cap)
    4. flip margin of an item under 50 gp (no tax)
    5. current instant-sell price of an item
    6. last-hour trade volume of an item
    7. top 3 members items by margin with at least N trades an hour (ordered list)
    8. 7-day price change of an item, percent to one decimal
    9. ROI of an item, percent to one decimal
    10. profit from flipping a full buy limit of an item (two tools: margin x limit)
  - `osrs_agent/eval.py`: runs each question on the fixture source and the C1 model; prints a table (question, expected, got, pass); exit 0 only at 10 of 10. Off-topic and "buy it for me" refusals are checked in C5, not here.
  - verify: `uv run python -m osrs_agent.eval` exits 0.
- [x] **agent-v1-C7 README for the resume.**
  - What it does, flow diagram (mermaid), the 10-question score table pasted from the last eval run, how to run, data credit to the OSRS Wiki Real-time Prices API.
  - verify: `uv run pytest` green and `README.md` contains the line `Eval: 10/10`.

## Heavy work (GPU)
Every `-m live` test, `ollama pull` and eval run uses the GPU: request first with `node C:\Users\johnn\personal\fleet\lease.mjs request gpu --holder <ship> --what "<run>" --peak "<VRAM, length>"`, then `ollama stop <model>` and `lease.mjs release gpu --holder <ship>` right after. The lease hook does not catch `uv run pytest -m live`, so this is on the ship.

## Autonomy
Answered by Johnny 2026-11-30.
- scope: `personal\osrs-market-agent`; branch `claude/agent-v1`; never main
- standing go: commit on `claude/agent-v1`, push that branch, open a draft PR; no merge, no deploy
- models: First Mate Opus 5.5, crew Sonnet; Fable never
- stop when: agent-v1-C1 to C7 ticked AND `uv run pytest` passes AND `uv run python -m osrs_agent.eval` exits 0
- caps: 40 turns per chunk; lookout burn limit applies
- ping me for: C1 fails on every candidate model; an eval answer that disagrees with the hand arithmetic; done
- milestones: none
- cloud: not for this run (needs the local GPU and Ollama)
- earliest sail: now (Johnny, 2026-12-01; was after the 2026-12-02 usage reset)

## Before the first sail (First Mate, with Johnny's go where marked)
- [x] `git init`, commit the plan files on `main`; create the **public** GitHub repo `osrs-market-agent` (Johnny chose public 2026-11-30) and push `main` (needs the session's push go).
- [x] Branch protection on `main`: `gh api repos/<owner>/osrs-market-agent/branches/main/protection` returns 200.
- [x] Add the repo to `fleet\own-projects.json` so the push guard knows it.
- [ ] Launch through `fleet\sail.ps1` so `FLEET_SHIP` is set.

## After the finish line (Johnny, 2026-12-02)
- [ ] PR #1 code review by a crew reviewer; fix what it finds.
- [ ] qwen3 sampling per the Qwen3 card (temp 0.6, top_p 0.95, top_k 20, seed 42): decisions 2026-12-02.
- [ ] Repeated-run eval (`--runs N`, per-question pass rate); re-run eval under a GPU lease, update README table.
