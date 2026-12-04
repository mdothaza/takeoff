"""The drawing + takeoff items panel shown in the Takeoff and Drawing views.

Python gathers what to show (sheet images, every structure and pipe with
where it sits on which sheet); workbench.html draws it and handles clicking,
filtering, zooming and panning in the browser, so nothing reloads.
"""
from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path

import pymupdf

TEMPLATE = Path(__file__).with_name("workbench.html")
SIZE_RE = re.compile(r"\d{3,4}\s?x\s?\d{3,4}|\d{3,4}\s?(?:mm|MM)\s?(?:DIA|Ø)?|\d{3,4}\s?Ø[A-Z ]*|DN\d{2,4}",
                     re.IGNORECASE)


def sheets_to_show(result) -> list[tuple[int, str]]:
    """The sheets worth looking at, in a sensible order, with a label each."""
    nets_on: dict[int, set] = {}
    for s in result.structures:
        for o in s.occurrences:
            nets_on.setdefault(o.page, set()).add(s.network)
    plan_nets: dict[int, set] = {}
    for (net, _name), pts in result.plan_points.items():
        for page, _x, _y in pts:
            plan_nets.setdefault(page, set()).add(net)
    sheets = [(p, f"Sheet {p} · {' & '.join(sorted(n))} layout plan") for p, n in sorted(plan_nets.items())]
    sheets += [(p, f"Sheet {p} · {' & '.join(sorted(n))} long section") for p, n in sorted(nets_on.items())]
    if not sheets:
        pages = sorted({m.page for m in result.manholes}) or [1]
        sheets = [(p, f"Sheet {p}" + (" · manhole labels" if result.manholes else "")) for p in pages]
    return sheets


def render_sheets(pdf_bytes: bytes, sheets: list[tuple[int, str]]) -> list[dict]:
    """Each sheet as an image. Resolution drops as the number of sheets grows, to
    keep the page light (about 5 megapixels per sheet for a handful of sheets)."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    megapixels = max(2.0, min(6.0, 30.0 / max(1, len(sheets))))
    out = []
    for page_no, label in sheets:
        page = doc[page_no - 1]
        w, h = page.rect.width, page.rect.height
        zoom = (megapixels * 1e6 / (w * h)) ** 0.5
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        out.append({"page": page_no, "label": label, "w": round(w, 1), "h": round(h, 1), "img": _encode(pix)})
    doc.close()
    return out


def _encode(pix: pymupdf.Pixmap) -> str:
    """WebP is about half the size of JPEG for drawings at the same sharpness."""
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(buf, "WEBP", quality=70, method=4)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:            # Pillow missing or built without WebP
        return "data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg", jpg_quality=80)).decode()


def _fmt(v, unit="", dp=3):
    return "" if v is None else f"{v:.{dp}f}{unit}"


def _structure_spec(s) -> str:
    size = SIZE_RE.search(s.description or "")
    parts = [s.kind]
    if size:
        parts.append(size.group(0).strip())
    if s.depth is not None:
        parts.append(f"{s.depth:.2f} m deep")
    return " · ".join(parts)


def _pipe_size(size: str) -> str:
    return f"{size} mm" if re.fullmatch(r"\d{3,4}", size or "") else (size or "size not read")


def items(result) -> list[dict]:
    out = []
    for s in result.structures:
        locs = [{"page": o.page, "rect": [round(v, 1) for v in o.rect]} for o in s.occurrences]
        locs += [{"page": pg, "pt": [x, y]} for pg, x, y in result.plan_points.get(s.key, [])]
        aspro = result.aspro.get(s.key) or []
        out.append({
            "id": f"S|{s.network}|{s.name}", "type": "structure", "kind": s.kind, "network": s.network,
            "title": s.name, "spec": _structure_spec(s), "qty": "1", "unit": "ea",
            "review": s.status == "CHECK", "notes": s.notes,
            "tags": (["Existing"] if s.existing else []) + (["Aspro"] if aspro else []),
            "facts": [["Description", s.description], ["Surface level", _fmt(s.surface_level, " m")],
                      ["Lowest invert", _fmt(s.lowest_invert, " m")], ["Depth", _fmt(s.depth, " m")],
                      ["Aspro", "; ".join(aspro) if aspro else "No"], ["Markup ID", s.markup_id]],
            "locs": locs,
        })
    rects = {(s.network, s.name, o.page): o.rect for s in result.structures for o in s.occurrences}
    for r in result.pipe_rows:
        locs = []
        if r.path and r.measured_page:
            locs.append({"page": r.measured_page, "path": [[round(x, 1), round(y, 1)] for x, y in r.path]})
        ends = [rects.get((r.network, n, r.section_page)) for n in (r.a, r.b)]
        if r.section_page and all(ends):
            locs.append({"page": r.section_page, "rect": [min(e[0] for e in ends), min(e[1] for e in ends),
                                                          max(e[2] for e in ends), max(e[3] for e in ends)]})
        spec = [_pipe_size(r.size)]
        if r.grade:
            spec.append(r.grade)
        if r.measured_m is not None:
            spec.append(f"measured {r.measured_m:.2f} m")
        out.append({
            "id": f"P|{r.network}|{r.a}|{r.b}", "type": "pipe", "network": r.network,
            "title": f"{r.a} → {r.b}", "spec": " · ".join(spec),
            "qty": _fmt(r.takeoff_m, "", 2) or "–", "unit": "m" if r.takeoff_m is not None else "",
            "review": r.status == "CHECK", "notes": r.notes,
            "tags": ["Existing"] if r.existing else [],
            "facts": [["Size", r.size], ["Grade", r.grade], ["Printed length", _fmt(r.printed_m, " m")],
                      ["Measured on plan", _fmt(r.measured_m, " m") or f"not measured ({r.measure_note or 'no plan'})"],
                      ["Difference", _fmt(r.difference_m, " m")],
                      ["Takeoff length", _fmt(r.takeoff_m, " m") + (f" ({r.source.lower()})" if r.source else "")],
                      ["Markup ID", r.markup_id]],
            "locs": locs,
        })
    for m in ([] if result.structures else result.manholes):   # older reader: labels on a plan
        out.append({
            "id": f"M|{m.page}|{m.mh_id}", "type": "structure", "kind": "Manhole", "network": "Manholes",
            "title": m.mh_id, "spec": "Manhole" + (f" · {m.depth:.2f} m deep" if m.depth is not None else ""),
            "qty": "1", "unit": "ea", "review": m.status == "CHECK", "notes": m.notes,
            "tags": ["Aspro"] if m.aspro_required else [],
            "facts": [["Surface level", _fmt(m.surface_level, " m")], ["Invert level", _fmt(m.invert_level, " m")],
                      ["Depth", _fmt(m.depth, " m")], ["Markup ID", m.markup_id]],
            "locs": [{"page": m.page, "pt": [m.x, m.y]}],
        })
    return out


def render(result, sheets: list[dict], file_name: str, show_list: bool = True) -> str:
    payload = {"file": file_name, "pages": result.page_count, "sheets": sheets,
               "items": items(result), "showList": show_list}
    data = json.dumps(payload).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*__PAYLOAD__*/null", data)
