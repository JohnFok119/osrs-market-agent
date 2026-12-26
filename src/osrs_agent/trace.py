"""JSON-lines trace of model and tool calls."""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from langchain_core.callbacks.base import BaseCallbackHandler


class TraceHandler(BaseCallbackHandler):
    def __init__(self, dir: Path = Path("traces"), run_id: str | None = None):
        self.run_id = run_id or uuid.uuid4().hex
        dir = Path(dir)
        dir.mkdir(parents=True, exist_ok=True)
        self.path = dir / f"{self.run_id}.jsonl"

    def _write(self, event: str, **fields) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"event": event, "ts": time.time(), **fields}, default=str) + "\n")

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self._write("chat_model_start", messages=len(messages[0]) if messages else 0)

    def on_llm_end(self, response, **kwargs):
        gens = [g for batch in response.generations for g in batch]
        msg = getattr(gens[0], "message", None) if gens else None
        usage = getattr(msg, "usage_metadata", None) or {}
        self._write("llm_end", generations=len(gens),
                    tokens_in=usage.get("input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0),
                    text=getattr(msg, "content", None) if msg is not None else None,
                    tool_calls=getattr(msg, "tool_calls", None) if msg is not None else None)

    def on_tool_start(self, serialized, input_str, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name")
        self._write("tool_start", tool=name, input=input_str)

    def on_tool_end(self, output, **kwargs):
        self._write("tool_end", output=str(getattr(output, "content", output)))
