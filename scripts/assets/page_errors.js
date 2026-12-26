(() => {
  const FALLBACK_STATE = { mastery: {}, redoLog: {}, customRedoDates: {}, evals: {}, drafts: {}, modes: {} };
  const REDO_OPTIONS = ['未复做', '独立做对', '订正后做对', '未做对'];
  let state = loadState(FALLBACK_STATE);
  const errCards = [...document.querySelectorAll('.err-card')];
  const exCards = [...document.querySelectorAll('.exercise-card')];
  const searchInput = document.getElementById('err-search');
  const typeFilter = document.getElementById('err-type-filter');
  const masteryFilter = document.getElementById('err-mastery-filter');
  const hideSimEl = document.getElementById('err-hide-sim');
  const matchCountEl = document.getElementById('err-match-count');
  const emptyEl = document.getElementById('err-empty');
  const resetBtn = document.getElementById('err-reset-filters');
  const copyBtn = document.getElementById('err-copy-btn');
  const leaveTimers = new Map();

  function getMastery(card) {
    const m = state.mastery[card.dataset.errId] || card.dataset.defaultMastery || '未掌握';
    return m === '需强化' ? '巩固中' : m;
  }

  function formatLocalToday() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, '0');
    const d = String(now.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }

  function wireRedoOptionButton(card, btn) {
    const id = card.dataset.errId;
    if (btn.dataset.wired) return;
    btn.dataset.wired = 'true';
    btn.addEventListener('click', () => {
      const key = `${id}::${btn.dataset.date}`;
      state.redoLog[key] = state.redoLog[key] === btn.dataset.res ? '' : btn.dataset.res;
      saveState(state);
      applyStates();
    });
  }

  function appendRedoDateRow(card, dateLabel) {
    const listEl = card.querySelector('.redo-rows-list');
    if (!listEl) return;
    const existing = [...listEl.querySelectorAll('.redo-date-row')].some(r => r.dataset.redoDate === dateLabel);
    if (existing) return;
    const row = document.createElement('div');
    row.className = 'redo-date-row';
    row.dataset.redoDate = dateLabel;
    row.dataset.customRow = 'true';
    const lbl = document.createElement('span');
    lbl.className = 'redo-date-label';
    lbl.textContent = dateLabel;
    const optsWrap = document.createElement('div');
    optsWrap.className = 'redo-opts';
    REDO_OPTIONS.forEach(res => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'redo-opt';
      b.dataset.date = dateLabel;
      b.dataset.res = res;
      b.setAttribute('aria-pressed', 'false');
      b.textContent = res;
      wireRedoOptionButton(card, b);
      optsWrap.appendChild(b);
    });
    row.appendChild(lbl);
    row.appendChild(optsWrap);
    listEl.appendChild(row);
  }

  function hydrateCustomRedoDates() {
    errCards.forEach(card => {
      const id = card.dataset.errId;
      const customList = Array.isArray(state.customRedoDates[id]) ? state.customRedoDates[id] : [];
      customList.forEach(d => {
        if (typeof d === 'string' && d.trim()) appendRedoDateRow(card, d.trim());
      });
    });
  }

  function refreshMasterySummary() {
    let mastered = 0;
    let review = 0;
    let unmastered = 0;
    errCards.forEach(card => {
      const m = getMastery(card);
      if (m === '已掌握') mastered += 1;
      else if (m === '巩固中') review += 1;
      else unmastered += 1;
    });
    const mEl = document.getElementById('err-sum-mastered');
    const rEl = document.getElementById('err-sum-review');
    const uEl = document.getElementById('err-sum-unmastered');
    const fill = document.getElementById('err-progress-fill');
    if (mEl) mEl.textContent = String(mastered);
    if (rEl) rEl.textContent = String(review);
    if (uEl) uEl.textContent = String(unmastered);
    if (fill) {
      const pct = errCards.length ? Math.round((mastered / errCards.length) * 100) : 0;
      fill.style.width = `${pct}%`;
    }
  }

  function applyStates() {
    errCards.forEach(card => {
      const id = card.dataset.errId;
      const m = getMastery(card);
      card.dataset.currentMastery = m;
      card.querySelectorAll('[data-mastery]').forEach(btn => {
        const on = btn.dataset.mastery === m;
        btn.classList.toggle('active', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      card.querySelectorAll('.redo-opt').forEach(btn => {
        const key = `${id}::${btn.dataset.date}`;
        const cur = state.redoLog[key] || '';
        const on = btn.dataset.res === cur;
        btn.classList.toggle('active', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    });
    refreshMasterySummary();
  }

  function cardMatchesFilters(card) {
    const q = (searchInput && searchInput.value ? searchInput.value : '').trim().toLowerCase();
    const tp = typeFilter ? typeFilter.value : 'ALL';
    const ms = masteryFilter ? masteryFilter.value : 'ALL';
    const hideSim = Boolean(hideSimEl && hideSimEl.checked);
    const hay = card.dataset.search || card.textContent.toLowerCase();
    const okQ = !q || hay.includes(q);
    const okTp = tp === 'ALL' || card.dataset.type === tp;
    const okMs = ms === 'ALL' || getMastery(card) === ms;
    const okSim = !hideSim || card.dataset.sim !== 'true';
    return okQ && okTp && okMs && okSim;
  }

  function filterErrors() {
    let shown = 0;
    errCards.forEach(card => {
      const id = card.dataset.errId;
      if (leaveTimers.has(id)) {
        clearTimeout(leaveTimers.get(id));
        leaveTimers.delete(id);
      }
      card.classList.remove('is-leaving-filter');
      const match = cardMatchesFilters(card);
      card.hidden = !match;
      if (match) shown += 1;
    });
    if (matchCountEl) matchCountEl.textContent = `显示 ${shown} / ${errCards.length} 条`;
    if (emptyEl) emptyEl.hidden = shown > 0 || errCards.length === 0;
  }

  function resetFilters() {
    if (searchInput) searchInput.value = '';
    if (typeFilter) typeFilter.value = 'ALL';
    if (masteryFilter) masteryFilter.value = 'ALL';
    if (hideSimEl) hideSimEl.checked = false;
    filterErrors();
  }

  errCards.forEach(card => {
    const id = card.dataset.errId;
    card.querySelectorAll('[data-mastery]').forEach(btn => {
      btn.addEventListener('click', () => {
        const prev = getMastery(card);
        const next = btn.dataset.mastery;
        if (prev === next) return;
        const hadCustom = Object.prototype.hasOwnProperty.call(state.mastery, id);
        const prevStored = state.mastery[id];
        if (leaveTimers.has(id)) {
          clearTimeout(leaveTimers.get(id));
          leaveTimers.delete(id);
          card.classList.remove('is-leaving-filter');
        }
        state.mastery[id] = next;
        saveState(state);
        applyStates();

        const willHide = !cardMatchesFilters(card);
        if (willHide) {
          card.classList.add('is-leaving-filter');
          const tid = setTimeout(() => {
            leaveTimers.delete(id);
            card.classList.remove('is-leaving-filter');
            filterErrors();
          }, 1200);
          leaveTimers.set(id, tid);
          if (typeof window.showSwipeToast === 'function') {
            window.showSwipeToast(`已将 ${id} 掌握状态更新为「${next}」`, {
              undoLabel: '撤销',
              durationMs: 3600,
              onUndo: () => {
                if (leaveTimers.has(id)) {
                  clearTimeout(leaveTimers.get(id));
                  leaveTimers.delete(id);
                }
                if (hadCustom) state.mastery[id] = prevStored;
                else delete state.mastery[id];
                saveState(state);
                card.classList.remove('is-leaving-filter');
                applyStates();
                filterErrors();
              },
            });
          }
        } else {
          filterErrors();
        }
      });
    });

    card.querySelectorAll('.redo-opt').forEach(btn => wireRedoOptionButton(card, btn));

    const addTodayBtn = card.querySelector('[data-add-redo-today]');
    if (addTodayBtn) {
      addTodayBtn.addEventListener('click', () => {
        const today = formatLocalToday();
        const existingDates = new Set(
          [...card.querySelectorAll('.redo-date-row')].map(r => r.dataset.redoDate || '')
        );
        let candidate = today;
        let seq = 2;
        while (existingDates.has(candidate)) {
          candidate = `${today} #${seq}`;
          seq += 1;
        }
        if (!Array.isArray(state.customRedoDates[id])) state.customRedoDates[id] = [];
        state.customRedoDates[id].push(candidate);
        saveState(state);
        appendRedoDateRow(card, candidate);
        applyStates();
      });
    }
  });

  initSwipeExerciseCards(exCards, state, {
    getSiblingCards: () => [...document.querySelectorAll('.exercise-card')],
  });

  if (searchInput) searchInput.addEventListener('input', filterErrors);
  if (typeFilter) typeFilter.addEventListener('change', filterErrors);
  if (masteryFilter) masteryFilter.addEventListener('change', filterErrors);
  if (hideSimEl) hideSimEl.addEventListener('change', filterErrors);
  if (resetBtn) resetBtn.addEventListener('click', resetFilters);

  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const preferredMath = getPreferredMathMode();
      const draftedModes = [];
      errCards.forEach(card => {
        const redoCard = card.querySelector('.exercise-card');
        if (!redoCard) return;
        const rId = redoCard.dataset.exId;
        const rMode = normalizeAnswerMode(state.modes[rId], preferredMath);
        if (rMode !== 'image') {
          const rDraft = (state.drafts[rId] || '').replace(/\r\n/g, '\n').trim();
          if (rDraft) draftedModes.push(rMode);
        }
      });
      const usedModes = draftedModes;
      const hasMixedModes = usedModes.includes('typst') && usedModes.includes('latex');
      const rawNote = getExerciseFeedbackSyntaxNote(usedModes);
      const syntaxNote = rawNote ? rawNote.replace('（公式', '（作答公式') : '';
      const lines = [`【${document.title}】复做记录${syntaxNote}：`];
      errCards.forEach(card => {
        const id = card.dataset.errId;
        const tag = card.dataset.sim === 'true' ? ' [模拟]' : '';
        const logs = [];
        card.querySelectorAll('.redo-date-row').forEach(row => {
          const lbl = row.querySelector('.redo-date-label');
          const d = lbl ? lbl.textContent : '';
          const val = state.redoLog[`${id}::${d}`] || '未复做';
          logs.push(`${d}:${val}`);
        });
        lines.push(`- ${id}${tag}：${getMastery(card)}` + (logs.length ? `（${logs.join('，')}）` : ''));
        const redoCard = card.querySelector('.exercise-card');
        if (redoCard) {
          const rId = redoCard.dataset.exId;
          const rEval = state.evals[rId] || '';
          const rMode = normalizeAnswerMode(state.modes[rId], preferredMath);
          const rDraft = (state.drafts[rId] || '').replace(/\r\n/g, '\n').trim();
          const syntaxTag = hasMixedModes ? `（${rMode === 'latex' ? 'LaTeX' : 'Typst'}）` : '';
          if (rEval || rDraft || rMode === 'image') {
            const evLabel = rEval || '待自评';
            if (rMode === 'image') {
              lines.push(`  - 再做一题：${evLabel} | 作答：答案在图片上（详见另附图片）`);
            } else if (!rDraft) {
              lines.push(`  - 再做一题：${evLabel}`);
            } else if (rDraft.includes('\n')) {
              lines.push(`  - 再做一题：${evLabel}${syntaxTag}`);
              rDraft.split('\n').forEach(ln => lines.push(`    ${ln}`));
            } else {
              lines.push(`  - 再做一题：${evLabel} | 作答${syntaxTag}：${rDraft}`);
            }
          }
        }
      });
      if (typeof window.buildSwipePreferenceDiff === 'function') {
        const diff = window.buildSwipePreferenceDiff({
          theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
          palette: typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest',
          math_input_mode: preferredMath,
        }, { keys: ['theme', 'palette', 'math_input_mode'] });
        if (diff && Array.isArray(diff.sectionLines) && diff.sectionLines.length) {
          lines.push('', ...diff.sectionLines);
        }
      }
      copyText(lines.join('\n'), copyBtn, '错题复做记录.md');
    });
  }

  if (typeof window.onSwipeStorageSync === 'function') {
    window.onSwipeStorageSync(() => {
      const fresh = loadState(FALLBACK_STATE);
      state.mastery = fresh.mastery;
      state.redoLog = fresh.redoLog;
      state.customRedoDates = fresh.customRedoDates;
      state.evals = fresh.evals;
      state.drafts = fresh.drafts;
      state.modes = fresh.modes;
      hydrateCustomRedoDates();
      exCards.forEach(c => { if (typeof c._syncFromState === 'function') c._syncFromState(); });
      applyStates();
      filterErrors();
    });
  }

  hydrateCustomRedoDates();
  applyStates();
  filterErrors();
})();
