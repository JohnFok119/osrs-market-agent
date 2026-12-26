"""LangChain tools the agent can call, closed over a PriceSource."""
from __future__ import annotations

import difflib
import functools
import json
from pathlib import Path
from typing import Literal

from langchain_core.tools import BaseTool, tool

from osrs_agent import history, market
from osrs_agent.prices import PriceSource, PricesUnavailable


TimeRange = Literal["6H", "1D", "7D", "30D", "90D", "1Y"]


def readable(fn):
    """Answer with an error the model can read when the live prices are down, instead of raising
    out of the whole run."""
    @functools.wraps(fn)
    def wrapped(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PricesUnavailable:
            return {"error": "prices could not be read right now"}
    return wrapped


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
    @readable
    def find_item(item: str) -> dict:
        """Look up an item by its exact name (any letter case). Returns its id, name,
        members flag and Grand Exchange buy limit. If not found, returns 3 suggested names."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        return {"id": m["id"], "name": m["name"], "members": m["members"], "limit": m.get("limit")}

    @tool
    @readable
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
    @readable
    def get_volume(item: str) -> dict:
        """Get how many of an item were traded in the last hour (buys plus sells)."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        h = source.one_hour().get(m["id"]) or {}
        vol = (h.get("highPriceVolume") or 0) + (h.get("lowPriceVolume") or 0)
        return {"item": m["name"], "last_hour_volume": vol}

    @tool
    @readable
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
        out = {
            "item": m["name"],
            **fm,
            "roi_percent": market.roi(buy, sell, m["name"]),
            "buy_limit": limit,
            "profit_per_limit": fm["margin"] * limit if limit else None,
        }
        if m["id"] == market.BOND_ID:
            out["warning"] = market.BOND_WARNING
        return out

    @tool
    @readable
    def top_margins(n: int = 5, members: bool | None = None, min_volume: int = 0) -> list[dict]:
        """List the n items with the best flip margin (gp profit per item after tax).
        members: True for members-only items, False for free-to-play, omit for any.
        min_volume: only items traded at least this many times in the last hour.
        Old school bonds are left out: they cannot be sold on without a 10% fee."""
        n = max(1, min(n, 50))
        latest = source.latest()
        hour = source.one_hour()
        rows = []
        for m in source.mapping():
            if m["id"] == market.BOND_ID or (members is not None and m["members"] != members):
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
    @readable
    def price_change(item: str, lookback_days: int = 7) -> dict:
        """How much an item's price changed over the last lookback_days days, in percent, from its
        average price per day. Use this when no graph is open and the question names no graph:
        a day is 1, a week is 7, a month is 30, and any other number of days works too."""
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

    def graph_points(m: dict, time_range: str) -> list[dict]:
        step, _ = history.RANGES[time_range]
        live = source.latest().get(m["id"]) if step == "5m" else None  # window() uses it there only
        return history.window(source.history(m["id"], step), time_range, live, source.now())

    @tool
    @readable
    def price_graph(item: str, time_range: TimeRange = "7D") -> dict:
        """Read the price graph of an item over a time range: 6H, 1D, 7D, 30D, 90D or 1Y.
        For how much a price changed, use this only when a graph is open or the question names one.
        Returns highest_price and lowest_price with the time each happened, start_price,
        end_price and percent_change from start to end, and the biggest rise and biggest drop
        from one step to the next, in percent, with their times. Anything that cannot be worked
        out is left out. Times are UTC."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        facts = history.price_facts(graph_points(m, time_range), history.RANGES[time_range][0])
        if facts is None:
            return {"error": "no price history"}
        return {"item": m["name"], "time_range": time_range, **facts}

    @tool
    @readable
    def volume_graph(item: str, time_range: TimeRange = "7D") -> dict:
        """Read how much of an item was traded over a time range: 6H, 1D, 7D, 30D, 90D or 1Y.
        Returns total_traded, usual_amount per step, busiest_amount with its time,
        busiest_times_usual (how many times the usual amount) and unusual (true when the
        busiest step was at least 3 times the usual one). Times are UTC."""
        m = resolve(item)
        if m is None:
            return not_found(item)
        facts = history.volume_facts(graph_points(m, time_range))
        if facts is None:
            return {"error": "no trade history"}
        step, _ = history.RANGES[time_range]
        return {"item": m["name"], "time_range": time_range,
                "step": history.STEP_WORDS[step], **facts}

    @tool
    @readable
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
            price_change, price_graph, volume_graph, add_to_watchlist]
