import unittest

from import_results import filter_flat_race_records, sanitize_existing_records


class FlatRacePdfImportTests(unittest.TestCase):
    def test_filters_explicit_obstacle_surface_and_class_or_name(self):
        records = [
            {"surface": "芝", "race_name": "通常競走"},
            {"surface": "ダート", "race_class": "障害3歳以上未勝利"},
            {"surface": "障害", "race_name": "通常の名称"},
            {"surface": "芝", "race_name": "イルミネーションジャンプステークス"},
        ]
        self.assertEqual(filter_flat_race_records(records), [records[0]])

    def test_keeps_flat_races_and_unknown_surface_without_obstacle_evidence(self):
        records = [
            {"surface": "芝"},
            {"surface": "ダート"},
            {"surface": None, "race_name": "レース名未取得"},
        ]
        self.assertEqual(filter_flat_race_records(records), records)

    def test_sanitizing_saved_records_removes_existing_obstacle_rows(self):
        records = [
            {"surface": "障害", "extraction_status": "parsed_basic_fields"},
            {"surface": "芝", "extraction_status": "parsed_basic_fields"},
        ]
        self.assertEqual(sanitize_existing_records(records), [records[1]])


if __name__ == "__main__":
    unittest.main()
