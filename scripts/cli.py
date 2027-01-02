#!/usr/bin/env python3
"""Unified CLI entry point for Swipe-Review (zero third-party runtime dependencies).

Supports both direct execution (`python3 scripts/cli.py ...`), module execution
(`python3 -m scripts.cli ...`), and installed console script (`swipe-review ...`).
"""

from __future__ import annotations

import argparse
import inspect
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _shared.cli import run_render_pipeline  # noqa: E402
from _shared.palettes import PALETTE_IDS, SKILL_VERSION  # noqa: E402

_BUILD_SKIP_DIRS = frozenset({"demo", "_site", "node_modules", "__pycache__", "promo-video"})
_STUDY_KINDS = ("knowledge", "plan", "day", "errors")
_ALL_SCHEMA_KINDS = ("knowledge", "plan", "day", "errors", "summary-map")


def _infer_json_kind(data: Any) -> str | None:
    if not isinstance(data, dict):
        return None
    raw_kind = data.get("kind")
    if isinstance(raw_kind, str):
        norm = raw_kind.strip().lower()
        if norm in _ALL_SCHEMA_KINDS:
            return norm
    if isinstance(data.get("branches"), list) and any(
        k in data for k in ("center", "core_title", "core_label", "error_count")
    ):
        return "summary-map"
    return None


def _make_study_render_fn(layout: str, inline_katex_dir: Path | None):
    import render_study_html  # noqa: E402

    def _render(
        data: dict[str, Any],
        effective_kind: str,
        inline_katex_dir: Path | None = inline_katex_dir,
    ) -> tuple[str, str]:
        if effective_kind == "day" and layout == "swipe":
            import render_swipe_day  # noqa: E402

            sig = inspect.signature(render_swipe_day.render_day_swipe_html)
            if inline_katex_dir is not None and "inline_katex_dir" in sig.parameters:
                return (
                    render_swipe_day.render_day_swipe_html(data, inline_katex_dir=inline_katex_dir),
                    "day · swipe-review deck",
                )
            return render_swipe_day.render_day_swipe_html(data), "day · swipe-review deck"
        return render_study_html.build_html(effective_kind, data, inline_katex_dir=inline_katex_dir), effective_kind

    return _render


def _cmd_render(args: argparse.Namespace) -> int:
    run_render_pipeline(
        args.source,
        args.output,
        render_fn=_make_study_render_fn(args.layout, args.inline_katex),
        kind=args.kind,
        no_lint=args.no_lint,
        auto_fix=args.auto_fix,
        write_fix=args.write_fix,
        strict=args.strict,
        no_katex=args.no_katex,
        inline_katex_dir=args.inline_katex,
    )
    return 0


def _cmd_lint(args: argparse.Namespace) -> int:
    import lint_study  # noqa: E402

    argv: list[str] = [str(p) for p in args.targets]
    if args.kind:
        argv.extend(["--kind", args.kind])
    if args.fix:
        argv.append("--fix")
    if args.dry_run:
        argv.append("--dry-run")
    if args.diff:
        argv.append("--diff")
    if args.strict:
        argv.append("--strict")
    if args.no_katex:
        argv.append("--no-katex")
    if args.json:
        argv.append("--json")
    if args.katex_path:
        argv.extend(["--katex-path", args.katex_path])
    if args.verbose:
        argv.append("--verbose")
    return lint_study.main(argv)


def _cmd_map(args: argparse.Namespace) -> int:
    import render_summary_map  # noqa: E402

    if args.schema:
        print(json.dumps(render_summary_map.SUMMARY_MAP_SCHEMA, ensure_ascii=False, indent=2))
        return 0

    if not args.source or not args.output:
        print("Error: source and output are required unless --schema is used", file=sys.stderr)
        return 2

    try:
        data = json.loads(args.source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"Failed to load {args.source}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(data, dict):
        print(f"Failed to render {args.source}: summary-map root must be a JSON object", file=sys.stderr)
        return 1

    try:
        svg = render_summary_map.make_svg(data, theme=args.theme, palette=args.palette)
    except (ValueError, TypeError) as exc:
        print(f"Failed to render {args.source}: {exc}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    print(f"Rendered {args.output} (summary-map · {args.theme}/{args.palette})")

    if args.png is not None:
        png_path = args.output.with_suffix(".png") if args.png == "__AUTO__" else Path(args.png)
        try:
            render_summary_map.make_png(
                data,
                png_path,
                args.font,
                args.bold_font,
                theme=args.theme,
                palette=args.palette,
            )
        except (OSError, ValueError, TypeError) as exc:
            print(f"Failed to render PNG for {args.source}: {exc}", file=sys.stderr)
            return 1
        print(f"Rendered {png_path} (summary-map PNG)")
    return 0


def _cmd_schema(args: argparse.Namespace) -> int:
    if args.kind == "summary-map":
        import render_summary_map  # noqa: E402

        print(json.dumps(render_summary_map.SUMMARY_MAP_SCHEMA, ensure_ascii=False, indent=2))
    else:
        import render_study_html  # noqa: E402

        print(json.dumps(render_study_html.SCHEMAS[args.kind], ensure_ascii=False, indent=2))
    return 0


def _cmd_check_update(args: argparse.Namespace) -> int:
    import check_update  # noqa: E402

    argv: list[str] = []
    if args.force:
        argv.append("--force")
    if args.json:
        argv.append("--json")
    if args.cache:
        argv.extend(["--cache-file", str(args.cache)])
    if args.no_cache:
        argv.append("--no-cache")
    if args.verbose:
        argv.append("--verbose")
    if args.interval_hours is not None:
        argv.extend(["--interval-hours", str(args.interval_hours)])
    if args.timeout is not None:
        argv.extend(["--timeout", str(args.timeout)])
    return check_update.main(argv)


def _discover_json_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in _BUILD_SKIP_DIRS
        )
        for fname in sorted(filenames):
            if fname.startswith(".") or not fname.lower().endswith(".json"):
                continue
            found.append(Path(dirpath) / fname)
    return found


def _cmd_build(args: argparse.Namespace) -> int:
    import lint_study  # noqa: E402
    import render_summary_map  # noqa: E402

    subject_dir: Path = args.subject_dir
    if not subject_dir.exists() or not subject_dir.is_dir():
        print(f"目录不存在或不是目录：{subject_dir}", file=sys.stderr)
        return 1

    json_files = _discover_json_files(subject_dir)
    if not json_files:
        print(f"未在 {subject_dir} 中找到任何 .json 文件。")
        print("构建完成：成功 0 / 失败 0 / 跳过 0")
        return 0

    render_fn = _make_study_render_fn(args.layout, args.inline_katex)
    ok_count = 0
    fail_count = 0
    skip_count = 0

    for src in json_files:
        rel = src.relative_to(subject_dir)
        try:
            raw = src.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"[FAIL] {rel}: 无法解析 JSON ({exc})", file=sys.stderr)
            fail_count += 1
            continue

        kind = _infer_json_kind(data)
        if kind is None:
            print(f"[SKIP] {rel}: 未声明 Swipe-Review 文档类型")
            skip_count += 1
            continue

        ext = ".svg" if kind == "summary-map" else ".html"
        if args.out_dir is not None:
            out_path = args.out_dir / rel.with_suffix(ext)
        else:
            out_path = src.with_suffix(ext)

        if kind == "summary-map":
            try:
                if not args.no_lint:
                    issues = lint_study.lint_json_data(
                        data,
                        kind="summary-map",
                        check_katex=not args.no_katex,
                    )
                    if issues:
                        print(lint_study.format_issues(issues, str(src)), file=sys.stderr)
                        has_err = any(i.severity == "error" for i in issues)
                        has_warn = any(i.severity == "warning" for i in issues)
                        if has_err or (args.strict and has_warn):
                            fail_count += 1
                            continue
                svg = render_summary_map.make_svg(data, theme=args.theme, palette=args.palette)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(svg, encoding="utf-8")
                print(f"Rendered {out_path} (summary-map · {args.theme}/{args.palette})")
                ok_count += 1
            except Exception as exc:
                print(f"[FAIL] {rel}: {exc}", file=sys.stderr)
                fail_count += 1
            continue

        try:
            run_render_pipeline(
                src,
                out_path,
                render_fn=render_fn,
                kind=kind,
                no_lint=args.no_lint,
                auto_fix=args.auto_fix,
                write_fix=args.write_fix,
                strict=args.strict,
                no_katex=args.no_katex,
                inline_katex_dir=args.inline_katex,
            )
            ok_count += 1
        except SystemExit as exc:
            code = exc.code
            if code not in (0, None):
                if isinstance(code, str) and code:
                    print(f"[FAIL] {rel}: {code}", file=sys.stderr)
                fail_count += 1
            else:
                ok_count += 1
        except Exception as exc:
            print(f"[FAIL] {rel}: {exc}", file=sys.stderr)
            fail_count += 1

    print(f"构建完成：成功 {ok_count} / 失败 {fail_count} / 跳过 {skip_count}")
    return 1 if fail_count > 0 else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="swipe-review",
        description="Swipe-Review unified CLI: render, lint, build, map, schema, and check-update.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"swipe-review {SKILL_VERSION}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # render
    p_render = sub.add_parser("render", help="Render a single study JSON file to interactive HTML")
    p_render.add_argument("source", type=Path, help="Input JSON file")
    p_render.add_argument("output", type=Path, help="Output HTML file")
    p_render.add_argument("--kind", choices=list(_STUDY_KINDS), default=None, help="Override document kind")
    p_render.add_argument(
        "--layout",
        choices=["swipe", "classic"],
        default="swipe",
        help="Layout for daily lessons (default: swipe)",
    )
    p_render.add_argument("--no-lint", action="store_true", help="Skip static lint checks")
    p_render.add_argument("--auto-fix", action="store_true", help="Auto-fix safe cloze/math issues before rendering")
    p_render.add_argument("--write-fix", action="store_true", help="Write auto-fixed JSON back to source file")
    p_render.add_argument("--strict", action="store_true", help="Treat lint warnings as errors")
    p_render.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run lint")
    p_render.add_argument(
        "--inline-katex",
        type=Path,
        default=None,
        help="Local KaTeX dist directory to inline CSS/JS/fonts for 100%% offline HTML",
    )
    p_render.set_defaults(func=_cmd_render)

    # lint
    p_lint = sub.add_parser("lint", help="Statically lint Swipe-Review JSON/HTML files")
    p_lint.add_argument("targets", nargs="+", type=Path, help="One or more .json or .html files")
    p_lint.add_argument("--kind", choices=list(_ALL_SCHEMA_KINDS), default=None, help="Explicit document kind")
    p_lint.add_argument("--fix", action="store_true", help="Auto-fix safe JSON issues in place")
    p_lint.add_argument("--dry-run", action="store_true", help="With --fix, preview fixes without writing")
    p_lint.add_argument("--diff", action="store_true", help="With --fix, print unified diff")
    p_lint.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    p_lint.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run")
    p_lint.add_argument("--json", action="store_true", help="Output structured JSON report")
    p_lint.add_argument("--katex-path", default=None, help="Explicit local KaTeX module path")
    p_lint.add_argument("-v", "--verbose", action="store_true", help="Always print KaTeX dry-run status")
    p_lint.set_defaults(func=_cmd_lint)

    # map
    p_map = sub.add_parser("map", help="Render a summary-map JSON file to SVG (and optional PNG)")
    p_map.add_argument("source", nargs="?", type=Path, help="Input summary-map JSON file")
    p_map.add_argument("output", nargs="?", type=Path, help="Output SVG file")
    p_map.add_argument(
        "--png",
        nargs="?",
        const="__AUTO__",
        default=None,
        help="Also export PNG (optional path; defaults to output path with .png suffix; requires Pillow)",
    )
    p_map.add_argument(
        "--theme",
        choices=["light", "dark", "auto"],
        default="light",
        help="Color theme: light (default), dark, or auto",
    )
    p_map.add_argument(
        "--palette",
        choices=list(PALETTE_IDS),
        default="forest",
        help="Color palette (default: forest)",
    )
    p_map.add_argument("--font", type=Path, default=None, help="Regular font path for PNG output")
    p_map.add_argument("--bold-font", type=Path, default=None, help="Bold font path for PNG output")
    p_map.add_argument("--schema", action="store_true", help="Print sample summary-map JSON schema and exit")
    p_map.set_defaults(func=_cmd_map)

    # schema
    p_schema = sub.add_parser("schema", help="Print sample JSON schema for a document kind")
    p_schema.add_argument("kind", choices=list(_ALL_SCHEMA_KINDS), help="Document kind")
    p_schema.set_defaults(func=_cmd_schema)

    # check-update
    p_upd = sub.add_parser("check-update", help="Check whether a newer Swipe-Review Skill version is available")
    p_upd.add_argument("--force", action="store_true", help="Bypass cooldown cache and check now")
    p_upd.add_argument("--json", action="store_true", help="Output result as JSON")
    p_upd.add_argument("--cache", "--cache-file", dest="cache", type=Path, default=None, help="Custom cache file path")
    p_upd.add_argument("--no-cache", action="store_true", help="Do not read or write cache")
    p_upd.add_argument("--verbose", action="store_true", help="Print status even when up to date")
    p_upd.add_argument("--interval-hours", type=float, default=None, help="Cooldown interval in hours")
    p_upd.add_argument("--timeout", type=float, default=None, help="HTTP timeout in seconds")
    p_upd.set_defaults(func=_cmd_check_update)

    # build
    p_build = sub.add_parser("build", help="Batch-render all Swipe-Review JSON files in a subject directory")
    p_build.add_argument("subject_dir", type=Path, help="Subject directory to scan recursively")
    p_build.add_argument("--out-dir", type=Path, default=None, help="Output directory (defaults to alongside JSON)")
    p_build.add_argument(
        "--layout",
        choices=["swipe", "classic"],
        default="swipe",
        help="Layout for daily lessons (default: swipe)",
    )
    p_build.add_argument("--strict", action="store_true", help="Treat lint warnings as errors")
    p_build.add_argument("--no-lint", action="store_true", help="Skip static lint checks")
    p_build.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run")
    p_build.add_argument("--auto-fix", action="store_true", help="Auto-fix safe cloze/math issues")
    p_build.add_argument("--write-fix", action="store_true", help="Write auto-fixed JSON back to source files")
    p_build.add_argument(
        "--inline-katex",
        type=Path,
        default=None,
        help="Local KaTeX dist directory to inline CSS/JS/fonts",
    )
    p_build.add_argument(
        "--theme",
        choices=["light", "dark", "auto"],
        default="light",
        help="Theme for summary-map SVG outputs (default: light)",
    )
    p_build.add_argument(
        "--palette",
        choices=list(PALETTE_IDS),
        default="forest",
        help="Palette for summary-map SVG outputs (default: forest)",
    )
    p_build.set_defaults(func=_cmd_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
