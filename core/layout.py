"""Parses data/channels.txt into categories and channels."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SEP = "┃"
CHANNELS_FILE = Path(__file__).resolve().parent.parent / "data" / "channels.txt"

# Category titles are written "Like this" (only the first letter capital).
# Add words here to keep them fully capitalised, e.g. {"IELTS"} -> "IELTS hub".
KEEP_UPPER: set[str] = set()

# 🎙️ channels that are live Stage channels (the rest of the file's 🎙️ are plain text).
STAGE = {
    "main-classroom", "weekly-masterclass", "guest-lecture",
    "events-stage", "weekly-speaking-club", "ama-sessions",
}
# Text channels that become Announcement channels (when Community is enabled).
NEWS = {"announcements", "premium-announcements"}

# Voice user limits, matched on the name without its trailing number.
USER_LIMITS = {"private room": 4, "mock interview room": 3, "speaking test room": 3}


def slug(name: str) -> str:
    return re.sub(r"\s+", "-", name.strip().lower())


@dataclass
class Chan:
    emoji: str
    name: str
    kind: str  # text | voice | stage | forum

    @property
    def key(self) -> str:
        return slug(self.name)

    @property
    def display(self) -> str:
        return f"{self.emoji}{SEP}{self.name}"

    @property
    def user_limit(self) -> int | None:
        return USER_LIMITS.get(re.sub(r"\s*\d+$", "", self.name.lower()))


@dataclass
class Cat:
    raw: str
    channels: list[Chan] = field(default_factory=list)

    @property
    def key(self) -> str:
        return self.raw.lower()

    @property
    def title(self) -> str:
        words = [w.upper() if w.upper() in KEEP_UPPER else w for w in self.raw.lower().split()]
        text = " ".join(words)
        return text[:1].upper() + text[1:]


def _kind(emoji: str, name: str) -> str:
    if emoji.startswith("🔊") or name != name.lower():
        return "voice"
    if emoji.startswith("\U0001F399") and name in STAGE:
        return "stage"
    if emoji.startswith("\U0001F5C2"):  # 🗂️ = forum
        return "forum"
    return "text"


def parse(path: Path = CHANNELS_FILE) -> list[Cat]:
    cats: list[Cat] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("═"):
            continue
        if not line.startswith(" "):
            cats.append(Cat(re.sub(r"\s*\(.*?\)\s*$", "", line.strip())))
            continue
        body = line.strip()
        more = re.match(r"^…up to (.+?) (\d+)$", body)
        if more:  # "…up to Private Room 10" continues the numbered series above it
            prev = cats[-1].channels[-1]
            base, last = more.group(1), int(more.group(2))
            first = int(re.search(r"(\d+)$", prev.name).group(1)) + 1
            for n in range(first, last + 1):
                cats[-1].channels.append(Chan(prev.emoji, f"{base} {n}", prev.kind))
            continue
        emoji, name = body.split(SEP, 1)
        cats[-1].channels.append(Chan(emoji, name.strip(), _kind(emoji, name.strip())))
    return cats
