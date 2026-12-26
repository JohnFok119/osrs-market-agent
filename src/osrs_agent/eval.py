"""Known-answer eval: ask the agent 10 questions with hand-worked answers."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import httpx
import yaml

from osrs_agent.prices import FIXTURE_DIR, GRAPH_FIXTURE_DIR

REPO_ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = REPO_ROOT / "tests" / "eval" / "questions.yaml"
HELDOUT = REPO_ROOT / "tests" / "eval" / "heldout.yaml"
SNAPSHOTS = {"market": FIXTURE_DIR, "graph": GRAPH_FIXTURE_DIR}
OUT_PATH = REPO_ROOT / "traces" / "eval-last.md"


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


KIND_FOR_FIELD = {"value_gp": "number", "value_percent": "percent", "items": "list",
                  "value_time": "time"}


# "2026-12-18 13:00", with T, seconds or a UTC mark allowed; any other time zone is a wrong answer
UTC_TIME = re.compile(r"(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)(?::\d\d(?:\.\d+)?)?"
                      r"\s*\(?(?:UTC|GMT|Z|[+-]00:?00)?\)?", re.IGNORECASE)


def utc_minute(text) -> str | None:
    m = UTC_TIME.fullmatch(str(text).strip())
    return f"{m[1]} {m[2]}" if m else None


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
    if field == "value_time":  # to the minute
        return utc_minute(got) == expected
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


def tokens_from_trace(path: Path) -> tuple[int, int]:
    """Tokens read and written over every model call of one attempt (what a rented model bills)."""
    path = Path(path)
    if not path.exists():
        return 0, 0
    calls = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    calls = [c for c in calls if c.get("event") == "llm_end"]
    return (sum(c.get("tokens_in") or 0 for c in calls),
            sum(c.get("tokens_out") or 0 for c in calls))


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


def load_records(path: Path | None) -> list[dict]:
    """Attempts saved by an earlier, possibly cut-off run. A torn last line is skipped."""
    if path is None or not Path(path).exists():
        return []
    records = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def append_record(path: Path | None, record: dict) -> None:
    """One JSON line per attempt, flushed to disk at once so a disconnect loses at most one."""
    if path is None:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
        f.flush()
        os.fsync(f.fileno())


def matching(entry: dict, records: list[dict], runs: int) -> dict[int, dict]:
    """run number -> record, for this entry; records for an edited question are ignored."""
    out = {}
    for r in records:
        if (r.get("id") == entry["id"] and r.get("question") == entry["question"]
                and r.get("expected") == entry["expected"] and 1 <= r.get("run", 0) <= runs):
            out[r["run"]] = r
    return out


def summarize(entry: dict, done: dict[int, dict]) -> dict:
    last = done[max(done)] if done else {}
    return {
        "id": entry["id"], "question": entry["question"], "expected": entry["expected"],
        "got": last.get("got"),
        "passes": sum(1 for r in done.values() if r["pass"]),
        "tool_passes": sum(1 for r in done.values() if r["tool_ok"]),
        "runs": len(done),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m osrs_agent.eval")
    parser.add_argument("--runs", type=int, default=1, help="times to ask each question")
    parser.add_argument("--only", default=None, help="comma-separated question ids, e.g. 3,8")
    parser.add_argument("--questions", type=Path, default=QUESTIONS,
                        help="question file, e.g. tests/eval/heldout.yaml")
    parser.add_argument("--snapshot", choices=sorted(SNAPSHOTS), default="market",
                        help="saved prices the answers were worked out from; the graph "
                        "questions need graph")
    parser.add_argument("--results", type=Path, default=None,
                        help="JSONL file: each attempt is appended as it finishes, and attempts "
                        "already in it are skipped, so a cut-off run resumes")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    try:
        only = parse_only(args.only)
    except ValueError:
        parser.error("--only must be comma-separated integers, e.g. 3,8")

    from osrs_agent import config
    from osrs_agent.agent import ask, build_agent, default_model
    from osrs_agent.prices import FixturePriceSource
    from osrs_agent.trace import TraceHandler

    entries = [e for e in load_questions(args.questions) if only is None or e["id"] in only]
    if not entries:
        parser.error("--only matched no questions")
    records = load_records(args.results)
    model_name = os.environ.get("OSRS_MODEL", config.MODEL)
    run = uuid.uuid4().hex[:8]
    rows = []
    # Run k samples with seed SEED + k - 1: run 1 matches a plain single run, and the
    # other runs differ (one fixed seed would give the same answer every time).
    for k in range(1, args.runs + 1):
        for e in entries:
            if k in matching(e, records, args.runs):
                continue
            agent = build_agent(default_model(seed=config.SEED + k - 1),
                                FixturePriceSource(SNAPSHOTS[args.snapshot]))
            trace = TraceHandler(dir=OUT_PATH.parent / "eval", run_id=f"{run}-q{e['id']}-r{k}")
            started = time.monotonic()
            error = None
            try:
                answer = ask(agent, e["question"], thread_id=str(uuid.uuid4()),
                             callbacks=[trace], decide=lambda _: False,
                             graph=e.get("graph"))
            except (httpx.TransportError, ConnectionError) as exc:
                # The model server is gone, so this is not an answer. Saving it would score every
                # remaining question as wrong and a resume would skip them all. Prices come from
                # files here, so the only connection is the one to the model.
                print(f"question {e['id']} run {k}: lost the model server ({exc!r}); stopped, "
                      "start again to resume", file=sys.stderr)
                return 2
            except Exception as exc:  # a crash is a failed attempt, not a crashed eval
                error = repr(exc)
                print(f"question {e['id']} run {k} raised {exc!r}", file=sys.stderr)
                answer = None
            tools = tools_from_trace(trace.path)
            tokens_in, tokens_out = tokens_from_trace(trace.path)
            record = {
                "id": e["id"], "run": k, "question": e["question"], "expected": e["expected"],
                "got": got_value(e, answer), "pass": score(e, answer),
                "tool_ok": tool_ok(e, tools), "tools": tools,
                "summary": getattr(answer, "summary", None), "model": model_name,
                "seed": config.SEED + k - 1, "seconds": round(time.monotonic() - started, 1),
                "tokens_in": tokens_in, "tokens_out": tokens_out, "error": error,
            }
            records.append(record)
            append_record(args.results, record)
            print(f"run {k}/{args.runs} q{e['id']}: {'pass' if record['pass'] else 'FAIL'} "
                  f"(got {record['got']!r}, {record['seconds']}s)", flush=True)
    for e in entries:
        rows.append(summarize(e, matching(e, records, args.runs)))
    table = render(rows)
    print(table)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(table + "\n", encoding="utf-8")
    return 0 if all(r["runs"] == args.runs and r["passes"] == r["runs"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
