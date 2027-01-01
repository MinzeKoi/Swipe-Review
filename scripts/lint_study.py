#!/usr/bin/env python3
"""Deterministic static linter & auto-fixer for Swipe-Review JSON and HTML.

Checks (zero third-party dependencies required; optional Node/KaTeX dry-run):
- Kind-aware JSON schema, ID uniqueness, cross-reference & preferences validation
- Cloze/math cross-nesting (single-line and multiline $$...$$)
- Unbalanced or stray $ / $$ math delimiters (ignoring inline code and \\$)
- Lost LaTeX backslash escapes in JSON/JS strings (\\t, \\f, \\b, \\r, \\a, \\v, and \\n in math)
- Math syntax checks (balanced braces, \\begin/\\end, \\left/\\right, incomplete \\frac/\\dfrac/\\tfrac/\\cfrac,
  mixed valid/invalid clozes, lone trailing \\)
- Optional KaTeX dry-run ParseError check over stdin with timeout & explicit status reporting
- Widget inline <script> lost-escape check and optional `node --check` with timeout
- SVG <text> transform-aware bounds & safety margin check + hardcoded color warning
- Dialogue role, board_step cross-reference, and last-bubble cta checks
- quick_checks validation (single-select, multi-select `answers`, fill-in-the-blank `accept`)
- Rendered HTML checks: split cloze/math tags, leaked LaTeX commands, residual ** bold,
  paired leaked ==...== cloze markers, invalid #deck-context-data JSON
"""

from __future__ import annotations

import argparse
import copy
import difflib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _shared.math_cloze import (  # noqa: E402
    CLOZE_SPAN_RE,
    _has_balanced_braces,
    _preprocess_math_clozes,
)
from _shared.palettes import (  # noqa: E402
    DEFAULT_PREFERENCES,
    IDLE_REMIND_EXERCISE_MODES,
    IDLE_REMIND_MAX_SEC,
    IDLE_REMIND_MIN_SEC,
    PALETTE_IDS,
    SOUND_PRESET_OPTIONS,
)

_preprocess_math_clozes_for_check = _preprocess_math_clozes

SUBPROCESS_TIMEOUT_SEC = 15

KNOWN_DOC_KINDS = frozenset({"day", "knowledge", "plan", "errors", "summary-map"})
KNOWN_DIALOGUE_ROLES = frozenset({
    "teacher",
    "student",
    "tip",
    "warn",
    "hook",
    "aside",
    "summary",
    "check",
    "note",
    "tutor",
})
KNOWN_QC_KINDS = frozenset({"single", "multi", "fill", "choice", "boolean", "true_false"})

# Fields whose bare string values hold raw SVG / widget HTML markup rather than Markdown+LaTeX prose
RAW_MARKUP_KEYS = frozenset({
    "svg",
    "html",
    "diagram",
    "diagrams",
    "solution_diagram",
    "solution_diagrams",
    "widgets",
})
_SVG_ONLY_KEYS = frozenset({"svg", "diagram", "diagrams", "solution_diagram", "solution_diagrams"})
_SKIP_TEXT_KEYS = frozenset({
    "id",
    "doc_id",
    "kind",
    "date",
    "theme",
    "palette",
    "math_input_mode",
    "cloze_default",
    "role",
    "emoji",
    "type",
    "side",
})
_PREF_BOOL_STRINGS = frozenset({"on", "off", "true", "false", "1", "0", "yes", "no"})

# Hardcoded black/white colors that break light/dark theme adaptation in inline diagram SVGs
HARDCODED_SVG_COLORS = frozenset({
    "#fff",
    "#ffffff",
    "white",
    "#000",
    "#000000",
    "black",
    "rgb(255,255,255)",
    "rgb(0,0,0)",
})

# Single left-to-right scanner matching already-valid math/cloze wrappers BEFORE cross-nested ones
# so a valid `==$X$== 且 ==$Y$==` can never cross-match `$== 且 $==` across two formulas.
# Display cross-nesting allows newlines inside the body so multiline `==$$\n...\n==$$` is caught.
CROSS_TOKEN_RE = re.compile(
    r"(?P<valid_code>`[^`\n]+?`)"
    r"|(?P<valid_outer_disp>==\$\$[^$\n]+?\$\$==)"
    r"|(?P<valid_inner_disp>\$\$==[^$\n]+?==\$\$)"
    r"|(?P<valid_outer_inline>==\$(?!\$)[^$\n]+?\$(?!\$)==)"
    r"|(?P<valid_inner_inline>(?<!\$)\$(?!\$)==[^$\n]+?==\$(?!\$))"
    r"|(?P<cross_disp_open>==\$\$(?P<cd_open_body>(?:(?!==)[^$])+?)==\$\$)"
    r"|(?P<cross_disp_close>\$\$==(?P<cd_close_body>(?:(?!==)[^$])+?)\$\$==)"
    r"|(?P<cross_inline_open>==\$(?!\$)(?P<ci_open_body>(?:(?!==)[^$\n])+?)==\$(?!\$))"
    r"|(?P<cross_inline_close>(?<!\$)\$(?!\$)==(?P<ci_close_body>(?:(?!==)[^$\n])+?)\$(?!\$)==)"
)

# Inline code & math span regexes
INLINE_CODE_RE = re.compile(r"`[^`\n]+?`")
MATH_TOKEN_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)")

# Lost LaTeX backslash control characters (JSON/JS string escape pitfalls)
CONTROL_ESCAPE_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(
            r"\x09("
            r"extnormal|extcolor|extbf|extit|extrm|extsf|exttt|extstyle|ext"
            r"|woheadrightarrow|woheadleftarrow|riangleleft|riangleright|riangleq|riangle"
            r"|hickapprox|hicksim|herefore|imes|heta|anh|an|au|op|ilde|frac|binom|iny|o"
            r")(?![A-Za-z])"
        ),
        r"\\t\1",
        r"\t",
    ),
    (
        re.compile(r"\x0c(ootnotesize|ramebox|orall|rac|lat|rown|box)(?![A-Za-z])"),
        r"\\f\1",
        r"\f",
    ),
    (
        re.compile(
            r"\x08("
            r"oldsymbol|ackslash|igoplus|igotimes|igsqcup|igodot|iguplus|igskip|igcup|igcap|igvee|igwedge"
            r"|igg[lr]?|ig[lr]?|ig|egin|eta|ar|inom|ullet|ot|oxed|matrix|mod|m|f"
            r")(?![A-Za-z])"
        ),
        r"\\b\1",
        r"\b",
    ),
    (
        re.compile(
            r"\x0d("
            r"ightleftharpoons|ightharpoonup|ightharpoondown|ightarrowtail|ightarrow|ight"
            r"|enewcommand|angle|floor|ceil|brace|brack|vert|Vert|ho|ef|m"
            r")(?![A-Za-z])"
        ),
        r"\\r\1",
        r"\r",
    ),
    (
        re.compile(
            r"\x07("
            r"pprox|lpha|ngle|rrow|leph|symp|rcsin|rccos|rctan|ligned|lign|rray|rg|st|top"
            r")(?![A-Za-z])"
        ),
        r"\\a\1",
        r"\a",
    ),
    (
        re.compile(
            r"\x0b("
            r"arepsilon|artheta|arsigma|arphi|arrho|arkappa|arpi|phantom|space|skip|dots|ert|dash|ec"
            r")(?![A-Za-z])"
        ),
        r"\\v\1",
        r"\v",
    ),
]

# \n followed by known LaTeX command stems (only checked inside math delimiters, never in prose)
_NEWLINE_MATH_MULTI_STEMS = (
    r"otin|abla|eq|ot|mid|eg|earrow|warrow|subseteq|supseteq|leq|geq"
    r"|less|gtr|parallel|sim|cong|vdash|Vdash|shortmid|shortparallel"
    r"|atural|ewline|onumber|ormalsize|orm"
)
_NEWLINE_MATH_SINGLE_STEMS = r"e|u|i"
NEWLINE_MATH_CMD_RE = re.compile(
    rf"\n((?:{_NEWLINE_MATH_MULTI_STEMS})|(?:{_NEWLINE_MATH_SINGLE_STEMS}))(?![A-Za-z])"
)
_NEWLINE_MATH_SINGLE_SET = frozenset({"e", "u", "i"})

# Raw LaTeX commands that should never leak into visible non-math HTML text
LEAKED_LATEX_CMD_RE = re.compile(
    r"\\(?:vec|frac|dfrac|tfrac|cfrac|text|textbf|textit|mathrm|mathcal|mathbb|operatorname|"
    r"neq|leq|geq|approx|equiv|sim|propto|cdot|times|div|pm|mp|iff|implies|to|rightarrow|leftarrow|"
    r"Rightarrow|Leftarrow|Leftrightarrow|lim|int|iint|iiint|oint|sum|prod|sqrt|partial|nabla|"
    r"infty|alpha|beta|gamma|delta|epsilon|varepsilon|theta|vartheta|lambda|mu|nu|xi|pi|rho|sigma|"
    r"tau|phi|varphi|omega|Delta|Sigma|Phi|Omega|begin|end|left|right|hat|bar|tilde|overline|"
    r"underline|boldsymbol|mathbf|bm|sin|cos|tan|tanh|cot|sec|csc|ln|log|exp|swipeCloze|htmlClass)"
    r"(?![A-Za-z])"
)

# Standalone leaked $ next to math/punctuation indicators (excludes prices like $100)
BARE_MATH_DOLLAR_RE = re.compile(r"\$\s*(?:\\|[A-Za-z_^{}]|\d+\s*[=+\-*/^<>])|(?:[=+\-*/^<>}\])])\s*\$")

# Markdown bold leak in visible HTML text
LEAKED_BOLD_RE = re.compile(r"\*\*")

# Paired residual cloze marker in visible HTML text (lone `==` like `a == b` is ignored)
LEAKED_CLOZE_RE = CLOZE_SPAN_RE

# SVG viewBox, attribute, transform & <text> extraction
SVG_TAG_RE = re.compile(r"<svg\b([^>]*)>([\s\S]*?)</svg>", re.IGNORECASE)
ATTR_RE = re.compile(r"""\b([A-Za-z_:][A-Za-z0-9_.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SVG_TEXT_TAG_RE = re.compile(r"<text\b([^>]*)>([\s\S]*?)</text>", re.IGNORECASE)
SVG_TRANSFORM_FN_RE = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")
SVG_STYLE_PROP_RE = re.compile(r"(?:^|;)\s*([A-Za-z-]+)\s*:\s*([^;]+)")

# Script tag inside widget HTML
SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)

# LaTeX environment, \left/\right, and \frac family checks
BEGIN_END_RE = re.compile(r"\\(begin|end)\s*\{([^}]+)\}")
LEFT_RIGHT_RE = re.compile(r"(?<!\\)((?:\\\\)*)(\\(?:left|right))(?![A-Za-z])")
FRAC_CMD_RE = re.compile(r"(?<!\\)((?:\\\\)*)\\([dtc]?frac)(?![A-Za-z])")
_FRAC_INVALID_MACRO_ARGS = frozenset({"right", "end", "cr", "hline", "quad", "qquad", "big", "Big", "bigg", "Bigg"})

_KATEX_CHECK_CACHE: dict[str, str | None] = {}
_LAST_KATEX_STATUS: str = "not-run"
_LAST_KATEX_DETAIL: str = ""


def get_last_katex_status() -> str:
    """Return the most recent KaTeX dry-run status string."""
    return _LAST_KATEX_STATUS


def get_last_katex_detail() -> str:
    """Return optional detail for the most recent KaTeX dry-run status."""
    return _LAST_KATEX_DETAIL


def _set_katex_status(status: str, detail: str = "", status_out: dict[str, Any] | None = None) -> None:
    global _LAST_KATEX_STATUS, _LAST_KATEX_DETAIL
    _LAST_KATEX_STATUS = status
    _LAST_KATEX_DETAIL = detail
    if status_out is not None:
        status_out["status"] = status
        status_out["detail"] = detail


@dataclass
class LintIssue:
    severity: str  # "error" | "warning"
    rule: str
    location: str
    message: str
    snippet: str = ""
    fixable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _clip(text: str, limit: int = 96) -> str:
    cleaned = (
        text.replace("\x08", "\\b")
        .replace("\x09", "\\t")
        .replace("\x0c", "\\f")
        .replace("\x0d", "\\r")
        .replace("\x07", "\\a")
        .replace("\x0b", "\\v")
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"


def _mask_inline_code(text: str) -> str:
    return INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), text)


def _mask_escaped_dollars(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\\" and i + 1 < n and text[i + 1] == "$":
            out.append("  ")
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _is_escaped_at(text: str, idx: int) -> bool:
    bs = 0
    j = idx - 1
    while j >= 0 and text[j] == "\\":
        bs += 1
        j -= 1
    return (bs % 2) == 1


def _strip_code_and_escaped_dollars(text: str) -> str:
    return _mask_escaped_dollars(_mask_inline_code(text))


def _is_safe_newline_math_hit(body: str, match: re.Match[str], *, display: bool) -> bool:
    """Return True if a newline+stem inside a math body is a lost LaTeX \\n escape."""
    stem = match.group(1)
    if not display:
        return True
    if stem not in _NEWLINE_MATH_SINGLE_SET:
        return True
    pos = match.start()
    before = body[:pos]
    # In formatted multiline display math `$$\ne^x\n$$` or `... \\\nu = 1\n$$`,
    # a single-letter variable at line start is legitimate prose/math formatting.
    if not before.strip():
        return not body.endswith("\n")
    before_r = before.rstrip(" \t")
    if before_r.endswith("\\\\") or before_r.endswith("\n"):
        return False
    if re.search(r"\\begin\s*\{[^}]+\}\s*$", before_r):
        return False
    return True


def _find_newline_math_escapes(text: str) -> list[tuple[int, int, str]]:
    """Locate (start, end, stem) of lost \\n+LaTeX-command escapes inside math spans only."""
    if "\n" not in text or "$" not in text:
        return []
    masked = _strip_code_and_escaped_dollars(text)
    hits: list[tuple[int, int, str]] = []
    n = len(masked)
    i = 0
    while i < n:
        if masked[i] != "$":
            i += 1
            continue
        if masked[i: i + 2] == "$$":
            end = masked.find("$$", i + 2)
            if end < 0:
                break
            body_start = i + 2
            body = text[body_start:end]
            for m in NEWLINE_MATH_CMD_RE.finditer(body):
                if _is_safe_newline_math_hit(body, m, display=True):
                    hits.append((body_start + m.start(), body_start + m.end(), m.group(1)))
            i = end + 2
            continue
        # Single $ inline math: allow bridging across \n ONLY when \n is immediately followed by a known stem
        j = i + 1
        span_hits: list[tuple[int, int, str]] = []
        closed = False
        while j < n:
            ch = masked[j]
            if ch == "$":
                if masked[j: j + 2] == "$$":
                    break
                closed = True
                j += 1
                break
            if ch == "\n":
                m = NEWLINE_MATH_CMD_RE.match(text, j)
                if m:
                    span_hits.append((m.start(), m.end(), m.group(1)))
                    j = m.end()
                    continue
                break
            j += 1
        if closed and span_hits:
            hits.extend(span_hits)
            i = j
        else:
            i += 1
    return hits


def _check_control_escapes(text: str, location: str, issues: list[LintIssue], *, rule: str = "escaped-latex-control-char") -> None:
    for pattern, _repl, label in CONTROL_ESCAPE_RULES:
        for m in pattern.finditer(text):
            cmd = label + m.group(1)
            issues.append(
                LintIssue(
                    severity="error",
                    rule=rule,
                    location=location,
                    message=f"检测到疑似丢失反斜杠转义的 LaTeX 控制字符（{cmd!r} 被误解析为控制字符，请使用双反斜杠）",
                    snippet=_clip(text[max(0, m.start() - 12): m.end() + 20]),
                    fixable=True,
                )
            )


def _check_newline_math_escapes(text: str, location: str, issues: list[LintIssue], *, rule: str = "escaped-latex-control-char") -> None:
    for s, e, stem in _find_newline_math_escapes(text):
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message=f"公式内检测到疑似丢失反斜杠的换行转义（\\n{stem}）",
                snippet=_clip(text[max(0, s - 10): e + 14]),
                fixable=True,
            )
        )


def _fix_control_escapes(text: str, *, include_math_newlines: bool = True) -> tuple[str, int]:
    count = 0
    out = text
    for pattern, repl, _label in CONTROL_ESCAPE_RULES:
        out, n = pattern.subn(repl, out)
        count += n
    if include_math_newlines:
        nl_hits = _find_newline_math_escapes(out)
        if nl_hits:
            parts: list[str] = []
            cursor = 0
            for s, e, stem in nl_hits:
                parts.append(out[cursor:s])
                parts.append(f"\\n{stem}")
                cursor = e
            parts.append(out[cursor:])
            out = "".join(parts)
            count += len(nl_hits)
    return out, count


def _fix_cross_nesting(text: str) -> tuple[str, int]:
    """Deterministically repair cross-nested cloze & math delimiters in a single pass."""
    count = 0

    def _replace(m: re.Match[str]) -> str:
        nonlocal count
        kind = m.lastgroup or ""
        if kind.startswith("valid_"):
            return m.group(0)
        if kind == "cross_disp_open":
            body = m.group("cd_open_body").strip()
            if "\n" in body:
                return m.group(0)
            count += 1
            return f"$$=={body}==$$"
        if kind == "cross_disp_close":
            body = m.group("cd_close_body").strip()
            if "\n" in body:
                return m.group(0)
            count += 1
            return f"$$=={body}==$$"
        if kind == "cross_inline_open":
            count += 1
            return f"==${m.group('ci_open_body')}$=="
        if kind == "cross_inline_close":
            count += 1
            return f"==${m.group('ci_close_body')}$=="
        return m.group(0)

    return CROSS_TOKEN_RE.sub(_replace, text), count


def _find_unbalanced_delimiters(text: str) -> list[str]:
    """Return descriptions of unbalanced $$ or $ math delimiters."""
    masked = _strip_code_and_escaped_dollars(text)
    problems: list[str] = []
    i = 0
    n = len(masked)
    open_delim: str | None = None
    open_pos = -1

    while i < n:
        if masked[i] == "$":
            if masked[i: i + 2] == "$$":
                if open_delim is None:
                    open_delim = "$$"
                    open_pos = i
                elif open_delim == "$$":
                    open_delim = None
                    open_pos = -1
                else:
                    problems.append(f"位置 {open_pos} 处的 `$` 与位置 {i} 处的 `$$` 交叉/未闭合")
                    open_delim = None
                    open_pos = -1
                i += 2
                continue
            # Single $
            if open_delim is None:
                open_delim = "$"
                open_pos = i
            elif open_delim == "$":
                open_delim = None
                open_pos = -1
            else:
                problems.append(f"位置 {open_pos} 处的 `$$` 块内出现孤立的 `$`（位置 {i}）")
            i += 1
            continue
        if masked[i] == "\n" and open_delim == "$":
            problems.append(f"位置 {open_pos} 处的行内 `$` 在换行前未闭合")
            open_delim = None
            open_pos = -1
        i += 1

    if open_delim is not None:
        problems.append(f"位置 {open_pos} 处的 `{open_delim}` 未成对闭合")
    return problems


def _check_cross_nesting(text: str, location: str, issues: list[LintIssue]) -> None:
    desc_map = {
        "cross_disp_open": "块级公式与挖空交叉嵌套（==$$...==$$），应写为 $$==...==$$",
        "cross_disp_close": "块级公式与挖空交叉嵌套（$$==...$$==），应写为 $$==...==$$",
        "cross_inline_open": "行内公式与挖空交叉嵌套（==$...==$），应写为 ==$...$== 或 $==...==$",
        "cross_inline_close": "行内公式与挖空交叉嵌套（$==...$==），应写为 ==$...$== 或 $==...==$",
    }
    matched_spans: list[tuple[int, int]] = []
    for m in CROSS_TOKEN_RE.finditer(text):
        kind = m.lastgroup or ""
        if kind in desc_map:
            matched_spans.append(m.span())
            body = ""
            if kind == "cross_disp_open":
                body = m.group("cd_open_body").strip()
            elif kind == "cross_disp_close":
                body = m.group("cd_close_body").strip()
            is_fixable = "\n" not in body
            issues.append(
                LintIssue(
                    severity="error",
                    rule="cloze-math-cross-nesting",
                    location=location,
                    message=desc_map[kind],
                    snippet=_clip(m.group(0)),
                    fixable=is_fixable,
                )
            )
        elif kind.startswith("valid_"):
            matched_spans.append(m.span())

    masked = _strip_code_and_escaped_dollars(text)
    valid_cloze_spans: list[tuple[int, int]] = []

    # Generic fallback 1: detect any single-line ==...== span containing an odd number of unescaped $ or $$
    for m in CLOZE_SPAN_RE.finditer(masked):
        s, e = m.span()
        if any(s < me and e > ms for ms, me in matched_spans):
            continue
        inner = m.group(0)[2:-2]
        dollar_tokens = re.findall(r"\$\$|\$", inner)
        singles = sum(1 for tok in dollar_tokens if tok == "$")
        doubles = sum(1 for tok in dollar_tokens if tok == "$$")
        if singles % 2 == 1 or doubles % 2 == 1:
            matched_spans.append((s, e))
            issues.append(
                LintIssue(
                    severity="error",
                    rule="cloze-math-cross-nesting",
                    location=location,
                    message="挖空标记 `==...==` 内部包含未成对的 `$` / `$$`，会撕裂数学公式定界符",
                    snippet=_clip(text[s:e]),
                    fixable=False,
                )
            )
        else:
            valid_cloze_spans.append((s, e))

    # Generic fallback 2: catch multiline ==...== spanning across a $$ block boundary
    if "\n" in masked and "$$" in masked and "==" in masked:
        scrubbed = list(masked)
        for ms, me in matched_spans + valid_cloze_spans:
            for idx in range(ms, me):
                if scrubbed[idx] != "\n":
                    scrubbed[idx] = " "
        scrubbed_str = "".join(scrubbed)
        for m in re.finditer(r"==(?:(?!==)[\s\S])+?==", scrubbed_str):
            s, e = m.span()
            inner = m.group(0)[2:-2]
            if "\n" not in inner or "$$" not in inner:
                continue
            dollar_tokens = re.findall(r"\$\$|\$", inner)
            singles = sum(1 for tok in dollar_tokens if tok == "$")
            doubles = sum(1 for tok in dollar_tokens if tok == "$$")
            if singles % 2 == 1 or doubles % 2 == 1:
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="cloze-math-cross-nesting",
                        location=location,
                        message="跨行挖空标记 `==...==` 与块级公式 `$$` 交叉嵌套，会撕裂数学公式定界符",
                        snippet=_clip(text[s:e]),
                        fixable=False,
                    )
                )


def _strip_swipe_cloze_calls(expr: str) -> str:
    """Replace balanced `\\swipeCloze{...}` calls with placeholders so remaining `==...==` leaks surface."""
    needle = "\\swipeCloze{"
    if needle not in expr:
        return expr
    out: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        if expr.startswith(needle, i):
            j = i + len(needle)
            depth = 1
            while j < n and depth > 0:
                ch = expr[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                j += 1
            if depth == 0:
                out.append("X")
                i = j
                continue
        out.append(expr[i])
        i += 1
    return "".join(out)


def _consume_tex_arg(expr: str, pos: int) -> tuple[int, bool]:
    """Consume one TeX macro argument starting at `pos`. Returns (next_pos, ok)."""
    n = len(expr)
    while pos < n and expr[pos].isspace():
        pos += 1
    if pos >= n:
        return pos, False
    ch = expr[pos]
    if ch == "{":
        depth = 1
        j = pos + 1
        while j < n and depth > 0:
            c = expr[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            j += 1
        return j, depth == 0
    if ch == "\\":
        if pos + 1 >= n:
            return pos + 1, False
        if expr[pos + 1] == "\\":
            return pos, False
        m = re.match(r"\\([A-Za-z]+)", expr[pos:])
        if m:
            if m.group(1) in _FRAC_INVALID_MACRO_ARGS:
                return pos, False
            return pos + m.end(), True
        # Escaped single symbol like \% or \{
        return pos + 2, True
    if ch.isalnum():
        return pos + 1, True
    return pos, False


def _has_broken_frac(expr: str) -> bool:
    """Return True if any \\frac / \\dfrac / \\tfrac / \\cfrac lacks a valid 1st or 2nd argument."""
    for m in FRAC_CMD_RE.finditer(expr):
        pos1, ok1 = _consume_tex_arg(expr, m.end())
        if not ok1:
            return True
        _pos2, ok2 = _consume_tex_arg(expr, pos1)
        if not ok2:
            return True
    return False


def _check_math_body(
    expr: str,
    display: bool,
    location: str,
    issues: list[LintIssue],
    *,
    rule: str = "math-syntax-error",
    check_newlines: bool = True,
) -> None:
    stripped = expr.strip()
    if not stripped:
        return

    # Lost \n before LaTeX commands inside math (e.g. \neq -> "\n" + "eq")
    if check_newlines:
        for m in NEWLINE_MATH_CMD_RE.finditer(expr):
            if _is_safe_newline_math_hit(expr, m, display=display):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="escaped-latex-control-char",
                        location=location,
                        message=f"公式内检测到疑似丢失反斜杠的换行转义（\\n{m.group(1)}）",
                        snippet=_clip(expr[max(0, m.start() - 10): m.end() + 14]),
                        fixable=True,
                    )
                )

    # Balanced braces
    if not _has_balanced_braces(expr):
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message="数学公式花括号 `{}` 不匹配或末尾残留孤立反斜杠 `\\`",
                snippet=_clip(expr),
            )
        )

    # Check unresolved broken cloze ==...== inside math (including mixed valid + invalid clozes)
    without_valid_clozes = _strip_swipe_cloze_calls(expr)
    if CLOZE_SPAN_RE.search(without_valid_clozes):
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message="数学公式内存在未正确解析的 `==...==` 挖空标记（检查挖空内花括号是否闭合）",
                snippet=_clip(expr),
            )
        )

    # Balanced \begin{env}...\end{env}
    env_stack: list[str] = []
    for m in BEGIN_END_RE.finditer(expr):
        kind, env = m.group(1), m.group(2).strip()
        if kind == "begin":
            env_stack.append(env)
        else:
            if not env_stack or env_stack[-1] != env:
                issues.append(
                    LintIssue(
                        severity="error",
                        rule=rule,
                        location=location,
                        message=f"LaTeX 环境不匹配：遇到 `\\end{{{env}}}`（当前栈：{env_stack[-1] if env_stack else '空'}）",
                        snippet=_clip(expr),
                    )
                )
            else:
                env_stack.pop()
    if env_stack:
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message=f"LaTeX 环境未闭合：`\\begin{{{env_stack[-1]}}}` 缺少对应的 `\\end{{{env_stack[-1]}}}`",
                snippet=_clip(expr),
            )
        )

    # Balanced \left / \right
    lr_depth = 0
    for m in LEFT_RIGHT_RE.finditer(expr):
        if m.group(2) == "\\left":
            lr_depth += 1
        else:
            lr_depth -= 1
            if lr_depth < 0:
                issues.append(
                    LintIssue(
                        severity="error",
                        rule=rule,
                        location=location,
                        message="数学公式存在多余的 `\\right`（缺少配对的 `\\left`）",
                        snippet=_clip(expr),
                    )
                )
                lr_depth = 0
    if lr_depth > 0:
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message="数学公式存在未闭合的 `\\left`（缺少配对的 `\\right`）",
                snippet=_clip(expr),
            )
        )

    # Broken \frac / \dfrac / \tfrac / \cfrac with missing 1st or 2nd argument
    if _has_broken_frac(expr):
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message="检测到参数不完整的 `\\frac`（需要两个参数 `{分子}{分母}`）",
                snippet=_clip(expr),
            )
        )

    # Trailing lone backslash (ignore \\ linebreaks)
    if re.search(r"(?<!\\)\\$", stripped):
        issues.append(
            LintIssue(
                severity="error",
                rule=rule,
                location=location,
                message="数学公式末尾存在孤立的反斜杠 `\\`",
                snippet=_clip(expr),
            )
        )


def _resolve_katex_module(katex_path: str | None = None) -> str | None:
    if katex_path:
        p = Path(katex_path)
        return str(p) if p.exists() else None
    cache_key = "auto"
    if cache_key in _KATEX_CHECK_CACHE:
        return _KATEX_CHECK_CACHE[cache_key]
    node = shutil.which("node")
    if not node:
        _KATEX_CHECK_CACHE[cache_key] = None
        return None
    try:
        proc = subprocess.run(
            [node, "-e", "try { console.log(require.resolve('katex')); } catch (_e) {}"],
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    resolved = proc.stdout.strip() if proc.returncode == 0 else ""
    _KATEX_CHECK_CACHE[cache_key] = resolved or None
    return _KATEX_CHECK_CACHE[cache_key]


def _run_katex_dry_run(
    formulas: list[tuple[str, bool, str]],
    issues: list[LintIssue],
    *,
    rule: str,
    katex_path: str | None = None,
    status_out: dict[str, Any] | None = None,
) -> str:
    """Dry-run KaTeX parse via stdin if Node + katex package is available locally."""
    if not formulas:
        _set_katex_status("skipped:no-formulas", "无待测公式", status_out)
        return "skipped:no-formulas"
    node = shutil.which("node")
    if not node:
        _set_katex_status("skipped:no-node", "未检测到 node 命令", status_out)
        return "skipped:no-node"
    katex_mod = _resolve_katex_module(katex_path)
    if not katex_mod:
        detail = f"指定路径不存在: {katex_path}" if katex_path else "未检测到本地 katex 模块"
        _set_katex_status("skipped:no-katex", detail, status_out)
        return "skipped:no-katex"

    payload = json.dumps(
        [{"expr": e, "display": d, "loc": loc} for e, d, loc in formulas],
        ensure_ascii=False,
    )
    js_code = """
const fs = require('fs');
const katex = require(process.argv[2]);
const items = JSON.parse(fs.readFileSync(0, 'utf8'));
const errors = [];
for (const item of items) {
  try {
    katex.renderToString(item.expr, {
      displayMode: item.display,
      throwOnError: true,
      strict: 'ignore',
      trust: ctx => Boolean(
        ctx &&
        ctx.command === '\\\\htmlClass' &&
        (ctx.class === 'cloze-chip cloze-math' || ctx.class === 'cloze-inner')
      ),
      macros: {
        '\\\\swipeCloze': '\\\\htmlClass{cloze-chip cloze-math}{\\\\htmlClass{cloze-inner}{#1}}'
      }
    });
  } catch (err) {
    errors.push({ loc: item.loc, expr: item.expr, msg: String((err && err.message) || err) });
  }
}
console.log(JSON.stringify(errors));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(js_code)
        script_path = tf.name
    try:
        proc = subprocess.run(
            [node, script_path, katex_mod],
            input=payload,
            capture_output=True,
            text=True,
            timeout=SUBPROCESS_TIMEOUT_SEC,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            err_msg = (proc.stderr or proc.stdout).strip()[:200] or f"exit code {proc.returncode}"
            _set_katex_status("error", err_msg, status_out)
            return "error"
        parsed_errs = json.loads(proc.stdout)
        for err in parsed_errs:
            issues.append(
                LintIssue(
                    severity="error",
                    rule=rule,
                    location=str(err.get("loc", "")),
                    message=f"KaTeX 解析失败：{err.get('msg', '')}",
                    snippet=_clip(str(err.get("expr", ""))),
                )
            )
        _set_katex_status("ok", f"已校验 {len(formulas)} 个公式，失败 {len(parsed_errs)} 个", status_out)
        return "ok"
    except subprocess.TimeoutExpired:
        _set_katex_status("timeout", f"KaTeX 校验超时（>{SUBPROCESS_TIMEOUT_SEC}s）", status_out)
        return "timeout"
    except Exception as exc:
        _set_katex_status("error", str(exc)[:200], status_out)
        return "error"
    finally:
        try:
            os.unlink(script_path)
        except OSError:
            pass


# ── SVG 2D transform & bounds analysis ───────────────────────────────────────

_IDENTITY_MAT: tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _mat_mul(
    m1: tuple[float, float, float, float, float, float],
    m2: tuple[float, float, float, float, float, float],
) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _apply_mat(m: tuple[float, float, float, float, float, float], x: float, y: float) -> tuple[float, float]:
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def _parse_svg_transform(raw: str | None) -> tuple[float, float, float, float, float, float]:
    if not raw or not raw.strip():
        return _IDENTITY_MAT
    mat = _IDENTITY_MAT
    for m in SVG_TRANSFORM_FN_RE.finditer(raw):
        fn = m.group(1).lower()
        nums_str = [tok for tok in re.split(r"[\s,]+", m.group(2).strip()) if tok]
        try:
            nums = [float(tok) for tok in nums_str]
        except ValueError:
            continue
        if fn == "translate" and nums:
            tx = nums[0]
            ty = nums[1] if len(nums) >= 2 else 0.0
            mat = _mat_mul(mat, (1.0, 0.0, 0.0, 1.0, tx, ty))
        elif fn == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else sx
            mat = _mat_mul(mat, (sx, 0.0, 0.0, sy, 0.0, 0.0))
        elif fn == "matrix" and len(nums) == 6:
            mat = _mat_mul(mat, (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5]))
        elif fn == "rotate" and nums:
            rad = math.radians(nums[0])
            cos_a, sin_a = math.cos(rad), math.sin(rad)
            rot = (cos_a, sin_a, -sin_a, cos_a, 0.0, 0.0)
            if len(nums) >= 3:
                cx, cy = nums[1], nums[2]
                mat = _mat_mul(mat, (1.0, 0.0, 0.0, 1.0, cx, cy))
                mat = _mat_mul(mat, rot)
                mat = _mat_mul(mat, (1.0, 0.0, 0.0, 1.0, -cx, -cy))
            else:
                mat = _mat_mul(mat, rot)
        elif fn == "skewx" and nums:
            mat = _mat_mul(mat, (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0))
        elif fn == "skewy" and nums:
            mat = _mat_mul(mat, (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0))
    return mat


def _is_cjk_or_fullwidth(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x2E80 <= cp <= 0x303F
        or 0x3040 <= cp <= 0x33FF
        or 0x3400 <= cp <= 0x9FFF
        or 0xAC00 <= cp <= 0xD7AF
        or 0xF900 <= cp <= 0xFAFF
        or 0xFE30 <= cp <= 0xFE6F
        or 0xFF00 <= cp <= 0xFFEF
    )


def _estimate_svg_text_width(text: str, font_size: float) -> float:
    return sum(font_size * (1.0 if _is_cjk_or_fullwidth(ch) else 0.58) for ch in text)


def _parse_style_map(style_str: str | None) -> dict[str, str]:
    if not style_str:
        return {}
    out: dict[str, str] = {}
    for m in SVG_STYLE_PROP_RE.finditer(style_str):
        out[m.group(1).strip().lower()] = m.group(2).strip()
    return out


def _parse_font_size(raw: str | None, fallback: float) -> float:
    if not raw:
        return fallback
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)", raw)
    if not m:
        return fallback
    try:
        val = float(m.group(1))
        return val if val > 0 else fallback
    except ValueError:
        return fallback


def _parse_svg_number(raw: str | None) -> float | None:
    if raw is None:
        return None
    parts = [p for p in re.split(r"[\s,]+", raw.strip()) if p]
    if not parts:
        return None
    try:
        return float(parts[0])
    except ValueError:
        return None


def _normalize_svg_color(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"\s*!important\s*$", "", raw.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", "", cleaned).lower()
    return cleaned


def _collect_hardcoded_colors_from_attrs(attrs_lc: dict[str, str], found: list[str]) -> None:
    style_map = _parse_style_map(attrs_lc.get("style"))
    for prop in ("fill", "stroke"):
        for raw_val in (attrs_lc.get(prop), style_map.get(prop)):
            norm = _normalize_svg_color(raw_val)
            if not norm or norm in ("none", "transparent", "currentcolor") or norm.startswith(("var(", "url(")):
                continue
            if norm in HARDCODED_SVG_COLORS:
                label = f"{prop}={raw_val.strip()}"
                if label not in found:
                    found.append(label)


def _emit_svg_text_bounds_issue(
    *,
    txt_content: str,
    snippet_fallback: str,
    tx: float,
    ty: float,
    font_size: float,
    text_anchor: str,
    dominant_baseline: str,
    mat: tuple[float, float, float, float, float, float],
    vb_x: float,
    vb_y: float,
    vb_w: float,
    vb_h: float,
    location: str,
    issues: list[LintIssue],
    overflow_severity: str,
) -> None:
    max_x, max_y = vb_x + vb_w, vb_y + vb_h
    atx, aty = _apply_mat(mat, tx, ty)

    if not txt_content:
        if atx < vb_x or atx > max_x or aty < vb_y or aty > max_y:
            issues.append(
                LintIssue(
                    severity=overflow_severity,
                    rule="svg-text-overflow",
                    location=location,
                    message=f"SVG 文本坐标 ({atx:g}, {aty:g}) 超出 viewBox ({vb_x:g} {vb_y:g} {vb_w:g} {vb_h:g})，可能被裁剪或溢出边框",
                    snippet=_clip(snippet_fallback),
                )
            )
        return

    width = _estimate_svg_text_width(txt_content, font_size)
    if text_anchor == "middle":
        lx0, lx1 = tx - width / 2.0, tx + width / 2.0
    elif text_anchor == "end":
        lx0, lx1 = tx - width, tx
    else:
        lx0, lx1 = tx, tx + width

    if dominant_baseline in ("hanging", "text-before-edge"):
        ly0, ly1 = ty, ty + font_size
    elif dominant_baseline in ("middle", "central"):
        ly0, ly1 = ty - font_size * 0.5, ty + font_size * 0.5
    else:
        ly0, ly1 = ty - font_size * 0.85, ty + font_size * 0.2

    corners = [
        _apply_mat(mat, lx0, ly0),
        _apply_mat(mat, lx1, ly0),
        _apply_mat(mat, lx0, ly1),
        _apply_mat(mat, lx1, ly1),
    ]
    bx0 = min(p[0] for p in corners)
    bx1 = max(p[0] for p in corners)
    by0 = min(p[1] for p in corners)
    by1 = max(p[1] for p in corners)

    # Zero outward tolerance: any actual clipping outside viewBox is an overflow error
    if bx0 < vb_x or bx1 > max_x or by0 < vb_y or by1 > max_y:
        issues.append(
            LintIssue(
                severity=overflow_severity,
                rule="svg-text-overflow",
                location=location,
                message=(
                    f"SVG 文本范围 x=[{bx0:.1f}, {bx1:.1f}] y=[{by0:.1f}, {by1:.1f}] "
                    f"超出 viewBox ({vb_x:g} {vb_y:g} {vb_w:g} {vb_h:g})，可能被裁剪或溢出边框"
                ),
                snippet=_clip(txt_content or snippet_fallback),
            )
        )
        return

    # Safety margin warning for diagram-sized SVGs when text hugs the viewBox border (< 8px)
    if vb_w >= 64.0 and vb_h >= 64.0:
        margin_l = bx0 - vb_x
        margin_r = max_x - bx1
        margin_t = by0 - vb_y
        margin_b_box = max_y - by1
        margin_b_base = max_y - aty
        is_alphabetic = dominant_baseline not in ("hanging", "text-before-edge", "middle", "central")
        tight_bottom = (margin_b_base < 8.0 or margin_b_box < 5.0) if is_alphabetic else (margin_b_box < 8.0)
        if margin_l < 8.0 or margin_r < 8.0 or margin_t < 8.0 or tight_bottom:
            min_edge = min(margin_l, margin_r, margin_t, margin_b_base if is_alphabetic else margin_b_box)
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="svg-text-margin",
                    location=location,
                    message=(
                        f"SVG 文本距 viewBox 边缘仅 {min_edge:.1f}px（建议保留至少 8–16px 安全边距，"
                        f"viewBox={vb_x:g} {vb_y:g} {vb_w:g} {vb_h:g}）"
                    ),
                    snippet=_clip(txt_content or snippet_fallback),
                )
            )


def _resolve_svg_text_state(
    attrs: dict[str, str],
    mat: tuple[float, float, float, float, float, float],
    inh_fs: float,
    inh_anchor: str,
    inh_baseline: str,
) -> tuple[tuple[float, float, float, float, float, float], float, str, str]:
    style_map = _parse_style_map(attrs.get("style"))
    cur_mat = _mat_mul(mat, _parse_svg_transform(attrs.get("transform")))
    cur_fs = _parse_font_size(style_map.get("font-size") or attrs.get("font-size"), inh_fs)
    cur_anchor = (style_map.get("text-anchor") or attrs.get("text-anchor") or inh_anchor).strip().lower()
    cur_base = (style_map.get("dominant-baseline") or attrs.get("dominant-baseline") or inh_baseline).strip().lower()
    return cur_mat, cur_fs, cur_anchor, cur_base


def _check_svg_text_bounds(
    svg_html: str,
    location: str,
    issues: list[LintIssue],
    *,
    overflow_severity: str = "error",
) -> None:
    if "<svg" not in svg_html.lower():
        return
    for svg_match in SVG_TAG_RE.finditer(svg_html):
        svg_raw = svg_match.group(0)
        attrs_raw, body = svg_match.group(1), svg_match.group(2)
        attrs = {
            m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
            for m in ATTR_RE.finditer(attrs_raw)
        }
        vb_raw = attrs.get("viewbox", "").strip()
        vb_tuple: tuple[float, float, float, float] | None = None
        if vb_raw:
            parts = re.split(r"[\s,]+", vb_raw)
            if len(parts) == 4:
                try:
                    vx, vy, vw, vh = (float(p) for p in parts)
                    if vw > 0 and vh > 0:
                        vb_tuple = (vx, vy, vw, vh)
                except ValueError:
                    vb_tuple = None

        hardcoded_colors: list[str] = []
        try:
            root = ET.fromstring(svg_raw)
        except ET.ParseError:
            root = None

        if root is not None:
            def _walk_svg(
                el: ET.Element,
                mat: tuple[float, float, float, float, float, float],
                inh_fs: float,
                inh_anchor: str,
                inh_baseline: str,
            ) -> None:
                if not isinstance(el.tag, str):
                    return
                tag = el.tag.rsplit("}", 1)[-1].lower()
                el_attrs = {k.rsplit("}", 1)[-1].lower(): v for k, v in el.attrib.items()}
                _collect_hardcoded_colors_from_attrs(el_attrs, hardcoded_colors)

                cur_mat, cur_fs, cur_anchor, cur_base = _resolve_svg_text_state(
                    el_attrs, mat, inh_fs, inh_anchor, inh_baseline
                )

                if tag == "text" and vb_tuple is not None:
                    vx, vy, vw, vh = vb_tuple
                    tx = _parse_svg_number(el_attrs.get("x"))
                    ty = _parse_svg_number(el_attrs.get("y"))
                    tspans = [c for c in list(el) if isinstance(c.tag, str) and c.tag.rsplit("}", 1)[-1].lower() == "tspan"]
                    # Handle multi-line <tspan> children cleanly by choosing widest line / per-positioned tspan
                    if tspans and any("dy" in {k.lower() for k in sp.attrib} or "y" in {k.lower() for k in sp.attrib} for sp in tspans):
                        cur_x = tx if tx is not None else 0.0
                        cur_y = ty if ty is not None else 0.0
                        if (el.text or "").strip():
                            _emit_svg_text_bounds_issue(
                                txt_content=(el.text or "").strip(),
                                snippet_fallback=(el.text or "").strip(),
                                tx=cur_x,
                                ty=cur_y,
                                font_size=cur_fs,
                                text_anchor=cur_anchor,
                                dominant_baseline=cur_base,
                                mat=cur_mat,
                                vb_x=vx,
                                vb_y=vy,
                                vb_w=vw,
                                vb_h=vh,
                                location=location,
                                issues=issues,
                                overflow_severity=overflow_severity,
                            )
                        for sp in tspans:
                            sp_attrs = {k.rsplit("}", 1)[-1].lower(): v for k, v in sp.attrib.items()}
                            _collect_hardcoded_colors_from_attrs(sp_attrs, hardcoded_colors)
                            sp_style = _parse_style_map(sp_attrs.get("style"))
                            sp_fs = _parse_font_size(sp_style.get("font-size") or sp_attrs.get("font-size"), cur_fs)
                            sp_anc = (sp_style.get("text-anchor") or sp_attrs.get("text-anchor") or cur_anchor).strip().lower()
                            sx = _parse_svg_number(sp_attrs.get("x"))
                            sy = _parse_svg_number(sp_attrs.get("y"))
                            sdy = _parse_svg_number(sp_attrs.get("dy"))
                            if sx is not None:
                                cur_x = sx
                            if sy is not None:
                                cur_y = sy
                            elif sdy is not None:
                                cur_y += sdy
                            sp_txt = "".join(sp.itertext()).strip()
                            if sp_txt:
                                _emit_svg_text_bounds_issue(
                                    txt_content=sp_txt,
                                    snippet_fallback=sp_txt,
                                    tx=cur_x,
                                    ty=cur_y,
                                    font_size=sp_fs,
                                    text_anchor=sp_anc,
                                    dominant_baseline=cur_base,
                                    mat=cur_mat,
                                    vb_x=vx,
                                    vb_y=vy,
                                    vb_w=vw,
                                    vb_h=vh,
                                    location=location,
                                    issues=issues,
                                    overflow_severity=overflow_severity,
                                )
                        return

                    if tx is None and ty is None and cur_mat == _IDENTITY_MAT:
                        return
                    txt_content = "".join(el.itertext()).strip()
                    _emit_svg_text_bounds_issue(
                        txt_content=txt_content,
                        snippet_fallback=ET.tostring(el, encoding="unicode"),
                        tx=tx if tx is not None else 0.0,
                        ty=ty if ty is not None else 0.0,
                        font_size=cur_fs,
                        text_anchor=cur_anchor,
                        dominant_baseline=cur_base,
                        mat=cur_mat,
                        vb_x=vx,
                        vb_y=vy,
                        vb_w=vw,
                        vb_h=vh,
                        location=location,
                        issues=issues,
                        overflow_severity=overflow_severity,
                    )
                    return

                for child in list(el):
                    _walk_svg(child, cur_mat, cur_fs, cur_anchor, cur_base)

            _walk_svg(root, _IDENTITY_MAT, 12.0, "start", "auto")
        else:
            # Graceful regex fallback for non-XML SVG fragments (still tracks <g transform="..."> stack)
            for tag_m in re.finditer(r"<[A-Za-z][A-Za-z0-9:_-]*\b([^>]*)>", svg_raw):
                t_attrs = {
                    m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
                    for m in ATTR_RE.finditer(tag_m.group(1))
                }
                _collect_hardcoded_colors_from_attrs(t_attrs, hardcoded_colors)

            if vb_tuple is not None:
                vx, vy, vw, vh = vb_tuple
                root_attrs = {
                    m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
                    for m in ATTR_RE.finditer(attrs_raw)
                }
                root_mat = _parse_svg_transform(root_attrs.get("transform"))
                g_stack: list[tuple[tuple[float, float, float, float, float, float], float, str, str]] = [
                    (root_mat, 12.0, "start", "auto")
                ]
                attr_body = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
                token_re = re.compile(
                    r"<!--[\s\S]*?-->|"
                    rf"<text\b({attr_body})>([\s\S]*?)</text>|"
                    rf"<g\b({attr_body})>|"
                    r"</g\s*>",
                    re.IGNORECASE,
                )
                for tok in token_re.finditer(body):
                    if tok.group(0).startswith("<!--"):
                        continue
                    if tok.group(1) is not None:
                        cur_mat, cur_fs, cur_anchor, cur_base = g_stack[-1]
                        t_attrs = {
                            m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
                            for m in ATTR_RE.finditer(tok.group(1))
                        }
                        tx = _parse_svg_number(t_attrs.get("x"))
                        ty = _parse_svg_number(t_attrs.get("y"))
                        mat, fs, anchor, baseline = _resolve_svg_text_state(
                            t_attrs, cur_mat, cur_fs, cur_anchor, cur_base
                        )
                        if tx is None and ty is None and mat == _IDENTITY_MAT:
                            continue
                        txt_content = html.unescape(re.sub(r"<[^>]+>", "", tok.group(2))).strip()
                        _emit_svg_text_bounds_issue(
                            txt_content=txt_content,
                            snippet_fallback=tok.group(0),
                            tx=tx if tx is not None else 0.0,
                            ty=ty if ty is not None else 0.0,
                            font_size=fs,
                            text_anchor=anchor,
                            dominant_baseline=baseline,
                            mat=mat,
                            vb_x=vx,
                            vb_y=vy,
                            vb_w=vw,
                            vb_h=vh,
                            location=location,
                            issues=issues,
                            overflow_severity=overflow_severity,
                        )
                    elif tok.group(3) is not None:
                        raw_g_attrs = tok.group(3)
                        if re.search(r"/\s*$", raw_g_attrs):
                            continue
                        parent_mat, parent_fs, parent_anchor, parent_base = g_stack[-1]
                        g_attrs = {
                            m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3))
                            for m in ATTR_RE.finditer(raw_g_attrs)
                        }
                        g_stack.append(
                            _resolve_svg_text_state(g_attrs, parent_mat, parent_fs, parent_anchor, parent_base)
                        )
                    elif len(g_stack) > 1:
                        g_stack.pop()

        if hardcoded_colors:
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="svg-hardcoded-color",
                    location=location,
                    message=(
                        f"内联 SVG 使用了硬编码黑白颜色（{', '.join(hardcoded_colors[:6])}），"
                        "深/浅色主题切换时易出现对比度异常，建议改用 CSS 变量（如 var(--surface) / var(--text)）"
                    ),
                    snippet=_clip(", ".join(hardcoded_colors)),
                )
            )


_JS_REGEX_PREFIX_KEYWORDS = frozenset({
    "return", "throw", "case", "delete", "void", "typeof", "yield",
    "await", "in", "instanceof", "new", "of", "else", "do",
})
_JS_COND_PAREN_KEYWORDS = frozenset({"if", "while", "for", "with"})
_JS_POST_STRING_KEYWORD_RE = re.compile(r"(?:in|instanceof)(?![A-Za-z0-9_$])")
_JS_BRACKET_PAIRS = {"(": ")", "{": "}", "[": "]"}
_JS_CLOSE_TO_OPEN = {v: k for k, v in _JS_BRACKET_PAIRS.items()}


def _is_js_ident_or_cjk(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "$") or _is_cjk_or_fullwidth(ch)


def _scan_js_block_comment(code: str, i: int, line: int) -> tuple[int, int, bool]:
    n = len(code)
    i += 2
    while i < n:
        if code[i] == "\n":
            line += 1
        if code[i] == "*" and i + 1 < n and code[i + 1] == "/":
            return i + 2, line, True
        i += 1
    return i, line, False


def _scan_js_quoted_string(
    code: str, i: int, line: int, quote: str
) -> tuple[int, int, list[str], bool]:
    n = len(code)
    start_line = line
    errs: list[str] = []
    i += 1
    while i < n:
        sc = code[i]
        if sc == "\\":
            if i + 1 < n and code[i + 1] == "\n":
                line += 1
            i += 2
            continue
        if sc == "\n":
            errs.append(f"第 {start_line} 行存在未闭合的引号 {quote}")
            return i + 1, line + 1, errs, True
        if sc == quote:
            i += 1
            # Detect accidental same-quote nesting like 'S'系静止' or 'it's'
            # while allowing valid keyword adjacency like 'a'in obj / 'x'instanceof Foo
            if (
                i < n
                and _is_js_ident_or_cjk(code[i])
                and not _JS_POST_STRING_KEYWORD_RE.match(code, i)
            ):
                errs.append(
                    f"第 {start_line} 行疑为同种引号误嵌套（`{quote}` 后紧跟字符 `{code[i]}`），"
                    "含撇号或中文文案建议改用模板字符串 `` `...` `` 或转义引号"
                )
            return i, line, errs, True
        i += 1
    errs.append(f"第 {start_line} 行存在未闭合的引号 {quote}")
    return i, line, errs, False


def _scan_js_regex(code: str, i: int, line: int) -> tuple[int, int, bool]:
    n = len(code)
    i += 1
    in_class = False
    while i < n:
        rc = code[i]
        if rc == "\\":
            if i + 1 < n and code[i + 1] == "\n":
                line += 1
            i += 2
            continue
        if rc == "\n":
            return i, line, False
        if rc == "[":
            in_class = True
        elif rc == "]":
            in_class = False
        elif rc == "/" and not in_class:
            i += 1
            while i < n and code[i].isalpha():
                i += 1
            return i, line, True
        i += 1
    return i, line, False


def _check_js_syntax_lightweight(code: str) -> list[str]:
    """Pure-Python lightweight JS precheck for fallback when `node` is unavailable or fails to run."""
    errors: list[str] = []
    n = len(code)
    i = 0
    line = 1
    # Stack items: (open_marker, open_line)
    # "`" for template literal body, "${" for template expression braces,
    # "cond(" for if/while/for/with header parens (following `/` starts a regex)
    stack: list[tuple[str, int]] = []
    mode = "code"  # "code" | "template"
    last_sig = ""  # "", "ident", "number", "string", "regex", "close", "keyword", "op", "dot"
    pending_cond_paren = False

    while i < n:
        ch = code[i]
        if mode == "template":
            if ch == "\\":
                if i + 1 < n and code[i + 1] == "\n":
                    line += 1
                i += 2
                continue
            if ch == "\n":
                line += 1
                i += 1
                continue
            if ch == "`":
                if stack and stack[-1][0] == "`":
                    stack.pop()
                mode = "code"
                last_sig = "string"
                i += 1
                continue
            if ch == "$" and i + 1 < n and code[i + 1] == "{":
                stack.append(("${", line))
                mode = "code"
                last_sig = "op"
                i += 2
                continue
            i += 1
            continue

        # mode == "code"
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in " \t\r\f\v":
            i += 1
            continue

        # Comments
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            start_line = line
            i, line, closed = _scan_js_block_comment(code, i, line)
            if not closed:
                errors.append(f"第 {start_line} 行存在未闭合的多行注释 `/* ... */`")
                break
            continue

        # Single / double quoted strings
        if ch in ("'", '"'):
            pending_cond_paren = False
            i, line, str_errs, closed = _scan_js_quoted_string(code, i, line, ch)
            errors.extend(str_errs)
            if not closed:
                break
            last_sig = "string"
            continue

        # Template literal start
        if ch == "`":
            pending_cond_paren = False
            stack.append(("`", line))
            mode = "template"
            i += 1
            continue

        # Regex literal heuristic (prevents `/['"()]/g` false positives)
        if ch == "/" and last_sig in ("", "op", "keyword"):
            pending_cond_paren = False
            start_line = line
            i, line, closed = _scan_js_regex(code, i, line)
            if closed:
                last_sig = "regex"
                continue
            errors.append(f"第 {start_line} 行存在未闭合的正则字面量 `/`")
            continue

        # Postfix increment/decrement (`x++ / 2`, `x-- / 2` keep `/` as division)
        if ch in ("+", "-") and i + 1 < n and code[i + 1] == ch:
            pending_cond_paren = False
            if last_sig in ("ident", "close"):
                last_sig = "ident"
            else:
                last_sig = "op"
            i += 2
            continue

        # Brackets
        if ch in _JS_BRACKET_PAIRS:
            marker = "cond(" if (ch == "(" and pending_cond_paren) else ch
            pending_cond_paren = False
            stack.append((marker, line))
            last_sig = "op"
            i += 1
            continue
        if ch in _JS_CLOSE_TO_OPEN:
            pending_cond_paren = False
            expected_open = _JS_CLOSE_TO_OPEN[ch]
            if not stack:
                errors.append(f"第 {line} 行出现多余的闭合括号 `{ch}`")
                last_sig = "close"
            elif ch == "}" and stack[-1][0] == "${":
                stack.pop()
                mode = "template"
                i += 1
                continue
            elif ch == ")" and stack[-1][0] == "cond(":
                stack.pop()
                last_sig = "op"
            elif stack[-1][0] == expected_open:
                stack.pop()
                last_sig = "close"
            else:
                top_ch, top_line = stack.pop()
                display_open = "(" if top_ch == "cond(" else top_ch
                errors.append(f"第 {line} 行括号不匹配：预期闭合第 {top_line} 行的 `{display_open}`，实际遇到 `{ch}`")
                last_sig = "close"
            i += 1
            continue

        # Identifiers / keywords
        if ch.isalpha() or ch in ("_", "$"):
            start = i
            i += 1
            while i < n and (code[i].isalnum() or code[i] in ("_", "$")):
                i += 1
            word = code[start:i]
            if last_sig == "dot":
                last_sig = "ident"
                pending_cond_paren = False
            else:
                pending_cond_paren = word in _JS_COND_PAREN_KEYWORDS
                last_sig = "keyword" if word in _JS_REGEX_PREFIX_KEYWORDS else "ident"
            continue

        # Numbers
        if ch.isdigit():
            pending_cond_paren = False
            i += 1
            while i < n and (code[i].isalnum() or code[i] == "."):
                i += 1
            last_sig = "number"
            continue

        pending_cond_paren = False
        last_sig = "dot" if ch == "." else "op"
        i += 1

    while stack:
        open_ch, open_line = stack.pop()
        if open_ch == "`":
            errors.append(f"第 {open_line} 行存在未闭合的模板字符串 `` ` ``")
        elif open_ch == "${":
            errors.append(f"第 {open_line} 行存在未闭合的模板插值 `${{`")
        else:
            display_open = "(" if open_ch == "cond(" else open_ch
            errors.append(f"第 {open_line} 行存在未闭合的括号 `{display_open}`")

    return errors[:8]


def _check_widget_scripts(widget_html: str, location: str, issues: list[LintIssue]) -> None:
    node = shutil.which("node")
    for idx, m in enumerate(SCRIPT_TAG_RE.finditer(widget_html)):
        code = m.group(1)
        scr_loc = f"{location}.script[{idx}]"
        _check_control_escapes(code, scr_loc, issues, rule="widget-script-escape")
        if not code.strip():
            continue
        checked_with_node = False
        if node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(code)
                tf_path = tf.name
            try:
                proc = subprocess.run(
                    [node, "--check", tf_path],
                    capture_output=True,
                    text=True,
                    timeout=SUBPROCESS_TIMEOUT_SEC,
                )
                checked_with_node = True
                if proc.returncode != 0:
                    err_line = (proc.stderr or proc.stdout).strip().splitlines()[:2]
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="widget-script-syntax",
                            location=scr_loc,
                            message=f"交互组件内联 JS 语法错误：{' '.join(err_line)}",
                            snippet=_clip(code),
                        )
                    )
            except subprocess.TimeoutExpired:
                checked_with_node = False
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="widget-script-timeout",
                        location=scr_loc,
                        message=f"交互组件内联 JS 语法检查超时（>{SUBPROCESS_TIMEOUT_SEC}s），已回退为轻量预检",
                        snippet=_clip(code),
                    )
                )
            except OSError:
                checked_with_node = False
            finally:
                try:
                    os.unlink(tf_path)
                except OSError:
                    pass
        if not checked_with_node:
            for msg in _check_js_syntax_lightweight(code):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="widget-script-syntax",
                        location=scr_loc,
                        message=f"交互组件内联 JS 轻量语法预检失败：{msg}",
                        snippet=_clip(code),
                    )
                )


def _lint_text_field(text: str, location: str, issues: list[LintIssue], formulas: list[tuple[str, bool, str]]) -> None:
    if not text:
        return
    _check_control_escapes(text, location, issues)
    _check_newline_math_escapes(text, location, issues)
    _check_cross_nesting(text, location, issues)

    for prob in _find_unbalanced_delimiters(text):
        issues.append(
            LintIssue(
                severity="error",
                rule="unbalanced-math-delimiter",
                location=location,
                message=prob,
                snippet=_clip(text),
            )
        )

    # Extract math spans outside inline code for syntax & KaTeX checks
    masked = _strip_code_and_escaped_dollars(text)
    for m in MATH_TOKEN_RE.finditer(masked):
        raw_tok = text[m.start(): m.end()]
        if raw_tok.startswith("$$") and raw_tok.endswith("$$") and len(raw_tok) >= 4:
            display = True
            processed = _preprocess_math_clozes_for_check(raw_tok)
            body = processed[2:-2]
        elif raw_tok.startswith("$") and raw_tok.endswith("$") and len(raw_tok) >= 2:
            display = False
            processed = _preprocess_math_clozes_for_check(raw_tok)
            body = processed[1:-1]
        else:
            continue
        _check_math_body(body, display, location, issues, check_newlines=False)
        formulas.append((body, display, location))


# ── Kind-aware JSON schema, cross-reference & preferences validation ─────────

def _is_int_strict(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_finite_number(val: Any) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(float(val))


def _is_valid_pref_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return True
    if isinstance(val, str) and val.strip().lower() in _PREF_BOOL_STRINGS:
        return True
    return False


def _validate_preferences(prefs: Any, path: str, issues: list[LintIssue]) -> None:
    if prefs is None:
        return
    if not isinstance(prefs, dict):
        issues.append(
            LintIssue(
                severity="warning",
                rule="preferences-invalid-type",
                location=path,
                message=f"preferences 应为对象（dict），当前为 {type(prefs).__name__}",
                snippet=_clip(repr(prefs)),
            )
        )
        return

    valid_keys = list(DEFAULT_PREFERENCES.keys())
    for raw_k, val in prefs.items():
        k = str(raw_k)
        k_loc = f"{path}.{k}"
        if k not in DEFAULT_PREFERENCES:
            close = difflib.get_close_matches(k, valid_keys, n=1, cutoff=0.6)
            if close:
                msg = f"未知 preferences 键 '{k}'，你是不是想写 '{close[0]}'？"
            else:
                msg = f"未知 preferences 键 '{k}'（有效键：{', '.join(sorted(valid_keys))}）"
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="preferences-unknown-key",
                    location=k_loc,
                    message=msg,
                    snippet=_clip(f"{k}: {val!r}"),
                )
            )
            continue

        if k == "theme":
            if val is not None and (not isinstance(val, str) or val not in ("light", "dark")):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.theme={val!r} 无效，应为 'light'、'dark' 或 null",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "palette":
            if not isinstance(val, str) or val not in PALETTE_IDS:
                close = difflib.get_close_matches(str(val), PALETTE_IDS, n=1, cutoff=0.5) if isinstance(val, str) else []
                hint = f"你是不是想写 '{close[0]}'？" if close else f"可选：{', '.join(PALETTE_IDS)}"
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.palette={val!r} 无效（{hint}）",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k in ("sound", "idle_remind_continuous", "show_timer"):
            if not _is_valid_pref_bool(val):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.{k}={val!r} 应为布尔值（true/false）",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "sound_volume":
            if not _is_finite_number(val) or not (0 <= float(val) <= 200):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.sound_volume={val!r} 超出有效范围 [0, 200]",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "idle_remind_sec":
            if not _is_finite_number(val):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.idle_remind_sec={val!r} 应为 0 或 [{IDLE_REMIND_MIN_SEC}, {IDLE_REMIND_MAX_SEC}] 秒",
                        snippet=_clip(repr(val)),
                    )
                )
            else:
                fv = float(val)
                if fv != 0 and not (IDLE_REMIND_MIN_SEC <= fv <= IDLE_REMIND_MAX_SEC):
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="preferences-invalid-value",
                            location=k_loc,
                            message=f"preferences.idle_remind_sec={val!r} 超出有效范围（0 或 {IDLE_REMIND_MIN_SEC}–{IDLE_REMIND_MAX_SEC}）",
                            snippet=_clip(repr(val)),
                        )
                    )
        elif k == "idle_remind_min":
            if not _is_finite_number(val):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.idle_remind_min={val!r} 应为数字（0 或约 0.17–60 分钟）",
                        snippet=_clip(repr(val)),
                    )
                )
            else:
                fv = float(val)
                if fv < 0 or (fv > 0 and not (IDLE_REMIND_MIN_SEC <= fv * 60.0 <= IDLE_REMIND_MAX_SEC)):
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="preferences-invalid-value",
                            location=k_loc,
                            message=f"preferences.idle_remind_min={val!r} 超出有效范围（0 或 {IDLE_REMIND_MIN_SEC}s–{IDLE_REMIND_MAX_SEC}s 对应分钟数）",
                            snippet=_clip(repr(val)),
                        )
                    )
        elif k == "idle_remind_exercise_mode":
            if not isinstance(val, str) or val not in IDLE_REMIND_EXERCISE_MODES:
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.idle_remind_exercise_mode={val!r} 无效，应为 'same'、'extend' 或 'pause'",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "math_input_mode":
            if not isinstance(val, str) or val not in ("typst", "latex"):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.math_input_mode={val!r} 无效，应为 'typst' 或 'latex'",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "cloze_default":
            if not isinstance(val, str) or val not in ("hidden", "revealed"):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.cloze_default={val!r} 无效，应为 'hidden' 或 'revealed'",
                        snippet=_clip(repr(val)),
                    )
                )
        elif k == "sound_presets":
            if not isinstance(val, dict):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="preferences-invalid-value",
                        location=k_loc,
                        message=f"preferences.sound_presets 应为对象（dict），当前为 {type(val).__name__}",
                        snippet=_clip(repr(val)),
                    )
                )
            else:
                valid_cats = list(SOUND_PRESET_OPTIONS.keys())
                for cat, style in val.items():
                    cat_s = str(cat)
                    cat_loc = f"{k_loc}.{cat_s}"
                    if cat_s not in SOUND_PRESET_OPTIONS:
                        close = difflib.get_close_matches(cat_s, valid_cats, n=1, cutoff=0.5)
                        hint = f"你是不是想写 '{close[0]}'？" if close else f"有效类别：{', '.join(valid_cats)}"
                        issues.append(
                            LintIssue(
                                severity="warning",
                                rule="preferences-unknown-key",
                                location=cat_loc,
                                message=f"未知 sound_presets 类别 '{cat_s}'（{hint}）",
                                snippet=_clip(f"{cat_s}: {style!r}"),
                            )
                        )
                    else:
                        allowed = SOUND_PRESET_OPTIONS[cat_s]
                        if not isinstance(style, str) or style not in allowed:
                            close = difflib.get_close_matches(str(style), list(allowed), n=1, cutoff=0.5) if isinstance(style, str) else []
                            hint = f"你是不是想写 '{close[0]}'？" if close else f"可选：{', '.join(allowed)}"
                            issues.append(
                                LintIssue(
                                    severity="warning",
                                    rule="preferences-invalid-value",
                                    location=cat_loc,
                                    message=f"preferences.sound_presets.{cat_s}={style!r} 无效（{hint}）",
                                    snippet=_clip(repr(style)),
                                )
                            )


def _validate_quick_check(node: dict[str, Any], path: str, issues: list[LintIssue]) -> None:
    raw_kind = node.get("kind")
    qc_kind = ""
    if raw_kind is not None:
        if not isinstance(raw_kind, str) or raw_kind.strip().lower() not in KNOWN_QC_KINDS:
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="quick-check-unknown-kind",
                    location=f"{path}.kind",
                    message=f"未知 quick_check.kind={raw_kind!r}（支持 single / multi / fill）",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )
        else:
            qc_kind = raw_kind.strip().lower()

    options = node.get("options")
    has_accept = "accept" in node
    is_fill = qc_kind == "fill" or (has_accept and options is None)

    if is_fill:
        accept = node.get("accept")
        valid_accept = (isinstance(accept, str) and bool(accept.strip())) or (
            isinstance(accept, list) and any(isinstance(x, str) and x.strip() for x in accept)
        )
        if not valid_accept:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="quick-check-fill-accept",
                    location=f"{path}.accept",
                    message="填空型 quick_check 必须提供非空的 `accept` 参考答案（字符串或字符串列表）",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )
        return

    is_multi = qc_kind == "multi" or ("answers" in node and "answer" not in node)
    if is_multi:
        if not isinstance(options, list) or not options:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="quick-check-answer-range",
                    location=f"{path}.options",
                    message="多选型 quick_check 必须提供非空的 `options` 列表",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )
            return
        answers = node.get("answers")
        if not isinstance(answers, list) or not answers:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="quick-check-answer-range",
                    location=f"{path}.answers",
                    message="多选型 quick_check 必须提供非空的 `answers` 下标列表",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )
            return
        seen: set[int] = set()
        for a_idx, ans in enumerate(answers):
            if not _is_int_strict(ans) or ans < 0 or ans >= len(options):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="quick-check-answer-range",
                        location=f"{path}.answers[{a_idx}]",
                        message=f"quick_checks answers[{a_idx}]={ans!r} 超出 options 有效下标范围 [0, {len(options) - 1}]",
                        snippet=_clip(str(node.get("title") or node.get("id") or "")),
                    )
                )
            elif ans in seen:
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="quick-check-duplicate-answer",
                        location=f"{path}.answers[{a_idx}]",
                        message=f"quick_checks answers 存在重复下标 {ans}",
                        snippet=_clip(str(node.get("title") or node.get("id") or "")),
                    )
                )
            else:
                seen.add(ans)
        return

    # Classic single-select quick_check
    if isinstance(options, list):
        if not options:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="quick-check-answer-range",
                    location=f"{path}.options",
                    message="quick_checks options 不能为空列表",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )
            return
        ans = node.get("answer")
        if not _is_int_strict(ans) or ans < 0 or ans >= len(options):
            issues.append(
                LintIssue(
                    severity="error",
                    rule="quick-check-answer-range",
                    location=f"{path}.answer",
                    message=f"quick_checks answer={ans!r} 超出 options 有效下标范围 [0, {len(options) - 1}]",
                    snippet=_clip(str(node.get("title") or node.get("id") or "")),
                )
            )


def _validate_dialogue_bubbles(
    bubbles: list[Any],
    dialogue_path: str,
    issues: list[LintIssue],
    *,
    board_steps: set[int] | None = None,
    check_cta: bool = True,
) -> None:
    if check_cta and bubbles:
        last = bubbles[-1]
        if isinstance(last, dict) and str(last.get("cta") or "").strip():
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="dialogue-cta-alignment",
                    location=f"{dialogue_path}[{len(bubbles) - 1}].cta",
                    message="dialogue 最后一条气泡不应设置非空 `cta`（容易与切页按钮语义冲突）",
                    snippet=_clip(str(last.get("cta"))),
                )
            )

    known_roles = sorted(KNOWN_DIALOGUE_ROLES)
    for idx, bubble in enumerate(bubbles):
        if not isinstance(bubble, dict):
            continue
        b_path = f"{dialogue_path}[{idx}]"
        if "role" in bubble and bubble["role"] is not None:
            role_val = bubble["role"]
            if not isinstance(role_val, str) or role_val.strip().lower() not in KNOWN_DIALOGUE_ROLES:
                close = difflib.get_close_matches(str(role_val).strip().lower(), known_roles, n=1, cutoff=0.55) if isinstance(role_val, str) else []
                hint = f"你是不是想写 '{close[0]}'？" if close else f"常用角色：{', '.join(known_roles)}"
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="dialogue-unknown-role",
                        location=f"{b_path}.role",
                        message=f"未知对话角色 role={role_val!r}（{hint}）",
                        snippet=_clip(str(bubble.get("text") or role_val)),
                    )
                )

        if "board_step" in bubble and bubble["board_step"] is not None:
            bs = bubble["board_step"]
            if not _is_int_strict(bs):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="dialogue-board-step-type",
                        location=f"{b_path}.board_step",
                        message=f"dialogue.board_step 必须是整数，当前为 {bs!r}（{type(bs).__name__}）",
                        snippet=_clip(str(bubble.get("text") or bs)),
                    )
                )
            elif board_steps is not None and bs not in board_steps:
                avail = sorted(board_steps)
                avail_hint = f"可用 step：{avail}" if avail else "同卡 board 未定义任何 step"
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="dialogue-board-step-missing",
                        location=f"{b_path}.board_step",
                        message=f"dialogue.board_step={bs} 未匹配到同卡 board[].step（{avail_hint}）",
                        snippet=_clip(str(bubble.get("text") or bs)),
                    )
                )


def _validate_board_steps(board: Any, board_path: str, issues: list[LintIssue]) -> set[int]:
    steps: set[int] = set()
    if not isinstance(board, list):
        return steps
    for idx, block in enumerate(board):
        if not isinstance(block, dict):
            continue
        if "step" in block and block["step"] is not None:
            st = block["step"]
            if not _is_int_strict(st):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="board-step-invalid",
                        location=f"{board_path}[{idx}].step",
                        message=f"board.step 必须是整数，当前为 {st!r}（{type(st).__name__}）",
                        snippet=_clip(str(block.get("label") or block.get("content") or st)),
                    )
                )
            else:
                steps.add(st)
    return steps


def _infer_doc_kind(data: dict[str, Any], explicit_kind: str | None, issues: list[LintIssue]) -> str | None:
    raw_kind = data.get("kind")
    data_kind: str | None = None
    if raw_kind is not None:
        if not isinstance(raw_kind, str) or not raw_kind.strip():
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-invalid-type",
                    location="$.kind",
                    message=f"顶层 kind 应为非空字符串，当前为 {raw_kind!r}",
                    snippet=_clip(repr(raw_kind)),
                )
            )
        else:
            data_kind = raw_kind.strip().lower()

    if explicit_kind is not None and explicit_kind.strip():
        eff = explicit_kind.strip().lower()
        if data_kind and data_kind != eff:
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="schema-kind-mismatch",
                    location="$.kind",
                    message=f"指定的 --kind={eff!r} 与 JSON 内 kind={data_kind!r} 不一致",
                    snippet=data_kind,
                )
            )
        return eff

    if data_kind:
        return data_kind

    if isinstance(data.get("branches"), list) and any(k in data for k in ("center", "core_title", "core_label", "error_count")):
        return "summary-map"

    return None


def _check_collection_ids(
    items: list[Any],
    base_path: str,
    issues: list[LintIssue],
    *,
    seen_ids: set[str] | None = None,
    require_id: bool = True,
) -> set[str]:
    seen = seen_ids if seen_ids is not None else set()
    for idx, item in enumerate(items):
        item_path = f"{base_path}[{idx}]"
        if not isinstance(item, dict):
            continue
        raw_id = item.get("id")
        id_str = raw_id.strip() if isinstance(raw_id, str) else ""
        if not id_str:
            if require_id:
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="schema-missing-id",
                        location=f"{item_path}.id",
                        message=f"{item_path} 缺少非空 `id` 字段",
                        snippet=_clip(str(item.get("title") or "")),
                    )
                )
            continue
        if id_str in seen:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-duplicate-id",
                    location=f"{item_path}.id",
                    message=f"检测到重复的 ID `{id_str}`",
                    snippet=_clip(str(item.get("title") or id_str)),
                )
            )
        else:
            seen.add(id_str)
    return seen


def _validate_schema_for_kind(data: dict[str, Any], effective_kind: str, issues: list[LintIssue]) -> None:
    if effective_kind not in KNOWN_DOC_KINDS:
        close = difflib.get_close_matches(effective_kind, sorted(KNOWN_DOC_KINDS), n=1, cutoff=0.5)
        hint = f"你是不是想写 '{close[0]}'？" if close else f"支持：{', '.join(sorted(KNOWN_DOC_KINDS))}"
        issues.append(
            LintIssue(
                severity="warning",
                rule="schema-unknown-kind",
                location="$.kind",
                message=f"未知文档类型 kind={effective_kind!r}（{hint}）",
                snippet=effective_kind,
            )
        )
        return

    # Common top-level title check
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        issues.append(
            LintIssue(
                severity="error",
                rule="schema-missing-field",
                location="$.title",
                message=f"{effective_kind} 文档缺少非空顶层 `title` 字段",
            )
        )

    if effective_kind == "day":
        units = data.get("units")
        if units is None:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.units",
                    message="day 文档缺少顶层 `units` 列表",
                )
            )
        elif not isinstance(units, list):
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-invalid-type",
                    location="$.units",
                    message=f"day 文档的 `units` 应为列表，当前为 {type(units).__name__}",
                )
            )
        else:
            if not units and not data.get("widgets") and not data.get("mixed_exercises"):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="schema-empty-collection",
                        location="$.units",
                        message="day 文档的 `units` 为空列表",
                    )
                )
            seen_unit_ids: set[str] = set()
            seen_qc_ids: set[str] = set()
            seen_ex_ids: set[str] = set()
            seen_example_ids: set[str] = set()
            for u_idx, unit in enumerate(units):
                u_path = f"$.units[{u_idx}]"
                if not isinstance(unit, dict):
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="schema-invalid-type",
                            location=u_path,
                            message=f"{u_path} 应为对象（dict），当前为 {type(unit).__name__}",
                        )
                    )
                    continue
                uid = unit.get("id")
                if isinstance(uid, str) and uid.strip():
                    uid_s = uid.strip()
                    if uid_s in seen_unit_ids:
                        issues.append(
                            LintIssue(
                                severity="error",
                                rule="schema-duplicate-id",
                                location=f"{u_path}.id",
                                message=f"检测到重复的单元 ID `{uid_s}`",
                                snippet=_clip(str(unit.get("title") or uid_s)),
                            )
                        )
                    else:
                        seen_unit_ids.add(uid_s)

                if isinstance(unit.get("quick_checks"), list):
                    _check_collection_ids(unit["quick_checks"], f"{u_path}.quick_checks", issues, seen_ids=seen_qc_ids, require_id=True)
                if isinstance(unit.get("exercises"), list):
                    _check_collection_ids(unit["exercises"], f"{u_path}.exercises", issues, seen_ids=seen_ex_ids, require_id=True)
                if isinstance(unit.get("examples"), list):
                    _check_collection_ids(unit["examples"], f"{u_path}.examples", issues, seen_ids=seen_example_ids, require_id=False)
                if isinstance(unit.get("cards"), list):
                    seen_card_ids: set[str] = set()
                    for c_idx, card in enumerate(unit["cards"]):
                        if not isinstance(card, dict):
                            issues.append(
                                LintIssue(
                                    severity="error",
                                    rule="schema-invalid-type",
                                    location=f"{u_path}.cards[{c_idx}]",
                                    message=f"cards[{c_idx}] 应为对象（dict），当前为 {type(card).__name__}",
                                )
                            )
                            continue
                        cid = card.get("id")
                        if isinstance(cid, str) and cid.strip():
                            cid_s = cid.strip()
                            ctype = str(card.get("type") or "").strip().lower()
                            target_seen = (
                                seen_qc_ids if ctype == "quick_check"
                                else seen_ex_ids if ctype == "exercise"
                                else seen_example_ids if ctype == "example"
                                else seen_card_ids
                            )
                            if cid_s in target_seen:
                                issues.append(
                                    LintIssue(
                                        severity="error",
                                        rule="schema-duplicate-id",
                                        location=f"{u_path}.cards[{c_idx}].id",
                                        message=f"检测到重复的卡片 ID `{cid_s}`",
                                        snippet=_clip(str(card.get("title") or cid_s)),
                                    )
                                )
                            else:
                                target_seen.add(cid_s)

            if isinstance(data.get("mixed_exercises"), list):
                _check_collection_ids(data["mixed_exercises"], "$.mixed_exercises", issues, seen_ids=seen_ex_ids, require_id=True)

    elif effective_kind == "knowledge":
        items = data.get("items")
        if items is None:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.items",
                    message="knowledge 文档缺少顶层 `items` 列表",
                )
            )
            return
        if not isinstance(items, list):
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-invalid-type",
                    location="$.items",
                    message=f"knowledge 文档的 `items` 应为列表，当前为 {type(items).__name__}",
                )
            )
            return
        if not items:
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="schema-empty-collection",
                    location="$.items",
                    message="knowledge 文档的 `items` 为空列表",
                )
            )
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-invalid-type",
                        location=f"$.items[{idx}]",
                        message=f"items[{idx}] 应为对象（dict），当前为 {type(it).__name__}",
                    )
                )
        item_ids = _check_collection_ids(items, "$.items", issues, require_id=True)

        # Cross-reference: items[].prerequisites -> items[].id
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            kid = str(it.get("id") or f"items[{idx}]")
            prereqs = it.get("prerequisites")
            if prereqs is None:
                continue
            if not isinstance(prereqs, list):
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="schema-invalid-type",
                        location=f"$.items[{idx}].prerequisites",
                        message=f"prerequisites 应为列表，当前为 {type(prereqs).__name__}",
                    )
                )
                continue
            for p_idx, p in enumerate(prereqs):
                p_loc = f"$.items[{idx}].prerequisites[{p_idx}]"
                if not isinstance(p, str) or not p.strip():
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="knowledge-broken-prerequisite",
                            location=p_loc,
                            message=f"前置编号应为非空字符串，当前为 {p!r}",
                        )
                    )
                elif p.strip() == kid:
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="knowledge-self-prerequisite",
                            location=p_loc,
                            message=f"知识点 `{kid}` 的前置编号引用了自身",
                            snippet=kid,
                        )
                    )
                elif p.strip() not in item_ids:
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="knowledge-broken-prerequisite",
                            location=p_loc,
                            message=f"知识点 `{kid}` 的前置编号 `{p.strip()}` 未在 items[].id 中找到",
                            snippet=p.strip(),
                        )
                    )

        # Cross-reference: map.modules[].items -> items[].id (and requires -> modules[].id)
        map_obj = data.get("map")
        if isinstance(map_obj, dict) and isinstance(map_obj.get("modules"), list):
            modules = map_obj["modules"]
            mod_ids = _check_collection_ids(modules, "$.map.modules", issues, require_id=False)
            for m_idx, mod in enumerate(modules):
                if not isinstance(mod, dict):
                    continue
                m_items = mod.get("items")
                if isinstance(m_items, list):
                    for mi_idx, ref in enumerate(m_items):
                        ref_s = ref.strip() if isinstance(ref, str) else ""
                        if not ref_s or ref_s not in item_ids:
                            issues.append(
                                LintIssue(
                                    severity="warning",
                                    rule="knowledge-map-broken-ref",
                                    location=f"$.map.modules[{m_idx}].items[{mi_idx}]",
                                    message=f"map.modules[{m_idx}].items 引用了不存在的知识点 ID {ref!r}",
                                    snippet=_clip(repr(ref)),
                                )
                            )
                m_reqs = mod.get("requires")
                if isinstance(m_reqs, list) and mod_ids:
                    for mr_idx, ref in enumerate(m_reqs):
                        ref_s = ref.strip() if isinstance(ref, str) else ""
                        if not ref_s or ref_s not in mod_ids:
                            issues.append(
                                LintIssue(
                                    severity="warning",
                                    rule="knowledge-map-broken-ref",
                                    location=f"$.map.modules[{m_idx}].requires[{mr_idx}]",
                                    message=f"map.modules[{m_idx}].requires 引用了不存在的模块 ID {ref!r}",
                                    snippet=_clip(repr(ref)),
                                )
                            )

    elif effective_kind == "plan":
        days = data.get("days")
        if days is None:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.days",
                    message="plan 文档缺少顶层 `days` 列表",
                )
            )
        elif not isinstance(days, list):
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-invalid-type",
                    location="$.days",
                    message=f"plan 文档的 `days` 应为列表，当前为 {type(days).__name__}",
                )
            )
        elif not days:
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="schema-empty-collection",
                    location="$.days",
                    message="plan 文档的 `days` 为空列表",
                )
            )

        phase_ids: set[str] = set()
        phases = data.get("phases")
        if phases is not None:
            if not isinstance(phases, list):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-invalid-type",
                        location="$.phases",
                        message=f"plan 文档的 `phases` 应为列表，当前为 {type(phases).__name__}",
                    )
                )
            else:
                phase_ids = _check_collection_ids(phases, "$.phases", issues, require_id=True)

        if isinstance(days, list):
            for idx, d in enumerate(days):
                if not isinstance(d, dict):
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="schema-invalid-type",
                            location=f"$.days[{idx}]",
                            message=f"days[{idx}] 应为对象（dict），当前为 {type(d).__name__}",
                        )
                    )
            _check_collection_ids(days, "$.days", issues, require_id=True)
            for idx, d in enumerate(days):
                if not isinstance(d, dict):
                    continue
                d_path = f"$.days[{idx}]"
                if "knowledge_ids" in d and d["knowledge_ids"] is not None:
                    kids = d["knowledge_ids"]
                    if not isinstance(kids, list):
                        issues.append(
                            LintIssue(
                                severity="warning",
                                rule="plan-invalid-knowledge-ids",
                                location=f"{d_path}.knowledge_ids",
                                message=f"days[{idx}].knowledge_ids 应为字符串列表，当前为 {type(kids).__name__}",
                                snippet=_clip(repr(kids)),
                            )
                        )
                    else:
                        for k_idx, kid in enumerate(kids):
                            if not isinstance(kid, str) or not kid.strip():
                                issues.append(
                                    LintIssue(
                                        severity="warning",
                                        rule="plan-invalid-knowledge-ids",
                                        location=f"{d_path}.knowledge_ids[{k_idx}]",
                                        message=f"days[{idx}].knowledge_ids[{k_idx}] 应为非空字符串，当前为 {kid!r}",
                                        snippet=_clip(repr(kid)),
                                    )
                                )
                if phase_ids:
                    p_val = d.get("phase")
                    p_str = p_val.strip() if isinstance(p_val, str) else ""
                    if not p_str or p_str not in phase_ids:
                        issues.append(
                            LintIssue(
                                severity="warning",
                                rule="plan-unknown-phase",
                                location=f"{d_path}.phase",
                                message=f"days[{idx}].phase={p_val!r} 未匹配已声明的 phases[].id（可用：{sorted(phase_ids)}）",
                                snippet=_clip(str(d.get("title") or p_val or "")),
                            )
                        )

    elif effective_kind == "errors":
        has_items = "items" in data
        has_entries = "entries" in data
        if not has_items and not has_entries:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.items",
                    message="errors 文档缺少顶层 `items`（或 `entries`）列表",
                )
            )
            return
        seen_err_ids: set[str] = set()
        for key in ("items", "entries"):
            if key not in data:
                continue
            coll = data[key]
            if not isinstance(coll, list):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-invalid-type",
                        location=f"$.{key}",
                        message=f"errors 文档的 `{key}` 应为列表，当前为 {type(coll).__name__}",
                    )
                )
                continue
            for idx, entry in enumerate(coll):
                if not isinstance(entry, dict):
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="schema-invalid-type",
                            location=f"$.{key}[{idx}]",
                            message=f"{key}[{idx}] 应为对象（dict），当前为 {type(entry).__name__}",
                        )
                    )
            _check_collection_ids(coll, f"$.{key}", issues, seen_ids=seen_err_ids, require_id=True)

    elif effective_kind == "summary-map":
        # Center title: support both `center.title` and `core_title` (used by render_summary_map.py)
        center = data.get("center")
        core_title = data.get("core_title")
        if center is not None:
            if not isinstance(center, dict) or not isinstance(center.get("title"), str) or not center["title"].strip():
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-missing-field",
                        location="$.center.title",
                        message="summary-map 的 `center.title` 必须为非空字符串",
                    )
                )
        elif not isinstance(core_title, str) or not core_title.strip():
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.core_title",
                    message="summary-map 缺少核心主题标题（`core_title` 或 `center.title`）",
                )
            )

        branches = data.get("branches")
        if branches is None:
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-missing-field",
                    location="$.branches",
                    message="summary-map 缺少顶层 `branches` 列表",
                )
            )
            return
        if not isinstance(branches, list):
            issues.append(
                LintIssue(
                    severity="error",
                    rule="schema-invalid-type",
                    location="$.branches",
                    message=f"summary-map 的 `branches` 应为列表，当前为 {type(branches).__name__}",
                )
            )
            return
        if not (4 <= len(branches) <= 7):
            issues.append(
                LintIssue(
                    severity="warning",
                    rule="summary-map-branch-count",
                    location="$.branches",
                    message=f"summary-map 建议包含 4–7 个知识分支，当前为 {len(branches)} 个",
                )
            )
        err_branches = 0
        for idx, br in enumerate(branches):
            b_path = f"$.branches[{idx}]"
            if not isinstance(br, dict):
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-invalid-type",
                        location=b_path,
                        message=f"branches[{idx}] 应为对象（dict），当前为 {type(br).__name__}",
                    )
                )
                continue
            b_title = br.get("title")
            if not isinstance(b_title, str) or not b_title.strip():
                issues.append(
                    LintIssue(
                        severity="error",
                        rule="schema-missing-field",
                        location=f"{b_path}.title",
                        message=f"branches[{idx}] 缺少非空 `title` 字段",
                    )
                )
            if "side" in br and br["side"] is not None:
                side = br["side"]
                if not isinstance(side, str) or side not in ("left", "right"):
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="summary-map-branch-side",
                            location=f"{b_path}.side",
                            message=f"branches[{idx}].side={side!r} 无效，应为 'left' 或 'right'",
                            snippet=_clip(str(b_title or side)),
                        )
                    )
            if br.get("error"):
                err_branches += 1

        if "error_count" in data and data["error_count"] is not None:
            ec = data["error_count"]
            if not _is_int_strict(ec) or ec != err_branches:
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="summary-map-error-count",
                        location="$.error_count",
                        message=f"error_count={ec!r} 与 branches 中实际含 error 的分支数（{err_branches}）不一致",
                    )
                )


def lint_json_data(
    data: Any,
    kind: str | None = None,
    *,
    check_katex: bool = True,
    katex_path: str | None = None,
) -> list[LintIssue]:
    """Statically lint a Swipe-Review JSON document."""
    issues: list[LintIssue] = []
    formulas: list[tuple[str, bool, str]] = []

    if not isinstance(data, dict):
        issues.append(
            LintIssue(
                severity="error",
                rule="schema-root-type",
                location="$",
                message=f"文档根节点必须是 JSON 对象（dict），当前为 {type(data).__name__}",
                snippet=_clip(repr(data)),
            )
        )
        if not check_katex:
            _set_katex_status("skipped:disabled", "已通过 --no-katex 跳过")
        else:
            _set_katex_status("skipped:no-formulas", "无待测公式")
        return issues

    effective_kind = _infer_doc_kind(data, kind, issues)
    if effective_kind is not None:
        _validate_schema_for_kind(data, effective_kind, issues)

    def walk(node: Any, path: str, parent_key: str = "") -> None:
        if isinstance(node, str):
            if parent_key in RAW_MARKUP_KEYS:
                _check_svg_text_bounds(node, path, issues)
                if parent_key in ("html", "widgets") or "<script" in node.lower():
                    _check_widget_scripts(node, path, issues)
                return
            if parent_key in _SKIP_TEXT_KEYS:
                return
            _lint_text_field(node, path, issues, formulas)
            return

        if isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}]", parent_key)
            return

        if isinstance(node, dict):
            if parent_key == "quick_checks" or (
                parent_key == "cards" and str(node.get("type") or "").strip().lower() == "quick_check"
            ):
                _validate_quick_check(node, path, issues)

            board_steps: set[int] | None = None
            if "board" in node:
                board_steps = _validate_board_steps(node["board"], f"{path}.board", issues)
            if isinstance(node.get("dialogue"), list):
                _validate_dialogue_bubbles(
                    node["dialogue"],
                    f"{path}.dialogue",
                    issues,
                    board_steps=board_steps if "board" in node else None,
                    check_cta=True,
                )
            if isinstance(node.get("intro_dialogue"), list):
                _validate_dialogue_bubbles(
                    node["intro_dialogue"],
                    f"{path}.intro_dialogue",
                    issues,
                    board_steps=None,
                    check_cta=False,
                )

            for k, v in node.items():
                child_path = f"{path}.{k}" if path else str(k)
                if k == "preferences":
                    _validate_preferences(v, child_path, issues)
                    continue
                walk(v, child_path, str(k))

    walk(data, "$")
    if check_katex:
        _run_katex_dry_run(formulas, issues, rule="math-syntax-error", katex_path=katex_path)
    else:
        _set_katex_status("skipped:disabled", "已通过 --no-katex 跳过")
    return issues


def fix_json_data(data: Any) -> tuple[Any, list[str]]:
    """Return a deep-copied JSON object with safe deterministic lint fixes applied."""
    fixes: list[str] = []

    def walk(node: Any, path: str, parent_key: str = "") -> Any:
        if isinstance(node, str):
            if parent_key in _SKIP_TEXT_KEYS:
                return node
            if parent_key in _SVG_ONLY_KEYS and "<script" not in node.lower():
                return node
            is_raw_markup = parent_key in RAW_MARKUP_KEYS
            fixed, n_esc = _fix_control_escapes(node, include_math_newlines=not is_raw_markup)
            if n_esc:
                fixes.append(f"{path}: 修复 {n_esc} 处丢失反斜杠的 LaTeX 控制字符")
            if not is_raw_markup:
                fixed, n_cross = _fix_cross_nesting(fixed)
                if n_cross:
                    fixes.append(f"{path}: 修复 {n_cross} 处公式与挖空交叉嵌套定界符")
            return fixed
        if isinstance(node, list):
            return [walk(item, f"{path}[{i}]", parent_key) for i, item in enumerate(node)]
        if isinstance(node, dict):
            return {
                k: (copy.deepcopy(v) if k == "preferences" else walk(v, f"{path}.{k}" if path else str(k), str(k)))
                for k, v in node.items()
            }
        return node

    return walk(data, "$"), fixes


def _has_class(attrs: dict[str, str | None], cls_name: str) -> bool:
    cls_val = attrs.get("class") or ""
    return cls_name in cls_val.split()


class _StudyHtmlLintParser(HTMLParser):
    VOID_TAGS = frozenset({
        "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr",
    })
    BLOCK_TAGS = frozenset({
        "p", "li", "div", "section", "article", "blockquote", "td", "th", "dd", "dt",
        "h1", "h2", "h3", "h4", "h5", "h6", "summary", "figcaption", "header", "footer",
    })

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, set[str], str]] = []  # (tag, classes, id)
        self.issues: list[LintIssue] = []
        self.formulas: list[tuple[str, bool, str]] = []
        self._math_buf: list[str] | None = None
        self._math_depth = 0
        self._math_display = False
        self._math_loc = ""
        self._cloze_direct_text: list[tuple[int, list[str]]] = []
        self._context_json_buf: list[str] | None = None
        self._in_context_json = False
        self._svg_buf: list[str] | None = None
        self._svg_depth = 0
        self._svg_loc = ""
        self._svg_in_widget_body = False
        self._block_cloze_stack: list[tuple[int, list[str], bool, int]] = []  # (depth, chunks, already_reported, line)
        self._text_idx = 0

    def _active_tags(self) -> set[str]:
        return {item[0] for item in self.stack}

    def _active_classes(self) -> set[str]:
        out: set[str] = set()
        for item in self.stack:
            out.update(item[1])
        return out

    def _append_block_marker(self, token: str) -> None:
        if self._block_cloze_stack:
            self._block_cloze_stack[-1][1].append(token)

    def handle_startendtag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l == "svg" and self._svg_depth == 0:
            attrs = {k.lower(): v for k, v in attrs_list}
            el_id = attrs.get("id") or ""
            loc = f"html.svg#{el_id}" if el_id else f"html.svg@{self.getpos()[0]}"
            raw_svg = re.sub(r"/\s*>$", "></svg>", self.get_starttag_text() or "<svg/>")
            _check_svg_text_bounds(
                raw_svg,
                loc,
                self.issues,
                overflow_severity="warning" if "widget-body" in self._active_classes() else "error",
            )
            return
        if self._svg_depth > 0 and self._svg_buf is not None:
            # Keep self-closing SVG elements valid XML (do NOT emit bogus closing tags like </line>)
            self._svg_buf.append(self.get_starttag_text() or f"<{tag_l}/>")
            return
        super().handle_startendtag(tag, attrs_list)

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attrs = {k.lower(): v for k, v in attrs_list}
        classes = set((attrs.get("class") or "").split())
        el_id = attrs.get("id") or ""

        if tag_l == "script" and el_id == "deck-context-data":
            self._in_context_json = True
            self._context_json_buf = []

        if tag_l == "svg":
            if self._svg_depth == 0:
                self._svg_buf = [self.get_starttag_text() or "<svg>"]
                self._svg_loc = f"html.svg#{el_id}" if el_id else f"html.svg@{self.getpos()[0]}"
                self._svg_in_widget_body = "widget-body" in self._active_classes()
            elif self._svg_buf is not None:
                self._svg_buf.append(self.get_starttag_text() or f"<{tag_l}>")
            self._svg_depth += 1
        elif self._svg_depth > 0 and self._svg_buf is not None:
            self._svg_buf.append(self.get_starttag_text() or f"<{tag_l}>")

        if tag_l == "br":
            self._append_block_marker("\n")
        if tag_l in self.VOID_TAGS:
            return

        if tag_l in self.BLOCK_TAGS:
            self._append_block_marker("\n")

        self.stack.append((tag_l, classes, el_id))

        if ("math-tex" in classes or "math-block" in classes) and self._math_buf is None:
            self._math_buf = []
            self._math_depth = len(self.stack)
            self._math_display = "math-block" in classes
            self._math_loc = f"html.math@{self.getpos()[0]}"
            self._append_block_marker("X")

        if tag_l in ("code", "pre"):
            self._append_block_marker("X")

        if "cloze-chip" in classes or "cloze-inner" in classes:
            self._cloze_direct_text.append((len(self.stack), []))

        if tag_l in self.BLOCK_TAGS and "widget-body" not in self._active_classes():
            self._block_cloze_stack.append((len(self.stack), [], False, self.getpos()[0]))

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()

        if self._svg_depth > 0 and self._svg_buf is not None:
            self._svg_buf.append(f"</{tag_l}>")
            if tag_l == "svg":
                self._svg_depth -= 1
                if self._svg_depth == 0:
                    _check_svg_text_bounds(
                        "".join(self._svg_buf),
                        self._svg_loc,
                        self.issues,
                        overflow_severity="warning" if self._svg_in_widget_body else "error",
                    )
                    self._svg_buf = None
                    self._svg_in_widget_body = False

        if tag_l == "script" and self._in_context_json:
            raw_json = "".join(self._context_json_buf or [])
            try:
                json.loads(raw_json)
            except json.JSONDecodeError as exc:
                self.issues.append(
                    LintIssue(
                        severity="error",
                        rule="html-context-json-invalid",
                        location="html#deck-context-data",
                        message=f"`#deck-context-data` 不是有效 JSON：{exc}",
                        snippet=_clip(raw_json),
                    )
                )
            self._in_context_json = False
            self._context_json_buf = None

        # Pop matching tag
        popped_idx = -1
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag_l:
                popped_idx = i
                break
        if popped_idx < 0:
            return

        new_len = popped_idx
        while self._cloze_direct_text and self._cloze_direct_text[-1][0] > new_len:
            _depth, chunks = self._cloze_direct_text.pop()
            direct = "".join(chunks)
            if "$" in direct:
                probs = _find_unbalanced_delimiters(direct)
                if probs:
                    self.issues.append(
                        LintIssue(
                            severity="error",
                            rule="html-cloze-math-split",
                            location=f"html.cloze@{self.getpos()[0]}",
                            message="挖空标签内部存在未闭合或被撕裂的 `$` / `$$` 定界符（会导致 KaTeX 渲染失败并露出源码）",
                            snippet=_clip(direct),
                        )
                    )

        while self._block_cloze_stack and self._block_cloze_stack[-1][0] > new_len:
            _bdepth, bchunks, reported, bline = self._block_cloze_stack.pop()
            if not reported:
                joined = "".join(bchunks)
                if "==" in joined and LEAKED_CLOZE_RE.search(joined):
                    self.issues.append(
                        LintIssue(
                            severity="error",
                            rule="leaked-cloze",
                            location=f"html.text@{bline}",
                            message="可见正文中检测到成对未解析的 `==...==` 挖空标记",
                            snippet=_clip(joined),
                        )
                    )
            if self._block_cloze_stack:
                self._block_cloze_stack[-1][1].append("\n")

        if self._math_buf is not None and new_len < self._math_depth:
            math_raw = "".join(self._math_buf).strip()
            self._check_math_container(math_raw, self._math_display, self._math_loc)
            self._math_buf = None
            self._math_depth = 0

        del self.stack[new_len:]

    def handle_data(self, data: str) -> None:
        if self._in_context_json and self._context_json_buf is not None:
            self._context_json_buf.append(data)
            return

        if self._svg_depth > 0 and self._svg_buf is not None:
            self._svg_buf.append(html.escape(data, quote=False))
            return

        tags = self._active_tags()
        classes = self._active_classes()

        if "script" in tags or "style" in tags or "textarea" in tags:
            return

        if self._math_buf is not None:
            self._math_buf.append(data)
            return

        # Exempt only .widget-body (NOT entire .custom-widget, so .widget-head/.widget-title/.widget-caption are linted)
        if "code" in tags or "pre" in tags or "widget-body" in classes:
            return

        if self._cloze_direct_text:
            self._cloze_direct_text[-1][1].append(data)

        if not data.strip():
            return

        self._text_idx += 1
        loc = f"html.text@{self.getpos()[0]}"

        _check_control_escapes(data, loc, self.issues)

        if LEAKED_LATEX_CMD_RE.search(data):
            self.issues.append(
                LintIssue(
                    severity="error",
                    rule="html-leaked-latex",
                    location=loc,
                    message="可见正文（非公式容器）中检测到残留的原始 LaTeX 命令",
                    snippet=_clip(data),
                )
            )
        elif BARE_MATH_DOLLAR_RE.search(data):
            # Ignore obvious currency like "$100" handled by regex; catch "$ ... $" / "x $" leaks
            probs = _find_unbalanced_delimiters(data)
            if probs or re.search(r"\$\s*\\", data):
                self.issues.append(
                    LintIssue(
                        severity="error",
                        rule="html-leaked-latex",
                        location=loc,
                        message="可见正文（非公式容器）中检测到裸露或未成对的 `$` 数学定界符",
                        snippet=_clip(data),
                    )
                )

        if LEAKED_BOLD_RE.search(data):
            self.issues.append(
                LintIssue(
                    severity="error",
                    rule="html-leaked-markdown-bold",
                    location=loc,
                    message="可见正文中检测到未解析的 `**` 粗体标记",
                    snippet=_clip(data),
                )
            )

        # Paired `==...==` leaked in prose is an error; a lone `==` (e.g. `a == b`) is ignored
        if LEAKED_CLOZE_RE.search(data):
            self.issues.append(
                LintIssue(
                    severity="error",
                    rule="leaked-cloze",
                    location=loc,
                    message="可见正文中检测到成对未解析的 `==...==` 挖空标记",
                    snippet=_clip(data),
                )
            )
            if self._block_cloze_stack:
                bdepth, bchunks, _rep, bline = self._block_cloze_stack[-1]
                self._block_cloze_stack[-1] = (bdepth, bchunks, True, bline)
        else:
            self._append_block_marker(data)

    def _check_math_container(self, raw: str, display: bool, loc: str) -> None:
        if not raw:
            return
        _check_control_escapes(raw, loc, self.issues)
        for prob in _find_unbalanced_delimiters(raw):
            self.issues.append(
                LintIssue(
                    severity="error",
                    rule="html-math-syntax-error",
                    location=loc,
                    message=prob,
                    snippet=_clip(raw),
                )
            )
        for m in MATH_TOKEN_RE.finditer(raw):
            tok = m.group(0)
            if tok.startswith("$$") and tok.endswith("$$") and len(tok) >= 4:
                body, is_disp = tok[2:-2], True
            elif tok.startswith("$") and tok.endswith("$") and len(tok) >= 2:
                body, is_disp = tok[1:-1], False
            else:
                continue
            _check_math_body(body, is_disp, loc, self.issues, rule="html-math-syntax-error")
            self.formulas.append((body, is_disp, loc))


def lint_html(
    html_text: str,
    *,
    check_katex: bool = True,
    katex_path: str | None = None,
) -> list[LintIssue]:
    """Statically lint a rendered Swipe-Review HTML document."""
    parser = _StudyHtmlLintParser()
    parser.feed(html_text)
    parser.close()
    issues = parser.issues
    if check_katex:
        _run_katex_dry_run(parser.formulas, issues, rule="html-math-syntax-error", katex_path=katex_path)
    else:
        _set_katex_status("skipped:disabled", "已通过 --no-katex 跳过")
    return issues


def format_issues(issues: list[LintIssue], source_label: str = "") -> str:
    if not issues:
        return ""
    lines: list[str] = []
    for item in issues:
        tag = "ERROR" if item.severity == "error" else "WARN"
        fix_hint = " [可自动修复]" if item.fixable else ""
        prefix = f"{source_label} " if source_label else ""
        lines.append(f"[{tag}] {prefix}{item.location} ({item.rule}){fix_hint}: {item.message}")
        if item.snippet:
            lines.append(f"  片段: {item.snippet}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Static schema, math, cloze, SVG, and layout linter for Swipe-Review JSON/HTML files."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="One or more .json or .html files to lint")
    parser.add_argument(
        "--kind",
        choices=["day", "knowledge", "plan", "errors", "summary-map"],
        default=None,
        help="Explicit document kind (otherwise inferred from JSON)",
    )
    parser.add_argument("--fix", action="store_true", help="Auto-fix safe issues in JSON files in place")
    parser.add_argument("--dry-run", action="store_true", help="With --fix, compute fixes without writing to disk")
    parser.add_argument("--diff", action="store_true", help="With --fix, print unified diff of JSON changes")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors (exit code 1)")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    parser.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run check")
    parser.add_argument("--katex-path", default=None, help="Explicit path to local KaTeX module for dry-run")
    parser.add_argument("-v", "--verbose", action="store_true", help="Always print KaTeX dry-run status to stderr")
    args = parser.parse_args(argv)

    all_reports: list[dict[str, Any]] = []
    has_error = False
    has_warning = False

    for path in args.paths:
        if not path.exists():
            issue = LintIssue(severity="error", rule="file-not-found", location=str(path), message="文件不存在")
            all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()], "katex_status": "not-run"})
            has_error = True
            continue

        suffix = path.suffix.lower()
        fixes: list[str] = []
        diff_text = ""
        if suffix == ".json":
            try:
                orig_text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                issue = LintIssue(severity="error", rule="file-read-error", location=str(path), message=f"文件读取或 UTF-8 解码失败：{exc}")
                all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()], "katex_status": "not-run"})
                has_error = True
                continue
            try:
                data = json.loads(orig_text)
            except json.JSONDecodeError as exc:
                issue = LintIssue(severity="error", rule="invalid-json", location=str(path), message=f"JSON 解析失败：{exc}")
                all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()], "katex_status": "not-run"})
                has_error = True
                continue
            if args.fix:
                data, fixes = fix_json_data(data)
                if fixes:
                    new_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                    if args.diff:
                        diff_lines = difflib.unified_diff(
                            orig_text.splitlines(),
                            new_text.splitlines(),
                            fromfile=f"a/{path}",
                            tofile=f"b/{path}",
                            lineterm="",
                        )
                        diff_text = "\n".join(diff_lines)
                    if not args.dry_run:
                        path.write_text(new_text, encoding="utf-8")
            issues = lint_json_data(data, kind=args.kind, check_katex=not args.no_katex, katex_path=args.katex_path)
        else:
            try:
                raw_html = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                issue = LintIssue(severity="error", rule="file-read-error", location=str(path), message=f"文件读取或 UTF-8 解码失败：{exc}")
                all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()], "katex_status": "not-run"})
                has_error = True
                continue
            issues = lint_html(raw_html, check_katex=not args.no_katex, katex_path=args.katex_path)

        katex_status = get_last_katex_status()
        katex_detail = get_last_katex_detail()
        if not args.json:
            should_report_katex = args.verbose or katex_status in ("skipped:no-node", "skipped:no-katex", "timeout", "error")
            if should_report_katex:
                detail_part = f" ({katex_detail})" if katex_detail else ""
                print(f"[katex] {path}: {katex_status}{detail_part}", file=sys.stderr)

        if any(i.severity == "error" for i in issues):
            has_error = True
        if any(i.severity == "warning" for i in issues):
            has_warning = True

        rep_entry: dict[str, Any] = {
            "path": str(path),
            "fixes": fixes,
            "issues": [i.to_dict() for i in issues],
            "katex_status": katex_status,
        }
        if args.diff and diff_text:
            rep_entry["diff"] = diff_text
        all_reports.append(rep_entry)

    if args.json:
        print(
            json.dumps(
                {"ok": not (has_error or (args.strict and has_warning)), "files": all_reports},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        fix_tag = "[FIXED (dry-run)]" if args.dry_run else "[FIXED]"
        for rep in all_reports:
            for fx in rep["fixes"]:
                print(f"{fix_tag} {rep['path']} {fx}")
            if rep.get("diff"):
                print(rep["diff"])
            rep_issues = [LintIssue(**d) for d in rep["issues"]]
            if rep_issues:
                print(format_issues(rep_issues, rep["path"]))
            else:
                print(f"[PASS] {rep['path']}")

    if has_error or (args.strict and has_warning):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
