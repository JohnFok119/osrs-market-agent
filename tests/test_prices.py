import pytest

from osrs_agent.prices import FixturePriceSource, LivePriceSource, get_source

IDS = [13190, 20997, 314, 556, 385, 12934, 4151, 536, 1513, 1515, 257, 6685, 12695,
       2434, 1755, 2347, 453, 440, 561, 565, 560, 21326, 892, 13441, 11232, 11832,
       11785, 12924, 383, 2357, 379, 2359, 2361, 7936, 1391, 269, 3000, 29643, 22636,
       952, 1925, 13652, 12817, 22324, 11806, 2, 2363]


@pytest.fixture(scope="module")
def src():
    return get_source()


def test_mapping_has_all_ids(src):
    assert len(IDS) == 47
    ids = {m["id"] for m in src.mapping()}
    assert set(IDS) <= ids


def test_latest_keys_are_ints(src):
    latest = src.latest()
    assert latest and all(isinstance(k, int) for k in latest)


def test_null_price_items(src):
    latest = src.latest()
    assert latest[29643]["high"] is not None
    assert latest[29643]["low"] is None
    assert latest[22636]["high"] is None


def test_members_flags(src):
    m = {x["id"]: x for x in src.mapping()}
    assert m[314]["members"] is False
    assert m[385]["members"] is True


def test_timeseries_oldest_first(src):
    pts = src.timeseries(4151, 7)
    assert len(pts) == 8
    stamps = [p["timestamp"] for p in pts]
    assert stamps == sorted(stamps)


def test_default_source_is_fixture(monkeypatch):
    monkeypatch.delenv("OSRS_PRICE_SOURCE", raising=False)
    assert isinstance(get_source(), FixturePriceSource)


@pytest.mark.live
def test_live_latest():
    assert len(LivePriceSource().latest()) > 1000
