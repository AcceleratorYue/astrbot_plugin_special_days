"""AstrBot 特殊日程插件（今天是什么日子）。

当天有匹配的节假日、纪念日、玩梗日或自定义日程时，
在 LLM 请求中追加一小段背景提示（支持 system_prompt 或临时 extra_user_content_parts）；
不主动发消息、不额外调用 LLM、不修改消息链。
"""

from __future__ import annotations

import asyncio
import json
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star, StarTools
from astrbot.api.web import error_response, json_response, request

try:
    from astrbot.api.agents import TextPart
except Exception:  # pragma: no cover - 兼容更旧 AstrBot 或无 agents 模块环境
    TextPart = None  # type: ignore[assignment]

try:
    from .service_compat import provide_services
    from .service_protocol import SpecialDaysService
except ImportError:  # pragma: no cover
    from service_compat import provide_services  # type: ignore[no-redef]
    from service_protocol import SpecialDaysService  # type: ignore[no-redef]

from .core.builtin import load_builtin_dir, match_builtin
from .core.holiday import (
    HOLIDAY_URL_TEMPLATE,
    load_cache_meta,
    merge_builtin_days,
    parse_holiday_payload,
    save_cache,
)
from .core.prompt import build_prompt_block, select_and_sort_matches
from .core.rules import (
    TONE_LABELS,
    TONE_VALUES,
    normalize_tone,
    parse_bool,
    parse_rule,
    rule_matches,
    rule_to_text,
)
from .core.store import CustomDayStore

PLUGIN_NAME = "astrbot_plugin_special_days"
LOG = f"[{PLUGIN_NAME}]"
VERSION = "0.11.0"

_HOLIDAY_REFRESH_INTERVAL_SECONDS = 24 * 3600

_HELP = """特殊日程用法：
/特殊日 今天
/特殊日 近期 [天数]
/特殊日 列表
/特殊日 添加 <日期> <名称> [描述] [语气]
/特殊日 删除 <id>
/特殊日 导出
/特殊日 导入 <JSON>
/特殊日 刷新节假日（管理员）
/特殊日 帮助

日期格式：7-21、每年 07-21、7月21日、周四、每周四、5月第2个周日、5月最后一个周一、12月倒数第二个周六、农历八月十五（需 lunardate）、复活节、2026-11-11
语气：festive(节日) / celebration(庆祝/生日) / commemorate(纪念/缅怀) / solemn(庄重公祭) / meme(玩梗) / neutral(普通)
示例：/特殊日 添加 10-17 星澜的生日 今天是星澜的生日！ celebration
当前会话添加的日程只在本会话生效。"""


class _SpecialDaysServiceImpl:
    def __init__(self, plugin: "SpecialDaysPlugin") -> None:
        self._plugin = plugin

    async def today_matches(self, scope_umo: str = "") -> list[dict[str, Any]]:
        current = self._plugin._now_date()
        return [dict(x) for x in self._plugin._matches(current, str(scope_umo or ""))]

    async def today_summary(self, scope_umo: str = "") -> str:
        current = self._plugin._now_date()
        matches = self._plugin._matches(current, str(scope_umo or ""))
        if not matches:
            return ""
        return (
            build_prompt_block(
                matches,
                current=current,
                max_days=self._plugin._cfg_int("max_days", 3),
                suppress_meme_on_solemn=self._plugin._cfg_bool(
                    "suppress_meme_on_solemn", True
                ),
                custom_overrides_builtin=self._plugin._cfg_bool(
                    "custom_overrides_builtin", True
                ),
            )
            or ""
        )

    async def has_solemn_today(self, scope_umo: str = "") -> bool:
        current = self._plugin._now_date()
        matches = self._plugin._matches(current, str(scope_umo or ""))
        return any(normalize_tone(item.get("tone")) == "solemn" for item in matches)

    async def upcoming_days(
        self, days: int = 7, scope_umo: str = ""
    ) -> list[dict[str, Any]]:
        return self._plugin._upcoming_matches(days=days, scope_umo=str(scope_umo or ""))


class SpecialDaysPlugin(Star):
    def __init__(self, context: Context, config: dict[str, Any] | None = None):
        super().__init__(context)
        self.config = config or {}
        self.timezone = self._load_timezone()
        self._timezone_name = str(self.config.get("timezone") or "Asia/Shanghai").strip()
        self.data_dir = Path(StarTools.get_data_dir(PLUGIN_NAME))
        self.data_dir.mkdir(parents=True, exist_ok=True)

        builtin_path = Path(__file__).resolve().parent / "data"
        try:
            self.builtin_days = load_builtin_dir(builtin_path)
        except Exception as exc:  # noqa: BLE001
            logger.error("%s 内置日程加载失败: %s", LOG, exc)
            self.builtin_days = []

        self._holiday_cache_path = self.data_dir / "holidays_cache.json"
        self._holiday_cache_updated = ""
        self._holiday_task: asyncio.Task | None = None
        cached_holidays, cache_updated = load_cache_meta(self._holiday_cache_path)
        self._holiday_cache_updated = cache_updated
        if cached_holidays:
            self.builtin_days = merge_builtin_days(self.builtin_days, cached_holidays)
            logger.info("%s 已从缓存加载 %d 条自动节假日", LOG, len(cached_holidays))

        try:
            self.store = CustomDayStore(self.data_dir / "special_days.db")
        except Exception as exc:  # noqa: BLE001
            logger.error("%s 自定义日程数据库初始化失败: %s", LOG, exc)
            self.store = None

        self._register_web_apis()

        logger.info(
            "%s v%s 已加载 | 内置 %d 条 | 时区 %s | 自定义库 %s",
            LOG,
            VERSION,
            len(self.builtin_days),
            self.timezone,
            "ok" if self.store else "failed",
        )

    async def initialize(self) -> None:
        """发布插件服务，并在需要时后台更新法定节假日数据。"""
        provide_services(self.context, (SpecialDaysService, _SpecialDaysServiceImpl(self)))
        if not self._cfg_bool("holiday_auto_update", True):
            return
        if self._holiday_cache_is_fresh():
            logger.debug(
                "%s 节假日缓存仍新鲜（%s），跳过启动抓取",
                LOG,
                self._holiday_cache_updated,
            )
            return
        self._holiday_task = asyncio.create_task(self._refresh_holidays())

    async def terminate(self) -> None:
        if self._holiday_task is not None and not self._holiday_task.done():
            self._holiday_task.cancel()

    def _holiday_cache_is_fresh(self) -> bool:
        if not self._holiday_cache_updated:
            return False
        try:
            updated_dt = datetime.fromisoformat(self._holiday_cache_updated)
            if updated_dt.tzinfo is None:
                updated_dt = updated_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        age = (datetime.now(timezone.utc) - updated_dt).total_seconds()
        if age < 0 or age > _HOLIDAY_REFRESH_INTERVAL_SECONDS:
            return False
        now_year = self._now_date().year
        years = {
            str((item.get("rule") or {}).get("date") or "")[:4]
            for item in self.builtin_days
            if str(item.get("id") or "").startswith("cn_")
        }
        return str(now_year) in years and str(now_year + 1) in years

    def _load_timezone(self) -> ZoneInfo:
        name = str(self.config.get("timezone") or "Asia/Shanghai").strip()
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            logger.warning("%s 时区 %s 无效，回退 Asia/Shanghai", LOG, name)
            return ZoneInfo("Asia/Shanghai")

    def _effective_timezone(self) -> ZoneInfo:
        """实时感知配置中的时区改动（保存配置后无需重启/重载）。"""
        name = str(self.config.get("timezone") or "Asia/Shanghai").strip()
        if name != getattr(self, "_timezone_name", ""):
            self._timezone_name = name
            self.timezone = self._load_timezone()
        return self.timezone

    def _now_date(self) -> date:
        return datetime.now(self._effective_timezone()).date()

    def _cfg_bool(self, key: str, default: bool = True) -> bool:
        return parse_bool(self.config.get(key, default), default=default)

    def _cfg_int(self, key: str, default: int) -> int:
        try:
            return int(self.config.get(key, default))
        except (TypeError, ValueError):
            return default

    async def _refresh_holidays(self) -> str:
        """抓取当年/前后一年法定节假日；仅允许 http/https，失败时保留内置和缓存。"""
        template = (
            str(self.config.get("holiday_update_url") or "").strip()
            or HOLIDAY_URL_TEMPLATE
        )
        parsed = urllib.parse.urlparse(template.replace("{year}", "2026"))
        if parsed.scheme not in ("http", "https"):
            logger.warning("%s 忽略非法节假日数据源 URL scheme: %s", LOG, template)
            return "节假日更新失败：URL 必须以 http:// 或 https:// 开头。"

        current = self._now_date()
        years = (current.year - 1, current.year, current.year + 1)
        extra: list[dict[str, Any]] = []
        fetched_years: list[int] = []
        seen_urls: set[str] = set()
        for year in years:
            url = template.format(year=year) if "{year}" in template else template
            if url in seen_urls:
                continue
            seen_urls.add(url)
            payload = await self._fetch_json(url)
            if payload is None:
                continue
            entries = parse_holiday_payload(payload)
            if not entries:
                continue
            extra.extend(entries)
            fetched_years.append(year)
        if not extra:
            logger.info("%s 节假日自动更新未拿到有效数据，继续使用内置/缓存", LOG)
            return "节假日更新失败：没有拿到有效数据，继续使用内置/缓存。"

        cached, _ = load_cache_meta(self._holiday_cache_path)
        combined = merge_builtin_days(cached, extra)
        self.builtin_days = merge_builtin_days(self.builtin_days, combined)
        try:
            save_cache(self._holiday_cache_path, combined)
            self._holiday_cache_updated = datetime.now(timezone.utc).isoformat(
                timespec="seconds"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("%s 写入节假日缓存失败: %s", LOG, exc)
        logger.info(
            "%s 节假日已更新 %d 条（年份 %s）",
            LOG,
            len(extra),
            ",".join(str(y) for y in fetched_years),
        )
        return (
            f"节假日数据已更新：新增/覆盖 {len(extra)} 条"
            f"（年份 {','.join(map(str, fetched_years))}）。"
        )

    @staticmethod
    async def _fetch_json(url: str) -> Any:
        def _fetch() -> Any:
            req = urllib.request.Request(
                url, headers={"User-Agent": "astrbot_plugin_special_days"}
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                return json.loads(response.read().decode("utf-8"))

        try:
            return await asyncio.to_thread(_fetch)
        except Exception as exc:  # noqa: BLE001
            logger.debug("%s 拉取节假日失败 %s: %s", LOG, url, exc)
            return None

    def _disabled_builtin_ids(self) -> set[str]:
        raw = self.config.get("disabled_builtin_ids", [])
        if isinstance(raw, str):
            return {x.strip() for x in re.split(r"[\s,，、]+", raw) if x.strip()}
        if isinstance(raw, (list, tuple, set)):
            return {str(x).strip() for x in raw if str(x).strip()}
        return set()

    def _builtin_matches_on(self, target: date) -> list[dict[str, Any]]:
        if not self._cfg_bool("enable_builtin", True):
            return []
        disabled = self._disabled_builtin_ids()
        if not disabled:
            return match_builtin(self.builtin_days, target)
        return [
            item
            for item in match_builtin(self.builtin_days, target)
            if str(item.get("id") or "") not in disabled
        ]

    def _matches(self, current: date, scope_umo: str) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        matches.extend(self._builtin_matches_on(current))
        if self.store is not None:
            for item in self.store.list_for_scope(scope_umo):
                try:
                    if rule_matches(item["rule"], current):
                        matches.append(item)
                except Exception:
                    continue
        return matches

    def _upcoming_matches(
        self, *, days: int = 7, scope_umo: str = "", include_builtin: bool = True
    ) -> list[dict[str, Any]]:
        """返回未来 days 天内（含今天）每日命中结果。"""
        span = max(1, min(int(days or 7), 90))
        start = self._now_date()
        suppress = self._cfg_bool("suppress_meme_on_solemn", True)
        override = self._cfg_bool("custom_overrides_builtin", True)
        results: list[dict[str, Any]] = []
        for offset in range(span):
            target = start + timedelta(days=offset)
            day_matches: list[dict[str, Any]] = []
            if include_builtin:
                day_matches.extend(self._builtin_matches_on(target))
            if self.store is not None:
                for item in self.store.list_for_scope(scope_umo):
                    try:
                        if rule_matches(item["rule"], target):
                            day_matches.append(item)
                    except Exception:
                        continue
            if not day_matches:
                continue
            ordered = select_and_sort_matches(
                day_matches,
                suppress_meme_on_solemn=suppress,
                custom_overrides_builtin=override,
            )
            for item in ordered:
                results.append(
                    {
                        "date": target.isoformat(),
                        "days_from_now": offset,
                        "name": str(item.get("name") or ""),
                        "tone": normalize_tone(item.get("tone")),
                        "source": str(item.get("source") or "builtin"),
                        "description": str(item.get("description") or ""),
                        "rule_text": rule_to_text(item["rule"]),
                    }
                )
        return results

    @filter.on_llm_request(priority=-100)
    async def inject_special_days(
        self, event: AstrMessageEvent, req: ProviderRequest
    ) -> None:
        if not self._cfg_bool("enable", True):
            return
        is_private = event.is_private_chat()
        if is_private and not self._cfg_bool("inject_in_private", True):
            return
        if not is_private and not self._cfg_bool("inject_in_group", True):
            return

        current = self._now_date()
        matches = self._matches(current, str(event.unified_msg_origin or ""))
        block = build_prompt_block(
            matches,
            current=current,
            max_days=self._cfg_int("max_days", 3),
            suppress_meme_on_solemn=self._cfg_bool(
                "suppress_meme_on_solemn", True
            ),
            custom_overrides_builtin=self._cfg_bool(
                "custom_overrides_builtin", True
            ),
        )
        if not block:
            return

        mode = str(self.config.get("inject_mode") or "system_prompt").strip().lower()
        if mode == "temp_user":
            extra = getattr(req, "extra_user_content_parts", None)
            if TextPart is not None and isinstance(extra, list):
                if any(
                    getattr(p, "text", None) == block for p in extra
                ):
                    return
                part = TextPart(text=block)
                marker = getattr(part, "mark_as_temp", None)
                if callable(marker):
                    part = marker()
                extra.append(part)
                if self._cfg_bool("debug_log", False):
                    logger.info("%s 临时注入 %d 条日程", LOG, len(matches))
                return

        base = str(getattr(req, "system_prompt", "") or "").rstrip()
        if block in base:
            return
        req.system_prompt = f"{base}\n\n{block}" if base else block
        if self._cfg_bool("debug_log", False):
            logger.info("%s 注入 %d 条日程: %s", LOG, len(matches), block[:200])

    # ------------------------------------------------------------------ #
    # 指令
    # ------------------------------------------------------------------ #

    @filter.command("特殊日", alias=["特殊日程", "specialday"])
    async def special_day_command(self, event: AstrMessageEvent):
        event.should_call_llm(False)
        body = self._command_body(event)
        if not body:
            yield event.plain_result(_HELP)
            return

        parts = body.split()
        action = parts[0].lower()
        if action in ("今天", "today", "今日"):
            yield event.plain_result(self._today_text(event))
            return
        if action in ("近期", "预告", "即将", "upcoming"):
            raw_days = parts[1] if len(parts) > 1 else "14"
            try:
                span = int(raw_days)
            except ValueError:
                span = 14
            yield event.plain_result(self._upcoming_text(event, span))
            return
        if action in ("列表", "list"):
            yield event.plain_result(self._list_text(event))
            return
        if action in ("添加", "add", "新增"):
            yield event.plain_result(self._add_from_command(event, parts))
            return
        if action in ("删除", "delete", "del"):
            yield event.plain_result(self._delete_from_command(event, parts))
            return
        if action in ("导出", "export"):
            yield event.plain_result(self._export_text(event))
            return
        if action in ("导入", "import"):
            raw = body[len(parts[0]) :].strip()
            yield event.plain_result(self._import_text(event, raw))
            return
        if action in ("刷新节假日", "更新节假日", "节假日刷新"):
            if not self._is_admin(event):
                yield event.plain_result("只有管理员可以刷新节假日数据。")
            else:
                yield event.plain_result(await self._refresh_holidays())
            return
        if action in ("帮助", "help", "?"):
            yield event.plain_result(_HELP)
            return
        yield event.plain_result("不认识的子命令。\n\n" + _HELP)

    def _command_body(self, event: AstrMessageEvent) -> str:
        text = str(getattr(event, "message_str", "") or "").strip()
        text = re.sub(
            r"^[/!！]?\s*(?:特殊日|特殊日程|specialday)(?:\s+|$)",
            "",
            text,
            count=1,
            flags=re.IGNORECASE,
        )
        return text.strip()

    def _can_manage_custom(self, event: AstrMessageEvent) -> bool:
        if self._cfg_bool("allow_user_custom", True):
            return True
        return self._is_admin(event)

    def _today_text(self, event: AstrMessageEvent) -> str:
        current = self._now_date()
        matches = self._matches(current, str(event.unified_msg_origin or ""))
        if not matches:
            return f"今天（{current:%m-%d}）没有匹配的特殊日程。"
        ordered = select_and_sort_matches(
            matches,
            suppress_meme_on_solemn=self._cfg_bool("suppress_meme_on_solemn", True),
            custom_overrides_builtin=self._cfg_bool("custom_overrides_builtin", True),
        )
        lines = [f"今天的特殊日程（{current:%Y-%m-%d}）："]
        for item in ordered:
            category = str(item.get("category") or ("自定义" if item.get("source") == "custom" else "内置"))
            tone = normalize_tone(item.get("tone"))
            label = TONE_LABELS.get(tone, tone)
            desc = str(item.get("description") or "").strip()
            suffix = f"：{desc}" if desc else ""
            lines.append(
                f"- [{category}] {item.get('name')}（{rule_to_text(item['rule'])} / {label}）{suffix}"
            )
        return "\n".join(lines)

    def _upcoming_text(self, event: AstrMessageEvent, days: int = 14) -> str:
        span = max(1, min(days, 90))
        items = self._upcoming_matches(
            days=span, scope_umo=str(event.unified_msg_origin or "")
        )
        if not items:
            return f"未来 {span} 天内没有匹配的特殊日程。"
        lines = [f"未来 {span} 天内的特殊日程："]
        for item in items[:30]:
            offset = item["days_from_now"]
            when = "今天" if offset == 0 else ("明天" if offset == 1 else f"{offset}天后")
            tone = TONE_LABELS.get(item["tone"], item["tone"])
            lines.append(f"- {item['date']}（{when}）{item['name']} [{tone}]")
        if len(items) > 30:
            lines.append(f"……共 {len(items)} 条，仅显示前 30 条。")
        return "\n".join(lines)

    def _list_text(self, event: AstrMessageEvent) -> str:
        if self.store is None:
            return "自定义日程库不可用。"
        scope = str(event.unified_msg_origin or "")
        items = self.store.list_for_scope(scope, include_disabled=True)
        if not items:
            return (
                "当前会话没有自定义日程。\n"
                "用 /特殊日 添加 <日期> <名称> [描述] [语气] 添加。"
            )
        lines = ["当前会话可见的自定义日程："]
        for item in items:
            scope_text = "全局" if not item.get("scope_umo") else "本会话"
            state_text = "启用" if item.get("enabled") else "停用"
            tone = normalize_tone(item.get("tone"))
            label = TONE_LABELS.get(tone, tone)
            lines.append(
                f"- {item['id']} | {item['name']} | {rule_to_text(item['rule'])} | "
                f"{label} | {scope_text} | {state_text}"
            )
        lines.append(f"内置日程 {len(self.builtin_days)} 条（只读）。")
        return "\n".join(lines)

    def _export_text(self, event: AstrMessageEvent) -> str:
        if self.store is None:
            return "自定义日程库不可用。"
        scope = str(event.unified_msg_origin or "")
        items = self.store.export_scope(scope, include_disabled=True)
        if not items:
            return "当前会话没有可导出的自定义日程。"
        payload = {"version": 1, "days": items}
        return (
            "特殊日程导出（当前会话）：\n"
            + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        )

    def _import_text(self, event: AstrMessageEvent, raw: str) -> str:
        if not self._can_manage_custom(event):
            return "当前配置不允许普通用户维护自定义日程。"
        if self.store is None:
            return "自定义日程库不可用。"
        text = str(raw or "").strip()
        if not text:
            return "用法：/特殊日 导入 <JSON>\n先用 /特殊日 导出 获取 JSON。"
        text = _strip_code_fence(text)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            return f"JSON 解析失败：{exc}"
        items = data.get("days") if isinstance(data, dict) else data
        if not isinstance(items, list):
            return "导入数据必须是日程列表，或包含 days 列表。"
        try:
            result = self.store.import_days(
                items, str(event.unified_msg_origin or "")
            )
        except ValueError as exc:
            return f"导入失败：{exc}"
        for item in result["imported"]:
            self._audit(event, "command_import", item)
        summary = (
            f"导入完成：新增 {len(result['imported'])} 条，"
            f"跳过 {result['skipped']} 条。"
        )
        if result["errors"]:
            summary += "\n错误：" + "；".join(result["errors"][:5])
        return summary

    def _add_from_command(self, event: AstrMessageEvent, parts: list[str]) -> str:
        if not self._can_manage_custom(event):
            return "当前配置不允许普通用户维护自定义日程。"
        if self.store is None:
            return "自定义日程库不可用。"
        if len(parts) < 3:
            return "用法：/特殊日 添加 <日期> <名称> [描述] [语气]\n" + _HELP

        rule_text = parts[1]
        name = parts[2]
        rest = parts[3:]
        tone = "neutral"
        if rest:
            maybe_tone = rest[-1].strip().lower()
            if maybe_tone in TONE_VALUES or normalize_tone(rest[-1], default="") != "":
                tone = normalize_tone(rest.pop())
        description = " ".join(rest).strip()

        try:
            created = self.store.add(
                name=name,
                rule=rule_text,
                scope_umo=str(event.unified_msg_origin or ""),
                tone=tone,
                description=description,
                created_by=str(event.get_sender_id() or ""),
            )
            self._audit(event, "command_create", created)
            return (
                f"已添加自定义日程：{created['name']} | "
                f"{rule_to_text(created['rule'])} | {normalize_tone(created['tone'])} | id={created['id']}"
            )
        except ValueError as exc:
            return f"添加失败：{exc}"

    def _delete_from_command(self, event: AstrMessageEvent, parts: list[str]) -> str:
        if not self._can_manage_custom(event):
            return "当前配置不允许普通用户维护自定义日程。"
        if self.store is None:
            return "自定义日程库不可用。"
        if len(parts) < 2:
            return "用法：/特殊日 删除 <id>"
        day_id = parts[1]
        deleted = self.store.delete(day_id, str(event.unified_msg_origin or ""))
        if deleted:
            self._audit(event, "command_delete", {"id": day_id})
        return "已删除。" if deleted else "没找到这个 id，或它不属于当前会话。"

    # ------------------------------------------------------------------ #
    # LLM 工具：只在用户明确要求时维护/查询特殊日期
    # ------------------------------------------------------------------ #

    @filter.llm_tool(name="special_day_manage")
    async def special_day_manage(
        self,
        event: AstrMessageEvent,
        action: str,
        name: str = "",
        date: str = "",
        description: str = "",
        tone: str = "",
        day_id: str = "",
        scope: str = "session",
        enabled: str = "",
        priority: int | None = None,
        days: int = 7,
        clear_description: bool = False,
        confirm: bool = False,
    ) -> str:
        """管理或查询特殊日程（节假日、纪念日、生日、玩梗日与自定义日期）。

        使用契约：
        - 只有用户明确要求“记住/添加/修改/删除某个特殊日期”时才调用 create/update/delete；不要因为聊天里随便提到日期就写入。
        - 查询类动作：
          - today：今天匹配的特殊日程（内置 + 当前范围自定义）；
          - upcoming：未来 days 天内（含今天，1~90）即将到来的特殊日程（适合回答“明天什么节/这周有什么节日/离春节或生日还有几天”）；
          - list：列出当前范围的自定义日程（含停用项，便于拿 day_id 修改/删除）。
        - 写入类动作：create 需要 name 和 date；update/delete 需要 day_id；默认只操作当前会话，scope="global" 仅管理员。
        - 清空描述：update 时传 clear_description=true（不传时留空 description 表示保持原描述不变）。
        - tone 语气：festive（节日/祝福）、celebration（生日/庆祝/周年）、commemorate（纪念/缅怀/崇敬，适合伟人诞辰与历史事件纪念，会压制同日玩梗但不触发不庆祝禁令）、solemn（庄重公祭/烈士纪念日，会压制玩梗并提示不庆祝）、meme（玩梗）、neutral（普通背景）。

        Args:
            action(string): create、update、delete、list、today、upcoming 之一。
            name(string): 日程名称，例如“星澜的生日”“项目纪念日”。
            date(string): 日期规则，例如 7-21、每年 07-21、7月21日、周四、5月第2个周日、5月最后一个周一、农历八月十五、复活节、2026-11-11。
            description(string): 简短说明，最多 160 字。
            tone(string): festive、celebration、commemorate、solemn、meme、neutral 或中文别名（节日/生日/庆祝/缅怀/纪念/玩梗/普通）。
            day_id(string): update/delete 时的日程 ID（从 list 获取）。
            scope(string): session（当前会话，默认）或 global（全局，仅管理员）。
            enabled(string): update 时填 true/false；留空不修改启用状态。
            priority(int): 可选，排序优先级整数（默认 50，越大越靠前）。
            days(int): upcoming 查询天数，默认 7，范围 1~90。
            clear_description(bool): update 时为 true 则清空原描述。
            confirm(bool): 插件开启二次确认时，写入必须传 true。
        """
        if not self._cfg_bool("enable", True):
            return "特殊日程插件当前已关闭。"
        if self.store is None:
            return "自定义日程库不可用。"

        action = str(action or "").strip().lower()
        scope = str(scope or "session").strip().lower()
        if scope not in ("session", "global"):
            return "scope 只能是 session 或 global。"
        if scope == "global" and not self._is_admin(event):
            return "只有管理员可以管理全局日程。"

        if action in ("list", "列表"):
            return self._tool_list(event, scope)
        if action in ("today", "今天"):
            return self._tool_today(event, scope)
        if action in ("upcoming", "近期", "预告"):
            return self._tool_upcoming(event, scope, days)
        if action not in ("create", "add", "update", "delete", "del"):
            return "action 只能是 create/update/delete/list/today/upcoming。"

        if not self._can_manage_custom(event):
            return "当前配置不允许普通用户维护自定义日程。"
        if (
            self._cfg_bool("require_tool_confirm", False)
            and action in ("create", "add", "update", "delete", "del")
            and not confirm
        ):
            return "本次未写入：请先向用户确认，再次调用时传 confirm=true。"
        scope_key = self._scope_key(event, scope)

        enabled_value: bool | None = None
        enabled_text = str(enabled if enabled is not None else "").strip()
        if enabled_text:
            try:
                enabled_value = parse_bool(enabled_text)
            except ValueError as exc:
                return f"enabled 参数无效：{exc}"

        try:
            if action in ("create", "add"):
                if not str(name or "").strip() or not str(date or "").strip():
                    return "create 需要 name 和 date。"
                created = self.store.add(
                    name=name,
                    rule=date,
                    scope_umo=scope_key,
                    tone=tone or "neutral",
                    description=description,
                    priority=50 if priority is None else int(priority),
                    created_by=str(event.get_sender_id() or ""),
                )
                self._audit(event, "create", created)
                return (
                    f"已创建：{created['name']} | {rule_to_text(created['rule'])} | "
                    f"{normalize_tone(created['tone'])} | id={created['id']}"
                )

            if action == "update":
                if not str(day_id or "").strip():
                    return "update 需要 day_id。"
                desc_arg: str | None = (
                    "" if clear_description else (description if description else None)
                )
                updated = self.store.update(
                    day_id,
                    scope_key,
                    name=name or None,
                    rule=date or None,
                    tone=tone or None,
                    description=desc_arg,
                    priority=int(priority) if priority is not None else None,
                    enabled=enabled_value,
                )
                if updated is None:
                    return "没找到这个 id，或它不属于当前范围。"
                self._audit(event, "update", updated)
                return (
                    f"已更新：{updated['name']} | {rule_to_text(updated['rule'])} | "
                    f"{normalize_tone(updated['tone'])} | enabled={updated['enabled']} | id={updated['id']}"
                )

            if not str(day_id or "").strip():
                return "delete 需要 day_id。"
            deleted = self.store.delete(day_id, scope_key)
            if not deleted:
                return "没找到这个 id，或它不属于当前范围。"
            self._audit(event, "delete", {"id": day_id, "scope": scope})
            return f"已删除日程 id={day_id}。"
        except (TypeError, ValueError) as exc:
            return f"操作失败：{exc}"

    def _tool_list(self, event: AstrMessageEvent, scope: str) -> str:
        scope_key = self._scope_key(event, scope)
        items = (
            self.store.list_for_scope(scope_key, include_disabled=True)
            if self.store
            else []
        )
        if not items:
            return "当前范围没有自定义日程。"
        lines = ["当前范围的自定义日程："]
        for item in items:
            scope_text = "全局" if not item.get("scope_umo") else "本会话"
            lines.append(
                f"- {item['id']} | {item['name']} | {rule_to_text(item['rule'])} | "
                f"{normalize_tone(item.get('tone'))} | {scope_text} | enabled={item.get('enabled')}"
            )
        return "\n".join(lines)

    def _tool_today(self, event: AstrMessageEvent, scope: str) -> str:
        current = self._now_date()
        scope_key = self._scope_key(event, scope)
        matches = self._matches(current, scope_key)
        if not matches:
            return f"今天（{current:%m-%d}）没有匹配的特殊日程。"
        ordered = select_and_sort_matches(
            matches,
            suppress_meme_on_solemn=self._cfg_bool("suppress_meme_on_solemn", True),
            custom_overrides_builtin=self._cfg_bool("custom_overrides_builtin", True),
        )
        lines = [f"今天（{current:%Y-%m-%d}）的特殊日程："]
        for item in ordered:
            lines.append(
                f"- {item['name']}（{rule_to_text(item['rule'])} / "
                f"{normalize_tone(item.get('tone'))}）"
            )
        return "\n".join(lines)

    def _tool_upcoming(self, event: AstrMessageEvent, scope: str, days: int) -> str:
        span = max(1, min(int(days or 7), 90))
        scope_key = self._scope_key(event, scope)
        items = self._upcoming_matches(days=span, scope_umo=scope_key)
        if not items:
            return f"未来 {span} 天内没有匹配的特殊日程。"
        lines = [f"未来 {span} 天内的特殊日程："]
        for item in items[:30]:
            offset = item["days_from_now"]
            when = "今天" if offset == 0 else ("明天" if offset == 1 else f"{offset}天后")
            lines.append(f"- {item['date']}（{when}）{item['name']} [{item['tone']}]")
        if len(items) > 30:
            lines.append(f"……共 {len(items)} 条。")
        return "\n".join(lines)

    def _scope_key(self, event: AstrMessageEvent, scope: str) -> str:
        if str(scope or "").strip().lower() == "global":
            return ""
        return str(event.unified_msg_origin or "")

    def _is_admin(self, event: AstrMessageEvent) -> bool:
        is_admin = getattr(event, "is_admin", None)
        try:
            return bool(is_admin() if callable(is_admin) else is_admin)
        except Exception:
            return False

    def _audit(self, event: AstrMessageEvent, action: str, detail: dict[str, Any]) -> None:
        try:
            record = {
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "action": action,
                "umo": str(event.unified_msg_origin or ""),
                "sender": str(event.get_sender_id() or ""),
                "detail": detail,
            }
            path = self.data_dir / "audit.log"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            logger.info(
                "%s audit %s %s",
                PLUGIN_NAME,
                action,
                detail.get("id") or detail.get("name"),
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("%s 审计日志写入失败: %s", LOG, exc)

    # ------------------------------------------------------------------ #
    # WebUI 管理页 API（符合 AstrBot 4.30.5 astrbot.api.web 规范）
    # ------------------------------------------------------------------ #

    def _register_web_apis(self) -> None:
        specs = (
            ("webui/state", self._webui_state, ["GET"], "读取特殊日程状态与列表"),
            ("webui/create", self._webui_create, ["POST"], "创建自定义特殊日程"),
            ("webui/update", self._webui_update, ["POST"], "修改自定义特殊日程"),
            ("webui/delete", self._webui_delete, ["POST"], "删除自定义特殊日程"),
            ("webui/export", self._webui_export, ["GET"], "导出自定义特殊日程"),
            ("webui/import", self._webui_import, ["POST"], "导入自定义特殊日程"),
            ("webui/refresh-holidays", self._webui_refresh_holidays, ["POST"], "手动刷新法定节假日缓存"),
        )
        for route, handler, methods, desc in specs:
            try:
                self.context.register_web_api(
                    f"/{PLUGIN_NAME}/{route}", handler, methods, desc
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("%s WebUI 路由注册失败 %s: %s", LOG, route, exc)

    def _webui_payload(self) -> dict[str, Any]:
        if self.store is None:
            return {"ok": False, "error": "自定义日程库不可用"}
        # 返回全部自定义日程（含停用项与各会话日程），方便管理员完整管理与删除旧项
        all_rows = self.store.list_all()
        days = [self._webui_item(item) for item in all_rows]
        global_days = [item for item in days if not item["scope_umo"]]
        session_days = [item for item in days if item["scope_umo"]]

        current = self._now_date()
        today_all = self._matches(current, "")
        today_preview = (
            build_prompt_block(
                today_all,
                current=current,
                max_days=self._cfg_int("max_days", 3),
                suppress_meme_on_solemn=self._cfg_bool("suppress_meme_on_solemn", True),
                custom_overrides_builtin=self._cfg_bool("custom_overrides_builtin", True),
            )
            or ""
        )
        holiday_years = sorted(
            {
                str((item.get("rule") or {}).get("date") or "")[:4]
                for item in self.builtin_days
                if str(item.get("id") or "").startswith("cn_")
            }
        )
        return {
            "ok": True,
            "version": VERSION,
            "timezone": str(self._effective_timezone()),
            "today": current.isoformat(),
            "builtin_count": len(self.builtin_days),
            "holiday_years": holiday_years,
            "holiday_cache_updated": self._holiday_cache_updated,
            "today_preview": today_preview,
            "today_matches": [
                {
                    "name": item.get("name"),
                    "tone": normalize_tone(item.get("tone")),
                    "source": item.get("source") or "builtin",
                    "rule_text": rule_to_text(item["rule"]),
                }
                for item in select_and_sort_matches(
                    today_all,
                    suppress_meme_on_solemn=self._cfg_bool("suppress_meme_on_solemn", True),
                    custom_overrides_builtin=self._cfg_bool("custom_overrides_builtin", True),
                )
            ],
            "upcoming": self._upcoming_matches(days=14, scope_umo="")[:15],
            "disabled_builtin_ids": sorted(self._disabled_builtin_ids()),
            "builtin_days": self._webui_builtin_payload(),
            "days": global_days,  # 兼容旧前端读取
            "global_days": global_days,
            "session_days": session_days,
            "all_days": days,
        }

    def _webui_builtin_payload(self) -> list[dict[str, Any]]:
        disabled = self._disabled_builtin_ids()
        items = []
        for item in self.builtin_days:
            rule = item.get("rule") or {}
            tone = normalize_tone(item.get("tone"))
            category = str(item.get("category") or (
                "法定节假日" if str(item.get("id") or "").startswith("cn_")
                else ("农历节日" if str(item.get("id") or "").startswith("lunar_") else "内置常规")
            ))
            items.append({
                "id": str(item.get("id") or ""),
                "name": str(item.get("name") or ""),
                "rule": rule,
                "rule_text": rule_to_text(rule),
                "rule_input": _rule_to_input(rule),
                "tone": tone,
                "tone_label": TONE_LABELS.get(tone, "普通"),
                "category": category,
                "description": str(item.get("description") or ""),
                "priority": int(item.get("priority", 50) or 50),
                "scope_umo": "",
                "enabled": str(item.get("id") or "") not in disabled,
                "builtin": True,
            })
        items.sort(key=lambda x: (x["category"], x["id"]))
        return items

    async def _webui_state(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        return json_response(self._webui_payload())

    async def _webui_create(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        data = await request.json(default={})
        if not isinstance(data, dict):
            return error_response("请求体必须是 JSON 对象", status_code=400)
        scope_umo = str(data.get("scope_umo") or "").strip()
        try:
            created = self.store.add(
                name=data.get("name", ""),
                rule=data.get("date") or data.get("rule") or "",
                scope_umo=scope_umo,
                tone=data.get("tone") or "neutral",
                description=data.get("description") or "",
                priority=int(data.get("priority", 50)),
                enabled=parse_bool(data.get("enabled", True), True),
                created_by="webui",
            )
            self._webui_audit("webui_create", created)
            return json_response(
                {"ok": True, "day": self._webui_item(created), **self._webui_payload()}
            )
        except (TypeError, ValueError) as exc:
            return error_response(str(exc), status_code=400)

    async def _webui_update(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        data = await request.json(default={})
        if not isinstance(data, dict):
            return error_response("请求体必须是 JSON 对象", status_code=400)
        day_id = str(data.get("id") or data.get("day_id") or "").strip()
        if not day_id:
            return error_response("缺少 id", status_code=400)
        existing = self.store.get(day_id)
        if existing is None:
            return error_response("没找到该日程", status_code=404)
        # 按该条日程实际的 scope_umo 更新（支持在 WebUI 编辑全局与会话级日程）
        target_scope = str(existing.get("scope_umo") or "")
        try:
            enabled_val = (
                parse_bool(data["enabled"]) if "enabled" in data else None
            )
            priority_val = (
                int(data["priority"])
                if "priority" in data and str(data["priority"]).strip() != ""
                else None
            )
            updated = self.store.update(
                day_id,
                target_scope,
                name=data.get("name") if "name" in data and str(data.get("name") or "").strip() else None,
                rule=data.get("date") or data.get("rule") or None,
                tone=data.get("tone") or None,
                description=data.get("description") if "description" in data else None,
                priority=priority_val,
                enabled=enabled_val,
            )
            if updated is None:
                return error_response("没找到该日程", status_code=404)
            self._webui_audit("webui_update", updated)
            return json_response(
                {"ok": True, "day": self._webui_item(updated), **self._webui_payload()}
            )
        except (TypeError, ValueError) as exc:
            return error_response(str(exc), status_code=400)

    async def _webui_delete(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        data = await request.json(default={})
        if not isinstance(data, dict):
            return error_response("请求体必须是 JSON 对象", status_code=400)
        day_id = str(data.get("id") or data.get("day_id") or "").strip()
        if not day_id:
            return error_response("缺少 id", status_code=400)
        existing = self.store.get(day_id)
        if existing is None:
            return error_response("没找到该日程", status_code=404)
        # 管理员 WebUI 可删除任意日程（全局或会话遗留项），修复“无法删除旧日程”问题
        deleted = self.store.delete(day_id, scope_umo=None)
        if not deleted:
            return error_response("删除失败", status_code=404)
        self._webui_audit(
            "webui_delete",
            {"id": day_id, "name": existing.get("name"), "scope_umo": existing.get("scope_umo")},
        )
        return json_response({"ok": True, **self._webui_payload()})

    async def _webui_export(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        include_sessions = parse_bool(request.query.get("include_sessions", "false"), False)
        if include_sessions:
            days = [
                {
                    "name": item["name"],
                    "rule": item["rule"],
                    "tone": item["tone"],
                    "description": item.get("description", ""),
                    "priority": item.get("priority", 50),
                    "enabled": item.get("enabled", True),
                    "scope_umo": item.get("scope_umo", ""),
                }
                for item in self.store.list_all()
            ]
        else:
            days = self.store.export_scope(
                "", include_global=False, include_disabled=True
            )
        return json_response({"ok": True, "version": VERSION, "days": days})

    async def _webui_import(self):
        if self.store is None:
            return error_response("自定义日程库不可用", status_code=503)
        data = await request.json(default={})
        if not isinstance(data, dict):
            return error_response("请求体必须是 JSON 对象", status_code=400)
        payload = data.get("data", data)
        if isinstance(payload, str):
            payload = _strip_code_fence(payload)
            if len(payload) > 1_000_000:
                return error_response("导入内容超过 1MB 限制", status_code=400)
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                return error_response(f"JSON 解析失败：{exc}", status_code=400)
        items = payload.get("days") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return error_response("数据必须是日程列表或包含 days", status_code=400)
        scope_umo = str(data.get("scope_umo") or "").strip()
        try:
            result = self.store.import_days(items, scope_umo)
        except ValueError as exc:
            return error_response(str(exc), status_code=400)
        for item in result["imported"]:
            self._webui_audit("webui_import", item)
        return json_response(
            {
                "ok": True,
                "imported": len(result["imported"]),
                "skipped": result["skipped"],
                "errors": result["errors"],
                **self._webui_payload(),
            }
        )

    async def _webui_refresh_holidays(self):
        message = await self._refresh_holidays()
        ok = "已更新" in message
        if not ok:
            return error_response(message, status_code=502, data=self._webui_payload())
        return json_response({"ok": True, "message": message, **self._webui_payload()})

    @staticmethod
    def _webui_item(item: dict[str, Any]) -> dict[str, Any]:
        rule = item["rule"]
        return {
            "id": item["id"],
            "name": item["name"],
            "rule": rule,
            "rule_text": rule_to_text(rule),
            "rule_input": _rule_to_input(rule),
            "tone": normalize_tone(item.get("tone")),
            "tone_label": TONE_LABELS.get(normalize_tone(item.get("tone")), "普通"),
            "description": item.get("description", ""),
            "priority": int(item.get("priority", 50)),
            "scope_umo": str(item.get("scope_umo") or ""),
            "enabled": bool(item.get("enabled", True)),
            "category": str(item.get("category") or "自定义"),
            "builtin": False,
        }

    def _webui_audit(self, action: str, detail: dict[str, Any]) -> None:
        try:
            record = {
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "action": action,
                "umo": "webui",
                "sender": "dashboard",
                "detail": detail,
            }
            with (self.data_dir / "audit.log").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            logger.info(
                "%s audit %s %s",
                PLUGIN_NAME,
                action,
                detail.get("id") or detail.get("name"),
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("%s WebUI 审计写入失败: %s", LOG, exc)


def _strip_code_fence(text: str) -> str:
    cleaned = str(text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _rule_to_input(rule: dict[str, Any]) -> str:
    """编辑表单回填友好的可解析文本（不再塞 raw JSON）。"""
    rtype = rule.get("type")
    if rtype == "solar":
        return f"{int(rule['month']):02d}-{int(rule['day']):02d}"
    if rtype == "one_time":
        return str(rule.get("date") or "")
    return rule_to_text(rule)
