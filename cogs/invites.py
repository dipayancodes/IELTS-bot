"""Invite tracking: who invited whom, a leaderboard, and XP rewards for invites that turn into real members."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.cardkit import find_user, name_of, reply
from core.channels import post
from core.perms import MODS, has_any, role

log = logging.getLogger("ielts-bot")
STAY_DAYS = 3                 # an invite counts after the person verified and stayed this long
GIVE_UP_DAYS = 14             # if they never verified by then, it never counts
XP_PER_INVITE = 100
MILESTONES = {5: 250, 10: 500, 25: 1000, 50: 2500, 100: 5000}


def find_used(before: dict[str, int], after: dict[str, int]) -> str | None:
    """The invite whose use count went up (or a brand-new invite that already has uses)."""
    for code, uses in after.items():
        if uses > before.get(code, 0):
            return code
    return None


class Invites(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.cache: dict[int, dict[str, tuple[int, int]]] = {}   # guild -> code -> (uses, inviter id)
        self.warned = False
        self.settle.start()

    async def cog_unload(self) -> None:
        self.settle.cancel()

    async def snapshot(self, guild: discord.Guild) -> dict[str, tuple[int, int]] | None:
        try:
            invs = await guild.invites()
        except discord.HTTPException:
            if not self.warned:
                log.warning("Invite tracking needs the Manage Server permission; it is switched off until then.")
                self.warned = True
            return None
        return {i.code: (i.uses or 0, i.inviter.id if i.inviter else 0) for i in invs}

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        for g in self.bot.guilds:
            snap = await self.snapshot(g)
            if snap is not None:
                self.cache[g.id] = snap

    @commands.Cog.listener()
    async def on_invite_create(self, inv: discord.Invite) -> None:
        if inv.guild:
            self.cache.setdefault(inv.guild.id, {})[inv.code] = (inv.uses or 0, inv.inviter.id if inv.inviter else 0)

    @commands.Cog.listener()
    async def on_invite_delete(self, inv: discord.Invite) -> None:
        # the last use may be what just deleted a one-time invite, so keep it for the join that follows
        pass

    @commands.Cog.listener()
    async def on_member_join(self, m: discord.Member) -> None:
        if m.bot:
            return
        before = {c: u for c, (u, _) in self.cache.get(m.guild.id, {}).items()}
        old = self.cache.get(m.guild.id, {})
        snap = await self.snapshot(m.guild)
        code, inviter = None, 0
        if snap is not None:
            code = find_used(before, {c: u for c, (u, _) in snap.items()})
            if code is None:  # a one-use invite disappears when used
                gone = [c for c in old if c not in snap]
                code = gone[0] if len(gone) == 1 else None
            inviter = (snap.get(code) or old.get(code) or (0, 0))[1] if code else 0
            self.cache[m.guild.id] = snap
        await self.bot.db.run("INSERT OR REPLACE INTO invites(guild_id,user_id,inviter_id,code,joined,counted) VALUES(?,?,?,?,?,0)",
                              m.guild.id, m.id, inviter, code or "", int(time.time()))
        who = f"<@{inviter}>" if inviter else "unknown (vanity link or invite deleted)"
        await post(m.guild, "invite-log", embed=discord.Embed(
            title="🔗 Invite used", color=0x5865F2, timestamp=discord.utils.utcnow(),
            description=f"{m.mention} joined with `{code or 'unknown'}`\nInvited by {who}"))

    # ---------------- settling ----------------
    async def verified(self, member: discord.Member) -> bool:
        unv = role(member.guild, "Unverified")
        return not (unv and unv in member.roles)

    @tasks.loop(hours=1)
    async def settle(self) -> None:
        now = int(time.time())
        db = self.bot.db
        for r in await db.all("SELECT * FROM invites WHERE counted=0 AND joined<=?", now - STAY_DAYS * 86400):
            g = self.bot.get_guild(r["guild_id"])
            member = g.get_member(r["user_id"]) if g else None
            if g is None:
                continue
            if member is None:  # left before it counted
                await db.run("UPDATE invites SET counted=-1 WHERE guild_id=? AND user_id=?", r["guild_id"], r["user_id"])
                continue
            if not await self.verified(member):
                if now - r["joined"] > GIVE_UP_DAYS * 86400:
                    await db.run("UPDATE invites SET counted=-1 WHERE guild_id=? AND user_id=?", r["guild_id"], r["user_id"])
                continue
            await db.run("UPDATE invites SET counted=1 WHERE guild_id=? AND user_id=?", r["guild_id"], r["user_id"])
            if r["inviter_id"]:
                await self.reward(g, r["inviter_id"])

    async def reward(self, guild: discord.Guild, inviter_id: int) -> None:
        inviter = guild.get_member(inviter_id)
        n = (await self.bot.db.one("SELECT COUNT(*) c FROM invites WHERE guild_id=? AND inviter_id=? AND counted=1", guild.id, inviter_id))["c"]
        lv = self.bot.get_cog("Levels")
        if inviter and lv:
            await lv.add_xp(inviter, XP_PER_INVITE + MILESTONES.get(n, 0))
        if inviter and n in MILESTONES:
            await post(guild, "invite-friends", content=f"🎉 {inviter.mention} has brought **{n}** real members to the community! "
                       f"(+{MILESTONES[n]} bonus XP) Thank you!", allowed_mentions=discord.AllowedMentions(users=True))

    @settle.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()

    # ---------------- commands ----------------
    async def stats(self, guild_id: int, user_id: int) -> tuple[int, int, int]:
        rows = await self.bot.db.all("SELECT counted, COUNT(*) c FROM invites WHERE guild_id=? AND inviter_id=? GROUP BY counted", guild_id, user_id)
        d = {r["counted"]: r["c"] for r in rows}
        return d.get(1, 0), d.get(0, 0), d.get(-1, 0)

    @app_commands.command(name="invites", description="How many members you've invited")
    @app_commands.guild_only()
    async def invites(self, i: discord.Interaction, member: discord.Member | None = None) -> None:
        m = member or i.user
        ok, pend, lost = await self.stats(i.guild_id, m.id)
        e = discord.Embed(title=f"🔗  {m.display_name}'s invites", color=0x5865F2)
        e.add_field(name="Counted", value=str(ok))
        e.add_field(name="Pending", value=str(pend))
        e.add_field(name="Didn't count", value=str(lost))
        nxt = next((k for k in sorted(MILESTONES) if k > ok), None)
        e.set_footer(text=f"An invite counts when the person verifies and stays {STAY_DAYS} days. "
                          + (f"Next reward at {nxt}." if nxt else "You reached every milestone!"))
        await reply(i, "stat", {
            "avatar": m, "name": name_of(m), "sub": "Invites", "stats": [("Counted", str(ok)), ("Waiting", str(pend)), ("Didn't count", str(lost))],
            "bar": (f"Next reward at {nxt}" if nxt else "Every milestone reached", f"{nxt - ok} to go" if nxt else "Thank you!", ok / nxt if nxt else 1.0),
        }, e, ephemeral=True)

    @app_commands.command(name="invitetop", description="Top inviters")
    @app_commands.guild_only()
    async def invitetop(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT inviter_id, COUNT(*) c FROM invites WHERE guild_id=? AND counted=1 AND inviter_id!=0 "
                                     "GROUP BY inviter_id ORDER BY c DESC LIMIT 10", i.guild_id)
        text = "\n".join(f"**{n}.** <@{r['inviter_id']}> · {r['c']}" for n, r in enumerate(rows, 1)) or "No counted invites yet."
        people = [(r, find_user(self.bot, i.guild, r["inviter_id"])) for r in rows]
        await reply(i, "board", {"title": "Top inviters", "sub": "Members who joined and stayed", "empty": "No counted invites yet.",
                                 "rows": [{"name": name_of(u), "avatar": u, "value": f"{r['c']} invite{'s' if r['c'] != 1 else ''}", "note": "", "score": r["c"]}
                                          for r, u in people]}, discord.Embed(title="🏆  Top inviters", description=text, color=0xF59E0B))

    @app_commands.command(name="whoinvited", description="Staff: who invited a member")
    @app_commands.guild_only()
    async def whoinvited(self, i: discord.Interaction, member: discord.Member) -> None:
        if not has_any(i.user, MODS):
            return await i.response.send_message("🔒 Moderators only.", ephemeral=True)
        r = await self.bot.db.one("SELECT * FROM invites WHERE guild_id=? AND user_id=?", i.guild_id, member.id)
        if not r:
            return await i.response.send_message("No invite record for that member (they joined before tracking started).", ephemeral=True)
        who = f"<@{r['inviter_id']}>" if r["inviter_id"] else "unknown"
        await i.response.send_message(f"{member.mention} joined <t:{r['joined']}:R> via `{r['code'] or 'unknown'}`, invited by {who}.",
                                      ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Invites(bot))
