"""Asset loading and safe placeholder substitution for single-file HTML rendering."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


@lru_cache(maxsize=None)
def load_asset(name: str) -> str:
    """Read a UTF-8 static asset from scripts/assets/ (cached in memory)."""
    return (ASSETS_DIR / name).read_text(encoding="utf-8")


def render_template(template: str, mapping: dict[str, str]) -> str:
    """Replace placeholder tokens in a single pass so substituted text is never re-scanned."""
    if not mapping:
        return template
    pattern = re.compile("|".join(re.escape(k) for k in mapping))
    return pattern.sub(lambda m: mapping[m.group(0)], template)
