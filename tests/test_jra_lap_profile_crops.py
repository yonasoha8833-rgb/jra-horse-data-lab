import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_lap_profile_crops import crop_jra_lap_page


class JraLapProfileAdapterTests(unittest.TestCase):
    def _run(self, profile, expected_rows, expected_columns):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "page.png"
            Image.new("RGB", (1464, 1035), "white").save(source)
            result = crop_jra_lap_page(source, profile=profile, output_dir=root / "crops")
            self.assertEqual(len(result), expected_rows * expected_columns)
            self.assertEqual(result[0]["row_index"], 1)
            self.assertEqual(result[-1]["row_index"], expected_rows)
            self.assertTrue(all(item["profile"] == profile for item in result))
            self.assertTrue(all(not item["production_eligible"] for item in result))

    def test_tokyo_profile_uses_18_rows_and_23_fields(self):
        self._run("tokyo_japan_cup_2026", 18, 23)

    def test_chukyo_profile_uses_16_rows_and_20_fields(self):
        self._run("chukyo_champions_cup_2026", 16, 20)

    def test_unknown_profile_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "page.png"
            Image.new("RGB", (1464, 1035), "white").save(source)
            with self.assertRaisesRegex(ValueError, "Unknown"):
                crop_jra_lap_page(source, profile="other", output_dir=Path(tmp) / "out")

    def test_chukyo_profile_rejects_wrong_aspect_before_cropping(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "page.png"
            Image.new("RGB", (1464, 1100), "white").save(source)
            with self.assertRaisesRegex(ValueError, "aspect ratio"):
                crop_jra_lap_page(source, profile="chukyo_champions_cup_2026",
                                  output_dir=Path(tmp) / "out")


if __name__ == "__main__":
    unittest.main()
