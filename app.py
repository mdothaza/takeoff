"""Takeoff web app. Start it by double-clicking run.bat."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd
import pymupdf
import streamlit as st

from takeoff.outputs.excel import (COLUMNS, PIPE_COLUMNS, STRUCTURE_COLUMNS, manhole_row, pipe_row,
                                   pipe_totals, structure_row)
from takeoff.pipeline import run_takeoff
from takeoff.demo_drawings import make_sample_drawing_set, make_sample_plan

st.set_page_config(page_title="Takeoff", layout="wide")
st.markdown(
    """
    <style>
    .block-container { padding-top: 4.5rem; }
    .takeoff-banner {
        background: linear-gradient(100deg, #0B1F3A 0%, #17335C 60%, #2A5C9A 100%);
        border-radius: 14px; padding: 1.5rem 1.9rem; margin-bottom: 1.3rem;
        border-bottom: 4px solid #6BB8F2;
    }
    .takeoff-banner h1 { color: #FFFFFF; font-size: 2rem; margin: 0; padding: 0; letter-spacing: 0.01em; }
    .takeoff-banner p { color: #A9D4F7; margin: 0.3rem 0 0 0; font-size: 0.98rem; }
    [data-testid="stMetric"] {
        background: #FFFFFF; border: 1px solid #C5DDF5; border-left: 5px solid #6BB8F2;
        border-radius: 10px; padding: 0.85rem 1.1rem;
        box-shadow: 0 1px 3px rgba(11, 31, 58, 0.06);
    }
    [data-testid="stMetricLabel"] { color: #47658C; }
    [data-testid="stMetricValue"] { color: #0B1F3A; font-weight: 700; }
    .stDownloadButton button {
        background: #0B1F3A; color: #FFFFFF; border: 1px solid #0B1F3A; font-weight: 600;
    }
    .stDownloadButton button:hover { background: #1D6FB8; border-color: #1D6FB8; color: #FFFFFF; }
    .stTabs [data-baseweb="tab"] { font-weight: 600; }
    [data-testid="stSidebar"] h2 { color: #8CC8F5; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.08em; }
    </style>
    <div class="takeoff-banner">
      <h1>Takeoff</h1>
      <p>Sewer and stormwater structure schedules from PDF drawing sets &middot; Prototype</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Plan")
    uploaded = st.file_uploader("Upload a drawing set (PDF)", type="pdf")
    sample = st.radio(
        "Or try a made-up sample", ["Drawing set", "Plan labels"], disabled=uploaded is not None,
        help="Made-up drawings for testing. Upload a real set to replace them.",
    )
    st.header("Rules")
    aspro_depth = st.number_input(
        "Aspro needed when depth is over (m)", min_value=0.0, value=1.5, step=0.1,
        help="Placeholder threshold. Gully-to-manhole connections are flagged regardless.",
    )

if uploaded is not None:
    pdf_bytes, plan_name = uploaded.getvalue(), Path(uploaded.name).stem
elif sample == "Drawing set":
    pdf_bytes, plan_name = make_sample_drawing_set(), "sample_drawing_set"
else:
    pdf_bytes, plan_name = make_sample_plan(), "sample_plan"


@st.cache_data(show_spinner="Reading the drawing...", max_entries=4)
def takeoff(data: bytes, depth: float):
    return run_takeoff(data, aspro_depth=depth)


result = takeoff(pdf_bytes, aspro_depth)

if not result.text_items:
    st.error("No readable text in this PDF. It is probably a scan, which this version cannot read yet.")
    st.stop()


def highlight(row):
    colour = "background-color: #FFE8A3; color: #0B1F3A" if row["Status"] == "CHECK" else ""
    return [colour] * len(row)


def three_dp(table: pd.DataFrame, columns) -> pd.DataFrame:
    for name in columns:
        table[name] = table[name].map(lambda v: "" if pd.isna(v) or v == "" else f"{v:.3f}")
    return table


def downloads(excel: bytes, where: str) -> None:
    left, right = st.columns(2)
    left.download_button(
        "Download Excel schedule", excel, file_name=f"{plan_name}_schedule.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"xlsx-{where}",
    )
    right.download_button(
        "Download marked-up PDF", result.marked_up_pdf, file_name=f"{plan_name}_marked_up.pdf",
        mime="application/pdf", key=f"pdf-{where}",
    )


def show_page(page_number: int, clip=None, pad=(-220, -60, 220, 760)) -> None:
    marked = pymupdf.open(stream=result.marked_up_pdf, filetype="pdf")
    page = marked[page_number - 1]
    if clip is not None:
        clip = pymupdf.Rect(clip) + pad
        clip &= page.rect
        image = page.get_pixmap(dpi=200, clip=clip).tobytes("png")
    else:
        image = page.get_pixmap(dpi=130).tobytes("png")
    marked.close()
    st.image(image, caption=f"Page {page_number}. Green = read OK, orange = needs checking, "
                            "pink line = pipe measured off the plan.")


structures = result.structures

if structures:
    # ---------------------------------------------------------------- long sections
    new_manholes = [s for s in structures if s.kind == "Manhole" and not s.existing]
    aspros = sum(bool(v) for v in result.aspro.values())
    to_check = sum(s.status == "CHECK" for s in structures)
    cols = st.columns(5)
    cols[0].metric("Pages", result.page_count)
    cols[1].metric("Structures", len(structures))
    cols[2].metric("New manholes", len(new_manholes))
    cols[3].metric("Aspros required", aspros)
    cols[4].metric("Rows to check", to_check)

    schedule_tab, pipe_tab, drawing_tab, text_tab = st.tabs(
        ["Structure schedule", "Pipe schedule", "Drawing", "All text found"])

    with schedule_tab:
        st.caption("Read from the long sections on pages "
                   + ", ".join(str(p) for p in result.long_section_pages) + ".")
        if result.markup_pages:
            st.info("As-constructed changes are marked in red on pages "
                    + ", ".join(str(p) for p in result.markup_pages)
                    + ". The schedule uses the design values underneath them.")
        f1, f2, f3 = st.columns([2, 3, 2])
        networks = sorted({s.network for s in structures})
        kinds = sorted({s.kind for s in structures})
        pick_networks = f1.multiselect("Network", networks, default=networks)
        pick_kinds = f2.multiselect("Type", kinds, default=kinds)
        hide_existing = f3.toggle("Hide existing structures", value=False)
        shown = [s for s in structures if s.network in pick_networks and s.kind in pick_kinds
                 and not (hide_existing and s.existing)]
        table = pd.DataFrame([structure_row(s, result.aspro) for s in shown], columns=STRUCTURE_COLUMNS)
        table = three_dp(table, ["Surface level (m)", "Lowest invert (m)", "Depth (m)", "Easting", "Northing"])
        st.dataframe(
            table.style.apply(highlight, axis=1), hide_index=True, width="stretch", height=520,
            column_config={"Description": st.column_config.TextColumn(width="medium"),
                           "Aspro reason": st.column_config.TextColumn(width="medium"),
                           "Notes": st.column_config.TextColumn(width="large")},
        )
        if to_check:
            st.warning(f"{to_check} row(s) need checking against the drawing before this goes to a supplier.")
        downloads(result.structure_excel, "structures")

    with pipe_tab:
        rows = result.pipe_rows
        measured = [r for r in rows if r.measured_m is not None]
        agree = [r for r in measured if r.printed_m is not None and r.status == "OK"]
        c = st.columns(4)
        c[0].metric("Pipes", len(rows))
        c[1].metric("Measured off the plan", len(measured))
        c[2].metric("Agree with printed length", f"{len(agree)} of {sum(r.printed_m is not None for r in measured)}")
        c[3].metric("Pipes to check", sum(r.status == "CHECK" for r in rows))
        if result.plan_scales:
            st.caption("Measured on layout plan sheets: " + "; ".join(
                f"page {pg} ({note})" for pg, note in result.plan_scales.items())
                + ". Takeoff length uses the printed length where the designer gave one.")
        else:
            st.caption("No layout plan could be measured; lengths come from the long sections only.")
        st.subheader("Totals by size")
        st.dataframe(pd.DataFrame(pipe_totals(rows), columns=["Network", "Size", "Takeoff length (m)", "Pipes"]),
                     hide_index=True, width="stretch")
        st.subheader("Every pipe")
        net = st.multiselect("Network ", sorted({r.network for r in rows}),
                             default=sorted({r.network for r in rows}))
        table = pd.DataFrame([pipe_row(r) for r in rows if r.network in net], columns=PIPE_COLUMNS)
        table = three_dp(table, ["Printed length (m)", "Measured length (m)", "Difference (m)", "Takeoff length (m)"])
        table["Measured on page"] = table["Measured on page"].map(lambda v: "" if pd.isna(v) else str(int(v)))
        st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch", height=480,
                     column_config={"Notes": st.column_config.TextColumn(width="large"),
                                    "Not measured because": st.column_config.TextColumn(width="medium")})
        downloads(result.structure_excel, "pipes")

    with drawing_tab:
        measured_pipes = [r for r in result.pipe_rows if r.measured_m is not None]
        labels = (["(whole page)"] + [f"{s.network}: {s.name}" for s in structures]
                  + [f"Pipe {r.a} to {r.b} ({r.measured_m:.2f} m)" for r in measured_pipes])
        a, b = st.columns([3, 1])
        choice = a.selectbox("Jump to structure or measured pipe", labels)
        i = labels.index(choice)
        if i == 0:
            first = (result.plan_pages or result.long_section_pages)[0]
            page_number = b.number_input("Page", min_value=1, max_value=result.page_count, value=first)
            show_page(page_number)
        elif i <= len(structures):
            occ = structures[i - 1].occurrences[0]
            b.metric("Page", occ.page)
            show_page(occ.page, clip=occ.rect)
        else:
            r = measured_pipes[i - 1 - len(structures)]
            xs, ys = [p[0] for p in r.path], [p[1] for p in r.path]
            b.metric("Page", r.measured_page)
            show_page(r.measured_page, clip=(min(xs), min(ys), max(xs), max(ys)), pad=(-60, -60, 60, 60))
else:
    # ---------------------------------------------------------------- plan labels
    manholes = result.manholes
    to_check = sum(mh.status == "CHECK" for mh in manholes)
    aspros = sum(bool(mh.aspro_required) for mh in manholes)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Pages", result.page_count)
    col2.metric("Manholes found", len(manholes))
    col3.metric("Aspros required", aspros)
    col4.metric("Rows to check", to_check)

    schedule_tab, drawing_tab, text_tab = st.tabs(["Schedule", "Drawing", "All text found"])

    with schedule_tab:
        if manholes:
            table = pd.DataFrame([manhole_row(mh) for mh in manholes], columns=COLUMNS)
            table = three_dp(table, COLUMNS[1:5])
            st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch",
                         column_config={"Notes": st.column_config.TextColumn(width="large")})
            if to_check:
                st.warning(f"{to_check} row(s) need checking against the drawing before this goes to a supplier.")
            downloads(result.excel, "labels")
        else:
            st.warning("No long sections or manhole labels found. "
                       "See the 'All text found' tab for what the PDF contains.")

    with drawing_tab:
        page_number = 1
        if result.page_count > 1:
            page_number = st.number_input("Page", min_value=1, max_value=result.page_count, value=1)
        show_page(page_number)

with text_tab:
    st.caption("Every line of text the PDF contains, with its position. "
               "Useful when a real plan is not being read correctly.")
    st.dataframe(
        pd.DataFrame(
            [{"Page": t.page, "Text": t.text, "x": round(t.x0, 1), "y": round(t.y0, 1)} for t in result.text_items]
        ),
        hide_index=True, width="stretch",
    )
