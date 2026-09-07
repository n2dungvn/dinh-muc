from __future__ import annotations

import html
import pathlib
import re
import shutil
import subprocess
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
STANDALONE = ROOT / "Tra_cuu_dinh_muc.html"
PROFILE = ROOT / ".tmp_chrome_smoke"


def find_chrome() -> pathlib.Path | None:
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for candidate in candidates:
        if candidate and pathlib.Path(candidate).exists():
            return pathlib.Path(candidate)
    return None


def text_from_element(dom: str, element_id: str, closing_tag: str = "div") -> str:
    marker = f'id="{element_id}"'
    start = dom.find(marker)
    if start < 0:
        return ""
    end = dom.find(f"</{closing_tag}>", start)
    if end < 0:
        end = min(len(dom), start + 20000)
    fragment = dom[start:end]
    fragment = re.sub(r"<script\b.*?</script>", " ", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<style\b.*?</style>", " ", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return html.unescape(re.sub(r"\s+", " ", fragment)).strip()


def dump_detail(chrome: pathlib.Path, code: str) -> tuple[str, str]:
    shutil.rmtree(PROFILE, ignore_errors=True)
    url = STANDALONE.resolve().as_uri() + "#code=" + urllib.parse.quote_plus(code)
    proc = subprocess.run(
        [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={PROFILE}",
            "--virtual-time-budget=6000",
            "--dump-dom",
            url,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=45,
        check=False,
    )
    dom = proc.stdout.decode("utf-8", "replace")
    meta = text_from_element(dom, "topbarMeta")
    detail = text_from_element(dom, "detailPane", "aside")
    shutil.rmtree(PROFILE, ignore_errors=True)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-1000:]
    assert "8 phụ lục" in meta and "Lỗi nạp dữ liệu" not in meta, meta
    return meta, detail


def main() -> None:
    chrome = find_chrome()
    if chrome is None:
        raise SystemExit("Chrome/Chromium not found; cannot run standalone browser smoke.")

    _meta, detail = dump_detail(chrome, "Bảng 1.1")
    assert "Bảng 1.1" in detail, detail[:500]
    assert "Định mức chi phí quản lý dự án" in detail, detail[:500]
    assert "PL8" in detail, detail[:500]

    _meta, detail = dump_detail(chrome, "CA.11110")
    assert "CA.11110" in detail and "CA.111" in detail, detail[:700]
    assert "Đào không chống độ sâu từ 0m đến 2m" in detail, detail[:700]
    assert "Paraphin" in detail and "0,1" in detail, detail[:1000]
    assert "Mã hàng gốc" in detail and "Hậu tố cột" in detail, detail[:700]

    _meta, detail = dump_detail(chrome, "Bảng DD1")
    assert "Bảng DD1" in detail and "PL8" in detail, detail[:700]

    _meta, detail = dump_detail(chrome, "Bảng 2.7")
    assert "Hướng dẫn / ghi chú liên quan" in detail, detail[:1500]
    assert "55%" in detail and "k = 1,2" in detail, detail[:3000]
    assert "Mở PDF nguồn chính thức" in detail, detail[:1200]

    _meta, detail = dump_detail(chrome, "Bảng 2.9")
    assert "Hướng dẫn / ghi chú liên quan" in detail, detail[:1800]
    assert "≥ 50%" in detail and "Bảng CN2" in detail, detail[:5000]

    _meta, detail = dump_detail(chrome, "AF.61741")
    assert "AF.61741" in detail and "AF.61740" in detail, detail[:1200]
    assert "Cốt thép mái cống hộp" in detail, detail[:1200]

    _meta, detail = dump_detail(chrome, "MS.02110")
    assert "MS.02110" in detail and "MS.021" in detail, detail[:1200]
    assert "Trang PDF 166" in detail, detail[:1600]
    assert "Sử dụng cát" in detail, detail[:1200]

    _meta, detail = dump_detail(chrome, "AC.41111")
    assert "AC.41111" in detail and "AC.4111" in detail, detail[:1200]
    assert "Trang PDF 165" in detail, detail[:1600]

    _meta, detail = dump_detail(chrome, "AB.41441")
    assert "VẬN CHUYỂN ĐẤT" in detail and "Cấp đất" in detail, detail[:1800]
    assert "trong phạm vi" not in detail.split("Bảng định mức", 1)[0].lower(), detail[:1800]

    _meta, detail = dump_detail(chrome, "AD.12211")
    assert "THI CÔNG LỚP MÓNG CÁT MỊN GIA CỐ XI MĂNG" in detail, detail[:1800]
    assert "6%" in detail, detail[:1800]

    _meta, detail = dump_detail(chrome, "CE.12420")
    assert "D = 76 cm" in detail and "D = 34 cm" not in detail.split("Bảng định mức", 1)[0], detail[:1800]

    _meta, detail = dump_detail(chrome, "MS.02120")
    assert "phun bi" in detail.lower(), detail[:1800]
    assert "Sử dụng bi thép" in detail, detail[:1800]

    _meta, detail = dump_detail(chrome, "SB.34120")
    assert "15x20x40" in detail and "Chiều dày 15cm" in detail, detail[:1800]

    _meta, detail = dump_detail(chrome, "AE.11410")
    assert "Xây mố" in detail and "AE.11500" not in detail.split("Bảng định mức", 1)[0], detail[:1800]
    assert "≤ 2" in detail, detail[:1800]

    _meta, detail = dump_detail(chrome, "AC.21121")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "dưới nước" in heading and "trên cạn" not in heading, detail[:2200]
    assert "≤550 mm" in detail or "≤ 550 mm" in detail, detail[:2200]

    _meta, detail = dump_detail(chrome, "AF.15120")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "bê tông cầu máng" in heading and "cầu máng thường" in heading, detail[:2200]
    assert "buồng xoắn" not in heading, detail[:2200]

    _meta, detail = dump_detail(chrome, "AC.22112")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "≤ 12 m" in heading and "Cấp đất" in heading and "II" in heading, detail[:2200]

    _meta, detail = dump_detail(chrome, "AC.22122")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "> 12 m" in heading and "Cấp đất" in heading and "II" in heading, detail[:2200]

    _meta, detail = dump_detail(chrome, "AF.73631")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "> 18 mm" in heading and "≤ 25 m" in heading, detail[:2400]
    assert "≤ 18 mm" not in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AF.44130")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "Bê tông nền" in heading and "bản đáy" not in heading.lower(), detail[:2200]

    _meta, detail = dump_detail(chrome, "AC.24521")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "Cấp đất" in heading and "II" in heading and "D400 mm" in heading, detail[:2600]

    _meta, detail = dump_detail(chrome, "MO.07110")
    heading = detail.split("Bảng định mức", 1)[0]
    assert "273 mm" in heading and "12,0 mm" in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AA.32111")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "máy hàn" in heading and "cần cẩu" not in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AA.32121")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "cần cẩu" in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AD.34110")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "phân cách cứng" in heading and "phân cách mềm" not in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AD.34120")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "phân cách mềm" in heading and "phân cách cứng" not in heading, detail[:2400]

    _meta, detail = dump_detail(chrome, "AG.52321")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "dầm" in heading and "tấm bản" not in heading and "vòi voi" not in heading, detail[:2600]

    _meta, detail = dump_detail(chrome, "AG.52431")
    heading = detail.split("Bảng định mức", 1)[0].lower()
    assert "vòi voi" in heading and "dầm" not in heading and "tấm bản" not in heading, detail[:2600]

    print("standalone Chrome semantic smoke: OK")


if __name__ == "__main__":
    main()
