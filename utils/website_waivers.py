"""Authenticated client for the QRLS website waiver API."""
import os
from dataclasses import dataclass
from typing import Any, Optional
import aiohttp

@dataclass
class WaiverAPIError(Exception):
    message: str
    status: Optional[int] = None
    def __str__(self) -> str: return self.message

class WebsiteWaiverClient:
    def __init__(self, *, session: Any = None):
        self.base_url = os.getenv("QRLS_WEBSITE_BASE_URL", "").strip().rstrip("/")
        self.secret = os.getenv("QRLS_BOT_API_SECRET", "").strip()
        self.session = session
    def validate_config(self) -> None:
        if not self.base_url or not self.secret:
            raise WaiverAPIError("Website waiver integration is not configured on the bot.")
    async def create_claim(self, *, actor_id: int, target_id: int, drop_id: int) -> dict:
        self.validate_config()
        headers = {"Authorization": f"Bearer {self.secret}", "Accept": "application/json"}
        payload = {"actorDiscordId": str(actor_id), "targetDiscordId": str(target_id), "dropDiscordId": str(drop_id)}
        timeout = aiohttp.ClientTimeout(total=20)
        async def perform(session: Any) -> dict:
            async with session.post(f"{self.base_url}/api/bot/waivers", json=payload, headers=headers, timeout=timeout) as response:
                try: body = await response.json()
                except (aiohttp.ContentTypeError, ValueError): body = {}
                if response.status >= 400:
                    raise WaiverAPIError(body.get("error", "Website waiver request failed."), response.status)
                if not isinstance(body, dict) or not body.get("claimId"):
                    raise WaiverAPIError("Website waiver API returned an invalid response.")
                return body
        if self.session is not None: return await perform(self.session)
        async with aiohttp.ClientSession() as session: return await perform(session)
