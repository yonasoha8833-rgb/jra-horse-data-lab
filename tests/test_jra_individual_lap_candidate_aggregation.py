import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from diagnose_jra_individual_lap_cells import baseline_lap_attempt, summarize_lap_candidates


class LapCandidateAggregationTests(unittest.TestCase):
    def test_baseline_source_ocr_is_preserved_as_candidate(self):
        baseline = baseline_lap_attempt(
            [{"text": "12.7", "confidence": 74.042931}],
            "raw tsv source",
        )
        summary = summarize_lap_candidates([baseline])
        self.assertEqual(baseline["preprocessing"], "original_color_psm7")
        self.assertEqual(summary["candidate_counts"][0]["value"], "12.7")
        self.assertEqual(summary["candidate_counts"][0]["attempt_count"], 1)
        self.assertFalse(summary["verified"])
        self.assertFalse(summary["production_eligible"])

    def test_malformed_and_negative_confidence_candidates_are_excluded(self):
        attempts = [{
            "candidates": [
                {"value": "118", "confidence": 99},
                {"value": "11.38", "confidence": 99},
                {"value": "11.8", "confidence": -1},
            ]
        }]
        summary = summarize_lap_candidates(attempts)
        self.assertEqual(summary["candidate_counts"], [])
        self.assertTrue(summary["ambiguous"])
        self.assertFalse(summary["production_eligible"])

    def test_baseline_and_valid_preprocessed_candidates_are_counted_separately(self):
        baseline = baseline_lap_attempt([{"text": "13.7", "confidence": 93.7}], "")
        processed = {"preprocessing": "grayscale", "psm": "7",
                     "candidates": [{"value": "13.7", "confidence": 0}]}
        summary = summarize_lap_candidates([baseline, processed])
        self.assertEqual(summary["candidate_counts"][0]["value"], "13.7")
        self.assertEqual(summary["candidate_counts"][0]["attempt_count"], 2)


if __name__ == "__main__":
    unittest.main()
