from __future__ import annotations

import discord

BLURPLE = 0x5865F2


def bar(done: int, total: int, width: int = 24) -> str:
    filled = width if total == 0 else int(width * done / total)
    return "█" * filled + "░" * (width - filled)


def verification_embed(rules: str = "the rules", roles: str = "the roles channel") -> discord.Embed:
    e = discord.Embed(
        title="✅  Verify to enter the server",
        description=(
            "Welcome to the **International English Language Testing Server**!\n"
            "Press the button below to unlock the whole community: lessons, practice rooms, "
            "mock tests and study groups.\n\n"
            f"**1.** Read {rules}\n"
            "**2.** Click **Verify me**\n"
            f"**3.** Pick your target band and test type in {roles}"
        ),
        color=BLURPLE,
    )
    e.set_footer(text="By verifying you agree to follow the server rules.")
    return e


class VerifyView(discord.ui.View):
    """Persistent button: gives the Member role and removes Unverified."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Verify me", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="ielts:verify")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild, member = interaction.guild, interaction.user
        get = lambda n: discord.utils.get(guild.roles, name=n)  # noqa: E731
        member_role, newcomer, unverified = get("Member"), get("Newcomer"), get("Unverified")
        if member_role is None:
            return await interaction.response.send_message(
                "⚠️ The Member role doesn't exist yet. Ask an administrator to run `/rolesetup`.", ephemeral=True)
        if member_role in member.roles and not (unverified and unverified in member.roles):
            return await interaction.response.send_message("You're already verified ✅", ephemeral=True)
        try:
            add = [r for r in (member_role, newcomer) if r and r not in member.roles]
            if add:
                await member.add_roles(*add, reason="Verification")
            if unverified and unverified in member.roles:
                await member.remove_roles(unverified, reason="Verification")
        except discord.Forbidden:
            return await interaction.response.send_message(
                "⚠️ I can't change your roles. Ask an administrator to move my role above Member, "
                "Newcomer and Unverified.", ephemeral=True)
        interaction.client.dispatch("member_verified", member)  # picked up by the verification log
        await interaction.response.send_message(
            "✅ **You're verified!** Welcome aboard. The whole server is now unlocked.", ephemeral=True)


class Confirm(discord.ui.View):
    """Start / Cancel buttons, usable only by the administrator who ran the command."""

    def __init__(self, owner_id: int, on_start) -> None:
        super().__init__(timeout=180)
        self.owner_id, self.on_start = owner_id, on_start

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ok = interaction.user.id == self.owner_id and interaction.user.guild_permissions.administrator
        if not ok:
            await interaction.response.send_message("Only the administrator who ran this can use it.",
                                                    ephemeral=True)
        return ok

    @discord.ui.button(label="Start setup", emoji="🚀", style=discord.ButtonStyle.success)
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(content="🚀 Starting… progress is posted in this channel.",
                                                embed=None, view=None)
        await self.on_start(interaction)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(content="Cancelled. Nothing was changed.", embed=None, view=None)


class Progress:
    """A single message in the channel that is edited as work advances."""

    def __init__(self, interaction: discord.Interaction, title: str, total: int) -> None:
        self.i, self.title, self.total = interaction, title, total
        self.msg: discord.Message | discord.WebhookMessage | None = None
        self._last = 0.0

    def _embed(self, done: int, current: str) -> discord.Embed:
        pct = 100 if self.total == 0 else int(100 * done / self.total)
        e = discord.Embed(title=self.title, color=BLURPLE,
                          description=f"`{bar(done, self.total)}`  **{pct}%**\n{done}/{self.total}")
        e.add_field(name="Working on", value=f"`{current}`"[:1000], inline=False)
        return e

    async def start(self) -> None:
        embed = self._embed(0, "starting…")
        try:
            self.msg = await self.i.channel.send(embed=embed)
        except discord.HTTPException:
            self.msg = await self.i.followup.send(embed=embed, wait=True)

    async def update(self, done: int, current: str) -> None:
        loop = self.i.client.loop.time()
        if self.msg and loop - self._last >= 4:
            self._last = loop
            try:
                await self.msg.edit(embed=self._embed(done, current))
            except discord.HTTPException:
                pass

    async def finish(self, embed: discord.Embed) -> None:
        try:
            await self.msg.edit(embed=embed)
        except (discord.HTTPException, AttributeError):
            await self.i.followup.send(embed=embed)
