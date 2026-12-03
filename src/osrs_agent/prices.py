"""Price data sources: live OSRS Wiki API or a saved fixture snapshot.

Timeseries points are daily (timestep 86400) from /timeseries?lookback=1y.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Protocol

import httpx

BASE_URL = "https://prices.runescape.wiki/api/v2/osrs"
USER_AGENT = "osrs-market-agent-learning-project"
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "snapshot"
MAPPING_TTL_S = 24 * 3600


class PriceSource(Protocol):
    def mapping(self) -> list[dict]: ...
    def latest(self) -> dict[int, dict]: ...
    def one_hour(self) -> dict[int, dict]: ...
    def timeseries(self, item_id: int, lookback_days: int) -> list[dict]: ...


def _int_keys(payload: dict) -> dict[int, dict]:
    return {int(k): v for k, v in payload["data"].items()}


def _trim_series(payload: dict, lookback_days: int) -> list[dict]:
    pts = sorted(payload["data"], key=lambda p: p["timestamp"])
    return pts[-(lookback_days + 1):]


class LivePriceSource:
    def __init__(self, cache_dir: Path | None = None):
        self.cache_dir = cache_dir if cache_dir is not None else REPO_ROOT / ".cache"
        self.client = httpx.Client(
            base_url=BASE_URL, headers={"User-Agent": USER_AGENT}, timeout=30.0
        )

    def _get(self, path: str, **params) -> dict | list:
        r = self.client.get(path, params=params or None)
        r.raise_for_status()
        return r.json()

    def mapping(self) -> list[dict]:
        cache = self.cache_dir / "mapping.json"
        try:
            if time.time() - cache.stat().st_mtime < MAPPING_TTL_S:
                return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # missing or corrupt cache: refetch
            pass
        data = self._get("/mapping")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(f"mapping.json.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, cache)
        return data

    def latest(self) -> dict[int, dict]:
        return _int_keys(self._get("/latest"))

    def one_hour(self) -> dict[int, dict]:
        return _int_keys(self._get("/1h"))

    def timeseries(self, item_id: int, lookback_days: int) -> list[dict]:
        return _trim_series(
            self._get("/timeseries", id=item_id, lookback="1y"), lookback_days
        )


class FixturePriceSource:
    def __init__(self, dir: Path):
        self.dir = Path(dir)

    def _read(self, *parts: str):
        return json.loads(self.dir.joinpath(*parts).read_text(encoding="utf-8"))

    def mapping(self) -> list[dict]:
        return self._read("mapping.json")

    def latest(self) -> dict[int, dict]:
        return _int_keys(self._read("latest.json"))

    def one_hour(self) -> dict[int, dict]:
        return _int_keys(self._read("1h.json"))

    def timeseries(self, item_id: int, lookback_days: int) -> list[dict]:
        return _trim_series(self._read("timeseries", f"{item_id}.json"), lookback_days)


def get_source() -> PriceSource:
    kind = os.environ.get("OSRS_PRICE_SOURCE", "fixture").lower()
    if kind == "live":
        return LivePriceSource()
    return FixturePriceSource(FIXTURE_DIR)
