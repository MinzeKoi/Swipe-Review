# HTML 导出与 Schema 规范

所有学习文档均以结构化 JSON 为源文件，通过 `scripts/` 下的 Python 标准库脚本渲染为自包含单文件可互动 HTML（无需安装额外 Python 包即可生成 HTML）。

## 渲染与统一 CLI 命令

```bash
# 统一零依赖 CLI（支持直接运行 scripts/cli.py、python3 -m scripts.cli 或 pip install -e . 后的 swipe-review）
python3 scripts/cli.py render 科目/每日学习/D001-YYYY-MM-DD/源文件/今日课程.json 科目/每日学习/D001-YYYY-MM-DD/今日课程.html
python3 scripts/cli.py build 科目目录 --out-dir demo/site-preview --strict
python3 scripts/cli.py lint examples/day-lesson.json --strict
python3 scripts/cli.py map examples/summary-map.json demo/summary-map.svg --theme auto --palette forest
python3 scripts/cli.py schema summary-map
python3 scripts/cli.py check-update --force

# 每日卡片流课程（默认：左右露边 Niri 风格卡片流）
python3 scripts/render_swipe_day.py 科目/每日学习/D001-YYYY-MM-DD/源文件/今日课程.json 科目/每日学习/D001-YYYY-MM-DD/今日课程.html

# 统一渲染入口（--kind day 默认也走 Swipe-Review 卡片流；可传 --layout classic 切回传统纵排）
python3 scripts/render_study_html.py 科目/源文件/知识清单.json 科目/知识清单.html --kind knowledge
python3 scripts/render_study_html.py 科目/源文件/备考计划.json 科目/备考计划.html --kind plan
python3 scripts/render_study_html.py 科目/每日学习/D001-YYYY-MM-DD/源文件/今日课程.json 科目/每日学习/D001-YYYY-MM-DD/今日课程.html --kind day
python3 scripts/render_study_html.py 科目/源文件/错题本.json 科目/错题本.html --kind errors

# 离线自包含（内联本地 KaTeX CSS/JS 与字体，100% 断网可打开）
python3 scripts/render_study_html.py examples/day-lesson.json demo/offline.html --inline-katex /path/to/katex/dist

# 渲染总结复盘导图（支持 --theme light|dark|auto、--palette、--schema 与可选 --png）
python3 scripts/render_summary_map.py examples/summary-map.json demo/summary-map.svg --theme auto --palette forest
python3 scripts/render_summary_map.py --schema

# 查看任意类型的示例 JSON Schema
python3 scripts/render_study_html.py --schema day

# 轻量检查 Skill 是否有新版本（24 小时缓存，离线静默跳过）
python3 scripts/check_update.py
python3 scripts/check_update.py --json --force

# 静态校验与自动修复（渲染 CLI 默认自动执行）
python3 scripts/lint_study.py examples/day-lesson.json --strict
python3 scripts/lint_study.py path/to/今日课程.json --fix --dry-run --diff
python3 scripts/render_study_html.py path/to/今日课程.json output.html --auto-fix --write-fix --strict --no-katex
```

### 常用渲染 CLI 标志

| 标志 | 说明 |
| :--- | :--- |
| `--auto-fix` | 在渲染前自动修复安全的公式/挖空交叉嵌套与控制字符转义问题（默认仅在内存中修复并提示） |
| `--write-fix` | 配合 `--auto-fix` 将修复后的 JSON 写回源文件 |
| `--strict` | 严格模式：Lint 检出任何警告也返回非零退出码并中止写入 |
| `--no-lint` | 跳过渲染前后静态校验 |
| `--no-katex` | 跳过可选 Node/KaTeX dry-run 公式校验，仅运行纯 Python 静态规则 |
| `--inline-katex DIR` | 指定本地 KaTeX `dist/` 目录，内联 CSS/JS 与字体，生成 100% 离线 HTML |

## 静态校验（`scripts/lint_study.py`）

- 零第三方依赖，可单独运行，也会在 `render_swipe_day.py`、`render_study_html.py` 与 `cli.py` 中默认自动执行；**当 JSON 存在致命 `error` 级问题时，渲染流水线会立即短路终止并输出报错**，不再渲染残缺 HTML 或重复打印二次报错。
- 若环境安装 Node.js 与本地 `katex` 包（或传 `--katex-path`），会自动追加 KaTeX dry-run `ParseError` 检查；否则回退为确定性的纯 Python 静态校验。
- 主要检查项：
  - 五类文档（`day` / `knowledge` / `plan` / `errors` / `summary-map`）的必填字段、ID 唯一性、跨字段引用（如 `knowledge` 的 `prerequisites` 与 `map.modules[].items`、`plan` 的 `days[].phase`、`summary-map` 的 `side` / `error_count`）与 `preferences` 合法性
  - 公式与挖空交叉嵌套（如 `==$...==$`、`$==...$==`、`==$$...==$$`、`$$==...$$==`）与挖空标签内 `$` 撕裂（`--fix` / `--auto-fix` 可自动修复；支持 `--dry-run --diff` 预览差异）
  - 未成对闭合的 `$` / `$$`、丢失反斜杠转义的控制字符（如 `\t`+`ext`、`\f`+`rac`、`\b`+`egin`、`\r`+`ight`、`\v`+`ec`）
  - 数学公式花括号、`\\begin`/`\\end`、`\\left`/`\\right`、`\\frac` 参数完整性与残留 `==...==` / `**` / 原始 LaTeX 命令外露
  - SVG `<text>` 坐标越界 `viewBox` 错误与安全边距（`< 8px`）警告（HTML 阶段已正确处理自闭合 SVG 标签并跟踪 `<g transform="translate(...)">` 等变换栈，避免 `--strict` 误报）、内联 SVG 硬编码黑白颜色警告、内联 `<script>` 语法检查、`dialogue` 末尾非空 `cta` 警告、`quick_checks`（单选/多选/填空）答案校验与 `#deck-context-data` JSON 合法性检查
  - 当环境未安装 `node` 或 `node --check` 超时 / 执行失败时，会对 `widget` 内联 `<script>` 自动运行纯 Python 轻量语法预检（检查未闭合引号、同种引号误嵌套、模板字符串、未闭合 `/* ... */` 注释与 `()` / `{}` / `[]` 括号配对，并识别正则字面量与模板插值 `${...}` 避免误报）
- **生成与交付防踩坑提示**：
  - 用 Python 脚本生成课程 JSON 时，含 LaTeX 的字符串应使用 `r"..."` 原始字符串并配合 `python3 -W error::SyntaxWarning` 运行，防止丢失反斜杠转义。
  - 在可用浏览器工具的场景下，交付前对带动画交互实验的 `今日课程.html` 做一次控制台零报错与交互复核（播放/暂停、进度条拖动、切卡停帧与「展开全部」静态帧）。

## 版本标识与自动检查更新

- **单一版本源**：根目录 `VERSION`（通过 `scripts/bump_version.py --check` 确保与 `SKILL.md`、`pyproject.toml`、`scripts/_shared/palettes.py`、`scripts/check_update.py`、`site/index.html` 保持同步），生成的所有 HTML 页面均在 `<meta name="generator">` 与 `window.SWIPE_META` 中写入版本号。
- **`scripts/check_update.py`**（零第三方依赖）：
  - 优先查询 GitHub Releases 最新版本（`https://api.github.com/repos/MinzeKoi/Swipe-Review/releases/latest`）；若尚未发布 Release（HTTP `404`）或遇到匿名 API 限流（HTTP `403` / `429`），回退读取 `main` 分支根目录 `VERSION`（`403`/`429` 时不再请求 commits API）。
  - 默认按 **24 小时**冷却缓存（`$XDG_CACHE_HOME/swipe-review/update-check.json` 或 `~/.cache/swipe-review/update-check.json`；离线/失败时最短 1 小时内不重复重试），支持 `--interval-hours`、`--force`、`--no-cache`、`--json`、`--verbose` 与 `SWIPE_REVIEW_NO_UPDATE_CHECK=1` 禁用开关。
  - 发现新版本时输出温和的更新提示与更新方式，**不会自动执行 `git pull`**；离线、超时或异常时静默跳过并返回退出码 `0`。

## 四类文档结构

所有四类文档（`knowledge` / `plan` / `day` / `errors`）均支持可选顶层 **`links`** 对象用于在页面顶部渲染互通文档导航条（例如 `{"knowledge": "./knowledge.html", "plan": "./plan.html", "day": "./stem.html", "errors": "./errors.html", "prev_day": "...", "next_day": "..."}`）；在 `plan` 与 `errors` 中提供 `links.knowledge` 时，知识点标签会自动链接到对应 `#kp-K01` 锚点。

1. **`knowledge`（知识清单）**：包含 `title`、`subject`、`status`、`evidence_note`、可选 `links` / `map` 及 `items`。支持筛选、前置编号跳转、深色模式、5 套护眼配色与本地保存掌握状态（参考 [`examples/knowledge.json`](../examples/knowledge.json)）。
2. **`plan`（备考计划）**：包含 `title`、`subject`、`exam_date`、`date_range`、`daily_budget`、`baseline`、`missing_materials`、可选 `links`、`phases`、`days`（每条支持可选 `href` 直达当日课程 HTML）、`review_metrics` 与 `adjustment_rules`。支持阶段筛选、勾选任务、专注计时器与实时进度统计（参考 [`examples/plan.json`](../examples/plan.json)）。
3. **`day`（每日左黑板 + 右老师对话卡片流课程）**：
   - 顶层：`kind`、`doc_id`、`title`、`date`、`mode`、`duration`、`goals`、`prerequisites`、`completion_criteria`、可选 `links`、可选 `preferences`（页面初始偏好默认值，见下）、可选 `map`（`title`/`steps`）、可选 `intro_dialogue`（数组）、可选顶层 `widgets`、`units`、`mixed_exercises`、`review_points`。
   - 可选顶层 `preferences`（全部文档类型均支持 `theme`/`palette`/`math_input_mode`，卡片流每日课程支持全部 9 项；未填写或非法值安全回退默认，`localStorage` 中用户后续手动调整仍优先）：
     - `theme`: `"light"` | `"dark"`（缺省跟随系统 `prefers-color-scheme`）
     - `palette`: `"forest"` | `"parchment"` | `"mist"` | `"plum"` | `"crisp"`（默认 `"forest"`）
     - `sound`: `true` | `false`（默认 `true`；兼容 `"on"`/`"off"`）
     - `sound_volume`: `0`–`200` 整数百分比（默认 `100`；设 `0` 自动视作静音）
     - `idle_remind_min`: `0`–`60` 自定义分钟数（支持整数或小数，默认 `0` 关；`>0` 时换算为秒并钳制到 `10`–`3600` 秒）
     - `idle_remind_sec`: `0` 或 `10`–`3600` 整数秒（可选，显式提供时优先于 `idle_remind_min`）
     - `idle_remind_continuous`: `true` | `false`（默认 `false`；开启后触发走神提醒将持续循环响铃，直到用户交互停止）
     - `idle_remind_exercise_mode`: `"same"` | `"extend"` | `"pause"`（默认 `"same"`；控制实战练习做题卡的走神提醒策略：同平时 / 延长 2 倍 / 暂停）
     - `sound_presets`: `{"nav": "default|paper|marimba|bubble", "success": "default|chime|arcade|bell", "tap": "default|mech|wood|drop", "idle": "default|chime|soft|radar"}`
     - `math_input_mode`: `"typst"` | `"latex"`（默认 `"typst"`）
     - `show_timer`: `true` | `false`（默认 `true`）
     - `cloze_default`: `"hidden"` | `"revealed"`（默认 `"hidden"`）
   - **偏好变更自动随反馈附带**：点击「复制今日完整学习反馈」（及传统纵排 `day` 的「复制作答与错题反馈」）时，对比页面初始默认值 `window.SWIPE_PAGE_DEFAULTS` 与当前生效设置；**无差异时不额外附加**，有变更时在末尾追加 `【偏好设置变更（供下次生成默认沿用）】` 与建议 `preferences` JSON 片段，方便 AI 在下一节课时直接设为初始默认值。
   - `units[].explanation`（**新旧兼容**）：
     - v3 双栏对象（推荐）：`{"title": "...", "board": [{"label": "...", "content": "...", "step": 1, "diagram": ...}], "diagram": ..., "dialogue": [{"role": "teacher|student|tip|warn", "emoji": "💡", "text": "...", "cta": "按钮文案", "board_step": 1, "plain": "..."}], "plain": "...", "analogy": "...", "takeaway": "..."}`（`emoji` 可选，省略时按角色与语义自动分配可复用 emoji 头像；`cta` 为读完本条气泡后显示的下一步推进按钮文案，最后一条气泡留空，未填写时回退为 `继续听讲 (k/N) ↓`）
     - v1 对象：`{"title": "...", "body": "...", "diagram": ..., "plain": "...", "analogy": "...", "takeaway": "..."}`（自动把 `body` 放左黑板、`plain/analogy/takeaway` 放右对话）
     - 旧版字符串：`list[str]` 会自动拆成双栏概念卡（以 `**标题**：` 开头自动提取标题）。
   - `units[].pitfalls`（**新旧兼容**）：
     - 推荐对象：`{"title": "...", "trap": "...", "fix": "...", "diagram": ..., "dialogue": [...], "plain": "..."}`（`dialogue` 与 `diagram` 可选）。
     - 旧版字符串：`list[str]` 会逐条独立成避坑卡。
   - `units[].quick_checks`（可选）：
     - 单选（默认）：`{"id": "QC1", "title": "...", "emoji": "⚡", "lead": "老师开场提问（可选）", "prompt": "...", "diagram": ..., "options": ["A", "B", "C"], "answer": 1, "explanation": "...", "plain": "..."}`（`answer` 为 0 起始下标；`diagram` 默认折叠）。
     - 多选：`{"id": "QC2", "kind": "multi", "options": [...], "answers": [0, 2], ...}`（支持多选提交与精确集合判分）。
     - 填空：`{"id": "QC3", "kind": "fill", "prompt": "...", "accept": ["2", "2.0"], "placeholder": "输入数值或关键词", ...}`（支持字符串或字符串列表作为可接受答案）。
     - 判断：`{"id": "QC4", "kind": "boolean", "options": ["正确", "错误"], "answer": 0, ...}`（省略 `options` 时自动补全「正确 / 错误」）。
   - `units[].cards` / `units[].sequence`（可选，自定义卡片穿插顺序）：
     - 需打破默认的 `explanation → pitfalls → quick_checks → widgets → examples → exercises` 顺序时，可在单元内通过 `cards`（每项含 `type`: `"concept"|"pitfall"|"quick_check"|"widget"|"example"|"exercise"`）或 `sequence` 显式编排穿插顺序；未填写时完全沿用既有默认顺序，向下兼容。
   - `units[].widgets`（可选）：`[{"title": "...", "caption": "...", "dialogue": [...], "plain": "...", "html": "..."}]`。自定义交互组件内的 DOM/样式/脚本请用 IIFE 封装；涉及物理量/数学量随参数变化的实验优先采用「示意图 + 实时联动趋势曲线图」双视图，并在 SVG `viewBox` 内留足安全边距防止标注遮挡或溢出。
   - `units[].examples`：可选 `diagram`/`diagrams`（题干级示意图，**涉及空间几何、模型、受力、矢量或函数图像的例题必须配图**且默认展开 `default_open: true`）、`opening`（右侧开场气泡）与 `opening_emoji`；`steps` 内每步支持 `{"emoji": "✍️", "board": "规范板书", "talk": "口语讲解", "diagram": ..., "action": "...", "reason": "...", "plain": "..."}`（旧版只写 `action`/`reason` 也自动拆成左黑板 + 右讲解）。每步自带 `? 这步没懂` 按钮。
   - `units[].exercises` 与 `mixed_exercises`：左黑板放题干/可选 `diagram`/`diagrams`（默认折叠，可设 `default_open: true`）/对照/折叠提示与解析（支持 `solution_diagram`/`solution_diagrams` 随答案折叠区揭晓），右侧保留完整的作答工作区（「Typst 输入 / LaTeX 输入 / 答案在图片上（支持单题贴图或标好题号统一拍总照片）」、五态自评 `独立做对` / `看提示做对` / `提示后无思路` / `做错` / `与答案解法不一样/不确定对错`；公式输入模式偏好记住至 `localStorage["swipe-review:math-input-mode"]`）。
   - **静态示意图 Schema（可选，字段名 `diagram` / `diagrams` 及练习题答案用 `solution_diagram` / `solution_diagrams`）**：
     - 可传裸 SVG/HTML 字符串、对象 `{"title": "图标题", "caption": "图注", "svg": "<svg>...</svg>", "html": "...", "collapsible": true, "default_open": false}`，或上述元素的数组。
     - `collapsible` 默认 `true`，渲染为 `<details class="diagram-fold">`（展开/收起由用户控制）；设为 `false` 时直接渲染 `<figure class="card-diagram">`。
     - 默认展开状态：概念卡（含 `board[]`）、避坑卡、例题（含 `steps[]`）及练习题 `solution_diagram` 默认 `default_open: true`；3 秒快检与练习题题干 `diagram` 默认 `default_open: false`。
   - 参考完整示例：[`examples/day-lesson.json`](../examples/day-lesson.json)（理科双视图）与 [`examples/day-lesson-humanities.json`](../examples/day-lesson-humanities.json)（文科速刷）。
4. **`errors`（错题本）**：直接从第一条错题开始，支持筛选、内联示意图（`diagram` / `diagrams`）、复做日期结果记录、专注计时器、内联复做题与深色模式（参考 [`examples/errors.json`](../examples/errors.json)）。

## 富文本、挖空与公式语法

- **Markdown 与 LaTeX**：支持段落、嵌套有序/无序列表、围栏代码块（` ```lang ... ``` `）、块级引用、表格、`**粗体**`、`*斜体*`、`` `代码` ``、`[链接](url)` 以及 `$...$` / `$$...$$` LaTeX 公式（KaTeX 自动渲染）。
- **主动回忆挖空 `==...==`**：
  - 使用 `==关键内容==` 可将文字、整段行内公式（如 `==$f(x_0^-) = f(x_0^+)$==`）或 `$...$` / `$$...$$` 公式内的局部片段（如 `$$\oint_S \vec{D}\cdot d\vec{S} = ==\sum q_0==$$`）变成可点击揭晓的遮罩胶囊。
  - 公式内部挖空会自动转换为 KaTeX `\swipeCloze{...}` 宏，避免截断 `$` 定界符或把原始 `==` 透传给 KaTeX；同时保护 `` `a == b` `` 行内代码以及公式里单独出现的 `==`（如 `$$x == y$$`）不被误识别为挖空。
- **长公式防溢出与主动拆行**：
  - 渲染层会对超出容器宽度的块级公式（`.katex-display`）自动做等比缩放（最低 `0.68×`），仅在极端超长时回退横向滚动；行内公式允许在运算符处自然换行，减少与左右滑卡的手势冲突。
  - **生成层主动拆行**：生成较长的等式、连等推导或分段表达式（如单行超过约 45–50 个符号或含 3 个以上等号链）时，优先使用 `aligned` / `cases` 环境按等号或逻辑步骤多行排版（如 `$$\begin{aligned} ... &= ... \\ &= ... \end{aligned}$$`），或拆为多条短公式，避免在行内公式中塞入超长连等式。
- **纯净提示词上下文**：`render_swipe_day.py` 会将每张卡片的原始 Markdown/LaTeX 写入 `<script type="application/json" id="deck-context-data">`（`</` 已转义为 `<\/`），保证「没听懂」生成的 AI 追问提示词公式完整准确。

## 交互快捷键（卡片流模式）

- `←` / `→`：切换上一张 / 下一张（也支持触控左右滑动与直接点击左右细边）。
- `Space` / `Shift+Space`：`Space` 优先揭晓当前卡可见的下一个挖空，其次推进右栏对话 / 例题下一步（同步亮出左黑板），均完成后切到下一张；`Shift+Space` 反向回退上一步或上一张。
- `1–4` / `A–D`：在 3 秒快检卡上快捷选择（或切换多选）对应选项。
- `T`：打开 / 关闭课程目录抽屉。
- `S`：一键标星 / 取消当前学习卡为「薄弱卡」（状态自动按课程指纹持久化至 `localStorage`）。
- `W`：在「全部卡片」与「仅看薄弱卡」专项复盘模式之间切换（支持一键复制 Markdown 薄弱卡复盘清单）。
- `U`：打开当前卡的「没听懂」双层救援抽屉。
- `O`：一键在「左右滑卡流」与「展开全部（截图模式）」之间切换。
- `F`：一键进入 / 退出全屏专注模式（未配合 `Ctrl`/`Cmd`/`Alt` 时生效）。
- `?`：打开 / 关闭键盘快捷键帮助面板。
- `Esc`：关闭关于弹窗、快捷键帮助面板、久未操作提醒条、计时器弹层、偏好设置弹层、目录、救援抽屉，或在页内沉浸全屏降级模式下退出沉浸模式。
- 顶部 `全屏`（`#fullscreen-toggle-btn`）：移动端竖屏与桌面端均可一键触发全屏专注模式（免先横屏），图标与文案随状态同步切换（与横屏快捷栏 `#zen-fs-btn` 联动）。当浏览器不支持原生 Fullscreen API 或受限于 iframe/沙箱权限（如部分 iOS 浏览器或内嵌预览）时，自动无报错优雅降级为页内沉浸模式（`html.swipe-focus-mode`：收起顶栏/底栏、显示底部退出胶囊 `#focus-exit-pill` 与简短顶部提示 `#fs-fallback-toast`，支持 `Esc` 或点击「退出全屏」恢复）。可通过 `window.SwipeFullscreen`（`isActive` / `isNative` / `isFallback` / `enter` / `exit` / `toggle`）调用。
- 顶部 `⏱`（全局常驻计时器）：任意课程（无需新增 JSON 字段）均可在顶栏展开，支持 **倒计时**（`5 / 15 / 30 / 60` 分快捷预设或自定义分钟数）与 **正计时** 模式；跨卡片切换及「展开全部」模式全程常驻，桌面端运行中支持行内一键暂停/继续与收起读数（后台继续计时），手机横屏禅模式显示紧凑计时胶囊。倒计时归零时展示温和的「时间到」提醒条（支持 `+5分钟` / `重置` / `知道了`）并调用现有 `SwipeAudio.play()` 发出轻柔提示音（严格遵循全局静音与音量偏好）。自定义卡片 / `widgets` 可通过 `data-timer-start="分钟数"`、`data-timer-mode="stopwatch"`（可选 `data-timer-label="说明"`）、`data-timer-display` 或 `window.SwipeTimer` API 与顶栏全局计时器双向同步。
- 顶部 `⚙ 设置`（统一偏好设置弹层 `#settings-popover`）：汇总外观、音效/提醒与学习辅助偏好（桌面端与手机横竖屏均可滚动，无常驻小红点角标打扰；顶栏保留 `目录`、`展开全部`、`全屏`、`⏱` 计时器、`⚙ 设置` 与外置直达 `关于` 按钮）：
  - **外观显示**：浅色 / 深色分段切换（`data-theme-option="light"|"dark"`，`localStorage["swipe-review:theme"]`）与 5 套护眼配色色块网格（接入 `window.SWIPE_PALETTES` / `window.applySwipePalette`，`localStorage["swipe-review:palette"]`）。
  - **音效与专注提醒**：一键静音/恢复按钮、0%–200% 音量滑块（100% 为默认清晰音量，101%–200% 为内置柔和压缩的增益档）、**走神提醒（久未操作）**（总开关 `#idle-enable-switch` + **自定义时长** `分钟 / 秒` 切换、滑块与数值输入，支持 `10` 秒–`60` 分钟 + **「触发后持续响铃」**开关 `#idle-continuous-switch`；持续响铃受全局音量/静音控制，用户点击「继续学习 / 停止响铃」、按键、点击页面、切卡或进入暂停场景时立即停止并重新计时 + **「做题时提醒」**策略切换 `#idle-exercise-group`：`同平时` / `延长 2 倍` / `暂停`，默认 `同平时`）以及可折叠的「🎵 自定义音效」面板（**翻页 / 做对 / 按键 / 提醒** 4 类 × 4 种零依赖 Web Audio 合成音效，点选试听与恢复默认）。走神提醒在未作答 `quick_check`、顶栏计时器运行中、`review` 卡、页面切后台，以及用户显式选择「做题时提醒 = 暂停」时的 `exercise` 卡上自动暂停（`overview` 总览模式忽略单卡类型，仅随关闭/后台/计时器运行暂停），非持续模式下单轮最多连续提醒 2 次。偏好分别保存至 `localStorage["swipe-review:sound"]`、`localStorage["swipe-review:sound-volume"]`（兼容旧版 0–1 小数与 0–100 百分比）、`localStorage["swipe-review:idle-remind-sec"]`、`localStorage["swipe-review:idle-remind-min"]`、`localStorage["swipe-review:idle-remind-last-sec"]`、`localStorage["swipe-review:idle-remind-continuous"]`、`localStorage["swipe-review:idle-remind-exercise-mode"]` 与 `localStorage["swipe-review:sound-presets"]`。
  - **输入与学习辅助**：默认公式输入模式（`Typst` / `LaTeX`，`localStorage["swipe-review:math-input-mode"]`，切换后立即作用于所有未单独手动切换过的做题卡）、顶栏常驻计时器显示开关（`localStorage["swipe-review:show-timer"]`，默认开启；关闭后若计时器空闲则隐藏顶栏 `⏱`，运行中则保持显示并提示重置后隐藏）以及默认挖空显示（`默认遮挡` / `默认展开`，`localStorage["swipe-review:cloze-default"]`，默认 `hidden`，切换后立即同步全课挖空与卡片切换按钮并记住至下次刷新）。
- 外置顶栏 **`关于` 按钮**（`#topbar-about-btn` → `#about-modal`，无需点开设置即可直达）：展示主题自适应内联 SVG 品牌图标、当前页面生成所用的 **Skill 版本号**、页面类型、GitHub 仓库地址、作者维护信息、演进来源与 MIT 协议，提供**一键复制版本与环境信息**、前往仓库以及**「复制报告 Bug 或功能建议的提示词」**（顶部预留空白补充区与截图提示，自动附带仓库地址、版本号、当前卡片编号/标题、基础环境与 Agent 提 Issue 指令，并在弹窗内展示可确认/手动修改的文本预览；均不含本地文件路径或私密学习内容）。`knowledge`、`plan`、`errors` 及传统纵排 `day` 页面也在工具栏提供同名图标按钮入口（`[data-about-open]`）。
- 快捷键与弹层优先级：`Esc` 按「关于面板 → 久未操作提醒条 → 计时器弹层 / 偏好设置弹层 → 目录 / 没听懂抽屉 → 页内沉浸全屏模式」顺序关闭；焦点位于 `#settings-popover` / `#timer-popover` 或任意弹层/「关于」面板打开时，`← / →`、`Space`、`F` 等快捷键不会误触。
- 护眼配色方案（`localStorage["swipe-review:palette"]`）：
  - 内置 5 套自习室护眼配色，每套均包含浅色与深色两套完整变量（含 `--board-bg` / `--board-dot`）：
    - `forest`（默认纸感绿，默认缺省值，与未设置 `data-palette` 时完全一致）
    - `parchment`（暖杏羊皮纸）
    - `mist`（清冷雾霭蓝）
    - `plum`（淡雅暮紫）
    - `crisp`（纯白高对比）
  - `knowledge`、`plan`、`errors` 及传统纵排 `day` 页面在 `🌓` 旁提供紧凑的 `🎨` 配色选择弹层（`data-palette-toggle` / `data-palette-popover`），支持 `Esc` 与点击外部关闭，并尊重 `prefers-reduced-motion: reduce`。
  - `<head>` 防闪烁脚本会在首帧渲染前读取并校验 `localStorage["swipe-review:palette"]`（非法值安全回退为 `forest`）。
  - 共享 JS API（所有 `build_html()` 生成的页面均可用）：
    - `window.SWIPE_PALETTES`：`[{id, label, lightSwatch, darkSwatch}, ...]`
    - `window.getSwipePalette()`：返回经过校验的当前配色 ID（默认 `'forest'`）
    - `window.applySwipePalette(palette)`：校验并应用 `document.documentElement.dataset.palette`、写入 `localStorage["swipe-review:palette"]`、同步所有 `[data-palette-option]` 的 `active` 与 `aria-pressed` 状态，并返回实际生效的 ID。
    - `window.SWIPE_META`：`{version, docKind, docKindLabel, repoUrl, issuesUrl, author, license}`，与 `<meta name="generator">` 和「关于 Swipe-Review」面板一致。
    - `window.SWIPE_PAGE_DEFAULTS`：经校验的页面初始偏好默认值对象（由输入 JSON 顶层 `preferences` 归一化得出）。
    - `window.buildSwipePreferenceDiff(currentPrefs, options?)`：对比当前设置与页面初始默认值，无差异时返回空 `sectionLines`，有差异时返回结构化变更列表与 `preferences` JSON 建议片段。
    - `window.openSwipeAbout(triggerEl)` / `window.closeSwipeAbout()` / `window.isSwipeAboutOpen()`：控制「关于 Swipe-Review」信息面板并维护焦点回落。
    - `window.buildSwipeIssuePrompt()` / `window.getSwipeCurrentCardContext()`：生成携带当前卡片与脱敏环境上下文的 Agent 提 Issue 提示词（顶部留空供用户补充描述与附图）。
