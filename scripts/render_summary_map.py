#!/usr/bin/env python3
"""Render a concise, editable daily review mind map as SVG (and optional PNG)."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

try:
    from _shared.palettes import PALETTE_IDS, PALETTES
except ImportError:  # pragma: no cover - standalone fallback
    PALETTE_IDS = ["forest", "parchment", "mist", "plum", "crisp"]
    PALETTES = [
        {
            "id": "forest",
            "label": "默认纸感绿",
            "light": {
                "bg": "#F7F6F2",
                "surface": "#FFFFFF",
                "surface-soft": "#F1EFE9",
                "border": "#DFDDD4",
                "text": "#222B26",
                "muted": "#66726B",
                "accent": "#2F5241",
                "accent-strong": "#234032",
                "accent-soft": "#E6EFEA",
                "warn": "#A95A42",
                "warn-soft": "#F8EAE5",
                "solution-summary": "#254334",
            },
            "dark": {
                "bg": "#141816",
                "surface": "#1D2320",
                "surface-soft": "#252D29",
                "border": "#333E38",
                "text": "#E9EDE9",
                "muted": "#9BA8A1",
                "accent": "#6BB38C",
                "accent-strong": "#87C9A5",
                "accent-soft": "rgba(107, 179, 140, 0.16)",
                "warn": "#E2856B",
                "warn-soft": "rgba(226, 133, 107, 0.16)",
                "solution-summary": "#87C9A5",
            },
        }
    ]

WIDTH = 2048
HEIGHT = 1180
CARD_W = 596
CARD_H = 252
CARD_PAD_X = 31
CARD_RIGHT_PAD = 30
CARD_INNER_W = CARD_W - CARD_PAD_X - CARD_RIGHT_PAD  # 535
LEFT_X = 74
RIGHT_X = 1378
HUB_X = 772
HUB_W = 504
HUB_MIN_H = 314
HUB_CX = HUB_X + HUB_W // 2  # 1024
HEADER_LINE_Y = 183
BODY_TOP = 198
MIN_BODY_H = 848
BOTTOM_PAD = 50
MIN_FOOTER_H = 85

THEME_MODES = ("light", "dark", "auto")

# Harmonious 7-branch category accents for light & dark themes.
# Index 0..5 in light mode preserve the original Swipe-Review forest map accents.
PALETTE: list[tuple[str, str]] = [
    ("#607D6B", "#E7EFE9"),
    ("#6D8794", "#E8F0F3"),
    ("#A17C60", "#F4EDE5"),
    ("#8D7793", "#F0EAF1"),
    ("#A57976", "#F3E9E7"),
    ("#748C78", "#E9F0E9"),
    ("#6E80A0", "#E9EEF5"),
]

DARK_BRANCH_PALETTE: list[tuple[str, str]] = [
    ("#7BC29A", "#22342A"),
    ("#82B4D4", "#212F3B"),
    ("#D8A878", "#34291E"),
    ("#C09BCE", "#2E2434"),
    ("#DF9690", "#352324"),
    ("#95C496", "#233325"),
    ("#93ACDC", "#222B3B"),
]

_PALETTE_ROTATION: dict[str, int] = {
    "forest": 0,
    "mist": 1,
    "parchment": 2,
    "plum": 3,
    "crisp": 0,
}

_HUB_THEMES: dict[str, dict[str, dict[str, str]]] = {
    "forest": {
        "light": {
            "hub_bg": "#293A30",
            "hub_stroke": "#293A30",
            "hub_dot": "#91B49B",
            "hub_line": "#799183",
            "hub_label": "#BDD0C2",
            "hub_title": "#FFFFFF",
            "hub_sub": "#E0E8E0",
            "hub_count": "#FFFFFF",
            "hub_foot": "#C0CFC2",
        },
        "dark": {
            "hub_bg": "#1F3328",
            "hub_stroke": "#4F8467",
            "hub_dot": "#87C9A5",
            "hub_line": "#466956",
            "hub_label": "#9ED1B5",
            "hub_title": "#F2F7F4",
            "hub_sub": "#D5E5DC",
            "hub_count": "#F2F7F4",
            "hub_foot": "#9BB5A6",
        },
    },
    "parchment": {
        "light": {
            "hub_bg": "#3A2D1F",
            "hub_stroke": "#3A2D1F",
            "hub_dot": "#D1A774",
            "hub_line": "#8F7657",
            "hub_label": "#DEC9AE",
            "hub_title": "#FFFDF9",
            "hub_sub": "#F1E6D6",
            "hub_count": "#FFFDF9",
            "hub_foot": "#CBB89D",
        },
        "dark": {
            "hub_bg": "#30251A",
            "hub_stroke": "#9C7B52",
            "hub_dot": "#E2BE92",
            "hub_line": "#6E583E",
            "hub_label": "#DEC09A",
            "hub_title": "#FAF4EB",
            "hub_sub": "#EFE3D2",
            "hub_count": "#FAF4EB",
            "hub_foot": "#BFA98E",
        },
    },
    "mist": {
        "light": {
            "hub_bg": "#20374D",
            "hub_stroke": "#20374D",
            "hub_dot": "#78AED9",
            "hub_line": "#5D7F9C",
            "hub_label": "#B7D3EB",
            "hub_title": "#FFFFFF",
            "hub_sub": "#DCE9F5",
            "hub_count": "#FFFFFF",
            "hub_foot": "#A8C2D8",
        },
        "dark": {
            "hub_bg": "#1A2B3D",
            "hub_stroke": "#5280A8",
            "hub_dot": "#9AC4E5",
            "hub_line": "#436582",
            "hub_label": "#A7CBE8",
            "hub_title": "#F2F7FC",
            "hub_sub": "#D8E7F5",
            "hub_count": "#F2F7FC",
            "hub_foot": "#97B5CF",
        },
    },
    "plum": {
        "light": {
            "hub_bg": "#38253D",
            "hub_stroke": "#38253D",
            "hub_dot": "#B991C7",
            "hub_line": "#866B8F",
            "hub_label": "#D5BFDD",
            "hub_title": "#FFFFFF",
            "hub_sub": "#ECE2F0",
            "hub_count": "#FFFFFF",
            "hub_foot": "#C4AECB",
        },
        "dark": {
            "hub_bg": "#2B1F32",
            "hub_stroke": "#8B6B99",
            "hub_dot": "#CEAEDA",
            "hub_line": "#634C6E",
            "hub_label": "#D3B6DE",
            "hub_title": "#F8F4FA",
            "hub_sub": "#ECE0F2",
            "hub_count": "#F8F4FA",
            "hub_foot": "#B69EC2",
        },
    },
    "crisp": {
        "light": {
            "hub_bg": "#152E25",
            "hub_stroke": "#152E25",
            "hub_dot": "#6CC9A1",
            "hub_line": "#568070",
            "hub_label": "#B5DFCD",
            "hub_title": "#FFFFFF",
            "hub_sub": "#DCEFE7",
            "hub_count": "#FFFFFF",
            "hub_foot": "#A4CBB9",
        },
        "dark": {
            "hub_bg": "#172B24",
            "hub_stroke": "#4B9375",
            "hub_dot": "#8ADAB7",
            "hub_line": "#3D6E59",
            "hub_label": "#9ADBC0",
            "hub_title": "#F4FAF7",
            "hub_sub": "#D8EFE5",
            "hub_count": "#F4FAF7",
            "hub_foot": "#93BFA9",
        },
    },
}

SUMMARY_MAP_SCHEMA: dict[str, Any] = {
    "eyebrow": "LEARNING MAP / EXAMPLE",
    "title": "学习复盘示例",
    "subtitle": "示例课程 / 函数与极限",
    "status": "演示数据 · 非真实作答",
    "description": "四个知识分支与一个明确标注的示例错题",
    "core_label": "DAY REVIEW · 学习复盘",
    "core_title": "函数与极限",
    "core_subtitle": "从条件走向判断",
    "core_foot": "示例数据 · 掌握程度待核实",
    "workload": "2 道例题 · 4 道变式",
    "error_count": 1,
    "legend": "彩色分支：知识模块",
    "note_legend": "错题标记：示例，不代表真实表现",
    "footer": "下一步：独立完成变式题",
    "branches": [
        {
            "side": "left",
            "category": "基础",
            "title": "定义域",
            "rule": "根号内非负；分母非零",
            "detail": "多个限制取交集",
            "error": {
                "number": 1,
                "label": "示例错题",
                "mistake": "遗漏分母不能为零",
                "fix": "订正：逐项列条件，再核查端点",
            },
        },
        {
            "side": "left",
            "category": "基础",
            "title": "函数值",
            "rule": "先确认输入属于定义域",
            "detail": "分段点先看等号所在的一段",
            "check": "分界点该选哪段？",
            "check_fix": "核对：按题目给出的区间选择",
        },
        {
            "side": "right",
            "category": "方法",
            "title": "直接代入",
            "rule": "先检查目标点的分母",
            "detail": "分母非零时可代入",
            "check": "分母为零仍能代入？",
            "check_fix": "核对：先尝试适用的化简方法",
        },
        {
            "side": "right",
            "category": "检验",
            "title": "双侧极限",
            "rule": "分别计算左极限与右极限",
            "detail": "两侧存在且相等才有双侧极限",
            "check": "函数值能替代极限？",
            "check_fix": "核对：该点的值与附近趋势分开判断",
        },
    ],
}

_RGBA_RE = re.compile(
    r"^rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)"
    r"(?:\s*,\s*(\d+(?:\.\d+)?))?\s*\)$"
)
_CLOSING_PUNCT = set("，。、；：！？）》】」』”’.,:;!?)%]}>")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _blend_color(color: str, bg_hex: str) -> str:
    """Resolve CSS hex or rgba(...) into a solid #RRGGBB hex color over bg_hex."""
    raw = color.strip()
    if raw.startswith("#"):
        return raw.upper()
    m = _RGBA_RE.match(raw)
    if not m:
        return bg_hex
    r, g, b = float(m.group(1)), float(m.group(2)), float(m.group(3))
    a = float(m.group(4)) if m.group(4) is not None else 1.0
    br, bg, bb = _hex_to_rgb(bg_hex)
    out_r = max(0, min(255, round(r * a + br * (1.0 - a))))
    out_g = max(0, min(255, round(g * a + bg * (1.0 - a))))
    out_b = max(0, min(255, round(b * a + bb * (1.0 - a))))
    return f"#{out_r:02X}{out_g:02X}{out_b:02X}"


def _get_palette_def(palette_id: str) -> dict[str, Any]:
    for item in PALETTES:
        if item["id"] == palette_id:
            return item
    raise ValueError(f"Unknown palette {palette_id!r}; expected one of {', '.join(PALETTE_IDS)}")


def _branch_palette_for(palette_id: str, mode: str) -> list[tuple[str, str]]:
    base = DARK_BRANCH_PALETTE if mode == "dark" else PALETTE
    shift = _PALETTE_ROTATION.get(palette_id, 0) % len(base)
    return base[shift:] + base[:shift]


def resolve_theme(palette: str = "forest", mode: str = "light") -> dict[str, Any]:
    """Return concrete theme colors for a palette and concrete mode ('light' or 'dark')."""
    if mode not in ("light", "dark"):
        raise ValueError(f"Theme mode must be 'light' or 'dark', got {mode!r}")
    pdef = _get_palette_def(palette)
    tok = pdef[mode]
    bg = tok["bg"]
    surface = tok["surface"]
    hub = _HUB_THEMES.get(palette, _HUB_THEMES["forest"])[mode]

    # Preserve classic forest light subtleties while staying aligned with _shared/palettes.
    is_forest_light = palette == "forest" and mode == "light"
    return {
        "bg": "#F6F5F0" if is_forest_light else bg,
        "halo": "#EDEFE9" if is_forest_light else tok["surface-soft"],
        "halo_opacity": "0.55" if mode == "light" else "0.65",
        "divider": "#D8DFD7" if is_forest_light else tok["border"],
        "eyebrow": "#65746B" if is_forest_light else tok["muted"],
        "title": "#27332D" if is_forest_light else tok["text"],
        "subtitle": "#69776E" if is_forest_light else tok["muted"],
        "status_bg": "#F3E7DF" if is_forest_light else _blend_color(tok["warn-soft"], bg),
        "status_text": "#805A48" if is_forest_light else tok["warn"],
        "card_bg": surface,
        "card_border": "#DDE3DD" if is_forest_light else tok["border"],
        "card_divider": "#E6E8E3" if is_forest_light else tok["border"],
        "number": "#8B9890" if is_forest_light else tok["muted"],
        "card_title": "#27332D" if is_forest_light else tok["text"],
        "card_rule": "#27332D" if is_forest_light else tok["text"],
        "card_detail": "#67746B" if is_forest_light else tok["muted"],
        "note_text": "#5E6961" if is_forest_light else tok["muted"],
        "fix_text": "#4C6755" if is_forest_light else tok["solution-summary"],
        "error_dot": "#B4775D" if is_forest_light else tok["warn"],
        "error_label": "#A36A52" if is_forest_light else tok["warn"],
        "footer": "#66756A" if is_forest_light else tok["muted"],
        "footer_strong": "#344338" if is_forest_light else tok["text"],
        "shadow_color": "#4D6253" if is_forest_light else (tok["accent-strong"] if mode == "light" else "#000000"),
        "shadow_opacity": "0.065" if mode == "light" else "0.38",
        "shadow_rgba": (55, 79, 61, 22) if is_forest_light else ((*_hex_to_rgb(tok["accent-strong"]), 22) if mode == "light" else (0, 0, 0, 96)),
        "hub_stroke_width": "0" if mode == "light" else "1.5",
        **hub,
        "branch_palette": _branch_palette_for(palette, mode),
    }


def category_colors(
    data: dict[str, Any],
    *,
    mode: str = "light",
    palette: str = "forest",
) -> dict[str, tuple[str, str]]:
    categories = list(dict.fromkeys(str(item["category"]) for item in data["branches"]))
    branch_palette = _branch_palette_for(palette, mode)
    return {name: branch_palette[i % len(branch_palette)] for i, name in enumerate(categories)}


def safe(value: object) -> str:
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


def _char_em_width(ch: str) -> float:
    if ch == " ":
        return 0.30
    eaw = unicodedata.east_asian_width(ch)
    if eaw in ("W", "F"):
        return 1.00
    if ch in "ilI|'":
        return 0.32
    if ch in ".,:;!/-()[]{}·":
        return 0.42
    if ch in "MW@#%&":
        return 0.78
    if ch in "—…→←↔≤≥≠±×÷≈":
        return 0.92
    if "A" <= ch <= "Z":
        return 0.66
    if ("a" <= ch <= "z") or ("0" <= ch <= "9"):
        return 0.55
    if ord(ch) < 128:
        return 0.46
    if eaw == "A":
        return 0.72
    return 0.62


def estimate_text_width(value: object, font_size: float, *, bold: bool = False) -> float:
    """Estimate rendered visual width in px for mixed CJK/ASCII strings."""
    s = str(value or "")
    if not s:
        return 0.0
    total_em = sum(_char_em_width(ch) for ch in s)
    weight_mul = 1.05 if bold else 1.0
    return total_em * font_size * weight_mul


def _tokenize_for_wrap(text: str) -> list[str]:
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ch.isspace():
            if buf:
                tokens.append(buf)
                buf = ""
            if tokens and tokens[-1] != " ":
                tokens.append(" ")
            continue
        eaw = unicodedata.east_asian_width(ch)
        if eaw in ("W", "F"):
            if buf:
                tokens.append(buf)
                buf = ""
            if ch in _CLOSING_PUNCT and tokens and tokens[-1] != " ":
                tokens[-1] += ch
            else:
                tokens.append(ch)
        elif ch in "/-—→":
            buf += ch
            tokens.append(buf)
            buf = ""
        else:
            buf += ch
    if buf:
        tokens.append(buf)
    while tokens and tokens[0] == " ":
        tokens.pop(0)
    while tokens and tokens[-1] == " ":
        tokens.pop()
    return tokens


def _truncate_with_ellipsis(text: str, max_width: float, font_size: float, *, bold: bool = False) -> str:
    ellipsis = "…"
    ell_w = estimate_text_width(ellipsis, font_size, bold=bold)
    limit = max(0.0, max_width - ell_w)
    out = text.rstrip()
    while out and estimate_text_width(out, font_size, bold=bold) > limit:
        out = out[:-1].rstrip()
    return (out + ellipsis) if out else ellipsis


def wrap_text(
    value: object,
    max_width: float,
    font_size: float,
    *,
    bold: bool = False,
    max_lines: int = 2,
    first_line_width: float | None = None,
) -> list[str]:
    """Wrap text into at most max_lines lines within pixel widths, with CJK awareness."""
    normalized = " ".join(str(value or "").split())
    if not normalized:
        return [""]

    limit0 = first_line_width if first_line_width is not None else max_width
    if estimate_text_width(normalized, font_size, bold=bold) <= limit0:
        return [normalized]

    if max_lines <= 1:
        return [_truncate_with_ellipsis(normalized, limit0, font_size, bold=bold)]

    tokens = _tokenize_for_wrap(normalized)
    lines: list[str] = []
    cur = ""
    overflowed = False

    def line_limit(idx: int) -> float:
        return limit0 if idx == 0 else max_width

    i = 0
    while i < len(tokens):
        tok = tokens[i]
        limit = line_limit(len(lines))
        if not cur and tok == " ":
            i += 1
            continue
        candidate = cur + tok
        if estimate_text_width(candidate, font_size, bold=bold) <= limit:
            cur = candidate
            i += 1
            continue

        if cur:
            lines.append(cur.rstrip())
            cur = ""
            if len(lines) >= max_lines:
                overflowed = True
                break
            continue

        # Single token wider than the entire line: split by character.
        piece = ""
        for ch_idx, ch in enumerate(tok):
            if piece and estimate_text_width(piece + ch, font_size, bold=bold) > limit:
                lines.append(piece)
                rest = tok[ch_idx:]
                tokens[i] = rest
                piece = ""
                if len(lines) >= max_lines:
                    overflowed = True
                break
            piece += ch
        else:
            cur = piece
            i += 1
        if overflowed:
            break

    if not overflowed and cur.strip():
        if len(lines) < max_lines:
            lines.append(cur.rstrip())
        else:
            overflowed = True

    if not lines:
        return [_truncate_with_ellipsis(normalized, limit0, font_size, bold=bold)]

    if overflowed:
        last_limit = line_limit(len(lines) - 1)
        lines[-1] = _truncate_with_ellipsis(lines[-1], last_limit, font_size, bold=bold)

    return lines


def assign_sides(branches: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Validate branch count & side fields (left/right/omitted) and auto-balance omitted sides."""
    if not isinstance(branches, list) or not 4 <= len(branches) <= 7:
        raise ValueError("Use 4 to 7 main branches")

    sides: dict[str, list[dict[str, Any]]] = {"left": [], "right": []}
    unassigned: list[dict[str, Any]] = []

    for idx, item in enumerate(branches):
        if not isinstance(item, dict):
            raise ValueError(f"Branch #{idx + 1} must be a JSON object")
        raw_side = item.get("side")
        if raw_side is None:
            unassigned.append(item)
        elif raw_side in ("left", "right"):
            sides[raw_side].append(item)
        else:
            title_hint = item.get("title", f"#{idx + 1}")
            raise ValueError(
                f"Invalid branch side {raw_side!r} for branch {title_hint!r}; "
                "expected 'left', 'right', or omitted"
            )

    target_left = (len(branches) + 1) // 2
    for item in unassigned:
        if len(sides["left"]) < target_left:
            sides["left"].append(item)
        else:
            sides["right"].append(item)

    if not sides["left"] or not sides["right"]:
        raise ValueError("Each side must contain at least 1 branch")

    return sides


def _format_note_label(item: dict[str, Any]) -> tuple[bool, str, str, str]:
    error = item.get("error")
    if isinstance(error, dict) and error:
        prefix = str(error.get("label", "错题"))
        num = error.get("number")
        if isinstance(num, int) and not isinstance(num, bool):
            label = f"{prefix} {num:02d}"
        elif num is not None and str(num).isdigit():
            label = f"{prefix} {int(str(num)):02d}"
        elif num is not None and str(num).strip():
            label = f"{prefix} {str(num).strip()}"
        else:
            label = prefix
        note = str(error.get("mistake", ""))
        fix = str(error.get("fix", ""))
        return True, label, note, fix
    return False, "方法自检", str(item.get("check", "")), str(item.get("check_fix", ""))


def _measure_card(item: dict[str, Any], x: int, index: int, cat_idx: int) -> dict[str, Any]:
    category = str(item.get("category", ""))
    cat_display = wrap_text(category, 232, 16, bold=True, max_lines=1)[0]
    cat_w = max(62, min(260, math.ceil(estimate_text_width(cat_display, 16, bold=True) + 28)))
    cat_x = x + CARD_W - 29 - cat_w

    title_lines = wrap_text(item.get("title", ""), CARD_INNER_W, 30, bold=True, max_lines=2)
    rule_lines = wrap_text(item.get("rule", ""), CARD_INNER_W, 22, bold=False, max_lines=2)
    detail_lines = wrap_text(item.get("detail", ""), CARD_INNER_W, 20, bold=False, max_lines=2)

    title_lh = 38
    rule_lh = 30
    detail_lh = 27
    note_lh = 26
    fix_lh = 26

    title_y = 88
    title_last_y = title_y + (len(title_lines) - 1) * title_lh
    bar_h = 54 if len(title_lines) == 1 else 76

    rule_y = title_last_y + 38
    rule_last_y = rule_y + (len(rule_lines) - 1) * rule_lh

    detail_y = rule_last_y + 31
    detail_last_y = detail_y + (len(detail_lines) - 1) * detail_lh

    divider_y = detail_last_y + 20
    dot_y = divider_y + 21
    label_y = divider_y + 27

    is_error, label, note, fix = _format_note_label(item)
    label_display = wrap_text(label, CARD_INNER_W - 22, 18, bold=True, max_lines=1)[0]
    label_w = estimate_text_width(label_display, 18, bold=True)
    note_inline_x = x + 53 + math.ceil(label_w) + 16
    card_right = x + CARD_W - CARD_RIGHT_PAD
    avail_first = card_right - note_inline_x
    avail_next = card_right - (x + 53)

    if avail_first >= 120:
        note_y = label_y
        note_first_x = note_inline_x
        note_cont_x = x + 53
        note_lines = wrap_text(
            note,
            avail_next,
            19,
            bold=False,
            max_lines=2,
            first_line_width=avail_first,
        )
    else:
        note_y = label_y + note_lh
        note_first_x = x + 53
        note_cont_x = x + 53
        note_lines = wrap_text(note, avail_next, 19, bold=False, max_lines=2)

    note_last_y = note_y + (len(note_lines) - 1) * note_lh
    fix_y = note_last_y + 25
    fix_lines = wrap_text(fix, CARD_INNER_W, 19, bold=True, max_lines=2)
    fix_last_y = fix_y + (len(fix_lines) - 1) * fix_lh

    height = max(CARD_H, fix_last_y + 23)
    return {
        "item": item,
        "x": x,
        "y": 0,
        "height": height,
        "index": index,
        "category": category,
        "cat_display": cat_display,
        "cat_idx": cat_idx,
        "cat_x": cat_x,
        "cat_w": cat_w,
        "bar_h": bar_h,
        "title_lines": title_lines,
        "title_y": title_y,
        "title_lh": title_lh,
        "rule_lines": rule_lines,
        "rule_y": rule_y,
        "rule_lh": rule_lh,
        "detail_lines": detail_lines,
        "detail_y": detail_y,
        "detail_lh": detail_lh,
        "divider_y": divider_y,
        "dot_y": dot_y,
        "is_error": is_error,
        "label": label_display,
        "label_y": label_y,
        "note_lines": note_lines,
        "note_y": note_y,
        "note_lh": note_lh,
        "note_first_x": note_first_x,
        "note_cont_x": note_cont_x,
        "fix_lines": fix_lines,
        "fix_y": fix_y,
        "fix_lh": fix_lh,
    }


def _place_column(cards: list[dict[str, Any]], body_top: int, body_h: int) -> None:
    n = len(cards)
    base_gap = 46 if n <= 3 else 36
    sum_h = sum(c["height"] for c in cards)
    base_total = sum_h + base_gap * max(0, n - 1)
    slack = max(0.0, body_h - base_total)

    if n == 1:
        y = body_top + slack / 2.0
        cards[0]["y"] = round(y)
        return

    extra_gap = min(140.0, slack / (n + 1))
    gap = base_gap + extra_gap
    stack_h = sum_h + gap * (n - 1)
    y = body_top + max(0.0, (body_h - stack_h) / 2.0)
    for c in cards:
        c["y"] = round(y)
        y += c["height"] + gap


def _hub_anchor_ys(count: int, hub_cy: float, hub_h: int) -> list[float]:
    if count <= 1:
        return [hub_cy]
    if count == 2:
        half = min((hub_h - 84) / 2.0, 40.0)
    else:
        half = min((hub_h - 84) / 2.0, (count - 1) * 29.0)
    step = (2.0 * half) / (count - 1)
    return [round(hub_cy - half + j * step, 1) for j in range(count)]


def compute_layout(data: dict[str, Any]) -> dict[str, Any]:
    """Validate input data and compute complete geometry for both SVG and PNG renderers."""
    branches = data.get("branches")
    sides = assign_sides(branches)
    actual_errors = sum(1 for item in branches if item.get("error"))
    if "error_count" in data and actual_errors != data["error_count"]:
        raise ValueError("error_count does not match branch data")

    categories = list(dict.fromkeys(str(item.get("category", "")) for item in branches))
    cat_index_map = {name: i for i, name in enumerate(categories)}

    # Header sizing
    status_raw = str(data.get("status", "")).strip()
    status_display = wrap_text(status_raw, 624, 18, bold=True, max_lines=1)[0] if status_raw else ""
    status_w = max(180, min(680, math.ceil(estimate_text_width(status_display, 18, bold=True) + 56))) if status_display else 0
    status_x = (1972 - status_w) if status_w else 1972
    header_max_w = (status_x - 76 - 28) if status_w else (1972 - 76)

    eyebrow_display = wrap_text(data.get("eyebrow", ""), header_max_w, 17, bold=True, max_lines=1)[0]
    title_display = wrap_text(data.get("title", ""), header_max_w, 50, bold=True, max_lines=1)[0]
    subtitle_display = wrap_text(data.get("subtitle", ""), header_max_w, 22, bold=False, max_lines=1)[0]

    # Measure branch cards
    left_cards = [
        _measure_card(item, LEFT_X, j + 1, cat_index_map[str(item.get("category", ""))])
        for j, item in enumerate(sides["left"])
    ]
    right_cards = [
        _measure_card(item, RIGHT_X, len(sides["left"]) + j + 1, cat_index_map[str(item.get("category", ""))])
        for j, item in enumerate(sides["right"])
    ]

    # Measure center hub
    hub_inner_w = HUB_W - 72  # 432px
    core_label_lines = wrap_text(data.get("core_label", ""), hub_inner_w, 18, bold=True, max_lines=1)
    core_title_lines = wrap_text(data.get("core_title", ""), hub_inner_w, 48, bold=True, max_lines=2)
    core_sub_lines = wrap_text(data.get("core_subtitle", ""), hub_inner_w, 25, bold=False, max_lines=2)
    workload_lines = wrap_text(data.get("workload", ""), hub_inner_w, 23, bold=True, max_lines=2)
    core_foot_lines = wrap_text(data.get("core_foot", ""), hub_inner_w, 18, bold=False, max_lines=2)

    hub_dot_off = 36
    hub_label_off = 47
    hub_title_off = 128
    hub_title_lh = 56
    hub_title_last = hub_title_off + (len(core_title_lines) - 1) * hub_title_lh
    hub_sub_off = hub_title_last + 45
    hub_sub_lh = 33
    hub_sub_last = hub_sub_off + (len(core_sub_lines) - 1) * hub_sub_lh
    hub_line_off = hub_sub_last + 36
    hub_work_off = hub_line_off + 42
    hub_work_lh = 30
    hub_work_last = hub_work_off + (len(workload_lines) - 1) * hub_work_lh
    hub_foot_off = hub_work_last + 31
    hub_foot_lh = 25
    hub_foot_last = hub_foot_off + (len(core_foot_lines) - 1) * hub_foot_lh
    hub_h = max(HUB_MIN_H, hub_foot_last + 32)

    def min_col_h(cards: list[dict[str, Any]]) -> int:
        gap = 46 if len(cards) <= 3 else 36
        return sum(c["height"] for c in cards) + gap * max(0, len(cards) - 1)

    body_h = max(min_col_h(left_cards), min_col_h(right_cards), hub_h + 120, MIN_BODY_H)
    _place_column(left_cards, BODY_TOP, body_h)
    _place_column(right_cards, BODY_TOP, body_h)

    hub_cy = BODY_TOP + body_h / 2.0
    hub_y = round(hub_cy - hub_h / 2.0)

    # Connectors (behind cards & hub)
    connectors: list[dict[str, Any]] = []
    for side, cards in (("left", left_cards), ("right", right_cards)):
        anchor_ys = _hub_anchor_ys(len(cards), hub_cy, hub_h)
        for c, sy in zip(cards, anchor_ys):
            ty = round(c["y"] + c["height"] / 2.0, 1)
            if side == "left":
                p0 = (float(HUB_X), sy)
                p1 = (704.0, sy)
                p2 = (726.0, ty)
                p3 = (float(LEFT_X + CARD_W), ty)
            else:
                p0 = (float(HUB_X + HUB_W), sy)
                p1 = (1344.0, sy)
                p2 = (1322.0, ty)
                p3 = (float(RIGHT_X), ty)
            connectors.append(
                {
                    "side": side,
                    "cat_idx": c["cat_idx"],
                    "category": c["category"],
                    "p0": p0,
                    "p1": p1,
                    "p2": p2,
                    "p3": p3,
                }
            )

    # Footer dynamic sizing & wrapping
    legend_raw = str(data.get("legend", ""))
    note_legend_raw = str(data.get("note_legend", ""))
    footer_raw = str(data.get("footer", ""))

    legend_lines = wrap_text(legend_raw, 420, 19, bold=True, max_lines=2)
    legend_w = max(estimate_text_width(ln, 19, bold=True) for ln in legend_lines)
    note_legend_x = max(340, 76 + math.ceil(legend_w) + 36)

    footer_lines = wrap_text(footer_raw, 560, 19, bold=False, max_lines=2)
    footer_w = max(estimate_text_width(ln, 19, bold=False) for ln in footer_lines)
    note_legend_max_w = max(240, (1972 - math.ceil(footer_w) - 36) - note_legend_x)
    note_legend_lines = wrap_text(note_legend_raw, note_legend_max_w, 19, bold=False, max_lines=2)

    footer_lh = 26
    footer_max_lines = max(len(legend_lines), len(note_legend_lines), len(footer_lines))
    footer_line_y = BODY_TOP + body_h + BOTTOM_PAD
    footer_text_y = footer_line_y + 35
    footer_h = max(MIN_FOOTER_H, 35 + (footer_max_lines - 1) * footer_lh + 50)
    canvas_h = footer_line_y + footer_h

    return {
        "width": WIDTH,
        "height": canvas_h,
        "categories": categories,
        "header": {
            "eyebrow": eyebrow_display,
            "title": title_display,
            "subtitle": subtitle_display,
            "status": status_display,
            "status_x": status_x,
            "status_w": status_w,
        },
        "hub": {
            "x": HUB_X,
            "y": hub_y,
            "w": HUB_W,
            "h": hub_h,
            "cx": HUB_CX,
            "cy": round(hub_cy, 1),
            "dot_y": hub_y + hub_dot_off,
            "label_y": hub_y + hub_label_off,
            "label_lines": core_label_lines,
            "title_y": hub_y + hub_title_off,
            "title_lh": hub_title_lh,
            "title_lines": core_title_lines,
            "sub_y": hub_y + hub_sub_off,
            "sub_lh": hub_sub_lh,
            "sub_lines": core_sub_lines,
            "line_y": hub_y + hub_line_off,
            "work_y": hub_y + hub_work_off,
            "work_lh": hub_work_lh,
            "work_lines": workload_lines,
            "foot_y": hub_y + hub_foot_off,
            "foot_lh": hub_foot_lh,
            "foot_lines": core_foot_lines,
        },
        "left_cards": left_cards,
        "right_cards": right_cards,
        "connectors": connectors,
        "footer": {
            "line_y": footer_line_y,
            "text_y": footer_text_y,
            "lh": footer_lh,
            "legend_lines": legend_lines,
            "note_legend_x": note_legend_x,
            "note_legend_lines": note_legend_lines,
            "footer_lines": footer_lines,
        },
    }


def text(x: int | float, y: int | float, value: object, css: str) -> str:
    return f'<text x="{x}" y="{y}" class="{css}">{safe(value)}</text>'


def _svg_text_lines(
    x: int | float,
    y: int | float,
    lines: list[str],
    css: str,
    line_height: float,
    *,
    anchor: str | None = None,
    fill: str | None = None,
    first_x: int | float | None = None,
) -> str:
    x0 = first_x if first_x is not None else x
    attrs = [f'x="{x0}"', f'y="{y}"']
    if anchor:
        attrs.append(f'text-anchor="{anchor}"')
    attrs.append(f'class="{css}"')
    if fill:
        attrs.append(f'fill="{fill}"')
    attr_str = " ".join(attrs)
    if len(lines) <= 1:
        val = lines[0] if lines else ""
        return f"<text {attr_str}>{safe(val)}</text>"
    spans = [f'<tspan x="{x0}" dy="0">{safe(lines[0])}</tspan>']
    for ln in lines[1:]:
        spans.append(f'<tspan x="{x}" dy="{line_height}">{safe(ln)}</tspan>')
    return f"<text {attr_str}>{''.join(spans)}</text>"


def _fmt_num(val: float | int) -> str:
    if isinstance(val, int) or float(val).is_integer():
        return str(int(val))
    return f"{val:.1f}"


def _build_css_vars(tokens: dict[str, Any], cat_count: int) -> list[str]:
    lines = [
        f"      --bg: {tokens['bg']};",
        f"      --halo: {tokens['halo']};",
        f"      --halo-opacity: {tokens['halo_opacity']};",
        f"      --divider: {tokens['divider']};",
        f"      --eyebrow: {tokens['eyebrow']};",
        f"      --title: {tokens['title']};",
        f"      --subtitle: {tokens['subtitle']};",
        f"      --status-bg: {tokens['status_bg']};",
        f"      --status-text: {tokens['status_text']};",
        f"      --card-bg: {tokens['card_bg']};",
        f"      --card-border: {tokens['card_border']};",
        f"      --card-divider: {tokens['card_divider']};",
        f"      --number: {tokens['number']};",
        f"      --card-title: {tokens['card_title']};",
        f"      --card-rule: {tokens['card_rule']};",
        f"      --card-detail: {tokens['card_detail']};",
        f"      --note-text: {tokens['note_text']};",
        f"      --fix-text: {tokens['fix_text']};",
        f"      --error-dot: {tokens['error_dot']};",
        f"      --error-label: {tokens['error_label']};",
        f"      --footer: {tokens['footer']};",
        f"      --footer-strong: {tokens['footer_strong']};",
        f"      --shadow-color: {tokens['shadow_color']};",
        f"      --shadow-opacity: {tokens['shadow_opacity']};",
        f"      --hub-bg: {tokens['hub_bg']};",
        f"      --hub-stroke: {tokens['hub_stroke']};",
        f"      --hub-stroke-w: {tokens['hub_stroke_width']};",
        f"      --hub-dot: {tokens['hub_dot']};",
        f"      --hub-line: {tokens['hub_line']};",
        f"      --hub-label: {tokens['hub_label']};",
        f"      --hub-title: {tokens['hub_title']};",
        f"      --hub-sub: {tokens['hub_sub']};",
        f"      --hub-count: {tokens['hub_count']};",
        f"      --hub-foot: {tokens['hub_foot']};",
    ]
    bp = tokens["branch_palette"]
    for i in range(cat_count):
        acc, tint = bp[i % len(bp)]
        lines.append(f"      --cat-{i}-accent: {acc};")
        lines.append(f"      --cat-{i}-tint: {tint};")
    return lines


def _render_svg_card(c: dict[str, Any], *, auto: bool, tokens: dict[str, Any]) -> str:
    x = c["x"]
    y = c["y"]
    h = c["height"]
    ci = c["cat_idx"]
    bp = tokens["branch_palette"]
    accent, tint = bp[ci % len(bp)]

    card_bg = "var(--card-bg)" if auto else tokens["card_bg"]
    card_border = "var(--card-border)" if auto else tokens["card_border"]
    card_divider = "var(--card-divider)" if auto else tokens["card_divider"]
    acc_ref = f"var(--cat-{ci}-accent)" if auto else accent
    tint_ref = f"var(--cat-{ci}-tint)" if auto else tint
    err_dot = "var(--error-dot)" if auto else tokens["error_dot"]

    cat_cx = _fmt_num(c["cat_x"] + c["cat_w"] / 2.0)
    dot_fill = err_dot if c["is_error"] else acc_ref
    label_cls = "note-label error" if c["is_error"] else "note-label"
    label_fill = None if c["is_error"] else acc_ref

    out = [
        f'<g aria-label="{safe(c["item"].get("title", ""))}">',
        f'<rect x="{x}" y="{y}" width="{CARD_W}" height="{h}" rx="20" fill="{card_bg}" stroke="{card_border}" stroke-width="1.25" filter="url(#soft-shadow)"/>',
        f'<rect x="{x}" y="{y + 26}" width="5" height="{c["bar_h"]}" rx="2.5" fill="{acc_ref}"/>',
        text(x + CARD_PAD_X, y + 46, f"{c['index']:02d}", "number"),
        f'<rect x="{c["cat_x"]}" y="{y + 25}" width="{c["cat_w"]}" height="31" rx="15.5" fill="{tint_ref}"/>',
        f'<text x="{cat_cx}" y="{y + 46}" text-anchor="middle" class="category" fill="{acc_ref}">{safe(c["cat_display"])}</text>',
        _svg_text_lines(x + CARD_PAD_X, y + c["title_y"], c["title_lines"], "card-title", c["title_lh"]),
        _svg_text_lines(x + CARD_PAD_X, y + c["rule_y"], c["rule_lines"], "card-rule", c["rule_lh"]),
        _svg_text_lines(x + CARD_PAD_X, y + c["detail_y"], c["detail_lines"], "card-detail", c["detail_lh"]),
        f'<line x1="{x + 30}" y1="{y + c["divider_y"]}" x2="{x + CARD_W - 30}" y2="{y + c["divider_y"]}" stroke="{card_divider}" stroke-width="1"/>',
        f'<circle cx="{x + 39}" cy="{y + c["dot_y"]}" r="4" fill="{dot_fill}"/>',
        _svg_text_lines(x + 53, y + c["label_y"], [c["label"]], label_cls, 24, fill=label_fill),
        _svg_text_lines(
            c["note_cont_x"],
            y + c["note_y"],
            c["note_lines"],
            "note-text",
            c["note_lh"],
            first_x=c["note_first_x"],
        ),
        _svg_text_lines(x + CARD_PAD_X, y + c["fix_y"], c["fix_lines"], "fix-text", c["fix_lh"]),
        "</g>",
    ]
    return "\n".join(out)


def make_svg(data: dict[str, Any], *, theme: str = "light", palette: str = "forest") -> str:
    if theme not in THEME_MODES:
        raise ValueError(f"Unknown theme {theme!r}; expected one of {', '.join(THEME_MODES)}")
    layout = compute_layout(data)
    w = layout["width"]
    h = layout["height"]
    cat_count = len(layout["categories"])
    is_auto = theme == "auto"

    light_tokens = resolve_theme(palette, "light")
    dark_tokens = resolve_theme(palette, "dark")
    tokens = dark_tokens if theme == "dark" else light_tokens

    if is_auto:
        css_vars_block = (
            "    :root {\n"
            + "\n".join(_build_css_vars(light_tokens, cat_count))
            + "\n    }\n"
            "    @media (prefers-color-scheme: dark) {\n"
            "      :root {\n"
            + "\n".join("  " + ln for ln in _build_css_vars(dark_tokens, cat_count))
            + "\n      }\n"
            "    }\n"
        )
        c_bg = "var(--bg)"
        c_halo = "var(--halo)"
        c_halo_op = "var(--halo-opacity)"
        c_divider = "var(--divider)"
        c_eyebrow = "var(--eyebrow)"
        c_title = "var(--title)"
        c_subtitle = "var(--subtitle)"
        c_status_bg = "var(--status-bg)"
        c_status_text = "var(--status-text)"
        c_number = "var(--number)"
        c_card_title = "var(--card-title)"
        c_card_rule = "var(--card-rule)"
        c_card_detail = "var(--card-detail)"
        c_error_label = "var(--error-label)"
        c_note_text = "var(--note-text)"
        c_fix_text = "var(--fix-text)"
        c_hub_bg = "var(--hub-bg)"
        c_hub_stroke = "var(--hub-stroke)"
        c_hub_dot = "var(--hub-dot)"
        c_hub_line = "var(--hub-line)"
        c_hub_label = "var(--hub-label)"
        c_hub_title = "var(--hub-title)"
        c_hub_sub = "var(--hub-sub)"
        c_hub_count = "var(--hub-count)"
        c_hub_foot = "var(--hub-foot)"
        c_footer = "var(--footer)"
        c_footer_strong = "var(--footer-strong)"
        shadow_extra = "    .shadow-drop { flood-color: var(--shadow-color); flood-opacity: var(--shadow-opacity); }\n"
        hub_extra = "    .hub-box { fill: var(--hub-bg); stroke: var(--hub-stroke); stroke-width: var(--hub-stroke-w); }\n"
        halo_extra = "    .hub-halo { fill: var(--halo); opacity: var(--halo-opacity); }\n"
    else:
        css_vars_block = ""
        c_bg = tokens["bg"]
        c_halo = tokens["halo"]
        c_halo_op = tokens["halo_opacity"]
        c_divider = tokens["divider"]
        c_eyebrow = tokens["eyebrow"]
        c_title = tokens["title"]
        c_subtitle = tokens["subtitle"]
        c_status_bg = tokens["status_bg"]
        c_status_text = tokens["status_text"]
        c_number = tokens["number"]
        c_card_title = tokens["card_title"]
        c_card_rule = tokens["card_rule"]
        c_card_detail = tokens["card_detail"]
        c_error_label = tokens["error_label"]
        c_note_text = tokens["note_text"]
        c_fix_text = tokens["fix_text"]
        c_hub_bg = tokens["hub_bg"]
        c_hub_stroke = tokens["hub_stroke"]
        c_hub_dot = tokens["hub_dot"]
        c_hub_line = tokens["hub_line"]
        c_hub_label = tokens["hub_label"]
        c_hub_title = tokens["hub_title"]
        c_hub_sub = tokens["hub_sub"]
        c_hub_count = tokens["hub_count"]
        c_hub_foot = tokens["hub_foot"]
        c_footer = tokens["footer"]
        c_footer_strong = tokens["footer_strong"]
        shadow_extra = ""
        hub_extra = ""
        halo_extra = ""

    style_block = (
        "<defs>\n"
        '  <filter id="soft-shadow" x="-20%" y="-20%" width="140%" height="150%">\n'
        f'    <feDropShadow class="shadow-drop" dx="0" dy="6" stdDeviation="10" flood-color="{tokens["shadow_color"]}" flood-opacity="{tokens["shadow_opacity"]}"/>\n'
        "  </filter>\n"
        "  <style>\n"
        f"{css_vars_block}"
        f'    text {{ font-family: "Noto Sans CJK SC", "Noto Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif; fill: {c_title}; }}\n'
        f"    .eyebrow {{ font-size: 17px; font-weight: 700; letter-spacing: 2px; fill: {c_eyebrow}; }}\n"
        f"    .main-title {{ font-size: 50px; font-weight: 700; letter-spacing: -0.5px; fill: {c_title}; }}\n"
        f"    .subtitle {{ font-size: 22px; fill: {c_subtitle}; }}\n"
        f"    .status {{ font-size: 18px; font-weight: 700; fill: {c_status_text}; }}\n"
        f"    .number {{ font-size: 19px; font-weight: 700; fill: {c_number}; }}\n"
        "    .category { font-size: 16px; font-weight: 700; }\n"
        f"    .card-title {{ font-size: 30px; font-weight: 700; fill: {c_card_title}; }}\n"
        f"    .card-rule {{ font-size: 22px; font-weight: 500; fill: {c_card_rule}; }}\n"
        f"    .card-detail {{ font-size: 20px; fill: {c_card_detail}; }}\n"
        "    .note-label { font-size: 18px; font-weight: 700; }\n"
        f"    .note-label.error {{ fill: {c_error_label}; }}\n"
        f"    .note-text {{ font-size: 19px; fill: {c_note_text}; }}\n"
        f"    .fix-text {{ font-size: 19px; font-weight: 600; fill: {c_fix_text}; }}\n"
        f"    .core-small {{ font-size: 18px; font-weight: 700; letter-spacing: 2px; fill: {c_hub_label}; }}\n"
        f"    .core-title {{ font-size: 48px; font-weight: 700; fill: {c_hub_title}; }}\n"
        f"    .core-subtitle {{ font-size: 25px; fill: {c_hub_sub}; }}\n"
        f"    .core-count {{ font-size: 23px; font-weight: 600; fill: {c_hub_count}; }}\n"
        f"    .core-foot {{ font-size: 18px; fill: {c_hub_foot}; }}\n"
        f"    .footer {{ font-size: 19px; fill: {c_footer}; }}\n"
        f"    .footer-strong {{ font-size: 19px; font-weight: 700; fill: {c_footer_strong}; }}\n"
        f"{shadow_extra}{hub_extra}{halo_extra}"
        "  </style>\n"
        "</defs>"
    )

    hdr = layout["header"]
    hub = layout["hub"]
    ftr = layout["footer"]

    halo_el = (
        f'<circle cx="{hub["cx"]}" cy="{_fmt_num(hub["cy"])}" r="297" class="hub-halo"/>'
        if is_auto
        else f'<circle cx="{hub["cx"]}" cy="{_fmt_num(hub["cy"])}" r="297" fill="{c_halo}" opacity="{c_halo_op}"/>'
    )

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-labelledby="map-title map-desc" data-theme="{safe(theme)}" data-palette="{safe(palette)}">',
        f'<title id="map-title">{safe(data.get("title", ""))}</title>',
        f'<desc id="map-desc">{safe(data.get("description", ""))}</desc>',
        style_block,
        f'<rect width="{w}" height="{h}" fill="{c_bg}"/>',
        halo_el,
        text(76, 76, hdr["eyebrow"], "eyebrow"),
        text(76, 137, hdr["title"], "main-title"),
        text(78, 170, hdr["subtitle"], "subtitle"),
    ]

    if hdr["status_w"]:
        status_cx = _fmt_num(hdr["status_x"] + hdr["status_w"] / 2.0)
        out.extend(
            [
                f'<rect x="{hdr["status_x"]}" y="87" width="{hdr["status_w"]}" height="45" rx="22.5" fill="{c_status_bg}"/>',
                f'<text x="{status_cx}" y="117" text-anchor="middle" class="status">{safe(hdr["status"])}</text>',
            ]
        )

    out.append(f'<line x1="76" y1="{HEADER_LINE_Y}" x2="1972" y2="{HEADER_LINE_Y}" stroke="{c_divider}" stroke-width="1.5"/>')

    # Connections stay behind the topic nodes and center hub
    bp = tokens["branch_palette"]
    for conn in layout["connectors"]:
        ci = conn["cat_idx"]
        acc_ref = f"var(--cat-{ci}-accent)" if is_auto else bp[ci % len(bp)][0]
        p0, p1, p2, p3 = conn["p0"], conn["p1"], conn["p2"], conn["p3"]
        d = (
            f"M {_fmt_num(p0[0])} {_fmt_num(p0[1])} "
            f"C {_fmt_num(p1[0])} {_fmt_num(p1[1])}, "
            f"{_fmt_num(p2[0])} {_fmt_num(p2[1])}, "
            f"{_fmt_num(p3[0])} {_fmt_num(p3[1])}"
        )
        out.append(f'<path d="{d}" fill="none" stroke="{acc_ref}" stroke-width="3.4" stroke-linecap="round" opacity=".82"/>')
        out.append(f'<circle cx="{_fmt_num(p3[0])}" cy="{_fmt_num(p3[1])}" r="5.5" fill="{acc_ref}"/>')

    # Center concept hub
    if is_auto:
        hub_rect = f'<rect x="{hub["x"]}" y="{hub["y"]}" width="{hub["w"]}" height="{hub["h"]}" rx="34" class="hub-box" filter="url(#soft-shadow)"/>'
    else:
        stroke_attr = f' stroke="{c_hub_stroke}" stroke-width="{tokens["hub_stroke_width"]}"' if tokens["hub_stroke_width"] != "0" else ""
        hub_rect = f'<rect x="{hub["x"]}" y="{hub["y"]}" width="{hub["w"]}" height="{hub["h"]}" rx="34" fill="{c_hub_bg}"{stroke_attr} filter="url(#soft-shadow)"/>'

    out.extend(
        [
            hub_rect,
            f'<circle cx="{hub["cx"]}" cy="{hub["dot_y"]}" r="4" fill="{c_hub_dot}"/>',
            _svg_text_lines(hub["cx"], hub["label_y"], hub["label_lines"], "core-small", 24, anchor="middle"),
            _svg_text_lines(hub["cx"], hub["title_y"], hub["title_lines"], "core-title", hub["title_lh"], anchor="middle"),
            _svg_text_lines(hub["cx"], hub["sub_y"], hub["sub_lines"], "core-subtitle", hub["sub_lh"], anchor="middle"),
            f'<line x1="846" y1="{hub["line_y"]}" x2="1202" y2="{hub["line_y"]}" stroke="{c_hub_line}" stroke-width="1.5"/>',
            _svg_text_lines(hub["cx"], hub["work_y"], hub["work_lines"], "core-count", hub["work_lh"], anchor="middle"),
            _svg_text_lines(hub["cx"], hub["foot_y"], hub["foot_lines"], "core-foot", hub["foot_lh"], anchor="middle"),
        ]
    )

    for c in layout["left_cards"] + layout["right_cards"]:
        out.append(_render_svg_card(c, auto=is_auto, tokens=tokens))

    out.extend(
        [
            f'<line x1="76" y1="{ftr["line_y"]}" x2="1972" y2="{ftr["line_y"]}" stroke="{c_divider}" stroke-width="1.5"/>',
            _svg_text_lines(76, ftr["text_y"], ftr["legend_lines"], "footer-strong", ftr["lh"]),
            _svg_text_lines(ftr["note_legend_x"], ftr["text_y"], ftr["note_legend_lines"], "footer", ftr["lh"]),
            _svg_text_lines(1972, ftr["text_y"], ftr["footer_lines"], "footer", ftr["lh"], anchor="end"),
            "</svg>",
        ]
    )
    return "\n".join(out) + "\n"


def find_font(explicit: Path | None, bold: bool = False) -> Path:
    env_font = os.environ.get("SWIPE_REVIEW_FONT") or os.environ.get("GOOD_LEARNING_FONT")
    candidates = [
        explicit,
        Path(env_font) if env_font else None,
        Path("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/NotoSansSC-VF.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
    ]
    for path in candidates:
        if path and path.is_file():
            return path
    raise RuntimeError(
        "No Chinese font found; supply --font and --bold-font (or set SWIPE_REVIEW_FONT) for PNG output"
    )


def make_png(
    data: dict[str, Any],
    output: Path,
    regular_font: Path | None,
    bold_font: Path | None,
    *,
    theme: str = "light",
    palette: str = "forest",
) -> None:
    if theme not in THEME_MODES:
        raise ValueError(f"Unknown theme {theme!r}; expected one of {', '.join(THEME_MODES)}")
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    layout = compute_layout(data)
    w = layout["width"]
    h = layout["height"]
    resolved_mode = "dark" if theme == "dark" else "light"
    tokens = resolve_theme(palette, resolved_mode)
    bp = tokens["branch_palette"]

    scale = 2
    image = Image.new("RGB", (w * scale, h * scale), tokens["bg"])
    draw = ImageDraw.Draw(image)
    regular_path = find_font(regular_font)
    bold_path = find_font(bold_font or regular_font, bold=True)
    fonts: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}

    def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        key = (size, bold)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(bold_path if bold else regular_path, size * scale)
        return fonts[key]

    def rect(
        box: tuple[float, float, float, float],
        radius: int,
        fill: str,
        outline: str | None = None,
        width: int = 1,
    ) -> None:
        draw.rounded_rectangle(
            tuple(v * scale for v in box),
            radius * scale,
            fill=fill,
            outline=outline,
            width=width * scale,
        )

    def line(points: list[tuple[float, float]], fill: str, width: int = 1) -> None:
        draw.line(
            [(int(x * scale), int(y * scale)) for x, y in points],
            fill=fill,
            width=width * scale,
            joint="curve",
        )

    def circle(x: float, y: float, radius: float, fill: str) -> None:
        draw.ellipse(
            ((x - radius) * scale, (y - radius) * scale, (x + radius) * scale, (y + radius) * scale),
            fill=fill,
        )

    def write(
        x: float,
        y_baseline: float,
        value: object,
        size: int,
        fill: str,
        bold: bool = False,
        anchor: str = "lt",
    ) -> None:
        top_y = y_baseline - round(size * 0.84)
        draw.text((x * scale, top_y * scale), str(value), font=font(size, bold), fill=fill, anchor=anchor)

    def write_lines(
        x: float,
        y_baseline: float,
        lines: list[str],
        size: int,
        line_height: float,
        fill: str,
        *,
        bold: bool = False,
        anchor: str = "lt",
        first_x: float | None = None,
    ) -> None:
        for idx, ln in enumerate(lines):
            lx = first_x if (idx == 0 and first_x is not None) else x
            write(lx, y_baseline + idx * line_height, ln, size, fill, bold=bold, anchor=anchor)

    def shadow(box: tuple[float, float, float, float], radius: int) -> None:
        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        offset = 7
        ld.rounded_rectangle(
            (box[0] * scale, (box[1] + offset) * scale, box[2] * scale, (box[3] + offset) * scale),
            radius * scale,
            fill=tokens["shadow_rgba"],
        )
        image.paste(
            Image.alpha_composite(image.convert("RGBA"), layer.filter(ImageFilter.GaussianBlur(10 * scale))).convert("RGB")
        )

    def curve(
        p0: tuple[float, float],
        p1: tuple[float, float],
        p2: tuple[float, float],
        p3: tuple[float, float],
        color: str,
    ) -> None:
        points = []
        for n in range(41):
            t = n / 40
            u = 1 - t
            px = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            py = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            points.append((px, py))
        line(points, color, 4)

    hdr = layout["header"]
    hub = layout["hub"]
    ftr = layout["footer"]

    # Header and halo
    circle(hub["cx"], hub["cy"], 297, tokens["halo"])
    write(76, 76, hdr["eyebrow"], 17, tokens["eyebrow"], True)
    write(76, 137, hdr["title"], 50, tokens["title"], True)
    write(78, 170, hdr["subtitle"], 22, tokens["subtitle"])
    if hdr["status_w"]:
        rect((hdr["status_x"], 87, hdr["status_x"] + hdr["status_w"], 132), 23, tokens["status_bg"])
        write(hdr["status_x"] + hdr["status_w"] / 2.0, 117, hdr["status"], 18, tokens["status_text"], True, "mt")
    line([(76, HEADER_LINE_Y), (1972, HEADER_LINE_Y)], tokens["divider"], 2)

    # Connectors
    for conn in layout["connectors"]:
        color = bp[conn["cat_idx"] % len(bp)][0]
        curve(conn["p0"], conn["p1"], conn["p2"], conn["p3"], color)
        circle(conn["p3"][0], conn["p3"][1], 5.5, color)

    # Center hub
    hub_box = (hub["x"], hub["y"], hub["x"] + hub["w"], hub["y"] + hub["h"])
    shadow(hub_box, 34)
    hub_outline = tokens["hub_stroke"] if tokens["hub_stroke_width"] != "0" else None
    rect(hub_box, 34, tokens["hub_bg"], outline=hub_outline, width=2 if hub_outline else 1)
    circle(hub["cx"], hub["dot_y"], 4, tokens["hub_dot"])
    write_lines(hub["cx"], hub["label_y"], hub["label_lines"], 18, 24, tokens["hub_label"], bold=True, anchor="mt")
    write_lines(hub["cx"], hub["title_y"], hub["title_lines"], 48, hub["title_lh"], tokens["hub_title"], bold=True, anchor="mt")
    write_lines(hub["cx"], hub["sub_y"], hub["sub_lines"], 25, hub["sub_lh"], tokens["hub_sub"], anchor="mt")
    line([(846, hub["line_y"]), (1202, hub["line_y"])], tokens["hub_line"], 2)
    write_lines(hub["cx"], hub["work_y"], hub["work_lines"], 23, hub["work_lh"], tokens["hub_count"], bold=True, anchor="mt")
    write_lines(hub["cx"], hub["foot_y"], hub["foot_lines"], 18, hub["foot_lh"], tokens["hub_foot"], anchor="mt")

    # Topic cards
    for c in layout["left_cards"] + layout["right_cards"]:
        x = c["x"]
        y = c["y"]
        ch = c["height"]
        accent, tint = bp[c["cat_idx"] % len(bp)]
        shadow((x, y, x + CARD_W, y + ch), 21)
        rect((x, y, x + CARD_W, y + ch), 21, tokens["card_bg"], tokens["card_border"], 2)
        rect((x, y + 26, x + 5, y + 26 + c["bar_h"]), 2, accent)
        write(x + CARD_PAD_X, y + 46, f"{c['index']:02d}", 19, tokens["number"], True)
        rect((c["cat_x"], y + 25, c["cat_x"] + c["cat_w"], y + 56), 16, tint)
        write(c["cat_x"] + c["cat_w"] / 2.0, y + 46, c["cat_display"], 16, accent, True, "mt")
        write_lines(x + CARD_PAD_X, y + c["title_y"], c["title_lines"], 30, c["title_lh"], tokens["card_title"], bold=True)
        write_lines(x + CARD_PAD_X, y + c["rule_y"], c["rule_lines"], 22, c["rule_lh"], tokens["card_rule"])
        write_lines(x + CARD_PAD_X, y + c["detail_y"], c["detail_lines"], 20, c["detail_lh"], tokens["card_detail"])
        line([(x + 30, y + c["divider_y"]), (x + CARD_W - 30, y + c["divider_y"])], tokens["card_divider"])
        circle(x + 39, y + c["dot_y"], 4, tokens["error_dot"] if c["is_error"] else accent)
        write(x + 53, y + c["label_y"], c["label"], 18, tokens["error_label"] if c["is_error"] else accent, True)
        write_lines(
            c["note_cont_x"],
            y + c["note_y"],
            c["note_lines"],
            19,
            c["note_lh"],
            tokens["note_text"],
            first_x=c["note_first_x"],
        )
        write_lines(x + CARD_PAD_X, y + c["fix_y"], c["fix_lines"], 19, c["fix_lh"], tokens["fix_text"], bold=True)

    # Footer
    line([(76, ftr["line_y"]), (1972, ftr["line_y"])], tokens["divider"], 2)
    write_lines(76, ftr["text_y"], ftr["legend_lines"], 19, ftr["lh"], tokens["footer_strong"], bold=True)
    write_lines(ftr["note_legend_x"], ftr["text_y"], ftr["note_legend_lines"], 19, ftr["lh"], tokens["footer"])
    for idx, ln in enumerate(ftr["footer_lines"]):
        fw = draw.textlength(ln, font=font(19)) / scale
        write(1972 - fw, ftr["text_y"] + idx * ftr["lh"], ln, 19, tokens["footer"])

    output.parent.mkdir(parents=True, exist_ok=True)
    image.resize((w, h), Image.Resampling.LANCZOS).save(output, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a Swipe-Review daily summary mind map to SVG (and optional PNG)")
    parser.add_argument("source", nargs="?", type=Path, help="Input summary-map JSON file")
    parser.add_argument("output", nargs="?", type=Path, help="Output SVG file")
    parser.add_argument("--png", type=Path, help="Optional PNG output path (requires Pillow)")
    parser.add_argument("--font", type=Path, help="Regular font path for PNG output")
    parser.add_argument("--bold-font", type=Path, help="Bold font path for PNG output")
    parser.add_argument(
        "--theme",
        choices=list(THEME_MODES),
        default="light",
        help="Color theme: light (default), dark, or auto (CSS prefers-color-scheme)",
    )
    parser.add_argument(
        "--palette",
        choices=list(PALETTE_IDS),
        default="forest",
        help=f"Color palette: {', '.join(PALETTE_IDS)} (default: forest)",
    )
    parser.add_argument("--schema", action="store_true", help="Print sample summary-map JSON schema and exit")
    args = parser.parse_args()

    if args.schema:
        print(json.dumps(SUMMARY_MAP_SCHEMA, ensure_ascii=False, indent=2))
        return

    if not args.source or not args.output:
        parser.error("source and output are required unless --schema is used")

    data = json.loads(args.source.read_text(encoding="utf-8"))
    svg = make_svg(data, theme=args.theme, palette=args.palette)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg, encoding="utf-8")
    if args.png:
        make_png(data, args.png, args.font, args.bold_font, theme=args.theme, palette=args.palette)


if __name__ == "__main__":
    main()
