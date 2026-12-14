"""Descriptive, class-specific analysis of approved workout-to-flat-race links.

This module reports sample counts and averages only. It does not estimate causal
training effects, rank horses, or make win-probability predictions.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Any

TARGET_CLASS = re.compile(r"(?:1勝|2勝)クラス$")
TRAINING_LAST3F_LAPS = (
    "lap_3f_to_2f_seconds",
    "lap_2f_to_1f_seconds",
    "lap_1f_seconds",
)


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def _training_last3f(link: dict[str, Any]) -> float | None:
    laps = link.get("lap_times")
    if not isinstance(laps, dict):
        return None
    values = [_number(laps.get(field)) for field in TRAINING_LAST3F_LAPS]
    if any(value is None or value <= 0 for value in values):
        return None
    return round(sum(values), 2)


def _first_corner_position(value: Any) -> int | None:
    if isinstance(value, (list, tuple)):
        parts = list(value)
    elif isinstance(value, str):
        parts = re.findall(r"\d+", value)
    else:
        return None
    if not parts:
        return None
    try:
        first = int(parts[0])
    except (TypeError, ValueError):
        return None
    return first if first > 0 else None


def _day_band(value: Any) -> str | None:
    days = _number(value)
    if days is None or not days.is_integer() or days < 0 or days > 14:
        return None
    if days <= 3:
        return "0〜3日前"
    if days <= 7:
        return "4〜7日前"
    return "8〜14日前"


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    training_3f = []
    individual_3f = []
    race_pace_3f = []
    race_pace_4f = []
    first_positions = []
    front_quartile = []
    leaders = []
    finish_scores = []
    for row in rows:
        training = _training_last3f(row)
        if training is not None:
            training_3f.append(training)
        individual = _number(row.get("race_individual_last3f"))
        if individual is not None and individual > 0:
            individual_3f.append(individual)
        pace3 = _number(row.get("race_last3f"))
        if pace3 is not None and pace3 > 0:
            race_pace_3f.append(pace3)
        pace4 = _number(row.get("race_last4f"))
        if pace4 is not None and pace4 > 0:
            race_pace_4f.append(pace4)

        first = _first_corner_position(row.get("race_corner_positions"))
        field = _number(row.get("race_field_size"))
        if first is not None and field is not None and field.is_integer() and field > 1:
            first_positions.append(float(first))
            front_quartile.append(first <= math.ceil(field / 4))
            leaders.append(first == 1)

        finish = _number(row.get("race_finish"))
        if (finish is not None and finish.is_integer() and field is not None
                and field.is_integer() and field > 1 and 1 <= finish <= field):
            finish_scores.append(100 * (field - finish) / (field - 1))

    return {
        "link_count": len(rows),
        "training_last3f_sample_count": len(training_3f),
        "average_training_last3f_seconds": _mean(training_3f),
        "race_individual_last3f_sample_count": len(individual_3f),
        "average_race_individual_last3f_seconds": _mean(individual_3f),
        "race_pace_last3f_sample_count": len(race_pace_3f),
        "average_race_pace_last3f_seconds": _mean(race_pace_3f),
        "race_pace_last4f_sample_count": len(race_pace_4f),
        "average_race_pace_last4f_seconds": _mean(race_pace_4f),
        "first_corner_position_sample_count": len(first_positions),
        "average_first_corner_position": _mean(first_positions),
        "front_quartile_sample_count": len(front_quartile),
        "front_quartile_rate_percent": round(100 * sum(front_quartile) / len(front_quartile), 1) if front_quartile else None,
        "leader_sample_count": len(leaders),
        "leader_rate_percent": round(100 * sum(leaders) / len(leaders), 1) if leaders else None,
        "finish_score_sample_count": len(finish_scores),
        "average_normalized_finish_score": _mean(finish_scores),
        "interpretation": "記述統計のみ。各指標の標本数は別々で、調教効果・因果関係・将来の勝率を示しません。",
    }


def summarize_training_race_links(links: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize approved links for exact 1-win/2-win flat-race classes only."""
    if not isinstance(links, list):
        raise ValueError("links must be a list")
    accepted = []
    excluded = {"non_target_class": 0, "obstacle_or_non_flat": 0, "invalid_link": 0}
    for row in links:
        if not isinstance(row, dict):
            excluded["invalid_link"] += 1
            continue
        race_class = str(row.get("race_class") or "").strip()
        if not TARGET_CLASS.search(race_class) or "障害" in race_class:
            excluded["non_target_class"] += 1
            continue
        if row.get("race_surface") not in {"芝", "ダート"}:
            excluded["obstacle_or_non_flat"] += 1
            continue
        if _number(row.get("days_before_race")) is None:
            excluded["invalid_link"] += 1
            continue
        accepted.append(row)

    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_detail: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in accepted:
        race_class = str(row["race_class"]).strip()
        course = str(row.get("course_type") or "不明")
        day_band = _day_band(row.get("days_before_race")) or "日数範囲外"
        by_class[race_class].append(row)
        by_detail[(race_class, course, day_band)].append(row)

    class_summary = [
        {"race_class": key, **_summarize_group(value)}
        for key, value in sorted(by_class.items())
    ]
    detail_summary = [
        {"race_class": key[0], "training_course_type": key[1],
         "days_before_race_band": key[2], **_summarize_group(value)}
        for key, value in sorted(by_detail.items())
    ]
    return {
        "dataset_type": "descriptive_training_race_class_analysis",
        "accepted_link_count": len(accepted),
        "excluded_counts": excluded,
        "by_class": class_summary,
        "by_class_course_and_days": detail_summary,
        "limitations": [
            "Only exact 1-win and 2-win class labels in flat turf/dirt races are included.",
            "Only upstream license-approved training links should be supplied.",
            "Training last-3F is calculated only when all three final 1F segments are present.",
            "Every metric has its own sample count; missing values are never imputed.",
            "Results are descriptive, not causal and not predictive; no horse ranking is produced.",
        ],
    }
