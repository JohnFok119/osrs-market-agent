"""Save the snapshot behind the graph questions into tests/fixtures/graph/.

Kept apart from tests/fixtures/snapshot so the first 40 questions keep their own prices.
History is saved in the four steps the website's graphs use, as short rows.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from osrs_agent.prices import BASE_URL, HISTORY_KEYS, HISTORY_URL, USER_AGENT

OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "graph"
STEPS = ("5m", "1h", "6h", "24h")
IDS = [2, 257, 314, 379, 385, 440, 453, 536, 560, 561, 565, 1513, 1515, 2357, 2363, 2434, 4151,
       6685, 11832, 12934, 13190, 13441, 20997, 22324]


def dump(path: Path, obj, **kw) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, **kw), encoding="utf-8")


def main() -> None:
    keep = {str(i) for i in IDS}
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0) as c:
        def get(url, **params):
            r = c.get(url, params=params or None)
            r.raise_for_status()
            return r.json()

        dump(OUT / "mapping.json",
             [m for m in get(f"{BASE_URL}/mapping") if str(m["id"]) in keep], indent=1)
        for i in IDS:
            for step in STEPS:
                data = get(HISTORY_URL, id=i, timestep=step)["data"]
                dump(OUT / "history" / step / f"{i}.json",
                     [[p[k] for k in HISTORY_KEYS] for p in data], separators=(",", ":"))
                time.sleep(0.2)
            dump(OUT / "timeseries" / f"{i}.json",
                 get(f"{BASE_URL}/timeseries", id=i, lookback="1y"), separators=(",", ":"))
        # the live prices come last, so they are never older than the history
        for name in ("1h", "latest"):
            raw = get(f"{BASE_URL}/{name}")
            raw["data"] = {k: v for k, v in raw["data"].items() if k in keep}
            dump(OUT / f"{name}.json", raw, indent=1)
    dump(OUT / "meta.json", {"taken_utc": datetime.now(timezone.utc).isoformat(), "item_ids": IDS},
         indent=1)


if __name__ == "__main__":
    main()
