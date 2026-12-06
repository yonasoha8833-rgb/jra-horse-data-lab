import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_candidates import baseline_lap_attempt, summarize_lap_candidates


class LapCandidateAggregationTests(unittest.TestCase):
    def test_baseline_source_ocr_is_preserved_separately(self):
        baseline = baseline_lap_attempt(
            [{"text": "12.7", "confidence": 74.042931}],
            "raw tsv source",
        )
        summary = summarize_lap_candidates([baseline])
        self.assertEqual(baseline["preprocessing"], "original_color_psm7")
        self.assertEqual(summary["candidate_counts"], [])
        self.assertEqual(summary["baseline_candidate_counts"][0]["value"], "12.7")
        self.assertTrue(summary["baseline_only"])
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

    def test_baseline_does_not_break_a_variant_tie(self):
        baseline = baseline_lap_attempt([{"text": "12.8", "confidence": 95}], "")
        variants = [
            {"preprocessing": "grayscale", "candidates": [{"value": "12.3", "confidence": 90}]},
            {"preprocessing": "threshold_95", "candidates": [{"value": "12.3", "confidence": 90}]},
            {"preprocessing": "threshold_120", "candidates": [{"value": "12.8", "confidence": 90}]},
            {"preprocessing": "threshold_145", "candidates": [{"value": "12.8", "confidence": 90}]},
        ]
        summary = summarize_lap_candidates([baseline] + variants)
        self.assertTrue(summary["ambiguous"])
        self.assertEqual(
            [(x["value"], x["attempt_count"]) for x in summary["candidate_counts"]],
            [("12.3", 2), ("12.8", 2)],
        )
        self.assertFalse(summary["baseline_disagreement"])
        self.assertFalse(summary["production_eligible"])

    def test_baseline_disagreement_is_flagged_not_resolved(self):
        baseline = baseline_lap_attempt([{"text": "13.5", "confidence": 80}], "")
        variant = {"preprocessing": "grayscale", "candidates": [{"value": "13.9", "confidence": 90}]}
        summary = summarize_lap_candidates([baseline, variant])
        self.assertTrue(summary["baseline_disagreement"])
        self.assertFalse(summary["verified"])
        self.assertFalse(summary["production_eligible"])


if __name__ == "__main__":
    unittest.main()
