# AGENTS.md

`Swipe-Review` 既是 **Python 3.10+ 零第三方依赖的单文件交互式 HTML 渲染器**，也是 **AI Agent Skill**（`SKILL.md` + `references/`），用于把教材、考纲、真题或长讲义拆解为左右滑动、左黑板 + 右老师对话的自习卡片流课程。

本文件是人类贡献者与所有 AI 编码代理的共同约定；`CLAUDE.md` 引用本文件，规则只在这里维护。

## 目录结构

```text
SKILL.md                         Skill 主指令（触发条件、工作流与输出目录约定）
VERSION                          单一 SemVer 版本源（与 SKILL.md / pyproject.toml / 脚本同步）
CHANGELOG.md                     版本变更日志（Keep a Changelog）
pyproject.toml                   零第三方依赖 PEP 621 打包配置（暴露 swipe-review 统一 CLI）
references/
├── daily-study.md               左黑板 + 右对话拆卡原则与教学节奏
├── html-export.md               四类文档 JSON Schema、挖空/公式语法、CLI 与快捷键
├── prepare-and-plan.md          知识清单与备考计划规范
├── source-search.md             资料检索与范围核对约定
└── visual-map-design.md         总结思维导图视觉设计规范
scripts/
├── _shared/                     共享公共模块（palettes / math_cloze / assets / cli 流水线）
├── assets/                      外置单文件内联前端资源（CSS / JS，构建时嵌入 HTML）
├── cli.py                       统一零依赖 CLI（render / lint / build / map / schema / check-update）
├── render_swipe_day.py          每日课程 JSON → Swipe-Review 左右滑卡 HTML（零第三方依赖）
├── render_study_html.py         统一渲染入口：knowledge / plan / day / errors（零第三方依赖）
├── render_summary_map.py        总结导图 JSON → 可编辑 SVG（支持 --theme/--palette；可选 --png 依赖 Pillow>=9.1）
├── lint_study.py                零依赖静态校验与自动修复（Schema / 公式 / 挖空 / SVG / HTML）
├── check_update.py              轻量版本更新检查（24h ETag 缓存，离线静默跳过）
└── bump_version.py              校验（--check）与原子同步 6 处 SemVer 版本标识
examples/
├── day-lesson.json              原创理科每日课程示例 JSON（含双视图交互实验）
├── day-lesson-humanities.json   原创文科每日课程示例 JSON
├── knowledge.json               原创高等数学知识清单示例 JSON
├── plan.json                    原创高等数学备考计划示例 JSON
├── errors.json                  原创高等数学错题本示例 JSON（含主题自适应 SVG）
└── summary-map.json             原创总结复盘导图示例 JSON
site/
└── index.html                   GitHub Pages 在线试用站首页（支持 5 套护眼配色全站同步）
tests/
├── _helpers.py                  共享测试辅助工具（内联 JS 校验、Node 运行器、WCAG 对比度计算）
├── test_inline_markdown.py      行内 Markdown、挖空、公式保护、代码块/表格与 SVG ID 作用域测试
├── test_swipe_day.py            Swipe 每日课程渲染、前端交互运行时与移动端/无障碍测试
├── test_study_docs.py           四类文档渲染、跨文档导航、公式预览与五套配色对比度测试
├── test_lint_study.py           静态校验、自动修复、SVG 布局与 KaTeX 预检测试
├── test_render_summary_map.py   总结导图多分支布局、主题/配色与字体回退测试
├── test_check_update.py         版本更新检查、ETag/304 缓存与离线降级测试
└── test_cli_and_site.py         统一 CLI、示例站、版本同步、文档防漂移与容错测试
docs/images/readme/              README 展示素材与截图
requirements.txt                 仅列出可选 PNG 导图依赖 Pillow>=9.1
UPSTREAM.md                      演进自 yoli-mi/good-learning 的来源说明
```

## 常用命令

```bash
# 使用统一 CLI 渲染或批量构建整个目录（demo/ 已在 .gitignore 中）
python3 scripts/cli.py render examples/day-lesson.json demo/day-demo.html
python3 scripts/cli.py build examples --out-dir demo/batch-test

# 单独渲染每日卡片流课程或四类文档（支持 --kind knowledge|plan|day|errors）
python3 scripts/render_swipe_day.py examples/day-lesson.json demo/day-demo.html
python3 scripts/render_study_html.py examples/day-lesson.json demo/day-unified.html --kind day

# 查看任意文档类型的示例 JSON Schema（含 summary-map）
python3 scripts/cli.py schema day
python3 scripts/cli.py schema summary-map

# 渲染示例总结导图 SVG（支持 --theme light|dark|auto 与 --palette；加 --png 需 Pillow）
python3 scripts/render_summary_map.py examples/summary-map.json demo/summary-map.svg --theme auto

# 严格校验全部公开示例 JSON 与版本同步状态
python3 scripts/lint_study.py --strict examples/day-lesson.json examples/day-lesson-humanities.json examples/knowledge.json examples/plan.json examples/errors.json
python3 scripts/lint_study.py --kind summary-map --strict examples/summary-map.json
python3 scripts/bump_version.py --check

# 运行单元测试（环境安装 node 时会自动执行内联 JS 的 node --check 校验）
python3 -m unittest discover -s tests -v
```

> 建议本地同时安装 **Python 3.10+** 与 **Node.js**，以便完整触发 `tests/` 测试套件中的 `check_inline_js` 语法检查与前端运行时测试。

## 设计与工程红线

1. **零第三方渲染依赖 & 单文件自包含 HTML**
   - `scripts/render_swipe_day.py` 与 `scripts/render_study_html.py` 必须仅使用 Python 标准库（仅 `render_summary_map.py --png` 可选依赖 `Pillow>=9.1`）。
   - 生成的 HTML 必须可作为单文件直接离线打开；除既有 KaTeX / 字体 CDN 降级逻辑外，不得拆分出必须随附的本地资源包。

2. **向下兼容旧版 `good-learning` JSON Schema**
   - 不得破坏 `units[].explanation`（`list[str]`、v1 对象与 v3 双栏对象）、`units[].pitfalls`（字符串与对象）、`units[].examples[].steps`（`action`/`reason` 与 `board`/`talk`）等已有兼容路径。
   - 新增可选字段时须提供合理默认值，确保旧版 JSON 无需改字段仍可正常渲染。

3. **LaTeX、挖空与纯净上下文安全**
   - `==...==` 挖空解析必须保护行内代码（如 `` `a == b` ``）以及公式内单独出现的 `==`（如 `$$x == y$$`），避免误判。
   - 行内/块级公式内部的挖空须走 `\swipeCloze{...}` 宏，避免截断 `$` 定界符或把原始 `==` 透传给 KaTeX。
   - `#deck-context-data` 必须保存纯净的原始 Markdown/LaTeX（且将 `</` 转义为 `<\/`），保证「没听懂」生成的 AI 追问提示词不含 KaTeX 渲染噪声。

4. **视觉与交互一致性**
   - 保持安静护眼的自习室气质，不堆砌花哨动效或刺眼配色。
   - 改动 UI、样式或布局时，须同时兼顾浅色/深色主题、桌面端左右露边（约 `54px`）与移动端横竖屏自适应、`prefers-reduced-motion` 以及 Web Audio 静音偏好（`localStorage["swipe-review:sound"]`）。

5. **隐私与公开边界**
   - 严禁提交任何个人私有笔记、真题原卷、私有文件路径或私有链接。
   - 仓库内的示例 JSON、测试用例与 README 截图均须为原创、可公开内容。

## 代码与测试规范

- 修改渲染逻辑、挖空/公式解析或内联 JS 后，必须在 `tests/` 对应的领域测试模块中补充或更新测试。
- 不得通过删减测试、放宽断言或修改 CI 配置来强行让检查通过。
- 修改界面、排版或交互后，必须实际渲染 `examples/day-lesson.json` 并在浏览器中目检（浅色/深色、桌面/移动端），不要只凭代码判断效果。
- 更新脚本参数、Schema 字段或快捷键后，同步更新 `references/html-export.md`（及必要的 `SKILL.md` / `README.md`）。

## 分支、Issue 与 PR 规范

- **分支命名**：基于 `origin/main` 切出新分支，按改动类型命名为 `feat/...`、`fix/...`、`docs/...` 或 `skill/...`。
- **PR 与推送方式**：外部贡献者及较大功能改动通过 Pull Request 提交，待审阅与 CI 通过后合并；仓库维护者的小改动或文档更新可直接推送 `main`。
- **提交与 PR 标题**：PR 采用 Squash 合并。提交信息与 PR 标题推荐使用 Conventional Commits 前缀（`feat:` / `fix:` / `docs:` / `test:` / `refactor:`），中英皆可、言简意赅。
- **PR 正文**：说明修改原因与本地验证方式；涉及界面、布局或主题变动时请附截图；关联 Issue 使用 `Closes #123`。
- **Issue 规范**：功能建议类 Issue 标题开头使用 `【功能建议】` 标注；Bug 反馈请附上脱敏的最小可复现片段或公式原文。
