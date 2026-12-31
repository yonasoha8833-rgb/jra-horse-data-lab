import unittest

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None

from jra_pdf_parser import _ocr_identifier_vertical_bounds, _last_valid_ocr_runner_center, _ocr_runner_row_bounds, _ocr_runner_identity_bounds, _ocr_declared_field_size, HEADCOUNT_LABEL_SCAN_OFFSETS, _consensus_declared_field_size, _consensus_declared_field_size_windows, _propagate_pdf_identity, _track_from_official_pdf_url, _strip_race_heading, _complete_ocr_records, _match_ocr_identifier_rows, _ocr_identifier_pairs, _ocr_tsv_lines, _ocr_identifier_column, _ocr_identifier_column_slots, _pair_identifier_columns, _pair_identifier_column_slots, _infer_identifier_pairs_from_complete_horse_column, _infer_identifier_pairs_from_complete_frame_column, _build_ocr_runner_lines, _build_verified_partial_ocr_runner_lines, _ocr_runner_lines_are_complete, _runner, parse_race_text, _ocr_single_horse_number, _verified_horse_retry, _consensus_horse_number, _select_consensus_horse_number, _verified_horse_retry_consensus, _ocr_single_frame_number, _identifier_column_inner_bounds, _identifier_column_retry_bounds, _unmatched_trailing_identifier_slots, _trailing_identifier_slot_center, _internal_identifier_slot_centers, _deduplicate_identifier_slots, _trim_trailing_identifier_outliers, _strict_ocr_finish_time, _ocr_finish_time_bounds, _ocr_finish_time_crop_bounds, _is_ocr_time_repeat_mark, _remove_horizontal_identifier_rules, _ocr_runner_name_bounds, _ocr_runner_name_retry_bounds, _ocr_runner_name_wide_bounds, _ocr_runner_demographics_bounds, _consensus_ocr_horse_name, _strict_consensus_ocr_horse_name, _apply_verified_ocr_identity, _consensus_ocr_sex_age, _attach_verified_isolated_finish_time
from jra_pdf_parser import _ocr_debug_directory


SAMPLE = """
11月 8日 晴良 （2026年5東京） 第1競走 2歳未勝利 1，600ｍ
発走 9時55分 （ダート・左）
本賞 5，900，000円
2 2 サノノファイター 牡2鹿 56 田辺 裕信 佐野 信幸氏 栗田 徹 484±0 1：39．0
6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 452＋2 1：39．2
（2頭）
JRA_OCR_HEADCOUNT_VERIFIED=2
ハロンタイム 12．4―10．8―11．5―12．3
「通過コーナー順 3→4」 上り 4F 52．0―3F 39．4
"""


class JraPdfParserTests(unittest.TestCase):
    def test_obstacle_race_heading_is_excluded(self):
        from jra_pdf_parser import _is_jump_race_header

        self.assertTrue(_is_jump_race_header("第4競走 障害3歳以上未勝利 2,910m"))
        self.assertTrue(_is_jump_race_header("第8競走 イルミネーションジャンプステークス 3,570m"))
        self.assertFalse(_is_jump_race_header("第10競走 紅梅ステークス 1,400m"))

        # OCR can place the obstacle label on a separate header line.
        self.assertTrue(_is_jump_race_header("第４競走\\n障害３歳以上未勝利\\n2,910m"))
        self.assertTrue(_is_jump_race_header("第8競走\\nイルミネーションジャンプステークス\\n3,570m"))
        # OCR can insert long spacing between the race heading and obstacle label.
        long_gap_header = "第4競走" + (" " * 350) + "障害3歳以上未勝利"
        self.assertTrue(_is_jump_race_header(long_gap_header))
        # The obstacle label may appear more than 30 OCR lines after the heading.
        long_line_gap_header = "第4競走\\n" + ("\\n".join(["OCR metadata"] * 35)) + "\\n障害3歳以上未勝利"
        self.assertTrue(_is_jump_race_header(long_line_gap_header))

    def test_jump_word_in_previous_race_text_does_not_exclude_current_heading(self):
        from jra_pdf_parser import _is_jump_race_header

        text = "前競走 イルミネーションジャンプステークス\\n第9競走 3歳以上2勝クラス 1,800m"
        self.assertFalse(_is_jump_race_header(text))

    def test_identifier_vertical_bounds_include_full_left_runner_column(self):
        self.assertEqual(_ocr_identifier_vertical_bounds("left"), (0.282, 0.58))

    def test_identifier_vertical_bounds_preserve_right_panel_crop(self):
        self.assertEqual(_ocr_identifier_vertical_bounds("right"), (0.19, 0.51))

    def test_failed_name_review_filename_is_stable_and_safe(self):
        from jra_pdf_parser import _ocr_failed_name_review_filename
        self.assertEqual(
            _ocr_failed_name_review_filename("ocr page/1", "left side", 3),
            "ocr_page_1-left_side-name-3-review.png",
        )

    def test_remove_vertical_name_cell_rules_clears_only_near_edge_full_height_lines(self):
        from PIL import Image, ImageDraw
        from jra_pdf_parser import _remove_vertical_name_cell_rules

        image = Image.new("RGB", (100, 30), "white")
        draw = ImageDraw.Draw(image)
        draw.line((1, 0, 1, 29), fill="black", width=1)
        draw.line((98, 0, 98, 29), fill="black", width=1)
        draw.line((50, 8, 50, 22), fill="black", width=2)

        cleaned = _remove_vertical_name_cell_rules(image)
        self.assertTrue(all(cleaned.getpixel((x, 15)) == (255, 255, 255) for x in (0, 1, 2, 97, 98, 99)))
        self.assertEqual(cleaned.getpixel((50, 15)), (0, 0, 0))

    def test_remove_vertical_name_cell_rules_preserves_short_edge_glyphs(self):
        from PIL import Image, ImageDraw
        from jra_pdf_parser import _remove_vertical_name_cell_rules

        image = Image.new("RGB", (100, 30), "white")
        ImageDraw.Draw(image).line((1, 10, 1, 18), fill="black", width=1)
        cleaned = _remove_vertical_name_cell_rules(image)
        self.assertEqual(cleaned.getpixel((1, 14)), (0, 0, 0))

    def test_ocr_debug_directory_is_unique_per_source_pdf(self):
        first = _ocr_debug_directory("ocr-debug", "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2hanshin8.pdf")
        second = _ocr_debug_directory("ocr-debug", "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-3hanshin1.pdf")
        self.assertEqual(first.name, "2026-2hanshin8")
        self.assertEqual(second.name, "2026-3hanshin1")
        self.assertNotEqual(first, second)

    def test_ocr_debug_directory_sanitizes_source_stem(self):
        path = _ocr_debug_directory("ocr-debug", "https://example.test/reports/2026 result 1.pdf")
        self.assertEqual(path.name, "2026_result_1")



    def test_ocr_header_retry_ignores_distance_in_lap_table(self):
        from jra_pdf_parser import _has_ocr_header_distance

        text = "第2競走 10月24日 雨 良 1,8004\n4|4|イニシャルポイント牝2\nハロンタイム 13.0-11.5\n200m 400m 600m 800m 1,000m 1,200m 1,400m\n"
        self.assertFalse(_has_ocr_header_distance(text))

    def test_ocr_header_distance_is_detected_before_runner_rows(self):
        from jra_pdf_parser import _has_ocr_header_distance

        text = "第2競走 10月24日 雨 良 1,800m (芝・左)\n4|4|イニシャルポイント牝2\nハロンタイム 13.0-11.5\n"
        self.assertTrue(_has_ocr_header_distance(text))

    def test_header_ocr_bands_include_wide_layout_pass(self):
        from pathlib import Path

        source = Path("jra_pdf_parser.py").read_text(encoding="utf-8")
        self.assertIn("(0.04, 0.36, 6)", source)

    def test_header_metadata_detector_accepts_distance_without_race_number(self):
        from jra_pdf_parser import _has_race_header_metadata

        self.assertTrue(_has_race_header_metadata("3歳未勝利 1，600ｍ"))
        self.assertTrue(_has_race_header_metadata("11月 8日 晴良"))
        self.assertFalse(_has_race_header_metadata("JES exe 5.900.000円"))


    def test_header_ocr_metadata_is_attached_before_runner_rows(self):
        from jra_pdf_parser import _attach_ocr_header_reads

        body = (
            "第1競走\n"
            "発走10時05分\n"
            "1|1 テストホース 牡3鹿 57 騎手 1:27.0\n"
        )
        header = [
            "第1競走 3月29日 晴良 (2026年中京) 第6日 3歳未勝利 1,400¢%",
            "(ダート・左)",
        ]
        merged = _attach_ocr_header_reads(body, header)
        rows = parse_race_text(
            merged,
            source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1chukyo6.pdf",
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], "2026-03-29")
        self.assertEqual(rows[0]["distance"], 1400)
        self.assertEqual(rows[0]["surface"], "ダート")

    def test_header_ocr_can_supply_only_its_directly_read_race_heading(self):
        from jra_pdf_parser import _attach_ocr_header_reads

        body = "発走10時05分\n1|1 テストホース 牡3鹿 57 騎手 1:27.0\n"
        header = ["第2競走 3月29日 晴良 1,200ｍ", "(芝・左)"]
        merged = _attach_ocr_header_reads(body, header)
        rows = parse_race_text(
            merged,
            source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1chukyo6.pdf",
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["race_number"], 2)
        self.assertEqual(rows[0]["distance"], 1200)

    def test_header_ocr_does_not_attach_metadata_to_conflicting_race_heading(self):
        from jra_pdf_parser import _attach_ocr_header_reads

        body = "第1競走\n1|1 テストホース 牡3鹿 57 騎手 1:27.0\n"
        header = ["第2競走 3月29日 晴良 1,200ｍ"]
        self.assertEqual(_attach_ocr_header_reads(body, header), body)

    def test_header_ocr_ignores_unrelated_additional_notes_heading(self):
        from jra_pdf_parser import _attach_ocr_header_reads

        body = (
            "第2競走\n"
            "発走10時35分\n"
            "1|1 テストホース 牡3鹿 57 騎手 1:27.0\n"
            "追加記事（第4回東京競馬第7日第4競走）\n"
        )
        header = [
            "第2競走 10月24日 雨 良 (2026年東京) 第8日 2歳未勝利 1,800%x",
            "(芝・左)",
        ]
        merged = _attach_ocr_header_reads(body, header)
        rows = parse_race_text(
            merged,
            source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4tokyo8.pdf",
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["race_number"], 2)
        self.assertEqual(rows[0]["date"], "2026-10-24")
        self.assertEqual(rows[0]["distance"], 1800)
        self.assertEqual(rows[0]["surface"], "芝")
        self.assertEqual(rows[0]["going"], "良")


    def test_wide_name_crop_bounds_extend_beyond_clipped_standard_crop(self):
        self.assertEqual(_ocr_runner_name_wide_bounds(1000), (80, 265))

    def test_wide_name_consensus_requires_all_four_exact_clean_reads(self):
        readings = [
            "| / / ミスターキャンベラ|",
            "| / / ミスターキャンベラ|",
            "| / / ミスターキャンベラ|",
            "| / / ミスターキャンベラ|",
        ]
        self.assertEqual(
            _strict_consensus_ocr_horse_name(readings),
            "ミスターキャンベラ",
        )
        self.assertIsNone(
            _strict_consensus_ocr_horse_name(readings[:3] + ["ミスターキャンペベラ"])
        )
        self.assertIsNone(
            _strict_consensus_ocr_horse_name(readings[:3] + [""])
        )

    def test_verified_identity_replaces_combined_row_name(self):
        row = _apply_verified_ocr_identity(
            "誤読された馬名 牡3鹿 55 1:23.4", "正しい馬名", ("牝", 3)
        )
        parsed = _runner(f"2|2 {row}")
        self.assertEqual(parsed["horse_name"], "正しい馬名")
        self.assertEqual(parsed["sex"], "牝")
        self.assertEqual(parsed["finish_time"], "1:23.4")

    def test_verified_name_without_demographics_keeps_demographics_null(self):
        row = _apply_verified_ocr_identity(
            "誤読された馬名 牡3鹿 55 1:23.4", "正しい馬名", None
        )
        parsed = _runner(f"2|2 {row}")
        self.assertEqual(parsed["horse_name"], "正しい馬名")
        self.assertIsNone(parsed["sex"])
        self.assertIsNone(parsed["age"])

    def test_unverified_name_rejects_even_parseable_combined_row(self):
        row = _apply_verified_ocr_identity(
            "誤読された馬名 牡3鹿 55 1:23.4", "", ("牡", 3)
        )
        self.assertEqual(row, "")
        self.assertIsNone(_runner(f"2|2 {row}"))

    def test_runner_rejects_unverified_missing_demographics(self):
        self.assertIsNone(_runner("2|2 サノノファイター 56 田辺 裕信 1:39.0"))

    def test_runner_accepts_only_independently_verified_name_without_demographics(self):
        runner = _runner(
            "2|2 サノノファイター JRA_DEMOGRAPHICS_UNREADABLE 56 田辺 裕信 1:39.0"
        )
        self.assertIsNotNone(runner)
        self.assertEqual(runner["horse_name"], "サノノファイター")
        self.assertIsNone(runner["sex"])
        self.assertIsNone(runner["age"])
        self.assertEqual(runner["finish_time"], "1:39.0")

    def test_runner_still_parses_verified_demographics_when_present(self):
        runner = _runner("2|2 サノノファイター 牡2鹿 56 田辺 裕信 1:39.0")
        self.assertIsNotNone(runner)
        self.assertEqual(runner["sex"], "牡")
        self.assertEqual(runner["age"], 2)

    def test_parses_jra_gelding_sex_label(self):
        rows = parse_race_text(
            "第1競走\n"
            "9月12日 晴良 （2026年4阪神） 第1競走 3歳未勝利 1,400ｍ\n"
            "8 8 バトラーズワーフ 騸4黒鹿 58 坂口智康 1:23.3\n"
            "(8頭)"
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sex"], "騸")
        self.assertEqual(rows[0]["age"], 4)

    def test_consensus_horse_number_requires_two_matching_valid_reads(self):
        self.assertEqual(_consensus_horse_number(["1", "1"]), 1)
        self.assertEqual(_consensus_horse_number(["", "5", "5"]), 5)
        self.assertIsNone(_consensus_horse_number(["1", "5"]))
        self.assertIsNone(_consensus_horse_number(["1", ""]))
        self.assertIsNone(_consensus_horse_number(["1]", "1"]))

    def test_row_consensus_must_agree_with_aligned_column_reading(self):
        self.assertEqual(_select_consensus_horse_number([8], ["8", "8", ""]), 8)
        self.assertEqual(_select_consensus_horse_number([], ["8", "8", ""]), 8)
        self.assertIsNone(_select_consensus_horse_number([5], ["8", "8", ""]))
        self.assertIsNone(_select_consensus_horse_number([], ["8", "5", ""]))
        self.assertIsNone(_select_consensus_horse_number([8, 8], ["8", "8", ""]))
        self.assertEqual(_select_consensus_horse_number([10], ["10", "", ""]), 10)
        self.assertIsNone(_select_consensus_horse_number([], ["10", "", ""]))
        self.assertIsNone(_select_consensus_horse_number([10], ["10", "8", ""]))
        self.assertIsNone(_select_consensus_horse_number([10], ["11", ""]))

    def test_contrast_retry_requires_consensus_and_frame_match(self):
        self.assertEqual(_verified_horse_retry_consensus(["5", "5", ""], 8, 5, set()), 5)
        self.assertIsNone(_verified_horse_retry_consensus(["5", "9", "9"], 8, 5, set()))
        self.assertIsNone(_verified_horse_retry_consensus(["5", "5"], 8, 6, set()))
        self.assertIsNone(_verified_horse_retry_consensus(["5", "5"], 8, 5, {5}))

    def test_independent_time_can_recover_row_only_after_full_runner_validation(self):
        row = "サノノファイター 牡2鹿 56 田辺 裕信 484±0"
        recovered = _attach_verified_isolated_finish_time(2, 2, row, "1:39.0")
        self.assertIsNotNone(recovered)
        parsed = _runner(f"2|2 {recovered}")
        self.assertEqual(parsed["horse_name"], "サノノファイター")
        self.assertEqual(parsed["finish_time"], "1:39.0")

    def test_independent_time_accepts_independently_verified_name_without_demographics(self):
        row = "タッチザスカイ JRA_DEMOGRAPHICS_UNREADABLE"
        recovered = _attach_verified_isolated_finish_time(7, 13, row, "1:17.2")
        self.assertIsNotNone(recovered)
        parsed = _runner(f"7|13 {recovered}")
        self.assertEqual(parsed["horse_name"], "タッチザスカイ")
        self.assertIsNone(parsed["sex"])
        self.assertIsNone(parsed["age"])
        self.assertEqual(parsed["finish_time"], "1:17.2")

    def test_independent_time_replaces_conflicting_row_ocr_time(self):
        row = "サノノファイター 牡2鹿 56 田辺 裕信 484±0 1:38.9"
        recovered = _attach_verified_isolated_finish_time(2, 2, row, "1:39.0")
        self.assertIsNotNone(recovered)
        parsed = _runner(f"2|2 {recovered}")
        self.assertEqual(parsed["finish_time"], "1:39.0")

    def test_independent_time_does_not_bypass_missing_identity_or_bad_time(self):
        self.assertIsNone(
            _attach_verified_isolated_finish_time(2, 2, "????? 牡2鹿 56", "1:39.0")
        )
        self.assertIsNone(
            _attach_verified_isolated_finish_time(2, 2, "サノノファイター 牡2鹿 56", None)
        )

    def test_strict_ocr_finish_time_accepts_one_plausible_isolated_time(self):
        self.assertEqual(_strict_ocr_finish_time("1:41.8"), "1:41.8")
        self.assertEqual(_strict_ocr_finish_time("１：４１．８"), "1:41.8")
        self.assertEqual(_strict_ocr_finish_time("57.0"), "0:57.0")
        self.assertEqual(_strict_ocr_finish_time("57.2"), "0:57.2")
        self.assertEqual(_strict_ocr_finish_time("1155.0"), "1:55.0")
        self.assertEqual(_strict_ocr_finish_time("1256.8"), "1:56.8")

    def test_finish_time_consensus_requires_two_matching_valid_reads(self):
        from jra_pdf_parser import _consensus_ocr_finish_time
        self.assertEqual(
            _consensus_ocr_finish_time(["1:27.1", "1:27.1", "", "noise"]),
            "1:27.1",
        )
        self.assertEqual(
            _consensus_ocr_finish_time(["1155.0", "1155.0", "1:55.0"]),
            "1:55.0",
        )
        self.assertEqual(
            _consensus_ocr_finish_time(["57.0", "0:57.0"]),
            "0:57.0",
        )
        self.assertIsNone(_consensus_ocr_finish_time(["1:27.1", ""]))
        # A clipped crop may read "14.2" while other independent crops retain
        # the printed minute in "1:14.2". Minute-bearing consensus must win.
        self.assertEqual(
            _consensus_ocr_finish_time([
                "14.2", "14.2", "14.2", "1:14.2", "1:14.2", "114.2"
            ]),
            "1:14.2",
        )
        # One minute-bearing read is not enough to resolve repeated
        # seconds-only fragments; keep the result missing rather than guess.
        self.assertIsNone(
            _consensus_ocr_finish_time([
                "14.2", "14.2", "14.2", "14.2", "1:14.2"
            ])
        )
        self.assertEqual(
            _consensus_ocr_finish_time(["1:27.1", "1:27.2", "1:27.1"]),
            "1:27.1",
        )
        self.assertIsNone(
            _consensus_ocr_finish_time(["1:27.1", "1:27.2", "1:27.1", "1:27.2"])
        )
        # OCR artifacts from one threshold/layout must not override a repeated
        # valid reading supported by the other passes.
        self.assertEqual(
            _consensus_ocr_finish_time([
                "1:12.4", "1:12.4", "4:12.4", "1:12.4", "1:12.4", "1:12.4"
            ]),
            "1:12.4",
        )
        self.assertEqual(
            _consensus_ocr_finish_time(["02.5", "1:12.5", "1:12.5", "1:12.5"]),
            "1:12.5",
        )
        self.assertIsNone(
            _consensus_ocr_finish_time(["1:61.1", "1:61.1", ""])
        )

    def test_strict_ocr_finish_time_rejects_ambiguous_or_invalid_values(self):
        self.assertIsNone(_strict_ocr_finish_time("1:41.8 1:42.0"))
        self.assertIsNone(_strict_ocr_finish_time("1:61.8"))
        # A leading OCR artifact can turn a real 1:46.7 into 11:46.7.
        # No JRA race finish time can plausibly take eleven minutes.
        self.assertIsNone(_strict_ocr_finish_time("11:46.7"))
        self.assertIsNone(_strict_ocr_finish_time("6:00.0"))
        self.assertIsNone(_strict_ocr_finish_time("O1:41.8"))
        self.assertIsNone(_strict_ocr_finish_time(""))

    def test_ocr_runner_row_bounds_keep_adjacent_rows_out_of_crop(self):
        top, bottom = _ocr_runner_row_bounds(100.0, 75.0, 125.0, 5 / 3, 500)
        self.assertEqual(top, 147)
        self.assertEqual(bottom, 185)
        self.assertLess(bottom, int(125.0 * (5 / 3)))

    def test_ocr_runner_row_bounds_respect_image_edges(self):
        self.assertEqual(_ocr_runner_row_bounds(0.5, 0.0, 20.0, 2.0, 100), (0, 1))

    def test_expanded_runner_row_retry_stays_inside_neighboring_row_centers(self):
        top, bottom = _ocr_runner_row_bounds(
            100.0, 75.0, 125.0, 5 / 3, 500, half_gap_ratio=0.49
        )
        self.assertEqual((top, bottom), (146, 187))
        self.assertLess(bottom, int(125.0 * (5 / 3)))

    def test_expanded_runner_row_retry_stays_inside_neighboring_row_centers(self):
        top, bottom = _ocr_runner_row_bounds(
            100.0, 75.0, 125.0, 5 / 3, 500, half_gap_ratio=0.49
        )
        self.assertEqual((top, bottom), (146, 187))
        self.assertLess(bottom, int(125.0 * (5 / 3)))

    def test_finish_time_crop_covers_time_without_adjacent_columns(self):
        left, right = _ocr_finish_time_bounds(1788)
        self.assertEqual((left, right), (1388, 1472))
        self.assertLess(left, int(1788 * 0.783))
        self.assertLess(right, int(1788 * 0.85))

    @unittest.skipIf(Image is None, "Pillow is optional in the lightweight test environment")
    def test_detects_only_the_two_stroke_jra_time_repeat_mark(self):
        mark = Image.new("RGB", (81, 40), "white")
        draw = ImageDraw.Draw(mark)
        draw.line((34, 14, 38, 20), fill="black", width=2)
        draw.line((40, 16, 44, 22), fill="black", width=2)
        self.assertTrue(_is_ocr_time_repeat_mark(mark))

        blank = Image.new("RGB", (81, 40), "white")
        self.assertFalse(_is_ocr_time_repeat_mark(blank))

        one_stroke = Image.new("RGB", (81, 40), "white")
        ImageDraw.Draw(one_stroke).line((34, 14, 38, 20), fill="black", width=2)
        self.assertFalse(_is_ocr_time_repeat_mark(one_stroke))

        numeric = Image.new("RGB", (81, 40), "white")
        ImageDraw.Draw(numeric).text((18, 10), "1:23.4", fill="black")
        self.assertFalse(_is_ocr_time_repeat_mark(numeric))
        
    @unittest.skipIf(Image is None, "Pillow is optional in the lightweight test environment")
    def test_detects_right_shifted_repeat_mark_in_jra_result_column(self):
        # On recent JRA scans the ditto mark sits near the right edge of the
        # isolated time cell and is slightly wider than the older centered sample.
        mark = Image.new("RGB", (121, 50), "white")
        draw = ImageDraw.Draw(mark)
        draw.line((86, 20, 91, 27), fill="black", width=2)
        draw.line((93, 23, 99, 29), fill="black", width=2)
        self.assertTrue(_is_ocr_time_repeat_mark(mark))

        blank = Image.new("RGB", (121, 50), "white")
        self.assertFalse(_is_ocr_time_repeat_mark(blank))

        numeric = Image.new("RGB", (121, 50), "white")
        ImageDraw.Draw(numeric).text((18, 12), "1:23.4", fill="black")
        self.assertFalse(_is_ocr_time_repeat_mark(numeric))

    @unittest.skipIf(Image is None, "Pillow is optional in the lightweight test environment")
    def test_detects_centered_mixed_width_repeat_mark_from_2026_jra_report_crop(self):
        # Measured geometry from the Kyoto 2026 official result PDF:
        # two diagonal strokes, 7x11 and 8x11 px, in a 107x57 px time cell.
        mark = Image.new("RGB", (107, 57), "white")
        draw = ImageDraw.Draw(mark)
        draw.line((44, 23, 49, 32), fill="black", width=2)
        draw.line((51, 26, 57, 35), fill="black", width=2)
        self.assertTrue(_is_ocr_time_repeat_mark(mark))

        blank = Image.new("RGB", (107, 57), "white")
        self.assertFalse(_is_ocr_time_repeat_mark(blank))

        numeric = Image.new("RGB", (107, 57), "white")
        ImageDraw.Draw(numeric).text((12, 18), "1:22.0", fill="black")
        self.assertFalse(_is_ocr_time_repeat_mark(numeric))

    @unittest.skipIf(Image is None, "Pillow is optional in the lightweight test environment")
    def test_detects_antialiased_repeat_mark_at_240_dpi(self):
        from PIL import ImageFilter

        mark = Image.new("L", (81, 40), 255)
        draw = ImageDraw.Draw(mark)
        draw.line((34, 14, 38, 20), fill=80, width=2)
        draw.line((40, 16, 44, 22), fill=80, width=2)
        mark = mark.filter(ImageFilter.GaussianBlur(radius=0.65))
        self.assertTrue(_is_ocr_time_repeat_mark(mark))


    def test_finish_time_crop_retry_moves_inside_left_cell_rule(self):
        standard, shifted = _ocr_finish_time_crop_bounds(1788)
        self.assertEqual(standard, (1388, 1472))
        self.assertEqual(shifted, (1392, 1472))
        self.assertGreater(shifted[0], standard[0])
        self.assertEqual(shifted[1], standard[1])
        self.assertGreater(shifted[1] - shifted[0], 12)

    def test_runner_name_and_demographics_cells_are_separate(self):
        self.assertEqual(_ocr_runner_name_bounds(1788), (151, 455))
        self.assertEqual(_ocr_runner_demographics_bounds(1788), (455, 598))

    def test_runner_name_retry_crops_narrow_only_the_right_edge(self):
        standard_left, standard_right = _ocr_runner_name_bounds(1788)
        first, second = _ocr_runner_name_retry_bounds(1788)
        self.assertEqual(first, (standard_left, 441))
        self.assertEqual(second, (standard_left, 429))
        self.assertLess(first[1], standard_right)
        self.assertLess(second[1], first[1])
        self.assertGreater(second[1] - second[0], 250)

    def test_horse_name_ocr_requires_unambiguous_japanese_consensus(self):
        self.assertEqual(
            _consensus_ocr_horse_name(["| リッケンバッカー", "リッケンバッカー", "|リッケンバッカー"]),
            "リッケンバッカー",
        )
        self.assertIsNone(
            _consensus_ocr_horse_name(["| オリンボスカズマ", "| オリンポスカズマ", "| オリンポスカズマ"]),
        )
        self.assertEqual(
            _consensus_ocr_horse_name(["ビップマリク|", "。 ビップマリク|", "。 ビップマリク|"]),
            "ビップマリク",
        )
        self.assertIsNone(_consensus_ocr_horse_name(["", "123", ""]))
        # A one-character OCR fragment must never pass as a complete horse name.
        self.assertIsNone(_consensus_ocr_horse_name(["ゲ", "| ゲ", "ゲ"]))
        self.assertIsNone(_strict_consensus_ocr_horse_name(["ゲ"] * 4))

    def test_sex_age_ocr_requires_two_matching_valid_reads_without_conflict(self):
        self.assertEqual(
            _consensus_ocr_sex_age(["騸8栗", "騸8累", "孔8栗"]),
            ("騸", 8),
        )
        self.assertIsNone(_consensus_ocr_sex_age(["牡6鹿", "牝6鹿", "牡6黒鹿"]))
        self.assertEqual(_consensus_ocr_sex_age(["騙3黒鹿", "騙3黒鹿", "騙3黒廃"]), ("騙", 3))
        self.assertIsNone(_consensus_ocr_sex_age(["牡1鹿", "牡1鹿", ""]))

    def test_runner_identity_crop_covers_full_name_and_sex_age_columns(self):
        left, right = _ocr_runner_identity_bounds(1788)
        self.assertEqual((left, right), (151, 598))
        self.assertGreaterEqual(left, int(1788 * 0.08))
        self.assertGreater(right, int(1788 * 0.30))
        self.assertLess(right, int(1788 * 0.36))

    def test_last_stable_identifier_slot_center_ignores_detached_footer_slot(self):
        from jra_pdf_parser import _last_stable_identifier_slot_center
        centers = [453.7, 477.7, 500.6, 523.7, 545.7, 568.8, 591.7,
                   614.6, 637.7, 659.6, 682.8, 705.7, 728.6, 751.7, 819.1]
        self.assertAlmostEqual(_last_stable_identifier_slot_center(centers), 751.7)

    def test_last_stable_identifier_slot_center_rejects_irregular_rows(self):
        from jra_pdf_parser import _last_stable_identifier_slot_center
        self.assertIsNone(_last_stable_identifier_slot_center([10, 20, 35, 60, 100]))

    def test_last_valid_ocr_runner_center_ignores_trailing_unreadable_slots(self):
        centers = [10.0, 20.0, 30.0]
        identifier_rows = [
            (10.0, (4, 7)),
            (20.0, (7, 14)),
            (30.0, (None, 4)),
        ]
        row_texts = [
            "サンプルホース|牡3鹿 57 1:20.0",
            "別の馬|牡3鹿 57 1:20.2",
            "判読できない余分な行",
        ]
        self.assertEqual(
            _last_valid_ocr_runner_center(centers, identifier_rows, row_texts),
            20.0,
        )

    @unittest.skipIf(Image is None, "Pillow is optional in the lightweight test environment")
    def test_horizontal_rule_removal_clears_full_width_band_not_diagonal(self):
        image = Image.new("RGB", (100, 40), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 5, 50, 34), fill="black")
        draw.line((0, 20, 99, 20), fill="black", width=1)

        cleaned = _remove_horizontal_identifier_rules(image)

        self.assertEqual(cleaned.getpixel((5, 20)), (255, 255, 255))
        self.assertEqual(cleaned.getpixel((45, 10)), (0, 0, 0))
        self.assertEqual(cleaned.getpixel((45, 30)), (0, 0, 0))

    def test_horse_number_crop_excludes_vertical_rules_and_blank_margins(self):
        self.assertEqual(_identifier_column_inner_bounds(100, column="horse"), (15, 92))
        self.assertEqual(_identifier_column_inner_bounds(100, column="frame"), (23, 82))

    def test_row_retry_keeps_full_isolated_horse_number_column(self):
        self.assertEqual(_identifier_column_retry_bounds(100, column="horse"), (0, 100))
        self.assertEqual(_identifier_column_retry_bounds(100, column="frame"), (23, 82))

    def test_reads_only_one_unambiguous_ocr_headcount_label(self):
        self.assertEqual(_ocr_declared_field_size("payout text (16頭) other text"), 16)
        self.assertEqual(_ocr_declared_field_size("（１８頭）"), 18)
        self.assertIsNone(_ocr_declared_field_size("(1694)"))
        self.assertIsNone(_ocr_declared_field_size("(16頭) (17頭)"))
        self.assertIsNone(_ocr_declared_field_size("(19頭)"))

    def test_headcount_scan_includes_footer_below_last_runner(self):
        self.assertEqual(HEADCOUNT_LABEL_SCAN_OFFSETS, (-120, -100, -80, -60, -40, -20, 0, 20, 40))

    def test_headcount_consensus_requires_two_matching_exact_labels(self):
        self.assertEqual(_consensus_declared_field_size(["(8頭)", "（8頭）"]), 8)
        self.assertEqual(_consensus_declared_field_size(["(7頭)", "noise", "(7頭)"]), 7)
        self.assertIsNone(_consensus_declared_field_size(["(8頭)", "(7頭)"]))
        self.assertIsNone(_consensus_declared_field_size(["(8頭)", "noise"]))
        self.assertIsNone(_consensus_declared_field_size(["(18頭)", "(19頭)"]))

    def test_headcount_window_consensus_requires_two_distinct_matching_windows(self):
        self.assertEqual(
            _consensus_declared_field_size_windows([["(16頭)", "noise"], ["noise", "（16頭）"]]),
            16,
        )
        self.assertIsNone(
            _consensus_declared_field_size_windows([["(16頭)", "noise"], ["noise", "(15頭)"]])
        )
        self.assertIsNone(
            _consensus_declared_field_size_windows([["(16頭)", "(15頭)"], ["(16頭)", "noise"]])
        )
        self.assertIsNone(
            _consensus_declared_field_size_windows([["(16頭)", "noise"]])
        )

    def test_official_pdf_url_overrides_ocr_year_and_conflicting_track(self):
        misleading_header = SAMPLE.replace("2026年5東京", "2076年5中山")
        rows = parse_race_text(
            misleading_header,
            source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5tokyo3.pdf",
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["date"] for row in rows}, {"2026-11-08"})
        self.assertEqual({row["track"] for row in rows}, {"東京"})

    def test_year_is_not_inferred_from_noncanonical_source_url(self):
        misleading_header = SAMPLE.replace("2026年5東京", "2076年5東京")
        rows = parse_race_text(
            misleading_header,
            source_url="https://example.com/datafile/seiseki/report/2026/2026-5tokyo3.pdf",
        )
        self.assertEqual({row["date"] for row in rows}, {"2076-11-08"})

    def test_propagates_only_one_verified_pdf_wide_date_and_track(self):
        rows = [
            {"date": "2026-01-10", "track": "京都"},
            {"date": None, "track": ""},
            {"date": "2026-01-10", "track": "京都"},
        ]
        self.assertIs(_propagate_pdf_identity(rows), rows)
        self.assertEqual(
            [(row["date"], row["track"]) for row in rows],
            [("2026-01-10", "京都")] * 3,
        )

    def test_derives_track_only_from_canonical_jra_official_pdf_url(self):
        self.assertEqual(
            _track_from_official_pdf_url(
                "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4hanshin5.pdf"
            ),
            "阪神",
        )
        self.assertEqual(
            _track_from_official_pdf_url(
                "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5tokyo3.pdf"
            ),
            "東京",
        )
        self.assertIsNone(
            _track_from_official_pdf_url(
                "https://example.com/datafile/seiseki/report/2026/2026-4hanshin5.pdf"
            )
        )
        self.assertIsNone(
            _track_from_official_pdf_url(
                "https://www.jra.go.jp/other/2026-4hanshin5.pdf"
            )
        )

    def test_propagates_track_from_official_url_but_not_date(self):
        rows = [{"date": None, "track": None}, {"date": None, "track": ""}]
        _propagate_pdf_identity(
            rows,
            source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-4hanshin5.pdf",
        )
        self.assertEqual([row["track"] for row in rows], ["阪神", "阪神"])
        self.assertEqual([row["date"] for row in rows], [None, None])

    def test_does_not_propagate_conflicting_or_unobserved_pdf_identity(self):
        rows = [
            {"date": "2026-01-10", "track": "京都"},
            {"date": "2026-01-11", "track": "京都"},
            {"date": None, "track": None},
        ]
        _propagate_pdf_identity(rows)
        self.assertIsNone(rows[2]["date"])
        self.assertEqual(rows[2]["track"], "京都")
        unknown = [{"date": None, "track": None}]
        _propagate_pdf_identity(unknown)
        self.assertIsNone(unknown[0]["date"])
        self.assertIsNone(unknown[0]["track"])

    def test_row_local_ocr_replaces_panel_text_only_when_all_runner_results_are_valid(self):
        valid_lines = [
            "2|2 サノノファイター 牡2鹿 56 田辺 裕信 484±0 1:39.0",
            "6|7 ブルーサンタ 牡2青鹿 56 戸崎 圭太 452+2 1:39.2",
        ]
        self.assertTrue(_ocr_runner_lines_are_complete(valid_lines, 2))
        self.assertFalse(_ocr_runner_lines_are_complete(valid_lines[:1], 2))
        self.assertFalse(
            _ocr_runner_lines_are_complete(
                [valid_lines[0], "6|7 ?????? OCR noise without a result"], 2
            )
        )
        self.assertFalse(_ocr_runner_lines_are_complete([], 0))

    def test_ocr_heading_removal_preserves_metadata_on_same_line(self):
        line = "9月6日雨 (ダート)重 (2026年中山) 第1競走 3歳未勝利 1,200m"
        self.assertEqual(
            _strip_race_heading(line),
            "9月6日雨 (ダート)重 (2026年中山)  3歳未勝利 1,200m",
        )

    def test_ocr_heading_only_line_becomes_empty(self):
        self.assertEqual(_strip_race_heading("第1競走"), "")

    def test_rejects_race_number_outside_official_range(self):
        text = SAMPLE.replace("第1競走", "第13競走")
        self.assertEqual(parse_race_text(text), [])

    def test_invalid_finish_time_is_not_used_for_placing(self):
        text = SAMPLE.replace("1：39．0", "1：99．0")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["finish_time"])
        self.assertIsNone(rows[0]["finish_time_seconds"])
        self.assertEqual(rows[0]["finish"], None)
        self.assertEqual(rows[0]["runner_validation_warnings"], ["invalid_finish_time_seconds"])
        self.assertEqual(rows[1]["finish"], 1)

    def test_parses_ocr_finish_time_with_space_after_decimal(self):
        text = SAMPLE.replace("1：39．0", "1:39. 0")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["finish_time"], "1:39.0")
        self.assertAlmostEqual(rows[0]["finish_time_seconds"], 99.0)

    def test_rejects_implausibly_long_ocr_finish_time(self):
        text = SAMPLE.replace("1：39．0", "23：39．0")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["finish_time"])
        self.assertIsNone(rows[0]["finish_time_seconds"])
        self.assertIsNone(rows[0]["finish"])
        self.assertEqual(
            rows[0]["runner_validation_warnings"],
            ["invalid_finish_time_minutes"],
        )
        self.assertEqual(rows[1]["finish"], 1)

    def test_accepts_ocr_pipe_delimited_jra_runner_row(self):
        ocr_row = "6|7| ウォータージェード|牡2和|56 | 松若風馬 1:08.5"
        text = SAMPLE.replace(
            "2 2 サノノファイター 牡2鹿 56 田辺 裕信 佐野 信幸氏 栗田 徹 484±0 1：39．0",
            ocr_row,
        )
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["frame"], 6)
        self.assertEqual(rows[0]["horse_number"], 7)
        self.assertEqual(rows[0]["horse_name"], "ウォータージェード")
        self.assertEqual(rows[0]["sex"], "牡")
        self.assertEqual(rows[0]["age"], 2)

    def test_accepts_ocr_pipe_separator_between_frame_and_horse_number(self):
        rows = parse_race_text(
            SAMPLE.replace("2 2 サノノファイター", "2|2 サノノファイター")
        )
        self.assertEqual(rows[0]["frame"], 2)
        self.assertEqual(rows[0]["horse_number"], 2)

    def test_accepts_ocr_backslash_separator_between_frame_and_horse_number(self):
        rows = parse_race_text(
            SAMPLE.replace("2 2 サノノファイター", r"8\12 サノノファイター")
        )
        self.assertEqual(rows[0]["frame"], 8)
        self.assertEqual(rows[0]["horse_number"], 12)

    def test_accepts_ocr_slash_separator_between_frame_and_horse_number(self):
        rows = parse_race_text(
            SAMPLE.replace("2 2 サノノファイター", "6/8 サノノファイター")
        )
        self.assertEqual(rows[0]["frame"], 6)
        self.assertEqual(rows[0]["horse_number"], 8)

    def test_accepts_compact_frame_and_horse_number(self):
        compact_sample = SAMPLE.replace("2 2 サノノファイター", "22 サノノファイター")
        rows = parse_race_text(compact_sample)
        self.assertEqual(rows[0]["frame"], 2)
        self.assertEqual(rows[0]["horse_number"], 2)

    def test_extracts_runner_and_race_level_fields(self):
        rows = parse_race_text(SAMPLE, source_url="https://example.test/race.pdf")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["horse_name"], "サノノファイター")
        self.assertEqual(rows[0]["finish"], 1)
        self.assertEqual(rows[0]["field_size"], 2)
        self.assertEqual(rows[0]["finish_time"], "1:39.0")
        self.assertAlmostEqual(rows[0]["finish_time_seconds"], 99.0)
        self.assertEqual(rows[1]["finish_time"], "1:39.2")
        self.assertEqual(rows[1]["horse_number"], 7)
        self.assertEqual(rows[0]["track"], "東京")
        self.assertEqual(rows[0]["surface"], "ダート")
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["race_last3f"], 39.4)
        self.assertIsNone(rows[0]["individual_last3f"])
        self.assertEqual(rows[0]["race_lap_times"], [12.4, 10.8, 11.5, 12.3])



    def test_parses_ocr_spaced_laps_distance_and_bare_going_label(self):
        text = SAMPLE.replace("晴良", "良").replace("1，600ｍ", "1, 600%%")
        text = text.replace(
            "ハロンタイム 12．4―10．8―11．5―12．3",
            "ハロンタイム 12. 4一10. 8一11. 5一12. 3",
        ).replace(
            "上り 4F 52．0―3F 39．4",
            "上り 4F 52. 0一3F 39. 4",
        )
        rows = parse_race_text(text, source_url="https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5tokyo1.pdf")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["going"], "良")
        self.assertEqual(rows[0]["race_lap_times"], [12.4, 10.8, 11.5, 12.3])
        self.assertEqual(rows[0]["race_last4f"], 52.0)
        self.assertEqual(rows[0]["race_last3f"], 39.4)

    def test_rejects_incomplete_single_value_lap_time_sequence(self):
        incomplete_sample = SAMPLE.replace(
            "ハロンタイム 12．4―10．8―11．5―12．3",
            "ハロンタイム 12．8",
        )
        rows = parse_race_text(incomplete_sample)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["race_lap_times"])

    def test_extracts_track_going_condition_from_race_header(self):
        for header, expected in (
            ("晴良", "良"),
            ("曇稍重", "稍重"),
            ("雨重", "重"),
            ("小雨不良", "不良"),
        ):
            with self.subTest(header=header):
                rows = parse_race_text(SAMPLE.replace("晴良", header))
                self.assertEqual(rows[0]["going"], expected)


    def test_parses_ocr_distance_when_meter_suffix_is_read_as_four(self):
        text = SAMPLE.replace("1，600ｍ", "1, 6004")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_ocr_meter_fallback_runs_when_an_earlier_distance_match_is_invalid(self):
        text = SAMPLE.replace("1，600ｍ", "999m 1, 6004")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_parses_ocr_dotted_distance_with_meter_suffix_read_as_na(self):
        text = SAMPLE.replace("1，600ｍ", "1.600な")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_parses_ocr_dotted_distance_with_meter_suffix_read_as_four(self):
        text = SAMPLE.replace("1，600ｍ", "1.6004")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_parses_ocr_distance_with_cent_sign_before_percent_unit(self):
        text = SAMPLE.replace("1，600ｍ", "1, 600¢%")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_parses_ocr_distance_when_meter_unit_is_misread_as_kanji(self):
        text = SAMPLE.replace("1，600ｍ", "1, 600計")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_parses_ocr_distance_when_meter_unit_is_misread_as_percent_x(self):
        text = SAMPLE.replace("1，600ｍ", "1, 400%x")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1400)

    def test_accepts_distance_without_thousands_separator(self):
        text = SAMPLE.replace("1，600ｍ", "1600ｍ")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["distance"], 1600)


    def test_invalid_calendar_date_is_not_stored(self):
        text = SAMPLE.replace("11月 8日", "2月 30日")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["date"])

    def test_ocr_header_metadata_on_adjacent_lines_is_parsed(self):
        text = SAMPLE.replace(
            "11月 8日 晴良 （2026年5東京） 第1競走 2歳未勝利 1，600ｍ",
            "第1競走 2歳未勝利\n11月 8日 晴良 （2026年5東京）\n1，600ｍ",
        )
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["date"], "2026-11-08")
        self.assertEqual(rows[0]["track"], "東京")
        self.assertEqual(rows[0]["distance"], 1600)

    def test_ocr_metadata_beyond_first_eight_lines_is_parsed(self):
        text = SAMPLE.replace(
            "11月 8日 晴良 （2026年5東京） 第1競走 2歳未勝利 1，600ｍ",
            "第1競走 2歳未勝利\n見出し補足1\n見出し補足2\n見出し補足3\n"
            "見出し補足4\n見出し補足5\n見出し補足6\n"
            "11月 8日 晴良 （2026年5東京） 1，600ｍ",
        )
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["date"], "2026-11-08")
        self.assertEqual(rows[0]["track"], "東京")
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["going"], "良")

    def test_surface_metadata_beyond_first_eight_lines_is_parsed(self):
        text = SAMPLE.replace(
            "11月 8日 晴良 （2026年5東京） 第1競走 2歳未勝利 1，600ｍ",
            "第1競走 2歳未勝利\n見出し補足1\n見出し補足2\n見出し補足3\n"
            "見出し補足4\n見出し補足5\n見出し補足6\n"
            "11月 8日 晴良 （2026年5東京） 1，600ｍ",
        ).replace("（ダート・左）", "（芝・左）")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["surface"], "芝")

    def test_leap_day_is_validated_with_race_year(self):
        text = SAMPLE.replace("11月 8日", "2月 29日").replace("2026年", "2024年")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["date"], "2024-02-29")

    def test_implausible_distance_is_left_missing(self):
        text = SAMPLE.replace("1，600ｍ", "99，999ｍ")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["distance"])


    def test_rejects_invalid_frame_and_horse_number(self):
        invalid_frame = SAMPLE.replace("2 2 サノノファイター", "9 2 サノノファイター")
        rows = parse_race_text(invalid_frame)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["horse_number"], 7)

        invalid_number = SAMPLE.replace("2 2 サノノファイター", "2 19 サノノファイター")
        rows = parse_race_text(invalid_number)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["horse_number"], 7)

    def test_rejects_impossible_horse_age(self):
        text = SAMPLE.replace("牡2鹿", "牡1鹿")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["horse_name"], "ブルーサンタ")

    def test_accepts_upper_boundary_values(self):
        text = SAMPLE.replace("2 2 サノノファイター 牡2鹿", "8 18 サノノファイター 牡20鹿")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["frame"], 8)
        self.assertEqual(rows[0]["horse_number"], 18)
        self.assertEqual(rows[0]["age"], 20)


    def test_duplicate_horse_numbers_are_flagged(self):
        text = SAMPLE.replace(
            "6 7 ブルーサンタ",
            "6 2 ブルーサンタ",
        )
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["race_validation_warnings"], ["duplicate_horse_number:2"])
        self.assertEqual(rows[1]["race_validation_warnings"], ["duplicate_horse_number:2"])

    def test_declared_field_size_mismatch_is_flagged(self):
        text = SAMPLE.replace("（2頭）", "（3頭）")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["declared_field_size"], 3)
        self.assertEqual(rows[0]["field_size"], 2)
        self.assertIn(
            "declared_field_size_mismatch:declared=3,parsed=2",
            rows[0]["race_validation_warnings"],
        )

    def test_matching_declared_field_size_has_no_warnings(self):
        rows = parse_race_text(SAMPLE)
        self.assertEqual(rows[0]["declared_field_size"], 2)
        self.assertEqual(rows[0]["race_validation_warnings"], [])

    def test_ignores_non_runner_lines(self):
        text = SAMPLE.replace("（2頭）", "（2頭）\n発走 9時55分")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)


    def test_non_finisher_does_not_shift_later_finish_positions(self):
        text = SAMPLE.replace(
            "6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 452＋2 1：39．2",
            "6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 452＋2 中止\n"
            "3 3 テストホース 牡3鹿56 横山 武史 テスト 470＋0 1：40．0",
        )
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["finish"], 1)
        self.assertIsNone(rows[1]["finish"])
        self.assertEqual(rows[2]["finish"], 2)
        self.assertIsNone(rows[1]["finish_time_seconds"])


    def test_does_not_mistake_race_year_for_distance(self):
        text = SAMPLE.replace("1，600ｍ", "距離不明")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["distance"])

    def test_accepts_ascii_meter_suffix(self):
        text = SAMPLE.replace("1，600ｍ", "1600m")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["distance"], 1600)


    def test_disqualified_runner_keeps_status_and_has_no_finish_place(self):
        text = SAMPLE.replace(
            "2 2 サノノファイター 牡2鹿 56 田辺 裕信 佐野 信幸氏 栗田 徹 484±0 1：39．0",
            "2 2 サノノファイター 牡2鹿 56 田辺 裕信 佐野 信幸氏 栗田 徹 484±0 1：39．0 失格",
        )
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["result_status"], "失格")
        self.assertIsNone(rows[0]["finish"])
        self.assertEqual(rows[1]["finish"], 1)


    def test_status_word_in_owner_name_is_not_misclassified(self):
        text = SAMPLE.replace(
            "佐野 信幸氏 栗田 徹",
            "中止商事 栗田 徹",
        )
        rows = parse_race_text(text)
        self.assertIsNone(rows[0]["result_status"])
        self.assertEqual(rows[0]["finish"], 1)


    def test_status_word_after_time_must_be_terminal(self):
        text = SAMPLE.replace("1：39．0", "1：39．0 備考：中止予定")
        rows = parse_race_text(text)
        self.assertIsNone(rows[0]["result_status"])
        self.assertEqual(rows[0]["finish"], 1)

    def test_status_after_finish_time_is_detected(self):
        text = SAMPLE.replace("1：39．0", "1：39．0 失格")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["result_status"], "失格")
        self.assertIsNone(rows[0]["finish"])

    def test_non_finisher_status_is_recorded(self):
        text = SAMPLE.replace("1：39．2", "中止")
        rows = parse_race_text(text)
        self.assertEqual(rows[1]["result_status"], "中止")
        self.assertIsNone(rows[1]["finish"])

    def test_parses_official_distance_control_glyph(self):
        text = SAMPLE.replace("1，600ｍ", "1，600\x02")
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["distance"], 1600)

    def test_time_repeat_marker_reuses_time_but_not_previous_place(self):
        text = SAMPLE.replace(
            "6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 452＋2 1：39．2",
            "6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 452＋2 〃 アタマ",
        ).replace(
            "（2頭）",
            "6 6 タイセイアドーレ 牡2青鹿56 A．プーシャン 田中 成奉氏 伊藤 圭三 498＋0 1：39．8\n（3頭）",
        )
        rows = parse_race_text(text)
        self.assertEqual(rows[0]["finish"], 1)
        self.assertEqual(rows[1]["finish"], 2)
        self.assertEqual(rows[1]["finish_time_seconds"], rows[0]["finish_time_seconds"])
        self.assertEqual(rows[1]["finish"], 2)
        self.assertEqual(rows[2]["finish"], 3)

    def test_parses_actual_jra_pdf_layout_with_repeated_time_not_dead_heat(self):
        text = """11月 8日 晴良 （2026年5東京） 第2日 第1競走 2歳未勝利  1，600
発走 9時55分 （ダート・左）
2 2 サノノファイター 牡2鹿 56 田辺 裕信 佐野 信幸氏 栗田 徹 むかわ 上水牧場 484±01：39．0 1．8
6 7 ブルーサンタ 牡2青鹿56 戸崎 圭太 SNSグループ 斎藤 誠 浦河 宮内牧場 452＋21：39．2 5．6
4 4 ルボワ 牡2鹿 56 西村 淳也 亀岡 和彦氏 杉山 佳明 安平 ノーザンファーム 520±0 〃 アタマ 5．5
811 ココビスケット 牝2鹿 55 小林 脩斗 吉田 千津氏 小島 茂之 千歳 社台ファーム 436＋21：39．3 88．0
（11頭）
"""
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 4)
        self.assertEqual([row["finish"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["track"], "東京")
        self.assertEqual(rows[0]["surface"], "ダート")
        self.assertEqual(rows[2]["finish_time_seconds"], rows[1]["finish_time_seconds"])

    def test_ocr_fallback_infers_full_field_from_unique_jra_frame_layout(self):
        frame_by_number = {
            **{number: number for number in range(1, 7)},
            7: 7, 8: 7, 9: 8, 10: 8,
        }
        rows = [
            {
                "source_url": "official.pdf",
                "date": "2026-11-14",
                "track": "東京",
                "race_number": 1,
                "horse_number": number,
                "frame": frame_by_number[number],
                "declared_field_size": None,
            }
            for number in range(1, 11)
        ]
        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 10)
        self.assertTrue(all(row["declared_field_size"] == 10 for row in accepted))

    def test_ocr_fallback_rejects_missing_finish_time_without_explicit_status(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 2, 2
        rows[0]["finish_time"] = None
        rows[0]["finish_time_seconds"] = None
        self.assertEqual(_complete_ocr_records(rows), [])

        # An explicit JRA terminal status is a valid alternative to a time.
        rows[0]["result_status"] = "競走中止"
        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 2)

    def test_ocr_fallback_rejects_entire_race_with_legacy_impossible_finish_time(self):
        rows = parse_race_text(SAMPLE.replace("1：39．0", "23：39．0"))
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 2, 2
        self.assertEqual(rows[0]["finish_time_seconds"], None)
        self.assertIn("invalid_finish_time_minutes", rows[0]["runner_validation_warnings"])
        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_does_not_assume_three_rows_mean_three_starters(self):
        rows = [
            {
                "source_url": "official.pdf",
                "date": "2026-11-14",
                "track": "札幌",
                "race_number": 1,
                "horse_number": number,
                "frame": number,
                "declared_field_size": None,
                "finish_time_seconds": 90.0 + number,
                "result_status": None,
            }
            for number in (1, 2, 3)
        ]
        # A 3-runner fragment is ambiguous with larger fields: without an
        # independently verified '(3頭)' footer, it must not be accepted.
        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_rejects_ambiguous_or_incomplete_inferred_field(self):
        frame_by_number = {
            **{number: number for number in range(1, 7)},
            7: 7, 8: 7, 9: 8, 10: 8,
        }
        rows = [
            {
                "source_url": "official.pdf",
                "date": "2026-11-14",
                "race_number": 1,
                "horse_number": number,
                "frame": frame_by_number[number],
                "declared_field_size": None,
            }
            for number in range(1, 10)
        ]
        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_keeps_only_races_with_full_declared_field(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 2, 2
        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 2)
        self.assertEqual(_complete_ocr_records(rows[:1]), [])
        self.assertTrue(all(
            row["extraction_status"] == "ocr_fallback_basic_fields"
            for row in accepted
        ))

    def test_ocr_fallback_rejects_duplicate_number_even_when_row_count_matches(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 1, 1
        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_accepts_verified_field_with_scratch_gap_without_rebuilding_frames(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 3, 2
        for row in rows:
            row["headcount_verified"] = True
            row["declared_field_size"] = 2

        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 2)
        self.assertEqual(
            [(row["horse_number"], row["frame"]) for row in accepted],
            [(1, 1), (3, 2)],
        )

    def test_ocr_fallback_rejects_verified_field_with_duplicate_scratch_gap_number(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 1, 2
        for row in rows:
            row["headcount_verified"] = True
            row["declared_field_size"] = 2

        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_does_not_accept_scratch_gap_without_verified_headcount(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 1
        rows[1]["horse_number"], rows[1]["frame"] = 3, 2
        for row in rows:
            row["declared_field_size"] = 2
            row.pop("headcount_verified", None)

        self.assertEqual(_complete_ocr_records(rows), [])

    def test_ocr_fallback_repairs_leading_one_only_when_full_frame_layout_proves_it(self):
        frame_by_number = {
            1: 1, 2: 2, 3: 3, 4: 4,
            5: 5, 6: 5, 7: 6, 8: 6,
            9: 7, 10: 7, 11: 8, 12: 8,
        }
        rows = [
            {
                "source_url": "official.pdf",
                "date": "2026-11-14",
                "track": "東京",
                "race_number": 1,
                "horse_number": number,
                "frame": frame_by_number[number],
                "declared_field_size": None,
            }
            for number in range(1, 13)
        ]
        # Typical OCR errors: 2 -> 12 and 5 -> 15.
        rows[1]["horse_number"] = 12
        rows[4]["horse_number"] = 15
        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 12)
        self.assertEqual(sorted(row["horse_number"] for row in accepted), list(range(1, 13)))
        self.assertTrue(all(row["declared_field_size"] == 12 for row in accepted))

    def test_ocr_fallback_repairs_frame_only_from_complete_official_horse_sequence(self):
        rows = parse_race_text(SAMPLE)
        rows[0]["horse_number"], rows[0]["frame"] = 1, 2
        rows[1]["horse_number"], rows[1]["frame"] = 2, 2
        accepted = _complete_ocr_records(rows)
        self.assertEqual(len(accepted), 2)
        self.assertEqual(
            {row["horse_number"]: row["frame"] for row in accepted},
            {1: 1, 2: 2},
        )



    def test_accepts_ocr_brace_separator_between_frame_and_horse_number(self):
        rows = parse_race_text(
            SAMPLE.replace("2 2 サノノファイター", "2 {2 サノノファイター")
        )
        self.assertEqual(rows[0]["frame"], 2)
        self.assertEqual(rows[0]["horse_number"], 2)

    def test_joins_ocr_split_two_digit_horse_number(self):
        rows = parse_race_text(
            SAMPLE.replace("2 2 サノノファイター", "2 1 2 サノノファイター")
        )
        self.assertEqual(rows[0]["frame"], 2)
        self.assertEqual(rows[0]["horse_number"], 12)

    def test_synthetic_race_header_restores_number_when_ocr_header_is_missing(self):
        text = "第3競走\n" + SAMPLE.replace("第1競走", "")
        rows = parse_race_text(text)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["race_number"] == 3 for row in rows))


    def test_deduplicates_identical_identifier_detection_on_same_row(self):
        self.assertEqual(
            _deduplicate_identifier_slots([(736.7, 5), (736.9, 5), (760.0, 6)]),
            [(736.8, 5), (760.0, 6)],
        )

    def test_trims_only_isolated_trailing_footer_identifier_slots(self):
        rows = [
            (455.0, 7), (482.0, 5), (508.0, 3), (533.0, 4),
            (559.0, 1), (584.0, 6), (610.0, 8), (635.0, 10),
            (660.0, 11), (686.0, 9), (711.0, 2), (737.0, 12),
            (812.0, None),
        ]
        trimmed = _trim_trailing_identifier_outliers(rows)
        self.assertEqual(trimmed, rows[:12])

    def test_does_not_trim_regularly_spaced_identifier_rows(self):
        rows = [(100.0 + index * 25.0, index + 1) for index in range(12)]
        self.assertEqual(_trim_trailing_identifier_outliers(rows), rows)

    def test_keeps_conflicting_identifier_detections_on_same_row(self):
        self.assertEqual(
            _deduplicate_identifier_slots([(100.0, 5), (101.0, 6)]),
            [(100.0, 5), (101.0, 6)],
        )

    def test_ocr_identifier_reader_handles_separators_and_compact_numbers(self):
        pairs = _ocr_identifier_pairs("4\\6\n6 }10\n3} 3\n711\n8 |14")
        self.assertEqual(pairs, [(4, 6), (6, 10), (3, 3), (7, 11), (8, 14)])

    def test_ocr_identifier_reader_marks_unreadable_rows_instead_of_guessing(self):
        pairs = _ocr_identifier_pairs("a}7\n4|19")
        self.assertEqual(pairs, [None, None])



    def test_pairs_separately_ocrd_frame_and_horse_columns(self):
        paired = _pair_identifier_columns(
            [(100.0, 1), (140.0, 5), (180.0, 3)],
            [(101.0, 1), (141.0, 5), (181.0, 3)],
        )
        self.assertEqual(paired, [
            (100.5, (1, 1)), (140.5, (5, 5)), (180.5, (3, 3))
        ])

    def test_pairs_complete_positional_identifier_slots_when_tsv_groups_rows(self):
        frames = [(100.0 + index * 40, value) for index, value in enumerate([2, 8, 8, 4])]
        horses = [(101.0 + index * 40, value) for index, value in enumerate([3, 15, 16, 8])]
        self.assertEqual(
            _pair_identifier_column_slots(frames, horses),
            [(100.5, (2, 3)), (140.5, (8, 15)), (180.5, (8, 16)), (220.5, (4, 8))],
        )

    def test_positional_identifier_slot_pairing_rejects_missing_or_misaligned_rows(self):
        frames = [(100.0, 2), (140.0, 8), (180.0, 4)]
        self.assertEqual(
            _pair_identifier_column_slots(frames, [(101.0, 3), (181.0, 8)]),
            [],
        )
        self.assertEqual(
            _pair_identifier_column_slots(frames, [(101.0, 3), (170.0, 15), (181.0, 8)]),
            [],
        )
        self.assertEqual(
            _pair_identifier_column_slots(frames, [(101.0, 3), (141.0, None), (181.0, 8)]),
            [],
        )

    def test_infers_missing_horse_numbers_from_complete_aligned_frame_column(self):
        entries = [
            (4, 8), (3, 5), (4, 7), (6, 11), (6, 12), (1, 1),
            (8, 16), (7, 13), (5, 9), (7, 14), (1, 2), (5, 10),
            (2, 4), (2, 3), (3, 6), (8, 15),
        ]
        frame_rows = [(100.0 + index * 40, frame) for index, (frame, _) in enumerate(entries)]
        horse_rows = [
            (100.0 + index * 40, horse)
            for index, (_, horse) in enumerate(entries)
            if horse not in {5, 12}
        ]

        inferred = _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows)

        self.assertEqual([pair for _, pair in inferred], entries)

    def test_repairs_one_misread_horse_number_only_when_complete_frame_proves_it(self):
        entries = [
            (3, 6), (2, 3), (8, 16), (6, 11), (7, 13), (5, 9),
            (1, 2), (7, 14), (1, 1), (2, 4), (4, 7), (8, 15),
            (6, 12), (4, 8), (3, 5), (5, 10),
        ]
        frame_rows = [(100.0 + index * 40, frame) for index, (frame, _) in enumerate(entries)]
        horse_rows = [
            (100.0 + index * 40, 3 if index == 14 else horse)
            for index, (_, horse) in enumerate(entries)
        ]
        inferred = _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows)
        self.assertEqual([pair for _, pair in inferred], entries)

    def test_repairs_one_missing_horse_and_its_frame_only_when_all_other_pairs_prove_it(self):
        entries = [
            (8, 9), (6, 6), (7, 8), (1, 1), (5, 5),
            (2, 2), (7, 7), (8, 10), (3, 3), (4, 4),
        ]
        frame_rows = [(100.0 + index * 30, frame) for index, (frame, _) in enumerate(entries)]
        # The fifth row's frame is misread as 3 and its horse number is unreadable.
        frame_rows[4] = (frame_rows[4][0], 3)
        horse_rows = [
            (100.0 + index * 30, None if index == 4 else horse)
            for index, (_, horse) in enumerate(entries)
        ]
        inferred = _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows)
        self.assertEqual([pair for _, pair in inferred], entries)

    def test_does_not_repair_missing_horse_when_another_row_is_also_unresolved(self):
        entries = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6)]
        frame_rows = [(100.0 + index * 30, frame) for index, (frame, _) in enumerate(entries)]
        frame_rows[4] = (frame_rows[4][0], 3)
        horse_rows = [
            (100.0 + index * 30, None if index in {3, 4} else horse)
            for index, (_, horse) in enumerate(entries)
        ]
        self.assertEqual(_infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows), [])

    def test_does_not_repair_multiple_misread_horse_numbers(self):
        entries = [
            (3, 6), (2, 3), (8, 16), (6, 11), (7, 13), (5, 9),
            (1, 2), (7, 14), (1, 1), (2, 4), (4, 7), (8, 15),
            (6, 12), (4, 8), (3, 5), (5, 10),
        ]
        frame_rows = [(100.0 + index * 40, frame) for index, (frame, _) in enumerate(entries)]
        horse_rows = [
            (100.0 + index * 40, (3 if index == 14 else 8 if index == 5 else horse))
            for index, (_, horse) in enumerate(entries)
        ]
        self.assertEqual(
            _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows), []
        )

    def test_ignores_only_unmatched_trailing_footer_identifier_outside_runner_span(self):
        frame_rows = [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)]
        horse_rows = [
            (100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4),
            (270.0, None),  # isolated footer/payout OCR slot below the last runner
        ]
        inferred = _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows)
        self.assertEqual([pair for _, pair in inferred], [(1, 1), (2, 2), (3, 3), (4, 4)])

    def test_rejects_unmatched_identifier_inside_runner_span(self):
        frame_rows = [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)]
        horse_rows = [
            (100.0, 1), (140.0, 2), (160.0, 9), (180.0, 3), (220.0, 4),
        ]
        self.assertEqual(_infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows), [])

    def test_infers_missing_horses_when_ocr_rows_are_present_but_unreadable(self):
        entries = [
            (4, 8), (3, 5), (4, 7), (6, 11), (6, 12), (1, 1),
            (8, 16), (7, 13), (5, 9), (7, 14), (1, 2), (5, 10),
            (2, 4), (2, 3), (3, 6), (8, 15),
        ]
        frame_rows = [(100.0 + index * 40, frame) for index, (frame, _) in enumerate(entries)]
        horse_slots = [
            (100.0 + index * 40, None if horse in {5, 12} else horse)
            for index, (_, horse) in enumerate(entries)
        ]
        inferred = _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_slots)
        self.assertEqual([pair for _, pair in inferred], entries)

    def test_does_not_infer_two_missing_horses_in_the_same_frame(self):
        entries = [
            (4, 8), (3, 5), (3, 6), (6, 11), (6, 12), (1, 1),
            (8, 16), (7, 13), (5, 9), (7, 14), (1, 2), (5, 10),
            (2, 4), (2, 3), (4, 7), (8, 15),
        ]
        frame_rows = [(100.0 + index * 40, frame) for index, (frame, _) in enumerate(entries)]
        horse_rows = [
            (100.0 + index * 40, horse)
            for index, (_, horse) in enumerate(entries)
            if horse not in {5, 6}
        ]

        self.assertEqual(
            _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows), []
        )

    def test_does_not_infer_when_a_recognized_horse_has_the_wrong_frame(self):
        frame_rows = [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)]
        horse_rows = [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)]
        frame_rows[2] = (180.0, 4)

        self.assertEqual(
            _infer_identifier_pairs_from_complete_frame_column(frame_rows, horse_rows), []
        )

    def test_infers_frame_column_from_complete_horse_number_sequence(self):
        rows = _infer_identifier_pairs_from_complete_horse_column(
            [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4),
             (260.0, 5), (300.0, 6), (340.0, 7), (380.0, 8)]
        )
        self.assertEqual(
            rows,
            [(100.0, (1, 1)), (140.0, (2, 2)), (180.0, (3, 3)),
             (220.0, (4, 4)), (260.0, (5, 5)), (300.0, (6, 6)),
             (340.0, (7, 7)), (380.0, (8, 8))],
        )

    def test_infers_official_frame_assignments_for_complete_twelve_horse_field(self):
        rows = _infer_identifier_pairs_from_complete_horse_column(
            [(float(number * 10), number) for number in range(1, 13)]
        )
        self.assertEqual([pair for _, pair in rows], [
            (1, 1), (2, 2), (3, 3), (4, 4), (5, 5),
            (5, 6), (6, 7), (6, 8), (7, 9), (7, 10), (8, 11), (8, 12),
        ])

    def test_does_not_infer_frames_from_incomplete_or_duplicate_horse_numbers(self):
        self.assertEqual(
            _infer_identifier_pairs_from_complete_horse_column(
                [(100.0, 1), (140.0, 2), (180.0, 4)]
            ),
            [],
        )
        self.assertEqual(
            _infer_identifier_pairs_from_complete_horse_column(
                [(100.0, 1), (140.0, 2), (180.0, 2)]
            ),
            [],
        )

    def test_rejects_misaligned_separate_identifier_columns(self):
        self.assertEqual(_pair_identifier_columns(
            [(100.0, 1), (140.0, 5)],
            [(100.0, 1), (170.0, 5)],
        ), [])

    def test_pairs_columns_when_one_ocr_column_misses_a_row(self):
        paired = _pair_identifier_columns(
            [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)],
            [(100.5, 1), (180.5, 3), (220.5, 4)],
        )
        self.assertEqual(paired, [
            (100.25, (1, 1)), (180.25, (3, 3)), (220.25, (4, 4))
        ])

    def test_rejects_sparse_column_alignment_with_too_few_matches(self):
        self.assertEqual(_pair_identifier_columns(
            [(100.0, 1), (140.0, 2), (180.0, 3), (220.0, 4)],
            [(100.0, 1), (220.0, 4)],
        ), [])

    def test_single_frame_number_retry_accepts_only_one_frame_digit(self):
        self.assertEqual(_ocr_single_frame_number("7"), 7)
        self.assertIsNone(_ocr_single_frame_number("rf"))
        self.assertIsNone(_ocr_single_frame_number("17"))
        self.assertIsNone(_ocr_single_frame_number(""))

    def test_verified_horse_retry_rejects_digit_conflicting_with_printed_frame(self):
        self.assertIsNone(_verified_horse_retry("9", 13, 4, set()))

    def test_verified_horse_retry_accepts_digit_matching_printed_frame(self):
        self.assertEqual(_verified_horse_retry("5", 13, 4, set()), 5)

    def test_verified_horse_retry_rejects_reserved_duplicate(self):
        self.assertIsNone(_verified_horse_retry("5", 13, 4, {5}))

    def test_single_horse_number_retry_accepts_only_one_valid_digit_token(self):
        self.assertEqual(_ocr_single_horse_number("9"), 9)
        self.assertEqual(_ocr_single_horse_number(" 18 "), 18)
        self.assertIsNone(_ocr_single_horse_number("Q"))
        self.assertIsNone(_ocr_single_horse_number("19"))
        self.assertIsNone(_ocr_single_horse_number("1 2"))
        self.assertIsNone(_ocr_single_horse_number(""))

    def test_identifier_row_crops_exclude_table_rules(self):
        self.assertEqual(_identifier_column_inner_bounds(129, column="frame"), (30, 105))
        self.assertEqual(_identifier_column_inner_bounds(111, column="horse"), (16, 102))

    def test_detects_one_internal_ocr_row_gap_from_stable_spacing(self):
        rows = [
            (100.0, 1), (125.0, 2), (175.0, 4), (200.0, 5),
            (225.0, 6), (250.0, 7),
        ]
        self.assertEqual(
            _internal_identifier_slot_centers(rows),
            [(150.0, 25.0)],
        )

    def test_does_not_project_large_or_irregular_internal_ocr_gaps(self):
        self.assertEqual(
            _internal_identifier_slot_centers([
                (100.0, 1), (125.0, 2), (200.0, 5), (225.0, 6),
            ]),
            [],
        )
        self.assertEqual(
            _internal_identifier_slot_centers([
                (100.0, 1), (125.0, 2), (185.0, 4), (210.0, 5),
            ]),
            [],
        )

    def test_projects_one_trailing_identifier_slot_only_with_stable_spacing(self):
        rows = [(100.0 + index * 21.0, index + 1) for index in range(15)]
        self.assertAlmostEqual(
            _trailing_identifier_slot_center(rows, typical_gap=21.0, max_center=800.0),
            415.0,
        )
        self.assertAlmostEqual(
            _trailing_identifier_slot_center(rows, typical_gap=21.0, max_center=415.0),
            415.0,
        )
        self.assertIsNone(
            _trailing_identifier_slot_center(rows, typical_gap=21.0, max_center=414.0)
        )
        irregular = rows[:-1] + [(rows[-1][0] + 50.0, 15)]
        self.assertIsNone(
            _trailing_identifier_slot_center(irregular, typical_gap=21.0, max_center=800.0)
        )

    def test_alternate_ocr_adds_only_unmatched_trailing_identifier_slots(self):
        existing = [(100.0, 9), (120.0, 8), (140.0, 7)]
        alternate = [(100.5, 9), (120.5, 8), (140.5, 7), (160.0, 13), (200.0, 4)]
        self.assertEqual(
            _unmatched_trailing_identifier_slots(existing, alternate, typical_gap=20.0),
            [(160.0, 13)],
        )
        self.assertEqual(
            _unmatched_trailing_identifier_slots(existing, alternate, typical_gap=0),
            [],
        )

    def test_identifier_column_slots_preserve_unreadable_rows(self):
        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t90\t15\n"
            "5\t1\t1\t1\t2\t1\t0\t50\t10\t10\t40\td\n"
            "5\t1\t1\t1\t3\t1\t0\t100\t10\t10\t90\t13\n"
        )
        self.assertEqual(
            _ocr_identifier_column_slots(
                tsv, scale=1, y_offset=0, allowed=r"(?:[1-9]|1[0-8])"
            ),
            [(5.0, 15), (55.0, None), (105.0, 13)],
        )

    def test_identifier_column_reader_does_not_strip_mixed_ocr_tokens(self):
        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t0\t20\t10\t10\t90\t1]\n"
            "5\t1\t1\t1\t2\t1\t0\t60\t10\t10\t90\t11\n"
        )
        self.assertEqual(
            _ocr_identifier_column_slots(
                tsv, scale=1, y_offset=0, allowed=r"(?:[1-9]|1[0-8])"
            ),
            [(25.0, None), (65.0, 11)],
        )
        self.assertEqual(
            _ocr_identifier_column(
                tsv, scale=1, y_offset=0, allowed=r"(?:[1-9]|1[0-8])"
            ),
            [(65.0, 11)],
        )

    def test_identifier_column_reader_keeps_only_valid_single_column_values(self):
        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t0\t20\t10\t10\t90\t5\n"
            "5\t1\t1\t1\t2\t1\t0\t60\t10\t10\t90\t9\n"
            "5\t1\t1\t1\t3\t1\t0\t100\t10\t10\t90\tO\n"
        )
        self.assertEqual(
            _ocr_identifier_column(tsv, scale=5, y_offset=30, allowed=r"[1-8]"),
            [(35.0, 5)]
        )

    def test_ocr_identifier_rows_require_vertical_alignment(self):
        matched = _match_ocr_identifier_rows(
            [100.0, 140.0, 180.0],
            [(101.0, (1, 1)), (141.0, (2, 2)), (181.0, (3, 3))],
        )
        self.assertEqual(matched, [(1, 1), (2, 2), (3, 3)])
        self.assertIsNone(_match_ocr_identifier_rows(
            [100.0, 140.0, 180.0],
            [(101.0, (1, 1)), (170.0, (2, 2)), (181.0, (3, 3))],
        ))

    def test_ocr_identifier_rows_reject_missing_or_extra_identifiers(self):
        self.assertIsNone(_match_ocr_identifier_rows(
            [100.0, 140.0], [(101.0, (1, 1))]
        ))
        self.assertIsNone(_match_ocr_identifier_rows(
            [100.0, 140.0], [(101.0, (1, 1)), (141.0, None)]
        ))

    def test_ocr_identifier_rows_ignore_extra_rows_outside_runner_positions(self):
        matched = _match_ocr_identifier_rows(
            [100.0, 140.0, 180.0],
            [(20.0, (8, 8)), (101.0, (1, 1)), (141.0, (2, 2)),
             (181.0, (3, 3)), (260.0, (4, 4))],
        )
        self.assertEqual(matched, [(1, 1), (2, 2), (3, 3)])

    def test_ocr_identifier_rows_reject_ambiguous_nearby_rows(self):
        self.assertIsNone(_match_ocr_identifier_rows(
            [100.0, 140.0],
            [(99.0, (1, 1)), (101.0, (1, 2)), (141.0, (2, 2))],
        ))

    def test_ocr_tsv_lines_converts_crop_coordinates_to_panel_coordinates(self):
        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t0\t20\t10\t10\t90\t1\n"
        )
        lines = _ocr_tsv_lines(tsv, scale=5, y_offset=30)
        self.assertEqual(lines, [(35.0, "1")])


    def test_frame_tsv_top_border_is_removed_for_cross_column_alignment(self):
        header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        frame_tsv = header + "5\t1\t1\t1\t1\t1\t0\t70\t40\t52\t95\t8\n"
        horse_tsv = header + "5\t1\t1\t1\t1\t1\t0\t45\t75\t51\t95\t16\n"
        # The frame OCR image has a 25px top border at 5x scale; horse OCR does not.
        frame_center = _ocr_tsv_lines(frame_tsv, scale=5, y_offset=292 - 25 / 5)[0][0]
        horse_center = _ocr_tsv_lines(horse_tsv, scale=5, y_offset=292)[0][0]
        self.assertAlmostEqual(frame_center, horse_center, delta=0.2)

    def test_builds_runner_lines_from_row_ocr_and_trusted_identifiers(self):
        rows = [(100.0, (7, 14)), (140.0, (1, 2))]
        lines = _build_ocr_runner_lines(
            rows,
            ["メイショウイブキ 牝3鹿 55 1:23.4", "サンライズロイ 牡3鹿 57 1:24.0"],
        )
        self.assertEqual(lines, [
            "7|14 メイショウイブキ 牝3鹿 55 1:23.4",
            "1|2 サンライズロイ 牡3鹿 57 1:24.0",
        ])

    def test_keeps_verified_row_ocr_when_another_row_is_unreadable(self):
        rows = [(100.0, (7, 14)), (140.0, (1, 2)), (180.0, (1, 3))]
        lines = _build_verified_partial_ocr_runner_lines(
            rows,
            ["メイショウイブキ 牝3鹿 55 1:23.4", "判読不能", "サンライズロイ 牡3鹿 57 1:24.0"],
        )
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(_runner(line) is not None for line in lines))
        self.assertEqual([_runner(line)["horse_number"] for line in lines], [14, 3])

    def test_partial_row_ocr_never_keeps_a_row_without_a_result(self):
        rows = [(100.0, (7, 14)), (140.0, (1, 2))]
        lines = _build_verified_partial_ocr_runner_lines(
            rows,
            ["メイショウイブキ 牝3鹿 55 1:23.4", "サンライズロイ 牡3鹿 57"],
        )
        self.assertEqual(len(lines), 1)
        self.assertEqual(_runner(lines[0])["horse_number"], 14)

    def test_rejects_incomplete_row_ocr_results(self):
        self.assertEqual(
            _build_ocr_runner_lines([(100.0, (7, 14)), (140.0, (1, 2))], ["馬名"]),
            [],
        )

    def test_parses_race_closing_splits_when_ocr_misreads_ue_as_to(self):
        ocr_sample = SAMPLE.replace("上り", "トり")
        rows = parse_race_text(ocr_sample)
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["race_last4f"] for row in rows}, {52.0})
        self.assertEqual({row["race_last3f"] for row in rows}, {39.4})

    def test_retry_name_must_match_original_row_ocr_evidence(self):
        from jra_pdf_parser import _retry_name_matches_initial_evidence

        self.assertTrue(_retry_name_matches_initial_evidence(
            "サトミノアカリ", ["| サトミノアカリ", "| サトミノアカリ", ""]
        ))
        self.assertTrue(_retry_name_matches_initial_evidence(
            "カミカクシ", ["| カミカクシ", "| カミカヵカクシ", "| カミカヵカクシ"]
        ))
        self.assertFalse(_retry_name_matches_initial_evidence(
            "セヴェン", ["| セヴェンヌ", "| セヴェンヌヌ", "| セヴェンヌヌ"]
        ))
        self.assertFalse(_retry_name_matches_initial_evidence(
            "デパーチャー有上", ["| デパーチャー", "| デパーチャチャー", "| デパーチャチャー"]
        ))
        self.assertFalse(_retry_name_matches_initial_evidence(
            "ボンボンプーケ", ["", "| ボンボンプークタ", "| ボンボンプークタ"]
        ))


    def test_pdf_ocr_renderer_prefers_mupdf(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from jra_pdf_parser import _render_pdf_pages_for_ocr

        with TemporaryDirectory() as directory:
            root = Path(directory)
            rendered = root / "ocr-page-1.png"
            def fake_run(command, **kwargs):
                rendered.write_bytes(b"png")
            with patch("jra_pdf_parser.shutil.which", side_effect=lambda name: "/usr/bin/mutool" if name == "mutool" else ("/usr/bin/pdftoppm" if name == "pdftoppm" else None)), patch("jra_pdf_parser.subprocess.run", side_effect=fake_run) as run:
                pages = _render_pdf_pages_for_ocr(root / "sample.pdf", root, max_pages=4)
            self.assertEqual(pages, [rendered])
            self.assertEqual(run.call_args.args[0][:3], ["/usr/bin/mutool", "draw", "-q"])
            self.assertIn("240", run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-1], "1-4")

    def test_pdf_ocr_renderer_falls_back_to_poppler_when_mupdf_unavailable(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from jra_pdf_parser import _render_pdf_pages_for_ocr

        with TemporaryDirectory() as directory:
            root = Path(directory)
            rendered = root / "ocr-page-01.png"
            def fake_run(command, **kwargs):
                rendered.write_bytes(b"png")
            with patch("jra_pdf_parser.shutil.which", side_effect=lambda name: "/usr/bin/pdftoppm" if name == "pdftoppm" else None), patch("jra_pdf_parser.subprocess.run", side_effect=fake_run) as run:
                pages = _render_pdf_pages_for_ocr(root / "sample.pdf", root, max_pages=3)
            self.assertEqual(pages, [rendered])
            self.assertEqual(run.call_args.args[0][0], "/usr/bin/pdftoppm")
            self.assertIn("240", run.call_args.args[0])

    def test_pdf_ocr_renderer_returns_no_pages_without_supported_renderer(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from jra_pdf_parser import _render_pdf_pages_for_ocr

        with TemporaryDirectory() as directory:
            with patch("jra_pdf_parser.shutil.which", return_value=None):
                self.assertEqual(_render_pdf_pages_for_ocr(Path("sample.pdf"), Path(directory)), [])

    def test_retry_name_candidate_requires_exact_original_row_evidence(self):
        from jra_pdf_parser import _retry_name_matches_initial_evidence

        self.assertTrue(
            _retry_name_matches_initial_evidence(
                "サノノファイター", ["| サノノファイター |", "ノイズ"]
            )
        )
        self.assertFalse(
            _retry_name_matches_initial_evidence(
                "サノノファイター", ["サノノファイタ", "サノノファイターズ"]
            )
        )
        self.assertFalse(
            _retry_name_matches_initial_evidence(
                "サノノファイター", ["サノノファイタ一", "サノノファイターズ"]
            )
        )
        self.assertFalse(_retry_name_matches_initial_evidence(None, ["サノノファイター"]))
        self.assertFalse(_retry_name_matches_initial_evidence("????", ["????"]))
        self.assertFalse(_retry_name_matches_initial_evidence("ゲ", ["ゲ", "| ゲ"]))
        # A separately segmented read of the same original name cell may
        # corroborate a retry candidate, but does not participate in the
        # three-layout consensus that establishes a name.
        self.assertTrue(_retry_name_matches_initial_evidence(
            "ルフォーユー", ["ノイズ", "ルフォーユー"]
        ))
        self.assertFalse(_retry_name_matches_initial_evidence(
            "ルフォーユー", ["ルフフォーユー", "ルフォーユー候補"]
        ))


    def test_ocr_race_validation_report_records_reasons_without_changing_identity(self):
        from jra_pdf_parser import _build_ocr_race_validation_report

        parsed = [
            {"date": "2026-12-13", "track": "中山", "race_number": 1,
             "horse_number": 1, "declared_field_size": 2,
             "headcount_verified": True, "finish_time_seconds": 90.1},
            {"date": "2026-12-13", "track": "中山", "race_number": 1,
             "horse_number": 2, "declared_field_size": 2,
             "headcount_verified": True, "finish_time_seconds": 90.2},
            {"date": "2026-12-13", "track": "中山", "race_number": 2,
             "horse_number": 1, "declared_field_size": 3,
             "headcount_verified": True, "finish_time_seconds": 91.0},
        ]
        accepted = parsed[:2]
        before = [dict(row) for row in parsed]

        report = _build_ocr_race_validation_report(
            "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-5nakayama4.pdf",
            parsed, accepted,
        )

        self.assertTrue(report["diagnostic_only"])
        self.assertFalse(report["automatic_identity_assignment"])
        self.assertFalse(report["race_result_data_modified"])
        self.assertEqual(report["parsed_runner_rows"], 3)
        self.assertEqual(report["accepted_runner_rows"], 2)
        self.assertEqual(report["accepted_race_count"], 1)
        self.assertEqual(report["rejected_race_count"], 1)
        self.assertTrue(report["races"][0]["accepted_by_strict_validation"])
        self.assertFalse(report["races"][1]["accepted_by_strict_validation"])
        self.assertIn("runner_count_mismatch:1/3", report["races"][1]["rejection_reasons"])
        self.assertEqual(parsed, before)

    def test_ocr_race_validation_report_marks_additional_strict_rejection(self):
        from jra_pdf_parser import _build_ocr_race_validation_report

        rows = [
            {"date": "2026-12-13", "track": "中山", "race_number": 3,
             "horse_number": 1, "frame": 8, "declared_field_size": 1,
             "headcount_verified": True, "finish_time_seconds": 90.0}
        ]
        report = _build_ocr_race_validation_report("official.pdf", rows, [])
        self.assertEqual(
            report["races"][0]["rejection_reasons"],
            ["strict_validation_rejected_by_additional_checks"],
        )


if __name__ == "__main__":
    unittest.main()

