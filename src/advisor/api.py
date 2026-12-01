"""Callable HTTP API (FastAPI) over the same Advisor used by the CLI.

    uvicorn advisor.api:app --port 8000
    POST /chat {"session_id": "alice", "message": "credit card with lounge access"}
    GET  /memory/{session_id}       DELETE /memory/{session_id}       GET /health

Owner: Ram Prasad M (2025aa05720)
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from advisor.orchestrator import Advisor

app = FastAPI(title="Banking Product Information Advisor", version="1.0.0")


class ChatIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    message: str = Field(..., max_length=4000)


@lru_cache(maxsize=1)
def get_advisor() -> Advisor:
    return Advisor()


@app.get("/health")
def health() -> dict:
    bot = get_advisor()
    return {"status": "ok", "products": len(bot.products), "chunks": bot.index.index.ntotal,
            "llm_enabled": bot.llm.enabled}


@app.post("/chat")
def chat(body: ChatIn) -> dict:
    return get_advisor().chat(body.session_id, body.message).to_dict()


@app.get("/memory/{session_id}")
def memory(session_id: str) -> dict:
    bot = get_advisor()
    return {"session_id": session_id, "profile": bot.memory.get_profile(session_id),
            "shortlist": bot.memory.get_state(session_id, "shortlist", []),
            "focus": bot.memory.get_state(session_id, "focus"), "events": bot.memory.events(session_id)}


@app.delete("/memory/{session_id}")
def forget_session(session_id: str) -> dict:
    bot = get_advisor()
    if not bot.memory.get_profile(session_id):
        raise HTTPException(404, "no remembered criteria for this session")
    return {"session_id": session_id, "forgotten": bot.memory.reset(session_id)}
