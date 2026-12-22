"""Class sign-up (with capacity and waitlist), DM reminders to sign-ups, and attendance from voice time."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from cogs.classes import KINDS
from core.perms import TEACH, has_any

log = logging.getLogger("ielts-bot")
ATTEND_XP = 50
EARLY = 10 * 60      # people may join this long before the start
LATE = 15 * 60       # and this long after the end


class RsvpView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Sign up", emoji="✅", style=discord.ButtonStyle.success, custom_id="cls:rsvp")
    async def rsvp(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.client.get_cog("Attendance").toggle(i)


def signup_field(going: int, cap: int, waiting: int) -> str:
    s = f"{going}/{cap}" if cap else f"{going}"
    return s + (f" · {waiting} waiting" if waiting else "")


class Attendance(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.open: dict[tuple[int, int], float] = {}   # (class_id, user_id) -> joined at
        self.tick.start()

    async def cog_unload(self) -> None:
        self.tick.cancel()

    @staticmethod
    def new_view() -> RsvpView:
        return RsvpView()

    # ---------------- sign-up ----------------
    async def counts(self, class_id: int) -> tuple[int, int]:
        rows = await self.bot.db.all("SELECT waitlist, COUNT(*) c FROM class_rsvp WHERE class_id=? GROUP BY waitlist", class_id)
        d = {r["waitlist"]: r["c"] for r in rows}
        return d.get(0, 0), d.get(1, 0)

    def with_field(self, embed: discord.Embed, going: int, cap: int, waiting: int) -> discord.Embed:
        e = embed.copy()
        for n, f in enumerate(e.fields):
            if f.name == "Sign-ups":
                e.remove_field(n)
                break
        e.add_field(name="Sign-ups", value=signup_field(going, cap, waiting))
        return e

    async def toggle(self, i: discord.Interaction) -> None:
        db = self.bot.db
        ex = await db.one("SELECT * FROM class_extra WHERE msg_id=?", i.message.id)
        row = await db.one("SELECT * FROM classes WHERE id=?", ex["class_id"]) if ex else None
        if not row or row["cancelled"]:
            return await i.response.send_message("This session is no longer available.", ephemeral=True)
        if time.time() > row["start_ts"] + row["duration"] * 60:
            return await i.response.send_message("This session has already ended.", ephemeral=True)
        cid, cap = row["id"], ex["capacity"]
        mine = await db.one("SELECT * FROM class_rsvp WHERE class_id=? AND user_id=?", cid, i.user.id)
        note = ""
        if mine:
            await db.run("DELETE FROM class_rsvp WHERE class_id=? AND user_id=?", cid, i.user.id)
            note = "You're no longer signed up."
            if not mine["waitlist"] and cap:   # a seat opened: promote the first person waiting
                nxt = await db.one("SELECT user_id FROM class_rsvp WHERE class_id=? AND waitlist=1 ORDER BY created LIMIT 1", cid)
                if nxt:
                    await db.run("UPDATE class_rsvp SET waitlist=0 WHERE class_id=? AND user_id=?", cid, nxt["user_id"])
                    u = i.guild.get_member(nxt["user_id"])
                    if u:
                        try:
                            await u.send(f"🎉 A seat opened up! You're now signed up for **{row['title']}** (<t:{row['start_ts']}:F>).")
                        except discord.HTTPException:
                            pass
        else:
            going, _ = await self.counts(cid)
            wait = 1 if cap and going >= cap else 0
            await db.run("INSERT INTO class_rsvp VALUES(?,?,?,?)", cid, i.user.id, wait, int(time.time()))
            note = ("The session is full, so you're on the **waitlist**. I'll DM you if a seat opens." if wait
                    else f"You're signed up! I'll DM you shortly before it starts (<t:{row['start_ts']}:R>).")
        going, waiting = await self.counts(cid)
        emb = self.with_field(i.message.embeds[0], going, cap, waiting) if i.message.embeds else None
        await i.response.edit_message(**({"embed": emb} if emb else {}))
        await i.followup.send(note, ephemeral=True)

    @app_commands.command(name="myclasses", description="Sessions you're signed up for")
    @app_commands.guild_only()
    async def myclasses(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all(
            "SELECT c.*, r.waitlist FROM class_rsvp r JOIN classes c ON c.id=r.class_id WHERE r.user_id=? AND c.guild_id=? "
            "AND c.cancelled=0 AND c.start_ts+c.duration*60>? ORDER BY c.start_ts", i.user.id, i.guild_id, int(time.time()))
        text = "\n".join(f"<t:{r['start_ts']}:f> · **{r['title']}**" + (" (waitlist)" if r["waitlist"] else "") for r in rows) \
            or "You aren't signed up for anything. Press **Sign up** on a session announcement."
        await i.response.send_message(text, ephemeral=True)

    # ---------------- attendance ----------------
    async def active_class(self, guild_id: int, channel_id: int):
        now = int(time.time())
        return await self.bot.db.one(
            "SELECT * FROM classes WHERE guild_id=? AND channel_id=? AND cancelled=0 AND start_ts-?<=? AND start_ts+duration*60+?>=? "
            "ORDER BY start_ts LIMIT 1", guild_id, channel_id, EARLY, now, LATE, now)

    async def add_time(self, class_id: int, user_id: int, secs: int) -> None:
        if secs > 0:
            await self.bot.db.run("INSERT INTO class_attend VALUES(?,?,?) ON CONFLICT(class_id,user_id) DO UPDATE SET secs=secs+excluded.secs",
                                  class_id, user_id, secs)

    @commands.Cog.listener()
    async def on_voice_state_update(self, m: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
        if m.bot or before.channel == after.channel:
            return
        if before.channel:
            for key in [k for k in self.open if k[1] == m.id]:
                await self.add_time(key[0], m.id, int(time.time() - self.open.pop(key)))
        if after.channel:
            row = await self.active_class(m.guild.id, after.channel.id)
            if row:
                self.open[(row["id"], m.id)] = time.time()

    @tasks.loop(minutes=1)
    async def tick(self) -> None:
        now = int(time.time())
        db = self.bot.db
        # DM sign-ups 15 minutes before the start
        for ex in await db.all("SELECT e.class_id FROM class_extra e JOIN classes c ON c.id=e.class_id WHERE e.dm_sent=0 AND c.cancelled=0 "
                               "AND c.start_ts>? AND c.start_ts-?<=900", now, now):
            await db.run("UPDATE class_extra SET dm_sent=1 WHERE class_id=?", ex["class_id"])
            c = await db.one("SELECT * FROM classes WHERE id=?", ex["class_id"])
            g = self.bot.get_guild(c["guild_id"])
            ch = g.get_channel(c["channel_id"]) if g else None
            for r in await db.all("SELECT user_id FROM class_rsvp WHERE class_id=? AND waitlist=0", c["id"]):
                u = g.get_member(r["user_id"]) if g else None
                if u:
                    try:
                        await u.send(f"⏰ **{c['title']}** starts <t:{c['start_ts']}:R>. Join {ch.mention if ch else 'the voice channel'} in **{g.name}**.")
                    except discord.HTTPException:
                        pass
        # close finished sessions: save open time, give XP, tell the host
        for c in await db.all("SELECT c.* FROM classes c JOIN class_extra e ON e.class_id=c.id WHERE e.xp_done=0 AND c.cancelled=0 "
                              "AND c.start_ts+c.duration*60+? < ?", LATE, now):
            await db.run("UPDATE class_extra SET xp_done=1 WHERE class_id=?", c["id"])
            for key in [k for k in self.open if k[0] == c["id"]]:
                joined = self.open.pop(key)
                await self.add_time(c["id"], key[1], int(min(time.time(), c["start_ts"] + c["duration"] * 60) - max(joined, c["start_ts"] - EARLY)))
            need = min(20 * 60, int(c["duration"] * 60 * 0.4))
            g = self.bot.get_guild(c["guild_id"])
            lv = self.bot.get_cog("Levels")
            rows = await db.all("SELECT user_id, secs FROM class_attend WHERE class_id=?", c["id"])
            got = [r for r in rows if r["secs"] >= need and r["user_id"] != c["teacher_id"]]
            for r in got:
                m = g.get_member(r["user_id"]) if g else None
                if m and lv:
                    await lv.add_xp(m, ATTEND_XP)
            host = g.get_member(c["teacher_id"]) if g and c["teacher_id"] else None
            if host:
                signed = {r["user_id"] for r in await db.all("SELECT user_id FROM class_rsvp WHERE class_id=? AND waitlist=0", c["id"])}
                present = {r["user_id"] for r in got}
                try:
                    await host.send(f"📋 **{c['title']}** is over. **{len(present)}** attended"
                                    f" (stayed {need // 60}+ min) and got {ATTEND_XP} XP. Signed up: {len(signed)}, no-shows: {len(signed - present)}."
                                    f"\nSee names with `/attendance {c['id']}`.")
                except discord.HTTPException:
                    pass

    @tick.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="attendance", description="Who attended a session (teachers)")
    @app_commands.guild_only()
    async def attendance(self, i: discord.Interaction, class_id: int) -> None:
        if not (has_any(i.user, TEACH) or i.user.guild_permissions.manage_events):
            return await i.response.send_message("🔒 Teachers only.", ephemeral=True)
        c = await self.bot.db.one("SELECT * FROM classes WHERE id=? AND guild_id=?", class_id, i.guild_id)
        if not c:
            return await i.response.send_message("No session with that id.", ephemeral=True)
        att = await self.bot.db.all("SELECT user_id, secs FROM class_attend WHERE class_id=? ORDER BY secs DESC", class_id)
        signed = {r["user_id"] for r in await self.bot.db.all("SELECT user_id FROM class_rsvp WHERE class_id=? AND waitlist=0", class_id)}
        here = {r["user_id"] for r in att}
        lines = [f"<@{r['user_id']}> · {r['secs'] // 60} min" + ("" if r["user_id"] in signed else " · walk-in") for r in att[:40]]
        no = [f"<@{u}>" for u in signed - here][:30]
        e = discord.Embed(title=f"📋  {c['title']}", color=0x5865F2, description="\n".join(lines) or "Nobody joined the voice channel.")
        e.add_field(name=f"Signed up but didn't come ({len(signed - here)})", value=" ".join(no) or "none", inline=False)
        await i.response.send_message(embed=e, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def persistent_views() -> list[discord.ui.View]:
    return [RsvpView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Attendance(bot))
