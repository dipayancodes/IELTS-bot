"""Polls (native Discord polls) and member suggestions with voting buttons and staff decisions."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find
from core.perms import MODS, TEACH, has_any

log = logging.getLogger("ielts-bot")
STATUS = {"open": ("💡 Open", 0x5865F2), "approved": ("✅ Approved", 0x57F287), "planned": ("🗓️ Planned", 0xF1C40F),
          "done": ("🎉 Done", 0x2ECC71), "declined": ("❌ Declined", 0xED4245)}


class SuggestModal(discord.ui.Modal, title="Share an idea"):
    idea = discord.ui.TextInput(label="Your suggestion", style=discord.TextStyle.paragraph, min_length=15, max_length=1500,
                                placeholder="What should we add or change, and why would it help learners?")

    async def on_submit(self, i: discord.Interaction) -> None:
        await i.client.get_cog("Community").new_suggestion(i, self.idea.value)


class VoteView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Support", emoji="👍", style=discord.ButtonStyle.success, custom_id="sg:up")
    async def up(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.client.get_cog("Community").vote(i, 1)

    @discord.ui.button(label="Not for me", emoji="👎", style=discord.ButtonStyle.secondary, custom_id="sg:down")
    async def down(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.client.get_cog("Community").vote(i, -1)


class Community(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ---------------- polls ----------------
    @app_commands.command(name="poll", description="Create a poll (2 to 6 options)")
    @app_commands.guild_only()
    @app_commands.describe(question="The question", options="Options separated by a semicolon, e.g. Yes; No; Maybe",
                           hours="How long it runs (1-168)", multiple="Allow more than one answer")
    async def poll(self, i: discord.Interaction, question: app_commands.Range[str, 1, 300], options: str,
                   hours: app_commands.Range[int, 1, 168] = 24, multiple: bool = False) -> None:
        if not (has_any(i.user, MODS | TEACH | {"Events Manager", "Events Host", "Content Creator"})):
            return await i.response.send_message("🔒 Only staff can create polls. Use `/suggest` for ideas!", ephemeral=True)
        opts = [o.strip() for o in options.split(";") if o.strip()]
        if not 2 <= len(opts) <= 6 or any(len(o) > 55 for o in opts):
            return await i.response.send_message("Give 2-6 options separated by `;`, each under 55 characters.", ephemeral=True)
        p = discord.Poll(question=question, duration=timedelta(hours=hours), multiple=multiple)
        for o in opts:
            p.add_answer(text=o)
        ch = find(i.guild, "polls") or i.channel
        try:
            await ch.send(poll=p)
        except discord.HTTPException as e:
            return await i.response.send_message(f"Couldn't post the poll: {e}", ephemeral=True)
        await i.response.send_message(f"✅ Poll posted in {ch.mention}.", ephemeral=True)

    # ---------------- suggestions ----------------
    @app_commands.command(name="suggest", description="Suggest an idea to improve the server")
    @app_commands.guild_only()
    async def suggest(self, i: discord.Interaction) -> None:
        await i.response.send_modal(SuggestModal())

    def embed(self, row, up: int, down: int) -> discord.Embed:
        label, color = STATUS[row["status"]]
        e = discord.Embed(title=f"Suggestion #{row['id']}", description=row["text"], color=color)
        e.add_field(name="From", value=f"<@{row['user_id']}>")
        e.add_field(name="Status", value=label)
        e.add_field(name="Votes", value=f"👍 **{up}**   👎 **{down}**")
        if row["note"]:
            e.add_field(name="Team response", value=row["note"][:1000], inline=False)
        return e

    async def counts(self, sid: int) -> tuple[int, int]:
        rows = await self.bot.db.all("SELECT vote, COUNT(*) c FROM suggestion_votes WHERE suggestion_id=? GROUP BY vote", sid)
        d = {r["vote"]: r["c"] for r in rows}
        return d.get(1, 0), d.get(-1, 0)

    async def new_suggestion(self, i: discord.Interaction, text: str) -> None:
        ch = find(i.guild, "suggestions")
        if not isinstance(ch, discord.TextChannel):
            return await i.response.send_message("The suggestions channel isn't set up yet.", ephemeral=True)
        sid = await self.bot.db.run("INSERT INTO suggestions(guild_id,user_id,text,created) VALUES(?,?,?,?)",
                                    i.guild_id, i.user.id, text, int(time.time()))
        row = await self.bot.db.one("SELECT * FROM suggestions WHERE id=?", sid)
        try:
            msg = await ch.send(embed=self.embed(row, 0, 0), view=VoteView())
        except discord.HTTPException as e:
            await self.bot.db.run("DELETE FROM suggestions WHERE id=?", sid)
            return await i.response.send_message(f"Couldn't post it: {e}", ephemeral=True)
        await self.bot.db.run("UPDATE suggestions SET msg_id=? WHERE id=?", msg.id, sid)
        try:
            await msg.create_thread(name=f"Suggestion {sid} discussion")
        except discord.HTTPException:
            pass
        await i.response.send_message(f"✅ Thanks! Your idea is now **#{sid}** in {ch.mention}.", ephemeral=True)

    async def vote(self, i: discord.Interaction, v: int) -> None:
        row = await self.bot.db.one("SELECT * FROM suggestions WHERE guild_id=? AND msg_id=?", i.guild_id, i.message.id)
        if not row:
            return await i.response.send_message("I can't find that suggestion.", ephemeral=True)
        if row["status"] in ("done", "declined"):
            return await i.response.send_message("Voting is closed for this suggestion.", ephemeral=True)
        if row["user_id"] == i.user.id:
            return await i.response.send_message("You can't vote on your own idea, but others can!", ephemeral=True)
        cur = await self.bot.db.one("SELECT vote FROM suggestion_votes WHERE suggestion_id=? AND user_id=?", row["id"], i.user.id)
        if cur and cur["vote"] == v:
            await self.bot.db.run("DELETE FROM suggestion_votes WHERE suggestion_id=? AND user_id=?", row["id"], i.user.id)
        else:
            await self.bot.db.run("INSERT OR REPLACE INTO suggestion_votes VALUES(?,?,?)", row["id"], i.user.id, v)
        up, down = await self.counts(row["id"])
        await i.response.edit_message(embed=self.embed(row, up, down))

    @app_commands.command(name="suggestion", description="Staff: set the status of a suggestion")
    @app_commands.guild_only()
    @app_commands.choices(status=[app_commands.Choice(name=v[0], value=k) for k, v in STATUS.items()])
    async def decide(self, i: discord.Interaction, number: int, status: app_commands.Choice[str],
                     note: app_commands.Range[str, 0, 900] = "") -> None:
        if not has_any(i.user, MODS | TEACH | {"Events Manager"}):
            return await i.response.send_message("🔒 Staff only.", ephemeral=True)
        row = await self.bot.db.one("SELECT * FROM suggestions WHERE id=? AND guild_id=?", number, i.guild_id)
        if not row:
            return await i.response.send_message("No suggestion with that number.", ephemeral=True)
        await self.bot.db.run("UPDATE suggestions SET status=?, note=? WHERE id=?", status.value, note or None, number)
        row = await self.bot.db.one("SELECT * FROM suggestions WHERE id=?", number)
        ch = find(i.guild, "suggestions")
        try:
            msg = await ch.fetch_message(row["msg_id"])
            up, down = await self.counts(number)
            await msg.edit(embed=self.embed(row, up, down), view=None if status.value in ("done", "declined") else VoteView())
        except (discord.HTTPException, AttributeError):
            pass
        try:
            u = i.guild.get_member(row["user_id"]) or await i.guild.fetch_member(row["user_id"])
            await u.send(f"Your suggestion **#{number}** in **{i.guild.name}** is now: {status.name}" + (f"\n> {note}" if note else ""))
        except (discord.HTTPException, AttributeError):
            pass
        await i.response.send_message(f"✅ Suggestion #{number} marked {status.name}.", ephemeral=True)


def persistent_views() -> list[discord.ui.View]:
    return [VoteView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Community(bot))
