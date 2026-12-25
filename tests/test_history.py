"""Graph reading on tiny made-up histories, with the arithmetic worked out by hand."""
from osrs_agent.history import RANGES, price_facts, volume_facts, when, window

NOW = 1_800_000_000  # 2027-01-15 08:00 UTC
HOUR = 3600


def pt(t, high, high_vol, low, low_vol):
    return {"timestamp": t, "avgHighPrice": high, "highPriceVolume": high_vol,
            "avgLowPrice": low, "lowPriceVolume": low_vol}


# middles: 100, 110, 88, 99
FOUR = [
    pt(NOW - 4 * HOUR, 102, 10, 98, 10),   # total 20
    pt(NOW - 3 * HOUR, 112, 5, 108, 15),   # total 20
    pt(NOW - 2 * HOUR, 90, 100, 86, 60),   # total 160
    pt(NOW - 1 * HOUR, 101, 30, 97, 10),   # total 40
]


def test_when_is_utc():
    assert when(NOW) == "2027-01-15 08:00"


def test_price_facts_by_hand():
    # highest 112 at -3h = 05:00; lowest 86 at -2h = 06:00
    # change (99-100)/100 = -1.0; jumps: +10.0, (88-110)/110 = -20.0, (99-88)/88 = +12.5
    assert price_facts(FOUR) == {
        "highest_price": 112, "highest_time": "2027-01-15 05:00",
        "lowest_price": 86, "lowest_time": "2027-01-15 06:00",
        "start_price": 100, "end_price": 99, "percent_change": -1.0,
        "biggest_rise_percent": 12.5, "biggest_rise_time": "2027-01-15 07:00",
        "biggest_drop_percent": -20.0, "biggest_drop_time": "2027-01-15 06:00",
    }


def test_volume_facts_by_hand():
    # amounts 20, 20, 160, 40: total 240, median (20+40)/2 = 30, busiest 160 = 5.3 x 30
    assert volume_facts(FOUR) == {
        "total_traded": 240, "usual_amount": 30, "busiest_amount": 160,
        "busiest_time": "2027-01-15 06:00", "busiest_times_usual": 5.3, "unusual": True}


def test_calm_volume_is_not_unusual():
    # 10, 10, 20: median 10, busiest 2.0 x
    pts = [pt(NOW + i, 5, v, 5, 0) for i, v in enumerate((10, 10, 20))]
    assert volume_facts(pts)["unusual"] is False


def test_one_sided_steps_make_no_jump_but_count_for_high_and_low():
    # the middle point only has a high of 120: no jump is counted into or out of it
    pts = [pt(1000, 102, 1, 98, 1), pt(2000, 120, 1, None, 0), pt(3000, 103, 1, 99, 1)]
    facts = price_facts(pts)
    assert facts["highest_price"] == 120
    assert facts["biggest_rise_percent"] == 1.0  # 100 -> 101
    assert "biggest_drop_percent" not in facts


def test_ties_take_the_first_moment():
    pts = [pt(1000, 50, 1, 40, 1), pt(2000, 50, 1, 40, 1)]
    facts = price_facts(pts)
    assert facts["highest_time"] == facts["lowest_time"] == when(1000)
    assert volume_facts(pts)["busiest_time"] == when(1000)


def test_too_little_history():
    assert price_facts([]) is None
    assert price_facts([pt(1, 5, 1, 5, 1)]) is None
    assert price_facts([pt(1, None, 0, None, 0), pt(2, 5, 1, 5, 1)]) is None
    assert volume_facts([]) is None
    assert volume_facts([pt(1, 5, 0, 5, 0)]) is None


def test_window_keeps_only_the_range_and_sorts():
    old = pt(NOW - 7 * 24 * HOUR - 1, 1, 1, 1, 1)
    edge = pt(NOW - 7 * 24 * HOUR, 2, 1, 2, 1)
    new = pt(NOW - HOUR, 3, 1, 3, 1)
    assert window([new, old, edge], "7D", {"high": 9, "highTime": NOW, "low": 8, "lowTime": NOW},
                  NOW) == [edge, new]  # no live price on the long ranges


def test_window_short_range_ends_with_the_live_price():
    p = pt(NOW - 1000, 100, 1, 90, 1)
    live = {"high": 105, "highTime": NOW - 10, "low": 95, "lowTime": NOW - 20}
    assert window([p], "6H", live, NOW)[-1] == pt(NOW - 10, 105, 0, 95, 0)
    # a live price from inside the last 5-minute step is already in the history
    stale = {"high": 105, "highTime": NOW - 800, "low": 95, "lowTime": NOW - 20}
    assert window([p], "1D", stale, NOW)[-1] == pt(NOW - 20, None, 0, 95, 0)
    assert window([p], "6H", None, NOW) == [p]


def test_ranges_match_the_website():
    assert list(RANGES) == ["6H", "1D", "7D", "30D", "90D", "1Y"]
    assert [step for step, _ in RANGES.values()] == ["5m", "5m", "1h", "6h", "6h", "24h"]
