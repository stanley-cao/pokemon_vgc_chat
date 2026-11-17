"""
FastAPI server: serves the web UI and streams coach replies over Server-Sent Events.

    uvicorn app.server:app --reload
"""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before importing modules that read env vars

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from . import knowledge  # noqa: E402
from .agent import PROVIDER, active_model, run_turn  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_HOUR", "30"))  # chat messages per IP per hour; 0 = off
MAX_HISTORY = 40

app = FastAPI(title="VGC Team Coach")
_hits: dict[str, deque[float]] = defaultdict(deque)


class Message(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=20000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)


def _check_rate(request: Request) -> None:
    if not RATE_LIMIT:
        return
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
    now = time.time()
    hits = _hits[ip]
    while hits and now - hits[0] > 3600:
        hits.popleft()
    if len(hits) >= RATE_LIMIT:
        raise HTTPException(429, "You've sent a lot of messages. Please try again a little later.")
    hits.append(now)


@app.get("/api/info")
def info() -> dict:
    megas = sum(1 for m in knowledge.SPECIES.values() if "mega_of" in m)
    return {
        "format": knowledge.FORMAT,
        "rules": knowledge.RULES,
        "data_updated": knowledge.GENERATED,
        "provider": PROVIDER,
        "model": active_model(),
        "counts": {"pokemon": len(knowledge.SPECIES) - megas, "megas": megas,
                   "items": len(knowledge.ITEMS), "moves": len(knowledge.MOVES)},
    }


@app.post("/api/chat")
async def chat(body: ChatRequest, request: Request) -> StreamingResponse:
    if body.messages[-1].role != "user":
        raise HTTPException(400, "The last message must be from the user.")
    _check_rate(request)
    history = [m.model_dump() for m in body.messages[-MAX_HISTORY:]]
    while history[0]["role"] != "user":  # the API requires the first message to be from the user
        history.pop(0)

    async def events():
        async for event in run_turn(history):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
