"""Staff tools: /userinfo, /note, /modstats, /announce and /schedulepost."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from cogs.levels import level_for, rank_for
from core.cardkit import clean_name, name_of, reply
from core.perms import MODS, has_any
from core.timeparse import WHEN_HELP, parse_when

MENTIONS = discord.AllowedMentions(everyone=False, roles=False, users=False)


def ago(when) -> str:
    if when is None:
        return "Unknown"
    days = max(0, (discord.utils.utcnow() - when).days)
    if days < 1:
        return "Today"
    n, unit = (days, "day") if days < 60 else (days // 30, "month") if days < 730 else (days // 365, "year")
    return f"{n} {unit}{'s' if n != 1 else ''} ago"


class Staff(commands.Cog):
    note = app_commands.Group(name="note", description="Private staff notes about members", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.sched.start()

    async def cog_unload(self) -> None:
        self.sched.cancel()

    @staticmethod
    def staff(i: discord.Interaction) -> bool:
        return has_any(i.user, MODS)

    async def deny(self, i: discord.Interaction) -> None:
        await i.response.send_message("🔒 Staff only.", ephemeral=True)

    @app_commands.command(name="userinfo", description="Everything useful about a member (staff)")
    @app_commands.guild_only()
    async def userinfo(self, i: discord.Interaction, member: discord.Member) -> None:
        if not self.staff(i):
            return await self.deny(i)
        db, g = self.bot.db, i.guild_id
        x = await db.one("SELECT * FROM xp WHERE guild_id=? AND user_id=?", g, member.id)
        cases = await db.all("SELECT action FROM cases WHERE guild_id=? AND user_id=?", g, member.id)
        notes = (await db.one("SELECT COUNT(*) c FROM mod_notes WHERE guild_id=? AND user_id=?", g, member.id))["c"]
        prof = await db.one("SELECT * FROM profiles WHERE guild_id=? AND user_id=?", g, member.id)
        inv = await db.one("SELECT inviter_id FROM invites WHERE guild_id=? AND user_id=?", g, member.id)
        e = discord.Embed(title=f"👤  {member.display_name}", color=member.color.value or 0x5865F2)
        e.set_thumbnail(url=member.display_avatar.url)
        e.add_field(name="Account created", value=discord.utils.format_dt(member.created_at, "R"))
        e.add_field(name="Joined", value=discord.utils.format_dt(member.joined_at, "R") if member.joined_at else "?")
        if x:
            lv = level_for(x["xp"])
            e.add_field(name="Level", value=f"{lv} · {rank_for(lv)}\n{x['xp']:,} XP · {x['msgs']:,} messages")
        if cases:
            counts: dict[str, int] = {}
            for c in cases:
                counts[c["action"]] = counts.get(c["action"], 0) + 1
            e.add_field(name="Moderation cases", value=", ".join(f"{v} {k}" for k, v in counts.items()))
        e.add_field(name="Staff notes", value=str(notes))
        if prof:
            e.add_field(name="Profile", value=f"{prof['exam']} · {prof['target']} · {prof['weak']}", inline=False)
        if inv and inv["inviter_id"]:
            e.add_field(name="Invited by", value=f"<@{inv['inviter_id']}>")
        roles = [r.mention for r in reversed(member.roles) if r != i.guild.default_role][:15]
        e.add_field(name="Roles", value=" ".join(roles) or "none", inline=False)
        xp = x["xp"] if x else 0
        line = f"{member.mention} · ID `{member.id}`"           # kept as text so staff can click and copy it
        if cases:
            line += " · Cases: " + ", ".join(f"{v} {k}" for k, v in counts.items())
        if inv and inv["inviter_id"]:
            line += f" · Invited by <@{inv['inviter_id']}>"
        if prof:
            line += " · " + " · ".join(str(prof[k]) for k in ("exam", "target", "weak") if prof[k])
        shown = [r for r in reversed(member.roles) if r != i.guild.default_role and not r.name.startswith("━")]
        await reply(i, "userinfo", {
            "avatar": member, "name": name_of(member), "sub": f"@{member.name}",
            "stats": [("Level", str(level_for(xp))), ("Total XP", f"{xp:,}"), ("Messages", f"{x['msgs'] if x else 0:,}")],
            "stats2": [("Account created", ago(member.created_at)), ("Joined", ago(member.joined_at)),
                       ("Mod cases", str(len(cases))), ("Staff notes", str(notes))],
            "roles": [(clean_name(r.name, "Role"), r.color.to_rgb() if r.color.value else (150, 150, 156)) for r in shown[:24]],
            "more_roles": max(0, len(shown) - 24),
        }, e, ephemeral=True, content=line)

    @note.command(name="add", description="Add a private note")
    async def note_add(self, i: discord.Interaction, member: discord.Member, text: app_commands.Range[str, 2, 500]) -> None:
        if not self.staff(i):
            return await self.deny(i)
        await self.bot.db.run("INSERT INTO mod_notes(guild_id,user_id,mod_id,note,created) VALUES(?,?,?,?,?)",
                              i.guild_id, member.id, i.user.id, text, int(time.time()))
        await i.response.send_message(f"📝 Note saved for {member.mention}.", ephemeral=True, allowed_mentions=MENTIONS)

    @note.command(name="list", description="Read notes about a member")
    async def note_list(self, i: discord.Interaction, member: discord.Member) -> None:
        if not self.staff(i):
            return await self.deny(i)
        rows = await self.bot.db.all("SELECT * FROM mod_notes WHERE guild_id=? AND user_id=? ORDER BY created DESC LIMIT 10", i.guild_id, member.id)
        text = "\n".join(f"**#{r['id']}** <t:{r['created']}:d> by <@{r['mod_id']}>: {r['note']}" for r in rows) or "No notes."
        await i.response.send_message(text[:1900], ephemeral=True, allowed_mentions=MENTIONS)

    @note.command(name="delete", description="Delete a note by number")
    async def note_delete(self, i: discord.Interaction, id: int) -> None:
        if not self.staff(i):
            return await self.deny(i)
        await self.bot.db.run("DELETE FROM mod_notes WHERE id=? AND guild_id=?", id, i.guild_id)
        await i.response.send_message("🗑️ Deleted.", ephemeral=True)

    @app_commands.command(name="modstats", description="Moderation activity in the last 30 days (staff)")
    @app_commands.guild_only()
    async def modstats(self, i: discord.Interaction) -> None:
        if not self.staff(i):
            return await self.deny(i)
        since = int(time.time()) - 30 * 86400
        by_act = await self.bot.db.all("SELECT action, COUNT(*) c FROM cases WHERE guild_id=? AND created>? GROUP BY action ORDER BY c DESC", i.guild_id, since)
        by_mod = await self.bot.db.all("SELECT mod_id, COUNT(*) c FROM cases WHERE guild_id=? AND created>? GROUP BY mod_id ORDER BY c DESC LIMIT 8", i.guild_id, since)
        e = discord.Embed(title="🛡️  Moderation, last 30 days", color=0x5865F2)
        e.add_field(name="Actions", value="\n".join(f"**{r['c']}** {r['action']}" for r in by_act) or "none")
        e.add_field(name="By moderator", value="\n".join(f"<@{r['mod_id']}> · {r['c']}" for r in by_mod) or "none")
        await i.response.send_message(embed=e, ephemeral=True, allowed_mentions=MENTIONS)

    @app_commands.command(name="announce", description="Post an announcement embed in a channel (staff)")
    @app_commands.guild_only()
    @app_commands.describe(channel="Where to post", title="Headline", message="The text. Use \\n for a new line", ping_role="Role to ping (e.g. Class Alerts)", ping_everyone="Ping @everyone (administrators only)")
    async def announce(self, i: discord.Interaction, channel: discord.TextChannel, title: app_commands.Range[str, 1, 100],
                       message: app_commands.Range[str, 1, 1800], ping_role: discord.Role | None = None,
                       ping_everyone: bool = False) -> None:
        if not self.staff(i):
            return await self.deny(i)
        if (ping_everyone or (ping_role and ping_role.is_default())) and not i.user.guild_permissions.administrator:
            return await i.response.send_message("🔒 Only administrators can ping @everyone.", ephemeral=True)
        e = discord.Embed(title=f"📢  {title}", description=message.replace("\\n", "\n"), color=0x5865F2, timestamp=discord.utils.utcnow())
        e.set_footer(text=f"From {i.user.display_name}")
        try:
            await channel.send(content="@everyone" if ping_everyone else (ping_role.mention if ping_role else None), embed=e,
                               allowed_mentions=discord.AllowedMentions(everyone=ping_everyone, roles=[ping_role] if ping_role else False))
        except discord.HTTPException as ex:
            return await i.response.send_message(f"⚠️ I couldn't post there: {ex}", ephemeral=True)
        await i.response.send_message(f"✅ Posted in {channel.mention}.", ephemeral=True)

    @app_commands.command(name="schedulepost", description="Post a message later (staff)")
    @app_commands.guild_only()
    @app_commands.describe(channel="Where to post", when="30m, 2h, 1d or 2026-12-31 18:30 (server time)", message="The text to post")
    async def schedulepost(self, i: discord.Interaction, channel: discord.TextChannel, when: str, message: app_commands.Range[str, 1, 1900]) -> None:
        if not self.staff(i):
            return await self.deny(i)
        due = parse_when(when)
        if not due or due < time.time() + 30:
            return await i.response.send_message(f"⚠️ I couldn't read that time. {WHEN_HELP}", ephemeral=True)
        n = (await self.bot.db.one("SELECT COUNT(*) c FROM sched_posts WHERE guild_id=? AND done=0", i.guild_id))["c"]
        if n >= 25:
            return await i.response.send_message("There are already 25 scheduled posts. Wait for some to send.", ephemeral=True)
        pid = await self.bot.db.run("INSERT INTO sched_posts(guild_id,channel_id,author_id,text,due) VALUES(?,?,?,?,?)",
                                    i.guild_id, channel.id, i.user.id, message.replace("\\n", "\n"), due)
        await i.response.send_message(f"⏰ Scheduled #{pid} for <t:{due}:f> in {channel.mention}. Cancel with `/schedulecancel {pid}`.", ephemeral=True)

    @app_commands.command(name="schedulecancel", description="Cancel a scheduled post (staff)")
    @app_commands.guild_only()
    async def schedulecancel(self, i: discord.Interaction, id: int) -> None:
        if not self.staff(i):
            return await self.deny(i)
        await self.bot.db.run("UPDATE sched_posts SET done=2 WHERE id=? AND guild_id=? AND done=0", id, i.guild_id)
        await i.response.send_message("✅ Cancelled (if it hadn't been sent yet).", ephemeral=True)

    @tasks.loop(seconds=45)
    async def sched(self) -> None:
        for r in await self.bot.db.all("SELECT * FROM sched_posts WHERE done=0 AND due<=?", int(time.time())):
            await self.bot.db.run("UPDATE sched_posts SET done=1 WHERE id=?", r["id"])
            ch = self.bot.get_channel(r["channel_id"])
            if ch:
                try:
                    await ch.send(r["text"], allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
                except discord.HTTPException:
                    pass

    @sched.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Staff(bot))
