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

    def test_filter_removes_only_exact_officially_confirmed_obstacle_races(self):
        confirmed = [
            {
                "source_url": url,
                "race_number": race_number,
                "distance": 3390,
                "surface": "芝",
                "extraction_status": "ocr_fallback_basic_fields",
            }
            for url, race_number in import_results.CONFIRMED_OBSTACLE_RACES
        ]
        same_source_flat_race = {
            "source_url": confirmed[0]["source_url"],
            "race_number": 10,
            "distance": 1000,
            "surface": "ダート",
        }
        same_race_number_other_source = {
            "source_url": "https://example.test/other.pdf",
            "race_number": 4,
            "distance": 1600,
            "surface": "芝",
        }
        kept = import_results.filter_flat_race_records(
            [*confirmed, same_source_flat_race, same_race_number_other_source]
        )
        self.assertEqual(
            kept,
            [same_source_flat_race, same_race_number_other_source],
        )

    def test_audited_pdf_date_correction_requires_exact_source_race_and_original_date(self):
        source = "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1kyoto6.pdf"
        rows = [
            {"source_url": source, "race_number": 10, "date": "2026-01-07", "horse_number": 1, "distance": None},
            {"source_url": source, "race_number": 8, "date": "2026-01-07", "horse_number": 2, "distance": 1800},
            {"source_url": source, "race_number": 10, "date": "2026-01-17", "horse_number": 3, "distance": None},
            {"source_url": "https://example.test/other.pdf", "race_number": 10, "date": "2026-01-07", "horse_number": 4, "distance": None},
        ]
        corrected = import_results.apply_audited_pdf_date_corrections(rows)
        self.assertEqual(corrected[0]["date"], "2026-01-17")
        self.assertEqual(corrected[0]["date_original_ocr"], "2026-01-07")
        self.assertEqual(corrected[0]["date_correction_source"], "official_pdf_html_coverage_audit")
        self.assertIsNone(corrected[0]["distance"])
        self.assertEqual([row["date"] for row in corrected[1:]], [
            "2026-01-07", "2026-01-17", "2026-01-07"
        ])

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

    def test_main_prioritizes_processed_ocr_source_missing_distance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            ordinary_url = "https://example.test/new-source.pdf"
            repair_url = "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo2.pdf"
            saved_row = {
                "source_url": repair_url, "date": "2026-04-26", "track": "東京",
                "race_number": 2, "horse_number": 1, "frame": 1,
                "finish_time": "1:39.5", "finish_time_seconds": 99.5,
                "declared_field_size": 1, "headcount_verified": True,
                "distance": None, "extraction_status": "ocr_fallback_basic_fields",
            }
            catalog.write_text(json.dumps({"items": [
                {"url": ordinary_url}, {"url": repair_url},
            ]}), encoding="utf-8")
            output.write_text(json.dumps({
                "records": [saved_row], "processed_sources": [repair_url],
            }), encoding="utf-8")
            fresh_row = {**saved_row, "distance": 1600}
            with patch.object(import_results, "CATALOG", catalog), \
                 patch.object(import_results, "OUTPUT", output), \
                 patch.object(import_results, "download_and_extract", return_value=[fresh_row]) as download, \
                 patch("sys.argv", ["import_results.py", "--limit", "1"]):
                import_results.main()
            download.assert_called_once_with(repair_url)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["records"][0]["distance"], 1600)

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

    def test_quality_report_validates_lap_vectors_against_distance_per_race(self):
        records = [
            {"source_url": "valid.pdf", "race_number": 1, "date": "2026-11-01",
             "distance": 1200, "race_lap_times": [12, 12, 12, 12, 12, 12]},
            {"source_url": "valid.pdf", "race_number": 1, "date": "2026-11-01",
             "distance": 1200, "race_lap_times": [12, 12, 12, 12, 12, 12]},
            {"source_url": "conflict.pdf", "race_number": 2, "date": "2026-11-01",
             "distance": 1200, "race_lap_times": [12, 12, 12, 12, 12, 12]},
            {"source_url": "conflict.pdf", "race_number": 2, "date": "2026-11-01",
             "distance": 1200, "race_lap_times": [12, 12, 12, 12, 12, 13]},
            {"source_url": "mismatch.pdf", "race_number": 3, "date": "2026-11-01",
             "distance": 1600, "race_lap_times": [12, 12, 12, 12, 12, 12]},
            {"source_url": "missing-distance.pdf", "race_number": 4, "date": "2026-11-01",
             "distance": None, "race_lap_times": [12, 12, 12, 12, 12, 12]},
            {"source_url": "missing.pdf", "race_number": 5, "date": "2026-11-01",
             "distance": 1200, "race_lap_times": None},
        ]
        report = import_results.build_quality_report(records)
        self.assertEqual(report["race_count"], 5)
        self.assertEqual(report["races_with_lap_data"], 4)
        self.assertEqual(report["races_with_valid_lap_data"], 1)
        self.assertEqual(report["races_with_invalid_lap_data"], 2)
        self.assertEqual(report["races_with_conflicting_lap_data"], 1)
        self.assertEqual(report["races_with_lap_data_missing_distance"], 1)
        self.assertEqual(report["races_with_lap_split_distance_mismatch"], 1)
        self.assertEqual(report["races_missing_lap_data"], 1)
        self.assertEqual(report["records_with_race_lap_times"], 6)
        self.assertEqual(report["records_missing_race_lap_times"], 1)

    def test_failed_source_is_recorded_and_remains_retryable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            catalog.write_text(json.dumps({"items": [
                {"url": "https://example.test/fail.pdf"},
                {"url": "https://example.test/good.pdf"},
            ]}), encoding="utf-8")

            extracted = [{
                "source_url": "https://example.test/good.pdf",
                "race_number": 1,
                "horse_number": 3,
                "horse_name": "テストホース",
                "finish": 1,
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
            self.assertIn("No runner rows recognized", saved["import_failures"][0]["error"])


    def test_new_sources_are_imported_before_retrying_old_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            output = root / "race_results.json"
            failed_url = "https://example.test/previously-failed.pdf"
            new_url = "https://example.test/new.pdf"
            catalog.write_text(json.dumps({"items": [
                {"url": failed_url}, {"url": new_url},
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


    def test_pdf_html_match_audit_separates_exact_matches_from_enrichment(self):
        pdf_rows = [
            {"date": "2026-12-06", "track": "阪神", "race_number": 1,
             "horse_number": 1, "horse_name": "一致馬", "distance": 1600},
            {"date": "2026-12-06", "track": "阪神", "race_number": 1,
             "horse_number": 2, "horse_name": "OCR誤読", "distance": 1600},
            {"date": "2026-12-06", "track": "阪神", "race_number": 2,
             "horse_number": 1, "horse_name": "未照合馬"},
            {"date": "2026-12-06", "track": "阪神", "race_number": 3,
             "horse_number": 1, "horse_name": "重複キー馬"},
            {"date": "2026-12-06", "track": "阪神",
             "horse_number": 4, "horse_name": "キー欠損馬"},
        ]
        html_rows = [
            {"date": "2026-12-06", "track": "阪神", "race_number": 1,
             "horse_number": 1, "horse_name": "一致馬"},
            {"date": "2026-12-06", "track": "阪神", "race_number": 1,
             "horse_number": 2, "horse_name": "正しい馬名"},
            {"date": "2026-12-06", "track": "阪神", "race_number": 3,
             "horse_number": 1, "horse_name": "重複キー馬"},
            {"date": "2026-12-06", "track": "阪神", "race_number": 3,
             "horse_number": 1, "horse_name": "重複キー馬"},
        ]
        _, report = import_results.enrich_pdf_records_from_html(pdf_rows, html_rows)
        self.assertEqual(report["pdf_rows_exact_runner_identity_matches"], 2)
        self.assertEqual(report["pdf_rows_matched_and_enriched"], 1)
        self.assertEqual(report["pdf_rows_unmatched"], 3)
        self.assertEqual(report["pdf_rows_without_html_runner_candidate"], 1)
        self.assertEqual(report["pdf_rows_with_horse_name_conflict"], 1)
        self.assertEqual(report["pdf_rows_with_ambiguous_html_runner_key"], 1)
        self.assertEqual(report["pdf_rows_missing_runner_identity_key"], 1)


if __name__ == "__main__":
    unittest.main()

    def test_pdf_retry_backoff_for_unsupported_and_forbidden_sources(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        no_rows = {
            "error": "No runner rows recognized",
            "parser_revision": import_results.PARSER_REVISION,
            "last_attempt_utc": "2026-12-01T00:00:00+00:00",
        }
        self.assertFalse(import_results.failure_is_retryable(no_rows, now=now))
        no_rows["last_attempt_utc"] = "2026-11-01T00:00:00+00:00"
        self.assertTrue(import_results.failure_is_retryable(no_rows, now=now))
        forbidden = {
            "error": "HTTPError: HTTP Error 403: Forbidden",
            "parser_revision": import_results.PARSER_REVISION,
            "last_attempt_utc": "2026-12-10T00:00:00+00:00",
        }
        self.assertFalse(import_results.failure_is_retryable(forbidden, now=now))
        forbidden["last_attempt_utc"] = "2026-11-01T00:00:00+00:00"
        self.assertTrue(import_results.failure_is_retryable(forbidden, now=now))

    def test_pdf_retry_backoff_retries_old_parser_errors_immediately(self):
        failure = {
            "error": "NameError: name 'source_url' is not defined",
            "parser_revision": "older-parser",
            "last_attempt_utc": "2026-12-13T23:00:00+00:00",
        }
        self.assertTrue(import_results.failure_is_retryable(failure))
        self.assertEqual(import_results.retry_delay_days("No runner rows recognized"), 30)
        self.assertEqual(import_results.retry_delay_days("HTTP Error 403"), 14)
        self.assertEqual(import_results.retry_delay_days("TimeoutError"), 1)

    def test_existing_unsupported_and_forbidden_failures_get_current_revision(self):
        no_rows = {"error": "No runner rows recognized"}
        forbidden = {"error": "HTTP Error 403"}
        old_parser_bug = {"error": "NameError: name 'source_url' is not defined"}
        import_results.stamp_failure_revision(no_rows)
        import_results.stamp_failure_revision(forbidden)
        import_results.stamp_failure_revision(old_parser_bug)
        self.assertEqual(no_rows["parser_revision"], import_results.PARSER_REVISION)
        self.assertEqual(forbidden["parser_revision"], import_results.PARSER_REVISION)
        self.assertNotIn("parser_revision", old_parser_bug)

