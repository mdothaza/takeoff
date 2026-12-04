"""Measure pipe runs off a layout plan from its vector geometry.

1. Find the colour used for the pipes from the drawing legend
   (e.g. the sample line beside "PROPOSED STORMWATER DRAINAGE").
2. Draw only that colour into an image and thin it to centre lines.
3. Find the key points of that network: pipe ends, junctions, bends and
   manhole dots.
4. Match each structure label on the plan (G2/7, 3/5...) to a key point.
   The long sections say which structures are manholes and which are pits,
   so manholes prefer dots and pits prefer ends and bends.
5. For every pipe listed in the long sections, follow the drawn centre line
   between its two structures and measure it, using the sheet scale from
   the title block.

Every measurement is a CHECK candidate until a person accepts it: labels
can be matched to the wrong point in crowded areas, and pipes are measured
to the end of the drawn line, not the centre of the pit.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import cv2
import networkx as nx
import numpy as np
import pymupdf
from scipy import ndimage
from scipy.optimize import linear_sum_assignment
from skimage.morphology import skeletonize

from ..readers.long_sections import slash_variants

PX_PER_PT = 4.0                 # raster resolution used for the pipe image
PT_TO_MM = 25.4 / 72
LEGEND_TEXT = {      # legend wordings tried in order; each must be a whole line of text
    "Stormwater": ["PROPOSED STORMWATER DRAINAGE", "STORMWATER DRAINAGE", "PROPOSED STORMWATER",
                   "STORMWATER", "PROPOSED DRAINAGE"],
    "Sewer": ["PROPOSED SEWERAGE RETICULATION", "SEWERAGE RETICULATION", "PROPOSED SEWER",
              "SEWER RETICULATION", "SEWER"],
}
PLAN_TITLE = {"Stormwater": "STORMWATER DRAINAGE", "Sewer": "SEWER RETICULATION"}
MAX_LABEL_DISTANCE = 75         # pt: furthest a label sits from its structure
KIND_PENALTY = 15               # pt: cost of matching a manhole off a dot or junction
END_PENALTY = 6                 # pt: pits prefer the junction their symbol makes
MANHOLE_KINDS = {"Manhole"}


@dataclass
class PlanPoint:
    name: str
    page: int
    x: float
    y: float
    point_type: str          # dot / junction / end / corner
    label_distance: float


@dataclass
class PipeMeasurement:
    network: str
    a: str
    b: str
    page: int | None = None
    length_m: float | None = None
    path: list[tuple[float, float]] = field(default_factory=list)   # page points
    note: str = ""


@dataclass
class PlanNetwork:
    page: int
    network: str
    colour: tuple
    scale: int | None
    scale_note: str
    points: dict[str, PlanPoint]
    graph: nx.Graph = field(repr=False, default=None)


def _colour(c):
    return tuple(round(x, 2) for x in c) if c else None


def is_layout_plan(page: pymupdf.Page, network: str) -> bool:
    lines = {l.strip() for l in page.get_text().splitlines()}
    return "LAYOUT PLAN" in lines and PLAN_TITLE[network] in lines


def detect_scale(page: pymupdf.Page) -> tuple[int | None, str]:
    """Scale denominator for this sheet as printed.

    Title blocks often give two scales, e.g. 1:250 (A1) and 1:500 (A3); pick
    the one that matches the sheet's actual paper size. Detail views on the
    sheet have their own (larger) scales, so the title block is tried first.
    """
    W, H = page.rect.width, page.rect.height
    everywhere, title_block = set(), set()
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(sp["text"] for sp in line["spans"])
            found = {int(n) for n in re.findall(r"\b1\s?:\s?(\d{2,5})\b", text)}
            everywhere |= found
            x0, y0 = line["bbox"][:2]
            if y0 > 0.9 * H or x0 > 0.88 * W:
                title_block |= found
    if not everywhere:
        return None, "no scale found on sheet"
    w_mm = max(W, H) * PT_TO_MM
    paper = "A3" if abs(w_mm - 420) < 15 else "A1" if abs(w_mm - 841) < 20 else None
    for ratios, where in ((sorted(title_block), "title block"), (sorted(everywhere), "sheet")):
        pairs = [(n, 2 * n) for n in ratios if 2 * n in ratios]
        if pairs and paper:
            a1, a3 = pairs[0]
            return (a3 if paper == "A3" else a1), f"1:{a1} at A1 / 1:{a3} at A3 ({where}); sheet is {paper}"
    ratios = sorted(title_block) or sorted(everywhere)
    if len(ratios) == 1:
        return ratios[0], f"single scale 1:{ratios[0]}"
    return ratios[0], f"several scales {ratios}; assumed 1:{ratios[0]}"


def legend_colour(page: pymupdf.Page, network: str):
    """Colour of the sample line drawn beside the legend entry."""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            lines.append(("".join(sp["text"] for sp in line["spans"]).strip(), pymupdf.Rect(line["bbox"])))
    drawings = page.get_drawings()
    for wording in LEGEND_TEXT[network]:
        colour = _sample_colour([r for t, r in lines if t == wording], drawings)
        if colour:
            return colour
    return None


def _sample_colour(rects, drawings):
    for r in rects:
        band = pymupdf.Rect(r.x0 - 70, r.y0 - 2, r.x0 - 1, r.y1 + 2)
        counts: dict = {}
        for d in drawings:
            if (d["rect"] + (-1, -1, 1, 1)).intersects(band):   # a straight line has zero height
                for c in (_colour(d.get("color")), _colour(d.get("fill"))):
                    if c and len(set(c)) > 1:          # ignore black, white and greys
                        counts[c] = counts.get(c, 0) + 1
        if counts:
            return max(counts, key=counts.get)
    return None


def colour_mask(page: pymupdf.Page, colour) -> np.ndarray:
    s = PX_PER_PT
    mask = np.zeros((int(page.rect.height * s) + 1, int(page.rect.width * s) + 1), np.uint8)
    for d in page.get_drawings():
        if colour not in (_colour(d.get("color")), _colour(d.get("fill"))):
            continue
        pts = [q for it in d["items"] if it[0] == "l" for q in (it[1], it[2])]
        if d["type"] in ("f", "fs") and len(pts) >= 3:
            cv2.fillPoly(mask, [np.array([[q.x * s, q.y * s] for q in pts], np.int32)], 255)
        else:
            w = max(1, int(round((d.get("width") or 0.3) * s)))
            for it in d["items"]:
                if it[0] == "l":
                    a, b = it[1], it[2]
                    cv2.line(mask, (int(a.x * s), int(a.y * s)), (int(b.x * s), int(b.y * s)), 255, w)
    # Join dash blocks and fill the white dash gaps inside thick pipes.
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    return ndimage.binary_fill_holes(mask > 0)


def _skeleton_graph(mask: np.ndarray) -> nx.Graph:
    sk = skeletonize(mask)
    pixels = set(zip(*np.nonzero(sk)))
    g = nx.Graph()
    for y, x in pixels:
        for dy, dx in ((0, 1), (1, -1), (1, 0), (1, 1)):
            if (y + dy, x + dx) in pixels:
                g.add_edge((y, x), (y + dy, x + dx), w=math.hypot(dy, dx))
    return g


def key_points(mask: np.ndarray, g: nx.Graph) -> list[tuple[str, tuple[float, float]]]:
    """Candidate structure locations in page points: ends, junctions, bends, dots."""
    s = PX_PER_PT
    deg = dict(g.degree())
    pts = [("end", n) for n, d in deg.items() if d == 1]

    junctions = np.zeros(mask.shape, bool)
    for (y, x), d in deg.items():
        if d >= 3:
            junctions[y, x] = True
    if junctions.any():
        junctions = cv2.dilate(junctions.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=6) > 0
        lab, k = ndimage.label(junctions)
        pts += [("junction", c) for c in ndimage.center_of_mass(junctions, lab, range(1, k + 1))]

    key = {n for n, d in deg.items() if d != 2}
    for start in key:
        for nb in g.neighbors(start):
            chain, prev, cur = [start, nb], start, nb
            while cur not in key:
                nxt = [m for m in g.neighbors(cur) if m != prev]
                if not nxt:
                    break
                prev, cur = cur, nxt[0]
                chain.append(cur)
            if len(chain) < 10 or chain[-1] < start:      # each chain once
                continue
            poly = cv2.approxPolyDP(np.array([[x, y] for y, x in chain], np.int32).reshape(-1, 1, 2),
                                    1.5 * s, False).reshape(-1, 2)
            for i in range(1, len(poly) - 1):
                v1, v2 = poly[i] - poly[i - 1], poly[i + 1] - poly[i]
                turn = abs(math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1 @ v2)))
                if turn > 12:
                    pts.append(("corner", (poly[i][1], poly[i][0])))

    # Manhole dots: compact blobs much fatter than the pipe itself.
    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    fat = dist > 14
    lab, k = ndimage.label(fat)
    for i, sl in enumerate(ndimage.find_objects(lab), start=1):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if max(h, w) <= 12 * s:
            pts.append(("dot", ndimage.center_of_mass(fat, lab, i)))
    return [(t, (float(q[1]) / s, float(q[0]) / s)) for t, q in pts]


def _labels(page: pymupdf.Page, names: set[str]) -> dict[str, tuple[float, float]]:
    """Where each structure's label sits on this sheet. An ID printed without
    its slash on the long section (F7Q07) is matched to F7/Q07 on the plan,
    and a label drawn stacked like a fraction (G4 over CD) is read as G4/CD."""
    wanted = {n: n for n in names}
    for n in names:
        for v in slash_variants(n):
            wanted.setdefault(v, n)
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(sp["text"] for sp in line["spans"]).strip()
            if text:
                lines.append((text, line["bbox"], abs(line["dir"][1]) < 0.1))
    found = {}
    for text, r, _ in lines:
        name = wanted.get(text)
        if name and name not in found:
            found[name] = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    # Stacked labels: a short upright line directly above another one.
    short = [(t, r) for t, r, upright in lines
             if upright and len(t) <= 6 and re.fullmatch(r"[A-Z0-9]+", t)]
    for top, a in short:
        for bottom, b in short:
            h = a[3] - a[1]
            if (b is a or abs((a[0] + a[2]) / 2 - (b[0] + b[2]) / 2) > max(4, h * 0.6)
                    or not -1 <= b[1] - a[3] <= h * 0.5):
                continue
            name = wanted.get(f"{top}/{bottom}")
            if name and name not in found:
                found[name] = ((min(a[0], b[0]) + max(a[2], b[2])) / 2, (a[1] + b[3]) / 2)
    return found


def _dedupe(candidates, within: float = 2.0):
    """Merge candidates closer than `within` pt, keeping the most telling type."""
    rank = {"dot": 0, "junction": 1, "corner": 2, "end": 3}
    kept = []
    for t, (x, y) in sorted(candidates, key=lambda c: rank[c[0]]):
        if all(math.hypot(x - kx, y - ky) > within for _, (kx, ky) in kept):
            kept.append((t, (x, y)))
    return kept


def _assign(names, labels, candidates, cost_fn):
    if not names or not candidates:
        return {}
    big = 1e6
    cost = np.full((len(names), len(candidates)), big)
    for i, n in enumerate(names):
        lx, ly = labels[n]
        for j, (t, (x, y)) in enumerate(candidates):
            d = math.hypot(x - lx, y - ly)
            if d <= MAX_LABEL_DISTANCE:
                cost[i, j] = d + cost_fn(n, t)
    rows, cols = linear_sum_assignment(cost)
    return {names[i]: candidates[j] for i, j in zip(rows, cols) if cost[i, j] < big}


def match_labels(labels: dict[str, tuple[float, float]], kinds: dict[str, str],
                 candidates, page: int) -> dict[str, PlanPoint]:
    """Manholes take the manhole dots first; everything left is matched after."""
    candidates = _dedupe(candidates)
    manholes = [n for n in labels if kinds.get(n) in MANHOLE_KINDS]
    dots = [c for c in candidates if c[0] == "dot"]
    first = _assign(manholes, labels, dots, lambda n, t: 0)

    used = [xy for _, xy in first.values()]
    rest = [c for c in candidates
            if c[0] != "dot" and all(math.hypot(c[1][0] - ux, c[1][1] - uy) > 3 for ux, uy in used)]
    remaining = [n for n in labels if n not in first]
    def cost(n, t):
        if kinds.get(n) in MANHOLE_KINDS:
            return 0 if t == "junction" else KIND_PENALTY
        # Pits: the pipe is usually drawn through to the far side of the pit,
        # so the bare pipe end overshoots the pit centre. Prefer the small
        # junction the pit symbol makes.
        return END_PENALTY if t == "end" else 0

    second = _assign(remaining, labels, rest, cost)

    out = {}
    for n, (t, (x, y)) in {**first, **second}.items():
        out[n] = PlanPoint(n, page, x, y, t, math.hypot(x - labels[n][0], y - labels[n][1]))
    return out


def register_by_coordinates(points: dict[str, PlanPoint], coords: dict[str, tuple[float, float]],
                            page: pymupdf.Page, scale: int | None):
    """Line the plan up with the setout coordinates printed on the long sections.

    Tries every pair of matched structures as an anchor, keeps the
    rotation + translation (+ scale) that puts the most other structures
    within 3 pt of their label match, and returns a function from
    (easting, northing) to a page point, or None if the fit is not convincing.
    """
    usable = [(n, p) for n, p in points.items() if n in coords]
    if len(usable) < 3:
        return None, "", scale
    best = None
    for i in range(len(usable)):
        for j in range(i + 1, len(usable)):
            (na, pa), (nb, pb) = usable[i], usable[j]
            ea, eb = np.array([coords[na][0], -coords[na][1]]), np.array([coords[nb][0], -coords[nb][1]])
            va, vd = eb - ea, np.array([pb.x - pa.x, pb.y - pa.y])
            if np.linalg.norm(va) < 3 or np.linalg.norm(vd) < 3:
                continue
            k = np.linalg.norm(vd) / np.linalg.norm(va)
            ang = math.atan2(vd[1], vd[0]) - math.atan2(va[1], va[0])
            R = k * np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
            t = np.array([pa.x, pa.y]) - R @ ea
            score = sum(np.hypot(*(R @ np.array([coords[n][0], -coords[n][1]]) + t - (p.x, p.y))) < 3
                        for n, p in usable)
            if best is None or score > best[0]:
                best = (score, R, t, k)
    if best is None:
        return None, "", scale
    score, R, t, k = best
    if score < max(3, 0.4 * len(usable)):
        return None, f"coordinate fit too weak ({score} of {len(usable)} labels agree)", scale
    note = f"lined up with setout coordinates ({score} of {len(usable)} labels agree)"
    implied = 1000 * 72 / 25.4 / k                   # scale the coordinates say the plan is at
    if scale and abs(implied / scale - 1) > 0.02:
        printed = {int(n) for n in re.findall(r"\b1\s?:\s?(\d{2,5})\b", page.get_text())}
        match = next((n for n in printed if abs(implied / n - 1) <= 0.02), None)
        if match:
            note += f"; coordinates show the plan is at 1:{match} (also printed), so that is used"
            scale = match
        else:
            note += f"; coordinates imply 1:{round(implied)}, not 1:{scale}"
    return (lambda e, n: tuple(R @ np.array([e, -n]) + t)), note, scale


def read_plan(page: pymupdf.Page, network: str, kinds: dict[str, str],
              fallback_colour=None, coords: dict | None = None) -> PlanNetwork | None:
    labels = _labels(page, set(kinds))
    if not labels:              # nothing on this sheet to measure between
        return None
    colour = legend_colour(page, network) or fallback_colour
    if colour is None:
        return None
    mask = colour_mask(page, colour)
    g = _skeleton_graph(mask)
    if g.number_of_nodes() == 0:
        return None
    scale, note = detect_scale(page)
    points = match_labels(labels, kinds, key_points(mask, g), page.number + 1)
    if coords:
        to_page, fit_note, scale = register_by_coordinates(points, coords, page, scale)
        if fit_note:
            note += "; " + fit_note
        if to_page:
            # Place every labelled structure exactly where its coordinates say.
            for name in labels:
                if name in coords:
                    x, y = to_page(*coords[name])
                    if page.rect.contains((x, y)):
                        points[name] = PlanPoint(name, page.number + 1, x, y, "coordinates",
                                                 math.dist((x, y), labels[name]))
    return PlanNetwork(page.number + 1, network, colour, scale, note, points, g)


def _nearest_node(g: nx.Graph, x: float, y: float, cache: dict):
    if "arr" not in cache:
        cache["nodes"] = list(g.nodes)
        cache["arr"] = np.array(cache["nodes"], float)
    d = np.hypot(cache["arr"][:, 0] - y * PX_PER_PT, cache["arr"][:, 1] - x * PX_PER_PT)
    i = int(d.argmin())
    return cache["nodes"][i], d[i] / PX_PER_PT


def _centre_line(a, b, traced: np.ndarray, scale: int):
    """The pipe's centre line from structure centre a to b.

    The traced line wobbles around pit and manhole symbols, so the trace
    within about 1 m of either end is ignored and the rest is simplified
    with a tolerance of 0.3 m: a straight run becomes a single segment from
    centre to centre, and only genuine bends add length.
    """
    m_per_pt = scale * PT_TO_MM / 1000
    near = 1.0 / m_per_pt
    tol = max(0.6, 0.3 / m_per_pt)
    keep = [q for q in traced if math.dist(q, a) > near and math.dist(q, b) > near]
    line = np.array([a] + keep + [b], np.float32).reshape(-1, 1, 2)
    simple = cv2.approxPolyDP(line, tol, False).reshape(-1, 2)
    return [tuple(map(float, q)) for q in simple]


STRUCTURE_REACH = 4.0   # pt: a pipe drawn ending this close to a structure connects to it


def _path_between(g: nx.Graph, pa: PlanPoint, pb: PlanPoint, cache: dict):
    """Shortest traced path from structure a to structure b.

    Pipes are often drawn stopping at the edge of the manhole symbol, so the
    trace breaks there. Any traced point within STRUCTURE_REACH of a
    structure counts as connected to it.
    """
    _nearest_node(g, pa.x, pa.y, cache)              # fills the node array
    arr, nodes = cache["arr"], cache["nodes"]
    ends = []
    for q in (pa, pb):
        d = np.hypot(arr[:, 0] - q.y * PX_PER_PT, arr[:, 1] - q.x * PX_PER_PT) / PX_PER_PT
        ends.append([(nodes[i], float(d[i])) for i in np.flatnonzero(d <= STRUCTURE_REACH)])
    src, dst = ("_start",), ("_end",)
    g.add_edges_from((src, n, {"w": d * PX_PER_PT}) for n, d in ends[0])
    g.add_edges_from((n, dst, {"w": d * PX_PER_PT}) for n, d in ends[1])
    try:
        return nx.shortest_path(g, src, dst, weight="w")[1:-1]
    except nx.NetworkXNoPath:
        return None
    finally:
        g.remove_nodes_from([src, dst])


def measure_pipes(plans: list[PlanNetwork], pipes) -> list[PipeMeasurement]:
    """Measure each long-section pipe on the first plan sheet that shows both ends."""
    out = []
    caches = {id(p): {} for p in plans}
    for pipe in pipes:
        a, b = pipe.upstream_col, pipe.downstream_col
        m = PipeMeasurement(pipe.network, a, b)
        sheets = [p for p in plans if p.network == pipe.network]
        both = [p for p in sheets if a in p.points and b in p.points]
        if not both:
            seen = sorted({p.page for p in sheets if a in p.points or b in p.points})
            m.note = ("ends are on different sheets" if seen else "not found on a layout plan")
            out.append(m)
            continue
        failures = []
        for plan in both:
            if plan.scale is None:
                failures.append(f"no scale on sheet {plan.page}")
                continue
            pa, pb = plan.points[a], plan.points[b]
            cache = caches[id(plan)]
            na, da = _nearest_node(plan.graph, pa.x, pa.y, cache)
            nb, db = _nearest_node(plan.graph, pb.x, pb.y, cache)
            if max(da, db) > 4:
                failures.append(f"no drawn pipe at {a if da > db else b} on sheet {plan.page}")
                continue
            path = _path_between(plan.graph, pa, pb, cache)
            if path is None:
                failures.append(f"no drawn pipe joins them on sheet {plan.page}")
                continue
            xy = np.array([[x, y] for y, x in path], np.float32) / PX_PER_PT
            poly = cv2.approxPolyDP(xy.reshape(-1, 1, 2), 1.0, False).reshape(-1, 2)
            pts = _centre_line((pa.x, pa.y), (pb.x, pb.y), xy, plan.scale)
            length_pt = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
            others = [n for n, q in plan.points.items() if n not in (a, b) and
                      min(math.dist((q.x, q.y), tuple(v)) for v in poly) < 1.0]
            m.page, m.path = plan.page, pts
            m.length_m = round(length_pt * PT_TO_MM / 1000 * plan.scale, 3)
            if others:
                m.note = "drawn path passes " + ", ".join(sorted(others))
            break
        else:
            m.note = "; ".join(failures)
        out.append(m)
    return out


def measure_document(doc: pymupdf.Document, structures, pipes) -> tuple[list[PlanNetwork], list[PipeMeasurement]]:
    kinds_by_net: dict[str, dict[str, str]] = {}
    coords_by_net: dict[str, dict[str, tuple[float, float]]] = {}
    for s in structures:
        kinds_by_net.setdefault(s.network, {})[s.name] = s.kind
        if s.easting is not None and s.northing is not None:
            coords_by_net.setdefault(s.network, {})[s.name] = (s.easting, s.northing)
    # Later sheets often say "for legend refer to sheet 1", so borrow its colour.
    colours = {}
    for page in doc:
        for network in kinds_by_net:
            if network in PLAN_TITLE and network not in colours and is_layout_plan(page, network):
                c = legend_colour(page, network)
                if c:
                    colours[network] = c
    plans = []
    for page in doc:
        for network, kinds in kinds_by_net.items():
            if network in PLAN_TITLE and is_layout_plan(page, network):
                plan = read_plan(page, network, kinds, colours.get(network), coords_by_net.get(network))
                if plan and plan.points:
                    plans.append(plan)
    return plans, measure_pipes(plans, pipes)


# ---------------------------------------------------------------------------
# Pipe schedule: printed lengths (long sections) alongside measured ones
# ---------------------------------------------------------------------------
@dataclass
class PipeRow:
    network: str
    a: str
    b: str
    size: str
    grade: str
    printed_m: float | None
    measured_m: float | None
    measured_page: int | None
    path: list
    notes: list[str]
    measure_note: str = ""
    existing: bool = False      # drawn greyed out: listed, but left out of the order totals
    section_page: int | None = None   # long-section sheet the pipe was read from

    @property
    def difference_m(self) -> float | None:
        if self.printed_m is None or self.measured_m is None:
            return None
        return round(self.measured_m - self.printed_m, 3)

    @property
    def takeoff_m(self) -> float | None:
        """Printed length when the designer gave one, otherwise the measurement."""
        return self.printed_m if self.printed_m is not None else self.measured_m

    @property
    def source(self) -> str:
        if self.printed_m is not None:
            return "Printed"
        return "Measured" if self.measured_m is not None else ""

    @property
    def status(self) -> str:
        return "CHECK" if self.notes else "OK"

    @property
    def markup_id(self) -> str:
        prefix = {"Stormwater": "SW", "Sewer": "S"}.get(self.network, "X")
        return f"TO-{prefix}-P-{self.a}-{self.b}".replace(" ", "")


def tolerance_m(length: float) -> float:
    return max(0.3, 0.02 * length)


def build_pipe_rows(pipes, measurements: list[PipeMeasurement], structures) -> list[PipeRow]:
    measured = {(m.network, frozenset((m.a, m.b))): m for m in measurements}
    kinds = {(s.network, s.name): s for s in structures}
    rows = []
    for p in pipes:
        m = measured.get(p.key)
        notes = list(getattr(p, "notes", []))
        if getattr(p, "greyed", False):
            notes.append("drawn greyed out: usually existing or not part of this stage")
        if m and m.length_m is not None and p.printed_length is not None:
            diff = m.length_m - p.printed_length
            if abs(diff) > tolerance_m(p.printed_length):
                notes.append(f"measured differs from printed by {diff:+.2f} m")
        if m and m.length_m is not None and p.printed_length is None:
            notes.append("length measured off the plan only; check before ordering")
        if m and m.note and m.length_m is not None:
            notes.append(m.note)
        if p.printed_length is None and (not m or m.length_m is None):
            notes.append("no length: " + (m.note if m and m.note else "not printed or measured"))
        measure_note = "" if (m and m.length_m is not None) else (m.note if m else "")
        ends = [kinds.get((p.network, n)) for n in (p.upstream_col, p.downstream_col)]
        if any(s is not None and "CUSTOM" in s.description.upper() for s in ends) and m and m.length_m is not None:
            notes.append("custom structure at one end; measurement less reliable")
        rows.append(PipeRow(p.network, p.upstream_col, p.downstream_col, p.size, p.grade,
                            p.printed_length, m.length_m if m else None,
                            m.page if m else None, m.path if m else [], notes, measure_note,
                            existing=getattr(p, "greyed", False), section_page=p.page or None))
    return rows
