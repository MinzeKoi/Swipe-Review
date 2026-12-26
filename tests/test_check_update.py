"""Unit tests for scripts/check_update.py (version sync, ETag/304, cooldown refresh, offline degradation)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import ROOT, SCRIPTS_DIR  # noqa: E402
import check_update  # noqa: E402
import render_study_html as study  # noqa: E402


class TestCheckUpdate(unittest.TestCase):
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

    # ── v1.2 new tests (#45) ──────────────────────────────────────────────────

    def test_etag_cached_and_304_not_modified_preserves_release_info(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_root = tmp_path / "skill"
            fake_root.mkdir()
            (fake_root / "VERSION").write_text("1.1.0\n", encoding="utf-8")
            cache_file = tmp_path / "cache.json"

            seen_etags: list[str | None] = []
            seen_local_vers: list[str | None] = []

            def etag_fetcher(
                url: str,
                timeout: float,
                accept: str,
                *,
                etag: str | None = None,
                local_version: str | None = None,
            ) -> tuple[int, str, str | None]:
                seen_etags.append(etag)
                seen_local_vers.append(local_version)
                if etag == 'W/"rel-120"':
                    return 304, "", None
                return (
                    200,
                    json.dumps(
                        {
                            "tag_name": "v1.2.0",
                            "body": "- 统一 CLI\n- 离线 KaTeX 支持",
                            "html_url": "https://github.com/MinzeKoi/Swipe-Review/releases/tag/v1.2.0",
                            "published_at": "2026-12-26T00:00:00Z",
                        },
                        ensure_ascii=False,
                    ),
                    'W/"rel-120"',
                )

            r1 = check_update.check_for_updates(
                root=fake_root,
                cache_path=cache_file,
                now_ts=10_000.0,
                fetcher=etag_fetcher,
            )
            self.assertEqual(r1["status"], "update_available")
            self.assertEqual(r1["latest_version"], "1.2.0")
            self.assertEqual(r1["published_at"], "2026-12-26T00:00:00Z")
            self.assertEqual(seen_etags, [None])
            self.assertEqual(seen_local_vers, ["1.1.0"])

            cached_raw = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(cached_raw["etag"], 'W/"rel-120"')

            # After 24h cooldown expires, conditional request sends cached ETag and preserves data on 304
            r2 = check_update.check_for_updates(
                root=fake_root,
                cache_path=cache_file,
                now_ts=10_000.0 + 25 * 3600.0,
                fetcher=etag_fetcher,
            )
            self.assertEqual(seen_etags, [None, 'W/"rel-120"'])
            self.assertEqual(r2["status"], "update_available")
            self.assertEqual(r2["latest_version"], "1.2.0")
            self.assertIn("统一 CLI", r2["summary"])
            self.assertEqual(r2["url"], "https://github.com/MinzeKoi/Swipe-Review/releases/tag/v1.2.0")
            self.assertEqual(r2["published_at"], "2026-12-26T00:00:00Z")
            # ETag preserved in refreshed cache
            cached_after = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(cached_after["etag"], 'W/"rel-120"')
            self.assertEqual(cached_after["checked_at"], 10_000.0 + 25 * 3600.0)

    def test_http_get_sends_if_none_match_and_avoids_redundant_version_reads(self) -> None:
        captured_reqs: list[object] = []

        class _FakeResp:
            status = 200
            headers = {"ETag": '"etag-xyz"'}

            def read(self) -> bytes:
                return b'{"tag_name":"v1.2.0"}'

            def __enter__(self) -> _FakeResp:
                return self

            def __exit__(self, *_exc: object) -> bool:
                return False

        def fake_urlopen(req: object, timeout: float = 3.0) -> _FakeResp:
            captured_reqs.append(req)
            return _FakeResp()

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen), mock.patch.object(
            check_update, "load_local_version", side_effect=AssertionError("Should not re-read VERSION on HTTP call")
        ):
            status, body, resp_etag = check_update._http_get(
                check_update.RELEASES_API_URL,
                2.0,
                "application/vnd.github+json",
                etag='"prev-etag"',
                local_version="1.2.0",
            )
        self.assertEqual(status, 200)
        self.assertIn("v1.2.0", body)
        self.assertEqual(resp_etag, '"etag-xyz"')
        self.assertEqual(len(captured_reqs), 1)
        req_headers = {k.lower(): v for k, v in captured_reqs[0].header_items()}  # type: ignore[attr-defined]
        self.assertEqual(req_headers.get("if-none-match"), '"prev-etag"')
        self.assertEqual(req_headers.get("user-agent"), "Swipe-Review/1.2.0")

        # Non-HTTPS URL rejected
        with self.assertRaises(ValueError):
            check_update._http_get("http://example.com", 1.0, "text/plain", local_version="1.2.0")

    def test_local_version_upgrade_during_cooldown_refreshes_to_up_to_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_root = tmp_path / "skill"
            fake_root.mkdir()
            (fake_root / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            cache_file = tmp_path / "cache.json"
            calls = 0

            def fetcher(url: str, timeout: float, accept: str) -> tuple[int, str, str | None]:
                nonlocal calls
                calls += 1
                return 200, json.dumps({"tag_name": "v1.2.0", "body": "new"}), '"e1"'

            r1 = check_update.check_for_updates(
                root=fake_root, cache_path=cache_file, now_ts=1000.0, fetcher=fetcher
            )
            self.assertEqual(r1["status"], "update_available")
            self.assertEqual(calls, 1)

            # User upgrades local VERSION to 1.2.0 within 24h cooldown
            (fake_root / "VERSION").write_text("1.2.0\n", encoding="utf-8")
            r2 = check_update.check_for_updates(
                root=fake_root, cache_path=cache_file, now_ts=1000.0 + 120.0, fetcher=fetcher
            )
            self.assertEqual(r2["status"], "up_to_date")
            self.assertFalse(r2["update_available"])
            self.assertEqual(r2["local_version"], "1.2.0")
            self.assertEqual(r2["latest_version"], "1.2.0")
            self.assertEqual(calls, 1, "Status refresh on local upgrade must not trigger HTTP call")

            # Cache file itself was refreshed with new local_version & status
            persisted = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(persisted["local_version"], "1.2.0")
            self.assertEqual(persisted["status"], "up_to_date")

            # Subsequent call in cooldown returns normal cooldown
            r3 = check_update.check_for_updates(
                root=fake_root, cache_path=cache_file, now_ts=1000.0 + 240.0, fetcher=fetcher
            )
            self.assertEqual(r3["status"], "cooldown")
            self.assertEqual(calls, 1)

    def test_corrupt_cache_recovery_and_timeout_offline_degradation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_root = tmp_path / "skill"
            fake_root.mkdir()
            (fake_root / "VERSION").write_text("1.1.0\n", encoding="utf-8")

            # Corrupt JSON cache recovers gracefully
            corrupt_cache = tmp_path / "corrupt.json"
            corrupt_cache.write_text("{broken json!!!", encoding="utf-8")
            res = check_update.check_for_updates(
                root=fake_root,
                cache_path=corrupt_cache,
                now_ts=5000.0,
                fetcher=lambda u, t, a: (200, json.dumps({"tag_name": "v1.1.0"})),
            )
            self.assertEqual(res["status"], "up_to_date")
            self.assertEqual(json.loads(corrupt_cache.read_text(encoding="utf-8"))["status"], "up_to_date")

            # Non-dict JSON cache also recovers gracefully
            list_cache = tmp_path / "list.json"
            list_cache.write_text("[1, 2, 3]", encoding="utf-8")
            res_list = check_update.check_for_updates(
                root=fake_root,
                cache_path=list_cache,
                now_ts=6000.0,
                fetcher=lambda u, t, a: (200, json.dumps({"tag_name": "v1.1.0"})),
            )
            self.assertEqual(res_list["status"], "up_to_date")

            # Timeout error degrades cleanly to skipped
            def timeout_fetcher(url: str, timeout: float, accept: str) -> tuple[int, str]:
                raise TimeoutError("timed out")

            res_to = check_update.check_for_updates(
                root=fake_root,
                cache_path=tmp_path / "to.json",
                now_ts=7000.0,
                fetcher=timeout_fetcher,
            )
            self.assertEqual(res_to["status"], "skipped")
            self.assertFalse(res_to["update_available"])
            self.assertEqual(check_update.format_result_text(res_to), "")
            self.assertIn("静默跳过", check_update.format_result_text(res_to, verbose=True))


if __name__ == "__main__":
    unittest.main()
