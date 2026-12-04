import json
from pathlib import Path

import pymupdf
import pytest

from takeoff.demo_drawings import make_sample_drawing_set
from takeoff.pipeline import run_takeoff
from takeoff.readers.title_block import project_info
from takeoff.ui import workbench


@pytest.fixture(scope="module")
def sample():
    data = make_sample_drawing_set()
    return data, run_takeoff(data)


def test_items_cover_every_structure_and_pipe(sample):
    _, r = sample
    items = workbench.items(r)
    assert len(items) == len(r.structures) + len(r.pipe_rows)
    assert len({i["id"] for i in items}) == len(items)
    pipe = next(i for i in items if i["type"] == "pipe" and i["title"] == "1/1 → 2/1")
    assert pipe["qty"] == "30.00" and pipe["unit"] == "m"
    assert any("path" in l for l in pipe["locs"])                  # drawn on the plan
    mh = next(i for i in items if i["title"] == "2/1")
    assert {l["page"] for l in mh["locs"]} == {1, 2}               # long section and plan


def test_panel_html_carries_the_data(sample):
    data, r = sample
    sheets = workbench.render_sheets(data, workbench.sheets_to_show(r))
    assert [s["label"] for s in sheets] == ["Sheet 2 · Stormwater layout plan", "Sheet 1 · Stormwater long section"]
    html = workbench.render(r, sheets, "sample.pdf")
    assert "/*__PAYLOAD__*/null" not in html
    payload = json.loads(html.split("const DATA = ", 1)[1].split(";\nconst COLOURS", 1)[0])
    assert payload["file"] == "sample.pdf" and len(payload["items"]) == 7


RIVERBANK = Path(__file__).parent.parent / "drawings" / "riverbank.pdf"


@pytest.mark.skipif(not RIVERBANK.exists(), reason="real drawing not in drawings/ (never committed)")
def test_project_name_from_title_block():
    assert project_info(pymupdf.open(RIVERBANK)) == {
        "name": "Riverbank Estate", "stage": "Stage 2B", "status": "As constructed"}
