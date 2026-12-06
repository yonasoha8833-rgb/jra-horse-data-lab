import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_candidates import (evaluate_horse_number_benchmark, summarize_lap_candidates,
                                          summarize_lap_field_diagnostics, build_lap_manual_review_queue)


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


class LapCandidateReviewTests(unittest.TestCase):
    def test_baseline_disagreement_requires_review_even_when_variant_is_unambiguous(self):
        result = summarize_lap_candidates([
            {"preprocessing": "original_color_psm7", "candidates": [{"value": "13.5", "confidence": 96.7}]},
            {"preprocessing": "grayscale", "candidates": [{"value": "13.9", "confidence": 94.8}]},
            {"preprocessing": "threshold_95", "candidates": [{"value": "13.9", "confidence": 90.0}]},
        ])
        self.assertFalse(result["ambiguous"])
        self.assertTrue(result["baseline_disagreement"])
        self.assertTrue(result["manual_review_required"])
        self.assertEqual(result["baseline_candidate_counts"][0]["value"], "13.5")
        self.assertFalse(result["production_eligible"])

    def test_baseline_only_cell_is_held_for_review(self):
        result = summarize_lap_candidates([
            {"preprocessing": "original_color_psm7", "candidates": [{"value": "12.7", "confidence": 74.0}]}
        ])
        self.assertTrue(result["baseline_only"])
        self.assertTrue(result["manual_review_required"])
        self.assertIn("no_variant_candidate", result["manual_review_reasons"])


class LapFieldDiagnosticsTests(unittest.TestCase):
    def test_counts_candidate_coverage_and_conflicts_without_verifying_values(self):
        result = summarize_lap_field_diagnostics([
            {"cells": [
                {"field": "lap_01", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "12.3"}], "ambiguous": False,
                    "baseline_disagreement": False, "baseline_only": False, "manual_review_required": False}},
                {"field": "lap_02", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "11.8"}, {"value": "12.8"}], "ambiguous": True,
                    "baseline_disagreement": True, "baseline_only": False, "manual_review_required": True}},
                {"field": "horse_no"},
            ]}
        ])
        self.assertEqual(result["totals"]["cells"], 2)
        self.assertEqual(result["totals"]["with_candidates"], 2)
        self.assertEqual(result["totals"]["unambiguous"], 1)
        self.assertEqual(result["totals"]["ambiguous"], 1)
        self.assertEqual(result["totals"]["baseline_disagreement"], 1)
        self.assertEqual(result["totals"]["manual_review_required"], 1)
        self.assertFalse(result["verified"])
        self.assertFalse(result["production_eligible"])

    def test_empty_rows_return_zero_totals(self):
        result = summarize_lap_field_diagnostics([])
        self.assertEqual(result["totals"]["cells"], 0)
        self.assertEqual(result["fields"], {})

    def test_post_retry_summary_matches_final_manual_review_queue(self):
        rows = [
            {"row_index": 1, "cells": [
                {"field": "lap_01", "crop": "a.png", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "12.3"}], "ambiguous": False,
                    "manual_review_required": False}},
                {"field": "lap_02", "crop": "b.png", "lap_cell_candidate_summary": {
                    "candidate_counts": [], "ambiguous": True,
                    "manual_review_required": True}},
            ]},
            {"row_index": 2, "cells": [
                {"field": "lap_01", "crop": "c.png", "lap_cell_candidate_summary": {
                    "candidate_counts": [{"value": "11.8"}], "ambiguous": False,
                    "manual_review_required": False}},
            ]},
        ]
        queue = build_lap_manual_review_queue(rows)
        diagnostics = summarize_lap_field_diagnostics(rows)
        self.assertEqual(len(queue), 1)
        self.assertEqual(diagnostics["totals"]["manual_review_required"], len(queue))
        self.assertEqual(queue[0]["row_index"], 1)
        self.assertEqual(queue[0]["field"], "lap_02")


if __name__ == "__main__":
    unittest.main()
