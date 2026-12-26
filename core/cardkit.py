"""Sends image cards from commands. If a card can't be made (Pillow or a file is missing, or anything goes wrong),
the command answers with its normal embed instead."""
from __future__ import annotations

import asyncio
import io
import logging
from collections import OrderedDict

import discord

log = logging.getLogger("ielts-bot")
try:
    from core import cards
    clean_name = cards.clean_name
except Exception as e:                      # e.g. Pillow isn't installed yet
    cards = None
    log.warning("Image cards are off (%s). Run: pip install -r requirements.txt. Commands use plain embeds until then.", e)

    def clean_name(name: str, fallback: str = "Member") -> str:
        return name or fallback

_avatars: OrderedDict[str, bytes] = OrderedDict()      # small memory cache, newest last
_drawing = asyncio.Semaphore(1)                        # one at a time keeps memory low on small hosts


def name_of(user) -> str:
    return clean_name(user.display_name, user.name) if user else "Left the server"


def find_user(bot, guild: discord.Guild, user_id: int):
    return guild.get_member(user_id) or bot.get_user(user_id)


async def _avatar(user) -> bytes | None:
    if user is None:
        return None
    try:
        asset = user.display_avatar.replace(size=256, static_format="png", format="png")
        if asset.url in _avatars:
            _avatars.move_to_end(asset.url)
            return _avatars[asset.url]
        data = await asyncio.wait_for(asset.read(), 6)
    except Exception:
        return None                         # the card shows the member's initial instead
    _avatars[asset.url] = data
    while len(_avatars) > 60:
        _avatars.popitem(last=False)
    return data


def _describe(d: dict) -> str:
    """Alt text for screen readers."""
    parts = [str(d.get(k)) for k in ("name", "title", "sub", "note") if d.get(k)]
    parts += [f"{a}: {b}" for key in ("stats", "stats2", "facts") for a, b in d.get(key, [])]
    parts += [f"{n}. {r['name']} {r['value']}" for n, r in enumerate(d.get("rows", []), 1)]
    if d.get("overall"):
        parts.append(f"overall band {d['overall']}")
    return ", ".join(parts)[:1000]


async def make(kind: str, data: dict) -> discord.File | None:
    """data["avatar"] and each row's "avatar" hold a user object (or None)."""
    if cards is None:
        return None
    try:
        d = dict(data)
        people = [d.get("avatar"), *(r["avatar"] for r in d.get("rows", []))]
        faces = await asyncio.gather(*(_avatar(p) for p in people))
        d["avatar"] = faces[0]
        if "rows" in d:
            d["rows"] = [{**r, "avatar": f} for r, f in zip(d["rows"], faces[1:])]
        async with _drawing:
            raw = await asyncio.to_thread(cards.DRAW[kind], d)
        return discord.File(io.BytesIO(raw), filename=f"{kind}.png", description=_describe(data))
    except Exception:
        log.exception("Couldn't draw the %s card, sending the embed instead", kind)
        return None


async def reply(i: discord.Interaction, kind: str, data: dict, embed: discord.Embed, *, ephemeral: bool = False,
                content: str | None = None) -> None:
    await i.response.defer(ephemeral=ephemeral, thinking=True)
    quiet = discord.AllowedMentions.none()
    extra = {"content": content} if content else {}
    file = await make(kind, data)
    if file:
        try:
            await i.followup.send(file=file, ephemeral=ephemeral, allowed_mentions=quiet, **extra)
            return
        except discord.HTTPException as e:
            log.warning("Couldn't upload the %s card (%s), sending the embed instead", kind, e)
    await i.followup.send(embed=embed, ephemeral=ephemeral, allowed_mentions=quiet, **extra)
