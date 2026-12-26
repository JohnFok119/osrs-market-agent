"""The two graph tools and the "graph open" line, on made-up prices (arithmetic in comments)."""
import pytest

from fake_model import FakeModel, answer, call, script
from osrs_agent.agent import MarketAnswer, ask, build_agent, with_graph
from osrs_agent.eval import score
from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource
from osrs_agent.tools import make_tools

NOW = 1_800_000_000  # 2027-01-15 08:00 UTC
HOUR = 3600


class GraphSource(FixturePriceSource):
    """Real item list, made-up history for the Shark only."""

    def __init__(self):
        super().__init__(FIXTURE_DIR)
        self.asked = []

    def latest(self):
        return {385: {"high": 130, "highTime": NOW - 5, "low": 120, "lowTime": NOW - 5}}

    def now(self):
        return NOW

    def history(self, item_id, step):
        self.asked.append((item_id, step))
        if item_id != 385:
            return []
        rows = [(NOW - 5 * HOUR, 102, 10, 98, 10), (NOW - 2 * HOUR, 112, 40, 108, 20)]
        keys = ("timestamp", "avgHighPrice", "highPriceVolume", "avgLowPrice", "lowPriceVolume")
        return [dict(zip(keys, r)) for r in rows]


@pytest.fixture
def source():
    return GraphSource()


@pytest.fixture
def tools(source, tmp_path):
    return {t.name: t for t in make_tools(source, tmp_path / "wl.json")}


def test_price_graph_short_range_includes_the_live_price(tools, source):
    # middles 100, 110, then the live 125: highest 130, change +25.0. Hours lie between them,
    # so none of it is a jump from one 5-minute step to the next.
    r = tools["price_graph"].invoke({"item": "shark", "time_range": "6H"})
    assert (r["item"], r["time_range"]) == ("Shark", "6H")
    assert (r["highest_price"], r["lowest_price"], r["percent_change"]) == (130, 98, 25.0)
    assert r["highest_time"] == "2027-01-15 07:59"
    assert "biggest_rise_percent" not in r
    assert source.asked == [(385, "5m")]


def test_price_graph_long_range_has_history_only(tools, source):
    r = tools["price_graph"].invoke({"item": "Shark", "time_range": "7D"})
    assert (r["highest_price"], r["percent_change"]) == (112, 10.0)
    assert source.asked == [(385, "1h")]


def test_volume_graph(tools):
    # amounts 20 and 60: total 80, median 40, busiest 60 = 1.5 x
    assert tools["volume_graph"].invoke({"item": "Shark", "time_range": "1D"}) == {
        "item": "Shark", "time_range": "1D", "step": "5 minutes", "total_traded": 80,
        "usual_amount": 40, "busiest_amount": 60, "busiest_time": "2027-01-15 06:00",
        "busiest_times_usual": 1.5, "unusual": False}


def test_graph_tools_without_history_or_item(tools):
    for name, words in (("price_graph", "no price history"), ("volume_graph", "no trade history")):
        assert tools[name].invoke({"item": "Lobster"}) == {"error": words}
        assert tools[name].invoke({"item": "zzzz"})["error"] == "not found"


def test_the_first_snapshot_has_no_history():
    assert FixturePriceSource(FIXTURE_DIR).history(385, "1h") == []


def test_open_graph_line():
    assert with_graph("When did it peak?", None) == "When did it peak?"
    assert with_graph("When did it peak?", {"item": "Shark", "range": "7D"}) == (
        "[Graph open: Shark, time range 7D]\nWhen did it peak?")


def test_agent_answers_with_a_time(source):
    read = []

    class Listening(FakeModel):
        def _generate(self, messages, *args, **kwargs):
            read.append([m.content for m in messages])
            return super()._generate(messages, *args, **kwargs)

    fake = Listening(messages=script(
        [call("price_graph", item="Shark", time_range="7D")],
        answer(kind="time", value_time="2027-01-15 06:00", summary="It peaked at 06:00.")).messages)
    a = ask(build_agent(fake, source), "When did it peak?", thread_id="g1",
            graph={"item": "Shark", "range": "7D"})
    assert (a.kind, a.value_time) == ("time", "2027-01-15 06:00")
    assert len(read) == 2
    for messages in read:  # the line is in front of the model on every call
        assert "[Graph open: Shark, time range 7D]\nWhen did it peak?" in messages


def test_time_answer_rules():
    base = dict(value_gp=None, value_percent=None, items=[], summary="x")
    with pytest.raises(ValueError):
        MarketAnswer(kind="time", **base)
    assert MarketAnswer(kind="refusal", value_time="now", **base).value_time is None


def test_score_time_to_the_minute():
    e = {"answer_field": "value_time", "expected": "2027-01-15 06:00"}
    base = dict(value_gp=None, value_percent=None, items=[], summary="x", kind="time")
    for good in ("2027-01-15 06:00", "2027-01-15T06:00:00", "2027-01-15 06:00 UTC",
                 "2027-01-15T06:00:00Z", "2027-01-15 06:00+00:00", "2027-01-15 06:00 (UTC)",
                 " 2027-01-15 06:00:59.5 utc "):
        assert score(e, MarketAnswer(value_time=good, **base)), good
    for bad in ("2027-01-15 07:00", "2027-01-15", "2027-01-15 06:00-05:00", "2027-01-15 06:00 EST",
                "2027-01-15 06:00+01:00", "2027-01-15 06:001", "2027-01-15 06:00 to 07:00"):
        assert not score(e, MarketAnswer(value_time=bad, **base)), bad


def test_every_tool_answers_with_an_error_when_prices_cannot_be_read(tmp_path):
    from osrs_agent.prices import PricesUnavailable

    class Down(FixturePriceSource):
        def _fail(self, *args):
            raise PricesUnavailable("503")
        latest = one_hour = timeseries = history = _fail

    class AllDown(Down):
        mapping = Down._fail

    error = {"error": "prices could not be read right now"}
    some = {t.name: t for t in make_tools(Down(FIXTURE_DIR), tmp_path / "wl.json")}
    for name in ("get_latest_price", "get_volume", "flip_margin", "price_change", "price_graph",
                 "volume_graph"):
        assert some[name].invoke({"item": "Shark"}) == error, name
    assert some["top_margins"].invoke({}) == error
    for t in make_tools(AllDown(FIXTURE_DIR), tmp_path / "wl.json"):
        assert t.invoke({} if t.name == "top_margins" else {"item": "Shark"}) == error, t.name


def test_the_live_price_is_only_fetched_for_the_short_ranges(source, tools):
    fetched = []
    live = source.latest()
    source.latest = lambda: fetched.append(1) or live
    for time_range in ("7D", "30D", "90D", "1Y"):
        tools["price_graph"].invoke({"item": "Shark", "time_range": time_range})
        tools["volume_graph"].invoke({"item": "Shark", "time_range": time_range})
    assert fetched == []
    tools["price_graph"].invoke({"item": "Shark", "time_range": "1D"})
    assert fetched == [1]
