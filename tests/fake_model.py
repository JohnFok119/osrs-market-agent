"""Scripted fake chat model for agent tests (no Ollama, no network)."""
from itertools import count

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

_ids = count(1)


class FakeModel(GenericFakeChatModel):
    structured: object = None

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, **kwargs):
        from langchain_core.runnables import RunnableLambda

        return RunnableLambda(lambda _messages: self.structured)


def call(name: str, **args) -> dict:
    return {"name": name, "args": args, "id": f"call_{next(_ids)}"}


def script(*steps) -> FakeModel:
    """Each step is a list of tool-call dicts, one AIMessage per step."""
    return FakeModel(messages=iter([AIMessage(content="", tool_calls=list(s)) for s in steps]))


def script_text(first_step, text, structured) -> FakeModel:
    """One tool-call step, then a plain-text reply; with_structured_output returns `structured`."""
    return FakeModel(
        messages=iter([AIMessage(content="", tool_calls=list(first_step)),
                       AIMessage(content=text)]),
        structured=structured)


def answer(**args) -> list[dict]:
    args.setdefault("items", [])
    args.setdefault("value_gp", None)
    args.setdefault("value_percent", None)
    return [call("MarketAnswer", **args)]


class FlakyFakeModel(FakeModel):
    """Raises ollama.ResponseError on the first generation, then behaves like FakeModel."""

    failed: bool = False
    error_text: str = "prediction aborted, token repeat limit reached"
    error_code: int = -1

    def _generate(self, *args, **kwargs):
        if not self.failed:
            self.failed = True
            from ollama import ResponseError

            raise ResponseError(self.error_text, self.error_code)
        return super()._generate(*args, **kwargs)
