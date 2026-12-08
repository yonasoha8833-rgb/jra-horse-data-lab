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
