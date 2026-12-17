"""Build the TT85 amendment layer. Keep the signed TT38/CV9947 dataset intact."""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "Thông tư 85, sửa đổi, bổ sung Thông 38 về_ĐMXD.pdf"
SHA256 = "40753cdaa7b6936344d140e9d78ac12f0fa59987c640fa30d2e67665c8c5f6c2"
URL = "https://moc.gov.vn/Images/FileVanBan/BXD_85-2026-TT-BXD_30112026.pdf"
OUTPUT = ROOT / "data" / "tt85.json"
# Physical page range, amended TT38 appendix, number of numbered changes.
SECTIONS = {"I": (3, 30, "PL2", 16), "II": (31, 32, "PL4", 3),
            "III": (33, 46, "PL6", 20), "IV": (47, 84, "PL7", 6)}
CHAPTER_III = "CHƯƠNG III — CÔNG TÁC SỬA CHỮA CÔNG TRÌNH GIAO THÔNG"
SYMBOLS = str.maketrans({"\uf0b8": "÷", "\uf03e": ">", "\uf066": "φ"})
CEMENTS = {
    "11.14": "PCB30", "11.15": "PCB40 và PC40", "11.16": "PCB40 và xỉ S95",
    "11.71": "PCB30", "11.72": "PC40 và PCB40", "11.73": "PC50",
    "11.74": "PCB40 và xỉ S95", "11.75": "PC50 và xỉ S95",
    "11.76": "PCB40 và tro bay", "11.77": "PC50 và tro bay",
    "12.101": "PCB30", "12.102": "PC40 và PCB40",
}
# These codes occur in the headings, not in the numeric columns.
PARENTS = {
    "AL.611": ("AL.60000", "Lắp dựng, tháo dỡ dàn giáo"),
    "AL.612": ("AL.60000", "Lắp dựng, tháo dỡ dàn giáo"),
    "SE.472": ("SE.47200", "Lắp tà vẹt"),
    "SE.473": ("SE.47300", "Lắp ray P43"),
}


def clean(value):
    text = (value or "").translate(SYMBOLS).strip()
    # The degree sign is a superscript zero in the two slope rules on PDF p.32.
    text = text.replace("≤ 150 được", "≤ 15° được").replace("> 150 đến 900", "> 15° đến 90°")
    return re.sub(r"(?<=\d)m([23])\b|\bm([23])\b",
                  lambda m: "m" + ("²" if (m[1] or m[2]) == "2" else "³"), text)


def flat(value):
    return " ".join(clean(value).split())


def extract_tables(page):
    return [dict(bbox=t.bbox, rows=t.extract(), cells=[r.cells for r in t.rows])
            for t in page.find_tables().tables]


def outside_tables(page, tables):
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            y = (line["bbox"][1] + line["bbox"][3]) / 2
            if y < 37 or any(t["bbox"][1] < y < t["bbox"][3] for t in tables):
                continue
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text:
                lines.append((y, text))
    return lines


def get_notes(section, first, last, count, prose):
    """Keep every numbered amendment, including non-tabular work and application rules."""
    passages = {}
    for n in range(first, last+1):
        text = flat(" ".join(value for _, value in prose[n]))
        for part in re.split(r"(?<!\S)(?=\d+\. (?:Bổ sung|Sửa đổi|Thay thế))", text):
            start = re.match(r"(\d+)\. (?:Bổ sung|Sửa đổi|Thay thế)", part)
            if start:
                key = f"{section}.{start[1]}"
                assert key not in passages, key
                passages[key] = {"page": n, "text": ""}
            if passages and part.strip():
                passages[key]["text"] += " " + part.strip()
    assert list(passages) == [f"{section}.{i}" for i in range(1, count+1)], passages.keys()
    for key, note in passages.items():
        header, sep, content = note["text"].strip().partition("như sau:")
        assert sep, key
        note["title"] = re.sub(r"^\d+\. ", "", header).strip()
        content = content.strip().removeprefix("“").removesuffix("”.").strip()
        # Omit long lists of mix headings, which are indexed individually below.
        if key in ("IV.2", "IV.4"):
            content = content.split("11.14000-")[0].split("11.71000")[0].strip()
        if key == "I.12":
            content = "Cấp phối bê tông theo cấp cường độ chịu nén, mục 1.4 đến 1.6 (trang 11–27)."
        content = re.sub(r"Đơn vị tính: [^“”]+?(?= Đơn vị tính: )", "", content) if key in ("I.4", "III.7") else content
        note["text"] = re.sub(r" (?=(?:[-+] |II\.\d\. |2\.[1-4]\. |Quy định áp dụng|Thành phần công việc|[a-c]\) |(?:SE\.47|AL\.61)\d{3} ))", "\n", content).strip()
    return passages


def mix_rows(page, source, n):
    """Split vertically merged cells at the y coordinate of each printed code."""
    raw = source["rows"]
    headers = [flat(a or b) for a, b in zip(raw[1], raw[0])]
    first = 2
    if 68 <= n <= 82:
        first = 3
        headers[-2:] = ["Phụ gia (%)", "Loại phụ gia"]
    rows = [headers]
    for idx, row in enumerate(raw[first:], first):
        codes = row[0].splitlines()
        fields = [clean(cell).splitlines() for cell in row]
        fields[1] = [flat(row[1])] * len(codes)
        if n < 68:
            # Empty admixture cells may occur anywhere in a column. Do not zip
            # the nonempty values with the first codes or assume bottom alignment.
            cells = source["cells"][idx]
            ys = [w[1] for w in page.get_text("words", clip=cells[0])]
            assert len(ys) == len(codes), (n, codes, ys)
            aligned = [""] * len(ys)
            for word in page.get_text("words", clip=cells[-1]):
                k = min(range(len(ys)), key=lambda j: abs(ys[j] - word[1]))
                assert abs(ys[k] - word[1]) < 4, (n, codes[k], word)
                aligned[k] = (aligned[k] + " " + word[4]).strip()
            assert " ".join(aligned).split() == flat(row[-1]).split(), (n, row[-1], aligned)
            fields[-1] = aligned
        assert all(len(c) == len(codes) for c in fields), (n, fields)
        rows.extend(map(list, zip(*fields, strict=True)))
    return rows


def work_rows(source):
    """One resource per row, one complete work code per quantity column."""
    raw = source["rows"]
    first = next(i for i, row in enumerate(raw) if "." in (row[0] or ""))
    base = raw[first][0].split()[0]
    title = flat(raw[first][1])
    if base == "SE.511":
        title = "Lắp mới hệ mặt cầu và tháo dỡ hệ mặt cầu cũ"
    elif base == "SE.512":
        title = "Di chuyển, nâng hạ dầm cầu thép, chiều dài dầm ≤ 30m"
    labels = []
    for c in range(4, len(raw[0])):
        parts = []
        for row in raw[:first]:
            label = flat(row[c])
            if not label and not (base == "SE.453" and c == 7):
                label = next((flat(v) for v in reversed(row[4:c]) if v), "")
            if label and label != "Số lượng":
                parts.append(label)
        labels.append(" · ".join(parts))
    codes = [base + suffix for suffix in raw[-1][4:]]
    assert all(re.fullmatch(r"[A-Z]{2}\.\d{5}", code) for code in codes)
    rows = [["Thành phần hao phí", "Đơn vị", *[
        code + ("\n" + label if label else "") for code, label in zip(codes, labels, strict=True)
    ]]]
    if len(raw[first:-1]) > 1:
        rows.extend([[flat(v) for v in row[2:]] for row in raw[first:-1]])
    else:
        # Wrapped descriptions in three tables are continuations, not resources.
        text = clean(raw[first][2]).replace("120\ntấn", "120 tấn").replace(
            '12" x\n250mm', '12" x 250mm').replace("tín\nhiệu", "tín hiệu")
        columns = [clean(v).splitlines() for v in raw[first][3:]]
        values = list(zip(*columns, strict=True))
        for name in text.splitlines():
            heading = name in ("Vật liệu", "Nhân công", "Máy thi công")
            rows.append([name, *([""] * len(columns) if heading else values.pop(0))])
        assert not values, base
    assert all(len(r) == len(rows[0]) for r in rows)
    return base, title, codes, labels, rows


def build():
    assert hashlib.sha256(PDF.read_bytes()).hexdigest() == SHA256, "Check the TT85 source file"
    original = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["records"]
    chapters = {r["chapterKey"]: r["chapter"] for r in original if r.get("chapterKey")}
    chapters["PL6:3"] = CHAPTER_III
    old = {r["code"]: r for r in original}
    doc = fitz.open(PDF)
    assert len(doc) == 84
    pages, sources, prose, notes = {}, {}, {}, {}
    for n, page in enumerate(doc, 1):
        sources[n] = extract_tables(page) if n >= 3 else []
        prose[n] = outside_tables(page, sources[n])
        pages[f"TT85-p{n}"] = dict(pdfPage=n, text=clean(page.get_text()), tables=[])
    for section, (first, last, _, count) in SECTIONS.items():
        notes.update(get_notes(section, first, last, count, prose))

    amended, guidance = {}, defaultdict(list)
    def add(code, title, chapter, n, note, table=None, parent=None, row=None, column=None, base=None):
        kind = "detail" if row is not None or column is not None else "group"
        if code not in amended:
            amended[code] = dict(id="TT85-" + code, code=code, title=title, kind=kind,
                chapter=chapters[chapter], appendix=chapter.split(":")[0], chapterKey=chapter,
                chapterOrdinal=int(chapter.split(":")[1]), pdfPage=n, pageId=f"TT85-p{n}",
                parentCode=parent, tt85=True, change="revised" if code in old else "new",
                hasPageTables=bool(table), hasExactTableRow=kind == "detail", noteIds=[note])
        rec = amended[code]
        if table:
            rec.setdefault("tableIds", []).append(table["id"])
            table["codes"].append(code)
        if kind == "detail":
            assert len(rec["tableIds"]) == 1, (code, n)
            rec["sourceTableId"] = table["id"]
            if row is not None:
                rec["sourceRowIndex"] = row
            else:
                rec.update(sourceColumnIndex=column, baseCode=base, variantSuffix=code[len(base):])
        return rec

    slopes = {}
    for n, lines in prose.items():
        for _, line in lines:
            for match in re.finditer(r"(1\.[456]\.\d\.|11\.\d{3}00)\s*(Độ (?:sụt|xòe).*?cm)", line):
                slopes[match[1]] = match[2]
    for n, tables in sources.items():
        for number, source in enumerate(tables, 1):
            table = dict(id=f"TT85-p{n}-t{number}", headerRows=1, codes=[])
            pages[f"TT85-p{n}"]["tables"].append(table)
            if 11 <= n <= 27 or n >= 49:
                table["rows"] = rows = mix_rows(doc[n-1], source, n)
                table["type"] = "mix"
                table["unit"] = "1 m³ vữa" if n >= 83 else "1 m³ vữa bê tông"
                code = rows[1][0]
                if n <= 27:
                    chapter, note = "PL2:6", "I.12"
                    family = "11.1" + str(int(code[1])-1)
                    level = f"1.{family[-1]}.{code[3] if family == '11.16' else code[2]}."
                    parent = None
                elif n <= 82:
                    chapter, note = "PL7:1", "IV.2" if n < 68 else "IV.4"
                    family, level = code[:5], code[:6] + "00"
                    parent = level
                else:
                    chapter, note = "PL7:2", "IV.5" if n == 83 else "IV.6"
                    family, level, parent = code[:6], None, code[:6]+"00"
                cement = CEMENTS[family]
                if n <= 82:
                    mix = "Cấp phối vữa bê tông " + ("cát nghiền " if family.startswith("11.7") else "") + cement
                    label = mix + " · " + slopes[level]
                    if parent:
                        add(family+"000", mix, chapter, n, note, table)
                        add(parent, label, chapter, n, note, table, family+"000")
                    for i, r in enumerate(rows[1:], 1):
                        size = re.split(r" [\[(]", r[1])[0]
                        title = f"{label} · {r[2]} · {size}"
                        add(r[0], title, chapter, n, note, table, parent, row=i)
                else:
                    for i, r in enumerate(rows[1:], 1):
                        add(r[0], f"{r[1]} · {cement} · Mác {r[2]}", chapter, n, note, table, parent, row=i)
                continue

            base, title, codes, labels, rows = work_rows(source)
            unit_lines = [text for y, text in prose[n] if y < source["bbox"][1] and "Đơn vị tính:" in text]
            unit = flat(unit_lines[-1].split("Đơn vị tính:")[-1])
            assert unit, (n, base)
            table.update(rows=rows, unit=unit, type="work")
            chapter = {"AC":"PL2:3", "AD":"PL2:4", "AF":"PL2:6", "AL":"PL2:11",
                       "ML":"PL4:11", "MO":"PL4:14", "SE":"PL6:3"}[base[:2]]
            heading = base + "00"
            if base in ("SE.444", "SE.471", "SE.472", "SE.473"):
                heading = codes[0][:-1]+"0"
            if base in ("AD.344", "AF.884", "SE.5311"):
                heading = codes[0]
            main = PARENTS.get(base, (heading, title))[0]
            note = next(k for k, v in notes.items() if v["text"].startswith(main + " "))
            if base in PARENTS:
                add(main, PARENTS[base][1], chapter, n, note, table)
            if heading not in codes:
                add(heading, title, chapter, n, note, table, main)
            if base in old and base != "SE.444":
                add(base, title, chapter, n, note, table, heading)
            for i, (code, label) in enumerate(zip(codes, labels, strict=True)):
                item_title = title + (" — " + label if label else "")
                if base in ("SE.511", "SE.512"):
                    item_title = label + (" thép, chiều dài dầm ≤ 30m" if base == "SE.512" else "")
                add(code, item_title, chapter, n, note, table, heading if heading != code else None,
                    column=i+2, base=base)

    for code, title, n in [("E0000", "Bê tông chống thấm nước", 27), ("F0000", "Bê tông cát mịn", 28),
                           ("G0000", "Bê tông chịu uốn", 28), ("H0000", "Bê tông không co ngót", 28)]:
        add(code, title, "PL2:6", n, "I.13")
    # Text-only changes must retain the original tables and the original PDF link.
    for r in original:
        code = r["code"]
        for prefix, note in {"AC.124":"I.2", "AF.25":"I.8", "AF.35":"I.9",
                             "AG.521":"I.14", "MO.016":"II.3"}.items():
            if code.startswith(prefix):
                guidance[code].append(note)
        if code in {"AB.20000", "AB.21000", "AB.24000", "AB.25000", "AB.25100",
                    "AB.27000", "AB.27100", "AB.31000"} or code.startswith(
                        ("AB.2111", "AB.2411", "AB.2510", "AB.2710", "AB.3111")):
            guidance[code].append("I.1")
        if code.startswith("11.1"):
            guidance[code].extend(["IV.1", "IV.3"])
        if code == "11.21000":
            guidance[code].append("IV.3")
    for code, r in amended.items():
        if code.startswith("C") and code[1:].isdigit():
            r["noteIds"].extend(["I.11", "I.13"])
        elif code.startswith(("11.14", "11.15", "11.16")):
            r["noteIds"].append("IV.3")
        assert code not in old or old[code]["appendix"] == r["appendix"]
    replaced_tables = sorted({r["sourceTableId"] for r in original
                              if r["code"] in amended and r.get("sourceTableId")})
    meta = dict(number="85/2026/TT-BXD", issued="2026-11-30", effective="2027-01-15",
                replacedTables=replaced_tables,
                officialUrl=URL, filename=PDF.name, sha256=SHA256, chapterIII=CHAPTER_III,
                pageCount=len(pages), tableCount=sum(map(len, sources.values())),
                sections={s: v[2] for s, v in SECTIONS.items()})
    assert meta["tableCount"] == 114
    return dict(meta=meta, records=list(amended.values()), guidance=guidance, notes=notes, pages=pages)


if __name__ == "__main__":
    result = build()
    OUTPUT.write_bytes(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
    print(f"Wrote {OUTPUT.name}: {len(result['records'])} codes, {len(result['notes'])} amendments")
