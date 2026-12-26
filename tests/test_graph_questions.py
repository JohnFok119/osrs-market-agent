"""The graph question sets: complete, and the agent's tools agree with the separate sums."""
import pytest

from osrs_agent.eval import QUESTIONS, load_questions
from osrs_agent.prices import GRAPH_FIXTURE_DIR, FixturePriceSource
from osrs_agent.tools import make_tools

SETS = {name: load_questions(QUESTIONS.parent / f"graph_{name}.yaml")
        for name in ("practice", "sealed", "sealed_2")}


def test_twenty_each_with_no_shared_wording():
    for qs in SETS.values():
        assert [q["id"] for q in qs] == list(range(1, 21))
        assert sum("graph" in q for q in qs) >= 10
    wordings = [q["question"] for qs in SETS.values() for q in qs]
    assert len(set(wordings)) == len(wordings)


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    ts = make_tools(FixturePriceSource(GRAPH_FIXTURE_DIR), tmp_path_factory.mktemp("w") / "wl.json")
    return {t.name: t for t in ts}


@pytest.mark.parametrize("name,q", [(n, q) for n, qs in SETS.items() for q in qs],
                         ids=lambda v: v if isinstance(v, str) else str(v["id"]))
def test_tool_result_holds_the_expected_answer(tools, name, q):
    item, time_range = q["arithmetic"].split(":")[0].rsplit(" ", 1)
    args = {"lookback_days": int(time_range)} if time_range.isdigit() else {"time_range": time_range}
    result = tools[q["expected_tool"]].invoke({"item": item, **args})
    assert result["item"] == item
    got = result[q["tool_field"]]  # the named field: a right number in the wrong place is a miss
    assert type(got) is type(q["expected"]) and got == q["expected"]
