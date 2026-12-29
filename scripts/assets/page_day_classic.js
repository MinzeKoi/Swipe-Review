(() => {
  const FALLBACK_STATE = { evals: {}, drafts: {}, modes: {}, quizAnswers: {} };
  let state = loadState(FALLBACK_STATE);
  const exCards = [...document.querySelectorAll('.exercise-card')];
  const qcCards = [...document.querySelectorAll('.classic-qc')];

  function refreshProgress() {
    const done = exCards.filter(c => Boolean(state.evals[c.dataset.exId])).length;
    const c = countEvalStates(exCards, state.evals);
    const total = exCards.length;
    const pct = total ? Math.round((done / total) * 100) : 0;
    const progText = document.getElementById('day-progress-text');
    const progFill = document.getElementById('day-progress-fill');
    if (progText) {
      progText.textContent =
        `已自评 ${done} / ${total} 题（独立做对 ${c.ok}｜看提示做对 ${c.hint}｜提示后无思路 ${c.stuck}｜做错 ${c.wrong}｜另解待核对 ${c.alt}）`;
    }
    if (progFill) progFill.style.width = `${pct}%`;
  }

  initSwipeExerciseCards(exCards, state, {
    onEvalChange: () => refreshProgress(),
  });

  function renderClassicQuickCheck(qc) {
    const qid = qc.dataset.qcId;
    const mode = qc.dataset.qcMode || 'single';
    const feedback = qc.querySelector('.classic-qc-feedback');
    const verdict = qc.querySelector('.classic-qc-verdict');
    const saved = state.quizAnswers[qid];

    if (mode === 'fill') {
      const input = qc.querySelector('.classic-qc-input');
      let accepted = [];
      try { accepted = JSON.parse(qc.dataset.qcAnswer || '[]'); } catch (_e) {}
      if (input && typeof saved === 'string' && document.activeElement !== input) {
        input.value = saved;
      }
      if (typeof saved === 'string' && saved.trim()) {
        const norm = s => s.trim().replace(/\s+/g, '').toLowerCase();
        const isOk = accepted.length > 0 && accepted.some(a => norm(a) === norm(saved));
        if (verdict) {
          verdict.textContent = isOk
            ? '✓ 回答正确！'
            : (accepted.length ? `✗ 参考答案：${accepted.join(' / ')}` : '已记录你的答案，请核对下方解析：');
          verdict.className = `classic-qc-verdict ${isOk ? 'is-ok' : 'is-warn'}`;
        }
        if (feedback) feedback.hidden = false;
      } else if (feedback) {
        feedback.hidden = true;
      }
      return;
    }

    const opts = [...qc.querySelectorAll('.classic-qc-opt')];
    if (mode === 'multi') {
      let expected = [];
      try { expected = JSON.parse(qc.dataset.qcAnswer || '[]'); } catch (_e) {}
      const submitted = saved && typeof saved === 'object' && Array.isArray(saved.selected) ? saved.selected : null;
      const pending = Array.isArray(qc._pendingSelected) ? qc._pendingSelected : (submitted || []);
      opts.forEach(btn => {
        const idx = Number(btn.dataset.optIdx);
        const sel = pending.includes(idx);
        btn.classList.toggle('is-selected', sel);
        btn.setAttribute('aria-pressed', sel ? 'true' : 'false');
        btn.classList.remove('is-correct', 'is-wrong');
        if (submitted) {
          if (expected.includes(idx)) btn.classList.add('is-correct');
          else if (submitted.includes(idx)) btn.classList.add('is-wrong');
        }
      });
      if (submitted) {
        const sortedSub = [...submitted].sort((a, b) => a - b);
        const sortedExp = [...expected].sort((a, b) => a - b);
        const isOk = sortedSub.length === sortedExp.length && sortedSub.every((v, i) => v === sortedExp[i]);
        if (verdict) {
          verdict.textContent = isOk ? '✓ 全部选对！' : `✗ 正确选项：${sortedExp.map(i => String.fromCharCode(65 + i)).join('、')}`;
          verdict.className = `classic-qc-verdict ${isOk ? 'is-ok' : 'is-warn'}`;
        }
        if (feedback) feedback.hidden = false;
      } else if (feedback) {
        feedback.hidden = true;
      }
      return;
    }

    const ansIdx = parseInt(qc.dataset.qcAnswer, 10);
    const chosen = typeof saved === 'number' ? saved : null;
    opts.forEach(btn => {
      const idx = Number(btn.dataset.optIdx);
      const isChosen = chosen === idx;
      btn.classList.toggle('is-selected', isChosen);
      btn.setAttribute('aria-pressed', isChosen ? 'true' : 'false');
      btn.classList.remove('is-correct', 'is-wrong');
      if (chosen !== null) {
        if (idx === ansIdx) btn.classList.add('is-correct');
        else if (isChosen) btn.classList.add('is-wrong');
      }
    });
    if (chosen !== null) {
      const isOk = chosen === ansIdx;
      if (verdict) {
        verdict.textContent = isOk
          ? '✓ 答对了！'
          : (ansIdx >= 0 ? `✗ 正确答案是 ${String.fromCharCode(65 + ansIdx)}` : '已作答，请查看解析：');
        verdict.className = `classic-qc-verdict ${isOk ? 'is-ok' : 'is-warn'}`;
      }
      if (feedback) feedback.hidden = false;
    } else if (feedback) {
      feedback.hidden = true;
    }
  }

  qcCards.forEach(qc => {
    const qid = qc.dataset.qcId;
    const mode = qc.dataset.qcMode || 'single';
    if (mode === 'fill') {
      const input = qc.querySelector('.classic-qc-input');
      const submitBtn = qc.querySelector('.classic-qc-submit');
      const submitFill = () => {
        if (!input) return;
        state.quizAnswers[qid] = input.value.trim();
        saveState(state);
        renderClassicQuickCheck(qc);
      };
      if (submitBtn) submitBtn.addEventListener('click', submitFill);
      if (input) {
        input.addEventListener('keydown', ev => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            submitFill();
          }
        });
      }
    } else if (mode === 'multi') {
      qc._pendingSelected = (state.quizAnswers[qid] && Array.isArray(state.quizAnswers[qid].selected))
        ? [...state.quizAnswers[qid].selected]
        : [];
      qc.querySelectorAll('.classic-qc-opt').forEach(btn => {
        btn.addEventListener('click', () => {
          const idx = Number(btn.dataset.optIdx);
          const pos = qc._pendingSelected.indexOf(idx);
          if (pos >= 0) qc._pendingSelected.splice(pos, 1);
          else qc._pendingSelected.push(idx);
          delete state.quizAnswers[qid];
          renderClassicQuickCheck(qc);
        });
      });
      const submitBtn = qc.querySelector('.classic-qc-submit');
      if (submitBtn) {
        submitBtn.addEventListener('click', () => {
          state.quizAnswers[qid] = { selected: [...qc._pendingSelected] };
          saveState(state);
          renderClassicQuickCheck(qc);
        });
      }
    } else {
      qc.querySelectorAll('.classic-qc-opt').forEach(btn => {
        btn.addEventListener('click', () => {
          state.quizAnswers[qid] = Number(btn.dataset.optIdx);
          saveState(state);
          renderClassicQuickCheck(qc);
        });
      });
    }
    renderClassicQuickCheck(qc);
  });

  document.querySelectorAll('.example-box').forEach(box => {
    const rows = [...box.querySelectorAll('.step-row')];
    if (!rows.length) return;
    const hint = box.querySelector('.steps-hint');
    const nextBtn = box.querySelector('.step-next-btn');
    const allBtn = box.querySelector('.step-all-btn');
    let shown = 0;
    function renderSteps() {
      rows.forEach((r, idx) => { r.hidden = idx >= shown; });
      if (hint) hint.hidden = shown > 0;
      if (nextBtn) {
        if (shown === 0) nextBtn.textContent = `显示第 1 步 (0/${rows.length})`;
        else if (shown < rows.length) nextBtn.textContent = `显示第 ${shown + 1} 步 (${shown}/${rows.length})`;
        else nextBtn.textContent = `从第 1 步重看 (${rows.length}/${rows.length})`;
      }
      if (allBtn) {
        allBtn.textContent = shown === rows.length ? '收起全部' : '展开全部';
      }
    }
    renderSteps();
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        shown = shown < rows.length ? shown + 1 : 1;
        renderSteps();
      });
    }
    if (allBtn) {
      allBtn.addEventListener('click', () => {
        shown = shown === rows.length ? 0 : rows.length;
        renderSteps();
      });
    }
  });

  const copyBtn = document.getElementById('day-copy-btn');
  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const preferredMath = getPreferredMathMode();
      const lines = buildExerciseFeedbackLines(exCards, state, preferredMath);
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
      copyText(lines.join('\n'), copyBtn, '每日课程练习反馈.md');
    });
  }

  if (typeof window.onSwipeStorageSync === 'function') {
    window.onSwipeStorageSync(() => {
      const fresh = loadState(FALLBACK_STATE);
      state.evals = fresh.evals;
      state.drafts = fresh.drafts;
      state.modes = fresh.modes;
      state.quizAnswers = fresh.quizAnswers;
      exCards.forEach(c => { if (typeof c._syncFromState === 'function') c._syncFromState(); });
      qcCards.forEach(renderClassicQuickCheck);
      refreshProgress();
    });
  }

  refreshProgress();
})();
