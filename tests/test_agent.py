import sys

import pytest

from langchain_core.messages import ToolMessage

from osrs_agent import cli
from osrs_agent.agent import MarketAnswer, ask, build_agent
from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource
from langchain_core.messages import AIMessage
from fake_model import FakeModel, FlakyFakeModel, answer, call, script, script_text


def _fake():
    return script(
        [call("flip_margin", item="Old school bond")],
        answer(kind="number", value_gp=187726, summary="The margin is 187726 gp."),
    )


def test_agent_runs_tool_and_answers():
    agent = build_agent(_fake(), FixturePriceSource(FIXTURE_DIR))
    cfg = {"configurable": {"thread_id": "t1"}}
    res = agent.invoke({"messages": [{"role": "user", "content": "margin of bond?"}]}, cfg)
    tool_msgs = [m for m in res["messages"] if isinstance(m, ToolMessage)
                 and m.name == "flip_margin"]
    assert tool_msgs and "187726" in tool_msgs[0].content
    assert isinstance(res["structured_response"], MarketAnswer)
    assert res["structured_response"].value_gp == 187726


def test_ask_returns_answer():
    agent = build_agent(_fake(), FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t2")
    assert a.value_gp == 187726


def test_cli_prints_exact_value(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "default_model", _fake)
    monkeypatch.setattr(cli, "get_source", lambda: FixturePriceSource(FIXTURE_DIR))
    assert cli.main(["margin of bond?"]) == 0
    assert "187,726" in capsys.readouterr().out.splitlines()


def test_plain_text_final_turn_falls_back_to_structured_answer():
    fake = script_text(
        [call("flip_margin", item="Old school bond")],
        "The flip margin of an Old school bond is 187,726.",
        MarketAnswer(kind="number", value_gp=187726, value_percent=None, items=[],
                     summary="The margin is 187726 gp."))
    agent = build_agent(fake, FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t3")
    assert a is not None and a.value_gp == 187726


def test_inline_tagged_answer_parsed_without_structured_call():
    fake = script_text(
        [call("flip_margin", item="Old school bond")],
        '<MarketAnswer>\n{"kind": "number", "value_gp": "187726", "items": [], '
        '"summary": "ok"}\n</MarketAnswer>',
        None)  # structured=None would break if with_structured_output were used
    agent = build_agent(fake, FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t4")
    assert a is not None and a.value_gp == 187726


def test_number_without_value_gp_is_invalid():
    with pytest.raises(ValueError):
        MarketAnswer(kind="number", value_gp=None, value_percent=None, items=[], summary="x")


def test_refusal_drops_filler_values():
    a = MarketAnswer(kind="refusal", value_gp=0, value_percent=0.0, items=[], summary="Off topic.")
    assert a.value_gp is None and a.value_percent is None


def test_empty_first_turn_is_retried():
    steps = [AIMessage(content=""),
             AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="", tool_calls=answer(kind="number", value_gp=187726, summary="ok"))]
    agent = build_agent(FakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t5")
    assert a is not None and a.value_gp == 187726


def test_response_error_is_retried():
    steps = [AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="", tool_calls=answer(kind="number", value_gp=187726, summary="ok"))]
    agent = build_agent(FlakyFakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t6")
    assert a is not None and a.value_gp == 187726


def test_text_tool_call_is_recovered_and_run_for_real():
    fake_text = ("```json\n"
                 '{"name": "flip_margin", "arguments": {"item": "Old school bond"}}\n'
                 "```\nResult: 1.2")
    steps = [AIMessage(content=fake_text),
             AIMessage(content="", tool_calls=answer(kind="number", value_gp=187726, summary="ok"))]
    agent = build_agent(FakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    cfg = {"configurable": {"thread_id": "t7"}}
    res = agent.invoke({"messages": [{"role": "user", "content": "margin of bond?"}]}, cfg)
    tool_msgs = [m for m in res["messages"] if isinstance(m, ToolMessage)
                 and m.name == "flip_margin"]
    assert tool_msgs and "187726" in tool_msgs[0].content
    assert res["structured_response"].value_gp == 187726


def test_inline_json_without_summary_parses():
    from osrs_agent.agent import _parse_inline

    a = _parse_inline('<answer>{"kind": "number", "value_gp": "187726"}</answer>')
    assert a is not None and a.value_gp == 187726 and a.summary == ""


def test_text_answer_before_any_tool_is_retried_then_uses_tool():
    steps = [AIMessage(content="It is about 12.3 percent."),
             AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="", tool_calls=answer(kind="number", value_gp=187726, summary="ok"))]
    agent = build_agent(FakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    cfg = {"configurable": {"thread_id": "t8"}}
    res = agent.invoke({"messages": [{"role": "user", "content": "margin of bond?"}]}, cfg)
    assert any(isinstance(m, ToolMessage) and m.name == "flip_margin" for m in res["messages"])
    assert res["structured_response"].value_gp == 187726


def test_default_model_uses_recommended_sampling(monkeypatch):
    from osrs_agent.agent import default_model

    monkeypatch.delenv("OSRS_MODEL", raising=False)
    monkeypatch.delenv("OSRS_REASONING", raising=False)
    m = default_model()
    assert (m.temperature, m.top_p, m.top_k, m.seed, m.num_ctx) == (0.6, 0.95, 20, 42, 8192)
    assert default_model(seed=43).seed == 43


def test_response_error_other_than_repeat_is_raised_immediately():
    from ollama import ResponseError

    model = FlakyFakeModel(messages=iter([]), error_text="model 'x' not found")
    agent = build_agent(model, FixturePriceSource(FIXTURE_DIR))
    with pytest.raises(ResponseError):
        ask(agent, "margin of bond?", thread_id="t9")


def test_off_topic_refusal_survives_the_no_tool_nudge():
    steps = [AIMessage(content="I only answer Grand Exchange questions."),
             AIMessage(content="", tool_calls=answer(kind="refusal", summary="Off topic."))]
    agent = build_agent(FakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    cfg = {"configurable": {"thread_id": "t10"}}
    res = agent.invoke({"messages": [{"role": "user", "content": "best pizza topping?"}]}, cfg)
    assert res["structured_response"].kind == "refusal"
    assert [m.name for m in res["messages"] if isinstance(m, ToolMessage)] == ["MarketAnswer"]


class _SeqStructuredModel(FakeModel):
    """with_structured_output returns/raises the next item of `outputs` on each invoke."""

    outputs: list = []

    def with_structured_output(self, schema, **kwargs):
        from langchain_core.runnables import RunnableLambda

        queue = list(self.outputs)

        def run(_messages):
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        return RunnableLambda(run)


def _text_model(outputs):
    steps = [AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="The margin is 187,726.")]
    return _SeqStructuredModel(messages=iter(steps), outputs=outputs)


def test_invalid_structured_answer_is_retried():
    bad = {"kind": "number", "value_gp": None, "value_percent": None, "items": [], "summary": "x"}
    good = MarketAnswer(kind="number", value_gp=187726, value_percent=None, items=[], summary="ok")
    agent = build_agent(_text_model([bad, good]), FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t11")
    assert a is not None and a.value_gp == 187726


def test_fallback_gives_up_and_ask_returns_none():
    bad = {"kind": "number", "value_gp": None, "value_percent": None, "items": [], "summary": "x"}
    agent = build_agent(_text_model([bad, RuntimeError("boom")]), FixturePriceSource(FIXTURE_DIR))
    assert ask(agent, "margin of bond?", thread_id="t12") is None


def _cli_out(monkeypatch, capsys, tmp_path, result):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "default_model", lambda: None)
    monkeypatch.setattr(cli, "build_agent", lambda *a, **k: None)
    monkeypatch.setattr(cli, "get_source", lambda: None)
    monkeypatch.setattr(cli, "ask", lambda *a, **k: result)
    assert cli.main(["q"]) == 0
    return capsys.readouterr().out


def _ma(**kw):
    base = dict(value_gp=None, value_percent=None, items=[], summary="S")
    base.update(kw)
    return MarketAnswer(**base)


def test_cli_prints_by_kind(monkeypatch, capsys, tmp_path):
    out = _cli_out(monkeypatch, capsys, tmp_path, _ma(kind="percent", value_percent=-2.5))
    assert out.splitlines() == ["S", "-2.5%"]
    out = _cli_out(monkeypatch, capsys, tmp_path, _ma(kind="list", items=["Shark", "Bass"]))
    assert out.splitlines() == ["S", "Shark, Bass"]
    out = _cli_out(monkeypatch, capsys, tmp_path, _ma(kind="number", value_gp=1234))
    assert out.splitlines() == ["S", "1,234"]


def test_cli_refusal_prints_summary_only(monkeypatch, capsys, tmp_path):
    out = _cli_out(monkeypatch, capsys, tmp_path,
                   _ma(kind="refusal", items=["Shark"], value_gp=5))
    assert out.splitlines() == ["S"]


def test_cli_no_answer(monkeypatch, capsys, tmp_path):
    out = _cli_out(monkeypatch, capsys, tmp_path, None)
    assert out.strip() == "No answer (the run stopped before a final answer)."


def test_answer_may_leave_out_the_fields_that_do_not_apply():
    # how qwen3:8b answers: no empty fields, and the number as text
    steps = [AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="", tool_calls=[
                 call("MarketAnswer", kind="number", value_gp="187726", summary="ok")])]
    agent = build_agent(FakeModel(messages=iter(steps)), FixturePriceSource(FIXTURE_DIR))
    a = ask(agent, "margin of bond?", thread_id="t13")
    assert (a.value_gp, a.value_percent, a.items) == (187726, None, [])


def test_every_item_tool_calls_its_input_item(tmp_path):
    from osrs_agent.tools import make_tools

    for t in make_tools(FixturePriceSource(FIXTURE_DIR), tmp_path / "wl.json"):
        assert t.name == "top_margins" or "item" in t.args


def test_filling_in_the_form_never_thinks():
    # With thinking on, qwen3.5 thought until its context was full here and returned nothing.
    # The answer already exists in words at this point, so there is nothing to think about.
    thought = []

    class Thinker(FakeModel):
        reasoning: bool | None = True

        def with_structured_output(self, schema, **kwargs):
            thought.append(self.reasoning)
            return super().with_structured_output(schema, **kwargs)

    plain = script_text(
        [call("flip_margin", item="Old school bond")], "The flip margin is 187,726.",
        MarketAnswer(kind="number", value_gp=187726, summary="ok"))
    fake = Thinker(messages=plain.messages, structured=plain.structured)
    a = ask(build_agent(fake, FixturePriceSource(FIXTURE_DIR)), "margin of bond?", thread_id="t14")
    assert a.value_gp == 187726
    assert thought == [False]
    assert fake.reasoning is True  # only this one step


def test_a_garbled_tool_call_is_retried():
    # qwen3.5:9b, 2026-12-26: Ollama answers 500 when it cannot read the tool call the model wrote
    steps = [AIMessage(content="", tool_calls=[call("flip_margin", item="Old school bond")]),
             AIMessage(content="", tool_calls=answer(kind="number", value_gp=187726, summary="ok"))]
    model = FlakyFakeModel(messages=iter(steps), error_code=500,
                           error_text="expected element type <function> but have <parameter>")
    a = ask(build_agent(model, FixturePriceSource(FIXTURE_DIR)), "margin of bond?", thread_id="t15")
    assert a is not None and a.value_gp == 187726


def test_the_form_cannot_leave_its_value_out():
    # qwen3.5:9b wrote {"kind": "percent", "summary": "2.0"} when the value was optional
    from osrs_agent.agent import FORM

    kinds = {}
    for shape in FORM["anyOf"]:
        assert shape["required"] == list(shape["properties"])
        kinds[shape["properties"]["kind"]["const"]] = [
            f for f in shape["properties"] if f not in ("kind", "summary")]
    assert kinds == {"number": ["value_gp"], "percent": ["value_percent"], "time": ["value_time"],
                     "list": ["items"], "refusal": []}


def test_asking_a_tool_the_same_thing_twice_goes_straight_to_the_answer():
    # qwen3.5:4b without thinking asked flip_margin the same thing until the call limit ended the run
    same = [call("flip_margin", item="Old school bond")]
    fake = script(same, [call("find_item", item="Old school bond")],
                  [call("flip_margin", item="Old school bond")])
    fake.structured = {"kind": "number", "value_gp": 187726, "summary": "ok"}
    agent = build_agent(fake, FixturePriceSource(FIXTURE_DIR))
    res = agent.invoke({"messages": [{"role": "user", "content": "margin of bond?"}]},
                       {"configurable": {"thread_id": "t16"}})
    assert res["structured_response"].value_gp == 187726
    assert [m.name for m in res["messages"] if isinstance(m, ToolMessage)] == [
        "flip_margin", "find_item", "MarketAnswer"]


def test_the_same_tool_call_in_a_later_question_is_not_a_repeat():
    fake = script([call("flip_margin", item="Old school bond")],
                  answer(kind="number", value_gp=187726, summary="ok"),
                  [call("flip_margin", item="Old school bond")],
                  answer(kind="number", value_gp=187726, summary="again"))
    agent = build_agent(fake, FixturePriceSource(FIXTURE_DIR))
    ask(agent, "margin of bond?", thread_id="t17")
    assert ask(agent, "and now?", thread_id="t17").summary == "again"
    seen = agent.get_state({"configurable": {"thread_id": "t17"}}).values["messages"]
    assert [m.name for m in seen if isinstance(m, ToolMessage)].count("flip_margin") == 2
