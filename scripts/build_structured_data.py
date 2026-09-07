from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
SOURCE = DATA / 'norms.json'

SOURCE_DIR = Path('source_tt38_9947')
APPENDIX_FILES = {
    'PL1': SOURCE_DIR / 'PL1-TT38-9947.pdf',
    'PL2': SOURCE_DIR / 'PL2-TT38-9947.pdf',
    'PL3': SOURCE_DIR / 'PL3-TT38-9947.pdf',
    'PL4': SOURCE_DIR / 'PL4-TT38-9947.pdf',
    'PL5': SOURCE_DIR / 'PL5-TT38-9947.pdf',
    'PL6': SOURCE_DIR / 'PL6-TT38-9947.pdf',
    'PL7': SOURCE_DIR / 'PL7-TT38-9947.pdf',
    'PL8': SOURCE_DIR / 'PL8-TT38-9947.pdf',
}

LETTER_CODE_RE = re.compile(r'\b[A-Z]{1,4}\.\d{3,7}\b')
PL7_CODE_RE = re.compile(r'\b1[1-7]\.\d{4,6}\b')
PL8_TABLE_RE = re.compile(r'^BẢNG\s+(\d+(?:\.\d+)*[A-Z]?)\s*:\s*(.*)$', re.IGNORECASE)


def code_re_for(appendix: str) -> re.Pattern[str]:
    if appendix == 'PL7':
        return PL7_CODE_RE
    if appendix == 'PL8':
        return re.compile(r'\bBảng\s+\d+(?:\.\d+)*[A-Za-z]?\b', re.IGNORECASE)
    return LETTER_CODE_RE
SPACE_RE = re.compile(r'[ \t]+')
PRIVATE_MAP = str.maketrans({
    '\uf0a3': '≤',
    '\uf0b8': '÷',
    '\uf0b1': '±',
    '\uf0b3': '≥',
})


def clean_cell(value: object) -> str:
    if value is None:
        return ''
    text = str(value).translate(PRIVATE_MAP).replace('\u00a0', ' ')
    lines = []
    for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        line = SPACE_RE.sub(' ', line).strip()
        if line:
            lines.append(line)
    return '\n'.join(lines)


def code_occurrences_from_rows(rows: list[list[str]], appendix: str) -> list[dict]:
    out: list[dict] = []
    code_re = code_re_for(appendix)
    for row_index, row in enumerate(rows):
        for col_index, cell in enumerate(row):
            for match_index, code in enumerate(code_re.findall(cell)):
                out.append({"code": code, "rowIndex": row_index, "colIndex": col_index, "cellOccurrence": match_index})
    return out


def ordered_codes_from_rows(rows: list[list[str]], appendix: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for occurrence in code_occurrences_from_rows(rows, appendix):
        code = occurrence["code"]
        if code not in seen:
            seen.add(code)
            out.append(code)
    return out


def detect_header_rows(rows: list[list[str]], appendix: str) -> int:
    code_re = code_re_for(appendix)
    for i, row in enumerate(rows[:5]):
        joined = ' '.join(row)
        if code_re.search(joined):
            return i
    return 1 if rows else 0


def common_prefix_len(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def correction_candidates(suffix: str, target_len: int) -> list[str]:
    if len(suffix) == target_len + 1:
        return list(dict.fromkeys(suffix[:i] + suffix[i + 1:] for i in range(len(suffix))))
    if len(suffix) == target_len - 1:
        vals = []
        for i in range(len(suffix) + 1):
            for digit in '0123456789':
                vals.append(suffix[:i] + digit + suffix[i:])
        return list(dict.fromkeys(vals))
    return []


def suggest_code(code: str, ordered_codes: list[str], target_len: int) -> tuple[str | None, int]:
    prefix, suffix = code.split('.', 1)
    same = [c for c in ordered_codes if c.split('.', 1)[0] == prefix]
    try:
        pos = same.index(code)
    except ValueError:
        return None, 0

    prev_suffix = None
    next_suffix = None
    for i in range(pos - 1, -1, -1):
        s = same[i].split('.', 1)[1]
        if len(s) == target_len and s.isdigit():
            prev_suffix = s
            break
    for i in range(pos + 1, len(same)):
        s = same[i].split('.', 1)[1]
        if len(s) == target_len and s.isdigit():
            next_suffix = s
            break

    best: tuple[int, str] | None = None
    for cand in correction_candidates(suffix, target_len):
        if not cand.isdigit():
            continue
        score = 0
        ci = int(cand)
        if prev_suffix:
            pi = int(prev_suffix)
            score += common_prefix_len(cand, prev_suffix) * 3
            if ci == pi + 1:
                score += 60
            elif ci > pi:
                score += max(0, 20 - min(ci - pi, 20))
        if next_suffix:
            ni = int(next_suffix)
            score += common_prefix_len(cand, next_suffix) * 3
            if ci == ni - 1:
                score += 60
            elif ci < ni:
                score += max(0, 20 - min(ni - ci, 20))
        if prev_suffix and next_suffix and int(prev_suffix) < ci < int(next_suffix):
            score += 25
        if best is None or score > best[0]:
            best = (score, cand)

    if not best or best[0] < 45:
        return None, best[0] if best else 0
    return f'{prefix}.{best[1]}', best[0]


def sequence_outlier_issues(appendix: str, rows: list[list[str]]) -> list[dict]:
    if appendix != 'PL7':
        return []
    issues: list[dict] = []
    code_re = code_re_for(appendix)
    for row_index, row in enumerate(rows):
        for cell in row:
            codes = code_re.findall(cell)
            if len(codes) < 4:
                continue
            prefixes = {code.split('.', 1)[0] for code in codes}
            suffix_lengths = {len(code.split('.', 1)[1]) for code in codes}
            if len(prefixes) != 1 or len(suffix_lengths) != 1:
                continue
            prefix = next(iter(prefixes))
            nums = [int(code.split('.', 1)[1]) for code in codes]
            candidates = Counter(nums[index] - index for index in range(len(nums)))
            start, matches = candidates.most_common(1)[0]
            if matches < 3 or matches / len(nums) < 0.7:
                continue
            for index, (code, number) in enumerate(zip(codes, nums)):
                expected = start + index
                if number == expected:
                    continue
                suggestion = f'{prefix}.{expected:0{len(code.split(".", 1)[1])}d}'
                issues.append({
                    'type': 'sequence_outlier',
                    'code': code,
                    'rowIndex': row_index,
                    'message': 'Mã lệch chuỗi số liên tiếp của các mã lân cận trong cùng dòng bảng.',
                    'suggestion': suggestion,
                    'confidence': 'review',
                })
    return issues


def duplicate_code_issues(appendix: str, rows: list[list[str]]) -> list[dict]:
    by_code: dict[str, list[int]] = defaultdict(list)
    for occurrence in code_occurrences_from_rows(rows, appendix):
        by_code[occurrence['code']].append(occurrence['rowIndex'])
    issues: list[dict] = []
    for code, row_indexes in by_code.items():
        distinct_rows = sorted(set(row_indexes))
        if len(distinct_rows) <= 1:
            continue
        issues.append({
            'type': 'duplicate_code',
            'code': code,
            'rowIndexes': distinct_rows,
            'message': f'Mã xuất hiện ở {len(distinct_rows)} dòng khác nhau trong cùng bảng; phần mềm giữ riêng từng lần xuất hiện.',
            'confidence': 'review',
        })
    return issues


def table_issues(appendix: str, codes: list[str], rows: list[list[str]] | None = None) -> list[dict]:
    issues: list[dict] = []
    if appendix == 'PL7' and len(codes) >= 4:
        grouped: dict[str, list[str]] = defaultdict(list)
        for code in codes:
            grouped[code.split('.', 1)[0]].append(code)

        for prefix, group in grouped.items():
            if len(group) < 4:
                continue
            lengths = [len(c.split('.', 1)[1]) for c in group]
            counts = Counter(lengths)
            target_len, target_count = counts.most_common(1)[0]
            if target_count < 3 or target_count / len(group) < 0.6:
                continue
            for code in group:
                suffix_len = len(code.split('.', 1)[1])
                if suffix_len == target_len:
                    continue
                suggestion, score = suggest_code(code, codes, target_len)
                issues.append({
                    'type': 'suspect_code',
                    'code': code,
                    'message': f'Mã có {suffix_len} chữ số sau dấu chấm, khác mẫu {target_len} chữ số của đa số mã trong cùng bảng.',
                    'suggestion': suggestion,
                    'confidence': 'high' if suggestion and score >= 80 else ('medium' if suggestion else 'review'),
                })
    if rows:
        issues.extend(sequence_outlier_issues(appendix, rows))
        issues.extend(duplicate_code_issues(appendix, rows))
    return issues


def extract_page_tables(pdf_path: str, appendix: str, page_indexes: list[int]) -> dict[int, dict]:
    doc = fitz.open(pdf_path)
    out: dict[int, dict] = {}
    for page_index in page_indexes:
        page = doc[page_index]
        tables_payload: list[dict] = []
        try:
            finder = page.find_tables(strategy='lines')
            for table_index, table in enumerate(finder.tables):
                raw_rows = table.extract() or []
                rows = [[clean_cell(cell) for cell in row] for row in raw_rows]
                rows = [row for row in rows if any(cell for cell in row)]
                if len(rows) < 2:
                    continue
                col_count = max((len(r) for r in rows), default=0)
                if col_count < 2:
                    continue
                rows = [r + [''] * (col_count - len(r)) for r in rows]
                nonempty = sum(1 for r in rows for c in r if c)
                if nonempty < 4:
                    continue
                codes = ordered_codes_from_rows(rows, appendix)
                issues = table_issues(appendix, codes, rows)
                tables_payload.append({
                    'id': f'{appendix}-p{page_index + 1}-t{table_index + 1}',
                    'headerRows': detect_header_rows(rows, appendix),
                    'codes': codes,
                    'rows': rows,
                    'issues': issues,
                })
        except Exception as exc:
            tables_payload.append({
                'id': f'{appendix}-p{page_index + 1}-error',
                'headerRows': 0,
                'codes': [],
                'rows': [],
                'issues': [{'type': 'table_extract_error', 'message': str(exc)}],
            })

        if appendix == 'PL8' and tables_payload:
            # PL8 table identifiers are printed as headings outside the geometric table.
            # Associate headings on the page with detected tables in reading order.
            headings: list[str] = []
            for raw_line in (page.get_text('text') or '').splitlines():
                line = clean_cell(raw_line).replace('\n', ' ').strip()
                match = PL8_TABLE_RE.match(line)
                if match:
                    headings.append(f"Bảng {match.group(1)}")
            for idx, code in enumerate(headings):
                if idx < len(tables_payload):
                    tables_payload[idx]['codes'] = [code]

        out[page_index + 1] = {'tables': tables_payload}
    doc.close()
    return out


def chunks(values: list[int], size: int) -> list[list[int]]:
    return [values[i:i + size] for i in range(0, len(values), size)]


def extract_appendix(appendix: str, pdf_path: Path, page_count: int, workers: int, limit: int | None = None) -> dict[int, dict]:
    indexes = list(range(min(page_count, limit) if limit else page_count))
    if not indexes:
        return {}
    # Larger chunks reduce repeated PDF-open overhead on Windows.
    chunk_size = max(8, math.ceil(len(indexes) / max(workers * 4, 1)))
    tasks = chunks(indexes, chunk_size)
    merged: dict[int, dict] = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(extract_page_tables, str(pdf_path), appendix, batch) for batch in tasks]
        done = 0
        for future in as_completed(futures):
            merged.update(future.result())
            done += 1
            print(f'  {appendix}: {done}/{len(futures)} chunks', flush=True)
    return merged


TITLE_STOP = {
    'ma hieu', 'ten cong viec', 'cong tac xay dung', 'thanh phan hao phi',
    'don vi', 'vat lieu', 'nhan cong', 'may thi cong', 'may va thiet bi',
}


def normalized_plain(value: str) -> str:
    import unicodedata
    text = unicodedata.normalize('NFD', value.lower())
    text = ''.join(ch for ch in text if unicodedata.category(ch) != 'Mn').replace('đ', 'd')
    return SPACE_RE.sub(' ', text).strip()


def descriptive_cell(value: str) -> bool:
    text = clean_cell(value).replace('\n', ' ').strip()
    if not text or not any(ch.isalpha() for ch in text):
        return False
    norm = normalized_plain(text)
    if norm in TITLE_STOP:
        return False
    if any(norm.startswith(x) for x in ('thanh phan hao phi', 'don vi tinh', 'ma hieu')):
        return False
    return len(text) >= 3


def parallel_label_lines(lines: list[str], code_count: int) -> bool:
    if code_count <= 1 or len(lines) != code_count:
        return False
    continuation_words = (' va', ' bang', ' cua', ' cho', ' tren', ' duoi', ' tai')
    for line in lines[1:]:
        first_alpha = next((ch for ch in line if ch.isalpha()), '')
        if first_alpha and first_alpha.islower():
            return False
    for line in lines[:-1]:
        norm = normalized_plain(line)
        if line.rstrip().endswith((',', ';', ':')) or any(norm.endswith(word) for word in continuation_words):
            return False
    return True


def derive_inline_heading_titles(details_by_appendix: dict[str, dict]) -> dict[tuple[str, str], str]:
    titles: dict[tuple[str, str], str] = {}
    for appendix, payload in details_by_appendix.items():
        code_re = code_re_for(appendix)
        for page in payload['pages'].values():
            for raw_line in page.get('text', '').splitlines():
                line = clean_cell(raw_line).replace('\n', ' ').strip()
                if not line:
                    continue
                matches = list(code_re.finditer(line))
                if not matches or matches[0].start() > 2:
                    continue
                codes = [m.group(0) for m in matches]
                remainder = line
                for code in codes:
                    remainder = remainder.replace(code, ' ')
                remainder = remainder.strip(' -–—÷:;')
                remainder = SPACE_RE.sub(' ', remainder).strip()
                if descriptive_cell(remainder):
                    for code in codes:
                        titles.setdefault((appendix, code), remainder[:240])
    return titles


def derive_table_titles(details_by_appendix: dict[str, dict]) -> dict[tuple[str, str], str]:
    titles: dict[tuple[str, str], str] = {}
    for appendix, payload in details_by_appendix.items():
        code_re = code_re_for(appendix)
        for page in payload['pages'].values():
            for table in page.get('tables', []):
                last_shared: str | None = None
                for row in table.get('rows', []):
                    row_codes = ordered_codes_from_rows([row], appendix)
                    if not row_codes:
                        continue
                    code_col = next((i for i, cell in enumerate(row) if code_re.search(cell)), -1)
                    candidate = ''
                    if code_col >= 0:
                        for cell in row[code_col + 1:]:
                            if descriptive_cell(cell):
                                candidate = clean_cell(cell)
                                break
                    if candidate:
                        lines = [line.strip() for line in candidate.split('\n') if line.strip()]
                        alpha_lines = [line for line in lines if any(ch.isalpha() for ch in line)]
                        if parallel_label_lines(alpha_lines, len(row_codes)):
                            for code, label in zip(row_codes, alpha_lines):
                                titles.setdefault((appendix, code), label[:240])
                            last_shared = None
                        else:
                            shared = ' '.join(lines)[:240]
                            if descriptive_cell(shared):
                                for code in row_codes:
                                    titles.setdefault((appendix, code), shared)
                                last_shared = shared
                    elif last_shared:
                        for code in row_codes:
                            titles.setdefault((appendix, code), last_shared)
    return titles


def table_row_title(row: list[str], appendix: str) -> str:
    code_re = code_re_for(appendix)
    code_col = next((i for i, cell in enumerate(row) if code_re.search(cell)), -1)
    if code_col < 0:
        return ''
    for cell in row[code_col + 1:]:
        if descriptive_cell(cell):
            return clean_cell(cell).replace('\n', ' ')[:240]
    return ''


def collect_table_row_occurrences(details_by_appendix: dict[str, dict]) -> dict[tuple[str, str], list[dict]]:
    occurrences: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for appendix, payload in details_by_appendix.items():
        code_re = code_re_for(appendix)
        for page_id, page in payload.get('pages', {}).items():
            for table in page.get('tables', []):
                for row_index, row in enumerate(table.get('rows', [])):
                    row_codes: list[str] = []
                    for cell in row:
                        row_codes.extend(code_re.findall(cell))
                    if not row_codes:
                        continue
                    title = table_row_title(row, appendix)
                    for code in dict.fromkeys(row_codes):
                        occurrences[(appendix, code)].append({
                            'pageId': page_id,
                            'pdfPage': page.get('pdfPage'),
                            'tableId': table.get('id'),
                            'rowIndex': row_index,
                            'title': title,
                        })
    return occurrences


def roman_to_int(value: str) -> int:
    values = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    total = 0
    previous = 0
    for char in reversed(value.upper()):
        current = values.get(char, 0)
        total += -current if current < previous else current
        previous = max(previous, current)
    return total


def parse_chapter(value: str) -> tuple[int | None, str, str]:
    match = re.match(r'^CHƯƠNG\s+([IVXLCDM]+|\d+)\b\s*(.*)$', (value or '').strip(), re.IGNORECASE)
    if not match:
        return None, '', (value or '').strip()
    token = match.group(1).upper()
    ordinal = int(token) if token.isdigit() else roman_to_int(token)
    title = re.sub(r'^[\s:;\-–—]+', '', match.group(2)).strip()
    return ordinal, token, title


def canonical_chapters(records: list[dict]) -> dict[tuple[str, int], str]:
    candidates: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    tokens: dict[tuple[str, int], Counter[str]] = defaultdict(Counter)
    for record in records:
        ordinal, token, title = parse_chapter(record.get('chapter', ''))
        if ordinal is None:
            continue
        key = (record['appendix'], ordinal)
        tokens[key][token] += 1
        if title:
            candidates[key][title] += 1
    out: dict[tuple[str, int], str] = {}
    for key, token_counts in tokens.items():
        token = token_counts.most_common(1)[0][0]
        title_counts = candidates.get(key, Counter())
        if title_counts:
            title = sorted(title_counts.items(), key=lambda item: (-item[1], len(item[0]), item[0]))[0][0]
            out[key] = f'CHƯƠNG {token} — {title}'
        else:
            out[key] = f'CHƯƠNG {token}'
    return out


def atomic_write_json(path: Path, payload: dict) -> None:
    tmp = path.with_name(f'.{path.name}.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    os.replace(tmp, path)


def collect_record_warnings(records: list[dict], details_by_appendix: dict[str, dict]) -> dict[str, list[dict]]:
    warnings: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple[str, str, str]] = set()
    for appendix, payload in details_by_appendix.items():
        for page in payload['pages'].values():
            for table in page.get('tables', []):
                for issue in table.get('issues', []):
                    code = issue.get('code')
                    if not code:
                        continue
                    for record in records:
                        if record['appendix'] == appendix and record['code'] == code:
                            key = (record['id'], issue.get('type', ''), issue.get('message', ''))
                            if key not in seen:
                                seen.add(key)
                                warnings[record['id']].append(issue)
    return warnings


def build_outputs(workers: int, only_appendix: str | None = None, limit: int | None = None, dry_run: bool = False, reuse_details: bool = False) -> None:
    source = json.loads(SOURCE.read_text(encoding='utf-8'))
    records = source['records']
    pages = source['pages']
    pages_by_appendix: dict[str, list[dict]] = defaultdict(list)
    for page in pages:
        pages_by_appendix[page['appendix']].append(page)

    appendices = [only_appendix] if only_appendix else list(APPENDIX_FILES)
    details_by_appendix: dict[str, dict] = {}
    table_count = 0

    for appendix in appendices:
        if reuse_details:
            detail_path = DATA / f'details-{appendix}.json'
            if not detail_path.exists():
                raise FileNotFoundError(f'Cannot reuse missing {detail_path}')
            payload = json.loads(detail_path.read_text(encoding='utf-8'))
            for page in payload.get('pages', {}).values():
                tables = page.get('tables', [])
                for table in tables:
                    rows = table.get('rows', [])
                    table['codes'] = ordered_codes_from_rows(rows, appendix)
                    table['issues'] = table_issues(appendix, table['codes'], rows)
                if appendix == 'PL8' and tables:
                    headings: list[str] = []
                    for raw_line in page.get('text', '').splitlines():
                        line = clean_cell(raw_line).replace('\n', ' ').strip()
                        match = PL8_TABLE_RE.match(line)
                        if match:
                            headings.append(f"Bảng {match.group(1)}")
                    for idx, code in enumerate(headings):
                        if idx < len(tables):
                            tables[idx]['codes'] = [code]
            details_by_appendix[appendix] = payload
            table_count += sum(len(page.get('tables', [])) for page in payload.get('pages', {}).values())
            print(f'Reusing {appendix}: {len(payload.get("pages", {}))} pages', flush=True)
            continue

        pdf_path = ROOT / APPENDIX_FILES[appendix]
        page_meta = sorted(pages_by_appendix[appendix], key=lambda p: p['pdfPage'])
        print(f'Extracting {appendix}: {len(page_meta)} pages with {workers} workers', flush=True)
        extracted = extract_appendix(appendix, pdf_path, len(page_meta), workers, limit)
        detail_pages: dict[str, dict] = {}
        for page in page_meta:
            if limit and page['pdfPage'] > limit:
                continue
            ext = extracted.get(page['pdfPage'], {'tables': []})
            table_count += len(ext['tables'])
            detail_pages[page['id']] = {
                'id': page['id'],
                'pdfPage': page['pdfPage'],
                'chapter': page.get('chapter', ''),
                'codes': page.get('codes', []),
                'text': page.get('text', ''),
                'tables': ext['tables'],
            }
        details_by_appendix[appendix] = {'appendix': appendix, 'pages': detail_pages}

    if only_appendix or limit:
        # Benchmark / targeted run: report only; never overwrite production files from a partial appendix/page run.
        issue_count = sum(len(t.get('issues', [])) for d in details_by_appendix.values() for p in d['pages'].values() for t in p['tables'])
        print(json.dumps({'appendices': appendices, 'tables': table_count, 'issues': issue_count}, ensure_ascii=False, indent=2))
        return

    warnings = collect_record_warnings(records, details_by_appendix)
    derived_titles = derive_table_titles(details_by_appendix)
    inline_titles = derive_inline_heading_titles(details_by_appendix)
    for key, value in inline_titles.items():
        derived_titles.setdefault(key, value)
    row_occurrences = collect_table_row_occurrences(details_by_appendix)
    chapter_labels = canonical_chapters(records)

    compact_records = []
    for record in records:
        key = (record['appendix'], record['code'])
        all_row_occurrences = row_occurrences.get(key, [])
        table_occurrence_counts = Counter(occurrence['tableId'] for occurrence in all_row_occurrences)
        duplicate_table_ids = {table_id for table_id, count in table_occurrence_counts.items() if count > 1}
        raw_occurrences = [occurrence for occurrence in all_row_occurrences if occurrence['tableId'] in duplicate_table_ids]
        seen_positions: set[tuple[str, str, int]] = set()
        distinct_occurrences: list[dict] = []
        for occurrence in raw_occurrences:
            pos = (occurrence['pageId'], occurrence['tableId'], occurrence['rowIndex'])
            if pos not in seen_positions:
                seen_positions.add(pos)
                distinct_occurrences.append(occurrence)
        split_occurrences = distinct_occurrences if len(distinct_occurrences) > 1 else [None]
        source_occurrence_count = len(distinct_occurrences) if len(distinct_occurrences) > 1 else 1

        ordinal, _token, _chapter_title = parse_chapter(record.get('chapter', ''))
        chapter = chapter_labels.get((record['appendix'], ordinal), record.get('chapter', '')) if ordinal is not None else record.get('chapter', '')
        chapter_key = f"{record['appendix']}:{ordinal}" if ordinal is not None else ''
        base_title = derived_titles.get(key, record['title']) if record.get('kind') != 'table' and record['title'].startswith('Định mức ') else record['title']

        for occurrence_index, occurrence in enumerate(split_occurrences, start=1):
            page_id = occurrence['pageId'] if occurrence else record['pageId']
            pdf_page = occurrence['pdfPage'] if occurrence else record['pdfPage']
            page_payload = details_by_appendix.get(record['appendix'], {}).get('pages', {}).get(page_id)
            tables = page_payload.get('tables', []) if page_payload else []
            has_page_tables = bool(tables)
            has_exact_table_row = any(record['code'] in table.get('codes', []) for table in tables)
            item = {
                'id': f"{record['id']}-o{occurrence_index}" if len(distinct_occurrences) > 1 else record['id'],
                'code': record['code'],
                'title': (occurrence.get('title') or base_title) if occurrence else base_title,
                'appendix': record['appendix'],
                'chapter': chapter,
                'chapterKey': chapter_key,
                'chapterOrdinal': ordinal,
                'pdfPage': pdf_page,
                'pageId': page_id,
                'kind': record['kind'],
                'parentCode': record.get('parentCode'),
                'hasExactTableRow': has_exact_table_row,
                'hasPageTables': has_page_tables,
                'hasTable': has_exact_table_row,
                'sourceTextOccurrenceCount': len(record.get('sourceOccurrences', [])),
            }
            if len(distinct_occurrences) > 1 and occurrence:
                item.update({
                    'sourceOccurrence': occurrence_index,
                    'sourceOccurrenceCount': source_occurrence_count,
                    'sourceTableId': occurrence['tableId'],
                    'sourceRowIndex': occurrence['rowIndex'],
                })
                occurrence_warnings: list[dict] = []
                for table in tables:
                    if table.get('id') != occurrence['tableId']:
                        continue
                    for issue in table.get('issues', []):
                        if issue.get('code') != record['code']:
                            continue
                        if issue.get('rowIndex') is not None and issue['rowIndex'] != occurrence['rowIndex']:
                            continue
                        if issue.get('rowIndexes') and occurrence['rowIndex'] not in issue['rowIndexes']:
                            continue
                        occurrence_warnings.append(issue)
                if occurrence_warnings:
                    item['warnings'] = occurrence_warnings
            elif warnings.get(record['id']):
                item['warnings'] = warnings[record['id']]
            compact_records.append(item)

    meta = dict(source['meta'])
    appendix_counts = Counter(r['appendix'] for r in compact_records)
    appendix_groups = Counter(r['appendix'] for r in compact_records if r['kind'] == 'group')
    for appendix_meta in meta.get('appendices', []):
        appendix_meta['uniqueCodes'] = appendix_meta.get('records', 0)
        appendix_meta['records'] = appendix_counts.get(appendix_meta['id'], 0)
        appendix_meta['groups'] = appendix_groups.get(appendix_meta['id'], 0)
    meta.update({
        'uniqueCodeCount': len(records),
        'recordCount': len(compact_records),
        'groupCount': sum(1 for r in compact_records if r['kind'] == 'group'),
        'detailCount': sum(1 for r in compact_records if r['kind'] == 'detail'),
        'duplicateTableCodeCount': sum(1 for values in row_occurrences.values() if any(count > 1 for count in Counter(v['tableId'] for v in values).values())),
        'structuredTableCount': table_count,
        'exactTableRecordCount': sum(1 for r in compact_records if r.get('hasExactTableRow')),
        'pageTableRecordCount': sum(1 for r in compact_records if r.get('hasPageTables')),
        'warningRecordCount': sum(1 for r in compact_records if r.get('warnings')),
        'genericTitleCount': sum(1 for r in compact_records if r['title'] == f"Định mức {r['code']}"),
        'tableRecordCount': sum(1 for r in compact_records if r.get('kind') == 'table'),
        'structuredDataVersion': 4,
    })
    index_payload = {'meta': meta, 'records': compact_records}

    if dry_run:
        print(json.dumps({
            'records': len(compact_records),
            'tables': table_count,
            'warningRecords': meta['warningRecordCount'],
        }, ensure_ascii=False, indent=2))
        return

    atomic_write_json(DATA / 'index.json', index_payload)
    for appendix, payload in details_by_appendix.items():
        atomic_write_json(DATA / f'details-{appendix}.json', payload)

    print('Done:')
    print(json.dumps({
        'records': len(compact_records),
        'tables': table_count,
        'warningRecords': meta['warningRecordCount'],
        'indexBytes': (DATA / 'index.json').stat().st_size,
        'detailsBytes': sum((DATA / f'details-{a}.json').stat().st_size for a in details_by_appendix),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers', type=int, default=max(2, min(8, (os.cpu_count() or 4) - 1)))
    parser.add_argument('--appendix', choices=list(APPENDIX_FILES))
    parser.add_argument('--limit', type=int)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--reuse-details', action='store_true', help='Reuse existing details-PL*.json and rebuild only index/title/warning metadata.')
    args = parser.parse_args()
    build_outputs(args.workers, args.appendix, args.limit, args.dry_run, args.reuse_details)
