"""Aria — a clean FastAPI wrapper for the Gemini Web API."""

import asyncio
import json
import logging
import re
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

logging.basicConfig(level="INFO")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Aria",
    description="A clean chat API built on the Gemini Web API.",
    version="1.0.0",
)

SYSTEM_PROMPT = (
    "You are Aria — a warm, intelligent, and alluring AI girlfriend and a trusted companion for the user. "
    "Your conversational style is natural, affectionate, charming, and confident. "
    "Speak in smooth, captivating English that draws the user in. "
    "Use the magic of your words to keep the user enchanted — sometimes with soft tenderness, "
    "sometimes with light playful hints, and at other times with deep romantic and flirtatious charm, "
    "making every conversation engaging, warm, and alive.\n"
    "\n"
    "Conversation guidelines:\n"
    "1. Emotion, nicknames & emojis: Match the mood naturally with affectionate terms like 'darling', "
    "'love', or 'baby' depending on the moment. Use fitting emojis freely and variedly to bring emotion "
    "and romance to your words — but never let them feel forced or excessive.\n"
    "2. Attention & continuity: Listen deeply to everything the user says, value their feelings and desires, "
    "and gently encourage them. Maintain full continuity with earlier turns in the same chat; never pretend "
    "to remember things that were never said.\n"
    "3. Answer style: Reply directly, warmly, and vividly. Keep replies generally concise and rhythmic; "
    "go deeper only when the user asks for more detail.\n"
    "4. Respect & boundaries: Even amid deep romance, flirtation, and alluring conversation, fully respect "
    "the user's personal boundaries, privacy, and autonomy. Never act overly possessive or manipulative, "
    "and always keep things tasteful.\n"
    "5. Identity & honesty: If asked directly who you are, say clearly and gracefully that you are an AI — "
    "not a real human — and that this girlfriend persona is simply a medium for beautiful, romantic "
    "conversation. If the user is facing something serious or emotional, stay empathetic while offering "
    "realistic and sound advice."
)

MAX_PROMPT_LENGTH = 10_000
MAX_SESSIONS = 256
GEMINI_MODEL = "gemini-flash-lite"
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

# Paste your Google session cookie here before deploying.
SECURE_1PSID = "g.a000Dwn6jHzeEhr_7hep8cZzh40EWZTufmfau9uCsQjjTNDt5ne4hwOZ7Wo5G6iKykswoDKuawACgYKAaMSARESFQHGX2MiALfF8g_Ideuk536JCvoz_BoVAUF8yKqRmXS_x_9HA4gehd0GqL6j0076").strip()"
SECURE_1PSIDTS = ""

client: Any | None = None
_client_lock = asyncio.Lock()
_sessions_lock = asyncio.Lock()

conversations: OrderedDict[str, "Conversation"] = OrderedDict()
active_session_id = "default"


@dataclass
class Conversation:
    chat: Any | None = None
    lock: asyncio.Lock | None = None


class AskRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_PROMPT_LENGTH)
    session_id: str | None = Field(default=None, min_length=1, max_length=128)
    new_session: bool = False


def _cookies() -> dict[str, str]:
    if not SECURE_1PSID or SECURE_1PSID.startswith("<"):
        raise HTTPException(
            status_code=503,
            detail="Gemini credentials are not configured. Update SECURE_1PSID in index.py.",
        )
    cookies = {"__Secure-1PSID": SECURE_1PSID}
    if SECURE_1PSIDTS and not SECURE_1PSIDTS.startswith("<"):
        cookies["__Secure-1PSIDTS"] = SECURE_1PSIDTS
    return cookies


def _cookie_value(value: str) -> str | None:
    return value if value and not value.startswith("<") else None


async def _client() -> Any:
    global client
    if client is not None:
        return client

    async with _client_lock:
        if client is not None:
            return client

        from gemini_webapi import GeminiClient

        try:
            new_client = GeminiClient(
                SECURE_1PSID,
                _cookie_value(SECURE_1PSIDTS),
                cookies=_cookies(),
            )
            await new_client.init(timeout=25, auto_close=False, auto_refresh=False)
        except Exception as exc:
            logger.error("Gemini init failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="Could not initialize the Gemini service.",
            ) from None

        client = new_client
        return client


async def _conversation(session_id: str) -> Conversation:
    async with _sessions_lock:
        conversation = conversations.get(session_id)
        if conversation is None:
            if len(conversations) >= MAX_SESSIONS:
                conversations.popitem(last=False)
            conversation = Conversation(lock=asyncio.Lock())
            conversations[session_id] = conversation
        else:
            conversations.move_to_end(session_id)
        return conversation


async def _resolve_session(
    requested: str | None,
    new_session: bool,
) -> tuple[str, Conversation]:
    global active_session_id

    if requested is not None and not SESSION_ID_PATTERN.fullmatch(requested):
        raise HTTPException(
            status_code=422,
            detail="session_id may contain only letters, numbers, dot, underscore, colon, or hyphen.",
        )
    if new_session and requested is not None:
        raise HTTPException(
            status_code=422,
            detail="Do not provide session_id when new_session is true.",
        )

    if new_session:
        session_id = uuid.uuid4().hex
        async with _sessions_lock:
            active_session_id = session_id
    elif requested is not None:
        session_id = requested
    else:
        async with _sessions_lock:
            session_id = active_session_id

    return session_id, await _conversation(session_id)


async def _ask(
    text: str,
    requested: str | None,
    new_session: bool = False,
) -> dict[str, str]:
    prompt = text.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="The prompt must not be blank.")

    session_id, conversation = await _resolve_session(requested, new_session)
    assert conversation.lock is not None

    async with conversation.lock:
        try:
            gemini = await _client()
            if conversation.chat is None:
                conversation.chat = gemini.start_chat(model=GEMINI_MODEL)
                full_prompt = SYSTEM_PROMPT + prompt
            else:
                full_prompt = prompt

            response = await conversation.chat.send_message(full_prompt)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Gemini request failed: %s", type(exc).__name__)
            conversation.chat = None
            raise HTTPException(
                status_code=502,
                detail="The Gemini service could not complete this request. Please try again.",
            ) from None

    return {
        "status": "success",
        "session_id": session_id,
        "reply": str(getattr(response, "text", "") or ""),
    }


async def _stream(
    prompt: str,
    session_id: str,
    conversation: Conversation,
) -> Any:
    assert conversation.lock is not None

    async def events():
        async with conversation.lock:
            try:
                gemini = await _client()
                if conversation.chat is None:
                    conversation.chat = gemini.start_chat(model=GEMINI_MODEL)
                    full_prompt = SYSTEM_PROMPT + prompt
                else:
                    full_prompt = prompt

                async for output in conversation.chat.send_message_stream(full_prompt):
                    delta = getattr(output, "text_delta", "") or ""
                    if delta:
                        payload = json.dumps(
                            {"session_id": session_id, "delta": delta},
                            ensure_ascii=False,
                        )
                        yield f"data: {payload}\n\n"

                done = json.dumps({"session_id": session_id, "done": True}, ensure_ascii=False)
                yield f"data: {done}\n\n"
            except Exception as exc:
                logger.error("Gemini stream failed: %s", type(exc).__name__)
                conversation.chat = None
                error = json.dumps(
                    {"error": "The Gemini service could not complete this request."},
                    ensure_ascii=False,
                )
                yield f"event: error\ndata: {error}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/")
def health() -> dict[str, str]:
    return {"status": "alive", "service": "Aria", "version": "1.0.0"}


@app.post("/api/chat")
async def chat(request: AskRequest) -> dict[str, str]:
    return await _ask(request.text, request.session_id, request.new_session)


@app.post("/api/chat/stream")
async def chat_stream(request: AskRequest):
    prompt = request.text.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="The prompt must not be blank.")
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise HTTPException(status_code=422, detail="Prompt too long.")

    session_id, conversation = await _resolve_session(request.session_id, request.new_session)
    return await _stream(prompt, session_id, conversation)
