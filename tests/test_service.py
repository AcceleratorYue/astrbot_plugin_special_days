import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = ROOT.parent
if str(PLUGINS_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGINS_DIR))

from astrbot.core.star.plugin_service import PluginServiceRegistry
from astrbot.core.star.star import StarMetadata
from astrbot.core.utils.plugin_scope import plugin_scope

import astrbot_plugin_special_days.main as sd_main  # type: ignore


class SpecialDaysServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_provide_special_days_service(self) -> None:
        reg = PluginServiceRegistry()
        meta = StarMetadata(author="AcceleratorYue", name="astrbot_plugin_special_days", version=sd_main.VERSION)

        class FakeCtx:
            service = reg

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sd_main.StarTools, "get_data_dir", return_value=Path(tmp)):
                plugin = sd_main.SpecialDaysPlugin(FakeCtx(), {"holiday_auto_update": False})
                with plugin_scope(meta.plugin_id), reg._lifecycle(meta):
                    await plugin.initialize()
                h = await reg.require("acceleratoryue/astrbot_plugin_special_days", "special-days", timeout=0)
                matches = await h.today_matches("")
                self.assertIsInstance(matches, list)
                summary = await h.today_summary("")
                self.assertIsInstance(summary, str)
                solemn = await h.has_solemn_today("")
                self.assertIsInstance(solemn, bool)
                await plugin.terminate()


if __name__ == "__main__":
    unittest.main()
