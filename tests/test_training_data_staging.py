import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from training_data_staging import read_training_input, stage_training_records, validate_training_record, link_training_to_future_races


def workout(**overrides):
    row = {
        "source_id": "authorized-provider-export",
        "source_url": "https://provider.example/workout/123",
        "retrieved_at": "2026-12-13T09:00:00+09:00",
        "license_status": "review_required",
        "training_date": "2026-12-10",
        "horse_name": "テストホース",
        "horse_profile_id": "pw01dud10-2023/107074-0E",
        "course_type": "坂路",
        "training_center": "栗東",
        "cumulative_4f_seconds": 52.1,
        "cumulative_3f_seconds": 38.4,
        "cumulative_2f_seconds": 25.1,
        "cumulative_1f_seconds": 12.3,
    }
    row.update(overrides)
    return row


class TrainingDataStagingTests(unittest.TestCase):
    def test_validates_and_preserves_provenance_and_profile_id(self):
        row = workout()
        self.assertEqual(validate_training_record(row), row)
        staged = stage_training_records([row])
        self.assertEqual(staged["dataset_type"], "external_horse_training_staging")
        self.assertEqual(staged["record_count"], 1)
        self.assertFalse(staged["production_imported"])
        self.assertEqual(staged["records"][0]["horse_profile_id"], row["horse_profile_id"])
        self.assertEqual(staged["license_status_counts"], {"review_required": 1})
        self.assertEqual(staged["analysis_eligible_record_count"], 0)
        self.assertEqual(staged["analysis_eligible_records"], [])

    def test_requires_verified_horse_identity_not_name_only(self):
        with self.assertRaisesRegex(ValueError, "verified"):
            validate_training_record(workout(horse_profile_id=None, horse_registration_number=None))

    def test_rejects_invalid_profile_id(self):
        with self.assertRaisesRegex(ValueError, "verified JRA profile ID"):
            validate_training_record(workout(horse_profile_id="same-name-only"))

    def test_rejects_non_monotonic_cumulative_times(self):
        with self.assertRaisesRegex(ValueError, "must decrease"):
            validate_training_record(workout(cumulative_3f_seconds=53.0, cumulative_2f_seconds=54.0))

    def test_rejects_non_finite_and_out_of_range_times(self):
        for value in (float("nan"), float("inf"), 181):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "finite and within"):
                    validate_training_record(workout(cumulative_4f_seconds=value))

    def test_only_approved_records_are_exposed_for_analysis(self):
        approved = workout(license_status="approved", source_record_id="approved")
        review = workout(license_status="review_required", source_record_id="review")
        restricted = workout(license_status="restricted", source_record_id="restricted")
        staged = stage_training_records([approved, review, restricted])
        self.assertEqual(staged["record_count"], 3)
        self.assertEqual(staged["analysis_eligible_record_count"], 1)
        self.assertEqual(staged["analysis_eligible_records"], [approved])

    def test_requires_timezone_aware_retrieval_timestamp(self):
        with self.assertRaisesRegex(ValueError, "explicit timezone"):
            validate_training_record(workout(retrieved_at="2026-12-13T09:00:00"))

    def test_validates_registration_number_format(self):
        row = workout(horse_profile_id=None, horse_registration_number="123")
        with self.assertRaisesRegex(ValueError, "valid JRA registration number"):
            validate_training_record(row)
        valid = workout(horse_profile_id=None, horse_registration_number="2020-12345")
        self.assertEqual(validate_training_record(valid), valid)

    def test_links_approved_workouts_to_future_flat_race_by_profile_id(self):
        workout_row = workout(license_status="approved")
        staging = stage_training_records([workout_row])
        races = [
            {"date": "2026-12-12", "surface": "芝", "race_class": "3歳以上1勝クラス",
             "horse_profile_id": workout_row["horse_profile_id"], "horse_name": "テストホース",
             "finish": 2, "individual_last3f": 34.1},
            {"date": "2026-12-12", "surface": "芝", "race_class": "障害未勝利",
             "horse_profile_id": workout_row["horse_profile_id"]},
            {"date": "2026-12-09", "surface": "芝", "race_class": "3歳以上1勝クラス",
             "horse_profile_id": workout_row["horse_profile_id"]},
        ]
        linked = link_training_to_future_races(staging, races)
        self.assertEqual(linked["matched_pair_count"], 1)
        self.assertEqual(linked["links"][0]["days_before_race"], 2)
        self.assertEqual(linked["links"][0]["race_individual_last3f"], 34.1)

    def test_does_not_join_by_name_or_across_identifier_types(self):
        staging = stage_training_records([workout(license_status="approved")])
        race = {"date": "2026-12-12", "surface": "ダート", "race_class": "3歳以上2勝クラス",
                "horse_registration_number": "2020-12345", "horse_name": "テストホース"}
        self.assertEqual(link_training_to_future_races(staging, [race])["matched_pair_count"], 0)

    def test_excludes_races_outside_training_window(self):
        staging = stage_training_records([workout(license_status="approved")])
        race = {"date": "2027-01-01", "surface": "芝", "race_class": "3歳以上1勝クラス",
                "horse_profile_id": "pw01dud10-2023/107074-0E"}
        result = link_training_to_future_races(staging, [race])
        self.assertEqual(result["matched_pair_count"], 0)
        self.assertEqual(result["unmatched_approved_training_record_count"], 1)

    def test_rejects_unapproved_or_missing_provenance_values(self):
        with self.assertRaisesRegex(ValueError, "Invalid license_status"):
            validate_training_record(workout(license_status="publicly-visible"))
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            validate_training_record(workout(source_url="http://provider.example/x"))

    def test_reads_csv_without_guessing_provider_fields(self):
        row = workout()
        with TemporaryDirectory() as temp:
            path = Path(temp) / "training.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            parsed = read_training_input(path)
        self.assertEqual(parsed[0]["horse_profile_id"], row["horse_profile_id"])
        self.assertEqual(parsed[0]["cumulative_4f_seconds"], "52.1")

    def test_rejects_unknown_csv_columns(self):
        row = workout(unverified_ai_score=99)
        with TemporaryDirectory() as temp:
            path = Path(temp) / "training.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            with self.assertRaisesRegex(ValueError, "unknown columns"):
                read_training_input(path)

    def test_reports_duplicate_candidates_without_deduplicating_records(self):
        row = workout(source_record_id="abc")
        staged = stage_training_records([row, dict(row)])
        self.assertEqual(staged["record_count"], 2)
        self.assertEqual(staged["duplicate_candidate_count"], 1)


    def test_accepts_bloodline_number_as_exact_identity_without_guessing_name(self):
        row = workout(license_status="approved", horse_profile_id=None, horse_bloodline_number="2020101234", horse_name=None)
        staged = stage_training_records([row])
        race = {"date": "2026-12-12", "surface": "芝", "race_class": "3歳以上1勝クラス",
                "horse_bloodline_number": "2020101234", "horse_name": None}
        linked = link_training_to_future_races(staged, [race])
        self.assertEqual(linked["matched_pair_count"], 1)
        self.assertEqual(linked["links"][0]["identity_type"], "bloodline")

    def test_does_not_link_different_bloodline_numbers(self):
        row = workout(horse_profile_id=None, horse_bloodline_number="2020101234", horse_name=None)
        staged = stage_training_records([row])
        race = {"date": "2026-12-12", "surface": "芝", "race_class": "3歳以上1勝クラス",
                "horse_bloodline_number": "2020109999"}
        self.assertEqual(link_training_to_future_races(staged, [race])["matched_pair_count"], 0)


    def test_link_preserves_training_lap_splits_and_source_provenance(self):
        row = workout(
            license_status="approved",
            source_record_id="HC:0:2026-12-10:0600:2020101234",
            jv_record_type="HC",
            jv_course_code="0",
            jv_direction_code="0",
            lap_4f_to_3f_seconds=13.2,
            lap_3f_to_2f_seconds=13.3,
            lap_2f_to_1f_seconds=12.8,
            lap_1f_seconds=12.3,
        )
        staged = stage_training_records([row])
        race = {
            "date": "2026-12-12", "surface": "芝",
            "race_class": "3歳以上1勝クラス",
            "horse_profile_id": row["horse_profile_id"],
            "individual_last3f": 34.1,
        }
        linked = link_training_to_future_races(staged, [race])
        self.assertEqual(linked["matched_pair_count"], 1)
        item = linked["links"][0]
        self.assertEqual(item["lap_times"], {
            "lap_4f_to_3f_seconds": 13.2,
            "lap_3f_to_2f_seconds": 13.3,
            "lap_2f_to_1f_seconds": 12.8,
            "lap_1f_seconds": 12.3,
        })
        self.assertEqual(item["training_source_id"], "authorized-provider-export")
        self.assertEqual(item["training_source_url"], "https://provider.example/workout/123")
        self.assertEqual(item["training_source_record_id"], "HC:0:2026-12-10:0600:2020101234")
        self.assertEqual(item["training_jv_record_type"], "HC")


    def test_link_preserves_race_pace_and_field_context(self):
        row = workout(license_status="approved")
        staging = stage_training_records([row])
        race = {
            "date": "2026-12-12", "surface": "ダート",
            "race_class": "3歳以上2勝クラス",
            "horse_profile_id": row["horse_profile_id"],
            "finish": 3, "field_size": 14, "individual_last3f": 36.2,
            "race_last3f": 37.1, "race_last4f": 49.2,
            "race_lap_times": [12.1, 12.3, 12.7, 12.9],
            "corner_positions": "5-5-4-3",
        }
        linked = link_training_to_future_races(staging, [race])
        item = linked["links"][0]
        self.assertEqual(item["race_field_size"], 14)
        self.assertEqual(item["race_last3f"], 37.1)
        self.assertEqual(item["race_last4f"], 49.2)
        self.assertEqual(item["race_lap_times"], [12.1, 12.3, 12.7, 12.9])


if __name__ == "__main__":
    unittest.main()
