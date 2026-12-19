import time

import discord
from discord import app_commands
from discord.ext import commands


class Ping(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description="Check the bot's latency")
    async def ping(self, interaction: discord.Interaction) -> None:
        start = time.perf_counter()
        await interaction.response.send_message("🏓 Pinging…")
        round_trip = round((time.perf_counter() - start) * 1000)
        api = round(self.bot.latency * 1000)

        embed = discord.Embed(title="🏓 Pong!", color=0x5865F2, timestamp=discord.utils.utcnow())
        embed.add_field(name="Round-trip", value=f"`{round_trip}ms`", inline=True)
        embed.add_field(name="API latency", value=f"`{api}ms`", inline=True)
        await interaction.edit_original_response(content=None, embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Ping(bot))
