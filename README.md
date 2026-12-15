# osrs-market-agent

A LangChain agent (`create_agent`) running on a local Ollama model (`qwen3:4b`) that answers Old School RuneScape Grand Exchange market questions by calling price tools. It only advises: it never trades or touches the game.

## Flow

```mermaid
flowchart TD
    Q[Question] --> A["Agent: ChatOllama qwen3:4b"]
    A --> T["Tools: find_item, get_latest_price, get_volume,<br/>flip_margin, top_margins, price_change"]
    A --> W[add_to_watchlist]
    W --> H{"Human approval y/n"}
    T --> P["PriceSource: live OSRS Wiki API or saved snapshot"]
    P --> M["Python math: GE tax and margin"]
    M --> R[MarketAnswer]
    H --> R
```

## What it shows

- `create_agent` with seven tools.
- Structured output: `ToolStrategy` with a `MarketAnswer` schema.
- Middleware:
  - `ModelCallLimitMiddleware` (8 agent steps per run).
  - `ToolCallLimitMiddleware` (6 tool calls per run).
  - `HumanInTheLoopMiddleware` with `InMemorySaver`: `add_to_watchlist` pauses for an interrupt and resumes on approve or reject.
  - A custom `StructuredAnswerFallback`: langchain-ollama ignores `tool_choice`, so this middleware retries empty or aborted turns and recovers tool calls the model wrote as text.
    It also parses inline JSON answers, and otherwise re-asks with Ollama `json_schema` constrained output.
- Callback tracing to `traces/*.jsonl` (model text and tool calls per run).
- Three test layers: unit tests with a fake model, tool tests on a fixture, and a known-answer eval on the real model.

## Market math

- Buy at the instant-sell price (low). Sell at the instant-buy price (high).
- Tax is 2% of the sell price, rounded down, capped at 5,000,000 gp per item. It is 0 when the sell price is under 50 gp and for the items on the OSRS Wiki exempt list.
- margin = sell - buy - tax.

All of this is plain Python (`market.py`), not left to the model.

## Eval

Eval: 10/10
Tools: 10/10 (the expected tool was called)
Runs: 30 per question, 300 answers, 300 correct (2026-12-15, Colab T4 GPU, 6.0 hours)

| # | question | expected | pass rate | tool ok | median seconds |
|---|---|---|---|---|---|
| 1 | What is the flip margin of a Runite bar? | -228 | 30/30 | 30/30 | 74 |
| 2 | What is the flip margin of an Old school bond? | 187726 | 30/30 | 30/30 | 73 |
| 3 | What is the flip margin of a Twisted bow? | 2842370 | 30/30 | 30/30 | 74 |
| 4 | What is the flip margin of a Feather? | 1 | 30/30 | 30/30 | 63 |
| 5 | What is the current instant-sell price of a Shark? | 720 | 30/30 | 30/30 | 47 |
| 6 | How many Runite bars were traded in the last hour? | 52574 | 30/30 | 30/30 | 35 |
| 7 | What are the top 3 members items by flip margin, counting only items with at least 100 trades in the last hour? | ['Shark', 'Blood rune', 'Saradomin brew(4)'] | 30/30 | 30/30 | 30 |
| 8 | How much has the price of an Abyssal whip changed over the last 7 days, in percent to one decimal? | -2.5 | 30/30 | 30/30 | 89 |
| 9 | What is the ROI of flipping an Old school bond, in percent to one decimal? | 1.7 | 30/30 | 30/30 | 89 |
| 10 | How much profit would I make flipping a full buy limit of Runite bars? | -2280000 | 30/30 | 30/30 | 95 |

Every attempt, with its seed and time: [`results/colab-t4-qwen3-4b-runs30.csv`](results/colab-t4-qwen3-4b-runs30.csv).

The eval runs on the saved snapshot in `tests/fixtures/snapshot` with `qwen3:4b`, temperature 0.6, top_p 0.95, top_k 20 (the Qwen3 model card's recommended sampling), seed 42 for run 1 (run k uses seed 41 + k, so repeat runs sample differently). A question passes only if every run got the hand-worked answer. Repeat runs: `uv run python -m osrs_agent.eval --runs 3`.

Long soaks: `--results soak.jsonl` saves each attempt as it finishes and skips saved ones on the next start, so a cut-off run resumes. [`notebooks/colab_soak.ipynb`](notebooks/colab_soak.ipynb) runs the soak on a free Colab T4 GPU and saves to Google Drive.

## How to run

Prerequisites: [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com/), and the model:

```
ollama pull qwen3:4b
uv sync
uv run osrs-agent "What is the flip margin of an Old school bond?"
```

By default it reads the saved snapshot. The default snapshot holds 47 items, so any other item answers "not found" unless you set `OSRS_PRICE_SOURCE=live` to use live prices.

```
uv run pytest                      # offline tests
uv run pytest -m live              # needs network and Ollama
uv run python -m osrs_agent.eval   # known-answer eval on the real model
```

## Data credit

Prices come from the [OSRS Wiki Real-time Prices API](https://prices.runescape.wiki), used with a descriptive User-Agent. This project is not affiliated with Jagex.
