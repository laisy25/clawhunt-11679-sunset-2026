# 日落之前 · 2026 年度日落数据动画（ClawHunt #11679）

一道 **Visual Coding · 数据图表动画（SVG 与动画）· 专家** 题目的完整题包：原始需求（三轮演进）、输入素材（数据 / 设计稿 / 文案）、可运行的参考成品、可判定 rubric、独立自动验收与实跑证据。

> 虚构委托方：日晷天文科普工作室（年度特展互动页）。**合成数据**：2026 年三城逐日太阳位置由公开 NOAA/Meeus 公式计算，不含真实观测与个人信息。

## 1. 题包四部分

| 部分 | 位置 | 说明 |
| --- | --- | --- |
| ① 原始需求 | `brief.md` | 像真实委托的三轮演进：R1 静态年度图 → R2 时间轴动画 → R3 对比/分享/导出/收口；含 `§4 可验收契约` |
| ② 输入素材 | `input/` | `data/`（3 城 × 365 天 CSV + 城市/节气 + 数据字典 + 生成器）、`design/`（1440/390 设计稿 PNG + 设计说明 + 生成脚本）、`copy.md`（精确文案） |
| ③ 参考成品 | `reference/` | 可离线运行的单页：手写 SVG 日落时钟、年度日落图、日行迹、三城条、年度档案；播放/对比/URL 状态/导出 SVG+CSV/响应式/无障碍 |
| ④ 验收 rubric | `rubric.md` | 21 项是/否判定：视觉 V1–V5、功能 F1–F7、定量 Q1–Q6、来源 S1–S3；附需求↔测试对应与反例 |

**作答者只拿 ① + ②**；`reference/`、`rubric.md`、`tests/`、`evidence/` 由验收方保管（题包目录里放在一起便于交付与复核；正式下发时请只给 `brief.md` 与 `input/`）。

## 2. 最短验收（复制即跑）

环境：Python 3.11+（实测 3.14）、pytest 9.2.0、Playwright 1.62.0 + Chromium；参考成品本身**不需要** Python/Node，浏览器直接打开即可。首次安装测试工具需联网（或离线缓存）。

```sh
python -m pip install pytest==9.2.0 playwright==1.62.0
python -m playwright install chromium

# 1) 一步验收：数据可复现 + 内嵌数据一致 + 全量自动验收
python input/generate.py --check && python scripts/build_data.py --check && python -m pytest -q
# 预期末三行：
#   OK: 1095 rows reproducible from formulas
#   OK: reference/data.js matches input/data
#   59 passed in 80.11s (0:01:20)

# 2) 干净环境从零启动判定（断网也可）
#    a. 直接打开 reference/index.html（file://）：标题应为「日落之前 · 2026 年度日落数据动画」，
#       初始读数 6月21日 / 夏至 / 日出 04:50 / 日落 19:01 / 昼长 14 时 11 分 / 较昨日 +0 分；
#    b. 或起本地服务器后检查页面与本地资源：
python -m http.server 8116 --bind 127.0.0.1
curl -s http://127.0.0.1:8116/reference/index.html | grep -c 'data-testid="dial-svg"'   # 预期 1
#    关闭服务按 Ctrl+C；首次安装测试工具需联网，运行网页本身无需安装与联网。

# 3) 重建设计稿（可选，需 Playwright）
python input/design/make_design.py      # 重写 input/design/design-desktop.png / design-mobile.png
```

参考成品运行：直接双击 `reference/index.html`（`file://` 可用，断网可用）；如浏览器限制本地文件，可在仓库根执行：

```sh
python -m http.server 8116 --bind 127.0.0.1
# 打开 http://127.0.0.1:8116/reference/
```

## 3. 参考成品做了什么

- **日落时钟**：24 小时环形，0 点在上、顺时针；昼弧 `#FFE4AC→#FFB454→#FF7A45`，夜弧 `#2C3468`；日出/日落标记与太阳图标按 `minutes/1440×360` 精确定位；圆心显示日期、节气、昼长；太阳光晕 5.6 s 呼吸。
- **一年里的日落**：365 天日落曲线（单调三次 Hermite 插值，PCHIP，不过冲且逐点经过数据），曲线下暮色渐变；二分二至参考线；最早/最晚日落"并列日期窗口"括号与标注；当前日游标与圆点；悬停十字线 + 浮层；点击定位。
- **日行迹**：x = 太阳正午相对 12:00 的偏差（分钟），y = 太阳赤纬（°）；Catmull-Rom 8 字；当前日点 + 二分二至点；对比模式叠加三城。
- **三城条 / 年度档案**：当前日三城日落与昼长、`今日三城日落相差 N 分钟`；最早/最晚日落与最长/最短昼窗口。
- **时间轴**：1× 为 24 s 走完 364 天（线性），0.5×/1×/2×；播放/暂停、滑杆、`←/→`、`Home/End`、`Space`；到 12/31 停住，末尾再播从 1/1 开始；手动定位暂停。
- **对比模式**：三曲线、三同心昼弧（上海 148 / 哈尔滨 128 / 三亚 108 半径）、三组日出/日落标记、三行迹、图例；隐藏极值标注与节气标记。
- **URL 状态**：`#city=…&day=…&compare=…`；直达/刷新/hashchange/非法回退；`replaceState` 同步。
- **导出**：1200×960 自包含 SVG 海报（三视图 + 年度档案 + 脚注）；UTF-8 BOM + CRLF 的 9 列 CSV；复制链接。
- **响应式 / 无障碍 / 减少动态**：≥1200 双栏、≤1080 单列、≤720 窄版图表（刻度渲染 ≥ 9 px）；焦点可见、`aria-pressed`、`aria-valuetext`、`aria-live`；`prefers-reduced-motion` 下停用环境动画与过渡，播放仍可用。

## 4. 验收与证据

| 证据 | 内容 |
| --- | --- |
| `evidence/tests.txt` | `python -m pytest -q` 原始输出（末行 `N passed`）；含独立 oracle 与浏览器断言 |
| `evidence/desktop-1440.png` | 1440 宽整页截图（上海 · 6/21 · 单城） |
| `evidence/compare-1440.png` | 对比模式截图（三曲线 / 三弧 / 三行迹） |
| `evidence/mobile-390.png` | 390×844 整页截图（窄版图表） |
| `evidence/export-poster.png` | 参考成品导出的 SVG 海报在浏览器中的渲染结果 |
| `evidence/export-sample.svg` | 导出 SVG 原文（可独立打开） |
| `evidence/export-sample.csv` | 导出 CSV 原文（含 BOM/CRLF） |
| `evidence/MANIFEST.sha256` | 交付物哈希清单 |
| `evidence/summary.md` | 验收对照摘要与实跑结果 |

自动测试覆盖（`tests/test_sunset.py`，独立 oracle 只读 `input/data`，不引用 `reference/app.js`）：四部分/来源/设计稿、数据可复现与不变量、离线启动、初始态、14 组逐日读数、极值窗口、时钟角度与渲染位置、年度曲线与日行迹几何（逐点采样）、悬停/点击、播放速率与端点、键盘、城市切换过渡、对比模式、hash 状态、复制链接、CSV/SVG 导出、减少动态、无障碍、4 个视口与控件不重叠、rubric 覆盖与测试映射。

## 5. 目录结构

```
clawhunt-11679/
├─ brief.md                 原始需求（R1–R3 + 可验收契约）
├─ rubric.md                验收 rubric（21 项是/否 + 对应 + 反例）
├─ README.md                本文件
├─ SOURCES.md               来源与授权（覆盖训练/评测/改写）
├─ LICENSE                  MIT
├─ input/
│  ├─ README.md             输入使用说明
│  ├─ copy.md               精确文案表
│  ├─ generate.py           数据生成器（--check）
│  ├─ data/                 sunset-2026.csv、cities.json、solar-terms.json、README.md
│  └─ design/               design-desktop.png、design-mobile.png、design-notes.md、design.css、make_design.py
├─ reference/
│  ├─ index.html            入口（断网可开）
│  ├─ styles.css            视觉系统
│  ├─ app.js                手写 SVG + 播放/对比/导出/无障碍
│  └─ data.js               由 input/data 生成的内嵌数据
├─ scripts/
│  ├─ build_data.py         生成/校验 reference/data.js
│  ├─ make_evidence.py      重建截图与导出样例
│  ├─ manifest.py           生成 evidence/MANIFEST.sha256
│  ├─ smoke.py              开发冒烟脚本
│  └─ inspect_*.py          数据核对辅助脚本
├─ tests/
│  └─ test_sunset.py        独立 oracle + Playwright 验收
└─ evidence/                实跑输出、截图、导出样例、清单
```

## 6. 干净环境复现

1. 安装 Python 3.11+ 与上述测试依赖（pytest 9.2.0、playwright 1.62.0、Chromium）。参考成品无需任何安装。
2. `python input/generate.py --check`、`python scripts/build_data.py --check` 应输出 OK。
3. `python -m pytest -q` 应全绿（见 `evidence/tests.txt` 的 passed 数）。
4. 断网打开 `reference/index.html`：初始为上海/6月21日；点播放、拖滑杆、切城市、开对比、导出 SVG/CSV、复制链接，逐项对照 `rubric.md`。

## 7. 边界

- 不含后端/账号/数据库/真实天文观测/地图/第三方 API；不含 Docker/云端 CI 记录（本机等价实跑，见 `evidence/`）。
- 字体仅用系统字体栈；不同操作系统字形略有差异属正常。
- 授权与来源见 `SOURCES.md`；修改边界见 `brief.md` §6 与投标方案 ⑦。
