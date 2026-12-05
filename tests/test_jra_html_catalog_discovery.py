import unittest

from jra_html_catalog_discovery import canonical_result_url, discover_result_urls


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


if __name__ == "__main__":
    unittest.main()
