"""Gemini through its OpenAI-compatible chat endpoint, streamed.

stream() yields TextDelta items as text arrives, then one Completion with the tool calls, token counts
and the model that answered. The main model is tried first; on 429 (rate limit), 503 (overloaded) or no
answer within the timeout, the same request goes to the fallback model. Once text has been shown, there
is no switching: the turn fails instead, so a reply never mixes two answers.

A model that failed rests for a while (REST_SECONDS) and is tried last until then, so one overloaded or
out-of-quota model doesn't add a 20-second wait to every step. The rest is kept per server process.

Errors never carry the API key, the URL or the provider's error text.
"""
import json
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import httpx2 as httpx

log = logging.getLogger("twiggy.genie")

RETRY_STATUSES = (429, 503)
REST_SECONDS = {"HTTP 429": 300, "HTTP 503": 60, "timeout": 60}  # quota errors rest longer
_resting_until: dict[str, float] = {}


def reset_rests() -> None:
    _resting_until.clear()


def _order(models: list[str]) -> list[str]:
    """Models not resting first, in their configured order; resting ones are still tried, last."""
    now = time.monotonic()
    return sorted(models, key=lambda m: _resting_until.get(m, 0) > now)


class LLMUnavailable(Exception):
    """The model can't answer right now. `reason` is for the server log only."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _TryFallback(Exception):
    pass


@dataclass
class TextDelta:
    text: str


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text, exactly as the model wrote it
    extra: dict = field(default_factory=dict)  # e.g. Gemini's thought signature, sent back unchanged

    def as_message_part(self) -> dict:
        return {"id": self.id, "type": "function", "function": {"name": self.name, "arguments": self.arguments},
                **self.extra}


@dataclass
class Completion:
    text: str
    tool_calls: list[ToolCall]
    model: str
    input_tokens: int
    output_tokens: int
    ms: int


class GeminiClient:
    def __init__(self, base_url: str, api_key: str, models: list[str], timeout_seconds: float = 20.0,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.models = [m for m in models if m]
        self.timeout = timeout_seconds
        self.transport = transport

    async def stream(self, messages: list[dict], tools: list[dict], tool_choice: str | None = None
                     ) -> AsyncIterator[TextDelta | Completion]:
        reasons = []
        for model in _order(self.models):
            shown_text = False
            try:
                async for item in self._stream_one(model, messages, tools, tool_choice):
                    if isinstance(item, TextDelta):
                        shown_text = True
                    yield item
                _resting_until.pop(model, None)
                return
            except _TryFallback as e:
                _resting_until[model] = time.monotonic() + REST_SECONDS.get(str(e), 60)
                if shown_text:
                    raise LLMUnavailable(f"{model}: {e} after text was shown") from None
                reasons.append(f"{model}: {e}")
                log.warning("LLM %s unavailable (%s); trying the next model", model, e)
        raise LLMUnavailable("; ".join(reasons) or "no model configured")

    async def _stream_one(self, model, messages, tools, tool_choice) -> AsyncIterator[TextDelta | Completion]:
        body = {"model": model, "messages": messages, "stream": True, "stream_options": {"include_usage": True}}
        if tools:
            body["tools"] = tools
            if tool_choice:
                body["tool_choice"] = tool_choice
        started = time.perf_counter()
        text, calls, usage = [], {}, {}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as http:
                async with http.stream("POST", self.url, json=body,
                                       headers={"Authorization": f"Bearer {self.api_key}"}) as r:
                    if r.status_code in RETRY_STATUSES:
                        raise _TryFallback(f"HTTP {r.status_code}")
                    if r.status_code != 200:
                        raise LLMUnavailable(f"{model}: HTTP {r.status_code}")
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        chunk = json.loads(data)
                        usage = chunk.get("usage") or usage
                        for choice in chunk.get("choices") or []:
                            delta = choice.get("delta") or {}
                            if delta.get("content"):
                                text.append(delta["content"])
                                yield TextDelta(delta["content"])
                            for part in delta.get("tool_calls") or []:
                                _merge_tool_call(calls, part)
        except httpx.TimeoutException:
            raise _TryFallback("timeout") from None
        except httpx.TransportError as e:
            raise LLMUnavailable(f"{model}: {type(e).__name__}") from None
        except (ValueError, KeyError, TypeError) as e:  # a reply we can't read
            raise LLMUnavailable(f"{model}: unreadable reply ({type(e).__name__})") from None
        yield Completion(
            text="".join(text),
            tool_calls=[ToolCall(id=c["id"] or f"call_{i}", name=c["name"], arguments=c["arguments"] or "{}",
                                 extra=c["extra"]) for i, c in sorted(calls.items())],
            model=model,
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            ms=int((time.perf_counter() - started) * 1000),
        )


def _merge_tool_call(calls: dict, part: dict) -> None:
    """Tool calls may arrive whole (Gemini) or in pieces (OpenAI style); both are merged by index."""
    index = part.get("index", len(calls))
    call = calls.setdefault(index, {"id": "", "name": "", "arguments": "", "extra": {}})
    call["id"] = part.get("id") or call["id"]
    fn = part.get("function") or {}
    call["name"] += fn.get("name") or ""
    call["arguments"] += fn.get("arguments") or ""
    for key, value in part.items():
        if key not in ("index", "id", "type", "function"):
            call["extra"][key] = value
