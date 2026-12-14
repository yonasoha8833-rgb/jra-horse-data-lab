import tempfile
import unittest
from pathlib import Path

from training_data_staging import stage_training_records, link_training_to_future_races

from jv_training_adapter import (
    convert_jv_training_file,
    parse_jv_training_record,
)


def put(record, start, value):
    encoded = value.encode("ascii")
    record[start - 1:start - 1 + len(encoded)] = encoded


def hc_record(status="1"):
    row = bytearray(b" " * 58)
    put(row, 1, "HC")
    put(row, 3, status)
    put(row, 4, "20261214")
    put(row, 12, "0")
    put(row, 13, "20261212")
    put(row, 21, "0600")
    put(row, 25, "2020101234")
    put(row, 35, "0521")
    put(row, 39, "132")
    put(row, 42, "0384")
    put(row, 46, "133")
    put(row, 49, "0251")
    put(row, 53, "128")
    put(row, 56, "123")
    return bytes(row) + b"\r\n"


def wc_record():
    row = bytearray(b" " * 103)
    put(row, 1, "WC")
    put(row, 3, "1")
    put(row, 4, "20261214")
    put(row, 12, "1")
    put(row, 13, "20261212")
    put(row, 21, "0615")
    put(row, 25, "2020105678")
    put(row, 35, "0")
    put(row, 36, "0")
    totals = [1500, 1350, 1200, 1050, 900, 750, 600, 450, 300]
    laps = [145, 140, 135, 130, 125, 120, 115, 110, 105]
    for index, (total, lap) in enumerate(zip(totals, laps)):
        start = 38 + index * 7
        put(row, start, f"{total:04d}")
        put(row, start + 4, f"{lap:03d}")
    put(row, 101, "100")
    return bytes(row) + b"\r\n"


class JVTrainingAdapterTests(unittest.TestCase):
    def test_parses_hc_using_official_fixed_width_offsets(self):
        parsed = parse_jv_training_record(
            hc_record(), retrieved_at="2026-12-14T20:00:00+09:00"
        )
        self.assertEqual(parsed["action"], "upsert")
        row = parsed["record"]
        self.assertEqual(row["course_type"], "坂路")
        self.assertEqual(row["training_center"], "美浦")
        self.assertEqual(row["horse_bloodline_number"], "2020101234")
        self.assertIsNone(row["horse_name"])
        self.assertEqual(row["cumulative_4f_seconds"], 52.1)
        self.assertEqual(row["cumulative_3f_seconds"], 38.4)
        self.assertEqual(row["cumulative_2f_seconds"], 25.1)
        self.assertEqual(row["cumulative_1f_seconds"], 12.3)
        self.assertEqual(row["lap_4f_to_3f_seconds"], 13.2)
        self.assertEqual(row["license_status"], "review_required")

    def test_parses_wc_totals_laps_and_course_codes(self):
        parsed = parse_jv_training_record(
            wc_record(), retrieved_at="2026-12-14T20:00:00+09:00"
        )
        row = parsed["record"]
        self.assertEqual(row["course_type"], "ウッド")
        self.assertEqual(row["training_center"], "栗東")
        self.assertEqual(row["cumulative_10f_seconds"], 150.0)
        self.assertEqual(row["cumulative_4f_seconds"], 60.0)
        self.assertEqual(row["cumulative_2f_seconds"], 30.0)
        self.assertEqual(row["cumulative_1f_seconds"], 10.0)
        self.assertEqual(row["lap_10f_to_9f_seconds"], 14.5)
        self.assertEqual(row["lap_1f_seconds"], 10.0)

    def test_preserves_delete_records_as_events_not_row_deletions(self):
        parsed = parse_jv_training_record(
            hc_record(status="0"), retrieved_at="2026-12-14T20:00:00+09:00"
        )
        self.assertEqual(parsed["action"], "delete")
        self.assertEqual(parsed["delete_event"]["horse_bloodline_number"], "2020101234")

    def test_rejects_unknown_status_and_wrong_fixed_length(self):
        with self.assertRaisesRegex(ValueError, "Unsupported HC data status"):
            parse_jv_training_record(
                hc_record(status="2"), retrieved_at="2026-12-14T20:00:00+09:00"
            )
        with self.assertRaisesRegex(ValueError, "body must be 58 bytes"):
            parse_jv_training_record(
                b"HC" + b" " * 57, retrieved_at="2026-12-14T20:00:00+09:00"
            )

    def test_converts_private_file_without_auto_approving_or_erasing(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "private-hc-wc.dat"
            source.write_bytes(hc_record() + wc_record() + hc_record(status="0"))
            result = convert_jv_training_file(
                source, retrieved_at="2026-12-14T20:00:00+09:00"
            )
        self.assertEqual(result["input_record_count"], 3)
        self.assertEqual(result["upsert_record_count"], 2)
        self.assertEqual(result["delete_event_count"], 1)
        self.assertEqual(result["staging"]["record_count"], 2)
        self.assertEqual(result["staging"]["analysis_eligible_record_count"], 0)
        self.assertEqual(
            {row["license_status"] for row in result["staging"]["records"]},
            {"review_required"},
        )


    def test_delete_only_input_still_requires_timezone_aware_retrieval_time(self):
        with self.assertRaisesRegex(ValueError, "explicit timezone"):
            parse_jv_training_record(
                hc_record(status="0"), retrieved_at="2026-12-14T20:00:00"
            )

    def test_end_to_end_conversion_to_explicitly_approved_future_flat_race(self):
        # Synthetic fixture only: the converter itself must never approve a record.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "synthetic-private-hc.dat"
            source.write_bytes(hc_record())
            converted = convert_jv_training_file(
                source, retrieved_at="2026-12-14T20:00:00+09:00"
            )
        staged_record = converted["staging"]["records"][0]
        self.assertEqual(staged_record["license_status"], "review_required")
        self.assertEqual(converted["staging"]["analysis_eligible_record_count"], 0)
        explicitly_approved_fixture = dict(staged_record, license_status="approved")
        approved_staging = stage_training_records([explicitly_approved_fixture])
        future_race = {
            "date": "2026-12-13", "surface": "芝",
            "race_class": "3歳以上1勝クラス",
            "horse_bloodline_number": "2020101234", "horse_name": None,
            "individual_last3f": 34.8, "corner_positions": "4-4-3-2",
        }
        linked = link_training_to_future_races(approved_staging, [future_race])
        self.assertEqual(linked["matched_pair_count"], 1)
        self.assertEqual(linked["links"][0]["identity_type"], "bloodline")
        self.assertEqual(linked["links"][0]["identity_value"], "2020101234")
        self.assertEqual(linked["links"][0]["days_before_race"], 1)
        self.assertEqual(linked["links"][0]["race_individual_last3f"], 34.8)

    def test_end_to_end_link_excludes_obstacle_race_and_other_identity_type(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "synthetic-private-hc.dat"
            source.write_bytes(hc_record())
            converted = convert_jv_training_file(
                source, retrieved_at="2026-12-14T20:00:00+09:00"
            )
        fixture = dict(converted["staging"]["records"][0], license_status="approved")
        staging = stage_training_records([fixture])
        races = [
            {"date": "2026-12-13", "surface": "芝", "race_class": "障害未勝利",
             "horse_bloodline_number": "2020101234"},
            {"date": "2026-12-13", "surface": "芝", "race_class": "3歳以上1勝クラス",
             "horse_registration_number": "2020-12345"},
        ]
        result = link_training_to_future_races(staging, races)
        self.assertEqual(result["matched_pair_count"], 0)
        self.assertEqual(result["flat_race_records_with_verified_identity"], 1)


if __name__ == "__main__":
    unittest.main()
