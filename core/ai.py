"""Thin Groq client (OpenAI-compatible API). One shared HTTP session, timeouts, one retry on 429/5xx."""
from __future__ import annotations

import asyncio
import json
import logging

import aiohttp

from core import config

log = logging.getLogger("ielts-bot")
URL = "https://api.groq.com/openai/v1/chat/completions"
STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
TTS_URL = "https://api.groq.com/openai/v1/audio/speech"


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
                   temperature: float = 0.4, json_mode: bool = False) -> str:
        if not enabled():
            raise AIError("AI is not configured yet.")
        if self._s is None or self._s.closed:
            self._s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60))
        body = {"model": config.AI_MODEL, "temperature": temperature, "max_completion_tokens": max_tokens,
                "reasoning_effort": effort,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}", "Content-Type": "application/json"}
        async with self._lock:
            for attempt in (1, 2):
                try:
                    async with self._s.post(URL, json=body, headers=headers) as r:
                        if r.status == 400 and json_mode and "response_format" in body:
                            body.pop("response_format")          # this model/account doesn't support JSON mode: try without it
                            continue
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


async def _transcribe(self, data: bytes, filename: str) -> dict:
    """Speech to text with Whisper. Returns the verbose_json answer (text + segments). The audio is only held in memory."""
    if not enabled():
        raise AIError("AI is not configured yet.")
    if self._s is None or self._s.closed:
        self._s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))
    headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}"}
    async with self._lock:
        for attempt in (1, 2):
            form = aiohttp.FormData()
            form.add_field("file", data, filename=filename, content_type="application/octet-stream")
            form.add_field("model", config.AI_STT_MODEL)
            form.add_field("response_format", "verbose_json")
            form.add_field("language", "en")
            form.add_field("temperature", "0")
            try:
                async with self._s.post(STT_URL, data=form, headers=headers) as r:
                    if r.status in (429, 500, 502, 503) and attempt == 1:
                        await asyncio.sleep(3)
                        continue
                    if r.status == 401:
                        raise AIError("The AI key was rejected. An admin needs to check it.")
                    if r.status == 429:
                        raise AIError("The AI is busy right now. Please try again in a minute.")
                    if r.status in (400, 413):
                        raise AIError("I couldn't read that audio file. Try an mp3, m4a or wav under 25 MB.")
                    if r.status >= 400:
                        log.error("Groq STT error %s: %s", r.status, (await r.text())[:300])
                        raise AIError("The speech service had a problem. Please try again later.")
                    return await r.json()
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt == 1:
                    continue
                raise AIError("Couldn't reach the AI service. Please try again later.")
    raise AIError("The AI is unavailable right now.")


async def _speak(self, text: str, voice: str) -> bytes:
    """Text to speech (Orpheus on Groq). Max 200 characters per call. Returns WAV bytes."""
    if not enabled():
        raise AIError("AI is not configured yet.")
    if self._s is None or self._s.closed:
        self._s = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90))
    if not hasattr(self, "_tts_lock"):
        self._tts_lock = asyncio.Semaphore(1)       # one voice request at a time keeps us under the rate limit
    headers = {"Authorization": f"Bearer {config.GROQ_API_KEY}", "Content-Type": "application/json"}
    body = {"model": config.AI_TTS_MODEL, "input": text[:200], "voice": voice, "response_format": "wav"}
    async with self._tts_lock:
        for attempt in (1, 2, 3, 4):
            try:
                async with self._s.post(TTS_URL, json=body, headers=headers) as r:
                    if r.status == 429 and attempt < 4:
                        wait = min(float(r.headers.get("retry-after", 8) or 8), 30)
                        await asyncio.sleep(wait + 1)
                        continue
                    if r.status in (500, 502, 503) and attempt < 3:
                        await asyncio.sleep(3)
                        continue
                    if r.status >= 400:
                        detail = (await r.text())[:300]
                        log.error("Groq TTS error %s: %s", r.status, detail)
                        if r.status != 429 and "terms" in detail.lower():
                            raise AIError("The voice model needs its terms accepted once in the Groq console (Playground, model canopylabs/orpheus-v1-english).")
                        if r.status == 429:
                            raise AIError("Groq's free limit for voice audio has been reached. Try again later.")
                        raise AIError("The voice service had a problem.")
                    return await r.read()
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt >= 3:
                    raise AIError("Couldn't reach the voice service.")
                await asyncio.sleep(2)
    raise AIError("The voice service is unavailable right now.")


Groq.transcribe = _transcribe
Groq.speak = _speak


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
