import logging

import discord
from discord import app_commands
from discord.ext import commands

from core import content as C
from core.channels import make_mention
from core.panelkit import clear_bot_messages, embed_of, post_pages
from core.rolepicks import GROUPS, RolePicker

log = logging.getLogger("ielts-bot")

ROLE_INTRO = C.Page(
    "🎭  Get your roles",
    "Roles personalise your experience: they decide who you meet, which groups you can join and which "
    "pings you receive.\n\n"
    "**How it works**\n"
    "• Open a menu below, tick what fits you, and click away to save\n"
    "• A new choice **replaces** your old one in that menu (single-choice menus)\n"
    "• Menus that allow several choices set your roles to exactly what you tick; tick nothing to clear them\n"
    "• You can change your roles **any time**\n\n"
    "**Why bother?**\n"
    "🎯 **Target band** unlocks your study-group channels\n"
    "📅 **Exam timing** and 🌍 **region** help you find partners\n"
    "🔔 **Notifications** are all opt-in, so you only get the pings you want\n\n"
    "*Ranks (Newcomer → Distinguished Scholar) and recognition roles can't be picked here. You earn them "
    "by taking part.*",
    0x6366F1,
)



class Panels(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _publish(self, interaction: discord.Interaction, key: str, build, channel) -> None:
        guild = interaction.guild
        m = make_mention(guild)
        channel = channel or m.channel(key)
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                f"⚠️ I couldn't find the **{key}** channel. Run `/channelsetup`, or pick one with the "
                "`channel` option.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        pages = build(m)
        await clear_bot_messages(channel, self.bot.user.id)
        try:
            await post_pages(channel, pages, guild.icon.url if guild.icon else None)
        except discord.HTTPException as e:
            return await interaction.followup.send(f"⚠️ Couldn't post in {channel.mention}: {e.text}")
        note = f"✅ Posted **{len(pages)}** message(s) in {channel.mention}."
        if m.missing:
            note += ("\n⚠️ These channels weren't found and appear as plain text: "
                     + ", ".join(sorted(m.missing)))
        await interaction.followup.send(note)

    @app_commands.command(name="rulespanel", description="Post the server rules (admins only)")
    @app_commands.describe(channel="Where to post it (default: the matching channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def rulespanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await self._publish(interaction, "rules", C.rules_pages, channel)

    @app_commands.command(name="serverguidepanel", description="Post the server guide (admins only)")
    @app_commands.describe(channel="Where to post it (default: the matching channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def serverguidepanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await self._publish(interaction, "server-guide", C.server_guide_pages, channel)

    @app_commands.command(name="faqpanel", description="Post the FAQ (admins only)")
    @app_commands.describe(channel="Where to post it (default: the matching channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def faqpanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await self._publish(interaction, "faq", C.faq_pages, channel)

    @app_commands.command(name="membersguidepanel", description="Post the members' guide (admins only)")
    @app_commands.describe(channel="Where to post it (default: the matching channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def membersguidepanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await self._publish(interaction, "member-guide", C.member_guide_pages, channel)

    @app_commands.command(name="rolespanel", description="Post the self-assign roles panel (admins only)")
    @app_commands.describe(channel="Where to post it (default: the get-roles channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def rolespanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        guild = interaction.guild
        m = make_mention(guild)
        channel = channel or m.channel("get-roles")
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "⚠️ I couldn't find the **get-roles** channel. Pick one with the `channel` option.", ephemeral=True)
        have = {r.name for r in guild.roles}
        missing = [n for g in GROUPS for n, *_ in g.options if n not in have]
        if missing:
            return await interaction.response.send_message(
                "⚠️ These roles don't exist yet. Run `/rolesetup` first:\n" + ", ".join(missing), ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        await clear_bot_messages(channel, self.bot.user.id)
        try:
            intro = embed_of(ROLE_INTRO)
            if guild.icon:
                intro.set_thumbnail(url=guild.icon.url)
            await channel.send(embed=intro)
            for g in GROUPS:
                e = discord.Embed(title=f"{g.emoji}  {g.title}", description=g.blurb, color=g.color)
                await channel.send(embed=e, view=RolePicker(g))
        except discord.HTTPException as ex:
            return await interaction.followup.send(f"⚠️ Couldn't post in {channel.mention}: {ex.text}")
        await interaction.followup.send(f"✅ Roles panel posted in {channel.mention}.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Panels(bot))
