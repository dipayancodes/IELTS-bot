"""Weekly challenge (Mondays) and Student of the Week (top XP of the previous week)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks

from cogs.levels import week_key
from core import bank
from core.cardkit import find_user, name_of, reply
from core.channels import find, post
from core.config import DAILY_HOUR, TZ
from core.perms import MODS, TEACH, has_any, role

log = logging.getLogger("ielts-bot")
CHALLENGE_XP = 100
MIN_SOTW_XP = 100


def challenge_for(d: datetime):
    return bank.WEEKLY[d.isocalendar()[1] % len(bank.WEEKLY)]


class DoneView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="I completed it", emoji="✅", style=discord.ButtonStyle.success, custom_id="wk:done")
    async def done(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.client.get_cog("Weekly").complete(i)


class Weekly(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.check.start()

    async def cog_unload(self) -> None:
        self.check.cancel()

    # ---------------- challenge ----------------
    async def post_challenge(self, guild: discord.Guild):
        now = datetime.now(TZ)
        title, text, tip = challenge_for(now)
        wk = week_key(now)
        e = discord.Embed(title=f"🏁  Weekly Challenge · {title}", color=0xF59E0B, description=text)
        e.add_field(name="💡 Tip", value=tip, inline=False)
        e.add_field(name="Reward", value=f"**+{CHALLENGE_XP} XP** when you press the button below. Share your work in the thread!", inline=False)
        e.set_footer(text=f"Week {wk} · ends Sunday night")
        ping = role(guild, "Events")
        ch = find(guild, "weekly-challenge")
        if not isinstance(ch, discord.TextChannel):
            return None
        msg = await ch.send(content=ping.mention if ping else None, embed=e, view=DoneView(),
                            allowed_mentions=discord.AllowedMentions(roles=True))
        try:
            await msg.create_thread(name=f"{title} · share your work"[:100])
        except discord.HTTPException:
            pass
        await self.bot.db.put(guild.id, "wk_msg", str(msg.id))
        await self.bot.db.put(guild.id, "wk_week", wk)
        return ch

    async def complete(self, i: discord.Interaction) -> None:
        db = self.bot.db
        if str(i.message.id) != await db.get(i.guild_id, "wk_msg"):
            return await i.response.send_message("This challenge has ended. Look for the newest one!", ephemeral=True)
        wk = await db.get(i.guild_id, "wk_week")
        if await db.one("SELECT 1 FROM challenge_done WHERE guild_id=? AND user_id=? AND week=?", i.guild_id, i.user.id, wk):
            return await i.response.send_message("You already claimed this week's reward. See you next Monday! 💪", ephemeral=True)
        await db.run("INSERT INTO challenge_done VALUES(?,?,?)", i.guild_id, i.user.id, wk)
        levels = self.bot.get_cog("Levels")
        if levels:
            await levels.add_xp(i.user, CHALLENGE_XP)
        await i.response.send_message(f"🎉 Challenge complete! **+{CHALLENGE_XP} XP**.", ephemeral=True)

    # ---------------- student of the week ----------------
    async def post_sotw(self, guild: discord.Guild, week: str):
        rows = await self.bot.db.all("SELECT user_id, xp FROM xp_week WHERE guild_id=? AND week=? ORDER BY xp DESC LIMIT 30", guild.id, week)
        top = []
        for r in rows:
            m = guild.get_member(r["user_id"])
            if m and not m.bot and not has_any(m, MODS | TEACH) and r["xp"] >= MIN_SOTW_XP:
                top.append((m, r["xp"]))
            if len(top) == 3:
                break
        if not top:
            return None
        win = top[0][0]
        e = discord.Embed(title="🌟  Student of the Week", color=0x2ECC71,
                          description=f"Congratulations {win.mention}! You earned the most XP this week (**{top[0][1]:,}**). "
                                      "Thank you for showing everyone what consistent practice looks like.")
        e.set_thumbnail(url=win.display_avatar.url)
        if len(top) > 1:
            medals = ("🥈", "🥉")
            e.add_field(name="Runners-up", value="\n".join(f"{medals[n]} {m.mention} · {x:,} XP" for n, (m, x) in enumerate(top[1:])), inline=False)
        e.set_footer(text=f"Week {week} · earn XP by chatting, studying in voice, daily practice and challenges")
        await self.award(guild, win, e)
        return find(guild, "student-of-the-week")

    async def award(self, guild: discord.Guild, member: discord.Member, embed: discord.Embed) -> None:
        r = role(guild, "Student of the Week")
        if r:
            for m in list(r.members):
                if m.id != member.id:
                    try:
                        await m.remove_roles(r, reason="New Student of the Week")
                    except discord.HTTPException:
                        pass
            try:
                await member.add_roles(r, reason="Student of the Week")
            except discord.HTTPException:
                log.warning("could not give Student of the Week role")
        await post(guild, "student-of-the-week", embed=embed, allowed_mentions=discord.AllowedMentions(users=True))
        await post(guild, "announcements", content=f"🌟 {member.mention} is our new **Student of the Week**! See <#{(find(guild, 'student-of-the-week') or guild.text_channels[0]).id}>.",
                   allowed_mentions=discord.AllowedMentions(users=True))
        try:
            await member.send(f"🌟 You are **Student of the Week** in **{guild.name}**! Well done.")
        except discord.HTTPException:
            pass
        lv = self.bot.get_cog("Levels")
        if lv:
            await lv.add_xp(member, 200)

    # ---------------- automatic weekly run ----------------
    async def run_week(self, guild: discord.Guild) -> None:
        now = datetime.now(TZ)
        prev = week_key(now - timedelta(days=7))
        try:
            await self.post_sotw(guild, prev)
        except Exception:
            log.exception("student of the week failed")
        await self.post_challenge(guild)

    @tasks.loop(minutes=10)
    async def check(self) -> None:
        now = datetime.now(TZ)
        if now.weekday() != 0 or now.hour < DAILY_HOUR:
            return
        wk = week_key(now)
        for g in self.bot.guilds:
            if await self.bot.db.get(g.id, "weekly_on") != "1" or await self.bot.db.get(g.id, "weekly_last") == wk:
                continue
            await self.bot.db.put(g.id, "weekly_last", wk)
            try:
                await self.run_week(g)
            except Exception:
                log.exception("weekly run failed")

    @check.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    async def enable(self, guild: discord.Guild):
        await self.bot.db.put(guild.id, "weekly_on", "1")
        await self.bot.db.put(guild.id, "weekly_last", week_key())  # this week is posted now; next run is next Monday
        return await self.post_challenge(guild)

    # ---------------- commands ----------------
    @app_commands.command(name="weeklysetup", description="Turn on weekly challenges and Student of the Week (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def weeklysetup(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        ch = await self.enable(i.guild)
        await i.followup.send(f"✅ Weekly challenge is on and this week's challenge is in {ch.mention}. "
                              f"Every Monday after {DAILY_HOUR}:00 I post a new one and crown the Student of the Week."
                              if ch else "Switched on, but I can't find the weekly-challenge channel. Run `/channelsetup`.", ephemeral=True)

    @app_commands.command(name="weeklyoff", description="Turn off weekly challenges (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def weeklyoff(self, i: discord.Interaction) -> None:
        await self.bot.db.put(i.guild_id, "weekly_on", "0")
        await i.response.send_message("⏸️ Weekly posts are off.", ephemeral=True)

    @app_commands.command(name="sotw", description="Staff: crown a Student of the Week by hand")
    @app_commands.guild_only()
    @app_commands.describe(member="Who", reason="Why they deserve it")
    async def sotw(self, i: discord.Interaction, member: discord.Member, reason: app_commands.Range[str, 5, 600]) -> None:
        if not has_any(i.user, MODS | TEACH):
            return await i.response.send_message("🔒 Staff only.", ephemeral=True)
        if member.bot:
            return await i.response.send_message("Bots can't win. 🤖", ephemeral=True)
        await i.response.defer(ephemeral=True)
        e = discord.Embed(title="🌟  Student of the Week", color=0x2ECC71,
                          description=f"Congratulations {member.mention}!\n\n> {reason}\n\n*Chosen by {i.user.mention}*")
        e.set_thumbnail(url=member.display_avatar.url)
        await self.award(i.guild, member, e)
        await i.followup.send("✅ Done.", ephemeral=True)

    @app_commands.command(name="weekxp", description="Top XP earners this week")
    @app_commands.guild_only()
    async def weekxp(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT user_id,xp FROM xp_week WHERE guild_id=? AND week=? ORDER BY xp DESC LIMIT 10", i.guild_id, week_key())
        text = "\n".join(f"**{n}.** <@{r['user_id']}> · {r['xp']:,} XP" for n, r in enumerate(rows, 1)) or "No XP earned yet this week."
        people = [(r, find_user(self.bot, i.guild, r["user_id"])) for r in rows]
        await reply(i, "board", {"title": "This week's top learners", "sub": "XP earned since Monday", "empty": "No XP earned yet this week.",
                                 "rows": [{"name": name_of(u), "avatar": u, "value": f"{r['xp']:,} XP", "note": "", "score": r["xp"]}
                                          for r, u in people]}, discord.Embed(title="📈  This week's top learners", description=text, color=0x5865F2))


def persistent_views() -> list[discord.ui.View]:
    return [DoneView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Weekly(bot))
