"""Unit tests for scripts/render_summary_map.py (4-7 branches, wrapping, themes, palettes, fonts, CLI)."""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from _helpers import SCRIPTS_DIR, load_example  # noqa: E402
import lint_study  # noqa: E402
import render_summary_map as smap  # noqa: E402
from _shared.palettes import PALETTE_IDS  # noqa: E402


def _make_map_data(n_branches: int, sides: list[str | None] | None = None) -> dict:
    base = copy.deepcopy(smap.SUMMARY_MAP_SCHEMA)
    branches = []
    cats = ["基础", "方法", "检验", "辨析", "综合", "应用", "拓展"]
    for idx in range(n_branches):
        br = {
            "category": cats[idx % len(cats)],
            "title": f"知识点分支 {idx + 1}",
            "rule": f"核心规则 {idx + 1}：先核对前提条件",
            "detail": f"补充说明 {idx + 1}",
            "check": f"快检问题 {idx + 1}？",
            "check_fix": f"核对要点 {idx + 1}",
        }
        if sides is not None and sides[idx] is not None:
            br["side"] = sides[idx]
        if idx == 0:
            br["error"] = {
                "number": 1,
                "label": "示例错题",
                "mistake": "遗漏隐含约束",
                "fix": "订正：逐项列出所有限制",
            }
        branches.append(br)
    base["branches"] = branches
    base["error_count"] = 1
    return base


class TestRenderSummaryMap(unittest.TestCase):
    def test_branch_counts_four_to_seven_balanced_and_unbalanced(self) -> None:
        cases = [
            (4, ["left", "left", "right", "right"]),
            (5, ["left", "left", "left", "right", "right"]),
            (5, [None, None, None, None, None]),  # auto-balanced
            (6, ["left", "left", "left", "right", "right", "right"]),
            (6, ["left", "right", "right", "right", "right", "right"]),  # unbalanced 1 vs 5
            (7, ["left", "left", "left", "left", "right", "right", "right"]),
            (7, [None] * 7),  # auto-balanced 4 vs 3
        ]
        for count, sides in cases:
            with self.subTest(count=count, sides=sides):
                data = _make_map_data(count, sides)
                svg = smap.make_svg(data, theme="light", palette="forest")
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                # Verify all branch titles appear and connectors match branch count
                for idx in range(1, count + 1):
                    self.assertIn(f"知识点分支 {idx}", svg)
                paths = [el for el in root.iter() if el.tag.endswith("path")]
                self.assertEqual(len(paths), count)

    def test_branch_validation_errors(self) -> None:
        # Fewer than 4 branches
        with self.assertRaises(ValueError):
            smap.make_svg(_make_map_data(3))
        # More than 7 branches
        with self.assertRaises(ValueError):
            smap.make_svg(_make_map_data(8))
        # Invalid side value
        bad_side = _make_map_data(4, ["left", "center", "right", "right"])
        with self.assertRaises(ValueError):
            smap.make_svg(bad_side)
        # All branches on one side (empty opposite side)
        all_left = _make_map_data(4, ["left", "left", "left", "left"])
        with self.assertRaises(ValueError):
            smap.make_svg(all_left)

    def test_dynamic_widths_and_cjk_tspan_wrapping(self) -> None:
        short_data = _make_map_data(4)
        short_data["status"] = "简短状态"
        short_layout = smap.compute_layout(short_data)

        long_data = _make_map_data(4)
        long_data["status"] = "超长状态标签：用于验证顶部状态胶囊宽度动态扩展"
        long_data["branches"][0]["category"] = "较长分类徽章"
        long_data["branches"][0]["title"] = "这是一个非常长的中文标题用于触发两行自动换行并在必要时优雅截断展示"
        long_data["branches"][0]["rule"] = "这是一条非常长的核心公式与解题判别规则说明，用来验证卡片内中文长文本会拆分为多行而不是溢出边框"
        long_data["branches"][0]["detail"] = "这是一段很长的补充细节与条件边界说明，需要换行渲染成多个 tspan 标签以防裁切"
        long_layout = smap.compute_layout(long_data)

        # Status pill & category pill expand dynamically
        self.assertGreater(long_layout["header"]["status_w"], short_layout["header"]["status_w"])
        self.assertGreater(long_layout["left_cards"][0]["cat_w"], short_layout["left_cards"][0]["cat_w"])
        # Wrapped card grows taller and renders <tspan> lines
        self.assertGreater(long_layout["left_cards"][0]["height"], short_layout["left_cards"][0]["height"])
        self.assertGreaterEqual(len(long_layout["left_cards"][0]["rule_lines"]), 2)

        svg = smap.make_svg(long_data)
        self.assertIn("<tspan", svg)
        ET.fromstring(svg)  # valid XML

    def test_themes_light_dark_auto_and_all_five_palettes(self) -> None:
        data = load_example("summary-map.json")

        # Light vs Dark vs Auto
        svg_light = smap.make_svg(data, theme="light", palette="forest")
        svg_dark = smap.make_svg(data, theme="dark", palette="forest")
        svg_auto = smap.make_svg(data, theme="auto", palette="forest")

        self.assertIn('data-theme="light"', svg_light)
        self.assertNotIn("@media (prefers-color-scheme: dark)", svg_light)
        self.assertIn('data-theme="dark"', svg_dark)
        self.assertNotIn("@media (prefers-color-scheme: dark)", svg_dark)
        self.assertIn("#141816", svg_dark)

        self.assertIn('data-theme="auto"', svg_auto)
        self.assertIn("@media (prefers-color-scheme: dark)", svg_auto)
        self.assertIn("var(--bg)", svg_auto)
        self.assertIn("var(--card-bg)", svg_auto)
        ET.fromstring(svg_auto)

        # All 5 palettes render cleanly with distinct background/hub colors
        seen_bgs: set[str] = set()
        for pid in PALETTE_IDS:
            svg_p = smap.make_svg(data, theme="light", palette=pid)
            self.assertIn(f'data-palette="{pid}"', svg_p)
            ET.fromstring(svg_p)
            bg_m = re.search(r'<rect width="\d+" height="\d+" fill="(#[0-9A-Fa-f]{6})"/>', svg_p)
            self.assertIsNotNone(bg_m)
            seen_bgs.add(bg_m.group(1))
        self.assertEqual(len(seen_bgs), len(PALETTE_IDS), "Each palette should resolve a distinct canvas background")

        # Invalid theme / palette raise ValueError
        with self.assertRaises(ValueError):
            smap.make_svg(data, theme="sepia")
        with self.assertRaises(ValueError):
            smap.make_svg(data, palette="neon")

    def test_font_env_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            explicit_font = tmp_path / "explicit.ttf"
            sr_font = tmp_path / "swipe_review.ttf"
            gl_font = tmp_path / "good_learning.ttf"
            for fp in (explicit_font, sr_font, gl_font):
                fp.write_bytes(b"fake-font")

            # 1. Explicit path beats env vars
            with mock.patch.dict(os.environ, {"SWIPE_REVIEW_FONT": str(sr_font), "GOOD_LEARNING_FONT": str(gl_font)}):
                self.assertEqual(smap.find_font(explicit_font), explicit_font)

            # 2. SWIPE_REVIEW_FONT beats GOOD_LEARNING_FONT
            with mock.patch.dict(os.environ, {"SWIPE_REVIEW_FONT": str(sr_font), "GOOD_LEARNING_FONT": str(gl_font)}):
                self.assertEqual(smap.find_font(None), sr_font)

            # 3. GOOD_LEARNING_FONT used as fallback when SWIPE_REVIEW_FONT unset
            with mock.patch.dict(os.environ, {"SWIPE_REVIEW_FONT": "", "GOOD_LEARNING_FONT": str(gl_font)}):
                self.assertEqual(smap.find_font(None), gl_font)

    def test_cli_schema_and_file_render(self) -> None:
        schema_proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "render_summary_map.py"), "--schema"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(schema_proc.returncode, 0, schema_proc.stderr)
        schema_obj = json.loads(schema_proc.stdout)
        self.assertEqual(lint_study.lint_json_data(schema_obj, kind="summary-map", check_katex=False), [])

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "map.json"
            out_svg = tmp_path / "out.svg"
            src.write_text(json.dumps(schema_obj, ensure_ascii=False), encoding="utf-8")
            render_proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "render_summary_map.py"),
                    str(src),
                    str(out_svg),
                    "--theme",
                    "auto",
                    "--palette",
                    "mist",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(render_proc.returncode, 0, render_proc.stderr)
            svg_text = out_svg.read_text(encoding="utf-8")
            self.assertIn('data-theme="auto"', svg_text)
            self.assertIn('data-palette="mist"', svg_text)
            self.assertIn("@media (prefers-color-scheme: dark)", svg_text)
            ET.fromstring(svg_text)


if __name__ == "__main__":
    unittest.main()
