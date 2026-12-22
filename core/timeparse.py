"""Turn "30m", "2h", "1d12h" or "2026-12-31 18:30" (server time zone) into a unix timestamp."""
from __future__ import annotations

import re
import time
from datetime import datetime

from core import config

_UNIT = {"m": 60, "h": 3600, "d": 86400, "w": 604800}


def parse_when(text: str, now: float | None = None) -> int | None:
    text = text.strip().lower()
    now = time.time() if now is None else now
    parts = re.fullmatch(r"(?:\s*\d+\s*[mhdw])+", text)
    if parts:
        total = sum(int(n) * _UNIT[u] for n, u in re.findall(r"(\d+)\s*([mhdw])", text))
        return int(now + total) if total > 0 else None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H.%M"):
        try:
            return int(datetime.strptime(text, fmt).replace(tzinfo=config.TZ).timestamp())
        except ValueError:
            pass
    return None


WHEN_HELP = "Use `30m`, `2h`, `1d`, `1d12h` or a date like `2026-12-31 18:30` (server time)."
