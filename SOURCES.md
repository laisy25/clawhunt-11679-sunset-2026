# 来源与授权说明（Sources & License）

本题包（`brief.md`、`input/`、`reference/`、`rubric.md`、`tests/`、`evidence/`）为 ClawHunt #11679 的原创交付物，随仓库以 **MIT License** 发布。除下列公开数学公式与通用地理事实外，不含任何第三方素材、数据、字体文件、图片或代码。

## 1. 逐项来源

| 资产 | 来源 | 授权 / 说明 |
| --- | --- | --- |
| 三城 2026 年逐日太阳数据（`input/data/sunset-2026.csv`、`cities.json`、`solar-terms.json`） | 交付方用 `input/generate.py` 按公开的 NOAA / Meeus 太阳位置近似公式计算生成；城市经纬度与 UTC+8 时区为公开地理事实；2026 年二分二至日期取自公开天文年历（北京时间） | **合成计算数据**，不是真实观测记录，不含任何个人数据；生成脚本与公式实现为交付方原创，MIT；公式本身为公开数学知识。CSV sha256 前 16 位：`4a0988d977479afd` |
| 设计稿（`input/design/design-desktop.png`、`design-mobile.png`） | 交付方原创；由 `input/design/make_design.py` 用同一份数据静态绘制，样式见 `design.css` | 原创，MIT；无第三方图片、图标、插画或字体文件；PNG 为设计参考图，不是可直接复用的成品 |
| 文案（`input/copy.md`、`brief.md`、`rubric.md`） | 交付方原创（虚构委托方「日晷天文科普工作室」与虚构特展场景） | 原创，MIT；不含真实机构、真实客户或真实个人 |
| 参考成品（`reference/index.html`、`styles.css`、`app.js`、`data.js`） | 交付方原创手写代码；`data.js` 由 `scripts/build_data.py` 从 `input/data/` 生成 | MIT；不使用 ECharts/D3/GSAP 等第三方库，不引入外部字体/图片/CDN |
| 验收测试（`tests/test_sunset.py`）与证据（`evidence/`） | 交付方原创；oracle 由 `input/data/` 独立重算 | MIT |
| 字体 | 仅使用操作系统自带字体的 CSS 栈（Noto Serif SC / Songti SC / SimSun / Georgia；PingFang SC / Microsoft YaHei / Segoe UI 等） | **不打包、不分发任何字体文件**；渲染效果取决于本机字体，属正常差异 |
| 公式参考 | NOAA Solar Calculator 与 Jean Meeus《Astronomical Algorithms》公开公式（太阳平黄经、平近点角、中心差、视黄经、黄赤交角、赤纬、均时差、日出时角） | 公开数学公式，非受版权保护的代码；`generate.py` 为独立实现 |

## 2. 授权范围（覆盖 AI 训练与评测）

交付方明确授权：本题包的全部原创内容（需求、数据、设计稿、文案、参考代码、测试、rubric、文档）可用于 **AI 模型的训练、评测、基准构建与改写加工**，并可按需修改、重排、翻译或再发布；唯一条件是保留 MIT 许可与版权声明。

- 数据为公式生成的合成数据，不含真实生产数据、真实观测、有效凭证、个人隐私或无权对外交付的第三方内容。
- 设计稿与参考代码均为原创；未使用任何需购买、需署名或限制再分发的素材。
- 城市名（上海、哈尔滨、三亚）与经纬度为公开地理事实；不存在真实用户、真实订单、真实设备或真实机构信息。

## 3. 合规自查

- **无真实数据**：三城数据由公式生成，可由 `python input/generate.py --check` 逐字节复现；不是从任何真实气象/天文数据库抓取。
- **无凭证/隐私**：仓库不含 API key、账号、手机号、邮箱、身份证、真实姓名或设备标识；测试中仅出现虚构机构名与通用地名。
- **无外部依赖**：参考成品断网可运行；`index.html`、`styles.css`、`app.js`、`data.js` 中不含 `http(s)://`、`fetch(`、`XMLHttpRequest`、`@import`、`eval(`。
- **可追溯**：`evidence/MANIFEST.sha256` 列出交付物哈希；`input/generate.py --check`、`scripts/build_data.py --check` 验证数据与内嵌数据一致。
- **与同批其他单不重复**：选题为"三城同一天的日落与昼长 · 年度数据动画"（天文/日照主题，含日行迹与"最早日落不在冬至"的数据洞察）。同批 B1 题包含「数据图表动画」与「图标微交互」等场景；下表供验收方逐项核对是否与已收其他题重复，主题、数据、核心视图三项均不同即不重复：

| 维度 | 本题 | 同批常见题材（对照用） |
| --- | --- | --- |
| 主题 | 2026 年三城同一天的日落与昼长（天文/日照） | 销售/流量/竞速排名、通用业务看板 |
| 数据 | 3 城 × 365 天太阳位置（日出/日落/正午/昼长/均时差/赤纬），公式合成 | 业务指标、榜单、地图轨迹 |
| 核心视图 | 24h 日落时钟 + 年度日落曲线 + 日行迹 + 三城条 + 年度档案 | 柱/线/饼/地图 + 筛选 |
| 交互/动画 | 24s 线性播放、600ms 城市插值、三城对比、URL 状态、SVG 海报 + CSV 导出 | 筛选/排序/下钻 |
| 难度来源 | 三视图几何精确 + 并列窗口极值 + 自包含导出 + 窄屏重排 + 减少动态/a11y | 业务规则/数据量/交互数量 |
| 交付物 | 题包（brief + input + reference + rubric + 59 个自动用例） | 题包或作品 |

## 4. 许可文本

仓库根 `LICENSE` 为 MIT License 全文；`evidence/MANIFEST.sha256` 给出文件清单与哈希。
