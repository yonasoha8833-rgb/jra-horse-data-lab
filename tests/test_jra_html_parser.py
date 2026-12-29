import io
import unittest
from unittest.mock import patch

from jra_html_parser import (
    fetch_and_parse_result,
    _compact_runner_details,
    fetch_result_html,
    is_obstacle_result_page,
    parse_result_html,
    read_limited_html,
)


SAMPLE_HTML = """
<html><body>
<h1>レース結果2026年11月15日（日曜）5回京都4日 7レース</h1>
<p>2026年11月15日（日曜） 5回京都4日 発走時刻：13時20分</p>
<p>天候小雨 芝重</p>
<h2>3歳以上1勝クラス</h2>
<p>コース：1,600メートル（芝・右 外）</p>
<table>
<tr><th>着順</th><th>枠</th><th>馬番</th><th>馬名</th><th>性齢</th>
<th>負担重量</th><th>騎手名</th><th>タイム</th><th>着差</th>
<th>コーナー通過順位</th><th>推定上り</th><th>馬体重（増減）</th>
<th>調教師名</th><th>単勝人気</th></tr>
<tr><td>1</td><td>3</td><td>6</td><td><a href="/JRADB/accessU.html?CNAME=pw01dud102023107074%2F0E">ミラキュラスアース</a></td>
<td>牝3</td><td>55.0</td><td>西村 淳也</td><td>1:34.4</td><td></td>
<td><ul><li>6</li><li>6</li></ul></td><td>34.2</td><td>474(+2)</td><td>奥村 豊</td><td>10</td></tr>
<tr><td>2</td><td>8</td><td>17</td><td><a>ルーチェブリラーレ</a></td>
<td>牝3</td><td>55.0</td><td>C.ルメール</td><td>1:34.5</td><td>１／２</td>
<td><ul><li>10</li><li>6</li></ul></td><td>34.3</td><td>448(-8)</td><td>福永 祐一</td><td>2</td></tr>
<tr><td>9</td><td>7</td><td>15</td><td><a>コスモグローリー</a><img alt="ブリンカー着用"></td>
<td>牡4</td><td>58.0</td><td>岩田 望来</td><td>1:35.1</td><td>１</td>
<td><ul><li>3</li><li>3</li></ul></td><td>35.1</td><td>472(+4)</td><td>北出 成人</td><td>8</td></tr>
</table>
<p>タイム</p>
<p>ハロンタイム | 12.5 - 11.2 - 11.7 - 12.3 - 12.2 - 11.8 - 11.1 - 11.6</p>
<p>上り | 4F 46.7 - 3F 34.5</p>
<p>コーナー通過順位</p>
<p>3コーナー | 7,12(5,15)10(1,2,6,14)17</p>
<p>4コーナー | (*7,12)15(5,14)(10,6,17)</p>
</body></html>
"""


class FakeResponse(io.BytesIO):
    def __init__(self, body, headers=None, url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=test"):
        super().__init__(body)
        self.headers = headers or {}
        self._url = url

    def geturl(self):
        return self._url


class JraHtmlParserTests(unittest.TestCase):
    def test_parses_compact_app_jra_course_header_and_race_number(self):
        html = SAMPLE_HTML.replace(
            "2026年11月15日（日曜）5回京都4日 7レース",
            "2026年11月15日（日曜）5回京都4日 8R",
        ).replace(
            "<p>天候小雨 芝重</p>",
            "<p>天候:曇 芝:稍重</p>",
        ).replace(
            "<p>コース：1,600メートル（芝・右 外）</p>",
            "<p>コース 1200m 芝・右 発走13:50</p>",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_number"], 8)
        self.assertEqual(rows[0]["surface"], "芝")
        self.assertEqual(rows[0]["distance"], 1200)
        self.assertEqual(rows[0]["going"], "稍重")
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")


    def test_extracts_runner_level_last3f_and_race_level_times_separately(self):
        rows = parse_result_html(SAMPLE_HTML, source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["date"], "2026-11-15")
        self.assertEqual(rows[0]["track"], "京都")
        self.assertEqual(rows[0]["race_number"], 7)
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")
        self.assertEqual(rows[0]["surface"], "芝")
        self.assertEqual(rows[0]["distance"], 1600)
        self.assertEqual(rows[0]["going"], "重")
        self.assertEqual(rows[0]["horse_name"], "ミラキュラスアース")
        self.assertEqual(rows[0]["horse_profile_id"], "pw01dud102023107074/0E")
        self.assertEqual(rows[0]["individual_last3f"], 34.2)
        self.assertEqual(rows[0]["race_last3f"], 34.5)
        self.assertEqual(rows[0]["race_last4f"], 46.7)
        self.assertEqual(rows[0]["race_lap_times"], [12.5, 11.2, 11.7, 12.3, 12.2, 11.8, 11.1, 11.6])
        self.assertEqual(rows[0]["corner_positions"], "6-6")
        self.assertEqual(rows[0]["corner_3"], 6)
        self.assertEqual(rows[0]["corner_4"], 6)
        self.assertEqual(rows[0]["finish_time_seconds"], 94.4)
        self.assertEqual(rows[0]["field_size"], 3)


    def test_preserves_official_high_individual_last3f_values(self):
        html = SAMPLE_HTML.replace("34.2", "88.3", 1)
        rows = parse_result_html(html, source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")
        self.assertEqual(rows[0]["individual_last3f"], 88.3)

    def test_preserves_official_individual_last3f_above_sixty_seconds(self):
        html = SAMPLE_HTML.replace("34.2", "60.2", 1)
        rows = parse_result_html(html, source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")
        self.assertEqual(rows[0]["individual_last3f"], 60.2)

    def test_parses_compact_app_jra_runner_summary_without_column_shifts(self):
        from jra_html_parser import _compact_runner_details

        details = (
            "ルージュスプリヤ 1番人気 牝3 / 444kg(-2) "
            "C.ルメール (55.0) 斉藤崇史 (栗東) 1:07.3 / 34.4"
        )
        parsed = _compact_runner_details(details)
        self.assertEqual(parsed["horse_name"], "ルージュスプリヤ")
        self.assertEqual(parsed["popularity"], 1)
        self.assertEqual(parsed["sex"], "牝")
        self.assertEqual(parsed["age"], 3)
        self.assertEqual(parsed["body_weight"], 444)
        self.assertEqual(parsed["body_weight_change"], -2)
        self.assertEqual(parsed["jockey"], "C.ルメール")
        self.assertEqual(parsed["weight_carried"], 55.0)
        self.assertEqual(parsed["trainer"], "斉藤崇史")
        self.assertEqual(parsed["finish_time"], "1:07.3")
        self.assertIsNone(parsed["margin"])
        self.assertEqual(parsed["individual_last3f"], 34.4)

    def test_parses_compact_runner_summary_with_margin_and_senior_sex(self):
        from jra_html_parser import _compact_runner_details

        details = (
            "ストロングボンド 18番人気 せん3 / 442kg(+4) "
            "藤懸貴志 (57.0) 菊川正達 (美浦) 1:08.7 (１／２) / 33.6"
        )
        parsed = _compact_runner_details(details)
        self.assertEqual(parsed["sex"], "せん")
        self.assertEqual(parsed["age"], 3)
        self.assertEqual(parsed["body_weight_change"], 4)
        self.assertEqual(parsed["margin"], "1/2")
        self.assertEqual(parsed["individual_last3f"], 33.6)

    def test_identifies_obstacle_result_page_from_course_and_average_1f_header(self):
        html = SAMPLE_HTML.replace("芝重", "障害良")
        html = html.replace("芝・右 外", "障害・右")
        html = html.replace("推定上り", "平均1F")
        self.assertTrue(is_obstacle_result_page(html))

    def test_extracts_one_and_two_win_classes_without_age_prefix(self):
        one_win = parse_result_html(SAMPLE_HTML.replace("3歳以上1勝クラス", "1勝クラス"))
        two_win = parse_result_html(SAMPLE_HTML.replace("3歳以上1勝クラス", "2勝クラス"))
        self.assertEqual(one_win[0]["race_class"], "1勝クラス")
        self.assertEqual(two_win[0]["race_class"], "2勝クラス")

    def test_uses_current_race_heading_not_navigation_meeting_links(self):
        html = SAMPLE_HTML.replace(
            "<html><body>",
            "<html><body><nav>5回阪神2日 4回中京2日</nav>",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["track"], "京都")
        self.assertEqual(rows[0]["race_number"], 7)

    def test_extracts_split_age_and_maiden_class_heading(self):
        html = SAMPLE_HTML.replace(
            "<h2>3歳以上1勝クラス</h2>",
            "<h2>メイクデビュー京都</h2><p>2歳</p><p>新馬</p>",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_class"], "2歳 新馬")

    def test_normalizes_full_width_digits_in_explicit_race_class_heading(self):
        html = SAMPLE_HTML.replace(
            "3歳以上1勝クラス",
            "３歳以上１勝クラス",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")

    def test_normalizes_full_width_digits_in_two_year_old_maiden_heading(self):
        html = SAMPLE_HTML.replace(
            "<h2>3歳以上1勝クラス</h2>",
            "<h2>２歳 未勝利</h2>",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_class"], "2歳 未勝利")

    def test_extracts_three_win_class_from_current_race_section(self):
        html = SAMPLE_HTML.replace(
            "<h2>3歳以上1勝クラス</h2>",
            "<h2>3歳以上 3勝クラス</h2>",
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_class"], "3歳以上 3勝クラス")

    def test_identifies_obstacle_class_even_when_course_surface_is_turf(self):
        html = SAMPLE_HTML.replace("3歳以上1勝クラス", "イルミネーションジャンプステークス")
        html = html.replace("芝・右 外", "芝・右")
        html = html.replace("芝重", "芝良")
        html = html.replace("</h2>", "</h2><p>障害3歳以上 オープン</p>")
        self.assertTrue(is_obstacle_result_page(html))

    def test_does_not_classify_flat_average_1f_page_as_obstacle(self):
        html = SAMPLE_HTML.replace("推定上り", "平均1F")
        self.assertFalse(is_obstacle_result_page(html))

    def test_accepts_official_result_header_named_agari_without_estimated_prefix(self):
        html = SAMPLE_HTML.replace("推定上り", "上り（600メートル）")
        rows = parse_result_html(html)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["individual_last3f"], 34.2)
        self.assertEqual(rows[1]["individual_last3f"], 34.3)

    def test_accepts_official_result_table_without_individual_last3f_column(self):
        # JRA obstacle results use an average-1F column and may omit runner
        # individual last-3F values. The parser must not copy race-level values.
        html = SAMPLE_HTML.replace("<th>推定上り</th>", "<th>平均1F</th>")
        html = html.replace("<td>34.2</td>", "<td>13.6</td>")
        html = html.replace("<td>34.3</td>", "<td>13.6</td>")
        html = html.replace("<td>35.1</td>", "<td>13.6</td>")
        rows = parse_result_html(html)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["individual_last3f"] is None for row in rows))
        self.assertEqual(rows[0]["race_last3f"], 34.5)
        self.assertEqual(rows[0]["horse_number"], 6)
        self.assertEqual(rows[0]["horse_name"], "ミラキュラスアース")

    def test_rejects_non_jra_horse_profile_link(self):
        html = SAMPLE_HTML.replace("/JRADB/accessU.html?CNAME=pw01dud102023107074%2F0E", "https://example.com/JRADB/accessU.html?CNAME=pw01dud102023107074%2F0E")
        rows = parse_result_html(html, source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")
        self.assertIsNone(rows[0]["horse_profile_id"])

    def test_reads_blinker_marker_without_adding_it_to_horse_name(self):
        rows = parse_result_html(SAMPLE_HTML)
        blinker = next(row for row in rows if row["horse_number"] == 15)
        self.assertEqual(blinker["horse_name"], "コスモグローリー")
        self.assertTrue(blinker["blinkers"])

    def test_missing_individual_last3f_is_not_filled_from_race_last3f(self):
        html = SAMPLE_HTML.replace("<td>34.2</td>", "<td></td>")
        rows = parse_result_html(html)
        self.assertIsNone(rows[0]["individual_last3f"])
        self.assertEqual(rows[0]["race_last3f"], 34.5)

    def test_invalid_date_and_distance_remain_missing(self):
        html = SAMPLE_HTML.replace("2026年11月15日", "2026年2月30日").replace("1,600メートル", "99,999メートル")
        rows = parse_result_html(html)
        self.assertIsNone(rows[0]["date"])
        self.assertIsNone(rows[0].get("distance"))

    def test_status_runner_has_no_finish_place(self):
        html = SAMPLE_HTML.replace("<td>9</td><td>7</td><td>15</td>", "<td>中止</td><td>7</td><td>15</td>")
        rows = parse_result_html(html)
        row = next(item for item in rows if item["horse_number"] == 15)
        self.assertIsNone(row["finish"])
        self.assertEqual(row["result_status"], "中止")


    def test_partial_result_table_does_not_claim_a_complete_field(self):
        html = SAMPLE_HTML.replace(
            "<tr><td>2</td><td>8</td><td>17</td><td><a>ルーチェブリラーレ</a></td>",
            "<tr><td></td><td>8</td><td>17</td><td><a>ルーチェブリラーレ</a></td>",
        )
        rows = parse_result_html(html)
        self.assertEqual(len(rows), 3)
        self.assertIsNone(rows[1]["field_size"])
        self.assertIn("incomplete_runner_rows:1", rows[1]["race_validation_warnings"])


    def test_parses_app_jra_compact_summary_in_single_runner_cell(self):
        html = """
        <html><body>
        <h1>レース結果2026年10月25日（日曜）4回京都9日 8レース</h1>
        <p>3歳以上2勝クラス</p><p>コース：1,200メートル（芝・右）</p>
        <table>
        <tr><th>着順</th><th>枠</th><th>馬番</th>
        <th>馬名 / 単勝人気 性齢 / 馬体重 騎手(負担重量) / 調教師 タイム(着差) / 推定上り</th></tr>
        <tr><td>1</td><td>2</td><td>3</td>
        <td><img alt="ブリンカー">ルージュスプリヤ1番人気牝3/444kg(-2)C.ルメール(55.0)斉藤崇史(栗東)1:07.3/34.4</td></tr>
        </table></body></html>
        """
        rows = parse_result_html(html)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["horse_number"], 3)
        self.assertEqual(row["horse_name"], "ルージュスプリヤ")
        self.assertEqual(row["popularity"], 1)
        self.assertEqual(row["sex"], "牝")
        self.assertEqual(row["age"], 3)
        self.assertEqual(row["body_weight"], 444)
        self.assertEqual(row["body_weight_change"], -2)
        self.assertEqual(row["jockey"], "C.ルメール")
        self.assertEqual(row["weight_carried"], 55.0)
        self.assertEqual(row["trainer"], "斉藤崇史")
        self.assertEqual(row["finish_time"], "1:07.3")
        self.assertEqual(row["individual_last3f"], 34.4)
        self.assertTrue(row["blinkers"])

    def test_parses_app_jra_split_runner_summary_cells(self):
        html = """
        <html><body>
        <h1>レース結果2026年10月25日（日曜）4回京都9日 8レース</h1>
        <p>3歳以上2勝クラス</p><p>コース：1,200メートル（芝・右）</p>
        <table>
        <tr><th>着順</th><th>枠</th><th>馬番</th><th>馬名 / 単勝人気</th>
        <th>性齢 / 馬体重</th><th>騎手(負担重量) / 調教師</th>
        <th>タイム(着差) / 推定上り</th></tr>
        <tr><td>1</td><td>2</td><td>3</td>
        <td><a>ルージュスプリヤ</a>1番人気</td>
        <td>牝3 / 444kg(-2)</td>
        <td><a>C.ルメール</a>(55.0) <a>斉藤崇史</a>(栗東)</td>
        <td>1:07.3 / 34.4</td></tr>
        </table></body></html>
        """
        rows = parse_result_html(html)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["horse_number"], 3)
        self.assertEqual(row["horse_name"], "ルージュスプリヤ")
        self.assertEqual(row["popularity"], 1)
        self.assertEqual(row["sex"], "牝")
        self.assertEqual(row["age"], 3)
        self.assertEqual(row["body_weight"], 444)
        self.assertEqual(row["body_weight_change"], -2)
        self.assertEqual(row["jockey"], "C.ルメール")
        self.assertEqual(row["weight_carried"], 55.0)
        self.assertEqual(row["trainer"], "斉藤崇史")
        self.assertEqual(row["finish_time"], "1:07.3")
        self.assertEqual(row["individual_last3f"], 34.4)
        self.assertIsNone(row["margin"])

    def test_parses_compact_runner_details_without_space_before_popularity(self):
        details = (
            "ルージュスプリヤ1番人気牝3/444kg(-2)"
            "C.ルメール(55.0)斉藤崇史(栗東)1:07.3/34.4"
        )
        parsed = _compact_runner_details(details)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["horse_name"], "ルージュスプリヤ")
        self.assertEqual(parsed["popularity"], 1)
        self.assertEqual(parsed["sex"], "牝")
        self.assertEqual(parsed["age"], 3)
        self.assertEqual(parsed["body_weight"], 444)
        self.assertEqual(parsed["body_weight_change"], -2)
        self.assertEqual(parsed["jockey"], "C.ルメール")
        self.assertEqual(parsed["weight_carried"], 55.0)
        self.assertEqual(parsed["trainer"], "斉藤崇史")
        self.assertEqual(parsed["finish_time"], "1:07.3")
        self.assertEqual(parsed["individual_last3f"], 34.4)

    def test_parses_compact_runner_details_with_margin_and_no_spacing(self):
        details = (
            "マウンテンバローズ4番人気牡3/536kg(0)"
            "川田将雅(57.0)清水久詞(栗東)1:07.9(３1/2)/34.6"
        )
        parsed = _compact_runner_details(details)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["horse_name"], "マウンテンバローズ")
        self.assertEqual(parsed["margin"], "31/2")
        self.assertEqual(parsed["individual_last3f"], 34.6)


    def test_parses_compact_runner_details_with_fullwidth_digits_and_punctuation(self):
        details = (
            "ルージュスプリヤ１番人気牝３／４４４kg（−２）"
            "Ｃ．ルメール（５５．０）斉藤崇史（栗東）１：０７．３／３４．４"
        )
        parsed = _compact_runner_details(details)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["horse_name"], "ルージュスプリヤ")
        self.assertEqual(parsed["popularity"], 1)
        self.assertEqual(parsed["sex"], "牝")
        self.assertEqual(parsed["age"], 3)
        self.assertEqual(parsed["body_weight"], 444)
        self.assertEqual(parsed["body_weight_change"], -2)
        self.assertEqual(parsed["jockey"], "Ｃ.ルメール")
        self.assertEqual(parsed["weight_carried"], 55.0)
        self.assertEqual(parsed["finish_time"], "1:07.3")
        self.assertEqual(parsed["individual_last3f"], 34.4)

    def test_returns_empty_for_unrecognized_table(self):
        self.assertEqual(parse_result_html("<html><table><tr><td>説明のみ</td></tr></table></html>"), [])

    def test_fetch_failure_includes_bounded_table_diagnostics(self):
        html = "<html><table><tr><th>説明</th><th>結果</th></tr><tr><td>案内</td><td>なし</td></tr></table></html>"
        with patch("jra_html_parser.fetch_result_html", return_value=html):
            with self.assertRaisesRegex(ValueError, "tables=1; table_previews"):
                fetch_and_parse_result("https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")

    def test_fetch_failure_includes_bounded_page_diagnostics_without_tables(self):
        html = (
            "<html><head><title>アクセス案内</title></head>"
            "<body><p>現在このページを表示できません</p>"
            "<script>var marker = true;</script></body></html>"
        )
        with patch("jra_html_parser.fetch_result_html", return_value=html):
            with self.assertRaisesRegex(ValueError, "html_chars=.*title='アクセス案内'.*text_preview=.*page_flags=.*tables=0"):
                fetch_and_parse_result("https://www.jra.go.jp/JRADB/accessS.html?CNAME=test")

    def test_rejects_non_jra_or_non_result_urls(self):
        for url in (
            "http://www.jra.go.jp/JRADB/accessS.html?CNAME=test",
            "https://example.com/JRADB/accessS.html?CNAME=test",
            "https://www.jra.go.jp/JRADB/accessD.html?CNAME=test",
            "https://www.jra.go.jp/JRADB/accessS.html",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    fetch_result_html(url)

    def test_accepts_redirect_to_official_jra_jp_result_host(self):
        url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=test"
        response = FakeResponse(
            SAMPLE_HTML.encode("utf-8"),
            {"Content-Type": "text/html; charset=utf-8"},
            url="https://jra.jp/JRADB/accessS.html?CNAME=test",
        )
        with patch("jra_html_parser.urlopen", return_value=response):
            rows = fetch_and_parse_result(url)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["source_url"], url)

    def test_fetches_and_parses_app_jra_result_host(self):
        url = "https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202604090820261025%2F02"
        response = FakeResponse(
            SAMPLE_HTML.encode("utf-8"),
            {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(SAMPLE_HTML.encode("utf-8")))},
            url=url,
        )
        with patch("jra_html_parser.urlopen", return_value=response):
            rows = fetch_and_parse_result(url)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["source_url"], url)
        self.assertEqual(rows[0]["source_type"], "jra_official_result_html")

    def test_limits_html_download_size(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            read_limited_html(FakeResponse(b"x" * 11), max_bytes=10)

    def test_fetches_and_parses_only_verified_jra_html(self):
        url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=test"
        response = FakeResponse(
            SAMPLE_HTML.encode("utf-8"),
            {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(SAMPLE_HTML.encode("utf-8")))},
            url=url,
        )
        with patch("jra_html_parser.urlopen", return_value=response):
            rows = fetch_and_parse_result(url)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["source_url"], url)
        self.assertEqual(rows[0]["source_type"], "jra_official_result_html")

    def test_detects_shift_jis_from_html_meta_when_header_omits_charset(self):
        url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=test"
        html = SAMPLE_HTML.replace(
            "<html><body>",
            '<html><head><meta charset="Shift_JIS"></head><body>',
        )
        body = html.encode("shift_jis")
        response = FakeResponse(
            body,
            {"Content-Type": "text/html", "Content-Length": str(len(body))},
            url=url,
        )
        with patch("jra_html_parser.urlopen", return_value=response):
            rows = fetch_and_parse_result(url)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["horse_name"], "ミラキュラスアース")
        self.assertEqual(rows[0]["individual_last3f"], 34.2)
        self.assertEqual(rows[0]["race_last3f"], 34.5)

    def test_rejects_redirect_outside_jra(self):
        url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=test"
        response = FakeResponse(b"<html/>", {"Content-Type": "text/html"},
                                url="https://example.com/accessS.html?CNAME=test")
        with patch("jra_html_parser.urlopen", return_value=response):
            with self.assertRaisesRegex(
                ValueError,
                r"host='example.com'.*path='/accessS.html'.*query_keys=\['CNAME'\]",
            ):
                fetch_result_html(url)


    def test_detects_obstacle_heading_outside_table_text(self):
        html = (
            "<html><body>"
            "<h1>イルミネーションジャンプステークス</h1>"
            "<p>障害3歳以上</p>"
            "<table><tr><th>平均1F</th></tr></table>"
            "</body></html>"
        )
        self.assertTrue(is_obstacle_result_page(html))


    def test_ignores_other_race_class_labels_after_current_course_header(self):
        html = SAMPLE_HTML.replace(
            "</p>\n<table>",
            "</p><nav>東京 2勝クラス・阪神 3勝クラス</nav>\n<table>",
            1,
        )
        rows = parse_result_html(html)
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")

    def test_does_not_guess_class_from_page_footer_when_course_header_is_missing(self):
        html = SAMPLE_HTML.replace(
            "<p>コース：1,600メートル（芝・右 外）</p>",
            "",
        ).replace(
            "</body>",
            "<footer>次のレース 2勝クラス</footer></body>",
        )
        rows = parse_result_html(html)
        self.assertIsNone(rows[0]["race_class"])


if __name__ == "__main__":
    unittest.main()
