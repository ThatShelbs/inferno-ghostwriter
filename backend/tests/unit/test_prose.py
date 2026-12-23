"""Tool calls a model types out as text must never become a post."""

from __future__ import annotations

from typing import Any

import pytest

from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.llm import LLMError
from inferno_ghostwriter.llm.prose import NO_TOOLS, has_tool_call, write_prose

LEAK = '\n<invoke name="Bash">\n<parameter name="command">python -c "print(1)"</parameter>\n</invoke>'


class Scripted(FakeLLM):
    def __init__(self, *replies: str) -> None:
        super().__init__()
        self.replies = list(replies)

    async def text(self, *, on_delta: Any = None, **kwargs: Any) -> str:  # type: ignore[override]
        self.calls.append({"kind": "text", **kwargs})
        reply = self.replies.pop(0)
        if on_delta:
            await on_delta(reply)
        return reply


def test_finds_typed_out_tool_calls_but_not_code_about_them() -> None:
    assert has_tool_call(LEAK)
    assert has_tool_call("<function_calls>")
    assert has_tool_call(f"# A post\n\n```python\nx = 1\n```\n{LEAK}")
    assert not has_tool_call(f"# How tool use looks\n\n```xml{LEAK}\n```\n\nThe `<invoke name=...>` tag starts it.")
    assert not has_tool_call("Functions invoke other functions, and x < invoke is just maths.")


async def test_asks_once_more_and_clears_the_preview() -> None:
    llm = Scripted(LEAK, "# The post")
    shown: list[str] = []

    async def delta(text: str) -> None:
        shown.append(text)

    async def reset() -> None:
        shown.clear()

    text = await write_prose(llm, task="revision", system=[], prompt="Revise.", effort="high", on_delta=delta, on_reset=reset)

    assert text == "# The post" and shown == ["# The post"]
    assert len(llm.calls) == 2 and all(NO_TOOLS in c["prompt"] for c in llm.calls)


async def test_gives_up_after_the_second_leak_and_allows_markup_from_the_source() -> None:
    with pytest.raises(LLMError, match="tried to use tools"):
        await write_prose(Scripted(LEAK, LEAK), task="draft", system=[], prompt="Write.", effort="high")
    llm = Scripted(LEAK)
    assert await write_prose(llm, task="passage rewrite", system=[], prompt="Fix.", effort="low", source=LEAK) == LEAK
