# CLAUDE.md

本项目的所有约定都在 `AGENTS.md`，这里只引用它，避免两份规则不一致：

@AGENTS.md

## Claude Code 补充

- 改渲染脚本或内联 JS 后，务必运行 `python3 -m unittest discover -s tests -v`（并尽量在有 `node` 的环境中确认内联 JS 语法校验实际执行）。
- 改样式、布局或交互后，将 `examples/day-lesson.json` 渲染到 `demo/`（已在 `.gitignore` 中）并在浏览器查看浅色/深色与桌面/移动端效果，不要只凭代码判断界面表现。
- 提交前核对 `git status`，确保没有带入临时 HTML、测试产物或任何个人私有笔记/试卷原文。
