import unittest

from audit_jra_registry_hocr import build_hocr_layout_report


class JraRegistryHocrCoordinateAuditTests(unittest.TestCase):
    def test_preserves_word_boxes_confidence_and_page_indexes(self):
        hocr = """<html><body>
        <div class='ocr_page' title='bbox 0 0 1000 1000'>
          <span class='ocr_line' title='bbox 1 1 900 30'>
            <span class='ocrx_word' title='bbox 100 5 180 25; x_wconf 93'>サンプル馬</span>
            <span class='ocrx_word' title='bbox 200 5 280 25; x_wconf 71'>2026-01234</span>
          </span>
        </div>
        <div class='ocr_page' title='bbox 0 0 1000 1000'>
          <span class='ocr_line' title='bbox 1 1 900 30'>
            <span class='ocrx_word' title='bbox 300 5 380 25; x_wconf 88'>別の馬</span>
          </span>
        </div></body></html>"""
        report = build_hocr_layout_report(hocr, source_url="https://www.jra.go.jp/sample.pdf")
        self.assertEqual(report["page_count"], 2)
        self.assertEqual(report["word_count"], 3)
        self.assertEqual(report["words"][0]["bbox"], [100, 5, 180, 25])
        self.assertEqual(report["words"][0]["confidence"], 93)
        self.assertEqual(report["words"][2]["page"], 2)
        self.assertEqual(report["number_like_token_count"], 1)
        self.assertEqual(report["japanese_token_count"], 2)
        self.assertFalse(report["automatic_name_number_pairing"])
        self.assertFalse(report["automatic_identity_assignment"])
        self.assertFalse(report["race_result_data_modified"])

    def test_missing_bbox_word_is_excluded_instead_of_guessed(self):
        report = build_hocr_layout_report(
            "<div class='ocr_page'><span class='ocr_line'>"
            "<span class='ocrx_word' title='x_wconf 90'>馬名</span>"
            "</span></div>"
        )
        self.assertEqual(report["word_count"], 0)

    def test_spatial_candidate_is_review_only_and_keeps_coordinates(self):
        hocr = """<div class='ocr_page'>
        <span class='ocr_line' title='bbox 1 1 900 30'>
          <span class='ocrx_word' title='bbox 182 225 497 255; x_wconf 29'>フィンガー</span>
        </span>
        <span class='ocr_line' title='bbox 1 1 900 30'>
          <span class='ocrx_word' title='bbox 420 262 500 281; x_wconf 57'>2025-0149</span>
        </span></div>"""
        report = build_hocr_layout_report(hocr)
        self.assertEqual(report["spatial_review_candidate_count"], 1)
        candidate = report["spatial_review_candidates"][0]
        self.assertEqual(candidate["joined_text_candidate"], "フィンガー")
        self.assertEqual(candidate["number_token"]["text"], "2025-0149")
        self.assertEqual(candidate["review_status"], "unverified_spatial_candidate")
        self.assertFalse(candidate["automatic_pairing"])
        self.assertFalse(report["automatic_identity_assignment"])


if __name__ == "__main__":
    unittest.main()
