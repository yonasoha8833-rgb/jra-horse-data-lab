import unittest

from training_race_analysis import summarize_training_race_links


def link(**overrides):
    row = {
        "race_class": "3歳以上1勝クラス",
        "race_surface": "芝",
        "course_type": "坂路",
        "days_before_race": 2,
        "lap_times": {
            "lap_3f_to_2f_seconds": 13.1,
            "lap_2f_to_1f_seconds": 12.8,
            "lap_1f_seconds": 12.2,
        },
        "race_individual_last3f": 34.5,
        "race_last3f": 35.2,
        "race_last4f": 47.8,
        "race_corner_positions": "4-4-3-2",
        "race_field_size": 16,
        "race_finish": 2,
    }
    row.update(overrides)
    return row


class TrainingRaceAnalysisTests(unittest.TestCase):
    def test_reports_class_level_training_and_race_metrics(self):
        result = summarize_training_race_links([link(), link(
            days_before_race=5, race_individual_last3f=35.5,
            race_corner_positions="1-1-1-1", race_finish=1
        )])
        self.assertEqual(result["accepted_link_count"], 2)
        summary = result["by_class"][0]
        self.assertEqual(summary["race_class"], "3歳以上1勝クラス")
        self.assertEqual(summary["training_last3f_sample_count"], 2)
        self.assertAlmostEqual(summary["average_training_last3f_seconds"], 38.1)
        self.assertEqual(summary["race_individual_last3f_sample_count"], 2)
        self.assertEqual(summary["front_quartile_sample_count"], 2)
        self.assertEqual(summary["front_quartile_rate_percent"], 100.0)
        self.assertEqual(summary["leader_rate_percent"], 50.0)
        self.assertEqual(summary["finish_score_sample_count"], 2)
        self.assertEqual(len(result["by_class_course_and_days"]), 2)

    def test_only_1win_2win_flat_races_are_included(self):
        result = summarize_training_race_links([
            link(),
            link(race_class="3歳以上2勝クラス", race_surface="ダート"),
            link(race_class="3歳以上3勝クラス"),
            link(race_class="障害未勝利"),
            link(race_surface="障害"),
        ])
        self.assertEqual(result["accepted_link_count"], 2)
        self.assertEqual(result["excluded_counts"]["non_target_class"], 2)
        self.assertEqual(result["excluded_counts"]["obstacle_or_non_flat"], 1)

    def test_metric_sample_counts_are_independent_and_missing_is_not_filled(self):
        row = link()
        row["lap_times"] = {"lap_3f_to_2f_seconds": 13.1}
        row["race_individual_last3f"] = None
        row["race_corner_positions"] = None
        row["race_field_size"] = None
        result = summarize_training_race_links([row])
        summary = result["by_class"][0]
        self.assertEqual(summary["link_count"], 1)
        self.assertEqual(summary["training_last3f_sample_count"], 0)
        self.assertEqual(summary["race_individual_last3f_sample_count"], 0)
        self.assertEqual(summary["front_quartile_sample_count"], 0)
        self.assertIsNone(summary["average_training_last3f_seconds"])
        self.assertIsNone(summary["front_quartile_rate_percent"])

    def test_non_list_input_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "links must be a list"):
            summarize_training_race_links(None)


if __name__ == "__main__":
    unittest.main()
