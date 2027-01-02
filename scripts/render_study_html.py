#!/usr/bin/env python3
"""Render structured study JSON into a self-contained interactive HTML page.

Supports four document kinds:
- knowledge: interactive knowledge checklist with optional concept map & filters
- plan: interactive study schedule with phases, daily task checklists & rules
- day: single-version daily lesson with step-by-step examples, in-place
       collapsed hints/solutions, self-assessment, and custom interactive widgets
- errors: interactive error notebook starting directly with the first entry,
          clickable redo logs, and in-place redo problems
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import inspect
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _shared.assets import load_asset, render_template  # noqa: E402
from _shared.cli import run_render_pipeline  # noqa: E402
from _shared.math_cloze import (  # noqa: E402
    CLOZE_GUARD_RE,
    CLOZE_SPAN_RE,
    MATH_OR_CODE_RE,
    _has_balanced_braces,
    _make_slot_prefix,
    _preprocess_math_clozes,
    _restore_slots,
)
from _shared.palettes import (  # noqa: E402
    DEFAULT_PREFERENCES,
    DOC_KIND_LABELS,
    IDLE_REMIND_MAX_SEC,
    IDLE_REMIND_MIN_SEC,
    IDLE_REMIND_OPTIONS,
    PALETTE_IDS,
    PALETTES,
    SKILL_AUTHOR,
    SKILL_AUTHOR_URL,
    SKILL_ISSUES_URL,
    SKILL_LICENSE,
    SKILL_REPO_URL,
    SKILL_UPSTREAM_NAME,
    SKILL_UPSTREAM_URL,
    SKILL_VERSION,
    SOUND_PRESET_OPTIONS,
    _DEFAULT_SKILL_VERSION,
    _VERSION_RE,
    _build_palette_css,
    _load_skill_version,
    _normalize_preferences,
    _palette_js_meta,
    _parse_pref_bool,
    esc_attr,
    render_about_button,
    render_about_modal,
    render_brand_icon,
    render_palette_picker,
    render_theme_toggle_button,
    render_ui_icon,
)
INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(\s*((?:[^()\s]|\([^()]*\))*)\s*\)")
_SAFE_HREF_SCHEMES = frozenset({"http", "https", "mailto", "tel"})
_CONTROL_AND_SPACE_RE = re.compile(r"[\x00-\x20\x7f]+")


def sanitize_href(raw_href: Any) -> str:
    """Return a safe href or empty string for dangerous URL schemes (javascript:, data:, vbscript:, etc.)."""
    if raw_href is None:
        return ""
    href = str(raw_href).strip()
    if not href:
        return ""
    # Strip control characters and spaces before inspecting prefix/scheme (defends against java\tscript:, /\t/, \\evil.com, etc.)
    compact = _CONTROL_AND_SPACE_RE.sub("", href)
    if compact.replace("\\", "/").startswith("//"):
        return ""
    head = re.split(r"[/?#]", compact, maxsplit=1)[0]
    if ":" in head:
        scheme = head.split(":", 1)[0].lower()
        if scheme not in _SAFE_HREF_SCHEMES:
            return ""
    return href
STAR_RUN_RE = re.compile(r"\*+")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
ORDERED_RE = re.compile(r"^(\d+)(?:\.\s+|．\s*)(.*)$")
UNORDERED_RE = re.compile(r"^[-*]\s+(.*)$")
INDENTED_ORDERED_RE = re.compile(r"^([ \t]*)(\d+)(?:\.\s+|．\s*)(.*)$")
INDENTED_UNORDERED_RE = re.compile(r"^([ \t]*)[-*]\s+(.*)$")
FENCE_OPEN_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})([A-Za-z0-9_+#.-]*)\s*$")
BLOCKQUOTE_RE = re.compile(r"^[ \t]*>\s?(.*)$")
TABLE_SEP_RE = re.compile(r"^:?-{2,}:?$|^:-:$")
_SVG_BLOCK_RE = re.compile(r"<svg\b[\s\S]*?</svg>", re.IGNORECASE)
_SVG_ID_ATTR_RE = re.compile(r"""(\bid\s*=\s*)(?:"([^"]+)"|'([^']+)')""")
_SVG_URL_REF_RE = re.compile(r"""url\(\s*(["']?)#([^)'"\s]+)\1\s*\)""")
_SVG_HREF_REF_RE = re.compile(r"""(\b(?:xlink:)?href\s*=\s*)(?:"(#[^"]+)"|'(#[^']+)')""")
_SVG_ARIA_REFS_RE = re.compile(r"""(\baria-(?:labelledby|describedby)\s*=\s*)(?:"([^"]+)"|'([^']+)')""")
_KNOWLEDGE_ID_PREFIX_RE = re.compile(r"^([A-Za-z]+\d+)\b")
_SVG_SCOPE_COUNTER = 0

SCHEMAS: dict[str, dict[str, Any]] = {
    "knowledge": {
        "kind": "knowledge",
        "doc_id": "calc-knowledge-v1",
        "title": "高等数学知识清单",
        "subject": "高等数学",
        "status": "初版 · 待核",
        "evidence_note": "范围依据：2025 考纲与第 1-3 章教材目录；未测项标为“掌握待测”。",
        "map": {
            "title": "模块与前置关系",
            "modules": [
                {
                    "id": "M1",
                    "name": "函数与极限",
                    "summary": "定义域、分段点与双侧极限",
                    "requires": [],
                    "items": ["K01", "K02"],
                }
            ],
        },
        "items": [
            {
                "id": "K01",
                "module": "函数与极限",
                "title": "复合函数定义域与分段点判别",
                "priority": "高",
                "status": "掌握待测",
                "prerequisites": [],
                "concept": "根号内非负、分母非零、对数真数为正；分段点按区间端点的等号归属取值。",
                "conditions": "多个限制同时成立时取交集。",
                "tasks": ["求含分式与根式的复合函数定义域", "求分段函数在分界点处的函数值"],
                "verification": "独立完成 3 道含分界点与隐含分母的定义域题且无漏条件。",
                "source": "教材第 1.1 节；考纲模块一（考纲明确）",
            },
            {
                "id": "K02",
                "module": "函数与极限",
                "title": "双侧极限存在性",
                "priority": "高",
                "status": "未掌握",
                "prerequisites": ["K01"],
                "concept": "$\\lim_{x \\to x_0} f(x) = A$ 当且仅当左极限与右极限均存在且都等于 $A$。",
                "conditions": "分段点、绝对值与 $1/x$ 型间断点必须分左右考察。",
                "tasks": ["判断分段函数在分界点处极限是否存在"],
                "verification": "能先算左右极限再下结论，不直接代端点值。",
                "source": "教材第 1.3 节；期末卷第 2 题（真题推断）",
            },
        ],
        "widgets": [],
    },
    "plan": {
        "kind": "plan",
        "doc_id": "calc-plan-v1",
        "title": "高等数学备考计划",
        "subject": "高等数学",
        "exam_date": "2026-06-20",
        "date_range": "2026-05-01 至 2026-06-20",
        "daily_budget": "每天 90 分钟（按每日学习假设制定）",
        "baseline": "零基础起点，先打通核心概念与基础计算，再进入综合套卷。",
        "missing_materials": "暂缺近两年期末真题解答，已影响模块二题型权重精确排序。",
        "phases": [
            {
                "id": "P1",
                "name": "基础奠基",
                "dates": "05-01 至 05-20",
                "goal": "打通函数、极限与导数核心概念",
                "gate": "基础变式题正确率达到 80%，高频错因清零",
            },
            {
                "id": "P2",
                "name": "专题突破与真题",
                "dates": "05-21 至 06-10",
                "goal": "限时完成中档综合题与历年真题",
                "gate": "按考试时间完成 2 套真题并完成逐题订正",
            },
        ],
        "days": [
            {
                "id": "D001",
                "date": "2026-05-01",
                "phase": "P1",
                "title": "函数定义域与双侧极限",
                "knowledge_ids": ["K01", "K02"],
                "duration": "90 分钟",
                "quota": "1 讲概念 + 1 道例题 + 3 道变式/混合题",
                "deliverable": "完成 D001 练习并标注卡点，进入待验证或错题记录",
                "tasks": [
                    "阅读 K01、K02 核心条件并完成例题自解释",
                    "独立完成 2 道举一反三与 1 道混合题",
                    "向助手反馈错因或卡点，更新学习记录",
                ],
            }
        ],
        "review_metrics": ["每日独立做对率", "核心概念适用条件遗漏次数", "限时答题耗时"],
        "adjustment_rules": [
            "连续两天独立做对率低于 60% 时，下一日压缩新内容，安排前置回补。",
            "基础题全对且用时低于预算 70% 时，提前引入综合变式。",
        ],
        "widgets": [],
    },
    "day": {
        "kind": "day",
        "doc_id": "calc-d001",
        "title": "D001：定义域与双侧极限",
        "date": "2026-05-01",
        "mode": "零基础",
        "duration": "75 分钟",
        "goals": [
            "能列出分式、偶次根式和对数函数同时存在时的全部定义域条件",
            "能通过左右极限分别计算判断分段点处极限是否存在",
        ],
        "prerequisites": ["一元二次不等式求解", "绝对值分段去符号"],
        "completion_criteria": "独立完成全部练习题，并在卡壳题上记录具体卡点。",
        "map": {
            "title": "今日概念路径",
            "steps": [
                {"title": "定义域限制", "detail": "分母非零 · 根号非负 · 取交集"},
                {"title": "分段点函数值", "detail": "先看等号落在哪一段"},
                {"title": "左右极限", "detail": "逼近趋势与该点函数值分开算"},
                {"title": "双侧极限结论", "detail": "左右均存在且相等才存在"},
            ],
        },
        "intro_dialogue": [
            {"role": "teacher", "emoji": "👋", "text": "嗨，今天咱们一块儿把「定义域和双侧极限」理顺！左边黑板放公式和路线，右边我就用聊天的方式一步步带你过。"},
        ],
        "units": [
            {
                "id": "U1",
                "title": "单元 1：双侧极限与分段点判别",
                "explanation": [
                    {
                        "title": "为什么求极限可以先不管那个点本身？",
                        "board": [
                            {"label": "核心定义", "content": "考察 $\\lim_{x \\to x_0} f(x)$ 时，只看 $x$ 无限接近 $x_0$ 但 ==$x \\neq x_0$== 的趋势。", "step": 1, "accent": True},
                            {"label": "关键结论", "content": "极限值与 $f(x_0)$ 是否存在或等于多少 ==没有直接关系==。", "step": 2},
                        ],
                        "dialogue": [
                            {"role": "teacher", "emoji": "🤔", "text": "先别急着背定义，咱们先想一个问题：一辆车快开进站台时，你想知道它进站那一刻的趋势速度，会在乎它停稳后有没有熄火吗？", "cta": "肯定不在乎呀，接着说", "board_step": 1},
                            {"role": "teacher", "emoji": "💡", "text": "对！极限干的就是这件事：只盯着 $x_0$ 左右两边无限靠近时的趋势，把 $x = x_0$ 那个孤立点先遮住。", "board_step": 2},
                        ],
                        "plain": "就像看一辆车快开到车站时车速是多少，只看进站前后的速度趋势，不管它最后停在站台那一瞬间有没有熄火。",
                        "analogy": "把 $x_0$ 处挖成一个小洞，站在洞的左右两边往里瞄，看到的高度才是极限。",
                        "takeaway": "求极限时，先屏蔽 $f(x_0)$ 本身的定义。",
                    },
                    {
                        "title": "分段点必分左右极限",
                        "body": "遇到分段函数分界点、$|x - x_0|$ 或阶跃特征式子，必须分别计算左极限 $\\lim_{x \\to x_0^-} f(x)$ 与右极限 $\\lim_{x \\to x_0^+} f(x)$。双侧极限存在 $\\iff$ ==左右均存在（有限）且相等==。",
                        "plain": "从左边走过来的路标和从右边走过来的路标指向同一个数字，双侧极限才算存在。",
                    },
                ],
                "pitfalls": [
                    {
                        "title": "别把分段端点值直接当极限",
                        "trap": "看到题目给了 $f(1) = 5$，直接代入含等号那一段得到极限为 $5$。",
                        "fix": "把 $x = 1$ 的等号段先放一边，只用 $x < 1$ 算左极限、$x > 1$ 算右极限。",
                        "plain": "题目给的 $f(1) = 5$ 常常是故意设下的干扰项。",
                    }
                ],
                "quick_checks": [
                    {
                        "id": "QC1",
                        "title": "3 秒快检：极限与函数值的关系",
                        "prompt": "若 $\\lim_{x \\to 1^-} f(x) = 2$、$\\lim_{x \\to 1^+} f(x) = 2$，且 $f(1) = 99$，则 $\\lim_{x \\to 1} f(x)$ 等于？",
                        "options": ["99", "2", "不存在"],
                        "answer": 1,
                        "explanation": "左右极限均为有限数 $2$ 且相等，故双侧极限为 $2$，不受 $f(1)=99$ 影响。",
                        "plain": "极限只看左右逼近的高度，不看 $x=1$ 那个孤立点的高度。",
                    }
                ],
                "widgets": [],
                "examples": [
                    {
                        "id": "E1",
                        "title": "例题 1：分段函数在分界点处的极限",
                        "source": "新编题",
                        "prompt": "设 $f(x) = \\begin{cases} x^2 + 1, & x < 1 \\\\ 5, & x = 1 \\\\ 2x, & x > 1 \\end{cases}$，判断 $\\lim_{x \\to 1} f(x)$ 是否存在。",
                        "steps": [
                            {
                                "action": "先计算左极限 $\\lim_{x \\to 1^-} f(x)$：当 $x < 1$ 时使用第一段 $x^2 + 1$，得 $1^2 + 1 = 2$。",
                                "board": "$\\lim_{x \\to 1^-} f(x) = \\lim_{x \\to 1^-} (x^2 + 1) = 2$",
                                "talk": "第一步先看左边：$x \\to 1^-$ 就是从 $1$ 的左边一点点贴过来（严格小于 $1$），所以只能挑第一段 $x^2 + 1$ 代进去算，得到 $2$。",
                                "reason": "$x \\to 1^-$ 表示 $x$ 从左侧逼近 $1$ 且严格小于 $1$，应选 $x < 1$ 对应表达式。",
                            },
                            {
                                "action": "再计算右极限 $\\lim_{x \\to 1^+} f(x)$：当 $x > 1$ 时使用第三段 $2x$，得 $2 \\times 1 = 2$。",
                                "reason": "$x \\to 1^+$ 只使用 $x > 1$ 区域的定义，不看 $x = 1$ 处的值。",
                            },
                            {
                                "action": "比较左右极限：$2 = 2$，故 $\\lim_{x \\to 1} f(x) = 2$，尽管 $f(1) = 5 \\neq 2$。",
                                "reason": "极限存在性取决于左右趋势是否一致，与该点函数值无关。",
                            },
                        ],
                        "check": "左右两侧逼近同一有限值 $2$，结论不依赖 $f(1)=5$。",
                        "boundaries": "若把第三段改为 $2x + 1$，则右极限变为 $3 \\neq 2$，双侧极限立即变为不存在。",
                    }
                ],
                "exercises": [
                    {
                        "id": "A1",
                        "type": "同构填步题",
                        "source": "新编题",
                        "prompt": "设 $g(x) = \\begin{cases} 3x - 1, & x < 2 \\\\ 0, & x = 2 \\\\ x^2 + 1, & x > 2 \\end{cases}$。已知 $\\lim_{x \\to 2^-} g(x) = 5$，请补全右极限计算并给出 $\\lim_{x \\to 2} g(x)$ 的结论。",
                        "comparison": "与例题 1 结构相同，只需独立完成右极限段选择与相等性判断。",
                        "hints": [
                            "提示 1：$x \\to 2^+$ 对应哪一段区间？",
                            "提示 2：把 $x=2$ 代入 $x^2+1$ 后，与左极限 $5$ 比较。",
                        ],
                        "solution": [
                            "1. 当 $x > 2$ 时，$g(x) = x^2 + 1$，因此 $\\lim_{x \\to 2^+} g(x) = 2^2 + 1 = 5$。",
                            "2. 由于左极限等于右极限等于 $5$，所以 $\\lim_{x \\to 2} g(x) = 5$（与 $g(2)=0$ 无关）。",
                        ],
                    }
                ],
            }
        ],
        "mixed_exercises": [
            {
                "id": "M1",
                "type": "跨单元混合题",
                "source": "新编题",
                "prompt": "求函数 $h(x) = \\frac{\\sqrt{x + 2}}{x - 1}$ 的定义域，并说明在 $x = 1$ 处为何不能直接代入求极限。",
                "comparison": "综合定义域限制与代入求极限的前提条件。",
                "hints": [
                    "提示 1：定义域同时要求偶次根号内非负且分母非零。",
                    "提示 2：直接代入法要求分母在该点非零。",
                ],
                "solution": [
                    "1. 由 $x + 2 \\ge 0$ 得 $x \\ge -2$，由 $x - 1 \\neq 0$ 得 $x \\neq 1$，故定义域为 $[-2, 1) \\cup (1, +\\infty)$。",
                    "2. 在 $x = 1$ 处分母为 $0$ 而分子为 $\\sqrt{3} \\neq 0$，不满足直接代入条件，此时趋势为无穷大，极限不存在。",
                ],
            }
        ],
        "review_points": [
            "极限只看 $x_0$ 附近去心邻域的趋势，不看 $f(x_0)$。",
            "分界点、绝对值和分段式先拆左右再合并。",
        ],
    },
    "errors": {
        "kind": "errors",
        "doc_id": "calc-errors-v1",
        "title": "高等数学错题本",
        "subject": "高等数学",
        "items": [
            {
                "id": "ERR-01",
                "title": "错题 1：复合定义域漏写隐含分母条件",
                "simulated": True,
                "source": "教材第 1.1 节练习 3（模拟）",
                "topic": "K01 定义域",
                "error_type": "审题/条件遗漏",
                "prompt": "求 $f(x) = \\frac{\\sqrt{4 - x^2}}{x - 1}$ 的定义域。",
                "user_attempt": "只写了 $4 - x^2 \\ge 0$，得到 $[-2, 2]$。",
                "wrong_step": "列限制条件时漏掉分母 $x - 1 \\neq 0$。",
                "cause": "看到根号后直接求解不等式，未逐层检查分式约束（模拟错因）。",
                "first_step": "先按运算结构逐项列出所有约束：$4 - x^2 \\ge 0$ 且 $x - 1 \\neq 0$。",
                "correction": "由 $4 - x^2 \\ge 0$ 得 $-2 \\le x \\le 2$；再挖去 $x = 1$，最终定义域为 $[-2, 1) \\cup (1, 2]$。",
                "mastery": "未掌握",
                "redo_dates": ["2026-05-03", "2026-05-08"],
                "redo": {
                    "prompt": "求 $g(x) = \\frac{\\sqrt{x + 3}}{x^2 - 4}$ 的定义域。",
                    "hints": [
                        "提示 1：先列全部约束条件，共有根号与分母两项。",
                        "提示 2：注意 $x^2 - 4 = 0$ 有两个根，分别检查是否在根号区间内。",
                    ],
                    "solution": [
                        "1. $x + 3 \\ge 0 \\Rightarrow x \\ge -3$。",
                        "2. $x^2 - 4 \\neq 0 \\Rightarrow x \\neq \\pm 2$。",
                        "3. 两者均在 $[-3, +\\infty)$ 内，故定义域为 $[-3, -2) \\cup (-2, 2) \\cup (2, +\\infty)$。",
                    ],
                },
            }
        ],
    },
}


def as_paragraphs(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]


def render_completion_criteria(value: Any, *, label: str = "完成标准：") -> str:
    """Format completion_criteria cleanly whether provided as a string or list of strings."""
    if value is None:
        return ""
    if isinstance(value, list):
        items = [str(v).strip() for v in value if v is not None and str(v).strip()]
        if not items:
            return ""
        if len(items) == 1:
            return f"<strong>{html.escape(label)}</strong>{render_inline(items[0])}"
        li_html = "".join(f"<li>{render_inline(it)}</li>" for it in items)
        return f'<strong>{html.escape(label)}</strong><ul class="criteria-list">{li_html}</ul>'
    text = str(value).strip()
    if not text:
        return ""
    return f"<strong>{html.escape(label)}</strong>{render_inline(text)}"




def _apply_emphasis(text: str) -> str:
    """Parse **strong** and *em* with CJK-friendly flanking rules.

    Atomic spans (code, math, cloze, links) must already be replaced with
    non-whitespace, asterisk-free placeholders before calling this helper.
    """
    if "*" not in text:
        return html.escape(text, quote=False)

    nodes: list[str | dict[str, Any]] = []
    pos = 0
    for match in STAR_RUN_RE.finditer(text):
        start, end = match.span()
        if start > pos:
            nodes.append(html.escape(text[pos:start], quote=False))
        prev_ch = text[start - 1] if start > 0 else ""
        next_ch = text[end] if end < len(text) else ""
        nodes.append(
            {
                "rem": end - start,
                "can_open": bool(next_ch) and not next_ch.isspace(),
                "can_close": bool(prev_ch) and not prev_ch.isspace(),
                "before": [],
                "after": [],
            }
        )
        pos = end
    if pos < len(text):
        nodes.append(html.escape(text[pos:], quote=False))

    openers: list[int] = []
    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        while node["can_close"] and node["rem"] > 0 and openers:
            rem = node["rem"]
            top = nodes[openers[-1]]
            assert isinstance(top, dict)
            if rem == 1:
                target_pos = -1
                for k in range(len(openers) - 1, -1, -1):
                    cand = nodes[openers[k]]
                    assert isinstance(cand, dict)
                    if cand["rem"] % 2 == 1:
                        target_pos = k
                        break
                if target_pos < 0:
                    break
                use = 1
            elif rem % 2 == 1 and top["rem"] == 1:
                target_pos = len(openers) - 1
                use = 1
            else:
                target_pos = -1
                for k in range(len(openers) - 1, -1, -1):
                    cand = nodes[openers[k]]
                    assert isinstance(cand, dict)
                    if cand["rem"] >= 2:
                        target_pos = k
                        break
                if target_pos < 0:
                    break
                use = 2

            opener = nodes[openers[target_pos]]
            assert isinstance(opener, dict)
            if use == 2:
                opener["after"].insert(0, "<strong>")
                node["before"].append("</strong>")
            else:
                opener["after"].insert(0, "<em>")
                node["before"].append("</em>")

            opener["rem"] -= use
            node["rem"] -= use
            del openers[target_pos + 1 :]
            if opener["rem"] == 0:
                openers.pop(target_pos)

        if node["can_open"] and node["rem"] > 0:
            openers.append(idx)

    out: list[str] = []
    for node in nodes:
        if isinstance(node, str):
            out.append(node)
        else:
            out.extend(node["before"])
            if node["rem"] > 0:
                out.append("*" * node["rem"])
            out.extend(node["after"])
    return "".join(out)


def _render_inline(text: str, *, allow_cloze: bool) -> str:
    if not text:
        return ""

    slots: list[tuple[str, str]] = []
    prefix = _make_slot_prefix(text)
    slot_re = re.compile(re.escape(prefix) + r"(\d+)\x00")

    def stash(rendered: str, raw: str) -> str:
        idx = len(slots)
        slots.append((rendered, raw))
        return f"{prefix}{idx}\x00"

    pattern = CLOZE_GUARD_RE if allow_cloze else MATH_OR_CODE_RE

    def protect_atom(match: re.Match[str]) -> str:
        token = match.group(0)
        if allow_cloze and token.startswith("==") and token.endswith("=="):
            if len(token) > 4 and token[2:-2].strip():
                inner = _render_inline(token[2:-2], allow_cloze=False)
                return stash(
                    '<span class="cloze-chip" role="button" tabindex="0" '
                    'aria-label="点击揭晓挖空内容" data-revealed="false" '
                    'title="点击揭晓（或按空格）">'
                    f'<span class="cloze-inner">{inner}</span></span>',
                    token,
                )
            return stash(html.escape(token, quote=False), token)
        if token.startswith("`") and token.endswith("`"):
            return stash(f"<code>{html.escape(token[1:-1], quote=False)}</code>", token)
        if token.startswith("$"):
            processed = _preprocess_math_clozes(token) if allow_cloze else token
            return stash(f'<span class="math-tex">{html.escape(processed, quote=False)}</span>', token)
        return stash(html.escape(token, quote=False), token)

    protected = pattern.sub(protect_atom, text)

    def protect_link(match: re.Match[str]) -> str:
        raw_href = _restore_slots(match.group(2), slots, slot_re, raw=True)
        safe_href = sanitize_href(raw_href)
        label = _restore_slots(_apply_emphasis(match.group(1)), slots, slot_re)
        raw_link = _restore_slots(match.group(0), slots, slot_re, raw=True)
        if not safe_href:
            return stash(label, raw_link)
        href = html.escape(safe_href, quote=True)
        return stash(f'<a href="{href}" target="_blank" rel="noopener">{label}</a>', raw_link)

    protected = INLINE_LINK_RE.sub(protect_link, protected)
    return _restore_slots(_apply_emphasis(protected), slots, slot_re)


def _render_inline_no_cloze(text: str) -> str:
    """Render inline markdown while keeping $...$, $$...$$, and `...` intact."""
    return _render_inline(text, allow_cloze=False)


def render_inline(text: str) -> str:
    """Render inline markdown, math, code, and interactive ==cloze== spans.

    Inline code (`...`), display math ($$...$$), inline math ($...$), and
    ==...== are protected as atomic spans before emphasis pairing so:
    - code such as `a == b` or `**x**` is never parsed as cloze or bold,
    - outer ==$...$== wraps the whole inline formula as a cloze chip,
    - inner ==...== inside $...$ / $$...$$ becomes \\swipeCloze{...} without
      splitting math delimiters, and
    - **bold** wrapping code, math, clozes, links, or CJK punctuation renders
      cleanly as <strong> without leaking raw **.
    """
    return _render_inline(text, allow_cloze=True)


def _indent_width(prefix: str) -> int:
    width = 0
    for ch in prefix:
        width += 4 if ch == "\t" else 1
    return width


def _count_unescaped_dd(text: str) -> int:
    count = 0
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\\":
            i += 2
            continue
        if text[i : i + 2] == "$$":
            count += 1
            i += 2
            continue
        i += 1
    return count


def _ends_with_unescaped_dd(text: str) -> bool:
    if not text.endswith("$$"):
        return False
    bs = 0
    k = len(text) - 3
    while k >= 0 and text[k] == "\\":
        bs += 1
        k -= 1
    return bs % 2 == 0


def _strip_common_indent(line: str, max_cols: int) -> str:
    if max_cols <= 0:
        return line
    cols = 0
    idx = 0
    while idx < len(line) and cols < max_cols:
        if line[idx] == " ":
            cols += 1
            idx += 1
        elif line[idx] == "\t":
            cols += 4
            idx += 1
        else:
            break
    return line[idx:]


def render_rich_block(value: Any) -> str:
    """Render str or list[str] supporting paragraphs, headings, fenced code, blockquotes, nested lists, tables, and $$ math."""
    if value is None:
        return ""
    if isinstance(value, list):
        raw = "\n\n".join(str(v) for v in value if str(v).strip())
    else:
        raw = str(value)
    if not raw.strip():
        return ""

    lines = raw.splitlines()
    out: list[str] = []
    para: list[str] = []
    # Each stack frame: {"tag": "ul"|"ol", "indent": int, "li_open": bool, "li_out_idx": int}
    list_stack: list[dict[str, Any]] = []
    i = 0

    def flush_para() -> None:
        if para:
            out.append(f"<p>{render_inline(' '.join(para))}</p>")
            para.clear()

    def close_frame_li(frame: dict[str, Any]) -> None:
        if not frame["li_open"]:
            return
        if len(out) - 1 == frame["li_out_idx"]:
            out[frame["li_out_idx"]] += "</li>"
        else:
            out.append("</li>")
        frame["li_open"] = False

    def pop_list_frame() -> None:
        frame = list_stack.pop()
        close_frame_li(frame)
        out.append(f"</{frame['tag']}>")

    def close_all_lists() -> None:
        while list_stack:
            pop_list_frame()

    def match_list_item(raw_ln: str) -> tuple[str, int, int | None, str] | None:
        um = INDENTED_UNORDERED_RE.match(raw_ln)
        if um:
            return ("ul", _indent_width(um.group(1)), None, um.group(2))
        om = INDENTED_ORDERED_RE.match(raw_ln)
        if om:
            return ("ol", _indent_width(om.group(1)), int(om.group(2)), om.group(3))
        return None

    while i < len(lines):
        raw_line = lines[i]
        line = raw_line.strip()
        if not line:
            flush_para()
            if list_stack:
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                next_item = match_list_item(lines[j]) if j < len(lines) else None
                keep_list = False
                if next_item is not None:
                    n_tag, n_indent, _, _ = next_item
                    if n_indent >= list_stack[-1]["indent"] + 2:
                        keep_list = True
                    else:
                        for frame in reversed(list_stack):
                            if n_indent >= frame["indent"] - 1:
                                keep_list = frame["tag"] == n_tag
                                break
                if not keep_list:
                    close_all_lists()
            i += 1
            continue

        fence_m = FENCE_OPEN_RE.match(raw_line)
        if fence_m:
            flush_para()
            close_all_lists()
            fence_indent = _indent_width(fence_m.group(1))
            fence_char = fence_m.group(2)[0]
            fence_len = len(fence_m.group(2))
            lang = fence_m.group(3).strip()
            close_re = re.compile(rf"^[ \t]*{re.escape(fence_char)}{{{fence_len},}}\s*$")
            code_lines: list[str] = []
            i += 1
            while i < len(lines):
                if close_re.match(lines[i]):
                    i += 1
                    break
                code_lines.append(_strip_common_indent(lines[i], fence_indent))
                i += 1
            code_escaped = html.escape("\n".join(code_lines), quote=False)
            lang_label = html.escape(lang) if lang else "code"
            lang_cls = f' class="language-{esc_attr(lang)}"' if lang else ""
            out.append(
                '<div class="code-block-wrap">'
                '<div class="code-block-head">'
                f'<span class="code-lang">{lang_label}</span>'
                '<button type="button" class="code-copy-btn" data-copy-code>复制</button>'
                "</div>"
                f"<pre><code{lang_cls}>{code_escaped}</code></pre>"
                "</div>"
            )
            continue

        dd_count = _count_unescaped_dd(line)
        is_display_math = (
            line == "$$"
            or (line.startswith("$$") and dd_count == 1)
            or (line.startswith("$$") and _ends_with_unescaped_dd(line) and dd_count == 2)
        )
        if is_display_math:
            flush_para()
            close_all_lists()
            block = [line]
            if line == "$$" or dd_count == 1:
                i += 1
                while i < len(lines):
                    nxt = lines[i].strip()
                    block.append(nxt)
                    if _ends_with_unescaped_dd(nxt):
                        break
                    i += 1
            math_text = _preprocess_math_clozes("\n".join(block))
            out.append(f'<div class="math-block">{html.escape(math_text, quote=False)}</div>')
            i += 1
            continue

        if BLOCKQUOTE_RE.match(raw_line):
            flush_para()
            close_all_lists()
            bq_lines: list[str] = []
            while i < len(lines):
                bm = BLOCKQUOTE_RE.match(lines[i])
                if not bm:
                    break
                bq_lines.append(bm.group(1))
                i += 1
            inner_html = render_rich_block("\n".join(bq_lines))
            out.append(f'<blockquote class="md-blockquote">{inner_html}</blockquote>')
            continue

        if line.startswith("|"):
            flush_para()
            close_all_lists()
            tbl_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            out.append(_render_table(tbl_lines))
            continue

        h = HEADING_RE.match(line)
        if h:
            flush_para()
            close_all_lists()
            lvl = min(len(h.group(1)) + 2, 5)
            out.append(f"<h{lvl}>{render_inline(h.group(2))}</h{lvl}>")
            i += 1
            continue

        li_m = match_list_item(raw_line)
        if li_m is not None:
            flush_para()
            target, cur_indent, start_num, content = li_m
            if not list_stack:
                open_tag = f'<ol start="{start_num}">' if (target == "ol" and start_num is not None and start_num != 1) else f"<{target}>"
                out.append(open_tag)
                list_stack.append({"tag": target, "indent": cur_indent, "li_open": False, "li_out_idx": -1})
            elif cur_indent >= list_stack[-1]["indent"] + 2:
                # Nest inside the currently open parent <li>
                open_tag = f'<ol start="{start_num}">' if (target == "ol" and start_num is not None and start_num != 1) else f"<{target}>"
                out.append(open_tag)
                list_stack.append({"tag": target, "indent": cur_indent, "li_open": False, "li_out_idx": -1})
            else:
                while len(list_stack) > 1 and cur_indent < list_stack[-1]["indent"] - 1:
                    pop_list_frame()
                if list_stack[-1]["tag"] != target:
                    pop_list_frame()
                    open_tag = f'<ol start="{start_num}">' if (target == "ol" and start_num is not None and start_num != 1) else f"<{target}>"
                    out.append(open_tag)
                    list_stack.append({"tag": target, "indent": cur_indent, "li_open": False, "li_out_idx": -1})
                else:
                    close_frame_li(list_stack[-1])

            top = list_stack[-1]
            out.append(f"<li>{render_inline(content)}")
            top["li_open"] = True
            top["li_out_idx"] = len(out) - 1
            i += 1
            continue

        close_all_lists()
        para.append(line)
        i += 1

    flush_para()
    close_all_lists()
    return "\n".join(out)


def _has_closing_token(text: str, start: int, token: str) -> bool:
    i = start
    n = len(text)
    tlen = len(token)
    while i <= n - tlen:
        if text[i] == "\\" and token != "`":
            i += 2
            continue
        if text[i : i + tlen] == token:
            return True
        i += 1
    return False


def _split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        bs = 0
        k = len(s) - 2
        while k >= 0 and s[k] == "\\":
            bs += 1
            k -= 1
        if bs % 2 == 0:
            s = s[:-1]

    cells: list[str] = []
    buf: list[str] = []
    in_code = False
    in_math = ""
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_code:
            buf.append(ch)
            if ch == "`":
                in_code = False
            i += 1
            continue
        if in_math:
            if ch == "\\" and i + 1 < n:
                buf.append(ch)
                buf.append(s[i + 1])
                i += 2
                continue
            if in_math == "$$" and s[i : i + 2] == "$$":
                buf.append("$$")
                in_math = ""
                i += 2
                continue
            if in_math == "$" and ch == "$":
                buf.append("$")
                in_math = ""
                i += 1
                continue
            buf.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt == "|":
                buf.append("|")
                i += 2
                continue
            buf.append(ch)
            buf.append(nxt)
            i += 2
            continue
        if ch == "`" and _has_closing_token(s, i + 1, "`"):
            in_code = True
            buf.append(ch)
            i += 1
            continue
        if ch == "$":
            if s[i : i + 2] == "$$" and _has_closing_token(s, i + 2, "$$"):
                in_math = "$$"
                buf.append("$$")
                i += 2
                continue
            if _has_closing_token(s, i + 1, "$"):
                in_math = "$"
                buf.append("$")
                i += 1
                continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _parse_table_alignment(sep_cell: str) -> str:
    c = sep_cell.strip()
    if c.startswith(":") and c.endswith(":"):
        return "center"
    if c.endswith(":"):
        return "right"
    if c.startswith(":"):
        return "left"
    return ""


def _render_table(lines: list[str]) -> str:
    rows = [_split_table_row(ln) for ln in lines]
    if len(rows) < 2 or not rows[1] or not all(TABLE_SEP_RE.match(c) for c in rows[1]):
        return "".join(f"<p>{render_inline(ln)}</p>" for ln in lines)
    headers, sep_row, body = rows[0], rows[1], rows[2:]
    aligns = [_parse_table_alignment(c) for c in sep_row]
    def _align_attr(idx: int) -> str:
        if idx < len(aligns) and aligns[idx]:
            return f' style="text-align:{aligns[idx]}"'
        return ""

    ths = "".join(
        f"<th{_align_attr(idx)}>{render_inline(h)}</th>"
        for idx, h in enumerate(headers)
    )
    trs = []
    for row in body:
        tds = "".join(
            f"<td{_align_attr(idx)}>{render_inline(c)}</td>"
            for idx, c in enumerate(row)
        )
        trs.append(f"<tr>{tds}</tr>")
    return f'<div class="table-wrap"><table><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def render_widgets(widgets: Any) -> str:
    if not widgets:
        return ""
    if not isinstance(widgets, list):
        widgets = [widgets]
    blocks: list[str] = []
    for idx, w in enumerate(widgets, start=1):
        if isinstance(w, str):
            blocks.append(f'<div class="custom-widget" data-widget-idx="{idx}">{w}</div>')
        elif isinstance(w, dict):
            title = w.get("title", "")
            caption = w.get("caption", "")
            raw_html = w.get("html", "")
            head = ""
            if title or caption:
                t_html = f'<div class="widget-title">{render_inline(str(title))}</div>' if title else ""
                c_html = f'<div class="widget-caption">{render_inline(str(caption))}</div>' if caption else ""
                head = f'<div class="widget-head">{t_html}{c_html}</div>'
            blocks.append(
                f'<section class="custom-widget" data-widget-idx="{idx}">{head}<div class="widget-body">{raw_html}</div></section>'
            )
    return "\n".join(blocks)


def _normalize_diagram_list(raw: Any) -> list[Any]:
    if not raw:
        return []
    return raw if isinstance(raw, list) else [raw]


def _collect_diagrams(
    obj: Any,
    single_key: str = "diagram",
    plural_key: str = "diagrams",
) -> list[Any]:
    if not isinstance(obj, dict):
        return []
    out: list[Any] = []
    out.extend(_normalize_diagram_list(obj.get(single_key)))
    out.extend(_normalize_diagram_list(obj.get(plural_key)))
    return out


def _next_svg_scope_prefix() -> str:
    global _SVG_SCOPE_COUNTER
    _SVG_SCOPE_COUNTER += 1
    return f"d{_SVG_SCOPE_COUNTER}-"


def _scope_single_svg(svg_block: str, prefix: str) -> str:
    declared: list[str] = []
    seen: set[str] = set()
    for m in _SVG_ID_ATTR_RE.finditer(svg_block):
        raw_id = m.group(2) if m.group(2) is not None else (m.group(3) or "")
        if raw_id and raw_id not in seen:
            seen.add(raw_id)
            declared.append(raw_id)
    if not declared:
        return svg_block

    id_map = {
        old_id: (old_id if old_id.startswith(prefix) else f"{prefix}{old_id}")
        for old_id in declared
    }

    def repl_id(m: re.Match[str]) -> str:
        lead = m.group(1)
        if m.group(2) is not None:
            old_id = m.group(2)
            return f'{lead}"{id_map.get(old_id, old_id)}"'
        old_id = m.group(3) or ""
        return f"{lead}'{id_map.get(old_id, old_id)}'"

    def repl_url(m: re.Match[str]) -> str:
        quote = m.group(1)
        target = m.group(2)
        if target not in id_map:
            return m.group(0)
        return f"url({quote}#{id_map[target]}{quote})"

    def repl_href(m: re.Match[str]) -> str:
        lead = m.group(1)
        if m.group(2) is not None:
            target = m.group(2)[1:]
            if target not in id_map:
                return m.group(0)
            return f'{lead}"#{id_map[target]}"'
        target = (m.group(3) or "")[1:]
        if target not in id_map:
            return m.group(0)
        return f"{lead}'#{id_map[target]}'"

    def repl_aria(m: re.Match[str]) -> str:
        lead = m.group(1)
        is_double = m.group(2) is not None
        raw_val = m.group(2) if is_double else (m.group(3) or "")
        parts = raw_val.split()
        rewritten = [id_map.get(tok, tok) for tok in parts]
        joined = " ".join(rewritten)
        return f'{lead}"{joined}"' if is_double else f"{lead}'{joined}'"

    out = _SVG_ID_ATTR_RE.sub(repl_id, svg_block)
    out = _SVG_URL_REF_RE.sub(repl_url, out)
    out = _SVG_HREF_REF_RE.sub(repl_href, out)
    out = _SVG_ARIA_REFS_RE.sub(repl_aria, out)
    return out


def scope_svg_ids(svg_html: str, prefix: str) -> str:
    """Prefix all declared id attributes and matching internal references inside inline <svg> blocks."""
    if not svg_html or "<svg" not in svg_html.lower():
        return svg_html
    idx = 0

    def repl_svg(m: re.Match[str]) -> str:
        nonlocal idx
        idx += 1
        sub_prefix = prefix if idx == 1 else f"{prefix}s{idx}-"
        return _scope_single_svg(m.group(0), sub_prefix)

    return _SVG_BLOCK_RE.sub(repl_svg, svg_html)


def render_diagrams(
    raw: Any,
    *,
    default_open: bool = True,
    default_title: str = "示意图",
) -> str:
    """Render optional static inline SVG/HTML diagrams as collapsible details or figures."""
    items = _normalize_diagram_list(raw)
    if not items:
        return ""
    blocks: list[str] = []
    for idx, item in enumerate(items, start=1):
        title = ""
        caption = ""
        body = ""
        collapsible = True
        is_open = default_open
        if isinstance(item, str):
            body = item.strip()
        elif isinstance(item, dict):
            body = str(item.get("svg") or item.get("html") or "").strip()
            title = str(item.get("title") or "").strip()
            caption = str(item.get("caption") or "").strip()
            collapsible = bool(item.get("collapsible", True))
            is_open = bool(item.get("default_open", default_open))
        if not body:
            continue
        if "<svg" in body.lower():
            body = scope_svg_ids(body, _next_svg_scope_prefix())
        cap_html = (
            f'<figcaption class="diagram-caption">{render_inline(caption)}</figcaption>'
            if caption
            else ""
        )
        figure_html = f'<figure class="card-diagram" data-diagram-idx="{idx}">{body}{cap_html}</figure>'
        if collapsible:
            if title:
                sum_text = title if title.startswith("示意图") else f"示意图 · {title}"
            else:
                sum_text = default_title
            open_attr = " open" if is_open else ""
            blocks.append(
                f'<details class="diagram-fold"{open_attr}>'
                f'<summary>'
                f'<span class="diagram-summary-label">🖼️ {render_inline(sum_text)}</span>'
                f'<span class="diagram-fold-hint">展开 / 收起</span>'
                f'</summary>'
                f'<div class="diagram-fold-body">{figure_html}</div>'
                f'</details>'
            )
        else:
            title_html = (
                f'<div class="diagram-static-title">🖼️ {render_inline(title)}</div>'
                if title
                else ""
            )
            blocks.append(
                f'<div class="diagram-static">{title_html}{figure_html}</div>'
            )
    return "\n".join(blocks)


def make_doc_key(kind: str, data: dict[str, Any]) -> str:
    raw = str(data.get("doc_id") or data.get("title") or kind)
    digest = hashlib.sha1(f"{kind}:{raw}".encode("utf-8")).hexdigest()[:10]
    return f"swipe-review:{kind}:{digest}"


def _dedupe_id(raw_id: Any, fallback: str, seen: set[str]) -> str:
    base_id = str(raw_id if raw_id is not None else "").strip() or fallback
    cand = base_id
    suffix = 2
    while cand in seen:
        cand = f"{base_id}-{suffix}"
        suffix += 1
    seen.add(cand)
    return cand


def _normalize_choice_index(raw: Any, num_options: int) -> int:
    """Normalize a 0-based int or letter ('A'-'Z') choice answer into a valid index, or -1."""
    if num_options <= 0 or raw is None or isinstance(raw, bool):
        return -1
    if isinstance(raw, int):
        return raw if 0 <= raw < num_options else -1
    if isinstance(raw, str):
        s = raw.strip()
        if s.isdigit():
            idx = int(s)
            return idx if 0 <= idx < num_options else -1
        if len(s) == 1 and "A" <= s.upper() <= "Z":
            idx = ord(s.upper()) - ord("A")
            return idx if 0 <= idx < num_options else -1
    return -1


def _normalize_choice_indices(raw: Any, num_options: int) -> list[int]:
    if not isinstance(raw, list):
        single = _normalize_choice_index(raw, num_options)
        return [single] if single >= 0 else []
    out: list[int] = []
    seen: set[int] = set()
    for item in raw:
        idx = _normalize_choice_index(item, num_options)
        if idx >= 0 and idx not in seen:
            seen.add(idx)
            out.append(idx)
    return sorted(out)


def _flatten_search_parts(value: Any, out: list[str]) -> None:
    if value is None:
        return
    if isinstance(value, str):
        s = value.strip()
        if s:
            out.append(s)
    elif isinstance(value, list):
        for item in value:
            _flatten_search_parts(item, out)
    elif isinstance(value, dict):
        for k, v in value.items():
            if k in ("svg", "html"):
                continue
            _flatten_search_parts(v, out)
    else:
        s = str(value).strip()
        if s:
            out.append(s)


def _make_search_text(*parts: Any) -> str:
    chunks: list[str] = []
    for p in parts:
        _flatten_search_parts(p, chunks)
    joined = " ".join(chunks)
    joined = joined.replace("==", " ").replace("**", " ").replace("`", " ")
    return re.sub(r"\s+", " ", joined).strip().lower()


def _get_knowledge_href(data: dict[str, Any]) -> str:
    links = data.get("links")
    if isinstance(links, dict) and links.get("knowledge"):
        return sanitize_href(links["knowledge"])
    if data.get("knowledge_href"):
        return sanitize_href(data["knowledge_href"])
    return ""


def render_doc_nav(kind: str, data: dict[str, Any]) -> str:
    """Render subtle top navigation pill bar linking the four study documents when `links` is set."""
    links = data.get("links")
    if not isinstance(links, dict):
        return ""
    nav_specs = [
        ("knowledge", f'{render_ui_icon("book", 14)}<span>知识清单</span>'),
        ("plan", f'{render_ui_icon("calendar", 14)}<span>备考计划</span>'),
        ("day", f'{render_ui_icon("layers", 14)}<span>每日课程</span>'),
        ("errors", f'{render_ui_icon("note", 14)}<span>错题本</span>'),
    ]
    has_any = any(
        isinstance(links.get(k), str) and sanitize_href(links.get(k))
        for k in ("knowledge", "plan", "day", "errors", "prev_day", "next_day")
    )
    if not has_any:
        return ""

    pills: list[str] = []
    for k, label in nav_specs:
        href = sanitize_href(links.get(k))
        if k == kind:
            pills.append(f'<span class="doc-nav-pill is-active" aria-current="page">{label}</span>')
        elif href:
            pills.append(f'<a class="doc-nav-pill" href="{esc_attr(href)}">{label}</a>')

    prev_day = sanitize_href(links.get("prev_day"))
    next_day = sanitize_href(links.get("next_day"))
    if prev_day:
        pills.append(f'<a class="doc-nav-pill doc-nav-step" href="{esc_attr(prev_day)}">← 上一课</a>')
    if next_day:
        pills.append(f'<a class="doc-nav-pill doc-nav-step" href="{esc_attr(next_day)}">下一课 →</a>')

    return f'<nav class="doc-nav" aria-label="学习文档导航">{"".join(pills)}</nav>'


def render_mini_timer() -> str:
    """Compact optional stopwatch/countdown timer widget for plan & errors toolbars."""
    return (
        '<div class="mini-timer-control" data-mini-timer>'
        '<button type="button" class="btn-ghost theme-toggle-btn mini-timer-toggle" '
        'data-mini-timer-toggle aria-haspopup="true" aria-expanded="false" '
        'aria-label="学习计时器" title="学习计时器">'
        f'{render_ui_icon("clock", 15)}'
        '<span class="mini-timer-readout" data-mini-timer-readout hidden>00:00</span></button>'
        '<div class="mini-timer-popover" data-mini-timer-popover role="dialog" aria-label="学习计时器" hidden>'
        '<div class="mini-timer-head">'
        '<span class="mini-timer-title">专注计时</span>'
        '<div class="mini-timer-modes" role="group" aria-label="计时模式">'
        '<button type="button" class="mini-timer-mode active" data-mt-mode="stopwatch" aria-pressed="true">正计时</button>'
        '<button type="button" class="mini-timer-mode" data-mt-mode="countdown" aria-pressed="false">倒计时</button>'
        '</div></div>'
        '<div class="mini-timer-display" data-mt-display>00:00</div>'
        '<div class="mini-timer-presets" data-mt-presets hidden>'
        '<button type="button" class="mini-timer-preset" data-mt-min="5">5分</button>'
        '<button type="button" class="mini-timer-preset active" data-mt-min="15">15分</button>'
        '<button type="button" class="mini-timer-preset" data-mt-min="30">30分</button>'
        '<input type="number" class="mini-timer-custom" data-mt-custom min="1" max="180" value="15" aria-label="自定义倒计时分钟">'
        '</div>'
        '<div class="mini-timer-actions">'
        '<button type="button" class="btn-primary mini-timer-btn" data-mt-start>开始</button>'
        '<button type="button" class="btn-ghost mini-timer-btn" data-mt-reset>重置</button>'
        '</div></div></div>'
    )




def render_knowledge(data: dict[str, Any]) -> tuple[str, str]:
    raw_items = data.get("items") or []
    items = [it for it in raw_items if isinstance(it, dict)]
    modules: list[str] = []
    seen_mods: set[str] = set()
    map_cfg = data.get("map")
    if isinstance(map_cfg, dict):
        for mod in (map_cfg.get("modules") or []):
            if isinstance(mod, dict):
                m_name = str(mod.get("name") or "").strip()
                if m_name and m_name not in seen_mods:
                    seen_mods.add(m_name)
                    modules.append(m_name)
    for it in items:
        m_name = str(it.get("module") or "").strip() or "未分组"
        if m_name not in seen_mods:
            seen_mods.add(m_name)
            modules.append(m_name)
    priorities = ["高", "中", "低"]

    header_bits = []
    if data.get("subject"):
        header_bits.append(f'<span class="pill">{html.escape(str(data["subject"]))}</span>')
    if data.get("status"):
        header_bits.append(f'<span class="pill pill-warn">{html.escape(str(data["status"]))}</span>')

    evidence_html = ""
    if data.get("evidence_note"):
        evidence_html = f'<div class="callout">{render_rich_block(data["evidence_note"])}</div>'

    map_html = ""
    if isinstance(map_cfg, dict) and (map_cfg.get("modules") or []):
        cards = []
        for mod in (map_cfg.get("modules") or []):
            if not isinstance(mod, dict):
                continue
            reqs = mod.get("requires") or []
            req_html = (
                f'<div class="map-meta">前置：{"、".join(html.escape(str(r)) for r in reqs)}</div>'
                if reqs
                else '<div class="map-meta">基础起点模块</div>'
            )
            item_tags = "".join(
                f'<a class="mini-tag mini-tag-link" href="#kp-{esc_attr(k)}" data-jump="kp-{esc_attr(k)}">{html.escape(str(k))}</a>'
                for k in (mod.get("items") or [])
            )
            mod_name = str(mod.get("name") or "")
            cards.append(
                f'<div class="map-node" role="button" tabindex="0" aria-pressed="false" data-filter-module="{esc_attr(mod_name)}">'
                f'<div class="map-node-head"><span class="map-id">{html.escape(str(mod.get("id") or ""))}</span>'
                f'<span class="map-title">{html.escape(mod_name)}</span></div>'
                f'<div class="map-summary">{render_inline(str(mod.get("summary") or ""))}</div>'
                f'{req_html}<div class="map-tags">{item_tags}</div></div>'
            )
        map_title = html.escape(str(map_cfg.get("title") or "知识模块关系"))
        map_html = (
            f'<section class="card map-section"><div class="section-head"><h2>{map_title}</h2>'
            f'<span class="muted">点击模块卡片可快速筛选，点击编号可直达条目</span></div>'
            f'<div class="map-grid">{"".join(cards)}</div></section>'
        )

    mod_btns = ['<button type="button" class="chip active" data-mod="ALL" aria-pressed="true">全部模块</button>'] + [
        f'<button type="button" class="chip" data-mod="{esc_attr(m)}" aria-pressed="false">{html.escape(m)}</button>' for m in modules
    ]
    prio_btns = ['<button type="button" class="chip active" data-prio="ALL" aria-pressed="true">全部优先级</button>'] + [
        f'<button type="button" class="chip" data-prio="{esc_attr(p)}" aria-pressed="false">{html.escape(p)}优先</button>'
        for p in priorities
        if any(str(it.get("priority") or "") == p for it in items)
    ]

    cards_html: list[str] = []
    states = ["未掌握", "掌握待测", "学习中", "薄弱", "范围待核", "已掌握"]
    seen_ids: set[str] = set()
    for idx, it in enumerate(items, start=1):
        kid = _dedupe_id(it.get("id"), f"K{idx:02d}", seen_ids)
        mod = str(it.get("module") or "").strip() or "未分组"
        prio = str(it.get("priority") or "中")
        init_status = str(it.get("status") or "掌握待测")
        if init_status not in states:
            init_status = "掌握待测"
        prereqs = it.get("prerequisites") or []
        prereq_html = (
            " ".join(
                f'<button type="button" class="ref-link" data-jump="kp-{esc_attr(p)}">{html.escape(str(p))}</button>'
                for p in prereqs
            )
            if prereqs
            else '<span class="muted">无前置</span>'
        )
        tasks = it.get("tasks") or []
        if isinstance(tasks, str):
            tasks = [tasks]
        tasks_html = (
            "<ul>" + "".join(f"<li>{render_inline(str(t))}</li>" for t in tasks) + "</ul>"
            if tasks
            else ""
        )
        state_btns = "".join(
            f'<button type="button" class="state-btn" data-status="{esc_attr(s)}" aria-pressed="false">{html.escape(s)}</button>'
            for s in states
        )
        search_txt = _make_search_text(
            kid,
            mod,
            it.get("title"),
            prio,
            it.get("concept"),
            it.get("conditions"),
            tasks,
            it.get("verification"),
            it.get("source"),
            it.get("tags"),
        )
        cards_html.append(
            f'<article class="card kp-card" id="kp-{esc_attr(kid)}" data-id="{esc_attr(kid)}" '
            f'data-module="{esc_attr(mod)}" data-priority="{esc_attr(prio)}" '
            f'data-default-status="{esc_attr(init_status)}" data-search="{esc_attr(search_txt)}">'
            f'<div class="kp-top">'
            f'<div class="kp-title-wrap"><span class="badge-id">{html.escape(kid)}</span>'
            f'<span class="pill">{html.escape(mod)}</span>'
            f'<span class="pill prio-{esc_attr(prio)}">{html.escape(prio)}优先</span>'
            f'<h3>{render_inline(str(it.get("title") or ""))}</h3></div>'
            f'<div class="state-group" role="group" aria-label="掌握状态">{state_btns}</div>'
            f'</div>'
            f'<div class="kp-body">'
            f'<div class="kv"><span class="k">核心概念</span><div class="v">{render_rich_block(it.get("concept"))}</div></div>'
            + (f'<div class="kv"><span class="k">适用条件</span><div class="v">{render_rich_block(it.get("conditions"))}</div></div>' if it.get("conditions") else "")
            + f'<div class="kv"><span class="k">前置编号</span><div class="v">{prereq_html}</div></div>'
            + (f'<div class="kv"><span class="k">典型任务</span><div class="v">{tasks_html}</div></div>' if tasks_html else "")
            + (f'<div class="kv"><span class="k">验收方法</span><div class="v">{render_rich_block(it.get("verification"))}</div></div>' if it.get("verification") else "")
            + (f'<div class="kv"><span class="k">材料依据</span><div class="v muted">{render_rich_block(it.get("source"))}</div></div>' if it.get("source") else "")
            + '</div></article>'
        )

    status_opts = ['<option value="ALL">全部状态</option>'] + [
        f'<option value="{esc_attr(s)}">{html.escape(s)}</option>' for s in states
    ]
    doc_nav_html = render_doc_nav("knowledge", data)

    body = f"""
{doc_nav_html}
<header class="page-header">
  <div class="header-pills">{"".join(header_bits)}</div>
  <h1>{render_inline(str(data.get("title") or "知识清单"))}</h1>
  {evidence_html}
  <div class="progress-wrap">
    <div class="progress-meta"><span>已掌握进度</span><span id="kp-progress-text">0 / {len(items)}</span></div>
    <div class="progress-bar"><div id="kp-progress-fill" class="progress-fill"></div></div>
  </div>
</header>
{map_html}
{render_widgets(data.get("widgets"))}
<section class="toolbar card">
  <input id="kp-search" class="search-input" type="search" placeholder="搜索知识点编号、标题、概念或来源…" aria-label="搜索知识点">
  <div class="filter-row">{"".join(mod_btns)}</div>
  <div class="filter-row">{"".join(prio_btns)}
    <select id="kp-status-filter" class="select-input" aria-label="按掌握状态筛选">
      {"".join(status_opts)}
    </select>
    <button type="button" id="kp-copy-btn" class="btn-primary">复制掌握进度摘要</button>
    <div class="toolbar-controls">
      {render_palette_picker()}
      {render_about_button()}
      {render_theme_toggle_button()}
    </div>
  </div>
  <div class="filter-status-bar"><span class="filter-count" id="kp-match-count">显示 {len(items)} / {len(items)} 条</span></div>
</section>
<main class="stack" id="kp-list">{"".join(cards_html)}</main>
<div class="empty-state card" id="kp-empty" hidden>
  <p>没有匹配的知识点条目</p>
  <button type="button" class="btn-ghost" id="kp-reset-filters">重置筛选</button>
</div>
"""
    return body, load_asset("page_knowledge.js")


def render_plan(data: dict[str, Any]) -> tuple[str, str]:
    raw_phases = data.get("phases") or []
    phases = [p for p in raw_phases if isinstance(p, dict)]
    raw_days = data.get("days") or []
    days = [d for d in raw_days if isinstance(d, dict)]
    knowledge_href = _get_knowledge_href(data)

    meta_items = []
    for label, key in [
        ("考试/目标日", "exam_date"),
        ("规划周期", "date_range"),
        ("每日时间", "daily_budget"),
    ]:
        if data.get(key):
            meta_items.append(f'<div class="meta-box"><span>{label}</span><strong>{html.escape(str(data[key]))}</strong></div>')

    diag_html = ""
    if data.get("baseline") or data.get("missing_materials"):
        parts = []
        if data.get("baseline"):
            parts.append(f'<div><strong>起点诊断：</strong>{render_inline(str(data["baseline"]))}</div>')
        if data.get("missing_materials"):
            parts.append(f'<div class="warn-text"><strong>材料缺口：</strong>{render_inline(str(data["missing_materials"]))}</div>')
        diag_html = f'<div class="callout">{"".join(parts)}</div>'

    seen_phase_ids: set[str] = set()
    phase_cards = []
    phase_entries: list[tuple[str, str]] = []
    for idx, p in enumerate(phases, start=1):
        pid = _dedupe_id(p.get("id"), f"P{idx}", seen_phase_ids)
        pname = str(p.get("name") or pid)
        phase_entries.append((pid, pname))
        phase_cards.append(
            f'<button type="button" class="phase-card" data-phase-btn="{esc_attr(pid)}" aria-pressed="false">'
            f'<div class="phase-top"><span class="badge-id">{html.escape(pid)}</span>'
            f'<span class="muted">{html.escape(str(p.get("dates") or ""))}</span></div>'
            f'<h3>{html.escape(pname)}</h3>'
            f'<p>{render_inline(str(p.get("goal") or ""))}</p>'
            + (f'<div class="phase-gate"><strong>切换标准：</strong>{render_inline(str(p["gate"]))}</div>' if p.get("gate") else "")
            + "</button>"
        )
    phases_html = (
        f'<section class="card"><div class="section-head"><h2>阶段路线</h2>'
        f'<span class="muted">点击阶段筛选下方逐日任务</span></div>'
        f'<div class="phase-grid">{"".join(phase_cards)}</div></section>'
        if phase_cards
        else ""
    )

    phase_filter_btns = ['<button type="button" class="chip active" data-phase="ALL" aria-pressed="true">全部阶段</button>'] + [
        f'<button type="button" class="chip" data-phase="{esc_attr(pid)}" aria-pressed="false">{html.escape(pname)}</button>'
        for pid, pname in phase_entries
    ]

    day_cards = []
    total_tasks = 0
    seen_day_ids: set[str] = set()
    for idx, d in enumerate(days, start=1):
        did = _dedupe_id(d.get("id"), f"D{idx:03d}", seen_day_ids)
        phase_id = str(d.get("phase") or "")
        k_list = d.get("knowledge_ids") or []
        if knowledge_href:
            kids = "".join(
                f'<a class="mini-tag mini-tag-link" href="{esc_attr(knowledge_href)}#kp-{esc_attr(k)}">{html.escape(str(k))}</a>'
                for k in k_list
            )
        else:
            kids = "".join(f'<span class="mini-tag">{html.escape(str(k))}</span>' for k in k_list)
        tasks = d.get("tasks") or []
        if isinstance(tasks, str):
            tasks = [tasks]
        if not tasks:
            tasks = [str(d.get("title") or "完成当日学习任务")]
        task_items = []
        for t_idx, t in enumerate(tasks):
            tid = f"{did}::T{t_idx+1}"
            total_tasks += 1
            task_items.append(
                f'<label class="check-item"><input type="checkbox" class="plan-check" data-task-id="{esc_attr(tid)}">'
                f'<span>{render_inline(str(t))}</span></label>'
            )
        day_href = sanitize_href(d.get("href") or d.get("lesson_href") or "")
        day_title_html = render_inline(str(d.get("title") or ""))
        if day_href:
            day_heading_html = f'<h3><a class="day-title-link" href="{esc_attr(day_href)}">{day_title_html}</a></h3>'
            day_open_html = f'<a class="day-open-link" href="{esc_attr(day_href)}">进入课程 →</a>'
        else:
            day_heading_html = f'<h3>{day_title_html}</h3>'
            day_open_html = ""
        search_txt = _make_search_text(
            did,
            d.get("date"),
            phase_id,
            d.get("title"),
            k_list,
            tasks,
            d.get("quota"),
            d.get("deliverable"),
        )
        day_cards.append(
            f'<article class="card day-plan-card" data-day-id="{esc_attr(did)}" data-phase="{esc_attr(phase_id)}" '
            f'data-search="{esc_attr(search_txt)}">'
            f'<div class="kp-top"><div class="kp-title-wrap"><span class="badge-id">{html.escape(did)}</span>'
            + (f'<span class="pill">{html.escape(str(d["date"]))}</span>' if d.get("date") else "")
            + (f'<span class="pill">{html.escape(str(d["duration"]))}</span>' if d.get("duration") else "")
            + f'{day_heading_html}</div>'
            f'<div class="day-head-right">{day_open_html}<div class="day-status-pill" id="status-{esc_attr(did)}">未开始</div></div></div>'
            + (f'<div class="tag-row"><span class="k">关联知识点：</span>{kids}</div>' if kids else "")
            + f'<div class="checklist">{"".join(task_items)}</div>'
            + (f'<div class="day-meta"><strong>配额/训练：</strong>{render_inline(str(d["quota"]))}</div>' if d.get("quota") else "")
            + (f'<div class="day-meta"><strong>当日验收：</strong>{render_inline(str(d["deliverable"]))}</div>' if d.get("deliverable") else "")
            + "</article>"
        )

    rules_html = ""
    review_metrics = data.get("review_metrics") or []
    adjustment_rules = data.get("adjustment_rules") or []
    if review_metrics or adjustment_rules:
        m_li = "".join(f"<li>{render_inline(str(x))}</li>" for x in review_metrics)
        r_li = "".join(f"<li>{render_inline(str(x))}</li>" for x in adjustment_rules)
        rules_html = (
            '<details class="card fold-card"><summary>复盘指标与动态调整规则</summary><div class="fold-body">'
            + (f'<h4>复盘追踪指标</h4><ul>{m_li}</ul>' if m_li else "")
            + (f'<h4>触发调整规则</h4><ul>{r_li}</ul>' if r_li else "")
            + "</div></details>"
        )

    doc_nav_html = render_doc_nav("plan", data)

    body = f"""
{doc_nav_html}
<header class="page-header">
  <div class="header-pills"><span class="pill">{html.escape(str(data.get("subject") or "备考计划"))}</span></div>
  <h1>{render_inline(str(data.get("title") or "备考计划"))}</h1>
  <div class="meta-grid">{"".join(meta_items)}</div>
  {diag_html}
  <div class="progress-wrap">
    <div class="progress-meta"><span>任务完成进度</span><span id="plan-progress-text">0 / {total_tasks}</span></div>
    <div class="progress-bar"><div id="plan-progress-fill" class="progress-fill"></div></div>
  </div>
</header>
{phases_html}
{render_widgets(data.get("widgets"))}
<section class="toolbar card">
  <input id="plan-search" class="search-input" type="search" placeholder="搜索日期、任务、知识点编号或验收标准…" aria-label="搜索备考计划">
  <div class="filter-row">
    {"".join(phase_filter_btns)}
    <label class="toggle-chip"><input type="checkbox" id="plan-only-open"> 仅看未完成</label>
    <button type="button" id="plan-copy-btn" class="btn-primary">复制计划进度摘要</button>
    <div class="toolbar-controls">
      {render_mini_timer()}
      {render_palette_picker()}
      {render_about_button()}
      {render_theme_toggle_button()}
    </div>
  </div>
  <div class="filter-status-bar"><span class="filter-count" id="plan-match-count">显示 {len(days)} / {len(days)} 条</span></div>
</section>
<main class="stack" id="plan-list">{"".join(day_cards)}</main>
<div class="empty-state card" id="plan-empty" hidden>
  <p>没有匹配的计划条目</p>
  <button type="button" class="btn-ghost" id="plan-reset-filters">重置筛选</button>
</div>
{rules_html}
"""
    return body, load_asset("page_plan.js")


EXERCISE_EVAL_OPTIONS: tuple[str, ...] = ("独立做对", "看提示做对", "提示后无思路", "做错", "与答案解法不一样/不确定对错")


def render_exercise_card(ex: dict[str, Any], prefix: str) -> str:
    ex_id = str(ex.get("id") or prefix)
    ex_type = str(ex.get("type") or "练习")
    ex_src = str(ex.get("source") or "")
    ex_title = str(ex.get("title") or "").strip()
    hints = ex.get("hints") or []
    if isinstance(hints, str):
        hints = [hints]

    hint_blocks = []
    for idx, h in enumerate(hints, start=1):
        hint_blocks.append(
            f'<details class="fold-sub"><summary>提示 {idx}</summary>'
            f'<div class="fold-body">{render_rich_block(h)}</div></details>'
        )

    sol_html = render_rich_block(ex.get("solution"))
    prompt_diagrams_html = render_diagrams(
        _collect_diagrams(ex, "diagram", "diagrams"),
        default_open=False,
        default_title="题干示意图",
    )
    sol_diagrams_html = render_diagrams(
        _collect_diagrams(ex, "solution_diagram", "solution_diagrams"),
        default_open=True,
        default_title="解答示意图",
    )
    sol_body = f"{sol_html}{sol_diagrams_html}"
    comp_html = (
        f'<div class="ex-compare"><strong>变式对照：</strong>{render_inline(str(ex["comparison"]))}</div>'
        if ex.get("comparison")
        else ""
    )
    eval_btns = "".join(
        f'<button type="button" class="eval-btn" data-eval="{esc_attr(lbl)}" aria-pressed="false">{html.escape(lbl)}</button>'
        for lbl in EXERCISE_EVAL_OPTIONS
    )

    return f"""
<article class="exercise-card" data-ex-id="{esc_attr(ex_id)}">
  <div class="ex-head">
    <div class="ex-title-wrap">
      <span class="badge-id">{html.escape(ex_id)}</span>
      <span class="pill">{html.escape(ex_type)}</span>
      {f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else ""}
      {f'<h4 class="ex-custom-title">{render_inline(ex_title)}</h4>' if ex_title else ""}
    </div>
    <div class="eval-group" role="group" aria-label="作答自评">{eval_btns}</div>
  </div>
  <div class="ex-prompt">{render_rich_block(ex.get("prompt"))}</div>
  {prompt_diagrams_html}
  {comp_html}
  <div class="scratch-wrap">
    <div class="answer-mode-bar" role="group" aria-label="作答方式">
      <span class="answer-mode-label">作答方式：</span>
      <button type="button" class="mode-btn active" data-mode="typst" aria-pressed="true">Typst 输入</button>
      <button type="button" class="mode-btn" data-mode="latex" aria-pressed="false">LaTeX 输入</button>
      <button type="button" class="mode-btn" data-mode="image" aria-pressed="false">答案在图片上</button>
    </div>
    <div class="typst-pane">
      <div class="math-toolbar-wrap">
        <button type="button" class="math-toolbar-toggle" aria-expanded="false">∑ 常用符号 ▾</button>
        <div class="math-symbol-bar" role="toolbar" aria-label="快捷数学符号" hidden></div>
      </div>
      <textarea class="scratch-input" rows="3" placeholder="在这里写下作答与步骤（自动本地保存；输入 $$...$$ 或 $...$ 可直接写 Typst 公式并在下方实时预览）…"></textarea>
      <div class="scratch-preview" hidden>
        <div class="scratch-preview-label">Typst 公式预览</div>
        <div class="scratch-preview-body"></div>
      </div>
    </div>
    <div class="image-answer-placeholder" hidden>
      <div class="image-placeholder-badge">答案在图片上 · {html.escape(ex_id)}</div>
      <div class="image-placeholder-hint">本题已留空占位，完成后请随 HTML 截图一并发送本题的手写 / 图片答案；也可以先在纸上标好题号，待全部练习完成后统一拍一张总的照片一并发送。</div>
    </div>
  </div>
  <div class="ex-folds">
    {"".join(hint_blocks)}
    {f'<details class="fold-sub solution-fold"><summary>展开逐步解析与答案</summary><div class="fold-body">{sol_body}</div></details>' if sol_body else ""}
  </div>
</article>
"""


def _render_classic_dialogue(raw_dialogue: Any) -> str:
    if not raw_dialogue:
        return ""
    items = raw_dialogue if isinstance(raw_dialogue, list) else [raw_dialogue]
    rows: list[str] = []
    for idx, item in enumerate(items, start=1):
        role = "teacher"
        emoji = "💬"
        txt = ""
        plain = ""
        if isinstance(item, dict):
            r = str(item.get("role") or "teacher").strip().lower()
            role = r if r in ("teacher", "student", "tip", "warn") else "teacher"
            default_emoji = {"student": "🙋", "tip": "💡", "warn": "⚠️"}.get(role, "💬")
            emoji = str(item.get("emoji") or item.get("avatar") or default_emoji).strip() or default_emoji
            txt = item.get("text") or item.get("body") or item.get("content") or ""
            plain = item.get("plain") or ""
        else:
            txt = str(item)
        body_html = render_rich_block(txt)
        if not body_html:
            continue
        plain_html = (
            f'<details class="classic-plain-note"><summary>大白话补充</summary><div class="fold-body">{render_rich_block(plain)}</div></details>'
            if plain
            else ""
        )
        rows.append(
            f'<div class="classic-msg role-{esc_attr(role)}" data-msg-idx="{idx}">'
            f'<span class="classic-avatar" aria-hidden="true">{html.escape(emoji)}</span>'
            f'<div class="classic-bubble">{body_html}{plain_html}</div></div>'
        )
    return f'<div class="classic-dialogue">{"".join(rows)}</div>' if rows else ""


def _render_classic_explanation(raw_exp: Any) -> str:
    if raw_exp is None:
        return ""
    if isinstance(raw_exp, str):
        return render_rich_block(raw_exp)
    if isinstance(raw_exp, dict):
        items: list[Any] = [raw_exp]
    elif isinstance(raw_exp, list):
        if not any(isinstance(x, dict) for x in raw_exp):
            return render_rich_block(raw_exp)
        items = raw_exp
    else:
        return render_rich_block(raw_exp)

    blocks: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            rendered = render_rich_block(item)
            if rendered:
                blocks.append(rendered)
            continue
        parts: list[str] = []
        c_title = str(item.get("title") or "").strip()
        if c_title:
            parts.append(f'<h3 class="classic-concept-title">{render_inline(c_title)}</h3>')

        raw_board = item.get("board")
        if raw_board:
            b_items = raw_board if isinstance(raw_board, list) else [raw_board]
            b_cards: list[str] = []
            for b in b_items:
                if isinstance(b, dict):
                    b_label = str(b.get("label") or "").strip()
                    b_content = b.get("content") if b.get("content") is not None else (b.get("body") if b.get("body") is not None else b.get("text"))
                    b_accent = " is-accent" if b.get("accent") else ""
                    b_body = render_rich_block(b_content)
                    b_diag = render_diagrams(_collect_diagrams(b), default_open=True, default_title="板书示意图")
                    if b_body or b_diag:
                        lbl_html = f'<div class="classic-board-label">{render_inline(b_label)}</div>' if b_label else ""
                        b_cards.append(f'<div class="classic-board-block{b_accent}">{lbl_html}{b_body}{b_diag}</div>')
                else:
                    b_body = render_rich_block(b)
                    if b_body:
                        b_cards.append(f'<div class="classic-board-block">{b_body}</div>')
            if b_cards:
                parts.append(f'<div class="classic-board">{"".join(b_cards)}</div>')

        if item.get("body"):
            parts.append(f'<div class="classic-concept-body">{render_rich_block(item.get("body"))}</div>')

        c_diags = render_diagrams(_collect_diagrams(item), default_open=True, default_title="概念示意图")
        if c_diags:
            parts.append(c_diags)

        dlg_html = _render_classic_dialogue(item.get("dialogue"))
        if dlg_html:
            parts.append(dlg_html)

        if item.get("takeaway"):
            parts.append(
                f'<div class="classic-takeaway"><strong>一句话记住：</strong>{render_inline(str(item["takeaway"]))}</div>'
            )

        plain_val = item.get("plain")
        analogy_val = item.get("analogy")
        if plain_val or analogy_val:
            int_parts: list[str] = []
            if plain_val:
                int_parts.append(f'<div><strong>大白话：</strong>{render_rich_block(plain_val)}</div>')
            if analogy_val:
                int_parts.append(f'<div><strong>直觉类比：</strong>{render_inline(str(analogy_val))}</div>')
            parts.append(f'<div class="classic-intuition">{"".join(int_parts)}</div>')

        if parts:
            blocks.append(f'<section class="classic-concept">{"".join(parts)}</section>')

    return "\n".join(blocks)


def _render_classic_quick_check(qc: dict[str, Any], qid: str) -> str:
    title = str(qc.get("title") or "3 秒快检").strip()
    prompt_html = render_rich_block(qc.get("prompt"))
    diag_html = render_diagrams(_collect_diagrams(qc), default_open=False, default_title="快检示意图")
    options = qc.get("options") or []
    if not isinstance(options, list):
        options = []
    raw_answer = qc.get("answer")
    raw_type = str(qc.get("type") or "").strip().lower()
    if raw_type == "fill" or not options:
        qc_mode = "fill"
    elif raw_type == "multi" or isinstance(raw_answer, list):
        qc_mode = "multi"
    else:
        qc_mode = "single"

    expl_parts: list[str] = []
    if qc.get("explanation"):
        expl_parts.append(render_rich_block(qc.get("explanation")))
    if qc.get("plain"):
        expl_parts.append(f'<div class="classic-qc-plain"><strong>大白话：</strong>{render_rich_block(qc.get("plain"))}</div>')
    expl_html = "".join(expl_parts)

    if qc_mode == "fill":
        if isinstance(raw_answer, list):
            accepted = [str(a).strip() for a in raw_answer if str(a).strip()]
        elif raw_answer is not None:
            accepted = [str(raw_answer).strip()]
        else:
            accepted = []
        ans_attr = esc_attr(json.dumps(accepted, ensure_ascii=False))
        control_html = (
            '<div class="classic-qc-fill-row">'
            '<input type="text" class="search-input classic-qc-input" placeholder="输入你的答案…" aria-label="快检填空输入">'
            '<button type="button" class="btn-primary classic-qc-submit">核对答案</button>'
            '</div>'
        )
    elif qc_mode == "multi":
        ans_indices = _normalize_choice_indices(raw_answer, len(options))
        ans_attr = esc_attr(json.dumps(ans_indices))
        opts_html = "".join(
            f'<button type="button" class="classic-qc-opt" data-opt-idx="{idx}" aria-pressed="false">'
            f'<span class="classic-qc-letter">{chr(65 + idx)}</span><span>{render_inline(str(opt))}</span></button>'
            for idx, opt in enumerate(options)
        )
        control_html = (
            f'<div class="classic-qc-options" role="group" aria-label="多选选项">{opts_html}</div>'
            '<div class="classic-qc-multi-actions"><button type="button" class="btn-primary classic-qc-submit">提交多选</button></div>'
        )
    else:
        ans_idx = _normalize_choice_index(raw_answer, len(options))
        ans_attr = esc_attr(str(ans_idx))
        opts_html = "".join(
            f'<button type="button" class="classic-qc-opt" data-opt-idx="{idx}" aria-pressed="false">'
            f'<span class="classic-qc-letter">{chr(65 + idx)}</span><span>{render_inline(str(opt))}</span></button>'
            for idx, opt in enumerate(options)
        )
        control_html = f'<div class="classic-qc-options" role="group" aria-label="单选选项">{opts_html}</div>'

    expl_div = f'<div class="classic-qc-expl">{expl_html}</div>' if expl_html else ""
    return (
        f'<section class="classic-qc" data-qc-id="{esc_attr(qid)}" data-qc-mode="{esc_attr(qc_mode)}" data-qc-answer="{ans_attr}">'
        f'<div class="classic-qc-head"><span class="pill pill-accent">{render_ui_icon("spark", 13)}<span>3 秒快检</span></span><h4>{render_inline(title)}</h4></div>'
        f'<div class="classic-qc-prompt">{prompt_html}</div>'
        f'{diag_html}'
        f'{control_html}'
        f'<div class="classic-qc-feedback" hidden>'
        f'<div class="classic-qc-verdict"></div>'
        f'{expl_div}'
        f'</div></section>'
    )


def render_day(data: dict[str, Any]) -> tuple[str, str]:
    pills = []
    for key, cls in [("date", "pill"), ("mode", "pill pill-accent"), ("duration", "pill")]:
        if data.get(key):
            pills.append(f'<span class="{cls}">{html.escape(str(data[key]))}</span>')

    goals_li = "".join(f"<li>{render_inline(str(g))}</li>" for g in (data.get("goals") or []))
    prereq_tags = "".join(f'<span class="mini-tag">{render_inline(str(p))}</span>' for p in (data.get("prerequisites") or []))

    map_html = ""
    map_cfg = data.get("map")
    if isinstance(map_cfg, dict) and (map_cfg.get("steps") or []):
        steps_html = "".join(
            f'<div class="path-node"><div class="path-num">{i+1:02d}</div>'
            f'<div class="path-title">{render_inline(str(s.get("title") or ""))}</div>'
            f'<div class="path-detail">{render_inline(str(s.get("detail") or ""))}</div></div>'
            for i, s in enumerate(map_cfg.get("steps") or [])
            if isinstance(s, dict)
        )
        map_html = (
            f'<section class="card"><div class="section-head"><h2>{html.escape(str(map_cfg.get("title") or "今日学习路径"))}</h2></div>'
            f'<div class="path-grid">{steps_html}</div></section>'
        )

    intro_dlg = _render_classic_dialogue(data.get("intro_dialogue"))
    intro_html = (
        f'<section class="card classic-intro-dialogue"><h2>课前导语</h2>{intro_dlg}</section>'
        if intro_dlg
        else ""
    )

    units = [u for u in (data.get("units") or []) if isinstance(u, dict)]
    seen_uids: set[str] = set()
    unit_ids = [_dedupe_id(u.get("id"), f"U{i+1}", seen_uids) for i, u in enumerate(units)]
    nav_links = [
        f'<a class="nav-pill" href="#unit-{esc_attr(unit_ids[i])}">{html.escape(str(u.get("title") or f"单元 {i+1}"))}</a>'
        for i, u in enumerate(units)
    ]
    mixed = [m for m in (data.get("mixed_exercises") or []) if isinstance(m, dict)]
    if mixed:
        nav_links.append('<a class="nav-pill" href="#mixed-section">跨单元混合练习</a>')

    units_html: list[str] = []
    seen_qc_ids: set[str] = set()
    seen_ex_ids: set[str] = set()
    for i, u in enumerate(units, start=1):
        uid = unit_ids[i - 1]
        pitfalls = u.get("pitfalls") or []
        pit_items = []
        for p in pitfalls:
            if isinstance(p, dict):
                p_parts = []
                p_title = str(p.get("title") or "").strip()
                if p_title:
                    p_parts.append(f'<div class="pitfall-title"><strong>{render_inline(p_title)}</strong></div>')
                p_trap = p.get("trap") or p.get("mistake") or p.get("body")
                p_fix = p.get("fix") or p.get("rule")
                p_plain = p.get("plain")
                if p_trap:
                    p_parts.append(f'<div class="pitfall-part"><span class="pitfall-tag">踩坑</span><div>{render_rich_block(p_trap)}</div></div>')
                if p_fix:
                    p_parts.append(f'<div class="pitfall-part"><span class="pitfall-tag is-fix">铁律</span><div>{render_rich_block(p_fix)}</div></div>')
                if p_plain:
                    p_parts.append(f'<div class="pitfall-plain muted">{render_rich_block(p_plain)}</div>')
                p_diag = render_diagrams(_collect_diagrams(p), default_open=True, default_title="避坑示意图")
                if p_diag:
                    p_parts.append(p_diag)
                pit_items.append(f"<li>{''.join(p_parts)}</li>")
            else:
                pit_items.append(f"<li>{render_rich_block(p)}</li>")
        pit_html = (
            '<div class="callout warn"><strong>条件与易错点</strong><ul>'
            + "".join(pit_items)
            + "</ul></div>"
            if pit_items
            else ""
        )

        qc_blocks = []
        for q_idx, qc in enumerate(u.get("quick_checks") or [], start=1):
            if not isinstance(qc, dict):
                continue
            qid = _dedupe_id(qc.get("id"), f"{uid}-QC{q_idx}", seen_qc_ids)
            qc_blocks.append(_render_classic_quick_check(qc, qid))
        qc_html = f'<div class="stack-tight classic-qc-list">{"".join(qc_blocks)}</div>' if qc_blocks else ""

        examples_html: list[str] = []
        for j, ex in enumerate(u.get("examples") or [], start=1):
            if not isinstance(ex, dict):
                continue
            ex_steps = ex.get("steps") or []
            steps_li = []
            for s_idx, step in enumerate(ex_steps, start=1):
                if isinstance(step, dict):
                    board_raw = step.get("board")
                    action_raw = step.get("action")
                    talk_raw = step.get("talk")
                    reason_raw = step.get("reason")
                    step_parts: list[str] = []
                    if board_raw and action_raw and str(board_raw).strip() != str(action_raw).strip():
                        step_parts.append(f'<div class="step-board">{render_rich_block(board_raw)}</div>')
                        step_parts.append(f'<div class="step-action">{render_rich_block(action_raw)}</div>')
                    elif action_raw:
                        step_parts.append(f'<div class="step-action">{render_rich_block(action_raw)}</div>')
                    elif board_raw:
                        step_parts.append(f'<div class="step-action">{render_rich_block(board_raw)}</div>')
                    if talk_raw:
                        step_parts.append(f'<div class="step-talk">{render_rich_block(talk_raw)}</div>')
                    if reason_raw and str(reason_raw).strip() != str(talk_raw or "").strip():
                        step_parts.append(f'<div class="step-reason"><strong>理由：</strong>{render_rich_block(reason_raw)}</div>')
                    s_diag = render_diagrams(
                        _collect_diagrams(step),
                        default_open=True,
                        default_title=f"第 {s_idx} 步示意图",
                    )
                    if s_diag:
                        step_parts.append(s_diag)
                    steps_li.append(
                        f'<div class="step-row" data-step-idx="{s_idx}">'
                        f'<div class="step-badge">第 {s_idx} 步</div>'
                        f'<div class="step-content">{"".join(step_parts)}</div></div>'
                    )
                else:
                    steps_li.append(
                        f'<div class="step-row" data-step-idx="{s_idx}">'
                        f'<div class="step-badge">第 {s_idx} 步</div>'
                        f'<div class="step-content">{render_rich_block(step)}</div></div>'
                    )
            examples_html.append(
                f'<section class="example-box">'
                f'<div class="ex-head"><div class="ex-title-wrap">'
                f'<span class="pill pill-accent">例题</span>'
                + (f'<span class="pill pill-subtle">{html.escape(str(ex["source"]))}</span>' if ex.get("source") else "")
                + f'<h3>{render_inline(str(ex.get("title") or f"例题 {j}"))}</h3></div>'
                f'<div class="step-controls">'
                f'<button type="button" class="btn-ghost step-next-btn">逐步显示</button>'
                f'<button type="button" class="btn-ghost step-all-btn">展开全部</button>'
                f'</div></div>'
                f'<div class="ex-prompt">{render_rich_block(ex.get("prompt"))}</div>'
                + render_diagrams(_collect_diagrams(ex), default_open=True, default_title="例题示意图")
                + f'<div class="steps-container" data-visible-steps="{len(ex_steps)}">'
                f'<div class="steps-hint">点击右上角“显示第 1 步”逐步查看推导，或点“展开全部”查看完整解答。</div>'
                f'{"".join(steps_li)}</div>'
                + (f'<div class="ex-note"><strong>结果检验：</strong>{render_inline(str(ex["check"]))}</div>' if ex.get("check") else "")
                + (f'<div class="ex-note warn-text"><strong>适用边界：</strong>{render_inline(str(ex["boundaries"]))}</div>' if ex.get("boundaries") else "")
                + "</section>"
            )

        exercises_parts: list[str] = []
        for k, ex in enumerate(u.get("exercises") or [], start=1):
            if not isinstance(ex, dict):
                continue
            ex_copy = dict(ex)
            ex_copy["id"] = _dedupe_id(ex.get("id"), f"{uid}-Q{k}", seen_ex_ids)
            exercises_parts.append(render_exercise_card(ex_copy, ex_copy["id"]))
        exercises_html = "".join(exercises_parts)

        units_html.append(
            f'<section class="card unit-card" id="unit-{esc_attr(uid)}">'
            f'<h2>{render_inline(str(u.get("title") or f"单元 {i}"))}</h2>'
            f'<div class="unit-explain">{_render_classic_explanation(u.get("explanation"))}</div>'
            f'{pit_html}'
            f'{qc_html}'
            f'{render_widgets(u.get("widgets"))}'
            f'{"".join(examples_html)}'
            + (f'<div class="subsection-title"><h3>举一反三</h3></div><div class="stack-tight">{exercises_html}</div>' if exercises_html else "")
            + "</section>"
        )

    mixed_html = ""
    if mixed:
        m_parts: list[str] = []
        for k, ex in enumerate(mixed, start=1):
            ex_copy = dict(ex)
            ex_copy["id"] = _dedupe_id(ex.get("id"), f"M{k}", seen_ex_ids)
            m_parts.append(render_exercise_card(ex_copy, ex_copy["id"]))
        mixed_html = (
            f'<section class="card unit-card" id="mixed-section">'
            f'<h2>跨单元混合练习</h2>'
            f'<div class="stack-tight">{"".join(m_parts)}</div></section>'
        )

    review_html = ""
    review_points = data.get("review_points") or []
    if review_points:
        r_li = "".join(f"<li>{render_inline(str(r))}</li>" for r in review_points)
        review_html = f'<section class="card"><h2>今日复习要点</h2><ul>{r_li}</ul></section>'

    doc_nav_html = render_doc_nav("day", data)

    body = f"""
{doc_nav_html}
<header class="page-header">
  <div class="header-pills">{"".join(pills)}</div>
  <h1>{render_inline(str(data.get("title") or "每日课程"))}</h1>
  <div class="callout">
    {f'<div><strong>今日目标：</strong><ul>{goals_li}</ul></div>' if goals_li else ""}
    {f'<div class="tag-row"><span class="k">前置知识：</span>{prereq_tags}</div>' if prereq_tags else ""}
    {f'<div>{render_completion_criteria(data["completion_criteria"], label="完成标准：")}</div>' if data.get("completion_criteria") else ""}
  </div>
  <div class="progress-wrap">
    <div class="progress-meta"><span>练习完成与自评</span><span id="day-progress-text">0 / 0</span></div>
    <div class="progress-bar"><div id="day-progress-fill" class="progress-fill"></div></div>
  </div>
</header>
{intro_html}
{map_html}
{render_widgets(data.get("widgets"))}
<nav class="sticky-nav card">
  <div class="nav-links">{"".join(nav_links)}</div>
  <div class="nav-controls">
    <button type="button" id="day-copy-btn" class="btn-primary">复制作答与错题反馈</button>
    {render_palette_picker()}
    {render_about_button()}
    {render_theme_toggle_button()}
  </div>
</nav>
<main class="stack">
  {"".join(units_html)}
  {mixed_html}
  {review_html}
</main>
"""
    return body, load_asset("page_day_classic.js")


def render_errors(data: dict[str, Any]) -> tuple[str, str]:
    raw_items = data.get("items") or []
    items = [it for it in raw_items if isinstance(it, dict)]
    error_types: list[str] = []
    seen_types: set[str] = set()
    for it in items:
        et = str(it.get("error_type") or "").strip() or "未分类"
        if et not in seen_types:
            seen_types.add(et)
            error_types.append(et)

    redo_options = ["未复做", "独立做对", "订正后做对", "未做对"]
    mastery_options = ["未掌握", "巩固中", "已掌握"]
    knowledge_href = _get_knowledge_href(data)

    type_opts = ['<option value="ALL">全部错因</option>'] + [
        f'<option value="{esc_attr(t)}">{html.escape(t)}</option>' for t in error_types
    ]

    cards_html: list[str] = []
    seen_ids: set[str] = set()
    for idx, it in enumerate(items, start=1):
        eid = _dedupe_id(it.get("id"), f"ERR-{idx:02d}", seen_ids)
        sim = bool(it.get("simulated", False))
        sim_badge = '<span class="pill pill-sim">模拟</span>' if sim else ""
        etype = str(it.get("error_type") or "").strip() or "未分类"
        raw_mastery = str(it.get("mastery") or "未掌握").strip()
        if raw_mastery == "需强化":
            raw_mastery = "巩固中"
        init_mastery = raw_mastery if raw_mastery in mastery_options else "未掌握"

        mastery_btns = "".join(
            f'<button type="button" class="state-btn" data-mastery="{esc_attr(m)}" aria-pressed="false">{html.escape(m)}</button>'
            for m in mastery_options
        )

        dates = it.get("redo_dates") or []
        if isinstance(dates, str):
            dates = [dates]
        date_rows = []
        for d in dates:
            d_str = str(d).strip()
            if not d_str:
                continue
            opts = "".join(
                f'<button type="button" class="redo-opt" data-date="{esc_attr(d_str)}" data-res="{esc_attr(r)}" aria-pressed="false">{html.escape(r)}</button>'
                for r in redo_options
            )
            date_rows.append(
                f'<div class="redo-date-row" data-redo-date="{esc_attr(d_str)}"><span class="redo-date-label">{html.escape(d_str)}</span>'
                f'<div class="redo-opts">{opts}</div></div>'
            )
        redo_log_html = (
            '<div class="kv"><span class="k">复做记录</span><div class="v redo-grid">'
            f'<div class="redo-rows-list">{"".join(date_rows)}</div>'
            '<div class="redo-add-bar"><button type="button" class="btn-ghost redo-add-today-btn" data-add-redo-today>+ 记录今日复做</button></div>'
            '</div></div>'
        )

        topic_raw = str(it.get("topic") or "").strip()
        explicit_kid = str(it.get("knowledge_id") or "").strip()
        topic_badge = ""
        if topic_raw or explicit_kid:
            link_kid = explicit_kid
            if not link_kid and topic_raw:
                m_kid = _KNOWLEDGE_ID_PREFIX_RE.match(topic_raw)
                if m_kid:
                    link_kid = m_kid.group(1)
            label_txt = topic_raw or explicit_kid
            if knowledge_href and link_kid:
                topic_badge = f'<a class="pill pill-subtle pill-link" href="{esc_attr(knowledge_href)}#kp-{esc_attr(link_kid)}">{html.escape(label_txt)}</a>'
            else:
                topic_badge = f'<span class="pill pill-subtle">{html.escape(label_txt)}</span>'

        entry_diagrams_html = render_diagrams(
            _collect_diagrams(it),
            default_open=True,
            default_title="错题示意图",
        )

        redo_html = ""
        redo = it.get("redo")
        if isinstance(redo, dict) and redo.get("prompt"):
            redo_payload: dict[str, Any] = {
                "id": str(redo.get("id") or f"{eid}-再做一题"),
                "type": str(redo.get("type") or "再做一题"),
                "source": str(redo.get("source") or "变式复做"),
                "title": redo.get("title") or "",
                "prompt": redo.get("prompt"),
                "comparison": redo.get("comparison") or "",
                "hints": redo.get("hints") or [],
                "solution": redo.get("solution") or "",
            }
            for d_key in ("diagram", "diagrams", "solution_diagram", "solution_diagrams"):
                if redo.get(d_key):
                    redo_payload[d_key] = redo.get(d_key)
            redo_card = render_exercise_card(redo_payload, f"{eid}-REDO")
            redo_html = f'<div class="subsection-title"><h3>再做一题</h3></div>{redo_card}'

        search_txt = _make_search_text(
            eid,
            it.get("title"),
            etype,
            topic_raw,
            explicit_kid,
            it.get("source"),
            it.get("prompt"),
            it.get("user_attempt"),
            it.get("wrong_step"),
            it.get("cause"),
            it.get("first_step"),
            it.get("correction"),
        )

        cards_html.append(
            f'<article class="card err-card" data-err-id="{esc_attr(eid)}" data-type="{esc_attr(etype)}" '
            f'data-sim="{str(sim).lower()}" data-default-mastery="{esc_attr(init_mastery)}" '
            f'data-search="{esc_attr(search_txt)}">'
            f'<div class="kp-top"><div class="kp-title-wrap"><span class="badge-id">{html.escape(eid)}</span>'
            f'{sim_badge}<span class="pill">{html.escape(etype)}</span>'
            + topic_badge
            + f'<h2>{render_inline(str(it.get("title") or f"错题 {idx}"))}</h2></div>'
            f'<div class="state-group" role="group" aria-label="掌握状态">{mastery_btns}</div></div>'
            f'<div class="kp-body">'
            + (f'<div class="kv"><span class="k">原题出处</span><div class="v muted">{render_inline(str(it["source"]))}</div></div>' if it.get("source") else "")
            + f'<div class="kv"><span class="k">原题</span><div class="v">{render_rich_block(it.get("prompt"))}{entry_diagrams_html}</div></div>'
            + f'<div class="kv"><span class="k">作答原貌</span><div class="v">{render_rich_block(it.get("user_attempt"))}</div></div>'
            + f'<div class="kv"><span class="k">具体错步</span><div class="v warn-text">{render_rich_block(it.get("wrong_step"))}</div></div>'
            + f'<div class="kv"><span class="k">错因分析</span><div class="v">{render_rich_block(it.get("cause"))}</div></div>'
            + (f'<div class="kv"><span class="k">正确第一步</span><div class="v">{render_rich_block(it.get("first_step"))}</div></div>' if it.get("first_step") else "")
            + f'<div class="kv"><span class="k">完整订正</span><div class="v">{render_rich_block(it.get("correction"))}</div></div>'
            + redo_log_html
            + '</div>'
            + redo_html
            + '</article>'
        )

    doc_nav_html = render_doc_nav("errors", data)
    subject_pill = f'<span class="pill">{html.escape(str(data["subject"]))}</span>' if data.get("subject") else ""

    # Compact header + minimal filter bar directly into Error 1
    body = f"""
{doc_nav_html}
<header class="page-header errors-compact-header">
  <div class="errors-head-row">
    <div class="header-pills">{subject_pill}<h1>{render_inline(str(data.get("title") or "错题本"))}</h1></div>
    <div class="err-mastery-summary" id="err-mastery-summary" aria-live="polite">
      <span class="err-sum-pill is-mastered">已掌握 <strong id="err-sum-mastered">0</strong></span>
      <span class="err-sum-pill is-review">需强化 <strong id="err-sum-review">0</strong></span>
      <span class="err-sum-pill is-unmastered">未掌握 <strong id="err-sum-unmastered">0</strong></span>
    </div>
  </div>
  <div class="progress-bar"><div id="err-progress-fill" class="progress-fill"></div></div>
</header>
{render_widgets(data.get("widgets"))}
<section class="toolbar card compact-bar">
  <input id="err-search" class="search-input" type="search" placeholder="筛选错题、考点、错因…" aria-label="筛选错题">
  <select id="err-type-filter" class="select-input" aria-label="按错因筛选">{"".join(type_opts)}</select>
  <select id="err-mastery-filter" class="select-input" aria-label="按掌握状态筛选">
    <option value="ALL">全部掌握状态</option>
    <option value="未掌握">未掌握</option>
    <option value="巩固中">巩固中 / 需强化</option>
    <option value="已掌握">已掌握</option>
  </select>
  <label class="toggle-chip"><input type="checkbox" id="err-hide-sim"> 隐藏模拟</label>
  <button type="button" id="err-copy-btn" class="btn-primary">复制复做记录</button>
  <div class="toolbar-controls">
    {render_mini_timer()}
    {render_palette_picker()}
    {render_about_button()}
    {render_theme_toggle_button()}
  </div>
  <div class="filter-status-bar"><span class="filter-count" id="err-match-count">显示 {len(items)} / {len(items)} 条</span></div>
</section>
<main class="stack" id="err-list">{"".join(cards_html)}</main>
<div class="empty-state card" id="err-empty" hidden>
  <p>没有匹配的错题条目</p>
  <button type="button" class="btn-ghost" id="err-reset-filters">重置筛选</button>
</div>
"""
    return body, load_asset("page_errors.js")


CSS = _build_palette_css() + "\n" + load_asset("study_base.css")

_KATEX_FONT_MIME = {
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
}
_CSS_URL_RE = re.compile(r"""url\(\s*(?:"([^"]+)"|'([^']+)'|([^)"'\s]+))\s*\)""")


def _inline_katex_css_fonts(css_text: str, katex_dir: Path) -> str:
    def repl_url(m: re.Match[str]) -> str:
        raw_url = m.group(1) or m.group(2) or m.group(3) or ""
        if not raw_url or raw_url.startswith(("data:", "http:", "https:", "//")):
            return m.group(0)
        clean_rel = raw_url.split("?", 1)[0].split("#", 1)[0]
        font_file = (katex_dir / clean_rel).resolve()
        try:
            font_file.relative_to(katex_dir.resolve())
        except ValueError:
            return m.group(0)
        if not font_file.is_file():
            return m.group(0)
        mime = _KATEX_FONT_MIME.get(font_file.suffix.lower(), "application/octet-stream")
        b64 = base64.b64encode(font_file.read_bytes()).decode("ascii")
        return f"url(data:{mime};base64,{b64})"

    return _CSS_URL_RE.sub(repl_url, css_text)


def _escape_inline_script(js_text: str) -> str:
    return re.sub(r"</(script)", r"<\/\1", js_text, flags=re.IGNORECASE)


def _build_math_assets_html(
    inline_katex_dir: Path | None,
    *,
    include_tex2typst: bool,
) -> str:
    parts: list[str] = []
    if inline_katex_dir is not None:
        k_dir = Path(inline_katex_dir)
        css_file = k_dir / "katex.min.css"
        js_file = k_dir / "katex.min.js"
        auto_file = k_dir / "contrib" / "auto-render.min.js"
        if not auto_file.is_file():
            auto_file = k_dir / "auto-render.min.js"
        for req in (css_file, js_file, auto_file):
            if not req.is_file():
                raise FileNotFoundError(f"Missing KaTeX file for --inline-katex: {req}")
        inlined_css = _inline_katex_css_fonts(css_file.read_text(encoding="utf-8"), k_dir)
        inlined_css = re.sub(r"</(style)", r"<\/\1", inlined_css, flags=re.IGNORECASE)
        inlined_js = _escape_inline_script(js_file.read_text(encoding="utf-8"))
        inlined_auto = _escape_inline_script(auto_file.read_text(encoding="utf-8"))
        parts.append(f'  <style data-katex-inlined="true">{inlined_css}</style>')
        parts.append(f'  <script data-katex-inlined="true">{inlined_js}</script>')
        parts.append(f'  <script data-katex-inlined="true">{inlined_auto}</script>')
        if include_tex2typst:
            local_t2t = k_dir / "tex2typst.min.js"
            if local_t2t.is_file():
                inlined_t2t = _escape_inline_script(local_t2t.read_text(encoding="utf-8"))
                parts.append(f'  <script data-tex2typst-inlined="true">{inlined_t2t}</script>')
            else:
                parts.append(
                    '  <script defer src="https://cdn.jsdelivr.net/npm/tex2typst@0.6.2/dist/tex2typst.min.js" '
                    'crossorigin="anonymous" data-tex2typst-js '
                    'data-tex2typst-fallback="https://unpkg.com/tex2typst@0.6.2/dist/tex2typst.min.js"></script>'
                )
        return "\n".join(parts)

    parts.append(
        '  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" '
        'crossorigin="anonymous" data-katex-css '
        'data-katex-fallback="https://unpkg.com/katex@0.16.11/dist/katex.min.css|https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.css">'
    )
    parts.append(
        '  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" '
        'crossorigin="anonymous" data-katex-js '
        'data-katex-fallback="https://unpkg.com/katex@0.16.11/dist/katex.min.js|https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js"></script>'
    )
    parts.append(
        '  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" '
        'crossorigin="anonymous" data-katex-auto '
        'data-katex-fallback="https://unpkg.com/katex@0.16.11/dist/contrib/auto-render.min.js|https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/contrib/auto-render.min.js"></script>'
    )
    if include_tex2typst:
        parts.append(
            '  <script defer src="https://cdn.jsdelivr.net/npm/tex2typst@0.6.2/dist/tex2typst.min.js" '
            'crossorigin="anonymous" data-tex2typst-js '
            'data-tex2typst-fallback="https://unpkg.com/tex2typst@0.6.2/dist/tex2typst.min.js"></script>'
        )
    return "\n".join(parts)


def build_html(
    kind: str,
    data: dict[str, Any],
    *,
    body_html_override: str | None = None,
    page_script_override: str | None = None,
    extra_css: str = "",
    body_class: str = "",
    raw_shell: bool = False,
    about_kind: str | None = None,
    inline_katex_dir: Path | None = None,
) -> str:
    if body_html_override is not None and page_script_override is not None:
        body_html, page_script = body_html_override, page_script_override
    else:
        renderers = {
            "knowledge": render_knowledge,
            "plan": render_plan,
            "day": render_day,
            "errors": render_errors,
        }
        if kind not in renderers:
            raise ValueError(f"Unsupported kind: {kind}")
        body_html, page_script = renderers[kind](data)

    title = html.escape(str(data.get("title") or "Swipe-Review"))
    storage_key = json.dumps(make_doc_key(kind, data))
    palette_ids_json = json.dumps(PALETTE_IDS, ensure_ascii=False)
    palette_meta_json = json.dumps(_palette_js_meta(), ensure_ascii=False)
    page_defaults = _normalize_preferences(data.get("preferences"))
    page_defaults_json = json.dumps(page_defaults, ensure_ascii=False).replace("</", "<\\/")
    about_doc_kind = about_kind or kind
    about_modal_html = render_about_modal(about_doc_kind)
    swipe_meta_json = json.dumps(
        {
            "version": SKILL_VERSION,
            "docKind": about_doc_kind,
            "docKindLabel": DOC_KIND_LABELS.get(about_doc_kind, about_doc_kind),
            "repoUrl": SKILL_REPO_URL,
            "issuesUrl": SKILL_ISSUES_URL,
            "author": SKILL_AUTHOR,
            "license": SKILL_LICENSE,
        },
        ensure_ascii=False,
    )
    has_exercises = (
        ("scratch-input" in body_html)
        or ("exercise-card" in body_html)
        or (kind in ("day", "errors"))
    )
    formula_js = load_asset("study_formula.js").rstrip("\n") if has_exercises else ""
    math_assets_html = _build_math_assets_html(inline_katex_dir, include_tex2typst=has_exercises)
    combined_css = f"{CSS}\n{extra_css}" if extra_css else CSS
    body_attr = f' class="{esc_attr(body_class)}"' if body_class else ""
    wrapped_body = body_html if raw_shell else f'<div class="shell">\n    {body_html}\n  </div>'
    core_script = render_template(
        load_asset("study_core.js"),
        {
            "__STORAGE_KEY__": storage_key,
            "__SWIPE_META_JSON__": swipe_meta_json,
            "__PAGE_DEFAULTS_JSON__": page_defaults_json,
            "__PALETTE_META_JSON__": palette_meta_json,
            "__STUDY_FORMULA_JS__": formula_js,
            "__PAGE_SCRIPT__": page_script.rstrip("\n"),
        },
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="generator" content="Swipe-Review/{esc_attr(SKILL_VERSION)}">
  <title>{title}</title>
  <script>
    (() => {{
      try {{
        const pageDefaults = {page_defaults_json};
        const saved = localStorage.getItem('swipe-review:theme');
        const defTheme = pageDefaults && (pageDefaults.theme === 'dark' || pageDefaults.theme === 'light') ? pageDefaults.theme : null;
        const sysTheme = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
        const initialTheme = defTheme || sysTheme;
        window.__SWIPE_INITIAL_THEME = initialTheme;
        if (saved === 'dark' || saved === 'light') {{
          document.documentElement.dataset.theme = saved;
        }} else {{
          document.documentElement.dataset.theme = initialTheme;
        }}
        const validPalettes = {palette_ids_json};
        const defPalette = pageDefaults && validPalettes.includes(pageDefaults.palette) ? pageDefaults.palette : 'forest';
        const savedPalette = localStorage.getItem('swipe-review:palette');
        document.documentElement.dataset.palette = validPalettes.includes(savedPalette) ? savedPalette : defPalette;
      }} catch (_e) {{}}
    }})();
  </script>
{math_assets_html}
  <style>{combined_css}</style>
</head>
<body{body_attr}>
  {wrapped_body}
  {about_modal_html}
  <script>
{core_script}  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Render Swipe-Review JSON to interactive HTML")
    parser.add_argument("source", nargs="?", type=Path, help="Input JSON file")
    parser.add_argument("output", nargs="?", type=Path, help="Output HTML file")
    parser.add_argument("--kind", choices=["knowledge", "plan", "day", "errors"])
    parser.add_argument(
        "--layout",
        choices=["swipe", "classic"],
        default="swipe",
        help="Layout for daily lessons: 'swipe' (default Niri-style card deck) or 'classic' (stacked view)",
    )
    parser.add_argument("--schema", choices=["knowledge", "plan", "day", "errors"], help="Print sample JSON schema and exit")
    parser.add_argument("--no-lint", action="store_true", help="Skip post-render static lint checks")
    parser.add_argument("--auto-fix", action="store_true", help="Auto-fix safe cloze/math issues before rendering")
    parser.add_argument("--write-fix", action="store_true", help="Write auto-fixed JSON back to source file")
    parser.add_argument("--strict", action="store_true", help="Treat lint warnings as errors (exit code 1)")
    parser.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run lint check")
    parser.add_argument(
        "--inline-katex",
        type=Path,
        default=None,
        help="Path to local KaTeX dist directory to inline CSS/JS/fonts for 100%% offline HTML",
    )
    args = parser.parse_args(argv)

    if args.schema:
        print(json.dumps(SCHEMAS[args.schema], ensure_ascii=False, indent=2))
        return

    if not args.source or not args.output:
        parser.error("source and output are required unless --schema is used")

    def _render(
        data: dict[str, Any],
        effective_kind: str,
        inline_katex_dir: Path | None = None,
    ) -> tuple[str, str]:
        katex_dir = inline_katex_dir if inline_katex_dir is not None else args.inline_katex
        if effective_kind == "day" and args.layout == "swipe":
            import render_swipe_day  # noqa: E402

            sig = inspect.signature(render_swipe_day.render_day_swipe_html)
            if katex_dir is not None and "inline_katex_dir" in sig.parameters:
                return render_swipe_day.render_day_swipe_html(data, inline_katex_dir=katex_dir), "day · swipe-review deck"
            return render_swipe_day.render_day_swipe_html(data), "day · swipe-review deck"
        return build_html(effective_kind, data, inline_katex_dir=katex_dir), effective_kind

    run_render_pipeline(
        args.source,
        args.output,
        render_fn=_render,
        kind=args.kind,
        no_lint=args.no_lint,
        auto_fix=args.auto_fix,
        write_fix=args.write_fix,
        strict=args.strict,
        no_katex=args.no_katex,
        inline_katex_dir=args.inline_katex,
    )


if __name__ == "__main__":
    main()
