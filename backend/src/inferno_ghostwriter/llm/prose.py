"""Finished text from a model, never its working notes.

Calls that write prose run with no tools. Now and then the model still tries to use one (to run the code it is
about to show, say) and, having no tool to call, types the call out as text: ``<invoke name="Bash">...``. That
reply is a request nobody will answer, not a post, so it must never replace one.
"""

from __future__ import annotations

import logging
import re

from inferno_ghostwriter.llm.base import LLM, LLMError, OnDelta, OnReset, SystemBlock, UsageSink

log = logging.getLogger(__name__)

NO_TOOLS = (
    "You have no tools here: you cannot run code, open files or search, and nobody will answer a tool call. "
    "Reply once, with the complete finished text and nothing else. Where you would have run code to check a "
    "number, work it out yourself or word it so it does not depend on the exact result."
)
RETRY = "Your last attempt was thrown away because it contained tool calls instead of the finished text. Write the text itself."

_FENCED_RE = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[`~]*[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_TOOL_CALL_RE = re.compile(r"<(?:antml:)?(?:function_calls\s*>|invoke\s+name\s*=|parameter\s+name\s*=)", re.IGNORECASE)


def has_tool_call(text: str) -> bool:
    """A tool call typed out as prose. One shown as code (a post about tool use) is fine."""
    return bool(_TOOL_CALL_RE.search(_INLINE_CODE_RE.sub("", _FENCED_RE.sub("", text))))


async def write_prose(
    llm: LLM,
    *,
    task: str,
    system: list[SystemBlock],
    prompt: str,
    effort: str,
    max_tokens: int = 64000,
    on_delta: OnDelta | None = None,
    on_reset: OnReset | None = None,
    usage: UsageSink | None = None,
    source: str = "",
) -> str:
    """``llm.text`` for text the author will read: a reply with typed-out tool calls is asked for once more, then refused.

    ``source`` is the passage being rewritten; when it holds such markup itself, the reply may too.
    """
    prompt = f"{prompt}\n\n{NO_TOOLS}"
    text = await llm.text(
        task=task, system=system, prompt=prompt, effort=effort, max_tokens=max_tokens, on_delta=on_delta, on_reset=on_reset, usage=usage
    )
    if not has_tool_call(text) or has_tool_call(source):
        return text
    log.warning("The %s reply contained typed-out tool calls; asking once more", task)
    if on_reset is not None:
        await on_reset()
    else:
        on_delta = None  # the preview only grows, so a second take must not be added to the first
    text = await llm.text(
        task=task,
        system=system,
        prompt=f"{prompt} {RETRY}",
        effort=effort,
        max_tokens=max_tokens,
        on_delta=on_delta,
        on_reset=on_reset,
        usage=usage,
    )
    if has_tool_call(text):
        raise LLMError(f"Claude tried to use tools instead of writing during {task}. Try again.")
    return text
