# 验收 rubric · 日落之前 · 2026

> 适用对象：`brief.md` + `input/` 的作答结果；参考成品见 `reference/`。逐项判定"是 / 否"，每项都须为"是"才通过。自动检查命令见 `README.md`（`python -m pytest -q`）。视觉项（V）与部分功能项（F）须在 1440×900 与 390×844 两个视口人工复核；其余项可由自动检查直接判定。

## 一、视觉（V）

| 项 | 判定为"是"的条件 | 主要验证 |
| --- | --- | --- |
| V1 | 1440 宽下呈现"页眉（品牌/城市切换/对比）→ 首屏（眉题/大标题/导语/工具）→ 主栅格（左：日落时钟 + 日行迹；右：年度日落图 + 时间轴 + 三城条）→ 年度档案 → 数据脚注"的层级；主视图明显大于辅助视图；无横向溢出；页面非空模板感 | 人工 + `test_viewport_no_horizontal_overflow`、`test_text_and_controls_do_not_overlap` |
| V2 | 深色暮光主题：底色 `#0A0E22`、主文字 `#F6F0E4`、暖色 `#FFB454/#FF7A45/#FFD27A` 只用于太阳、昼光与极值；三城色与 `cities.json` 一致（上海 `#F7B267`、哈尔滨 `#8ECAE6`、三亚 `#EF7C8E`）；标题/大数字为衬线气质、界面为无衬线；数字等宽对齐；正文与背景对比清晰 | 人工 + `test_design_reference_is_real_and_matches_tokens`、`test_design_mock_matches_reference_layout_tokens` |
| V3 | 二分二至参考线与标签、最早/最晚日落括号与文字、当前日游标与圆点、三城条、年度档案、日行迹二分二至点均齐全且位置正确；标注不压住数据点、彼此不重叠、不超出图表；1440 与 390 下关键读数不被遮挡或裁切 | 人工 + `test_chart_annotations_match_data`、`test_text_and_controls_do_not_overlap` |
| V4 | 390×844 下无横向溢出；年度曲线切换为窄版（减少月份/纵轴刻度、相对字号放大，渲染后刻度文字 ≥ 9 px）；按钮、城市切换、三城条可点高度 ≥ 36 px；信息顺序自然（时钟 → 曲线 → 三城条 → 日行迹 → 年度档案） | `test_viewport_no_horizontal_overflow` + 人工 |
| V5 | 关键色值、城市色、标题/标注/控件/读数文案与 `input/design/design-notes.md`、`input/copy.md` 一致；整体气质与设计稿一致（间距、圆角、阴影允许合理微调，不得改成浅色或另一套视觉语言） | 人工 + `test_design_mock_matches_reference_layout_tokens` |

## 二、功能（F）

| 项 | 判定为"是"的条件 | 主要验证 |
| --- | --- | --- |
| F1 | 断网直接打开可运行；加载期间无任何网络请求、无未捕获异常与 console error；初始为上海 / 6 月 21 日 / 单城 / 暂停 / 1×，hash 为 `#city=shanghai&day=172&compare=0`；初始读数 04:50 / 19:01 / 14 时 11 分 / +0 分 | `test_offline_boot_no_network`、`test_initial_state` |
| F2 | 1× 播放约 24 s 走完 364 天（1 s 约前进 15 天；2× 约 30 天/秒；0.5× 约 7.6 天/秒）；暂停后日期不再变化；到 12 月 31 日自动停止；末尾再按播放从 1 月 1 日开始；滑杆、`←/→`、`Home/End` 精确定位且暂停播放 | `test_playback_rate_and_pause`、`test_playback_speed_buttons`、`test_playback_ends_and_restarts`、`test_keyboard_controls` |
| F3 | 页眉城市按钮与三城条均可切换城市；单城切换时曲线/昼弧 600 ms 插值过渡（减少动态时立即完成），读数与三城条立即更新，切换会暂停播放；对比开关叠加三曲线、三同心昼弧、三组日出/日落标记、三行迹、三圆点、图例，隐藏极值标注与节气标记，关闭后恢复单城 | `test_city_switch_morphs_and_updates`、`test_compare_toggle`、`test_dial_compare_mode_three_arcs`、`test_chart_compare_mode_three_curves`、`test_analemma_compare_mode` |
| F4 | 悬停图表显示浮层（日期 + 节气 + 当前城/三城日落与昼长；`data-day` 为最近日期；有十字线与悬停点），离开隐藏；点击图表定位到最近日期并暂停；悬停/点击不改变选中城市 | `test_chart_hover_tooltip_and_click`、`test_chart_hover_compare_shows_three_cities` |
| F5 | hash 直达、刷新、手动修改均生效；非法/缺失值回退默认（上海/172/0）；状态变化用 `replaceState` 同步；复制链接在页面上显示含当前 hash 的 URL | `test_hash_deeplink_restores_state`、`test_hash_invalid_values_fall_back`、`test_hash_updates_on_interaction`、`test_copy_link_shows_current_url` |
| F6 | `导出 SVG` 下载 `sunset-2026-<city>-<MMDD>.svg`：1200×960 自包含海报（`viewBox="0 0 1200 960"`），含标题/城市/日期/节气/读数/三视图/年度档案/来源脚注，无脚本/图片/外链，可单独在浏览器打开渲染；`导出 CSV` 下载 `sunset-2026-<city>.csv`：UTF-8 BOM + CRLF、9 列、365 行，随选中城市变化 | `test_export_svg_is_standalone_current_frame`、`test_export_csv_matches_data` |
| F7 | 全部控件可 Tab 到达且焦点可见；`aria-pressed`、`aria-label`、`aria-valuetext` 正确；live region 在非播放状态手动改变日期/城市时播报"日期 节气，城市日落 HH:MM，昼长 H 时 MM 分。"，播放时不逐帧刷屏；`prefers-reduced-motion: reduce` 下环境动画与过渡关闭、城市切换立即完成、播放仍可用 | `test_accessibility_contract`、`test_reduced_motion_disables_ambient_and_morph` |

## 三、定量结果（Q）

| 项 | 判定为"是"的条件 | 主要验证 |
| --- | --- | --- |
| Q1 | 任意（城市, 日期）的日期、节气、日出、日落、昼长、较昨日、三城条、年度档案与 `input/data` 完全一致（自动检查覆盖 14 组，含 1/1、二分二至、最早/最晚日落日、12/31）；"较昨日"1 月 1 日为 `—`，其余为当日昼长 − 前一日昼长 | `test_readouts_match_oracle`、`test_extremes_are_windows_not_single_days` |
| Q2 | 三城的最早/最晚日落、最长/最短昼均按"并列日期窗口"给出起止日期与时刻/时长；图表标注的 `data-start-day`/`data-end-day`/`data-time` 与数据一致；最早日落窗口结束日均早于冬至（12/21） | `test_extremes_are_windows_not_single_days`、`test_chart_annotations_match_data`、`test_readouts_match_oracle` |
| Q3 | 昼弧起止角 = 日出/日落 ÷ 1440 × 360；弧端点、日出/日落标记、太阳图标的实际渲染角度与 `data-angle` 一致（±3°）；夜弧为补弧；对比模式三条昼弧与三组标记角度正确 | `test_dial_angles_and_positions`、`test_dial_compare_mode_three_arcs` |
| Q4 | `chart-plot` 声明的绘图区与映射正确：x 为第 1–365 天线性、y 为 15:30–19:40 线性；曲线经过全部 365 个数据点（偏差 ≤ 1.5 用户单位）；游标与圆点落在当前日映射点；二分二至参考线位置与 `data-day` 一致 | `test_chart_mapping_and_curve`、`test_chart_compare_mode_three_curves` |
| Q5 | 日行迹 x = `solar_noon − 720`（分钟）、y = 赤纬（°），y 范围 −25…25；曲线经过 365 个 `(offset, declination)` 点（偏差 ≤ 2 用户单位）；当前日点与四个节气点位置正确；对比模式 x 范围覆盖三城并集 | `test_analemma_curve_and_markers`、`test_analemma_compare_mode` |
| Q6 | CSV 每行 9 字段与数据逐项一致（时刻、昼长、`change_minutes` 首行 0 与逐日差、均时差 1 位小数、赤纬 2 位小数）；导出 SVG 文本含当前城市/日期/节气/日落/昼长与极值窗口，且无外链 | `test_export_csv_matches_data`、`test_export_svg_is_standalone_current_frame` |

## 四、来源与范围（S）

| 项 | 判定为"是"的条件 | 主要验证 |
| --- | --- | --- |
| S1 | 四部分齐全：原始需求（`brief.md` R1–R3 与可验收契约）、输入素材（`input/` 数据/设计稿/文案/生成器）、参考成品（`reference/` 可运行代码 + 运行说明）、验收 rubric（本文件）；`input/generate.py --check` 与 `scripts/build_data.py --check` 可复现 | `test_four_parts_present`、`test_data_is_reproducible_from_formulas` |
| S2 | 来源与授权可追溯：`SOURCES.md` 说明数据由公开 NOAA/Meeus 公式合成、设计稿/文案/代码为交付方原创，授权覆盖 AI 训练、评测与改写，MIT `LICENSE`；无真实个人信息、凭证、外部素材或网络请求 | `test_sources_license_and_offline_assets`、`test_offline_boot_no_network` |
| S3 | 属"数据图表动画 · Visual Coding SVG 与动画 · 专家"：手写 SVG 三视图 + 播放/对比/导出/响应式/无障碍的真实复杂度；不与同批其他题重复（天文日落主题、三城同一天对比、日行迹）；不含后端/账号/真实观测数据 | 人工 + `test_four_parts_present` |

## 五、需求与测试对应

| 需求 | 成品入口 | 检查项 | 测试 |
| --- | --- | --- | --- |
| R1 静态三视图、三城条、年度档案、设计稿 | `index.html` 各面板 | V1–V5、Q1–Q5 | `test_initial_state`、`test_readouts_match_oracle`、`test_dial_angles_and_positions`、`test_chart_mapping_and_curve`、`test_analemma_curve_and_markers` |
| R2 播放、速度、键盘、城市切换动效、减少动态、无障碍 | 时间轴与播放按钮 | F2、F3、F7 | `test_playback_rate_and_pause`、`test_playback_speed_buttons`、`test_playback_ends_and_restarts`、`test_keyboard_controls`、`test_city_switch_morphs_and_updates`、`test_reduced_motion_disables_ambient_and_morph`、`test_accessibility_contract` |
| R3 对比、hash、导出、复制链接、窄屏 | 对比开关、工具按钮、分享 | F3–F6、V4、Q6 | `test_compare_toggle`、`test_hash_deeplink_restores_state`、`test_hash_invalid_values_fall_back`、`test_hash_updates_on_interaction`、`test_copy_link_shows_current_url`、`test_export_svg_is_standalone_current_frame`、`test_export_csv_matches_data`、`test_viewport_no_horizontal_overflow` |
| 四部分、来源授权、可复现 | `brief.md`、`input/`、`reference/`、`rubric.md`、`SOURCES.md` | S1–S3 | `test_four_parts_present`、`test_data_is_reproducible_from_formulas`、`test_sources_license_and_offline_assets`、`test_design_reference_is_real_and_matches_tokens` |

## 六、反例（出现即对应项判否）

- 读数写死为 6 月 21 日的值，切换城市/日期后不随数据变化。
- 用折线直接连点但不过数据点，或平滑曲线明显偏离数据（> 1.5 用户单位）。
- 时钟角度用"小时/24"近似而忽略分钟，或昼弧/标记实际位置与 `data-angle` 不一致。
- 把"最早日落"写成冬至当天，或只取并列平台的第一天而不给窗口。
- 播放时只动滑杆、曲线/时钟/日行迹不同步；到 12 月 31 日不停；末尾再播卡住。
- 城市切换瞬跳或仅淡入淡出，不做 600 ms 插值；减少动态时仍在做过渡。
- 对比模式不隐藏极值标注/节气标记，或夜弧仍显示导致画面拥挤。
- 导出 SVG 依赖外部 CSS/字体/图片，或只导出单个视图；CSV 缺 BOM/CRLF 或列数不对。
- 390 宽下页面横向滚动、图表刻度缩到不可读、按钮小于 36 px。
- 使用 ECharts/D3/GSAP/外部 CDN 或网络字体；设计稿 PNG 直接当背景贴图。
- 来源说明未覆盖训练/评测/改写，或含真实个人信息/凭证/未授权素材。
