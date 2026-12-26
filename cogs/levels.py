"""XP from chatting and voice, automatic rank roles, level-up posts and a live leaderboard."""
from __future__ import annotations

import logging
import math
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.cardkit import find_user, make, name_of, reply
from core.channels import find, post

log = logging.getLogger("ielts-bot")

# (minimum level, rank role) - highest first
RANKS = ((50, "Distinguished Scholar"), (40, "Advanced Scholar"), (30, "Scholar"), (20, "Dedicated Learner"),
         (10, "Active Learner"), (5, "Learner"), (0, "Newcomer"))
RANK_NAMES = {n for _, n in RANKS}
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


def week_key(d=None) -> str:
    """ISO week in the server time zone, e.g. 2026-W52."""
    from datetime import datetime
    from core.config import TZ
    y, w, _ = (d or datetime.now(TZ)).isocalendar()
    return f"{y}-W{w:02d}"


def total_xp(level: int) -> int:
    """XP needed to reach `level`."""
    return 10 * level * level + 50 * level


def level_for(xp: int) -> int:
    return max(0, int((-50 + math.sqrt(2500 + 40 * max(xp, 0))) / 20))


def rank_for(level: int) -> str:
    return next(name for lv, name in RANKS if level >= lv)


def mini_bar(frac: float, width: int = 14) -> str:
    n = max(0, min(width, int(width * frac)))
    return "█" * n + "░" * (width - n)


class Levels(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._cool: dict[tuple[int, int], float] = {}
        self._board_key: dict[int, str] = {}

    async def cog_load(self) -> None:
        self.voice_loop.start()
        self.board_loop.start()

    async def cog_unload(self) -> None:
        self.voice_loop.cancel()
        self.board_loop.cancel()

    # ---------------------------------------------------------------- core
    async def add_xp(self, member: discord.Member, amount: int, *, msgs: int = 0, voice: int = 0) -> int:
        db, g, u = self.bot.db, member.guild.id, member.id
        row = await db.one("SELECT xp FROM xp WHERE guild_id=? AND user_id=?", g, u)
        old = row["xp"] if row else 0
        new = max(0, old + amount)
        await db.run(
            "INSERT INTO xp(guild_id,user_id,xp,msgs,voice_secs) VALUES(?,?,?,?,?) "
            "ON CONFLICT(guild_id,user_id) DO UPDATE SET xp=excluded.xp, msgs=msgs+excluded.msgs, "
            "voice_secs=voice_secs+excluded.voice_secs", g, u, new, msgs, voice)
        if amount > 0:
            await db.run(
                "INSERT INTO xp_week(guild_id,user_id,week,xp) VALUES(?,?,?,?) "
                "ON CONFLICT(guild_id,user_id,week) DO UPDATE SET xp=xp+excluded.xp",
                g, u, week_key(), amount)
        lo, ln = level_for(old), level_for(new)
        await self.sync_rank(member, ln, announce=ln > lo)
        return new

    async def sync_rank(self, member: discord.Member, level: int, announce: bool = False) -> None:
        target_name = rank_for(level)
        have = {r.name for r in member.roles}
        changed = False
        if target_name not in have or (have & (RANK_NAMES - {target_name})):
            target = discord.utils.get(member.guild.roles, name=target_name)
            if target:
                stale = [r for r in member.roles if r.name in RANK_NAMES and r.name != target_name]
                try:
                    if stale:
                        await member.remove_roles(*stale, reason="Rank update")
                    if target not in member.roles:
                        await member.add_roles(target, reason=f"Reached level {level}")
                    changed = True
                except discord.HTTPException as e:
                    log.warning("Couldn't update rank for %s: %s", member, e)
        if announce:
            e = discord.Embed(title="⬆️  Level up!", color=0x5865F2,
                              description=f"{member.mention} reached **level {level}**"
                                          + (f" and is now a **{target_name}**! 🎓" if changed else "!"))
            e.set_thumbnail(url=member.display_avatar.url)
            await post(member.guild, "level-ups", embed=e,
                       allowed_mentions=discord.AllowedMentions(users=[member]))

    # ---------------------------------------------------------------- earning
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot or not isinstance(message.author, discord.Member):
            return
        if getattr(message.channel, "name", "").endswith("bot-commands"):
            return
        key, now = (message.guild.id, message.author.id), time.monotonic()
        if now - self._cool.get(key, 0) < 60:
            return
        self._cool[key] = now
        await self.add_xp(message.author, random.randint(15, 25), msgs=1)

    @tasks.loop(minutes=1)
    async def voice_loop(self) -> None:
        for guild in self.bot.guilds:
            for vc in (*guild.voice_channels, *guild.stage_channels):
                if vc == guild.afk_channel:
                    continue
                humans = [m for m in vc.members if not m.bot]
                if len(humans) < 2:
                    continue
                for m in humans:
                    if m.voice and not (m.voice.self_deaf or m.voice.deaf):
                        await self.add_xp(m, 5, voice=60)

    @voice_loop.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    # ---------------------------------------------------------------- leaderboard
    async def _board_embed(self, guild: discord.Guild) -> discord.Embed:
        rows = await self.bot.db.all("SELECT user_id, xp FROM xp WHERE guild_id=? ORDER BY xp DESC LIMIT 15", guild.id)
        lines = [f"`{i:>2}.` {MEDALS.get(i, '▫️')} <@{r['user_id']}> · **Lv {level_for(r['xp'])}** · {r['xp']:,} XP"
                 for i, r in enumerate(rows, 1)] or ["*No XP earned yet. Start chatting!*"]
        e = discord.Embed(title="🏆  Server leaderboard", description="\n".join(lines), color=0xF59E0B)
        e.set_footer(text="Updates every 10 minutes · XP comes from chatting and studying together in voice")
        e.timestamp = discord.utils.utcnow()
        return e

    async def _board_data(self, guild: discord.Guild) -> dict:
        rows = await self.bot.db.all("SELECT user_id, xp FROM xp WHERE guild_id=? ORDER BY xp DESC LIMIT 10", guild.id)
        out = []
        for r in rows:
            u = find_user(self.bot, guild, r["user_id"])
            out.append({"name": name_of(u), "avatar": u, "value": f"{r['xp']:,} XP", "note": f"Lv {level_for(r['xp'])}", "score": r["xp"]})
        return {"title": "Server leaderboard", "sub": "Top 10 by total XP", "rows": out, "empty": "No XP earned yet. Start chatting!"}

    async def _board_message(self, guild: discord.Guild) -> tuple[dict, str]:
        """-> (what to send, a key that only changes when the board does)"""
        data = await self._board_data(guild)
        key = repr([(r["name"], r["value"], str(r["avatar"] and r["avatar"].display_avatar.url)) for r in data["rows"]])
        file = await make("board", data)
        return ({"file": file, "embed": None} if file else {"file": None, "embed": await self._board_embed(guild)}), key

    async def setup_board(self, guild: discord.Guild) -> discord.abc.GuildChannel | None:
        ch = find(guild, "leaderboard")
        if ch is None:
            return None
        old = await self.bot.db.get(guild.id, "lb_msg")
        if old:
            try:
                await (await ch.fetch_message(int(old))).delete()
            except discord.HTTPException:
                pass
        out, key = await self._board_message(guild)
        msg = await ch.send(**{k: v for k, v in out.items() if v is not None})
        self._board_key[guild.id] = key
        await self.bot.db.put(guild.id, "lb_msg", str(msg.id))
        return ch

    @tasks.loop(minutes=10)
    async def board_loop(self) -> None:
        for guild in self.bot.guilds:
            mid = await self.bot.db.get(guild.id, "lb_msg")
            ch = find(guild, "leaderboard")
            if not mid or ch is None:
                continue
            try:
                msg = await ch.fetch_message(int(mid))
                out, key = await self._board_message(guild)
                if self._board_key.get(guild.id) == key:
                    continue                     # nothing changed, so nothing to upload
                await msg.edit(embed=out["embed"], attachments=[out["file"]] if out["file"] else [])
                self._board_key[guild.id] = key
            except discord.NotFound:
                await self.setup_board(guild)
            except discord.HTTPException:
                pass

    @board_loop.before_loop
    async def _wait2(self) -> None:
        await self.bot.wait_until_ready()

    # ---------------------------------------------------------------- commands
    @app_commands.command(name="rank", description="See your level, XP and rank (or someone else's)")
    @app_commands.guild_only()
    async def rank(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        member = member or interaction.user
        row = await self.bot.db.one("SELECT xp, msgs, voice_secs FROM xp WHERE guild_id=? AND user_id=?",
                                    interaction.guild.id, member.id)
        xp = row["xp"] if row else 0
        lvl = level_for(xp)
        base, nxt = total_xp(lvl), total_xp(lvl + 1)
        pos = (await self.bot.db.one("SELECT COUNT(*) c FROM xp WHERE guild_id=? AND xp>?",
                                     interaction.guild.id, xp))["c"] + 1
        e = discord.Embed(title=f"{member.display_name}", color=0x5865F2)
        e.set_thumbnail(url=member.display_avatar.url)
        e.add_field(name="Rank", value=f"**{rank_for(lvl)}**")
        e.add_field(name="Level", value=f"**{lvl}**")
        e.add_field(name="Leaderboard", value=f"**#{pos}**")
        e.add_field(name=f"Progress to level {lvl + 1}",
                    value=f"`{mini_bar((xp - base) / (nxt - base))}` {xp - base:,} / {nxt - base:,} XP", inline=False)
        if row:
            e.set_footer(text=f"{xp:,} XP total · {row['msgs']:,} messages · {row['voice_secs'] // 3600}h in voice")
        await reply(interaction, "rank", {
            "avatar": member, "name": name_of(member), "sub": rank_for(lvl),
            "stats": [("Level", str(lvl)), ("Server rank", f"#{pos}"), ("Messages", f"{row['msgs'] if row else 0:,}"),
                      ("In voice", f"{(row['voice_secs'] if row else 0) // 3600} h")],
            "bar_left": f"{xp:,} XP", "bar_right": f"{xp - base:,} / {nxt - base:,} XP to level {lvl + 1}",
            "frac": (xp - base) / (nxt - base)}, e)

    @app_commands.command(name="leaderboard", description="Top 10 members by XP")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        await reply(interaction, "board", await self._board_data(interaction.guild), await self._board_embed(interaction.guild))

    @app_commands.command(name="givexp", description="Give or remove XP (admins only)")
    @app_commands.describe(amount="Use a negative number to remove XP")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def givexp(self, interaction: discord.Interaction, member: discord.Member, amount: int) -> None:
        await interaction.response.defer(ephemeral=True)
        new = await self.add_xp(member, amount)
        await interaction.followup.send(f"✅ {member.mention} now has **{new:,} XP** (level {level_for(new)}).")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Levels(bot))
