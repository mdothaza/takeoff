"""Draw a made-up sewer plan, for building and testing without real drawings."""
import pymupdf

# (id, x, y, surface level, invert level, offset). None = left off the drawing
# on purpose, to show how missing data gets flagged.
SAMPLE_MANHOLES = [
    ("S1/1", 110, 150, 24.310, 22.150, 1.50),
    ("S1/2", 290, 150, 23.870, 22.020, 1.50),
    ("S1/3", 470, 150, 23.450, 21.890, 1.50),
    ("S1/4", 650, 150, 22.980, 21.760, 2.00),
    ("S2/1", 290, 360, 24.100, 22.900, 1.50),
    ("S2/2", 470, 360, 23.600, None, 1.50),
]
SAMPLE_PIPES = [("S1/1", "S1/2"), ("S1/2", "S1/3"), ("S1/3", "S1/4"), ("S2/1", "S2/2"), ("S2/2", "S1/3")]


def make_sample_plan() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)  # A4 landscape
    page.insert_text((40, 50), "SAMPLE ESTATE STAGE 1 - SEWER RETICULATION PLAN", fontsize=16)
    page.insert_text((40, 70), "Made-up drawing for software testing. Not a real design.", fontsize=9)
    page.draw_rect(pymupdf.Rect(25, 25, 817, 570), color=(0, 0, 0), width=1)

    centres = {mh_id: (x, y) for mh_id, x, y, *_ in SAMPLE_MANHOLES}
    for start, end in SAMPLE_PIPES:
        page.draw_line(centres[start], centres[end], color=(0.1, 0.3, 0.7), width=1.5)

    for mh_id, x, y, surface, invert, offset in SAMPLE_MANHOLES:
        page.draw_circle((x, y), 7, color=(0, 0, 0), fill=(1, 1, 1), width=1.2)
        lines = [f"MH {mh_id}"]
        if surface is not None:
            lines.append(f"SL {surface:.3f}")
        if invert is not None:
            lines.append(f"IL {invert:.3f}")
        if offset is not None:
            lines.append(f"OFFSET {offset:.2f}")
        for row, text in enumerate(lines):
            page.insert_text((x + 14, y + 22 + row * 11), text, fontsize=8)

    data = doc.tobytes()
    doc.close()
    return data


# ---------------------------------------------------------------------------
# A made-up stormwater long section in the common consultant layout: row
# labels down the left, one rotated column of values per structure.
# ---------------------------------------------------------------------------
# (name, description lines, surface level, inverts, drawn depths, easting, northing, chainage)
SAMPLE_LONG_SECTION = [
    ("G1/1", ["GULLY PIT", "L.I.L; 2.4m Lintel"], 5.000, [3.800], [1.200], 1000.000, 2000.000, 0.000),
    ("1/1", ["MANHOLE", "1050mm DIA"], 4.800, [3.700, 3.600], [1.100, 1.200], 1010.000, 2000.000, 10.000),
    # drawn depth disagrees with surface minus invert on purpose -> CHECK
    ("2/1", ["MANHOLE", "1050mm DIA"], 4.500, [3.000, 2.900], [1.500, 1.700], 1028.000, 1976.000, 40.000),
    ("OUT/1", ["HEADWALL"], 3.000, [2.500], [0.500], 1048.000, 1976.000, 60.000),
]
SAMPLE_ROWS = [  # (label lines, y)
    (["STRUCTURE", "NAME"], 39), (["STRUCTURE", "DESCRIPTION"], 91),
    (["PIPE SIZE (mm)"], 424), (["DEPTH TO INVERT"], 592), (["INVERT LEVEL", "OF DRAIN"], 615),
    (["DESIGN SURFACE", "LEVEL"], 643), (["SETOUT", "COORDINATES"], 677), (["RUNNING", "CHAINAGE"], 713),
]


def _rotated(page, x: float, top: float, text: str, size: float) -> None:
    """Rotated (reads bottom to top) text whose top edge sits at `top`."""
    length = pymupdf.get_text_length(text, fontsize=size)
    page.insert_text((x, top + length), text, fontsize=size, rotate=90)


def _long_section_doc() -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page(width=1191, height=842)  # A3 landscape
    page.insert_text((300, 25), "SAMPLE STORMWATER DRAINAGE LONGITUDINAL SECTION (MADE UP)", fontsize=12)
    for lines, y in SAMPLE_ROWS:
        for i, text in enumerate(lines):
            page.insert_text((56, y + 9 + i * 11.5), text, fontsize=9.9)

    xs = [200, 260, 380, 460]
    for (name, desc, sl, inverts, depths, e, n, ch), x in zip(SAMPLE_LONG_SECTION, xs):
        _rotated(page, x + 4, 34, name, 9.9)
        for i, d in enumerate(desc):
            _rotated(page, x + i * 9, 70, d, 5.9)
        for i, v in enumerate(depths):
            _rotated(page, x + i * 8, 586, f"{v:.3f}", 5.9)
        for i, v in enumerate(inverts):
            _rotated(page, x + i * 8, 614, f"{v:.3f}", 5.9)
        _rotated(page, x, 643, f"{sl:.3f}", 5.9)
        _rotated(page, x, 671, f"E {e:.3f}", 5.9)
        _rotated(page, x + 9, 671, f"N {n:.3f}", 5.9)
        _rotated(page, x, 713, f"{ch:.3f}", 5.9)
    chain = [row[-1] for row in SAMPLE_LONG_SECTION]
    for (a, b), c0, c1 in zip(zip(xs, xs[1:]), chain, chain[1:]):
        mid = (a + b) / 2                 # pipe size and length between every pair
        page.insert_text((mid, 434), "375", fontsize=5.9)
        page.insert_text((mid, 728), f"{c1 - c0:.3f}", fontsize=5.9)
    return doc


def make_sample_long_section() -> bytes:
    doc = _long_section_doc()
    data = doc.tobytes()
    doc.close()
    return data


# Layout plan for the same made-up network, drawn at 1:500 on A3 so the
# tool can measure the pipes. Teal = proposed stormwater (from the legend).
SAMPLE_TEAL = (0.0, 0.44, 0.58)
PT_PER_M = 1000 / 500 * 72 / 25.4             # points of paper per metre at 1:500


def make_sample_drawing_set() -> bytes:
    """Long section (page 1) plus a layout plan (page 2) with known pipe lengths."""
    doc = _long_section_doc()
    page = doc.new_page(width=1191, height=842)
    page.insert_text((40, 40), "STORMWATER DRAINAGE", fontsize=12)
    page.insert_text((40, 56), "LAYOUT PLAN", fontsize=12)
    page.insert_text((40, 80), "A1", fontsize=6)
    page.insert_text((40, 88), "A3", fontsize=6)
    page.insert_text((60, 80), "1:250", fontsize=6)
    page.insert_text((60, 88), "1:500", fontsize=6)
    page.insert_text((1017, 55), "PROPOSED STORMWATER DRAINAGE", fontsize=7)
    page.draw_line((960, 52), (1010, 52), color=SAMPLE_TEAL, width=3)
    page.insert_text((1017, 75), "EXISTING WATER", fontsize=7)
    page.draw_line((960, 72), (1010, 72), color=(0.5, 0.5, 0.5), width=1)

    # Structure positions from the long-section chainages: G1/1 -> 1/1 east,
    # 1/1 -> 2/1 at a slant, 2/1 -> OUT/1 east.
    k = PT_PER_M
    pos = {"G1/1": (200.0, 400.0)}
    pos["1/1"] = (pos["G1/1"][0] + 10 * k, 400.0)
    pos["2/1"] = (pos["1/1"][0] + 30 * k * 0.6, 400.0 + 30 * k * 0.8)
    pos["OUT/1"] = (pos["2/1"][0] + 20 * k, pos["2/1"][1])
    names = list(pos)
    for a, b in zip(names, names[1:]):
        page.draw_line(pos[a], pos[b], color=SAMPLE_TEAL, width=3)
    for name in ("1/1", "2/1"):                      # manholes
        page.draw_circle(pos[name], 5, color=SAMPLE_TEAL, fill=SAMPLE_TEAL)
    x, y = pos["G1/1"]                               # gully pit
    page.draw_rect(pymupdf.Rect(x - 3, y - 3, x + 3, y + 3), color=SAMPLE_TEAL, width=1)
    for name, (x, y) in pos.items():
        page.draw_circle((x + 18, y - 22), 9, color=(0, 0, 0), width=0.7)
        page.insert_text((x + 18 - 3.2 * len(name), y - 20), name, fontsize=7)
    # something else in the same area that must not be measured
    page.draw_line((180, 470), (520, 470), color=(0.5, 0.5, 0.5), width=1)

    data = doc.tobytes()
    doc.close()
    return data
