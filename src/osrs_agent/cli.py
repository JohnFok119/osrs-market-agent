"""Command line entry: osrs-agent "question"."""
from __future__ import annotations

import sys
import uuid

from osrs_agent.agent import ask, build_agent, default_model
from osrs_agent.prices import get_source
from osrs_agent.trace import TraceHandler


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print('usage: osrs-agent "question"')
        return 2
    agent = build_agent(default_model(), get_source())
    answer = ask(
        agent, " ".join(args), thread_id=uuid.uuid4().hex, callbacks=[TraceHandler()],
        decide=lambda req: input(f"Add {req['args'].get('item')} to watchlist? y/n ") == "y",
    )
    if answer is None:
        print("No answer (the run stopped before a final answer).")
        return 0
    print(answer.summary)
    if answer.kind == "number" and answer.value_gp is not None:
        print(f"{answer.value_gp:,} gp")
    elif answer.kind == "percent" and answer.value_percent is not None:
        print(f"{answer.value_percent}%")
    elif answer.kind == "time":
        print(f"{answer.value_time} UTC")
    elif answer.kind == "list":
        print(", ".join(answer.items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
