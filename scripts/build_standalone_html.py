from __future__ import annotations

import base64
import json
import os
import zlib
from pathlib import Path

if __package__:
    from .direct_book import catalogue
else:
    from direct_book import catalogue

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Tra_cuu_dinh_muc.html"
MOBILE = ROOT / "Dinh_muc_TT85.html"


def js_literal_from_json(path: Path) -> str:
    # Parse + dump to guarantee valid JSON. Escape '<' so embedded PDF text can
    # never accidentally terminate the surrounding <script> element.
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def embed_data(payloads: list[tuple[str, str]], compact: bool) -> str:
    # Inert blocks stay as text until requested. Only the two indexes and
    # appendices opened by the user need to be decoded in memory.
    blocks = []
    for key, value in payloads:
        if compact:
            value = base64.b64encode(zlib.compress(value.encode("utf-8"), 9)).decode("ascii")
        blocks.append(f'<script type="application/octet-stream" id="{key}">{value}</script>')
    decoder = """
  const bytes = atob(block.textContent);
  const data = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) data[i] = bytes.charCodeAt(i);
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate'));
  return new Response(stream).json();
""" if compact else """
  return JSON.parse(block.textContent);
"""
    return "\n".join(blocks) + f"""
<script>
async function readEmbeddedData(path) {{
  const block = document.getElementById(path);
  if (!block) throw new Error('Thiếu dữ liệu nhúng ' + path);
  {decoder.strip()}
}}
</script>"""


def main() -> None:
    html = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    css = (ROOT / "styles.css").read_text(encoding="utf-8-sig")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8-sig")

    payloads: list[tuple[str, str]] = [
        ("data/index.json", js_literal_from_json(ROOT / "data" / "index.json")),
        ("data/tt85.json", js_literal_from_json(ROOT / "data" / "tt85.json")),
    ]
    for appendix in ["PL1", "PL2", "PL3", "PL4", "PL5", "PL6", "PL7", "PL8"]:
        rel = f"data/details-{appendix}.json"
        payloads.append((rel, js_literal_from_json(ROOT / rel)))

    html = html.replace(
        '<link rel="stylesheet" href="styles.css">',
        f"<style>\n{css}\n</style>",
    )
    # Default to ordinary HTML controls, like the offline revision quiz.
    # The interactive search can take over only after the indexes have loaded.
    book = catalogue({key: json.loads(value) for key, value in payloads})
    book_css = (ROOT / "scripts/direct_book.css").read_text(encoding="utf-8")
    html = html.replace('</head>', f'<style>\n{book_css}\n</style>\n</head>')
    start = html.index('<section class="viewer-help">')
    end = html.index('<header class="topbar">', start)
    html = html[:start] + book + html[end:]
    for dest in (OUT, MOBILE):
        standalone = html.replace(
            '<script src="app.js"></script>',
            embed_data(payloads, compact=dest == MOBILE) + f"\n<script>\n{app_js}\n</script>",
        )
        standalone = standalone.replace('TT38/2026/TT-BXD · TT85/2026/TT-BXD</div>',
                                        'TT38/2026 · TT85/2026 · Bản ngoại tuyến</div>')
        tmp = dest.with_name(f".{dest.name}.tmp")
        tmp.write_text(standalone, encoding="utf-8", newline="\n")
        os.replace(tmp, dest)
        print(f"Wrote {dest.name} ({dest.stat().st_size / 1024 / 1024:.2f} MiB)")


if __name__ == "__main__":
    main()
