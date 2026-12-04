"""Read manhole labels written on plan views (e.g. "MH S1/2" with SL / IL / OFFSET lines).

The older reader, kept for plans without long sections.

The label format here matches the built-in sample plan:

    MH S1/2
    SL 24.310
    IL 22.150
    OFFSET 1.50

Real drawings will differ; this is the file to change when they arrive.
"""
import re
from dataclasses import dataclass, field

from .pdf_text import TextItem


@dataclass
class Manhole:
    """One manhole read off a drawing, with where it was found."""

    mh_id: str
    page: int                      # 1-based page number in the PDF
    x: float                       # position of the label on the page (PDF points)
    y: float
    surface_level: float | None = None
    invert_level: float | None = None
    offset: float | None = None
    aspro_required: bool | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def markup_id(self) -> str:
        """ID written on the PDF markup, so an Excel row can be traced back."""
        return f"TO-{self.page}-{self.mh_id.replace(' ', '')}"

    @property
    def depth(self) -> float | None:
        if self.surface_level is None or self.invert_level is None:
            return None
        return round(self.surface_level - self.invert_level, 3)

    @property
    def status(self) -> str:
        return "CHECK" if self.notes else "OK"

MH_RE = re.compile(r"^MH\s+(\S*\d\S*)$", re.IGNORECASE)  # the ID must contain a digit
VALUE_RES = {
    "surface_level": re.compile(r"^SL\s+(-?\d+(?:\.\d+)?)$", re.IGNORECASE),
    "invert_level": re.compile(r"^IL\s+(-?\d+(?:\.\d+)?)$", re.IGNORECASE),
    "offset": re.compile(r"^OFFSET\s+(-?\d+(?:\.\d+)?)$", re.IGNORECASE),
}
FIELD_NAMES = {
    "surface_level": "surface level",
    "invert_level": "invert level",
    "offset": "offset",
}

# How far below / beside a manhole label its values may sit (PDF points).
MAX_DY = 60
MAX_DX = 40


def parse_manholes(items: list[TextItem], aspro_depth: float = 1.5) -> list[Manhole]:
    """Find manhole labels and attach the levels and offset written under them.

    aspro_depth: PLACEHOLDER RULE. A manhole deeper than this (metres) is
    marked as needing an Aspro. Replace with the real rules.
    """
    manholes: list[Manhole] = []
    for item in items:
        match = MH_RE.match(item.text)
        if not match:
            continue
        mh = Manhole(mh_id=match.group(1).upper(), page=item.page, x=item.x0, y=item.y0)

        for other in items:
            if other.page != item.page or other is item:
                continue
            below = 0 < other.y0 - item.y0 <= MAX_DY
            aligned = abs(other.x0 - item.x0) <= MAX_DX
            if not (below and aligned):
                continue
            for field_name, pattern in VALUE_RES.items():
                value_match = pattern.match(other.text)
                if value_match and getattr(mh, field_name) is None:
                    setattr(mh, field_name, float(value_match.group(1)))

        for field_name, label in FIELD_NAMES.items():
            if getattr(mh, field_name) is None:
                mh.notes.append(f"{label} not found")
        if mh.depth is not None:
            if mh.depth <= 0:
                mh.notes.append("depth is zero or negative")
            else:
                mh.aspro_required = mh.depth > aspro_depth
        manholes.append(mh)

    seen: dict[str, Manhole] = {}
    for mh in manholes:
        if mh.mh_id in seen:
            mh.notes.append("duplicate manhole ID")
            if "duplicate manhole ID" not in seen[mh.mh_id].notes:
                seen[mh.mh_id].notes.append("duplicate manhole ID")
        else:
            seen[mh.mh_id] = mh
    return manholes
