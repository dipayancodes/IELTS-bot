import logging

import discord
from discord import app_commands
from discord.ext import commands

from core import content as C
from core.channels import make_mention
from core.panelkit import embed_of

log = logging.getLogger("ielts-bot")


class Welcome(commands.Cog):
    """Greets every new member in the welcome channel."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        m = make_mention(member.guild)
        channel = m.channel("welcome")
        if channel is None:
            return log.warning("No welcome channel found in %s", member.guild.name)
        page = C.welcome_page(m, member.mention, member.guild.member_count)
        embed = embed_of(page)
        embed.set_thumbnail(url=member.display_avatar.url)
        try:
            await channel.send(
                f"Welcome, {member.mention}! 🎉", embed=embed,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False))
        except discord.HTTPException as e:
            log.warning("Couldn't send welcome message: %s", e)

    @app_commands.command(name="welcometest", description="Preview the welcome message (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def welcometest(self, interaction: discord.Interaction) -> None:
        m = make_mention(interaction.guild)
        embed = embed_of(C.welcome_page(m, interaction.user.mention, interaction.guild.member_count))
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        note = ("👀 **Preview** · only you can see this. New members get it automatically in "
                f"{m('welcome')}.")
        await interaction.response.send_message(note, embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Welcome(bot))
