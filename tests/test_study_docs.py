"""Unit tests for non-swipe study documents: knowledge, plan, errors, classic day, formula preview, and palette contrast."""

from __future__ import annotations

import json
import re
import shutil
import unittest

from _helpers import (  # noqa: E402
    ROOT,
    check_inline_js,
    contrast_ratio,
    extract_inline_scripts,
    load_example,
    run_node_script,
)
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402


class TestStudyDocuments(unittest.TestCase):
    def test_classic_day_renders_v1_v3_explanation_pitfalls_dialogue_qc_and_steps(self) -> None:
        # 1. STEM example (v3 structured explanation, pitfalls, quick_checks, examples with board/talk)
        stem = load_example("day-lesson.json")
        out_stem = study.build_html("day", stem)
        check_inline_js(out_stem)

        # Must NEVER dump Python dict reprs for structured explanation / pitfalls
        self.assertNotIn("{'title':", out_stem)
        self.assertNotIn("{'trap':", out_stem)
        self.assertIn('class="classic-concept"', out_stem)
        self.assertIn('class="classic-board"', out_stem)
        self.assertIn('class="classic-dialogue"', out_stem)
        self.assertIn('class="classic-qc"', out_stem)
        self.assertIn("classic-intro-dialogue", out_stem)

        # 2. Mixed v1 (body/plain/analogy/takeaway) + v3 (board/dialogue) + multiline pitfalls + multi/fill quick_checks + board/talk steps
        lesson = {
            "kind": "day",
            "doc_id": "classic-v3-compat",
            "title": "传统纵排全兼容测试",
            "intro_dialogue": [
                {"role": "teacher", "emoji": "👋", "text": "欢迎来到传统纵排模式！"},
                {"role": "tip", "text": "按单元顺序往下读即可。"},
            ],
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1：兼容验证",
                    "explanation": [
                        {
                            "title": "v1 对象讲解",
                            "body": "核心表达式：$f(x) = x^2$。",
                            "plain": "平方函数图像是开口向上的抛物线。",
                            "analogy": "像一只碗。",
                            "takeaway": "顶点在原点。",
                        },
                        {
                            "title": "v3 双栏讲解",
                            "board": [{"label": "结论", "content": "$$a^2 + b^2 = c^2$$", "accent": True}],
                            "dialogue": [{"role": "teacher", "text": "勾股定理要记牢。", "plain": "直角边平方和等于斜边平方。"}],
                        },
                    ],
                    "pitfalls": [
                        {
                            "title": "多行避坑",
                            "trap": "- 错误 1：直接代入\n- 错误 2：漏写条件",
                            "fix": "1. 先查定义域\n2. 再拆左右极限",
                            "plain": "多行避坑应保留列表结构。",
                        },
                        "第一行说明\n\n- 纯字符串多行避坑项 A\n- 纯字符串多行避坑项 B",
                    ],
                    "quick_checks": [
                        {"id": "Q1", "title": "单选", "prompt": "1+1=?", "options": ["1", "2"], "answer": "B", "explanation": "等于2"},
                        {"id": "Q2", "title": "多选", "type": "multi", "prompt": "偶数有？", "options": ["2", "3", "4"], "answer": [0, 2], "explanation": "2和4"},
                        {"id": "Q3", "title": "填空", "type": "fill", "prompt": "2+2=?", "answer": ["4", "4.0"], "explanation": "等于4"},
                    ],
                    "examples": [
                        {
                            "id": "E1",
                            "title": "例题 board/talk",
                            "prompt": "求极限",
                            "steps": [
                                {"board": "$$\\lim_{x\\to 0} x = 0$$", "talk": "直接观察趋势即可。", "reason": "多项式连续"},
                            ],
                        }
                    ],
                }
            ],
        }
        out = study.build_html("day", lesson)
        check_inline_js(out)
        self.assertNotIn("{'title':", out)
        self.assertIn("课前导语", out)
        self.assertIn("欢迎来到传统纵排模式！", out)
        self.assertIn("v1 对象讲解", out)
        self.assertIn("v3 双栏讲解", out)
        self.assertIn("像一只碗。", out)
        self.assertIn("顶点在原点。", out)
        self.assertIn("大白话补充", out)
        # Multiline pitfalls preserve nested <ul>/<ol>
        self.assertIn("<li>错误 1：直接代入</li>", out)
        self.assertIn("<li>纯字符串多行避坑项 A</li>", out)
        # Quick checks single, multi, fill
        self.assertIn('data-qc-mode="single" data-qc-answer="1"', out)
        self.assertIn('data-qc-mode="multi" data-qc-answer="[0, 2]"', out)
        self.assertIn('data-qc-mode="fill"', out)
        # Example steps render board + talk + reason
        self.assertIn('class="step-action"', out)
        self.assertIn('class="step-talk"', out)
        self.assertIn('class="step-reason"', out)

    def test_cross_document_nav_bar_and_knowledge_deep_links(self) -> None:
        links = {
            "knowledge": "./knowledge.html",
            "plan": "./plan.html",
            "day": "./day.html",
            "errors": "./errors.html",
            "prev_day": "./day-00.html",
            "next_day": "./day-02.html",
        }
        for kind in ("knowledge", "plan", "day", "errors"):
            data = dict(study.SCHEMAS[kind], links=links)
            out = study.build_html(kind, data)
            self.assertIn('<nav class="doc-nav" aria-label="学习文档导航">', out, f"{kind} missing doc-nav")
            self.assertIn('aria-current="page"', out)
            self.assertIn('href="./day-00.html"', out)
            self.assertIn('href="./day-02.html"', out)
            check_inline_js(out)

        # Swipe day also embeds doc-nav in intro board & TOC drawer + clickable K01 chip
        day_swipe_data = {
            **load_example("day-lesson.json"),
            "links": links,
            "knowledge_ids": ["K01"],
        }
        swipe_out = swipe.render_day_swipe_html(day_swipe_data)
        self.assertIn("swipe-intro-doc-nav", swipe_out)
        self.assertIn("toc-doc-nav", swipe_out)
        self.assertIn('href="./knowledge.html#kp-K01"', swipe_out)
        check_inline_js(swipe_out)

        # Plan and Errors render clickable #kp-K01 links when links.knowledge is set
        plan_out = study.build_html("plan", load_example("plan.json"))
        self.assertIn('href="./knowledge.html#kp-K01"', plan_out)
        err_out = study.build_html("errors", load_example("errors.json"))
        self.assertIn('href="./knowledge.html#kp-K01"', err_out)

        # Knowledge page hash jump auto-clears active filters if target card is hidden
        kp_out = study.build_html("knowledge", load_example("knowledge.json"))
        self.assertIn("function handleHashJump()", kp_out)
        self.assertIn("if (target.hidden) {\n      resetAllFilters();\n    }", kp_out)
        self.assertIn("window.addEventListener('hashchange', handleHashJump);", kp_out)
        check_inline_js(kp_out)

    def test_knowledge_semantic_status_grouping_search_and_undo_toast(self) -> None:
        kp_data = {
            "kind": "knowledge",
            "title": "语义与分组测试",
            "map": {
                "modules": [
                    {"id": "M2", "name": "第二模块（应排首位）", "items": ["K01"]},
                    {"id": "M1", "name": "第一模块（应排次位）", "items": ["K02"]},
                ]
            },
            "items": [
                {
                    "id": "K01",
                    "module": "第二模块（应排首位）",
                    "title": "**核心** ==定义==",
                    "priority": "高",
                    "status": "范围待核",
                    "concept": "使用 `code` 说明",
                },
                {
                    "id": "K02",
                    "module": "第一模块（应排次位）",
                    "title": "基础项",
                    "priority": "中",
                    "status": "未掌握",
                },
                {
                    "id": "K03",
                    "module": "",
                    "title": "缺省分组项",
                    "priority": "低",
                },
            ],
        }
        out = study.build_html("knowledge", kp_data)
        check_inline_js(out)

        # Semantic CSS: [data-status="未掌握"].active uses var(--warn) (NOT green var(--accent))
        unmastered_rule = out.split('.state-btn[data-status="未掌握"].active,', 1)[1].split("}", 1)[0]
        self.assertIn("background: var(--warn);", unmastered_rule)
        self.assertNotIn("var(--accent)", unmastered_rule)

        # "范围待核" button, select option, and distinct CSS rule present
        self.assertIn('data-status="范围待核"', out)
        self.assertIn('<option value="范围待核">范围待核</option>', out)
        self.assertIn('.state-btn[data-status="范围待核"].active', out)

        # Group order preserves map.modules declaration order (NOT sorted alphabetically) + empty -> "未分组"
        self.assertLess(
            out.index('data-mod="第二模块（应排首位）"'),
            out.index('data-mod="第一模块（应排次位）"'),
        )
        self.assertIn('data-mod="未分组"', out)
        self.assertIn('data-module="未分组"', out)

        # Clean data-search strips ==, **, `
        search_m = re.search(r'id="kp-K01"[^>]*data-search="([^"]+)"', out)
        self.assertIsNotNone(search_m)
        self.assertNotIn("==", search_m.group(1))
        self.assertNotIn("**", search_m.group(1))
        self.assertNotIn("`", search_m.group(1))

        # Match count, empty state, reset button, and undo toast wiring
        for marker in (
            'id="kp-match-count"',
            'id="kp-empty"',
            'id="kp-reset-filters"',
            "window.showSwipeToast(",
            "undoLabel: '撤销'",
            "is-leaving-filter",
        ):
            self.assertIn(marker, out)

    def test_plan_search_day_href_and_mini_timer(self) -> None:
        plan_data = load_example("plan.json")
        out = study.build_html("plan", plan_data)
        check_inline_js(out)

        for marker in (
            'id="plan-search"',
            'class="day-title-link" href="./stem.html"',
            'class="day-open-link" href="./stem.html"',
            'data-mini-timer',
            'data-mt-mode="stopwatch"',
            'data-mt-mode="countdown"',
            'id="plan-match-count"',
            'id="plan-empty"',
            'id="plan-reset-filters"',
        ):
            self.assertIn(marker, out, f"Plan missing marker: {marker}")

        # Also accepts legacy `lesson_href` alias
        alt_plan = {
            "kind": "plan",
            "title": "别名链接",
            "days": [{"id": "D1", "title": "第1天", "lesson_href": "./d1.html", "tasks": ["刷卡"]}],
        }
        out_alt = study.build_html("plan", alt_plan)
        self.assertIn('href="./d1.html"', out_alt)

    def test_errors_h1_redo_passthrough_mastery_summary_and_add_today(self) -> None:
        err_data = {
            "kind": "errors",
            "title": "高数错题本测试",
            "subject": "高等数学",
            "widgets": [{"title": "错因分布图", "html": "<div>widget</div>"}],
            "items": [
                {
                    "id": "ERR-01",
                    "title": "分界点极限误代",
                    "error_type": "概念混淆",
                    "mastery": "需强化",
                    "prompt": "原题内容",
                    "user_attempt": "误代",
                    "wrong_step": "错步",
                    "cause": "错因",
                    "correction": "订正",
                    "redo_dates": ["2026-06-08"],
                    "redo": {
                        "id": "ERR-01-REDO",
                        "source": "2025 模拟变式",
                        "prompt": "变式题干",
                        "comparison": "改了分段点系数",
                        "diagram": {"title": "变式题图", "svg": "<svg viewBox='0 0 100 50'><circle cx='50' cy='25' r='8'/></svg>"},
                        "solution": "变式解析",
                        "solution_diagram": {"title": "变式解答图", "svg": "<svg viewBox='0 0 100 50'><rect x='10' y='10' width='80' height='30'/></svg>"},
                    },
                }
            ],
        }
        out = study.build_html("errors", err_data)
        check_inline_js(out)

        # Page uses semantic <h1>, subject pill, top-level widgets, and mastery summary bar
        self.assertIn("<h1>高数错题本测试</h1>", out)
        self.assertIn('<span class="pill">高等数学</span>', out)
        self.assertIn("错因分布图", out)
        for marker in (
            'id="err-mastery-summary"',
            'id="err-sum-mastered"',
            'id="err-sum-review"',
            'id="err-sum-unmastered"',
            'data-default-mastery="巩固中"',  # "需强化" normalized cleanly
            'data-add-redo-today',
            "+ 记录今日复做",
            "data-mini-timer",
            'id="err-match-count"',
            'id="err-empty"',
            'id="err-reset-filters"',
            # Full redo passthrough
            "2025 模拟变式",
            "改了分段点系数",
            "变式题图",
            "变式解答图",
        ):
            self.assertIn(marker, out, f"Errors missing marker: {marker}")

    def test_dark_mode_widget_svg_transparent_default_and_legacy_opt_in(self) -> None:
        css = study.CSS
        default_rule = css.split(':root[data-theme="dark"] .custom-widget svg {', 1)[1].split("}", 1)[0]
        self.assertIn("background: transparent;", default_rule)
        self.assertNotIn("#F7F6F2", default_rule)

        legacy_rule = css.split(':root[data-theme="dark"] .custom-widget svg[data-legacy-light="true"] {', 1)[1].split("}", 1)[0]
        self.assertIn("background: #F7F6F2;", legacy_rule)

    def test_preference_diff_empty_draft_syntax_note_and_dynamic_about_copy(self) -> None:
        # 1. buildSwipePreferenceDiff wired in knowledge, plan, and errors
        for kind in ("knowledge", "plan", "errors"):
            out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertIn("window.buildSwipePreferenceDiff(", out, f"{kind} missing preference diff wiring")

        # 2. Dynamic About modal descriptions differ per doc_kind
        about_descs: dict[str, str] = {}
        pages = {
            "knowledge": study.build_html("knowledge", study.SCHEMAS["knowledge"]),
            "plan": study.build_html("plan", study.SCHEMAS["plan"]),
            "day": study.build_html("day", study.SCHEMAS["day"]),
            "errors": study.build_html("errors", study.SCHEMAS["errors"]),
            "day-swipe": swipe.render_day_swipe_html(load_example("day-lesson.json")),
        }
        for kind, html_text in pages.items():
            m = re.search(r'<p class="about-modal-desc">([^<]+)</p>', html_text)
            self.assertIsNotNone(m, f"{kind} missing about-modal-desc")
            about_descs[kind] = m.group(1)
        self.assertEqual(len(set(about_descs.values())), 5, f"Expected distinct About copy per doc_kind: {about_descs}")

        # 3. Node runtime test: buildExerciseFeedbackLines omits false Typst label when drafts are empty
        if shutil.which("node"):
            formula_js = (ROOT / "scripts" / "assets" / "study_formula.js").read_text(encoding="utf-8")
            harness = f"""
const assert = require('assert');
const document = {{ title: '测试课程' }};
const window = {{}};
function escapeHtml(s) {{ return String(s); }}
function getPreferredMathMode() {{ return 'typst'; }}
{formula_js}

const cards = [{{ dataset: {{ exId: 'Q1' }} }}, {{ dataset: {{ exId: 'Q2' }} }}];

// Empty drafts -> NO false "(公式采用 Typst 语法)" label
const emptyLines = buildExerciseFeedbackLines(cards, {{ evals: {{ Q1: '独立做对' }}, drafts: {{}}, modes: {{}} }}, 'typst');
assert.ok(!emptyLines[0].includes('Typst'), 'Empty drafts must not emit false Typst syntax note: ' + emptyLines[0]);
assert.ok(!emptyLines[0].includes('LaTeX'));

// Image-only mode with empty text draft -> also NO Typst label
const imgLines = buildExerciseFeedbackLines(cards, {{ evals: {{}}, drafts: {{}}, modes: {{ Q1: 'image' }} }}, 'typst');
assert.ok(!imgLines[0].includes('Typst'), 'Image-only must not emit false Typst syntax note');

// Actual Typst draft -> emits Typst label
const typstLines = buildExerciseFeedbackLines(cards, {{ evals: {{}}, drafts: {{ Q1: '$x^2$' }}, modes: {{ Q1: 'typst' }} }}, 'typst');
assert.ok(typstLines[0].includes('（公式采用 Typst 语法）'));

// Mixed Typst + LaTeX drafts -> emits mixed note
const mixedLines = buildExerciseFeedbackLines(cards, {{ evals: {{}}, drafts: {{ Q1: '$x$', Q2: '$y$' }}, modes: {{ Q1: 'typst', Q2: 'latex' }} }}, 'typst');
assert.ok(mixedLines[0].includes('（公式含 Typst 与 LaTeX，详见各题标注）'));
console.log('OK');
"""
            proc = run_node_script(harness, "empty_draft_syntax_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Empty draft syntax test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_formula_preview_typst_multiline_currency_latex_env_and_symbol_bar(self) -> None:
        day_out = study.build_html("day", load_example("day-lesson.json"))
        self.assertIn("math-toolbar-toggle", day_out)
        self.assertIn("QUICK_MATH_SYMBOLS", day_out)
        self.assertIn("insertMathSnippet", day_out)
        check_inline_js(day_out)

        if not shutil.which("node"):
            return

        formula_js = (ROOT / "scripts" / "assets" / "study_formula.js").read_text(encoding="utf-8")
        harness = f"""
const assert = require('assert');
function escapeHtml(s) {{
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}}
function getPreferredMathMode() {{ return 'typst'; }}
const window = {{
  katex: {{
    renderToString: (tex, opts) => `<KATEX:${{opts.displayMode ? 'D' : 'I'}}>${{tex}}</KATEX>`,
  }},
  typst2tex: code => `T2L(${{code}})`,
}};
{formula_js}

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

// 1. Multiline Typst block `$ \\n a + b \\n $` renders in display mode
const m1 = makeMockTa('解：\\n$\\n  frac(1, 2) + x\\n$', 'typst');
renderFormulaPreview(m1.ta);
assert.strictEqual(m1.preview.hidden, false);
assert.ok(m1.body.innerHTML.includes('<KATEX:D>T2L(frac(1, 2) + x)</KATEX>'), m1.body.innerHTML);

// 2. Lone currency `$5` or escaped `\\$5` keeps preview hidden (both Typst & LaTeX)
for (const mode of ['typst', 'latex']) {{
  const c1 = makeMockTa('这本书价格是 $5，运费 $12.5。', mode);
  renderFormulaPreview(c1.ta);
  assert.strictEqual(c1.preview.hidden, true, `Lone currency should stay hidden in ${{mode}}`);
  const c2 = makeMockTa('转义金额 \\\\$5 也不触发预览', mode);
  renderFormulaPreview(c2.ta);
  assert.strictEqual(c2.preview.hidden, true, `Escaped dollar should stay hidden in ${{mode}}`);
}}

// 3. LaTeX \\begin{{cases}}...\\end{{cases}} does NOT swallow surrounding Chinese prose into KaTeX
const l1 = makeMockTa('分类讨论如下：\\n\\\\begin{{cases}} x+1, & x>0 \\\\\\\\ 0, & x\\\\le 0 \\\\end{{cases}}\\n由此可得右极限为 1。', 'latex');
renderFormulaPreview(l1.ta);
assert.strictEqual(l1.preview.hidden, false);
assert.ok(l1.body.innerHTML.includes('<div>分类讨论如下：</div>'), l1.body.innerHTML);
assert.ok(l1.body.innerHTML.includes('<KATEX:D>\\\\begin{{cases}} x+1, & x>0 \\\\\\\\ 0, & x\\\\le 0 \\\\end{{cases}}</KATEX>'), l1.body.innerHTML);
assert.ok(l1.body.innerHTML.includes('<div>由此可得右极限为 1。</div>'), l1.body.innerHTML);
assert.ok(!l1.body.innerHTML.includes('<KATEX:D>分类讨论'), 'Chinese prose must not enter KaTeX');

// 4. insertMathSnippet places cursor at `|` placeholder and wraps selection
let selRange = null;
const mockInput = {{
  value: 'abcde',
  selectionStart: 1,
  selectionEnd: 3,
  focus() {{}},
  setSelectionRange(a, b) {{ selRange = [a, b]; }},
}};
insertMathSnippet(mockInput, '\\\\frac{{|}}{{2}}');
assert.strictEqual(mockInput.value, 'a\\\\frac{{bc}}{{2}}de');
assert.deepStrictEqual(selRange, [9, 9]);
console.log('OK');
"""
        proc = run_node_script(harness, "formula_v12_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"Formula v1.2 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_knowledge_and_plan_omit_tex2typst_and_study_formula(self) -> None:
        for kind in ("knowledge", "plan"):
            out = study.build_html(kind, load_example(f"{kind}.json"))
            head_html = out.split("</head>", 1)[0]
            self.assertNotIn("tex2typst.min.js", out, f"{kind} should not load tex2typst CDN")
            self.assertNotIn("data-tex2typst-js", head_html, f"{kind} <head> should omit tex2typst script tag")
            self.assertNotIn("renderFormulaPreview", out, f"{kind} should not inline study_formula.js")
            self.assertNotIn("QUICK_MATH_SYMBOLS", out, f"{kind} should not inline symbol bar JS")
            check_inline_js(out)

        for kind in ("day", "errors"):
            out = study.build_html(kind, study.SCHEMAS[kind])
            head_html = out.split("</head>", 1)[0]
            self.assertIn("tex2typst.min.js", head_html, f"{kind} should load tex2typst CDN")
            self.assertIn("data-tex2typst-js", head_html, f"{kind} should tag tex2typst script")
            self.assertIn("renderFormulaPreview", out, f"{kind} should inline study_formula.js")
            check_inline_js(out)

    def test_wcag_aa_contrast_across_all_five_palettes_light_and_dark(self) -> None:
        self.assertEqual(study.PALETTE_IDS, ["forest", "parchment", "mist", "plum", "crisp"])
        for pal in study.PALETTES:
            pid = pal["id"]
            for mode in ("light", "dark"):
                tok = pal[mode]
                pairs = [
                    ("text/bg", tok["text"], tok["bg"]),
                    ("text/surface", tok["text"], tok["surface"]),
                    ("muted/surface", tok["muted"], tok["surface"]),
                    ("accent/surface", tok["accent"], tok["surface"]),
                    ("on-accent/accent", tok["on-accent"], tok["accent"]),
                    ("on-warn/warn", tok["on-warn"], tok["warn"]),
                    ("on-amber/amber", tok["on-amber"], tok["amber"]),
                    ("info/surface", tok["info"], tok["surface"]),
                    ("on-info/info", tok["on-info"], tok["info"]),
                ]
                for label, fg_key, bg_key in (
                    ("muted/surface-soft", "muted", "surface-soft"),
                    ("warn/warn-soft", "warn", "warn-soft"),
                    ("amber/amber-soft", "amber", "amber-soft"),
                    ("info/info-soft", "info", "info-soft"),
                ):
                    fg, bg = tok.get(fg_key, ""), tok.get(bg_key, "")
                    if fg.startswith("#") and len(fg) == 7 and bg.startswith("#") and len(bg) == 7:
                        pairs.append((label, fg, bg))
                for label, fg, bg in pairs:
                    ratio = contrast_ratio(fg, bg)
                    self.assertGreaterEqual(
                        ratio,
                        4.5,
                        f"WCAG AA contrast failure on {pid}/{mode} {label} ({fg} on {bg}): {ratio:.2f}:1 < 4.5:1",
                    )
                if pid == "mist":
                    self.assertNotEqual(
                        tok["info"].lower(),
                        tok["accent"].lower(),
                        f"mist/{mode} info token should stay distinct from blue accent",
                    )

    def test_impeccable_ui_polish_helpers_and_guards(self) -> None:
        from _shared.palettes import render_theme_toggle_button, render_ui_icon

        icon = render_ui_icon("palette", 16)
        self.assertIn('<svg class="ui-icon ui-icon-palette"', icon)
        self.assertIn('stroke="currentColor"', icon)
        self.assertIn('aria-hidden="true"', icon)

        toggle = render_theme_toggle_button()
        self.assertIn("theme-icon-moon", toggle)
        self.assertIn("theme-icon-sun", toggle)
        self.assertIn("data-theme-toggle", toggle)

        base_css = (ROOT / "scripts" / "assets" / "study_base.css").read_text(encoding="utf-8")
        swipe_css = (ROOT / "scripts" / "assets" / "swipe_day.css").read_text(encoding="utf-8")
        for name, css in (("study_base.css", base_css), ("swipe_day.css", swipe_css)):
            self.assertNotIn("border-left: 4px", css, f"{name} should not use side-tab 4px left bars")
            self.assertNotIn("border-left: 3px", css, f"{name} should not use side-tab 3px left bars")
        self.assertIn(".sc-mini-btn.sc-mini-btn-danger:hover", swipe_css)
        self.assertIn("border-color: var(--warn);", swipe_css)
        homepage = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("hero-eyebrow", homepage)

    def test_completion_criteria_list_renders_html_not_python_repr(self) -> None:
        import render_swipe_day as swipe

        lesson = {
            "kind": "day",
            "doc_id": "criteria-list-test",
            "title": "完成标准列表兼容测试",
            "completion_criteria": ["独立完成 2 道基础题", "复述核心公式的适用条件"],
            "units": [{"id": "U1", "title": "单元一", "explanation": ["示例正文"]}],
        }
        classic_html = study.build_html("day", lesson)
        swipe_html = swipe.render_day_swipe_html(lesson)
        for label, out in (("classic", classic_html), ("swipe", swipe_html)):
            self.assertNotIn("['独立完成", out, f"{label} leaked raw Python list repr")
            self.assertIn('<ul class="criteria-list">', out, f"{label} missing criteria-list")
            self.assertIn("<li>独立完成 2 道基础题</li>", out, f"{label} missing first item")
            self.assertIn("<li>复述核心公式的适用条件</li>", out, f"{label} missing second item")


if __name__ == "__main__":
    unittest.main()
