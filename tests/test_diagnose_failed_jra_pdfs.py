import unittest

from scripts.diagnose_failed_jra_pdfs import PER_SOURCE_TIMEOUT_SECONDS, select_failed_sources


class FailedJraPdfDiagnosticsTests(unittest.TestCase):
    def test_selects_latest_retryable_pdf_per_venue(self):
        payload = {"import_failures": [
            {"url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-1tokyo1.pdf",
             "error": "No runner rows recognized; source remains eligible for retry",
             "last_attempt_utc": "2026-11-01T00:00:00Z"},
            {"url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2tokyo1.pdf",
             "error": "No runner rows recognized; source remains eligible for retry",
             "last_attempt_utc": "2026-12-01T00:00:00Z"},
            {"url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2kyoto1.pdf",
             "error": "No runner rows recognized; source remains eligible for retry",
             "last_attempt_utc": "2026-11-20T00:00:00Z"},
            {"url": "https://www.jra.go.jp/datafile/seiseki/report/2026/2026-2fukushima1.pdf",
             "error": "HTTPError: HTTP Error 403: Forbidden",
             "last_attempt_utc": "2026-12-02T00:00:00Z"},
            {"url": "https://example.com/2026-2sapporo1.pdf",
             "error": "No runner rows recognized; source remains eligible for retry",
             "last_attempt_utc": "2026-12-03T00:00:00Z"},
        ]}
        selected = select_failed_sources(payload, 10)
        self.assertEqual([row["venue"] for row in selected], ["東京", "京都"])
        self.assertTrue(selected[0]["url"].endswith("2026-2tokyo1.pdf"))
        self.assertEqual(selected[0]["last_attempt_utc"], "2026-12-01T00:00:00Z")

    def test_source_timeout_covers_observed_eight_panel_run_with_headroom(self):
        self.assertEqual(PER_SOURCE_TIMEOUT_SECONDS, 600)

    def test_limit_is_bounded(self):
        with self.assertRaises(ValueError):
            select_failed_sources({}, 11)


if __name__ == "__main__":
    unittest.main()
