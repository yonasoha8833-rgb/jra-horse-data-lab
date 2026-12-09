import unittest

from scripts.stage_external_csv import stage_rows


MANIFEST = {
    "source_id": "test_source",
    "source_name": "Test Dataset",
    "source_url": "https://example.org/dataset",
    "license_name": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "approved_for_ingestion": True,
}
MAPPING = {
    "開催日": "date",
    "競馬場": "track",
    "R": "race_number",
    "馬番": "horse_number",
    "馬名": "horse_name",
}


def row(**overrides):
    value = {"開催日": "2026-11-15", "競馬場": "京都", "R": "7",
             "馬番": "6", "馬名": "テストホース"}
    value.update(overrides)
    return value


class StageExternalCsvTests(unittest.TestCase):
    def test_stages_valid_rows_with_complete_provenance(self):
        result = stage_rows([row()], MAPPING, MANIFEST, "2026-12-09T00:00:00+00:00")
        self.assertEqual(result["accepted_count"], 1)
        record = result["accepted_records"][0]
        self.assertEqual(record["horse_number"], 6)
        self.assertEqual(record["source_provenance"]["license_name"], "CC BY 4.0")
        self.assertEqual(record["source_provenance"]["source_row_number"], 2)
        self.assertEqual(record["data_quality_status"], "external_staged_unverified")
        self.assertFalse(result["automatic_merge_performed"])

    def test_refuses_source_without_explicit_ingestion_approval(self):
        manifest = {**MANIFEST, "approved_for_ingestion": False}
        with self.assertRaisesRegex(ValueError, "not approved"):
            stage_rows([row()], MAPPING, manifest)

    def test_rejects_horse_number_without_guessing(self):
        result = stage_rows([row(馬番="O6")], MAPPING, MANIFEST)
        self.assertEqual(result["accepted_count"], 0)
        self.assertIn("horse_number must be an explicit ASCII integer",
                      result["rejected_records"][0]["errors"])

    def test_rejects_out_of_range_horse_number(self):
        result = stage_rows([row(馬番="19")], MAPPING, MANIFEST)
        self.assertEqual(result["accepted_count"], 0)
        self.assertIn("horse_number_out_of_range",
                      result["rejected_records"][0]["errors"])

    def test_rejects_duplicate_runner_rows_as_a_group(self):
        result = stage_rows([row(), row()], MAPPING, MANIFEST)
        self.assertEqual(result["accepted_count"], 0)
        self.assertEqual(result["rejected_count"], 2)
        self.assertTrue(all(item["reason"] == "duplicate_runner_identity"
                            for item in result["rejected_records"]))

    def test_rejects_missing_required_mapping(self):
        mapping = {"競馬場": "track", "R": "race_number",
                   "馬番": "horse_number", "馬名": "horse_name"}
        with self.assertRaisesRegex(ValueError, "field_mapping must include: date"):
            stage_rows([row()], mapping, MANIFEST)

    def test_preserves_unmapped_raw_values_without_treating_them_as_verified(self):
        result = stage_rows([row(着順="1", 上がり="34.2")], MAPPING, MANIFEST)
        provenance = result["accepted_records"][0]["source_provenance"]
        self.assertEqual(provenance["raw_source_row"]["着順"], "1")
        self.assertEqual(result["accepted_records"][0]["data_quality_status"],
                         "external_staged_unverified")


if __name__ == "__main__":
    unittest.main()
