import unittest
from training_data_staging import stage_training_records, link_training_to_future_races
from training_identity_crosswalk import apply_verified_identity_crosswalk, validate_identity_crosswalk

def workout(**overrides):
    row = {
        "source_id": "private-jv-export",
        "source_url": "https://jra-van.jp/dlb/sdv/sdk/JV-Data4901.pdf",
        "retrieved_at": "2026-12-14T20:00:00+09:00",
        "license_status": "review_required",
        "training_date": "2026-12-10",
        "horse_bloodline_number": "2020101234",
        "horse_name": None,
        "course_type": "坂路",
        "cumulative_4f_seconds": 52.1,
    }
    row.update(overrides)
    return row

def mapping(**overrides):
    row = {
        "horse_bloodline_number": "2020101234",
        "horse_profile_id": "pw01dud10-2023/107074-0E",
        "horse_registration_number": "2020-12345",
        "verification_status": "verified",
        "evidence_source_url": "https://www.jra.go.jp/JRADB/accessU.html",
        "evidence_reference": "official individual horse record; manually checked",
        "verified_at": "2026-12-14T20:30:00+09:00",
    }
    row.update(overrides)
    return row

class TrainingIdentityCrosswalkTests(unittest.TestCase):
    def test_applies_only_explicitly_verified_mapping_and_preserves_evidence(self):
        result = apply_verified_identity_crosswalk(stage_training_records([workout()]), [mapping()])
        row = result["records"][0]
        self.assertEqual(row["horse_profile_id"], mapping()["horse_profile_id"])
        self.assertEqual(row["horse_registration_number"], "2020-12345")
        self.assertEqual(row["horse_bloodline_number"], "2020101234")
        self.assertEqual(row["identity_crosswalk_evidence_reference"],
                         "official individual horse record; manually checked")
        self.assertEqual(result["identity_crosswalk_audit"]["matched_training_record_count"], 1)
        self.assertEqual(result["analysis_eligible_record_count"], 0)

    def test_review_required_mapping_is_not_applied(self):
        result = apply_verified_identity_crosswalk(
            stage_training_records([workout()]), [mapping(verification_status="review_required")])
        self.assertIsNone(result["records"][0].get("horse_profile_id"))
        self.assertEqual(result["identity_crosswalk_audit"]["review_required_mapping_count"], 1)

    def test_existing_identifier_conflict_is_not_overwritten(self):
        result = apply_verified_identity_crosswalk(
            stage_training_records([workout(horse_profile_id="other/horse")]), [mapping()])
        self.assertEqual(result["records"][0]["horse_profile_id"], "other/horse")
        self.assertEqual(result["identity_crosswalk_audit"]["identity_conflict_count"], 1)

    def test_duplicate_and_many_to_one_mappings_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate bloodline"):
            validate_identity_crosswalk([mapping(), mapping()])
        with self.assertRaisesRegex(ValueError, "multiple bloodline"):
            validate_identity_crosswalk([mapping(), mapping(horse_bloodline_number="2020109999")])

    def test_requires_evidence_and_timezone(self):
        with self.assertRaisesRegex(ValueError, "evidence_reference"):
            validate_identity_crosswalk([mapping(evidence_reference="")])
        with self.assertRaisesRegex(ValueError, "explicit timezone"):
            validate_identity_crosswalk([mapping(verified_at="2026-12-14T20:30:00")])

    def test_does_not_apply_mapping_by_horse_name(self):
        result = apply_verified_identity_crosswalk(
            stage_training_records([workout(horse_bloodline_number="2020105678")]), [mapping()])
        self.assertIsNone(result["records"][0].get("horse_profile_id"))
        self.assertEqual(result["identity_crosswalk_audit"]["matched_training_record_count"], 0)

    def test_mapped_identity_can_join_official_flat_race_exactly(self):
        staged = stage_training_records([workout(license_status="approved")])
        mapped = apply_verified_identity_crosswalk(staged, [mapping()])
        race = {
            "date": "2026-12-12", "surface": "芝", "race_class": "3歳以上1勝クラス",
            "horse_profile_id": "pw01dud10-2023/107074-0E",
            "horse_registration_number": "2020-12345", "individual_last3f": 34.2,
        }
        linked = link_training_to_future_races(mapped, [race])
        self.assertEqual(linked["matched_pair_count"], 1)
        self.assertEqual(linked["links"][0]["identity_type"], "profile")

if __name__ == "__main__":
    unittest.main()
