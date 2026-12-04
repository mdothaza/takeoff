from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from openpyxl import load_workbook

from takeoff.measuring.plan_lengths import detect_scale, legend_colour
from takeoff.pipeline import run_takeoff
from takeoff.demo_drawings import SAMPLE_TEAL, make_sample_drawing_set


@pytest.fixture(scope="module")
def result():
    return run_takeoff(make_sample_drawing_set())


def test_scale_and_colour_read_from_sheet():
    page = pymupdf.open(stream=make_sample_drawing_set(), filetype="pdf")[1]
    assert detect_scale(page)[0] == 500          # A3 sheet -> the A3 scale
    assert legend_colour(page, "Stormwater") == tuple(round(c, 2) for c in SAMPLE_TEAL)


def test_pipes_measured_close_to_true_length(result):
    assert result.plan_pages == [2]
    rows = {(r.a, r.b): r for r in result.pipe_rows}
    for (a, b), true_m in {("G1/1", "1/1"): 10, ("1/1", "2/1"): 30, ("2/1", "OUT/1"): 20}.items():
        r = rows[(a, b)]
        assert r.measured_m == pytest.approx(true_m, abs=0.25)
        assert r.status == "OK"


def test_grey_line_crossing_the_network_is_ignored(result):
    # A grey line crosses the 1/1 -> 2/1 pipe; it must not change the length.
    r = next(r for r in result.pipe_rows if (r.a, r.b) == ("1/1", "2/1"))
    assert r.measured_m == pytest.approx(30, abs=0.25)


def test_pipe_sheets_and_markups(result):
    wb = load_workbook(BytesIO(result.structure_excel))
    assert "Pipes" in wb.sheetnames and "Pipe totals" in wb.sheetnames
    totals = list(wb["Pipe totals"].iter_rows(min_row=2, values_only=True))
    assert totals == [("Stormwater", "375", 60.0, 3)]
    doc = pymupdf.open(stream=result.marked_up_pdf, filetype="pdf")
    lengths = [a for a in doc[1].annots() if a.info["subject"] == "Takeoff length"]
    assert len(lengths) == 3


REAL = Path(__file__).parent.parent / "drawings" / "weinam.pdf"


@pytest.mark.skipif(not REAL.exists(), reason="real drawing not in drawings/ (never committed)")
def test_weinam_creek_measurements():
    r = run_takeoff(REAL.read_bytes())
    rows = {(p.a, p.b): p for p in r.pipe_rows if p.network == "Stormwater"}
    # Plain manhole-to-manhole runs on sheet 1 agree with the printed lengths.
    for pair in (("4/1", "5/1"), ("3/5", "4/5"), ("4/5", "5/5"), ("5/5", "EX6/5")):
        assert abs(rows[pair].difference_m) < 0.15
    # Runs at the custom box-culvert structures are flagged, not trusted.
    assert rows[("6/1", "7/1")].status == "CHECK"
