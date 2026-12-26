"""Progress tracker (/progress) and test-date countdown (/testdate) with DM reminders."""
from __future__ import annotations

import logging
import time
from datetime import date, datetime

import discord
from discord import app_commands
from discord.ext import commands, tasks

from cogs.onboarding import TIMINGS
from cogs.scores import overall
from core.cardkit import name_of, reply
from core.config import DAILY_HOUR, TZ
from core.perms import role

log = logging.getLogger("ielts-bot")
BARS = "▁▂▃▄▅▆▇█"
REMIND_AT = (30, 14, 7, 3, 1, 0)
KINDS = [app_commands.Choice(name="Mock test", value="mock"), app_commands.Choice(name="Practice", value="practice"),
         app_commands.Choice(name="Official result", value="official")]
SKILLS = (("l", "Listening"), ("r", "Reading"), ("w", "Writing"), ("s", "Speaking"))


def spark(vals: list[float]) -> str:
    if not vals:
        return "–"
    return "".join(BARS[max(0, min(7, int((v - 4) / 5 * 7 + 0.5)))] for v in vals)


def half(v: float | None) -> bool:
    return v is None or (0 <= v <= 9 and v * 2 == int(v * 2))


def timing_role(days: int) -> str | None:
    if days < 0:
        return "Test Completed"
    return "Test Within 1 Month" if days <= 30 else "Test Within 3 Months" if days <= 90 else "Test Within 6 Months" if days <= 183 else None


class Progress(commands.Cog):
    progress = app_commands.Group(name="progress", description="Track your practice and mock scores", guild_only=True)
    td = app_commands.Group(name="testdate", description="Your IELTS test date and countdown", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.remind.start()

    async def cog_unload(self) -> None:
        self.remind.cancel()

    # ---------------- progress ----------------
    @progress.command(name="add", description="Log a mock test, practice or official result")
    @app_commands.choices(kind=KINDS)
    @app_commands.describe(note="Optional: which test or what you noticed")
    async def add(self, i: discord.Interaction, kind: app_commands.Choice[str],
                  listening: app_commands.Range[float, 0, 9] | None = None, reading: app_commands.Range[float, 0, 9] | None = None,
                  writing: app_commands.Range[float, 0, 9] | None = None, speaking: app_commands.Range[float, 0, 9] | None = None,
                  note: app_commands.Range[str, 0, 120] = "") -> None:
        vals = [listening, reading, writing, speaking]
        if all(v is None for v in vals):
            return await i.response.send_message("Enter at least one skill score.", ephemeral=True)
        if not all(half(v) for v in vals):
            return await i.response.send_message("Scores come in half bands only (6, 6.5, 7...).", ephemeral=True)
        o = overall(vals) if None not in vals else None
        await self.bot.db.run("INSERT INTO progress(guild_id,user_id,kind,l,r,w,s,overall,note,created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                              i.guild_id, i.user.id, kind.value, *vals, o, note or None, int(time.time()))
        n = (await self.bot.db.one("SELECT COUNT(*) c FROM progress WHERE guild_id=? AND user_id=?", i.guild_id, i.user.id))["c"]
        txt = f"✅ Logged. You have {n} entr{'y' if n == 1 else 'ies'}." + (f" Overall: **{o:g}**." if o is not None else "")
        await i.response.send_message(txt + " See your trend with `/progress show`.", ephemeral=True)

    @progress.command(name="show", description="See your score trend")
    async def show(self, i: discord.Interaction, member: discord.Member | None = None, public: bool = False) -> None:
        m = member or i.user
        rows = await self.bot.db.all("SELECT * FROM progress WHERE guild_id=? AND user_id=? ORDER BY created", i.guild_id, m.id)
        if not rows:
            return await i.response.send_message("No scores logged yet. Add one with `/progress add`.", ephemeral=True)
        e = discord.Embed(title=f"📈  {m.display_name}'s progress", color=0x5865F2,
                          description=f"{len(rows)} entries · from <t:{rows[0]['created']}:d> to <t:{rows[-1]['created']}:d>")
        for key, name in (("overall", "Overall"), *((k, n) for k, n in SKILLS)):
            vals = [r[key] for r in rows if r[key] is not None][-12:]
            if not vals:
                continue
            change = vals[-1] - vals[0]
            arrow = "▲" if change > 0 else "▼" if change < 0 else "■"
            e.add_field(name=f"{name} · latest {vals[-1]:g}", inline=False,
                        value=f"`{spark(vals)}`  best **{max(vals):g}** · {arrow} {change:+g} since the first")
        last = "\n".join(f"<t:{r['created']}:d> · {r['kind']} · " + " ".join(f"{n[0]} {r[k]:g}" for k, n in SKILLS if r[k] is not None)
                         + (f" → **{r['overall']:g}**" if r["overall"] is not None else "") for r in rows[-5:][::-1])
        e.add_field(name="Latest entries", value=last, inline=False)
        e.set_footer(text="Bars show your last 12 scores on a 4 to 9 scale.")
        line = [r["overall"] for r in rows if r["overall"] is not None][-12:]
        skills = []
        for key, name in SKILLS:
            vals = [r[key] for r in rows if r[key] is not None][-12:]
            skills.append((name, vals[-1] if vals else None, vals[-1] - vals[0] if vals else 0))
        if not line:                                     # only single skills logged so far: chart the average of each entry
            line = [round(sum(v) / len(v), 1) for r in rows if (v := [r[k] for k, _ in SKILLS if r[k] is not None])][-12:]
        if not line:
            return await i.response.send_message(embed=e, ephemeral=not public)
        await reply(i, "progress", {"avatar": m, "name": name_of(m), "sub": f"{len(rows)} score{'s' if len(rows) != 1 else ''} logged",
                                    "line": line, "skills": skills}, e, ephemeral=not public)

    @progress.command(name="undo", description="Remove your most recent entry")
    async def undo(self, i: discord.Interaction) -> None:
        r = await self.bot.db.one("SELECT id FROM progress WHERE guild_id=? AND user_id=? ORDER BY created DESC, id DESC LIMIT 1", i.guild_id, i.user.id)
        if not r:
            return await i.response.send_message("Nothing to remove.", ephemeral=True)
        await self.bot.db.run("DELETE FROM progress WHERE id=?", r["id"])
        await i.response.send_message("✅ Removed your latest entry.", ephemeral=True)

    # ---------------- test date ----------------
    async def sync_timing_role(self, member: discord.Member, days: int) -> None:
        name = timing_role(days)
        rm = [r for r in member.roles if r.name in TIMINGS and r.name != name]
        add = role(member.guild, name) if name else None
        try:
            if rm:
                await member.remove_roles(*rm, reason="Test date updated")
            if add and add not in member.roles:
                await member.add_roles(add, reason="Test date updated")
        except discord.HTTPException:
            pass

    @td.command(name="set", description="Set your test date (YYYY-MM-DD)")
    async def set_(self, i: discord.Interaction, test_date: str) -> None:
        try:
            d = date.fromisoformat(test_date.strip())
        except ValueError:
            return await i.response.send_message("Use the format `YYYY-MM-DD`, for example `2027-03-14`.", ephemeral=True)
        days = (d - datetime.now(TZ).date()).days
        if days < 0 or days > 730:
            return await i.response.send_message("The date must be in the future and within 2 years.", ephemeral=True)
        await self.bot.db.run(
            "INSERT INTO profiles(guild_id,user_id,test_date,td_sent,updated) VALUES(?,?,?,?,?) "
            "ON CONFLICT(guild_id,user_id) DO UPDATE SET test_date=excluded.test_date, td_sent=-1, updated=excluded.updated",
            i.guild_id, i.user.id, d.isoformat(), -1, int(time.time()))
        await self.sync_timing_role(i.user, days)
        await i.response.send_message(f"📅 Test date saved: **{d:%A, %d %B %Y}**. That's **{days} days** away. "
                                      "I'll remind you by DM at 30, 14, 7, 3 and 1 days.", ephemeral=True)

    @td.command(name="show", description="Days until your test")
    async def show_(self, i: discord.Interaction) -> None:
        r = await self.bot.db.one("SELECT test_date FROM profiles WHERE guild_id=? AND user_id=?", i.guild_id, i.user.id)
        if not r or not r["test_date"]:
            return await i.response.send_message("No test date yet. Set it with `/testdate set`.", ephemeral=True)
        days = (date.fromisoformat(r["test_date"]) - datetime.now(TZ).date()).days
        await i.response.send_message(f"📅 **{days} days** until your test ({r['test_date']}).", ephemeral=True)

    @td.command(name="clear", description="Remove your test date")
    async def clear(self, i: discord.Interaction) -> None:
        await self.bot.db.run("UPDATE profiles SET test_date=NULL, td_sent=-1 WHERE guild_id=? AND user_id=?", i.guild_id, i.user.id)
        await i.response.send_message("✅ Test date removed.", ephemeral=True)

    @tasks.loop(minutes=30)
    async def remind(self) -> None:
        now = datetime.now(TZ)
        if now.hour < DAILY_HOUR:
            return
        today = now.date()
        for r in await self.bot.db.all("SELECT * FROM profiles WHERE test_date IS NOT NULL"):
            days = (date.fromisoformat(r["test_date"]) - today).days
            g = self.bot.get_guild(r["guild_id"])
            m = g.get_member(r["user_id"]) if g else None
            if not m:
                continue
            if days < 0:
                await self.bot.db.run("UPDATE profiles SET test_date=NULL, td_sent=-1 WHERE guild_id=? AND user_id=?", r["guild_id"], r["user_id"])
                await self.sync_timing_role(m, -1)
                await self.dm(m, "🎉 Your test date has passed. I hope it went well! Share your result with `/scoreclaim` and help others who are preparing.")
                continue
            if days in REMIND_AT and r["td_sent"] != days:
                await self.bot.db.run("UPDATE profiles SET td_sent=? WHERE guild_id=? AND user_id=?", days, r["guild_id"], r["user_id"])
                await self.sync_timing_role(m, days)
                msg = ("🍀 **Test day is today.** Eat well, bring your ID, arrive early. You've got this!" if days == 0 else
                       f"⏳ **{days} day{'s' if days != 1 else ''} to your IELTS test.** "
                       + ("Rest, light review only, and prepare your ID and documents." if days <= 3 else
                          "Do a full timed mock this week and review every mistake." if days <= 14 else "Keep up your daily practice and your streak."))
                await self.dm(m, msg)

    @staticmethod
    async def dm(m: discord.Member, text: str) -> None:
        try:
            await m.send(text)
        except discord.HTTPException:
            pass

    @remind.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Progress(bot))
