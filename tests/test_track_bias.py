import unittest

from race_analysis import summarize_frame_track_bias


def make_race(race_number, *, date="2026-11-01", omit=None):
    rows = []
    frames = [1, 1, 2, 3, 4, 5, 6, 7, 8]
    for number in range(1, 10):
        if number == omit:
            continue
        rows.append({
            "date": date, "track": "東京", "race_number": race_number,
            "horse_number": number, "frame": frames[number - 1],
            "field_size": 9, "surface": "芝", "distance": 1600,
            "going": "良", "finish": number,
        })
    return rows


class TrackBiasTests(unittest.TestCase):
    def test_summarizes_frame_bands_only_after_minimum_races_and_starts(self):
        rows = make_race(1) + make_race(2, date="2026-11-08")
        result = summarize_frame_track_bias(rows, min_starts=2, min_races=2)
        by_band = {item["frame_band"]: item for item in result}
        self.assertEqual(set(by_band), {"内枠", "中枠", "外枠"})
        self.assertEqual(by_band["内枠"]["starts"], 6)
        self.assertEqual(by_band["内枠"]["races"], 2)
        self.assertEqual(by_band["外枠"]["starts"], 4)
        self.assertEqual(by_band["外枠"]["wins"], 0)
        self.assertEqual(by_band["内枠"]["wins"], 2)
        self.assertEqual(by_band["内枠"]["distance_band"], "マイル（1401〜1800m）")

    def test_excludes_incomplete_races_instead_of_filling_missing_runners(self):
        rows = make_race(1) + make_race(2, date="2026-11-08", omit=9)
        result = summarize_frame_track_bias(rows, min_starts=1, min_races=1)
        self.assertEqual({item["races"] for item in result}, {1})
        self.assertTrue(all(item["starts"] < 9 for item in result))


    def test_excludes_races_with_missing_or_conflicting_conditions(self):
        for field, bad_value in (
            ("surface", ""),
            ("surface", "ダート"),
            ("distance", ""),
            ("distance", 1800),
            ("going", ""),
            ("going", "稍重"),
        ):
            with self.subTest(field=field, bad_value=bad_value):
                rows = make_race(1)
                rows[0][field] = bad_value
                self.assertEqual(
                    summarize_frame_track_bias(rows, min_starts=1, min_races=1),
                    [],
                )

    def test_suppresses_groups_below_minimum_race_count(self):
        self.assertEqual(summarize_frame_track_bias(make_race(1), min_starts=1, min_races=2), [])

    def test_rejects_invalid_minimums(self):
        with self.assertRaises(ValueError):
            summarize_frame_track_bias([], min_starts=0)
        with self.assertRaises(ValueError):
            summarize_frame_track_bias([], min_races=0)


if __name__ == "__main__":
    unittest.main()
