"""One chat turn: ask the model, run the tools it calls through /mcp, give it the results, repeat.

At most MAX_STEPS model calls per turn; the last one may not call tools, so it has to answer in words.
Yields events for the browser as they happen, and fills in `turn` for saving afterwards.
"""
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from app.genie import prompt
from app.genie.llm import Completion, TextDelta
from app.genie.mcp_client import CART_TOOLS, McpToolClient

MAX_STEPS = 8
TRACE_SUMMARY_CHARS = 300
TOO_MANY_STEPS = "I stopped there because that took too many steps. Tell me what you'd like next."
NO_ANSWER = "Sorry, I didn't get an answer this time. Please try again."


@dataclass
class Turn:
    texts: list[str] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)  # the trace the user sees
    llm_calls: list[dict] = field(default_factory=list)  # model, tokens and time of each model call

    @property
    def text(self) -> str:
        return "\n\n".join(t for t in self.texts if t.strip()).strip()


def _arguments(raw: str):
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else raw
    except ValueError:
        return raw


async def run_turn(llm, tools: McpToolClient, specs: list[dict], messages: list[dict], turn: Turn
                   ) -> AsyncIterator[tuple[str, dict]]:
    for step in range(MAX_STEPS):
        last = step == MAX_STEPS - 1
        step_text, completion = [], None
        async for item in llm.stream(messages, specs, tool_choice="none" if last else None):
            if isinstance(item, TextDelta):
                if not step_text and turn.text:
                    yield "text", {"delta": "\n\n"}
                step_text.append(item.text)
                yield "text", {"delta": item.text}
            elif isinstance(item, Completion):
                completion = item
        if completion is None:
            break
        turn.texts.append("".join(step_text))
        turn.llm_calls.append({"model": completion.model, "input_tokens": completion.input_tokens,
                               "output_tokens": completion.output_tokens, "ms": completion.ms})
        if not completion.tool_calls:
            break
        if last:  # the model ignored tool_choice "none": don't run anything more
            turn.texts.append(TOO_MANY_STEPS)
            yield "text", {"delta": "\n\n" + TOO_MANY_STEPS}
            break
        messages.append({"role": "assistant", "content": completion.text or None,
                         "tool_calls": [c.as_message_part() for c in completion.tool_calls]})
        for call in completion.tool_calls:
            yield "tool_call", {"id": call.id, "name": call.name, "arguments": _arguments(call.arguments)}
            started = time.perf_counter()
            outcome = await tools.call(call.name, call.arguments)
            entry = {"id": call.id, "name": call.name, "arguments": _arguments(call.arguments), "ok": outcome.ok,
                     "code": outcome.code, "summary": outcome.summary[:TRACE_SUMMARY_CHARS],
                     "ms": int((time.perf_counter() - started) * 1000)}
            turn.tools.append(entry)
            yield "tool_result", entry
            if call.name in CART_TOOLS:
                yield "cart_updated", {}
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": prompt.tool_result_text(outcome.data)})
    if not turn.text:
        turn.texts.append(NO_ANSWER)
        yield "text", {"delta": NO_ANSWER}
