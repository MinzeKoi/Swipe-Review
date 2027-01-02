"""Headless Chromium/Chrome CDP E2E regression tests (zero external dependencies).

Launches a local headless Chrome/Chromium instance via Chrome DevTools Protocol
(using Node 24's built-in WebSocket client) against rendered Swipe-Review HTML
served on localhost, verifying zero console/runtime errors, desktop & mobile
layout (zero horizontal overflow), navigation, quick-check, weak-card star &
filter mode, localStorage reload persistence, progress reset, `?`/`Esc`
shortcuts modal, and graceful degradation when localStorage throws.
"""

from __future__ import annotations

import http.client
import http.server
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TESTS_DIR.parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

import render_swipe_day


def _find_browser() -> str | None:
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _node_supports_websocket() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    res = subprocess.run(
        [node, "-e", "process.exit(typeof WebSocket === 'function' ? 0 : 1)"],
        check=False,
        capture_output=True,
        timeout=5,
    )
    return res.returncode == 0


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


NODE_CDP_RUNNER = r"""
const wsUrl = process.argv[2];
const pageUrl = process.argv[3];

async function run() {
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let nextId = 1;
  const pending = new Map();
  const consoleErrors = [];
  const pageExceptions = [];
  const loadWaiters = [];

  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(String(ev.data));
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
      else resolve(msg.result || {});
      return;
    }
    if (msg.method === 'Runtime.consoleAPICalled' && msg.params && msg.params.type === 'error') {
      const text = (msg.params.args || []).map(a => a.value ?? a.description ?? '').join(' ');
      consoleErrors.push(text);
    } else if (msg.method === 'Runtime.exceptionThrown' && msg.params) {
      const det = msg.params.exceptionDetails || {};
      pageExceptions.push(det.text || (det.exception && det.exception.description) || 'Runtime.exceptionThrown');
    } else if (msg.method === 'Page.loadEventFired') {
      while (loadWaiters.length) loadWaiters.shift()();
    }
  });

  function send(method, params = {}) {
    const id = nextId++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  function waitForLoad(timeoutMs = 10000) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Timed out waiting for Page.loadEventFired')), timeoutMs);
      loadWaiters.push(() => { clearTimeout(timer); resolve(); });
    });
  }

  async function evalJs(expr) {
    const res = await send('Runtime.evaluate', {
      expression: expr,
      returnByValue: true,
      awaitPromise: true,
    });
    if (res.exceptionDetails) {
      const desc = (res.exceptionDetails.exception && res.exceptionDetails.exception.description) || res.exceptionDetails.text;
      throw new Error('evalJs failed: ' + desc);
    }
    return res.result ? res.result.value : undefined;
  }

  async function sleep(ms) {
    await new Promise(r => setTimeout(r, ms));
  }

  await send('Page.enable');
  await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', {
    width: 1280,
    height: 800,
    deviceScaleFactor: 1,
    mobile: false,
  });

  // 1. Initial load on desktop viewport
  let loadP = waitForLoad();
  await send('Page.navigate', { url: pageUrl });
  await loadP;
  await sleep(250);

  const desktopMetrics = await evalJs(`(() => {
    const docEl = document.documentElement;
    return {
      innerWidth: window.innerWidth,
      scrollWidth: docEl.scrollWidth,
      cardCount: document.querySelectorAll('.swipe-card').length,
      starBtnCount: document.querySelectorAll('.card-star-btn').length,
      counterText: document.getElementById('topbar-counter')?.textContent?.trim() || '',
      hasWeakFilterBtn: Boolean(document.getElementById('toggle-weak-filter-btn')),
      hasShortcutsModal: Boolean(document.getElementById('shortcuts-modal')),
      shortcutsRole: document.getElementById('shortcuts-modal')?.getAttribute('role') || '',
      shortcutsAriaModal: document.getElementById('shortcuts-modal')?.getAttribute('aria-modal') || '',
    };
  })()`);

  // 2. Keyboard navigation (ArrowRight x2, ArrowLeft x1) + swipe gesture
  await evalJs(`(() => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }));
  })()`);
  await sleep(120);
  const afterKeyNav = await evalJs(`(() => ({
    counterText: document.getElementById('topbar-counter')?.textContent?.trim() || '',
    activeIdx: Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1),
  }))()`);

  // 3. Star current card via 'S' shortcut, move to next card and star via button click
  await evalJs(`(() => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 's', bubbles: true }));
  })()`);
  await sleep(80);
  await evalJs(`(() => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
  })()`);
  await sleep(80);
  await evalJs(`(() => {
    const btn = document.querySelector('.swipe-card.is-active .card-star-btn');
    if (btn) btn.click();
  })()`);
  await sleep(80);

  // Answer the first quick_check card if present
  const qcResult = await evalJs(`(() => {
    const qcCard = [...document.querySelectorAll('.swipe-card')].find(c => c.dataset.cardKind === 'quick_check');
    if (!qcCard) return { found: false };
    const idx = Number(qcCard.dataset.cardIdx);
    const seg = document.querySelector('.deck-seg[data-seg-idx="' + idx + '"]');
    if (seg) seg.click();
    const opt = qcCard.querySelector('.qc-option');
    if (opt) opt.click();
    return {
      found: true,
      cardId: qcCard.dataset.cardId,
      answered: Boolean(qcCard.querySelector('.qc-option.selected, .qc-option.is-selected, .qc-option[aria-pressed="true"]')) || !qcCard.querySelector('.qc-feedback')?.hidden,
    };
  })()`);
  await sleep(80);

  // 4. Toggle weak-card-only filter mode via topbar button
  await evalJs(`(() => {
    document.getElementById('toggle-weak-filter-btn')?.click();
  })()`);
  await sleep(120);

  const weakModeState = await evalJs(`(async () => {
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const counter1 = document.getElementById('topbar-counter')?.textContent?.trim() || '';
    const bar = document.getElementById('weak-review-bar');
    const barHidden = Boolean(bar?.hidden);
    const weakCount = document.getElementById('topbar-weak-count')?.textContent?.trim() || '';
    const md = typeof window.buildSwipeWeakCardsMarkdown === 'function' ? window.buildSwipeWeakCardsMarkdown() : '';
    const activeHead = document.querySelector('.swipe-card.is-active .sc-head');
    const starBtn = document.querySelector('.swipe-card.is-active .card-star-btn');
    const barRect = bar?.getBoundingClientRect();
    const headRect = activeHead?.getBoundingClientRect();
    const starRect = starBtn?.getBoundingClientRect();
    const hitEl = starRect ? document.elementFromPoint(starRect.left + starRect.width / 2, starRect.top + starRect.height / 2) : null;
    const desktopBarClear = Boolean(barRect && headRect && barRect.bottom <= headRect.top + 0.5);
    const desktopBarFits = Boolean(barRect && barRect.left >= 0 && barRect.right <= window.innerWidth + 0.5);
    const desktopStarUnoccluded = Boolean(starBtn && hitEl && (hitEl === starBtn || starBtn.contains(hitEl)));

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    const counter2 = document.getElementById('topbar-counter')?.textContent?.trim() || '';

    // Wheel past last weak card stays on weak card (P1 #1)
    const vp = document.getElementById('deck-viewport');
    vp?.dispatchEvent(new WheelEvent('wheel', { deltaX: 120, deltaY: 0, bubbles: true, cancelable: true }));
    const counterAfterWheelEnd = document.getElementById('topbar-counter')?.textContent?.trim() || '';

    // Overview toggle while weak mode is active hides non-starred cards (P1 #2)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'o', bubbles: true }));
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const allCards = [...document.querySelectorAll('.swipe-card')];
    const nonStarredCards = allCards.filter(c => !c.classList.contains('is-card-starred'));
    const starredCards = allCards.filter(c => c.classList.contains('is-card-starred'));
    const overviewNonStarredHidden = nonStarredCards.length > 0 && nonStarredCards.every(c =>
      c.classList.contains('is-weak-hidden') && getComputedStyle(c).display === 'none' && c.inert && c.getAttribute('aria-hidden') === 'true'
    );
    const overviewStarredVisible = starredCards.length === 2 && starredCards.every(c =>
      !c.classList.contains('is-weak-hidden') && getComputedStyle(c).display !== 'none' && !c.inert && c.getAttribute('aria-hidden') === 'false'
    );
    const ovBarRect = bar?.getBoundingClientRect();
    const ovFirstStarredRect = starredCards[0]?.getBoundingClientRect();
    const overviewBarClear = Boolean(ovBarRect && ovFirstStarredRect && ovBarRect.bottom <= ovFirstStarredRect.top + 0.5);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'o', bubbles: true }));
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const deckNonStarredDimmed = nonStarredCards.length > 0 && nonStarredCards.every(c =>
      c.classList.contains('is-weak-dimmed') && !c.classList.contains('is-weak-hidden') && c.inert && c.getAttribute('aria-hidden') === 'true'
    );

    // Direct jump to non-starred segment exits weak mode cleanly (P1 #1)
    const nonStarredIdx = Number(nonStarredCards[0]?.dataset.cardIdx ?? -1);
    const nonStarredSeg = document.querySelector('.deck-seg[data-seg-idx="' + nonStarredIdx + '"]');
    if (nonStarredSeg) nonStarredSeg.click();
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const afterNonStarSeg = {
      weakPressed: document.getElementById('toggle-weak-filter-btn')?.getAttribute('aria-pressed') || '',
      barHidden: Boolean(bar?.hidden),
      bodyWeakClass: document.body.classList.contains('weak-filter-mode'),
      activeIdx: Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1),
      targetIdx: nonStarredIdx,
      activeInert: Boolean(document.querySelector('.swipe-card.is-active')?.inert),
      activeAriaHidden: document.querySelector('.swipe-card.is-active')?.getAttribute('aria-hidden') || '',
      activeDimmed: Boolean(document.querySelector('.swipe-card.is-active')?.classList.contains('is-weak-dimmed')),
    };

    // Re-enter weak mode and advance to 2nd weak card for reload persistence check
    document.getElementById('toggle-weak-filter-btn')?.click();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));

    // Modal guard on wheel (P2 #2): About modal blocks horizontal wheel flip
    const beforeModalWheelIdx = Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1);
    const aboutBtn = document.getElementById('about-topbar-btn');
    let aboutWheelBlocked = true;
    if (aboutBtn) {
      aboutBtn.click();
      await new Promise(r => setTimeout(r, 450));
      vp?.dispatchEvent(new WheelEvent('wheel', { deltaX: -120, deltaY: 0, bubbles: true, cancelable: true }));
      const duringModalIdx = Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1);
      aboutWheelBlocked = duringModalIdx === beforeModalWheelIdx;
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    }

    return {
      counter1,
      counter2,
      counterAfterWheelEnd,
      barHidden,
      weakCount,
      md,
      desktopBarClear,
      desktopBarBottom: barRect?.bottom ?? -1,
      desktopHeadTop: headRect?.top ?? -1,
      desktopBarFits,
      desktopStarUnoccluded,
      overviewNonStarredHidden,
      overviewStarredVisible,
      overviewBarClear,
      deckNonStarredDimmed,
      afterNonStarSeg,
      aboutWheelBlocked,
    };
  })()`);

  // 5. Reload page to verify localStorage persistence (currentIdx, starred, weakOnly, quickCheck)
  loadP = waitForLoad();
  await send('Page.reload');
  await loadP;
  await sleep(250);

  const afterReload = await evalJs(`(() => {
    const qcCard = [...document.querySelectorAll('.swipe-card')].find(c => c.dataset.cardKind === 'quick_check');
    return {
      counterText: document.getElementById('topbar-counter')?.textContent?.trim() || '',
      weakFilterPressed: document.getElementById('toggle-weak-filter-btn')?.getAttribute('aria-pressed') || '',
      weakCount: document.getElementById('topbar-weak-count')?.textContent?.trim() || '',
      barHidden: Boolean(document.getElementById('weak-review-bar')?.hidden),
      qcFeedbackVisible: qcCard ? !qcCard.querySelector('.qc-feedback')?.hidden : true,
    };
  })()`);

  // 6. Shortcuts modal: '?' opens, 'Esc' closes, and typing in textarea does NOT open it
  const shortcutsCheck = await evalJs(`(() => {
    const modal = document.getElementById('shortcuts-modal');
    const initHidden = Boolean(modal?.hidden);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: '?', bubbles: true }));
    const afterOpen = Boolean(modal?.hidden);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    const afterEsc = Boolean(modal?.hidden);
    // Focus an input/textarea and press '?'
    const noteToggle = document.querySelector('.swipe-card.is-active .card-note-toggle');
    if (noteToggle) noteToggle.click();
    const ta = document.querySelector('.swipe-card.is-active .card-note-input');
    if (ta) ta.focus();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: '?', bubbles: true }));
    const whileTypingHidden = Boolean(modal?.hidden);
    if (ta) ta.blur();
    return { initHidden, afterOpen, afterEsc, whileTypingHidden };
  })()`);

  // 7. Progress reset (double-click #progress-reset-btn inside settings tools fold)
  await evalJs(`(() => {
    document.getElementById('settings-toggle-btn')?.click();
    const toolsDetails = document.getElementById('settings-tools-details');
    if (toolsDetails && !toolsDetails.open) toolsDetails.open = true;
    const resetBtn = document.getElementById('progress-reset-btn');
    if (resetBtn) {
      resetBtn.click();
      resetBtn.click();
    }
  })()`);
  await sleep(150);
  const afterReset = await evalJs(`(() => ({
    counterText: document.getElementById('topbar-counter')?.textContent?.trim() || '',
    weakFilterPressed: document.getElementById('toggle-weak-filter-btn')?.getAttribute('aria-pressed') || '',
    weakCountHidden: Boolean(document.getElementById('topbar-weak-count')?.hidden),
    barHidden: Boolean(document.getElementById('weak-review-bar')?.hidden),
    activeIdx: Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1),
  }))()`);

  // 8. Mobile viewport (375x812) horizontal overflow check + shortcuts modal check
  await send('Emulation.setDeviceMetricsOverride', {
    width: 375,
    height: 812,
    deviceScaleFactor: 2,
    mobile: true,
  });
  await sleep(200);
  const mobileMetrics = await evalJs(`(async () => {
    const docEl = document.documentElement;
    // Simulate horizontal touch swipe left on deck viewport
    const vp = document.getElementById('deck-viewport');
    const beforeSwipeIdx = Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1);
    if (vp && typeof Touch !== 'undefined' && typeof TouchEvent !== 'undefined') {
      const tStart = new Touch({ identifier: 1, target: vp, clientX: 300, clientY: 300 });
      const tMove = new Touch({ identifier: 1, target: vp, clientX: 120, clientY: 302 });
      vp.dispatchEvent(new TouchEvent('touchstart', { touches: [tStart], targetTouches: [tStart], changedTouches: [tStart], bubbles: true, cancelable: true }));
      vp.dispatchEvent(new TouchEvent('touchmove', { touches: [tMove], targetTouches: [tMove], changedTouches: [tMove], bubbles: true, cancelable: true }));
      vp.dispatchEvent(new TouchEvent('touchend', { touches: [], targetTouches: [], changedTouches: [tMove], bubbles: true, cancelable: true }));
    }
    const afterSwipeIdx = Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: '?', bubbles: true }));
    const modalRect = document.getElementById('shortcuts-modal')?.getBoundingClientRect();
    const modalFits = modalRect ? (modalRect.left >= -1 && modalRect.right <= window.innerWidth + 1) : false;
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));

    // Star 2 cards on mobile and verify weak-review-bar does not overlap header or star button (P1 #3)
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 's', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 's', bubbles: true }));
    document.getElementById('toggle-weak-filter-btn')?.click();
    await new Promise(r => setTimeout(r, 420));
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const bar = document.getElementById('weak-review-bar');
    const activeHead = document.querySelector('.swipe-card.is-active .sc-head');
    const starBtn = document.querySelector('.swipe-card.is-active .card-star-btn');
    const barRect = bar?.getBoundingClientRect();
    const headRect = activeHead?.getBoundingClientRect();
    const starRect = starBtn?.getBoundingClientRect();
    const hitEl = starRect ? document.elementFromPoint(starRect.left + starRect.width / 2, starRect.top + starRect.height / 2) : null;
    const mobileBarClear = Boolean(barRect && headRect && barRect.bottom <= headRect.top + 0.5);
    const mobileBarFits = Boolean(barRect && barRect.left >= 0 && barRect.right <= window.innerWidth + 0.5);
    const mobileStarUnoccluded = Boolean(starBtn && hitEl && (hitEl === starBtn || starBtn.contains(hitEl)));
    const mobileWeakScrollWidth = docEl.scrollWidth;
    if (hitEl && (hitEl === starBtn || starBtn?.contains(hitEl))) hitEl.click();
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const mobileWeakCountAfterUnstar = document.getElementById('topbar-weak-count')?.textContent?.trim() || '';

    return {
      innerWidth: window.innerWidth,
      scrollWidth: docEl.scrollWidth,
      mobileWeakScrollWidth,
      modalFits,
      beforeSwipeIdx,
      afterSwipeIdx,
      mobileBarClear,
      mobileBarBottom: barRect?.bottom ?? -1,
      mobileHeadTop: headRect?.top ?? -1,
      mobileBarFits,
      mobileStarUnoccluded,
      mobileWeakCountAfterUnstar,
    };
  })()`);

  // 9. Graceful degradation when localStorage throws SecurityError
  await send('Page.addScriptToEvaluateOnNewDocument', {
    source: `
      Object.defineProperty(window, 'localStorage', {
        configurable: true,
        get() { throw new DOMException('Blocked by private mode', 'SecurityError'); }
      });
    `,
  });
  loadP = waitForLoad();
  await send('Page.reload');
  await loadP;
  await sleep(250);
  const degradedCheck = await evalJs(`(() => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 's', bubbles: true }));
    return {
      activeIdx: Number(document.querySelector('.swipe-card.is-active')?.dataset.cardIdx ?? -1),
      starredBtnText: document.querySelector('.swipe-card.is-active .card-star-btn')?.textContent?.trim() || '',
    };
  })()`);

  ws.close();
  console.log(JSON.stringify({
    consoleErrors,
    pageExceptions,
    desktopMetrics,
    afterKeyNav,
    qcResult,
    weakModeState,
    afterReload,
    shortcutsCheck,
    afterReset,
    mobileMetrics,
    degradedCheck,
  }));
}

run().catch((err) => {
  console.error(err && err.stack ? err.stack : String(err));
  process.exit(1);
});
"""


class TestSwipeDayBrowserE2E(unittest.TestCase):
    @unittest.skipUnless(
        _find_browser() and _node_supports_websocket(),
        "Requires local Chrome/Chromium and Node with WebSocket support",
    )
    def test_headless_chrome_full_study_ux_journey(self) -> None:
        browser_bin = _find_browser()
        assert browser_bin is not None

        example_path = ROOT_DIR / "examples" / "day-lesson.json"
        data = json.loads(example_path.read_text(encoding="utf-8"))
        html_text = render_swipe_day.render_day_swipe_html(data)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "lesson.html").write_text(html_text, encoding="utf-8")
            profile_dir = tmp_path / "chrome-profile"
            profile_dir.mkdir()
            runner_js = tmp_path / "cdp_runner.mjs"
            runner_js.write_text(NODE_CDP_RUNNER, encoding="utf-8")

            http_port = _free_port()

            class QuietServer(http.server.ThreadingHTTPServer):
                allow_reuse_address = True

            # Silence HTTP access logs during unittest
            class SilentHandler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=str(tmp_path), **kwargs)

                def log_message(self, format, *args):
                    pass

            httpd = QuietServer(("127.0.0.1", http_port), SilentHandler)
            server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            server_thread.start()

            cdp_port = _free_port()
            chrome_cmd = [
                browser_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--disable-background-networking",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile_dir}",
                "about:blank",
            ]
            chrome_proc = subprocess.Popen(
                chrome_cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                ws_url = None
                deadline = time.time() + 12.0
                while time.time() < deadline:
                    try:
                        with urllib.request.urlopen(
                            f"http://127.0.0.1:{cdp_port}/json/list", timeout=1.0
                        ) as resp:
                            targets = json.loads(resp.read().decode("utf-8"))
                        for t in targets:
                            if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                                ws_url = t["webSocketDebuggerUrl"]
                                break
                        if ws_url:
                            break
                    except (OSError, http.client.HTTPException, ValueError):
                        time.sleep(0.15)
                self.assertIsNotNone(ws_url, "Failed to connect to headless Chrome CDP")

                page_url = f"http://127.0.0.1:{http_port}/lesson.html"
                proc = subprocess.run(
                    ["node", str(runner_js), ws_url, page_url],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"CDP E2E runner failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
                )
                res = json.loads(proc.stdout.strip())

                # 1. Zero console errors & zero uncaught exceptions
                self.assertEqual(res["consoleErrors"], [], f"Console errors: {res['consoleErrors']}")
                self.assertEqual(res["pageExceptions"], [], f"Page exceptions: {res['pageExceptions']}")

                # 2. Desktop layout: zero horizontal overflow & controls rendered
                dm = res["desktopMetrics"]
                self.assertLessEqual(dm["scrollWidth"], dm["innerWidth"])
                self.assertGreater(dm["cardCount"], 3)
                self.assertEqual(dm["starBtnCount"], dm["cardCount"] - 2)
                self.assertTrue(dm["hasWeakFilterBtn"])
                self.assertTrue(dm["hasShortcutsModal"])
                self.assertEqual(dm["shortcutsRole"], "dialog")
                self.assertEqual(dm["shortcutsAriaModal"], "true")

                # 3. Keyboard navigation
                self.assertEqual(res["afterKeyNav"]["activeIdx"], 1)
                self.assertTrue(res["afterKeyNav"]["counterText"].startswith("02 /"))

                # 4. Quick-check answered
                self.assertTrue(res["qcResult"]["found"])
                self.assertTrue(res["qcResult"]["answered"])

                # 5. Weak-card filter mode, clearance, overview sync & Markdown export
                wm = res["weakModeState"]
                self.assertFalse(wm["barHidden"])
                self.assertEqual(wm["weakCount"], "2")
                self.assertEqual(wm["counter1"], "薄弱 01 / 02")
                self.assertEqual(wm["counter2"], "薄弱 02 / 02")
                self.assertEqual(wm["counterAfterWheelEnd"], "薄弱 02 / 02")
                self.assertIn("# 薄弱卡复盘清单", wm["md"])
                self.assertIn("共 2 张薄弱卡", wm["md"])
                self.assertTrue(
                    wm["desktopBarClear"],
                    f"Desktop weak bar overlaps header: bottom={wm['desktopBarBottom']} > headTop={wm['desktopHeadTop']}",
                )
                self.assertTrue(wm["desktopBarFits"])
                self.assertTrue(wm["desktopStarUnoccluded"])
                self.assertTrue(wm["overviewNonStarredHidden"])
                self.assertTrue(wm["overviewStarredVisible"])
                self.assertTrue(wm["overviewBarClear"])
                self.assertTrue(wm["deckNonStarredDimmed"])
                self.assertEqual(wm["afterNonStarSeg"]["weakPressed"], "false")
                self.assertTrue(wm["afterNonStarSeg"]["barHidden"])
                self.assertFalse(wm["afterNonStarSeg"]["bodyWeakClass"])
                self.assertEqual(wm["afterNonStarSeg"]["activeIdx"], wm["afterNonStarSeg"]["targetIdx"])
                self.assertFalse(wm["afterNonStarSeg"]["activeInert"])
                self.assertEqual(wm["afterNonStarSeg"]["activeAriaHidden"], "false")
                self.assertFalse(wm["afterNonStarSeg"]["activeDimmed"])
                self.assertTrue(wm["aboutWheelBlocked"])

                # 6. Reload persistence
                ar = res["afterReload"]
                self.assertEqual(ar["weakFilterPressed"], "true")
                self.assertEqual(ar["weakCount"], "2")
                self.assertFalse(ar["barHidden"])
                self.assertEqual(ar["counterText"], "薄弱 02 / 02")
                self.assertTrue(ar["qcFeedbackVisible"])

                # 7. Shortcuts modal '?' / 'Esc' and typing guard
                sc = res["shortcutsCheck"]
                self.assertTrue(sc["initHidden"])
                self.assertFalse(sc["afterOpen"])
                self.assertTrue(sc["afterEsc"])
                self.assertTrue(sc["whileTypingHidden"])

                # 8. Progress reset
                rst = res["afterReset"]
                self.assertEqual(rst["activeIdx"], 0)
                self.assertEqual(rst["weakFilterPressed"], "false")
                self.assertTrue(rst["weakCountHidden"])
                self.assertTrue(rst["barHidden"])
                self.assertTrue(rst["counterText"].startswith("01 /"))

                # 9. Mobile viewport (375x812): zero horizontal overflow, modal fits & weak bar clears header/star
                mm = res["mobileMetrics"]
                self.assertLessEqual(mm["scrollWidth"], mm["innerWidth"])
                self.assertLessEqual(mm["mobileWeakScrollWidth"], mm["innerWidth"])
                self.assertTrue(mm["modalFits"])
                self.assertEqual(mm["beforeSwipeIdx"], 0)
                self.assertEqual(mm["afterSwipeIdx"], 1)
                self.assertTrue(
                    mm["mobileBarClear"],
                    f"Mobile weak bar overlaps header: bottom={mm['mobileBarBottom']} > headTop={mm['mobileHeadTop']}",
                )
                self.assertTrue(mm["mobileBarFits"])
                self.assertTrue(mm["mobileStarUnoccluded"])
                self.assertEqual(mm["mobileWeakCountAfterUnstar"], "1")

                # 10. Graceful degradation when localStorage throws SecurityError
                dc = res["degradedCheck"]
                self.assertEqual(dc["activeIdx"], 1)
                self.assertEqual(dc["starredBtnText"], "★ 薄弱卡")
            finally:
                chrome_proc.terminate()
                try:
                    chrome_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    chrome_proc.kill()
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
