"""Unit tests for the Swipe-Review card-deck renderer, audio/timer/idle/rescue/shortcuts JS, and v1.2 enhancements."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import (  # noqa: E402
    CTX_DATA_RE,
    ROOT,
    SCRIPTS_DIR,
    SCRIPT_TAG_RE,
    check_inline_js,
    extract_deck_context,
    extract_inline_scripts,
    load_example,
    run_node_script,
)
import lint_study  # noqa: E402
import render_study_html as study  # noqa: E402
import render_swipe_day as swipe  # noqa: E402


class TestSwipeDayRenderer(unittest.TestCase):
    def test_example_lesson_renders_all_eight_card_types_and_valid_js(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        for kind in ["intro", "concept", "pitfall", "quick_check", "widget", "example", "exercise", "review"]:
            self.assertIn(f'data-card-kind="{kind}"', out, f"Missing card kind: {kind}")

        # Exercise features preserved
        self.assertIn("Typst 输入", out)
        self.assertIn("LaTeX 输入", out)
        self.assertIn("答案在图片上", out)
        self.assertIn("展开逐步解析与答案", out)

        # Peeking track, two-tier rescue, dark mode, cloze
        self.assertIn("deck-viewport", out)
        self.assertIn("rescue-tier-1", out)
        self.assertIn("rescue-tier-2", out)
        self.assertIn('data-theme="dark"', out)
        self.assertIn("step-stuck-btn", out)
        self.assertIn('class="cloze-chip"', out)

        # Context payload integrity (raw LaTeX intact)
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("card-E1", ctx)
        self.assertEqual(len(ctx["card-E1"]["steps"]), 3)
        self.assertIn("\\lim_{x \\to 1^-}", ctx["card-E1"]["steps"][0]["action"])
        self.assertIn("bubbles", ctx["card-U1-concept-1"])
        self.assertGreaterEqual(len(ctx["card-U1-concept-1"]["bubbles"]), 2)

        check_inline_js(out)

    def test_v3_left_blackboard_right_teacher_emoji_sfx_and_peeking(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        # Calibrated subtle peeking geometry (~54px desktop, no horizontal shrink)
        self.assertIn("--viewport-max-w: 1640px", out)
        self.assertIn("--peek-inset: 144px", out)
        self.assertIn("scaleY(0.965)", out)

        # Zero "师" avatars anywhere in rendered HTML; emoji avatars used instead
        self.assertNotIn(">师<", out)
        self.assertIn("chat-avatar", out)
        for em in ("👋", "⚡", "🧭", "🎉"):
            self.assertIn(em, out)

        # Left Blackboard (.board-pane) strictly precedes Right Teacher (.chat-pane)
        # on teaching cards, example cards, AND exercise cards
        concept_card = out.split('id="card-U1-concept-1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(concept_card.index("board-pane"), concept_card.index("chat-pane"))
        example_card = out.split('id="card-E1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(example_card.index("board-pane"), example_card.index("chat-pane"))
        exercise_card = out.split('data-ex-id="A1"', 1)[1].split("</article>", 1)[0]
        self.assertLess(exercise_card.index("board-pane"), exercise_card.index("exercise-work-pane"))

        # Click-bubbling fix for "本页讲完啦" / card switching + quick-check next btn
        self.assertIn("if (ev.target !== card) return;", out)
        self.assertIn("qc-next-btn", out)

        # Web Audio SFX toggle + warning sound cues (now housed inside unified settings menu)
        for marker in (
            "settings-toggle-btn",
            "sound-mute-btn",
            "SwipeAudio",
            "playSfx",
            "WARN_SFX_SELECTOR",
            "data-sfx=\"warn\"",
            "swipe-review:sound",
        ):
            self.assertIn(marker, out, f"Missing v3 audio/UX marker: {marker}")

        # Split layout markers preserved
        for marker in [
            "card-split",
            "board-pane",
            "chat-pane",
            "chat-msg",
            "board-block",
            'data-board-step="1"',
            'data-beat-idx="1"',
            "bubble-stuck-btn",
            "chat-next-btn",
            "board-step-item",
            "exercise-work-pane",
            'class="exercise-card card-split"',
            "scratch-preview",
            "image-answer-placeholder",
            "eval-btn",
        ]:
            self.assertIn(marker, out, f"Missing split marker: {marker}")

        # Context contains per-bubble raw text for rescue drawer
        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("boardStep", ctx["card-U1-concept-1"]["bubbles"][0])
        self.assertEqual(ctx["card-U1-concept-1"]["bubbles"][0]["boardStep"], 1)

    def test_mobile_landscape_split_and_zen_mode_contract(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)

        # Split collapse applies only to portrait or very narrow viewports (both card & exercise rules)
        collapse_mq = "@media (max-width: 900px) and (orientation: portrait), (max-width: 559px)"
        self.assertEqual(out.count(collapse_mq), 2)

        # Compact landscape media query is bounded to mobile widths and placed AFTER baseline overrides
        mq = swipe.LANDSCAPE_COMPACT_MQ
        self.assertIn("(max-width: 1024px)", mq)
        mq_header = f"@media {mq}"
        mq_pos = out.index(mq_header)
        for anchor in (
            ".pane-bar {",
            ".swipe-dock {",
            ".dock-btn {",
            ".dock-btn-next {",
            "body.overview-mode .deck-segbar {",
        ):
            self.assertLess(out.index(anchor), mq_pos, f"Expected {anchor!r} before compact landscape media query")

        # Overview mode remains unaffected and hides the floating Zen pill
        self.assertNotIn(":root.landscape-zen", out)
        self.assertIn("html.landscape-zen body:not(.overview-mode)", out)
        self.assertIn("body.overview-mode .landscape-zen-pill { display: none !important; }", out)
        self.assertNotIn("html:not(.landscape-zen) #landscape-zen-pill", out)
        self.assertIn("calc(min(100vw, var(--viewport-max-w)) - var(--peek-inset))", out[mq_pos:])

        # Accessibility & JS controller hygiene
        self.assertIn('id="landscape-zen-pill" class="landscape-zen-pill" role="toolbar"', out)
        self.assertIn('id="zen-fs-btn" title="进入全屏" aria-label="切换全屏" aria-pressed="false"', out)
        self.assertIn('id="zen-toggle-btn" title="展开工具栏" aria-label="展开或收起工具栏" aria-pressed="false"', out)
        self.assertIn("document.fullscreenEnabled", out)
        self.assertIn("zenPrevBtn.disabled = currentIdx === 0", out)
        self.assertIn("zenNextBtn.disabled = currentIdx >= total - 1", out)
        self.assertNotIn("prevBtn.click()", out)
        self.assertNotIn("nextBtn.click()", out)
        self.assertNotIn("__LANDSCAPE_COMPACT_MQ__", out)

        check_inline_js(out)

    def test_legacy_daily_json_backward_compatibility(self) -> None:
        legacy = {
            "kind": "day",
            "doc_id": "legacy-test",
            "title": "旧版课程兼容测试",
            "date": "2026-12-01",
            "mode": "复习",
            "duration": "30 分钟",
            "goals": ["掌握旧格式自动拆卡"],
            "prerequisites": ["基础函数"],
            "units": [
                {
                    "id": "U1",
                    "title": "单元 1：旧版字符串格式",
                    "explanation": [
                        "**单调有界准则**：若数列单调递增且有上界，则极限存在。",
                        "第二段不含加粗标题，也应该自动生成卡片。",
                        "包含 </script> 字符的安全转义测试。",
                    ],
                    "pitfalls": [
                        "严禁未证存在就取极限。",
                    ],
                    "examples": [
                        {
                            "id": "E1",
                            "title": "旧版例题",
                            "prompt": "求 $\\lim_{n\\to\\infty} \\frac{1}{n}$。",
                            "steps": [
                                {"action": "分子为常数 1，分母趋于无穷。", "reason": "基础极限。"},
                            ],
                        }
                    ],
                    "exercises": [
                        {
                            "id": "Q1",
                            "type": "基础题",
                            "prompt": "计算 $\\lim_{n\\to\\infty} \\frac{2}{n}$。",
                            "hints": ["分母趋于无穷"],
                            "solution": "结果为 $0$。",
                        }
                    ],
                }
            ],
            "review_points": ["检查极限存在性"],
        }
        out = swipe.render_day_swipe_html(legacy)
        self.assertIn("单调有界准则", out)
        self.assertIn('data-card-kind="concept"', out)
        self.assertIn('data-card-kind="pitfall"', out)
        self.assertIn('data-card-kind="example"', out)
        self.assertIn('data-card-kind="exercise"', out)
        self.assertNotIn(">师<", out)

        m = CTX_DATA_RE.search(out)
        self.assertIsNotNone(m)
        ctx = json.loads(m.group(1).replace("<\\/", "</"))
        self.assertIn("</script>", ctx["card-U1-concept-3"]["rawText"])
        check_inline_js(out)

    def test_cli_routes_day_to_swipe_and_supports_classic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = ROOT / "examples" / "day-lesson.json"
            swipe_out = tmp_path / "swipe.html"
            classic_out = tmp_path / "classic.html"

            r1 = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "render_study_html.py"), str(src), str(swipe_out), "--kind", "day"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertIn("swipe-deck-mode", swipe_out.read_text(encoding="utf-8"))

            r2 = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "render_study_html.py"),
                    str(src),
                    str(classic_out),
                    "--kind",
                    "day",
                    "--layout",
                    "classic",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertNotIn("swipe-deck-mode", classic_out.read_text(encoding="utf-8"))

    def test_other_document_kinds_render_with_dark_theme(self) -> None:
        for kind in ["knowledge", "plan", "errors"]:
            out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertIn(':root[data-theme="dark"]', out)
            self.assertIn("data-theme-toggle", out)
            check_inline_js(out)


class TestSwipeDayIssues(unittest.TestCase):
    def test_issue_5_latex_input_mode_and_runtime_helpers(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)
        errors_out = study.build_html("errors", study.SCHEMAS["errors"])

        for label, html_text in (
            ("swipe", swipe_out),
            ("classic", classic_out),
            ("errors", errors_out),
        ):
            for marker in (
                'data-mode="typst"',
                'data-mode="latex"',
                'data-mode="image"',
                "Typst 输入",
                "LaTeX 输入",
                "swipe-review:math-input-mode",
                "getPreferredMathMode",
                "setPreferredMathMode",
                "normalizeAnswerMode",
                "renderLatexSegment",
                "looksLikePureLatexMath",
                "renderFormulaPreview",
                "renderTypstPreview",
                "refreshAllTypstPreviews",
                "getExerciseFeedbackSyntaxNote",
            ):
                self.assertIn(marker, html_text, f"Missing LaTeX input marker {marker!r} in {label}")
            check_inline_js(html_text)

        node = shutil.which("node")
        if node:
            # Extract shared JS helper block from the rendered HTML and verify behavior directly
            script_blocks = [
                m.group("body")
                for m in SCRIPT_TAG_RE.finditer(swipe_out)
                if not re.search(r"\bsrc\s*=", m.group("attrs"), re.IGNORECASE)
                and not re.search(r'type\s*=\s*["\']application/json["\']', m.group("attrs"), re.IGNORECASE)
            ]
            shared_js = next(
                b for b in script_blocks if "MATH_INPUT_MODE_KEY" in b
            ).split("document.addEventListener('DOMContentLoaded'", 1)[0]
            harness = f"""
const assert = require('assert');
const store = {{}};
const localStorage = {{
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => {{ store[k] = String(v); }},
}};
const window = {{
  katex: {{
    renderToString: (tex, opts) => `<KATEX:${{opts.displayMode ? 'D' : 'I'}}>${{tex}}</KATEX>`,
  }},
  typst2tex: code => `T2L(${{code}})`,
}};
const document = {{
  querySelectorAll: () => [],
  documentElement: {{ dataset: {{}} }},
}};
{shared_js}
assert.strictEqual(getPreferredMathMode(), 'typst');
setPreferredMathMode('latex');
assert.strictEqual(getPreferredMathMode(), 'latex');
assert.strictEqual(normalizeAnswerMode('latex', 'typst'), 'latex');
assert.strictEqual(normalizeAnswerMode('unknown', 'latex'), 'latex');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['typst']), '（公式采用 Typst 语法）');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['latex']), '（公式采用 LaTeX 语法）');
assert.strictEqual(getExerciseFeedbackSyntaxNote(['typst', 'latex']), '（公式含 Typst 与 LaTeX，详见各题标注）');

assert.strictEqual(looksLikePureLatexMath('\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5'), true);
assert.strictEqual(looksLikePureLatexMath('\\\\begin{{cases}} x, & x > 0 \\\\\\\\ 0, & x \\\\le 0 \\\\end{{cases}}'), true);
assert.strictEqual(looksLikePureLatexMath('x^2 + 1 = 5'), true);
assert.strictEqual(looksLikePureLatexMath('这是一段普通中文说明'), false);
assert.strictEqual(looksLikePureLatexMath('\\\\text{{解：}} x = 1'), true);

function makeMockTa(value, mode) {{
  const preview = {{ hidden: true }};
  const body = {{ innerHTML: '' }};
  const label = {{ textContent: '' }};
  const wrap = {{
    querySelector: sel => ({{ '.scratch-preview': preview, '.scratch-preview-body': body, '.scratch-preview-label': label }}[sel] || null),
  }};
  const card = {{ dataset: {{ answerMode: mode }} }};
  return {{
    ta: {{ value, closest: sel => (sel === '.scratch-wrap' ? wrap : (sel === '.exercise-card' ? card : null)) }},
    preview, body, label,
  }};
}}

// LaTeX delimited preview ($$...$$, $...$, \\[...\\], \\(...\\))
const d1 = makeMockTa('先算 $x+1$ 再看 $$\\\\frac{{1}}{{2}}$$ 以及 \\\\[a^2\\\\] 和 \\\\(b^2\\\\)', 'latex');
renderFormulaPreview(d1.ta);
assert.strictEqual(d1.preview.hidden, false);
assert.strictEqual(d1.label.textContent, 'LaTeX 公式预览');
assert.ok(d1.body.innerHTML.includes('<KATEX:I>x+1</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:D>\\\\frac{{1}}{{2}}</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:D>a^2</KATEX>'));
assert.ok(d1.body.innerHTML.includes('<KATEX:I>b^2</KATEX>'));

// Pure LaTeX without delimiters
const d2 = makeMockTa('\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5', 'latex');
renderFormulaPreview(d2.ta);
assert.strictEqual(d2.preview.hidden, false);
assert.ok(d2.body.innerHTML.includes('<KATEX:D>\\\\lim_{{x \\\\to 2^+}} (x^2 + 1) = 5</KATEX>'));

// Plain Chinese in LaTeX mode keeps preview hidden
const d3 = makeMockTa('我觉得这道题要先讨论左右极限', 'latex');
renderFormulaPreview(d3.ta);
assert.strictEqual(d3.preview.hidden, true);

// Typst mode still converts via typst2tex
const d4 = makeMockTa('答案 $frac(1, 2)$', 'typst');
renderFormulaPreview(d4.ta);
assert.strictEqual(d4.preview.hidden, false);
assert.strictEqual(d4.label.textContent, 'Typst 公式预览');
assert.ok(d4.body.innerHTML.includes('<KATEX:I>T2L(frac(1, 2))</KATEX>'));

// Unclosed LaTeX delimiter shows hint
const d5 = makeMockTa('$$x + 1', 'latex');
renderFormulaPreview(d5.ta);
assert.strictEqual(d5.preview.hidden, false);
assert.ok(d5.body.innerHTML.includes('请补全配对'));
console.log('OK');
"""
            with tempfile.TemporaryDirectory() as tmp:
                js_path = Path(tmp) / "latex_check.js"
                js_path.write_text(harness, encoding="utf-8")
                proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"JS behavior test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_7_sound_volume_popover_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="settings-control"',
            'id="settings-toggle-btn"',
            'id="settings-popover"',
            'id="sound-mute-btn"',
            'id="sound-volume-slider"',
            'id="sound-volume-value"',
            'id="sound-volume-ticks"',
            'min="0" max="200"',
            "swipe-review:sound",
            "swipe-review:sound-volume",
            "setVolume",
            "getVolumeIcon",
            "parseSavedVolume",
            "volumeScale",
            "createDynamicsCompressor",
            "Math.pow(v, 1.35)",
        ):
            self.assertIn(marker, out, f"Missing sound volume marker: {marker}")
        check_inline_js(out)

    def test_issue_12_sound_volume_boost_and_gain_curve(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")

        # Extract the real SwipeAudio IIFE from the generated HTML and test its behavior
        m = re.search(r"const SwipeAudio = \(\(\) => \{.*?\n  \}\)\(\);", out, re.S)
        self.assertIsNotNone(m, "Could not extract SwipeAudio IIFE")
        swipe_audio_js = m.group(0)

        harness = r"""
const assert = require('assert');
function runCase(savedSound, savedVol, hasCompressor = true) {
  const storage = {};
  if (savedSound !== null) storage['swipe-review:sound'] = savedSound;
  if (savedVol !== null) storage['swipe-review:sound-volume'] = savedVol;
  const localStorage = {
    getItem: k => (k in storage ? storage[k] : null),
    setItem: (k, v) => { storage[k] = String(v); },
  };
  const makeEl = () => ({
    textContent: '',
    value: '',
    attrs: {},
    classes: new Set(),
    classList: {
      toggle(name, force) { if (force) this._s.add(name); else this._s.delete(name); },
    },
    setAttribute(k, v) { this.attrs[k] = String(v); },
  });
  const soundToggleBtn = makeEl(); soundToggleBtn.classList._s = soundToggleBtn.classes;
  const soundMuteBtn = makeEl(); soundMuteBtn.classList._s = soundMuteBtn.classes;
  const soundVolumeSlider = makeEl(); soundVolumeSlider.classList._s = soundVolumeSlider.classes;
  const soundVolumeValue = makeEl(); soundVolumeValue.classList._s = soundVolumeValue.classes;

  const events = { compressors: [], gains: [], oscs: [], connections: [] };
  const makeParam = () => ({
    ops: [],
    setValueAtTime(v, t) { this.ops.push(['set', v, t]); },
    linearRampToValueAtTime(v, t) { this.ops.push(['lin', v, t]); },
    exponentialRampToValueAtTime(v, t) { this.ops.push(['exp', v, t]); },
  });
  function FakeAudioContext() {
    this.currentTime = 1.0;
    this.state = 'running';
    this.destination = { kind: 'destination' };
    this.resume = () => Promise.resolve();
    this.createOscillator = () => {
      const o = { kind: 'osc', type: '', frequency: makeParam(), start() {}, stop() {}, connect(dest) { events.connections.push(['osc', dest.kind]); } };
      events.oscs.push(o);
      return o;
    };
    this.createGain = () => {
      const g = { kind: 'gain', gain: makeParam(), connect(dest) { events.connections.push(['gain', dest.kind]); } };
      events.gains.push(g);
      return g;
    };
    this.createBiquadFilter = () => ({
      kind: 'filter', type: '', frequency: makeParam(),
      connect(dest) { events.connections.push(['filter', dest.kind]); },
    });
    if (hasCompressor) {
      this.createDynamicsCompressor = () => {
        const comp = {
          kind: 'compressor',
          threshold: makeParam(),
          knee: makeParam(),
          ratio: makeParam(),
          attack: makeParam(),
          release: makeParam(),
          connect(dest) { events.connections.push(['compressor', dest.kind]); },
        };
        events.compressors.push(comp);
        return comp;
      };
    }
  }
  const window = { AudioContext: FakeAudioContext };
  """ + swipe_audio_js + r"""
  return { SwipeAudio, storage, soundToggleBtn, soundMuteBtn, soundVolumeSlider, soundVolumeValue, events };
}

function peakOf(gainNode) {
  const ops = gainNode.gain.ops;
  const lin = ops.find(op => op[0] === 'lin');
  return lin ? lin[1] : 0;
}

// 1. Default 100%: louder than legacy 0.08 tap peak and routed through DynamicsCompressor
{
  const c = runCase(null, null);
  assert.strictEqual(c.SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(c.SwipeAudio.isEnabled(), true);
  assert.strictEqual(c.soundVolumeValue.textContent, '100%');
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), false);
  c.SwipeAudio.play('tap');
  const tapPeak100 = peakOf(c.events.gains[0]);
  assert.ok(tapPeak100 >= 0.2, `Expected louder default tap peak >= 0.2, got ${tapPeak100}`);
  assert.strictEqual(c.events.compressors.length, 1);
  assert.ok(c.events.connections.some(([src, dst]) => src === 'gain' && dst === 'compressor'));
  assert.ok(c.events.connections.some(([src, dst]) => src === 'compressor' && dst === 'destination'));

  // Hold-before-decay envelope present (setValueAtTime at peak after linearRamp)
  const ops = c.events.gains[0].gain.ops;
  assert.strictEqual(ops.length, 4, `Expected attack+hold+decay envelope (4 ops), got ${ops.length}`);
  assert.strictEqual(ops[1][0], 'lin');
  assert.strictEqual(ops[2][0], 'set');
  assert.strictEqual(ops[2][1], ops[1][1]);
  assert.ok(ops[2][2] > ops[1][2]);

  // 200% boost is strictly louder than 100% and capped under 0.95
  c.SwipeAudio.setVolume(2.0);
  assert.strictEqual(c.SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(c.storage['swipe-review:sound-volume'], '200');
  assert.strictEqual(c.soundVolumeSlider.value, '200');
  assert.strictEqual(c.soundVolumeValue.textContent, '200%');
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), true);
  c.SwipeAudio.play('tap');
  const tapPeak200 = peakOf(c.events.gains[1]);
  assert.ok(tapPeak200 > tapPeak100 * 1.8, `Expected 200% peak >> 100%, got ${tapPeak200} vs ${tapPeak100}`);
  assert.ok(tapPeak200 <= 0.95);

  // Turning up past 200% clamps to 2.0
  c.SwipeAudio.setVolume(3.5);
  assert.strictEqual(c.SwipeAudio.getVolume(), 2.0);

  // Turning down to 50% stays gentler than 100%
  c.SwipeAudio.setVolume(0.5);
  c.SwipeAudio.play('tap');
  const tapPeak50 = peakOf(c.events.gains[2]);
  assert.ok(tapPeak50 < tapPeak100 * 0.5, `Expected 50% perceptual taper, got ${tapPeak50} vs ${tapPeak100}`);
  assert.strictEqual(c.soundVolumeValue.classes.has('is-boost'), false);

  // warn at 200% stays capped safely below 1.0 even per-oscillator
  c.SwipeAudio.setVolume(2.0);
  c.SwipeAudio.play('warn');
  for (const g of c.events.gains.slice(3)) {
    assert.ok(peakOf(g) <= 0.92, `warn gain exceeded ceiling: ${peakOf(g)}`);
  }
}

// 2. Backward compatibility with legacy localStorage values
{
  assert.strictEqual(runCase('on', '0.5').SwipeAudio.getVolume(), 0.5);
  assert.strictEqual(runCase('on', '1').SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(runCase('on', '2').SwipeAudio.getVolume(), 0.02);
  assert.strictEqual(runCase('on', '75').SwipeAudio.getVolume(), 0.75);
  assert.strictEqual(runCase('on', '100').SwipeAudio.getVolume(), 1.0);
  assert.strictEqual(runCase('on', '1.5').SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(runCase('on', '150').SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(runCase('on', '200').SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(runCase('on', '999').SwipeAudio.getVolume(), 2.0);
  assert.strictEqual(runCase('on', '-5').SwipeAudio.getVolume(), 0);
  assert.strictEqual(runCase('on', '0').SwipeAudio.isEnabled(), false);

  // Saved muted with 150% restores 150% on toggle
  const muted = runCase('off', '150');
  assert.strictEqual(muted.SwipeAudio.isEnabled(), false);
  assert.strictEqual(muted.SwipeAudio.getVolume(), 0);
  muted.SwipeAudio.toggle();
  assert.strictEqual(muted.SwipeAudio.isEnabled(), true);
  assert.strictEqual(muted.SwipeAudio.getVolume(), 1.5);
  assert.strictEqual(muted.storage['swipe-review:sound'], 'on');
  assert.strictEqual(muted.storage['swipe-review:sound-volume'], '150');
}

// 3. Fallback when DynamicsCompressorNode is unavailable
{
  const c = runCase('on', '100', false);
  c.SwipeAudio.play('tap');
  assert.strictEqual(c.events.gains.length, 1);
  assert.ok(c.events.connections.some(([src, dst]) => src === 'gain' && dst === 'destination'));
}
console.log('SwipeAudio issue #12 checks passed');
"""
        proc = run_node_script(harness, "swipe_audio_check.js")
        if proc is None:
            self.skipTest("node is not installed")
        self.assertEqual(proc.returncode, 0, f"SwipeAudio JS test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_8_mobile_touch_swipe_and_widget_guard(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            "TOUCH_DRAG_IGNORE_SELECTOR",
            "MOUSE_DRAG_IGNORE_SELECTOR",
            "addEventListener('touchstart'",
            "addEventListener('touchmove'",
            "passive: false",
            "canScrollHorizontally",
            "getCurrentBaseX",
            "orientationchange",
            "ev.pointerType === 'touch'",
        ):
            self.assertIn(marker, out, f"Missing mobile swipe marker: {marker}")

        m = re.search(r"const TOUCH_DRAG_IGNORE_SELECTOR = '([^']+)';", out)
        self.assertIsNotNone(m)
        touch_sel = m.group(1)
        for allowed_swipe in (".custom-widget", "svg", ".board-block", ".chat-bubble", "button", ".cloze-chip"):
            self.assertNotIn(allowed_swipe, touch_sel, f"{allowed_swipe} should not block touch swipes")
        for blocked_control in ("textarea", "input", "select"):
            self.assertIn(blocked_control, touch_sel, f"{blocked_control} should block touch swipes")

        # Scrollable panes allow vertical pan without blocking horizontal swipe handling
        for pane_rule in (".card-split {", ".board-pane {", ".chat-pane {"):
            chunk = out.split(pane_rule, 1)[1].split("}", 1)[0]
            self.assertIn("touch-action: pan-y;", chunk, f"Missing touch-action: pan-y on {pane_rule}")
        check_inline_js(out)

    def test_idle_focus_reminder_controls_sound_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="idle-reminder-row"',
            'id="idle-enable-switch"',
            'id="idle-custom-controls"',
            'id="idle-unit-group"',
            'data-idle-unit="min"',
            'data-idle-unit="sec"',
            'id="idle-duration-slider"',
            'id="idle-duration-input"',
            'id="idle-duration-value"',
            'id="idle-continuous-switch"',
            'id="idle-reminder-toast"',
            'id="idle-resume-btn"',
            'id="idle-disable-btn"',
            ".sound-popover[hidden]",
            ".idle-reminder-toast[hidden]",
            "left: 12px;",
            "width: fit-content;",
            "swipe-review:idle-remind-min",
            "swipe-review:idle-remind-sec",
            "swipe-review:idle-remind-continuous",
            "IDLE_CONTINUOUS_INTERVAL_MS",
            "MAX_IDLE_BEEPS",
            "normalizeIdleSeconds",
            "normalizeIdleMinutes",
            "formatIdleDuration",
            "shouldPauseIdleReminder",
            "syncCardContext",
            "idleRemind",
            "visibilitychange",
            "if (ev.key !== 'Escape') {",
            "onTimerRunningChangeForIdle",
            "onIdleContextChange",
            "onIdleUserAction",
            "if (typeof onIdleContextChange === 'function') onIdleContextChange();",
        ):
            self.assertIn(marker, out, f"Missing idle focus reminder marker: {marker}")

        # Issue #29: no persistent dot badge class on settings button
        self.assertNotIn("has-idle-remind", out)

        # Popover styling preserves #12 volume boost slider and reduced-motion rules
        self.assertIn('id="sound-volume-slider"', out)
        self.assertIn('max="200"', out)
        self.assertIn('id="sound-mute-btn"', out)
        rm_chunks = [
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        ]
        rm_all = "\n".join(rm_chunks)
        for sel in (".idle-custom-controls", ".idle-unit-btn", ".idle-exercise-btn", ".sfx-preset-btn", ".sound-style-summary", ".idle-toast-btn", ".idle-reminder-toast.is-ringing"):
            self.assertIn(sel, rm_all, f"Missing reduced-motion transition reset for {sel}")

        # Node runtime behavior checks for pure helpers when node is available
        if shutil.which("node"):
            fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
            fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
            fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
            fn_ex_mode = re.search(r"function normalizeIdleExerciseMode\(raw\) \{[\s\S]*?\n  \}", out)
            fn_eff_sec = re.search(r"function getEffectiveIdleSeconds\(ctx\) \{[\s\S]*?\n  \}", out)
            fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_sec)
            self.assertIsNotNone(fn_min)
            self.assertIsNotNone(fn_fmt)
            self.assertIsNotNone(fn_ex_mode)
            self.assertIsNotNone(fn_eff_sec)
            self.assertIsNotNone(fn_pause)
            harness = f"""
const assert = require('assert');
const IDLE_MIN_SEC = 10;
const IDLE_MAX_SEC = 3600;
{fn_sec.group(0)}
{fn_min.group(0)}
{fn_fmt.group(0)}
{fn_ex_mode.group(0)}
{fn_eff_sec.group(0)}
{fn_pause.group(0)}

assert.strictEqual(normalizeIdleSeconds('45'), 45);
assert.strictEqual(normalizeIdleSeconds(3), 10);
assert.strictEqual(normalizeIdleSeconds(9999), 3600);
assert.strictEqual(normalizeIdleSeconds('bad'), 0);
assert.strictEqual(normalizeIdleSeconds(0), 0);
assert.strictEqual(normalizeIdleMinutes('3'), 3);
assert.strictEqual(normalizeIdleMinutes(7), 7);
assert.strictEqual(normalizeIdleMinutes(0.5), 0.5);
assert.strictEqual(normalizeIdleMinutes('bad'), 0);
assert.strictEqual(formatIdleDuration(0), '关');
assert.strictEqual(formatIdleDuration(45), '45 秒');
assert.strictEqual(formatIdleDuration(180), '3 分钟');
assert.strictEqual(formatIdleDuration(95), '1 分 35 秒');

// Paused when off, hidden, running timer, review, exercise, or unanswered quick_check
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 0, hidden: false, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: true, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: true, isOverview: false, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'review', quizAnswered: false }}), true);
// Exercise card follows explicit exerciseMode: default 'same' is active, 'extend' doubles duration, 'pause' pauses
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'exercise', exerciseMode: 'same', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'exercise', exerciseMode: 'extend', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'exercise', exerciseMode: 'pause', quizAnswered: false }}), true);
assert.strictEqual(getEffectiveIdleSeconds({{ idleSeconds: 45, isOverview: false, cardKind: 'exercise', exerciseMode: 'same' }}), 45);
assert.strictEqual(getEffectiveIdleSeconds({{ idleSeconds: 45, isOverview: false, cardKind: 'exercise', exerciseMode: 'extend' }}), 90);
assert.strictEqual(getEffectiveIdleSeconds({{ idleSeconds: 2400, isOverview: false, cardKind: 'exercise', exerciseMode: 'extend' }}), 3600);
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'quick_check', quizAnswered: false }}), true);

// Overview mode ignores single-card kind/quizAnswered, still pauses for off/hidden/timerRunning
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'review', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'exercise', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: true, cardKind: 'quick_check', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 0, hidden: false, timerRunning: false, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: true, timerRunning: false, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: true, isOverview: true, cardKind: 'concept', quizAnswered: false }}), true);

// Active on concept card and answered quick_check card when visible and timer not running
assert.strictEqual(shouldPauseIdleReminder({{ idleSeconds: 45, hidden: false, timerRunning: false, isOverview: false, cardKind: 'concept', quizAnswered: false }}), false);
assert.strictEqual(shouldPauseIdleReminder({{ idleMinutes: 3, hidden: false, timerRunning: false, isOverview: false, cardKind: 'quick_check', quizAnswered: true }}), false);
console.log('OK');
"""
            proc = run_node_script(harness, "idle_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Idle reminder JS test failed:\n{proc.stdout}\n{proc.stderr}")

        check_inline_js(out)

    def test_idle_focus_reminder_runtime_behaviors(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        if not shutil.which("node"):
            self.skipTest("node is not installed")

        fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
        fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
        fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
        fn_ex_mode = re.search(r"function normalizeIdleExerciseMode\(raw\) \{[\s\S]*?\n  \}", out)
        fn_eff_sec = re.search(r"function getEffectiveIdleSeconds\(ctx\) \{[\s\S]*?\n  \}", out)
        fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
        iife_idle = re.search(r"const IdleFocusReminder = \(\(\) => \{[\s\S]*?\n  \}\)\(\);", out)
        fn_overview = re.search(r"function setOverviewMode\(enabled\) \{[\s\S]*?\n  \}", out)
        esc_block = re.search(r"if \(ev\.key === 'Escape'\) \{[\s\S]*?\n    \}", out)
        self.assertIsNotNone(fn_sec)
        self.assertIsNotNone(fn_min)
        self.assertIsNotNone(fn_fmt)
        self.assertIsNotNone(fn_ex_mode)
        self.assertIsNotNone(fn_eff_sec)
        self.assertIsNotNone(fn_pause)
        self.assertIsNotNone(iife_idle)
        self.assertIsNotNone(fn_overview)
        self.assertIsNotNone(esc_block)
        self.assertIn("if (typeof onIdleContextChange === 'function') onIdleContextChange();", out)
        self.assertIn("IdleFocusReminder.syncCardContext();", fn_overview.group(0))
        self.assertNotIn("replace(/ · 久未操作提醒", out)

        harness = (
            r"""
const assert = require('assert');
const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';
const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';
const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';
const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';
const IDLE_REMIND_EXERCISE_MODE_KEY = 'swipe-review:idle-remind-exercise-mode';
const IDLE_MIN_SEC = 10;
const IDLE_MAX_SEC = 3600;
const IDLE_DEFAULT_ACTIVE_SEC = 180;
const IDLE_CONTINUOUS_INTERVAL_MS = 2400;
const MAX_IDLE_BEEPS = 2;

let fakeNow = 1000;
const realDateNow = Date.now;
Date.now = () => fakeNow;

let nextTimerId = 1;
const scheduled = new Map();
function setTimeout(fn, ms) {
  const id = nextTimerId++;
  scheduled.set(id, { id, fn, ms });
  return id;
}
function clearTimeout(id) {
  scheduled.delete(id);
}
function fireNextTimer() {
  const first = scheduled.entries().next();
  if (first.done) return false;
  const [id, entry] = first.value;
  scheduled.delete(id);
  entry.fn();
  return true;
}

const storage = { 'swipe-review:idle-remind-min': '3' };
const localStorage = {
  getItem: k => (k in storage ? storage[k] : null),
  setItem: (k, v) => { storage[k] = String(v); },
};

const listeners = new Map();
const document = {
  hidden: false,
  body: { classList: { toggle() {} } },
  addEventListener(type, fn) {
    if (!listeners.has(type)) listeners.set(type, []);
    listeners.get(type).push(fn);
  },
};
function dispatch(type, ev = {}) {
  for (const fn of listeners.get(type) || []) fn(ev);
}

const makeBtn = (extra = {}) => ({
  attrs: {},
  classes: new Set(),
  textContent: '',
  dataset: {},
  classList: {
    toggle(name, force) { if (force) this._s.add(name); else this._s.delete(name); },
  },
  setAttribute(k, v) { this.attrs[k] = String(v); },
  getAttribute(k) { return this.attrs[k] ?? null; },
  ...extra,
});
const settingsToggleBtn = makeBtn(); settingsToggleBtn.classList._s = settingsToggleBtn.classes;
settingsToggleBtn.setAttribute('title', '偏好设置');
const idleEnableSwitch = makeBtn(); idleEnableSwitch.classList._s = idleEnableSwitch.classes;
const idleCustomControls = makeBtn(); idleCustomControls.classList._s = idleCustomControls.classes;
const idleUnitBtns = [];
const idleDurationSlider = { min: '1', max: '60', step: '1', value: '3' };
const idleDurationInput = { min: '1', max: '60', step: '1', value: '3' };
const idleDurationValue = { textContent: '' };
const idleContinuousSwitch = makeBtn(); idleContinuousSwitch.classList._s = idleContinuousSwitch.classes;
const idleExerciseBtns = [];
const idleReminderToast = { hidden: true, classes: new Set(), classList: { toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); }, remove(n) { this._s.delete(n); } }, contains: () => false };
idleReminderToast.classList._s = idleReminderToast.classes;
const idleReminderMsg = { textContent: '' };
const idleResumeBtn = { textContent: '继续学习' };
const overviewBtn = makeBtn(); overviewBtn.classList._s = overviewBtn.classes;

const plays = [];
const SwipeAudio = {
  isEnabled: () => true,
  play: kind => plays.push(kind),
};

const cards = [
  { dataset: { cardId: 'c1', cardKind: 'concept' } },
  { dataset: { cardId: 'ex1', cardKind: 'exercise' } },
  { dataset: { cardId: 'rev1', cardKind: 'review' } },
  { dataset: { cardId: 'qc1', cardKind: 'quick_check' } },
];
let currentIdx = 0;
let isOverview = false;
const timerState = { status: 'idle' };
const state = { quizAnswers: {}, viewMode: 'deck' };
const dialogueControllers = new Map();
const saveState = () => {};
const requestAnimationFrame = fn => fn();
const centerCard = () => {};
let onSoundButtonSync = null;
let onTimerRunningChangeForIdle = null;
let onIdleContextChange = null;
let onIdleUserAction = null;
let lastTimerRunningForIdle = false;

"""
            + fn_sec.group(0)
            + "\n"
            + fn_min.group(0)
            + "\n"
            + fn_fmt.group(0)
            + "\n"
            + fn_ex_mode.group(0)
            + "\n"
            + fn_eff_sec.group(0)
            + "\n"
            + fn_pause.group(0)
            + "\n"
            + iife_idle.group(0)
            + "\n"
            + fn_overview.group(0)
            + r"""

// 1. Settings button title updates cleanly with idle duration & continuous mode
assert.strictEqual(settingsToggleBtn.getAttribute('title'), '偏好设置 · 走神提醒 3 分钟');
IdleFocusReminder.setContinuous(true, false);
assert.strictEqual(settingsToggleBtn.getAttribute('title'), '偏好设置 · 走神提醒 3 分钟 · 持续响铃');
IdleFocusReminder.setContinuous(false, false);
IdleFocusReminder.setMinutes(0, false);
assert.strictEqual(settingsToggleBtn.getAttribute('title'), '偏好设置');
IdleFocusReminder.setMinutes(3, false);
assert.strictEqual(settingsToggleBtn.getAttribute('title'), '偏好设置 · 走神提醒 3 分钟');

// 2. visibilitychange after 1st beep resumes cleanly for 2nd beep and caps at MAX_IDLE_BEEPS = 2
plays.length = 0;
assert.strictEqual(scheduled.size, 1);
fireNextTimer(); // 1st beep
assert.strictEqual(plays.filter(p => p === 'idleRemind').length, 1);
assert.strictEqual(idleReminderToast.hidden, false);
assert.strictEqual(scheduled.size, 1);

document.hidden = true;
dispatch('visibilitychange');
assert.strictEqual(scheduled.size, 0);

document.hidden = false;
dispatch('visibilitychange');
assert.strictEqual(scheduled.size, 1, 'Expected 2nd beep to be rescheduled after tab returns');
fireNextTimer(); // 2nd beep
assert.strictEqual(plays.filter(p => p === 'idleRemind').length, 2);
assert.strictEqual(scheduled.size, 0, 'Expected no 3rd beep after reaching MAX_IDLE_BEEPS');

// 3. Passive events while toast is visible must NOT reset beepCount or reschedule beyond cap
fakeNow += 1000;
dispatch('wheel');
dispatch('scroll');
dispatch('input');
assert.strictEqual(scheduled.size, 0, 'Passive gestures while toast is visible must not reschedule timer');
assert.strictEqual(idleReminderToast.hidden, false);

// Direct gesture dismisses toast and starts fresh cycle
dispatch('pointerdown', { target: {} });
assert.strictEqual(idleReminderToast.hidden, true);
assert.strictEqual(scheduled.size, 1);

// Passive event while toast is hidden DOES reschedule
const oldTimerId = scheduled.keys().next().value;
fakeNow += 1000;
dispatch('wheel');
const newTimerId = scheduled.keys().next().value;
assert.notStrictEqual(newTimerId, oldTimerId);

// 4. Card transitions (exercise modes / review / quick_check unanswered vs answered / overview)
currentIdx = 1; // exercise
onIdleContextChange();
assert.strictEqual(scheduled.size, 1, 'exercise card defaults to same idle interval');
assert.strictEqual(scheduled.values().next().value.ms, 180000);

IdleFocusReminder.setExerciseMode('extend', false);
assert.strictEqual(scheduled.size, 1, 'extend mode schedules 2x duration on exercise card');
assert.strictEqual(scheduled.values().next().value.ms, 360000);

IdleFocusReminder.setExerciseMode('pause', false);
assert.strictEqual(scheduled.size, 0, 'pause mode pauses idle reminder on exercise card');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even when exercise mode is pause');

setOverviewMode(false);
assert.strictEqual(scheduled.size, 0, 'leaving overview back to exercise in pause mode should pause');
IdleFocusReminder.setExerciseMode('same', false);

currentIdx = 2; // review
onIdleContextChange();
assert.strictEqual(scheduled.size, 0, 'review card should pause idle reminder');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even on review card');

setOverviewMode(false);
currentIdx = 3; // quick_check unanswered
onIdleContextChange();
assert.strictEqual(scheduled.size, 0, 'unanswered quick_check should pause idle reminder');

setOverviewMode(true);
assert.strictEqual(scheduled.size, 1, 'overview mode should unpause even on unanswered quick_check');

setOverviewMode(false);
assert.strictEqual(scheduled.size, 0);

state.quizAnswers.qc1 = 0; // answered quick_check
onIdleContextChange();
assert.strictEqual(scheduled.size, 1, 'answered quick_check should resume idle reminder');

// 5. Esc close order: toast -> timerPopover -> settingsPopover -> drawer
const order = [];
const timerPopover = { hidden: false };
const settingsPopover = { hidden: false };
const deckDrawer = { hidden: false };
const rescueDrawer = { hidden: true };
const escIdleToast = { hidden: false };
function runEsc() {
  const ev = { key: 'Escape', preventDefault() {} };
  const idleReminderToast = escIdleToast;
  const playSfx = kind => order.push(`sfx:${kind}`);
  const IdleFocusReminder = { dismiss() { escIdleToast.hidden = true; order.push('toast'); } };
  const closeTimerPopover = () => { timerPopover.hidden = true; order.push('timerPopover'); };
  const closeSettingsPopover = () => { settingsPopover.hidden = true; order.push('settingsPopover'); };
  const closeAllDrawers = () => { deckDrawer.hidden = true; rescueDrawer.hidden = true; order.push('drawer'); };
  """
            + esc_block.group(0)
            + r"""
}
runEsc();
runEsc();
runEsc();
runEsc();
assert.deepStrictEqual(order, ['sfx:tap', 'toast', 'timerPopover', 'settingsPopover', 'sfx:tap', 'drawer']);

Date.now = realDateNow;
console.log('IdleFocusReminder runtime checks passed');
"""
        )
        proc = run_node_script(harness, "idle_runtime_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"Idle runtime JS test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_custom_sound_presets_controls_and_persistence(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="sound-style-details"',
            'id="sound-style-list"',
            'id="sound-style-reset-btn"',
            "swipe-review:sound-presets",
            "SOUND_PRESETS",
            "normalizeSoundPresets",
            "TAP_PRESET_PLAYERS",
            "onPresetSync",
            "cachedNoiseBuf",
            "getNoiseBuffer",
            "playNoise",
            "getMasterBus(c)",
            "volumeScale(volume)",
            "setPreset",
            "resetPresets",
        ):
            self.assertIn(marker, out, f"Missing sound preset marker: {marker}")

        # Preset groups use role="group" + aria-pressed (not radio without arrow-key roving)
        self.assertNotIn('role="radiogroup" aria-label="翻页音效"', out)
        self.assertNotIn('role="radiogroup" aria-label="久未操作提醒时长"', out)

        expected_presets = {
            "nav": ("default", "paper", "marimba", "bubble"),
            "success": ("default", "chime", "arcade", "bell"),
            "tap": ("default", "mech", "wood", "drop"),
            "idle": ("default", "chime", "soft", "radar"),
        }
        for cat, styles in expected_presets.items():
            for style in styles:
                needle = f'data-sfx-cat="{cat}" data-sfx-style="{style}"'
                self.assertIn(needle, out, f"Missing preset button: {needle}")

        # JSON.parse for saved presets is isolated in its own try/catch
        self.assertRegex(out, r"try\s*\{\s*const savedPresets = localStorage\.getItem\(SOUND_PRESETS_KEY\);")

        # Node runtime behavior check for normalizeSoundPresets + onPresetSync callback + tap lookup map
        if shutil.which("node"):
            m = re.search(r"const SwipeAudio = \(\(\) => \{.*?\n  \}\)\(\);", out, re.S)
            self.assertIsNotNone(m)
            fn_presets = re.search(r"function normalizeSoundPresets\(raw\) \{[\s\S]*?\n    \}", m.group(0))
            presets_const = re.search(r"const SOUND_PRESETS = \{[\s\S]*?\n    \};", m.group(0))
            self.assertIsNotNone(fn_presets)
            self.assertIsNotNone(presets_const)
            harness = f"""
const assert = require('assert');
{presets_const.group(0)}
{fn_presets.group(0)}

assert.deepStrictEqual(normalizeSoundPresets(null), {{ nav: 'default', success: 'default', tap: 'default', idle: 'default' }});
assert.deepStrictEqual(normalizeSoundPresets({{ nav: 'paper', success: 'invalid', tap: 123, idle: 'radar' }}), {{ nav: 'paper', success: 'default', tap: 'default', idle: 'radar' }});

// Verify SwipeAudio IIFE works self-contained with onPresetSync and TAP_PRESET_PLAYERS
const storage = {{}};
const localStorage = {{
  getItem: k => (k in storage ? storage[k] : null),
  setItem: (k, v) => {{ storage[k] = String(v); }},
}};
const syncedPresets = [];
const syncedTitles = [];
const onPresetSync = p => syncedPresets.push(p);
const onSoundButtonSync = t => syncedTitles.push(t);
const played = [];
function FakeAudioContext() {{
  this.currentTime = 0;
  this.sampleRate = 8000;
  this.state = 'running';
  this.destination = {{}};
  this.createBuffer = (_ch, len) => ({{ duration: len / 8000, getChannelData: () => new Float32Array(len) }});
  this.createBufferSource = () => ({{ buffer: null, connect() {{}}, start() {{ played.push('noise'); }}, stop() {{}} }});
  this.createOscillator = () => ({{ type: '', frequency: {{ setValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}}, start() {{ played.push('tone'); }}, stop() {{}} }});
  this.createGain = () => ({{ gain: {{ setValueAtTime() {{}}, linearRampToValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}} }});
  this.createBiquadFilter = () => ({{ type: '', Q: {{ setValueAtTime() {{}} }}, frequency: {{ setValueAtTime() {{}}, exponentialRampToValueAtTime() {{}} }}, connect() {{}} }});
}}
const window = {{ AudioContext: FakeAudioContext }};
const soundToggleBtn = null;
const soundMuteBtn = null;
const soundVolumeSlider = null;
const soundVolumeValue = null;
{m.group(0)}

assert.strictEqual(syncedPresets.length, 1);
assert.strictEqual(syncedTitles.length, 1);
assert.match(syncedTitles[0], /100%/);
SwipeAudio.setPreset('tap', 'mech', false);
assert.strictEqual(syncedPresets[syncedPresets.length - 1].tap, 'mech');
SwipeAudio.play('tap');
SwipeAudio.play('step');
SwipeAudio.play('tick');
assert.ok(played.includes('noise'), 'mech tap/step/tick should route through noise lookup');
SwipeAudio.resetPresets(false);
assert.deepStrictEqual(SwipeAudio.getPresets(), {{ nav: 'default', success: 'default', tap: 'default', idle: 'default' }});
console.log('OK');
"""
            proc = run_node_script(harness, "presets_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Sound presets JS test failed:\n{proc.stdout}\n{proc.stderr}")

        check_inline_js(out)

    def test_issue_11_global_persistent_timer_markup_and_audio_boundary(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        for marker in (
            'id="timer-control"',
            'id="timer-toggle-btn"',
            'id="timer-readout"',
            'id="timer-dot"',
            'id="timer-inline-toggle"',
            'id="timer-inline-hide"',
            'id="timer-popover"',
            'id="timer-mode-countdown"',
            'id="timer-mode-stopwatch"',
            'data-timer-preset="5"',
            'data-timer-preset="15"',
            'data-timer-preset="30"',
            'data-timer-preset="60"',
            'id="timer-custom-min"',
            'id="timer-custom-apply"',
            'id="timer-start-pause-btn"',
            'id="timer-reset-btn"',
            'id="timer-hide-btn"',
            'id="timer-collapse-btn"',
            'id="timer-alert-banner"',
            'id="zen-timer-chip"',
            "window.SwipeTimer",
            "[data-timer-start]",
            "[data-timer-mode=\"stopwatch\"]",
            "[data-timer-display]",
            "swipe-timer:change",
            "swipe-timer:complete",
            "SwipeAudio.play('mid')",
            "SwipeAudio.play('success')",
            "Math.pow(v, 1.35)",
            "@keyframes timer-gentle-pulse",
            ".timer-toggle-btn.is-finished { animation: none !important; }",
        ):
            self.assertIn(marker, out, f"Missing global timer marker: {marker}")

        # Verify timer popover sits inside fixed topbar (persistent across cards and overview-mode)
        header_match = re.search(r'<header class="swipe-topbar">([\s\S]*?)</header>', out)
        self.assertIsNotNone(header_match)
        self.assertIn('id="timer-control"', header_match.group(1))
        self.assertIn('id="timer-popover"', header_match.group(1))

        # Esc handler closes timer popover before drawers, and open popover guards global shortcuts
        esc_idx = out.index("if (ev.key === 'Escape')")
        esc_block = out[esc_idx : esc_idx + 600]
        self.assertIn("closeTimerPopover()", esc_block)
        self.assertIn("(timerPopover && !timerPopover.hidden)", esc_block)

        check_inline_js(out)

    def test_issue_11_global_timer_legacy_json_compatibility(self) -> None:
        legacy = {
            "kind": "day",
            "doc_id": "legacy-timer-check",
            "title": "旧版 JSON 自动附带全局计时器",
            "units": [
                {
                    "id": "u1",
                    "title": "概念",
                    "explanation": ["**核心公式**：$E = mc^2$"],
                    "examples": [],
                    "exercises": [],
                }
            ],
        }
        out = swipe.render_day_swipe_html(legacy)
        self.assertIn('id="timer-control"', out)
        self.assertIn("window.SwipeTimer", out)
        check_inline_js(out)

    def test_issue_11_global_timer_formatting_and_state_logic(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        fn_match = re.search(r"(function formatTimerMs\(ms, mode\) \{[\s\S]*?\n  \})", out)
        self.assertIsNotNone(fn_match, "Expected formatTimerMs helper in rendered JS")
        harness = f"""
const assert = require('assert');
{fn_match.group(1)}

assert.strictEqual(formatTimerMs(0, 'countdown'), '00:00');
assert.strictEqual(formatTimerMs(1, 'countdown'), '00:01');
assert.strictEqual(formatTimerMs(1000, 'countdown'), '00:01');
assert.strictEqual(formatTimerMs(15 * 60 * 1000, 'countdown'), '15:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000, 'countdown'), '60:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000 - 1, 'countdown'), '60:00');
assert.strictEqual(formatTimerMs(60 * 60 * 1000 - 1000, 'countdown'), '59:59');
assert.strictEqual(formatTimerMs(90 * 60 * 1000, 'countdown'), '1:30:00');
assert.strictEqual(formatTimerMs(-500, 'countdown'), '00:00');

assert.strictEqual(formatTimerMs(0, 'stopwatch'), '00:00');
assert.strictEqual(formatTimerMs(999, 'stopwatch'), '00:00');
assert.strictEqual(formatTimerMs(1000, 'stopwatch'), '00:01');
assert.strictEqual(formatTimerMs(60 * 60 * 1000, 'stopwatch'), '60:00');
assert.strictEqual(formatTimerMs(3601 * 1000, 'stopwatch'), '1:00:01');
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "timer_format.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"Timer format test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_14_dialogue_cta_alignment(self) -> None:
        lesson = {
            "kind": "day",
            "doc_id": "issue-14-cta",
            "title": "对话 CTA 对齐测试",
            "units": [
                {
                    "id": "U1",
                    "title": "极限直觉",
                    "explanation": [
                        {
                            "title": "概念引入",
                            "board": [{"label": "结论", "content": "趋势只看附近。", "step": 1}],
                            "dialogue": [
                                {"role": "teacher", "text": "第一句提问", "cta": "不在乎呀，接着说"},
                                {"role": "teacher", "text": "第二句展开", "cta": "继续看例子"},
                                {"role": "teacher", "text": "第三句收尾"},
                            ],
                        },
                        {
                            "title": "无自定义按钮",
                            "board": [{"label": "补充", "content": "默认回退。", "step": 1}],
                            "dialogue": [
                                {"role": "teacher", "text": "第一句无cta"},
                                {"role": "teacher", "text": "第二句无cta"},
                            ],
                        },
                    ],
                }
            ],
        }
        out = swipe.render_day_swipe_html(lesson)
        # SSR initial button text uses bubbles[initial_shown - 1].cta when present
        self.assertIn("不在乎呀，接着说 (1/3)</button>", out)
        # Missing cta falls back to default copy
        self.assertIn("继续听讲 (1/2) ↓</button>", out)
        # Ensure off-by-one bug is gone in JS
        self.assertNotIn("const upcoming = beats[shown];", out)
        self.assertIn("const currentBeat = beats[shown - 1];", out)
        check_inline_js(out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        # Extract the progressive dialogue CTA update block from syncDialogue and verify runtime behavior
        block_match = re.search(
            r"(const hasMore = shown < beats\.length;[\s\S]*?nextBeatBtn\.hidden = !hasMore;[\s\S]*?\n      \})",
            out,
        )
        self.assertIsNotNone(block_match, "Expected CTA update block in syncDialogue")
        harness = f"""
const assert = require('assert');
function computeLabel(beats, shown) {{
  const isOverview = false;
  const nextBeatBtn = {{ hidden: false, textContent: '' }};
  {block_match.group(1)}
  return {{ hidden: nextBeatBtn.hidden, text: nextBeatBtn.textContent }};
}}

const beatsWithCta = [
  {{ dataset: {{ cta: '不在乎呀，接着说' }} }},
  {{ dataset: {{ cta: '继续看例子' }} }},
  {{ dataset: {{}} }},
];
assert.deepStrictEqual(computeLabel(beatsWithCta, 1), {{ hidden: false, text: '不在乎呀，接着说 (1/3)' }});
assert.deepStrictEqual(computeLabel(beatsWithCta, 2), {{ hidden: false, text: '继续看例子 (2/3)' }});
assert.deepStrictEqual(computeLabel(beatsWithCta, 3), {{ hidden: true, text: '' }});

const beatsFallback = [
  {{ dataset: {{}} }},
  {{ dataset: {{ cta: '第二句按钮' }} }},
  {{ dataset: {{}} }},
];
assert.deepStrictEqual(computeLabel(beatsFallback, 1), {{ hidden: false, text: '继续听讲 (1/3) ↓' }});
assert.deepStrictEqual(computeLabel(beatsFallback, 2), {{ hidden: false, text: '第二句按钮 (2/3)' }});
assert.deepStrictEqual(computeLabel(beatsFallback, 3), {{ hidden: true, text: '' }});
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "cta_align.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"CTA alignment test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_15_example_lesson_includes_theme_aware_diagrams(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        self.assertIn("可去间断 vs 连续对比", out)
        self.assertIn("k(x) = |x-1|/(x-1) 在 x=1 处的阶跃图", out)
        self.assertIn('<details class="diagram-fold"', out)
        self.assertIn("var(--accent)", out)
        check_inline_js(out)

    def test_issue_16_four_state_exercise_self_eval(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)

        expected = ("独立做对", "看提示做对", "提示后无思路", "做错", "与答案解法不一样/不确定对错")
        for label, html_text in (("swipe", swipe_out), ("classic", classic_out)):
            for state_lbl in expected:
                self.assertIn(f'data-eval="{state_lbl}"', html_text, f"Missing {state_lbl} in {label}")
                self.assertIn(f'.eval-btn[data-eval="{state_lbl}"].active', html_text, f"Missing CSS for {state_lbl} in {label}")
            # Old 3-state button label must no longer be rendered as an active eval button
            self.assertNotIn('data-eval="卡壳/做错"', html_text, f"Legacy button still present in {label}")
            self.assertIn("自评统计：独立做对 ", html_text, f"Missing 4-state export summary in {label}")
            check_inline_js(html_text)

        # Swipe-specific markers: review breakdown, overview badge, SFX mapping
        for marker in (
            'id="review-eval-breakdown"',
            'id="eval-count-ok"',
            'id="eval-count-hint"',
            'id="eval-count-stuck"',
            'id="eval-count-wrong"',
            'id="eval-count-alt"',
            "body.overview-mode .ex-eval-badge[data-state]",
            "else if (next === '提示后无思路' || next === '做错') playSfx('warn', ev);",
            "val === '提示后无思路' || val === '做错' || val === '卡壳/做错'",
        ):
            self.assertIn(marker, swipe_out, f"Missing swipe marker: {marker}")

        # Classic progress text includes all 4 states
        self.assertIn("提示后无思路 ${c.stuck}｜做错 ${c.wrong}", classic_out)

        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        fn_eval_block = re.search(r"(const EVAL_ALT_VALUE =[\s\S]*?function countEvalStates\(cardsList, evalsMap\) \{[\s\S]*?\n  \})", swipe_out)
        self.assertIsNotNone(fn_eval_block)
        harness = f"""
const assert = require('assert');
{fn_eval_block.group(1)}

assert.strictEqual(isEvalWrong('独立做对'), false);
assert.strictEqual(isEvalWrong('看提示做对'), false);
assert.strictEqual(isEvalWrong('提示后无思路'), true);
assert.strictEqual(isEvalWrong('做错'), true);
assert.strictEqual(isEvalWrong('卡壳/做错'), true); // legacy localStorage compat
assert.strictEqual(isEvalWrong('与答案解法不一样/不确定对错'), false);
assert.strictEqual(isEvalAlt('与答案解法不一样/不确定对错'), true);
assert.strictEqual(formatEvalFeedbackLabel('与答案解法不一样/不确定对错'), '与答案解法不一样 / 不确定对错（待核对）');
assert.strictEqual(isEvalWrong(''), false);

const cards = [
  {{ dataset: {{ exId: 'Q1' }} }},
  {{ dataset: {{ exId: 'Q2' }} }},
  {{ dataset: {{ exId: 'Q3' }} }},
  {{ dataset: {{ exId: 'Q4' }} }},
  {{ dataset: {{ exId: 'Q5' }} }},
  {{ dataset: {{ exId: 'Q6' }} }},
];
const counts = countEvalStates(cards, {{
  Q1: '独立做对',
  Q2: '看提示做对',
  Q3: '提示后无思路',
  Q4: '做错',
  Q5: '与答案解法不一样/不确定对错',
}});
assert.deepStrictEqual(counts, {{ ok: 1, hint: 1, stuck: 1, wrong: 1, alt: 1, pending: 1 }});
console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "eval_4state.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"4-state eval test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_17_palettes_tokens_precedence_and_contrast(self) -> None:
        required_tokens = {
            "bg",
            "surface",
            "surface-soft",
            "surface-card",
            "surface-elevated",
            "surface-inset",
            "board-bg",
            "board-dot",
            "border",
            "text",
            "muted",
            "accent",
            "accent-strong",
            "accent-soft",
            "warn",
            "warn-soft",
            "callout-warn-bg",
            "amber",
            "amber-soft",
            "info",
            "info-soft",
            "on-info",
            "pill-subtle-bg",
            "solution-summary",
            "cloze-bg",
            "cloze-border",
            "shadow",
            "shadow-active",
        }
        expected_ids = ["forest", "parchment", "mist", "plum", "crisp"]
        self.assertEqual(study.PALETTE_IDS, expected_ids)

        css = study.CSS
        self.assertIn(':root,\n:root[data-palette="forest"]', css)
        self.assertIn(':root[data-theme="dark"],\n:root[data-theme="dark"][data-palette="forest"]', css)
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)

        # Ensure swipe CSS does not re-declare --board-bg / --board-dot and clobber palette overrides
        self.assertNotIn("--board-bg:", swipe.SWIPE_CSS)
        self.assertNotIn("--board-dot:", swipe.SWIPE_CSS)

        def parse_rgb(hex_val: str) -> tuple[int, int, int]:
            h = hex_val.lstrip("#")
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

        def lum(rgb: tuple[int, int, int]) -> float:
            def ch(v: int) -> float:
                x = v / 255.0
                return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
            return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])

        def contrast(c1: str, c2: str) -> float:
            l1, l2 = lum(parse_rgb(c1)), lum(parse_rgb(c2))
            return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

        anchors = {
            "parchment": ("#FBF6EC", "#6B5335", "#191511", "#D1A774"),
            "mist": ("#F4F7FA", "#2F5577", "#131820", "#78AED9"),
            "plum": ("#F8F5F8", "#624368", "#19151C", "#B991C7"),
            "crisp": ("#F6F7F8", "#1D4D3D", "#101214", "#6CC9A1"),
        }
        for pal in study.PALETTES:
            pid = pal["id"]
            self.assertIn(f':root[data-palette="{pid}"]', css)
            self.assertIn(f':root[data-theme="dark"][data-palette="{pid}"]', css)
            for mode in ("light", "dark"):
                tokens = pal[mode]
                missing = required_tokens - set(tokens.keys())
                self.assertEqual(missing, set(), f"{pid}/{mode} missing tokens: {missing}")
                self.assertGreaterEqual(contrast(tokens["text"], tokens["bg"]), 4.5, f"{pid}/{mode} text/bg")
                self.assertGreaterEqual(contrast(tokens["muted"], tokens["surface"]), 4.5, f"{pid}/{mode} muted/surface")
                self.assertGreaterEqual(contrast(tokens["accent"], tokens["surface"]), 4.5, f"{pid}/{mode} accent/surface")
                if mode == "dark":
                    for k in ("accent", "warn", "amber"):
                        self.assertGreaterEqual(
                            contrast("#102018", tokens[k]), 4.5, f"{pid}/dark #102018 on {k}"
                        )
            if pid in anchors:
                l_bg, l_acc, d_bg, d_acc = anchors[pid]
                self.assertEqual(pal["light"]["bg"], l_bg)
                self.assertEqual(pal["light"]["accent"], l_acc)
                self.assertEqual(pal["dark"]["bg"], d_bg)
                self.assertEqual(pal["dark"]["accent"], d_acc)

    def test_issue_17_palette_picker_markup_on_all_non_swipe_pages(self) -> None:
        for kind in ("knowledge", "plan", "errors", "day"):
            out = study.build_html(kind, study.SCHEMAS[kind])
            self.assertIn("data-palette-control", out, f"{kind} missing data-palette-control")
            self.assertIn("data-palette-toggle", out, f"{kind} missing data-palette-toggle")
            self.assertIn("data-palette-popover", out, f"{kind} missing data-palette-popover")
            self.assertIn("data-theme-toggle", out, f"{kind} missing data-theme-toggle")
            for pid in ("forest", "parchment", "mist", "plum", "crisp"):
                self.assertIn(f'data-palette-option="{pid}"', out, f"{kind} missing option {pid}")
            self.assertIn("swipe-review:palette", out)
            self.assertIn("window.SWIPE_PALETTES", out)
            self.assertIn("window.getSwipePalette", out)
            self.assertIn("window.applySwipePalette", out)
            check_inline_js(out)

        # Swipe deck also exposes the palette CSS & runtime API without touching topbar markup
        swipe_out = swipe.render_day_swipe_html(
            json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        )
        for pid in ("forest", "parchment", "mist", "plum", "crisp"):
            self.assertIn(f':root[data-palette="{pid}"]', swipe_out)
            self.assertIn(f':root[data-theme="dark"][data-palette="{pid}"]', swipe_out)
        self.assertIn("window.SWIPE_PALETTES", swipe_out)
        self.assertIn("window.getSwipePalette", swipe_out)
        self.assertIn("window.applySwipePalette", swipe_out)
        check_inline_js(swipe_out)

    def test_issue_17_palette_runtime_and_fouc_behavior(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        html_text = study.build_html("knowledge", study.SCHEMAS["knowledge"])
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", html_text)
        self.assertGreaterEqual(len(scripts), 2)
        head_script = scripts[0]
        main_script = scripts[1]

        # Extract palette helper block from main script
        helper_match = re.search(
            r"(const PALETTE_STORAGE_KEY = 'swipe-review:palette';[\s\S]*?window\.applySwipePalette = function\(palette\) \{[\s\S]*?\};)",
            main_script,
        )
        self.assertIsNotNone(helper_match, "Expected palette helper block in main script")

        # Extract DOMContentLoaded palette popover wiring block
        dom_match = re.search(
            r"(const activePalette = window\.getSwipePalette\(\);[\s\S]*?if \(openCtrl\) closePalettePopovers\(openCtrl\);\s*\}\);)",
            main_script,
        )
        self.assertIsNotNone(dom_match, "Expected palette popover wiring in DOMContentLoaded")

        harness = f"""
const assert = require('assert');
const vm = require('vm');

function makeClassList() {{
  const set = new Set();
  return {{
    add: c => set.add(c),
    remove: c => set.delete(c),
    toggle: (c, force) => {{
      const has = set.has(c);
      const next = force === undefined ? !has : Boolean(force);
      if (next) set.add(c); else set.delete(c);
      return next;
    }},
    contains: c => set.has(c),
  }};
}}

function makeStorage(initial = {{}}, shouldThrow = false) {{
  const map = new Map(Object.entries(initial));
  return {{
    getItem: k => {{ if (shouldThrow) throw new Error('blocked'); return map.has(k) ? map.get(k) : null; }},
    setItem: (k, v) => {{ if (shouldThrow) throw new Error('blocked'); map.set(k, String(v)); }},
    _dump: () => Object.fromEntries(map.entries()),
  }};
}}

// 1) Head anti-FOUC script validation
for (const [saved, expected] of [
  [null, 'forest'],
  ['parchment', 'parchment'],
  ['mist', 'mist'],
  ['plum', 'plum'],
  ['crisp', 'crisp'],
  ['forest', 'forest'],
  ['neon-invalid', 'forest'],
  ['', 'forest'],
]) {{
  const docEl = {{ dataset: {{}} }};
  const storage = makeStorage(saved === null ? {{}} : {{ 'swipe-review:palette': saved }});
  vm.runInNewContext({json.dumps(head_script)}, {{
    localStorage: storage,
    document: {{ documentElement: docEl }},
    window: {{ matchMedia: () => ({{ matches: false }}) }},
  }});
  assert.strictEqual(docEl.dataset.palette, expected, 'anti-FOUC failed for ' + saved);
}}

// Head anti-FOUC tolerates throwing localStorage
{{
  const docEl = {{ dataset: {{}} }};
  vm.runInNewContext({json.dumps(head_script)}, {{
    localStorage: makeStorage({{}}, true),
    document: {{ documentElement: docEl }},
    window: {{ matchMedia: () => ({{ matches: false }}) }},
  }});
  assert.strictEqual(docEl.dataset.palette, undefined);
}}

// 2) Runtime API + popover interaction
const docListeners = {{}};
const makeBtn = (pid) => {{
  const attrs = {{}};
  const listeners = {{}};
  return {{
    dataset: {{ paletteOption: pid }},
    classList: makeClassList(),
    attrs,
    setAttribute: (k, v) => {{ attrs[k] = String(v); }},
    getAttribute: (k) => attrs[k],
    addEventListener: (t, fn) => {{ (listeners[t] = listeners[t] || []).push(fn); }},
    trigger: (t, ev) => (listeners[t] || []).forEach(fn => fn(ev || {{ stopPropagation() {{}} }})),
  }};
}};
const optionBtns = ['forest', 'parchment', 'mist', 'plum', 'crisp'].map(makeBtn);
const popAttrs = {{}};
const pop = {{
  hidden: true,
  classList: makeClassList(),
  getBoundingClientRect: () => ({{ left: 100 }}),
}};
let focused = false;
const toggleListeners = {{}};
const toggle = {{
  attrs: {{}},
  setAttribute: (k, v) => {{ toggle.attrs[k] = String(v); }},
  getAttribute: (k) => toggle.attrs[k],
  focus: () => {{ focused = true; }},
  addEventListener: (t, fn) => {{ (toggleListeners[t] = toggleListeners[t] || []).push(fn); }},
  trigger: (t, ev) => (toggleListeners[t] || []).forEach(fn => fn(ev || {{ stopPropagation() {{}} }})),
}};
const ctrl = {{
  querySelector: sel => sel === '[data-palette-popover]' ? pop : (sel === '[data-palette-toggle]' ? toggle : null),
  querySelectorAll: sel => sel === '[data-palette-option]' ? optionBtns : [],
}};
const docEl = {{ dataset: {{}} }};
const storage = makeStorage();
const ctx = {{
  window: {{}},
  localStorage: storage,
  document: {{
    documentElement: docEl,
    querySelectorAll: sel => {{
      if (sel === '[data-palette-option]') return optionBtns;
      if (sel === '[data-palette-control]') return [ctrl];
      return [];
    }},
    addEventListener: (t, fn) => {{ (docListeners[t] = docListeners[t] || []).push(fn); }},
  }},
}};
vm.runInNewContext({json.dumps(helper_match.group(1))} + '\\n' + {json.dumps(dom_match.group(1))}, ctx);

// Check SWIPE_PALETTES contract
const palettes = JSON.parse(JSON.stringify(ctx.window.SWIPE_PALETTES));
assert.strictEqual(palettes.length, 5);
assert.deepStrictEqual(palettes.map(p => p.id), ['forest', 'parchment', 'mist', 'plum', 'crisp']);
for (const p of palettes) {{
  assert.deepStrictEqual(Object.keys(p).sort(), ['darkSwatch', 'id', 'label', 'lightSwatch']);
  assert.match(p.lightSwatch, /^#[0-9A-Fa-f]{{6}}$/);
  assert.match(p.darkSwatch, /^#[0-9A-Fa-f]{{6}}$/);
}}

// Default state
assert.strictEqual(ctx.window.getSwipePalette(), 'forest');
assert.strictEqual(docEl.dataset.palette, 'forest');
assert.strictEqual(optionBtns[0].attrs['aria-pressed'], 'true');
assert.strictEqual(optionBtns[0].classList.contains('active'), true);

// Apply valid palette
assert.strictEqual(ctx.window.applySwipePalette('mist'), 'mist');
assert.strictEqual(docEl.dataset.palette, 'mist');
assert.strictEqual(storage._dump()['swipe-review:palette'], 'mist');
assert.strictEqual(ctx.window.getSwipePalette(), 'mist');
assert.strictEqual(optionBtns[2].attrs['aria-pressed'], 'true');
assert.strictEqual(optionBtns[2].classList.contains('active'), true);
assert.strictEqual(optionBtns[0].attrs['aria-pressed'], 'false');

// Apply invalid palette -> falls back to forest
assert.strictEqual(ctx.window.applySwipePalette('invalid'), 'forest');
assert.strictEqual(docEl.dataset.palette, 'forest');
assert.strictEqual(storage._dump()['swipe-review:palette'], 'forest');

// Popover toggle open + option click closes & returns focus
focused = false;
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
assert.strictEqual(toggle.attrs['aria-expanded'], 'true');
optionBtns[3].trigger('click'); // plum
assert.strictEqual(docEl.dataset.palette, 'plum');
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');
assert.strictEqual(focused, true);

// Popover open + Escape closes & returns focus
focused = false;
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
(docListeners.keydown || []).forEach(fn => fn({{ key: 'Escape' }}));
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');
assert.strictEqual(focused, true);

// Popover open + outside click closes
toggle.trigger('click');
assert.strictEqual(pop.hidden, false);
(docListeners.click || []).forEach(fn => fn({{ target: {{ closest: () => null }} }}));
assert.strictEqual(pop.hidden, true);
assert.strictEqual(toggle.attrs['aria-expanded'], 'false');

// Verify getSwipePalette reads validated localStorage if dataset.palette is unset/invalid
docEl.dataset.palette = 'bogus';
storage.setItem('swipe-review:palette', 'crisp');
assert.strictEqual(ctx.window.getSwipePalette(), 'crisp');
storage.setItem('swipe-review:palette', 'also-bogus');
assert.strictEqual(ctx.window.getSwipePalette(), 'forest');

console.log('OK');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = Path(tmp) / "palette_runtime.js"
            js_path.write_text(harness, encoding="utf-8")
            proc = subprocess.run([node, str(js_path)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"Palette runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_18_unified_settings_menu_and_preferences(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        # Topbar keeps only 目录, 展开全部, timer control, and single ⚙ 设置 button
        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="open-toc-btn"', topbar)
        self.assertIn('id="toggle-overview-btn"', topbar)
        self.assertIn('id="timer-control"', topbar)
        self.assertIn('id="settings-toggle-btn"', topbar)
        self.assertIn('id="settings-popover"', topbar)
        self.assertNotIn('id="sound-toggle-btn"', topbar)
        self.assertNotIn("data-theme-toggle", topbar)

        # Settings popover structure & controls across all 3 sections
        for marker in (
            'role="dialog" aria-label="偏好设置"',
            "max-height: min(76dvh, 560px);",
            "外观显示",
            "音效与专注提醒",
            "输入与学习辅助",
            'data-theme-option="light"',
            'data-theme-option="dark"',
            'id="settings-palette-grid"',
            'data-math-mode-option="typst"',
            'data-math-mode-option="latex"',
            'id="settings-show-timer-btn"',
            'role="switch"',
            'id="settings-timer-hint"',
            'data-cloze-default-option="hidden"',
            'data-cloze-default-option="revealed"',
            "swipe-review:show-timer",
            "swipe-review:cloze-default",
            "swipe-review:math-input-mode",
            "window.SWIPE_PALETTES",
            "window.applySwipePalette",
        ):
            self.assertIn(marker, out, f"Missing Issue #18 marker: {marker}")

        for pid in ("forest", "parchment", "mist", "plum", "crisp"):
            self.assertIn(f'data-palette-option="{pid}"', topbar)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        for sel in (
            ".settings-toggle-btn",
            ".settings-seg-btn",
            ".settings-palette-btn",
            ".settings-switch",
            ".settings-switch-thumb",
        ):
            self.assertIn(sel, rm_all, f"Missing reduced-motion reset for {sel}")

        # Node runtime behavior tests for new preference controllers + keydown guard
        if shutil.which("node"):
            fn_show = re.search(r"function normalizeShowTimerPref\(raw\) \{[\s\S]*?\n  \}", out)
            fn_cloze = re.search(r"function normalizeClozeDefault\(raw\) \{[\s\S]*?\n  \}", out)
            fn_sync_timer = re.search(r"function isTimerBusy\(\) \{[\s\S]*?\n  function syncTimerVisibilityUi\(\) \{[\s\S]*?\n  \}", out)
            fn_math = re.search(r"function syncMathModeOptionButtons\(mode\) \{[\s\S]*?\n  \}\n  function applyGlobalMathMode\(mode, persist = true\) \{[\s\S]*?\n  \}", out)
            fn_apply_cloze = re.search(r"function applyClozeDefault\(mode, persist = true\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_show)
            self.assertIsNotNone(fn_cloze)
            self.assertIsNotNone(fn_sync_timer)
            self.assertIsNotNone(fn_math)
            self.assertIsNotNone(fn_apply_cloze)

            harness = "\n".join([
                "const assert = require('assert');",
                "const SHOW_TIMER_KEY = 'swipe-review:show-timer';",
                "const CLOZE_DEFAULT_KEY = 'swipe-review:cloze-default';",
                "const storage = {};",
                "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
                "const makeBtn = (dataset = {}) => ({",
                "  dataset, attrs: {}, classes: new Set(), textContent: '',",
                "  classList: { toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); } },",
                "  setAttribute(k, v) { this.attrs[k] = String(v); },",
                "});",
                fn_show.group(0),
                fn_cloze.group(0),
                "assert.strictEqual(normalizeShowTimerPref(null), true);",
                "assert.strictEqual(normalizeShowTimerPref('true'), true);",
                "assert.strictEqual(normalizeShowTimerPref('false'), false);",
                "assert.strictEqual(normalizeShowTimerPref('off'), false);",
                "assert.strictEqual(normalizeShowTimerPref('0'), false);",
                "assert.strictEqual(normalizeClozeDefault(null), 'hidden');",
                "assert.strictEqual(normalizeClozeDefault('revealed'), 'revealed');",
                "assert.strictEqual(normalizeClozeDefault('bad'), 'hidden');",
                # Timer visibility controller
                "let showTimerPref = true;",
                "let timerState = { status: 'idle' };",
                "const timerControl = { hidden: false };",
                "let timerClosed = 0;",
                "const closeTimerPopover = () => { timerClosed += 1; };",
                "const settingsShowTimerBtn = makeBtn(); settingsShowTimerBtn.classList._s = settingsShowTimerBtn.classes;",
                "const settingsTimerHint = { hidden: true, textContent: '' };",
                fn_sync_timer.group(0),
                "showTimerPref = false; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, true);",
                "assert.strictEqual(timerClosed, 1);",
                "assert.strictEqual(settingsShowTimerBtn.attrs['aria-checked'], 'false');",
                "assert.strictEqual(settingsTimerHint.hidden, true);",
                "timerState.status = 'running'; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, false, 'busy timer stays visible even when pref is off');",
                "assert.strictEqual(settingsTimerHint.hidden, false);",
                "assert.match(settingsTimerHint.textContent, /计时中/);",
                "timerState.status = 'idle'; syncTimerVisibilityUi();",
                "assert.strictEqual(timerControl.hidden, true, 'idle timer hides once reset');",
                "assert.strictEqual(settingsTimerHint.hidden, true);",
                # Global math input mode sync respects per-card override
                "let savedMath = 'typst';",
                "const setPreferredMathMode = m => { savedMath = m; };",
                "const mathModeOptionBtns = [makeBtn({ mathModeOption: 'typst' }), makeBtn({ mathModeOption: 'latex' })];",
                "mathModeOptionBtns.forEach(b => { b.classList._s = b.classes; });",
                "const applied = {};",
                "const state = { modes: { ex2: 'image' } };",
                "const exCards = [",
                "  { dataset: { exId: 'ex1' }, _applyAnswerMode: m => { applied.ex1 = m; } },",
                "  { dataset: { exId: 'ex2' }, _applyAnswerMode: m => { applied.ex2 = m; } },",
                "];",
                fn_math.group(0),
                "applyGlobalMathMode('latex', true);",
                "assert.strictEqual(savedMath, 'latex');",
                "assert.strictEqual(applied.ex1, 'latex');",
                "assert.strictEqual(applied.ex2, undefined, 'manual per-card override must not be clobbered');",
                "assert.strictEqual(mathModeOptionBtns[1].attrs['aria-pressed'], 'true');",
                "assert.strictEqual(mathModeOptionBtns[0].attrs['aria-pressed'], 'false');",
                # Default cloze mode sync + persistence
                "const chips = [{ dataset: { revealed: 'false' } }, { dataset: { revealed: 'false' } }];",
                "const toggles = [{ dataset: { revealedAll: 'false' }, textContent: '揭晓全部挖空' }];",
                "const clozeDefaultBtns = [makeBtn({ clozeDefaultOption: 'hidden' }), makeBtn({ clozeDefaultOption: 'revealed' })];",
                "clozeDefaultBtns.forEach(b => { b.classList._s = b.classes; });",
                "const document = { querySelectorAll: sel => sel === '.cloze-chip' ? chips : (sel === '.card-cloze-toggle' ? toggles : []) };",
                fn_apply_cloze.group(0),
                "applyClozeDefault('revealed', true);",
                "assert.strictEqual(storage[CLOZE_DEFAULT_KEY], 'revealed');",
                "assert.deepStrictEqual(chips.map(c => c.dataset.revealed), ['true', 'true']);",
                "assert.strictEqual(toggles[0].dataset.revealedAll, 'true');",
                "assert.strictEqual(toggles[0].textContent, '重新遮罩挖空');",
                "assert.strictEqual(clozeDefaultBtns[1].attrs['aria-pressed'], 'true');",
                "applyClozeDefault('hidden', true);",
                "assert.strictEqual(storage[CLOZE_DEFAULT_KEY], 'hidden');",
                "assert.deepStrictEqual(chips.map(c => c.dataset.revealed), ['false', 'false']);",
                "assert.strictEqual(toggles[0].textContent, '揭晓全部挖空');",
                "console.log('Issue #18 unified settings checks passed');",
            ])
            proc = run_node_script(harness, "settings_issue18_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #18 settings test failed:\n{proc.stdout}\n{proc.stderr}")

        # Verify keydown guard blocks Arrow/Space when #settings-popover or #timer-popover is open/focused
        self.assertIn("settingsPopover && (!settingsPopover.hidden || settingsPopover.contains(document.activeElement))", out)
        self.assertIn("timerPopover && (!timerPopover.hidden || timerPopover.contains(document.activeElement))", out)

    def test_issue_21_about_panel_brand_icon_and_runtime(self) -> None:
        ver = study.SKILL_VERSION
        day_data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        pages = {
            "day-swipe": swipe.render_day_swipe_html(day_data),
            "day": study.build_html("day", study.SCHEMAS["day"]),
            "knowledge": study.build_html("knowledge", study.SCHEMAS["knowledge"]),
            "plan": study.build_html("plan", study.SCHEMAS["plan"]),
            "errors": study.build_html("errors", study.SCHEMAS["errors"]),
        }
        for kind, out in pages.items():
            check_inline_js(out)
            for marker in (
                f'<meta name="generator" content="Swipe-Review/{ver}">',
                'id="about-modal"',
                'id="about-modal-backdrop"',
                'data-about-open',
                'id="about-copy-env-btn"',
                "sr-brand-icon",
                "sr-brand-icon-badge",
                "https://github.com/MinzeKoi/Swipe-Review",
                "https://github.com/MinzeKoi/Swipe-Review/issues/new",
                "MinzeKoi",
                "yoli-mi/good-learning",
                "MIT License",
                f"v{ver}",
                "window.SWIPE_META",
                "window.openSwipeAbout",
                "window.closeSwipeAbout",
                "window.isSwipeAboutOpen",
            ):
                self.assertIn(marker, out, f"{kind} missing Issue #21 marker: {marker}")

        swipe_html = pages["day-swipe"]
        topbar = swipe_html.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        brand_span = topbar.split('<span class="topbar-brand">', 1)[1].split("</span></span>", 1)[0]
        self.assertIn("sr-brand-icon", brand_span)
        # Issue #28: About button sits in the outer topbar, outside #settings-popover
        settings_pop = topbar.split('id="settings-popover"', 1)[1].split('id="topbar-about-btn"', 1)[0]
        self.assertNotIn('id="settings-about-btn"', settings_pop)
        self.assertIn('id="topbar-about-btn"', topbar)
        self.assertIn(f"v{ver}", topbar.split('id="topbar-about-btn"', 1)[1])
        self.assertIn("isSwipeAboutOpen", swipe_html)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in swipe_html.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        for sel in (
            ".about-topbar-btn",
            ".about-toggle-btn",
            ".about-modal-backdrop",
            ".about-modal",
            ".about-modal-close",
            ".about-action-btn",
            ".about-issue-recopy-btn",
        ):
            self.assertIn(sel, rm_all, f"Missing reduced-motion reset for {sel}")

        if shutil.which("node"):
            about_fn = re.search(
                r"const aboutModal = document\.getElementById\('about-modal'\);[\s\S]*?if \(aboutRecopyIssueBtn\) \{[\s\S]*?\n      \}",
                swipe_html,
            )
            esc_snippet = re.search(
                r"document\.addEventListener\('keydown', ev => \{\s*if \(ev\.key === 'Escape' && !ev\.defaultPrevented && window\.isSwipeAboutOpen\(\)\)[\s\S]*?\n      \}\);",
                swipe_html,
            )
            self.assertIsNotNone(about_fn)
            self.assertIsNotNone(esc_snippet)
            harness = "\n".join([
                "const assert = require('assert');",
                "const listeners = {};",
                "let focused = null;",
                "let copied = null;",
                "const closeBtn = { focus() { focused = 'closeBtn'; } };",
                "const triggerBtn = { dataset: {}, focus() { focused = 'triggerBtn'; }, addEventListener() {} };",
                "const mockAboutModal = { hidden: true, querySelector: sel => sel === '[data-about-close]' ? closeBtn : null };",
                "const mockAboutBackdrop = { hidden: true, addEventListener(t, fn) { listeners.backdrop = fn; } };",
                "const mockAboutCopyBtn = { addEventListener(t, fn) { listeners.copy = fn; } };",
                "const mockAboutCopyIssueBtn = { addEventListener(t, fn) { listeners.copyIssue = fn; } };",
                "const mockAboutIssuePreview = { hidden: true, scrollIntoView() {} };",
                "const mockAboutIssueTextarea = { value: '' };",
                "const mockAboutRecopyIssueBtn = { addEventListener(t, fn) { listeners.recopyIssue = fn; } };",
                "const document = {",
                "  activeElement: triggerBtn,",
                "  documentElement: { dataset: { theme: 'dark', palette: 'mist' } },",
                "  getElementById: id => ({",
                "    'about-modal': mockAboutModal,",
                "    'about-modal-backdrop': mockAboutBackdrop,",
                "    'about-copy-env-btn': mockAboutCopyBtn,",
                "    'about-copy-issue-prompt-btn': mockAboutCopyIssueBtn,",
                "    'about-issue-preview': mockAboutIssuePreview,",
                "    'about-issue-prompt-textarea': mockAboutIssueTextarea,",
                "    'about-recopy-issue-prompt-btn': mockAboutRecopyIssueBtn,",
                "  }[id] || null),",
                "  querySelectorAll: () => [],",
                "  addEventListener(t, fn) { listeners[t] = fn; },",
                "};",
                "const window = {",
                "  SWIPE_META: { version: '1.1.0', docKind: 'day-swipe', docKindLabel: '每日卡片流课程', repoUrl: 'https://github.com/MinzeKoi/Swipe-Review' },",
                "  getSwipePalette: () => 'mist',",
                "  getSwipeCurrentCardContext: () => ({ index: 4, total: 14, kind: '例题', title: '例题 1：分界点处的双侧极限' }),",
                "  innerWidth: 1280, innerHeight: 800,",
                "};",
                "const navigator = { language: 'zh-CN', userAgent: 'TestBrowser/1.0' };",
                "const location = { protocol: 'file:', href: 'file:///home/secret-user/private/lesson.html' };",
                "const closePalettePopovers = () => {};",
                "const copyText = txt => { copied = txt; };",
                about_fn.group(0),
                esc_snippet.group(0),
                "assert.strictEqual(window.isSwipeAboutOpen(), false);",
                "window.openSwipeAbout(triggerBtn);",
                "assert.strictEqual(aboutModal.hidden, false);",
                "assert.strictEqual(aboutBackdrop.hidden, false);",
                "assert.strictEqual(focused, 'closeBtn');",
                "assert.strictEqual(window.isSwipeAboutOpen(), true);",
                "listeners.copy({ stopPropagation() {} });",
                "assert.ok(copied.includes('v1.1.0'));",
                "assert.ok(copied.includes('每日卡片流课程'));",
                "assert.ok(copied.includes('dark / mist'));",
                "assert.ok(copied.includes('file:'));",
                "assert.ok(!copied.includes('secret-user'), 'diagnostic copy must not leak local file path');",
                "assert.ok(!copied.includes('private/lesson.html'));",
                # Escape closes modal & restores focus
                "listeners.keydown({ key: 'Escape', defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } });",
                "assert.strictEqual(aboutModal.hidden, true);",
                "assert.strictEqual(aboutBackdrop.hidden, true);",
                "assert.strictEqual(focused, 'triggerBtn');",
                "console.log('Issue #21 about panel runtime checks passed');",
            ])
            proc = run_node_script(harness, "about_issue21_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #21 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_24_preferences_defaults_and_feedback_diff(self) -> None:
        # 1. Normalization & safety guards
        self.assertEqual(study._normalize_preferences(None), study.DEFAULT_PREFERENCES)
        self.assertEqual(study._normalize_preferences("bad"), study.DEFAULT_PREFERENCES)
        norm = study._normalize_preferences({
            "theme": "dark",
            "palette": "parchment",
            "sound": "off",
            "sound_volume": 240,
            "idle_remind_min": 5,
            "sound_presets": {"nav": "paper", "tap": "invalid", "idle": "radar"},
            "math_input_mode": "latex",
            "show_timer": "false",
            "cloze_default": "revealed",
            "unknown": "ignored",
        })
        self.assertEqual(norm["theme"], "dark")
        self.assertEqual(norm["palette"], "parchment")
        self.assertFalse(norm["sound"])
        self.assertEqual(norm["sound_volume"], 200)
        self.assertEqual(norm["idle_remind_min"], 5)
        self.assertEqual(norm["sound_presets"], {"nav": "paper", "success": "default", "tap": "default", "idle": "radar"})
        self.assertEqual(norm["math_input_mode"], "latex")
        self.assertFalse(norm["show_timer"])
        self.assertEqual(norm["cloze_default"], "revealed")
        self.assertNotIn("unknown", norm)

        zero_vol = study._normalize_preferences({"sound": True, "sound_volume": 0})
        self.assertEqual(zero_vol["sound_volume"], 0)
        self.assertFalse(zero_vol["sound"])

        # 2. Rendered HTML embeds SWIPE_PAGE_DEFAULTS & wires preference init + feedback diff
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out_default = swipe.render_day_swipe_html(data)
        check_inline_js(out_default)

        custom_data = dict(data)
        custom_data["preferences"] = {
            "theme": "dark",
            "palette": "mist",
            "sound": False,
            "sound_volume": 40,
            "idle_remind_min": 10,
            "sound_presets": {"nav": "marimba", "tap": "mech"},
            "math_input_mode": "latex",
            "show_timer": False,
            "cloze_default": "revealed",
        }
        out_custom = swipe.render_day_swipe_html(custom_data)
        check_inline_js(out_custom)
        self.assertIn('"palette": "mist"', out_custom)
        self.assertIn('"sound_volume": 40', out_custom)
        self.assertIn('"math_input_mode": "latex"', out_custom)
        self.assertIn("window.__SWIPE_INITIAL_THEME = initialTheme;", out_custom)
        self.assertIn("else if (saved === 'on') enabled = true;", out_custom)
        self.assertIn("window.buildSwipePreferenceDiff(curPrefs)", out_custom)
        self.assertIn("getRawVolumePct: () => Math.round(volume * 100)", out_custom)
        self.assertIn("isSoundOn: () => enabled", out_custom)

        classic_out = study.build_html("day", custom_data)
        check_inline_js(classic_out)
        self.assertIn("window.buildSwipePreferenceDiff({", classic_out)
        self.assertIn("keys: ['theme', 'palette', 'math_input_mode']", classic_out)

        # Skill instructions document the closed loop
        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        daily_md = (ROOT / "references" / "daily-study.md").read_text(encoding="utf-8")
        self.assertIn("【偏好设置变更（供下次生成默认沿用）】", skill_md)
        self.assertIn("preferences", skill_md)
        self.assertIn("【偏好设置变更（供下次生成默认沿用）】", daily_md)

        # 3. Node runtime test of the extracted buildSwipePreferenceDiff logic
        if shutil.which("node"):
            fn_norm_pal = re.search(r"function normalizeSwipePalette\(palette\) \{[\s\S]*?\n    \}", out_default)
            fn_diff = re.search(r"const SFX_CAT_LABELS = \{[\s\S]*?window\.buildSwipePreferenceDiff = function\(currentPrefs, options\) \{[\s\S]*?\n    \};", out_default)
            self.assertIsNotNone(fn_norm_pal)
            self.assertIsNotNone(fn_diff)

            harness = "\n".join([
                "const assert = require('assert');",
                f"const SWIPE_PALETTES = {json.dumps(study._palette_js_meta(), ensure_ascii=False)};",
                "const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);",
                f"const window = {{ SWIPE_PALETTES, SWIPE_PAGE_DEFAULTS: {json.dumps(study.DEFAULT_PREFERENCES, ensure_ascii=False)}, __SWIPE_INITIAL_THEME: 'light' }};",
                fn_norm_pal.group(0),
                fn_diff.group(0),
                "const basePrefs = {",
                "  theme: 'light', palette: 'forest', sound: true, sound_volume: 100,",
                "  idle_remind_min: 0, sound_presets: { nav: 'default', success: 'default', tap: 'default', idle: 'default' },",
                "  math_input_mode: 'typst', show_timer: true, cloze_default: 'hidden',",
                "};",
                # Zero diff when unchanged
                "let r = window.buildSwipePreferenceDiff(basePrefs);",
                "assert.deepStrictEqual(r.lines, []);",
                "assert.deepStrictEqual(r.sectionLines, []);",
                "assert.deepStrictEqual(r.patch, {});",
                # System dark OS with unset theme produces zero diff
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, theme: 'dark' }, { initialTheme: 'dark' });",
                "assert.deepStrictEqual(r.lines, []);",
                # Multiple changes emit Chinese summary + copy-ready JSON patch
                "const modified = {",
                "  theme: 'dark', palette: 'parchment', sound: true, sound_volume: 40,",
                "  idle_remind_min: 5, sound_presets: { nav: 'paper', success: 'default', tap: 'mech', idle: 'default' },",
                "  math_input_mode: 'latex', show_timer: false, cloze_default: 'revealed',",
                "};",
                "r = window.buildSwipePreferenceDiff(modified);",
                "assert.strictEqual(r.sectionLines[0], '【偏好设置变更（供下次生成默认沿用）】');",
                "assert.deepStrictEqual(r.patch, {",
                "  theme: 'dark', palette: 'parchment', sound_volume: 40, idle_remind_min: 5,",
                "  sound_presets: { nav: 'paper', tap: 'mech' }, math_input_mode: 'latex',",
                "  show_timer: false, cloze_default: 'revealed',",
                "});",
                "const joined = r.sectionLines.join('\\n');",
                "assert.match(joined, /明暗主题：深色/);",
                "assert.match(joined, /护眼配色：暖杏羊皮纸/);",
                "assert.match(joined, /音效音量：40%/);",
                "assert.match(joined, /久未操作提醒：5 分钟/);",
                "assert.match(joined, /翻页=纸张、按键=机械轴/);",
                "assert.match(joined, /默认公式输入：LaTeX/);",
                "assert.match(joined, /顶栏计时器：隐藏/);",
                "assert.match(joined, /默认挖空显示：默认展开/);",
                "assert.ok(r.sectionLines[r.sectionLines.length - 1].includes(JSON.stringify(r.patch)));",
                # Muting alone keeps volume out of patch
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, sound: false });",
                "assert.deepStrictEqual(r.patch, { sound: false });",
                # Volume 0% emits combined muted + volume 0 once
                "r = window.buildSwipePreferenceDiff({ ...basePrefs, sound: false, sound_volume: 0 });",
                "assert.deepStrictEqual(r.patch, { sound: false, sound_volume: 0 });",
                "assert.strictEqual(r.lines.length, 1);",
                "assert.match(r.lines[0], /0% \\/ 静音/);",
                # Next generated HTML with matching defaults emits zero diff
                "r = window.buildSwipePreferenceDiff(modified, { baseDefaults: { ...basePrefs, ...modified } });",
                "assert.deepStrictEqual(r.sectionLines, []);",
                # Classic day subset keys filter out unsupported fields
                "r = window.buildSwipePreferenceDiff(modified, { keys: ['theme', 'palette', 'math_input_mode'] });",
                "assert.deepStrictEqual(r.patch, { theme: 'dark', palette: 'parchment', math_input_mode: 'latex' });",
                "console.log('Issue #24 preference diff checks passed');",
            ])
            proc = run_node_script(harness, "prefs_issue24_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #24 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_25_fullscreen_button_and_fallback_mode(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        self.assertIn('id="fullscreen-toggle-btn"', topbar)
        self.assertIn('aria-pressed="false"', topbar)
        self.assertIn('class="fs-icon fs-icon-enter"', topbar)
        self.assertIn('class="fs-icon fs-icon-exit"', topbar)
        self.assertIn('id="fs-btn-label">全屏</span>', topbar)

        for marker in (
            'id="focus-exit-pill"',
            'id="focus-prev-btn"',
            'id="focus-next-btn"',
            'id="focus-exit-btn"',
            'id="fs-fallback-toast"',
            "html.swipe-focus-mode body:not(.overview-mode)",
            "html.swipe-focus-mode body:not(.overview-mode) .focus-exit-pill",
            ".fs-btn-label { display: none; }",
            "window.SwipeFullscreen = {",
            "focusPrevBtn.disabled = currentIdx === 0",
            "focusNextBtn.disabled = currentIdx >= total - 1",
            "(ev.key === 'f' || ev.key === 'F') && !ev.ctrlKey && !ev.metaKey && !ev.altKey",
            "isFallbackFullscreen",
        ):
            self.assertIn(marker, out, f"Missing Issue #25 marker: {marker}")

        # Landscape button must stay visible even when native Fullscreen API is unavailable
        self.assertNotIn("if (zenFsBtn && !canZenFullscreen) zenFsBtn.hidden = true;", out)

        rm_all = "\n".join(
            part.split("}\n}", 1)[0]
            for part in out.split("@media (prefers-reduced-motion: reduce)")[1:]
        )
        self.assertIn(".fullscreen-toggle-btn", rm_all)

        # Node runtime checks for native fullscreen + unsupported/rejected/silent fallback paths
        if shutil.which("node"):
            ctrl = re.search(
                r"let userExitedZen = false;[\s\S]*?document\.addEventListener\('fullscreenchange'",
                out,
            )
            self.assertIsNotNone(ctrl)
            ctrl_body = ctrl.group(0).rsplit("document.addEventListener('fullscreenchange'", 1)[0]

            harness = "\n".join([
                "const assert = require('assert');",
                "function makeEl() {",
                "  const classes = new Set();",
                "  const attrs = {};",
                "  const listeners = {};",
                "  return {",
                "    textContent: '', hidden: false, attrs, classes,",
                "    classList: {",
                "      add: c => classes.add(c),",
                "      remove: c => classes.delete(c),",
                "      contains: c => classes.has(c),",
                "      toggle: (c, f) => { if (f === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); } else if (f) classes.add(c); else classes.delete(c); },",
                "    },",
                "    setAttribute: (k, v) => { attrs[k] = String(v); },",
                "    addEventListener: (k, fn) => { listeners[k] = fn; },",
                "  };",
                "}",
                "async function runScenario(opts) {",
                "  const root = makeEl();",
                "  const fsToggleBtn = makeEl();",
                "  const fsBtnLabel = makeEl();",
                "  const zenFsBtn = makeEl();",
                "  const zenToggleBtn = makeEl();",
                "  const zenPrevBtn = null, zenNextBtn = null, focusPrevBtn = null, focusNextBtn = null, focusExitBtn = null;",
                "  const fsFallbackToast = makeEl(); fsFallbackToast.hidden = true;",
                "  let closed = 0;",
                "  const closeSettingsPopover = () => { closed += 1; };",
                "  const closeTimerPopover = () => { closed += 1; };",
                "  const isOverview = false, currentIdx = 0, total = 2;",
                "  const centerCard = () => {};",
                "  const requestAnimationFrame = fn => fn();",
                "  const landscapeMq = { matches: Boolean(opts.landscape) };",
                "  const canNativeFullscreen = Boolean(opts.canNative);",
                "  const doc = {",
                "    documentElement: root,",
                "    fullscreenElement: null,",
                "    webkitFullscreenElement: null,",
                "    exitFullscreen: async () => { doc.fullscreenElement = null; },",
                "  };",
                "  root.requestFullscreen = opts.requestFn ? () => opts.requestFn(doc) : undefined;",
                "  const document = doc;",
                "  const window = {};",
                ctrl_body,
                "  await enterFullscreen();",
                "  const afterEnter = {",
                "    native: isZenFullscreen(),",
                "    fallback: isFallbackFullscreen,",
                "    any: isAnyFullscreen(),",
                "    focusClass: root.classList.contains('swipe-focus-mode'),",
                "    zenClass: root.classList.contains('landscape-zen'),",
                "    toastHidden: fsFallbackToast.hidden,",
                "    label: fsBtnLabel.textContent,",
                "    pressed: fsToggleBtn.attrs['aria-pressed'],",
                "    zenPressed: zenFsBtn.attrs['aria-pressed'],",
                "    zenGlyph: zenFsBtn.textContent,",
                "    closed,",
                "  };",
                "  await exitFullscreen();",
                "  const afterExit = {",
                "    any: isAnyFullscreen(),",
                "    focusClass: root.classList.contains('swipe-focus-mode'),",
                "    toastHidden: fsFallbackToast.hidden,",
                "    label: fsBtnLabel.textContent,",
                "    pressed: fsToggleBtn.attrs['aria-pressed'],",
                "    zenPressed: zenFsBtn.attrs['aria-pressed'],",
                "    zenGlyph: zenFsBtn.textContent,",
                "  };",
                "  return { afterEnter, afterExit };",
                "}",
                "(async () => {",
                "  // Case 1: Unsupported native API (e.g. iOS Safari) -> fallback + toast + portrait supported",
                "  let res = await runScenario({ canNative: false, landscape: false });",
                "  assert.strictEqual(res.afterEnter.native, false);",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterEnter.pressed, 'true');",
                "  assert.strictEqual(res.afterEnter.zenPressed, 'true');",
                "  assert.strictEqual(res.afterEnter.zenGlyph, '⤢');",
                "  assert.strictEqual(res.afterEnter.closed, 2);",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.focusClass, false);",
                "  assert.strictEqual(res.afterExit.toastHidden, true);",
                "  assert.strictEqual(res.afterExit.label, '全屏');",
                "  assert.strictEqual(res.afterExit.pressed, 'false');",
                "  assert.strictEqual(res.afterExit.zenGlyph, '⛶');",
                "  // Case 2: Native API throws/rejects (sandboxed iframe) -> graceful fallback",
                "  res = await runScenario({ canNative: true, requestFn: async () => { throw new Error('NotAllowedError'); } });",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  // Case 3: Native API resolves silently without entering fullscreen -> fallback",
                "  res = await runScenario({ canNative: true, requestFn: async () => {} });",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  // Case 4: Native API succeeds -> no fallback class, no fallback toast, synced labels",
                "  res = await runScenario({ canNative: true, requestFn: async (d) => { d.fullscreenElement = d.documentElement; } });",
                "  assert.strictEqual(res.afterEnter.native, true);",
                "  assert.strictEqual(res.afterEnter.fallback, false);",
                "  assert.strictEqual(res.afterEnter.focusClass, false);",
                "  assert.strictEqual(res.afterEnter.toastHidden, true);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterEnter.pressed, 'true');",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.label, '全屏');",
                "  assert.strictEqual(res.afterExit.pressed, 'false');",
                "  // Case 5: Native API hangs indefinitely (embedded webview) -> timeout fallback + no hang",
                "  res = await runScenario({ canNative: true, requestFn: () => new Promise(() => {}) });",
                "  assert.strictEqual(res.afterEnter.native, false);",
                "  assert.strictEqual(res.afterEnter.fallback, true);",
                "  assert.strictEqual(res.afterEnter.focusClass, true);",
                "  assert.strictEqual(res.afterEnter.toastHidden, false);",
                "  assert.strictEqual(res.afterEnter.label, '退出全屏');",
                "  assert.strictEqual(res.afterExit.any, false);",
                "  assert.strictEqual(res.afterExit.focusClass, false);",
                "  console.log('Issue #25 fullscreen controller checks passed');",
                "})().catch(err => { console.error(err); process.exit(1); });",
            ])
            proc = run_node_script(harness, "fullscreen_issue25_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #25 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_28_outer_about_and_agent_issue_prompt(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        topbar = out.split('<header class="swipe-topbar">', 1)[1].split("</header>", 1)[0]
        settings_pop = topbar.split('id="settings-popover"', 1)[1].split('id="topbar-about-btn"', 1)[0]
        self.assertIn('id="topbar-about-btn"', topbar)
        self.assertNotIn('id="settings-about-btn"', settings_pop)
        self.assertIn('id="about-copy-issue-prompt-btn"', out)
        self.assertIn("复制报告 Bug 或功能建议的提示词", out)
        self.assertIn('id="about-issue-preview"', out)
        self.assertIn('id="about-issue-prompt-textarea"', out)
        self.assertIn('id="about-recopy-issue-prompt-btn"', out)
        self.assertNotIn(">提交 Issue</a>", out)
        self.assertIn("window.getSwipeCurrentCardContext", out)
        self.assertIn("window.buildSwipeIssuePrompt", out)

        if shutil.which("node"):
            about_fn = re.search(
                r"const aboutModal = document\.getElementById\('about-modal'\);[\s\S]*?if \(aboutRecopyIssueBtn\) \{[\s\S]*?\n      \}",
                out,
            )
            self.assertIsNotNone(about_fn)
            harness = "\n".join([
                "const assert = require('assert');",
                "const listeners = {};",
                "let copied = '';",
                "const mockAboutModal = { hidden: true, querySelector: () => null };",
                "const mockAboutBackdrop = { hidden: true, addEventListener() {} };",
                "const mockAboutCopyIssueBtn = { addEventListener(t, fn) { listeners.copyIssue = fn; } };",
                "const mockAboutIssuePreview = { hidden: true, scrollIntoView() {} };",
                "const mockAboutIssueTextarea = { value: '' };",
                "const mockAboutRecopyIssueBtn = { addEventListener(t, fn) { listeners.recopy = fn; } };",
                "const document = {",
                "  activeElement: null,",
                "  documentElement: { dataset: { theme: 'light', palette: 'forest' } },",
                "  getElementById: id => ({",
                "    'about-modal': mockAboutModal,",
                "    'about-modal-backdrop': mockAboutBackdrop,",
                "    'about-copy-issue-prompt-btn': mockAboutCopyIssueBtn,",
                "    'about-issue-preview': mockAboutIssuePreview,",
                "    'about-issue-prompt-textarea': mockAboutIssueTextarea,",
                "    'about-recopy-issue-prompt-btn': mockAboutRecopyIssueBtn,",
                "  }[id] || null),",
                "  querySelectorAll: () => [],",
                "  addEventListener() {},",
                "};",
                "const window = {",
                f"  SWIPE_META: {{ version: '{study.SKILL_VERSION}', docKind: 'day-swipe', docKindLabel: '每日卡片流课程', repoUrl: 'https://github.com/MinzeKoi/Swipe-Review' }},",
                "  getSwipePalette: () => 'forest',",
                "  getSwipeCurrentCardContext: () => ({ index: 7, total: 14, kind: '例题', title: '例题 1：分界点处的双侧极限' }),",
                "  innerWidth: 1440, innerHeight: 900,",
                "};",
                "const navigator = { language: 'zh-CN', userAgent: 'TestAgent/1.0' };",
                "const location = { protocol: 'file:', href: 'file:///home/secret-user/private.html' };",
                "const closePalettePopovers = () => {};",
                "const copyText = txt => { copied = txt; };",
                about_fn.group(0),
                "listeners.copyIssue({ stopPropagation() {} });",
                "assert.strictEqual(mockAboutIssuePreview.hidden, false);",
                "assert.strictEqual(mockAboutIssueTextarea.value, copied);",
                "assert.ok(copied.startsWith('【请在此处补充你的 Bug 现象或功能建议'));",
                "assert.ok(copied.includes('截图'));",
                "assert.ok(copied.includes('https://github.com/MinzeKoi/Swipe-Review'));",
                f"assert.ok(copied.includes('v{study.SKILL_VERSION}'));",
                "assert.ok(copied.includes('第 7/14 张｜例题 1：分界点处的双侧极限'));",
                "assert.ok(copied.includes('`bug`') && copied.includes('`enhancement`'));",
                "assert.ok(!copied.includes('secret-user'));",
                # User edit preserved on recopy
                "mockAboutIssueTextarea.value = '用户补充内容\\n' + copied;",
                "listeners.recopy({ stopPropagation() {} });",
                "assert.ok(copied.startsWith('用户补充内容'));",
                # Closing hides preview so next open refreshes context
                "mockAboutModal.hidden = false; window.closeSwipeAbout();",
                "assert.strictEqual(mockAboutIssuePreview.hidden, true);",
                "console.log('Issue #28 outer about & issue prompt checks passed');",
            ])
            proc = run_node_script(harness, "issue28_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #28 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_issue_29_no_settings_badge_dot(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        self.assertNotIn("has-idle-remind", out)
        self.assertNotIn(".settings-toggle-btn.has-idle-remind::after", out)

    def test_issue_30_and_31_skill_guidelines_and_example_upgrades(self) -> None:
        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        daily_md = (ROOT / "references" / "daily-study.md").read_text(encoding="utf-8")
        export_md = (ROOT / "references" / "html-export.md").read_text(encoding="utf-8")
        # Issue #30: linked trend chart & SVG anti-overlap guidelines
        self.assertIn("实时联动趋势", skill_md)
        self.assertIn("示意图 + 实时联动趋势图", daily_md)
        self.assertIn("viewBox", daily_md)
        self.assertIn("实时联动趋势", export_md)
        # Issue #31: mandatory diagrams on graphical examples
        self.assertIn("必须绘制清晰的主题自适应内联 SVG 示意图", skill_md)
        self.assertIn("图形相关例题必须配图", daily_md)
        self.assertIn("solution_diagram", daily_md)
        self.assertIn("必须配图", export_md)

        # Example lesson upgraded: E1 has diagram + widget has synced guide lines
        ex = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        e1 = ex["units"][0]["examples"][0]
        self.assertIn("diagram", e1)
        self.assertTrue(e1["diagram"].get("default_open"))
        self.assertIn("<svg", e1["diagram"]["svg"])
        widget_html = ex["units"][0]["widgets"][0]["html"]
        self.assertIn("id='w-guide-v'", widget_html)
        self.assertIn("id='w-guide-h'", widget_html)
        self.assertIn("id='w-pt-label'", widget_html)
        self.assertEqual(lint_study.lint_json_data(ex), [])

    def test_issue_32_custom_idle_duration_and_continuous_ringing(self) -> None:
        # 1. Python _normalize_preferences supports custom duration (min/sec) & continuous ringing
        norm_min = study._normalize_preferences({"idle_remind_min": 7, "idle_remind_continuous": True})
        self.assertEqual(norm_min["idle_remind_min"], 7)
        self.assertEqual(norm_min["idle_remind_sec"], 420)
        self.assertTrue(norm_min["idle_remind_continuous"])

        norm_frac = study._normalize_preferences({"idle_remind_min": 0.5})
        self.assertEqual(norm_frac["idle_remind_sec"], 30)
        self.assertEqual(norm_frac["idle_remind_min"], 0.5)

        norm_sec = study._normalize_preferences({"idle_remind_sec": 45, "idle_remind_min": 5, "idle_remind_continuous": "on"})
        self.assertEqual(norm_sec["idle_remind_sec"], 45)
        self.assertTrue(norm_sec["idle_remind_continuous"])

        norm_low = study._normalize_preferences({"idle_remind_sec": 2})
        self.assertEqual(norm_low["idle_remind_sec"], 10)
        norm_high = study._normalize_preferences({"idle_remind_sec": 9999})
        self.assertEqual(norm_high["idle_remind_sec"], 3600)

        # 2. Node runtime checks: preference diff + continuous ringing stop-on-interaction
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)
        if shutil.which("node"):
            fn_norm_pal = re.search(r"function normalizeSwipePalette\(palette\) \{[\s\S]*?\n    \}", out)
            fn_diff = re.search(r"const SFX_CAT_LABELS = \{[\s\S]*?window\.buildSwipePreferenceDiff = function\(currentPrefs, options\) \{[\s\S]*?\n    \};", out)
            fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
            fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
            fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
            fn_ex_mode = re.search(r"function normalizeIdleExerciseMode\(raw\) \{[\s\S]*?\n  \}", out)
            fn_eff_sec = re.search(r"function getEffectiveIdleSeconds\(ctx\) \{[\s\S]*?\n  \}", out)
            fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
            iife_idle = re.search(r"const IdleFocusReminder = \(\(\) => \{[\s\S]*?\n  \}\)\(\);", out)
            self.assertTrue(all([fn_norm_pal, fn_diff, fn_sec, fn_min, fn_fmt, fn_ex_mode, fn_eff_sec, fn_pause, iife_idle]))

            harness = "\n".join([
                "const assert = require('assert');",
                f"const SWIPE_PALETTES = {json.dumps(study._palette_js_meta(), ensure_ascii=False)};",
                "const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);",
                f"const window = {{ SWIPE_PALETTES, SWIPE_PAGE_DEFAULTS: {json.dumps(study.DEFAULT_PREFERENCES, ensure_ascii=False)}, __SWIPE_INITIAL_THEME: 'light' }};",
                fn_norm_pal.group(0),
                fn_diff.group(0),
                # Diff emits idle_remind_min for exact minutes, idle_remind_sec for custom seconds, and continuous flag
                "let r = window.buildSwipePreferenceDiff({ idle_remind_sec: 420, idle_remind_min: 7, idle_remind_continuous: true });",
                "assert.deepStrictEqual(r.patch, { idle_remind_min: 7, idle_remind_continuous: true });",
                "r = window.buildSwipePreferenceDiff({ idle_remind_sec: 45, idle_remind_continuous: false });",
                "assert.deepStrictEqual(r.patch, { idle_remind_sec: 45 });",
                # Continuous ringing runtime loop + stop on user interaction
                "const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';",
                "const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';",
                "const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';",
                "const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';",
                "const IDLE_REMIND_EXERCISE_MODE_KEY = 'swipe-review:idle-remind-exercise-mode';",
                "const IDLE_MIN_SEC = 10; const IDLE_MAX_SEC = 3600; const IDLE_DEFAULT_ACTIVE_SEC = 180;",
                "const IDLE_CONTINUOUS_INTERVAL_MS = 2400; const MAX_IDLE_BEEPS = 2;",
                "let nextTimerId = 1; const scheduled = new Map();",
                "const setTimeout = (fn, ms) => { const id = nextTimerId++; scheduled.set(id, { fn, ms }); return id; };",
                "const clearTimeout = id => scheduled.delete(id);",
                "const fireNext = () => { const e = scheduled.entries().next(); if (e.done) return null; const [id, v] = e.value; scheduled.delete(id); v.fn(); return v.ms; };",
                "const storage = {};",
                "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
                "const listeners = new Map();",
                "const document = { hidden: false, addEventListener(t, fn) { if (!listeners.has(t)) listeners.set(t, []); listeners.get(t).push(fn); } };",
                "const dispatch = (t, ev = {}) => (listeners.get(t) || []).forEach(fn => fn(ev));",
                "const makeCls = () => ({ _s: new Set(), toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); }, remove(n) { this._s.delete(n); } });",
                "const idleEnableSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleCustomControls = { classList: makeCls() };",
                "const idleUnitBtns = [];",
                "const idleDurationSlider = {}; const idleDurationInput = {}; const idleDurationValue = { textContent: '' };",
                "const idleContinuousSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleExerciseBtns = [];",
                "const idleReminderToast = { hidden: true, classList: makeCls(), contains: () => false };",
                "const idleReminderMsg = { textContent: '' };",
                "const idleResumeBtn = { textContent: '继续学习' };",
                "const soundToggleBtn = null; const settingsToggleBtn = null;",
                "const plays = []; let audioEnabled = true;",
                "const SwipeAudio = { isEnabled: () => audioEnabled, play: k => { if (audioEnabled) plays.push(k); } };",
                "const cards = [{ dataset: { cardId: 'c1', cardKind: 'concept' } }];",
                "let currentIdx = 0; let isOverview = false; const timerState = { status: 'idle' }; const state = { quizAnswers: {} };",
                "let onSoundButtonSync = null; let onTimerRunningChangeForIdle = null; let onIdleContextChange = null; let onIdleUserAction = null; let lastTimerRunningForIdle = false;",
                fn_sec.group(0),
                fn_min.group(0),
                fn_fmt.group(0),
                fn_ex_mode.group(0),
                fn_eff_sec.group(0),
                fn_pause.group(0),
                iife_idle.group(0),
                "IdleFocusReminder.setSeconds(45, false);",
                "IdleFocusReminder.setContinuous(true, false);",
                "assert.strictEqual(storage[IDLE_REMIND_SEC_KEY], '45');",
                "assert.strictEqual(storage[IDLE_REMIND_CONTINUOUS_KEY], 'true');",
                "assert.strictEqual(scheduled.size, 1);",
                "assert.strictEqual(scheduled.values().next().value.ms, 45000);",
                # Trigger continuous ringing: loops every 2400ms beyond MAX_IDLE_BEEPS=2
                "fireNext();",
                "assert.strictEqual(IdleFocusReminder.isRinging(), true);",
                "assert.strictEqual(idleResumeBtn.textContent, '继续学习 / 停止响铃');",
                "assert.strictEqual(idleReminderToast.classList._s.has('is-ringing'), true);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(fireNext(), 2400);",
                "assert.strictEqual(plays.length, 4);",
                # Respects global mute
                "audioEnabled = false; fireNext(); assert.strictEqual(plays.length, 4); audioEnabled = true;",
                # Card switch / user action immediately stops ringing and restarts timer
                "onIdleUserAction();",
                "assert.strictEqual(IdleFocusReminder.isRinging(), false);",
                "assert.strictEqual(idleReminderToast.hidden, true);",
                "assert.strictEqual(idleResumeBtn.textContent, '继续学习');",
                "assert.strictEqual(scheduled.size, 1);",
                "assert.strictEqual(scheduled.values().next().value.ms, 45000);",
                # Re-trigger and verify visibilitychange(hidden) stops ringing
                "fireNext(); assert.strictEqual(IdleFocusReminder.isRinging(), true);",
                "document.hidden = true; dispatch('visibilitychange');",
                "assert.strictEqual(IdleFocusReminder.isRinging(), false);",
                "assert.strictEqual(scheduled.size, 0);",
                "console.log('Issue #32 custom duration & continuous ringing checks passed');",
            ])
            proc = run_node_script(harness, "issue32_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issue #32 runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_wave1_assets_shared_modules_cleanup_and_resize_observer(self) -> None:
        from _shared import assets as shared_assets  # noqa: E402
        from _shared import math_cloze as shared_math  # noqa: E402
        from _shared import palettes as shared_palettes  # noqa: E402

        # 1. Single source of truth across render_study_html, lint_study, and _shared
        self.assertIs(study.CLOZE_SPAN_RE, shared_math.CLOZE_SPAN_RE)
        self.assertIs(lint_study.CLOZE_SPAN_RE, shared_math.CLOZE_SPAN_RE)
        self.assertIs(study._has_balanced_braces, shared_math._has_balanced_braces)
        self.assertIs(lint_study._has_balanced_braces, shared_math._has_balanced_braces)
        self.assertIs(study._preprocess_math_clozes, shared_math._preprocess_math_clozes)
        self.assertIs(lint_study._preprocess_math_clozes_for_check, shared_math._preprocess_math_clozes)
        self.assertIs(study.PALETTES, shared_palettes.PALETTES)
        self.assertEqual(study.SKILL_VERSION, shared_palettes.SKILL_VERSION)

        # Single-pass template substitution never double-replaces values containing placeholders
        rendered_tpl = shared_assets.render_template(
            "A=__A__, B=__B__",
            {"__A__": "__B__", "__B__": "DONE"},
        )
        self.assertEqual(rendered_tpl, "A=__B__, B=DONE")

        # 2. All standalone JS assets pass node --check
        node = shutil.which("node")
        if node:
            for js_file in sorted(shared_assets.ASSETS_DIR.glob("*.js")):
                proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"{js_file.name} syntax error:\n{proc.stderr}")

        # 3. Dead sound popover JS and _has_cloze are removed; ResizeObserver & shared exercise helpers are wired
        self.assertFalse(hasattr(swipe, "_has_cloze"))
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)
        errors_out = study.build_html("errors", study.SCHEMAS["errors"])
        for dead in (
            "soundControl",
            "soundToggleBtn",
            "soundPopover",
            "soundPopoverPinned",
            "setSoundPopoverOpen",
            "closeSoundPopover",
        ):
            self.assertNotIn(dead, swipe_out, f"Dead identifier {dead!r} leaked into swipe HTML")

        self.assertIn("typeof ResizeObserver === 'function' && viewport", swipe_out)
        self.assertIn("viewportObserver.observe(viewport)", swipe_out)
        for label, html_text in (("swipe", swipe_out), ("classic", classic_out), ("errors", errors_out)):
            self.assertIn("initSwipeExerciseCards(", html_text, f"Missing shared exercise wiring in {label}")
            check_inline_js(html_text)


class TestSwipeDayV12Enhancements(unittest.TestCase):
    def test_sound_and_idle_popover_row_flex_css(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        sound_row_css = out.split(".sound-popover-row {", 1)[1].split("}", 1)[0]
        self.assertIn("display: flex;", sound_row_css)
        self.assertIn("align-items: center;", sound_row_css)

        idle_row_css = out.split(".idle-reminder-row {", 1)[1].split("}", 1)[0]
        self.assertIn("display: flex;", idle_row_css)
        self.assertIn("justify-content: space-between;", idle_row_css)

    def test_cloze_default_revealed_on_math_hydrated_runtime(self) -> None:
        lesson = load_example("day-lesson.json")
        lesson["preferences"] = {"cloze_default": "revealed"}
        out = swipe.render_day_swipe_html(lesson)
        check_inline_js(out)
        self.assertIn('"cloze_default": "revealed"', out)
        self.assertIn("document.addEventListener('swipe:mathhydrated'", out)

        if not shutil.which("node"):
            return

        fn_eff = re.search(r"window\.getEffectiveClozeDefault = function\(\) \{[\s\S]*?\n    \};", out)
        fn_aria = re.search(r"function syncClozeChipAria\(chip\) \{[\s\S]*?\n    \}", out)
        fn_hyd = re.search(r"function hydrateMathClozes\(root\) \{[\s\S]*?\n    \}", out)
        fn_sync_btn = re.search(r"function syncCardClozeButton\(card\) \{[\s\S]*?\n  \}", out)
        fn_restore = re.search(r"function restoreSavedClozesOrDefault\(\) \{[\s\S]*?\n  \}", out)
        self.assertTrue(all([fn_eff, fn_aria, fn_hyd, fn_sync_btn, fn_restore]))

        harness = "\n".join([
            "const assert = require('assert');",
            "const storage = {};",
            "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
            "const window = { SWIPE_PAGE_DEFAULTS: { cloze_default: 'revealed' } };",
            fn_eff.group(0),
            fn_aria.group(0),
            fn_hyd.group(0),
            "function makeChip() {",
            "  const attrs = {};",
            "  return {",
            "    dataset: {}, attrs,",
            "    hasAttribute(k) { return k === 'data-revealed' ? ('revealed' in this.dataset) : (k in attrs); },",
            "    setAttribute(k, v) { attrs[k] = String(v); },",
            "  };",
            "}",
            "const mathChip = makeChip();",
            "const toggleBtn = { dataset: { revealedAll: 'false' }, textContent: '揭晓全部挖空', attrs: {}, setAttribute(k, v) { this.attrs[k] = String(v); } };",
            "const card = {",
            "  dataset: { cardId: 'c1' },",
            "  querySelector: sel => sel === '.card-cloze-toggle' ? toggleBtn : null,",
            "  querySelectorAll: sel => sel.includes('cloze-chip') ? [mathChip] : [],",
            "};",
            "const cards = [card];",
            "const state = { clozes: {} };",
            "let clozeDefaultPref = 'revealed';",
            "const document = { querySelectorAll: sel => sel.includes('cloze-math') ? [mathChip] : [] };",
            fn_sync_btn.group(0),
            fn_restore.group(0),
            # 1. hydrateMathClozes honors SWIPE_PAGE_DEFAULTS.cloze_default = 'revealed'
            "hydrateMathClozes(document);",
            "assert.strictEqual(mathChip.dataset.revealed, 'true');",
            "assert.strictEqual(mathChip.attrs['aria-pressed'], 'true');",
            # 2. swipe:mathhydrated handler calls restoreSavedClozesOrDefault + syncCardClozeButton
            "restoreSavedClozesOrDefault();",
            "assert.strictEqual(mathChip.dataset.revealed, 'true');",
            "assert.strictEqual(toggleBtn.dataset.revealedAll, 'true');",
            "assert.strictEqual(toggleBtn.textContent, '重新遮罩挖空');",
            "assert.strictEqual(toggleBtn.attrs['aria-pressed'], 'true');",
            # 3. Saved per-card override [false] still respected over default revealed
            "state.clozes.c1 = [false];",
            "restoreSavedClozesOrDefault();",
            "assert.strictEqual(mathChip.dataset.revealed, 'false');",
            "assert.strictEqual(toggleBtn.dataset.revealedAll, 'false');",
            "assert.strictEqual(toggleBtn.textContent, '揭晓全部挖空');",
            "console.log('OK');",
        ])
        proc = run_node_script(harness, "cloze_default_revealed_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"Cloze default runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_global_space_guard_and_clozechange_event(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        self.assertIn(
            "const SPACE_INTERACTIVE_SEL = 'button, a, summary, [role=\"button\"], [role=\"switch\"], [role=\"tab\"], .cloze-chip';",
            out,
        )
        self.assertIn("if (ae && ae.matches && ae.matches(SPACE_INTERACTIVE_SEL)) return;", out)
        self.assertIn("hiddenCloze.dispatchEvent(new CustomEvent('clozechange', { bubbles: true }));", out)
        self.assertIn("document.addEventListener('clozechange', ev => {", out)

    def test_sound_one_percent_volume_persistence_runtime(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        if not shutil.which("node"):
            return

        m = re.search(r"const SwipeAudio = \(\(\) => \{.*?\n  \}\)\(\);", out, re.S)
        self.assertIsNotNone(m)
        swipe_audio_js = m.group(0)

        harness = "\n".join([
            "const assert = require('assert');",
            "const storage = {};",
            "function bootAudio() {",
            "  const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
            "  const window = {};",
            "  const soundToggleBtn = null, soundMuteBtn = null, soundVolumeSlider = null, soundVolumeValue = null;",
            swipe_audio_js,
            "  return SwipeAudio;",
            "}",
            # Set volume to 1% -> persists as '1%' so it is unambiguous from legacy float '1' (100%)
            "const a1 = bootAudio();",
            "a1.setVolume(0.01);",
            "assert.strictEqual(storage['swipe-review:sound-volume'], '1%');",
            "assert.strictEqual(a1.getVolume(), 0.01);",
            # Reloading from storage restores 0.01 (1%), NOT 1.0 (100%)
            "const a2 = bootAudio();",
            "assert.strictEqual(a2.isEnabled(), true);",
            "assert.strictEqual(a2.getVolume(), 0.01);",
            "assert.strictEqual(a2.getRawVolumePct(), 1);",
            # Legacy bare '1' still loads as 1.0 (100%)
            "storage['swipe-review:sound-volume'] = '1';",
            "const a3 = bootAudio();",
            "assert.strictEqual(a3.getVolume(), 1.0);",
            "console.log('OK');",
        ])
        proc = run_node_script(harness, "sound_one_percent_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"1% volume persistence test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_capture_phase_sfx_fires_warn_despite_stop_propagation(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        block_m = re.search(
            r"const WARN_SFX_SELECTOR = [\s\S]*?playSfx\('tap', ev\);\n  \}\);",
            out,
        )
        self.assertIsNotNone(block_m, "Missing capture/bubble SFX click listener block")
        self.assertIn("{ capture: true }", block_m.group(0))

        if not shutil.which("node"):
            return

        harness = "\n".join([
            "const assert = require('assert');",
            "const captureListeners = [];",
            "const bubbleListeners = [];",
            "const document = {",
            "  addEventListener(type, fn, opts) {",
            "    if (type !== 'click') return;",
            "    if (opts && opts.capture) captureListeners.push(fn);",
            "    else bubbleListeners.push(fn);",
            "  },",
            "};",
            "const soundMuteBtn = null, settingsToggleBtn = null;",
            "let lastSfxEvent = null;",
            "const played = [];",
            "function playSfx(kind, ev) { played.push(kind); if (ev) lastSfxEvent = ev; }",
            block_m.group(0),
            # Simulate clicking a [data-sfx="warn"] button whose own handler calls stopPropagation()
            "const btn = {",
            "  disabled: false,",
            "  dataset: { sfx: 'warn' },",
            "  closest() { return this; },",
            "  matches() { return true; },",
            "};",
            "let stopped = false;",
            "const ev = { target: btn, stopPropagation() { stopped = true; } };",
            "captureListeners.forEach(fn => fn(ev));",
            "ev.stopPropagation();",
            "if (!stopped) bubbleListeners.forEach(fn => fn(ev));",
            "assert.deepStrictEqual(played, ['warn'], 'Capture listener must fire warn even when button calls stopPropagation()');",
            "console.log('OK');",
        ])
        proc = run_node_script(harness, "capture_sfx_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"Capture-phase SFX test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_copy_text_double_click_race_and_fallback_modal_runtime(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        fn_copy = re.search(r"function copyText\(text, btn, filename\) \{[\s\S]*?\n    \}\n    function fallbackCopy\(text, done, filename\) \{[\s\S]*?\n    \}", out)
        self.assertIsNotNone(fn_copy, "Missing copyText/fallbackCopy in rendered HTML")

        if not shutil.which("node"):
            return

        harness = "\n".join([
            "const assert = require('assert');",
            "let nextId = 1;",
            "const timers = new Map();",
            "const cleared = [];",
            "const setTimeout = (fn, ms) => { const id = nextId++; timers.set(id, { fn, ms }); return id; };",
            "const clearTimeout = id => { cleared.push(id); timers.delete(id); };",
            "const modalCalls = [];",
            "const window = { openSwipeCopyFallbackModal: (txt, fname) => modalCalls.push({ txt, fname }) };",
            "let clipboardSucceeds = true;",
            "const navigator = {",
            "  clipboard: {",
            "    writeText: () => clipboardSucceeds ? Promise.resolve() : Promise.reject(new Error('denied')),",
            "  },",
            "};",
            "const document = {",
            "  createElement: () => ({ value: '', style: {}, setAttribute() {}, focus() {}, select() {} }),",
            "  body: { appendChild() {}, removeChild() {} },",
            "  execCommand: () => false,",
            "};",
            fn_copy.group(0),
            "(async () => {",
            "  // 1. Rapid double-click preserves original button label via dataset.origLabel & clears prior timer",
            "  const btn = { textContent: '复制反馈', dataset: {} };",
            "  copyText('hello', btn, 'out.md');",
            "  await Promise.resolve();",
            "  assert.strictEqual(btn.dataset.origLabel, '复制反馈');",
            "  assert.strictEqual(btn.textContent, '已复制到剪贴板');",
            "  const firstTimer = btn._copyResetTimer;",
            "  assert.ok(firstTimer);",
            "  // Second click while textContent is already '已复制到剪贴板'",
            "  copyText('hello again', btn, 'out.md');",
            "  await Promise.resolve();",
            "  assert.ok(cleared.includes(firstTimer), 'Second click must clear previous reset timer');",
            "  assert.strictEqual(btn.dataset.origLabel, '复制反馈');",
            "  // Fire remaining timer -> restores original label '复制反馈', NOT '已复制到剪贴板'",
            "  for (const [, entry] of timers) entry.fn();",
            "  assert.strictEqual(btn.textContent, '复制反馈');",
            "  // 2. When clipboard & execCommand both fail, fallback modal opens with text & filename",
            "  clipboardSucceeds = false;",
            "  copyText('fallback payload', btn, 'backup.md');",
            "  await new Promise(r => global.setTimeout(r, 0));",
            "  assert.strictEqual(modalCalls.length, 1);",
            "  assert.deepStrictEqual(modalCalls[0], { txt: 'fallback payload', fname: 'backup.md' });",
            "  console.log('OK');",
            "})().catch(err => { console.error(err); process.exit(1); });",
        ])
        proc = run_node_script(harness, "copy_race_fallback_check.js")
        self.assertIsNotNone(proc)
        self.assertEqual(proc.returncode, 0, f"copyText runtime test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_multi_cdn_fallback_offline_cloze_and_inline_katex(self) -> None:
        data = load_example("day-lesson.json")
        out_cdn = swipe.render_day_swipe_html(data)
        check_inline_js(out_cdn)

        # 1. Multi-CDN fallback attributes & offline banner/cloze helpers
        for marker in (
            'data-katex-fallback="https://unpkg.com/katex@0.16.11/dist/katex.min.css|https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.css"',
            'data-katex-fallback="https://unpkg.com/katex@0.16.11/dist/katex.min.js|https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.11/katex.min.js"',
            "tryLoadFallbackCdnAssets",
            "showOfflineMathBanner",
            "离线源码模式（数学公式库未加载，挖空仍可点击查看）",
            "splitOfflineSwipeClozes",
            "hydrateOfflineSwipeClozes",
        ):
            self.assertIn(marker, out_cdn, f"Missing offline/CDN fallback marker: {marker}")

        # 2. Node runtime test: offline \swipeCloze parser extracts balanced nested braces cleanly
        if shutil.which("node"):
            fn_split = re.search(r"function splitOfflineSwipeClozes\(raw\) \{[\s\S]*?\n    \}", out_cdn)
            self.assertIsNotNone(fn_split)
            harness = "\n".join([
                "const assert = require('assert');",
                fn_split.group(0),
                "const segs = splitOfflineSwipeClozes('$$f(x) = {\\\\swipeCloze{\\\\frac{a}{b}}} + \\\\swipeCloze{c_0}$$');",
                "assert.deepStrictEqual(segs, [",
                "  { type: 'text', value: '$$f(x) = ' },",
                "  { type: 'cloze', value: '\\\\frac{a}{b}' },",
                "  { type: 'text', value: ' + ' },",
                "  { type: 'cloze', value: 'c_0' },",
                "  { type: 'text', value: '$$' },",
                "]);",
                "console.log('OK');",
            ])
            proc = run_node_script(harness, "offline_cloze_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Offline cloze split test failed:\n{proc.stdout}\n{proc.stderr}")

        # 3. --inline-katex <dir> embeds local KaTeX CSS/JS/base64 font & tex2typst into single-file HTML
        with tempfile.TemporaryDirectory() as tmp:
            kdir = Path(tmp) / "katex"
            (kdir / "fonts").mkdir(parents=True)
            (kdir / "contrib").mkdir(parents=True)
            (kdir / "fonts" / "KaTeX_Main.woff2").write_bytes(b"WOF2FAKEFONT")
            (kdir / "katex.min.css").write_text(
                "@font-face{font-family:KaTeX_Main;src:url(fonts/KaTeX_Main.woff2) format('woff2');}",
                encoding="utf-8",
            )
            (kdir / "katex.min.js").write_text("window.katex = { renderToString: s => s };", encoding="utf-8")
            (kdir / "contrib" / "auto-render.min.js").write_text("window.renderMathInElement = () => {};", encoding="utf-8")
            (kdir / "tex2typst.min.js").write_text("window.typst2tex = s => s;", encoding="utf-8")

            out_inline = swipe.render_day_swipe_html(data, inline_katex_dir=kdir)
            self.assertIn('data-katex-inlined="true"', out_inline)
            self.assertIn('data-tex2typst-inlined="true"', out_inline)
            self.assertIn("url(data:font/woff2;base64,", out_inline)
            self.assertNotIn("cdn.jsdelivr.net/npm/katex", out_inline)
            self.assertNotIn("cdn.jsdelivr.net/npm/tex2typst", out_inline)
            check_inline_js(out_inline)

    def test_unit_cards_and_sequence_custom_interleaving(self) -> None:
        # 1. Unit-level `cards: [...]` explicit interleaving
        cards_lesson = {
            "kind": "day",
            "doc_id": "custom-cards-order",
            "title": "自定义 cards 穿插顺序",
            "units": [
                {
                    "id": "U1",
                    "title": "自定义单元",
                    "cards": [
                        {"type": "concept", "id": "C1", "title": "先讲概念", "board": [{"label": "L", "content": "内容"}]},
                        {"type": "quick_check", "id": "QC1", "title": "马上快检", "prompt": "题", "options": ["A", "B"], "answer": 0},
                        {"type": "example", "id": "EX1", "title": "紧跟例题", "prompt": "例", "steps": [{"board": "步1", "talk": "讲1"}]},
                        {"type": "pitfall", "id": "P1", "title": "再看避坑", "trap": "错", "fix": "对"},
                        {"type": "exercise", "id": "Q1", "prompt": "练手", "solution": "解"},
                    ],
                }
            ],
        }
        cards_1, _ = swipe.build_deck_cards(cards_lesson)
        u1_kinds = [c["kind"] for c in cards_1 if c["unit_id"] == "U1"]
        self.assertEqual(u1_kinds, ["concept", "quick_check", "example", "pitfall", "exercise"])
        check_inline_js(swipe.render_day_swipe_html(cards_lesson))

        # 2. Unit-level `sequence: [...]` custom interleaving + appending unlisted remainder
        seq_lesson = {
            "kind": "day",
            "doc_id": "custom-seq-order",
            "title": "自定义 sequence 穿插顺序",
            "units": [
                {
                    "id": "U1",
                    "title": "序列单元",
                    "sequence": ["explanation:0", "quick_checks:0", "examples:0", "explanation:1"],
                    "explanation": [
                        {"title": "概念 A", "board": [{"label": "A", "content": "a"}]},
                        {"title": "概念 B", "board": [{"label": "B", "content": "b"}]},
                    ],
                    "quick_checks": [{"id": "QC1", "title": "快检", "prompt": "q", "options": ["A", "B"], "answer": 1}],
                    "examples": [{"id": "E1", "title": "例题", "prompt": "e", "steps": [{"board": "s", "talk": "t"}]}],
                    "pitfalls": [{"title": "未列在sequence中的避坑", "trap": "x", "fix": "y"}],
                }
            ],
        }
        cards_2, _ = swipe.build_deck_cards(seq_lesson)
        u1_titles = [(c["kind"], c["title"]) for c in cards_2 if c["unit_id"] == "U1"]
        self.assertEqual(
            u1_titles,
            [
                ("concept", "概念 A"),
                ("quick_check", "快检"),
                ("example", "例题"),
                ("concept", "概念 B"),
                ("pitfall", "未列在sequence中的避坑"),
            ],
        )
        check_inline_js(swipe.render_day_swipe_html(seq_lesson))

    def test_quick_check_multi_boolean_fill_and_letter_answer(self) -> None:
        lesson = {
            "kind": "day",
            "doc_id": "qc-types-test",
            "title": "多形态快检测试",
            "units": [
                {
                    "id": "U1",
                    "title": "快检形态",
                    "quick_checks": [
                        {
                            "id": "QC-MULTI",
                            "title": "多选题",
                            "prompt": "下列哪些是偶数？",
                            "options": ["2", "3", "4", "5"],
                            "answers": [0, 2],
                            "explanation": "2 和 4 是偶数。",
                        },
                        {
                            "id": "QC-BOOL",
                            "kind": "boolean",
                            "title": "判断题",
                            "prompt": "可导必连续，连续也必可导。",
                            "answer": False,
                            "explanation": "反例：$y=|x|$ 在 $x=0$ 连续但不可导。",
                        },
                        {
                            "id": "QC-FILL",
                            "kind": "fill",
                            "title": "填空题",
                            "prompt": "计算 $\\lim_{x \\to 1} (x^2 + 1)$ =",
                            "accept": ["2", "2.0"],
                            "explanation": "直接代入得 2。",
                        },
                        {
                            "id": "QC-LETTER",
                            "title": "字母答案单选",
                            "prompt": "选 B",
                            "options": ["甲", "乙", "丙"],
                            "answer": "B",
                            "explanation": "B 对应索引 1。",
                        },
                    ],
                }
            ],
        }
        out = swipe.render_day_swipe_html(lesson)
        check_inline_js(out)
        ctx = extract_deck_context(out)

        # Multi-select
        self.assertIn('data-qc-mode="multi" data-answers="[0, 2]"', out)
        self.assertIn("qc-multi-submit", out)
        self.assertEqual(ctx["card-QC-MULTI"]["quizMode"], "multi")
        self.assertEqual(ctx["card-QC-MULTI"]["quizAnswers"], [0, 2])

        # Boolean (False -> index 1 with default options ["正确", "错误"])
        self.assertIn('data-qc-mode="boolean" data-answer="1"', out)
        self.assertEqual(ctx["card-QC-BOOL"]["quizMode"], "boolean")
        self.assertEqual(ctx["card-QC-BOOL"]["quizAnswer"], 1)
        self.assertEqual(ctx["card-QC-BOOL"]["quizOptions"], ["正确", "错误"])

        # Fill-in
        self.assertIn('data-qc-mode="fill"', out)
        self.assertIn("qc-fill-input", out)
        self.assertIn("qc-fill-submit", out)
        self.assertEqual(ctx["card-QC-FILL"]["quizMode"], "fill")
        self.assertEqual(ctx["card-QC-FILL"]["quizAccept"], ["2", "2.0"])

        # Letter answer "B" normalized to index 1
        self.assertIn('data-qc-id="card-QC-LETTER" data-qc-mode="single" data-answer="1"', out)
        self.assertEqual(ctx["card-QC-LETTER"]["quizAnswer"], 1)

    def test_progress_export_import_reset_and_errors_draft_controls(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            'id="progress-export-btn"',
            'id="progress-import-btn"',
            'id="progress-import-input"',
            'id="progress-reset-btn"',
            "确认清空本课进度？再点一次",
            "已重置本课进度（保留全部全局偏好设置）",
            'id="review-copy-errors-btn"',
            "buildErrorsDraftJson",
            "errors-draft.json",
        ):
            self.assertIn(marker, out, f"Missing progress/export marker: {marker}")
        check_inline_js(out)

    def test_rescue_drawer_prerendered_html_truncate_math_and_mark_only(self) -> None:
        # 1. _truncate_preserve_math never slices inside $...$, $$...$$, or `...`
        long_math = "前半句说明非常非常长" * 10 + " 紧接公式 $\\lim_{x \\to 1} \\frac{x^2 - 1}{x - 1} = 2$ 后半句"
        trunc = swipe._truncate_preserve_math(long_math, 115)
        self.assertEqual(trunc.count("$") % 2, 0, f"Sliced inside math delimiter: {trunc!r}")
        self.assertTrue(trunc.endswith("…"))

        long_leading_math = "$$\\sum_{k=1}^{n} k = \\frac{n(n+1)}{2}$$" + " 后面有很多字" * 20
        trunc_lead = swipe._truncate_preserve_math(long_leading_math, 30)
        self.assertEqual(trunc_lead.count("$$") % 2, 0, f"Sliced inside leading $$: {trunc_lead!r}")

        # 2. Pre-rendered plainHtml / analogyHtml + mark-only button + draft/eval/QC choice prompt injection
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        ctx = extract_deck_context(out)
        c1 = ctx["card-U1-concept-1"]
        self.assertIn("plainHtml", c1)
        self.assertIn("analogyHtml", c1)
        self.assertIn("<p>", c1["plainHtml"])
        self.assertIn('id="rescue-mark-only-btn"', out)
        self.assertIn("仅标记待追问（稍后一起问）", out)
        self.assertIn("【我的练习自评】", out)
        self.assertIn("【我目前的作答草稿（", out)
        self.assertIn("【我的快检作答】", out)

        # 3. Node runtime check for stripClozeDelimiters
        if shutil.which("node"):
            fn_strip = re.search(r"function stripClozeDelimiters\(raw\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_strip)
            harness = "\n".join([
                "const assert = require('assert');",
                fn_strip.group(0),
                "assert.strictEqual(stripClozeDelimiters('条件 ==有限数== 且 `a == b == c`'), '条件 有限数 且 `a == b == c`');",
                "assert.strictEqual(stripClozeDelimiters('$$x = ==1==$$ 与 $$a == b$$'), '$$x = 1$$ 与 $$a == b$$');",
                "assert.strictEqual(stripClozeDelimiters('普通文本无挖空'), '普通文本无挖空');",
                "console.log('OK');",
            ])
            proc = run_node_script(harness, "strip_cloze_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"stripClozeDelimiters test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_print_stylesheet_and_printable_cloze_toggle(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            "@media print {",
            "body.swipe-deck-mode",
            "body.print-keep-cloze .cloze-chip .cloze-inner",
            "body.print-reveal-clozes",
            'id="settings-print-btn"',
            'id="print-keep-cloze"',
            "window.print()",
        ):
            self.assertIn(marker, out, f"Missing print stylesheet marker: {marker}")

    def test_exercise_local_image_upload_and_canvas_scratchpad(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            'class="sc-mini-btn img-upload-btn"',
            'class="img-upload-input" accept="image/*" multiple hidden',
            'class="img-preview-grid"',
            'class="scratchpad-fold"',
            'class="scratchpad-canvas" width="680" height="320" data-no-swipe',
            'data-sp-tool="pen-dark"',
            'data-sp-tool="pen-red"',
            'data-sp-tool="eraser"',
            'class="sc-mini-btn sp-clear-btn"',
            'class="sc-mini-btn sp-save-img-btn"',
            "compressImageBlob",
        ):
            self.assertIn(marker, out, f"Missing image/scratchpad marker: {marker}")

    def test_mobile_pane_bar_gestures_safe_area_and_focus_timer_chip(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            'class="mobile-pane-bar"',
            'data-pane-jump="board"',
            'data-pane-jump="chat"',
            'data-mobile-next-beat',
            "canvas, [contenteditable=\"true\"], [data-no-swipe]",
            "function hasTouchActionNone(",
            "function applyEdgeDamping(",
            "viewport.addEventListener('wheel'",
            "env(safe-area-inset-top, 0px)",
            "env(safe-area-inset-bottom, 0px)",
            "env(safe-area-inset-left, 0px)",
            "env(safe-area-inset-right, 0px)",
            "@media (max-width: 480px)",
            'id="focus-timer-chip"',
            'id="settings-mobile-overview-btn"',
            'id="settings-mobile-about-btn"',
        ):
            self.assertIn(marker, out, f"Missing mobile/gesture marker: {marker}")

    def test_keyboard_shortcuts_time_spent_and_card_notes(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            "if (ev.shiftKey)",
            "ctrl.retreat()",
            "/^[1-4]$/.test(ev.key) || /^[a-dA-D]$/.test(ev.key)",
            "(ev.key === 't' || ev.key === 'T')",
            "ev.key === '?'",
            'id="shortcuts-modal"',
            'id="settings-shortcuts-btn"',
            "state.timeSpent",
            'id="review-time-box"',
            'id="review-time-total"',
            'id="review-time-list"',
            "📝 速记",
            'class="card-note-panel"',
            'class="card-note-input"',
            "state.notes",
        ):
            self.assertIn(marker, out, f"Missing shortcut/time/notes marker: {marker}")

    def test_toc_accessibility_focus_trap_timer_idle_css_and_sync(self) -> None:
        # 1. Duplicate card/unit/qc/ex IDs auto-deduped safely without crashing
        dup_lesson = {
            "kind": "day",
            "doc_id": "dup-id-dedupe",
            "title": "重复 ID 自动去重",
            "units": [
                {
                    "id": "U1",
                    "title": "单元一",
                    "quick_checks": [
                        {"id": "QC1", "prompt": "q1", "options": ["A", "B"], "answer": 0},
                        {"id": "QC1", "prompt": "q2", "options": ["A", "B"], "answer": 1},
                    ],
                    "exercises": [
                        {"id": "EX1", "prompt": "e1"},
                        {"id": "EX1", "prompt": "e2"},
                    ],
                },
                {
                    "id": "U1",
                    "title": "单元二",
                    "explanation": ["段落"],
                },
            ],
        }
        cards, ctx = swipe.build_deck_cards(dup_lesson)
        card_ids = [c["id"] for c in cards]
        self.assertEqual(len(card_ids), len(set(card_ids)), f"Duplicate card IDs were not deduped: {card_ids}")
        self.assertIn("card-QC1-2", ctx)
        self.assertIn("card-EX1-2", ctx)

        # 2. Structural, accessibility, timer, CSS fallback, and state persistence markers
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        for marker in (
            'class="toc-unit-group"',
            'id="toc-empty-state"',
            "card.inert = hiddenFromTree;",
            "aria-hidden",
            '<nav class="deck-segbar" id="deck-segbar"',
            "seg.setAttribute('aria-current', 'step')",
            "window.SwipeFocusTrap",
            "window.scrollPaneToChild",
            "window.swipePrefersReducedMotion",
            'max="600"',
            "timerState.savedModes",
            "if (!document.title.startsWith('⏰ ')) document.title = `⏰ ${BASE_DOC_TITLE}`;",
            "color: var(--on-accent);",
            "color: var(--on-warn);",
            "state.beats",
            "state.steps",
            "state.clozes",
            "window.onSwipeStorageSync",
        ):
            self.assertIn(marker, out, f"Missing v1.2 polish marker: {marker}")

        # Solid fallback declared before color-mix() in base eval-btn rule
        eval_stuck_css = out.split('.eval-btn[data-eval="提示后无思路"].active {', 1)[1].split("}", 1)[0]
        self.assertIn("background: var(--warn);", eval_stuck_css)
        self.assertIn("background: color-mix(", eval_stuck_css)
        self.assertLess(eval_stuck_css.index("background: var(--warn);"), eval_stuck_css.index("background: color-mix("))

        # 3. Node runtime test: IdleFocusReminder slider adjustment while OFF must NOT enable alarm
        if shutil.which("node"):
            fn_sec = re.search(r"function normalizeIdleSeconds\(raw\) \{[\s\S]*?\n  \}", out)
            fn_min = re.search(r"function normalizeIdleMinutes\(raw\) \{[\s\S]*?\n  \}", out)
            fn_fmt = re.search(r"function formatIdleDuration\(secRaw\) \{[\s\S]*?\n  \}", out)
            fn_ex_mode = re.search(r"function normalizeIdleExerciseMode\(raw\) \{[\s\S]*?\n  \}", out)
            fn_eff_sec = re.search(r"function getEffectiveIdleSeconds\(ctx\) \{[\s\S]*?\n  \}", out)
            fn_pause = re.search(r"function shouldPauseIdleReminder\(ctx\) \{[\s\S]*?\n  \}", out)
            iife_idle = re.search(r"const IdleFocusReminder = \(\(\) => \{[\s\S]*?\n  \}\)\(\);", out)
            self.assertTrue(all([fn_sec, fn_min, fn_fmt, fn_ex_mode, fn_eff_sec, fn_pause, iife_idle]))

            harness = "\n".join([
                "const assert = require('assert');",
                "const IDLE_REMIND_KEY = 'swipe-review:idle-remind-min';",
                "const IDLE_REMIND_SEC_KEY = 'swipe-review:idle-remind-sec';",
                "const IDLE_REMIND_LAST_SEC_KEY = 'swipe-review:idle-remind-last-sec';",
                "const IDLE_REMIND_CONTINUOUS_KEY = 'swipe-review:idle-remind-continuous';",
                "const IDLE_REMIND_EXERCISE_MODE_KEY = 'swipe-review:idle-remind-exercise-mode';",
                "const IDLE_MIN_SEC = 10; const IDLE_MAX_SEC = 3600; const IDLE_DEFAULT_ACTIVE_SEC = 180;",
                "const IDLE_CONTINUOUS_INTERVAL_MS = 2400; const MAX_IDLE_BEEPS = 2;",
                "let nextTimerId = 1; const scheduled = new Map();",
                "const setTimeout = (fn, ms) => { const id = nextTimerId++; scheduled.set(id, { fn, ms }); return id; };",
                "const clearTimeout = id => scheduled.delete(id);",
                "const storage = {};",
                "const localStorage = { getItem: k => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); } };",
                "const document = { hidden: false, addEventListener() {} };",
                "const makeCls = () => ({ _s: new Set(), toggle(n, f) { if (f) this._s.add(n); else this._s.delete(n); }, remove(n) { this._s.delete(n); } });",
                "const idleEnableSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleCustomControls = { classList: makeCls() };",
                "const idleUnitBtns = [];",
                "const idleDurationSlider = {}; const idleDurationInput = {}; const idleDurationValue = { textContent: '' };",
                "const idleContinuousSwitch = { attrs: {}, classList: makeCls(), setAttribute(k, v) { this.attrs[k] = v; } };",
                "const idleExerciseBtns = [];",
                "const idleReminderToast = { hidden: true, classList: makeCls(), contains: () => false };",
                "const idleReminderMsg = { textContent: '' }; const idleResumeBtn = { textContent: '' };",
                "const soundToggleBtn = null; const settingsToggleBtn = null;",
                "const SwipeAudio = { isEnabled: () => true, play() {} };",
                "const cards = [{ dataset: { cardId: 'c1', cardKind: 'concept' } }];",
                "let currentIdx = 0; let isOverview = false; const timerState = { status: 'idle' }; const state = { quizAnswers: {} };",
                "let onSoundButtonSync = null, onTimerRunningChangeForIdle = null, onIdleContextChange = null, onIdleUserAction = null, lastTimerRunningForIdle = false;",
                fn_sec.group(0),
                fn_min.group(0),
                fn_fmt.group(0),
                fn_ex_mode.group(0),
                fn_eff_sec.group(0),
                fn_pause.group(0),
                iife_idle.group(0),
                # Starts OFF (0 seconds)
                "assert.strictEqual(IdleFocusReminder.getSeconds(), 0);",
                "assert.strictEqual(scheduled.size, 0);",
                # Adjust slider to 10 minutes while OFF -> updates preview & lastActiveSeconds, stays OFF with 0 timers!
                "IdleFocusReminder.applyUnitValue('10', false);",
                "assert.strictEqual(IdleFocusReminder.getSeconds(), 0, 'Sliding while OFF must NOT enable idle alarm');",
                "assert.strictEqual(scheduled.size, 0, 'Sliding while OFF must NOT schedule any timer');",
                "assert.strictEqual(idleDurationValue.textContent, '10 分钟');",
                "assert.strictEqual(storage[IDLE_REMIND_LAST_SEC_KEY], '600');",
                # Now explicitly turning ON uses the pre-configured 10 minutes
                "IdleFocusReminder.setEnabled(true, false);",
                "assert.strictEqual(IdleFocusReminder.getSeconds(), 600);",
                "assert.strictEqual(scheduled.size, 1);",
                "console.log('OK');",
            ])
            proc = run_node_script(harness, "idle_slider_off_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Idle slider while OFF test failed:\n{proc.stdout}\n{proc.stderr}")


    def test_issues_34_35_37_39_enhancements(self) -> None:
        data = json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        data["preferences"] = {
            "idle_remind_sec": 60,
            "idle_remind_exercise_mode": "extend",
        }
        swipe_out = swipe.render_day_swipe_html(data)
        classic_out = study.build_html("day", data)
        check_inline_js(swipe_out)
        check_inline_js(classic_out)

        # Issue #34: 5th eval option in UI, CSS, review chips, feedback label
        alt_label = "与答案解法不一样/不确定对错"
        for out_html in (swipe_out, classic_out):
            self.assertIn(f'data-eval="{alt_label}"', out_html)
            self.assertIn(f'.eval-btn[data-eval="{alt_label}"].active', out_html)
            self.assertIn("与答案解法不一样 / 不确定对错（待核对）", out_html)
        self.assertIn('id="eval-count-alt"', swipe_out)
        self.assertIn(f'.ex-eval-badge[data-state="{alt_label}"]', swipe_out)

        # Issue #35: explicit exercise idle reminder option & preference normalization/linting
        self.assertIn('id="idle-exercise-group"', swipe_out)
        self.assertIn('data-idle-exercise="same"', swipe_out)
        self.assertIn('data-idle-exercise="extend"', swipe_out)
        self.assertIn('data-idle-exercise="pause"', swipe_out)
        self.assertEqual(study._normalize_preferences({"idle_remind_exercise_mode": "extend"})["idle_remind_exercise_mode"], "extend")
        self.assertEqual(study._normalize_preferences({"idle_remind_exercise_mode": "pause"})["idle_remind_exercise_mode"], "pause")
        self.assertEqual(study._normalize_preferences({"idle_remind_exercise_mode": "invalid"})["idle_remind_exercise_mode"], "same")

        import lint_study as linter
        ok_issues = linter.lint_json_data(data, kind="day")
        self.assertFalse(any(i.rule == "preferences-invalid-value" for i in ok_issues))
        bad_data = json.loads(json.dumps(data))
        bad_data["preferences"]["idle_remind_exercise_mode"] = "bogus"
        bad_issues = linter.lint_json_data(bad_data, kind="day")
        self.assertTrue(any(i.rule == "preferences-invalid-value" and "idle_remind_exercise_mode" in i.location for i in bad_issues))

        # Issue #37: unified photo guidance in "答案在图片上" hint
        for out_html in (swipe_out, classic_out):
            self.assertIn("统一拍一张总的照片", out_html)

        # Issue #39: long formula adaptive scaling + inline wrapping CSS + JS runtime check
        self.assertIn("window.fitDisplayFormulas = function(root)", swipe_out)
        self.assertIn(":not(.katex-display) > .katex", swipe_out)
        self.assertIn(".katex-display.is-math-overflow", swipe_out)

        if shutil.which("node"):
            fn_fit = re.search(r"const MIN_DISPLAY_MATH_SCALE = 0\.68;[\s\S]*?window\.fitDisplayFormulas = function\(root\) \{[\s\S]*?\n    \};", swipe_out)
            fn_norm_pal = re.search(r"function normalizeSwipePalette\(palette\) \{[\s\S]*?\n    \}", swipe_out)
            fn_diff = re.search(r"const SFX_CAT_LABELS = \{[\s\S]*?window\.buildSwipePreferenceDiff = function\(currentPrefs, options\) \{[\s\S]*?\n    \};", swipe_out)
            fn_build_fb = re.search(r"(function normalizeAnswerMode\([\s\S]*?function buildExerciseFeedbackLines\(cardsList, state, preferredMath\) \{[\s\S]*?\n  \})", swipe_out)
            self.assertTrue(all([fn_fit, fn_norm_pal, fn_diff, fn_build_fb]))

            harness = "\n".join([
                "const assert = require('assert');",
                f"const SWIPE_PALETTES = {json.dumps(study._palette_js_meta(), ensure_ascii=False)};",
                "const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);",
                f"const window = {{ SWIPE_PALETTES, SWIPE_PAGE_DEFAULTS: {json.dumps(study.DEFAULT_PREFERENCES, ensure_ascii=False)}, __SWIPE_INITIAL_THEME: 'light' }};",
                "const document = { title: '测试课程' };",
                fn_norm_pal.group(0),
                fn_diff.group(0),
                fn_fit.group(0),
                fn_build_fb.group(1),
                # Issue #34 feedback export verification
                "const exCards = [{ dataset: { exId: 'Q1' } }, { dataset: { exId: 'Q2' } }];",
                "const fbLines = buildExerciseFeedbackLines(exCards, { evals: { Q1: '与答案解法不一样/不确定对错', Q2: '独立做对' }, drafts: { Q1: '用分部积分' }, modes: { Q1: 'typst' } }, 'typst');",
                "assert.ok(fbLines.some(l => l.includes('与答案解法不一样/不确定对错 1')));",
                "assert.ok(fbLines.some(l => l.includes('- Q1：与答案解法不一样 / 不确定对错（待核对） | 作答：用分部积分')));",
                "assert.ok(fbLines.some(l => l.includes('重点核对另解推理')));",
                # Issue #35 preference diff verification
                "const prefDiff = window.buildSwipePreferenceDiff({ idle_remind_exercise_mode: 'extend' });",
                "assert.deepStrictEqual(prefDiff.patch, { idle_remind_exercise_mode: 'extend' });",
                "assert.ok(prefDiff.sectionLines.some(l => l.includes('延长 2 倍')));",
                # Issue #39 display math scaling & overflow fallback verification
                "function makeDisplay(clientWidth, scrollWidth) {",
                "  const katexEl = { scrollWidth, style: { fontSize: '' } };",
                "  const classes = new Set();",
                "  return {",
                "    clientWidth, dataset: {}, katexEl, classes,",
                "    classList: { add: c => classes.add(c), remove: c => classes.delete(c) },",
                "    querySelector: () => katexEl,",
                "  };",
                "}",
                "const dFit = makeDisplay(500, 400);",
                "const dScale = makeDisplay(500, 620);",
                "const dExtreme = makeDisplay(500, 1200);",
                "window.fitDisplayFormulas({ querySelectorAll: () => [dFit, dScale, dExtreme] });",
                "assert.strictEqual(dFit.katexEl.style.fontSize, '');",
                "assert.strictEqual(dFit.classes.has('is-math-overflow'), false);",
                "assert.ok(dScale.katexEl.style.fontSize.endsWith('%'));",
                "assert.strictEqual(dScale.classes.has('is-math-overflow'), false);",
                "assert.strictEqual(dExtreme.katexEl.style.fontSize, '68.0%');",
                "assert.strictEqual(dExtreme.classes.has('is-math-overflow'), true);",
                "console.log('OK');",
            ])
            proc = run_node_script(harness, "issues_34_35_37_39_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Issues 34/35/37/39 JS test failed:\n{proc.stdout}\n{proc.stderr}")

    def test_aesthetic_polish_layout_tokens_and_controls(self) -> None:
        out = swipe.render_day_swipe_html(load_example("day-lesson.json"))
        # 1. All 5 palettes expose semantic --info tokens
        for pal in study.PALETTES:
            for mode in ("light", "dark"):
                for tok in ("info", "info-soft", "on-info"):
                    self.assertIn(tok, pal[mode], f"Missing {tok} in {pal['id']}/{mode}")

        # 2. Exercise 5th eval button keeps canonical data-eval with compact label and sits after workspace
        self.assertIn('data-eval="与答案解法不一样/不确定对错" title="与答案解法不一样/不确定对错"', out)
        self.assertIn('>另解待核对</button>', out)
        ex_section = out.split('class="exercise-card card-split"', 1)[1].split('</article>', 1)[0]
        self.assertLess(ex_section.index('class="scratch-wrap"'), ex_section.index('class="eval-group"'))

        # 3. Intro omits redundant 导览 pill & places completion criteria in right pane; header drops duplicate 没懂?
        intro_section = out.split('id="card-intro"', 1)[1].split('</section>', 1)[0]
        self.assertNotIn('<span class="pill pill-subtle">导览</span>', intro_section)
        intro_left, intro_right = intro_section.split('class="chat-pane', 1)
        self.assertNotIn('class="callout intro-criteria"', intro_left)
        self.assertIn('class="callout intro-criteria"', intro_right)
        self.assertNotIn('class="sc-mini-btn card-stuck-inline"', out)

        # 4. Hovering .deck-seg scales ::before instead of mutating layout height, and disabled idle controls collapse
        seg_hover_rule = out.split('.deck-seg:hover::before {', 1)[1].split('}', 1)[0]
        self.assertIn("scaleY(", seg_hover_rule)
        self.assertNotIn("height:", seg_hover_rule)
        self.assertNotIn(".deck-seg:hover { height:", out)
        idle_off_rule = out.split('.idle-custom-controls.is-disabled {', 1)[1].split('}', 1)[0]
        self.assertIn("display: none;", idle_off_rule)

        # 5. Settings popover uses collapsible tools fold & 5-column swatch row + dock clearance for toast
        self.assertIn('id="settings-tools-details"', out)
        self.assertIn('grid-template-columns: repeat(5, minmax(0, 1fr));', out)
        self.assertIn('body.swipe-deck-mode:not(.overview-mode) .swipe-toast {', out)
        self.assertIn("nextBtn.classList.toggle('is-intro-secondary'", out)

    def test_copy_fallback_modal_isolation_multitouch_cancel_and_overflow_wrap(self) -> None:
        data = {
            "kind": "day",
            "title": "A" * 160,
            "units": [
                {
                    "id": "U1",
                    "title": "超长标题测试",
                    "explanation": [
                        {
                            "title": "SuperLongUnbrokenIdentifier_" + "X" * 120,
                            "board": ["https://example.com/" + "a" * 120],
                            "dialogue": [{"role": "teacher", "text": "B" * 140}],
                        }
                    ],
                }
            ],
        }
        out = swipe.render_day_swipe_html(data)
        check_inline_js(out)

        # CSS overflow-wrap guards for long unbroken titles/URLs/bubbles
        self.assertIn("overflow-wrap: anywhere;", out)
        self.assertIn("window.isSwipeCopyFallbackOpen = function()", out)
        self.assertIn("window.closeSwipeCopyFallbackModal = function()", out)
        self.assertIn("function cancelActiveTouchDrag()", out)

        # Node behavioral check for cancelActiveTouchDrag and Escape/shortcut priority
        if shutil.which("node"):
            fn_cancel = re.search(r"function cancelActiveTouchDrag\(\) \{[\s\S]*?\n  \}", out)
            self.assertIsNotNone(fn_cancel)
            harness = "\n".join([
                "const assert = require('assert');",
                "let touchState = { id: 1, locked: 'x' };",
                "let dragging = true;",
                "let dragDx = -80;",
                "let isOverview = false;",
                "let currentIdx = 2;",
                "let recentered = null;",
                "const classes = new Set(['is-dragging']);",
                "const track = { classList: { remove: c => classes.delete(c) } };",
                "function centerCard(idx, anim) { recentered = { idx, anim }; }",
                fn_cancel.group(0),
                "cancelActiveTouchDrag();",
                "assert.strictEqual(touchState, null);",
                "assert.strictEqual(dragging, false);",
                "assert.strictEqual(dragDx, 0);",
                "assert.strictEqual(classes.has('is-dragging'), false);",
                "assert.deepStrictEqual(recentered, { idx: 2, anim: true });",
                "console.log('OK');",
            ])
            proc = run_node_script(harness, "multitouch_cancel_check.js")
            self.assertIsNotNone(proc)
            self.assertEqual(proc.returncode, 0, f"Multi-touch cancel JS test failed:\n{proc.stdout}\n{proc.stderr}")


class TestWeakCardStudyUxAndEscaping(unittest.TestCase):
    def test_weak_card_controls_escaping_and_v12_schema_compat(self) -> None:
        legacy_payload = {
            "title": '高数 <script>alert(1)</script> & 极限',
            "date": "2027-01-02",
            "units": [
                {
                    "id": 'u1" onclick="x()',
                    "title": "单元一：极限直觉",
                    "explanation": ["传统列表字符串兼容路径：==$x \\to 0$=="],
                    "quick_check": {
                        "question": "极限存在要求什么？",
                        "options": ["左极限等于右极限", "函数在该点有定义"],
                        "answer": 0,
                        "explain": "左右极限存在且相等。",
                    },
                }
            ],
        }
        out = swipe.render_day_swipe_html(legacy_payload)
        check_inline_js(out)

        # Controls rendered cleanly
        for marker in (
            'id="toggle-weak-filter-btn"',
            'id="topbar-weak-count"',
            'id="weak-review-bar"',
            'id="copy-weak-md-btn"',
            'id="exit-weak-filter-btn"',
            'id="toc-filter-weak"',
            'id="toc-weak-num"',
            'id="toc-copy-weak-md-btn"',
            'class="sc-mini-btn card-star-btn"',
            '<kbd>S</kbd>',
            '<kbd>W</kbd>',
        ):
            self.assertIn(marker, out, f"Missing weak-card UX marker: {marker}")

        # Title HTML-escaped properly
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)

        # Intro and review cards must NOT have star buttons
        intro_idx = out.index('data-card-kind="intro"')
        first_learning_idx = out.index('data-card-kind="concept"')
        self.assertNotIn("card-star-btn", out[intro_idx:first_learning_idx])
        review_idx = out.index('data-card-kind="review"')
        self.assertNotIn("card-star-btn", out[review_idx:review_idx + 1500])

    def test_course_fingerprint_storage_key_isolation(self) -> None:
        a = {
            "title": "线性代数 · 特征值",
            "units": [{"title": "U1", "explanation": ["内容 A"]}],
        }
        b = {
            "title": "概率论 · 条件期望",
            "units": [{"title": "U1", "explanation": ["内容 B"]}],
        }
        html_a = swipe.render_day_swipe_html(a)
        html_b = swipe.render_day_swipe_html(b)
        m_a = re.search(r'const STORAGE_KEY = ("[^"]+");', html_a)
        m_b = re.search(r'const STORAGE_KEY = ("[^"]+");', html_b)
        self.assertIsNotNone(m_a)
        self.assertIsNotNone(m_b)
        assert m_a is not None and m_b is not None
        self.assertNotEqual(m_a.group(1), m_b.group(1))
        self.assertIn("swipe-review:day:", m_a.group(1))

    def test_weak_card_markdown_export_and_copy_fallback_guard_syntax(self) -> None:
        out = swipe.render_day_swipe_html(
            json.loads((ROOT / "examples" / "day-lesson.json").read_text(encoding="utf-8"))
        )
        check_inline_js(out)
        self.assertIn("window.buildSwipeWeakCardsMarkdown = buildWeakCardsMarkdown;", out)
        self.assertIn("window.isSwipeCopyFallbackOpen()", out)
        self.assertIn("【本节标星薄弱卡】", out)


if __name__ == "__main__":
    unittest.main()
