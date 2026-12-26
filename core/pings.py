"""Role pings: pick the first role that exists and build the matching AllowedMentions."""
from __future__ import annotations

import discord

# Roles that members opt into for notifications. They must be mentionable for the bot to ping them.
PING_ROLES = ("Announcements Ping", "Class Alerts", "Daily Practice", "Mock Tests", "Events", "Giveaways", "IELTS News",
              "Study Buddy Requests", "Focus: Listening", "Focus: Reading", "Focus: Writing", "Focus: Speaking",
              "Teaching Staff")


def ping(guild: discord.Guild, *names: str) -> tuple[str | None, discord.AllowedMentions]:
    """-> (message content with the role mention, allowed_mentions). Uses the first role in `names` that exists."""
    for n in names:
        r = discord.utils.get(guild.roles, name=n)
        if r:
            return r.mention, discord.AllowedMentions(roles=[r], users=False, everyone=False)
    return None, discord.AllowedMentions.none()


async def make_mentionable(guild: discord.Guild) -> int:
    """Switch the notification roles to mentionable (a rerun of /rolesetup keeps them that way). Returns how many changed."""
    n = 0
    for name in PING_ROLES:
        r = discord.utils.get(guild.roles, name=name)
        if r and not r.mentionable:
            try:
                await r.edit(mentionable=True, reason="Allow the bot to ping this notification role")
                n += 1
            except discord.HTTPException:
                pass
    return n
