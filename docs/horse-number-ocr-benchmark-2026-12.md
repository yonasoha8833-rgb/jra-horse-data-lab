# Horse-number OCR benchmark (2026-12)

## Scope

This is a diagnostic benchmark of the horse-number crops in the official JRA individual-lap PDFs used by workflow run [48059728814](https://github.com/yonasoha8833-rgb/jra-horse-data-lab/actions/runs/48059728814).

- Tokyo: 2026 Japan Cup, 5th Tokyo meeting, day 8 (18 runners).
- Chukyo: 2026 Champions Cup, 4th Chukyo meeting, day 2 (16 runners).
- Ground-truth labels were read from the horse-number cells in the downloaded JRA PDF renders and cross-checked against the corresponding official JRA result pages.
- Row index means the row order in the individual-lap PDF table, not the horse number.
- A candidate counts as valid only when the OCR output is digits only and falls within the race's valid horse-number range.
- Exact means the valid candidate equals the manually checked JRA horse number.

## Ground-truth labels

| Venue | Horse numbers in PDF row order |
|---|---|
| Tokyo | 8, 9, 16, 6, 4, 17, 14, 1, 10, 12, 3, 7, 18, 11, 2, 5, 15, 13 |
| Chukyo | 11, 12, 4, 7, 10, 5, 2, 3, 8, 16, 6, 1, 13, 14, 9, 15 |

## Results

Valid candidates and exact matches (out of 34 runners):

| OCR method | Tokyo valid | Tokyo exact | Chukyo valid | Chukyo exact | Total valid | Total exact | Valid but wrong |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw OCR | 6/18 | 4/18 | 12/16 | 10/16 | 18/34 | 14/34 | 4 |
| Grayscale autocontrast 2x | 14/18 | 9/18 | 14/16 | 14/16 | 28/34 | 23/34 | 5 |
| Otsu black on white 2x | 15/18 | 12/18 | 14/16 | 14/16 | 29/34 | 26/34 | 3 |
| Otsu white on black 2x | 14/18 | 11/18 | 14/16 | 14/16 | 28/34 | 25/34 | 3 |
| Inner grayscale Otsu 4x PSM 10 | 16/18 | 14/18 | 12/16 | 12/16 | 28/34 | 26/34 | 2 |

## Interpretation

- Otsu black-on-white 2x and inner grayscale Otsu 4x PSM 10 tie for the most exact matches: 26/34 (76.5%).
- Otsu black-on-white 2x returns one more valid candidate overall (29 vs 28), but has three valid-but-wrong results.
- Inner grayscale Otsu 4x PSM 10 has two valid-but-wrong results, but misses more Chukyo rows.
- The inner 4x method also produced out-of-range strings `48` and `46` for Tokyo rows 13 and 17. They are excluded from valid-candidate counts, not corrected or guessed.
- No method is reliable enough for automatic selection or production import. Human review remains required.

## Safety policy

This benchmark does not change production behavior:

- diagnostic only;
- no production import;
- no horse-number auto-fill;
- no automatic selection among OCR alternatives;
- no validation relaxation.

## Sources

- [JRA Tokyo individual-lap PDF](https://www.jra.go.jp/datafile/seiseki/laptime/2026/lap_2026-05tokyo08_12.pdf)
- [JRA Chukyo individual-lap PDF](https://www.jra.go.jp/datafile/seiseki/laptime/2026/lap_2026-04chukyo02_11.pdf)
- [JRA 2026 individual-lap PDF index](https://www.jra.go.jp/datafile/seiseki/laptime/2026.html)
- [JRA 2026 Champions Cup official result](https://www.jra.go.jp/datafile/seiseki/g1/jcd/result/jcd2026.html)
