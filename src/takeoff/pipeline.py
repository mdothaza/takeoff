"""Run the whole takeoff: PDF in, manholes + Excel + marked-up PDF out."""
from dataclasses import dataclass, field

import pymupdf

from .measuring.plan_lengths import PipeRow, build_pipe_rows, measure_document
from .outputs.excel import schedule_to_excel, structures_to_excel
from .outputs.pdf_markups import annotate_pdf, annotate_pipes, annotate_structures
from .readers.long_sections import Structure, apply_aspro_rules, markup_count, read_network
from .readers.pdf_text import TextItem, extract_text_items
from .readers.plan_labels import Manhole, parse_manholes
from .readers.title_block import project_info


@dataclass
class TakeoffResult:
    manholes: list[Manhole]
    text_items: list[TextItem]
    page_count: int
    excel: bytes
    marked_up_pdf: bytes
    structures: list[Structure] = field(default_factory=list)
    aspro: dict = field(default_factory=dict)
    structure_excel: bytes = b""
    long_section_pages: list[int] = field(default_factory=list)
    pipe_rows: list[PipeRow] = field(default_factory=list)
    plan_pages: list[int] = field(default_factory=list)
    plan_scales: dict = field(default_factory=dict)
    markup_pages: list[int] = field(default_factory=list)   # red as-constructed values ignored
    plan_points: dict = field(default_factory=dict)    # (network, name) -> [(page, x, y)] on layout plans
    project: dict = field(default_factory=dict)        # name / stage / status from the title blocks


def run_takeoff(pdf_bytes: bytes, aspro_depth: float = 1.5) -> TakeoffResult:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    items = extract_text_items(doc)
    manholes = parse_manholes(items, aspro_depth=aspro_depth)
    structures, pipes = read_network(doc)
    aspro = apply_aspro_rules(structures, aspro_depth)
    long_section_pages = sorted({o.page for s in structures for o in s.occurrences})
    markup_pages = [p for p in long_section_pages if markup_count(doc[p - 1]) >= 5]
    plans, measurements = measure_document(doc, structures, pipes) if structures else ([], [])
    pipe_rows = build_pipe_rows(pipes, measurements, structures)
    annotate_structures(doc, structures, aspro)
    annotate_pipes(doc, pipe_rows)
    result = TakeoffResult(
        manholes=manholes,
        text_items=items,
        page_count=doc.page_count,
        excel=schedule_to_excel(manholes),
        marked_up_pdf=annotate_pdf(doc, manholes),
        structures=structures,
        aspro=aspro,
        structure_excel=structures_to_excel(structures, aspro, pipe_rows) if structures else b"",
        long_section_pages=long_section_pages,
        pipe_rows=pipe_rows,
        plan_pages=sorted({p.page for p in plans}),
        plan_scales={p.page: p.scale_note for p in plans},
        markup_pages=markup_pages,
        plan_points={key: pts for key, pts in _plan_points(plans).items()},
        project=project_info(doc),
    )
    doc.close()
    return result


def _plan_points(plans) -> dict:
    out: dict = {}
    for plan in plans:
        for name, pt in plan.points.items():
            out.setdefault((plan.network, name), []).append((pt.page, round(float(pt.x), 1), round(float(pt.y), 1)))
    return out
