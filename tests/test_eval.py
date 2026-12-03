import json
from types import SimpleNamespace as NS

from osrs_agent.eval import (load_questions, parse_only, render, score, tool_ok,
                             tools_from_trace)

FIELDS = {"id", "question", "expected", "answer_field", "arithmetic", "expected_tool"}


def ans(**kw):
    base = dict(kind="number", value_gp=None, value_percent=None, items=[], summary="")
    base.update(kw)
    return NS(**base)


def test_yaml_loads_ten_complete_entries():
    qs = load_questions()
    assert len(qs) == 10
    for q in qs:
        assert FIELDS <= set(q)
        assert q["answer_field"] in {"value_gp", "value_percent", "items"}


def test_score_value_gp():
    e = {"answer_field": "value_gp", "expected": 187726}
    assert score(e, ans(value_gp=187726))
    assert not score(e, ans(value_gp=187727))
    assert not score(e, ans(value_gp=None))


def test_score_value_percent_rounds():
    e = {"answer_field": "value_percent", "expected": -2.5}
    assert score(e, ans(kind="percent", value_percent=-2.49))
    assert not score(e, ans(kind="percent", value_percent=-2.6))


def test_score_items_ordered_case_insensitive():
    e = {"answer_field": "items", "expected": ["Shark", "Blood rune"]}
    assert score(e, ans(kind="list", items=["shark", "BLOOD RUNE"]))
    assert not score(e, ans(kind="list", items=["Blood rune", "Shark"]))
    assert not score(e, ans(kind="list", items=["Shark"]))


def test_score_none_answer_fails():
    for f, x in [("value_gp", 1), ("value_percent", 1.0), ("items", ["a"])]:
        assert not score({"answer_field": f, "expected": x}, None)


def _row(i, passes=1, tool_passes=1, runs=1):
    return {"id": i, "question": "q|x", "expected": 1, "got": 1, "passes": passes,
            "tool_passes": tool_passes, "runs": runs}


def test_render_all_pass():
    rows = [_row(i, tool_passes=0 if i == 1 else 1) for i in range(1, 11)]
    out = render(rows)
    assert "Eval: 10/10" in out
    assert "| # | question | expected | last got | pass rate | tools ok |" in out
    assert "Tools: 9/10" in out
    assert "Runs: 1" in out
    assert "| 1 | q/x | 1 | 1 | 1/1 | 0/1 |" in out


def test_render_three_runs_one_failure_is_not_passed():
    rows = [_row(i, runs=3, passes=3, tool_passes=3) for i in range(1, 10)]
    rows.append(_row(10, runs=3, passes=2, tool_passes=3))
    out = render(rows)
    assert "| 10 | q/x | 1 | 1 | 2/3 | 3/3 |" in out
    assert "Eval: 9/10" in out
    assert "Tools: 10/10" in out
    assert "Runs: 3" in out


def test_parse_only():
    assert parse_only(None) is None
    assert parse_only("") is None
    assert parse_only("3,8") == {3, 8}
    assert parse_only(" 3, 8 ,") == {3, 8}


def test_tool_ok():
    e = {"expected_tool": "flip_margin"}
    assert tool_ok(e, ["get_latest_price", "flip_margin"])
    assert not tool_ok(e, ["get_latest_price"])
    assert not tool_ok(e, [])


def test_tools_from_trace(tmp_path):
    p = tmp_path / "t.jsonl"
    events = [{"event": "llm_end"}, {"event": "tool_start", "tool": "get_volume"},
              {"event": "tool_end"}]
    p.write_text("\n".join(json.dumps(x) for x in events) + "\n", encoding="utf-8")
    assert tools_from_trace(p) == ["get_volume"]
    assert tools_from_trace(tmp_path / "missing.jsonl") == []


def test_yaml_expected_tools_valid():
    qs = load_questions()
    assert all(q["expected_tool"] for q in qs)
    assert [q["expected_tool"] for q in qs][:4] == ["flip_margin"] * 4


def test_score_requires_matching_kind():
    e = {"answer_field": "value_gp", "expected": 5}
    assert not score(e, ans(kind="refusal", value_gp=5))
    e = {"answer_field": "value_percent", "expected": 1.0}
    assert not score(e, ans(kind="number", value_percent=1.0))
    e = {"answer_field": "items", "expected": ["a"]}
    assert not score(e, ans(kind="refusal", items=["a"]))
