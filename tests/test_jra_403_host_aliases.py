import unittest
from unittest.mock import patch

from probe_jra_403_host_aliases import probe_403_sources


class ProbeJra403HostAliasesTests(unittest.TestCase):
    def test_probes_only_exact_catalog_identity_and_accepts_complete_matching_table(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020620261206%2F60"
        data = {
            "import_failures": [{
                "url": source, "error": "HTTPError: HTTP Error 403: Forbidden"
            }],
            "records": [{
                "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020620261205%2F01",
                "track": "阪神",
            }],
        }
        catalog = {"items": [{
            "url": source, "label": "2026-12-06 阪神 6R（2歳新馬）"
        }]}
        rows = [
            {"date": "2026-12-06", "track": "阪神", "race_number": 6,
             "horse_number": 1, "horse_name": "テストA", "field_size": 2,
             "race_validation_warnings": []},
            {"date": "2026-12-06", "track": "阪神", "race_number": 6,
             "horse_number": 2, "horse_name": "テストB", "field_size": 2,
             "race_validation_warnings": []},
        ]
        def fetch(url):
            self.assertTrue("app.jra.jp" in url or "sp.jra.jp" in url)
            self.assertIn("CNAME=sw01", url)
            return "mock html"
        report = probe_403_sources(
            data, catalog, fetch_html=fetch,
            parse_rows=lambda html, source_url: rows, limit=1,
        )
        self.assertEqual(report["eligible_sources"], 1)
        self.assertEqual(report["verified_variants"], 2)
        self.assertTrue(all(x["complete_table_verified"] for x in report["results"]))

    def test_skips_403_without_exact_race_label_and_never_probes_other_errors(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01"
        data = {"import_failures": [
            {"url": source, "error": "HTTP Error 403"},
            {"url": source, "error": "timeout"},
        ]}
        report = probe_403_sources(
            data, {"items": [{"url": source, "label": "JRA result page"}]},
            fetch_html=lambda url: self.fail("must not fetch"),
            limit=1,
        )
        self.assertEqual(report["eligible_sources"], 0)
        self.assertEqual(report["skipped_without_exact_catalog_identity"], 1)
        self.assertEqual(report["results"], [])

    def test_rejects_identity_mismatch(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01"
        data = {
            "import_failures": [{"url": source, "error": "HTTP Error 403"}],
            "records": [{
                "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020620261205%2F01",
                "track": "阪神",
            }],
        }
        catalog = {"items": [{"url": source, "label": "JRA result page"}]}
        rows = [{
            "date": "2026-12-06", "track": "阪神", "race_number": 7,
            "horse_number": 1, "horse_name": "別レース", "field_size": 1,
            "race_validation_warnings": [],
        }]
        report = probe_403_sources(
            data, catalog, fetch_html=lambda url: "html",
            parse_rows=lambda html, source_url: rows, limit=1,
        )
        self.assertEqual(report["verified_variants"], 0)
        self.assertTrue(all(x["status"] == "rejected" for x in report["results"]))


if __name__ == "__main__":
    unittest.main()
