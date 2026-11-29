import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import import_results


class ImportResultsTests(unittest.TestCase):

    def test_main_revalidates_saved_ocr_records_before_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            catalog.write_text(json.dumps({"items": []}), encoding="utf-8")
            output.write_text(json.dumps({"records": [], "processed_sources": []}), encoding="utf-8")
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "sanitize_existing_records", return_value=[]) as sanitize, \
                 patch.object(import_results, "rejected_legacy_ocr_sources", return_value=set()) as rejected, \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()
            sanitize.assert_called_once_with([])
            rejected.assert_called_once_with([])

    def test_legacy_ocr_sources_missing_distance_are_requeued(self):
        records = [
            {
                "source_url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo2.pdf",
                "distance": None,
                "extraction_status": "ocr_fallback_basic_fields",
            },
            {
                "source_url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2nakayama3.pdf",
                "distance": 1600,
                "extraction_status": "ocr_fallback_basic_fields",
            },
            {
                "source_url": "manual.pdf",
                "distance": None,
                "extraction_status": "manual",
            },
        ]
        self.assertEqual(
            import_results.legacy_ocr_sources_missing_distance(records),
            {"https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo2.pdf"},
        )

    def test_main_requeues_processed_legacy_ocr_source_missing_distance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            url = "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo2.pdf"
            saved_row = {
                "source_url": url, "date": "2026-04-26", "track": "東京",
                "race_number": 2, "horse_number": 1, "frame": 1,
                "finish_time": "1:39.5", "finish_time_seconds": 99.5,
                "declared_field_size": 1, "headcount_verified": True,
                "distance": None, "extraction_status": "ocr_fallback_basic_fields",
            }
            catalog.write_text(json.dumps({"items": [{"url": url}]}), encoding="utf-8")
            output.write_text(json.dumps({
                "records": [saved_row], "processed_sources": [url],
            }), encoding="utf-8")
            fresh_row = {**saved_row, "distance": 1600}
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=[fresh_row]) as download, \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()
            download.assert_called_once_with(url)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["records"][0]["distance"], 1600)
            self.assertEqual(result["processed_sources"], [url])

    def test_sanitize_existing_records_drops_invalid_legacy_ocr_race(self):
        ordinary = {"source_url": "manual", "horse_number": 1}
        invalid_ocr = [
            {
                "source_url": "ocr.pdf", "date": "2026-09-26",
                "race_number": 7, "horse_number": number, "frame": frame,
                "declared_field_size": 2,
                "extraction_status": "ocr_fallback_basic_fields",
            }
            for number, frame in ((1, 1), (1, 1))
        ]
        valid_ocr = [
            {
                "source_url": "valid.pdf", "date": "2026-09-26",
                "race_number": 1, "horse_number": number, "frame": number,
                "declared_field_size": 2,
                "headcount_verified": True,
                "track": "東京",
                "extraction_status": "ocr_fallback_basic_fields",
            }
            for number in (1, 2)
        ]
        source_rows = [ordinary, *invalid_ocr, *valid_ocr]
        cleaned = import_results.sanitize_existing_records(source_rows)
        self.assertEqual(
            import_results.rejected_legacy_ocr_sources(source_rows),
            {"ocr.pdf"},
        )
        self.assertEqual(len(cleaned), 3)
        self.assertEqual(cleaned[0], ordinary)
        self.assertEqual({row["horse_number"] for row in cleaned[1:]}, {1, 2})
        self.assertTrue(all(row["source_url"] == "valid.pdf" for row in cleaned[1:]))


    def test_sanitize_existing_ocr_rejects_identity_conflicting_with_official_pdf_url(self):
        official_url = (
            "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo2.pdf"
        )

        def rows(source_url, date, track):
            return [
                {
                    "source_url": source_url,
                    "date": date,
                    "track": track,
                    "race_number": 2,
                    "horse_number": number,
                    "frame": number,
                    "finish_time": "1:39.5",
                    "finish_time_seconds": 99.5,
                    "declared_field_size": 2,
                    "headcount_verified": True,
                    "extraction_status": "ocr_fallback_basic_fields",
                }
                for number in (1, 2)
            ]

        stale = rows(official_url, "2076-04-26", "中山")
        correct = rows(official_url, "2026-04-26", "東京")
        noncanonical = rows("https://example.test/result.pdf", "2076-04-26", "中山")
        saved = [*stale, *correct, *noncanonical]

        cleaned = import_results.sanitize_existing_records(saved)

        self.assertEqual(
            import_results.rejected_legacy_ocr_sources(saved),
            {official_url},
        )
        self.assertEqual(len(cleaned), 4)
        self.assertEqual(
            {(row["source_url"], row["date"], row["track"]) for row in cleaned},
            {
                (official_url, "2026-04-26", "東京"),
                ("https://example.test/result.pdf", "2076-04-26", "中山"),
            },
        )

    def test_main_retries_processed_sources_without_retained_validated_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            url = "https://example.test/previously-accepted-but-now-rejected.pdf"
            catalog.write_text(json.dumps({"items": [{"url": url}]}), encoding="utf-8")
            output.write_text(json.dumps({
                "records": [],
                "processed_sources": [url],
            }), encoding="utf-8")

            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=[]) as download, \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()

            download.assert_called_once_with(url)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["processed_sources"], [])
            self.assertEqual(saved["import_failures"][0]["url"], url)
            self.assertEqual(saved["import_failures"][0]["attempts"], 1)

    def test_sanitize_existing_ocr_rejects_missing_race_identity(self):
        incomplete = [
            {
                "source_url": "missing-identity.pdf",
                "date": None,
                "track": None,
                "race_number": 1,
                "horse_number": number,
                "frame": number,
                "declared_field_size": 2,
                "extraction_status": "ocr_fallback_basic_fields",
            }
            for number in (1, 2)
        ]
        self.assertEqual(import_results.sanitize_existing_records(incomplete), [])

    def test_quality_report_counts_race_warnings_and_missing_fields(self):
        records = [
            {
                "source_url": "https://example.test/a.pdf",
                "race_number": 1,
                "date": "2026-11-08",
                "horse_number": 2,
                "race_validation_warnings": ["duplicate_horse_number:2"],
                "track": "東京",
                "distance": 1600,
                "going": "良",
                "finish_time_seconds": 99.0,
            },
            {
                "source_url": "https://example.test/a.pdf",
                "race_number": 1,
                "date": "2026-11-08",
                "horse_number": 2,
                "race_validation_warnings": ["duplicate_horse_number:2"],
                "track": "東京",
                "distance": 1600,
                "going": "良",
                "finish_time_seconds": None,
                "runner_validation_warnings": ["invalid_finish_time_seconds"],
            },
            {
                "source_url": "https://example.test/b.pdf",
                "race_number": 2,
                "date": None,
                "horse_number": 1,
                "race_validation_warnings": [],
                "track": None,
                "distance": None,
                "finish_time_seconds": None,
            },
        ]
        report = import_results.build_quality_report(records)
        self.assertEqual(report["race_count"], 2)
        self.assertEqual(report["warning_race_count"], 1)
        self.assertEqual(report["duplicate_number_race_count"], 1)
        self.assertEqual(report["records_missing_date"], 1)
        self.assertEqual(report["records_missing_track"], 1)
        self.assertEqual(report["records_missing_distance"], 1)
        self.assertEqual(report["records_missing_going"], 1)
        self.assertEqual(report["records_missing_finish_time"], 2)
        self.assertEqual(report["records_with_invalid_finish_time"], 1)
        self.assertEqual(report["records_with_individual_last3f"], 0)
        self.assertEqual(report["records_missing_individual_last3f"], 3)
        self.assertEqual(report["records_with_horse_registration_number"], 0)
        self.assertEqual(report["records_missing_horse_registration_number"], 3)

    def test_failed_source_is_recorded_and_remains_retryable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            catalog.write_text(json.dumps({"items": [
                {"url": "https://example.test/fail.pdf"},
                {"url": "https://example.test/good.pdf", "expected_race_numbers": [1]},
            ]}), encoding="utf-8")

            extracted = [{
                "source_url": "https://example.test/good.pdf",
                "race_number": 1,
                "horse_number": 1,
                "horse_name": "テストホース",
                "finish": 1,
                "declared_field_size": 1,
            }]
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract",
                              side_effect=[RuntimeError("temporary network error"), extracted]), \
                 patch("sys.argv", ["import_results.py", "--limit", "2"]):
                import_results.main()

            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["processed_sources"], ["https://example.test/good.pdf"])
            self.assertEqual(len(saved["import_failures"]), 1)
            self.assertEqual(saved["import_failures"][0]["url"], "https://example.test/fail.pdf")
            self.assertEqual(saved["import_failures"][0]["attempts"], 1)
            self.assertEqual(saved["record_count"], 1)

    def test_empty_extraction_is_recorded_but_not_marked_processed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            url = "https://example.test/empty.pdf"
            catalog.write_text(json.dumps({"items": [{"url": url}]}), encoding="utf-8")

            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=[]), \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()

            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["processed_sources"], [])
            self.assertEqual(saved["import_failures"][0]["attempts"], 1)
            self.assertIn("no_runner_records", saved["import_failures"][0]["error"])


    def test_new_sources_are_imported_before_retrying_old_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            failed_url = "https://example.test/previously-failed.pdf"
            new_url = "https://example.test/new.pdf"
            catalog.write_text(json.dumps({"items": [
                {"url": failed_url}, {"url": new_url, "expected_race_numbers": [1]},
            ]}), encoding="utf-8")
            output.write_text(json.dumps({
                "records": [],
                "processed_sources": [],
                "import_failures": [{
                    "url": failed_url,
                    "attempts": 3,
                    "last_attempt_utc": "2026-11-13T00:00:00+00:00",
                    "error": "temporary error",
                }],
            }), encoding="utf-8")
            extracted = [{
                "source_url": new_url,
                "race_number": 1,
                "horse_number": 1,
                "horse_name": "新規取込馬",
                "finish": 1,
                "declared_field_size": 1,
            }]
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=extracted) as download, \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()

            download.assert_called_once_with(new_url)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["processed_sources"], [new_url])
            self.assertEqual(saved["import_failures"][0]["url"], failed_url)


    def test_quality_report_ignores_malformed_warning_fields(self):
        records = [
            {
                "source_url": "https://example.test/malformed.pdf",
                "race_number": 1,
                "date": "2026-11-08",
                "race_validation_warnings": None,
                "runner_validation_warnings": "invalid_finish_time_seconds",
            },
            {
                "source_url": "https://example.test/malformed.pdf",
                "race_number": 1,
                "date": "2026-11-08",
                "race_validation_warnings": "not-a-list",
                "runner_validation_warnings": None,
            },
        ]
        report = import_results.build_quality_report(records)
        self.assertEqual(report["race_count"], 1)
        self.assertEqual(report["warning_race_count"], 0)
        self.assertEqual(report["records_with_invalid_finish_time"], 0)


class SourceCompletenessTests(unittest.TestCase):

    def _rows(self, race_number=1, horse_numbers=(1, 2), declared=2):
        return [
            {"source_url": "https://example.test/results.pdf",
             "date": "2026-11-14", "track": "東京",
             "race_number": race_number, "horse_number": number,
             "declared_field_size": declared, "horse_name": f"horse-{number}"}
            for number in horse_numbers
        ]

    def test_complete_requires_official_race_inventory(self):
        rows = self._rows(1) + self._rows(2)
        self.assertEqual(
            import_results.assess_source_completeness(rows, [1, 2])["status"],
            "complete",
        )

    def test_missing_race_is_incomplete(self):
        result = import_results.assess_source_completeness(self._rows(1), [1, 2])
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("race_inventory_mismatch", result["reasons"])

    def test_missing_runner_is_incomplete(self):
        result = import_results.assess_source_completeness(
            self._rows(horse_numbers=(1,), declared=2), [1]
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("race_1_field_size_or_number_mismatch", result["reasons"])

    def test_duplicate_runner_number_is_incomplete(self):
        result = import_results.assess_source_completeness(
            self._rows(horse_numbers=(1, 1), declared=2), [1]
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertIn("race_1_duplicate_horse_number", result["reasons"])

    def test_missing_inventory_is_unverified(self):
        result = import_results.assess_source_completeness(self._rows(), None)
        self.assertEqual(result["status"], "unverified")

    def test_better_duplicate_is_retained(self):
        good = {"source_url": "u", "race_number": 1, "horse_number": 1,
                "horse_name": "A", "finish": 1, "runner_validation_warnings": []}
        partial = {"source_url": "u", "race_number": 1, "horse_number": 1,
                   "horse_name": "A", "runner_validation_warnings": ["bad"]}
        self.assertEqual(import_results.deduplicate_records([good, partial]), [good])

    def test_duplicate_catalog_urls_are_processed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            url = "https://example.test/duplicate.pdf"
            catalog.write_text(json.dumps({"items": [
                {"url": url, "expected_race_numbers": [1]},
                {"url": url, "expected_race_numbers": [1]},
            ]}), encoding="utf-8")
            extracted = self._rows()
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=extracted) as download, \
                 patch("sys.argv", ["import_results.py", "--limit", "2"]):
                import_results.main()
            download.assert_called_once_with(url)
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["processed_sources"], [url])



if __name__ == "__main__":
    unittest.main()
