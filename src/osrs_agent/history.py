"""Reading a price graph: highs, lows, jumps and busy moments. Pure functions, no network.

The ranges and the window rule copy the website's own chart (osrs-website, web/lib/chart.ts), so an
answer given beside a graph uses the same points the graph draws. One thing is finer here: the live
high and low keep their own times, where the chart draws both at the later one.
"""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import median

HOUR = 3600
DAY = 24 * HOUR

# range -> (step of the Wiki's history, seconds shown)
RANGES: dict[str, tuple[str, int]] = {
    "6H": ("5m", 6 * HOUR),
    "1D": ("5m", DAY),
    "7D": ("1h", 7 * DAY),
    "30D": ("6h", 30 * DAY),
    "90D": ("6h", 90 * DAY),
    "1Y": ("24h", 365 * DAY),
}
STEP_SECONDS = {"5m": 300, "1h": HOUR, "6h": 6 * HOUR, "24h": DAY}
STEP_WORDS = {"5m": "5 minutes", "1h": "1 hour", "6h": "6 hours", "24h": "1 day"}
# a step this many times busier than the usual one is worth pointing out
UNUSUAL = 3


def window(points: list[dict], range_key: str, latest: dict | None, now: float) -> list[dict]:
    """The points a range shows, oldest first. The 5-minute ranges end with the live price,
    which the history lags behind."""
    step, seconds = RANGES[range_key]
    start = now - seconds
    out = sorted((p for p in points if p["timestamp"] >= start), key=lambda p: p["timestamp"])
    if step != "5m" or not latest:
        return out
    last = out[-1]["timestamp"] + 300 if out else start
    high, high_time = latest.get("high"), latest.get("highTime")
    low, low_time = latest.get("low"), latest.get("lowTime")
    new_high = high if high and high_time and high_time > last else None
    new_low = low if low and low_time and low_time > last else None
    if new_high is not None or new_low is not None:
        out.append({
            "timestamp": max(high_time if new_high is not None else 0,
                             low_time if new_low is not None else 0),
            "avgHighPrice": new_high, "highPriceVolume": 0,
            "avgLowPrice": new_low, "lowPriceVolume": 0,
            "highTime": high_time, "lowTime": low_time,
        })
    return out


def when(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M")


def _middle(p: dict) -> float | None:
    high, low = p.get("avgHighPrice"), p.get("avgLowPrice")
    if high is not None and low is not None:
        return (high + low) / 2
    return high if high is not None else low


def _percent(start: float, end: float) -> float:
    return round((end - start) / start * 100, 1)


def price_facts(points: list[dict], step: str) -> dict | None:
    """Highest and lowest price on either line, the change from start to end, and the biggest rise
    and drop from one step to the next. None when there are fewer than two priced points.

    Start, end and jumps only use moments when both sides traded: with one side missing the middle
    price moves by half the gap without anything having happened. A jump also needs the two moments
    to be one step apart: over missing steps it would be a slow change posing as a sudden one.
    Facts that cannot be worked out this way are left out.
    """
    priced = [p for p in points if _middle(p)]
    if len(priced) < 2:
        return None
    # only the live point has its own time per side
    sides = [(p[price], p.get(time, p["timestamp"])) for p in priced
             for price, time in (("avgHighPrice", "highTime"), ("avgLowPrice", "lowTime"))
             if p.get(price) is not None]
    # on a tie the first moment wins
    highest = max(sides, key=lambda s: (s[0], -s[1]))
    lowest = min(sides, key=lambda s: (s[0], s[1]))
    facts = {
        "highest_price": round(highest[0]), "highest_time": when(highest[1]),
        "lowest_price": round(lowest[0]), "lowest_time": when(lowest[1]),
    }
    both = [p for p in priced
            if p.get("avgHighPrice") is not None and p.get("avgLowPrice") is not None]
    if len(both) >= 2:
        start, end = _middle(both[0]), _middle(both[-1])
        facts.update(start_price=round(start), end_price=round(end),
                     percent_change=_percent(start, end))
    # history steps lie exactly one step apart; the live price falls anywhere inside the next one
    jumps = [((_middle(b) - _middle(a)) / _middle(a) * 100, b["timestamp"])
             for a, b in zip(both, both[1:])
             if b["timestamp"] - a["timestamp"] < 2 * STEP_SECONDS[step]]
    if jumps:
        rise = max(jumps, key=lambda j: (j[0], -j[1]))
        drop = min(jumps, key=lambda j: (j[0], j[1]))
        if rise[0] > 0:
            facts["biggest_rise_percent"] = round(rise[0], 1)
            facts["biggest_rise_time"] = when(rise[1])
        if drop[0] < 0:
            facts["biggest_drop_percent"] = round(drop[0], 1)
            facts["biggest_drop_time"] = when(drop[1])
    return facts


def volume_facts(points: list[dict]) -> dict | None:
    """Amount traded in total, in a usual step (the median) and in the busiest one."""
    amounts = [((p.get("highPriceVolume") or 0) + (p.get("lowPriceVolume") or 0), p["timestamp"])
               for p in points]
    amounts = [a for a in amounts if a[0] > 0]
    if not amounts:
        return None
    busiest = max(amounts, key=lambda a: (a[0], -a[1]))
    usual = median(a[0] for a in amounts)
    return {
        "total_traded": sum(a[0] for a in amounts),
        "usual_amount": round(usual),
        "busiest_amount": busiest[0], "busiest_time": when(busiest[1]),
        "busiest_times_usual": round(busiest[0] / usual, 1),
        "unusual": busiest[0] >= UNUSUAL * usual,
    }
