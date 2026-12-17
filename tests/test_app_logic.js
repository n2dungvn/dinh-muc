const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

global.document = { addEventListener: () => {}, querySelectorAll: () => [] };
global.window = {
  addEventListener: () => {},
  location: { hash: '' },
  history: { replaceState: (_state, _title, url) => { global.window.location.hash = url.startsWith('#') ? url : ''; } },
};

vm.runInThisContext(fs.readFileSync('app.js', 'utf8'));

// An embedded viewer can block both history changes and fragment navigation.
// Selecting a result must still let showDetail continue rendering the table.
const normalWindow = global.window;
const blocked = () => { throw new Error('Navigation prohibited in preview'); };
global.window = {history:{pushState:blocked,replaceState:blocked},
  location:{get hash() {return '';},set hash(value) {blocked();}}};
assert.doesNotThrow(() => setDeepLink({code:'AC.43210'}, true));
assert.doesNotThrow(() => setDeepLink({code:'CA.11110'}, false));
global.window = normalWindow;

const chapters = ['CHƯƠNG IX — A', 'CHƯƠNG V — B', 'CHƯƠNG X — C', 'CHƯƠNG I — D'];
assert.deepStrictEqual(chapters.sort(compareChapters), ['CHƯƠNG I — D', 'CHƯƠNG V — B', 'CHƯƠNG IX — A', 'CHƯƠNG X — C']);

assert.strictEqual(cellContainsCode('11.115343', '11.11534'), false);
assert.strictEqual(cellContainsCode('11.11534', '11.11534'), true);
assert.ok(formatCell('Mã 11.115343', '11.11534').includes('<mark>') === false);
assert.ok(formatCell('Mã 11.11534', '11.11534').includes('<mark>11.11534</mark>'));

const exactTable = { appendix: 'PL2', kind: 'detail', hasExactTableRow: true, hasPageTables: true, chapterKey: 'PL2:1' };
const pageTableOnly = { appendix: 'PL2', kind: 'detail', hasExactTableRow: false, hasPageTables: true, chapterKey: 'PL2:1' };
const noTable = { appendix: 'PL2', kind: 'detail', hasExactTableRow: false, hasPageTables: false, chapterKey: 'PL2:1' };
const costTable = { appendix: 'PL8', kind: 'table', hasExactTableRow: true, hasPageTables: true, chapterKey: 'PL8:1' };
assert.strictEqual(recordPassesFilters(exactTable, '', '', 'exact', ''), true);
assert.strictEqual(recordPassesFilters(pageTableOnly, '', '', 'exact', ''), false);
assert.strictEqual(recordPassesFilters(pageTableOnly, '', '', 'page', ''), true);
assert.strictEqual(recordPassesFilters(noTable, '', '', 'page', ''), false);
assert.strictEqual(recordPassesFilters(noTable, '', '', 'none', ''), true);
assert.strictEqual(recordPassesFilters(exactTable, '', '', 'none', ''), false);
assert.strictEqual(recordPassesFilters(exactTable, '', '', '', 'PL2:1'), true);
assert.strictEqual(recordPassesFilters(exactTable, '', '', '', 'PL2:2'), false);
assert.strictEqual(recordPassesFilters(costTable, '', 'table', '', ''), true);
assert.strictEqual(recordPassesFilters(costTable, '', 'detail', '', ''), false);
assert.strictEqual(kindLabel(costTable), 'Bảng định mức chi phí');
assert.strictEqual(kindLabel({kind: 'group'}), 'Nhóm định mức');
assert.strictEqual(kindLabel({kind: 'detail'}), 'Mã chi tiết');

setDeepLink({ code: 'AA.11100' });
assert.strictEqual(window.location.hash, '#code=AA.11100');
setDeepLink({ code: '11.12129', sourceOccurrence: 2, sourceOccurrenceCount: 2 });
assert.strictEqual(window.location.hash, '#code=11.12129&occ=2');
setDeepLink({ code: 'Bảng 1.1' });
assert.ok(window.location.hash.includes('code=B'));

const table = { id: 'T1', headerRows: 0, rows: [['11.12129', 'A'], ['11.12129', 'B']] };
const rendered = renderStructuredTable(table, '11.12129', 0, 1, 'T1');
assert.strictEqual((rendered.match(/focus-row/g) || []).length, 1);

const variantTable = { id: 'TV', headerRows: 1, rows: [['Mã', 'I-III', 'IV-V'], ['CA.111', '0,1', '0,1']] };
const renderedVariant = renderStructuredTable(variantTable, 'CA.111', 0, 1, 'TV', 2);
assert.strictEqual((renderedVariant.match(/focus-col/g) || []).length, 2);
assert.ok(renderedVariant.includes('<mark>CA.111</mark>'));

const fakeGuidanceDetails = {
  pages: {
    'PL8-p20': { pdfPage: 20, text: 'Bảng 2.7: Định mức chi phí thiết kế', tables: [{ codes: ['Bảng 2.7'] }] },
    'PL8-p21': { pdfPage: 21, text: 'Hướng dẫn áp dụng bảng 2.7: chi phí bản vẽ thi công bằng 55% và hệ số k = 1,2. Có viện dẫn bảng 2.8 kèm theo Thông tư.', tables: [{ codes: ['Bảng DD1'] }] },
    'PL8-p22': { pdfPage: 22, text: 'Bảng 2.9: Định mức chi phí thiết kế\nBảng 2.10: Định mức chi phí thiết kế', tables: [{ codes: ['Bảng 2.9'] }, { codes: ['Bảng 2.10'] }] },
    'PL8-p23': { pdfPage: 23, text: 'Hướng dẫn áp dụng tiếp cho công trình công nghiệp.' },
    'PL8-p24': { pdfPage: 24, text: 'Quy định hệ số điều chỉnh và trường hợp công trình cáp ngầm.' },
    'PL8-p25': { pdfPage: 25, text: 'Trường hợp chi phí thiết bị ≥ 50% thì áp dụng bảng 2.9 hoặc bảng 2.10 và cộng phần xác định theo Bảng CN2.' },
    'PL8-p26': { pdfPage: 26, text: 'Bảng 2.11: Định mức chi phí thiết kế', tables: [{ codes: ['Bảng 2.11'] }] },
  },
};
const guidance = relatedGuidancePages({ kind: 'table', appendix: 'PL8', pdfPage: 20, code: 'Bảng 2.7' }, fakeGuidanceDetails);
assert.deepStrictEqual(guidance.map(page => page.pdfPage), [21]);
assert.ok(renderGuidancePages(guidance).includes('55%'));
const guidance29 = relatedGuidancePages({ kind: 'table', appendix: 'PL8', pdfPage: 22, code: 'Bảng 2.9' }, fakeGuidanceDetails);
assert.deepStrictEqual(guidance29.map(page => page.pdfPage), [23, 24, 25]);
const guidance29Html = renderGuidancePages(guidance29);
assert.ok(guidance29Html.includes('≥ 50%'));
assert.ok(guidance29Html.includes('Bảng CN2'));

const realIndex = JSON.parse(fs.readFileSync('data/index.json', 'utf8'));
const realPl8 = JSON.parse(fs.readFileSync('data/details-PL8.json', 'utf8'));
for (const code of ['Bảng 2.9', 'Bảng 2.10']) {
  const record = realIndex.records.find(item => item.appendix === 'PL8' && item.code === code);
  assert.ok(record, `missing ${code}`);
  const pages = relatedGuidancePages(record, realPl8);
  assert.deepStrictEqual(pages.map(page => page.pdfPage), [23, 24, 25]);
  const html = renderGuidancePages(pages);
  assert.ok(html.includes('≥ 50%'), `${code} missing >=50% guidance`);
  assert.ok(html.includes('Bảng CN2'), `${code} missing CN2 guidance`);
}

state.appendixMeta.set('PL8', { officialUrl: 'https://datafiles.chinhphu.vn/example.pdf' });
const sourceLink = renderSourceLink({ appendix: 'PL8', pdfPage: 20 });
assert.ok(sourceLink.includes('datafiles.chinhphu.vn/example.pdf#page=20'));

const changes = JSON.parse(fs.readFileSync('data/tt85.json', 'utf8'));
const updated = mergeEdition(realIndex, changes, true);
assert.strictEqual(new Set(updated.map(r => r.code)).size, 15143);
assert.strictEqual(updated.length, 15146);
assert.strictEqual(updated.filter(r => r.code === 'ML.03201').length, 1);
assert.strictEqual(updated.find(r => r.code === 'ML.03201').pageId, 'TT85-p31');
assert.strictEqual(updated.find(r => r.code === 'ML.03204').pageId, 'PL4-p88');
assert.strictEqual(updated.find(r => r.code === 'MO.01602').change, 'guidance');
assert.ok(updated.filter(r => r.chapterKey === 'PL6:3').every(r => !r.chapter.includes('ĐÔ THỊ')));
assert.strictEqual(mergeEdition(realIndex, changes, false), realIndex.records);
assert.ok(realIndex.records.some(r => r.chapterKey === 'PL6:3' && r.chapter.includes('ĐÔ THỊ')));
assert.ok(!realIndex.records.some(r => r.code === 'C5111'));
state.amendment = changes;
const ac = updated.find(r => r.code === 'AC.43210');
assert.ok(renderSourceLink(ac).includes('30112026.pdf#page=4'));
assert.ok(selectedValues(ac, changes.pages[ac.pageId].tables[0]).includes('3.798'));
console.log('app logic regression tests: OK');
