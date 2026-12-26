import json
from types import SimpleNamespace as NS

import httpx
import pytest

import osrs_agent.agent as agent_mod
import osrs_agent.eval as eval_mod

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


def test_heldout_yaml_loads_thirty_complete_entries_with_new_wording():
    from osrs_agent.eval import HELDOUT
    held = load_questions(HELDOUT)
    assert [q["id"] for q in held] == list(range(1, 31))
    for q in held:
        assert FIELDS <= set(q)
        assert q["answer_field"] in {"value_gp", "value_percent", "items"}
    assert not {q["question"] for q in held} & {q["question"] for q in load_questions()}


def test_main_reads_the_questions_file_it_is_given(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(eval_mod, "OUT_PATH", tmp_path / "eval-last.md")
    monkeypatch.setattr(eval_mod, "load_questions", lambda path=None: seen.append(path) or [
        {"id": 1, "question": "q1", "expected": 5, "answer_field": "value_gp",
         "expected_tool": "flip_margin"}])
    monkeypatch.setattr(agent_mod, "default_model", lambda seed=None: seed)
    monkeypatch.setattr(agent_mod, "build_agent", lambda model, source: model)
    monkeypatch.setattr(agent_mod, "ask", lambda *a, **kw: ans(value_gp=5))
    assert eval_mod.main(["--questions", str(tmp_path / "h.yaml")]) == 0
    assert seen == [tmp_path / "h.yaml"]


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


# --- results file: save each attempt, resume a cut-off run ---

from osrs_agent.eval import append_record, load_records, matching, summarize

E1 = {"id": 1, "question": "q1", "expected": 5}


def _rec(run, ok=True, **kw):
    r = {"id": 1, "run": run, "question": "q1", "expected": 5, "got": 5 if ok else 4,
         "pass": ok, "tool_ok": True}
    r.update(kw)
    return r


def test_load_records_skips_torn_last_line(tmp_path):
    p = tmp_path / "r.jsonl"
    append_record(p, _rec(1))
    append_record(p, _rec(2, ok=False))
    with p.open("a", encoding="utf-8") as f:
        f.write('{"id": 1, "run": 3, "ques')  # power cut mid-write
    recs = load_records(p)
    assert [r["run"] for r in recs] == [1, 2]
    assert load_records(tmp_path / "missing.jsonl") == []
    assert load_records(None) == []


def test_matching_ignores_edited_questions_and_runs_past_the_limit():
    recs = [_rec(1), _rec(2, question="old wording"), _rec(3, expected=6), _rec(4), _rec(9)]
    assert sorted(matching(E1, recs, runs=5)) == [1, 4]


def test_summarize_counts_done_runs_and_takes_last_got():
    row = summarize(E1, {1: _rec(1), 2: _rec(2, ok=False), 3: _rec(3)})
    assert (row["passes"], row["tool_passes"], row["runs"], row["got"]) == (2, 3, 3, 5)
    empty = summarize(E1, {})
    assert (empty["passes"], empty["runs"], empty["got"]) == (0, 0, None)


def _fake_agent(monkeypatch, tmp_path, answers):
    """Patch the model side of eval.main; `answers` maps (question id, seed) -> value_gp."""
    asked = []
    monkeypatch.setattr(eval_mod, "OUT_PATH", tmp_path / "traces" / "eval-last.md")
    monkeypatch.setattr(eval_mod, "load_questions", lambda path=None: [
        {"id": 1, "question": "q1", "expected": 5, "answer_field": "value_gp",
         "expected_tool": "flip_margin"},
        {"id": 2, "question": "q2", "expected": 7, "answer_field": "value_gp",
         "expected_tool": "flip_margin"}])
    monkeypatch.setattr(agent_mod, "default_model", lambda seed=None: seed)
    monkeypatch.setattr(agent_mod, "build_agent", lambda model, source: model)

    def fake_ask(agent, question, **kw):
        qid = int(question[1:])
        asked.append((qid, agent))
        return ans(value_gp=answers.get((qid, agent)))
    monkeypatch.setattr(agent_mod, "ask", fake_ask)
    return asked


def test_main_runs_each_attempt_with_its_own_seed(monkeypatch, tmp_path):
    asked = _fake_agent(monkeypatch, tmp_path, {(1, 42): 5, (2, 42): 7, (1, 43): 5, (2, 43): 7})
    assert eval_mod.main(["--runs", "2"]) == 0
    assert asked == [(1, 42), (2, 42), (1, 43), (2, 43)]  # run 1 of every question first


def test_main_resumes_from_results_file(monkeypatch, tmp_path):
    results = tmp_path / "drive" / "results.jsonl"
    # first sitting: cut off after two attempts
    asked = _fake_agent(monkeypatch, tmp_path, {(1, 42): 5, (2, 42): 7, (1, 43): 4, (2, 43): 7})
    calls = {"n": 0}
    real_ask = agent_mod.ask

    def ask_then_die(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 3:
            raise KeyboardInterrupt  # runtime disconnected
        return real_ask(*a, **kw)
    monkeypatch.setattr(agent_mod, "ask", ask_then_die)
    try:
        eval_mod.main(["--runs", "2", "--results", str(results)])
    except KeyboardInterrupt:
        pass
    saved = load_records(results)
    assert [(r["id"], r["run"], r["seed"]) for r in saved] == [(1, 1, 42), (2, 1, 42)]

    # second sitting: only the two missing attempts are asked
    asked.clear()
    monkeypatch.setattr(agent_mod, "ask", real_ask)
    assert eval_mod.main(["--runs", "2", "--results", str(results)]) == 1  # q1 run 2 got 4
    assert asked == [(1, 43), (2, 43)]
    out = (tmp_path / "traces" / "eval-last.md").read_text(encoding="utf-8")
    assert "| 1 | q1 | 5 | 4 | 1/2 |" in out
    assert "Eval: 1/2" in out
    assert len(load_records(results)) == 4


def test_main_reuses_saved_attempts_and_only_asks_new_runs(monkeypatch, tmp_path):
    results = tmp_path / "r.jsonl"
    asked = _fake_agent(monkeypatch, tmp_path, {(1, 43): 5})
    append_record(results, {"id": 1, "run": 1, "question": "q1", "expected": 5, "got": 5,
                            "pass": True, "tool_ok": True})
    assert eval_mod.main(["--runs", "1", "--only", "1", "--results", str(results)]) == 0
    assert asked == []  # run 1 was already saved
    assert eval_mod.main(["--runs", "2", "--only", "1", "--results", str(results)]) == 0
    assert asked == [(1, 43)]


@pytest.mark.parametrize("gone", [ConnectionError("down"), httpx.ConnectError("refused"),
                                  httpx.RemoteProtocolError("died mid-answer")])
def test_main_stops_without_saving_when_the_model_server_is_gone(monkeypatch, tmp_path, gone):
    results = tmp_path / "r.jsonl"
    _fake_agent(monkeypatch, tmp_path, {(1, 42): 5, (2, 42): 7})
    real_ask = agent_mod.ask

    def ask(agent, question, **kw):
        if question == "q2":
            raise gone
        return real_ask(agent, question, **kw)
    monkeypatch.setattr(agent_mod, "ask", ask)
    assert eval_mod.main(["--results", str(results)]) == 2
    assert [r["id"] for r in load_records(results)] == [1]  # q2 is asked again on the next start


def test_main_saves_any_other_crash_as_a_failed_attempt_with_its_error(monkeypatch, tmp_path):
    results = tmp_path / "r.jsonl"
    _fake_agent(monkeypatch, tmp_path, {})

    def ask(*a, **kw):
        raise ValueError("bad tool call")
    monkeypatch.setattr(agent_mod, "ask", ask)
    assert eval_mod.main(["--results", str(results)]) == 1
    saved = load_records(results)
    assert [(r["id"], r["pass"], r["error"]) for r in saved] == [
        (1, False, "ValueError('bad tool call')"), (2, False, "ValueError('bad tool call')")]
