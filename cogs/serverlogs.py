"""Writes server events into the log channels created by /channelsetup."""
from __future__ import annotations

import discord
from discord.ext import commands

from core.channels import post
from core.perms import was_recent


def emb(title: str, color: int, desc: str = "", **fields: str) -> discord.Embed:
    e = discord.Embed(title=title, description=desc or None, color=color, timestamp=discord.utils.utcnow())
    for k, v in fields.items():
        e.add_field(name=k.replace("_", " "), value=(v or "—")[:1024], inline=True)
    return e


def ts(dt) -> str:
    return f"<t:{int(dt.timestamp())}:R>" if dt else "unknown"


GREEN, RED, BLUE, AMBER, GREY = 0x57F287, 0xED4245, 0x5865F2, 0xF59E0B, 0x6B7280


class ServerLogs(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @property
    def quiet(self) -> bool:  # set by /channelsetup and /rolesetup so they don't flood the logs
        return getattr(self.bot, "quiet_logs", False)

    # -------- members
    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member) -> None:
        await post(m.guild, "member-join-log", embed=emb(
            "📥 Member joined", GREEN, f"{m.mention} · `{m.id}`",
            Account_created=ts(m.created_at), Members=f"{m.guild.member_count:,}"))

    @commands.Cog.listener()
    async def on_member_remove(self, m: discord.Member) -> None:
        roles = ", ".join(r.mention for r in m.roles[1:][-10:]) or "none"
        await post(m.guild, "member-leave-log", embed=emb(
            "📤 Member left", RED, f"{m} · `{m.id}`", Joined=ts(m.joined_at), Roles=roles))

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        if not was_recent(self.bot, guild.id, user.id, "ban"):
            await post(guild, "ban-log", embed=emb("🔨 Member banned", RED, f"{user} · `{user.id}`",
                                                   Note="Banned outside the bot"))

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        if not was_recent(self.bot, guild.id, user.id, "unban"):
            await post(guild, "ban-log", embed=emb("♻️ Member unbanned", GREEN, f"{user} · `{user.id}`"))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        g = after.guild
        if before.nick != after.nick:
            await post(g, "nickname-log", embed=emb("✏️ Nickname changed", BLUE, after.mention,
                                                    Before=before.nick or before.name, After=after.nick or after.name))
        if before.roles != after.roles and not self.quiet:
            added = [r.mention for r in after.roles if r not in before.roles]
            removed = [r.mention for r in before.roles if r not in after.roles]
            await post(g, "role-log", embed=emb("🎭 Member roles changed", BLUE, after.mention,
                                                Added=", ".join(added), Removed=", ".join(removed)))
        if before.timed_out_until != after.timed_out_until and not was_recent(self.bot, g.id, after.id, "timeout"):
            state = f"until {ts(after.timed_out_until)}" if after.timed_out_until else "removed"
            await post(g, "timeout-log", embed=emb("⏳ Timeout changed", AMBER, after.mention, Status=state))
        if before.premium_since != after.premium_since:
            started = after.premium_since is not None
            await post(g, "boost-log", embed=emb("🚀 Boost " + ("started" if started else "ended"),
                                                 0xF47FFF, after.mention))

    # -------- messages
    @commands.Cog.listener()
    async def on_raw_message_delete(self, p: discord.RawMessageDeleteEvent) -> None:
        guild = self.bot.get_guild(p.guild_id) if p.guild_id else None
        if guild is None:
            return
        msg = p.cached_message
        if msg is not None and msg.author.bot:
            return
        e = emb("🗑️ Message deleted", RED, Channel=f"<#{p.channel_id}>",
                Author=msg.author.mention if msg else "not cached")
        if msg is not None:
            if msg.content:
                e.description = msg.content[:1500]
            if msg.attachments:
                e.add_field(name="Attachments", value=str(len(msg.attachments)))
        await post(guild, "message-delete-log", embed=e)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if not after.guild or after.author.bot or before.content == after.content or not after.content:
            return
        e = emb("✏️ Message edited", AMBER, f"[Jump to message]({after.jump_url})",
                Author=after.author.mention, Channel=after.channel.mention)
        e.add_field(name="Before", value=(before.content or "—")[:1000], inline=False)
        e.add_field(name="After", value=after.content[:1000], inline=False)
        await post(after.guild, "message-edit-log", embed=e)

    # -------- structure
    @commands.Cog.listener()
    async def on_guild_channel_create(self, ch: discord.abc.GuildChannel) -> None:
        if not self.quiet:
            await post(ch.guild, "channel-log", embed=emb("➕ Channel created", GREEN, ch.mention, Type=str(ch.type)))

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, ch: discord.abc.GuildChannel) -> None:
        if not self.quiet:
            await post(ch.guild, "channel-log", embed=emb("➖ Channel deleted", RED, f"`{ch.name}`", Type=str(ch.type)))

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after) -> None:
        if self.quiet or before.name == after.name:
            return
        await post(after.guild, "channel-log", embed=emb("✏️ Channel renamed", BLUE, after.mention,
                                                         Before=f"`{before.name}`", After=f"`{after.name}`"))

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        if not self.quiet:
            await post(role.guild, "role-log", embed=emb("➕ Role created", GREEN, role.mention))

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        if not self.quiet:
            await post(role.guild, "role-log", embed=emb("➖ Role deleted", RED, f"`{role.name}`"))

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        if self.quiet:
            return
        changes = []
        if before.name != after.name:
            changes.append(f"name: `{before.name}` → `{after.name}`")
        if before.permissions != after.permissions:
            changes.append("permissions changed")
        if before.color != after.color:
            changes.append("colour changed")
        if changes:
            await post(after.guild, "role-log", embed=emb("✏️ Role updated", BLUE, after.mention,
                                                          Changes="\n".join(changes)))

    @commands.Cog.listener()
    async def on_invite_create(self, inv: discord.Invite) -> None:
        if inv.guild:
            await post(inv.guild, "invite-log", embed=emb(
                "🔗 Invite created", GREEN, f"`{inv.code}`", By=inv.inviter.mention if inv.inviter else "unknown",
                Channel=inv.channel.mention if inv.channel else "—",
                Max_uses=str(inv.max_uses or "unlimited")))

    # -------- voice
    @commands.Cog.listener()
    async def on_voice_state_update(self, m: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
        if before.channel == after.channel:
            return
        if before.channel is None:
            e = emb("🔊 Joined voice", GREEN, f"{m.mention} → {after.channel.mention}")
        elif after.channel is None:
            e = emb("🔇 Left voice", RED, f"{m.mention} ← {before.channel.mention}")
        else:
            e = emb("🔀 Moved voice", BLUE, f"{m.mention}: {before.channel.mention} → {after.channel.mention}")
        await post(m.guild, "voice-log", embed=e)

    # -------- bot commands + verification (custom event from the verify button)
    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction: discord.Interaction, command) -> None:
        if interaction.guild:
            await post(interaction.guild, "bot-command-log", embed=emb(
                "⌨️ Command used", GREY, f"`/{command.qualified_name}` by {interaction.user.mention}",
                Channel=interaction.channel.mention if interaction.channel else "—"))

    @commands.Cog.listener()
    async def on_member_verified(self, member: discord.Member) -> None:
        await post(member.guild, "verification-log", embed=emb("✅ Member verified", GREEN, member.mention))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ServerLogs(bot))
