import unittest

from jra_html_catalog_discovery import canonical_result_url, discover_result_urls
from discover_jra_html_catalog import normalize_discovery_label, select_seed_items


SEED = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040720261115%2FD3"


class JraHtmlCatalogDiscoveryTests(unittest.TestCase):
    def test_discovers_only_same_host_official_result_pages(self):
        html = """
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2">2R</a>
        <a href="https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040320261115%2FA3">3R</a>
        <a href="https://example.com/JRADB/accessS.html?CNAME=bad">bad host</a>
        <a href="http://www.jra.go.jp/JRADB/accessS.html?CNAME=bad">bad scheme</a>
        <a href="/JRADB/accessD.html?CNAME=bad">bad path</a>
        <a href="/JRADB/accessS.html">missing CNAME</a>
        <a href="?CNAME=seed%2F01">seed duplicate</a>
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2#contents">fragment duplicate</a>
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2">duplicate</a>
        """
        self.assertEqual(
            discover_result_urls(html, SEED),
            [
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2",
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040320261115%2FA3",
            ],
        )

    def test_discovers_official_result_urls_inside_onclick_attributes(self):
        html = """
        <div onclick="location.href='/JRADB/accessS.html?CNAME=pw01sde1008202605040420261115%2FA4';">4R</div>
        <button onclick="openResult('https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040520261115%2FA5')">5R</button>
        <div onclick="location.href='https://example.com/JRADB/accessS.html?CNAME=bad';">bad host</div>
        <div onclick="location.href='http://www.jra.go.jp/JRADB/accessS.html?CNAME=bad';">bad scheme</div>
        """
        self.assertEqual(
            discover_result_urls(html, SEED),
            [
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040420261115%2FA4",
                "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040520261115%2FA5",
            ],
        )

    def test_strips_fragment_from_seed_and_candidates(self):
        html = '<a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2#contents">2R</a>'
        self.assertEqual(
            discover_result_urls(html, SEED + "#contents"),
            ["https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2"],
        )

    def test_normalizes_encoded_and_unencoded_cname_slashes(self):
        encoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2#contents"
        unencoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115/A2"
        self.assertEqual(canonical_result_url(encoded), canonical_result_url(unencoded))
        html = """
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115/A2">unencoded</a>
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2#contents">encoded fragment</a>
        """
        self.assertEqual(
            discover_result_urls(html, SEED),
            ["https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2"],
        )


    def test_supports_app_jra_host_and_sw_cname(self):
        seed = "https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202604090820261025%2F02"
        html = '<a href="/JRADB/accessS.html?CNAME=sw01sde1008202604090920261025%2F03">3R</a>'
        self.assertEqual(
            discover_result_urls(html, seed),
            ["https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202604090920261025%2F03"],
        )

    def test_rejects_official_non_result_cname_types(self):
        html = '<a href="/JRADB/accessS.html?CNAME=pw2fsrp1006202602050920260314%2F35">裁決レポート</a>'
        self.assertEqual(discover_result_urls(html, SEED), [])

    def test_rejects_non_jra_seed(self):
        with self.assertRaises(ValueError):
            discover_result_urls(
                '<a href="/JRADB/accessS.html?CNAME=other">2R</a>',
                "https://example.com/JRADB/accessS.html?CNAME=seed",
            )

    def test_supports_mobile_jra_host_without_cross_host_links(self):
        seed = "https://sp.jra.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040720261115%2FD3"
        html = """
        <a href="/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2">mobile</a>
        <a href="https://www.jra.go.jp/JRADB/accessS.html?CNAME=pc">pc</a>
        """
        self.assertEqual(
            discover_result_urls(html, seed),
            ["https://sp.jra.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040220261115%2FA2"],
        )

    @staticmethod
    def item(date, suffix="01"):
        return {"url": f"https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc{date}%2F{suffix}"}

    def test_normalizes_seed_race_labels_to_provenance_only(self):
        old = "JRA official result page discovered from 2026-01-17 京都 2R（3歳未勝利）"
        self.assertEqual(normalize_discovery_label(old), "JRA official result page discovered via verified sibling links (race metadata not asserted)")

    def test_preserves_explicit_race_labels(self):
        label = "2026-03-29 中京 11R（高松宮記念・JRA公式結果ページ）"
        self.assertEqual(normalize_discovery_label(label), label)

    def test_seed_selection_spreads_across_oldest_and_newest_dates(self):
        items = [self.item(f"202601{day:02d}") for day in range(1, 11)]
        selected = select_seed_items(items, 5)
        self.assertEqual(
            [x["url"] for x in selected],
            [items[i]["url"] for i in (0, 2, 5, 7, 9)],
        )

    def test_seed_selection_targets_dates_near_missing_races_first(self):
        items = [
            self.item("20260101"),
            self.item("20260110"),
            self.item("20260120"),
            self.item("20260220"),
            self.item("20260320"),
        ]
        selected = select_seed_items(
            items, 2, ["2026-01-12", "2026-01-13", "2026-02-21"]
        )
        self.assertEqual(
            [x["url"] for x in selected],
            [items[1]["url"], items[3]["url"]],
        )

    def test_seed_selection_uses_last_item_for_duplicate_date(self):
        first = self.item("20260101", "01")
        last = self.item("20260101", "02")
        newer = self.item("20261201")
        self.assertEqual(select_seed_items([first, last, newer], 2), [last, newer])

    def test_seed_selection_skips_undated_until_dated_seeds_are_exhausted(self):
        dated = self.item("20261206")
        undated = {"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=unknown"}
        self.assertEqual(select_seed_items([undated, dated], 2), [dated, undated])

    def test_seed_selection_never_invents_or_rewrites_urls(self):
        source = self.item("20261206")
        self.assertEqual(select_seed_items([source], 1), [source])


if __name__ == "__main__":
    unittest.main()
