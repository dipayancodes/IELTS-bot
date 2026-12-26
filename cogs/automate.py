"""/automate - the one-time command that switches everything on."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from cogs.applications import POSITIONS

log = logging.getLogger("ielts-bot")


class Automate(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="automate", description="One-time setup: switch on daily posts, timetable, tickets and more (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def automate(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        g, b = i.guild, self.bot
        steps: list[tuple[str, object]] = [
            ("Daily practice posts", lambda: b.get_cog("Daily").enable(g)),
            ("Role pings and daily threads", lambda: b.get_cog("Daily").prepare(g)),
            ("Live leaderboard", lambda: b.get_cog("Levels").setup_board(g)),
            ("Live class timetable", lambda: b.get_cog("Classes").setup_timetable(g)),
            ("Ticket panel (help-desk)", lambda: b.get_cog("Tickets").post_panel(g)),
            *((f"Applications: {v['label']}", (lambda k=k: b.get_cog("Applications").post_panel(g, k)))
              for k, v in POSITIONS.items()),
            ("Score-claim info", lambda: b.get_cog("Scores").post_info(g)),
            ("Onboarding panel ('Set up my profile')", lambda: b.get_cog("Onboarding").post_panel(g)),
            ("Study rooms (join-to-create)", lambda: b.get_cog("VoiceRooms").setup_rooms(g)),
            ("Band score calculator", lambda: b.get_cog("Band").post_panel(g)),
            ("Weekly challenge + Student of the Week", lambda: b.get_cog("Weekly").enable(g)),
        ]
        lines = []
        for name, fn in steps:
            try:
                res = await fn()
                lines.append(f"✅ **{name}**" + (f" · {res}" if isinstance(res, str) else "")
                             if res else f"⚠️ **{name}** · channel not found (run `/channelsetup`)")
            except Exception as e:
                log.exception("automate step failed: %s", name)
                lines.append(f"⚠️ **{name}** · {type(e).__name__}: {e}")
        e = discord.Embed(title="⚙️  Automation set up", color=0x57F287, description="\n".join(lines))
        e.add_field(name="Already running by themselves", inline=False,
                    value="XP & rank roles · event logs · moderation & anti-spam · welcome messages · "
                          "class reminders (after you schedule a class with `/class schedule`)\n"
                          "Giveaways `/giveaway start` · polls `/poll` · ideas `/suggest` · partners `/buddy post` · tools `/band`")
        e.set_footer(text="Safe to run again: panels are replaced, not duplicated.")
        await i.followup.send(embed=e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Automate(bot))
