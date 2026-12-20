import os
import unittest
from unittest.mock import patch

from utils.website_waivers import WaiverAPIError, WebsiteWaiverClient
from cogs.waiverclaim import WaiverClaim


class WaiverCommandNameTest(unittest.TestCase):
    def test_public_waiver_command_uses_final_name(self):
        self.assertEqual(WaiverClaim.waivers.name, "waivers")


class FakeResponse:
    def __init__(self, status, body):
        self.status, self.body = status, body
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def json(self): return self.body


class FakeSession:
    def __init__(self, response):
        self.response, self.requests = response, []
    def post(self, url, **kwargs):
        self.requests.append((url, kwargs))
        return self.response


class WebsiteWaiverClientTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {
            "QRLS_WEBSITE_BASE_URL": "https://qrls.example/",
            "QRLS_BOT_API_SECRET": "test-secret",
        })
        self.environment.start()
    def tearDown(self): self.environment.stop()

    async def test_claim_payload_contains_both_required_players(self):
        response = {"claimId": "claim", "claimNumber": 1}
        session = FakeSession(FakeResponse(200, response))
        result = await WebsiteWaiverClient(session=session).create_claim(
            actor_id=111111111111111, target_id=222222222222222, drop_id=333333333333333
        )
        self.assertEqual(result, response)
        url, request = session.requests[0]
        self.assertEqual(url, "https://qrls.example/api/bot/waivers")
        self.assertEqual(request["json"], {
            "actorDiscordId": "111111111111111",
            "targetDiscordId": "222222222222222",
            "dropDiscordId": "333333333333333",
        })
        self.assertEqual(request["headers"]["Authorization"], "Bearer test-secret")

    async def test_api_error_is_forwarded_to_captain(self):
        session = FakeSession(FakeResponse(409, {"error": "Your team already has two pending claims this week."}))
        with self.assertRaisesRegex(WaiverAPIError, "two pending claims"):
            await WebsiteWaiverClient(session=session).create_claim(
                actor_id=111111111111111, target_id=222222222222222, drop_id=333333333333333
            )


if __name__ == "__main__":
    unittest.main()
