"""Mark each manhole on the PDF so a schedule row can be traced to the drawing.

Each markup's Subject is "Takeoff" and its comment starts with the Markup ID
from the Excel schedule. In Bluebeam, open the Markups List and search for
the ID to jump to it.
"""
import pymupdf

from .model import Manhole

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
