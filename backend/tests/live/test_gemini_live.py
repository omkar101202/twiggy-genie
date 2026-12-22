"""Optional: one real request to Gemini with the key in .env. Skipped unless RUN_LIVE_GEMINI=1.

    $env:RUN_LIVE_GEMINI = "1"; .venv\\Scripts\\python.exe -m pytest tests/live -q; Remove-Item Env:RUN_LIVE_GEMINI

It uses the free tier's quota and never prints the key.
"""
import asyncio
import json
import os

import pytest
from dotenv import dotenv_values

from app.core.settings import REPO_ROOT
from app.genie.llm import Completion, GeminiClient

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_GEMINI") != "1", reason="set RUN_LIVE_GEMINI=1 to run")

SEARCH = {"type": "function", "function": {
    "name": "search_restaurants", "description": "Find dishes. Prices in rupees; spice 0-5 (spicy = 4-5).",
    "parameters": {"type": "object", "properties": {
        "query": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
        "max_price": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None},
        "min_spice": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None}}}}}


def test_gemini_answers_a_search_with_a_tool_call():
    env = dotenv_values(REPO_ROOT / ".env")
    llm = GeminiClient(env["LLM_BASE_URL"], env["LLM_API_KEY"], [env["LLM_MODEL"], env.get("LLM_FALLBACK_MODEL")],
                       float(env.get("LLM_TIMEOUT_SECONDS") or 20))
    messages = [{"role": "system", "content": "You order food. Always use the tools."},
                {"role": "user", "content": "something spicy under 300"}]

    async def run():
        return [i async for i in llm.stream(messages, [SEARCH])]
    done = [i for i in asyncio.run(run()) if isinstance(i, Completion)][0]
    print(f"answered by {done.model} in {done.ms} ms, tokens {done.input_tokens}/{done.output_tokens}")
    assert done.tool_calls and done.tool_calls[0].name == "search_restaurants"
    args = json.loads(done.tool_calls[0].arguments)
    assert args.get("max_price") in (300, 299)
