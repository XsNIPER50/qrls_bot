import os
import unittest
from unittest.mock import patch

from utils.website_teams import TeamInfoAPIError, WebsiteTeamsClient


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def json(self):
        return self.body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def get(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return self.responses.pop(0)


class WebsiteTeamsClientTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "QRLS_WEBSITE_BASE_URL": "https://qrls.example/",
                "QRLS_BOT_API_SECRET": "test-secret",
            },
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()

    async def test_list_teams_uses_authenticated_endpoint(self):
        session = FakeSession(
            [FakeResponse(200, {"teams": [{"id": "one", "name": "Astro"}]})]
        )
        teams = await WebsiteTeamsClient(session=session).list_teams()
        self.assertEqual(teams[0]["name"], "Astro")
        url, kwargs = session.requests[0]
        self.assertEqual(url, "https://qrls.example/api/bot/teams")
        self.assertIsNone(kwargs["params"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-secret")

    async def test_get_team_sends_team_name(self):
        session = FakeSession(
            [
                FakeResponse(
                    200,
                    {
                        "team": {"name": "Astro"},
                        "players": [{"name": "Player"}],
                    },
                )
            ]
        )
        result = await WebsiteTeamsClient(session=session).get_team("Astro")
        self.assertEqual(result["team"]["name"], "Astro")
        self.assertEqual(session.requests[0][1]["params"], {"team": "Astro"})

    async def test_api_error_is_forwarded(self):
        session = FakeSession([FakeResponse(404, {"error": "Team not found."})])
        with self.assertRaises(TeamInfoAPIError) as raised:
            await WebsiteTeamsClient(session=session).get_team("Missing")
        self.assertEqual(raised.exception.status, 404)
        self.assertEqual(str(raised.exception), "Team not found.")


if __name__ == "__main__":
    unittest.main()
