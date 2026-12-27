import unittest

from audit_pdf_html_coverage import build_coverage_audit


class PdfHtmlCoverageAuditTests(unittest.TestCase):
    def test_separates_catalog_pending_from_not_catalogued_races(self):
        html = [{
            "date": "2026-11-15", "track": "京都", "race_number": 7,
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040720261115%2FD3",
        }]
        catalog = [
            {"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605080420261129%2FCE"},
        ]
        pdf = [
            {"date": "2026-11-15", "track": "京都", "race_number": 7,
             "horse_number": 1, "source_url": "pdf-a"},
            {"date": "2026-11-29", "track": "京都", "race_number": 4,
             "horse_number": 1, "source_url": "pdf-b"},
            {"date": "2026-11-29", "track": "東京", "race_number": 3,
             "horse_number": 1, "source_url": "pdf-c"},
            {"date": "2026-11-29", "track": "東京", "race_number": 3,
             "horse_number": 2, "source_url": "pdf-c"},
        ]

        report = build_coverage_audit(pdf, html, catalog)

        self.assertEqual(report["pdf_races_present_in_html"], 1)
        self.assertEqual(report["pdf_races_missing_from_html"], 2)
        self.assertEqual(report["pdf_runner_rows_missing_from_html"], 3)
        self.assertEqual(report["missing_races_already_in_html_catalog"], 1)
        self.assertEqual(report["runner_rows_in_catalog_present_not_imported"], 1)
        self.assertEqual(report["missing_races_absent_from_html_catalog"], 1)
        self.assertEqual(report["runner_rows_absent_from_html_catalog"], 2)
        self.assertEqual(
            {row["status"] for row in report["missing_races"]},
            {"catalog_present_not_imported", "not_in_html_catalog"},
        )
        self.assertFalse(report["identity_correction_or_filling"])

    def test_resolves_sw_cname_from_app_jra_catalog_url(self):
        html = [{
            "date": "2026-10-25", "track": "京都", "race_number": 6,
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202604090620261025%2F2C",
        }]
        sw_url = "https://app.jra.jp/JRADB/accessS.html?CNAME=sw01sde1008202604090820261025%2F02"
        catalog = [{"url": sw_url}]
        pdf = [{
            "date": "2026-10-25", "track": "京都", "race_number": 8,
            "horse_number": n, "source_url": "pdf-kyoto-8r",
        } for n in range(1, 19)]

        report = build_coverage_audit(pdf, html, catalog)

        self.assertEqual(report["pdf_races_missing_from_html"], 1)
        self.assertEqual(report["missing_races"][0]["status"], "catalog_present_not_imported")
        self.assertEqual(report["missing_races"][0]["html_catalog_urls"], [sw_url])
        self.assertEqual(report["catalog_urls_with_unresolved_track_code"], 0)

    def test_excludes_catalogued_obstacle_races_from_flat_coverage_gap(self):
        html = [{
            "date": "2026-11-15", "track": "京都",
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605070420261128%2F9E",
        }]
        obstacle_url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605070420261128%2F9E"
        catalog = [{"url": obstacle_url}]
        pdf = [{
            "date": "2026-11-28", "track": "京都", "race_number": 4,
            "horse_number": n, "source_url": "pdf-obstacle",
        } for n in range(1, 8)]

        report = build_coverage_audit(
            pdf, html, catalog, skipped_obstacle_urls=[obstacle_url]
        )

        self.assertEqual(report["pdf_races_missing_from_html"], 0)
        self.assertEqual(report["pdf_runner_rows_missing_from_html"], 0)
        self.assertEqual(report["pdf_races_excluded_as_obstacles"], 1)
        self.assertEqual(report["pdf_runner_rows_excluded_as_obstacles"], 7)
        self.assertEqual(
            report["excluded_obstacle_races"][0]["status"],
            "excluded_obstacle_race",
        )

    def test_uses_official_meeting_date_for_ocr_misread_pdf_and_excludes_obstacle(self):
        html = [{
            "date": "2026-01-17", "track": "京都", "race_number": 10,
            "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601061020260117%2F00",
        }]
        pdf = [
            {"date": "2026-01-07", "track": "京都", "race_number": 10,
             "horse_number": n, "source_url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1kyoto6.pdf"}
            for n in range(1, 10)
        ] + [
            {"date": "2026-07-08", "track": "小倉", "race_number": 4,
             "horse_number": n, "distance": 3390,
             "source_url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2kokura7.pdf"}
            for n in range(1, 9)
        ]

        report = build_coverage_audit(pdf, html, [])

        self.assertEqual(report["pdf_races_present_in_html"], 1)
        self.assertEqual(report["pdf_races_missing_from_html"], 0)
        self.assertEqual(report["pdf_runner_rows_missing_from_html"], 0)
        self.assertEqual(report["pdf_races_excluded_as_obstacles"], 1)
        self.assertEqual(report["pdf_runner_rows_excluded_as_obstacles"], 8)
        self.assertEqual(report["excluded_obstacle_races"][0]["date"], "2026-07-18")
        self.assertEqual(report["pdf_audit_date_corrections_only"]["2026-1kyoto6.pdf"], "2026-01-17")

    def test_does_not_resolve_ambiguous_track_codes(self):
        html = [
            {"date": "2026-11-15", "track": "京都",
             "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040720261115%2FD3"},
            {"date": "2026-11-22", "track": "阪神",
             "source_url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605060720261122%2FDC"},
        ]
        catalog = [{"url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605080420261129%2FCE"}]
        report = build_coverage_audit([], html, catalog)
        self.assertEqual(report["catalog_urls_with_unresolved_track_code"], 1)
        self.assertNotIn("1008", report["track_code_mapping"])

    def test_resolves_sapporo_and_hakodate_catalog_codes_without_imported_rows(self):
        sapporo_url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1001202601050120260808%2F60"
        hakodate_url = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1002202601050120260809%2F90"
        catalog = [{"url": sapporo_url}, {"url": hakodate_url}]
        pdf = [
            {"date": "2026-08-08", "track": "札幌", "race_number": 1,
             "horse_number": 1, "source_url": "pdf-sapporo"},
            {"date": "2026-08-09", "track": "函館", "race_number": 1,
             "horse_number": 1, "source_url": "pdf-hakodate"},
        ]

        report = build_coverage_audit(pdf, [], catalog)

        self.assertEqual(report["catalog_urls_with_unresolved_track_code"], 0)
        self.assertEqual(report["track_code_mapping"]["1001"], "札幌")
        self.assertEqual(report["track_code_mapping"]["1002"], "函館")
        self.assertEqual(report["missing_races_already_in_html_catalog"], 2)
        self.assertEqual(
            {row["status"] for row in report["missing_races"]},
            {"catalog_present_not_imported"},
        )


if __name__ == "__main__":
    unittest.main()
