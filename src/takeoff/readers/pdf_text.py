"""Pull every piece of text out of a PDF, with its page and position."""
from dataclasses import dataclass

import pymupdf


@dataclass
class TextItem:
    text: str
    page: int      # 1-based
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


def extract_text_items(doc: pymupdf.Document) -> list[TextItem]:
    """Return one TextItem per line of text on every page."""
    items: list[TextItem] = []
    for page_index, page in enumerate(doc):
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span["text"] for span in line["spans"]).strip()
                if text:
                    x0, y0, x1, y1 = line["bbox"]
                    items.append(TextItem(text, page_index + 1, x0, y0, x1, y1))
    return items
