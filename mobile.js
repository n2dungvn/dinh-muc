(() => {
  'use strict';

  const state = {
    base: null,
    amendment: null,
    edition: '85',
    records: [],
    recordsById: new Map(),
    filtered: [],
    shown: 40,
    appendixFilter: '',
    changesOnly: false,
    selectedId: null,
    detailStack: [],
    detailsCache: new Map(),
    detailTables: new Map(),
    appendixTitles: new Map(),
    appendixMeta: new Map(),
    listScrollY: 0,
    swReg: null,
  };

  const el = {};
  const PAGE_STEP = 40;
  const RECENT_KEY = 'dm_tt85_recent_v1';
  const numFmt = new Intl.NumberFormat('vi-VN');

  document.addEventListener('DOMContentLoaded', () => {
    bindElements();
    bindEvents();
    setupServiceWorker();
    loadData();
  });

  function bindElements() {
    [
      'mMeta', 'ed85', 'ed38', 'mStrip', 'mStatus', 'mSourceUrl',
      'q', 'qClear', 'filterPills', 'pillChanges', 'pillReset',
      'quickBox', 'recentWrap', 'recentChips', 'quickChips',
      'resCount', 'resRange', 'resList', 'loadMoreWrap', 'loadMoreBtn',
      'viewSearch', 'viewChanges', 'viewApps', 'viewOffline',
      'mTransition', 'noteQ', 'noteClear', 'mChangeNotes', 'mAppCards',
      'offlineStatus', 'offlineControls', 'btnCacheAll', 'cacheBar', 'cacheFill', 'cacheHint',
      'detailSheet', 'detailBack', 'detailBarCode', 'detailBody', 'mLoading'
    ].forEach((id) => { el[id] = document.getElementById(id); });
  }

  function bindEvents() {
    // Instant search as you type (real phone keyboard)
    const fastSearch = debounce(() => runSearch(true), 55);
    el.q.addEventListener('input', fastSearch);
    el.q.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.isComposing) {
        e.preventDefault();
        el.q.blur();
        runSearch(true);
      }
    });
    el.qClear.addEventListener('click', () => {
      el.q.value = '';
      runSearch(true);
      el.q.focus();
    });

    // Auto-dismiss keyboard when user touches/scrolls results
    let touchStartY = 0;
    el.resList.addEventListener('touchstart', (e) => {
      touchStartY = e.touches?.[0]?.clientY || 0;
    }, { passive: true });
    el.resList.addEventListener('touchmove', (e) => {
      if (document.activeElement === el.q) {
        const dy = Math.abs((e.touches?.[0]?.clientY || 0) - touchStartY);
        if (dy > 10) el.q.blur();
      }
    }, { passive: true });

    // Tapping a result card -> open detail immediately
    el.resList.addEventListener('click', (e) => {
      const card = e.target.closest('.res-card[data-id]');
      if (!card) return;
      el.q.blur();
      openDetail(card.dataset.id);
    });

    el.loadMoreBtn.addEventListener('click', () => {
      state.shown += PAGE_STEP;
      renderResults();
    });

    // Edition toggle
    [el.ed85, el.ed38].forEach((btn) => {
      btn.addEventListener('click', () => {
        const next = btn.dataset.edition;
        if (next === state.edition) return;
        const currentCode = state.recordsById.get(state.selectedId)?.code;
        applyEdition(next);
        if (currentCode && !el.detailSheet.hidden) {
          const match = state.records.find((r) => r.code === currentCode);
          if (match) openDetail(match.id, { pushStack: false });
          else closeDetail();
        }
      });
    });

    // Filter pills
    el.pillChanges.addEventListener('click', () => {
      state.changesOnly = !state.changesOnly;
      syncFilterPills();
      runSearch(true);
    });

    el.filterPills.addEventListener('click', (e) => {
      const btn = e.target.closest('button[data-app]');
      if (!btn) return;
      state.appendixFilter = btn.dataset.app;
      syncFilterPills();
      runSearch(true);
    });

    el.pillReset.addEventListener('click', () => {
      state.appendixFilter = '';
      state.changesOnly = false;
      syncFilterPills();
      runSearch(true);
    });

    // Quick search & recent chips
    el.quickChips.addEventListener('click', (e) => {
      const chip = e.target.closest('.qchip[data-q]');
      if (!chip) return;
      el.q.value = chip.dataset.q;
      el.q.blur();
      runSearch(true);
    });
    el.recentChips.addEventListener('click', (e) => {
      const chip = e.target.closest('.qchip[data-code]');
      if (!chip) return;
      const rec = state.records.find((r) => r.code === chip.dataset.code);
      if (rec) openDetail(rec.id);
      else {
        el.q.value = chip.dataset.code;
        runSearch(true);
      }
    });

    // Detail sheet actions
    el.detailBack.addEventListener('click', () => {
      if (state.detailStack.length > 0) {
        const prevId = state.detailStack.pop();
        openDetail(prevId, { pushStack: false });
      } else {
        closeDetail();
      }
    });

    el.detailBody.addEventListener('click', (e) => {
      const rel = e.target.closest('[data-related-id]');
      if (rel) {
        openDetail(rel.dataset.relatedId, { pushStack: true });
        return;
      }
      const codeLink = e.target.closest('[data-open-code]');
      if (codeLink) {
        e.preventDefault();
        openByCode(codeLink.dataset.openCode, true);
      }
    });

    // TT85 notes search & code jumps
    el.noteQ.addEventListener('input', debounce(renderChanges, 80));
    el.noteClear.addEventListener('click', () => {
      el.noteQ.value = '';
      renderChanges();
      el.noteQ.focus();
    });
    el.mChangeNotes.addEventListener('click', (e) => {
      const codeLink = e.target.closest('[data-open-code]');
      if (!codeLink) return;
      e.preventDefault();
      openByCode(codeLink.dataset.openCode, false);
    });

    // Appendix cards jump
    el.mAppCards.addEventListener('click', (e) => {
      const card = e.target.closest('.app-card[data-app]');
      if (!card) return;
      state.appendixFilter = card.dataset.app;
      syncFilterPills();
      switchTab('search');
      runSearch(true);
      window.scrollTo(0, 0);
    });

    // Bottom navigation tabs
    document.querySelectorAll('.m-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        closeDetail(false);
        switchTab(tab.dataset.tab);
      });
    });

    // Hardware/browser back button closes detail sheet cleanly
    window.addEventListener('popstate', () => {
      if (!el.detailSheet.hidden) {
        if (state.detailStack.length > 0) {
          const prevId = state.detailStack.pop();
          openDetail(prevId, { pushStack: false, pushHistory: false });
        } else {
          closeDetail(false);
        }
      }
    });

    // Offline cache all button
    el.btnCacheAll.addEventListener('click', triggerOfflineCache);
  }

  async function readData(path) {
    if (typeof readEmbeddedData === 'function') return readEmbeddedData(path);
    const res = await fetch(path);
    if (!res.ok) throw new Error(`${path} · HTTP ${res.status}`);
    return res.json();
  }

  async function loadData() {
    try {
      const [base, changes] = await Promise.all(['data/index.json', 'data/tt85.json'].map(readData));
      state.base = base;
      state.amendment = changes;
      for (const app of base.meta.appendices) {
        state.appendixTitles.set(app.id, app.title);
        state.appendixMeta.set(app.id, app);
      }
      for (const page of Object.values(changes.pages)) {
        for (const table of page.tables) {
          state.detailTables.set(table.id, { ...table, pdfPage: page.pdfPage });
        }
      }
      const transition = changes.pages['TT85-p2'].text.split('Nơi nhận')[0].replace(/^2\s*/, '');
      el.mTransition.insertAdjacentHTML('beforeend', `<div class="source-pre">${escapeHtml(transition)}</div>`);

      applyEdition(hashParams().get('tt') === '38' ? '38' : '85');
      renderChanges();
      renderRecentChips();
      document.documentElement.classList.add('has-js');
      document.querySelector('.no-js-fallback')?.remove();

      const code = (hashParams().get('code') || '').trim();
      if (code) openByCode(code, false);
    } catch (err) {
      console.error(err);
      // Graceful fallback to embedded no-JS book if present
      if (document.querySelector('.no-js-fallback .book')) {
        document.documentElement.classList.remove('has-js');
      } else {
        el.resList.innerHTML = `<div class="res-empty">Không thể nạp dữ liệu (${escapeHtml(err.message)}).</div>`;
      }
    } finally {
      el.mLoading.classList.add('hidden');
    }
  }

  function mergeEdition(base, changes, updated) {
    if (!updated) return base.records;
    const replaced = new Set(changes.records.map((r) => r.code));
    const records = base.records
      .filter((r) => !replaced.has(r.code))
      .map((r) => {
        const noteIds = changes.guidance[r.code] || [];
        const chapter = r.chapterKey === 'PL6:3' ? changes.meta.chapterIII : r.chapter;
        const title = r.title.replace(/\uf03e/g, '>');
        return { ...r, chapter, title, noteIds, change: noteIds.length ? 'guidance' : null };
      });
    return records.concat(changes.records);
  }

  function applyEdition(edition) {
    state.edition = edition;
    const updated = edition === '85';
    el.ed85.classList.toggle('active', updated);
    el.ed38.classList.toggle('active', !updated);

    const combined = mergeEdition(state.base, state.amendment, updated);
    state.records = combined.map((r) => {
      const codeCompact = r.code.toUpperCase().replace(/\s+/g, '');
      const codePlain = codeCompact.replace(/[^A-Z0-9]/g, '');
      const codeShort = r.code.replace(/^Bảng\s+/i, '').toUpperCase().replace(/[^A-Z0-9]/g, '');
      return {
        ...r,
        _codeCompact: codeCompact,
        _codePlain: codePlain,
        _codeShort: codeShort,
        _titleSearch: normalizeText(r.title),
        _search: normalizeText([
          r.code,
          codePlain,
          r.title,
          r.chapter,
          appendixTitle(r.appendix),
          r.change ? 'TT85' : '',
        ].join(' ')),
      };
    });
    state.recordsById = new Map(state.records.map((r) => [r.id, r]));

    const uniqueCodes = new Set(combined.map((r) => r.code)).size;
    el.mMeta.textContent = `${fmtNum(uniqueCodes)} mã · ${updated ? 'TT38 + TT85' : 'TT38 gốc'}`;

    const preview = updated && Date.now() < Date.parse(state.amendment.meta.effective + 'T00:00:00+07:00');
    el.mStatus.textContent = updated
      ? `${preview ? 'Xem trước · ' : ''}TT85 hiệu lực 15/01/2027`
      : 'TT38 theo CV 9947 · Bản gốc';
    el.mStrip.classList.toggle('current', !preview);
    el.mSourceUrl.href = updated
      ? 'https://chinhphu.vn/?docid=220564&pageid=27160&typegroupid=6'
      : 'https://moc.gov.vn/pl/Pages/ChiTietVanBan.aspx?TypeVB=1&vID=742';

    el.pillChanges.hidden = !updated;
    if (!updated) state.changesOnly = false;
    syncFilterPills();
    renderAppendixCards();
    runSearch(true);
  }

  function syncFilterPills() {
    el.pillChanges.classList.toggle('active', state.changesOnly);
    el.pillChanges.setAttribute('aria-pressed', String(state.changesOnly));
    el.filterPills.querySelectorAll('button[data-app]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.app === state.appendixFilter);
    });
    el.pillReset.hidden = !state.appendixFilter && !state.changesOnly;
  }

  function runSearch(reset = false) {
    if (!state.records.length) return;
    if (reset) state.shown = PAGE_STEP;

    const raw = el.q.value.trim();
    const norm = normalizeText(raw);
    const tokens = norm ? norm.split(' ').filter(Boolean) : [];
    const codeCompactQ = raw.toUpperCase().replace(/\s+/g, '');
    const codePlainQ = raw.toUpperCase().replace(/[^A-Z0-9]/g, '');

    el.quickBox.hidden = Boolean(raw || state.appendixFilter || state.changesOnly);

    const matched = [];
    for (let i = 0; i < state.records.length; i += 1) {
      const r = state.records[i];
      if (state.changesOnly && !r.change) continue;
      if (state.appendixFilter && r.appendix !== state.appendixFilter) continue;

      if (!tokens.length && !codePlainQ) {
        matched.push({ r, s: r.kind === 'group' ? 2 : 1 });
        continue;
      }

      let score = 0;
      if (codeCompactQ && r._codeCompact === codeCompactQ) score = 2000;
      else if (codePlainQ && (r._codePlain === codePlainQ || r._codeShort === codePlainQ)) score = 1800;
      else if (codeCompactQ && r._codeCompact.startsWith(codeCompactQ)) score = 1200;
      else if (codePlainQ && (r._codePlain.startsWith(codePlainQ) || r._codeShort.startsWith(codePlainQ))) score = 1000;
      else if (codeCompactQ && r._codeCompact.includes(codeCompactQ)) score = 700;
      else if (codePlainQ.length >= 2 && r._codePlain.includes(codePlainQ)) score = 600;

      if (tokens.length) {
        const allInSearch = tokens.every((t) => r._search.includes(t));
        if (!score && !allInSearch) continue;
        if (tokens.every((t) => r._titleSearch.includes(t))) {
          score += 220;
          if (r._titleSearch.startsWith(norm)) score += 90;
        } else if (allInSearch) {
          score += 80;
        }
      } else if (!score) {
        continue;
      }

      if (r.kind === 'group') score += 8;
      if (r.tt85) score += 3;
      matched.push({ r, s: score });
    }

    matched.sort((a, b) => b.s - a.s || a.r.code.localeCompare(b.r.code, 'vi'));
    state.filtered = matched.map((m) => m.r);
    renderResults();
  }

  function renderResults() {
    const total = state.filtered.length;
    const limit = Math.min(total, state.shown);
    el.resCount.textContent = fmtNum(total);
    el.resRange.textContent = total ? `Đang hiện ${fmtNum(limit)}/${fmtNum(total)}` : '';

    if (!total) {
      el.resList.innerHTML = '<div class="res-empty">Không tìm thấy định mức phù hợp.<br>Thử gõ mã ngắn hơn (VD: <b>AC432</b>, <b>1114</b>) hoặc bỏ bộ lọc.</div>';
      el.loadMoreWrap.hidden = true;
      return;
    }

    const slice = state.filtered.slice(0, limit);
    el.resList.innerHTML = slice.map((r) => {
      const ttBadge = r.change
        ? `<span class="badge badge-tt85">TT85 · ${{ new: 'Mới', revised: 'Sửa', guidance: 'HD' }[r.change]}</span>`
        : '';
      const occBadge = r.sourceOccurrenceCount > 1
        ? `<span class="badge badge-occ">${r.sourceOccurrence}/${r.sourceOccurrenceCount}</span>`
        : '';
      const warnBadge = r.warnings?.length ? '<span class="badge badge-warn">!</span>' : '';
      const pageTag = r.tt85 ? `TT85 tr.${r.pdfPage}` : `tr.${r.pdfPage}`;
      return `<button type="button" class="res-card" data-id="${escapeAttr(r.id)}">
        <div class="res-top">
          <span class="res-code">${escapeHtml(r.code)}</span>
          ${ttBadge}${occBadge}${warnBadge}
          <span class="res-spacer"></span>
          <span class="res-app">${escapeHtml(r.appendix)}</span>
          <span class="res-page">${pageTag}</span>
        </div>
        <div class="res-title">${escapeHtml(r.title)}</div>
        <div class="res-sub">${escapeHtml(r.chapter || appendixTitle(r.appendix))}</div>
      </button>`;
    }).join('');

    const remaining = total - limit;
    el.loadMoreWrap.hidden = remaining <= 0;
    if (remaining > 0) {
      el.loadMoreBtn.textContent = `Xem thêm ${fmtNum(Math.min(PAGE_STEP, remaining))} kết quả (còn ${fmtNum(remaining)})`;
    }
  }

  async function loadAppendixDetails(appendix) {
    if (state.detailsCache.has(appendix)) return state.detailsCache.get(appendix);
    const payload = await readData(`data/details-${appendix}.json`);
    state.detailsCache.set(appendix, payload);
    return payload;
  }

  function openByCode(code, pushStack) {
    const clean = String(code).trim().toUpperCase();
    const rec = state.records.find((r) => r.code.toUpperCase() === clean)
      || state.records.find((r) => r._codePlain === clean.replace(/[^A-Z0-9]/g, ''));
    if (rec) openDetail(rec.id, { pushStack });
  }

  async function openDetail(id, { pushStack = false, pushHistory = true } = {}) {
    const record = state.recordsById.get(id);
    if (!record) return;

    const wasClosed = el.detailSheet.hidden;
    if (wasClosed) {
      state.listScrollY = window.scrollY;
      state.detailStack = [];
    } else if (pushStack && state.selectedId && state.selectedId !== id) {
      state.detailStack.push(state.selectedId);
    }

    state.selectedId = id;
    el.q.blur();
    el.detailBarCode.textContent = record.code;
    el.detailSheet.hidden = false;
    document.body.classList.add('detail-open');
    el.detailBody.innerHTML = '<div class="card-box" style="text-align:center;padding:30px">Đang tải bảng định mức…</div>';
    el.detailBody.scrollTop = 0;

    if (pushHistory && wasClosed) {
      try {
        window.history.pushState({ detail: id }, '', `#code=${encodeURIComponent(record.code)}${state.edition === '38' ? '&tt=38' : ''}`);
      } catch {}
    }

    saveRecent(record.code);

    try {
      const data = record.tt85 ? state.amendment : await loadAppendixDetails(record.appendix);
      if (state.selectedId !== id) return;

      const page = data.pages[record.pageId];
      if (!page) throw new Error(`Thiếu trang nguồn ${record.pageId}`);

      const pageTables = (page.tables || []).filter((t) =>
        state.edition === '38' || !state.amendment.meta.replacedTables.includes(t.id)
      );
      const matching = record.sourceTableId
        ? pageTables.filter((t) => t.id === record.sourceTableId)
        : pageTables.filter((t) => t.codes?.includes(record.code) || (record.noteIds?.length && t.contextCode === record.code));
      const tables = record.tt85
        ? (record.tableIds || []).map((tid) => state.detailTables.get(tid)).filter(Boolean)
        : (matching.length ? matching : pageTables);

      const related = state.records.filter((r) => r.id !== id && (
        r.pageId === record.pageId ||
        (record.kind === 'group' && r.parentCode === record.code) ||
        (record.code.startsWith('ML.032') && r.code.startsWith('ML.032'))
      )).slice(0, 48);

      const issues = collectIssues(record, tables);
      const source = record.tt85 ? `TT85 · Phụ lục ${record.noteIds[0].split('.')[0]}` : 'TT38 · CV 9947';
      const originalWithNote = Boolean(record.noteIds?.length && !record.tt85);
      const sourceText = record.pageId === 'PL4-p109'
        ? page.text.replace(/≤ 150\b/g, '≤ 15°').replace(/> 150 đến 900\b/g, '> 15° đến 90°')
        : page.text;

      const ttBadge = record.change
        ? `<span class="badge badge-tt85">TT85 · ${{ new: 'Mới', revised: 'Sửa đổi', guidance: 'Hướng dẫn' }[record.change]}</span>`
        : '';
      const occBadge = record.sourceOccurrenceCount > 1
        ? `<span class="badge badge-occ">Lần ${record.sourceOccurrence}/${record.sourceOccurrenceCount}</span>`
        : '';

      const notesHtml = renderDetailNotes(record);
      const tablesHtml = renderDetailTables(record, tables);
      const guidanceHtml = renderGuidancePages(relatedGuidancePages(record, data));
      const pdfLink = renderSourceLink(record);

      const variantMeta = record.baseCode
        ? `<dt>Mã hàng gốc</dt><dd>${escapeHtml(record.baseCode)}</dd><dt>Hậu tố cột</dt><dd>${escapeHtml(record.variantSuffix)}</dd>`
        : '';
      const parentMeta = record.kind === 'detail' && record.parentCode
        ? `<dt>Nhóm định mức</dt><dd>${escapeHtml(record.parentCode)}</dd>`
        : '';

      const metaCard = `<div class="d-card"><div class="d-section"><h3>Thông tin nguồn</h3><dl class="d-meta">
        <dt>Phụ lục</dt><dd>${record.appendix} — ${escapeHtml(appendixTitle(record.appendix))}</dd>
        <dt>Loại mã</dt><dd>${kindLabel(record)}</dd>
        <dt>Trang PDF</dt><dd>${record.pdfPage}</dd>
        <dt>Chương</dt><dd>${escapeHtml(record.chapter || '—')}</dd>
        ${parentMeta}${variantMeta}
      </dl>${pdfLink ? `<div style="margin-top:8px">${pdfLink}</div>` : ''}</div></div>`;

      const rawCard = `<details class="d-details" ${tables.length || notesHtml ? '' : 'open'}>
        <summary>Trang gốc ${source} · Trang ${record.pdfPage}${originalWithNote ? ' (bản gốc trước sửa đổi)' : ''}</summary>
        <div class="source-pre">${escapeHtml(sourceText)}</div>
      </details>`;

      const relatedCard = related.length
        ? `<div class="d-card"><div class="d-section"><h3>Mã liên quan (${related.length})</h3><div class="rel-wrap">${
            related.map((r) => `<button type="button" class="rel-btn ${r.warnings?.length ? 'warn' : ''}" data-related-id="${escapeAttr(r.id)}">${escapeHtml(r.code)}${r.sourceOccurrenceCount > 1 ? ` (${r.sourceOccurrence}/${r.sourceOccurrenceCount})` : ''}</button>`).join('')
          }</div></div></div>`
        : '';

      el.detailBody.innerHTML = `
        <div class="d-card">
          <div class="d-head">
            <div class="d-code">${escapeHtml(record.code)} ${ttBadge}${occBadge}</div>
            <div class="d-title">${escapeHtml(record.title)}</div>
            <div class="d-origin">${source} · Trang ${record.pdfPage}</div>
          </div>
          ${originalWithNote && notesHtml ? `<div class="d-section">${notesHtml}</div>` : ''}
          ${tablesHtml}
          ${!originalWithNote && notesHtml ? `<div class="d-section">${notesHtml}</div>` : ''}
        </div>
        ${issues.length ? renderIssues(issues) : ''}
        ${guidanceHtml}
        ${metaCard}
        ${rawCard}
        ${relatedCard}
      `;
      el.detailBody.scrollTop = 0;
    } catch (err) {
      if (state.selectedId !== id) return;
      el.detailBody.innerHTML = `<div class="card-box">Không tải được chi tiết: ${escapeHtml(err.message)}</div>`;
    }
  }

  function closeDetail(syncHistory = true) {
    if (el.detailSheet.hidden) return;
    el.detailSheet.hidden = true;
    document.body.classList.remove('detail-open');
    state.selectedId = null;
    state.detailStack = [];
    if (syncHistory) {
      try {
        window.history.replaceState(null, '', state.edition === '38' ? '#tt=38' : '#');
      } catch {}
    }
    window.scrollTo(0, state.listScrollY);
  }

  function selectedValuesHtml(record, table) {
    if (!table?.type || record.kind !== 'detail') return '';
    const { rows, unit } = table;
    const values = table.type === 'mix'
      ? rows[0].slice(1).map((name, i) => [name, rows[record.sourceRowIndex][i + 1]])
      : rows.slice(1).map((row) => [row[0], row[record.sourceColumnIndex], row[1]]);
    const body = values.map(([label, value, u]) => {
      if (!value && table.type === 'work') return `<tr><th colspan="2">${escapeHtml(label)}</th></tr>`;
      return `<tr><td>${escapeHtml(label)}${u ? ` (${escapeHtml(u)})` : ''}</td><td>${escapeHtml(value || '—')}</td></tr>`;
    }).join('');
    return `<div class="d-section"><h3>Định mức cho ${escapeHtml(unit)}</h3><table class="val-table"><tbody>${body}</tbody></table></div>`;
  }

  function renderDetailTables(record, tables) {
    if (!tables.length) return '';
    const compact = selectedValuesHtml(record, tables[0]);
    const full = tables.map((t, i) => renderStructuredTable(
      t,
      record.tt85 ? record.code : record.baseCode || record.code,
      i,
      record.sourceRowIndex,
      record.sourceTableId,
      record.sourceColumnIndex
    )).join('');

    if (compact) {
      return `${compact}<div class="d-section"><details class="d-details" style="margin:0"><summary>Xem bảng định mức đầy đủ</summary><div style="padding:10px">${full}</div></details></div>`;
    }
    return `<div class="d-section"><h3>Bảng định mức</h3><p class="swipe-hint">← Vuốt ngang trong bảng để xem đủ các cột →</p>${full}</div>`;
  }

  function renderStructuredTable(table, selectedCode, index, sourceRowIndex, sourceTableId, sourceColumnIndex) {
    const rows = table.rows || [];
    if (!rows.length) return '';
    const headerRows = Math.max(0, Number(table.headerRows) || 0);
    const selected = !sourceTableId || table.id === sourceTableId;
    const aligned = !table.type && table.variants?.length ? ' aligned-rows' : '';
    const label = table.unit
      ? ` · ${escapeHtml(table.unit)} · <a target="_blank" rel="noopener noreferrer" href="${escapeAttr(state.amendment.meta.officialUrl)}#page=${table.pdfPage}">TT85 tr.${table.pdfPage}</a>`
      : '';
    const content = rows.map((row, i) => {
      const focus = selected && (sourceRowIndex != null
        ? i === sourceRowIndex
        : sourceColumnIndex == null && row.some((c) => cellContainsCode(c, selectedCode)));
      const tag = i < headerRows ? 'th' : 'td';
      const cells = row.map((cell, j) => {
        const cls = selected && j === sourceColumnIndex ? ' class="focus-col"' : '';
        return `<${tag}${cls}>${formatCell(cell, selectedCode)}</${tag}>`;
      }).join('');
      return `<tr class="${focus ? 'focus-row' : ''}">${cells}</tr>`;
    }).join('');
    return `<div class="tbl-card"><div class="tbl-label">Bảng ${index + 1}${label}</div><div class="tbl-wrap"><table class="s-table${aligned}"><tbody>${content}</tbody></table></div></div>`;
  }

  function renderDetailNotes(record) {
    if (state.edition !== '85') return '';
    const ids = [...(record.noteIds || [])];
    if (record.appendix === 'PL6' && record.chapterKey !== 'PL6:4') ids.push('III.1');
    if (!ids.length) return '';
    return `<h3>Thông tư 85 · Hướng dẫn áp dụng</h3>` + ids.map((key, i) =>
      noteHtml(key, state.amendment.notes[key], i === 0 && !['III.1', 'IV.1', 'IV.2', 'IV.4', 'I.11', 'I.12'].includes(key), false)
    ).join('');
  }

  function noteHtml(key, note, open, withCodes) {
    if (!note) return '';
    const matches = [];
    if (withCodes) {
      for (const r of state.amendment.records) {
        if (r.noteIds?.[0] === key) matches.push(r);
      }
      if (!matches.length) {
        for (const [code, ids] of Object.entries(state.amendment.guidance)) {
          if (ids.includes(key)) matches.push({ code, kind: code.endsWith('00') ? 'group' : 'detail' });
        }
      }
    }
    const groups = matches.filter((r) => r.kind === 'group');
    const codes = (groups.length ? groups : matches).slice(0, 12);
    const links = codes.map((r) => `<button type="button" class="rel-btn" data-open-code="${escapeAttr(r.code)}">${escapeHtml(r.code)}</button>`).join('');
    return `<details class="d-details amber" ${open ? 'open' : ''}>
      <summary>${escapeHtml(key)} · ${escapeHtml(note.title)}</summary>
      ${note.text ? `<div class="source-pre">${escapeHtml(note.text)}</div>` : ''}
      ${links ? `<div class="rel-wrap" style="padding:10px;border-top:1px solid #f0deb6">${links}</div>` : ''}
      <div style="padding:4px 12px 10px"><a class="pdf-link" href="${escapeAttr(state.amendment.meta.officialUrl)}#page=${note.page}" target="_blank" rel="noopener noreferrer">TT85 · Trang PDF ${note.page} ↗</a></div>
    </details>`;
  }

  function renderChanges() {
    if (!state.amendment) return;
    const { meta, notes } = state.amendment;
    const tokens = normalizeText(el.noteQ.value).split(' ').filter(Boolean);
    el.mChangeNotes.innerHTML = Object.entries(meta.sections).map(([section, appendix]) => {
      const items = Object.entries(notes).filter(([key, note]) => {
        if (!key.startsWith(`${section}.`)) return false;
        const text = normalizeText([key, note.title, note.text].join(' '));
        return tokens.every((t) => text.includes(t));
      });
      if (!items.length) return '';
      return `<h3>Phụ lục ${section} · ${appendix} — ${escapeHtml(appendixTitle(appendix))}</h3>` +
        items.map(([key, note]) => noteHtml(key, note, false, true)).join('');
    }).join('') || '<p>Không tìm thấy mục phù hợp.</p>';
  }

  function renderAppendixCards() {
    const updated = state.edition === '85';
    const appendices = state.base.meta.appendices.map((a) => {
      const items = state.records.filter((r) => r.appendix === a.id);
      const unique = new Set(items.map((r) => r.code)).size;
      const added = updated ? items.filter((r) => r.change === 'new').length : 0;
      return { ...a, unique, added };
    });
    el.mAppCards.innerHTML = appendices.map((a) => `
      <button type="button" class="app-card" data-app="${escapeAttr(a.id)}">
        <div class="app-badge">${escapeHtml(a.id)}</div>
        <div class="app-info">
          <strong>${escapeHtml(a.title)}</strong>
          <span>${fmtNum(a.unique)} mã/bảng${a.added ? ` · +${fmtNum(a.added)} mới TT85` : ''}</span>
        </div>
        <span class="app-arrow">›</span>
      </button>
    `).join('');
  }

  function switchTab(tab) {
    const map = {
      search: el.viewSearch,
      changes: el.viewChanges,
      apps: el.viewApps,
      offline: el.viewOffline,
    };
    Object.entries(map).forEach(([k, node]) => node.classList.toggle('active', k === tab));
    document.querySelectorAll('.m-tab').forEach((btn) => {
      const active = btn.dataset.tab === tab;
      btn.classList.toggle('active', active);
      if (active) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    });
    window.scrollTo(0, 0);
  }

  // Recent viewed codes (safe localStorage)
  function getRecent() {
    try {
      return JSON.parse(localStorage.getItem(RECENT_KEY) || '[]');
    } catch { return []; }
  }
  function saveRecent(code) {
    try {
      const list = [code, ...getRecent().filter((c) => c !== code)].slice(0, 6);
      localStorage.setItem(RECENT_KEY, JSON.stringify(list));
      renderRecentChips();
    } catch {}
  }
  function renderRecentChips() {
    const list = getRecent();
    el.recentWrap.hidden = !list.length;
    el.recentChips.innerHTML = list.map((c) =>
      `<button type="button" class="qchip recent" data-code="${escapeAttr(c)}">${escapeHtml(c)}</button>`
    ).join('');
  }

  // Service Worker & Offline caching
  function setupServiceWorker() {
    if (typeof readEmbeddedData === 'function') {
      el.offlineStatus.classList.add('ready');
      el.offlineStatus.textContent = '✓ Bản file đơn đã chứa sẵn toàn bộ 8 phụ lục & TT85 (100% ngoại tuyến).';
      el.offlineControls.hidden = true;
      return;
    }

    if (!('serviceWorker' in navigator) || !window.isSecureContext) {
      el.offlineStatus.textContent = 'Để cài như App dùng 100% offline trên iPhone/Android, hãy mở qua HTTPS (GitHub Pages) hoặc dùng bản file đơn.';
      el.offlineControls.hidden = true;
      return;
    }

    el.offlineControls.hidden = false;
    navigator.serviceWorker.register('./sw.js').then((reg) => {
      state.swReg = reg;
      const check = () => {
        const sw = reg.active || navigator.serviceWorker.controller;
        if (sw) sw.postMessage({ type: 'CHECK_CACHE_STATUS' });
      };
      if (reg.active) check();
      else navigator.serviceWorker.ready.then(check);
    }).catch(() => {
      el.offlineStatus.textContent = 'Trình duyệt hiện tại không bật Service Worker. Vẫn tra cứu bình thường khi có kết nối.';
      el.offlineControls.hidden = true;
    });

    navigator.serviceWorker.addEventListener('message', (event) => {
      const msg = event.data || {};
      if (msg.type === 'CACHE_STATUS') {
        if (msg.cachedDetails >= msg.totalDetails) {
          el.offlineStatus.classList.add('ready');
          el.offlineStatus.textContent = `✓ Đã lưu đủ ${msg.cachedDetails}/${msg.totalDetails} phụ lục. Dùng offline 100%!`;
          el.btnCacheAll.textContent = 'Cập nhật lại dữ liệu offline';
        } else {
          el.offlineStatus.classList.remove('ready');
          el.offlineStatus.textContent = `Đã lưu ${msg.cachedDetails}/${msg.totalDetails} phụ lục. Bấm nút dưới để tải hết dùng offline.`;
        }
      } else if (msg.type === 'CACHE_PROGRESS') {
        el.cacheBar.hidden = false;
        const pct = Math.round((msg.done / msg.total) * 100);
        el.cacheFill.style.width = `${pct}%`;
        el.cacheHint.textContent = `Đang tải dữ liệu ngoại tuyến… ${msg.done}/${msg.total} (${pct}%)`;
      } else if (msg.type === 'CACHE_COMPLETE') {
        el.cacheBar.hidden = false;
        el.cacheFill.style.width = '100%';
        el.offlineStatus.classList.add('ready');
        el.offlineStatus.textContent = '✓ Đã tải xong 100%! Giờ bạn có thể tắt mạng và tra cứu mọi lúc.';
        el.cacheHint.textContent = 'Toàn bộ 8 phụ lục TT38 và TT85 đã lưu an toàn trong bộ nhớ máy.';
        el.btnCacheAll.disabled = false;
        el.btnCacheAll.textContent = 'Đã lưu offline 100% ✓';
      } else if (msg.type === 'CACHE_ERROR') {
        el.cacheHint.textContent = 'Tải bị gián đoạn (kiểm tra mạng và thử lại).';
        el.btnCacheAll.disabled = false;
        el.btnCacheAll.textContent = 'Thử tải lại dữ liệu offline';
      }
    });
  }

  function triggerOfflineCache() {
    const sw = state.swReg?.active || navigator.serviceWorker?.controller;
    if (!sw) {
      el.cacheHint.textContent = 'Hãy tải lại trang 1 lần rồi bấm lại nút này.';
      return;
    }
    el.btnCacheAll.disabled = true;
    el.btnCacheAll.textContent = 'Đang tải dữ liệu…';
    el.cacheBar.hidden = false;
    el.cacheFill.style.width = '6%';
    sw.postMessage({ type: 'CACHE_ALL_DATA' });
  }

  // Helpers (PL8 guidance, issues, formatting)
  function appendixTitle(id) { return state.appendixTitles.get(id) || ''; }
  function appendixSourceUrl(id) { return state.appendixMeta.get(id)?.officialUrl || ''; }
  function kindLabel(r) {
    if (r.kind === 'group') return 'Nhóm định mức';
    if (r.kind === 'table') return 'Bảng định mức chi phí';
    return 'Mã chi tiết';
  }
  function renderSourceLink(record) {
    const url = record.tt85 ? state.amendment.meta.officialUrl : appendixSourceUrl(record.appendix);
    if (!url) return '';
    return `<a class="pdf-link" href="${escapeAttr(url)}#page=${encodeURIComponent(record.pdfPage)}" target="_blank" rel="noopener noreferrer">Mở PDF gốc tại trang ${fmtNum(record.pdfPage)} ↗</a>`;
  }
  function pageStartsNumberedCostTable(page) {
    return (page?.tables || []).some((t) => (t.codes || []).some((c) => /^Bảng\s+\d+(?:\.\d+)+\b/i.test(c)));
  }
  function relatedGuidancePages(record, detailData) {
    if (record.kind !== 'table') return [];
    const current = Number(record.pdfPage) || 0;
    const needle = normalizeText(record.code);
    const pages = detailData?.pages || {};
    const out = [];
    const seen = new Set();
    const add = (p) => { if (p?.text && !seen.has(p.pdfPage)) { seen.add(p.pdfPage); out.push(p); } };
    for (const off of [-2, -1]) {
      const p = pages[`${record.appendix}-p${current + off}`];
      if (p?.text && normalizeText(p.text).includes(needle)) add(p);
    }
    const nums = Object.values(pages).map((p) => Number(p.pdfPage) || 0).filter(Boolean);
    const last = nums.length ? Math.max(...nums) : current;
    for (let n = current + 1; n <= last; n += 1) {
      const p = pages[`${record.appendix}-p${n}`];
      if (!p?.text) continue;
      if (pageStartsNumberedCostTable(p)) break;
      add(p);
    }
    return out.sort((a, b) => (Number(a.pdfPage) || 0) - (Number(b.pdfPage) || 0));
  }
  function renderGuidancePages(pages) {
    if (!pages.length) return '';
    return `<div class="d-card"><div class="d-section"><h3>Hướng dẫn / ghi chú liên quan</h3>${pages.map((p) =>
      `<details class="d-details amber" open><summary>Trang PDF ${fmtNum(p.pdfPage)}</summary><div class="source-pre">${escapeHtml(p.text || '')}</div></details>`
    ).join('')}</div></div>`;
  }
  function collectIssues(record, tables) {
    const issues = [...(record.warnings || [])];
    for (const t of tables) {
      for (const issue of t.issues || []) {
        if (issue.code && issue.code !== record.code) continue;
        if (record.sourceRowIndex != null && issue.rowIndex != null && issue.rowIndex !== record.sourceRowIndex) continue;
        if (record.sourceRowIndex != null && issue.rowIndexes && !issue.rowIndexes.includes(record.sourceRowIndex)) continue;
        issues.push(issue);
      }
    }
    const seen = new Set();
    return issues.filter((i) => {
      const k = `${i.type || ''}|${i.code || ''}|${i.message || ''}|${i.rowIndex ?? ''}`;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }
  function renderIssues(issues) {
    return `<div class="warn-box"><strong>⚠ Dữ liệu cần đối chiếu</strong>${issues.map((i) =>
      `<div>${escapeHtml(i.message || 'Phát hiện dữ liệu cần kiểm tra.')}${i.suggestion ? ` <b>Gợi ý: ${escapeHtml(i.suggestion)}</b>` : ''}</div>`
    ).join('')}</div>`;
  }
  function cellContainsCode(value, selectedCode) {
    if (!selectedCode) return false;
    return new RegExp(`${escapeRegExp(selectedCode)}(?!\\d)`).test(String(value || ''));
  }
  function formatCell(value, selectedCode) {
    let text = escapeHtml(value || '').replace(/\n/g, '<br>');
    if (selectedCode) {
      const esc = escapeRegExp(escapeHtml(selectedCode));
      text = text.replace(new RegExp(`${esc}(?!\\d)`, 'g'), `<mark>${escapeHtml(selectedCode)}</mark>`);
    }
    return text || '&nbsp;';
  }
  function hashParams() { return new URLSearchParams(window.location.hash.replace(/^#/, '')); }
  function normalizeText(v = '') {
    return String(v).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/[^a-z0-9.]+/g, ' ').replace(/\s+/g, ' ').trim();
  }
  function fmtNum(v) { return numFmt.format(Number(v) || 0); }
  function debounce(fn, wait) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), wait); };
  }
  function escapeRegExp(v = '') { return String(v).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }
  function escapeHtml(v = '') {
    return String(v).replace(/[&<>'"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[c]));
  }
  function escapeAttr(v = '') { return escapeHtml(v); }
})();
