import json

from langgraph.checkpoint.memory import InMemorySaver

from agent_helpers import wl_agent
from fake_model import answer, call, script
from osrs_agent.agent import ask


def _add_script():
    return script(
        [call("add_to_watchlist", item="Shark")],
        answer(kind="refusal", summary="done"),
    )


def test_approve_writes_watchlist(tmp_path):
    agent, wl = wl_agent(_add_script(), tmp_path)
    seen = []
    ask(agent, "watch sharks", thread_id="a", decide=lambda r: seen.append(r) or True)
    assert seen and seen[0]["name"] == "add_to_watchlist"
    assert "Shark" in json.loads(wl.read_text())


def test_reject_does_not_write(tmp_path):
    agent, wl = wl_agent(_add_script(), tmp_path)
    ask(agent, "watch sharks", thread_id="b", decide=lambda r: False)
    assert not wl.exists()


def test_model_call_cap_ends_cleanly(tmp_path):
    from langchain.agents import create_agent
    from langchain.agents.middleware import ModelCallLimitMiddleware
    from osrs_agent.agent import MarketAnswer
    from osrs_agent.tools import make_tools
    from langchain.agents.structured_output import ToolStrategy
    from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource

    model = script(*[[call("get_volume", item="Shark")] for _ in range(12)])
    # only the model-call limit is installed, so nothing else can stop the run
    agent = create_agent(
        model, tools=make_tools(FixturePriceSource(FIXTURE_DIR)),
        response_format=ToolStrategy(MarketAnswer),
        middleware=[ModelCallLimitMiddleware(run_limit=3, exit_behavior="end")],
        checkpointer=InMemorySaver())
    calls = []
    orig = model._generate

    def counting(*a, **k):
        calls.append(1)
        return orig(*a, **k)

    object.__setattr__(model, "_generate", counting)
    res = agent.invoke({"messages": [{"role": "user", "content": "volume?"}]},
                       {"configurable": {"thread_id": "c"}})
    assert len(calls) == 3
    assert res.get("structured_response") is None
    assert "Model call limits exceeded" in res["messages"][-1].content


def test_tool_cap_ends_cleanly(tmp_path):
    from osrs_agent.trace import TraceHandler

    model = script(*[[call("get_volume", item="Shark")] for _ in range(10)])
    agent, _ = wl_agent(model, tmp_path)
    trace = TraceHandler(dir=tmp_path / "traces", run_id="cap")
    assert ask(agent, "volume?", thread_id="t", callbacks=[trace]) is None
    events = [json.loads(line) for line in trace.path.read_text().splitlines()]
    ran = [e for e in events if e["event"] == "tool_start"]
    assert len(ran) == 6
