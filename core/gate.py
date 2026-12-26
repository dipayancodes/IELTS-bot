"""Who may run which slash command, and where. This is the ONE place to change that.

ADMIN     administrators only
MOD       Administrator, Community Manager, Head / Senior Moderator, Moderator (NOT Trial Moderator, not teachers)
TEACHER   teaching tools: teachers, plus everyone in MOD
EVERYONE  everyday commands. They run in any channel, but the result is always posted in #bot-commands with a ping to
          the member. Where the command was typed, only that member sees a small "click here" message.

A command that isn't listed below is ADMIN only, so a new command is never open to members by accident."""
from __future__ import annotations

import logging

import discord
from discord import app_commands

from core.channels import find
from core.perms import TEACH, has_any

log = logging.getLogger("ielts-bot")
HOME = "bot-commands"

ADMIN, MOD, TEACHER, EVERYONE = "admin", "mod", "teacher", "everyone"
MOD_RANKS = {"Administrator", "Community Manager", "Head Moderator", "Senior Moderator", "Moderator"}

RULES: dict[str, set[str]] = {
    ADMIN: {
        "aistatus", "aitoggle", "applypanel", "automate", "backupnow", "channelsetup", "clearwarnings", "dailynow", "dailyoff",
        "dailysetup", "faqpanel", "fetch", "givexp", "membersguidepanel", "onboardingpanel", "rolesetup", "rolespanel", "roomsetup",
        "rulespanel", "security accountage", "security raidtrigger", "security status", "serverguidepanel", "serverstats counter",
        "ticketpanel", "timetablesetup", "verifypanel", "weeklyoff", "weeklysetup", "welcometest",
    },
    MOD: {
        "listening generate", "listening remove",
        "warn", "warnings", "timeout", "untimeout", "kick", "ban", "unban", "purge", "slowmode", "lockdown", "unlock",
        "userinfo", "note add", "note list", "note delete", "modstats", "whoinvited", "status", "serverstats report",
        "announce", "schedulepost", "schedulecancel", "poll", "suggestion", "sotw", "quizpost", "resource remove",
        "giveaway start", "giveaway end", "giveaway reroll",
    },
    TEACHER: {
        "class schedule", "class cancel", "attendance", "queue", "resource add", "listening add", "listening list",
    },
    EVERYONE: {
        "ping", "ask", "feedback", "speaking", "studyplan", "band", "bandneeded", "rawscore",
        "rank", "leaderboard", "weekxp", "streak", "streaks", "quizstreak", "helpers", "thanks", "invites", "invitetop",
        "profile", "progress add", "progress show", "progress undo", "testdate set", "testdate show", "testdate clear",
        "vocab add", "vocab list", "vocab remove", "vocab quiz", "remind", "reminders", "mydata show", "mydata delete",
        "homework", "scoreclaim", "class list", "myclasses", "giveaway list", "resource list", "resource search", "suggest",
        "buddy post", "buddy match", "buddy remove", "speakingmatch join", "speakingmatch leave", "speakingmatch queue",
        "swap join", "swap leave", "room lock", "room unlock", "room limit", "room rename", "room invite", "room kick", "room transfer",
    },
}
_TIER = {name: tier for tier, names in RULES.items() for name in names}
_DENIED = {
    ADMIN: "🔒 Only administrators can use this command.",
    MOD: "🔒 Only the moderation and administration teams can use this command.",
    TEACHER: "🔒 Only teachers and the moderation team can use this command.",
}


def tier_of(name: str) -> str:
    return _TIER.get(name, ADMIN)


def may_run(member: discord.abc.User, name: str) -> bool:
    tier = tier_of(name)
    if tier == EVERYONE:
        return True
    if not isinstance(member, discord.Member):
        return False
    if member.guild_permissions.administrator:
        return True
    if tier == ADMIN:
        return False
    return has_any(member, MOD_RANKS if tier == MOD else MOD_RANKS | TEACH)


def apply_visibility(tree: app_commands.CommandTree) -> list[str]:
    """Hide staff commands from the slash menu of people who can't use them. Returns commands missing from RULES.
    (Discord can only hide whole commands by permission, so mixed groups and teacher tools stay visible but are still refused.)"""
    unknown = []
    for top in tree.get_commands(type=discord.AppCommandType.chat_input):
        subs = [c for c in top.walk_commands() if isinstance(c, app_commands.Command)] if isinstance(top, app_commands.Group) else [top]
        unknown += [c.qualified_name for c in subs if c.qualified_name not in _TIER]
        tiers = {tier_of(c.qualified_name) for c in subs}
        if tiers == {ADMIN}:
            top.default_permissions = discord.Permissions(administrator=True)
        elif tiers <= {ADMIN, MOD} and top.default_permissions is None:
            top.default_permissions = discord.Permissions(kick_members=True)   # Moderator and up have it, Trial Moderator doesn't
    return unknown


# ------------------------------------------------------------------ sending results to #bot-commands
class _Courier:
    """Posts a command's output in #bot-commands and leaves a private pointer where the command was typed."""

    def __init__(self, interaction: discord.Interaction, home: discord.TextChannel, name: str) -> None:
        self.i, self.home, self.name, self.first = interaction, home, name, None

    def attach(self) -> None:
        """From now on, replies to this interaction go through the courier (discord.py's slots behind i.response / i.followup)."""
        self.i._cs_response = _Response(self.i, self)
        self.i._cs_followup = _Followup(self)

    async def deliver(self, content=None, **kw):
        kw = {k: v for k, v in kw.items() if v is not discord.utils.MISSING and v is not None}
        private = kw.pop("ephemeral", False)
        asked = kw.pop("allowed_mentions", None)
        for k in ("wait", "username", "avatar_url", "thread", "thread_name", "applied_tags"):
            kw.pop(k, None)
        content = None if content is None or content is discord.utils.MISSING else str(content)
        # Only ping the member who ran it, plus people the command itself meant to ping publicly.
        users = list(asked.users) if asked and not private and isinstance(asked.users, (list, tuple)) else []
        try:
            if self.first is None:
                head = f"{self.i.user.mention} used `/{self.name}`"
                pings = discord.AllowedMentions(everyone=False, roles=False, users=[self.i.user, *users])
                if content and len(head) + 1 + len(content) > 2000:
                    self.first = await self.home.send(head, allowed_mentions=pings)
                    msg = await self.home.send(content, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=users), **kw)
                else:
                    msg = self.first = await self.home.send(f"{head}\n{content}" if content else head, allowed_mentions=pings, **kw)
                await self.i.edit_original_response(content=f"✅ Your result is posted in {self.home.mention}. Click here to see it: {self.first.jump_url}")
            else:
                msg = await self.home.send(content, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=users), **kw)
            return msg
        except discord.Forbidden:
            log.warning("I can't post in #%s, so /%s had nowhere to go", HOME, self.name)
            await self.i.edit_original_response(content=f"⚠️ I can't post in {self.home.mention}. Please tell an admin, or run the command there.")


class _Response(discord.InteractionResponse):
    def __init__(self, interaction: discord.Interaction, courier: _Courier) -> None:
        super().__init__(interaction)
        self.courier = courier

    async def defer(self, *, ephemeral: bool = False, thinking: bool = False) -> None:
        await super().defer(ephemeral=True, thinking=True)

    async def send_message(self, content=None, **kw):
        await super().defer(ephemeral=True, thinking=True)
        return await self.courier.deliver(content, **kw)

    async def send_modal(self, modal: discord.ui.Modal):
        """The form opens where the command was typed; what it answers after "Submit" goes to #bot-commands."""
        original, home, name = modal.on_submit, self.courier.home, self.courier.name

        async def on_submit(i: discord.Interaction) -> None:
            _Courier(i, home, name).attach()
            await original(i)

        modal.on_submit = on_submit
        return await super().send_modal(modal)


class _Followup:
    def __init__(self, courier: _Courier) -> None:
        self.courier = courier

    async def send(self, content=None, **kw):
        return await self.courier.deliver(content, **kw)


async def tell(interaction: discord.Interaction, text: str) -> None:
    """A private message to the member, also when their results are being redirected."""
    r = interaction.response
    if isinstance(r, _Response):
        if r.is_done():
            await interaction.edit_original_response(content=text)
        else:
            await discord.InteractionResponse.send_message(r, text, ephemeral=True)
    elif r.is_done():
        await interaction.followup.send(text, ephemeral=True)
    else:
        await r.send_message(text, ephemeral=True)


class GateTree(app_commands.CommandTree):
    """Every slash command passes through here before it runs."""

    async def interaction_check(self, i: discord.Interaction) -> bool:
        cmd = i.command
        if cmd is None:
            return True          # unknown command: discord.py reports it
        name = cmd.qualified_name
        allowed = may_run(i.user, name)
        if i.type is discord.InteractionType.autocomplete:
            return allowed
        if not allowed:
            await tell(i, _DENIED[tier_of(name)])
            return False
        if tier_of(name) != EVERYONE or i.guild is None:
            return True          # staff commands work where the staff need them
        home = find(i.guild, HOME)
        if not isinstance(home, discord.TextChannel):
            return True          # no #bot-commands on this server
        if home.id in (i.channel_id, getattr(i.channel, "parent_id", None)):
            return True
        courier = _Courier(i, home, name)
        courier.attach()
        return True
