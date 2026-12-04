"""Write the manhole schedule to Excel."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..readers.plan_labels import Manhole

# Change these to match the schedule you send suppliers.
COLUMNS = [
    "Manhole ID",
    "Surface level (m)",
    "Invert level (m)",
    "Depth (m)",
    "Offset (m)",
    "Aspro required",
    "Status",
    "Notes",
    "PDF page",
    "Markup ID",
]


def yes_no(value: bool | None) -> str:
    return "" if value is None else ("Yes" if value else "No")


def manhole_row(mh: Manhole) -> list:
    return [
        mh.mh_id,
        mh.surface_level,
        mh.invert_level,
        mh.depth,
        mh.offset,
        yes_no(mh.aspro_required),
        mh.status,
        "; ".join(mh.notes),
        mh.page,
        mh.markup_id,
    ]


def schedule_to_excel(manholes: list[Manhole]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Manhole schedule"
    ws.append(COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B1F3A")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    check_fill = PatternFill("solid", fgColor="FFE699")
    for mh in manholes:
        ws.append(manhole_row(mh))
        if mh.status == "CHECK":
            for cell in ws[ws.max_row]:
                cell.fill = check_fill

    for row in ws.iter_rows(min_row=2, min_col=2, max_col=5):
        for cell in row:
            cell.number_format = "0.000"
    for index, name in enumerate(COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(index)].width = max(14, len(name) + 2)
    ws.column_dimensions[get_column_letter(COLUMNS.index("Notes") + 1)].width = 40
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Structure schedule read from long sections
# ---------------------------------------------------------------------------
STRUCTURE_COLUMNS = [
    "Network",
    "Structure",
    "Type",
    "Description",
    "Lid",
    "Existing / future",
    "Surface level (m)",
    "Invert levels (m)",
    "Lowest invert (m)",
    "Depth (m)",
    "Easting",
    "Northing",
    "Connected to",
    "Aspro required",
    "Aspro reason",
    "Status",
    "Notes",
    "Long-section pages",
    "Markup ID",
]
NUMERIC_3DP = {"Surface level (m)", "Lowest invert (m)", "Depth (m)", "Easting", "Northing"}


def structure_row(s, aspro: dict) -> list:
    reasons = aspro.get(s.key)
    status = "Existing" if s.existing else ("Future" if s.future else "")
    inverts = ", ".join(f"{v:.3f}" for v in sorted(set(s.inverts)))
    return [
        s.network,
        s.name,
        s.kind,
        s.description,
        s.lid,
        status,
        s.surface_level,
        inverts,
        s.lowest_invert,
        s.depth,
        s.easting,
        s.northing,
        ", ".join(sorted(s.connected_to)),
        "" if reasons is None else ("Yes" if reasons else "No"),
        "; ".join(reasons or []),
        s.status,
        "; ".join(s.notes),
        ", ".join(str(p) for p in s.pages),
        s.markup_id,
    ]


def _write_sheet(ws, columns: list[str], rows: list[tuple[list, bool]]) -> None:
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B1F3A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    check_fill = PatternFill("solid", fgColor="FFE699")
    for values, check in rows:
        ws.append(values)
        if check:
            for cell in ws[ws.max_row]:
                cell.fill = check_fill
    for index, name in enumerate(columns, start=1):
        letter = get_column_letter(index)
        ws.column_dimensions[letter].width = max(12, min(len(name) + 2, 22))
        if name in NUMERIC_3DP:
            for (cell,) in ws.iter_rows(min_row=2, min_col=index, max_col=index):
                cell.number_format = "0.000"
    for name, width in (("Description", 34), ("Invert levels (m)", 26), ("Connected to", 24),
                        ("Aspro reason", 34), ("Notes", 40)):
        if name in columns:
            ws.column_dimensions[get_column_letter(columns.index(name) + 1)].width = width
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions


PIPE_COLUMNS = [
    "Network",
    "From",
    "To",
    "Size",
    "Grade",
    "Printed length (m)",
    "Measured length (m)",
    "Difference (m)",
    "Takeoff length (m)",
    "Length source",
    "Measured on page",
    "Status",
    "Notes",
    "Not measured because",
    "Markup ID",
]


def pipe_row(r) -> list:
    return [r.network, r.a, r.b, r.size, r.grade, r.printed_m, r.measured_m, r.difference_m,
            r.takeoff_m, r.source, r.measured_page, r.status, "; ".join(r.notes), r.measure_note,
            r.markup_id if r.measured_m is not None else ""]


def pipe_totals(rows) -> list[list]:
    """Takeoff length per network and size. Pipes drawn greyed out (existing,
    or not in this stage) are left out of the sizes and shown on their own line."""
    totals: dict = {}
    existing: dict = {}
    for r in rows:
        if r.takeoff_m is None:
            continue
        if getattr(r, "existing", False):
            t = existing.setdefault(r.network, [0.0, 0])
        else:
            t = totals.setdefault((r.network, r.size or "(size not read)"), [0.0, 0])
        t[0] += r.takeoff_m
        t[1] += 1
    out = [[n, size, round(m, 3), count] for (n, size), (m, count) in sorted(totals.items())]
    out += [[n, "Existing / not this stage (not in totals above)", round(m, 3), count]
            for n, (m, count) in sorted(existing.items())]
    return out


def structures_to_excel(structures: list, aspro: dict, pipe_rows: list | None = None) -> bytes:
    """Sheets: every structure, the new manholes only, and pipes when available."""
    wb = Workbook()
    all_ws = wb.active
    all_ws.title = "All structures"
    _write_sheet(all_ws, STRUCTURE_COLUMNS,
                 [(structure_row(s, aspro), s.status == "CHECK") for s in structures])

    new_mh = [s for s in structures if s.kind == "Manhole" and not s.existing]
    mh_ws = wb.create_sheet("New manholes")
    _write_sheet(mh_ws, STRUCTURE_COLUMNS,
                 [(structure_row(s, aspro), s.status == "CHECK") for s in new_mh])

    if pipe_rows:
        p_ws = wb.create_sheet("Pipes")
        _write_sheet(p_ws, PIPE_COLUMNS, [(pipe_row(r), r.status == "CHECK") for r in pipe_rows])
        for name in ("Printed length (m)", "Measured length (m)", "Difference (m)", "Takeoff length (m)"):
            i = PIPE_COLUMNS.index(name) + 1
            for (cell,) in p_ws.iter_rows(min_row=2, min_col=i, max_col=i):
                cell.number_format = "0.000"
        p_ws.column_dimensions[get_column_letter(PIPE_COLUMNS.index("Not measured because") + 1)].width = 32
        t_ws = wb.create_sheet("Pipe totals")
        _write_sheet(t_ws, ["Network", "Size", "Takeoff length (m)", "Pipes"],
                     [(row, False) for row in pipe_totals(pipe_rows)])
        for (cell,) in t_ws.iter_rows(min_row=2, min_col=3, max_col=3):
            cell.number_format = "0.000"

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
