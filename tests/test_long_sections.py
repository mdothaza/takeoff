from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from openpyxl import load_workbook

from takeoff.readers.long_sections import apply_aspro_rules, read_long_sections
from takeoff.pipeline import run_takeoff
from takeoff.demo_drawings import SAMPLE_LONG_SECTION, make_sample_long_section


def structures():
    doc = pymupdf.open(stream=make_sample_long_section(), filetype="pdf")
    return {s.name: s for s in read_long_sections(doc)}


def test_reads_every_column():
    found = structures()
    assert list(found) == [row[0] for row in SAMPLE_LONG_SECTION]
    for name, _desc, sl, inverts, _d, e, n, _ch in SAMPLE_LONG_SECTION:
        assert found[name].surface_level == sl
        assert found[name].inverts == inverts
        assert (found[name].easting, found[name].northing) == (e, n)
        assert found[name].network == "Stormwater"


def test_kinds_depths_and_connections():
    found = structures()
    assert found["G1/1"].kind == "Gully pit"
    assert found["1/1"].kind == "Manhole"
    assert found["OUT/1"].kind == "Headwall"
    assert found["1/1"].depth == 1.2           # surface minus lowest invert
    assert found["1/1"].connected_to == {"G1/1", "2/1"}


def test_drawn_depth_mismatch_is_flagged():
    found = structures()
    assert found["1/1"].status == "OK"
    assert found["2/1"].status == "CHECK"
    assert "does not match drawn depth" in found["2/1"].notes[0]


def test_aspro_rules():
    found = structures()
    aspro = apply_aspro_rules(list(found.values()), depth_threshold=1.5)
    assert aspro[("Stormwater", "1/1")] == ["gully connection (G1/1)"]
    assert aspro[("Stormwater", "2/1")] == ["depth 1.600 m > 1.50 m"]
    assert ("Stormwater", "G1/1") not in aspro   # only manholes get an answer


def test_pipeline_outputs():
    result = run_takeoff(make_sample_long_section())
    wb = load_workbook(BytesIO(result.structure_excel))
    assert wb.sheetnames == ["All structures", "New manholes", "Pipes", "Pipe totals"]
    assert wb["All structures"].max_row == len(SAMPLE_LONG_SECTION) + 1
    assert wb["New manholes"].max_row == 3       # header + 1/1 + 2/1
    doc = pymupdf.open(stream=result.marked_up_pdf, filetype="pdf")
    ids = {a.info["content"].split(" | ")[0] for a in doc[0].annots()}
    assert ids == {s.markup_id for s in result.structures}


REAL = Path(__file__).parent.parent / "drawings" / "weinam.pdf"


@pytest.mark.skipif(not REAL.exists(), reason="real drawing not in drawings/ (never committed)")
def test_weinam_creek_known_values():
    found = {s.key: s for s in read_long_sections(pymupdf.open(REAL))}
    assert len(found) == 55
    s = found[("Stormwater", "3/5")]
    assert (s.surface_level, s.lowest_invert, s.depth) == (4.207, 2.5, 1.707)
    s = found[("Sewer", "1/4")]
    assert (s.surface_level, s.lowest_invert) == (3.813, 1.711)
    assert found[("Sewer", "H2/4")].kind == "Bend"
    assert all(s.status == "OK" for s in found.values())


def test_id_rules():
    from takeoff.readers.long_sections import NAME_RE, slash_variants
    for good in ("G1/Q07", "EXG1/10", "OUT/S01", "FUT 9/1", "F7Q07", "MH12", "H2/4"):
        assert NAME_RE.match(good), good
    for bad in ("21.925", "0.000", "MANHOLE", "*"):
        assert not NAME_RE.match(bad), bad
    assert "F7/Q07" in slash_variants("F7Q07")
    assert slash_variants("F7/Q07") == []


LILYWOOD = Path(__file__).parent.parent / "drawings" / "lilywood.pdf"


@pytest.mark.skipif(not LILYWOOD.exists(), reason="real drawing not in drawings/ (never committed)")
def test_lilywood_landings_egis_format():
    from takeoff.readers.long_sections import read_network
    structures, pipes = read_network(pymupdf.open(LILYWOOD))
    found = {s.name: s for s in structures}
    assert len(found) == 37
    # drafting typo on the long section: read, joined into the network, flagged
    assert found["F7Q07"].connected_to == {"F6/Q07", "F8/Q07"}
    assert "possible drafting typo" in found["F7Q07"].notes[0]
    # labels drawn twice on top of each other are read once
    assert found["2/S07"].description == "MANHOLE 1050mm DIA"
    # pipe lengths sit in the RUNNING / CHAINAGE row, labelled on two lines
    assert sum(p.printed_length is not None for p in pipes) == len(pipes) == 35
    s = found["3/S01"]
    assert (s.surface_level, s.lowest_invert) == (21.097, 19.483)
