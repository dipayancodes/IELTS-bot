"""Moderation commands with a numbered case log, plus light automatic protection."""
from __future__ import annotations

import logging
import re
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find, post
from core.perms import MODS, TEACH, has_any, mark

log = logging.getLogger("ielts-bot")

UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
ICON = {"warn": "⚠️", "timeout": "⏳", "untimeout": "✅", "kick": "👢", "ban": "🔨", "unban": "♻️", "automod": "🤖"}
COLOR = {"warn": 0xF59E0B, "timeout": 0xF97316, "untimeout": 0x57F287, "kick": 0xEF4444, "ban": 0xB91C1C,
         "unban": 0x57F287, "automod": 0x6366F1}
LOGCH = {"warn": "warn-log", "timeout": "timeout-log", "untimeout": "timeout-log", "kick": "kick-log",
         "ban": "ban-log", "unban": "ban-log", "automod": "automod-log"}
INVITE = re.compile(r"(?:discord\.gg|discord(?:app)?\.com/invite)/[\w-]+", re.I)
INVITE_OK = {"partnerships", "invite-friends", "partnership-outreach", "partners"}


def parse_duration(text: str) -> timedelta | None:
    m = re.fullmatch(r"\s*(\d+)\s*([smhdw])\s*", text.lower())
    return timedelta(seconds=int(m[1]) * UNITS[m[2]]) if m else None


def human(td: timedelta) -> str:
    s = int(td.total_seconds())
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{s // n}{unit}"
    return f"{s}s"


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._hist: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=12))

    # ----------------------------------------------------------------- helpers
    def _check(self, i: discord.Interaction, target: discord.abc.User) -> str | None:
        guild = i.guild
        if target.id == i.user.id:
            return "You can't do that to yourself."
        if target.id == self.bot.user.id:
            return "Nice try 🙂"
        if not isinstance(target, discord.Member):
            return None  # not in the server: nothing to rank-check
        if target.id == guild.owner_id:
            return "You can't moderate the server owner."
        if i.user.id != guild.owner_id and i.user.top_role <= target.top_role:
            return "That member's top role is the same as or higher than yours."
        if guild.me.top_role <= target.top_role:
            return "My role must be above theirs. Move my role higher in Server Settings → Roles."
        return None

    async def _case(self, guild, user, mod, action: str, reason: str, seconds: int | None = None):
        cid = await self.bot.db.run(
            "INSERT INTO cases(guild_id,user_id,mod_id,action,reason,created,duration) VALUES(?,?,?,?,?,?,?)",
            guild.id, user.id, mod.id, action, reason, int(time.time()), seconds)
        e = discord.Embed(title=f"{ICON[action]}  {action.title()} · Case #{cid}", color=COLOR[action],
                          timestamp=discord.utils.utcnow())
        e.add_field(name="Member", value=f"{user.mention}\n`{user.id}`")
        e.add_field(name="Moderator", value=mod.mention)
        if seconds:
            e.add_field(name="Duration", value=human(timedelta(seconds=seconds)))
        e.add_field(name="Reason", value=reason[:1000], inline=False)
        await post(guild, LOGCH[action], embed=e)
        await post(guild, "mod-log", embed=e)
        return cid

    async def _dm(self, user, guild, action: str, reason: str, extra: str = "") -> bool:
        appeal = find(guild, "ban-appeals")
        e = discord.Embed(title=f"{ICON[action]} {action.title()} · {guild.name}", color=COLOR[action],
                          description=f"**Reason:** {reason}\n{extra}")
        if action in ("kick", "ban", "timeout") and appeal:
            e.set_footer(text="If you think this was a mistake you can appeal in the server's ban-appeals channel.")
        try:
            await user.send(embed=e)
            return True
        except discord.HTTPException:
            return False

    @staticmethod
    def _err(i, msg):
        return i.response.send_message("⚠️ " + msg, ephemeral=True)

    # ----------------------------------------------------------------- commands
    @app_commands.command(name="warn", description="Warn a member (3 warnings in 30 days = automatic 1h timeout)")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, i: discord.Interaction, member: discord.Member, reason: str) -> None:
        if err := self._check(i, member):
            return await self._err(i, err)
        await i.response.defer(ephemeral=True)
        cid = await self._case(i.guild, member, i.user, "warn", reason)
        dm = await self._dm(member, i.guild, "warn", reason)
        n = (await self.bot.db.one(
            "SELECT COUNT(*) c FROM cases WHERE guild_id=? AND user_id=? AND action='warn' AND active=1 AND created>?",
            i.guild.id, member.id, int(time.time()) - 30 * 86400))["c"]
        note = ""
        for threshold, hours in ((3, 1), (5, 24)):
            if n == threshold:
                try:
                    mark(self.bot, i.guild.id, member.id, "timeout")
                    await member.timeout(timedelta(hours=hours), reason=f"Auto: {n} warnings in 30 days")
                    await self._case(i.guild, member, i.guild.me, "timeout",
                                     f"Automatic: {n} warnings in 30 days", hours * 3600)
                    note = f"\n⏳ That's **{n} warnings** in 30 days, so they've been timed out for {hours}h."
                except discord.HTTPException:
                    note = "\n⚠️ Reached the auto-timeout threshold but I couldn't time them out."
        if n >= 7:
            note += "\n🔨 **7+ warnings** in 30 days. Consider a ban."
        dm_note = " (DM sent)" if dm else " (couldn't DM them)"
        await i.followup.send(f"✅ Warned {member.mention} · case **#{cid}** · {n} active warning(s).{dm_note}{note}")

    @app_commands.command(name="timeout", description="Time a member out. Duration like 10m, 2h, 3d (max 28d)")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(self, i: discord.Interaction, member: discord.Member, duration: str, reason: str) -> None:
        td = parse_duration(duration)
        if td is None or td > timedelta(days=28) or td < timedelta(seconds=1):
            return await self._err(i, "Duration like `10m`, `2h`, `3d` (maximum 28d).")
        if err := self._check(i, member):
            return await self._err(i, err)
        await i.response.defer(ephemeral=True)
        try:
            mark(self.bot, i.guild.id, member.id, "timeout")
            await member.timeout(td, reason=f"{reason} (by {i.user})")
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ Couldn't time them out: {e.text}")
        cid = await self._case(i.guild, member, i.user, "timeout", reason, int(td.total_seconds()))
        await self._dm(member, i.guild, "timeout", reason, f"**Duration:** {human(td)}")
        await i.followup.send(f"✅ {member.mention} timed out for **{human(td)}** · case **#{cid}**.")

    @app_commands.command(name="untimeout", description="Remove a member's timeout")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def untimeout(self, i: discord.Interaction, member: discord.Member, reason: str = "No reason given") -> None:
        await i.response.defer(ephemeral=True)
        try:
            mark(self.bot, i.guild.id, member.id, "timeout")
            await member.timeout(None, reason=f"{reason} (by {i.user})")
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ Couldn't remove it: {e.text}")
        cid = await self._case(i.guild, member, i.user, "untimeout", reason)
        await i.followup.send(f"✅ Timeout removed for {member.mention} · case **#{cid}**.")

    @app_commands.command(name="kick", description="Kick a member")
    @app_commands.guild_only()
    @app_commands.default_permissions(kick_members=True)
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, i: discord.Interaction, member: discord.Member, reason: str) -> None:
        if err := self._check(i, member):
            return await self._err(i, err)
        await i.response.defer(ephemeral=True)
        await self._dm(member, i.guild, "kick", reason)
        try:
            await member.kick(reason=f"{reason} (by {i.user})")
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ Couldn't kick: {e.text}")
        cid = await self._case(i.guild, member, i.user, "kick", reason)
        await i.followup.send(f"✅ Kicked **{member}** · case **#{cid}**.")

    @app_commands.command(name="ban", description="Ban a member (or a user by ID)")
    @app_commands.describe(delete_days="Also delete their messages from the last N days (0-7)")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, i: discord.Interaction, user: discord.User, reason: str,
                  delete_days: app_commands.Range[int, 0, 7] = 0) -> None:
        target = i.guild.get_member(user.id) or user
        if err := self._check(i, target):
            return await self._err(i, err)
        await i.response.defer(ephemeral=True)
        await self._dm(user, i.guild, "ban", reason)
        try:
            mark(self.bot, i.guild.id, user.id, "ban")
            await i.guild.ban(user, reason=f"{reason} (by {i.user})", delete_message_seconds=delete_days * 86400)
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ Couldn't ban: {e.text}")
        cid = await self._case(i.guild, user, i.user, "ban", reason)
        await i.followup.send(f"🔨 Banned **{user}** · case **#{cid}**.")

    @app_commands.command(name="unban", description="Unban a user by their ID")
    @app_commands.guild_only()
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban(self, i: discord.Interaction, user_id: str, reason: str = "Appeal accepted") -> None:
        await i.response.defer(ephemeral=True)
        try:
            user = await self.bot.fetch_user(int(user_id))
            mark(self.bot, i.guild.id, user.id, "unban")
            await i.guild.unban(user, reason=f"{reason} (by {i.user})")
        except (ValueError, discord.HTTPException):
            return await i.followup.send("⚠️ I couldn't unban that ID. Is it a banned user's ID?")
        cid = await self._case(i.guild, user, i.user, "unban", reason)
        await i.followup.send(f"♻️ Unbanned **{user}** · case **#{cid}**.")

    @app_commands.command(name="warnings", description="Show a member's moderation history")
    @app_commands.guild_only()
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warnings(self, i: discord.Interaction, member: discord.User) -> None:
        rows = await self.bot.db.all(
            "SELECT * FROM cases WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT 12", i.guild.id, member.id)
        e = discord.Embed(title=f"Moderation history · {member}", color=0xF59E0B)
        e.description = "\n".join(
            f"`#{r['id']}` {ICON.get(r['action'], '•')} **{r['action']}**{'' if r['active'] else ' (cleared)'} "
            f"· <t:{r['created']}:d> · {r['reason'][:80]}" for r in rows) or "*Clean record.*"
        await i.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="clearwarnings", description="Clear a member's active warnings (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def clearwarnings(self, i: discord.Interaction, member: discord.User) -> None:
        await self.bot.db.run("UPDATE cases SET active=0 WHERE guild_id=? AND user_id=? AND action='warn'",
                              i.guild.id, member.id)
        await i.response.send_message(f"✅ Cleared active warnings for {member.mention}.", ephemeral=True)

    @app_commands.command(name="purge", description="Delete recent messages in this channel (max 100)")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge(self, i: discord.Interaction, amount: app_commands.Range[int, 1, 100],
                    member: discord.Member | None = None) -> None:
        await i.response.defer(ephemeral=True)
        check = (lambda m: m.author == member) if member else None
        try:
            deleted = await i.channel.purge(limit=amount, check=check, reason=f"Purge by {i.user}")
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ {e.text}")
        await post(i.guild, "mod-log", embed=discord.Embed(
            title="🧹 Purge", color=0x6366F1,
            description=f"{i.user.mention} deleted **{len(deleted)}** message(s) in {i.channel.mention}."))
        await i.followup.send(f"🧹 Deleted **{len(deleted)}** message(s).")

    @app_commands.command(name="slowmode", description="Set this channel's slowmode in seconds (0 = off)")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode(self, i: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]) -> None:
        await i.channel.edit(slowmode_delay=seconds, reason=f"By {i.user}")
        await i.response.send_message(f"🐢 Slowmode is now **{seconds}s**." if seconds else "Slowmode off.",
                                      ephemeral=True)

    # ----------------------------------------------------------------- automod
    @commands.Cog.listener()
    async def on_message(self, m: discord.Message) -> None:
        if m.guild is None or m.author.bot or not isinstance(m.author, discord.Member):
            return
        a = m.author
        if a.guild_permissions.manage_messages or has_any(a, MODS | TEACH):
            return
        reason = None
        # 1) mass mentions
        if len(m.mentions) + len(m.role_mentions) >= 6 or m.mention_everyone:
            reason = "Mass mentions"
        # 2) invite links (only works if MESSAGE_CONTENT is on)
        elif m.content and INVITE.search(m.content) and \
                getattr(m.channel, "name", "").split("┃")[-1] not in INVITE_OK:
            reason = "Server invite link"
        # 3) flooding: 7 messages in 8 seconds
        else:
            h = self._hist[(m.guild.id, a.id)]
            now = time.monotonic()
            h.append(now)
            if len(h) >= 7 and now - h[-7] <= 8:
                reason = "Message flooding"
                h.clear()
        if not reason:
            return
        try:
            await m.delete()
        except discord.HTTPException:
            pass
        timed = reason != "Server invite link"
        try:
            if timed:
                mark(self.bot, m.guild.id, a.id, "timeout")
                await a.timeout(timedelta(minutes=10), reason=f"Automod: {reason}")
        except discord.HTTPException:
            timed = False
        await self._case(m.guild, a, m.guild.me, "automod", f"{reason} in {m.channel.mention}"
                         + (" · 10m timeout" if timed else " · message removed"))
        try:
            await m.channel.send(f"{a.mention} 🤖 {reason} isn't allowed here.", delete_after=8,
                                 allowed_mentions=discord.AllowedMentions(users=[a]))
        except discord.HTTPException:
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
