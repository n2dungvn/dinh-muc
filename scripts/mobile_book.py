"""Zero-JS mobile catalogue: no virtual keyboard, no broken #anchor links."""
from __future__ import annotations

from collections import Counter, defaultdict
from html import escape
import re
import unicodedata

APPENDICES = [
    ("Khảo sát xây dựng", "CA – CK"),
    ("Xây dựng công trình", "AA – AN · C5 – C7 · E – H"),
    ("Lắp đặt hệ thống kỹ thuật", "BA – BD"),
    ("Lắp đặt máy và thiết bị", "MA – MS"),
    ("Thí nghiệm chuyên ngành", "DA – DC"),
    ("Sửa chữa và bảo dưỡng", "SA · SB · SE · SF"),
    ("Vật liệu xây dựng", "11 – 17"),
    ("Quản lý dự án và tư vấn", "Bảng 1.1 – 2.26 và bảng chữ"),
]
MIXES = {
    "C5": "Cấp phối PCB30",
    "C6": "Cấp phối PCB40 và PC40",
    "C7": "Cấp phối PCB40 và xỉ S95",
    "E – H": "Bê tông đặc biệt",
}

TOPICS = [
    ("Điểm mới TT85 (Cọc RAS, cát nghiền, hầm…)", lambda rs, m: m == "new"),
    ("Đào, đắp đất đá", lambda rs, m: any(k in _t(rs) for k in ("dao dat", "dap dat", "dao da", "pha da"))),
    ("Cọc (đóng, ép, khoan nhồi, RAS)", lambda rs, m: any(k in _t(rs) for k in ("coc ", "ep coc", "dong coc", "khoan nhoi", "ras"))),
    ("Bê tông & vữa bê tông", lambda rs, m: "be tong" in _t(rs)),
    ("Cốt thép", lambda rs, m: "cot thep" in _t(rs)),
    ("Ván khuôn & giàn giáo", lambda rs, m: any(k in _t(rs) for k in ("van khuon", "gian giao", "dan giao"))),
    ("Xây tường, gạch, đá", lambda rs, m: any(k in _t(rs) for k in ("xay tuong", "xay gach", "xay da", "xay mong"))),
    ("Trát, láng, ốp, lát, sơn", lambda rs, m: any(k in _t(rs) for k in ("trat ", "lang ", "op ", "lat ", "son "))),
    ("Kết cấu thép & dầm cầu", lambda rs, m: any(k in _t(rs) for k in ("ket cau thep", "dam cau", "lao lap dam"))),
    ("Mặt đường & giao thông", lambda rs, m: any(k in _t(rs) for k in ("mat duong", "be tong nhua", "cap phoi da dam", "duong sat"))),
    ("Đường ống & cấp thoát nước", lambda rs, m: any(k in _t(rs) for k in ("duong ong", "lap dat ong", "cap nuoc", "thoat nuoc"))),
    ("Điện, cáp & chiếu sáng", lambda rs, m: any(k in _t(rs) for k in ("cap dien", "day dan", "chieu sang", "tu dien", "tram bien ap"))),
    ("Cấp phối vật liệu (PL7)", lambda rs, m: rs[0]["appendix"] == "PL7"),
    ("Chi phí QLDA & tư vấn (PL8)", lambda rs, m: rs[0]["appendix"] == "PL8"),
    ("Thí nghiệm chuyên ngành (PL5)", lambda rs, m: rs[0]["appendix"] == "PL5"),
    ("Sửa chữa & bảo dưỡng (PL6)", lambda rs, m: rs[0]["appendix"] == "PL6"),
]


def _norm(value: str) -> str:
    s = unicodedata.normalize("NFD", value.lower().replace("đ", "d"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _t(records) -> str:
    return " " + " ".join(_norm(r["title"]) for r in records) + " "


def esc(value) -> str:
    return escape(str(value), quote=False)


def prefix(code: str) -> str:
    if code.startswith("Bảng "):
        return "Bảng số" if code[5].isdigit() else "Bảng chữ"
    if "." in code:
        return code.partition(".")[0]
    return code[:2] if code.startswith("C") else "E – H"


def sort_key(code: str) -> str:
    if code.startswith("Bảng "):
        return re.sub(r"\d+", lambda m: m[0].zfill(3), code)
    return code


def code_range(codes: list[str]) -> str:
    lo, hi = min(codes, key=sort_key), max(codes, key=sort_key)
    return esc(lo) if lo == hi else f"{esc(lo)} – {esc(hi)}"


def key_is_special(records) -> bool:
    return all(r["code"] in {"E0000", "F0000", "G0000", "H0000"} for r in records)


def page_text(page) -> str:
    text = re.sub(r"[ \t]*\n[ \t\n]*", "\n", page["text"].strip())
    if page.get("id") == "PL4-p109":
        text = re.sub(r"≤ 150\b", "≤ 15°", text).replace("> 150 đến 900", "> 15° đến 90°")
    return text


def note_html(key: str, note: dict) -> str:
    return (
        f'<details class="mb-note"><summary>{esc(key)} · {esc(note["title"])}</summary>'
        f'<p>TT85 · Trang {note["page"]}</p><div>{esc(note["text"])}</div></details>'
    )


def render_table(table: dict, records: list[dict]) -> str:
    headings = defaultdict(list)
    for r in records:
        if r.get("sourceTableId") == table["id"] and "sourceColumnIndex" in r:
            headings[r["sourceColumnIndex"]].append(r["code"])
    rows = table["rows"]
    if not rows:
        return ""
    html = ['<div class="mb-tx"><table>']
    for i, row in enumerate(rows):
        if i == table["headerRows"] and headings and not table.get("type"):
            html.append(
                '<tr class="mb-bc">'
                + "".join(
                    "<th>" + ("Mã theo cột" if j == 0 else "\n".join(esc(c) for c in headings[j])) + "</th>"
                    for j in range(len(row))
                )
                + "</tr>"
            )
        tag = "th" if i < table["headerRows"] else "td"
        html.append(
            "<tr>"
            + "".join(
                f"<{tag}>{esc(' '.join(cell.split()) if tag == 'th' and not table.get('type') else cell)}</{tag}>"
                for cell in row
            )
            + "</tr>"
        )
    html.append("</table></div>")
    return "".join(html)


def cost_notes(page, pages, records) -> str:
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
    return "".join(
        f'<details class="mb-note src"><summary>Ghi chú · Trang {p["pdfPage"]}</summary>'
        f'<div>{esc(page_text(p))}</div></details>'
        for p in parts
    )


def entry_meta(records, page, tables, edition, changes):
    codes = list(dict.fromkeys(r["code"] for r in records))
    notes = list(dict.fromkeys(key for r in records for key in r.get("noteIds", changes["guidance"].get(r["code"], []))))
    cls = edition + (" changed" if notes or edition == "new" else "")
    title = next((r["title"] for r in records if r["kind"] == "group"), records[0]["title"])
    if len(codes) > 1:
        title = title.split(" — ")[0]
    if edition == "new" and tables and tables[0].get("type") == "mix":
        title = title.split(" · B")[0].split(" (Cát có")[0]
    if edition == "new" and key_is_special(records):
        title = " · ".join(r["title"] for r in records)
    tag = "<em>TT85</em>" if edition == "new" else ('<em class="upd">HD TT85</em>' if notes else "")
    return codes, notes, cls, title, tag


def make_sheet_article(dest: int, records, page, tables, edition, changes, pages) -> str:
    codes, notes, cls, title, tag = entry_meta(records, page, tables, edition, changes)
    number = page["pdfPage"]
    source = "TT85" if edition == "new" else "TT38"
    out = [
        f'<article class="mb-view {cls}" id="v{dest}">',
        f'<div class="mb-vhead"><div class="mb-vcode"><b>{code_range(codes)}</b>{tag}</div>'
        f'<div class="mb-vtitle">{esc(title)}</div>'
        f'<small>{source} · Trang {number} · {esc(records[0]["appendix"])}</small></div>',
    ]
    if len(codes) > 1:
        out.append('<p class="mb-codes">' + " · ".join(esc(c) for c in sorted(codes, key=sort_key)) + "</p>")
    if notes:
        out.extend(note_html(k, changes["notes"][k]) for k in notes)
    warnings = dict.fromkeys(w["message"] for r in records for w in r.get("warnings", []) if w.get("message"))
    for msg in warnings:
        out.append(f'<p class="mb-warn">{esc(msg)}</p>')
    units = re.findall(r"Đơn vị tính\s*:\s*([^\n]+)", unicodedata.normalize("NFC", page["text"]), re.I)
    if tables:
        out.append('<p class="mb-swipe">← Vuốt ngang trong bảng để xem đủ cột →</p>')
    for table in tables:
        matching = [
            r for r in records
            if r.get("sourceTableId") == table["id"] or (r["code"] in table["codes"] and r["kind"] == "table")
        ]
        if matching and (len(tables) > 1 or table.get("type") == "mix"):
            name = matching[0]["title"].split(" — ")[0].split(" · B")[0]
            if not matching[0]["code"].startswith("12.10"):
                out.append(f'<h3>{code_range([r["code"] for r in matching])} · {esc(name)}</h3>')
        unit = table.get("unit")
        if not unit and len(units) == len(page["tables"]):
            unit = units[page["tables"].index(table)]
        if unit:
            out.append(f'<p class="mb-unit">Đơn vị tính: {esc(unit)}</p>')
        out.append(render_table(table, records))
    if edition != "new" or not tables:
        opened = " open" if not tables and not notes else ""
        out.append(
            f'<details class="mb-note src"{opened}><summary>Trang gốc {source} · Trang {number}</summary>'
            f'<div>{esc(page_text(page))}</div></details>'
        )
    if records[0]["appendix"] == "PL8":
        out.append(cost_notes(page, pages, records))
    out.append('<label class="mb-back-bottom" for="e_none">← Quay lại danh sách</label></article>')
    return "".join(out)


def entry_row_label(dest: int, codes: list[str], cls: str, title: str, tag: str) -> str:
    clipped = title if len(title) <= 95 else title[:95].rsplit(" ", 1)[0] + "…"
    return (
        f'<label class="mb-row {cls}" for="e{dest}">'
        f'<span class="mb-rc"><b>{code_range(codes)}</b>{tag}</span>'
        f'<span class="mb-rt">{esc(clipped)}</span>'
        f'<span class="mb-arr">›</span></label>'
    )


def bucket_title(key: str, items) -> str:
    if key in MIXES:
        return MIXES[key]
    if key.startswith("Bảng"):
        return "Chi phí quản lý dự án và tư vấn" if key == "Bảng số" else "DD1, CN1, CN2, TL1, HTKT1, HTKT2"
    if key == "SE":
        return "Sửa chữa công trình giao thông"
    chapter = Counter(r["chapter"] for item in items for r in item["records"]).most_common(1)[0][0]
    return chapter.partition(" — ")[2].replace("CÔNG TÁC ", "").capitalize() or chapter


def render_bucket(key: str, items: list[dict]) -> tuple[str, bool]:
    items.sort(key=lambda it: sort_key(it["codes"][0]))
    chunks = []
    changed = False
    for start in range(0, len(items), 16):
        sub = items[start : start + 16]
        marked = any("changed" in it["cls"] for it in sub)
        changed |= marked
        rows_html = "".join(it["row"] for it in sub)
        if len(items) > 20:
            bounds = code_range([c for it in sub for c in it["codes"]])
            cls = "changed" if marked else ""
            if all(it["mode"] == "new" for it in sub):
                cls += " new"
            rows_html = f'<details class="mb-range {cls}"><summary>{bounds}</summary>{rows_html}</details>'
        chunks.append(rows_html)
    label = bucket_title(key, items)
    cls = "changed" if changed else ""
    if all(it["mode"] == "new" for it in items):
        cls += " new"
    html = f'<details class="mb-fam {cls}"><summary><b>{esc(key)}</b> {esc(label)}</summary>{"".join(chunks)}</details>'
    return html, changed


def build_mobile_book(data: dict) -> tuple[str, str]:
    """Return (html_fragment, dynamic_picker_css) with zero virtual keyboard and zero #links."""
    original, changes = data["data/index.json"], data["data/tt85.json"]
    revised = {r["code"] for r in changes["records"]}
    old_tables = set(changes["meta"]["replacedTables"])
    groups = defaultdict(list)
    for r in original["records"] + changes["records"]:
        mode = "new" if r.get("tt85") else ("old" if r["code"] in revised else "common")
        groups[(r["appendix"], prefix(r["code"]), r["pageId"], mode)].append(r)

    by_appendix = defaultdict(lambda: defaultdict(list))
    all_entries = []
    radios = ['<input class="mb-r" type="radio" name="ep" id="e_none" checked>']
    picker_css = []
    sheet_articles = []

    for dest, ((app, key, page_id, mode), records) in enumerate(groups.items()):
        source = changes if mode == "new" else data[f"data/details-{app}.json"]
        page = source["pages"][page_id]
        if mode == "new":
            wanted = {t for r in records for t in r.get("tableIds", [])}
            tables = [t for t in page["tables"] if t["id"] in wanted]
        else:
            tables = [t for t in page["tables"] if (t["id"] in old_tables) == (mode == "old")]
        pages = data[f"data/details-{app}.json"]["pages"]
        codes, notes, cls, title, tag = entry_meta(records, page, tables, mode, changes)
        row = entry_row_label(dest, codes, cls, title, tag)
        item = {
            "dest": dest,
            "app": app,
            "key": key,
            "mode": mode,
            "codes": sorted(codes, key=sort_key),
            "records": records,
            "cls": cls,
            "row": row,
        }
        by_appendix[app][key].append(item)
        all_entries.append(item)

        radios.append(f'<input class="mb-r" type="radio" name="ep" id="e{dest}">')
        picker_css.append(f"#e{dest}:checked~.mb-sheet>#v{dest}{{display:block}}")
        sheet_articles.append(make_sheet_article(dest, records, page, tables, mode, changes, pages))

    # Build Tab 1: Appendices catalogue
    vol_parts = []
    for i, (title, prefixes) in enumerate(APPENDICES, 1):
        app = f"PL{i}"
        buckets = [render_bucket(k, items) for k, items in sorted(by_appendix[app].items())]
        flag = "changed" if any(c for _, c in buckets) else ""
        vol_parts.append(f'<details class="mb-vol {flag}"><summary><b>{app}</b>{esc(title)}<small>{esc(prefixes)}</small></summary>')
        if i == 6:
            vol_parts.append(note_html("III.1", changes["notes"]["III.1"]))
        vol_parts.extend(h for h, _ in buckets)
        vol_parts.append("</details>")

    # TT85 rules & notes volume
    transition = page_text(changes["pages"]["TT85-p2"]).split("Nơi nhận")[0].lstrip("2\n ")
    vol_parts.append(
        '<details class="mb-vol upd changed"><summary><b>TT85</b>Quy định &amp; 45 mục sửa đổi'
        "<small>Điều 3 chuyển tiếp · Nội dung sửa đổi, bổ sung</small></summary>"
        f'<details class="mb-note"><summary>Điều 3 · Quy định chuyển tiếp</summary><div>{esc(transition)}</div></details>'
        + "".join(note_html(k, v) for k, v in changes["notes"].items())
        + "</details>"
    )

    # Build Tab 2: Curated Topics (zero virtual keyboard, 1-tap open!)
    topic_parts = []
    for topic_name, predicate in TOPICS:
        matched = [it for it in all_entries if predicate(it["records"], it["mode"])]
        matched.sort(key=lambda it: sort_key(it["codes"][0]))
        if not matched:
            continue
        marked = any("changed" in it["cls"] for it in matched)
        cls = "changed" if marked else ""
        if all(it["mode"] == "new" for it in matched):
            cls += " new"
        topic_parts.append(
            f'<details class="mb-topic {cls}"><summary>{esc(topic_name)}'
            f'<small>{len(matched)} bảng</small></summary>'
            + "".join(it["row"] for it in matched[:120])
            + (f'<p class="mb-more">Còn {len(matched)-120} bảng khác — xem thêm trong tab Phụ lục.</p>' if len(matched) > 120 else "")
            + "</details>"
        )

    html = (
        '<section class="book" aria-label="Tra cứu ngoại tuyến">'
        '<input class="mb-r" type="radio" name="mb_mode" id="mb_merged" checked>'
        '<input class="mb-r" type="radio" name="mb_mode" id="mb_changes">'
        '<input class="mb-r" type="radio" name="mb_mode" id="mb_original">'
        '<input class="mb-r" type="radio" name="mb_tab" id="mb_tab_vol" checked>'
        '<input class="mb-r" type="radio" name="mb_tab" id="mb_tab_top">'
        + "".join(radios)
        + '<div class="mb-browse">'
        '<header class="mb-hd"><small>TT38/2026 · TT85/2026</small><h1>Tra cứu định mức xây dựng</h1></header>'
        '<div class="mb-ed">'
        '<label for="mb_merged">TT38 + TT85</label>'
        '<label for="mb_changes">Chỉ TT85</label>'
        '<label for="mb_original">TT38 gốc</label>'
        "</div>"
        '<div class="mb-banner">TT85 có hiệu lực từ 15/01/2027</div>'
        '<div class="mb-notice">'
        '<b>Chế độ xem tệp không chạy JavaScript:</b> Chạm trực tiếp vào kết quả để mở bảng (đã bỏ bàn phím ảo).'
        '<details><summary>Muốn gõ bàn phím thật của iPhone/Android?</summary>'
        '<p>iPhone (ứng dụng Tệp) và Android (Trình xem HTML) mặc định chặn JavaScript khi mở file HTML trực tiếp. '
        'Để dùng <b>bàn phím thật gõ ra kết quả ngay</b>: trên Android chọn <b>Mở bằng Chrome</b>; '
        'trên iPhone mở bản Web App bằng <b>Safari → Thêm vào MH chính</b> (qua GitHub Pages hoặc chạy <code>Mo_ban_Mobile_tren_dien_thoai.cmd</code> trên máy tính).</p></details>'
        "</div>"
        '<div class="mb-tabs">'
        '<label for="mb_tab_vol">Theo Phụ lục &amp; Đầu mã</label>'
        '<label for="mb_tab_top">Theo Chủ đề nhanh</label>'
        "</div>"
        '<div class="mb-pane mb-pane-vol">' + "".join(vol_parts) + "</div>"
        '<div class="mb-pane mb-pane-top">' + "".join(topic_parts) + "</div>"
        '<footer class="mb-ft">Nguyễn Ngọc Dũng · Phòng QLTK · Khối XD PPP · Sungroup</footer>'
        "</div>"
        '<div class="mb-sheet">'
        '<div class="mb-sbar"><label class="mb-back" for="e_none">← Quay lại danh sách</label><span>Chi tiết định mức</span></div>'
        + "".join(sheet_articles)
        + "</div>"
        "</section>"
    )
    return html, "".join(picker_css)
