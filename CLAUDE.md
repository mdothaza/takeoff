# Takeoff: notes for Claude

Quantity takeoff software for civil contractors who build subdivisions.
Reads civil drawing PDFs and produces the structure and pipe schedules
sent to suppliers, with every row traceable to the drawing. Owner works
at a tier 2 subdivision contractor and does takeoffs in Bluebeam + Excel.

Read `README.md` for the folder map, `docs/RESULTS.md` for what works,
`docs/ROADMAP.md` for what's next.

## Glossary
- **Takeoff**: measuring quantities off drawings.
- **Aspro**: a fitting that connects to a manhole. Needed for a
  gully-to-manhole connection, or when the manhole is deep enough.
- **Long section**: sheet with row labels on the left and one column per
  structure (name, description, inverts, surface level, depth, coords).
- **Markup ID**: ID shared by an Excel row and its markup on the PDF
  (searchable in Bluebeam's Markups List).

## Rules
- Never guess a value. Anything missing or doubtful gets status CHECK.
- Takeoff length = printed length when given; measured-only is flagged.
- Stormwater and sewer reuse IDs like "4/1": key structures by
  (network, name).
- Red text on long sections is as-constructed markup: ignored, so the
  schedule reads the design. Text drawn greyed out is existing or not in
  this stage: flagged, kept off the new-manhole list and order totals.
- Real drawings live in `drawings/` and are never committed. Tests that
  need them skip when they are missing.
- Every fix found on a new drawing gets a test.
- New consultant wording goes in `ROW_FIELDS` (readers/long_sections.py)
  and `LEGEND_TEXT` (measuring/plan_lengths.py).
- Windows user: keep `run.bat` / `setup.bat` working; CRLF line endings.
