import unittest

from jra_registry_parser import (
    build_unique_name_index,
    find_ambiguous_registration_lines,
    find_duplicate_registration_candidates,
    parse_registry_text,
)


class JraRegistryParserTests(unittest.TestCase):
    def test_parses_name_followed_by_registration_number(self):
        rows = parse_registry_text("アイファーバトル 2023-01631")
        self.assertEqual(rows, [{
            "horse_name": "アイファーバトル",
            "horse_registration_number": "2023-01631",
        }])

    def test_parses_registration_number_followed_by_name(self):
        rows = parse_registry_text("2023-01631 アイファーバトル")
        self.assertEqual(rows[0]["horse_name"], "アイファーバトル")

    def test_strips_market_trade_annotation(self):
        rows = parse_registry_text("市場取引馬 ピースヒロフェイス 2023-01060")
        self.assertEqual(rows[0]["horse_name"], "ピースヒロフェイス")

    def test_strips_foreign_and_first_jra_start_annotations(self):
        rows = parse_registry_text("外 フォルトレス 2024-00001")
        self.assertEqual(rows[0]["horse_name"], "フォルトレス")
        rows = parse_registry_text("（地）フェナティオサ （初出走 JRA） 2024-00002")
        self.assertEqual(rows[0]["horse_name"], "フェナティオサ")

    def test_rejects_ocr_false_positive_containing_neighboring_columns(self):
        self.assertEqual(
            parse_registry_text("4||アフ|フェリシタス|2o22.4.18(鈴木慎太郎) 2024-02530"),
            [],
        )

    def test_rejects_actual_registry_ocr_line_with_registration_number_first(self):
        # Regression sample copied from the OCR artifact for official JRA
        # registry PDF pages 1-2 (run 50442517510). The registration number
        # is followed by merged neighboring columns, not a clean horse name.
        raw_line = (
            "2024-02530            4| |ア     フ      |フェリシタ ス|"
            "2o22. 4.18     (鈴木慎太郎)"
        )
        self.assertEqual(parse_registry_text(raw_line), [])

    def test_still_rejects_text_after_registration_number(self):
        self.assertEqual(parse_registry_text("馬名 2023-01631 父名"), [])

    def test_rejects_lines_with_multiple_numbers(self):
        self.assertEqual(parse_registry_text("馬名 2023-01631 2024-00001"), [])

    def test_rejects_ambiguous_multi_column_line(self):
        self.assertEqual(parse_registry_text("馬名 2023-01631 父名 母名"), [])

    def test_rejects_invalid_registration_number(self):
        self.assertEqual(parse_registry_text("馬名 202301631"), [])

    def test_duplicate_registration_number_is_rejected_for_all_names(self):
        rows = parse_registry_text("馬A 2023-01631\n馬B 2023-01631")
        self.assertEqual(rows, [])

    def test_duplicate_registration_candidates_remain_visible_for_manual_review(self):
        duplicates = find_duplicate_registration_candidates(
            "馬A 2023-01631\n馬B 2023-01631"
        )
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0]["horse_registration_number"], "2023-01631")
        self.assertEqual(duplicates[0]["candidate_count"], 2)
        self.assertEqual(
            [row["line_number"] for row in duplicates[0]["candidates"]],
            [1, 2],
        )
        # Production extraction remains conservative and rejects both.
        self.assertEqual(
            parse_registry_text("馬A 2023-01631\n馬B 2023-01631"),
            [],
        )

    def test_normalizes_fullwidth_digits_and_hyphen(self):
        rows = parse_registry_text("テストホース ２０２３－０１６３１")
        self.assertEqual(rows[0]["horse_registration_number"], "2023-01631")

    def test_flags_ocr_digit_letter_confusion_without_correcting(self):
        findings = find_ambiguous_registration_lines("馬名 2O23-0I631")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["line_number"], 1)
        self.assertIn("O/I/l", findings[0]["review_reason"])

    def test_does_not_flag_valid_registration_number(self):
        self.assertEqual(find_ambiguous_registration_lines("馬名 2023-01631"), [])

    def test_unique_name_index_excludes_same_name_conflicts(self):
        rows = [
            {"horse_name": "同名馬", "horse_registration_number": "2023-00001"},
            {"horse_name": "同名馬", "horse_registration_number": "2024-00002"},
            {"horse_name": "一意馬", "horse_registration_number": "2022-00003"},
        ]
        self.assertEqual(build_unique_name_index(rows), {"一意馬": "2022-00003"})


if __name__ == "__main__":
    unittest.main()
