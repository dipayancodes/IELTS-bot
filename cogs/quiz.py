"""Daily quiz: one multiple-choice question a day with answer buttons, +10 XP for a right answer."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import config
from core.channels import find, post
from core.perms import MODS, has_any
from core.pings import ping
from core.quizbank import QUIZ

log = logging.getLogger("ielts-bot")
XP = 10
CHANNELS = ("vocabulary-quizzes", "grammar-quizzes", "english-games", "daily-practice-hub")
LETTERS = "ABCD"


class QuizView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        for n in range(4):
            b = discord.ui.Button(label=LETTERS[n], style=discord.ButtonStyle.secondary, custom_id=f"quiz:{n}")
            b.callback = self.make(n)
            self.add_item(b)

    @staticmethod
    def make(n: int):
        async def cb(i: discord.Interaction) -> None:
            await i.client.get_cog("Quiz").answer(i, n)
        return cb


class Quiz(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.loop.start()

    async def cog_unload(self) -> None:
        self.loop.cancel()

    def embed(self, idx: int, day: str) -> discord.Embed:
        q, opts, _, _ = QUIZ[idx % len(QUIZ)]
        e = discord.Embed(title=f"🧠  Daily quiz · {day}", color=0x8B5CF6,
                          description=f"**{q}**\n\n" + "\n".join(f"**{LETTERS[n]}.** {o}" for n, o in enumerate(opts)))
        e.set_footer(text=f"One try each · +{XP} XP for a correct answer")
        return e

    async def post_quiz(self, guild: discord.Guild, day: str | None = None) -> discord.Message | None:
        day = day or f"{time.strftime('%d %b', time.gmtime(time.time() + 19800))}"
        n = int(await self.bot.db.get(guild.id, "quiz_n", "0") or 0)
        sent = None
        for key in CHANNELS:
            if find(guild, key):
                content, mentions = ping(guild, "Daily Practice")
                sent = await post(guild, key, embed=self.embed(n, day), view=QuizView(), content=content, allowed_mentions=mentions)
                if sent:
                    try:
                        await sent.create_thread(name=f"Quiz discussion · {day}", auto_archive_duration=1440)
                    except discord.HTTPException:
                        pass
                break
        if sent:
            await self.bot.db.run("INSERT OR REPLACE INTO quiz_q VALUES(?,?,?,?)", sent.id, guild.id, n % len(QUIZ), day)
            await self.bot.db.put(guild.id, "quiz_n", str(n + 1))
        return sent

    async def answer(self, i: discord.Interaction, choice: int) -> None:
        row = await self.bot.db.one("SELECT * FROM quiz_q WHERE msg_id=?", i.message.id)
        if not row:
            return await i.response.send_message("This quiz is no longer active.", ephemeral=True)
        q, opts, right, why = QUIZ[row["idx"]]
        prev = await self.bot.db.one("SELECT * FROM quiz_ans WHERE msg_id=? AND user_id=?", i.message.id, i.user.id)
        if prev:
            return await i.response.send_message("You already answered this one. See you at tomorrow's quiz! 🙂", ephemeral=True)
        ok = choice == right
        await self.bot.db.run("INSERT INTO quiz_ans VALUES(?,?,?,?)", i.message.id, i.user.id, choice, int(ok))
        if ok:
            lv = self.bot.get_cog("Levels")
            if lv and isinstance(i.user, discord.Member):
                await lv.add_xp(i.user, XP)
        res = await self.bot.db.one("SELECT COUNT(*) n, SUM(correct) c FROM quiz_ans WHERE msg_id=?", i.message.id)
        head = f"✅ **Correct!** +{XP} XP" if ok else f"❌ Not quite. The answer is **{LETTERS[right]}. {opts[right]}**"
        await i.response.send_message(f"{head}\n{why}\n-# {res['c'] or 0}/{res['n']} members got it right so far.", ephemeral=True)

    @tasks.loop(minutes=30)
    async def loop(self) -> None:
        from datetime import datetime
        now = datetime.now(config.TZ)
        if now.hour < config.DAILY_HOUR:
            return
        today = now.strftime("%Y-%m-%d")
        for g in self.bot.guilds:
            if await self.bot.db.get(g.id, "quiz_on", "1") != "1" or await self.bot.db.get(g.id, "quiz_last") == today:
                continue
            await self.bot.db.put(g.id, "quiz_last", today)
            await self.post_quiz(g, now.strftime("%d %b"))

    @loop.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="quizpost", description="Post a quiz question now (staff)")
    @app_commands.guild_only()
    async def quizpost(self, i: discord.Interaction) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Staff only.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        sent = await self.post_quiz(i.guild)
        await i.followup.send(f"✅ Posted in {sent.channel.mention}." if sent else "⚠️ I couldn't find a quiz channel (vocabulary-quizzes).", ephemeral=True)

    @app_commands.command(name="quizstreak", description="How many daily quizzes you have answered")
    @app_commands.guild_only()
    async def quizstreak(self, i: discord.Interaction) -> None:
        r = await self.bot.db.one("SELECT COUNT(*) n, COALESCE(SUM(correct),0) c FROM quiz_ans WHERE user_id=?", i.user.id)
        await i.response.send_message(f"🧠 You've answered **{r['n']}** daily quiz question(s) and got **{r['c']}** right.", ephemeral=True)


def persistent_views() -> list[discord.ui.View]:
    return [QuizView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Quiz(bot))
