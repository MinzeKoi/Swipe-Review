## 变更说明

<!-- 简述本次 PR 修改的原因、核心改动与涉及模块。关联 Issue 请写 Closes #123 -->

## 本地验证方式

```bash
# 1. 静态校验全部公开示例
python3 scripts/lint_study.py --strict examples/day-lesson.json examples/day-lesson-humanities.json examples/knowledge.json examples/plan.json examples/errors.json
python3 scripts/lint_study.py --kind summary-map --strict examples/summary-map.json

# 2. 版本同步检查
python3 scripts/bump_version.py --check

# 3. 单元测试（含内联 JS node --check）
python3 -m unittest discover -s tests -v
```

<!-- 若改动了界面、布局、配色或移动端适配，请在此附上浅色/深色、桌面/移动端截图 -->

## 提交前自检

- [ ] 单元测试、严格 Lint 与版本同步检查均已通过
- [ ] 未给 HTML 渲染与核心 CLI 引入第三方运行时依赖（保持 Python 3.10+ 标准库与单文件自包含 HTML）
- [ ] 未破坏旧版 `good-learning` JSON Schema 向下兼容
- [ ] 改动 UI / 布局 / 主题时已实际在浏览器目检（浅色/深色、桌面/移动端、无障碍动效）并附截图
- [ ] 更新参数、Schema 或快捷键时已同步 `references/html-export.md` / `README.md` / `SKILL.md`
- [ ] 确认未提交任何个人私有笔记、真题原卷、私有文件路径或无关文件
