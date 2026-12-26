import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGINS_DIR = ROOT.parent
if str(PLUGINS_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGINS_DIR))

try:
    from astrbot.core.star.plugin_service import PluginServiceRegistry
    from astrbot.core.star.star import StarMetadata
    from astrbot.core.utils.plugin_scope import plugin_scope
    import astrbot_plugin_special_days.main as sd_main  # type: ignore

    HAS_ASTRBOT = True
except ModuleNotFoundError:
    HAS_ASTRBOT = False


@unittest.skipUnless(HAS_ASTRBOT, "requires astrbot runtime package")
class SpecialDaysServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_provide_special_days_service_and_webui_delete_session_day(self) -> None:
        reg = PluginServiceRegistry()
        meta = StarMetadata(
            author="AcceleratorYue",
            name="astrbot_plugin_special_days",
            version="0.10.0",
        )
        registered_routes: dict[str, Any] = {}

        class FakeCtx:
            service = reg

            def register_web_api(self, route, handler, methods, desc):
                registered_routes[route] = handler

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sd_main.StarTools, "get_data_dir", return_value=Path(tmp)):
                plugin = sd_main.SpecialDaysPlugin(FakeCtx(), {"holiday_auto_update": False})
                with plugin_scope(meta.plugin_id), reg._lifecycle(meta):
                    await plugin.initialize()
                self.assertIn("/astrbot_plugin_special_days/webui/refresh-holidays", registered_routes)
                h = await reg.require(
                    "acceleratoryue/astrbot_plugin_special_days", "special-days", timeout=0
                )
                matches = await h.today_matches("")
                self.assertIsInstance(matches, list)
                summary = await h.today_summary("")
                self.assertIsInstance(summary, str)
                solemn = await h.has_solemn_today("")
                self.assertIsInstance(solemn, bool)
                upcoming = await h.upcoming_days(7, "")
                self.assertIsInstance(upcoming, list)

                # 回归：WebUI payload 必须可见并可操作会话级与停用项
                s_item = plugin.store.add(
                    name="旧生日", rule="10-17", scope_umo="napcat:GroupMessage:123", tone="celebration", enabled=False
                )
                payload = plugin._webui_payload()
                ids = [d["id"] for d in payload["all_days"]]
                self.assertIn(s_item["id"], ids)
                self.assertEqual(len(payload["session_days"]), 1)
                self.assertTrue(plugin.store.delete(s_item["id"], scope_umo=None))
                self.assertEqual(plugin._webui_payload()["all_days"], [])

                # 回归：LLM 工具清空描述与 celebration 语气
                class FakeEv:
                    unified_msg_origin = "napcat:GroupMessage:123"
                    def get_sender_id(self): return "1001"
                    def is_admin(self): return True

                res = await plugin.special_day_manage(
                    FakeEv(), action="create", name="测试生日", date="10-17", description="原始描述", tone="生日"
                )
                self.assertIn("celebration", res)
                day_id = res.split("id=")[1].strip()
                await plugin.special_day_manage(
                    FakeEv(), action="update", day_id=day_id, clear_description=True
                )
                self.assertEqual(plugin.store.get(day_id)["description"], "")
                await plugin.special_day_manage(
                    FakeEv(), action="delete", day_id=day_id
                )

                # 回归：2026-05-25 应命中修正后的美国阵亡将士纪念日
                with patch.object(plugin, "_now_date", return_value=date(2026, 5, 25)):
                    up = plugin._upcoming_matches(days=1, scope_umo="")
                    self.assertTrue(any(x["name"] == "美国阵亡将士纪念日" for x in up))

                # 回归：disabled_builtin_ids 可单独关闭内置纪念日（如毛泽东诞辰 12-26）
                with patch.object(plugin, "_now_date", return_value=date(2026, 12, 26)):
                    before_ids = [x["id"] for x in plugin._builtin_matches_on(date(2026, 12, 26))]
                    self.assertIn("birth_mao_zedong", before_ids)
                    plugin.config["disabled_builtin_ids"] = ["birth_mao_zedong"]
                    after_ids = [x["id"] for x in plugin._builtin_matches_on(date(2026, 12, 26))]
                    self.assertNotIn("birth_mao_zedong", after_ids)
                    payload = plugin._webui_payload()
                    self.assertTrue(any(x["category"] == "伟人诞辰" for x in payload["builtin_days"]))
                    # LLM 工具 docstring 含 commemorate 说明
                    self.assertIn("commemorate", (sd_main.SpecialDaysPlugin.special_day_manage.__doc__ or ""))

                await plugin.terminate()


if __name__ == "__main__":
    unittest.main()
