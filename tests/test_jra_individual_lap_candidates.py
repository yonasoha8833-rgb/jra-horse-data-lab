import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_candidates import evaluate_horse_number_benchmark


class HorseNumberBenchmarkTests(unittest.TestCase):
    def test_keeps_conflicting_family_votes_ambiguous_even_if_expected_is_an_attempt(self):
        result = evaluate_horse_number_benchmark([18], [{
            "row_index": 13,
            "candidates": [{"value": "13", "confidence": 95}, {"value": "18", "confidence": 89}],
            "family_summary": {"top_candidate": None, "ambiguous": True},
        }])
        row = result["rows"][0]
        self.assertTrue(row["any_attempt_exact"])
        self.assertTrue(row["family_ambiguous"])
        self.assertFalse(row["family_consensus_exact"])
        self.assertFalse(row["production_eligible"])
        self.assertEqual(result["summary"]["ambiguous_rows"], 1)
        self.assertFalse(result["production_eligible"])

    def test_reports_unambiguous_exact_candidate_without_approving_import(self):
        result = evaluate_horse_number_benchmark([8], [{
            "row_index": 1,
            "candidates": [{"value": "8", "confidence": 90}],
            "family_summary": {"top_candidate": "8", "ambiguous": False},
        }])
        self.assertEqual(result["summary"]["family_consensus_exact"], 1)
        self.assertTrue(result["rows"][0]["best_confidence_exact"])
        self.assertFalse(result["production_eligible"])

    def test_rejects_benchmark_row_count_mismatch(self):
        with self.assertRaisesRegex(ValueError, "row count"):
            evaluate_horse_number_benchmark([8, 9], [])


if __name__ == "__main__":
    unittest.main()
