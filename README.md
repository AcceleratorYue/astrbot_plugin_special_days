# 今天是什么日子 · `astrbot_plugin_special_days`

[![AstrBot](https://img.shields.io/badge/AstrBot-%3E%3D4.24%2C%3C5-5b6cff)](https://github.com/AstrBotDevs/AstrBot)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub](https://img.shields.io/badge/GitHub-AcceleratorYue%2Fastrbot__plugin__special__days-181717)](https://github.com/AcceleratorYue/astrbot_plugin_special_days)

给 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 加一个轻量的“今天是什么日子”感知：

- 当天命中节假日、生日/庆祝日、纪念日、玩梗日或自定义日程时，在 LLM 请求中追加一小段背景提示（支持 `system_prompt` 或 `temp_user` 临时消息块）；
- 由模型根据当前聊天上下文决定要不要提，不主动推送、不强制回复；
- 不额外调用 LLM，不修改消息链，不写对话历史；
- 内置日程只读本地 JSON，启动时仅在缓存过期（超过 24 小时或缺少当年/明年）时后台更新法定节假日。

当前版本 **0.11.0**。

## 功能

- **内置日程 346 条**（0.11.0 新增 `data/memorial_days.json` 共 60 条拓展日程，覆盖 6 大分类；世界地球日 4 月 22 日原已内置）
  - **伟人诞辰（19 条）**：毛泽东（12-26）、周恩来（3-5）、邓小平（8-22）、孙中山（11-12）、朱德（12-1）、刘少奇、陈云、李大钊、鲁迅（9-25）、孔子（9-28）、钱学森、邓稼先、钱三强、袁隆平（9-7）、金庸、老舍、梅兰芳、爱因斯坦、居里夫人等；
  - **先贤纪念（6 条，逝世纪念）**：毛泽东（9-9）、周恩来（1-8）、孙中山、鲁迅（10-19）、袁隆平与吴孟超院士同日缅怀（5-22）、金庸（10-30）；
  - **重大事件纪念（15 条）**：新增 `solemn` 级别的**七七事变纪念日（7-7）**与**烈士纪念日（9-30）**，以及辛亥革命、一二九运动、遵义会议、红军长征胜利、抗美援朝（10-25）、朝鲜停战协定、长津湖战役胜利（12-24）、第一颗原子弹爆炸成功（10-16）、**台湾光复纪念日（10-25）**、五卅运动、国际大屠杀纪念日、切尔诺贝利事故、马丁·路德·金纪念日等；
  - **官方纪念日（6 条）**：建党节（7-1）、香港回归纪念日（7-1）、澳门回归纪念日（12-20）、中国航天日（4-24）、人民警察节（1-10）、中国医师节（8-19）；
  - **主题日（8 条）**：世界水日/中国水周（3-22）、世界环境日（6-5）、315 消费者权益日、中国记者节、中国航海日、文化和自然遗产日、国家宪法日、国际和平日；
  - **考试日程（6 条）**：高考开考日（6-7）、考研初试（“已公布年份精确日期优先 + 12 月倒数第二个周末兜底”双层规则）、国考笔试（11 月最后一个周日）、上半年与下半年四六级笔试（6 月/12 月第二个星期六，已按中国教育考试网核实）；
  - 内置条目支持 `category` 分类字段，并可在配置 `disabled_builtin_ids` 中单独停用任意内置日程；
  - 公历固定日期：元旦、情人节、妇女节、劳动节、儿童节、国庆节、万圣节、平安夜、圣诞节、跨年等；
  - 纪念日：汶川地震纪念日、九一八、抗战胜利纪念日、国家公祭日等，默认 `solemn`；
  - 玩梗日：疯狂星期四（每周四）、0721、520/521、618、双十一、程序员节等；
  - 农历节日（2025–2036）：春节、元宵、除夕、端午、七夕、中秋、重阳、腊八、小年等；
  - 计算型节日：母亲节、父亲节、感恩节、复活节、美国阵亡将士纪念日（5 月最后一个周一）等；
  - 中国法定节假日/调休（2025–2027 快照 + 自动抓取）。
- **6 档语气分类**：在 `celebration`（庆祝/生日/周年）基础上，0.11.0 新增 **`commemorate`（纪念/缅怀/崇敬）**，专门承接伟人诞辰与重要历史事件纪念——会压制同日 `meme` 玩梗日，但不会触发 `solemn` 的“不庆祝”全局禁令；`solemn` 保留给七七事变、烈士纪念日、国家公祭日等严肃公祭；
- **当前会话与全局自定义日程**：指令、LLM 工具与 WebUI 维护，SQLite 持久化；
- **同日多日程保护**：有 `solemn` 纪念日时压制 `meme` 玩梗日；自定义同名优先；同名不同源时优先保留更重要语气与更高优先级；
- **近期预告**：支持查询未来 1–90 天内即将到来的日程（指令 / 工具 / 插件服务）；
- **AstrBot 4.30+ 插件服务**：发布 `special-days` 服务（`today_matches` / `today_summary` / `has_solemn_today` / `upcoming_days`），供 `inner_habitat` 等插件读取；
- **WebUI 管理页（对齐 AstrBot 4.30+ 规范）**：显式 `views:` 声明、外部 `type="module"` `app.js`、`style.css`、`icon.svg`、`window.AstrBotPluginView`、宿主主题 CSS 变量动态跟随、全部/全局/会话标签页、停用项管理、启停切换、今日注入预览、未来 14 天预告与手动刷新节假日。

## 安装

### 方式一：插件市场

在 AstrBot WebUI →「插件」→「插件市场」搜索 **今天是什么日子**，安装后重载。

### 方式二：GitHub

```bash
cd <AstrBot根目录>/data/plugins
git clone https://github.com/AcceleratorYue/astrbot_plugin_special_days
```

### 方式三：本地目录

把本仓库目录复制到 `<AstrBot根目录>/data/plugins/astrbot_plugin_special_days`，然后在 AstrBot WebUI →「插件管理」重载插件或重启 AstrBot。

本插件核心运行无额外第三方依赖；如需动态计算自定义农历规则，可自行安装可选依赖 `lunardate`。

## 使用

### 指令

```text
/特殊日 今天
/特殊日 近期 [天数]
/特殊日 列表
/特殊日 添加 <日期> <名称> [描述] [语气]
/特殊日 删除 <id>
/特殊日 导出
/特殊日 导入 <JSON>
/特殊日 刷新节假日（管理员）
/特殊日 帮助
```

日期格式：

| 写法 | 含义 |
|---|---|
| `7-21`、`每年 07-21`、`7月21日` | 每年 7 月 21 日 |
| `周四`、`每周四` | 每周四 |
| `2026-11-11` | 仅 2026-11-11 单次 |
| `5月第2个周日` | 每年 5 月第 2 个周日 |
| `5月最后一个周一` | 每年 5 月最后一个星期一（`nth=-1`） |
| `12月倒数第二个周六` | 每年 12 月倒数第二个星期六（`nth=-2`，支持 `-1`~-`5`） |
| `农历八月十五` | 每年农历日期（需环境已安装 `lunardate`） |
| `复活节` | 按公历复活节算法计算 |

语气：

| 值 | 中文别名 | 含义 |
|---|---|---|
| `celebration` | `生日`、`庆祝`、`周年`、`纪念日`、`喜庆` | 可自然送上祝福或轻快回应，不触发庄重压制 |
| `commemorate` | `缅怀`、`追思`、`崇敬`、`铭记`、`致敬`、`诞辰` | 纪念/缅怀/崇敬：合适语境下致敬，保持敬意、不玩梗（压制同日 meme，但不触发“不庆祝”警告） |
| `festive` | `节日`、`节庆` | 可自然接梗或祝福 |
| `meme` | `玩梗`、`梗`、`整活` | 可玩梗，但不要生硬 |
| `solemn` | `纪念`、`庄重`、`公祭`、`哀悼` | 保持庄重，不玩梗、不庆祝（会压制同日 `meme`） |
| `neutral` | `普通`、`中性`、`日常` | 只作为背景 |

示例：

```text
/特殊日 添加 10-17 星澜的生日 今天是星澜的生日！ celebration
/特殊日 添加 7-21 0721 网络玩梗日 meme
/特殊日 添加 2026-11-11 光棍节 单次玩梗 meme
/特殊日 近期 14
```

### WebUI 管理页

插件自带「今天是什么日子」独立视图页，在 AstrBot 插件详情页或侧栏打开：

- 查看插件版本、内置条数、今天/时区、节假日覆盖年份与缓存更新时间；
- **今日注入预览**与**未来 14 天日程预告**；
- 「全部 / 全局 / 会话」标签页切换：展示所有自定义日程（**包括已停用与会话遗留项**），支持搜索、新增、编辑（规则回填为可读文本）、一键启用/停用、优先级调整与页面内确认删除；
- **导出全局 / 导出全部** 与 **JSON 导入**（自动剥离 Markdown 代码块、支持指定作用域与严格布尔解析）；
- 一键**刷新节假日**。

### LLM 工具：`special_day_manage`

```text
action: create / update / delete / list / today / upcoming
```

参数：`action`、`name`、`date`、`description`、`tone`、`day_id`、`scope`、`enabled`、`priority`、`days`、`clear_description`、`confirm`。

- 只有用户明确要求“记住/添加/修改/删除某个特殊日期”时才调用写入动作；
- `today` 查询今天命中；`upcoming` 查询未来 `days`（1–90，默认 7）天日程；`list` 列出当前范围自定义日程（含停用项）；
- `update` 时留空 `description` 保持原描述不变；如需清空原描述，传 `clear_description=true`；
- 默认写当前会话；`scope=global` 仅管理员；
- 所有写入记录审计日志：`data/plugin_data/astrbot_plugin_special_days/audit.log`；
- 开启 `require_tool_confirm` 后写入必须传 `confirm=true`。

## 配置

配置文件：`data/config/astrbot_plugin_special_days_config.json`

| 键 | 默认 | 说明 |
|---|---|---|
| `enable` | `true` | 总开关 |
| `enable_builtin` | `true` | 内置日程开关 |
| `timezone` | `Asia/Shanghai` | 判断“今天”的时区（保存即时生效） |
| `inject_mode` | `system_prompt` | `system_prompt`（末尾追加，兼容旧版）或 `temp_user`（临时用户块注入，不落历史，保持 system prompt 缓存前缀稳定） |
| `max_days` | `3` | 一次最多注入几条（1–6） |
| `inject_in_group` | `true` | 群聊注入 |
| `inject_in_private` | `true` | 私聊注入 |
| `allow_user_custom` | `true` | 允许普通用户维护本会话自定义日程 |
| `suppress_meme_on_solemn` | `true` | 同日有 `solemn` 或 `commemorate` 日程时丢弃 `meme` 玩梗日 |
| `disabled_builtin_ids` | `[]` | 单独停用的内置日程 ID 列表（在 WebUI「内置日程」页可查看和一键复制 ID） |
| `custom_overrides_builtin` | `true` | 同日同名时自定义覆盖内置 |
| `require_tool_confirm` | `false` | LLM 工具写入是否需要 `confirm=true` |
| `holiday_auto_update` | `true` | 启动后台抓取（缓存超过 24 小时或缺少当年/明年时更新） |
| `holiday_update_url` | 空 | 自定义节假日 URL 模板（仅 `http/https`，支持 `{year}`） |
| `debug_log` | `false` | 记录注入日志 |

## 数据文件

```text
data/builtin_days.json       固定规则/纪念日/玩梗日
data/lunar_festivals.json    农历节日 one_time 快照（2025–2036）
data/holiday_cn_days.json    中国法定节假日/调休 one_time 快照（2025–2027）
data/computed_days.json      计算型节日（母亲节/父亲节/感恩节/复活节等）
```

## 开发与测试

```bash
python -m unittest discover -s tests -v
python scripts/package_plugin.py
```

## 许可证

MIT License，详见 [LICENSE](LICENSE)。
