import logging
import os
import sys
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

from core.config import MESSAGE_CONTENT  # noqa: E402  (after load_dotenv)
from core.db import DB  # noqa: E402
from core.gate import GateTree, apply_visibility, tell  # noqa: E402
from core.rolepicks import role_views  # noqa: E402
from core.ui import VerifyView  # noqa: E402

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise SystemExit("Missing DISCORD_TOKEN in .env")

discord.utils.setup_logging(level=logging.INFO)
log = logging.getLogger("ielts-bot")


class Bot(commands.Bot):
    def __init__(self, members: bool = True, content: bool = False) -> None:
        intents = discord.Intents.default()
        intents.members = members          # privileged: welcome messages, member logs
        intents.message_content = content  # privileged + optional: invite filter, edit/delete text, transcripts
        super().__init__(
            command_prefix=commands.when_mentioned,  # slash commands only
            intents=intents,
            tree_cls=GateTree,             # who may use which command, and where (core/gate.py)
            activity=discord.Activity(type=discord.ActivityType.listening, name="/rank · /homework"),
        )
        self.db = DB()
        self.recent_mod: dict = {}     # lets the event logs skip actions the bot just logged itself
        self.quiet_logs = False        # set while /channelsetup and /rolesetup run

    async def setup_hook(self) -> None:
        await self.db.connect()
        self.add_view(VerifyView())  # keeps buttons and menus working after restarts
        for view in role_views():
            self.add_view(view)
        # Auto-load every cog in ./cogs, and register each cog's persistent buttons
        for file in sorted(Path(__file__).parent.joinpath("cogs").glob("*.py")):
            if file.name.startswith("_"):
                continue
            await self.load_extension(f"cogs.{file.stem}")
            log.info("Loaded cog: %s", file.stem)
            hook = getattr(sys.modules.get(f"cogs.{file.stem}"), "persistent_views", None)
            for view in (hook() if hook else []):
                self.add_view(view)
        for name in apply_visibility(self.tree):
            log.warning("/%s is not listed in core/gate.py, so only administrators can use it", name)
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
            synced = await self.tree.sync()  # global: can take a few minutes to appear
            log.info("Synced %d slash command(s) globally", len(synced))
        log.info("Commands: %s", " ".join("/" + c.name for c in synced))

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s) · members intent: %s · message-content intent: %s",
                 self.user, self.user.id, self.intents.members, self.intents.message_content)

    async def on_error(self, event_method: str, *args, **kwargs) -> None:
        log.exception("Error in event %s", event_method)
        err = sys.exc_info()[1]
        if err is not None:
            self.dispatch("bot_error", None, f"event {event_method}", err)

    async def close(self) -> None:
        await self.db.close()
        await super().close()


async def on_app_command_error(interaction: discord.Interaction, error: Exception) -> None:
    if isinstance(error, (app_commands.MissingPermissions, app_commands.CheckFailure)):
        msg = "🔒 You don't have permission to use this command."
    else:
        log.exception("Command error", exc_info=error)
        cmd = interaction.command.qualified_name if interaction.command else "unknown"
        interaction.client.dispatch("bot_error", interaction.guild, f"/{cmd}", getattr(error, "original", error))
        msg = "⚠️ Something went wrong running that command."
    try:
        await tell(interaction, msg)
    except discord.HTTPException:
        pass


def run(members: bool, content: bool) -> None:
    bot = Bot(members=members, content=content)
    bot.tree.error(on_app_command_error)
    bot.run(TOKEN, log_handler=None)


if __name__ == "__main__":
    # Try everything you asked for; if Discord says a privileged intent is still switched off,
    # keep going without it (and say how to fix it) instead of crashing.
    tries = [(True, MESSAGE_CONTENT)] + ([(True, False)] if MESSAGE_CONTENT else []) + [(False, False)]
    for members, content in tries:
        try:
            run(members, content)
            break
        except discord.PrivilegedIntentsRequired:
            what = "MESSAGE CONTENT INTENT" if content else "SERVER MEMBERS INTENT"
            log.warning("=" * 72)
            log.warning("%s IS OFF in the Developer Portal; starting without it.", what)
            log.warning("Fix: Developer Portal -> your app -> Bot -> Privileged Gateway Intents -> enable it, restart.")
            log.warning("(Without Members: no welcome messages or member logs. Without Message Content: no invite filter / message text in logs.)")
            log.warning("=" * 72)
