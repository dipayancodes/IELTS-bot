import io
import json
import re
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

GROUPS = {
    discord.ChannelType.text: "text_channels",
    discord.ChannelType.news: "announcement_channels",
    discord.ChannelType.voice: "voice_channels",
    discord.ChannelType.stage_voice: "stage_channels",
    discord.ChannelType.forum: "forum_channels",
}


def _channel(c: discord.abc.GuildChannel) -> dict:
    return {"id": str(c.id), "name": c.name, "type": c.type.name, "position": c.position,
            "category_id": str(c.category_id) if c.category_id else None}


def build_export(guild: discord.Guild) -> dict:
    # IDs are strings so tools like JavaScript don't round them.
    categories = []
    for cat in sorted(guild.categories, key=lambda c: c.position):
        categories.append({"id": str(cat.id), "name": cat.name, "position": cat.position,
                           "channels": [_channel(c) for c in sorted(cat.channels, key=lambda c: c.position)]})
    loose = [_channel(c) for c in guild.channels
             if c.category_id is None and not isinstance(c, discord.CategoryChannel)]

    by_type: dict[str, list[dict]] = {name: [] for name in GROUPS.values()}
    for c in guild.channels:
        if c.type in GROUPS:
            by_type[GROUPS[c.type]].append({"id": str(c.id), "name": c.name,
                                            "category": c.category.name if c.category else None})

    roles = [{"id": str(r.id), "name": r.name, "position": r.position,
              "color": f"#{r.colour.value:06x}", "hoisted": r.hoist, "managed": r.managed}
             for r in sorted(guild.roles, key=lambda r: -r.position)]

    return {
        "server": {"id": str(guild.id), "name": guild.name},
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": {"categories": len(categories), "roles": len(roles),
                   **{k: len(v) for k, v in by_type.items()}},
        "categories": categories,
        "uncategorized_channels": loose,
        "channels_by_type": by_type,
        "roles": roles,
    }


class Fetch(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="fetch", description="Export every category, channel and role with its ID as JSON (admins only)")
    @app_commands.describe(public="Post the file for everyone in this channel (default: only you can see it)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def fetch(self, interaction: discord.Interaction, public: bool = False) -> None:
        guild = interaction.guild
        await interaction.response.defer(ephemeral=not public, thinking=True)
        data = build_export(guild)
        payload = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", guild.name).strip("-").lower() or "server"
        c = data["counts"]
        await interaction.followup.send(
            content=(f"📦 **{guild.name}** exported: {c['categories']} categories · "
                     f"{c['text_channels'] + c['announcement_channels']} text · {c['voice_channels']} voice · "
                     f"{c['stage_channels']} stage · {c['forum_channels']} forum · {c['roles']} roles"),
            file=discord.File(io.BytesIO(payload), filename=f"{name}-ids.json"),
            ephemeral=not public)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Fetch(bot))
