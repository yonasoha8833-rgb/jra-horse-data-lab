import unittest

from probe_jra_class_gap_host_aliases import probe_class_gap_sources


class JraClassGapHostProbeTests(unittest.TestCase):
    def test_only_reports_class_for_exact_expected_race(self):
        audit = {"races": [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc/01",
            "date": "2026-12-06", "track": "阪神", "race_number": 5,
        }]}
        calls = []
        def fetch(url):
            calls.append(url)
            return "html"
        def parse(_html, *, source_url):
            return [{
                "date": "2026-12-06", "track": "阪神", "race_number": 5,
                "race_class": "3歳以上1勝クラス", "horse_number": 1,
            }]
        report = probe_class_gap_sources(audit, fetch_html=fetch, parse_rows=parse, hosts=("www.jra.go.jp",))
        self.assertEqual(report["results"][0]["status"], "exact_race_verified")
        self.assertEqual(report["results"][0]["race_class_values"], ["3歳以上1勝クラス"])
        self.assertEqual(len(calls), 1)
        self.assertTrue(report["read_only"])
        self.assertFalse(report["data_files_modified"])

    def test_never_reports_class_when_page_identity_differs(self):
        audit = {"races": [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc/01",
            "date": "2026-12-06", "track": "阪神", "race_number": 5,
        }]}
        def parse(_html, *, source_url):
            return [{
                "date": "2026-12-06", "track": "阪神", "race_number": 8,
                "race_class": "2勝クラス",
            }]
        report = probe_class_gap_sources(
            audit, fetch_html=lambda _url: "html", parse_rows=parse,
            hosts=("www.jra.go.jp",),
        )
        self.assertEqual(report["results"][0]["status"], "identity_mismatch_or_no_rows")
        self.assertNotIn("race_class_values", report["results"][0])

    def test_limits_number_of_races_and_uses_only_official_host_variants(self):
        races = [{
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=abc/01",
            "date": f"2026-12-0{i}", "track": "阪神", "race_number": i,
        } for i in range(1, 5)]
        report = probe_class_gap_sources(
            {"races": races}, fetch_html=lambda _url: "html",
            parse_rows=lambda *_args, **_kwargs: [],
            limit=2, hosts=("www.jra.go.jp", "app.jra.jp", "sp.jra.jp"),
        )
        self.assertEqual(report["selected_races"], 2)
        self.assertEqual(len(report["results"]), 6)
        self.assertTrue(all(x["host"] in {"www.jra.go.jp", "app.jra.jp", "sp.jra.jp"} for x in report["results"]))


if __name__ == "__main__":
    unittest.main()
