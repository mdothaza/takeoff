# Takeoff

Quantity takeoffs from civil drawing PDFs. Upload a drawing set and get the
structure schedule (manholes, pits, levels, depths, Aspros) and pipe
schedule (sizes, grades, lengths) as Excel, plus a marked-up PDF that shows
where every number came from.

Prototype. Tested on three real drawing sets from two consultants (Calibre, Egis), including an as-constructed set. Every row
marked **CHECK** needs a person to look at the drawing before it goes to a
supplier.

## Run it

1. First time only: double-click **`setup.bat`** (makes the Python
   environment and installs packages).
2. Double-click **`run.bat`**. The app opens in Chrome at
   http://localhost:8501. Close the black window to stop it.
3. Click **Upload PDF** (top right) and choose a drawing set, or use the
   made-up sample that loads first.
4. **Drawing** shows the sheets, **Takeoff** puts each structure and pipe
   beside the drawing (click one to find it), **Schedule** has the tables
   and the Excel / marked-up PDF downloads.

Run the tests: `.venv\Scripts\python -m pytest`

## Where things are

```
takeoff/
├── README.md            you are here
├── CLAUDE.md            notes for Claude in VS Code
├── setup.bat, run.bat   double-click to install / start
├── app.py               the website (Streamlit)
├── requirements.txt     Python packages
│
├── src/takeoff/
│   ├── pipeline.py      runs everything: read -> measure -> output
│   ├── readers/         1. read the drawing
│   │   ├── long_sections.py   structures + pipes from long-section sheets
│   │   ├── plan_labels.py     manhole labels written on plans (older reader)
│   │   ├── title_block.py     project name, stage and status
│   │   └── pdf_text.py        every line of text with its position
│   ├── measuring/       2. measure the plan
│   │   └── plan_lengths.py    pipe lengths from the drawn lines
│   ├── outputs/         3. write the results
│   │   ├── excel.py           schedules and totals
│   │   └── pdf_markups.py     boxes and lines drawn on the PDF
│   ├── ui/              the screen
│   │   ├── app.css            colours and layout of the page
│   │   ├── workbench.py       drawing + takeoff items panel (data)
│   │   └── workbench.html     drawing + takeoff items panel (look, clicks, zoom)
│   └── demo_drawings.py made-up drawings for testing and the demo
│
├── tests/               automated checks (pytest)
├── drawings/            your real PDFs (never uploaded)
└── docs/
    ├── RESULTS.md       what it reads and how accurate it is
    └── ROADMAP.md       what's next, drawing sets to try
```

## How it works, briefly

- **Long sections** have row labels down the left ("STRUCTURE NAME",
  "INVERT LEVEL OF DRAIN"...) and one column per structure. The reader
  finds that label column, then reads each structure's column.
- **Measuring** draws only the pipe colour (from the legend) into an image,
  traces the centre lines, places each structure (by setout coordinates
  when given, otherwise by its label) and measures between them at the
  title-block scale.
- **Takeoff lengths** use the designer's printed length when there is one.
  A length that was only measured is flagged.
