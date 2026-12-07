import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from jra_chukyo_individual_lap_grid import (
    CHUKYO_COLUMNS, EXCLUDED_GUTTERS, ROW_COUNT, validate_chukyo_profile,
)


class ChukyoProfileTests(unittest.TestCase):
    def test_accepts_reference_render_dimensions(self):
        result = validate_chukyo_profile(image_width=7016, image_height=4961)
        self.assertTrue(result["passed"])
        self.assertEqual(result["row_count"], 16)
        self.assertEqual(result["lap_field_count"], 9)
        self.assertFalse(result["production_import"])

    def test_lap_columns_cover_200m_through_1800m(self):
        lap_fields = [item[0] for item in CHUKYO_COLUMNS if item[0].startswith("lap_")]
        self.assertEqual(lap_fields, [f"lap_{i:02d}_{d}m" for i, d in enumerate(
            (200, 400, 600, 800, 1000, 1200, 1400, 1600, 1800), 1
        )])

    def test_blank_gutter_is_excluded(self):
        self.assertEqual(EXCLUDED_GUTTERS, ((839, 901),))
        self.assertFalse(any(left < 901 and right > 839
                             for _, left, right, _ in CHUKYO_COLUMNS))

    def test_official_and_tracking_reference_fields_are_distinguished(self):
        source_classes = {name: kind for name, _, _, kind in CHUKYO_COLUMNS}
        self.assertEqual(source_classes["finish_time"], "official")
        self.assertEqual(source_classes["official_last_3f"], "official")
        self.assertEqual(source_classes["lap_01_200m"], "tracking_reference")
        self.assertEqual(source_classes["front_max_speed"], "tracking_reference")

    def test_rejects_aspect_ratio_mismatch(self):
        with self.assertRaisesRegex(ValueError, "aspect ratio"):
            validate_chukyo_profile(image_width=7016, image_height=5000)

    def test_profile_has_sixteen_rows(self):
        self.assertEqual(ROW_COUNT, 16)


if __name__ == "__main__":
    unittest.main()
