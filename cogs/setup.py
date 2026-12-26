import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands

from core import access as A
from core import layout as L
from core import roles as R
from core.ui import BLURPLE, Confirm, Progress, VerifyView, verification_embed

from core.pings import PING_ROLES

log = logging.getLogger("ielts-bot.setup")
REASON = "IELTS server setup"
CHANNEL_LIMIT = 500


def _summary(title: str, stats: list[tuple[str, str]], failures: list[str], colour: int) -> discord.Embed:
    e = discord.Embed(title=title, color=colour)
    for name, value in stats:
        e.add_field(name=name, value=value, inline=True)
    if failures:
        shown = "\n".join(failures[:10]) + (f"\n…and {len(failures) - 10} more" if len(failures) > 10 else "")
        e.add_field(name=f"⚠️ {len(failures)} problem(s)", value=f"```{shown[:950]}```", inline=False)
    return e


class Setup(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.running: set[int] = set()

    # ───────────────────────── helpers ─────────────────────────
    def _precheck(self, guild: discord.Guild, *needs: str) -> str | None:
        if guild.id in self.running:
            return "A setup is already running in this server."
        missing = [n for n in needs if not getattr(guild.me.guild_permissions, n)]
        if missing:
            return ("I'm missing permissions: " + ", ".join(f"`{m}`" for m in missing) +
                    ".\nInvite me with **Administrator** for setup (you can remove it afterwards).")
        return None

    # ───────────────────────── /rolesetup ─────────────────────────
    @app_commands.command(name="rolesetup", description="Create every server role with strict permissions (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def rolesetup(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if problem := self._precheck(guild, "manage_roles"):
            return await interaction.response.send_message(f"⚠️ {problem}", ephemeral=True)

        specs = R.all_specs()
        have = {r.name for r in guild.roles}
        new = sum(s.name not in have for s in specs)
        embed = discord.Embed(
            title="🎭  Role setup", color=BLURPLE,
            description=(f"This will create or update **{len(specs)} roles** in the order of your overview.\n\n"
                         f"• New roles: **{new}**\n• Existing roles to refresh: **{len(specs) - new}**\n"
                         f"• Section dividers: **{'on' if R.DIVIDERS else 'off'}**\n\n"
                         "Permissions are strict: nobody gets more than their role needs, and `@everyone` "
                         "is stripped of all permissions (members get their access from **Member**).\n\n"
                         "Make sure my role is placed **at the top** of the role list first."))
        await interaction.response.send_message(embed=embed, ephemeral=True,
                                                view=Confirm(interaction.user.id, self._run_roles))

    async def _run_roles(self, interaction: discord.Interaction) -> None:
        self.bot.quiet_logs = True  # keep the event logs from flooding while we build
        try:
            await self._run_roles_inner(interaction)
        finally:
            self.bot.quiet_logs = False

    async def _run_roles_inner(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        self.running.add(guild.id)
        specs = R.all_specs()
        progress = Progress(interaction, "🎭  Creating roles", len(specs))
        failures: list[str] = []
        created = updated = 0
        objs: dict[str, discord.Role] = {}
        try:
            await progress.start()
            try:
                await guild.default_role.edit(permissions=discord.Permissions.none(), reason=REASON)
            except discord.HTTPException as e:
                failures.append(f"@everyone: {e.text}")
            existing = {r.name: r for r in guild.roles}
            for i, spec in enumerate(specs, 1):
                kw = dict(permissions=spec.permissions, colour=discord.Colour(spec.color),
                          hoist=spec.hoist, mentionable=spec.name in PING_ROLES, reason=REASON)
                try:
                    if role := existing.get(spec.name):
                        await role.edit(**kw)
                        updated += 1
                    else:
                        role = await guild.create_role(name=spec.name, **kw)
                        created += 1
                    objs[spec.name] = role
                except discord.HTTPException as e:
                    failures.append(f"{spec.name}: {e.text}")
                await progress.update(i, spec.name)

            ordered = await self._reorder(guild, specs, objs)
            if not ordered:
                failures.append("Couldn't fully order roles. Move my role to the top, then run /rolesetup again.")
        finally:
            self.running.discard(guild.id)
        await progress.finish(_summary(
            "✅  Roles ready" if not failures else "⚠️  Roles done with problems",
            [("Created", str(created)), ("Updated", str(updated)), ("Failed", str(len(failures)))],
            failures, 0x57F287 if not failures else 0xFEE75C))

    async def _reorder(self, guild: discord.Guild, specs: list[R.RoleSpec], objs: dict[str, discord.Role]) -> bool:
        await asyncio.sleep(2)  # let the gateway cache catch up with the new roles
        pos = guild.me.top_role.position - 1
        mapping: dict[discord.Role, int] = {}
        for spec in specs:  # first spec ends up highest
            role = objs.get(spec.name)
            if role is None:
                continue
            if pos < 1:
                return False
            mapping[role] = pos
            pos -= 1
        try:
            await guild.edit_role_positions(mapping, reason=REASON)
            return True
        except discord.HTTPException as e:
            log.warning("Reordering failed: %s", e)
            return False

    # ───────────────────────── /channelsetup ─────────────────────────
    @app_commands.command(name="channelsetup", description="Build every category, channel and voice room with strict permissions (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def channelsetup(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if problem := self._precheck(guild, "manage_channels", "manage_roles"):
            return await interaction.response.send_message(f"⚠️ {problem}", ephemeral=True)

        have = {r.name for r in guild.roles}
        if missing := sorted(A.required_roles() - have):
            return await interaction.response.send_message(
                "⚠️ Run **/rolesetup** first. These roles are missing:\n" +
                ", ".join(f"`{m}`" for m in missing[:25]) + ("…" if len(missing) > 25 else ""), ephemeral=True)

        cats = L.parse()
        kinds = {k: sum(c.kind == k for cat in cats for c in cat.channels) for k in ("text", "voice", "stage", "forum")}
        total = len(cats) + sum(kinds.values())
        community = "COMMUNITY" in guild.features
        # Only items that don't exist yet count against Discord's limit.
        existing = 0
        for cat in cats:
            found = discord.utils.find(lambda c: c.name.lower() == cat.title.lower(), guild.categories)
            if found:
                existing += 1
                keys = {L.slug(c.name.split(L.SEP, 1)[-1]) for c in found.channels}
                existing += sum(ch.key in keys for ch in cat.channels)
        to_create = total - existing
        if len(guild.channels) + to_create > CHANNEL_LIMIT:
            return await interaction.response.send_message(
                f"⚠️ I still need to create {to_create} channels but the server already has "
                f"{len(guild.channels)} (Discord's limit is {CHANNEL_LIMIT}). Remove some first.", ephemeral=True)

        embed = discord.Embed(title="🏗️  Channel setup", color=BLURPLE, description=(
            f"I'll build **{len(cats)} categories** and **{total - len(cats)} channels** with strict permissions "
            f"(**{to_create}** still to create, **{existing}** already exist).\n\n"
            f"💬 Text **{kinds['text']}**  ·  🔊 Voice **{kinds['voice']}**\n"
            f"🎙️ Stage **{kinds['stage']}**  ·  🗂️ Forum **{kinds['forum']}**\n\n"
            "Existing channels with the same name are kept and have their permissions refreshed. "
            "Nothing is ever deleted."))
        if not community:
            embed.add_field(name="⚠️ Community isn't enabled", inline=False, value=(
                "Stage, forum and announcement channels need **Community**. Until you enable it "
                "(Server Settings → Enable Community) they're created as voice/text channels instead."))
        embed.set_footer(text="Discord rate-limits channel creation, so this can take a while. I'll wait it out.")
        await interaction.response.send_message(embed=embed, ephemeral=True,
                                                view=Confirm(interaction.user.id, self._run_channels))

    async def _run_channels(self, interaction: discord.Interaction) -> None:
        self.bot.quiet_logs = True  # keep the event logs from flooding while we build
        try:
            await self._run_channels_inner(interaction)
        finally:
            self.bot.quiet_logs = False

    async def _run_channels_inner(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        self.running.add(guild.id)
        cats = L.parse()
        total = sum(1 + len(c.channels) for c in cats)
        roles = {r.name: r for r in guild.roles}
        community = "COMMUNITY" in guild.features
        progress = Progress(interaction, "🏗️  Building the server", total)
        failures: list[str] = []
        created = updated = done = 0
        afk = verify_channel = None
        try:
            await progress.start()
            for cat in cats:
                pol = A.POLICIES[cat.key]
                cat_ow = A.overwrites_for(pol, guild.default_role, roles)
                category = discord.utils.find(lambda c: c.name.lower() == cat.title.lower(), guild.categories)
                try:
                    if category is None:
                        category = await guild.create_category(cat.title, overwrites=cat_ow, reason=REASON)
                        created += 1
                    elif category.overwrites != cat_ow:
                        await category.edit(overwrites=cat_ow, reason=REASON)
                        updated += 1
                except discord.HTTPException as e:
                    failures.append(f"[{cat.title}] {e.text}")
                    done += 1 + len(cat.channels)
                    continue
                done += 1
                await progress.update(done, cat.title)

                have = {L.slug(c.name.split(L.SEP, 1)[-1]): c for c in category.channels}
                for chan in cat.channels:
                    ow = A.overwrites_for(pol, guild.default_role, roles, chan)
                    try:
                        channel = have.get(chan.key)
                        if channel is None:
                            channel = await self._create(guild, category, chan, ow, community)
                            have[chan.key] = channel
                            created += 1
                            if cat.key == "welcome" and chan.key == "verification":
                                verify_channel = channel
                        elif channel.overwrites != ow:
                            await channel.edit(overwrites=ow, reason=REASON)
                            updated += 1
                        if chan.key == "afk" and isinstance(channel, discord.VoiceChannel):
                            afk = channel
                    except Exception as e:  # keep going; report at the end
                        log.exception("Failed on %s", chan.display)
                        failures.append(f"{chan.display}: {getattr(e, 'text', None) or e}")
                    done += 1
                    await progress.update(done, chan.display)

            await self._finish_touches(guild, afk, verify_channel, failures)
        finally:
            self.running.discard(guild.id)
        await progress.finish(_summary(
            "✅  Server built" if not failures else "⚠️  Built with problems",
            [("Created", str(created)), ("Permissions refreshed", str(updated)), ("Failed", str(len(failures)))],
            failures, 0x57F287 if not failures else 0xFEE75C))

    async def _create(self, guild, category, chan: L.Chan, ow, community: bool):
        kw = dict(name=chan.display, category=category, overwrites=ow, reason=REASON)
        kind = chan.kind
        if kind in ("stage", "forum") and not community:
            kind = "voice" if kind == "stage" else "text"
        if kind == "voice":
            return await guild.create_voice_channel(**kw, user_limit=chan.user_limit or 0)
        if kind == "stage":
            return await guild.create_stage_channel(**kw)
        if kind == "forum":
            return await guild.create_forum(**kw, slowmode_delay=0)
        slow = 0 if A.is_readonly(A.POLICIES[category.name.lower()], chan) else 3
        if chan.key in ("bot-commands", "english-games", "band-score-calculator"):
            slow = 0
        news = community and chan.key in L.NEWS
        return await guild.create_text_channel(**kw, news=news, slowmode_delay=slow)

    async def _finish_touches(self, guild, afk, verify_channel, failures: list[str]) -> None:
        if afk:
            try:
                await guild.edit(afk_channel=afk, afk_timeout=300, reason=REASON)
            except discord.HTTPException as e:
                failures.append(f"AFK channel: {e.text}")
        if isinstance(verify_channel, discord.TextChannel):
            try:
                await verify_channel.send(embed=verification_embed(), view=VerifyView())
            except discord.HTTPException as e:
                failures.append(f"Verification panel: {e.text}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Setup(bot))
