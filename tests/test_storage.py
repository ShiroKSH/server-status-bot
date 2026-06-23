from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from server_status_bot.storage import MonitorStore


class StorageTests(unittest.TestCase):
    def test_points_and_meta_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = MonitorStore(Path(tmp) / "monitor.db")
            store.setup()

            now = int(time.time())
            store.save_point(now, 12)
            store.set_meta("status_message_id", "42")

            self.assertEqual(store.points_since(60), [(now, 12)])
            self.assertEqual(store.get_meta("status_message_id"), "42")


if __name__ == "__main__":
    unittest.main()
