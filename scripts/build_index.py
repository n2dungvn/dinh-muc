from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

SOURCE_DIR = Path("source_tt38_9947")
APPENDICES = [
    ("PL1", SOURCE_DIR / "PL1-TT38-9947.pdf", "Định mức dự toán khảo sát xây dựng công trình"),
    ("PL2", SOURCE_DIR / "PL2-TT38-9947.pdf", "Định mức dự toán xây dựng công trình"),
    ("PL3", SOURCE_DIR / "PL3-TT38-9947.pdf", "Định mức dự toán lắp đặt hệ thống kỹ thuật của công trình"),
    ("PL4", SOURCE_DIR / "PL4-TT38-9947.pdf", "Định mức dự toán lắp đặt máy và thiết bị công nghệ"),
    ("PL5", SOURCE_DIR / "PL5-TT38-9947.pdf", "Định mức dự toán thí nghiệm chuyên ngành xây dựng"),
    ("PL6", SOURCE_DIR / "PL6-TT38-9947.pdf", "Định mức dự toán sửa chữa và bảo dưỡng công trình xây dựng"),
    ("PL7", SOURCE_DIR / "PL7-TT38-9947.pdf", "Định mức sử dụng vật liệu xây dựng"),
    ("PL8", SOURCE_DIR / "PL8-TT38-9947.pdf", "Định mức chi phí quản lý dự án và tư vấn xây dựng"),
]

OFFICIAL_URLS = {
    "PL1": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl1dmdtkhaosat_signed1.pdf",
    "PL2": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl2dmdtxaydung_signed1.pdf",
    "PL3": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl3dmdtlapdathtkt_signed1.pdf",
    "PL4": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl4dmdtldthietbi_signed1.pdf",
    "PL5": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl5dmdtthinghiem_signed1.pdf",
    "PL6": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl6dmdtsuachua_signed1.pdf",
    "PL7": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl7dmdtvatlieu_signed1.pdf",
    "PL8": "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/38.2026.tt-bxd-pl8dmqldavatvxd_signed1.pdf",
}

# PL1-PL6 use letter prefixes (AA.11100, AB.1111...).
# PL7 uses numeric section prefixes 11-17. Appendix-specific patterns prevent
# scales / decimals such as 1.000, 0.526 or 21.000 from becoming fake codes.
ANY_CODE_RE = re.compile(r"\b(?:[A-Z]{1,4}|\d{1,3})\.\d{3,7}\b")
LETTER_CODE_RE = re.compile(r"\b[A-Z]{1,4}\.\d{3,7}\b")
PL7_CODE_RE = re.compile(r"\b1[1-7]\.\d{4,6}\b")
PL8_TABLE_RE = re.compile(
    r"^BẢNG\s+((?:\d+(?:\.\d+)*[A-Z]?|[A-ZĐ]{2,5}\d+))\s*(?::\s*(.*))?$",
    re.IGNORECASE,
)


def code_re_for(appendix: str) -> re.Pattern[str]:
    if appendix == "PL7":
        return PL7_CODE_RE
    if appendix == "PL8":
        # PL8 includes numbered tables and official alphanumeric tables such as DD1, CN1 and HTKT2.
        return re.compile(r"\bBảng\s+(?:\d+(?:\.\d+)*[A-Za-z]?|[A-ZĐ]{2,5}\d+)\b", re.IGNORECASE)
    return LETTER_CODE_RE
CHAPTER_RE = re.compile(r"^CHƯƠNG\s+([IVXLCDM]+|\d+)\b", re.IGNORECASE)
SPACE_RE = re.compile(r"\s+")
NUMBERISH_RE = re.compile(r"^[\d\s.,%÷+\-–—≤≥<>xX()]+$")

STOP_PREFIXES = (
    "mã hiệu",
    "mã hiệu",
    "mã ",
    "thành phần",
    "đơn vị",
    "vật liệu",
    "nhân công",
    "máy thi công",
    "máy và thiết bị",
    "ghi chú",
    "bảng ",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_json(path: Path, payload: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def clean_line(value: str) -> str:
    return SPACE_RE.sub(" ", value.replace("\u00a0", " ")).strip()


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.lower())
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = value.replace("đ", "d")
    return SPACE_RE.sub(" ", value).strip()


def is_main_code(code: str) -> bool:
    digits = code.split(".", 1)[1]
    return len(digits) >= 5 and digits.endswith("00")


def looks_like_title_line(line: str, code_re: re.Pattern[str]) -> bool:
    if not line or NUMBERISH_RE.fullmatch(line):
        return False
    low = normalize(line)
    if any(low.startswith(normalize(prefix)) for prefix in STOP_PREFIXES):
        return False
    if code_re.search(line):
        return False
    return any(ch.isalpha() for ch in line)


def infer_title(lines: list[str], index: int, code: str, code_re: re.Pattern[str], *, main: bool) -> str:
    line = lines[index]
    after = clean_line(line.replace(code, "", 1))
    parts: list[str] = []
    if looks_like_title_line(after, code_re):
        parts.append(after)

    max_lines = 4 if main else 5
    for nxt in lines[index + 1 : index + 1 + max_lines]:
        nxt = clean_line(nxt)
        if not nxt:
            continue
        if code_re.search(nxt) or NUMBERISH_RE.fullmatch(nxt):
            break
        low = normalize(nxt)
        if any(low.startswith(normalize(prefix)) for prefix in STOP_PREFIXES):
            break
        if not looks_like_title_line(nxt, code_re):
            break
        parts.append(nxt)
        # Main headings are normally one or two lines. Child descriptions can wrap more.
        if main and len(" ".join(parts)) >= 90:
            break

    title = clean_line(" ".join(parts))
    return title[:240]


def detect_chapter(lines: list[str], current: str) -> str:
    for i, line in enumerate(lines):
        line = clean_line(line)
        if not CHAPTER_RE.match(line):
            continue
        parts = [line]
        # Capture the following uppercase descriptive heading when present.
        for nxt in lines[i + 1 : i + 4]:
            nxt = clean_line(nxt)
            if not nxt or ANY_CODE_RE.search(nxt) or NUMBERISH_RE.fullmatch(nxt):
                continue
            if len(nxt) > 180:
                break
            parts.append(nxt)
            if len(parts) >= 2:
                break
        return clean_line(" — ".join(parts))[:280]
    return current


def page_excerpt(text: str, code: str, max_len: int = 360) -> str:
    compact = clean_line(text)
    pos = compact.find(code)
    if pos < 0:
        return compact[:max_len]
    start = max(0, pos - 80)
    end = min(len(compact), pos + max_len)
    prefix = "…" if start else ""
    suffix = "…" if end < len(compact) else ""
    return prefix + compact[start:end] + suffix


def build() -> dict:
    records: list[dict] = []
    pages: list[dict] = []
    appendix_stats: list[dict] = []

    for appendix, filename, appendix_title in APPENDICES:
        pdf_path = ROOT / filename
        if not pdf_path.exists():
            raise FileNotFoundError(pdf_path)

        doc = fitz.open(pdf_path)
        records_by_code: dict[str, dict] = {}
        occurrence_counts: Counter[str] = Counter()
        current_chapter = ""
        current_parent = ""
        record_count_before = len(records)

        code_re = code_re_for(appendix)

        for pdf_index, page in enumerate(doc):
            raw_text = page.get_text("text") or ""
            text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
            lines = [clean_line(line) for line in text.split("\n")]
            current_chapter = detect_chapter(lines, current_chapter)
            page_no = pdf_index + 1
            page_id = f"{appendix}-p{page_no}"

            page_codes: list[str] = []
            if appendix == "PL8":
                # PL8 contains percentage cost norms. The searchable unit is the official table
                # identifier printed as a heading, e.g. "Bảng 1.1:" or "Bảng 2.4:".
                for i, line in enumerate(lines):
                    table_match = PL8_TABLE_RE.match(line)
                    if not table_match:
                        continue
                    token = table_match.group(1)
                    code = f"Bảng {token}"
                    heading_tail = clean_line(table_match.group(2) or "")
                    title_parts = [heading_tail] if heading_tail else []
                    for nxt in lines[i + 1 : i + 4]:
                        nxt = clean_line(nxt)
                        if not nxt:
                            continue
                        nxt_norm = normalize(nxt)
                        if PL8_TABLE_RE.match(nxt) or NUMBERISH_RE.fullmatch(nxt):
                            break
                        if nxt_norm.startswith((
                            'don vi tinh', 'chi phi ', 'dinh muc ty le phan tram',
                            'tt', 'loai cong trinh', 'loai du an'
                        )):
                            break
                        if any(ch.isalpha() for ch in nxt):
                            title_parts.append(nxt)
                        if len(' '.join(title_parts)) >= 220:
                            break
                    title = clean_line(' '.join(title_parts))[:240]
                    page_codes.append(code)
                    occurrence_counts[code] += 1
                    source_occurrence = {
                        "occurrence": occurrence_counts[code],
                        "pdfPage": page_no,
                        "pageId": page_id,
                        "lineIndex": i + 1,
                        "line": line[:320],
                    }
                    if code in records_by_code:
                        records_by_code[code]["sourceOccurrences"].append(source_occurrence)
                        continue
                    record_id = f"{appendix}-bang-{re.sub(r'[^0-9A-Za-z]+', '-', token).strip('-').lower()}"
                    record = {
                        "id": record_id,
                        "code": code,
                        "title": title or f"Định mức chi phí {code}",
                        "appendix": appendix,
                        "appendixTitle": appendix_title,
                        "chapter": current_chapter,
                        "pdfPage": page_no,
                        "pageId": page_id,
                        "kind": "table",
                        "parentCode": None,
                        "excerpt": page_excerpt(text, code),
                        "sourceOccurrences": [source_occurrence],
                    }
                    records.append(record)
                    records_by_code[code] = record
            else:
                for i, line in enumerate(lines):
                    matches = list(code_re.finditer(line))
                    # Some PL5 explanatory formulas reference many component codes on
                    # one line (e.g. DA.01002+DA.01003+...). They are references, not
                    # standalone norms in this document, so keep them in page text but
                    # do not create fake search records.
                    is_reference_formula = len(matches) >= 2 and "+" in line and (
                        line.lstrip().startswith("-") or (":" in line and line.index(":") < matches[0].start())
                    )
                    if is_reference_formula:
                        continue
                    for match in matches:
                        code = match.group(0)
                        page_codes.append(code)
                        main = is_main_code(code)
                        if main:
                            current_parent = code

                        occurrence_counts[code] += 1
                        source_occurrence = {
                            "occurrence": occurrence_counts[code],
                            "pdfPage": page_no,
                            "pageId": page_id,
                            "lineIndex": i + 1,
                            "line": line[:320],
                        }
                        if code in records_by_code:
                            records_by_code[code]["sourceOccurrences"].append(source_occurrence)
                            continue

                        title = infer_title(lines, i, code, code_re, main=main)
                        if not title:
                            title = f"Định mức {code}"
                        parent_code = code if main else current_parent
                        record_id = f"{appendix}-{code.replace('.', '-')}"
                        record = {
                            "id": record_id,
                            "code": code,
                            "title": title,
                            "appendix": appendix,
                            "appendixTitle": appendix_title,
                            "chapter": current_chapter,
                            "pdfPage": page_no,
                            "pageId": page_id,
                            "kind": "group" if main else "detail",
                            "parentCode": parent_code or None,
                            "excerpt": page_excerpt(text, code),
                            "sourceOccurrences": [source_occurrence],
                        }
                        records.append(record)
                        records_by_code[code] = record

            pages.append(
                {
                    "id": page_id,
                    "appendix": appendix,
                    "appendixTitle": appendix_title,
                    "pdfPage": page_no,
                    "chapter": current_chapter,
                    "codes": list(dict.fromkeys(page_codes)),
                    "text": text.strip(),
                }
            )

        appendix_records = records[record_count_before:]
        main_count = sum(1 for item in appendix_records if item["kind"] == "group")
        appendix_stats.append(
            {
                "id": appendix,
                "title": appendix_title,
                "filename": str(filename).replace('\\', '/'),
                "officialUrl": OFFICIAL_URLS.get(appendix, ""),
                "pages": len(doc),
                "records": len(appendix_records),
                "groups": main_count,
                "sourceOccurrences": sum(occurrence_counts.values()),
                "duplicateSourceCodes": sum(1 for count in occurrence_counts.values() if count > 1),
                "sha256": sha256_file(pdf_path),
                "bytes": pdf_path.stat().st_size,
            }
        )
        doc.close()

    kind_counts = Counter(item["kind"] for item in records)
    return {
        "meta": {
            "title": "Tra cứu định mức theo 38/2026/TT-BXD và Công văn 9947/BXD-VPB",
            "source": "08 phụ lục I-VIII của Thông tư 38/2026/TT-BXD, sử dụng bản phụ lục thay thế theo Công văn 9947/BXD-VPB ngày 29/06/2026",
            "datasetStatus": "tt38_2026_replaced_by_cv9947",
            "legalDocument": "38/2026/TT-BXD",
            "legalDocumentDate": "2026-06-26",
            "replacementDocument": "9947/BXD-VPB",
            "replacementDocumentDate": "2026-06-29",
            "effectiveDate": "2026-07-01",
            "legalNotice": "Bộ dữ liệu được rebuild sạch từ 08 phụ lục I-VIII của Thông tư 38/2026/TT-BXD theo các bản phụ lục thay thế tại Công văn 9947/BXD-VPB ngày 29/06/2026; không sử dụng dữ liệu 36/VBHN-BXD làm đầu vào.",
            "generatedAt": datetime.now(timezone.utc).isoformat(),
            "recordCount": len(records),
            "pageCount": len(pages),
            "groupCount": kind_counts.get("group", 0),
            "detailCount": kind_counts.get("detail", 0),
            "tableRecordCount": kind_counts.get("table", 0),
            "sourceOccurrenceCount": sum(len(record.get("sourceOccurrences", [])) for record in records),
            "duplicateSourceCodeCount": sum(1 for record in records if len(record.get("sourceOccurrences", [])) > 1),
            "appendices": appendix_stats,
        },
        "records": records,
        "pages": pages,
    }


if __name__ == "__main__":
    payload = build()
    output = DATA_DIR / "norms.json"
    atomic_write_json(output, payload)
    print(f"Wrote {output}")
    print(json.dumps(payload["meta"], ensure_ascii=True, indent=2))
