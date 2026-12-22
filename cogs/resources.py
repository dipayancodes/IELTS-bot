"""Searchable resource library: staff add links, everyone searches."""
from __future__ import annotations

import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import post
from core.perms import MODS, TEACH, has_any

OK_URL = re.compile(r"^https?://[^\s]+\.[^\s]+$", re.I)


class Resources(commands.Cog):
    resource = app_commands.Group(name="resource", description="The server's resource library", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @resource.command(name="add", description="Add a resource (teachers and staff)")
    @app_commands.describe(title="Short name", url="Link (http or https)", tags="Words to search by, e.g. writing task2 band7")
    async def add(self, i: discord.Interaction, title: app_commands.Range[str, 2, 100], url: app_commands.Range[str, 8, 300],
                  tags: app_commands.Range[str, 0, 100] = "") -> None:
        if not has_any(i.user, TEACH | MODS):
            return await i.response.send_message("🔒 Teachers and staff only.", ephemeral=True)
        if not OK_URL.match(url):
            return await i.response.send_message("⚠️ That doesn't look like a link. Start with `https://`.", ephemeral=True)
        rid = await self.bot.db.run("INSERT INTO resources(guild_id,title,url,tags,added_by,created) VALUES(?,?,?,?,?,?)",
                                    i.guild_id, title, url, tags.lower(), i.user.id, int(time.time()))
        e = discord.Embed(title=f"📎  {title}", url=url, color=0x14B8A6, description=url)
        if tags:
            e.add_field(name="Tags", value=tags)
        e.set_footer(text=f"Added by {i.user.display_name} · find it with /resource search")
        await post(i.guild, "new-resources", embed=e)
        await i.response.send_message(f"✅ Added as #{rid}.", ephemeral=True)

    @resource.command(name="search", description="Search the library")
    async def search(self, i: discord.Interaction, query: app_commands.Range[str, 2, 60]) -> None:
        q = f"%{query.lower().replace('%', '').replace('_', '')}%"
        rows = await self.bot.db.all("SELECT * FROM resources WHERE guild_id=? AND (lower(title) LIKE ? OR tags LIKE ?) "
                                     "ORDER BY created DESC LIMIT 10", i.guild_id, q, q)
        if not rows:
            return await i.response.send_message("Nothing found. Try one word, like `writing` or `listening`.", ephemeral=True)
        await i.response.send_message("\n".join(f"**#{r['id']}** [{r['title']}]({r['url']})" + (f" · `{r['tags']}`" if r["tags"] else "") for r in rows),
                                      ephemeral=True, suppress_embeds=True)

    @resource.command(name="list", description="Newest resources")
    async def list_cmd(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT * FROM resources WHERE guild_id=? ORDER BY created DESC LIMIT 15", i.guild_id)
        await i.response.send_message("\n".join(f"**#{r['id']}** [{r['title']}]({r['url']})" for r in rows) or "The library is empty so far.",
                                      ephemeral=True, suppress_embeds=True)

    @resource.command(name="remove", description="Remove a resource (staff)")
    async def remove(self, i: discord.Interaction, id: int) -> None:
        if not has_any(i.user, MODS | {"Academic Director", "Head Teacher"}):
            return await i.response.send_message("🔒 Staff only.", ephemeral=True)
        await self.bot.db.run("DELETE FROM resources WHERE id=? AND guild_id=?", id, i.guild_id)
        await i.response.send_message("🗑️ Removed.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Resources(bot))
