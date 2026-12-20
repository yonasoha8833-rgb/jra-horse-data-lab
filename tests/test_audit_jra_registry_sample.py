import unittest
from audit_jra_registry_sample import audit_text, build_report

class JraRegistryExtractionAuditTests(unittest.TestCase):
    def test_audits_unique_pairs_without_assigning_race_identities(self):
        section = audit_text("アイオリスパルス 2026-00869\nアイゼンフォルク 2026-01326\n2O26-01327 アイツナンカ")
        self.assertEqual(section["parsed_pair_count"], 2)
        self.assertEqual(section["unique_name_count"], 2)
        self.assertEqual(section["ambiguous_ocr_line_count"], 1)

    def test_audit_reports_duplicate_registration_candidates_before_filtering(self):
        section = audit_text("馬A 2026-00001\n馬B 2026-00001")
        self.assertEqual(section["parsed_pair_count"], 0)
        self.assertEqual(section["duplicate_registration_number_count"], 1)
        self.assertEqual(
            section["duplicate_registration_candidates"][0]["candidate_count"],
            2,
        )

    def test_report_compares_ocr_and_pdf_text_and_is_review_only(self):
        report = build_report(
            "馬A 2026-00001",
            "馬A 2026-00001\n馬B 2026-00002",
            source_url="https://www.jra.go.jp/datafile/resist/pdf/sample.pdf",
            first_page=1,
            last_page=2,
        )
        self.assertFalse(report["automatic_identity_assignment"])
        self.assertFalse(report["race_result_data_modified"])
        self.assertEqual(report["ocr"]["parsed_pair_count"], 1)
        self.assertEqual(report["pdftotext"]["parsed_pair_count"], 2)

    def test_rejects_unbounded_page_range(self):
        with self.assertRaisesRegex(ValueError, "at most five pages"):
            build_report("", "", source_url="https://www.jra.go.jp/sample.pdf", first_page=1, last_page=6)

if __name__ == "__main__":
    unittest.main()
