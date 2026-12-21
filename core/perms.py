"""Who counts as what. Names match the roles created by /rolesetup."""
from __future__ import annotations

import time

import discord

MODS = {"Administrator", "Community Manager", "Head Moderator", "Senior Moderator", "Moderator", "Trial Moderator"}
TEACH = {"Administrator", "Community Manager", "Academic Director", "Head Teacher", "Senior Instructor", "Instructor",
         "Trainee Instructor", "Writing Examiner", "Speaking Examiner", "Listening Specialist", "Reading Specialist"}
SUPPORT = MODS | {"Support Team"}
HIRING = {"Administrator", "Community Manager", "Academic Director", "Head Moderator", "Head Teacher"}


def has_any(member: discord.abc.User, names: set[str]) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return member.guild_permissions.administrator or any(r.name in names for r in member.roles)


def role(guild: discord.Guild, name: str) -> discord.Role | None:
    return discord.utils.get(guild.roles, name=name)


# --- "the bot just did this" marks, so the event logs don't double-report moderation actions -------------
def mark(bot, guild_id: int, user_id: int, action: str) -> None:
    bot.recent_mod[(guild_id, user_id, action)] = time.monotonic()


def was_recent(bot, guild_id: int, user_id: int, action: str) -> bool:
    t = bot.recent_mod.pop((guild_id, user_id, action), None)
    return t is not None and time.monotonic() - t < 20
