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
LANDSCAPE_COMPACT_MQ = "(orientation: landscape) and (min-width: 560px) and (max-width: 1024px) and (max-height: 560px)"

SWIPE_CSS = r"""
:root {
  --topbar-h: 58px;
  --segbar-h: 20px;
  --dock-h: 64px;
  --viewport-max-w: 1640px;
  --peek-inset: 144px;
  --card-gap: 18px;
  --card-w: calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset));
  --stage-h: calc(100dvh - var(--topbar-h) - var(--segbar-h) - var(--dock-h));
}
@media (max-width: 1024px) {
  :root {
    --peek-inset: 96px;
    --card-gap: 14px;
    --card-w: calc(100vw - var(--peek-inset));
  }
}
@media (max-width: 640px) {
  :root {
    --topbar-h: 54px;
    --dock-h: 62px;
    --peek-inset: 48px;
    --card-gap: 10px;
    --card-w: calc(100vw - var(--peek-inset));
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
  display: inline-flex;
  align-items: center;
  gap: 5px;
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
.fullscreen-toggle-btn .fs-icon { flex-shrink: 0; display: block; }
.fullscreen-toggle-btn .fs-icon-exit { display: none; }
.fullscreen-toggle-btn.is-fullscreen .fs-icon-enter { display: none; }
.fullscreen-toggle-btn.is-fullscreen .fs-icon-exit { display: block; }
.settings-control,
.sound-control {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}
.settings-toggle-btn {
  gap: 5px;
  position: relative;
}
.about-topbar-btn {
  gap: 5px;
}
.settings-popover {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  z-index: 60;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 10px;
  width: min(326px, calc(100vw - 20px));
  max-width: calc(100vw - 20px);
  max-height: min(76dvh, 560px);
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 12px 13px;
  border-radius: 16px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-active);
}
.settings-popover[hidden],
.sound-popover[hidden],
.settings-timer-hint[hidden],
.timer-control[hidden],
.idle-reminder-toast[hidden] { display: none; }
.settings-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border);
}
.settings-title {
  font-size: 0.86rem;
  font-weight: 700;
  color: var(--text);
}
.settings-close-btn {
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease, border-color 0.15s ease;
}
.settings-close-btn:hover {
  color: var(--accent);
  background: var(--surface-soft);
  border-color: var(--border);
}
.settings-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--border);
}
.settings-section:first-of-type {
  padding-top: 0;
  border-top: none;
}
.settings-section-title {
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--muted);
  user-select: none;
}
.settings-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.settings-row-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  user-select: none;
}
.settings-seg-group {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
}
.settings-seg-btn {
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 0.74rem;
  font-weight: 600;
  font-family: inherit;
  line-height: 1.45;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.settings-seg-btn:hover { color: var(--accent); }
.settings-seg-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .settings-seg-btn.active { color: #102018; }
.settings-palette-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
}
.settings-palette-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  min-width: 0;
  padding: 5px 8px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  font-size: 0.74rem;
  font-weight: 600;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.settings-palette-btn:hover { border-color: var(--accent); color: var(--accent); }
.settings-palette-btn.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
}
.settings-palette-btn .palette-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.settings-palette-btn .palette-check {
  font-size: 0.72rem;
  opacity: 0;
}
.settings-palette-btn.active .palette-check { opacity: 1; }
.settings-switch-wrap {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 3px;
}
.settings-switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 40px;
  height: 22px;
  padding: 2px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-inset);
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.settings-switch-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14);
  transform: translateX(0);
  transition: transform 0.16s ease, background 0.15s ease, border-color 0.15s ease;
}
.settings-switch.active {
  background: var(--accent);
  border-color: var(--accent);
}
.settings-switch.active .settings-switch-thumb {
  transform: translateX(18px);
  border-color: transparent;
}
.settings-timer-hint {
  font-size: 0.7rem;
  color: var(--amber);
  line-height: 1.3;
  text-align: right;
}
.idle-reminder-row {
  padding-top: 4px;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: nowrap;
}
.idle-reminder-label {
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--muted);
  white-space: nowrap;
  user-select: none;
}
.idle-custom-controls {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 7px 9px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-soft);
  transition: opacity 0.15s ease;
}
.idle-custom-controls.is-disabled {
  opacity: 0.62;
}
.idle-duration-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.idle-unit-group {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-elevated);
}
.idle-unit-btn {
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  border-radius: 999px;
  padding: 1px 8px;
  font-size: 0.7rem;
  font-weight: 600;
  font-family: inherit;
  line-height: 1.4;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.15s ease, color 0.15s ease;
}
.idle-unit-btn:hover { color: var(--accent); }
.idle-unit-btn.active {
  background: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .idle-unit-btn.active { color: #102018; }
.idle-duration-value {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  font-size: 0.74rem;
  font-weight: 700;
  color: var(--accent);
  white-space: nowrap;
}
.idle-custom-controls.is-disabled .idle-duration-value {
  color: var(--muted);
}
.idle-duration-row {
  display: flex;
  align-items: center;
  gap: 7px;
}
.idle-duration-slider {
  flex: 1;
  min-width: 80px;
  margin: 0;
  accent-color: var(--accent);
  cursor: pointer;
}
.idle-duration-input {
  width: 58px;
  padding: 2px 6px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  font-size: 0.74rem;
  text-align: center;
}
.idle-duration-input:focus {
  outline: none;
  border-color: var(--accent);
}
.idle-continuous-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 2px;
}
.idle-continuous-label {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--text);
  white-space: nowrap;
  user-select: none;
}
.sound-style-details {
  border-top: 1px solid var(--border);
  padding-top: 6px;
}
.sound-style-summary {
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--muted);
  cursor: pointer;
  user-select: none;
  padding: 1px 0;
  transition: color 0.15s ease;
}
.sound-style-summary::-webkit-details-marker { display: none; }
.sound-style-summary::after {
  content: "▸";
  font-size: 0.72rem;
  transition: transform 0.16s ease;
}
.sound-style-details[open] .sound-style-summary { color: var(--text); }
.sound-style-details[open] .sound-style-summary::after { transform: rotate(90deg); }
.sound-style-summary:hover { color: var(--accent); }
.sound-style-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 7px;
}
.sound-style-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sound-style-cat {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--muted);
  min-width: 28px;
  user-select: none;
}
.sfx-opt-group {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 3px;
}
.sfx-preset-btn {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  padding: 2px 7px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: inherit;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}
.sfx-preset-btn:hover { border-color: var(--accent); color: var(--accent); }
.sfx-preset-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
:root[data-theme="dark"] .sfx-preset-btn.active { color: #102018; }
.sound-style-foot {
  display: flex;
  justify-content: flex-end;
  padding-top: 2px;
}
.sound-style-reset-btn {
  border: 1px solid transparent;
  background: transparent;
  color: var(--muted);
  border-radius: 999px;
  padding: 2px 8px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}
.sound-style-reset-btn:hover {
  color: var(--accent);
  border-color: var(--border);
  background: var(--surface-soft);
}
@keyframes idleRingPulse {
  0%, 100% { box-shadow: var(--shadow-active); }
  50% { box-shadow: 0 0 0 4px color-mix(in srgb, var(--warn) 32%, transparent), var(--shadow-active); }
}
.idle-reminder-toast {
  position: fixed;
  left: 12px;
  right: 12px;
  bottom: calc(var(--dock-h) + 14px);
  width: fit-content;
  max-width: calc(100vw - 24px);
  margin: 0 auto;
  transform: none;
  z-index: 55;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 9px 14px;
  border-radius: 999px;
  background: var(--surface-elevated);
  border: 1px solid color-mix(in srgb, var(--accent) 45%, var(--border));
  box-shadow: var(--shadow-active);
  color: var(--text);
  font-size: 0.86rem;
  font-weight: 600;
}
.idle-reminder-toast.is-ringing {
  border-color: color-mix(in srgb, var(--warn) 72%, var(--border));
  animation: idleRingPulse 1.6s ease-in-out infinite;
}
body.overview-mode .idle-reminder-toast,
html.landscape-zen body:not(.overview-mode) .idle-reminder-toast {
  bottom: 16px;
}
.idle-reminder-msg {
  line-height: 1.4;
}
.idle-toast-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.idle-toast-btn {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  padding: 4px 11px;
  font-size: 0.78rem;
  font-weight: 700;
  font-family: inherit;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.idle-toast-btn:hover { border-color: var(--accent); color: var(--accent); }
.idle-toast-btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.idle-toast-btn-primary:hover { color: #fff; filter: brightness(1.06); }
:root[data-theme="dark"] .idle-toast-btn-primary,
:root[data-theme="dark"] .idle-toast-btn-primary:hover { color: #102018; }
@media (max-width: 480px) {
  .idle-reminder-toast {
    border-radius: 14px;
    padding: 9px 12px;
    font-size: 0.82rem;
  }
}
.sound-mute-btn {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  width: 28px;
  height: 28px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.9rem;
  line-height: 1;
  cursor: pointer;
  flex-shrink: 0;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.sound-mute-btn:hover { border-color: var(--accent); }
.sound-volume-slider {
  width: 124px;
  margin: 0;
  accent-color: var(--accent);
  cursor: pointer;
}
.sound-volume-value {
  min-width: 40px;
  text-align: right;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--muted);
  user-select: none;
}
.sound-volume-value.is-boost {
  color: var(--accent);
}
@media (max-width: 480px) {
  .sound-volume-slider { width: 100px; }
}

/* Global persistent timer */
.timer-control {
  position: relative;
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}
.timer-pill-group {
  display: inline-flex;
  align-items: center;
  gap: 0;
  border-radius: 999px;
}
.timer-toggle-btn {
  gap: 5px;
  font-variant-numeric: tabular-nums;
  position: relative;
}
.timer-toggle-btn.is-active-readout {
  padding-left: 9px;
  padding-right: 10px;
}
.timer-toggle-btn.is-running {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
}
.timer-toggle-btn.is-paused {
  border-color: var(--amber);
  background: var(--amber-soft);
  color: var(--amber);
}
.timer-toggle-btn.is-finished {
  border-color: var(--warn);
  background: var(--warn-soft);
  color: var(--warn);
  animation: timer-gentle-pulse 1.8s ease-in-out infinite;
}
.timer-readout {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.79rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  font-variant-numeric: tabular-nums;
}
.timer-readout[hidden] { display: none; }
.timer-dot {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--accent);
  box-shadow: 0 0 0 1.5px var(--surface-elevated);
}
.timer-dot[hidden] { display: none; }
.timer-dot.is-paused { background: var(--amber); }
.timer-dot.is-finished { background: var(--warn); }
.timer-inline-btn {
  border: 1px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  border-radius: 999px;
  width: 26px;
  height: 26px;
  padding: 0;
  margin-left: 3px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 0.72rem;
  line-height: 1;
  cursor: pointer;
  flex-shrink: 0;
  transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
}
.timer-inline-btn:hover { border-color: var(--accent); color: var(--accent); }
.timer-inline-btn[hidden] { display: none; }
@keyframes timer-gentle-pulse {
  0%, 100% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--warn) 0%, transparent); }
  50% { box-shadow: 0 0 0 4px color-mix(in srgb, var(--warn) 26%, transparent); }
}
.timer-popover {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  z-index: 52;
  width: 268px;
  max-width: calc(100vw - 20px);
  padding: 12px;
  border-radius: 14px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-active);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.timer-popover[hidden] { display: none; }
.timer-mode-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  padding: 3px;
  border-radius: 10px;
  background: var(--surface-inset);
  border: 1px solid var(--border);
}
.timer-mode-btn {
  border: none;
  background: transparent;
  color: var(--muted);
  border-radius: 7px;
  padding: 5px 8px;
  font-size: 0.78rem;
  font-weight: 700;
  font-family: inherit;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease;
}
.timer-mode-btn.active {
  background: var(--surface-elevated);
  color: var(--accent);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
:root[data-theme="dark"] .timer-mode-btn.active {
  background: var(--accent-soft);
  color: var(--accent);
  box-shadow: none;
}
.timer-display-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--surface-soft);
  border: 1px solid var(--border);
}
.timer-display-box.is-running {
  background: var(--accent-soft);
  border-color: color-mix(in srgb, var(--accent) 45%, var(--border));
}
.timer-display-box.is-paused {
  background: var(--amber-soft);
  border-color: color-mix(in srgb, var(--amber) 45%, var(--border));
}
.timer-display-box.is-finished {
  background: var(--warn-soft);
  border-color: color-mix(in srgb, var(--warn) 55%, var(--border));
}
.timer-display-main {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 1.75rem;
  font-weight: 800;
  line-height: 1.15;
  letter-spacing: 0.04em;
  color: var(--text);
  font-variant-numeric: tabular-nums;
}
.timer-display-status {
  font-size: 0.74rem;
  font-weight: 600;
  color: var(--muted);
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.timer-display-box.is-running .timer-display-status { color: var(--accent); }
.timer-display-box.is-paused .timer-display-status { color: var(--amber); }
.timer-display-box.is-finished .timer-display-status { color: var(--warn); }
.timer-countdown-cfg {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.timer-countdown-cfg[hidden] { display: none; }
.timer-preset-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 5px;
}
.timer-preset-btn {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  border-radius: 8px;
  padding: 5px 0;
  font-size: 0.76rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  transition: border-color 0.14s ease, color 0.14s ease, background 0.14s ease;
}
.timer-preset-btn:hover { border-color: var(--accent); color: var(--accent); }
.timer-preset-btn.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
}
.timer-custom-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.timer-custom-input {
  flex: 1;
  min-width: 0;
  height: 30px;
  padding: 0 9px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
  color: var(--text);
  font-size: 0.8rem;
  font-family: inherit;
}
.timer-custom-input:focus {
  outline: none;
  border-color: var(--accent);
}
.timer-custom-apply {
  height: 30px;
  padding: 0 11px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface-soft);
  color: var(--text);
  font-size: 0.76rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  white-space: nowrap;
}
.timer-custom-apply:hover { border-color: var(--accent); color: var(--accent); }
.timer-actions-row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.timer-action-btn {
  flex: 1;
  height: 32px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--surface-soft);
  color: var(--text);
  font-size: 0.8rem;
  font-weight: 700;
  font-family: inherit;
  cursor: pointer;
  transition: border-color 0.14s ease, background 0.14s ease, color 0.14s ease;
}
.timer-action-btn:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
.timer-action-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.timer-action-primary {
  flex: 1.4;
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}
.timer-action-primary:hover:not(:disabled) {
  background: var(--accent-strong);
  border-color: var(--accent-strong);
  color: #fff;
}
:root[data-theme="dark"] .timer-action-primary { color: #102018; }
:root[data-theme="dark"] .timer-action-primary:hover:not(:disabled) { color: #102018; }
.timer-foot-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 2px;
  border-top: 1px dashed var(--border);
}
.timer-link-btn {
  border: none;
  background: transparent;
  color: var(--muted);
  font-size: 0.74rem;
  font-weight: 600;
  font-family: inherit;
  padding: 3px 4px;
  border-radius: 6px;
  cursor: pointer;
}
.timer-link-btn:hover { color: var(--accent); background: var(--surface-soft); }
.timer-link-btn[hidden] { display: none; }
.timer-alert-banner {
  position: fixed;
  top: calc(var(--topbar-h) + 10px);
  right: 16px;
  z-index: 48;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  max-width: min(360px, calc(100vw - 24px));
  padding: 9px 12px;
  border-radius: 12px;
  background: var(--surface-elevated);
  border: 1px solid var(--warn);
  box-shadow: var(--shadow-active);
  color: var(--text);
  font-size: 0.84rem;
}
.timer-alert-banner[hidden] { display: none; }
.timer-alert-text {
  font-weight: 700;
  color: var(--warn);
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.timer-alert-actions {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: auto;
}
.timer-alert-btn {
  border: 1px solid var(--border);
  background: var(--surface-soft);
  color: var(--text);
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 0.74rem;
  font-weight: 600;
  font-family: inherit;
  cursor: pointer;
  white-space: nowrap;
}
.timer-alert-btn:hover { border-color: var(--accent); color: var(--accent); }
.timer-alert-btn-primary {
  border-color: var(--warn);
  background: var(--warn-soft);
  color: var(--warn);
}
.zen-timer-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.72rem;
  font-variant-numeric: tabular-nums;
  gap: 3px;
}
.zen-timer-chip.is-running { color: var(--accent); }
.zen-timer-chip.is-paused { color: var(--amber); }
.zen-timer-chip.is-finished { color: var(--warn); }
@media (max-width: 640px) {
  .swipe-topbar { padding: 0 10px; gap: 6px; }
  .topbar-actions { gap: 4px; }
  .topbar-btn { padding: 4px 8px; font-size: 0.75rem; gap: 3px; }
  .fs-btn-label { display: none; }
  .about-btn-label { display: none; }
  .fullscreen-toggle-btn,
  .about-topbar-btn { padding: 4px 7px; }
  .topbar-counter { font-size: 0.72rem; padding: 2px 6px; }
  .timer-inline-btn { display: none !important; }
  .timer-readout { font-size: 0.72rem; }
  .timer-popover {
    position: fixed;
    top: calc(var(--topbar-h) + 6px);
    right: 10px;
    left: auto;
    width: min(280px, calc(100vw - 20px));
  }
  .settings-popover {
    position: fixed;
    top: calc(var(--topbar-h) + 6px);
    right: 10px;
    left: auto;
    width: min(326px, calc(100vw - 20px));
    max-height: min(76dvh, calc(100dvh - var(--topbar-h) - 18px));
  }
  .timer-alert-banner {
    right: 10px;
    left: 10px;
    max-width: none;
  }
}
@media (max-width: 480px) {
  .topbar-title { display: none; }
}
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

/* Stage & subtle peeking track */
.deck-viewport {
  position: fixed;
  top: calc(var(--topbar-h) + var(--segbar-h));
  left: 0;
  right: 0;
  max-width: var(--viewport-max-w);
  margin: 0 auto;
  height: var(--stage-h);
  overflow: hidden;
  overflow: clip;
  touch-action: pan-y;
}
@media (min-width: 1641px) {
  .deck-viewport {
    mask-image: linear-gradient(to right, transparent 0, #000 18px, #000 calc(100% - 18px), transparent 100%);
    -webkit-mask-image: linear-gradient(to right, transparent 0, #000 18px, #000 calc(100% - 18px), transparent 100%);
  }
}
.deck-track {
  display: flex;
  align-items: stretch;
  gap: var(--card-gap);
  height: 100%;
  padding: 10px 0 14px;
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
  opacity: 0.62;
  transform: scaleY(0.965);
  cursor: pointer;
}
.swipe-card.is-inactive:hover {
  opacity: 0.88;
}
.swipe-card.is-inactive .swipe-card-shell {
  pointer-events: none;
  user-select: none;
}
.swipe-card.is-far {
  opacity: 0.24;
}

.swipe-card-shell {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}

/* Card Header */
.sc-head {
  flex-shrink: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  padding: 11px 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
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
  white-space: nowrap;
}
.sc-mini-btn:hover { border-color: var(--accent); color: var(--accent); }

/* Two-pane Left Blackboard + Right Conversational Tutor split */
.card-split {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);
  overflow: hidden;
  touch-action: pan-y;
}
.board-pane {
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 22px 26px;
  background-color: var(--board-bg);
  background-image: radial-gradient(var(--board-dot) 1px, transparent 1px);
  background-size: 18px 18px;
  border-right: 1px solid var(--border);
  overscroll-behavior: contain;
  touch-action: pan-y;
  scrollbar-width: thin;
  scrollbar-color: var(--border) transparent;
}
.chat-pane {
  min-width: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 18px 20px 26px;
  background: var(--surface-inset);
  display: flex;
  flex-direction: column;
  gap: 12px;
  overscroll-behavior: contain;
  touch-action: pan-y;
  scrollbar-width: thin;
  scrollbar-color: var(--border) transparent;
}
.board-pane::-webkit-scrollbar,
.chat-pane::-webkit-scrollbar { width: 6px; }
.board-pane::-webkit-scrollbar-thumb,
.chat-pane::-webkit-scrollbar-thumb { background: var(--border); border-radius: 999px; }

@media (max-width: 900px) and (orientation: portrait), (max-width: 559px) {
  .card-split {
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    overscroll-behavior: contain;
  }
  .board-pane,
  .chat-pane {
    overflow: visible;
    flex: none;
    padding: 16px 16px 20px;
  }
  .board-pane {
    border-right: none;
    border-bottom: 1px solid var(--border);
  }
  .chat-pane {
    border-bottom: none;
  }
}
@media (max-width: 640px) {
  .swipe-card { border-radius: 16px; }
  .sc-head { padding: 10px 14px; }
  .topbar-brand { display: none; }
  .hide-sm { display: none !important; }
}

.pane-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 14px;
  padding-bottom: 8px;
  border-bottom: 1px dashed var(--border);
}
.pane-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.04em;
  color: var(--accent);
}
.pane-label::before {
  content: '';
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--accent);
}
.pane-label-chat { color: var(--muted); }
.pane-label-chat::before { background: var(--amber); }

.sc-title {
  margin: 0 0 12px;
  font-size: 1.2rem;
  line-height: 1.42;
}
.sc-body {
  font-size: 0.96rem;
  line-height: 1.8;
}
.sc-body p { margin: 0 0 10px; }
.sc-body p:last-child { margin-bottom: 0; }

/* Board blocks & synced reveal animation */
.board-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.board-block {
  padding: 14px 16px;
  border-radius: 13px;
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: 0 1px 4px rgba(34, 43, 38, 0.04);
  line-height: 1.78;
}
.board-block-label {
  font-size: 0.75rem;
  font-weight: 800;
  color: var(--accent);
  margin-bottom: 6px;
  letter-spacing: 0.02em;
}
.board-block.is-accent {
  border-left: 4px solid var(--accent);
}
@keyframes boardRevealGlow {
  0% {
    opacity: 0.2;
    transform: translateY(6px);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 32%, transparent);
    border-color: var(--accent);
  }
  55% {
    opacity: 1;
    transform: translateY(0);
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 22%, transparent);
    border-color: var(--accent);
  }
  100% {
    opacity: 1;
    transform: translateY(0);
    box-shadow: 0 1px 4px rgba(34, 43, 38, 0.04);
  }
}
.is-just-revealed {
  animation: boardRevealGlow 0.9s ease-out;
}
.board-wait-hint {
  padding: 14px 16px;
  border-radius: 12px;
  border: 1.5px dashed var(--border);
  color: var(--muted);
  font-size: 0.88rem;
  background: color-mix(in srgb, var(--surface) 60%, transparent);
}

/* Chat bubbles */
.chat-stream {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.chat-msg {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}
.chat-msg.is-student {
  flex-direction: row-reverse;
}
.chat-avatar {
  flex: 0 0 34px;
  width: 34px;
  height: 34px;
  border-radius: 11px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 1.12rem;
  line-height: 1;
  background: var(--accent-soft);
  border: 1px solid color-mix(in srgb, var(--accent) 28%, var(--border));
  color: var(--text);
  margin-top: 2px;
  user-select: none;
}
.chat-msg.is-student .chat-avatar {
  background: var(--surface-soft);
  border-color: var(--border);
}
.chat-msg.is-tip .chat-avatar {
  background: var(--accent-soft);
  border-color: color-mix(in srgb, var(--accent) 32%, var(--border));
}
.chat-msg.is-warn .chat-avatar {
  background: var(--amber-soft);
  border-color: color-mix(in srgb, var(--amber) 40%, var(--border));
}
.chat-bubble-wrap {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
}
.chat-msg.is-student .chat-bubble-wrap {
  align-items: flex-end;
}
.chat-bubble {
  max-width: 100%;
  padding: 11px 14px;
  border-radius: 4px 16px 16px 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
  font-size: 0.94rem;
  line-height: 1.72;
}
.chat-bubble p { margin: 0 0 7px; }
.chat-bubble p:last-child { margin-bottom: 0; }
.chat-msg.is-student .chat-bubble {
  border-radius: 16px 4px 16px 16px;
  background: var(--accent-soft);
  border-color: color-mix(in srgb, var(--accent) 42%, var(--border));
}
.chat-msg.is-tip .chat-bubble {
  background: var(--accent-soft);
  border-color: color-mix(in srgb, var(--accent) 32%, var(--border));
}
.chat-msg.is-warn .chat-bubble {
  background: var(--amber-soft);
  border-color: color-mix(in srgb, var(--amber) 40%, var(--border));
}
.chat-bubble-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  padding-left: 2px;
}
.bubble-step-tag {
  font-size: 0.72rem;
  font-weight: 800;
  color: var(--accent);
}
.bubble-stuck-btn,
.step-stuck-btn {
  border: 1px solid color-mix(in srgb, var(--amber) 42%, var(--border));
  background: var(--amber-soft);
  color: var(--amber);
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 0.72rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
  flex-shrink: 0;
  transition: all 0.15s ease;
}
.bubble-stuck-btn:hover,
.step-stuck-btn:hover {
  background: var(--amber);
  color: #fff;
}
:root[data-theme="dark"] .bubble-stuck-btn:hover,
:root[data-theme="dark"] .step-stuck-btn:hover { color: #1F1507; }

.chat-controls {
  margin-top: 4px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.chat-next-btn,
.intro-start-btn {
  border: 1.5px solid var(--accent);
  background: var(--accent);
  color: #fff;
  border-radius: 999px;
  padding: 8px 16px;
  font-size: 0.88rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.16s ease;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
:root[data-theme="dark"] .chat-next-btn,
:root[data-theme="dark"] .intro-start-btn { color: #102018; }
.chat-next-btn:hover,
.intro-start-btn:hover {
  background: var(--accent-strong);
  transform: translateY(-1px);
}
.chat-done-hint {
  border: 1.5px solid var(--accent);
  background: var(--accent-soft);
  color: var(--accent);
  border-radius: 999px;
  padding: 8px 16px;
  font-size: 0.86rem;
  font-weight: 700;
  cursor: pointer;
  font-family: inherit;
  transition: all 0.16s ease;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.chat-done-hint:hover {
  background: var(--accent);
  color: #fff;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px color-mix(in srgb, var(--accent) 28%, transparent);
}
:root[data-theme="dark"] .chat-done-hint:hover { color: #102018; }
.qc-next-btn {
  margin-top: 10px;
}

/* Intro card */
.intro-title {
  margin: 4px 0 10px;
  font-size: 1.5rem;
  line-height: 1.32;
}
.intro-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 10px;
}
.intro-goals {
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  border-radius: 12px;
  padding: 12px 15px;
  margin-top: 10px;
}
.intro-goals h3 {
  margin: 0 0 6px;
  font-size: 0.94rem;
  color: var(--accent);
}
.intro-tips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  font-size: 0.8rem;
  color: var(--muted);
  padding: 9px 12px;
  border-radius: 10px;
  background: var(--surface);
  border: 1px solid var(--border);
}
.intro-tips kbd {
  font-family: ui-monospace, SFMono-Regular, monospace;
  font-size: 0.74rem;
  padding: 1px 5px;
  border-radius: 5px;
  background: var(--surface-soft);
  border: 1px solid var(--border);
  color: var(--text);
}

/* Concept extras */
.concept-panel {
  padding: 15px 17px;
  border-radius: 13px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
}
.takeaway-bar {
  margin-top: 12px;
  padding: 11px 14px;
  border-radius: 11px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 0.92rem;
  font-weight: 700;
}
.plain-fold {
  margin-top: 10px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface);
  overflow: hidden;
}
.plain-fold summary {
  padding: 9px 13px;
  cursor: pointer;
  font-weight: 600;
  font-size: 0.86rem;
  color: var(--accent);
  list-style: none;
}
.plain-fold summary::-webkit-details-marker { display: none; }
.plain-fold-body {
  padding: 2px 13px 12px;
  font-size: 0.92rem;
  line-height: 1.72;
  border-top: 1px solid var(--surface-soft);
}
.analogy-line {
  margin-top: 8px;
  padding: 8px 11px;
  border-radius: 9px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 0.9rem;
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
  line-height: 1.78;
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
}
.pitfall-trap .pitfall-label { color: var(--warn); }
.pitfall-fix .pitfall-label { color: var(--accent); }
.pitfall-amber .pitfall-label { color: var(--amber); }

/* Quick check card */
.qc-options {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.qc-option {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  width: 100%;
  text-align: left;
  padding: 11px 14px;
  border-radius: 12px;
  border: 1.5px solid var(--border);
  background: var(--surface);
  color: var(--text);
  cursor: pointer;
  font-family: inherit;
  font-size: 0.94rem;
  line-height: 1.58;
  transition: all 0.16s ease;
}
.qc-option:hover:not(:disabled) {
  border-color: var(--accent);
  background: var(--accent-soft);
}
.qc-letter {
  flex: 0 0 25px;
  height: 25px;
  border-radius: 8px;
  background: var(--surface-soft);
  color: var(--muted);
  font-family: ui-monospace, monospace;
  font-size: 0.8rem;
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
.qc-option.is-correct .qc-letter { background: var(--accent); color: #fff; }
:root[data-theme="dark"] .qc-option.is-correct .qc-letter { color: #102018; }
.qc-option.is-wrong {
  border-color: var(--warn);
  background: var(--warn-soft);
}
.qc-option.is-wrong .qc-letter { background: var(--warn); color: #fff; }
.qc-feedback {
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid var(--border);
  background: var(--surface);
  line-height: 1.72;
}
.qc-feedback.is-correct { border-left: 4px solid var(--accent); }
.qc-feedback.is-wrong { border-left: 4px solid var(--warn); }
.qc-feedback-head {
  font-weight: 800;
  margin-bottom: 5px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.qc-feedback.is-correct .qc-feedback-head { color: var(--accent); }
.qc-feedback.is-wrong .qc-feedback-head { color: var(--warn); }

/* Example card split */
.ex-prompt-pinned {
  padding: 13px 15px;
  border-radius: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 4px solid var(--accent);
  margin-bottom: 12px;
}
.board-steps {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.board-step-item {
  padding: 12px 14px;
  border-radius: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  line-height: 1.76;
}
.board-step-badge {
  display: inline-block;
  font-size: 0.72rem;
  font-weight: 800;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 2px 8px;
  border-radius: 999px;
  margin-bottom: 5px;
}

/* Exercise split */
.swipe-card .exercise-card {
  margin: 0;
  padding: 0;
  border: none;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}
.swipe-card .exercise-card.card-split {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1.04fr) minmax(0, 0.96fr);
  overflow: hidden;
}
@media (max-width: 900px) and (orientation: portrait), (max-width: 559px) {
  .swipe-card .exercise-card.card-split {
    display: flex;
    flex-direction: column;
    overflow-y: auto;
  }
}
.exercise-work-pane .eval-group {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 6px;
}
.exercise-work-pane .scratch-wrap {
  margin-top: 4px;
}
.exercise-work-pane .scratch-input {
  min-height: 180px;
  font-size: 0.94rem;
}

/* Review card */
.review-stats-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 12px 0;
}
.stat-tile {
  padding: 12px 14px;
  border-radius: 12px;
  background: var(--surface);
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
.review-eval-breakdown {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 12px;
}
.eval-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.8rem;
  font-weight: 600;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
}
.eval-chip.is-ok {
  border-color: color-mix(in srgb, var(--accent) 45%, transparent);
  background: color-mix(in srgb, var(--accent) 12%, var(--surface));
  color: var(--accent);
}
.eval-chip.is-hint {
  border-color: color-mix(in srgb, var(--amber) 45%, transparent);
  background: var(--amber-soft);
  color: var(--amber);
}
.eval-chip.is-stuck {
  border-color: color-mix(in srgb, color-mix(in srgb, var(--warn) 58%, var(--amber)) 48%, transparent);
  background: color-mix(in srgb, color-mix(in srgb, var(--warn) 58%, var(--amber)) 14%, var(--surface));
  color: color-mix(in srgb, var(--warn) 62%, var(--amber));
}
.eval-chip.is-wrong {
  border-color: color-mix(in srgb, var(--warn) 45%, transparent);
  background: color-mix(in srgb, var(--warn) 12%, var(--surface));
  color: var(--warn);
}
.ex-eval-badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 700;
  margin-left: auto;
  border: 1px solid var(--border);
}
.ex-eval-badge[data-state="独立做对"] {
  background: var(--accent); border-color: var(--accent); color: #fff;
}
.ex-eval-badge[data-state="看提示做对"] {
  background: var(--amber); border-color: var(--amber); color: #fff;
}
.ex-eval-badge[data-state="提示后无思路"] {
  background: color-mix(in srgb, var(--warn) 58%, var(--amber));
  border-color: color-mix(in srgb, var(--warn) 58%, var(--amber));
  color: #fff;
}
.ex-eval-badge[data-state="做错"] {
  background: var(--warn); border-color: var(--warn); color: #fff;
}
:root[data-theme="dark"] .ex-eval-badge[data-state="独立做对"] { color: #102018; }
:root[data-theme="dark"] .ex-eval-badge[data-state="看提示做对"] { color: #241907; }
:root[data-theme="dark"] .ex-eval-badge[data-state="提示后无思路"] { color: #231109; }
:root[data-theme="dark"] .ex-eval-badge[data-state="做错"] { color: #270e0c; }
body.overview-mode .ex-eval-badge[data-state] {
  display: inline-flex !important;
}
.review-stuck-box {
  padding: 13px 15px;
  border-radius: 12px;
  background: var(--amber-soft);
  border: 1px solid color-mix(in srgb, var(--amber) 45%, var(--border));
}
.review-stuck-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 8px;
}
.review-stuck-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 11px;
  border-radius: 9px;
  background: var(--surface);
  border: 1px solid var(--border);
  font-size: 0.88rem;
}
.review-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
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
  height: 40px;
  padding: 0 18px;
  border-radius: 999px;
  border: 1.5px solid var(--border);
  background: var(--surface-elevated);
  color: var(--text);
  font-family: inherit;
  font-size: 0.9rem;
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
.dock-btn:disabled { opacity: 0.42; cursor: not-allowed; }
.dock-btn-next {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
  min-width: 126px;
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
  .dock-btn { padding: 0 13px; font-size: 0.84rem; height: 38px; }
  .dock-btn-next { min-width: 100px; }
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
.drawer-head h3 { margin: 0; font-size: 1.04rem; }
.drawer-body {
  padding: 16px 20px 20px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.drawer-filter-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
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
.toc-item-kind { font-size: 0.72rem; color: var(--muted); flex-shrink: 0; }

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
.rescue-chips { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 8px; }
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

/* Overview / Screenshot Mode: expand every pane & every progressive beat */
body.overview-mode .deck-viewport {
  position: static;
  top: auto;
  max-width: none;
  height: auto;
  overflow: visible;
  margin-top: var(--topbar-h);
}
body.overview-mode .deck-track {
  flex-direction: column;
  align-items: center;
  transform: none !important;
  height: auto;
  padding: 20px 16px 64px;
  gap: 20px;
}
body.overview-mode .swipe-card {
  width: min(1160px, 100%);
  flex: none;
  height: auto;
  opacity: 1 !important;
  transform: none !important;
  cursor: default !important;
}
body.overview-mode .swipe-card-shell {
  height: auto;
  overflow: visible;
  pointer-events: auto !important;
  user-select: text !important;
}
body.overview-mode .card-split,
body.overview-mode .swipe-card .exercise-card.card-split {
  overflow: visible;
  height: auto;
}
body.overview-mode .board-pane,
body.overview-mode .chat-pane {
  overflow: visible;
}
body.overview-mode .diagram-fold,
body.overview-mode .card-diagram {
  overflow: visible;
}
body.overview-mode .card-diagram svg {
  max-width: 100%;
  height: auto;
}
body.overview-mode [data-beat-idx],
body.overview-mode [data-board-step],
body.overview-mode .step-row,
body.overview-mode .board-step-item,
body.overview-mode .ex-after-steps {
  display: block !important;
}
body.overview-mode .chat-msg[data-beat-idx],
body.overview-mode .step-row.chat-msg {
  display: flex !important;
}
body.overview-mode .board-wait-hint,
body.overview-mode .chat-next-btn,
body.overview-mode .chat-done-hint,
body.overview-mode .chat-expand-all-btn,
body.overview-mode .step-next-btn,
body.overview-mode .step-all-btn,
body.overview-mode .steps-hint {
  display: none !important;
}
body.overview-mode .swipe-dock,
body.overview-mode .deck-segbar {
  display: none !important;
}

.zen-pill-btn {
  appearance: none;
  border: none;
  background: transparent;
  color: var(--text);
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  min-height: 28px;
  padding: 4px 8px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.2;
  font-family: inherit;
  cursor: pointer;
}
.zen-pill-btn[hidden] { display: none; }
.zen-pill-btn:disabled { opacity: 0.36; cursor: not-allowed; }
.zen-pill-btn:hover:not(:disabled) { color: var(--accent); }
.zen-pill-btn:active:not(:disabled) { background: var(--accent-soft); }

/* In-page immersive fallback mode (when native Fullscreen API is unavailable or blocked) */
html.swipe-focus-mode body:not(.overview-mode) {
  --topbar-h: 0px;
  --segbar-h: 6px;
  --dock-h: 0px;
  --peek-inset: 32px;
  --card-gap: 12px;
  --card-w: calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset));
  --stage-h: calc(100dvh - var(--topbar-h) - var(--segbar-h) - var(--dock-h));
}
html.swipe-focus-mode body:not(.overview-mode) .swipe-topbar,
html.swipe-focus-mode body:not(.overview-mode) .swipe-dock {
  display: none;
}
html.swipe-focus-mode body:not(.overview-mode) .deck-segbar {
  padding: 0 8px;
}
html.swipe-focus-mode body:not(.overview-mode) .deck-seg {
  height: 3px;
}
html.swipe-focus-mode body:not(.overview-mode) .deck-seg.is-current {
  height: 5px;
}
html.swipe-focus-mode body:not(.overview-mode) .deck-track {
  padding: 4px 0 6px;
}
html.swipe-focus-mode body:not(.overview-mode) .swipe-card {
  border-radius: 12px;
}
html.swipe-focus-mode body:not(.overview-mode) .board-pane,
html.swipe-focus-mode body:not(.overview-mode) .chat-pane {
  padding-bottom: 58px;
}
html.swipe-focus-mode body:not(.overview-mode) .idle-reminder-toast {
  bottom: 16px;
}
html.swipe-focus-mode body.overview-mode .deck-track {
  padding: 12px 10px 48px;
}
html.swipe-focus-mode body.overview-mode .swipe-card {
  width: min(1400px, 100%);
}
@media (max-width: 640px) {
  html.swipe-focus-mode body:not(.overview-mode) {
    --peek-inset: 14px;
    --card-gap: 8px;
  }
}
.focus-exit-pill {
  display: none;
  position: fixed;
  right: 14px;
  bottom: 14px;
  z-index: 46;
  gap: 3px;
  align-items: center;
  padding: 4px 6px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--surface-elevated) 88%, transparent);
  border: 1px solid var(--border);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  box-shadow: var(--shadow-active);
}
html.swipe-focus-mode body:not(.overview-mode) .focus-exit-pill {
  display: flex;
}
.focus-exit-btn {
  padding: 4px 10px;
  color: var(--accent);
  white-space: nowrap;
}
.fs-fallback-toast {
  position: fixed;
  top: 14px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 70;
  max-width: calc(100vw - 24px);
  padding: 7px 14px;
  border-radius: 999px;
  background: var(--surface-elevated);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-active);
  color: var(--text);
  font-size: 0.8rem;
  font-weight: 600;
  text-align: center;
  pointer-events: none;
}
.fs-fallback-toast[hidden] { display: none; }

.landscape-zen-pill { display: none; }
@media __LANDSCAPE_COMPACT_MQ__ {
  :root {
    --topbar-h: 38px;
    --segbar-h: 10px;
    --dock-h: 44px;
    --peek-inset: 28px;
    --card-gap: 10px;
    --card-w: calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset));
  }
  html.landscape-zen body:not(.overview-mode) {
    --topbar-h: 0px;
    --segbar-h: 5px;
    --dock-h: 0px;
    --peek-inset: 14px;
    --card-gap: 8px;
    --card-w: calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset));
    --stage-h: calc(100dvh - var(--topbar-h) - var(--segbar-h) - var(--dock-h));
  }
  .swipe-topbar { padding: 0 10px; gap: 6px; }
  .topbar-brand { display: none; }
  .topbar-title { font-size: 0.84rem; }
  .topbar-counter { font-size: 0.74rem; padding: 2px 7px; }
  .topbar-btn { padding: 3px 9px; font-size: 0.75rem; }
  .fs-btn-label { display: none; }
  .about-btn-label { display: none; }
  .fullscreen-toggle-btn,
  .about-topbar-btn { padding: 3px 7px; }
  .sound-popover { padding: 6px 9px; gap: 5px; top: calc(100% + 6px); border-radius: 12px; }
  .idle-reminder-row { padding-top: 4px; gap: 8px; }
  .idle-reminder-label { font-size: 0.72rem; }
  .idle-custom-controls { padding: 6px 8px; gap: 5px; }
  .idle-unit-btn { padding: 1px 6px; font-size: 0.68rem; }
  .idle-duration-value,
  .idle-duration-input,
  .idle-continuous-label { font-size: 0.7rem; }
  .sound-style-details { padding-top: 5px; }
  .sound-style-summary { font-size: 0.72rem; }
  .sound-style-list { gap: 5px; padding-top: 5px; }
  .sound-style-cat { font-size: 0.7rem; min-width: 24px; }
  .sfx-preset-btn { padding: 1px 6px; font-size: 0.69rem; }
  .sound-mute-btn { width: 24px; height: 24px; font-size: 0.82rem; }
  .sound-volume-slider { width: 96px; }
  .sound-volume-value { font-size: 0.72rem; min-width: 36px; }
  .timer-inline-btn { width: 22px; height: 22px; font-size: 0.68rem; }
  .timer-readout { font-size: 0.72rem; }
  .timer-popover { top: calc(100% + 6px); padding: 10px; gap: 8px; }
  .timer-display-main { font-size: 1.45rem; }
  .deck-segbar { padding: 0 10px; }
  body:not(.overview-mode) .deck-track { padding: 4px 0 6px; }
  .swipe-card { border-radius: 14px; }
  .sc-head { padding: 5px 12px; gap: 4px 8px; }
  .card-split { grid-template-columns: minmax(0, 1.04fr) minmax(0, 0.96fr); }
  .board-pane,
  .chat-pane { padding: 10px 12px 16px; font-size: 0.92rem; }
  .pane-bar { margin-bottom: 8px; padding-bottom: 5px; }
  .swipe-dock { gap: 8px; padding: 0 10px; }
  .dock-btn { height: 32px; padding: 0 12px; font-size: 0.8rem; }
  .dock-btn-next { min-width: 96px; }

  /* Immersive landscape (Zen) mode */
  html.landscape-zen body:not(.overview-mode) .swipe-topbar,
  html.landscape-zen body:not(.overview-mode) .swipe-dock { display: none; }
  html.landscape-zen body:not(.overview-mode) .deck-segbar { padding: 0 6px; gap: 3px; }
  html.landscape-zen body:not(.overview-mode) .deck-seg { height: 3px; }
  html.landscape-zen body:not(.overview-mode) .deck-seg.is-current { height: 4px; }
  html.landscape-zen body:not(.overview-mode) .deck-track { padding: 2px 0 3px; }
  html.landscape-zen body:not(.overview-mode) .swipe-card { border-radius: 10px; }
  html.landscape-zen body:not(.overview-mode) .sc-head { padding: 3px 10px; gap: 4px 6px; }
  html.landscape-zen body:not(.overview-mode) .sc-index,
  html.landscape-zen body:not(.overview-mode) .sc-kind,
  html.landscape-zen body:not(.overview-mode) .sc-stuck-tag,
  html.landscape-zen body:not(.overview-mode) .sc-mini-btn { font-size: 0.68rem; padding: 1px 7px; }
  html.landscape-zen body:not(.overview-mode) .board-pane,
  html.landscape-zen body:not(.overview-mode) .chat-pane {
    padding: 7px 11px 42px;
    font-size: 0.9rem;
    line-height: 1.55;
  }
  html.landscape-zen body:not(.overview-mode) .pane-bar { margin-bottom: 5px; padding-bottom: 3px; }
  html.landscape-zen body:not(.overview-mode) .pane-label { font-size: 0.72rem; }
  html.landscape-zen body:not(.overview-mode) .sc-title { font-size: 0.98rem; margin: 0 0 6px; }

  .landscape-zen-pill {
    display: flex;
    position: fixed;
    right: 10px;
    bottom: 6px;
    z-index: 45;
    gap: 4px;
    align-items: center;
    padding: 3px 5px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--surface-elevated) 84%, transparent);
    border: 1px solid var(--border);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    box-shadow: var(--shadow);
  }
  body.overview-mode .landscape-zen-pill { display: none !important; }
  html.swipe-focus-mode body:not(.overview-mode) .focus-exit-pill { display: none !important; }
  html:not(.landscape-zen) .zen-nav-btn { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .deck-track, .swipe-card, .deck-seg, .cloze-chip .cloze-inner, .sound-mute-btn,
  .settings-toggle-btn, .settings-close-btn, .settings-seg-btn, .settings-palette-btn,
  .settings-switch, .settings-switch-thumb, .about-topbar-btn, .fullscreen-toggle-btn,
  .idle-custom-controls, .idle-unit-btn, .sfx-preset-btn, .sound-style-summary, .sound-style-summary::after,
  .sound-style-reset-btn, .idle-toast-btn,
  .timer-mode-btn, .timer-preset-btn, .timer-action-btn, .timer-inline-btn {
    transition: none !important;
  }
  .is-just-revealed,
  .idle-reminder-toast.is-ringing,
  .timer-toggle-btn.is-finished { animation: none !important; }
}
"""
SWIPE_CSS = SWIPE_CSS.replace("__LANDSCAPE_COMPACT_MQ__", LANDSCAPE_COMPACT_MQ)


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
        '<summary>💡 再看一遍大白话 / 直觉解释</summary>'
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
    """Render the left chat pane and return (html, serialized_bubbles_ctx)."""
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
        ctx_bubbles.append({
            "num": idx,
            "role": role_cls,
            "text": txt,
            "plain": b_plain,
            "boardStep": b_step,
        })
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


def _render_split(board_label: str, board_inner: str, chat_html: str) -> str:
    return (
        '<div class="card-split">'
        '<div class="board-pane">'
        f'<div class="pane-bar"><span class="pane-label">{html.escape(board_label)}</span></div>'
        f'{board_inner}'
        '</div>'
        f'{chat_html}'
        '</div>'
    )


def _render_exercise_split(ex: dict[str, Any], prefix: str) -> str:
    """Two-pane exercise card preserving 100% of render_exercise_card semantics."""
    ex_id = str(ex.get("id", prefix))
    ex_type = str(ex.get("type", "练习"))
    ex_src = str(ex.get("source", ""))
    hints = ex.get("hints", [])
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
    eval_btns = "".join(
        f'<button type="button" class="eval-btn" data-eval="{base.esc_attr(lbl)}">{html.escape(lbl)}</button>'
        for lbl in base.EXERCISE_EVAL_OPTIONS
    )
    src_pill = f'<span class="pill pill-subtle">{html.escape(ex_src)}</span>' if ex_src else ""
    sol_fold = (
        f'<details class="fold-sub solution-fold"><summary>展开逐步解析与答案</summary>'
        f'<div class="fold-body">{sol_body}</div></details>'
        if sol_body
        else ""
    )

    return f"""
<article class="exercise-card card-split" data-ex-id="{base.esc_attr(ex_id)}">
  <div class="board-pane">
    <div class="pane-bar"><span class="pane-label">黑板 · 实战原题与提示</span></div>
    <div class="ex-title-wrap" style="margin-bottom:10px;">
      <span class="badge-id">{html.escape(ex_id)}</span>
      <span class="pill">{html.escape(ex_type)}</span>
      {src_pill}
      <span class="ex-eval-badge" data-eval-badge="{base.esc_attr(ex_id)}" hidden></span>
    </div>
    <div class="ex-prompt board-block is-accent sc-body">{base.render_rich_block(ex.get("prompt"))}</div>
    {prompt_diagrams_html}
    {comp_html}
    <div class="ex-folds" style="margin-top:12px;">
      {"".join(hint_blocks)}
      {sol_fold}
    </div>
  </div>
  <div class="chat-pane exercise-work-pane">
    <div class="pane-bar"><span class="pane-label pane-label-chat">你的作答与自评</span></div>
    <div class="eval-group" role="group" aria-label="作答自评">{eval_btns}</div>
    <div class="scratch-wrap">
      <div class="answer-mode-bar" role="group" aria-label="作答方式">
        <span class="answer-mode-label">作答方式：</span>
        <button type="button" class="mode-btn active" data-mode="typst">Typst 输入</button>
        <button type="button" class="mode-btn" data-mode="latex">LaTeX 输入</button>
        <button type="button" class="mode-btn" data-mode="image">答案在图片上</button>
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
        <div class="image-placeholder-hint">本题已留空占位，完成后请随 HTML 截图一并发送本题的手写 / 图片答案。</div>
      </div>
    </div>
    <p class="muted" style="margin:6px 0 0;font-size:0.82rem;">先在草稿纸或右边写完，实在卡住了再去左边黑板点开「提示」逐条看；写完记得点上面的自评标签。</p>
  </div>
</article>
"""


def build_deck_cards(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Compile daily lesson JSON (v2 Whiteboard+Chat or legacy) into ordered swipe cards."""
    cards: list[dict[str, Any]] = []
    context_map: dict[str, dict[str, Any]] = {}
    lesson_title = str(data.get("title", "每日课程"))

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
        has_clozes: bool = False,
        steps_ctx: list[dict[str, Any]] | None = None,
        bubbles_ctx: list[dict[str, Any]] | None = None,
        quiz_answer: int | None = None,
        quiz_title: str = "",
    ) -> None:
        prev_card = cards[-1] if cards else None
        prev_ctx = context_map.get(prev_card["id"], {}) if prev_card else {}
        prev_summary = ""
        if prev_ctx.get("rawText"):
            prev_summary = re.sub(r"\s+", " ", prev_ctx["rawText"]).strip()[:140]
        detected_clozes = ('class="cloze-chip"' in split_html) or ('\\swipeCloze{' in split_html)
        cards.append({
            "id": card_id,
            "kind": kind,
            "kind_label": kind_label,
            "title": title,
            "html": split_html,
            "unit_id": unit_id,
            "unit_title": unit_title,
            "unit_short": unit_short,
            "has_clozes": detected_clozes,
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
        if bubbles_ctx:
            ctx["bubbles"] = bubbles_ctx
        if quiz_answer is not None:
            ctx["quizAnswer"] = quiz_answer
            ctx["quizTitle"] = quiz_title or title
        context_map[card_id] = ctx

    # 1. Intro card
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
        map_title = html.escape(str(map_cfg.get("title", "今天怎么一步步学")))
        map_html = f'<div style="margin-top:12px;"><h3 style="margin:0 0 6px;font-size:0.96rem;">{map_title}</h3><div class="path-grid">{steps_nodes}</div></div>'

    intro_board = (
        f'<div class="intro-meta-row">{"".join(pills)}</div>'
        f'<h1 class="intro-title">{base.render_inline(lesson_title)}</h1>'
        + (f'<div class="intro-goals"><h3>今天搞定这几件事</h3><ul>{goals_li}</ul></div>' if goals_li else "")
        + map_html
        + (f'<div class="tag-row" style="margin-top:12px;"><span class="k">提前备好：</span>{prereq_tags}</div>' if prereq_tags else "")
        + (f'<div class="callout" style="margin-top:12px;"><strong>完成标志：</strong>{base.render_inline(str(data["completion_criteria"]))}</div>' if data.get("completion_criteria") else "")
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
        '<div class="intro-tips">'
        '<span>点击左右细边切卡</span>'
        '<span><kbd>←</kbd><kbd>→</kbd> 翻页</span>'
        '<span><kbd>Space</kbd> 继续听讲 / 揭晓挖空</span>'
        '<span><kbd>U</kbd> 没听懂</span>'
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
        _render_split("黑板 · 今日路线", intro_board, intro_chat),
        unit_id="INTRO",
        unit_title="课程导览",
        unit_short="导览",
        raw_text=_to_plain_text(goals),
        bubbles_ctx=intro_bctx,
    )

    for w_idx, w in enumerate(data.get("widgets") or [], start=1):
        w_title = str(w.get("title", f"交互实验 {w_idx}")) if isinstance(w, dict) else f"交互实验 {w_idx}"
        w_cap = str(w.get("caption", "")) if isinstance(w, dict) else ""
        w_plain = _to_plain_text(w.get("plain")) if isinstance(w, dict) else ""
        w_dialogue = _normalize_dialogue(w.get("dialogue")) if isinstance(w, dict) else []
        if not w_dialogue:
            if w_cap:
                w_dialogue.append({"role": "teacher", "text": f"先动手试试左边黑板上的滑块！{w_cap}", "cta": "", "board_step": None, "plain": "", "emoji": "🎛️"})
            if w_plain:
                w_dialogue.append({"role": "tip", "text": w_plain, "cta": "", "board_step": None, "plain": "", "emoji": "💡"})
            if not w_dialogue:
                w_dialogue.append({"role": "teacher", "text": "拖动左边黑板上的控件，看看图像和数字是怎么跟着变化的。", "cta": "", "board_step": None, "plain": "", "emoji": "👀"})
        w_chat, w_bctx = _render_dialogue_pane(
            f"card-top-widget-{w_idx}",
            w_dialogue,
            pane_title="老师带你玩图",
            card_kind="widget",
            progressive=len(w_dialogue) > 1,
            initial_shown=1,
        )
        w_board = f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>' + base.render_widgets([w])
        register(
            f"card-top-widget-{w_idx}",
            "widget",
            "交互实验",
            w_title,
            _render_split("黑板 · 动手实验", w_board, w_chat),
            unit_id="INTRO",
            unit_title="课程导览",
            unit_short="实验",
            raw_text=f"{w_title}\n{w_cap}",
            plain=w_plain,
            bubbles_ctx=w_bctx,
        )

    # 2. Units
    for u_idx, u in enumerate(data.get("units", []), start=1):
        uid = str(u.get("id", f"U{u_idx}"))
        utitle = str(u.get("title", f"单元 {u_idx}"))
        ushort = f"单元 {u_idx}"

        # Concept cards
        raw_exp = u.get("explanation")
        exp_items: list[Any]
        if isinstance(raw_exp, list):
            exp_items = [x for x in raw_exp if x]
        elif raw_exp:
            exp_items = base.as_paragraphs(raw_exp)
        else:
            exp_items = []

        for e_idx, item in enumerate(exp_items, start=1):
            card_id = f"card-{uid}-concept-{e_idx}"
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
                dialogue_list = _normalize_dialogue(item.get("dialogue"))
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
                raw_dlg_text = "\n".join(d["text"] for d in dialogue_list)
                has_c = _has_cloze(raw_board_text) or _has_cloze(raw_dlg_text) or _has_cloze(c_takeaway)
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
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    dialogue_list,
                    pane_title="老师讲解",
                    card_kind="concept",
                    progressive=len(dialogue_list) > 1,
                    initial_shown=1,
                    extra_footer=extra_fold,
                )
                raw_ctx = raw_board_text + (f"\n一句话记住：{c_takeaway}" if c_takeaway else "")
            else:
                c_body_raw = str(item).strip()
                c_title = _extract_legacy_title(c_body_raw, f"{ushort} · 核心要点 {e_idx}")
                c_plain = ""
                c_analogy = ""
                has_c = _has_cloze(c_body_raw)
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
                _render_split("黑板 · 核心板书", board_inner, chat_html),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_ctx,
                plain=c_plain,
                analogy=c_analogy,
                has_clozes=has_c,
                bubbles_ctx=b_ctx,
            )

        # Pitfall cards
        for p_idx, pit in enumerate(u.get("pitfalls") or [], start=1):
            card_id = f"card-{uid}-pitfall-{p_idx}"
            if isinstance(pit, dict):
                p_title = str(pit.get("title") or f"{ushort} · 高频避坑 {p_idx}")
                p_trap = _to_plain_text(pit.get("trap") or pit.get("mistake") or pit.get("body"))
                p_fix = _to_plain_text(pit.get("fix") or pit.get("rule"))
                p_plain = _to_plain_text(pit.get("plain"))
                p_dialogue = _normalize_dialogue(pit.get("dialogue"))
                if not p_dialogue:
                    p_dialogue.append({"role": "warn", "text": "这里考试最容易丢分！先瞄一眼左边黑板红色框里的常见踩坑写法。", "cta": "", "board_step": None, "plain": "", "emoji": "🚨"})
                    if p_plain:
                        p_dialogue.append({"role": "teacher", "text": p_plain, "cta": "", "board_step": None, "plain": "", "emoji": "⚠️"})
                    elif p_fix:
                        p_dialogue.append({"role": "tip", "text": "下次遇到类似信号，先稳住套左边黑板绿色框里的正确铁律就行。", "cta": "", "board_step": None, "plain": "", "emoji": "🛡️"})
                has_c = _has_cloze(p_trap) or _has_cloze(p_fix)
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
                chat_html, b_ctx = _render_dialogue_pane(
                    card_id,
                    p_dialogue,
                    pane_title="老师提醒",
                    card_kind="pitfall",
                    progressive=len(p_dialogue) > 1,
                    initial_shown=1,
                )
                raw_p = f"常见误区：{p_trap}\n正确铁律：{p_fix}"
            else:
                p_body = str(pit).strip()
                p_title = _extract_legacy_title(p_body, f"{ushort} · 易错避坑 {p_idx}")
                p_plain = ""
                has_c = _has_cloze(p_body)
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
                _render_split("黑板 · 避坑对照", board_inner, chat_html),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=raw_p,
                plain=p_plain,
                has_clozes=has_c,
                bubbles_ctx=b_ctx,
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
            qc_lead = str(qc.get("lead") or "来个 3 秒快检！瞄一眼左边黑板上的问题，凭第一直觉你选哪个？")
            qc_emoji = html.escape(str(qc.get("emoji") or "⚡").strip() or "⚡")

            opts_html = "".join(
                f'<button type="button" class="qc-option" data-qc-id="{base.esc_attr(card_id)}" data-opt-idx="{o_idx}">'
                f'<span class="qc-letter">{chr(65 + o_idx)}</span>'
                f'<span>{base.render_inline(opt)}</span>'
                f'</button>'
                for o_idx, opt in enumerate(qc_opts)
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
            chat_inner = (
                f'<div class="chat-pane quick-check-box" data-qc-id="{base.esc_attr(card_id)}" data-answer="{qc_ans}">'
                f'<div class="pane-bar"><span class="pane-label pane-label-chat">3 秒快问快答</span></div>'
                f'<div class="chat-msg is-teacher"><div class="chat-avatar" aria-hidden="true">{qc_emoji}</div>'
                f'<div class="chat-bubble-wrap"><div class="chat-bubble">{base.render_rich_block(qc_lead)}</div></div></div>'
                f'<div class="qc-options">{opts_html}</div>'
                f'<div class="qc-feedback" hidden>'
                f'<div class="qc-feedback-head"><span class="qc-verdict"></span>'
                f'<button type="button" class="sc-mini-btn qc-stuck-btn" data-sfx="warn" data-card-id="{base.esc_attr(card_id)}" hidden>标记待追问</button>'
                f'</div>'
                f'<div class="qc-exp">{base.render_rich_block(qc_exp)}</div>'
                + _render_plain_fold(qc_plain)
                + '<button type="button" class="chat-done-hint qc-next-btn">继续下一张 →</button>'
                + '</div></div>'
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
                _render_split("黑板 · 快检题面", board_inner, chat_inner),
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
            card_id = f"card-{uid}-widget-{w_idx}"
            w_title = str(w.get("title", f"交互实验 {w_idx}")) if isinstance(w, dict) else f"交互实验 {w_idx}"
            w_cap = str(w.get("caption", "")) if isinstance(w, dict) else ""
            w_plain = _to_plain_text(w.get("plain")) if isinstance(w, dict) else ""
            w_dialogue = _normalize_dialogue(w.get("dialogue")) if isinstance(w, dict) else []
            if not w_dialogue:
                if w_cap:
                    w_dialogue.append({"role": "teacher", "text": f"先动手拖一拖左边黑板上的滑块！{w_cap}", "cta": "", "board_step": None, "plain": "", "emoji": "🎛️"})
                if w_plain:
                    w_dialogue.append({"role": "tip", "text": w_plain, "cta": "", "board_step": None, "plain": "", "emoji": "💡"})
                if not w_dialogue:
                    w_dialogue.append({"role": "teacher", "text": "边拖左边黑板上的控件边看变化，很多公式一眼就明白啦。", "cta": "", "board_step": None, "plain": "", "emoji": "👀"})
            w_chat, w_bctx = _render_dialogue_pane(
                card_id,
                w_dialogue,
                pane_title="老师带你玩图",
                card_kind="widget",
                progressive=len(w_dialogue) > 1,
                initial_shown=1,
            )
            w_board = f'<h2 class="sc-title">{base.render_inline(w_title)}</h2>' + base.render_widgets([w])
            register(
                card_id,
                "widget",
                "交互实验",
                w_title,
                _render_split("黑板 · 动手实验", w_board, w_chat),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=f"{w_title}\n{w_cap}",
                plain=w_plain,
                bubbles_ctx=w_bctx,
            )

        # Worked example cards (Left blackboard: pinned prompt + synced derivation; Right chat: step-by-step tutor)
        for ex_idx, ex in enumerate(u.get("examples") or [], start=1):
            ex_id = str(ex.get("id") or f"{uid}-E{ex_idx}")
            card_id = f"card-{ex_id}"
            ex_title = str(ex.get("title") or f"例题 {ex_idx}")
            ex_src = str(ex.get("source") or "")
            ex_prompt = _to_plain_text(ex.get("prompt"))
            ex_opening = str(ex.get("opening") or "先别急着动笔，瞄一眼左边黑板上的原题，想想第一步应该干嘛？想好了就点下面跟我一步步走。")
            ex_opening_emoji = html.escape(str(ex.get("opening_emoji") or "🧭").strip() or "🧭")
            ex_steps = ex.get("steps") or []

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

                steps_ctx.append({
                    "num": s_idx,
                    "action": act_raw,
                    "board": board_raw,
                    "talk": talk_raw,
                    "reason": rsn_raw,
                    "plain": stp_plain,
                })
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
                f'<button type="button" class="chat-next-btn step-next-btn">听老师讲第 1 步 (0/{len(ex_steps)}) →</button>'
                f'<button type="button" class="chat-done-hint step-done-hint" hidden>这道例题过啦，切下一张练手 →</button>'
                f'</div></div>'
            )
            register(
                card_id,
                "example",
                "分步例题",
                ex_title,
                _render_split("黑板 · 原题与板书", board_inner, chat_inner),
                unit_id=uid,
                unit_title=utitle,
                unit_short=ushort,
                raw_text=ex_prompt,
                steps_ctx=steps_ctx,
            )

        # Exercise cards (split: Left prompt/hints/solution; Right Typst/Image/Self-eval)
        for q_idx, ex in enumerate(u.get("exercises") or [], start=1):
            ex_id = str(ex.get("id") or f"{uid}-Q{q_idx}")
            ex_type = str(ex.get("type") or "练习")
            ex_title = f"{ex_id}｜{ex_type}"
            register(
                f"card-{ex_id}",
                "exercise",
                "实战练习",
                ex_title,
                _render_exercise_split(ex, f"{uid}-Q{q_idx}"),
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
        register(
            f"card-{ex_id}",
            "exercise",
            "跨单元综合",
            ex_title,
            _render_exercise_split(ex, f"M{m_idx}"),
            unit_id="MIXED",
            unit_title="跨单元综合",
            unit_short="综合",
            raw_text=_to_plain_text(ex.get("prompt")),
        )

    # 4. Review & Submit card
    review_pts = data.get("review_points") or []
    pts_html = "".join(
        f'<div class="board-block" style="padding:11px 14px;">'
        f'<strong>{i:02d}</strong> · {base.render_inline(str(pt))}</div>'
        for i, pt in enumerate(review_pts, start=1)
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
        '</div>'
        '<p class="muted" style="margin:4px 0 0;font-size:0.84rem;">复制内容保留全部 Typst 公式与图片作答占位标注；如果手写拍照，搭配「展开全部」截图一起发最省心。</p>'
        '</div>'
    )
    register(
        "card-review",
        "review",
        "收尾复盘",
        "今日复盘与反馈提交",
        _render_split("黑板 · 今日小结", review_board, review_chat),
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
            f'<div class="swipe-card-shell">'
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

    palette_buttons_html = "".join(
        f'<button type="button" class="settings-palette-btn" data-palette-option="{base.esc_attr(p["id"])}" aria-pressed="false">'
        f'<span class="palette-swatch" data-swatch-id="{base.esc_attr(p["id"])}" aria-hidden="true"></span>'
        f'<span class="palette-label">{html.escape(p["label"])}</span>'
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
          <span class="timer-icon" aria-hidden="true">⏱</span>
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
            <input type="number" class="timer-custom-input" id="timer-custom-min" min="1" max="300" step="1" placeholder="自定义分钟（1–300）" aria-label="自定义倒计时分钟数">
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
        <span aria-hidden="true">⚙</span><span class="settings-btn-label">设置</span>
      </button>
      <div class="settings-popover" id="settings-popover" role="dialog" aria-label="偏好设置" hidden>
        <div class="settings-head">
          <span class="settings-title">偏好设置</span>
          <button type="button" class="settings-close-btn" id="settings-close-btn">收起 Esc</button>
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
          </div>
          <details class="sound-style-details" id="sound-style-details">
            <summary class="sound-style-summary">🎵 自定义音效</summary>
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

<div id="landscape-zen-pill" class="landscape-zen-pill" role="toolbar" aria-label="横屏快捷栏">
  <button type="button" class="zen-pill-btn zen-timer-chip" id="zen-timer-chip" title="打开计时器" aria-label="打开计时器" hidden>⏱ <span id="zen-timer-text">15:00</span></button>
  <button type="button" class="zen-pill-btn zen-nav-btn" id="zen-prev-btn" title="上一张" aria-label="上一张">‹</button>
  <button type="button" class="zen-pill-btn zen-nav-btn" id="zen-next-btn" title="下一张" aria-label="下一张">›</button>
  <button type="button" class="zen-pill-btn" id="zen-fs-btn" title="进入全屏" aria-label="切换全屏" aria-pressed="false">⛶</button>
  <button type="button" class="zen-pill-btn" id="zen-toggle-btn" title="展开工具栏" aria-label="展开或收起工具栏" aria-pressed="false">☰</button>
</div>

<div id="focus-exit-pill" class="focus-exit-pill" role="toolbar" aria-label="沉浸全屏快捷栏">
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
  let activeRescue = { cardId: null, stepNum: null, bubbleIdx: null, chips: [] };

  const counterEl = document.getElementById('topbar-counter');
  const prevBtn = document.getElementById('dock-prev-btn');
  const nextBtn = document.getElementById('dock-next-btn');
  const zenPrevBtn = document.getElementById('zen-prev-btn');
  const zenNextBtn = document.getElementById('zen-next-btn');
  const zenFsBtn = document.getElementById('zen-fs-btn');
  const zenToggleBtn = document.getElementById('zen-toggle-btn');
  const fsToggleBtn = document.getElementById('fullscreen-toggle-btn');
  const fsBtnLabel = document.getElementById('fs-btn-label');
  const focusExitPill = document.getElementById('focus-exit-pill');
  const focusPrevBtn = document.getElementById('focus-prev-btn');
  const focusNextBtn = document.getElementById('focus-next-btn');
  const focusExitBtn = document.getElementById('focus-exit-btn');
  const fsFallbackToast = document.getElementById('fs-fallback-toast');
  const PAGE_DEFAULTS = (typeof window !== 'undefined' && window.SWIPE_PAGE_DEFAULTS && typeof window.SWIPE_PAGE_DEFAULTS === 'object') ? window.SWIPE_PAGE_DEFAULTS : {};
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
  const settingsControl = document.getElementById('settings-control');
  const settingsToggleBtn = document.getElementById('settings-toggle-btn');
  const settingsPopover = document.getElementById('settings-popover');
  const settingsCloseBtn = document.getElementById('settings-close-btn');
  const settingsPaletteGrid = document.getElementById('settings-palette-grid');
  const themeOptionBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-theme-option]')] : [];
  const mathModeOptionBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-math-mode-option]')] : [];
  const settingsShowTimerBtn = document.getElementById('settings-show-timer-btn');
  const settingsTimerHint = document.getElementById('settings-timer-hint');
  const topbarAboutBtn = document.getElementById('topbar-about-btn');
  const clozeDefaultBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-cloze-default-option]')] : [];
  const soundControl = document.getElementById('sound-control');
  const soundToggleBtn = document.getElementById('sound-toggle-btn');
  const soundPopover = document.getElementById('sound-popover');
  const soundMuteBtn = document.getElementById('sound-mute-btn');
  const soundVolumeSlider = document.getElementById('sound-volume-slider');
  const soundVolumeValue = document.getElementById('sound-volume-value');
  const idleEnableSwitch = document.getElementById('idle-enable-switch');
  const idleCustomControls = document.getElementById('idle-custom-controls');
  const idleUnitBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-idle-unit]')] : [];
  const idleDurationSlider = document.getElementById('idle-duration-slider');
  const idleDurationInput = document.getElementById('idle-duration-input');
  const idleDurationValue = document.getElementById('idle-duration-value');
  const idleContinuousSwitch = document.getElementById('idle-continuous-switch');
  const idleReminderToast = document.getElementById('idle-reminder-toast');
  const idleReminderMsg = document.getElementById('idle-reminder-msg');
  const idleResumeBtn = document.getElementById('idle-resume-btn');
  const idleDisableBtn = document.getElementById('idle-disable-btn');
  const soundStyleDetails = document.getElementById('sound-style-details');
  const sfxPresetRoot = settingsPopover || soundPopover;
  const sfxPresetBtns = sfxPresetRoot ? [...sfxPresetRoot.querySelectorAll('.sfx-preset-btn')] : [];
  const soundStyleResetBtn = document.getElementById('sound-style-reset-btn');
  let onSoundButtonSync = null;
  let onPresetSync = null;
  let onTimerRunningChangeForIdle = null;
  let onIdleContextChange = null;
  let onIdleUserAction = null;
  let lastTimerRunningForIdle = false;

  const SHOW_TIMER_KEY = 'swipe-review:show-timer';
  const CLOZE_DEFAULT_KEY = 'swipe-review:cloze-default';
  const DEFAULT_SHOW_TIMER = PAGE_DEFAULTS.show_timer !== false;
  const DEFAULT_CLOZE_MODE = PAGE_DEFAULTS.cloze_default === 'revealed' ? 'revealed' : 'hidden';
  function normalizeShowTimerPref(raw) {
    if (raw === 'off' || raw === 'false' || raw === '0' || raw === false) return false;
    return true;
  }
  function loadShowTimerPref() {
    try {
      const raw = localStorage.getItem(SHOW_TIMER_KEY);
      if (raw === null || raw === '') return DEFAULT_SHOW_TIMER;
      return normalizeShowTimerPref(raw);
    } catch (_e) {
      return DEFAULT_SHOW_TIMER;
    }
  }
  function normalizeClozeDefault(raw) {
    return raw === 'revealed' ? 'revealed' : 'hidden';
  }
  function loadClozeDefaultPref() {
    try {
      const raw = localStorage.getItem(CLOZE_DEFAULT_KEY);
      if (raw === null || raw === '') return DEFAULT_CLOZE_MODE;
      return normalizeClozeDefault(raw);
    } catch (_e) {
      return DEFAULT_CLOZE_MODE;
    }
  }
  let showTimerPref = loadShowTimerPref();
  let clozeDefaultPref = loadClozeDefaultPref();

  const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';
  const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';
  const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';
  const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';
  const IDLE_MIN_SEC = 10;
  const IDLE_MAX_SEC = 3600;
  const IDLE_DEFAULT_ACTIVE_SEC = 180;
  const IDLE_CONTINUOUS_INTERVAL_MS = 2400;
  const MAX_IDLE_BEEPS = 2;
  function normalizeIdleSeconds(raw) {
    const n = Number(raw);
    if (!Number.isFinite(n) || n <= 0) return 0;
    return Math.round(Math.min(IDLE_MAX_SEC, Math.max(IDLE_MIN_SEC, n)));
  }
  function normalizeIdleMinutes(raw) {
    const n = Number(raw);
    if (!Number.isFinite(n) || n <= 0) return 0;
    return normalizeIdleSeconds(n * 60) / 60;
  }
  function formatIdleDuration(secRaw) {
    const sec = normalizeIdleSeconds(secRaw);
    if (sec <= 0) return '关';
    if (sec % 60 === 0) return `${sec / 60} 分钟`;
    if (sec < 60) return `${sec} 秒`;
    return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
  }
  function shouldPauseIdleReminder(ctx) {
    if (!ctx || ctx.hidden || ctx.timerRunning) return true;
    const sec = (typeof ctx.idleSeconds === 'number' && Number.isFinite(ctx.idleSeconds))
      ? ctx.idleSeconds
      : ((Number(ctx.idleMinutes) || 0) * 60);
    if (sec <= 0) return true;
    if (ctx.isOverview) return false;
    if (ctx.cardKind === 'review' || ctx.cardKind === 'exercise') return true;
    if (ctx.cardKind === 'quick_check' && !ctx.quizAnswered) return true;
    return false;
  }
  const timerControl = document.getElementById('timer-control');
  const timerToggleBtn = document.getElementById('timer-toggle-btn');
  const timerReadout = document.getElementById('timer-readout');
  const timerDot = document.getElementById('timer-dot');
  const timerInlineToggle = document.getElementById('timer-inline-toggle');
  const timerInlineHide = document.getElementById('timer-inline-hide');
  const timerPopover = document.getElementById('timer-popover');
  const timerModeCountdown = document.getElementById('timer-mode-countdown');
  const timerModeStopwatch = document.getElementById('timer-mode-stopwatch');
  const timerDisplayBox = document.getElementById('timer-display-box');
  const timerDisplayMain = document.getElementById('timer-display-main');
  const timerDisplayStatus = document.getElementById('timer-display-status');
  const timerCountdownCfg = document.getElementById('timer-countdown-cfg');
  const timerPresetBtns = [...document.querySelectorAll('[data-timer-preset]')];
  const timerCustomMin = document.getElementById('timer-custom-min');
  const timerCustomApply = document.getElementById('timer-custom-apply');
  const timerStartPauseBtn = document.getElementById('timer-start-pause-btn');
  const timerResetBtn = document.getElementById('timer-reset-btn');
  const timerHideBtn = document.getElementById('timer-hide-btn');
  const timerCollapseBtn = document.getElementById('timer-collapse-btn');
  const timerAlertBanner = document.getElementById('timer-alert-banner');
  const timerAlertText = document.getElementById('timer-alert-text');
  const timerAlertPlus5 = document.getElementById('timer-alert-plus5');
  const timerAlertReset = document.getElementById('timer-alert-reset');
  const timerAlertDismiss = document.getElementById('timer-alert-dismiss');
  const zenTimerChip = document.getElementById('zen-timer-chip');
  const zenTimerText = document.getElementById('zen-timer-text');

  // Lightweight zero-dependency Web Audio synthesizer for button & warning cues
  const SwipeAudio = (() => {
    const SOUND_KEY = 'swipe-review:sound';
    const VOLUME_KEY = 'swipe-review:sound-volume';
    const SOUND_PRESETS_KEY = 'swipe-review:sound-presets';
    const SOUND_PRESETS = {
      nav: ['default', 'paper', 'marimba', 'bubble'],
      success: ['default', 'chime', 'arcade', 'bell'],
      tap: ['default', 'mech', 'wood', 'drop'],
      idle: ['default', 'chime', 'soft', 'radar'],
    };
    const MAX_VOLUME = 2.0;
    const BASE_GAIN = 2.8;
    const MASTER_CEILING = 0.92;
    function normalizeSoundPresets(raw) {
      const src = raw && typeof raw === 'object' ? raw : {};
      const out = {};
      Object.keys(SOUND_PRESETS).forEach(cat => {
        const val = typeof src[cat] === 'string' ? src[cat] : 'default';
        out[cat] = SOUND_PRESETS[cat].includes(val) ? val : 'default';
      });
      return out;
    }
    let ctx = null;
    let masterOut = null;
    let masterOutCtx = null;
    let cachedNoiseBuf = null;
    let cachedNoiseCtx = null;
    const audioDefaults = (typeof PAGE_DEFAULTS !== 'undefined' && PAGE_DEFAULTS && typeof PAGE_DEFAULTS === 'object') ? PAGE_DEFAULTS : {};
    let enabled = audioDefaults.sound !== false;
    let volume = (typeof audioDefaults.sound_volume === 'number' && Number.isFinite(audioDefaults.sound_volume))
      ? Math.min(MAX_VOLUME, Math.max(0, audioDefaults.sound_volume / 100))
      : 1.0;
    let lastNonZeroVolume = volume > 0 ? volume : 1.0;
    if (volume <= 0) enabled = false;
    let presets = normalizeSoundPresets(audioDefaults.sound_presets);

    function parseSavedVolume(raw) {
      const parsed = parseFloat(raw);
      if (!Number.isFinite(parsed)) return null;
      const isBoostFloat = parsed > 1 && parsed <= MAX_VOLUME && !Number.isInteger(parsed);
      const normalized = (parsed > 1 && !isBoostFloat) ? parsed / 100 : parsed;
      return Math.min(MAX_VOLUME, Math.max(0, normalized));
    }

    function volumeScale(v) {
      if (v <= 0) return 0;
      if (v <= 1) return Math.pow(v, 1.35);
      return v;
    }

    try {
      const saved = localStorage.getItem(SOUND_KEY);
      if (saved === 'off') enabled = false;
      else if (saved === 'on') enabled = true;
      const savedVol = localStorage.getItem(VOLUME_KEY);
      if (savedVol !== null && savedVol !== '') {
        const parsedVol = parseSavedVolume(savedVol);
        if (parsedVol !== null) {
          volume = parsedVol;
          if (volume > 0) lastNonZeroVolume = volume;
          else enabled = false;
        }
      }
    } catch (_e) {}
    try {
      const savedPresets = localStorage.getItem(SOUND_PRESETS_KEY);
      if (savedPresets) {
        presets = normalizeSoundPresets(JSON.parse(savedPresets));
      }
    } catch (_e) {}
    let lastTickAt = 0;

    function getCtx() {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      if (!ctx) ctx = new AC();
      if (ctx.state === 'suspended') {
        try { ctx.resume().catch(() => {}); } catch (_e) {}
      }
      return ctx;
    }

    function getMasterBus(c) {
      if (masterOut && masterOutCtx === c) return masterOut;
      masterOutCtx = c;
      if (typeof c.createDynamicsCompressor === 'function') {
        try {
          const comp = c.createDynamicsCompressor();
          comp.threshold.setValueAtTime(-6, c.currentTime);
          comp.knee.setValueAtTime(10, c.currentTime);
          comp.ratio.setValueAtTime(6, c.currentTime);
          comp.attack.setValueAtTime(0.003, c.currentTime);
          comp.release.setValueAtTime(0.1, c.currentTime);
          comp.connect(c.destination);
          masterOut = comp;
          return masterOut;
        } catch (_e) {}
      }
      masterOut = c.destination;
      return masterOut;
    }

    function playTone(c, type, freqStart, freqEnd, startOffset, dur, vol, useFilter) {
      const t0 = c.currentTime + startOffset;
      const osc = c.createOscillator();
      const gain = c.createGain();
      const scaledVol = Math.min(MASTER_CEILING, Math.max(0.0001, vol * BASE_GAIN * volumeScale(volume)));
      osc.type = type;
      osc.frequency.setValueAtTime(freqStart, t0);
      if (freqEnd && freqEnd !== freqStart) {
        osc.frequency.exponentialRampToValueAtTime(freqEnd, t0 + dur);
      }
      const attackDur = Math.min(0.008, dur * 0.2);
      const holdEnd = t0 + Math.max(attackDur, Math.min(dur * 0.42, 0.045));
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.linearRampToValueAtTime(scaledVol, t0 + attackDur);
      gain.gain.setValueAtTime(scaledVol, holdEnd);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);

      if (useFilter) {
        const filter = c.createBiquadFilter();
        filter.type = 'lowpass';
        filter.frequency.setValueAtTime(2200, t0);
        osc.connect(filter);
        filter.connect(gain);
      } else {
        osc.connect(gain);
      }
      gain.connect(getMasterBus(c));
      osc.start(t0);
      osc.stop(t0 + dur + 0.02);
    }

    function getNoiseBuffer(c) {
      if (cachedNoiseBuf && cachedNoiseCtx === c) return cachedNoiseBuf;
      const len = Math.max(1, Math.floor(c.sampleRate * 0.25));
      const buf = c.createBuffer(1, len, c.sampleRate);
      const data = buf.getChannelData(0);
      for (let i = 0; i < len; i += 1) {
        data[i] = Math.random() * 2 - 1;
      }
      cachedNoiseBuf = buf;
      cachedNoiseCtx = c;
      return buf;
    }

    function playNoise(c, dur, freqStart, freqEnd, q, startOffset, vol) {
      const buf = getNoiseBuffer(c);
      const t0 = c.currentTime + startOffset;
      const src = c.createBufferSource();
      src.buffer = buf;
      const filter = c.createBiquadFilter();
      filter.type = 'bandpass';
      filter.Q.setValueAtTime(q || 1.2, t0);
      filter.frequency.setValueAtTime(freqStart, t0);
      if (freqEnd && freqEnd !== freqStart) {
        filter.frequency.exponentialRampToValueAtTime(freqEnd, t0 + dur);
      }
      const gain = c.createGain();
      const scaledVol = Math.min(MASTER_CEILING, Math.max(0.0001, vol * BASE_GAIN * volumeScale(volume)));
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.linearRampToValueAtTime(scaledVol, t0 + Math.min(0.015, dur * 0.2));
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      src.connect(filter);
      filter.connect(gain);
      gain.connect(getMasterBus(c));
      src.start(t0, 0, Math.min(dur, buf.duration));
      src.stop(t0 + Math.min(dur, buf.duration) + 0.02);
    }

    // `step` and `tick` intentionally share the `tap` preset category.
    const TAP_PRESET_PLAYERS = {
      tap: {
        mech: c => {
          playNoise(c, 0.028, 2200, 900, 1.8, 0, 0.045);
          playTone(c, 'triangle', 190, 95, 0, 0.026, 0.06, true);
        },
        wood: c => {
          playTone(c, 'sine', 340, 260, 0, 0.048, 0.1, true);
          playTone(c, 'triangle', 680, 420, 0, 0.024, 0.04, true);
        },
        drop: c => {
          playTone(c, 'sine', 520, 880, 0, 0.065, 0.075, false);
        },
        default: c => {
          playTone(c, 'sine', 580, 420, 0, 0.055, 0.08, false);
        },
      },
      step: {
        mech: c => {
          playNoise(c, 0.032, 2600, 1100, 1.9, 0, 0.045);
          playTone(c, 'triangle', 260, 340, 0, 0.04, 0.06, true);
        },
        wood: c => {
          playTone(c, 'sine', 392, 460, 0, 0.06, 0.095, true);
        },
        drop: c => {
          playTone(c, 'sine', 560, 980, 0, 0.075, 0.08, false);
        },
        default: c => {
          playTone(c, 'sine', 460, 640, 0, 0.075, 0.085, false);
        },
      },
      tick: {
        mech: c => {
          playNoise(c, 0.016, 2600, 1400, 2.2, 0, 0.025);
        },
        wood: c => {
          playTone(c, 'sine', 420, 340, 0, 0.022, 0.04, true);
        },
        drop: c => {
          playTone(c, 'sine', 640, 860, 0, 0.024, 0.035, false);
        },
        default: c => {
          playTone(c, 'sine', 800, 700, 0, 0.02, 0.035, false);
        },
      },
    };

    function play(kind = 'tap') {
      if (!enabled || volume <= 0) return;
      try {
        if (kind === 'tick') {
          const now = Date.now();
          if (now - lastTickAt < 45) return;
          lastTickAt = now;
        }
        const c = getCtx();
        if (!c) return;
        if (Object.prototype.hasOwnProperty.call(TAP_PRESET_PLAYERS, kind)) {
          const family = TAP_PRESET_PLAYERS[kind];
          const playTap = Object.prototype.hasOwnProperty.call(family, presets.tap) ? family[presets.tap] : family.default;
          playTap(c);
        } else if (kind === 'navNext' || kind === 'navPrev') {
          const isNext = kind === 'navNext';
          if (presets.nav === 'paper') {
            playNoise(c, 0.11, isNext ? 1400 : 2400, isNext ? 2600 : 1200, 0.9, 0, 0.06);
          } else if (presets.nav === 'marimba') {
            playTone(c, 'sine', isNext ? 440 : 660, isNext ? 440 : 660, 0, 0.065, 0.09, false);
            playTone(c, 'sine', isNext ? 660 : 440, isNext ? 660 : 440, 0.048, 0.085, 0.085, false);
          } else if (presets.nav === 'bubble') {
            playTone(c, 'sine', isNext ? 320 : 620, isNext ? 680 : 320, 0, 0.095, 0.09, false);
          } else {
            playTone(c, 'triangle', isNext ? 392 : 523, isNext ? 523 : 392, 0, 0.095, 0.085, false);
          }
        } else if (kind === 'warn') {
          // Attentive two-pulse caution tone (filtered triangle + soft sawtooth blend)
          playTone(c, 'triangle', 740, 720, 0, 0.07, 0.11, true);
          playTone(c, 'sawtooth', 740, 720, 0, 0.07, 0.045, true);
          playTone(c, 'triangle', 554, 520, 0.115, 0.11, 0.12, true);
          playTone(c, 'sawtooth', 554, 520, 0.115, 0.11, 0.05, true);
        } else if (kind === 'success') {
          if (presets.success === 'chime') {
            playTone(c, 'sine', 1046, 1046, 0, 0.22, 0.065, false);
            playTone(c, 'sine', 1318, 1318, 0.06, 0.24, 0.065, false);
            playTone(c, 'sine', 1568, 1568, 0.12, 0.28, 0.06, false);
          } else if (presets.success === 'arcade') {
            playTone(c, 'square', 523, 523, 0, 0.065, 0.045, true);
            playTone(c, 'square', 659, 659, 0.06, 0.065, 0.045, true);
            playTone(c, 'square', 784, 784, 0.12, 0.07, 0.048, true);
            playTone(c, 'triangle', 1046, 1046, 0.18, 0.16, 0.085, true);
          } else if (presets.success === 'bell') {
            playTone(c, 'sine', 523, 523, 0, 0.2, 0.08, true);
            playTone(c, 'sine', 659, 659, 0.07, 0.2, 0.075, true);
            playTone(c, 'sine', 784, 784, 0.14, 0.22, 0.075, true);
            playTone(c, 'sine', 1046, 1046, 0.21, 0.3, 0.08, true);
          } else {
            playTone(c, 'triangle', 523, 523, 0, 0.11, 0.085, false);
            playTone(c, 'triangle', 659, 659, 0.055, 0.12, 0.085, false);
            playTone(c, 'triangle', 784, 784, 0.11, 0.16, 0.09, false);
          }
        } else if (kind === 'mid') {
          playTone(c, 'triangle', 494, 494, 0, 0.07, 0.08, false);
          playTone(c, 'triangle', 587, 587, 0.08, 0.09, 0.08, false);
        } else if (kind === 'idleRemind') {
          if (presets.idle === 'chime') {
            playTone(c, 'sine', 659, 659, 0, 0.2, 0.085, true);
            playTone(c, 'sine', 880, 880, 0.18, 0.28, 0.09, true);
          } else if (presets.idle === 'soft') {
            playTone(c, 'triangle', 440, 440, 0, 0.12, 0.075, true);
            playTone(c, 'triangle', 523, 523, 0.11, 0.12, 0.075, true);
            playTone(c, 'triangle', 659, 659, 0.22, 0.18, 0.08, true);
          } else if (presets.idle === 'radar') {
            playTone(c, 'sine', 880, 880, 0, 0.07, 0.095, true);
            playTone(c, 'sine', 880, 880, 0.13, 0.07, 0.095, true);
            playTone(c, 'sine', 880, 880, 0.26, 0.09, 0.1, true);
          } else {
            // Gentle "di-di" double-beep reminder to resume studying
            playTone(c, 'sine', 880, 880, 0, 0.085, 0.095, true);
            playTone(c, 'triangle', 880, 880, 0, 0.085, 0.03, true);
            playTone(c, 'sine', 880, 880, 0.16, 0.095, 0.10, true);
            playTone(c, 'triangle', 880, 880, 0.16, 0.095, 0.032, true);
          }
        }
      } catch (_e) {}
    }

    function getVolumeIcon() {
      if (!enabled || volume <= 0) return '🔇';
      if (volume <= 0.35) return '🔈';
      if (volume <= 0.7) return '🔉';
      return '🔊';
    }

    function persist() {
      try {
        localStorage.setItem(SOUND_KEY, enabled ? 'on' : 'off');
        localStorage.setItem(VOLUME_KEY, String(Math.round(volume * 100)));
        localStorage.setItem(SOUND_PRESETS_KEY, JSON.stringify(presets));
      } catch (_e) {}
    }

    function syncPresetButtons() {
      if (typeof onPresetSync === 'function') onPresetSync({ ...presets });
    }

    function setPreset(cat, style, preview = true) {
      if (!Object.prototype.hasOwnProperty.call(SOUND_PRESETS, cat)) return;
      if (!SOUND_PRESETS[cat].includes(style)) return;
      presets = { ...presets, [cat]: style };
      persist();
      syncPresetButtons();
      if (preview) {
        const previewKind = cat === 'nav' ? 'navNext' : (cat === 'idle' ? 'idleRemind' : cat);
        play(previewKind);
      }
    }

    function resetPresets(preview = true) {
      presets = normalizeSoundPresets(null);
      persist();
      syncPresetButtons();
      if (preview) play('tap');
    }

    function syncButton() {
      const active = enabled && volume > 0;
      const pct = active ? Math.round(volume * 100) : 0;
      const icon = getVolumeIcon();
      const boostHint = pct > 100 ? '（增益）' : '';
      const baseTitle = active ? `音效音量 ${pct}%${boostHint}（点击调节）` : '已静音（点击调节或恢复）';
      if (soundToggleBtn) {
        soundToggleBtn.textContent = icon;
        soundToggleBtn.setAttribute('aria-pressed', active ? 'true' : 'false');
        soundToggleBtn.setAttribute('title', baseTitle);
      }
      if (soundMuteBtn) {
        soundMuteBtn.textContent = icon;
        soundMuteBtn.setAttribute('aria-pressed', active ? 'false' : 'true');
        soundMuteBtn.setAttribute('title', active ? '一键静音' : '恢复音效');
      }
      if (soundVolumeSlider) {
        soundVolumeSlider.value = String(pct);
        soundVolumeSlider.setAttribute('aria-valuetext', active ? `${pct}%${boostHint}` : '已静音');
      }
      if (soundVolumeValue) {
        soundVolumeValue.textContent = `${pct}%`;
        soundVolumeValue.classList.toggle('is-boost', pct > 100);
      }
      if (typeof onSoundButtonSync === 'function') onSoundButtonSync(baseTitle);
    }

    function setVolume(v01) {
      const num = parseFloat(v01);
      const next = Number.isFinite(num) ? Math.min(MAX_VOLUME, Math.max(0, num)) : 1;
      volume = next;
      if (next > 0) {
        lastNonZeroVolume = next;
        enabled = true;
      } else {
        enabled = false;
      }
      persist();
      syncButton();
    }

    function toggle() {
      if (!enabled || volume <= 0) {
        enabled = true;
        volume = lastNonZeroVolume > 0 ? lastNonZeroVolume : 1;
        persist();
        syncButton();
        play('tap');
      } else {
        enabled = false;
        persist();
        syncButton();
      }
    }

    syncButton();
    syncPresetButtons();
    return {
      play,
      toggle,
      setVolume,
      setPreset,
      resetPresets,
      getPresets: () => ({ ...presets }),
      getVolume: () => (enabled ? volume : 0),
      getRawVolumePct: () => Math.round(volume * 100),
      isSoundOn: () => enabled,
      isEnabled: () => enabled && volume > 0,
    };
  })();

  function syncSfxPresetButtons(activePresets) {
    const cur = activePresets && typeof activePresets === 'object' ? activePresets : SwipeAudio.getPresets();
    sfxPresetBtns.forEach(btn => {
      const cat = btn.dataset.sfxCat;
      const style = btn.dataset.sfxStyle;
      const active = Boolean(cat && cur[cat] === style);
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }
  onPresetSync = syncSfxPresetButtons;
  syncSfxPresetButtons(SwipeAudio.getPresets());

  let lastSfxEvent = null;
  function playSfx(kind, ev) {
    if (ev) lastSfxEvent = ev;
    SwipeAudio.play(kind);
  }

  let settingsPopoverOpen = false;
  function setSettingsPopoverOpen(open) {
    if (!settingsPopover || !settingsToggleBtn) return;
    if (open && typeof closeTimerPopover === 'function') closeTimerPopover();
    settingsPopover.hidden = !open;
    settingsPopoverOpen = Boolean(open);
    settingsToggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  function closeSettingsPopover() {
    setSettingsPopoverOpen(false);
  }
  if (settingsToggleBtn && settingsPopover) {
    settingsToggleBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      setSettingsPopoverOpen(settingsPopover.hidden);
    });
  }
  if (settingsCloseBtn) {
    settingsCloseBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      closeSettingsPopover();
    });
  }
  if (topbarAboutBtn) {
    topbarAboutBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      playSfx('tap');
      closeSettingsPopover();
      if (typeof closeTimerPopover === 'function') closeTimerPopover();
      if (typeof window.openSwipeAbout === 'function') {
        window.openSwipeAbout(topbarAboutBtn);
      }
    });
  }
  window.getSwipeCurrentCardContext = function() {
    const card = cards[currentIdx];
    if (!card) return null;
    const cardId = card.dataset ? (card.dataset.cardId || '') : '';
    const info = (cardId && CTX && CTX[cardId]) ? CTX[cardId] : null;
    return {
      index: currentIdx + 1,
      total,
      cardId,
      kind: (info && info.kindLabel) || (card.dataset && card.dataset.cardKind) || '',
      title: (info && info.title) || '',
      unitTitle: (info && info.unitTitle) || '',
    };
  };
  if (settingsControl && settingsPopover) {
    document.addEventListener('click', ev => {
      if (!settingsPopover.hidden && !settingsControl.contains(ev.target)) {
        closeSettingsPopover();
      }
    });
  }

  // Wire theme segmented options inside unified settings popover
  themeOptionBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      const next = btn.dataset.themeOption === 'dark' ? 'dark' : 'light';
      if (typeof applySwipeTheme === 'function') applySwipeTheme(next);
    });
  });

  // Wire 5-palette swatch grid using window.SWIPE_PALETTES / window.applySwipePalette
  function initSettingsPalettes() {
    if (!settingsPaletteGrid || !Array.isArray(window.SWIPE_PALETTES)) return;
    const existing = settingsPaletteGrid.querySelectorAll('[data-palette-option]');
    if (existing.length === 0) {
      settingsPaletteGrid.innerHTML = window.SWIPE_PALETTES.map(p => (
        `<button type="button" class="settings-palette-btn" data-palette-option="${p.id}" aria-pressed="false">`
        + `<span class="palette-swatch" data-swatch-id="${p.id}" aria-hidden="true"></span>`
        + `<span class="palette-label">${p.label}</span>`
        + `<span class="palette-check" aria-hidden="true">✓</span>`
        + `</button>`
      )).join('');
    }
    const active = typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest';
    settingsPaletteGrid.querySelectorAll('[data-palette-option]').forEach(btn => {
      const isAct = btn.dataset.paletteOption === active;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
      btn.addEventListener('click', ev => {
        ev.stopPropagation();
        if (typeof window.applySwipePalette === 'function') {
          window.applySwipePalette(btn.dataset.paletteOption);
        }
      });
    });
  }
  initSettingsPalettes();

  // Wire default formula input mode options inside unified settings popover
  function syncMathModeOptionButtons(mode) {
    const active = mode === 'latex' ? 'latex' : 'typst';
    mathModeOptionBtns.forEach(btn => {
      const on = btn.dataset.mathModeOption === active;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function applyGlobalMathMode(mode, persist = true) {
    const next = mode === 'latex' ? 'latex' : 'typst';
    if (persist && typeof setPreferredMathMode === 'function') setPreferredMathMode(next);
    syncMathModeOptionButtons(next);
    exCards.forEach(card => {
      const id = card.dataset.exId;
      if (!state.modes[id] && typeof card._applyAnswerMode === 'function') {
        card._applyAnswerMode(next);
      }
    });
  }
  mathModeOptionBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      applyGlobalMathMode(btn.dataset.mathModeOption, true);
    });
  });
  syncMathModeOptionButtons(typeof getPreferredMathMode === 'function' ? getPreferredMathMode() : 'typst');

  // Wire default cloze display preference across all cards + persistence
  function applyClozeDefault(mode, persist = true) {
    const next = normalizeClozeDefault(mode);
    clozeDefaultPref = next;
    if (persist) {
      try { localStorage.setItem(CLOZE_DEFAULT_KEY, next); } catch (_e) {}
    }
    const revealed = next === 'revealed';
    document.querySelectorAll('.cloze-chip').forEach(ch => {
      ch.dataset.revealed = revealed ? 'true' : 'false';
    });
    document.querySelectorAll('.card-cloze-toggle').forEach(btn => {
      btn.dataset.revealedAll = revealed ? 'true' : 'false';
      btn.textContent = revealed ? '重新遮罩挖空' : '揭晓全部挖空';
    });
    clozeDefaultBtns.forEach(btn => {
      const on = btn.dataset.clozeDefaultOption === next;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  clozeDefaultBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      applyClozeDefault(btn.dataset.clozeDefaultOption, true);
    });
  });
  applyClozeDefault(clozeDefaultPref, false);

  let soundPopoverPinned = false;
  let soundHoverTimer = null;
  function setSoundPopoverOpen(open, pinned = false) {
    if (!soundPopover || !soundToggleBtn) return;
    if (soundHoverTimer) { clearTimeout(soundHoverTimer); soundHoverTimer = null; }
    if (open && typeof closeTimerPopover === 'function') closeTimerPopover();
    soundPopover.hidden = !open;
    soundPopoverPinned = open ? Boolean(pinned) : false;
    soundToggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  function closeSoundPopover() {
    setSoundPopoverOpen(false, false);
  }
  if (soundControl && soundPopover) {
    soundControl.addEventListener('pointerenter', ev => {
      if (ev.pointerType !== 'mouse') return;
      if (soundHoverTimer) { clearTimeout(soundHoverTimer); soundHoverTimer = null; }
      if (soundPopover.hidden) setSoundPopoverOpen(true, false);
    });
    soundControl.addEventListener('pointerleave', ev => {
      if (ev.pointerType !== 'mouse' || soundPopoverPinned) return;
      if (soundControl.contains(document.activeElement)) return;
      soundHoverTimer = setTimeout(() => {
        if (!soundPopoverPinned && !soundControl.contains(document.activeElement)) {
          closeSoundPopover();
        }
      }, 180);
    });
    document.addEventListener('click', ev => {
      if (!soundPopover.hidden && !soundControl.contains(ev.target)) {
        closeSoundPopover();
      }
    });
  }
  if (soundToggleBtn) {
    soundToggleBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      if (!soundPopover) {
        SwipeAudio.toggle();
        return;
      }
      if (soundPopover.hidden) {
        setSoundPopoverOpen(true, true);
      } else if (soundPopoverPinned) {
        closeSoundPopover();
      } else {
        SwipeAudio.toggle();
      }
    });
  }
  if (soundMuteBtn) {
    soundMuteBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      SwipeAudio.toggle();
    });
  }
  if (soundVolumeSlider) {
    soundVolumeSlider.addEventListener('input', ev => {
      ev.stopPropagation();
      SwipeAudio.setVolume(Number(soundVolumeSlider.value) / 100);
    });
    soundVolumeSlider.addEventListener('change', ev => {
      ev.stopPropagation();
      if (SwipeAudio.isEnabled()) SwipeAudio.play('tap');
    });
  }
  if (soundStyleDetails) {
    soundStyleDetails.addEventListener('toggle', () => {
      if (soundStyleDetails.open) soundPopoverPinned = true;
    });
  }
  sfxPresetBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      soundPopoverPinned = true;
      SwipeAudio.setPreset(btn.dataset.sfxCat, btn.dataset.sfxStyle, true);
    });
  });
  if (soundStyleResetBtn) {
    soundStyleResetBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      SwipeAudio.resetPresets(true);
    });
  }

  // Global persistent timer (countdown & stopwatch), synced with localStorage and optional card hooks
  const TIMER_DEFAULT_MIN = 15;
  const TIMER_MAX_MIN = 600;
  let timerTickId = null;
  let timerChimeId = null;
  let lastFormattedTime = '';

  function isTimerBusy() {
    return Boolean(typeof timerState === 'object' && timerState && timerState.status !== 'idle');
  }
  function syncTimerVisibilityUi() {
    const busy = isTimerBusy();
    const shouldShow = showTimerPref || busy;
    if (timerControl) {
      timerControl.hidden = !shouldShow;
      if (!shouldShow && typeof closeTimerPopover === 'function') closeTimerPopover();
    }
    if (settingsShowTimerBtn) {
      settingsShowTimerBtn.setAttribute('aria-checked', showTimerPref ? 'true' : 'false');
      settingsShowTimerBtn.classList.toggle('active', showTimerPref);
    }
    if (settingsTimerHint) {
      if (!showTimerPref && busy) {
        settingsTimerHint.textContent = '计时中，暂保持显示（重置后隐藏）';
        settingsTimerHint.hidden = false;
      } else {
        settingsTimerHint.textContent = '';
        settingsTimerHint.hidden = true;
      }
    }
  }
  if (settingsShowTimerBtn) {
    settingsShowTimerBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      showTimerPref = !showTimerPref;
      try { localStorage.setItem(SHOW_TIMER_KEY, showTimerPref ? 'true' : 'false'); } catch (_e) {}
      syncTimerVisibilityUi();
    });
  }

  function closeTimerPopover() {
    if (!timerPopover || !timerToggleBtn) return;
    timerPopover.hidden = true;
    timerToggleBtn.setAttribute('aria-expanded', 'false');
  }
  function setTimerPopoverOpen(open) {
    if (!timerPopover || !timerToggleBtn) return;
    if (open) {
      closeSoundPopover();
      if (typeof closeSettingsPopover === 'function') closeSettingsPopover();
    }
    timerPopover.hidden = !open;
    timerToggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open && timerState.collapsed && timerState.status !== 'idle') {
      timerState.collapsed = false;
      persistTimer();
      renderTimerUi(true);
    }
  }

  function formatTimerMs(ms, mode) {
    const safeMs = Math.max(0, Number.isFinite(ms) ? ms : 0);
    const totalSec = mode === 'countdown' ? Math.ceil(safeMs / 1000) : Math.floor(safeMs / 1000);
    if (totalSec > 3600) {
      const h = Math.floor(totalSec / 3600);
      const m = Math.floor((totalSec % 3600) / 60);
      const s = totalSec % 60;
      return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }
    const m = Math.floor(totalSec / 60);
    const s = totalSec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function defaultTimerState() {
    const dur = TIMER_DEFAULT_MIN * 60 * 1000;
    return {
      mode: 'countdown',
      status: 'idle',
      durationMs: dur,
      remainingMs: dur,
      elapsedMs: 0,
      startedAt: null,
      endAt: null,
      collapsed: false,
      label: '',
      alertDismissed: true,
    };
  }

  const timerState = (() => {
    const base = defaultTimerState();
    const saved = state.timer && typeof state.timer === 'object' ? state.timer : null;
    if (!saved) return base;
    const mode = saved.mode === 'stopwatch' ? 'stopwatch' : 'countdown';
    const dur = Number.isFinite(saved.durationMs) && saved.durationMs > 0
      ? Math.min(TIMER_MAX_MIN * 60 * 1000, saved.durationMs)
      : base.durationMs;
    const status = ['idle', 'running', 'paused', 'finished'].includes(saved.status) ? saved.status : 'idle';
    const out = {
      mode,
      status,
      durationMs: dur,
      remainingMs: Number.isFinite(saved.remainingMs) ? Math.max(0, saved.remainingMs) : dur,
      elapsedMs: Number.isFinite(saved.elapsedMs) ? Math.max(0, saved.elapsedMs) : 0,
      startedAt: Number.isFinite(saved.startedAt) ? saved.startedAt : null,
      endAt: Number.isFinite(saved.endAt) ? saved.endAt : null,
      collapsed: Boolean(saved.collapsed),
      label: typeof saved.label === 'string' ? saved.label : '',
      alertDismissed: Boolean(saved.alertDismissed),
    };
    const now = Date.now();
    if (out.status === 'running' && out.mode === 'countdown') {
      if (!out.endAt) {
        out.status = 'idle';
        out.remainingMs = out.durationMs;
      } else if (out.endAt <= now) {
        // Expired while page was closed: land cleanly on finished without blasting audio on reload
        out.status = 'finished';
        out.remainingMs = 0;
        out.endAt = null;
        out.collapsed = false;
      }
    } else if (out.status === 'running' && out.mode === 'stopwatch' && !out.startedAt) {
      out.status = 'idle';
      out.elapsedMs = 0;
    }
    return out;
  })();

  function getTimerDisplayMs(now = Date.now()) {
    if (timerState.mode === 'countdown') {
      if (timerState.status === 'running' && timerState.endAt) {
        return Math.max(0, timerState.endAt - now);
      }
      if (timerState.status === 'finished') return 0;
      return Math.max(0, timerState.remainingMs);
    }
    if (timerState.status === 'running' && timerState.startedAt) {
      return Math.max(0, timerState.elapsedMs + (now - timerState.startedAt));
    }
    return Math.max(0, timerState.elapsedMs);
  }

  function getTimerSnapshot() {
    const ms = getTimerDisplayMs();
    return {
      mode: timerState.mode,
      status: timerState.status,
      durationMs: timerState.durationMs,
      displayMs: ms,
      formatted: formatTimerMs(ms, timerState.mode),
      collapsed: timerState.collapsed,
      label: timerState.label,
    };
  }

  function persistTimer() {
    state.timer = Object.assign({}, timerState);
    saveState(state);
  }

  function clearTimerTick() {
    if (timerTickId !== null) {
      clearInterval(timerTickId);
      timerTickId = null;
    }
  }

  function cancelTimerChime() {
    if (timerChimeId !== null) {
      clearTimeout(timerChimeId);
      timerChimeId = null;
    }
  }

  function playCompletionChime() {
    cancelTimerChime();
    SwipeAudio.play('mid');
    timerChimeId = setTimeout(() => {
      timerChimeId = null;
      SwipeAudio.play('success');
    }, 380);
  }

  function ensureTimerTick() {
    if (timerState.status === 'running') {
      if (timerTickId === null) {
        timerTickId = setInterval(() => syncTimerTick(), 250);
      }
    } else {
      clearTimerTick();
    }
  }

  function emitTimerEvent(name) {
    try {
      window.dispatchEvent(new CustomEvent(name, { detail: getTimerSnapshot() }));
    } catch (_e) {}
  }

  function renderTimerUi(force = false) {
    const now = Date.now();
    const displayMs = getTimerDisplayMs(now);
    const formatted = formatTimerMs(displayMs, timerState.mode);
    const isActive = timerState.status !== 'idle';
    const isRunning = timerState.status === 'running';
    const isPaused = timerState.status === 'paused';
    const isFinished = timerState.status === 'finished';
    const showReadout = isActive && !timerState.collapsed;

    if (force || formatted !== lastFormattedTime) {
      lastFormattedTime = formatted;
      if (timerReadout) timerReadout.textContent = formatted;
      if (timerDisplayMain) timerDisplayMain.textContent = formatted;
      if (zenTimerText) zenTimerText.textContent = formatted;
      document.querySelectorAll('[data-timer-display]').forEach(el => {
        el.textContent = formatted;
      });
    }

    if (timerToggleBtn) {
      timerToggleBtn.classList.toggle('is-active-readout', showReadout);
      timerToggleBtn.classList.toggle('is-running', isRunning);
      timerToggleBtn.classList.toggle('is-paused', isPaused);
      timerToggleBtn.classList.toggle('is-finished', isFinished);
      const stateText = isFinished ? '时间到' : isRunning ? '计时中' : isPaused ? '已暂停' : '未开始';
      const titleSuffix = timerState.label ? ` · ${timerState.label}` : '';
      timerToggleBtn.setAttribute('title', isActive ? `计时器 ${formatted}（${stateText}${titleSuffix}）` : '计时器（点击展开）');
      timerToggleBtn.setAttribute('aria-label', isActive ? `计时器 ${formatted}，${stateText}` : '打开计时器');
    }
    if (timerReadout) timerReadout.hidden = !showReadout;
    if (timerDot) {
      timerDot.hidden = !(isActive && timerState.collapsed);
      timerDot.classList.toggle('is-paused', isPaused);
      timerDot.classList.toggle('is-finished', isFinished);
    }
    if (timerInlineToggle) {
      timerInlineToggle.hidden = !(showReadout && (isRunning || isPaused));
      timerInlineToggle.textContent = isRunning ? '⏸' : '▶';
      timerInlineToggle.setAttribute('title', isRunning ? '暂停计时' : '继续计时');
      timerInlineToggle.setAttribute('aria-label', isRunning ? '暂停计时' : '继续计时');
    }
    if (timerInlineHide) {
      timerInlineHide.hidden = !showReadout;
    }
    if (zenTimerChip) {
      zenTimerChip.hidden = !isActive;
      zenTimerChip.classList.toggle('is-running', isRunning);
      zenTimerChip.classList.toggle('is-paused', isPaused);
      zenTimerChip.classList.toggle('is-finished', isFinished);
    }

    if (timerModeCountdown && timerModeStopwatch) {
      const cd = timerState.mode === 'countdown';
      timerModeCountdown.classList.toggle('active', cd);
      timerModeCountdown.setAttribute('aria-selected', cd ? 'true' : 'false');
      timerModeStopwatch.classList.toggle('active', !cd);
      timerModeStopwatch.setAttribute('aria-selected', !cd ? 'true' : 'false');
    }
    if (timerCountdownCfg) timerCountdownCfg.hidden = timerState.mode !== 'countdown';
    if (timerDisplayBox) {
      timerDisplayBox.classList.toggle('is-running', isRunning);
      timerDisplayBox.classList.toggle('is-paused', isPaused);
      timerDisplayBox.classList.toggle('is-finished', isFinished);
    }
    if (timerDisplayStatus) {
      const baseLabel = isFinished ? '时间到' : isRunning ? '计时中' : isPaused ? '已暂停' : (timerState.mode === 'countdown' ? '倒计时待开始' : '正计时待开始');
      timerDisplayStatus.textContent = timerState.label ? `${baseLabel} · ${timerState.label}` : baseLabel;
    }
    const activeMin = timerState.durationMs / 60000;
    timerPresetBtns.forEach(btn => {
      const preset = parseFloat(btn.dataset.timerPreset);
      btn.classList.toggle('active', timerState.mode === 'countdown' && Math.abs(preset - activeMin) < 1e-6);
    });
    if (timerStartPauseBtn) {
      timerStartPauseBtn.textContent = isRunning ? '暂停' : isPaused ? '继续' : isFinished ? '重新开始' : '开始';
    }
    if (timerResetBtn) {
      timerResetBtn.disabled = !isActive;
    }
    if (timerHideBtn) {
      timerHideBtn.hidden = !isActive;
      timerHideBtn.textContent = timerState.collapsed ? '显示顶栏读数' : '隐藏顶栏读数';
    }
    if (timerAlertBanner) {
      const showAlert = isFinished && !timerState.alertDismissed;
      timerAlertBanner.hidden = !showAlert;
      if (showAlert && timerAlertText) {
        timerAlertText.textContent = timerState.label ? `⏰ 时间到 · ${timerState.label}` : '⏰ 时间到';
      }
    }
    if (isRunning !== lastTimerRunningForIdle) {
      lastTimerRunningForIdle = isRunning;
      if (typeof onTimerRunningChangeForIdle === 'function') onTimerRunningChangeForIdle();
    }
    syncTimerVisibilityUi();
  }

  function finishCountdown() {
    clearTimerTick();
    timerState.status = 'finished';
    timerState.remainingMs = 0;
    timerState.endAt = null;
    timerState.collapsed = false;
    timerState.alertDismissed = false;
    persistTimer();
    renderTimerUi(true);
    playCompletionChime();
    emitTimerEvent('swipe-timer:complete');
    emitTimerEvent('swipe-timer:change');
  }

  function syncTimerTick() {
    if (timerState.status !== 'running') {
      clearTimerTick();
      return;
    }
    if (timerState.mode === 'countdown' && timerState.endAt && Date.now() >= timerState.endAt) {
      finishCountdown();
      return;
    }
    renderTimerUi(false);
  }

  function setTimerMode(mode) {
    const nextMode = mode === 'stopwatch' ? 'stopwatch' : 'countdown';
    if (timerState.mode === nextMode && timerState.status === 'idle') return;
    cancelTimerChime();
    clearTimerTick();
    timerState.mode = nextMode;
    timerState.status = 'idle';
    timerState.remainingMs = timerState.durationMs;
    timerState.elapsedMs = 0;
    timerState.startedAt = null;
    timerState.endAt = null;
    timerState.collapsed = false;
    timerState.alertDismissed = true;
    persistTimer();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function applyCountdownMinutes(minutes, autoStart = false, label = undefined) {
    const num = parseFloat(minutes);
    if (!Number.isFinite(num) || num <= 0) return false;
    const clamped = Math.min(TIMER_MAX_MIN, num);
    const durMs = Math.round(clamped * 60 * 1000);
    cancelTimerChime();
    clearTimerTick();
    timerState.mode = 'countdown';
    timerState.durationMs = durMs;
    timerState.remainingMs = durMs;
    timerState.elapsedMs = 0;
    timerState.startedAt = null;
    timerState.endAt = autoStart ? Date.now() + durMs : null;
    timerState.status = autoStart ? 'running' : 'idle';
    timerState.collapsed = false;
    timerState.alertDismissed = true;
    if (typeof label === 'string') timerState.label = label.trim().slice(0, 32);
    persistTimer();
    ensureTimerTick();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
    return true;
  }

  function startStopwatch(label = undefined) {
    cancelTimerChime();
    clearTimerTick();
    timerState.mode = 'stopwatch';
    timerState.status = 'running';
    timerState.elapsedMs = 0;
    timerState.startedAt = Date.now();
    timerState.endAt = null;
    timerState.collapsed = false;
    timerState.alertDismissed = true;
    if (typeof label === 'string') timerState.label = label.trim().slice(0, 32);
    persistTimer();
    ensureTimerTick();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function pauseTimer() {
    if (timerState.status !== 'running') return;
    const now = Date.now();
    if (timerState.mode === 'countdown') {
      timerState.remainingMs = timerState.endAt ? Math.max(0, timerState.endAt - now) : timerState.remainingMs;
      timerState.endAt = null;
    } else {
      timerState.elapsedMs = timerState.startedAt ? timerState.elapsedMs + Math.max(0, now - timerState.startedAt) : timerState.elapsedMs;
      timerState.startedAt = null;
    }
    timerState.status = 'paused';
    clearTimerTick();
    persistTimer();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function resumeTimer() {
    cancelTimerChime();
    const now = Date.now();
    if (timerState.status === 'running') return;
    if (timerState.status === 'finished') {
      timerState.remainingMs = timerState.durationMs;
      timerState.elapsedMs = 0;
    }
    if (timerState.mode === 'countdown') {
      if (timerState.remainingMs <= 0) timerState.remainingMs = timerState.durationMs;
      timerState.endAt = now + timerState.remainingMs;
    } else {
      timerState.startedAt = now;
    }
    timerState.status = 'running';
    timerState.collapsed = false;
    timerState.alertDismissed = true;
    persistTimer();
    ensureTimerTick();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function toggleTimer() {
    if (timerState.status === 'running') pauseTimer();
    else resumeTimer();
  }

  function resetTimer() {
    cancelTimerChime();
    clearTimerTick();
    timerState.status = 'idle';
    timerState.remainingMs = timerState.durationMs;
    timerState.elapsedMs = 0;
    timerState.startedAt = null;
    timerState.endAt = null;
    timerState.collapsed = false;
    timerState.label = '';
    timerState.alertDismissed = true;
    persistTimer();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function setTimerCollapsed(collapsed) {
    timerState.collapsed = Boolean(collapsed);
    persistTimer();
    renderTimerUi(true);
    emitTimerEvent('swipe-timer:change');
  }

  function dismissTimerAlert() {
    cancelTimerChime();
    timerState.alertDismissed = true;
    persistTimer();
    renderTimerUi(true);
  }

  if (timerToggleBtn) {
    timerToggleBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      if (!timerPopover) return;
      setTimerPopoverOpen(timerPopover.hidden);
    });
  }
  if (timerInlineToggle) {
    timerInlineToggle.addEventListener('click', ev => {
      ev.stopPropagation();
      toggleTimer();
    });
  }
  if (timerInlineHide) {
    timerInlineHide.addEventListener('click', ev => {
      ev.stopPropagation();
      closeTimerPopover();
      setTimerCollapsed(true);
    });
  }
  if (timerModeCountdown) timerModeCountdown.addEventListener('click', () => setTimerMode('countdown'));
  if (timerModeStopwatch) timerModeStopwatch.addEventListener('click', () => setTimerMode('stopwatch'));
  timerPresetBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const mins = parseFloat(btn.dataset.timerPreset);
      if (timerCustomMin) timerCustomMin.value = '';
      applyCountdownMinutes(mins, false);
    });
  });
  function handleCustomMinutes() {
    if (!timerCustomMin) return;
    const val = parseFloat(timerCustomMin.value);
    if (!Number.isFinite(val) || val <= 0) {
      timerCustomMin.focus();
      return;
    }
    applyCountdownMinutes(val, false);
    timerCustomMin.value = '';
  }
  if (timerCustomApply) timerCustomApply.addEventListener('click', handleCustomMinutes);
  if (timerCustomMin) {
    timerCustomMin.addEventListener('keydown', ev => {
      if (ev.key === 'Enter') {
        ev.preventDefault();
        handleCustomMinutes();
      }
    });
  }
  if (timerStartPauseBtn) timerStartPauseBtn.addEventListener('click', toggleTimer);
  if (timerResetBtn) timerResetBtn.addEventListener('click', resetTimer);
  if (timerHideBtn) {
    timerHideBtn.addEventListener('click', () => {
      const nextCollapsed = !timerState.collapsed;
      setTimerCollapsed(nextCollapsed);
      if (nextCollapsed) closeTimerPopover();
    });
  }
  if (timerCollapseBtn) timerCollapseBtn.addEventListener('click', closeTimerPopover);
  if (timerAlertPlus5) {
    timerAlertPlus5.addEventListener('click', () => {
      applyCountdownMinutes(5, true, timerState.label);
    });
  }
  if (timerAlertReset) timerAlertReset.addEventListener('click', resetTimer);
  if (timerAlertDismiss) timerAlertDismiss.addEventListener('click', dismissTimerAlert);
  if (zenTimerChip) {
    zenTimerChip.addEventListener('click', ev => {
      ev.stopPropagation();
      document.documentElement.classList.remove('landscape-zen');
      userExitedZen = true;
      syncZenUi(true);
      setTimerPopoverOpen(true);
    });
  }
  if (timerControl && timerPopover) {
    document.addEventListener('click', ev => {
      if (!timerPopover.hidden && !timerControl.contains(ev.target) && (!zenTimerChip || !zenTimerChip.contains(ev.target))) {
        closeTimerPopover();
      }
    });
  }
  // Declarative sync hook for card-level / widget timers
  document.addEventListener('click', ev => {
    const startEl = ev.target && ev.target.closest ? ev.target.closest('[data-timer-start]') : null;
    if (startEl) {
      const mins = parseFloat(startEl.dataset.timerStart);
      if (applyCountdownMinutes(mins, true, startEl.dataset.timerLabel || '')) {
        return;
      }
    }
    const modeEl = ev.target && ev.target.closest ? ev.target.closest('[data-timer-mode="stopwatch"]') : null;
    if (modeEl) {
      startStopwatch(modeEl.dataset.timerLabel || '');
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') syncTimerTick();
  });

  window.SwipeTimer = {
    startCountdown: (minutes, label = '') => applyCountdownMinutes(minutes, true, label),
    startStopwatch: (label = '') => startStopwatch(label),
    pause: pauseTimer,
    resume: resumeTimer,
    toggle: toggleTimer,
    reset: resetTimer,
    open: () => setTimerPopoverOpen(true),
    close: closeTimerPopover,
    setCollapsed: setTimerCollapsed,
    getState: getTimerSnapshot,
  };
  ensureTimerTick();
  renderTimerUi(true);

  // Optional idle focus reminder (custom duration in min/sec + optional continuous ringing; auto-pauses on exercise, unanswered quick_check, running SwipeTimer, review card, or hidden tab)
  const IdleFocusReminder = (() => {
    const idleDefaults = (typeof PAGE_DEFAULTS !== 'undefined' && PAGE_DEFAULTS && typeof PAGE_DEFAULTS === 'object') ? PAGE_DEFAULTS : {};
    let idleSeconds = 0;
    if (typeof idleDefaults.idle_remind_sec === 'number' && Number.isFinite(idleDefaults.idle_remind_sec)) {
      idleSeconds = normalizeIdleSeconds(idleDefaults.idle_remind_sec);
    } else if (typeof idleDefaults.idle_remind_min === 'number' && Number.isFinite(idleDefaults.idle_remind_min)) {
      idleSeconds = normalizeIdleSeconds(idleDefaults.idle_remind_min * 60);
    }
    let lastActiveSeconds = idleSeconds > 0 ? idleSeconds : IDLE_DEFAULT_ACTIVE_SEC;
    let continuousRing = Boolean(idleDefaults.idle_remind_continuous);
    try {
      const savedSec = localStorage.getItem(IDLE_REMIND_SEC_KEY);
      if (savedSec !== null && savedSec !== '') {
        idleSeconds = normalizeIdleSeconds(savedSec);
      } else {
        const savedMin = localStorage.getItem(IDLE_REMIND_KEY);
        if (savedMin !== null && savedMin !== '') idleSeconds = normalizeIdleSeconds(Number(savedMin) * 60);
      }
      const savedLast = localStorage.getItem(IDLE_REMIND_LAST_SEC_KEY);
      if (savedLast !== null && savedLast !== '') {
        const parsedLast = normalizeIdleSeconds(savedLast);
        if (parsedLast > 0) lastActiveSeconds = parsedLast;
      } else if (idleSeconds > 0) {
        lastActiveSeconds = idleSeconds;
      }
      const savedCont = localStorage.getItem(IDLE_REMIND_CONTINUOUS_KEY);
      if (savedCont === 'true' || savedCont === '1') continuousRing = true;
      else if (savedCont === 'false' || savedCont === '0') continuousRing = false;
    } catch (_e) {}
    let durationUnit = (lastActiveSeconds > 0 && lastActiveSeconds < 60) || (lastActiveSeconds > 0 && lastActiveSeconds % 60 !== 0) ? 'sec' : 'min';
    let timerId = null;
    let ringTimerId = null;
    let isRinging = false;
    let beepCount = 0;
    let lastPassiveResetAt = 0;
    const statusBtn = (typeof settingsToggleBtn !== 'undefined' && settingsToggleBtn) ? settingsToggleBtn : soundToggleBtn;
    let baseSoundTitle = (soundToggleBtn && soundToggleBtn.getAttribute('title')) || '音效音量调节';
    const baseSettingsTitle = (statusBtn && statusBtn.getAttribute('title')) || '偏好设置';

    function getCurrentContext() {
      const card = cards[currentIdx];
      const cardId = card && card.dataset ? card.dataset.cardId : '';
      const cardKind = card && card.dataset ? card.dataset.cardKind : '';
      return {
        idleSeconds,
        idleMinutes: idleSeconds / 60,
        hidden: Boolean(document.hidden),
        timerRunning: Boolean(timerState && timerState.status === 'running'),
        isOverview: Boolean(isOverview),
        cardKind,
        quizAnswered: Boolean(cardId && (cardId in state.quizAnswers)),
      };
    }

    function isPaused() {
      return shouldPauseIdleReminder(getCurrentContext());
    }

    function clearTimer() {
      if (timerId !== null) {
        clearTimeout(timerId);
        timerId = null;
      }
    }

    function stopRinging() {
      if (ringTimerId !== null) {
        clearTimeout(ringTimerId);
        ringTimerId = null;
      }
      isRinging = false;
      if (idleReminderToast && idleReminderToast.classList) {
        idleReminderToast.classList.remove('is-ringing');
      }
      if (idleResumeBtn) {
        idleResumeBtn.textContent = '继续学习';
      }
    }

    function hideToast() {
      stopRinging();
      if (idleReminderToast) idleReminderToast.hidden = true;
    }

    function showToast(ringing = false) {
      if (!idleReminderToast) return;
      const label = formatIdleDuration(idleSeconds);
      if (idleReminderMsg) {
        const muteNote = SwipeAudio.isEnabled() ? '' : '（当前已静音）';
        idleReminderMsg.textContent = ringing
          ? `🔔 已超过 ${label} 未操作，持续提醒中…${muteNote}`
          : `⏱ 已超过 ${label} 未操作，继续学习吧${muteNote}`;
      }
      if (idleResumeBtn) {
        idleResumeBtn.textContent = ringing ? '继续学习 / 停止响铃' : '继续学习';
      }
      if (idleReminderToast.classList) {
        idleReminderToast.classList.toggle('is-ringing', Boolean(ringing));
      }
      idleReminderToast.hidden = false;
    }

    function syncUnitControls() {
      const displaySec = idleSeconds > 0 ? idleSeconds : (lastActiveSeconds > 0 ? lastActiveSeconds : IDLE_DEFAULT_ACTIVE_SEC);
      if (idleUnitBtns && idleUnitBtns.length) {
        idleUnitBtns.forEach(btn => {
          const active = btn.dataset.idleUnit === durationUnit;
          btn.classList.toggle('active', active);
          btn.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
      }
      if (idleDurationSlider) {
        if (durationUnit === 'sec') {
          idleDurationSlider.min = String(IDLE_MIN_SEC);
          idleDurationSlider.max = '300';
          idleDurationSlider.step = '5';
          idleDurationSlider.value = String(Math.min(300, Math.max(IDLE_MIN_SEC, displaySec)));
        } else {
          idleDurationSlider.min = '1';
          idleDurationSlider.max = '60';
          idleDurationSlider.step = '1';
          idleDurationSlider.value = String(Math.min(60, Math.max(1, Math.round(displaySec / 60))));
        }
      }
      if (idleDurationInput) {
        if (durationUnit === 'sec') {
          idleDurationInput.min = String(IDLE_MIN_SEC);
          idleDurationInput.max = String(IDLE_MAX_SEC);
          idleDurationInput.step = '1';
          idleDurationInput.value = String(displaySec);
        } else {
          idleDurationInput.min = '1';
          idleDurationInput.max = '60';
          idleDurationInput.step = '1';
          idleDurationInput.value = String(Math.min(60, Math.max(1, Math.round(displaySec / 60))));
        }
      }
      if (idleDurationValue) {
        idleDurationValue.textContent = formatIdleDuration(displaySec);
      }
    }

    function syncUi(nextBaseTitle) {
      if (typeof nextBaseTitle === 'string' && nextBaseTitle) baseSoundTitle = nextBaseTitle;
      const on = idleSeconds > 0;
      if (idleEnableSwitch) {
        idleEnableSwitch.setAttribute('aria-checked', on ? 'true' : 'false');
        if (idleEnableSwitch.classList) idleEnableSwitch.classList.toggle('active', on);
      }
      if (idleCustomControls && idleCustomControls.classList) {
        idleCustomControls.classList.toggle('is-disabled', !on);
      }
      if (idleContinuousSwitch) {
        idleContinuousSwitch.setAttribute('aria-checked', continuousRing ? 'true' : 'false');
        if (idleContinuousSwitch.classList) idleContinuousSwitch.classList.toggle('active', continuousRing);
      }
      syncUnitControls();
      if (statusBtn) {
        const prefix = statusBtn === soundToggleBtn ? baseSoundTitle : baseSettingsTitle;
        const modeNote = continuousRing ? ' · 持续响铃' : '';
        statusBtn.setAttribute('title', on ? `${prefix} · 走神提醒 ${formatIdleDuration(idleSeconds)}${modeNote}` : prefix);
      }
    }

    function persistDuration() {
      try {
        localStorage.setItem(IDLE_REMIND_SEC_KEY, String(idleSeconds));
        localStorage.setItem(IDLE_REMIND_KEY, idleSeconds % 60 === 0 ? String(idleSeconds / 60) : String(Math.round((idleSeconds / 60) * 10000) / 10000));
        localStorage.setItem(IDLE_REMIND_LAST_SEC_KEY, String(lastActiveSeconds));
      } catch (_e) {}
    }

    function scheduleTimer() {
      clearTimer();
      if (isPaused()) return;
      timerId = setTimeout(triggerReminder, idleSeconds * 1000);
    }

    function ringLoopTick() {
      ringTimerId = null;
      if (!isRinging || isPaused()) {
        stopRinging();
        return;
      }
      SwipeAudio.play('idleRemind');
      ringTimerId = setTimeout(ringLoopTick, IDLE_CONTINUOUS_INTERVAL_MS);
    }

    function triggerReminder() {
      timerId = null;
      if (isPaused()) return;
      beepCount += 1;
      SwipeAudio.play('idleRemind');
      if (continuousRing) {
        isRinging = true;
        showToast(true);
        if (ringTimerId !== null) clearTimeout(ringTimerId);
        ringTimerId = setTimeout(ringLoopTick, IDLE_CONTINUOUS_INTERVAL_MS);
        return;
      }
      showToast(false);
      if (beepCount < MAX_IDLE_BEEPS) {
        timerId = setTimeout(triggerReminder, idleSeconds * 1000);
      }
    }

    function syncCardContext() {
      if (isPaused()) {
        clearTimer();
        hideToast();
        beepCount = 0;
        return;
      }
      if (!isRinging && timerId === null && beepCount < MAX_IDLE_BEEPS) {
        scheduleTimer();
      }
    }

    function recordActivity(isDirectGesture = false) {
      if (idleSeconds <= 0) return;
      if (!isDirectGesture) {
        if (isRinging || (idleReminderToast && !idleReminderToast.hidden)) return;
        const now = Date.now();
        if (now - lastPassiveResetAt < 500) return;
        lastPassiveResetAt = now;
      }
      beepCount = 0;
      if (isDirectGesture) hideToast();
      scheduleTimer();
    }

    function dismiss() {
      beepCount = 0;
      hideToast();
      scheduleTimer();
    }

    function setSeconds(nextRaw, announce = false) {
      idleSeconds = normalizeIdleSeconds(nextRaw);
      if (idleSeconds > 0) lastActiveSeconds = idleSeconds;
      persistDuration();
      beepCount = 0;
      hideToast();
      syncUi();
      scheduleTimer();
      if (announce) {
        if (idleSeconds > 0) SwipeAudio.play('idleRemind');
        else SwipeAudio.play('tap');
      }
    }

    function setMinutes(nextRaw, announce = false) {
      const mins = Number(nextRaw);
      setSeconds((!Number.isFinite(mins) || mins <= 0) ? 0 : mins * 60, announce);
    }

    function setEnabled(enabled, announce = false) {
      if (enabled) setSeconds(lastActiveSeconds > 0 ? lastActiveSeconds : IDLE_DEFAULT_ACTIVE_SEC, announce);
      else setSeconds(0, announce);
    }

    function setContinuous(nextVal, announce = false) {
      continuousRing = Boolean(nextVal);
      try {
        localStorage.setItem(IDLE_REMIND_CONTINUOUS_KEY, continuousRing ? 'true' : 'false');
      } catch (_e) {}
      if (!continuousRing && isRinging) {
        stopRinging();
        if (idleReminderToast && !idleReminderToast.hidden) showToast(false);
      }
      syncUi();
      if (announce) SwipeAudio.play('tap');
    }

    function setUnit(nextUnit) {
      durationUnit = nextUnit === 'sec' ? 'sec' : 'min';
      syncUnitControls();
    }

    function applyUnitValue(rawVal, announce = false) {
      const num = Number(rawVal);
      if (!Number.isFinite(num) || num <= 0) return;
      const secs = durationUnit === 'sec' ? num : (num * 60);
      setSeconds(secs, announce);
    }

    onSoundButtonSync = syncUi;
    onTimerRunningChangeForIdle = syncCardContext;
    onIdleContextChange = syncCardContext;
    onIdleUserAction = () => recordActivity(true);
    lastTimerRunningForIdle = Boolean(timerState && timerState.status === 'running');
    syncUi();
    syncCardContext();

    document.addEventListener('pointerdown', ev => {
      if (idleReminderToast && idleReminderToast.contains(ev.target)) return;
      recordActivity(true);
    }, true);
    document.addEventListener('touchstart', ev => {
      if (idleReminderToast && idleReminderToast.contains(ev.target)) return;
      recordActivity(true);
    }, { capture: true, passive: true });
    document.addEventListener('keydown', ev => {
      if (ev.key !== 'Escape') {
        if (idleReminderToast && !idleReminderToast.hidden) {
          if (idleReminderToast.contains(ev.target)) return;
          if (ev.key === 'Tab' || ev.key === 'Shift') return;
        }
        recordActivity(true);
      }
    }, true);
    document.addEventListener('wheel', () => recordActivity(false), { capture: true, passive: true });
    document.addEventListener('input', () => recordActivity(false), true);
    document.addEventListener('scroll', () => recordActivity(false), { capture: true, passive: true });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        clearTimer();
        stopRinging();
      } else {
        syncCardContext();
      }
    });

    return {
      setSeconds,
      setMinutes,
      setEnabled,
      setContinuous,
      setUnit,
      applyUnitValue,
      dismiss,
      syncUi,
      syncCardContext,
      stopRinging,
      getSeconds: () => idleSeconds,
      getMinutes: () => (idleSeconds % 60 === 0 ? idleSeconds / 60 : Math.round((idleSeconds / 60) * 10000) / 10000),
      isContinuous: () => continuousRing,
      isRinging: () => isRinging,
      getUnit: () => durationUnit,
    };
  })();

  if (idleEnableSwitch) {
    idleEnableSwitch.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      IdleFocusReminder.setEnabled(IdleFocusReminder.getSeconds() <= 0, true);
    });
  }
  idleUnitBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      SwipeAudio.play('tap');
      IdleFocusReminder.setUnit(btn.dataset.idleUnit);
    });
  });
  if (idleDurationSlider) {
    idleDurationSlider.addEventListener('input', ev => {
      ev.stopPropagation();
      IdleFocusReminder.applyUnitValue(idleDurationSlider.value, false);
    });
    idleDurationSlider.addEventListener('change', ev => {
      ev.stopPropagation();
      if (IdleFocusReminder.getSeconds() > 0) SwipeAudio.play('idleRemind');
    });
  }
  if (idleDurationInput) {
    const commitIdleInput = ev => {
      ev.stopPropagation();
      const raw = idleDurationInput.value;
      if (raw === '' || raw === null) return;
      IdleFocusReminder.applyUnitValue(raw, false);
    };
    idleDurationInput.addEventListener('input', commitIdleInput);
    idleDurationInput.addEventListener('change', ev => {
      commitIdleInput(ev);
      if (IdleFocusReminder.getSeconds() > 0) SwipeAudio.play('idleRemind');
    });
  }
  if (idleContinuousSwitch) {
    idleContinuousSwitch.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      IdleFocusReminder.setContinuous(!IdleFocusReminder.isContinuous(), true);
    });
  }
  if (idleResumeBtn) {
    idleResumeBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      SwipeAudio.play('tap');
      IdleFocusReminder.dismiss();
    });
  }
  if (idleDisableBtn) {
    idleDisableBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      IdleFocusReminder.setMinutes(0, true);
    });
  }

  const WARN_SFX_SELECTOR = '.dock-btn-stuck, .card-stuck-inline, .bubble-stuck-btn, .step-stuck-btn, .qc-stuck-btn, .rescue-chip, #rescue-show-tier2-btn, [data-sfx="warn"]';
  document.addEventListener('click', ev => {
    if (ev === lastSfxEvent) return;
    const target = ev.target && ev.target.closest ? ev.target.closest('button, summary, .cloze-chip, [role="button"]') : null;
    if (!target || target === soundToggleBtn || target === soundMuteBtn || target === settingsToggleBtn || target.disabled) return;
    const explicit = target.dataset ? target.dataset.sfx : '';
    if (explicit) {
      playSfx(explicit, ev);
    } else if (target.matches(WARN_SFX_SELECTOR)) {
      playSfx('warn', ev);
    } else {
      playSfx('tap', ev);
    }
  });

  document.addEventListener('input', ev => {
    const t = ev.target;
    if (t && t.tagName === 'INPUT' && t.type === 'range') SwipeAudio.play('tick');
  });

  function pad2(n) { return String(n).padStart(2, '0'); }

  function renderMathSafe(el) {
    if (!el) return;
    if (typeof window.renderSwipeMath === 'function') {
      window.renderSwipeMath(el);
      return;
    }
    if (typeof renderMathInElement !== 'function') return;
    renderMathInElement(el, {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false },
      ],
      throwOnError: false,
    });
  }

  function flashReveal(el) {
    if (!el) return;
    el.classList.remove('is-just-revealed');
    void el.offsetWidth;
    el.classList.add('is-just-revealed');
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

  function isEvalWrong(val) {
    return val === '提示后无思路' || val === '做错' || val === '卡壳/做错';
  }

  function countEvalStates(cardsList, evalsMap) {
    const counts = { ok: 0, hint: 0, stuck: 0, wrong: 0, pending: 0 };
    cardsList.forEach(c => {
      const v = evalsMap[c.dataset.exId] || '';
      if (v === '独立做对') counts.ok += 1;
      else if (v === '看提示做对') counts.hint += 1;
      else if (v === '提示后无思路') counts.stuck += 1;
      else if (v === '做错') counts.wrong += 1;
      else counts.pending += 1;
    });
    return counts;
  }

  function isCardWrong(cardId) {
    const c = CTX[cardId];
    if (c && c.kind === 'quick_check' && cardId in state.quizAnswers) {
      return state.quizAnswers[cardId] !== c.quizAnswer;
    }
    const cardEl = document.getElementById(cardId);
    if (cardEl) {
      const ex = cardEl.querySelector('.exercise-card');
      if (ex && isEvalWrong(state.evals[ex.dataset.exId])) return true;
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
    if (zenPrevBtn) zenPrevBtn.disabled = currentIdx === 0;
    if (zenNextBtn) zenNextBtn.disabled = currentIdx >= total - 1;
    if (focusPrevBtn) focusPrevBtn.disabled = currentIdx === 0;
    if (focusNextBtn) focusNextBtn.disabled = currentIdx >= total - 1;
    if (nextBtn) {
      if (currentIdx === 0 && total > 1) nextBtn.textContent = '开始刷卡 →';
      else if (currentIdx >= total - 1) nextBtn.textContent = '复制今日反馈';
      else nextBtn.textContent = '下一张 →';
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
    const evalCounts = countEvalStates(exCards, state.evals);

    const vEl = document.getElementById('stat-visited');
    const qEl = document.getElementById('stat-qc');
    const eEl = document.getElementById('stat-ex');
    const sEl = document.getElementById('stat-stuck');
    if (vEl) vEl.textContent = `${visitedCount}/${total}`;
    if (qEl) qEl.textContent = qcCards.length ? `${qcRight.length}/${qcCards.length}` : '—';
    if (eEl) eEl.textContent = `${exDone}/${exCards.length}`;
    if (sEl) sEl.textContent = String(stuckIds.length);

    const cOkEl = document.getElementById('eval-count-ok');
    const cHintEl = document.getElementById('eval-count-hint');
    const cStuckEl = document.getElementById('eval-count-stuck');
    const cWrongEl = document.getElementById('eval-count-wrong');
    if (cOkEl) cOkEl.textContent = String(evalCounts.ok);
    if (cHintEl) cHintEl.textContent = String(evalCounts.hint);
    if (cStuckEl) cStuckEl.textContent = String(evalCounts.stuck);
    if (cWrongEl) cWrongEl.textContent = String(evalCounts.wrong);

    exCards.forEach(card => {
      const exId = card.dataset.exId;
      const val = state.evals[exId] || '';
      const badge = card.querySelector(`[data-eval-badge="${exId}"]`);
      if (badge) {
        if (val) {
          badge.dataset.state = val;
          badge.textContent = val;
          badge.hidden = false;
        } else {
          delete badge.dataset.state;
          badge.textContent = '';
          badge.hidden = true;
        }
      }
    });

    const box = document.getElementById('review-stuck-box');
    const list = document.getElementById('review-stuck-list');
    if (box && list) {
      box.hidden = stuckIds.length === 0;
      list.innerHTML = '';
      stuckIds.forEach(id => {
        const info = CTX[id];
        if (!info) return;
        const meta = state.stuck[id] || {};
        const locTag = meta.stepNum ? `（第 ${meta.stepNum} 步）` : (meta.bubbleIdx ? `（第 ${meta.bubbleIdx} 句）` : '');
        const row = document.createElement('div');
        row.className = 'review-stuck-item';
        const span = document.createElement('span');
        span.textContent = `${info.unitTitle} · ${info.title}${locTag}`;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sc-mini-btn';
        btn.textContent = '回看';
        btn.addEventListener('click', ev => {
          ev.stopPropagation();
          const targetIdx = cards.findIndex(c => c.dataset.cardId === id);
          if (targetIdx >= 0) goToCard(targetIdx, true, ev);
        });
        row.appendChild(span);
        row.appendChild(btn);
        list.appendChild(row);
      });
    }
  }

  function goToCard(idx, animate = true, ev = null, silent = false) {
    if (!total) return;
    const prevIdx = currentIdx;
    const nextIdx = Math.min(Math.max(idx, 0), total - 1);
    currentIdx = nextIdx;
    state.currentIdx = currentIdx;
    state.visited[cards[currentIdx].dataset.cardId] = true;
    saveState(state);
    refreshIndicators();
    if (!silent && nextIdx !== prevIdx) {
      const targetKind = cards[nextIdx] ? cards[nextIdx].dataset.cardKind : '';
      if (targetKind === 'pitfall') playSfx('warn', ev);
      else playSfx(nextIdx > prevIdx ? 'navNext' : 'navPrev', ev);
    }
    if (nextIdx !== prevIdx && document.activeElement && cards[nextIdx] && !cards[nextIdx].contains(document.activeElement)) {
      const activeCard = document.activeElement.closest ? document.activeElement.closest('.swipe-card') : null;
      if (activeCard && activeCard !== cards[nextIdx]) {
        try { document.activeElement.blur(); } catch (_e) {}
      }
    }
    if (isOverview) cards[currentIdx].scrollIntoView({ behavior: 'smooth', block: 'start' });
    else centerCard(currentIdx, animate);
    if (nextIdx !== prevIdx && typeof onIdleUserAction === 'function') onIdleUserAction();
    if (typeof onIdleContextChange === 'function') onIdleContextChange();
  }

  const dialogueControllers = new Map();

  function setOverviewMode(enabled) {
    isOverview = Boolean(enabled);
    state.viewMode = isOverview ? 'overview' : 'deck';
    saveState(state);
    document.body.classList.toggle('overview-mode', isOverview);
    if (overviewBtn) {
      overviewBtn.classList.toggle('active', isOverview);
      overviewBtn.textContent = isOverview ? '返回滑卡流' : '展开全部';
    }
    dialogueControllers.forEach(ctrl => { if (ctrl.syncView) ctrl.syncView(); });
    if (!isOverview) requestAnimationFrame(() => centerCard(currentIdx, false));
    if (typeof IdleFocusReminder !== 'undefined' && IdleFocusReminder.syncCardContext) {
      IdleFocusReminder.syncCardContext();
    }
  }

  // Click peeking strip to switch card (ignore clicks right after drag or bubbled from active card inner buttons)
  let justDragged = false;
  cards.forEach((card, idx) => {
    card.addEventListener('click', ev => {
      if (isOverview || justDragged) return;
      if (ev.target !== card) return;
      if (idx !== currentIdx) goToCard(idx, true, ev);
    });
  });

  segs.forEach(seg => seg.addEventListener('click', ev => goToCard(parseInt(seg.dataset.segIdx, 10), true, ev)));
  tocItems.forEach(item => {
    item.addEventListener('click', ev => {
      const idx = parseInt(item.dataset.tocIdx, 10);
      closeAllDrawers();
      goToCard(idx, true, ev);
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

  if (prevBtn) prevBtn.addEventListener('click', ev => goToCard(currentIdx - 1, true, ev));
  if (nextBtn) {
    nextBtn.addEventListener('click', ev => {
      if (currentIdx >= total - 1) {
        playSfx('success', ev);
        copyFullFeedback(nextBtn);
      } else {
        goToCard(currentIdx + 1, true, ev);
      }
    });
  }
  const introStartBtn = document.getElementById('intro-start-btn');
  if (introStartBtn) {
    introStartBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      goToCard(1, true, ev);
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
  document.querySelectorAll('[data-close-drawer]').forEach(btn => btn.addEventListener('click', closeAllDrawers));
  document.getElementById('open-toc-btn').addEventListener('click', () => {
    closeAllDrawers();
    backdrop.hidden = false;
    deckDrawer.hidden = false;
    refreshIndicators();
  });

  // Two-tier Rescue Drawer (supports per-card, per-step, and per-chat-bubble)
  function buildRescuePrompt() {
    const info = CTX[activeRescue.cardId];
    if (!info) return '';
    const lines = [
      `我在复习《${info.lessonTitle}》时这一处没太懂，请像真人老师一样口语化、一步一步帮我讲明白：`,
      '',
      `- 所属单元：${info.unitTitle}`,
      `- 卡片类型：${info.kindLabel}`,
      `- 卡片标题：${info.title}`,
    ];
    if (activeRescue.stepNum && Array.isArray(info.steps)) {
      const stepObj = info.steps.find(s => s.num === activeRescue.stepNum);
      if (stepObj) {
        lines.push('', '【例题题干】', info.rawText);
        lines.push('', `【我卡住的具体步骤：第 ${stepObj.num} 步】`, stepObj.board || stepObj.action);
        if (stepObj.talk) lines.push(`老师当时的讲解：${stepObj.talk}`);
        else if (stepObj.reason) lines.push(`原解析给出的理由：${stepObj.reason}`);
      }
    } else if (activeRescue.bubbleIdx && Array.isArray(info.bubbles)) {
      const bObj = info.bubbles.find(b => b.num === activeRescue.bubbleIdx);
      if (info.rawText) lines.push('', '【左边黑板内容】', info.rawText);
      if (bObj) lines.push('', `【我卡住的那句讲解（第 ${bObj.num} 句）】`, bObj.text);
    } else if (info.rawText) {
      lines.push('', '【当前卡片黑板原文】', info.rawText);
    }
    if (info.prevTitle && info.prevSummary) {
      lines.push('', `【上一张卡摘要（供衔接参考）】${info.prevTitle}：${info.prevSummary}`);
    }
    if (activeRescue.chips.length) {
      lines.push('', '【希望你重点帮我】');
      activeRescue.chips.forEach(c => lines.push(`- ${c}`));
    }
    const note = (rescueCustomNote.value || '').trim();
    if (note) lines.push('', `【我的补充困惑】${note}`);
    lines.push('', '请先用一句大白话点破“为什么要这样想”，再分小步解释，最后出一道超小的判断问题帮我确认是不是真懂了。');
    return lines.join('\n');
  }

  function renderRescueInline(raw) {
    const src = String(raw ?? '');
    const slots = [];
    let prefix = '\u0000SR';
    while (src.includes(prefix)) prefix += 'X';
    const stash = html => {
      const idx = slots.length;
      slots.push(html);
      return `${prefix}${idx}\u0000`;
    };
    let text = src.replace(/(`[^`\n]+?`|\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)/g, tok => {
      if (tok.startsWith('`') && tok.endsWith('`')) {
        return stash(`<code>${escapeHtml(tok.slice(1, -1))}</code>`);
      }
      return stash(`<span class="math-tex">${escapeHtml(tok)}</span>`);
    });
    text = escapeHtml(text).replace(/\*\*([^\s*](?:(?:\*(?!\*)|[^*\n])*?[^\s*])??)\*\*/g, '<strong>$1</strong>');
    const slotRe = new RegExp(prefix.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(\\d+)\\u0000', 'g');
    return text.replace(slotRe, (_m, i) => slots[Number(i)]);
  }

  function openRescueDrawer(cardId, stepNum = null, bubbleIdx = null) {
    const info = CTX[cardId];
    if (!info) return;
    const saved = state.stuck[cardId] || {};
    activeRescue = {
      cardId,
      stepNum: stepNum || (bubbleIdx ? null : (saved.stepNum || null)),
      bubbleIdx: bubbleIdx || (stepNum ? null : (saved.bubbleIdx || null)),
      chips: Array.isArray(saved.chips) ? [...saved.chips] : ['换个更通俗的大白话和生活类比再讲一遍'],
    };
    rescueCustomNote.value = saved.note || '';

    if (activeRescue.stepNum) {
      rescueHeading.textContent = `🤔 例题第 ${activeRescue.stepNum} 步没听懂`;
      rescueStepBanner.hidden = false;
      rescueStepBanner.innerHTML = `<span class="rescue-step-badge">已精准锁定：第 ${activeRescue.stepNum} 步</span>`;
    } else if (activeRescue.bubbleIdx) {
      rescueHeading.textContent = `🤔 这句讲解没听懂`;
      rescueStepBanner.hidden = false;
      rescueStepBanner.innerHTML = `<span class="rescue-step-badge">已精准锁定：老师第 ${activeRescue.bubbleIdx} 句</span>`;
    } else {
      rescueHeading.textContent = `🤔 「${info.title}」没听懂`;
      rescueStepBanner.hidden = true;
      rescueStepBanner.innerHTML = '';
    }

    let plainText = info.plain || '';
    let analogyText = info.analogy || '';
    if (activeRescue.stepNum && Array.isArray(info.steps)) {
      const sObj = info.steps.find(s => s.num === activeRescue.stepNum);
      if (sObj && sObj.plain) plainText = sObj.plain;
    } else if (activeRescue.bubbleIdx && Array.isArray(info.bubbles)) {
      const bObj = info.bubbles.find(b => b.num === activeRescue.bubbleIdx);
      if (bObj && bObj.plain) plainText = bObj.plain;
    }

    const hasTier1 = Boolean(plainText || analogyText);
    if (hasTier1) {
      rescueTier1.hidden = false;
      rescueTier2.hidden = true;
      let htmlParts = '';
      if (plainText) htmlParts += `<p>${renderRescueInline(plainText).replace(/\n/g, '<br>')}</p>`;
      if (analogyText) htmlParts += `<div class="analogy-line"><strong>直觉类比：</strong>${renderRescueInline(analogyText)}</div>`;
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

  document.getElementById('rescue-got-it-btn').addEventListener('click', ev => {
    playSfx('success', ev);
    closeAllDrawers();
  });
  document.getElementById('rescue-show-tier2-btn').addEventListener('click', ev => {
    playSfx('warn', ev);
    rescueTier2.hidden = false;
    rescuePromptPreview.value = buildRescuePrompt();
    rescueTier2.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });
  document.querySelectorAll('#rescue-chips .rescue-chip').forEach(ch => {
    ch.addEventListener('click', ev => {
      playSfx('warn', ev);
      const val = ch.dataset.chip;
      const idx = activeRescue.chips.indexOf(val);
      if (idx >= 0) activeRescue.chips.splice(idx, 1);
      else activeRescue.chips.push(val);
      ch.classList.toggle('active', idx < 0);
      rescuePromptPreview.value = buildRescuePrompt();
    });
  });
  rescueCustomNote.addEventListener('input', () => { rescuePromptPreview.value = buildRescuePrompt(); });
  rescueCopyBtn.addEventListener('click', ev => {
    if (!activeRescue.cardId) return;
    playSfx('success', ev);
    const text = buildRescuePrompt();
    rescuePromptPreview.value = text;
    state.stuck[activeRescue.cardId] = {
      stepNum: activeRescue.stepNum,
      bubbleIdx: activeRescue.bubbleIdx,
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
      if (curCard) openRescueDrawer(curCard.dataset.cardId, null, null);
    });
  }
  document.querySelectorAll('.card-stuck-inline').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      openRescueDrawer(btn.dataset.cardId, null, null);
    });
  });
  document.querySelectorAll('.step-stuck-btn').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      openRescueDrawer(btn.dataset.cardId, parseInt(btn.dataset.stepNum, 10), null);
    });
  });
  document.querySelectorAll('.bubble-stuck-btn').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      openRescueDrawer(btn.dataset.cardId, null, parseInt(btn.dataset.bubbleIdx, 10));
    });
  });
  document.querySelectorAll('.qc-stuck-btn').forEach(btn => {
    btn.addEventListener('click', () => openRescueDrawer(btn.dataset.cardId, null, null));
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

  // Unified progressive dialogue & synced whiteboard controllers
  cards.forEach(card => {
    const cardId = card.dataset.cardId;
    const chatPane = card.querySelector('.chat-pane[data-progressive="true"]');
    if (!chatPane) return;
    const beats = [...chatPane.querySelectorAll('.chat-msg[data-beat-idx]')];
    if (beats.length <= 1) return;
    const boardBlocks = [...card.querySelectorAll('.board-block[data-board-step]')];
    const waitHint = card.querySelector('.board-pane .board-wait-hint');
    const nextBeatBtn = chatPane.querySelector('.chat-next-btn');
    const doneHintBtn = chatPane.querySelector('.chat-done-hint');
    const expandBtn = chatPane.querySelector('.chat-expand-all-btn');
    const initial = Math.max(1, parseInt(chatPane.dataset.initialShown || '1', 10) || 1);
    let shown = Math.min(initial, beats.length);

    function syncDialogue(justRevealed = false) {
      const unlockedSteps = new Set();
      beats.forEach((b, i) => {
        const visible = isOverview || i < shown;
        b.hidden = !visible;
        if (visible && b.dataset.syncStep) unlockedSteps.add(b.dataset.syncStep);
      });

      const newestStep = justRevealed && beats[shown - 1] ? beats[shown - 1].dataset.syncStep : null;
      let anyBoardVisible = false;
      boardBlocks.forEach(blk => {
        const vis = isOverview || unlockedSteps.has(blk.dataset.boardStep);
        blk.hidden = !vis;
        if (vis) anyBoardVisible = true;
        if (justRevealed && newestStep && blk.dataset.boardStep === newestStep) {
          flashReveal(blk);
          blk.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      });
      if (waitHint) waitHint.hidden = anyBoardVisible;
      if (justRevealed && beats[shown - 1]) {
        flashReveal(beats[shown - 1]);
        beats[shown - 1].scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }

      const hasMore = shown < beats.length;
      if (nextBeatBtn) {
        nextBeatBtn.hidden = !hasMore;
        if (hasMore) {
          const currentBeat = beats[shown - 1];
          const customCta = currentBeat && currentBeat.dataset.cta ? currentBeat.dataset.cta : '';
          nextBeatBtn.textContent = customCta
            ? `${customCta} (${shown}/${beats.length})`
            : `继续听讲 (${shown}/${beats.length}) ↓`;
        }
      }
      if (doneHintBtn) doneHintBtn.hidden = hasMore;
      if (expandBtn) expandBtn.textContent = hasMore ? '展开本页全部' : '收起重新听';
    }

    syncDialogue(false);
    if (nextBeatBtn) {
      nextBeatBtn.addEventListener('click', ev => {
        if (shown < beats.length) {
          shown += 1;
          const newly = beats[shown - 1];
          playSfx(newly && newly.classList.contains('is-warn') ? 'warn' : 'step', ev);
          syncDialogue(true);
        }
      });
    }
    if (doneHintBtn) {
      doneHintBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        if (currentIdx < total - 1) goToCard(currentIdx + 1, true, ev);
      });
    }
    if (expandBtn) {
      expandBtn.addEventListener('click', () => {
        shown = shown < beats.length ? beats.length : initial;
        syncDialogue(false);
      });
    }
    dialogueControllers.set(cardId, {
      hasMore: () => shown < beats.length,
      syncView: () => syncDialogue(false),
      advance: () => {
        if (shown < beats.length) {
          shown += 1;
          const newly = beats[shown - 1];
          playSfx(newly && newly.classList.contains('is-warn') ? 'warn' : 'step');
          syncDialogue(true);
          return true;
        }
        return false;
      },
    });
  });

  // Worked examples: synced Left Chat step bubbles + Right Blackboard derivation
  cards.forEach(card => {
    const box = card.querySelector('.example-box');
    if (!box) return;
    const chatRows = [...box.querySelectorAll('.step-row')];
    const boardRows = [...card.querySelectorAll('.board-step-item')];
    if (!chatRows.length) return;
    const hint = card.querySelector('.steps-hint');
    const afterNotes = card.querySelector('.ex-after-steps');
    const nextB = box.querySelector('.step-next-btn');
    const doneB = box.querySelector('.step-done-hint');
    const allB = box.querySelector('.step-all-btn');
    let shown = 0;

    function renderSteps(justRevealed = false) {
      chatRows.forEach((r, idx) => { r.hidden = !isOverview && idx >= shown; });
      boardRows.forEach((r, idx) => { r.hidden = !isOverview && idx >= shown; });
      if (hint) hint.hidden = isOverview || shown > 0;
      if (afterNotes) afterNotes.hidden = !isOverview && shown < chatRows.length;

      if (justRevealed && shown > 0) {
        const cEl = chatRows[shown - 1];
        const bEl = boardRows[shown - 1];
        if (cEl) { flashReveal(cEl); cEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
        if (bEl) { flashReveal(bEl); bEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
      }

      const hasMore = shown < chatRows.length;
      if (nextB) {
        nextB.hidden = !hasMore;
        if (shown === 0) nextB.textContent = `听老师讲第 1 步 (0/${chatRows.length}) →`;
        else if (hasMore) nextB.textContent = `继续第 ${shown + 1} 步 (${shown}/${chatRows.length}) →`;
      }
      if (doneB) doneB.hidden = hasMore;
      if (allB) allB.textContent = hasMore ? '展开全部步骤' : '收起重新看';
    }

    renderSteps(false);
    if (nextB) {
      nextB.addEventListener('click', ev => {
        if (shown < chatRows.length) {
          shown += 1;
          playSfx('step', ev);
          renderSteps(true);
        }
      });
    }
    if (doneB) {
      doneB.addEventListener('click', ev => {
        ev.stopPropagation();
        if (currentIdx < total - 1) goToCard(currentIdx + 1, true, ev);
      });
    }
    if (allB) {
      allB.addEventListener('click', () => {
        shown = shown < chatRows.length ? chatRows.length : 0;
        renderSteps(false);
      });
    }
    dialogueControllers.set(card.dataset.cardId, {
      hasMore: () => shown < chatRows.length,
      syncView: () => renderSteps(false),
      advance: () => {
        if (shown < chatRows.length) {
          shown += 1;
          playSfx('step');
          renderSteps(true);
          return true;
        }
        return false;
      },
    });
  });

  // 3-second Quick Check wiring
  function applyQuickCheck(box, selectedIdx, ev = null, silent = false) {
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
    const ok = selectedIdx === ansIdx;
    if (!silent) playSfx(ok ? 'success' : 'warn', ev);
    if (fb) {
      fb.hidden = false;
      fb.classList.toggle('is-correct', ok);
      fb.classList.toggle('is-wrong', !ok);
      if (verdict) verdict.textContent = ok ? '✓ 秒答正确！' : `✗ 差一点，正确答案是 ${String.fromCharCode(65 + ansIdx)}`;
      if (stuckShortcut) stuckShortcut.hidden = ok;
      if (!silent) fb.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    state.quizAnswers[qcId] = selectedIdx;
    saveState(state);
    refreshIndicators();
    if (typeof onIdleContextChange === 'function') onIdleContextChange();
  }
  document.querySelectorAll('.quick-check-box').forEach(box => {
    const qcId = box.dataset.qcId;
    if (qcId in state.quizAnswers) applyQuickCheck(box, state.quizAnswers[qcId], null, true);
    box.querySelectorAll('.qc-option').forEach(opt => {
      opt.addEventListener('click', ev => applyQuickCheck(box, parseInt(opt.dataset.optIdx, 10), ev, false));
    });
    const qcNextBtn = box.querySelector('.qc-next-btn');
    if (qcNextBtn) {
      qcNextBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        if (currentIdx < total - 1) goToCard(currentIdx + 1, true, ev);
      });
    }
  });

  // Exercise cards wiring (Typst / LaTeX + Image + Self-eval workflow)
  exCards.forEach(card => {
    const id = card.dataset.exId;
    const savedEval = state.evals[id] || '';
    card.querySelectorAll('.eval-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.eval === savedEval);
      btn.addEventListener('click', ev => {
        const next = state.evals[id] === btn.dataset.eval ? '' : btn.dataset.eval;
        if (next === '独立做对') playSfx('success', ev);
        else if (next === '看提示做对') playSfx('mid', ev);
        else if (next === '提示后无思路' || next === '做错') playSfx('warn', ev);
        else playSfx('tap', ev);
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
          syncMathModeOptionButtons(nextMode);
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

  // Feedback export
  function copyFullFeedback(triggerBtn) {
    const preferredMath = getPreferredMathMode();
    const draftedModes = [];
    const allNonImageModes = [];
    exCards.forEach(card => {
      const id = card.dataset.exId;
      const mode = normalizeAnswerMode(state.modes[id], preferredMath);
      if (mode !== 'image') {
        allNonImageModes.push(mode);
        const draft = (state.drafts[id] || '').replace(/\r\n/g, '\n').trim();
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
      const draft = (state.drafts[id] || '').replace(/\r\n/g, '\n').trim();
      const syntaxTag = hasMixedModes ? `（${mode === 'latex' ? 'LaTeX' : 'Typst'}）` : '';
      if (mode === 'image') {
        lines.push(`- ${id}：${ev} | 作答：答案在图片上（详见另附图片）`);
      } else if (!draft) {
        lines.push(`- ${id}：${ev}`);
      } else if (draft.includes('\n')) {
        lines.push(`- ${id}：${ev}${syntaxTag}`);
        draft.split('\n').forEach(ln => lines.push(`  ${ln}`));
      } else {
        lines.push(`- ${id}：${ev} | 作答${syntaxTag}：${draft}`);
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
        const stepPart = meta.stepNum ? ` · 第 ${meta.stepNum} 步` : (meta.bubbleIdx ? ` · 第 ${meta.bubbleIdx} 句` : '');
        const notePart = meta.note ? ` | 备注：${meta.note}` : '';
        lines.push(`- ${info.unitTitle}｜${info.title}${stepPart}${notePart}`);
      });
    }

    if (typeof window.buildSwipePreferenceDiff === 'function') {
      const audioState = {
        enabled: typeof SwipeAudio.isSoundOn === 'function' ? SwipeAudio.isSoundOn() : SwipeAudio.isEnabled(),
        volumePct: typeof SwipeAudio.getRawVolumePct === 'function' ? SwipeAudio.getRawVolumePct() : Math.round(SwipeAudio.getVolume() * 100),
        presets: SwipeAudio.getPresets(),
      };
      const curPrefs = {
        theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
        palette: typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest',
        sound: audioState.enabled,
        sound_volume: audioState.volumePct,
        idle_remind_sec: IdleFocusReminder.getSeconds(),
        idle_remind_min: IdleFocusReminder.getMinutes(),
        idle_remind_continuous: IdleFocusReminder.isContinuous(),
        sound_presets: audioState.presets,
        math_input_mode: preferredMath,
        show_timer: showTimerPref,
        cloze_default: clozeDefaultPref,
      };
      const diff = window.buildSwipePreferenceDiff(curPrefs);
      if (diff && Array.isArray(diff.sectionLines) && diff.sectionLines.length) {
        lines.push('', ...diff.sectionLines);
      }
    }

    copyText(lines.join('\n'), triggerBtn);
  }
  document.querySelectorAll('.day-copy-trigger').forEach(btn => {
    btn.addEventListener('click', ev => {
      playSfx('success', ev);
      copyFullFeedback(btn);
    });
  });

  // Touch & pointer horizontal swipe with drag-follow & modality-aware guards
  const TOUCH_DRAG_IGNORE_SELECTOR = 'textarea, input, select, option, [contenteditable="true"], [data-no-swipe]';
  const MOUSE_DRAG_IGNORE_SELECTOR = 'textarea, input, select, option, button, summary, label, a, .cloze-chip, .custom-widget, svg, .table-wrap, .math-block, .chat-bubble, .board-block, [contenteditable="true"], [data-no-swipe]';
  let touchState = null;
  let pointerState = null;
  let dragging = false;
  let dragDx = 0;

  function getCurrentBaseX() {
    const card = cards[currentIdx];
    if (card && viewport && viewport.clientWidth > 0 && card.offsetWidth > 0) {
      return Math.round((viewport.clientWidth - card.offsetWidth) / 2 - card.offsetLeft);
    }
    return parseFloat(track.dataset.baseX || '0') || 0;
  }

  function canScrollHorizontally(target, dx) {
    let el = target && target.nodeType === 1 ? target : (target && target.parentElement ? target.parentElement : null);
    while (el && el !== viewport) {
      if (el.scrollWidth > el.clientWidth + 2) {
        const style = window.getComputedStyle ? window.getComputedStyle(el) : null;
        const ox = style ? style.overflowX : '';
        if (ox === 'auto' || ox === 'scroll') {
          if (dx > 0 && el.scrollLeft > 1) return true;
          if (dx < 0 && el.scrollLeft + el.clientWidth < el.scrollWidth - 1) return true;
        }
      }
      el = el.parentElement;
    }
    return false;
  }

  function commitSwipe(dx, startedAt) {
    const elapsed = Math.max(1, Date.now() - (startedAt || Date.now()));
    const velocity = Math.abs(dx) / elapsed;
    const threshold = Math.min(56, Math.max(36, (viewport ? viewport.clientWidth : 360) * 0.16));
    const shouldSwitch = Math.abs(dx) > threshold || (Math.abs(dx) > 22 && velocity > 0.35);
    if (shouldSwitch) {
      if (dx < 0 && currentIdx < total - 1) goToCard(currentIdx + 1);
      else if (dx > 0 && currentIdx > 0) goToCard(currentIdx - 1);
      else centerCard(currentIdx, true);
    } else {
      centerCard(currentIdx, true);
    }
  }

  function markJustDragged() {
    justDragged = true;
    setTimeout(() => { justDragged = false; }, 250);
  }

  // Dedicated Touch Events for mobile portrait & landscape reliability
  viewport.addEventListener('touchstart', ev => {
    if (isOverview || !ev.touches || ev.touches.length !== 1) {
      touchState = null;
      return;
    }
    const target = ev.target;
    if (target && target.closest && target.closest(TOUCH_DRAG_IGNORE_SELECTOR)) {
      touchState = null;
      return;
    }
    const t = ev.touches[0];
    touchState = {
      id: t.identifier,
      x: t.clientX,
      y: t.clientY,
      baseX: getCurrentBaseX(),
      startedAt: Date.now(),
      target,
      locked: null,
    };
    dragging = false;
    dragDx = 0;
  }, { passive: true });

  viewport.addEventListener('touchmove', ev => {
    if (!touchState || isOverview || !ev.touches) return;
    let t = null;
    for (let i = 0; i < ev.touches.length; i += 1) {
      if (ev.touches[i].identifier === touchState.id) { t = ev.touches[i]; break; }
    }
    if (!t) return;
    const dx = t.clientX - touchState.x;
    const dy = t.clientY - touchState.y;
    if (touchState.locked === 'y') return;
    if (touchState.locked === null) {
      if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
      if (Math.abs(dx) > Math.abs(dy) * 1.15 && !canScrollHorizontally(touchState.target, dx)) {
        touchState.locked = 'x';
        dragging = true;
        track.classList.add('is-dragging');
      } else if (Math.abs(dy) >= 10 || canScrollHorizontally(touchState.target, dx)) {
        touchState.locked = 'y';
        return;
      } else {
        return;
      }
    }
    if (ev.cancelable) ev.preventDefault();
    dragDx = dx;
    track.style.transform = `translate3d(${touchState.baseX + dx}px, 0, 0)`;
  }, { passive: false });

  function finishTouch(ev) {
    if (!touchState) return;
    const st = touchState;
    let ended = true;
    if (ev && ev.type === 'touchend' && ev.touches) {
      for (let i = 0; i < ev.touches.length; i += 1) {
        if (ev.touches[i].identifier === st.id) { ended = false; break; }
      }
    }
    if (!ended) return;
    const wasDragging = dragging && st.locked === 'x';
    const dx = dragDx;
    touchState = null;
    dragging = false;
    dragDx = 0;
    track.classList.remove('is-dragging');
    if (wasDragging) {
      markJustDragged();
      commitSwipe(dx, st.startedAt);
    }
  }
  viewport.addEventListener('touchend', finishTouch, { passive: true });
  viewport.addEventListener('touchcancel', finishTouch, { passive: true });

  // Pointer Events for mouse / pen (touch is handled above)
  viewport.addEventListener('pointerdown', ev => {
    if (isOverview || ev.pointerType === 'touch') return;
    if (ev.pointerType === 'mouse' && ev.button !== 0) return;
    const ignoreSel = ev.pointerType === 'pen' ? TOUCH_DRAG_IGNORE_SELECTOR : MOUSE_DRAG_IGNORE_SELECTOR;
    if (ev.target && ev.target.closest && ev.target.closest(ignoreSel)) return;
    pointerState = {
      id: ev.pointerId,
      x: ev.clientX,
      y: ev.clientY,
      baseX: getCurrentBaseX(),
      startedAt: Date.now(),
      target: ev.target,
      locked: null,
    };
    dragging = false;
    dragDx = 0;
  });

  window.addEventListener('pointermove', ev => {
    if (!pointerState || ev.pointerId !== pointerState.id || isOverview) return;
    const dx = ev.clientX - pointerState.x;
    const dy = ev.clientY - pointerState.y;
    if (pointerState.locked === 'y') return;
    if (pointerState.locked === null) {
      if (Math.abs(dx) < 10) return;
      if (Math.abs(dx) <= Math.abs(dy) * 1.35 || canScrollHorizontally(pointerState.target, dx)) {
        pointerState = null;
        return;
      }
      pointerState.locked = 'x';
      dragging = true;
      track.classList.add('is-dragging');
    }
    dragDx = dx;
    track.style.transform = `translate3d(${pointerState.baseX + dx}px, 0, 0)`;
  });

  function finishPointer(ev) {
    if (!pointerState || (ev && ev.pointerId !== pointerState.id)) return;
    const st = pointerState;
    const wasDragging = dragging && st.locked === 'x';
    const dx = dragDx;
    pointerState = null;
    dragging = false;
    dragDx = 0;
    track.classList.remove('is-dragging');
    if (wasDragging) {
      markJustDragged();
      commitSwipe(dx, st.startedAt);
    }
  }
  window.addEventListener('pointerup', finishPointer);
  window.addEventListener('pointercancel', finishPointer);

  // Guard against accidental clicks firing right after a swipe gesture
  viewport.addEventListener('click', ev => {
    if (justDragged) {
      ev.preventDefault();
      ev.stopPropagation();
    }
  }, true);

  // Keyboard shortcuts
  document.addEventListener('keydown', ev => {
    const tag = document.activeElement ? document.activeElement.tagName : '';
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (document.activeElement && document.activeElement.isContentEditable);

    if (ev.key === 'Escape') {
      if (typeof window !== 'undefined' && typeof window.isSwipeAboutOpen === 'function' && window.isSwipeAboutOpen()) {
        ev.preventDefault();
        playSfx('tap');
        if (typeof window.closeSwipeAbout === 'function') window.closeSwipeAbout();
        return;
      }
      if (idleReminderToast && !idleReminderToast.hidden) {
        ev.preventDefault();
        playSfx('tap');
        IdleFocusReminder.dismiss();
        return;
      }
      if (timerPopover && !timerPopover.hidden) {
        ev.preventDefault();
        closeTimerPopover();
        return;
      }
      if (settingsPopover && !settingsPopover.hidden) {
        ev.preventDefault();
        closeSettingsPopover();
        return;
      }
      if (soundPopover && !soundPopover.hidden) {
        ev.preventDefault();
        closeSoundPopover();
        return;
      }
      if (!deckDrawer.hidden || !rescueDrawer.hidden) {
        ev.preventDefault();
        playSfx('tap');
        closeAllDrawers();
        return;
      }
      if (typeof isFallbackFullscreen !== 'undefined' && isFallbackFullscreen) {
        ev.preventDefault();
        playSfx('tap');
        exitFullscreen();
      }
      return;
    }
    if (
      isTyping
      || !deckDrawer.hidden
      || !rescueDrawer.hidden
      || (typeof window !== 'undefined' && typeof window.isSwipeAboutOpen === 'function' && window.isSwipeAboutOpen())
      || (timerPopover && (!timerPopover.hidden || timerPopover.contains(document.activeElement)))
      || (settingsPopover && (!settingsPopover.hidden || settingsPopover.contains(document.activeElement)))
      || (soundPopover && !soundPopover.hidden && (soundPopoverPinned || (soundControl && soundControl.contains(document.activeElement))))
    ) return;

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
      const hiddenCloze = [...card.querySelectorAll('.cloze-chip[data-revealed="false"]')].find(el => el.offsetParent !== null);
      if (hiddenCloze) {
        hiddenCloze.dataset.revealed = 'true';
        playSfx('tap');
        return;
      }
      const ctrl = dialogueControllers.get(card.dataset.cardId);
      if (ctrl && ctrl.hasMore()) {
        ctrl.advance();
        return;
      }
      if (currentIdx < total - 1) goToCard(currentIdx + 1);
    } else if ((ev.key === 'u' || ev.key === 'U') && !isOverview) {
      const card = cards[currentIdx];
      if (card && card.dataset.cardKind !== 'intro' && card.dataset.cardKind !== 'review') {
        ev.preventDefault();
        playSfx('warn');
        openRescueDrawer(card.dataset.cardId, null, null);
      }
    } else if (ev.key === 'o' || ev.key === 'O') {
      ev.preventDefault();
      playSfx('tap');
      setOverviewMode(!isOverview);
    } else if ((ev.key === 'f' || ev.key === 'F') && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      ev.preventDefault();
      playSfx('tap');
      toggleFullscreen();
    }
  });

  window.addEventListener('resize', () => {
    if (!isOverview) centerCard(currentIdx, false);
  });
  window.addEventListener('orientationchange', () => {
    setTimeout(() => { if (!isOverview) centerCard(currentIdx, false); }, 120);
  });
  viewport.addEventListener('scroll', () => {
    if (!isOverview && viewport.scrollLeft !== 0) viewport.scrollLeft = 0;
  });

  // Unified fullscreen controller (native Fullscreen API + graceful in-page focus fallback) + mobile landscape Zen mode
  const landscapeMq = window.matchMedia('__LANDSCAPE_COMPACT_MQ__');
  const canNativeFullscreen = Boolean(
    (document.fullscreenEnabled || document.webkitFullscreenEnabled) &&
    (document.documentElement.requestFullscreen || document.documentElement.webkitRequestFullscreen)
  );
  let userExitedZen = false;
  let isFallbackFullscreen = false;
  let forcedLandscapeZenByFallback = false;
  let fsToastTimer = null;
  let fsRequestSeq = 0;
  const FS_NATIVE_TIMEOUT_MS = 350;

  function isZenFullscreen() {
    return Boolean(document.fullscreenElement || document.webkitFullscreenElement);
  }
  function isAnyFullscreen() {
    return isZenFullscreen() || isFallbackFullscreen;
  }
  function showFsToast(message) {
    if (!fsFallbackToast) return;
    fsFallbackToast.textContent = message;
    fsFallbackToast.hidden = false;
    if (fsToastTimer) clearTimeout(fsToastTimer);
    fsToastTimer = setTimeout(() => {
      fsToastTimer = null;
      if (fsFallbackToast) fsFallbackToast.hidden = true;
    }, 3000);
  }
  function hideFsToast() {
    if (fsToastTimer) {
      clearTimeout(fsToastTimer);
      fsToastTimer = null;
    }
    if (fsFallbackToast) fsFallbackToast.hidden = true;
  }
  function enterFallbackFullscreen(reason) {
    closeSettingsPopover();
    closeTimerPopover();
    closeSoundPopover();
    isFallbackFullscreen = true;
    document.documentElement.classList.add('swipe-focus-mode');
    if (landscapeMq.matches && !document.documentElement.classList.contains('landscape-zen')) {
      forcedLandscapeZenByFallback = true;
      document.documentElement.classList.add('landscape-zen');
    }
    syncZenUi(true);
    if (reason) showFsToast(reason);
  }
  function clearFallbackFullscreen() {
    const wasFallback = isFallbackFullscreen;
    isFallbackFullscreen = false;
    document.documentElement.classList.remove('swipe-focus-mode');
    hideFsToast();
    if (forcedLandscapeZenByFallback) {
      forcedLandscapeZenByFallback = false;
      if (userExitedZen || !landscapeMq.matches) {
        document.documentElement.classList.remove('landscape-zen');
      }
    }
    return wasFallback;
  }
  function syncZenUi(recenter = true) {
    const on = document.documentElement.classList.contains('landscape-zen');
    const fs = isAnyFullscreen();
    if (zenToggleBtn) {
      zenToggleBtn.textContent = on ? '☰' : '收起';
      zenToggleBtn.setAttribute('aria-pressed', on ? 'false' : 'true');
      zenToggleBtn.setAttribute('title', on ? '展开工具栏' : '收起工具栏');
    }
    if (zenFsBtn) {
      zenFsBtn.textContent = fs ? '⤢' : '⛶';
      zenFsBtn.setAttribute('aria-pressed', fs ? 'true' : 'false');
      zenFsBtn.setAttribute('title', fs ? '退出全屏' : '进入全屏');
    }
    if (fsToggleBtn) {
      fsToggleBtn.classList.toggle('active', fs);
      fsToggleBtn.classList.toggle('is-fullscreen', fs);
      fsToggleBtn.setAttribute('aria-pressed', fs ? 'true' : 'false');
      fsToggleBtn.setAttribute('title', fs ? '退出全屏（快捷键 F 或 Esc）' : '进入全屏专注模式（快捷键 F）');
      fsToggleBtn.setAttribute('aria-label', fs ? '退出全屏专注模式' : '进入全屏专注模式');
    }
    if (fsBtnLabel) {
      fsBtnLabel.textContent = fs ? '退出全屏' : '全屏';
    }
    if (recenter) {
      requestAnimationFrame(() => { if (!isOverview) centerCard(currentIdx, false); });
    }
  }
  async function enterFullscreen() {
    if (isAnyFullscreen()) return;
    if (!canNativeFullscreen) {
      enterFallbackFullscreen('当前环境不支持系统全屏，已切换为页内沉浸模式（按 Esc 退出）');
      return;
    }
    const seq = ++fsRequestSeq;
    let fallbackTimer = null;
    try {
      const el = document.documentElement;
      const req = el.requestFullscreen
        ? el.requestFullscreen()
        : (el.webkitRequestFullscreen ? el.webkitRequestFullscreen() : null);
      if (req && typeof req.then === 'function') {
        const timeoutPromise = new Promise(resolve => {
          fallbackTimer = setTimeout(() => resolve('timeout'), FS_NATIVE_TIMEOUT_MS);
        });
        // Guard against embedded webviews / iframes where requestFullscreen never settles
        await Promise.race([
          req.then(() => 'resolved', () => 'rejected'),
          timeoutPromise,
        ]);
      }
      if (seq !== fsRequestSeq) return;
      if (!isZenFullscreen()) {
        enterFallbackFullscreen('当前环境受限，已切换为页内沉浸模式（按 Esc 退出）');
      }
    } catch (_err) {
      if (seq === fsRequestSeq && !isZenFullscreen()) {
        enterFallbackFullscreen('当前环境受限，已切换为页内沉浸模式（按 Esc 退出）');
      }
    } finally {
      if (fallbackTimer) clearTimeout(fallbackTimer);
      syncZenUi(true);
    }
  }
  async function exitFullscreen() {
    fsRequestSeq += 1;
    clearFallbackFullscreen();
    if (isZenFullscreen()) {
      try {
        if (document.exitFullscreen) await document.exitFullscreen();
        else if (document.webkitExitFullscreen) await document.webkitExitFullscreen();
      } catch (_err) {}
    }
    syncZenUi(true);
  }
  async function toggleFullscreen() {
    if (isAnyFullscreen()) await exitFullscreen();
    else await enterFullscreen();
  }
  function applyZenForViewport(recenter = true) {
    if (landscapeMq.matches && (!userExitedZen || isFallbackFullscreen)) {
      document.documentElement.classList.add('landscape-zen');
    } else if (!landscapeMq.matches) {
      document.documentElement.classList.remove('landscape-zen');
    }
    syncZenUi(recenter);
  }
  if (landscapeMq.addEventListener) {
    landscapeMq.addEventListener('change', () => applyZenForViewport(true));
  } else if (landscapeMq.addListener) {
    landscapeMq.addListener(() => applyZenForViewport(true));
  }
  if (zenPrevBtn) {
    zenPrevBtn.addEventListener('click', ev => {
      if (currentIdx > 0) goToCard(currentIdx - 1, true, ev);
    });
  }
  if (zenNextBtn) {
    zenNextBtn.addEventListener('click', ev => {
      if (currentIdx < total - 1) goToCard(currentIdx + 1, true, ev);
    });
  }
  if (focusPrevBtn) {
    focusPrevBtn.addEventListener('click', ev => {
      if (currentIdx > 0) goToCard(currentIdx - 1, true, ev);
    });
  }
  if (focusNextBtn) {
    focusNextBtn.addEventListener('click', ev => {
      if (currentIdx < total - 1) goToCard(currentIdx + 1, true, ev);
    });
  }
  if (focusExitBtn) {
    focusExitBtn.addEventListener('click', () => {
      exitFullscreen();
    });
  }
  if (zenToggleBtn) {
    zenToggleBtn.addEventListener('click', () => {
      document.documentElement.classList.toggle('landscape-zen');
      userExitedZen = !document.documentElement.classList.contains('landscape-zen');
      syncZenUi(true);
    });
  }
  if (zenFsBtn) {
    zenFsBtn.addEventListener('click', () => {
      toggleFullscreen();
    });
  }
  if (fsToggleBtn) {
    fsToggleBtn.addEventListener('click', () => {
      toggleFullscreen();
    });
  }
  function handleNativeFullscreenChange() {
    if (isZenFullscreen()) clearFallbackFullscreen();
    syncZenUi(true);
  }
  document.addEventListener('fullscreenchange', handleNativeFullscreenChange);
  document.addEventListener('webkitfullscreenchange', handleNativeFullscreenChange);
  window.SwipeFullscreen = {
    isActive: isAnyFullscreen,
    isNative: isZenFullscreen,
    isFallback: () => isFallbackFullscreen,
    enter: enterFullscreen,
    exit: exitFullscreen,
    toggle: toggleFullscreen,
  };
  applyZenForViewport(false);

  // Initial render
  state.visited[cards[currentIdx].dataset.cardId] = true;
  saveState(state);
  setOverviewMode(isOverview);
  refreshIndicators();
  requestAnimationFrame(() => centerCard(currentIdx, false));
})();
"""
    script = script.replace("__LANDSCAPE_COMPACT_MQ__", LANDSCAPE_COMPACT_MQ)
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
        about_kind="day-swipe",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render daily study JSON into a Swipe-Review peeking card-deck HTML"
    )
    parser.add_argument("source", type=Path, help="Input daily JSON file")
    parser.add_argument("output", type=Path, help="Output HTML file")
    parser.add_argument("--no-lint", action="store_true", help="Skip post-render static lint checks")
    parser.add_argument("--auto-fix", action="store_true", help="Auto-fix safe cloze/math issues before rendering")
    args = parser.parse_args()

    data = json.loads(args.source.read_text(encoding="utf-8"))
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import lint_study  # noqa: E402

    if args.auto_fix:
        data, fixes = lint_study.fix_json_data(data)
        for fx in fixes:
            print(f"[auto-fix] {fx}", file=sys.stderr)

    json_issues = [] if args.no_lint else lint_study.lint_json_data(data, kind="day")
    html_out = render_day_swipe_html(data)
    html_issues = [] if args.no_lint else lint_study.lint_html(html_out)
    all_issues = json_issues + html_issues
    if all_issues:
        print(lint_study.format_issues(all_issues, str(args.source)), file=sys.stderr)
        if any(i.severity == "error" for i in all_issues):
            raise SystemExit(1)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html_out, encoding="utf-8")
    print(f"Rendered {args.output} (day · swipe-review v3 teacher-left+blackboard+sfx)")


if __name__ == "__main__":
    main()
