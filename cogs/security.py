"""Raid and scam protection: join-spike detection, /lockdown, optional account-age gate, phishing/scam link filter."""
from __future__ import annotations

import logging
import re
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.channels import post
from core.perms import MODS, TEACH, has_any, mark, role

log = logging.getLogger("ielts-bot")
RAID_WINDOW = 20           # seconds
RAID_DEFAULT = 8           # joins inside the window that count as a raid
RAID_LENGTH = 15 * 60      # automatic raid mode lasts 15 minutes
YOUNG_DAYS = 7             # in automatic raid mode, accounts younger than this are turned away

URL = re.compile(r"https?://([^/\s<>\"']+)[^\s<>]*", re.I)
OFFICIAL = ("discord.com", "discord.gg", "discordapp.com", "discordapp.net", "discord.media", "discord.gift",
            "discord.new", "discordstatus.com", "steamcommunity.com", "steampowered.com")
LOOKALIKE = re.compile(r"(disc[o0]rd|dlscord|discorcl|d1scord|nitro|steam(?:community|powered|gift)|gift)", re.I)
BAIT = re.compile(r"free\s+nitro|nitro\s+(?:gift|giveaway)|claim\s+(?:your\s+)?(?:gift|reward|prize)|steam\s+gift|"
                  r"you(?:'|’)?ve\s+been\s+(?:gifted|selected)|airdrop", re.I)


def is_official(host: str) -> bool:
    host = host.lower().split(":")[0]
    return any(host == d or host.endswith("." + d) for d in OFFICIAL)


def scam_reason(content: str, mention_everyone: bool) -> str | None:
    urls = [m.group(1) for m in URL.finditer(content or "")]
    if not urls:
        return None
    bad = [h for h in urls if not is_official(h) and LOOKALIKE.search(h)]
    if bad:
        return f"Look-alike link ({bad[0][:40]})"
    if BAIT.search(content):
        return "Scam bait with a link"
    if mention_everyone:
        return "@everyone with a link"
    return None


class Security(commands.Cog):
    sec = app_commands.Group(name="security", description="Raid and scam protection settings", guild_only=True,
                             default_permissions=discord.Permissions(administrator=True))

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.joins: dict[int, deque] = defaultdict(deque)
        self.end_raid.start()

    async def cog_unload(self) -> None:
        self.end_raid.cancel()

    # ---------------- helpers ----------------
    async def cfg_int(self, gid: int, key: str, default: int) -> int:
        try:
            return int(await self.bot.db.get(gid, key, str(default)))
        except (TypeError, ValueError):
            return default

    async def alert(self, guild: discord.Guild, title: str, text: str, color: int = 0xED4245) -> None:
        mods = role(guild, "Moderation Team")
        await post(guild, "mod-chat", content=mods.mention if mods else None,
                   embed=discord.Embed(title=title, description=text, color=color, timestamp=discord.utils.utcnow()),
                   allowed_mentions=discord.AllowedMentions(roles=True))

    async def pause_invites(self, guild: discord.Guild, paused: bool) -> bool:
        try:
            await guild.edit(invites_disabled=paused, reason="Raid protection")
            return True
        except (discord.HTTPException, TypeError):
            return False

    async def start_raid(self, guild: discord.Guild, mode: str, minutes: int = 15) -> None:
        await self.bot.db.put(guild.id, "raid_mode", mode)
        await self.bot.db.put(guild.id, "raid_until", str(int(time.time() + minutes * 60)))
        await self.pause_invites(guild, True)

    async def stop_raid(self, guild: discord.Guild) -> None:
        await self.bot.db.put(guild.id, "raid_mode", "0")
        await self.pause_invites(guild, False)

    async def turn_away(self, member: discord.Member, why: str) -> None:
        mark(self.bot, member.guild.id, member.id, "kick")
        try:
            await member.send(f"Sorry, **{member.guild.name}** can't accept new members right now ({why}). "
                              "Please try again a little later.")
        except discord.HTTPException:
            pass
        try:
            await member.kick(reason=f"Security: {why}")
        except discord.HTTPException:
            log.warning("could not kick %s during protection", member.id)

    # ---------------- joins ----------------
    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member) -> None:
        if m.bot:
            return
        g, db = m.guild, self.bot.db
        age_days = (discord.utils.utcnow() - m.created_at).days
        mode = await db.get(g.id, "raid_mode", "0")
        if mode == "full" or (mode == "auto" and age_days < YOUNG_DAYS):
            return await self.turn_away(m, "protection mode is on")
        minage = await self.cfg_int(g.id, "sec_minage", 0)
        if minage and age_days < minage:
            return await self.turn_away(m, f"accounts must be at least {minage} days old")
        # spike detection
        now = time.monotonic()
        q = self.joins[g.id]
        q.append(now)
        while q and now - q[0] > RAID_WINDOW:
            q.popleft()
        limit = await self.cfg_int(g.id, "sec_raid", RAID_DEFAULT)
        if limit and len(q) >= limit and mode == "0":
            q.clear()
            await self.start_raid(g, "auto")
            await self.alert(g, "🚨 Possible raid detected",
                             f"**{limit}+ members joined within {RAID_WINDOW}s.**\n"
                             f"For 15 minutes new accounts younger than {YOUNG_DAYS} days are turned away and invites are paused.\n"
                             "Use `/unlock` to end it sooner, or `/lockdown` to turn away everyone.")

    @tasks.loop(minutes=1)
    async def end_raid(self) -> None:
        for g in self.bot.guilds:
            if await self.bot.db.get(g.id, "raid_mode", "0") == "0":
                continue
            until = await self.cfg_int(g.id, "raid_until", 0)
            if until and time.time() >= until:
                await self.stop_raid(g)
                await self.alert(g, "✅ Protection mode ended", "Invites are back on and new members are welcome again.", 0x57F287)

    @end_raid.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    # ---------------- scam filter ----------------
    @commands.Cog.listener()
    async def on_message(self, m: discord.Message) -> None:
        if m.guild is None or m.author.bot or not isinstance(m.author, discord.Member) or not m.content:
            return
        a = m.author
        if a.guild_permissions.manage_messages or has_any(a, MODS | TEACH):
            return
        why = scam_reason(m.content, m.mention_everyone)
        if not why:
            return
        try:
            await m.delete()
        except discord.HTTPException:
            pass
        timed = True
        try:
            mark(self.bot, m.guild.id, a.id, "timeout")
            await a.timeout(timedelta(hours=1), reason=f"Scam filter: {why}")
        except discord.HTTPException:
            timed = False
        mod = self.bot.get_cog("Moderation")
        if mod:
            await mod._case(m.guild, a, m.guild.me, "automod", f"Scam filter: {why} in {m.channel.mention}"
                            + (" · 1h timeout" if timed else " · message removed"))
        await self.alert(m.guild, "🪤 Scam message removed",
                         f"{a.mention} · {why}\nChannel: {m.channel.mention}" + ("\nTimed out for 1 hour. Their account may be hacked." if timed else ""),
                         0xF59E0B)

    # ---------------- commands ----------------
    @app_commands.command(name="lockdown", description="Emergency: turn away every new member and pause invites")
    @app_commands.guild_only()
    @app_commands.describe(minutes="How long (default 30)")
    async def lockdown(self, i: discord.Interaction, minutes: app_commands.Range[int, 1, 720] = 30) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Moderators only.", ephemeral=True)
        await self.start_raid(i.guild, "full", minutes)
        await self.alert(i.guild, "🔒 Lockdown on", f"{i.user.mention} started a lockdown for **{minutes} minutes**. "
                         "Every new member is turned away and invites are paused. Use `/unlock` to end it.", 0xED4245)
        await i.response.send_message(f"🔒 Lockdown on for {minutes} minutes.", ephemeral=True)

    @app_commands.command(name="unlock", description="End lockdown or raid protection")
    @app_commands.guild_only()
    async def unlock(self, i: discord.Interaction) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Moderators only.", ephemeral=True)
        await self.stop_raid(i.guild)
        await self.alert(i.guild, "✅ Protection mode ended", f"{i.user.mention} ended it. Invites are back on.", 0x57F287)
        await i.response.send_message("✅ Unlocked.", ephemeral=True)

    @sec.command(name="status", description="Show the protection settings")
    async def status(self, i: discord.Interaction) -> None:
        g = i.guild_id
        mode = await self.bot.db.get(g, "raid_mode", "0")
        minage = await self.cfg_int(g, "sec_minage", 0)
        limit = await self.cfg_int(g, "sec_raid", RAID_DEFAULT)
        e = discord.Embed(title="🛡️  Protection settings", color=0x5865F2)
        e.add_field(name="Raid mode", value={"0": "Off", "auto": "On (automatic)", "full": "Lockdown"}.get(mode, mode))
        e.add_field(name="Raid trigger", value=f"{limit} joins in {RAID_WINDOW}s" if limit else "Off")
        e.add_field(name="Minimum account age", value=f"{minage} days" if minage else "Off")
        e.add_field(name="Scam link filter", value="On" if self.bot.intents.message_content else "Off (needs `MESSAGE_CONTENT=1`)", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)

    @sec.command(name="accountage", description="Turn away accounts younger than N days (0 = off)")
    async def accountage(self, i: discord.Interaction, days: app_commands.Range[int, 0, 365]) -> None:
        await self.bot.db.put(i.guild_id, "sec_minage", str(days))
        await i.response.send_message(f"✅ Minimum account age: {days} days." if days else "✅ Account-age gate is off.", ephemeral=True)

    @sec.command(name="raidtrigger", description="How many joins in 20 seconds count as a raid (0 = off)")
    async def raidtrigger(self, i: discord.Interaction, joins: app_commands.Range[int, 0, 100]) -> None:
        await self.bot.db.put(i.guild_id, "sec_raid", str(joins))
        await i.response.send_message(f"✅ Raid trigger: {joins} joins in {RAID_WINDOW}s." if joins else "✅ Raid trigger is off.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Security(bot))
