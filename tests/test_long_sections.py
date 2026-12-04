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


def test_markup_and_grey_colours():
    from takeoff.readers.long_sections import is_markup_colour, lightness
    assert is_markup_colour(0xFF003F) and is_markup_colour(0xFF0000)
    assert not is_markup_colour(0x000000) and not is_markup_colour(0x666666)
    assert lightness(0xBABABA) - lightness(0x000000) > 0.25


RIVERBANK = Path(__file__).parent.parent / "drawings" / "riverbank.pdf"


@pytest.mark.skipif(not RIVERBANK.exists(), reason="real drawing not in drawings/ (never committed)")
def test_riverbank_as_constructed_set():
    """Egis as-constructed set: red as-con values over the design, greyed
    existing works, small 'STRUCTURE NAME' label, sewer with bends and
    house-connection rows."""
    from takeoff.readers.long_sections import read_network
    structures, pipes = read_network(pymupdf.open(RIVERBANK))
    found = {s.key: s for s in structures}
    by_net = lambda items, net: [i for i in items if i.network == net]
    assert (len(by_net(structures, "Stormwater")), len(by_net(structures, "Sewer"))) == (24, 28)
    assert (len(by_net(pipes, "Stormwater")), len(by_net(pipes, "Sewer"))) == (23, 27)

    s = found[("Sewer", "3/2")]                       # design, not the red as-con 8.530 / 4.120
    assert (s.surface_level, s.lowest_invert, s.depth) == (8.508, 4.118, 4.39)
    assert "1500Ø CAST IN SITU" in s.description
    assert found[("Sewer", "2A/4")].inverts == [5.672, 5.692]   # no house-connection inverts
    assert found[("Sewer", "HB1/4")].kind == "Bend"
    assert found[("Sewer", "1/4")].existing                    # drawn greyed out
    assert any("type differs" in n for n in found[("Sewer", "5/2")].notes)

    assert found[("Stormwater", "6/C")].kind == "Manhole"      # "EXTENDED" is not an end
    assert found[("Stormwater", "G3/DC")].kind == "Gully pit"
    assert found[("Stormwater", "4/A")].existing
    assert any("1800MM" in n for n in found[("Stormwater", "8/C")].notes)

    length = {(p.network, p.upstream_col, p.downstream_col): p for p in pipes}
    assert length[("Stormwater", "7/C", "8/C")].printed_length == 43.712   # through the no-manhole JOIN
    assert length[("Sewer", "2/4", "HB1/4")].printed_length == 4.317       # through the bend tangent point
    assert length[("Sewer", "9/4", "10/4")].size == "DN160 PE100 CLASS PN8 SDR21"
    assert not length[("Sewer", "2/4", "HB1/4")].notes                     # pieces agree with chainages
    assert length[("Sewer", "9/4", "E/4A")].size == "DN160 PE100 CLASS SDR21"   # size on two lines


@pytest.mark.skipif(not RIVERBANK.exists(), reason="real drawing not in drawings/ (never committed)")
def test_riverbank_measured_and_markups_reported():
    from takeoff.measuring.plan_lengths import tolerance_m
    r = run_takeoff(RIVERBANK.read_bytes())
    assert r.markup_pages == [16, 17, 24, 25]
    assert "1:1000" in r.plan_scales[14]                     # not the 1:40 of a detail on the sheet
    measured = [p for p in r.pipe_rows if p.measured_m is not None and p.printed_m is not None]
    ok = [p for p in measured if abs(p.difference_m) <= tolerance_m(p.printed_m)]
    assert len(measured) >= 18 and len(ok) >= 16
