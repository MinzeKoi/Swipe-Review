    const STORAGE_KEY = __STORAGE_KEY__;
    window.SWIPE_META = __SWIPE_META_JSON__;
    window.SWIPE_PAGE_DEFAULTS = __PAGE_DEFAULTS_JSON__;
    function applySwipeTheme(theme) {
      const next = theme === 'dark' ? 'dark' : 'light';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('swipe-review:theme', next); } catch (_e) {}
      document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
        if (!btn.querySelector('svg')) btn.textContent = next === 'dark' ? '☀️' : '🌓';
        btn.setAttribute('aria-label', next === 'dark' ? '切换到浅色主题' : '切换到深色主题');
        btn.setAttribute('title', next === 'dark' ? '切换到浅色主题' : '切换到深色主题');
      });
      document.querySelectorAll('[data-theme-option]').forEach(btn => {
        const active = btn.dataset.themeOption === next;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    }
    window.toggleSwipeTheme = function() {
      const cur = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
      applySwipeTheme(cur === 'dark' ? 'light' : 'dark');
    };
    const PALETTE_STORAGE_KEY = 'swipe-review:palette';
    const SWIPE_PALETTES = __PALETTE_META_JSON__;
    const SWIPE_PALETTE_IDS = SWIPE_PALETTES.map(p => p.id);
    window.SWIPE_PALETTES = SWIPE_PALETTES;
    function normalizeSwipePalette(palette) {
      return typeof palette === 'string' && SWIPE_PALETTE_IDS.includes(palette) ? palette : 'forest';
    }
    function syncSwipePaletteButtons(activeId) {
      document.querySelectorAll('[data-palette-option]').forEach(btn => {
        const active = btn.dataset.paletteOption === activeId;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    }
    function getDefaultSwipePalette() {
      const d = window.SWIPE_PAGE_DEFAULTS;
      return normalizeSwipePalette(d && d.palette);
    }
    window.getSwipePalette = function() {
      try {
        const fromDom = document.documentElement && document.documentElement.dataset ? document.documentElement.dataset.palette : '';
        if (typeof fromDom === 'string' && SWIPE_PALETTE_IDS.includes(fromDom)) return fromDom;
        const saved = localStorage.getItem(PALETTE_STORAGE_KEY);
        if (typeof saved === 'string' && SWIPE_PALETTE_IDS.includes(saved)) return saved;
        return getDefaultSwipePalette();
      } catch (_e) {
        return getDefaultSwipePalette();
      }
    };
    window.applySwipePalette = function(palette) {
      const next = normalizeSwipePalette(palette);
      if (document.documentElement && document.documentElement.dataset) {
        document.documentElement.dataset.palette = next;
      }
      try { localStorage.setItem(PALETTE_STORAGE_KEY, next); } catch (_e) {}
      syncSwipePaletteButtons(next);
      return next;
    };
    function isPlainObject(v) {
      return Boolean(v) && typeof v === 'object' && !Array.isArray(v);
    }
    function cloneFallbackValue(val) {
      if (Array.isArray(val)) return val.map(cloneFallbackValue);
      if (isPlainObject(val)) {
        const out = {};
        Object.keys(val).forEach(k => { out[k] = cloneFallbackValue(val[k]); });
        return out;
      }
      return val;
    }
    function sanitizeStateObject(parsed, fallback) {
      const base = isPlainObject(fallback) ? cloneFallbackValue(fallback) : {};
      if (!isPlainObject(parsed)) return base;
      Object.keys(parsed).forEach(k => {
        const pv = parsed[k];
        if (!Object.prototype.hasOwnProperty.call(base, k)) {
          base[k] = pv;
          return;
        }
        const fv = base[k];
        if (Array.isArray(fv)) {
          if (Array.isArray(pv)) base[k] = pv;
        } else if (isPlainObject(fv)) {
          if (isPlainObject(pv)) base[k] = Object.assign({}, fv, pv);
        } else if (typeof fv === 'string' || typeof fv === 'boolean') {
          if (typeof pv === typeof fv) base[k] = pv;
        } else if (typeof fv === 'number') {
          if (typeof pv === 'number' && Number.isFinite(pv)) base[k] = pv;
        } else {
          base[k] = pv;
        }
      });
      return base;
    }
    function loadState(fallback) {
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw) return cloneFallbackValue(fallback);
        const parsed = JSON.parse(raw);
        return sanitizeStateObject(parsed, fallback);
      } catch (_e) {
        return cloneFallbackValue(fallback);
      }
    }
    let _pendingSaveStateObj = null;
    let _pendingSaveStateTimer = null;
    function saveState(obj) {
      _pendingSaveStateObj = null;
      if (_pendingSaveStateTimer) {
        clearTimeout(_pendingSaveStateTimer);
        _pendingSaveStateTimer = null;
      }
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); } catch (_e) {}
    }
    function flushPendingSaveState() {
      if (_pendingSaveStateTimer) {
        clearTimeout(_pendingSaveStateTimer);
        _pendingSaveStateTimer = null;
      }
      if (_pendingSaveStateObj !== null) {
        const target = _pendingSaveStateObj;
        _pendingSaveStateObj = null;
        try { localStorage.setItem(STORAGE_KEY, JSON.stringify(target)); } catch (_e) {}
      }
    }
    function scheduleSaveState(obj, delayMs) {
      _pendingSaveStateObj = obj;
      if (_pendingSaveStateTimer) clearTimeout(_pendingSaveStateTimer);
      _pendingSaveStateTimer = setTimeout(flushPendingSaveState, typeof delayMs === 'number' ? delayMs : 250);
    }
    window.flushPendingSaveState = flushPendingSaveState;
    window.scheduleSaveState = scheduleSaveState;
    window.swipeDebounce = function(fn, ms) {
      let timer = null;
      let lastArgs = null;
      let lastThis = null;
      const debounced = function() {
        lastArgs = arguments;
        lastThis = this;
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => {
          timer = null;
          const a = lastArgs;
          const t = lastThis;
          lastArgs = null;
          lastThis = null;
          fn.apply(t, a);
        }, ms);
      };
      debounced.flush = function() {
        if (!timer) return;
        clearTimeout(timer);
        timer = null;
        const a = lastArgs;
        const t = lastThis;
        lastArgs = null;
        lastThis = null;
        fn.apply(t, a);
      };
      debounced.cancel = function() {
        if (timer) {
          clearTimeout(timer);
          timer = null;
        }
        lastArgs = null;
        lastThis = null;
      };
      return debounced;
    };
    window.swipePrefersReducedMotion = function() {
      try {
        return Boolean(typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
      } catch (_e) {
        return false;
      }
    };
    window.scrollPaneToChild = function(pane, child, options) {
      if (!child) return;
      const reduced = window.swipePrefersReducedMotion();
      const behavior = reduced ? 'auto' : 'smooth';
      if (pane && typeof pane.scrollTo === 'function' && typeof pane.getBoundingClientRect === 'function' && typeof child.getBoundingClientRect === 'function') {
        const pRect = pane.getBoundingClientRect();
        const cRect = child.getBoundingClientRect();
        const pad = (options && typeof options.padding === 'number') ? options.padding : 20;
        const top = pane.scrollTop + (cRect.top - pRect.top) - pad;
        pane.scrollTo({ top: Math.max(0, top), behavior });
      } else if (typeof child.scrollIntoView === 'function') {
        child.scrollIntoView({ behavior, block: (options && options.block) || 'nearest' });
      }
    };
    window.swipeEscapeSelector = function(val) {
      const s = String(val == null ? '' : val);
      if (typeof CSS !== 'undefined' && typeof CSS.escape === 'function') return CSS.escape(s);
      return s.replace(/([\s!"#$%&'()*+,./:;<=>?@[\\\]^`{|}~])/g, '\\$1');
    };
    window.onSwipeStorageSync = function(callback) {
      if (typeof callback !== 'function' || typeof window === 'undefined' || typeof window.addEventListener !== 'function') return () => {};
      const handler = ev => {
        if (!ev || ev.key === STORAGE_KEY || ev.key === null) callback(ev);
      };
      window.addEventListener('storage', handler);
      return () => {
        if (typeof window.removeEventListener === 'function') window.removeEventListener('storage', handler);
      };
    };
    window.SwipeFocusTrap = (() => {
      const stack = [];
      const FOCUSABLE_SEL = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
      function getFocusable(container) {
        if (!container || typeof container.querySelectorAll !== 'function') return [];
        return [...container.querySelectorAll(FOCUSABLE_SEL)].filter(el => {
          if (el.hidden) return false;
          if (el.closest && el.closest('[hidden]')) return false;
          return true;
        });
      }
      function onKeydown(ev) {
        if (ev.key !== 'Tab' || !stack.length) return;
        const top = stack[stack.length - 1];
        const items = getFocusable(top.container);
        if (!items.length) return;
        const first = items[0];
        const last = items[items.length - 1];
        const active = document.activeElement;
        if (ev.shiftKey) {
          if (active === first || !top.container.contains || !top.container.contains(active)) {
            ev.preventDefault();
            last.focus();
          }
        } else if (active === last || !top.container.contains || !top.container.contains(active)) {
          ev.preventDefault();
          first.focus();
        }
      }
      return {
        activate(container, opts) {
          if (!container) return;
          const existing = stack.findIndex(item => item.container === container);
          if (existing >= 0) stack.splice(existing, 1);
          const returnFocusTo = (opts && opts.returnFocusTo) || document.activeElement || null;
          stack.push({ container, returnFocusTo });
          if (stack.length === 1 && typeof document.addEventListener === 'function') {
            document.addEventListener('keydown', onKeydown, true);
          }
          const items = getFocusable(container);
          const initial = (opts && opts.initialFocus) || items[0] || null;
          if (initial && typeof initial.focus === 'function') {
            try { initial.focus(); } catch (_e) {}
          }
        },
        deactivate(container, opts) {
          const idx = container ? stack.findIndex(item => item.container === container) : stack.length - 1;
          if (idx < 0) return;
          const entry = stack.splice(idx, 1)[0];
          if (!stack.length && typeof document.removeEventListener === 'function') {
            document.removeEventListener('keydown', onKeydown, true);
          }
          const skipRestore = opts && opts.restoreFocus === false;
          if (!skipRestore && entry && entry.returnFocusTo && typeof entry.returnFocusTo.focus === 'function') {
            try { entry.returnFocusTo.focus(); } catch (_e) {}
          }
        },
      };
    })();
    window.isSwipeCopyFallbackOpen = function() {
      const modal = typeof document !== 'undefined' ? document.getElementById('copy-fallback-modal') : null;
      return Boolean(modal && !modal.hidden);
    };
    window.closeSwipeCopyFallbackModal = function() {
      if (typeof document === 'undefined') return;
      const modal = document.getElementById('copy-fallback-modal');
      const backdrop = document.getElementById('copy-fallback-backdrop');
      if (modal) modal.hidden = true;
      if (backdrop) backdrop.hidden = true;
      if (modal && window.SwipeFocusTrap) window.SwipeFocusTrap.deactivate(modal);
    };
    window.openSwipeCopyFallbackModal = function(text, filename) {
      if (typeof document === 'undefined' || !document.body) return;
      let backdrop = document.getElementById('copy-fallback-backdrop');
      let modal = document.getElementById('copy-fallback-modal');
      if (!backdrop) {
        backdrop = document.createElement('div');
        backdrop.id = 'copy-fallback-backdrop';
        backdrop.className = 'copy-fallback-backdrop';
        backdrop.hidden = true;
        document.body.appendChild(backdrop);
      }
      if (!modal) {
        modal = document.createElement('section');
        modal.id = 'copy-fallback-modal';
        modal.className = 'copy-fallback-modal';
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
        modal.setAttribute('aria-labelledby', 'copy-fallback-title');
        modal.hidden = true;
        modal.innerHTML =
          '<div class="about-modal-head">' +
          '<h3 class="about-modal-title" id="copy-fallback-title">手动复制或下载</h3>' +
          '<button type="button" class="about-modal-close" data-copy-fallback-close aria-label="关闭弹窗">关闭 Esc</button>' +
          '</div>' +
          '<p class="about-modal-desc">当前浏览器限制自动写入剪贴板。文本已为你全选，可按 Ctrl/Cmd+C 复制，或直接下载为 .md 文件。</p>' +
          '<textarea class="copy-fallback-textarea" id="copy-fallback-textarea" rows="8" readonly aria-label="待复制文本"></textarea>' +
          '<div class="copy-fallback-actions">' +
          '<button type="button" class="btn-ghost" id="copy-fallback-retry-btn">重新尝试复制</button>' +
          '<button type="button" class="btn-primary" id="copy-fallback-download-btn">下载 .md 文件</button>' +
          '</div>';
        document.body.appendChild(modal);
        const closeModal = () => {
          modal.hidden = true;
          backdrop.hidden = true;
          if (window.SwipeFocusTrap) window.SwipeFocusTrap.deactivate(modal);
        };
        modal.querySelector('[data-copy-fallback-close]').addEventListener('click', closeModal);
        backdrop.addEventListener('click', closeModal);
        document.addEventListener('keydown', ev => {
          if (ev.key === 'Escape' && !ev.defaultPrevented && !modal.hidden) {
            ev.preventDefault();
            ev.stopImmediatePropagation();
            closeModal();
          }
        }, true);
        modal.querySelector('#copy-fallback-retry-btn').addEventListener('click', () => {
          const ta = modal.querySelector('#copy-fallback-textarea');
          if (!ta) return;
          ta.focus();
          ta.select();
          let ok = false;
          try { ok = Boolean(document.execCommand('copy')); } catch (_e) { ok = false; }
          if (ok) {
            const btn = modal.querySelector('#copy-fallback-retry-btn');
            if (btn) btn.textContent = '已复制到剪贴板';
            setTimeout(() => { if (btn) btn.textContent = '重新尝试复制'; }, 1500);
          }
        });
        modal.querySelector('#copy-fallback-download-btn').addEventListener('click', () => {
          const ta = modal.querySelector('#copy-fallback-textarea');
          const content = ta ? ta.value : '';
          const dlName = modal.dataset.filename || 'swipe-review-export.md';
          try {
            const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = dlName;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          } catch (_e) {}
        });
      }
      const safeName = filename || ((document.title || 'swipe-review').replace(/[\\/:*?"<>|]+/g, '-').slice(0, 48) + '.md');
      modal.dataset.filename = safeName.endsWith('.md') ? safeName : `${safeName}.md`;
      const ta = modal.querySelector('#copy-fallback-textarea');
      if (ta) ta.value = text;
      backdrop.hidden = false;
      modal.hidden = false;
      if (window.SwipeFocusTrap) {
        window.SwipeFocusTrap.activate(modal, { initialFocus: ta });
      }
      if (ta) {
        ta.focus();
        ta.select();
      }
    };
    function copyText(text, btn, filename) {
      if (btn && btn.dataset && !btn.dataset.origLabel) {
        btn.dataset.origLabel = btn.textContent;
      }
      const orig = (btn && btn.dataset && btn.dataset.origLabel) ? btn.dataset.origLabel : (btn ? btn.textContent : '');
      const done = () => {
        if (!btn) return;
        if (btn._copyResetTimer) clearTimeout(btn._copyResetTimer);
        btn.textContent = '已复制到剪贴板';
        btn._copyResetTimer = setTimeout(() => {
          btn.textContent = orig;
          btn._copyResetTimer = null;
        }, 1500);
      };
      if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done, filename));
      } else {
        fallbackCopy(text, done, filename);
      }
    }
    function fallbackCopy(text, done, filename) {
      let ok = false;
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        ta.style.left = '-9999px';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        try { ok = Boolean(document.execCommand('copy')); } catch (_e) { ok = false; }
        document.body.removeChild(ta);
      } catch (_e) {
        ok = false;
      }
      if (ok) {
        done();
      } else if (typeof window.openSwipeCopyFallbackModal === 'function') {
        window.openSwipeCopyFallbackModal(text, filename);
      }
    }
    window.showSwipeToast = (() => {
      let toastEl = null;
      let timer = null;
      return function(message, opts) {
        if (typeof document === 'undefined' || !document.body) return;
        const o = opts && typeof opts === 'object' ? opts : {};
        if (!toastEl) {
          toastEl = document.createElement('div');
          toastEl.id = 'swipe-toast';
          toastEl.className = 'swipe-toast';
          toastEl.setAttribute('role', 'status');
          toastEl.setAttribute('aria-live', 'polite');
          toastEl.hidden = true;
          document.body.appendChild(toastEl);
        }
        if (timer) {
          clearTimeout(timer);
          timer = null;
        }
        toastEl.innerHTML = '';
        const msgSpan = document.createElement('span');
        msgSpan.className = 'swipe-toast-msg';
        msgSpan.textContent = String(message || '');
        toastEl.appendChild(msgSpan);
        if (typeof o.onUndo === 'function') {
          const undoBtn = document.createElement('button');
          undoBtn.type = 'button';
          undoBtn.className = 'swipe-toast-undo';
          undoBtn.textContent = o.undoLabel || '撤销';
          undoBtn.addEventListener('click', () => {
            if (timer) {
              clearTimeout(timer);
              timer = null;
            }
            toastEl.hidden = true;
            o.onUndo();
          });
          toastEl.appendChild(undoBtn);
        }
        toastEl.hidden = false;
        const ms = typeof o.durationMs === 'number' ? o.durationMs : 2800;
        timer = setTimeout(() => {
          toastEl.hidden = true;
          timer = null;
        }, ms);
      };
    })();
    window.getEffectiveClozeDefault = function() {
      try {
        const saved = localStorage.getItem('swipe-review:cloze-default');
        if (saved === 'hidden' || saved === 'revealed') return saved;
      } catch (_e) {}
      const d = window.SWIPE_PAGE_DEFAULTS;
      if (d && (d.cloze_default === 'hidden' || d.cloze_default === 'revealed')) return d.cloze_default;
      return 'hidden';
    };
    function syncClozeChipAria(chip) {
      if (!chip || typeof chip.setAttribute !== 'function') return;
      const revealed = Boolean(chip.dataset && chip.dataset.revealed === 'true');
      chip.setAttribute('aria-pressed', revealed ? 'true' : 'false');
      chip.setAttribute('aria-label', revealed ? '点击重新遮罩挖空内容' : '点击揭晓挖空内容');
      chip.setAttribute('title', revealed ? '点击重新遮罩（或按空格）' : '点击揭晓（或按空格）');
    }
    window.syncClozeChipAria = syncClozeChipAria;
    function escapeHtml(str) {
      return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }
    const MATH_INPUT_MODE_KEY = 'swipe-review:math-input-mode';
    function getDefaultMathMode() {
      const d = window.SWIPE_PAGE_DEFAULTS;
      return (d && d.math_input_mode === 'latex') ? 'latex' : 'typst';
    }
    function getPreferredMathMode() {
      try {
        const saved = localStorage.getItem(MATH_INPUT_MODE_KEY);
        if (saved === 'latex' || saved === 'typst') return saved;
        return getDefaultMathMode();
      } catch (_e) {
        return getDefaultMathMode();
      }
    }
    function setPreferredMathMode(mode) {
      const next = mode === 'latex' ? 'latex' : 'typst';
      try { localStorage.setItem(MATH_INPUT_MODE_KEY, next); } catch (_e) {}
    }
    const SFX_CAT_LABELS = { nav: '翻页', success: '做对', tap: '按键', idle: '提醒' };
    const SFX_STYLE_LABELS = {
      nav: { default: '柔和', paper: '纸张', marimba: '木琴', bubble: '水滴' },
      success: { default: '三和弦', chime: '风铃', arcade: '游戏', bell: '钢琴' },
      tap: { default: '轻点', mech: '机械轴', wood: '木鱼', drop: '露珠' },
      idle: { default: '滴滴', chime: '钟声', soft: '轻唤', radar: '三连滴' },
    };
    const SFX_VALID_STYLES = {
      nav: ['default', 'paper', 'marimba', 'bubble'],
      success: ['default', 'chime', 'arcade', 'bell'],
      tap: ['default', 'mech', 'wood', 'drop'],
      idle: ['default', 'chime', 'soft', 'radar'],
    };
    window.buildSwipePreferenceDiff = function(currentPrefs, options) {
      const cur = currentPrefs && typeof currentPrefs === 'object' ? currentPrefs : {};
      const opts = options && typeof options === 'object' ? options : {};
      const base = (opts.baseDefaults && typeof opts.baseDefaults === 'object') ? opts.baseDefaults : (window.SWIPE_PAGE_DEFAULTS || {});
      const allowedKeys = Array.isArray(opts.keys) ? new Set(opts.keys) : null;
      const hasKey = k => !allowedKeys || allowedKeys.has(k);
      const lines = [];
      const patch = {};

      if (hasKey('theme') && (cur.theme === 'dark' || cur.theme === 'light')) {
        const initTheme = opts.initialTheme || window.__SWIPE_INITIAL_THEME;
        const baseTheme = (base.theme === 'dark' || base.theme === 'light') ? base.theme : (initTheme === 'dark' ? 'dark' : 'light');
        if (cur.theme !== baseTheme) {
          lines.push(`- 明暗主题：${cur.theme === 'dark' ? '深色' : '浅色'}（theme: "${cur.theme}"）`);
          patch.theme = cur.theme;
        }
      }

      if (hasKey('palette') && typeof cur.palette === 'string') {
        const curPalette = normalizeSwipePalette(cur.palette);
        const basePalette = normalizeSwipePalette(base.palette);
        if (curPalette !== basePalette) {
          const palMeta = (Array.isArray(window.SWIPE_PALETTES) ? window.SWIPE_PALETTES : []).find(p => p.id === curPalette);
          const palLabel = palMeta && palMeta.label ? palMeta.label : curPalette;
          lines.push(`- 护眼配色：${palLabel}（palette: "${curPalette}"）`);
          patch.palette = curPalette;
        }
      }

      if (hasKey('sound') || hasKey('sound_volume')) {
        const rawBaseVol = (typeof base.sound_volume === 'number' && Number.isFinite(base.sound_volume)) ? Math.round(Math.min(200, Math.max(0, base.sound_volume))) : 100;
        const baseSound = rawBaseVol === 0 ? false : (base.sound !== false);
        const hasCurVol = typeof cur.sound_volume === 'number' && Number.isFinite(cur.sound_volume);
        const curVol = hasCurVol ? Math.round(Math.min(200, Math.max(0, cur.sound_volume))) : rawBaseVol;
        const curSound = (hasKey('sound_volume') && curVol === 0) ? false : (typeof cur.sound === 'boolean' ? cur.sound : baseSound);
        if (hasKey('sound_volume') && curVol === 0 && (rawBaseVol !== 0 || baseSound !== false)) {
          lines.push('- 音效音量：0% / 静音（sound: false, sound_volume: 0）');
          patch.sound = false;
          patch.sound_volume = 0;
        } else {
          if (hasKey('sound') && curSound !== baseSound) {
            lines.push(`- 音效开关：${curSound ? '开启' : '静音'}（sound: ${curSound}）`);
            patch.sound = curSound;
          }
          if (hasKey('sound_volume') && curVol !== rawBaseVol) {
            const boost = curVol > 100 ? '（增益）' : '';
            lines.push(`- 音效音量：${curVol}%${boost}（sound_volume: ${curVol}）`);
            patch.sound_volume = curVol;
          }
        }
      }

      if ((hasKey('idle_remind_min') || hasKey('idle_remind_sec')) && (
        (typeof cur.idle_remind_sec === 'number' && Number.isFinite(cur.idle_remind_sec)) ||
        (typeof cur.idle_remind_min === 'number' && Number.isFinite(cur.idle_remind_min))
      )) {
        const toIdleSec = (secVal, minVal) => {
          if (typeof secVal === 'number' && Number.isFinite(secVal)) {
            return secVal <= 0 ? 0 : Math.round(Math.min(3600, Math.max(10, secVal)));
          }
          if (typeof minVal === 'number' && Number.isFinite(minVal)) {
            return minVal <= 0 ? 0 : Math.round(Math.min(3600, Math.max(10, minVal * 60)));
          }
          return 0;
        };
        const formatIdlePrefLabel = sec => {
          if (sec <= 0) return '关';
          if (sec % 60 === 0) return `${sec / 60} 分钟`;
          if (sec < 60) return `${sec} 秒`;
          return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
        };
        const baseSec = toIdleSec(base.idle_remind_sec, base.idle_remind_min);
        const curSec = toIdleSec(cur.idle_remind_sec, cur.idle_remind_min);
        if (curSec !== baseSec) {
          const label = formatIdlePrefLabel(curSec);
          if (curSec % 60 === 0) {
            const mins = curSec / 60;
            lines.push(`- 久未操作提醒：${label}（idle_remind_min: ${mins}）`);
            patch.idle_remind_min = mins;
          } else {
            lines.push(`- 久未操作提醒：${label}（idle_remind_sec: ${curSec}）`);
            patch.idle_remind_sec = curSec;
          }
        }
      }

      if (hasKey('idle_remind_continuous') && typeof cur.idle_remind_continuous === 'boolean') {
        const baseCont = Boolean(base.idle_remind_continuous);
        if (cur.idle_remind_continuous !== baseCont) {
          lines.push(`- 走神提醒持续响铃：${cur.idle_remind_continuous ? '开启' : '关闭'}（idle_remind_continuous: ${cur.idle_remind_continuous}）`);
          patch.idle_remind_continuous = cur.idle_remind_continuous;
        }
      }

      if (hasKey('idle_remind_exercise_mode') && (cur.idle_remind_exercise_mode === 'same' || cur.idle_remind_exercise_mode === 'extend' || cur.idle_remind_exercise_mode === 'pause')) {
        const baseExMode = (base.idle_remind_exercise_mode === 'extend' || base.idle_remind_exercise_mode === 'pause') ? base.idle_remind_exercise_mode : 'same';
        if (cur.idle_remind_exercise_mode !== baseExMode) {
          const exModeLabels = { same: '同平时', extend: '延长 2 倍', pause: '暂停' };
          lines.push(`- 做题时走神提醒：${exModeLabels[cur.idle_remind_exercise_mode]}（idle_remind_exercise_mode: "${cur.idle_remind_exercise_mode}"）`);
          patch.idle_remind_exercise_mode = cur.idle_remind_exercise_mode;
        }
      }

      if (hasKey('sound_presets') && cur.sound_presets && typeof cur.sound_presets === 'object') {
        const basePresets = base.sound_presets && typeof base.sound_presets === 'object' ? base.sound_presets : {};
        const changedPresets = {};
        const descParts = [];
        Object.keys(SFX_VALID_STYLES).forEach(cat => {
          const optsList = SFX_VALID_STYLES[cat];
          const baseVal = optsList.includes(basePresets[cat]) ? basePresets[cat] : 'default';
          const curVal = optsList.includes(cur.sound_presets[cat]) ? cur.sound_presets[cat] : 'default';
          if (curVal !== baseVal) {
            changedPresets[cat] = curVal;
            const catLabel = SFX_CAT_LABELS[cat] || cat;
            const styleLabel = (SFX_STYLE_LABELS[cat] && SFX_STYLE_LABELS[cat][curVal]) || curVal;
            descParts.push(`${catLabel}=${styleLabel}`);
          }
        });
        if (descParts.length) {
          lines.push(`- 自定义音效：${descParts.join('、')}（sound_presets: ${JSON.stringify(changedPresets)}）`);
          patch.sound_presets = changedPresets;
        }
      }

      if (hasKey('math_input_mode') && (cur.math_input_mode === 'typst' || cur.math_input_mode === 'latex')) {
        const baseMath = base.math_input_mode === 'latex' ? 'latex' : 'typst';
        if (cur.math_input_mode !== baseMath) {
          lines.push(`- 默认公式输入：${cur.math_input_mode === 'latex' ? 'LaTeX' : 'Typst'}（math_input_mode: "${cur.math_input_mode}"）`);
          patch.math_input_mode = cur.math_input_mode;
        }
      }

      if (hasKey('show_timer') && typeof cur.show_timer === 'boolean') {
        const baseShow = base.show_timer !== false;
        if (cur.show_timer !== baseShow) {
          lines.push(`- 顶栏计时器：${cur.show_timer ? '显示' : '隐藏'}（show_timer: ${cur.show_timer}）`);
          patch.show_timer = cur.show_timer;
        }
      }

      if (hasKey('cloze_default') && (cur.cloze_default === 'hidden' || cur.cloze_default === 'revealed')) {
        const baseCloze = base.cloze_default === 'revealed' ? 'revealed' : 'hidden';
        if (cur.cloze_default !== baseCloze) {
          lines.push(`- 默认挖空显示：${cur.cloze_default === 'revealed' ? '默认展开' : '默认遮挡'}（cloze_default: "${cur.cloze_default}"）`);
          patch.cloze_default = cur.cloze_default;
        }
      }

      if (!lines.length) {
        return { lines: [], patch: {}, sectionLines: [] };
      }
      return {
        lines,
        patch,
        sectionLines: [
          '【偏好设置变更（供下次生成默认沿用）】',
          ...lines,
          `下次 JSON 建议 preferences：${JSON.stringify(patch)}`,
        ],
      };
    };
__STUDY_FORMULA_JS__
    const SWIPE_KATEX_OPTIONS = {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false }
      ],
      throwOnError: false,
      strict: errorCode => (errorCode === 'htmlExtension' ? 'ignore' : 'warn'),
      trust: ctx => Boolean(
        ctx &&
        ctx.command === '\\htmlClass' &&
        (ctx.class === 'cloze-chip cloze-math' || ctx.class === 'cloze-inner')
      ),
      macros: {
        '\\swipeCloze': '\\htmlClass{cloze-chip cloze-math}{\\htmlClass{cloze-inner}{#1}}'
      }
    };
    window.SWIPE_KATEX_OPTIONS = SWIPE_KATEX_OPTIONS;
    function splitOfflineSwipeClozes(raw) {
      const parts = [];
      const marker = '\\swipeCloze{';
      let i = 0;
      let buf = '';
      while (i < raw.length) {
        const hasOuterBrace = raw[i] === '{' && raw.startsWith(marker, i + 1);
        const isDirect = !hasOuterBrace && raw.startsWith(marker, i);
        if (hasOuterBrace || isDirect) {
          const openBraceIdx = (hasOuterBrace ? i + 1 : i) + marker.length - 1;
          let depth = 1;
          let j = openBraceIdx + 1;
          while (j < raw.length && depth > 0) {
            if (raw[j] === '\\' && j + 1 < raw.length) {
              j += 2;
              continue;
            }
            if (raw[j] === '{') depth += 1;
            else if (raw[j] === '}') depth -= 1;
            j += 1;
          }
          if (depth === 0) {
            const inner = raw.slice(openBraceIdx + 1, j - 1);
            let endIdx = j;
            if (hasOuterBrace && raw[endIdx] === '}') endIdx += 1;
            if (buf) {
              parts.push({ type: 'text', value: buf });
              buf = '';
            }
            parts.push({ type: 'cloze', value: inner });
            i = endIdx;
            continue;
          }
        }
        buf += raw[i];
        i += 1;
      }
      if (buf) parts.push({ type: 'text', value: buf });
      return parts;
    }
    function hydrateOfflineSwipeClozes(root) {
      const scope = root && root.querySelectorAll ? root : document;
      const containers = scope.querySelectorAll('.math-tex, .math-block');
      containers.forEach(el => {
        if (!el || el.querySelector('.katex')) return;
        const raw = el.dataset && el.dataset.rawTex ? el.dataset.rawTex : (el.textContent || '');
        if (!raw.includes('\\swipeCloze{')) return;
        if (el.dataset && !el.dataset.rawTex) el.dataset.rawTex = raw;
        const segs = splitOfflineSwipeClozes(raw);
        if (!segs.some(s => s.type === 'cloze')) return;
        el.innerHTML = '';
        segs.forEach(seg => {
          if (seg.type === 'text') {
            el.appendChild(document.createTextNode(seg.value));
          } else {
            const chip = document.createElement('span');
            chip.className = 'cloze-chip cloze-math';
            chip.setAttribute('role', 'button');
            chip.setAttribute('tabindex', '0');
            const inner = document.createElement('span');
            inner.className = 'cloze-inner';
            inner.textContent = seg.value;
            chip.appendChild(inner);
            el.appendChild(chip);
          }
        });
      });
    }
    function restoreOfflineRawTex(root) {
      const scope = root && root.querySelectorAll ? root : document;
      scope.querySelectorAll('[data-raw-tex]').forEach(el => {
        if (el.dataset && el.dataset.rawTex) {
          el.textContent = el.dataset.rawTex;
          delete el.dataset.rawTex;
        }
      });
    }
    function showOfflineMathBanner() {
      if (typeof document === 'undefined' || !document.body) return;
      if (document.getElementById('offline-math-banner')) return;
      const banner = document.createElement('div');
      banner.id = 'offline-math-banner';
      banner.className = 'offline-math-banner';
      banner.setAttribute('role', 'status');
      const msg = document.createElement('span');
      msg.textContent = '离线源码模式（数学公式库未加载，挖空仍可点击查看）';
      const closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.className = 'offline-math-close';
      closeBtn.setAttribute('aria-label', '关闭离线提示');
      closeBtn.textContent = '✕';
      closeBtn.addEventListener('click', () => banner.remove());
      banner.appendChild(msg);
      banner.appendChild(closeBtn);
      document.body.insertBefore(banner, document.body.firstChild);
    }
    function hideOfflineMathBanner() {
      const existing = typeof document !== 'undefined' && document.getElementById ? document.getElementById('offline-math-banner') : null;
      if (existing) existing.remove();
    }
    function hydrateMathClozes(root) {
      const scope = root && root.querySelectorAll ? root : document;
      const defRevealed = window.getEffectiveClozeDefault() === 'revealed';
      scope.querySelectorAll('.katex-html .cloze-chip.cloze-math, .cloze-chip.cloze-math').forEach(chip => {
        if (!chip.hasAttribute('data-revealed')) {
          chip.dataset.revealed = defRevealed ? 'true' : 'false';
        }
        chip.setAttribute('role', 'button');
        chip.setAttribute('tabindex', '0');
        syncClozeChipAria(chip);
      });
    }
    const MIN_DISPLAY_MATH_SCALE = 0.68;
    window.fitDisplayFormulas = function(root) {
      const scope = root && root.querySelectorAll ? root : document;
      if (!scope || !scope.querySelectorAll) return;
      const displays = scope.querySelectorAll('.katex-display');
      displays.forEach(displayEl => {
        const katexEl = displayEl.querySelector(':scope > .katex') || displayEl.querySelector('.katex');
        if (!katexEl) return;
        const availWidth = displayEl.clientWidth - 4;
        if (availWidth <= 40) return;
        katexEl.style.fontSize = '';
        displayEl.classList.remove('is-math-overflow');
        delete displayEl.dataset.mathScale;
        const naturalWidth = katexEl.scrollWidth;
        if (naturalWidth > availWidth + 1) {
          const rawRatio = availWidth / naturalWidth;
          if (rawRatio >= MIN_DISPLAY_MATH_SCALE) {
            const scale = Math.max(MIN_DISPLAY_MATH_SCALE, Math.min(1, rawRatio * 0.985));
            katexEl.style.fontSize = `${(scale * 100).toFixed(1)}%`;
            displayEl.dataset.mathScale = scale.toFixed(2);
          } else {
            katexEl.style.fontSize = `${(MIN_DISPLAY_MATH_SCALE * 100).toFixed(1)}%`;
            displayEl.dataset.mathScale = MIN_DISPLAY_MATH_SCALE.toFixed(2);
            displayEl.classList.add('is-math-overflow');
          }
        }
      });
    };
    let _mathResizeTimer = null;
    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
      window.addEventListener('resize', () => {
        if (_mathResizeTimer !== null) clearTimeout(_mathResizeTimer);
        _mathResizeTimer = setTimeout(() => {
          _mathResizeTimer = null;
          window.fitDisplayFormulas(document);
        }, 120);
      });
    }
    if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
      document.addEventListener('toggle', ev => {
        const det = ev && ev.target;
        if (det && det.tagName === 'DETAILS' && det.open) {
          window.fitDisplayFormulas(det);
        }
      }, true);
    }
    window.renderSwipeMath = function(el) {
      const target = el || document.body;
      if (typeof renderMathInElement === 'function') {
        restoreOfflineRawTex(target);
        renderMathInElement(target, SWIPE_KATEX_OPTIONS);
        hideOfflineMathBanner();
      } else {
        hydrateOfflineSwipeClozes(target);
      }
      hydrateMathClozes(target);
      window.fitDisplayFormulas(target);
      if (typeof requestAnimationFrame === 'function') {
        requestAnimationFrame(() => window.fitDisplayFormulas(target));
      }
      try {
        if (typeof CustomEvent === 'function' && typeof document.dispatchEvent === 'function') {
          document.dispatchEvent(new CustomEvent('swipe:mathhydrated', { detail: { target } }));
        }
      } catch (_e) {}
    };
    function tryLoadFallbackCdnAssets() {
      if (typeof document === 'undefined' || !document.head) return;
      const loadScript = url => new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = url;
        s.crossOrigin = 'anonymous';
        s.onload = () => resolve();
        s.onerror = () => reject(new Error('load failed'));
        document.head.appendChild(s);
      });
      const loadStyle = url => {
        const l = document.createElement('link');
        l.rel = 'stylesheet';
        l.href = url;
        l.crossOrigin = 'anonymous';
        document.head.appendChild(l);
      };
      if (typeof renderMathInElement !== 'function') {
        const cssEl = document.querySelector('link[data-katex-css]');
        const jsEl = document.querySelector('script[data-katex-js]');
        const autoEl = document.querySelector('script[data-katex-auto]');
        const cssList = cssEl && cssEl.dataset.katexFallback ? cssEl.dataset.katexFallback.split('|').filter(Boolean) : [];
        const jsList = jsEl && jsEl.dataset.katexFallback ? jsEl.dataset.katexFallback.split('|').filter(Boolean) : [];
        const autoList = autoEl && autoEl.dataset.katexFallback ? autoEl.dataset.katexFallback.split('|').filter(Boolean) : [];
        const attempt = idx => {
          if (typeof renderMathInElement === 'function') {
            window.renderSwipeMath(document.body);
            if (typeof refreshAllTypstPreviews === 'function') refreshAllTypstPreviews();
            return;
          }
          if (idx >= jsList.length || idx >= autoList.length) {
            showOfflineMathBanner();
            return;
          }
          if (cssList[idx]) loadStyle(cssList[idx]);
          loadScript(jsList[idx])
            .then(() => loadScript(autoList[idx]))
            .then(() => {
              if (typeof renderMathInElement === 'function') {
                window.renderSwipeMath(document.body);
                if (typeof refreshAllTypstPreviews === 'function') refreshAllTypstPreviews();
              } else {
                attempt(idx + 1);
              }
            })
            .catch(() => attempt(idx + 1));
        };
        if (jsList.length && autoList.length) {
          attempt(0);
        } else {
          showOfflineMathBanner();
        }
      }
      if (typeof window.typst2tex !== 'function') {
        const t2tEl = document.querySelector('script[data-tex2typst-js]');
        const t2tList = t2tEl && t2tEl.dataset.tex2typstFallback ? t2tEl.dataset.tex2typstFallback.split('|').filter(Boolean) : [];
        const tryT2t = idx => {
          if (typeof window.typst2tex === 'function' || idx >= t2tList.length) return;
          loadScript(t2tList[idx])
            .then(() => {
              if (typeof refreshAllTypstPreviews === 'function') refreshAllTypstPreviews();
            })
            .catch(() => tryT2t(idx + 1));
        };
        if (t2tList.length) tryT2t(0);
      }
    }
    function initMiniTimers() {
      const controls = [...document.querySelectorAll('[data-mini-timer]')];
      if (!controls.length) return;
      const showTimerDef = !(window.SWIPE_PAGE_DEFAULTS && window.SWIPE_PAGE_DEFAULTS.show_timer === false);
      controls.forEach(ctrl => {
        if (!showTimerDef) {
          ctrl.hidden = true;
          return;
        }
        const toggle = ctrl.querySelector('[data-mini-timer-toggle]');
        const readout = ctrl.querySelector('[data-mini-timer-readout]');
        const pop = ctrl.querySelector('[data-mini-timer-popover]');
        const display = ctrl.querySelector('[data-mt-display]');
        const presetsBox = ctrl.querySelector('[data-mt-presets]');
        const customInput = ctrl.querySelector('[data-mt-custom]');
        const startBtn = ctrl.querySelector('[data-mt-start]');
        const resetBtn = ctrl.querySelector('[data-mt-reset]');
        const modeBtns = [...ctrl.querySelectorAll('[data-mt-mode]')];
        const presetBtns = [...ctrl.querySelectorAll('[data-mt-min]')];
        if (!toggle || !pop || !display || !startBtn || !resetBtn) return;

        let mode = 'stopwatch';
        let status = 'idle'; // idle | running | paused | finished
        let countdownTotalMs = 15 * 60 * 1000;
        let elapsedMs = 0;
        let startTs = 0;
        let tickId = null;

        function fmt(ms) {
          const totalSec = mode === 'countdown' ? Math.ceil(Math.max(0, ms) / 1000) : Math.floor(Math.max(0, ms) / 1000);
          const hrs = Math.floor(totalSec / 3600);
          const mins = Math.floor((totalSec % 3600) / 60);
          const secs = totalSec % 60;
          const pad = n => String(n).padStart(2, '0');
          return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
        }
        function currentMs() {
          const runMs = status === 'running' ? elapsedMs + (Date.now() - startTs) : elapsedMs;
          return mode === 'countdown' ? Math.max(0, countdownTotalMs - runMs) : runMs;
        }
        function renderTimer() {
          const ms = currentMs();
          if (mode === 'countdown' && status === 'running' && ms <= 0) {
            status = 'finished';
            elapsedMs = countdownTotalMs;
            if (tickId) { clearInterval(tickId); tickId = null; }
            if (typeof window.showSwipeToast === 'function') window.showSwipeToast('⏱ 倒计时结束，休息片刻或检查进度吧');
          }
          const txt = fmt(ms);
          display.textContent = txt;
          if (readout) {
            readout.textContent = txt;
            readout.hidden = status === 'idle';
          }
          toggle.classList.toggle('is-running', status === 'running');
          toggle.classList.toggle('is-finished', status === 'finished');
          startBtn.textContent = status === 'running' ? '暂停' : (status === 'paused' ? '继续' : '开始');
        }
        function stopTick() {
          if (tickId) { clearInterval(tickId); tickId = null; }
        }
        function resetTimer() {
          stopTick();
          status = 'idle';
          elapsedMs = 0;
          renderTimer();
        }
        toggle.addEventListener('click', ev => {
          ev.stopPropagation();
          const willOpen = pop.hidden;
          pop.hidden = !willOpen;
          toggle.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
        });
        modeBtns.forEach(btn => {
          btn.addEventListener('click', () => {
            mode = btn.dataset.mtMode === 'countdown' ? 'countdown' : 'stopwatch';
            modeBtns.forEach(b => {
              const on = b.dataset.mtMode === mode;
              b.classList.toggle('active', on);
              b.setAttribute('aria-pressed', on ? 'true' : 'false');
            });
            if (presetsBox) presetsBox.hidden = mode !== 'countdown';
            resetTimer();
          });
        });
        presetBtns.forEach(btn => {
          btn.addEventListener('click', () => {
            const m = Math.max(1, Math.min(180, parseInt(btn.dataset.mtMin, 10) || 15));
            countdownTotalMs = m * 60 * 1000;
            if (customInput) customInput.value = String(m);
            presetBtns.forEach(b => b.classList.toggle('active', b === btn));
            resetTimer();
          });
        });
        if (customInput) {
          customInput.addEventListener('change', () => {
            const m = Math.max(1, Math.min(180, parseInt(customInput.value, 10) || 15));
            customInput.value = String(m);
            countdownTotalMs = m * 60 * 1000;
            presetBtns.forEach(b => b.classList.toggle('active', parseInt(b.dataset.mtMin, 10) === m));
            resetTimer();
          });
        }
        startBtn.addEventListener('click', () => {
          if (status === 'running') {
            elapsedMs += Date.now() - startTs;
            status = 'paused';
            stopTick();
          } else {
            if (status === 'finished') elapsedMs = 0;
            startTs = Date.now();
            status = 'running';
            stopTick();
            tickId = setInterval(renderTimer, 250);
          }
          renderTimer();
        });
        resetBtn.addEventListener('click', resetTimer);
        document.addEventListener('click', ev => {
          if (!pop.hidden && (!ev.target || !ctrl.contains(ev.target))) {
            pop.hidden = true;
            toggle.setAttribute('aria-expanded', 'false');
          }
        });
        document.addEventListener('keydown', ev => {
          if (ev.key === 'Escape' && !pop.hidden) {
            pop.hidden = true;
            toggle.setAttribute('aria-expanded', 'false');
            toggle.focus();
          }
        });
        renderTimer();
      });
    }
    document.addEventListener('DOMContentLoaded', () => {
      applySwipeTheme(document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light');
      document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
        btn.addEventListener('click', () => window.toggleSwipeTheme());
      });
      const activePalette = window.getSwipePalette();
      if (document.documentElement && document.documentElement.dataset) {
        document.documentElement.dataset.palette = activePalette;
      }
      syncSwipePaletteButtons(activePalette);
      const paletteControls = [...document.querySelectorAll('[data-palette-control]')];
      function closePalettePopovers(returnFocusFrom) {
        paletteControls.forEach(ctrl => {
          const pop = ctrl.querySelector('[data-palette-popover]');
          const toggle = ctrl.querySelector('[data-palette-toggle]');
          if (pop && !pop.hidden) {
            pop.hidden = true;
            pop.classList.remove('align-left');
            if (toggle) {
              toggle.setAttribute('aria-expanded', 'false');
              if (returnFocusFrom && ctrl === returnFocusFrom) toggle.focus();
            }
          }
        });
      }
      paletteControls.forEach(ctrl => {
        const toggle = ctrl.querySelector('[data-palette-toggle]');
        const pop = ctrl.querySelector('[data-palette-popover]');
        if (!toggle || !pop) return;
        toggle.addEventListener('click', ev => {
          ev.stopPropagation();
          const willOpen = pop.hidden;
          closePalettePopovers(null);
          if (willOpen) {
            pop.hidden = false;
            toggle.setAttribute('aria-expanded', 'true');
            const rect = pop.getBoundingClientRect();
            if (rect && rect.left < 8) pop.classList.add('align-left');
          }
        });
        ctrl.querySelectorAll('[data-palette-option]').forEach(opt => {
          opt.addEventListener('click', ev => {
            ev.stopPropagation();
            window.applySwipePalette(opt.dataset.paletteOption);
            closePalettePopovers(ctrl);
          });
        });
      });
      document.addEventListener('click', ev => {
        if (!paletteControls.length) return;
        const target = ev.target && ev.target.closest ? ev.target.closest('[data-palette-control]') : null;
        if (!target) closePalettePopovers(null);
      });
      document.addEventListener('keydown', ev => {
        if (ev.key !== 'Escape' || !paletteControls.length) return;
        const openCtrl = paletteControls.find(ctrl => {
          const pop = ctrl.querySelector('[data-palette-popover]');
          return pop && !pop.hidden;
        });
        if (openCtrl) closePalettePopovers(openCtrl);
      });
      const aboutModal = document.getElementById('about-modal');
      const aboutBackdrop = document.getElementById('about-modal-backdrop');
      const aboutCopyEnvBtn = document.getElementById('about-copy-env-btn');
      const aboutCopyIssueBtn = document.getElementById('about-copy-issue-prompt-btn');
      const aboutIssuePreview = document.getElementById('about-issue-preview');
      const aboutIssueTextarea = document.getElementById('about-issue-prompt-textarea');
      const aboutRecopyIssueBtn = document.getElementById('about-recopy-issue-prompt-btn');
      let aboutLastTrigger = null;
      function buildAboutEnvReport() {
        const meta = window.SWIPE_META || {};
        const rootEl = document.documentElement;
        const theme = rootEl && rootEl.dataset && rootEl.dataset.theme === 'dark' ? 'dark' : 'light';
        const palette = typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest';
        const vw = typeof window.innerWidth === 'number' ? window.innerWidth : 0;
        const vh = typeof window.innerHeight === 'number' ? window.innerHeight : 0;
        const lang = (typeof navigator !== 'undefined' && navigator.language) ? navigator.language : 'unknown';
        const ua = (typeof navigator !== 'undefined' && navigator.userAgent) ? navigator.userAgent.slice(0, 180) : 'unknown';
        const proto = (typeof location !== 'undefined' && location.protocol) ? location.protocol : 'unknown';
        return [
          `Swipe-Review: v${meta.version || ''}`,
          `页面类型: ${meta.docKindLabel || meta.docKind || 'unknown'}`,
          `主题与配色: ${theme} / ${palette}`,
          `窗口尺寸: ${vw}×${vh}`,
          `打开方式: ${proto}`,
          `语言: ${lang}`,
          `浏览器: ${ua}`,
        ].join('\n');
      }
      window.buildSwipeIssuePrompt = function() {
        const meta = window.SWIPE_META || {};
        const repoUrl = meta.repoUrl || 'https://github.com/MinzeKoi/Swipe-Review';
        const cardCtx = (typeof window.getSwipeCurrentCardContext === 'function')
          ? window.getSwipeCurrentCardContext()
          : null;
        const ctxLines = [
          `- 仓库地址：${repoUrl}`,
          `- Skill 版本：v${meta.version || ''}`,
          `- 页面类型：${meta.docKindLabel || meta.docKind || 'unknown'}`,
        ];
        if (cardCtx && (cardCtx.title || cardCtx.index)) {
          const pos = cardCtx.total ? `第 ${cardCtx.index}/${cardCtx.total} 张` : `第 ${cardCtx.index} 张`;
          const kindPart = cardCtx.kind ? `（${cardCtx.kind}）` : '';
          ctxLines.push(`- 当前卡片：${pos}${cardCtx.title ? '｜' + cardCtx.title : ''}${kindPart}`);
        }
        const envLines = buildAboutEnvReport().split('\n').filter(ln => !ln.startsWith('Swipe-Review:') && !ln.startsWith('页面类型:'));
        envLines.forEach(ln => ctxLines.push(`- ${ln}`));
        return [
          '【请在此处补充你的 Bug 现象或功能建议（可直接附上报错截图或页面截图）】',
          '',
          '',
          '---',
          '请根据我上方填写的描述与附图，帮我向 Swipe-Review 仓库创建 GitHub Issue：',
          `1. 目标仓库：${repoUrl}`,
          '2. 自动判断标签：Bug 选 `bug`，功能建议/优化选 `enhancement`（功能建议标题建议以 `【功能建议】` 开头）。',
          '3. 整理结构化内容：',
          '   - 若是 Bug：写明问题描述、复现步骤、预期行为、实际现象与排查上下文；',
          '   - 若是功能建议：写明背景与动机、建议方案与预期效果。',
          '4. 核对脱敏：不要包含本地文件路径、个人私有笔记或试卷原文。',
          `5. 直接使用 GitHub 工具在 ${repoUrl} 创建 Issue，并把创建的 Issue 链接发给我。`,
          '',
          '【自动附带的上下文信息】',
          ...ctxLines,
        ].join('\n');
      };
      window.isSwipeAboutOpen = function() {
        return Boolean(aboutModal && !aboutModal.hidden);
      };
      window.openSwipeAbout = function(triggerEl) {
        if (!aboutModal || !aboutBackdrop) return;
        closePalettePopovers(null);
        aboutLastTrigger = triggerEl || document.activeElement || null;
        aboutBackdrop.hidden = false;
        aboutModal.hidden = false;
        const closeBtn = aboutModal.querySelector('[data-about-close]');
        if (window.SwipeFocusTrap && typeof window.SwipeFocusTrap.activate === 'function') {
          window.SwipeFocusTrap.activate(aboutModal, { returnFocusTo: aboutLastTrigger, initialFocus: closeBtn });
        } else if (closeBtn && typeof closeBtn.focus === 'function') {
          closeBtn.focus();
        }
      };
      window.closeSwipeAbout = function() {
        if (!aboutModal || !aboutBackdrop || aboutModal.hidden) return;
        aboutModal.hidden = true;
        aboutBackdrop.hidden = true;
        if (aboutIssuePreview) aboutIssuePreview.hidden = true;
        const target = aboutLastTrigger;
        aboutLastTrigger = null;
        if (window.SwipeFocusTrap && typeof window.SwipeFocusTrap.deactivate === 'function') {
          window.SwipeFocusTrap.deactivate(aboutModal, { restoreFocus: false });
        }
        if (target && typeof target.focus === 'function') {
          try { target.focus(); } catch (_e) {}
        }
      };
      document.querySelectorAll('[data-about-open]').forEach(btn => {
        if (btn.dataset && btn.dataset.aboutManaged === 'true') return;
        btn.addEventListener('click', ev => {
          ev.stopPropagation();
          window.openSwipeAbout(btn);
        });
      });
      document.querySelectorAll('[data-about-close]').forEach(btn => {
        btn.addEventListener('click', ev => {
          ev.stopPropagation();
          window.closeSwipeAbout();
        });
      });
      if (aboutBackdrop) {
        aboutBackdrop.addEventListener('click', () => window.closeSwipeAbout());
      }
      if (aboutCopyEnvBtn) {
        aboutCopyEnvBtn.addEventListener('click', ev => {
          ev.stopPropagation();
          copyText(buildAboutEnvReport(), aboutCopyEnvBtn);
        });
      }
      if (aboutCopyIssueBtn) {
        aboutCopyIssueBtn.addEventListener('click', ev => {
          ev.stopPropagation();
          const prompt = window.buildSwipeIssuePrompt();
          if (aboutIssueTextarea) aboutIssueTextarea.value = prompt;
          if (aboutIssuePreview) {
            aboutIssuePreview.hidden = false;
            if (typeof aboutIssuePreview.scrollIntoView === 'function') {
              aboutIssuePreview.scrollIntoView({ block: 'nearest' });
            }
          }
          copyText(prompt, aboutCopyIssueBtn);
        });
      }
      if (aboutRecopyIssueBtn) {
        aboutRecopyIssueBtn.addEventListener('click', ev => {
          ev.stopPropagation();
          const text = aboutIssueTextarea ? aboutIssueTextarea.value : window.buildSwipeIssuePrompt();
          copyText(text, aboutRecopyIssueBtn);
        });
      }
      document.addEventListener('keydown', ev => {
        if (ev.key === 'Escape' && !ev.defaultPrevented && window.isSwipeAboutOpen()) {
          ev.preventDefault();
          window.closeSwipeAbout();
        }
      });
      document.addEventListener('click', ev => {
        const codeBtn = ev.target && ev.target.closest ? ev.target.closest('[data-copy-code]') : null;
        if (codeBtn) {
          const wrap = codeBtn.closest('.code-block-wrap');
          const codeEl = wrap ? wrap.querySelector('pre code') : null;
          if (codeEl) copyText(codeEl.textContent || '', codeBtn, 'code-snippet.md');
          return;
        }
        const chip = ev.target && ev.target.closest ? ev.target.closest('.cloze-chip') : null;
        if (!chip) return;
        const card = chip.closest('.swipe-card');
        if (card && card.classList.contains('is-inactive')) return;
        const next = chip.dataset.revealed === 'true' ? 'false' : 'true';
        chip.dataset.revealed = next;
        syncClozeChipAria(chip);
        chip.dispatchEvent(new CustomEvent('clozechange', { bubbles: true }));
      });
      document.addEventListener('keydown', ev => {
        if (ev.key !== 'Enter' && ev.key !== ' ') return;
        const chip = ev.target && ev.target.closest ? ev.target.closest('.cloze-chip') : null;
        if (!chip || document.activeElement !== chip) return;
        ev.preventDefault();
        chip.click();
      });
      const isSwipeDeck = Boolean(
        (window.SWIPE_META && window.SWIPE_META.docKind === 'day-swipe') ||
        document.getElementById('deck-viewport')
      );
      if (!isSwipeDeck) {
        const defClozeRev = window.getEffectiveClozeDefault() === 'revealed';
        document.querySelectorAll('.cloze-chip').forEach(chip => {
          chip.dataset.revealed = defClozeRev ? 'true' : 'false';
          syncClozeChipAria(chip);
        });
      }
      window.addEventListener('pagehide', flushPendingSaveState);
      window.addEventListener('blur', flushPendingSaveState);
      document.addEventListener('visibilitychange', () => {
        if (document.hidden) flushPendingSaveState();
      });
      initMiniTimers();
      window.renderSwipeMath(document.body);
      tryLoadFallbackCdnAssets();
      if (typeof refreshAllTypstPreviews === 'function') refreshAllTypstPreviews();
    });
__PAGE_SCRIPT__
