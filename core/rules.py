"""日期规则：支持公历每年、每周几、单次日期、第 N/最后一个星期几、复活节与可选农历规则。"""

from __future__ import annotations

import calendar
import re
from datetime import date
from typing import Any

WEEKDAY_NAMES = (
    "周一",
    "周二",
    "周三",
    "周四",
    "周五",
    "周六",
    "周日",
)

_WEEKDAY_ALIASES = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "日": 7,
    "天": 7,
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
}

TONE_VALUES = ("festive", "celebration", "commemorate", "solemn", "meme", "neutral")
TONE_LABELS = {
    "festive": "节日",
    "celebration": "庆祝/生日",
    "commemorate": "纪念/缅怀",
    "solemn": "纪念/庄重",
    "meme": "玩梗",
    "neutral": "普通",
}
TONE_ALIASES = {
    "节日": "festive",
    "节庆": "festive",
    "庆祝": "celebration",
    "生日": "celebration",
    "周年": "celebration",
    "纪念日": "celebration",
    "喜庆": "celebration",
    "celebration": "celebration",
    "birthday": "celebration",
    "anniversary": "celebration",
    "纪念": "solemn",
    "缅怀": "commemorate",
    "追思": "commemorate",
    "崇敬": "commemorate",
    "铭记": "commemorate",
    "致敬": "commemorate",
    "诞辰": "commemorate",
    "庄重": "solemn",
    "公祭": "solemn",
    "哀悼": "solemn",
    "严肃": "solemn",
    "玩梗": "meme",
    "梗": "meme",
    "整活": "meme",
    "普通": "neutral",
    "中性": "neutral",
    "日常": "neutral",
}

_CN_MONTH_NUMS = {
    "正": 1,
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
    "冬": 11,
    "十一": 11,
    "腊": 12,
    "十二": 12,
}

_CN_DAY_NUMS = {
    "初一": 1, "初二": 2, "初三": 3, "初四": 4, "初五": 5,
    "初六": 6, "初七": 7, "初八": 8, "初九": 9, "初十": 10,
    "十一": 11, "十二": 12, "十三": 13, "十四": 14, "十五": 15,
    "十六": 16, "十七": 17, "十八": 18, "十九": 19, "二十": 20,
    "廿一": 21, "廿二": 22, "廿三": 23, "廿四": 24, "廿五": 25,
    "廿六": 26, "廿七": 27, "廿八": 28, "廿九": 29, "三十": 30,
    "二十一": 21, "二十二": 22, "二十三": 23, "二十四": 24, "二十五": 25,
    "二十六": 26, "二十七": 27, "二十八": 28, "二十九": 29,
}

_NTH_ALIASES = {
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5,
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
}
_NTH_NEG_LABELS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五"}

_TRUE_STRINGS = frozenset({"1", "true", "yes", "on", "y", "启用", "开启", "是", "开"})
_FALSE_STRINGS = frozenset({"0", "false", "no", "off", "n", "停用", "关闭", "否", "关"})


def parse_bool(value: Any, default: bool | None = None) -> bool:
    """严格解析布尔值（修复 bool('false') == True）。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value if value is not None else "").strip().lower()
    if text in _TRUE_STRINGS:
        return True
    if text in _FALSE_STRINGS:
        return False
    if default is not None:
        return default
    raise ValueError(f"布尔值无效: {value!r}（可用 true/false）")


def normalize_tone(value: Any, default: str = "neutral") -> str:
    text = str(value or "").strip().lower()
    if not text:
        return default
    if text in TONE_VALUES:
        return text
    return TONE_ALIASES.get(text, default)


def parse_rule(value: str | dict[str, Any]) -> dict[str, Any]:
    """把命令输入或 JSON 规则规范化。

    Returns:
        {"type": "solar", "month": 7, "day": 21}
        {"type": "weekday", "weekday": 4}
        {"type": "one_time", "date": "2026-11-11"}
        {"type": "nth_weekday", "month": 5, "weekday": 7, "nth": 2}  # nth=-1 表示最后一个
        {"type": "lunar", "month": 8, "day": 15}
        {"type": "computus"}

    Raises:
        ValueError: 规则无法识别或日期非法。
    """
    if isinstance(value, dict):
        rule = dict(value)
        rule["type"] = str(rule.get("type") or "").strip().lower()
    else:
        rule = _parse_text_rule(str(value or "").strip())

    rule_type = rule.get("type")
    if rule_type == "solar":
        month = _to_int(rule.get("month"))
        day = _to_int(rule.get("day"))
        if month is None or day is None:
            raise ValueError("公历日期缺少 month/day")
        if not 1 <= month <= 12:
            raise ValueError("月份必须在 1-12")
        _validate_month_day(month, day)
        return {"type": "solar", "month": month, "day": day}

    if rule_type == "lunar":
        month = _to_int(rule.get("month"))
        day = _to_int(rule.get("day"))
        if month is None or day is None:
            raise ValueError("农历日期缺少 month/day")
        if not 1 <= month <= 12:
            raise ValueError("农历月份必须在 1-12")
        if not 1 <= day <= 30:
            raise ValueError("农历日期必须在 1-30")
        return {"type": "lunar", "month": month, "day": day}

    if rule_type == "weekday":
        weekday = _to_int(rule.get("weekday"))
        if weekday is None or not 1 <= weekday <= 7:
            raise ValueError("weekday 必须是 1-7（周一=1）")
        return {"type": "weekday", "weekday": weekday}

    if rule_type == "one_time":
        raw = str(rule.get("date") or "").strip()
        try:
            parsed = date.fromisoformat(raw)
        except ValueError as exc:
            raise ValueError("one_time 日期必须是 YYYY-MM-DD") from exc
        return {"type": "one_time", "date": parsed.isoformat()}

    if rule_type == "nth_weekday":
        month = _to_int(rule.get("month"))
        weekday = _to_int(rule.get("weekday"))
        raw_nth = rule.get("nth")
        if isinstance(raw_nth, str) and raw_nth.strip().lower() in ("last", "最后一个", "最后"):
            nth: int | None = -1
        else:
            nth = _to_int(raw_nth)
        if month is None or not 1 <= month <= 12:
            raise ValueError("nth_weekday 的 month 必须是 1-12")
        if weekday is None or not 1 <= weekday <= 7:
            raise ValueError("nth_weekday 的 weekday 必须是 1-7")
        if nth is None or nth == 0 or not -5 <= nth <= 5:
            raise ValueError("nth_weekday 的 nth 必须是 1-5 或 -1~-5（倒数第几个）")
        return {"type": "nth_weekday", "month": month, "weekday": weekday, "nth": nth}

    if rule_type == "computus":
        return {"type": "computus"}

    raise ValueError(f"不支持的规则类型: {rule_type or '空'}")


def _parse_text_rule(text: str) -> dict[str, Any]:
    if not text:
        raise ValueError("日期不能为空")

    # 复活节
    if text in ("复活节", "easter", "Easter"):
        return {"type": "computus"}

    # 兼容 JSON 文本直接输入
    if text.startswith("{") and text.endswith("}"):
        import json

        try:
            parsed = json.loads(text)
        except Exception as exc:
            raise ValueError(f"JSON 规则解析失败: {exc}") from exc
        if isinstance(parsed, dict):
            return parsed

    # 去除可选前缀 “每年” （支持 rule_to_text() 往返解析）
    stripped = re.sub(r"^每年\s*", "", text).strip()

    # 农历：农历八月十五 / 农历 8-15 / 农历五月初五 / 每年农历8月15日
    m = re.fullmatch(
        r"农历\s*(正|十[一二]?|冬|腊|[一二三四五六七八九]|\d{1,2})\s*(?:月|[-/.])\s*"
        r"(初[一二三四五六七八九十]|十[一二三四五六七八九]?|二十[一二三四五六七八九]?|廿[一二三四五六七八九]|三十|\d{1,2})\s*日?",
        stripped,
    )
    if m:
        raw_m, raw_d = m.group(1), m.group(2)
        month = int(raw_m) if raw_m.isdecimal() else _CN_MONTH_NUMS[raw_m]
        day = int(raw_d) if raw_d.isdecimal() else _CN_DAY_NUMS[raw_d]
        return {"type": "lunar", "month": month, "day": day}

    # 12月倒数第二个周六 / 12月倒数第2个周日
    m = re.fullmatch(
        r"(\d{1,2})月(?:的)?倒数第([1-5一二三四五])个?(?:周|星期)([一二三四五六日天])",
        stripped,
    )
    if m:
        return {
            "type": "nth_weekday",
            "month": int(m.group(1)),
            "weekday": _WEEKDAY_ALIASES[m.group(3)],
            "nth": -_NTH_ALIASES[m.group(2)],
        }

    # 5月最后一个周一 / 5月最后一个星期日
    m = re.fullmatch(
        r"(\d{1,2})月(?:的)?最后一个?(?:周|星期)([一二三四五六日天])",
        stripped,
    )
    if m:
        return {
            "type": "nth_weekday",
            "month": int(m.group(1)),
            "weekday": _WEEKDAY_ALIASES[m.group(2)],
            "nth": -1,
        }

    # 5月第2个周日 / 5月第二个星期日
    m = re.fullmatch(
        r"(\d{1,2})月(?:的)?第([1-5一二三四五])个?(?:周|星期)([一二三四五六日天])",
        stripped,
    )
    if m:
        nth = _NTH_ALIASES[m.group(2)]
        return {
            "type": "nth_weekday",
            "month": int(m.group(1)),
            "weekday": _WEEKDAY_ALIASES[m.group(3)],
            "nth": nth,
        }

    # 每周几 / 周四
    m = re.fullmatch(r"(?:每)?(?:周|星期)([一二三四五六日天1-7])", stripped)
    if m:
        return {"type": "weekday", "weekday": _WEEKDAY_ALIASES[m.group(1)]}

    # 单次完整日期：2026-11-11 / 2026-11-11 单次
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:\s*单次)?", stripped)
    if m:
        raw = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        return {"type": "one_time", "date": raw}

    # 每年日期：7-21 / 07/21 / 7.21
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})", stripped)
    if m:
        return {
            "type": "solar",
            "month": int(m.group(1)),
            "day": int(m.group(2)),
        }

    # 中文日期：7月21日 / 7月21
    m = re.fullmatch(r"(\d{1,2})月(\d{1,2})日?", stripped)
    if m:
        return {
            "type": "solar",
            "month": int(m.group(1)),
            "day": int(m.group(2)),
        }

    raise ValueError(
        "日期格式无法识别，可用：7-21、每年 07-21、7月21日、周四、每周四、"
        "5月第2个周日、5月最后一个周一、农历八月十五、复活节、2026-11-11"
    )


def nth_weekday_date(year: int, month: int, weekday: int, nth: int) -> date | None:
    """返回某年某月第 N 个星期几（nth=-1 为最后一个）；不存在时返回 None。"""
    try:
        _, last_day = calendar.monthrange(year, month)
    except ValueError:
        return None
    if nth < 0:
        last_date = date(year, month, last_day)
        diff = (last_date.isoweekday() - weekday) % 7
        day = last_day - diff + (nth + 1) * 7
        return date(year, month, day) if day >= 1 else None
    if nth > 5:
        return None
    first = date(year, month, 1)
    offset = (weekday - first.isoweekday()) % 7
    day = 1 + offset + (nth - 1) * 7
    if day > last_day:
        return None
    return date(year, month, day)


def lunar_to_solar(year: int, month: int, day: int) -> date | None:
    """若环境已安装 lunardate，动态换算农历日期为公历；否则返回 None。"""
    try:
        from lunardate import LunarDate  # type: ignore[import-not-found]
    except Exception:
        return None
    try:
        return LunarDate(year, month, day, isLeapMonth=False).toSolarDate()
    except Exception:
        return None


def easter_date(year: int) -> date | None:
    """公历（西方）复活节日期，Anonymous Gregorian 算法。"""
    if not 1583 <= year <= 4099:
        return None
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _validate_month_day(month: int, day: int) -> None:
    try:
        date(2000, month, day)  # 2000 是闰年，2-29 也可通过
    except ValueError as exc:
        raise ValueError(f"非法日期: {month}-{day}") from exc


def rule_matches(rule: dict[str, Any], current: date) -> bool:
    rule_type = rule.get("type")
    if rule_type == "solar":
        return current.month == rule.get("month") and current.day == rule.get("day")
    if rule_type == "weekday":
        return current.isoweekday() == rule.get("weekday")
    if rule_type == "one_time":
        return current.isoformat() == rule.get("date")
    if rule_type == "nth_weekday":
        target = nth_weekday_date(
            current.year,
            int(rule.get("month", 0)),
            int(rule.get("weekday", 0)),
            int(rule.get("nth", 0)),
        )
        return target == current
    if rule_type == "lunar":
        month = int(rule.get("month", 0))
        day = int(rule.get("day", 0))
        for lunar_year in (current.year, current.year - 1):
            if lunar_to_solar(lunar_year, month, day) == current:
                return True
        return False
    if rule_type == "computus":
        return easter_date(current.year) == current
    return False


def rule_to_text(rule: dict[str, Any]) -> str:
    rule_type = rule.get("type")
    if rule_type == "solar":
        return f"每年 {int(rule['month']):02d}-{int(rule['day']):02d}"
    if rule_type == "lunar":
        return f"每年农历{int(rule['month'])}月{int(rule['day'])}日"
    if rule_type == "weekday":
        idx = int(rule["weekday"])
        return WEEKDAY_NAMES[idx - 1] if 1 <= idx <= 7 else f"每周{idx}"
    if rule_type == "one_time":
        return f"{rule['date']} 单次"
    if rule_type == "nth_weekday":
        nth = int(rule["nth"])
        wname = WEEKDAY_NAMES[int(rule["weekday"]) - 1]
        if nth == -1:
            return f"{int(rule['month'])}月最后一个{wname}"
        if nth < -1:
            label = _NTH_NEG_LABELS.get(-nth, str(-nth))
            return f"{int(rule['month'])}月倒数第{label}个{wname}"
        return f"{int(rule['month'])}月第{nth}个{wname}"
    if rule_type == "computus":
        return "复活节"
    return "未知规则"


def rule_key(rule: dict[str, Any]) -> str:
    rule_type = rule.get("type")
    if rule_type == "solar":
        return f"solar:{rule['month']:02d}-{rule['day']:02d}"
    if rule_type == "lunar":
        return f"lunar:{rule['month']:02d}-{rule['day']:02d}"
    if rule_type == "weekday":
        return f"weekday:{rule['weekday']}"
    if rule_type == "one_time":
        return f"one_time:{rule['date']}"
    if rule_type == "nth_weekday":
        return f"nth_weekday:{rule['month']}:{rule['weekday']}:{rule['nth']}"
    if rule_type == "computus":
        return "computus"
    return "unknown"
