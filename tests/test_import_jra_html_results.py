import unittest
from unittest.mock import patch

from import_jra_html_results import (
    _canonical_url,
    apply_verified_catalog_class,
    apply_catalog_classes_to_existing_records,
    prioritize_catalog_items,
    _is_permanent_jra_parameter_error,
    _is_recent_http_403_failure,
    _should_skip_recent_403,
    is_obstacle_race,
    compare_sources,
    deduplicate_runner_rows,
    validate_complete_races,
    refresh_missing_class_rows,
    refresh_malformed_compact_runner_sources,
)


def runner(**overrides):
    row = {
        "date": "2026-11-15", "track": "京都", "race_number": 7,
        "horse_number": 6, "horse_name": "テストホース",
        "field_size": 2, "race_validation_warnings": [],
    }
    row.update(overrides)
    return row


class ImportJraHtmlResultsTests(unittest.TestCase):
    def test_recent_http_403_failure_is_cooled_down_for_30_days(self):
        now = __import__("datetime").datetime(2026, 12, 19, tzinfo=__import__("datetime").timezone.utc)
        failure = {
            "error": "HTTPError: HTTP Error 403: Forbidden",
            "last_attempt_utc": "2026-12-18T22:39:26+00:00",
        }
        self.assertTrue(_is_recent_http_403_failure(failure, now=now))
        self.assertFalse(_is_recent_http_403_failure(failure, now=now + __import__("datetime").timedelta(days=30)))
        self.assertFalse(_is_recent_http_403_failure({
            "error": "ValueError: parameter error",
            "last_attempt_utc": "2026-12-18T22:39:26+00:00",
        }, now=now))

    def test_live_verified_jra_urls_bypass_recent_403_cooldown_only_for_exact_urls(self):
        failure = {
            "error": "HTTPError: HTTP Error 403: Forbidden",
            "last_attempt_utc": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
        }
        newly_verified = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1005202602021120260426%2F00"
        self.assertFalse(_should_skip_recent_403(newly_verified, failure))
        self.assertEqual(len(__import__("import_jra_html_results").LIVE_VERIFIED_RETRY_URLS), 49)
        verified = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1007202601060820260329%2F8C"
        unverified = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=unverified%2F01"
        self.assertFalse(_should_skip_recent_403(verified, failure))
        probed = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605020620261206%2F60"
        self.assertFalse(_should_skip_recent_403(probed, failure))
        self.assertTrue(_should_skip_recent_403(unverified, failure))

    def test_catalog_import_priority_prefers_newest_race_date(self):
        older = {"label": "2026-11-29 京都 4R", "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=old"}
        newer = {"label": "2026-12-06 中京 2R", "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=new"}
        undated = {"label": "undated", "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=unknown"}
        self.assertEqual(prioritize_catalog_items([older, newer, undated]), [newer, older, undated])

    def test_catalog_import_priority_puts_missing_pdf_races_before_newer_pages(self):
        older_gap = {
            "label": "2026-01-12 京都 6R（JRA公式結果検索で照合済み）",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202601050620260112%2F7E",
        }
        newer_page = {
            "label": "2026-12-20 阪神 10R",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202605091020261220%2F01",
        }
        other_gap = {
            "label": "2026-03-14 阪神 12R（JRA公式結果検索で照合済み）",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1009202601071220260314%2FBD",
        }
        priorities = {
            ("2026-01-12", "京都", 6),
            ("2026-03-14", "阪神", 12),
        }
        prioritized = prioritize_catalog_items(
            [newer_page, older_gap, other_gap],
            priority_race_keys=priorities,
        )
        self.assertEqual(prioritized[:2], [other_gap, older_gap])
        self.assertEqual(prioritized[2:], [newer_page])

    def test_exact_audit_source_urls_take_priority_without_inferred_race_metadata(self):
        gap = {
            "label": "JRA official result page discovered via verified sibling links",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=gap%2F01#result",
        }
        newer = {
            "label": "2026-12-20 阪神 10R",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=newer",
        }
        prioritized = prioritize_catalog_items(
            [newer, gap],
            priority_urls={"https://www.jra.go.jp/JRADB/accessS.html?CNAME=gap/01"},
        )
        self.assertEqual(prioritized, [gap, newer])

    def test_catalog_import_priority_uses_actual_cname_race_date_over_seed_label(self):
        older_seed_label = {
            "label": "JRA official result page discovered from 2026-11-15 京都 7R",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605040720261129%2FA3",
        }
        newer_seed_label = {
            "label": "JRA official result page discovered from 2026-11-22 京都 7R",
            "url": "https://www.jra.go.jp/JRADB/accessS.html?CNAME=pw01sde1008202605060720261206%2FDC",
        }
        self.assertEqual(
            prioritize_catalog_items([newer_seed_label, older_seed_label]),
            [newer_seed_label, older_seed_label],
        )

    def test_fills_missing_class_from_verified_external_catalog_with_provenance(self):
        rows = [runner(date="2026-11-28", track="東京", race_number=4, race_class=None)]
        evidence = "https://race.netkeiba.com/race/result.html?mode=result&race_id=202605050704"
        item = {
            "label": "2026-11-28 東京 4R（2歳新馬・外部照合）",
            "class_source_name": "netkeiba",
            "class_source_url": evidence,
        }
        self.assertTrue(apply_verified_catalog_class(item, rows))
        self.assertEqual(rows[0]["race_class"], "2歳新馬")
        self.assertEqual(rows[0]["race_class_source"], "verified_external_source")
        self.assertEqual(rows[0]["race_class_source_name"], "netkeiba")
        self.assertEqual(rows[0]["race_class_source_url"], evidence)

    def test_rejects_external_class_evidence_from_unapproved_host(self):
        rows = [runner(date="2026-11-28", track="東京", race_number=4, race_class=None)]
        item = {
            "label": "2026-11-28 東京 4R（2歳新馬）",
            "class_source_name": "netkeiba",
            "class_source_url": "https://example.com/race",
        }
        self.assertFalse(apply_verified_catalog_class(item, rows))
        self.assertIsNone(rows[0]["race_class"])

    def test_fills_missing_class_only_for_exact_catalog_race_identity(self):
        rows = [runner(date="2026-12-06", track="阪神", race_number=9, race_class=None)]
        item = {"label": "2026-12-06 阪神 9R（3歳以上2勝クラス・芝1800m）"}
        self.assertTrue(apply_verified_catalog_class(item, rows))
        self.assertEqual(rows[0]["race_class"], "3歳以上2勝クラス")
        self.assertEqual(rows[0]["race_class_source"], "verified_catalog_label")

    def test_fills_missing_open_class_from_exact_catalog_race_identity(self):
        cases = [
            ("2026-01-17", "京都", 10, "3歳 オープン"),
            ("2026-03-29", "中京", 11, "4歳以上 オープン"),
            ("2026-04-26", "東京", 10, "4歳以上 オープン"),
        ]
        for date, track, race_number, race_class in cases:
            with self.subTest(date=date, track=track, race_number=race_number):
                rows = [runner(date=date, track=track, race_number=race_number, race_class=None)]
                item = {
                    "label": f"{date} {track} {race_number}R（{race_class}・JRA公式結果ページ）"
                }
                self.assertTrue(apply_verified_catalog_class(item, rows))
                self.assertEqual(rows[0]["race_class"], race_class)
                self.assertEqual(rows[0]["race_class_source"], "verified_catalog_label")

    def test_fills_missing_newcomer_class_from_exact_catalog_race_identity(self):
        rows = [runner(date="2026-12-06", track="中山", race_number=5, race_class=None)]
        item = {"label": "2026-12-06 中山 5R（2歳 新馬・芝1200m）"}
        self.assertTrue(apply_verified_catalog_class(item, rows))
        self.assertEqual(rows[0]["race_class"], "2歳 新馬")
        self.assertEqual(rows[0]["race_class_source"], "verified_catalog_label")

    def test_fills_missing_maiden_class_with_optional_age_spacing(self):
        rows = [runner(date="2026-12-06", track="東京", race_number=3, race_class=None)]
        item = {"label": "2026-12-06 東京 3R（3歳 未勝利・ダート1600m）"}
        self.assertTrue(apply_verified_catalog_class(item, rows))
        self.assertEqual(rows[0]["race_class"], "3歳 未勝利")

    def test_backfills_existing_records_without_refetching_source(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F09"
        rows = [
            runner(date="2026-12-06", track="阪神", race_number=9,
                   horse_number=1, race_class=None, source_url=source),
            runner(date="2026-12-06", track="阪神", race_number=9,
                   horse_number=2, race_class="", source_url=source),
        ]
        items = [{
            "url": source,
            "label": "2026-12-06 阪神 9R（3歳以上2勝クラス・芝1800m）",
        }]
        changed = apply_catalog_classes_to_existing_records(items, rows)
        self.assertEqual(changed, 2)
        self.assertEqual({row["race_class"] for row in rows}, {"3歳以上2勝クラス"})
        self.assertEqual(
            {row["race_class_source"] for row in rows},
            {"verified_catalog_label"},
        )

    def test_existing_record_backfill_never_overwrites_conflicting_class(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F09"
        rows = [
            runner(date="2026-12-06", track="阪神", race_number=9,
                   race_class="3歳以上1勝クラス", source_url=source),
        ]
        items = [{
            "url": source,
            "label": "2026-12-06 阪神 9R（3歳以上2勝クラス・芝1800m）",
        }]
        changed = apply_catalog_classes_to_existing_records(items, rows)
        self.assertEqual(changed, 0)
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")
        self.assertNotIn("race_class_source", rows[0])

    def test_does_not_apply_catalog_class_to_mismatched_race(self):
        rows = [runner(date="2026-12-06", track="阪神", race_number=8, race_class=None)]
        item = {"label": "2026-12-06 阪神 9R（3歳以上2勝クラス・芝1800m）"}
        self.assertFalse(apply_verified_catalog_class(item, rows))
        self.assertIsNone(rows[0]["race_class"])

    def test_does_not_overwrite_conflicting_parser_class(self):
        rows = [runner(date="2026-12-06", track="阪神", race_number=9, race_class="3歳以上1勝クラス")]
        item = {"label": "2026-12-06 阪神 9R（3歳以上2勝クラス・芝1800m）"}
        self.assertFalse(apply_verified_catalog_class(item, rows))
        self.assertEqual(rows[0]["race_class"], "3歳以上1勝クラス")

    def test_canonical_url_normalizes_cname_slash_encoding_and_fragment(self):
        encoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02#contents"
        unencoded = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official/02"
        self.assertEqual(_canonical_url(encoded), _canonical_url(unencoded))
        self.assertEqual(_canonical_url(encoded),
                         "https://www.jra.go.jp/JRADB/accessS.html?CNAME=official%2F02")

    def test_explicit_jra_parameter_error_is_not_retried(self):
        self.assertTrue(
            _is_permanent_jra_parameter_error(
                "ValueError: html_chars=53489; title='パラメータエラー JRA'; tables=0"
            )
        )

    def test_transient_or_unrecognized_page_errors_remain_retryable(self):
        self.assertFalse(
            _is_permanent_jra_parameter_error(
                "ValueError: No official runner table recognized; title='アクセス案内'"
            )
        )
        self.assertFalse(_is_permanent_jra_parameter_error("TimeoutError: timed out"))

    def test_excludes_obstacle_races_but_keeps_flat_races(self):
        self.assertTrue(is_obstacle_race([runner(surface="障害")]))
        self.assertTrue(is_obstacle_race([runner(race_class="障害3歳以上未勝利")]))
        self.assertFalse(is_obstacle_race([runner(surface="芝")]))
        self.assertFalse(is_obstacle_race([runner(surface="ダート")]))

    def test_accepts_only_complete_warning_free_race_table(self):
        rows = [
            runner(horse_number=1, field_size=2),
            runner(horse_number=2, field_size=2),
        ]
        accepted, rejected = validate_complete_races(rows)
        self.assertEqual(accepted, rows)
        self.assertEqual(rejected, [])

    def test_rejects_entire_race_when_field_is_incomplete(self):
        rows = [
            runner(horse_number=1, field_size=None),
            runner(horse_number=2, field_size=None),
        ]
        accepted, rejected = validate_complete_races(rows)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)

    def test_rejects_duplicate_horse_numbers_without_guessing(self):
        rows = [
            runner(horse_number=1, field_size=2),
            runner(horse_number=1, field_size=2),
        ]
        accepted, rejected = validate_complete_races(rows)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)

    def test_rejects_entire_race_with_impossible_finish_time(self):
        rows = [
            runner(horse_number=1, field_size=2, finish=1,
                   finish_time="23:39.0", finish_time_seconds=1419.0),
            runner(horse_number=2, field_size=2, finish=2,
                   finish_time="1:40.0", finish_time_seconds=100.0),
        ]
        accepted, rejected = validate_complete_races(rows)
        self.assertEqual(accepted, [])
        self.assertEqual(len(rejected), 1)

    def test_allows_non_finish_status_without_a_finish_time(self):
        rows = [
            runner(horse_number=1, field_size=2, finish=1,
                   finish_time="1:40.0", finish_time_seconds=100.0),
            runner(horse_number=2, field_size=2, finish=None,
                   result_status="競走中止", finish_time=None,
                   finish_time_seconds=None),
        ]
        accepted, rejected = validate_complete_races(rows)
        self.assertEqual(accepted, rows)
        self.assertEqual(rejected, [])

    def test_matches_only_exact_race_and_horse_identity(self):
        html = [runner()]
        pdf = [runner()]
        result = compare_sources(html, pdf)
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["conflict_count"], 0)
        self.assertFalse(result["automatic_merge_performed"])

    def test_reports_race_coverage_separately_when_sources_have_no_overlap(self):
        html = [runner(date="2026-11-15", track="京都", race_number=7)]
        pdf = [runner(date="2026-11-28", track="京都", race_number=4)]
        result = compare_sources(html, pdf)
        self.assertEqual(result["html_race_count"], 1)
        self.assertEqual(result["pdf_race_count"], 1)
        self.assertEqual(result["shared_race_count"], 0)
        self.assertEqual(result["matched_count"], 0)
        self.assertEqual(result["shared_races"], [])
        self.assertEqual(result["html_only_race_count"], 1)
        self.assertEqual(result["pdf_only_race_count"], 1)
        self.assertEqual(result["html_only_races"], [
            {"date": "2026-11-15", "track": "京都", "race_number": 7}
        ])
        self.assertEqual(result["pdf_only_races"], [
            {"date": "2026-11-28", "track": "京都", "race_number": 4}
        ])
        self.assertFalse(result["automatic_merge_performed"])

    def test_reports_shared_race_even_when_runner_identity_does_not_match(self):
        html = [runner(horse_number=6)]
        pdf = [runner(horse_number=7)]
        result = compare_sources(html, pdf)
        self.assertEqual(result["shared_race_count"], 1)
        self.assertEqual(result["matched_count"], 0)
        self.assertEqual(result["html_only_count"], 1)
        self.assertEqual(result["pdf_only_count"], 1)

    def test_horse_name_disagreement_is_reported_not_merged(self):
        html = [runner()]
        pdf = [runner(horse_name="別の馬名")]
        result = compare_sources(html, pdf)
        self.assertEqual(result["matched_count"], 0)
        self.assertEqual(result["conflict_count"], 1)
        self.assertEqual(result["conflicts"][0]["reason"], "horse_name_mismatch")
        self.assertFalse(result["automatic_merge_performed"])

    def test_reports_field_level_conflicts_for_exactly_matched_horses(self):
        html = [runner(finish=1, finish_time_seconds=94.4, individual_last3f=34.2)]
        pdf = [runner(finish=2, finish_time_seconds=94.5, individual_last3f=34.4)]
        result = compare_sources(html, pdf)
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["field_conflict_count"], 3)
        self.assertEqual(
            {item["field"] for item in result["field_conflicts"]},
            {"finish", "finish_time_seconds", "individual_last3f"},
        )
        self.assertEqual(result["compared_field_count"], 3)
        self.assertFalse(result["automatic_merge_performed"])

    def test_missing_source_values_are_not_treated_as_agreement(self):
        html = [runner(finish=1, finish_time_seconds=None, individual_last3f=34.2)]
        pdf = [runner(finish=1, finish_time_seconds=94.4, individual_last3f=None)]
        result = compare_sources(html, pdf)
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(result["field_conflict_count"], 0)
        self.assertEqual(result["missing_field_pair_count"], 8)

    def test_missing_pdf_race_metadata_does_not_fuzzy_match(self):
        html = [runner()]
        pdf = [runner(date=None, track=None, race_number=None)]
        result = compare_sources(html, pdf)
        self.assertEqual(result["matched_count"], 0)
        self.assertEqual(result["html_only_count"], 1)


    def test_deduplicates_matching_runners_across_sources_and_keeps_provenance(self):
        first = runner(source_url="https://www.jra.go.jp/first", race_class="3歳以上2勝クラス")
        second = runner(source_url="https://www.jra.go.jp/second", race_class=None)
        rows = deduplicate_runner_rows([first, second])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["race_class"], "3歳以上2勝クラス")
        self.assertEqual(rows[0]["source_urls"], [
            "https://www.jra.go.jp/first", "https://www.jra.go.jp/second"
        ])

    def test_quarantines_conflicting_race_class_and_preserves_sources(self):
        first = runner(
            source_url="https://www.jra.go.jp/first",
            race_class="3歳以上2勝クラス",
            race_class_source="verified_catalog_label",
        )
        second = runner(
            source_url="https://www.jra.go.jp/second",
            race_class="3歳以上1勝クラス",
        )
        rows = deduplicate_runner_rows([first, second])
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["race_class"])
        self.assertNotIn("race_class_source", rows[0])
        self.assertEqual(
            rows[0]["race_class_conflicts"],
            [
                {"value": "3歳以上2勝クラス", "source_url": "https://www.jra.go.jp/first"},
                {"value": "3歳以上1勝クラス", "source_url": "https://www.jra.go.jp/second"},
            ],
        )
        self.assertEqual(rows[0]["source_urls"], [
            "https://www.jra.go.jp/first", "https://www.jra.go.jp/second"
        ])

    def test_quarantines_conflicting_profile_ids_without_dropping_valid_runner(self):
        first = runner(
            source_url="https://www.jra.go.jp/first",
            horse_profile_id="profile-111",
        )
        second = runner(
            source_url="https://www.jra.go.jp/second",
            horse_profile_id="profile-222",
        )
        rows = deduplicate_runner_rows([first, second])
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["horse_profile_id"])
        self.assertEqual(
            rows[0]["horse_profile_id_conflicts"],
            [
                {"value": "profile-111", "source_url": "https://www.jra.go.jp/first"},
                {"value": "profile-222", "source_url": "https://www.jra.go.jp/second"},
            ],
        )
        self.assertEqual(rows[0]["source_urls"], [
            "https://www.jra.go.jp/first", "https://www.jra.go.jp/second"
        ])

    def test_quarantines_conflicting_trainers_without_dropping_valid_runner(self):
        first = runner(source_url="https://www.jra.go.jp/first", trainer="調教師A")
        second = runner(source_url="https://www.jra.go.jp/second", trainer="調教師B")
        rows = deduplicate_runner_rows([first, second])
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["trainer"])
        self.assertEqual(
            rows[0]["trainer_conflicts"],
            [
                {"value": "調教師A", "source_url": "https://www.jra.go.jp/first"},
                {"value": "調教師B", "source_url": "https://www.jra.go.jp/second"},
            ],
        )
        self.assertEqual(rows[0]["source_urls"], [
            "https://www.jra.go.jp/first", "https://www.jra.go.jp/second"
        ])

    def test_rejects_conflicting_cross_source_runner_values(self):
        first = runner(source_url="https://www.jra.go.jp/first", finish=1)
        second = runner(source_url="https://www.jra.go.jp/second", finish=2)
        with self.assertRaisesRegex(ValueError, "finish conflict"):
            deduplicate_runner_rows([first, second])



    def test_refreshes_malformed_compact_source_only_after_exact_official_identity_match(self):
        source = "https://app.jra.jp/JRADB/accessS.html?CNAME=official%2F08"
        old = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=3,
                   horse_name="ルージュスプリヤ1番人気牝3/444kg(-2)C.ルメール(55.0)斉藤崇史(栗東)1:07.3/34.4",
                   source_url=source, field_size=1),
        ]
        fresh = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=3,
                   horse_name="ルージュスプリヤ", source_url=source, field_size=1,
                   sex="牝", age=3, body_weight=444, body_weight_change=-2,
                   jockey="C.ルメール", weight_carried=55.0, trainer="斉藤崇史",
                   finish_time="1:07.3", finish_time_seconds=67.3,
                   individual_last3f=34.4, popularity=1),
        ]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_malformed_compact_runner_sources(
                old, fetch_html=lambda url: "<html>official</html>"
            )
        self.assertEqual(result["refreshed_sources"], 1)
        self.assertEqual(result["refreshed_rows"], 1)
        self.assertEqual(old[0]["horse_name"], "ルージュスプリヤ")
        self.assertEqual(old[0]["body_weight"], 444)

    def test_does_not_replace_malformed_source_when_horse_numbers_change(self):
        source = "https://app.jra.jp/JRADB/accessS.html?CNAME=official%2F08"
        old = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=3,
                   horse_name="ルージュスプリヤ1番人気", source_url=source, field_size=1),
        ]
        fresh = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=4,
                   horse_name="ルージュスプリヤ", source_url=source, field_size=1),
        ]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_malformed_compact_runner_sources(
                old, fetch_html=lambda url: "<html>official</html>"
            )
        self.assertEqual(result["refreshed_sources"], 0)
        self.assertEqual(old[0]["horse_number"], 3)
        self.assertIn("exact race and horse-number identity", result["failures"][0]["error"])

    def test_refreshes_known_blinker_marker_source_by_exact_race_identity(self):
        source = "https://app.jra.jp/JRADB/accessS.html?CNAME=official%2F08"
        old = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=10,
                   horse_name="タマモブラウンタイ", source_url=source, field_size=1,
                   blinkers=False),
        ]
        fresh = [
            runner(date="2026-10-25", track="京都", race_number=8, horse_number=10,
                   horse_name="タマモブラウンタイ", source_url=source, field_size=1,
                   blinkers=True),
        ]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_malformed_compact_runner_sources(
                old, fetch_html=lambda url: "<html>official</html>"
            )
        self.assertEqual(result["refreshed_sources"], 1)
        self.assertTrue(old[0]["blinkers"])

    def test_refreshes_verified_high_last3f_races_without_changing_runner_identity(self):
        sources = {
            "https://www.jra.go.jp/JRADB/accessS.html?CNAME=fukushima%2F08": (
                "2026-11-08", "福島", 8, 7, "レジェンダリーデイ", 88.3,
            ),
            "https://www.jra.go.jp/JRADB/accessS.html?CNAME=sapporo%2F06": (
                "2026-08-22", "札幌", 6, 4, "ヴィラジョヴィス", 60.2,
            ),
        }
        current = [
            runner(date=date, track=track, race_number=race, horse_number=number,
                   horse_name=name, individual_last3f=None, source_url=source,
                   field_size=1)
            for source, (date, track, race, number, name, _) in sources.items()
        ]

        def parse_refetched(_html, *, source_url=""):
            date, track, race, number, name, last3f = sources[source_url]
            return [runner(date=date, track=track, race_number=race,
                           horse_number=number, horse_name=name,
                           individual_last3f=last3f, source_url=source_url,
                           field_size=1)]

        with patch("import_jra_html_results.parse_result_html", side_effect=parse_refetched):
            result = refresh_malformed_compact_runner_sources(
                current, fetch_html=lambda source: source, limit=3
            )

        self.assertEqual(result["refreshed_sources"], 2)
        self.assertEqual(
            {(row["horse_name"], row["individual_last3f"]) for row in current},
            {("レジェンダリーデイ", 88.3), ("ヴィラジョヴィス", 60.2)},
        )
        self.assertEqual(
            {(row["horse_number"], row["date"], row["track"], row["race_number"]) for row in current},
            {(7, "2026-11-08", "福島", 8), (4, "2026-08-22", "札幌", 6)},
        )

    def test_refreshes_missing_class_from_exact_refetched_official_page(self):
        current = [
            runner(horse_number=1, horse_name="馬A", race_class=None,
                   source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=race%2F01"),
            runner(horse_number=2, horse_name="馬B", race_class=None,
                   source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=race%2F01"),
        ]
        fresh = [
            runner(horse_number=1, horse_name="馬A", race_class="3歳以上1勝クラス"),
            runner(horse_number=2, horse_name="馬B", race_class="3歳以上1勝クラス"),
        ]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_missing_class_rows(
                current, fetch_html=lambda source: "<html>official</html>"
            )
        self.assertEqual(result["updated_races"], 1)
        self.assertEqual(result["updated_rows"], 2)
        self.assertEqual(
            {row["race_class"] for row in current}, {"3歳以上1勝クラス"}
        )
        self.assertEqual(
            {row["race_class_source"] for row in current},
            {"verified_refetched_official_page"},
        )

    def test_refresh_skips_recently_blocked_403_source(self):
        source = "https://www.jra.go.jp/JRADB/accessS.html?CNAME=race%2F01"
        current = [runner(horse_number=1, horse_name="馬A", race_class=None, source_url=source)]
        fetch_calls = []
        result = refresh_missing_class_rows(
            current,
            fetch_html=lambda url: fetch_calls.append(url) or "<html>should not fetch</html>",
            previous_failures=[{
                "source_url": source,
                "error": "HTTPError: HTTP Error 403: Forbidden",
                "last_attempt_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
            }],
        )
        self.assertEqual(fetch_calls, [])
        self.assertEqual(result["attempted"], 0)
        self.assertEqual(result["skipped_recent_403"], 1)
        self.assertEqual(current[0]["race_class"], None)

    def test_refresh_does_not_fill_when_horse_identity_differs(self):
        current = [
            runner(horse_number=1, horse_name="馬A", race_class=None,
                   source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=race%2F01"),
        ]
        fresh = [runner(horse_number=1, horse_name="別の馬", race_class="3歳以上1勝クラス")]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_missing_class_rows(
                current, fetch_html=lambda source: "<html>official</html>"
            )
        self.assertEqual(result["updated_rows"], 0)
        self.assertIsNone(current[0]["race_class"])

    def test_refresh_does_not_fill_when_official_class_is_missing_or_conflicted(self):
        current = [
            runner(horse_number=1, horse_name="馬A", race_class=None,
                   source_url="https://www.jra.go.jp/JRADB/accessS.html?CNAME=race%2F01"),
        ]
        fresh = [runner(horse_number=1, horse_name="馬A", race_class=None)]
        with patch("import_jra_html_results.parse_result_html", return_value=fresh):
            result = refresh_missing_class_rows(
                current, fetch_html=lambda source: "<html>official</html>"
            )
        self.assertEqual(result["updated_rows"], 0)
        self.assertIsNone(current[0]["race_class"])


if __name__ == "__main__":
    unittest.main()
