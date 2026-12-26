"""/thanks: members thank each other for help. Helpers earn XP and a monthly Helper of the Month shout-out."""
from __future__ import annotations

import time
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core import config
from core.cardkit import find_user, name_of, reply
from core.channels import post

XP = 15
LIMIT_PER_DAY = 3


class Helpers(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.monthly.start()

    async def cog_unload(self) -> None:
        self.monthly.cancel()

    @app_commands.command(name="thanks", description="Thank a member who helped you (they earn XP)")
    @app_commands.guild_only()
    async def thanks(self, i: discord.Interaction, member: discord.Member, why: app_commands.Range[str, 0, 120] = "") -> None:
        if member.bot or member.id == i.user.id:
            return await i.response.send_message("Pick another member to thank. 🙂", ephemeral=True)
        day = int(time.time()) - 86400
        used = (await self.bot.db.one("SELECT COUNT(*) c FROM thanks WHERE guild_id=? AND giver=? AND created>?", i.guild_id, i.user.id, day))["c"]
        if used >= LIMIT_PER_DAY:
            return await i.response.send_message(f"You've used your {LIMIT_PER_DAY} thanks for today. Come back tomorrow!", ephemeral=True)
        same = await self.bot.db.one("SELECT 1 FROM thanks WHERE guild_id=? AND giver=? AND receiver=? AND created>?", i.guild_id, i.user.id, member.id, day)
        if same:
            return await i.response.send_message("You already thanked them today. Thank someone else!", ephemeral=True)
        await self.bot.db.run("INSERT INTO thanks VALUES(?,?,?,?)", i.guild_id, i.user.id, member.id, int(time.time()))
        lv = self.bot.get_cog("Levels")
        if lv:
            await lv.add_xp(member, XP)
        total = (await self.bot.db.one("SELECT COUNT(*) c FROM thanks WHERE guild_id=? AND receiver=?", i.guild_id, member.id))["c"]
        await i.response.send_message(f"💛 {i.user.mention} thanked {member.mention}" + (f": *{why}*" if why else "") + f"\n-# {member.display_name} has been thanked {total} time(s) · +{XP} XP",
                                      allowed_mentions=discord.AllowedMentions(users=[member]))

    @app_commands.command(name="helpers", description="Top helpers this month")
    @app_commands.guild_only()
    async def helpers(self, i: discord.Interaction) -> None:
        rows = await self.top(i.guild_id, 0)
        txt = "\n".join(f"**{n}.** <@{r['receiver']}> · {r['c']} thanks" for n, r in enumerate(rows, 1)) or "No thanks yet this month. Use `/thanks` when someone helps you!"
        people = [(r, find_user(self.bot, i.guild, r["receiver"])) for r in rows]
        await reply(i, "board", {"title": "Top helpers this month", "sub": "Thanked with /thanks", "empty": "No thanks yet this month. Use /thanks when someone helps you!",
                                 "rows": [{"name": name_of(u), "avatar": u, "value": f"{r['c']} thank-you{'s' if r['c'] != 1 else ''}", "note": "", "score": r["c"]}
                                          for r, u in people]}, discord.Embed(title="💛  Top helpers this month", description=txt, color=0xF59E0B))

    async def top(self, guild_id: int, back_months: int):
        now = datetime.now(config.TZ)
        y, m = now.year, now.month - back_months
        while m < 1:
            m += 12
            y -= 1
        start = datetime(y, m, 1, tzinfo=config.TZ)
        end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=config.TZ)
        return await self.bot.db.all("SELECT receiver, COUNT(*) c FROM thanks WHERE guild_id=? AND created>=? AND created<? GROUP BY receiver ORDER BY c DESC LIMIT 5",
                                     guild_id, int(start.timestamp()), int(end.timestamp()))

    @tasks.loop(hours=2)
    async def monthly(self) -> None:
        now = datetime.now(config.TZ)
        key = f"{now.year}-{now.month:02d}"
        for g in self.bot.guilds:
            if await self.bot.db.get(g.id, "helper_month") == key:
                continue
            await self.bot.db.put(g.id, "helper_month", key)
            rows = await self.top(g.id, 1)
            if not rows or rows[0]["c"] < 3:
                continue
            m = g.get_member(rows[0]["receiver"])
            if m is None:
                continue
            e = discord.Embed(title="💛  Helper of the Month", color=0xF59E0B,
                              description=f"Last month's most thanked member is {m.mention} with **{rows[0]['c']}** thanks. Thank you for helping others learn!")
            e.add_field(name="Runners-up", value="\n".join(f"<@{r['receiver']}> · {r['c']}" for r in rows[1:4]) or "none")
            await post(g, "student-of-the-week", embed=e, allowed_mentions=discord.AllowedMentions(users=[m]))

    @monthly.before_loop
    async def _wait(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Helpers(bot))
