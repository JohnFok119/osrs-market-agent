"""Known-answer eval: ask the agent 10 questions with hand-worked answers."""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

import yaml

from osrs_agent.prices import FIXTURE_DIR

REPO_ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = REPO_ROOT / "tests" / "eval" / "questions.yaml"
OUT_PATH = REPO_ROOT / "traces" / "eval-last.md"


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


KIND_FOR_FIELD = {"value_gp": "number", "value_percent": "percent", "items": "list"}


def got_value(entry: dict, answer):
    if answer is None:
        return None
    return getattr(answer, entry["answer_field"], None)


def score(entry: dict, answer) -> bool:
    got = got_value(entry, answer)
    if got is None:
        return False
    field = entry["answer_field"]
    if getattr(answer, "kind", None) != KIND_FOR_FIELD.get(field):
        return False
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


def parse_only(text: str | None) -> set[int] | None:
    """'3,8' -> {3, 8}; None or empty -> None (all questions)."""
    if not text:
        return None
    return {int(part) for part in text.split(",") if part.strip()}


def render(rows: list[dict]) -> str:
    """rows: dicts with id, question, expected, got (last run), passes, tool_passes, runs."""
    lines = ["| # | question | expected | last got | pass rate | tools ok |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        q = str(r["question"]).replace("|", "/")
        n = r["runs"]
        lines.append(f"| {r['id']} | {q} | {r['expected']} | {r['got']} "
                     f"| {r['passes']}/{n} | {r['tool_passes']}/{n} |")
    passed = sum(1 for r in rows if r["passes"] == r["runs"])
    tool_passed = sum(1 for r in rows if r["tool_passes"] == r["runs"])
    runs = max((r["runs"] for r in rows), default=0)
    lines.append("")
    lines.append(f"Eval: {passed}/{len(rows)}")
    lines.append(f"Tools: {tool_passed}/{len(rows)}")
    lines.append(f"Runs: {runs}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m osrs_agent.eval")
    parser.add_argument("--runs", type=int, default=1, help="times to ask each question")
    parser.add_argument("--only", default=None, help="comma-separated question ids, e.g. 3,8")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    try:
        only = parse_only(args.only)
    except ValueError:
        parser.error("--only must be comma-separated integers, e.g. 3,8")

    from osrs_agent.agent import ask, build_agent, default_model
    from osrs_agent.prices import FixturePriceSource
    from osrs_agent.trace import TraceHandler

    entries = [e for e in load_questions() if only is None or e["id"] in only]
    if not entries:
        parser.error("--only matched no questions")
    rows = []
    run = uuid.uuid4().hex[:8]
    for e in entries:
        passes = tool_passes = 0
        last_got = None
        for k in range(1, args.runs + 1):
            agent = build_agent(default_model(), FixturePriceSource(FIXTURE_DIR))
            trace = TraceHandler(dir=OUT_PATH.parent / "eval", run_id=f"{run}-q{e['id']}-r{k}")
            try:
                answer = ask(agent, e["question"], thread_id=str(uuid.uuid4()),
                             callbacks=[trace], decide=lambda _: False)
            except Exception as exc:  # a crash is a failed attempt, not a crashed eval
                print(f"question {e['id']} run {k} raised {exc!r}", file=sys.stderr)
                answer = None
            tools = tools_from_trace(trace.path)
            passes += score(e, answer)
            tool_passes += tool_ok(e, tools)
            last_got = got_value(e, answer)
        rows.append({
            "id": e["id"], "question": e["question"], "expected": e["expected"],
            "got": last_got, "passes": passes, "tool_passes": tool_passes,
            "runs": args.runs,
        })
    table = render(rows)
    print(table)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(table + "\n", encoding="utf-8")
    return 0 if all(r["passes"] == r["runs"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
