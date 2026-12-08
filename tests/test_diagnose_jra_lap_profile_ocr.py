import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from diagnose_jra_lap_profile_ocr import ocr_cell


TSV_HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\t"
    "width\theight\tconf\ttext\n"
)
TSV_WITH_WORD = TSV_HEADER + "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t92\t8\n"


class JraLapOcrFieldLanguageTests(unittest.TestCase):
    @patch("diagnose_jra_lap_profile_ocr.subprocess.run")
    def test_horse_name_uses_japanese_without_numeric_whitelist(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=TSV_HEADER, stderr="",
        )
        result = ocr_cell(Path("row_01_horse_name.png"), "horse_name")
        args = run.call_args.args[0]
        self.assertIn("jpn+eng", args)
        self.assertNotIn("tessedit_char_whitelist=0123456789.", args)
        self.assertEqual(result["alternates"], [])

    @patch("diagnose_jra_lap_profile_ocr.subprocess.run")
    def test_tracking_lap_uses_numeric_english_whitelist(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=TSV_HEADER, stderr="",
        )
        ocr_cell(Path("row_01_lap_01_200m.png"), "lap_01_200m")
        args = run.call_args.args[0]
        self.assertIn("eng", args)
        self.assertIn("tessedit_char_whitelist=0123456789.", args)
        run.assert_called_once()

    @patch("diagnose_jra_lap_profile_ocr.subprocess.run")
    def test_horse_number_keeps_raw_and_grayscale_candidates_separate(self, run):
        from PIL import Image

        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=TSV_WITH_WORD, stderr="",
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            crop = Path(temp_dir) / "horse_no.png"
            Image.new("RGB", (60, 40), "white").save(crop)
            result = ocr_cell(crop, "horse_no")

        self.assertEqual(run.call_count, 5)
        primary_args = run.call_args_list[0].args[0]
        alternate_args = [call.args[0] for call in run.call_args_list[1:]]
        self.assertEqual(primary_args[1], str(crop))
        self.assertTrue(all(args[1] != str(crop) for args in alternate_args))
        self.assertTrue(all(
            "tessedit_char_whitelist=0123456789." in args
            for args in alternate_args[:3]
        ))
        self.assertIn(
            "tessedit_char_whitelist=0123456789",
            alternate_args[3],
        )
        self.assertNotIn(
            "tessedit_char_whitelist=0123456789.",
            alternate_args[3],
        )
        self.assertEqual(result["words"], [{"text": "8", "confidence": 92.0}])
        self.assertEqual(len(result["alternates"]), 4)
        self.assertEqual(
            [candidate["method"] for candidate in result["alternates"]],
            ["grayscale_autocontrast_2x", "otsu_black_on_white_2x",
             "otsu_white_on_black_2x", "inner_gray_otsu_4x_psm10"],
        )
        self.assertTrue(all(
            candidate["words"] == [{"text": "8", "confidence": 92.0}]
            for candidate in result["alternates"]
        ))


if __name__ == "__main__":
    unittest.main()
