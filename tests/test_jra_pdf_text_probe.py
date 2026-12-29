import unittest
from unittest.mock import patch

from probe_jra_pdf_text_layout import summarize_text


class JraPdfTextProbeTests(unittest.TestCase):
    def test_reports_text_and_parser_counts_without_inference(self):
        text = "第1競走\n2026年10月24日 東京\n7 12 テストホース 牡2\n"
        parsed = [{
            "date": "2026-10-24", "track": "東京", "race_number": 1,
            "horse_number": 12, "horse_name": "テストホース",
        }]
        with patch("probe_jra_pdf_text_layout.parse_race_text", return_value=parsed):
            report = summarize_text(text)
        self.assertEqual(report["race_header_count"], 1)
        self.assertEqual(report["runner_candidate_count"], 1)
        self.assertEqual(report["parsed_runner_rows"], 1)
        self.assertEqual(report["parsed_race_count"], 1)
        self.assertEqual(report["parsed_sample"], parsed)


if __name__ == "__main__":
    unittest.main()
