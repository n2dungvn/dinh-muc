"""Make the full codes searchable next to the original PDF tables, without JS."""
from __future__ import annotations

from collections import defaultdict
from io import BytesIO
import json
import os
from pathlib import Path
import re
import unicodedata

import fitz
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/pdf/Tra_cuu_TT85.pdf'
NAVY, BLUE, TEAL = '#103459', '#104F87', '#006B60'
MUTED, PALE = '#48627A', '#EEF5FA'
NAMES = ['Khảo sát xây dựng', 'Xây dựng công trình', 'Lắp đặt hệ thống kỹ thuật',
         'Lắp đặt máy và thiết bị công nghệ', 'Thí nghiệm chuyên ngành',
         'Sửa chữa và bảo dưỡng', 'Vật liệu xây dựng', 'Quản lý dự án và tư vấn']


def data(name):
    return json.loads((ROOT / 'data' / name).read_text(encoding='utf-8-sig'))


def refs():
    """TT38 source page -> (TT85 source page, scope of amendment)."""
    changes = {
        'PL2-p119': (3, 'AC.12400 · Thành phần công việc'),
        'PL2-p120': (3, 'AC.12400 · Thành phần công việc'),
        'PL2-p350': (8, 'AF.25000 · Hao hụt vữa bê tông'),
        'PL2-p359': (8, 'AF.35000 · Hao hụt vữa bê tông'),
        'PL2-p470': (9, 'AF.88410 · Đơn vị máy khác đổi thành %'),
        'PL2-p485': (10, 'Thuyết minh cấp phối vữa bê tông'),
        'PL2-p503': (27, 'Thay quy định bê tông đặc biệt'),
        'PL2-p534': (29, 'AG.52100 · Quy định lao lắp dầm'),
        'PL2-p645': (29, 'AL.19300 · Hao phí vật liệu'),
        'PL2-p682': (30, 'AL.60000 · Nhóm nhân công dàn giáo'),
        'PL4-p87': (31, 'ML.03201 đến ML.03203 · Nhóm nhân công'),
        'PL4-p108': (32, 'MO.01500 · Nhóm nhân công và độ dốc ống'),
        'PL4-p109': (32, 'MO.01600 · Quy định độ dốc ống'),
        'PL6-p158': (34, 'SE.35300 · Thay tủ điều khiển'),
        'PL6-p159': (35, 'SE.35400 · Thay vỏ tủ điều khiển'),
        'PL7-p4': (47, 'Thuyết minh cấp phối vữa bê tông'),
        'PL7-p22': (65, 'Thay quy định II.1 đến II.4'),
        'PL7-p23': (66, 'Thay quy định II.4 · Bê tông không co ngót'),
    }
    return changes


def normalize(value):
    return unicodedata.normalize('NFC', ' '.join(value.split())).translate(
        str.maketrans({'\uf03e': '>', '\uf0b8':'÷', '\uf066':'φ', '\uf0a3':'≤', '\uf0b3':'≥'}))


def lines(items, width, face, size, sep='   '):
    line = ''
    for item in items:
        candidate = line + sep + item if line else item
        if line and pdfmetrics.stringWidth(candidate, face, size) > width:
            yield line
            line = item
        else:
            line = candidate
    if line:
        yield line


def main():
    windows = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for face, win, linux in [('R','arial.ttf','DejaVuSans.ttf'), ('B','arialbd.ttf','DejaVuSans-Bold.ttf')]:
        font = windows / win
        if not font.exists():
            font = Path('/usr/share/fonts/truetype/dejavu') / linux
        pdfmetrics.registerFont(TTFont(face, str(font)))
    base, update = data('index.json'), data('tt85.json')
    sources = {'TT85': fitz.open(ROOT / update['meta']['filename'])}
    for a in base['meta']['appendices']:
        sources[a['id']] = fitz.open(ROOT / a['filename'])
    pages = [(k, i) for k, doc in sources.items() for i in range(1, len(doc)+1)]
    assert len(pages) == 1973
    numbered = {f'{k}-p{i}': n for n, (k, i) in enumerate(pages, 2)}
    by_page = defaultdict(list)
    revised = {r['code'] for r in update['records']}
    for r in update['records'] + base['records']:
        if r.get('tt85') or r['code'] not in revised:
            by_page[r['pageId']].append(r)
    changes = refs()
    for key, items in by_page.items():
        ids = {x for r in items for x in update['guidance'].get(r['code'], [])}
        if 'I.1' in ids:
            changes[key] = (3, 'Đào đất · Gầu nhỏ hơn 0,4 m³')
        if 'IV.1' in ids:
            changes[key] = (47, 'Cấp phối theo mác · Xem thêm TT85 tr. 65–66')
    for i in range(2, 183):
        key = f'PL6-p{i}'
        if i <= 3 or any(r['chapterKey'] == 'PL6:3' for r in by_page[key]):
            changes.setdefault(key, (33, 'Sửa chữa trong hầm đường sắt đang khai thác'))

    buffer = BytesIO()
    c = Canvas(buffer, pagesize=(480, 780), pageCompression=1, invariant=1)
    c.setTitle('Tra cứu định mức xây dựng • TT38 và TT85/2026/TT-BXD')
    c.setAuthor('Bộ tra cứu định mức xây dựng')
    def bar(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, y, w, h, fill=1, stroke=0)
    def text(x, y, value, size=12, face='R', color=NAVY, right=False):
        c.setFillColor(HexColor(color))
        c.setFont(face, size)
        (c.drawRightString if right else c.drawString)(x, y, value)
    def link(name, x, y, w, h):
        c.linkRect('', name, (x,y,x+w,y+h), relative=0, thickness=0)

    c.bookmarkPage('start')
    c.addOutlineEntry('Tra cứu định mức xây dựng', 'start')
    bar(0,652,480,128,NAVY)
    text(24,745,'BỘ XÂY DỰNG    /    TT38 VÀ TT85 NĂM 2026',11,'B','#AAE8DC')
    text(24,705,'Tra cứu định mức xây dựng',29,'B','#FFFFFF')
    text(24,674,'15.143 mã và bảng   ·   8 phụ lục   ·   Dùng ngoại tuyến',14,'R','#E4F2FF')
    text(24,615,'Chạm kính lúp, gõ mã đầy đủ hoặc tên công tác.',17,'B')
    text(24,587,'Mã ghép từ hàng và cột nằm trong dải màu xanh trên bảng.',14)
    text(24,565,'Khi có dải màu cam, chạm để mở phần sửa đổi của TT85.',14)
    text(24,522,'MỤC LỤC',11,'B',MUTED)
    text(456,522,'TRANG',11,'B',MUTED,True)
    for i, (key,title) in enumerate(zip(sources, ['Thông tư 85 và 4 phụ lục sửa đổi'] + NAMES)):
        y = 472 - i*45
        bar(20,y,440,40, '#E2F5F1' if not i else PALE)
        text(30,y+14,key,13,'B',TEAL if not i else BLUE)
        text(90,y+14,title,14,'B')
        text(445,y+14,str(numbered[key+'-p1']),14,'B',BLUE,True)
        link(key+'-p1',20,y,440,40)
    text(24,78,'TT85 có hiệu lực từ 15/01/2027. Xem Điều 3 về chuyển tiếp.',13,'B',TEAL)
    text(24,52,'Bản tra cứu giữ các trang gốc TT38 theo CV 9947 để đối chiếu.',13)
    text(24,31,'Các số trang trong dải đầu trang dùng cho tệp tra cứu này.',12,'R',MUTED)
    link('TT85-p2',20,70,440,25)
    c.showPage()
    boxes = []
    for pos, (section,n) in enumerate(pages,2):
        key = f'{section}-p{n}'
        orig = sources[section][n-1]
        w,h = orig.rect.width, orig.rect.height
        records = by_page[key]
        codes = sorted({r['code'] for r in records})
        titles = list(dict.fromkeys(normalize(r['title'].split(' — ')[0].split(' · ')[0]) for r in records))
        # Avoid repeating a complete paragraph above a page of tabulated data.
        headings = list(lines('   /   '.join(titles).split(),w-40,'R',11,' '))[:2]
        code_lines = list(lines(codes,w-40,'B',12))
        notice = changes.get(key)
        top = 30 + 15*len(headings) + (18*len(code_lines)+10 if codes else 0) + (32 if notice else 0)
        H = h + top
        boxes.append(fitz.Rect(0,top,w,H))
        c.setPageSize((w,H))
        c.bookmarkPage(key)
        if n == 1:
            title = 'TT85 · Sửa đổi và bổ sung' if section == 'TT85' else section + ' · ' + NAMES[int(section[2:])-1]
            c.addOutlineEntry(title,key)
        if section == 'TT85' and n in (3,31,33,47):
            c.addOutlineEntry({3:'I · Xây dựng',31:'II · Máy và thiết bị',33:'III · Sửa chữa',47:'IV · Vật liệu'}[n],key,level=1)
        bar(0,H-30,w,30,TEAL if section == 'TT85' else NAVY)
        tag = 'TT85' if section == 'TT85' else 'TT38  /  '+section
        text(18,H-20,f'{tag}    ·    Trang nguồn {n}',12,'B','#FFFFFF')
        text(w-18,H-20,f'Mục lục     /     {pos:,}'.replace(',','.'),12,'B','#FFFFFF',True)
        link('start',w-168,H-30,168,30)
        y=H-30
        for line in headings:
            text(18,y-12,line,11)
            y-=15
        if codes:
            bar(0,y-18*len(code_lines)-10,w,18*len(code_lines)+10,PALE)
            y-=5
            for line in code_lines:
                text(18,y-13,line,12,'B',BLUE)
                y-=18
            y-=5
        if notice:
            dest, subject=notice
            bar(0,y-32,w,32,'#FFF0D4')
            text(18,y-21,subject,12,'B','#794000')
            text(w-18,y-21,f'Xem TT85  >  tr. {dest+1}',12,'B','#794000',True)
            link(f'TT85-p{dest}',0,y-32,w,32)
        c.showPage()
    c.save()
    doc=fitz.open(stream=buffer.getvalue(),filetype='pdf')
    for i, (section,n) in enumerate(pages,1):
        doc[i].show_pdf_page(boxes[i-1], sources[section], n-1)
    OUT.parent.mkdir(exist_ok=True, parents=True)
    tmp=OUT.with_suffix('.tmp.pdf')
    doc.save(tmp,deflate=True,garbage=3)
    doc.close()
    with fitz.open(tmp) as checked:
        assert len(checked)==1974 and len(checked[0].get_links())==10
        for key, rows in by_page.items():
            page=checked[numbered[key]-1]
            content=page.get_text(clip=fitz.Rect(0,0,page.rect.width,boxes[numbered[key]-2].y0))
            for r in rows:
                assert r['code'] in content, (key,r['code'])
    os.replace(tmp,OUT)
    print(f'{OUT.name}: {len(pages)+1} pages, {OUT.stat().st_size:,} bytes')


if __name__=='__main__':
    main()
