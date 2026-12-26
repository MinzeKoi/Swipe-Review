"""Shared helpers for the Swipe-Review test suite."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

SCRIPT_TAG_RE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>[\s\S]*?)</script>", re.IGNORECASE)
CTX_DATA_RE = re.compile(
    r'<script[^>]+id="deck-context-data"[^>]*>([\s\S]*?)</script>',
    re.IGNORECASE,
)


def extract_inline_scripts(html_text: str) -> list[str]:
    """Return all non-external, non-JSON inline <script> source blocks."""
    blocks: list[str] = []
    for match in SCRIPT_TAG_RE.finditer(html_text):
        attrs = match.group("attrs")
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        if re.search(r'type\s*=\s*["\']application/json["\']', attrs, re.IGNORECASE):
            continue
        code = match.group("body").strip()
        if code:
            blocks.append(code)
    return blocks


def check_inline_js(html_text: str) -> None:
    """Validate every non-JSON inline <script> block using `node --check` if available."""
    node = shutil.which("node")
    if not node:
        return
    blocks = extract_inline_scripts(html_text)
    assert blocks, "Expected at least one inline JS script block"
    with tempfile.TemporaryDirectory() as tmp:
        for idx, code in enumerate(blocks, start=1):
            js_file = Path(tmp) / f"block_{idx}.js"
            js_file.write_text(code, encoding="utf-8")
            proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
            if proc.returncode != 0:
                raise AssertionError(f"JS syntax error in inline script #{idx}:\n{proc.stderr}")


def run_node_script(script: str, filename: str = "check.js") -> subprocess.CompletedProcess[str] | None:
    """Write JS source to a temp file and run it with `node`; return None if node is unavailable."""
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        js_path = Path(tmp) / filename
        js_path.write_text(script, encoding="utf-8")
        return subprocess.run([node, str(js_path)], capture_output=True, text=True)


def extract_deck_context(html_text: str) -> dict[str, Any]:
    """Parse and return the embedded `#deck-context-data` JSON map from a swipe HTML page."""
    match = CTX_DATA_RE.search(html_text)
    assert match is not None, "Missing #deck-context-data script block"
    return json.loads(match.group(1).replace("<\\/", "</"))


def load_example(name: str) -> dict[str, Any]:
    """Load an example JSON file from `examples/`."""
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def _parse_hex_rgb(hex_val: str) -> tuple[int, int, int]:
    cleaned = hex_val.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(val: int) -> float:
        x = val / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])


def contrast_ratio(hex1: str, hex2: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two hex colors."""
    l1 = _relative_luminance(_parse_hex_rgb(hex1))
    l2 = _relative_luminance(_parse_hex_rgb(hex2))
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
