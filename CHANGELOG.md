# Changelog

## 0.10.0 (2026-12-26)

全面对齐 AstrBot 4.30+ 插件视图规范、修复发布阻断项与多项数据/逻辑/WebUI 问题，并补齐 `celebration`（庆祝/生日）语气分类与近期预告能力。

### 合规与发布修复
- **`service_compat.py` 移除内置 `logging`**：删除 `import logging` 与 `logging.getLogger("astrbot")`，统一改为 `from astrbot.api import logger`（修复 0.9.1 未通过插件市场静态审核的原因）；
- **清理误提交的运行/测试文件**：从 git 移除 `data/cmd_config.json` 与 `data/t2i_templates/`，并在 `.gitignore` 与 `scripts/package_plugin.py` 中排除它们（保留 `data/*.json` 日程数据文件）；
- 补齐 `logo.png`（256×256）与视图图标 `views/special_days/icon.svg`。

### WebUI 对齐 AstrBot 4.30+ 规范与 Bug 修复
- `metadata.yaml` 显式声明 `views:`（`target: plugin_page`、标题、描述、图标）；`.astrbot-plugin/i18n/` 补充 `views.special_days` 与 `metadata` 多语言字段；
- 拆分 `views/special_days/index.html` 为外部 `app.js`（`<script type="module">`）与 `style.css`，改用 `window.AstrBotPluginView` 为主，移除手写 `bridge-sdk.js` 标签（由宿主自动注入）；
- 接入宿主 `--astrbot-color-*` 主题 CSS 变量并监听 `bridge.onContext()` 实时跟随浅/深色切换；
- 后端 Web API 改用标准 `error_response(..., status_code=...)` 返回正确 HTTP 状态码；
- **修复“停用日程消失”**：WebUI 列表与导出此前仅查 `enabled=1`，停用后无法再看到或重新启用；现展示全部日程；
- **修复“无法删除旧的会话遗留日程”**：WebUI 此前仅显示与删除全局（`scope_umo=""`）日程；现分成「全部 / 全局 / 会话」标签页，支持查看、编辑、启停与删除任意会话遗留日程；
- **修复编辑回填 raw JSON**：点击编辑时日期规则输入框回填人类可读规则（如 `10-17`、`5月第2个周日`、`2026-11-11`）；
- 新增优先级输入、搜索过滤、启停切换按钮、页面内确认弹窗（替代原生 `confirm()`）、**今日注入预览**、**未来 14 天日程预告**与**手动刷新节假日按钮**；
- 导入接口支持剥离 Markdown 代码块、指定目标作用域，并修复字符串 `"false"` 被 `bool("false")` 误判为 `True` 的 bug。

### 核心逻辑与数据修复
- **新增 `celebration`（庆祝/生日/周年）语气分类**：中文别名支持 `生日`/`庆祝`/`周年`/`纪念日`/`喜庆`，解决此前生日只能标成 `festive` 或误标成 `solemn`（触发“保持庄重、不庆祝”矛盾提示）的问题；
- **修复 `core/prompt.py` `_rank()` 语气排序写反**：原 `max()` 按正序 `tone_rank` 选择导致 `neutral` 压过 `festive` / `solemn`；现改为 `(-tone_rank, priority)`；
- **修复 `core/builtin.py` 丢失来源标签**：保留 `holiday_cn` / `lunar` 来源字段；
- **修复 `core/holiday.py` `merge_builtin_days` 丢弃同日不同名节日**：去重键改为 `(date, name)`；
- **修复美国阵亡将士纪念日规则**：`nth_weekday` 新增 `nth=-1`（`"last"` / `最后一个`），将 `computed_days.json` 修正为 5 月最后一个星期一（原 `nth=5` 在 2025/2026/2029/2030 年全部漏匹配）；
- **固化 2027 年法定节假日快照**（`holiday_cn_days.json` 覆盖 2025–2027 共 106 天，精简描述文案）；
- **支持 `每年 07-21` 往返解析与可选农历规则**（`lunar`，环境装有 `lunardate` 时动态换算）；
- **修复 `store.import_days` 去重口径**：仅与同 `scope_umo` 的全部条目（含停用）判重，允许会话导入覆盖全局的同名日程；
- **新增 `upcoming` 预告与 `clear_description`**：指令 `/特殊日 近期 [天数]`、工具 `special_day_manage(action="upcoming", days=7)` 与 `clear_description=true`、插件服务 `upcoming_days(days=7, scope_umo="")`；
- **`timezone` 热更新**、节假日缓存 24 小时新鲜度跳过重复抓取、URL scheme 白名单（仅 `http/https`）、新增 `inject_mode`（`system_prompt` / `temp_user` 临时消息块，保护 system prompt 缓存前缀）；
- 补全并修正离线单元测试，消除 `FakeCtx` 警告噪音。

## 0.9.1 (2026-12-17)

- 适配 AstrBot 4.30.5 官方插件间服务（`context.service`）：发布 `special-days` 服务（`today_matches` / `today_summary` / `has_solemn_today`）与类型存根，供 `inner_habitat` 等插件读取当日特殊日程。

## 0.9.0

- 新增法定节假日自动抓取（NateScarlet/holiday-cn）；
- 启动后台更新、缓存、离线兜底；
- 管理员 `/特殊日 刷新节假日`；
- 配置 `holiday_auto_update` / `holiday_update_url`。

## 0.8.0

- 插件中文展示名：「今天是什么日子」；
- 视图迁到 AstrBot 推荐的 `views/` 目录；
- 修复视图内联脚本早于 bridge SDK 执行导致“请从插件管理页打开”的问题；
- Web API 改用 `astrbot.api.web` 标准请求/响应 helper；
- 补齐 metadata 标准字段、LICENSE、requirements、.gitignore；
- 建立 GitHub 仓库并推送。

## 0.7.0

- 新增 WebUI 全局日程管理页；
- Web API state/create/update/delete/export/import；
- 打包脚本；
- 指令导入/导出。

## 0.6.0

- 指令 `/特殊日 导出`、`/特殊日 导入`；
- SQLite `export_scope` / `import_days`。

## 0.5.1

- `enabled` 改为可选更新；
- 指令写入审计；
- `require_tool_confirm`。

## 0.5.0

- LLM 工具 `special_day_manage`；
- 全局管理员权限与审计日志。

## 0.4.0

- 纪念日压制玩梗日；
- 自定义同名覆盖内置；
- 截断保留 solemn。

## 0.3.0

- 第 N 个星期几、复活节；
- 农历/法定节假日数据。

## 0.1.0

- 初始版本：公历、每周几、自定义日程和提示词注入。
