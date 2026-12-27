import unittest

from audit_jra_html_class_gaps import audit_class_gaps


class JraHtmlClassGapAuditTests(unittest.TestCase):
    def test_groups_missing_classes_and_flags_catalog_label_mismatch(self):
        results = {"records": [
            {"date": "2026-12-06", "track": "阪神", "race_number": 5,
             "race_class": None, "source_url": "https://www.jra.go.jp/race/5",
             "horse_number": 1, "horse_profile_id": "profile/A", "age": 2},
            {"date": "2026-12-06", "track": "阪神", "race_number": 5,
             "race_class": "", "source_url": "https://www.jra.go.jp/race/5",
             "horse_number": 2, "horse_profile_id": "profile/B", "age": 2},
            {"date": "2026-12-06", "track": "阪神", "race_number": 6,
             "race_class": "3歳以上1勝クラス", "source_url": "https://www.jra.go.jp/race/6",
             "horse_number": 1, "horse_profile_id": "profile/C", "age": 3},
        ]}
        catalog = {"items": [{
            "url": "https://www.jra.go.jp/race/5",
            "label": "JRA official result page discovered from 2026-12-06 阪神 8R（2勝クラス）",
        }]}
        report = audit_class_gaps(results, catalog)
        self.assertEqual(report["summary"]["missing_class_runner_rows"], 2)
        self.assertEqual(report["summary"]["missing_class_races"], 1)
        self.assertEqual(report["summary"]["races_with_catalog_url"], 1)
        race = report["races"][0]
        self.assertFalse(race["catalog_label_matches_this_race"])
        self.assertEqual(race["review_reason"], "catalog_label_points_to_different_race")
        self.assertFalse(report["policy"]["class_inference_performed"])

    def test_generic_discovery_label_is_not_misreported_as_a_race_mismatch(self):
        report = audit_class_gaps(
            {"records": [{
                "date": "2026-12-06", "track": "阪神", "race_number": 5,
                "race_class": None, "source_url": "https://www.jra.go.jp/race/5",
                "horse_number": 1, "age": 2,
            }]},
            {"items": [{
                "url": "https://www.jra.go.jp/race/5",
                "label": "JRA official result page discovered via verified sibling links (race metadata not asserted)",
            }]},
        )
        race = report["races"][0]
        self.assertFalse(race["catalog_label_has_race_claim"])
        self.assertIsNone(race["catalog_label_matches_this_race"])
        self.assertEqual(race["review_reason"], "official_race_class_missing")
        self.assertEqual(report["summary"]["races_with_catalog_label_mismatch"], 0)

    def test_reports_class_refresh_403_cooldown_without_inferring_class(self):
        source = "https://www.jra.go.jp/race/5"
        report = audit_class_gaps(
            {"records": [{
                "date": "2026-12-06", "track": "阪神", "race_number": 5,
                "race_class": None, "source_url": source, "horse_number": 1,
                "horse_profile_id": "profile/A", "age": 2,
            }], "class_refresh": {
                "attempted": 0, "skipped_recent_403": 1,
                "updated_races": 0, "updated_rows": 0,
                "failures": [{
                    "source_url": source,
                    "error": "HTTPError: HTTP Error 403: Forbidden",
                }],
            }},
            {"items": []},
        )
        race = report["races"][0]
        self.assertEqual(race["class_refresh_status"], "blocked_http_403_cooldown")
        self.assertEqual(report["summary"]["class_refresh_blocked_403_races"], 1)
        self.assertEqual(report["summary"]["class_refresh_skipped_recent_403"], 1)
        self.assertFalse(report["policy"]["class_inference_performed"])

    def test_does_not_use_age_or_horse_name_to_infer_class(self):
        report = audit_class_gaps(
            {"records": [{
                "date": "2026-01-01", "track": "東京", "race_number": 1,
                "race_class": None, "source_url": "", "horse_name": "サンプル",
                "age": 2, "horse_number": 1,
            }]},
            {"items": []},
        )
        self.assertEqual(report["races"][0]["review_reason"], "official_race_class_missing")
        self.assertFalse(report["policy"]["age_or_distance_class_inference_performed"])
        self.assertEqual(report["summary"]["races_without_catalog_url"], 1)


if __name__ == "__main__":
    unittest.main()
