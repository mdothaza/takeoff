"""Mark each manhole on the PDF so a schedule row can be traced to the drawing.

Each markup's Subject is "Takeoff" and its comment starts with the Markup ID
from the Excel schedule. In Bluebeam, open the Markups List and search for
the ID to jump to it.
"""
import pymupdf

from ..readers.plan_labels import Manhole

OK_COLOUR = (0.0, 0.55, 0.25)
CHECK_COLOUR = (0.9, 0.45, 0.0)


def annotate_pdf(doc: pymupdf.Document, manholes: list[Manhole]) -> bytes:
    """Add a box around each manhole label and return the marked-up PDF."""
    for mh in manholes:
        page = doc[mh.page - 1]
        rect = pymupdf.Rect(mh.x - 4, mh.y - 3, mh.x + 62, mh.y + 50)
        annot = page.add_rect_annot(rect)
        annot.set_colors(stroke=CHECK_COLOUR if mh.status == "CHECK" else OK_COLOUR)
        annot.set_border(width=1.2)
        comment = mh.markup_id
        if mh.notes:
            comment += " | CHECK: " + "; ".join(mh.notes)
        annot.set_info(title="Takeoff", subject="Takeoff", content=comment)
        annot.update()
    return doc.tobytes()


def _layout_plan_networks(page: pymupdf.Page) -> set[str]:
    lines = {l.strip() for l in page.get_text().splitlines()}
    if "LAYOUT PLAN" not in lines:
        return set()
    found = set()
    if "STORMWATER DRAINAGE" in lines:
        found.add("Stormwater")
    if "SEWER RETICULATION" in lines:
        found.add("Sewer")
    return found


def _line_rects(page: pymupdf.Page) -> dict[str, list[pymupdf.Rect]]:
    """Every whole line of text on the page, with where it sits."""
    rects: dict[str, list[pymupdf.Rect]] = {}
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            rects.setdefault(text, []).append(pymupdf.Rect(line["bbox"]))
    return rects


def annotate_structures(doc: pymupdf.Document, structures: list, aspro: dict) -> int:
    """Box each structure on its long sections and, where its label can be
    matched, on the layout plan. Returns the number of markups added."""
    added = 0
    plan_pages = {p.number: _layout_plan_networks(p) for p in doc}
    plan_text = {n: _line_rects(doc[n]) for n, nets in plan_pages.items() if nets}
    for s in structures:
        colour = CHECK_COLOUR if s.status == "CHECK" else OK_COLOUR
        summary = f"{s.markup_id} | {s.kind}"
        if s.surface_level is not None:
            summary += f" | SL {s.surface_level:.3f}"
        if s.lowest_invert is not None:
            summary += f" | lowest IL {s.lowest_invert:.3f} | depth {s.depth:.3f}"
        if aspro.get(s.key):
            summary += " | ASPRO: " + "; ".join(aspro[s.key])
        if s.notes:
            summary += " | CHECK: " + "; ".join(s.notes)

        targets = [(doc[o.page - 1], pymupdf.Rect(o.rect)) for o in s.occurrences]
        for number, networks in plan_pages.items():
            if s.network in networks:
                targets += [(doc[number], r) for r in plan_text[number].get(s.name, [])]
        for page, rect in targets:
            annot = page.add_rect_annot(rect + (-3, -3, 3, 3))
            annot.set_colors(stroke=colour)
            annot.set_border(width=1.2)
            annot.set_info(title="Takeoff", subject="Takeoff", content=summary)
            annot.update()
            added += 1
    return added


def annotate_pipes(doc: pymupdf.Document, pipe_rows: list) -> int:
    """Draw each measured pipe run on the plan as a polyline markup."""
    added = 0
    for r in pipe_rows:
        if r.measured_m is None or len(r.path) < 2:
            continue
        page = doc[r.measured_page - 1]
        annot = page.add_polyline_annot([pymupdf.Point(x, y) for x, y in r.path])
        annot.set_colors(stroke=CHECK_COLOUR if r.status == "CHECK" else (0.85, 0.1, 0.55))
        annot.set_border(width=1.0)
        text = f"{r.markup_id} | {r.size} | measured {r.measured_m:.3f} m"
        if r.printed_m is not None:
            text += f" | printed {r.printed_m:.3f} m"
        if r.notes:
            text += " | CHECK: " + "; ".join(r.notes)
        annot.set_info(title="Takeoff", subject="Takeoff length", content=text)
        annot.update()
        added += 1
    return added
