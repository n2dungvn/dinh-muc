"""Build Dinh_muc_TT85_Mobile.html — self-contained mobile edition (JS real-keyboard + zero-JS working tap)."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import zlib

if __package__:
    from .mobile_book import build_mobile_book
else:
    from mobile_book import build_mobile_book

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Dinh_muc_TT85_Mobile.html"


def js_literal_from_json(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def embed_compressed_data(payloads: list[tuple[str, str]]) -> str:
    blocks = []
    for key, value in payloads:
        encoded = base64.b64encode(zlib.compress(value.encode("utf-8"), 9)).decode("ascii")
        blocks.append(f'<script type="application/octet-stream" id="{key}">{encoded}</script>')
    return "\n".join(blocks) + """
<script>
async function readEmbeddedData(path) {
  const block = document.getElementById(path);
  if (!block) throw new Error('Thiếu dữ liệu nhúng ' + path);
  const bytes = atob(block.textContent);
  const data = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) data[i] = bytes.charCodeAt(i);
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate'));
  return new Response(stream).json();
}
</script>"""


def main() -> None:
    html = (ROOT / "mobile.html").read_text(encoding="utf-8-sig")
    app_css = (ROOT / "mobile.css").read_text(encoding="utf-8-sig")
    app_js = (ROOT / "mobile.js").read_text(encoding="utf-8-sig")
    book_css = (ROOT / "scripts/mobile_book.css").read_text(encoding="utf-8")

    payloads: list[tuple[str, str]] = [
        ("data/index.json", js_literal_from_json(ROOT / "data" / "index.json")),
        ("data/tt85.json", js_literal_from_json(ROOT / "data" / "tt85.json")),
    ]
    for appendix in ["PL1", "PL2", "PL3", "PL4", "PL5", "PL6", "PL7", "PL8"]:
        rel = f"data/details-{appendix}.json"
        payloads.append((rel, js_literal_from_json(ROOT / rel)))

    book_html, picker_css = build_mobile_book({k: json.loads(v) for k, v in payloads})

    # Remove external PWA links that do not exist when opened as a standalone file
    html = html.replace('  <link rel="manifest" href="manifest.webmanifest">\n', "")
    html = html.replace('  <link rel="apple-touch-icon" href="icons/apple-touch-icon.png">\n', "")
    html = html.replace(
        '  <link rel="icon" type="image/svg+xml" href="icons/icon.svg">',
        '  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 64 64\'%3E%3Crect width=\'64\' height=\'64\' rx=\'14\' fill=\'%230b5cab\'/%3E%3Ctext x=\'32\' y=\'42\' text-anchor=\'middle\' font-size=\'30\' font-family=\'Arial\' font-weight=\'700\' fill=\'white\'%3E%C4%90M%3C/text%3E%3C/svg%3E">',
    )
    html = html.replace(
        '<link rel="stylesheet" href="mobile.css">',
        f"<style>\n{app_css}\n{book_css}\n{picker_css}\n</style>",
    )

    start = html.index('<section class="no-js-fallback">')
    end = html.index("</section>", start) + len("</section>")
    html = html[:start] + f'<section class="no-js-fallback">{book_html}</section>' + html[end:]

    html = html.replace(
        '<script src="mobile.js"></script>',
        embed_compressed_data(payloads) + f"\n<script>\n{app_js}\n</script>",
    )

    tmp = OUT.with_name(f".{OUT.name}.tmp")
    tmp.write_text(html, encoding="utf-8", newline="\n")
    os.replace(tmp, OUT)
    print(f"Wrote {OUT.name} ({OUT.stat().st_size / 1024 / 1024:.2f} MiB)")


if __name__ == "__main__":
    main()
