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

  const FALLBACK_STATE = {
    currentIdx: 0,
    visited: {},
    stuck: {},
    quizAnswers: {},
    evals: {},
    drafts: {},
    modes: {},
    viewMode: 'deck',
    beats: {},
    steps: {},
    clozes: {},
    notes: {},
    timeSpent: {},
    starred: {},
    weakOnly: false,
  };
  const state = loadState(FALLBACK_STATE);
  if (!state.visited) state.visited = {};
  if (!state.stuck) state.stuck = {};
  if (!state.quizAnswers) state.quizAnswers = {};
  if (!state.evals) state.evals = {};
  if (!state.drafts) state.drafts = {};
  if (!state.modes) state.modes = {};
  if (!state.beats) state.beats = {};
  if (!state.steps) state.steps = {};
  if (!state.clozes) state.clozes = {};
  if (!state.notes) state.notes = {};
  if (!state.timeSpent) state.timeSpent = {};
  if (!state.starred || typeof state.starred !== 'object' || Array.isArray(state.starred)) state.starred = {};
  state.weakOnly = Boolean(state.weakOnly);

  let storageWarningShown = false;
  function notifyStorageWriteIssue() {
    if (storageWarningShown) return;
    storageWarningShown = true;
    if (typeof window.showSwipeToast === 'function') {
      window.showSwipeToast('本地存储写入受限，刷新后本课进度可能不会保留（可在「设置 → 导出进度」备份）', { durationMs: 6000 });
    }
  }
  try {
    const probeKey = 'swipe-review:__probe__';
    localStorage.setItem(probeKey, '1');
    localStorage.removeItem(probeKey);
  } catch (_e) {
    setTimeout(notifyStorageWriteIssue, 300);
  }

  function escSel(val) {
    if (typeof window.swipeEscapeSelector === 'function') return window.swipeEscapeSelector(val);
    return String(val == null ? '' : val).replace(/([\s!"#$%&'()*+,./:;<=>?@[\\\]^`{|}~])/g, '\\$1');
  }

  function persistStateDeferred(ms = 250) {
    if (typeof window.scheduleSaveState === 'function') {
      window.scheduleSaveState(state, ms);
    } else {
      saveState(state);
    }
  }

  let currentIdx = Math.min(Math.max(parseInt(state.currentIdx || 0, 10) || 0, 0), Math.max(total - 1, 0));
  let isOverview = state.viewMode === 'overview';
  let isWeakOnly = Boolean(state.weakOnly);
  let tocFilterMode = 'all';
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
  const focusTimerChip = document.getElementById('focus-timer-chip');
  const focusTimerText = document.getElementById('focus-timer-text');
  const focusPrevBtn = document.getElementById('focus-prev-btn');
  const focusNextBtn = document.getElementById('focus-next-btn');
  const focusExitBtn = document.getElementById('focus-exit-btn');
  const fsFallbackToast = document.getElementById('fs-fallback-toast');
  const PAGE_DEFAULTS = (typeof window !== 'undefined' && window.SWIPE_PAGE_DEFAULTS && typeof window.SWIPE_PAGE_DEFAULTS === 'object') ? window.SWIPE_PAGE_DEFAULTS : {};
  const stuckBtn = document.getElementById('dock-stuck-btn');
  const overviewBtn = document.getElementById('toggle-overview-btn');
  const topStuckCount = document.getElementById('topbar-stuck-count');
  const tocStuckNum = document.getElementById('toc-stuck-num');
  const tocWeakNum = document.getElementById('toc-weak-num');
  const tocWeakToolbar = document.getElementById('toc-weak-toolbar');
  const tocCopyWeakMdBtn = document.getElementById('toc-copy-weak-md-btn');
  const weakFilterBtn = document.getElementById('toggle-weak-filter-btn');
  const weakFilterLabel = document.getElementById('weak-filter-label');
  const topWeakCount = document.getElementById('topbar-weak-count');
  const weakReviewBar = document.getElementById('weak-review-bar');
  const weakReviewStatus = document.getElementById('weak-review-status');
  const copyWeakMdBtn = document.getElementById('copy-weak-md-btn');
  const exitWeakFilterBtn = document.getElementById('exit-weak-filter-btn');
  const tocEmptyState = document.getElementById('toc-empty-state');
  const tocUnitGroups = [...document.querySelectorAll('.toc-unit-group')];
  const backdrop = document.getElementById('drawer-backdrop');
  const deckDrawer = document.getElementById('deck-drawer');
  const rescueDrawer = document.getElementById('rescue-drawer');
  const shortcutsModal = document.getElementById('shortcuts-modal');
  const rescueHeading = document.getElementById('rescue-heading');
  const rescueStepBanner = document.getElementById('rescue-step-banner');
  const rescueTier1 = document.getElementById('rescue-tier-1');
  const rescueTier2 = document.getElementById('rescue-tier-2');
  const rescuePlainContent = document.getElementById('rescue-plain-content');
  const rescuePromptPreview = document.getElementById('rescue-prompt-preview');
  const rescueCustomNote = document.getElementById('rescue-custom-note');
  const rescueUnmarkBtn = document.getElementById('rescue-unmark-btn');
  const rescueMarkOnlyBtn = document.getElementById('rescue-mark-only-btn');
  const rescueCopyBtn = document.getElementById('rescue-copy-btn');
  const settingsControl = document.getElementById('settings-control');
  const settingsToggleBtn = document.getElementById('settings-toggle-btn');
  const settingsPopover = document.getElementById('settings-popover');
  const settingsCloseBtn = document.getElementById('settings-close-btn');
  const settingsMobileOverviewBtn = document.getElementById('settings-mobile-overview-btn');
  const settingsMobileAboutBtn = document.getElementById('settings-mobile-about-btn');
  const settingsShortcutsBtn = document.getElementById('settings-shortcuts-btn');
  const settingsPrintBtn = document.getElementById('settings-print-btn');
  const printKeepCloze = document.getElementById('print-keep-cloze');
  const progressExportBtn = document.getElementById('progress-export-btn');
  const progressImportBtn = document.getElementById('progress-import-btn');
  const progressImportInput = document.getElementById('progress-import-input');
  const progressResetBtn = document.getElementById('progress-reset-btn');
  const settingsPaletteGrid = document.getElementById('settings-palette-grid');
  const themeOptionBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-theme-option]')] : [];
  const mathModeOptionBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-math-mode-option]')] : [];
  const settingsShowTimerBtn = document.getElementById('settings-show-timer-btn');
  const settingsTimerHint = document.getElementById('settings-timer-hint');
  const topbarAboutBtn = document.getElementById('topbar-about-btn');
  const clozeDefaultBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-cloze-default-option]')] : [];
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
  const idleExerciseBtns = settingsPopover ? [...settingsPopover.querySelectorAll('[data-idle-exercise]')] : [];
  const idleReminderToast = document.getElementById('idle-reminder-toast');
  const idleReminderMsg = document.getElementById('idle-reminder-msg');
  const idleResumeBtn = document.getElementById('idle-resume-btn');
  const idleDisableBtn = document.getElementById('idle-disable-btn');
  const sfxPresetBtns = settingsPopover ? [...settingsPopover.querySelectorAll('.sfx-preset-btn')] : [];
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
  const IDLE_REMIND_EXERCISE_MODE_KEY = 'swipe-review:idle-remind-exercise-mode';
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
  function normalizeIdleExerciseMode(raw) {
    return (raw === 'extend' || raw === 'pause') ? raw : 'same';
  }
  function getEffectiveIdleSeconds(ctx) {
    if (!ctx) return 0;
    const rawSec = (typeof ctx.idleSeconds === 'number' && Number.isFinite(ctx.idleSeconds))
      ? ctx.idleSeconds
      : ((Number(ctx.idleMinutes) || 0) * 60);
    const baseSec = normalizeIdleSeconds(rawSec);
    if (baseSec <= 0) return 0;
    if (!ctx.isOverview && ctx.cardKind === 'exercise' && normalizeIdleExerciseMode(ctx.exerciseMode) === 'extend') {
      return Math.min(IDLE_MAX_SEC, baseSec * 2);
    }
    return baseSec;
  }
  function shouldPauseIdleReminder(ctx) {
    if (!ctx || ctx.hidden || ctx.timerRunning) return true;
    const sec = (typeof ctx.idleSeconds === 'number' && Number.isFinite(ctx.idleSeconds))
      ? ctx.idleSeconds
      : ((Number(ctx.idleMinutes) || 0) * 60);
    if (sec <= 0) return true;
    if (ctx.isOverview) return false;
    if (ctx.cardKind === 'review') return true;
    if (ctx.cardKind === 'exercise' && normalizeIdleExerciseMode(ctx.exerciseMode) === 'pause') return true;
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
      const str = String(raw == null ? '' : raw).trim();
      if (!str) return null;
      if (str.endsWith('%')) {
        const pct = parseFloat(str.slice(0, -1));
        if (!Number.isFinite(pct)) return null;
        return Math.min(MAX_VOLUME, Math.max(0, pct / 100));
      }
      const parsed = parseFloat(str);
      if (!Number.isFinite(parsed)) return null;
      const isLegacyFloat = (parsed >= 0 && parsed <= 1) || (parsed > 1 && parsed <= MAX_VOLUME && str.includes('.'));
      const normalized = isLegacyFloat ? parsed : parsed / 100;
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
        const pct = Math.round(volume * 100);
        localStorage.setItem(VOLUME_KEY, pct === 1 ? '1%' : String(pct));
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
    if (ev && ev === lastSfxEvent) return;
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
      if (typeof syncClozeChipAria === 'function') syncClozeChipAria(ch);
    });
    document.querySelectorAll('.card-cloze-toggle').forEach(btn => {
      btn.dataset.revealedAll = revealed ? 'true' : 'false';
      btn.textContent = revealed ? '重新遮罩挖空' : '揭晓全部挖空';
      if (typeof btn.setAttribute === 'function') btn.setAttribute('aria-pressed', revealed ? 'true' : 'false');
    });
    clozeDefaultBtns.forEach(btn => {
      const on = btn.dataset.clozeDefaultOption === next;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function syncCardClozeButton(card) {
    if (!card) return;
    const btn = card.querySelector('.card-cloze-toggle');
    if (!btn) return;
    const chips = [...card.querySelectorAll('.cloze-chip')];
    const allRev = chips.length > 0 && chips.every(ch => ch.dataset.revealed === 'true');
    btn.dataset.revealedAll = allRev ? 'true' : 'false';
    btn.textContent = allRev ? '重新遮罩挖空' : '揭晓全部挖空';
    btn.setAttribute('aria-pressed', allRev ? 'true' : 'false');
  }
  function syncAllCardClozeButtons() {
    cards.forEach(syncCardClozeButton);
  }
  function saveCardClozeState(card) {
    if (!card) return;
    const cid = card.dataset.cardId;
    if (!cid) return;
    const chips = [...card.querySelectorAll('.cloze-chip')];
    if (!chips.length) return;
    state.clozes[cid] = chips.map(ch => ch.dataset.revealed === 'true');
    persistStateDeferred(250);
  }
  function restoreSavedClozesOrDefault() {
    const defRevealed = clozeDefaultPref === 'revealed';
    cards.forEach(card => {
      const cid = card.dataset.cardId;
      const savedList = cid && Array.isArray(state.clozes[cid]) ? state.clozes[cid] : null;
      const chips = [...card.querySelectorAll('.cloze-chip')];
      chips.forEach((ch, idx) => {
        const rev = (savedList && typeof savedList[idx] === 'boolean') ? savedList[idx] : defRevealed;
        ch.dataset.revealed = rev ? 'true' : 'false';
        if (typeof syncClozeChipAria === 'function') syncClozeChipAria(ch);
      });
      syncCardClozeButton(card);
    });
  }
  clozeDefaultBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      state.clozes = {};
      saveState(state);
      applyClozeDefault(btn.dataset.clozeDefaultOption, true);
    });
  });
  applyClozeDefault(clozeDefaultPref, false);
  restoreSavedClozesOrDefault();
  document.addEventListener('swipe:mathhydrated', () => {
    restoreSavedClozesOrDefault();
    syncAllCardClozeButtons();
  });
  document.addEventListener('clozechange', ev => {
    const card = ev.target && ev.target.closest ? ev.target.closest('.swipe-card') : null;
    if (!card) return;
    syncCardClozeButton(card);
    saveCardClozeState(card);
  });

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
  sfxPresetBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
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
  const BASE_DOC_TITLE = document.title;
  let timerTickId = null;
  let timerChimeId = null;
  let lastFormattedTime = '';
  let lastTimerRenderSig = '';

  function syncDocumentTitleAlert(show) {
    if (show) {
      if (!document.title.startsWith('⏰ ')) document.title = `⏰ ${BASE_DOC_TITLE}`;
    } else if (document.title !== BASE_DOC_TITLE) {
      document.title = BASE_DOC_TITLE;
    }
  }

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
      savedModes: {},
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
      savedModes: (saved.savedModes && typeof saved.savedModes === 'object') ? Object.assign({}, saved.savedModes) : {},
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
    const renderSig = `${formatted}|${timerState.status}|${timerState.mode}|${timerState.collapsed ? 1 : 0}|${timerState.alertDismissed ? 1 : 0}|${timerState.durationMs}|${timerState.label}|${showTimerPref ? 1 : 0}`;
    if (!force && renderSig === lastTimerRenderSig) return;
    lastTimerRenderSig = renderSig;

    if (force || formatted !== lastFormattedTime) {
      lastFormattedTime = formatted;
      if (timerReadout) timerReadout.textContent = formatted;
      if (timerDisplayMain) timerDisplayMain.textContent = formatted;
      if (zenTimerText) zenTimerText.textContent = formatted;
      if (focusTimerText) focusTimerText.textContent = formatted;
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
    if (focusTimerChip) {
      focusTimerChip.hidden = !isActive;
      focusTimerChip.classList.toggle('is-running', isRunning);
      focusTimerChip.classList.toggle('is-paused', isPaused);
      focusTimerChip.classList.toggle('is-finished', isFinished);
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
    syncDocumentTitleAlert(true);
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
    if (timerState.mode === nextMode) return;
    const now = Date.now();
    if (!timerState.savedModes || typeof timerState.savedModes !== 'object') {
      timerState.savedModes = {};
    }
    // Preserve current mode's independent elapsed / remaining state without destroying a running/paused timer
    const curSnap = {
      status: timerState.status,
      durationMs: timerState.durationMs,
      remainingMs: timerState.mode === 'countdown' ? getTimerDisplayMs(now) : timerState.remainingMs,
      elapsedMs: timerState.mode === 'stopwatch' ? getTimerDisplayMs(now) : timerState.elapsedMs,
      startedAt: timerState.startedAt,
      endAt: timerState.endAt,
      label: timerState.label,
      alertDismissed: timerState.alertDismissed,
    };
    timerState.savedModes[timerState.mode] = curSnap;

    const restored = timerState.savedModes[nextMode];
    timerState.mode = nextMode;
    if (restored && typeof restored === 'object') {
      timerState.status = ['idle', 'running', 'paused', 'finished'].includes(restored.status) ? restored.status : 'idle';
      if (nextMode === 'countdown') {
        timerState.durationMs = Number.isFinite(restored.durationMs) && restored.durationMs > 0 ? restored.durationMs : timerState.durationMs;
        timerState.remainingMs = Number.isFinite(restored.remainingMs) ? Math.max(0, restored.remainingMs) : timerState.durationMs;
        timerState.endAt = Number.isFinite(restored.endAt) ? restored.endAt : null;
        timerState.startedAt = null;
        if (timerState.status === 'running' && timerState.endAt && timerState.endAt <= now) {
          timerState.status = 'finished';
          timerState.remainingMs = 0;
          timerState.endAt = null;
        }
      } else {
        timerState.elapsedMs = Number.isFinite(restored.elapsedMs) ? Math.max(0, restored.elapsedMs) : 0;
        timerState.startedAt = Number.isFinite(restored.startedAt) ? restored.startedAt : null;
        timerState.endAt = null;
      }
      timerState.label = typeof restored.label === 'string' ? restored.label : '';
      timerState.alertDismissed = restored.alertDismissed !== false;
    } else {
      timerState.status = 'idle';
      timerState.remainingMs = timerState.durationMs;
      timerState.elapsedMs = 0;
      timerState.startedAt = null;
      timerState.endAt = null;
      timerState.alertDismissed = true;
    }
    timerState.collapsed = false;
    syncDocumentTitleAlert(timerState.mode === 'countdown' && timerState.status === 'finished' && !timerState.alertDismissed);
    ensureTimerTick();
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
    syncDocumentTitleAlert(false);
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
    syncDocumentTitleAlert(false);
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
    syncDocumentTitleAlert(false);
    timerState.status = 'idle';
    timerState.remainingMs = timerState.durationMs;
    timerState.elapsedMs = 0;
    timerState.startedAt = null;
    timerState.endAt = null;
    timerState.collapsed = false;
    timerState.label = '';
    timerState.alertDismissed = true;
    if (timerState.savedModes && typeof timerState.savedModes === 'object') {
      delete timerState.savedModes[timerState.mode];
    }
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
    syncDocumentTitleAlert(false);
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
  if (focusTimerChip) {
    focusTimerChip.addEventListener('click', ev => {
      ev.stopPropagation();
      if (typeof exitFullscreen === 'function') exitFullscreen();
      setTimerPopoverOpen(true);
    });
  }
  if (timerControl && timerPopover) {
    document.addEventListener('click', ev => {
      if (
        !timerPopover.hidden
        && !timerControl.contains(ev.target)
        && (!zenTimerChip || !zenTimerChip.contains(ev.target))
        && (!focusTimerChip || !focusTimerChip.contains(ev.target))
      ) {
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
    let exerciseMode = normalizeIdleExerciseMode(idleDefaults.idle_remind_exercise_mode);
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
      const savedExMode = localStorage.getItem(IDLE_REMIND_EXERCISE_MODE_KEY);
      if (savedExMode === 'same' || savedExMode === 'extend' || savedExMode === 'pause') exerciseMode = savedExMode;
    } catch (_e) {}
    let durationUnit = (lastActiveSeconds > 0 && lastActiveSeconds < 60) || (lastActiveSeconds > 0 && lastActiveSeconds % 60 !== 0) ? 'sec' : 'min';
    let timerId = null;
    let ringTimerId = null;
    let isRinging = false;
    let beepCount = 0;
    let lastPassiveResetAt = 0;
    const statusBtn = (typeof settingsToggleBtn !== 'undefined' && settingsToggleBtn) ? settingsToggleBtn : null;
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
        exerciseMode,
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
      const effectiveSec = getEffectiveIdleSeconds(getCurrentContext()) || idleSeconds;
      const label = formatIdleDuration(effectiveSec);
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
          idleDurationSlider.max = String(IDLE_MAX_SEC);
          idleDurationSlider.step = '5';
          idleDurationSlider.value = String(Math.min(IDLE_MAX_SEC, Math.max(IDLE_MIN_SEC, displaySec)));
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

    function syncUi() {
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
      if (idleExerciseBtns && idleExerciseBtns.length) {
        idleExerciseBtns.forEach(btn => {
          const active = btn.dataset.idleExercise === exerciseMode;
          if (btn.classList) btn.classList.toggle('active', active);
          btn.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
      }
      syncUnitControls();
      if (statusBtn) {
        const modeNote = continuousRing ? ' · 持续响铃' : '';
        statusBtn.setAttribute('title', on ? `${baseSettingsTitle} · 走神提醒 ${formatIdleDuration(idleSeconds)}${modeNote}` : baseSettingsTitle);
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
      const waitSec = getEffectiveIdleSeconds(getCurrentContext());
      if (waitSec <= 0) return;
      timerId = setTimeout(triggerReminder, waitSec * 1000);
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
        const waitSec = getEffectiveIdleSeconds(getCurrentContext());
        if (waitSec > 0) timerId = setTimeout(triggerReminder, waitSec * 1000);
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

    function setExerciseMode(nextVal, announce = false) {
      exerciseMode = normalizeIdleExerciseMode(nextVal);
      try {
        localStorage.setItem(IDLE_REMIND_EXERCISE_MODE_KEY, exerciseMode);
      } catch (_e) {}
      clearTimer();
      hideToast();
      beepCount = 0;
      syncUi();
      syncCardContext();
      if (announce) SwipeAudio.play('tap');
    }

    function setUnit(nextUnit) {
      durationUnit = nextUnit === 'sec' ? 'sec' : 'min';
      syncUnitControls();
    }

    function applyUnitValue(rawVal, announce = false) {
      const num = Number(rawVal);
      if (!Number.isFinite(num) || num <= 0) return;
      const secs = normalizeIdleSeconds(durationUnit === 'sec' ? num : (num * 60));
      if (secs <= 0) return;
      if (idleSeconds <= 0) {
        lastActiveSeconds = secs;
        persistDuration();
        syncUi();
        return;
      }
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
      setExerciseMode,
      setUnit,
      applyUnitValue,
      dismiss,
      syncUi,
      syncCardContext,
      stopRinging,
      getSeconds: () => idleSeconds,
      getMinutes: () => (idleSeconds % 60 === 0 ? idleSeconds / 60 : Math.round((idleSeconds / 60) * 10000) / 10000),
      isContinuous: () => continuousRing,
      getExerciseMode: () => exerciseMode,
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
  idleExerciseBtns.forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      lastSfxEvent = ev;
      IdleFocusReminder.setExerciseMode(btn.dataset.idleExercise, true);
    });
  });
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
    if (!target || target === soundMuteBtn || target === settingsToggleBtn || target.disabled) return;
    const explicit = target.dataset ? target.dataset.sfx : '';
    if (explicit) {
      playSfx(explicit, ev);
    } else if (target.matches(WARN_SFX_SELECTOR)) {
      playSfx('warn', ev);
    }
  }, { capture: true });
  document.addEventListener('click', ev => {
    if (ev === lastSfxEvent) return;
    const target = ev.target && ev.target.closest ? ev.target.closest('button, summary, .cloze-chip, [role="button"]') : null;
    if (!target || target === soundMuteBtn || target === settingsToggleBtn || target.disabled) return;
    playSfx('tap', ev);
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
    renderMathInElement(el, window.SWIPE_KATEX_OPTIONS || {
      delimiters: [
        { left: '$$', right: '$$', display: true },
        { left: '$', right: '$', display: false },
      ],
      throwOnError: false,
    });
  }

  function scrollChildSafe(pane, child, options) {
    if (!child) return;
    if (typeof window.scrollPaneToChild === 'function') {
      window.scrollPaneToChild(pane, child, options);
      return;
    }
    const reduced = typeof window.swipePrefersReducedMotion === 'function' && window.swipePrefersReducedMotion();
    if (typeof child.scrollIntoView === 'function') {
      child.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: (options && options.block) || 'nearest' });
    }
  }

  function flashReveal(el) {
    if (!el) return;
    el.classList.remove('is-just-revealed');
    void el.offsetWidth;
    el.classList.add('is-just-revealed');
  }

  let animCleanupTimer = null;
  function clearTrackAnimating() {
    if (animCleanupTimer !== null) {
      clearTimeout(animCleanupTimer);
      animCleanupTimer = null;
    }
    if (track) track.classList.remove('is-animating');
  }
  if (track) {
    track.addEventListener('transitionend', ev => {
      if (ev.target === track && ev.propertyName === 'transform') {
        clearTrackAnimating();
      }
    });
  }

  function centerCard(idx, animate = true) {
    if (isOverview || !cards[idx] || !viewport || !track) return;
    if (viewport.scrollLeft !== 0) viewport.scrollLeft = 0;
    const card = cards[idx];
    const targetX = Math.round((viewport.clientWidth - card.offsetWidth) / 2 - card.offsetLeft);
    if (!animate) {
      clearTrackAnimating();
      track.classList.add('is-dragging');
      track.style.transform = `translate3d(${targetX}px, 0, 0)`;
      void track.offsetWidth;
      track.classList.remove('is-dragging');
    } else {
      track.classList.add('is-animating');
      track.style.transform = `translate3d(${targetX}px, 0, 0)`;
      if (animCleanupTimer !== null) clearTimeout(animCleanupTimer);
      animCleanupTimer = setTimeout(clearTrackAnimating, 450);
    }
    track.dataset.baseX = String(targetX);
  }

  const cardMeta = cards.map((card, idx) => {
    const id = card.dataset.cardId;
    const seg = segs[idx] || null;
    const tocItem = tocItems.find(it => it.dataset.cardId === id) || null;
    const tocDot = tocItem ? tocItem.querySelector('.toc-dot') : null;
    const stuckBadge = card.querySelector(`[data-stuck-badge="${escSel(id)}"]`);
    const starBtn = card.querySelector('.card-star-btn');
    const exEl = card.querySelector('.exercise-card');
    const exId = exEl ? exEl.dataset.exId : '';
    const evalBadge = exEl ? exEl.querySelector(`[data-eval-badge="${escSel(exId)}"]`) : null;
    return { card, id, idx, seg, tocItem, tocDot, stuckBadge, starBtn, exEl, exId, evalBadge };
  });
  const cardMetaById = new Map(cardMeta.map(m => [m.id, m]));

  function normalizeFillText(raw) {
    const str = String(raw == null ? '' : raw)
      .replace(/\u3000/g, ' ')
      .replace(/[\uFF01-\uFF5E]/g, ch => String.fromCharCode(ch.charCodeAt(0) - 0xFEE0))
      .replace(/[－—–]/g, '-')
      .replace(/[，、]/g, ',')
      .trim()
      .replace(/\s+/g, ' ')
      .toLowerCase();
    return str;
  }

  function fillMatchesCandidate(inputRaw, acceptRaw) {
    const a = normalizeFillText(inputRaw);
    const b = normalizeFillText(acceptRaw);
    if (!a || !b) return false;
    if (a === b) return true;
    const compactA = a.replace(/\s+/g, '');
    const compactB = b.replace(/\s+/g, '');
    if (compactA === compactB) return true;
    const numRe = /^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?$/i;
    if (numRe.test(compactA) && numRe.test(compactB)) {
      const na = Number(compactA);
      const nb = Number(compactB);
      if (Number.isFinite(na) && Number.isFinite(nb) && Math.abs(na - nb) <= 1e-9) return true;
    }
    return false;
  }

  function isQuickCheckCorrect(cardId, savedVal) {
    const c = CTX[cardId];
    if (!c || c.kind !== 'quick_check') return true;
    const mode = c.quizMode || 'single';
    if (mode === 'fill') {
      const accepted = Array.isArray(c.quizAccept) ? c.quizAccept : [];
      if (typeof savedVal !== 'string' || !savedVal.trim()) return false;
      return accepted.length > 0 && accepted.some(ans => fillMatchesCandidate(savedVal, ans));
    }
    if (mode === 'multi') {
      const exp = Array.isArray(c.quizAnswers) ? [...c.quizAnswers].sort((x, y) => x - y) : [];
      const rawSel = Array.isArray(savedVal)
        ? savedVal
        : (savedVal && Array.isArray(savedVal.selected) ? savedVal.selected : null);
      if (!rawSel) return false;
      const sel = [...new Set(rawSel.map(Number).filter(Number.isFinite))].sort((x, y) => x - y);
      return sel.length === exp.length && sel.every((v, i) => v === exp[i]);
    }
    return savedVal === c.quizAnswer;
  }

  function formatChoiceIndices(indices) {
    return indices.map(i => String.fromCharCode(65 + i)).join('、');
  }

  function formatDurationShort(secRaw) {
    const sec = Math.max(0, Math.round(Number(secRaw) || 0));
    if (sec < 60) return `${sec} 秒`;
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    if (m < 60) return s > 0 ? `${m} 分 ${s} 秒` : `${m} 分钟`;
    const h = Math.floor(m / 60);
    const rm = m % 60;
    return rm > 0 ? `${h} 小时 ${rm} 分` : `${h} 小时`;
  }

  function isCardWrong(cardId) {
    const c = CTX[cardId];
    if (c && c.kind === 'quick_check' && cardId in state.quizAnswers) {
      return !isQuickCheckCorrect(cardId, state.quizAnswers[cardId]);
    }
    const meta = cardMetaById.get(cardId);
    if (meta && meta.exId && isEvalWrong(state.evals[meta.exId])) return true;
    return false;
  }

  function isCardStarred(cardId) {
    return Boolean(cardId && state.starred && state.starred[cardId]);
  }

  function getStarredIndices() {
    const out = [];
    for (let i = 0; i < cards.length; i += 1) {
      const cid = cards[i].dataset.cardId;
      if (isCardStarred(cid)) out.push(i);
    }
    return out;
  }

  function getActiveNavIndices() {
    if (isWeakOnly) {
      const starredIndices = getStarredIndices();
      if (starredIndices.length > 0) return starredIndices;
    }
    return cards.map((_, i) => i);
  }

  function getAdjacentCardIdx(delta) {
    const nav = getActiveNavIndices();
    if (!nav.length) return -1;
    const pos = nav.indexOf(currentIdx);
    if (pos >= 0) {
      const nextPos = pos + delta;
      return (nextPos >= 0 && nextPos < nav.length) ? nav[nextPos] : -1;
    }
    if (delta > 0) {
      const found = nav.find(i => i > currentIdx);
      return found !== undefined ? found : nav[0];
    }
    for (let i = nav.length - 1; i >= 0; i -= 1) {
      if (nav[i] < currentIdx) return nav[i];
    }
    return nav[nav.length - 1];
  }

  function stepCard(delta, animate = true, ev = null, silent = false) {
    const targetIdx = getAdjacentCardIdx(delta);
    if (targetIdx >= 0 && targetIdx !== currentIdx) {
      goToCard(targetIdx, animate, ev, silent);
      return true;
    }
    return false;
  }

  function buildWeakCardsMarkdown() {
    const starredIndices = getStarredIndices();
    const title = document.title ? document.title.replace(/\s*·\s*Swipe-Review.*$/, '') : '本节课程';
    if (!starredIndices.length) {
      return `# 薄弱卡复盘清单 · ${title}\n\n目前还没有标星薄弱卡。`;
    }
    const now = new Date();
    const stamp = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())} ${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
    const lines = [
      `# 薄弱卡复盘清单 · ${title}`,
      `> 共 ${starredIndices.length} 张薄弱卡 · 导出时间：${stamp}`,
      '',
    ];
    starredIndices.forEach((idx, order) => {
      const card = cards[idx];
      const id = card.dataset.cardId;
      const info = CTX[id] || {};
      const unitTitle = info.unitTitle || '';
      const cardTitle = info.title || id;
      const kindLabel = info.kindLabel || card.dataset.cardKind || '';
      const prefix = unitTitle ? `${unitTitle}｜${cardTitle}` : cardTitle;
      lines.push(`${order + 1}. **${pad2(idx + 1)} · ${prefix}**${kindLabel ? `（${kindLabel}）` : ''}`);
      if (info.rawText) {
        const cleanRaw = stripClozeDelimiters(info.rawText).replace(/\s+/g, ' ').trim();
        const snippet = cleanRaw.length > 180 ? `${cleanRaw.slice(0, 180)}…` : cleanRaw;
        if (snippet) lines.push(`   - 核心内容：${snippet}`);
      }
      const noteText = state.notes && typeof state.notes[id] === 'string' ? state.notes[id].trim() : '';
      if (noteText) {
        lines.push(`   - 我的速记：${noteText.replace(/\n+/g, ' / ')}`);
      }
      const flags = [];
      if (isCardWrong(id)) flags.push('快检/练习有错');
      if (state.stuck && state.stuck[id]) flags.push('待追问');
      if (flags.length) {
        lines.push(`   - 状态标记：${flags.join(' · ')}`);
      }
    });
    return lines.join('\n');
  }
  window.buildSwipeWeakCardsMarkdown = buildWeakCardsMarkdown;

  function setWeakFilterMode(enabled, ev = null) {
    const next = Boolean(enabled);
    const starredIndices = getStarredIndices();
    if (next && starredIndices.length === 0) {
      isWeakOnly = false;
      state.weakOnly = false;
      document.body.classList.remove('weak-filter-mode');
      saveState(state);
      refreshIndicators();
      if (typeof window.showSwipeToast === 'function') {
        window.showSwipeToast('还没有标星薄弱卡：按 S 或点卡片右上角「☆ 标星」标记');
      }
      return false;
    }
    isWeakOnly = next;
    state.weakOnly = isWeakOnly;
    document.body.classList.toggle('weak-filter-mode', isWeakOnly);
    saveState(state);
    if (isWeakOnly && starredIndices.length > 0 && !starredIndices.includes(currentIdx)) {
      goToCard(starredIndices[0], true, ev, true);
    } else {
      refreshIndicators();
      if (!isOverview) requestAnimationFrame(() => centerCard(currentIdx, false));
    }
    playSfx('tap', ev);
    return isWeakOnly;
  }

  function toggleCardStar(cardId, ev = null) {
    const meta = cardMetaById.get(cardId);
    if (!meta) return false;
    const kind = meta.card.dataset.cardKind;
    if (kind === 'intro' || kind === 'review') {
      if (typeof window.showSwipeToast === 'function') {
        window.showSwipeToast('封面卡与复盘卡不支持标星，请在知识点/例题/练习卡上按 S 标星');
      }
      return false;
    }
    const nextVal = !isCardStarred(cardId);
    if (nextVal) state.starred[cardId] = true;
    else delete state.starred[cardId];
    playSfx('tap', ev);

    if (!nextVal && isWeakOnly) {
      const remaining = getStarredIndices();
      if (remaining.length === 0) {
        isWeakOnly = false;
        state.weakOnly = false;
        document.body.classList.remove('weak-filter-mode');
        saveState(state);
        refreshIndicators();
        if (typeof window.showSwipeToast === 'function') {
          window.showSwipeToast('已取消最后一张薄弱卡，已切回全部卡片');
        }
        return false;
      }
      if (meta.idx === currentIdx) {
        const nextIdx = remaining.find(i => i > meta.idx) ?? remaining[remaining.length - 1];
        saveState(state);
        goToCard(nextIdx, true, ev, true);
        return false;
      }
    }
    saveState(state);
    refreshIndicators();
    return nextVal;
  }

  function syncWeakBarOffset() {
    if (typeof document === 'undefined' || !document.body || !document.body.style) return;
    if (!weakReviewBar || !isWeakOnly || weakReviewBar.hidden) {
      if (typeof document.body.style.removeProperty === 'function') {
        document.body.style.removeProperty('--weak-bar-offset');
      }
      return;
    }
    if (typeof weakReviewBar.getBoundingClientRect !== 'function' || typeof document.body.style.setProperty !== 'function') return;
    const h = weakReviewBar.getBoundingClientRect().height;
    if (h > 0) {
      const nextOffset = `${Math.ceil(h + 12)}px`;
      if (typeof document.body.style.getPropertyValue !== 'function' || document.body.style.getPropertyValue('--weak-bar-offset') !== nextOffset) {
        document.body.style.setProperty('--weak-bar-offset', nextOffset);
      }
    }
  }

  function refreshIndicators() {
    const stuckIds = Object.keys(state.stuck).filter(id => Boolean(state.stuck[id]));
    const stuckCount = stuckIds.length;
    const starredIndices = getStarredIndices();
    const starredCount = starredIndices.length;

    if (isWeakOnly && starredCount === 0) {
      isWeakOnly = false;
      state.weakOnly = false;
    }
    document.body.classList.toggle('weak-filter-mode', isWeakOnly);

    const navIndices = getActiveNavIndices();
    const navPos = navIndices.indexOf(currentIdx);

    if (counterEl) {
      if (isWeakOnly && starredCount > 0) {
        const posDisplay = navPos >= 0 ? navPos + 1 : 1;
        counterEl.textContent = `薄弱 ${pad2(posDisplay)} / ${pad2(starredCount)}`;
      } else {
        counterEl.textContent = `${pad2(currentIdx + 1)} / ${pad2(total)}`;
      }
    }
    if (topStuckCount) {
      topStuckCount.textContent = String(stuckCount);
      topStuckCount.hidden = stuckCount === 0;
    }
    if (topWeakCount) {
      topWeakCount.textContent = String(starredCount);
      topWeakCount.hidden = starredCount === 0;
    }
    if (weakFilterBtn) {
      weakFilterBtn.classList.toggle('active', isWeakOnly);
      weakFilterBtn.setAttribute('aria-pressed', isWeakOnly ? 'true' : 'false');
    }
    if (weakFilterLabel) {
      weakFilterLabel.textContent = isWeakOnly ? '仅看薄弱卡' : '薄弱卡';
    }
    if (weakReviewBar) {
      weakReviewBar.hidden = !isWeakOnly;
    }
    if (weakReviewStatus && isWeakOnly && starredCount > 0) {
      const posDisplay = navPos >= 0 ? navPos + 1 : 1;
      weakReviewStatus.textContent = `★ 薄弱卡专项复盘 · 第 ${posDisplay} / ${starredCount} 张`;
    }
    syncWeakBarOffset();
    if (tocStuckNum) tocStuckNum.textContent = String(stuckCount);
    if (tocWeakNum) tocWeakNum.textContent = String(starredCount);
    if (tocWeakToolbar) tocWeakToolbar.hidden = starredCount === 0;

    cardMeta.forEach(meta => {
      const { card, id, idx, seg, tocItem, tocDot, stuckBadge, starBtn } = meta;
      const active = idx === currentIdx;
      const dist = Math.abs(idx - currentIdx);
      const isStuck = Boolean(state.stuck[id]);
      const isStarred = isCardStarred(id);
      const isWrong = isCardWrong(id);
      const isVisited = Boolean(state.visited[id]);
      const filteredOut = isWeakOnly && !isStarred;

      card.classList.toggle('is-active', active);
      card.classList.toggle('is-inactive', !active);
      card.classList.toggle('is-far', dist > 1);
      card.classList.toggle('is-card-stuck', isStuck);
      card.classList.toggle('is-card-starred', isStarred);
      card.classList.toggle('is-weak-dimmed', filteredOut && !isOverview);
      card.classList.toggle('is-weak-hidden', filteredOut && isOverview);
      const hiddenFromTree = filteredOut || (!active && !isOverview);
      card.inert = hiddenFromTree;
      card.setAttribute('aria-hidden', hiddenFromTree ? 'true' : 'false');
      if (stuckBadge) stuckBadge.hidden = !isStuck;
      if (starBtn) {
        starBtn.classList.toggle('is-starred', isStarred);
        starBtn.setAttribute('aria-pressed', isStarred ? 'true' : 'false');
        starBtn.textContent = isStarred ? '★ 薄弱卡' : '☆ 标星';
      }

      if (seg) {
        seg.classList.toggle('is-current', active);
        seg.classList.toggle('is-visited', isVisited);
        seg.classList.toggle('is-stuck', isStuck);
        seg.classList.toggle('is-starred', isStarred);
        seg.classList.toggle('is-wrong', !isStuck && !isStarred && isWrong);
        seg.classList.toggle('is-weak-dimmed', filteredOut);
        if (active) seg.setAttribute('aria-current', 'step');
        else seg.removeAttribute('aria-current');
      }

      if (tocItem) {
        tocItem.classList.toggle('is-current', active);
        tocItem.classList.toggle('is-starred', isStarred);
        if (tocDot) {
          tocDot.classList.toggle('is-stuck', isStuck);
          tocDot.classList.toggle('is-starred', !isStuck && isStarred);
          tocDot.classList.toggle('is-wrong', !isStuck && !isStarred && isWrong);
          tocDot.classList.toggle('is-visited', !isStuck && !isStarred && !isWrong && isVisited);
        }
        if (tocFilterMode === 'stuck') tocItem.hidden = !isStuck;
        else if (tocFilterMode === 'weak') tocItem.hidden = !isStarred;
        else tocItem.hidden = false;
      }
    });

    tocUnitGroups.forEach(group => {
      const hasVisible = [...group.querySelectorAll('.toc-item')].some(it => !it.hidden);
      group.hidden = !hasVisible;
    });
    if (tocEmptyState) {
      if (tocFilterMode === 'stuck' && stuckCount === 0) {
        tocEmptyState.textContent = '太棒了，目前没有标为「没听懂」的卡片';
        tocEmptyState.hidden = false;
      } else if (tocFilterMode === 'weak' && starredCount === 0) {
        tocEmptyState.textContent = '目前还没有标星薄弱卡（按 S 或点卡片右上角 ☆ 标记）';
        tocEmptyState.hidden = false;
      } else {
        tocEmptyState.hidden = true;
      }
    }

    const atStart = navPos <= 0;
    const atEnd = navPos < 0 || navPos >= navIndices.length - 1;
    if (isWeakOnly) {
      if (prevBtn) prevBtn.disabled = atStart;
      if (zenPrevBtn) zenPrevBtn.disabled = atStart;
      if (zenNextBtn) zenNextBtn.disabled = atEnd;
      if (focusPrevBtn) focusPrevBtn.disabled = atStart;
      if (focusNextBtn) focusNextBtn.disabled = atEnd;
    } else {
      if (prevBtn) prevBtn.disabled = currentIdx === 0;
      if (zenPrevBtn) zenPrevBtn.disabled = currentIdx === 0;
      if (zenNextBtn) zenNextBtn.disabled = currentIdx >= total - 1;
      if (focusPrevBtn) focusPrevBtn.disabled = currentIdx === 0;
      if (focusNextBtn) focusNextBtn.disabled = currentIdx >= total - 1;
    }
    if (nextBtn) {
      const isIntroStart = !isWeakOnly && currentIdx === 0 && total > 1;
      nextBtn.classList.toggle('is-intro-secondary', isIntroStart);
      if (isWeakOnly) {
        nextBtn.textContent = atEnd ? '复制薄弱卡清单' : '下一张薄弱卡 →';
      } else if (isIntroStart) nextBtn.textContent = '开始刷卡 →';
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
    const qcRight = qcDone.filter(c => isQuickCheckCorrect(c.id, state.quizAnswers[c.id]));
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
    const cAltEl = document.getElementById('eval-count-alt');
    if (cOkEl) cOkEl.textContent = String(evalCounts.ok);
    if (cHintEl) cHintEl.textContent = String(evalCounts.hint);
    if (cStuckEl) cStuckEl.textContent = String(evalCounts.stuck);
    if (cWrongEl) cWrongEl.textContent = String(evalCounts.wrong);
    if (cAltEl) cAltEl.textContent = String(evalCounts.alt);

    cardMeta.forEach(meta => {
      if (!meta.exId || !meta.evalBadge) return;
      const val = state.evals[meta.exId] || '';
      if (val) {
        meta.evalBadge.dataset.state = val;
        meta.evalBadge.textContent = val;
        meta.evalBadge.hidden = false;
      } else {
        delete meta.evalBadge.dataset.state;
        meta.evalBadge.textContent = '';
        meta.evalBadge.hidden = true;
      }
    });

    const timeBox = document.getElementById('review-time-box');
    const timeTotalEl = document.getElementById('review-time-total');
    const timeListEl = document.getElementById('review-time-list');
    if (timeBox && timeTotalEl && timeListEl) {
      const entries = Object.entries(state.timeSpent || {})
        .filter(([id, sec]) => id !== 'card-review' && Number(sec) > 0 && CTX[id])
        .map(([id, sec]) => ({ id, sec: Number(sec) || 0, info: CTX[id] }));
      const totalSec = Object.values(state.timeSpent || {}).reduce((acc, v) => acc + (Number(v) || 0), 0);
      if (totalSec > 0 && entries.length > 0) {
        timeBox.hidden = false;
        timeTotalEl.textContent = formatDurationShort(totalSec);
        entries.sort((a, b) => b.sec - a.sec);
        timeListEl.innerHTML = '';
        entries.slice(0, 3).forEach(entry => {
          const row = document.createElement('div');
          row.className = 'review-time-item';
          const titleSpan = document.createElement('span');
          titleSpan.textContent = `${entry.info.unitTitle} · ${entry.info.title}`;
          const rightWrap = document.createElement('span');
          rightWrap.style.display = 'inline-flex';
          rightWrap.style.alignItems = 'center';
          rightWrap.style.gap = '6px';
          const durSpan = document.createElement('span');
          durSpan.className = 'review-time-dur';
          durSpan.textContent = formatDurationShort(entry.sec);
          const jumpBtn = document.createElement('button');
          jumpBtn.type = 'button';
          jumpBtn.className = 'sc-mini-btn';
          jumpBtn.textContent = '回看';
          jumpBtn.addEventListener('click', ev => {
            ev.stopPropagation();
            const targetIdx = cards.findIndex(c => c.dataset.cardId === entry.id);
            if (targetIdx >= 0) goToCard(targetIdx, true, ev);
          });
          rightWrap.appendChild(durSpan);
          rightWrap.appendChild(jumpBtn);
          row.appendChild(titleSpan);
          row.appendChild(rightWrap);
          timeListEl.appendChild(row);
        });
      } else {
        timeBox.hidden = true;
      }
    }

    const errorsDraftBtn = document.getElementById('review-copy-errors-btn');
    if (errorsDraftBtn) {
      const wrongExCount = exCards.filter(c => isEvalWrong(state.evals[c.dataset.exId])).length;
      const wrongQcCount = qcDone.length - qcRight.length;
      errorsDraftBtn.hidden = (wrongExCount + wrongQcCount) === 0;
    }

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
    const targetCard = cards[nextIdx];
    if (isWeakOnly && targetCard && !isCardStarred(targetCard.dataset.cardId)) {
      isWeakOnly = false;
      state.weakOnly = false;
      document.body.classList.remove('weak-filter-mode');
      if (typeof window !== 'undefined' && typeof window.showSwipeToast === 'function') {
        window.showSwipeToast('已跳转至非薄弱卡，已自动退出「仅看薄弱卡」模式');
      }
    }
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
    if (isOverview) {
      const reduced = typeof window.swipePrefersReducedMotion === 'function' && window.swipePrefersReducedMotion();
      cards[currentIdx].scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    } else {
      centerCard(currentIdx, animate);
    }
    if (typeof window !== 'undefined' && typeof window.fitDisplayFormulas === 'function' && cards[currentIdx]) {
      window.fitDisplayFormulas(cards[currentIdx]);
    }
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
      if (typeof overviewBtn.setAttribute === 'function') overviewBtn.setAttribute('aria-pressed', isOverview ? 'true' : 'false');
    }
    if (typeof settingsMobileOverviewBtn !== 'undefined' && settingsMobileOverviewBtn) {
      settingsMobileOverviewBtn.textContent = isOverview ? '返回滑卡流' : '展开全部';
    }
    if (typeof refreshIndicators === 'function') refreshIndicators();
    dialogueControllers.forEach(ctrl => { if (ctrl.syncView) ctrl.syncView(); });
    if (!isOverview) requestAnimationFrame(() => { centerCard(currentIdx, false); if (typeof window !== 'undefined' && typeof window.fitDisplayFormulas === 'function' && cards[currentIdx]) window.fitDisplayFormulas(cards[currentIdx]); });
    else if (typeof window !== 'undefined' && typeof window.fitDisplayFormulas === 'function') requestAnimationFrame(() => window.fitDisplayFormulas(document));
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

  function setTocFilter(mode) {
    tocFilterMode = mode;
    [
      ['toc-filter-all', 'all'],
      ['toc-filter-weak', 'weak'],
      ['toc-filter-stuck', 'stuck'],
    ].forEach(([elId, m]) => {
      const btn = document.getElementById(elId);
      if (!btn) return;
      const isAct = m === mode;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-pressed', isAct ? 'true' : 'false');
    });
    refreshIndicators();
  }
  const tocFilterAllBtn = document.getElementById('toc-filter-all');
  const tocFilterWeakBtn = document.getElementById('toc-filter-weak');
  const tocFilterStuckBtn = document.getElementById('toc-filter-stuck');
  if (tocFilterAllBtn) tocFilterAllBtn.addEventListener('click', () => setTocFilter('all'));
  if (tocFilterWeakBtn) tocFilterWeakBtn.addEventListener('click', () => setTocFilter('weak'));
  if (tocFilterStuckBtn) tocFilterStuckBtn.addEventListener('click', () => setTocFilter('stuck'));

  cardMeta.forEach(meta => {
    if (meta.starBtn) {
      meta.starBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        toggleCardStar(meta.id, ev);
      });
    }
  });
  if (weakFilterBtn) {
    weakFilterBtn.addEventListener('click', ev => setWeakFilterMode(!isWeakOnly, ev));
  }
  if (exitWeakFilterBtn) {
    exitWeakFilterBtn.addEventListener('click', ev => setWeakFilterMode(false, ev));
  }
  if (copyWeakMdBtn) {
    copyWeakMdBtn.addEventListener('click', ev => {
      playSfx('success', ev);
      copyText(buildWeakCardsMarkdown(), copyWeakMdBtn, 'weak-cards-review.md');
    });
  }
  if (tocCopyWeakMdBtn) {
    tocCopyWeakMdBtn.addEventListener('click', ev => {
      playSfx('success', ev);
      copyText(buildWeakCardsMarkdown(), tocCopyWeakMdBtn, 'weak-cards-review.md');
    });
  }

  if (prevBtn) prevBtn.addEventListener('click', ev => stepCard(-1, true, ev));
  if (nextBtn) {
    nextBtn.addEventListener('click', ev => {
      if (isWeakOnly) {
        if (!stepCard(1, true, ev)) {
          playSfx('success', ev);
          copyText(buildWeakCardsMarkdown(), nextBtn, 'weak-cards-review.md');
        }
      } else if (currentIdx >= total - 1) {
        playSfx('success', ev);
        copyFullFeedback(nextBtn);
      } else {
        stepCard(1, true, ev);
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

  // Drawer & modal helpers with FocusTrap
  let activeDialogEl = null;
  function closeAllDrawers(restoreFocus = true) {
    const prevDialog = activeDialogEl;
    activeDialogEl = null;
    if (backdrop) backdrop.hidden = true;
    if (deckDrawer) deckDrawer.hidden = true;
    if (rescueDrawer) rescueDrawer.hidden = true;
    if (shortcutsModal) shortcutsModal.hidden = true;
    if (prevDialog && window.SwipeFocusTrap && typeof window.SwipeFocusTrap.deactivate === 'function') {
      window.SwipeFocusTrap.deactivate(prevDialog, { restoreFocus });
    }
  }
  function openTocDrawer(triggerEl) {
    closeAllDrawers(false);
    closeSettingsPopover();
    closeTimerPopover();
    if (backdrop) backdrop.hidden = false;
    if (deckDrawer) deckDrawer.hidden = false;
    activeDialogEl = deckDrawer;
    refreshIndicators();
    if (deckDrawer && window.SwipeFocusTrap && typeof window.SwipeFocusTrap.activate === 'function') {
      window.SwipeFocusTrap.activate(deckDrawer, { returnFocusTo: triggerEl || document.activeElement });
    }
  }
  function openShortcutsModal(triggerEl) {
    if (!shortcutsModal) return;
    closeAllDrawers(false);
    closeSettingsPopover();
    closeTimerPopover();
    if (backdrop) backdrop.hidden = false;
    shortcutsModal.hidden = false;
    activeDialogEl = shortcutsModal;
    if (window.SwipeFocusTrap && typeof window.SwipeFocusTrap.activate === 'function') {
      window.SwipeFocusTrap.activate(shortcutsModal, { returnFocusTo: triggerEl || document.activeElement });
    }
  }
  if (backdrop) backdrop.addEventListener('click', () => closeAllDrawers(true));
  document.querySelectorAll('[data-close-drawer]').forEach(btn => btn.addEventListener('click', () => closeAllDrawers(true)));
  const openTocBtn = document.getElementById('open-toc-btn');
  if (openTocBtn) {
    openTocBtn.addEventListener('click', () => openTocDrawer(openTocBtn));
  }

  function stripClozeDelimiters(raw) {
    const src = String(raw == null ? '' : raw);
    if (!src.includes('==')) return src;
    const clozeRe = /==[^=\n](?:[^\n]*?[^=\n])??==/g;
    const tokenRe = /`[^`\n]+?`|(?<!\\)\$\$(?:\\[\s\S]|(?!\$\$)[^\\])+?\$\$|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+?\$|==[^=\n](?:[^\n]*?[^=\n])??==/g;
    return src.replace(tokenRe, tok => {
      if (tok.startsWith('`')) return tok;
      if (tok.startsWith('$')) {
        const delim = tok.startsWith('$$') ? '$$' : '$';
        const body = tok.slice(delim.length, -delim.length);
        if (!body.includes('==')) return tok;
        const cleanBody = body.replace(clozeRe, m => {
          const inner = m.slice(2, -2);
          if (/^\s/.test(inner) && /\s$/.test(inner)) return m;
          const trimmed = inner.trim();
          return trimmed ? trimmed : m;
        });
        return delim + cleanBody + delim;
      }
      if (tok.startsWith('==') && tok.endsWith('==') && tok.length > 4) {
        const trimmed = tok.slice(2, -2).trim();
        return trimmed ? trimmed : tok;
      }
      return tok;
    });
  }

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
        lines.push('', '【例题题干】', stripClozeDelimiters(info.rawText));
        lines.push('', `【我卡住的具体步骤：第 ${stepObj.num} 步】`, stripClozeDelimiters(stepObj.board || stepObj.action));
        if (stepObj.talk) lines.push(`老师当时的讲解：${stripClozeDelimiters(stepObj.talk)}`);
        else if (stepObj.reason) lines.push(`原解析给出的理由：${stripClozeDelimiters(stepObj.reason)}`);
      }
    } else if (activeRescue.bubbleIdx && Array.isArray(info.bubbles)) {
      const bObj = info.bubbles.find(b => b.num === activeRescue.bubbleIdx);
      if (info.rawText) lines.push('', '【左边黑板内容】', stripClozeDelimiters(info.rawText));
      if (bObj) lines.push('', `【我卡住的那句讲解（第 ${bObj.num} 句）】`, stripClozeDelimiters(bObj.text));
    } else if (info.rawText) {
      lines.push('', '【当前卡片黑板原文】', stripClozeDelimiters(info.rawText));
    }
    if (info.kind === 'exercise') {
      const meta = cardMetaById.get(activeRescue.cardId);
      const exId = info.exId || (meta && meta.exId) || '';
      if (exId) {
        const evalVal = state.evals[exId] || '';
        const modeVal = state.modes[exId] || getPreferredMathMode();
        const draftVal = (state.drafts[exId] || '').trim();
        if (evalVal) lines.push('', `【我的练习自评】${evalVal}`);
        if (modeVal === 'image') {
          lines.push('', '【我目前的作答方式】手写 / 答案在图片上');
        } else if (draftVal) {
          lines.push('', `【我目前的作答草稿（${modeVal === 'latex' ? 'LaTeX' : 'Typst'}）】`, draftVal);
        }
      }
    } else if (info.kind === 'quick_check' && activeRescue.cardId in state.quizAnswers) {
      const savedAns = state.quizAnswers[activeRescue.cardId];
      const mode = info.quizMode || 'single';
      const opts = Array.isArray(info.quizOptions) ? info.quizOptions : [];
      if (mode === 'fill') {
        const acc = Array.isArray(info.quizAccept) ? info.quizAccept.join(' / ') : '';
        lines.push('', `【我的快检作答】我填了：${savedAns}${acc ? `（参考答案：${acc}）` : ''}`);
      } else if (mode === 'multi') {
        const sel = Array.isArray(savedAns) ? savedAns : [];
        const exp = Array.isArray(info.quizAnswers) ? info.quizAnswers : [];
        lines.push('', `【我的快检作答】我选了 ${formatChoiceIndices(sel) || '未选'}（正确为 ${formatChoiceIndices(exp)}）`);
      } else if (typeof savedAns === 'number') {
        const chosenText = opts[savedAns] ? `（${stripClozeDelimiters(opts[savedAns])}）` : '';
        const rightText = typeof info.quizAnswer === 'number' ? String.fromCharCode(65 + info.quizAnswer) : '';
        lines.push('', `【我的快检作答】我选了 ${String.fromCharCode(65 + savedAns)}${chosenText}${rightText ? `，正确选项为 ${rightText}` : ''}`);
      }
    }
    if (info.prevTitle && info.prevSummary) {
      lines.push('', `【上一张卡摘要（供衔接参考）】${info.prevTitle}：${stripClozeDelimiters(info.prevSummary)}`);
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
    const triggerEl = document.activeElement;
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
    let plainHtml = info.plainHtml || '';
    let analogyText = info.analogy || '';
    let analogyHtml = info.analogyHtml || '';
    if (activeRescue.stepNum && Array.isArray(info.steps)) {
      const sObj = info.steps.find(s => s.num === activeRescue.stepNum);
      if (sObj && (sObj.plainHtml || sObj.plain)) {
        plainText = sObj.plain || '';
        plainHtml = sObj.plainHtml || '';
      }
    } else if (activeRescue.bubbleIdx && Array.isArray(info.bubbles)) {
      const bObj = info.bubbles.find(b => b.num === activeRescue.bubbleIdx);
      if (bObj && (bObj.plainHtml || bObj.plain)) {
        plainText = bObj.plain || '';
        plainHtml = bObj.plainHtml || '';
      }
    }

    const hasTier1 = Boolean(plainHtml || plainText || analogyHtml || analogyText);
    if (hasTier1) {
      rescueTier1.hidden = false;
      rescueTier2.hidden = true;
      let htmlParts = '';
      if (plainHtml) htmlParts += `<div class="rescue-plain-rich">${plainHtml}</div>`;
      else if (plainText) htmlParts += `<p>${renderRescueInline(plainText).replace(/\n/g, '<br>')}</p>`;
      if (analogyHtml) htmlParts += `<div class="analogy-line"><strong>直觉类比：</strong>${analogyHtml}</div>`;
      else if (analogyText) htmlParts += `<div class="analogy-line"><strong>直觉类比：</strong>${renderRescueInline(analogyText)}</div>`;
      rescuePlainContent.innerHTML = htmlParts;
      renderMathSafe(rescuePlainContent);
    } else {
      rescueTier1.hidden = true;
      rescueTier2.hidden = false;
    }

    document.querySelectorAll('#rescue-chips .rescue-chip').forEach(ch => {
      const isAct = activeRescue.chips.includes(ch.dataset.chip);
      ch.classList.toggle('active', isAct);
      ch.setAttribute('aria-pressed', isAct ? 'true' : 'false');
    });
    rescueUnmarkBtn.hidden = !state.stuck[cardId];
    rescuePromptPreview.value = buildRescuePrompt();

    closeAllDrawers(false);
    closeSettingsPopover();
    closeTimerPopover();
    backdrop.hidden = false;
    rescueDrawer.hidden = false;
    activeDialogEl = rescueDrawer;
    if (window.SwipeFocusTrap && typeof window.SwipeFocusTrap.activate === 'function') {
      window.SwipeFocusTrap.activate(rescueDrawer, { returnFocusTo: triggerEl });
    }
  }

  document.getElementById('rescue-got-it-btn').addEventListener('click', ev => {
    playSfx('success', ev);
    closeAllDrawers(true);
  });
  document.getElementById('rescue-show-tier2-btn').addEventListener('click', ev => {
    playSfx('warn', ev);
    rescueTier2.hidden = false;
    rescuePromptPreview.value = buildRescuePrompt();
    scrollChildSafe(rescueDrawer ? rescueDrawer.querySelector('.drawer-body') : null, rescueTier2);
  });
  document.querySelectorAll('#rescue-chips .rescue-chip').forEach(ch => {
    ch.addEventListener('click', ev => {
      playSfx('warn', ev);
      const val = ch.dataset.chip;
      const idx = activeRescue.chips.indexOf(val);
      if (idx >= 0) activeRescue.chips.splice(idx, 1);
      else activeRescue.chips.push(val);
      const on = idx < 0;
      ch.classList.toggle('active', on);
      ch.setAttribute('aria-pressed', on ? 'true' : 'false');
      rescuePromptPreview.value = buildRescuePrompt();
    });
  });
  rescueCustomNote.addEventListener('input', () => { rescuePromptPreview.value = buildRescuePrompt(); });
  if (rescueMarkOnlyBtn) {
    rescueMarkOnlyBtn.addEventListener('click', ev => {
      if (!activeRescue.cardId) return;
      playSfx('tap', ev);
      state.stuck[activeRescue.cardId] = {
        stepNum: activeRescue.stepNum,
        bubbleIdx: activeRescue.bubbleIdx,
        chips: [...activeRescue.chips],
        note: (rescueCustomNote.value || '').trim(),
        at: new Date().toISOString(),
      };
      saveState(state);
      refreshIndicators();
      closeAllDrawers(true);
      if (typeof window.showSwipeToast === 'function') {
        window.showSwipeToast('已标为「待追问」，可在复盘页或目录中统一回看');
      }
    });
  }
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
    copyText(text, rescueCopyBtn, 'swipe-review-rescue.md');
  });
  rescueUnmarkBtn.addEventListener('click', () => {
    if (!activeRescue.cardId) return;
    delete state.stuck[activeRescue.cardId];
    saveState(state);
    refreshIndicators();
    closeAllDrawers(true);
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
      playSfx('tap', ev);
      const card = btn.closest('.swipe-card');
      if (!card) return;
      const chips = [...card.querySelectorAll('.cloze-chip')];
      const revealAll = btn.dataset.revealedAll !== 'true';
      chips.forEach(ch => {
        ch.dataset.revealed = revealAll ? 'true' : 'false';
        if (typeof syncClozeChipAria === 'function') syncClozeChipAria(ch);
      });
      syncCardClozeButton(card);
      saveCardClozeState(card);
    });
  });

  // Per-card quick notes ("📝 速记")
  function syncCardNotesFromState() {
    document.querySelectorAll('.card-note-toggle').forEach(btn => {
      const cid = btn.dataset.cardId;
      const panel = document.getElementById(`note-panel-${cid}`);
      const ta = panel ? panel.querySelector('.card-note-input') : null;
      const val = (cid && state.notes && typeof state.notes[cid] === 'string') ? state.notes[cid] : '';
      if (ta && document.activeElement !== ta) ta.value = val;
      btn.classList.toggle('has-note', Boolean(val.trim()));
      btn.textContent = val.trim() ? '📝 速记*' : '📝 速记';
    });
  }
  document.querySelectorAll('.card-note-toggle').forEach(btn => {
    btn.addEventListener('click', ev => {
      ev.stopPropagation();
      playSfx('tap', ev);
      const cid = btn.dataset.cardId;
      const panel = document.getElementById(`note-panel-${cid}`);
      if (!panel) return;
      const willOpen = panel.hidden;
      panel.hidden = !willOpen;
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
      if (willOpen) {
        const ta = panel.querySelector('.card-note-input');
        if (ta) ta.focus();
      }
    });
  });
  document.querySelectorAll('.card-note-input').forEach(ta => {
    const cid = ta.dataset.noteInput;
    if (!cid) return;
    ta.addEventListener('input', () => {
      state.notes[cid] = ta.value;
      persistStateDeferred(250);
      const btn = document.querySelector(`.card-note-toggle[data-card-id="${escSel(cid)}"]`);
      if (btn) {
        const has = Boolean(ta.value.trim());
        btn.classList.toggle('has-note', has);
        btn.textContent = has ? '📝 速记*' : '📝 速记';
      }
    });
    ta.addEventListener('blur', () => {
      if (typeof window.flushPendingSaveState === 'function') window.flushPendingSaveState();
    });
  });
  syncCardNotesFromState();

  // Active per-card time-on-task tracker (1s tick while visible & recently active)
  let lastActiveTimeAt = Date.now();
  let unsavedTimeTicks = 0;
  ['pointerdown', 'keydown', 'wheel', 'touchstart', 'input'].forEach(evtType => {
    document.addEventListener(evtType, () => { lastActiveTimeAt = Date.now(); }, { capture: true, passive: true });
  });
  setInterval(() => {
    if (document.visibilityState !== 'visible' || isOverview) return;
    if (idleReminderToast && !idleReminderToast.hidden) return;
    if (Date.now() - lastActiveTimeAt > 90000) return;
    const card = cards[currentIdx];
    if (!card || !card.dataset.cardId) return;
    const cid = card.dataset.cardId;
    if (cid === 'card-review') return;
    state.timeSpent[cid] = (Number(state.timeSpent[cid]) || 0) + 1;
    unsavedTimeTicks += 1;
    if (unsavedTimeTicks >= 10) {
      unsavedTimeTicks = 0;
      persistStateDeferred(300);
    }
  }, 1000);

  // Unified progressive dialogue & synced whiteboard controllers
  cards.forEach(card => {
    const cardId = card.dataset.cardId;
    const chatPane = card.querySelector('.chat-pane[data-progressive="true"]');
    if (!chatPane) return;
    const beats = [...chatPane.querySelectorAll('.chat-msg[data-beat-idx]')];
    if (beats.length <= 1) return;
    const boardPane = card.querySelector('.board-pane');
    const boardBlocks = [...card.querySelectorAll('.board-block[data-board-step]')];
    const waitHint = card.querySelector('.board-pane .board-wait-hint');
    const prevBeatBtn = chatPane.querySelector('.chat-prev-btn');
    const nextBeatBtn = chatPane.querySelector('.chat-next-btn');
    const doneHintBtn = chatPane.querySelector('.chat-done-hint');
    const expandBtn = chatPane.querySelector('.chat-expand-all-btn');
    const mobileNextBtn = card.querySelector('[data-mobile-next-beat]');
    const initial = Math.max(1, parseInt(chatPane.dataset.initialShown || '1', 10) || 1);
    const savedBeat = state.beats && Number.isFinite(Number(state.beats[cardId])) ? Number(state.beats[cardId]) : initial;
    let shown = Math.min(Math.max(savedBeat, initial), beats.length);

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
          scrollChildSafe(boardPane, blk);
        }
      });
      if (waitHint) waitHint.hidden = anyBoardVisible;
      if (justRevealed && beats[shown - 1]) {
        flashReveal(beats[shown - 1]);
        scrollChildSafe(chatPane, beats[shown - 1]);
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
      if (prevBeatBtn) prevBeatBtn.hidden = shown <= initial;
      if (doneHintBtn) doneHintBtn.hidden = hasMore;
      if (expandBtn) expandBtn.textContent = hasMore ? '展开本页全部' : '收起重新听';
      if (mobileNextBtn) {
        mobileNextBtn.hidden = !hasMore;
        if (hasMore) mobileNextBtn.textContent = `继续听讲 (${shown}/${beats.length}) ↓`;
      }
    }

    syncDialogue(false);
    function persistBeat() {
      state.beats[cardId] = shown;
      persistStateDeferred(250);
    }
    if (prevBeatBtn) {
      prevBeatBtn.addEventListener('click', ev => {
        if (shown > initial) {
          shown -= 1;
          playSfx('tap', ev);
          persistBeat();
          syncDialogue(false);
        }
      });
    }
    if (nextBeatBtn) {
      nextBeatBtn.addEventListener('click', ev => {
        if (shown < beats.length) {
          shown += 1;
          const newly = beats[shown - 1];
          playSfx(newly && newly.classList.contains('is-warn') ? 'warn' : 'step', ev);
          persistBeat();
          syncDialogue(true);
        }
      });
    }
    if (doneHintBtn) {
      doneHintBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        stepCard(1, true, ev);
      });
    }
    if (expandBtn) {
      expandBtn.addEventListener('click', () => {
        shown = shown < beats.length ? beats.length : initial;
        persistBeat();
        syncDialogue(false);
      });
    }
    dialogueControllers.set(cardId, {
      hasMore: () => shown < beats.length,
      canRetreat: () => shown > initial,
      syncView: () => syncDialogue(false),
      syncFromState: () => {
        const s = state.beats && Number.isFinite(Number(state.beats[cardId])) ? Number(state.beats[cardId]) : initial;
        shown = Math.min(Math.max(s, initial), beats.length);
        syncDialogue(false);
      },
      retreat: () => {
        if (shown > initial) {
          shown -= 1;
          playSfx('tap');
          persistBeat();
          syncDialogue(false);
          return true;
        }
        return false;
      },
      advance: () => {
        if (shown < beats.length) {
          shown += 1;
          const newly = beats[shown - 1];
          playSfx(newly && newly.classList.contains('is-warn') ? 'warn' : 'step');
          persistBeat();
          syncDialogue(true);
          return true;
        }
        return false;
      },
    });
  });

  // Worked examples: synced Left Blackboard derivation + Right Chat step bubbles
  cards.forEach(card => {
    const cardId = card.dataset.cardId;
    const box = card.querySelector('.example-box');
    if (!box) return;
    const chatRows = [...box.querySelectorAll('.step-row')];
    const boardRows = [...card.querySelectorAll('.board-step-item')];
    if (!chatRows.length) return;
    const boardPane = card.querySelector('.board-pane');
    const hint = card.querySelector('.steps-hint');
    const afterNotes = card.querySelector('.ex-after-steps');
    const prevB = box.querySelector('.step-prev-btn');
    const nextB = box.querySelector('.step-next-btn');
    const doneB = box.querySelector('.step-done-hint');
    const allB = box.querySelector('.step-all-btn');
    const mobileNextBtn = card.querySelector('[data-mobile-next-beat]');
    const savedStep = state.steps && Number.isFinite(Number(state.steps[cardId])) ? Number(state.steps[cardId]) : 0;
    let shown = Math.min(Math.max(savedStep, 0), chatRows.length);

    function renderSteps(justRevealed = false) {
      chatRows.forEach((r, idx) => { r.hidden = !isOverview && idx >= shown; });
      boardRows.forEach((r, idx) => { r.hidden = !isOverview && idx >= shown; });
      if (hint) hint.hidden = isOverview || shown > 0;
      if (afterNotes) afterNotes.hidden = !isOverview && shown < chatRows.length;

      if (justRevealed && shown > 0) {
        const cEl = chatRows[shown - 1];
        const bEl = boardRows[shown - 1];
        if (cEl) { flashReveal(cEl); scrollChildSafe(box, cEl); }
        if (bEl) { flashReveal(bEl); scrollChildSafe(boardPane, bEl); }
      }

      const hasMore = shown < chatRows.length;
      if (prevB) prevB.hidden = shown <= 0;
      if (nextB) {
        nextB.hidden = !hasMore;
        if (shown === 0) nextB.textContent = `听老师讲第 1 步 (0/${chatRows.length}) →`;
        else if (hasMore) nextB.textContent = `继续第 ${shown + 1} 步 (${shown}/${chatRows.length}) →`;
      }
      if (doneB) doneB.hidden = hasMore;
      if (allB) allB.textContent = hasMore ? '展开全部步骤' : '收起重新看';
      if (mobileNextBtn) {
        mobileNextBtn.hidden = !hasMore;
        if (hasMore) mobileNextBtn.textContent = `第 ${shown + 1} 步 (${shown}/${chatRows.length}) →`;
      }
    }

    renderSteps(false);
    function persistStep() {
      state.steps[cardId] = shown;
      persistStateDeferred(250);
    }
    if (prevB) {
      prevB.addEventListener('click', ev => {
        if (shown > 0) {
          shown -= 1;
          playSfx('tap', ev);
          persistStep();
          renderSteps(false);
        }
      });
    }
    if (nextB) {
      nextB.addEventListener('click', ev => {
        if (shown < chatRows.length) {
          shown += 1;
          playSfx('step', ev);
          persistStep();
          renderSteps(true);
        }
      });
    }
    if (doneB) {
      doneB.addEventListener('click', ev => {
        ev.stopPropagation();
        stepCard(1, true, ev);
      });
    }
    if (allB) {
      allB.addEventListener('click', () => {
        shown = shown < chatRows.length ? chatRows.length : 0;
        persistStep();
        renderSteps(false);
      });
    }
    dialogueControllers.set(cardId, {
      hasMore: () => shown < chatRows.length,
      canRetreat: () => shown > 0,
      syncView: () => renderSteps(false),
      syncFromState: () => {
        const s = state.steps && Number.isFinite(Number(state.steps[cardId])) ? Number(state.steps[cardId]) : 0;
        shown = Math.min(Math.max(s, 0), chatRows.length);
        renderSteps(false);
      },
      retreat: () => {
        if (shown > 0) {
          shown -= 1;
          playSfx('tap');
          persistStep();
          renderSteps(false);
          return true;
        }
        return false;
      },
      advance: () => {
        if (shown < chatRows.length) {
          shown += 1;
          playSfx('step');
          persistStep();
          renderSteps(true);
          return true;
        }
        return false;
      },
    });
  });

  // Mobile portrait quick switcher bar inside split cards
  cards.forEach(card => {
    const split = card.querySelector('.card-split');
    const bar = card.querySelector('.mobile-pane-bar');
    if (!split || !bar) return;
    const boardPane = split.querySelector('.board-pane');
    const chatPane = split.querySelector('.chat-pane');
    const tabBtns = [...bar.querySelectorAll('[data-pane-jump]')];
    tabBtns.forEach(btn => {
      btn.addEventListener('click', ev => {
        ev.stopPropagation();
        const dest = btn.dataset.paneJump === 'chat' ? chatPane : boardPane;
        tabBtns.forEach(b => {
          const on = b === btn;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        if (dest) scrollChildSafe(split, dest, { padding: 48 });
      });
    });
    const mNext = bar.querySelector('[data-mobile-next-beat]');
    if (mNext) {
      mNext.addEventListener('click', ev => {
        ev.stopPropagation();
        const ctrl = dialogueControllers.get(card.dataset.cardId);
        if (ctrl && ctrl.hasMore()) {
          ctrl.advance();
          if (chatPane) scrollChildSafe(split, chatPane, { padding: 48 });
        }
      });
    }
  });

  // 3-second Quick Check wiring (single, boolean, multi-select, fill-in/numeric)
  const qcBoxes = [...document.querySelectorAll('.quick-check-box')];
  function applyQuickCheck(box, selectedIdx, ev = null, silent = false) {
    const qcId = box.dataset.qcId;
    const ansIdx = parseInt(box.dataset.answer, 10);
    const opts = [...box.querySelectorAll('.qc-option')];
    const fb = box.querySelector('.qc-feedback');
    const verdict = box.querySelector('.qc-verdict');
    const stuckShortcut = box.querySelector('.qc-stuck-btn');

    opts.forEach((opt, i) => {
      opt.classList.remove('is-correct', 'is-wrong', 'is-selected', 'is-missed');
      opt.setAttribute('aria-pressed', i === selectedIdx ? 'true' : 'false');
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
      if (!silent) scrollChildSafe(box, fb);
    }
    state.quizAnswers[qcId] = selectedIdx;
    saveState(state);
    refreshIndicators();
    if (typeof onIdleContextChange === 'function') onIdleContextChange();
  }

  function applyQuickCheckMulti(box, selectedList, ev = null, silent = false) {
    const qcId = box.dataset.qcId;
    let ansList = [];
    try { ansList = JSON.parse(box.dataset.answers || '[]'); } catch (_e) {}
    const expected = [...new Set(ansList.map(Number).filter(Number.isFinite))].sort((a, b) => a - b);
    const chosen = [...new Set((selectedList || []).map(Number).filter(Number.isFinite))].sort((a, b) => a - b);
    const opts = [...box.querySelectorAll('.qc-option-multi')];
    const fb = box.querySelector('.qc-feedback');
    const verdict = box.querySelector('.qc-verdict');
    const stuckShortcut = box.querySelector('.qc-stuck-btn');

    opts.forEach((opt, i) => {
      const inExp = expected.includes(i);
      const inSel = chosen.includes(i);
      opt.classList.remove('is-selected', 'is-correct', 'is-wrong', 'is-missed');
      opt.setAttribute('aria-pressed', inSel ? 'true' : 'false');
      const chk = opt.querySelector('.qc-check');
      if (chk) chk.textContent = inSel ? '☑' : '☐';
      if (inExp && inSel) opt.classList.add('is-correct');
      else if (inExp && !inSel) opt.classList.add('is-missed');
      else if (!inExp && inSel) opt.classList.add('is-wrong');
    });

    const ok = chosen.length === expected.length && chosen.every((v, idx) => v === expected[idx]);
    if (!silent) playSfx(ok ? 'success' : 'warn', ev);
    if (fb) {
      fb.hidden = false;
      fb.classList.toggle('is-correct', ok);
      fb.classList.toggle('is-wrong', !ok);
      if (verdict) verdict.textContent = ok ? '✓ 全部选对！' : `✗ 差一点，正确选项是 ${formatChoiceIndices(expected)}`;
      if (stuckShortcut) stuckShortcut.hidden = ok;
      if (!silent) scrollChildSafe(box, fb);
    }
    box._pendingMulti = [...chosen];
    state.quizAnswers[qcId] = chosen;
    saveState(state);
    refreshIndicators();
    if (typeof onIdleContextChange === 'function') onIdleContextChange();
  }

  function applyQuickCheckFill(box, rawInput, ev = null, silent = false) {
    const qcId = box.dataset.qcId;
    const val = String(rawInput == null ? '' : rawInput).trim();
    if (!val) return;
    let accepted = [];
    try { accepted = JSON.parse(box.dataset.accept || '[]'); } catch (_e) {}
    const input = box.querySelector('.qc-fill-input');
    if (input && document.activeElement !== input) input.value = val;
    const fb = box.querySelector('.qc-feedback');
    const verdict = box.querySelector('.qc-verdict');
    const stuckShortcut = box.querySelector('.qc-stuck-btn');
    const ok = accepted.length > 0 && accepted.some(a => fillMatchesCandidate(val, a));
    if (!silent) playSfx(ok ? 'success' : 'warn', ev);
    if (fb) {
      fb.hidden = false;
      fb.classList.toggle('is-correct', ok);
      fb.classList.toggle('is-wrong', !ok);
      if (verdict) {
        verdict.textContent = ok
          ? '✓ 秒答正确！'
          : (accepted.length ? `✗ 差一点，参考答案：${accepted.join(' / ')}` : '已提交，请核对下方解析');
      }
      if (stuckShortcut) stuckShortcut.hidden = ok;
      if (!silent) scrollChildSafe(box, fb);
    }
    state.quizAnswers[qcId] = val;
    saveState(state);
    refreshIndicators();
    if (typeof onIdleContextChange === 'function') onIdleContextChange();
  }

  function syncQuickCheckBoxFromState(box) {
    const qcId = box.dataset.qcId;
    const mode = box.dataset.qcMode || 'single';
    const fb = box.querySelector('.qc-feedback');
    if (!(qcId in state.quizAnswers)) {
      if (fb) {
        fb.hidden = true;
        fb.classList.remove('is-correct', 'is-wrong');
      }
      box.querySelectorAll('.qc-option').forEach(opt => {
        opt.classList.remove('is-correct', 'is-wrong', 'is-selected', 'is-missed');
        opt.setAttribute('aria-pressed', 'false');
        const chk = opt.querySelector('.qc-check');
        if (chk) chk.textContent = '☐';
      });
      box._pendingMulti = [];
      const inp = box.querySelector('.qc-fill-input');
      if (inp && document.activeElement !== inp) inp.value = '';
      return;
    }
    const saved = state.quizAnswers[qcId];
    if (mode === 'fill') {
      applyQuickCheckFill(box, saved, null, true);
    } else if (mode === 'multi') {
      const list = Array.isArray(saved) ? saved : (saved && Array.isArray(saved.selected) ? saved.selected : []);
      applyQuickCheckMulti(box, list, null, true);
    } else if (typeof saved === 'number') {
      applyQuickCheck(box, saved, null, true);
    }
  }

  qcBoxes.forEach(box => {
    const mode = box.dataset.qcMode || 'single';
    if (mode === 'fill') {
      const input = box.querySelector('.qc-fill-input');
      const submitBtn = box.querySelector('.qc-fill-submit');
      const doSubmit = ev => {
        if (!input) return;
        const val = input.value.trim();
        if (!val) {
          input.focus();
          return;
        }
        applyQuickCheckFill(box, val, ev, false);
      };
      if (submitBtn) submitBtn.addEventListener('click', doSubmit);
      if (input) {
        input.addEventListener('keydown', ev => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            doSubmit(ev);
          }
        });
      }
    } else if (mode === 'multi') {
      box._pendingMulti = [];
      box.querySelectorAll('.qc-option-multi').forEach(opt => {
        opt.addEventListener('click', ev => {
          const idx = parseInt(opt.dataset.optIdx, 10);
          if (!Array.isArray(box._pendingMulti)) box._pendingMulti = [];
          const pos = box._pendingMulti.indexOf(idx);
          if (pos >= 0) box._pendingMulti.splice(pos, 1);
          else box._pendingMulti.push(idx);
          const sel = pos < 0;
          opt.classList.remove('is-correct', 'is-wrong', 'is-missed');
          opt.classList.toggle('is-selected', sel);
          opt.setAttribute('aria-pressed', sel ? 'true' : 'false');
          const chk = opt.querySelector('.qc-check');
          if (chk) chk.textContent = sel ? '☑' : '☐';
          playSfx('tap', ev);
        });
      });
      const submitBtn = box.querySelector('.qc-multi-submit');
      if (submitBtn) {
        submitBtn.addEventListener('click', ev => {
          if (!box._pendingMulti || !box._pendingMulti.length) {
            if (typeof window.showSwipeToast === 'function') window.showSwipeToast('请先至少勾选一个选项');
            return;
          }
          applyQuickCheckMulti(box, box._pendingMulti, ev, false);
        });
      }
    } else {
      box.querySelectorAll('.qc-option').forEach(opt => {
        opt.addEventListener('click', ev => applyQuickCheck(box, parseInt(opt.dataset.optIdx, 10), ev, false));
      });
    }
    syncQuickCheckBoxFromState(box);
    const qcNextBtn = box.querySelector('.qc-next-btn');
    if (qcNextBtn) {
      qcNextBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        stepCard(1, true, ev);
      });
    }
  });

  // Exercise cards wiring (Typst / LaTeX + Image + Self-eval workflow)
  initSwipeExerciseCards(exCards, state, {
    onEvalChange: (next, ev) => {
      if (next === '独立做对') playSfx('success', ev);
      else if (next === '看提示做对' || next === '与答案解法不一样/不确定对错') playSfx('mid', ev);
      else if (next === '提示后无思路' || next === '做错') playSfx('warn', ev);
      else playSfx('tap', ev);
      refreshIndicators();
    },
    onMathModeSync: nextMode => syncMathModeOptionButtons(nextMode),
  });

  // Exercise local image preview gallery + native <canvas> scratchpad (#20)
  const exerciseImages = new Map();
  let imgSeq = 0;

  function compressImageBlob(fileOrBlob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('read failed'));
      reader.onload = () => {
        const dataUrl = String(reader.result || '');
        const img = new Image();
        img.onload = () => {
          const maxDim = 1400;
          let w = img.naturalWidth || img.width;
          let h = img.naturalHeight || img.height;
          if (w <= maxDim && h <= maxDim) {
            resolve(dataUrl);
            return;
          }
          const scale = Math.min(maxDim / w, maxDim / h);
          w = Math.max(1, Math.round(w * scale));
          h = Math.max(1, Math.round(h * scale));
          const c = document.createElement('canvas');
          c.width = w;
          c.height = h;
          const ctx2d = c.getContext('2d');
          if (!ctx2d) {
            resolve(dataUrl);
            return;
          }
          ctx2d.drawImage(img, 0, 0, w, h);
          try {
            resolve(c.toDataURL('image/jpeg', 0.84));
          } catch (_e) {
            resolve(dataUrl);
          }
        };
        img.onerror = () => resolve(dataUrl);
        img.src = dataUrl;
      };
      reader.readAsDataURL(fileOrBlob);
    });
  }

  function renderExerciseImages(exCard) {
    const exId = exCard.dataset.exId;
    const grid = exCard.querySelector('.img-preview-grid');
    if (!grid || !exId) return;
    const list = exerciseImages.get(exId) || [];
    grid.hidden = list.length === 0;
    grid.innerHTML = '';
    list.forEach(item => {
      const wrap = document.createElement('div');
      wrap.className = 'img-preview-item';
      const imgEl = document.createElement('img');
      imgEl.className = 'img-preview-thumb';
      imgEl.src = item.dataUrl;
      imgEl.alt = item.name || `${exId} 作答图片`;
      const rmBtn = document.createElement('button');
      rmBtn.type = 'button';
      rmBtn.className = 'img-preview-remove';
      rmBtn.setAttribute('aria-label', '移除图片');
      rmBtn.textContent = '×';
      rmBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        const cur = exerciseImages.get(exId) || [];
        exerciseImages.set(exId, cur.filter(x => x.id !== item.id));
        renderExerciseImages(exCard);
      });
      wrap.appendChild(imgEl);
      wrap.appendChild(rmBtn);
      grid.appendChild(wrap);
    });
  }

  function appendExerciseImageDataUrl(exCard, dataUrl, name) {
    const exId = exCard.dataset.exId;
    if (!exId || !dataUrl) return;
    const list = exerciseImages.get(exId) || [];
    list.push({ id: `img-${++imgSeq}`, dataUrl, name: name || `${exId}-${list.length + 1}.png` });
    exerciseImages.set(exId, list);
    if (state.modes[exId] !== 'image') {
      state.modes[exId] = 'image';
      saveState(state);
      if (typeof exCard._applyAnswerMode === 'function') exCard._applyAnswerMode('image');
    }
    renderExerciseImages(exCard);
  }

  exCards.forEach(exCard => {
    const uploadBtn = exCard.querySelector('.img-upload-btn');
    const uploadInput = exCard.querySelector('.img-upload-input');
    if (uploadBtn && uploadInput) {
      uploadBtn.addEventListener('click', ev => {
        ev.stopPropagation();
        uploadInput.click();
      });
      uploadInput.addEventListener('change', () => {
        const files = [...(uploadInput.files || [])].filter(f => f && f.type && f.type.startsWith('image/'));
        files.forEach(file => {
          compressImageBlob(file).then(url => appendExerciseImageDataUrl(exCard, url, file.name)).catch(() => {});
        });
        uploadInput.value = '';
      });
    }

    const canvas = exCard.querySelector('.scratchpad-canvas');
    if (canvas && canvas.getContext) {
      const ctx2d = canvas.getContext('2d');
      let spTool = 'pen-dark';
      let drawing = false;
      let lastPt = null;
      const toolBtns = [...exCard.querySelectorAll('.sp-tool-btn')];
      toolBtns.forEach(btn => {
        btn.addEventListener('click', ev => {
          ev.stopPropagation();
          spTool = btn.dataset.spTool || 'pen-dark';
          toolBtns.forEach(b => {
            const on = b === btn;
            b.classList.toggle('active', on);
            b.setAttribute('aria-pressed', on ? 'true' : 'false');
          });
        });
      });
      function getCanvasPoint(ev) {
        const rect = canvas.getBoundingClientRect();
        const scaleX = rect.width > 0 ? canvas.width / rect.width : 1;
        const scaleY = rect.height > 0 ? canvas.height / rect.height : 1;
        return { x: (ev.clientX - rect.left) * scaleX, y: (ev.clientY - rect.top) * scaleY };
      }
      function configureStroke() {
        const isDark = document.documentElement.dataset.theme === 'dark';
        ctx2d.lineCap = 'round';
        ctx2d.lineJoin = 'round';
        if (spTool === 'eraser') {
          ctx2d.globalCompositeOperation = 'destination-out';
          ctx2d.lineWidth = 18;
          ctx2d.strokeStyle = 'rgba(0,0,0,1)';
        } else if (spTool === 'pen-red') {
          ctx2d.globalCompositeOperation = 'source-over';
          ctx2d.lineWidth = 2.6;
          ctx2d.strokeStyle = isDark ? '#F08B78' : '#B94232';
        } else {
          ctx2d.globalCompositeOperation = 'source-over';
          ctx2d.lineWidth = 2.4;
          ctx2d.strokeStyle = isDark ? '#E9EDE9' : '#1E2722';
        }
      }
      canvas.addEventListener('pointerdown', ev => {
        if (ev.button !== 0 && ev.pointerType === 'mouse') return;
        ev.stopPropagation();
        drawing = true;
        lastPt = getCanvasPoint(ev);
        if (canvas.setPointerCapture) {
          try { canvas.setPointerCapture(ev.pointerId); } catch (_e) {}
        }
        configureStroke();
        ctx2d.beginPath();
        ctx2d.moveTo(lastPt.x, lastPt.y);
        ctx2d.lineTo(lastPt.x + 0.1, lastPt.y + 0.1);
        ctx2d.stroke();
      });
      canvas.addEventListener('pointermove', ev => {
        if (!drawing || !lastPt) return;
        ev.stopPropagation();
        const pt = getCanvasPoint(ev);
        configureStroke();
        ctx2d.beginPath();
        ctx2d.moveTo(lastPt.x, lastPt.y);
        ctx2d.lineTo(pt.x, pt.y);
        ctx2d.stroke();
        lastPt = pt;
      });
      const stopDraw = ev => {
        if (!drawing) return;
        drawing = false;
        lastPt = null;
        if (canvas.releasePointerCapture && ev && ev.pointerId !== undefined) {
          try { canvas.releasePointerCapture(ev.pointerId); } catch (_e) {}
        }
      };
      canvas.addEventListener('pointerup', stopDraw);
      canvas.addEventListener('pointercancel', stopDraw);

      const clearBtn = exCard.querySelector('.sp-clear-btn');
      if (clearBtn) {
        clearBtn.addEventListener('click', ev => {
          ev.stopPropagation();
          ctx2d.save();
          ctx2d.setTransform(1, 0, 0, 1, 0, 0);
          ctx2d.clearRect(0, 0, canvas.width, canvas.height);
          ctx2d.restore();
        });
      }
      const saveImgBtn = exCard.querySelector('.sp-save-img-btn');
      if (saveImgBtn) {
        saveImgBtn.addEventListener('click', ev => {
          ev.stopPropagation();
          const outC = document.createElement('canvas');
          outC.width = canvas.width;
          outC.height = canvas.height;
          const octx = outC.getContext('2d');
          if (!octx) return;
          const isDark = document.documentElement.dataset.theme === 'dark';
          octx.fillStyle = isDark ? '#1D2320' : '#FFFFFF';
          octx.fillRect(0, 0, outC.width, outC.height);
          octx.drawImage(canvas, 0, 0);
          try {
            const url = outC.toDataURL('image/png');
            appendExerciseImageDataUrl(exCard, url, `${exCard.dataset.exId}-草稿.png`);
            if (typeof window.showSwipeToast === 'function') window.showSwipeToast('草稿已存为本题图片');
          } catch (_e) {}
        });
      }
    }
  });

  document.addEventListener('paste', ev => {
    const items = ev.clipboardData && ev.clipboardData.items ? [...ev.clipboardData.items] : [];
    const imgItem = items.find(it => it && it.type && it.type.startsWith('image/'));
    if (!imgItem) return;
    let targetEx = ev.target && ev.target.closest ? ev.target.closest('.exercise-card') : null;
    if (!targetEx && !isOverview && cards[currentIdx]) {
      targetEx = cards[currentIdx].querySelector('.exercise-card');
    }
    if (!targetEx) return;
    const blob = imgItem.getAsFile();
    if (!blob) return;
    ev.preventDefault();
    compressImageBlob(blob).then(url => {
      appendExerciseImageDataUrl(targetEx, url, `${targetEx.dataset.exId}-粘贴图片.png`);
      if (typeof window.showSwipeToast === 'function') window.showSwipeToast(`已将截图贴入 ${targetEx.dataset.exId} 作答区`);
    }).catch(() => {});
  });

  // Feedback & Errors draft JSON export
  function buildErrorsDraftJson() {
    const today = new Date().toISOString().slice(0, 10);
    const items = [];
    let seq = 1;
    exCards.forEach(card => {
      const exId = card.dataset.exId;
      const evalVal = state.evals[exId] || '';
      if (!isEvalWrong(evalVal)) return;
      const cardEl = card.closest('.swipe-card');
      const cid = cardEl ? cardEl.dataset.cardId : '';
      const info = (cid && CTX[cid]) ? CTX[cid] : {};
      const draft = (state.drafts[exId] || '').trim();
      const mode = state.modes[exId] || getPreferredMathMode();
      items.push({
        id: `ERR-${String(seq++).padStart(2, '0')}`,
        title: info.title || exId,
        source: info.exSource || info.lessonTitle || document.title,
        topic: info.unitTitle || '',
        error_type: evalVal === '提示后无思路' ? '思路卡壳' : '计算或概念失误',
        prompt: stripClozeDelimiters(info.rawText || ''),
        user_attempt: mode === 'image' ? '答案在图片上（详见另附图片）' : (draft || `（自评：${evalVal}）`),
        wrong_step: '待补充具体错步',
        cause: '待补充错因分析',
        first_step: '待补充正确第一步',
        correction: stripClozeDelimiters(info.exSolution || '待补充完整订正'),
        mastery: '未掌握',
        redo_dates: [today],
      });
    });
    Object.values(CTX).forEach(c => {
      if (c.kind !== 'quick_check' || !(c.id in state.quizAnswers)) return;
      if (isQuickCheckCorrect(c.id, state.quizAnswers[c.id])) return;
      const ansVal = state.quizAnswers[c.id];
      let attemptText = '';
      if (c.quizMode === 'fill') attemptText = `填写：${ansVal}`;
      else if (c.quizMode === 'multi') attemptText = `多选：${formatChoiceIndices(Array.isArray(ansVal) ? ansVal : [])}`;
      else if (typeof ansVal === 'number') attemptText = `选择：${String.fromCharCode(65 + ansVal)}`;
      items.push({
        id: `ERR-${String(seq++).padStart(2, '0')}`,
        title: c.title,
        source: c.lessonTitle || document.title,
        topic: c.unitTitle || '',
        error_type: '快检概念误判',
        prompt: stripClozeDelimiters(c.rawText || ''),
        user_attempt: attemptText,
        wrong_step: '快检判断偏差',
        cause: '待补充错因分析',
        first_step: '先复核定义与适用条件',
        correction: '详见快检原题解析',
        mastery: '未掌握',
        redo_dates: [today],
      });
    });
    return JSON.stringify(items, null, 2);
  }

  function copyFullFeedback(triggerBtn) {
    const preferredMath = getPreferredMathMode();
    const lines = buildExerciseFeedbackLines(exCards, state, preferredMath);

    const wrongQc = Object.values(CTX).filter(c => c.kind === 'quick_check' && c.id in state.quizAnswers && !isQuickCheckCorrect(c.id, state.quizAnswers[c.id]));
    if (wrongQc.length) {
      lines.push('', '【3 秒快检错题】');
      wrongQc.forEach(c => {
        const saved = state.quizAnswers[c.id];
        if (c.quizMode === 'fill') {
          const acc = Array.isArray(c.quizAccept) ? c.quizAccept.join(' / ') : '';
          lines.push(`- ${c.title}（我填了：${saved}，参考答案：${acc}）`);
        } else if (c.quizMode === 'multi') {
          const sel = Array.isArray(saved) ? saved : [];
          const exp = Array.isArray(c.quizAnswers) ? c.quizAnswers : [];
          lines.push(`- ${c.title}（我选了 ${formatChoiceIndices(sel)}，正确为 ${formatChoiceIndices(exp)}）`);
        } else {
          lines.push(`- ${c.title}（我选了 ${String.fromCharCode(65 + saved)}，正确为 ${String.fromCharCode(65 + c.quizAnswer)}）`);
        }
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

    const starredIds = getStarredIndices().map(i => cards[i].dataset.cardId);
    if (starredIds.length) {
      lines.push('', '【本节标星薄弱卡】');
      starredIds.forEach(id => {
        const info = CTX[id];
        if (!info) return;
        lines.push(`- ${info.unitTitle}｜${info.title}`);
      });
    }

    const noteEntries = Object.entries(state.notes || {}).filter(([id, txt]) => CTX[id] && typeof txt === 'string' && txt.trim());
    if (noteEntries.length) {
      lines.push('', '【本节课堂速记】');
      noteEntries.forEach(([id, txt]) => {
        const info = CTX[id];
        lines.push(`- ${info.unitTitle}｜${info.title}：${txt.trim().replace(/\n+/g, ' / ')}`);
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
        idle_remind_exercise_mode: IdleFocusReminder.getExerciseMode(),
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

    copyText(lines.join('\n'), triggerBtn, 'swipe-review-feedback.md');
  }
  document.querySelectorAll('.day-copy-trigger').forEach(btn => {
    btn.addEventListener('click', ev => {
      playSfx('success', ev);
      copyFullFeedback(btn);
    });
  });
  const reviewCopyErrorsBtn = document.getElementById('review-copy-errors-btn');
  if (reviewCopyErrorsBtn) {
    reviewCopyErrorsBtn.addEventListener('click', ev => {
      playSfx('success', ev);
      copyText(buildErrorsDraftJson(), reviewCopyErrorsBtn, 'errors-draft.json');
    });
  }

  // Settings popover extra tools: mobile quick actions (#22), shortcuts (#24), print (#19), progress export/import/reset (#17)
  if (settingsMobileOverviewBtn) {
    settingsMobileOverviewBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      closeSettingsPopover();
      setOverviewMode(!isOverview);
    });
  }
  if (settingsMobileAboutBtn) {
    settingsMobileAboutBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      closeSettingsPopover();
      if (typeof window.openSwipeAbout === 'function') window.openSwipeAbout(settingsToggleBtn);
    });
  }
  if (settingsShortcutsBtn) {
    settingsShortcutsBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      openShortcutsModal(settingsShortcutsBtn);
    });
  }
  document.body.classList.add('print-reveal-clozes');
  if (printKeepCloze) {
    printKeepCloze.addEventListener('change', () => {
      const keep = Boolean(printKeepCloze.checked);
      document.body.classList.toggle('print-keep-cloze', keep);
      document.body.classList.toggle('print-reveal-clozes', !keep);
    });
  }
  if (settingsPrintBtn) {
    settingsPrintBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      const keep = Boolean(printKeepCloze && printKeepCloze.checked);
      document.body.classList.toggle('print-keep-cloze', keep);
      document.body.classList.toggle('print-reveal-clozes', !keep);
      closeSettingsPopover();
      setTimeout(() => { window.print(); }, 60);
    });
  }

  function applyHydratedStateToUi(jumpToSavedIdx = false) {
    exCards.forEach(c => { if (typeof c._syncFromState === 'function') c._syncFromState(); });
    qcBoxes.forEach(syncQuickCheckBoxFromState);
    dialogueControllers.forEach(ctrl => { if (ctrl.syncFromState) ctrl.syncFromState(); });
    restoreSavedClozesOrDefault();
    syncCardNotesFromState();
    if (!state.starred || typeof state.starred !== 'object' || Array.isArray(state.starred)) state.starred = {};
    isWeakOnly = Boolean(state.weakOnly) && getStarredIndices().length > 0;
    state.weakOnly = isWeakOnly;
    document.body.classList.toggle('weak-filter-mode', isWeakOnly);
    if (jumpToSavedIdx) {
      const targetIdx = Math.min(Math.max(parseInt(state.currentIdx || 0, 10) || 0, 0), Math.max(total - 1, 0));
      currentIdx = targetIdx;
      setOverviewMode(state.viewMode === 'overview');
    }
    refreshIndicators();
    if (!isOverview) requestAnimationFrame(() => centerCard(currentIdx, false));
  }

  if (progressExportBtn) {
    progressExportBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      if (typeof window.flushPendingSaveState === 'function') window.flushPendingSaveState();
      const payload = {
        version: 1,
        docKey: STORAGE_KEY,
        title: document.title,
        exportedAt: new Date().toISOString(),
        state,
      };
      const safeName = (document.title || 'swipe-review').replace(/[\\/:*?"<>|]+/g, '-').slice(0, 48);
      try {
        const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${safeName}-progress.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        if (typeof window.showSwipeToast === 'function') window.showSwipeToast('本课学习进度已导出为 JSON');
      } catch (_e) {}
    });
  }
  if (progressImportBtn && progressImportInput) {
    progressImportBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      progressImportInput.click();
    });
    progressImportInput.addEventListener('change', () => {
      const file = progressImportInput.files && progressImportInput.files[0];
      progressImportInput.value = '';
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        try {
          const parsed = JSON.parse(String(reader.result || ''));
          const incoming = (parsed && typeof parsed === 'object' && parsed.state && typeof parsed.state === 'object') ? parsed.state : parsed;
          if (!incoming || typeof incoming !== 'object' || Array.isArray(incoming)) throw new Error('invalid');
          const sanitized = sanitizeStateObject(incoming, FALLBACK_STATE);
          Object.keys(FALLBACK_STATE).forEach(k => { state[k] = sanitized[k]; });
          saveState(state);
          applyHydratedStateToUi(true);
          closeSettingsPopover();
          if (typeof window.showSwipeToast === 'function') window.showSwipeToast('进度 JSON 导入成功');
        } catch (_e) {
          if (typeof window.showSwipeToast === 'function') window.showSwipeToast('导入失败：文件不是有效的进度 JSON');
        }
      };
      reader.readAsText(file, 'utf-8');
    });
  }
  if (progressResetBtn) {
    let resetConfirmTimer = null;
    const origResetLabel = progressResetBtn.textContent;
    progressResetBtn.addEventListener('click', ev => {
      ev.stopPropagation();
      if (progressResetBtn.dataset.confirming !== 'true') {
        progressResetBtn.dataset.confirming = 'true';
        progressResetBtn.classList.add('is-confirming');
        progressResetBtn.textContent = '确认清空本课进度？再点一次';
        if (resetConfirmTimer) clearTimeout(resetConfirmTimer);
        resetConfirmTimer = setTimeout(() => {
          delete progressResetBtn.dataset.confirming;
          progressResetBtn.classList.remove('is-confirming');
          progressResetBtn.textContent = origResetLabel;
        }, 4000);
        return;
      }
      if (resetConfirmTimer) clearTimeout(resetConfirmTimer);
      delete progressResetBtn.dataset.confirming;
      progressResetBtn.classList.remove('is-confirming');
      progressResetBtn.textContent = origResetLabel;

      const fresh = cloneFallbackValue(FALLBACK_STATE);
      Object.keys(state).forEach(k => { delete state[k]; });
      Object.assign(state, fresh);
      if (cards[0]) state.visited[cards[0].dataset.cardId] = true;
      exerciseImages.clear();
      exCards.forEach(renderExerciseImages);
      resetTimer();
      saveState(state);
      applyHydratedStateToUi(true);
      closeSettingsPopover();
      if (typeof window.showSwipeToast === 'function') window.showSwipeToast('已重置本课进度（保留全部全局偏好设置）');
    });
  }

  // Touch & pointer horizontal swipe with drag-follow, edge rubber-band & modality-aware guards
  const TOUCH_DRAG_IGNORE_SELECTOR = 'textarea, input, select, option, canvas, [contenteditable="true"], [data-no-swipe]';
  const MOUSE_DRAG_IGNORE_SELECTOR = 'textarea, input, select, option, button, summary, label, a, canvas, .cloze-chip, .custom-widget, svg, .table-wrap, .math-block, .chat-bubble, .board-block, [contenteditable="true"], [data-no-swipe]';
  let touchState = null;
  let pointerState = null;
  let dragging = false;
  let dragDx = 0;

  function hasTouchActionNone(target) {
    let el = target && target.nodeType === 1 ? target : (target && target.parentElement ? target.parentElement : null);
    while (el && el !== viewport) {
      if (window.getComputedStyle) {
        const ta = window.getComputedStyle(el).touchAction;
        if (ta === 'none') return true;
      }
      el = el.parentElement;
    }
    return false;
  }

  function applyEdgeDamping(dx) {
    if ((currentIdx === 0 && dx > 0) || (currentIdx >= total - 1 && dx < 0)) {
      return dx * 0.25;
    }
    return dx;
  }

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
      if (dx < 0) {
        if (!stepCard(1, true)) centerCard(currentIdx, true);
      } else if (dx > 0) {
        if (!stepCard(-1, true)) centerCard(currentIdx, true);
      } else centerCard(currentIdx, true);
    } else {
      centerCard(currentIdx, true);
    }
  }

  function markJustDragged() {
    justDragged = true;
    setTimeout(() => { justDragged = false; }, 250);
  }

  function cancelActiveTouchDrag() {
    const wasDragging = dragging && touchState && touchState.locked === 'x';
    touchState = null;
    dragging = false;
    dragDx = 0;
    track.classList.remove('is-dragging');
    if (wasDragging && !isOverview) centerCard(currentIdx, true);
  }

  // Dedicated Touch Events for mobile portrait & landscape reliability
  viewport.addEventListener('touchstart', ev => {
    if (isOverview || !ev.touches || ev.touches.length !== 1) {
      cancelActiveTouchDrag();
      return;
    }
    const target = ev.target;
    if ((target && target.closest && target.closest(TOUCH_DRAG_IGNORE_SELECTOR)) || hasTouchActionNone(target)) {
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
    const damped = applyEdgeDamping(dx);
    track.style.transform = `translate3d(${touchState.baseX + damped}px, 0, 0)`;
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
    if ((ev.target && ev.target.closest && ev.target.closest(ignoreSel)) || hasTouchActionNone(ev.target)) return;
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
    const damped = applyEdgeDamping(dx);
    track.style.transform = `translate3d(${pointerState.baseX + damped}px, 0, 0)`;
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

  // Debounced trackpad horizontal wheel swipe (respects horizontally scrollable math/tables/code/widgets)
  let lastWheelFlipAt = 0;
  viewport.addEventListener('wheel', ev => {
    if (isOverview || ev.ctrlKey) return;
    if (
      (deckDrawer && !deckDrawer.hidden)
      || (rescueDrawer && !rescueDrawer.hidden)
      || (shortcutsModal && !shortcutsModal.hidden)
      || (typeof window !== 'undefined' && typeof window.isSwipeCopyFallbackOpen === 'function' && window.isSwipeCopyFallbackOpen())
      || (typeof window !== 'undefined' && typeof window.isSwipeAboutOpen === 'function' && window.isSwipeAboutOpen())
    ) return;
    if (Math.abs(ev.deltaX) <= Math.abs(ev.deltaY) * 1.25 || Math.abs(ev.deltaX) <= 28) return;
    const target = ev.target;
    const scrollHost = target && target.closest ? target.closest('.katex-display, table, .table-wrap, .code-block-wrap, .custom-widget, pre') : null;
    if (scrollHost && scrollHost.scrollWidth > scrollHost.clientWidth + 2) return;
    if (canScrollHorizontally(target, -ev.deltaX)) return;
    const now = Date.now();
    if (now - lastWheelFlipAt < 420) return;
    lastWheelFlipAt = now;
    ev.preventDefault();
    if (ev.deltaX > 0) stepCard(1, true, ev);
    else if (ev.deltaX < 0) stepCard(-1, true, ev);
  }, { passive: false });

  // Guard against accidental clicks firing right after a swipe gesture
  viewport.addEventListener('click', ev => {
    if (justDragged) {
      ev.preventDefault();
      ev.stopPropagation();
    }
  }, true);

  // Keyboard shortcuts
  const SPACE_INTERACTIVE_SEL = 'button, a, summary, [role="button"], [role="switch"], [role="tab"], .cloze-chip';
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
      if (!deckDrawer.hidden || !rescueDrawer.hidden || (typeof shortcutsModal !== 'undefined' && shortcutsModal && !shortcutsModal.hidden)) {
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
      || (typeof window !== 'undefined' && typeof window.isSwipeCopyFallbackOpen === 'function' && window.isSwipeCopyFallbackOpen())
      || (typeof window !== 'undefined' && typeof window.isSwipeAboutOpen === 'function' && window.isSwipeAboutOpen())
      || (timerPopover && (!timerPopover.hidden || timerPopover.contains(document.activeElement)))
      || (settingsPopover && (!settingsPopover.hidden || settingsPopover.contains(document.activeElement)))
    ) return;

    if (ev.key === '?' && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      ev.preventDefault();
      playSfx('tap');
      if (shortcutsModal && !shortcutsModal.hidden) closeAllDrawers(true);
      else openShortcutsModal(document.activeElement);
      return;
    }
    if ((ev.key === 't' || ev.key === 'T') && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      if (!rescueDrawer.hidden || (shortcutsModal && !shortcutsModal.hidden)) return;
      ev.preventDefault();
      playSfx('tap');
      if (!deckDrawer.hidden) closeAllDrawers(true);
      else openTocDrawer(openTocBtn || document.activeElement);
      return;
    }

    if (
      !deckDrawer.hidden
      || !rescueDrawer.hidden
      || (shortcutsModal && !shortcutsModal.hidden)
    ) return;

    if (ev.key === 'ArrowRight' && !isOverview) {
      ev.preventDefault();
      stepCard(1);
    } else if (ev.key === 'ArrowLeft' && !isOverview) {
      ev.preventDefault();
      stepCard(-1);
    } else if (ev.key === ' ' && !isOverview) {
      const ae = document.activeElement;
      if (ae && ae.matches && ae.matches(SPACE_INTERACTIVE_SEL)) return;
      const card = cards[currentIdx];
      if (!card) return;
      if (ev.shiftKey) {
        const ctrl = dialogueControllers.get(card.dataset.cardId);
        if (ctrl && ctrl.canRetreat && ctrl.canRetreat()) {
          ev.preventDefault();
          ctrl.retreat();
        }
        return;
      }
      ev.preventDefault();
      const hiddenCloze = [...card.querySelectorAll('.cloze-chip[data-revealed="false"]')].find(el => el.offsetParent !== null);
      if (hiddenCloze) {
        hiddenCloze.dataset.revealed = 'true';
        if (typeof syncClozeChipAria === 'function') syncClozeChipAria(hiddenCloze);
        hiddenCloze.dispatchEvent(new CustomEvent('clozechange', { bubbles: true }));
        playSfx('tap');
        return;
      }
      const ctrl = dialogueControllers.get(card.dataset.cardId);
      if (ctrl && ctrl.hasMore()) {
        ctrl.advance();
        return;
      }
      stepCard(1);
    } else if (!isOverview && !ev.ctrlKey && !ev.metaKey && !ev.altKey && (/^[1-4]$/.test(ev.key) || /^[a-dA-D]$/.test(ev.key))) {
      const card = cards[currentIdx];
      if (card && card.dataset.cardKind === 'quick_check') {
        const qcBox = card.querySelector('.quick-check-box');
        if (qcBox && (qcBox.dataset.qcMode === 'single' || qcBox.dataset.qcMode === 'boolean' || !qcBox.dataset.qcMode)) {
          const optIdx = /^[1-4]$/.test(ev.key) ? parseInt(ev.key, 10) - 1 : ev.key.toUpperCase().charCodeAt(0) - 65;
          const opts = [...qcBox.querySelectorAll('.qc-option')];
          if (optIdx >= 0 && optIdx < opts.length) {
            ev.preventDefault();
            applyQuickCheck(qcBox, optIdx, ev, false);
            return;
          }
        }
      }
    } else if ((ev.key === 'u' || ev.key === 'U') && !isOverview && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      const card = cards[currentIdx];
      if (card && card.dataset.cardKind !== 'intro' && card.dataset.cardKind !== 'review') {
        ev.preventDefault();
        playSfx('warn');
        openRescueDrawer(card.dataset.cardId, null, null);
      }
    } else if ((ev.key === 'o' || ev.key === 'O') && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      ev.preventDefault();
      playSfx('tap');
      setOverviewMode(!isOverview);
    } else if ((ev.key === 's' || ev.key === 'S') && !isOverview && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      const card = cards[currentIdx];
      if (card) {
        ev.preventDefault();
        toggleCardStar(card.dataset.cardId, ev);
      }
    } else if ((ev.key === 'w' || ev.key === 'W') && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      ev.preventDefault();
      setWeakFilterMode(!isWeakOnly, ev);
    } else if ((ev.key === 'f' || ev.key === 'F') && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
      ev.preventDefault();
      playSfx('tap');
      toggleFullscreen();
    }
  });

  let resizeSettleTimer = null;
  function scheduleResizeCenter() {
    syncWeakBarOffset();
    if (isOverview) return;
    centerCard(currentIdx, false);
    if (resizeSettleTimer) clearTimeout(resizeSettleTimer);
    resizeSettleTimer = setTimeout(() => {
      resizeSettleTimer = null;
      syncWeakBarOffset();
      if (!isOverview) centerCard(currentIdx, false);
    }, 90);
  }
  window.addEventListener('resize', scheduleResizeCenter);
  if (typeof ResizeObserver === 'function' && viewport) {
    let resizeRafId = null;
    const viewportObserver = new ResizeObserver(() => {
      syncWeakBarOffset();
      if (isOverview || resizeRafId !== null) return;
      resizeRafId = requestAnimationFrame(() => {
        resizeRafId = null;
        scheduleResizeCenter();
      });
    });
    viewportObserver.observe(viewport);
    if (weakReviewBar) viewportObserver.observe(weakReviewBar);
  }
  window.addEventListener('orientationchange', () => {
    setTimeout(() => {
      syncWeakBarOffset();
      if (!isOverview) centerCard(currentIdx, false);
    }, 120);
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
      stepCard(-1, true, ev);
    });
  }
  if (zenNextBtn) {
    zenNextBtn.addEventListener('click', ev => {
      stepCard(1, true, ev);
    });
  }
  if (focusPrevBtn) {
    focusPrevBtn.addEventListener('click', ev => {
      stepCard(-1, true, ev);
    });
  }
  if (focusNextBtn) {
    focusNextBtn.addEventListener('click', ev => {
      stepCard(1, true, ev);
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

  // Cross-tab state sync (#35)
  if (typeof window.onSwipeStorageSync === 'function') {
    window.onSwipeStorageSync(() => {
      const fresh = loadState(FALLBACK_STATE);
      ['visited', 'stuck', 'quizAnswers', 'evals', 'drafts', 'modes', 'beats', 'steps', 'clozes', 'notes', 'timeSpent', 'starred', 'weakOnly'].forEach(k => {
        state[k] = fresh[k];
      });
      applyHydratedStateToUi(false);
    });
  }

  // Initial render
  const initialStarred = getStarredIndices();
  if (isWeakOnly && initialStarred.length > 0 && !initialStarred.includes(currentIdx)) {
    currentIdx = initialStarred[0];
    state.currentIdx = currentIdx;
  } else if (isWeakOnly && initialStarred.length === 0) {
    isWeakOnly = false;
    state.weakOnly = false;
  }
  if (cards[currentIdx]) state.visited[cards[currentIdx].dataset.cardId] = true;
  saveState(state);
  setOverviewMode(isOverview);
  refreshIndicators();
  requestAnimationFrame(() => centerCard(currentIdx, false));
})();
