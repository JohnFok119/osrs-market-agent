"""What the command line prints for each kind of answer."""
import pytest

import osrs_agent.cli as cli
from osrs_agent.agent import MarketAnswer


@pytest.mark.parametrize("fields,printed", [
    # value_gp holds prices and trade counts alike, so the unit is left to the summary
    (dict(kind="number", value_gp=1234567), "1,234,567"),
    (dict(kind="percent", value_percent=2.5), "2.5%"),
    (dict(kind="time", value_time="2026-12-18 13:00"), "2026-12-18 13:00 UTC"),
    (dict(kind="time", value_time="2026-12-18 13:00 UTC"), "2026-12-18 13:00 UTC"),
    (dict(kind="time", value_time="2026-12-18T13:00:00Z"), "2026-12-18T13:00:00Z"),
    (dict(kind="time", value_time="2026-12-18 13:00-05:00"), "2026-12-18 13:00-05:00"),
    (dict(kind="list", items=["Shark", "Coal"]), "Shark, Coal"),
])
def test_printed_answer(monkeypatch, capsys, fields, printed):
    monkeypatch.setattr(cli, "build_agent", lambda *a: None)
    monkeypatch.setattr(cli, "default_model", lambda: None)
    monkeypatch.setattr(cli, "get_source", lambda: None)
    monkeypatch.setattr(cli, "TraceHandler", lambda: None)
    monkeypatch.setattr(cli, "ask", lambda *a, **kw: MarketAnswer(summary="In words.", **fields))
    assert cli.main(["question"]) == 0
    assert capsys.readouterr().out.splitlines() == ["In words.", printed]
