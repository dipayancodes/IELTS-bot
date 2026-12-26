"""Band score tools: overall calculator, raw-score converter, 'what do I need?' and a panel with a button."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from cogs.scores import overall
from core.cardkit import reply
from core.channels import find

def valid_skill(text: str) -> float | None:
    try:
        v = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return v if 0 <= v <= 9 and v * 2 == int(v * 2) else None


# (minimum raw score out of 40, band), highest first. Official conversions vary slightly between test versions.
LISTENING = ((39, 9), (37, 8.5), (35, 8), (32, 7.5), (30, 7), (26, 6.5), (23, 6), (18, 5.5), (16, 5), (13, 4.5), (10, 4), (8, 3.5), (6, 3), (4, 2.5))
ACADEMIC = ((39, 9), (37, 8.5), (35, 8), (33, 7.5), (30, 7), (27, 6.5), (23, 6), (19, 5.5), (15, 5), (13, 4.5), (10, 4), (8, 3.5), (6, 3), (4, 2.5))
GENERAL = ((40, 9), (39, 8.5), (37, 8), (36, 7.5), (34, 7), (32, 6.5), (30, 6), (27, 5.5), (23, 5), (19, 4.5), (15, 4), (12, 3.5), (9, 3), (6, 2.5))
TABLES = {"listening": LISTENING, "academic": ACADEMIC, "general": GENERAL}


def to_band(kind: str, raw: int) -> float:
    return next((b for lo, b in TABLES[kind] if raw >= lo), 2.0)


def needed(three: list[float], target: float) -> float | None:
    """Lowest 4th skill score that gives `target` overall, or None if impossible."""
    for s in [x / 2 for x in range(0, 19)]:
        if overall([*three, s]) >= target:
            return s
    return None


async def send_band(i: discord.Interaction, vals: list[float]) -> None:
    avg = sum(vals) / 4
    await reply(i, "band", {"overall": f"{overall(vals):g}", "scores": [f"{v:g}" for v in vals],
                            "note": f"Average {avg:g}, rounded to the nearest half band"}, summary(*vals), ephemeral=True)


def summary(l: float, r: float, w: float, s: float) -> discord.Embed:
    o = overall([l, r, w, s])
    e = discord.Embed(title=f"🧮  Overall band {o:g}", color=0x57F287)
    e.description = f"Listening **{l:g}** · Reading **{r:g}** · Writing **{w:g}** · Speaking **{s:g}**\nAverage {((l + r + w + s) / 4):.3f}, rounded to the nearest half band."
    e.set_footer(text="IELTS rounds .25 up to .5 and .75 up to the next whole band.")
    return e


class CalcModal(discord.ui.Modal, title="Overall band calculator"):
    l = discord.ui.TextInput(label="Listening", max_length=3, placeholder="7.0")
    r = discord.ui.TextInput(label="Reading", max_length=3, placeholder="6.5")
    w = discord.ui.TextInput(label="Writing", max_length=3, placeholder="6.0")
    s = discord.ui.TextInput(label="Speaking", max_length=3, placeholder="6.5")

    async def on_submit(self, i: discord.Interaction) -> None:
        vals = [valid_skill(x.value) for x in (self.l, self.r, self.w, self.s)]
        if None in vals:
            return await i.response.send_message("Each score must be from 0 to 9 in steps of 0.5.", ephemeral=True)
        await send_band(i, vals)


class CalcView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Calculate my overall band", emoji="🧮", style=discord.ButtonStyle.primary, custom_id="band:calc")
    async def calc(self, i: discord.Interaction, _b: discord.ui.Button) -> None:
        await i.response.send_modal(CalcModal())


class Band(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="band", description="Work out your overall IELTS band")
    @app_commands.describe(listening="0-9", reading="0-9", writing="0-9", speaking="0-9")
    async def band(self, i: discord.Interaction, listening: app_commands.Range[float, 0, 9], reading: app_commands.Range[float, 0, 9],
                   writing: app_commands.Range[float, 0, 9], speaking: app_commands.Range[float, 0, 9]) -> None:
        vals = [listening, reading, writing, speaking]
        if any(v * 2 != int(v * 2) for v in vals):
            return await i.response.send_message("Scores come in half bands only (6, 6.5, 7...).", ephemeral=True)
        await send_band(i, vals)

    @app_commands.command(name="rawscore", description="Convert a raw score out of 40 to a band (approximate)")
    @app_commands.choices(test=[app_commands.Choice(name="Listening", value="listening"),
                                app_commands.Choice(name="Academic Reading", value="academic"),
                                app_commands.Choice(name="General Training Reading", value="general")])
    async def rawscore(self, i: discord.Interaction, test: app_commands.Choice[str], correct: app_commands.Range[int, 0, 40]) -> None:
        b = to_band(test.value, correct)
        await i.response.send_message(
            f"**{test.name}**: {correct}/40 is about **band {b:g}**.\n-# Conversion tables differ a little between test versions, so treat this as a close estimate.",
            ephemeral=True)

    @app_commands.command(name="bandneeded", description="What do I need in my last skill to reach my target overall?")
    @app_commands.describe(missing="The skill you haven't got yet")
    @app_commands.choices(missing=[app_commands.Choice(name=n, value=n) for n in ("Listening", "Reading", "Writing", "Speaking")])
    async def bandneeded(self, i: discord.Interaction, target: app_commands.Range[float, 1, 9], score_1: app_commands.Range[float, 0, 9],
                         score_2: app_commands.Range[float, 0, 9], score_3: app_commands.Range[float, 0, 9],
                         missing: app_commands.Choice[str]) -> None:
        three = [score_1, score_2, score_3]
        if any(v * 2 != int(v * 2) for v in [*three, target]):
            return await i.response.send_message("Use half bands only (6, 6.5, 7...).", ephemeral=True)
        n = needed(three, target)
        if n is None:
            msg = f"With those scores even a 9 in {missing.name} would not reach **{target:g}** overall."
        elif n == 0:
            msg = f"You already reach **{target:g}** overall whatever you score in {missing.name}."
        else:
            msg = f"You need at least **{n:g}** in **{missing.name}** to reach **{target:g}** overall."
        await i.response.send_message(msg, ephemeral=True)

    async def post_panel(self, guild: discord.Guild):
        ch = find(guild, "band-score-calculator")
        if not isinstance(ch, discord.TextChannel):
            return None
        e = discord.Embed(title="🧮  IELTS Band Score Calculator", color=0x5865F2, description=(
            "Press the button to get your **overall band** from four skill scores.\n\n"
            "**Other tools**\n"
            "• `/band` – the same, as a command\n"
            "• `/rawscore` – turn your raw score (out of 40) into a band for Listening or Reading\n"
            "• `/bandneeded` – what you need in your last skill to hit your target\n\n"
            "Results are only visible to you."))
        e.set_footer(text="Official conversion tables vary slightly between tests. This is for practice, not an official result.")
        async for m in ch.history(limit=20):
            if m.author.id == self.bot.user.id:
                try:
                    await m.delete()
                except discord.HTTPException:
                    pass
        await ch.send(embed=e, view=CalcView())
        return ch


def persistent_views() -> list[discord.ui.View]:
    return [CalcView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Band(bot))
