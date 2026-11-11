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
- `src/takeoff/parse.py`: text into manholes. Label format currently matches
  the made-up sample plan only.
- `src/takeoff/export.py`: Excel schedule. `COLUMNS` defines the layout.
- `src/takeoff/annotate.py`: traceability markups on the PDF.
- `src/takeoff/sample.py`: made-up plan for development.
- `tests/`: run with `.venv\Scripts\python -m pytest`.

## Rules
- Never guess a value. Anything missing or doubtful gets status CHECK.
- Real drawings live in `samples/` and are never committed.
- The Aspro rule (depth over a threshold) is a placeholder; the real rules
  are not written yet.
- Every new feature gets a test.

## Build order
1. Read real plans (replace the sample label format in `parse.py`).
2. Match the Excel layout to the real supplier schedule.
3. Real Aspro rules, including gully-to-manhole connections.
4. Revision comparison (diff two drawing revisions).
5. Later: pipe lengths, other quantities, mining MTOs.
