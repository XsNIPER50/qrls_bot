"""Database-backed /teaminfo command."""

import logging
import time

import discord
from discord import Interaction, app_commands
from discord.ext import commands

from utils.global_cooldown import check_cooldown
from utils.website_teams import TeamInfoAPIError, WebsiteTeamsClient

DEFAULT_COLOR = 0x7289DA
logger = logging.getLogger("qrls.teaminfo")


async def _send(
    interaction: Interaction,
    content: str | None = None,
    *,
    embed: discord.Embed | None = None,
    ephemeral: bool = False,
):
    if interaction.response.is_done():
        return await interaction.followup.send(
            content=content,
            embed=embed,
            ephemeral=ephemeral,
        )
    return await interaction.response.send_message(
        content=content,
        embed=embed,
        ephemeral=ephemeral,
    )


def _safe_color(value: object) -> int:
    if not isinstance(value, (str, int)):
        return DEFAULT_COLOR
    try:
        if isinstance(value, int):
            color = value
        else:
            cleaned = value.strip().lower()
            if cleaned.startswith("#"):
                color = int(cleaned[1:], 16)
            elif cleaned.startswith("0x"):
                color = int(cleaned, 16)
            else:
                color = int(cleaned)
        return color if 0 <= color <= 0xFFFFFF else DEFAULT_COLOR
    except (TypeError, ValueError):
        return DEFAULT_COLOR


def _salary(value: object) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return "0.0"


def build_team_embed(payload: dict) -> discord.Embed:
    team = payload["team"]
    roster = []
    for player in payload["players"]:
        if player.get("is_captain"):
            role = (
                "Playing Captain"
                if player.get("is_playing")
                else "Non-Playing Captain"
            )
            prefix = "⭐ "
        else:
            role = "Player" if player.get("is_playing") else "Team Member"
            prefix = ""
        roster.append(
            f"• {prefix}**{player.get('name', 'Unknown')}** — "
            f"{_salary(player.get('salary'))} *({role})*"
        )

    alignment = " · ".join(
        value
        for value in [team.get("division_name"), team.get("conference_name")]
        if value
    )
    embed = discord.Embed(
        title=f"🏆 {team['name']}",
        description="\n".join(roster)
        if roster
        else "No players currently assigned to this team.",
        color=_safe_color(team.get("primary_color")),
    )
    if alignment:
        embed.add_field(name="Alignment", value=alignment, inline=False)
    logo = team.get("logo_url")
    if isinstance(logo, str) and logo.startswith("https://"):
        embed.set_thumbnail(url=logo)
        embed.set_author(name=team["name"], icon_url=logo)
    embed.set_footer(text="QRLS Team Information · Live database")
    return embed


class TeamInfo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.website = WebsiteTeamsClient()
        self._team_cache: list[dict] = []
        self._team_cache_expires = 0.0

    async def _teams(self) -> list[dict]:
        now = time.monotonic()
        if now >= self._team_cache_expires:
            self._team_cache = await self.website.list_teams()
            self._team_cache_expires = now + 300
        return self._team_cache

    @app_commands.command(
        name="teaminfo",
        description="Display current database information about a QRLS team.",
    )
    @app_commands.describe(team_name="Select a team")
    async def teaminfo(self, interaction: Interaction, team_name: str):
        if not await check_cooldown(interaction):
            return
        if not interaction.response.is_done():
            await interaction.response.defer()
        try:
            payload = await self.website.get_team(team_name)
            await _send(interaction, embed=build_team_embed(payload))
        except TeamInfoAPIError as error:
            await _send(interaction, f"❌ {error.message}", ephemeral=True)
        except Exception:
            logger.exception("Unexpected /teaminfo failure")
            await _send(
                interaction,
                "❌ Team information could not be loaded. Please try again.",
                ephemeral=True,
            )

    @teaminfo.autocomplete("team_name")
    async def team_name_autocomplete(self, interaction: Interaction, current: str):
        del interaction
        try:
            teams = await self._teams()
        except TeamInfoAPIError as error:
            logger.warning("Team autocomplete API failed: %s", error)
            return []
        needle = current.strip().lower()
        return [
            app_commands.Choice(name=team["name"], value=team["name"])
            for team in teams
            if isinstance(team.get("name"), str)
            and (not needle or needle in team["name"].lower())
        ][:25]


async def setup(bot):
    await bot.add_cog(TeamInfo(bot))
