"""Horse-level statistics for normalized JRA race result records.

This module deliberately does not guess missing PDF fields. The PDF extraction
layer should provide one dictionary per runner using the documented keys.
"""
from __future__ import annotations

from collections import defaultdict
from math import isfinite
import re
import unicodedata
from statistics import mean, median
from typing import Any, Iterable


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _individual_last3f(row: dict[str, Any]) -> float | None:
    """Read an individual time; never reinterpret an explicit race-level 3F as a runner time."""
    explicit = _number(row.get("individual_last3f"))
    if explicit is not None and explicit > 0:
        return explicit
    race_level = row.get("race_last3f")
    if race_level is not None and race_level != "":
        return None
    legacy = _number(row.get("last3f"))
    return legacy if legacy is not None and legacy > 0 else None


BASELINE_RECENT_LIMIT = 5
REGISTRATION_NUMBER_RE = re.compile(r"^[0-9]{4}-[0-9]{5}$")


def _registration_number(value: Any) -> str | None:
    """Return only a well-formed JRA-style YYYY-NNNNN registration number."""
    candidate = str(value or "").strip()
    return candidate if REGISTRATION_NUMBER_RE.fullmatch(candidate) else None


HORSE_PROFILE_ID_RE = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9-]+$")


def _horse_profile_id(value: Any) -> str | None:
    """Return an official profile identifier in the same format accepted by JavaScript."""
    candidate = str(value or "").strip()
    return candidate if HORSE_PROFILE_ID_RE.fullmatch(candidate) else None


def _conflicted_identity_sets(
    records: Iterable[dict[str, Any]],
) -> tuple[set[str], set[str]]:
    """Return every official identifier participating in a contradictory mapping."""
    registration_to_profiles: dict[str, set[str]] = defaultdict(set)
    profile_to_registrations: dict[str, set[str]] = defaultdict(set)
    for row in records:
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration and profile_id:
            registration_to_profiles[registration].add(profile_id)
            profile_to_registrations[profile_id].add(registration)

    conflicted_registrations = {
        registration for registration, profiles in registration_to_profiles.items()
        if len(profiles) > 1
    }
    conflicted_profiles = {
        profile_id for profile_id, registrations in profile_to_registrations.items()
        if len(registrations) > 1
    }
    # Exclude both ends of every connected contradictory mapping, including
    # records that contain only one side of a conflicted pair.
    while True:
        related_profiles = {
            profile_id
            for registration in conflicted_registrations
            for profile_id in registration_to_profiles[registration]
        }
        related_registrations = {
            registration
            for profile_id in conflicted_profiles
            for registration in profile_to_registrations[profile_id]
        }
        next_profiles = conflicted_profiles | related_profiles
        next_registrations = conflicted_registrations | related_registrations
        if next_profiles == conflicted_profiles and next_registrations == conflicted_registrations:
            break
        conflicted_profiles = next_profiles
        conflicted_registrations = next_registrations
    return conflicted_registrations, conflicted_profiles


def _matches_horse_summary(
    item: dict[str, Any],
    registration: str | None,
    profile_id: str | None,
    name: str,
) -> bool:
    """Match the strongest supplied horse identifiers without accepting conflicts."""
    item_registration = _registration_number(item.get("horse_registration_number"))
    item_profile_id = _horse_profile_id(item.get("horse_profile_id"))
    if registration or profile_id:
        if registration and item_registration and item_registration != registration:
            return False
        if profile_id and item_profile_id and item_profile_id != profile_id:
            return False
        return bool(
            (registration and item_registration == registration)
            or (profile_id and item_profile_id == profile_id)
        )
    # A display name is not a stable identity. Never join longitudinal
    # summaries when neither side supplies a verified official identifier.
    return False


def parse_corner_positions(value: Any) -> list[int] | None:
    """Parse positive corner ranks from a list or a delimited official value."""
    if isinstance(value, str):
        tokens = [token for token in re.split(r"[\s,、/|‐‑‒–—-]+", value.strip()) if token]
    elif isinstance(value, (list, tuple)):
        tokens = list(value)
    else:
        return None
    if not tokens:
        return None
    positions = []
    for token in tokens:
        number = _number(token)
        if number is None or number < 1 or not number.is_integer():
            return None
        positions.append(int(number))
    return positions


def classify_running_style(corner_positions: Any, field_size: Any) -> str | None:
    """Estimate running style from mean corner rank relative to field size."""
    positions = parse_corner_positions(corner_positions)
    runners = _number(field_size)
    if positions is None or runners is None or runners < 2 or not runners.is_integer():
        return None
    if any(position > runners for position in positions):
        return None
    average_ratio = mean(positions) / runners
    first_ratio = positions[0] / runners
    if first_ratio <= 0.15 and average_ratio <= 0.25:
        return "逃げ"
    if average_ratio <= 0.40:
        return "先行"
    if average_ratio <= 0.70:
        return "差し"
    return "追込"



def summarize_forward_position(
    records: Iterable[dict[str, Any]],
    *,
    min_race_runners: int = 3,
    min_starts: int = 1,
) -> list[dict[str, Any]]:
    """Summarize field-size-normalized third-corner position from complete fields.

    Incomplete or duplicated race fields are excluded. Horse identity uses
    only an exact JRA registration number or exact official JRA profile ID.
    Records without either stable identifier are excluded.
    """
    if min_race_runners < 2:
        raise ValueError("min_race_runners must be at least 2")
    if min_starts < 1:
        raise ValueError("min_starts must be at least 1")

    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    races: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        if date and track and race_number:
            races[(date, track, race_number)].append(row)

    samples: dict[str, dict[str, Any]] = {}
    for rows in races.values():
        field_size = _number(rows[0].get("field_size"))
        if (
            field_size is None
            or not field_size.is_integer()
            or field_size < min_race_runners
            or any(_number(row.get("field_size")) != field_size for row in rows)
        ):
            continue
        size = int(field_size)
        by_number: dict[int, dict[str, Any]] = {}
        invalid = False
        for row in rows:
            number = _number(row.get("horse_number"))
            if (
                number is None or not number.is_integer()
                or number < 1 or number > size or int(number) in by_number
            ):
                invalid = True
                break
            by_number[int(number)] = row
        if invalid or len(by_number) != size:
            continue

        for row in by_number.values():
            position = _number(row.get("corner_3"))
            position_basis = "explicit_corner_3"
            if position is None:
                corners = parse_corner_positions(row.get("corner_positions"))
                position = float(corners[0]) if corners else None
                position_basis = "first_recorded_corner_checkpoint"
            if position is None or not position.is_integer() or not 1 <= position <= size:
                continue
            registration = _registration_number(row.get("horse_registration_number"))
            profile_id = _horse_profile_id(row.get("horse_profile_id"))
            name = str(row.get("horse_name") or "").strip()
            if registration in conflicted_registrations or profile_id in conflicted_profiles:
                continue
            # Never aggregate horse histories by name alone: distinct horses
            # can share a name, and names can be corrected or normalized.
            if not registration and not profile_id:
                continue
            if registration:
                identity = "registration:" + registration
                identity_basis = "official_registration_number"
            else:
                identity = "profile_id:" + profile_id
                identity_basis = "official_horse_profile_id"
            if identity not in samples:
                samples[identity] = {
                    "horse_name": name,
                    "horse_registration_number": registration,
                    "horse_profile_id": profile_id,
                    "identity_basis": identity_basis,
                    "identity_verified": bool(registration or profile_id),
                    "positions": [],
                }
            samples[identity]["positions"].append({
                "date": str(row.get("date") or ""),
                "position": int(position),
                "field_size": size,
                "score": 100 * (size - int(position)) / (size - 1),
                "position_basis": position_basis,
                "is_front_quartile": int(position) <= (size + 3) // 4,
                "is_leader": int(position) == 1,
            })

    summaries = []
    for item in samples.values():
        ordered = sorted(item["positions"], key=lambda sample: sample["date"], reverse=True)
        if len(ordered) < min_starts:
            continue
        front_quartile_count = sum(1 for sample in ordered if sample["is_front_quartile"])
        leader_count = sum(1 for sample in ordered if sample["is_leader"])
        position_basis_counts: dict[str, int] = defaultdict(int)
        for sample in ordered:
            position_basis_counts[sample["position_basis"]] += 1
        average_position = round(mean(sample["position"] for sample in ordered), 2)
        summaries.append({
            "horse_name": item["horse_name"],
            "horse_registration_number": item["horse_registration_number"],
            "horse_profile_id": item["horse_profile_id"],
            "identity_basis": item["identity_basis"],
            "identity_verified": item["identity_verified"],
            "sample_count": len(ordered),
            # Keep the legacy key for compatibility; this is a recorded
            # checkpoint rank, not a measured gate-to-early-speed value.
            "average_early_position": average_position,
            "average_recorded_position": average_position,
            "average_forward_position_score": round(mean(sample["score"] for sample in ordered), 1),
            "front_quartile_count": front_quartile_count,
            "front_quartile_rate": round(front_quartile_count / len(ordered), 4),
            "leader_count": leader_count,
            "leader_rate": round(leader_count / len(ordered), 4),
            "position_basis_counts": dict(sorted(position_basis_counts.items())),
            "metric_note": "通過順位の記録地点における位置指標です。テンの速度やスタート直後の速さを示すものではありません。",
            "recent_samples": ordered,
        })
    return sorted(
        summaries,
        key=lambda item: (-item["average_forward_position_score"], item["horse_name"]),
    )


def _summarize_running_styles(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = defaultdict(int)
    for row in rows:
        style = classify_running_style(row.get("corner_positions"), row.get("field_size"))
        if style:
            counts[style] += 1
    total = sum(counts.values())
    if not total:
        return {"sample_starts": 0, "dominant_style": None, "counts": {}, "distribution": {}}
    order = ["逃げ", "先行", "差し", "追込"]
    dominant = sorted(counts, key=lambda style: (-counts[style], order.index(style)))[0]
    return {
        "sample_starts": total,
        "dominant_style": dominant,
        "counts": dict(sorted(counts.items(), key=lambda item: order.index(item[0]))),
        "distribution": {
            style: round(count / total, 4)
            for style, count in sorted(counts.items(), key=lambda item: order.index(item[0]))
        },
    }


def analyze_race_scenario(runners: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Estimate pace pressure from declared runner styles and score heuristic fit.

    This is a coarse scenario aid, not a race prediction. Missing styles are
    excluded from pressure counts and receive no individual fit score.
    """
    # A runner can appear more than once when multiple source records are
    # combined. Count a horse with a stable official identifier only once.
    # If duplicate records disagree on style, retain the runner as unknown
    # rather than choosing one source arbitrarily.
    entries = list(runners)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(entries)
    prepared_by_identity: dict[str, tuple[dict[str, Any], str | None]] = {}
    prepared_without_identity = []
    for row in entries:
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration in conflicted_registrations or profile_id in conflicted_profiles:
            continue
        style = row.get("running_style")
        if style not in {"逃げ", "先行", "差し", "追込"}:
            style = classify_running_style(row.get("corner_positions"), row.get("field_size"))
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        identity = (
            "registration:" + registration if registration
            else "profile_id:" + profile_id if profile_id
            else None
        )
        if identity is None:
            prepared_without_identity.append((row, style))
            continue
        if identity not in prepared_by_identity:
            prepared_by_identity[identity] = (row, style)
        else:
            previous_row, previous_style = prepared_by_identity[identity]
            if previous_style != style:
                prepared_by_identity[identity] = (previous_row, None)
    prepared = list(prepared_by_identity.values()) + prepared_without_identity

    known = [style for _, style in prepared if style]
    leaders = known.count("逃げ")
    forward = leaders + known.count("先行")
    known_count = len(known)
    if known_count == 0:
        pace = None
        label = "判定材料不足"
    elif leaders >= 3 or forward / known_count >= 0.55:
        pace = "前半速い"
        label = "ハイペース寄り"
    elif leaders <= 1 and forward / known_count <= 0.30:
        pace = "後半速い"
        label = "スローペース寄り"
    else:
        pace = "ほぼ均等"
        label = "平均ペース寄り"

    scores = {"逃げ": 50, "先行": 50, "差し": 50, "追込": 50}
    if pace == "前半速い":
        scores.update({"逃げ": 35, "先行": 45, "差し": 75, "追込": 70})
    elif pace == "後半速い":
        scores.update({"逃げ": 75, "先行": 70, "差し": 45, "追込": 35})
    elif pace == "ほぼ均等":
        scores.update({"逃げ": 55, "先行": 60, "差し": 55, "追込": 45})

    horse_scores = []
    for row, style in prepared:
        horse_scores.append({
            "horse_name": row.get("horse_name"),
            "horse_number": row.get("horse_number"),
            "running_style": style,
            "scenario_fit_score": scores[style] if style and pace else None,
        })
    return {
        "scenario": label,
        "estimated_pace_shape": pace,
        "runner_count": len(prepared),
        "known_style_count": known_count,
        "unknown_style_count": len(prepared) - known_count,
        "leader_count": leaders,
        "front_runner_count": forward,
        "style_coverage": round(known_count / len(prepared), 4) if prepared else 0.0,
        "horse_scores": horse_scores,
        "warning": "脚質の頭数から作る簡易シナリオ評価です。確率・着順予測ではなく、馬場、枠順、騎手、展開変化は反映していません。",
    }


def summarize_identity_coverage(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Report stable-identity coverage without treating names as horse IDs.

    Counts are runner-record counts, not unique-horse counts. A valid JRA
    registration number or official profile ID is required for verified
    longitudinal identity. Missing identifiers are reported, never inferred.
    """
    total = 0
    verified = 0
    registration_verified = 0
    profile_verified = 0
    for row in records:
        total += 1
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration or profile_id:
            verified += 1
            if registration:
                registration_verified += 1
            elif profile_id:
                profile_verified += 1
    unverified = total - verified
    ratio = round(verified / total, 4) if total else 0.0
    if total == 0:
        status = "データなし"
        message = "対象レコードがないため、個体識別の充足率を評価できません。"
    elif verified == 0:
        status = "個体識別情報なし"
        message = "有効な登録番号または公式馬プロフィールIDがありません。長期的な馬別成績は評価できません。"
    elif unverified:
        status = "一部未確認"
        message = "個体識別情報のないレコードがあります。未確認分を別馬として推定・統合せず、確認済みレコードのみで長期集計します。"
    else:
        status = "確認済み"
        message = "すべてのレコードに有効な個体識別情報があります。"
    return {
        "record_count": total,
        "verified_identity_record_count": verified,
        "registration_number_record_count": registration_verified,
        "profile_id_record_count": profile_verified,
        "unverified_identity_record_count": unverified,
        "verified_identity_ratio": ratio,
        "status": status,
        "message": message,
        "count_unit": "runner_records",
    }


def summarize_horses(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate by verified horse identity; keep unidentified rows separate.

    Expected optional keys: horse_name, date, track, surface, distance,
    going, class, finish, finish_time_seconds, field_size, last3f,
    corner_positions, jockey. Rows without a valid registration number or
    official profile ID are never merged by display name.
    Missing or unparseable values are excluded from numeric averages.
    """
    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    seen_runners: set[tuple[str, str, str, str, str]] = set()
    for record_index, row in enumerate(records):
        # When a source and full race/runner identity are available, count that
        # runner only once. Rows lacking any key component remain untouched.
        source = str(row.get("source_url") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        horse_number = str(row.get("horse_number") or "").strip()
        race_date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        if all((source, race_number, horse_number, race_date, track)):
            runner_key = (source, race_date, track, race_number, horse_number)
            if runner_key in seen_runners:
                continue
            seen_runners.add(runner_key)
        name = str(row.get("horse_name") or "").strip()
        registration_number = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration_number in conflicted_registrations or profile_id in conflicted_profiles:
            continue
        if name:
            # Prefer the stable registration number, then the exact official
            # JRA profile ID. Fall back to a provisional name-only identity.
            if registration_number:
                identity = ("registration", registration_number)
            elif profile_id:
                identity = ("profile_id", profile_id)
            else:
                # Preserve this record for display, but never combine it with
                # another record solely because the horse names are equal.
                identity = ("unverified_record", str(record_index))
            grouped[identity].append(row)

    summaries = []
    for identity, rows in sorted(grouped.items()):
        name = str(rows[0].get("horse_name") or "").strip()
        registration_number = identity[1] if identity[0] == "registration" else None
        profile_id = identity[1] if identity[0] == "profile_id" else None
        finishes = [_number(r.get("finish")) for r in rows]
        finishes = [v for v in finishes if v is not None and v > 0]
        times = [_number(r.get("finish_time_seconds", r.get("time_seconds"))) for r in rows]
        times = [v for v in times if v is not None and v > 0]
        last3fs = [_individual_last3f(r) for r in rows]
        last3fs = [v for v in last3fs if v is not None and v > 0]
        summaries.append({
            "horse_name": name,
            "horse_registration_number": registration_number,
            "horse_profile_id": profile_id,
            "identity_basis": (
                "official_registration_number" if registration_number
                else "official_horse_profile_id" if profile_id
                else "unverified_record"
            ),
            "identity_verified": bool(registration_number or profile_id),
            "starts": len(rows),
            "placed_starts": sum(1 for r in rows if _number(r.get("finish")) is not None and _number(r.get("finish")) > 0),
            "unplaced_starts": sum(1 for r in rows if _number(r.get("finish")) is None or _number(r.get("finish")) <= 0),
            "result_status_counts": {
                status: sum(1 for r in rows if r.get("result_status") == status)
                for status in sorted({str(r.get("result_status")) for r in rows if r.get("result_status")})
            },
            "wins": sum(1 for r in rows if _number(r.get("finish")) == 1),
            "top3": sum(1 for r in rows if (_number(r.get("finish")) or 0) in (1, 2, 3)),
            "win_rate": round(sum(1 for r in rows if _number(r.get("finish")) == 1) / len(rows), 4),
            "top3_rate": round(sum(1 for r in rows if (_number(r.get("finish")) or 0) in (1, 2, 3)) / len(rows), 4),
            "average_finish": round(mean(finishes), 2) if finishes else None,
            "performance_score": performance_score(rows),
            "running_style": _summarize_running_styles(rows),
            "average_time_seconds": round(mean(times), 3) if times else None,
            "average_last3f": round(mean(last3fs), 2) if last3fs else None,
            "records": sorted(rows, key=lambda r: str(r.get("date") or ""), reverse=True),
        })
    return summaries


def filter_records(
    records: Iterable[dict[str, Any]],
    *,
    horse_name: str | None = None,
    track: str | None = None,
    surface: str | None = None,
    distance: int | None = None,
) -> list[dict[str, Any]]:
    """Filter race rows without treating absent values as matches."""
    result = []
    for row in records:
        if horse_name and horse_name.casefold() not in str(row.get("horse_name") or "").casefold():
            continue
        if track and track != row.get("track"):
            continue
        if surface and surface != row.get("surface"):
            continue
        if distance is not None and _number(row.get("distance")) != distance:
            continue
        result.append(row)
    return result





def recent_form_summary(
    records: Iterable[dict[str, Any]],
    *,
    recent_count: int = 5,
) -> dict[str, Any]:
    """Summarize the latest results and compare the latest three with prior three.

    Only dated, valid placing records are used for the trend comparison.
    A lower average finishing position indicates improvement.
    """
    if recent_count < 1:
        raise ValueError("recent_count must be at least 1")
    dated = []
    for row in records:
        finish = _number(row.get("finish"))
        date_value = str(row.get("date") or "")
        if finish is not None and finish > 0 and date_value:
            dated.append((date_value, row))
    dated.sort(key=lambda item: item[0], reverse=True)
    latest = [row for _, row in dated[:recent_count]]
    placings = [float(_number(row.get("finish"))) for row in latest]
    latest_three = placings[:3]
    previous_three = [float(_number(row.get("finish"))) for _, row in dated[3:6]]
    latest_average = round(mean(latest_three), 2) if latest_three else None
    previous_average = round(mean(previous_three), 2) if len(previous_three) == 3 else None
    trend = None
    if latest_average is not None and previous_average is not None:
        difference = previous_average - latest_average
        trend = "improving" if difference > 0 else "declining" if difference < 0 else "stable"
    return {
        "recent_results": latest,
        "latest_three_average_finish": latest_average,
        "previous_three_average_finish": previous_average,
        "trend": trend,
    }

def summarize_conditions(
    records: Iterable[dict[str, Any]],
    field: str,
    *,
    min_starts: int = 3,
) -> list[dict[str, Any]]:
    """Summarize results by a condition field, excluding unknown values.

    Groups below min_starts are omitted to avoid presenting tiny samples as
    meaningful performance evidence. Rates are descriptive, not predictive.
    """
    if min_starts < 1:
        raise ValueError("min_starts must be at least 1")
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        value = str(row.get(field) or "").strip()
        if value:
            grouped[value].append(row)
    summaries = []
    for condition, rows in grouped.items():
        if len(rows) < min_starts:
            continue
        wins = sum(1 for row in rows if _number(row.get("finish")) == 1)
        top3 = sum(1 for row in rows if _number(row.get("finish")) in (1, 2, 3))
        individual_last3fs = [
            value
            for row in rows
            if (value := _individual_last3f(row)) is not None
            and value > 0
        ]
        summaries.append({
            "condition": condition,
            "starts": len(rows),
            "wins": wins,
            "top3": top3,
            "win_rate": round(wins / len(rows), 4),
            "top3_rate": round(top3 / len(rows), 4),
            "individual_last3f_sample_count": len(individual_last3fs),
            "average_individual_last3f": (
                round(mean(individual_last3fs), 2) if individual_last3fs else None
            ),
        })
    return sorted(summaries, key=lambda item: (-item["starts"], item["condition"]))


def distance_band(distance: Any) -> str | None:
    """Map a valid race distance to a broad descriptive distance band."""
    value = _number(distance)
    if value is None or value < 1000 or value > 5000:
        return None
    if value <= 1400:
        return "短距離（1000〜1400m）"
    if value <= 1800:
        return "マイル（1401〜1800m）"
    if value <= 2200:
        return "中距離（1801〜2200m）"
    return "長距離（2201〜5000m）"


def summarize_distance_bands(
    records: Iterable[dict[str, Any]],
    *,
    min_starts: int = 3,
) -> list[dict[str, Any]]:
    """Summarize win/top-three rates by broad distance band."""
    prepared = []
    for row in records:
        band = distance_band(row.get("distance"))
        if band:
            prepared.append({**row, "distance_band": band})
    return summarize_conditions(prepared, "distance_band", min_starts=min_starts)


def performance_score(records: Iterable[dict[str, Any]]) -> float | None:
    """Return a transparent 0-100 average placing score.

    Each valid finish is normalized against that race's field size:
    winner=100, last=0. The latest five valid starts receive greater weight.
    This is a descriptive result index, not a predictive probability or
    speed figure; rows without a valid field_size/finish are excluded.
    """
    valid = []
    for row in records:
        finish = _number(row.get("finish"))
        field_size = _number(row.get("field_size"))
        if finish is None or field_size is None or field_size <= 1:
            continue
        if finish < 1 or finish > field_size:
            continue
        score = 100.0 * (field_size - finish) / (field_size - 1)
        valid.append((str(row.get("date") or ""), score))
    valid.sort(key=lambda item: item[0], reverse=True)
    recent = valid[:BASELINE_RECENT_LIMIT]
    if not recent:
        return None
    weights = list(range(len(recent), 0, -1))
    return round(sum(score * weight for (_, score), weight in zip(recent, weights)) / sum(weights), 1)


def condition_adjusted_performance_score(
    records: Iterable[dict[str, Any]],
    target_conditions: dict[str, Any],
    *,
    min_condition_starts: int = 3,
    prior_strength: float = 5.0,
) -> dict[str, Any]:
    """Blend overall form with the best-supported matching condition sample.

    Condition scores use field-size-normalized finishing positions. The most
    specific condition group meeting min_condition_starts is selected, then
    shrunk toward the horse's overall score using prior_strength pseudo-starts.
    This is a descriptive index, not a win probability.
    """
    if (
        isinstance(min_condition_starts, bool)
        or not isinstance(min_condition_starts, int)
        or min_condition_starts < 1
    ):
        raise ValueError("min_condition_starts must be a positive integer")
    if (
        isinstance(prior_strength, bool)
        or not isinstance(prior_strength, (int, float))
        or (isinstance(prior_strength, float) and not isfinite(prior_strength))
        or prior_strength < 0
    ):
        raise ValueError("prior_strength must be a finite non-negative number")

    rows = list(records)
    baseline = performance_score(rows)
    if baseline is None:
        return {
            "score": None,
            "overall_score": None,
            "condition_score": None,
            "condition_sample_count": 0,
            "matched_condition": None,
            "confidence": "判定材料不足",
        }

    target = target_conditions or {}
    surface = str(target.get("surface") or "").strip()
    track = str(target.get("track") or "").strip()
    going = str(target.get("going") or "").strip()
    distance = _number(target.get("distance"))
    band = distance_band(distance)
    exact_distance = int(distance) if distance is not None and distance.is_integer() else None

    candidates: list[tuple[str, Any]] = []
    if track and surface and exact_distance is not None:
        candidates.append(("競馬場・芝ダート・距離", lambda r: r.get("track") == track and r.get("surface") == surface and _number(r.get("distance")) == exact_distance))
    if surface and band:
        candidates.append(("芝ダート・距離帯", lambda r: r.get("surface") == surface and distance_band(r.get("distance")) == band))
    if surface and going:
        candidates.append(("芝ダート・馬場状態", lambda r: r.get("surface") == surface and r.get("going") == going))
    if track and surface:
        candidates.append(("競馬場・芝ダート", lambda r: r.get("track") == track and r.get("surface") == surface))
    if surface:
        candidates.append(("芝ダート", lambda r: r.get("surface") == surface))
    if band:
        candidates.append(("距離帯", lambda r: distance_band(r.get("distance")) == band))
    if going:
        candidates.append(("馬場状態", lambda r: r.get("going") == going))
    if track:
        candidates.append(("競馬場", lambda r: r.get("track") == track))

    selected = None
    for label, matches in candidates:
        matching = []
        for row in rows:
            if not matches(row):
                continue
            finish = _number(row.get("finish"))
            field_size = _number(row.get("field_size"))
            if (finish is None or field_size is None or field_size <= 1
                    or not finish.is_integer() or not field_size.is_integer()
                    or finish < 1 or finish > field_size):
                continue
            matching.append(100.0 * (field_size - finish) / (field_size - 1))
        if len(matching) >= min_condition_starts:
            selected = (label, matching)
            break

    if selected is None:
        return {
            "score": baseline,
            "overall_score": baseline,
            "condition_score": None,
            "condition_sample_count": 0,
            "matched_condition": None,
            "confidence": "総合成績のみ",
        }

    label, scores = selected
    condition_average = mean(scores)
    adjusted = (
        (condition_average * len(scores) + baseline * prior_strength)
        / (len(scores) + prior_strength)
    )
    confidence = "高め" if len(scores) >= 10 else "中程度"
    return {
        "score": round(adjusted, 1),
        "overall_score": baseline,
        "condition_score": round(condition_average, 1),
        "condition_sample_count": len(scores),
        "matched_condition": label,
        "confidence": confidence,
    }

def parse_lap_times(value: Any) -> list[float] | None:
    """Parse 200m split times without correcting or guessing OCR values."""
    if isinstance(value, str):
        tokens = re.split(r"[\s,、/|‐‑‒–—-]+", value.strip())
        if not tokens or any(not token for token in tokens):
            return None
    elif isinstance(value, (list, tuple)):
        tokens = list(value)
    else:
        return None
    parsed = []
    for token in tokens:
        number = _number(token)
        # A 200m split outside this broad plausibility range is treated as
        # untrusted input; it is never silently repaired.
        if number is None or number < 8 or number > 40:
            return None
        parsed.append(number)
    return parsed or None


def summarize_race_pace(lap_times: Any, distance: Any) -> dict[str, Any] | None:
    """Describe race-level pace from official 200m splits, not horse-level speed.

    The distance must match the number of 200m splits exactly. Positive
    balance means the first half was faster per 200m than the second half.
    """
    splits = parse_lap_times(lap_times)
    metres = _number(distance)
    if splits is None or metres is None or metres < 1000 or metres > 5000:
        return None
    if metres % 200 != 0 or len(splits) != int(metres // 200):
        return None
    midpoint = len(splits) // 2
    first_half = splits[:midpoint]
    second_half = splits[midpoint:]
    if not first_half or not second_half:
        return None
    first_avg = mean(first_half)
    second_avg = mean(second_half)
    balance = round(second_avg - first_avg, 2)
    shape = "前半速い" if balance >= 0.3 else "後半速い" if balance <= -0.3 else "ほぼ均等"
    return {
        "split_count": len(splits),
        "first_3f_seconds": round(sum(splits[:3]), 2) if len(splits) >= 3 else None,
        "last_3f_seconds": round(sum(splits[-3:]), 2) if len(splits) >= 3 else None,
        "preceding_3f_seconds": (
            round(sum(splits[-6:-3]), 2) if len(splits) >= 6 else None
        ),
        "last_3f_minus_preceding_3f_seconds": (
            round(sum(splits[-3:]) - sum(splits[-6:-3]), 2)
            if len(splits) >= 6 else None
        ),
        "closing_phase": (
            "加速" if sum(splits[-3:]) - sum(splits[-6:-3]) <= -0.3
            else "減速" if sum(splits[-3:]) - sum(splits[-6:-3]) >= 0.3
            else "ほぼ同水準"
        ) if len(splits) >= 6 else None,
        "first_5f_seconds": round(sum(splits[:5]), 2) if len(splits) >= 5 else None,
        "last_5f_seconds": round(sum(splits[-5:]), 2) if len(splits) >= 5 else None,
        "fastest_200m_seconds": min(splits),
        "fastest_200m_segment": splits.index(min(splits)) + 1,
        "slowest_200m_seconds": max(splits),
        "slowest_200m_segment": splits.index(max(splits)) + 1,
        "lap_range_seconds": round(max(splits) - min(splits), 2),
        "first_half_average_200m": round(first_avg, 2),
        "second_half_average_200m": round(second_avg, 2),
        "second_minus_first_seconds_per_200m": balance,
        "pace_shape": shape,
        "interpretation": "レース全体のラップ傾向。個々の馬の走破速度や展開利を直接示すものではありません。",
    }


def summarize_running_style_pace_performance(
    records: Iterable[dict[str, Any]],
    *,
    min_starts: int = 3,
) -> list[dict[str, Any]]:
    """Summarize actual outcomes by estimated running style and official race pace.

    A race contributes only when its 200m lap data passes validation. Unknown
    styles and invalid finishing positions are excluded rather than inferred.
    Duplicate runner rows are reconciled conservatively: conflicting identity,
    style, or finish evidence excludes that runner; conflicting individual
    last-3F values are omitted. Rates are descriptive historical statistics.
    """
    if min_starts < 1:
        raise ValueError("min_starts must be at least 1")

    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    races: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration in conflicted_registrations or profile_id in conflicted_profiles:
            continue
        source_url = str(row.get("source_url") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        # Graded-race replay PDFs contain one race per source file. When the
        # official PDF URL is known, it safely identifies that race even if
        # the listing does not expose a race number.
        if not race_number and not source_url:
            continue
        key = (
            source_url,
            str(row.get("date") or "").strip(),
            str(row.get("track") or "").strip(),
            race_number or "__source_pdf__",
        )
        races[key].append(row)

    grouped: dict[tuple[str, str], list[tuple[dict[str, Any], int, int, float | None, float | None]]] = defaultdict(list)
    for race_key, rows in races.items():
        raw_laps = [
            parse_lap_times(row.get("race_lap_times"))
            for row in rows if row.get("race_lap_times") is not None
        ]
        # Do not silently choose one runner's race-level lap vector when
        # records for the same race disagree or contain malformed lap data.
        if not raw_laps or any(value is None for value in raw_laps):
            continue
        if len({tuple(value) for value in raw_laps}) != 1:
            continue
        lap_times = list(raw_laps[0])

        declared_distances = [
            _number(row.get("distance"))
            for row in rows if row.get("distance") not in (None, "")
        ]
        if (
            not declared_distances
            or any(value is None or not value.is_integer() for value in declared_distances)
            or len(set(declared_distances)) != 1
        ):
            continue
        distance = int(declared_distances[0])
        pace = summarize_race_pace(lap_times, distance)
        if pace is None:
            continue
        declared_field_sizes = [
            _number(row.get("field_size"))
            for row in rows if row.get("field_size") not in (None, "")
        ]
        if (
            not declared_field_sizes
            or any(value is None or value < 2 or not value.is_integer()
                   for value in declared_field_sizes)
            or len(set(declared_field_sizes)) != 1
        ):
            continue
        field_size = int(declared_field_sizes[0])
        race_last3f_values = [
            value for row in rows
            if (value := _number(row.get("race_last3f"))) is not None and value > 0
        ]
        race_last3f = (
            race_last3f_values[0]
            if race_last3f_values and len(set(race_last3f_values)) == 1
            else None
        )

        # Prefer the race-local horse number, otherwise an exact official ID.
        # Reconcile all duplicate rows instead of accepting whichever appears
        # first in source order.
        runners: dict[str, dict[str, Any]] = {}
        for row in rows:
            raw_number = _number(row.get("horse_number"))
            number_alias = (
                "number:" + str(int(raw_number))
                if raw_number is not None and raw_number.is_integer()
                and 1 <= raw_number <= field_size else None
            )
            registration = _registration_number(row.get("horse_registration_number"))
            profile_id = _horse_profile_id(row.get("horse_profile_id"))
            aliases = {
                alias for alias in (
                    number_alias,
                    "registration:" + registration if registration else None,
                    "profile_id:" + profile_id if profile_id else None,
                ) if alias
            }
            if not aliases:
                continue

            # A row missing its race-local horse number can still be the same
            # runner as a numbered row when an exact official ID is shared.
            # Reconcile across all aliases to avoid counting that runner twice.
            matches = [
                key for key, candidate in runners.items()
                if aliases.intersection(candidate["aliases"])
            ]
            if len(matches) > 1:
                for key in matches:
                    runners[key]["conflict"] = True
                continue
            runner_id = matches[0] if matches else (
                number_alias or (
                    "registration:" + registration if registration
                    else "profile_id:" + profile_id
                )
            )

            style = row.get("running_style")
            if style not in {"逃げ", "先行", "差し", "追込"}:
                style = classify_running_style(row.get("corner_positions"), field_size)
            finish_value = _number(row.get("finish"))
            finish = (
                int(finish_value)
                if finish_value is not None and finish_value.is_integer()
                and 1 <= finish_value <= field_size else None
            )
            last3f = _individual_last3f(row)
            registration = _registration_number(row.get("horse_registration_number"))
            profile_id = _horse_profile_id(row.get("horse_profile_id"))

            if runner_id not in runners:
                runners[runner_id] = {
                    "row": row, "style": style, "finish": finish,
                    "last3f": last3f, "registration": registration,
                    "profile_id": profile_id, "aliases": set(aliases),
                    "conflict": False, "last3f_conflict": False,
                }
                continue

            previous = runners[runner_id]
            previous["aliases"].update(aliases)
            for old_id, new_id in (
                (previous["registration"], registration),
                (previous["profile_id"], profile_id),
            ):
                if old_id and new_id and old_id != new_id:
                    previous["conflict"] = True
            if previous["style"] and style and previous["style"] != style:
                previous["conflict"] = True
            elif previous["style"] is None and style:
                previous["style"] = style
            if previous["finish"] is not None and finish is not None and previous["finish"] != finish:
                previous["conflict"] = True
            elif previous["finish"] is None and finish is not None:
                previous["finish"] = finish
            if previous["last3f"] is not None and last3f is not None and previous["last3f"] != last3f:
                previous["last3f_conflict"] = True
                previous["last3f"] = None
            elif previous["last3f"] is None and last3f is not None and not previous["last3f_conflict"]:
                previous["last3f"] = last3f

        for runner in runners.values():
            style = runner["style"]
            finish = runner["finish"]
            if runner["conflict"] or not style or finish is None:
                continue
            individual_last3f = runner["last3f"]
            relative_last3f = (
                round(individual_last3f - race_last3f, 2)
                if individual_last3f is not None and race_last3f is not None
                else None
            )
            grouped[(style, pace["pace_shape"])].append((
                runner["row"], finish, field_size, individual_last3f, relative_last3f
            ))

    results = []
    style_order = {"逃げ": 0, "先行": 1, "差し": 2, "追込": 3}
    pace_order = {"前半速い": 0, "ほぼ均等": 1, "後半速い": 2}
    for (style, pace_shape), outcomes in sorted(
        grouped.items(), key=lambda item: (style_order[item[0][0]], pace_order[item[0][1]])
    ):
        starts = len(outcomes)
        if starts < min_starts:
            continue
        wins = sum(1 for _, finish, _, _, _ in outcomes if finish == 1)
        top3 = sum(1 for _, finish, _, _, _ in outcomes if finish <= 3)
        normalized = [100.0 * (field_size - finish) / (field_size - 1)
                      for _, finish, field_size, _, _ in outcomes]
        individual_last3fs = [
            value for _, _, _, value, _ in outcomes if value is not None and value > 0
        ]
        relative_last3f_deltas = [
            value for _, _, _, _, value in outcomes if value is not None
        ]
        results.append({
            "running_style": style,
            "pace_shape": pace_shape,
            "starts": starts,
            "wins": wins,
            "top3": top3,
            "win_rate": round(wins / starts, 4),
            "top3_rate": round(top3 / starts, 4),
            "average_field_normalized_finish_score": round(mean(normalized), 1),
            "individual_last3f_sample_count": len(individual_last3fs),
            "average_individual_last3f": round(mean(individual_last3fs), 2) if individual_last3fs else None,
            "race_relative_last3f_sample_count": len(relative_last3f_deltas),
            "average_individual_minus_race_last3f": (
                round(mean(relative_last3f_deltas), 2) if relative_last3f_deltas else None
            ),
            "median_individual_last3f": round(median(individual_last3fs), 2) if individual_last3fs else None,
            "sample_sufficient": starts >= max(min_starts, 10),
            "interpretation": "過去レースの記述統計です。少数標本や条件差があるため、将来の勝率を示すものではありません。",
        })
    return results


def summarize_class_running_style_pace_performance(
    records: Iterable[dict[str, Any]],
    *,
    min_starts: int = 3,
) -> list[dict[str, Any]]:
    """Compare running-style outcomes by the exact one-win and two-win classes.

    Whitespace is normalized and age-prefixed official labels are mapped by
    their exact class suffix. Conflicting class metadata is excluded.
    """
    if isinstance(min_starts, bool) or not isinstance(min_starts, int) or min_starts < 1:
        raise ValueError("min_starts must be a positive integer")

    def canonical_class(value: Any) -> str | None:
        normalized = re.sub(r"\\s+", "", str(value or ""))
        if normalized.endswith("1勝クラス"):
            return "1勝クラス"
        if normalized.endswith("2勝クラス"):
            return "2勝クラス"
        return None

    races: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        source_url = str(row.get("source_url") or "").strip()
        if date and track and race_number:
            races[(source_url, date, track, race_number)].append(row)

    class_rows: dict[str, list[dict[str, Any]]] = {"1勝クラス": [], "2勝クラス": []}
    for rows in races.values():
        labels = {
            canonical_class(row.get("race_class") or row.get("class"))
            for row in rows
            if row.get("race_class") not in (None, "") or row.get("class") not in (None, "")
        }
        if len(labels) != 1:
            continue
        label = next(iter(labels))
        if label not in class_rows:
            continue
        if any(
            row.get("race_class") not in (None, "")
            and row.get("class") not in (None, "")
            and canonical_class(row["race_class"]) != canonical_class(row["class"])
            for row in rows
        ):
            continue
        class_rows[label].extend(rows)

    results = []
    for label in ("1勝クラス", "2勝クラス"):
        for item in summarize_running_style_pace_performance(
            class_rows[label], min_starts=min_starts
        ):
            results.append({"race_class": label, **item})
    return results

def summarize_races(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate runner rows into race-level summaries without guessing missing data."""
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        race_number = str(row.get("race_number") or "").strip()
        if not race_number:
            continue
        key = (
            str(row.get("source_url") or "").strip(),
            str(row.get("date") or "").strip(),
            str(row.get("track") or "").strip(),
            race_number,
        )
        grouped[key].append(row)

    summaries = []
    for key, rows in grouped.items():
        placed = [row for row in rows if (_number(row.get("finish")) or 0) > 0]
        winners = [row for row in placed if _number(row.get("finish")) == 1]
        top_three = [row for row in placed if _number(row.get("finish")) in (1, 2, 3)]
        warnings = sorted({
            warning
            for row in rows
            for warning in (row.get("race_validation_warnings") if isinstance(row.get("race_validation_warnings"), list) else [])
            if isinstance(warning, str)
        })
        first = rows[0]
        summaries.append({
            "source_url": key[0] or None,
            "date": key[1] or None,
            "track": key[2] or None,
            "race_number": int(key[3]) if key[3].isdigit() else key[3],
            "race_name": first.get("race_name"),
            "surface": first.get("surface"),
            "distance": first.get("distance"),
            "going": first.get("going"),
            "starters": len(rows),
            "placed_starters": len(placed),
            "unplaced_starters": len(rows) - len(placed),
            "winner_count": len(winners),
            "winner_names": [str(row.get("horse_name") or "") for row in winners if row.get("horse_name")],
            "winning_time_seconds": _number(winners[0].get("finish_time_seconds")) if len(winners) == 1 else None,
            "top_three": [
                {"finish": _number(row.get("finish")), "horse_number": row.get("horse_number"),
                 "horse_name": row.get("horse_name"), "finish_time": row.get("finish_time")}
                for row in sorted(top_three, key=lambda row: (_number(row.get("finish")) or 99, _number(row.get("horse_number")) or 99))
            ],
            "race_last3f": _number(first.get("race_last3f")),
            "race_lap_times": first.get("race_lap_times") if isinstance(first.get("race_lap_times"), list) else None,
            "pace_analysis": summarize_race_pace(first.get("race_lap_times"), first.get("distance")),
            "validation_warnings": warnings,
        })
    return sorted(summaries, key=lambda race: (
        str(race.get("date") or ""), str(race.get("track") or ""),
        int(race["race_number"]) if str(race.get("race_number", "")).isdigit() else 0
    ), reverse=True)

def summarize_race_conditions(
    records: Iterable[dict[str, Any]],
    *,
    dimension: str = "track",
    min_races: int = 3,
) -> list[dict[str, Any]]:
    """Summarize race-level averages by track/course/distance band/going.

    Each race is counted once, not once per runner. Missing condition values
    and missing measurements are excluded rather than inferred.
    """
    allowed = {"track", "surface", "distance_band", "going"}
    if dimension not in allowed:
        raise ValueError(f"unsupported race condition dimension: {dimension}")
    if isinstance(min_races, bool) or not isinstance(min_races, int) or min_races < 1:
        raise ValueError("min_races must be a positive integer")
    races = summarize_races(records)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for race in races:
        value = distance_band(race.get("distance")) if dimension == "distance_band" else race.get(dimension)
        value = str(value or "").strip()
        if value:
            grouped[value].append(race)

    result = []
    for condition, items in grouped.items():
        if len(items) < min_races:
            continue
        starters = [_number(item.get("starters")) for item in items]
        winning_times = [_number(item.get("winning_time_seconds")) for item in items]
        last3fs = [_number(item.get("race_last3f")) for item in items]
        result.append({
            "condition": condition,
            "races": len(items),
            "average_starters": round(mean(v for v in starters if v is not None), 1) if any(v is not None for v in starters) else None,
            "average_winning_time_seconds": round(mean(v for v in winning_times if v is not None), 2) if any(v is not None for v in winning_times) else None,
            "average_race_last3f": round(mean(v for v in last3fs if v is not None), 2) if any(v is not None for v in last3fs) else None,
            "warning_races": sum(1 for item in items if item.get("validation_warnings")),
        })
    return sorted(result, key=lambda item: (-item["races"], item["condition"]))




def summarize_relative_last3f(
    records: Iterable[dict[str, Any]],
    *,
    min_race_runners: int = 3,
    min_condition_starts: int = 3,
) -> list[dict[str, Any]]:
    """Summarize each horse's last-3F rank relative to runners in the same race.

    A race is ranked only when every declared runner is present, field size is
    consistent, and every finisher has a valid individual last-3F. Explicitly
    recorded non-finishers are included in the field check but are not ranked.
    Ties receive average ranks.
    """
    if min_race_runners < 2:
        raise ValueError("min_race_runners must be at least 2")
    if min_condition_starts < 1:
        raise ValueError("min_condition_starts must be at least 1")

    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    records = [
        row for row in records
        if _registration_number(row.get("horse_registration_number")) not in conflicted_registrations
        and _horse_profile_id(row.get("horse_profile_id")) not in conflicted_profiles
    ]

    races: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        if not (date and track and race_number):
            continue
        # Different official PDFs can describe the same race. Group by the
        # official race identity, not by source URL, to avoid duplicate starts.
        races[(date, track, race_number)].append(row)

    scored: list[dict[str, Any]] = []
    for race_rows in races.values():
        runners = _deduplicate_runner_records(race_rows)
        if len(runners) < min_race_runners:
            continue

        field_sizes = [_number(row.get("field_size")) for row in runners]
        if any(size is None or not size.is_integer() for size in field_sizes):
            continue
        if len(set(field_sizes)) != 1 or int(field_sizes[0]) != len(runners):
            continue

        finishers = [row for row in runners if _normalized_finish_score(row) is not None]
        explicit_nonfinishers = [
            row for row in runners if str(row.get("result_status") or "").strip()
        ]
        if (
            len(finishers) < min_race_runners
            or len(finishers) + len(explicit_nonfinishers) != len(runners)
        ):
            continue

        ranked = []
        invalid_finisher_time = False
        for index, row in enumerate(finishers):
            value = _individual_last3f(row)
            if value is None or value <= 0:
                invalid_finisher_time = True
                break
            ranked.append((float(value), index))
        if invalid_finisher_time:
            continue
        ranked.sort()

        ranks: dict[int, float] = {}
        pos = 0
        while pos < len(ranked):
            end = pos + 1
            while end < len(ranked) and ranked[end][0] == ranked[pos][0]:
                end += 1
            average_rank = ((pos + 1) + end) / 2
            for _, index in ranked[pos:end]:
                ranks[index] = average_rank
            pos = end
        for index, row in enumerate(finishers):
            score = 100.0 * (len(finishers) - ranks[index]) / (len(finishers) - 1)
            scored.append({**row, "relative_last3f_score": score})

    horses: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, str, str]] = set()
    for row in scored:
        runner_key = _race_runner_identity(row)
        if runner_key is not None:
            if runner_key in seen:
                continue
            seen.add(runner_key)
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        # Horse names are not unique. Keep unverified runners in the race
        # comparison above, but never create a longitudinal horse summary
        # unless an official registration number or profile ID is available.
        if not registration and not profile_id:
            continue
        identity = (
            ("registration", registration) if registration else
            ("profile", profile_id)
        )
        horses[identity].append(row)

    results = []
    dimensions = {
        "track": "track",
        "surface": "surface",
        "distance_band": "distance_band",
        "going": "going",
        "surface_going": "surface_going",
        "track_surface_distance": "track_surface_distance",
    }
    for identity, rows in sorted(horses.items()):
        prepared = []
        for row in rows:
            item = dict(row)
            band = distance_band(row.get("distance"))
            if band:
                item["distance_band"] = band
            if row.get("surface") and row.get("going"):
                item["surface_going"] = f'{row["surface"]}・{row["going"]}'
            distance = _number(row.get("distance"))
            if row.get("track") and row.get("surface") and distance is not None and distance.is_integer():
                item["track_surface_distance"] = f'{row["track"]} {row["surface"]} {int(distance)}m'
            prepared.append(item)

        conditions = {}
        for label, field in dimensions.items():
            groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for row in prepared:
                condition = str(row.get(field) or "").strip()
                if condition:
                    groups[condition].append(row)
            summaries = []
            for condition, items in groups.items():
                if len(items) < min_condition_starts:
                    continue
                times = []
                for item in items:
                    numeric_value = _individual_last3f(item)
                    if numeric_value is not None and numeric_value > 0:
                        times.append(numeric_value)
                summaries.append({
                    "condition": condition,
                    "sample_count": len(items),
                    "average_relative_score": round(mean(item["relative_last3f_score"] for item in items), 1),
                    "average_individual_last3f": round(mean(times), 2) if times else None,
                })
            conditions[label] = sorted(
                summaries, key=lambda item: (-item["sample_count"], item["condition"])
            )
        profile_id = next(
            (value for row in rows if (value := _horse_profile_id(row.get("horse_profile_id")))),
            None,
        )
        results.append({
            "horse_name": str(rows[0].get("horse_name") or "").strip(),
            "horse_registration_number": identity[1] if identity[0] == "registration" else None,
            "horse_profile_id": profile_id,
            "identity_basis": (
                "official_registration_number" if identity[0] == "registration" else
                "official_horse_profile_id" if identity[0] == "profile" else "horse_name_only"
            ),
            "identity_verified": identity[0] in {"registration", "profile"},
            "comparable_starts": len(rows),
            "average_relative_score": round(mean(row["relative_last3f_score"] for row in rows), 1),
            "conditions": conditions,
            "warning": "同一レース内の個別上がり3F順位を0〜100点に換算した相対指数です。異なるレース間の走破速度や勝率を示すものではありません。",
        })
    return results

def integrated_condition_last3f_score(
    horse_records: Iterable[dict[str, Any]],
    race_records: Iterable[dict[str, Any]],
    target_conditions: dict[str, Any],
    *,
    horse_registration_number: str | None = None,
    horse_profile_id: str | None = None,
    horse_name: str | None = None,
    min_condition_starts: int = 3,
    prior_strength: float = 5.0,
    relative_last3f_weight: float = 0.2,
) -> dict[str, Any]:
    """Combine condition-adjusted placing with same-race relative last-3F.

    race_records must contain the target horse and its competitors for each
    race. Relative last-3F is included only when a matching condition has
    enough comparable starts; otherwise the placing-based score is unchanged.
    This descriptive index is not a win probability.
    """
    if not 0 <= relative_last3f_weight <= 1:
        raise ValueError("relative_last3f_weight must be between 0 and 1")
    if min_condition_starts < 1:
        raise ValueError("min_condition_starts must be at least 1")

    base = condition_adjusted_performance_score(
        horse_records, target_conditions,
        min_condition_starts=min_condition_starts,
        prior_strength=prior_strength,
    )
    if base["score"] is None:
        return {
            **base,
            "relative_last3f_score": None,
            "relative_last3f_sample_count": 0,
            "relative_last3f_condition": None,
            "integrated": False,
        }

    registration = _registration_number(horse_registration_number)
    profile_id = _horse_profile_id(horse_profile_id)
    name = str(horse_name or "").strip()
    if not registration and not profile_id and not name:
        return {
            **base,
            "relative_last3f_score": None,
            "relative_last3f_sample_count": 0,
            "relative_last3f_condition": None,
            "integrated": False,
        }

    summaries = summarize_relative_last3f(
        race_records, min_condition_starts=min_condition_starts
    )
    target = next((
        item for item in summaries
        if (registration and item["horse_registration_number"] == registration)
        or (profile_id and item["horse_profile_id"] == profile_id)
        or (
            not registration and not profile_id
            and not item["horse_registration_number"]
            and not item["horse_profile_id"]
            and item["horse_name"] == name
        )
    ), None)
    if target is None:
        return {
            **base,
            "relative_last3f_score": None,
            "relative_last3f_sample_count": 0,
            "relative_last3f_condition": None,
            "integrated": False,
        }

    conditions = target_conditions or {}
    surface = str(conditions.get("surface") or "").strip()
    track = str(conditions.get("track") or "").strip()
    going = str(conditions.get("going") or "").strip()
    distance = _number(conditions.get("distance"))
    band = distance_band(distance)
    exact_distance = int(distance) if distance is not None and distance.is_integer() else None
    candidates = []
    if track and surface and exact_distance is not None:
        candidates.append(("track_surface_distance", f"{track} {surface} {exact_distance}m", "競馬場・芝ダート・距離"))
    if surface and band:
        candidates.append(("surface", surface, "芝ダート"))
        candidates.append(("distance_band", band, "距離帯"))
    if surface and going:
        candidates.append(("surface_going", f"{surface}・{going}", "芝ダート・馬場状態"))
    if track:
        candidates.append(("track", track, "競馬場"))
    if surface:
        candidates.append(("surface", surface, "芝ダート"))
    if band:
        candidates.append(("distance_band", band, "距離帯"))
    if going:
        candidates.append(("going", going, "馬場状態"))

    selected = None
    for dimension, condition, label in candidates:
        match = next((
            item for item in target["conditions"].get(dimension, [])
            if item["condition"] == condition
            and item["sample_count"] >= min_condition_starts
        ), None)
        if match is not None:
            selected = (label, match)
            break

    if selected is None or relative_last3f_weight == 0:
        return {
            **base,
            "relative_last3f_score": None,
            "relative_last3f_sample_count": 0,
            "relative_last3f_condition": None,
            "integrated": False,
        }

    label, relative = selected
    relative_score = relative["average_relative_score"]
    combined = (
        base["score"] * (1 - relative_last3f_weight)
        + relative_score * relative_last3f_weight
    )
    return {
        **base,
        "score": round(combined, 1),
        "placing_condition_score": base["score"],
        "relative_last3f_score": relative_score,
        "relative_last3f_sample_count": relative["sample_count"],
        "relative_last3f_condition": label,
        "relative_last3f_weight": relative_last3f_weight,
        "integrated": True,
        "confidence": "高め" if relative["sample_count"] >= 10 and base["confidence"] == "高め" else "中程度",
    }



def _normalized_finish_score(row: dict[str, Any]) -> float | None:
    """Return a field-size-normalized placing score for a valid result row."""
    finish = _number(row.get("finish"))
    field_size = _number(row.get("field_size"))
    if (finish is None or field_size is None or not finish.is_integer()
            or not field_size.is_integer() or field_size <= 1
            or finish < 1 or finish > field_size):
        return None
    return 100.0 * (field_size - finish) / (field_size - 1)


def _normalized_integrated_score(row: dict[str, Any]) -> float | None:
    """Score official finishers normally and explicit started non-finishers as zero.

    Only JRA result statuses that prove the horse started (競走中止, 失格)
    receive zero. Scratches, exclusions, unknown statuses and missing rows
    remain unscored rather than being guessed.
    """
    placing = _normalized_finish_score(row)
    if placing is not None:
        return placing
    status = str(row.get("result_status") or "").strip()
    field_size = _number(row.get("field_size"))
    if (
        status in {"競走中止", "失格"}
        and field_size is not None
        and field_size.is_integer()
        and field_size > 1
    ):
        return 0.0
    return None


def _integrated_performance_score(records: Iterable[dict[str, Any]]) -> float | None:
    """Recent field-normalized form, including only explicit started non-finishers."""
    valid = []
    for row in records:
        score = _normalized_integrated_score(row)
        if score is not None:
            valid.append((str(row.get("date") or ""), score))
    valid.sort(key=lambda item: item[0], reverse=True)
    recent = valid[:BASELINE_RECENT_LIMIT]
    if not recent:
        return None
    weights = list(range(len(recent), 0, -1))
    return round(
        sum(score * weight for (_, score), weight in zip(recent, weights)) / sum(weights),
        1,
    )


def _normalize_runner_name(value: Any) -> str:
    """Normalize official runner names for exact cross-source corroboration."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))


def _race_runner_identity(row: dict[str, Any]) -> tuple[str, str, str, str] | None:
    """Identify a runner within a race using horse number plus exact normalized name."""
    date = str(row.get("date") or "").strip()
    track = str(row.get("track") or "").strip()
    race_number = str(row.get("race_number") or "").strip()
    if not (date and track and race_number):
        return None

    horse_number = _number(row.get("horse_number"))
    name = _normalize_runner_name(row.get("horse_name"))
    if horse_number is not None and horse_number.is_integer() and horse_number > 0:
        # Do not merge records on horse number alone: the name must corroborate it.
        if not name:
            return None
        runner = f"number:{int(horse_number)}|name:{name}"
    else:
        registration = _registration_number(row.get("horse_registration_number"))
        runner = (
            "registration:" + registration if registration else
            "name:" + name if name else ""
        )
    return (date, track, race_number, runner) if runner else None


def _merge_runner_records(
    existing: dict[str, Any],
    incoming: dict[str, Any],
) -> dict[str, Any]:
    """Fill missing runner fields from a duplicate official-source row."""
    # Capture legacy values before merging race-level fields from another source.
    current_time = _individual_last3f(existing)
    incoming_time = _individual_last3f(incoming)
    merged = dict(existing)
    for field, value in incoming.items():
        current = merged.get(field)
        if (current is None or current == "") and value is not None and value != "":
            merged[field] = value

    # Prefer a valid placing pair when the first source has incomplete values.
    if (_normalized_finish_score(merged) is None
            and _normalized_finish_score(incoming) is not None):
        merged["finish"] = incoming.get("finish")
        merged["field_size"] = incoming.get("field_size")

    if current_time is not None:
        merged["individual_last3f"] = current_time
    elif incoming_time is not None:
        merged["individual_last3f"] = incoming_time

    return merged


def _deduplicate_runner_records(
    records: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge cross-source duplicates but discard same-source or untraceable duplicates.

    Repeated runner identities within one PDF are ambiguous: they may hide a
    missing runner or a bad horse-number read. Do not let them contribute to
    placing or relative last-3F statistics.
    """
    rows: list[dict[str, Any] | None] = []
    seen: dict[tuple[str, str, str, str], int] = {}
    sources: dict[tuple[str, str, str, str], set[str]] = {}
    ambiguous: set[tuple[str, str, str, str]] = set()

    for row in records:
        key = _race_runner_identity(row)
        if key is None:
            rows.append(row)
            continue
        if key in ambiguous:
            continue

        source = str(row.get("source_url") or "").strip()
        if key not in seen:
            seen[key] = len(rows)
            sources[key] = {source} if source else set()
            rows.append(row)
            continue

        known_sources = sources[key]
        if not source or not known_sources or source in known_sources:
            rows[seen[key]] = None
            ambiguous.add(key)
            continue

        known_sources.add(source)
        index = seen[key]
        existing = rows[index]
        if existing is not None:
            rows[index] = _merge_runner_records(existing, row)

    return [row for row in rows if row is not None]


def _score_condition_component(
    rows: list[dict[str, Any]],
    candidates: list[tuple[str, Any]],
    baseline: float,
    *,
    min_starts: int,
    prior_strength: float,
) -> dict[str, Any]:
    """Choose the most specific supported condition and shrink it to baseline."""
    for label, matches in candidates:
        scores = [
            score for row in rows
            if matches(row)
            and (score := _normalized_integrated_score(row)) is not None
        ]
        if len(scores) < min_starts:
            continue
        raw_score = mean(scores)
        adjusted = (
            (raw_score * len(scores) + baseline * prior_strength)
            / (len(scores) + prior_strength)
        )
        return {
            "score": round(adjusted, 1),
            "raw_score": round(raw_score, 1),
            "sample_count": len(scores),
            "matched_condition": label,
        }
    return {
        "score": None,
        "raw_score": None,
        "sample_count": 0,
        "matched_condition": None,
    }


def integrated_horse_performance_score(
    horse_records: Iterable[dict[str, Any]],
    race_records: Iterable[dict[str, Any]],
    target_conditions: dict[str, Any],
    *,
    horse_registration_number: str | None = None,
    horse_profile_id: str | None = None,
    horse_name: str | None = None,
    min_condition_starts: int = 3,
    prior_strength: float = 5.0,
    placing_weight: float = 0.4,
    distance_weight: float = 0.2,
    going_weight: float = 0.2,
    relative_last3f_weight: float = 0.2,
    forward_position_weight: float = 0.0,
) -> dict[str, Any]:
    """Integrate the four documented factors; forward position is an opt-in fifth factor.

    Distance and going are evaluated independently so one supported condition
    cannot hide the other. Each condition score is shrunk toward overall form;
    relative last-3F and forward position are shrunk toward a neutral 50. Missing components are
    omitted and the remaining weights are renormalized. Forward position is
    excluded by default and can be enabled explicitly with a positive weight.
    This is a descriptive index, not a win probability.
    """
    if (
        isinstance(min_condition_starts, bool)
        or not isinstance(min_condition_starts, int)
        or min_condition_starts < 1
    ):
        raise ValueError("min_condition_starts must be a positive integer")
    if not isinstance(prior_strength, (int, float)) or not isfinite(prior_strength) or prior_strength < 0:
        raise ValueError("prior_strength must be a finite non-negative number")

    weights = {
        "placing": placing_weight,
        "distance": distance_weight,
        "going": going_weight,
        "relative_last3f": relative_last3f_weight,
        "forward_position": forward_position_weight,
    }
    if any(
        not isinstance(weight, (int, float)) or not isfinite(weight) or weight < 0
        for weight in weights.values()
    ):
        raise ValueError("component weights must be finite non-negative numbers")
    if placing_weight <= 0:
        raise ValueError("placing_weight must be greater than zero")

    # Exclude every record attached to a contradictory official identity
    # before deduplicating or calculating the horse-specific baseline.
    horse_records = list(horse_records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(horse_records)
    safe_horse_records = [
        row for row in horse_records
        if _registration_number(row.get("horse_registration_number")) not in conflicted_registrations
        and _horse_profile_id(row.get("horse_profile_id")) not in conflicted_profiles
    ]
    # Merge only traceable cross-source duplicates; same-source duplicates are ambiguous.
    rows = _deduplicate_runner_records(safe_horse_records)

    valid_rows = [row for row in rows if _normalized_integrated_score(row) is not None]
    baseline = _integrated_performance_score(valid_rows)
    baseline_count = len(valid_rows)
    baseline_used_count = min(BASELINE_RECENT_LIMIT, baseline_count)
    if baseline is None:
        return {
            "score": None,
            "baseline_score": None,
            "placing_score": None,
            "baseline_sample_count": 0,
            "baseline_used_sample_count": 0,
            "distance_score": None,
            "distance_raw_score": None,
            "distance_sample_count": 0,
            "distance_condition": None,
            "going_score": None,
            "going_raw_score": None,
            "going_sample_count": 0,
            "going_condition": None,
            "relative_last3f_score": None,
            "relative_last3f_raw_score": None,
            "relative_last3f_sample_count": 0,
            "relative_last3f_condition": None,
            "forward_position_score": None,
            "forward_position_raw_score": None,
            "forward_position_sample_count": 0,
            "forward_position_condition": None,
            "component_weights": {},
            "components_used": [],
            "component_coverage_count": 0,
            "component_coverage_total": 4 + int(forward_position_weight > 0),
            "component_coverage_ratio": 0.0,
            "integrated": False,
            "confidence": "判定材料不足",
        }

    # A neutral 50-point prior prevents one or two starts from dominating.
    placing_score = round(
        (baseline * baseline_used_count + 50.0 * prior_strength)
        / (baseline_used_count + prior_strength),
        1,
    )
    target = target_conditions if isinstance(target_conditions, dict) else {}
    surface = str(target.get("surface") or "").strip()
    going = str(target.get("going") or "").strip()
    distance = _number(target.get("distance"))
    exact_distance = (
        int(distance) if distance is not None and distance.is_integer() else None
    )
    band = distance_band(distance)

    distance_candidates: list[tuple[str, Any]] = []
    if surface and exact_distance is not None:
        distance_candidates.append((
            "芝ダート・同距離",
            lambda row: row.get("surface") == surface
            and _number(row.get("distance")) == exact_distance,
        ))
    if surface and band:
        distance_candidates.append((
            "芝ダート・距離帯",
            lambda row: row.get("surface") == surface
            and distance_band(row.get("distance")) == band,
        ))
    if exact_distance is not None:
        distance_candidates.append((
            "同距離",
            lambda row: _number(row.get("distance")) == exact_distance,
        ))
    if band:
        distance_candidates.append((
            "距離帯",
            lambda row: distance_band(row.get("distance")) == band,
        ))

    going_candidates: list[tuple[str, Any]] = []
    if surface and going:
        going_candidates.append((
            "芝ダート・馬場状態",
            lambda row: row.get("surface") == surface and row.get("going") == going,
        ))
    if going:
        going_candidates.append((
            "馬場状態",
            lambda row: row.get("going") == going,
        ))

    distance_component = _score_condition_component(
        valid_rows, distance_candidates, baseline,
        min_starts=min_condition_starts, prior_strength=prior_strength,
    )
    going_component = _score_condition_component(
        valid_rows, going_candidates, baseline,
        min_starts=min_condition_starts, prior_strength=prior_strength,
    )

    registration = _registration_number(horse_registration_number)
    profile_id = _horse_profile_id(horse_profile_id)
    name = str(horse_name or "").strip()
    relative_component = {
        "score": None,
        "raw_score": None,
        "sample_count": 0,
        "matched_condition": None,
    }
    if registration or profile_id or name:
        relative_summaries = summarize_relative_last3f(
            race_records, min_condition_starts=min_condition_starts
        )
        matching_summaries = [
            item for item in relative_summaries
            if _matches_horse_summary(item, registration, profile_id, name)
        ]
        # Two separate partial-ID summaries cannot prove that both IDs belong
        # to the same horse; omit the component instead of choosing the first.
        horse_summary = matching_summaries[0] if len(matching_summaries) == 1 else None
        if horse_summary is not None:
            track = str(target.get("track") or "").strip()
            relative_candidates = []
            if track and surface and exact_distance is not None:
                relative_candidates.append((
                    "競馬場・芝ダート・距離",
                    "track_surface_distance",
                    f"{track} {surface} {exact_distance}m",
                ))
            if surface and going:
                relative_candidates.append((
                    "芝ダート・馬場状態",
                    "surface_going",
                    f"{surface}・{going}",
                ))
            if band:
                relative_candidates.append(("距離帯", "distance_band", band))
            if going:
                relative_candidates.append(("馬場状態", "going", going))
            if track:
                relative_candidates.append(("競馬場", "track", track))
            if surface:
                relative_candidates.append(("芝ダート", "surface", surface))

            selected = None
            for label, dimension, condition in relative_candidates:
                match = next((
                    item for item in horse_summary["conditions"].get(dimension, [])
                    if item["condition"] == condition
                    and item["sample_count"] >= min_condition_starts
                ), None)
                if match is not None:
                    selected = (label, match)
                    break
            if selected is not None:
                label, match = selected
                raw_score = float(match["average_relative_score"])
                sample_count = int(match["sample_count"])
                adjusted = (
                    (raw_score * sample_count + 50.0 * prior_strength)
                    / (sample_count + prior_strength)
                )
                relative_component = {
                    "score": round(adjusted, 1),
                    "raw_score": round(raw_score, 1),
                    "sample_count": sample_count,
                    "matched_condition": label,
                }

    forward_position_component = {"score": None, "raw_score": None, "sample_count": 0, "matched_condition": None}
    if registration or profile_id or name:
        forward_summaries = summarize_forward_position(race_records, min_starts=min_condition_starts)
        matching_forward = [item for item in forward_summaries if _matches_horse_summary(item, registration, profile_id, name)]
        forward_summary = matching_forward[0] if len(matching_forward) == 1 else None
        if forward_summary is not None and forward_summary["sample_count"] >= min_condition_starts:
            raw_score = float(forward_summary["average_forward_position_score"])
            sample_count = int(forward_summary["sample_count"])
            adjusted = (raw_score * sample_count + 50.0 * prior_strength) / (sample_count + prior_strength)
            forward_position_component = {"score": round(adjusted, 1), "raw_score": round(raw_score, 1), "sample_count": sample_count, "matched_condition": "過去の3コーナー位置"}

    components = {
        "placing": (placing_score, placing_weight, baseline_count),
        "distance": (
            distance_component["score"], distance_weight,
            distance_component["sample_count"],
        ),
        "going": (
            going_component["score"], going_weight,
            going_component["sample_count"],
        ),
        "relative_last3f": (
            relative_component["score"], relative_last3f_weight,
            relative_component["sample_count"],
        ),
        "forward_position": (
            forward_position_component["score"], forward_position_weight,
            forward_position_component["sample_count"],
        ),
    }
    available = {
        key: (score, weight, count)
        for key, (score, weight, count) in components.items()
        if score is not None and weight > 0
    }
    total_weight = sum(weight for _, weight, _ in available.values())
    component_weights = {
        key: round(weight / total_weight, 4)
        for key, (_, weight, _) in available.items()
    }
    combined = sum(
        float(score) * weight for score, weight, _ in available.values()
    ) / total_weight
    extra_counts = [
        count for key, (_, _, count) in available.items() if key != "placing"
    ]
    components_used = list(available)
    component_coverage_total = 4 + int(forward_position_weight > 0)
    if not extra_counts:
        confidence = "低め" if baseline_used_count < 3 else "総合成績のみ"
    else:
        minimum_sample = min([baseline_used_count, *extra_counts])
        confidence = "高め" if minimum_sample >= 10 else (
            "中程度" if minimum_sample >= 5 else "低め"
        )
        if len(components_used) < 4 and confidence == "高め":
            confidence = "中程度"
        if len(components_used) == 2 and confidence == "中程度":
            confidence = "低め"

    return {
        "score": round(combined, 1),
        "baseline_score": baseline,
        "placing_score": placing_score,
        "baseline_sample_count": baseline_count,
        "baseline_used_sample_count": baseline_used_count,
        "distance_score": distance_component["score"],
        "distance_raw_score": distance_component["raw_score"],
        "distance_sample_count": distance_component["sample_count"],
        "distance_condition": distance_component["matched_condition"],
        "going_score": going_component["score"],
        "going_raw_score": going_component["raw_score"],
        "going_sample_count": going_component["sample_count"],
        "going_condition": going_component["matched_condition"],
        "relative_last3f_score": relative_component["score"],
        "relative_last3f_raw_score": relative_component["raw_score"],
        "relative_last3f_sample_count": relative_component["sample_count"],
        "relative_last3f_condition": relative_component["matched_condition"],
        "forward_position_score": forward_position_component["score"],
        "forward_position_raw_score": forward_position_component["raw_score"],
        "forward_position_sample_count": forward_position_component["sample_count"],
        "forward_position_condition": forward_position_component["matched_condition"],
        "component_weights": component_weights,
        "components_used": components_used,
        "component_coverage_count": len(components_used),
        "component_coverage_total": component_coverage_total,
        "component_coverage_ratio": round(len(components_used) / component_coverage_total, 2),
        "integrated": len(components_used) > 1,
        "confidence": confidence,
        "identity_basis": (
            "official_registration_number" if registration else
            "official_horse_profile_id" if profile_id else
            "horse_name_only" if name else "unverified"
        ),
        "warning": (
            "着順成績は50点を基準に標本数で縮約し、距離・馬場状態・個別上がり3Fを統合した説明用指数です。"
            "不足した要素は除外して残りの重みを再配分します。3コーナー位置はテンの速さそのものを示しません。勝率や将来の着順予測ではありません。"
        ),
    }


def summarize_horse_condition_profiles(
    records: Iterable[dict[str, Any]],
    *,
    min_starts: int = 3,
) -> list[dict[str, Any]]:
    """Return per-horse condition performance using consistent identity keys.

    Profiles cover track, surface, distance band, going, surface+going, and
    track+surface+distance. Conditions below min_starts are omitted. Unknown
    condition values are never inferred.
    """
    if min_starts < 1:
        raise ValueError("min_starts must be at least 1")
    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    seen_runners: set[tuple[str, str, str, str, str]] = set()
    for row in records:
        # Match summarize_horses: suppress duplicate imports only when the
        # complete source/race/runner identity is available.
        source = str(row.get("source_url") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        horse_number = str(row.get("horse_number") or "").strip()
        race_date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        if all((source, race_number, horse_number, race_date, track)):
            runner_key = (source, race_date, track, race_number, horse_number)
            if runner_key in seen_runners:
                continue
            seen_runners.add(runner_key)
        name = str(row.get("horse_name") or "").strip()
        if not name:
            continue
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration in conflicted_registrations or profile_id in conflicted_profiles:
            continue
        if registration:
            identity = ("registration", registration)
        elif profile_id:
            identity = ("profile_id", profile_id)
        else:
            # A display name is not a stable horse identity. Do not create
            # longitudinal condition profiles without an official identifier.
            continue
        grouped[identity].append(row)

    profiles = []
    for identity, rows in sorted(grouped.items()):
        prepared = []
        for row in rows:
            distance = distance_band(row.get("distance"))
            item = dict(row)
            if distance:
                item["distance_band"] = distance
            if row.get("surface") and row.get("going"):
                item["surface_going"] = f'{row["surface"]}・{row["going"]}'
            if row.get("track") and row.get("surface") and _number(row.get("distance")):
                item["track_surface_distance"] = (
                    f'{row["track"]} {row["surface"]} {int(_number(row["distance"]))}m'
                )
            prepared.append(item)
        dimensions = {
            "track": "track",
            "surface": "surface",
            "distance_band": "distance_band",
            "going": "going",
            "surface_going": "surface_going",
            "track_surface_distance": "track_surface_distance",
        }
        profiles.append({
            "horse_name": str(rows[0].get("horse_name") or "").strip(),
            "horse_registration_number": identity[1] if identity[0] == "registration" else None,
            "horse_profile_id": identity[1] if identity[0] == "profile_id" else None,
            "identity_basis": (
                "official_registration_number" if identity[0] == "registration"
                else "official_horse_profile_id" if identity[0] == "profile_id"
                else "horse_name_only"
            ),
            "identity_verified": identity[0] in {"registration", "profile_id"},
            "starts": len(rows),
            "conditions": {
                label: summarize_conditions(prepared, field, min_starts=min_starts)
                for label, field in dimensions.items()
            },
        })
    return profiles



def summarize_frame_track_bias(
    records: Iterable[dict[str, Any]],
    *,
    min_starts: int = 30,
    min_races: int = 10,
) -> list[dict[str, Any]]:
    """Summarize official frame-number performance only from complete race fields.

    Groups are separated by track, surface, distance band, and going. Frame
    bands are fixed to JRA frame numbers (1-2 inner, 3-6 middle, 7-8 outer).
    A race is accepted only when every declared runner has a unique, valid
    horse number and a valid frame number. Small samples are suppressed.
    This is descriptive evidence, not a prediction or a claim of causal bias.
    """
    if (
        isinstance(min_starts, bool) or not isinstance(min_starts, int) or min_starts < 1
        or isinstance(min_races, bool) or not isinstance(min_races, int) or min_races < 1
    ):
        raise ValueError("minimum starts and races must be positive integers")

    races: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        date = str(row.get("date") or "").strip()
        track = str(row.get("track") or "").strip()
        race_number = str(row.get("race_number") or "").strip()
        if date and track and race_number:
            races[(date, track, race_number)].append(row)

    grouped: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for (date, track, race_number), rows in races.items():
        field_values = [_number(row.get("field_size")) for row in rows]
        if not field_values or any(
            value is None or not value.is_integer() or value < 9
            for value in field_values
        ):
            continue
        field_size = int(field_values[0])
        if any(int(value) != field_size for value in field_values) or len(rows) != field_size:
            continue

        by_horse_number: dict[int, dict[str, Any]] = {}
        valid_race = True
        for row in rows:
            horse_number = _number(row.get("horse_number"))
            frame_number = _number(row.get("frame"))
            finish = _number(row.get("finish"))
            if (
                horse_number is None or not horse_number.is_integer()
                or not 1 <= horse_number <= field_size
                or int(horse_number) in by_horse_number
                or frame_number is None or not frame_number.is_integer()
                or not 1 <= frame_number <= 8
                or finish is None or not finish.is_integer()
                or not 1 <= finish <= field_size
            ):
                valid_race = False
                break
            by_horse_number[int(horse_number)] = row
        if not valid_race or set(by_horse_number) != set(range(1, field_size + 1)):
            continue

        metadata = rows[0]
        metadata_fields = ("surface", "distance", "going")
        metadata_values = {
            field: [str(row.get(field) or "").strip() for row in rows]
            for field in metadata_fields
        }
        # Every runner must carry the same non-empty race conditions.
        # Ignoring blanks here could silently accept a partially described race.
        if any(
            not values[0] or any(value != values[0] for value in values)
            for values in metadata_values.values()
        ):
            continue
        surface = metadata_values["surface"][0]
        going = metadata_values["going"][0]
        band = distance_band(metadata_values["distance"][0])
        if not band:
            continue
        race_id = (date, track, race_number)
        for row in by_horse_number.values():
            frame = int(_number(row.get("frame")))
            frame_band = "内枠" if frame <= 2 else "中枠" if frame <= 6 else "外枠"
            finish = int(_number(row.get("finish")))
            score = 100.0 * (field_size - finish) / (field_size - 1)
            grouped[(track, surface, band, going, frame_band)].append({
                "race_id": race_id,
                "finish": finish,
                "score": score,
                "win": finish == 1,
                "top3": finish <= 3,
            })

    summaries = []
    for (track, surface, band, going, frame_band), samples in grouped.items():
        race_count = len({sample["race_id"] for sample in samples})
        if len(samples) < min_starts or race_count < min_races:
            continue
        summaries.append({
            "track": track,
            "surface": surface,
            "distance_band": band,
            "going": going,
            "frame_band": frame_band,
            "starts": len(samples),
            "races": race_count,
            "wins": sum(sample["win"] for sample in samples),
            "top3": sum(sample["top3"] for sample in samples),
            "win_rate": round(sum(sample["win"] for sample in samples) / len(samples), 4),
            "top3_rate": round(sum(sample["top3"] for sample in samples) / len(samples), 4),
            "average_finish_score": round(mean(sample["score"] for sample in samples), 1),
            "interpretation": "公式枠番と着順の記述統計。少数標本や条件差の影響があり、次走の有利不利を保証しません。",
        })
    return sorted(
        summaries,
        key=lambda item: (
            item["track"], item["surface"], item["distance_band"],
            item["going"], ("内枠", "中枠", "外枠").index(item["frame_band"]),
        ),
    )


def summarize_lap_pace_conditions(
    records: Iterable[dict[str, Any]],
    *,
    min_races: int = 3,
) -> list[dict[str, Any]]:
    """Compare official race-lap profiles within matching race conditions.

    Each race is counted once. Conflicting lap vectors or condition metadata,
    incomplete race identity, invalid distance/splits, and missing race class
    are excluded. These are descriptive race-level benchmarks, not horse-level
    speed estimates or predictions.
    """
    if isinstance(min_races, bool) or not isinstance(min_races, int) or min_races < 1:
        raise ValueError("min_races must be a positive integer")

    races: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        identity = tuple(str(row.get(key) or "").strip() for key in ("date", "track", "race_number"))
        if all(identity):
            races[identity].append(row)

    grouped: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for (date, track, race_number), rows in races.items():
        raw_laps = [row.get("race_lap_times") for row in rows if row.get("race_lap_times") is not None]
        parsed_laps = [parse_lap_times(value) for value in raw_laps]
        if not parsed_laps or any(value is None for value in parsed_laps):
            continue
        lap_vectors = {tuple(value) for value in parsed_laps}
        if len(lap_vectors) != 1:
            continue
        laps = list(next(iter(lap_vectors)))
        # Validate every explicitly supplied condition field, even when a
        # duplicate source row is otherwise incomplete. Skipping incomplete
        # rows before checking conflicts could hide contradictory metadata.
        metadata_values: dict[str, set[Any]] = {
            "race_class": set(), "surface": set(), "going": set(), "distance": set()
        }
        metadata_invalid = False
        for row in rows:
            class_values = {
                str(row.get(key) or "").strip()
                for key in ("race_class", "class")
                if str(row.get(key) or "").strip()
            }
            if len(class_values) > 1:
                metadata_invalid = True
                break
            if class_values:
                metadata_values["race_class"].update(class_values)
            for key in ("surface", "going"):
                value = str(row.get(key) or "").strip()
                if value:
                    metadata_values[key].add(value)
            raw_distance = row.get("distance")
            if raw_distance is not None and str(raw_distance).strip() != "":
                distance_value = _number(raw_distance)
                if distance_value is None or not distance_value.is_integer():
                    metadata_invalid = True
                    break
                metadata_values["distance"].add(int(distance_value))
        if metadata_invalid or any(len(values) > 1 for values in metadata_values.values()):
            continue
        if any(not metadata_values[key] for key in metadata_values):
            continue
        race_class = next(iter(metadata_values["race_class"]))
        surface = next(iter(metadata_values["surface"]))
        going = next(iter(metadata_values["going"]))
        distance = next(iter(metadata_values["distance"]))
        pace = summarize_race_pace(laps, distance)
        band = distance_band(distance)
        if pace is None or not band:
            continue
        grouped[(track, race_class, surface, band, going)].append({
            "date": date,
            "race_number": race_number,
            "first_3f_seconds": pace["first_3f_seconds"],
            "last_3f_seconds": pace["last_3f_seconds"],
            "first_5f_seconds": pace["first_5f_seconds"],
            "last_5f_seconds": pace["last_5f_seconds"],
            "pace_balance": pace["second_minus_first_seconds_per_200m"],
            "pace_shape": pace["pace_shape"],
            "closing_difference": pace["last_3f_minus_preceding_3f_seconds"],
            "closing_phase": pace["closing_phase"],
        })

    results = []
    for (track, race_class, surface, band, going), samples in grouped.items():
        if len(samples) < min_races:
            continue
        shapes = defaultdict(int)
        closing_phases = defaultdict(int)
        for sample in samples:
            shapes[sample["pace_shape"]] += 1
            if sample["closing_phase"] is not None:
                closing_phases[sample["closing_phase"]] += 1
        closing_samples = [
            sample["closing_difference"]
            for sample in samples
            if sample["closing_difference"] is not None
        ]
        results.append({
            "track": track,
            "race_class": race_class,
            "surface": surface,
            "distance_band": band,
            "going": going,
            "race_count": len(samples),
            "average_first_3f_seconds": round(mean(s["first_3f_seconds"] for s in samples), 2),
            "average_last_3f_seconds": round(mean(s["last_3f_seconds"] for s in samples), 2),
            "average_first_5f_seconds": round(mean(s["first_5f_seconds"] for s in samples if s["first_5f_seconds"] is not None), 2) if any(s["first_5f_seconds"] is not None for s in samples) else None,
            "average_last_5f_seconds": round(mean(s["last_5f_seconds"] for s in samples if s["last_5f_seconds"] is not None), 2) if any(s["last_5f_seconds"] is not None for s in samples) else None,
            "average_pace_balance": round(mean(s["pace_balance"] for s in samples), 2),
            "pace_shape_counts": dict(sorted(shapes.items())),
            "closing_phase_sample_count": len(closing_samples),
            "average_last_3f_minus_preceding_3f_seconds": (
                round(mean(closing_samples), 2) if closing_samples else None
            ),
            "closing_phase_counts": dict(sorted(closing_phases.items())),
            "races": samples,
            "interpretation": "同一条件のレース全体ラップ平均。個々の馬の上がり時計・能力を示す値ではありません。",
        })
    return sorted(results, key=lambda item: (item["track"], item["race_class"], item["surface"], item["distance_band"], item["going"]))


def summarize_first_time_blinkers(
    records: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Identify observed blinkers transitions using exact horse profile IDs.

    A runner is flagged only when an earlier recorded start explicitly has
    blinkers=False and a later start has blinkers=True. The result means
    first observed change in the supplied history, not proof of lifetime
    first use. Horses without a stable profile ID or a known prior status
    are not flagged.
    """
    records = list(records)
    conflicted_registrations, conflicted_profiles = _conflicted_identity_sets(records)
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if registration in conflicted_registrations or profile_id in conflicted_profiles:
            continue
        date = str(row.get("date") or "").strip()
        if profile_id and date:
            histories[profile_id].append(row)

    findings = []
    for profile_id, rows in histories.items():
        ordered = sorted(
            rows,
            key=lambda row: (
                str(row.get("date") or ""),
                int(_number(row.get("race_number")) or 0),
            ),
        )
        previous_status: bool | None = None
        previous_date: str | None = None
        for row in ordered:
            status = row.get("blinkers")
            if not isinstance(status, bool):
                # An unknown intervening start breaks the evidence chain.
                previous_status = None
                previous_date = None
                continue
            if status is True and previous_status is False:
                findings.append({
                    "horse_profile_id": profile_id,
                    "horse_name": str(row.get("horse_name") or ""),
                    "date": str(row.get("date") or ""),
                    "track": row.get("track"),
                    "race_number": row.get("race_number"),
                    "first_time_blinkers": True,
                    "classification": "first_observed_change",
                    "previous_record_date": previous_date,
                    "previous_blinkers": False,
                    "current_blinkers": True,
                })
            previous_status = status
            previous_date = str(row.get("date") or "")
    return sorted(
        findings,
        key=lambda item: (
            item["date"], item["track"] or "", item["race_number"] or 0,
            item["horse_name"],
        ),
        reverse=True,
    )

def summarize_identity_conflicts(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Detect contradictory mappings between JRA registration and profile IDs.

    Only rows containing both well-formed identifiers participate. A display
    name is never used to resolve or repair a conflict. Counts refer to input
    runner records, not unique horses.
    """
    registration_to_profiles: dict[str, set[str]] = defaultdict(set)
    profile_to_registrations: dict[str, set[str]] = defaultdict(set)
    paired_rows: list[tuple[str, str]] = []

    for row in records:
        registration = _registration_number(row.get("horse_registration_number"))
        profile_id = _horse_profile_id(row.get("horse_profile_id"))
        if not registration or not profile_id:
            continue
        paired_rows.append((registration, profile_id))
        registration_to_profiles[registration].add(profile_id)
        profile_to_registrations[profile_id].add(registration)

    conflicting_registrations = {
        registration: sorted(profile_ids)
        for registration, profile_ids in registration_to_profiles.items()
        if len(profile_ids) > 1
    }
    conflicting_profile_ids = {
        profile_id: sorted(registrations)
        for profile_id, registrations in profile_to_registrations.items()
        if len(registrations) > 1
    }
    conflict_record_count = sum(
        1 for registration, profile_id in paired_rows
        if registration in conflicting_registrations
        or profile_id in conflicting_profile_ids
    )
    paired_count = len(paired_rows)
    conflict_free_count = paired_count - conflict_record_count

    if not paired_count:
        status = "照合対象なし"
        message = "登録番号と公式プロフィールIDの両方が有効なレコードはありません。"
    elif conflict_record_count:
        status = "識別情報に矛盾あり"
        message = "登録番号と公式プロフィールIDの対応に矛盾があります。該当レコードは自動統合せず、原資料の確認が必要です。"
    else:
        status = "矛盾なし"
        message = "確認対象の登録番号と公式プロフィールIDに対応の矛盾は見つかりませんでした。"

    return {
        "paired_identity_record_count": paired_count,
        "conflict_free_record_count": conflict_free_count,
        "conflict_record_count": conflict_record_count,
        "conflicting_registration_numbers": conflicting_registrations,
        "conflicting_profile_ids": conflicting_profile_ids,
        "status": status,
        "message": message,
        "count_unit": "runner_records",
    }
