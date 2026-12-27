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

_FAVICON_PATH = ROOT / "app" / "assets" / "brand" / "favicon_64.png"

st.set_page_config(
    page_title="NUSA | KPNB Network DSS",
    page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else "🧭",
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
        '<div class="nusa-sb-brand" title="NUSA">'
        '<div class="nusa-sb-mark" aria-hidden="true">'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="34" height="34" fill="none">'
        '<path d="M19 7H29V19H41V29H29V41H19V29H7V19H19V7Z" stroke="#FFFFFF" stroke-width="4.2" stroke-linejoin="miter" fill="none" opacity="0.24"/>'
        '<path d="M19 7H29V14M41 19V29H34M29 41H19V34M7 29V19H14" stroke="#FFFFFF" stroke-width="4.2" stroke-linecap="square" stroke-linejoin="miter"/>'
        '<path d="M14 14L19 19M34 14L29 19M34 34L29 29M14 34L19 29" stroke="#2FB8B7" stroke-width="4.2" stroke-linecap="square"/>'
        '<rect x="20.5" y="20.5" width="7" height="7" transform="rotate(45 24 24)" fill="#E8BD55"/>'
        '</svg>'
        '</div>'
        '<span class="nusa-sb-wordmark" role="img" aria-label="NUSA">'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 10.5 179.5 43" width="92" height="22" fill="none">'
        '<g fill="#FFFFFF">'
        '<path d="M0 52V12H10.4L26.2 35.8V12H35.6V52H25.4L9.4 27.6V52H0Z"/>'
        '<path d="M47.2 12H57.6V34.1C57.6 39.8 60.6 42.9 65.8 42.9C71.0 42.9 74.0 39.8 74.0 34.1V12H84.4V34.8C84.4 46.0 77.2 52.8 65.8 52.8C54.4 52.8 47.2 46.0 47.2 34.8V12Z"/>'
        '<path d="M95.2 39.0L104.8 37.6C105.7 41.8 108.6 44.3 113.6 44.3C118.2 44.3 120.8 42.5 120.8 39.7C120.8 37.1 118.8 35.8 112.4 34.5L108.2 33.7C100.0 32.1 96.0 28.4 96.0 22.0C96.0 15.1 102.0 11.2 111.9 11.2C121.4 11.2 128.0 15.3 129.4 22.9L120.0 24.4C119.1 20.8 116.4 19.0 111.9 19.0C107.6 19.0 105.3 20.4 105.3 22.8C105.3 25.1 107.2 26.3 112.9 27.4L117.1 28.2C126.1 29.9 130.5 33.5 130.5 40.0C130.5 47.7 123.7 52.8 113.5 52.8C102.6 52.8 96.2 47.4 95.2 39.0Z"/>'
        '<path fill-rule="evenodd" d="M151.6 12H163.0L178.9 52H167.8L164.8 43.9H149.4L146.4 52H135.7L151.6 12ZM152.2 35.6H162.1L157.2 22.0L152.2 35.6Z"/>'
        '</g>'
        '</svg>'
        '</span>'
        '</div>',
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
                    <span class="nusa-sb-status-v nusa-sb-status-v-accent nusa-sb-status-plan">{sel_txt}</span>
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
