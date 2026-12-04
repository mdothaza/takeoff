"""Project name, stage and status from the title blocks.

Title blocks repeat the same few lines on every sheet ("RIVERBANK ESTATE",
"STAGE 2B", "AS CONSTRUCTED"). Lines that repeat across sheets and look like
a place name, a stage or an issue status are picked out; anything not found
is left blank and the app falls back to the file name.
"""
from __future__ import annotations

import re
from collections import Counter

import pymupdf

PLACE_WORDS = re.compile(r"\b(ESTATE|CREEK|PARK|LANDINGS?|RISE|GROVE|HILLS?|VIEWS?|PDA|RIDGE|WATERS|"
                         r"VILLAGE|HEIGHTS|GARDENS|MEADOWS|SPRINGS|FIELDS|SUBDIVISION|RESERVE)\b")
STAGE = re.compile(r"^(STAGE|PRECINCT)\s+[\w.]+$")
STATUSES = ["AS CONSTRUCTED", "ISSUED FOR CONSTRUCTION", "FOR CONSTRUCTION",
            "ISSUED FOR APPROVAL", "FOR APPROVAL", "PRELIMINARY", "TENDER"]


def _nice(text: str) -> str:
    """'RIVERBANK ESTATE' -> 'Riverbank Estate'; short acronyms (PDA) stay upper case."""
    def word(w: str) -> str:
        if any(c.isdigit() for c in w) or (len(w) <= 3 and w.isalpha() and w not in ("THE", "AND", "OF")):
            return w
        return w.capitalize()
    return " ".join(word(w) for w in text.split())


def project_info(doc: pymupdf.Document) -> dict[str, str]:
    counts: Counter = Counter()
    size: dict[str, float] = {}
    for page in doc:
        seen = set()
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = re.sub(r"\s+", " ", " ".join(s["text"] for s in line["spans"])).strip()
                if 4 <= len(text) <= 50:
                    seen.add(text)
                    size[text] = max(size.get(text, 0), line["spans"][0]["size"])
        counts.update(seen)
    repeated = [t for t, n in counts.items() if n >= max(3, 0.3 * doc.page_count)]
    repeated.sort(key=lambda t: (-counts[t], -size[t]))
    names = sorted((t for t in repeated if PLACE_WORDS.search(t) and not re.search(r"\d{3,}", t)),
                   key=lambda t: -size[t])
    stage = next((t for t in repeated if STAGE.match(t)), "")
    status = next((s for s in STATUSES if s in repeated), "")
    return {"name": _nice(names[0]) if names else "",
            "stage": _nice(stage) if stage else "",
            "status": status.capitalize() if status else ""}
