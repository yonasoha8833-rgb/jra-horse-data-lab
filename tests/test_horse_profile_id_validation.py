import unittest

from race_analysis import _horse_profile_id


class HorseProfileIdValidationTests(unittest.TestCase):
    def test_accepts_profile_ids_matching_javascript_contract(self):
        self.assertEqual(_horse_profile_id("pw01horseA/AA"), "pw01horseA/AA")
        self.assertEqual(_horse_profile_id("abc-123/XYZ-9"), "abc-123/XYZ-9")

    def test_rejects_malformed_profile_ids(self):
        for value in ("", None, "horse", "/id", "id/", "id/name/extra", "id/name?", "id name/name"):
            with self.subTest(value=value):
                self.assertIsNone(_horse_profile_id(value))

    def test_trims_surrounding_whitespace(self):
        self.assertEqual(_horse_profile_id("  pw01horseA/AA  "), "pw01horseA/AA")


if __name__ == "__main__":
    unittest.main()
