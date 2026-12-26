"""Daily practice posts (writing, speaking, vocabulary, listening, reading) + practice streaks."""
from __future__ import annotations

import io
import logging
from datetime import date, datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import bank as B
from core.cardkit import find_user, name_of, reply
from core.channels import find, post
from core.config import DAILY_HOUR, TZ
from core.perms import role
from core.pings import make_mentionable, ping

log = logging.getLogger("ielts-bot")


def next_streak(last_day: str | None, today: date, current: int) -> tuple[int, bool]:
    """-> (new streak, already_checked_in_today)"""
    if last_day == today.isoformat():
        return current, True
    if last_day == (today - timedelta(days=1)).isoformat():
        return current + 1, False
    return 1, False


def local_today() -> date:
    return datetime.now(TZ).date()


class StreakView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="I practised today", emoji="🔥", style=discord.ButtonStyle.success, custom_id="ielts:streak")
    async def checkin(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.client.get_cog("Daily").checkin(interaction)


class Daily(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.check.start()

    async def cog_unload(self) -> None:
        self.check.cancel()

    async def prepare(self, guild: discord.Guild) -> str:
        """Let the bot ping the notification roles and let members reply inside the daily threads."""
        from core.access import THREAD_REPLY
        n = await make_mentionable(guild)
        fixed = 0
        for key in THREAD_REPLY:
            ch = find(guild, key)
            if isinstance(ch, discord.TextChannel):
                try:
                    await ch.set_permissions(guild.default_role, send_messages_in_threads=True, reason="Members can answer in daily threads")
                    fixed += 1
                except discord.HTTPException:
                    pass
        return f"{n} ping role(s) made mentionable · thread replies allowed in {fixed} channel(s)"

    # ------------------------------------------------------------- content
    def build(self, today: date) -> dict[str, discord.Embed]:
        w = B.pick(B.WRITING_T2, today)
        title, bullets, part3 = B.pick(B.CUE_CARDS, today)
        word, pos, meaning, example, colloc = B.pick(B.VOCAB, today)
        tl, tr = B.pick(B.TIPS_LISTENING, today), B.pick(B.TIPS_READING, today)
        stamp = today.strftime("%A %d %B")
        ev = {}
        ev["writing"] = discord.Embed(
            title=f"✍️  Writing Task 2 · {stamp}", color=0x6366F1,
            description=f"> {w}\n\n⏱️ **40 minutes · at least 250 words**\n"
                        "Plan for 5 minutes, write for 30, check for 5. Post your essay in the thread below "
                        "for peer feedback. Don't paste it from an AI tool, because you won't learn from it.")
        ev["speaking"] = discord.Embed(
            title=f"🎤  Speaking Part 2 · {stamp}", color=0xEC4899,
            description=f"**{title}**\n" + "\n".join(f"• {b}" for b in bullets)
                        + "\n\n⏱️ Take **1 minute** to prepare, then speak for **1-2 minutes**.\n\n"
                          "**Part 3 follow-ups**\n" + "\n".join(f"• {q}" for q in part3)
                        + "\n\nRecord yourself and share it in the thread, or find a partner in a Speaking Room.")
        ev["vocab"] = discord.Embed(
            title=f"📚  Word of the day · {word}", color=0x14B8A6,
            description=f"*{pos}* · {meaning}\n\n**Example:** {example}\n**Often used with:** {colloc}\n\n"
                        "💬 **Challenge:** use it in your own sentence today.")
        ev["listening"] = discord.Embed(
            title=f"🎧  Listening focus · {stamp}", color=0x0EA5E9,
            description=f"**Tip:** {tl}\n\n**Today's task:** do one Listening section (about 10 minutes) from any "
                        "official practice test, then check every answer and note why each mistake happened.")
        ev["reading"] = discord.Embed(
            title=f"📖  Reading focus · {stamp}", color=0xF59E0B,
            description=f"**Tip:** {tr}\n\n**Today's task:** read one passage in 20 minutes from an official practice "
                        "test, then find the evidence line for every answer, right or wrong.")
        return ev

    async def post_daily(self, guild: discord.Guild, today: date | None = None) -> list[str]:
        today = today or local_today()
        ev = self.build(today)
        sent: list[str] = []

        async def go(keys: tuple[str, ...], embed: discord.Embed, thread: str | None = None, view=None,
                      roles: tuple[str, ...] = (), audio: tuple[bytes, str] | None = None) -> None:
            first = True
            for key in keys:
                content, mentions = ping(guild, *roles) if (roles and first) else (None, discord.AllowedMentions.none())
                extra: dict = {}
                if view:
                    extra["view"] = view
                if audio:
                    extra["file"] = discord.File(io.BytesIO(audio[0]), filename=audio[1])
                msg = await post(guild, key, embed=embed, content=content, allowed_mentions=mentions, **extra)
                if msg is None:
                    continue
                first = False          # only the first channel pings, so nobody is notified twice for the same task
                sent.append(key)
                if thread:
                    try:
                        await msg.create_thread(name=f"{thread} · {today:%d %b}", auto_archive_duration=1440)
                    except discord.HTTPException:
                        pass

        iso = today.isoformat()
        await go(("daily-writing-task", "daily-writing-prompt"), ev["writing"], "Writing answers", roles=("Focus: Writing", "Daily Practice"))
        await go(("daily-speaking-task", "cue-card-of-the-day"), ev["speaking"], "Speaking answers", roles=("Focus: Speaking", "Daily Practice"))
        from cogs.vocab import SaveView
        await go(("word-of-the-day", "daily-vocabulary"), ev["vocab"], "Your sentences", view=SaveView(), roles=("Daily Practice",))
        lis = self.bot.get_cog("Listening")
        item = None
        if lis:
            try:
                await lis.post_answers(guild, iso)
                item = await lis.daily_item(guild, iso)
            except Exception:
                log.exception("Listening audio failed, falling back to the text task")
        if item:
            await go(("daily-listening-task", "daily-listening"), item[0], "Listening answers",
                     roles=("Focus: Listening", "Daily Practice"), audio=(item[1], item[2]))
        else:
            await go(("daily-listening-task", "daily-listening"), ev["listening"], "Listening answers",
                     roles=("Focus: Listening", "Daily Practice"))
        await go(("daily-reading-task", "daily-passage"), ev["reading"], "Reading answers", roles=("Focus: Reading", "Daily Practice"))

        def m(k: str) -> str:
            c = find(guild, k)
            return c.mention if c else f"#{k}"
        pings = role(guild, "Daily Practice")
        hub = discord.Embed(
            title=f"☀️  Today's practice · {today.strftime('%A %d %B')}", color=0xFACC15,
            description=("Five small tasks, about **30-45 minutes** in total. Do what you can. Consistency beats "
                         "cramming.\n\n"
                         f"✍️ {m('daily-writing-task')}\n🎤 {m('daily-speaking-task')}\n"
                         f"📚 {m('word-of-the-day')}\n🎧 {m('daily-listening-task')}\n📖 {m('daily-reading-task')}\n\n"
                         "When you've practised, press the button to keep your 🔥 streak alive."))
        hub.set_footer(text="Tip: get the Daily Practice role in #get-roles to be reminded each morning.")
        msg = await post(guild, "daily-practice-hub", embed=hub, view=StreakView(),
                         content=pings.mention if pings else None,
                         allowed_mentions=discord.AllowedMentions(roles=[pings] if pings else False))
        if msg:
            sent.append("daily-practice-hub")
        return sent

    # ------------------------------------------------------------- schedule
    @tasks.loop(minutes=5)
    async def check(self) -> None:
        now = datetime.now(TZ)
        if now.hour < DAILY_HOUR:
            return
        for guild in self.bot.guilds:
            if await self.bot.db.get(guild.id, "daily_on") != "1":
                continue
            today = now.date().isoformat()
            if await self.bot.db.get(guild.id, "daily_last") == today:
                continue
            await self.bot.db.put(guild.id, "daily_last", today)  # first, so a crash can't double-post
            try:
                await self.post_daily(guild, now.date())
            except Exception:
                log.exception("Daily post failed")

    @check.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    async def enable(self, guild: discord.Guild) -> str:
        await self.bot.db.put(guild.id, "daily_on", "1")
        today = local_today().isoformat()
        if datetime.now(TZ).hour >= DAILY_HOUR and await self.bot.db.get(guild.id, "daily_last") != today:
            await self.bot.db.put(guild.id, "daily_last", today)
            await self.post_daily(guild)
            return f"on · today's tasks posted · next post {DAILY_HOUR:02d}:00 tomorrow"
        return f"on · posts every day at {DAILY_HOUR:02d}:00 ({TZ})"

    # ------------------------------------------------------------- streaks
    async def checkin(self, i: discord.Interaction) -> None:
        db, today = self.bot.db, local_today()
        row = await db.one("SELECT * FROM streaks WHERE guild_id=? AND user_id=?", i.guild.id, i.user.id)
        cur, best, total = (row["current"], row["best"], row["total"]) if row else (0, 0, 0)
        new, already = next_streak(row["last_day"] if row else None, today, cur)
        if already:
            return await i.response.send_message(f"Already counted today. 🔥 **{cur}-day streak**. See you tomorrow!",
                                                 ephemeral=True)
        best, total = max(best, new), total + 1
        await db.run("INSERT INTO streaks(guild_id,user_id,last_day,current,best,total) VALUES(?,?,?,?,?,?) "
                     "ON CONFLICT(guild_id,user_id) DO UPDATE SET last_day=excluded.last_day, current=excluded.current, "
                     "best=excluded.best, total=excluded.total",
                     i.guild.id, i.user.id, today.isoformat(), new, best, total)
        levels = self.bot.get_cog("Levels")
        if levels and isinstance(i.user, discord.Member):
            await levels.add_xp(i.user, 25)
        extra = " 🎉 One whole week!" if new % 7 == 0 else ""
        await i.response.send_message(f"🔥 **{new}-day streak!**{extra} (+25 XP) · best {best} · {total} days total",
                                      ephemeral=True)

    @app_commands.command(name="streak", description="See your practice streak")
    @app_commands.guild_only()
    async def streak(self, i: discord.Interaction, member: discord.Member | None = None) -> None:
        member = member or i.user
        row = await self.bot.db.one("SELECT * FROM streaks WHERE guild_id=? AND user_id=?", i.guild.id, member.id)
        if not row:
            return await i.response.send_message(f"{member.display_name} hasn't started a streak yet.", ephemeral=True)
        live = row["last_day"] in (local_today().isoformat(), (local_today() - timedelta(days=1)).isoformat())
        now = row["current"] if live else 0
        week = 7 if now and now % 7 == 0 else now % 7
        await reply(i, "stat", {
            "avatar": member, "name": name_of(member), "sub": f"On a {now}-day streak" if now else "Ready to start again",
            "stats": [("Day streak", str(now)), ("Best streak", str(row["best"])), ("Days practised", str(row["total"]))],
            "days": week, "days_note": "Full week done!" if week == 7 else f"{7 - week} to a full week",
        }, discord.Embed(color=0xC90407, description=f"🔥 **{member.display_name}**: {now}-day streak · best **{row['best']}** · "
                                                     f"**{row['total']}** days practised"), ephemeral=True)

    @app_commands.command(name="streaks", description="Top practice streaks in the server")
    @app_commands.guild_only()
    async def streaks(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all(
            "SELECT user_id, current, best FROM streaks WHERE guild_id=? AND last_day>=? ORDER BY current DESC LIMIT 10",
            i.guild.id, (local_today() - timedelta(days=1)).isoformat())
        e = discord.Embed(title="🔥  Longest active streaks", color=0xF97316,
                          description="\n".join(f"`{n}.` <@{r['user_id']}> · **{r['current']}** days (best {r['best']})"
                                                for n, r in enumerate(rows, 1)) or "*No active streaks yet.*")
        people = [(r, find_user(self.bot, i.guild, r["user_id"])) for r in rows]
        await reply(i, "board", {"title": "Longest active streaks", "sub": "Practising every day", "empty": "No active streaks yet.",
                                 "rows": [{"name": name_of(u), "avatar": u, "value": f"{r['current']} day{'s' if r['current'] != 1 else ''}", "note": f"best {r['best']}", "score": r["current"]}
                                          for r, u in people]}, e)

    # ------------------------------------------------------------- admin
    @app_commands.command(name="dailysetup", description="Turn on the automatic daily practice posts (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def dailysetup(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        await i.followup.send("✅ Daily practice: " + await self.enable(i.guild))

    @app_commands.command(name="dailyoff", description="Turn off the daily practice posts (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def dailyoff(self, i: discord.Interaction) -> None:
        await self.bot.db.put(i.guild.id, "daily_on", "0")
        await i.response.send_message("⏸️ Daily practice posts are off.", ephemeral=True)

    @app_commands.command(name="dailynow", description="Post today's practice right now (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def dailynow(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        sent = await self.post_daily(i.guild)
        await i.followup.send(f"✅ Posted in {len(sent)} channel(s)." if sent
                              else "⚠️ None of the daily-practice channels were found. Run `/channelsetup` first.")


def persistent_views() -> list[discord.ui.View]:
    return [StreakView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Daily(bot))
