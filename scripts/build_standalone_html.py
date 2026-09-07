from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Tra_cuu_dinh_muc.html"


def js_literal_from_json(path: Path) -> str:
    # Parse + dump to guarantee valid JSON. Escape '<' so embedded PDF text can
    # never accidentally terminate the surrounding <script> element.
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def main() -> None:
    html = (ROOT / "index.html").read_text(encoding="utf-8-sig")
    css = (ROOT / "styles.css").read_text(encoding="utf-8-sig")
    app_js = (ROOT / "app.js").read_text(encoding="utf-8-sig")

    payloads: list[tuple[str, str]] = [
        ("data/index.json", js_literal_from_json(ROOT / "data" / "index.json")),
    ]
    for appendix in ["PL1", "PL2", "PL3", "PL4", "PL5", "PL6", "PL7", "PL8"]:
        rel = f"data/details-{appendix}.json"
        payloads.append((rel, js_literal_from_json(ROOT / rel)))

    data_entries = ",\n".join(
        f"{json.dumps(key, ensure_ascii=False)}:{value}" for key, value in payloads
    )

    offline_bridge = rf"""
<script>
/* Dữ liệu nhúng cho bản offline một file. */
const __OFFLINE_DATA__ = {{
{data_entries}
}};
const __NATIVE_FETCH__ = typeof window.fetch === 'function' ? window.fetch.bind(window) : null;
window.fetch = async function offlineFetch(input, init) {{
  const raw = typeof input === 'string' ? input : (input && input.url ? input.url : String(input));
  const key = raw.split('#')[0].split('?')[0].replace(/^\.\//, '');
  if (Object.prototype.hasOwnProperty.call(__OFFLINE_DATA__, key)) {{
    const value = __OFFLINE_DATA__[key];
    return {{
      ok: true,
      status: 200,
      json: async () => value,
      text: async () => JSON.stringify(value),
    }};
  }}
  if (__NATIVE_FETCH__) return __NATIVE_FETCH__(input, init);
  return {{ ok: false, status: 404, json: async () => ({{}}), text: async () => '' }};
}};
</script>
"""

    html = html.replace(
        '<link rel="stylesheet" href="styles.css">',
        f"<style>\n{css}\n</style>",
    )
    html = html.replace(
        '<script src="app.js"></script>',
        offline_bridge + f"\n<script>\n{app_js}\n</script>",
    )
    html = html.replace(
        '<meta name="description" content="Tra cứu định mức xây dựng theo Thông tư 38/2026/TT-BXD và Công văn 9947/BXD-VPB">',
        '<meta name="description" content="Tra cứu định mức xây dựng theo Thông tư 38/2026/TT-BXD và Công văn 9947/BXD-VPB - bản offline một file">',
    )
    html = html.replace(
        '<div class="brand-subtitle">Theo Thông tư 38/2026/TT-BXD · 08 phụ lục thay thế theo Công văn 9947/BXD-VPB</div>',
        '<div class="brand-subtitle">Theo Thông tư 38/2026/TT-BXD · 08 phụ lục thay thế theo Công văn 9947/BXD-VPB · Bản offline một file</div>',
    )

    tmp = OUT.with_name(f".{OUT.name}.tmp")
    tmp.write_text(html, encoding="utf-8")
    os.replace(tmp, OUT)
    print(f"Wrote: {OUT}")
    print(f"Bytes: {OUT.stat().st_size}")
    print(f"MiB: {OUT.stat().st_size / 1024 / 1024:.2f}")


if __name__ == "__main__":
    main()
