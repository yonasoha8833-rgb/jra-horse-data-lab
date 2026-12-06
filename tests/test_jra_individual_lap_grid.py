import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_individual_lap_grid import (
    REFERENCE_COLUMNS,
    validate_reference_columns,
    validate_reference_grid,
)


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


class ReferenceColumnLayoutTests(unittest.TestCase):
    def valid_args(self):
        return {
            "reference_width": 1464,
            "reference_height": 1035,
            "image_width": 7016,
            "image_height": 4961,
            "column_regions": REFERENCE_COLUMNS,
            "y_top": 220,
            "y_bottom": 829,
            "row_count": 18,
            "field_count": len(REFERENCE_COLUMNS),
        }

    def test_reference_columns_have_expected_field_order(self):
        names = [region[0] for region in REFERENCE_COLUMNS]
        self.assertEqual(len(names), 23)
        self.assertEqual(names[:3], ["finish_order", "horse_no", "horse_name"])
        self.assertEqual(names[3:15], [f"lap_{i:02d}" for i in range(1, 13)])
        self.assertEqual(names[15:], [
            "finish_time", "first_3f", "passage_1000m", "last_4f",
            "official_last_3f", "last_2f", "front_max_speed", "back_max_speed",
        ])

    def test_blank_gutter_is_not_assigned_to_any_field(self):
        result = validate_reference_columns(**self.valid_args())
        self.assertTrue(result["passed"])
        self.assertEqual(result["column_layout"], "explicit_regions_with_excluded_gutters")
        self.assertEqual(REFERENCE_COLUMNS[14], ("lap_12", 899, 961))
        self.assertEqual(REFERENCE_COLUMNS[15:], (
            ("finish_time", 975, 1032),
            ("first_3f", 1032, 1089),
            ("passage_1000m", 1089, 1146),
            ("last_4f", 1146, 1204),
            ("official_last_3f", 1204, 1261),
            ("last_2f", 1261, 1318),
            ("front_max_speed", 1318, 1345),
            ("back_max_speed", 1345, 1404),
        ))
        self.assertFalse(result["production_import"])

    def test_rejects_overlapping_regions(self):
        args = self.valid_args()
        args["column_regions"] = (("a", 10, 30), ("b", 29, 40))
        args["field_count"] = 2
        with self.assertRaisesRegex(ValueError, "non-overlapping"):
            validate_reference_columns(**args)

    def test_rejects_duplicate_field_names(self):
        args = self.valid_args()
        args["column_regions"] = (("a", 10, 20), ("a", 30, 40))
        args["field_count"] = 2
        with self.assertRaisesRegex(ValueError, "unique"):
            validate_reference_columns(**args)

    def test_rejects_out_of_page_regions(self):
        args = self.valid_args()
        args["column_regions"] = (("bad", 1450, 1470),)
        args["field_count"] = 1
        with self.assertRaisesRegex(ValueError, "outside"):
            validate_reference_columns(**args)


if __name__ == "__main__":
    unittest.main()
