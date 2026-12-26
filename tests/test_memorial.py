from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.builtin import load_builtin_dir, match_builtin  # noqa: E402
from core.prompt import build_prompt_block, select_and_sort_matches  # noqa: E402
from core.rules import (  # noqa: E402
    TONE_VALUES,
    normalize_tone,
    nth_weekday_date,
    parse_rule,
    rule_to_text,
)


class MemorialDaysDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days = load_builtin_dir(ROOT / "data")
        cls.by_id = {item["id"]: item for item in cls.days}

    def test_unique_ids_and_valid_tones_and_categories(self):
        self.assertEqual(len(self.days), len(self.by_id), "内置日程存在重复 ID")
        self.assertGreaterEqual(len(self.days), 345)
        memorial_ids = [i for i in self.by_id if i.startswith(("birth_", "memorial_", "event_", "holiday_", "theme_", "exam_"))]
        self.assertGreaterEqual(len(memorial_ids), 55)
        for item in self.days:
            self.assertIn(item["tone"], TONE_VALUES, f"{item['id']} tone 非法")
            self.assertIsInstance(item.get("category", ""), str)

    def _names_on(self, y, m, d):
        return [x["name"] for x in match_builtin(self.days, date(y, m, d))]

    def test_key_memorial_dates_hit(self):
        self.assertIn("毛泽东同志诞辰纪念日", self._names_on(2026, 12, 26))
        self.assertIn("七七事变纪念日", self._names_on(2026, 7, 7))
        self.assertIn("烈士纪念日", self._names_on(2026, 9, 30))
        self.assertIn("烈士纪念日", self._names_on(2026, 9, 30))
        self.assertIn("台湾光复纪念日", self._names_on(2026, 10, 25))
        self.assertIn("抗美援朝纪念日（志愿军入朝作战纪念日）", self._names_on(2026, 10, 25))
        self.assertIn("袁隆平、吴孟超院士逝世纪念日", self._names_on(2026, 5, 22))
        self.assertIn("世界水日（中国水周起始）", self._names_on(2026, 3, 22))
        self.assertIn("世界地球日", self._names_on(2026, 4, 22))
        self.assertIn("周恩来同志诞辰纪念日", self._names_on(2026, 3, 5))
        self.assertIn("钱学森同志诞辰纪念日", self._names_on(2026, 12, 11))
        self.assertIn("金庸先生诞辰纪念日", self._names_on(2026, 3, 10))

    def test_memorial_solemn_severity(self):
        self.assertEqual(self.by_id["event_july7_marco_polo"]["tone"], "solemn")
        self.assertEqual(self.by_id["event_martyrs_day"]["tone"], "solemn")
        self.assertEqual(self.by_id["birth_mao_zedong"]["tone"], "commemorate")

    def test_exam_dates_verified(self):
        # 高考 6-7
        self.assertIn("全国高考开考日", self._names_on(2027, 6, 7))
        # 四六级：官网已核实 2026-06-13、2026-12-12 均为第二个周六
        self.assertIn("大学英语四六级笔试（上半年）", self._names_on(2026, 6, 13))
        self.assertIn("大学英语四六级笔试（下半年）", self._names_on(2026, 12, 12))
        self.assertNotIn("大学英语四六级笔试（下半年）", self._names_on(2026, 12, 19))

    def test_kaoyan_exact_override_and_general_fallback(self):
        # 2026-12-19：2027 考研初试精确 one_time 覆盖（官网已核实 12/19-12/20）
        self.assertEqual(nth_weekday_date(2026, 12, 6, -2), date(2026, 12, 19))
        hits_2026 = match_builtin(self.days, date(2026, 12, 19))
        ordered = select_and_sort_matches(hits_2026)
        ky = [x for x in ordered if x["name"] == "考研初试"]
        self.assertEqual(len(ky), 1, "同名考研精确条与通用条应合并去重为 1 条")
        self.assertIn("2026年12月19日至20日", ky[0]["description"])

        # 2027-12-18（12 月倒数第二个周六）：无精确 one_time 时命中通用兜底规则
        self.assertEqual(nth_weekday_date(2027, 12, 6, -2), date(2027, 12, 18))
        hits_2027 = match_builtin(self.days, date(2027, 12, 18))
        ky_2027 = [x for x in select_and_sort_matches(hits_2027) if x["name"] == "考研初试"]
        self.assertEqual(len(ky_2027), 1)
        self.assertIn("倒数第二个周末", ky_2027[0]["description"])


class CommemorateToneAndNthTests(unittest.TestCase):
    def test_commemorate_suppresses_meme_without_solemn_celebration_ban(self):
        items = [
            {
                "id": "birth_mao",
                "name": "毛泽东同志诞辰纪念日",
                "tone": "commemorate",
                "priority": 92,
                "description": "诞辰纪念背景",
                "rule": {"type": "solar", "month": 12, "day": 26},
                "source": "builtin",
            },
            {
                "id": "kfc",
                "name": "疯狂星期四",
                "tone": "meme",
                "priority": 80,
                "description": "玩梗",
                "rule": {"type": "weekday", "weekday": 4},
                "source": "builtin",
            },
        ]
        block = build_prompt_block(items)
        self.assertIn("毛泽东同志诞辰纪念日", block)
        self.assertNotIn("疯狂星期四", block)
        self.assertIn("纪念、缅怀或致敬", block)
        self.assertNotIn("不要庆祝", block)  # 仅 solemn 才触发“不庆祝”全局禁令

    def test_commemorate_suppression_can_be_disabled_and_solemn_ranks_first(self):
        items = [
            {"id": "c", "name": "伟人诞辰", "tone": "commemorate", "priority": 99, "rule": {"type": "solar", "month": 1, "day": 1}, "source": "builtin"},
            {"id": "s", "name": "烈士纪念日", "tone": "solemn", "priority": 50, "rule": {"type": "solar", "month": 1, "day": 1}, "source": "builtin"},
            {"id": "m", "name": "玩梗", "tone": "meme", "priority": 100, "rule": {"type": "solar", "month": 1, "day": 1}, "source": "builtin"},
        ]
        block = build_prompt_block(items, suppress_meme_on_solemn=False)
        lines = [x for x in block.splitlines() if x.startswith("- ")]
        self.assertIn("烈士纪念日", lines[0])  # solemn 优先级高于 commemorate
        block2 = build_prompt_block(items)
        self.assertIn("烈士纪念日", block2)
        self.assertNotIn("- 01-01 玩梗", block2)

    def test_tone_aliases_for_commemorate(self):
        self.assertEqual(normalize_tone("缅怀"), "commemorate")
        self.assertEqual(normalize_tone("致敬"), "commemorate")
        self.assertEqual(normalize_tone("诞辰"), "commemorate")
        self.assertEqual(normalize_tone("纪念"), "solemn")  # 向后兼容旧别名

    def test_negative_nth_weekday_parse_match_and_text(self):
        rule = parse_rule("12月倒数第二个周六")
        self.assertEqual(rule, {"type": "nth_weekday", "month": 12, "weekday": 6, "nth": -2})
        text = rule_to_text(rule)
        self.assertEqual(text, "12月倒数第二个周六")
        self.assertEqual(parse_rule(text), rule)
        self.assertEqual(parse_rule("12月倒数第3个周一")["nth"], -3)
        # 非法 0 拒绝
        with self.assertRaises(ValueError):
            parse_rule({"type": "nth_weekday", "month": 12, "weekday": 6, "nth": 0})


if __name__ == "__main__":
    unittest.main()
