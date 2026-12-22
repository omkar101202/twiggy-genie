"""Genie, the chat assistant: an MCP client of /mcp driven by a language model.

prompt.py      the system prompt and how context and tool results are shown to the model
llm.py         Gemini (OpenAI-compatible endpoint), streamed, with the fallback model
mcp_client.py  calls /mcp in-process with the turn's internal key
loop.py        one turn: model -> tools -> model, at most MAX_STEPS steps

Business and safety rules are not here: the tools enforce them, and services/chat.py holds the chat limits.
"""
