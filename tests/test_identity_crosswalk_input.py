import csv, json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from identity_crosswalk_input import read_identity_crosswalk_input

def mapping():
    return {
        "horse_bloodline_number": "2020101234",
        "horse_profile_id": "pw01dud10-2023/107074-0E",
        "horse_registration_number": "2020-12345",
        "verification_status": "verified",
        "evidence_source_url": "https://www.jra.go.jp/JRADB/accessU.html",
        "evidence_reference": "official individual horse record; manually checked",
        "verified_at": "2026-12-14T20:30:00+09:00",
    }

class IdentityCrosswalkInputTests(unittest.TestCase):
    def test_reads_valid_json_array(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.json"
            path.write_text(json.dumps([mapping()]), encoding="utf-8")
            self.assertEqual(read_identity_crosswalk_input(path), [mapping()])

    def test_reads_valid_utf8_csv(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(mapping()))
                writer.writeheader()
                writer.writerow(mapping())
            self.assertEqual(read_identity_crosswalk_input(path), [mapping()])

    def test_rejects_duplicate_and_unknown_headers(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.csv"
            path.write_text(",".join(list(mapping()) + ["horse_profile_id"]) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicates"):
                read_identity_crosswalk_input(path)
            path.write_text(",".join(list(mapping()) + ["unknown"]) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown columns"):
                read_identity_crosswalk_input(path)

    def test_rejects_missing_columns_and_wrong_row_width(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.csv"
            path.write_text("horse_bloodline_number,verification_status\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing required columns"):
                read_identity_crosswalk_input(path)
            path.write_text(",".join(mapping()) + "\nshort,row\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected column count"):
                read_identity_crosswalk_input(path)

    def test_rejects_non_array_json_and_invalid_evidence_status(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.json"
            path.write_text(json.dumps({"records": [mapping()]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "array"):
                read_identity_crosswalk_input(path)
            bad = mapping()
            bad["verification_status"] = "approved_by_name"
            path.write_text(json.dumps([bad]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "verification_status"):
                read_identity_crosswalk_input(path)

    def test_rejects_other_extensions(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "crosswalk.xlsx"
            path.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "csv or .json"):
                read_identity_crosswalk_input(path)

if __name__ == "__main__":
    unittest.main()
