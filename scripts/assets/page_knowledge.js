(() => {
  const FALLBACK_STATE = { status: {} };
  let state = loadState(FALLBACK_STATE);
  const cards = [...document.querySelectorAll('.kp-card')];
  const searchInput = document.getElementById('kp-search');
  const statusFilter = document.getElementById('kp-status-filter');
  const matchCountEl = document.getElementById('kp-match-count');
  const emptyEl = document.getElementById('kp-empty');
  const resetBtn = document.getElementById('kp-reset-filters');
  const copyBtn = document.getElementById('kp-copy-btn');
  const leaveTimers = new Map();
  let activeMod = 'ALL';
  let activePrio = 'ALL';

  function getStatus(card) {
    return state.status[card.dataset.id] || card.dataset.defaultStatus || '掌握待测';
  }

  function refreshProgress() {
    const mastered = cards.filter(c => getStatus(c) === '已掌握').length;
    const pct = cards.length ? Math.round((mastered / cards.length) * 100) : 0;
    const progText = document.getElementById('kp-progress-text');
    const progFill = document.getElementById('kp-progress-fill');
    if (progText) progText.textContent = `${mastered} / ${cards.length} (${pct}%)`;
    if (progFill) progFill.style.width = `${pct}%`;
  }

  function applyCardStates() {
    cards.forEach(card => {
      const cur = getStatus(card);
      card.dataset.currentStatus = cur;
      card.querySelectorAll('.state-btn').forEach(btn => {
        const on = btn.dataset.status === cur;
        btn.classList.toggle('active', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    });
    refreshProgress();
  }

  function syncFilterButtons() {
    document.querySelectorAll('[data-mod]').forEach(b => {
      const on = b.dataset.mod === activeMod;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    document.querySelectorAll('.map-node').forEach(n => {
      const on = n.dataset.filterModule === activeMod;
      n.classList.toggle('active', on);
      n.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    document.querySelectorAll('[data-prio]').forEach(b => {
      const on = b.dataset.prio === activePrio;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function cardMatchesFilters(card) {
    const q = (searchInput && searchInput.value ? searchInput.value : '').trim().toLowerCase();
    const st = statusFilter ? statusFilter.value : 'ALL';
    const okMod = activeMod === 'ALL' || card.dataset.module === activeMod;
    const okPrio = activePrio === 'ALL' || card.dataset.priority === activePrio;
    const okSt = st === 'ALL' || getStatus(card) === st;
    const hay = card.dataset.search || card.textContent.toLowerCase();
    const okQ = !q || hay.includes(q);
    return okMod && okPrio && okSt && okQ;
  }

  function filterCards() {
    let shown = 0;
    cards.forEach(card => {
      const id = card.dataset.id;
      if (leaveTimers.has(id)) {
        clearTimeout(leaveTimers.get(id));
        leaveTimers.delete(id);
      }
      card.classList.remove('is-leaving-filter');
      const match = cardMatchesFilters(card);
      card.hidden = !match;
      if (match) shown += 1;
    });
    if (matchCountEl) matchCountEl.textContent = `显示 ${shown} / ${cards.length} 条`;
    if (emptyEl) emptyEl.hidden = shown > 0 || cards.length === 0;
  }

  function resetAllFilters() {
    activeMod = 'ALL';
    activePrio = 'ALL';
    if (searchInput) searchInput.value = '';
    if (statusFilter) statusFilter.value = 'ALL';
    syncFilterButtons();
    filterCards();
  }

  function jumpToCard(rawId) {
    if (!rawId) return;
    const targetId = rawId.startsWith('#') ? rawId.slice(1) : rawId;
    const target = document.getElementById(targetId);
    if (!target) return;
    if (target.hidden) {
      resetAllFilters();
    }
    const reduced = typeof window.swipePrefersReducedMotion === 'function' && window.swipePrefersReducedMotion();
    target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' });
    target.classList.remove('flash');
    void target.offsetWidth;
    target.classList.add('flash');
    setTimeout(() => target.classList.remove('flash'), 1200);
  }

  cards.forEach(card => {
    const cid = card.dataset.id;
    card.querySelectorAll('.state-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const prev = getStatus(card);
        const next = btn.dataset.status;
        if (prev === next) return;
        const hadCustom = Object.prototype.hasOwnProperty.call(state.status, cid);
        const prevStored = state.status[cid];
        if (leaveTimers.has(cid)) {
          clearTimeout(leaveTimers.get(cid));
          leaveTimers.delete(cid);
          card.classList.remove('is-leaving-filter');
        }
        state.status[cid] = next;
        saveState(state);
        applyCardStates();

        const willHide = !cardMatchesFilters(card);
        if (willHide) {
          card.classList.add('is-leaving-filter');
          const tid = setTimeout(() => {
            leaveTimers.delete(cid);
            card.classList.remove('is-leaving-filter');
            filterCards();
          }, 1200);
          leaveTimers.set(cid, tid);
          if (typeof window.showSwipeToast === 'function') {
            window.showSwipeToast(`已将 ${cid} 更新为「${next}」`, {
              undoLabel: '撤销',
              durationMs: 3600,
              onUndo: () => {
                if (leaveTimers.has(cid)) {
                  clearTimeout(leaveTimers.get(cid));
                  leaveTimers.delete(cid);
                }
                if (hadCustom) state.status[cid] = prevStored;
                else delete state.status[cid];
                saveState(state);
                card.classList.remove('is-leaving-filter');
                applyCardStates();
                filterCards();
              },
            });
          }
        } else {
          filterCards();
        }
      });
    });
  });

  document.querySelectorAll('[data-mod]').forEach(btn => {
    btn.addEventListener('click', () => {
      activeMod = btn.dataset.mod;
      syncFilterButtons();
      filterCards();
    });
  });

  document.querySelectorAll('.map-node').forEach(node => {
    function toggleNode() {
      const target = node.dataset.filterModule;
      activeMod = activeMod === target ? 'ALL' : target;
      syncFilterButtons();
      filterCards();
    }
    node.addEventListener('click', ev => {
      if (ev.target && ev.target.closest && ev.target.closest('[data-jump]')) return;
      toggleNode();
    });
    node.addEventListener('keydown', ev => {
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      if (ev.target && ev.target.closest && ev.target.closest('[data-jump]')) return;
      ev.preventDefault();
      toggleNode();
    });
  });

  document.querySelectorAll('[data-prio]').forEach(btn => {
    btn.addEventListener('click', () => {
      activePrio = btn.dataset.prio;
      syncFilterButtons();
      filterCards();
    });
  });

  if (searchInput) searchInput.addEventListener('input', filterCards);
  if (statusFilter) statusFilter.addEventListener('change', filterCards);
  if (resetBtn) resetBtn.addEventListener('click', resetAllFilters);

  document.querySelectorAll('[data-jump]').forEach(el => {
    el.addEventListener('click', ev => {
      ev.preventDefault();
      ev.stopPropagation();
      const targetId = el.dataset.jump;
      if (targetId && typeof history !== 'undefined' && typeof history.replaceState === 'function') {
        try { history.replaceState(null, '', `#${targetId}`); } catch (_e) {}
      }
      jumpToCard(targetId);
    });
  });

  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const lines = [`【${document.title}】掌握进度更新：`];
      cards.forEach(c => {
        const h3 = c.querySelector('h3');
        const title = h3 ? h3.textContent.trim() : '';
        lines.push(`- ${c.dataset.id} ${title}：${getStatus(c)}`);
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
      copyText(lines.join('\n'), copyBtn, '知识清单进度.md');
    });
  }

  if (typeof window.onSwipeStorageSync === 'function') {
    window.onSwipeStorageSync(() => {
      state = loadState(FALLBACK_STATE);
      applyCardStates();
      filterCards();
    });
  }

  function handleHashJump() {
    if (typeof location === 'undefined' || !location.hash) return;
    let decoded = location.hash;
    try { decoded = decodeURIComponent(location.hash); } catch (_e) {}
    if (/^#kp-.+/.test(decoded)) {
      jumpToCard(decoded);
    }
  }
  window.addEventListener('hashchange', handleHashJump);

  syncFilterButtons();
  applyCardStates();
  filterCards();
  handleHashJump();
})();
