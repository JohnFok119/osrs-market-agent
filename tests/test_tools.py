import json

import pytest

from osrs_agent import market
from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource
from osrs_agent.tools import make_tools


@pytest.fixture
def tools(tmp_path):
    ts = make_tools(FixturePriceSource(FIXTURE_DIR), tmp_path / "wl.json")
    return {t.name: t for t in ts}


def test_tool_names(tools):
    assert set(tools) == {"find_item", "get_latest_price", "get_volume", "flip_margin",
                          "top_margins", "price_change", "price_graph", "volume_graph",
                          "add_to_watchlist"}


def test_find_item_exact_case_insensitive(tools):
    # mapping: id 4151, members true, limit 70
    assert tools["find_item"].invoke({"name": "abyssal WHIP"}) == {
        "id": 4151, "name": "Abyssal whip", "members": True, "limit": 70}


def test_find_item_not_found_suggests(tools):
    r = tools["find_item"].invoke({"name": "abysal whip"})
    assert r["error"] == "not found"
    assert len(r["suggestions"]) == 3
    assert "Abyssal whip" in r["suggestions"]


def test_latest_price_runite_bar(tools):
    # latest 2363: high 12203, low 12187
    assert tools["get_latest_price"].invoke({"item": "Runite bar"}) == {
        "item": "Runite bar", "instant_buy_price": 12203, "instant_sell_price": 12187}


def test_volume_runite_bar(tools):
    # 1h 2363: 11734 + 40840 = 52574
    assert tools["get_volume"].invoke({"item": "Runite bar"}) == {
        "item": "Runite bar", "last_hour_volume": 52574}


def test_flip_whip(tools):
    # whip: sell 635404, buy 624000, tax floor(635404*0.02)=12708, margin 635404-624000-12708=-1304
    # roi -1304/624000*100 = -0.2089 -> -0.2; limit 70 -> -1304*70 = -91280
    assert tools["flip_margin"].invoke({"item": "Abyssal whip"}) == {
        "item": "Abyssal whip", "buy": 624000, "sell": 635404, "tax": 12708,
        "margin": -1304, "roi_percent": -0.2, "buy_limit": 70, "profit_per_limit": -91280}


def test_flip_bond_exempt(tools):
    # bond: sell 11500000, buy 11312274, tax 0 (exempt), margin 187726
    # roi 187726/11312274*100 = 1.6595 -> 1.7; limit 100 -> 18772600
    assert tools["flip_margin"].invoke({"item": "Old school bond"}) == {
        "item": "Old school bond", "buy": 11312274, "sell": 11500000, "tax": 0,
        "margin": 187726, "roi_percent": 1.7, "buy_limit": 100, "profit_per_limit": 18772600,
        "warning": market.BOND_WARNING}


def test_top_margins_leaves_the_bond_out(tools):
    # the bond has the biggest free-to-play gap (187726) but cannot be sold on without a 10% fee
    # next: Hammer 93-79 = 14, Chisel 76-65 = 11, Spade 230-225 = 5 (all three tax exempt)
    rows = tools["top_margins"].invoke({"n": 3, "members": False})
    assert [(r["item"], r["margin"]) for r in rows] == [("Hammer", 14), ("Chisel", 11), ("Spade", 5)]
    everything = tools["top_margins"].invoke({"n": 50})
    assert "Old school bond" not in [r["item"] for r in everything]


def test_only_the_bond_carries_a_warning(tools):
    assert "warning" not in tools["flip_margin"].invoke({"item": "Shark"})


def test_flip_twisted_bow_tax_capped(tools):
    # tbow: sell 1403098000, buy 1395255630, 2% = 28061960 -> capped 5000000
    # margin 1403098000-1395255630-5000000 = 2842370; roi 2842370/1395255630*100 = 0.2037 -> 0.2
    # limit 8 -> 2842370*8 = 22738960
    assert tools["flip_margin"].invoke({"item": "Twisted bow"}) == {
        "item": "Twisted bow", "buy": 1395255630, "sell": 1403098000, "tax": 5000000,
        "margin": 2842370, "roi_percent": 0.2, "buy_limit": 8, "profit_per_limit": 22738960}


def test_flip_feather_under_50(tools):
    # feather: sell 3, buy 2, tax 0 (under 50), margin 1, roi 1/2*100 = 50.0, limit 30000
    assert tools["flip_margin"].invoke({"item": "Feather"}) == {
        "item": "Feather", "buy": 2, "sell": 3, "tax": 0, "margin": 1,
        "roi_percent": 50.0, "buy_limit": 30000, "profit_per_limit": 30000}


def test_flip_no_recent_price(tools):
    # Morrigan's javelin (22636): latest high is null
    assert tools["flip_margin"].invoke({"item": "Morrigan's javelin"}) == {
        "error": "no recent price"}


def test_flip_not_found(tools):
    assert tools["flip_margin"].invoke({"item": "zzzz"})["error"] == "not found"


def test_top_margins_members_volume(tools):
    # members only, hour volume >= 100, margin = high - low - floor(2% high):
    # Shark 739-720-14 = 5 (vol 123867); Blood rune 319-309-6 = 4 (vol 3141264);
    # Saradomin brew(4) 5835-5715-116 = 4 (vol 85357); tie at 4 broken by name asc
    # (Steel cannonball 233-225-4 = 4 ranks fourth).
    assert tools["top_margins"].invoke({"n": 3, "members": True, "min_volume": 100}) == [
        {"item": "Shark", "margin": 5, "last_hour_volume": 123867},
        {"item": "Blood rune", "margin": 4, "last_hour_volume": 3141264},
        {"item": "Saradomin brew(4)", "margin": 4, "last_hour_volume": 85357},
    ]


def test_price_change_whip_7d(tools):
    # last 8 daily points. first (ts 1795478400): (654363.61+642962.73)/2 = 648663.17
    # last (ts 1796083200): (639366.94+625679.86)/2 = 632523.40
    # (632523.40-648663.17)/648663.17*100 = -2.488 -> -2.5
    r = tools["price_change"].invoke({"item": "Abyssal whip", "lookback_days": 7})
    assert r["item"] == "Abyssal whip" and r["lookback_days"] == 7
    assert r["start_price"] == pytest.approx(648663.17)
    assert r["end_price"] == pytest.approx(632523.40)
    assert r["percent_change"] == -2.5


def test_watchlist_written_once(tools, tmp_path):
    assert tools["add_to_watchlist"].invoke({"item": "abyssal whip"}) == {"added": "Abyssal whip"}
    tools["add_to_watchlist"].invoke({"item": "Abyssal whip"})
    assert json.loads((tmp_path / "wl.json").read_text()) == ["Abyssal whip"]


def test_plural_name_resolves_to_singular(tools):
    # "Runite bars" has no exact match; the trailing-s fallback finds "Runite bar" (id 2363)
    out = tools["find_item"].invoke({"name": "Runite bars"})
    assert out["id"] == 2363


def test_not_found_suggestions_are_real_names_for_any_case(tools):
    r = tools["find_item"].invoke({"name": "ABYSAL WHIP"})
    assert r["error"] == "not found"
    assert "Abyssal whip" in r["suggestions"]


def test_top_margins_clamps_n(tools):
    assert len(tools["top_margins"].invoke({"n": -1})) == 1
    assert len(tools["top_margins"].invoke({"n": 0})) == 1
    assert len(tools["top_margins"].invoke({"n": 1000})) <= 50


def test_price_change_single_point_is_an_error(tools):
    # item 22636 has a single timeseries point
    name = next(m["name"] for m in FixturePriceSource(FIXTURE_DIR).mapping() if m["id"] == 22636)
    assert tools["price_change"].invoke({"item": name}) == {"error": "no price history"}


def test_price_change_zero_start_is_an_error(tmp_path):
    class Src(FixturePriceSource):
        def timeseries(self, item_id, lookback_days):
            return [{"timestamp": 1, "avgHighPrice": 0, "avgLowPrice": 0},
                    {"timestamp": 2, "avgHighPrice": 10, "avgLowPrice": 10}]

    t = {x.name: x for x in make_tools(Src(FIXTURE_DIR), tmp_path / "wl.json")}
    assert t["price_change"].invoke({"item": "Abyssal whip"}) == {"error": "no price history"}


def test_price_change_caps_lookback(tools):
    r = tools["price_change"].invoke({"item": "Abyssal whip", "lookback_days": 100000})
    assert r["lookback_days"] == 365
