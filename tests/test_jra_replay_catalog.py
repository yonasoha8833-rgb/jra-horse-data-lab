import io
import unittest

from jra_replay_catalog import decode_jra_html, parse_listing_html, read_limited_html


class FakeResponse(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = headers or {}


class JraReplayCatalogTests(unittest.TestCase):
    def test_decodes_shift_jis_jra_listing_and_finds_result_link(self):
        html = """<table><tbody><tr>
        <td class="date">10月5日日曜</td>
        <td class="race"><span>GⅡ</span>毎日王冠</td>
        <td class="place">東京</td><td class="age">3歳以上</td>
        <td class="course"><span>芝</span>1,800<span>メートル</span></td>
        <td class="winner">レーベンスティール</td><td class="jockey">津村明秀</td>
        <td class="result"><a href="/JRADB/accessS.html?CNAME=example" class="link">レース結果</a></td>
        </tr></tbody></table>"""
        decoded = decode_jra_html(html.encode("cp932"))
        rows = parse_listing_html(
            decoded, year=2025,
            listing_url="https://www.jra.go.jp/datafile/seiseki/replay/2025/jyusyo.html",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["race_metadata"]["track"], "東京")
        self.assertEqual(rows[0]["result_url"],
                         "https://www.jra.go.jp/JRADB/accessS.html?CNAME=example")

    def test_prefers_declared_html_charset(self):
        html = "<p>東京競馬場</p>".encode("cp932")
        self.assertEqual(decode_jra_html(html, "text/html; charset=Shift_JIS"),
                         "<p>東京競馬場</p>")

    def test_reads_html_within_limit(self):
        self.assertEqual(read_limited_html(FakeResponse(b"<html/>", {"Content-Length": "7"}), 10), b"<html/>")

    def test_rejects_oversized_html_from_header(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            read_limited_html(FakeResponse(b"", {"Content-Length": "11"}), 10)

    def test_rejects_malformed_html_content_length(self):
        for value in ("unknown", "-1", "1.5"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "Content-Length"):
                    read_limited_html(FakeResponse(b"x", {"Content-Length": value}), 10)

    def test_rejects_oversized_html_stream_without_header(self):
        with self.assertRaisesRegex(ValueError, "size limit"):
            read_limited_html(FakeResponse(b"x" * 11), 10)

    def test_extracts_pdf_links_and_race_metadata(self):
        html = """
        <table><tr>
          <td>10月5日日曜</td><td>GⅡ毎日王冠</td><td>東京</td>
          <td>3歳以上</td><td>芝1,800メートル</td>
          <td>レーベンスティール</td><td>津村明秀</td>
          <td><a href="/datafile/seiseki/replay/2025/pdf/090.pdf">レース結果</a></td>
        </tr></table>
        """
        rows = parse_listing_html(
            html, year=2025,
            listing_url="https://www.jra.go.jp/datafile/seiseki/replay/2025/jyusyo.html",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["url"],
            "https://www.jra.go.jp/datafile/seiseki/replay/2025/pdf/090.pdf",
        )
        self.assertEqual(rows[0]["race_metadata"]["date"], "2025-10-05")
        self.assertEqual(rows[0]["race_metadata"]["race_name"], "GⅡ毎日王冠")
        self.assertEqual(rows[0]["race_metadata"]["track"], "東京")
        self.assertEqual(rows[0]["race_metadata"]["surface"], "芝")
        self.assertEqual(rows[0]["race_metadata"]["distance"], 1800)

    def test_resolves_pdf_link_from_result_html(self):
        from jra_replay_catalog import find_pdf_link

        html = '<html><body><a href="../pdf/090.pdf">PDF成績表</a></body></html>'
        self.assertEqual(
            find_pdf_link(
                html,
                "https://www.jra.go.jp/datafile/seiseki/replay/2025/result/090.html",
            ),
            "https://www.jra.go.jp/datafile/seiseki/replay/2025/pdf/090.pdf",
        )

    def test_keeps_result_page_url_for_later_pdf_resolution(self):
        html = """
        <table><tr><td>10月5日日曜</td><td>GⅡ毎日王冠</td><td>東京</td>
        <td>3歳以上</td><td>芝1,800メートル</td><td></td><td></td>
        <td><a href="/JRADB/accessS.html?CNAME=example">レース結果</a>
        <a href="/history.html">成績一覧</a></td></tr></table>
        """
        rows = parse_listing_html(
            html, year=2025,
            listing_url="https://www.jra.go.jp/datafile/seiseki/replay/2025/jyusyo.html",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["result_url"],
            "https://www.jra.go.jp/JRADB/accessS.html?CNAME=example",
        )
        self.assertNotIn("url", rows[0])


    def test_detects_pdf_urls_with_query_or_fragment(self):
        from jra_replay_catalog import find_pdf_link

        self.assertEqual(
            find_pdf_link(
                '<iframe src="/files/result.PDF?download=1"></iframe>',
                "https://www.jra.go.jp/results/page.html",
            ),
            "https://www.jra.go.jp/files/result.PDF?download=1",
        )

    def test_listing_recognizes_direct_pdf_url(self):
        html = """
        <table><tr><td>10月5日</td><td>GⅡ毎日王冠</td><td>東京</td>
        <td>3歳以上</td><td>芝1,800メートル</td><td></td><td></td>
        <td><a href="/datafile/result.PDF?file=090">レース結果</a></td></tr></table>
        """
        rows = parse_listing_html(
            html, year=2025,
            listing_url="https://www.jra.go.jp/datafile/seiseki/replay/2025/jyusyo.html",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"],
                         "https://www.jra.go.jp/datafile/result.PDF?file=090")

    def test_ignores_rows_without_result_pdf_and_invalid_dates(self):
        html = """
        <table>
          <tr><td>2月30日日曜</td><td>GⅢ架空S</td><td>東京</td><td>3歳</td>
          <td>芝1,600メートル</td><td></td><td></td><td>未掲載</td></tr>
          <tr><td>3月1日日曜</td><td>GⅢ未掲載S</td><td>東京</td><td>3歳</td>
          <td>芝1,600メートル</td><td></td><td></td><td>未掲載</td></tr>
        </table>
        """
        self.assertEqual(parse_listing_html(
            html, year=2025, listing_url="https://www.jra.go.jp/datafile/seiseki/replay/2025/jyusyo.html"
        ), [])


if __name__ == "__main__":
    unittest.main()
