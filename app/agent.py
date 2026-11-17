"""The coach: a streaming tool-use loop that yields UI events. Backend chosen by LLM_PROVIDER."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import AsyncIterator

import anthropic

from .prompt import SYSTEM_PROMPT
from .tools import TOOLS, BadInput, label_for, run_tool

log = logging.getLogger("vgc.agent")

PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").strip().lower()  # "anthropic", "groq" or "ollama"
MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("CLAUDE_EFFORT", "medium")
MAX_TOKENS = 32000
MAX_TOOL_ROUNDS = 10

_client: anthropic.AsyncAnthropic | None = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY from the environment
    return _client


def run_turn(history: list[dict]) -> AsyncIterator[dict]:
    """Run one user turn on the configured backend."""
    backend = _backend()  # imported lazily so Claude-only deployments never touch the others
    return backend.run_turn(history) if backend else _run_claude(history)


def active_model() -> str:
    backend = _backend()
    return backend.MODEL if backend else MODEL


def _backend():
    """The module for a non-Claude provider, or None for Claude."""
    if PROVIDER == "ollama":
        from . import ollama_agent
        return ollama_agent
    if PROVIDER == "groq":
        from . import groq_agent
        return groq_agent
    if PROVIDER != "anthropic":
        raise RuntimeError(f"Unknown LLM_PROVIDER '{PROVIDER}'. Use anthropic, groq or ollama.")
    return None


async def _run_claude(history: list[dict]) -> AsyncIterator[dict]:
    """
    Run one user turn on Claude. `history` is the text conversation so far, ending with the user's message.
    Yields: {"type": "text" | "tool" | "team" | "error" | "done", ...}
    """
    messages: list[dict] = [{"role": m["role"], "content": m["content"]} for m in history]
    json_retries = 0

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            async with client().beta.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
                tools=TOOLS,
                messages=messages,
                output_config={"effort": EFFORT},
                # If a safety classifier declines a request, let the API retry it on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield {"type": "text", "text": event.text}
                response = await stream.get_final_message()
            json_retries = 0
        except ValueError:
            # A tool input arrived as JSON the SDK could not parse; re-issue the turn.
            json_retries += 1
            if json_retries > 2:
                yield {"type": "error", "message": "The coach hit a formatting problem. Please try again."}
                return
            continue
        except anthropic.AuthenticationError:
            yield {"type": "error", "message": "The server's Anthropic API key is missing or invalid."}
            return
        except anthropic.RateLimitError:
            yield {"type": "error", "message": "The coach is busy right now. Please try again in a minute."}
            return
        except anthropic.APIStatusError as e:
            log.error("Claude API error %s: %s", e.status_code, e.message)
            yield {"type": "error", "message": "The AI service returned an error. Please try again."}
            return
        except anthropic.APIConnectionError:
            yield {"type": "error", "message": "Could not reach the AI service. Please try again."}
            return
        except TypeError as e:
            # The SDK raises this when no credentials can be found at all.
            log.error("Claude client error: %s", e)
            yield {"type": "error", "message": "The server has no Anthropic API key configured."}
            return

        tool_uses = [b for b in response.content if b.type == "tool_use"]

        if response.stop_reason == "refusal":
            yield {"type": "error", "message": "The coach couldn't help with that request."}
            return
        if response.stop_reason == "max_tokens":
            yield {"type": "error", "message": "That answer got too long and was cut off. Try a narrower question."}
            return
        if not tool_uses:
            yield {"type": "done"}
            return

        messages.append({"role": "assistant", "content": response.content})
        results = []
        for block in tool_uses:
            yield {"type": "tool", "label": label_for(block.name, block.input)}
            try:
                # Tools may do blocking network I/O, so keep them off the event loop.
                text, team = await asyncio.to_thread(run_tool, block.name, block.input)
            except BadInput as e:
                results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                "content": json.dumps({"INVALID_INPUT": str(e), "received": block.input})})
                continue
            except Exception:
                log.exception("tool %s failed", block.name)
                results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                "content": "The tool failed unexpectedly."})
                continue
            if team:
                yield {"type": "team", "team": team}
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text})
        messages.append({"role": "user", "content": results})

    yield {"type": "error", "message": "The coach took too many steps on this one. Try asking again."}
