"""
Groq backend: the same coach and tools on a Groq-hosted open model.

Groq speaks the OpenAI chat-completions protocol, so this also works with any other
OpenAI-compatible provider by overriding GROQ_BASE_URL / GROQ_MODEL / GROQ_API_KEY.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import AsyncIterator

import openai

from .prompt import SYSTEM_PROMPT
from .tools import TOOLS, BadInput, label_for, run_tool

log = logging.getLogger("vgc.groq")

MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
MAX_TOOL_ROUNDS = 10
MAX_RATE_WAITS = 4

OPENAI_TOOLS = [
    {"type": "function",
     "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
    for t in TOOLS
]

_client: openai.AsyncOpenAI | None = None


def client() -> openai.AsyncOpenAI:
    global _client
    if _client is None:
        # No SDK retries: we handle rate limits ourselves so the player sees why they are waiting.
        _client = openai.AsyncOpenAI(api_key=os.environ["GROQ_API_KEY"], base_url=BASE_URL, max_retries=0)
    return _client


async def run_turn(history: list[dict]) -> AsyncIterator[dict]:
    """Same contract as agent.run_turn: yields text / tool / team / error / done events."""
    if not os.getenv("GROQ_API_KEY"):
        yield {"type": "error", "message": "The server has no GROQ_API_KEY configured."}
        return

    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]

    waits = 0
    rounds = 0
    while rounds < MAX_TOOL_ROUNDS:
        rounds += 1
        text = ""
        calls: dict[int, dict] = {}  # index -> {"id", "name", "arguments"}
        try:
            stream = await client().chat.completions.create(
                model=MODEL, messages=messages, tools=OPENAI_TOOLS, stream=True)
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta.content:
                    text += delta.content
                    yield {"type": "text", "text": delta.content}
                for tc in delta.tool_calls or []:
                    call = calls.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                    if tc.id:
                        call["id"] = tc.id
                    if tc.function and tc.function.name:
                        call["name"] = tc.function.name
                    if tc.function and tc.function.arguments:
                        call["arguments"] += tc.function.arguments
        except openai.AuthenticationError:
            yield {"type": "error", "message": "The server's Groq API key is invalid."}
            return
        except openai.RateLimitError as e:
            # Free plans refill every minute: wait it out a few times, visibly, then give up.
            try:
                delay = float(e.response.headers.get("retry-after", "20"))
            except ValueError:
                delay = 20.0
            if waits < MAX_RATE_WAITS and delay <= 60 and not text:
                waits += 1
                rounds -= 1
                yield {"type": "status", "label": f"Waiting {round(delay)}s for the free AI quota to refill"}
                await asyncio.sleep(delay + 0.5)
                continue
            yield {"type": "error", "message": "The free AI quota is used up for the moment. "
                                               "Wait a minute and try again."}
            return
        except openai.APIStatusError as e:
            log.error("Groq API error %s: %s", e.status_code, e.message)
            if e.status_code == 413:
                message = ("This conversation is too large for the AI plan's token limit. "
                           "Start a new chat or ask a narrower question.")
            else:
                message = "The AI service returned an error. Please try again."
            yield {"type": "error", "message": message}
            return
        except openai.APIConnectionError:
            yield {"type": "error", "message": "Could not reach the AI service. Please try again."}
            return

        if not calls:
            yield {"type": "done"}
            return

        ordered = [calls[i] for i in sorted(calls)]
        messages.append({
            "role": "assistant", "content": text or None,
            "tool_calls": [{"id": c["id"], "type": "function",
                            "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                           for c in ordered],
        })
        for call in ordered:
            team = None
            try:
                args = json.loads(call["arguments"] or "{}")
            except json.JSONDecodeError:
                args = None
                result = json.dumps({"error": "Tool arguments were not valid JSON. Send them again."})
            yield {"type": "tool", "label": label_for(call["name"], args)}
            if args is not None:
                try:
                    result, team = await asyncio.to_thread(run_tool, call["name"], args)
                except BadInput as e:
                    result = json.dumps({"error": f"Invalid tool input: {e}"})
                except Exception:
                    log.exception("tool %s failed", call["name"])
                    result = json.dumps({"error": "The tool failed unexpectedly."})
            if team:
                yield {"type": "team", "team": team}
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})

    yield {"type": "error", "message": "The coach took too many steps on this one. Try asking again."}
