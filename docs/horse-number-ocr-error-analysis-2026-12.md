# Horse-number OCR error analysis (2026-12)

## Scope

This is a row-level review of the horse-number crops from workflow run [48059728814](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48059728814). The source reports were visually checked against the downloaded JRA PDF renders.

- Tokyo: 18 rows; expected horse numbers: 8, 9, 16, 6, 4, 17, 14, 1, 10, 12, 3, 7, 18, 11, 2, 5, 15, 13.
- Chukyo: 16 rows; expected horse numbers: 11, 12, 4, 7, 10, 5, 2, 3, 8, 16, 6, 1, 13, 14, 9, 15.
- Row numbers below refer to PDF table row order, not horse number.
- A valid candidate must be digits only and within the race's horse-number range. Punctuation such as `1.` is not normalized into a horse number.

## Strict row-level results

| Venue | Method | Valid | Exact | Remaining rows |
|---|---|---:|---:|---|
| Tokyo | Raw OCR | 6/18 | 4/18 | 1, 4, 7, 8, 11–18 missing; 6: 7 (expected 17); 10: 2 (expected 12) |
| Tokyo | Grayscale autocontrast 2x | 14/18 | 9/18 | 6: 4 (17); 8: 4 (1); 10: 2 (12); 13, 14, 16, 17 missing; 15: 7 (2); 18: 18 (13) |
| Tokyo | Otsu black on white 2x | 15/18 | 12/18 | 1, 6, 16 missing; 10: 2 (12); 14: 1 (11); 17: 1 (15) |
| Tokyo | Otsu white on black 2x | 14/18 | 11/18 | 1, 5, 6, 16 missing; 10: 2 (12); 14: 1 (11); 17: 16 (15) |
| Tokyo | Inner grayscale Otsu 4x PSM 10 | 16/18 | 14/18 | 10: 2 (12); 13, 17 missing; 14: 4 (11) |
| Chukyo | Raw OCR | 12/16 | 10/16 | 1: 1 (11); 6, 8, 9, 15 missing; 16: 12 (15) |
| Chukyo | Grayscale autocontrast 2x | 14/16 | 14/16 | 1, 7 missing |
| Chukyo | Otsu black on white 2x | 14/16 | 14/16 | 1, 15 missing |
| Chukyo | Otsu white on black 2x | 14/16 | 14/16 | 1, 15 missing |
| Chukyo | Inner grayscale Otsu 4x PSM 10 | 12/16 | 12/16 | 4, 6, 9, 15 missing |

## Tokyo failure patterns

- **Leading-digit loss:** row 6 is read as `7` by raw OCR instead of `17`; row 10 is read as `2` by every method instead of `12`. Row 10 is the clearest persistent failure across all four alternatives.
- **Single-digit shape confusion:** row 8 is read as `4` by grayscale autocontrast, while both Otsu polarity variants read `1`. The crop itself visibly contains `1`.
- **Two-digit confusion / extra strokes:** row 13 produces `48` in grayscale and inner 4x; Otsu variants return `18` but with very low confidence. Row 17 produces `1`, `16`, or `46` depending on method; none is accepted as `15`.
- **Background/polarity sensitivity:** row 14 is read as `1` by both Otsu polarities and `4` by inner 4x, instead of `11`. Row 18 is read as `18` by grayscale but `13` by both Otsu variants and inner 4x.

## Chukyo findings

- The two Otsu polarity variants each return 14 valid candidates and all 14 match the visible labels; two rows are missing rather than guessed.
- Grayscale autocontrast also has 14/14 exact among valid candidates, but misses rows 1 and 7.
- Inner 4x PSM 10 is less complete on this sample (12/16 exact), so its high confidence values must not be treated as evidence of correctness by themselves.

## Engineering conclusion

1. Do not select one global OCR method for both venues.
2. Keep missing, malformed, out-of-range, and conflicting outputs as unresolved; do not infer a missing leading digit.
3. For Tokyo, investigate crop geometry and digit separation specifically at rows 10, 13, 14, and 17. The row 10 failure across every method suggests that trying more threshold values alone is unlikely to solve it.
4. For Chukyo, retain the Otsu methods as diagnostic candidates only; their two missing rows still require review.
5. Confidence scores are not a correctness guarantee. This sample is only two calibrated PDFs and does not establish general venue-wide performance.

## Safety policy

This analysis is diagnostic-only. It does not change OCR production behavior, does not import race data, does not auto-fill horse numbers, does not auto-select OCR alternatives, and does not relax validation.

## Additional crop-geometry experiment

A local diagnostic-only experiment was run against the same 34 saved horse-number crops from the workflow artifact. It removed the outer frame and top/bottom color bands using a fixed interior crop (15%–96% of width, 20%–90% of height), converted to grayscale, enlarged 8x, and tested Tesseract PSM 7, 8, 10, and 13. No production code was changed.

| Venue | PSM | Valid | Exact |
|---|---:|---:|---:|
| Tokyo | 7 | 13/18 | 12/18 |
| Tokyo | 8 | 16/18 | 12/18 |
| Tokyo | 10 | 13/18 | 12/18 |
| Tokyo | 13 | 16/18 | 12/18 |
| Chukyo | 7 | 11/16 | 11/16 |
| Chukyo | 8 | 13/16 | 13/16 |
| Chukyo | 10 | 11/16 | 11/16 |
| Chukyo | 13 | 13/16 | 13/16 |

PSM 8 and 13 returned identical text for every row in this experiment. The crop geometry recovered several previously missed Tokyo values, including rows 10 and 13, but it did not improve overall exact matches: Tokyo reached 12/18, below the 14/18 best method in the existing benchmark. Chukyo reached 13/16, below the existing 14/16 alternatives.

Remaining Tokyo errors under PSM 8/13 included row 1 (38 instead of 8), row 5 (7 instead of 4), row 14 (1 instead of 11), row 16 (no output instead of 5), row 17 (2 instead of 15), and row 18 (7 instead of 13). Chukyo rows 8, 13, and 15 remained unread.

**Conclusion:** removing the frame and color bands helps particular crops but is not a reliable venue-wide improvement. Do not adopt this crop profile. Next, inspect connected components and foreground polarity per tile, especially the Tokyo row 14 double-stroke 11 and row 17 15; keep all outputs unresolved until visually verified.

## Per-channel threshold spot check

A further local diagnostic-only spot check tested the red, green, and blue channels separately on the interior crops for Tokyo rows 10, 13, 14, 17, and 18. Each channel was enlarged 8x, thresholded at 100/140/180/220, and read with PSM 8. It recovered row 10 as 12 and row 13 as 18 across multiple settings. For row 14, only the blue channel at threshold 220 returned 11. Row 17 remained malformed (45/46) or unread, and row 18 remained incorrect (7/42/49) or unread. This is not a validated general method and was not applied to the full sample.

**Conclusion:** channel selection can rescue an individual crop, but the useful channel/threshold differs by row. A fixed channel or threshold is not justified. The next diagnostic should record connected-component bounding boxes and compare bright-ink versus dark-ink masks per crop, without choosing a horse number automatically.

## Connected-component experiment on Tokyo problem rows

A targeted diagnostic was run on the saved Tokyo crops for rows 10, 13, 14, and 17. Instead of choosing a bright-ink or dark-ink mask globally, it estimated each tile's dominant background color from a quantized RGB sample, measured per-pixel color distance from that background, restricted the mask to the tile interior, and extracted connected components. Each component was enlarged 8x and OCRed separately with Tesseract PSM 10. Thresholds 50, 70, 90, 110, and 130 were compared. This experiment was local and did not change repository production code.

| Tokyo row | Visually checked number | Component OCR at thresholds 50–90 | Stability |
|---:|---:|---|---|
| 10 | 12 | 12 | 12 at all five thresholds |
| 13 | 18 | 18 at 50; 13 at 70–110 | threshold-sensitive; unresolved |
| 14 | 11 | 11 | 11 at all five thresholds |
| 17 | 15 | 15 | 15 at 50–90; second digit unread at 110–130 |

For rows 10, 14, and 17, the two digit components were separated into individual glyphs and PSM 10 returned the visually checked digits at the stated stable thresholds. This directly addresses the earlier failure where the whole-tile OCR lost the leading digit (row 10), collapsed the double `11` (row 14), or misread the `5` in `15` (row 17). Row 13 remains unstable and must not be accepted.

**Interpretation:** adaptive background-color distance plus per-component OCR is a promising targeted diagnostic for these three Tokyo crops. It is not yet a production candidate: it has not been validated across the remaining Tokyo rows, Chukyo, other meetings, or different PDF render conditions. No horse number is inferred from the race field or neighboring rows; only the visible crop is used. The next step is a full 34-crop benchmark using this exact method and strict digit-only/range validation, before considering any code integration.


## Full-sample connected-component benchmark

The adaptive background-distance approach was then tested across all 34 saved crops, not just the four Tokyo problem rows. For each crop, the dominant quantized RGB color was estimated from a tile sample, pixels were segmented by Euclidean RGB distance (threshold 70), edge bands were excluded, and connected foreground components were combined into a glyph region for one Tesseract PSM 8 read. The comparison used quantization step 16. The background sampling variants (border, center, and whole tile) produced the same aggregate score in this setup. All candidates were judged strictly: digits only and within the venue's horse-number range; no punctuation stripping or number correction.

| Venue | Valid candidates | Exact matches | Out-of-range candidates |
|---|---:|---:|---:|
| Tokyo | 16/18 | 11/18 | 2 |
| Chukyo | 13/16 | 11/16 | 0 |
| Total | 29/34 | 22/34 | 2 |

A small threshold check did not improve the result: with border sampling, threshold 40 produced 20/34 exact matches, and threshold 100 produced 21/34. The best result in this connected-component full-sample check (22/34) is below the existing benchmark's best combined result (26/34 exact: Tokyo inner grayscale Otsu 4x PSM 10 at 14/18, plus Chukyo Otsu/autocontrast at 14/16).

**Conclusion:** the method's success on Tokyo rows 10, 14, and 17 does not generalize across the full sample. Do not adopt this configuration, do not add it to the production importer, and do not use it to select or correct horse numbers. Keep the existing strict unresolved-row policy. Further work should focus on per-crop diagnostics and robust segmentation rather than promoting this global threshold/component configuration.


## Per-crop margin and segmentation follow-up

A follow-up diagnostic was run against all 34 archived horse-number crops from the same workflow artifact. It compared the original crop with a fixed 5% left/right and 8% top/bottom inset, grayscale autocontrast or Otsu thresholding, 4x enlargement, and Tesseract PSM 8/10. The crop inset was applied uniformly; no per-row expected number or neighboring-row information was used to tune an individual result.

| Method | Tokyo exact | Chukyo exact | Total exact |
|---|---:|---:|---:|
| Original crop, grayscale 4x, PSM 8 | 9/18 | 13/16 | 22/34 |
| Original crop, grayscale 4x, PSM 10 | 10/18 | 14/16 | 24/34 |
| 5%/8% inset, grayscale 4x, PSM 8 | 7/18 | 12/16 | 19/34 |
| 5%/8% inset, grayscale 4x, PSM 10 | 10/18 | 11/16 | 21/34 |
| 5%/8% inset, Otsu 4x, PSM 10 | 10/18 | 12/16 | 22/34 |

The inset rescued selected cases: Tokyo row 6 changed from 7 to 17, Tokyo row 10 from 2 to 12, and Chukyo row 1 from 1 to 11 under the grayscale PSM 10 test. However, it also caused multiple previously readable crops to become blank or incorrect. Its best combined score (21/34) remained below the established 26/34 benchmark. The original-crop grayscale PSM 10 spot benchmark reached 24/34, also below 26/34.

**Conclusion:** a fixed inset is not a safe general crop rule. It can recover leading digits where the glyph is close to the crop boundary, but it clips useful glyph pixels in other rows. Do not adopt it. The next investigation should use the already available source PDF render to measure the colored tile boundary and glyph bounding box separately, then test only geometry derived from visible pixel boundaries; any candidate still remains diagnostic-only until a held-out PDF sample validates it.


## Background-tile boundary crop experiment

The next diagnostic derived the crop from the visible tile background instead of using a fixed percentage inset. For each of the 34 archived horse-number crops, it estimated the dominant quantized RGB color (quantization step 16), formed a background mask using Euclidean RGB distance, selected the largest connected background component, and cropped inward by a 3-pixel margin from that component's bounding box. The resulting crop was converted to grayscale, autocontrasted, enlarged 4x, and read with Tesseract PSM 8. This is an image-only diagnostic: the benchmark labels and neighboring rows are not inputs to segmentation or OCR.

| RGB-distance threshold | Tokyo exact | Chukyo exact | Total exact | Notes |
|---:|---:|---:|---:|---|
| 15 | 16/18 | 14/16 | 30/34 | no out-of-range candidates |
| 20 | 16/18 | 14/16 | 30/34 | one Tokyo row returned no candidate |
| 25 | 15/18 | 14/16 | 29/34 | lower Tokyo accuracy |
| 30 | 15/18 | 12/16 | 27/34 | one malformed/out-of-range Chukyo candidate |

At thresholds 15 and 20, the same four rows were not exact: Tokyo row 6 (expected 17, read 7) and row 7 (expected 14, read 4); Chukyo row 1 (expected 11, no candidate) and row 12 (expected 1, read 4). All other 30 rows matched the visually checked PDF labels. Threshold 25 changed the Tokyo row 6 result to 4, while threshold 30 also degraded Chukyo and produced an out-of-range string.

The 30/34 result exceeds the previous benchmark best of 26/34 on these same two PDFs. However, this is still a small, two-PDF diagnostic sample. The segmentation threshold is sensitive, and the four unresolved rows remain unresolved; no number is corrected from context. Do not integrate this into the production importer yet. Next, reproduce the result on a separately rendered JRA PDF with independently checked horse-number labels and verify that tile-boundary detection behaves consistently across different row counts, tile colors, and render conditions.


### Tile-boundary parameter sensitivity

A further image-only sweep checked whether the 30/34 result depended on the RGB quantization and crop inset. With PSM 8, grayscale autocontrast, 4x enlargement, and RGB-distance threshold 15:

| RGB quantization step | Inset margin | Tokyo exact | Chukyo exact | Total exact |
|---:|---:|---:|---:|---:|
| 8 | 3 px | 16/18 | 14/16 | 30/34 |
| 16 | 3 px | 16/18 | 14/16 | 30/34 |
| 32 | 3 px | 10/18 | 13/16 | 23/34 |
| 16 | 2 px | 15/18 | 13/16 | 28/34 |
| 16 | 4 px | 17/18 | 11/16 | 28/34 |

The 8-step and 16-step quantization produced identical row outputs, so the best 30/34 result is not dependent on that particular quantization choice. A 2-pixel inset reduced accuracy to 28/34; a 4-pixel inset improved Tokyo but degraded Chukyo, also reaching only 28/34. A coarser 32-step quantization degraded the result to 23/34. The 3-pixel inset is therefore the best shared setting in this limited sample, but it is not yet proven to generalize.


## Targeted probe of the four remaining tile-boundary errors

Workflow run [48072459083](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48072459083) reproduced the shared tile-boundary result: Tokyo 16/18, Chukyo 14/16, total 30/34. The remaining rows were Tokyo 6 and 7, and Chukyo 1 and 12. Their saved crops were visually inspected directly; no neighboring horse numbers or race context were used to generate OCR candidates.

A diagnostic-only follow-up was added in `scripts/benchmark_jra_problem_row_glyphs.py`. It tests whole-tile grayscale/autocontrast at 8x with Tesseract PSM 10, and independently segments foreground glyph components using the dominant quantized background color and connected-component geometry. Component candidates are OCRed left-to-right; the script reports both methods separately and never chooses a winner or changes production data.

A local reproduction on the archived crops found:
- Tokyo row 7: whole-tile PSM 10 returned `14`, matching the visible tile.
- Chukyo row 1: whole-tile PSM 10 returned no candidate; the two isolated glyphs returned `1` and `1`, producing diagnostic candidate `11`.
- Chukyo row 12: whole-tile PSM 10 returned `1`, matching the visible tile.
- Tokyo row 6: remains unresolved. Whole-tile PSM 10 returned no candidate; the isolated right glyph returned `7`, but the isolated left glyph was not stable at the fixed 8-pixel padding, so no joined candidate is emitted.

Thus, three of the four problem rows have a successful alternative diagnostic candidate, while Tokyo row 6 remains unresolved. These results are not yet independently validated on another PDF and must not be treated as production OCR accuracy. The workflow now runs this targeted probe and stores `diagnostics/problem-row-glyph-probe.json` in the diagnostic artifact. Production OCR, race-data import, horse-number auto-fill, automatic candidate selection, and validation rules remain unchanged.


## Full 34-row fixed-geometry comparison (pending workflow execution)

A diagnostic benchmark has been added in `scripts/benchmark_horse_number_geometry_trim.py`. It evaluates the same 34 archived horse-number crops with two methods side by side:

- Existing tile-boundary baseline: quantization step 16, RGB-distance threshold 15, 3-pixel inset, grayscale autocontrast, 4x, PSM 8.
- Fixed geometry trim: left/right 6.5%, top 17.6%, bottom 12%, grayscale autocontrast, 8x, PSM 8.

Both methods are scored against the same visually checked labels after OCR. The report includes every row's raw candidate, strict digit-only/in-range validity, exact-match status, and malformed/out-of-range count. It does not choose a candidate or alter production behavior. The workflow stores the result as `diagnostics/geometry-trim-full-sample-comparison.json`.

**Verified result:** workflow run [48088303587](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48088303587) completed successfully and its artifact was inspected. The tile-boundary baseline reproduced 16/18 Tokyo and 14/16 Chukyo (30/34 total). Fixed geometry trim reached 11/18 Tokyo and 11/16 Chukyo (22/34 total), with one malformed/out-of-range Tokyo candidate. It rescued the four targeted rows (Tokyo 6 and 7; Chukyo 1 and 12) in the targeted probe, but degraded other rows, so it is not suitable as a global replacement.

**Next diagnostic:** a 27-profile geometry sweep has been added for only those four unresolved rows. It varies top, bottom, and left/right crop fractions and reports every raw candidate plus candidate frequencies; expected labels are used only after OCR for scoring. The sweep does not select or combine candidates. Its workflow result is pending. The experiment remains diagnostic-only; production OCR, race-data import, horse-number auto-fill, automatic candidate selection, and validation rules remain unchanged.


## Contour connectivity and foreground-polarity sweep

Workflow run [48097530375](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48097530375) completed successfully and uploaded \`diagnostics/contour-polarity-sweep.json\`. It tested 12 masks on each of the four remaining crops (48 masks total). Whole-mask exact matches were Tokyo row 6: 1/12, Tokyo row 7: 2/12, Chukyo row 1: 0/12, and Chukyo row 12: 4/12.

**Diagnostic implementation issue found during artifact review:** the first version included connected components touching the crop boundary. Those components represented tile-edge/background artifacts and prevented useful digit-level scoring. It also allowed a joined candidate only when exactly two components were present, making the one-digit Chukyo row 12 ineligible by construction. Therefore, the initial joined-component score of 0/12 per row is not a valid assessment of glyph OCR performance.

The script has now been corrected on this PR branch:
- Components touching any crop edge are excluded.
- Components must have a minimum height of 10 pixels.
- A diagnostic component string may contain one or two independently OCRed single digits, supporting both one- and two-digit horse numbers.
- Component order remains left-to-right; no missing digit is inferred, and expected labels are used only after OCR for scoring.

A local reproduction against the four archived crops confirmed that the corrected component filtering can isolate the visible digits in several threshold conditions, including \`11\` for Chukyo row 1 and \`1\` for Chukyo row 12. Tokyo row 6's leading \`1\` remains difficult to OCR in isolation. These local probes are exploratory only; the corrected workflow result is still pending.

Workflow run [48099327285](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48099327285) verified the corrected script across all 48 masks and completed successfully. The component-join exact-match counts were Tokyo row 6: 0/12, Tokyo row 7: 2/12, Chukyo row 1: 7/12, and Chukyo row 12: 8/12. Artifact inspection confirmed the Chukyo row 1 candidate `11` in seven masks and Chukyo row 12 candidate `1` in eight masks; Tokyo row 7 candidate `14` appeared in two masks. Tokyo row 6 still produced no exact joined candidate. The improvement is promising for the two Chukyo rows but is not enough to approve production adoption: these are repeated parameter variations on the same two source PDFs, not independent validation. The diagnostic remains separate from production: no OCR production change, race-data import, horse-number auto-fill, automatic candidate selection, or validation relaxation.


## Held-out JRA source availability check (2026-12-09)

The JRA official [individual horse lap-time PDF index](https://www.jra.go.jp/datafile/seiseki/laptime/2026.html) was checked again on 2026-12-09. It currently lists only two 2026 meeting PDFs:

- 2026-12-06, 4th Chukyo meeting, day 2.
- 2026-11-29, 5th Tokyo meeting, day 8.

Both are the same meeting sources used for the current 34-row benchmark, so neither qualifies as an independent held-out meeting. JRA's page states that these individual-lap PDFs are generally posted the day after the race and that the eligible races are G1 races excluding J-G1. The index does not currently expose a prior-year lap-time PDF link in its rendered listing. An attempted direct access to a guessed 2025 annual URL was inaccessible; this is not evidence that a 2025 file exists or does not exist.

JRA's separate annual race-results PDF index does expose historical official result sheets, but those are not the same individual-lap PDF layout and cannot validate the calibrated lap-cell crop profile without a separately calibrated profile. They must not be substituted and described as a held-out lap-PDF test.

**Decision:** no independent lap-PDF sample was available from the currently verified official index during this check. Do not claim held-out validation, do not reuse the Tokyo/Chukyo PDFs as independent evidence, and do not change production OCR. Continue looking for a newly posted G1 individual-lap PDF from a different meeting; once available, visually verify its horse-number labels independently and calibrate its page geometry before running the diagnostic-only OCR comparison.
