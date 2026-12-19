import discord
from discord import app_commands
from discord.ext import commands

from core import layout as L
from core.ui import VerifyView, verification_embed


def _find(guild: discord.Guild, key: str) -> discord.TextChannel | None:
    return next((c for c in guild.text_channels if L.slug(c.name.split(L.SEP, 1)[-1]) == key), None)


class Verify(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="verifypanel", description="Post the verification button panel (admins only)")
    @app_commands.describe(channel="Where to post it (default: the verification channel)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def verifypanel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        guild = interaction.guild
        channel = channel or _find(guild, "verification")
        if channel is None:
            return await interaction.response.send_message(
                "⚠️ I couldn't find a verification channel. Pick one with the `channel` option.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        # Replace any older panel of mine so there's only one button.
        try:
            async for msg in channel.history(limit=30):
                if msg.author.id == self.bot.user.id and msg.components:
                    await msg.delete()
        except discord.HTTPException:
            pass

        rules, roles = _find(guild, "rules"), _find(guild, "get-roles")
        embed = verification_embed(rules.mention if rules else "the rules",
                                   roles.mention if roles else "the roles channel")
        try:
            await channel.send(embed=embed, view=VerifyView())
        except discord.HTTPException as e:
            return await interaction.followup.send(f"⚠️ Couldn't post in {channel.mention}: {e.text}")
        await interaction.followup.send(f"✅ Verification panel posted in {channel.mention}.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Verify(bot))
