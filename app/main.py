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
    page_title="NUSA | KPNB Network DSS",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.components.kpi_cards import inject_custom_css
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


@st.dialog("Panduan NUSA", width="large")
def _show_help_dialog() -> None:
    st.markdown(
        """
        NUSA membantu perencanaan rute, armada, kecepatan kapal, dan alokasi muatan untuk Konsorsium Pelayaran Nusantara Bahari (KPNB) berdasarkan studi kasus LNC 2027.

        ### Halaman di dashboard

        1. Overview menampilkan rencana rekomendasi #1 dibandingkan operasi baseline (R1 dan R7), lengkap dengan peta 9 pelabuhan, komposisi biaya, armada, dan ringkasan 8 KPI.
        2. Configuration Explorer membandingkan hingga 20 konfigurasi terbaik sesuai tujuan bisnis yang dipilih, serta menyediakan Manual Simulator untuk mencoba kombinasi sendiri.
        3. Solution Detail membedah rencana terpilih dalam 4 tab: peta dan inspeksi rute, jadwal dan armada, struktur biaya dan muatan, serta evaluasi 8 target KPI.
        4. Sensitivity Analysis menguji ketahanan rencana lewat What-If Lab (Fixed Configuration vs Re-optimization) dan 4 uji tekanan utama: perubahan demand, harga BBM, muatan arah balik, serta batas waktu transit.
        5. Input Data mengatur matriks permintaan OD, pelabuhan, armada, spesifikasi kapal, tarif, parameter lingkungan, batasan operasi, dan target KPI. Setiap perubahan langsung dipakai ulang oleh mesin perhitungan.

        ### Catatan perhitungan

        Seluruh rumus biaya, konsumsi bahan bakar, emisi CO₂, utilisasi slot, dan 8 KPI mengikuti Lampiran 2 LNC 2027. Optimasi dijalankan dengan solver HiGHS MILP dan metode Dinkelbach untuk target berbentuk rasio. Posisi pelabuhan di peta diturunkan langsung dari matriks jarak laut Tabel D.2.
        """
    )


with st.sidebar:
    st.markdown(
        """
        <div style="display:flex;align-items:center;gap:12px;padding:4px 0 14px 0;border-bottom:1px solid rgba(220,241,243,0.14);margin-bottom:12px;">
            <div style="width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,#2FB8B7 0%,#22738C 100%);
                        display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="5" r="2.5"></circle>
                    <line x1="12" y1="7.5" x2="12" y2="21"></line>
                    <path d="M5 13H2a10 10 0 0 0 20 0h-3"></path>
                    <line x1="8" y1="11" x2="16" y2="11"></line>
                </svg>
            </div>
            <div>
                <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:20px;font-weight:700;color:#FFFFFF;letter-spacing:0.03em;line-height:1.1;">
                    NUSA
                </div>
                <div style="font-size:12px;color:#83E7DE;line-height:1.2;">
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

    st.markdown("<div style='height: 16px'></div>", unsafe_allow_html=True)

    ds_name = st.session_state.active_dataset_name
    ds_label = f"{ds_name} (Custom)" if is_active_dataset_modified() else "Casebook LNC 2027"
    sel_rec = st.session_state.get("selected_config_record")
    sel_txt = sel_rec.config_id if sel_rec is not None else "Otomatis (#1)"

    st.markdown(
        f"""
        <div style="background:rgba(255,255,255,0.05);border:1px solid rgba(220,241,243,0.12);border-radius:10px;padding:10px 12px;font-size:12px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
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

    st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)
    if st.button("Bantuan & Panduan", width="stretch", key="btn_sidebar_help"):
        _show_help_dialog()

    if st.button(
        "Reset to Casebook Baseline",
        width="stretch",
        help="Kembalikan semua input dan hasil simulasi ke data Casebook LNC 2027.",
    ):
        reset_to_original_case()
        st.rerun()

NAV_SECTIONS[page]()
