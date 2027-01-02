"""Unit tests for inline markdown, math clozes, tables, code fences, and SVG diagram scoping."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _helpers import CTX_DATA_RE, ROOT, check_inline_js  # noqa: E402
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402


class TestClozeAndInline(unittest.TestCase):
    def test_cloze_wraps_inline_math_without_breaking_code_or_display_math(self) -> None:
        sample = (
            "条件 ==$f(x_0^-) = f(x_0^+) = f(x_0)$== 且 ==有限数==；"
            "代码 `a == b` 和块公式 $$x == y$$ 不应变成挖空。"
        )
        out = study.render_inline(sample)
        self.assertEqual(out.count('class="cloze-chip"'), 2)
        self.assertIn("<code>a == b</code>", out)
        self.assertIn('<span class="math-tex">$$x == y$$</span>', out)
        self.assertIn('<span class="math-tex">$f(x_0^-) = f(x_0^+) = f(x_0)$</span>', out)

    def test_cloze_handles_html_escaping_inside_math(self) -> None:
        out = study.render_inline("左区间 ==$x < 1$== 才选第一段")
        self.assertEqual(out.count('class="cloze-chip"'), 1)
        self.assertIn("&lt; 1", out)

    def test_inline_math_with_multiple_clozes_stays_single_math_span(self) -> None:
        sample = (
            r"$U = U_0 \implies E = \frac{U_0}{d} = ==E_0== \implies "
            r"D = \varepsilon_0\varepsilon_r E_0 = ==\varepsilon_r D_0== \implies "
            r"\sigma = \varepsilon_r\sigma_0$"
        )
        out = study.render_inline(sample)
        self.assertEqual(out.count('<span class="math-tex">'), 1)
        self.assertEqual(out.count('class="cloze-chip"'), 0)
        self.assertIn(r"{\swipeCloze{E_0}}", out)
        self.assertIn(r"{\swipeCloze{\varepsilon_r D_0}}", out)

    def test_display_math_clozes_in_block_and_inline(self) -> None:
        gauss_1 = r"$$\oint_S \vec{E}\cdot d\vec{S} = \frac{1}{\varepsilon_0}\sum(q_0 + == q' == )$$"
        out_1 = study.render_rich_block(gauss_1)
        self.assertIn('<div class="math-block">', out_1)
        self.assertIn(r"{\swipeCloze{q'}}", out_1)
        self.assertNotIn("==", out_1)

        gauss_2a = r"$$\oint_S \vec{D}\cdot d\vec{S} = == \sum q_0 ==$$"
        gauss_2b = r"$$\oint_S \vec{D}\cdot d\vec{S} === \sum q_0 ==$$"
        for src, expected in (
            (gauss_2a, r"= {\swipeCloze{\sum q_0}}"),
            (gauss_2b, r"={\swipeCloze{\sum q_0}}"),
        ):
            blk = study.render_rich_block(src)
            inl = study.render_inline(src)
            self.assertIn(expected, blk)
            self.assertIn(expected, inl)
            self.assertNotIn("===", blk)
            self.assertNotIn("==", blk)

        inv_deriv = (
            r"$$(f^{-1})'(y) = ==\frac{1}{f'(x)}==,\qquad "
            r"(f^{-1})''(y) = ==-\frac{f''(x)}{[f'(x)]^3}==$$"
        )
        out_inv = study.render_rich_block(inv_deriv)
        self.assertIn(r"{\swipeCloze{\frac{1}{f'(x)}}}", out_inv)
        self.assertIn(r"{\swipeCloze{-\frac{f''(x)}{[f'(x)]^3}}}", out_inv)

    def test_math_cloze_structural_mixed_and_guardrails(self) -> None:
        # Structural LaTeX & HTML escaping inside math cloze
        self.assertIn(r"\frac{{\swipeCloze{U_0}}}{d}", study.render_inline(r"$\frac{==U_0==}{d}$"))
        self.assertIn(r"e^{{\swipeCloze{-\lambda t}}}", study.render_inline(r"$e^{==-\lambda t==}$"))
        self.assertIn(r"$x &lt; {\swipeCloze{1}}$", study.render_inline(r"$x < ==1==$"))

        # Mixed outer ==$...$== and inner $... ==...==$ in one sentence
        mixed = r"条件 ==$a = b$== 且 $c = ==d==$"
        out_mixed = study.render_inline(mixed)
        self.assertEqual(out_mixed.count('class="cloze-chip"'), 1)
        self.assertIn('<span class="math-tex">$a = b$</span>', out_mixed)
        self.assertIn(r'<span class="math-tex">$c = {\swipeCloze{d}}$</span>', out_mixed)

        # Guardrails: lone ==, inline code, whitespace-only, unbalanced braces, trailing backslash
        self.assertIn("$$x == y$$", study.render_rich_block("$$x == y$$"))
        self.assertIn("$a == b$", study.render_inline("$a == b$"))
        self.assertIn("<code>a == b == c</code>", study.render_inline("`a == b == c`"))
        self.assertEqual(study.render_inline("==   ==").count("cloze-chip"), 0)
        unbalanced = study.render_rich_block(r"$$\frac{==1}{2==}$$")
        self.assertNotIn(r"\swipeCloze", unbalanced)
        self.assertIn(r"==1}{2==", unbalanced)
        trailing_bs = study.render_rich_block(r"$$==a\==$$")
        self.assertNotIn(r"\swipeCloze", trailing_bs)
        self.assertIn(r"==a\==", trailing_bs)

        # Trailing prose after closing $$ on same line falls through to render_inline
        trailing_prose = study.render_rich_block(r"$$x = ==1==$$ 且文字 ==重点==")
        self.assertIn('<span class="math-tex">', trailing_prose)
        self.assertIn(r"{\swipeCloze{1}}", trailing_prose)
        self.assertIn('class="cloze-chip"', trailing_prose)

    def test_day_swipe_math_only_clozes_enable_toggle_and_katex_options(self) -> None:
        lesson = {
            "kind": "day",
            "doc_id": "math-cloze-test",
            "title": "公式挖空测试",
            "date": "2026-12-19",
            "mode": "复习",
            "duration": "10 分钟",
            "goals": ["验证公式内挖空"],
            "prerequisites": [],
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1",
                    "explanation": [
                        {
                            "title": "高斯定理",
                            "board": [
                                {
                                    "label": "核心公式",
                                    "content": r"$$\oint_S \vec{D}\cdot d\vec{S} = ==\sum q_0==$$",
                                }
                            ],
                            "dialogue": [
                                {"role": "teacher", "text": "试试点击公式里的挖空！"}
                            ],
                        },
                        {
                            "title": "代码防误判",
                            "board": [
                                {
                                    "label": "代码",
                                    "content": "比较表达式 `a == b == c` 不应显示挖空按钮。",
                                }
                            ],
                            "dialogue": [
                                {"role": "teacher", "text": "这里没有挖空。"}
                            ],
                        },
                    ],
                }
            ],
            "review_points": [],
        }
        out = swipe.render_day_swipe_html(lesson)
        card1 = out.split('id="card-U1-concept-1"', 1)[1].split("</article>", 1)[0]
        card2 = out.split('id="card-U1-concept-2"', 1)[1].split("</article>", 1)[0]
        self.assertIn("card-cloze-toggle", card1)
        self.assertIn(r"{\swipeCloze{\sum q_0}}", card1)
        self.assertNotIn("card-cloze-toggle", card2)

        for marker in ("SWIPE_KATEX_OPTIONS", "hydrateMathClozes", "'\\\\swipeCloze'", "'\\\\htmlClass'"):
            self.assertIn(marker, out, f"Missing KaTeX cloze marker: {marker}")

        check_inline_js(out)


class TestInlineMarkdownAndDiagrams(unittest.TestCase):
    def test_issue_6_ordered_lists_stay_continuous_and_preserve_start(self) -> None:
        # list[str] inputs (joined with blank lines) render as a single <ol>
        items = [
            "1. 第一步：求左极限。",
            "2. 第二步：求右极限。",
            "3. 第三步：比较并下结论。",
        ]
        out_list = study.render_rich_block(items)
        self.assertEqual(out_list.count("<ol"), 1)
        self.assertEqual(out_list.count("</ol>"), 1)
        self.assertEqual(out_list.count("<li>"), 3)
        self.assertNotIn('start="', out_list)

        # Loose markdown string with blank lines renders as a single <ol>
        loose = "1. 项 A\n\n2. 项 B\n\n\n3. 项 C"
        out_loose = study.render_rich_block(loose)
        self.assertEqual(out_loose.count("<ol"), 1)
        self.assertEqual(out_loose.count("<li>"), 3)

        # Intervening display math block closes first <ol> and starts next at 2
        with_math = "1. 先写出公式：\n\n$$x^2 = 1$$\n\n2. 解得 $x = \\pm 1$。\n\n3. 验算。"
        out_math = study.render_rich_block(with_math)
        self.assertIn("<ol>\n<li>先写出公式：</li>\n</ol>", out_math)
        self.assertIn('<div class="math-block">$$x^2 = 1$$</div>', out_math)
        self.assertIn('<ol start="2">\n<li>解得', out_math)

        # Full-width period with optional space & non-1 starting number
        fw = "3．第三条\n4． 第四条"
        out_fw = study.render_rich_block(fw)
        self.assertIn('<ol start="3">', out_fw)
        self.assertEqual(out_fw.count("<li>"), 2)

        # Loose unordered list stays a single <ul>
        ul_loose = "- 苹果\n\n- 香蕉\n\n- 橙子"
        out_ul = study.render_rich_block(ul_loose)
        self.assertEqual(out_ul.count("<ul"), 1)
        self.assertEqual(out_ul.count("<li>"), 3)

        # Standard markdown repeating "1." inside a tight/loose list stays single <ol>
        repeated = "1. 甲\n\n1. 乙\n\n1. 丙"
        out_rep = study.render_rich_block(repeated)
        self.assertEqual(out_rep.count("<ol"), 1)
        self.assertEqual(out_rep.count("<li>"), 3)
        self.assertNotIn("value=", out_rep)

        # Example lesson exercise V1 solution renders as a single 3-item <ol>
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out_day = swipe.render_day_swipe_html(data)
        v1_card = out_day.split('data-ex-id="V1"', 1)[1].split("</article>", 1)[0]
        sol_section = v1_card.split("展开逐步解析与答案", 1)[1]
        self.assertEqual(sol_section.count("<ol"), 1)
        self.assertEqual(sol_section.count("<li>"), 3)

    def test_issue_9_markdown_bold_cjk_math_cloze_and_code(self) -> None:
        # 1. CJK punctuation boundaries inside and around **...**
        cjk_cases = [
            ("**“马克思主义中国化”**", "<strong>“马克思主义中国化”</strong>"),
            ("**内容（说明）**紧接中文", "<strong>内容（说明）</strong>紧接中文"),
            ("**《书名》**是经典", "<strong>《书名》</strong>是经典"),
            ("**……**", "<strong>……</strong>"),
            ("他说**“你好”**，然后走了。", "他说<strong>“你好”</strong>，然后走了。"),
            ("“**引用加粗**”", "“<strong>引用加粗</strong>”"),
            ("**加粗**和**再加粗**", "<strong>加粗</strong>和<strong>再加粗</strong>"),
            ("**a****b**", "<strong>a</strong><strong>b</strong>"),
        ]
        for src, expected in cjk_cases:
            with self.subTest(src=src):
                self.assertEqual(study.render_inline(src), expected)

        # 2. Bold wrapping inline code, math, math-clozes, and links
        self.assertEqual(
            study.render_inline("**含有 `code` 的加粗**"),
            "<strong>含有 <code>code</code> 的加粗</strong>",
        )
        self.assertEqual(
            study.render_inline("**含有 `a == b` 和 `a**b` 的加粗**"),
            "<strong>含有 <code>a == b</code> 和 <code>a**b</code> 的加粗</strong>",
        )
        self.assertEqual(
            study.render_inline("**含有 $x+1$ 的加粗**"),
            '<strong>含有 <span class="math-tex">$x+1$</span> 的加粗</strong>',
        )
        self.assertEqual(
            study.render_inline("**$f(x)$**"),
            '<strong><span class="math-tex">$f(x)$</span></strong>',
        )
        self.assertEqual(
            study.render_inline("**公式 $x = ==1==$ 加粗**"),
            r'<strong>公式 <span class="math-tex">$x = {\swipeCloze{1}}$</span> 加粗</strong>',
        )
        self.assertEqual(
            study.render_inline("紧挨$x$**加粗**$y$测试"),
            '紧挨<span class="math-tex">$x$</span><strong>加粗</strong><span class="math-tex">$y$</span>测试',
        )
        self.assertEqual(
            study.render_inline("[**加粗链接** $x$](https://example.com/a**b**c)"),
            '<a href="https://example.com/a**b**c" target="_blank" rel="noopener"><strong>加粗链接</strong> <span class="math-tex">$x$</span></a>',
        )
        self.assertEqual(
            study.render_inline("**链接 [文字](https://example.com) 加粗**"),
            '<strong>链接 <a href="https://example.com" target="_blank" rel="noopener">文字</a> 加粗</strong>',
        )
        self.assertEqual(
            study.render_inline("[参数](https://example.com?a==1&b==2)"),
            '<a href="https://example.com?a==1&amp;b==2" target="_blank" rel="noopener">参数</a>',
        )

        # 3. Bold combined with ==cloze== spans (both directions & multiple single-char clozes)
        bold_cloze = study.render_inline("**==挖空加粗==**")
        self.assertTrue(bold_cloze.startswith('<strong><span class="cloze-chip"'))
        self.assertTrue(bold_cloze.endswith("</span></strong>"))
        self.assertNotIn("**", bold_cloze)

        cloze_bold = study.render_inline("==**加粗挖空**==")
        self.assertTrue(cloze_bold.startswith('<span class="cloze-chip"'))
        self.assertIn('<span class="cloze-inner"><strong>加粗挖空</strong></span>', cloze_bold)
        self.assertNotIn("**", cloze_bold)

        two_bold_clozes = study.render_inline("**==a==**，**==b==**")
        self.assertEqual(two_bold_clozes.count("<strong>"), 2)
        self.assertEqual(two_bold_clozes.count('class="cloze-chip"'), 2)
        self.assertNotIn("**", two_bold_clozes)

        nested_two_clozes = study.render_inline("**==a== 和 ==b==**")
        self.assertEqual(nested_two_clozes.count("<strong>"), 1)
        self.assertEqual(nested_two_clozes.count('class="cloze-chip"'), 2)
        self.assertNotIn("**", nested_two_clozes)

        # 4. Bold interacting with single asterisks, bold-italic, and stray *
        self.assertEqual(study.render_inline("**a *b* c**"), "<strong>a <em>b</em> c</strong>")
        self.assertEqual(study.render_inline("**a*b**"), "<strong>a*b</strong>")
        self.assertEqual(study.render_inline("***粗斜体***"), "<em><strong>粗斜体</strong></em>")
        self.assertEqual(study.render_inline("**a *b***"), "<strong>a <em>b</em></strong>")
        self.assertEqual(study.render_inline("*a **b***"), "<em>a <strong>b</strong></em>")
        self.assertEqual(study.render_inline("a*b**c**"), "a*b<strong>c</strong>")
        self.assertEqual(
            study.render_inline("一个 *孤立星号 和 **合法加粗**"),
            "一个 *孤立星号 和 <strong>合法加粗</strong>",
        )
        self.assertEqual(study.render_inline("2 * 3 = 6，且 4 * 5 = 20"), "2 * 3 = 6，且 4 * 5 = 20")

        # 5. Negative cases: code, math, unmatched **, empty ****, whitespace inside **, HTML escaping, sentinel collision
        self.assertEqual(study.render_inline("`**not bold**`"), "<code>**not bold**</code>")
        self.assertEqual(study.render_inline("$$a**b$$"), '<span class="math-tex">$$a**b$$</span>')
        self.assertEqual(study.render_inline("$a**b$"), '<span class="math-tex">$a**b$</span>')
        self.assertEqual(study.render_inline("**未闭合"), "**未闭合")
        self.assertEqual(study.render_inline("****"), "****")
        self.assertEqual(study.render_inline("** **"), "** **")
        self.assertEqual(study.render_inline("** a**"), "** a**")
        self.assertEqual(study.render_inline("**a **"), "**a **")
        self.assertEqual(
            study.render_inline("**<x>**"),
            "<strong>&lt;x&gt;</strong>",
        )
        sentinel_src = "含 \x00SWIPE0\x00 的 **$x$** 与 `y`"
        sentinel_out = study.render_inline(sentinel_src)
        self.assertIn("\x00SWIPE0\x00", sentinel_out)
        self.assertIn('<strong><span class="math-tex">$x$</span></strong>', sentinel_out)
        self.assertIn("<code>y</code>", sentinel_out)

        # 6. Full Swipe-Review deck + #deck-context-data stays raw Markdown/LaTeX (</ escaped)
        lesson = {
            "kind": "day",
            "doc_id": "bold-fix-test",
            "title": "加粗渲染修复测试",
            "date": "2026-12-22",
            "mode": "复习",
            "duration": "10 分钟",
            "goals": ["验证 **“核心结论”** 和 **$f(x)$**"],
            "prerequisites": [],
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1",
                    "explanation": [
                        {
                            "title": "含公式和挖空的加粗",
                            "board": [
                                {
                                    "label": "重点",
                                    "content": (
                                        "**“关键定理（一）”**紧接中文：当 **$x \\to 0$** 时，"
                                        "**代码 `a**b` 不加粗**，且 **==重点==** 与 **公式 $x = ==1==$ 结论**。"
                                        "另含 `**not bold**`、$$a**b$$ 和 </script>。"
                                    ),
                                }
                            ],
                            "dialogue": [
                                {
                                    "role": "teacher",
                                    "text": "一个 *孤立星号 和 **“合法加粗”**，紧接 **$y = x^2$**。",
                                }
                            ],
                            "plain": "通俗总结：**“核心词”** 与 **$x+1$**，代码 `**raw**`。",
                            "analogy": "就像 **《说明》** 里写的那样。",
                        }
                    ],
                }
            ],
            "review_points": ["**结论**：记住 **$a+b$**"],
        }
        out = swipe.render_day_swipe_html(lesson)
        card = out.split('id="card-U1-concept-1"', 1)[1].split("</article>", 1)[0]
        # Strip protected code/math spans before checking for leaked **
        card_visible = re.sub(r"<code>[\s\S]*?</code>|<span class=\"math-tex\">[\s\S]*?</span>", "", card)
        self.assertNotIn("**", card_visible)
        self.assertIn("<strong>“关键定理（一）”</strong>紧接中文", card)
        self.assertIn('<strong><span class="math-tex">$x \\to 0$</span></strong>', card)
        self.assertIn("<strong>代码 <code>a**b</code> 不加粗</strong>", card)
        self.assertIn("<code>**not bold**</code>", card)
        self.assertIn('<span class="math-tex">$$a**b$$</span>', card)
        self.assertIn(r'<strong>公式 <span class="math-tex">$x = {\swipeCloze{1}}$</span> 结论</strong>', card)

        # Verify #deck-context-data preserves raw Markdown/LaTeX and escapes </
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        raw_json_str = m.group(1)
        self.assertNotIn("</script>", raw_json_str)
        ctx = json.loads(raw_json_str.replace("<\\/", "</"))
        self.assertIn("**“关键定理（一）”**", ctx["card-U1-concept-1"]["rawText"])
        self.assertIn("</script>", ctx["card-U1-concept-1"]["rawText"])
        self.assertIn("**“核心词”**", ctx["card-U1-concept-1"]["plain"])

        check_inline_js(out)

        # 7. Verify JS renderRescueInline behavior in Node.js if available
        node = shutil.which("node")
        if node:
            js_start = out.index("  function renderRescueInline(raw) {")
            js_end = out.index("  function openRescueDrawer(", js_start)
            rescue_fn = out[js_start:js_end]
            harness = f"""
const assert = require('assert');
function escapeHtml(s) {{
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}}
{rescue_fn}
assert.strictEqual(renderRescueInline('**“核心”**紧接中文'), '<strong>“核心”</strong>紧接中文');
assert.strictEqual(renderRescueInline('**含 $x+1$ 加粗**'), '<strong>含 <span class="math-tex">$x+1$</span> 加粗</strong>');
assert.strictEqual(renderRescueInline('`**not bold**`'), '<code>**not bold**</code>');
assert.strictEqual(renderRescueInline('$$a**b$$'), '<span class="math-tex">$$a**b$$</span>');
assert.strictEqual(renderRescueInline('**a** 和 **b**'), '<strong>a</strong> 和 <strong>b</strong>');
assert.strictEqual(renderRescueInline('**a****b**'), '<strong>a</strong><strong>b</strong>');
assert.strictEqual(renderRescueInline('**a*b**'), '<strong>a*b</strong>');
assert.strictEqual(renderRescueInline('**未闭合'), '**未闭合');
assert.strictEqual(renderRescueInline('****'), '****');
assert.strictEqual(renderRescueInline('**<x>**'), '<strong>&lt;x&gt;</strong>');
assert.strictEqual(renderRescueInline('**a **b**'), '**a <strong>b</strong>');
console.log('OK');
"""
            with tempfile.TemporaryDirectory() as tmp:
                js_path = Path(tmp) / "rescue_bold_check.js"
                js_path.write_text(harness, encoding="utf-8")
                proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"JS rescue inline test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_10_multiline_math_cloze_pointer_and_stacking(self) -> None:
        cases_repro = (
            "$$\n"
            "\\begin{cases}\n"
            "x(\\theta) = ==r(\\theta)\\cos\\theta== \\\\\n"
            "y(\\theta) = ==r(\\theta)\\sin\\theta==\n"
            "\\end{cases}\n"
            "$$"
        )
        cases_3row = (
            "$$\n"
            "\\begin{cases}\n"
            "x = ==\\rho\\sin\\varphi\\cos\\theta== \\\\\n"
            "y = ==\\rho\\sin\\varphi\\sin\\theta== \\\\\n"
            "z = ==\\rho\\cos\\varphi==\n"
            "\\end{cases}\n"
            "$$"
        )
        aligned_multi = (
            "$$\n"
            "\\begin{aligned}\n"
            "f(x) &= ==a_1 x== + ==b_1== \\\\\n"
            "g(x) &= ==a_2 x== + ==b_2==\n"
            "\\end{aligned}\n"
            "$$"
        )
        frac_stacked = r"$$K = \frac{==x_1 + x_2==}{==y_1 + y_2==}$$"

        for src, expected_count in (
            (cases_repro, 2),
            (cases_3row, 3),
            (aligned_multi, 4),
            (frac_stacked, 2),
        ):
            rendered = study.render_rich_block(src)
            self.assertIn('<div class="math-block">', rendered)
            self.assertEqual(rendered.count(r"\swipeCloze{"), expected_count)
            self.assertNotIn("==", rendered)

        lesson = {
            "kind": "day",
            "doc_id": "issue-10-multiline-cloze",
            "title": "多行公式挖空测试",
            "date": "2026-12-22",
            "mode": "复习",
            "duration": "10 分钟",
            "goals": ["验证多行公式上下排列挖空均可独立点击"],
            "prerequisites": [],
            "units": [
                {
                    "id": "U1",
                    "title": "参数方程",
                    "explanation": [
                        {
                            "title": "极坐标转直角坐标",
                            "board": [{"label": "复现公式", "content": cases_repro}],
                            "dialogue": [{"role": "teacher", "text": "逐行点击验证"}],
                        }
                    ],
                }
            ],
        }
        classic_lesson = {
            **lesson,
            "units": [
                {
                    "id": "U1",
                    "title": "参数方程",
                    "explanation": [cases_repro],
                }
            ],
        }
        swipe_out = swipe.render_day_swipe_html(lesson)
        classic_out = study.build_html("day", classic_lesson)

        for label, html_text in (("swipe", swipe_out), ("classic", classic_out)):
            # KaTeX stacking isolation & depth-spacer pointer-events pass-through
            katex_html_rule = html_text.split(".katex-html {", 1)[1].split("}", 1)[0]
            self.assertIn("isolation: isolate;", katex_html_rule, f"Missing isolation in {label}")
            for spacer_sel in (
                ".katex .vlist-t2 > .vlist-r:nth-child(2),",
                ".katex .vlist-t2 > .vlist-r:nth-child(2) .vlist,",
                ".katex .vlist-s,",
                ".katex .strut,",
                ".katex .pstrut {",
            ):
                self.assertIn(spacer_sel, html_text, f"Missing spacer selector {spacer_sel!r} in {label}")
            spacer_rule = html_text.split(".katex .vlist-t2 > .vlist-r:nth-child(2),", 1)[1].split("}", 1)[0]
            self.assertIn("pointer-events: none;", spacer_rule, f"Missing pointer-events: none in {label}")

            chip_rule = html_text.split(".katex .cloze-chip.cloze-math {", 1)[1].split("}", 1)[0]
            self.assertIn("pointer-events: auto;", chip_rule, f"Missing pointer-events: auto in {label}")
            self.assertIn("z-index: 1;", chip_rule, f"Missing z-index: 1 in {label}")

            self.assertIn(r"{\swipeCloze{r(\theta)\cos\theta}}", html_text)
            self.assertIn(r"{\swipeCloze{r(\theta)\sin\theta}}", html_text)
            check_inline_js(html_text)

        self.assertIn("card-cloze-toggle", swipe_out)
        m = CTX_DATA_RE.search(swipe_out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        raw_text = ctx["card-U1-concept-1"]["rawText"]
        self.assertIn(r"==r(\theta)\cos\theta==", raw_text)
        self.assertIn(r"==r(\theta)\sin\theta==", raw_text)
        self.assertNotIn(r"\swipeCloze", raw_text)

    def test_issue_15_static_diagrams_helper_and_card_wiring(self) -> None:
        svg_a = "<svg viewBox='0 0 100 50'><circle cx='50' cy='25' r='10'/></svg>"
        svg_b = "<svg viewBox='0 0 80 40'><rect x='5' y='5' width='70' height='30'/></svg>"

        # Helper accepts bare string, dict, or list
        bare = study.render_diagrams(svg_a)
        self.assertIn('<details class="diagram-fold" open>', bare)
        self.assertIn("🖼️ 示意图", bare)
        self.assertIn(svg_a, bare)

        closed_dict = study.render_diagrams(
            {"title": "受力图", "caption": "注意摩擦力方向", "svg": svg_b, "default_open": False}
        )
        self.assertIn('<details class="diagram-fold">', closed_dict)
        self.assertNotIn(" open>", closed_dict)
        self.assertIn("示意图 · 受力图", closed_dict)
        self.assertIn("注意摩擦力方向", closed_dict)

        non_collapsible = study.render_diagrams(
            {"title": "常驻图", "svg": svg_a, "collapsible": False}
        )
        self.assertNotIn("<details", non_collapsible)
        self.assertIn('<figure class="card-diagram"', non_collapsible)
        self.assertIn("常驻图", non_collapsible)

        self.assertEqual(study.render_diagrams(None), "")
        self.assertEqual(study.render_diagrams([]), "")

        lesson = {
            "kind": "day",
            "doc_id": "issue-15-diagrams",
            "title": "静态示意图集成测试",
            "units": [
                {
                    "id": "U1",
                    "title": "图形辅助",
                    "explanation": [
                        {
                            "title": "概念卡带图",
                            "board": [
                                {"label": "板书块1", "content": "公式内容", "diagram": {"title": "板书图", "svg": svg_a}}
                            ],
                            "diagram": {"title": "概念卡图", "svg": svg_b},
                            "dialogue": [{"role": "teacher", "text": "看左边示意图。"}],
                        }
                    ],
                    "pitfalls": [
                        {
                            "title": "避坑带图",
                            "trap": "误区",
                            "fix": "铁律",
                            "diagram": {"title": "避坑图", "svg": svg_a},
                        }
                    ],
                    "quick_checks": [
                        {
                            "id": "QC1",
                            "title": "快检带图",
                            "prompt": "判断趋势",
                            "diagram": {"title": "快检图", "svg": svg_b},
                            "options": ["A", "B"],
                            "answer": 0,
                            "explanation": "解析",
                        }
                    ],
                    "examples": [
                        {
                            "id": "E1",
                            "title": "例题带图",
                            "prompt": "例题题干",
                            "diagram": {"title": "例题图", "svg": svg_a},
                            "steps": [
                                {"board": "第1步板书", "talk": "第1步讲解", "diagram": {"title": "步骤图", "svg": svg_b}}
                            ],
                        }
                    ],
                    "exercises": [
                        {
                            "id": "Q1",
                            "type": "建模题",
                            "prompt": "题干不含图，请自行画图分析。",
                            "diagram": {"title": "可选题干提示图", "svg": svg_a},
                            "solution": "文字解析",
                            "solution_diagram": {"title": "解答草图", "svg": svg_b},
                        },
                        {
                            "id": "Q2",
                            "type": "纯图答案题",
                            "prompt": "只提供解答图。",
                            "solution_diagram": svg_a,
                        },
                    ],
                }
            ],
            "mixed_exercises": [
                {
                    "id": "M1",
                    "type": "综合题",
                    "prompt": "综合题干",
                    "diagram": {"title": "综合展开图", "svg": svg_a, "default_open": True},
                    "solution": "综合解析",
                    "solution_diagram": {"title": "综合解答图", "svg": svg_b},
                }
            ],
        }
        swipe_out = swipe.render_day_swipe_html(lesson)
        classic_out = study.build_html("day", lesson)

        for title in ("板书图", "概念卡图", "避坑图", "快检图", "例题图", "步骤图", "可选题干提示图", "解答草图", "综合展开图", "综合解答图"):
            self.assertIn(title, swipe_out)

        # Prompt diagram on exercise defaults collapsed unless opted in
        self.assertIn('<details class="diagram-fold"><summary><span class="diagram-summary-label">🖼️ 示意图 · 可选题干提示图</span>', swipe_out)
        self.assertIn('<details class="diagram-fold" open><summary><span class="diagram-summary-label">🖼️ 示意图 · 综合展开图</span>', swipe_out)
        # Quick-check diagram defaults collapsed
        self.assertIn('<details class="diagram-fold"><summary><span class="diagram-summary-label">🖼️ 示意图 · 快检图</span>', swipe_out)
        # Solution diagram appears inside solution-fold (including when solution text is omitted)
        self.assertIn("解答草图", swipe_out.split('data-ex-id="Q1"', 1)[1].split("solution-fold", 1)[1])
        self.assertIn('data-ex-id="Q2"', swipe_out)
        self.assertIn("solution-fold", swipe_out.split('data-ex-id="Q2"', 1)[1].split("</article>", 1)[0])

        # Classic renderer also wires diagrams on pitfalls, examples, steps, and exercises
        for title in ("避坑图", "例题图", "步骤图", "可选题干提示图", "解答草图", "综合展开图", "综合解答图"):
            self.assertIn(title, classic_out)

        # Overview CSS keeps diagrams unclipped
        self.assertIn("body.overview-mode .diagram-fold", swipe_out)
        check_inline_js(swipe_out)
        check_inline_js(classic_out)

        # Legacy JSON without any diagrams renders cleanly without diagram-fold markup
        legacy = {
            "kind": "day",
            "doc_id": "legacy-no-diagram",
            "title": "无图旧课程",
            "units": [
                {
                    "id": "u1",
                    "title": "基础",
                    "explanation": ["**定义**：无图课程"],
                    "exercises": [{"id": "L1", "prompt": "无图练习", "solution": "无图解析"}],
                }
            ],
        }
        legacy_out = swipe.render_day_swipe_html(legacy)
        self.assertNotIn('<details class="diagram-fold"', legacy_out)
        check_inline_js(legacy_out)

    # ── v1.2 new tests (#8, #9, #11) ──────────────────────────────────────────

    def test_svg_defs_id_scoping_across_multiple_diagrams(self) -> None:
        svg_tpl = (
            '<svg viewBox="0 0 200 100" aria-labelledby="t1 d1">'
            '<title id="t1">向量图</title><desc id="d1">箭头说明</desc>'
            '<defs>'
            '<marker id="arrow" markerWidth="6" markerHeight="6"><path d="M0,0 L6,3 L0,6 z"/></marker>'
            '<linearGradient id="grad"><stop offset="0%" stop-color="var(--accent)"/></linearGradient>'
            '<circle id="dot" r="4"/>'
            '</defs>'
            '<rect width="100" height="40" fill="url(#grad)"/>'
            '<line x1="10" y1="50" x2="180" y2="50" marker-end="url(\'#arrow\')"/>'
            '<use href="#dot" x="40" y="50"/>'
            '<use xlink:href="#dot" x="80" y="50"/>'
            '<use href="#external-missing" x="90" y="50"/>'
            "</svg>"
        )

        # Direct scope_svg_ids rewrites id, url(#...), href="#...", xlink:href="#...", aria-labelledby
        scoped = study.scope_svg_ids(svg_tpl, "c1-")
        self.assertIn('id="c1-arrow"', scoped)
        self.assertIn('id="c1-grad"', scoped)
        self.assertIn('id="c1-dot"', scoped)
        self.assertIn('fill="url(#c1-grad)"', scoped)
        self.assertIn("marker-end=\"url('#c1-arrow')\"", scoped)
        self.assertIn('href="#c1-dot"', scoped)
        self.assertIn('xlink:href="#c1-dot"', scoped)
        self.assertIn('aria-labelledby="c1-t1 c1-d1"', scoped)
        # Undeclared external ref stays untouched
        self.assertIn('href="#external-missing"', scoped)

        # Two inline <svg> blocks in one string get distinct prefixes
        pair = study.scope_svg_ids(svg_tpl + svg_tpl, "blk-")
        self.assertIn('id="blk-arrow"', pair)
        self.assertIn('id="blk-s2-arrow"', pair)

        # Across two separate cards in a swipe deck, identical <defs> IDs never collide
        lesson = {
            "kind": "day",
            "doc_id": "svg-scope-dedupe",
            "title": "SVG ID 隔离测试",
            "units": [
                {
                    "id": "U1",
                    "title": "矢量",
                    "explanation": [
                        {"title": "卡 1", "board": [{"label": "图 1", "content": "说明 1"}], "diagram": svg_tpl},
                        {"title": "卡 2", "board": [{"label": "图 2", "content": "说明 2"}], "diagram": svg_tpl},
                    ],
                }
            ],
        }
        out = swipe.render_day_swipe_html(lesson)
        arrow_ids = re.findall(r'id="(d\d+-arrow)"', out)
        self.assertEqual(len(arrow_ids), 2)
        self.assertEqual(len(set(arrow_ids)), 2, f"Expected unique scoped SVG IDs across cards, got {arrow_ids}")
        for aid in arrow_ids:
            self.assertIn(f"url('#{aid}')", out)
        check_inline_js(out)

    def test_table_pipes_in_math_code_escapes_and_alignment(self) -> None:
        table_md = "\n".join([
            "| 表达式 | 范数 / 绝对值 | 代码示例 | 转义竖线 |",
            "| :--- | :---: | ---: | --- |",
            r"| 绝对值 | $|x - 1|$ | `a | b` | foo \| bar |",
            r"| 向量范数 | $\|\vec{v}\| = \sqrt{x^2+y^2}$ | `x || y` | a \| b |",
        ])
        out = study.render_rich_block(table_md)
        self.assertIn('<div class="table-wrap"><table>', out)
        self.assertIn('<th style="text-align:left">表达式</th>', out)
        self.assertIn('<th style="text-align:center">范数 / 绝对值</th>', out)
        self.assertIn('<th style="text-align:right">代码示例</th>', out)
        self.assertIn("<th>转义竖线</th>", out)

        # Each body row must stay 4 columns (pipes inside $...$, `...`, \| must NOT split cells)
        tbody = out.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
        rows = re.findall(r"<tr>(.*?)</tr>", tbody)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(len(re.findall(r"<td\b", row)), 4, f"Unexpected column split in row: {row}")

        self.assertIn('<span class="math-tex">$|x - 1|$</span>', out)
        self.assertIn(r'<span class="math-tex">$\|\vec{v}\| = \sqrt{x^2+y^2}$</span>', out)
        self.assertIn("<code>a | b</code>", out)
        self.assertIn("<code>x || y</code>", out)
        self.assertIn("<td>foo | bar</td>", out)
        self.assertIn("<td>a | b</td>", out)

        # Non-table pipe lines (invalid separator) fall back to paragraphs safely
        not_table = "| not a table |\n| still prose |"
        fallback_out = study.render_rich_block(not_table)
        self.assertNotIn("<table>", fallback_out)
        self.assertEqual(fallback_out.count("<p>"), 2)

    def test_escaped_dollar_and_adjacent_display_math_protection(self) -> None:
        # Escaped \$ should not open math in MATH_OR_CODE_RE, CLOZE_GUARD_RE, or render_inline
        price_src = r"单价 \$5 到 \$10，真实公式 $x + 1$，挖空 ==重点=="
        self.assertEqual(len(study.MATH_OR_CODE_RE.findall(price_src)), 1)
        self.assertEqual(study.MATH_OR_CODE_RE.findall(price_src)[0], "$x + 1$")
        guard_tokens = study.CLOZE_GUARD_RE.findall(price_src)
        self.assertEqual(guard_tokens, ["$x + 1$", "==重点=="])

        rendered_price = study.render_inline(price_src)
        self.assertEqual(rendered_price.count('<span class="math-tex">'), 1)
        self.assertIn('<span class="math-tex">$x + 1$</span>', rendered_price)
        self.assertEqual(rendered_price.count('class="cloze-chip"'), 1)

        # Single-line two display-math blocks `$$a$$ 与 $$b$$` must NOT merge into one .math-block
        two_disp = "$$a$$ 与 $$b$$"
        out_two = study.render_rich_block(two_disp)
        self.assertNotIn('<div class="math-block">', out_two)
        self.assertEqual(out_two.count('<span class="math-tex">'), 2)
        self.assertIn('<span class="math-tex">$$a$$</span>', out_two)
        self.assertIn('<span class="math-tex">$$b$$</span>', out_two)
        self.assertIn("与", out_two)

    def test_fenced_code_blocks_blockquotes_and_nested_lists(self) -> None:
        # 1. Fenced code block preserves indentation and protects #, $var, ==x==, **bold**, HTML tags
        code_md = (
            "```python\n"
            "# heading comment\n"
            "def f(x):\n"
            "    price = '$100'\n"
            "    if x == 1 and x == 2:\n"
            "        return '**not bold**' + '<tag>'\n"
            "```"
        )
        out_code = study.render_rich_block(code_md)
        self.assertIn('<div class="code-block-wrap">', out_code)
        self.assertIn('<span class="code-lang">python</span>', out_code)
        self.assertIn('data-copy-code', out_code)
        self.assertIn('<pre><code class="language-python">', out_code)
        self.assertIn("# heading comment\ndef f(x):\n    price = '$100'\n", out_code)
        self.assertIn("&lt;tag&gt;", out_code)
        self.assertNotIn("<h3>", out_code)
        self.assertNotIn('class="math-tex"', out_code)
        self.assertNotIn('class="cloze-chip"', out_code)
        self.assertNotIn("<strong>", out_code)

        # Tilde fence without language defaults to "code" label
        tilde_md = "~~~\n  indented line\n~~~"
        out_tilde = study.render_rich_block(tilde_md)
        self.assertIn('<span class="code-lang">code</span>', out_tilde)
        self.assertIn("  indented line", out_tilde)

        # 2. Blockquotes support rich inline & nested elements
        bq_md = "> 核心提醒：**不要跳步**\n>\n> - 先查定义域\n> - 再算 $f'(x)$"
        out_bq = study.render_rich_block(bq_md)
        self.assertIn('<blockquote class="md-blockquote">', out_bq)
        self.assertIn("<strong>不要跳步</strong>", out_bq)
        self.assertIn("<ul>", out_bq)
        self.assertIn('<span class="math-tex">$f\'(x)$</span>', out_bq)

        # 3. Nested lists (2-space and 4-space indentation, mixed ul/ol)
        nested_2 = "- 外层 1\n  - 内层 1a\n  - 内层 1b\n- 外层 2\n  1. 有序子项 1\n  2. 有序子项 2"
        out_n2 = study.render_rich_block(nested_2)
        self.assertEqual(out_n2.count("<ul>"), 2)
        self.assertEqual(out_n2.count("</ul>"), 2)
        self.assertEqual(out_n2.count("<ol>"), 1)
        self.assertEqual(out_n2.count("</ol>"), 1)
        self.assertEqual(out_n2.count("<li>"), 6)
        self.assertEqual(out_n2.count("</li>"), 6)

        nested_4 = "1. 一级 A\n    - 二级 A1\n        - 三级 A1i\n2. 一级 B"
        out_n4 = study.render_rich_block(nested_4)
        self.assertEqual(out_n4.count("<ol>"), 1)
        self.assertEqual(out_n4.count("<ul>"), 2)
        self.assertEqual(out_n4.count("<li>"), 4)
        self.assertEqual(out_n4.count("</li>"), 4)


    def test_inline_link_sanitizes_unsafe_schemes_and_supports_balanced_parens(self) -> None:
        # Balanced parentheses in Wikipedia-style URLs stay intact
        wiki = "[函数](https://en.wikipedia.org/wiki/Function_(mathematics))"
        out_wiki = study.render_inline(wiki)
        self.assertIn(
            '<a href="https://en.wikipedia.org/wiki/Function_(mathematics)" '
            'target="_blank" rel="noopener">函数</a>',
            out_wiki,
        )
        self.assertFalse(out_wiki.endswith(")"))

        # Safe relative, anchor, mailto, tel links are preserved
        for safe_url in ("./day1.html", "../knowledge.html#kp-1", "#sec-2", "mailto:study@example.com", "tel:+123456"):
            self.assertEqual(study.sanitize_href(safe_url), safe_url)

        # Dangerous schemes (including mixed case, leading whitespace, control chars, protocol-relative) are neutralized
        for bad_md in (
            "[xss](javascript:alert(1))",
            "[xss](  JaVaScRiPt:alert(1))",
            "[xss](java\tscript:alert(1))",
            "[xss](data:text/html,<script>alert(1)</script>)",
            "[xss](vbscript:msgbox(1))",
            "[xss](//evil.example/phish)",
            r"[xss](\\evil.example/phish)",
            r"[xss](/\evil.example/phish)",
            r"[xss](\/evil.example/phish)",
        ):
            out_bad = study.render_inline(bad_md)
            self.assertNotIn("<a ", out_bad, f"Unsafe link should not emit <a>: {bad_md} -> {out_bad}")
            self.assertNotIn("javascript:", out_bad.lower())
            self.assertNotIn("vbscript:", out_bad.lower())
            self.assertNotIn("data:text/html", out_bad.lower())
            self.assertIn("xss", out_bad)

        for bad_href in (
            "//evil.com",
            r"\\evil.com",
            r"/\evil.com",
            r"\/evil.com",
            "/\t/evil.com",
            "  \\ /evil.com",
        ):
            self.assertEqual(study.sanitize_href(bad_href), "", f"Unsafe href should be rejected: {bad_href!r}")

    def test_doc_nav_and_knowledge_links_sanitize_unsafe_hrefs(self) -> None:
        unsafe_day = {
            "kind": "day",
            "title": "安全测试课",
            "links": {
                "knowledge": "javascript:alert(1)",
                "plan": "./plan.html",
                "prev_day": "data:text/html,boom",
                "next_day": "./day2.html",
            },
            "units": [
                {
                    "id": "U1",
                    "title": "单元一",
                    "knowledge_ids": ["KP1"],
                    "explanation": ["内容"],
                }
            ],
        }
        out_swipe = swipe.render_day_swipe_html(unsafe_day)
        self.assertNotIn("javascript:alert", out_swipe)
        self.assertNotIn("data:text/html", out_swipe)
        self.assertIn('href="./plan.html"', out_swipe)
        self.assertIn('href="./day2.html"', out_swipe)

        unsafe_plan = {
            "kind": "plan",
            "title": "安全计划",
            "links": {"knowledge": "javascript:evil()"},
            "days": [{"id": "D1", "title": "Day 1", "href": "javascript:evil()", "knowledge_ids": ["KP1"]}],
        }
        out_plan = study.build_html("plan", unsafe_plan)
        self.assertNotIn("javascript:evil", out_plan)
        self.assertNotIn('class="day-open-link"', out_plan)
        check_inline_js(out_swipe)
        check_inline_js(out_plan)

if __name__ == "__main__":
    unittest.main()
