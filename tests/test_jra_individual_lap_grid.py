import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_grid import validate_reference_grid


class ReferenceGridValidationTests(unittest.TestCase):
    def valid_args(self):
        return {
            "reference_width": 1464,
            "reference_height": 1035,
            "image_width": 6100,
            "image_height": 4312,
            "x_bounds": [54, 79, 109, 207, 975, 1032],
            "y_top": 220,
            "y_bottom": 829,
            "row_count": 18,
            "field_count": 5,
        }

    def test_accepts_reference_page_geometry(self):
        result = validate_reference_grid(**self.valid_args())
        self.assertTrue(result["passed"])
        self.assertEqual(result["coordinate_scope"], "single_reference_pdf_only")
        self.assertFalse(result["production_import"])

    def test_rejects_wrong_boundary_count(self):
        args = self.valid_args()
        args["x_bounds"] = [54, 79, 109]
        with self.assertRaisesRegex(ValueError, "field count"):
            validate_reference_grid(**args)

    def test_rejects_non_monotonic_boundaries(self):
        args = self.valid_args()
        args["x_bounds"] = [54, 109, 79, 207, 975, 1032]
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            validate_reference_grid(**args)

    def test_rejects_aspect_ratio_mismatch(self):
        args = self.valid_args()
        args["image_height"] = 5000
        with self.assertRaisesRegex(ValueError, "aspect ratio"):
            validate_reference_grid(**args)

    def test_rejects_vertical_bounds_outside_reference(self):
        args = self.valid_args()
        args["y_bottom"] = 1040
        with self.assertRaisesRegex(ValueError, "Y boundaries"):
            validate_reference_grid(**args)


if __name__ == "__main__":
    unittest.main()
