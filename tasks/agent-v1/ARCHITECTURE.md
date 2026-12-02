# osrs-market-agent: architecture (agent-v1)

A LangChain agent that answers Old School RuneScape Grand Exchange market questions
("what's the flip margin on rune bars?", "top 5 members items by margin with 500+ trades an hour")
by calling tools over OSRS Wiki price data. It only advises: it never trades.

## Stack (checked against PyPI and docs.langchain.com on 2026-11-29)
- Python 3.11, uv `.venv`, pinned: langchain 1.5.2, langgraph 1.2.24, langchain-core 1.8.5, langchain-ollama 1.2.0, httpx, pytest.
- Agent: `create_agent` from `langchain.agents` with a `ChatOllama` model (local, free). Never `create_react_agent`, `AgentExecutor` or `initialize_agent`.
- Model: picked in agent-v1-C1 from tools-capable Ollama models that fit the 8 GB GPU. `temperature=0`.
- The docs show no `create_agent` + `ChatOllama` example: agent-v1-C1 proves the pairing before anything else is built.

## Flow
```
question -> agent (ChatOllama) -> picks tool(s) -> tools read PriceSource -> math in Python -> MarketAnswer
                                         \-> add_to_watchlist: pauses for a human yes/no
```

## Parts
| File | Job |
|---|---|
| `src/osrs_agent/prices.py` | `PriceSource` interface; `LivePriceSource` (httpx, OSRS Wiki API v2) and `FixturePriceSource` (saved snapshot). `OSRS_PRICE_SOURCE=fixture|live`, default fixture in tests. |
| `src/osrs_agent/tools.py` | `find_item`, `get_latest_price`, `get_volume`, `flip_margin`, `top_margins`, `price_change`, `add_to_watchlist`. All math is plain Python, never the model. |
| `src/osrs_agent/agent.py` | builds the agent: system prompt, tools, structured `MarketAnswer` (`response_format`, ToolStrategy), step cap, human approval on `add_to_watchlist`, `InMemorySaver`. |
| `src/osrs_agent/trace.py` | callback that writes every model call and tool call to `traces/<run>.jsonl` (local, gitignored). |
| `src/osrs_agent/cli.py` | `uv run osrs-agent "question"`. |
| `src/osrs_agent/eval.py` | runs the known-answer set; exit 0 only when the pass bar is met. The finish line. |
| `tests/fixtures/snapshot/` | one saved snapshot of `/mapping`, `/latest`, `/1h`, `/timeseries` trimmed to ~50 items. |

## Key decisions
- **Data:** OSRS Wiki Real-time Prices API v2, `prices.runescape.wiki/api/v2/osrs`. Descriptive User-Agent required (`python-requests` default is blocked); ours is generic, no personal contact. Cache `/mapping` for a day.
- **Margin math:** buy at `low`, sell at `high`. tax = min(floor(0.02 x sell), 5,000,000), zero below 50 gp and for the exempt list. net = sell - buy - tax. ROI = net / buy. Source: osrs-flipping research notes, OSRS Wiki "Grand Exchange tax".
- **Why tools do the math:** a small local model is unreliable at arithmetic; tools return exact numbers, the model only chooses tools and phrases the answer, so known-answer tests stay exact.
- **Tests, three layers (LangChain testing docs):** unit tests with a fake model (`GenericFakeChatModel` subclass with `bind_tools` returning self), tool tests on the fixture, and the known-answer eval on the real local model.
- **Guardrails:** step cap, off-topic refusal, never claims to place trades, watchlist writes need approval.
- **Secrets:** none needed (local model, keyless API). `.env` gitignored from the first commit anyway.
