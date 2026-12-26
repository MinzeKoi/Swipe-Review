"""Single source of truth for math/cloze regexes, brace balancing, and slot helpers."""

from __future__ import annotations

import re

_DISPLAY_MATH_PAT = r"(?<!\\)\$\$(?:\\[\s\S]|(?!\$\$)[^\\])+?\$\$"
_INLINE_MATH_PAT = r"(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+?\$"
_INLINE_CODE_PAT = r"`[^`\n]+?`"
_CLOZE_PAT = r"==[^=\n](?:[^\n]*?[^=\n])??=="

CLOZE_SPAN_RE = re.compile(_CLOZE_PAT)
MATH_OR_CODE_RE = re.compile(f"({_DISPLAY_MATH_PAT}|{_INLINE_MATH_PAT}|{_INLINE_CODE_PAT})")
CLOZE_GUARD_RE = re.compile(
    f"({_INLINE_CODE_PAT}|{_DISPLAY_MATH_PAT}|{_INLINE_MATH_PAT}|{_CLOZE_PAT})"
)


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
