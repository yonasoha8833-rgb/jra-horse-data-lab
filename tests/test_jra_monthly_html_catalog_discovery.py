import unittest

from discover_jra_monthly_html_catalog import (
    build_month_cnames,
    discover_month_urls,
    extract_day_cnames,
    extract_official_race_urls,
    target_months,
)


class MonthlyJraCatalogDiscoveryTests(unittest.TestCase):
    def test_target_months_are_unique_sorted_and_validated(self):
        self.assertEqual(
            target_months(["2026-12-19", "2026-01-07", "2026-12-20", "bad"]),
            ["202601", "202612"],
        )

    def test_month_cnames_use_official_check_digit_and_year_prefix(self):
        self.assertEqual(
            build_month_cnames("202612", "A4", 2026),
            ["pw01skl00202612/A4", "pw01skl10202612/A4"],
        )
        self.assertEqual(
            build_month_cnames("202501", "0F", 2026),
            ["pw01skl10202501/0F", "pw01skl00202501/0F"],
        )

    def test_month_cnames_reject_invalid_month_or_check_digit(self):
        with self.assertRaises(ValueError):
            build_month_cnames("202613", "A4", 2026)
        with self.assertRaises(ValueError):
            build_month_cnames("202612", "ZZ", 2026)

    def test_extracts_only_unique_official_race_day_cnames(self):
        html = """
        <script>
        doAction('/JRADB/accessS.html', 'pw01srl100620260508');
        doAction('/JRADB/accessS.html', 'pw01srl100620260508');
        doAction('/JRADB/accessS.html', 'pw01sde1006202605081120261227/8F');
        doAction('/JRADB/accessS.html', 'other-token');
        </script>
        """
        self.assertEqual(
            extract_day_cnames(html),
            ["pw01srl100620260508"],
        )

    def test_extracts_only_verified_same_host_flat_result_urls(self):
        html = """
        <a href="/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F">valid</a>
        <a href="https://example.com/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F">bad host</a>
        <a href="http://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F">bad scheme</a>
        <a href="/JRADB/accessS.html?CNAME=invalid">bad CNAME</a>
        <a href="/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F#top">duplicate</a>
        """
        self.assertEqual(
            extract_official_race_urls(html),
            ["https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F"],
        )

    def test_month_discovery_uses_month_index_then_day_pages(self):
        pages = {
            "pw01skl00999999/B3": '<script>objParam["2612"]="A4";</script>',
            "pw01skl00202612/A4": """
                <script>
                doAction('/JRADB/accessS.html', 'pw01srl100620260508');
                </script>
            """,
            "pw01srl100620260508": """
                <a href="/JRADB/accessS.html?CNAME=pw01sde1006202605081120261227%2F8F">11R</a>
            """,
        }
        calls = []

        def fetch(cname):
            calls.append(cname)
            return pages.get(cname, "<title>パラメータエラー</title>")

        result = discover_month_urls(
            ["2026-12-27"], fetch_page=fetch, current_year=2026
        )
        self.assertEqual(result["target_months"], ["202612"])
        self.assertEqual(result["month_pages"], 1)
        self.assertEqual(result["day_pages"], 1)
        self.assertEqual(len(result["race_urls"]), 1)
        self.assertEqual(calls, [
            "pw01skl00999999/B3",
            "pw01skl00202612/A4",
            "pw01srl100620260508",
        ])

    def test_no_dates_performs_no_network_calls(self):
        def fail(_):
            raise AssertionError("No request should be made")
        result = discover_month_urls([], fetch_page=fail, current_year=2026)
        self.assertEqual(result["race_urls"], [])
        self.assertEqual(result["month_pages"], 0)


if __name__ == "__main__":
    unittest.main()
