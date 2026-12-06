import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_candidates import evaluate_horse_number_benchmark, summarize_lap_field_diagnostics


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


class LapFieldDiagnosticsTests(unittest.TestCase):
    def test_counts_candidate_coverage_and_conflicts_without_verifying_values(self):
        result = summarize_lap_field_diagnostics([
            {"cells": [
                {"field": "lap_01", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "12.3"}], "ambiguous": False,
                    "baseline_disagreement": False, "baseline_only": False}},
                {"field": "lap_02", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "11.8"}, {"value": "12.8"}], "ambiguous": True,
                    "baseline_disagreement": True, "baseline_only": False}},
                {"field": "horse_no"},
            ]}
        ])
        self.assertEqual(result["totals"]["cells"], 2)
        self.assertEqual(result["totals"]["with_candidates"], 2)
        self.assertEqual(result["totals"]["unambiguous"], 1)
        self.assertEqual(result["totals"]["ambiguous"], 1)
        self.assertEqual(result["totals"]["baseline_disagreement"], 1)
        self.assertFalse(result["verified"])
        self.assertFalse(result["production_eligible"])

    def test_empty_rows_return_zero_totals(self):
        result = summarize_lap_field_diagnostics([])
        self.assertEqual(result["totals"]["cells"], 0)
        self.assertEqual(result["fields"], {})


if __name__ == "__main__":
    unittest.main()
