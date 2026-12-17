import hashlib
import json
import re
import unittest

import fitz

from scripts.build_tt85 import PDF, OUTPUT, SHA256, SECTIONS


class Amendments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(OUTPUT.read_text(encoding="utf-8"))
        cls.codes = {r["code"]: r for r in cls.data["records"]}
        cls.tables = {t["id"]: t for p in cls.data["pages"].values() for t in p["tables"]}
        base = json.loads((OUTPUT.parent / "index.json").read_text(encoding="utf-8"))
        cls.old = {r["code"] for r in base["records"]}

    def test_source_coverage(self):
        self.assertEqual(hashlib.sha256(PDF.read_bytes()).hexdigest(), SHA256)
        self.assertEqual(len(self.data["pages"]), 84)
        self.assertEqual(len(self.tables), 114)
        expected = {f"{s}.{i}" for s, (_, _, _, n) in SECTIONS.items() for i in range(1, n+1)}
        self.assertEqual(set(self.data["notes"]), expected)
        self.assertEqual(len(self.codes), len(self.data["records"]))
        self.assertEqual(len(self.codes.keys() - self.old), 1311)
        self.assertEqual(len(self.codes.keys() & self.old), 30)
        with fitz.open(PDF) as doc:
            printed = set(re.findall(r"\b(?:[C-H]\d{4}|1[12]\.\d{5}|[A-Z]{2}\.\d{5})\b",
                                     " ".join(page.get_text() for page in doc)))
        self.assertEqual(printed - self.codes.keys() - self.old, set())
        for r in self.codes.values():
            self.assertIn(r["pageId"], self.data["pages"])
            for k in r["noteIds"]:
                self.assertIn(k, expected)
            for key in r.get("tableIds", []):
                self.assertIn(r["code"], self.tables[key]["codes"])
            if r["kind"] == "detail":
                table = self.tables[r["sourceTableId"]]
                self.assertIn(table, self.data["pages"][r["pageId"]]["tables"])
                if table["type"] == "work":
                    self.assertEqual(table["rows"][0][r["sourceColumnIndex"]].splitlines()[0], r["code"])
                else:
                    self.assertEqual(table["rows"][r["sourceRowIndex"]][0], r["code"])

    def test_every_mix_against_pdf_baselines(self):
        # Independent of the table extractor, compare each strength, quantity and
        # admixture with the words physically printed on that code's baseline.
        count = 0
        with fitz.open(PDF) as doc:
            for page in self.data["pages"].values():
                words = doc[page["pdfPage"]-1].get_text("words")
                for table in page["tables"]:
                    if table["type"] != "mix":
                        continue
                    for row in table["rows"][1:]:
                        [code] = [word for word in words if word[4] == row[0]]
                        line = " ".join(w[4] for w in sorted(words)
                                        if abs(w[1]-code[1]) < 4 and w[0] > code[0])
                        self.assertTrue(line.endswith(" ".join(row[2:]).strip()), (row, line))
                        count += 1
        self.assertEqual(count, 1164)

    def test_work_quantities(self):
        def resource(code, label):
            r = self.codes[code]
            table = self.tables[r["sourceTableId"]]
            row = next(row for row in table["rows"] if row[0] == label)
            return table["unit"], row[1], row[r["sourceColumnIndex"]]

        self.assertEqual(resource("AC.43210", "Xi măng"), ("10m cọc xi măng đất", "kg", "3.798"))
        self.assertEqual(resource("AC.43210", "Nước")[-1], "3,798")
        self.assertEqual(resource("AD.32640", "Cột chống xiên")[-1], "3,00")
        self.assertEqual(resource("AF.88410", "Máy khác"), ("1m² bề mặt bê tông", "%", "5"))
        self.assertEqual(resource("AL.19310", "Nước"), ("10m", "m³", "0,120"))
        self.assertEqual(resource("AL.61130", "Nhân công nhóm 1")[-1], "7,2")
        self.assertEqual(resource("ML.03203", "Nhân công nhóm 4")[-1], "68,57")
        self.assertNotIn("ML.03204", self.codes)
        self.assertEqual(resource("MO.01502", "Nhân công nhóm 4")[-1], "41,34")
        self.assertEqual(resource("SE.35310", "Kỹ sư"), ("1 tủ", "công", "0,125"))
        self.assertEqual(resource("SE.35410", "Kỹ sư")[-1], "0,06")
        self.assertEqual(resource("SE.44443", "Nhân công nhóm 3")[-1], "18,435")
        self.assertEqual(resource("SE.47334", "Nhân công nhóm 3")[-1], "2,83")
        self.assertEqual(resource("SE.51121", "Thép hình")[-1], "-")
        self.assertEqual(resource("SE.51221", "Gỗ kê"), ("1 dầm", "m²", "0,097"))
        self.assertEqual(resource("SE.53111", "Đất (cát)"), ("1m³", "m³", "1,22"))

    def test_guidance(self):
        for code, key, text in [
            ("AC.12423", "I.2", "30m"), ("AF.25120", "I.8", "5%"),
            ("AF.35000", "I.9", "5%"), ("AG.52130", "I.14", "AG.52200"),
            ("MO.01601", "II.3", "15° đến 90°"), ("11.11111", "IV.3", "không co ngót")
        ]:
            self.assertIn(key, self.data["guidance"][code])
            self.assertIn(text, self.data["notes"][key]["text"])
        self.assertIn("k = 1,15", self.data["notes"]["III.1"]["text"])
        self.assertIn("1,05", self.data["notes"]["I.5"]["text"])
        self.assertIn("1,1", self.data["notes"]["III.17"]["text"])
        self.assertIn("granite", self.data["notes"]["IV.4"]["text"])
        self.assertIn("bazan", self.data["notes"]["IV.4"]["text"])


if __name__ == "__main__":
    unittest.main()
