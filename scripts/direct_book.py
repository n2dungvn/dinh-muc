"""A touch-operated HTML catalogue for file previews that cannot execute JS."""
from __future__ import annotations

from collections import Counter, defaultdict
from html import escape
import re
import unicodedata

if __package__:
    from .direct_search import finder
else:
    from direct_search import finder


APPENDICES = [
    ("Khảo sát", "CA – CK"),
    ("Xây dựng công trình", "AA – AN · C5 – C7 · E – H"),
    ("Lắp đặt hệ thống kỹ thuật", "BA – BD"),
    ("Lắp đặt máy và thiết bị", "MA – MS"),
    ("Thí nghiệm chuyên ngành", "DA – DC"),
    ("Sửa chữa và bảo dưỡng", "SA · SB · SE · SF"),
    ("Vật liệu xây dựng", "11 – 17"),
    ("Quản lý dự án và tư vấn", "Bảng 1.1 – 2.26 và bảng chữ"),
]
MIXES = {"C5": "Cấp phối PCB30", "C6": "Cấp phối PCB40 và PC40",
         "C7": "Cấp phối PCB40 và xỉ S95", "E – H": "Bê tông đặc biệt"}


def esc(value):
    return escape(str(value), quote=False)


def prefix(code):
    if code.startswith("Bảng "):
        return "Bảng số" if code[5].isdigit() else "Bảng chữ"
    if "." in code:
        return code.partition(".")[0]
    return code[:2] if code.startswith("C") else "E – H"


def sort_key(code):
    if code.startswith("Bảng "):
        return re.sub(r"\d+", lambda m: m[0].zfill(3), code)
    return code


def code_range(codes):
    lo, hi = min(codes, key=sort_key), max(codes, key=sort_key)
    return esc(lo) if lo == hi else f"{esc(lo)} – {esc(hi)}"


def note_html(key, note):
    return (f'<details class="bn"><summary>{key} · {esc(note["title"])}</summary>'
            f'<p>TT85 · Trang {note["page"]}</p><div>{esc(note["text"])}</div></details>')


def render_table(table, records):
    """Keep the same column and row positions as the interactive tables."""
    headings = defaultdict(list)
    for r in records:
        if r.get("sourceTableId") == table["id"] and "sourceColumnIndex" in r:
            headings[r["sourceColumnIndex"]].append(r["code"])
    rows = table["rows"]
    if not rows:
        return ""
    html = ['<div class="bx"><table>']
    for i, row in enumerate(rows):
        if i == table["headerRows"] and headings and not table.get("type"):
            # A variant is located by BOTH its printed base row and its column.
            html.append('<tr class="bc">' + "".join(
                '<th>' + ('Mã theo cột' if j == 0 else '\n'.join(esc(c) for c in headings[j])) + '</th>'
                for j in range(len(row))) + '</tr>')
        tag = "th" if i < table["headerRows"] else "td"
        # Embedded newlines in old data align each resource, unit and quantity.
        html.append("<tr>" + "".join(
            f"<{tag}>{esc(' '.join(cell.split()) if tag == 'th' and not table.get('type') else cell)}</{tag}>"
            for cell in row) + "</tr>")
    html.append('</table></div>')
    return "".join(html)


def page_text(page):
    text = re.sub(r"[ \t]*\n[ \t\n]*", "\n", page["text"].strip())
    if page.get("id") == "PL4-p109":
        text = re.sub(r"≤ 150\b", "≤ 15°", text).replace("> 150 đến 900", "> 15° đến 90°")
    return text


def cost_notes(page, pages, records):
    n = page["pdfPage"]
    parts = []
    for j in (n - 2, n - 1):
        prev = pages.get(f"PL8-p{j}")
        if prev and any(r["code"].lower() in prev["text"].lower() for r in records):
            parts.append(prev)
    for j in range(n + 1, len(pages) + 1):
        item = pages[f"PL8-p{j}"]
        if any(re.match(r"Bảng \d+\.", c) for t in item["tables"] for c in t["codes"]):
            break
        parts.append(item)
    return "".join(f'<details class="bn source"><summary>Ghi chú · Trang {p["pdfPage"]}</summary>'
                   f'<div>{esc(page_text(p))}</div></details>' for p in parts)


def make_leaf(records, page, tables, edition, changes, pages, destination):
    codes = list(dict.fromkeys(r["code"] for r in records))
    number = page["pdfPage"]
    source = "TT85" if edition == "new" else "TT38"
    notes = list(dict.fromkeys(key for r in records
                     for key in r.get("noteIds", changes["guidance"].get(r["code"], []))))
    cls = edition + (" changed" if notes or edition == "new" else "")
    title = next((r["title"] for r in records if r["kind"] == "group"), records[0]["title"])
    if len(codes) > 1:
        title = title.split(" — ")[0]
    if edition == "new" and tables and tables[0].get("type") == "mix":
        title = title.split(" · B")[0].split(" (Cát có")[0]
    if edition == "new" and key_is_special(records):
        title = " · ".join(r["title"] for r in records)
    tag = '<em>TT85</em>' if edition == "new" else ('<em class="update">Hướng dẫn TT85</em>' if notes else '')
    # Chat previews can discard fragment navigation entirely. A native label
    # selects a radio just like the search keyboard. Keep the corresponding
    # panel outside all collapsed details and scrolling result containers.
    heading = f'<b>{code_range(codes)}</b>{tag}<span>{esc(title)}</span>'
    trigger = f'<label class="entry {cls}" for="entry{destination}">{heading}</label>'
    result = [f'<input class="pick" type="radio" id="entry{destination}" name="opened-page">',
              f'<section class="sheet {cls}" aria-label="Chi tiết định mức">',
              f'<div class="sheet-bar"><label for="close-sheet">‹ Quay lại</label>'
              f'<small>{records[0]["appendix"]} · {source} · Trang {number}</small></div>',
              f'<div class="inside"><div class="sheet-title">{heading}</div>']
    if len(codes) > 1:
        result.append('<p class="code-list">' + " · ".join(esc(c) for c in sorted(codes, key=sort_key)) + "</p>")
    if notes:
        result.extend(note_html(k, changes["notes"][k]) for k in notes)
    warnings = dict.fromkeys(w["message"] for r in records for w in r.get("warnings", []) if w.get("message"))
    for message in warnings:
        result.append(f'<p class="caution">{esc(message)}</p>')
    units = re.findall(r"Đơn vị tính\s*:\s*([^\n]+)", unicodedata.normalize("NFC", page["text"]), re.I)
    for index, table in enumerate(tables, 1):
        matching = [r for r in records if r.get("sourceTableId") == table["id"]
                    or r["code"] in table["codes"] and r["kind"] == "table"]
        if matching and (len(tables) > 1 or table.get("type") == "mix"):
            name = matching[0]["title"].split(" — ")[0].split(" · B")[0]
            if not matching[0]["code"].startswith("12.10"):
                result.append(f'<h3>{code_range([r["code"] for r in matching])} · {esc(name)}</h3>')
        unit = table.get("unit")
        if not unit and len(units) == len(page["tables"]):
            unit = units[page["tables"].index(table)]
        if unit:
            result.append(f'<p class="unit">Đơn vị tính · {esc(unit)}</p>')
        result.append(render_table(table, records))
    if edition != "new" or not tables:
        opened = " open" if not tables and not notes else ""
        result.append(f'<details class="bn source"{opened}><summary>Trang gốc {source} · {number}</summary>'
                      f'<div>{esc(page_text(page))}</div></details>')
    if records[0]["appendix"] == "PL8":
        result.append(cost_notes(page, pages, records))
    result.append('</div></section>')
    return trigger, "changed" in cls, "".join(result)


def key_is_special(records):
    return all(r["code"] in {"E0000", "F0000", "G0000", "H0000"} for r in records)


def bucket_title(key, items):
    if key in MIXES:
        return MIXES[key]
    if key.startswith("Bảng"):
        return "Chi phí quản lý dự án và tư vấn" if key == "Bảng số" else "DD1, CN1, CN2, TL1, HTKT1, HTKT2"
    if key == "SE":
        return "Sửa chữa công trình giao thông"
    chapter = Counter(r["chapter"] for _, records, *_ in items for r in records).most_common(1)[0][0]
    return chapter.partition(" — ")[2].replace("CÔNG TÁC ", "").capitalize() or chapter


def render_bucket(key, items, changes, pages, panels):
    items.sort(key=lambda item: sort_key(item[0][0]))
    # Split large families into short ranges instead of scrolling hundreds of tables.
    chunks = []
    changed = False
    for start in range(0, len(items), 18):
        sub = items[start:start+18]
        leaves = [make_leaf(rs, page, ts, mode, changes, pages, dest)
                  for _, rs, page, ts, mode, dest in sub]
        marked = any(flag for _, flag, _ in leaves)
        changed |= marked
        body = "".join(html for html, _, _ in leaves)
        panels.extend(panel for _, _, panel in leaves)
        if len(items) > 22:
            bounds = code_range([c for codes, *_ in sub for c in codes])
            cls = "changed" if marked else ""
            if all(mode == "new" for *_, mode, _ in sub):
                cls += " new"
            body = (f'<details class="range {cls}"><summary>{bounds}</summary>'
                    + body + '</details>')
        chunks.append(body)
    label = bucket_title(key, items)
    cls = "changed" if changed else ""
    if all(mode == "new" for *_, mode, _ in items):
        cls += " new"
    return (f'<details class="family {cls}"><summary><b>{key}</b> {esc(label)}</summary>'
            + "".join(chunks) + "</details>"), changed


def catalogue(data):
    original, changes = data["data/index.json"], data["data/tt85.json"]
    revised = {r["code"] for r in changes["records"]}
    old_tables = set(changes["meta"]["replacedTables"])
    groups = defaultdict(list)
    for r in original["records"] + changes["records"]:
        mode = "new" if r.get("tt85") else ("old" if r["code"] in revised else "common")
        groups[r["appendix"], prefix(r["code"]), r["pageId"], mode].append(r)

    # A page is stored once per code family. Tables replaced by TT85 must never
    # leak through another TT38 group that happens to share its source page.
    by_appendix = defaultdict(lambda: defaultdict(list))
    for dest, ((app, key, page_id, mode), records) in enumerate(groups.items()):
        source = changes if mode == "new" else data[f"data/details-{app}.json"]
        page = source["pages"][page_id]
        if mode == "new":
            wanted = {t for r in records for t in r.get("tableIds", [])}
            tables = [t for t in page["tables"] if t["id"] in wanted]
        else:
            tables = [t for t in page["tables"] if (t["id"] in old_tables) == (mode == "old")]
        codes = sorted({r["code"] for r in records}, key=sort_key)
        by_appendix[app][key].append((codes, records, page, tables, mode, dest))

    parts = ['''<section class="book" aria-label="Tra cứu trực tiếp">
<header><small>TT38/2026 · TT85/2026</small><h1>Tra cứu định mức xây dựng</h1></header>
<input type="radio" name="mode" id="merged" checked><input type="radio" name="mode" id="changes"><input type="radio" name="mode" id="original">
<nav><label for="merged">TT38 + TT85</label><label for="changes">Chỉ TT85</label><label for="original">TT38 gốc</label></nav>
<div class="shelf"><p class="update effective">TT85 có hiệu lực từ 15/01/2027</p>
''', finder(groups, changes), '<p class="tip">Hoặc chọn phụ lục và đầu mã để duyệt bảng.</p>']
    panels = ['<input class="pick" type="radio" id="close-sheet" name="opened-page" checked>']
    for i, (title, prefixes) in enumerate(APPENDICES, 1):
        app = f"PL{i}"
        pages = data[f"data/details-{app}.json"]["pages"]
        buckets = [render_bucket(key, items, changes, pages, panels)
                   for key, items in sorted(by_appendix[app].items())]
        flag = "changed" if any(changed for _, changed in buckets) else ""
        parts.append(f'<details class="volume {flag}"><summary><b>{app}</b>{title}<small>{prefixes}</small></summary>')
        if i == 6:
            parts.append(note_html("III.1", changes["notes"]["III.1"]))
        parts.extend(html for html, _ in buckets)
        parts.append("</details>")
    parts.append('<details class="volume update changed"><summary><b>TT85</b>Quy định và hướng dẫn<small>Điều 3 · 45 mục sửa đổi, bổ sung</small></summary>')
    transition = page_text(changes["pages"]["TT85-p2"]).split("Nơi nhận")[0].lstrip("2\n ")
    parts.append(f'<details class="bn"><summary>Điều 3 · Quy định chuyển tiếp</summary><div>{esc(transition)}</div></details>')
    parts.extend(note_html(key, item) for key, item in changes["notes"].items())
    parts.append('</details><footer>Nguyễn Ngọc Dũng · Phòng QLTK · Khối XD PPP · Sungroup</footer>')
    parts.extend(panels)
    parts.append('</div></section>')
    return "".join(parts)
