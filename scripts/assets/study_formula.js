    function normalizeAnswerMode(mode, fallback) {
      if (mode === 'image' || mode === 'latex' || mode === 'typst') return mode;
      return fallback === 'latex' ? 'latex' : 'typst';
    }
    function getMathInputPlaceholder(mode) {
      if (mode === 'latex') {
        return '在这里写下作答与步骤（自动本地保存；支持 $$...$$、$...$、\\[...\\]、\\(...\\) 或直接输入纯 LaTeX 数学表达式）…';
      }
      return '在这里写下作答与步骤（自动本地保存；输入 $$...$$ 或 $...$ 可直接写 Typst 公式并在下方实时预览）…';
    }
    function getExerciseFeedbackSyntaxNote(modesUsed) {
      const hasTypst = Array.isArray(modesUsed) && modesUsed.includes('typst');
      const hasLatex = Array.isArray(modesUsed) && modesUsed.includes('latex');
      if (hasTypst && hasLatex) return '（公式含 Typst 与 LaTeX，详见各题标注）';
      if (hasLatex) return '（公式采用 LaTeX 语法）';
      if (hasTypst) return '（公式采用 Typst 语法）';
      return '';
    }
    function renderTypstSegment(code, displayMode) {
      const trimmed = code.trim();
      if (!trimmed) {
        return '<span class="typst-empty">（在 $$...$$ 内输入 Typst 公式，此处将实时渲染）</span>';
      }
      if (typeof window.typst2tex !== 'function') {
        return `<span class="typst-status-hint">（离线模式：Typst 预览库未加载，源码已保存）</span><code class="typst-fallback">${escapeHtml(trimmed)}</code>`;
      }
      if (typeof window.katex !== 'object' || typeof window.katex.renderToString !== 'function') {
        return `<span class="typst-status-hint">（数学公式库未加载，源码已保存）</span><code class="typst-fallback">${escapeHtml(trimmed)}</code>`;
      }
      try {
        const tex = window.typst2tex(trimmed);
        const rendered = window.katex.renderToString(tex, { displayMode, throwOnError: false });
        return displayMode ? `<div class="typst-block">${rendered}</div>` : `<span class="typst-inline">${rendered}</span>`;
      } catch (err) {
        const msg = (err && err.message) ? String(err.message).slice(0, 80) : '语法无法解析';
        return `<span class="typst-error-hint">Typst 语法提示：${escapeHtml(msg)}</span><code class="typst-fallback">${escapeHtml(trimmed)}</code>`;
      }
    }
    function renderLatexSegment(code, displayMode) {
      const trimmed = code.trim();
      if (!trimmed) {
        return '<span class="typst-empty">（在 $$...$$ / $...$ / \\[...\\] / \\(...\\) 内输入 LaTeX 公式，此处将实时渲染）</span>';
      }
      if (typeof window.katex === 'object' && typeof window.katex.renderToString === 'function') {
        try {
          const rendered = window.katex.renderToString(trimmed, { displayMode, throwOnError: false });
          return displayMode ? `<div class="typst-block">${rendered}</div>` : `<span class="typst-inline">${rendered}</span>`;
        } catch (_e) {
          return `<code class="typst-fallback">${escapeHtml(trimmed)}</code>`;
        }
      }
      return `<span class="typst-status-hint">（数学公式库未加载，源码已保存）</span><code class="typst-fallback">${escapeHtml(trimmed)}</code>`;
    }
    function looksLikePureLatexMath(text) {
      const trimmed = (text || '').trim();
      if (!trimmed) return false;
      if (trimmed.includes('\\begin{')) return true;
      const stripped = trimmed.replace(/\\(?:text|mathrm|operatorname)\s*\{[^{}]*\}/g, '');
      if (/[\u4e00-\u9fff]/.test(stripped)) return false;
      if (/\\[a-zA-Z]+/.test(trimmed)) return true;
      return /[_^]/.test(stripped) || (/[=<>]/.test(stripped) && /[A-Za-z0-9]/.test(stripped));
    }
    function hasOnlyCurrencyOrEscapedDollars(text) {
      const withoutEsc = String(text || '').replace(/\\\$/g, '');
      if (!withoutEsc.includes('$')) return true;
      if (withoutEsc.includes('$$')) return false;
      const withoutCurrency = withoutEsc.replace(/\$\d+(?:[.,]\d+)?(?=\s|[,，。.;；!！?？)）]|$)/g, '');
      return !withoutCurrency.includes('$');
    }
    function renderLatexLinesFallback(text) {
      const lines = text.split('\n');
      return lines.map(ln => {
        const trimmed = ln.trim();
        if (!trimmed) return '<br>';
        return looksLikePureLatexMath(trimmed)
          ? renderLatexSegment(trimmed, true)
          : `<div>${escapeHtml(ln)}</div>`;
      }).join('');
    }
    function renderFormulaPreview(ta, modeOverride) {
      const wrap = ta.closest('.scratch-wrap');
      if (!wrap) return;
      const preview = wrap.querySelector('.scratch-preview');
      const body = wrap.querySelector('.scratch-preview-body');
      const label = wrap.querySelector('.scratch-preview-label');
      if (!preview || !body) return;
      const card = ta.closest('.exercise-card');
      const rawMode = modeOverride || (card && card.dataset ? card.dataset.answerMode : '');
      const activeMode = rawMode === 'latex' ? 'latex' : (rawMode === 'typst' ? 'typst' : getPreferredMathMode());
      if (label) label.textContent = activeMode === 'latex' ? 'LaTeX 公式预览' : 'Typst 公式预览';

      const val = (ta.value || '').replace(/\r\n/g, '\n');
      if (activeMode === 'latex') {
        if (!val.trim()) {
          preview.hidden = true;
          body.innerHTML = '';
          return;
        }
        const hasExplicitDelim = val.includes('\\[') || val.includes('\\(') || !hasOnlyCurrencyOrEscapedDollars(val);
        if (hasExplicitDelim) {
          const tokenRe = /((?<!\\)\$\$[\s\S]*?(?<!\\)\$\$|\\\[[\s\S]*?\\\]|(?<!\\)\$(?!\$)(?:\\.|[^$\\\n])+?(?<!\\)\$(?!\d)|\\\([\s\S]*?\\\)|\\begin\{([a-zA-Z*]+)\}[\s\S]*?\\end\{\2\})/g;
          let lastIndex = 0;
          let hasFormula = false;
          const chunks = [];
          let m;
          while ((m = tokenRe.exec(val)) !== null) {
            if (m.index > lastIndex) {
              chunks.push(escapeHtml(val.slice(lastIndex, m.index)).replace(/\n/g, '<br>'));
            }
            const tok = m[0];
            hasFormula = true;
            if (tok.startsWith('$$') || tok.startsWith('\\[')) {
              chunks.push(renderLatexSegment(tok.slice(2, -2), true));
            } else if (tok.startsWith('\\(')) {
              chunks.push(renderLatexSegment(tok.slice(2, -2), false));
            } else if (tok.startsWith('\\begin{')) {
              chunks.push(renderLatexSegment(tok, true));
            } else {
              chunks.push(renderLatexSegment(tok.slice(1, -1), false));
            }
            lastIndex = tokenRe.lastIndex;
          }
          if (lastIndex < val.length) {
            chunks.push(escapeHtml(val.slice(lastIndex)).replace(/\n/g, '<br>'));
          }
          if (!hasFormula) {
            chunks.push('<div class="typst-empty">（请补全配对的 $$...$$、$...$、\\[...\\] 或 \\(...\\) 以渲染 LaTeX 公式）</div>');
          }
          preview.hidden = false;
          body.innerHTML = chunks.join('');
          return;
        }
        if (val.includes('\\begin{')) {
          const envRe = /\\begin\{([a-zA-Z*]+)\}[\s\S]*?\\end\{\1\}/g;
          let lastIndex = 0;
          let matchedEnv = false;
          const chunks = [];
          let em;
          while ((em = envRe.exec(val)) !== null) {
            if (em.index > lastIndex) {
              chunks.push(renderLatexLinesFallback(val.slice(lastIndex, em.index)));
            }
            matchedEnv = true;
            chunks.push(renderLatexSegment(em[0], true));
            lastIndex = envRe.lastIndex;
          }
          if (matchedEnv) {
            if (lastIndex < val.length) {
              chunks.push(renderLatexLinesFallback(val.slice(lastIndex)));
            }
            preview.hidden = false;
            body.innerHTML = chunks.join('');
            return;
          }
          const bIdx = val.indexOf('\\begin{');
          const before = val.slice(0, bIdx);
          const envDraft = val.slice(bIdx).trim();
          preview.hidden = false;
          body.innerHTML = (before ? renderLatexLinesFallback(before) : '') + renderLatexSegment(envDraft, true);
          return;
        }
        const lines = val.split('\n');
        const hasMathLine = lines.some(ln => looksLikePureLatexMath(ln));
        if (!hasMathLine) {
          preview.hidden = true;
          body.innerHTML = '';
          return;
        }
        preview.hidden = false;
        body.innerHTML = renderLatexLinesFallback(val);
        return;
      }

      if (!val.includes('$') || hasOnlyCurrencyOrEscapedDollars(val)) {
        preview.hidden = true;
        body.innerHTML = '';
        return;
      }
      const tokenRe = /((?<!\\)\$\$[\s\S]*?(?<!\\)\$\$|(?<!\\)\$(?!\$)(?:\\[\s\S]|[^$\\])+?(?<!\\)\$(?!\d))/g;
      let lastIndex = 0;
      let hasFormula = false;
      const chunks = [];
      let m;
      while ((m = tokenRe.exec(val)) !== null) {
        if (m.index > lastIndex) {
          chunks.push(escapeHtml(val.slice(lastIndex, m.index)).replace(/\n/g, '<br>'));
        }
        const tok = m[0];
        hasFormula = true;
        if (tok.startsWith('$$')) {
          chunks.push(renderTypstSegment(tok.slice(2, -2), true));
        } else {
          const inner = tok.slice(1, -1);
          const isBlockTypst = inner.includes('\n') || (/^\s/.test(inner) && /\s$/.test(inner) && inner.trim().length > 0);
          chunks.push(renderTypstSegment(inner, isBlockTypst));
        }
        lastIndex = tokenRe.lastIndex;
      }
      if (lastIndex < val.length) {
        chunks.push(escapeHtml(val.slice(lastIndex)).replace(/\n/g, '<br>'));
      }
      if (!hasFormula) {
        chunks.push('<div class="typst-empty">（请补全配对的 $$...$$ 或 $...$ 以渲染 Typst 公式）</div>');
      }
      preview.hidden = false;
      body.innerHTML = chunks.join('');
    }
    const QUICK_MATH_SYMBOLS = [
      { label: '分数', title: '分数', typst: 'frac(|, )', latex: '\\frac{|}{}' },
      { label: '极限', title: '极限', typst: 'lim_(x -> |) ', latex: '\\lim_{x \\to |} ' },
      { label: '积分', title: '定积分/不定积分', typst: 'integral_(|)^() ', latex: '\\int_{|}^{} ' },
      { label: '求和', title: '求和', typst: 'sum_(i=1)^(|) ', latex: '\\sum_{i=1}^{|} ' },
      { label: '根号', title: '平方根', typst: 'sqrt(|)', latex: '\\sqrt{|}' },
      { label: '上标', title: '幂/上标', typst: '^(|)', latex: '^{|}' },
      { label: '下标', title: '下标', typst: '_(|)', latex: '_{|}' },
      { label: '向量', title: '向量', typst: 'vec(|)', latex: '\\vec{|}' },
      { label: '≤', title: '小于等于', typst: '<= ', latex: '\\le ' },
      { label: '≥', title: '大于等于', typst: '>= ', latex: '\\ge ' },
      { label: '≠', title: '不等于', typst: '!= ', latex: '\\ne ' },
      { label: '→', title: '趋近/箭头', typst: '-> ', latex: '\\to ' },
      { label: '∞', title: '无穷大', typst: 'oo', latex: '\\infty' },
      { label: '±', title: '正负号', typst: 'plus.minus ', latex: '\\pm ' },
      { label: '$$', title: '独立公式块', typst: '$$|$$', latex: '$$|$$' },
      { label: '分段', title: '分段函数', typst: 'cases(|, )', latex: '\\begin{cases} | \\\\  \\end{cases}' },
    ];
    function insertMathSnippet(ta, template) {
      if (!ta) return;
      const start = typeof ta.selectionStart === 'number' ? ta.selectionStart : ta.value.length;
      const end = typeof ta.selectionEnd === 'number' ? ta.selectionEnd : start;
      const selected = ta.value.slice(start, end);
      const markerIdx = template.indexOf('|');
      let inserted;
      let cursorPos;
      if (markerIdx >= 0) {
        const before = template.slice(0, markerIdx);
        const after = template.slice(markerIdx + 1);
        inserted = before + selected + after;
        cursorPos = start + before.length + selected.length;
      } else {
        inserted = template;
        cursorPos = start + inserted.length;
      }
      ta.value = ta.value.slice(0, start) + inserted + ta.value.slice(end);
      ta.focus();
      if (typeof ta.setSelectionRange === 'function') {
        ta.setSelectionRange(cursorPos, cursorPos);
      }
    }
    function renderTypstPreview(ta) {
      renderFormulaPreview(ta);
    }
    function refreshAllTypstPreviews() {
      document.querySelectorAll('.scratch-input').forEach(ta => renderFormulaPreview(ta));
    }
  const EVAL_ALT_VALUE = '与答案解法不一样/不确定对错';
  const EVAL_ALT_FEEDBACK_LABEL = '与答案解法不一样 / 不确定对错（待核对）';
  function isEvalWrong(val) {
    return val === '提示后无思路' || val === '做错' || val === '卡壳/做错';
  }
  function isEvalAlt(val) {
    return val === EVAL_ALT_VALUE;
  }
  function formatEvalFeedbackLabel(val) {
    return val === EVAL_ALT_VALUE ? EVAL_ALT_FEEDBACK_LABEL : val;
  }
  function countEvalStates(cardsList, evalsMap) {
    const counts = { ok: 0, hint: 0, stuck: 0, wrong: 0, alt: 0, pending: 0 };
    cardsList.forEach(c => {
      const v = evalsMap[c.dataset.exId] || '';
      if (v === '独立做对') counts.ok += 1;
      else if (v === '看提示做对') counts.hint += 1;
      else if (v === '提示后无思路') counts.stuck += 1;
      else if (v === '做错') counts.wrong += 1;
      else if (v === EVAL_ALT_VALUE) counts.alt += 1;
      else counts.pending += 1;
    });
    return counts;
  }
  function initSwipeExerciseCards(cardsList, state, options) {
    const opts = options && typeof options === 'object' ? options : {};
    const onEvalChange = typeof opts.onEvalChange === 'function' ? opts.onEvalChange : null;
    const onMathModeSync = typeof opts.onMathModeSync === 'function' ? opts.onMathModeSync : null;
    const getSiblingCards = typeof opts.getSiblingCards === 'function' ? opts.getSiblingCards : () => cardsList;

    cardsList.forEach(card => {
      const id = card.dataset.exId;
      const evalBtns = [...card.querySelectorAll('.eval-btn')];
      function syncEvalButtons() {
        const cur = state.evals[id] || '';
        evalBtns.forEach(b => {
          const on = b.dataset.eval === cur;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
      }
      syncEvalButtons();
      evalBtns.forEach(btn => {
        btn.addEventListener('click', ev => {
          const next = state.evals[id] === btn.dataset.eval ? '' : btn.dataset.eval;
          if (next) state.evals[id] = next;
          else delete state.evals[id];
          saveState(state);
          syncEvalButtons();
          if (onEvalChange) onEvalChange(next, ev, card, id);
        });
      });

      const ta = card.querySelector('.scratch-input');
      const typstPane = card.querySelector('.typst-pane');
      const debouncedPreview = ta && typeof window.swipeDebounce === 'function'
        ? window.swipeDebounce(() => renderFormulaPreview(ta), 150)
        : () => { if (ta) renderFormulaPreview(ta); };

      if (typstPane && ta) {
        let tbWrap = typstPane.querySelector('.math-toolbar-wrap');
        if (!tbWrap) {
          tbWrap = document.createElement('div');
          tbWrap.className = 'math-toolbar-wrap';
          tbWrap.innerHTML =
            '<button type="button" class="math-toolbar-toggle" aria-expanded="false">∑ 常用符号 ▾</button>' +
            '<div class="math-symbol-bar" role="toolbar" aria-label="快捷数学符号" hidden></div>';
          typstPane.insertBefore(tbWrap, ta);
        }
        const tbToggle = tbWrap.querySelector('.math-toolbar-toggle');
        const symBar = tbWrap.querySelector('.math-symbol-bar');
        if (symBar && !symBar.dataset.hydrated) {
          symBar.dataset.hydrated = 'true';
          QUICK_MATH_SYMBOLS.forEach((sym, sIdx) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.className = 'math-sym-btn';
            b.dataset.symIdx = String(sIdx);
            b.textContent = sym.label;
            b.title = sym.title;
            b.addEventListener('click', () => {
              const mode = card.dataset.answerMode === 'latex' ? 'latex' : 'typst';
              const snippet = mode === 'latex' ? sym.latex : sym.typst;
              insertMathSnippet(ta, snippet);
              state.drafts[id] = ta.value;
              if (typeof scheduleSaveState === 'function') scheduleSaveState(state, 250);
              else saveState(state);
              renderFormulaPreview(ta);
            });
            symBar.appendChild(b);
          });
        }
        if (tbToggle && symBar && !tbToggle.dataset.wired) {
          tbToggle.dataset.wired = 'true';
          tbToggle.addEventListener('click', () => {
            const willOpen = symBar.hidden;
            symBar.hidden = !willOpen;
            tbToggle.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
            tbToggle.textContent = willOpen ? '∑ 常用符号 ▴' : '∑ 常用符号 ▾';
          });
        }
      }

      if (ta) {
        ta.value = state.drafts[id] || '';
        ta.addEventListener('input', () => {
          state.drafts[id] = ta.value;
          if (typeof scheduleSaveState === 'function') scheduleSaveState(state, 250);
          else saveState(state);
          debouncedPreview();
        });
        ta.addEventListener('blur', () => {
          if (debouncedPreview && typeof debouncedPreview.flush === 'function') debouncedPreview.flush();
          if (typeof flushPendingSaveState === 'function') flushPendingSaveState();
        });
      }

      const imgPlaceholder = card.querySelector('.image-answer-placeholder');
      const modeBtns = [...card.querySelectorAll('.mode-btn')];
      function applyAnswerMode(mode) {
        const m = normalizeAnswerMode(mode, getPreferredMathMode());
        card.dataset.answerMode = m;
        modeBtns.forEach(b => {
          const on = b.dataset.mode === m;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        if (typstPane) typstPane.hidden = m === 'image';
        if (imgPlaceholder) imgPlaceholder.hidden = m !== 'image';
        if (typstPane) {
          typstPane.querySelectorAll('.math-sym-btn').forEach(b => {
            const sym = QUICK_MATH_SYMBOLS[Number(b.dataset.symIdx)];
            if (!sym) return;
            const snippet = (m === 'latex' ? sym.latex : sym.typst).replace('|', '');
            b.title = `${sym.title}：${snippet}`;
          });
        }
        if (ta && m !== 'image') {
          ta.placeholder = getMathInputPlaceholder(m);
          renderFormulaPreview(ta, m);
        }
      }
      card._applyAnswerMode = applyAnswerMode;
      card._syncFromState = () => {
        syncEvalButtons();
        if (ta && document.activeElement !== ta) {
          ta.value = state.drafts[id] || '';
        }
        applyAnswerMode(state.modes[id] || getPreferredMathMode());
      };
      applyAnswerMode(state.modes[id] || getPreferredMathMode());
      modeBtns.forEach(btn => {
        btn.addEventListener('click', () => {
          const nextMode = normalizeAnswerMode(btn.dataset.mode, getPreferredMathMode());
          state.modes[id] = nextMode;
          saveState(state);
          applyAnswerMode(nextMode);
          if (nextMode === 'typst' || nextMode === 'latex') {
            setPreferredMathMode(nextMode);
            if (onMathModeSync) onMathModeSync(nextMode);
            getSiblingCards().forEach(other => {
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
  }
  function buildExerciseFeedbackLines(cardsList, state, preferredMath) {
    const draftedModes = [];
    cardsList.forEach(card => {
      const id = card.dataset.exId;
      const mode = normalizeAnswerMode(state.modes[id], preferredMath);
      if (mode !== 'image') {
        const draft = (state.drafts[id] || '').replace(/\r\n/g, '\n').trim();
        if (draft) draftedModes.push(mode);
      }
    });
    const usedModes = draftedModes;
    const hasMixedModes = usedModes.includes('typst') && usedModes.includes('latex');
    const syntaxNote = getExerciseFeedbackSyntaxNote(usedModes);
    const lines = [`【${document.title}】今日练习反馈${syntaxNote}：`];
    const evalCounts = countEvalStates(cardsList, state.evals);
    lines.push(`自评统计：独立做对 ${evalCounts.ok}｜看提示做对 ${evalCounts.hint}｜提示后无思路 ${evalCounts.stuck}｜做错 ${evalCounts.wrong}｜与答案解法不一样/不确定对错 ${evalCounts.alt}｜待完成 ${evalCounts.pending}`);
    cardsList.forEach(card => {
      const id = card.dataset.exId;
      const rawEv = state.evals[id] || '待完成';
      const ev = formatEvalFeedbackLabel(rawEv);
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
    if (evalCounts.alt > 0) {
      lines.push('（注：标注「与答案解法不一样 / 不确定对错（待核对）」的题目请重点核对另解推理是否严谨及结果是否等价，确认后再决定标记为掌握或记入错题本。）');
    }
    return lines;
  }
