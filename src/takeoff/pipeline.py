"""Run the whole takeoff: PDF in, manholes + Excel + marked-up PDF out."""
from dataclasses import dataclass

import pymupdf

from .annotate import annotate_pdf
from .export import schedule_to_excel
from .extract import TextItem, extract_text_items
from .model import Manhole
from .parse import parse_manholes


@dataclass
class TakeoffResult:
    manholes: list[Manhole]
    text_items: list[TextItem]
    page_count: int
    excel: bytes
    marked_up_pdf: bytes


def run_takeoff(pdf_bytes: bytes, aspro_depth: float = 1.5) -> TakeoffResult:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    items = extract_text_items(doc)
    manholes = parse_manholes(items, aspro_depth=aspro_depth)
    result = TakeoffResult(
        manholes=manholes,
        text_items=items,
        page_count=doc.page_count,
        excel=schedule_to_excel(manholes),
        marked_up_pdf=annotate_pdf(doc, manholes),
    )
    doc.close()
    return result
