# AGENTS.md

`Swipe-Review` 既是 **Python 3.10+ 零第三方依赖的单文件交互式 HTML 渲染器**，也是 **AI Agent Skill**（`SKILL.md` + `references/`），用于把教材、考纲、真题或长讲义拆解为左右滑动、左黑板 + 右老师对话的自习卡片流课程。

本文件是人类贡献者与所有 AI 编码代理的共同约定；`CLAUDE.md` 引用本文件，规则只在这里维护。

## 目录结构

```text
SKILL.md                         Skill 主指令（触发条件、工作流与输出目录约定）
references/
├── daily-study.md               左黑板 + 右对话拆卡原则与教学节奏
├── html-export.md               四类文档 JSON Schema、挖空/公式语法与快捷键
├── prepare-and-plan.md          知识清单与备考计划规范
├── source-search.md             资料检索与范围核对约定
└── visual-map-design.md         总结思维导图视觉设计规范
scripts/
├── render_swipe_day.py          每日课程 JSON → Swipe-Review 左右滑卡 HTML（零第三方依赖）
├── render_study_html.py         统一入口：knowledge / plan / day / errors（零第三方依赖）
└── render_summary_map.py        总结导图 JSON → 可编辑 SVG（可选 --png 依赖 Pillow>=9.1）
examples/
├── day-lesson.json              原创示例每日课程 JSON（14 张卡片）
└── summary-map.json             原创示例总结导图 JSON
tests/
└── test_render_swipe.py         渲染器单元测试与内联 JS 语法校验（node --check）
docs/images/readme/              README 展示素材与截图
requirements.txt                 仅列出可选 PNG 导图依赖 Pillow>=9.1
UPSTREAM.md                      演进自 yoli-mi/good-learning 的来源说明
```

## 常用命令

```bash
# 渲染示例每日卡片流课程（demo/ 已在 .gitignore 中）
python3 scripts/render_swipe_day.py examples/day-lesson.json demo/day-demo.html

# 通过统一入口渲染每日课程（支持 --kind knowledge|plan|day|errors）
python3 scripts/render_study_html.py examples/day-lesson.json demo/day-unified.html --kind day

# 查看任意文档类型的示例 JSON Schema
python3 scripts/render_study_html.py --schema day

# 渲染示例总结导图 SVG（加 --png 需安装 requirements.txt 中的 Pillow）
python3 scripts/render_summary_map.py examples/summary-map.json demo/summary-map.svg

# 运行单元测试（环境安装 node 时会自动执行内联 JS 的 node --check 校验）
python3 -m unittest discover -s tests -v
```

> 建议本地同时安装 **Python 3.10+** 与 **Node.js**，以便完整触发 `tests/test_render_swipe.py` 中的 `check_inline_js` 语法检查。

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

- 修改渲染逻辑、挖空/公式解析或内联 JS 后，必须在 `tests/test_render_swipe.py` 中补充或更新对应测试。
- 不得通过删减测试、放宽断言或修改 CI 配置来强行让检查通过。
- 修改界面、排版或交互后，必须实际渲染 `examples/day-lesson.json` 并在浏览器中目检（浅色/深色、桌面/移动端），不要只凭代码判断效果。
- 更新脚本参数、Schema 字段或快捷键后，同步更新 `references/html-export.md`（及必要的 `SKILL.md` / `README.md`）。

## 分支、Issue 与 PR 规范

- **分支命名**：基于 `origin/main` 切出新分支，按改动类型命名为 `feat/...`、`fix/...`、`docs/...` 或 `skill/...`。
- **PR 与推送方式**：外部贡献者及较大功能改动通过 Pull Request 提交，待审阅与 CI 通过后合并；仓库维护者的小改动或文档更新可直接推送 `main`。
- **提交与 PR 标题**：PR 采用 Squash 合并。提交信息与 PR 标题推荐使用 Conventional Commits 前缀（`feat:` / `fix:` / `docs:` / `test:` / `refactor:`），中英皆可、言简意赅。
- **PR 正文**：说明修改原因与本地验证方式；涉及界面、布局或主题变动时请附截图；关联 Issue 使用 `Closes #123`。
- **Issue 规范**：功能建议类 Issue 标题开头使用 `【功能建议】` 标注；Bug 反馈请附上脱敏的最小可复现片段或公式原文。
