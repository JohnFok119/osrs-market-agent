"""The market agent: a create_agent graph with structured answers and guardrails."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from osrs_agent import config
from osrs_agent.tools import make_tools

SYSTEM_PROMPT = """You answer Old School RuneScape Grand Exchange market questions only.
Rules:
- Anything that is not an OSRS Grand Exchange market question: answer with kind "refusal".
- You only advise. Never claim to buy, sell or place trades. If asked to trade, answer kind "refusal".
- Always get numbers from tools. Never do arithmetic yourself.
- The buy price is the instant-sell price (low); the sell price is the instant-buy price (high).
- Flip margin, ROI and profit for a full buy limit come from the flip_margin tool.
- If find_item or any tool says "not found", answer kind "refusal", say the item was not found and
  list the suggestions. Never guess another item.
- Lists keep the order the tool returned.
- Copy numbers exactly from tool results into your answer."""


class MarketAnswer(BaseModel):
    """The final answer to a market question."""

    kind: Literal["number", "percent", "list", "refusal"] = Field(
        description="number for a gp amount, percent for a percentage, list for item names, "
        "refusal when you cannot or will not answer")
    value_gp: int | None = Field(
        default=None,
        description="gp amount, copied exactly from a tool result; never computed by you")
    value_percent: float | None = Field(
        default=None,
        description="percentage, copied exactly from a tool result; never computed by you")
    items: list[str] = Field(
        default_factory=list,
        description="item names in the order the tool returned them (or suggestions on refusal)")
    summary: str = Field(description="one sentence answer")


def default_model():
    from langchain_ollama import ChatOllama

    return ChatOllama(model=config.MODEL, temperature=config.TEMPERATURE)


def build_agent(model, source, *, watchlist_path: Path | None = None, checkpointer=None):
    return create_agent(
        model,
        tools=make_tools(source, watchlist_path),
        system_prompt=SYSTEM_PROMPT,
        response_format=ToolStrategy(MarketAnswer),
        middleware=[
            ModelCallLimitMiddleware(run_limit=8, exit_behavior="end"),
            HumanInTheLoopMiddleware(
                interrupt_on={"add_to_watchlist": {"allowed_decisions": ["approve", "reject"]}}),
        ],
        checkpointer=checkpointer or InMemorySaver(),
    )


def ask(agent, question: str, *, thread_id: str, callbacks=None,
        decide: Callable[[dict], bool] | None = None) -> MarketAnswer | None:
    config_ = {"configurable": {"thread_id": thread_id}, "callbacks": callbacks or []}
    result = agent.invoke({"messages": [{"role": "user", "content": question}]},
                          config_, version="v2")
    while result.interrupts:
        decisions: list[dict[str, Any]] = []
        for intr in result.interrupts:
            for req in intr.value["action_requests"]:
                ok = decide(req) if decide is not None else False
                decisions.append({"type": "approve"} if ok else
                                 {"type": "reject", "message": "The user declined."})
        result = agent.invoke(Command(resume={"decisions": decisions}), config_, version="v2")
    value = result.value
    return value.get("structured_response") if isinstance(value, dict) else None
