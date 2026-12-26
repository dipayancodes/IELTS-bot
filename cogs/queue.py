"""Teacher queue: what is waiting for a teacher, and a nudge when homework has waited too long."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.channels import find, post
from core.gate import may_run
from core.perms import role

log = logging.getLogger("ielts-bot")
LATE_HOURS = 48


class Queue(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.nudge.start()

    async def cog_unload(self) -> None:
        self.nudge.cancel()

    async def pending(self, guild_id: int):
        return await self.bot.db.all("SELECT * FROM homework WHERE guild_id=? AND status='pending' ORDER BY created", guild_id)

    def link(self, guild: discord.Guild, msg_id: int) -> str:
        ch = find(guild, "homework-submissions")
        return f"https://discord.com/channels/{guild.id}/{ch.id}/{msg_id}" if ch else ""

    @app_commands.command(name="queue", description="What's waiting for teachers: homework and score claims")
    @app_commands.guild_only()
    async def queue(self, i: discord.Interaction) -> None:
        if not may_run(i.user, "queue"):
            return await i.response.send_message("🔒 Teachers only.", ephemeral=True)
        hw = await self.pending(i.guild_id)
        claims = (await self.bot.db.one("SELECT COUNT(*) c FROM scoreclaims WHERE guild_id=? AND status='pending'", i.guild_id))["c"]
        now = int(time.time())
        late = [r for r in hw if now - r["created"] > LATE_HOURS * 3600]
        e = discord.Embed(title="📥  Teacher queue", color=0xEF4444 if late else 0x57F287)
        e.add_field(name="Homework waiting", value=str(len(hw)))
        e.add_field(name=f"Waiting over {LATE_HOURS}h", value=str(len(late)))
        e.add_field(name="Score claims", value=str(claims))
        lines = []
        for r in hw[:8]:
            hrs = (now - r["created"]) // 3600
            url = self.link(i.guild, r["msg_id"]) if r["msg_id"] else ""
            lines.append(f"{'🔴' if hrs > LATE_HOURS else '🟡'} **{r['task'][:50]}** by <@{r['user_id']}> · {hrs}h" + (f" · [open]({url})" if url else ""))
        e.add_field(name="Oldest first", value="\n".join(lines) or "Nothing waiting. 🎉", inline=False)
        await i.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @tasks.loop(hours=3)
    async def nudge(self) -> None:
        now = int(time.time())
        for g in self.bot.guilds:
            late = [r for r in await self.pending(g.id) if now - r["created"] > LATE_HOURS * 3600]
            if not late:
                continue
            last = int(await self.bot.db.get(g.id, "queue_nudge", "0") or 0)
            if now - last < 24 * 3600:
                continue
            await self.bot.db.put(g.id, "queue_nudge", str(now))
            staff = role(g, "Teaching Staff")
            ch = find(g, "teacher-lounge") or find(g, "homework-submissions")
            if ch:
                try:
                    await ch.send(content=staff.mention if staff else None,
                                  embed=discord.Embed(title="⏰ Homework is waiting", color=0xEF4444,
                                                      description=f"**{len(late)}** submission(s) have waited more than {LATE_HOURS} hours. "
                                                                  "Students are counting on you! Use `/queue` to see them."),
                                  allowed_mentions=discord.AllowedMentions(roles=True))
                except discord.HTTPException:
                    pass

    @nudge.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Queue(bot))
