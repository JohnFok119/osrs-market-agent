"""LangChain tools the agent can call, closed over a PriceSource."""
from __future__ import annotations

import difflib
import json
from pathlib import Path

from langchain_core.tools import BaseTool, tool

from osrs_agent import market
from osrs_agent.prices import PriceSource


def make_tools(source: PriceSource, watchlist_path: Path | None = None) -> list[BaseTool]:
    wl_path = Path(watchlist_path) if watchlist_path is not None else Path("watchlist.json")

    def resolve(name: str) -> dict | None:
        wanted = name.strip().lower()
        for m in source.mapping():
            if m["name"].lower() == wanted:
                return m
        # plural fallback: "Runite bars" -> "Runite bar" (still an exact name match, not a guess)
        if wanted.endswith("s"):
            for m in source.mapping():
                if m["name"].lower() == wanted[:-1]:
                    return m
        return None

    def not_found(name: str) -> dict:
        names = [m["name"] for m in source.mapping()]
        by_lower = {n.lower(): n for n in names}
        close = difflib.get_close_matches(name.strip().lower(), list(by_lower), n=3, cutoff=0.0)
        return {"error": "not found", "suggestions": [by_lower[c] for c in close]}

    @tool
    def find_item(name: str) -> dict:
        """Look up an item by its exact name (any letter case). Returns its id, name,
        members flag and Grand Exchange buy limit. If not found, returns 3 suggested names."""
        m = resolve(name)
        if m is None:
            return not_found(name)
        return {"id": m["id"], "name": m["name"], "members": m["members"], "limit": m.get("limit")}

    @tool
    def get_latest_price(item: str) -> dict:
        """Get the latest instant-buy and instant-sell price of an item in gp.
        instant_buy_price is what a buyer pays right now (the latest 'high');
        instant_sell_price is what a seller gets right now (the latest 'low')."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        p = source.latest().get(m["id"], {})
        return {
            "item": m["name"],
            "instant_buy_price": p.get("high"),
            "instant_sell_price": p.get("low"),
        }

    @tool
    def get_volume(item: str) -> dict:
        """Get how many of an item were traded in the last hour (buys plus sells)."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        h = source.one_hour().get(m["id"]) or {}
        vol = (h.get("highPriceVolume") or 0) + (h.get("lowPriceVolume") or 0)
        return {"item": m["name"], "last_hour_volume": vol}

    @tool
    def flip_margin(item: str) -> dict:
        """Work out the profit of flipping one item: buy at the latest instant-sell price
        (low), sell at the latest instant-buy price (high), minus the 2% Grand Exchange tax.
        Returns buy, sell, tax, margin, roi_percent, buy_limit and profit_per_limit
        (margin times the 4-hour buy limit)."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        p = source.latest().get(m["id"], {})
        buy, sell = p.get("low"), p.get("high")
        if buy is None or sell is None:
            return {"error": "no recent price"}
        fm = market.flip_margin(buy, sell, m["name"])
        limit = m.get("limit")
        return {
            "item": m["name"],
            **fm,
            "roi_percent": market.roi(buy, sell, m["name"]),
            "buy_limit": limit,
            "profit_per_limit": fm["margin"] * limit if limit else None,
        }

    @tool
    def top_margins(n: int = 5, members: bool | None = None, min_volume: int = 0) -> list[dict]:
        """List the n items with the best flip margin (gp profit per item after tax).
        members: True for members-only items, False for free-to-play, omit for any.
        min_volume: only items traded at least this many times in the last hour."""
        n = max(1, min(n, 50))
        latest = source.latest()
        hour = source.one_hour()
        rows = []
        for m in source.mapping():
            if members is not None and m["members"] != members:
                continue
            p = latest.get(m["id"], {})
            buy, sell = p.get("low"), p.get("high")
            if buy is None or sell is None:
                continue
            h = hour.get(m["id"]) or {}
            vol = (h.get("highPriceVolume") or 0) + (h.get("lowPriceVolume") or 0)
            if vol < min_volume:
                continue
            rows.append({
                "item": m["name"],
                "margin": market.flip_margin(buy, sell, m["name"])["margin"],
                "last_hour_volume": vol,
            })
        rows.sort(key=lambda r: (-r["margin"], r["item"]))
        return rows[:n]

    @tool
    def price_change(item: str, lookback_days: int = 7) -> dict:
        """Percent change of an item's average daily price over the last lookback_days days."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        lookback_days = max(1, min(lookback_days, 365))

        def price(pt: dict) -> float | None:
            hi, lo = pt.get("avgHighPrice"), pt.get("avgLowPrice")
            if hi is not None and lo is not None:
                return (hi + lo) / 2
            return hi if hi is not None else lo

        prices = [p for p in map(price, source.timeseries(m["id"], lookback_days)) if p is not None]
        if len(prices) < 2 or prices[0] == 0:
            return {"error": "no price history"}
        first, last = prices[0], prices[-1]
        return {
            "item": m["name"],
            "lookback_days": lookback_days,
            "start_price": first,
            "end_price": last,
            "percent_change": round((last - first) / first * 100, 1),
        }

    @tool
    def add_to_watchlist(item: str) -> dict:
        """Add an item to the saved watchlist file (no duplicates)."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        names = json.loads(wl_path.read_text(encoding="utf-8")) if wl_path.exists() else []
        if m["name"] not in names:
            names.append(m["name"])
            wl_path.write_text(json.dumps(names), encoding="utf-8")
        return {"added": m["name"]}

    return [find_item, get_latest_price, get_volume, flip_margin, top_margins,
            price_change, add_to_watchlist]
