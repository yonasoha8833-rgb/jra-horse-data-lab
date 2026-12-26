import unittest

from jra_html_catalog_discovery import canonical_result_url, discover_result_urls
from discover_jra_html_catalog import select_seed_items


SEED = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=seed%2F01"


class JraHtmlCatalogDiscoveryTests(unittest.TestCase):
    def test_discovers_only_same_host_official_result_pages(self):
        html = """
        <a href="/JRADB/accessS.html?CNAME=official%2F02">2R</a>
        <a href="https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F03">3R</a>
        <a href="https://example.com/JRADB/accessS.html?CNAME=bad">bad host</a>
        <a href="http://www.jra.go.jp/JRADB/accessS.html?CNAME=bad">bad scheme</a>
        <a href="/JRADB/accessD.html?CNAME=bad">bad path</a>
        <a href="/JRADB/accessS.html">missing CNAME</a>
        <a href="?CNAME=seed%2F01">seed duplicate</a>
        <a href="/JRADB/accessS.html?CNAME=official%2F02#contents">fragment duplicate</a>
        <a href="/JRADB/accessS.html?CNAME=official%2F02">duplicate</a>
        """
        self.assertEqual(
            discover_result_urls(html, SEED),
            [
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02",
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F03",
            ],
        )

    def test_strips_fragment_from_seed_and_candidates(self):
        html = '<a href="/JRADB/accessS.html?CNAME=official%2F02#contents">2R</a>'
        self.assertEqual(
            discover_result_urls(html, SEED + "#contents"),
            ["https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02"],
        )

    def test_normalizes_encoded_and_unencoded_cname_slashes(self):
        encoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02#contents"
        unencoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official/02"
        self.assertEqual(canonical_result_url(encoded), canonical_result_url(unencoded))
        html = """
        <a href="/JRADB/accessS.html?CNAME=official/02">unencoded</a>
        <a href="/JRADB/accessS.html?CNAME=official%2F02#contents">encoded fragment</a>
        """
        self.assertEqual(
            discover_result_urls(html, SEED),
            ["https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02"],
        )

    def test_rejects_non_jra_seed(self):
        with self.assertRaises(ValueError):
            discover_result_urls(
                '<a href="/JRADB/accessS.html?CNAME=other">2R</a>',
                "https://example.com/JRADB/accessS.html?CNAME=seed",
            )

    def test_supports_mobile_jra_host_without_cross_host_links(self):
        seed = "https://sp.jra.jp/JRADB/accessS.html?CNAME=seed"
        html = """
        <a href="/JRADB/accessS.html?CNAME=mobile">mobile</a>
        <a href="https://www.jra.go.jp/JRADB/accessS.html?CNAME=pc">pc</a>
        """
        self.assertEqual(
            discover_result_urls(html, seed),
            ["https://sp.jra.jp/JRADB/accessS.html?CNAME=mobile"],
        )

    def test_seed_selection_prefers_newest_distinct_dates(self):
        def item(date, suffix):
            return {"url": f"https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc{date}%2F{suffix}"}
        items = [
            item("20261129", "01"),
            item("20261206", "01"),
            item("20261206", "02"),
            item("20260329", "01"),
            item("20261004", "01"),
        ]
        self.assertEqual(
            [x["url"] for x in select_seed_items(items, 3)],
            [items[1]["url"], items[0]["url"], items[4]["url"]],
        )

    def test_seed_selection_skips_undated_until_dated_seeds_are_exhausted(self):
        dated = {"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc20261206%2F01"}
        undated = {"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=unknown"}
        self.assertEqual(select_seed_items([undated, dated], 2), [dated, undated])

    def test_seed_selection_never_invents_or_rewrites_urls(self):
        source = {"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc20261206%2F01"}
        self.assertEqual(select_seed_items([source], 1), [source])


if __name__ == "__main__":
    unittest.main()
