# Swipe-Review

> 把枯燥的 PDF/长讲义变成**像刷卡片一样循序渐进的交互式 HTML 课程**。  
> 一个面向 AI Agent 的开源备考与自学 Skill：居中聚焦、左右露边的 Niri 风格卡片流 + 双层「没听懂」救援 + 完整实战做题闭环。

## 为什么做 Swipe-Review？

传统 AI 生成的复习材料往往是长 PDF 或纵向越拉越长的网页讲义——信息密度高、容易视觉疲劳、看不懂时还得手动截图或抄公式去问 AI。

**Swipe-Review** 从 [`good-learning`](https://github.com/yoli-mi/good-learning) 演进而来，把 HTML 的交互能力真正用起来：

- **克制露边滑动卡片流**：当前卡居中聚焦，左右边缘保留约 `54px`（桌面端）的相邻卡细边提示可滑动，既不遮光也不造成压迫；支持点击细边切卡、触控滑卡、键盘 `←` / `→` 与顶部 Stories 式分段进度条。
- **左黑板 + 右老师对话双栏布局**：
  - **左黑板**（点阵纸/黑板风）：放公式、条件、避坑对照、交互 SVG 图、原题与同步板书；
  - **右讲解区**（聊天气泡流 + 可复用 emoji 头像）：像真人老师一样口语化、先讲动机再分步推进，支持逐步展开并与左黑板同步高亮；
  - **窄屏自动堆叠**：手机/窄窗下自动改为上下堆叠（黑板/原题在上方，讲解/作答框在下方），不挤不裁。
- **按钮音效与警示音**：零依赖 Web Audio 合成轻快点击/翻页/推进/答对音效，避坑、答错、标记「没听懂」等场景切换为更警惕的双脉冲提示音；顶部 `🔊/🔇` 可随时开关并记忆偏好。
- **原子拆卡 + 主动回忆挖空**：一卡只讲 1 个小点，支持 `==挖空==`（可安全包裹 `$LaTeX$` 公式，点击或按 `Space` 揭晓）。
- **3 秒快问快答微测卡**：左黑板出题，右聊天框即时互动判对错与解析，防“假懂”。
- **双层「没听懂」救援抽屉**：
  1. **第 1 层（离线秒懂）**：先翻看预置的大白话 / 直觉类比；
  2. **第 2 层（一键带上下文问 AI）**：每个老师气泡自带 `? 没懂这句`、例题每步自带 `? 这步没懂`，从内嵌纯净原始 LaTeX/Markdown 打包黑板 + 当前句生成追问提示词，一键复制并加入「待追问清单」。
- **100% 保留实战做题体验**：练习题卡左侧黑板放原题与折叠提示/解析，右侧提供「Typst 输入（实时公式预览）/ 答案在图片上（带题号占位区）」切换、三态自评与一键复制反馈。
- **一键「展开全部」截图模式**：随时把卡片流切换为干净的单列全览页，方便整页截图搭配图片答案提交。
- **温暖护眼纸感浅色 + 夜间深色主题**：自动记忆主题偏好，支持 `prefers-reduced-motion`。
- **向下兼容旧版 JSON**：旧版 `good-learning` 每日课程 JSON 无需修改即可直接渲染为卡片流。

## 快速预览

只需 Python 3.10+（HTML 渲染零第三方依赖）：

```bash
python3 scripts/render_swipe_day.py examples/day-lesson.json demo/day-demo.html
```

用任意浏览器打开 `demo/day-demo.html` 即可体验全部 8 类卡片与交互。

## 安装为 AI Agent Skill

将仓库克隆到对应 Agent 的 skills 目录即可使用：

```bash
# Antigravity / 通用项目级 (.agents/skills)
git clone https://github.com/MinzeKoi/Swipe-Review.git .agents/skills/swipe-review

# Codex 全局示例
git clone https://github.com/MinzeKoi/Swipe-Review.git ~/.codex/skills/swipe-review
```

常用指令示例：

```text
我准备期末/竞赛复习，每天能学两小时，请先帮我生成知识清单和备考计划
我是零基础，开始今天的学习（请用 Swipe-Review 卡片流）
这里是我回传的作答与「没听懂」卡片清单，请帮我逐项答疑并更新错题本
根据今天的知识和错题绘制总结思维导图
```

## 脚本一览

```text
scripts/render_swipe_day.py     每日课程 JSON → Swipe-Review 左右滑卡 HTML（纯标准库）
scripts/render_study_html.py    统一入口：knowledge / plan / day / errors（纯标准库）
scripts/render_summary_map.py   总结导图 JSON → SVG（可选 PNG，需 Pillow）
```

运行参数与新旧兼容 JSON Schema 详见 [references/html-export.md](references/html-export.md)；教学拆卡原则详见 [references/daily-study.md](references/daily-study.md)。

## 快捷键（卡片流模式）

| 按键 / 手势 | 功能 |
| :--- | :--- |
| 点击左右露边卡 / 触控左右滑 | 切到上一张 / 下一张 |
| `←` / `→` | 上一张 / 下一张 |
| `Space` | 揭晓下一个挖空 / 展开例题下一步 / 跳下一张 |
| `U` | 打开当前卡「没听懂」救援抽屉 |
| `O` | 切换「滑卡流」与「展开全部（截图模式）」 |
| `Esc` | 关闭目录或救援抽屉 |

## 输出目录约定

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

## 开源测试

```bash
python3 -m unittest discover -s tests -v
```

## 许可与致谢

- 采用 [MIT License](LICENSE) 开源。
- 演进自 [`yoli-mi/good-learning`](https://github.com/yoli-mi/good-learning)，详见 [UPSTREAM.md](UPSTREAM.md)。
- 仓库仅包含通用 Skill 指令、渲染脚本与原创示例，不包含任何个人私有笔记或试卷原文。
