#!/usr/bin/env python3
"""Synchronize and validate Swipe-Review version numbers across all repository files.

Single source of truth: `VERSION`.
Synchronized targets:
  1. VERSION
  2. SKILL.md (frontmatter `version: "X.Y.Z"`)
  3. scripts/_shared/palettes.py (`_DEFAULT_SKILL_VERSION = "X.Y.Z"`)
  4. scripts/check_update.py (`DEFAULT_VERSION = "X.Y.Z"`)
  5. pyproject.toml (`version = "X.Y.Z"` under `[project]`)
  6. site/index.html (optional version badge `data-skill-version="X.Y.Z"` / `vX.Y.Z`)
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _shared.palettes import _VERSION_RE  # noqa: E402

_SKILL_MD_RE = re.compile(r'(?m)^(\s*version:\s*")([^"]+)("\s*)$')
_PALETTES_RE = re.compile(r'(?m)^(_DEFAULT_SKILL_VERSION\s*=\s*")([^"]+)("\s*)$')
_CHECK_UPDATE_RE = re.compile(r'(?m)^(DEFAULT_VERSION\s*=\s*")([^"]+)("\s*)$')
_PYPROJECT_RE = re.compile(r'(?ms)(^\[project\]\s*.*?^version\s*=\s*")([^"]+)(")')
_SITE_BADGE_RE = re.compile(
    r'(<span\b[^>]*\bdata-skill-version=")([^"]+)("[^>]*>v?)([^<]+)(</span>)'
)


def _normalize_semver(raw: str) -> str:
    cleaned = raw.strip()
    if not _VERSION_RE.match(cleaned):
        raise ValueError(f"无效的 SemVer 版本号：{raw!r}（示例：1.2.0 或 v1.2.0）")
    return cleaned[1:] if cleaned.startswith(("v", "V")) else cleaned


def _repo_root(custom_root: Path | None = None) -> Path:
    return custom_root.resolve() if custom_root is not None else Path(__file__).resolve().parent.parent


def _read_versions(root: Path) -> list[tuple[str, str | None, bool]]:
    """Return list of (rel_path, detected_version_or_none, is_optional)."""
    results: list[tuple[str, str | None, bool]] = []

    version_path = root / "VERSION"
    if version_path.exists():
        raw = version_path.read_text(encoding="utf-8").strip()
        results.append(("VERSION", raw if _VERSION_RE.match(raw) else f"INVALID({raw!r})", False))
    else:
        results.append(("VERSION", None, False))

    pattern_specs: list[tuple[str, re.Pattern[str], int, bool]] = [
        ("SKILL.md", _SKILL_MD_RE, 2, False),
        ("scripts/_shared/palettes.py", _PALETTES_RE, 2, False),
        ("scripts/check_update.py", _CHECK_UPDATE_RE, 2, False),
        ("pyproject.toml", _PYPROJECT_RE, 2, False),
    ]
    for rel, rx, group_idx, optional in pattern_specs:
        fp = root / rel
        if not fp.exists():
            results.append((rel, None, optional))
            continue
        m = rx.search(fp.read_text(encoding="utf-8"))
        results.append((rel, m.group(group_idx) if m else None, optional))

    site_fp = root / "site/index.html"
    if site_fp.exists():
        m = _SITE_BADGE_RE.search(site_fp.read_text(encoding="utf-8"))
        if m:
            attr_ver = m.group(2).strip()
            text_ver = m.group(4).strip()
            if attr_ver == text_ver:
                results.append(("site/index.html", attr_ver, True))
            else:
                results.append(("site/index.html", f"MISMATCH({attr_ver!r}!={text_ver!r})", True))
        else:
            results.append(("site/index.html", None, True))
    return results


def check_versions(root: Path) -> int:
    rows = _read_versions(root)
    canonical = rows[0][1]
    if not canonical or canonical.startswith("INVALID(") or not _VERSION_RE.match(canonical):
        print(f"[ERROR] VERSION 文件缺失或格式无效：{canonical}", file=sys.stderr)
        return 1
    expected = _normalize_semver(canonical)

    mismatches: list[str] = []
    for rel, found, optional in rows:
        if found is None:
            if optional:
                print(f"[SKIP] {rel}: 未配置版本徽章（可选）")
            else:
                print(f"[FAIL] {rel}: 未找到版本号标记", file=sys.stderr)
                mismatches.append(rel)
        elif found == expected:
            print(f"[OK]   {rel}: {found}")
        else:
            print(f"[FAIL] {rel}: 期望 {expected}，实际 {found}", file=sys.stderr)
            mismatches.append(rel)

    if mismatches:
        print(f"\n版本不同步（{len(mismatches)} 处）：{', '.join(mismatches)}", file=sys.stderr)
        return 1
    print(f"\n所有版本位置已同步：v{expected}")
    return 0


def bump_versions(root: Path, new_version: str, *, dry_run: bool = False) -> int:
    target = _normalize_semver(new_version)
    planned: list[tuple[Path, str, str, str]] = []  # (path, rel, old_ver, new_content)

    # 1. VERSION
    v_path = root / "VERSION"
    if not v_path.exists():
        print("[ERROR] 缺少 VERSION 文件", file=sys.stderr)
        return 1
    old_v = v_path.read_text(encoding="utf-8").strip()
    planned.append((v_path, "VERSION", old_v, f"{target}\n"))

    # 2–5. Required text files
    required_specs: list[tuple[str, re.Pattern[str]]] = [
        ("SKILL.md", _SKILL_MD_RE),
        ("scripts/_shared/palettes.py", _PALETTES_RE),
        ("scripts/check_update.py", _CHECK_UPDATE_RE),
        ("pyproject.toml", _PYPROJECT_RE),
    ]
    for rel, rx in required_specs:
        fp = root / rel
        if not fp.exists():
            print(f"[ERROR] 缺少必需文件：{rel}", file=sys.stderr)
            return 1
        text = fp.read_text(encoding="utf-8")
        m = rx.search(text)
        if not m:
            print(f"[ERROR] 在 {rel} 中未匹配到版本号字段，已中止更新。", file=sys.stderr)
            return 1
        old_ver = m.group(2)
        updated, count = rx.subn(rf"\g<1>{target}\g<3>", text, count=1)
        if count != 1:
            print(f"[ERROR] 无法唯一替换 {rel} 中的版本号，已中止更新。", file=sys.stderr)
            return 1
        planned.append((fp, rel, old_ver, updated))

    # 6. Optional site/index.html version badge
    site_fp = root / "site/index.html"
    if site_fp.exists():
        site_text = site_fp.read_text(encoding="utf-8")
        m = _SITE_BADGE_RE.search(site_text)
        if m:
            old_ver = m.group(2)
            updated_site, count = _SITE_BADGE_RE.subn(
                rf"\g<1>{target}\g<3>{target}\g<5>",
                site_text,
                count=1,
            )
            if count == 1:
                planned.append((site_fp, "site/index.html", old_ver, updated_site))

    mode_tag = "[DRY-RUN]" if dry_run else "[UPDATED]"
    for fp, rel, old_ver, new_text in planned:
        if not dry_run:
            fp.write_text(new_text, encoding="utf-8")
        print(f"{mode_tag} {rel}: {old_ver} -> {target}")

    if dry_run:
        print(f"\n预览完成（未写入文件）：目标版本 v{target}")
    else:
        print(f"\n已原子同步 {len(planned)} 处版本标识至 v{target}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check or atomically bump Swipe-Review SemVer across all version locations."
    )
    parser.add_argument("version", nargs="?", help="New SemVer version (e.g. 1.2.0 or v1.2.0)")
    parser.add_argument("--check", action="store_true", help="Verify all version locations are synchronized")
    parser.add_argument("--dry-run", action="store_true", help="Preview updates without modifying files")
    parser.add_argument("--root", type=Path, default=None, help="Repository root directory (defaults to auto)")
    args = parser.parse_args(argv)

    root = _repo_root(args.root)
    if args.check:
        if args.version:
            parser.error("--check cannot be combined with a target version argument")
        return check_versions(root)

    if not args.version:
        parser.error("Provide a SemVer version (e.g. 1.2.0) or pass --check")

    try:
        return bump_versions(root, args.version, dry_run=args.dry_run)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
