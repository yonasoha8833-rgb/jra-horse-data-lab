import unittest

from horse_name_ocr_audit import (
    build_horse_name_ocr_audit,
    classify_horse_name_mismatch,
)


class HorseNameOcrAuditTests(unittest.TestCase):
    def test_classifies_single_character_difference_without_correcting(self):
        result = classify_horse_name_mismatch("タイセイドゥマーニ", "タイセイドウマーニ")
        self.assertEqual(result["category"], "single_character_difference")
        self.assertEqual(result["edit_distance"], 1)
        self.assertNotIn("corrected_name", result)

    def test_classifies_symbol_noise_separately(self):
        result = classify_horse_name_mismatch("ドラゴン", "ド>ーーゴ。ン")
        self.assertEqual(result["category"], "unreadable_or_symbol_noise")

    def test_classifies_missing_and_exact_names(self):
        self.assertEqual(
            classify_horse_name_mismatch("", "ハンザキ")["category"],
            "missing_name",
        )
        self.assertEqual(
            classify_horse_name_mismatch("ハンザキ", "ハンザキ")["category"],
            "exact_match",
        )

    def test_audit_preserves_conflict_identity_and_never_corrects(self):
        report = build_horse_name_ocr_audit({
            "conflicts": [{
                "date": "2026-12-06",
                "track": "中京",
                "race_number": 2,
                "horse_number": 5,
                "html_horse_name": "タイセイドゥマーニ",
                "pdf_horse_name": "タイセイドウマーニ",
                "reason": "horse_name_mismatch",
            }]
        })
        self.assertEqual(report["conflict_count"], 1)
        self.assertEqual(
            report["category_counts"]["single_character_difference"], 1
        )
        row = report["conflicts"][0]
        self.assertEqual(row["horse_number"], 5)
        self.assertFalse(row["automatic_correction"])
        self.assertFalse(row["identity_changed"])
        self.assertEqual(row["html_horse_name"], "タイセイドゥマーニ")
        self.assertEqual(row["pdf_horse_name"], "タイセイドウマーニ")


if __name__ == "__main__":
    unittest.main()
