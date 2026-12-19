"""Turns content Pages into embeds and posts them as a clean panel."""
from __future__ import annotations

import asyncio

import discord

from core.content import Page


def embed_of(page: Page, icon: str | None = None, last: bool = False) -> discord.Embed:
    e = discord.Embed(title=page.title, description=page.text, color=page.color)
    if page.footer:
        e.set_footer(text=page.footer)
    return e


async def clear_bot_messages(channel: discord.TextChannel, bot_id: int, limit: int = 60) -> int:
    """Delete this bot's earlier messages so re-running a panel never leaves duplicates."""
    n = 0
    try:
        async for msg in channel.history(limit=limit):
            if msg.author.id == bot_id:
                await msg.delete()
                n += 1
                await asyncio.sleep(0.4)
    except discord.HTTPException:
        pass
    return n


async def post_pages(channel: discord.TextChannel, pages: list[Page], icon: str | None = None) -> None:
    for i, p in enumerate(pages):
        e = embed_of(p)
        if i == 0 and icon:
            e.set_thumbnail(url=icon)
        await channel.send(embed=e)
        await asyncio.sleep(0.7)
