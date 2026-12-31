"""Single source of truth for Swipe-Review metadata, palettes, preferences, and shared UI markup."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

SKILL_REPO_URL = "https://github.com/MinzeKoi/Swipe-Review"
SKILL_ISSUES_URL = f"{SKILL_REPO_URL}/issues/new"
SKILL_AUTHOR = "MinzeKoi"
SKILL_AUTHOR_URL = "https://github.com/MinzeKoi"
SKILL_LICENSE = "MIT"
SKILL_UPSTREAM_NAME = "yoli-mi/good-learning"
SKILL_UPSTREAM_URL = "https://github.com/yoli-mi/good-learning"
_DEFAULT_SKILL_VERSION = "1.3.1"
_VERSION_RE = re.compile(r"^[vV]?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
DOC_KIND_LABELS: dict[str, str] = {
    "knowledge": "知识清单",
    "plan": "备考计划",
    "day": "每日课程（传统纵排）",
    "day-swipe": "每日卡片流课程",
    "errors": "错题本",
}
DOC_KIND_ABOUT_COPY: dict[str, tuple[str, str, str]] = {
    "knowledge": (
        "交互式知识清单 · 单文件自包含 HTML",
        "将考纲与教材拆解为结构化知识清单，支持模块关系图谱、前置跳转、关键词与掌握状态筛选，以及一键复制掌握进度摘要。",
        "复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。",
    ),
    "plan": (
        "交互式备考计划 · 单文件自包含 HTML",
        "将备考周期按阶段与逐日任务拆解为可勾选清单，支持阶段筛选、关键词检索、计时辅助与进度摘要导出，离线打开即可跟进节奏。",
        "复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。",
    ),
    "day": (
        "每日课程传统纵排 · 单文件自包含 HTML",
        "每日课程传统纵排视图，包含概念讲解、避坑清单、3 秒快检、分步例题与练习公式实时预览，支持离线单文件打开。",
        "复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。",
    ),
    "day-swipe": (
        "交互式卡片流课程 Skill · 单文件自包含 HTML",
        "把教材、考纲、真题或长讲义拆解为左右露边的双栏卡片流课程，支持公式内挖空、3 秒快检、分步板书、练习实时预览与双层「没听懂」救援。",
        "复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、当前卡片标题、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。",
    ),
    "errors": (
        "交互式错题本 · 单文件自包含 HTML",
        "按错因与掌握状态集中管理错题，支持原题复盘、自定义日期复做记录与变式再做一题实时公式预览。",
        "复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。",
    ),
}


def _load_skill_version() -> str:
    version_file = Path(__file__).resolve().parent.parent.parent / "VERSION"
    try:
        raw = version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return _DEFAULT_SKILL_VERSION
    if not _VERSION_RE.match(raw):
        return _DEFAULT_SKILL_VERSION
    return raw[1:] if raw.startswith(("v", "V")) else raw


SKILL_VERSION = _load_skill_version()


def esc_attr(val: Any) -> str:
    return html.escape(str(val), quote=True)


PALETTES: list[dict[str, Any]] = [
    {
        "id": "forest",
        "label": "默认纸感绿",
        "light_swatch": "#2F5241",
        "dark_swatch": "#6BB38C",
        "light": {
            "bg": "#F7F6F2",
            "surface": "#FFFFFF",
            "surface-soft": "#F1EFE9",
            "surface-card": "#FCFBF8",
            "surface-elevated": "#FFFFFF",
            "surface-inset": "#FAF9F5",
            "board-bg": "#FCFBF8",
            "board-dot": "rgba(47, 82, 65, 0.085)",
            "border": "#DDDAD0",
            "text": "#222B26",
            "muted": "#56625B",
            "accent": "#2F5241",
            "accent-strong": "#234032",
            "accent-soft": "#E6EFEA",
            "on-accent": "#FFFFFF",
            "warn": "#9A4E37",
            "warn-soft": "#F8EAE5",
            "on-warn": "#FFFFFF",
            "callout-warn-bg": "#FCF7F5",
            "amber": "#875B20",
            "amber-soft": "#FAF1E2",
            "on-amber": "#FFFFFF",
            "info": "#3B668E",
            "info-soft": "#EAF2F8",
            "on-info": "#FFFFFF",
            "pill-subtle-bg": "#F3F1EC",
            "solution-summary": "#254334",
            "cloze-bg": "#E6EFEA",
            "cloze-border": "#88AA97",
            "inset-highlight": "rgba(255, 255, 255, 0.72)",
            "shadow-sm": "0 1px 2px rgba(34, 43, 38, 0.04), 0 1px 3px rgba(34, 43, 38, 0.03)",
            "shadow": "0 1px 2px rgba(34, 43, 38, 0.04), 0 4px 12px rgba(34, 43, 38, 0.05)",
            "shadow-active": "0 2px 6px rgba(34, 43, 38, 0.05), 0 16px 38px -8px rgba(47, 82, 65, 0.14)",
        },
        "dark": {
            "bg": "#141816",
            "surface": "#1D2320",
            "surface-soft": "#252D29",
            "surface-card": "#202723",
            "surface-elevated": "#242C28",
            "surface-inset": "#1A201D",
            "board-bg": "#171D1A",
            "board-dot": "rgba(140, 198, 165, 0.095)",
            "border": "#333E38",
            "text": "#E9EDE9",
            "muted": "#9BA8A1",
            "accent": "#6BB38C",
            "accent-strong": "#87C9A5",
            "accent-soft": "rgba(107, 179, 140, 0.16)",
            "on-accent": "#102018",
            "warn": "#E2856B",
            "warn-soft": "rgba(226, 133, 107, 0.16)",
            "on-warn": "#270E0C",
            "callout-warn-bg": "#2A201E",
            "amber": "#E5AE59",
            "amber-soft": "rgba(229, 174, 89, 0.16)",
            "on-amber": "#241907",
            "info": "#7DB3DF",
            "info-soft": "rgba(125, 179, 223, 0.16)",
            "on-info": "#0E1A24",
            "pill-subtle-bg": "#2A332E",
            "solution-summary": "#87C9A5",
            "cloze-bg": "rgba(107, 179, 140, 0.18)",
            "cloze-border": "rgba(107, 179, 140, 0.55)",
            "inset-highlight": "rgba(255, 255, 255, 0.055)",
            "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.24), 0 2px 6px rgba(0, 0, 0, 0.16)",
            "shadow": "0 2px 6px rgba(0, 0, 0, 0.26), 0 8px 22px -4px rgba(0, 0, 0, 0.30)",
            "shadow-active": "0 4px 12px rgba(0, 0, 0, 0.36), 0 22px 48px -10px rgba(0, 0, 0, 0.52)",
        },
    },
    {
        "id": "parchment",
        "label": "暖杏羊皮纸",
        "light_swatch": "#6B5335",
        "dark_swatch": "#D1A774",
        "light": {
            "bg": "#FBF6EC",
            "surface": "#FFFCF6",
            "surface-soft": "#F3EBDC",
            "surface-card": "#FEFBF4",
            "surface-elevated": "#FFFDF9",
            "surface-inset": "#F8F2E6",
            "board-bg": "#FCF8EF",
            "board-dot": "rgba(107, 83, 53, 0.12)",
            "border": "#E3D7C3",
            "text": "#2D241B",
            "muted": "#6D5E4C",
            "accent": "#6B5335",
            "accent-strong": "#513E26",
            "accent-soft": "#EFE6D5",
            "on-accent": "#FFFFFF",
            "warn": "#A14834",
            "warn-soft": "#F9E7E1",
            "on-warn": "#FFFFFF",
            "callout-warn-bg": "#FCF6F1",
            "amber": "#8B5E1A",
            "amber-soft": "#F8EDD7",
            "on-amber": "#FFFFFF",
            "info": "#3A6484",
            "info-soft": "#EBF1F6",
            "on-info": "#FFFFFF",
            "pill-subtle-bg": "#F4EDE0",
            "solution-summary": "#554028",
            "cloze-bg": "#EFE6D5",
            "cloze-border": "#B39672",
            "inset-highlight": "rgba(255, 255, 255, 0.72)",
            "shadow-sm": "0 1px 2px rgba(45, 36, 27, 0.04), 0 1px 3px rgba(45, 36, 27, 0.03)",
            "shadow": "0 1px 2px rgba(45, 36, 27, 0.04), 0 4px 12px rgba(45, 36, 27, 0.06)",
            "shadow-active": "0 2px 6px rgba(45, 36, 27, 0.06), 0 16px 38px -8px rgba(107, 83, 53, 0.15)",
        },
        "dark": {
            "bg": "#191511",
            "surface": "#231E18",
            "surface-soft": "#2E271F",
            "surface-card": "#262019",
            "surface-elevated": "#2C251D",
            "surface-inset": "#1E1914",
            "board-bg": "#1D1813",
            "board-dot": "rgba(209, 167, 116, 0.13)",
            "border": "#3E352A",
            "text": "#F2E9DD",
            "muted": "#B5A591",
            "accent": "#D1A774",
            "accent-strong": "#E2BE92",
            "accent-soft": "rgba(209, 167, 116, 0.18)",
            "on-accent": "#1D150D",
            "warn": "#E68A70",
            "warn-soft": "rgba(230, 138, 112, 0.16)",
            "on-warn": "#270E0C",
            "callout-warn-bg": "#2B201B",
            "amber": "#E6BA62",
            "amber-soft": "rgba(230, 186, 98, 0.16)",
            "on-amber": "#241907",
            "info": "#7EB2DB",
            "info-soft": "rgba(126, 178, 219, 0.16)",
            "on-info": "#0E1A24",
            "pill-subtle-bg": "#322A21",
            "solution-summary": "#E2BE92",
            "cloze-bg": "rgba(209, 167, 116, 0.18)",
            "cloze-border": "rgba(209, 167, 116, 0.55)",
            "inset-highlight": "rgba(255, 255, 255, 0.055)",
            "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.26), 0 2px 6px rgba(0, 0, 0, 0.18)",
            "shadow": "0 2px 6px rgba(0, 0, 0, 0.28), 0 8px 22px -4px rgba(0, 0, 0, 0.32)",
            "shadow-active": "0 4px 12px rgba(0, 0, 0, 0.38), 0 22px 48px -10px rgba(0, 0, 0, 0.54)",
        },
    },
    {
        "id": "mist",
        "label": "清冷雾霭蓝",
        "light_swatch": "#2F5577",
        "dark_swatch": "#78AED9",
        "light": {
            "bg": "#F4F7FA",
            "surface": "#FFFFFF",
            "surface-soft": "#E9EFF5",
            "surface-card": "#F9FBFD",
            "surface-elevated": "#FFFFFF",
            "surface-inset": "#F1F5F9",
            "board-bg": "#F8FBFD",
            "board-dot": "rgba(47, 85, 119, 0.11)",
            "border": "#D4DEE7",
            "text": "#1D2833",
            "muted": "#536475",
            "accent": "#2F5577",
            "accent-strong": "#223F5A",
            "accent-soft": "#E2ECF5",
            "on-accent": "#FFFFFF",
            "warn": "#A64B42",
            "warn-soft": "#F9E7E5",
            "on-warn": "#FFFFFF",
            "callout-warn-bg": "#FCF6F5",
            "amber": "#8A5E22",
            "amber-soft": "#F9EFE0",
            "on-amber": "#FFFFFF",
            "info": "#5B4B8A",
            "info-soft": "#EFEBF8",
            "on-info": "#FFFFFF",
            "pill-subtle-bg": "#EEF3F8",
            "solution-summary": "#24435E",
            "cloze-bg": "#E2ECF5",
            "cloze-border": "#87A8C4",
            "inset-highlight": "rgba(255, 255, 255, 0.72)",
            "shadow-sm": "0 1px 2px rgba(29, 40, 51, 0.04), 0 1px 3px rgba(29, 40, 51, 0.03)",
            "shadow": "0 1px 2px rgba(29, 40, 51, 0.04), 0 4px 12px rgba(29, 40, 51, 0.05)",
            "shadow-active": "0 2px 6px rgba(29, 40, 51, 0.05), 0 16px 38px -8px rgba(47, 85, 119, 0.14)",
        },
        "dark": {
            "bg": "#131820",
            "surface": "#1B222D",
            "surface-soft": "#242D3B",
            "surface-card": "#1E2632",
            "surface-elevated": "#232C39",
            "surface-inset": "#171D26",
            "board-bg": "#161C25",
            "board-dot": "rgba(120, 174, 217, 0.13)",
            "border": "#303C4D",
            "text": "#E6EDF5",
            "muted": "#9AAAB9",
            "accent": "#78AED9",
            "accent-strong": "#9AC4E5",
            "accent-soft": "rgba(120, 174, 217, 0.18)",
            "on-accent": "#0F1A24",
            "warn": "#E58B80",
            "warn-soft": "rgba(229, 139, 128, 0.16)",
            "on-warn": "#270E0C",
            "callout-warn-bg": "#272022",
            "amber": "#E6B665",
            "amber-soft": "rgba(230, 182, 101, 0.16)",
            "on-amber": "#241907",
            "info": "#B19CE3",
            "info-soft": "rgba(177, 156, 227, 0.16)",
            "on-info": "#171126",
            "pill-subtle-bg": "#26303F",
            "solution-summary": "#9AC4E5",
            "cloze-bg": "rgba(120, 174, 217, 0.18)",
            "cloze-border": "rgba(120, 174, 217, 0.55)",
            "inset-highlight": "rgba(255, 255, 255, 0.055)",
            "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.26), 0 2px 6px rgba(0, 0, 0, 0.18)",
            "shadow": "0 2px 6px rgba(0, 0, 0, 0.28), 0 8px 22px -4px rgba(0, 0, 0, 0.32)",
            "shadow-active": "0 4px 12px rgba(0, 0, 0, 0.38), 0 22px 48px -10px rgba(0, 0, 0, 0.54)",
        },
    },
    {
        "id": "plum",
        "label": "淡雅暮紫",
        "light_swatch": "#624368",
        "dark_swatch": "#B991C7",
        "light": {
            "bg": "#F8F5F8",
            "surface": "#FFFFFF",
            "surface-soft": "#EFEAF0",
            "surface-card": "#FCF9FC",
            "surface-elevated": "#FFFFFF",
            "surface-inset": "#F5F0F6",
            "board-bg": "#FBF8FB",
            "board-dot": "rgba(98, 67, 104, 0.11)",
            "border": "#DFD5E2",
            "text": "#2A212D",
            "muted": "#66576B",
            "accent": "#624368",
            "accent-strong": "#4A3150",
            "accent-soft": "#ECE3EF",
            "on-accent": "#FFFFFF",
            "warn": "#A64952",
            "warn-soft": "#F9E6E8",
            "on-warn": "#FFFFFF",
            "callout-warn-bg": "#FCF6F7",
            "amber": "#8A5B26",
            "amber-soft": "#F9EFE1",
            "on-amber": "#FFFFFF",
            "info": "#366387",
            "info-soft": "#E9F1F8",
            "on-info": "#FFFFFF",
            "pill-subtle-bg": "#F3EEF4",
            "solution-summary": "#4D3353",
            "cloze-bg": "#ECE3EF",
            "cloze-border": "#A88CAD",
            "inset-highlight": "rgba(255, 255, 255, 0.72)",
            "shadow-sm": "0 1px 2px rgba(42, 33, 45, 0.04), 0 1px 3px rgba(42, 33, 45, 0.03)",
            "shadow": "0 1px 2px rgba(42, 33, 45, 0.04), 0 4px 12px rgba(42, 33, 45, 0.05)",
            "shadow-active": "0 2px 6px rgba(42, 33, 45, 0.05), 0 16px 38px -8px rgba(98, 67, 104, 0.14)",
        },
        "dark": {
            "bg": "#19151C",
            "surface": "#221D27",
            "surface-soft": "#2C2532",
            "surface-card": "#25202B",
            "surface-elevated": "#2B2431",
            "surface-inset": "#1D1821",
            "board-bg": "#1C1720",
            "board-dot": "rgba(185, 145, 199, 0.13)",
            "border": "#3B3242",
            "text": "#EFEAF2",
            "muted": "#AEA2B5",
            "accent": "#B991C7",
            "accent-strong": "#CEAEDA",
            "accent-soft": "rgba(185, 145, 199, 0.18)",
            "on-accent": "#1E1221",
            "warn": "#E68993",
            "warn-soft": "rgba(230, 137, 147, 0.16)",
            "on-warn": "#270E0C",
            "callout-warn-bg": "#2A1F24",
            "amber": "#E6B668",
            "amber-soft": "rgba(230, 182, 104, 0.16)",
            "on-amber": "#241907",
            "info": "#7CB3DF",
            "info-soft": "rgba(124, 179, 223, 0.16)",
            "on-info": "#0E1A24",
            "pill-subtle-bg": "#2F2836",
            "solution-summary": "#CEAEDA",
            "cloze-bg": "rgba(185, 145, 199, 0.18)",
            "cloze-border": "rgba(185, 145, 199, 0.55)",
            "inset-highlight": "rgba(255, 255, 255, 0.055)",
            "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.26), 0 2px 6px rgba(0, 0, 0, 0.18)",
            "shadow": "0 2px 6px rgba(0, 0, 0, 0.28), 0 8px 22px -4px rgba(0, 0, 0, 0.32)",
            "shadow-active": "0 4px 12px rgba(0, 0, 0, 0.38), 0 22px 48px -10px rgba(0, 0, 0, 0.54)",
        },
    },
    {
        "id": "crisp",
        "label": "纯白高对比",
        "light_swatch": "#1D4D3D",
        "dark_swatch": "#6CC9A1",
        "light": {
            "bg": "#F6F7F8",
            "surface": "#FFFFFF",
            "surface-soft": "#ECEDF0",
            "surface-card": "#FFFFFF",
            "surface-elevated": "#FFFFFF",
            "surface-inset": "#F3F4F6",
            "board-bg": "#FFFFFF",
            "board-dot": "rgba(24, 28, 32, 0.10)",
            "border": "#D2D6DC",
            "text": "#181C20",
            "muted": "#525A62",
            "accent": "#1D4D3D",
            "accent-strong": "#12382B",
            "accent-soft": "#E3EFEA",
            "on-accent": "#FFFFFF",
            "warn": "#9E3B2B",
            "warn-soft": "#FAE5E1",
            "on-warn": "#FFFFFF",
            "callout-warn-bg": "#FDF7F6",
            "amber": "#85520E",
            "amber-soft": "#FAF0DC",
            "on-amber": "#FFFFFF",
            "info": "#2A5D8F",
            "info-soft": "#E8F1FA",
            "on-info": "#FFFFFF",
            "pill-subtle-bg": "#F1F2F4",
            "solution-summary": "#143A2D",
            "cloze-bg": "#E3EFEA",
            "cloze-border": "#6D9D8B",
            "inset-highlight": "rgba(255, 255, 255, 0.8)",
            "shadow-sm": "0 1px 2px rgba(24, 28, 32, 0.05), 0 1px 3px rgba(24, 28, 32, 0.03)",
            "shadow": "0 1px 2px rgba(24, 28, 32, 0.05), 0 4px 12px rgba(24, 28, 32, 0.06)",
            "shadow-active": "0 2px 6px rgba(24, 28, 32, 0.06), 0 16px 38px -8px rgba(24, 28, 32, 0.15)",
        },
        "dark": {
            "bg": "#101214",
            "surface": "#181B1E",
            "surface-soft": "#22262A",
            "surface-card": "#1B1F23",
            "surface-elevated": "#202429",
            "surface-inset": "#14171A",
            "board-bg": "#131619",
            "board-dot": "rgba(242, 244, 246, 0.10)",
            "border": "#32383F",
            "text": "#F2F4F6",
            "muted": "#A3ABB3",
            "accent": "#6CC9A1",
            "accent-strong": "#8ADAB7",
            "accent-soft": "rgba(108, 201, 161, 0.18)",
            "on-accent": "#0D1F18",
            "warn": "#F08B78",
            "warn-soft": "rgba(240, 139, 120, 0.16)",
            "on-warn": "#270E0C",
            "callout-warn-bg": "#271E1D",
            "amber": "#F0BE62",
            "amber-soft": "rgba(240, 190, 98, 0.16)",
            "on-amber": "#241907",
            "info": "#7AB8EB",
            "info-soft": "rgba(122, 184, 235, 0.16)",
            "on-info": "#0C1824",
            "pill-subtle-bg": "#252A2F",
            "solution-summary": "#8ADAB7",
            "cloze-bg": "rgba(108, 201, 161, 0.18)",
            "cloze-border": "rgba(108, 201, 161, 0.58)",
            "inset-highlight": "rgba(255, 255, 255, 0.06)",
            "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.30), 0 2px 6px rgba(0, 0, 0, 0.22)",
            "shadow": "0 2px 6px rgba(0, 0, 0, 0.34), 0 8px 22px -4px rgba(0, 0, 0, 0.38)",
            "shadow-active": "0 4px 12px rgba(0, 0, 0, 0.44), 0 24px 52px -10px rgba(0, 0, 0, 0.62)",
        },
    },
]

PALETTE_IDS: list[str] = [p["id"] for p in PALETTES]

SOUND_PRESET_OPTIONS: dict[str, tuple[str, ...]] = {
    "nav": ("default", "paper", "marimba", "bubble"),
    "success": ("default", "chime", "arcade", "bell"),
    "tap": ("default", "mech", "wood", "drop"),
    "idle": ("default", "chime", "soft", "radar"),
}
IDLE_REMIND_OPTIONS: tuple[int, ...] = (0, 3, 5, 10)
IDLE_REMIND_MIN_SEC = 10
IDLE_REMIND_MAX_SEC = 3600
IDLE_REMIND_EXERCISE_MODES: tuple[str, ...] = ("same", "extend", "pause")
DEFAULT_PREFERENCES: dict[str, Any] = {
    "theme": None,
    "palette": "forest",
    "sound": True,
    "sound_volume": 100,
    "idle_remind_min": 0,
    "idle_remind_sec": 0,
    "idle_remind_continuous": False,
    "idle_remind_exercise_mode": "same",
    "sound_presets": {cat: "default" for cat in SOUND_PRESET_OPTIONS},
    "math_input_mode": "typst",
    "show_timer": True,
    "cloze_default": "hidden",
}


def _parse_pref_bool(raw: Any, fallback: bool) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        norm = raw.strip().lower()
        if norm in ("on", "true", "1", "yes"):
            return True
        if norm in ("off", "false", "0", "no"):
            return False
    return fallback


def _normalize_preferences(raw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        **DEFAULT_PREFERENCES,
        "sound_presets": dict(DEFAULT_PREFERENCES["sound_presets"]),
    }
    if not isinstance(raw, dict):
        return out

    theme = raw.get("theme")
    if isinstance(theme, str) and theme in ("light", "dark"):
        out["theme"] = theme

    palette = raw.get("palette")
    if isinstance(palette, str) and palette in PALETTE_IDS:
        out["palette"] = palette

    if "sound" in raw:
        out["sound"] = _parse_pref_bool(raw.get("sound"), out["sound"])

    if "sound_volume" in raw and not isinstance(raw.get("sound_volume"), bool):
        try:
            vol = float(raw["sound_volume"])
        except (TypeError, ValueError):
            vol = float(out["sound_volume"])
        if vol != vol or vol in (float("inf"), float("-inf")):
            vol = float(out["sound_volume"])
        clamped = int(round(max(0.0, min(200.0, vol))))
        out["sound_volume"] = clamped
        if clamped == 0:
            out["sound"] = False

    if "idle_remind_sec" in raw and not isinstance(raw.get("idle_remind_sec"), bool):
        try:
            sec_raw = float(raw["idle_remind_sec"])
        except (TypeError, ValueError):
            sec_raw = -1.0
        if sec_raw == sec_raw and sec_raw not in (float("inf"), float("-inf")):
            if sec_raw <= 0:
                out["idle_remind_sec"] = 0
                out["idle_remind_min"] = 0
            else:
                sec = int(round(max(float(IDLE_REMIND_MIN_SEC), min(float(IDLE_REMIND_MAX_SEC), sec_raw))))
                out["idle_remind_sec"] = sec
                out["idle_remind_min"] = (sec // 60) if sec % 60 == 0 else round(sec / 60.0, 4)
    elif "idle_remind_min" in raw and not isinstance(raw.get("idle_remind_min"), bool):
        try:
            min_raw = float(raw["idle_remind_min"])
        except (TypeError, ValueError):
            min_raw = -1.0
        if min_raw == min_raw and min_raw not in (float("inf"), float("-inf")):
            if min_raw <= 0:
                out["idle_remind_sec"] = 0
                out["idle_remind_min"] = 0
            elif min_raw <= 60.0:
                sec = int(round(max(float(IDLE_REMIND_MIN_SEC), min(float(IDLE_REMIND_MAX_SEC), min_raw * 60.0))))
                out["idle_remind_sec"] = sec
                out["idle_remind_min"] = (sec // 60) if sec % 60 == 0 else round(sec / 60.0, 4)

    if "idle_remind_continuous" in raw:
        out["idle_remind_continuous"] = _parse_pref_bool(raw.get("idle_remind_continuous"), out["idle_remind_continuous"])

    ex_mode = raw.get("idle_remind_exercise_mode")
    if isinstance(ex_mode, str) and ex_mode in IDLE_REMIND_EXERCISE_MODES:
        out["idle_remind_exercise_mode"] = ex_mode

    raw_presets = raw.get("sound_presets")
    if isinstance(raw_presets, dict):
        presets_out = dict(out["sound_presets"])
        for cat, opts in SOUND_PRESET_OPTIONS.items():
            val = raw_presets.get(cat)
            if isinstance(val, str) and val in opts:
                presets_out[cat] = val
        out["sound_presets"] = presets_out

    math_mode = raw.get("math_input_mode")
    if isinstance(math_mode, str) and math_mode in ("typst", "latex"):
        out["math_input_mode"] = math_mode

    if "show_timer" in raw:
        out["show_timer"] = _parse_pref_bool(raw.get("show_timer"), out["show_timer"])

    cloze_def = raw.get("cloze_default")
    if isinstance(cloze_def, str) and cloze_def in ("hidden", "revealed"):
        out["cloze_default"] = cloze_def

    return out


def _palette_js_meta() -> list[dict[str, str]]:
    return [
        {
            "id": p["id"],
            "label": p["label"],
            "lightSwatch": p["light_swatch"],
            "darkSwatch": p["dark_swatch"],
        }
        for p in PALETTES
    ]


def _build_palette_css() -> str:
    blocks: list[str] = []
    for idx, p in enumerate(PALETTES):
        pid = p["id"]
        light_lines = [f"  --{k}: {v};" for k, v in p["light"].items()]
        dark_lines = [f"  --{k}: {v};" for k, v in p["dark"].items()]
        if idx == 0:
            light_lines.append("  --radius: 14px;")
            light_lines.append("  --ease-out: cubic-bezier(0.22, 1, 0.36, 1);")
            light_lines.append("  --ease-snappy: cubic-bezier(0.2, 0, 0, 1);")
            light_sel = f':root,\n:root[data-palette="{pid}"]'
            dark_sel = f':root[data-theme="dark"],\n:root[data-theme="dark"][data-palette="{pid}"]'
        else:
            light_sel = f':root[data-palette="{pid}"]'
            dark_sel = f':root[data-theme="dark"][data-palette="{pid}"]'
        blocks.append(f"{light_sel} {{\n" + "\n".join(light_lines) + "\n}")
        blocks.append(f"{dark_sel} {{\n" + "\n".join(dark_lines) + "\n}")
        blocks.append(
            f'.palette-swatch[data-swatch-id="{pid}"] {{\n'
            f'  background: linear-gradient(135deg, {p["light"]["bg"]} 50%, {p["light_swatch"]} 50%);\n'
            f'}}'
        )
        blocks.append(
            f':root[data-theme="dark"] .palette-swatch[data-swatch-id="{pid}"] {{\n'
            f'  background: linear-gradient(135deg, {p["dark"]["bg"]} 50%, {p["dark_swatch"]} 50%);\n'
            f'}}'
        )
    return "\n".join(blocks)


_UI_ICON_PATHS: dict[str, str] = {
    "clock": '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 1.8"/><path d="M9.5 2.5h5"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.09a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.09a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/>',
    "palette": '<circle cx="13.5" cy="6.5" r="1"/><circle cx="17.5" cy="10.5" r="1"/><circle cx="8.5" cy="7.5" r="1"/><circle cx="6.5" cy="12.5" r="1"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.93 0 1.5-.67 1.5-1.5 0-.39-.15-.74-.39-1.01-.23-.26-.38-.61-.38-1 0-.83.67-1.5 1.5-1.5H16c3.31 0 6-2.69 6-6 0-4.96-4.49-9-10-9Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>',
    "moon": '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79Z"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
    "note": '<path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/>',
    "keyboard": '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
    "print": '<path d="M6 9V3h12v6"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="7" rx="1"/>',
    "volume": '<path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>',
    "volume-mute": '<path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="m22 9-6 6M16 9l6 6"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "bulb": '<path d="M9 18h6M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.74V16h8v-1.26A7 7 0 0 0 12 2Z"/>',
    "book": '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z"/>',
    "calendar": '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "layers": '<path d="m12 2 10 5-10 5L2 7Z"/><path d="m2 12 10 5 10-5"/><path d="m2 17 10 5 10-5"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "camera": '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2Z"/><circle cx="12" cy="13" r="4"/>',
    "spark": '<path d="M13 2 3 14h9l-1 8 10-12h-9Z"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
}


def render_ui_icon(name: str, size: int = 15, extra_class: str = "") -> str:
    """Render a unified stroke-based inline SVG UI icon (currentColor)."""
    body = _UI_ICON_PATHS.get(name, _UI_ICON_PATHS["help"])
    cls = f"ui-icon ui-icon-{esc_attr(name)}"
    if extra_class:
        cls = f"{cls} {esc_attr(extra_class)}"
    return (
        f'<svg class="{cls}" width="{int(size)}" height="{int(size)}" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )


def render_theme_toggle_button() -> str:
    """Render a crisp inline-SVG theme toggle button controlled by data-theme."""
    return (
        '<button type="button" class="btn-ghost theme-toggle-btn" data-theme-toggle '
        'aria-label="切换浅色/深色主题" title="切换浅色/深色主题">'
        f'{render_ui_icon("moon", 15, "theme-icon-moon")}'
        f'{render_ui_icon("sun", 15, "theme-icon-sun")}'
        "</button>"
    )


def render_palette_picker() -> str:
    opts = []
    for p in PALETTES:
        pid = esc_attr(p["id"])
        label = html.escape(p["label"])
        opts.append(
            f'<button type="button" class="palette-option" data-palette-option="{pid}" aria-pressed="false">'
            f'<span class="palette-swatch" data-swatch-id="{pid}" aria-hidden="true"></span>'
            f'<span class="palette-label">{label}</span>'
            f'<span class="palette-check" aria-hidden="true">✓</span>'
            f"</button>"
        )
    return (
        '<div class="palette-control" data-palette-control>'
        '<button type="button" class="btn-ghost theme-toggle-btn palette-toggle-btn" '
        'data-palette-toggle aria-haspopup="true" aria-expanded="false" '
        f'aria-label="选择配色方案" title="选择配色方案">{render_ui_icon("palette", 15)}</button>'
        '<div class="palette-popover" data-palette-popover role="group" aria-label="配色方案" hidden>'
        '<div class="palette-popover-title">护眼配色</div>'
        f'<div class="palette-option-list">{"".join(opts)}</div>'
        "</div></div>"
    )


def render_brand_icon(size: int = 18, variant: str = "compact") -> str:
    cls = "sr-brand-icon sr-brand-icon-badge" if variant == "badge" else "sr-brand-icon"
    if variant == "badge":
        return (
            f'<svg class="{cls}" width="{size}" height="{size}" viewBox="0 0 64 64" '
            'fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<rect x="4" y="13" width="12" height="38" rx="6" fill="var(--surface-soft)" stroke="var(--border)" stroke-width="2"/>'
            '<line x1="7" y1="24" x2="11" y2="24" stroke="var(--border)" stroke-width="2" stroke-linecap="round"/>'
            '<line x1="7" y1="30" x2="11" y2="30" stroke="var(--border)" stroke-width="2" stroke-linecap="round"/>'
            '<rect x="48" y="13" width="12" height="38" rx="6" fill="var(--surface-soft)" stroke="var(--border)" stroke-width="2"/>'
            '<line x1="53" y1="24" x2="57" y2="24" stroke="var(--border)" stroke-width="2" stroke-linecap="round"/>'
            '<line x1="53" y1="30" x2="57" y2="30" stroke="var(--border)" stroke-width="2" stroke-linecap="round"/>'
            '<rect x="11" y="7" width="42" height="50" rx="10" fill="var(--surface-elevated)" stroke="var(--accent)" stroke-width="2.6"/>'
            '<line x1="18" y1="14" x2="25" y2="14" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/>'
            '<line x1="28.5" y1="14" x2="35.5" y2="14" stroke="var(--accent-soft)" stroke-width="2.4" stroke-linecap="round"/>'
            '<line x1="39" y1="14" x2="46" y2="14" stroke="var(--accent-soft)" stroke-width="2.4" stroke-linecap="round"/>'
            '<rect x="16" y="20" width="15" height="31" rx="4" fill="var(--board-bg)"/>'
            '<circle cx="19.5" cy="24" r="0.9" fill="var(--border)"/>'
            '<circle cx="23.5" cy="24" r="0.9" fill="var(--border)"/>'
            '<circle cx="27.5" cy="24" r="0.9" fill="var(--border)"/>'
            '<line x1="19" y1="30" x2="28" y2="30" stroke="var(--accent)" stroke-width="2.4" stroke-linecap="round"/>'
            '<line x1="19" y1="35" x2="26" y2="35" stroke="var(--muted)" stroke-width="1.8" stroke-linecap="round" opacity="0.65"/>'
            '<rect x="19" y="39" width="9" height="6" rx="2.5" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.3" stroke-dasharray="2 1.6"/>'
            '<line x1="33.5" y1="20" x2="33.5" y2="51" stroke="var(--border)" stroke-width="1.3"/>'
            '<circle cx="38" cy="26" r="2.2" fill="var(--amber-soft)" stroke="var(--amber)" stroke-width="1.1"/>'
            '<rect x="41.5" y="23" width="7.5" height="7" rx="2.5" fill="var(--accent-soft)"/>'
            '<line x1="43.5" y1="26.5" x2="47" y2="26.5" stroke="var(--accent)" stroke-width="1.5" stroke-linecap="round"/>'
            '<circle cx="38" cy="37.5" r="2.2" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.1"/>'
            '<rect x="41.5" y="34.5" width="7.5" height="7.5" rx="2.5" fill="var(--warn-soft)"/>'
            '<line x1="43.5" y1="38.2" x2="47" y2="38.2" stroke="var(--warn)" stroke-width="1.5" stroke-linecap="round"/>'
            '<rect x="41.5" y="45.5" width="7.5" height="3.2" rx="1.6" fill="var(--accent)"/>'
            "</svg>"
        )
    return (
        f'<svg class="{cls}" width="{size}" height="{size}" viewBox="0 0 24 24" '
        'fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<rect x="1.5" y="5.5" width="4" height="13" rx="1.5" fill="var(--surface-soft)" stroke="var(--border)" stroke-width="1.3"/>'
        '<rect x="18.5" y="5.5" width="4" height="13" rx="1.5" fill="var(--surface-soft)" stroke="var(--border)" stroke-width="1.3"/>'
        '<rect x="4.5" y="3" width="15" height="18" rx="3.4" fill="var(--surface-elevated)" stroke="var(--accent)" stroke-width="1.8"/>'
        '<line x1="11.6" y1="6.8" x2="11.6" y2="17.2" stroke="var(--border)" stroke-width="1.1"/>'
        '<line x1="7.4" y1="8.8" x2="9.9" y2="8.8" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round"/>'
        '<rect x="7.2" y="11.6" width="3" height="3.2" rx="1" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="0.9" stroke-dasharray="1.3 1"/>'
        '<rect x="13.4" y="7.5" width="3.8" height="3.2" rx="1.1" fill="var(--accent-soft)"/>'
        '<rect x="13.4" y="12.2" width="3.8" height="3.2" rx="1.1" fill="var(--warn-soft)"/>'
        "</svg>"
    )


def render_about_button() -> str:
    return (
        '<button type="button" class="btn-ghost theme-toggle-btn about-toggle-btn" '
        'data-about-open aria-haspopup="dialog" aria-controls="about-modal" '
        'aria-label="关于 Swipe-Review" title="关于 Swipe-Review">'
        f"{render_brand_icon(17, 'compact')}"
        "</button>"
    )


def render_about_modal(doc_kind: str = "day") -> str:
    kind_label = DOC_KIND_LABELS.get(doc_kind, doc_kind)
    subtitle_txt, desc_txt, privacy_txt = DOC_KIND_ABOUT_COPY.get(
        doc_kind,
        DOC_KIND_ABOUT_COPY["day-swipe"],
    )
    ver_esc = html.escape(SKILL_VERSION)
    repo_esc = esc_attr(SKILL_REPO_URL)
    issues_esc = esc_attr(SKILL_ISSUES_URL)
    author_url_esc = esc_attr(SKILL_AUTHOR_URL)
    upstream_url_esc = esc_attr(SKILL_UPSTREAM_URL)
    return (
        '<div class="about-modal-backdrop" id="about-modal-backdrop" hidden></div>'
        f'<section class="about-modal" id="about-modal" role="dialog" aria-modal="true" '
        f'aria-labelledby="about-modal-title" data-skill-version="{esc_attr(SKILL_VERSION)}" '
        f'data-doc-kind="{esc_attr(doc_kind)}" data-repo-url="{repo_esc}" '
        f'data-issues-url="{issues_esc}" hidden>'
        '<div class="about-modal-head">'
        '<div class="about-modal-brand">'
        f"{render_brand_icon(46, 'badge')}"
        '<div class="about-modal-title-wrap">'
        '<h3 class="about-modal-title" id="about-modal-title">关于 Swipe-Review</h3>'
        f'<div class="about-modal-subtitle">{html.escape(subtitle_txt)}</div>'
        "</div>"
        "</div>"
        '<button type="button" class="about-modal-close" data-about-close aria-label="关闭关于面板">关闭 Esc</button>'
        "</div>"
        f'<p class="about-modal-desc">{html.escape(desc_txt)}</p>'
        '<dl class="about-meta-list">'
        f'<div class="about-meta-row"><dt>Skill 版本</dt><dd><span class="about-version-badge">v{ver_esc}</span></dd></div>'
        f'<div class="about-meta-row"><dt>当前页面</dt><dd>{html.escape(kind_label)}</dd></div>'
        f'<div class="about-meta-row"><dt>GitHub 仓库</dt><dd><a class="about-meta-link" href="{repo_esc}" target="_blank" rel="noopener noreferrer">MinzeKoi/Swipe-Review</a></dd></div>'
        f'<div class="about-meta-row"><dt>作者维护</dt><dd><a class="about-meta-link" href="{author_url_esc}" target="_blank" rel="noopener noreferrer">{html.escape(SKILL_AUTHOR)}</a></dd></div>'
        f'<div class="about-meta-row"><dt>演进来源</dt><dd><a class="about-meta-link" href="{upstream_url_esc}" target="_blank" rel="noopener noreferrer">{html.escape(SKILL_UPSTREAM_NAME)}</a></dd></div>'
        f'<div class="about-meta-row"><dt>开源协议</dt><dd>{html.escape(SKILL_LICENSE)} License</dd></div>'
        "</dl>"
        f'<p class="about-privacy-note">{html.escape(privacy_txt)}</p>'
        '<div class="about-modal-actions">'
        '<button type="button" class="about-action-btn" id="about-copy-env-btn">复制版本与环境信息</button>'
        f'<a class="about-action-btn" href="{repo_esc}" target="_blank" rel="noopener noreferrer">前往仓库</a>'
        '<button type="button" class="about-action-btn about-action-primary" id="about-copy-issue-prompt-btn">复制报告 Bug 或功能建议的提示词</button>'
        "</div>"
        '<div class="about-issue-preview" id="about-issue-preview" hidden>'
        '<div class="about-issue-preview-head">'
        '<span class="about-issue-preview-title">Agent 提 Issue 提示词预览（可确认或手动修改）</span>'
        '<button type="button" class="about-issue-recopy-btn" id="about-recopy-issue-prompt-btn">重新复制</button>'
        "</div>"
        '<textarea class="about-issue-textarea" id="about-issue-prompt-textarea" rows="9" aria-label="报告 Bug 或功能建议的 Agent 提示词预览"></textarea>'
        "</div>"
        "</section>"
    )
