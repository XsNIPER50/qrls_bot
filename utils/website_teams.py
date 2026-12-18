"""Authenticated client for current QRLS team and roster information."""

import os
from dataclasses import dataclass
from typing import Any, Optional

import aiohttp


@dataclass
class TeamInfoAPIError(Exception):
    message: str
    status: Optional[int] = None

    def __str__(self) -> str:
        return self.message


class WebsiteTeamsClient:
    def __init__(self, *, session: Any = None):
        self.base_url = os.getenv("QRLS_WEBSITE_BASE_URL", "").strip().rstrip("/")
        self.secret = os.getenv("QRLS_BOT_API_SECRET", "").strip()
        self.session = session

    def validate_config(self) -> None:
        if not self.base_url or not self.secret:
            raise TeamInfoAPIError(
                "Website team information is not configured on the bot."
            )

    async def _request(self, params: dict | None = None) -> dict:
        self.validate_config()
        headers = {
            "Authorization": f"Bearer {self.secret}",
            "Accept": "application/json",
        }
        timeout = aiohttp.ClientTimeout(total=15)

        async def perform(session: Any) -> dict:
            async with session.get(
                f"{self.base_url}/api/bot/teams",
                params=params,
                headers=headers,
                timeout=timeout,
            ) as response:
                try:
                    body = await response.json()
                except (aiohttp.ContentTypeError, ValueError):
                    body = {}
                if response.status >= 400:
                    message = body.get("error") if isinstance(body, dict) else None
                    raise TeamInfoAPIError(
                        message or "Website team information request failed.",
                        response.status,
                    )
                if not isinstance(body, dict):
                    raise TeamInfoAPIError(
                        "Website team information returned an invalid response."
                    )
                return body

        if self.session is not None:
            return await perform(self.session)
        async with aiohttp.ClientSession() as session:
            return await perform(session)

    async def list_teams(self) -> list[dict]:
        body = await self._request()
        teams = body.get("teams")
        if not isinstance(teams, list):
            raise TeamInfoAPIError("Website returned an invalid team list.")
        return [team for team in teams if isinstance(team, dict)]

    async def get_team(self, team_name: str) -> dict:
        body = await self._request({"team": team_name})
        if not isinstance(body.get("team"), dict) or not isinstance(
            body.get("players"), list
        ):
            raise TeamInfoAPIError("Website returned incomplete team information.")
        return body
