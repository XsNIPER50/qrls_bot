"""Supabase-authoritative weekly waiver claims."""
import logging
import os
import discord
from discord import Interaction, app_commands
from discord.ext import commands
from utils.website_waivers import WaiverAPIError, WebsiteWaiverClient

logger = logging.getLogger("qrls.waiverclaim")

def env_int(name: str) -> int:
    try: return int(os.getenv(name, "0"))
    except ValueError: return 0

class WaiverClaim(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.website = WebsiteWaiverClient()
        self.transactions_category_id = env_int("TRANSACTIONS_CATEGORY_ID")
        self.transactions_channel_id = env_int("TRANSACTIONS_CHANNEL_ID")

    async def command_channel(self, interaction: Interaction) -> discord.TextChannel | None:
        channel = interaction.channel
        base = channel.parent if isinstance(channel, discord.Thread) else channel
        if not isinstance(base, discord.TextChannel):
            await interaction.followup.send("This command must be used in a text channel.", ephemeral=True)
            return None
        if not self.transactions_category_id or base.category_id != self.transactions_category_id:
            await interaction.followup.send("This command can only be used in the Transactions category.", ephemeral=True)
            return None
        return base

    @app_commands.command(name="waiverclaim", description="Place a weekly waiver claim")
    @app_commands.describe(player="Player you want from waivers", drop_player="Player dropped only if the claim wins")
    @app_commands.guild_only()
    async def waiverclaim(self, interaction: Interaction, player: discord.Member, drop_player: discord.Member):
        await interaction.response.defer(ephemeral=True)
        origin = await self.command_channel(interaction)
        if origin is None: return
        if player.id == drop_player.id:
            await interaction.followup.send("Choose two different players.", ephemeral=True)
            return
        try:
            result = await self.website.create_claim(actor_id=interaction.user.id, target_id=player.id, drop_id=drop_player.id)
        except WaiverAPIError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        public = self.bot.get_channel(self.transactions_channel_id)
        if not isinstance(public, discord.TextChannel):
            logger.error("Claim committed but transactions channel is unavailable: %s", result["claimId"])
            await interaction.followup.send("Your claim was saved, but its public notice failed. Please notify an administrator.", ephemeral=True)
            return
        allowed = discord.AllowedMentions(users=True, roles=False, everyone=False)
        await public.send(f"A claim has been placed on <@{result['target']['discordId']}>.", allowed_mentions=allowed)
        closes = int(discord.utils.parse_time(result["closesAt"]).timestamp())
        await origin.send(
            f"Waiver claim {result['claimNumber']} saved for {interaction.user.mention}.\n"
            f"Requested: <@{result['target']['discordId']}>\n"
            f"Conditional drop: <@{result['drop']['discordId']}>\nClaims close: <t:{closes}:F>",
            allowed_mentions=allowed,
        )
        await interaction.followup.send(f"Claim {result['claimNumber']} was saved. The conditional drop only occurs if the claim wins.", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(WaiverClaim(bot))
