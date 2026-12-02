import json
from types import SimpleNamespace as NS

from osrs_agent.eval import load_questions, render, score, tool_ok, tools_from_trace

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


def test_render_all_pass():
    rows = [{"id": i, "question": "q|x", "expected": 1, "got": 1, "passed": True,
             "tools": ["flip_margin"], "tool_ok": i != 1}
            for i in range(1, 11)]
    out = render(rows)
    assert "Eval: 10/10" in out
    assert "| # | question | expected | got | pass | tools | tool ok |" in out
    assert "Tools: 9/10" in out
    assert "flip_margin" in out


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
