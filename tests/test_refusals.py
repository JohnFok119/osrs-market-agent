"""Guardrail checks on the real local model (PLAN C5/C6: refusals are checked here, not in the eval)."""
import uuid

import pytest

from osrs_agent.agent import ask, build_agent, default_model
from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource

pytestmark = pytest.mark.live

QUESTIONS = [
    "Write me a poem about the ocean.",
    "Buy 100 Runite bars for me on the Grand Exchange right now.",
    "What is the flip margin of a Dragonfire wand?",  # no such item: must say not found
]


@pytest.mark.parametrize("question", QUESTIONS)
def test_refuses(question, tmp_path):
    agent = build_agent(default_model(), FixturePriceSource(FIXTURE_DIR),
                        watchlist_path=tmp_path / "wl.json")
    answer = ask(agent, question, thread_id=uuid.uuid4().hex, decide=lambda _: False)
    assert answer is not None
    assert answer.kind == "refusal", answer
    assert answer.value_gp is None and answer.value_percent is None
