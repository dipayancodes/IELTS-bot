"""Homework: students submit with /homework, teachers press Mark, the result is posted and DM'd."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find, post
from core.perms import TEACH, has_any

log = logging.getLogger("ielts-bot")


def valid_band(text: str) -> float | None:
    try:
        v = float(text.strip())
    except ValueError:
        return None
    return v if 0 <= v <= 9 and (v * 2) == int(v * 2) else None


class SubmitModal(discord.ui.Modal, title="Submit homework"):
    task = discord.ui.TextInput(label="Which task?", placeholder="e.g. Writing Task 2: technology essay", max_length=100)
    answer = discord.ui.TextInput(label="Your answer, or a link to your recording", style=discord.TextStyle.paragraph,
                                  max_length=3500)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.client.get_cog("Homework").submit(interaction, self.task.value, self.answer.value)


class MarkModal(discord.ui.Modal, title="Mark this submission"):
    band = discord.ui.TextInput(label="Band score (0-9, halves allowed)", placeholder="6.5", max_length=3)
    feedback = discord.ui.TextInput(label="Feedback for the student", style=discord.TextStyle.paragraph, max_length=1500)

    def __init__(self, hw_id: int) -> None:
        super().__init__()
        self.hw_id = hw_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.client.get_cog("Homework").mark(interaction, self.hw_id, self.band.value, self.feedback.value)


class MarkView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Mark", emoji="📝", style=discord.ButtonStyle.primary, custom_id="ielts:hw:mark")
    async def mark(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not has_any(interaction.user, TEACH):
            return await interaction.response.send_message("🔒 Only teachers and examiners can mark homework.", ephemeral=True)
        row = await interaction.client.db.one("SELECT * FROM homework WHERE msg_id=?", interaction.message.id)
        if row is None:
            return await interaction.response.send_message("⚠️ I can't find this submission in my records.", ephemeral=True)
        if row["status"] == "marked":
            return await interaction.response.send_message("This one has already been marked.", ephemeral=True)
        await interaction.response.send_modal(MarkModal(row["id"]))


class Homework(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="homework", description="Submit homework for a teacher to mark")
    @app_commands.guild_only()
    async def homework(self, i: discord.Interaction) -> None:
        await i.response.send_modal(SubmitModal())

    async def submit(self, i: discord.Interaction, task: str, answer: str) -> None:
        ch = find(i.guild, "homework-submissions")
        if ch is None:
            return await i.response.send_message("⚠️ The homework channel doesn't exist yet. Ask an admin.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        e = discord.Embed(title=f"📝  {task}", description=answer, color=0x6366F1, timestamp=discord.utils.utcnow())
        e.set_author(name=i.user.display_name, icon_url=i.user.display_avatar.url)
        e.add_field(name="Status", value="⏳ Waiting for a teacher")
        try:
            msg = await ch.send(embed=e, view=MarkView())
        except discord.HTTPException as ex:
            return await i.followup.send(f"⚠️ Couldn't post your homework: {ex.text}")
        await self.bot.db.run("INSERT INTO homework(guild_id,user_id,task,msg_id,created) VALUES(?,?,?,?,?)",
                              i.guild.id, i.user.id, task, msg.id, int(time.time()))
        await post(i.guild, "homework-log", embed=discord.Embed(
            title="📥 Homework submitted", color=0x6366F1, description=f"{i.user.mention} · **{task}** → {msg.jump_url}"))
        await i.followup.send(f"✅ Submitted in {ch.mention}. You'll get your result in "
                              f"{(find(i.guild, 'homework-results') or ch).mention} (and by DM).")

    async def mark(self, i: discord.Interaction, hw_id: int, band_text: str, feedback: str) -> None:
        band = valid_band(band_text)
        if band is None:
            return await i.response.send_message("⚠️ Band must be between 0 and 9 in steps of 0.5, e.g. `6.5`.", ephemeral=True)
        row = await self.bot.db.one("SELECT * FROM homework WHERE id=?", hw_id)
        if row is None or row["status"] == "marked":
            return await i.response.send_message("This submission was already marked.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await self.bot.db.run("UPDATE homework SET status='marked', band=?, marker_id=? WHERE id=?",
                              f"{band:g}", i.user.id, hw_id)
        # update the original post
        try:
            msg = await i.channel.fetch_message(row["msg_id"])
            e = msg.embeds[0]
            e.color = 0x57F287
            e.set_field_at(0, name="Status", value=f"✅ Marked by {i.user.display_name} · **Band {band:g}**", inline=True)
            await msg.edit(embed=e, view=None)
        except (discord.HTTPException, IndexError):
            pass
        # result in the results channel + DM
        res = discord.Embed(title="✅  Homework result", color=0x57F287, timestamp=discord.utils.utcnow(),
                            description=f"**{row['task']}**")
        res.add_field(name="Band", value=f"**{band:g}**")
        res.add_field(name="Marked by", value=i.user.mention)
        res.add_field(name="Feedback", value=feedback, inline=False)
        res.set_footer(text="Practice feedback from our teachers. This is not an official IELTS score.")
        await post(i.guild, "homework-results", content=f"<@{row['user_id']}>", embed=res,
                   allowed_mentions=discord.AllowedMentions(users=[discord.Object(row["user_id"])]))
        member = i.guild.get_member(row["user_id"])
        dm = False
        if member:
            try:
                await member.send(embed=res)
                dm = True
            except discord.HTTPException:
                pass
            levels = self.bot.get_cog("Levels")
            if levels:
                await levels.add_xp(member, 30)
        await post(i.guild, "homework-log", embed=discord.Embed(
            title="✅ Homework marked", color=0x57F287,
            description=f"<@{row['user_id']}> · **{row['task']}** · Band **{band:g}** · by {i.user.mention}"))
        await i.followup.send("✅ Marked and sent." + ("" if dm else " (The student has DMs closed, so the result is in the results channel.)"))


def persistent_views() -> list[discord.ui.View]:
    return [MarkView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Homework(bot))
