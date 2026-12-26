"""Onboarding: a 'Set up my profile' button gives the right roles and a starter plan; /profile shows it."""
from __future__ import annotations

import logging
import time
from datetime import date, datetime

import discord
from discord import app_commands
from discord.ext import commands

from core.cardkit import name_of, reply
from core.channels import find
from core.config import TZ
from core.perms import role

log = logging.getLogger("ielts-bot")

EXAMS = ["Academic", "General Training", "Not Sure Yet"]
TARGETS = ["Target Band 5-5.5", "Target Band 6-6.5", "Target Band 7-7.5", "Target Band 8+"]
TIMINGS = ["Test Within 1 Month", "Test Within 3 Months", "Test Within 6 Months", "No Date Yet", "Test Completed"]
FOCUS = ["Focus: Listening", "Focus: Reading", "Focus: Writing", "Focus: Speaking"]

PLAN = {
    "Focus: Listening": "Listen to one English talk a day without subtitles, and do a timed practice section every 2 days. Write down every answer you missed and why.",
    "Focus: Reading": "Read one 700-word article daily: skim for 2 minutes, then scan for answers. Do one timed passage every 2 days and review each mistake.",
    "Focus: Writing": "Write one Task 2 paragraph daily and one full essay each week. Post it in the writing channels or use `/feedback`, then rewrite it once.",
    "Focus: Speaking": "Record yourself answering one cue card every day. Find a partner with `/buddy post` or `/speakingmatch`, and practise Part 3 opinions out loud.",
}
TIMING_TIP = {
    "Test Within 1 Month": "You have little time, so take a full mock every 4-5 days and spend the rest on your weakest skill.",
    "Test Within 3 Months": "Build the basics for 4 weeks, then add full mocks every week.",
    "Test Within 6 Months": "You have time to build vocabulary and grammar. Aim for steady daily practice and a mock every 2 weeks.",
    "No Date Yet": "Set a date when you can: `/testdate set`. A date makes studying much easier.",
    "Test Completed": "Well done! Share your result with `/scoreclaim`, and consider helping others as a helper.",
}


class ProfileView(discord.ui.View):
    def __init__(self, member: discord.Member) -> None:
        super().__init__(timeout=600)
        self.member = member
        self.pick: dict[str, str] = {}
        self._add("exam", "Which test?", EXAMS, 0)
        self._add("target", "Target band", TARGETS, 1, labels=[t.replace("Target Band ", "") for t in TARGETS])
        self._add("weak", "Your weakest skill", FOCUS, 2, labels=[f.replace("Focus: ", "") for f in FOCUS])
        self._add("timing", "When is your test?", TIMINGS, 3)

    def _add(self, key: str, placeholder: str, values: list[str], row: int, labels: list[str] | None = None) -> None:
        sel = discord.ui.Select(placeholder=placeholder, row=row, min_values=1, max_values=1,
                                options=[discord.SelectOption(label=(labels or values)[n], value=v) for n, v in enumerate(values)])

        async def cb(i: discord.Interaction, key=key, sel=sel) -> None:
            self.pick[key] = sel.values[0]
            for o in sel.options:
                o.default = o.value == sel.values[0]
            await i.response.edit_message(view=self)
        sel.callback = cb
        self.add_item(sel)

    @discord.ui.button(label="Save my profile", emoji="✅", style=discord.ButtonStyle.success, row=4)
    async def save(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        if len(self.pick) < 4:
            return await i.response.send_message("Please choose an option in all four menus first.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await i.client.get_cog("Onboarding").apply(i, self.pick)


class StartView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Set up my profile", emoji="🎯", style=discord.ButtonStyle.primary, custom_id="onb:start")
    async def start(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        if role(i.guild, "Unverified") in i.user.roles:
            return await i.response.send_message("Please verify first (the ✅ button in the verification channel), then come back here.", ephemeral=True)
        await i.response.send_message("Answer these four questions and I'll give you the right roles and a starter plan.",
                                      view=ProfileView(i.user), ephemeral=True)


class Onboarding(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def swap_roles(self, member: discord.Member, group: list[str], chosen: str | None) -> None:
        rm = [r for r in member.roles if r.name in group and r.name != chosen]
        add = role(member.guild, chosen) if chosen else None
        try:
            if rm:
                await member.remove_roles(*rm, reason="Profile update")
            if add and add not in member.roles:
                await member.add_roles(add, reason="Profile update")
        except discord.HTTPException:
            log.warning("could not update profile roles for %s", member.id)

    async def apply(self, i: discord.Interaction, pick: dict[str, str]) -> None:
        m, db = i.user, self.bot.db
        first = not await db.one("SELECT 1 FROM profiles WHERE guild_id=? AND user_id=?", i.guild_id, m.id)
        await self.swap_roles(m, EXAMS, pick["exam"])
        await self.swap_roles(m, TARGETS, pick["target"])
        await self.swap_roles(m, FOCUS, pick["weak"])
        await self.swap_roles(m, TIMINGS, pick["timing"])
        await db.run(
            "INSERT INTO profiles(guild_id,user_id,exam,target,weak,timing,updated) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(guild_id,user_id) DO UPDATE SET exam=excluded.exam,target=excluded.target,weak=excluded.weak,"
            "timing=excluded.timing,updated=excluded.updated", i.guild_id, m.id, pick["exam"], pick["target"], pick["weak"],
            pick["timing"], int(time.time()))
        if first and (lv := self.bot.get_cog("Levels")):
            await lv.add_xp(m, 50)
        daily = find(i.guild, "daily-practice-hub")
        e = discord.Embed(title="🎯  Your starter plan", color=0x57F287,
                          description=f"**{pick['exam']}** · **{pick['target']}** · weakest: **{pick['weak'].replace('Focus: ', '')}**")
        e.add_field(name=f"This week: {pick['weak'].replace('Focus: ', '')}", value=PLAN[pick["weak"]], inline=False)
        e.add_field(name="Timing", value=TIMING_TIP[pick["timing"]], inline=False)
        e.add_field(name="Every day", value=f"Join the daily practice in {daily.mention if daily else 'the daily practice channel'} and keep your 🔥 streak.\n"
                                            "Use `/studyplan` for a personal weekly plan and `/progress add` to track your scores.", inline=False)
        if first:
            e.set_footer(text="+50 XP for finishing your profile!")
        await i.followup.send(embed=e, ephemeral=True)

    async def post_panel(self, guild: discord.Guild, channel: discord.TextChannel | None = None):
        ch = channel or find(guild, "get-roles") or find(guild, "welcome")
        if not isinstance(ch, discord.TextChannel):
            return None
        e = discord.Embed(title="🎯  Start here: set up your profile", color=0x5865F2, description=(
            "Tell us about your IELTS goal and we'll tailor your roles and plan.\n\n"
            "**It takes 20 seconds:** which test, your target band, your weakest skill and when your test is.\n"
            "You'll get matching roles, a starter plan, and +50 XP. You can change it any time by pressing the button again."))
        async for m in ch.history(limit=30):
            if m.author.id == self.bot.user.id and m.embeds and m.embeds[0].title and m.embeds[0].title.startswith("🎯"):
                try:
                    await m.delete()
                except discord.HTTPException:
                    pass
        await ch.send(embed=e, view=StartView())
        return ch

    @app_commands.command(name="onboardingpanel", description="Post the 'Set up my profile' panel (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def onboardingpanel(self, i: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await i.response.defer(ephemeral=True)
        ch = await self.post_panel(i.guild, channel)
        await i.followup.send(f"✅ Posted in {ch.mention}." if ch else "I couldn't find a channel. Pick one with the `channel` option.", ephemeral=True)

    @commands.Cog.listener()
    async def on_member_verified(self, member: discord.Member) -> None:
        ch = find(member.guild, "get-roles")
        where = ch.mention if ch else "the get-roles channel"
        try:
            await member.send(f"👋 Welcome to **{member.guild.name}**, {member.display_name}!\n"
                              f"Next step: press **Set up my profile** in {where} to get your roles and a starter plan (+50 XP).\n"
                              "Try `/rank`, `/band` and `/ask` too.")
        except discord.HTTPException:
            pass

    @app_commands.command(name="profile", description="Show your IELTS profile (or a member's)")
    @app_commands.guild_only()
    async def profile(self, i: discord.Interaction, member: discord.Member | None = None, public: bool = False) -> None:
        m = member or i.user
        row = await self.bot.db.one("SELECT * FROM profiles WHERE guild_id=? AND user_id=?", i.guild_id, m.id)
        xp = await self.bot.db.one("SELECT xp FROM xp WHERE guild_id=? AND user_id=?", i.guild_id, m.id)
        st = await self.bot.db.one("SELECT current,best FROM streaks WHERE guild_id=? AND user_id=?", i.guild_id, m.id)
        from cogs.levels import level_for, rank_for
        lv = level_for(xp["xp"]) if xp else 0
        e = discord.Embed(title=f"🎓  {m.display_name}", color=0x5865F2)
        e.set_thumbnail(url=m.display_avatar.url)
        e.add_field(name="Level", value=f"{lv} · {rank_for(lv)}")
        e.add_field(name="XP", value=f"{xp['xp']:,}" if xp else "0")
        e.add_field(name="🔥 Streak", value=f"{st['current']} (best {st['best']})" if st else "0")
        if row:
            e.add_field(name="Test", value=row["exam"] or "–")
            e.add_field(name="Target", value=(row["target"] or "–").replace("Target Band ", ""))
            e.add_field(name="Weakest skill", value=(row["weak"] or "–").replace("Focus: ", ""))
            if row["test_date"]:
                left = (date.fromisoformat(row["test_date"]) - datetime.now(TZ).date()).days
                e.add_field(name="Test date", value=f"{row['test_date']} ({left} days)" if left >= 0 else row["test_date"])
        else:
            e.description = "No profile yet. Press **Set up my profile** in the get-roles channel." if m.id == i.user.id else "No profile set up yet."
        when = "Not set"
        if row and row["test_date"]:
            left = (date.fromisoformat(row["test_date"]) - datetime.now(TZ).date()).days
            when = f"in {left} days" if left > 1 else "tomorrow" if left == 1 else "today" if left == 0 else "Completed"
        await reply(i, "profile", {
            "avatar": m, "name": name_of(m), "sub": rank_for(lv),
            "stats": [("Level", str(lv)), ("Total XP", f"{xp['xp'] if xp else 0:,}"),
                      ("Day streak", str(st["current"] if st else 0)), ("Best streak", str(st["best"] if st else 0))],
            "has": bool(row), "weak": (row["weak"] or "").replace("Focus: ", "") if row else "",
            "facts": [("Test", row["exam"] or "Not set"), ("Target", (row["target"] or "Not set").replace("Target Band ", "Band ")),
                      ("Test date", when)] if row else [],
            "empty": ("No IELTS profile yet", "Press “Set up my profile” in the get-roles channel." if m.id == i.user.id
                      else "This member hasn't set one up."),
        }, e, ephemeral=not public)


def persistent_views() -> list[discord.ui.View]:
    return [StartView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Onboarding(bot))
