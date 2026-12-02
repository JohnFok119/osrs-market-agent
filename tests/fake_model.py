"""Scripted fake chat model for agent tests (no Ollama, no network)."""
from itertools import count

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

_ids = count(1)


class FakeModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name: str, **args) -> dict:
    return {"name": name, "args": args, "id": f"call_{next(_ids)}"}


def script(*steps) -> FakeModel:
    """Each step is a list of tool-call dicts, one AIMessage per step."""
    return FakeModel(messages=iter([AIMessage(content="", tool_calls=list(s)) for s in steps]))


def answer(**args) -> list[dict]:
    args.setdefault("items", [])
    return [call("MarketAnswer", **args)]
