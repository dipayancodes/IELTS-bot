"""/swap: peer writing swap. Two members who each have an essay are paired to give each other feedback."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find

WAIT = 24 * 3600
CHECK = ("**Task response:** did they answer every part of the question, with a clear position?\n"
         "**Coherence:** is each paragraph about one idea, with clear linking?\n"
         "**Vocabulary:** which words were strong, and which were repeated?\n"
         "**Grammar:** note 2 repeated errors and 1 sentence done really well.")


class Swap(commands.Cog):
    swap = app_commands.Group(name="swap", description="Swap essays with a partner for feedback", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.queue: dict[int, list[tuple[int, str, float]]] = {}

    @swap.command(name="join", description="Find a partner to swap essays with")
    @app_commands.describe(task="Which writing task you want feedback on")
    @app_commands.choices(task=[app_commands.Choice(name="Task 1", value="Task 1"), app_commands.Choice(name="Task 2", value="Task 2")])
    async def join(self, i: discord.Interaction, task: app_commands.Choice[str]) -> None:
        g = i.guild
        q = self.queue.setdefault(g.id, [])
        now = time.time()
        q[:] = [x for x in q if now - x[2] < WAIT and g.get_member(x[0])]
        if any(u == i.user.id for u, _, _ in q):
            return await i.response.send_message("You're already waiting for a partner. I'll tag you when one joins (24 hours).", ephemeral=True)
        match = next(((u, t, ts) for u, t, ts in q if t == task.value), None)
        if not match:
            q.append((i.user.id, task.value, now))
            return await i.response.send_message(f"⏳ You're in the **{task.value}** swap queue. I'll tag you when a partner joins. Cancel with `/swap leave`.", ephemeral=True)
        q.remove(match)
        partner = g.get_member(match[0])
        e = discord.Embed(title=f"✍️  Writing swap · {task.value}", color=0x6366F1, description=(
            f"{i.user.mention} and {partner.mention}, you're paired!\n\n"
            "**How it works**\n1. Each of you posts your essay in a thread here (write the word count).\n"
            "2. Read your partner's essay and reply in the thread within 48 hours.\n"
            "3. Use this checklist, and be kind and specific.\n\n" + CHECK))
        ch = find(g, "peer-review") or find(g, "writing-feedback")
        sent = None
        if isinstance(ch, discord.TextChannel):
            try:
                sent = await ch.send(content=f"{i.user.mention} {partner.mention}", embed=e,
                                     allowed_mentions=discord.AllowedMentions(users=[i.user, partner]))
                await sent.create_thread(name=f"Swap: {i.user.display_name} + {partner.display_name}", auto_archive_duration=4320)
            except discord.HTTPException:
                pass
        if sent is None:
            for u in (i.user, partner):
                try:
                    await u.send(embed=e)
                except discord.HTTPException:
                    pass
        await i.response.send_message(f"✅ Paired with {partner.mention}! " + (f"Go to {sent.channel.mention}." if sent else "Check your DMs."), ephemeral=True)

    @swap.command(name="leave", description="Leave the swap queue")
    async def leave(self, i: discord.Interaction) -> None:
        q = self.queue.get(i.guild_id, [])
        n = len(q)
        q[:] = [x for x in q if x[0] != i.user.id]
        await i.response.send_message("✅ Removed." if len(q) < n else "You weren't in the queue.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Swap(bot))
