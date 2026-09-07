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

console.log('app logic regression tests: OK');
