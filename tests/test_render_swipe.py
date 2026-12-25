"""Automated unit tests for Swipe-Review renderers and inline JS syntax."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_update  # noqa: E402
import lint_study  # noqa: E402
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402

SCRIPT_TAG_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>[\s\S]*?)</script>", re.IGNORECASE)
CTX_DATA_RE = re.compile(
    r'<script[^>]+id="deck-context-data"[^>]*>([\s\S]*?)</script>',
    re.IGNORECASE,
)


def check_inline_js(html_text: str) -> None:
    """Validate every non-JSON inline <script> block using `node --check` if available."""
    node = shutil.which("node")
    if not node:
        return
    blocks = []
    for match in SCRIPT_TAG_RE.finditer(html_text):
        attrs = match.group("attrs")
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        if re.search(r'type\s*=\s*["\']application/json["\']', attrs, re.IGNORECASE):
            continue
        code = match.group("body").strip()
        if code:
            blocks.append(code)
    assert blocks, "Expected at least one inline JS script block"
    with tempfile.TemporaryDirectory() as tmp:
        for idx, code in enumerate(blocks, start=1):
            js_file = Path(tmp) / f"block_{idx}.js"
            js_file.write_text(code, encoding="utf-8")
            proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
            if proc.returncode != 0:
                raise AssertionError(f"JS syntax error in inline script #{idx}:\n{proc.stderr}")


def run_node_script(script: str, filename: str = "check.js") -> subprocess.CompletedProcess[str] | None:
    """Write JS source to a temp file and run it with `node`; return None if node is unavailable."""
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        js_path = Path(tmp) / filename
        js_path.write_text(script, encoding="utf-8")
        return subprocess.run([node, str(js_path)], capture_output=True, text=True)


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


class TestSwipeDayRenderer(unittest.TestCase):
    def test_example_lesson_renders_all_eight_card_types_and_valid_js(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        for kind in ["intro", "concept", "pitfall", "quick_check", "widget", "example", "exercise", "review"]:
            self.assertIn(f'data-card-kind="{kind}"', out, f"Missing card kind: {kind}")

        # Exercise features preserved
        self.assertIn("Typst 输入", out)
        self.assertIn("LaTeX 输入", out)
        self.assertIn("答案在图片上", out)
        self.assertIn("展开逐步解析与答案", out)

        # Peeking track, two-tier rescue, dark mode, cloze
        self.assertIn("deck-viewport", out)
        self.assertIn("rescue-tier-1", out)
        self.assertIn("rescue-tier-2", out)
        self.assertIn('data-theme="dark"', out)
        self.assertIn("step-stuck-btn", out)
        self.assertIn('class="cloze-chip"', out)

        # Context payload integrity (raw LaTeX intact)
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("card-E1", ctx)
        self.assertEqual(len(ctx["card-E1"]["steps"]), 3)
        self.assertIn("\\lim_{x \\to 1^-}", ctx["card-E1"]["steps"][0]["action"])
        self.assertIn("bubbles", ctx["card-U1-concept-1"])
        self.assertGreaterEqual(len(ctx["card-U1-concept-1"]["bubbles"]), 2)

        check_inline_js(out)

    def test_v3_left_blackboard_right_teacher_emoji_sfx_and_peeking(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        # Calibrated subtle peeking geometry (~54px desktop, no horizontal shrink)
        self.assertIn("--viewport-max-w: 1640px", out)
        self.assertIn("--peek-inset: 144px", out)
        self.assertIn("scaleY(0.965)", out)

        # Zero "师" avatars anywhere in rendered HTML; emoji avatars used instead
        self.assertNotIn(">师<", out)
        self.assertIn("chat-avatar", out)
        for em in ("👋", "⚡", "🧭", "🎉"):
            self.assertIn(em, out)

        # Left Blackboard (.board-pane) strictly precedes Right Teacher (.chat-pane)
        # on teaching cards, example cards, AND exercise cards
        concept_card = out.split('id="card-U1-concept-1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(concept_card.index("board-pane"), concept_card.index("chat-pane"))
        example_card = out.split('id="card-E1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(example_card.index("board-pane"), example_card.index("chat-pane"))
        exercise_card = out.split('data-ex-id="A1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(exercise_card.index("board-pane"), exercise_card.index("exercise-work-pane"))

        # Click-bubbling fix for "本页讲完啦" / card switching + quick-check next btn
        self.assertIn("if (ev.target !== card) return;", out)
        self.assertIn("qc-next-btn", out)

        # Web Audio SFX toggle + warning sound cues (now housed inside unified settings menu)
        for marker in (
            "settings-toggle-btn",
            "sound-mute-btn",
            "SwipeAudio",
            "playSfx",
            "WARN_SFX_SELECTOR",
            "data-sfx=\"warn\"",
            "swipe-review:sound",
        ):
            self.assertIn(marker, out, f"Missing v3 audio/UX marker: {marker}")

        # Split layout markers preserved
        for marker in [
            "card-split",
            "board-pane",
            "chat-pane",
            "chat-msg",
            "board-block",
            'data-board-step="1"',
            'data-beat-idx="1"',
            "bubble-stuck-btn",
            "chat-next-btn",
            "board-step-item",
            "exercise-work-pane",
            'class="exercise-card card-split"',
            "scratch-preview",
            "image-answer-placeholder",
            "eval-btn",
        ]:
            self.assertIn(marker, out, f"Missing split marker: {marker}")

        # Context contains per-bubble raw text for rescue drawer
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("boardStep", ctx["card-U1-concept-1"]["bubbles"][0])
        self.assertEqual(ctx["card-U1-concept-1"]["bubbles"][0]["boardStep"], 1)

    def test_mobile_landscape_split_and_zen_mode_contract(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        # Split collapse applies only to portrait or very narrow viewports (both card & exercise rules)
        collapse_mq = "@media (max-width: 900px) and (orientation: portrait), (max-width: 559px)"
        self.assertEqual(out.count(collapse_mq), 2)

        # Compact landscape media query is bounded to mobile widths and placed AFTER baseline overrides
        mq = swipe.LANDSCAPE_COMPACT_MQ
        self.assertIn("(max-width: 1024px)", mq)
        mq_header = f"@media {mq}"
        mq_pos = out.index(mq_header)
        for anchor in (
            ".pane-bar {",
            ".swipe-dock {",
            ".dock-btn {",
            ".dock-btn-next {",
            "body.overview-mode .deck-segbar {",
        ):
            self.assertLess(out.index(anchor), mq_pos, f"Expected {anchor!r} before compact landscape media query")

        # Overview mode remains unaffected and hides the floating Zen pill
        self.assertNotIn(":root.landscape-zen", out)
        self.assertIn("html.landscape-zen body:not(.overview-mode)", out)
        self.assertIn("body.overview-mode .landscape-zen-pill { display: none !important; }", out)
        self.assertNotIn("html:not(.landscape-zen) #landscape-zen-pill", out)
        self.assertIn("calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset))", out[mq_pos:])

        # Accessibility & JS controller hygiene
        self.assertIn('id="landscape-zen-pill" class="landscape-zen-pill" role="toolbar"', out)
        self.assertIn('id="zen-fs-btn" title="进入全屏" aria-label="切换全屏" aria-pressed="false"', out)
        self.assertIn('id="zen-toggle-btn" title="展开工具栏" aria-label="展开或收起工具栏" aria-pressed="false"', out)
        self.assertIn("document.fullscreenEnabled", out)
        self.assertIn("zenPrevBtn.disabled = currentIdx === 0", out)
        self.assertIn("zenNextBtn.disabled = currentIdx >= total - 1", out)
        self.assertNotIn("prevBtn.click()", out)
        self.assertNotIn("nextBtn.click()", out)
        self.assertNotIn("__LANDSCAPE_COMPACT_MQ__", out)

        check_inline_js(out)

    def test_legacy_daily_json_backward_compatibility(self) -> None:
        legacy = {
            "kind": "day",
            "doc_id": "legacy-test",
            "title": "旧版课程兼容测试",
            "date": "2026-12-01",
            "mode": "复习",
            "duration": "30 分钟",
            "goals": ["掌握旧格式自动拆卡"],
            "prerequisites": ["基础函数"],
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1：旧版字符串格式",
                    "explanation": [
                        "**单调有界准则**：若数列单调递增且有上界，则极限存在。",
                        "第二段不含加粗标题，也应该自动生成卡片。",
                        "包含 </script> 字符的安全转义测试。",
                    ],
                    "pitfalls": [
                        "严禁未证存在就取极限。",
                    ],
                    "examples": [
                        {
                            "id": "E1",
                            "title": "旧版例题",
                            "prompt": "求 $\\lim_{n\\to\\infty} \\frac{1}{n}$。",
                            "steps": [
                                {"action": "分子为常数 1，分母趋于无穷。", "reason": "基础极限。"},
                            ],
                        }
                    ],
                    "exercises": [
                        {
                            "id": "Q1",
                            "type": "基础题",
                            "prompt": "计算 $\\lim_{n\\to\\infty} \\frac{2}{n}$。",
                            "hints": ["分母趋于无穷"],
                            "solution": "结果为 $0$。",
                        }
                    ],
                }
            ],
            "review_points": ["检查极限存在性"],
        }
        out = swipe.render_day_swipe_html(legacy)
        self.assertIn("单调有界准则", out)
        self.assertIn('data-card-kind="concept"', out)
        self.assertIn('data-card-kind="pitfall"', out)
        self.assertIn('data-card-kind="example"', out)
        self.assertIn('data-card-kind="exercise"', out)
        self.assertNotIn(">师<", out)

        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("</script>", ctx["card-U1-concept-3"]["rawText"])
        check_inline_js(out)

    def test_cli_routes_day_to_swipe_and_supports_classic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = ROOT / "examples" / "day-lesson.json"
            swipe_out = tmp_path / "swipe.html"
            classic_out = tmp_path / "classic.html"

            r1 = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "render_study_html.py"), str(src), str(swipe_out), "--kind", "day"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertIn("swipe-deck-mode", swipe_out.read_text(encoding="utf-8"))

            r2 = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "render_study_html.py"),
                    str(src),
                    str(classic_out),
                    "--kind",
                    "day",
                    "--layout",
                    "classic",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertNotIn("swipe-deck-mode", classic_out.read_text(encoding="utf-8"))

    def test_other_document_kinds_render_with_dark_theme(self) -> None:
        for kind in ["knowledge", "plan", "errors"]:
            out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertIn(':root[data-theme="dark"]', out)
            self.assertIn("data-theme-toggle", out)
            check_inline_js(out)


class TestDemoSiteAssets(unittest.TestCase):
    def test_stem_example_showcases_math_cloze_and_theme_aware_widget(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        self.assertIn(r"{\swipeCloze{\lim_{x \to x_0^+} f(x)}}", out)
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn(r"==\lim_{x \to x_0^+} f(x)==", ctx["card-U1-concept-2"]["rawText"])

        widget_html = data["units"][0]["widgets"][0]["html"]
        for hard in ("#fff", "#DFDDD4", "#2F5241", "#A95A42"):
            self.assertNotIn(hard, widget_html, f"Widget should use CSS variables instead of {hard}")
        for var in ("var(--surface)", "var(--border)", "var(--accent)", "var(--warn)", "var(--muted)", "var(--text)"):
            self.assertIn(var, widget_html)
        self.assertIn(":root[data-theme='dark'] .custom-widget #w-svg", widget_html)
        self.assertIn("(() => {", widget_html)

    def test_humanities_example_renders_clean_public_deck(self) -> None:
        raw = (ROOT / "examples" / "day-lesson-humanities.json").read_text(encoding="utf-8")
        for forbidden in ("study.hxdevlab.xyz", "红灯", "二刷", "保及格", "/home/", "/Users/", "obsidian://"):
            self.assertNotIn(forbidden, raw)

        data = json.loads(raw)
        out = swipe.render_day_swipe_html(data)
        for kind in ("intro", "concept", "pitfall", "quick_check", "example", "review"):
            self.assertIn(f'data-card-kind="{kind}"', out, f"Missing humanities card kind: {kind}")
        self.assertNotIn(">师<", out)
        self.assertIn('class="cloze-chip"', out)

        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertEqual(len(ctx), 15)
        self.assertIn("==马克思主义中国化==", ctx["card-U1-concept-1"]["rawText"])
        check_inline_js(out)

    def test_demo_homepage_links_theme_sync_and_valid_js(self) -> None:
        homepage = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        for required in (
            'href="./stem.html"',
            'href="./humanities.html"',
            'href="./summary-map.svg"',
            'href="https://github.com/MinzeKoi/Swipe-Review"',
            "swipe-review:theme",
            "data-theme-toggle",
            "prefers-color-scheme: dark",
            "prefers-reduced-motion",
            "\\swipeCloze",
        ):
            self.assertIn(required, homepage, f"Missing homepage marker: {required}")
        check_inline_js(homepage)


class TestIssueFixes(unittest.TestCase):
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

    def test_issue_5_latex_input_mode_and_runtime_helpers(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)
        errors_out = study.build_html("errors", study.SCHEMAS["errors"])

        for label, html_text in (
            ("swipe", swipe_out),
            ("classic", classic_out),
            ("errors", errors_out),
        ):
            for marker in (
                'data-mode="typst"',
                'data-mode="latex"',
                'data-mode="image"',
                "Typst 输入",
                "LaTeX 输入",
                "swipe-review:math-input-mode",
                "getPreferredMathMode",
                "setPreferredMathMode",
                "normalizeAnswerMode",
                "renderLatexSegment",
                "looksLikePureLatexMath",
                "renderFormulaPreview",
                "renderTypstPreview",
                "refreshAllTypstPreviews",
                "getExerciseFeedbackSyntaxNote",
            ):
                self.assertIn(marker, html_text, f"Missing LaTeX input marker {marker!r} in {label}")
            check_inline_js(html_text)

        node = shutil.which("node")
        if node:
            # Extract shared JS helper block from the rendered HTML and verify behavior directly
            script_blocks = [
                m.group("body")
                for m in SCRIPT_TAG_RE.finditer(swipe_out)
                if not re.search(r"\bsrc\s*=", m.group("attrs"), re.IGNORECASE)
                and not re.search(r'type\s*=\s*["\']application/json["\']', m.group("attrs"), re.IGNORECASE)
            ]
            shared_js = next(
                b for b in script_blocks if "MATH_INPUT_MODE_KEY" in b
            ).split("document.addEventListener('DOMContentLoaded'", 1)[0]
            harness = f"""
const assert = require('assert');
const store = {{}};
const localStorage = {{
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
const window = {{
  katex: {{
    renderToString: (tex, opts) => `<KATEX:${{opts.displayMode ? 'D' : 'I'}}>${{tex}}</KATEX>`,
  }},
  typst2tex: code => `T2L(${{code}})`,
}};
const document = {{
  querySelectorAll: () => [],
  documentElement: {{ dataset: {{}} }},
}};
{shared_js}
assert.strictEqual(getPreferredMathMode(), 'typst');
setPreferredMathMode('latex');
assert.strictEqual(getPreferredMathMode(), 'latex');
assert.strictEqual(normalizeAnswerMode('latex', 'typst'), 'latex');
assert.strictEqual(normalizeAnswerMode('unknown', 'latex'), 'latex');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['typst']), '（公式采用 Typst 语法）');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['latex']), '（公式采用 LaTeX 语法）');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['typst', 'latex']), '（公式含 Typst 与 LaTeX，详见各题标注）');

assert.strictEqual(looksLikePureLatexMath('\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5'), true);
assert.strictEqual(looksLikePureLatexMath('\\\\begin{{cases}} x, & x > 0 \\\\\\\\ 0, & x \\\\le 0 \\\\end{{cases}}'), true);
assert.strictEqual(looksLikePureLatexMath('x^2 + 1 = 5'), true);
assert.strictEqual(looksLikePureLatexMath('这是一段普通中文说明'), false);
assert.strictEqual(looksLikePureLatexMath('\\\\text{{解：}} x = 1'), true);

function makeMockTa(value, mode) {{
  const preview = {{ hidden: true }};
  const body = {{ innerHTML: '' }};
  const label = {{ textContent: '' }};
  const wrap = {{
    querySelector: sel => ({{ '.scratch-preview': preview, '.scratch-preview-body': body, '.scratch-preview-label': label }}[sel] || null),
  }};
  const card = {{ dataset: {{ answerMode: mode }} }};
  return {{
    ta: {{ value, closest: sel => (sel === '.scratch-wrap' ? wrap : (sel === '.exercise-card' ? card : null)) }},
    preview, body, label,
  }};
}}

// LaTeX delimited preview ($$...$$, $...$, \\[...\\], \\(...\\))
const d1 = makeMockTa('先算 $x+1$ 再看 $$\\\\frac{{1}}{{2}}$$ 以及 \\\\[a^2\\\\] 和 \\\\(b^2\\\\)', 'latex');
renderFormulaPreview(d1.ta);
assert.strictEqual(d1.preview.hidden, false);
assert.strictEqual(d1.label.textContent, 'LaTeX 公式预览');
assert.ok(d1.body.innerHTML.includes('<KATEX:I>x+1</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:D>\\\\frac{{1}}{{2}}</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:D>a^2</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:I>b^2</KATEX>'));

// Pure LaTeX without delimiters
const d2 = makeMockTa('\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5', 'latex');
renderFormulaPreview(d2.ta);
assert.strictEqual(d2.preview.hidden, false);
assert.ok(d2.body.innerHTML.includes('<KATEX:D>\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5</KATEX>'));

// Plain Chinese in LaTeX mode keeps preview hidden
const d3 = makeMockTa('我觉得这道题要先讨论左右极限', 'latex');
renderFormulaPreview(d3.ta);
assert.strictEqual(d3.preview.hidden, true);

// Typst mode still converts via typst2tex
const d4 = makeMockTa('答案 $frac(1, 2)$', 'typst');
renderFormulaPreview(d4.ta);
assert.strictEqual(d4.preview.hidden, false);
assert.strictEqual(d4.label.textContent, 'Typst 公式预览');
assert.ok(d4.body.innerHTML.includes('<KATEX:I>T2L(frac(1, 2))</KATEX>'));

// Unclosed LaTeX delimiter shows hint
const d5 = makeMockTa('$$x + 1', 'latex');
renderFormulaPreview(d5.ta);
assert.strictEqual(d5.preview.hidden, false);
assert.ok(d5.body.innerHTML.includes('请补全配对'));
console.log('OK');
"""
            with tempfile.TemporaryDirectory() as tmp:
                js_path = Path(tmp) / "latex_check.js"
                js_path.write_text(harness, encoding="utf-8")
                proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"JS behavior test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_7_sound_volume_popover_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="settings-control"',
            'id="settings-toggle-btn"',
            'id="settings-popover"',
            'id="sound-mute-btn"',
            'id="sound-volume-slider"',
            'id="sound-volume-value"',
            'id="sound-volume-ticks"',
            'min="0" max="200"',
            "swipe-review:sound",
            "swipe-review:sound-volume",
            "setVolume",
            "getVolumeIcon",
            "parseSavedVolume",
            "volumeScale",
            "createDynamicsCompressor",
            "Math.pow(v, 1.35)",
        ):
            self.assertIn(marker, out, f"Missing sound volume marker: {marker}")
        check_inline_js(out)

    def test_issue_12_sound_volume_boost_and_gain_curve(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")

        # Extract the real SwipeAudio IIFE from the generated HTML and test its behavior
        m = re.search(r"const SwipeAudio = \(\(\) => \{.*?\n  \}\)\(\);", out, re.S)
        self.assertIsNotNone(m, "Could not extract SwipeAudio IIFE")
        swipe_audio_js = m.group(0)

        harness = r"""
const assert = require('assert');
function runCase(savedSound, savedVol, hasCompressor = true) {
  const storage = {};
  if (savedSound !== null) storage['swipe-review:sound'] = savedSound;
  if (savedVol !== null) storage['swipe-review:sound-volume'] = savedVol;
  const localStorage = {
    getItem: k => (k in storage ? storage[k] : null),
    setItem: (k, v) => { storage[k] = String(v); },
  };
  const makeEl = () => ({
    textContent: '',
    value: '',
    attrs: {},
    classes: new Set(),
    classList: {
      toggle(name, force) { if (force) this._s.add(name); else this._s.delete(name); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
  });
  const soundToggleBtn = makeEl(); soundToggleBtn.classList._s = soundToggleBtn.classes;
  const soundMuteBtn = makeEl(); soundMuteBtn.classList._s = soundMuteBtn.classes;
  const soundVolumeSlider = makeEl(); soundVolumeSlider.classList._s = soundVolumeSlider.classes;
  const soundVolumeValue = makeEl(); soundVolumeValue.classList._s = soundVolumeValue.classes;

  const events = { compressors: [], gains: [], oscs: [], connections: [] };
  const makeParam = () => ({
    ops: [],
    setValueAtTime(v, t) { this.ops.push(['set', v, t]); },
    linearRampToValueAtTime(v, t) { this.ops.push(['lin', v, t]); },
    exponentialRampToValueAtTime(v, t) { this.ops.push(['exp', v, t]); },
  });
  function FakeAudioContext() {
    this.currentTime = 1.0;
    this.state = 'running';
    this.destination = { kind: 'destination' };
    this.resume = () => Promise.resolve();
    this.createOscillator = () => {
      const o = { kind: 'osc', type: '', frequency: makeParam(), start() {}, stop() {}, connect(dest) { events.connections.push(['osc', dest.kind]); } };
      events.oscs.push(o);
      return o;
    };
    this.createGain = () => {
      const g = { kind: 'gain', gain: makeParam(), connect(dest) { events.connections.push(['gain', dest.kind]); } };
      events.gains.push(g);
      return g;
    };
    this.createBiquadFilter = () => ({
      kind: 'filter', type: '', frequency: makeParam(),
      connect(dest) { events.connections.push(['filter', dest.kind]); },
    });
    if (hasCompressor) {
      this.createDynamicsCompressor = () => {
        const comp = {
          kind: 'compressor',
          threshold: makeParam(),
          knee: makeParam(),
          ratio: makeParam(),
          attack: makeParam(),
          release: makeParam(),
          connect(dest) { events.connections.push(['compressor', dest.kind]); },
        };
        events.compressors.push(comp);
        return comp;
      };
    }
  }
  const window = { AudioContext: FakeAudioContext };
  """ + swipe_audio_js + r"""
  return { SwipeAudio, storage, soundToggleBtn, soundMuteBtn, soundVolumeSlider, soundVolumeValue, events };
}

function peakOf(gainNode) {
  const ops = gainNode.gain.ops;
  const lin = ops.find(op => op[0] === 'lin');
  return lin ? lin[1] : 0;
}

// 1. Default 100%: louder than legacy 0.08 tap peak and routed through DynamicsCompressor
{
  const c = runCase(null, null);
  assert.strictEqual(c.SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(c.SwipeAudio.isEnabled(), true);
  assert.strictEqual(c.soundVolumeValue.textContent, '100%');
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), false);
  c.SwipeAudio.play('tap');
  const tapPeak100 = peakOf(c.events.gains[0]);
  assert.ok(tapPeak100 >= 0.2, `Expected louder default tap peak >= 0.2, got ${tapPeak100}`);
  assert.strictEqual(c.events.compressors.length, 1);
  assert.ok(c.events.connections.some(([src, dst]) => src === 'gain' && dst === 'compressor'));
  assert.ok(c.events.connections.some(([src, dst]) => src === 'compressor' && dst === 'destination'));

  // Hold-before-decay envelope present (setValueAtTime at peak after linearRamp)
  const ops = c.events.gains[0].gain.ops;
  assert.strictEqual(ops.length, 4, `Expected attack+hold+decay envelope (4 ops), got ${ops.length}`);
  assert.strictEqual(ops[1][0], 'lin');
  assert.strictEqual(ops[2][0], 'set');
  assert.strictEqual(ops[2][1], ops[1][1]);
  assert.ok(ops[2][2] > ops[1][2]);

  // 200% boost is strictly louder than 100% and capped under 0.95
  c.SwipeAudio.setVolume(2.0);
  assert.strictEqual(c.SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(c.storage['swipe-review:sound-volume'], '200');
  assert.strictEqual(c.soundVolumeSlider.value, '200');
  assert.strictEqual(c.soundVolumeValue.textContent, '200%');
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), true);
  c.SwipeAudio.play('tap');
  const tapPeak200 = peakOf(c.events.gains[1]);
  assert.ok(tapPeak200 > tapPeak100 * 1.8, `Expected 200% peak >> 100%, got ${tapPeak200} vs ${tapPeak100}`);
  assert.ok(tapPeak200 <= 0.95);

  // Turning up past 200% clamps to 2.0
  c.SwipeAudio.setVolume(3.5);
  assert.strictEqual(c.SwipeAudio.getVolume(), 2.0);

  // Turning down to 50% stays gentler than 100%
  c.SwipeAudio.setVolume(0.5);
  c.SwipeAudio.play('tap');
  const tapPeak50 = peakOf(c.events.gains[2]);
  assert.ok(tapPeak50 < tapPeak100 * 0.5, `Expected 50% perceptual taper, got ${tapPeak50} vs ${tapPeak100}`);
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), false);

  // warn at 200% stays capped safely below 1.0 even per-oscillator
  c.SwipeAudio.setVolume(2.0);
  c.SwipeAudio.play('warn');
  for (const g of c.events.gains.slice(3)) {
    assert.ok(peakOf(g) <= 0.92, `warn gain exceeded ceiling: ${peakOf(g)}`);
  }
}

// 2. Backward compatibility with legacy localStorage values
{
  assert.strictEqual(runCase('on', '0.5').SwipeAudio.getVolume(), 0.5);
  assert.strictEqual(runCase('on', '1').SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(runCase('on', '2').SwipeAudio.getVolume(), 0.02);
  assert.strictEqual(runCase('on', '75').SwipeAudio.getVolume(), 0.75);
  assert.strictEqual(runCase('on', '100').SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(runCase('on', '1.5').SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(runCase('on', '150').SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(runCase('on', '200').SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(runCase('on', '999').SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(runCase('on', '-5').SwipeAudio.getVolume(), 0);
  assert.strictEqual(runCase('on', '0').SwipeAudio.isEnabled(), false);

  // Saved muted with 150% restores 150% on toggle
  const muted = runCase('off', '150');
  assert.strictEqual(muted.SwipeAudio.isEnabled(), false);
  assert.strictEqual(muted.SwipeAudio.getVolume(), 0);
  muted.SwipeAudio.toggle();
  assert.strictEqual(muted.SwipeAudio.isEnabled(), true);
  assert.strictEqual(muted.SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(muted.storage['swipe-review:sound'], 'on');
  assert.strictEqual(muted.storage['swipe-review:sound-volume'], '150');
}

// 3. Fallback when DynamicsCompressorNode is unavailable
{
  const c = runCase('on', '100', false);
  c.SwipeAudio.play('tap');
  assert.strictEqual(c.events.gains.length, 1);
  assert.ok(c.events.connections.some(([src, dst]) => src === 'gain' && dst === 'destination'));
}
console.log('SwipeAudio issue #12 checks passed');
"""
        proc = run_node_script(harness, "swipe_audio_check.js")
        if proc is None:
            self.skipTest("node is not installed")
        self.assertEqual(proc.returncode, 0, f"SwipeAudio JS test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_8_mobile_touch_swipe_and_widget_guard(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            "TOUCH_DRAG_IGNORE_SELECTOR",
            "MOUSE_DRAG_IGNORE_SELECTOR",
            "addEventListener('touchstart'",
            "addEventListener('touchmove'",
            "passive: false",
            "canScrollHorizontally",
            "getCurrentBaseX",
            "orientationchange",
            "ev.pointerType === 'touch'",
        ):
            self.assertIn(marker, out, f"Missing mobile swipe marker: {marker}")

        m = re.search(r"const TOUCH_DRAG_IGNORE_SELECTOR = '([^']+)';", out)
        self.assertIsNotNone(m)
        touch_sel = m.group(1)
        for allowed_swipe in (".custom-widget", "svg", ".board-block", ".chat-bubble", "button", ".cloze-chip"):
            self.assertNotIn(allowed_swipe, touch_sel, f"{allowed_swipe} should not block touch swipes")
        for blocked_control in ("textarea", "input", "select"):
            self.assertIn(blocked_control, touch_sel, f"{blocked_control} should block touch swipes")

        # Scrollable panes allow vertical pan without blocking horizontal swipe handling
        for pane_rule in (".card-split {", ".board-pane {", ".chat-pane {"):
            chunk = out.split(pane_rule, 1)[1].split("}", 1)[0]
            self.assertIn("touch-action: pan-y;", chunk, f"Missing touch-action: pan-y on {pane_rule}")
        check_inline_js(out)

    def test_idle_focus_reminder_controls_sound_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="idle-reminder-row"',
            'id="idle-enable-switch"',
            'id="idle-custom-controls"',
            'id="idle-unit-group"',
            'data-idle-unit="min"',
            'data-idle-unit="sec"',
            'id="idle-duration-slider"',
            'id="idle-duration-input"',
            'id="idle-duration-value"',
            'id="idle-continuous-switch"',
            'id="idle-reminder-toast"',
            'id="idle-resume-btn"',
            'id="idle-disable-btn"',
            ".sound-popover[hidden]",
            ".idle-reminder-toast[hidden]",
            "left: 12px;",
            "width: fit-content;",
            "swipe-review:idle-remind-min",
            "swipe-review:idle-remind-sec",
            "swipe-review:idle-remind-continuous",
            "IDLE_CONTINUOUS_INTERVAL_MS",
            "MAX_IDLE_BEEPS",
            "normalizeIdleSeconds",
            "normalizeIdleMinutes",
            "formatIdleDuration",
            "shouldPauseIdleReminder",
            "syncCardContext",
            "idleRemind",
            "visibilitychange",
            "if (ev.key !== 'Escape') {",
            "onTimerRunningChangeForIdle",
            "onIdleContextChange",
            "onIdleUserAction",
            "if (typeof onIdleContextChange === 'function') onIdleContextChange();",
        ):
            self.assertIn(marker, out, f"Missing idle focus reminder marker: {marker}")

        # Issue #29: no persistent dot badge class on settings button
        self.assertNotIn("has-idle-remind", out)

        # Popover styling preserves #12 volume boost slider and reduced-motion rules
        self.assertIn('id="sound-volume-slider"', out)
        self.assertIn('max="200"', out)
        self.assertIn('id="sound-mute-btn"', out)
        rm_chunks = [
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        ]
        rm_all = "\n".join(rm_chunks)
        for sel in (".idle-custom-controls", ".idle-unit-btn", ".sfx-preset-btn", ".sound-style-summary", ".idle-toast-btn", ".idle-reminder-toast.is-ringing"):
            self.assertIn(sel, rm_all, f"Missing reduced-motion transition reset for {sel}")

        # Node runtime behavior checks for pure helpers when node is available
        if shutil.which("node"):
            fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
            fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
            fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
            fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_sec)
            self.assertIsNotNone(fn_min)
            self.assertIsNotNone(fn_fmt)
            self.assertIsNotNone(fn_pause)
            harness = f"""
const assert = require('assert');
const IDLE_MIN_SEC = 10;
const IDLE_MAX_SEC = 3600;
{fn_sec.group(0)}
{fn_min.group(0)}
{fn_fmt.group(0)}
{fn_pause.group(0)}

assert.strictEqual(normalizeIdleSeconds('45'), 45);
assert.strictEqual(normalizeIdleSeconds(3), 10);
assert.strictEqual(normalizeIdleSeconds(9999), 3600);
assert.strictEqual(normalizeIdleSeconds('bad'), 0);
assert.strictEqual(normalizeIdleSeconds(0), 0);
assert.strictEqual(normalizeIdleMinutes('3'), 3);
assert.strictEqual(normalizeIdleMinutes(7), 7);
assert.strictEqual(normalizeIdleMinutes(0.5), 0.5);
assert.strictEqual(normalizeIdleMinutes('bad'), 0);
assert.strictEqual(formatIdleDuration(0), '关');
assert.strictEqual(formatIdleDuration(45), '45 秒');
assert.strictEqual(formatIdleDuration(180), '3 分钟');
assert.strictEqual(formatIdleDuration(95), '1 分 35 秒');

// Paused when off, hidden, running timer, review, exercise, or unanswered quick_check
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 0, hidden: false, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: true, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: true, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'review', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'exercise', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'quick_check', quizAnswered: false }}), true);

// Overview mode ignores single-card kind/quizAnswered, still pauses for off/hidden/timerRunning
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'review', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'exercise', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'quick_check', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 0, hidden: false, timerRunning: false, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: true, timerRunning: false, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: true, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);

// Active on concept card and answered quick_check card when visible and timer not running
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: false, cardKind: 'quick_check', quizAnswered: true }}), false);
console.log('OK');
"""
            proc = run_node_script(harness, "idle_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Idle reminder JS test failed:\n{proc.stdout}\n{proc.stderr}")

        check_inline_js(out)

    def test_idle_focus_reminder_runtime_behaviors(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        if not shutil.which("node"):
            self.skipTest("node is not installed")

        fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
        fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
        fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
        fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
        iife_idle = re.search(r"const IdleFocusReminder = \(\(\) => \{[\s\S]*?\n  \}\)\(\);", out)
        fn_overview = re.search(r"function setOverviewMode\(enabled\) \{[\s\S]*?\n  \}", out)
        esc_block = re.search(r"if \(ev\.key === 'Escape'\) \{[\s\S]*?\n    \}", out)
        self.assertIsNotNone(fn_sec)
        self.assertIsNotNone(fn_min)
        self.assertIsNotNone(fn_fmt)
        self.assertIsNotNone(fn_pause)
        self.assertIsNotNone(iife_idle)
        self.assertIsNotNone(fn_overview)
        self.assertIsNotNone(esc_block)
        self.assertIn("if (typeof onIdleContextChange === 'function') onIdleContextChange();", out)
        self.assertIn("IdleFocusReminder.syncCardContext();", fn_overview.group(0))
        self.assertNotIn("replace(/ · 久未操作提醒", out)

        harness = (
            r"""
const assert = require('assert');
const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';
const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';
const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';
const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';
const IDLE_MIN_SEC = 10;
const IDLE_MAX_SEC = 3600;
const IDLE_DEFAULT_ACTIVE_SEC = 180;
const IDLE_CONTINUOUS_INTERVAL_MS = 2400;
const MAX_IDLE_BEEPS = 2;

let fakeNow = 1000;
const realDateNow = Date.now;
Date.now = () => fakeNow;

let nextTimerId = 1;
const scheduled = new Map();
function setTimeout(fn, ms) {
  const id = nextTimerId++;
  scheduled.set(id, { id, fn, ms });
  return id;
}
function clearTimeout(id) {
  scheduled.delete(id);
}
function fireNextTimer() {
  const first = scheduled.entries().next();
  if (first.done) return false;
  const [id, entry] = first.value;
  scheduled.delete(id);
  entry.fn();
  return true;
}

const storage = { 'swipe-review:idle-remind-min': '3' };
const localStorage = {
  getItem: k => (k in storage ? storage[k] : null),
  setItem: (k, v) => { storage[k] = String(v); },
};

const listeners = new Map();
const document = {
  hidden: false,
  body: { classList: { toggle() {} } },
  addEventListener(type, fn) {
    if (!listeners.has(type)) listeners.set(type, []);
    listeners.get(type).push(fn);
  },
};
function dispatch(type, ev = {}) {
  for (const fn of listeners.get(type) || []) fn(ev);
}

const makeBtn = (extra = {}) => ({
  attrs: {},
  classes: new Set(),
  textContent: '',
  dataset: {},
  classList: {
    toggle(name, force) { if (force) this._s.add(name); else this._s.delete(name); },
  },
  setAttribute(k, v) { this.attrs[k] = String(v); },
  getAttribute(k) { return this.attrs[k] ?? null; },
  ...extra,
});
const soundToggleBtn = makeBtn(); soundToggleBtn.classList._s = soundToggleBtn.classes;
soundToggleBtn.setAttribute('title', '音效音量 100%（点击调节）');
const idleEnableSwitch = makeBtn(); idleEnableSwitch.classList._s = idleEnableSwitch.classes;
const idleCustomControls = makeBtn(); idleCustomControls.classList._s = idleCustomControls.classes;
const idleUnitBtns = [];
const idleDurationSlider = { min: '1', max: '60', step: '1', value: '3' };
const idleDurationInput = { min: '1', max: '60', step: '1', value: '3' };
const idleDurationValue = { textContent: '' };
const idleContinuousSwitch = makeBtn(); idleContinuousSwitch.classList._s = idleContinuousSwitch.classes;
const idleReminderToast = { hidden: true, classes: new Set(), classList: { toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); }, remove(n) { this._s.delete(n); } }, contains: () => false };
idleReminderToast.classList._s = idleReminderToast.classes;
const idleReminderMsg = { textContent: '' };
const idleResumeBtn = { textContent: '继续学习' };
const overviewBtn = makeBtn(); overviewBtn.classList._s = overviewBtn.classes;

const plays = [];
const SwipeAudio = {
  isEnabled: () => true,
  play: kind => plays.push(kind),
};

const cards = [
  { dataset: { cardId: 'c1', cardKind: 'concept' } },
  { dataset: { cardId: 'ex1', cardKind: 'exercise' } },
  { dataset: { cardId: 'rev1', cardKind: 'review' } },
  { dataset: { cardId: 'qc1', cardKind: 'quick_check' } },
];
let currentIdx = 0;
let isOverview = false;
const timerState = { status: 'idle' };
const state = { quizAnswers: {}, viewMode: 'deck' };
const dialogueControllers = new Map();
const saveState = () => {};
const requestAnimationFrame = fn => fn();
const centerCard = () => {};
let onSoundButtonSync = null;
let onTimerRunningChangeForIdle = null;
let onIdleContextChange = null;
let onIdleUserAction = null;
let lastTimerRunningForIdle = false;

"""
            + fn_sec.group(0)
            + "\n"
            + fn_min.group(0)
            + "\n"
            + fn_fmt.group(0)
            + "\n"
            + fn_pause.group(0)
            + "\n"
            + iife_idle.group(0)
            + "\n"
            + fn_overview.group(0)
            + r"""

// 1. Base sound title updates cleanly without regex stripping
assert.strictEqual(soundToggleBtn.getAttribute('title'), '音效音量 100%（点击调节） · 走神提醒 3 分钟');
onSoundButtonSync('音效音量 150%（增益）（点击调节）');
assert.strictEqual(soundToggleBtn.getAttribute('title'), '音效音量 150%（增益）（点击调节） · 走神提醒 3 分钟');
IdleFocusReminder.setMinutes(0, false);
assert.strictEqual(soundToggleBtn.getAttribute('title'), '音效音量 150%（增益）（点击调节）');
IdleFocusReminder.setMinutes(3, false);
assert.strictEqual(soundToggleBtn.getAttribute('title'), '音效音量 150%（增益）（点击调节） · 走神提醒 3 分钟');

// 2. visibilitychange after 1st beep resumes cleanly for 2nd beep and caps at MAX_IDLE_BEEPS = 2
plays.length = 0;
assert.strictEqual(scheduled.size, 1);
fireNextTimer(); // 1st beep
assert.strictEqual(plays.filter(p => p === 'idleRemind').length, 1);
assert.strictEqual(idleReminderToast.hidden, false);
assert.strictEqual(scheduled.size, 1);

document.hidden = true;
dispatch('visibilitychange');
assert.strictEqual(scheduled.size, 0);

document.hidden = false;
dispatch('visibilitychange');
assert.strictEqual(scheduled.size, 1, 'Expected 2nd beep to be rescheduled after tab returns');
fireNextTimer(); // 2nd beep
assert.strictEqual(plays.filter(p => p === 'idleRemind').length, 2);
assert.strictEqual(scheduled.size, 0, 'Expected no 3rd beep after reaching MAX_IDLE_BEEPS');

// 3. Passive events while toast is visible must NOT reset beepCount or reschedule beyond cap
fakeNow += 1000;
dispatch('wheel');
dispatch('scroll');
dispatch('input');
assert.strictEqual(scheduled.size, 0, 'Passive gestures while toast is visible must not reschedule timer');
assert.strictEqual(idleReminderToast.hidden, false);

// Direct gesture dismisses toast and starts fresh cycle
dispatch('pointerdown', { target: {} });
assert.strictEqual(idleReminderToast.hidden, true);
assert.strictEqual(scheduled.size, 1);

// Passive event while toast is hidden DOES reschedule
const oldTimerId = scheduled.keys().next().value;
fakeNow += 1000;
dispatch('wheel');
const newTimerId = scheduled.keys().next().value;
assert.notStrictEqual(newTimerId, oldTimerId);

// 4. Card transitions (exercise / review / quick_check unanswered vs answered / overview)
currentIdx = 1; // exercise
onIdleContextChange();
assert.strictEqual(scheduled.size, 0, 'exercise card should pause idle reminder');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even on exercise card');

setOverviewMode(false);
assert.strictEqual(scheduled.size, 0, 'leaving overview back to exercise should pause');

currentIdx = 2; // review
onIdleContextChange();
assert.strictEqual(scheduled.size, 0, 'review card should pause idle reminder');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even on review card');

setOverviewMode(false);
currentIdx = 3; // quick_check unanswered
onIdleContextChange();
assert.strictEqual(scheduled.size, 0, 'unanswered quick_check should pause idle reminder');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even on unanswered quick_check');

setOverviewMode(false);
assert.strictEqual(scheduled.size, 0);

state.quizAnswers.qc1 = 0; // answered quick_check
onIdleContextChange();
assert.strictEqual(scheduled.size, 1, 'answered quick_check should resume idle reminder');

// 5. Esc close order: toast -> timerPopover -> settingsPopover -> soundPopover -> drawer
const order = [];
const timerPopover = { hidden: false };
const settingsPopover = { hidden: false };
const soundPopover = { hidden: false };
const deckDrawer = { hidden: false };
const rescueDrawer = { hidden: true };
const escIdleToast = { hidden: false };
function runEsc() {
  const ev = { key: 'Escape', preventDefault() {} };
  const idleReminderToast = escIdleToast;
  const playSfx = kind => order.push(`sfx:${kind}`);
  const IdleFocusReminder = { dismiss() { escIdleToast.hidden = true; order.push('toast'); } };
  const closeTimerPopover = () => { timerPopover.hidden = true; order.push('timerPopover'); };
  const closeSettingsPopover = () => { settingsPopover.hidden = true; order.push('settingsPopover'); };
  const closeSoundPopover = () => { soundPopover.hidden = true; order.push('soundPopover'); };
  const closeAllDrawers = () => { deckDrawer.hidden = true; rescueDrawer.hidden = true; order.push('drawer'); };
  """
            + esc_block.group(0)
            + r"""
}
runEsc();
runEsc();
runEsc();
runEsc();
runEsc();
assert.deepStrictEqual(order, ['sfx:tap', 'toast', 'timerPopover', 'settingsPopover', 'soundPopover', 'sfx:tap', 'drawer']);

Date.now = realDateNow;
console.log('IdleFocusReminder runtime checks passed');
"""
        )
        proc = run_node_script(harness, "idle_runtime_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"Idle runtime JS test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_custom_sound_presets_controls_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="sound-style-details"',
            'id="sound-style-list"',
            'id="sound-style-reset-btn"',
            "swipe-review:sound-presets",
            "SOUND_PRESETS",
            "normalizeSoundPresets",
            "TAP_PRESET_PLAYERS",
            "onPresetSync",
            "cachedNoiseBuf",
            "getNoiseBuffer",
            "playNoise",
            "getMasterBus(c)",
            "volumeScale(volume)",
            "setPreset",
            "resetPresets",
        ):
            self.assertIn(marker, out, f"Missing sound preset marker: {marker}")

        # Preset groups use role="group" + aria-pressed (not radio without arrow-key roving)
        self.assertNotIn('role="radiogroup" aria-label="翻页音效"', out)
        self.assertNotIn('role="radiogroup" aria-label="久未操作提醒时长"', out)

        expected_presets = {
            "nav": ("default", "paper", "marimba", "bubble"),
            "success": ("default", "chime", "arcade", "bell"),
            "tap": ("default", "mech", "wood", "drop"),
            "idle": ("default", "chime", "soft", "radar"),
        }
        for cat, styles in expected_presets.items():
            for style in styles:
                needle = f'data-sfx-cat="{cat}" data-sfx-style="{style}"'
                self.assertIn(needle, out, f"Missing preset button: {needle}")

        # JSON.parse for saved presets is isolated in its own try/catch
        self.assertRegex(out, r"try\s*\{\s*const savedPresets = localStorage\.getItem\(SOUND_PRESETS_KEY\);")

        # Node runtime behavior check for normalizeSoundPresets + onPresetSync callback + tap lookup map
        if shutil.which("node"):
            m = re.search(r"const SwipeAudio = \(\(\) => \{.*?\n  \}\)\(\);", out, re.S)
            self.assertIsNotNone(m)
            fn_presets = re.search(r"function normalizeSoundPresets\(raw\) \{[\s\S]*?\n    \}", m.group(0))
            presets_const = re.search(r"const SOUND_PRESETS = \{[\s\S]*?\n    \};", m.group(0))
            self.assertIsNotNone(fn_presets)
            self.assertIsNotNone(presets_const)
            harness = f"""
const assert = require('assert');
{presets_const.group(0)}
{fn_presets.group(0)}

assert.deepStrictEqual(normalizeSoundPresets(null), {{ nav: 'default', success: 'default', tap: 'default', idle: 'default' }});
assert.deepStrictEqual(normalizeSoundPresets({{ nav: 'paper', success: 'invalid', tap: 123, idle: 'radar' }}), {{ nav: 'paper', success: 'default', tap: 'default', idle: 'radar' }});

// Verify SwipeAudio IIFE works self-contained with onPresetSync and TAP_PRESET_PLAYERS
const storage = {{}};
const localStorage = {{
  getItem: k => (k in storage ? storage[k] : null),
  setItem: (k, v) => {{ storage[k] = String(v); }},
}};
const syncedPresets = [];
const syncedTitles = [];
const onPresetSync = p => syncedPresets.push(p);
const onSoundButtonSync = t => syncedTitles.push(t);
const played = [];
function FakeAudioContext() {{
  this.currentTime = 0;
  this.sampleRate = 8000;
  this.state = 'running';
  this.destination = {{}};
  this.createBuffer = (_ch, len) => ({{ duration: len / 8000, getChannelData: () => new Float32Array(len) }});
  this.createBufferSource = () => ({{ buffer: null, connect() {{}}, start() {{ played.push('noise'); }}, stop() {{}} }});
  this.createOscillator = () => ({{ type: '', frequency: {{ setValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}}, start() {{ played.push('tone'); }}, stop() {{}} }});
  this.createGain = () => ({{ gain: {{ setValueAtTime() {{}}, linearRampToValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}} }});
  this.createBiquadFilter = () => ({{ type: '', Q: {{ setValueAtTime() {{}} }}, frequency: {{ setValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}} }});
}}
const window = {{ AudioContext: FakeAudioContext }};
const soundToggleBtn = null;
const soundMuteBtn = null;
const soundVolumeSlider = null;
const soundVolumeValue = null;
{m.group(0)}

assert.strictEqual(syncedPresets.length, 1);
assert.strictEqual(syncedTitles.length, 1);
assert.match(syncedTitles[0], /100%/);
SwipeAudio.setPreset('tap', 'mech', false);
assert.strictEqual(syncedPresets[syncedPresets.length - 1].tap, 'mech');
SwipeAudio.play('tap');
SwipeAudio.play('step');
SwipeAudio.play('tick');
assert.ok(played.includes('noise'), 'mech tap/step/tick should route through noise lookup');
SwipeAudio.resetPresets(false);
assert.deepStrictEqual(SwipeAudio.getPresets(), {{ nav: 'default', success: 'default', tap: 'default', idle: 'default' }});
console.log('OK');
"""
            proc = run_node_script(harness, "presets_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Sound presets JS test failed:\n{proc.stdout}\n{proc.stderr}")

        check_inline_js(out)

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

    def test_issue_11_global_persistent_timer_markup_and_audio_boundary(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="timer-control"',
            'id="timer-toggle-btn"',
            'id="timer-readout"',
            'id="timer-dot"',
            'id="timer-inline-toggle"',
            'id="timer-inline-hide"',
            'id="timer-popover"',
            'id="timer-mode-countdown"',
            'id="timer-mode-stopwatch"',
            'data-timer-preset="5"',
            'data-timer-preset="15"',
            'data-timer-preset="30"',
            'data-timer-preset="60"',
            'id="timer-custom-min"',
            'id="timer-custom-apply"',
            'id="timer-start-pause-btn"',
            'id="timer-reset-btn"',
            'id="timer-hide-btn"',
            'id="timer-collapse-btn"',
            'id="timer-alert-banner"',
            'id="zen-timer-chip"',
            "window.SwipeTimer",
            "[data-timer-start]",
            "[data-timer-mode=\"stopwatch\"]",
            "[data-timer-display]",
            "swipe-timer:change",
            "swipe-timer:complete",
            "SwipeAudio.play('mid')",
            "SwipeAudio.play('success')",
            "Math.pow(v, 1.35)",
            "@keyframes timer-gentle-pulse",
            ".timer-toggle-btn.is-finished { animation: none !important; }",
        ):
            self.assertIn(marker, out, f"Missing global timer marker: {marker}")

        # Verify timer popover sits inside fixed topbar (persistent across cards and overview-mode)
        header_match = re.search(r'<header class="swipe-topbar">([\s\S]*?)</header>', out)
        self.assertIsNotNone(header_match)
        self.assertIn('id="timer-control"', header_match.group(1))
        self.assertIn('id="timer-popover"', header_match.group(1))

        # Esc handler closes timer popover before drawers, and open popover guards global shortcuts
        esc_idx = out.index("if (ev.key === 'Escape')")
        esc_block = out[esc_idx : esc_idx + 600]
        self.assertIn("closeTimerPopover()", esc_block)
        self.assertIn("(timerPopover && !timerPopover.hidden)", esc_block)

        check_inline_js(out)

    def test_issue_11_global_timer_legacy_json_compatibility(self) -> None:
        legacy = {
            "kind": "day",
            "doc_id": "legacy-timer-check",
            "title": "旧版 JSON 自动附带全局计时器",
            "units": [
                {
                    "id": "u1",
                    "title": "概念",
                    "explanation": ["**核心公式**：$E = mc^2$"],
                    "examples": [],
                    "exercises": [],
                }
            ],
        }
        out = swipe.render_day_swipe_html(legacy)
        self.assertIn('id="timer-control"', out)
        self.assertIn("window.SwipeTimer", out)
        check_inline_js(out)

    def test_issue_11_global_timer_formatting_and_state_logic(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        fn_match = re.search(r"(function formatTimerMs\(ms, mode\) \{[\s\S]*?\n  \})", out)
        self.assertIsNotNone(fn_match, "Expected formatTimerMs helper in rendered JS")
        harness = f"""
const assert = require('assert');
{fn_match.group(1)}

assert.strictEqual(formatTimerMs(0, 'countdown'), '00:00');
assert.strictEqual(formatTimerMs(1, 'countdown'), '00:01');
assert.strictEqual(formatTimerMs(1000, 'countdown'), '00:01');
assert.strictEqual(formatTimerMs(15 * 60 * 1000, 'countdown'), '15:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000, 'countdown'), '60:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000 - 1, 'countdown'), '60:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000 - 1000, 'countdown'), '59:59');
assert.strictEqual(formatTimerMs(90 * 60 * 1000, 'countdown'), '1:30:00');
assert.strictEqual(formatTimerMs(-500, 'countdown'), '00:00');

assert.strictEqual(formatTimerMs(0, 'stopwatch'), '00:00');
assert.strictEqual(formatTimerMs(999, 'stopwatch'), '00:00');
assert.strictEqual(formatTimerMs(1000, 'stopwatch'), '00:01');
assert.strictEqual(formatTimerMs(60 * 60 * 1000, 'stopwatch'), '60:00');
assert.strictEqual(formatTimerMs(3601 * 1000, 'stopwatch'), '1:00:01');
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "timer_format.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"Timer format test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_14_dialogue_cta_alignment(self) -> None:
        lesson = {
            "kind": "day",
            "doc_id": "issue-14-cta",
            "title": "对话 CTA 对齐测试",
            "units": [
                {
                    "id": "U1",
                    "title": "极限直觉",
                    "explanation": [
                        {
                            "title": "概念引入",
                            "board": [{"label": "结论", "content": "趋势只看附近。", "step": 1}],
                            "dialogue": [
                                {"role": "teacher", "text": "第一句提问", "cta": "不在乎呀，接着说"},
                                {"role": "teacher", "text": "第二句展开", "cta": "继续看例子"},
                                {"role": "teacher", "text": "第三句收尾"},
                            ],
                        },
                        {
                            "title": "无自定义按钮",
                            "board": [{"label": "补充", "content": "默认回退。", "step": 1}],
                            "dialogue": [
                                {"role": "teacher", "text": "第一句无cta"},
                                {"role": "teacher", "text": "第二句无cta"},
                            ],
                        },
                    ],
                }
            ],
        }
        out = swipe.render_day_swipe_html(lesson)
        # SSR initial button text uses bubbles[initial_shown - 1].cta when present
        self.assertIn("不在乎呀，接着说 (1/3)</button>", out)
        # Missing cta falls back to default copy
        self.assertIn("继续听讲 (1/2) ↓</button>", out)
        # Ensure off-by-one bug is gone in JS
        self.assertNotIn("const upcoming = beats[shown];", out)
        self.assertIn("const currentBeat = beats[shown - 1];", out)
        check_inline_js(out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        # Extract the progressive dialogue CTA update block from syncDialogue and verify runtime behavior
        block_match = re.search(
            r"(const hasMore = shown < beats\.length;[\s\S]*?nextBeatBtn\.hidden = !hasMore;[\s\S]*?\n      \})",
            out,
        )
        self.assertIsNotNone(block_match, "Expected CTA update block in syncDialogue")
        harness = f"""
const assert = require('assert');
function computeLabel(beats, shown) {{
  const isOverview = false;
  const nextBeatBtn = {{ hidden: false, textContent: '' }};
  {block_match.group(1)}
  return {{ hidden: nextBeatBtn.hidden, text: nextBeatBtn.textContent }};
}}

const beatsWithCta = [
  {{ dataset: {{ cta: '不在乎呀，接着说' }} }},
  {{ dataset: {{ cta: '继续看例子' }} }},
  {{ dataset: {{}} }},
];
assert.deepStrictEqual(computeLabel(beatsWithCta, 1), {{ hidden: false, text: '不在乎呀，接着说 (1/3)' }});
assert.deepStrictEqual(computeLabel(beatsWithCta, 2), {{ hidden: false, text: '继续看例子 (2/3)' }});
assert.deepStrictEqual(computeLabel(beatsWithCta, 3), {{ hidden: true, text: '' }});

const beatsFallback = [
  {{ dataset: {{}} }},
  {{ dataset: {{ cta: '第二句按钮' }} }},
  {{ dataset: {{}} }},
];
assert.deepStrictEqual(computeLabel(beatsFallback, 1), {{ hidden: false, text: '继续听讲 (1/3) ↓' }});
assert.deepStrictEqual(computeLabel(beatsFallback, 2), {{ hidden: false, text: '第二句按钮 (2/3)' }});
assert.deepStrictEqual(computeLabel(beatsFallback, 3), {{ hidden: true, text: '' }});
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "cta_align.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"CTA alignment test failed:\n{proc.stdout}\n{proc.stderr}")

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

    def test_issue_15_example_lesson_includes_theme_aware_diagrams(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        self.assertIn("可去间断 vs 连续对比", out)
        self.assertIn("k(x) = |x-1|/(x-1) 在 x=1 处的阶跃图", out)
        self.assertIn('<details class="diagram-fold"', out)
        self.assertIn("var(--accent)", out)
        check_inline_js(out)

    def test_issue_16_four_state_exercise_self_eval(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)

        expected = ("独立做对", "看提示做对", "提示后无思路", "做错")
        for label, html_text in (("swipe", swipe_out), ("classic", classic_out)):
            for state_lbl in expected:
                self.assertIn(f'data-eval="{state_lbl}"', html_text, f"Missing {state_lbl} in {label}")
                self.assertIn(f'.eval-btn[data-eval="{state_lbl}"].active', html_text, f"Missing CSS for {state_lbl} in {label}")
            # Old 3-state button label must no longer be rendered as an active eval button
            self.assertNotIn('data-eval="卡壳/做错"', html_text, f"Legacy button still present in {label}")
            self.assertIn("自评统计：独立做对 ", html_text, f"Missing 4-state export summary in {label}")
            check_inline_js(html_text)

        # Swipe-specific markers: review breakdown, overview badge, SFX mapping
        for marker in (
            'id="review-eval-breakdown"',
            'id="eval-count-ok"',
            'id="eval-count-hint"',
            'id="eval-count-stuck"',
            'id="eval-count-wrong"',
            "body.overview-mode .ex-eval-badge[data-state]",
            "else if (next === '提示后无思路' || next === '做错') playSfx('warn', ev);",
            "val === '提示后无思路' || val === '做错' || val === '卡壳/做错'",
        ):
            self.assertIn(marker, swipe_out, f"Missing swipe marker: {marker}")

        # Classic progress text includes all 4 states
        self.assertIn("提示后无思路 ${c.stuck}｜做错 ${c.wrong}", classic_out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        fn_wrong = re.search(r"(function isEvalWrong\(val\) \{[\s\S]*?\n  \})", swipe_out)
        fn_count = re.search(r"(function countEvalStates\(cardsList, evalsMap\) \{[\s\S]*?\n  \})", swipe_out)
        self.assertIsNotNone(fn_wrong)
        self.assertIsNotNone(fn_count)
        harness = f"""
const assert = require('assert');
{fn_wrong.group(1)}
{fn_count.group(1)}

assert.strictEqual(isEvalWrong('独立做对'), false);
assert.strictEqual(isEvalWrong('看提示做对'), false);
assert.strictEqual(isEvalWrong('提示后无思路'), true);
assert.strictEqual(isEvalWrong('做错'), true);
assert.strictEqual(isEvalWrong('卡壳/做错'), true); // legacy localStorage compat
assert.strictEqual(isEvalWrong(''), false);

const cards = [
  {{ dataset: {{ exId: 'Q1' }} }},
  {{ dataset: {{ exId: 'Q2' }} }},
  {{ dataset: {{ exId: 'Q3' }} }},
  {{ dataset: {{ exId: 'Q4' }} }},
  {{ dataset: {{ exId: 'Q5' }} }},
];
const counts = countEvalStates(cards, {{
  Q1: '独立做对',
  Q2: '看提示做对',
  Q3: '提示后无思路',
  Q4: '做错',
}});
assert.deepStrictEqual(counts, {{ ok: 1, hint: 1, stuck: 1, wrong: 1, pending: 1 }});
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "eval_4state.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"4-state eval test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_17_palettes_tokens_precedence_and_contrast(self) -> None:
        required_tokens = {
            "bg",
            "surface",
            "surface-soft",
            "surface-card",
            "surface-elevated",
            "surface-inset",
            "board-bg",
            "board-dot",
            "border",
            "text",
            "muted",
            "accent",
            "accent-strong",
            "accent-soft",
            "warn",
            "warn-soft",
            "callout-warn-bg",
            "amber",
            "amber-soft",
            "pill-subtle-bg",
            "solution-summary",
            "cloze-bg",
            "cloze-border",
            "shadow",
            "shadow-active",
        }
        expected_ids = ["forest", "parchment", "mist", "plum", "crisp"]
        self.assertEqual(study.PALETTE_IDS, expected_ids)

        css = study.CSS
        self.assertIn(':root,\n:root[data-palette="forest"]', css)
        self.assertIn(':root[data-theme="dark"],\n:root[data-theme="dark"][data-palette="forest"]', css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)

        # Ensure swipe CSS does not re-declare --board-bg / --board-dot and clobber palette overrides
        self.assertNotIn("--board-bg:", swipe.SWIPE_CSS)
        self.assertNotIn("--board-dot:", swipe.SWIPE_CSS)

        def parse_rgb(hex_val: str) -> tuple[int, int, int]:
            h = hex_val.lstrip("#")
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

        def lum(rgb: tuple[int, int, int]) -> float:
            def ch(v: int) -> float:
                x = v / 255.0
                return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
            return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])

        def contrast(c1: str, c2: str) -> float:
            l1, l2 = lum(parse_rgb(c1)), lum(parse_rgb(c2))
            return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

        anchors = {
            "parchment": ("#FBF6EC", "#6B5335", "#191511", "#D1A774"),
            "mist": ("#F4F7FA", "#2F5577", "#131820", "#78AED9"),
            "plum": ("#F8F5F8", "#624368", "#19151C", "#B991C7"),
            "crisp": ("#F6F7F8", "#1D4D3D", "#101214", "#6CC9A1"),
        }
        for pal in study.PALETTES:
            pid = pal["id"]
            self.assertIn(f':root[data-palette="{pid}"]', css)
            self.assertIn(f':root[data-theme="dark"][data-palette="{pid}"]', css)
            for mode in ("light", "dark"):
                tokens = pal[mode]
                missing = required_tokens - set(tokens.keys())
                self.assertEqual(missing, set(), f"{pid}/{mode} missing tokens: {missing}")
                self.assertGreaterEqual(contrast(tokens["text"], tokens["bg"]), 4.5, f"{pid}/{mode} text/bg")
                self.assertGreaterEqual(contrast(tokens["muted"], tokens["surface"]), 4.5, f"{pid}/{mode} muted/surface")
                self.assertGreaterEqual(contrast(tokens["accent"], tokens["surface"]), 4.5, f"{pid}/{mode} accent/surface")
                if mode == "dark":
                    for k in ("accent", "warn", "amber"):
                        self.assertGreaterEqual(
                            contrast("#102018", tokens[k]), 4.5, f"{pid}/dark #102018 on {k}"
                        )
            if pid in anchors:
                l_bg, l_acc, d_bg, d_acc = anchors[pid]
                self.assertEqual(pal["light"]["bg"], l_bg)
                self.assertEqual(pal["light"]["accent"], l_acc)
                self.assertEqual(pal["dark"]["bg"], d_bg)
                self.assertEqual(pal["dark"]["accent"], d_acc)

    def test_issue_17_palette_picker_markup_on_all_non_swipe_pages(self) -> None:
        for kind in ("knowledge", "plan", "errors", "day"):
            out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertIn("data-palette-control", out, f"{kind} missing data-palette-control")
            self.assertIn("data-palette-toggle", out, f"{kind} missing data-palette-toggle")
            self.assertIn("data-palette-popover", out, f"{kind} missing data-palette-popover")
            self.assertIn("data-theme-toggle", out, f"{kind} missing data-theme-toggle")
            for pid in ("forest", "parchment", "mist", "plum", "crisp"):
                self.assertIn(f'data-palette-option="{pid}"', out, f"{kind} missing option {pid}")
            self.assertIn("swipe-review:palette", out)
            self.assertIn("window.SWIPE_PALETTES", out)
            self.assertIn("window.getSwipePalette", out)
            self.assertIn("window.applySwipePalette", out)
            check_inline_js(out)

        # Swipe deck also exposes the palette CSS & runtime API without touching topbar markup
        swipe_out = swipe.render_day_swipe_html(
            json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        )
        for pid in ("forest", "parchment", "mist", "plum", "crisp"):
            self.assertIn(f':root[data-palette="{pid}"]', swipe_out)
            self.assertIn(f':root[data-theme="dark"][data-palette="{pid}"]', swipe_out)
        self.assertIn("window.SWIPE_PALETTES", swipe_out)
        self.assertIn("window.getSwipePalette", swipe_out)
        self.assertIn("window.applySwipePalette", swipe_out)
        check_inline_js(swipe_out)

    def test_issue_17_palette_runtime_and_fouc_behavior(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        html_text = study.build_html("knowledge", study.SCHEMAS["knowledge"])
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", html_text)
        self.assertGreaterEqual(len(scripts), 2)
        head_script = scripts[0]
        main_script = scripts[1]

        # Extract palette helper block from main script
        helper_match = re.search(
            r"(const PALETTE_STORAGE_KEY = 'swipe-review:palette';[\s\S]*?window\.applySwipePalette = function\(palette\) \{[\s\S]*?\};)",
            main_script,
        )
        self.assertIsNotNone(helper_match, "Expected palette helper block in main script")

        # Extract DOMContentLoaded palette popover wiring block
        dom_match = re.search(
            r"(const activePalette = window\.getSwipePalette\(\);[\s\S]*?if \(openCtrl\) closePalettePopovers\(openCtrl\);\s*\}\);)",
            main_script,
        )
        self.assertIsNotNone(dom_match, "Expected palette popover wiring in DOMContentLoaded")

        harness = f"""
const assert = require('assert');
const vm = require('vm');

function makeClassList() {{
  const set = new Set();
  return {{
    add: c => set.add(c),
    remove: c => set.delete(c),
    toggle: (c, force) => {{
      const has = set.has(c);
      const next = force === undefined ? !has : Boolean(force);
      if (next) set.add(c); else set.delete(c);
      return next;
    }},
    contains: c => set.has(c),
  }};
}}

function makeStorage(initial = {{}}, shouldThrow = false) {{
  const map = new Map(Object.entries(initial));
  return {{
    getItem: k => {{ if (shouldThrow) throw new Error('blocked'); return map.has(k) ? map.get(k) : null; }},
    setItem: (k, v) => {{ if (shouldThrow) throw new Error('blocked'); map.set(k, String(v)); }},
    _dump: () => Object.fromEntries(map.entries()),
  }};
}}

// 1) Head anti-FOUC script validation
for (const [saved, expected] of [
  [null, 'forest'],
  ['parchment', 'parchment'],
  ['mist', 'mist'],
  ['plum', 'plum'],
  ['crisp', 'crisp'],
  ['forest', 'forest'],
  ['neon-invalid', 'forest'],
  ['', 'forest'],
]) {{
  const docEl = {{ dataset: {{}} }};
  const storage = makeStorage(saved === null ? {{}} : {{ 'swipe-review:palette': saved }});
  vm.runInNewContext({json.dumps(head_script)}, {{
    localStorage: storage,
    document: {{ documentElement: docEl }},
    window: {{ matchMedia: () => ({{ matches: false }}) }},
  }});
  assert.strictEqual(docEl.dataset.palette, expected, 'anti-FOUC failed for ' + saved);
}}

// Head anti-FOUC tolerates throwing localStorage
{{
  const docEl = {{ dataset: {{}} }};
  vm.runInNewContext({json.dumps(head_script)}, {{
    localStorage: makeStorage({{}}, true),
    document: {{ documentElement: docEl }},
    window: {{ matchMedia: () => ({{ matches: false }}) }},
  }});
  assert.strictEqual(docEl.dataset.palette, undefined);
}}

// 2) Runtime API + popover interaction
const docListeners = {{}};
const makeBtn = (pid) => {{
  const attrs = {{}};
  const listeners = {{}};
  return {{
    dataset: {{ paletteOption: pid }},
    classList: makeClassList(),
    attrs,
    setAttribute: (k, v) => {{ attrs[k] = String(v); }},
    getAttribute: (k) => attrs[k],
    addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    trigger: (t, ev) => (listeners[t] || []).forEach(fn => fn(ev || {{ stopPropagation() {{}} }})),
  }};
}};
const optionBtns = ['forest', 'parchment', 'mist', 'plum', 'crisp'].map(makeBtn);
const popAttrs = {{}};
const pop = {{
  hidden: true,
  classList: makeClassList(),
  getBoundingClientRect: () => ({{ left: 100 }}),
}};
let focused = false;
const toggleListeners = {{}};
const toggle = {{
  attrs: {{}},
  setAttribute: (k, v) => {{ toggle.attrs[k] = String(v); }},
  getAttribute: (k) => toggle.attrs[k],
  focus: () => {{ focused = true; }},
  addEventListener: (t, fn) => {{ (toggleListeners[t] = toggleListeners[t] || []).push(fn); }},
  trigger: (t, ev) => (toggleListeners[t] || []).forEach(fn => fn(ev || {{ stopPropagation() {{}} }})),
}};
const ctrl = {{
  querySelector: sel => sel === '[data-palette-popover]' ? pop : (sel === '[data-palette-toggle]' ? toggle : null),
  querySelectorAll: sel => sel === '[data-palette-option]' ? optionBtns : [],
}};
const docEl = {{ dataset: {{}} }};
const storage = makeStorage();
const ctx = {{
  window: {{}},
  localStorage: storage,
  document: {{
    documentElement: docEl,
    querySelectorAll: sel => {{
      if (sel === '[data-palette-option]') return optionBtns;
      if (sel === '[data-palette-control]') return [ctrl];
      return [];
    }},
    addEventListener: (t, fn) => {{ (docListeners[t] = docListeners[t] || []).push(fn); }},
  }},
}};
vm.runInNewContext({json.dumps(helper_match.group(1))} + '\\n' + {json.dumps(dom_match.group(1))}, ctx);

// Check SWIPE_PALETTES contract
const palettes = JSON.parse(JSON.stringify(ctx.window.SWIPE_PALETTES));
assert.strictEqual(palettes.length, 5);
assert.deepStrictEqual(palettes.map(p => p.id), ['forest', 'parchment', 'mist', 'plum', 'crisp']);
for (const p of palettes) {{
  assert.deepStrictEqual(Object.keys(p).sort(), ['darkSwatch', 'id', 'label', 'lightSwatch']);
  assert.match(p.lightSwatch, /^#[0-9A-Fa-f]{{6}}$/);
  assert.match(p.darkSwatch, /^#[0-9A-Fa-f]{{6}}$/);
}}

// Default state
assert.strictEqual(ctx.window.getSwipePalette(), 'forest');
assert.strictEqual(docEl.dataset.palette, 'forest');
assert.strictEqual(optionBtns[0].attrs['aria-pressed'], 'true');
assert.strictEqual(optionBtns[0].classList.contains('active'), true);

// Apply valid palette
assert.strictEqual(ctx.window.applySwipePalette('mist'), 'mist');
assert.strictEqual(docEl.dataset.palette, 'mist');
assert.strictEqual(storage._dump()['swipe-review:palette'], 'mist');
assert.strictEqual(ctx.window.getSwipePalette(), 'mist');
assert.strictEqual(optionBtns[2].attrs['aria-pressed'], 'true');
assert.strictEqual(optionBtns[2].classList.contains('active'), true);
assert.strictEqual(optionBtns[0].attrs['aria-pressed'], 'false');

// Apply invalid palette -> falls back to forest
assert.strictEqual(ctx.window.applySwipePalette('invalid'), 'forest');
assert.strictEqual(docEl.dataset.palette, 'forest');
assert.strictEqual(storage._dump()['swipe-review:palette'], 'forest');

// Popover toggle open + option click closes & returns focus
focused = false;
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
assert.strictEqual(toggle.attrs['aria-expanded'], 'true');
optionBtns[3].trigger('click'); // plum
assert.strictEqual(docEl.dataset.palette, 'plum');
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');
assert.strictEqual(focused, true);

// Popover open + Escape closes & returns focus
focused = false;
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
(docListeners.keydown || []).forEach(fn => fn({{ key: 'Escape' }}));
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');
assert.strictEqual(focused, true);

// Popover open + outside click closes
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
(docListeners.click || []).forEach(fn => fn({{ target: {{ closest: () => null }} }}));
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');

// Verify getSwipePalette reads validated localStorage if dataset.palette is unset/invalid
docEl.dataset.palette = 'bogus';
storage.setItem('swipe-review:palette', 'crisp');
assert.strictEqual(ctx.window.getSwipePalette(), 'crisp');
storage.setItem('swipe-review:palette', 'also-bogus');
assert.strictEqual(ctx.window.getSwipePalette(), 'forest');

console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "palette_runtime.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"Palette runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_18_unified_settings_menu_and_preferences(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        # Topbar keeps only 目录, 展开全部, timer control, and single ⚙ 设置 button
        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="open-toc-btn"', topbar)
        self.assertIn('id="toggle-overview-btn"', topbar)
        self.assertIn('id="timer-control"', topbar)
        self.assertIn('id="settings-toggle-btn"', topbar)
        self.assertIn('id="settings-popover"', topbar)
        self.assertNotIn('id="sound-toggle-btn"', topbar)
        self.assertNotIn("data-theme-toggle", topbar)

        # Settings popover structure & controls across all 3 sections
        for marker in (
            'role="dialog" aria-label="偏好设置"',
            "max-height: min(76dvh, 560px);",
            "外观显示",
            "音效与专注提醒",
            "输入与学习辅助",
            'data-theme-option="light"',
            'data-theme-option="dark"',
            'id="settings-palette-grid"',
            'data-math-mode-option="typst"',
            'data-math-mode-option="latex"',
            'id="settings-show-timer-btn"',
            'role="switch"',
            'id="settings-timer-hint"',
            'data-cloze-default-option="hidden"',
            'data-cloze-default-option="revealed"',
            "swipe-review:show-timer",
            "swipe-review:cloze-default",
            "swipe-review:math-input-mode",
            "window.SWIPE_PALETTES",
            "window.applySwipePalette",
        ):
            self.assertIn(marker, out, f"Missing Issue #18 marker: {marker}")

        for pid in ("forest", "parchment", "mist", "plum", "crisp"):
            self.assertIn(f'data-palette-option="{pid}"', topbar)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        for sel in (
            ".settings-toggle-btn",
            ".settings-seg-btn",
            ".settings-palette-btn",
            ".settings-switch",
            ".settings-switch-thumb",
        ):
            self.assertIn(sel, rm_all, f"Missing reduced-motion reset for {sel}")

        # Node runtime behavior tests for new preference controllers + keydown guard
        if shutil.which("node"):
            fn_show = re.search(r"function normalizeShowTimerPref\(raw\) \{[\s\S]*?\n  \}", out)
            fn_cloze = re.search(r"function normalizeClozeDefault\(raw\) \{[\s\S]*?\n  \}", out)
            fn_sync_timer = re.search(r"function isTimerBusy\(\) \{[\s\S]*?\n  function syncTimerVisibilityUi\(\) \{[\s\S]*?\n  \}", out)
            fn_math = re.search(r"function syncMathModeOptionButtons\(mode\) \{[\s\S]*?\n  \}\n  function applyGlobalMathMode\(mode, persist = true\) \{[\s\S]*?\n  \}", out)
            fn_apply_cloze = re.search(r"function applyClozeDefault\(mode, persist = true\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_show)
            self.assertIsNotNone(fn_cloze)
            self.assertIsNotNone(fn_sync_timer)
            self.assertIsNotNone(fn_math)
            self.assertIsNotNone(fn_apply_cloze)

            harness = "\n".join([
                "const assert = require('assert');",
                "const SHOW_TIMER_KEY = 'swipe-review:show-timer';",
                "const CLOZE_DEFAULT_KEY = 'swipe-review:cloze-default';",
                "const storage = {};",
                "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
                "const makeBtn = (dataset = {}) => ({",
                "  dataset, attrs: {}, classes: new Set(), textContent: '',",
                "  classList: { toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); } },",
                "  setAttribute(k, v) { this.attrs[k] = String(v); },",
                "});",
                fn_show.group(0),
                fn_cloze.group(0),
                "assert.strictEqual(normalizeShowTimerPref(null), true);",
                "assert.strictEqual(normalizeShowTimerPref('true'), true);",
                "assert.strictEqual(normalizeShowTimerPref('false'), false);",
                "assert.strictEqual(normalizeShowTimerPref('off'), false);",
                "assert.strictEqual(normalizeShowTimerPref('0'), false);",
                "assert.strictEqual(normalizeClozeDefault(null), 'hidden');",
                "assert.strictEqual(normalizeClozeDefault('revealed'), 'revealed');",
                "assert.strictEqual(normalizeClozeDefault('bad'), 'hidden');",
                # Timer visibility controller
                "let showTimerPref = true;",
                "let timerState = { status: 'idle' };",
                "const timerControl = { hidden: false };",
                "let timerClosed = 0;",
                "const closeTimerPopover = () => { timerClosed += 1; };",
                "const settingsShowTimerBtn = makeBtn(); settingsShowTimerBtn.classList._s = settingsShowTimerBtn.classes;",
                "const settingsTimerHint = { hidden: true, textContent: '' };",
                fn_sync_timer.group(0),
                "showTimerPref = false; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, true);",
                "assert.strictEqual(timerClosed, 1);",
                "assert.strictEqual(settingsShowTimerBtn.attrs['aria-checked'], 'false');",
                "assert.strictEqual(settingsTimerHint.hidden, true);",
                "timerState.status = 'running'; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, false, 'busy timer stays visible even when pref is off');",
                "assert.strictEqual(settingsTimerHint.hidden, false);",
                "assert.match(settingsTimerHint.textContent, /计时中/);",
                "timerState.status = 'idle'; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, true, 'idle timer hides once reset');",
                "assert.strictEqual(settingsTimerHint.hidden, true);",
                # Global math input mode sync respects per-card override
                "let savedMath = 'typst';",
                "const setPreferredMathMode = m => { savedMath = m; };",
                "const mathModeOptionBtns = [makeBtn({ mathModeOption: 'typst' }), makeBtn({ mathModeOption: 'latex' })];",
                "mathModeOptionBtns.forEach(b => { b.classList._s = b.classes; });",
                "const applied = {};",
                "const state = { modes: { ex2: 'image' } };",
                "const exCards = [",
                "  { dataset: { exId: 'ex1' }, _applyAnswerMode: m => { applied.ex1 = m; } },",
                "  { dataset: { exId: 'ex2' }, _applyAnswerMode: m => { applied.ex2 = m; } },",
                "];",
                fn_math.group(0),
                "applyGlobalMathMode('latex', true);",
                "assert.strictEqual(savedMath, 'latex');",
                "assert.strictEqual(applied.ex1, 'latex');",
                "assert.strictEqual(applied.ex2, undefined, 'manual per-card override must not be clobbered');",
                "assert.strictEqual(mathModeOptionBtns[1].attrs['aria-pressed'], 'true');",
                "assert.strictEqual(mathModeOptionBtns[0].attrs['aria-pressed'], 'false');",
                # Default cloze mode sync + persistence
                "const chips = [{ dataset: { revealed: 'false' } }, { dataset: { revealed: 'false' } }];",
                "const toggles = [{ dataset: { revealedAll: 'false' }, textContent: '揭晓全部挖空' }];",
                "const clozeDefaultBtns = [makeBtn({ clozeDefaultOption: 'hidden' }), makeBtn({ clozeDefaultOption: 'revealed' })];",
                "clozeDefaultBtns.forEach(b => { b.classList._s = b.classes; });",
                "const document = { querySelectorAll: sel => sel === '.cloze-chip' ? chips : (sel === '.card-cloze-toggle' ? toggles : []) };",
                fn_apply_cloze.group(0),
                "applyClozeDefault('revealed', true);",
                "assert.strictEqual(storage[CLOZE_DEFAULT_KEY], 'revealed');",
                "assert.deepStrictEqual(chips.map(c => c.dataset.revealed), ['true', 'true']);",
                "assert.strictEqual(toggles[0].dataset.revealedAll, 'true');",
                "assert.strictEqual(toggles[0].textContent, '重新遮罩挖空');",
                "assert.strictEqual(clozeDefaultBtns[1].attrs['aria-pressed'], 'true');",
                "applyClozeDefault('hidden', true);",
                "assert.strictEqual(storage[CLOZE_DEFAULT_KEY], 'hidden');",
                "assert.deepStrictEqual(chips.map(c => c.dataset.revealed), ['false', 'false']);",
                "assert.strictEqual(toggles[0].textContent, '揭晓全部挖空');",
                "console.log('Issue #18 unified settings checks passed');",
            ])
            proc = run_node_script(harness, "settings_issue18_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #18 settings test failed:\n{proc.stdout}\n{proc.stderr}")

        # Verify keydown guard blocks Arrow/Space when #settings-popover or #timer-popover is open/focused
        self.assertIn("settingsPopover && (!settingsPopover.hidden || settingsPopover.contains(document.activeElement))", out)
        self.assertIn("timerPopover && (!timerPopover.hidden || timerPopover.contains(document.activeElement))", out)

    def test_issue_20_version_sync_and_update_checker(self) -> None:
        version_text = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertIsNotNone(check_update.parse_version(version_text))
        self.assertEqual(study.SKILL_VERSION, version_text)
        self.assertEqual(check_update.load_local_version(ROOT), version_text)

        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        ver_match = re.search(r'(?m)^\s*version:\s*"?([^"\s]+)"?\s*$', skill_md)
        self.assertIsNotNone(ver_match, "SKILL.md missing metadata.version")
        self.assertEqual(ver_match.group(1), version_text)

        # SemVer parsing & comparison
        self.assertTrue(check_update.is_newer_version("v1.2.0", "1.1.9"))
        self.assertTrue(check_update.is_newer_version("1.0.0", "1.0.0-alpha.1"))
        self.assertFalse(check_update.is_newer_version("1.0.0-alpha.2", "1.0.0-alpha.10"))
        self.assertFalse(check_update.is_newer_version("1.0.0+build.9", "1.0.0"))
        self.assertFalse(check_update.is_newer_version("invalid", "1.0.0"))
        self.assertIsNone(check_update.parse_version("not-a-version"))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_root = tmp_path / "skill-git"
            (fake_root / ".git").mkdir(parents=True)
            (fake_root / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            cache_file = tmp_path / "cache" / "update-check.json"

            # 1. Newer GitHub release + untrusted URL fallback + cooldown caching
            calls: list[str] = []

            def rel_fetcher(url: str, timeout: float, accept: str) -> tuple[int, str]:
                calls.append(url)
                return (
                    200,
                    json.dumps(
                        {
                            "tag_name": "v1.2.3",
                            "name": "v1.2.3",
                            "body": "# 更新内容\n- 新增关于面板\n- 优化挖空手势",
                            "html_url": "https://evil.example/fake",
                        },
                        ensure_ascii=False,
                    ),
                )

            res = check_update.check_for_updates(
                root=fake_root,
                cache_path=cache_file,
                now_ts=1000.0,
                fetcher=rel_fetcher,
            )
            self.assertEqual(res["status"], "update_available")
            self.assertEqual(res["local_version"], "1.0.0")
            self.assertEqual(res["latest_version"], "1.2.3")
            self.assertEqual(res["source"], "github_release")
            self.assertEqual(res["url"], "https://github.com/MinzeKoi/Swipe-Review/releases")
            self.assertIn("帮我更新 Swipe-Review Skill 到最新版", res["update_command"])
            self.assertIn("git pull --ff-only", res["update_command"])
            self.assertNotIn(str(tmp_path), res["update_command"])
            msg = check_update.format_result_text(res)
            self.assertIn("v1.0.0 → v1.2.3", msg)
            self.assertIn("新增关于面板", msg)
            self.assertIn("帮我更新 Swipe-Review Skill 到最新版", msg)
            self.assertIn("SWIPE_REVIEW_NO_UPDATE_CHECK=1", msg)
            self.assertEqual(len(calls), 1)

            # Second call within 24h hits cooldown without HTTP request
            res_cd = check_update.check_for_updates(
                root=fake_root,
                cache_path=cache_file,
                now_ts=1000.0 + 300.0,
                fetcher=rel_fetcher,
            )
            self.assertEqual(res_cd["status"], "cooldown")
            self.assertEqual(len(calls), 1)
            self.assertEqual(check_update.format_result_text(res_cd), "")

            # force=True bypasses cooldown
            res_force = check_update.check_for_updates(
                root=fake_root,
                cache_path=cache_file,
                now_ts=1000.0 + 300.0,
                force=True,
                fetcher=rel_fetcher,
            )
            self.assertEqual(res_force["status"], "update_available")
            self.assertEqual(len(calls), 2)

            # 2. HTTP 404 on releases falls back to raw VERSION + commit summary
            non_git_root = tmp_path / "skill-zip"
            non_git_root.mkdir()
            (non_git_root / "VERSION").write_text("1.0.0\n", encoding="utf-8")

            def raw_fallback_fetcher(url: str, timeout: float, accept: str) -> tuple[int, str]:
                if url == check_update.RELEASES_API_URL:
                    return 404, ""
                if url == check_update.RAW_VERSION_URL:
                    return 200, "1.1.0\n"
                if url == check_update.COMMITS_API_URL:
                    return 200, json.dumps({"commit": {"message": "feat: add cool card mode\n\ndetails"}})
                return 404, ""

            res_raw = check_update.check_for_updates(
                root=non_git_root,
                cache_path=tmp_path / "raw-cache.json",
                now_ts=2000.0,
                fetcher=raw_fallback_fetcher,
            )
            self.assertEqual(res_raw["status"], "update_available")
            self.assertEqual(res_raw["source"], "raw_version")
            self.assertEqual(res_raw["latest_version"], "1.1.0")
            self.assertIn("feat: add cool card mode", res_raw["summary"])
            self.assertIn("帮我更新 Swipe-Review Skill 到最新版", res_raw["update_command"])
            self.assertIn("releases", res_raw["update_command"])

            # 2b. HTTP 403 / 429 rate-limit falls back to raw VERSION without calling commits API
            for limited_code in (403, 429):
                rl_calls: list[str] = []

                def rate_limited_fetcher(
                    url: str, timeout: float, accept: str, code: int = limited_code
                ) -> tuple[int, str]:
                    rl_calls.append(url)
                    if url == check_update.RELEASES_API_URL:
                        return code, ""
                    if url == check_update.RAW_VERSION_URL:
                        return 200, "1.3.0\n"
                    raise AssertionError(f"Unexpected follow-up API call on HTTP {code}: {url}")

                res_rl = check_update.check_for_updates(
                    root=fake_root,
                    cache_path=tmp_path / f"rl-{limited_code}.json",
                    now_ts=2500.0,
                    fetcher=rate_limited_fetcher,
                )
                self.assertEqual(res_rl["status"], "update_available")
                self.assertEqual(res_rl["source"], "raw_version")
                self.assertEqual(res_rl["latest_version"], "1.3.0")
                self.assertEqual(res_rl["url"], "https://github.com/MinzeKoi/Swipe-Review/releases/latest")
                self.assertEqual(
                    rl_calls,
                    [check_update.RELEASES_API_URL, check_update.RAW_VERSION_URL],
                )

            # 3. Up-to-date stays silent in text mode
            def same_fetcher(url: str, timeout: float, accept: str) -> tuple[int, str]:
                return 200, json.dumps({"tag_name": "v1.0.0", "html_url": "https://github.com/MinzeKoi/Swipe-Review/releases/tag/v1.0.0"})

            res_same = check_update.check_for_updates(
                root=fake_root,
                cache_path=tmp_path / "same-cache.json",
                now_ts=3000.0,
                fetcher=same_fetcher,
            )
            self.assertEqual(res_same["status"], "up_to_date")
            self.assertEqual(check_update.format_result_text(res_same), "")

            # 4. Offline / error skips gracefully with shorter retry window
            err_cache = tmp_path / "err-cache.json"
            err_calls = 0

            def offline_fetcher(url: str, timeout: float, accept: str) -> tuple[int, str]:
                nonlocal err_calls
                err_calls += 1
                raise OSError("network unreachable")

            res_err = check_update.check_for_updates(
                root=fake_root,
                cache_path=err_cache,
                now_ts=5000.0,
                fetcher=offline_fetcher,
            )
            self.assertEqual(res_err["status"], "skipped")
            self.assertEqual(check_update.format_result_text(res_err), "")
            self.assertEqual(err_calls, 1)

            res_err_cd = check_update.check_for_updates(
                root=fake_root,
                cache_path=err_cache,
                now_ts=5000.0 + 600.0,
                fetcher=offline_fetcher,
            )
            self.assertEqual(res_err_cd["status"], "cooldown")
            self.assertEqual(err_calls, 1)

            res_err_retry = check_update.check_for_updates(
                root=fake_root,
                cache_path=err_cache,
                now_ts=5000.0 + 3700.0,
                fetcher=offline_fetcher,
            )
            self.assertEqual(res_err_retry["status"], "skipped")
            self.assertEqual(err_calls, 2)

            # 5. Opt-out via env var and CLI returns exit code 0 with empty stdout
            res_off = check_update.check_for_updates(
                root=fake_root,
                cache_path=tmp_path / "off-cache.json",
                opt_out=True,
                fetcher=rel_fetcher,
            )
            self.assertEqual(res_off["status"], "disabled")
            self.assertEqual(check_update.format_result_text(res_off), "")

            env = {**dict(subprocess.os.environ), "SWIPE_REVIEW_NO_UPDATE_CHECK": "1"}
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_update.py"), "--json", "--no-cache"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["status"], "disabled")

    def test_issue_21_about_panel_brand_icon_and_runtime(self) -> None:
        ver = study.SKILL_VERSION
        day_data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        pages = {
            "day-swipe": swipe.render_day_swipe_html(day_data),
            "day": study.build_html("day", study.SCHEMAS["day"]),
            "knowledge": study.build_html("knowledge", study.SCHEMAS["knowledge"]),
            "plan": study.build_html("plan", study.SCHEMAS["plan"]),
            "errors": study.build_html("errors", study.SCHEMAS["errors"]),
        }
        for kind, out in pages.items():
            check_inline_js(out)
            for marker in (
                f'<meta name="generator" content="Swipe-Review/{ver}">',
                'id="about-modal"',
                'id="about-modal-backdrop"',
                'data-about-open',
                'id="about-copy-env-btn"',
                "sr-brand-icon",
                "sr-brand-icon-badge",
                "https://github.com/MinzeKoi/Swipe-Review",
                "https://github.com/MinzeKoi/Swipe-Review/issues/new",
                "MinzeKoi",
                "yoli-mi/good-learning",
                "MIT License",
                f"v{ver}",
                "window.SWIPE_META",
                "window.openSwipeAbout",
                "window.closeSwipeAbout",
                "window.isSwipeAboutOpen",
            ):
                self.assertIn(marker, out, f"{kind} missing Issue #21 marker: {marker}")

        swipe_html = pages["day-swipe"]
        topbar = swipe_html.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        brand_span = topbar.split('<span class="topbar-brand">', 1)[1].split("</span></span>", 1)[0]
        self.assertIn("sr-brand-icon", brand_span)
        # Issue #28: About button sits in the outer topbar, outside #settings-popover
        settings_pop = topbar.split('id="settings-popover"', 1)[1].split('id="topbar-about-btn"', 1)[0]
        self.assertNotIn('id="settings-about-btn"', settings_pop)
        self.assertIn('id="topbar-about-btn"', topbar)
        self.assertIn(f"v{ver}", topbar.split('id="topbar-about-btn"', 1)[1])
        self.assertIn("isSwipeAboutOpen", swipe_html)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in swipe_html.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        for sel in (
            ".about-topbar-btn",
            ".about-toggle-btn",
            ".about-modal-backdrop",
            ".about-modal",
            ".about-modal-close",
            ".about-action-btn",
            ".about-issue-recopy-btn",
        ):
            self.assertIn(sel, rm_all, f"Missing reduced-motion reset for {sel}")

        if shutil.which("node"):
            about_fn = re.search(
                r"const aboutModal = document\.getElementById\('about-modal'\);[\s\S]*?if \(aboutRecopyIssueBtn\) \{[\s\S]*?\n      \}",
                swipe_html,
            )
            esc_snippet = re.search(
                r"document\.addEventListener\('keydown', ev => \{\s*if \(ev\.key === 'Escape' && !ev\.defaultPrevented && window\.isSwipeAboutOpen\(\)\)[\s\S]*?\n      \}\);",
                swipe_html,
            )
            self.assertIsNotNone(about_fn)
            self.assertIsNotNone(esc_snippet)
            harness = "\n".join([
                "const assert = require('assert');",
                "const listeners = {};",
                "let focused = null;",
                "let copied = null;",
                "const closeBtn = { focus() { focused = 'closeBtn'; } };",
                "const triggerBtn = { dataset: {}, focus() { focused = 'triggerBtn'; }, addEventListener() {} };",
                "const mockAboutModal = { hidden: true, querySelector: sel => sel === '[data-about-close]' ? closeBtn : null };",
                "const mockAboutBackdrop = { hidden: true, addEventListener(t, fn) { listeners.backdrop = fn; } };",
                "const mockAboutCopyBtn = { addEventListener(t, fn) { listeners.copy = fn; } };",
                "const mockAboutCopyIssueBtn = { addEventListener(t, fn) { listeners.copyIssue = fn; } };",
                "const mockAboutIssuePreview = { hidden: true, scrollIntoView() {} };",
                "const mockAboutIssueTextarea = { value: '' };",
                "const mockAboutRecopyIssueBtn = { addEventListener(t, fn) { listeners.recopyIssue = fn; } };",
                "const document = {",
                "  activeElement: triggerBtn,",
                "  documentElement: { dataset: { theme: 'dark', palette: 'mist' } },",
                "  getElementById: id => ({",
                "    'about-modal': mockAboutModal,",
                "    'about-modal-backdrop': mockAboutBackdrop,",
                "    'about-copy-env-btn': mockAboutCopyBtn,",
                "    'about-copy-issue-prompt-btn': mockAboutCopyIssueBtn,",
                "    'about-issue-preview': mockAboutIssuePreview,",
                "    'about-issue-prompt-textarea': mockAboutIssueTextarea,",
                "    'about-recopy-issue-prompt-btn': mockAboutRecopyIssueBtn,",
                "  }[id] || null),",
                "  querySelectorAll: () => [],",
                "  addEventListener(t, fn) { listeners[t] = fn; },",
                "};",
                "const window = {",
                "  SWIPE_META: { version: '1.1.0', docKind: 'day-swipe', docKindLabel: '每日卡片流课程', repoUrl: 'https://github.com/MinzeKoi/Swipe-Review' },",
                "  getSwipePalette: () => 'mist',",
                "  getSwipeCurrentCardContext: () => ({ index: 4, total: 14, kind: '例题', title: '例题 1：分界点处的双侧极限' }),",
                "  innerWidth: 1280, innerHeight: 800,",
                "};",
                "const navigator = { language: 'zh-CN', userAgent: 'TestBrowser/1.0' };",
                "const location = { protocol: 'file:', href: 'file:///home/secret-user/private/lesson.html' };",
                "const closePalettePopovers = () => {};",
                "const copyText = txt => { copied = txt; };",
                about_fn.group(0),
                esc_snippet.group(0),
                "assert.strictEqual(window.isSwipeAboutOpen(), false);",
                "window.openSwipeAbout(triggerBtn);",
                "assert.strictEqual(aboutModal.hidden, false);",
                "assert.strictEqual(aboutBackdrop.hidden, false);",
                "assert.strictEqual(focused, 'closeBtn');",
                "assert.strictEqual(window.isSwipeAboutOpen(), true);",
                "listeners.copy({ stopPropagation() {} });",
                "assert.ok(copied.includes('v1.1.0'));",
                "assert.ok(copied.includes('每日卡片流课程'));",
                "assert.ok(copied.includes('dark / mist'));",
                "assert.ok(copied.includes('file:'));",
                "assert.ok(!copied.includes('secret-user'), 'diagnostic copy must not leak local file path');",
                "assert.ok(!copied.includes('private/lesson.html'));",
                # Escape closes modal & restores focus
                "listeners.keydown({ key: 'Escape', defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } });",
                "assert.strictEqual(aboutModal.hidden, true);",
                "assert.strictEqual(aboutBackdrop.hidden, true);",
                "assert.strictEqual(focused, 'triggerBtn');",
                "console.log('Issue #21 about panel runtime checks passed');",
            ])
            proc = run_node_script(harness, "about_issue21_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #21 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_24_preferences_defaults_and_feedback_diff(self) -> None:
        # 1. Normalization & safety guards
        self.assertEqual(study._normalize_preferences(None), study.DEFAULT_PREFERENCES)
        self.assertEqual(study._normalize_preferences("bad"), study.DEFAULT_PREFERENCES)
        norm = study._normalize_preferences({
            "theme": "dark",
            "palette": "parchment",
            "sound": "off",
            "sound_volume": 240,
            "idle_remind_min": 5,
            "sound_presets": {"nav": "paper", "tap": "invalid", "idle": "radar"},
            "math_input_mode": "latex",
            "show_timer": "false",
            "cloze_default": "revealed",
            "unknown": "ignored",
        })
        self.assertEqual(norm["theme"], "dark")
        self.assertEqual(norm["palette"], "parchment")
        self.assertFalse(norm["sound"])
        self.assertEqual(norm["sound_volume"], 200)
        self.assertEqual(norm["idle_remind_min"], 5)
        self.assertEqual(norm["sound_presets"], {"nav": "paper", "success": "default", "tap": "default", "idle": "radar"})
        self.assertEqual(norm["math_input_mode"], "latex")
        self.assertFalse(norm["show_timer"])
        self.assertEqual(norm["cloze_default"], "revealed")
        self.assertNotIn("unknown", norm)

        zero_vol = study._normalize_preferences({"sound": True, "sound_volume": 0})
        self.assertEqual(zero_vol["sound_volume"], 0)
        self.assertFalse(zero_vol["sound"])

        # 2. Rendered HTML embeds SWIPE_PAGE_DEFAULTS & wires preference init + feedback diff
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out_default = swipe.render_day_swipe_html(data)
        check_inline_js(out_default)

        custom_data = dict(data)
        custom_data["preferences"] = {
            "theme": "dark",
            "palette": "mist",
            "sound": False,
            "sound_volume": 40,
            "idle_remind_min": 10,
            "sound_presets": {"nav": "marimba", "tap": "mech"},
            "math_input_mode": "latex",
            "show_timer": False,
            "cloze_default": "revealed",
        }
        out_custom = swipe.render_day_swipe_html(custom_data)
        check_inline_js(out_custom)
        self.assertIn('"palette": "mist"', out_custom)
        self.assertIn('"sound_volume": 40', out_custom)
        self.assertIn('"math_input_mode": "latex"', out_custom)
        self.assertIn("window.__SWIPE_INITIAL_THEME = initialTheme;", out_custom)
        self.assertIn("else if (saved === 'on') enabled = true;", out_custom)
        self.assertIn("window.buildSwipePreferenceDiff(curPrefs)", out_custom)
        self.assertIn("getRawVolumePct: () => Math.round(volume * 100)", out_custom)
        self.assertIn("isSoundOn: () => enabled", out_custom)

        classic_out = study.build_html("day", custom_data)
        check_inline_js(classic_out)
        self.assertIn("window.buildSwipePreferenceDiff({", classic_out)
        self.assertIn("keys: ['theme', 'palette', 'math_input_mode']", classic_out)

        # Skill instructions document the closed loop
        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        daily_md = (ROOT / "references" / "daily-study.md").read_text(encoding="utf-8")
        self.assertIn("【偏好设置变更（供下次生成默认沿用）】", skill_md)
        self.assertIn("preferences", skill_md)
        self.assertIn("【偏好设置变更（供下次生成默认沿用）】", daily_md)

        # 3. Node runtime test of the extracted buildSwipePreferenceDiff logic
        if shutil.which("node"):
            fn_norm_pal = re.search(r"function normalizeSwipePalette\(palette\) \{[\s\S]*?\n    \}", out_default)
            fn_diff = re.search(r"const SFX_CAT_LABELS = \{[\s\S]*?window\.buildSwipePreferenceDiff = function\(currentPrefs, options\) \{[\s\S]*?\n    \};", out_default)
            self.assertIsNotNone(fn_norm_pal)
            self.assertIsNotNone(fn_diff)

            harness = "\n".join([
                "const assert = require('assert');",
                f"const SWIPE_PALETTES = {json.dumps(study._palette_js_meta(), ensure_ascii=False)};",
                "const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);",
                f"const window = {{ SWIPE_PALETTES, SWIPE_PAGE_DEFAULTS: {json.dumps(study.DEFAULT_PREFERENCES, ensure_ascii=False)}, __SWIPE_INITIAL_THEME: 'light' }};",
                fn_norm_pal.group(0),
                fn_diff.group(0),
                "const basePrefs = {",
                "  theme: 'light', palette: 'forest', sound: true, sound_volume: 100,",
                "  idle_remind_min: 0, sound_presets: { nav: 'default', success: 'default', tap: 'default', idle: 'default' },",
                "  math_input_mode: 'typst', show_timer: true, cloze_default: 'hidden',",
                "};",
                # Zero diff when unchanged
                "let r = window.buildSwipePreferenceDiff(basePrefs);",
                "assert.deepStrictEqual(r.lines, []);",
                "assert.deepStrictEqual(r.sectionLines, []);",
                "assert.deepStrictEqual(r.patch, {});",
                # System dark OS with unset theme produces zero diff
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, theme: 'dark' }, { initialTheme: 'dark' });",
                "assert.deepStrictEqual(r.lines, []);",
                # Multiple changes emit Chinese summary + copy-ready JSON patch
                "const modified = {",
                "  theme: 'dark', palette: 'parchment', sound: true, sound_volume: 40,",
                "  idle_remind_min: 5, sound_presets: { nav: 'paper', success: 'default', tap: 'mech', idle: 'default' },",
                "  math_input_mode: 'latex', show_timer: false, cloze_default: 'revealed',",
                "};",
                "r = window.buildSwipePreferenceDiff(modified);",
                "assert.strictEqual(r.sectionLines[0], '【偏好设置变更（供下次生成默认沿用）】');",
                "assert.deepStrictEqual(r.patch, {",
                "  theme: 'dark', palette: 'parchment', sound_volume: 40, idle_remind_min: 5,",
                "  sound_presets: { nav: 'paper', tap: 'mech' }, math_input_mode: 'latex',",
                "  show_timer: false, cloze_default: 'revealed',",
                "});",
                "const joined = r.sectionLines.join('\\n');",
                "assert.match(joined, /明暗主题：深色/);",
                "assert.match(joined, /护眼配色：暖杏羊皮纸/);",
                "assert.match(joined, /音效音量：40%/);",
                "assert.match(joined, /久未操作提醒：5 分钟/);",
                "assert.match(joined, /翻页=纸张、按键=机械轴/);",
                "assert.match(joined, /默认公式输入：LaTeX/);",
                "assert.match(joined, /顶栏计时器：隐藏/);",
                "assert.match(joined, /默认挖空显示：默认展开/);",
                "assert.ok(r.sectionLines[r.sectionLines.length - 1].includes(JSON.stringify(r.patch)));",
                # Muting alone keeps volume out of patch
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, sound: false });",
                "assert.deepStrictEqual(r.patch, { sound: false });",
                # Volume 0% emits combined muted + volume 0 once
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, sound: false, sound_volume: 0 });",
                "assert.deepStrictEqual(r.patch, { sound: false, sound_volume: 0 });",
                "assert.strictEqual(r.lines.length, 1);",
                "assert.match(r.lines[0], /0% \\/ 静音/);",
                # Next generated HTML with matching defaults emits zero diff
                "r = window.buildSwipePreferenceDiff(modified, { baseDefaults: { ...basePrefs, ...modified } });",
                "assert.deepStrictEqual(r.sectionLines, []);",
                # Classic day subset keys filter out unsupported fields
                "r = window.buildSwipePreferenceDiff(modified, { keys: ['theme', 'palette', 'math_input_mode'] });",
                "assert.deepStrictEqual(r.patch, { theme: 'dark', palette: 'parchment', math_input_mode: 'latex' });",
                "console.log('Issue #24 preference diff checks passed');",
            ])
            proc = run_node_script(harness, "prefs_issue24_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #24 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_25_fullscreen_button_and_fallback_mode(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="fullscreen-toggle-btn"', topbar)
        self.assertIn('aria-pressed="false"', topbar)
        self.assertIn('class="fs-icon fs-icon-enter"', topbar)
        self.assertIn('class="fs-icon fs-icon-exit"', topbar)
        self.assertIn('id="fs-btn-label">全屏</span>', topbar)

        for marker in (
            'id="focus-exit-pill"',
            'id="focus-prev-btn"',
            'id="focus-next-btn"',
            'id="focus-exit-btn"',
            'id="fs-fallback-toast"',
            "html.swipe-focus-mode body:not(.overview-mode)",
            "html.swipe-focus-mode body:not(.overview-mode) .focus-exit-pill",
            ".fs-btn-label { display: none; }",
            "window.SwipeFullscreen = {",
            "focusPrevBtn.disabled = currentIdx === 0",
            "focusNextBtn.disabled = currentIdx >= total - 1",
            "(ev.key === 'f' || ev.key === 'F') && !ev.ctrlKey && !ev.metaKey && !ev.altKey",
            "isFallbackFullscreen",
        ):
            self.assertIn(marker, out, f"Missing Issue #25 marker: {marker}")

        # Landscape button must stay visible even when native Fullscreen API is unavailable
        self.assertNotIn("if (zenFsBtn && !canZenFullscreen) zenFsBtn.hidden = true;", out)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        self.assertIn(".fullscreen-toggle-btn", rm_all)

        # Node runtime checks for native fullscreen + unsupported/rejected/silent fallback paths
        if shutil.which("node"):
            ctrl = re.search(
                r"let userExitedZen = false;[\s\S]*?document\.addEventListener\('fullscreenchange'",
                out,
            )
            self.assertIsNotNone(ctrl)
            ctrl_body = ctrl.group(0).rsplit("document.addEventListener('fullscreenchange'", 1)[0]

            harness = "\n".join([
                "const assert = require('assert');",
                "function makeEl() {",
                "  const classes = new Set();",
                "  const attrs = {};",
                "  const listeners = {};",
                "  return {",
                "    textContent: '', hidden: false, attrs, classes,",
                "    classList: {",
                "      add: c => classes.add(c),",
                "      remove: c => classes.delete(c),",
                "      contains: c => classes.has(c),",
                "      toggle: (c, f) => { if (f === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (f) classes.add(c); else classes.delete(c); },",
                "    },",
                "    setAttribute: (k, v) => { attrs[k] = String(v); },",
                "    addEventListener: (k, fn) => { listeners[k] = fn; },",
                "  };",
                "}",
                "async function runScenario(opts) {",
                "  const root = makeEl();",
                "  const fsToggleBtn = makeEl();",
                "  const fsBtnLabel = makeEl();",
                "  const zenFsBtn = makeEl();",
                "  const zenToggleBtn = makeEl();",
                "  const zenPrevBtn = null, zenNextBtn = null, focusPrevBtn = null, focusNextBtn = null, focusExitBtn = null;",
                "  const fsFallbackToast = makeEl(); fsFallbackToast.hidden = true;",
                "  let closed = 0;",
                "  const closeSettingsPopover = () => { closed += 1; };",
                "  const closeTimerPopover = () => { closed += 1; };",
                "  const closeSoundPopover = () => { closed += 1; };",
                "  const isOverview = false, currentIdx = 0, total = 2;",
                "  const centerCard = () => {};",
                "  const requestAnimationFrame = fn => fn();",
                "  const landscapeMq = { matches: Boolean(opts.landscape) };",
                "  const canNativeFullscreen = Boolean(opts.canNative);",
                "  const doc = {",
                "    documentElement: root,",
                "    fullscreenElement: null,",
                "    webkitFullscreenElement: null,",
                "    exitFullscreen: async () => { doc.fullscreenElement = null; },",
                "  };",
                "  root.requestFullscreen = opts.requestFn ? () => opts.requestFn(doc) : undefined;",
                "  const document = doc;",
                "  const window = {};",
                ctrl_body,
                "  await enterFullscreen();",
                "  const afterEnter = {",
                "    native: isZenFullscreen(),",
                "    fallback: isFallbackFullscreen,",
                "    any: isAnyFullscreen(),",
                "    focusClass: root.classList.contains('swipe-focus-mode'),",
                "    zenClass: root.classList.contains('landscape-zen'),",
                "    toastHidden: fsFallbackToast.hidden,",
                "    label: fsBtnLabel.textContent,",
                "    pressed: fsToggleBtn.attrs['aria-pressed'],",
                "    zenPressed: zenFsBtn.attrs['aria-pressed'],",
                "    zenGlyph: zenFsBtn.textContent,",
                "    closed,",
                "  };",
                "  await exitFullscreen();",
                "  const afterExit = {",
                "    any: isAnyFullscreen(),",
                "    focusClass: root.classList.contains('swipe-focus-mode'),",
                "    toastHidden: fsFallbackToast.hidden,",
                "    label: fsBtnLabel.textContent,",
                "    pressed: fsToggleBtn.attrs['aria-pressed'],",
                "    zenPressed: zenFsBtn.attrs['aria-pressed'],",
                "    zenGlyph: zenFsBtn.textContent,",
                "  };",
                "  return { afterEnter, afterExit };",
                "}",
                "(async () => {",
                "  // Case 1: Unsupported native API (e.g. iOS Safari) -> fallback + toast + portrait supported",
                "  let res = await runScenario({ canNative: false, landscape: false });",
                "  assert.strictEqual(res.afterEnter.native, false);",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterEnter.pressed, 'true');",
                "  assert.strictEqual(res.afterEnter.zenPressed, 'true');",
                "  assert.strictEqual(res.afterEnter.zenGlyph, '⤢');",
                "  assert.strictEqual(res.afterEnter.closed, 3);",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.focusClass, false);",
                "  assert.strictEqual(res.afterExit.toastHidden, true);",
                "  assert.strictEqual(res.afterExit.label, '全屏');",
                "  assert.strictEqual(res.afterExit.pressed, 'false');",
                "  assert.strictEqual(res.afterExit.zenGlyph, '⛶');",
                "  // Case 2: Native API throws/rejects (sandboxed iframe) -> graceful fallback",
                "  res = await runScenario({ canNative: true, requestFn: async () => { throw new Error('NotAllowedError'); } });",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  // Case 3: Native API resolves silently without entering fullscreen -> fallback",
                "  res = await runScenario({ canNative: true, requestFn: async () => {} });",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  // Case 4: Native API succeeds -> no fallback class, no fallback toast, synced labels",
                "  res = await runScenario({ canNative: true, requestFn: async (d) => { d.fullscreenElement = d.documentElement; } });",
                "  assert.strictEqual(res.afterEnter.native, true);",
                "  assert.strictEqual(res.afterEnter.fallback, false);",
                "  assert.strictEqual(res.afterEnter.focusClass, false);",
                "  assert.strictEqual(res.afterEnter.toastHidden, true);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterEnter.pressed, 'true');",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.label, '全屏');",
                "  assert.strictEqual(res.afterExit.pressed, 'false');",
                "  // Case 5: Native API hangs indefinitely (embedded webview) -> timeout fallback + no hang",
                "  res = await runScenario({ canNative: true, requestFn: () => new Promise(() => {}) });",
                "  assert.strictEqual(res.afterEnter.native, false);",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.focusClass, false);",
                "  console.log('Issue #25 fullscreen controller checks passed');",
                "})().catch(err => { console.error(err); process.exit(1); });",
            ])
            proc = run_node_script(harness, "fullscreen_issue25_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #25 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_27_static_math_and_layout_linter(self) -> None:
        # 1. Cross-nested cloze/math (exact Issue #27 case) detected and auto-fixed
        broken = {
            "kind": "day",
            "title": "测试课程",
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1",
                    "explanation": [
                        {
                            "title": "交叉嵌套",
                            "board": [
                                {"label": "条件", "content": r"一般 ==$\vec{F}_{\text{合}} \neq \vec{0}==$ 且 $==x+1$==。"},
                                {"label": "块级", "content": r"==$$\frac{1}{2}==$$"},
                            ],
                            "dialogue": [
                                {"role": "teacher", "text": "第一句", "cta": "错放末尾"},
                            ],
                        }
                    ],
                    "quick_checks": [
                        {"id": "QC1", "title": "越界答案", "prompt": "选哪个？", "options": ["A", "B"], "answer": 5}
                    ],
                    "widgets": [
                        {
                            "title": "溢出 SVG",
                            "html": "<svg viewBox='0 0 200 100'><text x='230' y='50'>溢出</text></svg>",
                        }
                    ],
                }
            ],
        }
        issues = lint_study.lint_json_data(broken)
        rules = {i.rule for i in issues}
        self.assertIn("cloze-math-cross-nesting", rules)
        self.assertIn("dialogue-cta-alignment", rules)
        self.assertIn("quick-check-answer-range", rules)
        self.assertIn("svg-text-overflow", rules)

        # Rendered broken HTML also catches split cloze/math and leaked LaTeX
        broken_html = swipe.render_day_swipe_html(broken)
        html_issues = lint_study.lint_html(broken_html)
        html_rules = {i.rule for i in html_issues}
        self.assertTrue("html-cloze-math-split" in html_rules or "html-leaked-latex" in html_rules, html_rules)

        # Auto-fix repairs cross-nested cloze/math cleanly
        fixed, applied = lint_study.fix_json_data(broken)
        self.assertTrue(applied)
        fixed_content = fixed["units"][0]["explanation"][0]["board"][0]["content"]
        self.assertEqual(fixed_content, r"一般 ==$\vec{F}_{\text{合}} \neq \vec{0}$== 且 ==$x+1$==。")
        self.assertEqual(fixed["units"][0]["explanation"][0]["board"][1]["content"], r"$$==\frac{1}{2}==$$")
        fixed_html = swipe.render_day_swipe_html(fixed)
        self.assertEqual(
            [i for i in lint_study.lint_html(fixed_html) if i.severity == "error"],
            [],
        )

        # 2. Lost LaTeX control characters, unbalanced delimiters, and broken math syntax
        escaped_bad = {"title": "t", "body": "公式 $\x09ext{合} + \x0crac{1}{2} + \x0bec{F}$"}
        esc_issues = lint_study.lint_json_data(escaped_bad)
        self.assertIn("escaped-latex-control-char", {i.rule for i in esc_issues})
        esc_fixed, _ = lint_study.fix_json_data(escaped_bad)
        self.assertEqual(esc_fixed["body"], r"公式 $\text{合} + \frac{1}{2} + \vec{F}$")

        unbal = {"body": r"落单公式 $x + 1 与 \begin{cases} a"}
        self.assertIn("unbalanced-math-delimiter", {i.rule for i in lint_study.lint_json_data(unbal)})

        bad_math = {"body": r"错误公式 $\frac{1}{2} + \begin{cases} x$ 与 $\left(x+1$"}
        self.assertIn("math-syntax-error", {i.rule for i in lint_study.lint_json_data(bad_math)})

        # 3. HTML leaked ** bold & invalid context JSON
        leaked_html = "<html><body><p>残留 **粗体** 文字</p><script type='application/json' id='deck-context-data'>{bad</script></body></html>"
        leak_rules = {i.rule for i in lint_study.lint_html(leaked_html)}
        self.assertIn("html-leaked-markdown-bold", leak_rules)
        self.assertIn("html-context-json-invalid", leak_rules)

        # 4. Example files and all 4 SCHEMAS + rendered HTMLs pass lint with 0 errors
        for ex_name in ("day-lesson.json", "day-lesson-humanities.json"):
            ex_data = json.loads((ROOT / "examples" / ex_name).read_text(encoding="utf-8"))
            self.assertEqual(lint_study.lint_json_data(ex_data), [], f"{ex_name} JSON lint issues")
            ex_html = swipe.render_day_swipe_html(ex_data)
            self.assertEqual(lint_study.lint_html(ex_html), [], f"{ex_name} HTML lint issues")
        for kind in ("knowledge", "plan", "day", "errors"):
            s_out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertEqual(
                [i for i in lint_study.lint_html(s_out) if i.severity == "error"],
                [],
                f"Schema {kind} HTML has lint errors",
            )

        # 5. CLI rejects broken JSON and succeeds with --auto-fix
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "broken.json"
            out_file = tmp_path / "out.html"
            src.write_text(json.dumps({
                "kind": "day",
                "title": "CLI 测试",
                "units": [{"id": "U1", "title": "U1", "explanation": [{"title": "T", "board": [{"label": "L", "content": r"==$x=1==$"}]}]}],
            }, ensure_ascii=False), encoding="utf-8")
            fail_proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "render_swipe_day.py"), str(src), str(out_file)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(fail_proc.returncode, 0)
            self.assertFalse(out_file.exists())
            ok_proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "render_swipe_day.py"), str(src), str(out_file), "--auto-fix"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)
            self.assertTrue(out_file.exists())

    def test_issue_28_outer_about_and_agent_issue_prompt(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        settings_pop = topbar.split('id="settings-popover"', 1)[1].split('id="topbar-about-btn"', 1)[0]
        self.assertIn('id="topbar-about-btn"', topbar)
        self.assertNotIn('id="settings-about-btn"', settings_pop)
        self.assertIn('id="about-copy-issue-prompt-btn"', out)
        self.assertIn("复制报告 Bug 或功能建议的提示词", out)
        self.assertIn('id="about-issue-preview"', out)
        self.assertIn('id="about-issue-prompt-textarea"', out)
        self.assertIn('id="about-recopy-issue-prompt-btn"', out)
        self.assertNotIn(">提交 Issue</a>", out)
        self.assertIn("window.getSwipeCurrentCardContext", out)
        self.assertIn("window.buildSwipeIssuePrompt", out)

        if shutil.which("node"):
            about_fn = re.search(
                r"const aboutModal = document\.getElementById\('about-modal'\);[\s\S]*?if \(aboutRecopyIssueBtn\) \{[\s\S]*?\n      \}",
                out,
            )
            self.assertIsNotNone(about_fn)
            harness = "\n".join([
                "const assert = require('assert');",
                "const listeners = {};",
                "let copied = '';",
                "const mockAboutModal = { hidden: true, querySelector: () => null };",
                "const mockAboutBackdrop = { hidden: true, addEventListener() {} };",
                "const mockAboutCopyIssueBtn = { addEventListener(t, fn) { listeners.copyIssue = fn; } };",
                "const mockAboutIssuePreview = { hidden: true, scrollIntoView() {} };",
                "const mockAboutIssueTextarea = { value: '' };",
                "const mockAboutRecopyIssueBtn = { addEventListener(t, fn) { listeners.recopy = fn; } };",
                "const document = {",
                "  activeElement: null,",
                "  documentElement: { dataset: { theme: 'light', palette: 'forest' } },",
                "  getElementById: id => ({",
                "    'about-modal': mockAboutModal,",
                "    'about-modal-backdrop': mockAboutBackdrop,",
                "    'about-copy-issue-prompt-btn': mockAboutCopyIssueBtn,",
                "    'about-issue-preview': mockAboutIssuePreview,",
                "    'about-issue-prompt-textarea': mockAboutIssueTextarea,",
                "    'about-recopy-issue-prompt-btn': mockAboutRecopyIssueBtn,",
                "  }[id] || null),",
                "  querySelectorAll: () => [],",
                "  addEventListener() {},",
                "};",
                "const window = {",
                f"  SWIPE_META: {{ version: '{study.SKILL_VERSION}', docKind: 'day-swipe', docKindLabel: '每日卡片流课程', repoUrl: 'https://github.com/MinzeKoi/Swipe-Review' }},",
                "  getSwipePalette: () => 'forest',",
                "  getSwipeCurrentCardContext: () => ({ index: 7, total: 14, kind: '例题', title: '例题 1：分界点处的双侧极限' }),",
                "  innerWidth: 1440, innerHeight: 900,",
                "};",
                "const navigator = { language: 'zh-CN', userAgent: 'TestAgent/1.0' };",
                "const location = { protocol: 'file:', href: 'file:///home/secret-user/private.html' };",
                "const closePalettePopovers = () => {};",
                "const copyText = txt => { copied = txt; };",
                about_fn.group(0),
                "listeners.copyIssue({ stopPropagation() {} });",
                "assert.strictEqual(mockAboutIssuePreview.hidden, false);",
                "assert.strictEqual(mockAboutIssueTextarea.value, copied);",
                "assert.ok(copied.startsWith('【请在此处补充你的 Bug 现象或功能建议'));",
                "assert.ok(copied.includes('截图'));",
                "assert.ok(copied.includes('https://github.com/MinzeKoi/Swipe-Review'));",
                f"assert.ok(copied.includes('v{study.SKILL_VERSION}'));",
                "assert.ok(copied.includes('第 7/14 张｜例题 1：分界点处的双侧极限'));",
                "assert.ok(copied.includes('`bug`') && copied.includes('`enhancement`'));",
                "assert.ok(!copied.includes('secret-user'));",
                # User edit preserved on recopy
                "mockAboutIssueTextarea.value = '用户补充内容\\n' + copied;",
                "listeners.recopy({ stopPropagation() {} });",
                "assert.ok(copied.startsWith('用户补充内容'));",
                # Closing hides preview so next open refreshes context
                "mockAboutModal.hidden = false; window.closeSwipeAbout();",
                "assert.strictEqual(mockAboutIssuePreview.hidden, true);",
                "console.log('Issue #28 outer about & issue prompt checks passed');",
            ])
            proc = run_node_script(harness, "issue28_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #28 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_29_no_settings_badge_dot(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        self.assertNotIn("has-idle-remind", out)
        self.assertNotIn(".settings-toggle-btn.has-idle-remind::after", out)

    def test_issue_30_and_31_skill_guidelines_and_example_upgrades(self) -> None:
        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        daily_md = (ROOT / "references" / "daily-study.md").read_text(encoding="utf-8")
        export_md = (ROOT / "references" / "html-export.md").read_text(encoding="utf-8")
        # Issue #30: linked trend chart & SVG anti-overlap guidelines
        self.assertIn("实时联动趋势", skill_md)
        self.assertIn("示意图 + 实时联动趋势图", daily_md)
        self.assertIn("viewBox", daily_md)
        self.assertIn("实时联动趋势", export_md)
        # Issue #31: mandatory diagrams on graphical examples
        self.assertIn("必须绘制清晰的主题自适应内联 SVG 示意图", skill_md)
        self.assertIn("图形相关例题必须配图", daily_md)
        self.assertIn("solution_diagram", daily_md)
        self.assertIn("必须配图", export_md)

        # Example lesson upgraded: E1 has diagram + widget has synced guide lines
        ex = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        e1 = ex["units"][0]["examples"][0]
        self.assertIn("diagram", e1)
        self.assertTrue(e1["diagram"].get("default_open"))
        self.assertIn("<svg", e1["diagram"]["svg"])
        widget_html = ex["units"][0]["widgets"][0]["html"]
        self.assertIn("id='w-guide-v'", widget_html)
        self.assertIn("id='w-guide-h'", widget_html)
        self.assertIn("id='w-pt-label'", widget_html)
        self.assertEqual(lint_study.lint_json_data(ex), [])

    def test_issue_32_custom_idle_duration_and_continuous_ringing(self) -> None:
        # 1. Python _normalize_preferences supports custom duration (min/sec) & continuous ringing
        norm_min = study._normalize_preferences({"idle_remind_min": 7, "idle_remind_continuous": True})
        self.assertEqual(norm_min["idle_remind_min"], 7)
        self.assertEqual(norm_min["idle_remind_sec"], 420)
        self.assertTrue(norm_min["idle_remind_continuous"])

        norm_frac = study._normalize_preferences({"idle_remind_min": 0.5})
        self.assertEqual(norm_frac["idle_remind_sec"], 30)
        self.assertEqual(norm_frac["idle_remind_min"], 0.5)

        norm_sec = study._normalize_preferences({"idle_remind_sec": 45, "idle_remind_min": 5, "idle_remind_continuous": "on"})
        self.assertEqual(norm_sec["idle_remind_sec"], 45)
        self.assertTrue(norm_sec["idle_remind_continuous"])

        norm_low = study._normalize_preferences({"idle_remind_sec": 2})
        self.assertEqual(norm_low["idle_remind_sec"], 10)
        norm_high = study._normalize_preferences({"idle_remind_sec": 9999})
        self.assertEqual(norm_high["idle_remind_sec"], 3600)

        # 2. Node runtime checks: preference diff + continuous ringing stop-on-interaction
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)
        if shutil.which("node"):
            fn_norm_pal = re.search(r"function normalizeSwipePalette\(palette\) \{[\s\S]*?\n    \}", out)
            fn_diff = re.search(r"const SFX_CAT_LABELS = \{[\s\S]*?window\.buildSwipePreferenceDiff = function\(currentPrefs, options\) \{[\s\S]*?\n    \};", out)
            fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
            fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
            fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
            fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
            iife_idle = re.search(r"const IdleFocusReminder = \(\(\) => \{[\s\S]*?\n  \}\)\(\);", out)
            self.assertTrue(all([fn_norm_pal, fn_diff, fn_sec, fn_min, fn_fmt, fn_pause, iife_idle]))

            harness = "\n".join([
                "const assert = require('assert');",
                f"const SWIPE_PALETTES = {json.dumps(study._palette_js_meta(), ensure_ascii=False)};",
                "const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);",
                f"const window = {{ SWIPE_PALETTES, SWIPE_PAGE_DEFAULTS: {json.dumps(study.DEFAULT_PREFERENCES, ensure_ascii=False)}, __SWIPE_INITIAL_THEME: 'light' }};",
                fn_norm_pal.group(0),
                fn_diff.group(0),
                # Diff emits idle_remind_min for exact minutes, idle_remind_sec for custom seconds, and continuous flag
                "let r = window.buildSwipePreferenceDiff({ idle_remind_sec: 420, idle_remind_min: 7, idle_remind_continuous: true });",
                "assert.deepStrictEqual(r.patch, { idle_remind_min: 7, idle_remind_continuous: true });",
                "r = window.buildSwipePreferenceDiff({ idle_remind_sec: 45, idle_remind_continuous: false });",
                "assert.deepStrictEqual(r.patch, { idle_remind_sec: 45 });",
                # Continuous ringing runtime loop + stop on user interaction
                "const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';",
                "const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';",
                "const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';",
                "const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';",
                "const IDLE_MIN_SEC = 10; const IDLE_MAX_SEC = 3600; const IDLE_DEFAULT_ACTIVE_SEC = 180;",
                "const IDLE_CONTINUOUS_INTERVAL_MS = 2400; const MAX_IDLE_BEEPS = 2;",
                "let nextTimerId = 1; const scheduled = new Map();",
                "const setTimeout = (fn, ms) => { const id = nextTimerId++; scheduled.set(id, { fn, ms }); return id; };",
                "const clearTimeout = id => scheduled.delete(id);",
                "const fireNext = () => { const e = scheduled.entries().next(); if (e.done) return null; const [id, v] = e.value; scheduled.delete(id); v.fn(); return v.ms; };",
                "const storage = {};",
                "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
                "const listeners = new Map();",
                "const document = { hidden: false, addEventListener(t, fn) { if (!listeners.has(t)) listeners.set(t, []); listeners.get(t).push(fn); } };",
                "const dispatch = (t, ev = {}) => (listeners.get(t) || []).forEach(fn => fn(ev));",
                "const makeCls = () => ({ _s: new Set(), toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); }, remove(n) { this._s.delete(n); } });",
                "const idleEnableSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleCustomControls = { classList: makeCls() };",
                "const idleUnitBtns = [];",
                "const idleDurationSlider = {}; const idleDurationInput = {}; const idleDurationValue = { textContent: '' };",
                "const idleContinuousSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleReminderToast = { hidden: true, classList: makeCls(), contains: () => false };",
                "const idleReminderMsg = { textContent: '' };",
                "const idleResumeBtn = { textContent: '继续学习' };",
                "const soundToggleBtn = null; const settingsToggleBtn = null;",
                "const plays = []; let audioEnabled = true;",
                "const SwipeAudio = { isEnabled: () => audioEnabled, play: k => { if (audioEnabled) plays.push(k); } };",
                "const cards = [{ dataset: { cardId: 'c1', cardKind: 'concept' } }];",
                "let currentIdx = 0; let isOverview = false; const timerState = { status: 'idle' }; const state = { quizAnswers: {} };",
                "let onSoundButtonSync = null; let onTimerRunningChangeForIdle = null; let onIdleContextChange = null; let onIdleUserAction = null; let lastTimerRunningForIdle = false;",
                fn_sec.group(0),
                fn_min.group(0),
                fn_fmt.group(0),
                fn_pause.group(0),
                iife_idle.group(0),
                "IdleFocusReminder.setSeconds(45, false);",
                "IdleFocusReminder.setContinuous(true, false);",
                "assert.strictEqual(storage[IDLE_REMIND_SEC_KEY], '45');",
                "assert.strictEqual(storage[IDLE_REMIND_CONTINUOUS_KEY], 'true');",
                "assert.strictEqual(scheduled.size, 1);",
                "assert.strictEqual(scheduled.values().next().value.ms, 45000);",
                # Trigger continuous ringing: loops every 2400ms beyond MAX_IDLE_BEEPS=2
                "fireNext();",
                "assert.strictEqual(IdleFocusReminder.isRinging(), true);",
                "assert.strictEqual(idleResumeBtn.textContent, '继续学习 / 停止响铃');",
                "assert.strictEqual(idleReminderToast.classList._s.has('is-ringing'), true);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(plays.length, 4);",
                # Respects global mute
                "audioEnabled = false; fireNext(); assert.strictEqual(plays.length, 4); audioEnabled = true;",
                # Card switch / user action immediately stops ringing and restarts timer
                "onIdleUserAction();",
                "assert.strictEqual(IdleFocusReminder.isRinging(), false);",
                "assert.strictEqual(idleReminderToast.hidden, true);",
                "assert.strictEqual(idleResumeBtn.textContent, '继续学习');",
                "assert.strictEqual(scheduled.size, 1);",
                "assert.strictEqual(scheduled.values().next().value.ms, 45000);",
                # Re-trigger and verify visibilitychange(hidden) stops ringing
                "fireNext(); assert.strictEqual(IdleFocusReminder.isRinging(), true);",
                "document.hidden = true; dispatch('visibilitychange');",
                "assert.strictEqual(IdleFocusReminder.isRinging(), false);",
                "assert.strictEqual(scheduled.size, 0);",
                "console.log('Issue #32 custom duration & continuous ringing checks passed');",
            ])
            proc = run_node_script(harness, "issue32_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #32 runtime test failed:\n{proc.stdout}\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
