"""The market agent: a create_agent graph with structured answers and guardrails."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Literal
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware, HumanInTheLoopMiddleware, ModelCallLimitMiddleware, ModelResponse,
    ToolCallLimitMiddleware)
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from ollama import ResponseError
from pydantic import BaseModel, Field, model_validator

from osrs_agent import config
from osrs_agent.tools import make_tools

ANSWER_SHAPE = (
    "Answer shape: gp amounts and counts (margin, price, profit, volume) -> kind number with value_gp; percentages (ROI, price change) -> kind percent with value_percent; when something happened -> kind time with value_time copied from the tool; rankings -> kind list with items (item names only); not found, off-topic or trade requests -> kind refusal.")

SYSTEM_PROMPT = """You answer Old School RuneScape Grand Exchange market questions only.
Rules:
- Anything that is not an OSRS Grand Exchange market question: answer with kind "refusal".
- You only advise. Never claim to buy, sell or place trades. If asked to trade, answer kind "refusal".
- Always get numbers from tools. Never do arithmetic yourself.
- The buy price is the instant-sell price (low); the sell price is the instant-buy price (high).
- Flip margin, ROI and profit for a full buy limit come from the flip_margin tool.
- Questions about a graph (highest, lowest, biggest rise or drop, and when) come from the
  price_graph tool; amounts traded over a time range come from the volume_graph tool.
- How much a price changed: with a graph open, or a graph or chart named in the question, use
  price_graph. Otherwise use price_change with the number of days.
- If a line says which graph the visitor has open, "it" and "this" mean that item, and use that
  time range unless the question names another.
- Give tools the full item name, with any part in brackets: "(4)" in "Super restore(4)" is part of
  the name.
- If find_item or any tool says "not found", answer kind "refusal", say the item was not found and
  list the suggestions. Never guess another item.
- Lists keep the order the tool returned.
- Copy numbers exactly from tool results into your answer, minus sign included: a drop of -4.2 is
  -4.2, not 4.2.
- """ + ANSWER_SHAPE


class MarketAnswer(BaseModel):
    """The final answer to a market question."""

    kind: Literal["number", "percent", "time", "list", "refusal"] = Field(
        description="number for a gp amount, percent for a percentage, time for when something "
        "happened, list for item names, "
        "refusal when you cannot or will not answer")
    # unused fields may be left out: some models (qwen3:8b) never fill in what does not apply
    value_gp: int | None = Field(
        default=None,
        description="The exact whole-number answer copied from a tool result: a gp amount OR a count "
        "such as trade volume. Required when kind is number.")
    value_percent: float | None = Field(
        default=None,
        description="Required when kind is percent.")
    value_time: str | None = Field(
        default=None,
        description="Required when kind is time. Copied from a tool result, like "
        "2026-01-31 18:00.")
    items: list[str] = Field(
        default_factory=list,
        description="Required when kind is list. Item names in the order the tool returned them "
        "(or suggestions on refusal).")
    summary: str = Field(description="one sentence answer")

    @model_validator(mode="after")
    def _required_field_present(self):
        if self.kind == "number" and self.value_gp is None:
            raise ValueError("kind is number but value_gp is missing")
        if self.kind == "percent" and self.value_percent is None:
            raise ValueError("kind is percent but value_percent is missing")
        if self.kind == "time" and not self.value_time:
            raise ValueError("kind is time but value_time is missing")
        if self.kind == "list" and not self.items:
            raise ValueError("kind is list but items is empty")
        if self.kind == "refusal":  # small models fill required fields with 0; a refusal has no value
            self.value_gp = None
            self.value_percent = None
            self.value_time = None
        return self


def _form(kind: str, **value) -> dict:
    fields = {"kind": {"const": kind}, **value, "summary": {"type": "string"}}
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


# MarketAnswer as the model has to fill it in when its output is held to a schema: one shape per
# kind, value included. In MarketAnswer itself the values are optional, and qwen3.5:9b left them out.
FORM = {"anyOf": [
    _form("number", value_gp={"type": "integer"}),
    _form("percent", value_percent={"type": "number"}),
    _form("time", value_time={"type": "string"}),
    _form("list", items={"type": "array", "items": {"type": "string"}, "minItems": 1}),
    _form("refusal"),
]}


def _repeats(ai: AIMessage, messages: list) -> bool:
    """True when every tool call asks what was already asked since the visitor's last question."""
    def key(c: dict) -> tuple:
        return c["name"], json.dumps(c["args"], sort_keys=True)

    asked = set()
    for m in messages:
        if isinstance(m, HumanMessage):
            asked.clear()
        elif isinstance(m, AIMessage):
            asked.update(key(c) for c in m.tool_calls)
    return bool(ai.tool_calls) and all(
        c["name"] != "MarketAnswer" and key(c) in asked for c in ai.tool_calls)


def _find_text_tool_call(text: str, tool_names: set[str]) -> dict | None:
    """First JSON object in text that looks like a tool call for one of tool_names."""
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = decoder.raw_decode(text[m.start():])
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("name") not in tool_names:
            continue
        args = obj.get("arguments", obj.get("parameters"))
        if isinstance(args, dict):
            return {"name": obj["name"], "args": args,
                    "id": f"recovered_{uuid4().hex[:12]}", "type": "tool_call"}
    return None


def _parse_inline(text: str) -> MarketAnswer | None:
    """Try to read a MarketAnswer out of the model's plain-text reply."""
    candidates = []
    tagged = re.search(r"<MarketAnswer>(.*?)</MarketAnswer>", text, re.DOTALL)
    if tagged:
        candidates.append(tagged.group(1))
    braces = re.search(r"\{.*\}", text, re.DOTALL)
    if braces:
        candidates.append(braces.group(0))
    for cand in candidates:
        try:
            m = re.search(r"\{.*\}", cand, re.DOTALL)
            data = json.loads(m.group(0) if m else cand)
            data.setdefault("summary", "")
            return MarketAnswer.model_validate(data)
        except Exception:
            continue
    return None


def default_model(seed: int | None = None):
    """seed: override config.SEED, so repeated eval runs sample differently."""
    from langchain_ollama import ChatOllama

    import os

    reasoning = os.environ.get("OSRS_REASONING")
    return ChatOllama(
        model=os.environ.get("OSRS_MODEL", config.MODEL),
        temperature=config.TEMPERATURE,
        top_p=config.TOP_P,
        top_k=config.TOP_K,
        num_ctx=config.NUM_CTX,
        seed=config.SEED if seed is None else seed,
        reasoning=None if reasoning is None else reasoning == "1",
    )


_MAX_TURN_RETRIES = 2


class StructuredAnswerFallback(AgentMiddleware):
    """Force a MarketAnswer when the model answers in plain text or asks a tool the same thing twice.

    ChatOllama ignores tool_choice, so ToolStrategy cannot force the final tool call.
    When the model replies without any tool call, or only repeats calls whose results it already
    has, re-ask with constrained decoding (json_schema) and return the result as if it were a
    MarketAnswer tool call.
    """

    def wrap_model_call(self, request, handler):
        empty_nudge = HumanMessage(
            "Use the tools to answer the question, then give your final answer.")
        no_tool_nudge = HumanMessage(
            "If this is an OSRS Grand Exchange market question, call the right tool first and "
            "never answer from memory. Otherwise answer with kind refusal.")
        tool_names = {n for t in request.tools
                      if (n := t.get("name") if isinstance(t, dict) else getattr(t, "name", None))
                      and n != "MarketAnswer"}
        req = request
        response = None
        for attempt in range(_MAX_TURN_RETRIES + 1):
            last = attempt == _MAX_TURN_RETRIES
            try:
                response = handler(req)
            except ResponseError as exc:
                # 500: Ollama could not read what the model wrote, such as a garbled tool call
                if ("repeat" not in str(exc).lower() and exc.status_code != 500) or last:
                    raise
                req = req.override(messages=[*req.messages, empty_nudge])
                continue
            tail = response.result[-1] if response.result else None
            if (response.structured_response is not None or not isinstance(tail, AIMessage)
                    or tail.tool_calls or last):
                break
            text_ = str(tail.content)
            if not text_.strip():
                nudge = empty_nudge
            elif (not any(isinstance(m, ToolMessage) for m in req.messages)
                  and _find_text_tool_call(text_, tool_names) is None):
                nudge = no_tool_nudge
            else:
                break
            req = req.override(messages=[*req.messages, nudge])
        if response.structured_response is not None or not response.result:
            return response
        ai = response.result[-1]
        if not isinstance(ai, AIMessage):
            return response
        repeats = _repeats(ai, request.messages)
        if ai.tool_calls and not repeats:
            return response
        parsed = None
        if not repeats:
            text = ai.content if isinstance(ai.content, str) else str(ai.content)
            recovered = _find_text_tool_call(text, tool_names)
            if recovered is not None:
                return ModelResponse(result=[AIMessage(content="", tool_calls=[recovered])])
            parsed = _parse_inline(text)
        if parsed is None:
            system = SystemMessage(request.system_prompt or SYSTEM_PROMPT)
            prompt = [system, *request.messages, *([] if repeats else [ai]), HumanMessage(
                "Return your final answer as a MarketAnswer. Copy numbers exactly from the tool "
                "results above, minus signs included. " + ANSWER_SHAPE)]
            # The answer is there in words and only has to be copied into the form. Left to think,
            # qwen3.5 thinks here until its context is full and returns nothing.
            model = request.model
            if hasattr(model, "reasoning"):
                model = model.model_copy(update={"reasoning": False})
            structured = model.with_structured_output(FORM, method="json_schema")
            for _attempt in range(2):
                try:
                    out = structured.invoke(prompt)
                    parsed = out if isinstance(out, MarketAnswer) else MarketAnswer.model_validate(out)
                    break
                except Exception as exc:
                    prompt = [*prompt, HumanMessage(
                        f"Your answer was invalid: {exc}. Put the number in the right field.")]
        if parsed is None:
            return response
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
            ToolCallLimitMiddleware(run_limit=6, exit_behavior="end"),
            StructuredAnswerFallback(),
        ],
        checkpointer=checkpointer or InMemorySaver(),
    )


def with_graph(question: str, graph: dict | None) -> str:
    """Tell the agent which graph the visitor is looking at: {"item": ..., "range": "7D"}."""
    if not graph:
        return question
    return f"[Graph open: {graph['item']}, time range {graph['range']}]\n{question}"


def ask(agent, question: str, *, thread_id: str, callbacks=None,
        decide: Callable[[dict], bool] | None = None,
        graph: dict | None = None) -> MarketAnswer | None:
    config_ = {"configurable": {"thread_id": thread_id}, "callbacks": callbacks or []}
    result = agent.invoke({"messages": [{"role": "user", "content": with_graph(question, graph)}]},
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
