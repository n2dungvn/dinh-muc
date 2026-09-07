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

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from parser_patterns import FULL_LETTER_CODE_RE, LETTER_CODE_RE, PL7_CODE_RE, PL8_TABLE_RE, code_re_for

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


def _visual_lines_for_cell(page: fitz.Page, bbox: tuple[float, float, float, float] | None, raw_cell: str) -> list[tuple[str, float]]:
    if bbox is None:
        return []
    words = page.get_text('words', clip=fitz.Rect(bbox), sort=True)
    grouped: dict[tuple[int, int], list[tuple]] = defaultdict(list)
    for word in words:
        grouped[(int(word[5]), int(word[6]))].append(word)
    geom_lines: list[tuple[str, float]] = []
    for group in grouped.values():
        group.sort(key=lambda item: item[0])
        text = clean_cell(' '.join(str(item[4]) for item in group))
        if not text:
            continue
        y = statistics.mean((float(item[1]) + float(item[3])) / 2 for item in group)
        geom_lines.append((text, y))
    geom_lines.sort(key=lambda item: item[1])
    raw_lines = [line for line in clean_cell(raw_cell).split('\n') if line]
    if len(raw_lines) == len(geom_lines):
        return [(raw_lines[index], geom_lines[index][1]) for index in range(len(raw_lines))]
    return geom_lines


def align_rows_to_pdf_geometry(page: fitz.Page, table: object, rows: list[list[str]], source_row_indexes: list[int]) -> list[list[str]]:
    aligned: list[list[str]] = []
    for row, source_index in zip(rows, source_row_indexes):
        if source_index >= len(table.rows):
            aligned.append(row)
            continue
        cell_boxes = table.rows[source_index].cells
        visual_cells: list[list[tuple[str, float]]] = []
        centers: list[float] = []
        for col_index, cell in enumerate(row):
            bbox = cell_boxes[col_index] if col_index < len(cell_boxes) else None
            lines = _visual_lines_for_cell(page, bbox, cell)
            visual_cells.append(lines)
            centers.extend(y for _text, y in lines)
        if len(centers) <= 1:
            aligned.append(row)
            continue
        clusters: list[list[float]] = []
        for y in sorted(centers):
            if clusters and abs(y - statistics.mean(clusters[-1])) <= 2.5:
                clusters[-1].append(y)
            else:
                clusters.append([y])
        slots = [statistics.mean(group) for group in clusters]
        if len(slots) <= 1:
            aligned.append(row)
            continue
        aligned_row: list[str] = []
        for original, lines in zip(row, visual_cells):
            if not lines:
                aligned_row.append(original)
                continue
            values = [''] * len(slots)
            for text, y in lines:
                slot = min(range(len(slots)), key=lambda index: abs(slots[index] - y))
                values[slot] = f"{values[slot]} {text}".strip() if values[slot] else text
            aligned_row.append('\n'.join(values))
        aligned.append(aligned_row)
    return aligned


def _header_value_for_column(
    row: list[str], column_index: int, owner_row: list[int | None] | None = None
) -> tuple[str, bool]:
    if owner_row is not None:
        if column_index >= len(owner_row):
            return '', False
        owner = owner_row[column_index]
        if owner is None or owner >= len(row):
            return '', False
        value = clean_cell(row[owner]).replace('\n', ' ').strip()
        return (value, owner == column_index) if value else ('', False)

    if column_index < len(row):
        direct = clean_cell(row[column_index]).replace('\n', ' ').strip()
        if direct:
            return direct, True
    # Legacy fallback for synthetic/unit-test rows without geometry metadata.
    for left in range(min(column_index - 1, len(row) - 1), -1, -1):
        value = clean_cell(row[left]).replace('\n', ' ').strip()
        if not value:
            continue
        if any(ch.isalpha() for ch in value):
            return value, False
        if NUMBERISH_CELL_RE.fullmatch(value):
            if any(symbol in value for symbol in ('≤', '≥', '<', '>')):
                return value, False
            break
    return '', False


def _numeric_header_value(value: str, semantic_header: str) -> str:
    value = clean_cell(value).replace('\n', ' ').strip()
    header = clean_cell(semantic_header).replace('\n', ' ').strip()
    if not value or not NUMBERISH_CELL_RE.fullmatch(value):
        return value
    if '%' in header and '%' not in value:
        return f'{value}%'
    unit_match = re.search(r'\((m|cm|mm|km|kg/m3|kg/m³|tấn)\)', header, re.IGNORECASE)
    if unit_match and not re.search(r'[A-Za-zÀ-ỹ]', value):
        return f'{value} {unit_match.group(1)}'
    return value


def variant_label(
    rows: list[list[str]],
    data_row_index: int,
    column_index: int,
    appendix: str = '',
    header_owner_map: list[list[int | None]] | None = None,
) -> str:
    parts: list[str] = []
    semantic_header = ''
    code_re = code_re_for(appendix) if appendix else None
    for row_index, row in enumerate(rows[:data_row_index]):
        # Previous data rows may sit above the target row in one long table. They
        # are not headers and their numeric quantities must never become labels.
        if code_re and any(code_re.search(cell) for cell in row):
            continue
        owner_row = header_owner_map[row_index] if header_owner_map and row_index < len(header_owner_map) else None
        value, direct = _header_value_for_column(row, column_index, owner_row)
        if not value:
            continue
        if NUMBERISH_CELL_RE.fullmatch(value):
            if not semantic_header:
                continue
            value = _numeric_header_value(value, semantic_header)
        else:
            semantic_header = value
        if value not in parts:
            parts.append(value)
    # Keep the full semantic hierarchy. Truncating to the last three levels can
    # erase the outer discriminator (soil class, diameter family, work type...).
    return ' — '.join(parts)[:300]


NUMBERISH_CELL_RE = re.compile(r'^[\d\s.,%+\-–—≤≥<>]+$')
SUFFIX_CELL_RE = re.compile(r'^\d{1,3}$')


def _header_column_groups(
    rows: list[list[str]], data_row_index: int, suffix_cells: list[tuple[int, str]], base_count: int
) -> list[list[tuple[int, str]]] | None:
    if base_count <= 1 or not suffix_cells:
        return None
    suffix_columns = [column for column, _suffix in suffix_cells]
    for header_row in rows[:data_row_index]:
        starts: list[int] = []
        for column in suffix_columns:
            value = clean_cell(header_row[column]).replace('\n', ' ').strip() if column < len(header_row) else ''
            if value and any(ch.isalpha() for ch in value):
                starts.append(column)
        if len(starts) != base_count:
            continue
        groups: list[list[tuple[int, str]]] = []
        for index, start in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else suffix_columns[-1] + 1
            group = [(column, suffix) for column, suffix in suffix_cells if start <= column < end]
            if not group:
                break
            groups.append(group)
        if len(groups) == base_count and sum(len(group) for group in groups) == len(suffix_cells):
            return groups
    return None


def _reset_column_groups(
    suffix_cells: list[tuple[int, str]], base_count: int
) -> list[list[tuple[int, str]]] | None:
    if base_count <= 1 or not suffix_cells:
        return None
    groups: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    previous: int | None = None
    for cell in suffix_cells:
        value = int(cell[1])
        if current and previous is not None and value <= previous:
            groups.append(current)
            current = []
        current.append(cell)
        previous = value
    if current:
        groups.append(current)
    return groups if len(groups) == base_count else None


def contextual_variant_suffix(
    base_code: str,
    suffix: str,
    context_code: str | None,
    source_suffixes: list[str] | None = None,
) -> tuple[str, bool]:
    if not context_code or not FULL_LETTER_CODE_RE.fullmatch(context_code):
        return suffix, False
    base_prefix, base_digits = base_code.split('.', 1)
    context_prefix, context_digits = context_code.split('.', 1)
    if base_prefix != context_prefix or not context_digits.startswith(base_digits):
        return suffix, False
    # A subgroup heading may be authoritative when the printed suffix row restarts
    # in one single tens-series (e.g. AF.61740 + printed 11/12 => AF.61741/42).
    # Do not rewrite mixed families such as 11/21/31: those encode distinct columns.
    family = source_suffixes or [suffix]
    if len(base_digits) == 3 and len(suffix) == 2 and context_digits.endswith('0'):
        two_digit_family = [value for value in family if len(value) == 2 and value.isdigit()]
        family_tens = {value[0] for value in two_digit_family}
        if len(two_digit_family) == len(family) and len(family_tens) == 1:
            subgroup_digit = context_digits[3]
            source_tens = next(iter(family_tens))
            if subgroup_digit != '0' and source_tens != subgroup_digit:
                return subgroup_digit + suffix[-1], True
    return suffix, False


VARIANT_MATCH_STOPWORDS = {
    'be', 'tong', 'cong', 'tac', 'xay', 'dung', 'dvt', 'cac', 'loai', 'bang', 'may',
}


def _variant_match_tokens(value: str) -> set[str]:
    return {
        token for token in re.findall(r'[a-z0-9]+', normalized_plain(value))
        if len(token) > 1 and token not in VARIANT_MATCH_STOPWORDS
    }


def _repeated_base_occurrence_index(
    row: list[str], appendix: str, base_code: str, label: str, repeated_count: int
) -> int | None:
    if repeated_count <= 1:
        return 0
    occurrence_titles = aligned_code_occurrence_titles(row, appendix)
    label_tokens = _variant_match_tokens(label)
    if not label_tokens:
        return None
    scored: list[tuple[int, int]] = []
    for occurrence_index in range(repeated_count):
        title = occurrence_titles.get((base_code, occurrence_index), '')
        title_tokens = _variant_match_tokens(title)
        scored.append((len(label_tokens & title_tokens), occurrence_index))
    scored.sort(reverse=True)
    if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


def _suffix_family_occurrence_index(source_suffix: str, all_suffixes: list[str], repeated_count: int) -> int | None:
    if repeated_count <= 1 or len(source_suffix) < 2:
        return 0 if repeated_count <= 1 else None
    families: list[str] = []
    for suffix in all_suffixes:
        if len(suffix) < 2:
            return None
        family = suffix[0]
        if family not in families:
            families.append(family)
    if len(families) != repeated_count or source_suffix[0] not in families:
        return None
    return families.index(source_suffix[0])


def derive_variant_codes(
    rows: list[list[str]],
    appendix: str,
    context_code: str | None = None,
    header_owner_map: list[list[int | None]] | None = None,
) -> list[dict]:
    if appendix not in {'PL1', 'PL2', 'PL3', 'PL4', 'PL5', 'PL6'}:
        return []
    variants: list[dict] = []
    for row_index, row in enumerate(rows):
        short_bases: list[dict] = []
        seen_bases: set[str] = set()
        raw_row_occurrences = code_occurrences_from_rows([row], appendix)
        short_base_counts = Counter(
            occurrence['code']
            for occurrence in raw_row_occurrences
            if len(occurrence['code'].split('.', 1)[1]) < 5
        )
        for occurrence in raw_row_occurrences:
            code = occurrence['code']
            _prefix, digits = code.split('.', 1)
            if len(digits) >= 5 or code in seen_bases:
                continue
            seen_bases.add(code)
            short_bases.append(occurrence)
        if not short_bases:
            continue
        suffix_lengths = {5 - len(item['code'].split('.', 1)[1]) for item in short_bases}
        if len(suffix_lengths) != 1:
            continue
        suffix_len = next(iter(suffix_lengths))
        code_col = min(item['colIndex'] for item in short_bases)
        suffix_row_index = None
        suffix_cells: list[tuple[int, str]] = []
        for next_index in range(row_index + 1, min(len(rows), row_index + 4)):
            if code_occurrences_from_rows([rows[next_index]], appendix):
                break
            candidate: list[tuple[int, str]] = []
            for col_index in range(code_col + 1, len(rows[next_index])):
                value = clean_cell(rows[next_index][col_index]).replace('\n', '').strip()
                if len(value) == suffix_len and SUFFIX_CELL_RE.fullmatch(value):
                    candidate.append((col_index, value))
            if candidate:
                suffix_row_index = next_index
                suffix_cells = candidate
                break
        if suffix_row_index is None:
            continue

        if len(short_bases) == 1:
            assignments = [(short_bases[0], suffix_cells, 'single-base')]
        else:
            groups = _header_column_groups(rows, row_index, suffix_cells, len(short_bases))
            mapping = 'header-group'
            if groups is None:
                groups = _reset_column_groups(suffix_cells, len(short_bases))
                mapping = 'suffix-reset'
            if groups is not None:
                assignments = list(zip(short_bases, groups, [mapping] * len(short_bases)))
            else:
                # Rows such as material/transport schedules intentionally cross every base item
                # with the same set of operation/distance suffix columns.
                assignments = [(base, suffix_cells, 'cross-product') for base in short_bases]

        for occurrence, assigned_cells, mapping in assignments:
            base_code = occurrence['code']
            prefix, digits = base_code.split('.', 1)
            source_suffixes = [value for _column, value in assigned_cells]
            repeated_count = short_base_counts.get(base_code, 1)
            for assigned_index, (column_index, suffix) in enumerate(assigned_cells):
                effective_suffix, context_corrected = contextual_variant_suffix(
                    base_code, suffix, context_code, source_suffixes
                )
                full_code = f'{prefix}.{digits}{effective_suffix}'
                if not LETTER_CODE_RE.fullmatch(full_code):
                    continue
                label = variant_label(rows, row_index, column_index, appendix, header_owner_map)
                # Prefer deterministic suffix families when they partition the
                # repeated occurrences exactly (1x/2x/3x...). Token matching is
                # only a fallback because shared words from neighbouring work
                # descriptions can otherwise overpower the actual discriminator.
                family_occurrence = _suffix_family_occurrence_index(
                    suffix, source_suffixes, repeated_count
                )
                if family_occurrence is not None:
                    base_occurrence_index = family_occurrence
                else:
                    matched_occurrence = _repeated_base_occurrence_index(
                        row, appendix, base_code, label, repeated_count
                    )
                    if matched_occurrence is not None:
                        base_occurrence_index = matched_occurrence
                    elif repeated_count > 1 and repeated_count == len(assigned_cells):
                        base_occurrence_index = assigned_index
                    else:
                        base_occurrence_index = 0
                variants.append({
                    'code': full_code,
                    'baseCode': base_code,
                    'suffix': effective_suffix,
                    'sourceSuffix': suffix,
                    'rowIndex': row_index,
                    'suffixRowIndex': suffix_row_index,
                    'columnIndex': column_index,
                    'baseOccurrenceIndex': base_occurrence_index,
                    'mapping': 'context-corrected' if context_corrected else mapping,
                    'contextCode': context_code or '',
                    'label': label,
                })
    seen: set[tuple[str, int, int]] = set()
    unique: list[dict] = []
    for variant in variants:
        key = (variant['code'], variant['rowIndex'], variant['columnIndex'])
        if key not in seen:
            seen.add(key)
            unique.append(variant)
    return unique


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


def table_header_owner_map(table: object, source_row_indexes: list[int], col_count: int) -> list[list[int | None]]:
    source_rows = list(getattr(table, 'rows', []) or [])
    if not source_rows or col_count <= 0:
        return [[None] * col_count for _ in source_row_indexes]

    # Derive an atomic center for each logical column independently. Some PDF
    # tables contain phantom columns that are merged in every row, so no single
    # row has all `col_count` cells. The narrowest cell ever seen at a column
    # index is the best available atomic representative for that column.
    centers: list[float | None] = []
    for column in range(col_count):
        candidates = [
            row.cells[column]
            for row in source_rows
            if column < len(row.cells) and row.cells[column] is not None
        ]
        if not candidates:
            centers.append(None)
            continue
        cell = min(candidates, key=lambda item: float(item[2]) - float(item[0]))
        centers.append((float(cell[0]) + float(cell[2])) / 2)

    result: list[list[int | None]] = []
    for source_index in source_row_indexes:
        if source_index >= len(source_rows):
            result.append([None] * col_count)
            continue
        cells = source_rows[source_index].cells
        owners: list[int | None] = []
        for center in centers:
            owner = None
            if center is not None:
                for candidate_index, cell in enumerate(cells):
                    if cell is None:
                        continue
                    if float(cell[0]) - 0.5 <= center <= float(cell[2]) + 0.5:
                        owner = candidate_index
                        break
            owners.append(owner)
        result.append(owners)
    return result


def table_context_code(page: fitz.Page, table: object, appendix: str) -> str:
    if appendix not in {'PL1', 'PL2', 'PL3', 'PL4', 'PL5', 'PL6'}:
        return ''
    table_top = float(table.bbox[1])
    candidates: list[tuple[float, str]] = []
    for word in page.get_text('words', sort=True):
        token = clean_cell(word[4]).strip(',:;()[]{}')
        if not FULL_LETTER_CODE_RE.fullmatch(token):
            continue
        bottom = float(word[3])
        if bottom <= table_top + 2.0:
            candidates.append((bottom, token))
    return max(candidates, default=(0.0, ''), key=lambda item: item[0])[1]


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
                cleaned_rows = [[clean_cell(cell) for cell in row] for row in raw_rows]
                kept = [(source_index, row) for source_index, row in enumerate(cleaned_rows) if any(cell for cell in row)]
                if len(kept) < 2:
                    continue
                source_row_indexes = [source_index for source_index, _row in kept]
                rows = [row for _source_index, row in kept]
                col_count = max((len(r) for r in rows), default=0)
                if col_count < 2:
                    continue
                rows = [r + [''] * (col_count - len(r)) for r in rows]
                nonempty = sum(1 for r in rows for c in r if c)
                if nonempty < 4:
                    continue
                rows = align_rows_to_pdf_geometry(page, table, rows, source_row_indexes)
                header_owner_map = table_header_owner_map(table, source_row_indexes, col_count)
                context_code = table_context_code(page, table, appendix)
                base_codes = ordered_codes_from_rows(rows, appendix)
                variants = derive_variant_codes(rows, appendix, context_code, header_owner_map)
                codes = list(dict.fromkeys(base_codes + [variant['code'] for variant in variants]))
                issues = table_issues(appendix, base_codes, rows)
                tables_payload.append({
                    'id': f'{appendix}-p{page_index + 1}-t{table_index + 1}',
                    'headerRows': detect_header_rows(rows, appendix),
                    'codes': codes,
                    'rows': rows,
                    'headerOwnerMap': header_owner_map,
                    'contextCode': context_code,
                    'variants': variants,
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


TITLE_RESOURCE_MARKERS = (
    'vat lieu', 'nhan cong', 'may thi cong', 'may va thiet bi', 'thanh phan hao phi',
)
TITLE_FRAGMENT_PREFIXES = ('trong pham vi', 'pham vi', 'don vi', 'ty le', 'chieu cao', 'vi ', 'bang ')
TITLE_TRAILING_UNIT_RE = re.compile(r'\s+(?:ca|kg|cái|m[23]|100m[23]|%)$', re.IGNORECASE)


def clean_title_candidate(value: str) -> str:
    text = SPACE_RE.sub(' ', clean_cell(value).replace('\n', ' ')).strip(' -–—;:')
    # Repair PDF line-break hyphenation such as "đ-\nường" -> "đường".
    text = re.sub(r'(?<=\w)-\s+(?=\w)', '', text)
    return TITLE_TRAILING_UNIT_RE.sub('', text).strip()


def meaningful_title(value: str, code: str = '') -> bool:
    text = clean_title_candidate(value)
    if len(text) < 7 or not any(ch.isalpha() for ch in text):
        return False
    norm = normalized_plain(text)
    code_norm = normalized_plain(code)
    if code_norm and norm in {f'dinh muc {code_norm}', code_norm}:
        return False
    if norm.startswith(TITLE_FRAGMENT_PREFIXES):
        return False
    if text[0] in '≤≥<>=':
        return False
    marker_count = sum(1 for marker in TITLE_RESOURCE_MARKERS if marker in norm)
    if marker_count >= 2 or any(norm.startswith(marker) for marker in TITLE_RESOURCE_MARKERS):
        return False
    return True


def choose_runtime_title(record: dict, derived_title: str | None, parent_title: str | None) -> str:
    code = record.get('code', '')
    raw = clean_title_candidate(record.get('title', ''))
    derived = clean_title_candidate(derived_title or '')
    parent = clean_title_candidate(parent_title or '')
    if meaningful_title(derived, code):
        return derived[:300]
    if meaningful_title(raw, code):
        if meaningful_title(parent) and len(raw) < 55 and normalized_plain(raw) not in normalized_plain(parent):
            return f'{parent} — {raw}'[:300]
        return raw[:300]
    if meaningful_title(parent):
        return parent[:300]
    return raw or derived or f'Định mức {code}'


def useful_variant_qualifier(value: str) -> bool:
    text = clean_title_candidate(value)
    if not text or len(text) > 180:
        return False
    norm = normalized_plain(text)
    if norm in {'so luong', 'don vi', 'ma hieu', 'ten cong tac', 'cong tac xay dung'}:
        return False
    marker_count = sum(1 for marker in TITLE_RESOURCE_MARKERS if marker in norm)
    if marker_count >= 2 or any(norm.startswith(marker) for marker in TITLE_RESOURCE_MARKERS):
        return False
    return any(ch.isalnum() for ch in text) or any(ch in '≤≥<>' for ch in text)


def meaningful_exact_row_title(value: str, code: str = '') -> bool:
    text = clean_title_candidate(value)
    if len(text) < 3 or not any(ch.isalpha() for ch in text):
        return False
    norm = normalized_plain(text)
    if norm.startswith(TITLE_FRAGMENT_PREFIXES) or text[0] in '≤≥<>=':
        return False
    if norm in {'buy', 'cat', 'da', 'dat', 'be tong', 'vat lieu', 'nhan cong', 'may thi cong'}:
        return False
    marker_count = sum(1 for marker in TITLE_RESOURCE_MARKERS if marker in norm)
    if marker_count >= 2 or any(norm.startswith(marker) for marker in TITLE_RESOURCE_MARKERS):
        return False
    code_norm = normalized_plain(code)
    if code_norm and norm in {f'dinh muc {code_norm}', code_norm}:
        return False
    return True


def choose_variant_title(base_title: str, raw_title: str | None, label: str | None, code: str = '') -> str:
    base = clean_title_candidate(base_title)
    raw = clean_title_candidate(raw_title or '')
    qualifier = clean_title_candidate(label or '')
    # The exact table row is stronger evidence than the generic/base record. This
    # matters when one short base code is reused for multiple work descriptions.
    primary = raw if meaningful_exact_row_title(raw, code) else base
    if not primary:
        primary = base or raw or f'Định mức {code}'
    if not useful_variant_qualifier(qualifier):
        qualifier = ''
    if qualifier and normalized_plain(qualifier) not in normalized_plain(primary):
        return f'{primary} — {qualifier}'[:300]
    return primary[:300]


def append_variant_disambiguator(title: str, qualifier: str, limit: int = 300) -> str:
    title = clean_title_candidate(title)
    qualifier = clean_title_candidate(qualifier)[:160]
    if not qualifier:
        return title[:limit]
    separator = ' — '
    budget = max(0, limit - len(separator) - len(qualifier))
    prefix = title[:budget].rstrip(' ,;:-–—')
    return f'{prefix}{separator}{qualifier}' if prefix else qualifier[:limit]


def disambiguate_variant_titles(records: list[dict]) -> int:
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for item in records:
        if not item.get('baseCode') or not item.get('sourceTableId'):
            continue
        groups[(item['appendix'], item['sourceTableId'], item['baseCode'])].append(item)

    changed = 0
    for items in groups.values():
        by_title: dict[str, list[dict]] = defaultdict(list)
        for item in items:
            by_title[normalized_plain(item.get('title', ''))].append(item)
        for same_title_items in by_title.values():
            labels = {
                normalized_plain(item.get('variantLabel', ''))
                for item in same_title_items
                if useful_variant_qualifier(item.get('variantLabel', ''))
            }
            if len(labels) <= 1:
                continue
            for item in same_title_items:
                qualifier = item.get('variantLabel', '')
                if not useful_variant_qualifier(qualifier):
                    continue
                item['title'] = append_variant_disambiguator(item['title'], qualifier)
                item['titleDisambiguated'] = True
                changed += 1
    return changed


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


def aligned_code_occurrence_titles(row: list[str], appendix: str) -> dict[tuple[str, int], str]:
    code_re = code_re_for(appendix)
    code_col = next((index for index, cell in enumerate(row) if code_re.search(cell)), -1)
    if code_col < 0:
        return {}
    title_col = next((index for index in range(code_col + 1, len(row)) if descriptive_cell(row[index])), -1)
    if title_col < 0:
        return {}
    code_lines = row[code_col].split('\n')
    title_lines = row[title_col].split('\n')
    slot_count = max(len(code_lines), len(title_lines))
    code_lines += [''] * (slot_count - len(code_lines))
    title_lines += [''] * (slot_count - len(title_lines))
    starts: list[tuple[int, str, int]] = []
    occurrence_counts: Counter[str] = Counter()
    for slot, line in enumerate(code_lines):
        for match in code_re.finditer(line):
            code = match.group(0)
            occurrence_index = occurrence_counts[code]
            occurrence_counts[code] += 1
            starts.append((slot, code, occurrence_index))
    if not starts:
        return {}
    grouped_parts: dict[tuple[str, int], list[tuple[int, str]]] = defaultdict(list)
    start_slots = [item[0] for item in starts]

    def starts_new_title(text: str) -> bool:
        first_alpha = next((ch for ch in text if ch.isalpha()), '')
        return bool(first_alpha and first_alpha.isupper())

    for slot, line in enumerate(title_lines):
        text = clean_cell(line).strip()
        if not text:
            continue
        if slot < start_slots[0]:
            owner_index = 0
        else:
            owner_index = max(index for index, start in enumerate(start_slots) if start <= slot)

        # PDF baseline alignment may place the first line of the next work title
        # one slot above its repeated code. Shift only a clearly new title line;
        # lowercase/numeric continuations ("hút", "170kW", "cứng"...) stay with
        # the preceding occurrence.
        if owner_index + 1 < len(starts):
            next_start = start_slots[owner_index + 1]
            if slot > start_slots[owner_index] and slot == next_start - 1 and starts_new_title(text):
                owner_index += 1

        owner = starts[owner_index]
        grouped_parts[(owner[1], owner[2])].append((slot, text))

    result: dict[tuple[str, int], str] = {}
    for _start, code, occurrence_index in starts:
        parts = [text for _slot, text in sorted(grouped_parts.get((code, occurrence_index), []))]
        title = SPACE_RE.sub(' ', ' '.join(parts)).strip()
        if descriptive_cell(title):
            result[(code, occurrence_index)] = title[:240]
    return result


def aligned_code_titles(row: list[str], appendix: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for (code, _occurrence_index), title in aligned_code_occurrence_titles(row, appendix).items():
        result.setdefault(code, title)
    return result


def _condition_header_for_column(
    rows: list[list[str]],
    data_row_index: int,
    column_index: int,
    appendix: str = '',
    header_owner_map: list[list[int | None]] | None = None,
) -> str:
    code_re = code_re_for(appendix) if appendix else None
    for row_index in range(data_row_index - 1, -1, -1):
        row = rows[row_index]
        # Never use a previous data row as a semantic header. This was the source
        # of leaked conditions such as AB.414's previous transport-distance row.
        if code_re and any(code_re.search(cell) for cell in row):
            continue
        owner_row = header_owner_map[row_index] if header_owner_map and row_index < len(header_owner_map) else None
        value, _direct = _header_value_for_column(row, column_index, owner_row)
        value = clean_title_candidate(value)
        if not value or not any(ch.isalpha() for ch in value):
            continue
        norm = normalized_plain(value)
        if norm in TITLE_STOP or norm in {'cong tac xay dung', 'ten cong tac'}:
            continue
        return value
    return ''


def _condition_value_text(value: str) -> str:
    text = clean_title_candidate(value)
    if not text or not any(symbol in text for symbol in ('≤', '≥', '<', '>')):
        return ''
    # Conditions should be compact numeric/range expressions. Reject prose cells
    # that merely contain a comparison somewhere inside a work description.
    if len(text.split()) > 5:
        return ''
    norm = normalized_plain(text)
    if norm.startswith('vi '):
        text = text[3:].strip()
    return text


def aligned_code_conditions_for_table(
    rows: list[list[str]],
    data_row_index: int,
    appendix: str,
    header_owner_map: list[list[int | None]] | None = None,
) -> dict[str, str]:
    if data_row_index < 0 or data_row_index >= len(rows):
        return {}
    row = rows[data_row_index]
    code_re = code_re_for(appendix)
    code_col = next((index for index, cell in enumerate(row) if code_re.search(cell)), -1)
    if code_col < 0:
        return {}
    code_lines = row[code_col].split('\n')
    slot_count = len(code_lines)
    starts: list[tuple[int, str]] = []
    for slot, line in enumerate(code_lines):
        for match in code_re.finditer(line):
            starts.append((slot, match.group(0)))
    if not starts:
        return {}

    result_parts: dict[str, list[str]] = defaultdict(list)
    for column_index in range(code_col + 1, min(len(row), code_col + 3)):
        lines = row[column_index].split('\n')
        lines += [''] * max(0, slot_count - len(lines))
        entries = [
            (slot, condition)
            for slot, text in enumerate(lines[:slot_count])
            if (condition := _condition_value_text(text))
        ]
        if not entries:
            continue
        header = _condition_header_for_column(rows, data_row_index, column_index, appendix, header_owner_map)

        assignments: dict[str, str] = {}
        if len(entries) == 1 and len(starts) > 1:
            assignments = {code: entries[0][1] for _slot, code in starts}
        else:
            for code_slot, code in starts:
                _value_slot, value = min(entries, key=lambda item: abs(item[0] - code_slot))
                assignments[code] = value

        for code, raw_value in assignments.items():
            value = _numeric_header_value(raw_value, header) if header else raw_value
            part = f'{header} — {value}' if header else value
            if part not in result_parts[code]:
                result_parts[code].append(part)

    return {code: ' — '.join(parts)[:180] for code, parts in result_parts.items() if parts}


def aligned_code_conditions(row: list[str], appendix: str) -> dict[str, str]:
    # Compatibility helper for unit tests/callers without table context.
    return aligned_code_conditions_for_table([row], 0, appendix, None)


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
                    aligned_titles = aligned_code_titles(row, appendix)
                    if aligned_titles:
                        for code, title in aligned_titles.items():
                            titles.setdefault((appendix, code), title)
                        if all((appendix, code) in titles for code in row_codes):
                            last_shared = None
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
                    conditions = aligned_code_conditions_for_table(
                        table.get('rows', []),
                        row_index,
                        appendix,
                        table.get('headerOwnerMap'),
                    )
                    for code in dict.fromkeys(row_codes):
                        occurrences[(appendix, code)].append({
                            'pageId': page_id,
                            'pdfPage': page.get('pdfPage'),
                            'tableId': table.get('id'),
                            'rowIndex': row_index,
                            'title': title,
                            'condition': conditions.get(code, ''),
                        })
    return occurrences


def collect_variant_occurrences(details_by_appendix: dict[str, dict]) -> list[dict]:
    occurrences: list[dict] = []
    for appendix, payload in details_by_appendix.items():
        for page_id, page in payload.get('pages', {}).items():
            for table in page.get('tables', []):
                rows = table.get('rows', [])
                for variant in table.get('variants', []):
                    row_index = int(variant.get('rowIndex', -1))
                    occurrence_titles = aligned_code_occurrence_titles(rows[row_index], appendix) if 0 <= row_index < len(rows) else {}
                    occurrence_key = (variant.get('baseCode', ''), int(variant.get('baseOccurrenceIndex', 0)))
                    row_title = occurrence_titles.get(occurrence_key) or (table_row_title(rows[row_index], appendix) if 0 <= row_index < len(rows) else '')
                    title = row_title
                    label = clean_cell(variant.get('label', '')).replace('\n', ' ')
                    mapping = variant.get('mapping', '')
                    if mapping not in {'header-group', 'suffix-reset'} and label and label.lower() not in title.lower():
                        title = f'{title} — {label}' if title else label
                    occurrences.append({
                        'appendix': appendix,
                        'code': variant['code'],
                        'baseCode': variant['baseCode'],
                        'suffix': variant['suffix'],
                        'sourceSuffix': variant.get('sourceSuffix', variant['suffix']),
                        'contextCode': variant.get('contextCode') or table.get('contextCode') or '',
                        'pageId': page_id,
                        'pdfPage': page.get('pdfPage'),
                        'tableId': table.get('id'),
                        'rowIndex': row_index,
                        'columnIndex': int(variant.get('columnIndex', -1)),
                        'mapping': mapping,
                        'baseOccurrenceIndex': int(variant.get('baseOccurrenceIndex', 0)),
                        'rawTitle': row_title[:300],
                        'label': label[:180],
                        'title': title[:300],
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
                    base_codes = ordered_codes_from_rows(rows, appendix)
                    variants = derive_variant_codes(
                        rows,
                        appendix,
                        table.get('contextCode') or '',
                        table.get('headerOwnerMap'),
                    )
                    table['variants'] = variants
                    table['codes'] = list(dict.fromkeys(base_codes + [variant['code'] for variant in variants]))
                    table['issues'] = table_issues(appendix, base_codes, rows)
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
    variant_occurrences = collect_variant_occurrences(details_by_appendix)
    chapter_labels = canonical_chapters(records)

    record_lookup: dict[tuple[str, str], dict] = {}
    for source_record in records:
        record_lookup.setdefault((source_record['appendix'], source_record['code']), source_record)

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
        page_row_occurrence = next(
            (occurrence for occurrence in all_row_occurrences if occurrence['pageId'] == record['pageId']),
            None,
        )

        ordinal, _token, _chapter_title = parse_chapter(record.get('chapter', ''))
        chapter = chapter_labels.get((record['appendix'], ordinal), record.get('chapter', '')) if ordinal is not None else record.get('chapter', '')
        chapter_key = f"{record['appendix']}:{ordinal}" if ordinal is not None else ''
        if record.get('kind') == 'table':
            base_title = record['title']
        else:
            parent_record = record_lookup.get((record['appendix'], record.get('parentCode') or ''))
            base_title = choose_runtime_title(
                record,
                derived_titles.get(key),
                parent_record.get('title') if parent_record else None,
            )

        for occurrence_index, occurrence in enumerate(split_occurrences, start=1):
            page_id = occurrence['pageId'] if occurrence else record['pageId']
            pdf_page = occurrence['pdfPage'] if occurrence else record['pdfPage']
            page_payload = details_by_appendix.get(record['appendix'], {}).get('pages', {}).get(page_id)
            tables = page_payload.get('tables', []) if page_payload else []
            has_page_tables = bool(tables)
            has_exact_table_row = any(record['code'] in table.get('codes', []) for table in tables)
            provenance_occurrence = occurrence or page_row_occurrence
            item_title = (occurrence.get('title') or base_title) if occurrence else base_title
            row_condition = clean_title_candidate(provenance_occurrence.get('condition', '')) if provenance_occurrence else ''
            if row_condition and normalized_plain(row_condition) not in normalized_plain(item_title):
                item_title = f'{item_title} — {row_condition}'[:300]
            item = {
                'id': f"{record['id']}-o{occurrence_index}" if len(distinct_occurrences) > 1 else record['id'],
                'code': record['code'],
                'title': item_title,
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
            if provenance_occurrence:
                item.update({
                    'sourceTableId': provenance_occurrence['tableId'],
                    'sourceRowIndex': provenance_occurrence['rowIndex'],
                })
                if len(distinct_occurrences) > 1 and occurrence:
                    item['sourceOccurrence'] = occurrence_index
                    item['sourceOccurrenceCount'] = source_occurrence_count
                occurrence_warnings: list[dict] = []
                for table in tables:
                    if table.get('id') != provenance_occurrence['tableId']:
                        continue
                    for issue in table.get('issues', []):
                        if issue.get('code') != record['code']:
                            continue
                        if issue.get('rowIndex') is not None and issue['rowIndex'] != provenance_occurrence['rowIndex']:
                            continue
                        if issue.get('rowIndexes') and provenance_occurrence['rowIndex'] not in issue['rowIndexes']:
                            continue
                        occurrence_warnings.append(issue)
                if occurrence_warnings:
                    item['warnings'] = occurrence_warnings
                elif warnings.get(record['id']):
                    item['warnings'] = warnings[record['id']]
            elif warnings.get(record['id']):
                item['warnings'] = warnings[record['id']]
            compact_records.append(item)

    base_runtime: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for item in compact_records:
        base_runtime[(item['appendix'], item['code'])].append(item)
    variants_by_code: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for occurrence in variant_occurrences:
        variants_by_code[(occurrence['appendix'], occurrence['code'])].append(occurrence)
    for (appendix, full_code), occurrences in sorted(variants_by_code.items()):
        unique_occurrences: list[dict] = []
        seen_variant_positions: set[tuple[str, str, int, int]] = set()
        for occurrence in occurrences:
            pos = (occurrence['pageId'], occurrence['tableId'], occurrence['rowIndex'], occurrence['columnIndex'])
            if pos not in seen_variant_positions:
                seen_variant_positions.add(pos)
                unique_occurrences.append(occurrence)

        existing_items = [
            item for item in compact_records
            if item['appendix'] == appendix and item['code'] == full_code
        ]
        represented_positions = {
            (item.get('pageId'), item.get('sourceTableId'), item.get('sourceRowIndex'), item.get('sourceColumnIndex'))
            for item in existing_items if item.get('baseCode')
        }
        new_items: list[dict] = []
        for occurrence_index, occurrence in enumerate(unique_occurrences, start=1):
            pos = (occurrence['pageId'], occurrence['tableId'], occurrence['rowIndex'], occurrence['columnIndex'])
            if pos in represented_positions:
                continue
            candidates = base_runtime.get((appendix, occurrence['baseCode']), [])
            base_item = next(
                (item for item in candidates if item.get('pageId') == occurrence['pageId']),
                candidates[0] if candidates else None,
            )
            if base_item is None:
                continue
            title = choose_variant_title(
                base_item['title'],
                occurrence.get('rawTitle') or occurrence.get('title'),
                occurrence.get('label'),
                full_code,
            )
            source_text_count = max(
                [item.get('sourceTextOccurrenceCount', 0) for item in existing_items] +
                [base_item.get('sourceTextOccurrenceCount', 1)]
            )
            item = {
                'id': f"{appendix}-{full_code.replace('.', '-')}-v{occurrence_index}" if len(unique_occurrences) > 1 else f"{appendix}-{full_code.replace('.', '-')}",
                'code': full_code,
                'title': title,
                'appendix': appendix,
                'chapter': base_item.get('chapter', ''),
                'chapterKey': base_item.get('chapterKey', ''),
                'chapterOrdinal': base_item.get('chapterOrdinal'),
                'pdfPage': occurrence['pdfPage'],
                'pageId': occurrence['pageId'],
                'kind': 'detail',
                'parentCode': occurrence.get('contextCode') or base_item.get('parentCode'),
                'baseCode': occurrence['baseCode'],
                'variantSuffix': occurrence['suffix'],
                'sourceVariantSuffix': occurrence.get('sourceSuffix', occurrence['suffix']),
                'contextCode': occurrence.get('contextCode', ''),
                'sourceTableId': occurrence['tableId'],
                'sourceRowIndex': occurrence['rowIndex'],
                'sourceColumnIndex': occurrence['columnIndex'],
                'variantMapping': occurrence.get('mapping', ''),
                'variantLabel': occurrence.get('label', ''),
                'baseOccurrenceIndex': occurrence.get('baseOccurrenceIndex', 0),
                'hasExactTableRow': True,
                'hasPageTables': True,
                'hasTable': True,
                'sourceTextOccurrenceCount': source_text_count,
            }
            if len(unique_occurrences) > 1:
                item['sourceOccurrence'] = occurrence_index
                item['sourceOccurrenceCount'] = len(unique_occurrences)
            new_items.append(item)

        if new_items:
            # A geometrically mapped variant is stronger evidence than a text/TOC record
            # with the same full code. Keep existing structured variants, replace raw collisions.
            compact_records = [
                item for item in compact_records
                if not (
                    item['appendix'] == appendix and item['code'] == full_code and not item.get('baseCode')
                )
            ]
            compact_records.extend(new_items)

    title_disambiguation_count = disambiguate_variant_titles(compact_records)

    meta = dict(source['meta'])
    appendix_counts = Counter(r['appendix'] for r in compact_records)
    appendix_groups = Counter(r['appendix'] for r in compact_records if r['kind'] == 'group')
    appendix_unique_codes = {
        appendix: len({r['code'] for r in compact_records if r['appendix'] == appendix})
        for appendix in APPENDIX_FILES
    }
    for appendix_meta in meta.get('appendices', []):
        appendix_meta['uniqueCodes'] = appendix_unique_codes.get(appendix_meta['id'], 0)
        appendix_meta['records'] = appendix_counts.get(appendix_meta['id'], 0)
        appendix_meta['groups'] = appendix_groups.get(appendix_meta['id'], 0)
    meta.update({
        'uniqueCodeCount': len({(r['appendix'], r['code']) for r in compact_records}),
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
        'variantCodeCount': sum(1 for r in compact_records if r.get('baseCode')),
        'variantTitleDisambiguationCount': title_disambiguation_count,
        'structuredDataVersion': 5,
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
