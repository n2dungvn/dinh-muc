"""Build a local search index operated entirely by native form controls."""
from collections import defaultdict
from html import escape
import re
import unicodedata


ROWS = ("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")
SLOTS = 8


def plain(value):
    value = unicodedata.normalize("NFD", value.upper().replace("đ", "D").replace("Đ", "D"))
    return re.sub("[^A-Z0-9]", "", value)


def positions(value):
    return " ".join(f"x{i}{ch}" for i, ch in enumerate(plain(value)[:SLOTS]))


def visibility(value, start, end):
    # CSS variables for a disallowed character resolve to "none". A matching
    # character falls through to the next position. Resolve on each result,
    # never run a general sibling selector per key against 15,000 results.
    name = plain(value).ljust(SLOTS, "_")
    rule = "block"
    for i in reversed(range(start, end)):
        rule = f"var(--{i}{name[i]},{rule})"
    return f'style="display:{rule}"'


def keyboard():
    inputs, rules, boards = [], [], []
    for i in range(SLOTS):
        inputs.append(f'<input id="blank{i}" type="radio" name="key{i}" checked>')
        board = [f'<div class="kb kb{i}">']
        for line in ROWS:
            board.append('<div>')
            for ch in line:
                key = f"x{i}{ch}"
                inputs.append(f'<input id="{key}" type="radio" name="key{i}" class="filled{i}">')
                disabled = ";".join(f"--{i}{c}:none" for c in "".join(ROWS)+"_" if c != ch)
                rules.append(f'#{key}:checked~.matches{{{disabled}}}'
                             f'#{key}:checked~.query .q{i}::after{{content:"{ch}"}}')
                board.append(f'<label for="{key}">{ch}</label>')
            if i and line == ROWS[-1]:
                board.append(f'<label class="del" for="blank{i-1}" aria-label="Xóa ký tự cuối">⌫</label>')
            board.append('</div>')
        board.append('</div>')
        boards.extend(board)
        prev = f'.filled{i-1}:checked~' if i else ''
        rules.append(f'{prev}#blank{i}:checked~.kb{i}{{display:block}}')
    boards.append(f'<label class="last-del" for="blank{SLOTS-1}">⌫ Xóa ký tự cuối</label>')
    rules.append(f'.filled{SLOTS-1}:checked~.last-del{{display:block}}')
    query = "".join(f'<b class="q{i}"></b>' for i in range(SLOTS))
    return (f'<style>{"".join(rules)}</style>{"".join(inputs)}'
            f'<div class="query"><span>{query}</span><button type="reset">Xóa hết</button></div>'
            + "".join(boards))


def clipped(value, limit=74):
    value = " ".join(value.split())
    return escape(value if len(value) <= limit else value[:limit].rsplit(" ",1)[0] + "…", quote=False)


def finder(groups, changes):
    """Index exact code prefixes and words from every title, grouped by source."""
    codes, terms, labels = defaultdict(list), defaultdict(dict), {}
    phrases = ("bê tông", "đào đất", "ván khuôn", "cốt thép", "cọc khoan", "máy đào",
               "xi măng", "cát nghiền", "đường ống", "lắp đặt", "thí nghiệm",
               "nhân công", "đường sắt", "mặt đường", "phá dỡ", "cấp phối", "tư vấn")
    for i, ((app, family, page, mode), records) in enumerate(groups.items()):
        for record in records:
            code = record['code']
            changed = mode == 'new' or code in changes['guidance']
            kind = mode + (' changed' if changed else '')
            title = unicodedata.normalize("NFC", record["title"])
            search = code.removeprefix("Bảng ")
            codes[plain(search)[:3]].append((search, f'<label class="{kind} {positions(search)}" '
                f'{visibility(search, 3, SLOTS)} for="entry{i}"><b>{escape(code)}</b> {clipped(title)}</label>'))
            words = re.findall(r'[^\W\d_]{2,}', title.lower())
            words.extend(phrase for phrase in phrases if phrase in title.lower())
            for word in words:
                name = plain(word)
                if not name:
                    continue
                labels.setdefault(name, set()).add(word)
                # Several full codes often share one source table. List the
                # destination once for a word, preserving its matching title.
                if i not in terms[name] or changed:
                    terms[name][i] = (kind, code, title)
    items = []
    for name in sorted(terms, key=lambda s:(-len(terms[s]),s)):
        matches = terms[name]
        term = ' / '.join(sorted(labels[name])[:4])
        kinds = {k for k,_,_ in matches.values()}
        kind = 'changed' if any('changed' in k for k in kinds) else ''
        if all(k.startswith('new') for k in kinds):
            kind += ' new'
        if all(k.startswith('old') for k in kinds):
            kind += ' old'
        items.append(f'<details class="term {kind} {positions(name)}" {visibility(name, 0, SLOTS)}>'
                     f'<summary>{escape(term)}</summary>')
        for i, (cls, code, title) in sorted(matches.items(), key=lambda pair:pair[1][1]):
            items.append(f'<label class="{cls}" for="entry{i}"><b>{escape(code)}</b> {clipped(title,55)}</label>')
        items.append('</details>')
    for group, links in sorted(codes.items()):
        items.append(f'<div {visibility(group, 0, 3)}>')
        items.extend(html for _,html in sorted(links))
        items.append('</div>')
    return ('<details class="finder" id="find"><summary>Tìm mã hoặc từ khóa</summary>'
            '<form autocomplete="off"><p>Chạm phím, bỏ dấu và khoảng trắng. Ví dụ AC43210, COC, BETONG.</p>'
            + keyboard() + '<div class="matches">'
            + "".join(items) +
            '</div></form></details>')
