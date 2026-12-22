"""/remind: personal reminders by DM (falls back to the channel if DMs are closed)."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.timeparse import WHEN_HELP, parse_when

MAX_ACTIVE = 10


class Reminders(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.loop.start()

    async def cog_unload(self) -> None:
        self.loop.cancel()

    @app_commands.command(name="remind", description="Remind me later, e.g. /remind 2h Do a Writing Task 1")
    @app_commands.guild_only()
    @app_commands.describe(when="30m, 2h, 1d, 1d12h or 2026-12-31 18:30 (server time)", text="What to remind you about")
    async def remind(self, i: discord.Interaction, when: str, text: app_commands.Range[str, 1, 300]) -> None:
        due = parse_when(when)
        if not due or due < time.time() + 30 or due > time.time() + 365 * 86400:
            return await i.response.send_message(f"⚠️ I couldn't read that time (30 seconds to 1 year). {WHEN_HELP}", ephemeral=True)
        n = (await self.bot.db.one("SELECT COUNT(*) c FROM reminders WHERE user_id=? AND done=0", i.user.id))["c"]
        if n >= MAX_ACTIVE:
            return await i.response.send_message(f"You already have {MAX_ACTIVE} reminders. Cancel one with `/reminders`.", ephemeral=True)
        await self.bot.db.run("INSERT INTO reminders(guild_id,user_id,channel_id,text,due) VALUES(?,?,?,?,?)",
                              i.guild_id, i.user.id, i.channel_id, text, due)
        await i.response.send_message(f"⏰ Okay! I'll remind you <t:{due}:R> (<t:{due}:f>).", ephemeral=True)

    @app_commands.command(name="reminders", description="Your reminders")
    @app_commands.guild_only()
    @app_commands.describe(cancel="Number of a reminder to cancel")
    async def reminders(self, i: discord.Interaction, cancel: int = 0) -> None:
        if cancel:
            await self.bot.db.run("UPDATE reminders SET done=2 WHERE id=? AND user_id=? AND done=0", cancel, i.user.id)
        rows = await self.bot.db.all("SELECT * FROM reminders WHERE user_id=? AND done=0 ORDER BY due", i.user.id)
        await i.response.send_message("\n".join(f"**#{r['id']}** <t:{r['due']}:R> · {r['text']}" for r in rows) or "You have no reminders.", ephemeral=True)

    @tasks.loop(seconds=45)
    async def loop(self) -> None:
        for r in await self.bot.db.all("SELECT * FROM reminders WHERE done=0 AND due<=?", int(time.time())):
            await self.bot.db.run("UPDATE reminders SET done=1 WHERE id=?", r["id"])
            user = self.bot.get_user(r["user_id"])
            text = f"⏰ **Reminder:** {r['text']}"
            try:
                if user is None:
                    user = await self.bot.fetch_user(r["user_id"])
                await user.send(text)
            except discord.HTTPException:
                ch = self.bot.get_channel(r["channel_id"])
                if ch:
                    try:
                        await ch.send(f"<@{r['user_id']}> {text}", allowed_mentions=discord.AllowedMentions(users=True))
                    except discord.HTTPException:
                        pass

    @loop.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Reminders(bot))
