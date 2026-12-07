import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_lap_cell_cropping import crop_profile_cells


class SharedCellCroppingTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (1464, 1035), "white")
        self.columns = (
            ("horse_no", 10, 40, "official"),
            ("lap_01", 40, 100, "tracking_reference"),
        )

    def test_crops_each_row_and_column_with_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = crop_profile_cells(
                self.image, reference_width=1464, reference_height=1035,
                y_top=100, y_bottom=900, row_count=2, columns=self.columns,
                output_dir=Path(tmp), profile_name="test_profile",
            )
            self.assertEqual(len(result), 4)
            self.assertEqual([item["row_index"] for item in result], [1, 1, 2, 2])
            self.assertTrue(all(Path(item["crop"]).exists() for item in result))
            self.assertTrue(all(not item["production_eligible"] for item in result))
            self.assertEqual(result[0]["source_class"], "official")

    def test_allows_and_preserves_explicit_blank_gutter(self):
        columns = (("left", 10, 30), ("right", 50, 70))
        with tempfile.TemporaryDirectory() as tmp:
            result = crop_profile_cells(
                self.image, reference_width=1464, reference_height=1035,
                y_top=100, y_bottom=900, row_count=1, columns=columns,
                excluded_gutters=((30, 50),), output_dir=Path(tmp),
                profile_name="gutter_test",
            )
            self.assertEqual(len(result), 2)

    def test_rejects_gutter_overlapping_a_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "overlaps"):
                crop_profile_cells(
                    self.image, reference_width=1464, reference_height=1035,
                    y_top=100, y_bottom=900, row_count=1, columns=self.columns,
                    excluded_gutters=((35, 45),), output_dir=Path(tmp),
                    profile_name="bad_gutter",
                )

    def test_rejects_aspect_ratio_mismatch(self):
        bad_image = Image.new("RGB", (1464, 1100), "white")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "aspect ratio"):
                crop_profile_cells(
                    bad_image, reference_width=1464, reference_height=1035,
                    y_top=100, y_bottom=900, row_count=1, columns=self.columns,
                    output_dir=Path(tmp), profile_name="bad_aspect",
                )

    def test_rejects_overlapping_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "non-overlapping"):
                crop_profile_cells(
                    self.image, reference_width=1464, reference_height=1035,
                    y_top=100, y_bottom=900, row_count=1,
                    columns=(("a", 10, 50), ("b", 40, 60)),
                    output_dir=Path(tmp), profile_name="overlap",
                )


if __name__ == "__main__":
    unittest.main()
