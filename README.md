<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/logo-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/readme/logo-light.png">
  <img src="docs/images/readme/logo-light.png" width="420" alt="Swipe-Review logo">
</picture>

<br>

**把厚厚的 PDF 和长讲义，拆成一叠能左右滑的交互式 HTML 课程。**

[在线试用](https://minzekoi.github.io/Swipe-Review/) · [快速体验](#快速体验) · [卡片画廊](#打开页面就像坐进一间安静的自习室) · [安装 Skill](#安装为-ai-agent-skill) · [脚本与快捷键](#脚本一览) · [参与贡献](#参与贡献) · [致谢与许可](#致谢与许可证)

<br>

<a href="https://minzekoi.github.io/Swipe-Review/"><img src="https://img.shields.io/badge/Live_Demo-在线试用-2F5241?logo=githubpages&logoColor=white" alt="在线试用"></a>
<img src="https://img.shields.io/badge/Python-3.10%2B-2F5241?logo=python&logoColor=white" alt="Python 3.10+">
<img src="https://img.shields.io/badge/HTML_Renderer-零第三方依赖-4B7A62" alt="HTML 渲染零第三方依赖">
<img src="https://img.shields.io/badge/Layout-Niri_露边卡片流-52645A" alt="Niri 露边卡片流">
<img src="https://img.shields.io/badge/SFX-Web_Audio_合成-A95A42" alt="Web Audio 合成音效">
<a href=".github/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/MinzeKoi/Swipe-Review/ci.yml?branch=main&label=CI&color=2F5241&logo=githubactions&logoColor=white" alt="CI 状态"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3D5A4B" alt="MIT 许可证"></a>

<sub>单文件自包含 HTML · <a href="examples/day-lesson.json">理科示例</a> · <a href="examples/day-lesson-humanities.json">文科示例</a> · <a href="examples/knowledge.json">知识清单</a> · <a href="examples/plan.json">备考计划</a> · <a href="examples/errors.json">错题本</a> · <a href="references/html-export.md">Schema 规范</a> · <a href="CHANGELOG.md">更新日志</a> · <a href="CONTRIBUTING.md">参与贡献</a></sub>

</div>

<br>

<p align="center">
  <img src="docs/images/readme/hero-concept.png" width="100%" alt="Swipe-Review 概念卡片：左黑板点阵纸公式与主动回忆挖空，右老师口语化气泡与没懂这句按钮，左右两侧保留相邻卡片露边">
  <br>
  <sub>概念卡实拍（<code>examples/day-lesson.json</code>）：左侧点阵黑板摆公式与 <code>==挖空==</code>，右侧老师逐句开口讲，左右各露出一小条相邻卡片提醒你往哪翻。</sub>
</p>

> **为什么会有 Swipe-Review？**
>
> 平时让 AI 生成复习材料，吐出来的往往是一份越拉越长的 PDF 或网页讲义。公式挤成一团，滑到一半就走神；真看到哪一步跳步了，还得手动截图、框公式、再切回对话框打字问 AI。
>
> Swipe-Review 演进自 [`yoli-mi/good-learning`](https://github.com/yoli-mi/good-learning)。我们把「像 Niri 窗口一样居中聚焦、左右露边」的呼吸感搬进自习页，让 AI 先像真人老师一样开口聊天、点黑板、留白挖空，真卡住了也能就地抓起当前那一句和公式去问。

<br>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/workflow-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/images/readme/workflow-light.png">
    <img src="docs/images/readme/workflow-light.png" width="100%" alt="Swipe-Review 学习闭环：丢入材料 → 规划与拆卡 → 刷卡式学透 → 卡壳救援 → 回传更新闭环">
  </picture>
</p>

## 打开页面，就像坐进一间安静的自习室

一张卡只消化一个小点。桌面端左右边缘留出约 `54px` 的相邻卡细边，不抢视线，却让你一眼知道前后还有内容；手机或窄窗下自动改为上下堆叠，黑板与原题在上、讲解与作答框在下。

点开按钮、翻页、答对快检时，页面会用零依赖 Web Audio 合成轻快提示音；遇到避坑、答错或点下「没听懂」，声音切换成更醒目的双脉冲警示音。点开顶栏统一的 **`⚙ 设置`** 弹层，即可一站调节明暗主题、5 套护眼配色、0%–200% 音量滑块（默认 100% 清晰音量，支持最高 200% 增益并内置柔和限幅防破音）、一键静音、4×4 自定义音效与走神提醒，并自动记住偏好。

### 夜间深色模式

柔和墨绿底色配高亮块级 KaTeX 公式，深夜刷题不刺眼，主题偏好自动本地记忆。

<p align="center">
  <img src="docs/images/readme/dark-concept.png" width="100%" alt="夜间深色主题下的概念卡片，展示块级 LaTeX 公式与挖空胶囊">
</p>

### 3 秒快问快答，防“假懂”

左边出题，右边点选或填答，支持**单选、多选（`answers`）、填空（`kind: "fill"`）与判断（`kind: "boolean"`）**四种快检形态，配合键盘 `1–4` / `A–D` 快捷作答，马上判对错、给大白话解析，不让你点头以为懂了其实没懂。

<p align="center">
  <img src="docs/images/readme/quickcheck.png" width="100%" alt="3 秒快检微测卡，答题后右侧立即弹出正确反馈与解析">
</p>

### 动手拖一拖的交互实验

内嵌 IIFE 封装的 SVG/HTML 小实验，拖一拖滑块，亲眼看着点贴近分界点又在 `x = 1` 突然跳开。

<p align="center">
  <img src="docs/images/readme/widget.png" width="100%" alt="交互实验卡片：拖动滑块改变 x，观察曲线逼近趋势与孤立点">
</p>

### 分步规范板书与实战练习

例题左黑板锁住原题、同步写出规范步骤，右栏一句句带思路，每一步都能单点「? 这步没懂」；练习卡保留「Typst 输入 / LaTeX 输入（均支持实时公式预览）/ 答案在图片上」切换、折叠提示与解析、**五态自评（`独立做对` / `看提示做对` / `提示后无思路` / `做错` / `与答案解法不一样/不确定对错`）**与草稿本地保存。

<p align="center">
  <img src="docs/images/readme/example.png" width="100%" alt="分步例题卡片：左黑板固定题干与第 1、2 步推导，右老师逐句讲解并附带这步没懂按钮">
</p>

<p align="center">
  <img src="docs/images/readme/exercise.png" width="100%" alt="实战练习卡片：左黑板放原题与折叠提示解析，右栏提供 Typst 公式实时预览与四态自评">
</p>

### 卡住了？双层「没听懂」救援抽屉

每个老师气泡下面都有 `? 没懂这句`，例题每一步都有 `? 这步没懂`，随时按 `U` 也能唤出抽屉：

1. **第 1 层（离线先救）**：直接翻出预置的大白话解释和直觉类比，不用离开页面；
2. **第 2 层（带上下文追问）**：勾几个卡点标签（大白话 / 补中间推导 / 最简数字例子 / 易混对比），脚本从内嵌的纯净原始 Markdown/LaTeX 中打包黑板公式和当前这一句，一键复制提示词并自动记入「待追问清单」。

<p align="center">
  <img src="docs/images/readme/rescue.png" width="84%" alt="双层没听懂救援抽屉：第 1 层展示大白话与直觉类比，第 2 层提供卡点标签与带完整 LaTeX 上下文的 AI 追问提示词">
</p>

### 知识复盘导图

由 `render_summary_map.py` 导出可编辑 SVG（可选 PNG），把知识点与示例错题一一对应。

<p align="center">
  <img src="docs/images/readme/summary-map.png" width="100%" alt="由 render_summary_map.py 从 summary-map.json 渲染的学习复盘导图示例">
</p>

<details>
<summary>展开查看更多卡片实拍（易错避坑对照 / 收尾复盘看板）</summary>

<br>

**易错避坑对照**：红框点出常见错法，绿框写死正确铁律，右边用老师口吻拆开“为什么人爱在这里掉坑”。

<p align="center">
  <img src="docs/images/readme/pitfall.png" width="100%" alt="易错避坑卡片：红框常见踩坑对比绿框正确铁律，右侧搭配警报与护盾头像提示">
</p>

**收尾复盘看板**：汇总已刷卡片、快检答对、已自评练习和待追问清单，一键复制完整学习反馈；需要搭配手写答案时，按 `O` 一键切到干净的单列全览模式整页截图。

<p align="center">
  <img src="docs/images/readme/review.png" width="100%" alt="收尾复盘卡片：左黑板统计看板与临走速记，右栏一键复制完整学习反馈与展开全部按钮">
</p>

</details>

<details>
<summary>还有哪些小细节？</summary>

- **主动回忆挖空**：支持 `==关键词==`、`==$LaTeX$==` 以及公式内部 `$$... ==关键项== ...$$`（通过 `\swipeCloze` 渲染），点击或按 `Space` 逐个揭晓；行内代码里的 `a == b` 和单独的 `==` 不会误判。
- **围栏代码块与富文本**：支持 Markdown 三反引号围栏代码块（` ```lang ... ``` `）、嵌套列表、表格与块级引用，方便计算机/算法/编程课程在黑板展示清晰代码。
- **四文档互通导航与离线自包含**：`knowledge` / `plan` / `day` / `errors` 均支持顶层 `links` 互通导航条与打印友好样式（`@media print`）；传入 `--inline-katex <KaTeX dist 目录>` 可将 KaTeX CSS/JS 与字体直接内联为 100% 离线单文件 HTML。
- **全局常驻计时器**：顶栏 `⏱` 支持倒计时（`5 / 15 / 30 / 60` 分预设或自定义分钟）与正计时，切卡及「展开全部」模式下始终可见，可一键暂停/继续、重置、隐藏顶栏读数（后台继续计时）并在归零时弹出温和提醒与静音可控的轻柔提示音；自定义卡片还可通过 `data-timer-start` 或 `window.SwipeTimer` 同步驱动全局计时器。
- **统一偏好设置菜单、5 套护眼配色与外置「关于」面板**：顶栏收口为 `目录`、`展开全部`、`全屏`、`⏱`、`⚙ 设置`（无常驻小红点打扰）与外置直达 `关于` 按钮；设置内统一管理明暗主题、5 套自习室护眼配色（`forest` / `parchment` / `mist` / `plum` / `crisp`）、0%–200% 音量与一键静音、**翻页 / 做对 / 按键 / 提醒** 4×4 零依赖 Web Audio 自定义音效、**走神提醒（自定义 `10秒`–`60分钟` 时长 + 可选「触发后持续响铃」+「做题时提醒」`同平时 / 延长 2 倍 / 暂停` 自主选择**，未答快检/计时器运行/复盘/后台自动暂停，交互即停）、默认公式输入模式（`Typst` / `LaTeX`）、顶栏计时器显隐与默认挖空显示（遮挡/展开）。外置「关于 Swipe-Review」弹窗支持一键复制脱敏排查信息与**「复制报告 Bug 或功能建议的提示词」**（顶部留空补充并支持预览编辑）。
- **静态公式与排版校验（Lint）**：零依赖 `scripts/lint_study.py` 已接入渲染 CLI 默认流程（支持 `--auto-fix`、`--write-fix`、`--strict`、`--no-katex`），检出致命 JSON 错误即短路终止，拦截公式与挖空交叉嵌套（如 `==$...==$`）、未成对 `$` / `$$`、反斜杠转义丢失、SVG 越界/硬编码颜色、残留 `**` 或原始 LaTeX 源码外露。
- **自动检查更新与版本同步**：Skill 通过根目录 `VERSION` 维护单一版本号（`scripts/bump_version.py --check` 校验 6 处同步）；`scripts/check_update.py` 在 24 小时冷却缓存内轻量比对 GitHub 最新 Release / `VERSION`，发现新版本时温和提示更新方式，离线或失败时静默跳过（可设 `SWIPE_REVIEW_NO_UPDATE_CHECK=1` 关闭）。
- **向下兼容旧版 JSON**：原有 `good-learning` 每日课程 JSON 不用改字段，直接渲染为左黑板 + 右对话卡片流；新版本亦支持在单元内通过 `cards` / `sequence` 自定义卡片穿插顺序。
- **动效无障碍**：支持 `prefers-reduced-motion`，关掉系统动效后自动收敛过渡动画。
- **纯净公式上下文**：每张卡的原始 Markdown/LaTeX 单独写入 `#deck-context-data` JSON 块，复制追问提示词时不会混入 KaTeX 渲染噪声。

</details>

## 快速体验

### 在线试用（无需安装，打开即滑）

直接访问 [GitHub Pages 试用站](https://minzekoi.github.io/Swipe-Review/)（随 `main` 分支自动构建部署，支持 5 套护眼配色与明暗主题全站同步）：

- **[理科示例 · 双侧极限、分段点与连续性](https://minzekoi.github.io/Swipe-Review/stem.html)** — 双栏板书联动、公式内挖空 `\swipeCloze`、双视图滑块实验、Typst/LaTeX 练习与收尾复盘
- **[文科示例 · 毛概导论高频节点与定语辨析](https://minzekoi.github.io/Swipe-Review/humanities.html)** — 要件/定语挖空记忆、易混避坑对照、情形快检与三步材料案例拆解
- **[知识清单示例](https://minzekoi.github.io/Swipe-Review/knowledge.html)** · **[备考计划示例](https://minzekoi.github.io/Swipe-Review/plan.html)** · **[错题本示例](https://minzekoi.github.io/Swipe-Review/errors.html)** — 完整学习闭环四件套，顶部导航条互联跳转
- **[总结复盘导图示例（主题预览 / SVG）](https://minzekoi.github.io/Swipe-Review/summary-map.html)** — 由 `render_summary_map.py` 导出的可编辑矢量导图

### 本地渲染

只需 Python 3.10+，渲染 HTML 与使用统一 CLI 均不需要安装任何第三方包：

```bash
# 方式 1：直接使用统一 CLI（零依赖；也可 pip install -e . 后直接调用 swipe-review）
python3 scripts/cli.py render examples/day-lesson.json demo/day-demo.html
python3 scripts/cli.py build examples --out-dir demo/site-preview

# 方式 2：调用单个渲染脚本（100% 向下兼容）
python3 scripts/render_swipe_day.py examples/day-lesson.json demo/day-demo.html
python3 scripts/render_swipe_day.py examples/day-lesson-humanities.json demo/day-humanities.html
```

用浏览器直接打开生成的单文件 HTML 即可离线体验（如需 100% 断网渲染 KaTeX 公式，可传入 `--inline-katex /path/to/katex/dist`）。

> 如需使用 `render_summary_map.py` 额外导出 PNG 导图，请安装 `requirements.txt` 中的 `Pillow>=9.1`。

## 安装为 AI Agent Skill

把仓库克隆到你所用 Agent 的 skills 目录：

```bash
# Antigravity / 通用项目级 (.agents/skills)
git clone https://github.com/MinzeKoi/Swipe-Review.git .agents/skills/swipe-review

# Codex 全局示例
git clone https://github.com/MinzeKoi/Swipe-Review.git ~/.codex/skills/swipe-review
```

更新方式（发现新版本时任选其一）：
- **交给 AI Agent**：直接发一句「帮我更新 Swipe-Review Skill 到最新版」即可；
- **Git 安装**：在 Skill 目录执行 `git pull --ff-only`；
- **压缩包安装**：前往 [Releases](https://github.com/MinzeKoi/Swipe-Review/releases) 下载最新版覆盖原目录。

常用开场白：

```text
我准备期末/竞赛复习，每天能学两小时，请先帮我生成知识清单和备考计划
我是零基础，开始今天的学习（请用 Swipe-Review 卡片流）
这里是我回传的作答与「没听懂」卡片清单，请帮我逐项答疑并更新错题本
根据今天的知识和错题绘制总结思维导图
```

## 脚本一览

| 脚本 / 命令 | 作用 | 依赖 |
| :--- | :--- | :--- |
| `scripts/cli.py`（`swipe-review`） | 统一 CLI：`render` / `lint` / `build` / `map` / `schema` / `check-update` | Python 标准库 |
| `scripts/render_swipe_day.py` | 每日课程 JSON → Swipe-Review 左右滑卡 HTML（内置 Lint） | Python 标准库 |
| `scripts/render_study_html.py` | 统一渲染：`knowledge` / `plan` / `day` / `errors`（内置 Lint、支持 `--inline-katex`） | Python 标准库 |
| `scripts/lint_study.py` | 静态校验与自动修复公式、挖空、Schema、SVG 越界/硬编码颜色与排版问题 | Python 标准库 |
| `scripts/render_summary_map.py` | 总结导图 JSON → 可编辑 SVG（支持 `--theme` / `--palette` / `--schema` 与可选 PNG） | 标准库（PNG 需 Pillow） |
| `scripts/check_update.py` | 轻量检查 Skill 新版本（24h 缓存，离线静默跳过） | Python 标准库 |
| `scripts/bump_version.py` | 校验（`--check`）或原子同步全仓库 6 处 SemVer 版本号 | Python 标准库 |

参数说明与新旧兼容 JSON Schema 见 [references/html-export.md](references/html-export.md)；左黑板 + 右对话的拆卡原则见 [references/daily-study.md](references/daily-study.md)。

## 快捷键

| 按键 / 手势 | 功能 |
| :--- | :--- |
| 点击左右露边 / 触控左右滑 | 切到上一张 / 下一张 |
| `←` / `→` | 上一张 / 下一张 |
| `Space` / `Shift+Space` | 优先揭晓下一个挖空 → 推进对话 / 例题下一步 → 跳下一张；`Shift+Space` 反向回退 |
| `1–4` / `A–D` | 在 3 秒快检卡上快捷选择或切换对应选项 |
| `T` | 打开 / 关闭课程目录抽屉 |
| `U` | 打开当前卡的「没听懂」双层救援抽屉 |
| `O` | 在「左右滑卡流」与「展开全部（截图模式）」之间切换 |
| `F` | 一键进入 / 退出全屏专注模式（不支持原生 API 时自动降级） |
| `?` | 打开 / 关闭快捷键帮助面板 |
| `Esc` | 关闭关于弹窗、帮助面板、提醒条、设置/计时弹层、目录、救援抽屉或退出页内全屏 |

<details>
<summary>输出目录约定与测试命令</summary>

按科目组织的默认目录结构：

```text
科目或比赛/
├── 知识清单.html
├── 备考计划.html
├── 错题本.html
├── 源文件/
└── 每日学习/
    └── D001-YYYY-MM-DD/
        ├── 今日课程.html
        └── 源文件/  今日课程.json、学习记录.md、可选导图
```

运行单元测试：

```bash
python3 -m unittest discover -s tests -v
```

</details>

## 参与贡献

欢迎一起完善 Swipe-Review！无论是改进卡片交互与样式、修复公式/挖空与渲染脚本、打磨 Skill 拆卡提示词、补充原创示例课程 JSON，还是反馈使用中的小痛点，都非常欢迎。

- **有功能建议？** 欢迎直接提 [Issue](https://github.com/MinzeKoi/Swipe-Review/issues/new)，标题开头用 `【功能建议】` 标注即可。
- **想提 PR 或使用 AI 代理协同开发？** 请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [AGENTS.md](AGENTS.md) 了解本地验证命令和设计红线。

## 贡献者

<a href="https://github.com/MinzeKoi/Swipe-Review/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=MinzeKoi/Swipe-Review" alt="Swipe-Review 贡献者" />
</a>

## Star History

<a href="https://www.star-history.com/?repos=minzekoi%2Fswipe-review&type=date&legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=minzekoi/swipe-review&type=date&theme=dark&legend=top-left" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=minzekoi/swipe-review&type=date&legend=top-left" />
    <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=minzekoi/swipe-review&type=date&legend=top-left" />
  </picture>
</a>

## 致谢与许可证

- 本项目基于 [MIT License](LICENSE) 开源。
- 演进自 [`yoli-mi/good-learning`](https://github.com/yoli-mi/good-learning)，具体重构说明见 [UPSTREAM.md](UPSTREAM.md)。
- 仓库仅包含通用 Skill 指令、渲染脚本、原创示例与界面截图，不包含任何个人私有笔记或试卷原文。
