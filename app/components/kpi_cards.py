"""NUSA Design System — Ocean Palette (#0F2C40 -> #DCF1F3), Plus Jakarta Sans + Inter Typography & Custom UI Components."""

from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from app.components.formatting import (
    fmt_co2,
    fmt_ei,
    fmt_id_num,
    fmt_pct,
    fmt_rp_b,
    fmt_rp_m,
    fmt_rp_per_teu,
)
from kpnb.kpi_calculator import NetworkEvaluation

# NUSA Official Ocean Palette (from user palette attachment)
NIGHT_TEAL = "#0F2C40"
PEACOCK = "#22738C"
TURQUOISE = "#2FB8B7"
SEAFOAM = "#83E7DE"
ICE = "#DCF1F3"
CANVAS_BG = "#F6FAFB"
BORDER_COLOR = "#DCE7EC"
TEXT_PRIMARY = "#0F2C40"
TEXT_MUTED = "#5C7384"

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    /* =====================================================================
       NUSA UNIFIED DESIGN TOKENS
       Single 8px macro / 4px micro spacing scale (Apple HIG + M3 + Fluent 2
       + IBM Carbon + Atlassian + Ant Design — zero conflicting scales)
       ===================================================================== */
    :root {
        --sp-1: 4px;
        --sp-2: 8px;
        --sp-3: 12px;
        --sp-4: 16px;
        --sp-5: 20px;
        --sp-6: 24px;
        --sp-8: 32px;

        --rad-sm: 8px;
        --rad-md: 12px;
        --rad-pill: 999px;
        --ctrl-h: 38px;

        --nusa-night: #0F2C40;
        --nusa-peacock: #22738C;
        --nusa-turquoise: #2FB8B7;
        --nusa-seafoam: #83E7DE;
        --nusa-ice: #DCF1F3;
        --nusa-canvas: #F6FAFB;
        --nusa-surface: #FFFFFF;
        --nusa-border: #DCE7EC;

        /* WCAG 2.1 AA verified text ramp on #FFFFFF (>= 4.5:1) */
        --text-primary: #0F2C40;     /* 14.5:1 AAA */
        --text-secondary: #334E60;   /*  8.3:1 AAA */
        --text-muted: #4E6778;       /*  5.9:1 AA+ */
    }

    /* Global NUSA Typography — Plus Jakarta Sans primary, Inter secondary */
    html, body, [class*="css"], .stApp {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: var(--text-primary);
    }
    p, li, td, th, .nusa-subtitle, .nusa-kpi-sub, .kpi-meta, .dss-context-sub, .nusa-footer {
        font-family: 'Inter', 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .stApp {
        background-color: var(--nusa-canvas);
    }
    .block-container {
        padding-top: var(--sp-5);
        padding-bottom: var(--sp-8);
        padding-left: var(--sp-6);
        padding-right: var(--sp-6);
        max-width: 1440px;
    }

    /* IBM Carbon Productive heading scale snapped to 4px line-height rhythm */
    h1, h2, h3, h4, h5,
    .nusa-title, .nusa-kpi-num, .nusa-hero-num,
    div[data-testid="stMetricValue"] {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        font-variant-numeric: tabular-nums;
    }
    .stMarkdown h2 {
        font-size: 1.25rem !important;   /* 20px */
        line-height: 1.75rem !important; /* 28px */
        font-weight: 700 !important;
        color: var(--text-primary) !important;
        margin: var(--sp-2) 0 var(--sp-2) 0 !important;
    }
    .stMarkdown h3 {
        font-size: 1rem !important;      /* 16px */
        line-height: 1.5rem !important;  /* 24px */
        font-weight: 700 !important;
        color: var(--text-primary) !important;
        margin: var(--sp-3) 0 var(--sp-2) 0 !important;
    }

    /* Apple HIG Keyboard Accessibility — crisp focus rings & consistent hit height */
    button:focus-visible,
    input:focus-visible,
    select:focus-visible,
    textarea:focus-visible,
    [role="tab"]:focus-visible,
    [role="radio"]:focus-visible {
        outline: 2px solid var(--nusa-peacock) !important;
        outline-offset: 2px !important;
    }
    .stButton button,
    .stDownloadButton button {
        min-height: var(--ctrl-h) !important;
        padding: var(--sp-2) var(--sp-3) !important;
        border-radius: var(--rad-sm) !important;
        font-size: 0.84rem !important;
        line-height: 1.25rem !important;
    }

    /* Material Design 3 Window Size Class Responsive Adaptation */
    @media (max-width: 1199px) {
        .block-container {
            padding-left: var(--sp-4);
            padding-right: var(--sp-4);
        }
        .nusa-dark-subgrid-4 {
            grid-template-columns: repeat(2, 1fr) !important;
        }
    }
    @media (max-width: 839px) {
        .nusa-dark-subgrid,
        .nusa-dark-subgrid-4 {
            grid-template-columns: 1fr !important;
        }
        .nusa-stat-strip {
            grid-template-columns: repeat(2, 1fr) !important;
        }
    }

    /* Dark Night Teal Sidebar (#0F2C40) — roomier 256px for zero clipping */
    section[data-testid="stSidebar"] {
        background-color: var(--nusa-night) !important;
        border-right: 1px solid #1B3E57;
        min-width: 256px !important;
        max-width: 268px !important;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: var(--sp-4);
        padding-left: var(--sp-3);
        padding-right: var(--sp-3);
    }
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] span,
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] div {
        color: #CBE0E8;
    }

    /* =====================================================================
       NUSA SIDEBAR NAVIGATION (Supports BOTH Streamlit 1.51+ React Aria
       AND legacy BaseWeb st.radio — uniform 100% width + single-line labels!)
       ===================================================================== */
    section[data-testid="stSidebar"] div[data-testid="stRadio"],
    section[data-testid="stSidebar"] div[data-testid="stRadio"] > div,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"],
    section[data-testid="stSidebar"] div[role="radiogroup"] {
        width: 100% !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: stretch !important;
        gap: 0.28rem;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div {
        width: 100% !important;
    }

    /* Hide native white radio circles in BOTH React Aria (1.51+) & BaseWeb (<=1.50) without touching labels */
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-of-type,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-of-type {
        display: none !important;
    }

    /* Nav item tile styling — uniform 100% width across all 5 items */
    section[data-testid="stSidebar"] [data-testid="stRadioOption"],
    section[data-testid="stSidebar"] label[data-baseweb="radio"] {
        display: flex !important;
        align-items: center !important;
        gap: 0.56rem !important;
        width: 100% !important;
        min-width: 100% !important;
        box-sizing: border-box !important;
        background: transparent;
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 0.54rem 0.72rem !important;
        margin: 0 !important;
        cursor: pointer;
        transition: all 0.16s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:last-of-type {
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        gap: 0.56rem !important;
        min-width: 0;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
        background: rgba(47, 184, 183, 0.13) !important;
        border-color: rgba(131, 231, 222, 0.22) !important;
    }

    /* Active selected NUSA nav tile */
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"],
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:checked),
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
        background: linear-gradient(90deg, #1B4F66 0%, #163F54 100%) !important;
        border: 1px solid #2FB8B7 !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.22);
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p,
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:checked) p,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p {
        color: #FFFFFF !important;
        font-weight: 650 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] p,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] p {
        font-size: 0.83rem !important;
        font-weight: 500 !important;
        color: #AFC8D4 !important;
        margin: 0 !important;
        white-space: nowrap !important;
        line-height: 1.25 !important;
    }

    /* Crisp NUSA SVG icons before each of the 5 nav items */
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]::before {
        content: "";
        display: inline-block;
        width: 17px;
        height: 17px;
        flex-shrink: 0;
        background-repeat: no-repeat;
        background-position: center;
        background-size: 16px 16px;
        opacity: 0.82;
        margin-right: 0.14rem;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] > div::before,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked)::before {
        opacity: 1.0;
    }

    /* 1. Overview — 4-square grid icon */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(1)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='14' width='7' height='7' rx='1'/%3E%3Crect x='3' y='14' width='7' height='7' rx='1'/%3E%3C/svg%3E");
    }
    /* 2. Configuration Explorer — network/nodes icon */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(2)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='18' cy='5' r='3'/%3E%3Ccircle cx='6' cy='12' r='3'/%3E%3Ccircle cx='18' cy='19' r='3'/%3E%3Cline x1='8.59' y1='13.51' x2='15.42' y2='17.49'/%3E%3Cline x1='15.41' y1='6.51' x2='8.59' y2='10.49'/%3E%3C/svg%3E");
    }
    /* 3. Solution Detail — document/inspect icon */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(3)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/%3E%3Cpolyline points='14 2 14 8 20 8'/%3E%3Cline x1='16' y1='13' x2='8' y2='13'/%3E%3Cline x1='16' y1='17' x2='8' y2='17'/%3E%3C/svg%3E");
    }
    /* 4. Sensitivity Analysis — sliders icon */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(4)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cline x1='4' y1='21' x2='4' y2='14'/%3E%3Cline x1='4' y1='10' x2='4' y2='3'/%3E%3Cline x1='12' y1='21' x2='12' y2='12'/%3E%3Cline x1='12' y1='8' x2='12' y2='3'/%3E%3Cline x1='20' y1='21' x2='20' y2='16'/%3E%3Cline x1='20' y1='12' x2='20' y2='3'/%3E%3Cline x1='1' y1='14' x2='7' y2='14'/%3E%3Cline x1='9' y1='8' x2='15' y2='8'/%3E%3Cline x1='17' y1='16' x2='23' y2='16'/%3E%3C/svg%3E");
    }
    /* 5. Input Data — database icon + crisp full-width visual separator above it */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5),
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5) {
        margin-top: 0.72rem !important;
        position: relative;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5)::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5)::after {
        content: "";
        position: absolute;
        top: -0.42rem;
        left: 0;
        right: 0;
        height: 1px;
        background: rgba(220, 241, 243, 0.14);
        pointer-events: none;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cellipse cx='12' cy='5' rx='9' ry='3'/%3E%3Cpath d='M21 12c0 1.66-4 3-9 3s-9-1.34-9-3'/%3E%3Cpath d='M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5'/%3E%3C/svg%3E");
    }

    /* Main-Canvas Primary & Secondary Buttons — Night Teal (#0F2C40) */
    .stButton button[kind="primary"],
    .stDownloadButton button[kind="primary"] {
        background-color: #0F2C40 !important;
        color: #FFFFFF !important;
        border: 1px solid #0F2C40 !important;
        border-radius: 9px !important;
        font-weight: 600 !important;
    }
    .stButton button[kind="primary"]:hover,
    .stDownloadButton button[kind="primary"]:hover {
        background-color: #22738C !important;
        border-color: #22738C !important;
    }
    .stButton button[kind="secondary"],
    .stDownloadButton button[kind="secondary"] {
        background-color: #FFFFFF !important;
        color: #0F2C40 !important;
        border: 1px solid #CEDEE5 !important;
        border-radius: 9px !important;
        font-weight: 500 !important;
    }
    .stButton button[kind="secondary"]:hover,
    .stDownloadButton button[kind="secondary"]:hover {
        border-color: #22738C !important;
        background-color: #F1F9FA !important;
    }

    /* Sidebar Buttons (Bantuan & Reset — higher specificity & descendant selector for tooltip-wrapped buttons!) */
    section[data-testid="stSidebar"] .stButton button,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"] {
        background: rgba(255, 255, 255, 0.07) !important;
        color: #DCF1F3 !important;
        border: 1px solid rgba(220, 241, 243, 0.20) !important;
        border-radius: 9px !important;
        font-size: 0.80rem !important;
        font-weight: 500 !important;
        white-space: nowrap !important;
    }
    section[data-testid="stSidebar"] .stButton button p,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"] p {
        color: #DCF1F3 !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"]:hover {
        background: rgba(47, 184, 183, 0.22) !important;
        border-color: #2FB8B7 !important;
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover p {
        color: #FFFFFF !important;
    }

    /* Clean White Bordered Cards */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #FFFFFF;
        border: 1px solid #DCE7EC !important;
        border-radius: 14px !important;
        box-shadow: 0 1px 3px rgba(15, 44, 64, 0.04);
    }

    /* Tabs styled like NUSA numbered pill tabs */
    div[data-baseweb="tab-list"] {
        gap: 0.35rem;
        border-bottom: 1px solid #DCE7EC;
        padding-bottom: 0.1rem;
    }
    button[data-baseweb="tab"] {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        font-size: 0.90rem !important;
        font-weight: 500 !important;
        color: #5C7384 !important;
        padding: 0.45rem 0.9rem !important;
        border-radius: 8px 8px 0 0 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #0F2C40 !important;
        font-weight: 700 !important;
        border-bottom: 2.5px solid #2FB8B7 !important;
    }

    /* Native Metric Cards */
    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #DCE7EC;
        border-radius: 12px;
        padding: 0.7rem 0.9rem;
        box-shadow: 0 1px 2px rgba(15, 44, 64, 0.03);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.76rem !important;
        color: #5C7384 !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.38rem !important;
        color: #0F2C40 !important;
        font-weight: 700 !important;
    }

    /* Top Header Breadcrumb & Page Title */
    .nusa-header-wrap {
        padding-bottom: 0.65rem;
        margin-bottom: 0.75rem;
        border-bottom: 1px solid #DCE7EC;
    }
    .nusa-breadcrumb {
        font-size: 0.74rem;
        color: #4E6778;
        font-weight: 500;
        letter-spacing: 0.01em;
    }
    .nusa-breadcrumb b { color: #22738C; }
    .nusa-title {
        font-size: 1.62rem;
        font-weight: 700;
        color: #0F2C40;
        letter-spacing: -0.015em;
        line-height: 1.18;
        margin: 0.1rem 0 0 0;
    }
    .nusa-subtitle {
        font-size: 0.86rem;
        color: #5C7384;
        margin: 0.18rem 0 0 0;
    }
    .nusa-dataset-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background: #FFFFFF;
        border: 1px solid #DCE7EC;
        border-radius: 999px;
        padding: 0.34rem 0.8rem;
        font-size: 0.78rem;
        color: #0F2C40;
        font-weight: 500;
        white-space: nowrap;
    }
    .nusa-dataset-pill .dot-ok {
        width: 8px; height: 8px; border-radius: 50%; background: #2FB8B7; display: inline-block;
    }
    .nusa-dataset-pill .dot-mod {
        width: 8px; height: 8px; border-radius: 50%; background: #D97706; display: inline-block;
    }

    /* NUSA Hero & Visual KPI Track Cards */
    .nusa-card {
        background: #FFFFFF;
        border: 1px solid #DCE7EC;
        border-radius: 14px;
        padding: 0.95rem 1.05rem;
        box-shadow: 0 1px 3px rgba(15, 44, 64, 0.04);
        height: 100%;
    }
    .nusa-card-top-pass { border-top: 3px solid #10B981; }
    .nusa-card-top-warn { border-top: 3px solid #D97706; }
    .nusa-card-top-fail { border-top: 3px solid #DC2626; }
    .nusa-card-top-teal { border-top: 3px solid #2FB8B7; }

    .nusa-eyebrow {
        font-size: 0.71rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #22738C;
    }
    .nusa-hero-num {
        font-size: 2.35rem;
        font-weight: 700;
        color: #0F2C40;
        line-height: 1.05;
        letter-spacing: -0.02em;
    }
    .nusa-hero-unit {
        font-size: 0.92rem;
        font-weight: 500;
        color: #5C7384;
        margin-left: 0.25rem;
    }
    .nusa-kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #5C7384;
    }
    .nusa-kpi-num {
        font-size: 1.55rem;
        font-weight: 700;
        color: #0F2C40;
        line-height: 1.12;
        margin: 0.2rem 0 0.08rem 0;
    }
    .nusa-kpi-sub {
        font-size: 0.74rem;
        color: #4E6778;
    }

    /* Visual progress track with target marker & baseline dot */
    .nusa-track-wrap {
        position: relative;
        height: 14px;
        margin: 0.55rem 0 0.4rem 0;
        display: flex;
        align-items: center;
    }
    .nusa-track-bg {
        width: 100%;
        height: 6px;
        background: #E6F0F3;
        border-radius: 999px;
        position: relative;
        overflow: visible;
    }
    .nusa-track-fill {
        height: 6px;
        border-radius: 999px;
        position: absolute;
        left: 0;
        top: 0;
    }
    .nusa-track-target {
        position: absolute;
        top: -4px;
        width: 2px;
        height: 14px;
        background: #0F2C40;
        border-radius: 2px;
    }
    .nusa-track-base {
        position: absolute;
        top: -2px;
        width: 10px;
        height: 10px;
        border-radius: 50%;
        background: #FFFFFF;
        border: 2px solid #94A3B8;
        transform: translateX(-50%);
    }

    /* Semantic Pills */
    .nusa-pill {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.71rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }
    .nusa-pill-pass { background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }
    .nusa-pill-fail { background: #FEF2F2; color: #B91C1C; border: 1px solid #FECACA; }
    .nusa-pill-warn { background: #FFFBEB; color: #B45309; border: 1px solid #FDE68A; }
    .nusa-pill-ice  { background: #DCF1F3; color: #0F2C40; border: 1px solid #B7DFE4; }
    .nusa-pill-dark { background: #0F2C40; color: #FFFFFF; }
    .nusa-pill-gray { background: #F1F5F9; color: #475569; border: 1px solid #E2E8F0; }

    /* Port sequence chips */
    .nusa-port-chip {
        display: inline-block;
        padding: 2px 7px;
        border-radius: 5px;
        font-size: 0.72rem;
        font-weight: 700;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        background: #EEF5F7;
        color: #0F2C40;
        margin-right: 2px;
    }
    .nusa-port-hub {
        background: #0F2C40;
        color: #FFFFFF;
    }
    .nusa-arrow { color: #94A3B8; font-size: 0.72rem; margin: 0 2px; }

    /* Dark Night Teal Executive Takeaway Banner (Screen 01 & 09) */
    .nusa-dark-banner {
        background: linear-gradient(135deg, #0F2C40 0%, #164059 65%, #1D556E 100%);
        color: #FFFFFF;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
        box-shadow: 0 4px 14px rgba(15, 44, 64, 0.14);
    }
    .nusa-dark-banner .eyebrow {
        font-size: 0.78rem;
        font-weight: 700;
        color: #83E7DE;
        letter-spacing: 0.03em;
        margin-bottom: 0.35rem;
    }
    .nusa-dark-banner .body-txt {
        font-size: 0.90rem;
        color: #E2F1F5;
        line-height: 1.5;
        margin-bottom: 0.85rem;
    }
    .nusa-dark-subgrid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 0.65rem;
    }
    .nusa-dark-subgrid-4 {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 0.65rem;
    }
    .nusa-dark-subtile {
        background: rgba(255, 255, 255, 0.08);
        border: 1px solid rgba(131, 231, 222, 0.18);
        border-radius: 10px;
        padding: 0.65rem 0.8rem;
    }
    .nusa-dark-subtile .lbl { font-size: 0.72rem; color: #9BC4D2; font-weight: 600; }
    .nusa-dark-subtile .val {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: 1.2rem; font-weight: 700; color: #FFFFFF; margin-top: 0.1rem;
    }
    .nusa-dark-subtile .sub { font-size: 0.72rem; color: #83E7DE; margin-top: 0.05rem; }

    /* Circular 8/8 KPI Ring */
    .nusa-ring-wrap {
        display: flex; align-items: center; gap: 0.85rem;
        background: #F4FBF9; border: 1px solid #C6EFE0; border-radius: 12px;
        padding: 0.65rem 0.9rem; margin-bottom: 0.65rem;
    }
    .nusa-ring-wrap-fail {
        background: #FEF6F6; border-color: #FECACA;
    }
    .nusa-ring {
        width: 48px; height: 48px; border-radius: 50%;
        border: 4px solid #10B981;
        display: flex; align-items: center; justify-content: center;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-weight: 700; font-size: 1.02rem; color: #047857;
        flex-shrink: 0; background: #FFFFFF;
    }
    .nusa-ring-fail { border-color: #DC2626; color: #B91C1C; }

    /* Highlight Winner Strip */
    .dss-highlight-bar {
        background: #FFFFFF;
        border: 1px solid #DCE7EC;
        border-left: 4px solid #2FB8B7;
        border-radius: 12px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.85rem;
        font-size: 0.89rem;
        color: #0F2C40;
    }
    .dss-highlight-bar strong { color: #0F2C40; }

    /* Legacy compatibility classes */
    .dss-context-card {
        background: #FFFFFF;
        border: 1px solid #DCE7EC;
        border-radius: 12px;
        padding: 0.75rem 0.95rem;
        height: 100%;
    }
    .dss-context-label {
        font-size: 0.71rem; font-weight: 600; text-transform: uppercase;
        letter-spacing: 0.04em; color: #5C7384; margin-bottom: 0.2rem;
    }
    .dss-context-value {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: 1.08rem; font-weight: 700; color: #0F2C40; line-height: 1.25;
    }
    .dss-context-sub { font-size: 0.75rem; color: #4E6778; margin-top: 0.15rem; }

    .fin-card {
        background: #FFFFFF; border: 1px solid #DCE7EC; border-radius: 12px;
        padding: 0.8rem 0.95rem; box-shadow: 0 1px 2px rgba(15, 44, 64, 0.03); height: 100%;
    }
    .fin-label { font-size: 0.73rem; font-weight: 600; color: #5C7384; text-transform: uppercase; letter-spacing: 0.03em; }
    .fin-num {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: 1.38rem; font-weight: 700; color: #0F2C40; margin: 0.18rem 0 0.1rem 0;
    }
    .fin-delta-pos { font-size: 0.76rem; color: #047857; font-weight: 600; }
    .fin-delta-neg { font-size: 0.76rem; color: #B91C1C; font-weight: 600; }
    .fin-delta-neu { font-size: 0.76rem; color: #4E6778; font-weight: 400; }

    .kpi-card {
        border-radius: 12px; padding: 0.85rem 0.95rem; border: 1px solid #DCE7EC;
        background: #FFFFFF; box-shadow: 0 1px 2px rgba(15, 44, 64, 0.04);
        min-height: 112px; margin-bottom: 0.6rem;
    }
    .kpi-card-pass { border-top: 3px solid #10B981; }
    .kpi-card-fail { border-top: 3px solid #DC2626; }
    .kpi-card-gray { border-top: 3px solid #CBD5E1; }
    .kpi-title { font-size: 0.75rem; font-weight: 600; color: #5C7384; }
    .kpi-value {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: 1.45rem; font-weight: 700; color: #0F2C40; margin: 0.2rem 0 0.12rem 0;
    }
    .kpi-meta { font-size: 0.75rem; color: #4E6778; }
    .badge {
        display: inline-block; padding: 2px 8px; border-radius: 999px;
        font-size: 0.68rem; font-weight: 600; float: right;
    }
    .badge-pass { background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; }
    .badge-fail { background: #FEF2F2; color: #B91C1C; border: 1px solid #FECACA; }
    .badge-gray { background: #F1F5F9; color: #475569; border: 1px solid #E2E8F0; }

    /* Unified Zero-Truncation Stat Strip (Solution Detail & Input Data header KPIs) */
    .nusa-stat-strip {
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: var(--sp-3);
        margin: var(--sp-3) 0 var(--sp-4) 0;
    }
    .nusa-stat-card {
        background: var(--nusa-surface);
        border: 1px solid var(--nusa-border);
        border-radius: var(--rad-md);
        padding: var(--sp-3) var(--sp-4);
        box-shadow: 0 1px 2px rgba(15, 44, 64, 0.03);
    }
    .nusa-stat-lbl {
        font-size: 0.75rem;
        line-height: 1rem;
        font-weight: 600;
        color: var(--text-muted);
        margin-bottom: var(--sp-1);
    }
    .nusa-stat-val {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: 1.25rem;
        line-height: 1.75rem;
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-stat-sub {
        font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
        font-size: 0.75rem;
        line-height: 1rem;
        color: var(--text-muted);
        margin-top: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }

    /* Footer */
    .nusa-footer {
        display: flex; justify-content: space-between; align-items: center;
        border-top: 1px solid var(--nusa-border); margin-top: var(--sp-8); padding-top: var(--sp-3);
        font-size: 0.75rem; color: var(--text-muted);
    }
</style>
"""


def inject_custom_css() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_nusa_stat_strip(items: list[tuple[str, str, str, str]]) -> str:
    """
    Render a clean horizontal zero-truncation stat card strip (Apple HIG + Carbon Productive).
    Each item is (label, main_value, unit_or_subtext, value_color_hex_or_empty).
    """
    cols_css = f"grid-template-columns: repeat({len(items)}, minmax(0, 1fr));"
    cards = []
    for lbl, val, sub, color in items:
        c_style = f"color:{color};" if color else ""
        cards.append(
            f'<div class="nusa-stat-card">'
            f'<div class="nusa-stat-lbl">{lbl}</div>'
            f'<div class="nusa-stat-val" style="{c_style}">{val}</div>'
            f'<div class="nusa-stat-sub">{sub}</div>'
            f'</div>'
        )
    return f'<div class="nusa-stat-strip" style="{cols_css}">{"".join(cards)}</div>'


def render_page_banner(title: str, subtitle: str, breadcrumb: str = "") -> None:
    """NUSA top header with breadcrumb, title, functional quick search, and live dataset badge."""
    from app.state import get_active_dataset_hash, get_dataset, is_active_dataset_modified

    ds = get_dataset()
    ds_name = st.session_state.get("active_dataset_name", "Casebook LNC 2027")
    ds_hash = get_active_dataset_hash()
    modified = is_active_dataset_modified()
    crumb = breadcrumb or title

    c_left, c_search, c_badge = st.columns([2.25, 1.45, 1.2])
    with c_left:
        st.markdown(
            f"""
            <div style="padding-top: 2px;">
                <div class="nusa-breadcrumb">NUSA · KPNB Network DSS / <b>{crumb}</b></div>
                <div class="nusa-title">{title}</div>
                <div class="nusa-subtitle">{subtitle}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c_search:
        st.markdown("<div style='height: 8px'></div>", unsafe_allow_html=True)
        q = st.text_input(
            "Pencarian Cepat",
            placeholder="Cari rute, pelabuhan, atau KPI...",
            label_visibility="collapsed",
            key=f"nusa_quick_search_{crumb}",
        )
    with c_badge:
        st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)
        dot_cls = "dot-mod" if modified else "dot-ok"
        ds_lbl = f"{ds_name} (Custom)" if modified else "Casebook LNC 2027"
        st.markdown(
            f"""
            <div style="text-align: right;">
                <span class="nusa-dataset-pill">
                    <span class="{dot_cls}"></span>
                    <span>Dataset: <b>{ds_lbl}</b> <span style="color:#4E6778;">#{ds_hash[:6]}</span></span>
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='border-bottom: 1px solid #DCE7EC; margin: 8px 0 16px 0;'></div>", unsafe_allow_html=True)

    # Functional Quick Search Instant Lookup Panel
    if q and q.strip():
        _render_quick_search_results(ds, q.strip())


def _render_quick_search_results(ds, query: str) -> None:
    """Instant functional lookup for routes, ports, vessels, and KPIs."""
    from app.state import get_active_selected_record, navigate_to

    ql = query.lower()
    rec, _ = get_active_selected_record()
    ev = rec.evaluation
    hits: list[str] = []

    for rcode, rspec in ds.routes.items():
        if ql in rcode.lower() or ql in rspec.name.lower() or any(ql in p.lower() for p in rspec.outbound_sequence):
            m = next((x for x in ev.active_modes if x.route_code == rcode), None)
            if m:
                hits.append(
                    f"**Rute {rcode}** (`{' → '.join(rspec.outbound_sequence)}`): Aktif di {rec.config_id} · "
                    f"Kapal {m.vessel_type} @ {m.speed_kn:g} kn ({m.frequency_per_week}x/mgg, {m.vessels_required} kapal, transit {m.one_way_transit_days:.1f} hr)"
                )
            else:
                hits.append(f"**Rute {rcode}** (`{' → '.join(rspec.outbound_sequence)}`): Tidak aktif pada rencana {rec.config_id}")

    for pcode in ds.port_order:
        pspec = ds.ports[pcode]
        if ql in pcode.lower() or ql in pspec.name.lower() or (ql in ("3tp", "hub") and (pspec.is_3tp or pspec.transshipment_yard_limit)):
            pp = ev.port_performance[pcode]
            role = "Hub Transshipment" if pspec.transshipment_yard_limit else ("Prioritas 3TP" if pspec.is_3tp else "Pelabuhan Cabang")
            hits.append(
                f"**Pelabuhan {pcode} ({pspec.name})** [{role}]: Singgah {pp.calls_per_week}x/mgg (min {pp.min_calls_per_week}) · "
                f"Pemenuhan {pp.fulfillment_pct:.1f}% (min {pp.min_fulfillment_pct:.0f}%)"
            )

    if any(w in ql for w in ("kpi", "cost", "biaya", "co2", "emisi", "slot", "transit", "fulfil", "bbm")):
        hits.append(
            f"**Ringkasan KPI ({rec.config_id}):** Cost/TEU Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt · "
            f"Biaya Rp {fmt_id_num(ev.annual_total_cost_idr_m / 1000, 1)} M · "
            f"CO₂ {fmt_id_num(ev.annual_co2_ton, 0)} t/thn · Lolos **{sum(ev.kpi_pass.values())}/8 KPI**"
        )

    with st.container(border=True):
        h1, h2 = st.columns([3.5, 1.0])
        h1.markdown(f"**Hasil Pencarian untuk `{query}`** ({len(hits)} temuan)")
        if h2.button("Buka Solution Detail →", key=f"btn_qsearch_go_{query}", width="stretch"):
            navigate_to("Solution Detail")
        if hits:
            for item in hits[:6]:
                st.markdown(f"- {item}")
        else:
            st.caption("Tidak ada rute, pelabuhan, atau KPI yang cocok. Coba ketik `R7`, `SRD`, `TSM`, `3TP`, atau `CO2`.")


def render_nusa_footer() -> None:
    """Subtle NUSA footer shown at bottom of every page."""
    st.markdown(
        """
        <div class="nusa-footer">
            <span>Solver: HiGHS MILP + Dinkelbach (exact) · Rumus Lampiran 2 LNC 2027</span>
            <span>NUSA v1.0 · KPNB Network DSS</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_port_sequence_html(ports: tuple[str, ...], hub_ports: set[str] | tuple[str, ...] = ("TSM", "BNR", "KRT")) -> str:
    """Render NUSA dark-hub / light-spoke port pill sequence."""
    hubs = set(hub_ports)
    parts = []
    for i, p in enumerate(ports):
        cls = "nusa-port-chip nusa-port-hub" if p in hubs else "nusa-port-chip"
        parts.append(f'<span class="{cls}">{p}</span>')
        if i < len(ports) - 1:
            parts.append('<span class="nusa-arrow">→</span>')
    return "".join(parts)


def render_nusa_kpi_track_card(
    title: str,
    value_str: str,
    unit_str: str,
    delta_badge: str,
    delta_positive: bool,
    target_line: str,
    actual_pct: float,
    target_pct: float,
    baseline_pct: Optional[float] = None,
    passed: bool = True,
) -> str:
    """NUSA KPI card with visual horizontal range bar, target tick, and baseline dot (Screen 01 & 07)."""
    fill_color = "#2FB8B7" if passed else "#DC2626"
    pill_cls = "nusa-pill-pass" if delta_positive else "nusa-pill-fail"
    act_w = max(4.0, min(98.0, actual_pct))
    tgt_x = max(5.0, min(95.0, target_pct))
    base_html = (
        f'<div class="nusa-track-base" style="left:{max(4.0, min(96.0, baseline_pct)):.1f}%;"></div>'
        if baseline_pct is not None
        else ""
    )
    return f"""
    <div class="nusa-card">
        <div class="nusa-kpi-label">{title}</div>
        <div class="nusa-kpi-num">{value_str}</div>
        <div class="nusa-kpi-sub">{unit_str}</div>
        <div class="nusa-track-wrap">
            <div class="nusa-track-bg">
                <div class="nusa-track-fill" style="width:{act_w:.1f}%; background:{fill_color};"></div>
                <div class="nusa-track-target" style="left:{tgt_x:.1f}%;"></div>
                {base_html}
            </div>
        </div>
        <div style="margin-top:0.2rem;">
            <span class="nusa-pill {pill_cls}">{delta_badge}</span>
            <span style="font-size:0.73rem; color:#4E6778; margin-left:4px;">{target_line}</span>
        </div>
    </div>
    """


def _vessel_class_svg(vclass: str, status: str) -> str:
    """
    Distinct modern-minimalist container ship SVG icon per vessel class (S, M, L),
    color-coded by ownership status: 'owned', 'charter', or 'layup'.
    """
    palette = {
        "owned":   {"bg": "#0F2C40", "bdr": "1px solid #0F2C40", "hull": "#FFFFFF", "accent": "#83E7DE", "cabin": "#DCF1F3", "title": "Milik beroperasi"},
        "charter": {"bg": "#E4F4F6", "bdr": "1.5px solid #22738C", "hull": "#0F2C40", "accent": "#2FB8B7", "cabin": "#22738C", "title": "Charter"},
        "layup":   {"bg": "#F8FAFC", "bdr": "1.2px dashed #94A3B8", "hull": "#94A3B8", "accent": "#CBD5E1", "cabin": "#94A3B8", "title": "Lay-up (tidak beroperasi)"},
    }[status]

    hull = palette["hull"]
    acc = palette["accent"]
    cab = palette["cabin"]

    if vclass == "S":
        # Compact coastal feeder ship (100 TEU): short hull, 1 container bay, aft wheelhouse
        svg = (
            f'<svg width="20" height="14" viewBox="0 0 24 16" fill="none" xmlns="http://www.w3.org/2000/svg">'
            f'<rect x="3.5" y="4.5" width="4" height="5" rx="0.8" fill="{cab}"/>'
            f'<rect x="4.5" y="2.5" width="2" height="2" rx="0.4" fill="{cab}"/>'
            f'<rect x="8.8" y="6.2" width="5.2" height="3.3" rx="0.7" fill="{acc}"/>'
            f'<rect x="14.7" y="6.8" width="3.5" height="2.7" rx="0.6" fill="{acc}" opacity="0.85"/>'
            f'<path d="M2 10.2H21.6L19.4 13.8C19 14.3 18.4 14.6 17.8 14.6H5.2C4.5 14.6 3.9 14.2 3.5 13.6L2 10.2Z" fill="{hull}"/>'
            f'</svg>'
        )
        tile_w = "30px"
    elif vclass == "M":
        # Regional container vessel (250 TEU): mid-length hull, 2 stacked container bays, mid-aft bridge & funnel
        svg = (
            f'<svg width="26" height="14" viewBox="0 0 32 16" fill="none" xmlns="http://www.w3.org/2000/svg">'
            f'<rect x="4.2" y="3.5" width="4.4" height="6" rx="0.8" fill="{cab}"/>'
            f'<rect x="5.4" y="1.5" width="2" height="2" rx="0.4" fill="{cab}"/>'
            f'<rect x="10" y="6.4" width="5.5" height="3.1" rx="0.6" fill="{acc}"/>'
            f'<rect x="10" y="3.3" width="5.5" height="2.5" rx="0.6" fill="{acc}" opacity="0.78"/>'
            f'<rect x="16.4" y="6.4" width="5.5" height="3.1" rx="0.6" fill="{acc}"/>'
            f'<rect x="16.4" y="3.8" width="5.5" height="2.0" rx="0.6" fill="{acc}" opacity="0.78"/>'
            f'<rect x="22.8" y="6.8" width="3.8" height="2.7" rx="0.6" fill="{acc}" opacity="0.85"/>'
            f'<path d="M2 10.2H29.8L27.1 13.9C26.7 14.4 26.1 14.7 25.4 14.7H5.4C4.7 14.7 4 14.3 3.6 13.7L2 10.2Z" fill="{hull}"/>'
            f'</svg>'
        )
        tile_w = "36px"
    else:
        # Mainline ocean container ship (500 TEU): long sweeping hull, 3 tall container stacks, tall superstructure tower
        svg = (
            f'<svg width="32" height="15" viewBox="0 0 40 17" fill="none" xmlns="http://www.w3.org/2000/svg">'
            f'<rect x="4.5" y="2.8" width="4.8" height="7.4" rx="0.8" fill="{cab}"/>'
            f'<rect x="5.7" y="0.8" width="2.4" height="2.2" rx="0.4" fill="{cab}"/>'
            f'<rect x="10.8" y="7.1" width="6.2" height="3.1" rx="0.6" fill="{acc}"/>'
            f'<rect x="10.8" y="3.8" width="6.2" height="2.7" rx="0.6" fill="{acc}" opacity="0.82"/>'
            f'<rect x="18" y="7.1" width="6.2" height="3.1" rx="0.6" fill="{acc}"/>'
            f'<rect x="18" y="3.8" width="6.2" height="2.7" rx="0.6" fill="{acc}" opacity="0.82"/>'
            f'<rect x="18" y="1.4" width="6.2" height="1.9" rx="0.5" fill="{acc}" opacity="0.62"/>'
            f'<rect x="25.2" y="7.1" width="6.2" height="3.1" rx="0.6" fill="{acc}"/>'
            f'<rect x="25.2" y="4.2" width="6.2" height="2.3" rx="0.6" fill="{acc}" opacity="0.82"/>'
            f'<rect x="32.3" y="7.5" width="3.6" height="2.7" rx="0.5" fill="{acc}" opacity="0.72"/>'
            f'<path d="M2 10.9H38L35 14.9C34.5 15.4 33.9 15.7 33.2 15.7H5.8C5 15.7 4.3 15.3 3.8 14.6L2 10.9Z" fill="{hull}"/>'
            f'</svg>'
        )
        tile_w = "42px"

    return (
        f'<span title="Kelas {vclass} · {palette["title"]}" '
        f'style="display:inline-flex;align-items:center;justify-content:center;'
        f'width:{tile_w};height:25px;border-radius:7px;background:{palette["bg"]};'
        f'border:{palette["bdr"]};margin-right:4px;margin-bottom:2px;vertical-align:middle;">'
        f'{svg}</span>'
    )


def render_nusa_fleet_grid_html(ev: NetworkEvaluation) -> str:
    """Visual ship-class silhouette grid for Kelas S, M, L matching Screen 01 Komposisi Armada."""
    class_meta = {
        "S": "Feeder · 100 TEU",
        "M": "Regional · 250 TEU",
        "L": "Mainline · 500 TEU",
    }
    rows_html = []
    for k in ("S", "M", "L"):
        fb = ev.fleet.by_type.get(k)
        if fb is None:
            continue
        icons = (
            [_vessel_class_svg(k, "owned") for _ in range(fb.owned_used)]
            + [_vessel_class_svg(k, "charter") for _ in range(fb.chartered)]
            + [_vessel_class_svg(k, "layup") for _ in range(fb.layup)]
        )
        max_cap = fb.owned_available + fb.max_charter
        rows_html.append(
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:0.45rem;padding:0.42rem 0;border-bottom:1px solid #F1F6F8;">'
            f'<div style="width:92px;flex-shrink:0;">'
            f'<div style="font-weight:700;font-size:0.82rem;color:#0F2C40;line-height:1.15;">Kelas {k}</div>'
            f'<div style="font-size:0.67rem;color:#4E6778;font-family:\'Inter\',sans-serif;">{class_meta[k]}</div>'
            f'</div>'
            f'<div style="flex:1;display:flex;flex-wrap:wrap;align-items:center;">{"".join(icons) or "<span style=color:#94A3B8>—</span>"}</div>'
            f'<span style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:0.86rem;color:#0F2C40;font-variant-numeric:tabular-nums;">{fb.required}/{max_cap}</span>'
            f'</div>'
        )
    own_tot = sum(fb.owned_used for fb in ev.fleet.by_type.values())
    cht_tot = sum(fb.chartered for fb in ev.fleet.by_type.values())
    lay_tot = sum(fb.layup for fb in ev.fleet.by_type.values())
    legend = (
        f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:0.75rem;font-size:0.72rem;color:#5C7384;margin-top:0.55rem;font-family:\'Inter\',sans-serif;">'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:11px;height:11px;border-radius:3px;background:#0F2C40;display:inline-block;"></span> Milik ({own_tot})</span>'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:11px;height:11px;border-radius:3px;background:#E4F4F6;border:1.5px solid #22738C;display:inline-block;"></span> Charter ({cht_tot})</span>'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:11px;height:11px;border-radius:3px;background:#F8FAFC;border:1.2px dashed #94A3B8;display:inline-block;"></span> Lay-up ({lay_tot})</span>'
        f'</div>'
    )
    return "".join(rows_html) + legend


def render_nusa_freq_matrix_html(ds, ev: NetworkEvaluation) -> str:
    """Visual port call frequency blocks per week matching Screen 05."""
    rows = []
    for pcode in ds.port_order:
        pp = ev.port_performance[pcode]
        boxes = []
        max_slots = max(6, pp.calls_per_week, pp.min_calls_per_week)
        for i in range(1, max_slots + 1):
            filled = i <= pp.calls_per_week
            req = i <= pp.min_calls_per_week
            if filled:
                bg = "#22738C" if req else "#2FB8B7"
                bdr = "1.5px solid #0F2C40" if req else "1px solid #2FB8B7"
            else:
                bg = "#F1F5F9"
                bdr = "1.5px dashed #DC2626" if req else "1px solid #E2E8F0"
            boxes.append(
                f'<span style="display:inline-block;width:15px;height:15px;border-radius:4px;background:{bg};border:{bdr};margin-right:3px;"></span>'
            )
        status_col = "#047857" if pp.calls_compliant else "#B91C1C"
        rows.append(
            f'<div style="display:flex;align-items:center;justify-content:space-between;padding:0.22rem 0;">'
            f'<span style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:0.84rem;color:#0F2C40;width:44px;">{pcode}</span>'
            f'<div style="flex:1;">{"".join(boxes)}</div>'
            f'<span style="font-size:0.78rem;font-weight:600;color:{status_col};">{pp.calls_per_week} / min {pp.min_calls_per_week}</span>'
            f'</div>'
        )
    return "".join(rows) + '<div style="font-size:0.72rem;color:#4E6778;margin-top:0.4rem;">Kotak bergaris gelap = standar minimum singgah per pelabuhan.</div>'


def render_context_tile(label: str, value: str, sub: str = "") -> str:
    sub_html = f'<div class="dss-context-sub">{sub}</div>' if sub else ""
    return (
        f'<div class="dss-context-card">'
        f'<div class="dss-context-label">{label}</div>'
        f'<div class="dss-context-value">{value}</div>'
        f'{sub_html}'
        f'</div>'
    )


def _kpi_card_html(
    title: str,
    value_str: str,
    target_str: str,
    status: Optional[bool],
    delta_str: str = "",
) -> str:
    if status is None:
        cls, b_cls, b_txt = "kpi-card-gray", "badge-gray", "PENDING"
    elif status:
        cls, b_cls, b_txt = "kpi-card-pass", "badge-pass", "Lolos"
    else:
        cls, b_cls, b_txt = "kpi-card-fail", "badge-fail", "Gagal"
    delta_line = f" · {delta_str}" if delta_str else ""
    return f"""
    <div class="kpi-card {cls}">
        <div><span class="kpi-title">{title}</span><span class="badge {b_cls}">{b_txt}</span></div>
        <div class="kpi-value">{value_str}</div>
        <div class="kpi-meta">Target: {target_str}{delta_line}</div>
    </div>
    """


def render_eight_kpi_cards(
    ev: Optional[NetworkEvaluation],
    baseline_ev: Optional[NetworkEvaluation] = None,
    kpi_targets=None,
) -> None:
    """Render all 8 mandatory KPNB KPI cards in NUSA style."""
    from kpnb.data_loader import KPITargets

    if kpi_targets is None:
        active_ds = st.session_state.get("active_dataset")
        kpi_targets = active_ds.kpi_targets if active_ds is not None else KPITargets()
    t = kpi_targets
    ref_t = KPITargets()

    def _tag(cur: float, ref: float, txt: str) -> str:
        return f"{txt} *" if abs(cur - ref) > 1e-6 else txt

    t1 = _tag(t.max_cost_per_teu_idr_m, ref_t.max_cost_per_teu_idr_m, f"≤ Rp {fmt_id_num(t.max_cost_per_teu_idr_m, 2)} jt")
    t2 = _tag(t.max_annual_cost_idr_m, ref_t.max_annual_cost_idr_m, f"≤ Rp {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)} M")
    t3 = _tag(t.min_total_slot_util, ref_t.min_total_slot_util, f"≥ {fmt_id_num(100.0 * t.min_total_slot_util, 1)}%")
    t4 = _tag(t.min_return_slot_util, ref_t.min_return_slot_util, f"≥ {fmt_id_num(100.0 * t.min_return_slot_util, 1)}%")
    t5 = f"≥ {100*t.min_total_demand_fulfillment:.0f}% (3TP≥{100*t.min_3tp_port_fulfillment:.0f}%)"
    t6 = _tag(t.max_annual_co2_ton, ref_t.max_annual_co2_ton, f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)} t/thn")
    t7 = _tag(t.max_emission_intensity_kg_per_teu_km, ref_t.max_emission_intensity_kg_per_teu_km, f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)} kg")
    t8 = _tag(t.max_one_way_transit_days, ref_t.max_one_way_transit_days, f"0 pelanggaran (≤{fmt_id_num(t.max_one_way_transit_days, 1)} hr)")

    if ev is None:
        specs = [
            ("KPI 1 · Cost per TEU", "—", t1, None, ""),
            ("KPI 2 · Biaya Operasi", "—", t2, None, ""),
            ("KPI 3 · Slot Util Total", "—", t3, None, ""),
            ("KPI 4 · Slot Util Balik", "—", t4, None, ""),
            ("KPI 5 · Pemenuhan Permintaan", "—", t5, None, ""),
            ("KPI 6 · Emisi CO₂", "—", t6, None, ""),
            ("KPI 7 · Intensitas Emisi", "—", t7, None, ""),
            ("KPI 8 · Frekuensi & Transit", "—", t8, None, ""),
        ]
    else:
        b = baseline_ev
        specs = [
            ("KPI 1 · Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", t1, ev.kpi_pass["KPI_1_cost_per_teu"], f"base {fmt_id_num(b.cost_per_teu_idr_m, 2)}" if b else ""),
            ("KPI 2 · Biaya Operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M", t2, ev.kpi_pass["KPI_2_annual_cost"], f"base {fmt_id_num(b.annual_total_cost_idr_m/1000, 1)}" if b else ""),
            ("KPI 3 · Slot Util Total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", t3, ev.kpi_pass["KPI_3_total_slot_util"], f"base {fmt_id_num(b.total_slot_util_pct, 1)}%" if b else ""),
            ("KPI 4 · Slot Util Balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", t4, ev.kpi_pass["KPI_4_return_slot_util"], f"base {fmt_id_num(b.return_slot_util_pct, 1)}%" if b else ""),
            ("KPI 5 · Pemenuhan Permintaan", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", t5, ev.kpi_pass["KPI_5_demand_fulfillment"], f"{ev.weekly_shipped_teu:.0f}/{ev.weekly_demand_teu:.0f} TEU/mgg"),
            ("KPI 6 · Emisi CO₂", f"{fmt_id_num(ev.annual_co2_ton, 0)} t", t6, ev.kpi_pass["KPI_6_co2_emissions"], f"base {fmt_id_num(b.annual_co2_ton, 0)}" if b else ""),
            ("KPI 7 · Intensitas Emisi", f"{fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3)} kg", t7, ev.kpi_pass["KPI_7_emission_intensity"], f"base {fmt_id_num(b.emission_intensity_kg_per_teu_km, 3)}" if b else ""),
            ("KPI 8 · Frekuensi & Transit", f"{ev.total_kpi8_violations} pelanggaran", t8, ev.kpi_pass["KPI_8_compliance"], "tepat 0" if ev.total_kpi8_violations == 0 else f"Port: {', '.join(ev.port_call_violations) or '—'}"),
        ]

    row1 = st.columns(4)
    for col, s in zip(row1, specs[:4]):
        col.markdown(_kpi_card_html(*s), unsafe_allow_html=True)
    row2 = st.columns(4)
    for col, s in zip(row2, specs[4:]):
        col.markdown(_kpi_card_html(*s), unsafe_allow_html=True)


def render_executive_metric_strip(
    ev: Optional[NetworkEvaluation],
    baseline_ev: Optional[NetworkEvaluation] = None,
) -> None:
    """Concise 5-metric executive performance strip (NUSA styling)."""
    cols = st.columns(5)
    if ev is None:
        items = [
            ("Cost per TEU", "—", "Menunggu evaluasi", "fin-delta-neu"),
            ("Biaya Operasi", "—", "Rp miliar / tahun", "fin-delta-neu"),
            ("Kontribusi Operasi", "—", "Pendapatan − Biaya", "fin-delta-neu"),
            ("Emisi CO₂", "—", "ton / tahun", "fin-delta-neu"),
            ("Kepatuhan KPI", "—", "8 target wajib", "fin-delta-neu"),
        ]
    else:
        b = baseline_ev
        n_pass = sum(ev.kpi_pass.values())
        kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
        contrib_b = ev.annual_contribution_idr_m / 1000.0
        cost_delta = (
            f"{100.0 * (ev.cost_per_teu_idr_m - b.cost_per_teu_idr_m) / b.cost_per_teu_idr_m:+.1f}% vs baseline"
            if (b is not None and b.cost_per_teu_idr_m > 0)
            else fmt_rp_per_teu(ev.cost_per_teu_idr_m, exact_idr=True)
        )
        ann_delta = (
            f"{(ev.annual_total_cost_idr_m - b.annual_total_cost_idr_m) / 1000.0:+.1f} M vs baseline"
            if b is not None
            else f"Pendapatan Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 1)} M"
        )
        co2_delta = (
            f"{100.0 * (ev.annual_co2_ton - b.annual_co2_ton) / b.annual_co2_ton:+.1f}% vs baseline"
            if (b is not None and b.annual_co2_ton > 0)
            else fmt_ei(ev.emission_intensity_kg_per_teu_km)
        )
        items = [
            ("Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", cost_delta, "fin-delta-pos" if (b is None or ev.cost_per_teu_idr_m <= b.cost_per_teu_idr_m) else "fin-delta-neg"),
            ("Biaya Operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M", ann_delta, "fin-delta-pos" if (b is None or ev.annual_total_cost_idr_m <= b.annual_total_cost_idr_m) else "fin-delta-neg"),
            ("Kontribusi Operasi", f"{'+' if contrib_b >= 0 else '-'}Rp {fmt_id_num(abs(contrib_b), 2)} M", f"Margin {fmt_pct(ev.operating_margin_pct, 2, signed=True)}", "fin-delta-pos" if contrib_b >= 0 else "fin-delta-neg"),
            ("Emisi CO₂", f"{fmt_id_num(ev.annual_co2_ton, 0)} t", co2_delta, "fin-delta-pos" if (b is None or ev.annual_co2_ton <= b.annual_co2_ton) else "fin-delta-neg"),
            ("Kepatuhan KPI", f"{n_pass}/8 Lolos" if kpi_ok else f"{n_pass}/8 Target", "Semua target terpenuhi" if kpi_ok else ev.feasibility_category, "fin-delta-pos" if kpi_ok else "fin-delta-neg"),
        ]

    for col, (lbl, val, delta, d_cls) in zip(cols, items):
        col.markdown(
            f"""
            <div class="fin-card">
                <div class="fin-label">{lbl}</div>
                <div class="fin-num">{val}</div>
                <div class="{d_cls}">{delta}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_financial_summary_strip(
    ev: Optional[NetworkEvaluation],
    baseline_ev: Optional[NetworkEvaluation] = None,
) -> None:
    """Render concise 5-column financial & emissions summary strip."""
    render_executive_metric_strip(ev, baseline_ev=baseline_ev)


def render_feasibility_diagnostics(ev: NetworkEvaluation) -> None:
    """Display explicit 3-tier status (Operational Feasibility, KPI Compliance, Optimality) + violation table."""
    diag = ev.diagnostics
    c1, c2, c3 = st.columns(3)
    c1.markdown(
        _kpi_card_html(
            "1 · Kelayakan Operasional",
            "Feasible" if diag.operationally_feasible else f"{len(diag.operational_violations)} Pelanggaran",
            "Kapasitas kapal, armada, singgah, transit & pelabuhan",
            diag.operationally_feasible,
        ),
        unsafe_allow_html=True,
    )
    c2.markdown(
        _kpi_card_html(
            "2 · Kepatuhan 8 KPI",
            "8 / 8 Lolos" if diag.kpi_compliant else f"{8 - len(diag.kpi_violations)} / 8 Lolos",
            "Seluruh target Tabel C.1",
            diag.kpi_compliant,
        ),
        unsafe_allow_html=True,
    )
    opt_label_map = {
        "proven_optimal": ("Proven Optimal", True),
        "feasible_incumbent": ("Feasible (Bounded)", None),
        "manual_simulation": ("Simulasi Manual", None),
        "infeasible": ("Infeasible", False),
    }
    o_txt, o_stat = opt_label_map.get(diag.optimality_status, (diag.optimality_status.replace("_", " ").title(), None))
    c3.markdown(
        _kpi_card_html(
            "3 · Status Solver",
            o_txt,
            "Terpisah dari status operasional & KPI",
            o_stat,
        ),
        unsafe_allow_html=True,
    )

    if diag.all_violations:
        rows = [
            {
                "Tipe": v.category.upper(),
                "Batasan": v.name,
                "Aktual": f"{v.actual_value:.2f} {v.unit}",
                "Target": f"{v.operator} {v.required_limit:.2f} {v.unit}",
                "Selisih": f"{v.deviation:.2f} {v.unit}",
                "Diagnosis": v.explanation,
            }
            for v in diag.all_violations
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        st.success("Seluruh batasan operasional dan 8 target KPI wajib terpenuhi tanpa pelanggaran.")
