"""Build one WAV file from a conversation: split lines into <=190 character pieces, voice each, join with short pauses."""
from __future__ import annotations

import io
import re
import wave

from core.ai import AIError, Groq

MAX_PIECE = 190
MAX_CHARS = 1600          # keeps the audio under about two minutes and the file under about 6 MB
MAX_CALLS = 24


def split_text(text: str, size: int = MAX_PIECE) -> list[str]:
    """Cut text into pieces of at most `size` characters, preferring sentence ends, then commas, then spaces."""
    text = re.sub(r"\s+", " ", text).strip()
    out: list[str] = []
    while len(text) > size:
        cut = max(text.rfind(m, 0, size) for m in (". ", "? ", "! "))
        if cut < size * 0.4:
            cut = max(text.rfind(", ", 0, size), text.rfind("; ", 0, size))
        if cut < size * 0.4:
            cut = text.rfind(" ", 0, size)
        if cut <= 0:
            cut = size - 1
        out.append(text[:cut + 1].strip())
        text = text[cut + 1:].strip()
    if text:
        out.append(text)
    return out


def join_wavs(parts: list[bytes], pause: float = 0.35) -> bytes:
    """Join WAV files that share the same format, with a short silence between them."""
    if not parts:
        raise AIError("No audio was produced.")
    out = io.BytesIO()
    w = None
    for p in parts:
        with wave.open(io.BytesIO(p), "rb") as r:
            if w is None:
                w = wave.open(out, "wb")
                w.setparams(r.getparams())
                silence = b"\x00" * (int(r.getframerate() * pause) * r.getsampwidth() * r.getnchannels())
            elif (r.getframerate(), r.getnchannels(), r.getsampwidth()) != (w.getframerate(), w.getnchannels(), w.getsampwidth()):
                raise AIError("The voice service returned mixed audio formats.")
            w.writeframes(r.readframes(r.getnframes()))
            w.writeframes(silence)
    w.close()
    return out.getvalue()


async def render(groq: Groq, lines: list[tuple[str, str]]) -> tuple[bytes, int]:
    """lines = [(voice, text)]. Returns (wav bytes, seconds)."""
    pieces = [(v, t) for v, text in lines for t in split_text(text)]
    if sum(len(t) for _, t in pieces) > MAX_CHARS or len(pieces) > MAX_CALLS:
        raise AIError("The script is too long for one audio clip.")
    audio = [await groq.speak(t, v) for v, t in pieces]
    wav = join_wavs(audio)
    with wave.open(io.BytesIO(wav), "rb") as r:
        secs = int(r.getnframes() / r.getframerate())
    return wav, secs
