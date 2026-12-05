import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_link import validate_source_link


class SourceLinkValidationTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {
            "date": "2026-11-29",
            "track": "東京",
            "race_number": 12,
            "race_name": "第46回ジャパンカップ",
            "surface": "芝",
            "distance": 2400,
        }
        self.runners = [
            {"horse_number": 8, "horse_name": "オンザスマッシュ"},
            {"horse_number": 9, "horse_name": "カランダガン"},
        ]

    def test_accepts_exact_race_and_runner_match(self):
        result = validate_source_link(
            self.metadata, dict(self.metadata),
            self.runners, list(self.runners),
        )
        self.assertTrue(result["passed"])
        self.assertEqual(result["runner_count"], 2)
        self.assertFalse(result["production_import"])

    def test_normalizes_whitespace_only_in_horse_names(self):
        lap_rows = [
            {"horse_number": 8, "horse_name": "オンザ  スマッシュ"},
            self.runners[1],
        ]
        result = validate_source_link(
            self.metadata, dict(self.metadata), self.runners, lap_rows,
        )
        self.assertTrue(result["passed"])

    def test_rejects_race_number_mismatch(self):
        lap_metadata = dict(self.metadata, race_number=11)
        result = validate_source_link(
            self.metadata, lap_metadata, self.runners, self.runners,
        )
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "race_metadata_mismatch")

    def test_rejects_pdf_text_extraction_name_conflict(self):
        # The result PDF image shows horse 8 as オンブズマン, matching the lap PDF.
        # Its extracted text previously yielded オンザスマッシュ. Simulate that
        # extraction error and ensure strict linkage rejects it rather than
        # allowing an unverified runner identity into production.
        official_rows = [
            {"horse_number": 8, "horse_name": "オンザスマッシュ"},
            {"horse_number": 9, "horse_name": "カランダガン"},
        ]
        lap_rows = [
            {"horse_number": 8, "horse_name": "オンブズマン"},
            {"horse_number": 9, "horse_name": "カランダガン"},
        ]
        result = validate_source_link(
            self.metadata, dict(self.metadata), official_rows, lap_rows,
        )
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "runner_identity_mismatch")
        self.assertEqual(
            result["official_only"],
            [{"horse_number": 8, "horse_name": "オンザスマッシュ"}],
        )
        self.assertEqual(
            result["lap_only"],
            [{"horse_number": 8, "horse_name": "オンブズマン"}],
        )

    def test_rejects_runner_number_or_name_mismatch(self):
        lap_rows = [
            {"horse_number": 8, "horse_name": "オンザスマッシュ"},
            {"horse_number": 9, "horse_name": "別の馬名"},
        ]
        result = validate_source_link(
            self.metadata, dict(self.metadata), self.runners, lap_rows,
        )
        self.assertFalse(result["passed"])
        self.assertEqual(result["reason"], "runner_identity_mismatch")

    def test_rejects_duplicate_runner_identity(self):
        with self.assertRaisesRegex(ValueError, "duplicate runner"):
            validate_source_link(
                self.metadata, dict(self.metadata),
                self.runners + [self.runners[0]], self.runners,
            )

    def test_rejects_missing_metadata_instead_of_guessing(self):
        lap_metadata = dict(self.metadata)
        del lap_metadata["race_number"]
        with self.assertRaisesRegex(ValueError, "missing race_number"):
            validate_source_link(
                self.metadata, lap_metadata, self.runners, self.runners,
            )


if __name__ == "__main__":
    unittest.main()
