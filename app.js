const state = {
  data: null,
  records: [],
  recordsById: new Map(),
  filtered: [],
  currentPage: 1,
  pageSize: 50,
  selectedId: null,
  detailsCache: new Map(),
  base: null,
  amendment: null,
  edition: '85',
  listY: 0,
  detailTables: new Map(),
  appendixTitles: new Map(),
  appendixMeta: new Map(),
};

const el = {};

document.addEventListener('DOMContentLoaded', async () => {
  bindElements();
  bindEvents();
  await loadData();
});

function bindElements() {
  ['searchInput','clearSearch','searchButton','appendixFilter','kindFilter','tableFilter','chapterFilter','resultsBody','resultCount','searchStatus','pagination','detailPane','topbarMeta','appendixCards','loadingOverlay',
    'edition','editionStatus','editionBar','sourcePage','changesOnly','changesLabel','filterToggle',
    'filters','resetFilters','changeNotes','transition','noteSearch','searchView'].forEach(id => el[id] = document.getElementById(id));
}

function bindEvents() {
  const submit = () => { el.searchInput.blur(); runSearch(true); };
  el.searchButton.addEventListener('click', submit);
  el.detailPane.addEventListener('click', event => {
    const related = event.target.closest('[data-related-id]');
    if (related) showDetail(related.dataset.relatedId);
    if (event.target.closest('.detail-back')) {
      if (window.history.state?.fromList) window.history.back();
      else { writeHash(editionHash()); returnToResults(); }
    }
  });
  el.searchInput.addEventListener('input', debounce(() => runSearch(true), 180));
  el.searchInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); submit(); }
  });
  el.filterToggle.addEventListener('click', () => {
    const open = el.filters.classList.toggle('expanded');
    el.filterToggle.setAttribute('aria-expanded', String(open));
  });
  el.resetFilters.addEventListener('click', () => {
    for (const field of [el.appendixFilter, el.kindFilter, el.tableFilter, el.chapterFilter]) field.value = '';
    el.changesOnly.checked = false;
    populateChapterFilter();
    runSearch(true);
  });
  el.changesOnly.addEventListener('change', () => runSearch(true));
  el.edition.addEventListener('change', () => {
    const code = state.recordsById.get(state.selectedId)?.code;
    applyEdition(el.edition.value);
    if (code) {
      const record = state.filtered.find(r => r.code === code);
      if (record) showDetail(record.id, {push:false});
    }
    if (!state.selectedId) writeHash(editionHash());
  });
  el.noteSearch.addEventListener('input', debounce(renderChanges, 120));
  el.clearSearch.addEventListener('click', () => { el.searchInput.value = ''; el.searchInput.focus(); runSearch(true); });
  el.appendixFilter.addEventListener('change', () => { populateChapterFilter(); runSearch(true); });
  el.kindFilter.addEventListener('change', () => runSearch(true));
  el.tableFilter.addEventListener('change', () => runSearch(true));
  el.chapterFilter.addEventListener('change', () => runSearch(true));
  document.querySelectorAll('[data-query]').forEach(btn => btn.addEventListener('click', () => { el.searchInput.value = btn.dataset.query || ''; runSearch(true); }));
  document.querySelectorAll('.nav-tab').forEach(tab => tab.addEventListener('click', () => setView(tab.dataset.view)));
  window.addEventListener('hashchange', () => restoreDeepLink());
}

async function readData(path) {
  if (typeof readEmbeddedData === 'function') return readEmbeddedData(path);
  const response = await fetch(path);
  if (!response.ok) throw new Error(path + ' · HTTP ' + response.status);
  return response.json();
}

async function loadData() {
  try {
    const [base, changes] = await Promise.all(['data/index.json', 'data/tt85.json'].map(readData));
    state.base = base;
    state.amendment = changes;
    for (const appendix of base.meta.appendices) {
      state.appendixTitles.set(appendix.id, appendix.title);
      state.appendixMeta.set(appendix.id, appendix);
    }
    for (const page of Object.values(changes.pages)) {
      for (const table of page.tables) state.detailTables.set(table.id, { ...table, pdfPage:page.pdfPage });
    }
    const transition = changes.pages['TT85-p2'].text.split('Nơi nhận')[0].replace(/^2\s*/, '');
    el.transition.insertAdjacentHTML('beforeend', '<div class="source-text">' + escapeHtml(transition) + '</div>');
    applyEdition(hashParams().get('tt') === '38' ? '38' : '85');
    populateAppendices();
    renderChanges();
    document.documentElement.classList.add('has-js');
    document.querySelector('.book')?.remove();
    await restoreDeepLink();
  } catch (error) {
    console.error(error);
    const help = typeof readEmbeddedData === 'function'
      ? 'Hãy mở tệp trong ứng dụng hỗ trợ JavaScript. Nếu trình xem không hỗ trợ giải nén, dùng bản Tra_cuu_dinh_muc.html.'
      : 'Hãy mở tệp Tra_cuu_dinh_muc.html hoặc tải lại trang từ máy chủ.';
    el.resultsBody.innerHTML = '<tr><td colspan="4" class="empty-cell">Không thể nạp đủ dữ liệu. ' + help + '</td></tr>';
    el.topbarMeta.textContent = 'Lỗi nạp dữ liệu';
    el.editionStatus.textContent = 'Lỗi nạp dữ liệu';
  } finally { el.loadingOverlay.classList.add('hidden'); }
}

function mergeEdition(base, changes, updated) {
  if (!updated) return base.records;
  const replaced = new Set(changes.records.map(r => r.code));
  const records = base.records.filter(r => !replaced.has(r.code)).map(r => {
    const noteIds = changes.guidance[r.code] || [];
    const chapter = r.chapterKey === 'PL6:3' ? changes.meta.chapterIII : r.chapter;
    const title = r.title.replace(/\uf03e/g, '>');
    return {...r, chapter, title, noteIds, change:noteIds.length ? 'guidance' : null};
  });
  return records.concat(changes.records);
}

function applyEdition(edition) {
  state.edition = el.edition.value = edition;
  const updated = edition === '85';
  const changes = state.amendment, base = state.base;
  const combined = mergeEdition(base, changes, updated);
  state.records = combined.map(record => ({
    ...record,
    _titleSearch: normalizeText(record.title),
    _search: normalizeText([record.code, record.title, record.chapter, appendixTitle(record.appendix),
      record.change ? 'TT85' : ''].join(' ')),
  }));
  state.recordsById = new Map(state.records.map(r => [r.id, r]));
  const meta = {...base.meta};
  if (updated) {
    meta.pageCount += changes.meta.pageCount;
    meta.structuredTableCount += changes.meta.tableCount;
    meta.recordCount = combined.length;
    meta.uniqueCodeCount = new Set(combined.map(r => r.code)).size;
    meta.appendices = meta.appendices.map(a => {
      const items = combined.filter(r => r.appendix === a.id);
      return {...a, records:items.length, uniqueCodes:new Set(items.map(r => r.code)).size,
        added:items.filter(r => r.change === 'new').length,
        section:Object.keys(changes.meta.sections).find(s => changes.meta.sections[s] === a.id)};
    });
  }
  state.data = {meta};
  const preview = updated && Date.now() < Date.parse(changes.meta.effective + 'T00:00:00+07:00');
  el.editionStatus.textContent = updated ? (preview ? 'Xem trước · ' : '') + 'TT85 có hiệu lực từ 15/01/2027' : 'TT38 theo CV 9947 · Chưa áp dụng TT85';
  el.editionBar.classList.toggle('current', !preview);
  el.sourcePage.href = updated ? 'https://chinhphu.vn/?docid=220564&pageid=27160&typegroupid=6' : 'https://moc.gov.vn/pl/Pages/ChiTietVanBan.aspx?TypeVB=1&vID=742';
  el.changesLabel.hidden = !updated;
  if (!updated) el.changesOnly.checked = false;
  clearSelection();
  populateChapterFilter();
  renderAppendixCards();
  updateMeta();
  runSearch(true);
}

function renderChanges() {
  const {meta, notes} = state.amendment;
  const tokens = normalizeText(el.noteSearch.value).split(' ').filter(Boolean);
  el.changeNotes.innerHTML = Object.entries(meta.sections).map(([section, appendix]) => {
    const items = Object.entries(notes).filter(([key, note]) => {
      if (!key.startsWith(section + '.')) return false;
      const text = normalizeText([key, note.title, note.text].join(' '));
      return tokens.every(t => text.includes(t));
    });
    if (!items.length) return '';
    return `<h3>Phụ lục ${section} · ${appendix} — ${escapeHtml(appendixTitle(appendix))}</h3>` +
      items.map(([key, note]) => noteHtml(key, note, false, true)).join('');
  }).join('') || '<p>Không tìm thấy mục phù hợp.</p>';
}

function noteHtml(key, note, open, withCodes = false) {
  const {meta, records} = state.amendment;
  const matches = withCodes ? records.filter(r => r.noteIds[0] === key) : [];
  if (withCodes && !matches.length) {
    for (const [code, ids] of Object.entries(state.amendment.guidance)) {
      if (ids.includes(key)) matches.push({code, kind:code.endsWith('00') ? 'group' : 'detail'});
    }
  }
  const groups = matches.filter(r => r.kind === 'group');
  const codes = groups.length ? groups : matches;
  const links = codes.slice(0, 12).map(r => `<a class="related-code" href="#code=${encodeURIComponent(r.code)}">${escapeHtml(r.code)}</a>`).join('');
  return `<details class="raw-details note" ${open ? 'open' : ''}>
    <summary>${key} · ${escapeHtml(note.title)}</summary>
    ${note.text ? '<div class="source-text">' + escapeHtml(note.text) + '</div>' : ''}
    ${links ? '<div class="related-list">' + links + '</div>' : ''}
    <a class="source-pdf-link" href="${escapeAttr(meta.officialUrl)}#page=${note.page}" target="_blank" rel="noopener noreferrer">TT85 · Trang PDF ${note.page}</a></details>`;
}

function appendixTitle(id) { return state.appendixTitles.get(id) || ''; }
function appendixSourceUrl(id) { return state.appendixMeta.get(id)?.officialUrl || ''; }

function pageStartsNumberedCostTable(page){
  return (page?.tables||[]).some(table=>(table.codes||[]).some(code=>/^Bảng\s+\d+(?:\.\d+)+\b/i.test(code)));
}

function relatedGuidancePages(record, detailData) {
  if(record.kind!=='table') return [];
  const current=Number(record.pdfPage)||0, needle=normalizeText(record.code), pages=detailData?.pages||{}, candidates=[];
  const seen=new Set();
  const addPage=page=>{if(page?.text&&!seen.has(page.pdfPage)){seen.add(page.pdfPage);candidates.push(page);}};

  // Previous pages are included only when they explicitly refer to the current table.
  for(const offset of [-2,-1]){
    const page=pages[`${record.appendix}-p${current+offset}`];
    if(page?.text&&normalizeText(page.text).includes(needle)) addPage(page);
  }

  // Notes after a PL8 table often continue for several pages. Follow the whole
  // contiguous guidance block and stop only when the next numbered cost table begins.
  const pageNumbers=Object.values(pages).map(page=>Number(page.pdfPage)||0).filter(Boolean);
  const lastPage=pageNumbers.length?Math.max(...pageNumbers):current;
  for(let pageNumber=current+1;pageNumber<=lastPage;pageNumber++){
    const page=pages[`${record.appendix}-p${pageNumber}`];
    if(!page?.text) continue;
    if(pageStartsNumberedCostTable(page)) break;
    addPage(page);
  }
  return candidates.sort((a,b)=>(Number(a.pdfPage)||0)-(Number(b.pdfPage)||0));
}

function renderGuidancePages(pages){
  if(!pages.length)return'';
  return `<div class="guidance-block"><h3>Hướng dẫn / ghi chú liên quan</h3>${pages.map(page=>`<details class="raw-details guidance-details" open><summary>Trang PDF ${formatNumber(page.pdfPage)} — có viện dẫn mã/bảng đang xem</summary><div class="source-text">${escapeHtml(page.text||'')}</div></details>`).join('')}</div>`;
}

function renderSourceLink(record){
  const url=record.tt85 ? state.amendment.meta.officialUrl : appendixSourceUrl(record.appendix);if(!url)return'';
  const href=`${url}#page=${encodeURIComponent(record.pdfPage)}`;
  return `<a class="source-pdf-link" href="${escapeAttr(href)}" target="_blank" rel="noopener noreferrer">Mở PDF nguồn chính thức tại trang ${formatNumber(record.pdfPage)}</a>`;
}

function populateAppendices() {
  const appendices = state.data?.meta?.appendices || [];
  el.appendixFilter.innerHTML = '<option value="">Tất cả phụ lục</option>' + appendices.map(a => `<option value="${escapeAttr(a.id)}">${escapeHtml(a.id)} — ${escapeHtml(a.title)}</option>`).join('');
}

function populateChapterFilter() {
  if (!state.records.length) return;
  const appendix = el.appendixFilter.value, current = el.chapterFilter.value;
  const byKey = new Map();
  for (const record of state.records) {
    if (appendix && record.appendix !== appendix) continue;
    if (!record.chapterKey || !record.chapter) continue;
    if (!byKey.has(record.chapterKey)) byKey.set(record.chapterKey, record);
  }
  const chapters = [...byKey.values()].sort((a,b)=>a.appendix.localeCompare(b.appendix,'vi')||(a.chapterOrdinal??9999)-(b.chapterOrdinal??9999)||compareChapters(a.chapter,b.chapter));
  el.chapterFilter.innerHTML = '<option value="">Tất cả chương</option>' + chapters.map(record => {
    const label = appendix ? record.chapter : `${record.appendix} — ${record.chapter}`;
    return `<option value="${escapeAttr(record.chapterKey)}">${escapeHtml(label)}</option>`;
  }).join('');
  if (byKey.has(current)) el.chapterFilter.value = current;
}

function compareChapters(a, b) {
  const ao = chapterOrdinal(a), bo = chapterOrdinal(b);
  if (ao !== bo) return ao - bo;
  return a.localeCompare(b, 'vi');
}

function chapterOrdinal(chapter = '') {
  const match = String(chapter).match(/^CHƯƠNG\s+([IVXLCDM]+|\d+)\b/i);
  if (!match) return Number.MAX_SAFE_INTEGER;
  if (/^\d+$/.test(match[1])) return Number(match[1]);
  return romanToInt(match[1].toUpperCase());
}

function romanToInt(value = '') {
  const roman = { I: 1, V: 5, X: 10, L: 50, C: 100, D: 500, M: 1000 };
  let total = 0, previous = 0;
  for (let i = value.length - 1; i >= 0; i -= 1) {
    const current = roman[value[i]] || 0;
    total += current < previous ? -current : current;
    previous = Math.max(previous, current);
  }
  return total || Number.MAX_SAFE_INTEGER;
}

function updateMeta() {
  const meta = state.data?.meta; if (!meta) return;
  const tablePart = meta.structuredTableCount ? ` · ${formatNumber(meta.structuredTableCount)} bảng` : '';
  const uniqueCodes = meta.uniqueCodeCount || meta.recordCount;
  const occurrencePart = meta.recordCount !== uniqueCodes ? ` · ${formatNumber(meta.recordCount)} kết quả` : '';
  const appendixCount = meta.appendices?.length || 0;
  el.topbarMeta.textContent = `${formatNumber(uniqueCodes)} đơn vị tra cứu${occurrencePart} · ${formatNumber(meta.pageCount)} trang${tablePart} · ${formatNumber(appendixCount)} phụ lục`;
}

function renderAppendixCards() {
  const appendices = state.data?.meta?.appendices || [];
  el.appendixCards.innerHTML = appendices.map(a => {
    const uniqueCodes = a.uniqueCodes || a.records;
    const resultPart = a.records !== uniqueCodes ? ` · ${formatNumber(a.records)} kết quả` : '';
    return `<article class="appendix-card"><h3>${escapeHtml(a.id)} — ${escapeHtml(a.title)}</h3><p>${escapeHtml(a.filename)} · ${formatNumber(a.pages)} trang${a.section ? '<br>TT85 · Phụ lục ' + a.section + (a.added ? ' · ' + formatNumber(a.added) + ' mã/nhóm bổ sung' : ' · Cập nhật hướng dẫn và hao phí') : ''}</p><div class="appendix-stats">${formatNumber(uniqueCodes)} đơn vị tra cứu${resultPart}</div></article>`;
  }).join('');
}

function runSearch(resetPage=false) {
  if (!state.records.length) return; if (resetPage) state.currentPage=1;
  const queryRaw=el.searchInput.value.trim(), tokens=normalizeText(queryRaw).split(' ').filter(Boolean), appendix=el.appendixFilter.value, kind=el.kindFilter.value, tableFilter=el.tableFilter.value, chapter=el.chapterFilter.value, codeQuery=queryRaw.toUpperCase().replace(/\s+/g,'');
  const filters = [appendix,kind,tableFilter,chapter].filter(Boolean).length;
  el.filterToggle.textContent = filters ? 'Bộ lọc (' + filters + ')' : 'Bộ lọc';
  el.resetFilters.hidden = !filters && !el.changesOnly.checked;
  const filtered=state.records.filter(record => {
    if (el.changesOnly.checked && !record.change) return false;
    if (!recordPassesFilters(record,appendix,kind,tableFilter,chapter)) return false; if (!tokens.length) return true;
    const compactCode=record.code.toUpperCase().replace(/\s+/g,''); if (codeQuery && compactCode.includes(codeQuery)) return true; return tokens.every(token => record._search.includes(token));
  });
  if (state.selectedId && !filtered.some(r => r.id === state.selectedId) && !window.matchMedia('(max-width: 1150px)').matches) {
    clearSelection();
    writeHash(editionHash());
  }
  const scored = filtered.map(record => ({ record, score: scoreRecord(record, queryRaw, tokens) }));
  scored.sort((a,b)=>b.score-a.score||a.record.code.localeCompare(b.record.code,'vi'));
  state.filtered=scored.map(item=>item.record); renderResults();
}

function recordPassesFilters(record,appendix,kind,tableFilter,chapter){if(appendix&&record.appendix!==appendix)return false;if(kind&&record.kind!==kind)return false;if(tableFilter==='exact'&&!record.hasExactTableRow)return false;if(tableFilter==='page'&&!record.hasPageTables)return false;if(tableFilter==='none'&&record.hasPageTables)return false;if(chapter&&record.chapterKey!==chapter)return false;return true;}

function scoreRecord(record,queryRaw,tokens) {
  if (!queryRaw) return record.kind==='group'?2:1; const q=queryRaw.toUpperCase().replace(/\s+/g,''), code=record.code.toUpperCase().replace(/\s+/g,''); let score=0;
  if(code===q) score+=1000; else if(code.startsWith(q)) score+=600; else if(code.includes(q)) score+=400;
  const title=record._titleSearch||''; if(tokens.length&&tokens.every(t=>title.includes(t))) score+=180; if(tokens.length&&title.startsWith(tokens.join(' '))) score+=80; if(record.kind==='group') score+=5; return score;
}

function kindLabel(record){if(record.kind==='group')return'Nhóm định mức';if(record.kind==='table')return'Bảng định mức chi phí';return'Mã chi tiết';}
function tableBadge(record){
  if(record.change) return '<span class="table-data-badge amended">TT85 · ' + ({new:'Mới', revised:'Sửa đổi', guidance:'Hướng dẫn'})[record.change] + '</span>';
  if(record.hasExactTableRow)return'<span class="table-data-badge exact">Có dòng bảng</span>';if(record.hasPageTables)return'<span class="table-data-badge page">Trang có bảng</span>';return'';}
function occurrenceBadge(record){return record.sourceOccurrenceCount>1?`<span class="occurrence-badge">Lần ${formatNumber(record.sourceOccurrence)}/${formatNumber(record.sourceOccurrenceCount)}</span>`:'';}

function renderResults() {
  const total=state.filtered.length,totalPages=Math.max(1,Math.ceil(total/state.pageSize)); if(state.currentPage>totalPages) state.currentPage=totalPages; const start=(state.currentPage-1)*state.pageSize,items=state.filtered.slice(start,start+state.pageSize);
  el.resultCount.textContent=`${formatNumber(total)} kết quả`; el.searchStatus.textContent=total?`Hiển thị ${formatNumber(start+1)}–${formatNumber(Math.min(start+state.pageSize,total))}`:'';
  if(!items.length){el.resultsBody.innerHTML='<tr><td colspan="4" class="empty-cell">Không tìm thấy định mức phù hợp.</td></tr>';el.pagination.innerHTML='';return;}
  el.resultsBody.innerHTML=items.map(record=>`<tr data-id="${escapeAttr(record.id)}" tabindex="0" role="button" aria-label="Xem chi tiết ${escapeAttr(record.code)}${record.sourceOccurrenceCount>1?`, lần ${record.sourceOccurrence} trên ${record.sourceOccurrenceCount}`:''}" class="${record.id===state.selectedId?'selected':''}"><td class="code-cell">${escapeHtml(record.code)} ${record.warnings?.length?'<span class="warning-dot" title="Mã cần đối chiếu dữ liệu gốc">!</span>':''}${occurrenceBadge(record)}</td><td><div class="title-main">${escapeHtml(record.title)}${tableBadge(record)}</div><div class="title-sub">${escapeHtml(record.chapter||appendixTitle(record.appendix))}</div></td><td><span class="appendix-badge">${escapeHtml(record.appendix)}</span></td><td class="col-page">${record.change ? (record.tt85 ? '<small>TT85</small> ' : '<small>TT38</small> ') : ''}<span>${formatNumber(record.pdfPage)}</span></td></tr>`).join('');
  el.resultsBody.querySelectorAll('tr[data-id]').forEach(row=>{
    row.addEventListener('click',()=>showDetail(row.dataset.id));
    row.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();showDetail(row.dataset.id);}});
  }); renderPagination(totalPages);
}

function renderPagination(totalPages) {
  if(totalPages<=1){el.pagination.innerHTML='';return;} const page=state.currentPage,pages=new Set([1,totalPages,page-2,page-1,page,page+1,page+2]),valid=[...pages].filter(p=>p>=1&&p<=totalPages).sort((a,b)=>a-b); let html=`<button data-page="${page-1}" ${page===1?'disabled':''}>‹</button>`,last=0;
  for(const p of valid){if(last&&p-last>1)html+='<span>…</span>';html+=`<button data-page="${p}" class="${p===page?'active':''}">${p}</button>`;last=p;} html+=`<button data-page="${page+1}" ${page===totalPages?'disabled':''}>›</button>`; el.pagination.innerHTML=html;
  el.pagination.querySelectorAll('button[data-page]').forEach(btn=>btn.addEventListener('click',()=>{const target=Number(btn.dataset.page);if(target>=1&&target<=totalPages&&target!==state.currentPage){state.currentPage=target;renderResults();document.querySelector('.results-pane').scrollIntoView({behavior:'smooth',block:'start'});}}));
}

async function loadAppendixDetails(appendix) {
  if(state.detailsCache.has(appendix)) return state.detailsCache.get(appendix);
  const payload = await readData(`data/details-${appendix}.json`);
  state.detailsCache.set(appendix, payload);
  return payload;
}

function clearSelection() {
  state.selectedId = null;
  el.searchView.classList.remove('detail-open');
  el.detailPane.innerHTML = '<div class="detail-empty"><strong>Chọn một định mức</strong><span>Chọn một dòng kết quả để xem bảng hao phí và trang nguồn.</span></div>';
}

function returnToResults() {
  const id = state.selectedId;
  clearSelection();
  renderResults();
  const row = [...el.resultsBody.querySelectorAll('tr[data-id]')].find(r => r.dataset.id === id);
  if (row) row.focus({preventScroll:true});
  window.scrollTo(0, state.listY);
}

function detailNotes(record) {
  if (state.edition !== '85') return '';
  const ids = [...(record.noteIds || [])];
  if (record.appendix === 'PL6' && record.chapterKey !== 'PL6:4') ids.push('III.1');
  if (!ids.length) return '';
  return '<div class="guidance-block"><h3>Thông tư 85 · Hướng dẫn áp dụng</h3>' +
    ids.map((key, i) => noteHtml(key, state.amendment.notes[key],
      i === 0 && !['III.1','IV.1','IV.2','IV.4','I.11','I.12'].includes(key))).join('') + '</div>';
}

// Give the selected column or row its own narrow table, keeping the entire
// source table available below for comparison.
function selectedValues(record, table) {
  if (!table?.type || record.kind !== 'detail') return '';
  const {rows, unit} = table;
  const values = table.type === 'mix'
    ? rows[0].slice(1).map((name, i) => [name, rows[record.sourceRowIndex][i+1]])
    : rows.slice(1).map(row => [row[0], row[record.sourceColumnIndex], row[1]]);
  const body = values.map(([label, value, u]) => {
    if (!value && table.type === 'work') return `<tr><th colspan="2">${escapeHtml(label)}</th></tr>`;
    return `<tr><td>${escapeHtml(label)}${u ? ' (' + escapeHtml(u) + ')' : ''}</td><td>${escapeHtml(value || '—')}</td></tr>`;
  }).join('');
  return `<div class="selected-values"><h3>Định mức cho ${escapeHtml(unit)}</h3><table><tbody>${body}</tbody></table></div>`;
}

function renderDetailTables(record, tables) {
  if (!tables.length) return '';
  const compact = selectedValues(record, tables[0]);
  const html = tables.map((table, i) => renderStructuredTable(table, record.tt85 ? record.code : record.baseCode || record.code,
    i, record.sourceRowIndex, record.sourceTableId, record.sourceColumnIndex)).join('');
  return compact + (compact
    ? `<details class="raw-details full-table"><summary>Bảng định mức đầy đủ</summary>${html}</details>`
    : `<div class="structured-block"><h3>Bảng định mức</h3>${html}</div>`);
}

async function showDetail(id, {updateHash=true, push=true}={}) {
  const record = state.recordsById.get(id);
  if (!record) return;
  const narrow = window.matchMedia('(max-width: 1150px)').matches;
  const opening = !el.searchView.classList.contains('detail-open');
  if (opening) state.listY = window.scrollY;
  if (updateHash) setDeepLink(record, push && narrow && opening);
  state.selectedId = id;
  el.searchInput.blur();
  renderResults();
  el.searchView.classList.add('detail-open');
  const back = '<button type="button" class="detail-back">‹ Quay lại kết quả</button>';
  el.detailPane.innerHTML = back + '<div class="detail-loading">Đang tải chi tiết…</div>';
  el.detailPane.scrollTop = 0;
  if (narrow) window.scrollTo(0, 0);
  try {
    const data = record.tt85 ? state.amendment : await loadAppendixDetails(record.appendix);
    if (state.selectedId !== id) return;
    const page = data.pages[record.pageId];
    if (!page) throw new Error('Thiếu trang nguồn ' + record.pageId);
    const pageTables = (page.tables || []).filter(t =>
      state.edition === '38' || !state.amendment.meta.replacedTables.includes(t.id));
    const matching = record.sourceTableId
      ? pageTables.filter(t => t.id === record.sourceTableId)
      : pageTables.filter(t => t.codes?.includes(record.code) ||
        (record.noteIds?.length && t.contextCode === record.code));
    const tables = record.tt85 ? (record.tableIds || []).map(t => state.detailTables.get(t))
      : matching.length ? matching : pageTables;
    const related = state.records.filter(r => r.id !== id && (r.pageId === record.pageId ||
      (record.kind === 'group' && r.parentCode === record.code) ||
      (record.code.startsWith('ML.032') && r.code.startsWith('ML.032')))).slice(0, 60);
    const issues = collectIssues(record,tables);
    const source = record.tt85 ? 'TT85 · Phụ lục ' + record.noteIds[0].split('.')[0] : 'TT38 · CV 9947';
    const original = record.noteIds?.length && !record.tt85;
    const sourceText = record.pageId === 'PL4-p109'
      ? page.text.replace(/≤ 150\b/g, '≤ 15°').replace(/> 150 đến 900\b/g, '> 15° đến 90°')
      : page.text;
    const variant = record.baseCode ? `<dt>Mã hàng gốc</dt><dd>${escapeHtml(record.baseCode)}</dd><dt>Hậu tố cột</dt><dd>${escapeHtml(record.variantSuffix)}</dd>` : '';
    const parent = record.kind === 'detail' && record.parentCode ? `<dt>Nhóm định mức</dt><dd>${escapeHtml(record.parentCode)}</dd>` : '';
    const meta = `<dl class="detail-meta">
      <dt>Phụ lục</dt><dd>${record.appendix} — ${escapeHtml(appendixTitle(record.appendix))}</dd>
      <dt>Loại</dt><dd>${kindLabel(record)}</dd><dt>Trang PDF</dt><dd>${record.pdfPage}</dd>
      <dt>Chương</dt><dd>${escapeHtml(record.chapter || '—')}</dd>${parent}${variant}
      ${record.sourceOccurrenceCount>1 ? '<dt>Lần xuất hiện</dt><dd>' + record.sourceOccurrence + '/' + record.sourceOccurrenceCount + '</dd>' : ''}
      <dt>Bảng dữ liệu</dt><dd>${tables.length ? tables.length + (record.hasExactTableRow ? ' bảng có dòng mã trực tiếp' : ' bảng liên quan') : 'Xem nội dung văn bản'}</dd>
      </dl>`;
    const notes = detailNotes(record);
    el.detailPane.innerHTML = `${back}<div class="detail-head">
      <div class="detail-code">${escapeHtml(record.code)}${occurrenceBadge(record)}${record.change ? tableBadge(record) : ''}</div>
      <div class="detail-title">${escapeHtml(record.title)}</div>
      <div class="origin">${source} · Trang ${record.pdfPage}</div></div>
      ${issues.length ? renderIssues(issues) : ''}
      ${record.tt85 ? '' : meta}
      ${original ? notes : ''}
      ${renderDetailTables(record, tables)}
      ${original ? '' : notes}
      ${record.tt85 ? meta : ''}
      <div class="source-link-block">${renderSourceLink(record)}</div>
      ${renderGuidancePages(relatedGuidancePages(record,data))}
      <details class="raw-details" ${tables.length || notes ? '' : 'open'}><summary>Trang nguồn ${source} · ${record.pdfPage}${original ? ' (bản gốc trước sửa đổi)' : ''}</summary>
        <div class="source-text">${escapeHtml(sourceText)}</div></details>
      ${related.length ? '<div class="related-block"><h3>Mã liên quan</h3><div class="related-list">' + related.map(r =>
        `<button class="related-code ${r.warnings?.length ? 'has-warning' : ''}" data-related-id="${escapeAttr(r.id)}">${escapeHtml(r.code)}${r.sourceOccurrenceCount>1 ? ' (' + r.sourceOccurrence + '/' + r.sourceOccurrenceCount + ')' : ''}${r.warnings?.length ? ' !' : ''}</button>`).join('') + '</div></div>' : ''}`;
    el.detailPane.scrollTop = 0;
    if (narrow) {
      el.detailPane.focus({preventScroll:true});
      window.scrollTo(0, 0);
    }
  } catch (error) {
    if (state.selectedId !== id) return;
    console.error(error);
    el.detailPane.innerHTML = back + '<div class="detail-empty">Không tải được chi tiết. ' + escapeHtml(error.message) + '</div>';
  }
}

function collectIssues(record,tables){const issues=[...(record.warnings||[])];for(const table of tables)for(const issue of table.issues||[]){if(issue.code&&issue.code!==record.code)continue;if(record.sourceRowIndex!=null&&issue.rowIndex!=null&&issue.rowIndex!==record.sourceRowIndex)continue;if(record.sourceRowIndex!=null&&issue.rowIndexes&&!issue.rowIndexes.includes(record.sourceRowIndex))continue;issues.push(issue);}const seen=new Set();return issues.filter(issue=>{const key=`${issue.type||''}|${issue.code||''}|${issue.message||''}|${issue.rowIndex??''}`;if(seen.has(key))return false;seen.add(key);return true;});}

function renderIssues(issues){return `<div class="warning-panel"><div class="warning-title">⚠ Dữ liệu cần đối chiếu</div>${issues.map(issue=>`<div class="warning-item"><div>${escapeHtml(issue.message||'Phát hiện dữ liệu cần kiểm tra.')}</div>${issue.suggestion?`<div class="warning-suggestion">Gợi ý đối chiếu: <strong>${escapeHtml(issue.suggestion)}</strong> <span>(${escapeHtml(issue.confidence||'review')})</span></div>`:''}</div>`).join('')}<div class="warning-note">Phần mềm không tự sửa mã trong tài liệu gốc.</div></div>`;}

function renderStructuredTable(table, selectedCode, index, sourceRowIndex=null, sourceTableId=null, sourceColumnIndex=null) {
  const rows = table.rows || [];
  if (!rows.length) return '';
  const headerRows = Math.max(0, Number(table.headerRows) || 0);
  const selected = !sourceTableId || table.id === sourceTableId;
  const aligned = !table.type && table.variants?.length ? ' aligned-rows' : '';
  const label = table.unit
    ? ' · ' + escapeHtml(table.unit) + ' · <a target="_blank" rel="noopener noreferrer" href="' +
      escapeAttr(state.amendment.meta.officialUrl) + '#page=' + table.pdfPage + '">TT85 tr. ' + table.pdfPage + '</a>' : '';
  const content = rows.map((row, i) => {
    const focus = selected && (sourceRowIndex != null ? i === sourceRowIndex
      : sourceColumnIndex == null && row.some(cell => cellContainsCode(cell, selectedCode)));
    const tag = i < headerRows ? 'th' : 'td';
    const cells = row.map((cell, j) => {
      const cls = selected && j === sourceColumnIndex ? ' class="focus-col"' : '';
      return `<${tag}${cls}>${formatCell(cell, selectedCode)}</${tag}>`;
    });
    return `<tr class="${focus ? 'focus-row' : ''}">${cells.join('')}</tr>`;
  });
  return `<div class="structured-table-card"><div class="structured-table-label">Bảng ${index+1}${label}</div>
    <div class="structured-table-wrap"><table class="structured-table${aligned}"><tbody>${content.join('')}</tbody></table></div></div>`;
}

function cellContainsCode(value,selectedCode){if(!selectedCode)return false;return new RegExp(`${escapeRegExp(selectedCode)}(?!\\d)`).test(String(value||''));}
function formatCell(value,selectedCode){let text=escapeHtml(value||'').replace(/\n/g,'<br>');if(selectedCode){const escapedCode=escapeRegExp(escapeHtml(selectedCode));text=text.replace(new RegExp(`${escapedCode}(?!\\d)`,'g'),`<mark>${escapeHtml(selectedCode)}</mark>`);}return text||'&nbsp;';}
function hashParams() { return new URLSearchParams(window.location.hash.replace(/^#/, '')); }
function editionHash() { return state.edition === '38' ? '#tt=38' : '#'; }

function writeHash(hash, push = false) {
  try {
    if (window.location.hash === hash) return;
    if (push) window.history.pushState({fromList:true}, '', hash);
    else window.history.replaceState(null, '', hash);
  } catch {
    // Deep links are optional. Never ask an embedded preview to navigate
    // away from the file when it refuses a history update.
  }
}

async function restoreDeepLink() {
  if (!state.records.length) return;
  const params = hashParams();
  const edition = params.get('tt') === '38' ? '38' : '85';
  if (state.edition !== edition) applyEdition(edition);
  const code = (params.get('code') || '').trim().toUpperCase();
  if (!code) {
    if (state.selectedId) returnToResults();
    return;
  }
  const occurrence = Math.max(1, Number(params.get('occ')) || 1);
  const matches = state.records.filter(r => r.code.toUpperCase() === code);
  const record = matches.find(r => (r.sourceOccurrence || 1) === occurrence) || matches[0];
  if (!record) return;
  setView('search');
  if (record.id === state.selectedId) return;
  if (!window.history.state?.fromList) {
    el.searchInput.value = record.code;
    el.appendixFilter.value = el.kindFilter.value = el.tableFilter.value = el.chapterFilter.value = '';
    el.changesOnly.checked = false;
    populateChapterFilter();
    runSearch(true);
  }
  await showDetail(record.id, {updateHash:false});
}

function setDeepLink(record, push = false) {
  const params = new URLSearchParams();
  params.set('code', record.code);
  if (record.sourceOccurrenceCount > 1) params.set('occ', String(record.sourceOccurrence || 1));
  if (state.edition === '38') params.set('tt','38');
  writeHash('#' + params.toString(), push);
}

function setView(view){
  if (view !== 'search' && state.selectedId) {
    clearSelection();
    writeHash(editionHash());
    renderResults();
  }
  document.querySelectorAll('.nav-tab').forEach(tab=>{const active=tab.dataset.view===view;tab.classList.toggle('active',active);tab.setAttribute('aria-selected',active?'true':'false');});document.querySelectorAll('.view').forEach(section=>section.classList.remove('active'));const target=document.getElementById(`${view}View`);if(target)target.classList.add('active');}
function normalizeText(value=''){return String(value).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/[^a-z0-9.]+/g,' ').replace(/\s+/g,' ').trim();}
const numberFormat = new Intl.NumberFormat('vi-VN');
function formatNumber(value){return numberFormat.format(Number(value)||0);}
function debounce(fn,wait){let timer;return(...args)=>{clearTimeout(timer);timer=setTimeout(()=>fn(...args),wait);};}
function escapeRegExp(value=''){return String(value).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');}
function escapeHtml(value=''){return String(value).replace(/[&<>'"]/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'})[char]);}
function escapeAttr(value=''){return escapeHtml(value);}
