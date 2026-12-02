"""The market agent: a create_agent graph with structured answers and guardrails."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Literal
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware, HumanInTheLoopMiddleware, ModelCallLimitMiddleware, ModelResponse)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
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


class StructuredAnswerFallback(AgentMiddleware):
    """Force a MarketAnswer when the model answers in plain text.

    ChatOllama ignores tool_choice, so ToolStrategy cannot force the final tool call.
    When the model replies without any tool call, re-ask with constrained decoding
    (json_schema) and return the result as if it were a MarketAnswer tool call.
    """

    def wrap_model_call(self, request, handler):
        response = handler(request)
        if response.structured_response is not None or not response.result:
            return response
        ai = response.result[-1]
        if not isinstance(ai, AIMessage) or ai.tool_calls:
            return response
        system = SystemMessage(request.system_prompt or SYSTEM_PROMPT)
        prompt = [system, *request.messages, ai, HumanMessage(
            "Return your final answer as a MarketAnswer. "
            "Copy numbers exactly from the tool results above.")]
        parsed = request.model.with_structured_output(
            MarketAnswer, method="json_schema").invoke(prompt)
        if not isinstance(parsed, MarketAnswer):
            parsed = MarketAnswer.model_validate(parsed)
        call_id = f"fallback_{uuid4().hex[:12]}"
        tool_call = {"name": "MarketAnswer", "args": parsed.model_dump(), "id": call_id}
        return ModelResponse(
            result=[
                AIMessage(content=ai.content, tool_calls=[tool_call]),
                ToolMessage(content=f"Returning structured response: {parsed}",
                            tool_call_id=call_id, name="MarketAnswer"),
            ],
            structured_response=parsed,
        )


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
            StructuredAnswerFallback(),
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
