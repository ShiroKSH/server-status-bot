from __future__ import annotations

import unittest

from server_status_bot.server_query import parse_addr


class ServerQueryTests(unittest.TestCase):
    def test_parse_addr_default_port(self) -> None:
        self.assertEqual(parse_addr("127.0.0.1"), ("127.0.0.1", 27015))

    def test_parse_addr_custom_port(self) -> None:
        self.assertEqual(parse_addr("game.example.com:27016"), ("game.example.com", 27016))

    def test_parse_addr_bad_port(self) -> None:
        with self.assertRaises(ValueError):
            parse_addr("game.example.com:nope")


if __name__ == "__main__":
    unittest.main()
