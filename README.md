# osrs-market-agent

A LangChain agent (`create_agent`) running on a local Ollama model (`qwen3:4b`) that answers Old School RuneScape Grand Exchange market questions by calling price tools. It only advises: it never trades or touches the game.

## Flow

```mermaid
flowchart TD
    Q[Question] --> A["Agent: ChatOllama qwen3:4b"]
    A --> T["Tools: find_item, get_latest_price, get_volume,<br/>flip_margin, top_margins, price_change,<br/>price_graph, volume_graph"]
    A --> W[add_to_watchlist]
    W --> H{"Human approval y/n"}
    T --> P["PriceSource: live OSRS Wiki API or saved snapshot"]
    P --> M["Python math: GE tax and margin"]
    M --> R[MarketAnswer]
    H --> R
```

## What it shows

- `create_agent` with nine tools.
- Structured output: `ToolStrategy` with a `MarketAnswer` schema.
- Middleware:
  - `ModelCallLimitMiddleware` (8 agent steps per run).
  - `ToolCallLimitMiddleware` (6 tool calls per run).
  - `HumanInTheLoopMiddleware` with `InMemorySaver`: `add_to_watchlist` pauses for an interrupt and resumes on approve or reject.
  - A custom `StructuredAnswerFallback`: langchain-ollama ignores `tool_choice`, so this middleware retries empty or aborted turns and recovers tool calls the model wrote as text.
    It also parses inline JSON answers, and otherwise re-asks with Ollama `json_schema` constrained output.
- Callback tracing to `traces/*.jsonl` (model text and tool calls per run).
- Three test layers: unit tests with a fake model, tool tests on a fixture, and a known-answer eval on the real model.

## Reading a graph

`price_graph` and `volume_graph` read an item's history over the ranges the Flip Assistant website draws (6H, 1D, 7D, 30D, 90D, 1Y): highest and lowest price and when, change from start to end, the biggest one-step rise and drop, total traded, and the busiest step. The sums are plain Python (`history.py`). `ask(..., graph={"item": "Shark", "range": "7D"})` tells the agent which graph a visitor has open, so "when did it peak?" works. Times are UTC.

## Market math

- Buy at the instant-sell price (low). Sell at the instant-buy price (high).
- Tax is 2% of the sell price, rounded down, capped at 5,000,000 gp per item. It is 0 when the sell price is under 50 gp and for the items on the OSRS Wiki exempt list.
- margin = sell - buy - tax.

- The Old school bond is left out of `top_margins`, and `flip_margin` warns about it: a bond bought on the Exchange cannot be sold on until a 10% fee is paid.

All of this is plain Python (`market.py`), not left to the model.

## Eval

### Qwen3.5 4B and 9B on the laptop, 2026-12-26 (commit 4a85260, current agent code)

480 answers: 80 questions, 3 runs each, per model. **Speed not measured**: the laptop's graphics card was held at about a fifth of its clock (300 of 1560 MHz) the whole time, so no seconds are given. The suggested pass mark is 95% right and a median under 10 seconds, so for both models the result is **not decided**.

| question set | `qwen3.5:4b`, thinking on | `qwen3.5:9b`, thinking off |
|---|---|---|
| 20 newest sealed graph questions | 59/60 | 56/60 |
| 20 first sealed graph questions | 59/60 | 59/60 |
| 30 held-out questions | 83/90 | 89/90 |
| 10 tuned questions | 27/30 | 30/30 |
| all 80 | **228/240 (95.0%)** | **234/240 (97.5%)** |
| tokens written per answer, mean | 364 | 118 |

- The agent, the prompts and the thinking choice were committed before the first sealed question and not changed after it. The newest sealed set ([`graph_sealed_2.yaml`](tests/eval/graph_sealed_2.yaml)) had not been seen by any model; it is the cleanest of the four. Held-out 21 and 22 are no longer a clean test, because a tool rule was written after seeing them fail.
- Thinking on or off was chosen from one practice run of 30 questions per way (4b: 27 off, 30 on; 9b: 30 both ways, so the one that writes less). That is a small sample.
- 4b called the right tool every time. In 10 of its 12 misses the right number is in its sentence, but it filled in the form as another kind of answer (a refusal for a margin of 0, a percent or a time instead of the amount). They count as misses.
- 9b's misses: price graph and daily averages mixed up (3), a wrong 90-day high (1), the price graph opened for a trade amount (1), a tool call Ollama could not read three times in a row (1).
- Both models run with `presence_penalty` 0 instead of Ollama's default of 1.5 for them.
- Every attempt: [4b](results/laptop-exam-qwen3.5-4b-think-runs3.csv), [9b](results/laptop-exam-qwen3.5-9b-nothink-runs3.csv). The `seconds` column is from the slowed card. Practice: `results/laptop-practice-qwen3.5-*.csv`.

```
scripts/exam_job.sh exam qwen3.5-precise:9b 5 3 0:9b-exam
scripts/measure_speed.sh qwen3.5-precise:9b 0 9b
```

### Graph reading, 2026-12-25 (commit 35ca304)

180 answers, 177 correct (98.3%): `qwen3:4b` on a laptop GPU (Quadro RTX 4000 Max-Q), 3 runs per question.

| question set | correct | right tool called | median seconds |
|---|---|---|---|
| 20 sealed graph questions | 60/60 | 60/60 | 21 |
| 10 tuned questions | 30/30 | 30/30 | 52 |
| 30 held-out questions | 87/90 | 88/90 | 59 |

- The sealed graph questions ([`graph_sealed.yaml`](tests/eval/graph_sealed.yaml)) were committed before any model saw them. Their answers come from [`scripts/make_graph_questions.py`](scripts/make_graph_questions.py), which reads the raw prices and shares no code with the agent.
- Two things were changed after the separate practice set ([`graph_practice.yaml`](tests/eval/graph_practice.yaml), 19/20, then 20/20): keep the part of a name in brackets, and an 8192-token context (at Ollama's default of 4096 a long think overflowed).
- The three misses: held-out 21 and 22 (once each) called `price_graph`, which has no history in the older snapshot, and gave up; held-out 24 once answered 30.0 instead of 0.3.
- Held-out question 16 has a new right answer since the bond stopped counting as a flip, so this held-out score and the one below are not for exactly the same 30 answers.
- Every attempt: [`results/graph-reading-local-qwen3-4b-runs3.csv`](results/graph-reading-local-qwen3-4b-runs3.csv).

```
uv run python -m osrs_agent.eval --snapshot graph --questions tests/eval/graph_sealed.yaml --runs 3
```

### Final check and a bigger model, 2026-12-25 (commit 589a16e)

After the 180 answers, `qwen3:8b` took the same 60 questions and got only 30: it leaves out answer fields that do not apply, the form demanded them, and it looped until the call limit. It also sent `item` to `find_item`, whose input was called `name`. Both were faults in this repo and were fixed. Then both models took all 60 questions again, once each:

| question set | `qwen3:4b` | median seconds | `qwen3:8b` | median seconds |
|---|---|---|---|---|
| 20 sealed graph questions | 20/20 | 16 | 17/20 | 12 |
| 10 tuned questions | 10/10 | 42 | 10/10 | 19 |
| 30 held-out questions | 27/30 | 53 | 29/30 | 17 |
| all 60 | 57/60 | | 56/60 | |

- One run each, so a difference of one answer says nothing about which model is better.
- The form fix was made after seeing `qwen3:8b` miss sealed questions, so its 17/20 is not a clean sealed score. `qwen3:4b` answered all 60 sealed attempts correctly before the fix.
- `qwen3:4b` missed held-out 21, 22 and 24, the same three as before. `qwen3:8b` twice repeated the same `volume_graph` call until the limit, once dropped a minus sign, and once gave a price instead of a margin.
- Every attempt: [`final-check-local-qwen3-4b-runs1.csv`](results/final-check-local-qwen3-4b-runs1.csv), [`final-check-local-qwen3-8b-runs1.csv`](results/final-check-local-qwen3-8b-runs1.csv).

### Earlier version, 2026-12-15 (before graph reading)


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

### Held-out eval

The 10 questions above are the ones the prompt was tuned on. [`tests/eval/heldout.yaml`](tests/eval/heldout.yaml) holds 30 new questions (new wording, 25 items), committed with hand-worked answers before the model ever saw them. Nothing in the agent was changed after.

Held-out: 290/300 correct (96.7%), 25 of 30 questions 10/10 (2026-12-15, Colab T4 GPU, 10 runs each, 8.7 hours, median 98 seconds)

| # | question (short) | expected | pass rate | tool ok | wrong answers |
|---|---|---|---|---|---|
| 10 | Magic logs instant sell | 622 | 9/10 | 10/10 | no answer |
| 12 | Abyssal whip instant sell | 624000 | 8/10 | 10/10 | 624, 635404 |
| 19 | single best F2P item, 10,000+ trades an hour | ['Gold bar'] | 8/10 | 10/10 | empty list twice |
| 24 | Toxic blowpipe (empty) ROI percent | 0.3 | 7/10 | 9/10 | 30.0, 12.3, 30.0 |
| 28 | Toxic blowpipe (empty) full buy limit profit | 167400 | 8/10 | 9/10 | no answer twice |

The other 25 questions were 10/10. Every attempt: [`results/heldout-colab-t4-qwen3-4b-runs10.csv`](results/heldout-colab-t4-qwen3-4b-runs10.csv) (the runtime timed out before the per-attempt file was copied, so the failing attempts' model text was lost; the CSV is rebuilt from the printed log). Run it: `uv run python -m osrs_agent.eval --questions tests/eval/heldout.yaml --runs 10`.

The eval runs on the saved snapshot in `tests/fixtures/snapshot` with `qwen3:4b`, temperature 0.6, top_p 0.95, top_k 20 (the Qwen3 model card's recommended sampling), seed 42 for run 1 (run k uses seed 41 + k, so repeat runs sample differently). The graph questions use their own snapshot, `tests/fixtures/graph` (24 items, 2026-12-25). A question passes only if every run got the hand-worked answer. Repeat runs: `uv run python -m osrs_agent.eval --runs 3`.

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
