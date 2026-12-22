"""Keeping the bot healthy: daily database backups, /status, and error alerts to the staff channel."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
import traceback
from datetime import datetime
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import config
from core.ai import enabled as ai_enabled
from core.channels import post
from core.db import PATH
from core.perms import MODS, has_any

log = logging.getLogger("ielts-bot")
BACKUPS = PATH.parent / "backups"
KEEP = 14


def backup_now(src: Path = PATH, folder: Path = BACKUPS, keep: int = KEEP) -> Path:
    """Consistent copy of the live SQLite file (safe while the bot is running)."""
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"bot-{datetime.now(config.TZ).strftime('%Y%m%d-%H%M')}.db"
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dest))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    for old in sorted(folder.glob("bot-*.db"))[:-keep]:
        old.unlink(missing_ok=True)
    return dest


def newest(folder: Path = BACKUPS) -> Path | None:
    files = sorted(folder.glob("bot-*.db")) if folder.exists() else []
    return files[-1] if files else None


class Ops(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.started = time.time()
        self.last_alert = 0.0
        self.loop_backup.start()

    async def cog_unload(self) -> None:
        self.loop_backup.cancel()

    # ---------------- backups ----------------
    async def run_backup(self) -> Path:
        return await asyncio.to_thread(backup_now)

    @tasks.loop(hours=1)
    async def loop_backup(self) -> None:
        last = newest()
        if last is None or time.time() - last.stat().st_mtime > 24 * 3600:
            try:
                p = await self.run_backup()
                log.info("Database backup saved: %s", p.name)
            except Exception as e:
                log.exception("backup failed")
                await self.send_alert(None, "Backup failed", f"{type(e).__name__}: {e}")

    @loop_backup.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="backupnow", description="Make a database backup now and send it to you (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def backupnow(self, i: discord.Interaction) -> None:
        await i.response.defer(ephemeral=True)
        p = await self.run_backup()
        size = p.stat().st_size
        note = (f"✅ Backup saved in `data/backups/{p.name}` ({size / 1024:.0f} KB). The last {KEEP} are kept.\n"
                "-# The file holds member data. Keep it private.")
        if size < 8 * 1024 * 1024:
            await i.followup.send(note, file=discord.File(p), ephemeral=True)
        else:
            await i.followup.send(note + "\nIt's too large to attach, so copy it from the folder.", ephemeral=True)

    # ---------------- alerts ----------------
    async def send_alert(self, guild: discord.Guild | None, title: str, text: str) -> None:
        if time.time() - self.last_alert < 30:
            return
        self.last_alert = time.time()
        e = discord.Embed(title=f"⚠️ {title}", description=f"```\n{text[:1500]}\n```", color=0xF59E0B,
                          timestamp=discord.utils.utcnow())
        for g in ([guild] if guild else self.bot.guilds):
            await post(g, "mod-chat", embed=e)

    @commands.Cog.listener()
    async def on_bot_error(self, guild: discord.Guild | None, where: str, error: BaseException) -> None:
        tb = "".join(traceback.format_exception_only(type(error), error)).strip()
        await self.send_alert(guild, f"Error in {where}", tb)

    # ---------------- status ----------------
    @app_commands.command(name="status", description="Bot health: uptime, latency, database, background tasks")
    @app_commands.guild_only()
    async def status(self, i: discord.Interaction) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Moderators only.", ephemeral=True)
        up = int(time.time() - self.started)
        d, rem = divmod(up, 86400)
        h, rem = divmod(rem, 3600)
        loops = []
        for name, cog in self.bot.cogs.items():
            for attr in dir(cog):
                if attr.startswith("_"):
                    continue
                obj = getattr(cog, attr, None)
                if isinstance(obj, tasks.Loop):
                    loops.append(f"{'🟢' if obj.is_running() else '🔴'} {name}.{attr}")
        last = newest()
        e = discord.Embed(title="🩺  Bot status", color=0x57F287, timestamp=discord.utils.utcnow())
        e.add_field(name="Uptime", value=f"{d}d {h}h {rem // 60}m")
        e.add_field(name="Latency", value=f"{self.bot.latency * 1000:.0f} ms")
        e.add_field(name="Members", value=f"{i.guild.member_count:,}")
        e.add_field(name="Database", value=f"{PATH.stat().st_size / 1024:.0f} KB" if PATH.exists() else "–")
        e.add_field(name="Last backup", value=f"<t:{int(last.stat().st_mtime)}:R>" if last else "none yet")
        e.add_field(name="AI", value="on" if ai_enabled() else "no key")
        e.add_field(name="Intents", value=f"members {'✅' if self.bot.intents.members else '❌'} · message content {'✅' if self.bot.intents.message_content else '❌'}", inline=False)
        e.add_field(name="Background tasks", value="\n".join(loops[:25]) or "none", inline=False)
        await i.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Ops(bot))
