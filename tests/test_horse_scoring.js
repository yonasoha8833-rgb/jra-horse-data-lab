"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  integratedHorsePerformanceScore,
  individualLast3fValue,
  summarizeRelativeLast3f,
  summarizeForwardPosition,
  summarizeOfficialRaceLapSplits,
  summarizeRacePacePosition,
  summarizeClassPaceConditions,
  summarizePacePositionOutcomes,
  summarizeIntegratedPaceLast3fOutcomes,
  summarizeHorseConditionPersistence,
  summarizeHorseProfileIdentityAudit,
  summarizeObservedBlinkerChanges,
  summarizeBlinkerForwardHistory
} = require("../horse_scoring.js");

function buildFourFactorFixture() {
  const specifications = [
    [1600, "良", 1],
    [1600, "良", 2],
    [1600, "重", 10],
    [2000, "良", 4],
    [2200, "良", 5],
    [1200, "良", 6]
  ];
  const horseRows = specifications.map(([distance, going, finish], index) => ({
    horse_name: "統合評価馬",
    horse_registration_number: "2020-12345",
    source_url: "race-" + (index + 1) + ".pdf",
    date: "2026-11-" + String(index + 1).padStart(2, "0"),
    track: "東京",
    race_number: 1,
    horse_number: 1,
    surface: "芝",
    distance,
    going,
    finish,
    field_size: 10,
    individual_last3f: 33
  }));
  const raceRows = [];
  for (const target of horseRows.slice(0, 3)) {
    raceRows.push({ ...target, finish: 1, field_size: 3 });
    raceRows.push({
      ...target,
      horse_name: "相手馬A",
      horse_registration_number: "2021-12345",
      horse_number: 2,
      finish: 2,
      individual_last3f: 34,
      field_size: 3
    });
    raceRows.push({
      ...target,
      horse_name: "相手馬B",
      horse_registration_number: "2022-12345",
      horse_number: 3,
      finish: 3,
      individual_last3f: 35,
      field_size: 3
    });
  }
  return { horseRows, raceRows };
}

test("integrated scoring penalizes explicit started non-finishers without guessing missing results", () => {
  const rows = [
    { horse_name: "中止含む馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: 1, field_size: 10 },
    { horse_name: "中止含む馬", date: "2026-11-02", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: 5, field_size: 10 },
    { horse_name: "中止含む馬", date: "2026-11-03", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: null,
      field_size: 10, result_status: "競走中止" },
    { horse_name: "中止含む馬", date: "2026-11-04", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: null,
      field_size: 10, result_status: "失格" },
    { horse_name: "中止含む馬", date: "2026-11-05", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: null,
      field_size: 10, result_status: "取消" },
    { horse_name: "中止含む馬", date: "2026-11-06", track: "東京", race_number: 1,
      horse_number: 1, surface: "芝", distance: 1600, going: "良", finish: null,
      field_size: 10 }
  ];

  const result = integratedHorsePerformanceScore(
    rows, [], { track: "東京", surface: "芝", distance: 1600, going: "良" }
  );

  assert.equal(result.baseline_sample_count, 4);
  assert.equal(result.baseline_used_sample_count, 4);
  assert.equal(result.baseline_score, 21.1);
  assert.equal(result.distance_sample_count, 4);
  assert.equal(result.going_sample_count, 4);
  assert.equal(result.components_used.includes("relative_last3f"), false);
});

test("shrinks sparse placing results toward a neutral prior", () => {
  const result = integratedHorsePerformanceScore(
    [{ date: "2026-11-01", finish: 1, field_size: 10 }],
    [],
    {}
  );

  assert.equal(result.baseline_score, 100);
  assert.equal(result.placing_score, 58.3);
  assert.equal(result.score, 58.3);
  assert.equal(result.baseline_used_sample_count, 1);
  assert.deepEqual(result.components_used, ["placing"]);
  assert.equal(result.confidence, "低め");
});

test("integrates placing, distance, going and relative individual last-3F", () => {
  const { horseRows, raceRows } = buildFourFactorFixture();
  const result = integratedHorsePerformanceScore(
    horseRows,
    raceRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseRegistrationNumber: "2020-12345" }
  );

  assert.equal(result.integrated, true);
  assert.equal(result.distance_sample_count, 3);
  assert.equal(result.distance_condition, "芝ダート・同距離");
  assert.equal(result.going_sample_count, 5);
  assert.equal(result.going_condition, "芝ダート・馬場状態");
  assert.equal(result.relative_last3f_sample_count, 3);
  assert.equal(result.relative_last3f_condition, "競馬場・芝ダート・距離");
  assert.equal(result.relative_last3f_raw_score, 100);
  assert.ok(result.relative_last3f_score < 100);
  assert.deepEqual(result.component_weights, {
    placing: 0.4,
    distance: 0.2,
    going: 0.2,
    relative_last3f: 0.2
  });
  const expected = result.placing_score * 0.4
    + result.distance_score * 0.2
    + result.going_score * 0.2
    + result.relative_last3f_score * 0.2;
  assert.equal(result.score, Number(expected.toFixed(1)));
  assert.equal(result.identity_basis, "official_registration_number");
  assert.equal(result.component_coverage_count, 4);
  assert.equal(result.component_coverage_total, 4);
  assert.equal(result.component_coverage_ratio, 1);
});

test("excludes same-source duplicate starts from integrated scoring", () => {
  const rows = [1, 2, 3].map((index, offset) => ({
    horse_name: "同一PDF重複馬",
    date: "2026-11-0" + index,
    track: "東京",
    race_number: index,
    horse_number: 1,
    surface: "芝",
    distance: 1600,
    going: "良",
    finish: offset + 1,
    field_size: 10,
    source_url: "annual-" + index + ".pdf"
  }));
  rows.push({ ...rows[1] });

  const result = integratedHorsePerformanceScore(
    rows, [],
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseName: "同一PDF重複馬" }
  );

  assert.equal(result.baseline_sample_count, 2);
  assert.equal(result.distance_sample_count, 0);
  assert.equal(result.going_sample_count, 0);
  assert.deepEqual(result.components_used, ["placing"]);
});

test("rejects conflicting registration and profile IDs in integrated scoring", () => {
  const { horseRows } = buildFourFactorFixture();
  const conditions = {
    track_surface_distance: [{
      condition: "東京 芝 1600m",
      sample_count: 3,
      average_relative_score: 100
    }]
  };
  const relativeSummaries = [
    {
      horse_name: "統合評価馬",
      horse_registration_number: "2021-12345",
      horse_profile_id: "pw-target/AA",
      conditions
    },
    {
      horse_name: "統合評価馬",
      horse_registration_number: "2020-12345",
      horse_profile_id: "pw-other/BB",
      conditions: {
        track_surface_distance: [{
          condition: "東京 芝 1600m",
          sample_count: 3,
          average_relative_score: 0
        }]
      }
    }
  ];
  const result = integratedHorsePerformanceScore(
    horseRows,
    [],
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    {
      horseRegistrationNumber: "2020-12345",
      horseProfileId: "pw-target/AA",
      relativeSummaries
    }
  );
  assert.equal(result.relative_last3f_score, null);
  assert.equal(result.relative_last3f_sample_count, 0);
  assert.equal(result.components_used.includes("relative_last3f"), false);
});

test("omits relative last-3F when supplied IDs match separate partial summaries", () => {
  const { horseRows } = buildFourFactorFixture();
  const conditions = {
    track_surface_distance: [{
      condition: "東京 芝 1600m",
      sample_count: 3,
      average_relative_score: 100
    }]
  };
  const result = integratedHorsePerformanceScore(
    horseRows,
    [],
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    {
      horseRegistrationNumber: "2020-12345",
      horseProfileId: "pw-target/AA",
      relativeSummaries: [
        {
          horse_name: "統合評価馬",
          horse_registration_number: null,
          horse_profile_id: "pw-target/AA",
          conditions
        },
        {
          horse_name: "統合評価馬",
          horse_registration_number: "2020-12345",
          horse_profile_id: null,
          conditions
        }
      ]
    }
  );
  assert.equal(result.relative_last3f_score, null);
  assert.equal(result.relative_last3f_sample_count, 0);
  assert.equal(result.components_used.includes("relative_last3f"), false);
});

test("uses exact JRA horse profile IDs for relative last-3F identity", () => {
  const raceRows = [];
  const horseRows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    const base = {
      date: "2026-11-0" + raceNumber,
      track: "京都",
      race_number: raceNumber,
      surface: "芝",
      distance: 1600,
      going: "良",
      field_size: 3
    };
    const target = {
      ...base, horse_name: "同名馬", horse_profile_id: "pw-target/AA",
      horse_number: 1, finish: 1, individual_last3f: 33
    };
    horseRows.push(target);
    raceRows.push(
      target,
      { ...base, horse_name: "同名馬", horse_profile_id: "pw-other/BB",
        horse_number: 2, finish: 2, individual_last3f: 34 },
      { ...base, horse_name: "第三馬", horse_profile_id: "pw-third/CC",
        horse_number: 3, finish: 3, individual_last3f: 35 }
    );
  }

  const summaries = summarizeRelativeLast3f(raceRows);
  assert.equal(summaries.length, 3);
  const targetSummary = summaries.find(item => item.horse_profile_id === "pw-target/AA");
  const sameNameOther = summaries.find(item => item.horse_profile_id === "pw-other/BB");
  assert.equal(targetSummary.identity_basis, "official_horse_profile_id");
  assert.equal(targetSummary.identity_verified, true);
  assert.equal(targetSummary.comparable_starts, 3);
  assert.equal(targetSummary.average_relative_score, 100);
  assert.notEqual(targetSummary.average_relative_score, sameNameOther.average_relative_score);

  const identified = integratedHorsePerformanceScore(
    horseRows, raceRows,
    { track: "京都", surface: "芝", distance: 1600, going: "良" },
    { horseProfileId: "pw-target/AA" }
  );
  assert.equal(identified.relative_last3f_sample_count, 3);
  assert.equal(identified.relative_last3f_raw_score, 100);
  assert.equal(identified.identity_basis, "official_horse_profile_id");

  const unidentified = integratedHorsePerformanceScore(
    horseRows, raceRows,
    { track: "京都", surface: "芝", distance: 1600, going: "良" }
  );
  assert.equal(unidentified.relative_last3f_score, null);
  assert.equal(unidentified.identity_basis, "unverified");
});

test("shrinks strong condition results toward overall form", () => {
  const horseRows = [];
  for (let index = 1; index <= 6; index += 1) {
    const targetCondition = index <= 3;
    horseRows.push({
      horse_name: "縮約確認馬",
      horse_registration_number: "2020-23456",
      source_url: "shrink-" + index + ".pdf",
      date: "2026-11-" + String(index).padStart(2, "0"),
      track: "東京",
      race_number: 1,
      horse_number: 1,
      surface: "芝",
      distance: targetCondition ? 1600 : 2000,
      going: targetCondition ? "良" : "重",
      finish: targetCondition ? 1 : 10,
      field_size: 10
    });
  }
  const result = integratedHorsePerformanceScore(
    horseRows,
    [],
    { surface: "芝", distance: 1600, going: "良" },
    { horseName: "縮約確認馬" }
  );
  assert.equal(result.distance_sample_count, 3);
  assert.equal(result.going_sample_count, 3);
  assert.ok(result.distance_score > result.baseline_score);
  assert.ok(result.distance_score < result.distance_raw_score);
  assert.ok(result.going_score > result.baseline_score);
  assert.ok(result.going_score < result.going_raw_score);
});

test("confidence uses the effective five-start baseline window", () => {
  const horseRows = Array.from({ length: 12 }, (_, index) => ({
    horse_name: "履歴多数馬",
    source_url: "history-" + index + ".pdf",
    date: "2026-10-" + String(index + 1).padStart(2, "0"),
    track: "東京",
    race_number: 1,
    horse_number: 1,
    surface: "芝",
    distance: 1600,
    going: "良",
    finish: (index % 4) + 1,
    field_size: 10
  }));
  const result = integratedHorsePerformanceScore(
    horseRows,
    [],
    { surface: "芝", distance: 1600, going: "良" },
    { horseName: "履歴多数馬" }
  );

  assert.equal(result.baseline_sample_count, 12);
  assert.equal(result.baseline_used_sample_count, 5);
  assert.equal(result.distance_sample_count, 12);
  assert.equal(result.going_sample_count, 12);
  assert.equal(result.component_coverage_count, 3);
  assert.equal(result.component_coverage_ratio, 0.75);
  assert.equal(result.confidence, "中程度");
});

test("downgrades confidence when only one of three suitability factors is available", () => {
  const horseRows = Array.from({ length: 5 }, (_, index) => ({
    horse_name: "距離だけの馬",
    date: "2026-11-" + String(index + 1).padStart(2, "0"),
    track: "東京",
    race_number: index + 1,
    horse_number: 1,
    surface: "芝",
    distance: 1600,
    finish: 1,
    field_size: 10
  }));
  const result = integratedHorsePerformanceScore(
    horseRows, [], { surface: "芝", distance: 1600 }, { horseName: "距離だけの馬" }
  );
  assert.equal(result.distance_sample_count, 5);
  assert.equal(result.going_score, null);
  assert.equal(result.relative_last3f_score, null);
  assert.equal(result.component_coverage_count, 2);
  assert.equal(result.component_coverage_ratio, 0.5);
  assert.equal(result.confidence, "低め");
});

test("omits condition components when sample sizes are insufficient", () => {
  const horseRows = [
    { horse_name: "少数馬", date: "2026-11-01", surface: "芝", distance: 1600, going: "良", finish: 1, field_size: 10 },
    { horse_name: "少数馬", date: "2026-11-02", surface: "芝", distance: 1600, going: "良", finish: 2, field_size: 10 }
  ];
  const raceRows = [
    { ...horseRows[0], track: "東京", race_number: 1, horse_number: 1, individual_last3f: 33 },
    { ...horseRows[0], horse_name: "相手馬", horse_number: 2, individual_last3f: 34 }
  ];
  const result = integratedHorsePerformanceScore(
    horseRows,
    raceRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseName: "少数馬" }
  );
  assert.equal(result.integrated, false);
  assert.equal(result.score, result.placing_score);
  assert.equal(result.component_weights.placing, 1);
  assert.equal(result.distance_score, null);
  assert.equal(result.going_score, null);
  assert.equal(result.relative_last3f_score, null);
  assert.equal(result.baseline_used_sample_count, 2);
  assert.equal(result.confidence, "低め");
  assert.equal(result.component_coverage_count, 1);
  assert.equal(result.component_coverage_ratio, 0.25);
});

test("does not count the same runner twice across different source PDFs", () => {
  const { horseRows, raceRows } = buildFourFactorFixture();
  const duplicated = horseRows.concat({
    ...horseRows[0],
    source_url: "graded-replay-copy.pdf"
  });
  const result = integratedHorsePerformanceScore(
    duplicated,
    raceRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseRegistrationNumber: "2020-12345" }
  );
  assert.equal(result.baseline_sample_count, 6);
  assert.equal(result.distance_sample_count, 3);
});

test("averages tied last-3F ranks and rejects invalid weights", () => {
  const rows = [
    { horse_name: "同着A", horse_registration_number: "2020-11111", date: "2026-11-01", track: "東京", race_number: 1, surface: "芝", distance: 1600, going: "良", horse_number: 1, finish: 1, field_size: 3, individual_last3f: 33 },
    { horse_name: "同着B", horse_registration_number: "2021-11111", date: "2026-11-01", track: "東京", race_number: 1, surface: "芝", distance: 1600, going: "良", horse_number: 2, finish: 2, field_size: 3, individual_last3f: 33 },
    { horse_name: "相手C", horse_registration_number: "2022-11111", date: "2026-11-01", track: "東京", race_number: 1, surface: "芝", distance: 1600, going: "良", horse_number: 3, finish: 3, field_size: 3, individual_last3f: 34 }
  ];
  const summaries = summarizeRelativeLast3f(rows, { minConditionStarts: 1 });
  const tied = summaries.find(item => item.horse_registration_number === "2020-11111");
  const score = tied.conditions.track.find(item => item.condition === "東京").average_relative_score;
  assert.equal(score, 75);
  assert.throws(() => integratedHorsePerformanceScore([], [], {}, { distanceWeight: -0.1 }), RangeError);
});



test("deduplicates the same race across sources and merges missing runner times", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    const runners = [
      { horse_name: "対象馬", horse_registration_number: "2020-12345",
        date: "2026-11-01", track: "東京", race_number: raceNumber,
        horse_number: 1, finish: 1, field_size: 3, surface: "芝",
        distance: 1600, going: "良", individual_last3f: 33 },
      { horse_name: "相手馬A", horse_registration_number: "2021-12345",
        date: "2026-11-01", track: "東京", race_number: raceNumber,
        horse_number: 2, finish: 2, field_size: 3, surface: "芝",
        distance: 1600, going: "良", individual_last3f: 34 },
      { horse_name: "相手馬B", horse_registration_number: "2022-12345",
        date: "2026-11-01", track: "東京", race_number: raceNumber,
        horse_number: 3, finish: 3, field_size: 3, surface: "芝",
        distance: 1600, going: "良", individual_last3f: 35 }
    ];
    rows.push(...runners.map(row => ({
      ...row, source_url: "annual-results.pdf", individual_last3f: null,
      last3f: 35.1, race_last3f: 35.1
    })));
    rows.push(...runners.map(row => ({
      ...row,
      horse_name: row.horse_number === 1 ? "対象　馬" : row.horse_name,
      source_url: "graded-replay.pdf"
    })));
  }

  const summaries = summarizeRelativeLast3f(rows, { minConditionStarts: 1 });
  const target = summaries.find(item => item.horse_registration_number === "2020-12345");
  assert.equal(target.conditions.track[0].sample_count, 3);
  assert.equal(target.conditions.track[0].average_relative_score, 100);
});

test("does not merge cross-source rows when horse number matches but horse name differs", () => {
  const rows = [
    { date: "2026-11-01", track: "東京", race_number: 1, horse_number: 1,
      horse_name: "対象馬", finish: 1, field_size: 3, individual_last3f: null,
      source_url: "annual-results.pdf" },
    { date: "2026-11-01", track: "東京", race_number: 1, horse_number: 2,
      horse_name: "相手馬A", finish: 2, field_size: 3, individual_last3f: 34,
      source_url: "annual-results.pdf" },
    { date: "2026-11-01", track: "東京", race_number: 1, horse_number: 3,
      horse_name: "相手馬B", finish: 3, field_size: 3, individual_last3f: 35,
      source_url: "annual-results.pdf" },
    { date: "2026-11-01", track: "東京", race_number: 1, horse_number: 1,
      horse_name: "別の馬名", finish: 1, field_size: 3, individual_last3f: 33,
      source_url: "graded-replay.pdf" }
  ];

  // The conflicting fourth row must not donate its individual time to the target.
  // Four rows for a declared three-horse field make the race unrankable.
  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});

test("rejects same-source duplicate runner rows in relative last-3F scoring", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    const base = {
      date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
      surface: "芝", distance: 1600, going: "良", field_size: 3,
      source_url: "same-official-source.pdf"
    };
    const runners = [
      { ...base, horse_name: "対象馬", horse_registration_number: "2020-12345",
        horse_number: 1, finish: 1, individual_last3f: 33 },
      { ...base, horse_name: "相手馬A", horse_registration_number: "2021-12345",
        horse_number: 2, finish: 2, individual_last3f: 34 },
      { ...base, horse_name: "相手馬B", horse_registration_number: "2022-12345",
        horse_number: 3, finish: 3, individual_last3f: 35 }
    ];
    rows.push(...runners, { ...runners[0] });
  }

  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});

test("keeps horse-specific last-3F comparisons separate by exact race class", () => {
  const raceRows = [];
  const horseRows = [];
  for (let index = 0; index < 6; index += 1) {
    const raceClass = index < 3 ? "1勝クラス" : "2勝クラス";
    const date = "2026-11-" + String(index + 1).padStart(2, "0");
    const base = {
      date, track: "東京", race_number: 1, surface: "芝", distance: 1600,
      going: "良", race_class: raceClass, field_size: 3
    };
    const targetTime = index < 3 ? 33 : 36;
    raceRows.push(
      { ...base, horse_name: "クラス比較対象馬", horse_registration_number: "2020-12345",
        horse_number: 1, finish: 1, individual_last3f: targetTime },
      { ...base, horse_name: "相手馬A", horse_registration_number: "2021-12345",
        horse_number: 2, finish: 2, individual_last3f: 34 },
      { ...base, horse_name: "相手馬B", horse_registration_number: "2022-12345",
        horse_number: 3, finish: 3, individual_last3f: 35 }
    );
    horseRows.push({
      date, track: "東京", race_number: 1, surface: "芝", distance: 1600,
      going: "良", race_class: raceClass, horse_name: "クラス比較対象馬",
      horse_registration_number: "2020-12345", horse_number: 1,
      finish: 1, field_size: 10, individual_last3f: targetTime,
      source_url: "horse-record-" + index + ".pdf"
    });
  }

  const summary = summarizeRelativeLast3f(raceRows)
    .find(item => item.horse_registration_number === "2020-12345");
  assert.equal(summary.conditions.race_class.length, 2);
  assert.equal(summary.conditions.race_class_surface_distance.length, 2);
  assert.equal(summary.conditions.race_class.find(item =>
    item.condition === "1勝クラス").sample_count, 3);
  assert.equal(summary.conditions.race_class.find(item =>
    item.condition === "2勝クラス").sample_count, 3);
  assert.equal(summary.conditions.race_class_surface_distance.find(item =>
    item.condition === "1勝クラス・芝・1600m").average_relative_score, 100);
  assert.equal(summary.conditions.race_class_surface_distance.find(item =>
    item.condition === "2勝クラス・芝・1600m").average_relative_score, 0);

  const oneWin = integratedHorsePerformanceScore(
    horseRows, raceRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良", race_class: "1勝クラス" },
    { horseRegistrationNumber: "2020-12345", minConditionStarts: 3 }
  );
  const twoWin = integratedHorsePerformanceScore(
    horseRows, raceRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良", race_class: "2勝クラス" },
    { horseRegistrationNumber: "2020-12345", minConditionStarts: 3 }
  );
  assert.equal(oneWin.relative_last3f_sample_count, 3);
  assert.equal(oneWin.relative_last3f_condition, "クラス・芝ダート・同距離");
  assert.equal(oneWin.relative_last3f_raw_score, 100);
  assert.equal(twoWin.relative_last3f_sample_count, 3);
  assert.equal(twoWin.relative_last3f_condition, "クラス・芝ダート・同距離");
  assert.equal(twoWin.relative_last3f_raw_score, 0);
});

test("exposes Python-compatible relative last-3F diagnostics and condition times", () => {
  const rows = [];
  for (let race = 1; race <= 3; race += 1) {
    const base = {
      date: "2026-11-0" + race, track: "東京", race_number: 1,
      surface: "芝", distance: 1600, going: "良", field_size: 3
    };
    rows.push(
      { ...base, horse_name: "診断対象馬", horse_registration_number: "2020-54321",
        horse_number: 1, finish: 1, individual_last3f: 33.2 },
      { ...base, horse_name: "診断相手馬A", horse_registration_number: "2021-54321",
        horse_number: 2, finish: 2, individual_last3f: 34.1 },
      { ...base, horse_name: "診断相手馬B", horse_registration_number: "2022-54321",
        horse_number: 3, finish: 3, individual_last3f: 35.0 }
    );
  }

  const target = summarizeRelativeLast3f(rows)
    .find(item => item.horse_registration_number === "2020-54321");
  assert.equal(target.identity_basis, "official_registration_number");
  assert.equal(target.identity_verified, true);
  assert.equal(target.comparable_starts, 3);
  assert.equal(target.average_relative_score, 100);
  assert.equal(target.conditions.track[0].sample_count, 3);
  assert.equal(target.conditions.track[0].average_relative_score, 100);
  assert.equal(target.conditions.track[0].average_individual_last3f, 33.2);
});

test("does not treat an explicit race-level last-3F as an individual legacy value", () => {
  assert.equal(individualLast3fValue({
    individual_last3f: null, last3f: 33.0, race_last3f: 35.0
  }), null);
  assert.equal(individualLast3fValue({
    individual_last3f: null, last3f: 33.0
  }), 33.0);
  assert.equal(individualLast3fValue({
    individual_last3f: 32.8, last3f: 33.0, race_last3f: 35.0
  }), 32.8);

  const rows = [1, 2, 3].map((horseNumber, index) => ({
    horse_name: "レース上がり誤認防止馬" + horseNumber,
    date: "2026-11-01", track: "東京", race_number: 1,
    horse_number: horseNumber, finish: horseNumber, field_size: 3,
    individual_last3f: null, last3f: 33 + index, race_last3f: 35.0
  }));
  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});

test("does not rank a race when a finisher's individual last-3F is missing", () => {
  const rows = [
    { horse_name: "計測馬A", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 1, finish: 1, field_size: 3, individual_last3f: 33 },
    { horse_name: "計測欠損馬", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 2, finish: 2, field_size: 3, individual_last3f: null },
    { horse_name: "計測馬C", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 3, finish: 3, field_size: 3, individual_last3f: 35 }
  ];
  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});

test("ranks all finishers while excluding an explicitly recorded non-finisher", () => {
  const rows = [
    { horse_name: "完走馬A", horse_profile_id: "finish/A", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 1, finish: 1, field_size: 4, individual_last3f: 33 },
    { horse_name: "完走馬B", horse_profile_id: "finish/B", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 2, finish: 2, field_size: 4, individual_last3f: 34 },
    { horse_name: "完走馬C", horse_profile_id: "finish/C", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 3, finish: 3, field_size: 4, individual_last3f: 35 },
    { horse_name: "中止馬", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 4, finish: null, field_size: 4, individual_last3f: null, result_status: "競走中止" }
  ];
  const summaries = summarizeRelativeLast3f(rows, { minConditionStarts: 1 });
  assert.equal(summaries.length, 3);
  assert.equal(summaries.find(item => item.horse_name === "完走馬A").conditions.track[0].average_relative_score, 100);
  assert.equal(summaries.some(item => item.horse_name === "中止馬"), false);
});

test("does not rank a race when a runner row is missing from the official field", () => {
  const rows = [
    { horse_name: "完走馬A", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 1, finish: 1, field_size: 4, individual_last3f: 33 },
    { horse_name: "完走馬B", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 2, finish: 2, field_size: 4, individual_last3f: 34 },
    { horse_name: "完走馬C", date: "2026-11-01", track: "東京", race_number: 1, horse_number: 3, finish: 3, field_size: 4, individual_last3f: 35 }
  ];
  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});


test("flags only an observed false-to-true blinker change with verified registration identity", () => {
  const { summarizeObservedBlinkerChanges } = require("../horse_scoring.js");
  const rows = [
    { horse_registration_number: "2020-12345", horse_name: "ブリンカー候補馬", date: "2026-10-01", race_number: 3, blinkers: false },
    { horse_registration_number: "2020-12345", horse_name: "ブリンカー候補馬", date: "2026-11-01", race_number: 5, blinkers: true },
    { horse_name: "識別番号なし", date: "2026-10-01", blinkers: false },
    { horse_name: "識別番号なし", date: "2026-11-01", blinkers: true }
  ];
  const result = summarizeObservedBlinkerChanges(rows);
  assert.equal(result.length, 1);
  assert.equal(result[0].horse_registration_number, "2020-12345");
  assert.equal(result[0].status, "初着用候補（連続して確認できた記録上の変化）");
});

test("uses exact JRA horse profile identity when registration number is absent", () => {
  const records = [
    { horse_profile_id: "pw01dud102023107074/0E", date: "2026-08-15", blinkers: false, horse_name: "ミラキュラスアース" },
    { horse_profile_id: "pw01dud102023107074/0E", date: "2026-11-15", blinkers: true, horse_name: "ミラキュラスアース" }
  ];
  const result = summarizeObservedBlinkerChanges(records);
  assert.equal(result.length, 1);
  assert.equal(result[0].horse_profile_id, "pw01dud102023107074/0E");
  assert.equal(result[0].horse_registration_number, null);
});

test("accepts hyphenated JRA profile IDs for observed blinker changes", () => {
  const records = [
    { horse_profile_id: "pw01dud10-2023/107074-0E", date: "2026-08-15", blinkers: false, horse_name: "ハイフンID馬" },
    { horse_profile_id: "pw01dud10-2023/107074-0E", date: "2026-11-15", blinkers: true, horse_name: "ハイフンID馬" }
  ];
  const result = summarizeObservedBlinkerChanges(records);
  assert.equal(result.length, 1);
  assert.equal(result[0].horse_profile_id, "pw01dud10-2023/107074-0E");
});



test("joins first-blinker candidates to complete verified pre-change forward-position history only", () => {
  const rows = [];
  const addRace = (date, raceNumber, targetPosition) => {
    for (let horseNumber = 1; horseNumber <= 3; horseNumber += 1) {
      const target = horseNumber === 1;
      const position = target ? targetPosition : horseNumber;
      rows.push({
        date, track: "東京", race_number: raceNumber,
        race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600,
        horse_number: horseNumber, field_size: 3,
        horse_name: target ? "初ブリンカー候補" : "相手馬" + horseNumber,
        horse_profile_id: target ? "pw-target/ID-01" : "pw-other-" + horseNumber + "/ID",
        corner_positions: [position, position, position, position].join("-"),
        corner_3: position,
        blinkers: target ? false : null
      });
    }
  };
  addRace("2026-08-01", 1, 1);
  addRace("2026-09-01", 2, 1);
  rows.push({
    date: "2026-11-01", track: "東京", race_number: 4,
    horse_name: "初ブリンカー候補", horse_profile_id: "pw-target/ID-01",
    blinkers: true
  });

  const result = summarizeBlinkerForwardHistory(rows);
  assert.equal(result.length, 1);
  assert.equal(result[0].prior_forward_position_sample_count, 2);
  assert.equal(result[0].prior_front_quartile_rate, 1);
  assert.equal(result[0].prior_leader_rate, 1);
  assert.equal(result[0].prior_position_status, "暫定（着用前3走未満）");
  assert.equal(result[0].observed_change_date, "2026-11-01");
});

test("does not join blinker forward history by horse name or include post-change starts", () => {
  const rows = [
    { date: "2026-08-01", track: "東京", race_number: 1, horse_name: "同名馬",
      blinkers: false, horse_number: 1, field_size: 3, corner_positions: "1-1-1-1" },
    { date: "2026-09-01", track: "東京", race_number: 1, horse_name: "同名馬",
      blinkers: true, horse_number: 1, field_size: 3, corner_positions: "1-1-1-1" }
  ];
  assert.deepEqual(summarizeBlinkerForwardHistory(rows), []);
});

test("does not infer a blinker change across unknown or ambiguous history", () => {
  const { summarizeObservedBlinkerChanges } = require("../horse_scoring.js");
  const rows = [
    { horse_registration_number: "2020-23456", date: "2026-09-01", blinkers: false },
    { horse_registration_number: "2020-23456", date: "2026-10-01", blinkers: null },
    { horse_registration_number: "2020-23456", date: "2026-11-01", blinkers: true },
    { horse_registration_number: "2021-23456", date: "2026-09-01", blinkers: false },
    { horse_registration_number: "2021-23456", date: "2026-09-01", blinkers: true }
  ];
  assert.deepEqual(summarizeObservedBlinkerChanges(rows), []);
});

test("summarizes forward position only from complete verified race fields", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 2; raceNumber += 1) {
    rows.push(
      { horse_name: "先行馬", horse_registration_number: "2020-12345",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 1, field_size: 3, corner_positions: "1-1-1-1" },
      { horse_name: "中団馬", horse_registration_number: "2021-12345",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 2, field_size: 3, corner_positions: "2-2-2-2" },
      { horse_name: "後方馬", horse_registration_number: "2022-12345",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 3, field_size: 3, corner_positions: "3-3-3-3" }
    );
  }
  const summaries = summarizeForwardPosition(rows, { minStarts: 2 });
  assert.equal(summaries.length, 3);
  assert.equal(summaries[0].horse_name, "先行馬");
  assert.equal(summaries[0].average_first_recorded_position, 1);
  assert.equal(summaries[0].average_forward_position_score, 100);
  assert.equal(summaries[2].average_forward_position_score, 0);
});

test("uses the first recorded checkpoint without assigning a corner number", () => {
  const rows = [
    { horse_name: "先行馬", horse_registration_number: "2020-12345",
      date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 1, field_size: 3, corner_positions: "1-1" },
    { horse_name: "中団馬", horse_registration_number: "2021-12345",
      date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 2, field_size: 3, corner_positions: "2-2" },
    { horse_name: "後方馬", horse_registration_number: "2022-12345",
      date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 3, field_size: 3, corner_positions: "3-3" }
  ];
  const summaries = summarizeForwardPosition(rows);
  assert.equal(summaries.length, 3);
  assert.equal(summaries[0].average_first_recorded_position, 1);
  assert.equal(Object.hasOwn(summaries[0], "average_early_position"), false);
});

test("does not group forward-position history by horse name alone", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    rows.push(
      { horse_name: "同名馬", date: "2026-11-0" + raceNumber, track: "東京",
        race_number: raceNumber, horse_number: 1, field_size: 3, corner_positions: "1-1" },
      { horse_name: "相手馬B", date: "2026-11-0" + raceNumber, track: "東京",
        race_number: raceNumber, horse_number: 2, field_size: 3, corner_positions: "2-2" },
      { horse_name: "相手馬C", date: "2026-11-0" + raceNumber, track: "東京",
        race_number: raceNumber, horse_number: 3, field_size: 3, corner_positions: "3-3" }
    );
  }
  assert.deepEqual(summarizeForwardPosition(rows), []);
});

test("separates same-named horses by official JRA profile ID and reports early-position rates", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 2; raceNumber += 1) {
    rows.push(
      { horse_name: "同名馬", horse_profile_id: "pw01horseA/AA",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 1, field_size: 8, corner_positions: "1-1-1-1" },
      { horse_name: "同名馬", horse_profile_id: "pw01horseB/BB",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 2, field_size: 8, corner_positions: "5-5-5-5" },
      { horse_name: "相手馬", horse_profile_id: "pw01horseC/CC",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: 3, field_size: 8, corner_positions: "8-8-8-8" },
      ...[4, 5, 6, 7, 8].map(number => ({
        horse_name: "その他" + number, horse_profile_id: "pw01other" + number + "/XX",
        date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
        horse_number: number, field_size: 8, corner_positions: number + "-" + number
      }))
    );
  }
  const summaries = summarizeForwardPosition(rows, { minStarts: 2 });
  const sameNamed = summaries.filter(item => item.horse_name === "同名馬");
  assert.equal(sameNamed.length, 2);
  const leader = sameNamed.find(item => item.horse_profile_id === "pw01horseA/AA");
  const midfield = sameNamed.find(item => item.horse_profile_id === "pw01horseB/BB");
  assert.equal(leader.identity_basis, "official_horse_profile_id");
  assert.equal(leader.front_quartile_count, 2);
  assert.equal(leader.front_quartile_rate, 1);
  assert.equal(leader.leader_count, 2);
  assert.equal(leader.leader_rate, 1);
  assert.equal(leader.metric_basis, "first_recorded_checkpoint_position");
  assert.equal(midfield.front_quartile_rate, 0);
  assert.equal(midfield.leader_rate, 0);
});

test("does not fall back to the legacy corner_3 field when official checkpoint text is absent", () => {
  const rows = [
    { horse_name: "先行馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 1, field_size: 3, corner_3: 1 },
    { horse_name: "中団馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 2, field_size: 3, corner_3: 2 },
    { horse_name: "後方馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 3, field_size: 3, corner_3: 3 }
  ];
  assert.deepEqual(summarizeForwardPosition(rows), []);
});

test("adds a separate early-to-third-corner position retention score only with explicit corner 3", () => {
  const rows = [];
  for (const raceNumber of [1, 2]) {
    for (const [horseNumber, name, registration, first, third] of [
      [1, "先行維持馬", "2020-12345", 1, 2],
      [2, "位置後退馬", "2021-12345", 2, 3],
      [3, "後方馬", "2022-12345", 3, 3]
    ]) {
      rows.push({
        date: `2026-11-0${raceNumber}`, track: "東京", race_number: raceNumber,
        horse_number: horseNumber, horse_name: name,
        horse_registration_number: registration, field_size: 3,
        corner_positions: `${first}-${first}-${first}-${first}`,
        corner_3: third
      });
    }
  }
  const summaries = summarizeForwardPosition(rows, { minStarts: 2 });
  const front = summaries.find(item => item.horse_name === "先行維持馬");
  const fade = summaries.find(item => item.horse_name === "位置後退馬");
  assert.equal(front.third_corner_sample_count, 2);
  assert.equal(front.position_retention_score, 75);
  assert.equal(front.average_third_corner_position, 2);
  assert.equal(fade.position_retention_score, 25);
  assert.equal(front.recent_samples[0].third_corner_position, 2);
});

test("does not infer third-corner position when corner_3 is missing", () => {
  const rows = [];
  for (const [horseNumber, name, first] of [
    [1, "前方馬", 1], [2, "中団馬", 2], [3, "後方馬", 3]
  ]) {
    rows.push({
      date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: horseNumber, horse_name: name, field_size: 3,
      corner_positions: `${first}-${first}-${first}-${first}`
    });
  }
  const summaries = summarizeForwardPosition(rows);
  assert.ok(summaries.every(item => item.position_retention_score === null));
  assert.ok(summaries.every(item => item.third_corner_sample_count === 0));
});

test("does not infer forward position from incomplete or duplicated race fields", () => {
  const rows = [
    { horse_name: "対象馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 1, field_size: 3, corner_3: 1 },
    { horse_name: "相手馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 2, field_size: 3, corner_3: 2 },
    { horse_name: "重複馬", date: "2026-11-01", track: "東京", race_number: 1,
      horse_number: 2, field_size: 3, corner_3: 3 }
  ];
  assert.deepEqual(summarizeForwardPosition(rows), []);
});

test("browser page inline JavaScript has valid syntax", () => {
  const html = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
  const start = html.indexOf("<script>");
  const end = html.indexOf("</script>", start);
  assert.ok(start >= 0 && end > start);
  const inlineScript = html.slice(start + "<script>".length, end);
  assert.doesNotThrow(() => new Function(inlineScript));
});

test("summarizes official first-3F, first-5F and final-3F lap splits", () => {
  const laps = [12.5, 11.2, 11.7, 12.3, 12.2, 11.8, 11.1, 11.6];
  const rows = [
    { date: "2026-11-15", track: "京都", race_number: 7, surface: "芝",
      distance: 1600, going: "重", race_lap_times: laps, horse_number: 1 },
    { date: "2026-11-15", track: "京都", race_number: 7, surface: "芝",
      distance: 1600, going: "重", race_lap_times: laps.slice(), horse_number: 2 }
  ];
  const result = summarizeOfficialRaceLapSplits(rows);
  assert.equal(result.length, 1);
  assert.equal(result[0].first3f, 35.4);
  assert.equal(result[0].first5f, 59.9);
  assert.equal(result[0].final3f, 34.5);
  assert.equal(result[0].runner_record_count, 2);
});

test("rejects inconsistent or incomplete official lap arrays", () => {
  const base = { date: "2026-11-15", track: "京都", race_number: 7 };
  assert.deepEqual(summarizeOfficialRaceLapSplits([
    { ...base, race_lap_times: [12, 11, 12, 12, 12] },
    { ...base, race_lap_times: [12, 11, 12, 12, 13] }
  ]), []);
  assert.deepEqual(summarizeOfficialRaceLapSplits([
    { ...base, race_lap_times: [12, 11, 12, 12] }
  ]), []);
});

test("validates the current official HTML sidecar race groups end to end", () => {
  const sidecarPath = path.join(__dirname, "..", "data", "jra_html_results.json");
  const sidecar = JSON.parse(fs.readFileSync(sidecarPath, "utf8"));
  const records = sidecar.records;
  assert.ok(records.length > 0);
  assert.equal(sidecar.record_count, records.length);
  const raceGroups = new Map();
  for (const row of records) {
    const key = [row.date, row.track, row.race_number].join("|");
    if (!raceGroups.has(key)) raceGroups.set(key, []);
    raceGroups.get(key).push(row);
    assert.ok(Number.isInteger(row.horse_number) && row.horse_number >= 1 && row.horse_number <= 18);
    assert.ok(Number.isInteger(row.field_size) && row.field_size > 1);
    if (row.corner_3 !== null && row.corner_3 !== undefined) {
      assert.ok(Number.isInteger(row.corner_3) && row.corner_3 >= 1 && row.corner_3 <= row.field_size);
    }
  }
  assert.ok(raceGroups.size >= 2);
  const expectedRaceSizes = [...raceGroups.values()]
    .map(group => group[0].field_size)
    .sort((a, b) => a - b);
  assert.deepEqual(
    [...raceGroups.values()].map(group => group.length).sort((a, b) => a - b),
    expectedRaceSizes
  );
  for (const group of raceGroups.values()) {
    const expectedSize = group[0].field_size;
    assert.equal(group.length, expectedSize);
    assert.equal(new Set(group.map(row => row.horse_number)).size, expectedSize);
    assert.ok(group.every(row => row.field_size === expectedSize));
    assert.ok(group.every(row => JSON.stringify(row.race_lap_times) === JSON.stringify(group[0].race_lap_times)));
  }
  const lapSummaries = summarizeOfficialRaceLapSplits(records);
  const expectedLapRaceSizes = [...raceGroups.values()]
    .filter(group => Array.isArray(group[0].race_lap_times))
    .map(group => group.length)
    .sort((a, b) => a - b);
  assert.equal(lapSummaries.length, expectedLapRaceSizes.length);
  assert.deepEqual(
    lapSummaries.map(item => item.runner_record_count).sort((a, b) => a - b),
    expectedLapRaceSizes
  );
  const forwardSummaries = summarizeForwardPosition(records);
  assert.ok(forwardSummaries.length > 0);
  assert.ok(forwardSummaries.every(item => item.sample_count >= 1));
});

test("integrated scoring includes confidence-shrunk forward position from complete fields", () => {
  const { horseRows, raceRows } = buildFourFactorFixture();
  const completeRows = raceRows.map(row => ({
    ...row,
    corner_positions: String(row.horse_number) + "-" + String(row.horse_number)
  }));
  const result = integratedHorsePerformanceScore(
    horseRows, completeRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseRegistrationNumber: "2020-12345", minConditionStarts: 3 }
  );
  assert.equal(result.forward_position_raw_score, 100);
  assert.equal(result.forward_position_sample_count, 3);
  assert.equal(result.forward_position_score, 68.8);
  assert.ok(!result.components_used.includes("forward_position"));
  assert.equal(result.component_coverage_total, 4);

  const optIn = integratedHorsePerformanceScore(
    horseRows, completeRows,
    { track: "東京", surface: "芝", distance: 1600, going: "良" },
    { horseRegistrationNumber: "2020-12345", minConditionStarts: 3, forwardPositionWeight: 0.1 }
  );
  assert.ok(optIn.components_used.includes("forward_position"));
  assert.equal(optIn.component_coverage_total, 5);
});


test("integrates race pace, first recorded position and within-race individual last3F rank for complete flat races", () => {
  const rows = [];
  const laps = [12,11,11,12,12,12,13,13];
  for (let race=1; race<=3; race++) {
    for (let horse=1; horse<=6; horse++) {
      rows.push({
        date:"2026-11-"+String(race).padStart(2,"0"),track:"京都",race_number:race,
        race_class:"3歳以上1勝クラス",surface:"芝",distance:1600,going:"良",
        horse_number:horse,horse_name:"統合馬"+horse,
        horse_registration_number:"2020-1234"+horse,field_size:6,finish:horse,
        corner_positions:String(horse)+"-"+String(horse)+"-"+String(horse)+"-"+String(horse),
        corner_3:horse,race_lap_times:laps.slice(),individual_last3f:30+horse
      });
    }
  }
  const result=summarizeIntegratedPaceLast3fOutcomes(rows,{minRaces:3});
  assert.ok(result.length>0);
  assert.ok(result.every(item=>item.race_count===3));
  assert.ok(result.some(item=>item.last3f_band==="上位1/3"));
  assert.ok(result.some(item=>item.last3f_band==="下位1/3"));
  assert.ok(result.every(item=>item.metric_basis.includes("individual_last3f")));
  const obstacle=rows.map(row=>({...row,race_class:"障害未勝利"}));
  assert.deepEqual(summarizeIntegratedPaceLast3fOutcomes(obstacle,{minRaces:1}),[]);
  const missing=rows.map(row=>({...row,individual_last3f:null}));
  assert.deepEqual(summarizeIntegratedPaceLast3fOutcomes(missing,{minRaces:1}),[]);
});

test("joins race-level early/late lap pattern with horse positions only for complete flat-race fields", () => {
  const laps = [12, 11, 11, 12, 12, 12, 13, 13];
  const rows = [
    { date: "2026-11-15", track: "京都", race_number: 7, race_class: "3歳以上1勝クラス",
      distance: 1600, horse_number: 1, horse_name: "先行馬", horse_registration_number: "2020-12345",
      field_size: 3, corner_positions: "1-1-1-1", corner_3: 2, race_lap_times: laps },
    { date: "2026-11-15", track: "京都", race_number: 7, race_class: "3歳以上1勝クラス",
      distance: 1600, horse_number: 2, horse_name: "中団馬", horse_registration_number: "2021-12345",
      field_size: 3, corner_positions: "2-2-2-2", corner_3: 2, race_lap_times: laps.slice() },
    { date: "2026-11-15", track: "京都", race_number: 7, race_class: "3歳以上1勝クラス",
      distance: 1600, horse_number: 3, horse_name: "後方馬", horse_registration_number: "2022-12345",
      field_size: 3, corner_positions: "3-3-3-3", corner_3: 3, race_lap_times: laps.slice() }
  ];
  const result = summarizeRacePacePosition(rows);
  assert.equal(result.length, 3);
  assert.equal(result[0].first3f, 34);
  assert.equal(result[0].final3f, 38);
  assert.equal(result[0].pace_pattern, "前半3F優勢");
  assert.equal(result[0].position_context, "序盤前方");
  assert.equal(result[0].third_corner_position, 2);
  assert.equal(result[0].identity_basis, "official_registration_number");
});

test("does not create pace-position scenarios from incomplete fields, inconsistent laps, or obstacle races", () => {
  const base = { date: "2026-11-15", track: "京都", race_number: 7,
    distance: 1600, field_size: 3, race_lap_times: [12, 11, 11, 12, 12, 12, 13, 13] };
  const incomplete = [
    { ...base, horse_number: 1, horse_name: "A", horse_registration_number: "2020-12345", corner_positions: "1-1" },
    { ...base, horse_number: 2, horse_name: "B", horse_registration_number: "2021-12345", corner_positions: "2-2" }
  ];
  assert.deepEqual(summarizeRacePacePosition(incomplete), []);
  const obstacle = [1, 2, 3].map(number => ({
    ...base, race_class: "障害未勝利", horse_number: number,
    horse_name: "馬"+number, horse_registration_number: "2020-1234"+number,
    corner_positions: number+"-"+number
  }));
  assert.deepEqual(summarizeRacePacePosition(obstacle), []);
  const inconsistent = [1, 2, 3].map(number => ({
    ...base, horse_number: number, horse_name: "馬"+number,
    horse_registration_number: "2020-1234"+number,
    corner_positions: number+"-"+number,
    race_lap_times: number === 3 ? [12, 11, 11, 12, 12, 12, 13, 12] : base.race_lap_times
  }));
  assert.deepEqual(summarizeRacePacePosition(inconsistent), []);
  const missingDistance = [1, 2, 3].map(number => ({
    ...base, distance: null, horse_number: number, horse_name: "馬"+number,
    horse_registration_number: "2020-1234"+number, corner_positions: number+"-"+number
  }));
  assert.deepEqual(summarizeRacePacePosition(missingDistance), []);
  const splitMismatch = [1, 2, 3].map(number => ({
    ...base, distance: 1800, horse_number: number, horse_name: "馬"+number,
    horse_registration_number: "2020-1234"+number, corner_positions: number+"-"+number
  }));
  assert.deepEqual(summarizeRacePacePosition(splitMismatch), []);
  const conflictingDistance = [1, 2, 3].map(number => ({
    ...base, distance: number === 3 ? 1800 : 1600,
    horse_number: number, horse_name: "馬"+number,
    horse_registration_number: "2020-1234"+number, corner_positions: number+"-"+number
  }));
  assert.deepEqual(summarizeRacePacePosition(conflictingDistance), []);
});



test("summarizes 1-win and 2-win class pace only after three complete flat races per exact condition", () => {
  const rows = [];
  const addRace = (date, raceNumber, raceClass, surface, distance, going, laps) => {
    for (let horseNumber = 1; horseNumber <= 3; horseNumber += 1) {
      rows.push({
        date, track: "京都", race_number: raceNumber, race_class: raceClass,
        surface, distance, going, horse_number: horseNumber, field_size: 3,
        horse_name: "馬" + horseNumber,
        horse_registration_number: "2020-1234" + horseNumber,
        race_lap_times: laps.slice(),
        corner_positions: horseNumber + "-" + horseNumber + "-" + horseNumber + "-" + horseNumber
      });
    }
  };
  addRace("2026-10-01", 1, "3歳以上1勝クラス", "芝", 1600, "良", [12,11,11,12,12,12,13,13]);
  addRace("2026-10-02", 2, "3歳以上1勝クラス", "芝", 1600, "良", [12,11,11,12,12,12,13,13]);
  addRace("2026-10-03", 3, "3歳以上1勝クラス", "芝", 1600, "良", [12,11,11,12,12,12,13,13]);
  addRace("2026-10-04", 4, "3歳以上2勝クラス", "芝", 1600, "良", [12,11,11,12,12,12,13,13]);
  addRace("2026-10-05", 5, "3歳以上2勝クラス", "芝", 1600, "良", [12,11,11,12,12,12,13,13]);
  const summaries = summarizeClassPaceConditions(rows);
  assert.equal(summaries.length, 1);
  assert.equal(summaries[0].race_class, "3歳以上1勝クラス");
  assert.equal(summaries[0].race_count, 3);
  assert.equal(summaries[0].average_first3f, 34);
  assert.equal(summaries[0].average_final3f, 38);
  assert.equal(summaries[0].pace_pattern_counts["前半3F優勢"], 3);
  assert.equal(summaries[0].forward_position_rate, 0.3333);
  assert.equal(summaries[0].forward_position_sample_count, 9);
});

test("does not aggregate obstacle, incomplete-field, or conflicting-lap races for class pace", () => {
  const base = { date: "2026-10-01", track: "京都", race_number: 1,
    race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600, going: "良",
    field_size: 3, race_lap_times: [12,11,11,12,12,12,13,13] };
  const incomplete = [1,2].map(number => ({...base, horse_number:number,
    horse_name:"馬"+number, horse_registration_number:"2020-1234"+number}));
  const obstacle = [1,2,3].map(number => ({...base, race_class:"障害1勝クラス",
    horse_number:number, horse_name:"馬"+number, horse_registration_number:"2020-1234"+number}));
  const conflicting = [1,2,3].map(number => ({...base, horse_number:number,
    horse_name:"馬"+number, horse_registration_number:"2020-1234"+number,
    race_lap_times:number===3?[12,11,11,12,12,12,13,12]:base.race_lap_times}));
  assert.deepEqual(summarizeClassPaceConditions(incomplete), []);
  assert.deepEqual(summarizeClassPaceConditions(obstacle), []);
  assert.deepEqual(summarizeClassPaceConditions(conflicting), []);
});



test("summarizes repeated horse position persistence within exact 1-win/2-win conditions", () => {
  const rows = [];
  const addRace = (date, raceNumber, horseOnePosition, horseOneThird) => {
    for (let horseNumber = 1; horseNumber <= 3; horseNumber += 1) {
      const isTarget = horseNumber === 1;
      const position = isTarget ? horseOnePosition : horseNumber;
      rows.push({
        date, track: "京都", race_number: raceNumber, race_class: "3歳以上1勝クラス",
        surface: "芝", distance: 1600, going: "良",
        horse_number: horseNumber, field_size: 3,
        horse_name: isTarget ? "対象馬" : "他馬" + horseNumber,
        horse_registration_number: isTarget ? "2020-98765" : "2020-1234" + horseNumber,
        race_lap_times: [12,11,11,12,12,12,13,13],
        corner_positions: [position,position,position,position].join("-"),
        corner_3: isTarget ? horseOneThird : horseNumber
      });
    }
  };
  addRace("2026-10-01", 1, 1, 1);
  addRace("2026-10-08", 2, 1, 2);
  const summaries = summarizeHorseConditionPersistence(rows);
  const target = summaries.find(item => item.horse_registration_number === "2020-98765");
  assert.ok(target);
  assert.equal(target.start_count, 2);
  assert.equal(target.retention_sample_count, 2);
  assert.equal(target.average_position_retention_score, 87.5);
  assert.equal(target.pace_pattern_counts["前半3F優勢"], 2);
});

test("requires repeated same condition and official horse identity for persistence summary", () => {
  const rows = [];
  for (let race = 1; race <= 2; race += 1) {
    for (let horse = 1; horse <= 3; horse += 1) {
      rows.push({
        date: "2026-10-0" + race, track: "京都", race_number: race,
        race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600, going: "良",
        horse_number: horse, field_size: 3, horse_name: "同名馬",
        race_lap_times: [12,11,11,12,12,12,13,13],
        corner_positions: horse+"-"+horse+"-"+horse+"-"+horse, corner_3: horse
      });
    }
  }
  assert.deepEqual(summarizeHorseConditionPersistence(rows), []);
});



test("audits distinct official horse profile IDs separately from runner records", () => {
  const rows = [
    { race_class: "3歳以上1勝クラス", horse_profile_id: "ABC/001", horse_name: "馬A" },
    { race_class: "3歳以上1勝クラス", horse_profile_id: "ABC/001", horse_name: "馬A" },
    { race_class: "3歳以上1勝クラス", horse_profile_id: "ABC/002", horse_name: "馬B" },
    { race_class: "3歳以上1勝クラス", horse_profile_id: "bad id", horse_name: "馬C" },
    { race_class: "3歳以上1勝クラス", horse_name: "馬D" },
    { race_class: "3歳以上2勝クラス", horse_profile_id: "XYZ/001", horse_name: "馬A" },
    { race_class: "障害1勝クラス", horse_profile_id: "OBS/001", horse_name: "障害馬" }
  ];
  const audit = summarizeHorseProfileIdentityAudit(rows);
  const oneWin = audit.find(item => item.race_class === "3歳以上1勝クラス");
  assert.equal(oneWin.runner_record_count, 5);
  assert.equal(oneWin.valid_profile_id_record_count, 3);
  assert.equal(oneWin.distinct_profile_id_count, 2);
  assert.equal(oneWin.repeated_profile_record_count, 1);
  assert.equal(oneWin.missing_or_invalid_profile_id_record_count, 2);
  assert.equal(oneWin.profile_id_name_conflict_count, 0);
  assert.equal(audit.some(item => item.race_class.includes("障害")), false);
});

test("flags one official profile ID associated with conflicting horse names", () => {
  const audit = summarizeHorseProfileIdentityAudit([
    { race_class: "3歳以上2勝クラス", horse_profile_id: "ABC/009", horse_name: "馬A" },
    { race_class: "3歳以上2勝クラス", horse_profile_id: "ABC/009", horse_name: "馬B" }
  ]);
  assert.equal(audit[0].distinct_profile_id_count, 1);
  assert.equal(audit[0].profile_id_name_conflict_count, 1);
  assert.deepEqual(audit[0].profile_id_name_conflicts[0].horse_names, ["馬A", "馬B"]);
});


test("relative last-3F summaries exclude obstacle races", () => {
  const rows = [];
  for (let horseNumber = 1; horseNumber <= 3; horseNumber += 1) {
    rows.push({
      date: "2026-11-01", track: "東京", race_number: 1,
      race_class: "障害未勝利", race_type: "障害", surface: "障害",
      horse_name: "障害馬" + horseNumber, horse_number: horseNumber,
      finish: horseNumber, field_size: 3, individual_last3f: 34 + horseNumber
    });
  }
  assert.deepEqual(summarizeRelativeLast3f(rows, { minConditionStarts: 1 }), []);
});

test("invalid JRA profile IDs are not treated as verified horse identity", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    const base = {
      date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
      race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600,
      going: "良", field_size: 3
    };
    rows.push(
      { ...base, horse_name: "仮識別馬", horse_profile_id: "invalid profile id",
        horse_number: 1, finish: 1, individual_last3f: 33 },
      { ...base, horse_name: "相手A", horse_profile_id: "pw-a/AA",
        horse_number: 2, finish: 2, individual_last3f: 34 },
      { ...base, horse_name: "相手B", horse_profile_id: "pw-b/BB",
        horse_number: 3, finish: 3, individual_last3f: 35 }
    );
  }
  const summaries = summarizeRelativeLast3f(rows);
  assert.equal(summaries.some(item => item.horse_name === "仮識別馬"), false);
  assert.equal(summaries.length, 2);
});


test("forward position summaries exclude obstacle races", () => {
  const rows = [];
  for (let horseNumber = 1; horseNumber <= 3; horseNumber += 1) {
    rows.push({
      date: "2026-11-01", track: "東京", race_number: 1,
      race_class: "障害未勝利", race_type: "障害", surface: "障害",
      horse_name: "障害馬" + horseNumber, horse_number: horseNumber,
      horse_profile_id: "pw-horse-" + horseNumber + "/AA",
      field_size: 3, corner_positions: "1-1-1-1"
    });
  }
  assert.deepEqual(summarizeForwardPosition(rows), []);
});


test("summarizes finish outcomes by exact class, race pace and recorded early position", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 3; raceNumber += 1) {
    const base = { date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
      race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600, going: "良",
      field_size: 3, race_lap_times: [11,11,12,12,12,12,13,13], };
    rows.push(
      { ...base, horse_number: 1, horse_name: "前方馬" + raceNumber, horse_profile_id: "front/" + raceNumber,
        finish: 1, corner_positions: "1-1-1-1", corner_3: 1 },
      { ...base, horse_number: 2, horse_name: "中団馬" + raceNumber, horse_profile_id: "mid/" + raceNumber,
        finish: 2, corner_positions: "2-2-2-2", corner_3: 2 },
      { ...base, horse_number: 3, horse_name: "後方馬" + raceNumber, horse_profile_id: "back/" + raceNumber,
        finish: 3, corner_positions: "3-3-3-3", corner_3: 3 }
    );
  }
  const summaries = summarizePacePositionOutcomes(rows);
  assert.ok(summaries.length > 0);
  const front = summaries.find(item => item.position_context === "序盤前方");
  assert.equal(front.race_class, "3歳以上1勝クラス");
  assert.equal(front.race_count, 3);
  assert.equal(front.runner_sample_count, 3);
  assert.equal(front.top3_rate, 1);
  assert.equal(summaries.some(item => item.race_class.includes("障害")), false);
});

test("pace-position outcome summary rejects incomplete or mismatched fields and enforces minimum races", () => {
  const rows = [];
  for (let raceNumber = 1; raceNumber <= 2; raceNumber += 1) {
    const base = { date: "2026-11-0" + raceNumber, track: "東京", race_number: raceNumber,
      race_class: "3歳以上2勝クラス", surface: "芝", distance: 1600, going: "良",
      field_size: 3, race_lap_times: [11,11,12,12,12,12] };
    rows.push(
      { ...base, horse_number: 1, horse_name: "A" + raceNumber, horse_profile_id: "a/" + raceNumber,
        finish: 1, corner_positions: "1-1-1-1" },
      { ...base, horse_number: 2, horse_name: "B" + raceNumber, horse_profile_id: "b/" + raceNumber,
        finish: 2, corner_positions: "2-2-2-2" },
      { ...base, horse_number: 3, horse_name: "C" + raceNumber, horse_profile_id: "c/" + raceNumber,
        finish: 3, corner_positions: "3-3-3-3" }
    );
  }
  assert.deepEqual(summarizePacePositionOutcomes(rows), []);
  assert.throws(() => summarizePacePositionOutcomes(rows, { minRaces: 0 }), /positive integer/);
});

test("integrated pace and last3F outcomes require complete consistent flat-race fields", () => {
  const rows = [];
  for (let race = 1; race <= 3; race += 1) {
    const base = { date:"2026-11-0"+race, track:"京都", race_number:race,
      race_class:"3歳以上1勝クラス", surface:"芝", distance:1600, going:"良",
      field_size:3, race_lap_times:[12,11,11,12,12,12,13,13] };
    rows.push(
      {...base,horse_number:1,horse_name:"A"+race,horse_profile_id:"a/"+race,
        finish:1,corner_positions:"1-1-1-1",individual_last3f:33},
      {...base,horse_number:2,horse_name:"B"+race,horse_profile_id:"b/"+race,
        finish:2,corner_positions:"2-2-2-2",individual_last3f:34},
      {...base,horse_number:3,horse_name:"C"+race,horse_profile_id:"c/"+race,
        finish:3,corner_positions:"3-3-3-3",individual_last3f:35}
    );
  }
  const result = summarizeIntegratedPaceLast3fOutcomes(rows);
  assert.ok(result.length > 0);
  assert.ok(result.every(item => item.race_count === 3));
  const missingPosition = rows.map(row => ({...row,corner_positions:null}));
  assert.deepEqual(summarizeIntegratedPaceLast3fOutcomes(missingPosition,{minRaces:1}),[]);
  const inconsistent = rows.map((row,index) => index===0 ? {...row,going:"重"} : row);
  assert.deepEqual(summarizeIntegratedPaceLast3fOutcomes(inconsistent,{minRaces:3}),[]);
  const obstacle = rows.map(row => ({...row,race_class:"障害未勝利"}));
  assert.deepEqual(summarizeIntegratedPaceLast3fOutcomes(obstacle,{minRaces:1}),[]);
});



test("horse pace-position history groups only verified 1-win and 2-win flat-race identities", () => {
  const rows = [];
  for (let race = 1; race <= 3; race += 1) {
    const common = {
      date: "2026-11-0" + race, track: "東京", race_number: race,
      race_class: "3歳以上1勝クラス", surface: "芝", distance: 1600, going: "良",
      field_size: 3, race_lap_times: [11, 11, 12, 12, 12, 12, 13, 13],
    };
    rows.push({ ...common, horse_name: "先行馬", horse_profile_id: "horse/1001",
      horse_number: 1, finish: 1, corner_positions: "1-1-1-1", corner_3: 1 });
    rows.push({ ...common, horse_name: "中団馬", horse_profile_id: "horse/1002",
      horse_number: 2, finish: 2, corner_positions: "2-2-2-2", corner_3: 2 });
    rows.push({ ...common, horse_name: "識別なし馬",
      horse_number: 3, finish: 3, corner_positions: "3-3-3-3", corner_3: 3 });
  }
  const result = require("../horse_scoring.js").summarizeHorsePacePositionHistory(rows);
  assert.equal(result.length, 2);
  const front = result.find(item => item.horse_profile_id === "horse/1001");
  assert.ok(front);
  assert.equal(front.race_class, "1勝クラス");
  assert.equal(front.race_count, 3);
  assert.equal(front.sample_count, 3);
  assert.equal(front.top3_rate, 1);
  assert.equal(front.identity_basis, "official_horse_profile_id");
  assert.equal(result.some(item => item.horse_name === "識別なし馬"), false);
});

test("horse pace-position history requires the configured minimum number of starts", () => {
  assert.throws(() => require("../horse_scoring.js")
    .summarizeHorsePacePositionHistory([], { minStarts: 0 }), RangeError);
});
