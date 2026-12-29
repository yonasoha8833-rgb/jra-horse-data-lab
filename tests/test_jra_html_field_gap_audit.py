import unittest

from audit_jra_html_field_gaps import build_field_gap_audit


class JRAHtmlFieldGapAuditTests(unittest.TestCase):
    def test_non_finishers_are_not_applicable_and_values_are_not_filled(self):
        records = [
            {"date": "2026-01-01", "track": "東京", "race_number": 1,
             "horse_number": 1, "horse_name": "取消馬", "finish": None,
             "result_status": "取消", "individual_last3f": None,
             "corner_positions": None},
        ]
        audit = build_field_gap_audit(records)
        self.assertEqual(audit["summary"]["individual_last3f_review_required"], 0)
        self.assertEqual(audit["summary"]["corner_positions_review_required"], 0)
        self.assertEqual(audit["summary"]["non_finisher_missing_fields"], 2)
        self.assertFalse(audit["policy"]["values_filled"])

    def test_finisher_missing_fields_are_flagged_for_review(self):
        records = [
            {"date": "2026-01-01", "track": "東京", "race_number": 2,
             "horse_number": 3, "horse_name": "確認対象馬", "finish": 1,
             "result_status": None, "individual_last3f": None,
             "corner_positions": None, "source_url": "https://www.jra.go.jp/example"},
        ]
        audit = build_field_gap_audit(records)
        self.assertEqual(audit["summary"]["individual_last3f_review_required"], 1)
        self.assertEqual(audit["summary"]["corner_positions_review_required"], 1)
        self.assertEqual(audit["summary"]["review_required_races"], 1)
        self.assertEqual(len(audit["gaps"]), 2)
        self.assertEqual(audit["gaps"][0]["source_url"], "https://www.jra.go.jp/example")

    def test_present_values_are_not_reported_as_gaps(self):
        records = [
            {"individual_last3f": 34.5, "corner_positions": "2-2-1-1",
             "finish": 1, "result_status": None},
        ]
        audit = build_field_gap_audit(records)
        self.assertEqual(audit["gaps"], [])
        self.assertEqual(audit["summary"]["review_required_races"], 0)


if __name__ == "__main__":
    unittest.main()
