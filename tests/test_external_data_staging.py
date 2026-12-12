import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from external_data_staging import (
    build_match_report,
    build_dataset_compatibility_audit,
    summarize_class_coverage,
    normalize_horse_name,
    read_external_input,
    stage_records,
    validate_external_record,
)


def external(**overrides):
    row = {
        "source_id": "sample-provider",
        "source_url": "https://example.test/race/2025-10-05/tokyo/11",
        "retrieved_at": "2026-12-12T08:00:00Z",
        "license_status": "review_required",
        "date": "2025-10-05",
        "track": "東京",
        "race_number": 11,
        "horse_number": 3,
        "horse_name": "テスト ホース",
        "individual_last3f": 33.4,
    }
    row.update(overrides)
    return row


class ExternalDataStagingTests(unittest.TestCase):
    def test_compatibility_audit_counts_missing_join_fields_without_inference(self):
        official = [
            {"date": "2025-01-05", "track": "中山", "race_number": 11,
             "horse_number": 2, "horse_name": "サンプル", "individual_last3f": None},
        ]
        replay = [
            {"date": "2025-01-05", "track": "中山", "horse_number": 2,
             "horse_name": "サンプル", "race_class": "3歳以上1勝クラス",
             "individual_last3f": 34.6, "corner_positions": "3-3-3-3"},
        ]
        audit = build_dataset_compatibility_audit(official, replay)
        self.assertEqual(audit["official_results"]["race_identity_ready_count"], 1)
        self.assertEqual(audit["official_results"]["field_counts"]["individual_last3f"], 0)
        self.assertEqual(audit["graded_replay_results"]["field_counts"]["individual_last3f"], 1)
        self.assertEqual(audit["strict_race_join_possible_replay_rows"], 0)
        self.assertEqual(audit["graded_replay_results"]["field_counts"]["race_number"], 0)
        self.assertIn("3歳以上1勝クラス", audit["graded_replay_class_coverage"])
        self.assertEqual(audit["graded_replay_class_coverage"]["3歳以上1勝クラス"]["record_count"], 1)

    def test_coverage_report_counts_lap_and_position_fields_without_inference(self):
        records = [
            {
                "date": "2025-01-05", "track": "中山", "race_number": 11,
                "race_class": "3歳以上1勝クラス",
                "race_lap_times": [12.0, 11.8, 12.1, 12.3],
                "race_last3f": 36.2, "race_last4f": 48.1,
                "individual_last3f": 34.5, "corner_positions": "2-2-2-2",
            },
            {
                "date": "2025-01-12", "track": "中京", "race_number": 10,
                "race_class": "3歳以上2勝クラス",
                "race_lap_times": [12.0, float("nan"), 12.1, 12.3],
                "race_last3f": None, "individual_last3f": None,
            },
            {
                "date": "2025-01-19", "track": "東京", "race_number": 9,
                "race_class": "3歳以上1勝クラス",
                "race_lap_times": None, "race_last4f": 47.8,
                "corner_3": "4",
            },
        ]
        audit = build_dataset_compatibility_audit([], records)
        coverage = audit["graded_replay_results"]
        self.assertEqual(coverage["field_counts"]["race_lap_times"], 2)
        self.assertEqual(coverage["field_counts"]["race_last3f"], 1)
        self.assertEqual(coverage["field_counts"]["race_last4f"], 2)
        self.assertEqual(coverage["lap_analysis_coverage"]["valid_race_lap_array_record_count"], 1)
        self.assertEqual(coverage["lap_analysis_coverage"]["race_closing_3f_or_4f_record_count"], 2)
        self.assertEqual(coverage["lap_analysis_coverage"]["individual_last3f_record_count"], 1)
        self.assertEqual(coverage["lap_analysis_coverage"]["corner_position_record_count"], 2)
        self.assertEqual(coverage["lap_analysis_coverage"]["complete_pace_record_count"], 1)
        self.assertEqual(coverage["lap_analysis_coverage"]["lap_array_length_counts"], {"4": 1})

    def test_class_coverage_counts_distinct_races_and_fields_separately(self):
        records = [
            {"date": "2025-01-05", "track": "中山", "race_number": 11,
             "race_class": "3歳以上1勝クラス", "race_lap_times": [12.0, 12.1, 12.2, 12.3],
             "race_last3f": 36.2, "corner_positions": "2-2-2-2"},
            {"date": "2025-01-05", "track": "中山", "race_number": 11,
             "race_class": "3歳以上1勝クラス", "individual_last3f": 34.5},
            {"date": "2025-01-12", "track": "中京", "race_number": 10,
             "race_class": "3歳以上2勝クラス", "race_last4f": 47.8,
             "corner_3": 4},
            {"race_class": "3歳以上1勝クラス", "race_lap_times": [12.0, 12.1, 12.2, 12.3]},
            {"date": "2025-01-19", "track": "東京", "race_number": 9,
             "race_lap_times": [12.0, 12.1, 12.2, 12.3]},
        ]
        report = summarize_class_coverage(records)
        one_win = report["3歳以上1勝クラス"]
        two_win = report["3歳以上2勝クラス"]
        self.assertEqual(one_win["record_count"], 3)
        self.assertEqual(one_win["distinct_race_count"], 1)
        self.assertEqual(one_win["valid_lap_array_record_count"], 2)
        self.assertEqual(one_win["race_closing_3f_or_4f_record_count"], 1)
        self.assertEqual(one_win["position_record_count"], 1)
        self.assertEqual(one_win["field_coverage_percentages"]["race_lap_times"], 66.7)
        self.assertEqual(one_win["valid_lap_array_coverage_percentage"], 66.7)
        self.assertEqual(one_win["race_closing_3f_or_4f_coverage_percentage"], 33.3)
        self.assertEqual(one_win["position_coverage_percentage"], 33.3)
        self.assertEqual(two_win["record_count"], 1)
        self.assertEqual(two_win["field_coverage_percentages"]["race_last4f"], 100.0)
        self.assertEqual(two_win["distinct_race_count"], 1)
        self.assertEqual(two_win["field_counts"]["race_last4f"], 1)
        self.assertNotIn("race_class", report)

    def test_normalizes_width_and_whitespace_only(self):
        self.assertEqual(normalize_horse_name("ﾃｽﾄ　ﾎｰｽ"), "テストホース")
        self.assertNotEqual(normalize_horse_name("A・B"), normalize_horse_name("AB"))

    def test_validates_and_preserves_external_record(self):
        row = external()
        self.assertEqual(validate_external_record(row), row)
        staged = stage_records([row])
        self.assertEqual(staged["record_count"], 1)
        self.assertEqual(staged["records"][0]["source_url"], row["source_url"])
        self.assertEqual(staged["dataset_type"], "external_race_data_staging")

    def test_rejects_missing_provenance(self):
        for field in ("source_id", "source_url", "retrieved_at", "license_status"):
            with self.subTest(field=field):
                row = external()
                row.pop(field)
                with self.assertRaisesRegex(ValueError, "Missing required fields"):
                    validate_external_record(row)

    def test_rejects_invalid_license_status_and_non_https_url(self):
        with self.assertRaisesRegex(ValueError, "license_status"):
            validate_external_record(external(license_status="maybe"))
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            validate_external_record(external(source_url="http://example.test/x"))

    def test_rejects_invalid_race_and_individual_time(self):
        for changes in (
            {"date": "2025-02-30"},
            {"track": "不明"},
            {"race_number": 13},
            {"horse_number": 19},
            {"distance": 700},
            {"individual_last3f": 61.0},
            {"individual_last3f": float("nan")},
            {"individual_last3f": float("inf")},
            {"individual_last3f": float("-inf")},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    validate_external_record(external(**changes))

    def test_exact_candidate_requires_race_and_horse_identity(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": "11",
            "horse_number": 3, "horse_name": "テストホース",
        }]
        report = build_match_report([external()], official)
        self.assertEqual(report[0]["match_status"], "exact_candidate")
        self.assertEqual(report[0]["identity_conflicts"], [])
        self.assertFalse(report[0]["eligible_for_production_review"])

    def test_name_only_never_matches(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": 11,
            "horse_name": "テスト ホース",
        }]
        report = build_match_report([external(horse_number=None)], official)
        self.assertEqual(report[0]["match_status"], "insufficient_horse_identity")

    def test_ambiguous_candidates_are_not_auto_merged(self):
        official = [
            {"date": "2025-10-05", "track": "東京", "race_number": 11,
             "horse_number": 3, "horse_name": "テストホース"},
            {"date": "2025-10-05", "track": "東京", "race_number": 11,
             "horse_number": 3, "horse_name": "テスト ホース"},
        ]
        report = build_match_report([external()], official)
        self.assertEqual(report[0]["match_status"], "ambiguous")
        self.assertEqual(report[0]["candidate_count"], 2)

    def test_exact_registration_number_is_preferred(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": 11,
            "horse_registration_number": "2020-12345",
            "horse_number": 8, "horse_name": "別名",
        }]
        report = build_match_report(
            [external(horse_registration_number="2020-12345")], official
        )
        self.assertEqual(report[0]["match_status"], "identity_conflict")
        self.assertEqual(report[0]["identity_conflicts"], ["horse_name", "horse_number"])
        self.assertFalse(report[0]["eligible_for_production_review"])

    def test_registration_match_reports_identity_and_value_conflicts(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": 11,
            "horse_registration_number": "2020-12345",
            "horse_number": 8, "horse_name": "公式馬名",
            "distance": 1600, "going": "良",
        }]
        report = build_match_report(
            [external(
                horse_registration_number="2020-12345",
                horse_number=3, horse_name="外部馬名",
                distance=1800, going="稍重", license_status="approved",
            )],
            official,
        )[0]
        self.assertEqual(report["match_status"], "identity_conflict")
        self.assertEqual(report["identity_conflicts"], ["horse_name", "horse_number"])
        self.assertEqual(report["value_conflicts"], ["distance", "going"])
        self.assertFalse(report["eligible_for_production_review"])

    def test_value_conflict_blocks_production_review_even_when_identity_matches(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": 11,
            "horse_number": 3, "horse_name": "テストホース", "distance": 1600,
        }]
        report = build_match_report(
            [external(license_status="approved", distance=1800)], official
        )[0]
        self.assertEqual(report["match_status"], "exact_candidate")
        self.assertEqual(report["value_conflicts"], ["distance"])
        self.assertFalse(report["eligible_for_production_review"])

    def test_license_approval_is_separate_from_match(self):
        official = [{
            "date": "2025-10-05", "track": "東京", "race_number": 11,
            "horse_number": 3, "horse_name": "テストホース",
        }]
        report = build_match_report(
            [external(license_status="approved")], official
        )
        self.assertTrue(report[0]["eligible_for_production_review"])


    def test_reads_canonical_csv_and_preserves_japanese_fields(self):
        header = "source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_number,horse_name,individual_last3f\n"
        row = "sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,3,テストホース,33.4\n"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(header + row, encoding="utf-8-sig")
            records = read_external_input(path)
        self.assertEqual(records[0]["track"], "東京")
        self.assertEqual(records[0]["horse_name"], "テストホース")
        self.assertEqual(stage_records(records)["record_count"], 1)

    def test_reads_cp932_csv_export(self):
        content = (
            "source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name\n"
            "sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テストホース\n"
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_bytes(content.encode("cp932"))
            records = read_external_input(path)
        self.assertEqual(records[0]["horse_name"], "テストホース")

    def test_csv_requires_canonical_columns_and_does_not_guess(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text("date,track,horse_name\n2025-10-05,東京,テストホース\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing required columns"):
                read_external_input(path)

    def test_csv_blank_optional_values_become_null(self):
        content = (
            "source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,horse_number\n"
            "sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テストホース,\n"
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            record = read_external_input(path)[0]
        self.assertIsNone(record["horse_number"])


    def test_csv_rejects_duplicate_headers(self):
        content = """source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,horse_name
sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テスト,別名
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicates"):
                read_external_input(path)

    def test_csv_rejects_unknown_columns_instead_of_guessing(self):
        content = """source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,上がり3F
sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テスト,33.4
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown columns"):
                read_external_input(path)

    def test_csv_rejects_rows_with_too_few_or_too_many_values(self):
        header = "source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name\n"
        for row in (
            "sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11\n",
            "sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テスト,extra\n",
        ):
            with self.subTest(row=row), TemporaryDirectory() as directory:
                path = Path(directory) / "records.csv"
                path.write_text(header + row, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "expected"):
                    read_external_input(path)

    def test_csv_rejects_empty_header_names(self):
        content = """source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,
sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テスト,
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must not be empty"):
                read_external_input(path)

    def test_validates_race_lap_arrays_and_race_level_closing_times(self):
        row = external(
            race_lap_times=[12.1, 11.8, 12.0, 12.4, 11.9],
            race_last3f=35.1,
            race_last4f=47.2,
            corner_positions="3-3-2-2",
        )
        self.assertEqual(validate_external_record(row)["race_lap_times"], row["race_lap_times"])
        for laps in ([12.0, float("nan"), 11.0, 12.0],
                     [12.0, 41.0, 11.0, 12.0],
                     [12.0, 11.0, 12.0],
                     "12.0-11.0-12.0-12.0"):
            with self.subTest(laps=laps):
                with self.assertRaises(ValueError):
                    validate_external_record(external(race_lap_times=laps))
        for value in (float("nan"), float("inf"), 61.0):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    validate_external_record(external(race_last3f=value))

    def test_csv_parses_race_lap_times_as_json_array(self):
        content = """source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,race_lap_times,race_last3f,corner_positions
sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テストホース,"[12.1,11.8,12.0,12.4]",35.9,3-3-2-2
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            record = read_external_input(path)[0]
        self.assertEqual(record["race_lap_times"], [12.1, 11.8, 12.0, 12.4])
        self.assertEqual(record["race_last3f"], "35.9")

    def test_csv_rejects_malformed_race_lap_json(self):
        content = """source_id,source_url,retrieved_at,license_status,date,track,race_number,horse_name,race_lap_times
sample-provider,https://example.test/race,2026-12-12T08:00:00Z,review_required,2025-10-05,東京,11,テストホース,not-json
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "race_lap_times must be a JSON array"):
                read_external_input(path)


if __name__ == "__main__":
    unittest.main()
