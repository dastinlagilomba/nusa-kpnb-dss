"""NUSA Design System: Ocean Teal × Golden Sand Palette, 4-Size Type Scale, and Reusable UI Components."""

from __future__ import annotations

import json
import math
import re
import threading
from typing import Optional

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from app.components.formatting import (
    fmt_ei,
    fmt_id_num,
    fmt_pct,
    fmt_rp_per_teu,
)
from kpnb.kpi_calculator import NetworkEvaluation

# NUSA Ocean Teal Primary Palette
NIGHT_TEAL = "#0F2C40"
PEACOCK = "#22738C"
TURQUOISE = "#2FB8B7"
SEAFOAM = "#83E7DE"
ICE = "#DCF1F3"
CANVAS_BG = "#F6FAFB"
BORDER_COLOR = "#DCE7EC"
TEXT_PRIMARY = "#0F2C40"
TEXT_MUTED = "#4E6778"

# NUSA Golden Sand Secondary Accent Palette (~10% visual accent)
DEEP_GOLD = "#B88B28"
MARITIME_GOLD = "#E8BD55"
GOLDEN_SAND = "#F4D77E"
CHAMPAGNE = "#FBE8AD"
IVORY_SAND = "#FFF6DB"

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');

    /* =====================================================================
       NUSA DESIGN TOKENS
       - Single 8px macro / 4px micro spacing scale
       - Strictly 4 font sizes: 12px, 14px, 20px, 28px
       - Uniform neutral hairlines (no colored top/left card borders)
       ===================================================================== */
    :root {
        --sp-1: 4px;
        --sp-2: 8px;
        --sp-3: 12px;
        --sp-4: 16px;
        --sp-5: 20px;
        --sp-6: 24px;
        --sp-8: 32px;

        --fs-sm: 0.75rem;   /* 12px: metadata, units, captions, table headers */
        --fs-md: 0.875rem;  /* 14px: body, controls, tabs, nav, card titles */
        --fs-lg: 1.25rem;   /* 20px: page titles, KPI values, section headings */
        --fs-xl: 1.75rem;   /* 28px: hero primary metric only */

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

        --nusa-gold-deep: #B88B28;
        --nusa-gold: #E8BD55;
        --nusa-gold-sand: #F4D77E;
        --nusa-champagne: #FBE8AD;
        --nusa-ivory: #FFF6DB;

        --text-primary: #0F2C40;
        --text-secondary: #334E60;
        --text-muted: #4E6778;
        --status-pos: #047857;
        --status-warn: #B88B28;
        --status-err: #B91C1C;
    }

    /* Custom Scrollbars (thin, subtle, unobtrusive) */
    * {
        scrollbar-width: thin;
        scrollbar-color: #C5D7DF transparent;
    }
    ::-webkit-scrollbar {
        width: 6px;
        height: 6px;
    }
    ::-webkit-scrollbar-track {
        background: transparent;
    }
    ::-webkit-scrollbar-thumb {
        background: #C5D7DF;
        border-radius: 999px;
    }
    ::-webkit-scrollbar-thumb:hover {
        background: #9AB6C4;
    }
    section[data-testid="stSidebar"] * {
        scrollbar-color: rgba(220, 241, 243, 0.24) transparent;
    }
    section[data-testid="stSidebar"] ::-webkit-scrollbar-thumb {
        background: rgba(220, 241, 243, 0.24);
    }

    /* Typography */
    html, body, [class*="css"], .stApp {
        font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        color: var(--text-primary);
        font-size: var(--fs-md);
    }
    p, li, td, th, .nusa-subtitle, .nusa-kpi-sub, .kpi-meta, .dss-context-sub {
        font-family: 'Inter', 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .stApp {
        background-color: var(--nusa-canvas);
    }
    .block-container {
        padding-top: 3.75rem !important;
        padding-bottom: var(--sp-8);
        padding-left: var(--sp-6);
        padding-right: var(--sp-6);
        max-width: 1440px;
    }

    h1, h2, h3, h4, h5,
    .nusa-title, .nusa-kpi-num, .nusa-hero-num,
    div[data-testid="stMetricValue"] {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        font-variant-numeric: tabular-nums;
    }
    .stMarkdown h2,
    [data-testid="stHeadingWithActionElements"] h2,
    [data-testid="stHeadingWithActionElements"] h3 {
        font-size: var(--fs-lg) !important;
        line-height: 1.75rem !important;
        font-weight: 700 !important;
        color: var(--text-primary) !important;
        margin: var(--sp-2) 0 var(--sp-2) 0 !important;
    }
    .stMarkdown h3, .stMarkdown h4, .stMarkdown h5,
    [data-testid="stHeadingWithActionElements"] h4 {
        font-size: var(--fs-md) !important;
        line-height: 1.25rem !important;
        font-weight: 700 !important;
        color: var(--text-primary) !important;
        margin: var(--sp-3) 0 var(--sp-2) 0 !important;
    }
    .stCaption, [data-testid="stCaptionContainer"] p {
        font-size: var(--fs-sm) !important;
        color: var(--text-muted) !important;
    }

    /* Keyboard focus & stable control height */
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
        font-size: var(--fs-md) !important;
        line-height: 1.25rem !important;
    }

    /* Responsive breakpoints */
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

    /* =====================================================================
       EQUAL-HEIGHT HORIZONTAL CARD ALIGNMENT (All Side-by-Side Boxes)
       Stretches single-child bordered cards, .nusa-card, .nusa-dark-banner,
       and single-child map iframes inside st.columns() to align bottom edges
       ===================================================================== */
    div[data-testid="stHorizontalBlock"] {
        align-items: stretch !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
        display: flex !important;
        flex-direction: column !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] {
        flex: 1 1 auto !important;
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
    }
    /* Single-child bordered st.container(border=True) in a column stretches to match sibling bottom */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stLayoutWrapper"]:only-child {
        flex: 1 1 auto !important;
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
    }
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stLayoutWrapper"]:only-child > div[data-testid="stVerticalBlock"] {
        flex: 1 1 auto !important;
        height: 100% !important;
    }
    div[data-testid="stLayoutWrapper"]:only-child > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-route-wrap),
    div[data-testid="stLayoutWrapper"]:only-child > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-route-wrap) > div[data-testid="stMarkdown"],
    div[data-testid="stLayoutWrapper"]:only-child > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-route-wrap) div[data-testid="stMarkdownContainer"] {
        flex: 1 1 auto !important;
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
    }
    /* Legacy Streamlit <=1.44 wrapper compatibility */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlockBorderWrapper"]:only-child {
        flex: 1 1 auto !important;
        height: 100% !important;
    }
    /* Single-child custom HTML cards (.nusa-card, .nusa-dark-banner, .nusa-stat-card) stretch to match sibling bottom */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-card, .nusa-dark-banner, .nusa-stat-card),
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-card, .nusa-dark-banner, .nusa-stat-card) > div[data-testid="stMarkdown"],
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(.nusa-card, .nusa-dark-banner, .nusa-stat-card) div[data-testid="stMarkdownContainer"] {
        flex: 1 1 auto !important;
        height: 100% !important;
        margin: 0 !important;
        padding: 0 !important;
        display: flex !important;
        flex-direction: column !important;
    }
    /* Single-child map iframe in a column stretches cleanly to match left Hero card bottom */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(iframe),
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:only-child:has(iframe) > iframe {
        flex: 1 1 auto !important;
        height: 100% !important;
    }

    /* =====================================================================
       DARK NIGHT TEAL SIDEBAR — TIER-INSPIRED HIERARCHY + 68PX MINI RAIL
       ===================================================================== */
    section[data-testid="stSidebar"] {
        background-color: var(--nusa-night) !important;
        border-right: 1px solid #1B3E57 !important;
        transition: width 0.18s ease, min-width 0.18s ease, max-width 0.18s ease;
    }
    section[data-testid="stSidebar"][data-collapsed="false"],
    section[data-testid="stSidebar"]:not([data-collapsed="true"]) {
        min-width: 248px !important;
        max-width: 256px !important;
        width: 248px !important;
        flex: 0 0 248px !important;
    }

    /* Full-height flex column so bottom section pins cleanly to bottom of viewport */
    section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
        display: flex !important;
        flex-direction: column !important;
        height: 100vh !important;
        min-height: 100vh !important;
        padding: 0 !important;
        margin: 0 !important;
        overflow-y: auto;
        overflow-x: hidden;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
        min-height: 0 !important;
        height: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
        overflow: visible !important;
        flex: 0 0 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stLogoSpacer"] {
        display: none !important;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
        flex: 1 1 auto !important;
        display: flex !important;
        flex-direction: column !important;
        min-height: 100vh !important;
        box-sizing: border-box !important;
        padding: 18px 14px 16px 14px !important;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div,
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {
        flex: 1 1 auto !important;
        display: flex !important;
        flex-direction: column !important;
        gap: 0 !important;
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

    /* Clean Hide/Unhide Sidebar Toggle Buttons */
    [data-testid="stSidebarCollapseButton"] {
        position: absolute !important;
        top: 20px !important;
        right: 14px !important;
        left: auto !important;
        margin: 0 !important;
        padding: 0 !important;
        width: 28px !important;
        height: 28px !important;
        z-index: 1000001 !important;
        visibility: visible !important;
        opacity: 1 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarCollapseButton"] {
        display: none !important;
    }
    [data-testid="stSidebarCollapseButton"] button {
        width: 28px !important;
        height: 28px !important;
        min-width: 28px !important;
        min-height: 28px !important;
        margin: 0 !important;
        padding: 0 !important;
        border-radius: 7px !important;
        background: transparent !important;
        border: 1px solid transparent !important;
        color: rgba(203, 224, 232, 0.72) !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease !important;
    }
    [data-testid="stSidebarCollapseButton"] button:hover {
        background: rgba(220, 241, 243, 0.10) !important;
        border-color: rgba(220, 241, 243, 0.18) !important;
        color: #FFFFFF !important;
    }
    [data-testid="stSidebarCollapseButton"] [data-testid="stIconMaterial"],
    [data-testid="stSidebarCollapseButton"] span {
        color: inherit !important;
        font-size: 18px !important;
        line-height: 1 !important;
    }
    [data-testid="stSidebarCollapseButton"] svg {
        color: inherit !important;
        fill: currentColor !important;
    }

    /* Expand button straddling the 68px mini-rail top edge cleanly (Linear/Notion style) */
    [data-testid="stExpandSidebarButton"] {
        position: fixed !important;
        top: 22px !important;
        left: 55px !important;
        margin: 0 !important;
        padding: 0 !important;
        z-index: 1000002 !important;
        visibility: visible !important;
        opacity: 1 !important;
        width: 26px !important;
        height: 26px !important;
        min-width: 26px !important;
        min-height: 26px !important;
        border-radius: 999px !important;
        background: #FFFFFF !important;
        border: 1px solid #C9DCE4 !important;
        color: #0F2C40 !important;
        box-shadow: 0 2px 8px rgba(15, 44, 64, 0.16) !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease, transform 0.15s ease !important;
    }
    [data-testid="stExpandSidebarButton"]:hover {
        background: #EEF8F9 !important;
        border-color: var(--nusa-turquoise) !important;
        color: var(--nusa-peacock) !important;
        transform: scale(1.06);
    }
    [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"],
    [data-testid="stExpandSidebarButton"] span {
        color: inherit !important;
        font-size: 16px !important;
        line-height: 1 !important;
    }
    [data-testid="stExpandSidebarButton"] svg {
        color: inherit !important;
        fill: currentColor !important;
    }

    /* Sidebar Brand Header — Open Navigation Compass Hub mark + bespoke NUSA wordmark (no box, no subtitle) */
    .nusa-sb-brand {
        display: flex;
        align-items: center;
        gap: 9px;
        padding: 0 34px 22px 2px;
        margin: 0;
    }
    .nusa-sb-mark {
        width: 34px;
        height: 34px;
        background: transparent;
        border: none;
        border-radius: 0;
        box-shadow: none;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .nusa-sb-mark svg {
        width: 100%;
        height: 100%;
        display: block;
    }
    .nusa-sb-wordmark {
        display: inline-flex;
        align-items: center;
        height: 22px;
        flex-shrink: 0;
        white-space: nowrap;
    }
    .nusa-sb-wordmark svg {
        height: 22px;
        width: auto;
        display: block;
    }

    /* Sidebar Navigation — Tier-inspired hierarchy + crisp labels */
    section[data-testid="stSidebar"] .stElementContainer:has([data-testid="stRadio"]),
    section[data-testid="stSidebar"] .st-key-nav_page,
    section[data-testid="stSidebar"] div[data-testid="stRadio"],
    section[data-testid="stSidebar"] div[data-testid="stRadio"] > div,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"],
    section[data-testid="stSidebar"] div[role="radiogroup"] {
        width: 100% !important;
        max-width: 100% !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: stretch !important;
        gap: 4px;
        padding-left: 0 !important;
        padding-right: 0 !important;
        margin-left: 0 !important;
        margin-right: 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div {
        width: 100% !important;
        padding: 0 !important;
        margin-left: 0 !important;
        margin-right: 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-of-type,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:first-of-type {
        display: none !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"],
    section[data-testid="stSidebar"] label[data-baseweb="radio"] {
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        width: 100% !important;
        min-width: 100% !important;
        box-sizing: border-box !important;
        background: transparent;
        border: 1px solid transparent;
        border-radius: 9px;
        padding: 9px 12px !important;
        margin: 0 !important;
        cursor: pointer;
        user-select: none;
        transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] > div:last-of-type {
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        min-width: 0;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
        background: rgba(220, 241, 243, 0.07) !important;
        border-color: rgba(220, 241, 243, 0.11) !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover p,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover p {
        color: #E8F5F7 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"],
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:checked),
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) {
        background: rgba(47, 184, 183, 0.18) !important;
        border: 1px solid rgba(131, 231, 222, 0.34) !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p,
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:has(input:checked) p,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p {
        color: #FFFFFF !important;
        font-weight: 600 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] p,
    section[data-testid="stSidebar"] label[data-baseweb="radio"] p {
        font-size: var(--fs-md) !important;
        font-weight: 500 !important;
        color: #9BB8C7 !important;
        margin: 0 !important;
        white-space: nowrap !important;
        line-height: 1.25rem !important;
    }

    /* Concise display labels via CSS so raw st.radio options stay intact for automated tests */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"] p,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"] p,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"] p {
        font-size: 0 !important;
        line-height: 0 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"] p::after {
        content: "Explorer";
        font-size: var(--fs-md) !important;
        line-height: 1.25rem !important;
        font-weight: inherit;
        color: inherit;
        display: inline-block;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"] p::after {
        content: "Detail";
        font-size: var(--fs-md) !important;
        line-height: 1.25rem !important;
        font-weight: inherit;
        color: inherit;
        display: inline-block;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"] p::after {
        content: "Sensitivity";
        font-size: var(--fs-md) !important;
        line-height: 1.25rem !important;
        font-weight: inherit;
        color: inherit;
        display: inline-block;
    }

    /* Prominent Tier-inspired Overview Hero Pill (1st nav item) + separator below */
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) {
        margin-bottom: 14px !important;
        position: relative;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1)::after {
        content: "";
        position: absolute;
        bottom: -8px;
        left: 2px;
        right: 2px;
        height: 1px;
        background: rgba(220, 241, 243, 0.11);
        pointer-events: none;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"] {
        border-radius: 999px !important;
        padding: 10px 14px !important;
        background: rgba(255, 255, 255, 0.045) !important;
        border: 1px solid rgba(220, 241, 243, 0.14) !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"] p {
        font-weight: 600 !important;
        color: #DCEEF3 !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:hover {
        background: linear-gradient(90deg, rgba(47, 184, 183, 0.28) 0%, rgba(34, 115, 140, 0.15) 55%, rgba(15, 44, 64, 0.24) 100%) !important;
        border-color: rgba(131, 231, 222, 0.32) !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"][data-selected="true"],
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:has(input:checked) {
        background: linear-gradient(90deg, rgba(47, 184, 183, 0.44) 0%, rgba(34, 115, 140, 0.20) 52%, rgba(15, 44, 64, 0.25) 100%) !important;
        border: 1px solid rgba(232, 189, 85, 0.38) !important;
        box-shadow: inset 0 1px 0 rgba(244, 215, 126, 0.22), 0 0 0 1px rgba(232, 189, 85, 0.10), 0 4px 14px rgba(7, 22, 34, 0.30) !important;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"][data-selected="true"] p,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:has(input:checked) p {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    /* Nav SVG Icons */
    section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]::before {
        content: "";
        display: inline-block;
        width: 16px;
        height: 16px;
        flex-shrink: 0;
        background-repeat: no-repeat;
        background-position: center;
        background-size: 16px 16px;
        opacity: 0.80;
        transition: opacity 0.15s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover > div::before,
    section[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] > div::before,
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked)::before {
        opacity: 1.0;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(1)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='14' width='7' height='7' rx='1'/%3E%3Crect x='3' y='14' width='7' height='7' rx='1'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"][data-selected="true"] > div::before,
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:has(input:checked) > div::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23FFFFFF' stroke-width='2.1' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='14' width='7' height='7' rx='1'/%3E%3Crect x='3' y='14' width='7' height='7' rx='1'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(2)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='18' cy='5' r='3'/%3E%3Ccircle cx='6' cy='12' r='3'/%3E%3Ccircle cx='18' cy='19' r='3'/%3E%3Cline x1='8.59' y1='13.51' x2='15.42' y2='17.49'/%3E%3Cline x1='15.41' y1='6.51' x2='8.59' y2='10.49'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(3)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z'/%3E%3Cpolyline points='14 2 14 8 20 8'/%3E%3Cline x1='16' y1='13' x2='8' y2='13'/%3E%3Cline x1='16' y1='17' x2='8' y2='17'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(4)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cline x1='4' y1='21' x2='4' y2='14'/%3E%3Cline x1='4' y1='10' x2='4' y2='3'/%3E%3Cline x1='12' y1='21' x2='12' y2='12'/%3E%3Cline x1='12' y1='8' x2='12' y2='3'/%3E%3Cline x1='20' y1='21' x2='20' y2='16'/%3E%3Cline x1='20' y1='12' x2='20' y2='3'/%3E%3Cline x1='1' y1='14' x2='7' y2='14'/%3E%3Cline x1='9' y1='8' x2='15' y2='8'/%3E%3Cline x1='17' y1='16' x2='23' y2='16'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5),
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5) {
        margin-top: 12px !important;
        position: relative;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5)::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5)::after {
        content: "";
        position: absolute;
        top: -6px;
        left: 2px;
        right: 2px;
        height: 1px;
        background: rgba(220, 241, 243, 0.11);
        pointer-events: none;
    }
    section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > div:nth-child(5) [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-child(5)::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cellipse cx='12' cy='5' rx='9' ry='3'/%3E%3Cpath d='M21 12c0 1.66-4 3-9 3s-9-1.34-9-3'/%3E%3Cpath d='M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5'/%3E%3C/svg%3E");
    }

    /* Bottom Pinned Status Strip (Dataset / Rencana) */
    section[data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.nusa-sb-status) {
        margin-top: auto !important;
        padding-top: 20px !important;
        margin-bottom: 8px !important;
    }
    .nusa-sb-status {
        border-top: 1px solid rgba(220, 241, 243, 0.11);
        padding: 12px 12px 8px 12px;
        cursor: default;
    }
    .nusa-sb-status-rows {
        display: flex;
        flex-direction: column;
        gap: 6px;
    }
    .nusa-sb-status-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        font-size: var(--fs-sm);
        line-height: 1.15rem;
    }
    .nusa-sb-status-k {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        color: #7E9FB0 !important;
        font-weight: 500;
        white-space: nowrap;
        flex-shrink: 0;
    }
    .nusa-sb-status-k svg {
        color: #83E7DE;
        opacity: 0.78;
        flex-shrink: 0;
    }
    .nusa-sb-status-v {
        color: #DCEEF3 !important;
        font-weight: 600;
        text-align: right;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 126px;
    }
    .nusa-sb-status-v-accent,
    .nusa-sb-status-plan {
        color: var(--nusa-gold-sand) !important;
    }
    .nusa-sb-status-compact {
        display: none;
    }
    .nusa-sb-dot {
        width: 7px;
        height: 7px;
        border-radius: 999px;
        display: inline-block;
    }
    .nusa-sb-dot-ok {
        background: #83E7DE;
        box-shadow: 0 0 6px rgba(131, 231, 222, 0.55);
    }
    .nusa-sb-dot-warn {
        background: var(--nusa-gold);
        box-shadow: 0 0 6px rgba(232, 189, 85, 0.55);
    }

    /* Buttons */
    .stButton button[kind="primary"],
    .stDownloadButton button[kind="primary"] {
        background-color: var(--nusa-night) !important;
        color: #FFFFFF !important;
        border: 1px solid var(--nusa-night) !important;
        font-weight: 600 !important;
    }
    .stButton button[kind="primary"]:hover,
    .stDownloadButton button[kind="primary"]:hover {
        background-color: var(--nusa-peacock) !important;
        border-color: var(--nusa-peacock) !important;
    }
    .stButton button[kind="secondary"],
    .stDownloadButton button[kind="secondary"] {
        background-color: var(--nusa-surface) !important;
        color: var(--text-primary) !important;
        border: 1px solid #CEDEE5 !important;
        font-weight: 500 !important;
    }
    .stButton button[kind="secondary"]:hover,
    .stDownloadButton button[kind="secondary"]:hover {
        border-color: var(--nusa-peacock) !important;
        background-color: #F1F9FA !important;
    }

    /* Sidebar Bottom Icon-Led Borderless Actions (Tier Help / Account style) */
    section[data-testid="stSidebar"] .st-key-btn_sidebar_help {
        margin-bottom: 2px !important;
    }
    section[data-testid="stSidebar"] .st-key-btn_sidebar_reset [data-testid="stTooltipIcon"],
    section[data-testid="stSidebar"] .st-key-btn_sidebar_reset .stTooltipHoverTarget {
        width: 100% !important;
        display: flex !important;
    }
    section[data-testid="stSidebar"] .stButton button,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"] {
        background: transparent !important;
        color: #9BB8C7 !important;
        border: 1px solid transparent !important;
        border-radius: 9px !important;
        min-height: 36px !important;
        padding: 7px 12px !important;
        justify-content: flex-start !important;
        gap: 10px !important;
        box-shadow: none !important;
        font-size: var(--fs-sm) !important;
        font-weight: 500 !important;
        white-space: nowrap !important;
        transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease !important;
    }
    section[data-testid="stSidebar"] .stButton button > div {
        flex: 0 1 auto !important;
        width: auto !important;
        justify-content: flex-start !important;
        text-align: left !important;
    }
    section[data-testid="stSidebar"] .stButton button p,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"] p {
        color: #9BB8C7 !important;
        font-size: var(--fs-sm) !important;
        font-weight: 500 !important;
        margin: 0 !important;
        text-align: left !important;
        line-height: 1.2rem !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover,
    section[data-testid="stSidebar"] .stButton button[kind="secondary"]:hover {
        background: rgba(220, 241, 243, 0.08) !important;
        border-color: rgba(220, 241, 243, 0.10) !important;
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .stButton button:hover p {
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .st-key-btn_sidebar_help button::before,
    section[data-testid="stSidebar"] .st-key-btn_sidebar_reset button::before {
        content: "";
        display: inline-block;
        width: 16px;
        height: 16px;
        flex-shrink: 0;
        background-repeat: no-repeat;
        background-position: center;
        background-size: 16px 16px;
        opacity: 0.80;
        transition: opacity 0.15s ease;
    }
    section[data-testid="stSidebar"] .st-key-btn_sidebar_help button:hover::before,
    section[data-testid="stSidebar"] .st-key-btn_sidebar_reset button:hover::before {
        opacity: 1.0;
    }
    section[data-testid="stSidebar"] .st-key-btn_sidebar_help button::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='12' cy='12' r='10'/%3E%3Cpath d='M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3'/%3E%3Cline x1='12' y1='17' x2='12.01' y2='17'/%3E%3C/svg%3E");
    }
    section[data-testid="stSidebar"] .st-key-btn_sidebar_reset button::before {
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2383E7DE' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 12a9 9 0 1 0 3-6.7L3 8'/%3E%3Cpath d='M3 3v5h5'/%3E%3C/svg%3E");
    }

    /* =====================================================================
       COLLAPSED 68PX CLICKABLE MINI ICON-RAIL SIDEBAR
       ===================================================================== */
    section[data-testid="stSidebar"][data-collapsed="true"],
    section[data-testid="stSidebar"][aria-expanded="false"] {
        transform: none !important;
        width: 68px !important;
        min-width: 68px !important;
        max-width: 68px !important;
        flex: 0 0 68px !important;
        visibility: visible !important;
        opacity: 1 !important;
        pointer-events: auto !important;
        overflow: visible !important;
        border-right: 1px solid #1B3E57 !important;
        margin: 0 !important;
        padding: 0 !important;
        z-index: 999990 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarResizeHandle"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarResizeHandle"] {
        display: none !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarContent"],
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarUserContent"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarUserContent"],
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarUserContent"] > div,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarUserContent"] > div,
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stVerticalBlock"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stVerticalBlock"],
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stElementContainer"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stElementContainer"] {
        width: 100% !important;
        min-width: 0 !important;
        max-width: 100% !important;
        overflow: visible !important;
        pointer-events: auto !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarUserContent"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stSidebarUserContent"] {
        padding: 18px 0 16px 0 !important;
    }
    .stApp:has(section[data-testid="stSidebar"][data-collapsed="true"]) .block-container,
    .stApp:has(section[data-testid="stSidebar"][aria-expanded="false"]) .block-container {
        max-width: 100% !important;
        padding-left: var(--sp-6) !important;
        padding-right: var(--sp-6) !important;
    }

    /* Mini-rail Brand */
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-brand,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-brand {
        justify-content: center !important;
        padding: 1px 0 22px 0 !important;
        gap: 0 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-mark,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-mark {
        width: 32px !important;
        height: 32px !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-wordmark,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-wordmark {
        display: none !important;
    }

    /* Mini-rail Navigation Icon Buttons (42x42 centered + right-side hover tooltips) */
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] {
        align-items: center !important;
        gap: 6px !important;
        padding: 0 !important;
        margin: 0 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div {
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        width: 100% !important;
        padding: 0 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioOption"],
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"] {
        width: 42px !important;
        min-width: 42px !important;
        max-width: 42px !important;
        height: 42px !important;
        padding: 0 !important;
        margin: 0 auto !important;
        border-radius: 10px !important;
        justify-content: center !important;
        align-items: center !important;
        position: relative !important;
        overflow: visible !important;
        pointer-events: auto !important;
        gap: 0 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] > div,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioOption"] > div {
        width: auto !important;
        justify-content: center !important;
        gap: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] > div::before,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioOption"] > div::before {
        width: 18px !important;
        height: 18px !important;
        background-size: 18px 18px !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"] [data-testid="stMarkdownContainer"],
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] {
        display: none !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(1)::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(1)::after {
        left: 18px;
        right: 18px;
        bottom: -8px;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(5)::before,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(5)::before {
        left: 18px;
        right: 18px;
        top: -7px;
    }
    /* Mini-rail Nav Hover Tooltips */
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_help button:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_help button:hover::after,
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_reset button:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_reset button:hover::after {
        position: absolute;
        left: calc(100% + 14px);
        top: 50%;
        transform: translateY(-50%);
        background: #0B2233;
        color: #FFFFFF;
        border: 1px solid rgba(131, 231, 222, 0.30);
        border-radius: 8px;
        padding: 5px 10px;
        font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 600;
        line-height: 1.15rem;
        white-space: nowrap;
        box-shadow: 0 6px 18px rgba(7, 22, 34, 0.35);
        pointer-events: none;
        z-index: 1000005;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(1) [data-testid="stRadioOption"]:hover::after {
        content: "Overview";
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(2) [data-testid="stRadioOption"]:hover::after {
        content: "Explorer";
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(3) [data-testid="stRadioOption"]:hover::after {
        content: "Detail";
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(4) [data-testid="stRadioOption"]:hover::after {
        content: "Sensitivity";
    }
    section[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stRadioGroup"] > div:nth-child(5) [data-testid="stRadioOption"]:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] [data-testid="stRadioGroup"] > div:nth-child(5) [data-testid="stRadioOption"]:hover::after {
        content: "Input Data";
    }

    /* Mini-rail Bottom Status Dot + 42x42 Icon Actions */
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-status,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-status {
        border-top: 1px solid rgba(220, 241, 243, 0.11);
        padding: 10px 0 6px 0;
        margin: 0 16px 4px 16px;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-status-rows,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-status-rows {
        display: none !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .nusa-sb-status-compact,
    section[data-testid="stSidebar"][aria-expanded="false"] .nusa-sb-status-compact {
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .stButton,
    section[data-testid="stSidebar"][aria-expanded="false"] .stButton,
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_reset [data-testid="stTooltipIcon"],
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_reset [data-testid="stTooltipIcon"],
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_reset .stTooltipHoverTarget,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_reset .stTooltipHoverTarget {
        display: flex !important;
        justify-content: center !important;
        align-items: center !important;
        width: 100% !important;
        overflow: visible !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_help,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_help {
        margin-bottom: 6px !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .stButton button,
    section[data-testid="stSidebar"][aria-expanded="false"] .stButton button {
        width: 42px !important;
        min-width: 42px !important;
        max-width: 42px !important;
        height: 42px !important;
        min-height: 42px !important;
        padding: 0 !important;
        margin: 0 auto !important;
        border-radius: 10px !important;
        justify-content: center !important;
        align-items: center !important;
        gap: 0 !important;
        position: relative !important;
        overflow: visible !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .stButton button > div,
    section[data-testid="stSidebar"][aria-expanded="false"] .stButton button > div {
        display: none !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_help button::before,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_help button::before,
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_reset button::before,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_reset button::before {
        width: 18px !important;
        height: 18px !important;
        background-size: 18px 18px !important;
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_help button:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_help button:hover::after {
        content: "Bantuan";
    }
    section[data-testid="stSidebar"][data-collapsed="true"] .st-key-btn_sidebar_reset button:hover::after,
    section[data-testid="stSidebar"][aria-expanded="false"] .st-key-btn_sidebar_reset button:hover::after {
        content: "Reset to Casebook Baseline";
    }

    /* Uniform pure-white cards for ALL bordered containers (Streamlit 1.5x + legacy, no colored top/left borders) */
    .block-container div[data-testid="stLayoutWrapper"] > div[data-testid="stVerticalBlock"],
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: var(--nusa-surface) !important;
        border: 1px solid var(--nusa-border) !important;
        border-radius: var(--rad-md) !important;
        box-shadow: 0 1px 2px rgba(15, 44, 64, 0.03) !important;
    }

    /* Tabs */
    div[data-baseweb="tab-list"] {
        gap: var(--sp-1);
        border-bottom: 1px solid var(--nusa-border);
        padding-bottom: 2px;
    }
    button[data-baseweb="tab"] {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        font-size: var(--fs-md) !important;
        font-weight: 500 !important;
        color: var(--text-muted) !important;
        padding: var(--sp-2) var(--sp-3) !important;
        border-radius: var(--rad-sm) var(--rad-sm) 0 0 !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: var(--text-primary) !important;
        font-weight: 700 !important;
        border-bottom: 2px solid var(--nusa-turquoise) !important;
    }

    /* Native Metrics aligned to 4-size scale */
    div[data-testid="stMetric"] {
        background: var(--nusa-surface);
        border: 1px solid var(--nusa-border);
        border-radius: var(--rad-md);
        padding: var(--sp-3) var(--sp-4);
    }
    div[data-testid="stMetricLabel"] {
        font-size: var(--fs-sm) !important;
        color: var(--text-muted) !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: var(--fs-lg) !important;
        color: var(--text-primary) !important;
        font-weight: 700 !important;
    }

    /* Page Header */
    .nusa-title {
        font-size: var(--fs-lg);
        font-weight: 700;
        color: var(--text-primary);
        letter-spacing: -0.015em;
        line-height: 1.75rem;
        margin: 0;
    }
    .nusa-subtitle {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        line-height: 1.15rem;
        margin: 2px 0 0 0;
    }
    .nusa-dataset-meta {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        white-space: nowrap;
        line-height: var(--ctrl-h);
    }
    .nusa-dataset-meta b {
        color: var(--text-primary);
        font-weight: 600;
    }

    /* Reusable Card & Header Primitives */
    .nusa-card {
        background: var(--nusa-surface);
        border: 1px solid var(--nusa-border);
        border-radius: var(--rad-md);
        padding: var(--sp-4);
        min-height: 128px;
        height: 100%;
    }
    .nusa-card-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: var(--sp-2);
        margin-bottom: var(--sp-2);
    }
    .nusa-card-title {
        font-size: var(--fs-md);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.25rem;
    }
    .nusa-card-meta {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        white-space: nowrap;
    }

    /* Hero & KPI Typography */
    .nusa-hero-num {
        font-size: var(--fs-xl);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 2.1rem;
        letter-spacing: -0.02em;
    }
    .nusa-hero-unit {
        font-size: var(--fs-md);
        font-weight: 500;
        color: var(--text-muted);
        margin-left: var(--sp-1);
    }
    .nusa-kpi-label {
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
        line-height: 1rem;
    }
    .nusa-kpi-num {
        font-size: var(--fs-lg);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.65rem;
        margin: var(--sp-1) 0 2px 0;
        font-variant-numeric: tabular-nums;
    }
    .nusa-kpi-sub {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        line-height: 1rem;
    }

    /* Visual progress track with safe/unsafe zone split, target marker & baseline dot */
    .nusa-track-wrap {
        position: relative;
        height: 18px;
        margin: var(--sp-2) 0 var(--sp-2) 0;
        display: flex;
        align-items: center;
    }
    .nusa-track-bg {
        width: 100%;
        height: 12px;
        background: #E6F0F3;
        border-radius: 6px;
        position: relative;
        overflow: visible;
    }
    .nusa-track-fill {
        height: 5px;
        border-radius: var(--rad-pill);
        position: absolute;
        left: 0;
        top: 3.5px;
        z-index: 2;
    }
    .nusa-track-target {
        position: absolute;
        top: -3px;
        width: 2px;
        height: 18px;
        background: var(--nusa-night);
        border-radius: 2px;
        z-index: 3;
    }
    .nusa-track-base {
        position: absolute;
        top: 1px;
        width: 10px;
        height: 10px;
        border-radius: 50%;
        background: #FFFFFF;
        border: 2px solid #64748B;
        transform: translateX(-50%);
        z-index: 4;
    }

    /* Exception-Only Badges (strictly for errors, failures, warnings, or custom overrides) */
    .nusa-ex-badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: var(--rad-pill);
        font-size: var(--fs-sm);
        font-weight: 600;
        line-height: 1.1rem;
        white-space: nowrap;
    }
    .nusa-ex-err {
        background: #FEF2F2;
        color: var(--status-err);
        border: 1px solid #FECACA;
    }
    .nusa-ex-warn {
        background: var(--nusa-ivory);
        color: var(--nusa-gold-deep);
        border: 1px solid var(--nusa-champagne);
    }

    /* Reusable Key-Value List & Progress Rows */
    .nusa-kv-row {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: var(--sp-2);
        padding: 6px 0;
        border-bottom: 1px solid #F1F6F8;
        font-size: var(--fs-sm);
    }
    .nusa-kv-row:last-child { border-bottom: none; }
    .nusa-kv-k { color: var(--text-muted); }
    .nusa-kv-v {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        text-align: right;
    }

    .nusa-prog-row {
        margin-bottom: var(--sp-2);
    }
    .nusa-prog-row:last-child { margin-bottom: 0; }
    .nusa-prog-head {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        font-size: var(--fs-sm);
        margin-bottom: 4px;
    }
    .nusa-prog-track {
        height: 6px;
        background: #E6F0F3;
        border-radius: var(--rad-pill);
        overflow: hidden;
    }
    .nusa-prog-fill {
        height: 6px;
        border-radius: var(--rad-pill);
    }

    /* Unified Single Skeleton Component */
    @keyframes nusaShimmer {
        0% { background-position: 200% 0; }
        100% { background-position: -200% 0; }
    }
    .nusa-skel-wrap {
        background: transparent;
        border: none;
        padding: var(--sp-2) 0;
        display: flex;
        flex-direction: column;
        justify-content: center;
        gap: var(--sp-2);
    }
    .nusa-skel-bar {
        height: 12px;
        border-radius: 6px;
        background: linear-gradient(90deg, #EDF4F7 25%, #E1EDF2 50%, #EDF4F7 75%);
        background-size: 200% 100%;
        animation: nusaShimmer 1.6s infinite linear;
    }
    .nusa-skel-note {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        margin-top: var(--sp-1);
    }

    /* Port sequence chips */
    .nusa-port-chip {
        display: inline-block;
        padding: 2px 6px;
        border-radius: 5px;
        font-size: var(--fs-sm);
        font-weight: 700;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        background: #EEF5F7;
        color: var(--text-primary);
    }
    .nusa-port-hub {
        background: var(--nusa-night);
        color: #FFFFFF;
    }
    .nusa-sep {
        display: inline-flex;
        vertical-align: middle;
        margin: 0 2px;
        color: #94A3B8;
    }

    /* Dark Night Teal Summary Banner */
    .nusa-dark-banner {
        background: linear-gradient(135deg, #0F2C40 0%, #164059 70%, #1B5069 100%);
        color: #FFFFFF;
        border-radius: var(--rad-md);
        padding: var(--sp-5);
        margin: 0 !important;
        box-sizing: border-box !important;
        flex: 1 1 auto;
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .nusa-dark-banner .banner-title {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: var(--fs-md);
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: var(--sp-2);
    }
    .nusa-gold-diamond {
        display: inline-block;
        width: 6px;
        height: 6px;
        background: var(--nusa-gold);
        transform: rotate(45deg);
        flex-shrink: 0;
    }
    .nusa-dark-banner .body-txt {
        font-size: var(--fs-md);
        color: #DCECF2;
        line-height: 1.5;
        margin-bottom: var(--sp-4);
    }
    .nusa-dark-subgrid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: var(--sp-3);
    }
    .nusa-dark-subgrid-4 {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: var(--sp-3);
    }
    .nusa-dark-subtile {
        background: rgba(255, 255, 255, 0.07);
        border: 1px solid rgba(131, 231, 222, 0.16);
        border-radius: var(--rad-sm);
        padding: var(--sp-3);
    }
    .nusa-dark-subgrid .nusa-dark-subtile:first-child {
        border-color: rgba(232, 189, 85, 0.28);
        box-shadow: inset 0 1px 0 rgba(232, 189, 85, 0.14);
    }
    .nusa-dark-subtile .lbl {
        font-size: var(--fs-sm);
        color: #9BC4D2;
        font-weight: 600;
    }
    .nusa-dark-subtile .val {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-lg);
        font-weight: 700;
        color: #FFFFFF;
        margin-top: 2px;
        font-variant-numeric: tabular-nums;
    }
    .nusa-dark-subtile .sub {
        font-size: var(--fs-sm);
        color: #83E7DE;
        margin-top: 2px;
    }

    /* Circular KPI Ring */
    .nusa-ring-wrap {
        display: flex;
        align-items: center;
        gap: var(--sp-3);
        background: #F6FAFB;
        border: 1px solid var(--nusa-border);
        border-radius: var(--rad-md);
        padding: var(--sp-3) var(--sp-4);
        margin-bottom: var(--sp-3);
    }
    .nusa-ring-wrap-fail {
        background: #FEF6F6;
        border-color: #FECACA;
    }
    .nusa-ring {
        width: 48px;
        height: 48px;
        border-radius: 50%;
        border: 3px solid var(--nusa-turquoise);
        display: flex;
        align-items: center;
        justify-content: center;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-weight: 700;
        font-size: var(--fs-md);
        color: var(--text-primary);
        flex-shrink: 0;
        background: #FFFFFF;
        font-variant-numeric: tabular-nums;
    }
    .nusa-ring-fail {
        border-color: var(--status-err);
        color: var(--status-err);
    }

    /* Neutral card classes (compatibility with zero colored borders) */
    .dss-highlight-bar,
    .dss-context-card,
    .fin-card,
    .kpi-card {
        background: var(--nusa-surface);
        border: 1px solid var(--nusa-border);
        border-radius: var(--rad-md);
        padding: var(--sp-3) var(--sp-4);
        height: 100%;
    }
    .dss-context-label,
    .fin-label,
    .kpi-title {
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
        margin-bottom: var(--sp-1);
    }
    .dss-context-value,
    .fin-num,
    .kpi-value {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-lg);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.65rem;
        font-variant-numeric: tabular-nums;
    }
    .dss-context-sub,
    .kpi-meta {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        margin-top: 2px;
    }
    .fin-delta-pos { font-size: var(--fs-sm); color: var(--status-pos); font-weight: 600; }
    .fin-delta-neg { font-size: var(--fs-sm); color: var(--status-err); font-weight: 600; }
    .fin-delta-neu { font-size: var(--fs-sm); color: var(--text-muted); font-weight: 400; }

    /* Unified Stat Strip */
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
        min-height: 88px;
        height: 100%;
        box-sizing: border-box;
        margin: 0 !important;
        display: flex;
        flex-direction: column;
        justify-content: center;
    }
    .nusa-stat-lbl {
        font-size: var(--fs-sm);
        line-height: 1rem;
        font-weight: 600;
        color: var(--text-muted);
        margin-bottom: var(--sp-1);
    }
    .nusa-stat-val {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-lg);
        line-height: 1.65rem;
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-stat-sub {
        font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
        font-size: var(--fs-sm);
        line-height: 1rem;
        color: var(--text-muted);
        margin-top: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }

    /* Visual-First Overview Hero Primitives */
    .nusa-hero-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: var(--sp-3);
        margin-bottom: var(--sp-3);
    }
    .nusa-hero-comp {
        background: #F6FAFB;
        border: 1px solid #EAF2F5;
        border-radius: var(--rad-sm);
        padding: var(--sp-3);
        margin-bottom: var(--sp-3);
    }
    .nusa-hero-comp-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: var(--fs-sm);
        color: var(--text-muted);
        margin-bottom: var(--sp-2);
    }
    .nusa-hero-bars {
        position: relative;
        display: flex;
        flex-direction: column;
        gap: var(--sp-2);
    }
    .nusa-hero-bar-row {
        display: grid;
        grid-template-columns: 74px 1fr 78px;
        align-items: center;
        gap: var(--sp-2);
        font-size: var(--fs-sm);
    }
    .nusa-hero-bar-track {
        position: relative;
        height: 12px;
        background: #E6F0F3;
        border-radius: 6px;
        overflow: visible;
    }
    .nusa-hero-bar-fill {
        position: absolute;
        left: 0;
        top: 3px;
        height: 6px;
        border-radius: var(--rad-pill);
        z-index: 2;
    }
    .nusa-hero-bar-tgt {
        position: absolute;
        top: -3px;
        bottom: -3px;
        width: 2px;
        background: var(--nusa-night);
        border-radius: 2px;
        z-index: 3;
    }
    .nusa-hero-gauges {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: var(--sp-2);
        margin-bottom: var(--sp-3);
    }
    .nusa-hero-gauge {
        background: #F6FAFB;
        border: 1px solid #EAF2F5;
        border-radius: var(--rad-sm);
        padding: var(--sp-2) var(--sp-1);
        display: flex;
        flex-direction: column;
        align-items: center;
        text-align: center;
        gap: var(--sp-1);
    }
    .nusa-hero-gauge-lbl {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        font-weight: 500;
        line-height: 1rem;
        white-space: nowrap;
    }
    .nusa-hero-routes {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        gap: var(--sp-2);
        margin-bottom: var(--sp-3);
    }
    .nusa-hero-route-chip {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: var(--sp-2);
        background: #F6FAFB;
        border: 1px solid #EAF2F5;
        border-radius: var(--rad-sm);
        padding: 6px 10px;
        font-size: var(--fs-sm);
    }

    /* Rute Aktif Table & Summary Strip */
    .nusa-route-wrap {
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        height: 100%;
    }
    .nusa-route-grid {
        display: grid;
        grid-template-columns: 0.44fr 3.2fr 0.66fr 0.58fr 0.50fr 0.58fr 0.78fr;
        align-items: center;
        gap: 6px;
        font-size: var(--fs-sm);
    }
    .nusa-route-head {
        color: var(--text-muted);
        font-weight: 600;
        padding: 2px 0 8px 0;
        border-bottom: 1.5px solid var(--nusa-border);
    }
    .nusa-route-row {
        padding: 13px 0;
        border-bottom: 1px solid #EEF5F7;
    }
    .nusa-route-row:last-child {
        border-bottom: none;
    }
    .nusa-route-summary {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: var(--sp-2);
        margin-top: var(--sp-3);
    }
    .nusa-route-sum-tile {
        background: #F6FAFB;
        border: 1px solid #EAF2F5;
        border-radius: var(--rad-sm);
        padding: 8px 10px;
    }
    .nusa-route-legend {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 14px;
        font-size: var(--fs-sm);
        color: var(--text-muted);
        margin-top: var(--sp-2);
        padding-top: var(--sp-2);
        border-top: 1px solid #EEF5F7;
    }

    /* KPI Scorecard Visual Attainment Bars with Safe-Zone Split */
    .nusa-sc-row {
        padding: 6px 0;
        border-bottom: 1px solid #F1F6F8;
    }
    .nusa-sc-row-compact {
        padding: 4px 0;
    }
    .nusa-sc-row:last-child {
        border-bottom: none;
    }
    .nusa-sc-head {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: var(--sp-2);
        font-size: var(--fs-sm);
        margin-bottom: 4px;
    }
    .nusa-sc-track {
        position: relative;
        height: 11px;
        background: #E6F0F3;
        border-radius: 6px;
        overflow: visible;
    }
    .nusa-sc-fill {
        position: absolute;
        left: 0;
        top: 3px;
        height: 5px;
        border-radius: var(--rad-pill);
        z-index: 2;
    }
    .nusa-sc-tgt {
        position: absolute;
        top: -3px;
        bottom: -3px;
        width: 2px;
        background: var(--nusa-night);
        border-radius: 2px;
        z-index: 3;
    }
    .nusa-sc-legend {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
        font-size: var(--fs-sm);
        color: var(--text-muted);
        margin-top: 8px;
    }
    .nusa-sc-swatch {
        display: inline-block;
        width: 10px;
        height: 8px;
        border-radius: 2px;
        vertical-align: middle;
        margin-right: 4px;
    }

    /* =====================================================================
       CONFIGURATION EXPLORER: RANKING LEADERBOARD & COMPARISON MATRIX
       ===================================================================== */
    .nusa-rchip-group {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 4px;
    }
    .nusa-rchip {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 2px 6px;
        border-radius: 6px;
        background: #F6FAFB;
        border: 1px solid #DCE7EC;
        font-size: var(--fs-sm);
        line-height: 1.15rem;
        color: var(--text-primary);
        white-space: nowrap;
    }
    .nusa-rchip-code {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-weight: 700;
        color: var(--text-primary);
    }
    .nusa-rchip-meta {
        font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
        font-weight: 500;
        color: var(--text-muted);
    }
    .nusa-rdot {
        width: 7px;
        height: 7px;
        border-radius: 50%;
        display: inline-block;
        flex-shrink: 0;
    }

    /* Ranking Leaderboard Table */
    .nusa-rank-scroll {
        max-height: 440px;
        overflow-y: auto;
        overflow-x: hidden;
        border: 1px solid #E4EEF2;
        border-radius: 10px;
        background: #FFFFFF;
        margin: 4px 0 12px 0;
    }
    .stMarkdown table.nusa-rank-tbl,
    table.nusa-rank-tbl {
        width: 100% !important;
        margin: 0 !important;
        border-collapse: collapse !important;
        border: none !important;
        table-layout: fixed;
    }
    .stMarkdown table.nusa-rank-tbl thead th,
    table.nusa-rank-tbl thead th {
        position: sticky;
        top: 0;
        z-index: 2;
        background: #F6FAFB !important;
        border: none !important;
        border-bottom: 1.5px solid #DCE7EC !important;
        padding: 10px 8px !important;
        font-family: 'Inter', 'Plus Jakarta Sans', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
        text-align: left;
        white-space: nowrap;
    }
    .stMarkdown table.nusa-rank-tbl thead th.r-num,
    .stMarkdown table.nusa-rank-tbl tbody td.r-num,
    table.nusa-rank-tbl thead th.r-num,
    table.nusa-rank-tbl tbody td.r-num {
        text-align: right;
    }
    .stMarkdown table.nusa-rank-tbl thead th.r-ctr,
    .stMarkdown table.nusa-rank-tbl tbody td.r-ctr,
    table.nusa-rank-tbl thead th.r-ctr,
    table.nusa-rank-tbl tbody td.r-ctr {
        text-align: center;
        padding-left: 6px !important;
        padding-right: 6px !important;
    }
    .stMarkdown table.nusa-rank-tbl tbody td,
    table.nusa-rank-tbl tbody td {
        padding: 10px 8px !important;
        border: none !important;
        border-bottom: 1px solid #EEF5F7 !important;
        vertical-align: middle;
        font-size: var(--fs-sm);
        color: var(--text-primary);
        background: #FFFFFF;
        overflow: hidden;
    }
    .stMarkdown table.nusa-rank-tbl tbody tr:last-child td,
    table.nusa-rank-tbl tbody tr:last-child td {
        border-bottom: none !important;
    }
    .stMarkdown table.nusa-rank-tbl tbody tr:hover td,
    table.nusa-rank-tbl tbody tr:hover td {
        background: #F8FCFD;
    }
    .stMarkdown table.nusa-rank-tbl tbody tr.nusa-rank-top1 td,
    table.nusa-rank-tbl tbody tr.nusa-rank-top1 td {
        background: #F4FAFA;
    }
    .stMarkdown table.nusa-rank-tbl tbody tr.nusa-rank-top1:hover td,
    table.nusa-rank-tbl tbody tr.nusa-rank-top1:hover td {
        background: #ECF7F8;
    }
    .nusa-rank-pill {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-width: 30px;
        padding: 2px 7px;
        border-radius: var(--rad-pill);
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 700;
        line-height: 1.15rem;
        font-variant-numeric: tabular-nums;
    }
    .nusa-rank-pill-1,
    .nusa-rank-badge-1 {
        background: var(--nusa-night);
        color: #FFFFFF;
        border: 1.5px solid var(--nusa-gold);
        box-shadow: 0 0 0 2px rgba(232, 189, 85, 0.16);
    }
    .nusa-rank-pill-top {
        background: #E6F5F6;
        color: var(--nusa-night);
        border: 1px solid #C6E6E8;
    }
    .nusa-rank-pill-muted {
        background: #EEF5F7;
        color: var(--text-secondary);
        border: 1px solid #DCE7EC;
    }
    .nusa-rank-num {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
        font-variant-numeric: tabular-nums;
    }
    .nusa-rank-sub {
        display: flex;
        align-items: center;
        gap: 6px;
        margin-top: 4px;
        font-size: var(--fs-sm);
        color: var(--text-muted);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .nusa-rank-id {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-weight: 600;
        color: var(--text-secondary);
        font-variant-numeric: tabular-nums;
    }
    .nusa-rank-val {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-md);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.2rem;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-rank-val-sm {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 700;
        color: var(--text-primary);
        line-height: 1.15rem;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-rank-delta {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        line-height: 1.05rem;
        margin-top: 2px;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-fleet-cell {
        display: flex;
        align-items: center;
        gap: 5px;
    }
    .nusa-fleet-ico {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 24px;
        height: 20px;
        border-radius: 6px;
        background: var(--nusa-night);
        flex-shrink: 0;
    }
    .nusa-micro-track {
        height: 5px;
        background: #E6F0F3;
        border-radius: var(--rad-pill);
        overflow: hidden;
        margin-top: 4px;
    }
    .nusa-micro-fill {
        height: 5px;
        border-radius: var(--rad-pill);
    }
    .nusa-kpi-ok {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 3px;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-sm);
        font-weight: 700;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }

    /* Side-by-Side Comparison Matrix */
    .nusa-cmp-wrap {
        border: 1px solid #E4EEF2;
        border-radius: 10px;
        overflow: hidden;
        background: #FFFFFF;
        margin: 8px 0 12px 0;
    }
    .stMarkdown table.nusa-cmp-tbl,
    table.nusa-cmp-tbl {
        width: 100% !important;
        margin: 0 !important;
        border-collapse: collapse !important;
        border: none !important;
        table-layout: fixed;
    }
    .stMarkdown table.nusa-cmp-tbl thead th,
    table.nusa-cmp-tbl thead th {
        background: #F6FAFB !important;
        border: none !important;
        border-bottom: 1.5px solid #DCE7EC !important;
        border-left: 1px solid #E8F0F3 !important;
        padding: 12px !important;
        vertical-align: top;
        text-align: left;
    }
    .stMarkdown table.nusa-cmp-tbl thead th:first-child,
    table.nusa-cmp-tbl thead th:first-child {
        border-left: none !important;
        vertical-align: bottom;
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
    }
    .stMarkdown table.nusa-cmp-tbl thead th.nusa-cmp-lead,
    table.nusa-cmp-tbl thead th.nusa-cmp-lead {
        background: #ECF7F8 !important;
    }
    .nusa-cmp-plan-top {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 6px;
        margin-bottom: 8px;
    }
    .nusa-cmp-plan-id {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-md);
        font-weight: 700;
        color: var(--text-primary);
        white-space: nowrap;
    }
    .nusa-cmp-wins {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        font-size: var(--fs-sm);
        font-weight: 600;
        color: var(--text-muted);
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
    }
    .nusa-cmp-wins-lead,
    .nusa-cmp-head-leader {
        color: var(--nusa-gold-deep);
        font-weight: 700;
        background: var(--nusa-ivory);
        border: 1px solid var(--nusa-champagne);
        border-radius: var(--rad-pill);
        padding: 2px 8px;
        line-height: 1.1rem;
    }
    .nusa-cmp-wins-lead svg,
    .nusa-cmp-leader-star {
        color: var(--nusa-gold-deep);
    }
    .nusa-cmp-plan-meta {
        margin-top: 6px;
        font-size: var(--fs-sm);
        color: var(--text-muted);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .stMarkdown table.nusa-cmp-tbl tbody td,
    table.nusa-cmp-tbl tbody td {
        padding: 10px 12px !important;
        border: none !important;
        border-bottom: 1px solid #EEF5F7 !important;
        border-left: 1px solid #EEF5F7 !important;
        vertical-align: middle;
        background: #FFFFFF;
    }
    .stMarkdown table.nusa-cmp-tbl tbody td:first-child,
    table.nusa-cmp-tbl tbody td:first-child {
        border-left: none !important;
        background: #FFFFFF;
    }
    .stMarkdown table.nusa-cmp-tbl tbody tr:last-child td,
    table.nusa-cmp-tbl tbody tr:last-child td {
        border-bottom: none !important;
    }
    .stMarkdown table.nusa-cmp-tbl tbody td.nusa-cmp-win,
    table.nusa-cmp-tbl tbody td.nusa-cmp-win {
        background: #ECFDF5 !important;
    }
    .nusa-cmp-metric-lbl {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-md);
        font-weight: 600;
        color: var(--text-primary);
        line-height: 1.2rem;
    }
    .nusa-cmp-metric-unit {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        line-height: 1.05rem;
        margin-top: 2px;
    }
    .nusa-cmp-val-row {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        gap: 6px;
    }
    .nusa-cmp-val {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
        font-size: var(--fs-md);
        font-weight: 600;
        color: var(--text-primary);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-cmp-win .nusa-cmp-val {
        font-weight: 700;
        color: var(--nusa-night);
    }
    .nusa-cmp-delta {
        font-size: var(--fs-sm);
        color: var(--text-muted);
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
    }
    .nusa-cmp-bar-bg {
        height: 5px;
        background: #E6F0F3;
        border-radius: var(--rad-pill);
        overflow: hidden;
        margin-top: 6px;
    }
    .nusa-cmp-win .nusa-cmp-bar-bg {
        background: #D1EFE3;
    }
    .nusa-cmp-bar-fill {
        height: 5px;
        border-radius: var(--rad-pill);
    }

    /* =====================================================================
       DATA-ONLY ANIMATIONS (950ms crisp ease-out, zero card movement / 0px CLS)
       ===================================================================== */
    @keyframes nusaBarGrow {
        from { transform: scaleX(0); }
        to { transform: scaleX(1); }
    }
    @keyframes nusaBarGrowY {
        from { transform: scaleY(0); }
        to { transform: scaleY(1); }
    }
    @keyframes nusaDonutSweep {
        from { stroke-dashoffset: var(--nusa-donut-circ, 160); }
        to { stroke-dashoffset: var(--nusa-donut-offset, 0); }
    }
    @keyframes nusaScatterPop {
        from { transform: scale(0); opacity: 0; }
        to { transform: scale(1); opacity: 1; }
    }
    .nusa-bar-anim {
        transform-origin: left center;
        animation: nusaBarGrow 920ms cubic-bezier(0.16, 1, 0.3, 1) both;
    }
    .nusa-bar-anim-y {
        transform-origin: center bottom;
        animation: nusaBarGrowY 920ms cubic-bezier(0.16, 1, 0.3, 1) both;
    }
    .nusa-donut-anim {
        animation: nusaDonutSweep 960ms cubic-bezier(0.16, 1, 0.3, 1) both;
    }
    .nusa-scatter-anim {
        transform-box: fill-box;
        transform-origin: center;
        animation: nusaScatterPop 780ms cubic-bezier(0.16, 1, 0.3, 1) both;
    }

    /* Non-throttled 1x1 invisible animation runtime iframe (0px layout/flex gap, never visibility:hidden) */
    div[data-testid="stElementContainer"]:has(iframe[height="1"]),
    div[data-testid="stElementContainer"]:has(iframe[height="0"]) {
        position: fixed !important;
        bottom: 0 !important;
        right: 0 !important;
        width: 1px !important;
        height: 1px !important;
        min-height: 0 !important;
        max-height: 1px !important;
        margin: 0 !important;
        padding: 0 !important;
        border: 0 !important;
        opacity: 0 !important;
        overflow: hidden !important;
        pointer-events: none !important;
        z-index: -1 !important;
    }
    div[data-testid="stElementContainer"]:has(iframe[height="1"]) > iframe,
    div[data-testid="stElementContainer"]:has(iframe[height="0"]) > iframe {
        width: 1px !important;
        height: 1px !important;
        min-height: 0 !important;
        border: 0 !important;
    }
</style>
"""

ANIMATED_PAGES: frozenset[str] = frozenset(
    {
        "Overview",
        "Configuration Explorer",
        "Solution Detail",
        "Sensitivity Analysis",
    }
)


_RUN_ANIM_SLOTS: dict[int, tuple[int, str, object, object]] = {}


def get_anim_token() -> int:
    """Return the monotonic animation trigger token for the current session."""
    return int(st.session_state.get("nusa_anim_token", 1))


def bump_anim_token(reason: str = "sim") -> int:
    """Increment the session animation trigger token and immediately replace the CSS mask slot on mid-run bumps."""
    nxt = get_anim_token() + 1
    st.session_state["nusa_anim_token"] = nxt
    st.session_state["nusa_anim_reason"] = str(reason)
    if str(reason) not in ("nav", "reset"):
        slot_rec = _RUN_ANIM_SLOTS.get(threading.get_ident())
        cur_run_id = int(st.session_state.get("_nusa_script_run_id", 0))
        if (
            slot_rec is not None
            and slot_rec[0] == cur_run_id
            and slot_rec[1] in ANIMATED_PAGES
            and st.session_state.get("_nusa_css_emitted_page") == slot_rec[1]
        ):
            page_name, css_slot = slot_rec[1], slot_rec[2]
            css_slot.markdown(_build_css_animation_sheet(page_name, nxt), unsafe_allow_html=True)
            st.session_state["_nusa_css_emitted_token"] = nxt
            st.session_state["_nusa_css_emitted_page"] = page_name
    return nxt


def _build_css_animation_sheet(page_name: str, token: int) -> str:
    """
    Pure CSS token-keyed @keyframes injected directly into the main Streamlit DOM
    BEFORE page content mounts so bars, donuts, and countable numbers start from 0
    on Frame 0 with zero flash of final values:
    - Replays cleanly ONLY when `token` increments (page switch or new simulation/optimization)
      or when a newly mounted `st.tabs` panel enters the DOM.
    - Does NOT replay on filter typing or slider drags (same `token`).
    - Keys the number mask and live reveal to `data-nusa-live-tok="{t}"` so recycled DOM
      nodes from an earlier token are immediately masked on mid-run token bumps, while
      guaranteeing reveal to `opacity: 1` within 1800ms even if JS were ever blocked.
    - Cards stay completely stationary (zero layout shift); ONLY data elements animate.
    """
    t = int(token)
    is_sens = page_name == "Sensitivity Analysis"
    bar_kf = f"nusaBarX_{t}"
    bar_r_kf = f"nusaBarXR_{t}"
    donut_kf = f"nusaDonut_{t}"
    num_mask_kf = f"nusaNumMask_{t}"
    pl_bar_kf = f"nusaPlBarX_{t}" if is_sens else f"nusaPlBarY_{t}"
    pl_bar_from = "scaleX(0)" if is_sens else "scaleY(0)"
    pl_bar_to = "scaleX(1)" if is_sens else "scaleY(1)"
    pl_bar_origin = "left center" if is_sens else "center bottom"
    pl_pie_kf = f"nusaPlPie_{t}"
    pl_dot_kf = f"nusaPlDot_{t}"
    ease_out = "cubic-bezier(0.16,1,0.3,1)"
    live_attr = f'[data-nusa-live-tok="{t}"]'
    num_mask_selectors = (
        f".nusa-count:not({live_attr}),"
        f".nusa-hero-num:not({live_attr}),"
        f".nusa-kpi-num:not({live_attr}),"
        f".nusa-stat-val:not({live_attr}),"
        f".nusa-dark-subtile .val:not({live_attr}),"
        f".nusa-ring:not({live_attr}),"
        f".nusa-donut-svg text:first-of-type:not({live_attr}),"
        f".nusa-hero-gauge svg text:first-of-type:not({live_attr})"
    )
    table_exempt_selectors = (
        ":is(table,tbody,td,th) :is("
        ".nusa-count,.nusa-hero-num,.nusa-kpi-num,.nusa-stat-val,"
        ".nusa-dark-subtile .val,.nusa-ring,"
        ".nusa-donut-svg text:first-of-type,.nusa-hero-gauge svg text:first-of-type)"
    )
    return (
        "<style>"
        f"@keyframes {bar_kf}{{from{{transform:scaleX(0);}}to{{transform:scaleX(1);}}}}"
        f"@keyframes {bar_r_kf}{{from{{transform:scaleX(0);}}to{{transform:scaleX(1);}}}}"
        f"@keyframes {donut_kf}{{from{{stroke-dashoffset:var(--nusa-dash,160px);}}to{{stroke-dashoffset:0;}}}}"
        f"@keyframes {num_mask_kf}{{0%,85%{{opacity:0;}}100%{{opacity:1;}}}}"
        f"@keyframes {pl_bar_kf}{{from{{transform:{pl_bar_from};}}to{{transform:{pl_bar_to};}}}}"
        f"@keyframes {pl_pie_kf}{{from{{transform:scale(0.76) rotate(-32deg);opacity:0;}}to{{transform:scale(1) rotate(0deg);opacity:1;}}}}"
        f"@keyframes {pl_dot_kf}{{from{{opacity:0;}}to{{opacity:1;}}}}"
        f"{num_mask_selectors}{{"
        f"animation:{num_mask_kf} 1800ms linear 0ms both;"
        "}"
        f"{table_exempt_selectors}{{"
        "animation:none !important;opacity:1 !important;"
        "}"
        f"{live_attr}{{"
        "animation:none !important;opacity:1 !important;transition:opacity 140ms ease-out;"
        "}"
        ".nusa-track-fill,.nusa-sc-fill,.nusa-prog-fill,.nusa-hero-bar-fill,"
        ".nusa-micro-fill,.nusa-cmp-bar-fill,.nusa-sd-bar-fill,.nusa-sd-inline-fill,"
        ".nusa-sens-bar-fill,.nusa-rank-mbar-fill,.nusa-cmp-mbar-fill,"
        ".nusa-sd-mbar-fill,.nusa-sens-mbar-fill,.nusa-sd-seg-bar>div,.nusa-anim-bar{"
        "transform-origin:left center;"
        f"animation:{bar_kf} 920ms {ease_out} 0ms both;"
        "}"
        ".nusa-donut-arc{"
        f"animation:{donut_kf} 960ms {ease_out} 0ms both;"
        "}"
        ".js-plotly-plot .bars .point path{"
        f"transform-box:fill-box;transform-origin:{pl_bar_origin};"
        f"animation:{pl_bar_kf} 920ms {ease_out} 30ms both;"
        "}"
        ".js-plotly-plot .pielayer .trace{"
        "transform-box:fill-box;transform-origin:center center;"
        f"animation:{pl_pie_kf} 960ms {ease_out} 20ms both;"
        "}"
        ".js-plotly-plot:not([data-nusa-manual-map='1']) .scatterlayer .points path.point{"
        f"animation:{pl_dot_kf} 780ms {ease_out} 20ms both;"
        "}"
        "</style>"
    )


_ANIM_RUNTIME_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"></head><body style="margin:0;padding:0;overflow:hidden;">
<script>
(function() {
  var PAGE_NAME = __PAGE_JSON__;
  var ANIM_TOKEN = __TOKEN_JSON__;
  var LIVE_TOK = String(ANIM_TOKEN);
  var BASE_KEY = PAGE_NAME + "|" + LIVE_TOK;
  var DURATION = 950;

  var win, doc;
  try {
    win = window.parent;
    doc = win && win.document;
  } catch (e) {
    return;
  }
  if (!win || !doc) return;

  var COUNT_SELECTOR = [
    ".nusa-count",
    ".nusa-hero-num",
    ".nusa-kpi-num",
    ".nusa-stat-val",
    ".nusa-dark-subtile .val",
    ".nusa-ring",
    ".nusa-donut-svg text:first-of-type",
    ".nusa-hero-gauge svg text:first-of-type"
  ].join(",");

  function getMainRoot() {
    return doc.querySelector('[data-testid="stMain"]') || doc.body;
  }

  function hasLiveForToken(el) {
    if (!el) return false;
    try {
      return el.getAttribute("data-nusa-live-tok") === LIVE_TOK;
    } catch (e) {
      return false;
    }
  }

  function markLive(el) {
    if (!el) return;
    try {
      el.setAttribute("data-nusa-live-tok", LIVE_TOK);
      if (el.classList) {
        el.classList.add("nusa-count-live");
      } else {
        var cur = el.getAttribute("class") || "";
        if (cur.indexOf("nusa-count-live") === -1) {
          el.setAttribute("class", (cur + " nusa-count-live").trim());
        }
      }
    } catch (e) {}
  }

  function unmarkLive(el) {
    if (!el) return;
    try {
      el.removeAttribute("data-nusa-live-tok");
      if (el.classList) {
        el.classList.remove("nusa-count-live");
      } else {
        var cur = el.getAttribute("class") || "";
        el.setAttribute("class", cur.replace(/\\bnusa-count-live\\b/g, "").trim());
      }
    } catch (e) {}
  }

  function isVisible(el) {
    if (!el || !el.isConnected) return false;
    if (el.closest && el.closest("[hidden]")) return false;
    try {
      var r = el.getBoundingClientRect();
      return (r.width > 0 || r.height > 0);
    } catch (e) {
      return false;
    }
  }

  function hasUnliveVisibleCountables() {
    var root = getMainRoot();
    if (!root) return false;
    var els = root.querySelectorAll(COUNT_SELECTOR);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!isVisible(el)) continue;
      if (el.closest && el.closest("table, tbody, td, th")) continue;
      if (!hasLiveForToken(el)) return true;
    }
    return false;
  }

  function getActiveTabLabel() {
    try {
      var root = getMainRoot();
      var tabs = root.querySelectorAll('[role="tab"][aria-selected="true"]');
      if (!tabs || !tabs.length) return "";
      var parts = [];
      for (var i = 0; i < tabs.length; i++) {
        if (isVisible(tabs[i])) {
          parts.push((tabs[i].textContent || "").trim().replace(/\\s+/g, " "));
        }
      }
      return parts.join("/");
    } catch (e) {
      return "";
    }
  }

  function parseCountable(raw) {
    if (!raw) return null;
    var trimmed = raw.trim();
    if (!trimmed || trimmed.indexOf("\\u221e") !== -1) return null;
    if (/\\d+[SML]\\s*\\+/i.test(trimmed)) return null;
    var m = raw.match(/^(\\s*(?:[+\\-\\u2212]\\s*)?(?:Rp\\s*)?(?:[+\\-\\u2212]\\s*)?)([1-9]\\d{0,2}(?:\\.\\d{3})+|\\d+)(,\\d+)?(.*)$/);
    if (!m) return null;
    var prefix = m[1] || "";
    var intStr = m[2];
    var decPart = m[3] || "";
    var suffix = m[4] || "";
    var hasThousandsDot = intStr.indexOf(".") !== -1;
    var useDotDecimal = false;
    if (!hasThousandsDot && !decPart) {
      var engDec = suffix.match(/^(\\.\\d+)(.*)$/);
      if (engDec) {
        decPart = engDec[1];
        suffix = engDec[2] || "";
        useDotDecimal = true;
      }
    }
    if (/^[A-Za-z]/.test(suffix) && !/^(x|kn|hr|t|kg|jt|k|M|B)\\b/.test(suffix)) {
      return null;
    }
    var cleanInt = intStr.replace(/\\./g, "");
    var decDigits = decPart ? decPart.length - 1 : 0;
    var decNumStr = decPart ? "." + decPart.slice(1) : "";
    var target = parseFloat(cleanInt + decNumStr);
    if (!isFinite(target) || target === 0) return null;
    return {
      orig: raw,
      prefix: prefix,
      suffix: suffix,
      target: target,
      decDigits: decDigits,
      hasThousandsDot: hasThousandsDot,
      useDotDecimal: useDotDecimal
    };
  }

  function formatCounted(p, val) {
    var fixed = val.toFixed(p.decDigits);
    var parts = fixed.split(".");
    var intPart = parts[0];
    if (p.hasThousandsDot) {
      intPart = intPart.replace(/\\B(?=(\\d{3})+(?!\\d))/g, ".");
    }
    var decSep = p.useDotDecimal ? "." : ",";
    var numStr = p.decDigits > 0 ? (intPart + decSep + parts[1]) : intPart;
    return p.prefix + numStr + p.suffix;
  }

  function animateCountElement(el, animKey) {
    if (!isVisible(el)) return false;
    if (el.closest && el.closest("table, tbody, td, th")) {
      markLive(el);
      return false;
    }
    if (el.children && el.children.length > 0) {
      markLive(el);
      return false;
    }
    if (el.getAttribute("data-nusa-anim-key") === animKey) {
      markLive(el);
      return true;
    }

    // FOFN guard: never reset an already-visible un-live element (mask expired) back to 0
    if (!hasLiveForToken(el)) {
      try {
        var computedOp = parseFloat(win.getComputedStyle(el).opacity);
        if (isFinite(computedOp) && computedOp > 0.25) {
          el.setAttribute("data-nusa-anim-key", animKey);
          markLive(el);
          return true;
        }
      } catch (e) {}
    }

    if (el._nusaCountRaf) {
      try { win.cancelAnimationFrame(el._nusaCountRaf); } catch (e) {}
      el._nusaCountRaf = 0;
    }
    if (el._nusaCountTimer) {
      try { win.clearTimeout(el._nusaCountTimer); } catch (e) {}
      el._nusaCountTimer = 0;
    }
    if (el._nusaAnimating && el.getAttribute("data-nusa-orig-text") != null) {
      el.textContent = el.getAttribute("data-nusa-orig-text");
    }

    var raw = el.textContent || "";
    var parsed = parseCountable(raw);
    el.setAttribute("data-nusa-anim-key", animKey);
    if (!parsed) {
      markLive(el);
      return true;
    }

    el.setAttribute("data-nusa-orig-text", parsed.orig);
    el._nusaAnimating = true;
    var startTs = win.performance ? win.performance.now() : Date.now();
    // Set to 0 FIRST, THEN reveal so final values NEVER flash before count-up
    el.textContent = formatCounted(parsed, 0);
    markLive(el);

    function finish() {
      el._nusaCountRaf = 0;
      if (el._nusaCountTimer) {
        try { win.clearTimeout(el._nusaCountTimer); } catch (e) {}
        el._nusaCountTimer = 0;
      }
      if (el.isConnected) {
        el.textContent = parsed.orig;
        markLive(el);
      }
      el._nusaAnimating = false;
      el.removeAttribute("data-nusa-orig-text");
    }

    function step(now) {
      if (!el.isConnected) {
        el._nusaAnimating = false;
        return;
      }
      var elapsed = now - startTs;
      var t = elapsed / DURATION;
      if (t >= 1) {
        finish();
        return;
      }
      if (t < 0) t = 0;
      var ease = 1 - Math.pow(1 - t, 4);
      el.textContent = formatCounted(parsed, parsed.target * ease);
      el._nusaCountRaf = win.requestAnimationFrame(step);
    }

    el._nusaCountRaf = win.requestAnimationFrame(step);
    el._nusaCountTimer = win.setTimeout(finish, DURATION + 180);
    return true;
  }

  function runCountPass(animKey) {
    var root = getMainRoot();
    if (!root) return 0;
    if (state && !state.lastTabLabel) {
      var curLbl = getActiveTabLabel();
      if (curLbl) state.lastTabLabel = curLbl;
    }
    var countEls = root.querySelectorAll(COUNT_SELECTOR);
    var seen = 0;
    for (var i = 0; i < countEls.length; i++) {
      if (animateCountElement(countEls[i], animKey)) {
        seen++;
      }
    }
    return seen;
  }

  var state = win.__nusaAnimState;
  if (!state) {
    state = win.__nusaAnimState = {
      lastBaseKey: null,
      activeKey: null,
      activePage: null,
      activeToken: null,
      lastTabLabel: "",
      tabEpoch: 0,
      instanceId: 0,
      observer: null,
      obsStopTimer: 0,
      obsCeilingTimer: 0,
      obsDebounceTimer: 0,
      tabDownListenerFn: null,
      tabDownEventName: null,
      tabListenerFn: null,
      lastDownWasSelected: false,
      lastDownTs: 0
    };
  }

  state.instanceId = (state.instanceId || 0) + 1;
  var myInstance = state.instanceId;

  function stopObserver() {
    if (state.observer) {
      try { state.observer.disconnect(); } catch (e) {}
      state.observer = null;
    }
    if (state.obsStopTimer) {
      try { win.clearTimeout(state.obsStopTimer); } catch (e) {}
      state.obsStopTimer = 0;
    }
    if (state.obsCeilingTimer) {
      try { win.clearTimeout(state.obsCeilingTimer); } catch (e) {}
      state.obsCeilingTimer = 0;
    }
    if (state.obsDebounceTimer) {
      try { win.clearTimeout(state.obsDebounceTimer); } catch (e) {}
      state.obsDebounceTimer = 0;
    }
  }

  function triggerPass() {
    if (state.instanceId !== myInstance) return;
    var tabLbl = getActiveTabLabel();
    var animKey = state.activePage + "|" + String(state.activeToken) + "|" + tabLbl + "|" + String(state.tabEpoch);
    state.lastTabLabel = tabLbl;
    state.activeKey = animKey;
    stopObserver();

    var seenCountable = runCountPass(animKey) > 0;

    function armSettleTimer() {
      if (state.obsStopTimer) {
        try { win.clearTimeout(state.obsStopTimer); } catch (e) {}
      }
      state.obsStopTimer = win.setTimeout(stopObserver, 2500);
    }

    var root = getMainRoot();
    if (root && typeof win.MutationObserver === "function") {
      var obs = new win.MutationObserver(function(mutations) {
        if (state.instanceId !== myInstance) {
          stopObserver();
          return;
        }
        var hasElementAdded = false;
        for (var m = 0; m < mutations.length; m++) {
          var added = mutations[m].addedNodes;
          for (var a = 0; a < added.length; a++) {
            if (added[a].nodeType === 1) {
              hasElementAdded = true;
              break;
            }
          }
          if (hasElementAdded) break;
        }
        if (!hasElementAdded) return;
        if (state.activeKey === animKey && state.instanceId === myInstance) {
          var processed = runCountPass(animKey);
          if (processed > 0) {
            seenCountable = true;
            armSettleTimer();
          }
        }
      });
      try {
        obs.observe(root, { childList: true, subtree: true });
        state.observer = obs;
        // Hard 45s safety ceiling while waiting for cold-boot solver; 2.5s settle once first countable mounts
        state.obsCeilingTimer = win.setTimeout(stopObserver, 45000);
        if (seenCountable) {
          armSettleTimer();
        }
      } catch (e) {}
    }
  }

  state.activePage = PAGE_NAME;
  state.activeToken = ANIM_TOKEN;
  state.triggerPass = triggerPass;

  // Always rebind tab listeners to the current live iframe realm (single pointerdown event to prevent pointerdown/mousedown race)
  if (state.tabDownListenerFn) {
    try { doc.removeEventListener("pointerdown", state.tabDownListenerFn, true); } catch (e) {}
    try { doc.removeEventListener("mousedown", state.tabDownListenerFn, true); } catch (e) {}
  }
  if (state.tabListenerFn) {
    try { doc.removeEventListener("click", state.tabListenerFn, true); } catch (e) {}
  }

  // Pre-mask inactive tab countable elements BEFORE React/BaseWeb flips aria-selected & unhides the panel
  var onTabPointerDown = function(ev) {
    var stRef = win.__nusaAnimState;
    if (!stRef || stRef.instanceId !== myInstance) return;
    var target = ev.target;
    var tabEl = target && target.closest ? target.closest('[role="tab"]') : null;
    if (!tabEl) return;
    var isCurrentlySelected = tabEl.getAttribute("aria-selected") === "true";
    stRef.lastDownWasSelected = isCurrentlySelected;
    stRef.lastDownTs = Date.now();
    // Never overwrite lastTabLabel when pointerdown lands on an already-selected tab
    if (isCurrentlySelected) return;
    var curLbl = getActiveTabLabel();
    if (curLbl) stRef.lastTabLabel = curLbl;
    try {
      var root = getMainRoot();
      if (root) {
        var els = root.querySelectorAll(COUNT_SELECTOR);
        for (var i = 0; i < els.length; i++) {
          if (!isVisible(els[i])) {
            unmarkLive(els[i]);
            els[i].removeAttribute("data-nusa-anim-key");
          }
        }
      }
    } catch (e) {}
  };

  var onTabClick = function(ev) {
    var stRef = win.__nusaAnimState;
    if (!stRef || stRef.instanceId !== myInstance) return;
    var target = ev.target;
    var tabEl = target && target.closest ? target.closest('[role="tab"]') : null;
    if (!tabEl) return;
    var prevTabLbl = stRef.lastTabLabel || "";
    var clickedLbl = (tabEl.textContent || "").trim().replace(/\\s+/g, " ");
    var recentDownWasSame = !!(
      stRef.lastDownWasSelected &&
      stRef.lastDownTs &&
      (Date.now() - stRef.lastDownTs) < 800
    );
    stRef.lastDownWasSelected = false;

    var fired = false;
    function fireTabAnim(force) {
      if (fired) return;
      var cur = win.__nusaAnimState;
      if (!cur || cur.instanceId !== myInstance) return;
      var hasUnlive = hasUnliveVisibleCountables();
      var nextTabLbl = getActiveTabLabel();
      if (!hasUnlive) {
        if (recentDownWasSame && nextTabLbl === prevTabLbl) return;
        if (!force && nextTabLbl === prevTabLbl && (!clickedLbl || prevTabLbl.indexOf(clickedLbl) !== -1)) {
          return;
        }
      }
      fired = true;
      cur.tabEpoch = (cur.tabEpoch || 0) + 1;
      if (typeof cur.triggerPass === "function") {
        cur.triggerPass();
      }
    }

    // Trigger immediately whenever tab label changed OR newly visible un-live countables exist
    var nowLbl = getActiveTabLabel();
    if ((nowLbl && nowLbl !== prevTabLbl) || hasUnliveVisibleCountables()) {
      fireTabAnim(false);
      win.requestAnimationFrame(function() {
        var cur = win.__nusaAnimState;
        if (cur && cur.instanceId === myInstance && cur.activeKey) {
          runCountPass(cur.activeKey);
        }
      });
      return;
    }

    win.requestAnimationFrame(function() {
      fireTabAnim(false);
      if (!fired) {
        win.setTimeout(function() {
          fireTabAnim(false);
          if (!fired && (!recentDownWasSame || hasUnliveVisibleCountables())) {
            win.setTimeout(function() { fireTabAnim(true); }, 45);
          }
        }, 25);
      }
    });
  };

  var downEvt = win.PointerEvent ? "pointerdown" : "mousedown";
  doc.addEventListener(downEvt, onTabPointerDown, true);
  doc.addEventListener("click", onTabClick, true);
  state.tabDownEventName = downEvt;
  state.tabDownListenerFn = onTabPointerDown;
  state.tabListenerFn = onTabClick;

  if (state.lastBaseKey === BASE_KEY) {
    return;
  }
  state.lastBaseKey = BASE_KEY;
  state.tabEpoch = 0;

  // Immediate zero-delay start: run synchronous pass now + next rAF follow-up
  triggerPass();
  win.requestAnimationFrame(function() {
    if (state.instanceId === myInstance && state.activeKey) {
      runCountPass(state.activeKey);
    }
  });
})();
</script>
</body></html>
"""


_ANIM_REVEAL_TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"></head><body style="margin:0;padding:0;overflow:hidden;">
<!-- reveal:__RUN_SEQ__ -->
<script>
(function() {
  var LIVE_TOK = String(__TOKEN_JSON__);
  var win, doc;
  try {
    win = window.parent;
    doc = win && win.document;
  } catch (e) {
    return;
  }
  if (!win || !doc) return;

  var COUNT_SELECTOR = [
    ".nusa-count",
    ".nusa-hero-num",
    ".nusa-kpi-num",
    ".nusa-stat-val",
    ".nusa-dark-subtile .val",
    ".nusa-ring",
    ".nusa-donut-svg text:first-of-type",
    ".nusa-hero-gauge svg text:first-of-type"
  ].join(",");

  function reveal() {
    var root = doc.querySelector('[data-testid="stMain"]') || doc.body;
    if (!root) return;
    var els = root.querySelectorAll(COUNT_SELECTOR);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el || !el.isConnected) continue;
      if (el._nusaAnimating) continue;
      if (el.closest && el.closest("[hidden]")) continue;
      try {
        var r = el.getBoundingClientRect();
        if (!(r.width > 0 || r.height > 0)) continue;
        el.setAttribute("data-nusa-live-tok", LIVE_TOK);
        if (el.classList) {
          el.classList.add("nusa-count-live");
        } else {
          var cur = el.getAttribute("class") || "";
          if (cur.indexOf("nusa-count-live") === -1) {
            el.setAttribute("class", (cur + " nusa-count-live").trim());
          }
        }
      } catch (e) {}
    }
  }

  reveal();
  win.requestAnimationFrame(reveal);
  win.setTimeout(reveal, 40);
})();
</script>
</body></html>
"""


def _emit_animation_runtime_iframe(page_name: str, token: int) -> None:
    html = (
        _ANIM_RUNTIME_TEMPLATE
        .replace("__PAGE_JSON__", json.dumps(page_name))
        .replace("__TOKEN_JSON__", json.dumps(token))
    )
    components.html(html, height=1, scrolling=False)


def _emit_minor_rerun_reveal_iframe(run_seq: int, token: int) -> None:
    html = (
        _ANIM_REVEAL_TEMPLATE
        .replace("__RUN_SEQ__", str(run_seq))
        .replace("__TOKEN_JSON__", json.dumps(token))
    )
    components.html(html, height=1, scrolling=False)


def inject_animation_css(page_name: str) -> None:
    """Emit token-keyed CSS animations, zero-flash number mask, and early MutationObserver runtime BEFORE page content mounts."""
    tid = threading.get_ident()
    run_id = int(st.session_state.get("_nusa_script_run_id", 0)) + 1
    st.session_state["_nusa_script_run_id"] = run_id
    if len(_RUN_ANIM_SLOTS) > 32:
        _RUN_ANIM_SLOTS.clear()

    if page_name not in ANIMATED_PAGES:
        _RUN_ANIM_SLOTS.pop(tid, None)
        st.session_state["_nusa_css_emitted_token"] = None
        st.session_state["_nusa_css_emitted_page"] = None
        st.session_state["_nusa_rt_emitted_token"] = None
        st.session_state["_nusa_rt_emitted_page"] = None
        st.session_state["_nusa_last_completed_base_key"] = None
        return

    token = get_anim_token()
    css_slot = st.empty()
    rt_slot = st.empty()
    css_slot.markdown(_build_css_animation_sheet(page_name, token), unsafe_allow_html=True)
    with rt_slot:
        _emit_animation_runtime_iframe(page_name, token)
    _RUN_ANIM_SLOTS[tid] = (run_id, page_name, css_slot, rt_slot)
    st.session_state["_nusa_css_emitted_token"] = token
    st.session_state["_nusa_css_emitted_page"] = page_name
    st.session_state["_nusa_rt_emitted_token"] = token
    st.session_state["_nusa_rt_emitted_page"] = page_name


def inject_animation_runtime(page_name: str) -> None:
    """Finalize animation runtime at the bottom of main.py: update slots ONLY if a view bumped the token mid-run without st.rerun(), or reveal new nodes on minor reruns."""
    if page_name not in ANIMATED_PAGES:
        return
    token = get_anim_token()
    base_key = f"{page_name}|{token}"
    prev_completed = st.session_state.get("_nusa_last_completed_base_key")
    css_stale = (
        st.session_state.get("_nusa_css_emitted_token") != token
        or st.session_state.get("_nusa_css_emitted_page") != page_name
    )
    rt_stale = (
        st.session_state.get("_nusa_rt_emitted_token") != token
        or st.session_state.get("_nusa_rt_emitted_page") != page_name
    )
    slot_rec = _RUN_ANIM_SLOTS.get(threading.get_ident())
    cur_run_id = int(st.session_state.get("_nusa_script_run_id", 0))
    has_slots = slot_rec is not None and slot_rec[0] == cur_run_id and slot_rec[1] == page_name

    if css_stale:
        if has_slots:
            slot_rec[2].markdown(_build_css_animation_sheet(page_name, token), unsafe_allow_html=True)
        else:
            st.markdown(_build_css_animation_sheet(page_name, token), unsafe_allow_html=True)
        st.session_state["_nusa_css_emitted_token"] = token
        st.session_state["_nusa_css_emitted_page"] = page_name

    if rt_stale:
        if has_slots:
            with slot_rec[3]:
                _emit_animation_runtime_iframe(page_name, token)
        else:
            _emit_animation_runtime_iframe(page_name, token)
        st.session_state["_nusa_rt_emitted_token"] = token
        st.session_state["_nusa_rt_emitted_page"] = page_name
        st.session_state["_nusa_last_completed_base_key"] = base_key
        return

    st.session_state["_nusa_last_completed_base_key"] = base_key
    if prev_completed == base_key:
        run_seq = int(st.session_state.get("_nusa_anim_run_seq", 0)) + 1
        st.session_state["_nusa_anim_run_seq"] = run_seq
        _emit_minor_rerun_reveal_iframe(run_seq, token)



def inject_custom_css() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_exception_badge(text: str, level: str = "error") -> str:
    """Render a pill strictly for exceptions (errors, failed KPIs, warnings, custom overrides)."""
    cls = "nusa-ex-warn" if level == "warn" else "nusa-ex-err"
    return f'<span class="nusa-ex-badge {cls}">{text}</span>'


def render_card_header(title: str, meta: str = "", exception_html: str = "") -> str:
    """Standard sentence-case card header with optional quiet right metadata or exception pill."""
    right = exception_html or (f'<span class="nusa-card-meta">{meta}</span>' if meta else "")
    return (
        f'<div class="nusa-card-head">'
        f'<span class="nusa-card-title">{title}</span>'
        f'{right}'
        f'</div>'
    )


def render_kv_list(rows: list[tuple[str, str, str]]) -> str:
    """Reusable key-value list. Each tuple is (label, value, optional_color_hex)."""
    items = []
    for k, v, col in rows:
        c_style = f"color:{col};" if col else ""
        items.append(
            f'<div class="nusa-kv-row">'
            f'<span class="nusa-kv-k">{k}</span>'
            f'<span class="nusa-kv-v" style="{c_style}">{v}</span>'
            f'</div>'
        )
    return "".join(items)


def render_progress_row(
    label: str,
    value_text: str,
    pct: float,
    warn: bool = False,
    sub_label: str = "",
) -> str:
    """Reusable horizontal progress bar row."""
    bar_c = DEEP_GOLD if warn else TURQUOISE
    w_pct = max(2.0, min(100.0, pct))
    sub_h = f' <span style="color:#4E6778;font-weight:400;">{sub_label}</span>' if sub_label else ""
    return (
        f'<div class="nusa-prog-row">'
        f'<div class="nusa-prog-head">'
        f'<span><b>{label}</b>{sub_h}</span>'
        f'<span style="font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;">{value_text}</span>'
        f'</div>'
        f'<div class="nusa-prog-track">'
        f'<div class="nusa-prog-fill" style="width:{w_pct:.1f}%;background:{bar_c};"></div>'
        f'</div>'
        f'</div>'
    )


def render_nusa_skeleton(lines: int = 3, height_px: int = 128, note: str = "") -> str:
    """Single reusable shimmer skeleton for pending or empty data panels."""
    widths = [42, 88, 68, 76, 54]
    bars = "".join(
        f'<div class="nusa-skel-bar" style="width:{widths[i % len(widths)]}%;"></div>'
        for i in range(max(1, lines))
    )
    note_h = f'<div class="nusa-skel-note">{note}</div>' if note else ""
    return f'<div class="nusa-skel-wrap" style="min-height:{height_px}px;">{bars}{note_h}</div>'


def render_nusa_stat_strip(items: list[tuple[str, str, str, str]]) -> str:
    """Horizontal zero-truncation stat card strip."""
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


def render_page_banner(title: str, subtitle: str = "", breadcrumb: str = "") -> None:
    """Clean top header: page title, quick search, and exception-only dataset status."""
    from app.state import get_dataset, is_active_dataset_modified

    ds = get_dataset()
    ds_name = st.session_state.get("active_dataset_name", "Casebook LNC 2027")
    modified = is_active_dataset_modified()
    key_tag = breadcrumb or title

    c_left, c_search, c_badge = st.columns([2.25, 1.45, 1.15])
    with c_left:
        sub_html = f'<div class="nusa-subtitle">{subtitle}</div>' if subtitle else ""
        st.markdown(
            f'<div style="padding-top:4px;"><div class="nusa-title">{title}</div>{sub_html}</div>',
            unsafe_allow_html=True,
        )
    with c_search:
        q = st.text_input(
            "Pencarian Cepat",
            placeholder="Cari rute, pelabuhan, atau KPI",
            label_visibility="collapsed",
            key=f"nusa_quick_search_{key_tag}",
        )
    with c_badge:
        if modified:
            st.markdown(
                f'<div style="text-align:right;padding-top:8px;">{render_exception_badge(f"Custom: {ds_name}", level="warn")}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="nusa-dataset-meta" style="text-align:right;">Dataset: <b>Casebook LNC 2027</b></div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='border-bottom: 1px solid #DCE7EC; margin: 8px 0 16px 0;'></div>", unsafe_allow_html=True)

    if q and q.strip():
        _render_quick_search_results(ds, q.strip())


def _render_quick_search_results(ds, query: str) -> None:
    """Instant lookup for routes, ports, and KPIs."""
    from app.state import get_active_selected_record, navigate_to

    ql = query.lower()
    rec, _ = get_active_selected_record()
    ev = rec.evaluation
    hits: list[str] = []

    for rcode, rspec in ds.routes.items():
        if ql in rcode.lower() or ql in rspec.name.lower() or any(ql in p.lower() for p in rspec.outbound_sequence):
            m = next((x for x in ev.active_modes if x.route_code == rcode), None)
            seq_txt = " - ".join(rspec.outbound_sequence)
            if m:
                hits.append(
                    f"**Rute {rcode}** ({seq_txt}): aktif di {rec.config_id}, "
                    f"kapal {m.vessel_type} di {m.speed_kn:g} kn ({m.frequency_per_week}x/mgg, {m.vessels_required} kapal, transit {m.one_way_transit_days:.1f} hr)"
                )
            else:
                hits.append(f"**Rute {rcode}** ({seq_txt}): tidak aktif pada {rec.config_id}")

    for pcode in ds.port_order:
        pspec = ds.ports[pcode]
        if ql in pcode.lower() or ql in pspec.name.lower() or (ql in ("3tp", "hub") and (pspec.is_3tp or pspec.transshipment_yard_limit)):
            pp = ev.port_performance[pcode]
            role = "Hub transshipment" if pspec.transshipment_yard_limit else ("Prioritas 3TP" if pspec.is_3tp else "Pelabuhan cabang")
            hits.append(
                f"**{pcode} ({pspec.name})**, {role}: singgah {pp.calls_per_week}x/mgg (min {pp.min_calls_per_week}), "
                f"pemenuhan {pp.fulfillment_pct:.1f}% (min {pp.min_fulfillment_pct:.0f}%)"
            )

    if any(w in ql for w in ("kpi", "cost", "biaya", "co2", "emisi", "slot", "transit", "fulfil", "bbm")):
        hits.append(
            f"**Ringkasan KPI ({rec.config_id})**: Cost/TEU Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt, "
            f"biaya Rp {fmt_id_num(ev.annual_total_cost_idr_m / 1000, 1)} M, "
            f"CO₂ {fmt_id_num(ev.annual_co2_ton, 0)} t/thn, lolos **{sum(ev.kpi_pass.values())}/8 KPI**"
        )

    with st.container(border=True):
        h1, h2 = st.columns([3.5, 1.0])
        h1.markdown(f"**Hasil untuk `{query}`** ({len(hits)} temuan)")
        if h2.button("Buka Solution Detail", key=f"btn_qsearch_go_{query}", width="stretch"):
            navigate_to("Solution Detail")
        if hits:
            for item in hits[:6]:
                st.markdown(f"- {item}")
        else:
            st.caption("Tidak ditemukan. Coba ketik R7, SRD, TSM, 3TP, atau CO2.")


def render_nusa_footer() -> None:
    """No-op kept for import compatibility (decorative footer removed to reduce clutter)."""
    return None


def render_port_sequence_html(ports: tuple[str, ...], hub_ports: set[str] | tuple[str, ...] = ("TSM", "BNR", "KRT")) -> str:
    """Render dark-hub and light-spoke port chips with crisp SVG chevrons."""
    hubs = set(hub_ports)
    chev = (
        '<span class="nusa-sep">'
        '<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="9 18 15 12 9 6"></polyline></svg></span>'
    )
    parts = []
    for i, p in enumerate(ports):
        cls = "nusa-port-chip nusa-port-hub" if p in hubs else "nusa-port-chip"
        parts.append(f'<span class="{cls}">{p}</span>')
        if i < len(ports) - 1:
            parts.append(chev)
    return "".join(parts)


def _safe_zone_gradient(target_pct: float, higher_is_better: bool) -> str:
    """Two-zone track background split at target_pct: mint-teal safe zone vs subtle rose unsafe zone."""
    safe_col = "rgba(47, 184, 183, 0.22)"
    unsafe_col = "rgba(220, 38, 38, 0.10)"
    left_col, right_col = (unsafe_col, safe_col) if higher_is_better else (safe_col, unsafe_col)
    tx = max(0.0, min(100.0, float(target_pct)))
    return f"linear-gradient(90deg, {left_col} 0%, {left_col} {tx:.1f}%, {right_col} {tx:.1f}%, {right_col} 100%)"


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
    higher_is_better: Optional[bool] = None,
) -> str:
    """Monochrome-first KPI track card with explicit safe/unsafe zone shading split at target_pct."""
    if higher_is_better is None:
        combined = f"{target_line} {unit_str} {title}".lower()
        if "≥" in combined or ">=" in combined or "impas" in combined or "defisit" in combined or "kontribusi" in combined:
            higher_is_better = True
        elif "≤" in combined or "<=" in combined:
            higher_is_better = False
        else:
            higher_is_better = any(w in combined for w in ("util", "pemenuhan", "fulfill"))

    fill_color = "#2FB8B7" if passed else "#DC2626"
    act_val = float(actual_pct) if math.isfinite(actual_pct) else 100.0
    tgt_val = float(target_pct) if math.isfinite(target_pct) else 50.0
    act_w = max(3.0, min(98.0, act_val))
    tgt_x = max(5.0, min(95.0, tgt_val))
    bg_grad = _safe_zone_gradient(tgt_x, higher_is_better)
    zone_tip = (
        "Zona aman di kanan garis target (semakin tinggi semakin baik)"
        if higher_is_better
        else "Zona aman di kiri garis target (semakin rendah semakin baik)"
    )

    if baseline_pct is not None and math.isfinite(baseline_pct):
        base_html = f'<div class="nusa-track-base" style="left:{max(4.0, min(96.0, float(baseline_pct))):.1f}%;"></div>'
    else:
        base_html = ""

    fail_pill = render_exception_badge("Gagal", level="error") if not passed else ""
    delta_col = "#047857" if delta_positive else "#B91C1C"
    # Hide routine "Lolos" label since passing is the quiet baseline state
    delta_clean = "" if (passed and delta_badge.strip().lower() == "lolos") else delta_badge
    delta_html = (
        f'<span style="font-size:var(--fs-sm);font-weight:600;color:{delta_col};margin-right:6px;">{delta_clean}</span>'
        if delta_clean
        else ""
    )

    return (
        f'<div class="nusa-card">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">'
        f'<span class="nusa-kpi-label">{title}</span>{fail_pill}'
        f'</div>'
        f'<div class="nusa-kpi-num">{value_str}</div>'
        f'<div class="nusa-kpi-sub">{unit_str}</div>'
        f'<div class="nusa-track-wrap"><div class="nusa-track-bg" style="background:{bg_grad};" title="{zone_tip}">'
        f'<div class="nusa-track-fill" style="width:{act_w:.1f}%;background:{fill_color};"></div>'
        f'<div class="nusa-track-target" style="left:{tgt_x:.1f}%;"></div>'
        f'{base_html}'
        f'</div></div>'
        f'<div style="margin-top:4px;font-size:var(--fs-sm);color:#4E6778;line-height:1.1rem;">'
        f'{delta_html}<span>{target_line}</span>'
        f'</div>'
        f'</div>'
    )


def render_kpi_donut_ring_svg(
    n_pass: int,
    total: int = 8,
    size: int = 54,
    sw: int = 5,
    sub_txt: str = "KPI",
) -> str:
    """Crisp SVG circular KPI compliance donut (#2FB8B7 when all pass, #DC2626 otherwise)."""
    tot = max(1, int(total))
    passed_cnt = max(0, min(tot, int(n_pass)))
    all_pass = passed_cnt >= tot
    stroke_col = "#2FB8B7" if all_pass else "#DC2626"
    pct = 100.0 * passed_cnt / tot

    r = max(4.0, (float(size) - float(sw)) / 2.0)
    c = 2.0 * math.pi * r
    dash = c * pct / 100.0
    cx = float(size) / 2.0
    main_txt = f"{passed_cnt}/{tot}"
    main_fs = 14 if size >= 58 else (13 if size >= 48 else 12)
    sub_fs = 11 if size >= 58 else 10

    if sub_txt:
        text_els = (
            f'<text x="{cx:.1f}" y="{cx - (4.5 if size >= 54 else 3.5):.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="Plus Jakarta Sans, Inter, sans-serif" font-size="{main_fs}" font-weight="800" fill="#0F2C40">{main_txt}</text>'
            f'<text x="{cx:.1f}" y="{cx + (10.0 if size >= 54 else 8.5):.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="Inter, sans-serif" font-size="{sub_fs}" font-weight="600" fill="#4E6778">{sub_txt}</text>'
        )
    else:
        text_els = (
            f'<text x="{cx:.1f}" y="{cx:.1f}" text-anchor="middle" dominant-baseline="central" '
            f'font-family="Plus Jakarta Sans, Inter, sans-serif" font-size="{main_fs}" font-weight="800" fill="#0F2C40">{main_txt}</text>'
        )

    prog_circle = (
        f'<circle class="nusa-donut-arc" data-target-dash="{dash:.1f}" data-circ="{c:.1f}" style="--nusa-dash:{dash:.1f}px;" '
        f'cx="{cx:.1f}" cy="{cx:.1f}" r="{r:.1f}" fill="none" stroke="{stroke_col}" stroke-width="{sw}" '
        f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {c:.1f}" transform="rotate(-90 {cx:.1f} {cx:.1f})"/>'
        if dash > 0.1
        else ""
    )
    return (
        f'<svg class="nusa-donut-svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="display:block;flex-shrink:0;">'
        f'<circle cx="{cx:.1f}" cy="{cx:.1f}" r="{r:.1f}" fill="none" stroke="#E2EEF2" stroke-width="{sw}"/>'
        f'{prog_circle}{text_els}</svg>'
    )


def render_kpi_scorecard_bars_html(
    ev: NetworkEvaluation,
    ds,
    base_ev: Optional[NetworkEvaluation] = None,
    compact: bool = False,
) -> str:
    """Render all 8 KPI horizontal bars with safe-zone shading, dark target tick, and 1-line legend."""
    t = ds.kpi_targets

    def _safe_num(val: float, fallback: float = 0.0) -> float:
        return float(val) if math.isfinite(val) else fallback

    b_cost = _safe_num(base_ev.cost_per_teu_idr_m, 0.0) if base_ev is not None else 0.0
    b_ann = _safe_num(base_ev.annual_total_cost_idr_m, 0.0) if base_ev is not None else 0.0
    b_co2 = _safe_num(base_ev.annual_co2_ton, 0.0) if base_ev is not None else 0.0
    b_ei = _safe_num(base_ev.emission_intensity_kg_per_teu_km, 0.0) if base_ev is not None else 0.0

    c_fin = math.isfinite(ev.cost_per_teu_idr_m)
    cost_sc = max(_safe_num(ev.cost_per_teu_idr_m, 0.0), t.max_cost_per_teu_idr_m, b_cost, 1.0) * 1.10
    cost_act_pct = (100.0 * ev.cost_per_teu_idr_m / cost_sc) if c_fin else 100.0
    cost_act_str = fmt_id_num(ev.cost_per_teu_idr_m, 2) if c_fin else "∞"

    ann_sc = max(_safe_num(ev.annual_total_cost_idr_m, 0.0), t.max_annual_cost_idr_m, b_ann, 1.0) * 1.10
    tot_u_sc = max(80.0, _safe_num(ev.total_slot_util_pct, 0.0) * 1.12, 100.0 * t.min_total_slot_util * 1.35)
    ret_u_sc = max(45.0, _safe_num(ev.return_slot_util_pct, 0.0) * 1.15, 100.0 * t.min_return_slot_util * 1.45)
    ful_sc = max(106.0, _safe_num(ev.total_demand_fulfillment_pct, 0.0) * 1.06)
    co2_sc = max(_safe_num(ev.annual_co2_ton, 0.0), t.max_annual_co2_ton, b_co2, 1.0) * 1.10

    ei_fin = math.isfinite(ev.emission_intensity_kg_per_teu_km)
    ei_sc = max(_safe_num(ev.emission_intensity_kg_per_teu_km, 0.0), t.max_emission_intensity_kg_per_teu_km, b_ei, 0.05) * 1.10
    ei_act_pct = (100.0 * ev.emission_intensity_kg_per_teu_km / ei_sc) if ei_fin else 100.0
    ei_act_str = fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3) if ei_fin else "∞"

    kpi8_tgt_pct = 12.0
    kpi8_act_pct = 9.0 if ev.total_kpi8_violations == 0 else min(98.0, 14.0 + 18.0 * ev.total_kpi8_violations)

    # (label, target_str, actual_str, actual_bar_pct, target_tick_pct, passed, higher_is_better)
    kpi_bars = [
        (
            "Cost per TEU",
            f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}",
            cost_act_str,
            cost_act_pct,
            100.0 * t.max_cost_per_teu_idr_m / cost_sc,
            ev.kpi_pass["KPI_1_cost_per_teu"],
            False,
        ),
        (
            "Biaya operasi tahunan",
            f"≤ {fmt_id_num(t.max_annual_cost_idr_m / 1000.0, 1)}",
            fmt_id_num(ev.annual_total_cost_idr_m / 1000.0, 1),
            100.0 * _safe_num(ev.annual_total_cost_idr_m, 0.0) / ann_sc,
            100.0 * t.max_annual_cost_idr_m / ann_sc,
            ev.kpi_pass["KPI_2_annual_cost"],
            False,
        ),
        (
            "Slot util total",
            f"≥ {fmt_id_num(100.0 * t.min_total_slot_util, 1)}%",
            f"{fmt_id_num(ev.total_slot_util_pct, 1)}%",
            100.0 * _safe_num(ev.total_slot_util_pct, 0.0) / tot_u_sc,
            100.0 * (100.0 * t.min_total_slot_util) / tot_u_sc,
            ev.kpi_pass["KPI_3_total_slot_util"],
            True,
        ),
        (
            "Slot util arah balik",
            f"≥ {fmt_id_num(100.0 * t.min_return_slot_util, 1)}%",
            f"{fmt_id_num(ev.return_slot_util_pct, 1)}%",
            100.0 * _safe_num(ev.return_slot_util_pct, 0.0) / ret_u_sc,
            100.0 * (100.0 * t.min_return_slot_util) / ret_u_sc,
            ev.kpi_pass["KPI_4_return_slot_util"],
            True,
        ),
        (
            "Pemenuhan permintaan",
            f"≥ {100.0 * t.min_total_demand_fulfillment:.0f}%",
            f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
            100.0 * _safe_num(ev.total_demand_fulfillment_pct, 0.0) / ful_sc,
            100.0 * (100.0 * t.min_total_demand_fulfillment) / ful_sc,
            ev.kpi_pass["KPI_5_demand_fulfillment"],
            True,
        ),
        (
            "Emisi CO₂",
            f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}",
            fmt_id_num(ev.annual_co2_ton, 0),
            100.0 * _safe_num(ev.annual_co2_ton, 0.0) / co2_sc,
            100.0 * t.max_annual_co2_ton / co2_sc,
            ev.kpi_pass["KPI_6_co2_emissions"],
            False,
        ),
        (
            "Intensitas emisi",
            f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}",
            ei_act_str,
            ei_act_pct,
            100.0 * t.max_emission_intensity_kg_per_teu_km / ei_sc,
            ev.kpi_pass["KPI_7_emission_intensity"],
            False,
        ),
        (
            "Frekuensi & transit",
            f"≤ 0 (≤{fmt_id_num(t.max_one_way_transit_days, 1)} hr)",
            f"{ev.total_kpi8_violations}",
            kpi8_act_pct,
            kpi8_tgt_pct,
            ev.kpi_pass["KPI_8_compliance"],
            False,
        ),
    ]

    row_cls = "nusa-sc-row nusa-sc-row-compact" if compact else "nusa-sc-row"
    bar_rows_html: list[str] = []
    for lbl, tgt_s, act_s, act_w, tgt_x, ok, hib in kpi_bars:
        bar_c = "#2FB8B7" if ok else "#DC2626"
        val_c = "#0F2C40" if ok else "#B91C1C"
        aw = max(2.5, min(100.0, float(act_w)))
        tx = max(4.0, min(96.0, float(tgt_x)))
        bg_grad = _safe_zone_gradient(tx, hib)
        zone_tip = (
            "Zona aman di kanan garis target (semakin tinggi semakin baik)"
            if hib
            else "Zona aman di kiri garis target (semakin rendah semakin baik)"
        )
        bar_rows_html.append(
            f'<div class="{row_cls}">'
            f'<div class="nusa-sc-head">'
            f'<span style="color:#0F2C40;font-weight:500;">{lbl}</span>'
            f'<span><span style="color:#4E6778;margin-right:6px;">{tgt_s}</span>'
            f'<b style="font-family:\'Plus Jakarta Sans\',sans-serif;color:{val_c};font-variant-numeric:tabular-nums;">{act_s}</b></span>'
            f'</div>'
            f'<div class="nusa-sc-track" style="background:{bg_grad};" title="{zone_tip}">'
            f'<div class="nusa-sc-fill" style="width:{aw:.1f}%;background:{bar_c};"></div>'
            f'<div class="nusa-sc-tgt" style="left:{tx:.1f}%;"></div>'
            f'</div></div>'
        )

    legend_html = (
        '<div class="nusa-sc-legend">'
        '<span><span class="nusa-sc-swatch" style="background:rgba(47,184,183,0.32);border:1px solid rgba(47,184,183,0.55);"></span>Arsir hijau = zona aman</span>'
        '<span>·</span>'
        '<span><span style="display:inline-block;width:2px;height:10px;background:#0F2C40;vertical-align:middle;margin-right:4px;border-radius:1px;"></span>garis gelap = batas target Tabel C.1</span>'
        '</div>'
    )
    return f'<div>{"".join(bar_rows_html)}{legend_html}</div>'


def _translate_raw_violation_id(msg: str) -> str:
    """Fallback Bahasa Indonesia translator for raw English operational violation strings."""
    s = msg.strip()

    m = re.match(
        r"Requires (\d+) chartered Type (\w+) vessels \(total needed (\d+)\), exceeding charter market cap of (\d+)\.",
        s,
    )
    if m:
        ch, vt, tot, cap = m.groups()
        return f"Kebutuhan sewa kapal Kelas {vt} mencapai {ch} kapal (total butuh {tot} kapal), melebihi batas sewa pasar ({cap} kapal)."

    m = re.match(
        r"Assigned (\d+) owned Type (\w+) vessels, exceeding KPNB's owned fleet of (\d+)\.",
        s,
    )
    if m:
        used, vt, avail = m.groups()
        return f"Armada milik Kelas {vt} dipakai {used} kapal, melebihi jumlah kapal milik yang tersedia ({avail} kapal)."

    m = re.match(
        r"Assigned (\d+) Type (\w+) vessels, short by (\d+) vessels required to maintain route schedules\.",
        s,
    )
    if m:
        used, vt, short = m.groups()
        return f"Armada Kelas {vt} yang dialokasikan hanya {used} kapal, masih kurang {short} kapal untuk menjaga jadwal rute."

    m = re.match(
        r"Route (\w+) \((\w+) @ ([\d.]+) kn\) has one-way transit time ([\d.]+) d > ([\d.]+) d limit\.",
        s,
    )
    if m:
        rc, vt, spd, act, lim = m.groups()
        spd_s = fmt_id_num(float(spd), 1).replace(",0", "")
        return (
            f"Waktu transit satu arah Rute {rc} (Kelas {vt}, {spd_s} kn) mencapai {fmt_id_num(float(act), 1)} hari, "
            f"melampaui batas {fmt_id_num(float(lim), 1)} hari. Naikkan kecepatan atau ganti kelas kapal."
        )

    m = re.match(
        r"Leg (\w+)->(\w+) on (\w+) \((out|ret)\) carries ([\d.]+) TEU/wk, exceeding 95% effective slot limit \(([\d.]+) TEU/wk\)\.",
        s,
    )
    if m:
        u, w, rc, direction, ld, cap = m.groups()
        dir_id = "arah berangkat" if direction == "out" else "arah balik"
        return (
            f"Muatan segmen {u} → {w} di Rute {rc} ({dir_id}) mencapai {fmt_id_num(float(ld), 1)} TEU/minggu, "
            f"melebihi kapasitas efektif 95% ({fmt_id_num(float(cap), 1)} TEU/minggu)."
        )

    m = re.match(
        r"Port (\w+) fulfills ([\d.]+)% \(([\d.]+)/([\d.]+) TEU/wk\) below its (3TP )?minimum of ([\d.]+)%\.",
        s,
    )
    if m:
        p, pct, srv, dem, is_3tp, lim = m.groups()
        tag = " (prioritas 3TP)" if is_3tp else ""
        return (
            f"Pemenuhan permintaan Pelabuhan {p}{tag} baru {fmt_id_num(float(pct), 1)}% "
            f"({fmt_id_num(float(srv), 0)}/{fmt_id_num(float(dem), 0)} TEU/minggu), di bawah batas minimum {fmt_id_num(float(lim), 0)}%."
        )

    m = re.match(
        r"Port (\w+) receives (\d+) calls/wk, below the required minimum of (\d+) calls/wk\.",
        s,
    )
    if m:
        p, calls, lim = m.groups()
        if int(calls) == 0:
            return f"Pelabuhan {p} belum disinggahi kapal sama sekali (minimum {lim}x/minggu). Aktifkan rute yang singgah di {p}."
        return (
            f"Pelabuhan {p} hanya disinggahi {calls}x/minggu, di bawah batas minimum {lim}x/minggu. "
            f"Tambah rute yang melewati {p} atau naikkan frekuensi menjadi 2x/minggu."
        )

    m = re.match(
        r"Port (\w+) transships ([\d.]+) TEU/wk vs permitted limit ([\d.]+) TEU/wk\.",
        s,
    )
    if m:
        p, vol, lim = m.groups()
        if float(lim) <= 1e-6:
            return f"Pelabuhan {p} tercatat menangani alih muat {fmt_id_num(float(vol), 1)} TEU/minggu, padahal pelabuhan ini bukan hub transshipment."
        return (
            f"Volume alih muat di Hub {p} mencapai {fmt_id_num(float(vol), 1)} TEU/minggu, "
            f"melebihi kapasitas lapangan ({fmt_id_num(float(lim), 1)} TEU/minggu)."
        )

    m = re.match(
        r"Route (\w+) is activated more than once;",
        s,
    )
    if m:
        return f"Rute {m.group(1)} diaktifkan lebih dari satu kali. Setiap rute hanya boleh memakai satu jenis kapal, kecepatan, dan frekuensi."

    m = re.match(
        r"Allocated ([-\d.]+) TEU/wk on (\w+)->(\w+), outside valid demand \[0, ([\d.]+)\]\.",
        s,
    )
    if m:
        vol, o, d, lim = m.groups()
        return (
            f"Alokasi muatan {o} → {d} sebesar {fmt_id_num(float(vol), 1)} TEU/minggu "
            f"berada di luar batas permintaan yang tersedia (maksimum {fmt_id_num(float(lim), 1)} TEU/minggu)."
        )

    return s


def format_violations_id(ev: NetworkEvaluation) -> list[str]:
    """Translate all operational violations on NetworkEvaluation into plain, clear Bahasa Indonesia."""
    ops = ev.diagnostics.operational_violations if getattr(ev, "diagnostics", None) is not None else ()
    if not ops:
        raw = getattr(ev, "constraint_violations", ()) or ()
        return [_translate_raw_violation_id(str(item)) for item in raw]

    mode_by_route = {m.route_code: m for m in ev.active_modes}
    bullets: list[str] = []

    for v in ops:
        cid = v.constraint_id
        if cid.startswith("OPS_DUPLICATE_ROUTE_"):
            rc = cid.removeprefix("OPS_DUPLICATE_ROUTE_")
            bullets.append(
                f"Rute {rc} diaktifkan lebih dari satu kali. Setiap rute hanya boleh memakai satu jenis kapal, kecepatan, dan frekuensi."
            )
        elif cid.startswith("OPS_OWNED_LIMIT_"):
            vt = cid.removeprefix("OPS_OWNED_LIMIT_")
            bullets.append(
                f"Armada milik Kelas {vt} dipakai {int(round(v.actual_value))} kapal, "
                f"melebihi jumlah kapal milik yang tersedia ({int(round(v.required_limit))} kapal)."
            )
        elif cid.startswith("OPS_CHARTER_LIMIT_"):
            vt = cid.removeprefix("OPS_CHARTER_LIMIT_")
            fb = ev.fleet.by_type.get(vt) if getattr(ev, "fleet", None) else None
            tot_txt = f" (total butuh {fb.required} kapal)" if fb is not None else ""
            bullets.append(
                f"Kebutuhan sewa kapal Kelas {vt} mencapai {int(round(v.actual_value))} kapal{tot_txt}, "
                f"melebihi batas sewa pasar ({int(round(v.required_limit))} kapal)."
            )
        elif cid.startswith("OPS_FLEET_SHORTAGE_"):
            vt = cid.removeprefix("OPS_FLEET_SHORTAGE_")
            bullets.append(
                f"Armada Kelas {vt} yang dialokasikan hanya {int(round(v.actual_value))} kapal, "
                f"kurang {int(round(v.deviation))} kapal dari kebutuhan jadwal ({int(round(v.required_limit))} kapal)."
            )
        elif cid.startswith("OPS_TRANSIT_"):
            rc = cid.removeprefix("OPS_TRANSIT_")
            m = mode_by_route.get(rc)
            if m is not None:
                spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")
                mode_info = f" (Kelas {m.vessel_type}, {spd_s} kn)"
            else:
                mode_info = ""
            bullets.append(
                f"Waktu transit satu arah Rute {rc}{mode_info} mencapai {fmt_id_num(v.actual_value, 1)} hari, "
                f"melampaui batas {fmt_id_num(v.required_limit, 1)} hari. Naikkan kecepatan atau ganti kelas kapal."
            )
        elif cid.startswith("OPS_LEG_CAP_"):
            parts = cid.removeprefix("OPS_LEG_CAP_").split("_")
            if len(parts) >= 4:
                rc, direction, u, w = parts[0], parts[1], parts[2], parts[3]
                dir_id = "arah berangkat" if direction == "out" else "arah balik"
                bullets.append(
                    f"Muatan segmen {u} → {w} di Rute {rc} ({dir_id}) mencapai {fmt_id_num(v.actual_value, 1)} TEU/minggu, "
                    f"melebihi kapasitas efektif 95% ({fmt_id_num(v.required_limit, 1)} TEU/minggu)."
                )
            else:
                bullets.append(_translate_raw_violation_id(v.explanation))
        elif cid.startswith("OPS_PORT_FULFILLMENT_"):
            p = cid.removeprefix("OPS_PORT_FULFILLMENT_")
            pp = ev.port_performance.get(p) if getattr(ev, "port_performance", None) else None
            tag = " (prioritas 3TP)" if (pp is not None and pp.is_3tp) else ""
            if pp is not None:
                srv = pp.served_in_teu_wk + pp.served_out_teu_wk
                dem = pp.demand_in_teu_wk + pp.demand_out_teu_wk
                vol_txt = f" ({fmt_id_num(srv, 0)}/{fmt_id_num(dem, 0)} TEU/minggu)"
            else:
                vol_txt = ""
            bullets.append(
                f"Pemenuhan permintaan Pelabuhan {p}{tag} baru {fmt_id_num(v.actual_value, 1)}%{vol_txt}, "
                f"di bawah batas minimum {fmt_id_num(v.required_limit, 0)}%."
            )
        elif cid.startswith("OPS_PORT_CALLS_"):
            p = cid.removeprefix("OPS_PORT_CALLS_")
            calls = int(round(v.actual_value))
            req = int(round(v.required_limit))
            if calls == 0:
                bullets.append(
                    f"Pelabuhan {p} belum disinggahi kapal sama sekali (minimum {req}x/minggu). Aktifkan rute yang singgah di {p}."
                )
            else:
                bullets.append(
                    f"Pelabuhan {p} hanya disinggahi {calls}x/minggu, di bawah batas minimum {req}x/minggu. "
                    f"Tambah rute yang melewati {p} atau naikkan frekuensi menjadi 2x/minggu."
                )
        elif cid.startswith("OPS_TRANSSHIP_YARD_"):
            p = cid.removeprefix("OPS_TRANSSHIP_YARD_")
            if v.required_limit <= 1e-6:
                bullets.append(
                    f"Pelabuhan {p} tercatat menangani alih muat {fmt_id_num(v.actual_value, 1)} TEU/minggu, "
                    f"padahal pelabuhan ini bukan hub transshipment."
                )
            else:
                bullets.append(
                    f"Volume alih muat di Hub {p} mencapai {fmt_id_num(v.actual_value, 1)} TEU/minggu, "
                    f"melebihi kapasitas lapangan ({fmt_id_num(v.required_limit, 1)} TEU/minggu)."
                )
        elif cid.startswith("OPS_OD_BOUND_"):
            parts = cid.removeprefix("OPS_OD_BOUND_").split("_")
            if len(parts) >= 2:
                o, d = parts[0], parts[1]
                bullets.append(
                    f"Alokasi muatan {o} → {d} sebesar {fmt_id_num(v.actual_value, 1)} TEU/minggu "
                    f"berada di luar batas permintaan yang tersedia (maksimum {fmt_id_num(v.required_limit, 1)} TEU/minggu)."
                )
            else:
                bullets.append(_translate_raw_violation_id(v.explanation))
        else:
            bullets.append(_translate_raw_violation_id(v.explanation))

    return bullets


def _vessel_class_svg(vclass: str, status: str) -> str:
    """Minimalist container ship SVG icon per vessel class (S, M, L) by ownership status."""
    palette = {
        "owned":   {"bg": "#0F2C40", "bdr": "1px solid #0F2C40", "hull": "#FFFFFF", "accent": "#83E7DE", "cabin": "#DCF1F3", "title": "Milik beroperasi"},
        "charter": {"bg": "#E4F4F6", "bdr": "1.5px solid #22738C", "hull": "#0F2C40", "accent": "#2FB8B7", "cabin": "#22738C", "title": "Charter"},
        "layup":   {"bg": "#F8FAFC", "bdr": "1.2px dashed #94A3B8", "hull": "#94A3B8", "accent": "#CBD5E1", "cabin": "#94A3B8", "title": "Lay-up"},
    }[status]

    hull = palette["hull"]
    acc = palette["accent"]
    cab = palette["cabin"]

    if vclass == "S":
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
        f'<span title="Kelas {vclass}, {palette["title"]}" '
        f'style="display:inline-flex;align-items:center;justify-content:center;'
        f'width:{tile_w};height:25px;border-radius:7px;background:{palette["bg"]};'
        f'border:{palette["bdr"]};margin-right:4px;margin-bottom:2px;vertical-align:middle;">'
        f'{svg}</span>'
    )


def render_vessel_class_badge(vclass: str, status: str = "owned") -> str:
    """Reusable ship-class icon + letter (S, M, or L) badge sharing icons with Komposisi Armada."""
    icon = _vessel_class_svg(vclass, status)
    return (
        f'<span style="display:inline-flex;align-items:center;gap:4px;white-space:nowrap;">'
        f'{icon}<b style="font-family:\'Plus Jakarta Sans\',sans-serif;color:#0F2C40;">{vclass}</b></span>'
    )


NUSA_ROUTE_DOT_COLORS: dict[str, str] = {
    "R1": "#0F2C40",
    "R2": "#0F2C40",
    "R3": "#22738C",
    "R4": "#2FB8B7",
    "R5": "#1B5E75",
    "R6": "#52B7B8",
    "R7": "#22738C",
    "R8": "#3BC3C2",
}


def render_route_mode_chips_html(active_modes, include_speed: bool = True) -> str:
    """Render compact map-color-coded route chips (e.g. ● R2 M 10,5) in a single-line HTML string."""
    chips: list[str] = []
    for m in sorted(active_modes, key=lambda x: x.route_code):
        rcol = NUSA_ROUTE_DOT_COLORS.get(m.route_code, "#22738C")
        spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")
        freq_s = f"·{m.frequency_per_week}x" if m.frequency_per_week > 1 else ""
        meta_txt = f"{m.vessel_type} {spd_s}{freq_s}" if include_speed else f"{m.vessel_type}"
        tip = f"{m.route_code}: Kelas {m.vessel_type} @ {spd_s} kn ({m.frequency_per_week}x/mgg)"
        chips.append(
            f'<span class="nusa-rchip" title="{tip}">'
            f'<span class="nusa-rdot" style="background:{rcol};"></span>'
            f'<span class="nusa-rchip-code">{m.route_code}</span>'
            f'<span class="nusa-rchip-meta">{meta_txt}</span>'
            f'</span>'
        )
    return f'<div class="nusa-rchip-group">{"".join(chips)}</div>'


def render_compact_fleet_badge_html(ev: NetworkEvaluation) -> str:
    """Compact ship icon + class mix (e.g. 6M + 5S) and total vessel count matching Overview vessel iconography."""
    mix_parts = [
        f"{ev.fleet.by_type[k].required}{k}"
        for k in ("L", "M", "S")
        if k in ev.fleet.by_type and ev.fleet.by_type[k].required > 0
    ]
    mix_txt = " + ".join(mix_parts) if mix_parts else "-"
    total_ships = sum(fb.required for fb in ev.fleet.by_type.values())
    cht_ships = sum(fb.chartered for fb in ev.fleet.by_type.values())
    sub_txt = f"{total_ships} kapal ({cht_ships} sewa)" if cht_ships > 0 else f"{total_ships} kapal"
    ship_svg = (
        '<svg width="17" height="12" viewBox="0 0 24 16" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="3.5" y="4.5" width="4" height="5" rx="0.8" fill="#DCF1F3"/>'
        '<rect x="4.5" y="2.5" width="2" height="2" rx="0.4" fill="#DCF1F3"/>'
        '<rect x="8.8" y="6.2" width="5.2" height="3.3" rx="0.7" fill="#83E7DE"/>'
        '<rect x="14.7" y="6.8" width="3.5" height="2.7" rx="0.6" fill="#83E7DE" opacity="0.85"/>'
        '<path d="M2 10.2H21.6L19.4 13.8C19 14.3 18.4 14.6 17.8 14.6H5.2C4.5 14.6 3.9 14.2 3.5 13.6L2 10.2Z" fill="#FFFFFF"/>'
        '</svg>'
    )
    return (
        f'<div class="nusa-fleet-cell">'
        f'<span class="nusa-fleet-ico" title="Komposisi armada: {mix_txt}">{ship_svg}</span>'
        f'<div style="min-width:0;">'
        f'<div class="nusa-rank-val-sm">{mix_txt}</div>'
        f'<div class="nusa-rank-delta">{sub_txt}</div>'
        f'</div>'
        f'</div>'
    )



def render_nusa_fleet_grid_html(ev: NetworkEvaluation) -> str:
    """Visual ship-class icon grid for Kelas S, M, L."""
    class_meta = {
        "S": "100 TEU",
        "M": "250 TEU",
        "L": "500 TEU",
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
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 0;border-bottom:1px solid #F1F6F8;">'
            f'<div style="width:76px;flex-shrink:0;">'
            f'<div style="font-weight:700;font-size:var(--fs-md);color:#0F2C40;line-height:1.15;">Kelas {k}</div>'
            f'<div style="font-size:var(--fs-sm);color:#4E6778;">{class_meta[k]}</div>'
            f'</div>'
            f'<div style="flex:1;display:flex;flex-wrap:wrap;align-items:center;">{"".join(icons) or "<span style=color:#94A3B8>-</span>"}</div>'
            f'<span style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;">{fb.required}/{max_cap}</span>'
            f'</div>'
        )
    own_tot = sum(fb.owned_used for fb in ev.fleet.by_type.values())
    cht_tot = sum(fb.chartered for fb in ev.fleet.by_type.values())
    lay_tot = sum(fb.layup for fb in ev.fleet.by_type.values())
    legend = (
        f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:12px;font-size:var(--fs-sm);color:#4E6778;margin-top:8px;">'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:10px;height:10px;border-radius:3px;background:#0F2C40;display:inline-block;"></span> Milik ({own_tot})</span>'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:10px;height:10px;border-radius:3px;background:#E4F4F6;border:1.5px solid #22738C;display:inline-block;"></span> Charter ({cht_tot})</span>'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:10px;height:10px;border-radius:3px;background:#F8FAFC;border:1.2px dashed #94A3B8;display:inline-block;"></span> Lay-up ({lay_tot})</span>'
        f'</div>'
    )
    return "".join(rows_html) + legend


def render_nusa_freq_matrix_html(ds, ev: NetworkEvaluation) -> str:
    """Weekly port call frequency blocks."""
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
        status_col = "#0F2C40" if pp.calls_compliant else "#B91C1C"
        rows.append(
            f'<div style="display:flex;align-items:center;justify-content:space-between;padding:4px 0;">'
            f'<span style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;width:46px;">{pcode}</span>'
            f'<div style="flex:1;">{"".join(boxes)}</div>'
            f'<span style="font-size:var(--fs-sm);font-weight:600;color:{status_col};font-variant-numeric:tabular-nums;">{pp.calls_per_week} / min {pp.min_calls_per_week}</span>'
            f'</div>'
        )
    return "".join(rows) + '<div style="font-size:var(--fs-sm);color:#4E6778;margin-top:8px;">Garis tepi gelap menandai jumlah singgah minimum.</div>'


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
    badge = render_exception_badge("Gagal", level="error") if status is False else ""
    delta_line = f" ({delta_str})" if delta_str else ""
    return (
        f'<div class="kpi-card">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">'
        f'<span class="kpi-title">{title}</span>{badge}'
        f'</div>'
        f'<div class="kpi-value">{value_str}</div>'
        f'<div class="kpi-meta">Target {target_str}{delta_line}</div>'
        f'</div>'
    )


def render_eight_kpi_cards(
    ev: Optional[NetworkEvaluation],
    baseline_ev: Optional[NetworkEvaluation] = None,
    kpi_targets=None,
) -> None:
    """Render all 8 mandatory KPNB KPI cards without colored top borders or routine green pills."""
    from kpnb.data_loader import KPITargets

    if kpi_targets is None:
        active_ds = st.session_state.get("active_dataset")
        kpi_targets = active_ds.kpi_targets if active_ds is not None else KPITargets()
    t = kpi_targets

    t1 = f"≤ Rp {fmt_id_num(t.max_cost_per_teu_idr_m, 2)} jt"
    t2 = f"≤ Rp {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)} M"
    t3 = f"≥ {fmt_id_num(100.0 * t.min_total_slot_util, 1)}%"
    t4 = f"≥ {fmt_id_num(100.0 * t.min_return_slot_util, 1)}%"
    t5 = f"≥ {100*t.min_total_demand_fulfillment:.0f}% (3TP ≥{100*t.min_3tp_port_fulfillment:.0f}%)"
    t6 = f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)} t/thn"
    t7 = f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)} kg"
    t8 = f"0 pelanggaran (≤{fmt_id_num(t.max_one_way_transit_days, 1)} hr)"

    if ev is None:
        specs = [
            ("KPI 1 Cost per TEU", "-", t1, None, ""),
            ("KPI 2 Biaya operasi", "-", t2, None, ""),
            ("KPI 3 Slot util total", "-", t3, None, ""),
            ("KPI 4 Slot util balik", "-", t4, None, ""),
            ("KPI 5 Pemenuhan", "-", t5, None, ""),
            ("KPI 6 Emisi CO₂", "-", t6, None, ""),
            ("KPI 7 Intensitas emisi", "-", t7, None, ""),
            ("KPI 8 Frekuensi & transit", "-", t8, None, ""),
        ]
    else:
        b = baseline_ev
        specs = [
            ("KPI 1 Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", t1, ev.kpi_pass["KPI_1_cost_per_teu"], f"base {fmt_id_num(b.cost_per_teu_idr_m, 2)}" if b else ""),
            ("KPI 2 Biaya operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M", t2, ev.kpi_pass["KPI_2_annual_cost"], f"base {fmt_id_num(b.annual_total_cost_idr_m/1000, 1)}" if b else ""),
            ("KPI 3 Slot util total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", t3, ev.kpi_pass["KPI_3_total_slot_util"], f"base {fmt_id_num(b.total_slot_util_pct, 1)}%" if b else ""),
            ("KPI 4 Slot util balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", t4, ev.kpi_pass["KPI_4_return_slot_util"], f"base {fmt_id_num(b.return_slot_util_pct, 1)}%" if b else ""),
            ("KPI 5 Pemenuhan", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", t5, ev.kpi_pass["KPI_5_demand_fulfillment"], f"{ev.weekly_shipped_teu:.0f}/{ev.weekly_demand_teu:.0f} TEU/mgg"),
            ("KPI 6 Emisi CO₂", f"{fmt_id_num(ev.annual_co2_ton, 0)} t", t6, ev.kpi_pass["KPI_6_co2_emissions"], f"base {fmt_id_num(b.annual_co2_ton, 0)}" if b else ""),
            ("KPI 7 Intensitas emisi", f"{fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3)} kg", t7, ev.kpi_pass["KPI_7_emission_intensity"], f"base {fmt_id_num(b.emission_intensity_kg_per_teu_km, 3)}" if b else ""),
            ("KPI 8 Frekuensi & transit", f"{ev.total_kpi8_violations} pelanggaran", t8, ev.kpi_pass["KPI_8_compliance"], "" if ev.total_kpi8_violations == 0 else f"Port: {', '.join(ev.port_call_violations) or '-'}"),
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
    """Concise 5-metric performance strip reusing render_nusa_stat_strip."""
    if ev is None:
        items = [
            ("Cost per TEU", "-", "Menunggu evaluasi", ""),
            ("Biaya operasi", "-", "Rp miliar / tahun", ""),
            ("Kontribusi operasi", "-", "Pendapatan dikurangi biaya", ""),
            ("Emisi CO₂", "-", "ton / tahun", ""),
            ("Kepatuhan KPI", "-", "8 target wajib", ""),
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
            ("Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", cost_delta, ""),
            ("Biaya operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M", ann_delta, ""),
            ("Kontribusi operasi", f"{'+' if contrib_b >= 0 else '-'}Rp {fmt_id_num(abs(contrib_b), 2)} M", f"Margin {fmt_pct(ev.operating_margin_pct, 2, signed=True)}", "#047857" if contrib_b >= 0 else "#B91C1C"),
            ("Emisi CO₂", f"{fmt_id_num(ev.annual_co2_ton, 0)} t", co2_delta, ""),
            ("Kepatuhan KPI", f"{n_pass}/8", "Semua target terpenuhi" if kpi_ok else ev.feasibility_category, "" if kpi_ok else "#B91C1C"),
        ]
    st.markdown(render_nusa_stat_strip(items), unsafe_allow_html=True)


def render_financial_summary_strip(
    ev: Optional[NetworkEvaluation],
    baseline_ev: Optional[NetworkEvaluation] = None,
) -> None:
    render_executive_metric_strip(ev, baseline_ev=baseline_ev)


def render_feasibility_diagnostics(ev: NetworkEvaluation) -> None:
    """Display 3-tier status (Operational Feasibility, KPI Compliance, Optimality) and violations."""
    diag = ev.diagnostics
    c1, c2, c3 = st.columns(3)
    c1.markdown(
        _kpi_card_html(
            "Kelayakan operasional",
            "Feasible" if diag.operationally_feasible else f"{len(diag.operational_violations)} pelanggaran",
            "kapasitas, armada, singgah, transit",
            diag.operationally_feasible,
        ),
        unsafe_allow_html=True,
    )
    c2.markdown(
        _kpi_card_html(
            "Kepatuhan KPI",
            "8 / 8" if diag.kpi_compliant else f"{8 - len(diag.kpi_violations)} / 8",
            "semua target Tabel C.1",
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
            "Status solver",
            o_txt,
            "terpisah dari status operasional",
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
        st.caption("Semua batasan operasional dan 8 target KPI terpenuhi.")
