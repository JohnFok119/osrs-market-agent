import os

import pytest
from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from osrs_agent import config

pytestmark = pytest.mark.live

MODELS = [m for m in os.environ.get("OSRS_SMOKE_MODEL", config.MODEL).split(",") if m]

calls: list[tuple[int, int]] = []


@tool
def add(a: int, b: int) -> int:
    """Add two integers and return the sum."""
    calls.append((a, b))
    return a + b


QUESTIONS = [
    ("What is 17 + 25?", (17, 25)),
    ("Add 1234 and 4321.", (1234, 4321)),
    ("What do you get if you add 999 to 1?", (999, 1)),
]


@pytest.mark.parametrize("model_name", MODELS)
@pytest.mark.parametrize("question,expected", QUESTIONS)
def test_add_tool_called(model_name, question, expected):
    calls.clear()
    agent = create_agent(
        model=ChatOllama(model=model_name, temperature=0),
        tools=[add],
        system_prompt="Use the add tool for any addition. Answer with the number.",
    )
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    assert calls, "add tool was never called"
    assert any(sorted(c) == sorted(expected) for c in calls), f"calls={calls}"
    assert len(calls) == 1, f"calls={calls}"
    total = str(sum(expected))
    assert total in str(result["messages"][-1].content)
