import logging
import os
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from core.rolepicks import role_views
from core.ui import VerifyView

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise SystemExit("Missing DISCORD_TOKEN in .env")

discord.utils.setup_logging(level=logging.INFO)
log = logging.getLogger("ielts-bot")


class Bot(commands.Bot):
    def __init__(self, members: bool = True) -> None:
        intents = discord.Intents.default()
        intents.members = members  # privileged: needed to greet new members
        super().__init__(
            command_prefix=commands.when_mentioned,  # slash commands only
            intents=intents,
            activity=discord.Activity(type=discord.ActivityType.listening, name="/ping"),
        )

    async def setup_hook(self) -> None:
        self.add_view(VerifyView())  # keeps the verification button working after restarts
        for view in role_views():    # ...and the self-role menus
            self.add_view(view)
        # Auto-load every cog in ./cogs
        for file in sorted(Path(__file__).parent.joinpath("cogs").glob("*.py")):
            if not file.name.startswith("_"):
                await self.load_extension(f"cogs.{file.stem}")
                log.info("Loaded cog: %s", file.stem)
        guild_id = os.getenv("GUILD_ID")
        if guild_id:
            # Instant: register commands only in your server (and clear the slower global copies)
            guild = discord.Object(int(guild_id))
            self.tree.copy_global_to(guild=guild)
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d slash command(s) to server %s", len(synced), guild_id)
        else:
            # Global: can take a few minutes to appear
            synced = await self.tree.sync()
            log.info("Synced %d slash command(s) globally", len(synced))
        for cmd in synced:
            log.info("  /%s", cmd.name)

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s)", self.user, self.user.id)


async def on_app_command_error(interaction: discord.Interaction, error: Exception) -> None:
    if isinstance(error, (app_commands.MissingPermissions, app_commands.CheckFailure)):
        msg = "🔒 This command is for server administrators only."
    else:
        log.exception("Command error", exc_info=error)
        msg = "⚠️ Something went wrong running that command."
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


def run(members: bool) -> None:
    bot = Bot(members=members)
    bot.tree.error(on_app_command_error)
    bot.run(TOKEN, log_handler=None)


if __name__ == "__main__":
    try:
        run(members=True)
    except discord.PrivilegedIntentsRequired:
        log.warning("=" * 70)
        log.warning("SERVER MEMBERS INTENT IS OFF, so welcome messages are disabled for now.")
        log.warning("Turn it on: Developer Portal -> your app -> Bot -> Privileged Gateway Intents")
        log.warning("-> enable 'Server Members Intent', save, then restart the bot.")
        log.warning("=" * 70)
        run(members=False)
