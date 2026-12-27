"""Unit tests for scripts/lint_study.py and scripts/_shared/cli.py render pipeline."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import ROOT, SCRIPTS_DIR  # noqa: E402
from _shared.cli import run_render_pipeline  # noqa: E402
import lint_study  # noqa: E402
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402


class TestLintStudy(unittest.TestCase):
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

    # ── v1.2 new tests (#39, #40, #41) ────────────────────────────────────────

    def test_schema_validation_all_five_kinds_root_type_and_duplicate_ids(self) -> None:
        # Non-dict root JSON
        for bad_root in ([], "hello", 42, None):
            issues = lint_study.lint_json_data(bad_root, check_katex=False)
            self.assertEqual([i.rule for i in issues], ["schema-root-type"])
            self.assertEqual(issues[0].severity, "error")

        # Missing required fields across all 5 document kinds
        missing_cases = [
            ({"kind": "day"}, None, {"schema-missing-field"}),
            ({"kind": "knowledge"}, None, {"schema-missing-field"}),
            ({"kind": "plan"}, None, {"schema-missing-field"}),
            ({"kind": "errors"}, None, {"schema-missing-field"}),
            ({"title": "导图"}, "summary-map", {"schema-missing-field"}),
        ]
        for payload, explicit_kind, expected in missing_cases:
            with self.subTest(payload=payload, kind=explicit_kind):
                rules = {i.rule for i in lint_study.lint_json_data(payload, kind=explicit_kind, check_katex=False)}
                self.assertTrue(expected.issubset(rules), f"Expected {expected} in {rules}")

        # Duplicate IDs in day, knowledge, plan, and errors
        dup_day = {
            "kind": "day",
            "title": "重名测试",
            "units": [
                {"id": "U1", "title": "A", "quick_checks": [{"id": "Q1", "options": ["a", "b"], "answer": 0}, {"id": "Q1", "options": ["a", "b"], "answer": 1}]},
                {"id": "U1", "title": "B", "exercises": [{"id": "E1", "prompt": "p"}, {"id": "E1", "prompt": "q"}]},
            ],
        }
        dup_day_issues = [i for i in lint_study.lint_json_data(dup_day, check_katex=False) if i.rule == "schema-duplicate-id"]
        self.assertEqual(len(dup_day_issues), 3)

        dup_kp = {
            "kind": "knowledge",
            "title": "重名知识",
            "items": [{"id": "K01", "title": "一"}, {"id": "K01", "title": "二"}],
        }
        self.assertIn("schema-duplicate-id", {i.rule for i in lint_study.lint_json_data(dup_kp, check_katex=False)})

        dup_plan = {
            "kind": "plan",
            "title": "重名计划",
            "phases": [{"id": "P1", "name": "一"}, {"id": "P1", "name": "二"}],
            "days": [{"id": "D1", "phase": "P1", "title": "d1"}, {"id": "D1", "phase": "P1", "title": "d2"}],
        }
        dup_plan_issues = [i for i in lint_study.lint_json_data(dup_plan, check_katex=False) if i.rule == "schema-duplicate-id"]
        self.assertEqual(len(dup_plan_issues), 2)

        dup_err = {
            "kind": "errors",
            "title": "重名错题",
            "items": [{"id": "ERR-1", "title": "1"}, {"id": "ERR-1", "title": "2"}],
        }
        self.assertIn("schema-duplicate-id", {i.rule for i in lint_study.lint_json_data(dup_err, check_katex=False)})

        # Summary-map branch count warning, invalid side error, error_count mismatch warning
        bad_map = {
            "title": "坏导图",
            "core_title": "核心",
            "error_count": 3,
            "branches": [
                {"side": "left", "title": "B1"},
                {"side": "middle", "title": "B2"},
            ],
        }
        map_rules = {i.rule for i in lint_study.lint_json_data(bad_map, kind="summary-map", check_katex=False)}
        self.assertIn("summary-map-branch-count", map_rules)
        self.assertIn("summary-map-branch-side", map_rules)
        self.assertIn("summary-map-error-count", map_rules)

    def test_cross_reference_checks_board_step_knowledge_plan_and_roles(self) -> None:
        # 1. board_step missing target, non-int board_step, non-int board.step, unknown role
        day_xref = {
            "kind": "day",
            "title": "交叉引用测试",
            "units": [
                {
                    "id": "U1",
                    "title": "U1",
                    "explanation": [
                        {
                            "title": "同步步骤错配",
                            "board": [
                                {"label": "第1块", "content": "公式", "step": 1},
                                {"label": "非法步号", "content": "公式", "step": "2"},
                            ],
                            "dialogue": [
                                {"role": "teachr", "text": "拼写错了", "board_step": 9},
                                {"role": "teacher", "text": "类型错了", "board_step": "1"},
                            ],
                        }
                    ],
                }
            ],
        }
        day_issues = lint_study.lint_json_data(day_xref, check_katex=False)
        day_rules = {i.rule for i in day_issues}
        self.assertIn("board-step-invalid", day_rules)
        self.assertIn("dialogue-board-step-missing", day_rules)
        self.assertIn("dialogue-board-step-type", day_rules)
        self.assertIn("dialogue-unknown-role", day_rules)
        role_msg = next(i.message for i in day_issues if i.rule == "dialogue-unknown-role")
        self.assertIn("teacher", role_msg)

        # 2. knowledge broken prerequisites, self-prerequisite, broken map.modules[].items & requires
        kp_xref = {
            "kind": "knowledge",
            "title": "知识引用检查",
            "map": {
                "modules": [
                    {"id": "M1", "name": "模块1", "items": ["K01", "K99"], "requires": ["M9"]},
                ]
            },
            "items": [
                {"id": "K01", "title": "项1", "prerequisites": ["K01", "K404"]},
            ],
        }
        kp_rules = {i.rule for i in lint_study.lint_json_data(kp_xref, check_katex=False)}
        self.assertIn("knowledge-self-prerequisite", kp_rules)
        self.assertIn("knowledge-broken-prerequisite", kp_rules)
        self.assertIn("knowledge-map-broken-ref", kp_rules)

        # 3. plan invalid days[].phase
        plan_xref = {
            "kind": "plan",
            "title": "计划阶段引用检查",
            "phases": [{"id": "P1", "name": "第一阶段"}],
            "days": [{"id": "D1", "phase": "P9", "title": "错误阶段"}],
        }
        self.assertIn("plan-unknown-phase", {i.rule for i in lint_study.lint_json_data(plan_xref, check_katex=False)})

    def test_preferences_validation_typo_suggestion_and_ranges(self) -> None:
        doc = {
            "kind": "day",
            "title": "偏好校验",
            "preferences": {
                "pallete": "forest",
                "theme": "sepia",
                "palette": "forst",
                "sound_volume": 350,
                "idle_remind_sec": 3,
                "math_input_mode": "markdown",
                "cloze_default": "open",
                "sound_presets": {"naav": "paper", "tap": "mecha"},
            },
            "units": [{"id": "U1", "title": "U1", "explanation": ["内容"]}],
        }
        issues = lint_study.lint_json_data(doc, check_katex=False)
        unknown_msgs = [i.message for i in issues if i.rule == "preferences-unknown-key"]
        invalid_locs = {i.location for i in issues if i.rule == "preferences-invalid-value"}
        self.assertTrue(any("'palette'" in m for m in unknown_msgs), unknown_msgs)
        self.assertTrue(any("'nav'" in m for m in unknown_msgs), unknown_msgs)
        for loc in (
            "$.preferences.theme",
            "$.preferences.palette",
            "$.preferences.sound_volume",
            "$.preferences.idle_remind_sec",
            "$.preferences.math_input_mode",
            "$.preferences.cloze_default",
            "$.preferences.sound_presets.tap",
        ):
            self.assertIn(loc, invalid_locs, f"Missing invalid preference warning for {loc}")

    def test_expanded_control_escapes_and_math_newline_autofix(self) -> None:
        # \r -> \rightarrow, \b -> \bm, \f -> \cfrac (wait: \f -> \frac, \r -> \rightarrow, \n -> \notin in math)
        bad_doc = {
            "kind": "day",
            "title": "转义修复测试",
            "units": [
                {
                    "id": "U1",
                    "title": "U1",
                    "explanation": [
                        "向量 $\x08m{v} \x0dightarrow 0$，属于 $x \notin A$，分式 $\x0crac{1}{2}$。\nnext line prose should stay newline\neq stays prose."
                    ],
                }
            ],
        }
        issues = lint_study.lint_json_data(bad_doc, check_katex=False)
        esc_issues = [i for i in issues if i.rule == "escaped-latex-control-char"]
        self.assertGreaterEqual(len(esc_issues), 4, esc_issues)

        fixed, fixes = lint_study.fix_json_data(bad_doc)
        self.assertTrue(fixes)
        fixed_text = fixed["units"][0]["explanation"][0]
        self.assertIn(r"$\bm{v} \rightarrow 0$", fixed_text)
        self.assertIn(r"$x \notin A$", fixed_text)
        self.assertIn(r"$\frac{1}{2}$", fixed_text)
        # Prose newlines outside math must NOT be rewritten
        self.assertIn("。\nnext line prose should stay newline\neq stays prose.", fixed_text)
        self.assertEqual(lint_study.lint_json_data(fixed, check_katex=False), [])

    def test_math_syntax_broken_frac_mixed_clozes_and_multiline_cross_nesting(self) -> None:
        # Missing \frac 2nd arg (and \cfrac)
        broken_frac = {"body": r"$\frac{1}$ 与 $\cfrac{a}{\right)}$"}
        frac_issues = [i for i in lint_study.lint_json_data(broken_frac, check_katex=False) if i.rule == "math-syntax-error"]
        self.assertGreaterEqual(len(frac_issues), 2)

        # Mixed valid + broken clozes inside one formula
        mixed_cloze = {"body": r"$==a== + \frac{==1}{2==}$"}
        mixed_rules = {i.rule for i in lint_study.lint_json_data(mixed_cloze, check_katex=False)}
        self.assertIn("math-syntax-error", mixed_rules)

        # Multiline $$ cross-nesting
        ml_cross = {"body": "==$$\nx + 1\n==$$"}
        ml_issues = lint_study.lint_json_data(ml_cross, check_katex=False)
        self.assertIn("cloze-math-cross-nesting", {i.rule for i in ml_issues})
        # Cross-line == spanning across a $$ block boundary (Generic fallback 2)
        ml_cross2 = {"body": "前文 ==公式\n$$\nx = 1==\n$$"}
        self.assertIn("cloze-math-cross-nesting", {i.rule for i in lint_study.lint_json_data(ml_cross2, check_katex=False)})

    def test_raw_markup_bare_string_diagram_and_widgets_routing(self) -> None:
        doc = {
            "kind": "day",
            "title": "原始标记路由",
            "widgets": [
                "<div id='w'><svg viewBox='0 0 200 100'><text x='100' y='50' text-anchor='middle' fill='var(--text)'>正常</text></svg>"
                "<script>const x = 1; const msg = `val=${x}`;</script></div>"
            ],
            "units": [
                {
                    "id": "U1",
                    "title": "U1",
                    "explanation": [
                        {
                            "title": "纯字符串图",
                            "board": [{"label": "L", "content": "ok"}],
                            "diagram": "<svg viewBox='0 0 200 100'><text x='100' y='50' text-anchor='middle' fill='var(--text)'>图</text></svg>",
                        }
                    ],
                }
            ],
        }
        # Template literal `${x}` inside bare-string widget must NOT trigger unbalanced-math-delimiter
        issues = lint_study.lint_json_data(doc, check_katex=False)
        self.assertEqual(issues, [], f"Unexpected issues on clean bare-string widget/diagram: {issues}")

    def test_svg_transform_stack_text_width_margin_and_hardcoded_color(self) -> None:
        # 1. Transform translate pushes text outside viewBox -> svg-text-overflow error
        svg_translate_overflow = (
            "<svg viewBox='0 0 200 100'>"
            "<g transform='translate(170, 0)'><text x='20' y='50' font-size='14' fill='var(--text)'>很长的溢出标签</text></g>"
            "</svg>"
        )
        t_issues = lint_study.lint_json_data({"diagram": svg_translate_overflow}, check_katex=False)
        self.assertTrue(any(i.rule == "svg-text-overflow" and i.severity == "error" for i in t_issues), t_issues)

        # 2. Transform scale(2) pushes text outside viewBox -> svg-text-overflow error
        svg_scale_overflow = (
            "<svg viewBox='0 0 200 100'>"
            "<g transform='scale(2)'><text x='90' y='30' font-size='12' fill='var(--text)'>放大的文本</text></g>"
            "</svg>"
        )
        s_issues = lint_study.lint_json_data({"diagram": svg_scale_overflow}, check_katex=False)
        self.assertTrue(any(i.rule == "svg-text-overflow" and i.severity == "error" for i in s_issues), s_issues)

        # 3. Text inside viewBox but within < 8px margin -> svg-text-margin warning
        svg_tight_margin = (
            "<svg viewBox='0 0 200 100'>"
            "<text x='3' y='50' font-size='12' fill='var(--text)'>贴边</text>"
            "</svg>"
        )
        m_issues = lint_study.lint_json_data({"diagram": svg_tight_margin}, check_katex=False)
        self.assertTrue(any(i.rule == "svg-text-margin" and i.severity == "warning" for i in m_issues), m_issues)

        # 4. Hardcoded #ffffff / #000 triggers svg-hardcoded-color warning
        svg_hard_color = (
            "<svg viewBox='0 0 200 100'>"
            "<rect x='10' y='10' width='180' height='80' fill='#ffffff' stroke='#000'/>"
            "<text x='100' y='54' text-anchor='middle' font-size='12' fill='var(--text)'>正常居中</text>"
            "</svg>"
        )
        c_issues = lint_study.lint_json_data({"diagram": svg_hard_color}, check_katex=False)
        self.assertTrue(any(i.rule == "svg-hardcoded-color" and i.severity == "warning" for i in c_issues), c_issues)

    def test_html_widget_body_exemption_and_paired_vs_lone_cloze(self) -> None:
        html_doc = (
            "<html><body>"
            "<section class='custom-widget'>"
            "<div class='widget-head'><div class='widget-title'>标题漏了 ==未解析挖空== 标记</div></div>"
            "<div class='widget-body'><span>组件内部 ==允许演示符号== 和 **星号**</span></div>"
            "</section>"
            "<p>正文中单独出现的 a == b 比较不应误报。</p>"
            "</body></html>"
        )
        issues = lint_study.lint_html(html_doc, check_katex=False)
        leaked_cloze = [i for i in issues if i.rule == "leaked-cloze"]
        self.assertEqual(len(leaked_cloze), 1, f"Expected exactly 1 leaked-cloze from .widget-title, got {issues}")
        self.assertIn("未解析挖空", leaked_cloze[0].snippet)
        # No bold leak reported from .widget-body
        self.assertEqual([i for i in issues if i.rule == "html-leaked-markdown-bold"], [])

        # Paired leaked ==...== in normal prose IS caught
        prose_leak = "<html><body><p>正文中残留 ==漏掉的挖空== 文本</p></body></html>"
        prose_issues = lint_study.lint_html(prose_leak, check_katex=False)
        self.assertIn("leaked-cloze", {i.rule for i in prose_issues})

    def test_katex_dry_run_stdin_status_cli_flags_and_pipeline_short_circuit(self) -> None:
        # 1. --no-katex reports skipped:disabled
        lint_study.lint_json_data({"body": "$x+1$"}, check_katex=False)
        self.assertEqual(lint_study.get_last_katex_status(), "skipped:disabled")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 2. Fake local KaTeX stub over stdin verifies dry-run execution & status reporting
            if shutil.which("node"):
                fake_katex = tmp_path / "fake_katex.js"
                fake_katex.write_text(
                    "module.exports = {\n"
                    "  renderToString(expr) {\n"
                    "    if (expr.includes('\\\\badcmd')) throw new Error('Undefined control sequence: \\\\badcmd');\n"
                    "    return '<span>' + expr + '</span>';\n"
                    "  }\n"
                    "};\n",
                    encoding="utf-8",
                )
                k_issues = lint_study.lint_json_data(
                    {"body": r"正常 $x+1$ 与非法 $\badcmd{1}$"},
                    check_katex=True,
                    katex_path=str(fake_katex),
                )
                self.assertEqual(lint_study.get_last_katex_status(), "ok")
                self.assertTrue(any("KaTeX 解析失败" in i.message for i in k_issues), k_issues)

            # 3. CLI --fix --dry-run --diff leaves source file untouched while outputting diff
            fixable_src = tmp_path / "fixable.json"
            orig_payload = {
                "kind": "day",
                "title": "自动修复预览",
                "units": [
                    {
                        "id": "U1",
                        "title": "U1",
                        "explanation": [
                            {
                                "title": "卡",
                                "board": [{"label": "L", "content": r"==$x=1==$"}],
                                "dialogue": [{"role": "teacher", "text": "结尾", "cta": "多余cta"}],
                            }
                        ],
                    }
                ],
            }
            orig_text = json.dumps(orig_payload, ensure_ascii=False, indent=2) + "\n"
            fixable_src.write_text(orig_text, encoding="utf-8")

            dry_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "lint_study.py"),
                    str(fixable_src),
                    "--fix",
                    "--dry-run",
                    "--diff",
                    "--no-katex",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry_proc.returncode, 0, dry_proc.stdout + dry_proc.stderr)
            self.assertIn("[FIXED (dry-run)]", dry_proc.stdout)
            self.assertIn("--- a/", dry_proc.stdout)
            self.assertIn("+++ b/", dry_proc.stdout)
            self.assertEqual(fixable_src.read_text(encoding="utf-8"), orig_text, "--dry-run must not modify file")

            # --strict fails on warning (extra cta)
            strict_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "lint_study.py"),
                    str(fixable_src),
                    "--fix",
                    "--dry-run",
                    "--strict",
                    "--no-katex",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(strict_proc.returncode, 1)

            # 4. run_render_pipeline short-circuits on fatal JSON error without calling render_fn
            called = False

            def spy_render(_data: dict, _kind: str) -> tuple[str, str]:
                nonlocal called
                called = True
                return "<html></html>", "spy"

            out_html = tmp_path / "should_not_exist.html"
            with self.assertRaises(SystemExit) as cm:
                run_render_pipeline(
                    fixable_src,
                    out_html,
                    render_fn=spy_render,
                    no_katex=True,
                )
            self.assertEqual(cm.exception.code, 1)
            self.assertFalse(called, "run_render_pipeline must short-circuit before calling render_fn on JSON error")
            self.assertFalse(out_html.exists())

            # 5. --write-fix persists repaired JSON back to disk
            run_render_pipeline(
                fixable_src,
                out_html,
                render_fn=lambda d, _k: (swipe.render_day_swipe_html(d), "swipe"),
                write_fix=True,
                no_katex=True,
            )
            self.assertTrue(out_html.exists())
            repaired_disk = json.loads(fixable_src.read_text(encoding="utf-8"))
            self.assertEqual(repaired_disk["units"][0]["explanation"][0]["board"][0]["content"], "==$x=1$==")

    def test_html_svg_self_closing_tags_with_translate_group_no_false_positive(self) -> None:
        safe_html = (
            "<html><body><div class='card'>"
            "<svg id='anim-safe' viewBox='0 0 400 200'>"
            "<defs><clipPath id='clip-1'><rect x='10' y='10' width='380' height='180'/></clipPath></defs>"
            "<line x1='20' y1='100' x2='380' y2='100' stroke='var(--border)'/>"
            "<g transform='translate(200, 100)'>"
            "<circle cx='0' cy='0' r='8' fill='var(--accent)'/>"
            "<text x='0' y='0' text-anchor='middle' fill='var(--text)'>中心标注</text>"
            "</g></svg></div></body></html>"
        )
        safe_issues = lint_study.lint_html(safe_html, check_katex=False)
        self.assertFalse(
            any(i.rule in ("svg-text-overflow", "svg-text-margin") for i in safe_issues),
            safe_issues,
        )

        overflow_html = (
            "<html><body><div class='card'>"
            "<svg id='anim-ovf' viewBox='0 0 400 200'>"
            "<line x1='20' y1='100' x2='380' y2='100' stroke='var(--border)'/>"
            "<g transform='translate(395, 100)'>"
            "<text x='0' y='0' fill='var(--text)'>越界文字</text>"
            "</g></svg></div></body></html>"
        )
        ovf_issues = lint_study.lint_html(overflow_html, check_katex=False)
        self.assertTrue(
            any(i.rule == "svg-text-overflow" and i.severity == "error" for i in ovf_issues),
            ovf_issues,
        )

        # Self-closing root <svg/> still checks hardcoded colors instead of being a no-op
        root_self_close = (
            "<html><body><div class='card'>"
            "<svg id='dot' viewBox='0 0 20 20' fill='#000000'/>"
            "</div></body></html>"
        )
        root_issues = lint_study.lint_html(root_self_close, check_katex=False)
        self.assertTrue(
            any(i.rule == "svg-hardcoded-color" for i in root_issues),
            root_issues,
        )

    def test_svg_regex_fallback_respects_g_translate(self) -> None:
        # Unescaped '&' forces ET.fromstring ParseError -> regex fallback path
        safe_non_xml = (
            "<svg viewBox='0 0 400 200'>"
            "<g transform='translate(200, 100)'>"
            "<text x='0' y='0' text-anchor='middle' fill='var(--text)'>A & B</text>"
            "</g></svg>"
        )
        safe_issues = lint_study.lint_json_data({"diagram": safe_non_xml}, check_katex=False)
        self.assertFalse(
            any(i.rule in ("svg-text-overflow", "svg-text-margin") for i in safe_issues),
            safe_issues,
        )

        # Commented <g> and self-closing <g/> must not corrupt transform stack; '>' inside quotes is safe
        stack_safe_non_xml = (
            "<svg viewBox='0 0 400 200'>"
            "<!-- <g transform='translate(500, 0)'> -->"
            "<g transform='translate(395, 0)'/>"
            "<g data-expr='1>0' transform='translate(200, 100)'>"
            "<text x='0' y='0' text-anchor='middle' fill='var(--text)'>A & B</text>"
            "</g></svg>"
        )
        stack_issues = lint_study.lint_json_data({"diagram": stack_safe_non_xml}, check_katex=False)
        self.assertFalse(
            any(i.rule in ("svg-text-overflow", "svg-text-margin") for i in stack_issues),
            stack_issues,
        )

        ovf_non_xml = (
            "<svg viewBox='0 0 400 200'>"
            "<g transform='translate(395, 100)'>"
            "<text x='0' y='0' fill='var(--text)'>A & B</text>"
            "</g></svg>"
        )
        ovf_issues = lint_study.lint_json_data({"diagram": ovf_non_xml}, check_katex=False)
        self.assertTrue(
            any(i.rule == "svg-text-overflow" and i.severity == "error" for i in ovf_issues),
            ovf_issues,
        )

        # Text with no x/y attributes inside translated <g> must still be checked (parity with XML path)
        no_xy_non_xml = (
            "<svg viewBox='0 0 400 200'>"
            "<g transform='translate(395, 100)'>"
            "<text fill='var(--text)'>A & B</text>"
            "</g></svg>"
        )
        no_xy_issues = lint_study.lint_json_data({"diagram": no_xy_non_xml}, check_katex=False)
        self.assertTrue(
            any(i.rule == "svg-text-overflow" and i.severity == "error" for i in no_xy_issues),
            no_xy_issues,
        )

    def test_widget_script_lightweight_python_precheck_without_node(self) -> None:
        with mock.patch.object(lint_study.shutil, "which", return_value=None):
            bad_cases = [
                ("unclosed quote", "<script>const msg = 'hello\n;</script>"),
                ("same-quote nesting", "<script>const msg = 'S'系静止';</script>"),
                ("bracket mismatch", "<script>function f() { return (1 + 2; }</script>"),
                ("unclosed block comment", "<script>/* oops\nconst x = 1;</script>"),
                ("unclosed template", "<script>const s = `hello ${1 + 2}</script>"),
                ("unclosed template expr", "<script>const s = `hello ${1 + 2`;</script>"),
            ]
            for label, html_snippet in bad_cases:
                with self.subTest(case=label):
                    issues: list[lint_study.LintIssue] = []
                    lint_study._check_widget_scripts(html_snippet, "$.widgets[0]", issues)
                    self.assertTrue(
                        any(i.rule == "widget-script-syntax" and i.severity == "error" for i in issues),
                        f"{label}: expected widget-script-syntax error, got {issues}",
                    )

            valid_widget = (
                "<script>(() => {\n"
                "  // it's fine in comments\n"
                "  /* block comment with 'quotes' and (unclosed paren */\n"
                "  const re = /['\"()]/g;\n"
                "  let n = 4; const post = n++ / 2; const dec = n-- / 2;\n"
                "  const obj = { return: 10, in: 20 }; const prop = obj.return / obj.in;\n"
                "  const hasKey = 'return'in obj && 'x'instanceof String;\n"
                "  const ratio = (post + dec + prop) / 2;\n"
                "  const label = `S' 系位置: ${(({ k: 'v' }).k)} ${(ratio * 1.5).toFixed(2)}`;\n"
                "  if (hasKey) /['\"]/.test(label);\n"
                "  return re.test(label) ? label : '';\n"
                "})();</script>"
            )
            ok_issues: list[lint_study.LintIssue] = []
            lint_study._check_widget_scripts(valid_widget, "$.widgets[0]", ok_issues)
            self.assertFalse(
                any(i.severity == "error" for i in ok_issues),
                f"Expected zero errors on valid JS, got {ok_issues}",
            )

    def test_widget_script_timeout_falls_back_to_lightweight_precheck(self) -> None:
        with (
            mock.patch.object(lint_study.shutil, "which", return_value="node"),
            mock.patch.object(
                lint_study.subprocess,
                "run",
                side_effect=lint_study.subprocess.TimeoutExpired(cmd=["node", "--check"], timeout=15),
            ),
        ):
            issues: list[lint_study.LintIssue] = []
            lint_study._check_widget_scripts("<script>const msg = 'S'系静止';</script>", "$.widgets[0]", issues)
            rules = {i.rule for i in issues}
            self.assertIn("widget-script-timeout", rules)
            self.assertIn("widget-script-syntax", rules)

    def test_widget_script_node_syntax_error_uses_unified_rule_name(self) -> None:
        if not lint_study.shutil.which("node"):
            self.skipTest("node not installed")
        issues: list[lint_study.LintIssue] = []
        lint_study._check_widget_scripts("<script>const broken = (1 + 2;</script>", "$.widgets[0]", issues)
        self.assertTrue(
            any(i.rule == "widget-script-syntax" and i.severity == "error" for i in issues),
            issues,
        )


if __name__ == "__main__":
    unittest.main()
