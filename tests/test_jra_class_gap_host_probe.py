import unittest
from urllib.parse import parse_qs, urlsplit

from probe_jra_class_gap_host_aliases import (
    official_host_variant,
    probe_class_gap_sources,
)


class JraClassGapHostProbeTests(unittest.TestCase):
    def test_app_and_sp_aliases_switch_pw_cname_to_sw(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2FB6"
        for host in ("app.jra.jp", "sp.jra.jp"):
            url = official_host_variant(source, host)
            parsed = urlsplit(url)
            cname = parse_qs(parsed.query)["CNAME"][0]
            self.assertEqual(parsed.hostname, host)
            self.assertTrue(cname.startswith("sw01"))
            self.assertIn("20260117", cname)

    def test_www_alias_switches_sw_cname_to_pw(self):
        source = "https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202601061020260117%2FB6"
        url = official_host_variant(source, "www.jra.go.jp")
        self.assertEqual(parse_qs(urlsplit(url).query)["CNAME"][0][:4], "pw01")

    def test_rejects_unapproved_hosts(self):
        with self.assertRaises(ValueError):
            official_host_variant("https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01x", "example.com")

    def test_only_reports_class_for_exact_expected_race(self):
        audit = {"races": [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2FB6",
            "date": "2026-01-17", "track": "京都", "race_number": 10,
        }]}
        calls = []
        def fetch(url):
            calls.append(url)
            return "html"
        def parse(_html, *, source_url):
            return [{
                "date": "2026-01-17", "track": "京都", "race_number": 10,
                "race_class": "4歳以上2勝クラス", "horse_number": 1,
            }]
        report = probe_class_gap_sources(
            audit, fetch_html=fetch, parse_rows=parse, hosts=("app.jra.jp",)
        )
        self.assertEqual(report["results"][0]["status"], "exact_race_verified")
        self.assertEqual(report["results"][0]["race_class_values"], ["4歳以上2勝クラス"])
        self.assertIn("CNAME=sw01", calls[0])
        self.assertTrue(report["read_only"])
        self.assertFalse(report["data_files_modified"])

    def test_never_reports_class_when_page_identity_differs(self):
        audit = {"races": [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2FB6",
            "date": "2026-01-17", "track": "京都", "race_number": 10,
        }]}
        def parse(_html, *, source_url):
            return [{
                "date": "2026-01-17", "track": "京都", "race_number": 8,
                "race_class": "2勝クラス",
            }]
        report = probe_class_gap_sources(
            audit, fetch_html=lambda _url: "html", parse_rows=parse,
            hosts=("app.jra.jp",),
        )
        self.assertEqual(report["results"][0]["status"], "identity_mismatch_or_no_rows")
        self.assertNotIn("race_class_values", report["results"][0])

    def test_supports_full_audit_batch_of_44_races(self):
        races = [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2FB6",
            "date": f"2026-12-{i:02d}", "track": "阪神", "race_number": i,
        } for i in range(1, 45)]
        report = probe_class_gap_sources(
            {"races": races}, fetch_html=lambda _url: "html",
            parse_rows=lambda *_args, **_kwargs: [],
            limit=44, hosts=("www.jra.go.jp",),
        )
        self.assertEqual(report["selected_races"], 44)
        self.assertEqual(len(report["results"]), 44)
    def test_limits_number_of_races_and_uses_only_official_host_variants(self):
        races = [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2FB6",
            "date": f"2026-12-0{i}", "track": "阪神", "race_number": i,
        } for i in range(1, 5)]
        report = probe_class_gap_sources(
            {"races": races}, fetch_html=lambda _url: "html",
            parse_rows=lambda *_args, **_kwargs: [],
            limit=2, hosts=("www.jra.go.jp", "app.jra.jp", "sp.jra.jp"),
        )
        self.assertEqual(report["selected_races"], 2)
        self.assertEqual(len(report["results"]), 6)
        self.assertTrue(all(
            urlsplit(item["probe_url"]).hostname in {"www.jra.go.jp", "app.jra.jp", "sp.jra.jp"}
            for item in report["results"]
        ))


if __name__ == "__main__":
    unittest.main()
