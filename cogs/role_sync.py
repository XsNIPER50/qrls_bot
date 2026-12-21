"""Background delivery of Discord role changes committed by the QRLS website."""

import asyncio
import logging
import os

import discord
from discord.ext import commands, tasks

from utils.website_roles import RoleSyncAPIError, WebsiteRolesClient

logger = logging.getLogger("qrls.role_sync")


def env_int(name: str) -> int:
    try:
        return int(os.getenv(name, "0"))
    except ValueError:
        return 0


def poll_seconds() -> float:
    try:
        return max(2.0, float(os.getenv("QRLS_ROLE_SYNC_POLL_SECONDS", "10")))
    except ValueError:
        return 10.0


def required_text(job: dict, key: str) -> str:
    value = job.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Role-sync job is missing {key}.")
    return value.strip()


def role_ids(job: dict, plural_key: str, singular_key: str) -> list[int]:
    values = job.get(plural_key)
    if values is None:
        value = job.get(singular_key)
        values = [value] if value else []
    if not isinstance(values, list):
        raise ValueError(f"Role-sync job {plural_key} must be a list or null.")
    try:
        return list(dict.fromkeys(int(value) for value in values if value))
    except (TypeError, ValueError) as error:
        raise ValueError(f"Role-sync job {plural_key} contains an invalid role ID.") from error


class RoleSync(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.website = WebsiteRolesClient()
        self.guild_id = env_int("GUILD_ID")
        self.transactions_channel_id = env_int("TRANSACTIONS_CHANNEL_ID")
        self._poll_lock = asyncio.Lock()
        self._pending_completion: str | None = None

    async def cog_load(self) -> None:
        self.poll_role_sync.change_interval(seconds=poll_seconds())
        if not self.poll_role_sync.is_running():
            self.poll_role_sync.start()

    def cog_unload(self) -> None:
        self.poll_role_sync.cancel()

    async def apply(self, job: dict) -> None:
        if not self.guild_id:
            raise RuntimeError("GUILD_ID is missing or invalid.")
        guild = self.bot.get_guild(self.guild_id)
        if guild is None:
            raise RuntimeError("Configured Discord guild is unavailable.")

        member_id = int(required_text(job, "discord_user_id"))
        member = guild.get_member(member_id)
        if member is None:
            member = await guild.fetch_member(member_id)

        nickname = job.get("nickname")
        notification_message = job.get("notification_message")
        remove_ids = role_ids(job, "remove_role_ids", "remove_role_id")
        add_ids = role_ids(job, "add_role_ids", "add_role_id")
        if nickname is not None:
            if not isinstance(nickname, str):
                raise ValueError("Role-sync nickname must be a string or null.")
            if len(nickname) > 32:
                raise ValueError("Role-sync nickname exceeds Discord's 32-character limit.")
        if notification_message is not None:
            if not isinstance(notification_message, str) or not notification_message.strip():
                raise ValueError("Role-sync notification must be a non-empty string or null.")
            if len(notification_message) > 1000:
                raise ValueError("Role-sync notification exceeds the 1000-character limit.")
            if not self.transactions_channel_id:
                raise RuntimeError("TRANSACTIONS_CHANNEL_ID is missing or invalid.")

        remove_roles = []
        for role_id in remove_ids:
            role = guild.get_role(role_id)
            if role is None:
                raise RuntimeError(f"Discord role {role_id} was not found.")
            if role in member.roles:
                remove_roles.append(role)

        add_roles = []
        for role_id in add_ids:
            role = guild.get_role(role_id)
            if role is None:
                raise RuntimeError(f"Discord role {role_id} was not found.")
            if role not in member.roles:
                add_roles.append(role)

        if remove_roles:
            await member.remove_roles(*remove_roles, reason="QRLS website role-sync job")
        if add_roles:
            await member.add_roles(*add_roles, reason="QRLS website role-sync job")

        if nickname is not None:
            await member.edit(nick=nickname, reason="QRLS approved player name change")

        if notification_message is not None:
            channel = self.bot.get_channel(self.transactions_channel_id)
            if not isinstance(channel, discord.TextChannel):
                raise RuntimeError(
                    "TRANSACTIONS_CHANNEL_ID does not resolve to a text channel."
                )
            await channel.send(
                notification_message.strip(),
                allowed_mentions=discord.AllowedMentions(
                    users=True,
                    roles=True,
                    everyone=False,
                ),
            )

    async def _poll_once(self) -> None:
        if self._pending_completion:
            job_id = self._pending_completion
            await self.website.complete(job_id)
            self._pending_completion = None
            logger.info("Acknowledged Discord role-sync job %s", job_id)
            return

        job = await self.website.claim()
        if job is None:
            return
        job_id = required_text(job, "id")
        try:
            await self.apply(job)
        except Exception as error:
            safe_error = f"{type(error).__name__}: {error}"
            logger.exception("Discord role-sync job %s failed", job_id)
            try:
                await self.website.fail(job_id, safe_error)
                logger.info("Reported Discord role-sync job %s failure", job_id)
            except RoleSyncAPIError:
                logger.exception("Could not report Discord role-sync job %s failure", job_id)
            return

        self._pending_completion = job_id
        await self.website.complete(job_id)
        self._pending_completion = None
        logger.info("Applied and acknowledged Discord role-sync job %s", job_id)

    async def poll_once(self) -> None:
        if self._poll_lock.locked():
            return
        async with self._poll_lock:
            await self._poll_once()

    @tasks.loop(seconds=10.0)
    async def poll_role_sync(self) -> None:
        try:
            await self.poll_once()
        except Exception:
            logger.exception("Discord role-sync poll failed")

    @poll_role_sync.before_loop
    async def before_poll_role_sync(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleSync(bot))
