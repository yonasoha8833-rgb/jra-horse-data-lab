import math
import unittest

from race_analysis import _number


class FiniteNumericValidationTests(unittest.TestCase):
    def test_rejects_nan_and_infinities(self):
        for value in (float("nan"), float("inf"), float("-inf"), "NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value):
                self.assertIsNone(_number(value))

    def test_accepts_finite_numbers_and_numeric_strings(self):
        self.assertEqual(_number(12), 12.0)
        self.assertEqual(_number("34.5"), 34.5)

    def test_keeps_missing_and_invalid_values_as_none(self):
        for value in (None, "", "not-a-number", object()):
            with self.subTest(value=repr(value)):
                self.assertIsNone(_number(value))


if __name__ == "__main__":
    unittest.main()
