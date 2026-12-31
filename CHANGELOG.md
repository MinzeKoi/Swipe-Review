# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 规范与 [Semantic Versioning](https://semver.org/lang/zh-CN/) 语义化版本约定。

## [Unreleased]

## [1.3.1] - 2026-12-31

### Changed
- **全局护眼配色对比度、分层阴影与语义色板升级（#41）**：修复 `forest/light` 配色在着色底色上的 3 处 WCAG AA（4.5:1）临界不足，升级 5 套配色浅/深色分层阴影、顶边高光与缓动令牌，并新增全套 `--info` / `--info-soft` / `--on-info` 语义色板（`mist` 主题改用柔和靛紫避免与蓝主色撞色）。
- **统一 SVG 图标与每日滑卡界面审美精修（#41）**：新增统一线性 SVG 图标替换功能性 emoji；顶栏转为无边框幽灵按钮、去掉导览页元数据与路线节点的嵌套套娃边框、柔化深色模式表面层级；平衡导览首屏左右重心（完成标志移至右栏、保留单一绿色主 CTA、隐藏重复页码与冗余 `导览` 胶囊）；拉开标题字阶与严格列对齐，顶部进度分段悬停改用 `scaleY` 零重排过渡。
- **内容卡、练习卡、设置浮层与试用站同步打磨（#41）**：移除内容卡头重复的「没懂?」入口；练习卡自评区下移至作答区下方且第 5 态按钮精简显示「另解待核对」（保留原有存储与导出语义）；设置浮层升级为单行 5 列护眼色块、走神提醒关闭态自动折叠并将打印与进度管理收进折叠区；同步打磨 `site/index.html`、`render_summary_map.py` 与 `references/daily-study.md` 视觉规范。

### Fixed
- **修复关键对比度、列表渲染与 Toast 遮挡问题（#41）**：修复 `.sc-mini-btn-danger:hover` 权重覆盖导致的红底低对比度 Bug、修复 `completion_criteria` 传入字符串列表时输出 Python 列表字面量的渲染 Bug、移除全部圆角单侧粗色条（`border-left: 3px/4px`）、修复滑卡模式下 `.swipe-toast` 遮挡底部操作栏以及 `site/index.html` 嵌套上下标对齐问题。

## [1.3.0] - 2026-12-29

### Added
- **五态练习自评与另解核对闭环（#34）**：在练习题自评中新增第 5 态 `与答案解法不一样/不确定对错`（含浅/深色按钮样式、总览徽章、复盘看板 `另解待核对` 计数及经典纵排统计），一键复制反馈时自动标注「与答案解法不一样 / 不确定对错（待核对）」并附带另解核对说明，同步更新 `SKILL.md` 与 `references/` 批改衔接规范。
- **做题时走神提醒自主策略（#35）**：取消练习卡默认隐式暂停/延长，在 `⚙ 设置` 走神提醒中新增「做题时提醒」三选一策略（`同平时` / `延长 2 倍` / `暂停`，默认 `同平时`），支持 `localStorage["swipe-review:idle-remind-exercise-mode"]`、顶层 `preferences.idle_remind_exercise_mode`、`lint_study.py` 校验及偏好变更差异导出。
- **长公式自适应缩放与主动拆行规范（#39）**：前端渲染层新增 `window.fitDisplayFormulas`（超宽 `.katex-display` 优先等比缩放至最低 `0.68×`，极端超长再回退横向滚动，并在切卡、总览切换、展开折叠区和窗口缩放时重算）与行内公式自然断行；同步在 `references/html-export.md` 与 `references/daily-study.md` 补充 `aligned` / `cases` 主动拆行规范。
- **时间演化动画、全课符号总字典与强化校验（#38）**：新增时间演化可播放 SVG/JS 动画实验规范、零基础模式《全课符号总字典》与公式逐项说明规范；强化 `scripts/lint_study.py` 的 HTML SVG `translate` 修复（保留自闭合标签与 `<g>` 变换回退）并新增纯 Python 轻量级内联 JS 预检。

### Changed
- **「答案在图片上」补充统一拍照说明（#37）**：在卡片流与经典纵排练习卡的「答案在图片上」提示文案中，明确说明可先在纸上标好题号，待全部练习完成后统一拍一张总的照片一并发送。

## [1.2.0] - 2026-12-26

### Added
- **统一零依赖 CLI 与 `pyproject.toml`**：新增 `scripts/cli.py`（支持 `python3 scripts/cli.py`、`python3 -m scripts.cli` 或安装后的 `swipe-review` 命令），提供 `render`、`lint`、`map`、`schema`、`check-update` 与批量构建 `build <subject_dir>` 子命令；`pyproject.toml` 保持零第三方运行时依赖（可选 `[png]` 依赖 `Pillow>=9.1`）。
- **版本同步与发布自动化**：新增 `scripts/bump_version.py`（支持 `--check` / `--dry-run` 与 6 处版本标识原子同步）以及 `.github/workflows/release.yml`（tag 触发自动校验、单测、精简 Skill zip 打包与 SHA256 校验和发布）。
- **完整四件套公开示例与试用站升级**：新增原创公开示例 `examples/knowledge.json`、`examples/plan.json`、`examples/errors.json`；升级 `examples/day-lesson.json` 交互实验为「去心邻域探针 + 实时联动趋势图」双视图；升级 `site/index.html` 与 GitHub Pages 流水线，支持 5 套护眼配色全站同步、全四件套在线体验、JSON 源码直达与主题化 `summary-map.html` 预览页。
- **离线自包含与 Markdown/题型增强**：支持 `--inline-katex DIR` 内联本地 KaTeX 资源实现 100% 离线渲染、多 CDN 容灾与离线源码提示；支持四类文档顶层 `links` 跨页导航与 `#kp-K01` 深链接、围栏代码块（带复制按钮）/引用块/嵌套列表、`quick_checks` 多选（`answers`）/填空（`kind: "fill"`）/判断（`kind: "boolean"`）、单元内 `cards` / `sequence` 自由编排、练习本地选图/粘贴预览与原生 `<canvas>` 草稿板、单卡耗时统计与折叠「速记」笔记、进度 JSON 导入导出与二刷重置，以及全套 `@media print` 打印样式。
- **思维导图、Linter 与更新器增强**：`render_summary_map.py` 支持 4–7 分支、动态标签宽度与双行换行、`--theme light|dark|auto`、`--palette`、`SWIPE_REVIEW_FONT` 与 `--schema`；`lint_study.py` 扩展五类文档 Schema/跨引用/`preferences` 校验、SVG 变换栈/安全边距/硬编码颜色检测、`stdin` KaTeX 预检与 `--dry-run`/`--diff`/`--strict`/`--no-katex`；`check_update.py` 支持 `ETag`/`304` 与升级后冷却期即时刷新。
- **交互快捷键、移动端手感与无障碍**：补充 `Shift+Space` 单步回退、`1–4` / `A–D` 快检作答、`T` 开关目录抽屉与 `?` 快捷键帮助面板；新增窄屏竖屏吸底「黑板/老师」切换条、触控板横滑切卡、边缘回弹、全面屏安全区与 `card.inert` / 焦点陷阱 / `prefers-reduced-motion`。
- **社区协作模板与拆分测试套件**：新增 `.github/ISSUE_TEMPLATE/` 与 `.github/PULL_REQUEST_TEMPLATE.md`；将单测拆分为 7 个领域模块并扩充至 101 项测试。

### Changed
- **模块化代码结构**：拆分公共渲染工具、配色定义与前端静态资源至 `scripts/_shared/` 与 `scripts/assets/`，保持单文件 HTML 输出与零第三方依赖不变；`knowledge` / `plan` 按需剔除冗余公式脚本。
- **渲染 CLI 流水线与四文档齐平**：`scripts/_shared/cli.py` 与渲染入口新增 `--write-fix`、`--strict`、`--no-katex` 与 `--inline-katex` 并支持致命 JSON 错误短路；知识清单/备考计划/错题本补齐纯净搜索、计数空态、撤销提示、动态新增今日复做、可选计时器与偏好变更导出。
- **文档与检索规范同步**：同步更新 `README.md`、`AGENTS.md`、`CONTRIBUTING.md`、`SKILL.md`、`references/html-export.md` 与 `references/source-search.md`。

### Fixed
- 修复设置弹层 `.sound-popover-row` / `.idle-reminder-row` 错位、`cloze_default: "revealed"` 对 KaTeX 公式挖空失效、`--layout classic` 渲染 v1/v3 讲解吐原始字典、全局 `Space` 误劫持聚焦按钮/挖空、音量 `1%` 重载冲到 `100%`、警示音效被 `stopPropagation()` 吞音、同页多 SVG `<defs>` ID 冲突、表格含绝对值/代码劈裂与转义 `\$` 误判、`copyText()` 连点覆盖按钮文案，以及暗色模式下交互实验 SVG 强制白底。

## [1.1.0] - 2026-12-25

### Added
- 静态校验器 `scripts/lint_study.py`（支持 `--auto-fix` 自动修复安全公式/挖空交叉嵌套与反斜杠转义问题，并集成至渲染脚本默认流程）。
- 外置顶栏「关于 Swipe-Review」按钮与一键「复制报告 Bug 或功能建议的提示词」预览编辑功能（含脱敏上下文与留空补充区）。
- 走神提醒自定义时长（`10 秒`–`60 分钟`）与可选「触发后持续响铃」模式，支持交互即停。
- 交互实验联动趋势图与图形相关例题强制配图规范（同步升级理科示例课程）。
- 偏好变更差异检测（`【偏好设置变更（供下次生成默认沿用）】`）与一键沉浸全屏模式（含 iframe/iOS 自动降级）。
- Skill 单一版本源 `VERSION` 与零依赖自动检查更新脚本 `scripts/check_update.py`（24 小时 ETag 缓存、限流回退与离线静默跳过）。

### Changed
- 顶栏收口为统一 `⚙ 设置` 弹层并移除常驻小红点角标，整合明暗主题、5 套护眼配色、0%–200% 音量、4×4 自定义音效、走神提醒与学习辅助选项。
- 练习题自评升级为四态自评（`独立做对` / `看提示做对` / `提示后无思路` / `做错`）。

## [1.0.0] - 2026-12-23

### Added
- 首个公开稳定版本：基于 `yoli-mi/good-learning` 重构为 Niri 露边风格的左右滑动卡片流 HTML 渲染器（左黑板 + 右老师对话）与 AI Agent Skill。
- 支持四类文档渲染（`knowledge` / `plan` / `day` / `errors`）、总结复盘导图 `render_summary_map.py`、公式内挖空 `\swipeCloze{...}`、双层「没听懂」救援抽屉、Web Audio 合成音效、全局常驻计时器与 GitHub Pages 在线试用站。
