"""Staff applications: Apply button -> form -> review in staff-hiring -> Accept/Decline gives the role."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find, post
from core.panelkit import clear_bot_messages
from core.perms import HIRING, has_any

log = logging.getLogger("ielts-bot")

S, P = discord.TextStyle.short, discord.TextStyle.paragraph
POSITIONS = {
    "teacher": dict(
        label="Teacher", channel="teacher-applications", role="Trainee Instructor", extra=("Teaching Staff", "Staff"),
        color=0x22C55E, blurb="Teach live classes, mark homework and run speaking sessions. You'll start as a "
                              "**Trainee Instructor**.",
        questions=[("IELTS band (overall + each skill) and test date", S, 100),
                   ("Teaching or tutoring experience", P, 700),
                   ("Which skills can you teach? (L / R / W / S)", S, 100),
                   ("Hours per week and your time zone", S, 100),
                   ("Why do you want to teach here?", P, 700)]),
    "helper": dict(
        label="Helper", channel="helper-applications", role="Trial Helper", extra=("Staff",), color=0xFACC15,
        blurb="Answer questions, welcome newcomers and keep study channels friendly. You'll start as a **Trial Helper**.",
        questions=[("Your IELTS band or English level", S, 100),
                   ("Why do you want to help?", P, 700),
                   ("Hours per week and your time zone", S, 100),
                   ("A member is stuck on Task 2 and discouraged. What do you say?", P, 700)]),
    "moderator": dict(
        label="Moderator", channel="moderator-applications", role="Trial Moderator", extra=("Staff", "Moderation Team"),
        color=0x3B82F6, blurb="Keep the community safe and welcoming. **18+ only.** You'll start as a "
                              "**Trial Moderator**.",
        questions=[("Are you 18 or older? (yes / no)", S, 10),
                   ("Previous moderation experience", P, 600),
                   ("Hours per week and your time zone", S, 100),
                   ("Two members are arguing angrily in general chat. What do you do?", P, 700),
                   ("Why should we choose you?", P, 600)]),
    "content": dict(
        label="Content creator", channel="content-creator-applications", role="Content Creator",
        extra=("Staff", "Content Team"), color=0xA78BFA,
        blurb="Create lessons, infographics, videos or study guides for members.",
        questions=[("What would you create?", P, 600), ("Link to samples or portfolio", S, 200),
                   ("Hours per week and your time zone", S, 100), ("Why do you want to join?", P, 600)]),
    "designer": dict(
        label="Designer", channel="designer-applications", role="Graphic Designer", extra=("Staff", "Content Team"),
        color=0xC084FC, blurb="Design banners, posters, emojis and graphics for the server and its events.",
        questions=[("Tools you use", S, 100), ("Portfolio link", S, 200),
                   ("Your experience", P, 600), ("Hours per week and your time zone", S, 100)]),
}


class ApplyModal(discord.ui.Modal):
    def __init__(self, key: str) -> None:
        info = POSITIONS[key]
        super().__init__(title=f"Apply: {info['label']}"[:45])
        self.key = key
        self._qs = []
        for label, style, mx in info["questions"]:
            t = discord.ui.TextInput(label=label[:45], placeholder=label if len(label) > 45 else None, style=style,
                                     max_length=mx, required=True)
            self.add_item(t)
            self._qs.append((label, t))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.client.get_cog("Applications").submit(
            interaction, self.key, [(q, t.value) for q, t in self._qs])


class ApplyView(discord.ui.View):
    def __init__(self, key: str) -> None:
        super().__init__(timeout=None)
        b = discord.ui.Button(label=f"Apply as {POSITIONS[key]['label'].lower()}", emoji="📝",
                              style=discord.ButtonStyle.primary, custom_id=f"ielts:apply:{key}")

        async def cb(interaction: discord.Interaction) -> None:
            await interaction.response.send_modal(ApplyModal(key))
        b.callback = cb
        self.add_item(b)


class DeclineModal(discord.ui.Modal, title="Decline application"):
    reason = discord.ui.TextInput(label="Message to the applicant (optional)", style=P, required=False, max_length=400)

    def __init__(self, app_id: int) -> None:
        super().__init__()
        self.app_id = app_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.client.get_cog("Applications").decide(interaction, self.app_id, False, self.reason.value)


class DecideView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def _row(self, i: discord.Interaction):
        if not has_any(i.user, HIRING):
            await i.response.send_message("🔒 Only senior staff can decide applications.", ephemeral=True)
            return None
        row = await i.client.db.one("SELECT * FROM applications WHERE msg_id=?", i.message.id)
        if row is None or row["status"] != "pending":
            await i.response.send_message("This application was already decided.", ephemeral=True)
            return None
        return row

    @discord.ui.button(label="Accept", emoji="✅", style=discord.ButtonStyle.success, custom_id="ielts:app:accept")
    async def accept(self, i: discord.Interaction, button: discord.ui.Button) -> None:
        if row := await self._row(i):
            await i.client.get_cog("Applications").decide(i, row["id"], True, "")

    @discord.ui.button(label="Decline", emoji="❌", style=discord.ButtonStyle.danger, custom_id="ielts:app:decline")
    async def decline(self, i: discord.Interaction, button: discord.ui.Button) -> None:
        if row := await self._row(i):
            await i.response.send_modal(DeclineModal(row["id"]))


class Applications(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def post_panel(self, guild: discord.Guild, key: str, channel: discord.TextChannel | None = None):
        info = POSITIONS[key]
        channel = channel or find(guild, info["channel"])
        if not isinstance(channel, discord.TextChannel):
            return None
        await clear_bot_messages(channel, self.bot.user.id)
        e = discord.Embed(
            title=f"📝  Apply: {info['label']}", color=info["color"],
            description=f"{info['blurb']}\n\n**How it works**\n1. Press the button and fill in the form\n"
                        "2. Our team reviews it (usually within a few days)\n3. You'll get a DM with the result\n\n"
                        "Be honest and specific. One pending application per position.")
        return await channel.send(embed=e, view=ApplyView(key))

    async def submit(self, i: discord.Interaction, key: str, answers: list[tuple[str, str]]) -> None:
        info, db = POSITIONS[key], self.bot.db
        if await db.one("SELECT 1 FROM applications WHERE guild_id=? AND user_id=? AND position=? AND status='pending'",
                        i.guild.id, i.user.id, key):
            return await i.response.send_message("You already have a pending application for this position. 🙂", ephemeral=True)
        review = find(i.guild, "staff-hiring")
        if review is None:
            return await i.response.send_message("⚠️ The review channel doesn't exist yet. Ask an admin.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        e = discord.Embed(title=f"📝  {info['label']} application", color=info["color"], timestamp=discord.utils.utcnow(),
                          description=f"**Applicant:** {i.user.mention} (`{i.user.id}`)\n"
                                      f"**Account created:** <t:{int(i.user.created_at.timestamp())}:R>\n"
                                      + (f"**Joined server:** <t:{int(i.user.joined_at.timestamp())}:R>" if i.user.joined_at else ""))
        for q, a in answers:
            e.add_field(name=q[:250], value=a[:1000] or "—", inline=False)
        try:
            msg = await review.send(embed=e, view=DecideView())
        except discord.HTTPException as ex:
            return await i.followup.send(f"⚠️ Couldn't submit: {ex.text}")
        await db.run("INSERT INTO applications(guild_id,user_id,position,msg_id,created) VALUES(?,?,?,?,?)",
                     i.guild.id, i.user.id, key, msg.id, int(time.time()))
        await i.followup.send("✅ Application sent! We'll DM you with the result.")

    async def decide(self, i: discord.Interaction, app_id: int, accept: bool, note: str) -> None:
        db = self.bot.db
        row = await db.one("SELECT * FROM applications WHERE id=?", app_id)
        if row is None or row["status"] != "pending":
            return await i.response.send_message("Already decided.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        info = POSITIONS[row["position"]]
        await db.run("UPDATE applications SET status=?, decided_by=? WHERE id=?",
                     "accepted" if accept else "declined", i.user.id, app_id)
        member = i.guild.get_member(row["user_id"])
        granted = ""
        if accept and member:
            names = (info["role"], *info["extra"])
            roles = [r for r in (discord.utils.get(i.guild.roles, name=n) for n in names) if r]
            try:
                await member.add_roles(*roles, reason=f"Application accepted by {i.user}")
                granted = ", ".join(r.name for r in roles)
            except discord.HTTPException:
                granted = "⚠️ couldn't add roles (check my role position)"
        elif accept:
            granted = "⚠️ the applicant has left the server"
        # edit the review message
        try:
            msg = await i.channel.fetch_message(row["msg_id"])
            e = msg.embeds[0]
            e.color = 0x57F287 if accept else 0xEF4444
            e.set_footer(text=f"{'Accepted' if accept else 'Declined'} by {i.user.display_name}"
                              + (f" · roles: {granted}" if granted else ""))
            await msg.edit(embed=e, view=None)
        except (discord.HTTPException, IndexError):
            pass
        # tell the applicant
        user = member or self.bot.get_user(row["user_id"])
        if user:
            body = (f"🎉 Congratulations! Your **{info['label']}** application at **{i.guild.name}** was accepted. "
                    f"You've been given the **{info['role']}** role. A senior team member will be in touch with next steps."
                    if accept else
                    f"Thank you for applying for **{info['label']}** at **{i.guild.name}**. We can't offer you the role right "
                    f"now" + (f":\n> {note}" if note else ".") + "\nYou're welcome to apply again later.")
            try:
                await user.send(body)
            except discord.HTTPException:
                pass
        await i.followup.send(f"{'✅ Accepted' if accept else '❌ Declined'}." + (f" Roles: {granted}" if granted else ""))

    @app_commands.command(name="applypanel", description="Post an application panel (admins only)")
    @app_commands.choices(position=[app_commands.Choice(name=v["label"], value=k) for k, v in POSITIONS.items()])
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def applypanel(self, i: discord.Interaction, position: app_commands.Choice[str],
                         channel: discord.TextChannel | None = None) -> None:
        await i.response.defer(ephemeral=True)
        msg = await self.post_panel(i.guild, position.value, channel)
        await i.followup.send(f"✅ Posted in {msg.channel.mention}." if msg else "⚠️ Channel not found. Pick one with `channel`.")


def persistent_views() -> list[discord.ui.View]:
    return [*(ApplyView(k) for k in POSITIONS), DecideView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Applications(bot))
