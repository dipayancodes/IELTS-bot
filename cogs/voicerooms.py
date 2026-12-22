"""Join-to-create study rooms: join the Create channel, get your own voice room that deletes itself when empty."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.perms import role

log = logging.getLogger("ielts-bot")
MAX_PER_USER_COOLDOWN = 15


class VoiceRooms(commands.Cog):
    room = app_commands.Group(name="room", description="Manage your private study room", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.cool: dict[int, float] = {}
        self.ready_done = False
        self.sweep.start()

    # ---------------- helpers ----------------
    def overwrites(self, guild: discord.Guild, owner: discord.Member | None, locked: bool = False,
                   only: list[discord.Member] | None = None):
        member = role(guild, "Member")
        if only:  # private room for specific people
            ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
                  guild.me: discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True, move_members=True)}
            for u in only:
                ow[u] = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True, stream=True)
            return ow
        base = discord.PermissionOverwrite(view_channel=True, connect=not locked, speak=True, stream=True)
        ow: dict = {guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False)}
        if member:
            ow[member] = base
        else:
            ow[guild.default_role] = discord.PermissionOverwrite(view_channel=True, connect=not locked, speak=True)
        if owner:
            ow[owner] = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True, stream=True,
                                                    move_members=True, mute_members=True)
        ow[guild.me] = discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True, move_members=True)
        return ow

    async def make_room(self, guild: discord.Guild, name: str, owner: discord.Member | None, kind: str = "study",
                        limit: int = 0, category: discord.CategoryChannel | None = None,
                        only: list[discord.Member] | None = None) -> discord.VoiceChannel:
        cat = category
        if cat is None:
            cid = await self.bot.db.get(guild.id, "room_category")
            cat = guild.get_channel(int(cid)) if cid else None
        ch = await guild.create_voice_channel(name[:100], category=cat, overwrites=self.overwrites(guild, owner, only=only),
                                              user_limit=limit, reason=f"Temporary {kind} room")
        await self.bot.db.run("INSERT OR REPLACE INTO temp_rooms VALUES(?,?,?,?,?)", ch.id, guild.id,
                              owner.id if owner else 0, kind, int(time.time()))
        return ch

    async def is_room(self, channel_id: int) -> bool:
        return bool(await self.bot.db.one("SELECT 1 FROM temp_rooms WHERE channel_id=?", channel_id))

    async def drop(self, channel: discord.abc.GuildChannel) -> None:
        await self.bot.db.run("DELETE FROM temp_rooms WHERE channel_id=?", channel.id)
        try:
            await channel.delete(reason="Temporary room is empty")
        except discord.HTTPException:
            pass

    @tasks.loop(minutes=2)
    async def sweep(self) -> None:
        """Delete rooms nobody ever joined (e.g. a matched speaking partner who didn't show up)."""
        for r in await self.bot.db.all("SELECT channel_id FROM temp_rooms WHERE created<?", int(time.time()) - 300):
            ch = self.bot.get_channel(r["channel_id"])
            if ch is None:
                await self.bot.db.run("DELETE FROM temp_rooms WHERE channel_id=?", r["channel_id"])
            elif not [x for x in ch.members if not x.bot]:
                await self.drop(ch)

    @sweep.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    async def cog_unload(self) -> None:
        self.sweep.cancel()

    # ---------------- setup ----------------
    async def setup_rooms(self, guild: discord.Guild) -> str:
        db = self.bot.db
        existing = await db.get(guild.id, "room_create")
        if existing and guild.get_channel(int(existing)):
            return f"already set up (<#{existing}>)"
        member = role(guild, "Member")
        cat = await guild.create_category("Study Rooms", reason="Join-to-create rooms")
        ow = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
        if member:
            ow[member] = discord.PermissionOverwrite(view_channel=True, connect=True)
        await cat.edit(overwrites=ow)
        create = await guild.create_voice_channel("➕┃Create a room", category=cat, reason="Join-to-create")
        await db.put(guild.id, "room_create", str(create.id))
        await db.put(guild.id, "room_category", str(cat.id))
        return f"created {create.mention}. Join it to get your own room."

    @app_commands.command(name="roomsetup", description="Create the join-to-create study room channel (admins only)")
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def roomsetup(self, i: discord.Interaction, existing_channel: discord.VoiceChannel | None = None) -> None:
        await i.response.defer(ephemeral=True)
        if existing_channel:
            await self.bot.db.put(i.guild_id, "room_create", str(existing_channel.id))
            if existing_channel.category:
                await self.bot.db.put(i.guild_id, "room_category", str(existing_channel.category.id))
            return await i.followup.send(f"✅ {existing_channel.mention} is now the Create channel.", ephemeral=True)
        try:
            msg = await self.setup_rooms(i.guild)
        except discord.HTTPException as e:
            return await i.followup.send(f"⚠️ Couldn't create it: {e}", ephemeral=True)
        await i.followup.send(f"✅ Study rooms: {msg}", ephemeral=True)

    # ---------------- events ----------------
    @commands.Cog.listener()
    async def on_voice_state_update(self, m: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
        if m.bot:
            return
        db = self.bot.db
        create = await db.get(m.guild.id, "room_create")
        if after.channel and create and after.channel.id == int(create):
            wait = MAX_PER_USER_COOLDOWN - (time.monotonic() - self.cool.get(m.id, 0))
            mine = await db.one("SELECT channel_id FROM temp_rooms WHERE guild_id=? AND owner_id=? AND kind='study'", m.guild.id, m.id)
            try:
                if mine and (ch := m.guild.get_channel(mine["channel_id"])):
                    await m.move_to(ch)
                elif wait > 0:
                    await m.move_to(None)
                else:
                    self.cool[m.id] = time.monotonic()
                    ch = await self.make_room(m.guild, f"🎧┃{m.display_name}'s room", m)
                    await m.move_to(ch)
            except discord.HTTPException as e:
                log.warning("could not make a room for %s: %s", m.id, e)
        if before.channel and before.channel != after.channel and await self.is_room(before.channel.id):
            humans = [x for x in before.channel.members if not x.bot]
            if not humans:
                await self.drop(before.channel)
            else:
                row = await db.one("SELECT owner_id FROM temp_rooms WHERE channel_id=?", before.channel.id)
                if row and row["owner_id"] == m.id:  # owner left: hand the room to someone still inside
                    new = humans[0]
                    await db.run("UPDATE temp_rooms SET owner_id=? WHERE channel_id=?", new.id, before.channel.id)
                    try:
                        await before.channel.set_permissions(new, overwrite=discord.PermissionOverwrite(
                            view_channel=True, connect=True, speak=True, stream=True, move_members=True, mute_members=True))
                        await before.channel.set_permissions(m, overwrite=None)
                        await before.channel.edit(name=f"🎧┃{new.display_name}'s room")
                    except discord.HTTPException:
                        pass

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.ready_done:
            return
        self.ready_done = True
        for r in await self.bot.db.all("SELECT channel_id FROM temp_rooms"):  # clean up rooms left over from a restart
            ch = self.bot.get_channel(r["channel_id"])
            if ch is None:
                await self.bot.db.run("DELETE FROM temp_rooms WHERE channel_id=?", r["channel_id"])
            elif not [x for x in ch.members if not x.bot]:
                await self.drop(ch)

    # ---------------- /room commands ----------------
    async def mine(self, i: discord.Interaction):
        ch = i.user.voice.channel if isinstance(i.user, discord.Member) and i.user.voice else None
        row = await self.bot.db.one("SELECT owner_id FROM temp_rooms WHERE channel_id=?", ch.id) if ch else None
        if not row:
            await i.response.send_message("Join one of your study rooms first (from the ➕ Create a room channel).", ephemeral=True)
            return None
        if row["owner_id"] != i.user.id and not i.user.guild_permissions.manage_channels:
            await i.response.send_message("Only the room owner can do that.", ephemeral=True)
            return None
        return ch

    @room.command(name="lock", description="Only people you invite can join")
    async def lock(self, i: discord.Interaction) -> None:
        if ch := await self.mine(i):
            r = role(i.guild, "Member") or i.guild.default_role
            await ch.set_permissions(r, connect=False, view_channel=True)
            await i.response.send_message("🔒 Room locked. Use `/room invite` to let someone in.", ephemeral=True)

    @room.command(name="unlock", description="Let every member join again")
    async def unlock(self, i: discord.Interaction) -> None:
        if ch := await self.mine(i):
            r = role(i.guild, "Member") or i.guild.default_role
            await ch.set_permissions(r, connect=True, view_channel=True)
            await i.response.send_message("🔓 Room unlocked.", ephemeral=True)

    @room.command(name="limit", description="Set the maximum number of people (0 = no limit)")
    async def limit(self, i: discord.Interaction, people: app_commands.Range[int, 0, 99]) -> None:
        if ch := await self.mine(i):
            await ch.edit(user_limit=people)
            await i.response.send_message(f"👥 Limit: {people or 'none'}.", ephemeral=True)

    @room.command(name="rename", description="Rename your room")
    async def rename(self, i: discord.Interaction, name: app_commands.Range[str, 1, 40]) -> None:
        if ch := await self.mine(i):
            await ch.edit(name=f"🎧┃{name}")
            await i.response.send_message("✅ Renamed.", ephemeral=True)

    @room.command(name="invite", description="Let a member into your locked room")
    async def invite(self, i: discord.Interaction, member: discord.Member) -> None:
        if ch := await self.mine(i):
            await ch.set_permissions(member, view_channel=True, connect=True, speak=True)
            await i.response.send_message(f"✅ {member.mention} can join.", ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @room.command(name="kick", description="Remove someone from your room")
    async def kick(self, i: discord.Interaction, member: discord.Member) -> None:
        if ch := await self.mine(i):
            if member.id == i.user.id or member.guild_permissions.manage_channels:
                return await i.response.send_message("You can't remove that person.", ephemeral=True)
            await ch.set_permissions(member, connect=False)
            if member.voice and member.voice.channel == ch:
                try:
                    await member.move_to(None)
                except discord.HTTPException:
                    pass
            await i.response.send_message(f"👋 {member.mention} was removed from the room.", ephemeral=True, allowed_mentions=discord.AllowedMentions.none())

    @room.command(name="transfer", description="Give your room to someone else in it")
    async def transfer(self, i: discord.Interaction, member: discord.Member) -> None:
        if ch := await self.mine(i):
            if member.voice is None or member.voice.channel != ch or member.bot:
                return await i.response.send_message("They need to be in the room.", ephemeral=True)
            await self.bot.db.run("UPDATE temp_rooms SET owner_id=? WHERE channel_id=?", member.id, ch.id)
            await ch.set_permissions(member, view_channel=True, connect=True, speak=True, move_members=True, mute_members=True)
            await ch.set_permissions(i.user, overwrite=None)
            await i.response.send_message(f"✅ {member.mention} owns the room now.", ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VoiceRooms(bot))
