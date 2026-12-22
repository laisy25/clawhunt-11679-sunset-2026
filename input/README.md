# 输入素材使用说明

本目录是作答者拿到的全部素材（与 `brief.md` 一起）。**参考成品与 rubric 不在其中**，由验收方保管。

| 目录 / 文件 | 用途 | 怎么用 |
| --- | --- | --- |
| `data/` | 三城 365 天逐日数据 | 读取 `sunset-2026.csv`（1,095 行）；城市元数据与节气在 `cities.json`、`solar-terms.json`；口径见 `data/README.md` |
| `design/design-desktop.png`、`design-mobile.png` | 设计参考图（1440 宽 / 390 宽整页） | 对照版式、色板、字体层级、标注位置；与 `design-notes.md` 一起看 |
| `design/design-notes.md` | 设计说明与 token | 关键色值、字号、间距、组件与响应式规则 |
| `design/design.css` | 设计系统样式（设计稿所用） | 可直接参考或改写为实现的样式；不强制照搬 |
| `design/make_design.py` | 设计稿生成脚本 | 可复现两张 PNG；仅作设计溯源，不是参考实现 |
| `copy.md` | 精确文案表 | 所有固定文案与动态文本格式；实现须逐字一致 |
| `generate.py` | 数据生成器 | `python generate.py --check` 校验数据可复现；可据此重算任意字段 |

## 快速开始

```sh
python input/generate.py --check      # 数据可复现校验
```

数据是**公式生成的合成数据**（NOAA/Meeus 近似，2026 年，UTC+8），不是真实观测记录，不含个人信息；授权见仓库根 `SOURCES.md`。设计稿、文案、数据均由交付方原创，允许在 AI 模型训练、评测与改写加工中使用。

## 不要做的事

- 不要修改 `input/` 下的数据来"凑"读数；实现必须按数据计算。
- 不要把设计稿 PNG 当背景图贴进页面——它只是视觉参考；成品必须是代码绘制的 SVG。
- 不要引入网络请求、外部字体/图片/图表库；成品需断网可运行。
