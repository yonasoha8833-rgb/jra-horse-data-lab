import unittest

from race_analysis import summarize_identity_coverage, summarize_identity_conflicts


class IdentityCoverageDiagnosticsTests(unittest.TestCase):
    def test_reports_zero_verified_identity_without_guessing(self):
        result = summarize_identity_coverage([
            {"horse_name": "同名馬A"},
            {"horse_name": "同名馬A", "horse_registration_number": "bad-format"},
        ])
        self.assertEqual(result["record_count"], 2)
        self.assertEqual(result["verified_identity_record_count"], 0)
        self.assertEqual(result["unverified_identity_record_count"], 2)
        self.assertEqual(result["verified_identity_ratio"], 0.0)
        self.assertEqual(result["status"], "個体識別情報なし")
        self.assertEqual(result["count_unit"], "runner_records")

    def test_accepts_only_valid_registration_or_official_profile_id(self):
        result = summarize_identity_coverage([
            {"horse_registration_number": "2020-12345"},
            {"horse_profile_id": "pw-horse-123/ABC"},
            {"horse_profile_id": "invalid profile"},
            {"horse_name": "名前だけ"},
        ])
        self.assertEqual(result["verified_identity_record_count"], 2)
        self.assertEqual(result["registration_number_record_count"], 1)
        self.assertEqual(result["profile_id_record_count"], 1)
        self.assertEqual(result["unverified_identity_record_count"], 2)
        self.assertEqual(result["verified_identity_ratio"], 0.5)
        self.assertEqual(result["status"], "一部未確認")

    def test_empty_input_is_distinct_from_missing_identity(self):
        result = summarize_identity_coverage([])
        self.assertEqual(result["record_count"], 0)
        self.assertEqual(result["status"], "データなし")
        self.assertEqual(result["verified_identity_ratio"], 0.0)

    def test_registration_number_takes_precedence_in_breakdown(self):
        result = summarize_identity_coverage([
            {
                "horse_registration_number": "2020-12345",
                "horse_profile_id": "pw-horse-123/ABC",
            }
        ])
        self.assertEqual(result["verified_identity_record_count"], 1)
        self.assertEqual(result["registration_number_record_count"], 1)
        self.assertEqual(result["profile_id_record_count"], 0)


    def test_detects_one_registration_number_mapped_to_multiple_profile_ids(self):
        result = summarize_identity_conflicts([
            {"horse_registration_number": "2020-12345", "horse_profile_id": "pw-horse-1/AAA"},
            {"horse_registration_number": "2020-12345", "horse_profile_id": "pw-horse-2/BBB"},
            {"horse_registration_number": "2021-12345", "horse_profile_id": "pw-horse-3/CCC"},
        ])
        self.assertEqual(result["paired_identity_record_count"], 3)
        self.assertEqual(result["conflict_record_count"], 2)
        self.assertEqual(result["conflicting_registration_numbers"], {
            "2020-12345": ["pw-horse-1/AAA", "pw-horse-2/BBB"]
        })
        self.assertEqual(result["status"], "識別情報に矛盾あり")

    def test_detects_one_profile_id_mapped_to_multiple_registration_numbers(self):
        result = summarize_identity_conflicts([
            {"horse_registration_number": "2020-12345", "horse_profile_id": "pw-horse-1/AAA"},
            {"horse_registration_number": "2021-12345", "horse_profile_id": "pw-horse-1/AAA"},
        ])
        self.assertEqual(result["conflict_record_count"], 2)
        self.assertEqual(result["conflicting_profile_ids"], {
            "pw-horse-1/AAA": ["2020-12345", "2021-12345"]
        })

    def test_ignores_incomplete_or_malformed_identifier_pairs(self):
        result = summarize_identity_conflicts([
            {"horse_registration_number": "2020-12345"},
            {"horse_registration_number": "bad", "horse_profile_id": "pw-horse-1/AAA"},
            {"horse_registration_number": "2020-12345", "horse_profile_id": "pw-horse-1/AAA"},
        ])
        self.assertEqual(result["paired_identity_record_count"], 1)
        self.assertEqual(result["conflict_record_count"], 0)
        self.assertEqual(result["status"], "矛盾なし")

    def test_empty_input_reports_no_comparable_pairs(self):
        result = summarize_identity_conflicts([])
        self.assertEqual(result["paired_identity_record_count"], 0)
        self.assertEqual(result["conflict_record_count"], 0)
        self.assertEqual(result["status"], "照合対象なし")


if __name__ == "__main__":
    unittest.main()
