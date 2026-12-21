"""Giveaways: /giveaway start, a Join button, automatic winner draw, reroll."""
from __future__ import annotations

import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.channels import find
from cogs.moderation import human, parse_duration
from core.perms import MODS, has_any, role

log = logging.getLogger("ielts-bot")
HOSTS = MODS | {"Events Manager", "Events Host", "Events Team"}


def can_host(m: discord.abc.User) -> bool:
    return has_any(m, HOSTS) or (isinstance(m, discord.Member) and m.guild_permissions.manage_events)


class JoinView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Enter giveaway", emoji="🎁", style=discord.ButtonStyle.success, custom_id="gw:join")
    async def join(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.client.get_cog("Giveaways").toggle(i)


class Giveaways(commands.Cog):
    gw = app_commands.Group(name="giveaway", description="Giveaways", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.watch.start()

    async def cog_unload(self) -> None:
        self.watch.cancel()

    @staticmethod
    def embed(row, count: int, ended: bool = False, winners: list[int] | None = None) -> discord.Embed:
        e = discord.Embed(title=f"🎁  {row['prize']}", color=0x95A5A6 if ended else 0xF1C40F)
        lines = [f"**Hosted by:** <@{row['host_id']}>", f"**Winners:** {row['winners']}"]
        if row["min_level"]:
            lines.append(f"**Requirement:** level {row['min_level']}+")
        lines.append(f"**{'Ended' if ended else 'Ends'}:** <t:{row['end_ts']}:R> (<t:{row['end_ts']}:f>)")
        lines.append(f"**Entries:** {count}")
        if ended:
            lines.append("**Winner(s):** " + (", ".join(f"<@{w}>" for w in winners) if winners else "nobody entered 😔"))
        else:
            lines.append("\nPress the button below to enter. Press it again to leave.")
        e.description = "\n".join(lines)
        return e

    async def toggle(self, i: discord.Interaction) -> None:
        db = self.bot.db
        row = await db.one("SELECT * FROM giveaways WHERE guild_id=? AND msg_id=?", i.guild_id, i.message.id)
        if not row or row["status"] != "running" or row["end_ts"] <= time.time():
            return await i.response.send_message("This giveaway has ended.", ephemeral=True)
        if row["min_level"]:
            from cogs.levels import level_for
            x = await db.one("SELECT xp FROM xp WHERE guild_id=? AND user_id=?", i.guild_id, i.user.id)
            lv = level_for(x["xp"]) if x else 0
            if lv < row["min_level"]:
                return await i.response.send_message(
                    f"You need **level {row['min_level']}** to enter (you are level {lv}). Chat and practise to earn XP!",
                    ephemeral=True)
        have = await db.one("SELECT 1 FROM giveaway_entries WHERE giveaway_id=? AND user_id=?", row["id"], i.user.id)
        if have:
            await db.run("DELETE FROM giveaway_entries WHERE giveaway_id=? AND user_id=?", row["id"], i.user.id)
            msg = "You left the giveaway."
        else:
            await db.run("INSERT OR IGNORE INTO giveaway_entries VALUES(?,?)", row["id"], i.user.id)
            msg = "🎉 You are in! Good luck."
        n = (await db.one("SELECT COUNT(*) c FROM giveaway_entries WHERE giveaway_id=?", row["id"]))["c"]
        await i.response.edit_message(embed=self.embed(row, n))
        await i.followup.send(msg, ephemeral=True)

    @gw.command(name="start", description="Start a giveaway")
    @app_commands.describe(prize="What are they winning?", duration="e.g. 30m, 2h, 3d", winners="How many winners (1-20)",
                           min_level="Optional: minimum XP level to enter", channel="Defaults to the giveaways channel")
    async def start(self, i: discord.Interaction, prize: app_commands.Range[str, 1, 200], duration: str,
                    winners: app_commands.Range[int, 1, 20] = 1, min_level: app_commands.Range[int, 0, 100] = 0,
                    channel: discord.TextChannel | None = None) -> None:
        if not can_host(i.user):
            return await i.response.send_message("🔒 Only Events staff and moderators can host giveaways.", ephemeral=True)
        d = parse_duration(duration)
        if not d or d.total_seconds() < 60 or d.days > 30:
            return await i.response.send_message("Duration must be between 1 minute and 30 days, e.g. `2h` or `3d`.", ephemeral=True)
        ch = channel or find(i.guild, "giveaways")
        if not isinstance(ch, discord.TextChannel):
            return await i.response.send_message("I can't find the giveaways channel. Run `/channelsetup`.", ephemeral=True)
        end = int(time.time() + d.total_seconds())
        gid = await self.bot.db.run(
            "INSERT INTO giveaways(guild_id,channel_id,prize,host_id,winners,end_ts,min_level) VALUES(?,?,?,?,?,?,?)",
            i.guild_id, ch.id, prize, i.user.id, winners, end, min_level)
        row = await self.bot.db.one("SELECT * FROM giveaways WHERE id=?", gid)
        ping = role(i.guild, "Giveaways")
        try:
            msg = await ch.send(content=ping.mention if ping else None, embed=self.embed(row, 0), view=JoinView(),
                                allowed_mentions=discord.AllowedMentions(roles=True))
        except discord.HTTPException as e:
            await self.bot.db.run("DELETE FROM giveaways WHERE id=?", gid)
            return await i.response.send_message(f"Couldn't post there: {e}", ephemeral=True)
        await self.bot.db.run("UPDATE giveaways SET msg_id=? WHERE id=?", msg.id, gid)
        await i.response.send_message(f"✅ Giveaway **#{gid}** started in {ch.mention}, ends in {human(d)}.", ephemeral=True)

    async def finish(self, row, reroll: bool = False) -> list[int]:
        db = self.bot.db
        guild = self.bot.get_guild(row["guild_id"])
        if guild is None:
            return []
        ids = [r["user_id"] for r in await db.all("SELECT user_id FROM giveaway_entries WHERE giveaway_id=?", row["id"])]
        pool = [u for u in ids if (m := guild.get_member(u)) and not m.bot]
        if reroll:
            old = {int(x) for x in row["winner_ids"].split(",") if x}
            pool = [u for u in pool if u not in old] or pool
        won = random.sample(pool, min(row["winners"] if not reroll else 1, len(pool)))
        allw = won if reroll is False else [int(x) for x in row["winner_ids"].split(",") if x] + won
        await db.run("UPDATE giveaways SET status='ended', winner_ids=? WHERE id=?", ",".join(map(str, allw)), row["id"])
        ch = guild.get_channel(row["channel_id"])
        if ch:
            try:
                msg = await ch.fetch_message(row["msg_id"])
                await msg.edit(embed=self.embed(row, len(ids), True, allw), view=None)
                text = (f"🎉 Congratulations {', '.join(f'<@{w}>' for w in won)}! You won **{row['prize']}**. "
                        f"Please contact <@{row['host_id']}> to claim it." if won else
                        f"Nobody entered the giveaway for **{row['prize']}**.")
                await msg.reply(text, allowed_mentions=discord.AllowedMentions(users=True))
            except discord.HTTPException:
                log.warning("could not update giveaway %s", row["id"])
        for w in won:
            m = guild.get_member(w)
            ew = role(guild, "Event Winner")
            if m and ew:
                try:
                    await m.add_roles(ew, reason="Giveaway winner")
                except discord.HTTPException:
                    pass
        return won

    @tasks.loop(seconds=30)
    async def watch(self) -> None:
        for row in await self.bot.db.all("SELECT * FROM giveaways WHERE status='running' AND end_ts<=?", int(time.time())):
            try:
                await self.finish(row)
            except Exception:
                log.exception("giveaway %s failed", row["id"])
                await self.bot.db.run("UPDATE giveaways SET status='ended' WHERE id=?", row["id"])

    @watch.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    @gw.command(name="end", description="End a giveaway now and draw the winners")
    async def end(self, i: discord.Interaction, giveaway_id: int) -> None:
        if not can_host(i.user):
            return await i.response.send_message("🔒 Not allowed.", ephemeral=True)
        row = await self.bot.db.one("SELECT * FROM giveaways WHERE id=? AND guild_id=?", giveaway_id, i.guild_id)
        if not row or row["status"] != "running":
            return await i.response.send_message("No running giveaway with that number.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await self.finish(row)
        await i.followup.send("✅ Ended.", ephemeral=True)

    @gw.command(name="reroll", description="Pick one more winner for an ended giveaway")
    async def reroll(self, i: discord.Interaction, giveaway_id: int) -> None:
        if not can_host(i.user):
            return await i.response.send_message("🔒 Not allowed.", ephemeral=True)
        row = await self.bot.db.one("SELECT * FROM giveaways WHERE id=? AND guild_id=?", giveaway_id, i.guild_id)
        if not row or row["status"] != "ended":
            return await i.response.send_message("That giveaway has not ended yet.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        won = await self.finish(row, reroll=True)
        await i.followup.send(f"🔁 New winner: {', '.join(f'<@{w}>' for w in won)}" if won else "No other entrants.", ephemeral=True)

    @gw.command(name="list", description="Running giveaways")
    async def list_(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT * FROM giveaways WHERE guild_id=? AND status='running' ORDER BY end_ts", i.guild_id)
        text = "\n".join(f"**#{r['id']}** · {r['prize']} · ends <t:{r['end_ts']}:R>" for r in rows) or "No giveaways running."
        await i.response.send_message(text, ephemeral=True)


def persistent_views() -> list[discord.ui.View]:
    return [JoinView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Giveaways(bot))
