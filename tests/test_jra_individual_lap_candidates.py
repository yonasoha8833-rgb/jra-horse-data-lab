import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_candidates import (evaluate_horse_number_benchmark, summarize_lap_candidates,
                                          summarize_lap_field_diagnostics, build_lap_manual_review_queue,
                                          build_manual_review_records, build_external_source_evidence_records)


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


class ManualReviewRecordTests(unittest.TestCase):
    def test_templates_preserve_candidates_and_do_not_invent_decisions(self):
        rows = [{"row_index": 13, "cells": [{
            "field": "lap_07", "crop": "crops/row_13_lap_07.png",
            "lap_cell_candidate_summary": {"manual_review_required": True,
                "manual_review_reasons": ["variant_candidates_ambiguous"]},
            "lap_cell_attempts": [
                {"preprocessing": "grayscale", "psm": "7",
                 "candidates": [{"value": "11.7", "confidence": 96.1}]},
                {"preprocessing": "review_inverted", "psm": "10",
                 "candidates": [{"value": "11.7", "confidence": 72.0}]},
            ],
        }]}]
        records = build_manual_review_records(rows, "https://jra.example/race.pdf", "abc123")
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual([item["value"] for item in record["ocr_candidates"]], ["11.7", "11.7"])
        self.assertEqual(record["source_sha256"], "abc123")
        self.assertEqual(record["external_source_check"], "not_checked")
        self.assertEqual(record["human_review_status"], "pending")
        self.assertIsNone(record["human_reviewer"])
        self.assertFalse(record["production_eligible"])

    def test_resolved_cells_are_not_added_to_review_templates(self):
        rows = [{"row_index": 1, "cells": [{
            "field": "lap_01", "crop": "a.png",
            "lap_cell_candidate_summary": {"manual_review_required": False},
            "lap_cell_attempts": [],
        }]}]
        self.assertEqual(build_manual_review_records(rows, "url", "sha"), [])


class ExternalSourceEvidenceTests(unittest.TestCase):
    def test_official_source_evidence_is_separate_from_pending_human_review(self):
        records = build_external_source_evidence_records(
            "https://jra.example/laps.pdf", "sha256", [{
                "row_index": 13, "field": "horse_no", "horse_name": "エシカルダイヤモンド",
                "external_source_check": "confirmed", "external_source_value": 18,
                "external_source_url": "https://jra.example/results.html",
                "external_source_label": "JRA official result",
            }])
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["external_source_value"], "18")
        self.assertEqual(record["external_source_check"], "confirmed")
        self.assertEqual(record["human_review_status"], "pending")
        self.assertFalse(record["production_eligible"])
        self.assertEqual(record["evidence_scope"], "single_reference_sample_only")

    def test_completed_check_requires_source_url(self):
        with self.assertRaisesRegex(ValueError, "source URL"):
            build_external_source_evidence_records("pdf", "sha", [{
                "row_index": 1, "field": "horse_no", "external_source_check": "confirmed",
                "external_source_value": "8",
            }])

    def test_external_evidence_does_not_resolve_ocr_benchmark_ambiguity(self):
        benchmark = evaluate_horse_number_benchmark([18], [{
            "row_index": 13,
            "candidates": [{"value": "13", "confidence": 95}, {"value": "18", "confidence": 89}],
            "family_summary": {"top_candidate": None, "ambiguous": True},
        }])
        evidence = build_external_source_evidence_records("pdf", "sha", [{
            "row_index": 13, "field": "horse_no", "external_source_check": "confirmed",
            "external_source_value": "18", "external_source_url": "https://jra.example/result",
        }])
        self.assertTrue(benchmark["rows"][0]["family_ambiguous"])
        self.assertFalse(benchmark["rows"][0]["family_consensus_exact"])
        self.assertEqual(evidence[0]["external_source_value"], "18")
        self.assertFalse(evidence[0]["production_eligible"])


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
