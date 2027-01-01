#!/usr/bin/env python3
"""Swipe-Review v3 card-deck renderer: Left Blackboard + Right Teacher + subtle peeking + Web Audio SFX.

Builds a self-contained single-file HTML page that keeps the active card centered
with subtle tactile peeking strips (~54px desktop) of the previous/next cards at the edges.
Desktop cards use a two-pane split layout:
- Left pane (黑板): dot-grid board for crisp formulas, diagrams/widgets,
  pitfall contrasts, pinned problem statements, and synced board derivations.
- Right pane (老师讲解 / 你的作答与自评): conversational teacher chat stream with emoji
  avatars revealing one beat at a time (synced with left blackboard blocks), per-bubble /
  per-step rescue triggers, instant quick checks, or the full preserved exercise workspace.
"""

from __future__ import annotations

import argparse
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
import render_study_html as base  # noqa: E402

BOLD_PREFIX_RE = re.compile(r"^\*\*([^*]{2,42})\*\*\s*[：:]\s*")
LANDSCAPE_COMPACT_MQ = "(orientation: landscape) and (min-width: 560px) and (max-width: 1024px) and (max-height: 560px)"

SWIPE_CSS = render_template(
    load_asset("swipe_day.css"),
    {"__LANDSCAPE_COMPACT_MQ__": LANDSCAPE_COMPACT_MQ},
)


def _extract_legacy_title(text: str, fallback: str) -> str:
    """Pull a concise title if a legacy paragraph starts with '**标题**：'."""
    stripped = text.strip()
    m = BOLD_PREFIX_RE.match(stripped)
    if m:
        return m.group(1).strip()
    return fallback


def _to_plain_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(v).strip() for v in value if v is not None and str(v).strip())
    return str(value).strip()


def _truncate_preserve_math(text: str, max_len: int = 140) -> str:
    """Truncate text to ~max_len chars without ever slicing inside $...$, $$...$$, or `...`."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_len:
        return cleaned
    out: list[str] = []
    cur_len = 0
    pos = 0
    for m in base.MATH_OR_CODE_RE.finditer(cleaned):
        start, end = m.span()
        if start > pos:
            plain_chunk = cleaned[pos:start]
            if cur_len + len(plain_chunk) >= max_len:
                remain = max(0, max_len - cur_len)
                if remain > 0:
                    out.append(plain_chunk[:remain].rstrip())
                return ("".join(out).rstrip() + "…") if out else cleaned[:max_len].rstrip() + "…"
            out.append(plain_chunk)
            cur_len += len(plain_chunk)
        token = m.group(0)
        if cur_len + len(token) > max_len:
            if cur_len > 0:
                return "".join(out).rstrip() + "…"
            # Entire leading token is math/code: keep whole token if modest, else omit broken slice
            if len(token) <= max_len + 40:
                return token + "…"
            return ""
        out.append(token)
        cur_len += len(token)
        pos = end
    if pos < len(cleaned):
        tail = cleaned[pos:]
        if cur_len + len(tail) > max_len:
            remain = max(0, max_len - cur_len)
            if remain > 0:
                out.append(tail[:remain].rstrip())
            return "".join(out).rstrip() + "…"
        out.append(tail)
    return "".join(out).strip()


def _render_knowledge_chips(raw_ids: Any, knowledge_href: str, *, compact: bool = False) -> str:
    if not raw_ids:
        return ""
    safe_href = base.sanitize_href(knowledge_href)
    items = raw_ids if isinstance(raw_ids, list) else [raw_ids]
    chips: list[str] = []
    cls = "sc-kp-chip" if compact else "mini-tag"
    for item in items:
        kid = str(item or "").strip()
        if not kid:
            continue
        if safe_href:
            chips.append(
                f'<a class="{cls} mini-tag-link" href="{base.esc_attr(safe_href)}#kp-{base.esc_attr(kid)}">'
                f'{html.escape(kid)}</a>'
            )
        else:
            chips.append(f'<span class="{cls}">{html.escape(kid)}</span>')
    return "".join(chips)


def _normalize_boolean_answer(raw: Any) -> int:
    if isinstance(raw, bool):
        return 0 if raw else 1
    if isinstance(raw, int):
        return 0 if raw == 0 else 1
    s = str(raw or "").strip().lower()
    if s in ("true", "t", "yes", "y", "0", "a", "正确", "对", "是"):
        return 0
    if s in ("false", "f", "no", "n", "1", "b", "错误", "错", "否"):
        return 1
    return 0


def _normalize_role_cls(role: str | None) -> str:
    r = (role or "teacher").strip().lower()
    if r in ("student", "tip", "warn"):
        return r
    return "teacher"


def _pick_dialogue_emoji(
    role: str,
    text: str,
    idx: int,
    *,
    card_kind: str = "",
    explicit: str = "",
) -> str:
    """Choose a reusable, expressive emoji avatar for each chat bubble (never '师'/'我')."""
    if explicit and explicit.strip():
        return html.escape(explicit.strip())
    if role == "student":
        return "🤔" if ("?" in text or "？" in text) else "🙋"
    if role == "warn":
        return ["🚨", "⚠️"][(idx - 1) % 2]
    if role == "tip":
        return ["💡", "✨", "📌"][(idx - 1) % 3]

    # teacher role: adapt by card kind then lightweight keyword cues
    if card_kind == "intro":
        return ["👋", "🗺️", "🚀"][(idx - 1) % 3]
    if card_kind == "pitfall":
        return ["⚠️", "🚨", "🛡️"][(idx - 1) % 3]
    if card_kind == "quick_check":
        return "⚡"
    if card_kind == "widget":
        return ["🎛️", "👀", "💡"][(idx - 1) % 3]
    if card_kind == "review":
        return "🎉"

    if any(k in text for k in ("为什么", "为啥", "怎么想", "问题")):
        return "🤔"
    if any(k in text for k in ("踩坑", "容易错", "丢分", "千万别", "注意", "别急着", "坑")):
        return "⚠️"
    if any(k in text for k in ("口诀", "记住", "铁律", "一句话", "秘诀", "关键")):
        return "📌"
    if any(k in text for k in ("打个比方", "好比", "就像", "直觉", "想象")):
        return "💡"
    if any(k in text for k in ("推导", "代入", "求导", "约掉", "计算", "第一步", "第二步", "第三步")):
        return "✍️"
    if any(k in text for k in ("总结", "搞定", "完美", "恭喜", "收工")):
        return "🎯"

    return ["💬", "💡", "✍️", "🎯", "✨"][(idx - 1) % 5]


def _normalize_dialogue(raw: Any) -> list[dict[str, Any]]:
    """Normalize dialogue entries into dicts with role/text/cta/board_step/plain/emoji."""
    out: list[dict[str, Any]] = []
    if not raw:
        return out
    items = raw if isinstance(raw, list) else [raw]
    for item in items:
        if isinstance(item, dict):
            txt = _to_plain_text(item.get("text") or item.get("body") or item.get("content"))
            if not txt:
                continue
            out.append({
                "role": str(item.get("role") or "teacher"),
                "text": txt,
                "cta": str(item.get("cta") or "").strip(),
                "board_step": int(item["board_step"]) if item.get("board_step") is not None else None,
                "plain": _to_plain_text(item.get("plain")),
                "emoji": str(item.get("emoji") or item.get("avatar") or "").strip(),
            })
        else:
            txt = str(item).strip()
            if txt:
                out.append({"role": "teacher", "text": txt, "cta": "", "board_step": None, "plain": "", "emoji": ""})
    return out


def _normalize_board_blocks(raw: Any) -> list[dict[str, Any]]:
    """Normalize board entries into dicts with label/content/step."""
    out: list[dict[str, Any]] = []
    if not raw:
        return out
    items = raw if isinstance(raw, list) else [raw]
    for item in items:
        if isinstance(item, dict):
            content = _to_plain_text(item.get("content") or item.get("body") or item.get("text"))
            b_diagrams = base._collect_diagrams(item)
            if not content and not b_diagrams:
                continue
            out.append({
                "label": str(item.get("label") or "").strip(),
                "content": content,
                "step": int(item["step"]) if item.get("step") is not None else None,
                "accent": bool(item.get("accent", False)),
                "diagrams": b_diagrams,
            })
        else:
            content = str(item).strip()
            if content:
                out.append({"label": "", "content": content, "step": None, "accent": False})
    return out


def _render_card_head(
    idx: int,
    total: int,
    card: dict[str, Any],
    *,
    has_clozes: bool = False,
    knowledge_href: str = "",
) -> str:
    kind = card["kind"]
    kind_label = card["kind_label"]
    unit_label = card.get("unit_short", "")
    tools = []
    if has_clozes:
        tools.append(
            '<button type="button" class="sc-mini-btn card-cloze-toggle" '
            'data-revealed-all="false" aria-pressed="false">揭晓全部挖空</button>'
        )
    if kind in ("concept", "pitfall", "quick_check", "widget", "example"):
        tools.append(
            f'<button type="button" class="sc-mini-btn card-note-toggle" '
            f'data-card-id="{base.esc_attr(card["id"])}" '
            f'aria-expanded="false" aria-controls="note-panel-{base.esc_attr(card["id"])}">📝 速记</button>'
        )
    if kind != "intro" and kind != "review":
        tools.append(
            f'<button type="button" class="sc-mini-btn card-star-btn" '
            f'data-star-card="{base.esc_attr(card["id"])}" '
            f'aria-pressed="false" title="标星为薄弱卡（快捷键 S）">☆ 标星</button>'
        )
    unit_pill = f'<span class="pill pill-subtle">{html.escape(unit_label)}</span>' if unit_label else ""
    kp_chips = _render_knowledge_chips(card.get("knowledge_ids"), knowledge_href, compact=True)
    tools_html = f'<div class="sc-head-tools">{"".join(tools)}</div>' if tools else ""
    return (
        f'<div class="sc-head">'
        f'<div class="sc-meta">'
        f'<span class="sc-index">{idx:02d} / {total:02d}</span>'
        f'<span class="sc-kind sc-kind-{base.esc_attr(kind)}">{html.escape(kind_label)}</span>'
        f'{unit_pill}'
        f'{kp_chips}'
        f'<span class="sc-stuck-tag" data-stuck-badge="{base.esc_attr(card["id"])}" hidden>待追问</span>'
        f'</div>'
        f'{tools_html}'
        f'</div>'
    )


def _render_plain_fold(plain: str, analogy: str = "") -> str:
    if not plain and not analogy:
        return ""
    parts = []
    if plain:
        parts.append(f'<div>{base.render_rich_block(plain)}</div>')
    if analogy:
        parts.append(f'<div class="analogy-line"><strong>直觉类比：</strong>{base.render_inline(analogy)}</div>')
    return (
        '<details class="plain-fold">'
        '<summary>' + base.render_ui_icon("bulb", 14) + '<span>再看一遍大白话 / 直觉解释</span></summary>'
        f'<div class="plain-fold-body">{"".join(parts)}</div>'
        '</details>'
    )


def _render_board_blocks_html(blocks: list[dict[str, Any]], *, has_sync_steps: bool = False) -> str:
    parts = []
    if has_sync_steps:
        parts.append('<div class="board-wait-hint">板书会跟着右边老师的讲解一步步写出来，先点右侧按钮开讲吧 →</div>')
    for idx, b in enumerate(blocks, start=1):
        cls = "board-block"
        if b.get("accent") or (idx == 1 and not b.get("step")):
            cls += " is-accent"
        step_attr = f' data-board-step="{b["step"]}"' if b.get("step") is not None else ""
        label_html = f'<div class="board-block-label">{html.escape(b["label"])}</div>' if b.get("label") else ""
        body_html = f'<div class="sc-body">{base.render_rich_block(b["content"])}</div>' if b.get("content") else ""
        diag_html = base.render_diagrams(b.get("diagrams"), default_open=True, default_title="示意图")
        parts.append(
            f'<div class="{cls}"{step_attr}>'
            f'{label_html}'
            f'{body_html}'
            f'{diag_html}'
            f'</div>'
        )
    return f'<div class="board-stack">{"".join(parts)}</div>'


def _render_dialogue_pane(
    card_id: str,
    bubbles: list[dict[str, Any]],
    *,
    pane_title: str = "老师讲解",
    card_kind: str = "",
    progressive: bool = True,
    initial_shown: int = 1,
    show_stuck_btn: bool = True,
    extra_footer: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    """Render the right chat pane and return (html, serialized_bubbles_ctx)."""
    total_b = len(bubbles)
    is_prog = progressive and total_b > 1
    expand_btn = (
        '<button type="button" class="sc-mini-btn chat-expand-all-btn">展开本页全部</button>'
        if is_prog
        else ""
    )
    msg_parts = []
    ctx_bubbles: list[dict[str, Any]] = []
    for idx, b in enumerate(bubbles, start=1):
        role_cls = _normalize_role_cls(b.get("role"))
        txt = b["text"]
        avatar = _pick_dialogue_emoji(role_cls, txt, idx, card_kind=card_kind, explicit=b.get("emoji", ""))
        b_step = b.get("board_step")
        b_cta = b.get("cta", "")
        b_plain = b.get("plain", "")
        b_ctx_entry: dict[str, Any] = {
            "num": idx,
            "role": role_cls,
            "text": txt,
            "plain": b_plain,
            "boardStep": b_step,
        }
        if b_plain:
            b_ctx_entry["plainHtml"] = base.render_rich_block(b_plain)
        ctx_bubbles.append(b_ctx_entry)
        beat_attr = f' data-beat-idx="{idx}"' if is_prog else ""
        step_attr = f' data-sync-step="{b_step}"' if b_step is not None else ""
        cta_attr = f' data-cta="{base.esc_attr(b_cta)}"' if b_cta else ""
        foot_tools = []
        if b_step is not None:
            foot_tools.append(f'<span class="bubble-step-tag">对应黑板 · 第 {b_step} 块</span>')
        if show_stuck_btn and role_cls != "student":
            foot_tools.append(
                f'<button type="button" class="bubble-stuck-btn" data-sfx="warn" '
                f'data-card-id="{base.esc_attr(card_id)}" data-bubble-idx="{idx}">? 没懂这句</button>'
            )
        foot_html = f'<div class="chat-bubble-foot">{"".join(foot_tools)}</div>' if foot_tools else ""
        msg_parts.append(
            f'<div class="chat-msg is-{role_cls}"{beat_attr}{step_attr}{cta_attr}>'
            f'<div class="chat-avatar" aria-hidden="true">{avatar}</div>'
            f'<div class="chat-bubble-wrap">'
            f'<div class="chat-bubble">{base.render_rich_block(txt)}</div>'
            f'{foot_html}'
            f'</div></div>'
        )

    controls_html = ""
    if is_prog:
        init_idx = min(max(initial_shown, 1), total_b)
        init_cta = (bubbles[init_idx - 1].get("cta") or "").strip() if init_idx >= 1 else ""
        init_label = (
            f"{init_cta} ({initial_shown}/{total_b})"
            if init_cta
            else f"继续听讲 ({initial_shown}/{total_b}) ↓"
        )
        controls_html = (
            f'<div class="chat-controls">'
            f'<button type="button" class="sc-mini-btn chat-prev-btn" hidden title="撤回一步（Shift+Space）">↑ 撤回一步</button>'
            f'<button type="button" class="chat-next-btn" data-total="{total_b}" data-initial="{initial_shown}">{html.escape(init_label)}</button>'
            f'<button type="button" class="chat-done-hint" hidden>本页讲完啦，切下一张 →</button>'
            f'</div>'
        )

    pane_html = (
        f'<div class="chat-pane" data-progressive="{"true" if is_prog else "false"}" data-initial-shown="{initial_shown}">'
        f'<div class="pane-bar"><span class="pane-label pane-label-chat">{html.escape(pane_title)}</span>{expand_btn}</div>'
        f'<div class="chat-stream">{"".join(msg_parts)}</div>'
        f'{controls_html}'
        f'{extra_footer}'
        f'</div>'
    )
    return pane_html, ctx_bubbles


def _render_mobile_pane_bar(chat_tab_label: str = "老师讲解", *, show_next: bool = False) -> str:
    next_btn = (
        '<button type="button" class="mobile-pane-next-btn" data-mobile-next-beat hidden>继续听讲 ↓</button>'
        if show_next
        else ""
    )
    return (
        '<div class="mobile-pane-bar" role="toolbar" aria-label="黑板与讲解快速切换">'
        '<div class="mobile-pane-tabs">'
        '<button type="button" class="mobile-pane-btn active" data-pane-jump="board" aria-pressed="true">黑板</button>'
        f'<button type="button" class="mobile-pane-btn" data-pane-jump="chat" aria-pressed="false">{html.escape(chat_tab_label)}</button>'
        '</div>'
        f'{next_btn}'
        '</div>'
    )


def _render_split(
    board_label: str,
    board_inner: str,
    chat_html: str,
    *,
    chat_tab_label: str = "老师讲解",
    has_progressive: bool = False,
) -> str:
    return (
        '<div class="card-split">'
        f'{_render_mobile_pane_bar(chat_tab_label, show_next=has_progressive)}'
        '<div class="board-pane">'
        f'<div class="pane-bar"><span class="pane-label">{html.escape(board_label)}</span></div>'
        f'{board_inner}'
        '</div>'
        f'{chat_html}'
        '</div>'
    )


def _render_exercise_split(ex: dict[str, Any], prefix: str) -> str:
    """Two-pane exercise card preserving 100% of render_exercise_card semantics."""
    ex_id = str(ex.get("id") or prefix)
    raw_ex_type = str(ex.get("ex_type") or ex.get("category") or ex.get("type") or "").strip()
    ex_type = raw_ex_type if raw_ex_type and raw_ex_type.lower() != "exercise" else "练习"
    ex_src = str(ex.get("source") or "")
    hints = ex.get("hints") or ex.get("hint") or []
    if isinstance(hints, str):
        hints = [hints]

    hint_blocks = [
        f'<details class="fold-sub"><summary>提示 {idx}</summary>'
        f'<div class="fold-body">{base.render_rich_block(h)}</div></details>'
        for idx, h in enumerate(hints, start=1)
    ]
    sol_html = base.render_rich_block(ex.get("solution"))
    prompt_diagrams_html = base.render_diagrams(
        base._collect_diagrams(ex, "diagram", "diagrams"),
        default_open=False,
        default_title="题干示意图",
    )
    sol_diagrams_html = base.render_diagrams(
        base._collect_diagrams(ex, "solution_diagram", "solution_diagrams"),
        default_open=True,
        default_title="解答示意图",
    )
    sol_body = f"{sol_html}{sol_diagrams_html}"
    comp_html = (
        f'<div class="ex-compare"><strong>变式对照：</strong>{base.render_inline(str(ex["comparison"]))}</div>'
        if ex.get("comparison")
        else ""
    )
    eval_parts = []
    for lbl in base.EXERCISE_EVAL_OPTIONS:
        if lbl == "与答案解法不一样/不确定对错":
            eval_parts.append(
                f'<button type="button" class="eval-btn" data-eval="{base.esc_attr(lbl)}" '
                f'title="{base.esc_attr(lbl)}" aria-label="{base.esc_attr(lbl)}" aria-pressed="false">另解待核对</button>'
            )
        else:
            eval_parts.append(
                f'<button type="button" class="eval-btn" data-eval="{base.esc_attr(lbl)}" aria-pressed="false">{html.escape(lbl)}</button>'
            )
    eval_btns = "".join(eval_parts)
    src_pill = f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else ""
    sol_fold = (
        f'<details class="fold-sub solution-fold"><summary>展开逐步解析与答案</summary>'
        f'<div class="fold-body">{sol_body}</div></details>'
        if sol_body
        else ""
    )

    return f"""
<article class="exercise-card card-split" data-ex-id="{base.esc_attr(ex_id)}">
  {_render_mobile_pane_bar("你的作答", show_next=False)}
  <div class="board-pane">
    <div class="pane-bar"><span class="pane-label">黑板 · 实战原题与提示</span></div>
    <div class="ex-title-wrap" style="margin-bottom:10px;">
      <span class="badge-id">{html.escape(ex_id)}</span>
      <span class="pill">{html.escape(ex_type)}</span>
      {src_pill}
      <span class="ex-eval-badge" data-eval-badge="{base.esc_attr(ex_id)}" hidden></span>
    </div>
    <div class="ex-prompt board-block is-accent sc-body">{base.render_rich_block(ex.get("prompt") or ex.get("problem"))}</div>
    {prompt_diagrams_html}
    {comp_html}
    <div class="ex-folds" style="margin-top:12px;">
      {"".join(hint_blocks)}
      {sol_fold}
    </div>
  </div>
  <div class="chat-pane exercise-work-pane">
    <div class="pane-bar"><span class="pane-label pane-label-chat">你的作答与自评</span></div>
    <div class="scratch-wrap">
      <div class="answer-mode-bar" role="group" aria-label="作答方式">
        <span class="answer-mode-label">作答方式：</span>
        <button type="button" class="mode-btn active" data-mode="typst" aria-pressed="true">Typst 输入</button>
        <button type="button" class="mode-btn" data-mode="latex" aria-pressed="false">LaTeX 输入</button>
        <button type="button" class="mode-btn" data-mode="image" aria-pressed="false">答案在图片上</button>
      </div>
      <div class="typst-pane">
        <textarea class="scratch-input" rows="8" placeholder="在这里写下作答与步骤（自动本地保存；输入 $$...$$ 或 $...$ 可直接写 Typst 公式并在下方实时预览）…"></textarea>
        <div class="scratch-preview" hidden>
          <div class="scratch-preview-label">Typst 公式预览</div>
          <div class="scratch-preview-body"></div>
        </div>
      </div>
      <div class="image-answer-placeholder" hidden>
        <div class="image-placeholder-badge">答案在图片上 · {html.escape(ex_id)}</div>
        <div class="image-placeholder-hint">本题已留空占位。可在下方贴入本题手写图片（仅存本页内存，不上传），也可以先在纸上标好题号，待全部练习完成后统一拍一张总的照片一并发送。</div>
        <div class="image-upload-actions">
          <button type="button" class="sc-mini-btn img-upload-btn" data-ex-id="{base.esc_attr(ex_id)}">{base.render_ui_icon("camera", 14)}<span>选择本地图片</span></button>
          <input type="file" class="img-upload-input" accept="image/*" multiple hidden>
          <span class="img-paste-hint">或按 Ctrl/Cmd+V 粘贴截图</span>
        </div>
        <div class="img-preview-grid" hidden></div>
      </div>
    </div>
    <details class="scratchpad-fold">
      <summary>{base.render_ui_icon("note", 14)}<span>草稿板（手写演算，可存为本题图片）</span></summary>
      <div class="scratchpad-body">
        <div class="scratchpad-toolbar" role="toolbar" aria-label="草稿板工具">
          <button type="button" class="sc-mini-btn sp-tool-btn active" data-sp-tool="pen-dark" aria-pressed="true">黑笔</button>
          <button type="button" class="sc-mini-btn sp-tool-btn" data-sp-tool="pen-red" aria-pressed="false">红笔</button>
          <button type="button" class="sc-mini-btn sp-tool-btn" data-sp-tool="eraser" aria-pressed="false">橡皮</button>
          <button type="button" class="sc-mini-btn sp-clear-btn">清空</button>
          <button type="button" class="sc-mini-btn sp-save-img-btn">存为本题图片</button>
        </div>
        <canvas class="scratchpad-canvas" width="680" height="320" data-no-swipe aria-label="手写草稿板"></canvas>
      </div>
    </details>
    <div class="ex-eval-block">
      <div class="ex-eval-label">完成核对后自评</div>
      <div class="eval-group" role="group" aria-label="作答自评">{eval_btns}</div>
    </div>
    <p class="muted" style="margin:6px 0 0;font-size:0.82rem;">先在草稿纸或上方写完，实在卡住了再去左边黑板点开「提示」逐条看；核对完记得点下方自评标签。</p>
  </div>
</article>
"""


def build_deck_cards(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Compile daily lesson JSON (v3 Left-Blackboard + Right-Chat or legacy) into ordered swipe cards."""
    cards: list[dict[str, Any]] = []
    context_map: dict[str, dict[str, Any]] = {}
    lesson_title = str(data.get("title") or "每日课程")
    knowledge_href = base._get_knowledge_href(data)
    doc_nav_html = base.render_doc_nav("day", data)

    seen_card_ids: set[str] = set()
    seen_unit_ids: set[str] = set()
    seen_qc_ids: set[str] = set()
    seen_ex_ids: set[str] = set()
    seen_example_ids: set[str] = set()

    def alloc_card_id(raw_id: str) -> str:
        return base._dedupe_id(raw_id, f"card-{len(seen_card_ids) + 1}", seen_card_ids)

    def register(
        card_id: str,
        kind: str,
        kind_label: str,
        title: str,
        split_html: str,
        *,
        unit_id: str = "INTRO",
        unit_title: str = "课程导览",
        unit_short: str = "",
        raw_text: str = "",
        plain: str = "",
        analogy: str = "",
        steps_ctx: list[dict[str, Any]] | None = None,
        bubbles_ctx: list[dict[str, Any]] | None = None,
        quiz_mode: str = "",
        quiz_answer: int | None = None,
        quiz_answers: list[int] | None = None,
        quiz_accept: list[str] | None = None,
        quiz_options: list[str] | None = None,
        quiz_title: str = "",
        ex_id: str = "",
        ex_source: str = "",
        ex_solution: str = "",
        knowledge_ids: Any = None,
        preallocated: bool = False,
    ) -> None:
        unique_card_id = card_id if preallocated else alloc_card_id(card_id)
        prev_card = cards[-1] if cards else None
        prev_ctx = context_map.get(prev_card["id"], {}) if prev_card else {}
        prev_summary = ""
        if prev_ctx.get("rawText"):
            prev_summary = _truncate_preserve_math(prev_ctx["rawText"], 140)
        detected_clozes = ('class="cloze-chip"' in split_html) or ('\\swipeCloze{' in split_html)
        cards.append({
            "id": unique_card_id,
            "kind": kind,
            "kind_label": kind_label,
            "title": title,
            "html": split_html,
            "unit_id": unit_id,
            "unit_title": unit_title,
            "unit_short": unit_short,
            "has_clozes": detected_clozes,
            "knowledge_ids": knowledge_ids,
        })
        plain_clean = plain.strip()
        analogy_clean = analogy.strip()
        ctx: dict[str, Any] = {
            "id": unique_card_id,
            "lessonTitle": lesson_title,
            "kind": kind,
            "kindLabel": kind_label,
            "unitTitle": unit_title,
            "title": title,
            "rawText": raw_text.strip(),
            "plain": plain_clean,
            "analogy": analogy_clean,
            "prevTitle": prev_card["title"] if prev_card else "",
            "prevSummary": prev_summary,
        }
        if plain_clean:
            ctx["plainHtml"] = base.render_rich_block(plain_clean)
        if analogy_clean:
            ctx["analogyHtml"] = base.render_inline(analogy_clean)
        if steps_ctx is not None:
            ctx["steps"] = steps_ctx
        if bubbles_ctx:
            ctx["bubbles"] = bubbles_ctx
        if quiz_mode:
            ctx["quizMode"] = quiz_mode
            ctx["quizTitle"] = quiz_title or title
        if quiz_answer is not None:
            ctx["quizAnswer"] = quiz_answer
            ctx["quizTitle"] = quiz_title or title
        if quiz_answers is not None:
            ctx["quizAnswers"] = quiz_answers
        if quiz_accept is not None:
            ctx["quizAccept"] = quiz_accept
        if quiz_options is not None:
            ctx["quizOptions"] = quiz_options
        if ex_id:
            ctx["exId"] = ex_id
        if ex_source:
            ctx["exSource"] = ex_source
        if ex_solution:
            ctx["exSolution"] = ex_solution
        context_map[unique_card_id] = ctx

    # 1. Intro card
    pills = []
    for key, cls in [("date", "pill"), ("mode", "pill pill-accent"), ("duration", "pill")]:
        if data.get(key):
            pills.append(f'<span class="{cls}">{html.escape(str(data[key]))}</span>')
    goals = data.get("goals") or []
    if isinstance(goals, str):
        goals = [goals]
    goals_li = "".join(f"<li>{base.render_inline(str(g))}</li>" for g in goals if g is not None and str(g).strip())
    prereqs = data.get("prerequisites") or []
    if isinstance(prereqs, str):
        prereqs = [prereqs]
    prereq_tags = "".join(
        f'<span class="mini-tag">{base.render_inline(str(p))}</span>'
        for p in prereqs
        if p is not None and str(p).strip()
    )
    intro_kp_tags = _render_knowledge_chips(data.get("knowledge_ids"), knowledge_href, compact=False)
    map_cfg = data.get("map")
    map_html = ""
    if isinstance(map_cfg, dict) and (map_cfg.get("steps") or []):
        steps_nodes = "".join(
            f'<div class="path-node"><div class="path-num">{i+1:02d}</div>'
            f'<div class="path-title">{base.render_inline(str(s.get("title") or ""))}</div>'
            f'<div class="path-detail">{base.render_inline(str(s.get("detail") or ""))}</div></div>'
            for i, s in enumerate(map_cfg.get("steps") or [])
            if isinstance(s, dict)
        )
        map_title = html.escape(str(map_cfg.get("title") or "今天怎么一步步学"))
        if steps_nodes:
            map_html = f'<div class="intro-map-wrap"><h2 class="intro-map-heading">{map_title}</h2><div class="path-grid">{steps_nodes}</div></div>'

    criteria_html = base.render_completion_criteria(data.get("completion_criteria"), label="完成标志：")
    criteria_block = f'<div class="callout intro-criteria">{criteria_html}</div>' if criteria_html else ""
    intro_board = (
        (f'<div class="swipe-intro-doc-nav">{doc_nav_html}</div>' if doc_nav_html else "")
        + f'<div class="intro-meta-row">{"".join(pills)}</div>'
        + f'<h1 class="intro-title">{base.render_inline(lesson_title)}</h1>'
        + (f'<div class="tag-row" style="margin:6px 0 8px;"><span class="k">关联知识点：</span>{intro_kp_tags}</div>' if intro_kp_tags else "")
        + (f'<div class="intro-goals"><h2 class="intro-goals-heading">今天搞定这几件事</h2><ul>{goals_li}</ul></div>' if goals_li else "")
        + map_html
        + (f'<div class="tag-row" style="margin-top:12px;"><span class="k">提前备好：</span>{prereq_tags}</div>' if prereq_tags else "")
    )
    intro_bubbles = _normalize_dialogue(data.get("intro_dialogue"))
    if not intro_bubbles:
        intro_bubbles = [
            {"role": "teacher", "text": f"嗨，今天咱们一块儿把《{lesson_title}》刷顺！左边黑板放公式、原题和板书，右边我就用聊天的方式一步步带你过。", "cta": "", "board_step": None, "plain": "", "emoji": "👋"},
        ]
        if goals:
            intro_bubbles.append({
                "role": "teacher",
                "text": "不用一口气看一大段：每张卡只搞定一个小点。哪里卡住了直接点「? 没懂这句」或者底部「没听懂」，我会给你大白话解释，或者帮你一键打包问题去追问。",
                "cta": "",
                "board_step": None,
                "plain": "",
                "emoji": "🚀",
            })
    intro_tips = (
        criteria_block
        + '<div class="intro-tips">'
        '<span>点击左右细边切卡</span>'
        '<span><kbd>←</kbd><kbd>→</kbd> 翻页</span>'
        '<span><kbd>Space</kbd> 继续听讲 / 揭晓挖空</span>'
        '<span><kbd>U</kbd> 没听懂</span>'
        '<span><kbd>?</kbd> 全部快捷键</span>'
        '</div>'
        '<div style="margin-top:4px;"><button type="button" class="intro-start-btn" id="intro-start-btn">准备好了，开始第一张 →</button></div>'
    )
    intro_chat, intro_bctx = _render_dialogue_pane(
        "card-intro",
        intro_bubbles,
        pane_title="老师开场",
        card_kind="intro",
        progressive=False,
        initial_shown=len(intro_bubbles),
        show_stuck_btn=False,
        extra_footer=intro_tips,
    )
    register(
        "card-intro",
        "intro",
        "今日导览",
        lesson_title,
        _render_split("黑板 · 今日路线", intro_board, intro_chat, chat_tab_label="老师开场"),
        unit_id="INTRO",
        unit_title="课程导览",
        unit_short="",
        raw_text=_to_plain_text(goals),
        bubbles_ctx=intro_bctx,
    )

    for w_idx, w in enumerate(data.get("widgets") or [], start=1):
        if w is None:
            continue
        w_title = str(w.get("title") or f"交互实验 {w_idx}") if isinstance(w, dict) else f"交互实验 {w_idx}"
        w_cap = str(w.get("caption") or "") if isinstance(w, dict) else ""
        w_plain = _to_plain_text(w.get("plain")) if isinstance(w, dict) else ""
        w_dialogue = _normalize_dialogue(w.get("dialogue")) if isinstance(w, dict) else []
        if not w_dialogue:
            if w_cap:
                w_dialogue.append({"role": "teacher", "text": f"先动手试试左边黑板上的滑块！{w_cap}", "cta": "", "board_step": None, "plain": "", "emoji": "🎛️"})
            if w_plain:
                w_dialogue.append({"role": "tip", "text": w_plain, "cta": "", "board_step": None, "plain": "", "emoji": "💡"})
            if not w_dialogue:
                w_dialogue.append({"role": "teacher", "text": "拖动左边黑板上的控件，看看图像和数字是怎么跟着变化的。", "cta": "", "board_step": None, "plain": "", "emoji": "👀"})
        w_card_id = f"card-top-widget-{w_idx}"
        w_chat, w_bctx = _render_dialogue_pane(
            w_card_id,
            w_dialogue,
            pane_title="老师带你玩图",
            card_kind="widget",
            progressive=len(w_dialogue) > 1,
            initial_shown=1,
        )
        w_board = f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>' + base.render_widgets([w])
        register(
            w_card_id,
            "widget",
            "交互实验",
            w_title,
            _render_split("黑板 · 动手实验", w_board, w_chat, has_progressive=len(w_dialogue) > 1),
            unit_id="INTRO",
            unit_title="课程导览",
            unit_short="实验",
            raw_text=f"{w_title}\n{w_cap}",
            plain=w_plain,
            bubbles_ctx=w_bctx,
        )

    # 2. Units (supports default order, optional `cards` interleaved list, and optional `sequence`)
    for u_idx, u in enumerate(data.get("units") or [], start=1):
        if not isinstance(u, dict):
            continue
        uid = base._dedupe_id(u.get("id"), f"U{u_idx}", seen_unit_ids)
        utitle = str(u.get("title") or f"单元 {u_idx}")
        ushort = f"单元 {u_idx}"
        unit_kps = u.get("knowledge_ids")

        def add_concept_card(item: Any, e_idx: int) -> None:
            if item is None:
                return
            raw_cid = str(item.get("card_id") or item.get("id") or "").strip() if isinstance(item, dict) else ""
            card_id = alloc_card_id(raw_cid if raw_cid.startswith("card-") else (f"card-{raw_cid}" if raw_cid else f"card-{uid}-concept-{e_idx}"))
            item_kps = (item.get("knowledge_ids") if isinstance(item, dict) else None) or unit_kps
            if isinstance(item, dict):
                c_title = str(item.get("title") or f"{ushort} · 核心概念 {e_idx}")
                c_plain = _to_plain_text(item.get("plain"))
                c_analogy = _to_plain_text(item.get("analogy"))
                c_takeaway = _to_plain_text(item.get("takeaway"))
                board_blocks = _normalize_board_blocks(item.get("board"))
                if not board_blocks:
                    body_fallback = _to_plain_text(item.get("body") or item.get("content") or item.get("text"))
                    if body_fallback:
                        board_blocks = [{"label": "板书要点", "content": body_fallback, "step": None, "accent": True}]
                dialogue_list = _normalize_dialogue(item.get("dialogue") or item.get("talk"))
                if not dialogue_list:
                    if c_plain:
                        dialogue_list.append({"role": "teacher", "text": c_plain, "cta": "", "board_step": None, "plain": "", "emoji": ""})
                    if c_analogy:
                        dialogue_list.append({"role": "tip", "text": f"打个比方：{c_analogy}", "cta": "", "board_step": None, "plain": "", "emoji": "💡"})
                    if c_takeaway:
                        dialogue_list.append({"role": "tip", "text": f"一句话记牢：{c_takeaway}", "cta": "", "board_step": None, "plain": "", "emoji": "📌"})
                    if not dialogue_list:
                        dialogue_list.append({
                            "role": "teacher",
                            "text": "先看左边黑板上的核心结论；哪一步觉得跳跃了，直接点下面的「? 没懂这句」告诉我。",
                            "cta": "",
                            "board_step": None,
                            "plain": "",
                            "emoji": "💬",
                        })
                raw_board_text = "\n".join(b["content"] for b in board_blocks)
                has_sync = any(b.get("step") is not None for b in board_blocks)
                c_diagrams_html = base.render_diagrams(
                    base._collect_diagrams(item),
                    default_open=True,
                    default_title="示意图",
                )
                board_inner = (
                    f'<h2 class="sc-title">{base.render_inline(c_title)}</h2>'
                    + _render_board_blocks_html(board_blocks, has_sync_steps=has_sync)
                    + c_diagrams_html
                    + (f'<div class="takeaway-bar">一句话记住：{base.render_inline(c_takeaway)}</div>' if c_takeaway else "")
                )
                extra_fold = _render_plain_fold(c_plain, c_analogy) if item.get("dialogue") else ""
                is_prog = len(dialogue_list) > 1
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    dialogue_list,
                    pane_title="老师讲解",
                    card_kind="concept",
                    progressive=is_prog,
                    initial_shown=1,
                    extra_footer=extra_fold,
                )
                raw_ctx = raw_board_text + (f"\n一句话记住：{c_takeaway}" if c_takeaway else "")
            else:
                c_body_raw = str(item).strip()
                if not c_body_raw:
                    return
                c_title = _extract_legacy_title(c_body_raw, f"{ushort} · 核心要点 {e_idx}")
                c_plain = ""
                c_analogy = ""
                is_prog = False
                board_inner = (
                    f'<h2 class="sc-title">{base.render_inline(c_title)}</h2>'
                    f'<div class="board-block is-accent sc-body">{base.render_rich_block(c_body_raw)}</div>'
                )
                legacy_bubbles = [
                    {
                        "role": "teacher",
                        "text": "这张是旧版讲义自动切出来的板书卡～左边黑板保留了完整公式和条件。如果有哪句话太书面、没看懂，直接点下方「? 没懂这句」，我给你换大白话重讲。",
                        "cta": "",
                        "board_step": None,
                        "plain": "",
                        "emoji": "💬",
                    }
                ]
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    legacy_bubbles,
                    pane_title="老师提示",
                    card_kind="concept",
                    progressive=False,
                    initial_shown=1,
                )
                raw_ctx = c_body_raw

            register(
                card_id,
                "concept",
                "核心概念",
                c_title,
                _render_split("黑板 · 核心板书", board_inner, chat_html, has_progressive=is_prog),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_ctx,
                plain=c_plain,
                analogy=c_analogy,
                bubbles_ctx=b_ctx,
                knowledge_ids=item_kps,
                preallocated=True,
            )

        def add_pitfall_card(pit: Any, p_idx: int) -> None:
            if pit is None:
                return
            raw_cid = str(pit.get("card_id") or pit.get("id") or "").strip() if isinstance(pit, dict) else ""
            card_id = alloc_card_id(raw_cid if raw_cid.startswith("card-") else (f"card-{raw_cid}" if raw_cid else f"card-{uid}-pitfall-{p_idx}"))
            item_kps = (pit.get("knowledge_ids") if isinstance(pit, dict) else None) or unit_kps
            if isinstance(pit, dict):
                p_title = str(pit.get("title") or f"{ushort} · 高频避坑 {p_idx}")
                p_trap = _to_plain_text(pit.get("trap") or pit.get("mistake") or pit.get("wrong") or pit.get("body"))
                p_fix = _to_plain_text(pit.get("fix") or pit.get("rule") or pit.get("right"))
                p_plain = _to_plain_text(pit.get("plain"))
                p_dialogue = _normalize_dialogue(pit.get("dialogue"))
                if not p_dialogue:
                    p_dialogue.append({"role": "warn", "text": "这里考试最容易丢分！先瞄一眼左边黑板红色框里的常见踩坑写法。", "cta": "", "board_step": None, "plain": "", "emoji": "🚨"})
                    if p_plain:
                        p_dialogue.append({"role": "teacher", "text": p_plain, "cta": "", "board_step": None, "plain": "", "emoji": "⚠️"})
                    elif p_fix:
                        p_dialogue.append({"role": "tip", "text": "下次遇到类似信号，先稳住套左边黑板绿色框里的正确铁律就行。", "cta": "", "board_step": None, "plain": "", "emoji": "🛡️"})
                p_diagrams_html = base.render_diagrams(
                    base._collect_diagrams(pit),
                    default_open=True,
                    default_title="避坑示意图",
                )
                board_inner = (
                    f'<h2 class="sc-title">{base.render_inline(p_title)}</h2>'
                    '<div class="pitfall-grid">'
                    + (f'<div class="pitfall-box pitfall-trap"><div class="pitfall-label">❌ 常见踩坑</div><div class="sc-body">{base.render_rich_block(p_trap)}</div></div>' if p_trap else "")
                    + (f'<div class="pitfall-box pitfall-fix"><div class="pitfall-label">✅ 正确铁律</div><div class="sc-body">{base.render_rich_block(p_fix)}</div></div>' if p_fix else "")
                    + '</div>'
                    + p_diagrams_html
                )
                is_prog = len(p_dialogue) > 1
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    p_dialogue,
                    pane_title="老师提醒",
                    card_kind="pitfall",
                    progressive=is_prog,
                    initial_shown=1,
                )
                raw_p = f"常见误区：{p_trap}\n正确铁律：{p_fix}"
            else:
                p_body = str(pit).strip()
                if not p_body:
                    return
                p_title = _extract_legacy_title(p_body, f"{ushort} · 易错避坑 {p_idx}")
                p_plain = ""
                is_prog = False
                board_inner = (
                    f'<h2 class="sc-title">{base.render_inline(p_title)}</h2>'
                    f'<div class="pitfall-box pitfall-amber"><div class="pitfall-label">⚠ 适用条件与易错提醒</div>'
                    f'<div class="sc-body">{base.render_rich_block(p_body)}</div></div>'
                )
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    [{"role": "warn", "text": "做题时最容易忽略这个条件！记不清原因就点下面「? 没懂这句」，我举个反例给你看。", "cta": "", "board_step": None, "plain": "", "emoji": "🚨"}],
                    pane_title="老师提醒",
                    card_kind="pitfall",
                    progressive=False,
                    initial_shown=1,
                )
                raw_p = p_body

            register(
                card_id,
                "pitfall",
                "易错避坑",
                p_title,
                _render_split("黑板 · 避坑对照", board_inner, chat_html, chat_tab_label="老师提醒", has_progressive=is_prog),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_p,
                plain=p_plain,
                bubbles_ctx=b_ctx,
                knowledge_ids=item_kps,
                preallocated=True,
            )

        def add_quick_check_card(qc: Any, qc_idx: int) -> None:
            if not isinstance(qc, dict):
                return
            raw_qc_id = qc.get("card_id") or qc.get("id")
            qc_id = base._dedupe_id(raw_qc_id, f"{uid}-QC{qc_idx}", seen_qc_ids)
            card_id = alloc_card_id(qc_id if qc_id.startswith("card-") else f"card-{qc_id}")
            qc_title = str(qc.get("title") or f"3 秒快检 · {qc_id}")
            qc_prompt = _to_plain_text(qc.get("prompt") or qc.get("question"))
            qc_exp = _to_plain_text(qc.get("explanation"))
            qc_plain = _to_plain_text(qc.get("plain"))
            qc_emoji = html.escape(str(qc.get("emoji") or "⚡").strip() or "⚡")
            item_kps = qc.get("knowledge_ids") or unit_kps

            raw_kind = str(qc.get("kind") or qc.get("qc_type") or "").strip().lower()
            if not raw_kind and qc.get("type") and str(qc.get("type")).strip().lower() != "quick_check":
                raw_kind = str(qc.get("type")).strip().lower()
            raw_opts = qc.get("options")
            has_accept = "accept" in qc and qc.get("accept") is not None
            is_fill = raw_kind == "fill" or (has_accept and not raw_opts)
            is_bool = raw_kind in ("boolean", "true_false")
            is_multi = (
                not is_fill
                and not is_bool
                and (
                    raw_kind == "multi"
                    or (isinstance(qc.get("answers"), list) and "answer" not in qc)
                    or isinstance(qc.get("answer"), list)
                )
            )

            qc_diagrams_html = base.render_diagrams(
                base._collect_diagrams(qc),
                default_open=False,
                default_title="题面示意图",
            )
            board_inner = (
                f'<h2 class="sc-title">{base.render_inline(qc_title)}</h2>'
                f'<div class="board-block is-accent sc-body">{base.render_rich_block(qc_prompt)}</div>'
                f'{qc_diagrams_html}'
            )

            qc_opts: list[str] = []
            quiz_answer: int | None = None
            quiz_answers: list[int] | None = None
            quiz_accept: list[str] | None = None
            qc_mode = "single"
            box_attrs = ""
            controls_html = ""
            default_lead = "来个 3 秒快检！瞄一眼左边黑板上的问题，凭第一直觉你选哪个？"

            if is_fill:
                qc_mode = "fill"
                default_lead = "来个 3 秒快检！瞄一眼左边黑板上的问题，在下面直接填出你的答案："
                raw_acc = qc.get("accept") if qc.get("accept") is not None else qc.get("answer")
                if isinstance(raw_acc, list):
                    quiz_accept = [str(a).strip() for a in raw_acc if a is not None and str(a).strip()]
                elif raw_acc is not None and str(raw_acc).strip():
                    quiz_accept = [str(raw_acc).strip()]
                else:
                    quiz_accept = []
                box_attrs = f' data-qc-mode="fill" data-accept="{base.esc_attr(json.dumps(quiz_accept, ensure_ascii=False))}"'
                controls_html = (
                    f'<div class="qc-fill-wrap">'
                    f'<input type="text" class="qc-fill-input" data-qc-id="{base.esc_attr(card_id)}" '
                    f'placeholder="输入你的答案（按 Enter 检查）…" aria-label="快检填空答案">'
                    f'<button type="button" class="chat-next-btn qc-fill-submit" data-qc-id="{base.esc_attr(card_id)}">检查答案</button>'
                    f'</div>'
                )
                raw_qc = (
                    f"题目：{qc_prompt}\n参考答案：{' / '.join(quiz_accept)}"
                    + (f"\n解析：{qc_exp}" if qc_exp else "")
                )
            elif is_multi:
                qc_mode = "multi"
                default_lead = "来个多选快检！把你认为正确的选项都点选上，再点下方提交判题："
                qc_opts = [str(o) for o in (raw_opts or [])]
                raw_ans_list = qc.get("answers") if qc.get("answers") is not None else qc.get("answer")
                quiz_answers = base._normalize_choice_indices(raw_ans_list, len(qc_opts))
                box_attrs = f' data-qc-mode="multi" data-answers="{base.esc_attr(json.dumps(quiz_answers))}"'
                opts_html = "".join(
                    f'<button type="button" class="qc-option qc-option-multi" data-qc-id="{base.esc_attr(card_id)}" data-opt-idx="{o_idx}" aria-pressed="false">'
                    f'<span class="qc-check" aria-hidden="true">☐</span>'
                    f'<span class="qc-letter">{chr(65 + o_idx)}</span>'
                    f'<span>{base.render_inline(opt)}</span>'
                    f'</button>'
                    for o_idx, opt in enumerate(qc_opts)
                )
                controls_html = (
                    f'<div class="qc-options" role="group" aria-label="多选快检选项">{opts_html}</div>'
                    f'<div class="qc-multi-actions">'
                    f'<button type="button" class="chat-next-btn qc-multi-submit" data-qc-id="{base.esc_attr(card_id)}">提交判题</button>'
                    f'</div>'
                )
                raw_qc = (
                    f"题目（多选）：{qc_prompt}\n选项：\n"
                    + "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(qc_opts))
                    + (f"\n解析：{qc_exp}" if qc_exp else "")
                )
            else:
                qc_mode = "boolean" if is_bool else "single"
                if is_bool:
                    default_lead = "来个 3 秒判断！看左边黑板上的说法，你觉得对不对？"
                    qc_opts = [str(o) for o in raw_opts] if isinstance(raw_opts, list) and raw_opts else ["正确", "错误"]
                    quiz_answer = _normalize_boolean_answer(qc.get("answer", True))
                else:
                    qc_opts = [str(o) for o in (raw_opts or [])]
                    raw_ans = qc.get("answer", 0)
                    norm_idx = base._normalize_choice_index(raw_ans, len(qc_opts))
                    if norm_idx >= 0:
                        quiz_answer = norm_idx
                    elif isinstance(raw_ans, int) and not isinstance(raw_ans, bool):
                        quiz_answer = raw_ans
                    else:
                        quiz_answer = 0
                box_attrs = f' data-qc-mode="{qc_mode}" data-answer="{quiz_answer}"'
                opts_html = "".join(
                    f'<button type="button" class="qc-option" data-qc-id="{base.esc_attr(card_id)}" data-opt-idx="{o_idx}" aria-pressed="false">'
                    f'<span class="qc-letter">{chr(65 + o_idx)}</span>'
                    f'<span>{base.render_inline(opt)}</span>'
                    f'</button>'
                    for o_idx, opt in enumerate(qc_opts)
                )
                controls_html = f'<div class="qc-options" role="group" aria-label="快检选项">{opts_html}</div>'
                raw_qc = (
                    f"题目：{qc_prompt}\n选项：\n"
                    + "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(qc_opts))
                    + (f"\n解析：{qc_exp}" if qc_exp else "")
                )

            qc_lead = str(qc.get("lead") or default_lead)
            chat_inner = (
                f'<div class="chat-pane quick-check-box" data-qc-id="{base.esc_attr(card_id)}"{box_attrs}>'
                f'<div class="pane-bar"><span class="pane-label pane-label-chat">3 秒快问快答</span></div>'
                f'<div class="chat-msg is-teacher"><div class="chat-avatar" aria-hidden="true">{qc_emoji}</div>'
                f'<div class="chat-bubble-wrap"><div class="chat-bubble">{base.render_rich_block(qc_lead)}</div></div></div>'
                f'{controls_html}'
                f'<div class="qc-feedback" hidden>'
                f'<div class="qc-feedback-head"><span class="qc-verdict"></span>'
                f'<button type="button" class="sc-mini-btn qc-stuck-btn" data-sfx="warn" data-card-id="{base.esc_attr(card_id)}" hidden>标记待追问</button>'
                f'</div>'
                f'<div class="qc-exp">{base.render_rich_block(qc_exp)}</div>'
                + _render_plain_fold(qc_plain)
                + '<button type="button" class="chat-done-hint qc-next-btn">继续下一张 →</button>'
                + '</div></div>'
            )
            register(
                card_id,
                "quick_check",
                "3 秒快检",
                qc_title,
                _render_split("黑板 · 快检题面", board_inner, chat_inner, chat_tab_label="快问快答"),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_qc,
                plain=qc_plain,
                quiz_mode=qc_mode,
                quiz_answer=quiz_answer,
                quiz_answers=quiz_answers,
                quiz_accept=quiz_accept,
                quiz_options=qc_opts if qc_opts else None,
                quiz_title=qc_title,
                knowledge_ids=item_kps,
                preallocated=True,
            )

        def add_widget_card(w: Any, w_idx: int) -> None:
            if w is None:
                return
            raw_cid = str(w.get("id") or "").strip() if isinstance(w, dict) else ""
            card_id = alloc_card_id(f"card-{raw_cid}" if raw_cid else f"card-{uid}-widget-{w_idx}")
            w_title = str(w.get("title") or f"交互实验 {w_idx}") if isinstance(w, dict) else f"交互实验 {w_idx}"
            w_cap = str(w.get("caption") or "") if isinstance(w, dict) else ""
            w_plain = _to_plain_text(w.get("plain")) if isinstance(w, dict) else ""
            w_dialogue = _normalize_dialogue(w.get("dialogue")) if isinstance(w, dict) else []
            item_kps = (w.get("knowledge_ids") if isinstance(w, dict) else None) or unit_kps
            if not w_dialogue:
                if w_cap:
                    w_dialogue.append({"role": "teacher", "text": f"先动手拖一拖左边黑板上的滑块！{w_cap}", "cta": "", "board_step": None, "plain": "", "emoji": "🎛️"})
                if w_plain:
                    w_dialogue.append({"role": "tip", "text": w_plain, "cta": "", "board_step": None, "plain": "", "emoji": "💡"})
                if not w_dialogue:
                    w_dialogue.append({"role": "teacher", "text": "边拖左边黑板上的控件边看变化，很多公式一眼就明白啦。", "cta": "", "board_step": None, "plain": "", "emoji": "👀"})
            is_prog = len(w_dialogue) > 1
            w_chat, w_bctx = _render_dialogue_pane(
                card_id,
                w_dialogue,
                pane_title="老师带你玩图",
                card_kind="widget",
                progressive=is_prog,
                initial_shown=1,
            )
            w_board = f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>' + base.render_widgets([w])
            register(
                card_id,
                "widget",
                "交互实验",
                w_title,
                _render_split("黑板 · 动手实验", w_board, w_chat, has_progressive=is_prog),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=f"{w_title}\n{w_cap}",
                plain=w_plain,
                bubbles_ctx=w_bctx,
                knowledge_ids=item_kps,
                preallocated=True,
            )

        def add_example_card(ex: Any, ex_idx: int) -> None:
            if not isinstance(ex, dict):
                return
            ex_id = base._dedupe_id(ex.get("card_id") or ex.get("id"), f"{uid}-E{ex_idx}", seen_example_ids)
            card_id = alloc_card_id(ex_id if ex_id.startswith("card-") else f"card-{ex_id}")
            ex_title = str(ex.get("title") or f"例题 {ex_idx}")
            ex_src = str(ex.get("source") or "")
            ex_prompt = _to_plain_text(ex.get("prompt") or ex.get("problem"))
            ex_opening = str(ex.get("opening") or "先别急着动笔，瞄一眼左边黑板上的原题，想想第一步应该干嘛？想好了就点下面跟我一步步走。")
            ex_opening_emoji = html.escape(str(ex.get("opening_emoji") or "🧭").strip() or "🧭")
            ex_steps = ex.get("steps") or []
            item_kps = ex.get("knowledge_ids") or unit_kps

            step_emojis = ["🔍", "✍️", "⚙️", "✅", "🎯"]
            board_steps_dom = []
            chat_steps_dom = []
            steps_ctx: list[dict[str, Any]] = []
            for s_idx, step in enumerate(ex_steps, start=1):
                if isinstance(step, dict):
                    act_raw = _to_plain_text(step.get("action"))
                    board_raw = _to_plain_text(step.get("board")) or act_raw
                    rsn_raw = _to_plain_text(step.get("reason"))
                    talk_raw = _to_plain_text(step.get("talk"))
                    stp_plain = _to_plain_text(step.get("plain"))
                    stp_emoji = html.escape(str(step.get("emoji") or step_emojis[(s_idx - 1) % len(step_emojis)]).strip())
                    if not talk_raw:
                        if rsn_raw and act_raw != board_raw:
                            talk_raw = f"{rsn_raw}\n\n{act_raw}"
                        elif rsn_raw:
                            talk_raw = f"这一步咱们这样想：{rsn_raw}（规范写法我已经写在左边黑板第 {s_idx} 步啦。）"
                        else:
                            talk_raw = act_raw
                else:
                    act_raw = _to_plain_text(step)
                    board_raw = act_raw
                    rsn_raw = ""
                    talk_raw = act_raw
                    stp_plain = ""
                    stp_emoji = step_emojis[(s_idx - 1) % len(step_emojis)]

                step_ctx_entry: dict[str, Any] = {
                    "num": s_idx,
                    "action": act_raw,
                    "board": board_raw,
                    "talk": talk_raw,
                    "reason": rsn_raw,
                    "plain": stp_plain,
                }
                if stp_plain:
                    step_ctx_entry["plainHtml"] = base.render_rich_block(stp_plain)
                steps_ctx.append(step_ctx_entry)
                stp_diag = (
                    base.render_diagrams(
                        base._collect_diagrams(step),
                        default_open=True,
                        default_title=f"第 {s_idx} 步示意图",
                    )
                    if isinstance(step, dict)
                    else ""
                )
                board_steps_dom.append(
                    f'<div class="board-step-item" data-step-idx="{s_idx}" hidden>'
                    f'<span class="board-step-badge">第 {s_idx} 步板书</span>'
                    f'<div class="sc-body">{base.render_rich_block(board_raw)}</div>'
                    f'{stp_diag}'
                    f'</div>'
                )
                chat_steps_dom.append(
                    f'<div class="chat-msg is-teacher step-row" data-step-idx="{s_idx}" hidden>'
                    f'<div class="chat-avatar" aria-hidden="true">{stp_emoji}</div>'
                    f'<div class="chat-bubble-wrap">'
                    f'<div class="chat-bubble">{base.render_rich_block(talk_raw)}</div>'
                    f'<div class="chat-bubble-foot">'
                    f'<span class="bubble-step-tag">第 {s_idx} 步 · 已同步到黑板</span>'
                    f'<button type="button" class="step-stuck-btn" data-sfx="warn" data-card-id="{base.esc_attr(card_id)}" data-step-num="{s_idx}">? 这步没懂</button>'
                    f'</div></div></div>'
                )

            after_notes = []
            if ex.get("check"):
                after_notes.append(f'<div class="callout" style="margin-top:10px;"><strong>结果检验：</strong>{base.render_inline(str(ex["check"]))}</div>')
            if ex.get("boundaries"):
                after_notes.append(f'<div class="callout warn" style="margin-top:8px;"><strong>换个问法会怎样：</strong>{base.render_inline(str(ex["boundaries"]))}</div>')
            after_html = f'<div class="ex-after-steps" hidden>{"".join(after_notes)}</div>' if after_notes else ""

            ex_diagrams_html = base.render_diagrams(
                base._collect_diagrams(ex),
                default_open=True,
                default_title="例题示意图",
            )
            board_inner = (
                f'<div class="ex-title-wrap" style="margin-bottom:8px;">'
                f'<span class="pill pill-accent">分步例题</span>'
                + (f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else "")
                + '</div>'
                f'<h2 class="sc-title">{base.render_inline(ex_title)}</h2>'
                f'<div class="ex-prompt-pinned sc-body">{base.render_rich_block(ex_prompt)}</div>'
                f'{ex_diagrams_html}'
                f'<div class="board-steps">'
                f'<div class="steps-hint board-wait-hint">跟着右边老师一步步走，规范板书会同步写在这里 →</div>'
                f'{"".join(board_steps_dom)}'
                f'</div>'
                f'{after_html}'
            )
            chat_inner = (
                f'<div class="chat-pane example-box">'
                f'<div class="pane-bar"><span class="pane-label pane-label-chat">老师带你一步步做</span>'
                f'<button type="button" class="sc-mini-btn step-all-btn">展开全部步骤</button></div>'
                f'<div class="chat-stream">'
                f'<div class="chat-msg is-teacher"><div class="chat-avatar" aria-hidden="true">{ex_opening_emoji}</div>'
                f'<div class="chat-bubble-wrap"><div class="chat-bubble">{base.render_rich_block(ex_opening)}</div></div></div>'
                f'{"".join(chat_steps_dom)}'
                f'</div>'
                f'<div class="chat-controls">'
                f'<button type="button" class="sc-mini-btn step-prev-btn" hidden title="撤回一步（Shift+Space）">↑ 撤回一步</button>'
                f'<button type="button" class="chat-next-btn step-next-btn">听老师讲第 1 步 (0/{len(ex_steps)}) →</button>'
                f'<button type="button" class="chat-done-hint step-done-hint" hidden>这道例题过啦，切下一张练手 →</button>'
                f'</div></div>'
            )
            register(
                card_id,
                "example",
                "分步例题",
                ex_title,
                _render_split("黑板 · 原题与板书", board_inner, chat_inner, chat_tab_label="分步带做", has_progressive=len(ex_steps) > 0),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=ex_prompt,
                steps_ctx=steps_ctx,
                knowledge_ids=item_kps,
                preallocated=True,
            )

        def add_exercise_card(ex: Any, q_idx: int) -> None:
            if not isinstance(ex, dict):
                return
            ex_id = base._dedupe_id(ex.get("card_id") or ex.get("id"), f"{uid}-Q{q_idx}", seen_ex_ids)
            ex_copy = dict(ex)
            ex_copy["id"] = ex_id
            raw_ex_type = str(ex.get("ex_type") or ex.get("category") or ex.get("type") or "").strip()
            ex_type = raw_ex_type if raw_ex_type and raw_ex_type.lower() != "exercise" else "练习"
            ex_title = f"{ex_id}｜{ex_type}"
            item_kps = ex.get("knowledge_ids") or unit_kps
            register(
                ex_id if ex_id.startswith("card-") else f"card-{ex_id}",
                "exercise",
                "实战练习",
                ex_title,
                _render_exercise_split(ex_copy, ex_id),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=_to_plain_text(ex.get("prompt") or ex.get("problem")),
                ex_id=ex_id,
                ex_source=str(ex.get("source") or ""),
                ex_solution=_to_plain_text(ex.get("solution")),
                knowledge_ids=item_kps,
            )

        raw_cards = u.get("cards")
        if isinstance(raw_cards, list) and raw_cards:
            counters = {"concept": 0, "pitfall": 0, "quick_check": 0, "widget": 0, "example": 0, "exercise": 0}
            for card_item in raw_cards:
                if not isinstance(card_item, dict):
                    continue
                ctype = str(card_item.get("type") or card_item.get("kind") or "concept").strip().lower()
                if ctype in ("concept", "explanation"):
                    counters["concept"] += 1
                    add_concept_card(card_item, counters["concept"])
                elif ctype == "pitfall":
                    counters["pitfall"] += 1
                    add_pitfall_card(card_item, counters["pitfall"])
                elif ctype == "quick_check":
                    counters["quick_check"] += 1
                    add_quick_check_card(card_item, counters["quick_check"])
                elif ctype == "widget":
                    counters["widget"] += 1
                    add_widget_card(card_item, counters["widget"])
                elif ctype == "example":
                    counters["example"] += 1
                    add_example_card(card_item, counters["example"])
                elif ctype == "exercise":
                    counters["exercise"] += 1
                    add_exercise_card(card_item, counters["exercise"])
                else:
                    counters["concept"] += 1
                    add_concept_card(card_item, counters["concept"])
            continue

        raw_exp = u.get("explanation")
        exp_items: list[Any]
        if isinstance(raw_exp, list):
            exp_items = [x for x in raw_exp if x]
        elif raw_exp:
            exp_items = base.as_paragraphs(raw_exp)
        else:
            exp_items = []
        pit_items = [x for x in (u.get("pitfalls") or []) if x]
        qc_items = [x for x in (u.get("quick_checks") or []) if isinstance(x, dict)]
        w_items = [x for x in (u.get("widgets") or []) if x]
        ex_items = [x for x in (u.get("examples") or []) if isinstance(x, dict)]
        q_items = [x for x in (u.get("exercises") or []) if isinstance(x, dict)]

        raw_seq = u.get("sequence")
        if isinstance(raw_seq, list) and raw_seq:
            section_pools: dict[str, tuple[list[Any], Any]] = {
                "explanation": (exp_items, add_concept_card),
                "pitfalls": (pit_items, add_pitfall_card),
                "quick_checks": (qc_items, add_quick_check_card),
                "widgets": (w_items, add_widget_card),
                "examples": (ex_items, add_example_card),
                "exercises": (q_items, add_exercise_card),
            }
            section_aliases = {
                "concept": "explanation",
                "concepts": "explanation",
                "explanation": "explanation",
                "pitfall": "pitfalls",
                "pitfalls": "pitfalls",
                "quick_check": "quick_checks",
                "quick_checks": "quick_checks",
                "widget": "widgets",
                "widgets": "widgets",
                "example": "examples",
                "examples": "examples",
                "exercise": "exercises",
                "exercises": "exercises",
            }
            emitted: set[tuple[str, int]] = set()
            for entry in raw_seq:
                tok = str(entry or "").strip().lower()
                if not tok:
                    continue
                if ":" in tok:
                    sec_raw, idx_raw = tok.split(":", 1)
                    sec = section_aliases.get(sec_raw.strip())
                    if sec and idx_raw.strip().isdigit():
                        idx0 = int(idx_raw.strip())
                        pool, fn = section_pools[sec]
                        if 0 <= idx0 < len(pool) and (sec, idx0) not in emitted:
                            emitted.add((sec, idx0))
                            fn(pool[idx0], idx0 + 1)
                else:
                    sec = section_aliases.get(tok)
                    if sec:
                        pool, fn = section_pools[sec]
                        for idx0, val in enumerate(pool):
                            if (sec, idx0) not in emitted:
                                emitted.add((sec, idx0))
                                fn(val, idx0 + 1)
            for sec in ("explanation", "pitfalls", "quick_checks", "widgets", "examples", "exercises"):
                pool, fn = section_pools[sec]
                for idx0, val in enumerate(pool):
                    if (sec, idx0) not in emitted:
                        emitted.add((sec, idx0))
                        fn(val, idx0 + 1)
            continue

        for e_idx, item in enumerate(exp_items, start=1):
            add_concept_card(item, e_idx)
        for p_idx, pit in enumerate(pit_items, start=1):
            add_pitfall_card(pit, p_idx)
        for qc_idx, qc in enumerate(qc_items, start=1):
            add_quick_check_card(qc, qc_idx)
        for w_idx, w in enumerate(w_items, start=1):
            add_widget_card(w, w_idx)
        for ex_idx, ex in enumerate(ex_items, start=1):
            add_example_card(ex, ex_idx)
        for q_idx, ex in enumerate(q_items, start=1):
            add_exercise_card(ex, q_idx)

    # 3. Mixed exercises
    for m_idx, ex in enumerate(data.get("mixed_exercises") or [], start=1):
        if not isinstance(ex, dict):
            continue
        ex_id = base._dedupe_id(ex.get("id"), f"M{m_idx}", seen_ex_ids)
        ex_copy = dict(ex)
        ex_copy["id"] = ex_id
        ex_type = str(ex.get("type") or "跨单元混合题")
        ex_title = f"{ex_id}｜{ex_type}"
        register(
            f"card-{ex_id}",
            "exercise",
            "跨单元综合",
            ex_title,
            _render_exercise_split(ex_copy, ex_id),
            unit_id="MIXED",
            unit_title="跨单元综合",
            unit_short="综合",
            raw_text=_to_plain_text(ex.get("prompt")),
            ex_id=ex_id,
            ex_source=str(ex.get("source") or ""),
            ex_solution=_to_plain_text(ex.get("solution")),
            knowledge_ids=ex.get("knowledge_ids"),
        )

    # 4. Review & Submit card
    review_pts = data.get("review_points") or []
    if isinstance(review_pts, str):
        review_pts = [review_pts]
    pts_html = "".join(
        f'<div class="board-block" style="padding:11px 14px;">'
        f'<strong>{i:02d}</strong> · {base.render_inline(str(pt))}</div>'
        for i, pt in enumerate(review_pts, start=1)
        if pt is not None and str(pt).strip()
    )
    review_board = (
        '<h2 class="sc-title">今日复盘看板</h2>'
        '<div class="review-stats-grid">'
        '<div class="stat-tile"><div class="stat-num" id="stat-visited">0</div><div class="stat-label">已刷卡片</div></div>'
        '<div class="stat-tile"><div class="stat-num" id="stat-qc">-</div><div class="stat-label">快检答对</div></div>'
        '<div class="stat-tile"><div class="stat-num" id="stat-ex">0</div><div class="stat-label">已自评练习</div></div>'
        '<div class="stat-tile is-amber"><div class="stat-num" id="stat-stuck">0</div><div class="stat-label">没听懂 / 待追问</div></div>'
        '</div>'
        '<div class="review-eval-breakdown" id="review-eval-breakdown" aria-label="练习自评分布">'
        '<span class="eval-chip is-ok">独立做对 <strong id="eval-count-ok">0</strong></span>'
        '<span class="eval-chip is-hint">看提示做对 <strong id="eval-count-hint">0</strong></span>'
        '<span class="eval-chip is-stuck">提示后无思路 <strong id="eval-count-stuck">0</strong></span>'
        '<span class="eval-chip is-wrong">做错 <strong id="eval-count-wrong">0</strong></span>'
        '<span class="eval-chip is-alt">另解待核对 <strong id="eval-count-alt">0</strong></span>'
        '</div>'
        '<div class="review-time-box" id="review-time-box" hidden>'
        '<div class="review-time-head"><strong>' + base.render_ui_icon("clock", 14) + ' <span>有效总用时：<span id="review-time-total">0 秒</span></span></strong>'
        '<span class="muted" style="font-size:0.78rem;">最耗时卡片 Top 3</span></div>'
        '<div class="review-time-list" id="review-time-list"></div>'
        '</div>'
        + (f'<div style="margin-top:12px;"><h3 style="margin:0 0 8px;font-size:0.96rem;">临走前再瞟一眼</h3><div class="board-stack">{pts_html}</div></div>' if pts_html else "")
    )
    review_chat = (
        '<div class="chat-pane">'
        '<div class="pane-bar"><span class="pane-label pane-label-chat">收尾与反馈</span></div>'
        '<div class="chat-stream">'
        '<div class="chat-msg is-teacher"><div class="chat-avatar" aria-hidden="true">🎉</div>'
        '<div class="chat-bubble-wrap"><div class="chat-bubble">辛苦啦，今天就到这儿！点下面的按钮可以把全部练习、快检错题和「没听懂」清单打包复制，发给我就能马上帮你批改和答疑。</div></div></div>'
        '</div>'
        '<div class="review-stuck-box" id="review-stuck-box" hidden>'
        '<strong>🤔 本节标记「没听懂 / 待追问」的卡片</strong>'
        '<div class="review-stuck-list" id="review-stuck-list"></div>'
        '</div>'
        '<div class="review-actions">'
        '<button type="button" class="btn-primary day-copy-trigger">复制今日完整学习反馈</button>'
        '<button type="button" class="btn-ghost" id="review-overview-btn">展开全部（便于截图）</button>'
        '<button type="button" class="btn-ghost" id="review-copy-errors-btn" hidden>复制错题本草案 JSON</button>'
        '</div>'
        '<p class="muted" style="margin:4px 0 0;font-size:0.84rem;">复制内容保留全部 Typst 公式与图片作答占位标注；如果手写拍照，搭配「展开全部」截图一起发最省心。</p>'
        '</div>'
    )
    register(
        "card-review",
        "review",
        "收尾复盘",
        "今日复盘与反馈提交",
        _render_split("黑板 · 今日小结", review_board, review_chat, chat_tab_label="收尾与反馈"),
        unit_id="REVIEW",
        unit_title="收尾复盘",
        unit_short="复盘",
        raw_text=_to_plain_text(review_pts),
    )

    return cards, context_map


def render_day_swipe(data: dict[str, Any]) -> tuple[str, str]:
    cards, context_map = build_deck_cards(data)
    total = len(cards)
    lesson_title = str(data.get("title") or "每日课程")
    knowledge_href = base._get_knowledge_href(data)
    doc_nav_html = base.render_doc_nav("day", data)

    cards_dom = []
    segs_dom = []
    toc_groups: list[tuple[str, list[tuple[int, dict[str, Any]]]]] = []
    group_idx: dict[str, int] = {}

    for idx, card in enumerate(cards):
        note_panel = ""
        if card["kind"] in ("concept", "pitfall", "quick_check", "widget", "example"):
            cid_attr = base.esc_attr(card["id"])
            note_panel = (
                f'<div class="card-note-panel" id="note-panel-{cid_attr}" data-note-card="{cid_attr}" hidden>'
                f'<textarea class="card-note-input" rows="2" data-note-input="{cid_attr}" '
                f'placeholder="记一句自己的理解、口诀或易忘点（自动本地保存，复盘反馈可一并带上）…" '
                f'aria-label="本卡速记"></textarea>'
                f'</div>'
            )
        cards_dom.append(
            f'<article class="swipe-card" data-card-idx="{idx}" data-card-id="{base.esc_attr(card["id"])}" '
            f'data-card-kind="{base.esc_attr(card["kind"])}" id="{base.esc_attr(card["id"])}">'
            f'<div class="swipe-card-shell">'
            f'{_render_card_head(idx + 1, total, card, has_clozes=card["has_clozes"], knowledge_href=knowledge_href)}'
            f'{note_panel}'
            f'{card["html"]}'
            f'</div></article>'
        )
        segs_dom.append(
            f'<button type="button" class="deck-seg" data-seg-idx="{idx}" '
            f'title="{idx + 1:02d} · {base.esc_attr(card["title"])}" '
            f'aria-label="跳到第 {idx + 1} 张：{base.esc_attr(card["title"])}"></button>'
        )
        ut = card["unit_title"]
        if ut not in group_idx:
            group_idx[ut] = len(toc_groups)
            toc_groups.append((ut, []))
        toc_groups[group_idx[ut]][1].append((idx, card))

    toc_html_parts = []
    for ut, items in toc_groups:
        unit_items_html = "".join(
            f'<button type="button" class="toc-item" data-toc-idx="{idx}" data-card-id="{base.esc_attr(card["id"])}">'
            f'<span class="toc-dot"></span>'
            f'<span class="toc-item-title">{idx + 1:02d} · {html.escape(card["title"])}</span>'
            f'<span class="toc-item-kind">{html.escape(card["kind_label"])}</span>'
            f'</button>'
            for idx, card in items
        )
        toc_html_parts.append(
            f'<div class="toc-unit-group">'
            f'<div class="toc-unit-title">{html.escape(ut)}</div>'
            f'{unit_items_html}'
            f'</div>'
        )
    toc_doc_nav = f'<div class="toc-doc-nav">{doc_nav_html}</div>' if doc_nav_html else ""

    safe_ctx_json = json.dumps(context_map, ensure_ascii=False).replace("</", "<\\/")

    palette_short_labels = {
        "forest": "纸感绿",
        "parchment": "羊皮纸",
        "mist": "雾霭蓝",
        "plum": "暮紫",
        "crisp": "高对比",
    }
    palette_buttons_html = "".join(
        f'<button type="button" class="settings-palette-btn" data-palette-option="{base.esc_attr(p["id"])}" '
        f'title="{base.esc_attr(p["label"])}" aria-label="{base.esc_attr(p["label"])}" aria-pressed="false">'
        f'<span class="palette-swatch" data-swatch-id="{base.esc_attr(p["id"])}" aria-hidden="true"></span>'
        f'<span class="palette-label">{html.escape(palette_short_labels.get(p["id"], p["label"]))}</span>'
        f'<span class="palette-check" aria-hidden="true">✓</span>'
        f"</button>"
        for p in base.PALETTES
    )

    body = f"""
<header class="swipe-topbar">
  <div class="topbar-left">
    <span class="topbar-brand">{base.render_brand_icon(16, "compact")}<span>Swipe-Review</span></span>
    <span class="topbar-title" title="{base.esc_attr(lesson_title)}">{html.escape(lesson_title)}</span>
    <span class="topbar-counter" id="topbar-counter">01 / {total:02d}</span>
  </div>
  <div class="topbar-actions">
    <button type="button" class="topbar-btn" id="open-toc-btn">目录 <span class="stuck-pill-count" id="topbar-stuck-count" hidden>0</span></button>
    <button type="button" class="topbar-btn weak-filter-btn" id="toggle-weak-filter-btn" aria-pressed="false" title="切换仅看薄弱卡复盘模式（快捷键 W）"><span class="weak-star-glyph" aria-hidden="true">★</span><span class="weak-filter-label" id="weak-filter-label">薄弱卡</span><span class="weak-pill-count" id="topbar-weak-count" hidden>0</span></button>
    <button type="button" class="topbar-btn" id="toggle-overview-btn">展开全部</button>
    <button type="button" class="topbar-btn fullscreen-toggle-btn" id="fullscreen-toggle-btn" title="进入全屏专注模式（快捷键 F）" aria-label="进入全屏专注模式" aria-pressed="false">
      <svg class="fs-icon fs-icon-enter" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M2.5 6V3.5a1 1 0 0 1 1-1H6M10 2.5h2.5a1 1 0 0 1 1 1V6M13.5 10v2.5a1 1 0 0 1-1 1H10M6 13.5H3.5a1 1 0 0 1-1-1V10"/>
      </svg>
      <svg class="fs-icon fs-icon-exit" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M6 2.5V5a1 1 0 0 1-1 1H2.5M13.5 6H11a1 1 0 0 1-1-1V2.5M10 13.5V11a1 1 0 0 1 1-1h2.5M2.5 10H5a1 1 0 0 1 1 1v2.5"/>
      </svg>
      <span class="fs-btn-label" id="fs-btn-label">全屏</span>
    </button>
    <div class="timer-control" id="timer-control">
      <div class="timer-pill-group">
        <button type="button" class="topbar-btn timer-toggle-btn" id="timer-toggle-btn" title="计时器（点击展开）" aria-haspopup="true" aria-expanded="false" aria-controls="timer-popover">
          <span class="timer-icon" aria-hidden="true">{base.render_ui_icon("clock", 15)}</span>
          <span class="timer-readout" id="timer-readout" hidden>15:00</span>
          <span class="timer-dot" id="timer-dot" hidden aria-hidden="true"></span>
        </button>
        <button type="button" class="timer-inline-btn" id="timer-inline-toggle" title="暂停/继续" aria-label="暂停或继续计时" hidden>⏸</button>
        <button type="button" class="timer-inline-btn" id="timer-inline-hide" title="收起显示（后台继续计时）" aria-label="收起计时显示" hidden>×</button>
      </div>
      <div class="timer-popover" id="timer-popover" role="dialog" aria-label="全局计时器" hidden>
        <div class="timer-mode-row" role="tablist" aria-label="计时模式">
          <button type="button" class="timer-mode-btn active" id="timer-mode-countdown" role="tab" aria-selected="true" data-timer-set-mode="countdown">倒计时</button>
          <button type="button" class="timer-mode-btn" id="timer-mode-stopwatch" role="tab" aria-selected="false" data-timer-set-mode="stopwatch">正计时</button>
        </div>
        <div class="timer-display-box" id="timer-display-box">
          <div class="timer-display-main" id="timer-display-main" aria-live="off">15:00</div>
          <div class="timer-display-status" id="timer-display-status">未开始</div>
        </div>
        <div class="timer-countdown-cfg" id="timer-countdown-cfg">
          <div class="timer-preset-row">
            <button type="button" class="timer-preset-btn" data-timer-preset="5">5分</button>
            <button type="button" class="timer-preset-btn active" data-timer-preset="15">15分</button>
            <button type="button" class="timer-preset-btn" data-timer-preset="30">30分</button>
            <button type="button" class="timer-preset-btn" data-timer-preset="60">60分</button>
          </div>
          <div class="timer-custom-row">
            <input type="number" class="timer-custom-input" id="timer-custom-min" min="1" max="600" step="1" placeholder="自定义分钟（1–600）" aria-label="自定义倒计时分钟数">
            <button type="button" class="timer-custom-apply" id="timer-custom-apply">设定</button>
          </div>
        </div>
        <div class="timer-actions-row">
          <button type="button" class="timer-action-btn timer-action-primary" id="timer-start-pause-btn">开始</button>
          <button type="button" class="timer-action-btn" id="timer-reset-btn" disabled>重置</button>
        </div>
        <div class="timer-foot-row">
          <button type="button" class="timer-link-btn" id="timer-hide-btn" hidden>隐藏顶栏读数</button>
          <button type="button" class="timer-link-btn" id="timer-collapse-btn" style="margin-left:auto;">收起 Esc</button>
        </div>
      </div>
    </div>
    <div class="settings-control" id="settings-control">
      <button type="button" class="topbar-btn settings-toggle-btn" id="settings-toggle-btn" title="偏好设置" aria-haspopup="dialog" aria-expanded="false" aria-controls="settings-popover">
        <span aria-hidden="true">{base.render_ui_icon("settings", 15)}</span><span class="settings-btn-label">设置</span>
      </button>
      <div class="settings-popover" id="settings-popover" role="dialog" aria-label="偏好设置" hidden>
        <div class="settings-head">
          <span class="settings-title">偏好设置</span>
          <button type="button" class="settings-close-btn" id="settings-close-btn">收起 Esc</button>
        </div>
        <div class="settings-mobile-quick-row">
          <button type="button" class="sc-mini-btn" id="settings-mobile-overview-btn">展开全部</button>
          <button type="button" class="sc-mini-btn" id="settings-mobile-about-btn">关于本工具</button>
        </div>
        <section class="settings-section" aria-label="外观显示">
          <div class="settings-section-title">外观显示</div>
          <div class="settings-row">
            <span class="settings-row-label">明暗主题</span>
            <div class="settings-seg-group" role="group" aria-label="明暗主题">
              <button type="button" class="settings-seg-btn" data-theme-option="light" aria-pressed="true">浅色</button>
              <button type="button" class="settings-seg-btn" data-theme-option="dark" aria-pressed="false">深色</button>
            </div>
          </div>
          <div class="settings-palette-grid" id="settings-palette-grid" role="group" aria-label="护眼配色">
            {palette_buttons_html}
          </div>
        </section>
        <section class="settings-section" aria-label="音效与专注提醒">
          <div class="settings-section-title">音效与专注提醒</div>
          <div class="sound-popover-row">
            <button type="button" class="sound-mute-btn" id="sound-mute-btn" title="一键静音/恢复" aria-label="一键静音或恢复音效" aria-pressed="false">🔊</button>
            <input type="range" class="sound-volume-slider" id="sound-volume-slider" min="0" max="200" step="1" value="100" list="sound-volume-ticks" aria-label="音效音量">
            <datalist id="sound-volume-ticks"><option value="100"></option></datalist>
            <span class="sound-volume-value" id="sound-volume-value">100%</span>
          </div>
          <div class="sound-popover-row idle-reminder-row" id="idle-reminder-row">
            <span class="idle-reminder-label">走神提醒（久未操作）</span>
            <button type="button" class="settings-switch" id="idle-enable-switch" role="switch" aria-checked="false" aria-label="开启走神提醒">
              <span class="settings-switch-thumb" aria-hidden="true"></span>
            </button>
          </div>
          <div class="idle-custom-controls is-disabled" id="idle-custom-controls">
            <div class="idle-duration-top">
              <div class="idle-unit-group" id="idle-unit-group" role="group" aria-label="走神提醒时长单位">
                <button type="button" class="idle-unit-btn active" data-idle-unit="min" aria-pressed="true">分钟</button>
                <button type="button" class="idle-unit-btn" data-idle-unit="sec" aria-pressed="false">秒</button>
              </div>
              <span class="idle-duration-value" id="idle-duration-value">3 分钟</span>
            </div>
            <div class="idle-duration-row">
              <input type="range" class="idle-duration-slider" id="idle-duration-slider" min="1" max="60" step="1" value="3" aria-label="自定义走神提醒时长">
              <input type="number" class="idle-duration-input" id="idle-duration-input" min="1" max="60" step="1" value="3" inputmode="numeric" aria-label="输入走神提醒时长数值">
            </div>
            <div class="idle-continuous-row" id="idle-continuous-row">
              <span class="idle-continuous-label">触发后持续响铃</span>
              <button type="button" class="settings-switch" id="idle-continuous-switch" role="switch" aria-checked="false" aria-label="触发后持续响铃">
                <span class="settings-switch-thumb" aria-hidden="true"></span>
              </button>
            </div>
            <div class="idle-exercise-row" id="idle-exercise-row">
              <span class="idle-exercise-label">做题时提醒</span>
              <div class="idle-exercise-group" id="idle-exercise-group" role="group" aria-label="做题时走神提醒策略">
                <button type="button" class="idle-exercise-btn active" data-idle-exercise="same" aria-pressed="true">同平时</button>
                <button type="button" class="idle-exercise-btn" data-idle-exercise="extend" aria-pressed="false">延长 2 倍</button>
                <button type="button" class="idle-exercise-btn" data-idle-exercise="pause" aria-pressed="false">暂停</button>
              </div>
            </div>
          </div>
          <details class="sound-style-details" id="sound-style-details">
            <summary class="sound-style-summary"><span class="summary-label-inline">{base.render_ui_icon("music", 14)}<span>自定义音效</span></span></summary>
            <div class="sound-style-list" id="sound-style-list">
              <div class="sound-style-row" data-sfx-row="nav">
                <span class="sound-style-cat">翻页</span>
                <div class="sfx-opt-group" role="group" aria-label="翻页音效">
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="nav" data-sfx-style="default" aria-pressed="true">柔和</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="nav" data-sfx-style="paper" aria-pressed="false">纸张</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="nav" data-sfx-style="marimba" aria-pressed="false">木琴</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="nav" data-sfx-style="bubble" aria-pressed="false">水滴</button>
                </div>
              </div>
              <div class="sound-style-row" data-sfx-row="success">
                <span class="sound-style-cat">做对</span>
                <div class="sfx-opt-group" role="group" aria-label="做对音效">
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="success" data-sfx-style="default" aria-pressed="true">三和弦</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="success" data-sfx-style="chime" aria-pressed="false">风铃</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="success" data-sfx-style="arcade" aria-pressed="false">游戏</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="success" data-sfx-style="bell" aria-pressed="false">钢琴</button>
                </div>
              </div>
              <div class="sound-style-row" data-sfx-row="tap">
                <span class="sound-style-cat">按键</span>
                <div class="sfx-opt-group" role="group" aria-label="按键音效">
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="tap" data-sfx-style="default" aria-pressed="true">轻点</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="tap" data-sfx-style="mech" aria-pressed="false">机械轴</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="tap" data-sfx-style="wood" aria-pressed="false">木鱼</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="tap" data-sfx-style="drop" aria-pressed="false">露珠</button>
                </div>
              </div>
              <div class="sound-style-row" data-sfx-row="idle">
                <span class="sound-style-cat">提醒</span>
                <div class="sfx-opt-group" role="group" aria-label="久未操作提醒音效">
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="idle" data-sfx-style="default" aria-pressed="true">滴滴</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="idle" data-sfx-style="chime" aria-pressed="false">钟声</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="idle" data-sfx-style="soft" aria-pressed="false">轻唤</button>
                  <button type="button" class="sfx-preset-btn" data-sfx-cat="idle" data-sfx-style="radar" aria-pressed="false">三连滴</button>
                </div>
              </div>
              <div class="sound-style-foot">
                <button type="button" class="sound-style-reset-btn" id="sound-style-reset-btn">恢复默认音效</button>
              </div>
            </div>
          </details>
        </section>
        <section class="settings-section" aria-label="输入与学习辅助">
          <div class="settings-section-title">输入与学习辅助</div>
          <div class="settings-row">
            <span class="settings-row-label">默认公式输入</span>
            <div class="settings-seg-group" id="settings-math-mode-group" role="group" aria-label="默认公式输入模式">
              <button type="button" class="settings-seg-btn" data-math-mode-option="typst" aria-pressed="true">Typst</button>
              <button type="button" class="settings-seg-btn" data-math-mode-option="latex" aria-pressed="false">LaTeX</button>
            </div>
          </div>
          <div class="settings-row">
            <span class="settings-row-label">顶栏计时器</span>
            <div class="settings-switch-wrap">
              <button type="button" class="settings-switch active" id="settings-show-timer-btn" role="switch" aria-checked="true" aria-label="显示顶栏计时器">
                <span class="settings-switch-thumb" aria-hidden="true"></span>
              </button>
              <span class="settings-timer-hint" id="settings-timer-hint" hidden></span>
            </div>
          </div>
          <div class="settings-row">
            <span class="settings-row-label">默认挖空显示</span>
            <div class="settings-seg-group" id="settings-cloze-mode-group" role="group" aria-label="默认挖空显示">
              <button type="button" class="settings-seg-btn" data-cloze-default-option="hidden" aria-pressed="true">默认遮挡</button>
              <button type="button" class="settings-seg-btn" data-cloze-default-option="revealed" aria-pressed="false">默认展开</button>
            </div>
          </div>
        </section>
        <section class="settings-section" aria-label="进度与快捷工具">
          <button type="button" class="sc-mini-btn settings-shortcuts-row" id="settings-shortcuts-btn">{base.render_ui_icon("keyboard", 14)}<span>快捷键 (?)</span></button>
          <details class="settings-fold" id="settings-tools-details">
            <summary class="settings-fold-summary"><span>打印与进度管理</span></summary>
            <div class="settings-fold-body">
              <button type="button" class="sc-mini-btn" id="settings-print-btn">{base.render_ui_icon("print", 14)}<span>打印 / PDF</span></button>
              <label class="settings-print-opt">
                <input type="checkbox" id="print-keep-cloze">
                <span>打印时保留挖空遮挡（默写卷；不勾则展开作讲义）</span>
              </label>
              <div class="settings-tool-grid">
                <button type="button" class="sc-mini-btn" id="progress-export-btn">导出进度 JSON</button>
                <button type="button" class="sc-mini-btn" id="progress-import-btn">导入进度 JSON</button>
                <input type="file" id="progress-import-input" accept="application/json,.json" hidden>
              </div>
              <button type="button" class="sc-mini-btn sc-mini-btn-danger" id="progress-reset-btn">重置本课进度（保留全局偏好）</button>
            </div>
          </details>
        </section>
      </div>
    </div>
    <button type="button" class="topbar-btn about-topbar-btn" id="topbar-about-btn" data-about-open data-about-managed="true" title="关于 Swipe-Review（v{html.escape(base.SKILL_VERSION)}）" aria-label="关于 Swipe-Review" aria-haspopup="dialog" aria-controls="about-modal">
      {base.render_brand_icon(16, "compact")}<span class="about-btn-label">关于</span>
    </button>
  </div>
</header>

<div class="timer-alert-banner" id="timer-alert-banner" role="status" aria-live="polite" hidden>
  <span class="timer-alert-text" id="timer-alert-text">⏰ 时间到</span>
  <div class="timer-alert-actions">
    <button type="button" class="timer-alert-btn" id="timer-alert-plus5">+5分钟</button>
    <button type="button" class="timer-alert-btn" id="timer-alert-reset">重置</button>
    <button type="button" class="timer-alert-btn timer-alert-btn-primary" id="timer-alert-dismiss">知道了</button>
  </div>
</div>

<nav class="deck-segbar" id="deck-segbar" aria-label="课程卡片进度">
  {"".join(segs_dom)}
</nav>

<div class="weak-review-bar" id="weak-review-bar" role="region" aria-label="薄弱卡专项复盘" hidden>
  <span class="weak-review-status" id="weak-review-status">★ 薄弱卡专项复盘</span>
  <div class="weak-review-actions">
    <button type="button" class="sc-mini-btn weak-copy-btn" id="copy-weak-md-btn">📋 复制薄弱卡清单</button>
    <button type="button" class="sc-mini-btn" id="exit-weak-filter-btn">全部卡片</button>
  </div>
</div>

<main class="deck-viewport" id="deck-viewport" aria-label="课程卡片流">
  <div class="deck-track" id="deck-track">
    {"".join(cards_dom)}
  </div>
</main>

<footer class="swipe-dock" id="swipe-dock">
  <button type="button" class="dock-btn" id="dock-prev-btn">← <span class="hide-sm">上一张</span></button>
  <button type="button" class="dock-btn dock-btn-stuck" id="dock-stuck-btn">🤔 没听懂</button>
  <button type="button" class="dock-btn dock-btn-next" id="dock-next-btn">开始刷卡 →</button>
</footer>

<div id="landscape-zen-pill" class="landscape-zen-pill" role="toolbar" aria-label="横屏快捷栏">
  <button type="button" class="zen-pill-btn zen-timer-chip" id="zen-timer-chip" title="打开计时器" aria-label="打开计时器" hidden>⏱ <span id="zen-timer-text">15:00</span></button>
  <button type="button" class="zen-pill-btn zen-nav-btn" id="zen-prev-btn" title="上一张" aria-label="上一张">‹</button>
  <button type="button" class="zen-pill-btn zen-nav-btn" id="zen-next-btn" title="下一张" aria-label="下一张">›</button>
  <button type="button" class="zen-pill-btn" id="zen-fs-btn" title="进入全屏" aria-label="切换全屏" aria-pressed="false">⛶</button>
  <button type="button" class="zen-pill-btn" id="zen-toggle-btn" title="展开工具栏" aria-label="展开或收起工具栏" aria-pressed="false">☰</button>
</div>

<div id="focus-exit-pill" class="focus-exit-pill" role="toolbar" aria-label="沉浸全屏快捷栏">
  <button type="button" class="zen-pill-btn focus-timer-chip" id="focus-timer-chip" title="打开计时器" aria-label="打开计时器" hidden>⏱ <span id="focus-timer-text">15:00</span></button>
  <button type="button" class="zen-pill-btn" id="focus-prev-btn" title="上一张" aria-label="上一张">‹</button>
  <button type="button" class="zen-pill-btn" id="focus-next-btn" title="下一张" aria-label="下一张">›</button>
  <button type="button" class="zen-pill-btn focus-exit-btn" id="focus-exit-btn" title="退出沉浸全屏（Esc）" aria-label="退出沉浸全屏">退出全屏</button>
</div>

<div id="fs-fallback-toast" class="fs-fallback-toast" role="status" aria-live="polite" hidden></div>

<div class="idle-reminder-toast" id="idle-reminder-toast" role="status" aria-live="polite" hidden>
  <span class="idle-reminder-msg" id="idle-reminder-msg">⏱ 已久未操作，继续学习吧</span>
  <div class="idle-toast-actions">
    <button type="button" class="idle-toast-btn idle-toast-btn-primary" id="idle-resume-btn">继续学习</button>
    <button type="button" class="idle-toast-btn" id="idle-disable-btn">关闭提醒</button>
  </div>
</div>

<div class="drawer-backdrop" id="drawer-backdrop" hidden></div>

<aside class="drawer-panel drawer-side" id="deck-drawer" role="dialog" aria-modal="true" aria-labelledby="toc-drawer-heading" hidden>
  <div class="drawer-head">
    <h3 id="toc-drawer-heading">课程目录（{total} 张）</h3>
    <button type="button" class="sc-mini-btn" data-close-drawer>关闭 Esc</button>
  </div>
  <div class="drawer-body">
    {toc_doc_nav}
    <div class="drawer-filter-row">
      <button type="button" class="chip active" id="toc-filter-all" aria-pressed="true">全部</button>
      <button type="button" class="chip" id="toc-filter-weak" aria-pressed="false">仅看薄弱卡 (<span id="toc-weak-num">0</span>)</button>
      <button type="button" class="chip" id="toc-filter-stuck" aria-pressed="false">仅看没听懂 (<span id="toc-stuck-num">0</span>)</button>
    </div>
    <div class="toc-weak-toolbar" id="toc-weak-toolbar" hidden>
      <button type="button" class="sc-mini-btn toc-copy-weak-btn" id="toc-copy-weak-md-btn">📋 复制薄弱卡复盘清单 (Markdown)</button>
    </div>
    <div id="toc-list">{"".join(toc_html_parts)}</div>
    <div class="toc-empty-state" id="toc-empty-state" hidden>太棒了，目前没有标为「没听懂」的卡片</div>
  </div>
</aside>

<section class="drawer-panel drawer-modal" id="rescue-drawer" role="dialog" aria-modal="true" aria-labelledby="rescue-heading" hidden>
  <div class="drawer-head">
    <h3 id="rescue-heading">🤔 这张卡没听懂？</h3>
    <button type="button" class="sc-mini-btn" data-close-drawer>关闭 Esc</button>
  </div>
  <div class="drawer-body">
    <div id="rescue-step-banner" hidden></div>
    <div class="rescue-tier" id="rescue-tier-1" hidden>
      <div class="rescue-tier-label">第 1 层 · 先听老师换个大白话讲一遍</div>
      <div id="rescue-plain-content"></div>
      <div class="rescue-actions" style="margin-top:12px;">
        <button type="button" class="btn-primary" id="rescue-got-it-btn">哦懂了，继续</button>
        <button type="button" class="btn-ghost" id="rescue-show-tier2-btn">还是没懂 → 生成 AI 追问提示词</button>
      </div>
    </div>
    <div class="rescue-tier" id="rescue-tier-2">
      <div class="rescue-tier-label">第 2 层 · 一键复制带完整上下文的 AI 追问提示词</div>
      <div class="muted" style="font-size:0.84rem;">点选你卡住的点（可多选），自动打包黑板原文 LaTeX 公式与这句讲解：</div>
      <div class="rescue-chips" id="rescue-chips">
        <button type="button" class="rescue-chip" data-chip="换个更通俗的大白话和生活类比再讲一遍">大白话/类比</button>
        <button type="button" class="rescue-chip" data-chip="补全每一步的中间推导细节，不要跳步">补全中间推导</button>
        <button type="button" class="rescue-chip" data-chip="给一个最简单的数字例子带我走一遍">最简数字例子</button>
        <button type="button" class="rescue-chip" data-chip="讲清楚这个结论的适用条件、反例和容易踩坑的边界">适用条件与边界</button>
        <button type="button" class="rescue-chip" data-chip="对比前面容易混淆的概念，告诉我怎么快速区分">对比易混概念</button>
        <button type="button" class="rescue-chip" data-chip="告诉我考试里通常怎么出题、第一步怎么识别信号">考试怎么考</button>
      </div>
      <input type="text" class="search-input" id="rescue-custom-note" style="width:100%;margin-top:10px;" placeholder="可选：补一句你具体困惑的地方…">
      <textarea class="rescue-prompt-preview" id="rescue-prompt-preview" style="margin-top:10px;" readonly></textarea>
      <div class="rescue-actions" style="margin-top:10px;">
        <button type="button" class="btn-ghost" id="rescue-unmark-btn" hidden>取消「待追问」标记</button>
        <button type="button" class="btn-ghost" id="rescue-mark-only-btn">仅标记待追问（稍后一起问）</button>
        <button type="button" class="btn-primary" id="rescue-copy-btn">复制提示词并标记待追问</button>
      </div>
    </div>
  </div>
</section>

<section class="drawer-panel drawer-modal shortcuts-modal" id="shortcuts-modal" role="dialog" aria-modal="true" aria-labelledby="shortcuts-heading" hidden>
  <div class="drawer-head">
    <h3 id="shortcuts-heading">{base.render_ui_icon("keyboard", 16)}<span>键盘快捷键速查</span></h3>
    <button type="button" class="sc-mini-btn" data-close-drawer>关闭 Esc</button>
  </div>
  <div class="drawer-body">
    <div class="shortcuts-grid">
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>←</kbd> / <kbd>→</kbd></span><span class="shortcut-desc">上一张 / 下一张卡片</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>Space</kbd></span><span class="shortcut-desc">揭晓下一个挖空 / 继续听讲 / 切下一张</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>Shift</kbd> + <kbd>Space</kbd></span><span class="shortcut-desc">撤回上一步讲解或例题推导</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>1</kbd>–<kbd>4</kbd> 或 <kbd>A</kbd>–<kbd>D</kbd></span><span class="shortcut-desc">在单选快检卡上直接选择对应选项</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>S</kbd></span><span class="shortcut-desc">标星 / 取消当前卡片为薄弱卡</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>W</kbd></span><span class="shortcut-desc">切换「全部卡片 / 仅看薄弱卡」复盘模式</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>U</kbd></span><span class="shortcut-desc">打开当前卡片的「没听懂」救援抽屉</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>T</kbd></span><span class="shortcut-desc">展开 / 收起课程目录抽屉</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>O</kbd></span><span class="shortcut-desc">切换「展开全部（便于截图）」模式</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>F</kbd></span><span class="shortcut-desc">进入 / 退出全屏专注模式</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>?</kbd></span><span class="shortcut-desc">打开 / 关闭本快捷键速查弹窗</span></div>
      <div class="shortcut-row"><span class="shortcut-keys"><kbd>Esc</kbd></span><span class="shortcut-desc">依次关闭弹窗、气泡、抽屉或全屏模式</span></div>
    </div>
  </div>
</section>

<script type="application/json" id="deck-context-data">{safe_ctx_json}</script>
"""

    script = render_template(
        load_asset("swipe_day.js"),
        {"__LANDSCAPE_COMPACT_MQ__": LANDSCAPE_COMPACT_MQ},
    )
    return body, script


def render_day_swipe_html(
    data: dict[str, Any],
    *,
    inline_katex_dir: Path | None = None,
) -> str:
    body_html, page_script = render_day_swipe(data)
    return base.build_html(
        "day",
        data,
        body_html_override=body_html,
        page_script_override=page_script,
        extra_css=SWIPE_CSS,
        body_class="swipe-deck-mode",
        raw_shell=True,
        about_kind="day-swipe",
        inline_katex_dir=inline_katex_dir,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render daily study JSON into a Swipe-Review peeking card-deck HTML"
    )
    parser.add_argument("source", type=Path, help="Input daily JSON file")
    parser.add_argument("output", type=Path, help="Output HTML file")
    parser.add_argument("--no-lint", action="store_true", help="Skip post-render static lint checks")
    parser.add_argument("--auto-fix", action="store_true", help="Auto-fix safe cloze/math issues before rendering")
    parser.add_argument("--write-fix", action="store_true", help="Write auto-fixed JSON back to the source file")
    parser.add_argument("--strict", action="store_true", help="Treat lint warnings as errors")
    parser.add_argument("--no-katex", action="store_true", help="Skip KaTeX dry-run during static lint")
    parser.add_argument(
        "--inline-katex",
        type=Path,
        default=None,
        help="Path to local KaTeX dist directory to inline CSS/JS/fonts for 100%% offline HTML",
    )
    args = parser.parse_args()

    pipeline_params = inspect.signature(run_render_pipeline).parameters
    extra_kwargs: dict[str, Any] = {}
    if "write_fix" in pipeline_params:
        extra_kwargs["write_fix"] = args.write_fix
    if "strict" in pipeline_params:
        extra_kwargs["strict"] = args.strict
    if "check_katex" in pipeline_params:
        extra_kwargs["check_katex"] = not args.no_katex
    elif "no_katex" in pipeline_params:
        extra_kwargs["no_katex"] = args.no_katex

    run_render_pipeline(
        args.source,
        args.output,
        render_fn=lambda data, _kind: (
            render_day_swipe_html(data, inline_katex_dir=args.inline_katex),
            "day · swipe-review v3 blackboard-left+teacher-right+sfx",
        ),
        kind="day",
        no_lint=args.no_lint,
        auto_fix=args.auto_fix or args.write_fix,
        **extra_kwargs,
    )


if __name__ == "__main__":
    main()
