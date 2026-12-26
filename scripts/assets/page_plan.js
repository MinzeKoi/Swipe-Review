(() => {
  const FALLBACK_STATE = { done: {} };
  let state = loadState(FALLBACK_STATE);
  const checks = [...document.querySelectorAll('.plan-check')];
  const dayCards = [...document.querySelectorAll('.day-plan-card')];
  const searchInput = document.getElementById('plan-search');
  const onlyOpenEl = document.getElementById('plan-only-open');
  const matchCountEl = document.getElementById('plan-match-count');
  const emptyEl = document.getElementById('plan-empty');
  const resetBtn = document.getElementById('plan-reset-filters');
  const copyBtn = document.getElementById('plan-copy-btn');
  let activePhase = 'ALL';

  function syncPhaseButtons() {
    document.querySelectorAll('[data-phase]').forEach(b => {
      if (b.classList.contains('chip')) {
        const on = b.dataset.phase === activePhase;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      }
    });
    document.querySelectorAll('[data-phase-btn]').forEach(b => {
      const on = b.dataset.phaseBtn === activePhase;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function refresh() {
    let doneCount = 0;
    checks.forEach(c => {
      c.checked = Boolean(state.done[c.dataset.taskId]);
      if (c.checked) doneCount += 1;
    });
    const pct = checks.length ? Math.round((doneCount / checks.length) * 100) : 0;
    const progText = document.getElementById('plan-progress-text');
    const progFill = document.getElementById('plan-progress-fill');
    if (progText) progText.textContent = `${doneCount} / ${checks.length} (${pct}%)`;
    if (progFill) progFill.style.width = `${pct}%`;

    const onlyOpen = Boolean(onlyOpenEl && onlyOpenEl.checked);
    const q = (searchInput && searchInput.value ? searchInput.value : '').trim().toLowerCase();
    let shown = 0;
    dayCards.forEach(card => {
      const boxList = [...card.querySelectorAll('.plan-check')];
      const finished = boxList.length > 0 && boxList.every(b => b.checked);
      const partial = !finished && boxList.some(b => b.checked);
      const pill = document.getElementById(`status-${card.dataset.dayId}`);
      if (pill) {
        pill.textContent = finished ? '已完成' : (partial ? '进行中' : '未开始');
        pill.className = `day-status-pill ${finished ? 'done' : (partial ? 'doing' : '')}`;
      }
      const okPhase = activePhase === 'ALL' || card.dataset.phase === activePhase;
      const okOpen = !onlyOpen || !finished;
      const hay = card.dataset.search || card.textContent.toLowerCase();
      const okQ = !q || hay.includes(q);
      const visible = okPhase && okOpen && okQ;
      card.hidden = !visible;
      if (visible) shown += 1;
    });
    if (matchCountEl) matchCountEl.textContent = `显示 ${shown} / ${dayCards.length} 条`;
    if (emptyEl) emptyEl.hidden = shown > 0 || dayCards.length === 0;
  }

  function setPhase(pid) {
    activePhase = pid;
    syncPhaseButtons();
    refresh();
  }

  function resetFilters() {
    activePhase = 'ALL';
    if (searchInput) searchInput.value = '';
    if (onlyOpenEl) onlyOpenEl.checked = false;
    syncPhaseButtons();
    refresh();
  }

  checks.forEach(c => {
    c.addEventListener('change', () => {
      state.done[c.dataset.taskId] = c.checked;
      saveState(state);
      refresh();
    });
  });

  document.querySelectorAll('[data-phase]').forEach(btn => {
    if (btn.classList.contains('chip')) {
      btn.addEventListener('click', () => setPhase(btn.dataset.phase));
    }
  });
  document.querySelectorAll('[data-phase-btn]').forEach(btn => {
    btn.addEventListener('click', () => {
      const pid = btn.dataset.phaseBtn;
      setPhase(activePhase === pid ? 'ALL' : pid);
    });
  });
  if (onlyOpenEl) onlyOpenEl.addEventListener('change', refresh);
  if (searchInput) searchInput.addEventListener('input', refresh);
  if (resetBtn) resetBtn.addEventListener('click', resetFilters);

  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const lines = [`【${document.title}】计划进度：`];
      dayCards.forEach(card => {
        const did = card.dataset.dayId;
        const h3 = card.querySelector('h3');
        const title = h3 ? h3.textContent.trim() : '';
        const boxList = [...card.querySelectorAll('.plan-check')];
        const done = boxList.filter(b => b.checked).length;
        lines.push(`- ${did} ${title}：${done}/${boxList.length}`);
      });
      if (typeof window.buildSwipePreferenceDiff === 'function') {
        const diff = window.buildSwipePreferenceDiff({
          theme: document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light',
          palette: typeof window.getSwipePalette === 'function' ? window.getSwipePalette() : 'forest',
        }, { keys: ['theme', 'palette'] });
        if (diff && Array.isArray(diff.sectionLines) && diff.sectionLines.length) {
          lines.push('', ...diff.sectionLines);
        }
      }
      copyText(lines.join('\n'), copyBtn, '备考计划进度.md');
    });
  }

  if (typeof window.onSwipeStorageSync === 'function') {
    window.onSwipeStorageSync(() => {
      state = loadState(FALLBACK_STATE);
      refresh();
    });
  }

  syncPhaseButtons();
  refresh();
})();
