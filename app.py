"""Takeoff web app. Start it by double-clicking run.bat."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import pandas as pd
import pymupdf
import streamlit as st

from takeoff.export import COLUMNS, manhole_row
from takeoff.pipeline import run_takeoff
from takeoff.sample import make_sample_plan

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
      <p>Sewer and stormwater manhole schedules from PDF plans &middot; Prototype</p>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.header("Plan")
    uploaded = st.file_uploader("Upload a plan (PDF)", type="pdf")
    use_sample = st.toggle("Use the built-in sample plan", value=uploaded is None, disabled=uploaded is not None)
    st.header("Rules")
    aspro_depth = st.number_input(
        "Aspro needed when depth is over (m)", min_value=0.0, value=1.5, step=0.1,
        help="Placeholder rule. The real Aspro rules still need to be written in.",
    )

if uploaded is not None:
    pdf_bytes, plan_name = uploaded.getvalue(), Path(uploaded.name).stem
elif use_sample:
    pdf_bytes, plan_name = make_sample_plan(), "sample_plan"
else:
    st.info("Upload a plan in the sidebar, or switch on the sample plan.")
    st.stop()

result = run_takeoff(pdf_bytes, aspro_depth=aspro_depth)
manholes = result.manholes

if not result.text_items:
    st.error("No readable text in this PDF. It is probably a scan, which this version cannot read yet.")
    st.stop()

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

        def highlight(row):
            colour = "background-color: #FFE8A3; color: #0B1F3A" if row["Status"] == "CHECK" else ""
            return [colour] * len(row)

        for name in COLUMNS[1:5]:  # levels, depth, offset: 3 decimals, blank when missing
            table[name] = table[name].map(lambda v: "" if pd.isna(v) else f"{v:.3f}")
        st.dataframe(table.style.apply(highlight, axis=1), hide_index=True, width="stretch")
        if to_check:
            st.warning(f"{to_check} row(s) need checking against the drawing before this goes to a supplier.")
        left, right = st.columns(2)
        left.download_button(
            "Download Excel schedule", result.excel, file_name=f"{plan_name}_schedule.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        right.download_button(
            "Download marked-up PDF", result.marked_up_pdf, file_name=f"{plan_name}_marked_up.pdf",
            mime="application/pdf",
        )
    else:
        st.warning("No manhole labels found. See the 'All text found' tab for what the PDF contains.")

with drawing_tab:
    page_number = 1
    if result.page_count > 1:
        page_number = st.number_input("Page", min_value=1, max_value=result.page_count, value=1)
    marked = pymupdf.open(stream=result.marked_up_pdf, filetype="pdf")
    image = marked[page_number - 1].get_pixmap(dpi=130).tobytes("png")
    marked.close()
    st.image(image, caption="Green box = read OK. Orange box = needs checking.")

with text_tab:
    st.caption("Every line of text the PDF contains, with its position. Useful when a real plan is not being read correctly.")
    st.dataframe(
        pd.DataFrame(
            [{"Page": t.page, "Text": t.text, "x": round(t.x0, 1), "y": round(t.y0, 1)} for t in result.text_items]
        ),
        hide_index=True, width="stretch",
    )
