"""/mydata: see what the bot stores about you and delete it."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

log = logging.getLogger("ielts-bot")

# table -> label. Moderation cases and staff notes are kept for community safety.
TABLES = {
    "xp": "XP and levels", "xp_week": "weekly XP", "streaks": "practice streaks", "profiles": "your IELTS profile",
    "progress": "band score log", "vocab": "vocabulary notebook", "reminders": "reminders", "quiz_ans": "quiz answers",
    "class_rsvp": "class sign-ups", "class_attend": "class attendance", "challenge_done": "weekly challenge records",
    "buddies": "study buddy posts", "ai_usage": "AI usage counters", "giveaway_entries": "giveaway entries",
    "suggestion_votes": "suggestion votes", "homework": "homework records",
}


class Confirm(discord.ui.View):
    def __init__(self, bot: commands.Bot, user_id: int) -> None:
        super().__init__(timeout=120)
        self.bot, self.user_id = bot, user_id

    async def interaction_check(self, i: discord.Interaction) -> bool:
        return i.user.id == self.user_id

    @discord.ui.button(label="Yes, delete my data", style=discord.ButtonStyle.danger)
    async def yes(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        done = 0
        for t in TABLES:
            try:
                cur = await self.bot.db.conn.execute(f"DELETE FROM {t} WHERE user_id=?", (self.user_id,))
                done += cur.rowcount if cur.rowcount > 0 else 0
            except Exception:
                log.exception("mydata delete failed for %s", t)
        await self.bot.db.conn.commit()
        self.stop()
        await i.response.edit_message(content=f"🗑️ Done. I removed **{done}** record(s). Your XP and level start from zero now.", embed=None, view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        self.stop()
        await i.response.edit_message(content="Cancelled. Nothing was deleted.", embed=None, view=None)


class Privacy(commands.Cog):
    mydata = app_commands.Group(name="mydata", description="See or delete the data the bot keeps about you", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def counts(self, uid: int) -> list[str]:
        out = []
        for t, label in TABLES.items():
            try:
                n = (await self.bot.db.one(f"SELECT COUNT(*) c FROM {t} WHERE user_id=?", uid))["c"]
            except Exception:
                continue
            if n:
                out.append(f"• {label}: **{n}**")
        return out

    @mydata.command(name="show", description="What the bot stores about you")
    async def show(self, i: discord.Interaction) -> None:
        rows = await self.counts(i.user.id)
        e = discord.Embed(title="🔐  Your data", color=0x5865F2,
                          description="\n".join(rows) or "I don't store anything about you yet.")
        e.set_footer(text="I never store your messages. Moderation records are kept for community safety.")
        await i.response.send_message(embed=e, ephemeral=True)

    @mydata.command(name="delete", description="Delete your XP, profile, notebook and other personal records")
    async def delete(self, i: discord.Interaction) -> None:
        rows = await self.counts(i.user.id)
        if not rows:
            return await i.response.send_message("There is nothing to delete.", ephemeral=True)
        await i.response.send_message("⚠️ **This permanently deletes:**\n" + "\n".join(rows) + "\n\nModeration records, if any, are kept. Continue?",
                                      view=Confirm(self.bot, i.user.id), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Privacy(bot))
