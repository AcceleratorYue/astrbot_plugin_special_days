# Changelog

## 0.11.0 (2026-12-26)

扩充内置名人诞辰、重大历史事件纪念日、主题日与固定考试日程（新增 `data/memorial_days.json` 共 **60 条**，内置日程总数由 286 增至 **346**），新增纪念缅怀专用语气分类 `commemorate` 与内置条目分类标签。

- **新增语气分类 `commemorate`（纪念/缅怀/崇敬）**：提示模型“适合在合适语境下纪念、缅怀或致敬，保持敬意、不玩梗，不必生硬播报”；与 `solemn` 一样会在开启 `suppress_meme_on_solemn` 时压制同日 `meme` 玩梗日，但不会触发 `solemn` 的“不庆祝”全局禁令，填补个人生日（`celebration`）与庄重公祭（`solemn`）之间的分类空白；支持别名 `缅怀/追思/崇敬/铭记/致敬/诞辰`（原 `纪念` 别名仍指向 `solemn` 以保持兼容）。
- **伟人诞辰（19 条，`commemorate`）**：毛泽东（12-26）、周恩来（3-5）、邓小平（8-22）、孙中山（11-12）、朱德（12-1）、刘少奇（11-24）、陈云（6-13）、李大钊（10-29）、鲁迅（9-25）、孔子（9-28）、钱学森（12-11）、邓稼先（6-25）、钱三强（10-16）、袁隆平（9-7）、金庸（3-10）、老舍（2-3）、梅兰芳（10-22）、爱因斯坦（3-14）、居里夫人（11-7）；生卒日期经公开权威资料核对。
- **先贤逝世纪念（6 条，`commemorate`）**：毛泽东（9-9）、周恩来（1-8）、孙中山（3-12）、鲁迅（10-19）、袁隆平与吴孟超院士同日缅怀（5-22）、金庸（10-30）。
- **重大历史事件纪念日（15 条）**：新增 `solemn` 级别的七七事变纪念日（7-7）与烈士纪念日（9-30）；其余用 `commemorate` 或 `neutral`：辛亥革命（10-10）、一二九运动（12-9）、遵义会议（1-15）、红军长征胜利（10-22）、抗美援朝（10-25）、朝鲜停战协定签署（7-27）、长津湖战役胜利（12-24，与平安夜并存说明）、中国第一颗原子弹爆炸成功（10-16）、台湾光复纪念日（10-25，2025 年设立）、五卅运动（5-30）、国际大屠杀纪念日（1-27）、切尔诺贝利核事故（4-26）、马丁·路德·金纪念日（1 月第 3 个周一）。
- **官方纪念日与主题日（14 条）**：建党节（7-1）、香港回归（7-1）、澳门回归（12-20）、中国航天日（4-24）、人民警察节（1-10）、中国医师节（8-19）、世界水日/中国水周（3-22，世界地球日 4-22 原已内置保留）、世界环境日（6-5）、315 消费者权益日（3-15）、中国记者节（11-8）、中国航海日（7-11）、文化和自然遗产日（6 月第二个周六）、国家宪法日（12-4）、国际和平日（9-21）。
- **考试日程（6 条，双层规则）**：高考开考日（6-7，`festive` 加油祝福）；考研初试采用“已官方公布年份 `one_time` 精确覆盖（2027 考研为 2026-12-19~20，研招网核实）+ 常年 `12月倒数第二个周六` 兜底”同名自动去重机制；国考笔试（11 月最后一个周日）；四六级笔试（上半年/下半年，6 月与 12 月第二个星期六——中国教育考试网 2026 年 6-13 / 12-12 已核实）。
- **规则与数据支持**：
  - `nth_weekday` 支持负数倒数（`nth=-1` 最后一个、`nth=-2` 倒数第二个……`nth=-5`），支持文本 `12月倒数第二个周六` 与 `rule_to_text` 往返解析；
  - 日程条目新增 `category` 分类字段（伟人诞辰 / 先贤纪念 / 重大事件纪念 / 官方纪念日 / 主题日 / 考试日程 / 历史纪念 / 网络玩梗等），`load_builtin`、法定节假日缓存、`store` 全链路透传；
  - 新增配置 `disabled_builtin_ids`（`list` 默认 `[]`）：单独停用任意内置日程 ID，无需修改 JSON 数据文件；
  - 润色植树节（关联孙中山逝世纪念与倡导植树）、建军节（南昌起义）、五四青年节（五四运动）描述；
  - WebUI 新增 **`内置日程` 标签页**与**分类筛选下拉框**：支持浏览/搜索全部 346 条内置日程、查看条目 ID 与分类，一键复制 ID 以加入 `disabled_builtin_ids`；语气下拉框加入 `commemorate`。
- 新增 `tests/test_memorial.py` 测试集（关键日期命中、考研精确覆盖与兜底、四六级周六核对、`commemorate` 压制玩梗但不触发“不庆祝”禁令、`nth` 负数与往返解析、`disabled_builtin_ids` 过滤），共 **69 项测试全部通过**。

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
