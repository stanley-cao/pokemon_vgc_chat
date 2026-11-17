"""Local backend: the same coach and tools, running on an Ollama model instead of Claude."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import AsyncIterator

import httpx
import ollama

from .prompt import SYSTEM_PROMPT
from .tools import TOOLS, BadInput, label_for, run_tool

log = logging.getLogger("vgc.ollama")

MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")  # must be a model that supports tool calling
HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
# Ollama's default context window is far smaller than the system prompt plus a few tool results.
NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
MAX_REPLY_TOKENS = 4096  # stops a small model that falls into a repetition loop from hanging the chat
MAX_TOOL_ROUNDS = 14
MAX_NUDGES = 3

# Small local models often skip the legality check or ignore its results, so the loop enforces it.
_TEAM_LINE = re.compile(r"moves\s*\**\s*[:：]", re.I)
NUDGE_UNVALIDATED = (
    "You wrote out a team without checking it. Do not answer yet. Call the validate_team tool now with "
    "that exact team (species, item, ability, nature, moves, stat_points). Remember: stat_points are "
    "0-32 per stat and 66 in total per Pokemon. Then fix every problem it reports and call it again "
    "until it returns valid: true. Only after that, present the corrected team."
)
NUDGE_INVALID = (
    "The last validate_team result had problems, so that team is not legal. Do not answer yet. Fix "
    "every problem listed (use get_pokemon_data to see each Pokemon's real abilities and moves), then "
    "call validate_team again. Only present the team once it returns valid: true."
)


def _looks_like_team(text: str) -> bool:
    return len(_TEAM_LINE.findall(text)) >= 4


# Ollama takes OpenAI-style function definitions.
OLLAMA_TOOLS = [
    {"type": "function",
     "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
    for t in TOOLS
]

_client: ollama.AsyncClient | None = None


def client() -> ollama.AsyncClient:
    global _client
    if _client is None:
        _client = ollama.AsyncClient(host=HOST)
    return _client


async def run_turn(history: list[dict]) -> AsyncIterator[dict]:
    """Same contract as agent.run_turn: yields text / tool / team / error / done events."""
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]

    validated: bool | None = None  # None = never checked this turn, False = last check failed
    nudges = 0
    for _ in range(MAX_TOOL_ROUNDS):
        text = ""
        tool_calls = []
        try:
            stream = await client().chat(model=MODEL, messages=messages, tools=OLLAMA_TOOLS,
                                         stream=True,
                                         options={"num_ctx": NUM_CTX, "num_predict": MAX_REPLY_TOKENS})
            async for part in stream:
                if part.message.content:
                    text += part.message.content
                    yield {"type": "text", "text": part.message.content}
                if part.message.tool_calls:
                    tool_calls.extend(part.message.tool_calls)
        except ollama.ResponseError as e:
            log.error("Ollama error %s: %s", e.status_code, e.error)
            if e.status_code == 404:
                message = f"Ollama doesn't have the model '{MODEL}'. Run: ollama pull {MODEL}"
            elif "does not support tools" in str(e.error):
                message = f"The Ollama model '{MODEL}' can't call tools. Set OLLAMA_MODEL to one that can."
            else:
                message = "The local model returned an error. Please try again."
            yield {"type": "error", "message": message}
            return
        except (httpx.HTTPError, ConnectionError, OSError):
            yield {"type": "error", "message": f"Can't reach Ollama at {HOST}. Is it running?"}
            return

        if not tool_calls:
            nudge = (NUDGE_INVALID if validated is False
                     else NUDGE_UNVALIDATED if validated is None and _looks_like_team(text) else None)
            if nudge and nudges < MAX_NUDGES:
                nudges += 1
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content": nudge})
                yield {"type": "reset", "label": "Double-checking the team is legal"}
                continue
            if nudge:
                yield {"type": "text", "text": "\n\n> **Heads up:** this team did not pass the legality "
                                               "check, so some moves, items or stats may be wrong."}
            yield {"type": "done"}
            return

        messages.append({
            "role": "assistant", "content": text,
            "tool_calls": [{"function": {"name": c.function.name, "arguments": dict(c.function.arguments)}}
                           for c in tool_calls],
        })
        for call in tool_calls:
            name, args = call.function.name, dict(call.function.arguments)
            yield {"type": "tool", "label": label_for(name, args)}
            try:
                result, team = await asyncio.to_thread(run_tool, name, args)
            except BadInput as e:
                result, team = json.dumps({"error": f"Invalid tool input: {e}"}), None
            except Exception:
                log.exception("tool %s failed", name)
                result, team = json.dumps({"error": "The tool failed unexpectedly."}), None
            if name == "validate_team":
                validated = bool(team)
            if team:
                yield {"type": "team", "team": team}
            messages.append({"role": "tool", "tool_name": name, "content": result})

    yield {"type": "error", "message": "The coach took too many steps on this one. Try asking again."}
