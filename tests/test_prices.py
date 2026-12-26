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


def _live(tmp_path, handler):
    import httpx

    from osrs_agent.prices import BASE_URL

    src = LivePriceSource(cache_dir=tmp_path / "cache")
    src.client = httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(handler))
    return src


def test_live_latest_int_keys_and_timeseries_lookback(tmp_path):
    import httpx

    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/latest"):
            return httpx.Response(200, json={"data": {"4151": {"high": 5, "low": 4}}})
        pts = [{"timestamp": t, "avgHighPrice": 1, "avgLowPrice": 1} for t in (3, 1, 2, 4)]
        return httpx.Response(200, json={"data": pts})

    src = _live(tmp_path, handler)
    assert list(src.latest()) == [4151]
    pts = src.timeseries(4151, 2)
    assert [p["timestamp"] for p in pts] == [2, 3, 4]
    assert seen[-1].url.params["lookback"] == "1y"
    assert seen[-1].url.params["id"] == "4151"


def test_live_mapping_cache_reused_then_corrupt_refetched(tmp_path):
    import httpx

    hits = []

    def handler(request):
        hits.append(1)
        return httpx.Response(200, json=[{"id": 1, "name": "X"}])

    src = _live(tmp_path, handler)
    assert src.mapping() == [{"id": 1, "name": "X"}]
    assert src.mapping() == [{"id": 1, "name": "X"}]
    assert len(hits) == 1
    (tmp_path / "cache" / "mapping.json").write_text("{not json", encoding="utf-8")
    assert src.mapping() == [{"id": 1, "name": "X"}]
    assert len(hits) == 2
    assert not list((tmp_path / "cache").glob("*.tmp"))


BAD_REPLIES = {
    "server error": dict(status_code=503, text="busy"),
    "not json": dict(status_code=200, text="<html>"),
    "no data": dict(status_code=200, json={"error": "bad id"}),
    "data of the wrong kind": dict(status_code=200, json={"data": None}),
    "a point without a time": dict(status_code=200, json={"data": [{"avgHighPrice": 5}]}),
}


@pytest.mark.parametrize("reply", BAD_REPLIES.values(), ids=BAD_REPLIES)
def test_live_bad_reply_is_prices_unavailable(tmp_path, reply):
    import httpx

    from osrs_agent.prices import PricesUnavailable

    src = _live(tmp_path, lambda request: httpx.Response(**reply))
    for read in (lambda: src.history(385, "1h"), lambda: src.timeseries(385, 7), src.latest,
                 src.one_hour, src.mapping):
        with pytest.raises(PricesUnavailable):
            read()
    assert not (tmp_path / "cache" / "mapping.json").exists()


def test_live_lost_connection_is_prices_unavailable(tmp_path):
    import httpx

    from osrs_agent.prices import PricesUnavailable

    def gone(request):
        raise httpx.ConnectTimeout("too slow")
    with pytest.raises(PricesUnavailable):
        _live(tmp_path, gone).history(385, "1h")
