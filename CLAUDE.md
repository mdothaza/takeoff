# Takeoff

Quantity takeoff software for civil contractors who build subdivisions.
First version: read sewer and stormwater plans (PDF) and produce the manhole
and Aspro schedule (Excel) that gets sent to suppliers, with every row
traceable back to its place on the drawing.

## Glossary
- **Takeoff**: measuring quantities off drawings.
- **Aspro**: a fitting that connects to a manhole. Needed for a
  gully-to-manhole connection, or when the manhole is deep enough.
- **Offset**: the manhole offset shown on the plans.
- **Markup ID**: ID shared by an Excel row and its box on the marked-up PDF
  (searchable in Bluebeam's Markups List).

## Layout
- `app.py`: Streamlit web app. Start with `run.bat`.
- `src/takeoff/extract.py`: text + positions out of the PDF (PyMuPDF).
- `src/takeoff/longsection.py`: MAIN READER. Reads structure schedules from
  long-section sheets (row labels down the left, one rotated column per
  structure). Label wording lives in `ROW_FIELDS`. Proven on a real Calibre
  set (Weinam Creek Stage 3A): 55 stormwater + sewer structures, all values
  checked against the drawing.
- `src/takeoff/measure.py`: measures pipe runs off layout plans from vector
  geometry. Pipe colour from the legend, scale from the title block (A1/A3
  pair chosen by sheet size), labels matched to manhole dots / pit
  junctions, length followed along the drawn centre line. On Weinam Creek
  sheet 1 all 14 measured runs are within 0.5 m of the printed lengths.
  When the long sections give setout coordinates, the plan is lined up with
  them and structures are placed exactly; straight runs are then measured
  centre to centre. Results: Weinam 19/21 and Lilywood 28/29 within
  max(0.3 m, 2%). Labels only (no coordinates): Weinam 14/21, Lilywood 9/30,
  so crowded 1:1000 sheets need coordinates or a human check.
- `src/takeoff/parse.py`: older reader for manhole labels on plan views.
  Only matches the made-up sample plan format.
- `src/takeoff/export.py`: Excel schedule. `COLUMNS` defines the layout.
- `src/takeoff/annotate.py`: traceability markups on the PDF.
- `src/takeoff/sample.py`: made-up plan and made-up long section for tests.
- `tests/`: run with `.venv\Scripts\python -m pytest`.

## Test drawings (in samples/, never committed)
- `weinam.pdf`: Calibre, Weinam Creek Stage 3A (stormwater + sewer).
- `lilywood.pdf`: Egis, Lilywood Landings Stage 15 (stormwater only).
  Taught us: two-line labels with wider gaps, text drawn twice, an ID
  missing its slash (F7Q07), legend wording "STORMWATER DRAINAGE".

## Rules
- Never guess a value. Anything missing or doubtful gets status CHECK.
- Takeoff length = printed length when the designer gives one; a measured
  length is only used when nothing is printed, and is flagged.
- Real drawings live in `samples/` and are never committed.
- Aspro rules (placeholder, from the user's description): a manhole needs one
  when a gully pit connects to it (pipe drawn between them on a long
  section), or when it is deeper than the threshold set in the app.
- Stormwater and sewer reuse IDs like "4/1": always key structures by
  (network, name).
- Real drawings go in `samples/` (git-ignored). `tests/test_longsection.py`
  checks known Weinam Creek values when `samples/weinam.pdf` is present.
- Every new feature gets a test.

## Build order
1. Read real plans. Long sections: done for the Calibre format. Next:
   more consultants' formats, and the sewer plan-view labels (drawn as
   stacked numbers in circles, so they need pairing).
2. Match the Excel layout to the real supplier schedule.
3. Real Aspro rules, including gully-to-manhole connections.
4. Measuring: sewer plans (labels drawn as stacked numbers), box culverts,
   and pipes that continue onto another sheet.
5. Revision comparison (diff two drawing revisions).
6. Later: other quantities, mining MTOs.
