from __future__ import annotations

import unittest

from server_status_bot.config import ConfigError, build_connect_url, load_settings


class ConfigTests(unittest.TestCase):
    def test_load_settings_defaults(self) -> None:
        settings = load_settings(
            {
                "DISCORD_TOKEN": "token",
                "DISCORD_CHANNEL_ID": "123",
            }
        )

        self.assertEqual(settings.server_addr, "127.0.0.1:27015")
        self.assertEqual(settings.poll_seconds, 60)
        self.assertEqual(settings.admin_key, "change-me")

    def test_missing_required_values(self) -> None:
        with self.assertRaises(ConfigError):
            load_settings({})

    def test_connect_url_templates(self) -> None:
        self.assertEqual(
            build_connect_url("https://x.test/r?ip={addr}", "1.2.3.4:27015"),
            "https://x.test/r?ip=1.2.3.4:27015",
        )
        self.assertEqual(
            build_connect_url("https://x.test/r", "1.2.3.4:27015"),
            "https://x.test/r?ip=1.2.3.4%3A27015",
        )


if __name__ == "__main__":
    unittest.main()
