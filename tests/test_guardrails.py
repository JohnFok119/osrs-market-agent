import json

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


def test_cap_ends_cleanly(tmp_path):
    model = script(*[[call("get_volume", item="Shark")] for _ in range(12)])
    agent, _ = wl_agent(model, tmp_path)
    calls = []
    orig = model._generate

    def counting(*a, **k):
        calls.append(1)
        return orig(*a, **k)

    object.__setattr__(model, "_generate", counting)
    assert ask(agent, "volume?", thread_id="c") is None
    assert 0 < len(calls) <= 8


def test_tool_cap_ends_cleanly(tmp_path):
    from osrs_agent.trace import TraceHandler

    model = script(*[[call("get_volume", item="Shark")] for _ in range(10)])
    agent, _ = wl_agent(model, tmp_path)
    trace = TraceHandler(dir=tmp_path / "traces", run_id="cap")
    assert ask(agent, "volume?", thread_id="t", callbacks=[trace]) is None
    events = [json.loads(line) for line in trace.path.read_text().splitlines()]
    ran = [e for e in events if e["event"] == "tool_start"]
    assert 0 < len(ran) <= 6
    assert len(ran) == 6
