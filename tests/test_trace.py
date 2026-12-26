import json

from agent_helpers import wl_agent
from fake_model import answer, call, script
from osrs_agent.agent import ask
from osrs_agent.trace import TraceHandler


def test_trace_has_one_line_per_tool_call(tmp_path):
    model = script(
        [call("get_volume", item="Shark")],
        [call("flip_margin", item="Shark")],
        answer(kind="refusal", summary="x"),
    )
    agent, _ = wl_agent(model, tmp_path)
    h = TraceHandler(dir=tmp_path / "traces", run_id="r1")
    ask(agent, "q", thread_id="t", callbacks=[h])
    lines = [json.loads(x) for x in h.path.read_text().splitlines()]
    starts = [x for x in lines if x["event"] == "tool_start"]
    assert [s["tool"] for s in starts] == ["get_volume", "flip_margin"]
    assert len([x for x in lines if x["event"] == "tool_end"]) == 2


def test_tokens_are_added_up_over_all_model_calls(tmp_path):
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, LLMResult

    from osrs_agent.eval import tokens_from_trace

    h = TraceHandler(dir=tmp_path, run_id="r2")
    for used in ({"input_tokens": 100, "output_tokens": 7, "total_tokens": 107}, None,
                 {"input_tokens": 130, "output_tokens": 5, "total_tokens": 135}):
        msg = AIMessage("x", usage_metadata=used)
        h.on_llm_end(LLMResult(generations=[[ChatGeneration(message=msg)]]))
    assert tokens_from_trace(h.path) == (230, 12)
    assert tokens_from_trace(tmp_path / "none.jsonl") == (0, 0)
