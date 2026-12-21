"""Support tickets as private threads inside the help-desk channel (no extra channels used)."""
from __future__ import annotations

import io
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find, post
from core.panelkit import clear_bot_messages
from core.perms import SUPPORT, has_any, role

log = logging.getLogger("ielts-bot")


def is_staff(member) -> bool:
    return isinstance(member, discord.Member) and (member.guild_permissions.manage_threads or has_any(member, SUPPORT))


class TicketModal(discord.ui.Modal, title="Open a ticket"):
    subject = discord.ui.TextInput(label="Subject", placeholder="e.g. Can't see the Speaking rooms", max_length=80)
    details = discord.ui.TextInput(label="What do you need help with?", style=discord.TextStyle.paragraph,
                                   max_length=1500)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        cog: Tickets = interaction.client.get_cog("Tickets")
        await cog.create(interaction, self.subject.value, self.details.value)


class PanelView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Open a ticket", emoji="🎫", style=discord.ButtonStyle.primary, custom_id="ielts:ticket:open")
    async def open(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketModal())


class ControlView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim", emoji="🙋", style=discord.ButtonStyle.secondary, custom_id="ielts:ticket:claim")
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not is_staff(interaction.user):
            return await interaction.response.send_message("Only the support team can claim tickets.", ephemeral=True)
        db = interaction.client.db
        await db.run("UPDATE tickets SET claimed_by=? WHERE thread_id=?", interaction.user.id, interaction.channel.id)
        await interaction.response.send_message(f"🙋 {interaction.user.mention} is handling this ticket.",
                                                allowed_mentions=discord.AllowedMentions.none())

    @discord.ui.button(label="Close ticket", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="ielts:ticket:close")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: Tickets = interaction.client.get_cog("Tickets")
        await cog.close(interaction)


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def post_panel(self, guild: discord.Guild, channel: discord.TextChannel | None = None):
        channel = channel or find(guild, "help-desk")
        if not isinstance(channel, discord.TextChannel):
            return None
        await clear_bot_messages(channel, self.bot.user.id)
        e = discord.Embed(
            title="🎫  Need help? Open a ticket",
            description=("Press the button and tell us what's going on. A **private thread** opens just for you "
                         "and our support team.\n\n"
                         "**Good for:** account or role problems, reporting a member privately, premium questions, "
                         "partnerships, anything you'd rather not post publicly.\n"
                         "**Not for:** IELTS study questions. Ask those in the help forums so everyone learns.\n\n"
                         "One open ticket per person. We usually reply within a day."),
            color=0x5865F2)
        return await channel.send(embed=e, view=PanelView())

    async def create(self, i: discord.Interaction, subject: str, details: str) -> None:
        guild, user, db = i.guild, i.user, self.bot.db
        row = await db.one("SELECT * FROM tickets WHERE guild_id=? AND user_id=? AND status='open'", guild.id, user.id)
        if row:
            th = guild.get_thread(row["thread_id"] or 0)
            if th and not th.archived:
                return await i.response.send_message(f"You already have an open ticket: {th.mention}", ephemeral=True)
            await db.run("UPDATE tickets SET status='closed', closed=? WHERE id=?", int(time.time()), row["id"])
        parent = i.channel if isinstance(i.channel, discord.TextChannel) else find(guild, "help-desk")
        await i.response.defer(ephemeral=True)
        tid = await db.run("INSERT INTO tickets(guild_id,user_id,subject,created) VALUES(?,?,?,?)",
                           guild.id, user.id, subject, int(time.time()))
        try:
            thread = await parent.create_thread(name=f"ticket-{tid:04d}-{user.name}"[:100],
                                                type=discord.ChannelType.private_thread, invitable=False,
                                                auto_archive_duration=10080, reason=f"Ticket by {user}")
            await thread.add_user(user)
        except discord.HTTPException as e:
            await db.run("DELETE FROM tickets WHERE id=?", tid)
            return await i.followup.send(f"⚠️ I couldn't create the ticket ({e.text}). "
                                         "I need **Create Private Threads** in this channel.", ephemeral=True)
        await db.run("UPDATE tickets SET thread_id=? WHERE id=?", thread.id, tid)
        roles = [r for r in (role(guild, "Support Team"), role(guild, "Moderator")) if r]
        e = discord.Embed(title=f"🎫  Ticket #{tid:04d} · {subject}", description=details, color=0x5865F2)
        e.add_field(name="Opened by", value=user.mention)
        e.set_footer(text="A staff member will be with you shortly. Use the buttons below to claim or close.")
        await thread.send(content=f"{user.mention} " + " ".join(r.mention for r in roles), embed=e, view=ControlView(),
                          allowed_mentions=discord.AllowedMentions(users=[user], roles=roles))
        for key in ("open-tickets", "ticket-log"):
            await post(guild, key, embed=discord.Embed(
                title="🎫 Ticket opened", color=0x57F287,
                description=f"**#{tid:04d}** · {subject}\nBy {user.mention} → {thread.mention}"))
        await i.followup.send(f"✅ Your ticket is ready: {thread.mention}", ephemeral=True)

    async def close(self, i: discord.Interaction) -> None:
        db, th = self.bot.db, i.channel
        row = await db.one("SELECT * FROM tickets WHERE thread_id=?", th.id)
        if row is None or row["status"] != "open":
            return await i.response.send_message("This ticket is already closed.", ephemeral=True)
        if not (is_staff(i.user) or i.user.id == row["user_id"]):
            return await i.response.send_message("Only the ticket owner or support team can close it.", ephemeral=True)
        await i.response.send_message("🔒 Closing this ticket and saving a transcript…")
        lines = [f"Transcript · ticket #{row['id']:04d} · {row['subject']}"]
        if not self.bot.intents.message_content:
            lines.append("(Message Content intent is off: only bot messages show their text.)")
        try:
            async for m in th.history(limit=500, oldest_first=True):
                body = m.content or ("[embed] " + (m.embeds[0].title or "") if m.embeds else "")
                files = " ".join(a.url for a in m.attachments)
                lines.append(f"[{m.created_at:%Y-%m-%d %H:%M}] {m.author}: {body} {files}".rstrip())
        except discord.HTTPException:
            pass
        now = int(time.time())
        await db.run("UPDATE tickets SET status='closed', closed=?, closed_by=? WHERE id=?", now, i.user.id, row["id"])
        ch = find(i.guild, "ticket-transcripts")
        if ch:
            f = discord.File(io.BytesIO("\n".join(lines).encode()), filename=f"ticket-{row['id']:04d}.txt")
            try:
                await ch.send(f"Ticket **#{row['id']:04d}** · {row['subject']} · closed by {i.user.mention}", file=f,
                              allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass
        mins = max(1, (now - row["created"]) // 60)
        for key in ("closed-tickets", "ticket-log"):
            await post(i.guild, key, embed=discord.Embed(
                title="🔒 Ticket closed", color=0xEF4444,
                description=f"**#{row['id']:04d}** · {row['subject']}\nOwner <@{row['user_id']}> · closed by "
                            f"{i.user.mention} · open for {mins} min"))
        try:
            await th.edit(archived=True, locked=True)
        except discord.HTTPException:
            pass

    @app_commands.command(name="ticketpanel", description="Post the 'Open a ticket' panel (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def ticketpanel(self, i: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        await i.response.defer(ephemeral=True)
        msg = await self.post_panel(i.guild, channel)
        await i.followup.send(f"✅ Ticket panel posted in {msg.channel.mention}." if msg
                              else "⚠️ I couldn't find the help-desk channel. Pick one with the `channel` option.")


def persistent_views() -> list[discord.ui.View]:
    return [PanelView(), ControlView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tickets(bot))
