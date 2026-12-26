"""Turn saved eval attempts (JSONL) into a CSV and a short report.

uv run python scripts/summarize_results.py out.csv first.jsonl second.jsonl ...
Each input file is one question set; its file name (without .jsonl) names the set.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

COLUMNS = ["set", "id", "run", "question", "expected", "got", "pass", "tool_ok", "tools",
           "summary", "model", "seed", "seconds", "tokens_in", "tokens_out",
           "error"]


def main(out: str, *files: str) -> None:
    rows = []
    for f in map(Path, files):
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            rows.append({**r, "set": f.stem, "tools": " ".join(r["tools"])})
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    sets = defaultdict(list)
    for r in rows:
        sets[r["set"]].append(r)
    print("| set | answers | correct | right tool | median seconds |\n|---|---|---|---|---|")
    for name, rs in sets.items():
        good = sum(r["pass"] for r in rs)
        print(f"| {name} | {len(rs)} | {good} ({good / len(rs):.1%}) | "
              f"{sum(r['tool_ok'] for r in rs)} | {median(r['seconds'] for r in rs):.0f} |")
    print("\nMisses:")
    for r in rows:
        if not r["pass"]:
            print(f"- {r['set']} {r['id']} run {r['run']}: expected {r['expected']}, "
                  f"got {r['got']}, tools [{r['tools']}], said: {r['summary']}")


if __name__ == "__main__":
    main(*sys.argv[1:])
