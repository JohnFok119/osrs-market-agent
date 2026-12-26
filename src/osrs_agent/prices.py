"""Price data sources: live OSRS Wiki API or a saved fixture snapshot.

Timeseries points are daily (timestep 86400) from /timeseries?lookback=1y.
History points come from the v1 API in the four steps the website's graphs use (whole-gp prices).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Protocol

import httpx

BASE_URL = "https://prices.runescape.wiki/api/v2/osrs"
HISTORY_URL = "https://prices.runescape.wiki/api/v1/osrs/timeseries"
USER_AGENT = "osrs-market-agent-learning-project"
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "snapshot"
GRAPH_FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "graph"
MAPPING_TTL_S = 24 * 3600
HISTORY_KEYS = ("timestamp", "avgHighPrice", "highPriceVolume", "avgLowPrice", "lowPriceVolume")


class PricesUnavailable(Exception):
    """The live prices could not be fetched, or came back in a shape we cannot read."""


class PriceSource(Protocol):
    def mapping(self) -> list[dict]: ...
    def latest(self) -> dict[int, dict]: ...
    def one_hour(self) -> dict[int, dict]: ...
    def timeseries(self, item_id: int, lookback_days: int) -> list[dict]: ...
    def history(self, item_id: int, step: str) -> list[dict]: ...
    def now(self) -> float: ...


def _data(payload, kind: type):
    """The "data" part of a live reply, checked, so a bad reply cannot fail later inside a tool."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, kind):
        raise PricesUnavailable("reply without usable data")
    if kind is list and not all(
            isinstance(p, dict) and isinstance(p.get("timestamp"), (int, float)) for p in data):
        raise PricesUnavailable("price point without a time")
    return data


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
        try:
            r = self.client.get(path, params=params or None)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as exc:  # ValueError: not JSON
            raise PricesUnavailable(str(exc)) from exc

    def mapping(self) -> list[dict]:
        cache = self.cache_dir / "mapping.json"
        try:
            if time.time() - cache.stat().st_mtime < MAPPING_TTL_S:
                return json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # missing or corrupt cache: refetch
            pass
        data = self._get("/mapping")
        if not isinstance(data, list) or not data:
            raise PricesUnavailable("reply without an item list")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(f"mapping.json.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, cache)
        return data

    def latest(self) -> dict[int, dict]:
        return _int_keys({"data": _data(self._get("/latest"), dict)})

    def one_hour(self) -> dict[int, dict]:
        return _int_keys({"data": _data(self._get("/1h"), dict)})

    def timeseries(self, item_id: int, lookback_days: int) -> list[dict]:
        data = _data(self._get("/timeseries", id=item_id, lookback="1y"), list)
        return _trim_series({"data": data}, lookback_days)

    def history(self, item_id: int, step: str) -> list[dict]:
        return _data(self._get(HISTORY_URL, id=item_id, timestep=step), list)

    def now(self) -> float:
        return time.time()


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

    def history(self, item_id: int, step: str) -> list[dict]:
        """Saved as short rows in HISTORY_KEYS order. [] when this snapshot has none."""
        if not (self.dir / "history" / step / f"{item_id}.json").exists():
            return []
        return [dict(zip(HISTORY_KEYS, row))
                for row in self._read("history", step, f"{item_id}.json")]

    def now(self) -> float:
        return datetime.fromisoformat(self._read("meta.json")["taken_utc"]).timestamp()


def get_source() -> PriceSource:
    kind = os.environ.get("OSRS_PRICE_SOURCE", "fixture").lower()
    if kind == "live":
        return LivePriceSource()
    return FixturePriceSource(FIXTURE_DIR)
