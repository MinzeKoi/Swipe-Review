#!/usr/bin/env python3
"""Lightweight, zero-dependency update checker for Swipe-Review Skill.

Checks the local VERSION against the latest GitHub Release of
MinzeKoi/Swipe-Review (falling back to main branch VERSION when no Release
exists yet), caches results to avoid repeated requests, and fails silently
when offline so normal study sessions are never blocked.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

REPO_SLUG = "MinzeKoi/Swipe-Review"
REPO_URL = f"https://github.com/{REPO_SLUG}"
RELEASES_API_URL = f"https://api.github.com/repos/{REPO_SLUG}/releases/latest"
RAW_VERSION_URL = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/VERSION"
COMMITS_API_URL = f"https://api.github.com/repos/{REPO_SLUG}/commits/main"
DEFAULT_VERSION = "1.1.0"
DEFAULT_INTERVAL_HOURS = 24.0
DEFAULT_TIMEOUT_SEC = 3.0
ERROR_RETRY_CAP_SEC = 3600.0
OPT_OUT_ENV = "SWIPE_REVIEW_NO_UPDATE_CHECK"
SUMMARY_MAX_CHARS = 240

SEMVER_RE = re.compile(
    r"^[vV]?(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)"
    r"(?:-(?P<prerelease>[0-9A-Za-z.-]+))?"
    r"(?:\+[0-9A-Za-z.-]+)?$"
)


def _skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load_local_version(root: Path | None = None) -> str:
    base = root if root is not None else _skill_root()
    version_file = base / "VERSION"
    try:
        raw = version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT_VERSION
    return raw if parse_version(raw) is not None else DEFAULT_VERSION


def parse_version(raw: str | None) -> tuple[int, int, int, tuple[tuple[int, int | str], ...]] | None:
    if not isinstance(raw, str):
        return None
    m = SEMVER_RE.match(raw.strip())
    if not m:
        return None
    major, minor, patch = int(m.group("major")), int(m.group("minor")), int(m.group("patch"))
    pre_raw = m.group("prerelease")
    pre_parts: list[tuple[int, int | str]] = []
    if pre_raw:
        for ident in pre_raw.split("."):
            if ident.isdigit():
                pre_parts.append((0, int(ident)))
            else:
                pre_parts.append((1, ident))
    return (major, minor, patch, tuple(pre_parts))


def normalize_version(raw: str) -> str:
    cleaned = raw.strip()
    return cleaned[1:] if cleaned.startswith(("v", "V")) else cleaned


def compare_versions(a: str, b: str) -> int | None:
    pa = parse_version(a)
    pb = parse_version(b)
    if pa is None or pb is None:
        return None
    core_a, pre_a = pa[:3], pa[3]
    core_b, pre_b = pb[:3], pb[3]
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if not pre_a and not pre_b:
        return 0
    if not pre_a:
        return 1
    if not pre_b:
        return -1
    for ia, ib in zip(pre_a, pre_b):
        if ia == ib:
            continue
        if ia[0] != ib[0]:
            return -1 if ia[0] < ib[0] else 1
        return -1 if ia[1] < ib[1] else 1
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


def is_newer_version(remote: str, local: str) -> bool:
    cmp_val = compare_versions(remote, local)
    return cmp_val == 1


def default_cache_path() -> Path:
    xdg = os.environ.get("XDG_CACHE_HOME", "").strip()
    base = Path(xdg) if xdg else (Path.home() / ".cache")
    return base / "swipe-review" / "update-check.json"


def _is_opted_out(env_val: str | None = None) -> bool:
    raw = os.environ.get(OPT_OUT_ENV, "") if env_val is None else env_val
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _clean_summary(text: str | None) -> str:
    if not isinstance(text, str):
        return ""
    lines = [re.sub(r"\s+", " ", line).strip(" -*#\t") for line in text.splitlines()]
    compact = "；".join(ln for ln in lines if ln)
    if len(compact) > SUMMARY_MAX_CHARS:
        return compact[: SUMMARY_MAX_CHARS - 1].rstrip() + "…"
    return compact


def _safe_repo_url(url: str | None, fallback: str) -> str:
    if isinstance(url, str) and url.startswith(REPO_URL):
        return url
    return fallback


def _http_get(url: str, timeout: float, accept: str) -> tuple[int, str]:
    if not url.startswith("https://"):
        raise ValueError("Only HTTPS URLs are permitted")
    req = urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": f"Swipe-Review/{load_local_version()}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            body = resp.read().decode("utf-8", errors="replace")
            return status, body
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""


def _read_cache(cache_path: Path | None) -> dict[str, Any] | None:
    if cache_path is None:
        return None
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_cache(cache_path: Path | None, payload: dict[str, Any]) -> None:
    if cache_path is None:
        return
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        return


def _build_update_hint(root: Path) -> str:
    agent_tip = "直接告诉你的 AI Agent「帮我更新 Swipe-Review Skill 到最新版」"
    if (root / ".git").exists():
        return f"{agent_tip}，或在 Skill 仓库目录执行：git pull --ff-only"
    return f"{agent_tip}，或前往 {REPO_URL}/releases 下载最新版覆盖更新（也可改用 git clone 安装）"


def _fetch_remote_release_or_version(
    fetcher: Callable[[str, float, str], tuple[int, str]],
    timeout: float,
    local_version: str,
) -> dict[str, Any] | None:
    # 1. Prefer GitHub Releases latest endpoint
    try:
        code, body = fetcher(RELEASES_API_URL, timeout, "application/vnd.github+json")
    except Exception:
        return None

    if code == 200 and body:
        try:
            rel = json.loads(body)
        except json.JSONDecodeError:
            return None
        if isinstance(rel, dict):
            tag = str(rel.get("tag_name") or "").strip()
            if parse_version(tag) is not None:
                latest = normalize_version(tag)
                summary = _clean_summary(rel.get("body") or rel.get("name") or "")
                url = _safe_repo_url(rel.get("html_url"), f"{REPO_URL}/releases")
                return {
                    "latest_version": latest,
                    "summary": summary,
                    "url": url,
                    "source": "github_release",
                }
        return None

    # Fall back to raw main VERSION when no Release exists yet (404)
    # or when GitHub REST API is rate-limited (403 / 429).
    if code not in (403, 404, 429):
        return None

    try:
        ver_code, ver_body = fetcher(RAW_VERSION_URL, timeout, "text/plain")
    except Exception:
        return None
    if ver_code != 200 or parse_version(ver_body.strip()) is None:
        return None

    latest = normalize_version(ver_body.strip())
    summary = ""
    if code == 404 and is_newer_version(latest, local_version):
        try:
            c_code, c_body = fetcher(COMMITS_API_URL, timeout, "application/vnd.github+json")
            if c_code == 200 and c_body:
                c_data = json.loads(c_body)
                if isinstance(c_data, dict):
                    msg = str(((c_data.get("commit") or {}).get("message")) or "")
                    first_line = msg.splitlines()[0] if msg else ""
                    summary = _clean_summary(first_line)
        except Exception:
            summary = ""

    detail_url = f"{REPO_URL}/commits/main" if code == 404 else f"{REPO_URL}/releases/latest"
    return {
        "latest_version": latest,
        "summary": summary or "检测到远程版本已更新，建议查看更新记录。",
        "url": detail_url,
        "source": "raw_version",
    }


def check_for_updates(
    *,
    local_version: str | None = None,
    root: Path | None = None,
    cache_path: Path | None = None,
    use_cache: bool = True,
    force: bool = False,
    interval_hours: float = DEFAULT_INTERVAL_HOURS,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    now_ts: float | None = None,
    fetcher: Callable[[str, float, str], tuple[int, str]] | None = None,
    opt_out: bool | None = None,
) -> dict[str, Any]:
    skill_root = root if root is not None else _skill_root()
    current = normalize_version(local_version) if local_version and parse_version(local_version) else load_local_version(skill_root)
    now = time.time() if now_ts is None else float(now_ts)
    interval_sec = max(0.0, float(interval_hours) * 3600.0)
    resolved_cache = (cache_path if cache_path is not None else default_cache_path()) if use_cache else None
    update_hint = _build_update_hint(skill_root)

    if _is_opted_out() if opt_out is None else opt_out:
        return {
            "status": "disabled",
            "local_version": current,
            "latest_version": None,
            "summary": "",
            "url": REPO_URL,
            "update_command": update_hint,
            "source": None,
            "checked_at": None,
        }

    if use_cache and not force:
        cached = _read_cache(resolved_cache)
        if cached:
            checked_at = cached.get("checked_at")
            cached_status = cached.get("status")
            if isinstance(checked_at, (int, float)):
                cooldown = min(interval_sec, ERROR_RETRY_CAP_SEC) if cached_status == "skipped" else interval_sec
                if (now - float(checked_at)) < cooldown:
                    cached_latest = cached.get("latest_version")
                    if isinstance(cached_latest, str) and parse_version(cached_latest) is None:
                        cached_latest = None
                    return {
                        "status": "cooldown",
                        "local_version": current,
                        "latest_version": cached_latest,
                        "summary": str(cached.get("summary") or ""),
                        "url": _safe_repo_url(cached.get("url"), REPO_URL),
                        "update_command": update_hint,
                        "source": cached.get("source"),
                        "checked_at": float(checked_at),
                    }

    remote = _fetch_remote_release_or_version(fetcher or _http_get, timeout, current)
    if remote is None:
        result = {
            "status": "skipped",
            "local_version": current,
            "latest_version": None,
            "summary": "",
            "url": REPO_URL,
            "update_command": update_hint,
            "source": None,
            "checked_at": now,
        }
        _write_cache(resolved_cache, {
            "checked_at": now,
            "status": "skipped",
            "local_version": current,
            "latest_version": None,
            "summary": "",
            "url": REPO_URL,
            "source": None,
        })
        return result

    latest = remote["latest_version"]
    status = "update_available" if is_newer_version(latest, current) else "up_to_date"
    result = {
        "status": status,
        "local_version": current,
        "latest_version": latest,
        "summary": remote["summary"],
        "url": remote["url"],
        "update_command": update_hint,
        "source": remote["source"],
        "checked_at": now,
    }
    _write_cache(resolved_cache, {
        "checked_at": now,
        "status": status,
        "local_version": current,
        "latest_version": latest,
        "summary": remote["summary"],
        "url": remote["url"],
        "source": remote["source"],
    })
    return result


def format_result_text(result: dict[str, Any], *, verbose: bool = False) -> str:
    status = result.get("status")
    local_v = result.get("local_version") or DEFAULT_VERSION
    latest_v = result.get("latest_version")
    if status == "update_available" and latest_v:
        lines = [f"发现 Swipe-Review 新版本：v{local_v} → v{latest_v}"]
        summary = str(result.get("summary") or "").strip()
        if summary:
            lines.append(f"更新摘要：{summary}")
        lines.append(f"更新方式：{result.get('update_command') or f'前往 {REPO_URL} 更新'}")
        lines.append(f"查看详情：{result.get('url') or REPO_URL}")
        lines.append(f"（可设置 {OPT_OUT_ENV}=1 关闭自动检查）")
        return "\n".join(lines)
    if not verbose:
        return ""
    if status == "up_to_date":
        return f"Swipe-Review 已是最新版本（v{local_v}）。"
    if status == "cooldown":
        return f"Swipe-Review 近期已检查过更新（本地 v{local_v}），跳过本次请求。"
    if status == "disabled":
        return f"已通过 {OPT_OUT_ENV} 关闭自动检查更新。"
    return f"暂无法连接更新源，已静默跳过（本地 v{local_v}）。"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check whether a newer version of Swipe-Review Skill is available."
    )
    parser.add_argument("--json", action="store_true", help="Output result as JSON")
    parser.add_argument("--force", action="store_true", help="Bypass cooldown cache and check now")
    parser.add_argument("--no-cache", action="store_true", help="Do not read or write update-check cache")
    parser.add_argument("--verbose", action="store_true", help="Print status even when no update is available")
    parser.add_argument("--interval-hours", type=float, default=DEFAULT_INTERVAL_HOURS, help="Cooldown interval in hours (default: 24)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SEC, help="HTTP timeout in seconds (default: 3.0)")
    parser.add_argument("--cache-file", type=Path, default=None, help="Custom cache file path")
    parser.add_argument("--local-version", default=None, help="Override local version for testing")
    args = parser.parse_args(argv)

    try:
        result = check_for_updates(
            local_version=args.local_version,
            cache_path=args.cache_file,
            use_cache=not args.no_cache,
            force=args.force,
            interval_hours=args.interval_hours,
            timeout=args.timeout,
        )
    except Exception:
        result = {
            "status": "skipped",
            "local_version": load_local_version(),
            "latest_version": None,
            "summary": "",
            "url": REPO_URL,
            "update_command": _build_update_hint(_skill_root()),
            "source": None,
            "checked_at": None,
        }

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        msg = format_result_text(result, verbose=args.verbose)
        if msg:
            print(msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
