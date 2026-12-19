"""Self-assignable role groups for /rolespanel (persistent select menus)."""
from __future__ import annotations

from dataclasses import dataclass

import discord


@dataclass(frozen=True)
class Group:
    key: str
    emoji: str
    title: str
    blurb: str
    multi: bool
    color: int
    options: tuple[tuple[str, str, str], ...]  # (role name, emoji, short description)


GROUPS: tuple[Group, ...] = (
    Group("band", "🎯", "Target band",
          "Which overall band are you aiming for? This also unlocks your **study group** channels.\n"
          "*Pick one. A new choice replaces the old one.*", False, 0x6366F1, (
              ("Target Band 5-5.5", "🌱", "Building a solid foundation"),
              ("Target Band 6-6.5", "🌿", "Reaching the standard entry level"),
              ("Target Band 7-7.5", "🌳", "Competitive scores for top courses"),
              ("Target Band 8+", "🏔️", "Expert-level precision"))),
    Group("test", "📝", "Test type",
          "Which version of IELTS are you preparing for?\n*Pick one.*", False, 0x0EA5E9, (
              ("Academic", "🎓", "University study and professional registration"),
              ("General Training", "💼", "Work, training and migration"),
              ("Not Sure Yet", "❔", "Still deciding. We'll help you choose"))),
    Group("timing", "📅", "Exam timing",
          "When is your test? Helps us group people on the same schedule.\n*Pick one.*", False, 0xF59E0B, (
              ("Test Within 1 Month", "🔥", "Final sprint"),
              ("Test Within 3 Months", "⏳", "Steady preparation"),
              ("Test Within 6 Months", "🗓️", "Plenty of time to build skills"),
              ("No Date Yet", "🧭", "Not booked yet"),
              ("Test Completed", "✅", "Already sat the test"))),
    Group("skills", "🎧", "Skill focus",
          "Which skills do you most want to improve?\n*Pick as many as you like.*", True, 0x14B8A6, (
              ("Focus: Listening", "🎧", "Accents, note-taking and question types"),
              ("Focus: Reading", "📖", "Speed, skimming and tricky questions"),
              ("Focus: Writing", "✍️", "Task 1, Task 2 and accuracy"),
              ("Focus: Speaking", "🎤", "Fluency, ideas and pronunciation"))),
    Group("level", "📶", "English level",
          "Your current general English level (CEFR).\n*Pick one.*", False, 0x22C55E, (
              ("Beginner (A1-A2)", "🌱", "Learning the basics"),
              ("Intermediate (B1-B2)", "🌿", "Comfortable with everyday English"),
              ("Advanced (C1-C2)", "🌳", "Fluent and polishing"))),
    Group("purpose", "🧳", "Your purpose",
          "Why are you taking IELTS?\n*Pick as many as apply.*", True, 0xEC4899, (
              ("Study Abroad", "🎓", "University or college overseas"),
              ("Immigration", "🛂", "Visa and migration"),
              ("Career", "💼", "Work and professional registration"),
              ("Scholarship", "🏅", "Funding and awards"))),
    Group("region", "🌍", "Region",
          "Where are you based? Great for finding study partners in your time zone.\n*Pick one.*", False, 0x8B5CF6, (
              ("South Asia", "🌏", "India, Pakistan, Bangladesh, Nepal, Sri Lanka…"),
              ("East Asia", "🌏", "China, Japan, Korea, Taiwan, Hong Kong…"),
              ("Southeast Asia", "🌏", "Vietnam, Philippines, Indonesia, Thailand…"),
              ("Middle East", "🌍", "Gulf states, Iran, Iraq, Türkiye, Egypt…"),
              ("Africa", "🌍", "Nigeria, Ghana, Kenya, South Africa…"),
              ("Europe", "🌍", "EU, UK and the rest of Europe"),
              ("Americas", "🌎", "North, Central and South America"),
              ("Oceania", "🌏", "Australia, New Zealand and the Pacific"))),
    Group("pings", "🔔", "Notifications",
          "Choose which pings you want. Everything is **opt-in**, and you can change it any time.\n"
          "*Pick as many as you like, or none.*", True, 0xEF4444, (
              ("Announcements Ping", "📢", "Important server news"),
              ("Class Alerts", "🎙️", "Live classes starting soon"),
              ("Daily Practice", "☀️", "Daily task reminders"),
              ("Mock Tests", "📝", "Mock test dates"),
              ("Events", "🎉", "Events and challenges"),
              ("Giveaways", "🎁", "Prizes and giveaways"),
              ("IELTS News", "📰", "Test and policy updates"),
              ("Study Buddy Requests", "🤝", "People looking for partners"))),
)
BY_KEY = {g.key: g for g in GROUPS}


class _Select(discord.ui.Select):
    def __init__(self, group: Group) -> None:
        self.group = group
        super().__init__(
            custom_id=f"ielts:pick:{group.key}",
            placeholder=f"{group.emoji}  Choose your {group.title.lower()}…",
            min_values=0, max_values=len(group.options) if group.multi else 1,
            options=[discord.SelectOption(label=n, emoji=e, description=d, value=n)
                     for n, e, d in group.options])

    async def callback(self, interaction: discord.Interaction) -> None:
        guild, member = interaction.guild, interaction.user
        if guild is None or not isinstance(member, discord.Member):
            return await interaction.response.send_message("Use this inside the server.", ephemeral=True)
        if discord.utils.get(member.roles, name="Unverified"):
            return await interaction.response.send_message(
                "Please verify first, then come back to pick your roles. ✅", ephemeral=True)

        chosen = set(self.values)
        in_group = [r for r in (discord.utils.get(guild.roles, name=n) for n, *_ in self.group.options) if r]
        if len(in_group) < len(self.group.options):
            return await interaction.response.send_message(
                "⚠️ Some roles are missing. Ask an administrator to run `/rolesetup`.", ephemeral=True)
        add = [r for r in in_group if r.name in chosen and r not in member.roles]
        remove = [r for r in in_group if r.name not in chosen and r in member.roles]
        try:
            if remove:
                await member.remove_roles(*remove, reason=f"Self-roles: {self.group.title}")
            if add:
                await member.add_roles(*add, reason=f"Self-roles: {self.group.title}")
        except discord.Forbidden:
            return await interaction.response.send_message(
                "⚠️ I can't change those roles. Ask an administrator to move my role above them.", ephemeral=True)

        now = [r.mention for r in in_group if r.name in chosen]
        text = ("**Updated!** " + ", ".join(now)) if now else "**Cleared.** You no longer have any roles in this group."
        await interaction.response.send_message(f"{self.group.emoji} {text}", ephemeral=True)


class RolePicker(discord.ui.View):
    def __init__(self, group: Group) -> None:
        super().__init__(timeout=None)
        self.add_item(_Select(group))


def role_views() -> list[RolePicker]:
    return [RolePicker(g) for g in GROUPS]
