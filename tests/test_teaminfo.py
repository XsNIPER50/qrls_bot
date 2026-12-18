import unittest

from cogs.teaminfo import DEFAULT_COLOR, _safe_color, build_team_embed


class TeamInfoEmbedTest(unittest.TestCase):
    def test_database_hex_color_and_roster_roles_are_rendered(self):
        embed = build_team_embed(
            {
                "team": {
                    "name": "Arctic Assassins",
                    "primary_color": "#00B9FE",
                    "logo_url": "https://example.com/logo.png",
                    "division_name": "Calculated Division",
                    "conference_name": "Alpha Conference",
                },
                "players": [
                    {
                        "name": "Captain",
                        "salary": 12.5,
                        "is_captain": True,
                        "is_playing": True,
                    },
                    {
                        "name": "Coach",
                        "salary": 9,
                        "is_captain": True,
                        "is_playing": False,
                    },
                ],
            }
        )
        self.assertEqual(embed.color.value, 0x00B9FE)
        self.assertIn("12.5 *(Playing Captain)*", embed.description)
        self.assertIn("9.0 *(Non-Playing Captain)*", embed.description)
        self.assertEqual(embed.fields[0].value, "Calculated Division · Alpha Conference")

    def test_invalid_color_uses_default(self):
        self.assertEqual(_safe_color("not-a-color"), DEFAULT_COLOR)


if __name__ == "__main__":
    unittest.main()
