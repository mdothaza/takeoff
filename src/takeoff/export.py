"""Write the manhole schedule to Excel."""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .model import Manhole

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
