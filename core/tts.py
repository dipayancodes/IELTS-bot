"""Build one WAV file from a conversation: split lines into <=190 character pieces, voice each, join with short pauses."""
from __future__ import annotations

import io
import re
import struct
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


def read_wav(blob: bytes) -> tuple[int, int, int, bytes]:
    """-> (channels, sample width, sample rate, raw frames). Streamed WAVs often carry a placeholder length (0 or 0xFFFFFFFF)
    in their header, so the data is taken from the actual bytes instead of trusting that number."""
    if blob[:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise AIError("The voice service returned something that isn't audio.")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(blob):
        cid, size = blob[pos:pos + 4], struct.unpack("<I", blob[pos + 4:pos + 8])[0]
        body = pos + 8
        if cid == b"fmt ":
            tag, ch, rate, _br, _ba, bits = struct.unpack("<HHIIHH", blob[body:body + 16])
            fmt = (ch, bits // 8, rate)
        elif cid == b"data":
            end = len(blob) if size in (0, 0xFFFFFFFF) or body + size > len(blob) else body + size
            data = blob[body:end]
            break
        pos = body + size + (size & 1)
    if not fmt or data is None:
        raise AIError("The voice service returned broken audio.")
    ch, width, rate = fmt
    frame = ch * width
    return ch, width, rate, data[: len(data) - len(data) % frame]


def join_wavs(parts: list[bytes], pause: float = 0.35) -> bytes:
    """Join WAV files that share the same format, with a short silence between them."""
    if not parts:
        raise AIError("No audio was produced.")
    decoded = [read_wav(p) for p in parts]
    ch, width, rate, _ = decoded[0]
    if any((c, w, r) != (ch, width, rate) for c, w, r, _ in decoded):
        raise AIError("The voice service returned mixed audio formats.")
    silence = b"\x00" * (int(rate * pause) * width * ch)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(width)
        w.setframerate(rate)
        for _c, _w, _r, data in decoded:
            w.writeframes(data + silence)
    return out.getvalue()


async def render(groq: Groq, lines: list[tuple[str, str]]) -> tuple[bytes, int]:
    """lines = [(voice, text)]. Returns (wav bytes, seconds)."""
    pieces = [(v, t) for v, text in lines for t in split_text(text)]
    if sum(len(t) for _, t in pieces) > MAX_CHARS or len(pieces) > MAX_CALLS:
        raise AIError("The script is too long for one audio clip.")
    audio = [await groq.speak(t, v) for v, t in pieces]
    wav = join_wavs(audio)
    _c, width, rate, data = read_wav(wav)
    return wav, int(len(data) / (width * _c * rate))
