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
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

SKILL_REPO_URL = "https://github.com/MinzeKoi/Swipe-Review"
SKILL_ISSUES_URL = f"{SKILL_REPO_URL}/issues/new"
SKILL_AUTHOR = "MinzeKoi"
SKILL_AUTHOR_URL = "https://github.com/MinzeKoi"
SKILL_LICENSE = "MIT"
SKILL_UPSTREAM_NAME = "yoli-mi/good-learning"
SKILL_UPSTREAM_URL = "https://github.com/yoli-mi/good-learning"
_DEFAULT_SKILL_VERSION = "1.1.0"
_VERSION_RE = re.compile(r"^[vV]?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
DOC_KIND_LABELS: dict[str, str] = {
    "knowledge": "知识清单",
    "plan": "备考计划",
    "day": "每日课程（传统纵排）",
    "day-swipe": "每日卡片流课程",
    "errors": "错题本",
}


def _load_skill_version() -> str:
    version_file = Path(__file__).resolve().parent.parent / "VERSION"
    try:
        raw = version_file.read_text(encoding="utf-8").strip()
    except OSError:
        return _DEFAULT_SKILL_VERSION
    if not _VERSION_RE.match(raw):
        return _DEFAULT_SKILL_VERSION
    return raw[1:] if raw.startswith(("v", "V")) else raw


SKILL_VERSION = _load_skill_version()

CLOZE_SPAN_RE = re.compile(r"==[^=\n](?:[^\n]*?[^=\n])??==")
MATH_OR_CODE_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|`[^`\n]+?`)")
CLOZE_GUARD_RE = re.compile(
    r"(`[^`\n]+?`|\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|==[^=\n](?:[^\n]*?[^=\n])??==)"
)
INLINE_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]*)\)")
STAR_RUN_RE = re.compile(r"\*+")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")
ORDERED_RE = re.compile(r"^(\d+)(?:\.\s+|．\s*)(.*)$")
UNORDERED_RE = re.compile(r"^[-*]\s+(.*)$")
TABLE_SEP_RE = re.compile(r"^:?-{2,}:?$")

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


def _has_balanced_braces(text: str) -> bool:
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 >= n:
                return False
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
        i += 1
    return depth == 0


def _preprocess_math_clozes(math_token: str) -> str:
    """Convert ==...== clozes inside $...$ / $$...$$ into \\swipeCloze{...}."""
    if math_token.startswith("$$") and math_token.endswith("$$") and len(math_token) >= 4:
        delim = "$$"
        body = math_token[2:-2]
    elif math_token.startswith("$") and math_token.endswith("$") and len(math_token) >= 2:
        delim = "$"
        body = math_token[1:-1]
    else:
        return math_token
    if "==" not in body:
        return math_token

    def replace_cloze(match: re.Match[str]) -> str:
        inner = match.group(0)[2:-2].strip()
        if not inner or not _has_balanced_braces(inner):
            return match.group(0)
        return f"{{\\swipeCloze{{{inner}}}}}"

    return f"{delim}{CLOZE_SPAN_RE.sub(replace_cloze, body)}{delim}"


def _make_slot_prefix(text: str) -> str:
    prefix = "\x00SWIPE"
    while prefix in text:
        prefix += "X"
    return prefix


def _restore_slots(
    text: str,
    slots: list[tuple[str, str]],
    slot_re: re.Pattern[str],
    *,
    raw: bool = False,
) -> str:
    if not slots:
        return text
    idx = 1 if raw else 0
    return slot_re.sub(lambda m: slots[int(m.group(1))][idx], text)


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
        href = html.escape(raw_href, quote=True)
        label = _restore_slots(_apply_emphasis(match.group(1)), slots, slot_re)
        raw_link = _restore_slots(match.group(0), slots, slot_re, raw=True)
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


def render_rich_block(value: Any) -> str:
    """Render str or list[str] supporting paragraphs, headings, lists, tables, and $$ math."""
    if value is None:
        return ""
    if isinstance(value, list):
        raw = "\n\n".join(str(v) for v in value if str(v).strip())
    else:
        raw = str(value).strip()
    if not raw:
        return ""

    lines = raw.splitlines()
    out: list[str] = []
    para: list[str] = []
    list_tag: str | None = None
    i = 0

    def flush_para() -> None:
        if para:
            out.append(f"<p>{render_inline(' '.join(para))}</p>")
            para.clear()

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            flush_para()
            if list_tag:
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                next_line = lines[j].strip() if j < len(lines) else ""
                keep_list = (
                    (list_tag == "ul" and bool(UNORDERED_RE.match(next_line)))
                    or (list_tag == "ol" and bool(ORDERED_RE.match(next_line)))
                )
                if not keep_list:
                    close_list()
            i += 1
            continue

        if line.startswith("$$") and (line == "$$" or line.count("$$") == 1 or line.endswith("$$")):
            flush_para()
            close_list()
            block = [line]
            if line == "$$" or (line.count("$$") == 1):
                i += 1
                while i < len(lines):
                    nxt = lines[i].strip()
                    block.append(nxt)
                    if nxt.endswith("$$"):
                        break
                    i += 1
            math_text = _preprocess_math_clozes("\n".join(block))
            out.append(f'<div class="math-block">{html.escape(math_text, quote=False)}</div>')
            i += 1
            continue

        if line.startswith("|"):
            flush_para()
            close_list()
            tbl_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            out.append(_render_table(tbl_lines))
            continue

        h = HEADING_RE.match(line)
        if h:
            flush_para()
            close_list()
            lvl = min(len(h.group(1)) + 2, 5)
            out.append(f"<h{lvl}>{render_inline(h.group(2))}</h{lvl}>")
            i += 1
            continue

        um = UNORDERED_RE.match(line)
        om = ORDERED_RE.match(line)
        if um or om:
            flush_para()
            target = "ul" if um else "ol"
            if list_tag != target:
                close_list()
                if target == "ol":
                    start_num = int(om.group(1))
                    out.append(f'<ol start="{start_num}">' if start_num != 1 else "<ol>")
                else:
                    out.append("<ul>")
                list_tag = target
            content = um.group(1) if um else om.group(2)
            out.append(f"<li>{render_inline(content)}</li>")
            i += 1
            continue

        close_list()
        para.append(line)
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


def _render_table(lines: list[str]) -> str:
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    if len(rows) < 2 or not all(TABLE_SEP_RE.match(c) for c in rows[1]):
        return "".join(f"<p>{render_inline(ln)}</p>" for ln in lines)
    headers, body = rows[0], rows[2:]
    ths = "".join(f"<th>{render_inline(h)}</th>" for h in headers)
    trs = []
    for row in body:
        tds = "".join(f"<td>{render_inline(c)}</td>" for c in row)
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


def esc_attr(val: Any) -> str:
    return html.escape(str(val), quote=True)


def render_knowledge(data: dict[str, Any]) -> tuple[str, str]:
    items = data.get("items", [])
    modules = sorted({str(it.get("module", "未分组")) for it in items if it.get("module")})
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
    map_cfg = data.get("map")
    if isinstance(map_cfg, dict) and map_cfg.get("modules"):
        cards = []
        for mod in map_cfg["modules"]:
            reqs = mod.get("requires", [])
            req_html = (
                f'<div class="map-meta">前置：{"、".join(html.escape(str(r)) for r in reqs)}</div>'
                if reqs
                else '<div class="map-meta">基础起点模块</div>'
            )
            item_tags = "".join(
                f'<span class="mini-tag">{html.escape(str(k))}</span>' for k in mod.get("items", [])
            )
            mod_name = str(mod.get("name", ""))
            cards.append(
                f'<button type="button" class="map-node" data-filter-module="{esc_attr(mod_name)}">'
                f'<div class="map-node-head"><span class="map-id">{html.escape(str(mod.get("id", "")))}</span>'
                f'<span class="map-title">{html.escape(mod_name)}</span></div>'
                f'<div class="map-summary">{render_inline(str(mod.get("summary", "")))}</div>'
                f'{req_html}<div class="map-tags">{item_tags}</div></button>'
            )
        map_title = html.escape(str(map_cfg.get("title", "知识模块关系")))
        map_html = (
            f'<section class="card map-section"><div class="section-head"><h2>{map_title}</h2>'
            f'<span class="muted">点击模块卡片可快速筛选下方条目</span></div>'
            f'<div class="map-grid">{"".join(cards)}</div></section>'
        )

    mod_btns = ['<button type="button" class="chip active" data-mod="ALL">全部模块</button>'] + [
        f'<button type="button" class="chip" data-mod="{esc_attr(m)}">{html.escape(m)}</button>' for m in modules
    ]
    prio_btns = ['<button type="button" class="chip active" data-prio="ALL">全部优先级</button>'] + [
        f'<button type="button" class="chip" data-prio="{esc_attr(p)}">{html.escape(p)}优先</button>'
        for p in priorities
        if any(str(it.get("priority", "")) == p for it in items)
    ]

    cards_html: list[str] = []
    states = ["未掌握", "掌握待测", "学习中", "已掌握"]
    for it in items:
        kid = str(it.get("id", ""))
        mod = str(it.get("module", "未分组"))
        prio = str(it.get("priority", "中"))
        init_status = str(it.get("status", "掌握待测"))
        if init_status not in states:
            init_status = "掌握待测"
        prereqs = it.get("prerequisites", [])
        prereq_html = (
            " ".join(
                f'<button type="button" class="ref-link" data-jump="kp-{esc_attr(p)}">{html.escape(str(p))}</button>'
                for p in prereqs
            )
            if prereqs
            else '<span class="muted">无前置</span>'
        )
        tasks = it.get("tasks", [])
        tasks_html = (
            "<ul>" + "".join(f"<li>{render_inline(str(t))}</li>" for t in tasks) + "</ul>"
            if tasks
            else ""
        )
        state_btns = "".join(
            f'<button type="button" class="state-btn" data-status="{esc_attr(s)}">{html.escape(s)}</button>'
            for s in states
        )
        cards_html.append(
            f'<article class="card kp-card" id="kp-{esc_attr(kid)}" data-id="{esc_attr(kid)}" '
            f'data-module="{esc_attr(mod)}" data-priority="{esc_attr(prio)}" data-default-status="{esc_attr(init_status)}">'
            f'<div class="kp-top">'
            f'<div class="kp-title-wrap"><span class="badge-id">{html.escape(kid)}</span>'
            f'<span class="pill">{html.escape(mod)}</span>'
            f'<span class="pill prio-{esc_attr(prio)}">{html.escape(prio)}优先</span>'
            f'<h3>{render_inline(str(it.get("title", "")))}</h3></div>'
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

    body = f"""
<header class="page-header">
  <div class="header-pills">{"".join(header_bits)}</div>
  <h1>{render_inline(str(data.get("title", "知识清单")))}</h1>
  {evidence_html}
  <div class="progress-wrap">
    <div class="progress-meta"><span>已掌握进度</span><span id="kp-progress-text">0 / {len(items)}</span></div>
    <div class="progress-bar"><div id="kp-progress-fill" class="progress-fill"></div></div>
  </div>
</header>
{map_html}
{render_widgets(data.get("widgets"))}
<section class="toolbar card">
  <input id="kp-search" class="search-input" type="search" placeholder="搜索知识点编号、标题、概念或来源…">
  <div class="filter-row">{"".join(mod_btns)}</div>
  <div class="filter-row">{"".join(prio_btns)}
    <select id="kp-status-filter" class="select-input">
      <option value="ALL">全部状态</option>
      <option value="未掌握">未掌握</option>
      <option value="掌握待测">掌握待测</option>
      <option value="学习中">学习中</option>
      <option value="已掌握">已掌握</option>
    </select>
    <button type="button" id="kp-copy-btn" class="btn-primary">复制掌握进度摘要</button>
    <div class="toolbar-controls">
      {render_palette_picker()}
      {render_about_button()}
      <button type="button" class="btn-ghost theme-toggle-btn" data-theme-toggle title="切换浅色/深色主题">🌓</button>
    </div>
  </div>
</section>
<main class="stack" id="kp-list">{"".join(cards_html)}</main>
"""
    script = """
(() => {
  const state = loadState({ status: {} });
  const cards = [...document.querySelectorAll('.kp-card')];
  let activeMod = 'ALL';
  let activePrio = 'ALL';

  function getStatus(card) {
    return state.status[card.dataset.id] || card.dataset.defaultStatus || '掌握待测';
  }

  function refreshProgress() {
    const mastered = cards.filter(c => getStatus(c) === '已掌握').length;
    const pct = cards.length ? Math.round((mastered / cards.length) * 100) : 0;
    document.getElementById('kp-progress-text').textContent = `${mastered} / ${cards.length} (${pct}%)`;
    document.getElementById('kp-progress-fill').style.width = `${pct}%`;
  }

  function applyCardStates() {
    cards.forEach(card => {
      const cur = getStatus(card);
      card.dataset.currentStatus = cur;
      card.querySelectorAll('.state-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.status === cur);
      });
    });
    refreshProgress();
  }

  function filterCards() {
    const q = (document.getElementById('kp-search').value || '').trim().toLowerCase();
    const st = document.getElementById('kp-status-filter').value;
    cards.forEach(card => {
      const okMod = activeMod === 'ALL' || card.dataset.module === activeMod;
      const okPrio = activePrio === 'ALL' || card.dataset.priority === activePrio;
      const okSt = st === 'ALL' || getStatus(card) === st;
      const okQ = !q || card.textContent.toLowerCase().includes(q);
      card.hidden = !(okMod && okPrio && okSt && okQ);
    });
  }

  cards.forEach(card => {
    card.querySelectorAll('.state-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        state.status[card.dataset.id] = btn.dataset.status;
        saveState(state);
        applyCardStates();
        filterCards();
      });
    });
  });

  document.querySelectorAll('[data-mod]').forEach(btn => {
    btn.addEventListener('click', () => {
      activeMod = btn.dataset.mod;
      document.querySelectorAll('[data-mod]').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.map-node').forEach(n => n.classList.toggle('active', n.dataset.filterModule === activeMod));
      filterCards();
    });
  });

  document.querySelectorAll('.map-node').forEach(node => {
    node.addEventListener('click', () => {
      const target = node.dataset.filterModule;
      activeMod = activeMod === target ? 'ALL' : target;
      document.querySelectorAll('[data-mod]').forEach(b => b.classList.toggle('active', b.dataset.mod === activeMod));
      document.querySelectorAll('.map-node').forEach(n => n.classList.toggle('active', n.dataset.filterModule === activeMod));
      filterCards();
    });
  });

  document.querySelectorAll('[data-prio]').forEach(btn => {
    btn.addEventListener('click', () => {
      activePrio = btn.dataset.prio;
      document.querySelectorAll('[data-prio]').forEach(b => b.classList.toggle('active', b === btn));
      filterCards();
    });
  });

  document.getElementById('kp-search').addEventListener('input', filterCards);
  document.getElementById('kp-status-filter').addEventListener('change', filterCards);

  document.querySelectorAll('[data-jump]').forEach(btn => {
    btn.addEventListener('click', () => {
      const target = document.getElementById(btn.dataset.jump);
      if (target) {
        target.hidden = false;
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        target.classList.add('flash');
        setTimeout(() => target.classList.remove('flash'), 1200);
      }
    });
  });

  document.getElementById('kp-copy-btn').addEventListener('click', () => {
    const lines = [`【${document.title}】掌握进度更新：`];
    cards.forEach(c => {
      const title = c.querySelector('h3').textContent.trim();
      lines.push(`- ${c.dataset.id} ${title}：${getStatus(c)}`);
    });
    copyText(lines.join('\\n'), document.getElementById('kp-copy-btn'));
  });

  applyCardStates();
})();
"""
    return body, script


def render_plan(data: dict[str, Any]) -> tuple[str, str]:
    phases = data.get("phases", [])
    days = data.get("days", [])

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

    phase_cards = []
    for p in phases:
        pid = str(p.get("id", ""))
        phase_cards.append(
            f'<button type="button" class="phase-card" data-phase-btn="{esc_attr(pid)}">'
            f'<div class="phase-top"><span class="badge-id">{html.escape(pid)}</span>'
            f'<span class="muted">{html.escape(str(p.get("dates", "")))}</span></div>'
            f'<h3>{html.escape(str(p.get("name", "")))}</h3>'
            f'<p>{render_inline(str(p.get("goal", "")))}</p>'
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

    phase_filter_btns = ['<button type="button" class="chip active" data-phase="ALL">全部阶段</button>'] + [
        f'<button type="button" class="chip" data-phase="{esc_attr(p.get("id", ""))}">{html.escape(str(p.get("name", p.get("id", ""))))}</button>'
        for p in phases
    ]

    day_cards = []
    total_tasks = 0
    for d in days:
        did = str(d.get("id", ""))
        phase_id = str(d.get("phase", ""))
        kids = "".join(f'<span class="mini-tag">{html.escape(str(k))}</span>' for k in d.get("knowledge_ids", []))
        tasks = d.get("tasks", [])
        if not tasks:
            tasks = [d.get("title", "完成当日学习任务")]
        task_items = []
        for idx, t in enumerate(tasks):
            tid = f"{did}::T{idx+1}"
            total_tasks += 1
            task_items.append(
                f'<label class="check-item"><input type="checkbox" class="plan-check" data-task-id="{esc_attr(tid)}">'
                f'<span>{render_inline(str(t))}</span></label>'
            )
        day_cards.append(
            f'<article class="card day-plan-card" data-day-id="{esc_attr(did)}" data-phase="{esc_attr(phase_id)}">'
            f'<div class="kp-top"><div class="kp-title-wrap"><span class="badge-id">{html.escape(did)}</span>'
            f'<span class="pill">{html.escape(str(d.get("date", "")))}</span>'
            + (f'<span class="pill">{html.escape(str(d["duration"]))}</span>' if d.get("duration") else "")
            + f'<h3>{render_inline(str(d.get("title", "")))}</h3></div>'
            f'<div class="day-status-pill" id="status-{esc_attr(did)}">未完成</div></div>'
            + (f'<div class="tag-row"><span class="k">关联知识点：</span>{kids}</div>' if kids else "")
            + f'<div class="checklist">{"".join(task_items)}</div>'
            + (f'<div class="day-meta"><strong>配额/训练：</strong>{render_inline(str(d["quota"]))}</div>' if d.get("quota") else "")
            + (f'<div class="day-meta"><strong>当日验收：</strong>{render_inline(str(d["deliverable"]))}</div>' if d.get("deliverable") else "")
            + "</article>"
        )

    rules_html = ""
    if data.get("review_metrics") or data.get("adjustment_rules"):
        m_li = "".join(f"<li>{render_inline(str(x))}</li>" for x in data.get("review_metrics", []))
        r_li = "".join(f"<li>{render_inline(str(x))}</li>" for x in data.get("adjustment_rules", []))
        rules_html = (
            '<details class="card fold-card"><summary>复盘指标与动态调整规则</summary><div class="fold-body">'
            + (f'<h4>复盘追踪指标</h4><ul>{m_li}</ul>' if m_li else "")
            + (f'<h4>触发调整规则</h4><ul>{r_li}</ul>' if r_li else "")
            + "</div></details>"
        )

    body = f"""
<header class="page-header">
  <div class="header-pills"><span class="pill">{html.escape(str(data.get("subject", "备考计划")))}</span></div>
  <h1>{render_inline(str(data.get("title", "备考计划")))}</h1>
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
  <div class="filter-row">
    {"".join(phase_filter_btns)}
    <label class="toggle-chip"><input type="checkbox" id="plan-only-open"> 仅看未完成</label>
    <button type="button" id="plan-copy-btn" class="btn-primary">复制计划进度摘要</button>
    <div class="toolbar-controls">
      {render_palette_picker()}
      {render_about_button()}
      <button type="button" class="btn-ghost theme-toggle-btn" data-theme-toggle title="切换浅色/深色主题">🌓</button>
    </div>
  </div>
</section>
<main class="stack">{"".join(day_cards)}</main>
{rules_html}
"""
    script = """
(() => {
  const state = loadState({ done: {} });
  const checks = [...document.querySelectorAll('.plan-check')];
  const dayCards = [...document.querySelectorAll('.day-plan-card')];
  let activePhase = 'ALL';

  function refresh() {
    let doneCount = 0;
    checks.forEach(c => {
      c.checked = Boolean(state.done[c.dataset.taskId]);
      if (c.checked) doneCount += 1;
    });
    const pct = checks.length ? Math.round((doneCount / checks.length) * 100) : 0;
    document.getElementById('plan-progress-text').textContent = `${doneCount} / ${checks.length} (${pct}%)`;
    document.getElementById('plan-progress-fill').style.width = `${pct}%`;

    const onlyOpen = document.getElementById('plan-only-open').checked;
    dayCards.forEach(card => {
      const boxList = [...card.querySelectorAll('.plan-check')];
      const finished = boxList.length > 0 && boxList.every(b => b.checked);
      const partial = !finished && boxList.some(b => b.checked);
      const pill = document.getElementById(`status-${card.dataset.dayId}`);
      if (pill) {
        pill.textContent = finished ? '已完成' : (partial ? '进行中' : '未开始');
        pill.className = `day-status-pill ${finished ? 'done' : (partial ? 'doing' : '')}`;
      }
      const okPhase = activePhase === 'ALL' || card.dataset.phase === activePhase;
      const okOpen = !onlyOpen || !finished;
      card.hidden = !(okPhase && okOpen);
    });
  }

  checks.forEach(c => {
    c.addEventListener('change', () => {
      state.done[c.dataset.taskId] = c.checked;
      saveState(state);
      refresh();
    });
  });

  function setPhase(pid) {
    activePhase = pid;
    document.querySelectorAll('[data-phase]').forEach(b => {
      if (b.classList.contains('chip')) b.classList.toggle('active', b.dataset.phase === pid);
    });
    document.querySelectorAll('[data-phase-btn]').forEach(b => {
      b.classList.toggle('active', b.dataset.phaseBtn === pid);
    });
    refresh();
  }

  document.querySelectorAll('[data-phase]').forEach(btn => {
    if (btn.classList.contains('chip')) {
      btn.addEventListener('click', () => setPhase(btn.dataset.phase));
    }
  });
  document.querySelectorAll('[data-phase-btn]').forEach(btn => {
    btn.addEventListener('click', () => {
      const pid = btn.dataset.phaseBtn;
      setPhase(activePhase === pid ? 'ALL' : pid);
    });
  });
  document.getElementById('plan-only-open').addEventListener('change', refresh);

  document.getElementById('plan-copy-btn').addEventListener('click', () => {
    const lines = [`【${document.title}】计划进度：`];
    dayCards.forEach(card => {
      const did = card.dataset.dayId;
      const title = card.querySelector('h3').textContent.trim();
      const boxList = [...card.querySelectorAll('.plan-check')];
      const done = boxList.filter(b => b.checked).length;
      lines.push(`- ${did} ${title}：${done}/${boxList.length}`);
    });
    copyText(lines.join('\\n'), document.getElementById('plan-copy-btn'));
  });

  refresh();
})();
"""
    return body, script


EXERCISE_EVAL_OPTIONS: tuple[str, ...] = ("独立做对", "看提示做对", "提示后无思路", "做错")


def render_exercise_card(ex: dict[str, Any], prefix: str) -> str:
    ex_id = str(ex.get("id", prefix))
    ex_type = str(ex.get("type", "练习"))
    ex_src = str(ex.get("source", ""))
    hints = ex.get("hints", [])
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
        f'<button type="button" class="eval-btn" data-eval="{esc_attr(lbl)}">{html.escape(lbl)}</button>'
        for lbl in EXERCISE_EVAL_OPTIONS
    )

    return f"""
<article class="exercise-card" data-ex-id="{esc_attr(ex_id)}">
  <div class="ex-head">
    <div class="ex-title-wrap">
      <span class="badge-id">{html.escape(ex_id)}</span>
      <span class="pill">{html.escape(ex_type)}</span>
      {f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else ""}
    </div>
    <div class="eval-group" role="group" aria-label="作答自评">{eval_btns}</div>
  </div>
  <div class="ex-prompt">{render_rich_block(ex.get("prompt"))}</div>
  {prompt_diagrams_html}
  {comp_html}
  <div class="scratch-wrap">
    <div class="answer-mode-bar" role="group" aria-label="作答方式">
      <span class="answer-mode-label">作答方式：</span>
      <button type="button" class="mode-btn active" data-mode="typst">Typst 输入</button>
      <button type="button" class="mode-btn" data-mode="latex">LaTeX 输入</button>
      <button type="button" class="mode-btn" data-mode="image">答案在图片上</button>
    </div>
    <div class="typst-pane">
      <textarea class="scratch-input" rows="3" placeholder="在这里写下作答与步骤（自动本地保存；输入 $$...$$ 或 $...$ 可直接写 Typst 公式并在下方实时预览）…"></textarea>
      <div class="scratch-preview" hidden>
        <div class="scratch-preview-label">Typst 公式预览</div>
        <div class="scratch-preview-body"></div>
      </div>
    </div>
    <div class="image-answer-placeholder" hidden>
      <div class="image-placeholder-badge">答案在图片上 · {html.escape(ex_id)}</div>
      <div class="image-placeholder-hint">本题已留空占位，完成后请随 HTML 截图一并发送本题的手写 / 图片答案。</div>
    </div>
  </div>
  <div class="ex-folds">
    {"".join(hint_blocks)}
    {f'<details class="fold-sub solution-fold"><summary>展开逐步解析与答案</summary><div class="fold-body">{sol_body}</div></details>' if sol_body else ""}
  </div>
</article>
"""


def render_day(data: dict[str, Any]) -> tuple[str, str]:
    pills = []
    for key, cls in [("date", "pill"), ("mode", "pill pill-accent"), ("duration", "pill")]:
        if data.get(key):
            pills.append(f'<span class="{cls}">{html.escape(str(data[key]))}</span>')

    goals_li = "".join(f"<li>{render_inline(str(g))}</li>" for g in data.get("goals", []))
    prereq_tags = "".join(f'<span class="mini-tag">{render_inline(str(p))}</span>' for p in data.get("prerequisites", []))

    map_html = ""
    map_cfg = data.get("map")
    if isinstance(map_cfg, dict) and map_cfg.get("steps"):
        steps_html = "".join(
            f'<div class="path-node"><div class="path-num">{i+1:02d}</div>'
            f'<div class="path-title">{render_inline(str(s.get("title", "")))}</div>'
            f'<div class="path-detail">{render_inline(str(s.get("detail", "")))}</div></div>'
            for i, s in enumerate(map_cfg["steps"])
        )
        map_html = (
            f'<section class="card"><div class="section-head"><h2>{html.escape(str(map_cfg.get("title", "今日学习路径")))}</h2></div>'
            f'<div class="path-grid">{steps_html}</div></section>'
        )

    units = data.get("units", [])
    nav_links = [
        f'<a class="nav-pill" href="#unit-{esc_attr(u.get("id", f"U{i+1}"))}">{html.escape(str(u.get("title", f"单元 {i+1}")))}</a>'
        for i, u in enumerate(units)
    ]
    mixed = data.get("mixed_exercises", [])
    if mixed:
        nav_links.append('<a class="nav-pill" href="#mixed-section">跨单元混合练习</a>')

    units_html: list[str] = []
    for i, u in enumerate(units, start=1):
        uid = str(u.get("id", f"U{i}"))
        pitfalls = u.get("pitfalls", [])
        pit_items = []
        for p in pitfalls:
            if isinstance(p, dict):
                p_parts = []
                p_title = str(p.get("title") or "").strip()
                if p_title:
                    p_parts.append(f"<strong>{render_inline(p_title)}</strong>")
                p_trap = str(p.get("trap") or p.get("mistake") or p.get("body") or "").strip()
                p_fix = str(p.get("fix") or p.get("rule") or "").strip()
                if p_trap:
                    p_parts.append(f"<div>踩坑：{render_inline(p_trap)}</div>")
                if p_fix:
                    p_parts.append(f"<div>铁律：{render_inline(p_fix)}</div>")
                p_diag = render_diagrams(_collect_diagrams(p), default_open=True, default_title="避坑示意图")
                if p_diag:
                    p_parts.append(p_diag)
                pit_items.append(f"<li>{''.join(p_parts)}</li>")
            else:
                pit_items.append(f"<li>{render_inline(str(p))}</li>")
        pit_html = (
            '<div class="callout warn"><strong>条件与易错点</strong><ul>'
            + "".join(pit_items)
            + "</ul></div>"
            if pitfalls
            else ""
        )

        examples_html: list[str] = []
        for j, ex in enumerate(u.get("examples", []), start=1):
            ex_steps = ex.get("steps", [])
            steps_li = []
            for s_idx, step in enumerate(ex_steps, start=1):
                if isinstance(step, dict):
                    act = render_rich_block(step.get("action"))
                    rsn = render_rich_block(step.get("reason"))
                    s_diag = render_diagrams(
                        _collect_diagrams(step),
                        default_open=True,
                        default_title=f"第 {s_idx} 步示意图",
                    )
                    steps_li.append(
                        f'<div class="step-row" data-step-idx="{s_idx}">'
                        f'<div class="step-badge">第 {s_idx} 步</div>'
                        f'<div class="step-content"><div class="step-action">{act}</div>'
                        + (f'<div class="step-reason"><strong>理由：</strong>{rsn}</div>' if rsn else "")
                        + s_diag
                        + "</div></div>"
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
                + f'<h3>{render_inline(str(ex.get("title", f"例题 {j}")))}</h3></div>'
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

        exercises_html = "".join(
            render_exercise_card(ex, f"{uid}-Q{k}") for k, ex in enumerate(u.get("exercises", []), start=1)
        )
        units_html.append(
            f'<section class="card unit-card" id="unit-{esc_attr(uid)}">'
            f'<h2>{render_inline(str(u.get("title", f"单元 {i}")))}</h2>'
            f'<div class="unit-explain">{render_rich_block(u.get("explanation"))}</div>'
            f'{pit_html}'
            f'{render_widgets(u.get("widgets"))}'
            f'{"".join(examples_html)}'
            + (f'<div class="subsection-title"><h3>举一反三</h3></div><div class="stack-tight">{exercises_html}</div>' if exercises_html else "")
            + "</section>"
        )

    mixed_html = ""
    if mixed:
        m_cards = "".join(render_exercise_card(ex, f"M{k}") for k, ex in enumerate(mixed, start=1))
        mixed_html = (
            f'<section class="card unit-card" id="mixed-section">'
            f'<h2>跨单元混合练习</h2>'
            f'<div class="stack-tight">{m_cards}</div></section>'
        )

    review_html = ""
    if data.get("review_points"):
        r_li = "".join(f"<li>{render_inline(str(r))}</li>" for r in data["review_points"])
        review_html = f'<section class="card"><h2>今日复习要点</h2><ul>{r_li}</ul></section>'

    body = f"""
<header class="page-header">
  <div class="header-pills">{"".join(pills)}</div>
  <h1>{render_inline(str(data.get("title", "每日课程")))}</h1>
  <div class="callout">
    {f'<div><strong>今日目标：</strong><ul>{goals_li}</ul></div>' if goals_li else ""}
    {f'<div class="tag-row"><span class="k">前置知识：</span>{prereq_tags}</div>' if prereq_tags else ""}
    {f'<div><strong>完成标准：</strong>{render_inline(str(data["completion_criteria"]))}</div>' if data.get("completion_criteria") else ""}
  </div>
  <div class="progress-wrap">
    <div class="progress-meta"><span>练习完成与自评</span><span id="day-progress-text">0 / 0</span></div>
    <div class="progress-bar"><div id="day-progress-fill" class="progress-fill"></div></div>
  </div>
</header>
{map_html}
{render_widgets(data.get("widgets"))}
<nav class="sticky-nav card">
  <div class="nav-links">{"".join(nav_links)}</div>
  <div class="nav-controls">
    <button type="button" id="day-copy-btn" class="btn-primary">复制作答与错题反馈</button>
    {render_palette_picker()}
    {render_about_button()}
    <button type="button" class="btn-ghost theme-toggle-btn" data-theme-toggle title="切换浅色/深色主题">🌓</button>
  </div>
</nav>
<main class="stack">
  {"".join(units_html)}
  {mixed_html}
  {review_html}
</main>
"""
    script = """
(() => {
  const state = loadState({ evals: {}, drafts: {}, modes: {} });
  if (!state.modes) state.modes = {};
  const exCards = [...document.querySelectorAll('.exercise-card')];

  function countEvalStates(cards, evals) {
    const counts = { ok: 0, hint: 0, stuck: 0, wrong: 0, pending: 0 };
    cards.forEach(c => {
      const v = evals[c.dataset.exId] || '';
      if (v === '独立做对') counts.ok += 1;
      else if (v === '看提示做对') counts.hint += 1;
      else if (v === '提示后无思路') counts.stuck += 1;
      else if (v === '做错') counts.wrong += 1;
      else counts.pending += 1;
    });
    return counts;
  }

  function refreshProgress() {
    const done = exCards.filter(c => Boolean(state.evals[c.dataset.exId])).length;
    const c = countEvalStates(exCards, state.evals);
    const total = exCards.length;
    const pct = total ? Math.round((done / total) * 100) : 0;
    document.getElementById('day-progress-text').textContent =
      `已自评 ${done} / ${total} 题（独立做对 ${c.ok}｜看提示做对 ${c.hint}｜提示后无思路 ${c.stuck}｜做错 ${c.wrong}）`;
    document.getElementById('day-progress-fill').style.width = `${pct}%`;
  }

  exCards.forEach(card => {
    const id = card.dataset.exId;
    const savedEval = state.evals[id] || '';
    card.querySelectorAll('.eval-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.eval === savedEval);
      btn.addEventListener('click', () => {
        const next = state.evals[id] === btn.dataset.eval ? '' : btn.dataset.eval;
        if (next) state.evals[id] = next;
        else delete state.evals[id];
        saveState(state);
        card.querySelectorAll('.eval-btn').forEach(b => b.classList.toggle('active', b.dataset.eval === next));
        refreshProgress();
      });
    });

    const ta = card.querySelector('.scratch-input');
    if (ta) {
      ta.value = state.drafts[id] || '';
      ta.addEventListener('input', () => {
        state.drafts[id] = ta.value;
        saveState(state);
        renderFormulaPreview(ta);
      });
    }

    const typstPane = card.querySelector('.typst-pane');
    const imgPlaceholder = card.querySelector('.image-answer-placeholder');
    const modeBtns = [...card.querySelectorAll('.mode-btn')];
    function applyAnswerMode(mode) {
      const m = normalizeAnswerMode(mode, getPreferredMathMode());
      card.dataset.answerMode = m;
      modeBtns.forEach(b => b.classList.toggle('active', b.dataset.mode === m));
      if (typstPane) typstPane.hidden = m === 'image';
      if (imgPlaceholder) imgPlaceholder.hidden = m !== 'image';
      if (ta && m !== 'image') {
        ta.placeholder = getMathInputPlaceholder(m);
        renderFormulaPreview(ta, m);
      }
    }
    card._applyAnswerMode = applyAnswerMode;
    applyAnswerMode(state.modes[id] || getPreferredMathMode());
    modeBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const nextMode = normalizeAnswerMode(btn.dataset.mode, getPreferredMathMode());
        state.modes[id] = nextMode;
        saveState(state);
        applyAnswerMode(nextMode);
        if (nextMode === 'typst' || nextMode === 'latex') {
          setPreferredMathMode(nextMode);
          exCards.forEach(other => {
            if (other === card) return;
            const otherId = other.dataset.exId;
            if (!state.modes[otherId] && other._applyAnswerMode) {
              other._applyAnswerMode(nextMode);
            }
          });
        }
      });
    });
  });

  document.querySelectorAll('.example-box').forEach(box => {
    const rows = [...box.querySelectorAll('.step-row')];
    if (!rows.length) return;
    const hint = box.querySelector('.steps-hint');
    const nextBtn = box.querySelector('.step-next-btn');
    const allBtn = box.querySelector('.step-all-btn');
    let shown = 0;
    function renderSteps() {
      rows.forEach((r, idx) => { r.hidden = idx >= shown; });
      if (hint) hint.hidden = shown > 0;
      if (nextBtn) {
        if (shown === 0) nextBtn.textContent = `显示第 1 步 (0/${rows.length})`;
        else if (shown < rows.length) nextBtn.textContent = `显示第 ${shown + 1} 步 (${shown}/${rows.length})`;
        else nextBtn.textContent = `从第 1 步重看 (${rows.length}/${rows.length})`;
      }
      if (allBtn) {
        allBtn.textContent = shown === rows.length ? '收起全部' : '展开全部';
      }
    }
    renderSteps();
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        shown = shown < rows.length ? shown + 1 : 1;
        renderSteps();
      });
    }
    if (allBtn) {
      allBtn.addEventListener('click', () => {
        shown = shown === rows.length ? 0 : rows.length;
        renderSteps();
      });
    }
  });

  document.getElementById('day-copy-btn').addEventListener('click', () => {
    const preferredMath = getPreferredMathMode();
    const draftedModes = [];
    const allNonImageModes = [];
    exCards.forEach(card => {
      const id = card.dataset.exId;
      const mode = normalizeAnswerMode(state.modes[id], preferredMath);
      if (mode !== 'image') {
        allNonImageModes.push(mode);
        const draft = (state.drafts[id] || '').replace(/\\r\\n/g, '\\n').trim();
        if (draft) draftedModes.push(mode);
      }
    });
    const usedModes = draftedModes.length ? draftedModes : (allNonImageModes.length ? allNonImageModes : [preferredMath]);
    const hasMixedModes = usedModes.includes('typst') && usedModes.includes('latex');
    const syntaxNote = getExerciseFeedbackSyntaxNote(usedModes);
    const lines = [`【${document.title}】今日练习反馈${syntaxNote}：`];
    const evalCounts = countEvalStates(exCards, state.evals);
    lines.push(`自评统计：独立做对 ${evalCounts.ok}｜看提示做对 ${evalCounts.hint}｜提示后无思路 ${evalCounts.stuck}｜做错 ${evalCounts.wrong}｜待完成 ${evalCounts.pending}`);
    exCards.forEach(card => {
      const id = card.dataset.exId;
      const ev = state.evals[id] || '待完成';
      const mode = normalizeAnswerMode(state.modes[id], preferredMath);
      const draft = (state.drafts[id] || '').replace(/\\r\\n/g, '\\n').trim();
      const syntaxTag = hasMixedModes ? `（${mode === 'latex' ? 'LaTeX' : 'Typst'}）` : '';
      if (mode === 'image') {
        lines.push(`- ${id}：${ev} | 作答：答案在图片上（详见另附图片）`);
      } else if (!draft) {
        lines.push(`- ${id}：${ev}`);
      } else if (draft.includes('\\n')) {
        lines.push(`- ${id}：${ev}${syntaxTag}`);
        draft.split('\\n').forEach(ln => lines.push(`  ${ln}`));
      } else {
        lines.push(`- ${id}：${ev} | 作答${syntaxTag}：${draft}`);
      }
    });
    if (typeof window.buildSwipePreferenceDiff === 'function') {
      const diff = window.buildSwipePreferenceDiff({
        theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
        palette: typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest',
        math_input_mode: preferredMath,
      }, { keys: ['theme', 'palette', 'math_input_mode'] });
      if (diff && Array.isArray(diff.sectionLines) && diff.sectionLines.length) {
        lines.push('', ...diff.sectionLines);
      }
    }
    copyText(lines.join('\\n'), document.getElementById('day-copy-btn'));
  });

  refreshProgress();
})();
"""
    return body, script


def render_errors(data: dict[str, Any]) -> tuple[str, str]:
    items = data.get("items", [])
    error_types = sorted({str(it.get("error_type", "")) for it in items if it.get("error_type")})
    redo_options = ["未复做", "独立做对", "订正后做对", "未做对"]
    mastery_options = ["未掌握", "巩固中", "已掌握"]

    type_opts = ['<option value="ALL">全部错因</option>'] + [
        f'<option value="{esc_attr(t)}">{html.escape(t)}</option>' for t in error_types
    ]

    cards_html: list[str] = []
    for idx, it in enumerate(items, start=1):
        eid = str(it.get("id", f"ERR-{idx:02d}"))
        sim = bool(it.get("simulated", False))
        sim_badge = '<span class="pill pill-sim">模拟</span>' if sim else ""
        etype = str(it.get("error_type", "未分类"))
        init_mastery = str(it.get("mastery", "未掌握"))
        if init_mastery not in mastery_options:
            init_mastery = "未掌握"

        mastery_btns = "".join(
            f'<button type="button" class="state-btn" data-mastery="{esc_attr(m)}">{html.escape(m)}</button>'
            for m in mastery_options
        )

        dates = it.get("redo_dates", [])
        redo_log_html = ""
        if dates:
            date_rows = []
            for d in dates:
                opts = "".join(
                    f'<button type="button" class="redo-opt" data-date="{esc_attr(d)}" data-res="{esc_attr(r)}">{html.escape(r)}</button>'
                    for r in redo_options
                )
                date_rows.append(
                    f'<div class="redo-date-row"><span class="redo-date-label">{html.escape(str(d))}</span>'
                    f'<div class="redo-opts">{opts}</div></div>'
                )
            redo_log_html = f'<div class="kv"><span class="k">复做记录</span><div class="v redo-grid">{"".join(date_rows)}</div></div>'

        redo_html = ""
        redo = it.get("redo")
        if isinstance(redo, dict) and redo.get("prompt"):
            redo_card = render_exercise_card(
                {
                    "id": f"{eid}-再做一题",
                    "type": "再做一题",
                    "source": "变式复做",
                    "prompt": redo.get("prompt"),
                    "hints": redo.get("hints", []),
                    "solution": redo.get("solution", ""),
                },
                f"{eid}-REDO",
            )
            redo_html = f'<div class="subsection-title"><h3>再做一题</h3></div>{redo_card}'

        cards_html.append(
            f'<article class="card err-card" data-err-id="{esc_attr(eid)}" data-type="{esc_attr(etype)}" '
            f'data-sim="{str(sim).lower()}" data-default-mastery="{esc_attr(init_mastery)}">'
            f'<div class="kp-top"><div class="kp-title-wrap"><span class="badge-id">{html.escape(eid)}</span>'
            f'{sim_badge}<span class="pill">{html.escape(etype)}</span>'
            + (f'<span class="pill pill-subtle">{html.escape(str(it["topic"]))}</span>' if it.get("topic") else "")
            + f'<h2>{render_inline(str(it.get("title", f"错题 {idx}")))}</h2></div>'
            f'<div class="state-group">{mastery_btns}</div></div>'
            f'<div class="kp-body">'
            + (f'<div class="kv"><span class="k">原题出处</span><div class="v muted">{render_inline(str(it["source"]))}</div></div>' if it.get("source") else "")
            + f'<div class="kv"><span class="k">原题</span><div class="v">{render_rich_block(it.get("prompt"))}</div></div>'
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

    # No cover, no intro page, no mindmap: minimal filter bar then directly into Error 1
    body = f"""
<section class="toolbar card compact-bar">
  <input id="err-search" class="search-input" type="search" placeholder="筛选错题、考点、错因…">
  <select id="err-type-filter" class="select-input">{"".join(type_opts)}</select>
  <select id="err-mastery-filter" class="select-input">
    <option value="ALL">全部掌握状态</option>
    <option value="未掌握">未掌握</option>
    <option value="巩固中">巩固中</option>
    <option value="已掌握">已掌握</option>
  </select>
  <label class="toggle-chip"><input type="checkbox" id="err-hide-sim"> 隐藏模拟</label>
  <button type="button" id="err-copy-btn" class="btn-primary">复制复做记录</button>
  <div class="toolbar-controls">
    {render_palette_picker()}
    {render_about_button()}
    <button type="button" class="btn-ghost theme-toggle-btn" data-theme-toggle title="切换浅色/深色主题">🌓</button>
  </div>
</section>
<main class="stack">{"".join(cards_html)}</main>
"""
    script = """
(() => {
  const state = loadState({ mastery: {}, redoLog: {}, evals: {}, drafts: {}, modes: {} });
  if (!state.modes) state.modes = {};
  const errCards = [...document.querySelectorAll('.err-card')];
  const exCards = [...document.querySelectorAll('.exercise-card')];

  function getMastery(card) {
    return state.mastery[card.dataset.errId] || card.dataset.defaultMastery || '未掌握';
  }

  function applyStates() {
    errCards.forEach(card => {
      const id = card.dataset.errId;
      const m = getMastery(card);
      card.querySelectorAll('[data-mastery]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.mastery === m);
      });
      card.querySelectorAll('.redo-opt').forEach(btn => {
        const key = `${id}::${btn.dataset.date}`;
        const cur = state.redoLog[key] || '';
        btn.classList.toggle('active', btn.dataset.res === cur);
      });
    });
  }

  function filterErrors() {
    const q = (document.getElementById('err-search').value || '').trim().toLowerCase();
    const tp = document.getElementById('err-type-filter').value;
    const ms = document.getElementById('err-mastery-filter').value;
    const hideSim = document.getElementById('err-hide-sim').checked;
    errCards.forEach(card => {
      const okQ = !q || card.textContent.toLowerCase().includes(q);
      const okTp = tp === 'ALL' || card.dataset.type === tp;
      const okMs = ms === 'ALL' || getMastery(card) === ms;
      const okSim = !hideSim || card.dataset.sim !== 'true';
      card.hidden = !(okQ && okTp && okMs && okSim);
    });
  }

  errCards.forEach(card => {
    const id = card.dataset.errId;
    card.querySelectorAll('[data-mastery]').forEach(btn => {
      btn.addEventListener('click', () => {
        state.mastery[id] = btn.dataset.mastery;
        saveState(state);
        applyStates();
        filterErrors();
      });
    });
    card.querySelectorAll('.redo-opt').forEach(btn => {
      btn.addEventListener('click', () => {
        const key = `${id}::${btn.dataset.date}`;
        state.redoLog[key] = state.redoLog[key] === btn.dataset.res ? '' : btn.dataset.res;
        saveState(state);
        applyStates();
      });
    });
  });

  exCards.forEach(card => {
    const id = card.dataset.exId;
    const savedEval = state.evals[id] || '';
    card.querySelectorAll('.eval-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.eval === savedEval);
      btn.addEventListener('click', () => {
        const next = state.evals[id] === btn.dataset.eval ? '' : btn.dataset.eval;
        if (next) state.evals[id] = next;
        else delete state.evals[id];
        saveState(state);
        card.querySelectorAll('.eval-btn').forEach(b => b.classList.toggle('active', b.dataset.eval === next));
      });
    });
    const ta = card.querySelector('.scratch-input');
    if (ta) {
      ta.value = state.drafts[id] || '';
      ta.addEventListener('input', () => {
        state.drafts[id] = ta.value;
        saveState(state);
        renderFormulaPreview(ta);
      });
    }

    const typstPane = card.querySelector('.typst-pane');
    const imgPlaceholder = card.querySelector('.image-answer-placeholder');
    const modeBtns = [...card.querySelectorAll('.mode-btn')];
    function applyAnswerMode(mode) {
      const m = normalizeAnswerMode(mode, getPreferredMathMode());
      card.dataset.answerMode = m;
      modeBtns.forEach(b => b.classList.toggle('active', b.dataset.mode === m));
      if (typstPane) typstPane.hidden = m === 'image';
      if (imgPlaceholder) imgPlaceholder.hidden = m !== 'image';
      if (ta && m !== 'image') {
        ta.placeholder = getMathInputPlaceholder(m);
        renderFormulaPreview(ta, m);
      }
    }
    card._applyAnswerMode = applyAnswerMode;
    applyAnswerMode(state.modes[id] || getPreferredMathMode());
    modeBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const nextMode = normalizeAnswerMode(btn.dataset.mode, getPreferredMathMode());
        state.modes[id] = nextMode;
        saveState(state);
        applyAnswerMode(nextMode);
        if (nextMode === 'typst' || nextMode === 'latex') {
          setPreferredMathMode(nextMode);
          document.querySelectorAll('.exercise-card').forEach(other => {
            if (other === card) return;
            const otherId = other.dataset.exId;
            if (!state.modes[otherId] && other._applyAnswerMode) {
              other._applyAnswerMode(nextMode);
            }
          });
        }
      });
    });
  });

  document.getElementById('err-search').addEventListener('input', filterErrors);
  document.getElementById('err-type-filter').addEventListener('change', filterErrors);
  document.getElementById('err-mastery-filter').addEventListener('change', filterErrors);
  document.getElementById('err-hide-sim').addEventListener('change', filterErrors);

  document.getElementById('err-copy-btn').addEventListener('click', () => {
    const preferredMath = getPreferredMathMode();
    const draftedModes = [];
    const allNonImageModes = [];
    errCards.forEach(card => {
      const redoCard = card.querySelector('.exercise-card');
      if (!redoCard) return;
      const rId = redoCard.dataset.exId;
      const rMode = normalizeAnswerMode(state.modes[rId], preferredMath);
      if (rMode !== 'image') {
        allNonImageModes.push(rMode);
        const rDraft = (state.drafts[rId] || '').replace(/\\r\\n/g, '\\n').trim();
        if (rDraft) draftedModes.push(rMode);
      }
    });
    const usedModes = draftedModes.length ? draftedModes : (allNonImageModes.length ? allNonImageModes : [preferredMath]);
    const hasMixedModes = usedModes.includes('typst') && usedModes.includes('latex');
    const syntaxNote = getExerciseFeedbackSyntaxNote(usedModes);
    const lines = [`【${document.title}】复做记录${syntaxNote.replace('（公式', '（作答公式')}：`];
    errCards.forEach(card => {
      const id = card.dataset.errId;
      const tag = card.dataset.sim === 'true' ? ' [模拟]' : '';
      const logs = [];
      card.querySelectorAll('.redo-date-row').forEach(row => {
        const d = row.querySelector('.redo-date-label').textContent;
        const val = state.redoLog[`${id}::${d}`] || '未复做';
        logs.push(`${d}:${val}`);
      });
      lines.push(`- ${id}${tag}：${getMastery(card)}` + (logs.length ? `（${logs.join('，')}）` : ''));
      const redoCard = card.querySelector('.exercise-card');
      if (redoCard) {
        const rId = redoCard.dataset.exId;
        const rEval = state.evals[rId] || '';
        const rMode = normalizeAnswerMode(state.modes[rId], preferredMath);
        const rDraft = (state.drafts[rId] || '').replace(/\\r\\n/g, '\\n').trim();
        const syntaxTag = hasMixedModes ? `（${rMode === 'latex' ? 'LaTeX' : 'Typst'}）` : '';
        if (rEval || rDraft || rMode === 'image') {
          const evLabel = rEval || '待自评';
          if (rMode === 'image') {
            lines.push(`  - 再做一题：${evLabel} | 作答：答案在图片上（详见另附图片）`);
          } else if (!rDraft) {
            lines.push(`  - 再做一题：${evLabel}`);
          } else if (rDraft.includes('\\n')) {
            lines.push(`  - 再做一题：${evLabel}${syntaxTag}`);
            rDraft.split('\\n').forEach(ln => lines.push(`    ${ln}`));
          } else {
            lines.push(`  - 再做一题：${evLabel} | 作答${syntaxTag}：${rDraft}`);
          }
        }
      }
    });
    copyText(lines.join('\\n'), document.getElementById('err-copy-btn'));
  });

  applyStates();
})();
"""
    return body, script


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
            "board-dot": "rgba(47, 82, 65, 0.11)",
            "border": "#DFDDD4",
            "text": "#222B26",
            "muted": "#66726B",
            "accent": "#2F5241",
            "accent-strong": "#234032",
            "accent-soft": "#E6EFEA",
            "warn": "#A95A42",
            "warn-soft": "#F8EAE5",
            "callout-warn-bg": "#FCF8F6",
            "amber": "#9A6B2F",
            "amber-soft": "#FAF1E2",
            "pill-subtle-bg": "#F4F3EE",
            "solution-summary": "#254334",
            "cloze-bg": "#E6EFEA",
            "cloze-border": "#8EB09D",
            "shadow": "0 2px 10px rgba(34, 43, 38, 0.05)",
            "shadow-active": "0 14px 36px rgba(47, 82, 65, 0.14)",
        },
        "dark": {
            "bg": "#141816",
            "surface": "#1D2320",
            "surface-soft": "#252D29",
            "surface-card": "#202723",
            "surface-elevated": "#242C28",
            "surface-inset": "#1A201D",
            "board-bg": "#171D1A",
            "board-dot": "rgba(140, 198, 165, 0.12)",
            "border": "#333E38",
            "text": "#E9EDE9",
            "muted": "#9BA8A1",
            "accent": "#6BB38C",
            "accent-strong": "#87C9A5",
            "accent-soft": "rgba(107, 179, 140, 0.16)",
            "warn": "#E2856B",
            "warn-soft": "rgba(226, 133, 107, 0.16)",
            "callout-warn-bg": "#2A201E",
            "amber": "#E5AE59",
            "amber-soft": "rgba(229, 174, 89, 0.16)",
            "pill-subtle-bg": "#2A332E",
            "solution-summary": "#87C9A5",
            "cloze-bg": "rgba(107, 179, 140, 0.18)",
            "cloze-border": "rgba(107, 179, 140, 0.55)",
            "shadow": "0 6px 24px rgba(0, 0, 0, 0.32)",
            "shadow-active": "0 18px 46px rgba(0, 0, 0, 0.52)",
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
            "warn": "#A14834",
            "warn-soft": "#F9E7E1",
            "callout-warn-bg": "#FCF6F1",
            "amber": "#8B5E1A",
            "amber-soft": "#F8EDD7",
            "pill-subtle-bg": "#F4EDE0",
            "solution-summary": "#554028",
            "cloze-bg": "#EFE6D5",
            "cloze-border": "#B39672",
            "shadow": "0 2px 10px rgba(45, 36, 27, 0.06)",
            "shadow-active": "0 14px 36px rgba(107, 83, 53, 0.15)",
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
            "warn": "#E68A70",
            "warn-soft": "rgba(230, 138, 112, 0.16)",
            "callout-warn-bg": "#2B201B",
            "amber": "#E6BA62",
            "amber-soft": "rgba(230, 186, 98, 0.16)",
            "pill-subtle-bg": "#322A21",
            "solution-summary": "#E2BE92",
            "cloze-bg": "rgba(209, 167, 116, 0.18)",
            "cloze-border": "rgba(209, 167, 116, 0.55)",
            "shadow": "0 6px 24px rgba(0, 0, 0, 0.34)",
            "shadow-active": "0 18px 46px rgba(0, 0, 0, 0.54)",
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
            "warn": "#A64B42",
            "warn-soft": "#F9E7E5",
            "callout-warn-bg": "#FCF6F5",
            "amber": "#8A5E22",
            "amber-soft": "#F9EFE0",
            "pill-subtle-bg": "#EEF3F8",
            "solution-summary": "#24435E",
            "cloze-bg": "#E2ECF5",
            "cloze-border": "#87A8C4",
            "shadow": "0 2px 10px rgba(29, 40, 51, 0.05)",
            "shadow-active": "0 14px 36px rgba(47, 85, 119, 0.14)",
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
            "warn": "#E58B80",
            "warn-soft": "rgba(229, 139, 128, 0.16)",
            "callout-warn-bg": "#272022",
            "amber": "#E6B665",
            "amber-soft": "rgba(230, 182, 101, 0.16)",
            "pill-subtle-bg": "#26303F",
            "solution-summary": "#9AC4E5",
            "cloze-bg": "rgba(120, 174, 217, 0.18)",
            "cloze-border": "rgba(120, 174, 217, 0.55)",
            "shadow": "0 6px 24px rgba(0, 0, 0, 0.34)",
            "shadow-active": "0 18px 46px rgba(0, 0, 0, 0.54)",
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
            "warn": "#A64952",
            "warn-soft": "#F9E6E8",
            "callout-warn-bg": "#FCF6F7",
            "amber": "#8A5B26",
            "amber-soft": "#F9EFE1",
            "pill-subtle-bg": "#F3EEF4",
            "solution-summary": "#4D3353",
            "cloze-bg": "#ECE3EF",
            "cloze-border": "#A88CAD",
            "shadow": "0 2px 10px rgba(42, 33, 45, 0.05)",
            "shadow-active": "0 14px 36px rgba(98, 67, 104, 0.14)",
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
            "warn": "#E68993",
            "warn-soft": "rgba(230, 137, 147, 0.16)",
            "callout-warn-bg": "#2A1F24",
            "amber": "#E6B668",
            "amber-soft": "rgba(230, 182, 104, 0.16)",
            "pill-subtle-bg": "#2F2836",
            "solution-summary": "#CEAEDA",
            "cloze-bg": "rgba(185, 145, 199, 0.18)",
            "cloze-border": "rgba(185, 145, 199, 0.55)",
            "shadow": "0 6px 24px rgba(0, 0, 0, 0.34)",
            "shadow-active": "0 18px 46px rgba(0, 0, 0, 0.54)",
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
            "warn": "#9E3B2B",
            "warn-soft": "#FAE5E1",
            "callout-warn-bg": "#FDF7F6",
            "amber": "#85520E",
            "amber-soft": "#FAF0DC",
            "pill-subtle-bg": "#F1F2F4",
            "solution-summary": "#143A2D",
            "cloze-bg": "#E3EFEA",
            "cloze-border": "#6D9D8B",
            "shadow": "0 2px 10px rgba(24, 28, 32, 0.06)",
            "shadow-active": "0 14px 36px rgba(24, 28, 32, 0.14)",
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
            "warn": "#F08B78",
            "warn-soft": "rgba(240, 139, 120, 0.16)",
            "callout-warn-bg": "#271E1D",
            "amber": "#F0BE62",
            "amber-soft": "rgba(240, 190, 98, 0.16)",
            "pill-subtle-bg": "#252A2F",
            "solution-summary": "#8ADAB7",
            "cloze-bg": "rgba(108, 201, 161, 0.18)",
            "cloze-border": "rgba(108, 201, 161, 0.58)",
            "shadow": "0 6px 24px rgba(0, 0, 0, 0.40)",
            "shadow-active": "0 18px 46px rgba(0, 0, 0, 0.62)",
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
DEFAULT_PREFERENCES: dict[str, Any] = {
    "theme": None,
    "palette": "forest",
    "sound": True,
    "sound_volume": 100,
    "idle_remind_min": 0,
    "idle_remind_sec": 0,
    "idle_remind_continuous": False,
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
        'aria-label="选择配色方案" title="选择配色方案">🎨</button>'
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
        '<div class="about-modal-subtitle">交互式卡片流课程 Skill · 单文件自包含 HTML</div>'
        "</div>"
        "</div>"
        '<button type="button" class="about-modal-close" data-about-close aria-label="关闭关于面板">关闭 Esc</button>'
        "</div>"
        '<p class="about-modal-desc">把教材、考纲、真题或长讲义拆解为左右露边的双栏卡片流课程，支持公式内挖空、3 秒快检、分步板书、练习实时预览与双层「没听懂」救援。</p>'
        '<dl class="about-meta-list">'
        f'<div class="about-meta-row"><dt>Skill 版本</dt><dd><span class="about-version-badge">v{ver_esc}</span></dd></div>'
        f'<div class="about-meta-row"><dt>当前页面</dt><dd>{html.escape(kind_label)}</dd></div>'
        f'<div class="about-meta-row"><dt>GitHub 仓库</dt><dd><a class="about-meta-link" href="{repo_esc}" target="_blank" rel="noopener noreferrer">MinzeKoi/Swipe-Review</a></dd></div>'
        f'<div class="about-meta-row"><dt>作者维护</dt><dd><a class="about-meta-link" href="{author_url_esc}" target="_blank" rel="noopener noreferrer">{html.escape(SKILL_AUTHOR)}</a></dd></div>'
        f'<div class="about-meta-row"><dt>演进来源</dt><dd><a class="about-meta-link" href="{upstream_url_esc}" target="_blank" rel="noopener noreferrer">{html.escape(SKILL_UPSTREAM_NAME)}</a></dd></div>'
        f'<div class="about-meta-row"><dt>开源协议</dt><dd>{html.escape(SKILL_LICENSE)} License</dd></div>'
        "</dl>"
        '<p class="about-privacy-note">复制的排查信息与提 Issue 提示词仅包含版本号、页面类型、当前卡片标题、主题配色与窗口/浏览器摘要，不含任何本地文件路径或私密学习内容。</p>'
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


CSS = _build_palette_css() + """
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, -apple-system, sans-serif;
  line-height: 1.7;
  font-size: 16px;
}
.shell { max-width: 980px; margin: 0 auto; padding: 28px 20px 64px; }
h1 { margin: 8px 0 14px; font-size: 1.85rem; line-height: 1.3; }
h2 { margin: 0 0 12px; font-size: 1.3rem; line-height: 1.35; }
h3 { margin: 0; font-size: 1.08rem; line-height: 1.4; }
h4 { margin: 14px 0 8px; font-size: 0.98rem; }
p { margin: 0 0 10px; }
p:last-child { margin-bottom: 0; }
ul, ol { margin: 6px 0; padding-left: 1.4em; }
li + li { margin-top: 4px; }
code {
  background: var(--surface-soft);
  padding: 2px 6px;
  border-radius: 6px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.9em;
}
a { color: var(--accent); text-decoration: none; border-bottom: 1px solid color-mix(in srgb, var(--accent) 35%, transparent); }
a:hover { border-bottom-color: var(--accent); }
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px 22px;
  box-shadow: var(--shadow);
}
.stack { display: flex; flex-direction: column; gap: 16px; }
.stack-tight { display: flex; flex-direction: column; gap: 12px; }
.page-header { margin-bottom: 18px; }
.header-pills, .filter-row, .tag-row, .nav-links {
  display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
}
.pill {
  display: inline-flex; align-items: center;
  padding: 3px 10px; border-radius: 999px; font-size: 0.82rem; font-weight: 600;
  background: var(--surface-soft); color: var(--text);
}
.pill-accent { background: var(--accent-soft); color: var(--accent); }
.pill-warn { background: var(--amber-soft); color: var(--amber); }
.pill-sim { background: var(--warn-soft); color: var(--warn); }
.pill-subtle { background: var(--pill-subtle-bg); color: var(--muted); font-weight: 500; }
.prio-高 { background: var(--warn-soft); color: var(--warn); }
.prio-中 { background: var(--amber-soft); color: var(--amber); }
.prio-低 { background: var(--accent-soft); color: var(--accent); }
.badge-id {
  display: inline-block; font-family: ui-monospace, monospace; font-size: 0.82rem;
  font-weight: 700; padding: 2px 8px; border-radius: 6px;
  background: var(--accent); color: #fff;
}
.callout {
  background: var(--surface); border-left: 4px solid var(--accent);
  border-radius: 10px; padding: 12px 16px; margin: 12px 0;
  border-top: 1px solid var(--border); border-right: 1px solid var(--border); border-bottom: 1px solid var(--border);
}
.callout.warn { border-left-color: var(--warn); background: var(--callout-warn-bg); }
.warn-text { color: var(--warn); }
.muted { color: var(--muted); font-size: 0.92rem; }
.progress-wrap { margin-top: 12px; }
.progress-meta { display: flex; justify-content: space-between; font-size: 0.88rem; color: var(--muted); margin-bottom: 6px; }
.progress-bar { height: 9px; background: var(--border); border-radius: 999px; overflow: hidden; }
.progress-fill { height: 100%; width: 0%; background: var(--accent); transition: width 0.2s ease; }
.toolbar { margin-bottom: 16px; display: flex; flex-direction: column; gap: 10px; }
.toolbar.compact-bar { flex-direction: row; flex-wrap: wrap; align-items: center; }
.search-input, .select-input, .scratch-input {
  border: 1px solid var(--border); border-radius: 9px; padding: 8px 12px;
  font-size: 0.94rem; background: var(--surface-elevated); color: var(--text); font-family: inherit;
}
.search-input { flex: 1; min-width: 220px; }
.scratch-input { width: 100%; resize: vertical; margin-top: 8px; background: var(--surface-card); }
.scratch-preview {
  margin-top: 8px; padding: 10px 12px; border: 1px dashed var(--border);
  border-radius: 9px; background: var(--surface-elevated);
}
.scratch-preview-label { font-size: 0.78rem; font-weight: 600; color: var(--muted); margin-bottom: 4px; }
.scratch-preview-body { font-size: 0.96rem; line-height: 1.7; overflow-x: auto; }
.scratch-preview-body .typst-block { margin: 8px 0; text-align: center; overflow-x: auto; }
.scratch-preview-body .typst-empty { color: var(--muted); font-size: 0.86rem; }
.scratch-preview-body .typst-fallback { background: var(--warn-soft); color: var(--warn); }
.scratch-wrap { margin-top: 10px; }
.answer-mode-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 6px;
}
.answer-mode-label { font-size: 0.84rem; color: var(--muted); font-weight: 600; }
.mode-btn {
  border: 1px solid var(--border); background: var(--surface-elevated); color: var(--text);
  border-radius: 999px; padding: 4px 11px; font-size: 0.82rem; cursor: pointer;
  font-family: inherit; transition: all 0.15s ease;
}
.mode-btn:hover { border-color: var(--accent); }
.mode-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 600; }
.mode-btn[data-mode="image"].active { background: var(--amber); border-color: var(--amber); }
.image-answer-placeholder {
  margin-top: 8px; padding: 22px 16px; min-height: 92px;
  border: 2px dashed var(--amber); border-radius: 10px;
  background: var(--amber-soft); color: var(--amber);
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; gap: 6px;
}
.image-placeholder-badge { font-weight: 700; font-size: 0.96rem; }
.image-placeholder-hint { font-size: 0.85rem; color: var(--muted); }
.chip, .state-btn, .eval-btn, .redo-opt, .btn-primary, .btn-ghost, .ref-link, .nav-pill {
  border: 1px solid var(--border); background: var(--surface-elevated); color: var(--text);
  border-radius: 999px; padding: 5px 12px; font-size: 0.85rem; cursor: pointer;
  font-family: inherit; transition: all 0.15s ease;
}
.chip:hover, .state-btn:hover, .eval-btn:hover, .redo-opt:hover, .btn-ghost:hover { border-color: var(--accent); }
.chip.active, .state-btn.active, .eval-btn.active, .redo-opt.active {
  background: var(--accent); color: #fff; border-color: var(--accent);
}
.eval-btn[data-eval="独立做对"].active {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
.eval-btn[data-eval="看提示做对"].active {
  background: var(--amber); border-color: var(--amber); color: #fff;
}
.eval-btn[data-eval="提示后无思路"].active {
  background: color-mix(in srgb, var(--warn) 58%, var(--amber));
  border-color: color-mix(in srgb, var(--warn) 58%, var(--amber));
  color: #fff;
}
.eval-btn[data-eval="做错"].active, .redo-opt[data-res="未做对"].active, .state-btn[data-mastery="未掌握"].active {
  background: var(--warn); border-color: var(--warn); color: #fff;
}
:root[data-theme="dark"] .eval-btn[data-eval="独立做对"].active {
  color: #102018;
}
:root[data-theme="dark"] .eval-btn[data-eval="看提示做对"].active {
  color: #241907;
}
:root[data-theme="dark"] .eval-btn[data-eval="提示后无思路"].active {
  color: #231109;
}
:root[data-theme="dark"] .eval-btn[data-eval="做错"].active {
  color: #270e0c;
}
.btn-primary {
  background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 600;
}
.btn-primary:hover { opacity: 0.92; }
.toggle-chip {
  display: inline-flex; align-items: center; gap: 6px; font-size: 0.88rem;
  padding: 5px 12px; border: 1px solid var(--border); border-radius: 999px; cursor: pointer;
}
.kp-top, .ex-head, .section-head {
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 10px;
}
.kp-title-wrap, .ex-title-wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.state-group, .eval-group, .step-controls { display: flex; flex-wrap: wrap; gap: 6px; }
.kp-body { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.kv { display: grid; grid-template-columns: 92px 1fr; gap: 10px; align-items: baseline; }
.k { font-size: 0.86rem; font-weight: 600; color: var(--muted); }
.mini-tag {
  display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.82rem;
  background: var(--surface-soft); color: var(--text); margin-right: 4px;
}
.map-grid, .phase-grid, .path-grid, .meta-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-top: 12px;
}
.map-node, .phase-card {
  text-align: left; border: 1px solid var(--border); background: var(--surface-card);
  border-radius: 12px; padding: 12px 14px; cursor: pointer; font-family: inherit; color: var(--text);
}
.map-node.active, .phase-card.active { border-color: var(--accent); background: var(--accent-soft); }
.map-node-head, .phase-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 6px; }
.map-id { font-weight: 700; color: var(--accent); font-size: 0.86rem; }
.map-title { font-weight: 700; }
.map-summary, .map-meta, .phase-gate { font-size: 0.88rem; color: var(--muted); margin-top: 4px; }
.map-tags { margin-top: 8px; display: flex; flex-wrap: wrap; gap: 4px; }
.meta-box { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
.meta-box span { display: block; font-size: 0.8rem; color: var(--muted); }
.checklist { display: flex; flex-direction: column; gap: 8px; margin: 12px 0; }
.check-item { display: flex; gap: 10px; align-items: flex-start; cursor: pointer; }
.check-item input { margin-top: 5px; accent-color: var(--accent); }
.day-status-pill { padding: 3px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; background: var(--surface-soft); }
.day-status-pill.done { background: var(--accent-soft); color: var(--accent); }
.day-status-pill.doing { background: var(--amber-soft); color: var(--amber); }
.day-meta { font-size: 0.9rem; color: var(--muted); margin-top: 4px; }
.sticky-nav {
  position: sticky; top: 10px; z-index: 20; margin-bottom: 16px;
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px;
  padding: 12px 16px;
}
.path-node { background: var(--surface-card); border: 1px solid var(--border); border-radius: 12px; padding: 12px; }
.path-num { font-size: 0.8rem; font-weight: 700; color: var(--accent); }
.path-title { font-weight: 700; margin: 2px 0 4px; }
.path-detail { font-size: 0.88rem; color: var(--muted); }
.example-box {
  background: var(--surface-inset); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px; margin-top: 14px;
}
.steps-container { display: flex; flex-direction: column; gap: 10px; margin: 12px 0; }
.steps-hint { font-size: 0.88rem; color: var(--muted); background: var(--surface-elevated); border: 1px dashed var(--border); border-radius: 10px; padding: 9px 12px; }
.step-row { display: flex; gap: 12px; align-items: flex-start; background: var(--surface-elevated); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
.step-badge { flex: 0 0 auto; font-size: 0.8rem; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 2px 8px; border-radius: 6px; }
.step-reason { margin-top: 4px; font-size: 0.92rem; color: var(--muted); }
.ex-note { font-size: 0.92rem; margin-top: 8px; }
.subsection-title { margin: 18px 0 10px; padding-top: 12px; border-top: 1px solid var(--border); }
.exercise-card {
  background: var(--surface-card); border: 1px solid var(--border); border-radius: 12px; padding: 15px 16px;
}
.ex-prompt { margin-top: 10px; }
.ex-compare { margin-top: 8px; font-size: 0.9rem; color: var(--muted); }
.ex-folds { display: flex; flex-direction: column; gap: 8px; margin-top: 10px; }
.fold-sub, .fold-card {
  border: 1px solid var(--border); border-radius: 10px; background: var(--surface-elevated);
}
.fold-sub summary, .fold-card summary {
  padding: 9px 12px; cursor: pointer; font-weight: 600; font-size: 0.92rem; color: var(--accent);
}
.solution-fold summary { color: var(--solution-summary); }
.fold-body { padding: 0 14px 12px; border-top: 1px solid var(--surface-soft); margin-top: 2px; padding-top: 10px; }
.custom-widget {
  margin: 14px 0; border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 16px; background: var(--surface-card);
}
:root[data-theme="dark"] .custom-widget svg {
  background: #F7F6F2 !important;
  color: #222B26;
}
:root[data-theme="dark"] .custom-widget [id*="readout"] {
  background: var(--surface-inset) !important;
  color: var(--text) !important;
  border-color: var(--border) !important;
}
.diagram-fold {
  margin: 12px 0;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface-card);
  overflow: hidden;
}
.diagram-fold summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  cursor: pointer;
  font-weight: 600;
  font-size: 0.9rem;
  color: var(--accent);
  list-style: none;
  user-select: none;
}
.diagram-fold summary::-webkit-details-marker { display: none; }
.diagram-fold summary::marker { content: ""; }
.diagram-fold summary:hover { background: var(--surface-soft); }
.diagram-summary-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.diagram-fold-hint {
  flex-shrink: 0;
  font-size: 0.76rem;
  font-weight: 500;
  color: var(--muted);
}
.diagram-fold-body {
  padding: 10px 12px 12px;
  border-top: 1px solid var(--surface-soft);
}
.diagram-static { margin: 12px 0; }
.diagram-static-title {
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--accent);
  margin-bottom: 6px;
}
.card-diagram {
  margin: 0;
  padding: 10px;
  border-radius: 8px;
  background: var(--surface);
  border: 1px solid var(--border);
}
.card-diagram svg {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 0 auto;
}
.diagram-caption {
  margin-top: 8px;
  font-size: 0.84rem;
  line-height: 1.5;
  color: var(--muted);
  text-align: center;
}
.cloze-chip {
  display: inline-flex; align-items: center; padding: 1px 8px; margin: 0 2px;
  border-radius: 7px; border: 1.5px dashed var(--cloze-border);
  background: var(--cloze-bg); cursor: pointer; vertical-align: baseline;
  transition: background 0.18s ease, border-color 0.18s ease;
  position: relative;
}
.cloze-chip .cloze-inner {
  transition: filter 0.18s ease, opacity 0.18s ease;
}
.cloze-chip[data-revealed="false"] .cloze-inner {
  filter: blur(6px); opacity: 0.22; user-select: none;
}
.cloze-chip[data-revealed="false"]::after {
  content: "点我"; position: absolute; inset: 0; display: flex; align-items: center;
  justify-content: center; font-size: 0.72rem; font-weight: 700; color: var(--accent);
  letter-spacing: 0.04em; pointer-events: none;
}
.cloze-chip[data-revealed="false"]:hover {
  border-color: var(--accent);
}
.cloze-chip[data-revealed="true"] {
  border-style: solid; border-color: color-mix(in srgb, var(--accent) 45%, transparent);
  background: var(--accent-soft);
}
.cloze-chip[data-revealed="true"] .cloze-inner {
  filter: none; opacity: 1;
}
.katex-html {
  isolation: isolate;
}
.katex .vlist-t2 > .vlist-r:nth-child(2),
.katex .vlist-t2 > .vlist-r:nth-child(2) .vlist,
.katex .vlist-s,
.katex .strut,
.katex .pstrut {
  pointer-events: none;
}
.katex .cloze-chip.cloze-math {
  display: inline-block;
  vertical-align: baseline;
  padding: 0.06em 0.36em;
  margin: 0 0.14em;
  border-radius: 6px;
  line-height: 1.15;
  text-align: center;
  pointer-events: auto;
  z-index: 1;
}
.katex .cloze-chip.cloze-math[data-revealed="false"] {
  min-width: 2.8em;
}
.katex .cloze-chip.cloze-math .cloze-inner {
  display: inline-block;
}
.katex .cloze-chip.cloze-math[data-revealed="false"]::after {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-style: normal;
  font-size: 0.72rem;
  line-height: 1;
  white-space: nowrap;
}
.theme-toggle-btn { padding: 4px 10px; font-size: 0.9rem; line-height: 1.2; }
.toolbar-controls, .nav-controls {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.palette-control {
  position: relative;
  display: inline-flex;
  align-items: center;
}
.palette-popover {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  z-index: 60;
  min-width: 176px;
  max-width: min(230px, calc(100vw - 24px));
  padding: 8px;
  border-radius: 12px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-active);
}
.palette-popover.align-left {
  left: 0;
  right: auto;
}
.palette-popover-title {
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--muted);
  padding: 2px 6px 6px;
  letter-spacing: 0.04em;
}
.palette-option-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.palette-option {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--text);
  font-family: inherit;
  font-size: 0.85rem;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease;
}
.palette-option:hover {
  background: var(--surface-soft);
  border-color: var(--border);
}
.palette-option.active {
  background: var(--accent-soft);
  border-color: color-mix(in srgb, var(--accent) 45%, transparent);
  color: var(--accent);
  font-weight: 600;
}
.palette-swatch {
  width: 18px;
  height: 18px;
  border-radius: 999px;
  border: 1px solid var(--border);
  flex-shrink: 0;
}
.palette-label {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
}
.palette-check {
  font-size: 0.8rem;
  font-weight: 700;
  opacity: 0;
  color: var(--accent);
}
.palette-option.active .palette-check {
  opacity: 1;
}
@media (prefers-reduced-motion: reduce) {
  .palette-toggle-btn, .palette-popover, .palette-option,
  .about-toggle-btn, .about-modal-backdrop, .about-modal, .about-modal-close, .about-action-btn, .about-issue-recopy-btn {
    transition: none !important;
    animation: none !important;
  }
}
.sr-brand-icon {
  display: inline-block;
  vertical-align: middle;
  flex-shrink: 0;
}
.about-toggle-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  padding: 4px 8px;
}
.about-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 90;
  background: rgba(16, 22, 18, 0.42);
  backdrop-filter: blur(2px);
}
.about-modal {
  position: fixed;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 95;
  width: min(500px, calc(100vw - 24px));
  max-height: min(86dvh, 660px);
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 0 20px 16px;
  border-radius: 18px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-active);
  color: var(--text);
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", system-ui, -apple-system, sans-serif;
}
.about-modal-head {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--surface-elevated);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 0 12px;
  border-bottom: 1px solid var(--border);
}
.about-modal-brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.sr-brand-icon-badge {
  border-radius: 12px;
  background: var(--surface-soft);
  border: 1px solid var(--border);
  padding: 3px;
}
.about-modal-title-wrap { min-width: 0; }
.about-modal-title {
  margin: 0;
  font-size: 1.04rem;
  font-weight: 700;
  line-height: 1.3;
  color: var(--text);
}
.about-modal-subtitle {
  margin-top: 2px;
  font-size: 0.78rem;
  color: var(--muted);
  line-height: 1.35;
}
.about-modal-close {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--muted);
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 0.74rem;
  font-weight: 600;
  font-family: inherit;
  white-space: nowrap;
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}
.about-modal-close:hover {
  color: var(--accent);
  border-color: var(--accent);
}
.about-modal-desc {
  margin: 12px 0;
  font-size: 0.86rem;
  line-height: 1.6;
  color: var(--text);
}
.about-meta-list {
  margin: 0;
  padding: 4px 12px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
}
.about-meta-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 7px 0;
  border-bottom: 1px solid var(--border);
  font-size: 0.83rem;
}
.about-meta-row:last-child { border-bottom: none; }
.about-meta-row dt {
  color: var(--muted);
  font-weight: 600;
  white-space: nowrap;
}
.about-meta-row dd {
  margin: 0;
  text-align: right;
  color: var(--text);
  word-break: break-all;
}
.about-version-badge {
  display: inline-block;
  padding: 1px 9px;
  border-radius: 999px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--accent);
  background: var(--accent-soft);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
}
.about-meta-link {
  color: var(--accent);
  text-decoration: none;
  font-weight: 600;
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
}
.about-meta-link:hover { border-bottom-color: var(--accent); }
.about-privacy-note {
  margin: 10px 0 0;
  font-size: 0.74rem;
  line-height: 1.45;
  color: var(--muted);
}
.about-modal-actions {
  margin-top: 12px;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}
.about-action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  padding: 6px 13px;
  font-size: 0.8rem;
  font-weight: 600;
  font-family: inherit;
  text-decoration: none;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
}
.about-action-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.about-action-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.about-action-primary:hover {
  background: var(--accent-strong);
  border-color: var(--accent-strong);
  color: #fff;
}
:root[data-theme="dark"] .about-action-primary,
:root[data-theme="dark"] .about-action-primary:hover {
  color: #102018;
}
.about-issue-preview {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.about-issue-preview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.about-issue-preview-title {
  font-size: 0.76rem;
  font-weight: 700;
  color: var(--muted);
}
.about-issue-recopy-btn {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease;
}
.about-issue-recopy-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.about-issue-textarea {
  width: 100%;
  min-height: 148px;
  max-height: 220px;
  padding: 10px 11px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "PingFang SC", "Microsoft YaHei", monospace;
  font-size: 0.78rem;
  line-height: 1.52;
  resize: vertical;
}
.about-issue-textarea:focus {
  outline: none;
  border-color: var(--accent);
}
.badge-id, .btn-primary, .chip.active, .state-btn.active, .eval-btn.active, .redo-opt.active, .mode-btn.active {
  color: #fff;
}
:root[data-theme="dark"] .badge-id,
:root[data-theme="dark"] .btn-primary,
:root[data-theme="dark"] .chip.active,
:root[data-theme="dark"] .state-btn.active,
:root[data-theme="dark"] .eval-btn.active,
:root[data-theme="dark"] .redo-opt.active,
:root[data-theme="dark"] .mode-btn.active {
  color: #102018;
}
.widget-head { margin-bottom: 10px; }
.widget-title { font-weight: 700; }
.widget-caption { font-size: 0.88rem; color: var(--muted); }
.redo-grid { display: flex; flex-direction: column; gap: 8px; }
.redo-date-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.redo-date-label { font-family: ui-monospace, monospace; font-size: 0.86rem; min-width: 96px; }
.redo-opts { display: flex; flex-wrap: wrap; gap: 6px; }
.table-wrap { overflow-x: auto; margin: 10px 0; }
table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
th { background: var(--surface-soft); font-weight: 600; }
.math-block { overflow-x: auto; margin: 10px 0; text-align: center; }
.flash { box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 35%, transparent); }
@media (max-width: 640px) {
  .kv { grid-template-columns: 1fr; gap: 2px; }
  .sticky-nav { position: static; }
}
"""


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

    title = html.escape(str(data.get("title", "Swipe-Review")))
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
    combined_css = f"{CSS}\n{extra_css}" if extra_css else CSS
    body_attr = f' class="{esc_attr(body_class)}"' if body_class else ""
    wrapped_body = body_html if raw_shell else f'<div class="shell">\n    {body_html}\n  </div>'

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
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/tex2typst@0.6.2/dist/tex2typst.min.js"></script>
  <style>{combined_css}</style>
</head>
<body{body_attr}>
  {wrapped_body}
  {about_modal_html}
  <script>
    const STORAGE_KEY = {storage_key};
    window.SWIPE_META = {swipe_meta_json};
    window.SWIPE_PAGE_DEFAULTS = {page_defaults_json};
    function applySwipeTheme(theme) {{
      const next = theme === 'dark' ? 'dark' : 'light';
      document.documentElement.dataset.theme = next;
      try {{ localStorage.setItem('swipe-review:theme', next); }} catch (_e) {{}}
      document.querySelectorAll('[data-theme-toggle]').forEach(btn => {{
        btn.textContent = next === 'dark' ? '☀️' : '🌓';
        btn.setAttribute('aria-label', next === 'dark' ? '切换到浅色主题' : '切换到深色主题');
        btn.setAttribute('title', next === 'dark' ? '切换到浅色主题' : '切换到深色主题');
      }});
      document.querySelectorAll('[data-theme-option]').forEach(btn => {{
        const active = btn.dataset.themeOption === next;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      }});
    }}
    window.toggleSwipeTheme = function() {{
      const cur = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
      applySwipeTheme(cur === 'dark' ? 'light' : 'dark');
    }};
    const PALETTE_STORAGE_KEY = 'swipe-review:palette';
    const SWIPE_PALETTES = {palette_meta_json};
    const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);
    window.SWIPE_PALETTES = SWIPE_PALETTES;
    function normalizeSwipePalette(palette) {{
      return typeof palette === 'string' && SWIPE_PALETTE_IDS.includes(palette) ? palette : 'forest';
    }}
    function syncSwipePaletteButtons(activeId) {{
      document.querySelectorAll('[data-palette-option]').forEach(btn => {{
        const active = btn.dataset.paletteOption === activeId;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      }});
    }}
    function getDefaultSwipePalette() {{
      const d = window.SWIPE_PAGE_DEFAULTS;
      return normalizeSwipePalette(d && d.palette);
    }}
    window.getSwipePalette = function() {{
      try {{
        const fromDom = document.documentElement && document.documentElement.dataset ? document.documentElement.dataset.palette : '';
        if (typeof fromDom === 'string' && SWIPE_PALETTE_IDS.includes(fromDom)) return fromDom;
        const saved = localStorage.getItem(PALETTE_STORAGE_KEY);
        if (typeof saved === 'string' && SWIPE_PALETTE_IDS.includes(saved)) return saved;
        return getDefaultSwipePalette();
      }} catch (_e) {{
        return getDefaultSwipePalette();
      }}
    }};
    window.applySwipePalette = function(palette) {{
      const next = normalizeSwipePalette(palette);
      if (document.documentElement && document.documentElement.dataset) {{
        document.documentElement.dataset.palette = next;
      }}
      try {{ localStorage.setItem(PALETTE_STORAGE_KEY, next); }} catch (_e) {{}}
      syncSwipePaletteButtons(next);
      return next;
    }};
    function loadState(fallback) {{
      try {{
        const raw = localStorage.getItem(STORAGE_KEY);
        return raw ? Object.assign({{}}, fallback, JSON.parse(raw)) : fallback;
      }} catch (_e) {{
        return fallback;
      }}
    }}
    function saveState(obj) {{
      try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); }} catch (_e) {{}}
    }}
    function copyText(text, btn) {{
      const orig = btn.textContent;
      const done = () => {{
        btn.textContent = '已复制到剪贴板';
        setTimeout(() => {{ btn.textContent = orig; }}, 1500);
      }};
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
      }} else {{
        fallbackCopy(text, done);
      }}
    }}
    function fallbackCopy(text, done) {{
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try {{ document.execCommand('copy'); }} catch (_e) {{}}
      document.body.removeChild(ta);
      done();
    }}
    function escapeHtml(str) {{
      return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }}
    const MATH_INPUT_MODE_KEY = 'swipe-review:math-input-mode';
    function getDefaultMathMode() {{
      const d = window.SWIPE_PAGE_DEFAULTS;
      return (d && d.math_input_mode === 'latex') ? 'latex' : 'typst';
    }}
    function getPreferredMathMode() {{
      try {{
        const saved = localStorage.getItem(MATH_INPUT_MODE_KEY);
        if (saved === 'latex' || saved === 'typst') return saved;
        return getDefaultMathMode();
      }} catch (_e) {{
        return getDefaultMathMode();
      }}
    }}
    function setPreferredMathMode(mode) {{
      const next = mode === 'latex' ? 'latex' : 'typst';
      try {{ localStorage.setItem(MATH_INPUT_MODE_KEY, next); }} catch (_e) {{}}
    }}
    const SFX_CAT_LABELS = {{ nav: '翻页', success: '做对', tap: '按键', idle: '提醒' }};
    const SFX_STYLE_LABELS = {{
      nav: {{ default: '柔和', paper: '纸张', marimba: '木琴', bubble: '水滴' }},
      success: {{ default: '三和弦', chime: '风铃', arcade: '游戏', bell: '钢琴' }},
      tap: {{ default: '轻点', mech: '机械轴', wood: '木鱼', drop: '露珠' }},
      idle: {{ default: '滴滴', chime: '钟声', soft: '轻唤', radar: '三连滴' }},
    }};
    const SFX_VALID_STYLES = {{
      nav: ['default', 'paper', 'marimba', 'bubble'],
      success: ['default', 'chime', 'arcade', 'bell'],
      tap: ['default', 'mech', 'wood', 'drop'],
      idle: ['default', 'chime', 'soft', 'radar'],
    }};
    window.buildSwipePreferenceDiff = function(currentPrefs, options) {{
      const cur = currentPrefs && typeof currentPrefs === 'object' ? currentPrefs : {{}};
      const opts = options && typeof options === 'object' ? options : {{}};
      const base = (opts.baseDefaults && typeof opts.baseDefaults === 'object') ? opts.baseDefaults : (window.SWIPE_PAGE_DEFAULTS || {{}});
      const allowedKeys = Array.isArray(opts.keys) ? new Set(opts.keys) : null;
      const hasKey = k => !allowedKeys || allowedKeys.has(k);
      const lines = [];
      const patch = {{}};

      if (hasKey('theme') && (cur.theme === 'dark' || cur.theme === 'light')) {{
        const initTheme = opts.initialTheme || window.__SWIPE_INITIAL_THEME;
        const baseTheme = (base.theme === 'dark' || base.theme === 'light') ? base.theme : (initTheme === 'dark' ? 'dark' : 'light');
        if (cur.theme !== baseTheme) {{
          lines.push(`- 明暗主题：${{cur.theme === 'dark' ? '深色' : '浅色'}}（theme: "${{cur.theme}}"）`);
          patch.theme = cur.theme;
        }}
      }}

      if (hasKey('palette') && typeof cur.palette === 'string') {{
        const curPalette = normalizeSwipePalette(cur.palette);
        const basePalette = normalizeSwipePalette(base.palette);
        if (curPalette !== basePalette) {{
          const palMeta = (Array.isArray(window.SWIPE_PALETTES) ? window.SWIPE_PALETTES : []).find(p => p.id === curPalette);
          const palLabel = palMeta && palMeta.label ? palMeta.label : curPalette;
          lines.push(`- 护眼配色：${{palLabel}}（palette: "${{curPalette}}"）`);
          patch.palette = curPalette;
        }}
      }}

      if (hasKey('sound') || hasKey('sound_volume')) {{
        const rawBaseVol = (typeof base.sound_volume === 'number' && Number.isFinite(base.sound_volume)) ? Math.round(Math.min(200, Math.max(0, base.sound_volume))) : 100;
        const baseSound = rawBaseVol === 0 ? false : (base.sound !== false);
        const hasCurVol = typeof cur.sound_volume === 'number' && Number.isFinite(cur.sound_volume);
        const curVol = hasCurVol ? Math.round(Math.min(200, Math.max(0, cur.sound_volume))) : rawBaseVol;
        const curSound = (hasKey('sound_volume') && curVol === 0) ? false : (typeof cur.sound === 'boolean' ? cur.sound : baseSound);
        if (hasKey('sound_volume') && curVol === 0 && (rawBaseVol !== 0 || baseSound !== false)) {{
          lines.push('- 音效音量：0% / 静音（sound: false, sound_volume: 0）');
          patch.sound = false;
          patch.sound_volume = 0;
        }} else {{
          if (hasKey('sound') && curSound !== baseSound) {{
            lines.push(`- 音效开关：${{curSound ? '开启' : '静音'}}（sound: ${{curSound}}）`);
            patch.sound = curSound;
          }}
          if (hasKey('sound_volume') && curVol !== rawBaseVol) {{
            const boost = curVol > 100 ? '（增益）' : '';
            lines.push(`- 音效音量：${{curVol}}%${{boost}}（sound_volume: ${{curVol}}）`);
            patch.sound_volume = curVol;
          }}
        }}
      }}

      if ((hasKey('idle_remind_min') || hasKey('idle_remind_sec')) && (
        (typeof cur.idle_remind_sec === 'number' && Number.isFinite(cur.idle_remind_sec)) ||
        (typeof cur.idle_remind_min === 'number' && Number.isFinite(cur.idle_remind_min))
      )) {{
        const toIdleSec = (secVal, minVal) => {{
          if (typeof secVal === 'number' && Number.isFinite(secVal)) {{
            return secVal <= 0 ? 0 : Math.round(Math.min(3600, Math.max(10, secVal)));
          }}
          if (typeof minVal === 'number' && Number.isFinite(minVal)) {{
            return minVal <= 0 ? 0 : Math.round(Math.min(3600, Math.max(10, minVal * 60)));
          }}
          return 0;
        }};
        const formatIdlePrefLabel = sec => {{
          if (sec <= 0) return '关';
          if (sec % 60 === 0) return `${{sec / 60}} 分钟`;
          if (sec < 60) return `${{sec}} 秒`;
          return `${{Math.floor(sec / 60)}} 分 ${{sec % 60}} 秒`;
        }};
        const baseSec = toIdleSec(base.idle_remind_sec, base.idle_remind_min);
        const curSec = toIdleSec(cur.idle_remind_sec, cur.idle_remind_min);
        if (curSec !== baseSec) {{
          const label = formatIdlePrefLabel(curSec);
          if (curSec % 60 === 0) {{
            const mins = curSec / 60;
            lines.push(`- 久未操作提醒：${{label}}（idle_remind_min: ${{mins}}）`);
            patch.idle_remind_min = mins;
          }} else {{
            lines.push(`- 久未操作提醒：${{label}}（idle_remind_sec: ${{curSec}}）`);
            patch.idle_remind_sec = curSec;
          }}
        }}
      }}

      if (hasKey('idle_remind_continuous') && typeof cur.idle_remind_continuous === 'boolean') {{
        const baseCont = Boolean(base.idle_remind_continuous);
        if (cur.idle_remind_continuous !== baseCont) {{
          lines.push(`- 走神提醒持续响铃：${{cur.idle_remind_continuous ? '开启' : '关闭'}}（idle_remind_continuous: ${{cur.idle_remind_continuous}}）`);
          patch.idle_remind_continuous = cur.idle_remind_continuous;
        }}
      }}

      if (hasKey('sound_presets') && cur.sound_presets && typeof cur.sound_presets === 'object') {{
        const basePresets = base.sound_presets && typeof base.sound_presets === 'object' ? base.sound_presets : {{}};
        const changedPresets = {{}};
        const descParts = [];
        Object.keys(SFX_VALID_STYLES).forEach(cat => {{
          const optsList = SFX_VALID_STYLES[cat];
          const baseVal = optsList.includes(basePresets[cat]) ? basePresets[cat] : 'default';
          const curVal = optsList.includes(cur.sound_presets[cat]) ? cur.sound_presets[cat] : 'default';
          if (curVal !== baseVal) {{
            changedPresets[cat] = curVal;
            const catLabel = SFX_CAT_LABELS[cat] || cat;
            const styleLabel = (SFX_STYLE_LABELS[cat] && SFX_STYLE_LABELS[cat][curVal]) || curVal;
            descParts.push(`${{catLabel}}=${{styleLabel}}`);
          }}
        }});
        if (descParts.length) {{
          lines.push(`- 自定义音效：${{descParts.join('、')}}（sound_presets: ${{JSON.stringify(changedPresets)}}）`);
          patch.sound_presets = changedPresets;
        }}
      }}

      if (hasKey('math_input_mode') && (cur.math_input_mode === 'typst' || cur.math_input_mode === 'latex')) {{
        const baseMath = base.math_input_mode === 'latex' ? 'latex' : 'typst';
        if (cur.math_input_mode !== baseMath) {{
          lines.push(`- 默认公式输入：${{cur.math_input_mode === 'latex' ? 'LaTeX' : 'Typst'}}（math_input_mode: "${{cur.math_input_mode}}"）`);
          patch.math_input_mode = cur.math_input_mode;
        }}
      }}

      if (hasKey('show_timer') && typeof cur.show_timer === 'boolean') {{
        const baseShow = base.show_timer !== false;
        if (cur.show_timer !== baseShow) {{
          lines.push(`- 顶栏计时器：${{cur.show_timer ? '显示' : '隐藏'}}（show_timer: ${{cur.show_timer}}）`);
          patch.show_timer = cur.show_timer;
        }}
      }}

      if (hasKey('cloze_default') && (cur.cloze_default === 'hidden' || cur.cloze_default === 'revealed')) {{
        const baseCloze = base.cloze_default === 'revealed' ? 'revealed' : 'hidden';
        if (cur.cloze_default !== baseCloze) {{
          lines.push(`- 默认挖空显示：${{cur.cloze_default === 'revealed' ? '默认展开' : '默认遮挡'}}（cloze_default: "${{cur.cloze_default}}"）`);
          patch.cloze_default = cur.cloze_default;
        }}
      }}

      if (!lines.length) {{
        return {{ lines: [], patch: {{}}, sectionLines: [] }};
      }}
      return {{
        lines,
        patch,
        sectionLines: [
          '【偏好设置变更（供下次生成默认沿用）】',
          ...lines,
          `下次 JSON 建议 preferences：${{JSON.stringify(patch)}}`,
        ],
      }};
    }};
    function normalizeAnswerMode(mode, fallback) {{
      if (mode === 'image' || mode === 'latex' || mode === 'typst') return mode;
      return fallback === 'latex' ? 'latex' : 'typst';
    }}
    function getMathInputPlaceholder(mode) {{
      if (mode === 'latex') {{
        return '在这里写下作答与步骤（自动本地保存；支持 $$...$$、$...$、\\\\[...\\\\]、\\\\(...\\\\) 或直接输入纯 LaTeX 数学表达式）…';
      }}
      return '在这里写下作答与步骤（自动本地保存；输入 $$...$$ 或 $...$ 可直接写 Typst 公式并在下方实时预览）…';
    }}
    function getExerciseFeedbackSyntaxNote(modesUsed) {{
      const hasTypst = Array.isArray(modesUsed) && modesUsed.includes('typst');
      const hasLatex = Array.isArray(modesUsed) && modesUsed.includes('latex');
      if (hasTypst && hasLatex) return '（公式含 Typst 与 LaTeX，详见各题标注）';
      if (hasLatex) return '（公式采用 LaTeX 语法）';
      return '（公式采用 Typst 语法）';
    }}
    function renderTypstSegment(code, displayMode) {{
      const trimmed = code.trim();
      if (!trimmed) {{
        return '<span class="typst-empty">（在 $$...$$ 内输入 Typst 公式，此处将实时渲染）</span>';
      }}
      if (typeof window.typst2tex === 'function' && typeof window.katex === 'object' && typeof window.katex.renderToString === 'function') {{
        try {{
          const tex = window.typst2tex(trimmed);
          const rendered = window.katex.renderToString(tex, {{ displayMode, throwOnError: false }});
          return displayMode ? `<div class="typst-block">${{rendered}}</div>` : `<span class="typst-inline">${{rendered}}</span>`;
        }} catch (_e) {{
          return `<code class="typst-fallback">${{escapeHtml(trimmed)}}</code>`;
        }}
      }}
      return `<code class="typst-fallback">${{escapeHtml(trimmed)}}</code>`;
    }}
    function renderLatexSegment(code, displayMode) {{
      const trimmed = code.trim();
      if (!trimmed) {{
        return '<span class="typst-empty">（在 $$...$$ / $...$ / \\\\[...\\\\] / \\\\(...\\\\) 内输入 LaTeX 公式，此处将实时渲染）</span>';
      }}
      if (typeof window.katex === 'object' && typeof window.katex.renderToString === 'function') {{
        try {{
          const rendered = window.katex.renderToString(trimmed, {{ displayMode, throwOnError: false }});
          return displayMode ? `<div class="typst-block">${{rendered}}</div>` : `<span class="typst-inline">${{rendered}}</span>`;
        }} catch (_e) {{
          return `<code class="typst-fallback">${{escapeHtml(trimmed)}}</code>`;
        }}
      }}
      return `<code class="typst-fallback">${{escapeHtml(trimmed)}}</code>`;
    }}
    function looksLikePureLatexMath(text) {{
      const trimmed = (text || '').trim();
      if (!trimmed) return false;
      if (trimmed.includes('\\\\begin{{')) return true;
      const stripped = trimmed.replace(/\\\\(?:text|mathrm|operatorname)\\s*\\{{[^{{}}]*\\}}/g, '');
      if (/[\\u4e00-\\u9fff]/.test(stripped)) return false;
      if (/\\\\[a-zA-Z]+/.test(trimmed)) return true;
      return /[_^]/.test(stripped) || (/[=<>]/.test(stripped) && /[A-Za-z0-9]/.test(stripped));
    }}
    function renderFormulaPreview(ta, modeOverride) {{
      const wrap = ta.closest('.scratch-wrap');
      if (!wrap) return;
      const preview = wrap.querySelector('.scratch-preview');
      const body = wrap.querySelector('.scratch-preview-body');
      const label = wrap.querySelector('.scratch-preview-label');
      if (!preview || !body) return;
      const card = ta.closest('.exercise-card');
      const rawMode = modeOverride || (card && card.dataset ? card.dataset.answerMode : '');
      const activeMode = rawMode === 'latex' ? 'latex' : (rawMode === 'typst' ? 'typst' : getPreferredMathMode());
      if (label) label.textContent = activeMode === 'latex' ? 'LaTeX 公式预览' : 'Typst 公式预览';

      const val = (ta.value || '').replace(/\\r\\n/g, '\\n');
      if (activeMode === 'latex') {{
        if (!val.trim()) {{
          preview.hidden = true;
          body.innerHTML = '';
          return;
        }}
        const hasDelim = val.includes('$') || val.includes('\\\\[') || val.includes('\\\\(');
        if (hasDelim) {{
          preview.hidden = false;
          const tokenRe = /([$][$][\\s\\S]*?[$][$]|\\\\\\[[\\s\\S]*?\\\\\\]|[$][^$\\n]+?[$]|\\\\\\([\\s\\S]*?\\\\\\))/g;
          let lastIndex = 0;
          let hasFormula = false;
          const chunks = [];
          let m;
          while ((m = tokenRe.exec(val)) !== null) {{
            if (m.index > lastIndex) {{
              chunks.push(escapeHtml(val.slice(lastIndex, m.index)).replace(/\\n/g, '<br>'));
            }}
            const tok = m[0];
            hasFormula = true;
            if (tok.startsWith('$$') || tok.startsWith('\\\\[')) {{
              chunks.push(renderLatexSegment(tok.slice(2, -2), true));
            }} else if (tok.startsWith('\\\\(')) {{
              chunks.push(renderLatexSegment(tok.slice(2, -2), false));
            }} else {{
              chunks.push(renderLatexSegment(tok.slice(1, -1), false));
            }}
            lastIndex = tokenRe.lastIndex;
          }}
          if (lastIndex < val.length) {{
            chunks.push(escapeHtml(val.slice(lastIndex)).replace(/\\n/g, '<br>'));
          }}
          if (!hasFormula) {{
            chunks.push('<div class="typst-empty">（请补全配对的 $$...$$、$...$、\\\\[...\\\\] 或 \\\\(...\\\\) 以渲染 LaTeX 公式）</div>');
          }}
          body.innerHTML = chunks.join('');
          return;
        }}
        if (val.includes('\\\\begin{{')) {{
          preview.hidden = false;
          body.innerHTML = renderLatexSegment(val.trim(), true);
          return;
        }}
        const lines = val.split('\\n');
        const hasMathLine = lines.some(ln => looksLikePureLatexMath(ln));
        if (!hasMathLine) {{
          preview.hidden = true;
          body.innerHTML = '';
          return;
        }}
        preview.hidden = false;
        body.innerHTML = lines.map(ln => {{
          const trimmed = ln.trim();
          if (!trimmed) return '<br>';
          return looksLikePureLatexMath(trimmed)
            ? renderLatexSegment(trimmed, true)
            : `<div>${{escapeHtml(ln)}}</div>`;
        }}).join('');
        return;
      }}

      if (!val.includes('$')) {{
        preview.hidden = true;
        body.innerHTML = '';
        return;
      }}
      preview.hidden = false;
      const tokenRe = /([$][$][\\s\\S]*?[$][$]|[$][^$\\n]+?[$])/g;
      let lastIndex = 0;
      let hasFormula = false;
      const chunks = [];
      let m;
      while ((m = tokenRe.exec(val)) !== null) {{
        if (m.index > lastIndex) {{
          chunks.push(escapeHtml(val.slice(lastIndex, m.index)).replace(/\\n/g, '<br>'));
        }}
        const tok = m[0];
        hasFormula = true;
        if (tok.startsWith('$$')) {{
          chunks.push(renderTypstSegment(tok.slice(2, -2), true));
        }} else {{
          chunks.push(renderTypstSegment(tok.slice(1, -1), false));
        }}
        lastIndex = tokenRe.lastIndex;
      }}
      if (lastIndex < val.length) {{
        chunks.push(escapeHtml(val.slice(lastIndex)).replace(/\\n/g, '<br>'));
      }}
      if (!hasFormula) {{
        chunks.push('<div class="typst-empty">（请补全配对的 $$...$$ 或 $...$ 以渲染 Typst 公式）</div>');
      }}
      body.innerHTML = chunks.join('');
    }}
    function renderTypstPreview(ta) {{
      renderFormulaPreview(ta);
    }}
    function refreshAllTypstPreviews() {{
      document.querySelectorAll('.scratch-input').forEach(ta => renderFormulaPreview(ta));
    }}
    const SWIPE_KATEX_OPTIONS = {{
      delimiters: [
        {{ left: '$$', right: '$$', display: true }},
        {{ left: '$', right: '$', display: false }}
      ],
      throwOnError: false,
      strict: errorCode => (errorCode === 'htmlExtension' ? 'ignore' : 'warn'),
      trust: ctx => Boolean(
        ctx &&
        ctx.command === '\\\\htmlClass' &&
        (ctx.class === 'cloze-chip cloze-math' || ctx.class === 'cloze-inner')
      ),
      macros: {{
        '\\\\swipeCloze': '\\\\htmlClass{{cloze-chip cloze-math}}{{\\\\htmlClass{{cloze-inner}}{{#1}}}}'
      }}
    }};
    function hydrateMathClozes(root) {{
      const scope = root && root.querySelectorAll ? root : document;
      scope.querySelectorAll('.katex-html .cloze-chip.cloze-math').forEach(chip => {{
        if (!chip.hasAttribute('data-revealed')) chip.dataset.revealed = 'false';
        chip.setAttribute('role', 'button');
        chip.setAttribute('tabindex', '0');
        chip.setAttribute('aria-label', '点击揭晓挖空内容');
        chip.setAttribute('title', '点击揭晓（或按空格）');
      }});
    }}
    window.renderSwipeMath = function(el) {{
      const target = el || document.body;
      if (typeof renderMathInElement === 'function') {{
        renderMathInElement(target, SWIPE_KATEX_OPTIONS);
      }}
      hydrateMathClozes(target);
    }};
    document.addEventListener('DOMContentLoaded', () => {{
      applySwipeTheme(document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light');
      document.querySelectorAll('[data-theme-toggle]').forEach(btn => {{
        btn.addEventListener('click', () => window.toggleSwipeTheme());
      }});
      const activePalette = window.getSwipePalette();
      if (document.documentElement && document.documentElement.dataset) {{
        document.documentElement.dataset.palette = activePalette;
      }}
      syncSwipePaletteButtons(activePalette);
      const paletteControls = [...document.querySelectorAll('[data-palette-control]')];
      function closePalettePopovers(returnFocusFrom) {{
        paletteControls.forEach(ctrl => {{
          const pop = ctrl.querySelector('[data-palette-popover]');
          const toggle = ctrl.querySelector('[data-palette-toggle]');
          if (pop && !pop.hidden) {{
            pop.hidden = true;
            pop.classList.remove('align-left');
            if (toggle) {{
              toggle.setAttribute('aria-expanded', 'false');
              if (returnFocusFrom && ctrl === returnFocusFrom) toggle.focus();
            }}
          }}
        }});
      }}
      paletteControls.forEach(ctrl => {{
        const toggle = ctrl.querySelector('[data-palette-toggle]');
        const pop = ctrl.querySelector('[data-palette-popover]');
        if (!toggle || !pop) return;
        toggle.addEventListener('click', ev => {{
          ev.stopPropagation();
          const willOpen = pop.hidden;
          closePalettePopovers(null);
          if (willOpen) {{
            pop.hidden = false;
            toggle.setAttribute('aria-expanded', 'true');
            const rect = pop.getBoundingClientRect();
            if (rect && rect.left < 8) pop.classList.add('align-left');
          }}
        }});
        ctrl.querySelectorAll('[data-palette-option]').forEach(opt => {{
          opt.addEventListener('click', ev => {{
            ev.stopPropagation();
            window.applySwipePalette(opt.dataset.paletteOption);
            closePalettePopovers(ctrl);
          }});
        }});
      }});
      document.addEventListener('click', ev => {{
        if (!paletteControls.length) return;
        const target = ev.target && ev.target.closest ? ev.target.closest('[data-palette-control]') : null;
        if (!target) closePalettePopovers(null);
      }});
      document.addEventListener('keydown', ev => {{
        if (ev.key !== 'Escape' || !paletteControls.length) return;
        const openCtrl = paletteControls.find(ctrl => {{
          const pop = ctrl.querySelector('[data-palette-popover]');
          return pop && !pop.hidden;
        }});
        if (openCtrl) closePalettePopovers(openCtrl);
      }});
      const aboutModal = document.getElementById('about-modal');
      const aboutBackdrop = document.getElementById('about-modal-backdrop');
      const aboutCopyEnvBtn = document.getElementById('about-copy-env-btn');
      const aboutCopyIssueBtn = document.getElementById('about-copy-issue-prompt-btn');
      const aboutIssuePreview = document.getElementById('about-issue-preview');
      const aboutIssueTextarea = document.getElementById('about-issue-prompt-textarea');
      const aboutRecopyIssueBtn = document.getElementById('about-recopy-issue-prompt-btn');
      let aboutLastTrigger = null;
      function buildAboutEnvReport() {{
        const meta = window.SWIPE_META || {{}};
        const rootEl = document.documentElement;
        const theme = rootEl && rootEl.dataset && rootEl.dataset.theme === 'dark' ? 'dark' : 'light';
        const palette = typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest';
        const vw = typeof window.innerWidth === 'number' ? window.innerWidth : 0;
        const vh = typeof window.innerHeight === 'number' ? window.innerHeight : 0;
        const lang = (typeof navigator !== 'undefined' && navigator.language) ? navigator.language : 'unknown';
        const ua = (typeof navigator !== 'undefined' && navigator.userAgent) ? navigator.userAgent.slice(0, 180) : 'unknown';
        const proto = (typeof location !== 'undefined' && location.protocol) ? location.protocol : 'unknown';
        return [
          `Swipe-Review: v${{meta.version || ''}}`,
          `页面类型: ${{meta.docKindLabel || meta.docKind || 'unknown'}}`,
          `主题与配色: ${{theme}} / ${{palette}}`,
          `窗口尺寸: ${{vw}}×${{vh}}`,
          `打开方式: ${{proto}}`,
          `语言: ${{lang}}`,
          `浏览器: ${{ua}}`,
        ].join('\\n');
      }}
      window.buildSwipeIssuePrompt = function() {{
        const meta = window.SWIPE_META || {{}};
        const repoUrl = meta.repoUrl || 'https://github.com/MinzeKoi/Swipe-Review';
        const cardCtx = (typeof window.getSwipeCurrentCardContext === 'function')
          ? window.getSwipeCurrentCardContext()
          : null;
        const ctxLines = [
          `- 仓库地址：${{repoUrl}}`,
          `- Skill 版本：v${{meta.version || ''}}`,
          `- 页面类型：${{meta.docKindLabel || meta.docKind || 'unknown'}}`,
        ];
        if (cardCtx && (cardCtx.title || cardCtx.index)) {{
          const pos = cardCtx.total ? `第 ${{cardCtx.index}}/${{cardCtx.total}} 张` : `第 ${{cardCtx.index}} 张`;
          const kindPart = cardCtx.kind ? `（${{cardCtx.kind}}）` : '';
          ctxLines.push(`- 当前卡片：${{pos}}${{cardCtx.title ? '｜' + cardCtx.title : ''}}${{kindPart}}`);
        }}
        const envLines = buildAboutEnvReport().split('\\n').filter(ln => !ln.startsWith('Swipe-Review:') && !ln.startsWith('页面类型:'));
        envLines.forEach(ln => ctxLines.push(`- ${{ln}}`));
        return [
          '【请在此处补充你的 Bug 现象或功能建议（可直接附上报错截图或页面截图）】',
          '',
          '',
          '---',
          '请根据我上方填写的描述与附图，帮我向 Swipe-Review 仓库创建 GitHub Issue：',
          `1. 目标仓库：${{repoUrl}}`,
          '2. 自动判断标签：Bug 选 `bug`，功能建议/优化选 `enhancement`（功能建议标题建议以 `【功能建议】` 开头）。',
          '3. 整理结构化内容：',
          '   - 若是 Bug：写明问题描述、复现步骤、预期行为、实际现象与排查上下文；',
          '   - 若是功能建议：写明背景与动机、建议方案与预期效果。',
          '4. 核对脱敏：不要包含本地文件路径、个人私有笔记或试卷原文。',
          `5. 直接使用 GitHub 工具在 ${{repoUrl}} 创建 Issue，并把创建的 Issue 链接发给我。`,
          '',
          '【自动附带的上下文信息】',
          ...ctxLines,
        ].join('\\n');
      }};
      window.isSwipeAboutOpen = function() {{
        return Boolean(aboutModal && !aboutModal.hidden);
      }};
      window.openSwipeAbout = function(triggerEl) {{
        if (!aboutModal || !aboutBackdrop) return;
        closePalettePopovers(null);
        aboutLastTrigger = triggerEl || document.activeElement || null;
        aboutBackdrop.hidden = false;
        aboutModal.hidden = false;
        const closeBtn = aboutModal.querySelector('[data-about-close]');
        if (closeBtn && typeof closeBtn.focus === 'function') closeBtn.focus();
      }};
      window.closeSwipeAbout = function() {{
        if (!aboutModal || !aboutBackdrop || aboutModal.hidden) return;
        aboutModal.hidden = true;
        aboutBackdrop.hidden = true;
        if (aboutIssuePreview) aboutIssuePreview.hidden = true;
        const target = aboutLastTrigger;
        aboutLastTrigger = null;
        if (target && typeof target.focus === 'function') {{
          try {{ target.focus(); }} catch (_e) {{}}
        }}
      }};
      document.querySelectorAll('[data-about-open]').forEach(btn => {{
        if (btn.dataset && btn.dataset.aboutManaged === 'true') return;
        btn.addEventListener('click', ev => {{
          ev.stopPropagation();
          window.openSwipeAbout(btn);
        }});
      }});
      document.querySelectorAll('[data-about-close]').forEach(btn => {{
        btn.addEventListener('click', ev => {{
          ev.stopPropagation();
          window.closeSwipeAbout();
        }});
      }});
      if (aboutBackdrop) {{
        aboutBackdrop.addEventListener('click', () => window.closeSwipeAbout());
      }}
      if (aboutCopyEnvBtn) {{
        aboutCopyEnvBtn.addEventListener('click', ev => {{
          ev.stopPropagation();
          copyText(buildAboutEnvReport(), aboutCopyEnvBtn);
        }});
      }}
      if (aboutCopyIssueBtn) {{
        aboutCopyIssueBtn.addEventListener('click', ev => {{
          ev.stopPropagation();
          const prompt = window.buildSwipeIssuePrompt();
          if (aboutIssueTextarea) aboutIssueTextarea.value = prompt;
          if (aboutIssuePreview) {{
            aboutIssuePreview.hidden = false;
            if (typeof aboutIssuePreview.scrollIntoView === 'function') {{
              aboutIssuePreview.scrollIntoView({{ block: 'nearest' }});
            }}
          }}
          copyText(prompt, aboutCopyIssueBtn);
        }});
      }}
      if (aboutRecopyIssueBtn) {{
        aboutRecopyIssueBtn.addEventListener('click', ev => {{
          ev.stopPropagation();
          const text = aboutIssueTextarea ? aboutIssueTextarea.value : window.buildSwipeIssuePrompt();
          copyText(text, aboutRecopyIssueBtn);
        }});
      }}
      document.addEventListener('keydown', ev => {{
        if (ev.key === 'Escape' && !ev.defaultPrevented && window.isSwipeAboutOpen()) {{
          ev.preventDefault();
          window.closeSwipeAbout();
        }}
      }});
      document.addEventListener('click', ev => {{
        const chip = ev.target && ev.target.closest ? ev.target.closest('.cloze-chip') : null;
        if (!chip) return;
        const card = chip.closest('.swipe-card');
        if (card && card.classList.contains('is-inactive')) return;
        const next = chip.dataset.revealed === 'true' ? 'false' : 'true';
        chip.dataset.revealed = next;
        chip.dispatchEvent(new CustomEvent('clozechange', {{ bubbles: true }}));
      }});
      document.addEventListener('keydown', ev => {{
        if (ev.key !== 'Enter' && ev.key !== ' ') return;
        const chip = ev.target && ev.target.closest ? ev.target.closest('.cloze-chip') : null;
        if (!chip || document.activeElement !== chip) return;
        ev.preventDefault();
        chip.click();
      }});
      window.renderSwipeMath(document.body);
      refreshAllTypstPreviews();
    }});
    {page_script}
  </script>
</body>
</html>
"""


def main() -> None:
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
    args = parser.parse_args()

    if args.schema:
        print(json.dumps(SCHEMAS[args.schema], ensure_ascii=False, indent=2))
        return

    if not args.source or not args.output:
        parser.error("source and output are required unless --schema is used")

    data = json.loads(args.source.read_text(encoding="utf-8"))
    kind = args.kind or data.get("kind")
    if not kind:
        raise SystemExit("Document kind missing: supply --kind or top-level 'kind' field in JSON")

    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import lint_study  # noqa: E402

    if args.auto_fix:
        data, fixes = lint_study.fix_json_data(data)
        for fx in fixes:
            print(f"[auto-fix] {fx}", file=sys.stderr)

    json_issues = [] if args.no_lint else lint_study.lint_json_data(data, kind=kind)
    if kind == "day" and args.layout == "swipe":
        import render_swipe_day  # noqa: E402

        rendered = render_swipe_day.render_day_swipe_html(data)
        label = "day · swipe-review deck"
    else:
        rendered = build_html(kind, data)
        label = kind

    html_issues = [] if args.no_lint else lint_study.lint_html(rendered)
    all_issues = json_issues + html_issues
    if all_issues:
        print(lint_study.format_issues(all_issues, str(args.source)), file=sys.stderr)
        if any(i.severity == "error" for i in all_issues):
            raise SystemExit(1)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Rendered {args.output} ({label})")


if __name__ == "__main__":
    main()
