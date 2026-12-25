"""Write the graph question sets with answers worked out from the raw saved prices.

Shares no code with the agent on purpose (no import of osrs_agent): the sums are done a second
way here, so a mistake in history.py cannot hide in the expected answers.
Refuses to write a question whose answer is a tie.
"""
import json
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "tests" / "fixtures" / "graph"
OUT = ROOT / "tests" / "eval"
SPAN = {"6H": ("5m", 6), "1D": ("5m", 24), "7D": ("1h", 168), "30D": ("6h", 720),
        "90D": ("6h", 2160), "1Y": ("24h", 8760)}
NAMES = {m["name"]: m["id"] for m in json.loads((SNAP / "mapping.json").read_text("utf-8"))}
LATEST = json.loads((SNAP / "latest.json").read_text("utf-8"))["data"]
NOW = datetime.fromisoformat(json.loads((SNAP / "meta.json").read_text("utf-8"))["taken_utc"])

# (graph open?, item, range, fact, question)
PRACTICE = [
    (1, "Abyssal whip", "7D", "high", "What was the highest price?"),
    (1, "Shark", "1D", "low", "What's the lowest it went?"),
    (1, "Twisted bow", "30D", "high_when", "When did it peak?"),
    (1, "Runite bar", "7D", "low_when", "When was it cheapest?"),
    (1, "Dragon bones", "90D", "change", "How much did it change from the start to the end of this graph, in percent?"),
    (1, "Ranarr weed", "30D", "drop", "What was the biggest single drop, in percent?"),
    (1, "Magic logs", "7D", "rise_when", "When was the biggest jump up?"),
    (1, "Coal", "7D", "total", "How many were traded in total?"),
    (1, "Blood rune", "30D", "busy_when", "When was it traded the most?"),
    (1, "Prayer potion(4)", "1D", "busy", "How many were traded in the busiest moment?"),
    (0, "Yew logs", "30D", "high", "What was the highest price of Yew logs in the last 30 days?"),
    (0, "Nature rune", "1Y", "low", "What is the lowest price a Nature rune had over the last year?"),
    (0, "Bandos chestplate", "90D", "high_when", "When was the Bandos chestplate at its highest in the last 90 days?"),
    (0, "Old school bond", "1Y", "low_when", "When was the Old school bond at its lowest in the past year?"),
    (0, "Death rune", "1D", "change", "By how many percent did the Death rune move on its 1D graph, from start to end?"),
    (0, "Lobster", "7D", "rise", "What was the biggest single rise of Lobster on the 7D graph, in percent?"),
    (0, "Iron ore", "30D", "drop_when", "When did Iron ore have its biggest drop on the 30D graph?"),
    (0, "Feather", "30D", "total", "How many Feathers were traded over the last 30 days?"),
    (0, "Gold bar", "7D", "busy_when", "When were Gold bars traded the most over the last 7 days?"),
    (0, "Steel cannonball", "90D", "busy", "What was the busiest amount traded in one step for the Steel cannonball on the 90D graph?"),
]
SEALED = [
    (1, "Dragon bones", "30D", "high", "How high did this get?"),
    (1, "Old school bond", "90D", "low", "whats the bottom price here"),
    (1, "Saradomin brew(4)", "7D", "high_when", "What day and time did this hit its top price?"),
    (1, "Abyssal whip", "90D", "low_when", "When could I have bought this for the least?"),
    (1, "Abyssal whip", "30D", "change", "Is this up or down over the graph? Give me the percent."),
    (1, "Magic logs", "30D", "drop", "How bad was the worst sudden fall, as a percent?"),
    (1, "Shark", "30D", "drop_when", "When did it suddenly drop the most?"),
    (1, "Zulrah's scales", "30D", "total", "How many of these changed hands altogether?"),
    (1, "Runite bar", "30D", "busy_when", "At what time did trading spike the most?"),
    (1, "Death rune", "7D", "busy", "What's the most that got traded in a single step on this graph?"),
    (1, "Coal", "90D", "rise", "Biggest sudden climb in percent?"),
    (1, "Anglerfish", "1D", "high", "And the top price today?"),
    (0, "Blood rune", "90D", "high", "Over the past 90 days, what's the most a Blood rune has cost?"),
    (0, "Bandos chestplate", "7D", "low", "How cheap did the Bandos chestplate get this last week?"),
    (0, "Prayer potion(4)", "1Y", "high_when", "Looking back one year, when was Prayer potion(4) the most expensive?"),
    (0, "Ranarr weed", "7D", "low_when", "In the last week, when did Ranarr weed hit its lowest price?"),
    (0, "Nature rune", "7D", "drop", "What's the sharpest one-step fall for the Nature rune on the 7D chart, in percent?"),
    (0, "Yew logs", "7D", "total", "Total number of Yew logs traded in the past 7 days?"),
    (0, "Ghrazi rapier", "90D", "rise_when", "On the 90D chart, when did the Ghrazi rapier make its biggest upward jump?"),
    (0, "Iron ore", "1D", "busy_when", "When was Iron ore trading the busiest in the last 24 hours?"),
]
FIELD = {"high": "value_gp", "low": "value_gp", "total": "value_gp", "busy": "value_gp",
         "change": "value_percent", "rise": "value_percent", "drop": "value_percent"}


def text(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M")


def rows_in_view(item, span):
    step, hours = SPAN[span]
    rows = json.loads((SNAP / "history" / step / f"{NAMES[item]}.json").read_text("utf-8"))
    begin = NOW.timestamp() - hours * 3600
    rows = [r for r in rows if r[0] >= begin]
    if step == "5m":  # the graph ends with the live price when it is newer than the last step
        live, edge = LATEST[str(NAMES[item])], rows[-1][0] + 300
        hi = live["high"] if live["highTime"] > edge else None
        lo = live["low"] if live["lowTime"] > edge else None
        if hi or lo:
            rows.append([max(live["highTime"] if hi else 0, live["lowTime"] if lo else 0),
                         hi, 0, lo, 0])
    return rows


def only(best, others, what):
    assert others.count(best) == 1, f"tie: {what}"
    return best


def tenth(x):
    """Percent to one decimal; refuses values so near a rounding edge that a hair decides."""
    r = round(float(x), 1)
    assert abs(abs(float(x) - r) - 0.05) > 0.002, f"rounding edge {float(x)}"
    return r


def work_out(item, span, fact):
    rows = rows_in_view(item, span)
    name = f"{item} {span} {fact}"
    if fact in ("high", "low", "high_when", "low_when"):
        seen = [(v, r[0]) for r in rows for v in (r[1], r[3]) if v is not None]
        top = (max if fact.startswith("high") else min)(v for v, _ in seen)
        times = [t for v, t in seen if v == top]
        note = f"{len(rows)} points, {fact[:4].strip('_')} = {top} at {text(times[0])}"
        if fact.endswith("when"):
            assert len(set(times)) == 1, f"tie: {name}"
            return text(times[0]), note
        return top, note
    if fact in ("total", "busy", "busy_when"):
        sums = [r[2] + r[4] for r in rows]
        if fact == "total":
            return sum(sums), f"high amounts {sum(r[2] for r in rows)} + low amounts {sum(r[4] for r in rows)}"
        big = only(max(sums), sums, name)
        r = rows[sums.index(big)]
        note = f"busiest step {text(r[0])}: {r[2]} + {r[4]} = {big}"
        return (text(r[0]) if fact == "busy_when" else big), note
    if fact == "change":
        def mid(r):
            sides = [v for v in (r[1], r[3]) if v is not None]
            return Fraction(sum(sides), len(sides))
        a, b = mid(rows[0]), mid(rows[-1])
        return tenth((b - a) / a * 100), f"middle {float(a)} -> {float(b)}: {float((b - a) / a * 100):.3f}%"
    two = [r for r in rows if r[1] is not None and r[3] is not None]
    moves = [(Fraction(b[1] + b[3], a[1] + a[3]) - 1) * 100 for a, b in zip(two, two[1:])]
    best = only((max if fact.startswith("rise") else min)(moves), moves, name)
    a, b = two[moves.index(best)], two[moves.index(best) + 1]
    note = f"{text(b[0])}: middle {(a[1] + a[3]) / 2} -> {(b[1] + b[3]) / 2} = {float(best):.3f}%"
    return (text(b[0]) if fact.endswith("when") else tenth(best)), note


def write(path, intro, specs):
    lines = [f"# {line}" for line in intro]
    problems = []
    for i, (is_open, item, span, fact, question) in enumerate(specs, 1):
        try:
            value, note = work_out(item, span, fact)
        except AssertionError as exc:
            problems.append(f"{path.name} {i}: {exc}")
            continue
        volume = fact in ("total", "busy", "busy_when")
        lines += [f"- id: {i}", f"  question: {json.dumps(question)}"]
        if is_open:
            lines.append(f"  graph: {{item: {json.dumps(item)}, range: {span}}}")
        lines += [f"  expected_tool: {'volume_graph' if volume else 'price_graph'}",
                  f"  expected: {json.dumps(value)}",
                  f"  answer_field: {FIELD.get(fact, 'value_time')}",
                  f"  arithmetic: {json.dumps(f'{item} {span}: {note}')}"]
    if problems:
        raise SystemExit("\n".join(problems))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path.name, len(specs))


COMMON = ["Prices: tests/fixtures/graph (run the eval with --snapshot graph). Times are UTC.",
          "Answers: scripts/make_graph_questions.py, which reads the raw prices itself."]
write(OUT / "graph_practice.yaml",
      ["Graph questions, practice set: the agent may be tuned on these.", *COMMON], PRACTICE)
write(OUT / "graph_sealed.yaml",
      ["Graph questions, sealed set: committed before any model saw them.",
       "Rule: nothing in the agent is changed to make these pass.", *COMMON], SEALED)
