"""SpecialDays 官方插件间服务协议（AstrBot 4.30.4+）。"""

from __future__ import annotations

from typing import Any, Protocol

try:
    from .service_compat import service_contract
except ImportError:  # pragma: no cover
    from service_compat import service_contract  # type: ignore[no-redef]


@service_contract("special-days")
class SpecialDaysService(Protocol):
    """供内生生活空间、主动消息等插件读取当日及近期特殊日程与庄重氛围状态。"""

    async def today_matches(self, scope_umo: str = "") -> list[dict[str, Any]]:
        """返回今天匹配指定会话或全局的特殊日程列表。"""
        ...

    async def today_summary(self, scope_umo: str = "") -> str:
        """返回今天匹配的特殊日程提示文本，无匹配返回空串。"""
        ...

    async def has_solemn_today(self, scope_umo: str = "") -> bool:
        """今天是否包含庄重/纪念基调（solemn）的日程。"""
        ...

    async def upcoming_days(
        self, days: int = 7, scope_umo: str = ""
    ) -> list[dict[str, Any]]:
        """返回未来 days 天内（含今天）匹配指定会话或全局的特殊日程列表。"""
        ...
