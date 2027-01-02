"""Shared CLI render + lint + auto-fix pipeline for Swipe-Review renderers."""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from typing import Any, Callable


def run_render_pipeline(
    source: Path,
    output: Path,
    *,
    render_fn: Callable[..., tuple[str, str]],
    kind: str | None = None,
    no_lint: bool = False,
    auto_fix: bool = False,
    write_fix: bool = False,
    strict: bool = False,
    no_katex: bool = False,
    inline_katex_dir: Path | None = None,
) -> None:
    """Load JSON, optionally auto-fix & lint, render HTML, lint output, and write file."""
    try:
        raw_text = source.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SystemExit(f"Failed to read source file {source}: {exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {source}: {exc}") from exc

    effective_kind = kind or (data.get("kind") if isinstance(data, dict) else None)
    if not effective_kind:
        raise SystemExit("Document kind missing: supply --kind or top-level 'kind' field in JSON")

    scripts_dir = str(Path(__file__).resolve().parent.parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import lint_study  # noqa: E402

    if auto_fix or write_fix:
        data, fixes = lint_study.fix_json_data(data)
        if fixes:
            for fx in fixes:
                print(f"[auto-fix] {fx}", file=sys.stderr)
            if write_fix:
                source.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print(f"[auto-fix] 已写回源文件: {source}", file=sys.stderr)
            else:
                print(
                    "[auto-fix] 仅在内存中修复（原文件未修改；加 --write-fix 可写回）",
                    file=sys.stderr,
                )

    check_katex = not no_katex
    json_issues = (
        []
        if no_lint
        else lint_study.lint_json_data(data, kind=effective_kind, check_katex=check_katex)
    )
    if any(i.severity == "error" for i in json_issues):
        print(lint_study.format_issues(json_issues, str(source)), file=sys.stderr)
        raise SystemExit(1)

    sig = inspect.signature(render_fn)
    if "inline_katex_dir" in sig.parameters:
        rendered, label = render_fn(data, effective_kind, inline_katex_dir=inline_katex_dir)
    else:
        rendered, label = render_fn(data, effective_kind)

    html_issues = [] if no_lint else lint_study.lint_html(rendered, check_katex=check_katex)
    all_issues = json_issues + html_issues
    if all_issues:
        print(lint_study.format_issues(all_issues, str(source)), file=sys.stderr)
        has_error = any(i.severity == "error" for i in all_issues)
        has_warning = any(i.severity == "warning" for i in all_issues)
        if has_error or (strict and has_warning):
            raise SystemExit(1)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"Rendered {output} ({label})")
