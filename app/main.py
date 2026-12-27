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

from app.components.kpi_cards import (
    bump_anim_token,
    inject_animation_css,
    inject_animation_runtime,
    inject_custom_css,
)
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
    "Explorer": "Configuration Explorer",
    "Detail": "Solution Detail",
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
        <div class="nusa-sb-brand" title="NUSA">
            <div class="nusa-sb-logo">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                    <circle cx="12" cy="5" r="2.5"></circle>
                    <line x1="12" y1="7.5" x2="12" y2="21"></line>
                    <path d="M5 13H2a10 10 0 0 0 20 0h-3"></path>
                    <line x1="8" y1="11" x2="16" y2="11"></line>
                </svg>
            </div>
            <span class="nusa-sb-wordmark">NUSA</span>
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

    _prev_nav_page = st.session_state.get("_nusa_prev_nav_page")
    if _prev_nav_page is not None and _prev_nav_page != page:
        bump_anim_token("nav")
    st.session_state["_nusa_prev_nav_page"] = page

    is_modified = is_active_dataset_modified()
    ds_name = st.session_state.active_dataset_name
    ds_label = f"{ds_name} (Custom)" if is_modified else "Casebook LNC 2027"
    sel_rec = st.session_state.get("selected_config_record")
    sel_txt = sel_rec.config_id if sel_rec is not None else "Otomatis (#1)"
    dot_cls = "nusa-sb-dot-warn" if is_modified else "nusa-sb-dot-ok"
    status_tip = (
        f"Status aktif lintas halaman — Dataset: {ds_label} | Rencana: {sel_txt}"
    )

    st.markdown(
        f"""
        <div class="nusa-sb-status" title="{status_tip}">
            <div class="nusa-sb-status-rows">
                <div class="nusa-sb-status-row">
                    <span class="nusa-sb-status-k">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
                            <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"></path>
                            <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path>
                        </svg>
                        Dataset
                    </span>
                    <span class="nusa-sb-status-v">{ds_label}</span>
                </div>
                <div class="nusa-sb-status-row">
                    <span class="nusa-sb-status-k">
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <polygon points="12 2 2 7 12 12 22 7 12 2"></polygon>
                            <polyline points="2 17 12 22 22 17"></polyline>
                            <polyline points="2 12 12 17 22 12"></polyline>
                        </svg>
                        Rencana
                    </span>
                    <span class="nusa-sb-status-v nusa-sb-status-v-accent">{sel_txt}</span>
                </div>
            </div>
            <div class="nusa-sb-status-compact" aria-hidden="true">
                <span class="nusa-sb-dot {dot_cls}"></span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Bantuan", width="stretch", key="btn_sidebar_help"):
        _show_help_dialog()

    if st.button(
        "Reset to Casebook Baseline",
        width="stretch",
        key="btn_sidebar_reset",
    ):
        reset_to_original_case()
        bump_anim_token("reset")
        st.rerun()

inject_animation_css(page)
NAV_SECTIONS[page]()
inject_animation_runtime(page)
