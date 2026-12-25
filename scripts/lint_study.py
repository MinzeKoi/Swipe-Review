#!/usr/bin/env python3
"""Deterministic static linter & auto-fixer for Swipe-Review JSON and HTML.

Checks (zero third-party dependencies required; optional Node/KaTeX dry-run):
- Cloze/math cross-nesting (e.g., ==$...==$, $==...$==, ==$$...==$$, $$==...$$==)
- Unbalanced or stray $ / $$ math delimiters (ignoring inline code and \\$)
- Lost LaTeX backslash escapes in JSON/JS strings (e.g., \\t+ext, \\f+rac, \\b+egin, \\r+ight, \\n+eq)
- Math syntax checks (balanced braces, \\begin/\\end, \\left/\\right, broken \\frac, lone trailing \\)
- Optional KaTeX dry-run ParseError check when Node + katex package is available
- Widget inline <script> lost-escape check (and optional `node --check`)
- SVG <text> out-of-viewBox warning (Issue #30)
- Dialogue last-bubble non-empty cta warning (Issue #14)
- quick_checks answer index bounds check
- Rendered HTML checks: split cloze/math tags, leaked LaTeX commands, residual ** bold,
  residual == cloze markers, invalid #deck-context-data JSON
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

# Single left-to-right scanner matching already-valid math/cloze wrappers BEFORE cross-nested ones
# so a valid `==$X$== 且 ==$Y$==` can never cross-match `$== 且 $==` across two formulas.
CROSS_TOKEN_RE = re.compile(
    r"(?P<valid_code>`[^`\n]+?`)"
    r"|(?P<valid_outer_disp>==\$\$[^$\n]+?\$\$==)"
    r"|(?P<valid_inner_disp>\$\$==[^$\n]+?==\$\$)"
    r"|(?P<valid_outer_inline>==\$(?!\$)[^$\n]+?\$(?!\$)==)"
    r"|(?P<valid_inner_inline>(?<!\$)\$(?!\$)==[^$\n]+?==\$(?!\$))"
    r"|(?P<cross_disp_open>==\$\$(?P<cd_open_body>[^$\n]+?)==\$\$)"
    r"|(?P<cross_disp_close>\$\$==(?P<cd_close_body>[^$\n]+?)\$\$==)"
    r"|(?P<cross_inline_open>==\$(?!\$)(?P<ci_open_body>[^$\n]+?)==\$(?!\$))"
    r"|(?P<cross_inline_close>(?<!\$)\$(?!\$)==(?P<ci_close_body>[^$\n]+?)\$(?!\$)==)"
)

# Inline code & escaped dollar masking
INLINE_CODE_RE = re.compile(r"`[^`\n]+?`")
CLOZE_SPAN_RE = re.compile(r"==[^=\n](?:[^\n]*?[^=\n])??==")
MATH_TOKEN_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)")

# Lost LaTeX backslash control characters (JSON/JS string escape pitfalls)
CONTROL_ESCAPE_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\x09(extbf|extit|extrm|extsf|exttt|ext|imes|heta|au|an|riangleleft|riangleright|riangle|op|ilde|frac|herefore|iny|hicksim|o)(?![A-Za-z])"), r"\\t\1", r"\t"),
    (re.compile(r"\x0c(rac|orall|lat|rown|ootnotesize)(?![A-Za-z])"), r"\\f\1", r"\f"),
    (re.compile(r"\x08(egin|eta|ar|oldsymbol|inom|ullet|ot|igcup|igcap|igoplus|igotimes|igvee|igwedge|ig|ackslash|oxed|f)(?![A-Za-z])"), r"\\b\1", r"\b"),
    (re.compile(r"\x0d(ight|ho|angle|floor|ceil|m)(?![A-Za-z])"), r"\\r\1", r"\r"),
    (re.compile(r"\x07(lpha|pprox|ngle|rrow|leph|symp)(?![A-Za-z])"), r"\\a\1", r"\a"),
    (re.compile(r"\x0b(ec|arepsilon|arphi|artheta|arrho|dots|ert|dash)(?![A-Za-z])"), r"\\v\1", r"\v"),
]
# \n before math command tokens: only checked inside math delimiters (so real newlines before prose like "eq" don't false-positive)
NEWLINE_MATH_CMD_RE = re.compile(r"\n(eq|e|abla|u|ot|i|mid|eg|earrow|warrow|subseteq|supseteq|leq|geq)(?![A-Za-z])")

# Raw LaTeX commands that should never leak into visible non-math HTML text
LEAKED_LATEX_CMD_RE = re.compile(
    r"\\(?:vec|frac|dfrac|tfrac|cfrac|text|textbf|textit|mathrm|mathcal|mathbb|operatorname|"
    r"neq|leq|geq|approx|equiv|sim|propto|cdot|times|div|pm|mp|iff|implies|to|rightarrow|leftarrow|"
    r"Rightarrow|Leftarrow|Leftrightarrow|lim|int|iint|iiint|oint|sum|prod|sqrt|partial|nabla|"
    r"infty|alpha|beta|gamma|delta|epsilon|varepsilon|theta|vartheta|lambda|mu|nu|xi|pi|rho|sigma|"
    r"tau|phi|varphi|omega|Delta|Sigma|Phi|Omega|begin|end|left|right|hat|bar|tilde|overline|"
    r"underline|boldsymbol|mathbf|sin|cos|tan|cot|sec|csc|ln|log|exp|swipeCloze|htmlClass)"
    r"(?![A-Za-z])"
)

# Standalone leaked $ next to math/punctuation indicators (excludes prices like $100)
BARE_MATH_DOLLAR_RE = re.compile(r"\$\s*(?:\\|[A-Za-z_^{}]|\d+\s*[=+\-*/^<>])|(?:[=+\-*/^<>}\])])\s*\$")

# Markdown bold leak in visible HTML text
LEAKED_BOLD_RE = re.compile(r"\*\*")

# Residual cloze marker in visible HTML text
LEAKED_CLOZE_RE = re.compile(r"==")

# SVG viewBox & <text> attribute extraction
SVG_TAG_RE = re.compile(r"<svg\b([^>]*)>([\s\S]*?)</svg>", re.IGNORECASE)
ATTR_RE = re.compile(r"""\b([A-Za-z_:][A-Za-z0-9_.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
SVG_TEXT_TAG_RE = re.compile(r"<text\b([^>]*)>([\s\S]*?)</text>", re.IGNORECASE)

# Script tag inside widget HTML
SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>([\s\S]*?)</script>", re.IGNORECASE)

# LaTeX environment & brace checks
BEGIN_END_RE = re.compile(r"\\(begin|end)\s*\{([^}]+)\}")
LEFT_RIGHT_RE = re.compile(r"(?<!\\)((?:\\\\)*)(\\(?:left|right))(?![A-Za-z])")
BROKEN_FRAC_RE = re.compile(r"\\[dt]?frac(?![A-Za-z])\s*(?:\{\s*\})?(?!\s*\{|[0-9A-Za-z])")

_KATEX_CHECK_CACHE: dict[str, str | None] = {}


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
    cleaned = text.replace("\x08", "\\b").replace("\x09", "\\t").replace("\x0c", "\\f").replace("\x0d", "\\r").replace("\x07", "\\a").replace("\x0b", "\\v")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"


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


def _fix_control_escapes(text: str) -> tuple[str, int]:
    count = 0
    out = text
    for pattern, repl, _label in CONTROL_ESCAPE_RULES:
        out, n = pattern.subn(repl, out)
        count += n
    return out, count


def _fix_cross_nesting(text: str) -> tuple[str, int]:
    """Deterministically repair cross-nested cloze & math delimiters in a single pass."""
    count = 0

    def _replace(m: re.Match[str]) -> str:
        nonlocal count
        kind = m.lastgroup or ""
        if kind.startswith("valid_"):
            return m.group(0)
        count += 1
        if kind == "cross_disp_open":
            return f"$$=={m.group('cd_open_body')}==$$"
        if kind == "cross_disp_close":
            return f"$$=={m.group('cd_close_body')}==$$"
        if kind == "cross_inline_open":
            return f"==${m.group('ci_open_body')}$=="
        if kind == "cross_inline_close":
            return f"==${m.group('ci_close_body')}$=="
        return m.group(0)

    return CROSS_TOKEN_RE.sub(_replace, text), count


def _preprocess_math_clozes_for_check(math_token: str) -> str:
    if math_token.startswith("$$") and math_token.endswith("$$") and len(math_token) >= 4:
        delim, body = "$$", math_token[2:-2]
    elif math_token.startswith("$") and math_token.endswith("$") and len(math_token) >= 2:
        delim, body = "$", math_token[1:-1]
    else:
        return math_token
    if "==" not in body:
        return math_token

    def rep(m: re.Match[str]) -> str:
        inner = m.group(0)[2:-2].strip()
        if not inner or not _has_balanced_braces(inner):
            return m.group(0)
        return f"{{\\swipeCloze{{{inner}}}}}"

    return f"{delim}{CLOZE_SPAN_RE.sub(rep, body)}{delim}"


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
            issues.append(
                LintIssue(
                    severity="error",
                    rule="cloze-math-cross-nesting",
                    location=location,
                    message=desc_map[kind],
                    snippet=_clip(m.group(0)),
                    fixable=True,
                )
            )
        elif kind.startswith("valid_"):
            matched_spans.append(m.span())

    # Generic fallback: detect any ==...== span containing an odd number of unescaped $
    for m in CLOZE_SPAN_RE.finditer(_strip_code_and_escaped_dollars(text)):
        s, e = m.span()
        if any(s < me and e > ms for ms, me in matched_spans):
            continue
        inner = m.group(0)[2:-2]
        dollar_tokens = re.findall(r"\$\$|\$", inner)
        # Count single $ parity and $$ parity separately
        singles = sum(1 for tok in dollar_tokens if tok == "$")
        doubles = sum(1 for tok in dollar_tokens if tok == "$$")
        if singles % 2 == 1 or doubles % 2 == 1:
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


def _check_math_body(expr: str, display: bool, location: str, issues: list[LintIssue], *, rule: str = "math-syntax-error") -> None:
    stripped = expr.strip()
    if not stripped:
        return

    # Lost \n before LaTeX commands inside math (e.g. \neq -> "\n" + "eq")
    for m in NEWLINE_MATH_CMD_RE.finditer(expr):
        issues.append(
            LintIssue(
                severity="error",
                rule="escaped-latex-control-char",
                location=location,
                message=f"公式内检测到疑似丢失反斜杠的换行转义（\\n{m.group(1)}）",
                snippet=_clip(expr[max(0, m.start() - 10): m.end() + 14]),
                fixable=False,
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

    # Check unresolved broken cloze ==...== inside math (single standalone == like x == y is valid)
    if CLOZE_SPAN_RE.search(expr) and "\\swipeCloze{" not in expr:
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

    # Broken \frac with missing argument
    if BROKEN_FRAC_RE.search(expr):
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
    proc = subprocess.run(
        [node, "-e", "try { console.log(require.resolve('katex')); } catch (_e) {}"],
        capture_output=True,
        text=True,
    )
    resolved = proc.stdout.strip() if proc.returncode == 0 else ""
    _KATEX_CHECK_CACHE[cache_key] = resolved or None
    return _KATEX_CHECK_CACHE[cache_key]


def _run_katex_dry_run(
    formulas: list[tuple[str, bool, str]],
    issues: list[LintIssue],
    *,
    rule: str,
    katex_path: str | None = None,
) -> None:
    """Dry-run KaTeX parse if Node + katex package is available locally."""
    if not formulas:
        return
    node = shutil.which("node")
    katex_mod = _resolve_katex_module(katex_path)
    if not node or not katex_mod:
        return

    payload = json.dumps(
        [{"expr": e, "display": d, "loc": loc} for e, d, loc in formulas],
        ensure_ascii=False,
    )
    js_code = """
const katex = require(process.argv[1]);
const items = JSON.parse(process.argv[2]);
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
        proc = subprocess.run([node, script_path, katex_mod, payload], capture_output=True, text=True)
        if proc.returncode != 0 or not proc.stdout.strip():
            return
        for err in json.loads(proc.stdout):
            issues.append(
                LintIssue(
                    severity="error",
                    rule=rule,
                    location=str(err.get("loc", "")),
                    message=f"KaTeX 解析失败：{err.get('msg', '')}",
                    snippet=_clip(str(err.get("expr", ""))),
                )
            )
    except Exception:
        return
    finally:
        try:
            os.unlink(script_path)
        except OSError:
            pass


def _check_svg_text_bounds(svg_html: str, location: str, issues: list[LintIssue]) -> None:
    if "<svg" not in svg_html.lower():
        return
    for svg_match in SVG_TAG_RE.finditer(svg_html):
        attrs_raw, body = svg_match.group(1), svg_match.group(2)
        attrs = {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)) for m in ATTR_RE.finditer(attrs_raw)}
        vb_raw = attrs.get("viewbox", "").strip()
        if not vb_raw:
            continue
        parts = re.split(r"[\s,]+", vb_raw)
        if len(parts) != 4:
            continue
        try:
            vb_x, vb_y, vb_w, vb_h = (float(p) for p in parts)
        except ValueError:
            continue
        if vb_w <= 0 or vb_h <= 0:
            continue
        max_x, max_y = vb_x + vb_w, vb_y + vb_h
        tol = 2.0
        for txt_match in SVG_TEXT_TAG_RE.finditer(body):
            t_attrs = {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)) for m in ATTR_RE.finditer(txt_match.group(1))}
            x_raw = t_attrs.get("x")
            y_raw = t_attrs.get("y")
            if x_raw is None or y_raw is None:
                continue
            try:
                tx = float(re.split(r"[\s,]+", x_raw.strip())[0])
                ty = float(re.split(r"[\s,]+", y_raw.strip())[0])
            except ValueError:
                continue
            txt_content = html.unescape(re.sub(r"<[^>]+>", "", txt_match.group(2))).strip()
            if tx < vb_x - tol or tx > max_x + tol or ty < vb_y - tol or ty > max_y + tol:
                issues.append(
                    LintIssue(
                        severity="warning",
                        rule="svg-text-overflow",
                        location=location,
                        message=f"SVG 文本坐标 ({tx:g}, {ty:g}) 超出 viewBox ({vb_x:g} {vb_y:g} {vb_w:g} {vb_h:g})，可能被裁剪或溢出边框",
                        snippet=_clip(txt_content or txt_match.group(0)),
                    )
                )


def _check_widget_scripts(widget_html: str, location: str, issues: list[LintIssue]) -> None:
    node = shutil.which("node")
    for idx, m in enumerate(SCRIPT_TAG_RE.finditer(widget_html)):
        code = m.group(1)
        scr_loc = f"{location}.script[{idx}]"
        _check_control_escapes(code, scr_loc, issues, rule="widget-script-escape")
        if node and code.strip():
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                tf.write(code)
                tf_path = tf.name
            try:
                proc = subprocess.run([node, "--check", tf_path], capture_output=True, text=True)
                if proc.returncode != 0:
                    err_line = (proc.stderr or proc.stdout).strip().splitlines()[:2]
                    issues.append(
                        LintIssue(
                            severity="error",
                            rule="widget-script-escape",
                            location=scr_loc,
                            message=f"交互组件内联 JS 语法错误：{' '.join(err_line)}",
                            snippet=_clip(code),
                        )
                    )
            finally:
                try:
                    os.unlink(tf_path)
                except OSError:
                    pass


def _lint_text_field(text: str, location: str, issues: list[LintIssue], formulas: list[tuple[str, bool, str]]) -> None:
    if not text:
        return
    _check_control_escapes(text, location, issues)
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
        _check_math_body(body, display, location, issues)
        formulas.append((body, display, location))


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

    def walk(node: Any, path: str, parent_key: str = "") -> None:
        if isinstance(node, str):
            if parent_key in ("svg", "html"):
                _check_svg_text_bounds(node, path, issues)
                if parent_key == "html":
                    _check_widget_scripts(node, path, issues)
                return
            if parent_key in ("id", "doc_id", "kind", "date", "theme", "palette", "math_input_mode", "cloze_default", "role", "emoji", "type"):
                return
            _lint_text_field(node, path, issues, formulas)
            return

        if isinstance(node, list):
            if parent_key == "dialogue" and node:
                last = node[-1]
                if isinstance(last, dict) and str(last.get("cta") or "").strip():
                    issues.append(
                        LintIssue(
                            severity="warning",
                            rule="dialogue-cta-alignment",
                            location=f"{path}[{len(node) - 1}].cta",
                            message="dialogue 最后一条气泡不应设置非空 `cta`（容易与切页按钮语义冲突）",
                            snippet=_clip(str(last.get("cta"))),
                        )
                    )
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}]", parent_key)
            return

        if isinstance(node, dict):
            if parent_key == "quick_checks":
                options = node.get("options")
                ans = node.get("answer")
                if isinstance(options, list):
                    if not isinstance(ans, int) or isinstance(ans, bool) or ans < 0 or ans >= len(options):
                        issues.append(
                            LintIssue(
                                severity="error",
                                rule="quick-check-answer-range",
                                location=f"{path}.answer",
                                message=f"quick_checks answer={ans!r} 超出 options 有效下标范围 [0, {len(options) - 1}]",
                                snippet=_clip(str(node.get("title") or node.get("id") or "")),
                            )
                        )
            for k, v in node.items():
                if k == "preferences":
                    continue
                child_path = f"{path}.{k}" if path else str(k)
                walk(v, child_path, str(k))

    walk(data, "$")
    if check_katex:
        _run_katex_dry_run(formulas, issues, rule="math-syntax-error", katex_path=katex_path)
    return issues


def fix_json_data(data: Any) -> tuple[Any, list[str]]:
    """Return a deep-copied JSON object with safe deterministic lint fixes applied."""
    fixes: list[str] = []

    def walk(node: Any, path: str, parent_key: str = "") -> Any:
        if isinstance(node, str):
            if parent_key in ("svg", "id", "doc_id", "kind", "date", "theme", "palette", "math_input_mode", "cloze_default", "role", "emoji", "type"):
                return node
            fixed, n_esc = _fix_control_escapes(node)
            if n_esc:
                fixes.append(f"{path}: 修复 {n_esc} 处丢失反斜杠的 LaTeX 控制字符")
            if parent_key != "html":
                fixed, n_cross = _fix_cross_nesting(fixed)
                if n_cross:
                    fixes.append(f"{path}: 修复 {n_cross} 处公式与挖空交叉嵌套定界符")
            return fixed
        if isinstance(node, list):
            return [walk(item, f"{path}[{i}]", parent_key) for i, item in enumerate(node)]
        if isinstance(node, dict):
            return {k: (copy.deepcopy(v) if k == "preferences" else walk(v, f"{path}.{k}" if path else str(k), str(k))) for k, v in node.items()}
        return node

    return walk(data, "$"), fixes


def _has_class(attrs: dict[str, str | None], cls_name: str) -> bool:
    cls_val = attrs.get("class") or ""
    return cls_name in cls_val.split()


class _StudyHtmlLintParser(HTMLParser):
    VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"})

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
        self._text_idx = 0

    def _active_tags(self) -> set[str]:
        return {item[0] for item in self.stack}

    def _active_classes(self) -> set[str]:
        out: set[str] = set()
        for item in self.stack:
            out.update(item[1])
        return out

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
            elif self._svg_buf is not None:
                self._svg_buf.append(self.get_starttag_text() or f"<{tag_l}>")
            self._svg_depth += 1
        elif self._svg_depth > 0 and self._svg_buf is not None:
            self._svg_buf.append(self.get_starttag_text() or f"<{tag_l}>")

        if tag_l in self.VOID_TAGS:
            return

        self.stack.append((tag_l, classes, el_id))

        if ("math-tex" in classes or "math-block" in classes) and self._math_buf is None:
            self._math_buf = []
            self._math_depth = len(self.stack)
            self._math_display = "math-block" in classes
            self._math_loc = f"html.math@{self.getpos()[0]}"

        if "cloze-chip" in classes or "cloze-inner" in classes:
            self._cloze_direct_text.append((len(self.stack), []))

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()

        if self._svg_depth > 0 and self._svg_buf is not None:
            self._svg_buf.append(f"</{tag_l}>")
            if tag_l == "svg":
                self._svg_depth -= 1
                if self._svg_depth == 0:
                    _check_svg_text_bounds("".join(self._svg_buf), self._svg_loc, self.issues)
                    self._svg_buf = None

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

        if "code" in tags or "pre" in tags or "custom-widget" in classes:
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

        if LEAKED_CLOZE_RE.search(data):
            self.issues.append(
                LintIssue(
                    severity="error",
                    rule="html-leaked-cloze-marker",
                    location=loc,
                    message="可见正文中检测到未解析的 `==` 挖空标记",
                    snippet=_clip(data),
                )
            )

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
        description="Static math, cloze, SVG, and layout linter for Swipe-Review JSON/HTML files."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="One or more .json or .html files to lint")
    parser.add_argument("--fix", action="store_true", help="Auto-fix safe issues in JSON files in place")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors (exit code 1)")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    parser.add_argument("--no-katex", action="store_true", help="Skip optional Node/KaTeX dry-run check")
    parser.add_argument("--katex-path", default=None, help="Explicit path to local KaTeX module for dry-run")
    args = parser.parse_args(argv)

    all_reports: list[dict[str, Any]] = []
    has_error = False
    has_warning = False

    for path in args.paths:
        if not path.exists():
            issue = LintIssue(severity="error", rule="file-not-found", location=str(path), message="文件不存在")
            all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()]})
            has_error = True
            continue

        suffix = path.suffix.lower()
        fixes: list[str] = []
        if suffix == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                issue = LintIssue(severity="error", rule="invalid-json", location=str(path), message=f"JSON 解析失败：{exc}")
                all_reports.append({"path": str(path), "fixes": [], "issues": [issue.to_dict()]})
                has_error = True
                continue
            if args.fix:
                data, fixes = fix_json_data(data)
                if fixes:
                    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            issues = lint_json_data(data, check_katex=not args.no_katex, katex_path=args.katex_path)
        else:
            raw_html = path.read_text(encoding="utf-8")
            issues = lint_html(raw_html, check_katex=not args.no_katex, katex_path=args.katex_path)

        if any(i.severity == "error" for i in issues):
            has_error = True
        if any(i.severity == "warning" for i in issues):
            has_warning = True
        all_reports.append({"path": str(path), "fixes": fixes, "issues": [i.to_dict() for i in issues]})

    if args.json:
        print(json.dumps({"ok": not (has_error or (args.strict and has_warning)), "files": all_reports}, ensure_ascii=False, indent=2))
    else:
        for rep in all_reports:
            for fx in rep["fixes"]:
                print(f"[FIXED] {rep['path']} {fx}")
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
