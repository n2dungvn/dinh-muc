from __future__ import annotations

import importlib.util
import json
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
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
        self.assertEqual(self.meta["uniqueCodeCount"], 5998)
        self.assertEqual(self.meta["recordCount"], 6001)
        self.assertEqual(self.meta["pageCount"], 1889)
        self.assertEqual(self.meta["structuredTableCount"], 2880)
        self.assertEqual(self.meta["duplicateTableCodeCount"], 3)
        self.assertEqual(self.meta["genericTitleCount"], 0)
        self.assertEqual(self.meta["tableRecordCount"], 27)
        self.assertEqual(self.meta["exactTableRecordCount"], 3435)
        self.assertEqual(self.meta["pageTableRecordCount"], 5971)

    def test_records_per_appendix(self) -> None:
        self.assertEqual(
            Counter(r["appendix"] for r in self.records),
            Counter({"PL1": 278, "PL2": 2595, "PL3": 751, "PL4": 335, "PL5": 202, "PL6": 694, "PL7": 1119, "PL8": 27}),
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
        self.assertEqual(len(pl8), 27)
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

    def test_source_occurrences_and_pdf_checksums_are_recorded(self) -> None:
        self.assertGreater(self.norms["meta"]["sourceOccurrenceCount"], self.norms["meta"]["recordCount"])
        self.assertGreater(self.norms["meta"]["duplicateSourceCodeCount"], 0)
        self.assertEqual(len(self.norms["meta"]["appendices"]), 8)
        for appendix in self.norms["meta"]["appendices"]:
            self.assertEqual(len(appendix["sha256"]), 64)
            self.assertGreater(appendix["bytes"], 0)
            self.assertTrue(appendix["filename"].startswith("source_tt38_9947/"))
            self.assertNotIn("source_vbhn36", appendix["filename"])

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
        match = build_index.PL8_TABLE_RE.match("Bảng 2.1: Định mức chi phí lập báo cáo")
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), "2.1")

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


if __name__ == "__main__":
    unittest.main()
