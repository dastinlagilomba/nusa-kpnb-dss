"""NUSA — KPNB Shipping Network Decision Support System (Streamlit Entry Point)."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure workspace root and src/ are importable regardless of working directory
ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import streamlit as st

st.set_page_config(
    page_title="NUSA | KPNB Shipping Network DSS",
    page_icon="⚓",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.components.kpi_cards import inject_custom_css, render_nusa_footer
from app.state import (
    init_session_state,
    is_active_dataset_modified,
    reset_to_original_case,
)
from app.views.config_explorer import render_config_explorer
from app.views.input_data import render_input_data
from app.views.overview import render_overview
from app.views.scenarios import render_scenarios
from app.views.solution_detail import render_solution_detail

inject_custom_css()
init_session_state()

NAV_SECTIONS = {
    "Overview": render_overview,
    "Configuration Explorer": render_config_explorer,
    "Solution Detail": render_solution_detail,
    "Sensitivity Analysis": render_scenarios,
    "Input Data": render_input_data,
}

NAV_ALIASES = {
    "Config Explorer": "Configuration Explorer",
    "Sensitivity": "Sensitivity Analysis",
}

# Handle programmatic navigation cleanly before sidebar radio renders
_pending = st.session_state.pop("_pending_nav_page", None)
if _pending in NAV_ALIASES:
    _pending = NAV_ALIASES[_pending]
if _pending in NAV_SECTIONS:
    st.session_state["nav_page"] = _pending
elif "nav_page" not in st.session_state or st.session_state["nav_page"] not in NAV_SECTIONS:
    st.session_state["nav_page"] = "Overview"


@st.dialog("Panduan NUSA — KPNB Network DSS", width="large")
def _show_help_dialog() -> None:
    st.markdown(
        """
        **NUSA** (*Nusantara Shipping Network Analytics*) adalah sistem pendukung keputusan jaringan pelayaran
        untuk **Konsorsium Pelayaran Nusantara Bahari (KPNB)** berdasarkan studi kasus resmi **LNC 2027**.

        #### Alur Penggunaan (5 Halaman)
        1. **Overview (`Ringkasan Jaringan`)** — Langsung menampilkan rencana rekomendasi terbaik #1, perbandingan terhadap baseline saat ini (`R1 + R7`), peta rute 9 pelabuhan, komposisi biaya, armada, dan skor 8 KPI.
        2. **Configuration Explorer** — Membandingkan hingga Top-20 rencana alternatif terbaik berdasarkan tujuan bisnis pilihan (biaya, kontribusi, utilisasi, atau emisi), dilengkapi *Manual Simulator* opsional.
        3. **Solution Detail** — Bedah lengkap rencana terpilih dalam 4 tab: *Overview & Map* (dengan Route Inspector), *Routes & Fleet*, *Financials & Cargo* (termasuk transshipment hub `TSM/BNR/KRT`), dan *KPI Scorecard (8 Target)*.
        4. **Sensitivity Analysis** — Menguji ketahanan rencana terpilih lewat *What-If Lab* (*Fixed Configuration* vs *Re-optimization*) serta *4 Key Casebook Stress Tests* (Demand 85/100/115%, BBM break-even, muatan balik +50%, batas transit 14,5 → 11 hari).
        5. **Input Data** — Mengubah seluruh data permintaan OD, pelabuhan, armada, spesifikasi kapal, biaya, lingkungan, batasan operasional, maupun target KPI; semua kalkulasi dan optimasi otomatis mengikuti data aktif.

        #### Catatan Model & Transparansi
        - Seluruh rumus biaya, bahan bakar, emisi CO₂, utilisasi slot, dan 8 KPI mengikuti **Lampiran 2 LNC 2027** secara eksak.
        - Optimasi menggunakan **HiGHS MILP** dan metode **Dinkelbach** untuk objektif rasio (Cost/TEU, Margin, Utilisasi, Intensitas Emisi).
        - Posisi pelabuhan pada peta diturunkan langsung dari matriks jarak laut **Tabel D.2** (*peta ilustratif*).
        """
    )


with st.sidebar:
    # NUSA Brand Block with Turquoise Anchor Icon
    st.markdown(
        """
        <div style="display:flex;align-items:center;gap:0.65rem;padding:0.2rem 0 0.85rem 0;border-bottom:1px solid rgba(220,241,243,0.14);margin-bottom:0.75rem;">
            <div style="width:38px;height:38px;border-radius:11px;background:linear-gradient(135deg,#2FB8B7 0%,#22738C 100%);
                        display:flex;align-items:center;justify-content:center;flex-shrink:0;box-shadow:0 3px 10px rgba(0,0,0,0.22);">
                <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="5" r="2.5"></circle>
                    <line x1="12" y1="7.5" x2="12" y2="21"></line>
                    <path d="M5 13H2a10 10 0 0 0 20 0h-3"></path>
                    <line x1="8" y1="11" x2="16" y2="11"></line>
                </svg>
            </div>
            <div>
                <div style="font-family:'Barlow Semi Condensed',sans-serif;font-size:1.22rem;font-weight:700;color:#FFFFFF;letter-spacing:0.04em;line-height:1.05;">
                    NUSA
                </div>
                <div style="font-size:0.71rem;color:#83E7DE;letter-spacing:0.01em;">
                    KPNB Network DSS
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Navigation",
        options=list(NAV_SECTIONS.keys()),
        key="nav_page",
        label_visibility="collapsed",
    )

    st.markdown("<div style='height: 1.2rem'></div>", unsafe_allow_html=True)

    # Subtle dark status card
    ds_name = st.session_state.active_dataset_name
    ds_label = f"{ds_name} (Custom)" if is_active_dataset_modified() else "Casebook LNC 2027"
    sel_rec = st.session_state.get("selected_config_record")
    sel_txt = sel_rec.config_id if sel_rec is not None else "Otomatis (#1)"

    st.markdown(
        f"""
        <div style="background:rgba(255,255,255,0.05);border:1px solid rgba(220,241,243,0.12);border-radius:10px;padding:0.65rem 0.75rem;font-size:0.76rem;">
            <div style="display:flex;justify-content:space-between;margin-bottom:0.25rem;">
                <span style="color:#8CAAB8;">Dataset</span>
                <span style="color:#FFFFFF;font-weight:600;">{ds_label}</span>
            </div>
            <div style="display:flex;justify-content:space-between;">
                <span style="color:#8CAAB8;">Rencana</span>
                <span style="color:#83E7DE;font-weight:600;">{sel_txt}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height: 0.65rem'></div>", unsafe_allow_html=True)
    if st.button("Bantuan & Panduan", width="stretch", key="btn_sidebar_help"):
        _show_help_dialog()

    if st.button(
        "Reset to Casebook Baseline",
        width="stretch",
        help="Kembalikan seluruh input dan hasil simulasi ke data resmi Casebook LNC 2027.",
    ):
        reset_to_original_case()
        st.rerun()

NAV_SECTIONS[page]()
render_nusa_footer()
