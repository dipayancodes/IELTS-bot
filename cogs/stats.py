"""Server stats: /serverstats report, an optional live member counter channel, and a weekly growth report."""
from __future__ import annotations

import logging
import time
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import config
from core.channels import post
from core.perms import MODS, has_any

log = logging.getLogger("ielts-bot")
DAY = 86400


class Stats(commands.Cog):
    serverstats = app_commands.Group(name="serverstats", description="Server growth and activity", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.loop.start()

    async def cog_unload(self) -> None:
        self.loop.cancel()

    # ---- join/leave history ----
    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member) -> None:
        if not m.bot:
            await self.bot.db.run("INSERT INTO member_log VALUES(?,?,?,?)", m.guild.id, m.id, "join", int(time.time()))

    @commands.Cog.listener()
    async def on_member_remove(self, m: discord.Member) -> None:
        if not m.bot:
            await self.bot.db.run("INSERT INTO member_log VALUES(?,?,?,?)", m.guild.id, m.id, "leave", int(time.time()))

    async def build(self, g: discord.Guild, days: int = 7) -> discord.Embed:
        db, since = self.bot.db, int(time.time()) - days * DAY
        n = lambda r: r["c"] if r else 0
        joins = n(await db.one("SELECT COUNT(*) c FROM member_log WHERE guild_id=? AND kind='join' AND ts>?", g.id, since))
        leaves = n(await db.one("SELECT COUNT(*) c FROM member_log WHERE guild_id=? AND kind='leave' AND ts>?", g.id, since))
        from cogs.levels import week_key
        wk = week_key()
        active = await db.one("SELECT COUNT(*) c, COALESCE(SUM(xp),0) x FROM xp_week WHERE guild_id=? AND week=?", g.id, wk)
        tickets = n(await db.one("SELECT COUNT(*) c FROM tickets WHERE guild_id=? AND created>?", g.id, since))
        hw = n(await db.one("SELECT COUNT(*) c FROM homework WHERE guild_id=? AND created>?", g.id, since))
        classes = n(await db.one("SELECT COUNT(*) c FROM classes WHERE guild_id=? AND start_ts>? AND start_ts<? AND cancelled=0", g.id, since, int(time.time())))
        humans = sum(1 for m in g.members if not m.bot) or g.member_count
        e = discord.Embed(title=f"📈  {g.name} · last {days} days", color=0x5865F2, timestamp=discord.utils.utcnow())
        e.add_field(name="Members", value=f"**{humans:,}**\n+{joins} joined · -{leaves} left · net {joins - leaves:+d}")
        e.add_field(name="Active this week", value=f"**{active['c']}** members\n{active['x']:,} XP earned")
        e.add_field(name="Learning", value=f"{classes} sessions held\n{hw} homework submissions\n{tickets} tickets")
        e.set_footer(text="Counts use data the bot has seen since it was added")
        return e

    @serverstats.command(name="report", description="Growth and activity report (staff)")
    async def report(self, i: discord.Interaction, days: app_commands.Range[int, 1, 90] = 7) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Staff only.", ephemeral=True)
        await i.response.send_message(embed=await self.build(i.guild, days), ephemeral=True)

    @serverstats.command(name="counter", description="Show a live member count as a locked channel name (admin)")
    @app_commands.describe(enabled="Turn the counter on or off")
    async def counter(self, i: discord.Interaction, enabled: bool) -> None:
        if not i.user.guild_permissions.administrator:
            return await i.response.send_message("🔒 Admins only.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        g = i.guild
        cid = int(await self.bot.db.get(g.id, "counter_ch", "0") or 0)
        ch = g.get_channel(cid) if cid else None
        if not enabled:
            if ch:
                try:
                    await ch.delete(reason="Member counter off")
                except discord.HTTPException:
                    pass
            await self.bot.db.put(g.id, "counter_ch", "0")
            return await i.followup.send("✅ Counter removed.", ephemeral=True)
        if ch is None:
            try:
                ch = await g.create_voice_channel(self.label(g), overwrites={g.default_role: discord.PermissionOverwrite(connect=False, view_channel=True)},
                                                  position=0, reason="Member counter")
            except discord.HTTPException as e:
                return await i.followup.send(f"⚠️ I couldn't create it: {e}", ephemeral=True)
            await self.bot.db.put(g.id, "counter_ch", str(ch.id))
        await i.followup.send(f"✅ Counter is on: {ch.mention}. It updates every 15 minutes.", ephemeral=True)

    @staticmethod
    def label(g: discord.Guild) -> str:
        return f"👥 Members: {sum(1 for m in g.members if not m.bot) or g.member_count:,}"

    @tasks.loop(minutes=15)
    async def loop(self) -> None:
        now = datetime.now(config.TZ)
        for g in self.bot.guilds:
            cid = int(await self.bot.db.get(g.id, "counter_ch", "0") or 0)
            ch = g.get_channel(cid) if cid else None
            if ch and ch.name != self.label(g):
                try:
                    await ch.edit(name=self.label(g), reason="Member counter")
                except discord.HTTPException:
                    pass
            # weekly report on Mondays after the daily hour
            key = f"{now.isocalendar().year}-W{now.isocalendar().week}"
            if now.weekday() == 0 and now.hour >= config.DAILY_HOUR and await self.bot.db.get(g.id, "stats_week") != key:
                await self.bot.db.put(g.id, "stats_week", key)
                await post(g, "mod-chat", embed=await self.build(g, 7))

    @loop.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Stats(bot))
