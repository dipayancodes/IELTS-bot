"""Study buddy and speaking partner finder: a profile card in the right channel plus /buddy match."""
from __future__ import annotations

import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find
from core.perms import role

log = logging.getLogger("ielts-bot")
KINDS = {"study": ("Study buddy", "study-buddy-finder"), "speaking": ("Speaking partner", "speaking-partner-finder")}


def parse_band(text: str) -> float | None:
    try:
        v = float(text.strip())
    except ValueError:
        return None
    return v if 4 <= v <= 9 and v * 2 == int(v * 2) else None


class BuddyModal(discord.ui.Modal, title="Find a partner"):
    target = discord.ui.TextInput(label="Target band", placeholder="7.0", max_length=3)
    test_date = discord.ui.TextInput(label="Test date (or 'not booked')", placeholder="2027-03-14 or not booked", max_length=30)
    avail = discord.ui.TextInput(label="When are you free? (include time zone)", placeholder="Weekdays 8-10 pm IST", max_length=100)
    focus = discord.ui.TextInput(label="What do you want to practise?", placeholder="Speaking Part 2, Writing Task 2", max_length=100)
    about = discord.ui.TextInput(label="About you (optional)", style=discord.TextStyle.paragraph, required=False, max_length=400)

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind

    async def on_submit(self, i: discord.Interaction) -> None:
        band = parse_band(self.target.value)
        if band is None:
            return await i.response.send_message("Target band must be between 4 and 9 in steps of 0.5, e.g. `6.5`.", ephemeral=True)
        await i.client.get_cog("Buddy").save(i, self.kind, band, self.test_date.value, self.avail.value, self.focus.value, self.about.value)


class Buddy(commands.Cog):
    grp = app_commands.Group(name="buddy", description="Find a study buddy or speaking partner", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @staticmethod
    def card(user: discord.abc.User, kind: str, row) -> discord.Embed:
        e = discord.Embed(title=f"{'🗣️' if kind == 'speaking' else '📚'}  {KINDS[kind][0]} wanted", color=0x5865F2)
        e.set_author(name=user.display_name, icon_url=user.display_avatar.url)
        e.add_field(name="Target band", value=f"{row['target']:g}")
        e.add_field(name="Test date", value=row["test_date"])
        e.add_field(name="Free", value=row["availability"], inline=False)
        e.add_field(name="Practising", value=row["focus"], inline=False)
        if row["about"]:
            e.add_field(name="About", value=row["about"], inline=False)
        e.set_footer(text="Reply in the thread or send a friendly message. Be kind and keep it safe: no personal info.")
        return e

    async def save(self, i: discord.Interaction, kind: str, band: float, date: str, avail: str, focus: str, about: str) -> None:
        db = self.bot.db
        old = await db.one("SELECT msg_id FROM buddies WHERE guild_id=? AND user_id=? AND kind=?", i.guild_id, i.user.id, kind)
        await db.run(
            "INSERT OR REPLACE INTO buddies(guild_id,user_id,kind,target,test_date,availability,focus,about,created) "
            "VALUES(?,?,?,?,?,?,?,?,?)", i.guild_id, i.user.id, kind, band, date, avail, focus, about or None, int(time.time()))
        row = await db.one("SELECT * FROM buddies WHERE guild_id=? AND user_id=? AND kind=?", i.guild_id, i.user.id, kind)
        ch = find(i.guild, KINDS[kind][1])
        if ch is None:
            return await i.response.send_message("Saved, but the channel isn't set up yet.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await self._delete_old(ch, old["msg_id"] if old else None)
        ping = role(i.guild, "Study Buddy Requests")
        content = f"{i.user.mention} is looking for a {KINDS[kind][0].lower()}!" + (f" {ping.mention}" if ping and kind == "study" else "")
        mentions = discord.AllowedMentions(users=[i.user], roles=[ping] if ping and kind == "study" else [])
        try:
            if isinstance(ch, discord.ForumChannel):
                th = await ch.create_thread(name=f"{KINDS[kind][0]}: {i.user.display_name} (band {band:g})"[:100],
                                            content=content, embed=self.card(i.user, kind, row), allowed_mentions=mentions)
                mid = th.thread.id
            else:
                m = await ch.send(content=content, embed=self.card(i.user, kind, row), allowed_mentions=mentions)
                mid = m.id
        except discord.HTTPException as e:
            return await i.followup.send(f"Couldn't post your card: {e}", ephemeral=True)
        await db.run("UPDATE buddies SET msg_id=? WHERE guild_id=? AND user_id=? AND kind=?", mid, i.guild_id, i.user.id, kind)
        await i.followup.send(f"✅ Your card is live in {ch.mention}. Try `/buddy match` to see who fits you best.", ephemeral=True)

    @staticmethod
    async def _delete_old(ch, mid: int | None) -> None:
        if not mid:
            return
        try:
            if isinstance(ch, discord.ForumChannel):
                t = ch.guild.get_thread(mid) or await ch.guild.fetch_channel(mid)
                await t.delete()
            else:
                await (await ch.fetch_message(mid)).delete()
        except (discord.HTTPException, AttributeError):
            pass

    kind_choices = [app_commands.Choice(name=v[0], value=k) for k, v in KINDS.items()]

    @grp.command(name="post", description="Post a card to find a study buddy or speaking partner")
    @app_commands.choices(kind=kind_choices)
    async def post(self, i: discord.Interaction, kind: app_commands.Choice[str]) -> None:
        await i.response.send_modal(BuddyModal(kind.value))

    @grp.command(name="match", description="See the best matches for your target band")
    @app_commands.choices(kind=kind_choices)
    async def match(self, i: discord.Interaction, kind: app_commands.Choice[str]) -> None:
        me = await self.bot.db.one("SELECT * FROM buddies WHERE guild_id=? AND user_id=? AND kind=?", i.guild_id, i.user.id, kind.value)
        if not me:
            return await i.response.send_message("Post your own card first with `/buddy post`.", ephemeral=True)
        rows = await self.bot.db.all(
            "SELECT * FROM buddies WHERE guild_id=? AND kind=? AND user_id!=? ORDER BY ABS(target-?) ASC, created DESC LIMIT 5",
            i.guild_id, kind.value, i.user.id, me["target"])
        rows = [r for r in rows if i.guild.get_member(r["user_id"])]
        if not rows:
            return await i.response.send_message("Nobody else has posted yet. Your card is live, so someone will find you!", ephemeral=True)
        lines = [f"<@{r['user_id']}> · target **{r['target']:g}** · free: {r['availability']} · {r['focus']}" for r in rows]
        await i.response.send_message("**Closest matches**\n" + "\n".join(lines), ephemeral=True,
                                      allowed_mentions=discord.AllowedMentions.none())

    @grp.command(name="remove", description="Take your card down (found a partner?)")
    @app_commands.choices(kind=kind_choices)
    async def remove(self, i: discord.Interaction, kind: app_commands.Choice[str]) -> None:
        row = await self.bot.db.one("SELECT msg_id FROM buddies WHERE guild_id=? AND user_id=? AND kind=?", i.guild_id, i.user.id, kind.value)
        if not row:
            return await i.response.send_message("You have no card for that.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        await self._delete_old(find(i.guild, KINDS[kind.value][1]), row["msg_id"])
        await self.bot.db.run("DELETE FROM buddies WHERE guild_id=? AND user_id=? AND kind=?", i.guild_id, i.user.id, kind.value)
        await i.followup.send("✅ Card removed. Good luck with your practice!", ephemeral=True)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        rows = await self.bot.db.all("SELECT kind,msg_id FROM buddies WHERE guild_id=? AND user_id=?", member.guild.id, member.id)
        for r in rows:
            await self._delete_old(find(member.guild, KINDS[r["kind"]][1]), r["msg_id"])
        if rows:
            await self.bot.db.run("DELETE FROM buddies WHERE guild_id=? AND user_id=?", member.guild.id, member.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Buddy(bot))
