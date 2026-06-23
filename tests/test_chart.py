from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from server_status_bot.chart import render_chart


class ChartTests(unittest.TestCase):
    def test_render_chart_creates_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outfile = Path(tmp) / "status.png"
            render_chart([], "Test Server", 0.0, ZoneInfo("Europe/Moscow"), outfile)
            self.assertTrue(outfile.exists())
            self.assertGreater(outfile.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
