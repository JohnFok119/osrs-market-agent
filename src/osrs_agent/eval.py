"""Known-answer eval: ask the agent 10 questions with hand-worked answers."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = REPO_ROOT / "tests" / "eval" / "questions.yaml"
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "snapshot"
OUT_PATH = REPO_ROOT / "traces" / "eval-last.md"


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def got_value(entry: dict, answer):
    if answer is None:
        return None
    return getattr(answer, entry["answer_field"], None)


def score(entry: dict, answer) -> bool:
    got = got_value(entry, answer)
    if got is None:
        return False
    field = entry["answer_field"]
    expected = entry["expected"]
    if field == "value_gp":
        return isinstance(got, int) and not isinstance(got, bool) and got == expected
    if field == "value_percent":
        return round(got, 1) == round(expected, 1)
    if field == "items":
        if len(got) != len(expected):
            return False
        return all(str(a).strip().lower() == str(b).strip().lower()
                   for a, b in zip(got, expected))
    return False


def tool_ok(entry: dict, tools_called: list[str]) -> bool:
    return entry["expected_tool"] in tools_called


def tools_from_trace(path: Path) -> list[str]:
    path = Path(path)
    if not path.exists():
        return []
    tools = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("event") == "tool_start" and rec.get("tool"):
            tools.append(rec["tool"])
    return tools


def render(rows: list[dict]) -> str:
    """rows: dicts with id, question, expected, got, passed, tools, tool_ok."""
    lines = ["| # | question | expected | got | pass | tools | tool ok |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        mark = "yes" if r["passed"] else "NO"
        q = str(r["question"]).replace("|", "/")
        tmark = "yes" if r["tool_ok"] else "NO"
        tools = ", ".join(r["tools"])
        lines.append(f"| {r['id']} | {q} | {r['expected']} | {r['got']} | {mark} | {tools} | {tmark} |")
    passed = sum(1 for r in rows if r["passed"])
    lines.append("")
    lines.append(f"Eval: {passed}/{len(rows)}")
    tool_passed = sum(1 for r in rows if r["tool_ok"])
    lines.append(f"Tools: {tool_passed}/{len(rows)}")
    return "\n".join(lines)


def main() -> int:
    from osrs_agent.agent import ask, build_agent, default_model
    from osrs_agent.prices import FixturePriceSource
    from osrs_agent.trace import TraceHandler

    entries = load_questions()
    rows = []
    run = uuid.uuid4().hex[:8]
    for e in entries:
        agent = build_agent(default_model(), FixturePriceSource(FIXTURE_DIR))
        trace = TraceHandler(dir=OUT_PATH.parent / "eval", run_id=f"{run}-q{e['id']}")
        try:
            answer = ask(agent, e["question"], thread_id=str(uuid.uuid4()),
                         callbacks=[trace], decide=lambda _: False)
        except Exception as exc:  # a crash is a failed question, not a crashed eval
            print(f"question {e['id']} raised {exc!r}", file=sys.stderr)
            answer = None
        tools = tools_from_trace(trace.path)
        rows.append({
            "id": e["id"], "question": e["question"], "expected": e["expected"],
            "got": got_value(e, answer), "passed": score(e, answer),
            "tools": tools, "tool_ok": tool_ok(e, tools),
        })
    table = render(rows)
    print(table)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(table + "\n", encoding="utf-8")
    return 0 if all(r["passed"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
