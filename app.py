"""Takeoff web app. Start it by double-clicking run.bat."""
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd
import streamlit as st

from takeoff.demo_drawings import make_sample_drawing_set, make_sample_plan
from takeoff.outputs.excel import (COLUMNS, PIPE_COLUMNS, STRUCTURE_COLUMNS, manhole_row, pipe_row,
                                   pipe_totals, structure_row)
from takeoff.pipeline import run_takeoff
from takeoff.ui import workbench

UI = Path(__file__).parent / "src" / "takeoff" / "ui"

st.set_page_config(page_title="Civil Takeoff", page_icon=":material/architecture:", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(f"<style>{(UI / 'app.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

def icon(svg: str, size: int) -> str:
    """An SVG icon as an <img> (Streamlit strips inline SVG from HTML)."""
    data = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="">'


LOGO = icon("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#0f2a33"
  stroke-width="2" stroke-linejoin="round"><path d="M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20z"/>
  <path d="M9 4v13.5M15 6.5V20"/></svg>""", 28)
LOCK = icon("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#d5e1e5"
  stroke-width="2" stroke-linecap="round"><rect x="5" y="11" width="14" height="10" rx="2"/>
  <path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>""", 17)
FOLDER = icon("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#5f6f77"
  stroke-width="2" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>""", 18)

# ---------------------------------------------------------------- top bar
with st.container(key="topbar"):
    brand, here, upload = st.columns([6, 2, 1.45], vertical_alignment="center")
    brand.html(f"""<div class="brand"><div class="logo">{LOGO}</div>
      <div class="name">Civil <span>Takeoff</span></div><div class="divider"></div>
      <div class="space">Subdivision workspace</div></div>""")
    here.html(f'<div class="local" title="Drawings are read on this computer and never uploaded anywhere.">'
              f'{LOCK}On this computer</div>')
    with upload.popover("Upload PDF", icon=":material/upload:", width="stretch"):
        uploaded = st.file_uploader("Drawing set (PDF)", type="pdf")
        sample = st.radio("Or try a made-up sample", ["Drawing set", "Plan labels"], horizontal=True,
                          disabled=uploaded is not None,
                          help="Made-up drawings for testing. Upload a real set to replace them.")
        st.divider()
        aspro_depth = st.number_input(
            "Aspro needed when depth is over (m)", min_value=0.0, value=1.5, step=0.1,
            help="Placeholder threshold. Gully-to-manhole connections are flagged regardless.")

if uploaded is not None:
    pdf_bytes, file_name = uploaded.getvalue(), uploaded.name
elif sample == "Drawing set":
    pdf_bytes, file_name = make_sample_drawing_set(), "sample_drawing_set.pdf"
else:
    pdf_bytes, file_name = make_sample_plan(), "sample_plan.pdf"
plan_name = Path(file_name).stem


@st.cache_data(show_spinner="Reading the drawing...", max_entries=4)
def takeoff(data: bytes, depth: float):
    return run_takeoff(data, aspro_depth=depth)


@st.cache_data(show_spinner="Preparing the sheets...", max_entries=4)
def sheet_images(data: bytes, sheets: tuple):
    return workbench.render_sheets(data, list(sheets))


result = takeoff(pdf_bytes, aspro_depth)
structures = result.structures

# ---------------------------------------------------------------- project header
info = result.project or {}
title = info.get("name") or (plan_name.replace("_", " ").replace("-", " ").title()
                             if uploaded is not None else "Sample drawing set")
networks = sorted({s.network for s in structures})
meta = [info.get("stage"), " + ".join(networks).capitalize() if networks else
        ("Manhole labels" if result.manholes else ""), info.get("status"),
        "made-up drawing" if uploaded is None else ""]
left, right = st.columns([3, 2], vertical_alignment="bottom")
left.html(f"""<div class="eyebrow">{FOLDER}Current project</div><h1 class="proj">{title}</h1>
  <div class="meta">{' <i>•</i> '.join(m for m in meta if m)}</div>""")
with right:
    view = st.segmented_control(
        "View", ["Drawing", "Takeoff", "Schedule"], default="Takeoff", required=True, key="view",
        label_visibility="collapsed",
        format_func=lambda v: {"Drawing": ":material/description: Drawing", "Takeoff": ":material/straighten: Takeoff",
                               "Schedule": ":material/view_list: Schedule"}[v])

if not result.text_items:
    st.error("No readable text in this PDF. It is probably a scan, which this version cannot read yet.")
    st.stop()
if result.markup_pages:
    st.html('<div class="notice amber">As-constructed changes are drawn in red on sheets '
            + ", ".join(str(p) for p in result.markup_pages)
            + ". The takeoff uses the design values underneath them.</div>")

# ---------------------------------------------------------------- Drawing / Takeoff
if view in ("Drawing", "Takeoff"):
    sheets = sheet_images(pdf_bytes, tuple(workbench.sheets_to_show(result)))
    st.iframe(workbench.render(result, sheets, file_name, show_list=view == "Takeoff"), height=860)
    st.stop()

# ---------------------------------------------------------------- Schedule


def highlight(row):
    colour = "background-color: #FDF2DE; color: #6D4305" if row["Status"] == "CHECK" else ""
    return [colour] * len(row)


def three_dp(table: pd.DataFrame, columns) -> pd.DataFrame:
    for name in columns:
        table[name] = table[name].map(lambda v: "" if pd.isna(v) or v == "" else f"{v:.3f}")
    return table


def downloads(excel: bytes) -> None:
    _, a, b = st.columns([4, 1.3, 1.3])
    a.download_button("Download Excel schedule", excel, file_name=f"{plan_name}_schedule.xlsx",
                      mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                      icon=":material/table_view:", width="stretch")
    b.download_button("Download marked-up PDF", result.marked_up_pdf, file_name=f"{plan_name}_marked_up.pdf",
                      mime="application/pdf", icon=":material/picture_as_pdf:", width="stretch")


def stats(cards: list[tuple[str, object, bool]]) -> None:
    st.html('<div class="stats">' + "".join(
        f'<div class="stat {"review" if warn else ""}"><div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v, warn in cards) + "</div>")


if structures:
    rows = result.pipe_rows
    new_manholes = [s for s in structures if s.kind == "Manhole" and not s.existing]
    order_m = sum(r.takeoff_m or 0 for r in rows if not r.existing)
    review = sum(s.status == "CHECK" for s in structures) + sum(r.status == "CHECK" for r in rows)
    stats([("Structures", len(structures), False), ("New manholes", len(new_manholes), False),
           ("Aspros required", sum(bool(v) for v in result.aspro.values()), False),
           ("Pipes", len(rows), False), ("Pipe to order (m)", f"{order_m:,.1f}", False),
           ("To review", review, review > 0)])
    downloads(result.structure_excel)
    s_tab, p_tab, t_tab, x_tab = st.tabs(["Structures", "Pipes", "Totals by size", "All text found"])

    with s_tab:
        f1, f2, f3 = st.columns([2, 3, 2])
        kinds = sorted({s.kind for s in structures})
        pick_networks = f1.multiselect("Network", networks, default=networks)
        pick_kinds = f2.multiselect("Type", kinds, default=kinds)
        hide_existing = f3.toggle("Hide existing structures", value=False)
        shown = [s for s in structures if s.network in pick_networks and s.kind in pick_kinds
                 and not (hide_existing and s.existing)]
        table = pd.DataFrame([structure_row(s, result.aspro) for s in shown], columns=STRUCTURE_COLUMNS)
        table = three_dp(table, ["Surface level (m)", "Lowest invert (m)", "Depth (m)", "Easting", "Northing"])
        st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch", height=560,
                     column_config={"Description": st.column_config.TextColumn(width="medium"),
                                    "Aspro reason": st.column_config.TextColumn(width="medium"),
                                    "Notes": st.column_config.TextColumn(width="large")})

    with p_tab:
        net = st.multiselect("Network ", sorted({r.network for r in rows}),
                             default=sorted({r.network for r in rows}))
        table = pd.DataFrame([pipe_row(r) for r in rows if r.network in net], columns=PIPE_COLUMNS)
        table = three_dp(table, ["Printed length (m)", "Measured length (m)", "Difference (m)", "Takeoff length (m)"])
        table["Measured on page"] = table["Measured on page"].map(lambda v: "" if pd.isna(v) else str(int(v)))
        st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch", height=560,
                     column_config={"Notes": st.column_config.TextColumn(width="large"),
                                    "Not measured because": st.column_config.TextColumn(width="medium")})
        if result.plan_scales:
            st.caption("Measured on layout plan sheets: " + "; ".join(
                f"sheet {pg} ({note})" for pg, note in result.plan_scales.items())
                + ". Takeoff length uses the printed length where the designer gave one.")

    with t_tab:
        st.dataframe(pd.DataFrame(pipe_totals(rows), columns=["Network", "Size", "Takeoff length (m)", "Pipes"]),
                     hide_index=True, width="stretch")
        st.caption("Pipes drawn greyed out (existing, or not in this stage) are listed on their own line "
                   "and left out of the size totals.")
else:
    manholes = result.manholes
    review = sum(mh.status == "CHECK" for mh in manholes)
    stats([("Sheets", result.page_count, False), ("Manholes found", len(manholes), False),
           ("Aspros required", sum(bool(mh.aspro_required) for mh in manholes), False),
           ("To review", review, review > 0)])
    downloads(result.excel)
    s_tab, x_tab = st.tabs(["Manholes", "All text found"])
    with s_tab:
        if manholes:
            table = three_dp(pd.DataFrame([manhole_row(mh) for mh in manholes], columns=COLUMNS), COLUMNS[1:5])
            st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch",
                         column_config={"Notes": st.column_config.TextColumn(width="large")})
        else:
            st.warning("No long sections or manhole labels found. "
                       "See 'All text found' for what the PDF contains.")

with x_tab:
    st.caption("Every line of text the PDF contains, with its position. "
               "Useful when a real plan is not being read correctly.")
    st.dataframe(pd.DataFrame([{"Page": t.page, "Text": t.text, "x": round(t.x0, 1), "y": round(t.y0, 1)}
                               for t in result.text_items]), hide_index=True, width="stretch")
