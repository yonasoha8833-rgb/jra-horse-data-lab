import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from diagnose_jra_lap_profile_ocr import ocr_cell


class JraLapOcrFieldLanguageTests(unittest.TestCase):
    @patch("diagnose_jra_lap_profile_ocr.subprocess.run")
    def test_horse_name_uses_japanese_without_numeric_whitelist(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n",
            stderr="",
        )
        ocr_cell(Path("row_01_horse_name.png"), "horse_name")
        args = run.call_args.args[0]
        self.assertIn("jpn+eng", args)
        self.assertNotIn("tessedit_char_whitelist=0123456789.", args)

    @patch("diagnose_jra_lap_profile_ocr.subprocess.run")
    def test_tracking_lap_uses_numeric_english_whitelist(self, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n",
            stderr="",
        )
        ocr_cell(Path("row_01_lap_01_200m.png"), "lap_01_200m")
        args = run.call_args.args[0]
        self.assertIn("eng", args)
        self.assertIn("tessedit_char_whitelist=0123456789.", args)


if __name__ == "__main__":
    unittest.main()
