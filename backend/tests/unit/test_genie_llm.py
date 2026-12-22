"""The Gemini client against a fake HTTP server: streaming, tool calls, fallback and failures."""
import asyncio
import json

import httpx2 as httpx
import pytest

from app.genie import llm as llm_module
from app.genie.llm import Completion, GeminiClient, LLMUnavailable, TextDelta

KEY = "test-secret-key-123"


@pytest.fixture(autouse=True)
def no_resting_models():
    llm_module.reset_rests()
    yield
    llm_module.reset_rests()


def sse_body(*chunks) -> bytes:
    return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks).encode() + b"data: [DONE]\n\n"


def text_chunk(t):
    return {"choices": [{"index": 0, "delta": {"content": t}}]}


def usage_chunk(i, o):
    return {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": i, "completion_tokens": o}}


class Server:
    """Answers per model: a status code, an exception, or SSE chunks. Records every request."""

    def __init__(self, **answers):
        self.answers = answers
        self.requests = []

    def __call__(self, request: httpx.Request):
        body = json.loads(request.content)
        self.requests.append({"model": body["model"], "body": body, "auth": request.headers.get("authorization")})
        answer = self.answers[body["model"].replace("-", "_")]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": {"message": f"details for {KEY}"}})
        return httpx.Response(200, content=answer, headers={"content-type": "text/event-stream"})


def client(server, models=("main", "fallback")):
    return GeminiClient("http://llm.test/v1/", KEY, list(models), 20, transport=httpx.MockTransport(server))


def collect(llm, messages=None, tools=None, tool_choice=None):
    async def run():
        return [i async for i in llm.stream(messages or [{"role": "user", "content": "hi"}], tools or [],
                                            tool_choice)]
    return asyncio.run(run())


def test_streams_text_then_one_completion_with_tokens():
    server = Server(main=sse_body(text_chunk("Hel"), text_chunk("lo"), usage_chunk(120, 7)))
    items = collect(client(server))
    assert [i.text for i in items if isinstance(i, TextDelta)] == ["Hel", "lo"]
    done = items[-1]
    assert isinstance(done, Completion) and done.text == "Hello" and done.tool_calls == []
    assert (done.model, done.input_tokens, done.output_tokens) == ("main", 120, 7)
    req = server.requests[0]
    assert req["auth"] == f"Bearer {KEY}" and req["body"]["stream"] is True
    assert req["body"]["stream_options"] == {"include_usage": True}


def test_tool_calls_keep_gemini_thought_signatures_for_the_next_request():
    call = {"index": 0, "id": "call_1", "type": "function",
            "function": {"name": "search_restaurants", "arguments": "{\"query\":\"dosa\"}"},
            "extra_content": {"google": {"thought_signature": "sig=="}}}
    server = Server(main=sse_body({"choices": [{"index": 0, "delta": {"tool_calls": [call]}}]}, usage_chunk(5, 5)))
    done = collect(client(server))[-1]
    assert [(c.name, c.arguments) for c in done.tool_calls] == [("search_restaurants", "{\"query\":\"dosa\"}")]
    assert done.tool_calls[0].as_message_part() == {
        "id": "call_1", "type": "function",
        "function": {"name": "search_restaurants", "arguments": "{\"query\":\"dosa\"}"},
        "extra_content": {"google": {"thought_signature": "sig=="}}}


def test_tool_calls_sent_in_pieces_are_joined():
    parts = [{"index": 0, "id": "c1", "function": {"name": "add_to", "arguments": "{\"dish_"}},
             {"index": 0, "function": {"name": "_cart", "arguments": "id\":\"D0001\"}"}},
             {"index": 1, "id": "c2", "function": {"name": "view_cart", "arguments": ""}}]
    chunks = [{"choices": [{"index": 0, "delta": {"tool_calls": [p]}}]} for p in parts]
    done = collect(client(Server(main=sse_body(*chunks))))[-1]
    assert [(c.id, c.name, c.arguments) for c in done.tool_calls] == [
        ("c1", "add_to_cart", "{\"dish_id\":\"D0001\"}"), ("c2", "view_cart", "{}")]


def test_tools_and_tool_choice_are_sent():
    server = Server(main=sse_body(usage_chunk(1, 1)))
    tools = [{"type": "function", "function": {"name": "view_cart", "parameters": {"type": "object"}}}]
    collect(client(server), tools=tools, tool_choice="none")
    assert server.requests[0]["body"]["tools"] == tools and server.requests[0]["body"]["tool_choice"] == "none"


@pytest.mark.parametrize("failure", [429, 503, httpx.ReadTimeout("slow"), httpx.ConnectTimeout("slow")])
def test_the_fallback_model_answers_on_429_503_or_a_timeout(failure):
    server = Server(main=failure, fallback=sse_body(text_chunk("from fallback"), usage_chunk(10, 2)))
    done = collect(client(server))[-1]
    assert done.model == "fallback" and done.text == "from fallback"
    assert [r["model"] for r in server.requests] == ["main", "fallback"]


def test_the_timeout_is_the_configured_one():
    seen = {}

    def server(request):
        seen.update(request.extensions["timeout"])
        return httpx.Response(200, content=sse_body(usage_chunk(1, 1)))
    collect(GeminiClient("http://llm.test/v1", KEY, ["main"], 20, transport=httpx.MockTransport(server)))
    assert seen["read"] == 20 and seen["connect"] == 20


@pytest.mark.parametrize("status", [400, 401, 403, 404, 500])
def test_other_errors_fail_without_trying_the_fallback(status):
    server = Server(main=status, fallback=sse_body(usage_chunk(1, 1)))
    with pytest.raises(LLMUnavailable):
        collect(client(server))
    assert [r["model"] for r in server.requests] == ["main"]


def test_when_both_models_fail_the_error_holds_no_key_or_provider_text():
    server = Server(main=503, fallback=429)
    with pytest.raises(LLMUnavailable) as info:
        collect(client(server))
    assert KEY not in str(info.value) and "details" not in str(info.value)
    assert [r["model"] for r in server.requests] == ["main", "fallback"]


def test_no_switch_after_text_was_shown():
    """A timeout half-way through a reply fails the turn: a reply never mixes two answers."""
    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield f"data: {json.dumps(text_chunk('Here are'))}\n\n".encode()
            raise httpx.ReadTimeout("slow")

    calls = []

    def server(request):
        calls.append(json.loads(request.content)["model"])
        return httpx.Response(200, stream=Body())
    with pytest.raises(LLMUnavailable):
        collect(GeminiClient("http://llm.test/v1", KEY, ["main", "fallback"], 20,
                             transport=httpx.MockTransport(server)))
    assert calls == ["main"]


def test_an_unreadable_reply_is_a_failure():
    with pytest.raises(LLMUnavailable):
        collect(client(Server(main=b"data: {not json\n\n")))


@pytest.mark.parametrize("failure, rest", [(429, 300), (503, 60), (httpx.ReadTimeout("slow"), 60)])
def test_a_failed_model_rests_and_the_fallback_goes_first_meanwhile(failure, rest, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(llm_module.time, "monotonic", lambda: clock[0])
    server = Server(main=failure, fallback=sse_body(usage_chunk(1, 1)))
    llm = client(server)
    collect(llm)
    collect(llm)
    assert [r["model"] for r in server.requests] == ["main", "fallback", "fallback"]
    clock[0] += rest + 1  # rested: the main model is first again, and stays first once it answers
    server.answers["main"] = sse_body(usage_chunk(1, 1))
    assert collect(llm)[-1].model == "main"
    collect(llm)
    assert [r["model"] for r in server.requests][3:] == ["main", "main"]


def test_a_resting_model_is_still_tried_when_the_other_fails():
    server = Server(main=503, fallback=503)
    llm = client(server)
    with pytest.raises(LLMUnavailable):
        collect(llm)
    server.answers["main"] = sse_body(usage_chunk(1, 1))
    assert collect(llm)[-1].model == "main"  # both resting: the configured order applies, nothing is skipped


def test_without_a_fallback_model_only_the_main_one_is_tried():
    server = Server(main=503)
    with pytest.raises(LLMUnavailable):
        collect(client(server, models=("main", "")))
    assert len(server.requests) == 1
