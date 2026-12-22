"""Speaking partner matcher: /speakingmatch join pairs two members, opens a private voice room and gives a cue card."""
from __future__ import annotations

import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import bank
from core.channels import find

log = logging.getLogger("ielts-bot")
WAIT = 10 * 60


class SpeakingMatch(commands.Cog):
    sm = app_commands.Group(name="speakingmatch", description="Find someone to practise speaking with right now", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.queue: dict[int, list[tuple[int, float]]] = {}   # guild -> [(user id, joined at)]
        self.prune.start()

    async def cog_unload(self) -> None:
        self.prune.cancel()

    @tasks.loop(minutes=1)
    async def prune(self) -> None:
        now = time.monotonic()
        for gid, q in self.queue.items():
            q[:] = [(u, t) for u, t in q if now - t < WAIT]

    @prune.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    def card(self) -> tuple[str, list[str], list[str]]:
        return random.choice(bank.CUE_CARDS)

    @sm.command(name="join", description="Join the queue. When someone else joins, I'll set up a private room")
    async def join(self, i: discord.Interaction) -> None:
        g = i.guild
        q = self.queue.setdefault(g.id, [])
        now = time.monotonic()
        q[:] = [(u, t) for u, t in q if now - t < WAIT]
        if any(u == i.user.id for u, _ in q):
            return await i.response.send_message("You're already in the queue. Stay around, it lasts 10 minutes.", ephemeral=True)
        others = [(u, t) for u, t in q if u != i.user.id and g.get_member(u)]
        if not others:
            q.append((i.user.id, now))
            where = find(g, "speaking-partner-finder")
            return await i.response.send_message(
                f"⏳ You're in the queue. I'll tag you in {where.mention if where else 'the speaking channel'} when a partner joins (10 minutes). "
                "Use `/speakingmatch leave` to cancel.", ephemeral=True)
        partner_id, _ = others[0]
        q[:] = [(u, t) for u, t in q if u != partner_id]
        partner = g.get_member(partner_id)
        await i.response.defer(ephemeral=True)
        rooms = self.bot.get_cog("VoiceRooms")
        if rooms is None:
            return await i.followup.send("Voice rooms aren't available right now.", ephemeral=True)
        try:
            room = await rooms.make_room(g, f"🗣️┃{i.user.display_name} & {partner.display_name}", None, kind="speaking", limit=2,
                                         only=[i.user, partner])
        except discord.HTTPException as e:
            q.append((partner_id, time.monotonic()))
            return await i.followup.send(f"⚠️ I couldn't create the room: {e}", ephemeral=True)
        topic, points, part3 = self.card()
        e = discord.Embed(title="🗣️  Speaking practice match", color=0xEC4899, description=(
            f"{i.user.mention} and {partner.mention}, you're paired! Join {room.mention} now (it deletes itself when you leave).\n\n"
            f"**Cue card:** {topic}\n" + "\n".join(f"• You should say: {p}" for p in points[:4])
            + "\n\n**How to practise**\n1. One of you speaks for 1 to 2 minutes while the other listens and takes notes.\n"
              "2. The listener asks 2 follow-up questions.\n3. Swap roles and give each other one thing done well and one to improve.\n\n"
            + "**Part 3 questions:** " + " · ".join(part3[:2])))
        ch = find(g, "speaking-partner-finder")
        sent = None
        if isinstance(ch, discord.TextChannel):
            try:
                sent = await ch.send(content=f"{i.user.mention} {partner.mention}", embed=e,
                                     allowed_mentions=discord.AllowedMentions(users=[i.user, partner]))
            except discord.HTTPException:
                pass
        if sent is None:
            for u in (i.user, partner):
                try:
                    await u.send(embed=e)
                except discord.HTTPException:
                    pass
        await i.followup.send(f"✅ Matched with {partner.mention}! Join {room.mention}.", ephemeral=True)

    @sm.command(name="leave", description="Leave the queue")
    async def leave(self, i: discord.Interaction) -> None:
        q = self.queue.get(i.guild_id, [])
        n = len(q)
        q[:] = [(u, t) for u, t in q if u != i.user.id]
        await i.response.send_message("✅ You left the queue." if len(q) < n else "You weren't in the queue.", ephemeral=True)

    @sm.command(name="queue", description="How many people are waiting")
    async def waiting(self, i: discord.Interaction) -> None:
        n = len([1 for u, t in self.queue.get(i.guild_id, []) if time.monotonic() - t < WAIT])
        await i.response.send_message(f"🕒 {n} member{'s' if n != 1 else ''} waiting for a speaking partner." if n else "Nobody is waiting yet. Be the first with `/speakingmatch join`!", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SpeakingMatch(bot))
