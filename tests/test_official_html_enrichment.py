import unittest

from import_results import enrich_pdf_records_from_html


class OfficialHtmlEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.pdf = {
            "date": "2026-04-26",
            "track": "東京",
            "race_number": 2,
            "horse_number": 12,
            "horse_name": "サトノフェンサー",
            "distance": None,
            "going": "重",
            "individual_last3f": None,
        }
        self.html = {
            "date": "2026-04-26",
            "track": "東京",
            "race_number": 2,
            "horse_number": 12,
            "horse_name": "サトノフェンサー",
            "distance": 1600,
            "surface": "ダート",
            "going": "重",
            "individual_last3f": 36.8,
            "race_class": "3歳未勝利",
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?test",
        }

    def test_exact_official_match_fills_only_missing_fields(self):
        rows, report = enrich_pdf_records_from_html([self.pdf], [self.html])
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["surface"], "ダート")
        self.assertEqual(rows[0]["individual_last3f"], 36.8)
        self.assertEqual(rows[0]["going"], "重")
        self.assertEqual(rows[0]["race_class"], "3歳未勝利")
        self.assertEqual(rows[0]["race_class_source"], "exact_official_html_race_key")
        self.assertEqual(rows[0]["race_class_source_urls"], [self.html["source_url"]])
        self.assertEqual(rows[0]["html_enriched_fields"], [
            "distance", "individual_last3f", "surface"
        ])
        self.assertEqual(rows[0]["html_enrichment_source_urls"], [self.html["source_url"]])
        self.assertEqual(report["pdf_rows_matched_and_enriched"], 1)
        self.assertEqual(report["pdf_rows_with_race_class_filled_by_exact_race_key"], 1)

    def test_race_class_uses_exact_race_key_without_guessing_runner_identity(self):
        pdf = {**self.pdf, "horse_number": 4, "horse_name": "別の馬"}
        html_rows = [
            {**self.html, "horse_number": 1, "horse_name": "馬A"},
            {**self.html, "horse_number": 2, "horse_name": "馬B"},
        ]
        rows, report = enrich_pdf_records_from_html([pdf], html_rows)
        self.assertEqual(rows[0]["race_class"], "3歳未勝利")
        self.assertEqual(rows[0]["race_class_source"], "exact_official_html_race_key")
        self.assertEqual(rows[0]["distance"], None)
        self.assertEqual(report["pdf_rows_unmatched"], 1)
        self.assertEqual(report["pdf_rows_with_race_class_filled_by_exact_race_key"], 1)

    def test_conflicting_official_html_race_classes_are_not_applied(self):
        conflicting = {**self.html, "race_class": "3歳以上1勝クラス"}
        rows, report = enrich_pdf_records_from_html(
            [self.pdf], [self.html, conflicting]
        )
        self.assertIsNone(rows[0].get("race_class"))
        self.assertEqual(report["pdf_rows_with_ambiguous_race_class"], 1)
        self.assertEqual(report["ambiguous_official_html_race_class_key_count"], 1)

    def test_existing_pdf_race_class_is_not_overwritten(self):
        pdf = {**self.pdf, "race_class": "3歳以上1勝クラス"}
        rows, report = enrich_pdf_records_from_html([pdf], [self.html])
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")
        self.assertEqual(rows[0]["html_race_class_conflicts"], ["3歳未勝利"])
        self.assertEqual(report["pdf_rows_with_race_class_conflicts"], 1)

    def test_ocr_horse_name_is_corrected_from_unique_exact_official_runner_key(self):
        wrong = {**self.pdf, "horse_name": "OCR誤読"}
        rows, report = enrich_pdf_records_from_html([wrong], [self.html])
        self.assertEqual(rows[0]["horse_name"], self.html["horse_name"])
        self.assertEqual(rows[0]["horse_name_original_ocr"], "OCR誤読")
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertIn("horse_name", rows[0]["html_enriched_fields"])
        self.assertEqual(
            report["pdf_rows_with_horse_name_corrected_from_exact_official_html"], 1
        )
        self.assertEqual(report["pdf_rows_unmatched"], 0)

    def test_missing_official_horse_name_is_not_used_for_correction(self):
        missing = {**self.html, "horse_name": ""}
        rows, report = enrich_pdf_records_from_html([self.pdf], [missing])
        self.assertEqual(rows[0]["horse_name"], self.pdf["horse_name"])
        self.assertIsNone(rows[0]["distance"])
        self.assertEqual(report["pdf_rows_unmatched"], 1)

    def test_duplicate_official_runner_keys_are_not_used_for_name_correction(self):
        wrong = {**self.pdf, "horse_name": "OCR誤読"}
        rows, report = enrich_pdf_records_from_html([wrong], [self.html, self.html])
        self.assertEqual(rows[0]["horse_name"], "OCR誤読")
        self.assertEqual(report["pdf_rows_with_ambiguous_html_runner_key"], 1)
        self.assertEqual(report["pdf_rows_unmatched"], 1)

    def test_existing_conflicting_value_is_never_overwritten(self):
        pdf = {**self.pdf, "distance": 1800}
        rows, report = enrich_pdf_records_from_html([pdf], [self.html])
        self.assertEqual(rows[0]["distance"], 1800)
        self.assertIn("distance", rows[0]["html_enrichment_conflicts"])
        self.assertEqual(report["pdf_rows_with_conflicts"], 1)

    def test_ambiguous_html_runner_matches_are_rejected(self):
        rows, report = enrich_pdf_records_from_html([self.pdf], [self.html, self.html])
        self.assertIsNone(rows[0]["distance"])
        self.assertEqual(report["pdf_rows_unmatched"], 1)


if __name__ == "__main__":
    unittest.main()
