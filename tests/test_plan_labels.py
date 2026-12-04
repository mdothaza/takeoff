from io import BytesIO

import pymupdf
from openpyxl import load_workbook

from takeoff.outputs.excel import COLUMNS
from takeoff.pipeline import run_takeoff
from takeoff.demo_drawings import SAMPLE_MANHOLES, make_sample_plan


def test_sample_plan_is_read_correctly():
    result = run_takeoff(make_sample_plan())
    found = {mh.mh_id: mh for mh in result.manholes}
    assert set(found) == {row[0] for row in SAMPLE_MANHOLES}
    for mh_id, _x, _y, surface, invert, offset in SAMPLE_MANHOLES:
        assert found[mh_id].surface_level == surface
        assert found[mh_id].invert_level == invert
        assert found[mh_id].offset == offset


def test_depth_and_aspro_rule():
    found = {mh.mh_id: mh for mh in run_takeoff(make_sample_plan(), aspro_depth=1.5).manholes}
    assert found["S1/1"].depth == 2.16
    assert found["S1/1"].aspro_required is True
    assert found["S1/4"].depth == 1.22
    assert found["S1/4"].aspro_required is False


def test_missing_value_is_flagged_not_guessed():
    found = {mh.mh_id: mh for mh in run_takeoff(make_sample_plan()).manholes}
    assert found["S2/2"].status == "CHECK"
    assert found["S2/2"].depth is None
    assert found["S2/2"].aspro_required is None
    assert found["S1/1"].status == "OK"


def test_excel_and_marked_up_pdf():
    result = run_takeoff(make_sample_plan())
    ws = load_workbook(BytesIO(result.excel)).active
    assert [cell.value for cell in ws[1]] == COLUMNS
    assert ws.max_row == len(SAMPLE_MANHOLES) + 1

    doc = pymupdf.open(stream=result.marked_up_pdf, filetype="pdf")
    comments = [annot.info["content"] for annot in doc[0].annots()]
    excel_ids = [row[-1] for row in ws.iter_rows(min_row=2, values_only=True)]
    assert sorted(c.split(" | ")[0] for c in comments) == sorted(excel_ids)
