from __future__ import annotations

import importlib.util
import json
import re
import unicodedata
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FIXTURES = ROOT / "tests" / "fixtures"
APPENDICES = [f"PL{i}" for i in range(1, 9)]


def load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {relative_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_index = load_module("build_index", "scripts/build_index.py")
structured = load_module("build_structured_data", "scripts/build_structured_data.py")


def iter_repeated_base_rows():
    for appendix in [f"PL{i}" for i in range(1, 7)]:
        details = json.loads((DATA / f"details-{appendix}.json").read_text(encoding="utf-8"))
        for page in details["pages"].values():
            for table in page.get("tables", []):
                for row_index, row in enumerate(table.get("rows", [])):
                    occurrences = structured.code_occurrences_from_rows([row], appendix)
                    repeated = Counter(
                        item["code"]
                        for item in occurrences
                        if len(item["code"].split(".", 1)[1]) < 5
                    )
                    for base_code, count in repeated.items():
                        if count <= 1:
                            continue
                        variants = [
                            item for item in table.get("variants", [])
                            if item.get("baseCode") == base_code and item.get("rowIndex") == row_index
                        ]
                        yield appendix, page, table, row_index, row, base_code, count, variants


def normalize_manual_oracle_title(value: str) -> str:
    text = unicodedata.normalize("NFKC", value)
    text = text.replace("–", "—").replace("−", "-")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*—\s*", " — ", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    text = re.sub(r"([≤≥<>])\s+", r"\1", text)
    return text.casefold()


def assert_record_matches_manual_oracle(testcase: unittest.TestCase, record: dict, case: dict) -> None:
    testcase.assertEqual(record["appendix"], case["appendix"], case["code"])
    testcase.assertEqual(record["pdfPage"], case["pdfPage"], case["code"])
    testcase.assertEqual(record.get("baseOccurrenceIndex", 0), case["baseOccurrenceIndex"], case["code"])
    testcase.assertEqual(
        normalize_manual_oracle_title(record["title"]),
        normalize_manual_oracle_title(case["expectedTitle"]),
        (case["code"], record["title"], case["expectedTitle"]),
    )


class DataRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
        cls.records = cls.payload["records"]
        cls.meta = cls.payload["meta"]
        cls.norms = json.loads((DATA / "norms.json").read_text(encoding="utf-8"))

    def test_current_legal_dataset_and_golden_totals(self) -> None:
        self.assertEqual(self.meta["datasetStatus"], "tt38_2026_replaced_by_cv9947")
        self.assertEqual(self.meta["legalDocument"], "38/2026/TT-BXD")
        self.assertEqual(self.meta["legalDocumentDate"], "2026-06-26")
        self.assertEqual(self.meta["replacementDocument"], "9947/BXD-VPB")
        self.assertEqual(self.meta["replacementDocumentDate"], "2026-06-29")
        self.assertEqual(self.meta["effectiveDate"], "2026-07-01")
        self.assertEqual(len(self.meta["appendices"]), 8)
        self.assertEqual(self.meta["uniqueCodeCount"], 13832)
        self.assertEqual(self.meta["recordCount"], 13835)
        self.assertEqual(self.meta["variantCodeCount"], 7971)
        self.assertEqual(self.meta["pageCount"], 1889)
        self.assertEqual(self.meta["structuredTableCount"], 2880)
        self.assertEqual(self.meta["duplicateTableCodeCount"], 3)
        self.assertEqual(self.meta["genericTitleCount"], 0)
        self.assertEqual(self.meta["tableRecordCount"], 33)
        self.assertEqual(self.meta["exactTableRecordCount"], 11410)
        self.assertEqual(self.meta["pageTableRecordCount"], 13805)

    def test_records_per_appendix(self) -> None:
        self.assertEqual(
            Counter(r["appendix"] for r in self.records),
            Counter({"PL1": 713, "PL2": 5913, "PL3": 2893, "PL4": 851, "PL5": 694, "PL6": 1619, "PL7": 1119, "PL8": 33}),
        )

    def test_ids_unique_and_known_duplicate_codes_preserved(self) -> None:
        ids = [r["id"] for r in self.records]
        self.assertEqual(len(ids), len(set(ids)))
        duplicate_codes = {code: count for code, count in Counter(r["code"] for r in self.records).items() if count > 1}
        self.assertEqual(duplicate_codes, {"BD.29100": 2, "11.12129": 2, "12.32501": 2})

    def test_known_parser_anomalies_are_flagged(self) -> None:
        warning_types: dict[str, set[str]] = defaultdict(set)
        suggestions: dict[str, set[str]] = defaultdict(set)
        for record in self.records:
            for warning in record.get("warnings", []):
                warning_types[record["code"]].add(warning.get("type", ""))
                if warning.get("suggestion"):
                    suggestions[record["code"]].add(warning["suggestion"])

        self.assertIn("sequence_outlier", warning_types["11.11257"])
        self.assertIn("11.11527", suggestions["11.11257"])
        self.assertIn("duplicate_code", warning_types["11.12129"])
        self.assertIn("sequence_outlier", warning_types["11.12129"])
        self.assertIn("11.12119", suggestions["11.12129"])
        self.assertIn("duplicate_code", warning_types["12.32501"])
        self.assertIn("duplicate_code", warning_types["BD.29100"])
        for code in ["11.1517", "11.115343", "11.115344"]:
            self.assertIn("suspect_code", warning_types[code])

    def test_duplicate_occurrence_titles_are_distinct(self) -> None:
        for code in ["BD.29100", "11.12129", "12.32501"]:
            matches = [r for r in self.records if r["code"] == code]
            self.assertEqual(len(matches), 2)
            self.assertEqual({r["sourceOccurrence"] for r in matches}, {1, 2})
            self.assertEqual(len({r["title"] for r in matches}), 2)

    def test_pl8_cost_tables_are_searchable_and_linked(self) -> None:
        pl8 = [r for r in self.records if r["appendix"] == "PL8"]
        self.assertEqual(len(pl8), 33)
        self.assertTrue(all(r["kind"] == "table" for r in pl8))
        self.assertTrue(all(r["hasExactTableRow"] and r["hasPageTables"] for r in pl8))
        by_code = {r["code"]: r for r in pl8}
        self.assertEqual(by_code["Bảng 1.1"]["title"], "Định mức chi phí quản lý dự án")
        self.assertIn("báo cáo đề xuất chủ trương đầu tư", by_code["Bảng 2.1"]["title"].lower())
        self.assertEqual(by_code["Bảng 2.4"]["title"].lower(), "định mức chi phí lập báo cáo kinh tế - kỹ thuật")
        self.assertEqual(by_code["Bảng 2.5"]["title"].lower(), "định mức chi phí lập báo cáo kinh tế - kỹ thuật")
        self.assertEqual(by_code["Bảng 2.6"]["title"].lower(), "định mức chi phí lập báo cáo kinh tế - kỹ thuật")
        self.assertIn("có yêu cầu thiết kế kỹ thuật", by_code["Bảng 2.7"]["title"].lower())
        self.assertEqual(
            by_code["Bảng 2.21"]["title"],
            "Định mức chi phí lập hồ sơ mời thầu, đánh giá hồ sơ dự thầu tư vấn",
        )
        self.assertEqual(
            by_code["Bảng 2.26"]["title"],
            "Định mức chi phí giám sát công tác khảo sát xây dựng",
        )
        self.assertTrue({"Bảng DD1", "Bảng CN1", "Bảng CN2", "Bảng TL1", "Bảng HTKT1", "Bảng HTKT2"}.issubset(by_code))

    def test_source_occurrences_and_pdf_checksums_are_recorded(self) -> None:
        self.assertGreater(self.norms["meta"]["sourceOccurrenceCount"], self.norms["meta"]["recordCount"])
        self.assertGreater(self.norms["meta"]["duplicateSourceCodeCount"], 0)
        self.assertEqual(len(self.norms["meta"]["appendices"]), 8)
        for appendix in self.norms["meta"]["appendices"]:
            self.assertEqual(len(appendix["sha256"]), 64)
            self.assertGreater(appendix["bytes"], 0)
            self.assertTrue(appendix["filename"].startswith("source_tt38_9947/"))
            self.assertNotIn("source_vbhn36", appendix["filename"])
            self.assertTrue(appendix["officialUrl"].startswith("https://datafiles.chinhphu.vn/"))

    def test_composed_codes_are_searchable_and_mapped_to_source_columns(self) -> None:
        by_code = defaultdict(list)
        for record in self.records:
            by_code[record["code"]].append(record)

        ca10 = by_code["CA.11110"][0]
        ca20 = by_code["CA.11120"][0]
        self.assertEqual((ca10["baseCode"], ca10["variantSuffix"], ca10["sourceColumnIndex"]), ("CA.111", "10", 4))
        self.assertEqual((ca20["baseCode"], ca20["variantSuffix"], ca20["sourceColumnIndex"]), ("CA.111", "20", 5))
        self.assertEqual(ca10["variantMapping"], "single-base")

        for code, title in [("AE.12310", "Xây cống"), ("AE.12410", "Xây nút hầm")]:
            self.assertEqual(len(by_code[code]), 1)
            self.assertEqual(by_code[code][0]["title"], title)
            self.assertEqual(by_code[code][0]["variantMapping"], "header-group")
        self.assertEqual(len(by_code["AK.42110"]), 1)

        self.assertEqual(by_code["AM.11211"][0]["variantMapping"], "cross-product")
        self.assertEqual(by_code["AM.11212"][0]["variantMapping"], "cross-product")

        # AF.61740 starts a new subgroup on the next table: raw suffixes 11/12
        # must become subgroup codes 41/42 rather than duplicate AF.61711/12.
        self.assertEqual(len(by_code["AF.61711"]), 1)
        self.assertEqual(len(by_code["AF.61712"]), 1)
        for code, raw_suffix in [("AF.61741", "11"), ("AF.61742", "12")]:
            self.assertEqual(len(by_code[code]), 1)
            item = by_code[code][0]
            self.assertEqual(item["parentCode"], "AF.61740")
            self.assertEqual(item["contextCode"], "AF.61740")
            self.assertEqual(item["sourceVariantSuffix"], raw_suffix)
            self.assertEqual(item["variantMapping"], "context-corrected")

        # Mixed suffix families must never be collapsed by subgroup context.
        self.assertEqual(len(by_code["AF.81411"]), 1)
        self.assertEqual(len(by_code["AF.81421"]), 1)
        self.assertEqual(len(by_code["AF.81431"]), 1)
        self.assertEqual(len(by_code["SE.44421"]), 1)
        self.assertEqual(len(by_code["SE.44431"]), 1)

        # Numeric-only header values are semantic qualifiers, not noise.
        for code, value in [("AC.41111", "200"), ("AC.41112", "220"), ("AC.41113", "240"), ("AC.41114", "350")]:
            self.assertIn("Hàm lượng xi măng (kg/m3)", by_code[code][0]["title"])
            self.assertIn(value, by_code[code][0]["title"])
        for code, ratio in [
            ("AD.12211", "6%"), ("AD.12212", "8%"),
            ("AD.12221", "6%"), ("AD.12222", "8%"),
            ("AD.12231", "6%"), ("AD.12232", "8%"),
        ]:
            self.assertIn("Tỷ lệ xi măng (%)", by_code[code][0]["title"])
            self.assertIn(ratio, by_code[code][0]["title"])

        # Full codes already seen in text/TOC must be replaced by the stronger
        # geometrically mapped table occurrence.
        for code, page, base_code in [
            ("AC.41111", 165, "AC.4111"),
            ("AC.41211", 166, "AC.4121"),
            ("MS.02110", 166, "MS.021"),
            ("MS.02120", 166, "MS.021"),
        ]:
            self.assertEqual(len(by_code[code]), 1)
            item = by_code[code][0]
            self.assertEqual(item["pdfPage"], page)
            self.assertEqual(item["baseCode"], base_code)
            self.assertTrue(item.get("sourceTableId"))
            self.assertIsNotNone(item.get("sourceRowIndex"))
            self.assertIsNotNone(item.get("sourceColumnIndex"))

    def test_hao_phi_multiline_cells_are_vertically_aligned(self) -> None:
        details = json.loads((DATA / "details-PL1.json").read_text(encoding="utf-8"))
        table = next(t for t in details["pages"]["PL1-p5"]["tables"] if "CA.111" in t.get("codes", []))
        row = next(r for r in table["rows"] if "CA.111" in r[0])
        cells = [cell.split("\n") for cell in row]
        slot = cells[2].index("Paraphin")
        self.assertEqual(cells[3][slot], "kg")
        self.assertEqual(cells[4][slot], "0,1")
        self.assertEqual(cells[5][slot], "0,1")

    def test_work_titles_are_not_resource_names(self) -> None:
        by_code = {r["code"]: r for r in self.records}
        self.assertEqual(by_code["CA.111"]["title"], "Đào không chống độ sâu từ 0m đến 2m")
        self.assertEqual(by_code["CC.111"]["title"], "Độ sâu hố khoan từ 0m đến 10m")
        self.assertNotEqual(by_code["CA.111"]["title"], "Paraphin kg")
        self.assertNotEqual(by_code["CC.111"]["title"], "Mũi khoan cái")
        self.assertIn("VẬN CHUYỂN ĐẤT", by_code["AB.4144"]["title"])
        self.assertIn("Ôtô tự đổ 12 t", by_code["AB.4144"]["title"])
        self.assertNotIn("trong phạm vi", by_code["AB.4144"]["title"].lower())
        self.assertIn("Ôtô tự đổ 22 t", by_code["AB.4145"]["title"])
        self.assertNotEqual(by_code["AB.4145"]["title"], "≤1000m")
        self.assertEqual(by_code["AD.122"]["title"], "THI CÔNG LỚP MÓNG CÁT MỊN GIA CỐ XI MĂNG")
        self.assertEqual(by_code["AB.1341"]["title"], "ĐẮP CÁT CÔNG TRÌNH BẰNG THỦ CÔNG")
        self.assertIn("VẬN CHUYỂN ĐÁ HỖN HỢP", by_code["AB.5613"]["title"])
        self.assertNotEqual(by_code["AB.5613"]["title"], "vi ≤300m")
        self.assertIn("VẬN CHUYỂN VỮA BÊ TÔNG", by_code["AF.5212"]["title"])
        self.assertNotEqual(by_code["AF.5212"]["title"], "bằng ô tô")

        for code in ["AB.41441", "AB.41442", "AB.41443", "AB.41444"]:
            self.assertIn("VẬN CHUYỂN ĐẤT", by_code[code]["title"])
        self.assertIn("Cấp đất", by_code["AB.41441"]["title"])
        self.assertIn("THI CÔNG LỚP MÓNG CÁT MỊN GIA CỐ XI MĂNG", by_code["AD.12211"]["title"])
        self.assertNotIn("Vật liệu Xi măng", by_code["AD.12211"]["title"])
        self.assertIn("ĐẮP CÁT CÔNG TRÌNH", by_code["AB.13411"]["title"])
        self.assertIn("Đắp nền móng công trình", by_code["AB.13411"]["title"])
        self.assertNotEqual(by_code["AG.11610"]["title"], "buy")
        self.assertIn("D ≤ 70", by_code["AG.11610"]["title"])
        self.assertNotEqual(by_code["AG.11620"]["title"], "buy")
        self.assertIn("D > 70", by_code["AG.11620"]["title"])

        # Exact row work title must outrank a stale/generic base title.
        self.assertIn("D = 76 cm", by_code["CE.12420"]["title"])
        self.assertNotIn("D = 34 cm", by_code["CE.12420"]["title"])
        self.assertIn("phun bi", by_code["MS.02120"]["title"].lower())
        self.assertNotIn("phun cát", by_code["MS.02120"]["title"].lower())
        self.assertIn("15x20x40", by_code["SB.34120"]["title"])
        self.assertNotIn("20x20x40", by_code["SB.34120"]["title"])
        self.assertIn("Xây mố", by_code["AE.11410"]["title"])
        self.assertNotIn("AE.11500", by_code["AE.11410"]["title"])
        self.assertIn("Cốt thép mái cống hộp, mái hầm chui dân sinh", by_code["AF.61741"]["title"])
        self.assertNotIn("Cốt thép sàn mái", by_code["AF.61741"]["title"])

        # Continuation-row conditions are part of the work identity.
        self.assertIn("≤ 1,0 km", by_code["AF.5212"]["title"])
        self.assertIn("≤300m", by_code["AB.5613"]["title"])

        # Repeated short base codes can span several columns per work occurrence.
        self.assertIn("trên cạn", by_code["AC.21111"]["title"].lower())
        self.assertNotIn("dưới nước", by_code["AC.21111"]["title"].lower())
        self.assertIn("dưới nước", by_code["AC.21121"]["title"].lower())
        self.assertNotIn("trên cạn", by_code["AC.21121"]["title"].lower())
        for code in ["AC.21121", "AC.21122", "AC.21123"]:
            title = by_code[code]["title"].lower()
            self.assertTrue(title.startswith("đóng cọc ống bê tông cốt thép dưới nước"), (code, title))
            self.assertNotIn("máy đóng cọc 3,5 t", title)
            self.assertNotIn("thép trên cạn", title)
        self.assertIn("Bê tông cầu máng", by_code["AF.15120"]["title"])
        self.assertIn("Cầu máng thường", by_code["AF.15120"]["title"])
        self.assertNotIn("buồng xoắn", by_code["AF.15120"]["title"].lower())
        self.assertIn("Cầu máng vỏ mỏng", by_code["AF.15130"]["title"])
        self.assertIn("buồng xoắn, ống hút", by_code["AF.15110"]["title"].lower())
        self.assertNotIn("cầu máng", by_code["AF.15110"]["title"].lower())
        for code in ["AF.15120", "AF.15130"]:
            self.assertIn("bê tông cầu máng", by_code[code]["title"].lower())
            self.assertNotIn("buồng xoắn", by_code[code]["title"].lower())
            self.assertNotIn("ống hút", by_code[code]["title"].lower())

        self.assertIn("dải phân cách cứng", by_code["AD.34110"]["title"].lower())
        self.assertNotIn("phân cách mềm", by_code["AD.34110"]["title"].lower())
        self.assertIn("dải phân cách mềm", by_code["AD.34120"]["title"].lower())
        self.assertNotIn("phân cách cứng", by_code["AD.34120"]["title"].lower())
        self.assertIn("tôn lượn sóng", by_code["AD.34130"]["title"].lower())

        for prefix in ["AG.523", "AG.524"]:
            self.assertIn("tấm bản", by_code[f"{prefix}11"]["title"].lower())
            self.assertIn("dầm", by_code[f"{prefix}21"]["title"].lower())
            self.assertNotIn("tấm bản", by_code[f"{prefix}21"]["title"].lower())
            self.assertNotIn("vòi voi", by_code[f"{prefix}21"]["title"].lower())
            self.assertIn("vòi voi", by_code[f"{prefix}31"]["title"].lower())
            self.assertNotIn("tấm bản", by_code[f"{prefix}31"]["title"].lower())
            self.assertNotIn("dầm", by_code[f"{prefix}31"]["title"].lower())

        self.assertIn("máy hàn", by_code["AA.32111"]["title"].lower())
        self.assertNotIn("cần cẩu", by_code["AA.32111"]["title"].lower())
        self.assertIn("cần cẩu", by_code["AA.32121"]["title"].lower())

        self.assertEqual(by_code["AF.44120"]["title"], "Bê tông bản đáy")
        self.assertEqual(by_code["AF.44130"]["title"], "Bê tông nền")
        self.assertNotIn("bản đáy", by_code["AF.44130"]["title"].lower())

        # Numeric thresholds in merged headers must propagate to every sub-column.
        self.assertIn("≤ 12 m", by_code["AC.22112"]["title"])
        self.assertIn("Cấp đất — II", by_code["AC.22112"]["title"])
        self.assertIn("> 12 m", by_code["AC.22122"]["title"])
        self.assertIn("Cấp đất — II", by_code["AC.22122"]["title"])
        self.assertNotEqual(by_code["AC.22112"]["title"], by_code["AC.22122"]["title"])

        # Geometry boundaries of merged headers must be respected exactly.
        self.assertIn("≤ 18 mm", by_code["AF.73621"]["title"])
        self.assertIn("≤ 25 m", by_code["AF.73621"]["title"])
        self.assertIn("> 18 mm", by_code["AF.73631"]["title"])
        self.assertIn("≤ 25 m", by_code["AF.73631"]["title"])
        self.assertNotIn("≤ 18 mm", by_code["AF.73631"]["title"])

        # Width/depth values in AB.113 are separate semantic dimensions.
        expected_depths = {
            "AB.11351": "≤1 m",
            "AB.11362": "≤2 m",
            "AB.11373": "≤3 m",
            "AB.11384": ">3 m",
        }
        for code, depth in expected_depths.items():
            title = by_code[code]["title"]
            self.assertIn("Rộng (m) — >3 m", title)
            self.assertIn(f"Sâu (m) — {depth}", title)
            depth_tail = title.split("Sâu (m) — ", 1)[1].split(" — Cấp đất", 1)[0]
            self.assertEqual(depth_tail, depth)

        # Outer header levels are required to distinguish variant records.
        self.assertIn("Cấp đất — I", by_code["AC.24511"]["title"])
        self.assertIn("Cấp đất — II", by_code["AC.24521"]["title"])
        self.assertIn("Cấp đất — I", by_code["AC.24611"]["title"])
        self.assertIn("Cấp đất — II", by_code["AC.24621"]["title"])
        self.assertIn("219 mm", by_code["MO.07108"]["title"])
        self.assertIn("273 mm", by_code["MO.07110"]["title"])
        self.assertIn("Bản mặt cầu", by_code["AF.14310"]["title"])
        self.assertIn("Lan can, gờ chắn", by_code["AF.14320"]["title"])
        self.assertNotEqual(by_code["AF.14310"]["title"], by_code["AF.14320"]["title"])
        self.assertIn("Lát gạch chỉ", by_code["AK.51110"]["title"])
        self.assertIn("Lát gạch thẻ", by_code["AK.51120"]["title"])
        self.assertNotEqual(by_code["AK.51110"]["title"], by_code["AK.51120"]["title"])

        bad_titles = [
            (record["code"], record["title"])
            for record in self.records
            if record.get("kind") == "detail"
            and not structured.meaningful_title(record.get("title", ""), record.get("code", ""))
            and not structured.meaningful_exact_row_title(record.get("title", ""), record.get("code", ""))
        ]
        self.assertEqual(bad_titles, [])

    def test_every_variant_occurrence_has_exact_runtime_provenance(self) -> None:
        details = {
            appendix: json.loads((DATA / f"details-{appendix}.json").read_text(encoding="utf-8"))
            for appendix in APPENDICES
        }
        variants = structured.collect_variant_occurrences(details)
        by_code = defaultdict(list)
        for record in self.records:
            by_code[(record["appendix"], record["code"])].append(record)

        missing = []
        for occurrence in variants:
            candidates = by_code[(occurrence["appendix"], occurrence["code"])]
            if not any(
                item.get("baseCode") == occurrence["baseCode"]
                and item.get("sourceTableId") == occurrence["tableId"]
                and item.get("sourceRowIndex") == occurrence["rowIndex"]
                and item.get("sourceColumnIndex") == occurrence["columnIndex"]
                for item in candidates
            ):
                missing.append((occurrence["appendix"], occurrence["code"], occurrence["tableId"], occurrence["rowIndex"], occurrence["columnIndex"]))
        self.assertEqual(missing, [])

    def test_variant_source_labels_never_collapse_to_same_runtime_title(self) -> None:
        runtime = {
            (record["appendix"], record["code"], record.get("sourceTableId"), record.get("sourceColumnIndex")): record
            for record in self.records
        }
        groups = defaultdict(list)
        for appendix in [f"PL{i}" for i in range(1, 7)]:
            details = json.loads((DATA / f"details-{appendix}.json").read_text(encoding="utf-8"))
            for page in details["pages"].values():
                for table in page.get("tables", []):
                    for variant in table.get("variants", []):
                        record = runtime.get((appendix, variant["code"], table["id"], variant.get("columnIndex")))
                        groups[(appendix, table["id"], variant.get("baseCode"))].append(
                            (variant["code"], variant.get("label", ""), record.get("title") if record else None)
                        )

        collisions = []
        for key, items in groups.items():
            by_title = defaultdict(list)
            for item in items:
                by_title[item[2]].append(item)
            for title, same_title in by_title.items():
                distinct_labels = {item[1] for item in same_title if item[1]}
                if title and len(distinct_labels) > 1:
                    collisions.append((key, title, same_title))
        self.assertEqual(collisions, [])
        self.assertGreater(self.meta.get("variantTitleDisambiguationCount", 0), 0)

    def test_repeated_base_suffix_families_match_occurrence_index(self) -> None:
        mismatches = []
        checked = 0
        for appendix, page, _table, _row_index, _row, base_code, count, variants in iter_repeated_base_rows():
            suffixes = [item.get("sourceSuffix", item.get("suffix", "")) for item in variants]
            for variant in variants:
                expected = structured._suffix_family_occurrence_index(
                    variant.get("sourceSuffix", variant.get("suffix", "")), suffixes, count
                )
                if expected is None:
                    continue
                checked += 1
                if variant.get("baseOccurrenceIndex", 0) != expected:
                    mismatches.append(
                        (appendix, page["pdfPage"], base_code, variant["code"], variant.get("baseOccurrenceIndex"), expected)
                    )
        self.assertGreater(checked, 100)
        self.assertEqual(mismatches, [])

    def test_repeated_base_runtime_titles_do_not_leak_foreign_occurrence_tokens(self) -> None:
        details = {
            appendix: json.loads((DATA / f"details-{appendix}.json").read_text(encoding="utf-8"))
            for appendix in APPENDICES
        }
        occurrences = structured.collect_variant_occurrences(details)
        runtime = {
            (record["appendix"], record["code"], record.get("sourceTableId"), record.get("sourceColumnIndex")): record
            for record in self.records
        }
        groups = defaultdict(list)
        for occurrence in occurrences:
            groups[(occurrence["appendix"], occurrence["tableId"], occurrence["rowIndex"], occurrence["baseCode"])].append(occurrence)

        suspects = []
        checked = 0
        for key, items in groups.items():
            occurrence_ids = sorted({int(item.get("baseOccurrenceIndex", 0)) for item in items})
            if len(occurrence_ids) <= 1:
                continue
            raw_tokens = {}
            for occurrence_index in occurrence_ids:
                raw_title = next(
                    (item.get("rawTitle", "") for item in items if int(item.get("baseOccurrenceIndex", 0)) == occurrence_index and item.get("rawTitle")),
                    "",
                )
                raw_tokens[occurrence_index] = structured._variant_match_tokens(raw_title)
            unique_tokens = {
                occurrence_index: raw_tokens[occurrence_index] - set().union(
                    *(raw_tokens[other] for other in occurrence_ids if other != occurrence_index)
                )
                for occurrence_index in occurrence_ids
            }
            for occurrence in items:
                occurrence_index = int(occurrence.get("baseOccurrenceIndex", 0))
                record = runtime.get(
                    (occurrence["appendix"], occurrence["code"], occurrence["tableId"], occurrence["columnIndex"])
                )
                if record is None:
                    continue
                checked += 1
                own_tokens = structured._variant_match_tokens(
                    occurrence.get("rawTitle", "") + " " + occurrence.get("label", "")
                )
                runtime_tokens = structured._variant_match_tokens(record.get("title", ""))
                foreign_tokens = set().union(
                    *(unique_tokens[other] for other in occurrence_ids if other != occurrence_index)
                )
                leaked = sorted((runtime_tokens & foreign_tokens) - own_tokens)
                if leaked:
                    suspects.append((key, occurrence["code"], occurrence_index, leaked))
        self.assertGreater(checked, 100)
        self.assertEqual(suspects, [])

    def test_repeated_base_variants_follow_unique_title_match(self) -> None:
        mismatches = []
        for appendix, page, _table, _row_index, row, base_code, count, variants in iter_repeated_base_rows():
            titles = structured.aligned_code_occurrence_titles(row, appendix)
            suffixes = [item.get("sourceSuffix", item.get("suffix", "")) for item in variants]
            for variant in variants:
                family_occurrence = structured._suffix_family_occurrence_index(
                    variant.get("sourceSuffix", variant.get("suffix", "")), suffixes, count
                )
                if family_occurrence is not None:
                    continue
                label_tokens = structured._variant_match_tokens(variant.get("label", ""))
                scores = sorted(
                    [
                        (
                            len(label_tokens & structured._variant_match_tokens(titles.get((base_code, occurrence_index), ""))),
                            occurrence_index,
                        )
                        for occurrence_index in range(count)
                    ],
                    reverse=True,
                )
                if scores and scores[0][0] > 0 and (len(scores) == 1 or scores[0][0] > scores[1][0]):
                    if variant.get("baseOccurrenceIndex", 0) != scores[0][1]:
                        mismatches.append((appendix, page["pdfPage"], base_code, variant["code"]))
        self.assertEqual(mismatches, [])

    def test_manual_pdf_variant_title_oracle(self) -> None:
        oracle = json.loads((FIXTURES / "variant_title_oracle.json").read_text(encoding="utf-8"))
        self.assertEqual(oracle["meta"]["oracleKind"], "manual_pdf_review")
        self.assertEqual(oracle["meta"]["sourcePdf"], "source_tt38_9947/PL2-TT38-9947.pdf")
        self.assertEqual(oracle["meta"]["comparison"], "normalized_full_title_equality")
        self.assertGreaterEqual(len(oracle["cases"]), 15)
        self.assertTrue(all("expectedTitle" in case for case in oracle["cases"]))
        self.assertTrue(all("mustContain" not in case and "mustNotContain" not in case for case in oracle["cases"]))

        by_code = {record["code"]: record for record in self.records if record["code"] in {case["code"] for case in oracle["cases"]}}
        self.assertEqual(len(by_code), len(oracle["cases"]))
        for case in oracle["cases"]:
            assert_record_matches_manual_oracle(self, by_code[case["code"]], case)

    def test_manual_pdf_oracle_catches_neighbor_title_mutation(self) -> None:
        oracle = json.loads((FIXTURES / "variant_title_oracle.json").read_text(encoding="utf-8"))
        case = next(item for item in oracle["cases"] if item["code"] == "AC.21121")
        original = next(record for record in self.records if record["code"] == "AC.21121")

        mutations = [
            original["title"] + " — trên cạn",
            "cọc 3,5 t hoặc búa rung 170kW — " + original["title"],
            original["title"].replace("Dưới nước", "trên cạn — Dưới nước", 1),
        ]
        for mutated_title in mutations:
            mutated = dict(original)
            mutated["title"] = mutated_title
            with self.subTest(mutated_title=mutated_title):
                with self.assertRaises(AssertionError):
                    assert_record_matches_manual_oracle(self, mutated, case)

    def test_chapters_are_canonical_by_appendix_and_ordinal(self) -> None:
        labels: dict[str, set[str]] = defaultdict(set)
        for record in self.records:
            if record.get("chapterKey"):
                labels[record["chapterKey"]].add(record["chapter"])
        self.assertTrue(labels)
        self.assertTrue(all(len(values) == 1 for values in labels.values()))

    def test_table_states_distinguish_exact_row_from_page_tables(self) -> None:
        aa11100 = next(r for r in self.records if r["code"] == "AA.11100")
        self.assertFalse(aa11100["hasExactTableRow"])
        self.assertTrue(aa11100["hasPageTables"])

    def test_detail_page_references_exist_for_all_8_appendices(self) -> None:
        pages_by_appendix: dict[str, set[str]] = {}
        for appendix in APPENDICES:
            details = json.loads((DATA / f"details-{appendix}.json").read_text(encoding="utf-8"))
            pages_by_appendix[appendix] = set(details["pages"])
        missing = [r["id"] for r in self.records if r["pageId"] not in pages_by_appendix[r["appendix"]]]
        self.assertEqual(missing, [])


class ParserRegressionTests(unittest.TestCase):
    def test_appendix_specific_code_regex(self) -> None:
        self.assertEqual(build_index.code_re_for("PL2").findall("AA.11100 11.11534 1.000"), ["AA.11100"])
        self.assertEqual(build_index.code_re_for("PL7").findall("AA.11100 11.115343 21.000 1.000"), ["11.115343"])
        self.assertEqual(build_index.code_re_for("PL8").findall("Bảng 2.1 và Bảng 2.4"), ["Bảng 2.1", "Bảng 2.4"])
        self.assertEqual(build_index.code_re_for("PL8").findall("Bảng DD1, Bảng CN2 và Bảng HTKT1"), ["Bảng DD1", "Bảng CN2", "Bảng HTKT1"])
        match = build_index.PL8_TABLE_RE.match("Bảng 2.1: Định mức chi phí lập báo cáo")
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), "2.1")
        alpha_match = build_index.PL8_TABLE_RE.match("Bảng DD1")
        self.assertIsNotNone(alpha_match)
        self.assertEqual(alpha_match.group(1), "DD1")

    def test_main_code_detection(self) -> None:
        self.assertTrue(build_index.is_main_code("AA.11100"))
        self.assertFalse(build_index.is_main_code("AA.11101"))

    def test_pl7_length_outlier_is_flagged(self) -> None:
        issues = structured.table_issues("PL7", ["11.115340", "11.115341", "11.115342", "11.1153433", "11.115344"])
        self.assertTrue(any(issue.get("code") == "11.1153433" for issue in issues))

    def test_pl7_sequence_outlier_is_flagged(self) -> None:
        rows = [["11.11521\n11.11522\n11.11523\n11.11524\n11.11525\n11.11526\n11.11257", "desc"]]
        issue = next(i for i in structured.sequence_outlier_issues("PL7", rows) if i["code"] == "11.11257")
        self.assertEqual(issue["suggestion"], "11.11527")

    def test_duplicate_rows_are_flagged(self) -> None:
        rows = [["12.32501", "A"], ["12.32501", "B"]]
        issues = structured.duplicate_code_issues("PL7", rows)
        self.assertTrue(any(issue["code"] == "12.32501" and issue["rowIndexes"] == [0, 1] for issue in issues))

    def test_context_heading_corrects_restarted_variant_suffix(self) -> None:
        self.assertEqual(structured.contextual_variant_suffix("AF.617", "11", "AF.61740"), ("41", True))
        self.assertEqual(structured.contextual_variant_suffix("AF.617", "12", "AF.61740"), ("42", True))
        self.assertEqual(structured.contextual_variant_suffix("AF.617", "21", ""), ("21", False))

    def test_variant_label_keeps_numeric_discriminators(self) -> None:
        rows = [
            ["", "", "", "Hàm lượng xi măng (kg/m3)", "", "", ""],
            ["", "", "", "200", "220", "240", "350"],
            ["AC.4111", "Công tác", "", "", "", "", ""],
        ]
        self.assertEqual(structured.variant_label(rows, 2, 3, "PL2"), "Hàm lượng xi măng (kg/m3) — 200 kg/m3")
        self.assertEqual(structured.variant_label(rows, 2, 4, "PL2"), "Hàm lượng xi măng (kg/m3) — 220 kg/m3")

        ratio_rows = [
            ["", "", "", "Trạm trộn 20-25m3/h", ""],
            ["", "", "", "Tỷ lệ xi măng (%)", ""],
            ["", "", "", "6", "8"],
            ["AD.122", "", "", "", ""],
        ]
        self.assertEqual(structured.variant_label(ratio_rows, 3, 4, "PL2"), "Trạm trộn 20-25m3/h — Tỷ lệ xi măng (%) — 8%")

        merged_rows = [
            ["", "", "", "", "Chiều dài cọc (m)", "", "", ""],
            ["", "", "", "", "≤ 12", "", "> 12", ""],
            ["", "", "", "", "Cấp đất", "", "", ""],
            ["", "", "", "", "I", "II", "I", "II"],
            ["AC.221", "Đóng cọc", "", "", "", "", "", ""],
        ]
        self.assertEqual(structured.variant_label(merged_rows, 4, 5, "PL2"), "Chiều dài cọc (m) — ≤ 12 m — Cấp đất — II")
        self.assertEqual(structured.variant_label(merged_rows, 4, 7, "PL2"), "Chiều dài cọc (m) — > 12 m — Cấp đất — II")

    def test_repeated_base_occurrence_mapping(self) -> None:
        details = json.loads((DATA / "details-PL2.json").read_text(encoding="utf-8"))
        records = json.loads((DATA / "index.json").read_text(encoding="utf-8"))["records"]
        targets = {
            "AA.32111": 0,
            "AA.32121": 1,
            "AD.34110": 0,
            "AD.34120": 1,
            "AD.34130": 2,
            "AC.21121": 1,
            "AF.15110": 0,
            "AF.15120": 1,
            "AF.15130": 1,
            "AF.44130": 2,
            "AG.52311": 0,
            "AG.52321": 1,
            "AG.52331": 2,
            "AG.52411": 0,
            "AG.52421": 1,
            "AG.52431": 2,
        }
        for code, expected_occurrence in targets.items():
            record = next(item for item in records if item["appendix"] == "PL2" and item["code"] == code)
            table = next(
                table for table in details["pages"][record["pageId"]]["tables"]
                if table["id"] == record["sourceTableId"]
            )
            variant = next(item for item in table.get("variants", []) if item["code"] == code)
            self.assertEqual(variant.get("baseOccurrenceIndex"), expected_occurrence, code)

        self.assertEqual(structured._suffix_family_occurrence_index("21", ["11", "12", "21", "22"], 2), 1)
        self.assertEqual(structured._suffix_family_occurrence_index("12", ["11", "12", "21", "22"], 2), 0)

    def test_title_quality_rejects_fragments_and_resource_lists(self) -> None:
        ab4144 = {"code": "AB.4144", "title": "Ôtô tự đổ 12 t ca"}
        self.assertIn("VẬN CHUYỂN ĐẤT", structured.choose_runtime_title(ab4144, "trong phạm vi", "VẬN CHUYỂN ĐẤT BẰNG Ô TÔ TỰ ĐỔ"))
        self.assertNotIn("trong phạm vi", structured.choose_runtime_title(ab4144, "trong phạm vi", "VẬN CHUYỂN ĐẤT BẰNG Ô TÔ TỰ ĐỔ"))
        ad122 = {"code": "AD.122", "title": "Định mức AD.122"}
        self.assertEqual(
            structured.choose_runtime_title(ad122, "Vật liệu Xi măng Cát Nhân công Máy thi công", "THI CÔNG LỚP MÓNG CÁT MỊN GIA CỐ XI MĂNG"),
            "THI CÔNG LỚP MÓNG CÁT MỊN GIA CỐ XI MĂNG",
        )
        ab1341 = {"code": "AB.1341", "title": "Cát"}
        self.assertEqual(
            structured.choose_runtime_title(ab1341, "Vật liệu Cát Vật liệu khác Nhân công nhóm 1", "ĐẮP CÁT CÔNG TRÌNH BẰNG THỦ CÔNG"),
            "ĐẮP CÁT CÔNG TRÌNH BẰNG THỦ CÔNG",
        )


if __name__ == "__main__":
    unittest.main()
