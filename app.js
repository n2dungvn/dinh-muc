const state = {
  data: null,
  records: [],
  recordsById: new Map(),
  filtered: [],
  currentPage: 1,
  pageSize: 50,
  selectedId: null,
  detailsCache: new Map(),
  legacyPagesById: new Map(),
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
  ['searchInput','clearSearch','searchButton','appendixFilter','kindFilter','tableFilter','chapterFilter','resultsBody','resultCount','searchStatus','pagination','detailPane','topbarMeta','appendixCards','loadingOverlay'].forEach(id => el[id] = document.getElementById(id));
}

function bindEvents() {
  el.searchButton.addEventListener('click', () => runSearch(true));
  el.searchInput.addEventListener('input', debounce(() => runSearch(true), 180));
  el.searchInput.addEventListener('keydown', e => { if (e.key === 'Enter') runSearch(true); });
  el.clearSearch.addEventListener('click', () => { el.searchInput.value = ''; el.searchInput.focus(); runSearch(true); });
  el.appendixFilter.addEventListener('change', () => { populateChapterFilter(); runSearch(true); });
  el.kindFilter.addEventListener('change', () => runSearch(true));
  el.tableFilter.addEventListener('change', () => runSearch(true));
  el.chapterFilter.addEventListener('change', () => runSearch(true));
  document.querySelectorAll('[data-query]').forEach(btn => btn.addEventListener('click', () => { el.searchInput.value = btn.dataset.query || ''; runSearch(true); }));
  document.querySelectorAll('.nav-tab').forEach(tab => tab.addEventListener('click', () => setView(tab.dataset.view)));
  window.addEventListener('hashchange', () => restoreDeepLink());
}

async function loadData() {
  try {
    let payload;
    let response = await fetch('data/index.json');
    if (response.ok) {
      payload = await response.json();
    } else {
      response = await fetch('data/norms.json');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const legacy = await response.json();
      payload = { meta: legacy.meta, records: legacy.records };
      for (const page of legacy.pages || []) state.legacyPagesById.set(page.id, page);
    }
    state.data = payload;
    for (const appendix of state.data?.meta?.appendices || []) { state.appendixTitles.set(appendix.id, appendix.title); state.appendixMeta.set(appendix.id, appendix); }
    state.records = (state.data.records || []).map(record => ({
      ...record,
      _titleSearch: normalizeText(record.title),
      _search: normalizeText(`${record.code} ${record.title} ${record.chapter || ''} ${appendixTitle(record.appendix)}`),
    }));
    for (const record of state.records) state.recordsById.set(record.id, record);
    populateAppendices(); populateChapterFilter(); renderAppendixCards(); updateMeta(); runSearch(true); await restoreDeepLink();
  } catch (error) {
    console.error(error);
    el.resultsBody.innerHTML = '<tr><td colspan="4" class="empty-cell">Không thể nạp dữ liệu tra cứu.<br>Hãy mở ứng dụng qua web server, ví dụ <code>python -m http.server 3000</code>.</td></tr>';
    el.topbarMeta.textContent = 'Lỗi nạp dữ liệu';
  } finally { el.loadingOverlay.classList.add('hidden'); }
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
  const url=appendixSourceUrl(record.appendix);if(!url)return'';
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
    return `<article class="appendix-card"><h3>${escapeHtml(a.id)} — ${escapeHtml(a.title)}</h3><p>${escapeHtml(a.filename)}</p><div class="appendix-stats">${formatNumber(uniqueCodes)} đơn vị tra cứu${resultPart} · ${formatNumber(a.pages)} trang</div></article>`;
  }).join('');
}

function runSearch(resetPage=false) {
  if (!state.records.length) return; if (resetPage) state.currentPage=1;
  const queryRaw=el.searchInput.value.trim(), tokens=normalizeText(queryRaw).split(' ').filter(Boolean), appendix=el.appendixFilter.value, kind=el.kindFilter.value, tableFilter=el.tableFilter.value, chapter=el.chapterFilter.value, codeQuery=queryRaw.toUpperCase().replace(/\s+/g,'');
  const filtered=state.records.filter(record => {
    if (!recordPassesFilters(record,appendix,kind,tableFilter,chapter)) return false; if (!tokens.length) return true;
    const compactCode=record.code.toUpperCase().replace(/\s+/g,''); if (codeQuery && compactCode.includes(codeQuery)) return true; return tokens.every(token => record._search.includes(token));
  });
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
function tableBadge(record){if(record.hasExactTableRow)return'<span class="table-data-badge exact">Có dòng bảng</span>';if(record.hasPageTables)return'<span class="table-data-badge page">Trang có bảng</span>';return'';}
function occurrenceBadge(record){return record.sourceOccurrenceCount>1?`<span class="occurrence-badge">Lần ${formatNumber(record.sourceOccurrence)}/${formatNumber(record.sourceOccurrenceCount)}</span>`:'';}

function renderResults() {
  const total=state.filtered.length,totalPages=Math.max(1,Math.ceil(total/state.pageSize)); if(state.currentPage>totalPages) state.currentPage=totalPages; const start=(state.currentPage-1)*state.pageSize,items=state.filtered.slice(start,start+state.pageSize);
  el.resultCount.textContent=`${formatNumber(total)} kết quả`; el.searchStatus.textContent=total?`Hiển thị ${formatNumber(start+1)}–${formatNumber(Math.min(start+state.pageSize,total))}`:'';
  if(!items.length){el.resultsBody.innerHTML='<tr><td colspan="4" class="empty-cell">Không tìm thấy định mức phù hợp.</td></tr>';el.pagination.innerHTML='';return;}
  el.resultsBody.innerHTML=items.map(record=>`<tr data-id="${escapeAttr(record.id)}" tabindex="0" role="button" aria-label="Xem chi tiết ${escapeAttr(record.code)}${record.sourceOccurrenceCount>1?`, lần ${record.sourceOccurrence} trên ${record.sourceOccurrenceCount}`:''}" class="${record.id===state.selectedId?'selected':''}"><td class="code-cell">${escapeHtml(record.code)} ${record.warnings?.length?'<span class="warning-dot" title="Mã cần đối chiếu dữ liệu gốc">!</span>':''}${occurrenceBadge(record)}</td><td><div class="title-main">${escapeHtml(record.title)}${tableBadge(record)}</div><div class="title-sub">${escapeHtml(record.chapter||appendixTitle(record.appendix))}</div></td><td><span class="appendix-badge">${escapeHtml(record.appendix)}</span></td><td class="col-page">${formatNumber(record.pdfPage)}</td></tr>`).join('');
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
  if(state.legacyPagesById.size){const pages={};for(const[id,page]of state.legacyPagesById){if(page.appendix===appendix)pages[id]={...page,tables:[]};}const payload={appendix,pages};state.detailsCache.set(appendix,payload);return payload;}
  const response=await fetch(`data/details-${appendix}.json`);if(!response.ok)throw new Error(`Không tải được chi tiết ${appendix}: HTTP ${response.status}`);const payload=await response.json();state.detailsCache.set(appendix,payload);return payload;
}

async function showDetail(id,{updateHash=true}={}) {
  const record=state.recordsById.get(id);if(!record)return;if(updateHash)setDeepLink(record);state.selectedId=id;renderResults();el.detailPane.innerHTML=`<div class="detail-loading"><div class="spinner small"></div><span>Đang tải chi tiết ${escapeHtml(record.code)}...</span></div>`;
  try{
    const detailData=await loadAppendixDetails(record.appendix),page=detailData.pages?.[record.pageId],related=state.records.filter(r=>r.pageId===record.pageId&&r.id!==record.id).slice(0,40),pageTables=page?.tables||[],matchingTables=record.sourceTableId?pageTables.filter(table=>table.id===record.sourceTableId):pageTables.filter(table=>table.codes?.includes(record.code)),displayTables=matchingTables.length?matchingTables:pageTables,issues=collectIssues(record,displayTables),guidancePages=relatedGuidancePages(record,detailData),selectedTableCode=record.baseCode||record.code;
    const variantMeta=record.baseCode?`<dt>Mã hàng gốc</dt><dd>${escapeHtml(record.baseCode)}</dd><dt>Hậu tố cột</dt><dd>${escapeHtml(record.variantSuffix||'—')}</dd>`:'';
    const sourceLink=renderSourceLink(record);
    el.detailPane.innerHTML=`<div class="detail-head"><div class="detail-code">${escapeHtml(record.code)}${occurrenceBadge(record)}</div><div class="detail-title">${escapeHtml(record.title)}</div></div>${issues.length?renderIssues(issues):''}<dl class="detail-meta"><dt>Phụ lục</dt><dd>${escapeHtml(record.appendix)} — ${escapeHtml(appendixTitle(record.appendix))}</dd><dt>Loại</dt><dd>${kindLabel(record)}</dd><dt>Trang PDF</dt><dd>${formatNumber(record.pdfPage)}</dd><dt>Chương</dt><dd>${escapeHtml(record.chapter||'—')}</dd>${record.kind==='detail'?'<dt>Nhóm định mức</dt><dd>'+escapeHtml(record.parentCode||'—')+'</dd>':''}${variantMeta}${record.sourceOccurrenceCount>1?`<dt>Lần xuất hiện</dt><dd>${formatNumber(record.sourceOccurrence)}/${formatNumber(record.sourceOccurrenceCount)} trong cùng bảng nguồn</dd>`:''}<dt>Bảng dữ liệu</dt><dd>${record.hasExactTableRow?`${displayTables.length} bảng có dòng mã trực tiếp`:record.hasPageTables?`${displayTables.length} bảng trên trang; chưa phát hiện dòng mã trực tiếp`:'Chưa phát hiện bảng trên trang nguồn'}</dd></dl>${sourceLink?`<div class="source-link-block">${sourceLink}</div>`:''}${displayTables.length?`<div class="structured-block"><h3>Bảng định mức</h3>${displayTables.map((table,index)=>renderStructuredTable(table,selectedTableCode,index,record.sourceRowIndex,record.sourceTableId,record.sourceColumnIndex)).join('')}</div>`:''}${renderGuidancePages(guidancePages)}<details class="raw-details" ${displayTables.length?'':'open'}><summary>Nội dung text trang nguồn</summary><div class="source-text">${escapeHtml(page?.text||'Không có nội dung trang nguồn.')}</div></details>${related.length?`<div class="related-block"><h3>Mã cùng trang</h3><div class="related-list">${related.map(r=>`<button class="related-code ${r.warnings?.length?'has-warning':''}" data-related-id="${escapeAttr(r.id)}">${escapeHtml(r.code)}${r.sourceOccurrenceCount>1?` (${r.sourceOccurrence}/${r.sourceOccurrenceCount})`:''}${r.warnings?.length?' !':''}</button>`).join('')}</div></div>`:''}`;
    el.detailPane.querySelectorAll('[data-related-id]').forEach(btn=>btn.addEventListener('click',()=>showDetail(btn.dataset.relatedId)));if(window.innerWidth<981)el.detailPane.scrollIntoView({behavior:'smooth',block:'start'});
  }catch(error){console.error(error);el.detailPane.innerHTML=`<div class="detail-empty"><strong>Không tải được chi tiết</strong><span>${escapeHtml(error.message||String(error))}</span></div>`;}
}

function collectIssues(record,tables){const issues=[...(record.warnings||[])];for(const table of tables)for(const issue of table.issues||[]){if(issue.code&&issue.code!==record.code)continue;if(record.sourceRowIndex!=null&&issue.rowIndex!=null&&issue.rowIndex!==record.sourceRowIndex)continue;if(record.sourceRowIndex!=null&&issue.rowIndexes&&!issue.rowIndexes.includes(record.sourceRowIndex))continue;issues.push(issue);}const seen=new Set();return issues.filter(issue=>{const key=`${issue.type||''}|${issue.code||''}|${issue.message||''}|${issue.rowIndex??''}`;if(seen.has(key))return false;seen.add(key);return true;});}

function renderIssues(issues){return `<div class="warning-panel"><div class="warning-title">⚠ Dữ liệu cần đối chiếu</div>${issues.map(issue=>`<div class="warning-item"><div>${escapeHtml(issue.message||'Phát hiện dữ liệu cần kiểm tra.')}</div>${issue.suggestion?`<div class="warning-suggestion">Gợi ý đối chiếu: <strong>${escapeHtml(issue.suggestion)}</strong> <span>(${escapeHtml(issue.confidence||'review')})</span></div>`:''}</div>`).join('')}<div class="warning-note">Phần mềm không tự sửa mã trong tài liệu gốc.</div></div>`;}

function renderStructuredTable(table,selectedCode,index,sourceRowIndex=null,sourceTableId=null,sourceColumnIndex=null){const rows=table.rows||[];if(!rows.length)return'';const headerRows=Math.max(0,Number(table.headerRows)||0),hasSpecificRow=sourceRowIndex!=null&&(!sourceTableId||table.id===sourceTableId),hasSpecificColumn=sourceColumnIndex!=null&&(!sourceTableId||table.id===sourceTableId);return `<div class="structured-table-card"><div class="structured-table-label">Bảng ${index+1}</div><div class="structured-table-wrap"><table class="structured-table"><tbody>${rows.map((row,rowIndex)=>`<tr class="${hasSpecificRow?(rowIndex===sourceRowIndex?'focus-row':''):row.some(cell=>cellContainsCode(cell,selectedCode))?'focus-row':''}">${row.map((cell,colIndex)=>{const tag=rowIndex<headerRows?'th':'td',cls=hasSpecificColumn&&colIndex===sourceColumnIndex?' class="focus-col"':'';return `<${tag}${cls}>${formatCell(cell,selectedCode)}</${tag}>`;}).join('')}</tr>`).join('')}</tbody></table></div></div>`;}

function cellContainsCode(value,selectedCode){if(!selectedCode)return false;return new RegExp(`${escapeRegExp(selectedCode)}(?!\\d)`).test(String(value||''));}
function formatCell(value,selectedCode){let text=escapeHtml(value||'').replace(/\n/g,'<br>');if(selectedCode){const escapedCode=escapeRegExp(escapeHtml(selectedCode));text=text.replace(new RegExp(`${escapedCode}(?!\\d)`,'g'),`<mark>${escapeHtml(selectedCode)}</mark>`);}return text||'&nbsp;';}
async function restoreDeepLink(){if(!state.records.length)return;const params=new URLSearchParams(window.location.hash.replace(/^#/,'')),code=(params.get('code')||'').trim().toUpperCase(),occurrence=Math.max(1,Number(params.get('occ'))||1);if(!code)return;const matches=state.records.filter(item=>item.code.toUpperCase()===code),record=matches.find(item=>(item.sourceOccurrence||1)===occurrence)||matches[0];if(!record||record.id===state.selectedId)return;el.searchInput.value=record.code;el.appendixFilter.value='';el.kindFilter.value='';el.tableFilter.value='';populateChapterFilter();el.chapterFilter.value='';runSearch(true);setView('search');await showDetail(record.id,{updateHash:false});}
function setDeepLink(record){const params=new URLSearchParams();params.set('code',record.code);if(record.sourceOccurrenceCount>1)params.set('occ',String(record.sourceOccurrence||1));const nextHash=`#${params.toString()}`;if(window.location.hash===nextHash)return;if(window.history?.replaceState)window.history.replaceState(null,'',nextHash);else window.location.hash=nextHash;}
function setView(view){document.querySelectorAll('.nav-tab').forEach(tab=>{const active=tab.dataset.view===view;tab.classList.toggle('active',active);tab.setAttribute('aria-selected',active?'true':'false');});document.querySelectorAll('.view').forEach(section=>section.classList.remove('active'));const target=document.getElementById(`${view}View`);if(target)target.classList.add('active');}
function normalizeText(value=''){return String(value).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/g,'d').replace(/[^a-z0-9.]+/g,' ').replace(/\s+/g,' ').trim();}
function formatNumber(value){return new Intl.NumberFormat('vi-VN').format(Number(value)||0);}
function debounce(fn,wait){let timer;return(...args)=>{clearTimeout(timer);timer=setTimeout(()=>fn(...args),wait);};}
function escapeRegExp(value=''){return String(value).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');}
function escapeHtml(value=''){return String(value).replace(/[&<>'"]/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'})[char]);}
function escapeAttr(value=''){return escapeHtml(value);}
