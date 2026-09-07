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


def main() -> None:
    chrome = find_chrome()
    if chrome is None:
        raise SystemExit("Chrome/Chromium not found; cannot run standalone browser smoke.")
    shutil.rmtree(PROFILE, ignore_errors=True)
    url = STANDALONE.resolve().as_uri() + "#code=" + urllib.parse.quote_plus("Bảng 1.1")
    proc = subprocess.run(
        [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--allow-file-access-from-files",
            "--no-first-run",
            "--no-default-browser-check",
            f"--user-data-dir={PROFILE}",
            "--virtual-time-budget=5000",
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
    assert "Bảng 1.1" in detail, detail[:500]
    assert "Định mức chi phí quản lý dự án" in detail, detail[:500]
    assert "PL8" in detail, detail[:500]
    print("standalone Chrome smoke: OK")


if __name__ == "__main__":
    main()
