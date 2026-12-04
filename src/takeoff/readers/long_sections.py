"""Read structure schedules out of long-section sheets.

Civil long sections share a layout: a column of row labels down the left
edge ("STRUCTURE NAME", "INVERT LEVEL OF DRAIN", "DESIGN SURFACE LEVEL"...)
and one column per structure across the sheet, with the values usually
rotated 90 degrees. This module finds the label column, works out which
row each value sits in from its height on the page, and which structure
it belongs to from its distance to the structure name.

Tested against stormwater and sewer long sections by Calibre (Weinam Creek
Stage 3A). Other consultants' label wording goes in ROW_FIELDS.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymupdf

# Row label (as printed, words joined with single spaces) -> field name.
# Labels not listed here are still used as rows, so their values are kept
# out of the fields that matter, but nothing is read from them.
ROW_FIELDS = {
    "STRUCTURE NAME": "name",
    "MANHOLE/END NAME": "name",
    "MANHOLE NAME": "name",
    "STRUCTURE DESCRIPTION": "description",
    "MANHOLE TYPE": "description",
    "STRUCTURE TYPE": "description",
    "LID TYPE": "lid",
    "DROP TYPE": "drop",
    "DEPTH TO INVERT": "depth",
    "INVERT LEVEL OF DRAIN": "invert",
    "INVERT LEVEL OF SEWER": "invert",
    "INVERT LEVEL": "invert",
    "DESIGN SURFACE LEVEL": "surface",
    "FINISHED SURFACE LEVEL": "surface",
    "SETOUT COORDINATES": "coords",
    "RUNNING CHAINAGE": "chainage",
    "PIPE GRADE (%)": "pipe_grade",
    "GRADE": "pipe_grade",
    "PIPE SIZE (mm)": "pipe_size",
    "DIAMETER": "pipe_size",
}
NETWORK_HINTS = {
    "INVERT LEVEL OF SEWER": "Sewer",
    "MANHOLE/END NAME": "Sewer",
    "INVERT LEVEL OF DRAIN": "Stormwater",
}

ROW_SNAP = 25        # max vertical distance (pt) from a value to its row label
HEADER_GAP = 4       # max gap (pt) between the two lines of a two-line row label
COLUMN_SNAP = 14     # max horizontal distance (pt) from a value to its structure name
DESCRIPTION_SNAP = 18  # descriptions wrap onto extra lines, so allow a little more
NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
COORD_RE = re.compile(r"^([EN])[\s.]*(\d+(?:\.\d+)?)$")
# Anything in the name row that looks like an ID: letters, digits, "/" or "-",
# at least one digit, and not a plain number (a level or chainage).
NAME_RE = re.compile(r"^(?:FUT\s+)?(?=[A-Z0-9/\-]*\d)[A-Z0-9][A-Z0-9/\-]{0,11}$")


@dataclass
class Line:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    rotated: bool
    size: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass
class Row:
    label: str
    field: str | None
    y0: float


@dataclass
class Occurrence:
    """One appearance of a structure on a long-section sheet."""

    page: int                       # 1-based
    rect: tuple[float, float, float, float]
    chainage: float | None = None
    line: str | None = None


@dataclass
class Pipe:
    """A pipe drawn between two neighbouring columns of a long section."""

    network: str
    upstream_col: str        # left-hand structure as drawn (not necessarily upstream)
    downstream_col: str      # right-hand structure as drawn
    size: str = ""
    grade: str = ""
    printed_length: float | None = None
    page: int = 0

    @property
    def key(self) -> tuple[str, frozenset]:
        return (self.network, frozenset((self.upstream_col, self.downstream_col)))


@dataclass
class Structure:
    name: str
    network: str = ""
    description: str = ""
    lid: str = ""
    surface_level: float | None = None
    inverts: list[float] = field(default_factory=list)
    drawn_depths: list[float] = field(default_factory=list)
    easting: float | None = None
    northing: float | None = None
    occurrences: list[Occurrence] = field(default_factory=list)
    connected_to: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)

    @property
    def lowest_invert(self) -> float | None:
        return min(self.inverts) if self.inverts else None

    @property
    def depth(self) -> float | None:
        if self.surface_level is None or self.lowest_invert is None:
            return None
        return round(self.surface_level - self.lowest_invert, 3)

    @property
    def kind(self) -> str:
        d = self.description.upper()
        for word, kind in (("GULLY", "Gully pit"), ("FIELD INLET", "Field inlet"),
                           ("HEADWALL", "Headwall"), ("STUB", "Stub"), ("END", "End"),
                           ("RADIUS", "Bend"), ("BEND", "Bend")):
            if word in d:
                return kind
        if "MANHOLE" in d or "Ø" in d or "MH" in d or self.network == "Sewer":
            return "Manhole"
        return "Structure"

    @property
    def status(self) -> str:
        return "CHECK" if self.notes else "OK"

    @property
    def existing(self) -> bool:
        return self.name.upper().startswith("EX")

    @property
    def future(self) -> bool:
        return self.name.upper().startswith("FUT")

    @property
    def pages(self) -> list[int]:
        return sorted({o.page for o in self.occurrences})

    @property
    def key(self) -> tuple[str, str]:
        return (self.network, self.name)

    @property
    def markup_id(self) -> str:
        prefix = {"Stormwater": "SW", "Sewer": "S"}.get(self.network, "X")
        return f"TO-{prefix}-" + re.sub(r"\s+", "", self.name)


def _lines(page: pymupdf.Page) -> list[Line]:
    """Every line of text with its box. Text drawn twice in the same place
    (a common CAD duplicate) is kept once."""
    out = []
    seen = set()
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = " ".join(s["text"] for s in line["spans"]).strip()
            text = re.sub(r"\s+", " ", text)
            if not text:
                continue
            dx, dy = line["dir"]
            key = (text, *(round(v) for v in line["bbox"]))
            if key in seen:
                continue
            seen.add(key)
            out.append(Line(text, *line["bbox"], rotated=abs(dy) > 0.9,
                            size=line["spans"][0]["size"]))
    return out


def _find_rows(lines: list[Line]) -> list[Row] | None:
    """Find the label column and return its rows, or None if this is not a long section."""
    horizontal = [l for l in lines if not l.rotated]
    anchor = None
    for i, l in enumerate(horizontal):
        if ROW_FIELDS.get(l.text) == "name":
            anchor = l
            break
        nxt = next((m for m in horizontal if m is not l and abs(m.x0 - l.x0) <= 3
                    and -4 <= m.y0 - l.y1 <= HEADER_GAP), None)
        if nxt and ROW_FIELDS.get(f"{l.text} {nxt.text}") == "name":
            anchor = l
            break
    if anchor is None:
        return None

    column = sorted((l for l in horizontal
                     if abs(l.x0 - anchor.x0) <= 3 and abs(l.size - anchor.size) <= 1),
                    key=lambda l: l.y0)
    rows: list[Row] = []
    i = 0
    while i < len(column):
        l = column[i]
        if i + 1 < len(column):
            nxt = column[i + 1]
            merged = f"{l.text} {nxt.text}"
            if -4 <= nxt.y0 - l.y1 <= HEADER_GAP and merged in ROW_FIELDS:
                rows.append(Row(merged, ROW_FIELDS[merged], l.y0))
                i += 2
                continue
        rows.append(Row(l.text, ROW_FIELDS.get(l.text), l.y0))
        i += 1

    fields = {r.field for r in rows}
    if not {"name", "invert", "surface"} <= fields:
        return None
    return rows


def _row_for(line: Line, rows: list[Row]) -> Row | None:
    best = min(rows, key=lambda r: abs(r.y0 - line.y0))
    return best if abs(best.y0 - line.y0) <= ROW_SNAP else None


def _number(text: str) -> float | None:
    return float(text) if NUMBER_RE.match(text) else None


def read_page(page: pymupdf.Page) -> list[tuple[Structure, Occurrence]] | None:
    """Read every structure column on one long-section page."""
    found = read_page_with_pipes(page)
    return found[0] if found else None


def read_page_with_pipes(page: pymupdf.Page):
    """Structures and pipes on one long-section page, or None."""
    lines = _lines(page)
    rows = _find_rows(lines)
    if rows is None:
        return None
    labels = {r.label for r in rows}
    network = next((NETWORK_HINTS[k] for k in NETWORK_HINTS if k in labels), "")
    label_x = min(l.x1 for l in lines if not l.rotated and l.text in labels) if labels else 0

    by_field: dict[str, list[Line]] = {}
    for l in lines:
        if l.x0 <= label_x:
            continue
        row = _row_for(l, rows)
        if row and row.field:
            by_field.setdefault(row.field, []).append(l)

    names = sorted((l for l in by_field.get("name", []) if NAME_RE.match(l.text)),
                   key=lambda l: l.cx)
    if not names:
        return None
    centres = [n.cx for n in names]

    def column_of(l: Line, snap: float = COLUMN_SNAP) -> int | None:
        i = min(range(len(centres)), key=lambda k: abs(centres[k] - l.cx))
        return i if abs(centres[i] - l.cx) <= snap else None

    columns: list[dict[str, list[Line]]] = [{} for _ in names]
    for fld, items in by_field.items():
        if fld in ("name", "pipe_grade", "pipe_size"):
            continue
        for l in items:
            if not l.rotated and fld != "description":
                continue
            c = column_of(l, DESCRIPTION_SNAP if fld == "description" else COLUMN_SNAP)
            if c is not None:
                columns[c].setdefault(fld, []).append(l)

    # A pipe joins two neighbouring columns when a grade or size sits between them.
    pipe_marks = [l.cx for l in by_field.get("pipe_grade", []) + by_field.get("pipe_size", [])
                  if not l.rotated]
    joined = [any(centres[i] < x < centres[i + 1] for x in pipe_marks)
              for i in range(len(centres) - 1)]

    def between(fld: str, i: int) -> list[Line]:
        return sorted((l for l in by_field.get(fld, [])
                       if not l.rotated and centres[i] < l.cx < centres[i + 1]),
                      key=lambda l: l.cx)

    pipes = []
    for i, j in enumerate(joined):
        if not j:
            continue
        sizes = [l.text for l in sorted(by_field.get("pipe_size", []), key=lambda l: l.cx)
                 if not l.rotated and l.x0 < centres[i + 1] and l.x1 > centres[i]]
        grades = [l.text for l in between("pipe_grade", i)]
        lengths = [v for v in (_number(l.text) for l in between("chainage", i)) if v is not None]
        pipes.append(Pipe(network, names[i].text, names[i + 1].text,
                          size=sizes[0] if sizes else "", grade=grades[0] if grades else "",
                          printed_length=lengths[0] if lengths else None,
                          page=page.number + 1))

    out = []
    for i, (name_line, col) in enumerate(zip(names, columns)):
        s = Structure(name=name_line.text, network=network)
        desc = sorted(col.get("description", []), key=lambda l: (l.cx, l.y0))
        s.description = " ".join(l.text for l in desc)
        s.lid = " ".join(l.text for l in sorted(col.get("lid", []), key=lambda l: l.cx))
        surf = [_number(l.text) for l in col.get("surface", [])]
        surf = [v for v in surf if v is not None]
        if surf:
            s.surface_level = surf[0]
            if len(set(surf)) > 1:
                s.notes.append(f"more than one surface level shown: {surf}")
        s.inverts = [v for v in (_number(l.text) for l in sorted(col.get("invert", []),
                                                                 key=lambda l: l.cx))
                     if v is not None]
        s.drawn_depths = [v for v in (_number(l.text) for l in col.get("depth", []))
                          if v is not None]
        for l in col.get("coords", []):
            m = COORD_RE.match(l.text)
            if m:
                setattr(s, "easting" if m.group(1) == "E" else "northing", float(m.group(2)))
        chain = [v for v in (_number(l.text) for l in col.get("chainage", [])) if v is not None]
        occ = Occurrence(page=page.number + 1,
                         rect=(name_line.x0, name_line.y0, name_line.x1, name_line.y1),
                         chainage=chain[0] if chain else None)
        if i > 0 and joined[i - 1]:
            s.connected_to.add(names[i - 1].text)
        if i < len(joined) and joined[i]:
            s.connected_to.add(names[i + 1].text)
        out.append((s, occ))
    return out, pipes


def _merge(into: Structure, other: Structure) -> None:
    if into.surface_level is None:
        into.surface_level = other.surface_level
    elif other.surface_level is not None and abs(into.surface_level - other.surface_level) > 0.0005:
        note = f"surface level differs between sections ({into.surface_level} vs {other.surface_level})"
        if note not in into.notes:
            into.notes.append(note)
    for v in other.inverts:
        if all(abs(v - w) > 0.0005 for w in into.inverts):
            into.inverts.append(v)
    into.drawn_depths += other.drawn_depths
    if len(other.description) > len(into.description):
        into.description = other.description
    into.lid = into.lid or other.lid
    into.network = into.network or other.network
    into.easting = into.easting if into.easting is not None else other.easting
    into.northing = into.northing if into.northing is not None else other.northing
    into.occurrences += other.occurrences
    into.connected_to |= other.connected_to
    for n in other.notes:
        if n not in into.notes:
            into.notes.append(n)


def read_long_sections(doc: pymupdf.Document) -> list[Structure]:
    """Every structure found on every long-section page, merged by name."""
    return read_network(doc)[0]


def read_network(doc: pymupdf.Document) -> tuple[list[Structure], list[Pipe]]:
    """Structures (merged by name) and pipes from every long-section page."""
    merged: dict[tuple[str, str], Structure] = {}
    order: list[tuple[str, str]] = []
    pipes: dict = {}
    for page in doc:
        result = read_page_with_pipes(page)
        if not result:
            continue
        found, page_pipes = result
        for p in page_pipes:
            pipes.setdefault(p.key, p)
        for s, occ in found:
            s.occurrences.append(occ)
            key = (s.network, s.name)
            if key in merged:
                _merge(merged[key], s)
            else:
                merged[key] = s
                order.append(key)

    structures = [merged[k] for k in order]
    for s in structures:
        if s.surface_level is None:
            s.notes.append("surface level not found")
        if not s.inverts:
            s.notes.append("invert level not found")
        if s.depth is not None and s.drawn_depths:
            if abs(max(s.drawn_depths) - s.depth) > 0.011:
                s.notes.append(f"depth {s.depth} does not match drawn depth {max(s.drawn_depths)}")
        if s.depth is not None and s.depth <= 0:
            s.notes.append("depth is zero or negative")
    _flag_odd_ids(structures)
    return structures, list(pipes.values())


def slash_variants(name: str) -> list[str]:
    """For an ID missing its slash (F7Q07), the slashed spellings it could be."""
    if "/" in name:
        return []
    return [name[:i] + "/" + name[i:] for i in range(1, len(name))]


def _flag_odd_ids(structures: list[Structure]) -> None:
    """Flag IDs whose format differs from nearly all the others in the set,
    e.g. F7Q07 among G1/Q07, 2/Q07... (usually a drafting typo)."""
    with_slash = sum("/" in s.name for s in structures)
    if structures and with_slash / len(structures) >= 0.8:
        for s in structures:
            if "/" not in s.name and not s.existing:
                s.notes.append(f"ID '{s.name}' has no '/' unlike the rest of the set; "
                               "possible drafting typo, check the plan label")


def apply_aspro_rules(structures: list[Structure],
                      depth_threshold: float) -> dict[tuple[str, str], list[str]]:
    """Return the reasons each manhole needs an Aspro, keyed by (network, name).

    PLACEHOLDER RULES from the user's description: a manhole needs one when
    a gully pit connects to it, or when it is deeper than depth_threshold.
    """
    kinds = {s.key: s.kind for s in structures}
    reasons: dict[tuple[str, str], list[str]] = {}
    for s in structures:
        if s.kind != "Manhole":
            continue
        why = []
        gullies = sorted(n for n in s.connected_to if kinds.get((s.network, n)) == "Gully pit")
        if gullies:
            why.append("gully connection (" + ", ".join(gullies) + ")")
        if s.depth is not None and s.depth > depth_threshold:
            why.append(f"depth {s.depth:.3f} m > {depth_threshold:.2f} m")
        reasons[s.key] = why
    return reasons
