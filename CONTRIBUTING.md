# 参与贡献

感谢你关注 **Swipe-Review**！无论你是开发者、AI Agent 玩家，还是正在备考自学的学习者，都很欢迎一起让这间「安静的自习室」变得更好用。

## 欢迎的贡献方向

- **提功能建议或反馈 Bug**：哪怕只是一个影响刷卡手感的小痛点，也非常有价值。
- **渲染器与前端交互**：改进 `scripts/render_swipe_day.py`、`scripts/render_study_html.py` 的布局样式、快捷键、移动端横竖屏适配、暗色模式、Web Audio 音效，或修复 LaTeX / `==挖空==` 解析边界。
- **Skill 教学指令与拆卡体验**：优化 `SKILL.md` 和 `references/*.md` 中的拆卡原则、例题引导话术与复盘闭环。
- **原创示例与文档**：补充更多学科的**原创**示例课程 JSON（参考 `examples/day-lesson.json`），或完善使用说明与排版。

## 如何提 Issue

- **功能建议**：直接前往 [Issues](https://github.com/MinzeKoi/Swipe-Review/issues/new) 提交，**标题开头用 `【功能建议】` 标注即可**（例如：`【功能建议】支持自定义翻卡快捷键`），简单写清你的使用场景和期望效果。
- **Bug 反馈**：简述问题现象与运行环境（操作系统、Python 版本、浏览器或手机端/横竖屏）；如果涉及渲染异常、公式或挖空错乱，欢迎附上最小可复现的**脱敏** JSON 片段或公式原文与截图（请勿粘贴个人私有笔记或试卷原文）。

## 如何提交 Pull Request

1. **Fork 并创建分支**：从 `main` 切出新分支，按改动类型命名（如 `feat/...`、`fix/...`、`docs/...`、`skill/...`）。
2. **本地修改与验证**：

   ```bash
   # 1. 使用统一 CLI 批量渲染公开示例并在浏览器检查效果（demo/ 已忽略，不会误提交）
   python3 scripts/cli.py build examples --out-dir demo/batch-test

   # 2. 严格静态校验全部公开示例 JSON（含 summary-map）
   python3 scripts/lint_study.py --strict \
     examples/day-lesson.json \
     examples/day-lesson-humanities.json \
     examples/knowledge.json \
     examples/plan.json \
     examples/errors.json
   python3 scripts/lint_study.py --kind summary-map --strict examples/summary-map.json

   # 3. 校验所有版本位置保持同步
   python3 scripts/bump_version.py --check

   # 4. 运行单元测试（本地装有 Node.js 时会自动运行内联 JS 语法校验）
   python3 -m unittest discover -s tests -v
   ```

3. **提交 PR**：推送分支后向 `main` 发起 Pull Request，关联对应 Issue 可写 `Closes #编号`。

### PR 提交前自检

- [ ] 单元测试、`lint_study.py --strict`、`bump_version.py --check` 与 GitHub Actions CI 已通过
- [ ] 若改动界面、布局、暗色模式或移动端适配，已附上变更前后截图
- [ ] 未给 HTML 渲染脚本与核心 CLI 新增第三方依赖（保持 Python 标准库零依赖、单文件自包含）
- [ ] 未破坏旧版 `good-learning` JSON Schema 向下兼容
- [ ] 未包含任何个人私有笔记、真题原文或与本次改动无关的文件

更完整的目录结构、工程红线以及 AI 编码代理协同约定，请查阅 [AGENTS.md](AGENTS.md)。
