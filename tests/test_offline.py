import base64
from contextlib import closing
import http.client
from html import unescape
import json
import re
import threading
import unittest
from urllib.parse import urlsplit
import zlib

from scripts.build_standalone_html import ROOT, MOBILE, OUT
from scripts.phone import make_server


class OfflineFiles(unittest.TestCase):
    def test_direct_catalogue_contains_all_codes_with_scripts_disabled(self):
        original = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))
        changes = json.loads((ROOT / "data/tt85.json").read_text(encoding="utf-8"))
        before = {r["code"] for r in original["records"]}
        after = {r["code"] for r in changes["records"]}
        html = MOBILE.read_text(encoding="utf-8").split('<header class="topbar">')[0]
        self.assertNotIn('<script', html)
        self.assertEqual(html.count('<details class="volume '), 9)
        destinations = {}
        for entry in html.split('<input class="pick" type="radio" id="entry')[1:]:
            section = entry.partition('</section>')[0]
            target = 'entry' + entry.split('"', 1)[0]
            self.assertIn('for="close-sheet"', section)
            self.assertNotIn(target, destinations)
            listing = re.search(r'<p class="code-list">([^<]*)</p>', section)
            labels = listing[1] if listing else re.search(r'<div class="sheet-title"><b>([^<]*)</b>', section)[1]
            destinations[target] = set(unescape(labels).split(' · '))
        self.assertNotIn('href="#', html)
        self.assertEqual(set(re.findall(r'<label class="entry [^"]+" for="(entry\d+)"', html)), set(destinations))
        hits = re.findall(r'<label class="([^"]+)" style="[^"]+" for="(entry\d+)"><b>([^<]*)</b>', html)
        self.assertEqual(len(hits), len(original["records"]) + len(changes["records"]))
        for classes, target, code in hits:
            self.assertIn(code, destinations[target])
            keys = re.sub('[^A-Z0-9]', '', code.removeprefix("Bảng "))
            self.assertTrue(1 <= len(keys) <= 8)
            for index, key in enumerate(keys):
                self.assertIn(f'x{index}{key}', classes.split())
        for mode, codes in [('common', before - after), ('old', before & after), ('new', after)]:
            self.assertEqual({code for cls, _, code in hits if cls.split()[0] == mode}, codes)
        keywords = re.findall(r'<label class="[^"]+" for="(entry\d+)"><b>([^<]*)</b>', html.split('</form>')[0])
        self.assertGreater(len(keywords), 10000)
        for target, code in keywords:
            self.assertIn(code, destinations[target])

    def test_both_files_contain_every_dataset(self):
        paths = ["data/index.json", "data/tt85.json"]
        paths.extend(f"data/details-PL{i}.json" for i in range(1, 9))
        for filename in [MOBILE, OUT]:
            html = filename.read_text(encoding="utf-8")
            blocks = dict(re.findall(r'<script type="application/octet-stream" id="([^"]+)">(.*?)</script>', html))
            self.assertEqual(set(blocks), set(paths))
            self.assertNotIn('<script src=', html)
            self.assertNotIn('<link rel="stylesheet"', html)
            self.assertIn((ROOT / "app.js").read_text(encoding="utf-8-sig"), html)
            self.assertIn((ROOT / "styles.css").read_text(encoding="utf-8-sig"), html)
            for path, data in blocks.items():
                if filename == MOBILE:
                    data = zlib.decompress(base64.b64decode(data, validate=True))
                self.assertEqual(json.loads(data), json.loads((ROOT / path).read_text(encoding="utf-8-sig")))

    def test_download_is_the_complete_file(self):
        server, url = make_server("127.0.0.1")
        route = urlsplit(url).path
        with server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                with closing(http.client.HTTPConnection(*server.server_address, timeout=5)) as client:
                    client.request("GET", route + "/tai", headers={"Accept-Encoding": "gzip"})
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Disposition"),
                                     'attachment; filename="Dinh_muc_TT85.html"')
                    self.assertEqual(response.read(), MOBILE.read_bytes())
                    client.request("GET", route)
                    self.assertEqual(client.getresponse().read(), OUT.read_bytes())
                    for path in ["/", "/tai", route + "/../data/index.json"]:
                        client.request("GET", path)
                        response = client.getresponse()
                        self.assertEqual(response.status, 404)
                        response.read()
            finally:
                server.shutdown()
                worker.join()
