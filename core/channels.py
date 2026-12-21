"""Find channels by their slug (the name after the ┃) and build #mentions for panel text."""
from __future__ import annotations

import discord

from core import layout as L


class make_mention:
    """Callable: m("rules") -> "<#id>" (or a bold fallback if the channel is missing)."""

    def __init__(self, guild: discord.Guild) -> None:
        self.guild = guild
        self.index: dict[str, discord.abc.GuildChannel] = {}
        # text channels first, so a duplicated name resolves to the text one
        ordered = [*guild.text_channels, *guild.forums, *guild.stage_channels, *guild.voice_channels]
        for c in ordered:
            self.index.setdefault(L.slug(c.name.split(L.SEP, 1)[-1]), c)
        self.missing: set[str] = set()

    def channel(self, key: str):
        return self.index.get(key)

    def __call__(self, key: str) -> str:
        c = self.index.get(key)
        if c is None:
            self.missing.add(key)
            return f"**#{key}**"
        return c.mention


def find(guild: discord.Guild, key: str):
    """First channel whose name (after the ┃) matches `key`. Text channels win ties."""
    for group in (guild.text_channels, guild.forums, guild.stage_channels, guild.voice_channels):
        for c in group:
            if L.slug(c.name.split(L.SEP, 1)[-1]) == key:
                return c
    return None


async def post(guild: discord.Guild, key: str, **kwargs):
    """Send to the channel called `key`, quietly (no pings unless allowed_mentions is given). Never raises."""
    ch = find(guild, key)
    if ch is None:
        return None
    kwargs.setdefault("allowed_mentions", discord.AllowedMentions.none())
    try:
        return await ch.send(**kwargs)
    except (discord.HTTPException, AttributeError):
        return None
