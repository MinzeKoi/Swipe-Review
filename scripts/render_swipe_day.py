#!/usr/bin/env python3
"""Swipe-Review Niri-style peeking horizontal card-deck renderer for daily lessons.

Builds a self-contained single-file HTML page that keeps the active card centered
while peeking portions of the previous and next cards on the left and right edges.
Supports:
- 8 card types: intro, concept (atomic + ==cloze==), pitfall, quick_check, widget,
  step-by-step worked example (with per-step "? 这步没懂"), full interactive
  exercise (100% reusing render_study_html.render_exercise_card), and review/submit.
- Backward compatibility with legacy daily JSON (plain string lists for explanation
  and pitfalls, no quick_checks/plain/cloze).
- Two-tier "没听懂" rescue drawer: Tier 1 offline plain/analogy view + Tier 2
  context-rich AI prompt generator backed by embedded pristine raw LaTeX/Markdown.
- Toggleable Overview / Expand-All mode for full-page screenshots and scanning.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import render_study_html as base  # noqa: E402

BOLD_PREFIX_RE = re.compile(r"^\*\*([^*]{2,42})\*\*\s*[：:]\s*")

SWIPE_CSS = r"""
:root {
  --topbar-h: 58px;
  --segbar-h: 22px;
  --dock-h: 66px;
  --card-w: min(820px, 68vw);
  --card-gap: 22px;
  --stage-h: calc(100dvh - var(--topbar-h) - var(--segbar-h) - var(--dock-h));
}
@media (max-width: 1023px) {
  :root {
    --card-w: min(680px, 82vw);
    --card-gap: 14px;
  }
}
@media (max-width: 640px) {
  :root {
    --topbar-h: 54px;
    --dock-h: 64px;
    --card-w: calc(100vw - 36px);
    --card-gap: 10px;
  }
}

body.swipe-deck-mode {
  background: var(--bg);
  color: var(--text);
  overflow: hidden;
  height: 100dvh;
}
body.swipe-deck-mode.overview-mode {
  overflow-y: auto;
  height: auto;
  min-height: 100dvh;
}

/* Top bar */
.swipe-topbar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: var(--topbar-h);
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 16px;
  background: color-mix(in srgb, var(--surface) 88%, transparent);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
}
.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  flex: 1;
}
.topbar-brand {
  font-size: 0.72rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 3px 8px;
  border-radius: 6px;
  flex-shrink: 0;
}
.topbar-title {
  font-size: 0.96rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.topbar-counter {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.82rem;
  font-weight: 700;
  color: var(--muted);
  background: var(--surface-soft);
  padding: 3px 9px;
  border-radius: 999px;
  flex-shrink: 0;
}
.topbar-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}
.topbar-btn {
  border: 1px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  border-radius: 999px;
  padding: 5px 11px;
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  transition: all 0.16s ease;
  white-space: nowrap;
}
.topbar-btn:hover { border-color: var(--accent); color: var(--accent); }
.topbar-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .topbar-btn.active { color: #102018; }
.stuck-pill-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  background: var(--amber);
  color: #fff;
}
:root[data-theme="dark"] .stuck-pill-count { color: #1F1507; }

/* Segmented progress bar */
.deck-segbar {
  position: fixed;
  top: var(--topbar-h);
  left: 0;
  right: 0;
  height: var(--segbar-h);
  z-index: 39;
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 0 16px;
  background: color-mix(in srgb, var(--bg) 92%, transparent);
  backdrop-filter: blur(8px);
}
.deck-seg {
  flex: 1 1 0;
  height: 5px;
  border-radius: 999px;
  border: none;
  padding: 0;
  cursor: pointer;
  background: var(--border);
  transition: height 0.16s ease, background 0.18s ease, transform 0.16s ease;
  position: relative;
}
.deck-seg:hover { height: 9px; }
.deck-seg.is-visited { background: color-mix(in srgb, var(--accent) 52%, var(--border)); }
.deck-seg.is-wrong { background: var(--warn); }
.deck-seg.is-stuck { background: var(--amber); }
.deck-seg.is-current {
  height: 9px;
  background: var(--accent);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 26%, transparent);
}
.deck-seg.is-current.is-stuck { background: var(--amber); }

/* Stage & Niri-style peeking track */
.deck-viewport {
  position: fixed;
  top: calc(var(--topbar-h) + var(--segbar-h));
  left: 0;
  right: 0;
  height: var(--stage-h);
  overflow: hidden;
  overflow: clip;
  touch-action: pan-y;
}
.deck-track {
  display: flex;
  align-items: stretch;
  gap: var(--card-gap);
  height: 100%;
  padding: 12px 0 16px;
  transform: translate3d(0, 0, 0);
  transition: transform 0.36s cubic-bezier(0.22, 1, 0.36, 1);
  will-change: transform;
}
.deck-track.is-dragging {
  transition: none !important;
  cursor: grabbing;
}

.swipe-card {
  flex: 0 0 var(--card-w);
  width: var(--card-w);
  height: 100%;
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1.5px solid var(--border);
  border-radius: 20px;
  box-shadow: var(--shadow);
  overflow: hidden;
  transition: opacity 0.28s ease, transform 0.3s cubic-bezier(0.22, 1, 0.36, 1),
              border-color 0.24s ease, box-shadow 0.28s ease;
  position: relative;
}
.swipe-card.is-active {
  opacity: 1;
  transform: scale(1);
  border-color: color-mix(in srgb, var(--accent) 72%, var(--border));
  box-shadow: var(--shadow-active);
  z-index: 2;
}
.swipe-card.is-active.is-card-stuck {
  border-color: var(--amber);
}
.swipe-card.is-inactive {
  opacity: 0.52;
  transform: scale(0.966);
  cursor: pointer;
}
.swipe-card.is-inactive:hover {
  opacity: 0.78;
}
.swipe-card.is-inactive .swipe-card-inner {
  pointer-events: none;
  user-select: none;
}
.swipe-card.is-far {
  opacity: 0.35;
}

.swipe-card-inner {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 22px 26px 28px;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: var(--border) transparent;
}
.swipe-card-inner::-webkit-scrollbar { width: 6px; }
.swipe-card-inner::-webkit-scrollbar-thumb { background: var(--border); border-radius: 999px; }

@media (max-width: 640px) {
  .swipe-card { border-radius: 16px; }
  .swipe-card-inner { padding: 16px 16px 24px; }
  .topbar-brand { display: none; }
  .hide-sm { display: none !important; }
}

/* Card Header */
.sc-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--surface-soft);
}
.sc-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.sc-index {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.76rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .sc-index { color: #102018; }
.sc-kind {
  font-size: 0.76rem;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--surface-soft);
  color: var(--muted);
}
.sc-kind-concept { background: var(--accent-soft); color: var(--accent); }
.sc-kind-pitfall { background: var(--amber-soft); color: var(--amber); }
.sc-kind-quick_check { background: var(--accent-soft); color: var(--accent); }
.sc-kind-example { background: var(--pill-subtle-bg); color: var(--text); }
.sc-kind-exercise { background: var(--warn-soft); color: var(--warn); }
.sc-kind-widget { background: var(--accent-soft); color: var(--accent); }
.sc-stuck-tag {
  font-size: 0.76rem;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--amber-soft);
  color: var(--amber);
}
.sc-head-tools {
  display: flex;
  align-items: center;
  gap: 6px;
}
.sc-mini-btn {
  border: 1px solid var(--border);
  background: var(--surface-elevated);
  color: var(--muted);
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.15s ease;
}
.sc-mini-btn:hover { border-color: var(--accent); color: var(--accent); }
.sc-title {
  margin: 0 0 14px;
  font-size: 1.28rem;
  line-height: 1.4;
}
.sc-body {
  font-size: 1rem;
  line-height: 1.85;
}
.sc-body p { margin: 0 0 12px; }
.sc-body p:last-child { margin-bottom: 0; }

/* Intro card */
.intro-hero {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.intro-title {
  margin: 4px 0 6px;
  font-size: 1.62rem;
  line-height: 1.32;
}
.intro-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.intro-goals {
  background: var(--surface-inset);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  border-radius: 12px;
  padding: 14px 16px;
}
.intro-goals h3 {
  margin: 0 0 8px;
  font-size: 0.96rem;
  color: var(--accent);
}
.intro-tips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 0.82rem;
  color: var(--muted);
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--surface-soft);
}
.intro-tips kbd {
  font-family: ui-monospace, SFMono-Regular, monospace;
  font-size: 0.78rem;
  padding: 1px 6px;
  border-radius: 5px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  color: var(--text);
}

/* Concept card extras */
.concept-panel {
  padding: 18px 20px;
  border-radius: 14px;
  background: var(--surface-inset);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
}
.takeaway-bar {
  margin-top: 14px;
  padding: 11px 14px;
  border-radius: 11px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 0.94rem;
  font-weight: 600;
}
.plain-fold {
  margin-top: 14px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-card);
  overflow: hidden;
}
.plain-fold summary {
  padding: 10px 14px;
  cursor: pointer;
  font-weight: 600;
  font-size: 0.9rem;
  color: var(--accent);
  list-style: none;
  display: flex;
  align-items: center;
  gap: 6px;
}
.plain-fold summary::-webkit-details-marker { display: none; }
.plain-fold-body {
  padding: 2px 14px 14px;
  font-size: 0.95rem;
  line-height: 1.78;
  color: var(--text);
  border-top: 1px solid var(--surface-soft);
}
.analogy-line {
  margin-top: 8px;
  padding: 8px 12px;
  border-radius: 9px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 0.92rem;
}

/* Pitfall card */
.pitfall-grid {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.pitfall-box {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid var(--border);
  line-height: 1.8;
}
.pitfall-trap {
  background: var(--callout-warn-bg);
  border-left: 4px solid var(--warn);
}
.pitfall-fix {
  background: var(--accent-soft);
  border-left: 4px solid var(--accent);
}
.pitfall-amber {
  background: var(--amber-soft);
  border-left: 4px solid var(--amber);
}
.pitfall-label {
  display: inline-block;
  font-size: 0.78rem;
  font-weight: 800;
  margin-bottom: 5px;
  letter-spacing: 0.02em;
}
.pitfall-trap .pitfall-label { color: var(--warn); }
.pitfall-fix .pitfall-label { color: var(--accent); }
.pitfall-amber .pitfall-label { color: var(--amber); }

/* Quick check card */
.qc-options {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 16px;
}
.qc-option {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: 100%;
  text-align: left;
  padding: 13px 16px;
  border-radius: 12px;
  border: 1.5px solid var(--border);
  background: var(--surface-card);
  color: var(--text);
  cursor: pointer;
  font-family: inherit;
  font-size: 0.96rem;
  line-height: 1.6;
  transition: all 0.16s ease;
}
.qc-option:hover:not(:disabled) {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.qc-letter {
  flex: 0 0 26px;
  height: 26px;
  border-radius: 8px;
  background: var(--surface-soft);
  color: var(--muted);
  font-family: ui-monospace, monospace;
  font-size: 0.82rem;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-top: 1px;
}
.qc-option.is-correct {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.qc-option.is-correct .qc-letter {
  background: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .qc-option.is-correct .qc-letter { color: #102018; }
.qc-option.is-wrong {
  border-color: var(--warn);
  background: var(--warn-soft);
}
.qc-option.is-wrong .qc-letter {
  background: var(--warn);
  color: #fff;
}
.qc-feedback {
  margin-top: 14px;
  padding: 13px 16px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface-inset);
  line-height: 1.75;
}
.qc-feedback.is-correct { border-left: 4px solid var(--accent); }
.qc-feedback.is-wrong { border-left: 4px solid var(--warn); }
.qc-feedback-head {
  font-weight: 800;
  margin-bottom: 4px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.qc-feedback.is-correct .qc-feedback-head { color: var(--accent); }
.qc-feedback.is-wrong .qc-feedback-head { color: var(--warn); }

/* Example card */
.ex-flat {
  border: none;
  background: transparent;
  padding: 0;
  margin: 0;
}
.ex-prompt-pinned {
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--surface-inset);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  margin-bottom: 14px;
}
.step-row-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.step-row-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}
.step-stuck-btn {
  border: 1px solid color-mix(in srgb, var(--amber) 45%, var(--border));
  background: var(--amber-soft);
  color: var(--amber);
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 0.74rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
  flex-shrink: 0;
  transition: all 0.15s ease;
}
.step-stuck-btn:hover {
  background: var(--amber);
  color: #fff;
}
:root[data-theme="dark"] .step-stuck-btn:hover { color: #1F1507; }

/* Exercise card inside deck */
.swipe-card .exercise-card {
  background: var(--surface-inset);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 16px 18px;
}

/* Review card */
.review-stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
  margin: 14px 0;
}
.stat-tile {
  padding: 12px 14px;
  border-radius: 12px;
  background: var(--surface-inset);
  border: 1px solid var(--border);
}
.stat-num {
  font-family: ui-monospace, SFMono-Regular, monospace;
  font-size: 1.38rem;
  font-weight: 800;
  color: var(--accent);
}
.stat-tile.is-amber .stat-num { color: var(--amber); }
.stat-label { font-size: 0.8rem; color: var(--muted); }
.review-stuck-box {
  margin-top: 14px;
  padding: 14px 16px;
  border-radius: 12px;
  background: var(--amber-soft);
  border: 1px solid color-mix(in srgb, var(--amber) 45%, var(--border));
}
.review-stuck-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}
.review-stuck-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--border);
  font-size: 0.9rem;
}
.review-actions {
  margin-top: 16px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

/* Bottom fixed dock */
.swipe-dock {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  height: var(--dock-h);
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 0 16px;
  background: color-mix(in srgb, var(--surface) 90%, transparent);
  backdrop-filter: blur(12px);
  border-top: 1px solid var(--border);
}
.dock-btn {
  height: 42px;
  padding: 0 18px;
  border-radius: 999px;
  border: 1.5px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  font-family: inherit;
  font-size: 0.92rem;
  font-weight: 700;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: all 0.16s ease;
  white-space: nowrap;
}
.dock-btn:hover:not(:disabled) {
  border-color: var(--accent);
  transform: translateY(-1px);
}
.dock-btn:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}
.dock-btn-next {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
  min-width: 128px;
  justify-content: center;
}
:root[data-theme="dark"] .dock-btn-next { color: #102018; }
.dock-btn-stuck {
  border-color: color-mix(in srgb, var(--amber) 50%, var(--border));
  color: var(--amber);
}
.dock-btn-stuck.is-marked {
  background: var(--amber);
  border-color: var(--amber);
  color: #fff;
}
:root[data-theme="dark"] .dock-btn-stuck.is-marked { color: #1F1507; }
@media (max-width: 480px) {
  .dock-btn { padding: 0 13px; font-size: 0.85rem; height: 40px; }
  .dock-btn-next { min-width: 102px; }
}

/* Drawers & Backdrop */
.drawer-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(15, 22, 18, 0.42);
  backdrop-filter: blur(2px);
  z-index: 60;
}
.drawer-panel {
  position: fixed;
  z-index: 61;
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--border);
  box-shadow: 0 20px 56px rgba(0, 0, 0, 0.28);
  display: flex;
  flex-direction: column;
  max-height: 92dvh;
}
.drawer-side {
  top: 0;
  right: 0;
  bottom: 0;
  width: min(400px, 92vw);
  max-height: 100dvh;
  border-radius: 18px 0 0 18px;
}
.drawer-modal {
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  width: min(640px, 94vw);
  border-radius: 20px;
}
.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
}
.drawer-head h3 { margin: 0; font-size: 1.06rem; }
.drawer-body {
  padding: 16px 20px 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.drawer-filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.toc-unit-title {
  font-size: 0.78rem;
  font-weight: 800;
  color: var(--muted);
  margin: 10px 0 6px;
  letter-spacing: 0.03em;
}
.toc-item {
  width: 100%;
  text-align: left;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-card);
  color: var(--text);
  cursor: pointer;
  font-family: inherit;
  font-size: 0.88rem;
  margin-bottom: 6px;
  transition: all 0.14s ease;
}
.toc-item:hover { border-color: var(--accent); }
.toc-item.is-current {
  border-color: var(--accent);
  background: var(--accent-soft);
  font-weight: 700;
}
.toc-dot {
  width: 9px;
  height: 9px;
  border-radius: 999px;
  background: var(--border);
  flex-shrink: 0;
}
.toc-dot.is-visited { background: var(--accent); }
.toc-dot.is-stuck { background: var(--amber); }
.toc-dot.is-wrong { background: var(--warn); }
.toc-item-title {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.toc-item-kind {
  font-size: 0.72rem;
  color: var(--muted);
  flex-shrink: 0;
}

/* Rescue drawer tiers */
.rescue-tier {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface-inset);
}
.rescue-tier-label {
  font-size: 0.76rem;
  font-weight: 800;
  color: var(--accent);
  margin-bottom: 6px;
  letter-spacing: 0.03em;
}
.rescue-step-badge {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  background: var(--amber-soft);
  color: var(--amber);
}
.rescue-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 8px;
}
.rescue-chip {
  border: 1px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  border-radius: 999px;
  padding: 5px 11px;
  font-size: 0.82rem;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.14s ease;
}
.rescue-chip:hover { border-color: var(--amber); }
.rescue-chip.active {
  background: var(--amber);
  border-color: var(--amber);
  color: #fff;
  font-weight: 700;
}
:root[data-theme="dark"] .rescue-chip.active { color: #1F1507; }
.rescue-prompt-preview {
  width: 100%;
  min-height: 150px;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 12px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.8rem;
  line-height: 1.55;
  background: var(--surface-elevated);
  color: var(--text);
  resize: vertical;
}
.rescue-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  justify-content: flex-end;
}

/* Overview / Expand-All mode (for full-page screenshots & scanning) */
body.overview-mode .deck-viewport {
  position: static;
  top: auto;
  height: auto;
  overflow: visible;
  margin-top: calc(var(--topbar-h) + var(--segbar-h));
}
body.overview-mode .deck-track {
  flex-direction: column;
  align-items: center;
  transform: none !important;
  height: auto;
  padding: 20px 16px 64px;
  gap: 18px;
}
body.overview-mode .swipe-card {
  width: min(880px, 100%);
  flex: none;
  height: auto;
  opacity: 1 !important;
  transform: none !important;
  cursor: default !important;
}
body.overview-mode .swipe-card-inner {
  overflow: visible;
  pointer-events: auto !important;
  user-select: text !important;
}
body.overview-mode .swipe-dock {
  display: none !important;
}
body.overview-mode .deck-segbar {
  display: none !important;
}
body.overview-mode .deck-viewport {
  margin-top: var(--topbar-h);
}

@media (prefers-reduced-motion: reduce) {
  .deck-track, .swipe-card, .deck-seg, .cloze-chip .cloze-inner {
    transition: none !important;
  }
}
"""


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
        return "\n".join(str(v).strip() for v in value if str(v).strip())
    return str(value).strip()


def _has_cloze(text: str) -> bool:
    return bool(re.search(r"==[^=\n](?:[^\n]*?[^=\n])?==", text))


def _render_card_head(
    idx: int,
    total: int,
    card: dict[str, Any],
    *,
    has_clozes: bool = False,
) -> str:
    kind = card["kind"]
    kind_label = card["kind_label"]
    unit_label = card.get("unit_short", "")
    tools = []
    if has_clozes:
        tools.append(
            '<button type="button" class="sc-mini-btn card-cloze-toggle" '
            'data-revealed-all="false">揭晓全部挖空</button>'
        )
    if kind != "intro" and kind != "review":
        tools.append(
            f'<button type="button" class="sc-mini-btn card-stuck-inline" '
            f'data-card-id="{base.esc_attr(card["id"])}">没懂?</button>'
        )
    unit_pill = f'<span class="pill pill-subtle">{html.escape(unit_label)}</span>' if unit_label else ""
    tools_html = f'<div class="sc-head-tools">{"".join(tools)}</div>' if tools else ""
    return (
        f'<div class="sc-head">'
        f'<div class="sc-meta">'
        f'<span class="sc-index">{idx:02d} / {total:02d}</span>'
        f'<span class="sc-kind sc-kind-{base.esc_attr(kind)}">{html.escape(kind_label)}</span>'
        f'{unit_pill}'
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
        '<summary>💡 先看大白话 / 直觉解释</summary>'
        f'<div class="plain-fold-body">{"".join(parts)}</div>'
        '</details>'
    )


def build_deck_cards(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Compile daily lesson JSON (new atomic or legacy) into ordered swipe cards."""
    cards: list[dict[str, Any]] = []
    context_map: dict[str, dict[str, Any]] = {}
    lesson_title = str(data.get("title", "每日课程"))

    def register(
        card_id: str,
        kind: str,
        kind_label: str,
        title: str,
        body_html: str,
        *,
        unit_id: str = "INTRO",
        unit_title: str = "课程导览",
        unit_short: str = "",
        raw_text: str = "",
        plain: str = "",
        analogy: str = "",
        has_clozes: bool = False,
        steps_ctx: list[dict[str, Any]] | None = None,
        quiz_answer: int | None = None,
        quiz_title: str = "",
    ) -> None:
        prev_card = cards[-1] if cards else None
        prev_ctx = context_map.get(prev_card["id"], {}) if prev_card else {}
        prev_summary = ""
        if prev_ctx.get("rawText"):
            prev_summary = re.sub(r"\s+", " ", prev_ctx["rawText"]).strip()[:140]
        cards.append({
            "id": card_id,
            "kind": kind,
            "kind_label": kind_label,
            "title": title,
            "html": body_html,
            "unit_id": unit_id,
            "unit_title": unit_title,
            "unit_short": unit_short,
            "has_clozes": has_clozes,
        })
        ctx: dict[str, Any] = {
            "id": card_id,
            "lessonTitle": lesson_title,
            "kind": kind,
            "kindLabel": kind_label,
            "unitTitle": unit_title,
            "title": title,
            "rawText": raw_text.strip(),
            "plain": plain.strip(),
            "analogy": analogy.strip(),
            "prevTitle": prev_card["title"] if prev_card else "",
            "prevSummary": prev_summary,
        }
        if steps_ctx is not None:
            ctx["steps"] = steps_ctx
        if quiz_answer is not None:
            ctx["quizAnswer"] = quiz_answer
            ctx["quizTitle"] = quiz_title or title
        context_map[card_id] = ctx

    # 1. Intro / Map card
    pills = []
    for key, cls in [("date", "pill"), ("mode", "pill pill-accent"), ("duration", "pill")]:
        if data.get(key):
            pills.append(f'<span class="{cls}">{html.escape(str(data[key]))}</span>')
    goals = data.get("goals", [])
    goals_li = "".join(f"<li>{base.render_inline(str(g))}</li>" for g in goals)
    prereq_tags = "".join(f'<span class="mini-tag">{base.render_inline(str(p))}</span>' for p in data.get("prerequisites", []))
    map_cfg = data.get("map")
    map_html = ""
    if isinstance(map_cfg, dict) and map_cfg.get("steps"):
        steps_nodes = "".join(
            f'<div class="path-node"><div class="path-num">{i+1:02d}</div>'
            f'<div class="path-title">{base.render_inline(str(s.get("title", "")))}</div>'
            f'<div class="path-detail">{base.render_inline(str(s.get("detail", "")))}</div></div>'
            for i, s in enumerate(map_cfg["steps"])
        )
        map_title = html.escape(str(map_cfg.get("title", "今日学习路径")))
        map_html = f'<div><h3 style="margin:6px 0 4px;">{map_title}</h3><div class="path-grid">{steps_nodes}</div></div>'

    intro_html = (
        '<div class="intro-hero">'
        f'<div class="intro-meta-row">{"".join(pills)}</div>'
        f'<h1 class="intro-title">{base.render_inline(lesson_title)}</h1>'
        + (f'<div class="intro-goals"><h3>今日目标</h3><ul>{goals_li}</ul></div>' if goals_li else "")
        + (f'<div class="tag-row"><span class="k">前置知识：</span>{prereq_tags}</div>' if prereq_tags else "")
        + (f'<div class="callout"><strong>完成标准：</strong>{base.render_inline(str(data["completion_criteria"]))}</div>' if data.get("completion_criteria") else "")
        + map_html
        + '<div class="intro-tips">'
        '<span>🖱️ 点击左右露边卡切卡</span>'
        '<span>👆 触控左右滑卡</span>'
        '<span><kbd>←</kbd><kbd>→</kbd> 翻页</span>'
        '<span><kbd>Space</kbd> 揭晓挖空/下一步</span>'
        '<span><kbd>U</kbd> 没听懂</span>'
        '</div>'
        '</div>'
    )
    register(
        "card-intro",
        "intro",
        "今日导览",
        lesson_title,
        intro_html,
        unit_id="INTRO",
        unit_title="课程导览",
        unit_short="导览",
        raw_text=_to_plain_text(goals),
    )

    for w_idx, w in enumerate(data.get("widgets") or [], start=1):
        w_title = str(w.get("title", f"交互实验 {w_idx}")) if isinstance(w, dict) else f"交互实验 {w_idx}"
        w_cap = str(w.get("caption", "")) if isinstance(w, dict) else ""
        w_plain = str(w.get("plain", "")) if isinstance(w, dict) else ""
        register(
            f"card-top-widget-{w_idx}",
            "widget",
            "交互实验",
            w_title,
            f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>'
            + base.render_widgets([w])
            + _render_plain_fold(w_plain),
            unit_id="INTRO",
            unit_title="课程导览",
            unit_short="实验",
            raw_text=f"{w_title}\n{w_cap}",
            plain=w_plain,
        )

    # 2. Units
    for u_idx, u in enumerate(data.get("units", []), start=1):
        uid = str(u.get("id", f"U{u_idx}"))
        utitle = str(u.get("title", f"单元 {u_idx}"))
        ushort = f"单元 {u_idx}"

        # Atomic concept cards
        raw_exp = u.get("explanation")
        exp_items: list[Any]
        if isinstance(raw_exp, list):
            exp_items = [x for x in raw_exp if x]
        elif raw_exp:
            exp_items = base.as_paragraphs(raw_exp)
        else:
            exp_items = []

        for e_idx, item in enumerate(exp_items, start=1):
            if isinstance(item, dict):
                c_title = str(item.get("title") or f"{ushort} · 核心概念 {e_idx}")
                c_body_raw = _to_plain_text(item.get("body") or item.get("content") or item.get("text"))
                c_plain = _to_plain_text(item.get("plain"))
                c_analogy = _to_plain_text(item.get("analogy"))
                c_takeaway = _to_plain_text(item.get("takeaway"))
            else:
                c_body_raw = str(item).strip()
                c_title = _extract_legacy_title(c_body_raw, f"{ushort} · 核心要点 {e_idx}")
                c_plain = ""
                c_analogy = ""
                c_takeaway = ""

            has_c = _has_cloze(c_body_raw) or _has_cloze(c_takeaway)
            card_html = (
                f'<h2 class="sc-title">{base.render_inline(c_title)}</h2>'
                f'<div class="concept-panel sc-body">{base.render_rich_block(c_body_raw)}</div>'
                + (f'<div class="takeaway-bar">一句话记住：{base.render_inline(c_takeaway)}</div>' if c_takeaway else "")
                + _render_plain_fold(c_plain, c_analogy)
            )
            register(
                f"card-{uid}-concept-{e_idx}",
                "concept",
                "核心概念",
                c_title,
                card_html,
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=c_body_raw + (f"\n一句话记住：{c_takeaway}" if c_takeaway else ""),
                plain=c_plain,
                analogy=c_analogy,
                has_clozes=has_c,
            )

        # Pitfall cards
        for p_idx, pit in enumerate(u.get("pitfalls") or [], start=1):
            if isinstance(pit, dict):
                p_title = str(pit.get("title") or f"{ushort} · 高频避坑 {p_idx}")
                p_trap = _to_plain_text(pit.get("trap") or pit.get("mistake") or pit.get("body"))
                p_fix = _to_plain_text(pit.get("fix") or pit.get("rule"))
                p_plain = _to_plain_text(pit.get("plain"))
                has_c = _has_cloze(p_trap) or _has_cloze(p_fix)
                p_html = (
                    f'<h2 class="sc-title">{base.render_inline(p_title)}</h2>'
                    '<div class="pitfall-grid">'
                    + (f'<div class="pitfall-box pitfall-trap"><div class="pitfall-label">⚠ 常见误区</div><div class="sc-body">{base.render_rich_block(p_trap)}</div></div>' if p_trap else "")
                    + (f'<div class="pitfall-box pitfall-fix"><div class="pitfall-label">✓ 正确铁律</div><div class="sc-body">{base.render_rich_block(p_fix)}</div></div>' if p_fix else "")
                    + '</div>'
                    + _render_plain_fold(p_plain)
                )
                raw_p = f"常见误区：{p_trap}\n正确铁律：{p_fix}"
            else:
                p_body = str(pit).strip()
                p_title = _extract_legacy_title(p_body, f"{ushort} · 易错避坑 {p_idx}")
                p_plain = ""
                has_c = _has_cloze(p_body)
                p_html = (
                    f'<h2 class="sc-title">{base.render_inline(p_title)}</h2>'
                    f'<div class="pitfall-box pitfall-amber"><div class="pitfall-label">⚠ 适用条件与易错提醒</div>'
                    f'<div class="sc-body">{base.render_rich_block(p_body)}</div></div>'
                )
                raw_p = p_body

            register(
                f"card-{uid}-pitfall-{p_idx}",
                "pitfall",
                "易错避坑",
                p_title,
                p_html,
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_p,
                plain=p_plain,
                has_clozes=has_c,
            )

        # 3-second Quick-Check cards
        for qc_idx, qc in enumerate(u.get("quick_checks") or [], start=1):
            qc_id = str(qc.get("id") or f"{uid}-QC{qc_idx}")
            card_id = f"card-{qc_id}"
            qc_title = str(qc.get("title") or f"3 秒快检 · {qc_id}")
            qc_prompt = _to_plain_text(qc.get("prompt"))
            qc_opts = [str(o) for o in (qc.get("options") or [])]
            qc_ans = int(qc.get("answer", 0))
            qc_exp = _to_plain_text(qc.get("explanation"))
            qc_plain = _to_plain_text(qc.get("plain"))

            opts_html = "".join(
                f'<button type="button" class="qc-option" data-qc-id="{base.esc_attr(card_id)}" data-opt-idx="{o_idx}">'
                f'<span class="qc-letter">{chr(65 + o_idx)}</span>'
                f'<span>{base.render_inline(opt)}</span>'
                f'</button>'
                for o_idx, opt in enumerate(qc_opts)
            )
            qc_html = (
                f'<div class="quick-check-box" data-qc-id="{base.esc_attr(card_id)}" data-answer="{qc_ans}">'
                f'<h2 class="sc-title">{base.render_inline(qc_title)}</h2>'
                f'<div class="concept-panel sc-body">{base.render_rich_block(qc_prompt)}</div>'
                f'<div class="qc-options">{opts_html}</div>'
                f'<div class="qc-feedback" hidden>'
                f'<div class="qc-feedback-head"><span class="qc-verdict"></span>'
                f'<button type="button" class="sc-mini-btn qc-stuck-btn" data-card-id="{base.esc_attr(card_id)}" hidden>标记待追问</button>'
                f'</div>'
                f'<div class="qc-exp">{base.render_rich_block(qc_exp)}</div>'
                + _render_plain_fold(qc_plain)
                + '</div>'
                '</div>'
            )
            raw_qc = (
                f"题目：{qc_prompt}\n选项：\n"
                + "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(qc_opts))
                + (f"\n解析：{qc_exp}" if qc_exp else "")
            )
            register(
                card_id,
                "quick_check",
                "3 秒快检",
                qc_title,
                qc_html,
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_qc,
                plain=qc_plain,
                quiz_answer=qc_ans,
                quiz_title=qc_title,
            )

        # Interactive widget cards
        for w_idx, w in enumerate(u.get("widgets") or [], start=1):
            w_title = str(w.get("title", f"交互实验 {w_idx}")) if isinstance(w, dict) else f"交互实验 {w_idx}"
            w_cap = str(w.get("caption", "")) if isinstance(w, dict) else ""
            w_plain = str(w.get("plain", "")) if isinstance(w, dict) else ""
            register(
                f"card-{uid}-widget-{w_idx}",
                "widget",
                "交互实验",
                w_title,
                f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>'
                + base.render_widgets([w])
                + _render_plain_fold(w_plain),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=f"{w_title}\n{w_cap}",
                plain=w_plain,
            )

        # Worked example cards (progressive steps + per-step "? 这步没懂")
        for ex_idx, ex in enumerate(u.get("examples") or [], start=1):
            ex_id = str(ex.get("id") or f"{uid}-E{ex_idx}")
            card_id = f"card-{ex_id}"
            ex_title = str(ex.get("title") or f"例题 {ex_idx}")
            ex_src = str(ex.get("source") or "")
            ex_prompt = _to_plain_text(ex.get("prompt"))
            ex_steps = ex.get("steps") or []

            steps_dom = []
            steps_ctx: list[dict[str, Any]] = []
            for s_idx, step in enumerate(ex_steps, start=1):
                if isinstance(step, dict):
                    act_raw = _to_plain_text(step.get("action"))
                    rsn_raw = _to_plain_text(step.get("reason"))
                    stp_plain = _to_plain_text(step.get("plain"))
                    act_html = base.render_rich_block(act_raw)
                    rsn_html = base.render_rich_block(rsn_raw)
                else:
                    act_raw = _to_plain_text(step)
                    rsn_raw = ""
                    stp_plain = ""
                    act_html = base.render_rich_block(act_raw)
                    rsn_html = ""
                steps_ctx.append({"num": s_idx, "action": act_raw, "reason": rsn_raw, "plain": stp_plain})
                steps_dom.append(
                    f'<div class="step-row" data-step-idx="{s_idx}">'
                    f'<div class="step-row-body">'
                    f'<div class="step-row-head">'
                    f'<span class="step-badge">第 {s_idx} 步</span>'
                    f'<button type="button" class="step-stuck-btn" data-card-id="{base.esc_attr(card_id)}" data-step-num="{s_idx}">? 这步没懂</button>'
                    f'</div>'
                    f'<div class="step-action">{act_html}</div>'
                    + (f'<div class="step-reason"><strong>理由：</strong>{rsn_html}</div>' if rsn_html else "")
                    + '</div></div>'
                )

            ex_html = (
                f'<div class="example-box ex-flat">'
                f'<div class="ex-head">'
                f'<div class="ex-title-wrap"><span class="pill pill-accent">分步例题</span>'
                + (f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else "")
                + '</div>'
                '<div class="step-controls">'
                '<button type="button" class="btn-ghost step-next-btn">逐步显示</button>'
                '<button type="button" class="btn-ghost step-all-btn">展开全部</button>'
                '</div></div>'
                f'<h2 class="sc-title" style="margin-top:10px;">{base.render_inline(ex_title)}</h2>'
                f'<div class="ex-prompt-pinned sc-body">{base.render_rich_block(ex_prompt)}</div>'
                f'<div class="steps-container" data-visible-steps="{len(ex_steps)}">'
                '<div class="steps-hint">先自己想一想第一步怎么起手，再按 <kbd>Space</kbd> 或点右上角「显示第 1 步」推进；哪步卡住了直接点该步右上角「? 这步没懂」。</div>'
                f'{"".join(steps_dom)}</div>'
                + (f'<div class="callout" style="margin-top:12px;"><strong>结果检验：</strong>{base.render_inline(str(ex["check"]))}</div>' if ex.get("check") else "")
                + (f'<div class="callout warn" style="margin-top:10px;"><strong>适用边界：</strong>{base.render_inline(str(ex["boundaries"]))}</div>' if ex.get("boundaries") else "")
                + '</div>'
            )
            register(
                card_id,
                "example",
                "分步例题",
                ex_title,
                ex_html,
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=ex_prompt,
                steps_ctx=steps_ctx,
            )

        # Exercise cards (100% reuse render_exercise_card)
        for q_idx, ex in enumerate(u.get("exercises") or [], start=1):
            ex_id = str(ex.get("id") or f"{uid}-Q{q_idx}")
            ex_type = str(ex.get("type") or "练习")
            ex_title = f"{ex_id}｜{ex_type}"
            ex_card_html = (
                f'<h2 class="sc-title">{base.render_inline(ex_title)}</h2>'
                + base.render_exercise_card(ex, f"{uid}-Q{q_idx}")
            )
            register(
                f"card-{ex_id}",
                "exercise",
                "实战练习",
                ex_title,
                ex_card_html,
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=_to_plain_text(ex.get("prompt")),
            )

    # 3. Mixed exercises
    for m_idx, ex in enumerate(data.get("mixed_exercises") or [], start=1):
        ex_id = str(ex.get("id") or f"M{m_idx}")
        ex_type = str(ex.get("type") or "跨单元混合题")
        ex_title = f"{ex_id}｜{ex_type}"
        ex_card_html = (
            f'<h2 class="sc-title">{base.render_inline(ex_title)}</h2>'
            + base.render_exercise_card(ex, f"M{m_idx}")
        )
        register(
            f"card-{ex_id}",
            "exercise",
            "跨单元综合",
            ex_title,
            ex_card_html,
            unit_id="MIXED",
            unit_title="跨单元综合",
            unit_short="综合",
            raw_text=_to_plain_text(ex.get("prompt")),
        )

    # 4. Review & Submit card
    review_pts = data.get("review_points") or []
    pts_html = "".join(
        f'<div class="concept-panel" style="padding:12px 15px;margin-bottom:8px;">'
        f'<strong>{i:02d}</strong> · {base.render_inline(str(pt))}</div>'
        for i, pt in enumerate(review_pts, start=1)
    )
    review_html = (
        '<h2 class="sc-title">今日复盘与反馈提交</h2>'
        '<div class="review-stats-grid">'
        '<div class="stat-tile"><div class="stat-num" id="stat-visited">0</div><div class="stat-label">已刷卡片</div></div>'
        '<div class="stat-tile"><div class="stat-num" id="stat-qc">-</div><div class="stat-label">快检答对</div></div>'
        '<div class="stat-tile"><div class="stat-num" id="stat-ex">0</div><div class="stat-label">已自评练习</div></div>'
        '<div class="stat-tile is-amber"><div class="stat-num" id="stat-stuck">0</div><div class="stat-label">没听懂 / 待追问</div></div>'
        '</div>'
        + (f'<div><h3 style="margin:12px 0 8px;">核心要点速记</h3>{pts_html}</div>' if pts_html else "")
        + '<div class="review-stuck-box" id="review-stuck-box" hidden>'
        '<strong>🤔 本节标记「没听懂 / 待追问」的卡片</strong>'
        '<div class="review-stuck-list" id="review-stuck-list"></div>'
        '</div>'
        '<div class="review-actions">'
        '<button type="button" class="btn-primary day-copy-trigger">复制今日完整学习反馈</button>'
        '<button type="button" class="btn-ghost" id="review-overview-btn">展开全部（便于截图）</button>'
        '</div>'
        '<p class="muted" style="margin-top:10px;font-size:0.86rem;">复制结果会保留全部 Typst 公式、图片作答占位标注、快检错题以及「没听懂」卡片清单，直接粘贴给 AI 即可继续答疑或批改。</p>'
    )
    register(
        "card-review",
        "review",
        "收尾复盘",
        "今日复盘与反馈提交",
        review_html,
        unit_id="REVIEW",
        unit_title="收尾复盘",
        unit_short="复盘",
        raw_text=_to_plain_text(review_pts),
    )

    return cards, context_map


def render_day_swipe(data: dict[str, Any]) -> tuple[str, str]:
    cards, context_map = build_deck_cards(data)
    total = len(cards)
    lesson_title = str(data.get("title", "每日课程"))

    cards_dom = []
    segs_dom = []
    toc_groups: list[tuple[str, list[tuple[int, dict[str, Any]]]]] = []
    group_idx: dict[str, int] = {}

    for idx, card in enumerate(cards):
        cards_dom.append(
            f'<article class="swipe-card" data-card-idx="{idx}" data-card-id="{base.esc_attr(card["id"])}" '
            f'data-card-kind="{base.esc_attr(card["kind"])}" id="{base.esc_attr(card["id"])}">'
            f'<div class="swipe-card-inner">'
            f'{_render_card_head(idx + 1, total, card, has_clozes=card["has_clozes"])}'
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
        toc_html_parts.append(f'<div class="toc-unit-title">{html.escape(ut)}</div>')
        for idx, card in items:
            toc_html_parts.append(
                f'<button type="button" class="toc-item" data-toc-idx="{idx}" data-card-id="{base.esc_attr(card["id"])}">'
                f'<span class="toc-dot"></span>'
                f'<span class="toc-item-title">{idx + 1:02d} · {html.escape(card["title"])}</span>'
                f'<span class="toc-item-kind">{html.escape(card["kind_label"])}</span>'
                f'</button>'
            )

    safe_ctx_json = json.dumps(context_map, ensure_ascii=False).replace("</", "<\\/")

    body = f"""
<header class="swipe-topbar">
  <div class="topbar-left">
    <span class="topbar-brand">Swipe-Review</span>
    <span class="topbar-title" title="{base.esc_attr(lesson_title)}">{html.escape(lesson_title)}</span>
    <span class="topbar-counter" id="topbar-counter">01 / {total:02d}</span>
  </div>
  <div class="topbar-actions">
    <button type="button" class="topbar-btn" id="open-toc-btn">目录 <span class="stuck-pill-count" id="topbar-stuck-count" hidden>0</span></button>
    <button type="button" class="topbar-btn" id="toggle-overview-btn">展开全部</button>
    <button type="button" class="topbar-btn theme-toggle-btn" data-theme-toggle title="切换浅色/深色主题">🌓</button>
  </div>
</header>

<div class="deck-segbar" id="deck-segbar" role="tablist" aria-label="课程卡片进度">
  {"".join(segs_dom)}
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

<div class="drawer-backdrop" id="drawer-backdrop" hidden></div>

<aside class="drawer-panel drawer-side" id="deck-drawer" hidden aria-label="课程目录">
  <div class="drawer-head">
    <h3>课程目录（{total} 张）</h3>
    <button type="button" class="sc-mini-btn" data-close-drawer>关闭 Esc</button>
  </div>
  <div class="drawer-body">
    <div class="drawer-filter-row">
      <button type="button" class="chip active" id="toc-filter-all">全部</button>
      <button type="button" class="chip" id="toc-filter-stuck">仅看没听懂 (<span id="toc-stuck-num">0</span>)</button>
    </div>
    <div id="toc-list">{"".join(toc_html_parts)}</div>
  </div>
</aside>

<section class="drawer-panel drawer-modal" id="rescue-drawer" hidden aria-label="没听懂救援抽屉">
  <div class="drawer-head">
    <h3 id="rescue-heading">🤔 这张卡没听懂？</h3>
    <button type="button" class="sc-mini-btn" data-close-drawer>关闭 Esc</button>
  </div>
  <div class="drawer-body">
    <div id="rescue-step-banner" hidden></div>
    <div class="rescue-tier" id="rescue-tier-1" hidden>
      <div class="rescue-tier-label">第 1 层 · 先看大白话 / 直觉解释（离线秒懂）</div>
      <div id="rescue-plain-content"></div>
      <div class="rescue-actions" style="margin-top:12px;">
        <button type="button" class="btn-primary" id="rescue-got-it-btn">哦懂了，继续</button>
        <button type="button" class="btn-ghost" id="rescue-show-tier2-btn">还是没懂 → 生成 AI 追问提示词</button>
      </div>
    </div>
    <div class="rescue-tier" id="rescue-tier-2">
      <div class="rescue-tier-label">第 2 层 · 一键复制带完整上下文的 AI 追问提示词</div>
      <div class="muted" style="font-size:0.84rem;">选择你卡住的点（可多选），自动打包原文 LaTeX 公式与前后文：</div>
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
        <button type="button" class="btn-primary" id="rescue-copy-btn">复制提示词并标记待追问</button>
      </div>
    </div>
  </div>
</section>

<script type="application/json" id="deck-context-data">{safe_ctx_json}</script>
"""

    script = r"""
(() => {
  const ctxEl = document.getElementById('deck-context-data');
  const CTX = ctxEl ? JSON.parse(ctxEl.textContent || '{}') : {};
  const viewport = document.getElementById('deck-viewport');
  const track = document.getElementById('deck-track');
  const cards = [...document.querySelectorAll('.swipe-card')];
  const segs = [...document.querySelectorAll('.deck-seg')];
  const tocItems = [...document.querySelectorAll('.toc-item')];
  const exCards = [...document.querySelectorAll('.exercise-card')];
  const total = cards.length;

  const state = loadState({
    currentIdx: 0,
    visited: {},
    stuck: {},
    quizAnswers: {},
    evals: {},
    drafts: {},
    modes: {},
    viewMode: 'deck',
  });
  if (!state.visited) state.visited = {};
  if (!state.stuck) state.stuck = {};
  if (!state.quizAnswers) state.quizAnswers = {};
  if (!state.evals) state.evals = {};
  if (!state.drafts) state.drafts = {};
  if (!state.modes) state.modes = {};

  let currentIdx = Math.min(Math.max(parseInt(state.currentIdx || 0, 10) || 0, 0), Math.max(total - 1, 0));
  let isOverview = state.viewMode === 'overview';
  let tocOnlyStuck = false;
  let activeRescue = { cardId: null, stepNum: null, chips: [] };

  const counterEl = document.getElementById('topbar-counter');
  const prevBtn = document.getElementById('dock-prev-btn');
  const nextBtn = document.getElementById('dock-next-btn');
  const stuckBtn = document.getElementById('dock-stuck-btn');
  const overviewBtn = document.getElementById('toggle-overview-btn');
  const topStuckCount = document.getElementById('topbar-stuck-count');
  const tocStuckNum = document.getElementById('toc-stuck-num');
  const backdrop = document.getElementById('drawer-backdrop');
  const deckDrawer = document.getElementById('deck-drawer');
  const rescueDrawer = document.getElementById('rescue-drawer');
  const rescueHeading = document.getElementById('rescue-heading');
  const rescueStepBanner = document.getElementById('rescue-step-banner');
  const rescueTier1 = document.getElementById('rescue-tier-1');
  const rescueTier2 = document.getElementById('rescue-tier-2');
  const rescuePlainContent = document.getElementById('rescue-plain-content');
  const rescuePromptPreview = document.getElementById('rescue-prompt-preview');
  const rescueCustomNote = document.getElementById('rescue-custom-note');
  const rescueUnmarkBtn = document.getElementById('rescue-unmark-btn');
  const rescueCopyBtn = document.getElementById('rescue-copy-btn');

  function pad2(n) { return String(n).padStart(2, '0'); }

  function renderMathSafe(el) {
    if (!el || typeof renderMathInElement !== 'function') return;
    renderMathInElement(el, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false },
      ],
      throwOnError: false,
    });
  }

  function centerCard(idx, animate = true) {
    if (isOverview || !cards[idx] || !viewport || !track) return;
    if (viewport.scrollLeft !== 0) viewport.scrollLeft = 0;
    const card = cards[idx];
    const targetX = Math.round((viewport.clientWidth - card.offsetWidth) / 2 - card.offsetLeft);
    if (!animate) {
      track.classList.add('is-dragging');
      track.style.transform = `translate3d(${targetX}px, 0, 0)`;
      void track.offsetWidth;
      track.classList.remove('is-dragging');
    } else {
      track.style.transform = `translate3d(${targetX}px, 0, 0)`;
    }
    track.dataset.baseX = String(targetX);
  }

  function isCardWrong(cardId) {
    const c = CTX[cardId];
    if (c && c.kind === 'quick_check' && cardId in state.quizAnswers) {
      return state.quizAnswers[cardId] !== c.quizAnswer;
    }
    const cardEl = document.getElementById(cardId);
    if (cardEl) {
      const ex = cardEl.querySelector('.exercise-card');
      if (ex && state.evals[ex.dataset.exId] === '卡壳/做错') return true;
    }
    return false;
  }

  function refreshIndicators() {
    const stuckIds = Object.keys(state.stuck).filter(id => Boolean(state.stuck[id]));
    const stuckCount = stuckIds.length;

    if (counterEl) counterEl.textContent = `${pad2(currentIdx + 1)} / ${pad2(total)}`;
    if (topStuckCount) {
      topStuckCount.textContent = String(stuckCount);
      topStuckCount.hidden = stuckCount === 0;
    }
    if (tocStuckNum) tocStuckNum.textContent = String(stuckCount);

    cards.forEach((card, idx) => {
      const id = card.dataset.cardId;
      const active = idx === currentIdx;
      const dist = Math.abs(idx - currentIdx);
      const isStuck = Boolean(state.stuck[id]);
      card.classList.toggle('is-active', active);
      card.classList.toggle('is-inactive', !active);
      card.classList.toggle('is-far', dist > 1);
      card.classList.toggle('is-card-stuck', isStuck);
      const badge = card.querySelector(`[data-stuck-badge="${id}"]`);
      if (badge) badge.hidden = !isStuck;
    });

    segs.forEach((seg, idx) => {
      const id = cards[idx].dataset.cardId;
      seg.classList.toggle('is-current', idx === currentIdx);
      seg.classList.toggle('is-visited', Boolean(state.visited[id]));
      seg.classList.toggle('is-stuck', Boolean(state.stuck[id]));
      seg.classList.toggle('is-wrong', !state.stuck[id] && isCardWrong(id));
    });

    tocItems.forEach(item => {
      const idx = parseInt(item.dataset.tocIdx, 10);
      const id = item.dataset.cardId;
      const isStuck = Boolean(state.stuck[id]);
      const isWrong = isCardWrong(id);
      item.classList.toggle('is-current', idx === currentIdx);
      const dot = item.querySelector('.toc-dot');
      if (dot) {
        dot.classList.toggle('is-stuck', isStuck);
        dot.classList.toggle('is-wrong', !isStuck && isWrong);
        dot.classList.toggle('is-visited', !isStuck && !isWrong && Boolean(state.visited[id]));
      }
      item.hidden = tocOnlyStuck && !isStuck;
    });

    if (prevBtn) prevBtn.disabled = currentIdx === 0;
    if (nextBtn) {
      if (currentIdx === 0 && total > 1) {
        nextBtn.textContent = '开始刷卡 →';
      } else if (currentIdx >= total - 1) {
        nextBtn.textContent = '复制今日反馈';
      } else {
        nextBtn.textContent = '下一张 →';
      }
    }
    const curId = cards[currentIdx] ? cards[currentIdx].dataset.cardId : '';
    const curKind = cards[currentIdx] ? cards[currentIdx].dataset.cardKind : '';
    if (stuckBtn) {
      const marked = Boolean(state.stuck[curId]);
      stuckBtn.hidden = curKind === 'intro' || curKind === 'review';
      stuckBtn.classList.toggle('is-marked', marked);
      stuckBtn.textContent = marked ? '★ 已标待追问' : '🤔 没听懂';
    }

    refreshReviewSummary(stuckIds);
  }

  function refreshReviewSummary(stuckIds) {
    const visitedCount = Object.keys(state.visited).length;
    const qcCards = Object.values(CTX).filter(c => c.kind === 'quick_check');
    const qcDone = qcCards.filter(c => c.id in state.quizAnswers);
    const qcRight = qcDone.filter(c => state.quizAnswers[c.id] === c.quizAnswer);
    const exDone = exCards.filter(c => Boolean(state.evals[c.dataset.exId])).length;

    const vEl = document.getElementById('stat-visited');
    const qEl = document.getElementById('stat-qc');
    const eEl = document.getElementById('stat-ex');
    const sEl = document.getElementById('stat-stuck');
    if (vEl) vEl.textContent = `${visitedCount}/${total}`;
    if (qEl) qEl.textContent = qcCards.length ? `${qcRight.length}/${qcCards.length}` : '—';
    if (eEl) eEl.textContent = `${exDone}/${exCards.length}`;
    if (sEl) sEl.textContent = String(stuckIds.length);

    const box = document.getElementById('review-stuck-box');
    const list = document.getElementById('review-stuck-list');
    if (box && list) {
      box.hidden = stuckIds.length === 0;
      list.innerHTML = '';
      stuckIds.forEach(id => {
        const info = CTX[id];
        if (!info) return;
        const meta = state.stuck[id] || {};
        const stepTag = meta.stepNum ? `（第 ${meta.stepNum} 步）` : '';
        const row = document.createElement('div');
        row.className = 'review-stuck-item';
        const span = document.createElement('span');
        span.textContent = `${info.unitTitle} · ${info.title}${stepTag}`;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sc-mini-btn';
        btn.textContent = '回看';
        btn.addEventListener('click', () => {
          const targetIdx = cards.findIndex(c => c.dataset.cardId === id);
          if (targetIdx >= 0) goToCard(targetIdx);
        });
        row.appendChild(span);
        row.appendChild(btn);
        list.appendChild(row);
      });
    }
  }

  function goToCard(idx, animate = true) {
    if (!total) return;
    currentIdx = Math.min(Math.max(idx, 0), total - 1);
    state.currentIdx = currentIdx;
    state.visited[cards[currentIdx].dataset.cardId] = true;
    saveState(state);
    refreshIndicators();
    if (isOverview) {
      cards[currentIdx].scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      centerCard(currentIdx, animate);
    }
  }

  function setOverviewMode(enabled) {
    isOverview = Boolean(enabled);
    state.viewMode = isOverview ? 'overview' : 'deck';
    saveState(state);
    document.body.classList.toggle('overview-mode', isOverview);
    if (overviewBtn) {
      overviewBtn.classList.toggle('active', isOverview);
      overviewBtn.textContent = isOverview ? '返回滑卡流' : '展开全部';
    }
    if (!isOverview) {
      requestAnimationFrame(() => centerCard(currentIdx, false));
    }
  }

  // Click peeking inactive card to center it (ignore clicks right after a drag)
  let justDragged = false;
  cards.forEach((card, idx) => {
    card.addEventListener('click', () => {
      if (isOverview || justDragged) return;
      if (idx !== currentIdx) goToCard(idx);
    });
  });

  segs.forEach(seg => {
    seg.addEventListener('click', () => {
      goToCard(parseInt(seg.dataset.segIdx, 10));
    });
  });

  tocItems.forEach(item => {
    item.addEventListener('click', () => {
      const idx = parseInt(item.dataset.tocIdx, 10);
      closeAllDrawers();
      goToCard(idx);
    });
  });

  document.getElementById('toc-filter-all').addEventListener('click', e => {
    tocOnlyStuck = false;
    e.currentTarget.classList.add('active');
    document.getElementById('toc-filter-stuck').classList.remove('active');
    refreshIndicators();
  });
  document.getElementById('toc-filter-stuck').addEventListener('click', e => {
    tocOnlyStuck = true;
    e.currentTarget.classList.add('active');
    document.getElementById('toc-filter-all').classList.remove('active');
    refreshIndicators();
  });

  if (prevBtn) prevBtn.addEventListener('click', () => goToCard(currentIdx - 1));
  if (nextBtn) {
    nextBtn.addEventListener('click', () => {
      if (currentIdx >= total - 1) {
        copyFullFeedback(nextBtn);
      } else {
        goToCard(currentIdx + 1);
      }
    });
  }
  if (overviewBtn) overviewBtn.addEventListener('click', () => setOverviewMode(!isOverview));
  const reviewOvBtn = document.getElementById('review-overview-btn');
  if (reviewOvBtn) reviewOvBtn.addEventListener('click', () => setOverviewMode(!isOverview));

  // Drawer helpers
  function closeAllDrawers() {
    if (backdrop) backdrop.hidden = true;
    if (deckDrawer) deckDrawer.hidden = true;
    if (rescueDrawer) rescueDrawer.hidden = true;
  }
  if (backdrop) backdrop.addEventListener('click', closeAllDrawers);
  document.querySelectorAll('[data-close-drawer]').forEach(btn => {
    btn.addEventListener('click', closeAllDrawers);
  });
  document.getElementById('open-toc-btn').addEventListener('click', () => {
    closeAllDrawers();
    backdrop.hidden = false;
    deckDrawer.hidden = false;
    refreshIndicators();
  });

  // Two-tier Rescue Drawer
  function buildRescuePrompt() {
    const info = CTX[activeRescue.cardId];
    if (!info) return '';
    const lines = [
      `我在复习《${info.lessonTitle}》时这一处没太懂，请用循序渐进、容易理解的方式帮我拆解：`,
      '',
      `- 所属单元：${info.unitTitle}`,
      `- 卡片类型：${info.kindLabel}`,
      `- 卡片标题：${info.title}`,
    ];
    if (activeRescue.stepNum && Array.isArray(info.steps)) {
      const stepObj = info.steps.find(s => s.num === activeRescue.stepNum);
      if (stepObj) {
        lines.push('', `【例题题干】`, info.rawText);
        lines.push('', `【我卡住的具体步骤：第 ${stepObj.num} 步】`, stepObj.action);
        if (stepObj.reason) lines.push(`原解析给出的理由：${stepObj.reason}`);
      }
    } else if (info.rawText) {
      lines.push('', '【当前卡片原文】', info.rawText);
    }
    if (info.prevTitle && info.prevSummary) {
      lines.push('', `【上一张卡摘要（供衔接参考）】${info.prevTitle}：${info.prevSummary}`);
    }
    if (activeRescue.chips.length) {
      lines.push('', '【希望你重点帮我】');
      activeRescue.chips.forEach(c => lines.push(`- ${c}`));
    }
    const note = (rescueCustomNote.value || '').trim();
    if (note) {
      lines.push('', `【我的补充困惑】${note}`);
    }
    lines.push('', '请先一句话点破最关键的直觉，再分小步解释，最后出一道超小的判断问题帮我确认是否真的懂了。');
    return lines.join('\n');
  }

  function openRescueDrawer(cardId, stepNum = null) {
    const info = CTX[cardId];
    if (!info) return;
    const saved = state.stuck[cardId] || {};
    activeRescue = {
      cardId,
      stepNum: stepNum || saved.stepNum || null,
      chips: Array.isArray(saved.chips) ? [...saved.chips] : ['换个更通俗的大白话和生活类比再讲一遍'],
    };
    rescueCustomNote.value = saved.note || '';

    rescueHeading.textContent = activeRescue.stepNum
      ? `🤔 例题第 ${activeRescue.stepNum} 步没听懂`
      : `🤔 「${info.title}」没听懂`;

    if (activeRescue.stepNum) {
      rescueStepBanner.hidden = false;
      rescueStepBanner.innerHTML = `<span class="rescue-step-badge">已精准锁定：第 ${activeRescue.stepNum} 步</span>`;
    } else {
      rescueStepBanner.hidden = true;
      rescueStepBanner.innerHTML = '';
    }

    let plainText = info.plain || '';
    let analogyText = info.analogy || '';
    if (activeRescue.stepNum && Array.isArray(info.steps)) {
      const sObj = info.steps.find(s => s.num === activeRescue.stepNum);
      if (sObj && sObj.plain) plainText = sObj.plain;
    }

    const hasTier1 = Boolean(plainText || analogyText);
    if (hasTier1) {
      rescueTier1.hidden = false;
      rescueTier2.hidden = true;
      let htmlParts = '';
      if (plainText) htmlParts += `<p>${escapeHtml(plainText).replace(/\n/g, '<br>')}</p>`;
      if (analogyText) htmlParts += `<div class="analogy-line"><strong>直觉类比：</strong>${escapeHtml(analogyText)}</div>`;
      rescuePlainContent.innerHTML = htmlParts;
      renderMathSafe(rescuePlainContent);
    } else {
      rescueTier1.hidden = true;
      rescueTier2.hidden = false;
    }

    document.querySelectorAll('#rescue-chips .rescue-chip').forEach(ch => {
      ch.classList.toggle('active', activeRescue.chips.includes(ch.dataset.chip));
    });
    rescueUnmarkBtn.hidden = !state.stuck[cardId];
    rescuePromptPreview.value = buildRescuePrompt();

    closeAllDrawers();
    backdrop.hidden = false;
    rescueDrawer.hidden = false;
  }

  document.getElementById('rescue-got-it-btn').addEventListener('click', () => {
    closeAllDrawers();
  });
  document.getElementById('rescue-show-tier2-btn').addEventListener('click', () => {
    rescueTier2.hidden = false;
    rescuePromptPreview.value = buildRescuePrompt();
    rescueTier2.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });
  document.querySelectorAll('#rescue-chips .rescue-chip').forEach(ch => {
    ch.addEventListener('click', () => {
      const val = ch.dataset.chip;
      const idx = activeRescue.chips.indexOf(val);
      if (idx >= 0) activeRescue.chips.splice(idx, 1);
      else activeRescue.chips.push(val);
      ch.classList.toggle('active', idx < 0);
      rescuePromptPreview.value = buildRescuePrompt();
    });
  });
  rescueCustomNote.addEventListener('input', () => {
    rescuePromptPreview.value = buildRescuePrompt();
  });
  rescueCopyBtn.addEventListener('click', () => {
    if (!activeRescue.cardId) return;
    const text = buildRescuePrompt();
    rescuePromptPreview.value = text;
    state.stuck[activeRescue.cardId] = {
      stepNum: activeRescue.stepNum,
      chips: [...activeRescue.chips],
      note: (rescueCustomNote.value || '').trim(),
      at: new Date().toISOString(),
    };
    saveState(state);
    refreshIndicators();
    rescueUnmarkBtn.hidden = false;
    copyText(text, rescueCopyBtn);
  });
  rescueUnmarkBtn.addEventListener('click', () => {
    if (!activeRescue.cardId) return;
    delete state.stuck[activeRescue.cardId];
    saveState(state);
    refreshIndicators();
    closeAllDrawers();
  });

  if (stuckBtn) {
    stuckBtn.addEventListener('click', () => {
      const curCard = cards[currentIdx];
      if (curCard) openRescueDrawer(curCard.dataset.cardId, null);
    });
  }
  document.querySelectorAll('.card-stuck-inline').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      openRescueDrawer(btn.dataset.cardId, null);
    });
  });
  document.querySelectorAll('.step-stuck-btn').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      openRescueDrawer(btn.dataset.cardId, parseInt(btn.dataset.stepNum, 10));
    });
  });
  document.querySelectorAll('.qc-stuck-btn').forEach(btn => {
    btn.addEventListener('click', () => openRescueDrawer(btn.dataset.cardId, null));
  });

  // Per-card cloze reveal-all toggle
  document.querySelectorAll('.card-cloze-toggle').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      const card = btn.closest('.swipe-card');
      if (!card) return;
      const chips = [...card.querySelectorAll('.cloze-chip')];
      const revealAll = btn.dataset.revealedAll !== 'true';
      chips.forEach(ch => { ch.dataset.revealed = revealAll ? 'true' : 'false'; });
      btn.dataset.revealedAll = revealAll ? 'true' : 'false';
      btn.textContent = revealAll ? '重新遮罩挖空' : '揭晓全部挖空';
    });
  });

  // 3-second Quick Check wiring
  function applyQuickCheck(box, selectedIdx) {
    const qcId = box.dataset.qcId;
    const ansIdx = parseInt(box.dataset.answer, 10);
    const opts = [...box.querySelectorAll('.qc-option')];
    const fb = box.querySelector('.qc-feedback');
    const verdict = box.querySelector('.qc-verdict');
    const stuckShortcut = box.querySelector('.qc-stuck-btn');

    opts.forEach((opt, i) => {
      opt.classList.remove('is-correct', 'is-wrong');
      if (i === ansIdx) opt.classList.add('is-correct');
      else if (i === selectedIdx) opt.classList.add('is-wrong');
    });
    if (fb) {
      const ok = selectedIdx === ansIdx;
      fb.hidden = false;
      fb.classList.toggle('is-correct', ok);
      fb.classList.toggle('is-wrong', !ok);
      if (verdict) verdict.textContent = ok ? '✓ 秒答正确！' : `✗ 再瞄一眼，正确答案是 ${String.fromCharCode(65 + ansIdx)}`;
      if (stuckShortcut) stuckShortcut.hidden = ok;
    }
    state.quizAnswers[qcId] = selectedIdx;
    saveState(state);
    refreshIndicators();
  }
  document.querySelectorAll('.quick-check-box').forEach(box => {
    const qcId = box.dataset.qcId;
    if (qcId in state.quizAnswers) {
      applyQuickCheck(box, state.quizAnswers[qcId]);
    }
    box.querySelectorAll('.qc-option').forEach(opt => {
      opt.addEventListener('click', () => {
        applyQuickCheck(box, parseInt(opt.dataset.optIdx, 10));
      });
    });
  });

  // Worked examples progressive steps (preserved)
  const exampleControllers = new Map();
  document.querySelectorAll('.example-box').forEach(box => {
    const rows = [...box.querySelectorAll('.step-row')];
    if (!rows.length) return;
    const hint = box.querySelector('.steps-hint');
    const nextB = box.querySelector('.step-next-btn');
    const allB = box.querySelector('.step-all-btn');
    let shown = 0;
    function renderSteps() {
      rows.forEach((r, idx) => { r.hidden = idx >= shown; });
      if (hint) hint.hidden = shown > 0;
      if (nextB) {
        if (shown === 0) nextB.textContent = `显示第 1 步 (0/${rows.length})`;
        else if (shown < rows.length) nextB.textContent = `显示第 ${shown + 1} 步 (${shown}/${rows.length})`;
        else nextB.textContent = `重看第 1 步 (${rows.length}/${rows.length})`;
      }
      if (allB) allB.textContent = shown === rows.length ? '收起全部' : '展开全部';
    }
    renderSteps();
    if (nextB) {
      nextB.addEventListener('click', () => {
        shown = shown < rows.length ? shown + 1 : 1;
        renderSteps();
      });
    }
    if (allB) {
      allB.addEventListener('click', () => {
        shown = shown === rows.length ? 0 : rows.length;
        renderSteps();
      });
    }
    const parentCard = box.closest('.swipe-card');
    if (parentCard) {
      exampleControllers.set(parentCard.dataset.cardId, {
        hasMore: () => shown < rows.length,
        advance: () => {
          if (shown < rows.length) {
            shown += 1;
            renderSteps();
            rows[shown - 1].scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            return true;
          }
          return false;
        },
      });
    }
  });

  // Exercise cards wiring (100% parity with existing Typst + Image + Self-eval workflow)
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
        refreshIndicators();
      });
    });

    const ta = card.querySelector('.scratch-input');
    if (ta) {
      ta.value = state.drafts[id] || '';
      renderTypstPreview(ta);
      ta.addEventListener('input', () => {
        state.drafts[id] = ta.value;
        saveState(state);
        renderTypstPreview(ta);
      });
    }

    const typstPane = card.querySelector('.typst-pane');
    const imgPlaceholder = card.querySelector('.image-answer-placeholder');
    const modeBtns = [...card.querySelectorAll('.mode-btn')];
    function applyAnswerMode(mode) {
      const m = mode === 'image' ? 'image' : 'typst';
      card.dataset.answerMode = m;
      modeBtns.forEach(b => b.classList.toggle('active', b.dataset.mode === m));
      if (typstPane) typstPane.hidden = m === 'image';
      if (imgPlaceholder) imgPlaceholder.hidden = m !== 'image';
    }
    applyAnswerMode(state.modes[id] || 'typst');
    modeBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        state.modes[id] = btn.dataset.mode === 'image' ? 'image' : 'typst';
        saveState(state);
        applyAnswerMode(state.modes[id]);
      });
    });
  });

  // Feedback export
  function copyFullFeedback(triggerBtn) {
    const lines = [`【${document.title}】今日练习反馈（公式采用 Typst 语法）：`];
    exCards.forEach(card => {
      const id = card.dataset.exId;
      const ev = state.evals[id] || '待完成';
      const mode = state.modes[id] || 'typst';
      const draft = (state.drafts[id] || '').replace(/\r\n/g, '\n').trim();
      if (mode === 'image') {
        lines.push(`- ${id}：${ev} | 作答：答案在图片上（详见另附图片）`);
      } else if (!draft) {
        lines.push(`- ${id}：${ev}`);
      } else if (draft.includes('\n')) {
        lines.push(`- ${id}：${ev}`);
        draft.split('\n').forEach(ln => lines.push(`  ${ln}`));
      } else {
        lines.push(`- ${id}：${ev} | 作答：${draft}`);
      }
    });

    const wrongQc = Object.values(CTX).filter(c => c.kind === 'quick_check' && c.id in state.quizAnswers && state.quizAnswers[c.id] !== c.quizAnswer);
    if (wrongQc.length) {
      lines.push('', '【3 秒快检错题】');
      wrongQc.forEach(c => {
        lines.push(`- ${c.title}（我选了 ${String.fromCharCode(65 + state.quizAnswers[c.id])}，正确为 ${String.fromCharCode(65 + c.quizAnswer)}）`);
      });
    }

    const stuckIds = Object.keys(state.stuck).filter(id => Boolean(state.stuck[id]));
    if (stuckIds.length) {
      lines.push('', '【本节没听懂 / 待追问卡片】');
      stuckIds.forEach(id => {
        const info = CTX[id];
        if (!info) return;
        const meta = state.stuck[id] || {};
        const stepPart = meta.stepNum ? ` · 第 ${meta.stepNum} 步` : '';
        const notePart = meta.note ? ` | 备注：${meta.note}` : '';
        lines.push(`- ${info.unitTitle}｜${info.title}${stepPart}${notePart}`);
      });
    }

    copyText(lines.join('\n'), triggerBtn);
  }
  document.querySelectorAll('.day-copy-trigger').forEach(btn => {
    btn.addEventListener('click', () => copyFullFeedback(btn));
  });

  // Touch & pointer horizontal swipe with drag-follow & interactive-target guard
  const DRAG_IGNORE_SELECTOR = 'textarea, input, select, button, summary, label, a, .cloze-chip, .custom-widget, svg, .table-wrap, .math-block';
  let dragStart = null;
  let dragging = false;
  let dragDx = 0;

  viewport.addEventListener('pointerdown', ev => {
    if (isOverview || ev.pointerType === 'mouse' && ev.button !== 0) return;
    if (ev.target && ev.target.closest && ev.target.closest(DRAG_IGNORE_SELECTOR)) return;
    dragStart = { x: ev.clientX, y: ev.clientY, baseX: parseFloat(track.dataset.baseX || '0') };
    dragging = false;
    dragDx = 0;
  });

  viewport.addEventListener('pointermove', ev => {
    if (!dragStart || isOverview) return;
    const dx = ev.clientX - dragStart.x;
    const dy = ev.clientY - dragStart.y;
    if (!dragging) {
      if (Math.abs(dx) < 10) return;
      if (Math.abs(dx) <= Math.abs(dy) * 1.35) {
        dragStart = null;
        return;
      }
      dragging = true;
      track.classList.add('is-dragging');
    }
    dragDx = dx;
    track.style.transform = `translate3d(${dragStart.baseX + dx}px, 0, 0)`;
  });

  function finishDrag() {
    if (!dragStart) return;
    const wasDragging = dragging;
    const dx = dragDx;
    dragStart = null;
    dragging = false;
    dragDx = 0;
    track.classList.remove('is-dragging');
    if (wasDragging) {
      justDragged = true;
      setTimeout(() => { justDragged = false; }, 60);
      if (dx < -48 && currentIdx < total - 1) goToCard(currentIdx + 1);
      else if (dx > 48 && currentIdx > 0) goToCard(currentIdx - 1);
      else centerCard(currentIdx, true);
    }
  }
  viewport.addEventListener('pointerup', finishDrag);
  viewport.addEventListener('pointercancel', finishDrag);

  // Keyboard shortcuts
  document.addEventListener('keydown', ev => {
    const tag = document.activeElement ? document.activeElement.tagName : '';
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (document.activeElement && document.activeElement.isContentEditable);

    if (ev.key === 'Escape') {
      if (!deckDrawer.hidden || !rescueDrawer.hidden) {
        ev.preventDefault();
        closeAllDrawers();
      }
      return;
    }
    if (isTyping || !deckDrawer.hidden || !rescueDrawer.hidden) return;

    if (ev.key === 'ArrowRight' && !isOverview) {
      ev.preventDefault();
      goToCard(currentIdx + 1);
    } else if (ev.key === 'ArrowLeft' && !isOverview) {
      ev.preventDefault();
      goToCard(currentIdx - 1);
    } else if (ev.key === ' ' && !isOverview) {
      const card = cards[currentIdx];
      if (!card) return;
      ev.preventDefault();
      const hiddenCloze = card.querySelector('.cloze-chip[data-revealed="false"]');
      if (hiddenCloze) {
        hiddenCloze.dataset.revealed = 'true';
        return;
      }
      const exCtrl = exampleControllers.get(card.dataset.cardId);
      if (exCtrl && exCtrl.hasMore()) {
        exCtrl.advance();
        return;
      }
      if (currentIdx < total - 1) goToCard(currentIdx + 1);
    } else if ((ev.key === 'u' || ev.key === 'U') && !isOverview) {
      const card = cards[currentIdx];
      if (card && card.dataset.cardKind !== 'intro' && card.dataset.cardKind !== 'review') {
        ev.preventDefault();
        openRescueDrawer(card.dataset.cardId, null);
      }
    } else if (ev.key === 'o' || ev.key === 'O') {
      ev.preventDefault();
      setOverviewMode(!isOverview);
    }
  });

  window.addEventListener('resize', () => {
    if (!isOverview) centerCard(currentIdx, false);
  });
  viewport.addEventListener('scroll', () => {
    if (!isOverview && viewport.scrollLeft !== 0) viewport.scrollLeft = 0;
  });

  // Initial render
  state.visited[cards[currentIdx].dataset.cardId] = true;
  saveState(state);
  setOverviewMode(isOverview);
  refreshIndicators();
  requestAnimationFrame(() => centerCard(currentIdx, false));
})();
"""
    return body, script


def render_day_swipe_html(data: dict[str, Any]) -> str:
    body_html, page_script = render_day_swipe(data)
    return base.build_html(
        "day",
        data,
        body_html_override=body_html,
        page_script_override=page_script,
        extra_css=SWIPE_CSS,
        body_class="swipe-deck-mode",
        raw_shell=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render daily study JSON into a Swipe-Review peeking card-deck HTML"
    )
    parser.add_argument("source", type=Path, help="Input daily JSON file")
    parser.add_argument("output", type=Path, help="Output HTML file")
    args = parser.parse_args()

    data = json.loads(args.source.read_text(encoding="utf-8"))
    html_out = render_day_swipe_html(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html_out, encoding="utf-8")
    print(f"Rendered {args.output} (day · swipe-review deck)")


if __name__ == "__main__":
    main()
