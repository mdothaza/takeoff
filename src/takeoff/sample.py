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
