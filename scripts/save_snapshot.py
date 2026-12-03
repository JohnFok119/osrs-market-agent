"""Save one trimmed price snapshot into tests/fixtures/snapshot/."""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

BASE = "https://prices.runescape.wiki/api/v2/osrs"
UA = "osrs-market-agent-learning-project"
OUT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "snapshot"
IDS = [13190, 20997, 314, 556, 385, 12934, 4151, 536, 1513, 1515, 257, 6685, 12695,
       2434, 1755, 2347, 453, 440, 561, 565, 560, 21326, 892, 13441, 11232, 11832,
       11785, 12924, 383, 2357, 379, 2359, 2361, 7936, 1391, 269, 3000, 29643, 22636,
       952, 1925, 13652, 12817, 22324, 11806, 2, 2363]


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def main() -> None:
    keep = {str(i) for i in IDS}
    with httpx.Client(base_url=BASE, headers={"User-Agent": UA}, timeout=30.0) as c:
        def get(path, **params):
            r = c.get(path, params=params or None)
            r.raise_for_status()
            return r.json()

        mapping = [m for m in get("/mapping") if str(m["id"]) in keep]
        dump(OUT / "mapping.json", mapping)
        for name, path in (("latest", "/latest"), ("1h", "/1h")):
            raw = get(path)
            raw["data"] = {k: v for k, v in raw["data"].items() if k in keep}
            dump(OUT / f"{name}.json", raw)
        for i in IDS:
            dump(OUT / "timeseries" / f"{i}.json", get("/timeseries", id=i, lookback="1y"))
            time.sleep(0.5)
    dump(OUT / "meta.json", {
        "taken_utc": datetime.now(timezone.utc).isoformat(),
        "item_ids": IDS,
    })


if __name__ == "__main__":
    main()
