"""Unit tests for unified CLI, demo site assets, examples, version bumper, doc guards, and fuzz robustness."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = None  # type: ignore[assignment]

from _helpers import CTX_DATA_RE, ROOT, SCRIPTS_DIR, check_inline_js  # noqa: E402
import bump_version  # noqa: E402
import lint_study  # noqa: E402
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402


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


class TestCliPackagingAndSite(unittest.TestCase):
    def test_all_six_examples_pass_strict_lint_and_dual_view_widget(self) -> None:
        study_examples = [
            "day-lesson.json",
            "day-lesson-humanities.json",
            "knowledge.json",
            "plan.json",
            "errors.json",
        ]
        for fname in study_examples:
            with self.subTest(example=fname):
                data = json.loads((ROOT / "examples" / fname).read_text(encoding="utf-8"))
                issues = lint_study.lint_json_data(data, check_katex=False)
                self.assertEqual(issues, [], f"{fname} has lint issues: {issues}")

        # summary-map.json strict lint
        map_data = json.loads((ROOT / "examples" / "summary-map.json").read_text(encoding="utf-8"))
        self.assertEqual(lint_study.lint_json_data(map_data, kind="summary-map", check_katex=False), [])

        # STEM example dual-view widget (probe + synced trend curve)
        stem = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        widget_html = stem["units"][0]["widgets"][0]["html"]
        for marker in ("id='w-probe-svg'", "id='w-svg'", "class='w-dual-grid'", "data-w-preset='0.95'", "data-w-preset='1.00'", "data-w-preset='1.05'"):
            self.assertIn(marker, widget_html, f"Missing dual-view widget marker: {marker}")

    def test_site_index_five_palettes_and_four_doc_links(self) -> None:
        homepage = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        for pid in ("forest", "parchment", "mist", "plum", "crisp"):
            self.assertIn(f':root[data-palette="{pid}"]', homepage)
            self.assertIn(f':root[data-theme="dark"][data-palette="{pid}"]', homepage)
            self.assertIn(f'data-palette-option="{pid}"', homepage)
        for href in (
            'href="./stem.html"',
            'href="./humanities.html"',
            'href="./knowledge.html"',
            'href="./plan.html"',
            'href="./errors.html"',
            'href="./summary-map.html"',
            'href="./summary-map.svg"',
        ):
            self.assertIn(href, homepage, f"Missing demo site link: {href}")
        self.assertIn("swipe-review:palette", homepage)
        check_inline_js(homepage)

    def test_unified_cli_subcommands_and_pyproject_zero_deps(self) -> None:
        # 1. pyproject.toml zero third-party runtime deps & CLI entry point
        pyproject_raw = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        if tomllib is not None:
            pyproject = tomllib.loads(pyproject_raw)
            self.assertEqual(pyproject["project"]["name"], "swipe-review")
            self.assertEqual(pyproject["project"]["dependencies"], [])
            self.assertEqual(pyproject["project"]["scripts"]["swipe-review"], "scripts.cli:main")
            self.assertIn("Pillow>=9.1", pyproject["project"]["optional-dependencies"]["png"])
        else:
            self.assertIn('name = "swipe-review"', pyproject_raw)
            self.assertIn("dependencies = []", pyproject_raw)
            self.assertIn('swipe-review = "scripts.cli:main"', pyproject_raw)
            self.assertIn("Pillow>=9.1", pyproject_raw)

        cli_py = str(SCRIPTS_DIR / "cli.py")

        # 2. schema subcommand across all 5 kinds
        for kind in ("knowledge", "plan", "day", "errors", "summary-map"):
            p = subprocess.run([sys.executable, cli_py, "schema", kind], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            parsed = json.loads(p.stdout)
            self.assertIsInstance(parsed, dict)

        # 3. check-update subcommand (with opt-out env)
        env = {**dict(subprocess.os.environ), "SWIPE_REVIEW_NO_UPDATE_CHECK": "1"}
        p_upd = subprocess.run([sys.executable, cli_py, "check-update", "--json", "--no-cache"], capture_output=True, text=True, env=env)
        self.assertEqual(p_upd.returncode, 0, p_upd.stderr)
        self.assertEqual(json.loads(p_upd.stdout)["status"], "disabled")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 4. render subcommand
            rendered_day = tmp_path / "day.html"
            p_ren = subprocess.run(
                [sys.executable, cli_py, "render", str(ROOT / "examples" / "day-lesson.json"), str(rendered_day), "--no-katex"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_ren.returncode, 0, p_ren.stderr)
            self.assertIn("swipe-deck-mode", rendered_day.read_text(encoding="utf-8"))

            # 5. lint subcommand
            p_lint = subprocess.run(
                [sys.executable, cli_py, "lint", "--strict", "--no-katex", str(ROOT / "examples" / "knowledge.json")],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_lint.returncode, 0, p_lint.stdout + p_lint.stderr)

            # 6. map subcommand
            out_svg = tmp_path / "map.svg"
            p_map = subprocess.run(
                [sys.executable, cli_py, "map", str(ROOT / "examples" / "summary-map.json"), str(out_svg), "--theme", "auto", "--palette", "plum"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_map.returncode, 0, p_map.stderr)
            self.assertIn('data-palette="plum"', out_svg.read_text(encoding="utf-8"))

            # 7. build subcommand across examples/
            out_dir = tmp_path / "built"
            p_build = subprocess.run(
                [sys.executable, cli_py, "build", str(ROOT / "examples"), "--out-dir", str(out_dir), "--strict", "--no-katex"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_build.returncode, 0, p_build.stdout + p_build.stderr)
            for expected_file in (
                "day-lesson.html",
                "day-lesson-humanities.html",
                "knowledge.html",
                "plan.html",
                "errors.html",
                "summary-map.svg",
            ):
                fp = out_dir / expected_file
                self.assertTrue(fp.is_file() and fp.stat().st_size > 0, f"Missing built output: {expected_file}")

    def test_bump_version_check_dry_run_atomic_sync_and_release_files(self) -> None:
        # 1. Real repository passes --check
        proc_check = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "bump_version.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc_check.returncode, 0, proc_check.stdout + proc_check.stderr)

        # 2. Temp-dir dry-run & atomic sync across all 6 targets
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp)
            (fake / "scripts" / "_shared").mkdir(parents=True)
            (fake / "site").mkdir(parents=True)

            (fake / "VERSION").write_text("1.1.0\n", encoding="utf-8")
            (fake / "SKILL.md").write_text('---\nmetadata:\n  version: "1.1.0"\n---\n', encoding="utf-8")
            (fake / "scripts/_shared/palettes.py").write_text('_DEFAULT_SKILL_VERSION = "1.1.0"\n', encoding="utf-8")
            (fake / "scripts/check_update.py").write_text('DEFAULT_VERSION = "1.1.0"\n', encoding="utf-8")
            (fake / "pyproject.toml").write_text('[project]\nname = "swipe-review"\nversion = "1.1.0"\n', encoding="utf-8")
            (fake / "site/index.html").write_text('<span class="brand-version" data-skill-version="1.1.0">v1.1.0</span>\n', encoding="utf-8")

            self.assertEqual(bump_version.check_versions(fake), 0)

            # Dry-run previews without modifying files
            self.assertEqual(bump_version.bump_versions(fake, "v1.2.0", dry_run=True), 0)
            self.assertEqual((fake / "VERSION").read_text(encoding="utf-8").strip(), "1.1.0")

            # Real bump syncs all 6 files atomically and passes check_versions
            self.assertEqual(bump_version.bump_versions(fake, "1.2.0", dry_run=False), 0)
            self.assertEqual(bump_version.check_versions(fake), 0)
            self.assertEqual((fake / "VERSION").read_text(encoding="utf-8").strip(), "1.2.0")
            self.assertIn('version: "1.2.0"', (fake / "SKILL.md").read_text(encoding="utf-8"))
            self.assertIn('_DEFAULT_SKILL_VERSION = "1.2.0"', (fake / "scripts/_shared/palettes.py").read_text(encoding="utf-8"))
            self.assertIn('DEFAULT_VERSION = "1.2.0"', (fake / "scripts/check_update.py").read_text(encoding="utf-8"))
            self.assertIn('version = "1.2.0"', (fake / "pyproject.toml").read_text(encoding="utf-8"))
            self.assertIn('data-skill-version="1.2.0">v1.2.0</span>', (fake / "site/index.html").read_text(encoding="utf-8"))

            # Invalid SemVer rejected
            with self.assertRaises(ValueError):
                bump_version.bump_versions(fake, "not-semver")

        # 3. CHANGELOG.md and .github/workflows/release.yml structure
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## [Unreleased]", changelog)
        self.assertIn("## [1.1.0]", changelog)
        release_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("bump_version.py --check", release_yml)
        self.assertIn("SHA256SUMS.txt", release_yml)

    def test_doc_drift_guard_and_github_templates(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("三态自评", readme)
        self.assertNotIn("右上角音量按钮", readme)

        source_search = (ROOT / "references" / "source-search.md").read_text(encoding="utf-8")
        self.assertNotIn("查到到", source_search)

        for rel in (
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_request.yml",
            ".github/PULL_REQUEST_TEMPLATE.md",
        ):
            fp = ROOT / rel
            self.assertTrue(fp.is_file() and fp.stat().st_size > 0, f"Missing GitHub template: {rel}")

    def test_malformed_and_null_field_robustness_across_all_renderers(self) -> None:
        null_day = {
            "kind": "day",
            "doc_id": None,
            "title": None,
            "date": None,
            "mode": None,
            "duration": None,
            "links": None,
            "preferences": None,
            "goals": None,
            "prerequisites": None,
            "map": {"title": None, "steps": [None, {"title": None, "detail": None}]},
            "intro_dialogue": [None, {"role": None, "text": None}],
            "widgets": [None],
            "units": [
                None,
                {
                    "id": None,
                    "title": None,
                    "explanation": [None, {"title": None, "board": [None, {"label": None, "content": None}], "dialogue": [None]}],
                    "pitfalls": [None, {"title": None, "trap": None, "fix": None}],
                    "quick_checks": [None, {"id": None, "title": None, "prompt": None, "options": None, "answer": None}],
                    "widgets": [None],
                    "examples": [None, {"id": None, "title": None, "prompt": None, "steps": [None, {"board": None, "talk": None}]}],
                    "exercises": [None, {"id": None, "type": None, "prompt": None, "hints": None, "solution": None}],
                },
            ],
            "mixed_exercises": [None, {"id": None, "prompt": None}],
            "review_points": [None, ""],
        }
        out_swipe = swipe.render_day_swipe_html(null_day)
        self.assertIn("swipe-deck-mode", out_swipe)
        check_inline_js(out_swipe)

        out_classic = study.build_html("day", null_day)
        self.assertIn("每日课程", out_classic)
        check_inline_js(out_classic)

        null_knowledge = {
            "kind": "knowledge",
            "title": None,
            "subject": None,
            "links": None,
            "preferences": None,
            "map": {"title": None, "modules": [None, {"id": None, "name": None, "requires": None, "items": None}]},
            "items": [
                None,
                {
                    "id": None,
                    "module": None,
                    "title": None,
                    "priority": None,
                    "status": None,
                    "prerequisites": None,
                    "concept": None,
                    "conditions": None,
                    "tasks": None,
                    "verification": None,
                    "source": None,
                },
            ],
        }
        out_kp = study.build_html("knowledge", null_knowledge)
        self.assertIn("未分组", out_kp)
        check_inline_js(out_kp)

        null_plan = {
            "kind": "plan",
            "title": None,
            "subject": None,
            "links": None,
            "phases": [None, {"id": None, "name": None, "dates": None, "goal": None, "gate": None}],
            "days": [None, {"id": None, "phase": None, "date": None, "title": None, "knowledge_ids": None, "tasks": None}],
            "review_metrics": None,
            "adjustment_rules": None,
        }
        out_plan = study.build_html("plan", null_plan)
        self.assertIn("备考计划", out_plan)
        check_inline_js(out_plan)

        null_errors = {
            "kind": "errors",
            "title": None,
            "subject": None,
            "links": None,
            "widgets": None,
            "items": [
                None,
                {
                    "id": None,
                    "title": None,
                    "error_type": None,
                    "mastery": None,
                    "redo_dates": None,
                    "topic": None,
                    "prompt": None,
                    "user_attempt": None,
                    "wrong_step": None,
                    "cause": None,
                    "correction": None,
                    "redo": None,
                },
            ],
        }
        out_err = study.build_html("errors", null_errors)
        self.assertIn("错题本", out_err)
        check_inline_js(out_err)


    def test_cli_and_linter_handle_invalid_utf8_and_malformed_map_without_traceback(self) -> None:
        cli_py = str(SCRIPTS_DIR / "cli.py")
        lint_py = str(SCRIPTS_DIR / "lint_study.py")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad_utf8 = root / "corrupt.json"
            bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
            arr_json = root / "array.json"
            arr_json.write_text("[]", encoding="utf-8")
            valid_day = root / "valid.json"
            valid_day.write_text(
                json.dumps({"kind": "day", "title": "正常课", "units": [{"id": "U1", "title": "一", "explanation": ["ok"]}]}),
                encoding="utf-8",
            )
            out_html = root / "out.html"
            out_svg = root / "out.svg"

            # render invalid UTF-8: clean exit code 1, no Traceback
            p_render = subprocess.run(
                [sys.executable, cli_py, "render", str(bad_utf8), str(out_html), "--kind", "day"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_render.returncode, 1)
            self.assertNotIn("Traceback", p_render.stderr)

            # lint invalid UTF-8 (with --json): structured error, no Traceback
            p_lint = subprocess.run(
                [sys.executable, lint_py, "--json", str(bad_utf8)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_lint.returncode, 1)
            self.assertNotIn("Traceback", p_lint.stderr)
            report = json.loads(p_lint.stdout)
            self.assertFalse(report["ok"])
            self.assertEqual(report["files"][0]["issues"][0]["rule"], "file-read-error")

            # map invalid UTF-8 and non-object JSON: clean exit code 1, no Traceback
            for target in (bad_utf8, arr_json):
                p_map = subprocess.run(
                    [sys.executable, cli_py, "map", str(target), str(out_svg)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p_map.returncode, 1)
                self.assertNotIn("Traceback", p_map.stderr)

            # build directory containing corrupt UTF-8 + valid day: does not crash, still renders valid.html
            dist_dir = root / "dist"
            p_build = subprocess.run(
                [sys.executable, cli_py, "build", str(root), "--out-dir", str(dist_dir), "--no-katex"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p_build.returncode, 1)
            self.assertNotIn("Traceback", p_build.stderr)
            self.assertTrue((dist_dir / "valid.html").is_file())
            self.assertIn("成功 1 / 失败 1", p_build.stdout)

if __name__ == "__main__":
    unittest.main()
