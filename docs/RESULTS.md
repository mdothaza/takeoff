# Results on real drawings

Last updated 4 Dec 2026. Drawings are kept in `drawings/`, not on GitHub.
Tolerance for a measured length is 0.3 m or 2% of the printed length,
whichever is larger.

| Drawing set | Consultant | Structures | Pipes (all printed lengths read) | Measured within tolerance |
|---|---|---|---|---|
| Weinam Creek Stage 3A | Calibre | 37 SW + 18 sewer | 35 SW + 16 sewer | 19 of 21 SW |
| Lilywood Landings Stage 15 | Egis | 37 SW | 35 SW | 31 of 32 SW |
| Riverbank Stage 2B (as constructed) | Egis | 24 SW + 28 sewer | 23 SW + 27 sewer | 16 of 18 SW |

Sewer pipes are not measured yet (sewer plans have no setout coordinates
and the labels are numbers in circles).

## Weinam Creek Stage 3A (Calibre)

- All 55 structures pass the printed-depth cross-check.
- Worst measured pipe 0.78 m out, at a custom box-culvert structure.
- Existing (EX) pipes, 104 m, are listed but left out of the order totals.

## Lilywood Landings Stage 15 (Egis)

- Handled: two-line row labels spaced further apart, text drawn twice,
  an ID missing its slash (`F7Q07`, flagged and matched to `F7/Q07`),
  legend wording "STORMWATER DRAINAGE".
- F8/Q07 and 6/Q01 are drawn greyed out ("existing Stage 14"): now flagged
  as existing and left out of the new-manhole list and totals.

## Riverbank Stage 2B (Egis, as constructed), first unseen test

What broke and was fixed:
- Stormwater long sections were missed: "STRUCTURE NAME" is in a smaller
  font than the other row labels.
- As-constructed changes are drawn in red over the design values. Red is
  now ignored, so the schedule reads the design; the app says which pages
  had red markups.
- House-connection invert levels were read as manhole inverts.
- Pipe lengths split by bend tangent points or a no-manhole junction were
  cut short; pieces are now added up and checked against the chainages.
- A pipe size printed once per run, or over two lines, was missed.
- "1500 x 600 EXTENDED MANHOLE" was classed as an end ("END" in EXTENDED).
- Plan scale was taken from a 1:20 detail; the title block now comes
  first, and the setout coordinates confirm the scale.
- Plan labels drawn stacked (G4 over CD) are read as G4/CD.
- The traced pipe breaks at each manhole symbol; a pipe now connects to
  any trace ending within 4 pt of the structure.

Found in the drawings themselves (flagged CHECK):
- 8/C is 1500 mm DIA on sheet 420 but 1800 mm on sheet 421 (calc table: 1800).
- Sewer 5/2 is type XX (1500Ø cast in situ) on sheet 510 but G (900Ø) on 511.

Sewer structure-type codes (G, F, XX, MS) are expanded from the sheet
legend, e.g. "G (900Ø CONCRETE)".

## Measuring: with and without coordinates

All three Egis/Calibre sets print setout coordinates, so the plan is lined
up with them and structures are placed exactly. On the drawing alone
(labels only): Weinam 14/21 and Lilywood 9/30 within tolerance. Crowded
1:1000 sheets need coordinates or a person to check.
