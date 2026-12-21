"""Thin Groq client (OpenAI-compatible API). One shared HTTP session, timeouts, one retry on 429/5xx."""
from __future__ import annotations

import asyncio
import json
import logging

import aiohttp

from core import config

log = logging.getLogger("ielts-bot")
URL = "https://api.groq.com/openai/v1/chat/completions"


class AIError(Exception):
    """Safe-to-show message (never contains the key)."""


def enabled() -> bool:
    return bool(config.GROQ_API_KEY)


class Groq:
    def __init__(self) -> None:
        self._s: aiohttp.ClientSession | None = None
        self._lock = asyncio.Semaphore(3)   # at most 3 requests in flight

    async def close(self) -> None:
        if self._s and not self._s.closed:
            await self._s.close()

    async def chat(self, system: str, user: str, *, effort: str = "low", max_tokens: int = 900,
                   temperature: float = 0.4) -> str:
        if not enabled():
            raise AIError("AI is not configured yet.")
        if self._s is None or self._s.closed:
            self._s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))
        body = {"model": config.AI_MODEL, "temperature": temperature, "max_completion_tokens": max_tokens,
                "reasoning_effort": effort,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}", "Content-Type": "application/json"}
        async with self._lock:
            for attempt in (1, 2):
                try:
                    async with self._s.post(URL, json=body, headers=headers) as r:
                        if r.status in (429, 500, 502, 503) and attempt == 1:
                            await asyncio.sleep(2.5)
                            continue
                        if r.status == 401:
                            log.error("Groq rejected the API key (401)")
                            raise AIError("The AI key was rejected. An admin needs to check it.")
                        if r.status == 429:
                            raise AIError("The AI is busy right now. Please try again in a minute.")
                        if r.status >= 400:
                            log.error("Groq error %s: %s", r.status, (await r.text())[:300])
                            raise AIError("The AI had a problem. Please try again later.")
                        data = await r.json()
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    if attempt == 1:
                        continue
                    raise AIError("Couldn't reach the AI service. Please try again later.")
                text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                if not text.strip():
                    raise AIError("The AI gave an empty answer. Please try again.")
                return text.strip()
        raise AIError("The AI is unavailable right now.")


def parse_json(text: str) -> dict | None:
    """Pull the first JSON object out of a model reply (tolerates code fences and chatter)."""
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        v = json.loads(text[a:b + 1])
    except ValueError:
        return None
    return v if isinstance(v, dict) else None
