"use strict";

(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.JraHorseScoring = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const BASELINE_RECENT_LIMIT = 5;

  function numeric(value) {
    if (value === null || value === undefined || (typeof value === "string" && value.trim() === "")) return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }

  function individualLast3fValue(row) {
    if (!row || typeof row !== "object") return null;
    const explicit = numeric(row.individual_last3f);
    if (explicit !== null && explicit > 0) return explicit;
    const raceLevel = row.race_last3f;
    if (raceLevel !== null && raceLevel !== undefined && raceLevel !== "") return null;
    const legacy = numeric(row.last3f);
    return legacy !== null && legacy > 0 ? legacy : null;
  }

  function registrationNumber(value) {
    const candidate = String(value || "").trim();
    return /^[0-9]{4}-[0-9]{5}$/.test(candidate) ? candidate : null;
  }

  function horseProfileId(value) {
    const candidate = String(value || "").trim();
    return /^[A-Za-z0-9-]+\/[A-Za-z0-9-]+$/.test(candidate) ? candidate : null;
  }


  function matchesHorseSummary(item, registration, profileId, name) {
    const itemRegistration = registrationNumber(item && item.horse_registration_number);
    const itemProfileId = horseProfileId(item && item.horse_profile_id);
    if (registration || profileId) {
      if (registration && itemRegistration && itemRegistration !== registration) return false;
      if (profileId && itemProfileId && itemProfileId !== profileId) return false;
      return Boolean(
        (registration && itemRegistration === registration)
        || (profileId && itemProfileId === profileId)
      );
    }
    return Boolean(
      name && !itemRegistration && !itemProfileId && item && item.horse_name === name
    );
  }

  function distanceBand(value) {
    const distance = numeric(value);
    if (distance === null || distance < 1000 || distance > 5000) return null;
    if (distance <= 1400) return "短距離（1000〜1400m）";
    if (distance <= 1800) return "マイル（1401〜1800m）";
    if (distance <= 2200) return "中距離（1801〜2200m）";
    return "長距離（2201〜5000m）";
  }

  function normalizedFinishScore(row) {
    const finish = numeric(row && row.finish);
    const fieldSize = numeric(row && row.field_size);
    if (!Number.isInteger(finish) || !Number.isInteger(fieldSize)
        || fieldSize <= 1 || finish < 1 || finish > fieldSize) return null;
    return 100 * (fieldSize - finish) / (fieldSize - 1);
  }

  function normalizedIntegratedScore(row) {
    const placing = normalizedFinishScore(row);
    if (placing !== null) return placing;
    const status = String(row && row.result_status || "").trim();
    const fieldSize = numeric(row && row.field_size);
    if ((status === "競走中止" || status === "失格")
        && Number.isInteger(fieldSize) && fieldSize > 1) return 0;
    return null;
  }

  function normalizedRunnerName(value) {
    return String(value || "").normalize("NFKC").replace(/\s+/g, "");
  }

  function raceRunnerIdentity(row) {
    const date = String(row.date || "").trim();
    const track = String(row.track || "").trim();
    const raceNumber = String(row.race_number || "").trim();
    if (!date || !track || !raceNumber) return null;

    const horseNumber = numeric(row.horse_number);
    const name = normalizedRunnerName(row.horse_name);
    let runner;
    if (horseNumber !== null && Number.isInteger(horseNumber) && horseNumber > 0) {
      // A horse number alone is not enough to merge different source rows:
      // require the official runner name as corroborating identity evidence.
      if (!name) return null;
      runner = "number:" + String(horseNumber) + "|name:" + name;
    } else {
      const registration = registrationNumber(row.horse_registration_number);
      runner = registration ? "registration:" + registration
        : name ? "name:" + name : "";
    }
    return runner ? [date, track, raceNumber, runner].join("|") : null;
  }

  function mergeRunnerRecords(existing, incoming) {
    // Capture legacy values before merging race-level fields from another source.
    const currentTime = individualLast3fValue(existing);
    const incomingTime = individualLast3fValue(incoming);
    const merged = { ...existing };
    for (const [field, value] of Object.entries(incoming)) {
      if ((merged[field] === null || merged[field] === undefined || merged[field] === "")
          && value !== null && value !== undefined && value !== "") {
        merged[field] = value;
      }
    }

    if (normalizedFinishScore(merged) === null
        && normalizedFinishScore(incoming) !== null) {
      merged.finish = incoming.finish;
      merged.field_size = incoming.field_size;
    }

    if (currentTime !== null) merged.individual_last3f = currentTime;
    else if (incomingTime !== null) merged.individual_last3f = incomingTime;
    return merged;
  }

  function performanceScore(records) {
    const valid = [];
    for (const row of records || []) {
      const score = normalizedFinishScore(row);
      if (score !== null) valid.push({ date: String(row.date || ""), score });
    }
    valid.sort((a, b) => b.date.localeCompare(a.date));
    const recent = valid.slice(0, BASELINE_RECENT_LIMIT);
    if (!recent.length) return null;
    let weighted = 0;
    let totalWeight = 0;
    recent.forEach((item, index) => {
      const weight = recent.length - index;
      weighted += item.score * weight;
      totalWeight += weight;
    });
    return Number((weighted / totalWeight).toFixed(1));
  }

  function integratedPerformanceScore(records) {
    const valid = [];
    for (const row of records || []) {
      const score = normalizedIntegratedScore(row);
      if (score !== null) valid.push({ date: String(row.date || ""), score });
    }
    valid.sort((a, b) => b.date.localeCompare(a.date));
    const recent = valid.slice(0, BASELINE_RECENT_LIMIT);
    if (!recent.length) return null;
    let weighted = 0;
    let totalWeight = 0;
    recent.forEach((item, index) => {
      const weight = recent.length - index;
      weighted += item.score * weight;
      totalWeight += weight;
    });
    return Number((weighted / totalWeight).toFixed(1));
  }

  function deduplicateHorseRows(records) {
    const indexes = new Map();
    const sources = new Map();
    const ambiguous = new Set();
    const rows = [];
    for (const row of records || []) {
      const key = raceRunnerIdentity(row);
      if (key === null) {
        rows.push(row);
        continue;
      }
      if (ambiguous.has(key)) continue;

      const source = String(row.source_url || "").trim();
      if (!indexes.has(key)) {
        indexes.set(key, rows.length);
        sources.set(key, new Set(source ? [source] : []));
        rows.push(row);
        continue;
      }

      const knownSources = sources.get(key);
      if (!source || knownSources.size === 0 || knownSources.has(source)) {
        rows[indexes.get(key)] = null;
        ambiguous.add(key);
        continue;
      }

      knownSources.add(source);
      const index = indexes.get(key);
      if (rows[index] !== null) rows[index] = mergeRunnerRecords(rows[index], row);
    }
    return rows.filter(row => row !== null);
  }

  function summarizeRelativeLast3f(records, options) {
    const settings = options || {};
    const minRaceRunners = settings.minRaceRunners === undefined ? 3 : settings.minRaceRunners;
    const minConditionStarts = settings.minConditionStarts === undefined ? 3 : settings.minConditionStarts;
    if (!Number.isInteger(minRaceRunners) || minRaceRunners < 2) {
      throw new RangeError("minRaceRunners must be an integer of at least 2");
    }
    if (!Number.isInteger(minConditionStarts) || minConditionStarts < 1) {
      throw new RangeError("minConditionStarts must be a positive integer");
    }

    const races = new Map();
    for (const row of records || []) {
      const date = String(row.date || "").trim();
      const track = String(row.track || "").trim();
      const raceNumber = String(row.race_number || "").trim();
      if (!date || !track || !raceNumber) continue;
      // Multiple official PDFs may contain the same race; count it once.
      const key = [date, track, raceNumber].join("|");
      if (!races.has(key)) races.set(key, []);
      races.get(key).push(row);
    }

    const scored = [];
    for (const raceRows of races.values()) {
      if (raceRows.some(row => /障害/.test(
        String(row.race_class || "") + String(row.race_type || "") + String(row.surface || "")
      ))) continue;
      const runners = deduplicateHorseRows(raceRows);
      const fieldSizes = runners.map(row => numeric(row.field_size));
      if (fieldSizes.length < minRaceRunners
          || fieldSizes.some(size => !Number.isInteger(size))
          || new Set(fieldSizes).size !== 1
          || fieldSizes[0] !== runners.length) continue;

      const finishers = runners.filter(row => normalizedFinishScore(row) !== null);
      const explicitNonFinishers = runners.filter(row =>
        String(row.result_status || "").trim() !== ""
      );
      // Rank only when every official runner is accounted for and every finisher
      // has an individual time. Unclassified rows and missing times invalidate
      // the race rather than shrinking the comparison field silently.
      if (finishers.length < minRaceRunners
          || finishers.length + explicitNonFinishers.length !== runners.length) continue;

      const ranked = finishers.map((row, index) => ({
        index,
        time: individualLast3fValue(row)
      })).sort((a, b) => a.time - b.time);
      if (ranked.some(item => item.time === null || item.time <= 0)) continue;

      const ranks = new Map();
      let position = 0;
      while (position < ranked.length) {
        let end = position + 1;
        while (end < ranked.length && ranked[end].time === ranked[position].time) end += 1;
        const averageRank = ((position + 1) + end) / 2;
        for (let index = position; index < end; index += 1) {
          ranks.set(ranked[index].index, averageRank);
        }
        position = end;
      }
      for (const [index, row] of finishers.entries()) {
        if (!ranks.has(index)) continue;
        scored.push({
          ...row,
          relative_last3f_score: 100 * (ranked.length - ranks.get(index)) / (ranked.length - 1)
        });
      }
    }

    const horses = new Map();
    const seen = new Set();
    for (const row of scored) {
      const runnerKey = raceRunnerIdentity(row);
      if (runnerKey !== null) {
        if (seen.has(runnerKey)) continue;
        seen.add(runnerKey);
      }
      const registration = registrationNumber(row.horse_registration_number);
      const profileId = horseProfileId(row.horse_profile_id);
      // Longitudinal horse summaries require an official, verified identity.
      // Horse names are not unique and must never be used as a fallback key.
      if (!registration && !profileId) continue;
      const identity = registration ? "registration:" + registration : "profile:" + profileId;
      if (!horses.has(identity)) horses.set(identity, []);
      horses.get(identity).push(row);
    }

    const dimensions = {
      track: "track",
      surface: "surface",
      distance_band: "distance_band",
      going: "going",
      surface_going: "surface_going",
      track_surface_distance: "track_surface_distance",
      race_class: "race_class",
      race_class_surface_distance: "race_class_surface_distance",
      race_class_distance_band: "race_class_distance_band"
    };
    const results = [];
    for (const [identity, rows] of horses.entries()) {
      const prepared = rows.map(row => {
        const item = { ...row };
        const band = distanceBand(row.distance);
        if (band) item.distance_band = band;
        if (row.surface && row.going) item.surface_going = row.surface + "・" + row.going;
        const distance = numeric(row.distance);
        if (row.track && row.surface && distance !== null && Number.isInteger(distance)) {
          item.track_surface_distance = row.track + " " + row.surface + " " + distance + "m";
        }
        const raceClass = String(row.race_class || "").trim();
        if (raceClass) {
          item.race_class = raceClass;
          if (row.surface && distance !== null && Number.isInteger(distance)) {
            item.race_class_surface_distance = raceClass + "・" + row.surface + "・" + distance + "m";
          }
          if (band) item.race_class_distance_band = raceClass + "・" + band;
        }
        return item;
      });
      const conditions = {};
      for (const [label, field] of Object.entries(dimensions)) {
        const groups = new Map();
        for (const row of prepared) {
          const condition = String(row[field] || "").trim();
          if (!condition) continue;
          if (!groups.has(condition)) groups.set(condition, []);
          groups.get(condition).push(row);
        }
        conditions[label] = Array.from(groups.entries())
          .filter(([, items]) => items.length >= minConditionStarts)
          .map(([condition, items]) => {
            const individualTimes = items
              .map(individualLast3fValue)
              .filter(value => value !== null && value > 0);
            return {
              condition,
              sample_count: items.length,
              average_relative_score: Number((
                items.reduce((sum, item) => sum + item.relative_last3f_score, 0) / items.length
              ).toFixed(1)),
              average_individual_last3f: individualTimes.length
                ? Number((individualTimes.reduce((sum, value) => sum + value, 0) / individualTimes.length).toFixed(2))
                : null
            };
          })
          .sort((a, b) => b.sample_count - a.sample_count
            || a.condition.localeCompare(b.condition, "ja"));
      }
      const isRegistration = identity.startsWith("registration:");
      const isProfileId = identity.startsWith("profile:");
      const profileId = rows.map(row => horseProfileId(row.horse_profile_id)).find(Boolean) || null;
      results.push({
        horse_name: String(rows[0].horse_name || "").trim(),
        horse_registration_number: isRegistration ? identity.slice("registration:".length) : null,
        horse_profile_id: profileId,
        identity_basis: isRegistration ? "official_registration_number"
          : isProfileId ? "official_horse_profile_id" : "horse_name_only",
        identity_verified: isRegistration || isProfileId,
        comparable_starts: rows.length,
        average_relative_score: Number((
          rows.reduce((sum, row) => sum + row.relative_last3f_score, 0) / rows.length
        ).toFixed(1)),
        conditions,
        warning: "同一レース内の個別上がり3F順位を0〜100点に換算した相対指数です。異なるレース間の走破速度や勝率を示すものではありません。"
      });
    }
    return results;
  }

  function scoreConditionComponent(rows, candidates, baseline, minStarts, priorStrength) {
    for (const [label, matches] of candidates) {
      const scores = rows.filter(matches).map(normalizedIntegratedScore).filter(value => value !== null);
      if (scores.length < minStarts) continue;
      const rawScore = scores.reduce((sum, value) => sum + value, 0) / scores.length;
      const adjusted = (rawScore * scores.length + baseline * priorStrength)
        / (scores.length + priorStrength);
      return {
        score: Number(adjusted.toFixed(1)),
        raw_score: Number(rawScore.toFixed(1)),
        sample_count: scores.length,
        matched_condition: label
      };
    }
    return { score: null, raw_score: null, sample_count: 0, matched_condition: null };
  }

  function integratedHorsePerformanceScore(horseRecords, raceRecords, targetConditions, options) {
    const settings = options || {};
    const minConditionStarts = settings.minConditionStarts === undefined ? 3 : settings.minConditionStarts;
    const priorStrength = settings.priorStrength === undefined ? 5 : settings.priorStrength;
    const weights = {
      placing: settings.placingWeight === undefined ? 0.4 : settings.placingWeight,
      distance: settings.distanceWeight === undefined ? 0.2 : settings.distanceWeight,
      going: settings.goingWeight === undefined ? 0.2 : settings.goingWeight,
      relative_last3f: settings.relativeLast3fWeight === undefined ? 0.2 : settings.relativeLast3fWeight,
      forward_position: settings.forwardPositionWeight === undefined ? 0 : settings.forwardPositionWeight
    };
    if (!Number.isInteger(minConditionStarts) || minConditionStarts < 1) {
      throw new RangeError("minConditionStarts must be a positive integer");
    }
    if (typeof priorStrength !== "number" || !Number.isFinite(priorStrength) || priorStrength < 0) {
      throw new RangeError("priorStrength must be a finite non-negative number");
    }
    for (const weight of Object.values(weights)) {
      if (typeof weight !== "number" || !Number.isFinite(weight) || weight < 0) {
        throw new RangeError("component weights must be finite non-negative numbers");
      }
    }
    if (weights.placing <= 0) throw new RangeError("placingWeight must be greater than zero");

    const rows = deduplicateHorseRows(horseRecords);
    const validRows = rows.filter(row => normalizedIntegratedScore(row) !== null);
    const baseline = integratedPerformanceScore(validRows);
    const baselineCount = validRows.length;
    const baselineUsedCount = Math.min(BASELINE_RECENT_LIMIT, baselineCount);
    if (baseline === null) {
      return {
        score: null, baseline_score: null, placing_score: null,
        baseline_sample_count: 0, baseline_used_sample_count: 0,
        distance_score: null, distance_raw_score: null, distance_sample_count: 0, distance_condition: null,
        going_score: null, going_raw_score: null, going_sample_count: 0, going_condition: null,
        relative_last3f_score: null, relative_last3f_raw_score: null,
        relative_last3f_sample_count: 0, relative_last3f_condition: null,
        forward_position_score: null, forward_position_raw_score: null,
        forward_position_sample_count: 0, forward_position_condition: null,
        component_weights: {}, components_used: [], component_coverage_count: 0,
        component_coverage_total: 4 + (weights.forward_position > 0 ? 1 : 0), component_coverage_ratio: 0,
        integrated: false, confidence: "判定材料不足"
      };
    }

    // Treat 50 as a neutral prior so one exceptional placing cannot dominate.
    const placingScore = Number((
      (baseline * baselineUsedCount + 50 * priorStrength)
      / (baselineUsedCount + priorStrength)
    ).toFixed(1));
    const target = targetConditions && typeof targetConditions === "object" ? targetConditions : {};
    const surface = String(target.surface || "").trim();
    const going = String(target.going || "").trim();
    const distance = numeric(target.distance);
    const exactDistance = distance !== null && Number.isInteger(distance) ? distance : null;
    const band = distanceBand(distance);

    const distanceCandidates = [];
    if (surface && exactDistance !== null) {
      distanceCandidates.push(["芝ダート・同距離", row =>
        row.surface === surface && numeric(row.distance) === exactDistance]);
    }
    if (surface && band) {
      distanceCandidates.push(["芝ダート・距離帯", row =>
        row.surface === surface && distanceBand(row.distance) === band]);
    }
    if (exactDistance !== null) {
      distanceCandidates.push(["同距離", row => numeric(row.distance) === exactDistance]);
    }
    if (band) {
      distanceCandidates.push(["距離帯", row => distanceBand(row.distance) === band]);
    }
    const goingCandidates = [];
    if (surface && going) {
      goingCandidates.push(["芝ダート・馬場状態", row =>
        row.surface === surface && row.going === going]);
    }
    if (going) goingCandidates.push(["馬場状態", row => row.going === going]);

    const distanceComponent = scoreConditionComponent(
      validRows, distanceCandidates, baseline, minConditionStarts, priorStrength
    );
    const goingComponent = scoreConditionComponent(
      validRows, goingCandidates, baseline, minConditionStarts, priorStrength
    );

    const registration = registrationNumber(settings.horseRegistrationNumber);
    const profileId = horseProfileId(settings.horseProfileId);
    const name = String(settings.horseName || "").trim();
    let relativeComponent = {
      score: null, raw_score: null, sample_count: 0, matched_condition: null
    };
    if (registration || profileId || name) {
      const relativeSummaries = Array.isArray(settings.relativeSummaries)
        ? settings.relativeSummaries
        : summarizeRelativeLast3f(raceRecords, { minConditionStarts });
      const matchingSummaries = relativeSummaries.filter(item =>
        matchesHorseSummary(item, registration, profileId, name)
      );
      const horseSummary = matchingSummaries.length === 1 ? matchingSummaries[0] : null;
      if (horseSummary) {
        const track = String(target.track || "").trim();
        const candidates = [];
        const raceClass = String(target.race_class || "").trim();
        if (raceClass) {
          // When a target class is supplied, never fall back to mixed-class
          // conditions. Use only records with the exact same verified class.
          if (surface && exactDistance !== null) {
            candidates.push(["クラス・芝ダート・同距離", "race_class_surface_distance",
              raceClass + "・" + surface + "・" + exactDistance + "m"]);
          }
          if (band) candidates.push(["クラス・距離帯", "race_class_distance_band",
            raceClass + "・" + band]);
          candidates.push(["クラス", "race_class", raceClass]);
        } else {
          if (track && surface && exactDistance !== null) {
            candidates.push(["競馬場・芝ダート・距離", "track_surface_distance",
              track + " " + surface + " " + exactDistance + "m"]);
          }
          if (surface && going) {
            candidates.push(["芝ダート・馬場状態", "surface_going", surface + "・" + going]);
          }
          if (band) candidates.push(["距離帯", "distance_band", band]);
          if (going) candidates.push(["馬場状態", "going", going]);
          if (track) candidates.push(["競馬場", "track", track]);
          if (surface) candidates.push(["芝ダート", "surface", surface]);
        }

        let selected = null;
        for (const [label, dimension, condition] of candidates) {
          const match = (horseSummary.conditions[dimension] || []).find(item =>
            item.condition === condition && item.sample_count >= minConditionStarts
          );
          if (match) {
            selected = { label, match };
            break;
          }
        }
        if (selected) {
          const rawScore = selected.match.average_relative_score;
          const sampleCount = selected.match.sample_count;
          const adjusted = (rawScore * sampleCount + 50 * priorStrength)
            / (sampleCount + priorStrength);
          relativeComponent = {
            score: Number(adjusted.toFixed(1)),
            raw_score: Number(rawScore.toFixed(1)),
            sample_count: sampleCount,
            matched_condition: selected.label
          };
        }
      }
    }

    let forwardPositionComponent = { score: null, raw_score: null, sample_count: 0, matched_condition: null };
    if (registration || profileId || name) {
      const summaries = summarizeForwardPosition(raceRecords, { minStarts: minConditionStarts });
      const matches = summaries.filter(item => matchesHorseSummary(item, registration, profileId, name));
      const summary = matches.length === 1 ? matches[0] : null;
      if (summary && summary.sample_count >= minConditionStarts) {
        const rawScore = summary.average_forward_position_score;
        const sampleCount = summary.sample_count;
        const adjusted = (rawScore * sampleCount + 50 * priorStrength) / (sampleCount + priorStrength);
        forwardPositionComponent = { score: Number(adjusted.toFixed(1)), raw_score: Number(rawScore.toFixed(1)), sample_count: sampleCount, matched_condition: "過去の最初に記録された通過地点" };
      }
    }

    const components = {
      placing: { score: placingScore, weight: weights.placing, count: baselineCount },
      distance: { score: distanceComponent.score, weight: weights.distance, count: distanceComponent.sample_count },
      going: { score: goingComponent.score, weight: weights.going, count: goingComponent.sample_count },
      relative_last3f: { score: relativeComponent.score, weight: weights.relative_last3f, count: relativeComponent.sample_count },
      forward_position: { score: forwardPositionComponent.score, weight: weights.forward_position, count: forwardPositionComponent.sample_count }
    };
    const available = Object.entries(components)
      .filter(([, item]) => item.score !== null && item.weight > 0);
    const totalWeight = available.reduce((sum, [, item]) => sum + item.weight, 0);
    const componentWeights = {};
    for (const [key, item] of available) {
      componentWeights[key] = Number((item.weight / totalWeight).toFixed(4));
    }
    const combined = available.reduce((sum, [, item]) =>
      sum + item.score * item.weight, 0) / totalWeight;
    const componentsUsed = available.map(([key]) => key);
    const extraCounts = available
      .filter(([key]) => key !== "placing")
      .map(([, item]) => item.count);
    let confidence = baselineUsedCount < 3 ? "低め" : "総合成績のみ";
    if (extraCounts.length) {
      const minimumSample = Math.min(baselineUsedCount, ...extraCounts);
      confidence = minimumSample >= 10 ? "高め" : minimumSample >= 5 ? "中程度" : "低め";
      if (componentsUsed.length < 4 && confidence === "高め") confidence = "中程度";
      if (componentsUsed.length === 2 && confidence === "中程度") confidence = "低め";
    }
    const componentCoverageTotal = 4 + (weights.forward_position > 0 ? 1 : 0);
    return {
      score: Number(combined.toFixed(1)),
      baseline_score: baseline,
      placing_score: placingScore,
      baseline_sample_count: baselineCount,
      baseline_used_sample_count: baselineUsedCount,
      distance_score: distanceComponent.score,
      distance_raw_score: distanceComponent.raw_score,
      distance_sample_count: distanceComponent.sample_count,
      distance_condition: distanceComponent.matched_condition,
      going_score: goingComponent.score,
      going_raw_score: goingComponent.raw_score,
      going_sample_count: goingComponent.sample_count,
      going_condition: goingComponent.matched_condition,
      relative_last3f_score: relativeComponent.score,
      relative_last3f_raw_score: relativeComponent.raw_score,
      relative_last3f_sample_count: relativeComponent.sample_count,
      relative_last3f_condition: relativeComponent.matched_condition,
      forward_position_score: forwardPositionComponent.score,
      forward_position_raw_score: forwardPositionComponent.raw_score,
      forward_position_sample_count: forwardPositionComponent.sample_count,
      forward_position_condition: forwardPositionComponent.matched_condition,
      component_weights: componentWeights,
      components_used: componentsUsed,
      component_coverage_count: componentsUsed.length,
      component_coverage_total: componentCoverageTotal,
      component_coverage_ratio: Number((componentsUsed.length / componentCoverageTotal).toFixed(2)),
      integrated: componentsUsed.length > 1,
      confidence,
      identity_basis: registration ? "official_registration_number"
        : profileId ? "official_horse_profile_id"
        : name ? "horse_name_only" : "unverified",
      warning: "着順成績は50点を基準に標本数で縮約し、距離・馬場状態・個別上がり3Fを統合した説明用指数です。不足した要素は除外して残りの重みを再配分します。勝率や将来の着順予測ではありません。"
    };
  }


  function summarizeForwardPosition(records, options) {
    const settings = options || {};
    const minRaceRunners = settings.minRaceRunners === undefined ? 3 : settings.minRaceRunners;
    const minStarts = settings.minStarts === undefined ? 1 : settings.minStarts;
    if (!Number.isInteger(minRaceRunners) || minRaceRunners < 2) {
      throw new RangeError("minRaceRunners must be an integer of at least 2");
    }
    if (!Number.isInteger(minStarts) || minStarts < 1) {
      throw new RangeError("minStarts must be a positive integer");
    }

    const races = new Map();
    for (const row of records || []) {
      const date = String(row.date || "").trim();
      const track = String(row.track || "").trim();
      const raceNumber = String(row.race_number || "").trim();
      if (!date || !track || !raceNumber) continue;
      const key = [date, track, raceNumber].join("|");
      if (!races.has(key)) races.set(key, []);
      races.get(key).push(row);
    }

    const samples = new Map();
    for (const rows of races.values()) {
      if (rows.some(row => /障害/.test(
        String(row.race_class || "") + String(row.race_type || "") + String(row.surface || "")
      ))) continue;
      const fieldSize = numeric(rows[0] && rows[0].field_size);
      if (!Number.isInteger(fieldSize) || fieldSize < minRaceRunners
          || rows.some(row => numeric(row.field_size) !== fieldSize)) continue;
      const byNumber = new Map();
      let invalid = false;
      for (const row of rows) {
        const number = numeric(row.horse_number);
        if (!Number.isInteger(number) || number < 1 || number > fieldSize
            || byNumber.has(number)) {
          invalid = true;
          break;
        }
        byNumber.set(number, row);
      }
      // A partial or duplicated field cannot establish a reliable position percentile.
      if (invalid || byNumber.size !== fieldSize) continue;

      for (const row of byNumber.values()) {
        // The first listed checkpoint varies by course; it is not assumed to be
        // the first corner or a measured early-speed split.
        const checkpointText = String(row.corner_positions || "").trim();
        const firstCheckpoint = checkpointText.match(/^(\d{1,2})(?:-\d{1,2}){1,3}$/);
        const position = firstCheckpoint ? Number(firstCheckpoint[1]) : null;
        if (!Number.isInteger(position) || position < 1 || position > fieldSize) continue;
        const registration = registrationNumber(row.horse_registration_number);
        const profileId = horseProfileId(row.horse_profile_id);
        const name = String(row.horse_name || "").trim();
        // A name alone is not a stable horse identity; do not merge histories by name.
        if (!registration && !profileId) continue;
        const identity = registration ? "registration:" + registration : "profile_id:" + profileId;
        const identityBasis = registration ? "official_registration_number" : "official_horse_profile_id";
        if (!samples.has(identity)) {
          samples.set(identity, { horse_name: name, horse_registration_number: registration,
            horse_profile_id: profileId, identity_basis: identityBasis,
            positions: [] });
        }
        const frontThreshold = Math.ceil(fieldSize * 0.25);
        const thirdCorner = numeric(row.corner_3);
        const validThirdCorner = Number.isInteger(thirdCorner)
          && thirdCorner >= 1 && thirdCorner <= fieldSize ? thirdCorner : null;
        const firstScore = 100 * (fieldSize - position) / (fieldSize - 1);
        const thirdCornerScore = validThirdCorner === null ? null
          : 100 * (fieldSize - validThirdCorner) / (fieldSize - 1);
        samples.get(identity).positions.push({
          date: String(row.date || ""),
          position,
          third_corner_position: validThirdCorner,
          field_size: fieldSize,
          is_front_quartile: position <= frontThreshold,
          is_leader: position === 1,
          score: firstScore,
          third_corner_score: thirdCornerScore,
          position_retention_score: thirdCornerScore === null ? null
            : (firstScore + thirdCornerScore) / 2
        });
      }
    }

    return Array.from(samples.values())
      .filter(item => item.positions.length >= minStarts)
      .map(item => {
        const ordered = item.positions.slice().sort((a, b) => b.date.localeCompare(a.date));
        const averagePosition = ordered.reduce((sum, sample) => sum + sample.position, 0) / ordered.length;
        const averageScore = ordered.reduce((sum, sample) => sum + sample.score, 0) / ordered.length;
        const frontCount = ordered.filter(sample => sample.is_front_quartile).length;
        const leaderCount = ordered.filter(sample => sample.is_leader).length;
        const retentionSamples = ordered.filter(sample => sample.position_retention_score !== null);
        const averageRetention = retentionSamples.length
          ? retentionSamples.reduce((sum, sample) => sum + sample.position_retention_score, 0)
            / retentionSamples.length : null;
        const averageThirdCorner = retentionSamples.length
          ? retentionSamples.reduce((sum, sample) => sum + sample.third_corner_position, 0)
            / retentionSamples.length : null;
        return {
          horse_name: item.horse_name,
          horse_registration_number: item.horse_registration_number,
          horse_profile_id: item.horse_profile_id,
          identity_basis: item.identity_basis,
          sample_count: ordered.length,
          average_first_recorded_position: Number(averagePosition.toFixed(2)),
          average_forward_position_score: Number(averageScore.toFixed(1)),
          front_quartile_count: frontCount,
          front_quartile_rate: Number((frontCount / ordered.length).toFixed(4)),
          leader_count: leaderCount,
          leader_rate: Number((leaderCount / ordered.length).toFixed(4)),
          third_corner_sample_count: retentionSamples.length,
          average_third_corner_position: averageThirdCorner === null
            ? null : Number(averageThirdCorner.toFixed(2)),
          position_retention_score: averageRetention === null
            ? null : Number(averageRetention.toFixed(1)),
          metric_basis: "first_recorded_checkpoint_position",
          retention_metric_basis: "first_checkpoint_and_explicit_corner_3",
          recent_samples: ordered
        };
      })
      .sort((a, b) => b.average_forward_position_score - a.average_forward_position_score
        || a.horse_name.localeCompare(b.horse_name, "ja"));
  }

  function summarizeOfficialRaceLapSplits(records) {
    const races = new Map();
    for (const row of records || []) {
      const date = String(row.date || "").trim();
      const track = String(row.track || "").trim();
      const raceNumber = String(row.race_number || "").trim();
      if (!date || !track || !raceNumber) continue;
      const key = [date, track, raceNumber].join("|");
      if (!races.has(key)) races.set(key, []);
      races.get(key).push(row);
    }

    const summaries = [];
    for (const [key, rows] of races.entries()) {
      const candidates = rows.map(row => Array.isArray(row.race_lap_times)
        ? row.race_lap_times.map(numeric) : null);
      if (!candidates.length || candidates.some(laps =>
        !laps || laps.length < 5 || laps.some(value => value === null || value <= 0)
      )) continue;
      const signature = candidates[0].join(",");
      if (candidates.some(laps => laps.join(",") !== signature)) continue;
      const laps = candidates[0];
      const sum = values => Number(values.reduce((total, value) => total + value, 0).toFixed(1));
      summaries.push({
        race_key: key,
        date: String(rows[0].date),
        track: String(rows[0].track),
        race_number: rows[0].race_number,
        surface: rows[0].surface || null,
        distance: numeric(rows[0].distance),
        going: rows[0].going || null,
        runner_record_count: rows.length,
        lap_count: laps.length,
        first3f: sum(laps.slice(0, 3)),
        first5f: sum(laps.slice(0, 5)),
        final3f: sum(laps.slice(-3)),
        lap_times: laps
      });
    }
    return summaries.sort((a, b) => b.date.localeCompare(a.date)
      || String(a.track).localeCompare(String(b.track), "ja")
      || Number(a.race_number) - Number(b.race_number));
  }


  function summarizeRacePacePosition(records) {
    const races = new Map();
    for (const row of records || []) {
      const date = String(row.date || "").trim();
      const track = String(row.track || "").trim();
      const raceNumber = String(row.race_number || "").trim();
      if (!date || !track || !raceNumber) continue;
      const raceKey = [date, track, raceNumber].join("|");
      if (!races.has(raceKey)) races.set(raceKey, []);
      races.get(raceKey).push(row);
    }

    const results = [];
    for (const [raceKey, rows] of races.entries()) {
      if (rows.some(row => /障害/.test(String(row.race_class || "") + String(row.race_type || "")))) continue;
      const fieldSize = numeric(rows[0] && rows[0].field_size);
      const distance = numeric(rows[0] && rows[0].distance);
      if (!Number.isInteger(fieldSize) || fieldSize < 3
          || rows.some(row => numeric(row.field_size) !== fieldSize)
          || !Number.isInteger(distance) || distance < 1000 || distance > 5000
          || distance % 200 !== 0
          || rows.some(row => numeric(row.distance) !== distance)) continue;
      const byNumber = new Map();
      let invalidField = false;
      for (const row of rows) {
        const number = numeric(row.horse_number);
        if (!Number.isInteger(number) || number < 1 || number > fieldSize || byNumber.has(number)) {
          invalidField = true;
          break;
        }
        byNumber.set(number, row);
      }
      if (invalidField || byNumber.size !== fieldSize) continue;

      const lapCandidates = rows.map(row => Array.isArray(row.race_lap_times)
        ? row.race_lap_times.map(numeric) : null);
      if (lapCandidates.some(laps => !laps || laps.length !== distance / 200
          || laps.some(value => value === null || value < 8 || value > 40))) continue;
      const lapSignature = lapCandidates[0].join(",");
      if (lapCandidates.some(laps => laps.join(",") !== lapSignature)) continue;
      const laps = lapCandidates[0];
      const first3f = Number(laps.slice(0, 3).reduce((sum, value) => sum + value, 0).toFixed(1));
      const final3f = Number(laps.slice(-3).reduce((sum, value) => sum + value, 0).toFixed(1));
      const delta = Number((first3f - final3f).toFixed(1));
      const pacePattern = delta <= -0.5 ? "前半3F優勢"
        : delta >= 0.5 ? "後半3F優勢" : "前後半の差が小さい";

      for (const row of byNumber.values()) {
        const checkpointText = String(row.corner_positions || "").trim();
        const checkpoint = checkpointText.match(/^(\d{1,2})(?:-\d{1,2}){1,3}$/);
        const firstPosition = checkpoint ? Number(checkpoint[1]) : null;
        if (!Number.isInteger(firstPosition) || firstPosition < 1 || firstPosition > fieldSize) continue;
        const third = numeric(row.corner_3);
        const thirdPosition = Number.isInteger(third) && third >= 1 && third <= fieldSize ? third : null;
        const name = String(row.horse_name || "").trim();
        const registration = registrationNumber(row.horse_registration_number);
        const profileId = horseProfileId(row.horse_profile_id);
        if (!name || (!registration && !profileId)) continue;
        results.push({
          race_key: raceKey,
          date: String(rows[0].date),
          track: String(row.track),
          race_number: row.race_number,
          race_class: row.race_class || null,
          surface: row.surface || null,
          distance: numeric(row.distance),
          going: row.going || null,
          horse_name: name,
          horse_registration_number: registration,
          horse_profile_id: profileId,
          identity_basis: registration ? "official_registration_number" : "official_horse_profile_id",
          horse_number: numeric(row.horse_number),
          field_size: fieldSize,
          first_recorded_position: firstPosition,
          third_corner_position: thirdPosition,
          first3f,
          final3f,
          first3f_minus_final3f: delta,
          pace_pattern: pacePattern,
          position_context: firstPosition <= Math.ceil(fieldSize * 0.25) ? "序盤前方"
            : firstPosition >= Math.ceil(fieldSize * 0.75) ? "序盤後方" : "序盤中団",
          warning: "前後半ラップはレース全体の比較です。個別馬のテン速度や、この1走だけでの展開適性を示すものではありません。"
        });
      }
    }
    return results.sort((a, b) => b.date.localeCompare(a.date)
      || String(a.track).localeCompare(String(b.track), "ja")
      || Number(a.race_number) - Number(b.race_number)
      || a.horse_number - b.horse_number);
  }


  function summarizeClassPaceConditions(records, options) {
    const settings = options || {};
    const minRaces = settings.minRaces === undefined ? 3 : settings.minRaces;
    if (!Number.isInteger(minRaces) || minRaces < 1) {
      throw new RangeError("minRaces must be a positive integer");
    }
    const races = new Map();
    for (const row of records || []) {
      const date = String(row.date || "").trim();
      const track = String(row.track || "").trim();
      const raceNumber = String(row.race_number || "").trim();
      if (!date || !track || !raceNumber) continue;
      const key = [date, track, raceNumber].join("|");
      if (!races.has(key)) races.set(key, []);
      races.get(key).push(row);
    }

    const positionRows = summarizeRacePacePosition(records);
    const positionByRace = new Map();
    for (const row of positionRows) {
      if (!positionByRace.has(row.race_key)) positionByRace.set(row.race_key, []);
      positionByRace.get(row.race_key).push(row);
    }

    const groups = new Map();
    for (const [raceKey, rows] of races.entries()) {
      const classes = [...new Set(rows.map(row => String(row.race_class || "").trim()).filter(Boolean))];
      if (classes.length !== 1 || !/1勝クラス|2勝クラス/.test(classes[0])) continue;
      if (rows.some(row => /障害/.test(String(row.race_class || "") + String(row.race_type || "")))) continue;
      const surfaces = [...new Set(rows.map(row => String(row.surface || "").trim()).filter(Boolean))];
      const distances = [...new Set(rows.map(row => numeric(row.distance)).filter(value => value !== null))];
      const goings = [...new Set(rows.map(row => String(row.going || "").trim()).filter(Boolean))];
      if (surfaces.length !== 1 || distances.length !== 1 || goings.length !== 1) continue;
      const fieldSize = numeric(rows[0] && rows[0].field_size);
      if (!Number.isInteger(fieldSize) || fieldSize < 3
          || rows.length !== fieldSize
          || rows.some(row => numeric(row.field_size) !== fieldSize)) continue;
      const numbers = rows.map(row => numeric(row.horse_number));
      if (numbers.some(number => !Number.isInteger(number) || number < 1 || number > fieldSize)
          || new Set(numbers).size !== fieldSize) continue;
      const lapArrays = rows.map(row => Array.isArray(row.race_lap_times)
        ? row.race_lap_times.map(numeric) : null);
      if (lapArrays.some(laps => !laps || laps.length < 6
          || laps.some(value => value === null || value < 8 || value > 40))) continue;
      const signature = lapArrays[0].join(",");
      if (lapArrays.some(laps => laps.join(",") !== signature)) continue;
      const laps = lapArrays[0];
      const first3f = Number(laps.slice(0, 3).reduce((sum, value) => sum + value, 0).toFixed(1));
      const final3f = Number(laps.slice(-3).reduce((sum, value) => sum + value, 0).toFixed(1));
      const delta = Number((first3f - final3f).toFixed(1));
      const pacePattern = delta <= -0.5 ? "前半3F優勢"
        : delta >= 0.5 ? "後半3F優勢" : "前後半の差が小さい";
      const key = [classes[0], surfaces[0], distances[0], goings[0], rows[0].track].join("|");
      if (!groups.has(key)) groups.set(key, {
        race_class: classes[0], surface: surfaces[0], distance: distances[0],
        going: goings[0], track: rows[0].track, races: []
      });
      const positions = positionByRace.get(raceKey) || [];
      const forwardCount = positions.filter(item => item.position_context === "序盤前方").length;
      groups.get(key).races.push({
        race_key: raceKey, first3f, final3f, delta, pace_pattern: pacePattern,
        forward_count: forwardCount, position_count: positions.length
      });
    }

    return Array.from(groups.values())
      .filter(group => group.races.length >= minRaces)
      .map(group => {
        const count = group.races.length;
        const paceCounts = { "前半3F優勢": 0, "前後半の差が小さい": 0, "後半3F優勢": 0 };
        group.races.forEach(race => { paceCounts[race.pace_pattern] += 1; });
        const totalPositions = group.races.reduce((sum, race) => sum + race.position_count, 0);
        const totalForward = group.races.reduce((sum, race) => sum + race.forward_count, 0);
        return {
          race_class: group.race_class, surface: group.surface, distance: group.distance,
          going: group.going, track: group.track, race_count: count,
          average_first3f: Number((group.races.reduce((sum, race) => sum + race.first3f, 0) / count).toFixed(1)),
          average_final3f: Number((group.races.reduce((sum, race) => sum + race.final3f, 0) / count).toFixed(1)),
          average_first3f_minus_final3f: Number((group.races.reduce((sum, race) => sum + race.delta, 0) / count).toFixed(1)),
          pace_pattern_counts: paceCounts,
          forward_position_rate: totalPositions
            ? Number((totalForward / totalPositions).toFixed(4)) : null,
          forward_position_sample_count: totalPositions,
          race_keys: group.races.map(race => race.race_key),
          metric_basis: "complete_flat_race_fields_and_identical_race_laps",
          warning: "条件別の記述統計です。3レース以上の集計でも予測・展開適合度を示すものではありません。"
        };
      })
      .sort((a, b) => a.race_class.localeCompare(b.race_class, "ja")
        || a.surface.localeCompare(b.surface, "ja") || a.distance - b.distance
        || a.going.localeCompare(b.going, "ja") || a.track.localeCompare(b.track, "ja"));
  }


  function summarizeHorsePacePositionHistory(records, options) {
    const settings = options || {};
    const minStarts = settings.minStarts === undefined ? 3 : settings.minStarts;
    if (!Number.isInteger(minStarts) || minStarts < 1) {
      throw new RangeError("minStarts must be a positive integer");
    }
    const source = Array.isArray(records) ? records : [];
    const paceRows = summarizeRacePacePosition(source);
    const grouped = new Map();
    for (const item of paceRows) {
      const sourceRaceClass = String(item.race_class || "").trim();
      // Official race labels often include age/sex prefixes, e.g. "3歳以上1勝クラス".
      // Normalize only recognized flat-race class labels; do not infer unknown classes.
      const raceClass = /2勝クラス/.test(sourceRaceClass) ? "2勝クラス"
        : /1勝クラス/.test(sourceRaceClass) ? "1勝クラス" : null;
      if (!raceClass || /障害/.test(sourceRaceClass)) continue;
      const identity = item.horse_registration_number
        ? "registration:" + item.horse_registration_number
        : item.horse_profile_id ? "profile:" + item.horse_profile_id : null;
      if (!identity) continue;
      const matches = source.filter(row =>
        String(row.date || "").trim() === item.date
        && String(row.track || "").trim() === item.track
        && String(row.race_number || "").trim() === String(item.race_number)
        && numeric(row.horse_number) === item.horse_number
      );
      if (matches.length !== 1) continue;
      const row = matches[0];
      const finishScore = normalizedFinishScore(row);
      if (finishScore === null) continue;
      const key = [identity, raceClass, item.track, item.surface || "",
        item.distance || "", item.going || "", item.pace_pattern,
        item.position_context].join("|");
      if (!grouped.has(key)) grouped.set(key, {
        identity, horse_name: item.horse_name,
        horse_registration_number: item.horse_registration_number,
        horse_profile_id: item.horse_profile_id,
        identity_basis: item.identity_basis, race_class: raceClass,
        track: item.track, surface: item.surface, distance: item.distance,
        going: item.going, pace_pattern: item.pace_pattern,
        position_context: item.position_context, races: new Set(), scores: [], top3: 0
      });
      const group = grouped.get(key);
      if (group.races.has(item.race_key)) continue;
      group.races.add(item.race_key);
      group.scores.push(finishScore);
      const finish = numeric(row.finish);
      if (finish !== null && Number.isInteger(finish) && finish <= 3) group.top3 += 1;
    }
    return Array.from(grouped.values())
      .filter(group => group.races.size >= minStarts)
      .map(group => ({
        horse_name: group.horse_name,
        horse_registration_number: group.horse_registration_number,
        horse_profile_id: group.horse_profile_id,
        identity_basis: group.identity_basis,
        race_class: group.race_class, track: group.track,
        surface: group.surface, distance: group.distance, going: group.going,
        pace_pattern: group.pace_pattern, position_context: group.position_context,
        race_count: group.races.size, sample_count: group.scores.length,
        average_finish_score: Number((group.scores.reduce((sum, value) => sum + value, 0)
          / group.scores.length).toFixed(1)),
        top3_rate: Number((group.top3 / group.scores.length).toFixed(4)),
        metric_basis: "verified_identity_complete_flat_race_laps_and_positions",
        warning: "同一馬の実績を条件別に集計した記述統計です。少数標本や条件差があり、将来の着順を予測するものではありません。"
      }))
      .sort((a, b) => b.race_count - a.race_count
        || b.average_finish_score - a.average_finish_score
        || a.horse_name.localeCompare(b.horse_name, "ja"));
  }

  function summarizePacePositionOutcomes(records, options) {
    const settings = options || {};
    const minRaces = settings.minRaces === undefined ? 3 : settings.minRaces;
    if (!Number.isInteger(minRaces) || minRaces < 1) {
      throw new RangeError("minRaces must be a positive integer");
    }
    const paceRows = summarizeRacePacePosition(records);
    const groups = new Map();
    for (const item of paceRows) {
      const raceClass = String(item.race_class || "").trim();
      if (!/1勝クラス|2勝クラス/.test(raceClass) || /障害/.test(raceClass)) continue;
      const sourceRace = (records || []).filter(row =>
        String(row.date || "").trim() === item.date
        && String(row.track || "").trim() === item.track
        && String(row.race_number || "").trim() === String(item.race_number)
        && numeric(row.horse_number) === item.horse_number
      );
      if (sourceRace.length !== 1) continue;
      const row = sourceRace[0];
      const finishScore = normalizedFinishScore(row);
      if (finishScore === null) continue;
      const key = [raceClass, item.track, item.surface || "", item.distance || "",
        item.going || "", item.pace_pattern, item.position_context].join("|");
      if (!groups.has(key)) groups.set(key, {
        race_class: raceClass, track: item.track, surface: item.surface,
        distance: item.distance, going: item.going,
        pace_pattern: item.pace_pattern, position_context: item.position_context,
        races: new Set(), scores: [], top3: 0
      });
      const group = groups.get(key);
      group.races.add(item.race_key);
      group.scores.push(finishScore);
      if (Number.isInteger(numeric(row.finish)) && numeric(row.finish) <= 3) group.top3 += 1;
    }
    return Array.from(groups.values()).filter(group => group.races.size >= minRaces)
      .map(group => ({
        race_class: group.race_class, track: group.track, surface: group.surface,
        distance: group.distance, going: group.going, pace_pattern: group.pace_pattern,
        position_context: group.position_context, race_count: group.races.size,
        runner_sample_count: group.scores.length,
        average_finish_score: Number((group.scores.reduce((sum, value) => sum + value, 0)
          / group.scores.length).toFixed(1)),
        top3_rate: Number((group.top3 / group.scores.length).toFixed(4)),
        metric_basis: "verified_identity_and_complete_flat_race_laps_positions",
        warning: "3レース以上の記述統計です。少数標本・条件差があり、個別馬の予測値ではありません。"
      }))
      .sort((a, b) => a.race_class.localeCompare(b.race_class, "ja")
        || a.track.localeCompare(b.track, "ja") || a.distance - b.distance
        || a.pace_pattern.localeCompare(b.pace_pattern, "ja")
        || a.position_context.localeCompare(b.position_context, "ja"));
  }


  function summarizeIntegratedPaceLast3fOutcomes(records, options) {
    const settings = options || {};
    const minRaces = settings.minRaces === undefined ? 3 : settings.minRaces;
    if (!Number.isInteger(minRaces) || minRaces < 1) {
      throw new RangeError("minRaces must be a positive integer");
    }
    const paceRows = summarizeRacePacePosition(records);
    const raceMap = new Map();
    for (const row of records || []) {
      const key = [String(row.date || "").trim(), String(row.track || "").trim(),
        String(row.race_number || "").trim()].join("|");
      if (key === "||") continue;
      if (!raceMap.has(key)) raceMap.set(key, []);
      raceMap.get(key).push(row);
    }
    const groups = new Map();
    for (const [raceKey, rows] of raceMap.entries()) {
      if (rows.some(row => /障害/.test(String(row.race_class || "") + String(row.race_type || "") + String(row.surface || "")))) continue;
      const fieldSize = numeric(rows[0] && rows[0].field_size);
      if (!Number.isInteger(fieldSize) || fieldSize < 3 || rows.length !== fieldSize
          || rows.some(row => numeric(row.field_size) !== fieldSize)) continue;
      const metadataFields = ["race_class", "surface", "distance", "going", "track"];
      if (metadataFields.some(field => {
        const values = new Set(rows.map(row => String(row[field] || "").trim()));
        return values.size !== 1 || values.has("");
      })) continue;
      const byNumber = new Map();
      let invalid = false;
      for (const row of rows) {
        const number = numeric(row.horse_number);
        if (!Number.isInteger(number) || number < 1 || number > fieldSize || byNumber.has(number)) { invalid = true; break; }
        byNumber.set(number, row);
      }
      if (invalid || byNumber.size !== fieldSize) continue;
      const finishers = [...byNumber.values()].filter(row => normalizedFinishScore(row) !== null);
      const nonFinishers = [...byNumber.values()].filter(row => String(row.result_status || "").trim() !== "");
      if (finishers.length + nonFinishers.length !== fieldSize || finishers.length < 3) continue;
      const timed = finishers.map(row => ({ row, time: individualLast3fValue(row) }));
      if (timed.some(item => item.time === null || item.time <= 0)) continue;
      timed.sort((a,b) => a.time-b.time);
      const ranks = new Map();
      let pos = 0;
      while (pos < timed.length) {
        let end = pos+1;
        while (end < timed.length && timed[end].time === timed[pos].time) end++;
        const rank = ((pos+1)+end)/2;
        for (let index=pos; index<end; index++) ranks.set(numeric(timed[index].row.horse_number),rank);
        pos=end;
      }
      const total = timed.length;
      const racePaceRows = paceRows.filter(item => item.race_key === raceKey);
      // A partial set of identified runners is not a valid field-level comparison.
      if (racePaceRows.length !== fieldSize
          || new Set(racePaceRows.map(item => item.horse_number)).size !== fieldSize) continue;
      for (const item of racePaceRows) {
        const rank = ranks.get(item.horse_number);
        if (!Number.isFinite(rank)) continue;
        const last3fBand = rank <= Math.ceil(total/3) ? "上位1/3"
          : rank > Math.floor(total*2/3) ? "下位1/3" : "中位1/3";
        const row = byNumber.get(item.horse_number);
        const finishScore = normalizedFinishScore(row);
        if (finishScore === null) continue;
        const raceClass = String(item.race_class || "").trim();
        if (!/1勝クラス|2勝クラス/.test(raceClass) || /障害/.test(raceClass)) continue;
        const key = [raceClass,item.track,item.surface||"",item.distance||"",item.going||"",
          item.pace_pattern,item.position_context,last3fBand].join("|");
        if (!groups.has(key)) groups.set(key,{race_class:raceClass,track:item.track,surface:item.surface,
          distance:item.distance,going:item.going,pace_pattern:item.pace_pattern,
          position_context:item.position_context,last3f_band:last3fBand,races:new Set(),scores:[],top3:0});
        const group=groups.get(key);
        group.races.add(raceKey);group.scores.push(finishScore);
        if (numeric(row.finish)!==null&&numeric(row.finish)<=3) group.top3++;
      }
    }
    return [...groups.values()].filter(group=>group.races.size>=minRaces).map(group=>({
      race_class:group.race_class,track:group.track,surface:group.surface,distance:group.distance,
      going:group.going,pace_pattern:group.pace_pattern,position_context:group.position_context,
      last3f_band:group.last3f_band,race_count:group.races.size,runner_sample_count:group.scores.length,
      average_finish_score:Number((group.scores.reduce((sum,value)=>sum+value,0)/group.scores.length).toFixed(1)),
      top3_rate:Number((group.top3/group.scores.length).toFixed(4)),
      metric_basis:"complete_flat_race_laps_positions_and_individual_last3f_verified_identity",
      warning:"個別上がり3Fは同一レース内の順位帯です。3レース以上の記述統計であり、因果・予測を示しません。"
    })).sort((a,b)=>a.race_class.localeCompare(b.race_class,"ja")
      ||a.track.localeCompare(b.track,"ja")||a.distance-b.distance
      ||a.pace_pattern.localeCompare(b.pace_pattern,"ja")
      ||a.position_context.localeCompare(b.position_context,"ja")
      ||a.last3f_band.localeCompare(b.last3f_band,"ja"));
  }


  function summarizeHorseConditionPersistence(records, options) {
    const settings = options || {};
    const minStarts = settings.minStarts === undefined ? 2 : settings.minStarts;
    if (!Number.isInteger(minStarts) || minStarts < 2) {
      throw new RangeError("minStarts must be an integer of at least 2");
    }
    const raceConditions = new Map();
    for (const row of records || []) {
      const raceKey = [String(row.date || "").trim(), String(row.track || "").trim(),
        String(row.race_number || "").trim()].join("|");
      if (raceKey === "||") continue;
      if (!raceConditions.has(raceKey)) raceConditions.set(raceKey, []);
      raceConditions.get(raceKey).push(row);
    }
    const consistentRaceKeys = new Set();
    for (const [raceKey, rows] of raceConditions.entries()) {
      const fields = [
        new Set(rows.map(row => String(row.race_class || "").trim()).filter(Boolean)),
        new Set(rows.map(row => String(row.surface || "").trim()).filter(Boolean)),
        new Set(rows.map(row => String(row.going || "").trim()).filter(Boolean)),
        new Set(rows.map(row => numeric(row.distance)).filter(value => value !== null))
      ];
      if (fields.every(values => values.size === 1)) consistentRaceKeys.add(raceKey);
    }
    const runnerRows = summarizeRacePacePosition(records);
    const groups = new Map();
    for (const row of runnerRows) {
      if (!consistentRaceKeys.has(row.race_key)) continue;
      const raceClass = String(row.race_class || "").trim();
      if (!/1勝クラス|2勝クラス/.test(raceClass) || /障害/.test(raceClass)) continue;
      const surface = String(row.surface || "").trim();
      const going = String(row.going || "").trim();
      const distance = numeric(row.distance);
      if (!surface || !going || distance === null) continue;
      const identity = row.horse_registration_number
        ? "registration:" + row.horse_registration_number
        : row.horse_profile_id ? "profile_id:" + row.horse_profile_id : null;
      if (!identity) continue;
      const condition = [raceClass, row.track, surface, distance, going].join("|");
      const key = [condition, identity].join("::");
      if (!groups.has(key)) groups.set(key, {
        race_class: raceClass, track: row.track, surface, distance, going,
        horse_name: row.horse_name,
        horse_registration_number: row.horse_registration_number || null,
        horse_profile_id: row.horse_profile_id || null,
        identity_basis: row.identity_basis,
        starts: []
      });
      const third = row.third_corner_position;
      const retention = third === null ? null
        : (100 * (row.field_size - row.first_recorded_position) / (row.field_size - 1)
          + 100 * (row.field_size - third) / (row.field_size - 1)) / 2;
      groups.get(key).starts.push({
        race_key: row.race_key, date: row.date, pace_pattern: row.pace_pattern,
        first_recorded_position: row.first_recorded_position,
        third_corner_position: third,
        position_retention_score: retention === null ? null : Number(retention.toFixed(1))
      });
    }
    return Array.from(groups.values())
      .filter(group => group.starts.length >= minStarts)
      .map(group => {
        const starts = group.starts.slice().sort((a,b) => b.date.localeCompare(a.date));
        const retention = starts.filter(item => item.position_retention_score !== null);
        const paceCounts = { "前半3F優勢": 0, "前後半の差が小さい": 0, "後半3F優勢": 0 };
        starts.forEach(item => { paceCounts[item.pace_pattern] += 1; });
        return {
          race_class: group.race_class, track: group.track, surface: group.surface,
          distance: group.distance, going: group.going, horse_name: group.horse_name,
          horse_registration_number: group.horse_registration_number,
          horse_profile_id: group.horse_profile_id, identity_basis: group.identity_basis,
          start_count: starts.length, retention_sample_count: retention.length,
          average_position_retention_score: retention.length
            ? Number((retention.reduce((sum,item)=>sum+item.position_retention_score,0)/retention.length).toFixed(1))
            : null,
          pace_pattern_counts: paceCounts,
          recent_samples: starts,
          warning: "同一条件で観測された位置傾向の記述統計です。少数標本であり、将来の先行力・展開適合・勝率を予測するものではありません。"
        };
      })
      .sort((a,b) => (b.average_position_retention_score ?? -1) - (a.average_position_retention_score ?? -1)
        || b.start_count-a.start_count || a.horse_name.localeCompare(b.horse_name,"ja"));
  }

  function summarizeHorseProfileIdentityAudit(records) {
    const classes = new Map();
    const validProfileId = value => {
      const candidate = String(value || "").trim();
      return /^[A-Za-z0-9-]+\/[A-Za-z0-9-]+$/.test(candidate) ? candidate : null;
    };
    for (const row of records || []) {
      const raceClass = String(row.race_class || "").trim();
      if (!/1勝クラス|2勝クラス/.test(raceClass) || /障害/.test(raceClass)) continue;
      if (!classes.has(raceClass)) classes.set(raceClass, {
        runnerRecords: 0, validProfileRecords: 0, invalidOrMissingProfileRecords: 0,
        profiles: new Map()
      });
      const group = classes.get(raceClass);
      group.runnerRecords += 1;
      const profileId = validProfileId(row.horse_profile_id);
      if (!profileId) {
        group.invalidOrMissingProfileRecords += 1;
        continue;
      }
      group.validProfileRecords += 1;
      if (!group.profiles.has(profileId)) group.profiles.set(profileId, {
        records: 0, names: new Set()
      });
      const profile = group.profiles.get(profileId);
      profile.records += 1;
      const name = String(row.horse_name || "").normalize("NFKC").replace(/\s+/g, "").trim();
      if (name) profile.names.add(name);
    }
    return Array.from(classes.entries()).sort(([a], [b]) => a.localeCompare(b, "ja"))
      .map(([race_class, group]) => {
        const conflicts = Array.from(group.profiles.entries())
          .filter(([, profile]) => profile.names.size > 1)
          .map(([profile_id, profile]) => ({
            horse_profile_id: profile_id,
            horse_names: Array.from(profile.names).sort((a, b) => a.localeCompare(b, "ja")),
            record_count: profile.records
          }));
        return {
          race_class,
          runner_record_count: group.runnerRecords,
          valid_profile_id_record_count: group.validProfileRecords,
          missing_or_invalid_profile_id_record_count: group.invalidOrMissingProfileRecords,
          distinct_profile_id_count: group.profiles.size,
          repeated_profile_record_count: group.validProfileRecords - group.profiles.size,
          profile_id_name_conflict_count: conflicts.length,
          profile_id_name_conflicts: conflicts,
          records_per_profile_average: group.profiles.size
            ? Number((group.validProfileRecords / group.profiles.size).toFixed(2)) : null
        };
      });
  }

  function summarizeObservedBlinkerChanges(records) {
    const horses = new Map();
    for (const row of records || []) {
      const registration = registrationNumber(row.horse_registration_number);
      const profileId = String(row.horse_profile_id || "").trim();
      const verifiedProfileId = /^[A-Za-z0-9-]+\/[A-Za-z0-9-]+$/.test(profileId) ? profileId : null;
      const identity = verifiedProfileId ? "jra-profile:" + verifiedProfileId
        : registration ? "registration:" + registration : null;
      const date = String(row.date || "").trim();
      if (!identity || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(date)) continue;
      if (!horses.has(identity)) horses.set(identity, []);
      horses.get(identity).push(row);
    }
    const events = [];
    for (const [registration, rows] of horses.entries()) {
      const byDate = new Map();
      rows.forEach(row => {
        const date = String(row.date);
        if (!byDate.has(date)) byDate.set(date, []);
        byDate.get(date).push(row);
      });
      const ordered = Array.from(byDate.entries())
        .map(([date, sameDay]) => ({ date, row: sameDay.length === 1 ? sameDay[0] : null }))
        .sort((a, b) => a.date.localeCompare(b.date));
      for (let index = 1; index < ordered.length; index += 1) {
        const previous = ordered[index - 1];
        const current = ordered[index];
        // Unknown or ambiguous dates remain in sequence as barriers; never
        // infer a change by skipping an incomplete historical record.
        if (!previous.row || !current.row
            || previous.row.blinkers !== false || current.row.blinkers !== true) continue;
        events.push({
          horse_registration_number: registrationNumber(current.row.horse_registration_number) || null,
          horse_profile_id: String(current.row.horse_profile_id || "").trim() || null,
          horse_name: String(current.row.horse_name || previous.row.horse_name || ""),
          previous_date: previous.date,
          observed_change_date: current.date,
          previous_race: previous.row.race_number ?? null,
          observed_race: current.row.race_number ?? null,
          status: "初着用候補（連続して確認できた記録上の変化）",
          warning: "全出走履歴を確認できた保証はないため、初着用の確定判定ではありません。"
        });
      }
    }
    return events.sort((a, b) => b.observed_change_date.localeCompare(a.observed_change_date)
      || a.horse_name.localeCompare(b.horse_name, "ja"));
  }


  function summarizeBlinkerForwardHistory(records, options) {
    const source = Array.isArray(records) ? records : [];
    const settings = options || {};
    const minStarts = settings.minStarts === undefined ? 1 : settings.minStarts;
    if (!Number.isInteger(minStarts) || minStarts < 1) {
      throw new RangeError("minStarts must be a positive integer");
    }
    const events = summarizeObservedBlinkerChanges(source);
    return events.map(event => {
      const matchesEventHorse = row => event.horse_profile_id
        ? horseProfileId(row.horse_profile_id) === event.horse_profile_id
        : registrationNumber(row.horse_registration_number) === event.horse_registration_number;
      const priorHorseRows = source.filter(row => {
        const date = String(row.date || "").trim();
        return matchesEventHorse(row)
          && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(date)
          && date < event.observed_change_date;
      });
      const priorRaceKeys = new Set(priorHorseRows.map(row =>
        [String(row.date || "").trim(), String(row.track || "").trim(),
          String(row.race_number || "").trim()].join("|")
      ));
      const priorRaceRows = source.filter(row => {
        const date = String(row.date || "").trim();
        const key = [date, String(row.track || "").trim(),
          String(row.race_number || "").trim()].join("|");
        return date < event.observed_change_date && priorRaceKeys.has(key);
      });
      const positionRows = summarizeForwardPosition(priorRaceRows, { minStarts });
      const position = positionRows.find(item => event.horse_registration_number
        ? item.horse_registration_number === event.horse_registration_number
        : item.horse_profile_id === event.horse_profile_id);
      return {
        ...event,
        prior_forward_position_sample_count: position ? position.sample_count : 0,
        prior_front_quartile_rate: position ? position.front_quartile_rate : null,
        prior_leader_rate: position ? position.leader_rate : null,
        prior_average_first_recorded_position: position
          ? position.average_first_recorded_position : null,
        prior_third_corner_sample_count: position ? position.third_corner_sample_count : 0,
        prior_position_retention_score: position ? position.position_retention_score : null,
        prior_position_status: !position ? "着用前の完全な位置データなし"
          : position.sample_count >= 3 ? "着用前実績（3走以上）"
            : "暫定（着用前3走未満）"
      };
    });
  }

  return {
    distanceBand,
    performanceScore,
    individualLast3fValue,
    summarizeRelativeLast3f,
    summarizeForwardPosition,
    summarizeOfficialRaceLapSplits,
    summarizeRacePacePosition,
    summarizeClassPaceConditions,
    summarizePacePositionOutcomes,
    summarizeHorsePacePositionHistory,
    summarizeIntegratedPaceLast3fOutcomes,
    summarizeHorseConditionPersistence,
    summarizeHorseProfileIdentityAudit,
    summarizeObservedBlinkerChanges,
    summarizeBlinkerForwardHistory,
    integratedHorsePerformanceScore
  };
});
