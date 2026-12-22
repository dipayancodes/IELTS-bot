"""Class / mock-test / event scheduling: announcements, Discord events, 30-minute reminders and a live timetable."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.channels import find, post
from core.config import TZ
from core.perms import TEACH, has_any, role

log = logging.getLogger("ielts-bot")

# kind -> (label, channel to announce in, role to ping, colour)
KINDS = {
    "class": ("Live class", "class-schedule", "Class Alerts", 0x6366F1),
    "masterclass": ("Masterclass", "class-schedule", "Class Alerts", 0x7C3AED),
    "mock": ("Mock test", "mock-test-schedule", "Mock Tests", 0xEF4444),
    "club": ("Speaking club", "event-calendar", "Events", 0xEC4899),
    "event": ("Event", "event-calendar", "Events", 0xF59E0B),
}
CAN_SCHEDULE = TEACH | {"Events Manager", "Events Host"}


def parse_when(date_s: str, time_s: str) -> datetime | None:
    try:
        return datetime.strptime(f"{date_s.strip()} {time_s.strip()}", "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    except ValueError:
        return None


def allowed(member) -> bool:
    return has_any(member, CAN_SCHEDULE) or (isinstance(member, discord.Member) and member.guild_permissions.manage_events)


class Classes(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.remind.start()
        self.board.start()

    async def cog_unload(self) -> None:
        self.remind.cancel()
        self.board.cancel()

    group = app_commands.Group(name="class", description="Schedule classes, mock tests and events", guild_only=True)

    # ------------------------------------------------------------ announce
    def embed(self, row, guild: discord.Guild, heading: str | None = None) -> discord.Embed:
        label, _, _, color = KINDS[row["kind"]]
        ch = guild.get_channel(row["channel_id"])
        e = discord.Embed(title=f"{heading or '📅'}  {row['title']}", color=color)
        e.add_field(name="When", value=f"<t:{row['start_ts']}:F>\n<t:{row['start_ts']}:R>", inline=False)
        e.add_field(name="Where", value=ch.mention if ch else "TBA")
        e.add_field(name="Type", value=label)
        e.add_field(name="Length", value=f"{row['duration']} min")
        if row["teacher_id"]:
            e.add_field(name="Host", value=f"<@{row['teacher_id']}>")
        if row["description"]:
            e.add_field(name="Details", value=row["description"][:900], inline=False)
        e.set_footer(text="Times are shown in your own time zone")
        return e

    # ------------------------------------------------------------ commands
    @group.command(name="schedule", description="Schedule a class, mock test or event")
    @app_commands.describe(title="e.g. Writing Task 2 masterclass", date="YYYY-MM-DD", time="24h HH:MM in the server's time zone",
                           kind="What is it?", channel="Voice or stage channel", duration="Minutes (default 60)",
                           host="Who is teaching (default: you)", details="Optional notes",
                           capacity="Max sign-ups (0 = unlimited; extra people join a waitlist)")
    @app_commands.choices(kind=[app_commands.Choice(name=v[0], value=k) for k, v in KINDS.items()])
    async def schedule(self, i: discord.Interaction, title: str, date: str, time: str,
                       channel: discord.VoiceChannel | discord.StageChannel,
                       kind: app_commands.Choice[str] | None = None,
                       duration: app_commands.Range[int, 15, 480] = 60,
                       host: discord.Member | None = None, details: str | None = None,
                       capacity: app_commands.Range[int, 0, 500] = 0) -> None:
        if not allowed(i.user):
            return await i.response.send_message("🔒 Only teachers and event staff can schedule sessions.", ephemeral=True)
        when = parse_when(date, time)
        if when is None:
            return await i.response.send_message("⚠️ Use `YYYY-MM-DD` and 24h `HH:MM`, e.g. `2026-12-28` `18:30`.",
                                                 ephemeral=True)
        if when <= datetime.now(TZ):
            return await i.response.send_message("⚠️ That time is in the past.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        k = kind.value if kind else "class"
        host = host or i.user
        ts = int(when.timestamp())
        cid = await self.bot.db.run(
            "INSERT INTO classes(guild_id,kind,title,teacher_id,channel_id,start_ts,duration,description) "
            "VALUES(?,?,?,?,?,?,?,?)", i.guild.id, k, title, host.id, channel.id, ts, duration, details)
        row = await self.bot.db.one("SELECT * FROM classes WHERE id=?", cid)
        # Discord's own "Event" (shows up in the server's event list with a Notify me button)
        event_note = ""
        try:
            et = discord.EntityType.stage_instance if isinstance(channel, discord.StageChannel) else discord.EntityType.voice
            kw = {"description": details[:1000]} if details else {}
            ev = await i.guild.create_scheduled_event(
                name=title[:100], start_time=when.astimezone(timezone.utc), end_time=(when + timedelta(minutes=duration)).astimezone(timezone.utc),
                channel=channel, entity_type=et, privacy_level=discord.PrivacyLevel.guild_only, **kw)
            await self.bot.db.run("UPDATE classes SET event_id=? WHERE id=?", ev.id, cid)
        except discord.HTTPException:
            event_note = "\n(I couldn't create the Discord event. I'd need **Manage Events**.)"
        att = self.bot.get_cog("Attendance")
        sent = await post(i.guild, KINDS[k][1], embed=self.embed(row, i.guild, "📅 Scheduled"),
                          **({"view": att.new_view()} if att else {}))
        if sent:
            await self.bot.db.run("INSERT OR REPLACE INTO class_extra(class_id,capacity,msg_id) VALUES(?,?,?)", cid, capacity, sent.id)
        await self.refresh_timetable(i.guild)
        where = sent.channel.mention if sent else "(announcement channel not found)"
        await i.followup.send(f"✅ Scheduled **{title}** · <t:{ts}:F> · id **{cid}** · announced in {where}.{event_note}")

    @group.command(name="list", description="Upcoming sessions")
    async def list_(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT * FROM classes WHERE guild_id=? AND cancelled=0 AND start_ts>? "
                                     "ORDER BY start_ts LIMIT 10", i.guild.id, int(time.time()))
        e = discord.Embed(title="📅  Upcoming sessions", color=0x6366F1, description="\n".join(
            f"`#{r['id']}` <t:{r['start_ts']}:f> · **{r['title']}** ({KINDS[r['kind']][0]})" for r in rows)
            or "*Nothing scheduled yet.*")
        await i.response.send_message(embed=e, ephemeral=True)

    @group.command(name="cancel", description="Cancel a scheduled session by its id")
    async def cancel(self, i: discord.Interaction, id: int) -> None:
        if not allowed(i.user):
            return await i.response.send_message("🔒 Only teachers and event staff can cancel sessions.", ephemeral=True)
        row = await self.bot.db.one("SELECT * FROM classes WHERE id=? AND guild_id=? AND cancelled=0", id, i.guild.id)
        if row is None:
            return await i.response.send_message("⚠️ No active session with that id.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await self.bot.db.run("UPDATE classes SET cancelled=1 WHERE id=?", id)
        if row["event_id"]:
            try:
                ev = i.guild.get_scheduled_event(row["event_id"]) or await i.guild.fetch_scheduled_event(row["event_id"])
                await ev.delete()
            except discord.HTTPException:
                pass
        pr = role(i.guild, KINDS[row["kind"]][2])
        await post(i.guild, KINDS[row["kind"]][1], content=pr.mention if pr else None,
                   embed=self.embed(row, i.guild, "❌ Cancelled"),
                   allowed_mentions=discord.AllowedMentions(roles=[pr] if pr else False))
        await self.refresh_timetable(i.guild)
        await i.followup.send(f"✅ Cancelled **{row['title']}**.")

    # ------------------------------------------------------------ reminders
    @tasks.loop(minutes=1)
    async def remind(self) -> None:
        now = int(time.time())
        rows = await self.bot.db.all(
            "SELECT * FROM classes WHERE cancelled=0 AND ((n30=0 AND start_ts>? AND start_ts-?<=1800) "
            "OR (n0=0 AND start_ts<=? AND start_ts>?))", now, now, now, now - 600)
        for r in rows:
            guild = self.bot.get_guild(r["guild_id"])
            if guild is None:
                continue
            starting = r["start_ts"] <= now
            await self.bot.db.run("UPDATE classes SET n30=1, n0=? WHERE id=?", 1 if starting else 0, r["id"])
            pr = role(guild, KINDS[r["kind"]][2])
            e = self.embed(r, guild, "🔴 Starting now" if starting else "⏰ Starting soon")
            await post(guild, KINDS[r["kind"]][1], content=pr.mention if pr else None, embed=e,
                       allowed_mentions=discord.AllowedMentions(roles=[pr] if pr else False))

    @remind.before_loop
    async def _w1(self) -> None:
        await self.bot.wait_until_ready()

    # ------------------------------------------------------------ timetable
    async def _timetable_embed(self, guild: discord.Guild) -> discord.Embed:
        now = int(time.time())
        rows = await self.bot.db.all("SELECT * FROM classes WHERE guild_id=? AND cancelled=0 AND start_ts>? AND start_ts<? "
                                     "ORDER BY start_ts", guild.id, now - 3600, now + 14 * 86400)
        days: dict[str, list[str]] = {}
        for r in rows:
            d = datetime.fromtimestamp(r["start_ts"], TZ)
            ch = guild.get_channel(r["channel_id"])
            days.setdefault(f"{d:%A, %d %B}", []).append(
                f"<t:{r['start_ts']}:t> · **{r['title']}** · {KINDS[r['kind']][0]}" + (f" · {ch.mention}" if ch else ""))
        e = discord.Embed(title="🗓️  Timetable · next 14 days", color=0x6366F1)
        if not days:
            e.description = "*Nothing scheduled yet. New sessions appear here automatically.*"
        for d, lines in days.items():
            e.add_field(name=d, value="\n".join(lines)[:1024], inline=False)
        e.set_footer(text="Times are shown in your own time zone · updates automatically")
        return e

    async def setup_timetable(self, guild: discord.Guild):
        ch = find(guild, "class-timetable")
        if ch is None:
            return None
        old = await self.bot.db.get(guild.id, "tt_msg")
        if old:
            try:
                await (await ch.fetch_message(int(old))).delete()
            except discord.HTTPException:
                pass
        msg = await ch.send(embed=await self._timetable_embed(guild))
        await self.bot.db.put(guild.id, "tt_msg", str(msg.id))
        return ch

    async def refresh_timetable(self, guild: discord.Guild) -> None:
        mid, ch = await self.bot.db.get(guild.id, "tt_msg"), find(guild, "class-timetable")
        if not mid or ch is None:
            return
        try:
            msg = await ch.fetch_message(int(mid))
            await msg.edit(embed=await self._timetable_embed(guild))
        except discord.NotFound:
            await self.setup_timetable(guild)
        except discord.HTTPException:
            pass

    @tasks.loop(minutes=30)
    async def board(self) -> None:
        for g in self.bot.guilds:
            await self.refresh_timetable(g)

    @board.before_loop
    async def _w2(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="timetablesetup", description="Post the live timetable in class-timetable (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def timetablesetup(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        ch = await self.setup_timetable(i.guild)
        await i.followup.send(f"✅ Live timetable posted in {ch.mention}." if ch else "⚠️ class-timetable channel not found.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Classes(bot))
