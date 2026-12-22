"""Personal vocabulary notebook with spaced repetition (Leitner boxes) and a 'Save word' button on the daily word."""
from __future__ import annotations

import time

import discord
from discord import app_commands
from discord.ext import commands

BOX_DAYS = [0, 1, 3, 7, 14, 30]    # days until the next review for boxes 0..5
MAX_WORDS = 500


class SaveView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Save word", emoji="📓", style=discord.ButtonStyle.primary, custom_id="vocab:save")
    async def save(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        if not i.message.embeds:
            return await i.response.send_message("I can't read this word.", ephemeral=True)
        e = i.message.embeds[0]
        word = (e.title or "").split("·", 1)[-1].strip()
        first = (e.description or "").split("\n", 1)[0]
        meaning = first.split("·", 1)[-1].strip()
        msg = await i.client.get_cog("Vocab").add(i.user.id, word, meaning)
        await i.response.send_message(msg, ephemeral=True)


class QuizView(discord.ui.View):
    """One review session, private to the member."""

    def __init__(self, cog: "Vocab", user_id: int, rows: list) -> None:
        super().__init__(timeout=600)
        self.cog, self.user_id, self.rows, self.n, self.shown, self.right = cog, user_id, rows, 0, False, 0
        self.sync()

    def current(self):
        return self.rows[self.n]

    def sync(self) -> None:
        self.clear_items()
        if self.n >= len(self.rows):
            return
        if not self.shown:
            b = discord.ui.Button(label="Show meaning", style=discord.ButtonStyle.primary)
            b.callback = self.reveal
            self.add_item(b)
        else:
            for label, ok, style in (("I forgot", False, discord.ButtonStyle.danger), ("I knew it", True, discord.ButtonStyle.success)):
                b = discord.ui.Button(label=label, style=style)
                b.callback = self.grade(ok)
                self.add_item(b)

    def embed(self) -> discord.Embed:
        if self.n >= len(self.rows):
            return discord.Embed(title="📓  Review finished", color=0x57F287,
                                 description=f"You knew **{self.right}** of **{len(self.rows)}**. Words you knew come back later, the others tomorrow.")
        r = self.current()
        e = discord.Embed(title=f"📓  Word {self.n + 1} of {len(self.rows)}", color=0x14B8A6, description=f"# {r['word']}")
        if self.shown:
            e.add_field(name="Meaning", value=r["meaning"] or "No meaning saved. Look it up and add it with `/vocab add`.")
        else:
            e.set_footer(text="Try to recall the meaning first, then press the button.")
        return e

    async def interaction_check(self, i: discord.Interaction) -> bool:
        return i.user.id == self.user_id

    async def reveal(self, i: discord.Interaction) -> None:
        self.shown = True
        self.sync()
        await i.response.edit_message(embed=self.embed(), view=self)

    def grade(self, ok: bool):
        async def cb(i: discord.Interaction) -> None:
            r = self.current()
            box = min(r["box"] + 1, len(BOX_DAYS) - 1) if ok else 0
            due = int(time.time()) + (BOX_DAYS[box] if ok else 1) * 86400
            await self.cog.bot.db.run("UPDATE vocab SET box=?, due=? WHERE user_id=? AND word=?", box, due, self.user_id, r["word"])
            self.right += 1 if ok else 0
            self.n += 1
            self.shown = False
            self.sync()
            await i.response.edit_message(embed=self.embed(), view=self if self.n < len(self.rows) else None)
        return cb


class Vocab(commands.Cog):
    vocab = app_commands.Group(name="vocab", description="Your personal vocabulary notebook", guild_only=True)

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def add(self, user_id: int, word: str, meaning: str = "") -> str:
        word = word.strip().lower()[:60]
        if not word:
            return "Type a word to save."
        n = (await self.bot.db.one("SELECT COUNT(*) c FROM vocab WHERE user_id=?", user_id))["c"]
        have = await self.bot.db.one("SELECT 1 FROM vocab WHERE user_id=? AND word=?", user_id, word)
        if have:
            if meaning:
                await self.bot.db.run("UPDATE vocab SET meaning=? WHERE user_id=? AND word=?", meaning[:300], user_id, word)
                return f"✏️ Updated **{word}**."
            return f"**{word}** is already in your notebook."
        if n >= MAX_WORDS:
            return f"Your notebook is full ({MAX_WORDS} words). Remove some with `/vocab remove`."
        now = int(time.time())
        await self.bot.db.run("INSERT INTO vocab VALUES(?,?,?,0,?,?)", user_id, word, meaning[:300], now, now)
        return f"📓 Saved **{word}**. Review it any time with `/vocab quiz`."

    @vocab.command(name="add", description="Save a word")
    async def add_cmd(self, i: discord.Interaction, word: app_commands.Range[str, 1, 60],
                      meaning: app_commands.Range[str, 0, 300] = "") -> None:
        await i.response.send_message(await self.add(i.user.id, word, meaning), ephemeral=True)

    @vocab.command(name="list", description="Your saved words")
    async def list_cmd(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT * FROM vocab WHERE user_id=? ORDER BY created DESC LIMIT 40", i.user.id)
        total = (await self.bot.db.one("SELECT COUNT(*) c FROM vocab WHERE user_id=?", i.user.id))["c"]
        if not rows:
            return await i.response.send_message("Your notebook is empty. Press **Save word** on the daily word or use `/vocab add`.", ephemeral=True)
        now = int(time.time())
        lines = [f"{'🟢' if r['box'] >= 4 else '🟡' if r['box'] >= 2 else '🔴'} **{r['word']}**" + (f" · {r['meaning'][:70]}" if r["meaning"] else "")
                 + (" · due" if r["due"] <= now else "") for r in rows]
        await i.response.send_message(f"📓 **Your words** ({total})\n" + "\n".join(lines), ephemeral=True)

    @vocab.command(name="remove", description="Delete a saved word")
    async def remove(self, i: discord.Interaction, word: app_commands.Range[str, 1, 60]) -> None:
        await self.bot.db.run("DELETE FROM vocab WHERE user_id=? AND word=?", i.user.id, word.strip().lower())
        await i.response.send_message(f"🗑️ Removed **{word.strip().lower()}** (if it was there).", ephemeral=True)

    @vocab.command(name="quiz", description="Review the words that are due")
    async def quiz(self, i: discord.Interaction) -> None:
        rows = await self.bot.db.all("SELECT * FROM vocab WHERE user_id=? AND due<=? ORDER BY box, due LIMIT 10", i.user.id, int(time.time()))
        if not rows:
            return await i.response.send_message("🎉 Nothing is due right now. Come back later or save more words.", ephemeral=True)
        v = QuizView(self, i.user.id, rows)
        await i.response.send_message(embed=v.embed(), view=v, ephemeral=True)


def persistent_views() -> list[discord.ui.View]:
    return [SaveView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Vocab(bot))
