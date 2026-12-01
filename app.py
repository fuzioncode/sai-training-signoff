import io
import os
import sqlite3
import base64
from datetime import date, datetime
import streamlit as st
from streamlit_drawable_canvas import st_canvas
from PIL import Image
import qrcode
from fpdf import FPDF
import pypdf
import fitz  # PyMuPDF

st.set_page_config(
    page_title="SAI Owners Training Sign-Off | QTS-SLC",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

DEFAULT_APP_URL = "https://sai-training-signoff.streamlit.app/"
DB_PATH = "sai_training_signoffs.db"
DECK_PDF_PATH = "SAI_Training_QTS-SLC.pdf"

def init_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signoffs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            role_company TEXT,
            sign_date TEXT NOT NULL,
            signature_b64 TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn

conn = init_db()

def save_signoff(full_name: str, role_company: str, sign_date: str, sig_bytes: bytes):
    b64 = base64.b64encode(sig_bytes).decode("utf-8")
    conn.execute(
        "INSERT INTO signoffs (full_name, role_company, sign_date, signature_b64, created_at) VALUES (?, ?, ?, ?, ?)",
        (full_name.strip(), role_company.strip(), sign_date, b64, datetime.now().isoformat())
    )
    conn.commit()

def get_all_signoffs():
    cur = conn.execute("SELECT id, full_name, role_company, sign_date, signature_b64, created_at FROM signoffs ORDER BY id DESC")
    return cur.fetchall()

def delete_signoff(row_id: int):
    conn.execute("DELETE FROM signoffs WHERE id = ?", (row_id,))
    conn.commit()

def delete_all_signoffs():
    conn.execute("DELETE FROM signoffs")
    conn.commit()

def format_date_us(iso_str: str) -> str:
    try:
        dt = datetime.strptime(iso_str, "%Y-%m-%d")
        return dt.strftime("%m/%d/%Y")
    except Exception:
        return iso_str

@st.cache_data(show_spinner=False)
def load_presentation_slides(pdf_path: str):
    if not os.path.exists(pdf_path):
        return [], None
    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    slides = []
    for idx in range(len(doc)):
        page = doc.load_page(idx)
        # Render at 200 DPI (JPEG q=90) so high-res diagrams and schematics are crisp & zoomable on phones
        pix = page.get_pixmap(dpi=200)
        slides.append(pix.tobytes("jpeg", jpg_quality=90))
    doc.close()
    return slides, pdf_bytes

def generate_sai_pdf(attendee_name: str, role_company: str, sign_date_iso: str, cust_sig_b64: str, sai_sig_bytes: bytes = None, sai_date_iso: str = "") -> bytes:
    pdf = FPDF(orientation="P", unit="in", format="Letter")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    pdf.set_margins(0.7, 0.5, 0.7)

    # Draw SAI Wave Logo + Wordmark
    pdf.set_line_width(0.018)
    blue_pts = [(0.75, 0.72), (0.90, 0.52), (1.05, 0.72), (1.20, 0.92), (1.35, 0.72), (1.50, 0.52), (1.65, 0.72), (1.80, 0.92), (1.95, 0.72)]
    orange_pts = [(0.75, 0.72), (0.90, 0.92), (1.05, 0.72), (1.20, 0.52), (1.35, 0.72), (1.50, 0.92), (1.65, 0.72), (1.80, 0.52), (1.95, 0.72)]
    pdf.set_draw_color(30, 78, 121)
    for i in range(len(blue_pts) - 1):
        pdf.line(*blue_pts[i], *blue_pts[i + 1])
    pdf.set_draw_color(217, 130, 43)
    for i in range(len(orange_pts) - 1):
        pdf.line(*orange_pts[i], *orange_pts[i + 1])

    pdf.set_xy(2.02, 0.48)
    pdf.set_font("Helvetica", "B", 34)
    pdf.set_text_color(23, 74, 126)
    pdf.cell(1.1, 0.42, "sai", ln=0)

    # Orange dot above 'i'
    pdf.set_fill_color(230, 138, 30)
    pdf.ellipse(2.69, 0.47, 0.08, 0.08, style="F")

    pdf.set_xy(0.72, 0.92)
    pdf.set_font("Helvetica", "", 13.5)
    pdf.set_text_color(75, 85, 99)
    pdf.cell(4.0, 0.22, "Advanced Power Solutions", ln=1)

    # Title
    pdf.set_text_color(0, 0, 0)
    pdf.set_xy(0.7, 1.25)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(7.1, 0.28, "Owners Training Agenda / Acknowledgement", align="C", ln=1)

    # Customer & SO Line
    pdf.set_xy(0.95, 1.62)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0.82, 0.22, "Customer: ", ln=0)
    pdf.set_font("Helvetica", "U", 11)
    pdf.cell(3.3, 0.22, "QTS Data Centers", ln=0)

    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0.55, 0.22, "S.O.#: ", ln=0)
    pdf.set_font("Helvetica", "U", 11)
    pdf.cell(1.5, 0.22, "221528/221895", ln=1)

    # Scope
    pdf.set_xy(0.7, 1.96)
    pdf.set_font("Helvetica", "U", 11)
    pdf.cell(1.0, 0.2, "Scope:", ln=1)
    pdf.set_xy(0.7, 2.18)
    pdf.set_font("Helvetica", "I", 10.5)
    pdf.multi_cell(7.1, 0.19, "Training to cover operation and maintenance of the switchgear supplied for project, QTS-SLC located at Eagle Mountain, Utah.")

    # Agenda Table
    rows = [
        ("Topic", "Est. Duration", True, False),
        ("", "", False, False),
        ("Quick Overview of the Equipment", "10 min", False, True),
        ("- Equipment Description", "", False, False),
        ("System Elevation", "60 min", False, True),
        ("- Critical Output Distribution Boards (COD) - 221528", "", False, False),
        ("- COD One-line & Device Summary", "", False, False),
        ("- Reserve Tie Boards (RTB) - 221895", "", False, False),
        ("- RTB One-line & Device Summary", "", False, False),
        ("- RTB Sequence", "", False, False),
        ("Major Control Components", "60 min", False, True),
        ("- PQM", "", False, False),
        ("- SPD", "", False, False),
        ("- Gateway", "", False, False),
        ("COD - 120VAC Metering", "30 min", False, True),
        ("COD - Control Power", "30 min", False, True),
        ("RTB - Throwover", "15 min", False, True),
        ("RTB - 24VDC Power", "10 min", False, True),
        ("Safety Protocols", "10 min", False, True),
        ("Maintenance & Troubleshooting", "15 min", False, True),
        ("Equipment field inspections - Q&A", "60 min", False, True),
    ]

    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.01)
    y_cursor = 2.66
    col1_w = 5.55
    col2_w = 1.55
    row_h = 0.215

    for topic, dur, is_header, is_underlined in rows:
        pdf.set_xy(0.7, y_cursor)
        style = "B" if is_header else ("U" if is_underlined else "")
        pdf.set_font("Helvetica", style, 10)
        pdf.cell(col1_w, row_h, f" {topic}" if topic else "", border=1, ln=0)
        pdf.set_font("Helvetica", "B" if is_header else "", 10)
        pdf.cell(col2_w, row_h, f" {dur}" if dur else "", border=1, ln=1)
        y_cursor += row_h

    # Sign-off Block
    y_cursor += 0.16
    pdf.set_xy(0.7, y_cursor)
    pdf.set_font("Helvetica", "", 10.5)
    pdf.cell(7.1, 0.22, "All training as described in the preceding training agenda was completed by:", ln=1)

    display_date = format_date_us(sign_date_iso)

    # Trainer
    y_cursor += 0.28
    pdf.set_xy(0.7, y_cursor)
    pdf.cell(2.0, 0.2, "Trainer", ln=1)
    y_cursor += 0.22
    pdf.set_xy(2.05, y_cursor)
    pdf.cell(2.8, 0.2, "Weston Johnson, MSEE", ln=0)
    pdf.set_xy(5.2, y_cursor)
    pdf.cell(0.45, 0.2, "Date:", ln=0)
    pdf.cell(1.85, 0.2, display_date, border="B", align="C", ln=1)

    # Customer Acknowledgement
    y_cursor += 0.32
    pdf.set_xy(0.7, y_cursor)
    pdf.cell(2.5, 0.2, "Customer Acknowledgement:", ln=1)
    y_cursor += 0.36

    if cust_sig_b64:
        sig_raw = base64.b64decode(cust_sig_b64)
        sig_img = Image.open(io.BytesIO(sig_raw))
        sig_buf = io.BytesIO()
        sig_img.save(sig_buf, format="PNG")
        sig_buf.seek(0)
        pdf.image(sig_buf, x=2.25, y=y_cursor - 0.34, w=2.2, h=0.34)

    pdf.set_xy(2.05, y_cursor)
    pdf.cell(2.75, 0.02, "", border="B", ln=0)
    pdf.set_xy(5.2, y_cursor - 0.16)
    pdf.cell(0.45, 0.2, "Date:", ln=0)
    pdf.cell(1.85, 0.2, display_date, border="B", align="C", ln=1)

    # Printed Name directly below customer signature line
    pdf.set_xy(2.05, y_cursor + 0.04)
    pdf.set_font("Helvetica", "B", 9.5)
    printed_label = f"{attendee_name} ({role_company})" if role_company else attendee_name
    pdf.cell(2.75, 0.18, printed_label, align="C", ln=1)

    # SAI Confirmation
    y_cursor += 0.34
    pdf.set_font("Helvetica", "", 10.5)
    pdf.set_xy(0.7, y_cursor)
    pdf.cell(2.5, 0.2, "SAI Confirmation", ln=1)
    y_cursor += 0.34

    if sai_sig_bytes:
        sai_img = Image.open(io.BytesIO(sai_sig_bytes))
        sai_buf = io.BytesIO()
        sai_img.save(sai_buf, format="PNG")
        sai_buf.seek(0)
        pdf.image(sai_buf, x=2.25, y=y_cursor - 0.32, w=2.2, h=0.32)

    pdf.set_xy(2.05, y_cursor)
    pdf.cell(2.75, 0.02, "", border="B", ln=0)
    pdf.set_xy(5.2, y_cursor - 0.16)
    pdf.cell(0.45, 0.2, "Date:", ln=0)
    sai_disp_date = format_date_us(sai_date_iso) if sai_sig_bytes else ""
    pdf.cell(1.85, 0.2, sai_disp_date, border="B", align="C", ln=1)

    return bytes(pdf.output())

SLIDE_TITLES = [
    "Slide 1: QTS SLC1 DC2 Owner Training 2026 (Cover & Roll QR)",
    "Slide 2: Training Overview",
    "Slide 3: System Overview (COD & Reserve Tie Boards)",
    "Slide 4: Critical Output Distribution Boards (COD) Mechanical",
    "Slide 5: COD Oneline & Device Summary",
    "Slide 6: Reserve Tie Board (RTB) Mechanical",
    "Slide 7: Reserve Tie Board Oneline & Device Summary",
    "Slide 8: Reserve Tie Board Reserve Tie Sequence",
    "Slide 9: Major Control Components (PQM, SPD, Gateway)",
    "Slide 10: COD 120VAC Metering",
    "Slide 11: COD Control Power",
    "Slide 12: RTB Throwover",
    "Slide 13: RTB 24VDC Power",
    "Slide 14: Safety Protocols",
    "Slide 15: Maintenance & Troubleshooting (1) – Annual",
    "Slide 16: Recommended Maintenance & Troubleshooting (2) – 3-Yr / 5-Yr",
    "Slide 17: COD Schematic – Main & Feeders",
    "Slide 18: COD Schematic – Metering & SPD Aux",
    "Slide 19: COD Schematic – 120VAC / 24VDC Power Supply & Gateway",
    "Slide 20: COD Schematic – Gateway RS-485 Topology",
    "Slide 21: RTB Schematic – Tie Breaker & Kirk Key",
    "Slide 22: RTB Schematic – Throwover Control",
    "Slide 23: RTB Schematic – 24VDC Power Supply",
    "Slide 24: RTB Schematic – Low Energy Switch & Aux Contacts",
    "Slide 25: RTB Schematic – Tie-2 Breaker & Kirk Key",
    "Slide 26: RTB Schematic – Tie-2 Throwover Control",
    "Slide 27: RTB Schematic – Tie-2 24VDC & Low Energy Switch"
]

def render_slide_viewer():
    slides, pdf_bytes = load_presentation_slides(DECK_PDF_PATH)
    st.markdown("### 📊 QTS SLC1 DC2 Owner Training Presentation")
    st.caption("Presented by Weston Johnson, MSEE • SAI Advanced Power Solutions • S.O.# 221528/221895")

    if not slides:
        st.warning(f"Presentation file (`{DECK_PDF_PATH}`) not found in the repository root.")
        return

    top_c1, top_c2 = st.columns([1.4, 1])
    with top_c1:
        view_mode = st.radio(
            "View Mode",
            ["Single Slide (Follow Along)", "All Slides (Scroll)"],
            horizontal=True,
            label_visibility="collapsed"
        )
    with top_c2:
        st.download_button(
            label="⬇ Download Full Presentation (PDF)",
            data=pdf_bytes,
            file_name="SAI_Training_QTS-SLC.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True
        )

    total = len(slides)
    if "slide_idx" not in st.session_state:
        st.session_state["slide_idx"] = 0

    if view_mode == "Single Slide (Follow Along)":
        idx = st.session_state["slide_idx"]
        options = [SLIDE_TITLES[i] if i < len(SLIDE_TITLES) else f"Slide {i+1}" for i in range(total)]
        selected_label = st.selectbox(
            "Jump to Slide",
            options,
            index=idx,
            label_visibility="collapsed"
        )
        new_idx = options.index(selected_label)
        if new_idx != idx:
            st.session_state["slide_idx"] = new_idx
            idx = new_idx

        st.image(slides[idx], use_container_width=True)

        nav1, nav2, nav3 = st.columns([1, 1.2, 1])
        with nav1:
            if st.button("⬅ Previous", disabled=(idx == 0), use_container_width=True):
                st.session_state["slide_idx"] = max(0, idx - 1)
                st.rerun()
        with nav2:
            st.markdown(f"<div style='text-align:center; padding-top:0.45rem; font-weight:600;'>Slide {idx + 1} of {total}</div>", unsafe_allow_html=True)
        with nav3:
            if st.button("Next ➡", disabled=(idx == total - 1), use_container_width=True):
                st.session_state["slide_idx"] = min(total - 1, idx + 1)
                st.rerun()
    else:
        for i, img_bytes in enumerate(slides):
            title = SLIDE_TITLES[i] if i < len(SLIDE_TITLES) else f"Slide {i+1}"
            st.markdown(f"**{title}**")
            st.image(img_bytes, use_container_width=True)
            st.divider()

# Query parameter routing (?mode=sign opens mobile attendee view directly)
query_params = st.query_params
default_mode = query_params.get("mode", "presenter")

st.markdown("""
<style>
    .block-container {
        padding-top: 3.5rem !important;
        padding-bottom: 2.5rem !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.8rem;
    }
    .sai-mobile-title {
        font-size: 1.45rem;
        font-weight: 700;
        line-height: 1.25;
        margin-top: 0.25rem;
        margin-bottom: 0.25rem;
    }
</style>
""", unsafe_allow_html=True)

if default_mode == "sign":
    # Hide Streamlit top toolbar on mobile sign-off screen so title never clips
    st.markdown("""
    <style>
        header[data-testid="stHeader"] { display: none !important; }
        .block-container { padding-top: 1.25rem !important; }
    </style>
    """, unsafe_allow_html=True)

    if st.session_state.get("view_slides_mobile"):
        if st.button("⬅ Back to Confirmation / Sign-Off", use_container_width=True):
            st.session_state["view_slides_mobile"] = False
            st.rerun()
        render_slide_viewer()
    else:
        # ==========================================
        # MOBILE ATTENDEE SIGN-OFF SCREEN
        # ==========================================
        st.markdown('<div class="sai-mobile-title">⚡ SAI Advanced Power Solutions</div>', unsafe_allow_html=True)
        st.caption("Owners Training Acknowledgement • QTS Data Centers • S.O.# 221528/221895")

        with st.expander("📋 View Training Agenda Scope (QTS-SLC Eagle Mountain, UT)", expanded=False):
            st.markdown("""
            - **Quick Overview of the Equipment (10 min):** Equipment Description
            - **System Elevation (60 min):** COD (221528) & RTB (221895) One-line, Device Summary & Sequence
            - **Major Control Components (60 min):** PQM, SPD, Gateway
            - **COD - 120VAC Metering (30 min)** & **COD - Control Power (30 min)**
            - **RTB - Throwover (15 min)** & **RTB - 24VDC Power (10 min)**
            - **Safety Protocols (10 min)**, **Maintenance & Troubleshooting (15 min)**, **Field Inspections – Q&A (60 min)**
            """)

        st.info("All training as described in the preceding training agenda was completed by **Trainer: Weston Johnson, MSEE**.")

        if st.session_state.get("submitted_ok"):
            st.success(f"✅ Confirmation: Thank you, **{st.session_state['last_signer']}**! Your signed acknowledgement has been recorded.")
            st.caption("You may now close this browser tab, follow along with the slides below, or sign another attendee.")

            if st.button("📊 View & Follow Along With Presentation Slides", type="primary", use_container_width=True):
                st.session_state["view_slides_mobile"] = True
                st.rerun()

            _, deck_bytes = load_presentation_slides(DECK_PDF_PATH)
            if deck_bytes:
                st.download_button(
                    label="⬇ Download Training Presentation (PDF)",
                    data=deck_bytes,
                    file_name="SAI_Training_QTS-SLC.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )

            if st.button("✍️ Sign Another Attendee", use_container_width=True):
                st.session_state["submitted_ok"] = False
                st.rerun()
        else:
            full_name = st.text_input("Full Printed Name *", placeholder="e.g. Tom Johnson")
            col1, col2 = st.columns(2)
            with col1:
                role_company = st.text_input("Company / Role (Optional)", placeholder="e.g. QTS Critical Ops")
            with col2:
                sign_date = st.date_input("Date *", value=date.today())

            st.markdown("**Customer Acknowledgement Signature *** (Sign with your finger below)")
            canvas_result = st_canvas(
                fill_color="rgba(255, 255, 255, 0)",
                stroke_width=3,
                stroke_color="#0f172a",
                background_color="#f8fafc",
                height=170,
                width=420,
                drawing_mode="freedraw",
                return_image_data=True,
                key="attendee_sig_pad",
            )

            if st.button("Submit Signed Acknowledgement", type="primary", use_container_width=True):
                has_strokes = (
                    canvas_result.json_data is not None
                    and len(canvas_result.json_data.get("objects", [])) > 0
                )
                if not full_name.strip():
                    st.error("Please enter your full printed name.")
                elif not has_strokes or canvas_result.image_data is None:
                    st.error("Please draw your signature in the box above before submitting.")
                else:
                    img = Image.fromarray(canvas_result.image_data.astype("uint8"), "RGBA")
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    save_signoff(full_name, role_company, sign_date.isoformat(), buf.getvalue())
                    st.session_state["submitted_ok"] = True
                    st.session_state["last_signer"] = full_name.strip()
                    st.rerun()

else:
    # ==========================================
    # PRESENTER QR & MOBILE PDF DOWNLOAD DASHBOARD
    # ==========================================
    rows = get_all_signoffs()

    st.title("⚡ SAI Owners Training Sign-Off & PDF Export")
    st.caption("Customer: QTS Data Centers • Project: QTS-SLC (Eagle Mountain, UT) • S.O.# 221528/221895")

    tab_qr, tab_roster, tab_slides, tab_sign_preview = st.tabs([
        "1. Presentation QR Code",
        f"2. Signed Roster & PDF Downloads ({len(rows)})",
        "3. Training Presentation Slides (27)",
        "4. Mobile Sign-Off Preview"
    ])

    with tab_qr:
        c1, c2 = st.columns([1.3, 1])
        with c1:
            st.subheader("Project this QR code on your slide")
            st.write("When attendees scan this QR code with their phones, it opens the mobile signature form directly (`https://sai-training-signoff.streamlit.app/?mode=sign`). After signing, they can view and follow along with all 27 high-res training slides or download `SAI_Training_QTS-SLC.pdf`.")
            app_url = st.text_input(
                "Live Streamlit App URL",
                value=DEFAULT_APP_URL,
                help="Encodes this URL with ?mode=sign into the QR code."
            )
            clean_base = app_url.strip().rstrip("/")
            sign_url = f"{clean_base}/?mode=sign"
            st.markdown("**Attendee Scan Link (Encoded in QR):**")
            st.code(sign_url, language="text")
            st.markdown("**Your Admin Link (Open on your phone to download PDFs):**")
            st.code(f"{clean_base}/", language="text")

            col_m1, col_m2 = st.columns(2)
            col_m1.metric("Signed Attendees", len(rows))
            if col_m2.button("🔄 Refresh Roster", use_container_width=True):
                st.rerun()

        with c2:
            qr = qrcode.QRCode(version=1, box_size=10, border=3)
            qr.add_data(sign_url)
            qr.make(fit=True)
            qr_img = qr.make_image(fill_color="#0f172a", back_color="white").convert("RGB")
            qr_buf = io.BytesIO()
            qr_img.save(qr_buf, format="PNG")
            st.image(qr_buf.getvalue(), caption=f"Scan to open {sign_url}", width=290)

    with tab_roster:
        hdr_col1, hdr_col2, hdr_col3 = st.columns([2.5, 1, 1])
        with hdr_col1:
            st.subheader(f"Signed Training Documents ({len(rows)})")
        with hdr_col2:
            if st.button("🔄 Refresh List", use_container_width=True):
                st.rerun()
        with hdr_col3:
            if rows and st.button("🗑️ Clear All", use_container_width=True):
                st.session_state["confirm_clear_all"] = True

        if st.session_state.get("confirm_clear_all"):
            st.warning(f"Are you sure you want to permanently delete all {len(rows)} signed documents?")
            conf_c1, conf_c2, _ = st.columns([1, 1, 2])
            with conf_c1:
                if st.button("Yes, Delete All", type="primary", use_container_width=True):
                    delete_all_signoffs()
                    st.session_state["confirm_clear_all"] = False
                    st.rerun()
            with conf_c2:
                if st.button("Cancel", use_container_width=True):
                    st.session_state["confirm_clear_all"] = False
                    st.rerun()

        with st.expander("✍️ Optional: Add SAI Confirmation Signature (Stamps onto exported PDFs)", expanded=False):
            sai_date = st.date_input("SAI Confirmation Date", value=date.today(), key="sai_date_input")
            sai_pad = st_canvas(
                fill_color="rgba(255, 255, 255, 0)",
                stroke_width=2.5,
                stroke_color="#0f172a",
                background_color="#f8fafc",
                height=110,
                width=360,
                drawing_mode="freedraw",
                return_image_data=True,
                key="sai_confirm_pad"
            )
            sai_sig_bytes = None
            if (
                sai_pad.json_data is not None
                and len(sai_pad.json_data.get("objects", [])) > 0
                and sai_pad.image_data is not None
            ):
                s_img = Image.fromarray(sai_pad.image_data.astype("uint8"), "RGBA")
                s_buf = io.BytesIO()
                s_img.save(s_buf, format="PNG")
                sai_sig_bytes = s_buf.getvalue()

        if not rows:
            st.info("No attendees have signed yet. Once someone scans the QR code and submits their signature, they will appear right here.")
        else:
            for row_id, full_name, role_company, sign_date, sig_b64, created_at in rows:
                safe_fname = "".join(c if c.isalnum() else "_" for c in full_name)
                pdf_filename = f"SAI_Training_{safe_fname}_QTS-SLC.pdf"
                with st.container(border=True):
                    col_info, col_sig, col_dl, col_del = st.columns([2.2, 1.5, 1.8, 0.6])
                    with col_info:
                        st.markdown(f"**📄 {pdf_filename}**")
                        st.caption(f"{full_name}{f' ({role_company})' if role_company else ''} • Signed: {format_date_us(sign_date)}")
                    with col_sig:
                        st.image(base64.b64decode(sig_b64), width=140)
                    with col_dl:
                        pdf_bytes = generate_sai_pdf(
                            attendee_name=full_name,
                            role_company=role_company or "",
                            sign_date_iso=sign_date,
                            cust_sig_b64=sig_b64,
                            sai_sig_bytes=sai_sig_bytes,
                            sai_date_iso=sai_date.isoformat()
                        )
                        st.download_button(
                            label="⬇ Download PDF",
                            data=pdf_bytes,
                            file_name=pdf_filename,
                            mime="application/pdf",
                            key=f"dl_{row_id}",
                            type="primary",
                            use_container_width=True
                        )
                    with col_del:
                        if st.button("🗑️", key=f"del_{row_id}", help=f"Delete {pdf_filename}"):
                            delete_signoff(row_id)
                            st.rerun()

    with tab_slides:
        render_slide_viewer()

    with tab_sign_preview:
        st.info("Attendees who scan the QR code (`https://sai-training-signoff.streamlit.app/?mode=sign`) see only the mobile sign-off page without the presenter tabs.")
        if st.button("Open Mobile Sign-Off View Now"):
            st.query_params["mode"] = "sign"
            st.rerun()
