"""Band-score claims: member submits with proof, staff approve, Achiever role + public celebration."""
from __future__ import annotations

import logging
import math
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.channels import find, post
from core.perms import MODS, TEACH, has_any

log = logging.getLogger("ielts-bot")

ACHIEVERS = ((9.0, "Band 9 Achiever"), (8.0, "Band 8+ Achiever"), (7.0, "Band 7+ Achiever"), (6.0, "Band 6+ Achiever"))
ACH_NAMES = {n for _, n in ACHIEVERS}


def overall(scores: list[float]) -> float:
    """Official rule: mean of the four skills, rounded to the nearest half band (.25 up to .5, .75 up to the next whole)."""
    return math.floor(sum(scores) / 4 * 2 + 0.5 + 1e-9) / 2


def achiever_for(band: float) -> str | None:
    return next((name for lo, name in ACHIEVERS if band >= lo), None)


def is_half(x: float) -> bool:
    return (x * 2) == int(x * 2)


class DecideView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def _go(self, i: discord.Interaction, approve: bool) -> None:
        if not has_any(i.user, MODS | TEACH):
            return await i.response.send_message("🔒 Only staff can review score claims.", ephemeral=True)
        row = await i.client.db.one("SELECT * FROM scoreclaims WHERE msg_id=?", i.message.id)
        if row is None or row["status"] != "pending":
            return await i.response.send_message("This claim was already reviewed.", ephemeral=True)
        await i.client.get_cog("Scores").decide(i, row, approve)

    @discord.ui.button(label="Approve", emoji="✅", style=discord.ButtonStyle.success, custom_id="ielts:score:approve")
    async def approve(self, i: discord.Interaction, b: discord.ui.Button) -> None:
        await self._go(i, True)

    @discord.ui.button(label="Reject", emoji="❌", style=discord.ButtonStyle.danger, custom_id="ielts:score:reject")
    async def reject(self, i: discord.Interaction, b: discord.ui.Button) -> None:
        await self._go(i, False)


class Scores(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def post_info(self, guild: discord.Guild):
        e = discord.Embed(
            title="🏅  Share your IELTS result",
            description=("Passed your test? Celebrate with the community and earn an **Achiever** role!\n\n"
                         "**How**\n1. Type `/scoreclaim` in the **bot-commands** channel and fill in your four scores and overall band\n"
                         "2. Attach a photo or screenshot of your Test Report Form\n"
                         "3. A staff member checks it and approves it\n\n"
                         "🔒 **Privacy:** cover your candidate number, ID number, date of birth and photo before "
                         "uploading. Staff only need to see the scores and your name. The proof is deleted from the "
                         "review channel once it has been checked, and it is **never** posted publicly.\n\n"
                         "**Roles:** Band 6+ · 7+ · 8+ · 9 Achiever. Honest results only. Faking one means a ban."),
            color=0xF59E0B)
        return await post(guild, "score-announcements", embed=e)

    @app_commands.command(name="scoreclaim", description="Claim an Achiever role by sharing your IELTS result (needs proof)")
    @app_commands.describe(overall_band="Your overall band", listening="Listening", reading="Reading", writing="Writing",
                           speaking="Speaking", proof="Photo of your Test Report Form (hide ID numbers!)")
    @app_commands.choices(test=[app_commands.Choice(name="Academic", value="Academic"),
                                app_commands.Choice(name="General Training", value="General Training")])
    @app_commands.guild_only()
    async def scoreclaim(self, i: discord.Interaction, overall_band: app_commands.Range[float, 0, 9],
                         listening: app_commands.Range[float, 0, 9], reading: app_commands.Range[float, 0, 9],
                         writing: app_commands.Range[float, 0, 9], speaking: app_commands.Range[float, 0, 9],
                         proof: discord.Attachment, test: app_commands.Choice[str] | None = None) -> None:
        vals = [overall_band, listening, reading, writing, speaking]
        if not all(is_half(v) for v in vals):
            return await i.response.send_message("⚠️ Scores are in whole or half bands, e.g. `6.5`.", ephemeral=True)
        if overall_band < 6:
            return await i.response.send_message("Achiever roles start at **Band 6**. Keep going, you'll get there! 💪",
                                                 ephemeral=True)
        if not (proof.content_type or "").startswith("image/"):
            return await i.response.send_message("⚠️ The proof must be an image (photo or screenshot).", ephemeral=True)
        if await self.bot.db.one("SELECT 1 FROM scoreclaims WHERE guild_id=? AND user_id=? AND status='pending'",
                                 i.guild.id, i.user.id):
            return await i.response.send_message("You already have a claim waiting for review. 🙂", ephemeral=True)
        review = find(i.guild, "mod-chat")
        if review is None:
            return await i.response.send_message("⚠️ The review channel doesn't exist yet. Ask an admin.", ephemeral=True)
        await i.response.defer(ephemeral=True)
        expected = overall([listening, reading, writing, speaking])
        file = await proof.to_file()
        e = discord.Embed(title="🏅  Score claim", color=0xF59E0B, timestamp=discord.utils.utcnow(),
                          description=f"{i.user.mention} (`{i.user.id}`) · {test.value if test else 'type not given'}")
        e.add_field(name="Claimed overall", value=f"**{overall_band:g}**")
        e.add_field(name="L / R / W / S", value=f"{listening:g} / {reading:g} / {writing:g} / {speaking:g}")
        e.add_field(name="Maths check", value=("✅ matches the four skills" if expected == overall_band
                                                else f"⚠️ four skills give **{expected:g}**, not {overall_band:g}"))
        e.add_field(name="Reviewer checklist", inline=False,
                    value="• Name and test date are visible\n• Scores match what was typed\n• Image isn't edited or cropped oddly")
        e.set_image(url=f"attachment://{file.filename}")
        try:
            msg = await review.send(embed=e, file=file, view=DecideView())
        except discord.HTTPException as ex:
            return await i.followup.send(f"⚠️ Couldn't submit: {ex.text}")
        await self.bot.db.run("INSERT INTO scoreclaims(guild_id,user_id,overall,msg_id,created) VALUES(?,?,?,?,?)",
                              i.guild.id, i.user.id, overall_band, msg.id, int(time.time()))
        await i.followup.send("✅ Sent for review. You'll get a DM once a staff member has checked it.")

    async def decide(self, i: discord.Interaction, row, approve: bool) -> None:
        await i.response.defer(ephemeral=True)
        await self.bot.db.run("UPDATE scoreclaims SET status=?, decided_by=? WHERE id=?",
                              "approved" if approve else "rejected", i.user.id, row["id"])
        member, band = i.guild.get_member(row["user_id"]), row["overall"]
        given = None
        if approve and member:
            given = achiever_for(band)
            target = discord.utils.get(i.guild.roles, name=given) if given else None
            try:
                stale = [r for r in member.roles if r.name in ACH_NAMES and r != target]
                if stale:
                    await member.remove_roles(*stale, reason="Score claim")
                if target:
                    await member.add_roles(target, reason=f"Score claim approved by {i.user}")
            except discord.HTTPException:
                given = f"{given} (⚠️ couldn't assign, check my role position)"
        # update the review message and remove the proof image (privacy)
        try:
            e = i.message.embeds[0]
            e.color = 0x57F287 if approve else 0xEF4444
            e.set_image(url=None)
            e.set_footer(text=f"{'Approved' if approve else 'Rejected'} by {i.user.display_name} · proof deleted")
            await i.message.edit(embed=e, attachments=[], view=None)
        except (discord.HTTPException, IndexError):
            pass
        if approve and member:
            pub = discord.Embed(title="🎉  New achievement!", color=0xFFD700,
                                description=f"{member.mention} scored **Band {band:g}** overall in IELTS!"
                                            + (f"\nThey've earned the **{given}** role. 🏅" if given else ""))
            pub.set_thumbnail(url=member.display_avatar.url)
            pub.set_footer(text="Verified by our staff · congratulations!")
            await post(i.guild, "score-announcements", embed=pub,
                       allowed_mentions=discord.AllowedMentions(users=[member]))
            levels = self.bot.get_cog("Levels")
            if levels:
                await levels.add_xp(member, 100)
        user = member or self.bot.get_user(row["user_id"])
        if user:
            try:
                await user.send(f"🎉 Your score claim in **{i.guild.name}** was approved. Congratulations!" if approve
                                else f"Your score claim in **{i.guild.name}** couldn't be verified. Please re-submit with "
                                     "a clearer image of your Test Report Form, or open a ticket if you need help.")
            except discord.HTTPException:
                pass
        await i.followup.send("✅ Approved." if approve else "❌ Rejected.")


def persistent_views() -> list[discord.ui.View]:
    return [DecideView()]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Scores(bot))
