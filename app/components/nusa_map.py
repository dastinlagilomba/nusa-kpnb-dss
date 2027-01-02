"""Interactive Cartographic Archipelago Map Component for NUSA — KPNB Network DSS.

Renders a high-precision nautical-chart SVG inside Streamlit (`components.html`) with:
  - Exact 9-port relative positions derived strictly via Classical MDS from Tabel D.2
  - Detailed multi-layer Indonesian-style archipelago coastlines, bathymetry shelf halos,
    lat/lon nautical graticules, and sea/island typography
  - Smooth Bezier curved shipping lanes with white halo outlines and dashed/solid styles
  - Minimalist double-ring Hub markers, clean Branch Port pins, and Maritime Gold 3TP triangles
  - Live interactive Layer Peta toggles, Zoom (+/- / Reset), drag-pan, rich hover tooltips,
    and glassmorphic Transshipment per Minggu overlay (Overview mode)
  - Three calibrated modes: 'overview', 'solution_detail', and 'mini' (Config Explorer)
"""

from __future__ import annotations

import html
import json
import math
import re
from typing import Optional

import numpy as np
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from app.components.charts import compute_distance_mds_coords
from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation

# NUSA Official Route Colors & Dash Styles (matching cartographic reference)
_MAP_ROUTE_STYLE: dict[str, dict] = {
    "R1": {"color": "#0F2C40", "dash": "", "width": 2.6},
    "R2": {"color": "#0F2C40", "dash": "", "width": 2.7},
    "R3": {"color": "#22738C", "dash": "", "width": 2.5},
    "R4": {"color": "#2FB8B7", "dash": "", "width": 2.5},
    "R5": {"color": "#1B5E75", "dash": "", "width": 2.5},
    "R6": {"color": "#38B2AC", "dash": "6 4", "width": 2.3},
    "R7": {"color": "#22738C", "dash": "", "width": 2.7},
    "R8": {"color": "#2FB8B7", "dash": "7 5", "width": 2.4},
}

# Curvature offsets in SVG coordinate units so overlapping legs separate cleanly
_SVG_ROUTE_CURVE: dict[str, float] = {
    "R1": 16.0,
    "R2": -12.0,
    "R3": -14.0,
    "R4": 15.0,
    "R5": 18.0,
    "R6": -18.0,
    "R7": -10.0,
    "R8": -20.0,
}

# Label placement (dx, dy, text_anchor) tuned per port so labels NEVER collide with route lines
_PORT_LABEL_OFFSETS: dict[str, tuple[float, float, str]] = {
    "TKU": (10.0, -10.0, "start"),
    "TSM": (10.0, 20.0, "start"),
    "BNR": (-12.0, -10.0, "end"),
    "TRB": (12.0, -9.0, "start"),
    "PGD": (-10.0, 19.0, "end"),
    "LSJ": (10.0, 20.0, "start"),
    "KRT": (13.0, 4.0, "start"),
    "TMT": (12.0, -8.0, "start"),
    "SRD": (-10.0, -10.0, "end"),
}

_MINI_LABEL_OFFSETS: dict[str, tuple[float, float, str]] = {
    "TKU": (0.0, -14.0, "middle"),
    "TSM": (-6.0, 20.0, "middle"),
    "BNR": (-10.0, -13.0, "end"),
    "TRB": (8.0, -13.0, "start"),
    "PGD": (-8.0, 20.0, "end"),
    "LSJ": (8.0, 20.0, "start"),
    "KRT": (13.0, 14.0, "start"),
    "TMT": (8.0, -13.0, "start"),
    "SRD": (0.0, -14.0, "middle"),
}


def _nm_to_svg(x_nm: float, y_nm: float) -> tuple[float, float]:
    """
    Map exact Classical MDS nautical-mile coordinates into SVG viewBox (0..1000 x 0..560).
    x_nm in [-210, 2590] -> svg_x in [0, 1000]
    y_nm in [-315, 315]  -> svg_y in [560, 0] (north up)
    """
    sx = (x_nm + 210.0) * (1000.0 / 2800.0)
    sy = 280.0 - (y_nm * (560.0 / 630.0))
    return round(sx, 2), round(sy, 2)


def _quad_bezier_path(x0: float, y0: float, x1: float, y1: float, curve: float) -> tuple[str, float, float, float]:
    """Return SVG quadratic Bezier path d-string, midpoint (mx, my), and tangent angle in degrees."""
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / norm, dx / norm
    cx = mx + nx * curve
    cy = my + ny * curve
    # Exact curve midpoint at t=0.5
    pmx = 0.25 * x0 + 0.5 * cx + 0.25 * x1
    pmy = 0.25 * y0 + 0.5 * cy + 0.25 * y1
    ang = math.degrees(math.atan2(dy, dx))
    d = f"M {x0:.1f},{y0:.1f} Q {cx:.1f},{cy:.1f} {x1:.1f},{y1:.1f}"
    return d, round(pmx, 1), round(pmy, 1), round(ang, 1)


# Detailed organic Indonesian-style archipelago landmasses calibrated to exact Tabel D.2 MDS port nodes:
# TKU~(75,280), TSM~(228,340), BNR~(385,193), TRB~(499,164), PGD~(416,397),
# LSJ~(526,429), KRT~(617,323), TMT~(712,244), SRD~(920,280)
_ARCHIPELAGO_ISLANDS_SVG = """
  <!-- Shallow coastal bathymetry shelf contours (gives realistic nautical chart depth) -->
  <g id="bathymetry-shelves" opacity="0.72" filter="url(#softBlur)">
    <!-- Western / Semeru shelf -->
    <path d="M -25,115 C 35,105 95,125 142,162 C 185,196 225,248 265,282 C 308,318 300,375 245,405
             C 188,435 120,445 65,425 C 12,406 -18,370 -28,325 Z" fill="#C6E4EA"/>
    <!-- Northern Bone-Rimba shelf -->
    <path d="M 225,22 C 290,5 415,-5 525,24 C 588,42 630,98 625,152 C 618,205 568,236 512,232
             C 455,228 418,242 365,240 C 310,238 258,215 232,170 C 208,128 195,55 225,22 Z" fill="#C6E4EA"/>
    <!-- Southern Gading-Senja shelf -->
    <path d="M 325,355 C 385,332 465,340 538,372 C 598,398 632,452 608,505 C 578,556 472,568 388,548
             C 325,532 285,485 292,430 C 296,395 304,366 325,355 Z" fill="#C6E4EA"/>
    <!-- Central-East Timur-Mutiara shelf -->
    <path d="M 565,270 C 618,215 692,188 765,198 C 824,206 856,258 836,315 C 814,376 742,418 672,414
             C 608,410 554,368 552,315 C 550,295 556,280 565,270 Z" fill="#C6E4EA"/>
    <!-- Far-East Sorindo shelf -->
    <path d="M 865,212 C 915,175 985,175 1030,210 L 1030,455 C 975,470 905,448 876,392
             C 850,342 842,258 865,212 Z" fill="#C6E4EA"/>
    <!-- Outer decorative islets shelves -->
    <path d="M 65,455 C 125,438 212,455 245,500 C 268,532 238,572 170,572 C 102,572 48,530 48,492 Z" fill="#CEE8EE"/>
    <path d="M 742,438 C 795,418 862,436 880,478 C 895,512 855,545 796,538 C 742,532 715,478 742,438 Z" fill="#CEE8EE"/>
  </g>

  <!-- Secondary shallower contour rings -->
  <g id="bathymetry-inner" opacity="0.65">
    <path d="M -15,148 C 35,140 82,162 118,195 C 155,228 192,265 232,298 C 266,326 262,365 218,385
             C 168,408 105,412 58,392 C 12,372 -12,340 -18,295 Z" fill="#D8EFF3"/>
    <path d="M 262,48 C 325,26 425,22 508,52 C 562,72 595,114 588,154 C 580,192 544,212 496,208
             C 448,204 416,220 374,218 C 328,215 288,192 268,158 C 248,122 235,70 262,48 Z" fill="#D8EFF3"/>
    <path d="M 358,376 C 405,358 468,365 524,394 C 570,418 594,458 574,495 C 550,536 468,544 404,524
             C 352,508 322,472 328,430 C 332,402 340,384 358,376 Z" fill="#D8EFF3"/>
    <path d="M 594,284 C 636,242 695,216 752,226 C 798,234 824,274 806,318 C 786,364 732,394 676,390
             C 626,386 584,352 582,312 C 580,298 586,292 594,284 Z" fill="#D8EFF3"/>
  </g>

  <!-- Crisp detailed white Indonesian-style archipelago islands -->
  <g id="archipelago-land" fill="#FFFFFF" stroke="#A7CFD9" stroke-width="1.25" stroke-linejoin="round" filter="url(#landShadow)">
    <!-- 1. Western Mainland (P. Karang / Semeru — cradles TKU at ~(75,280) and TSM at ~(228,340)) -->
    <path d="M -18,176 L 12,172 L 32,188 L 46,184 L 64,205 L 58,224 L 74,242 L 68,260
             L 78,274 L 72,285 L 86,294 L 108,292 L 126,306 L 148,304 L 166,318 L 194,322
             L 216,334 L 228,343 L 240,336 L 254,344 L 246,362 L 224,376 L 196,374 L 176,386
             L 148,382 L 122,392 L 96,380 L 74,388 L 48,374 L 24,378 L 2,356 L -18,348 Z"/>
    <!-- Western offshore islets -->
    <path d="M 96,248 L 114,242 L 128,252 L 122,266 L 104,268 L 94,258 Z"/>
    <path d="M 16,128 L 38,118 L 62,124 L 78,140 L 66,154 L 42,150 L 22,144 Z"/>
    <path d="M 88,438 L 116,428 L 154,436 L 182,456 L 204,452 L 222,470 L 206,494 L 176,502
             L 144,492 L 118,504 L 94,486 L 78,464 Z"/>
    <path d="M 22,456 L 44,448 L 64,460 L 58,482 L 34,484 L 18,472 Z"/>

    <!-- 2. Northern Main Island (P. Bone & Teluk Rimba — cradles BNR at ~(385,193) and TRB at ~(499,164)) -->
    <path d="M 284,82 L 312,62 L 342,68 L 368,48 L 404,42 L 434,54 L 466,38 L 502,44
             L 530,66 L 558,74 L 578,100 L 572,126 L 552,146 L 528,150 L 506,162 L 496,168
             L 482,156 L 456,162 L 432,176 L 408,180 L 388,195 L 372,190 L 352,196 L 328,184
             L 304,190 L 284,174 L 296,154 L 278,136 L 288,112 L 274,98 Z"/>
    <!-- Northern atolls & peninsulas -->
    <path d="M 165,42 L 198,28 L 236,34 L 254,54 L 232,74 L 200,72 L 176,62 Z"/>
    <path d="M 592,62 L 624,52 L 652,66 L 664,92 L 642,106 L 614,98 L 594,82 Z"/>
    <path d="M 672,118 L 696,110 L 718,124 L 708,144 L 684,142 Z"/>
    <path d="M 208,118 L 232,112 L 246,126 L 234,140 L 212,136 Z"/>

    <!-- 3. Southern Island Group (P. Gading & Labuan Senja — cradles PGD at ~(416,397) and LSJ at ~(526,429)) -->
    <path d="M 358,402 L 382,390 L 406,395 L 418,399 L 434,394 L 456,408 L 468,432
             L 454,458 L 432,472 L 404,468 L 382,482 L 356,472 L 344,446 L 352,424 Z"/>
    <path d="M 488,436 L 512,424 L 528,430 L 548,426 L 568,442 L 584,466 L 574,494
             L 552,512 L 522,516 L 496,502 L 484,478 L 492,456 Z"/>
    <!-- Southern small islets (Kep. Selatan) -->
    <path d="M 294,458 L 318,450 L 334,468 L 320,486 L 296,480 Z"/>
    <path d="M 604,474 L 634,464 L 660,478 L 652,502 L 620,504 L 602,490 Z"/>
    <path d="M 676,496 L 706,488 L 724,504 L 710,522 L 682,516 Z"/>
    <path d="M 756,456 L 788,444 L 822,452 L 840,476 L 824,498 L 792,500 L 764,484 Z"/>

    <!-- 4. Central-East Island (P. Timur / Mutiara — cradles KRT at ~(617,323) and TMT at ~(712,244)) -->
    <path d="M 615,322 L 634,306 L 652,282 L 678,266 L 698,246 L 714,243 L 732,250
             L 756,244 L 782,258 L 796,286 L 788,318 L 766,342 L 736,356 L 704,372
             L 672,368 L 646,356 L 626,342 Z"/>
    <!-- North-East islets -->
    <path d="M 752,188 L 784,176 L 814,186 L 826,208 L 802,222 L 772,216 L 754,202 Z"/>
    <path d="M 836,154 L 866,144 L 892,158 L 882,178 L 852,176 Z"/>

    <!-- 5. Far-East Island (P. Sorindo — cradles SRD at ~(920,280)) -->
    <path d="M 920,278 L 938,256 L 964,238 L 994,226 L 1018,232 L 1018,404
             L 986,412 L 954,398 L 930,374 L 916,344 L 924,316 L 914,296 Z"/>
    <path d="M 884,396 L 908,388 L 924,404 L 914,424 L 888,418 Z"/>
  </g>
"""

_SEA_LABELS_SVG = """
  <g id="nautical-labels" font-family="'Plus Jakarta Sans','Inter',sans-serif" pointer-events="none">
    <!-- Sea & Strait Labels -->
    <text x="155" y="256" font-size="9.5" font-style="italic" font-weight="500" fill="#6D9BAA" letter-spacing="0.06em" opacity="0.82">Selat Semeru</text>
    <text x="362" y="294" font-size="11" font-style="italic" font-weight="600" fill="#5D8F9E" letter-spacing="0.18em" opacity="0.72">LAUT BAHARI</text>
    <text x="582" y="136" font-size="9" font-style="italic" font-weight="500" fill="#6D9BAA" letter-spacing="0.08em" opacity="0.72">Laut Utara</text>
    <text x="556" y="472" font-size="10.5" font-style="italic" font-weight="600" fill="#5D8F9E" letter-spacing="0.16em" opacity="0.68">SAMUDRA SELATAN</text>
    <text x="790" y="388" font-size="10" font-style="italic" font-weight="600" fill="#5D8F9E" letter-spacing="0.16em" opacity="0.68">LAUT TIMUR RAYA</text>

    <!-- Subtle Island Names -->
    <text x="380" y="114" font-size="8" font-weight="600" fill="#8DAAB5" letter-spacing="0.1em">P. BONE</text>
    <text x="148" y="472" font-size="7.5" font-weight="600" fill="#8DAAB5" letter-spacing="0.08em">P. SEMERU</text>
    <text x="394" y="446" font-size="7.5" font-weight="600" fill="#8DAAB5" letter-spacing="0.08em">P. GADING</text>
    <text x="698" y="318" font-size="7.5" font-weight="600" fill="#8DAAB5" letter-spacing="0.08em">P. TIMUR</text>
    <text x="782" y="478" font-size="7.2" font-weight="600" fill="#8DAAB5" letter-spacing="0.08em">KEP. SELATAN</text>
    <text x="954" y="346" font-size="7.5" font-weight="600" fill="#8DAAB5" letter-spacing="0.08em">P. SORINDO</text>
  </g>
"""

_GRATICULE_SVG = """
  <g id="nautical-graticule" stroke="#85B5C2" stroke-opacity="0.22" stroke-width="0.75" pointer-events="none">
    <line x1="140" y1="0" x2="140" y2="560"/>
    <line x1="340" y1="0" x2="340" y2="560"/>
    <line x1="540" y1="0" x2="540" y2="560"/>
    <line x1="740" y1="0" x2="740" y2="560"/>
    <line x1="940" y1="0" x2="940" y2="560"/>
    <line x1="0" y1="120" x2="1000" y2="120"/>
    <line x1="0" y1="280" x2="1000" y2="280"/>
    <line x1="0" y1="440" x2="1000" y2="440"/>
  </g>
  <g id="graticule-ticks" font-family="'Inter',sans-serif" font-size="7.5" fill="#7CA4B0" opacity="0.78" pointer-events="none">
    <text x="144" y="551">110°BT</text>
    <text x="344" y="551">115°BT</text>
    <text x="544" y="551">120°BT</text>
    <text x="744" y="551">125°BT</text>
    <text x="944" y="551">130°BT</text>
    <text x="6" y="276">5°LS</text>
    <text x="6" y="436">8°LS</text>
  </g>
"""


def build_nusa_cartographic_map_html(
    dataset: KPNBDataset,
    ev: NetworkEvaluation,
    *,
    mode: str = "overview",
    show_inactive_default: bool = False,
    direction_filter: str = "Both Directions",
    highlight_route: str = "All Active Routes",
    height_px: int = 470,
    anim_token: int = 0,
) -> str:
    """
    Build a complete self-contained HTML+SVG interactive cartographic archipelago map.
    mode:
      - 'overview'        : Full nautical map + live Layer Peta card + Zoom controls + Legend pill + Transshipment card
      - 'solution_detail' : Full nautical map + Route highlight/dimming + leg load pills + scale bar + Zoom controls
      - 'mini'            : Ultra-clean compact map for Config Explorer (crisp small pins, short codes, inline bottom route strip)
    """
    port_coords_nm, rmse_nm = compute_distance_mds_coords(dataset)
    svg_coords = {p: _nm_to_svg(x, y) for p, (x, y) in port_coords_nm.items()}

    active_by_code = {m.route_code: m for m in ev.active_modes}
    leg_lookup = {
        (lu.route_code, lu.direction, lu.from_port, lu.to_port): lu
        for lu in ev.leg_utilizations
    }
    ts_set = set(dataset.transshipment_ports)
    is_mini = mode == "mini"

    _ZOOM_PLUS_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>'
    _ZOOM_MINUS_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="5" y1="12" x2="19" y2="12"/></svg>'
    _ZOOM_RESET_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>'
    _TRI_3TP_SVG = '<svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true"><polygon points="6,1.2 10.8,9.8 1.2,9.8" fill="#E8BD55" stroke="#B88B28" stroke-width="0.9" stroke-linejoin="round"/></svg>'

    # 1. Build Inactive Candidate Route Paths
    inactive_paths_svg: list[str] = []
    for rcode, rspec in sorted(dataset.routes.items()):
        if rcode in active_by_code:
            continue
        curve = _SVG_ROUTE_CURVE.get(rcode, 0.0)
        seq_str = " - ".join(rspec.outbound_sequence)
        tip = html.escape(f"<b>{rcode}: {rspec.name}</b><br>Status: Kandidat tidak aktif<br>Urutan: {seq_str}")
        for u, w in rspec.outbound_legs:
            x0, y0 = svg_coords[u]
            x1, y1 = svg_coords[w]
            d_str, _, _, _ = _quad_bezier_path(x0, y0, x1, y1, curve)
            inactive_paths_svg.append(
                f'<path class="route-cand" d="{d_str}" fill="none" stroke="#89A4B2" '
                f'stroke-width="1.5" stroke-dasharray="4 4" opacity="0.58" '
                f'data-tip="{tip}"/>'
            )

    # 2. Build Active Route Paths (halo + crisp colored lane + optional direction arrow / leg pill)
    active_paths_svg: list[str] = []
    leg_badges_svg: list[str] = []
    mini_legend_chips: list[str] = []

    for rcode in sorted(active_by_code.keys()):
        m = active_by_code[rcode]
        rspec = dataset.routes[rcode]
        st_cfg = _MAP_ROUTE_STYLE.get(rcode, {"color": "#22738C", "dash": "", "width": 2.5})
        color = st_cfg["color"]
        dash = st_cfg["dash"]
        base_w = st_cfg["width"] if not is_mini else max(3.2, st_cfg["width"] + 0.6)
        is_dim = (highlight_route != "All Active Routes") and (highlight_route != rcode)
        opacity = 0.18 if is_dim else 0.96
        curve = _SVG_ROUTE_CURVE.get(rcode, 10.0)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""

        cap_teu = dataset.vessels[m.vessel_type].capacity_teu
        speed_txt = f"{m.speed_kn:g}".replace(".", ",")
        if is_mini:
            line_style = (
                f'border-top:2.5px dashed {color};' if dash else f'background:{color};height:3px;border-radius:2px;'
            )
            mini_legend_chips.append(
                f'<span class="mini-chip">'
                f'<span style="display:inline-block;width:14px;{line_style}"></span>'
                f'<b>{rcode}</b> <span style="color:#4E6778;">{m.vessel_type} {speed_txt} kn</span>'
                f'</span>'
            )

        for leg_idx, (u, w) in enumerate(rspec.outbound_legs):
            x0, y0 = svg_coords[u]
            x1, y1 = svg_coords[w]
            lu_out = leg_lookup.get((rcode, "out", u, w))
            lu_ret = leg_lookup.get((rcode, "ret", w, u))
            out_ld = lu_out.load_teu_wk if lu_out else 0.0
            ret_ld = lu_ret.load_teu_wk if lu_ret else 0.0
            out_ut = lu_out.nominal_util_pct if lu_out else 0.0
            ret_ut = lu_ret.nominal_util_pct if lu_ret else 0.0
            dist_nm = dataset.distance_nm[(u, w)]

            d_str, pmx, pmy, ang = _quad_bezier_path(x0, y0, x1, y1, curve)
            tip = html.escape(
                f"<b>{rcode}: {u} - {w}</b> ({dist_nm} nm)<br>"
                f"Kapal <b>Kelas {m.vessel_type}</b> ({cap_teu} TEU), {speed_txt} kn, {m.frequency_per_week}x/mgg<br>"
                f"Pergi ({u} ke {w}): <b>{out_ld:.0f} TEU/mgg</b> ({out_ut:.0f}%)<br>"
                f"Balik ({w} ke {u}): <b>{ret_ld:.0f} TEU/mgg</b> ({ret_ut:.0f}%)"
            )

            # White coastal halo underneath for crisp separation over islands & crossing lanes
            active_paths_svg.append(
                f'<path class="route-halo" data-route="{rcode}" data-leg-idx="{leg_idx}" '
                f'd="{d_str}" fill="none" stroke="#FFFFFF" stroke-width="{base_w + 2.6:.1f}" '
                f'stroke-linecap="round" opacity="{0.72 if not is_dim else 0.20}" pointer-events="none"/>'
            )
            # Invisible wide hit area for effortless hovering
            active_paths_svg.append(
                f'<path class="route-hit" data-route="{rcode}" data-leg-idx="{leg_idx}" '
                f'd="{d_str}" fill="none" stroke="transparent" stroke-width="14" '
                f'data-tip="{tip}"/>'
            )
            # Main crisp colored shipping lane
            active_paths_svg.append(
                f'<path class="route-active" data-route="{rcode}" data-leg-idx="{leg_idx}" '
                f'data-dash="{dash}" d="{d_str}" fill="none" stroke="{color}" '
                f'stroke-width="{base_w:.1f}" stroke-linecap="round"{dash_attr} '
                f'opacity="{opacity}" data-tip="{tip}"/>'
            )

            # Solution Detail highlighted route: crisp directional chevron + load pill
            if mode == "solution_detail" and highlight_route == rcode:
                arrow_ang = ang + 180.0 if direction_filter in ("Inbound (Westbound)", "Return (Westbound)") else ang
                if direction_filter == "Outbound (Eastbound)":
                    lbl = f"{out_ld:.0f} TEU"
                elif direction_filter in ("Inbound (Westbound)", "Return (Westbound)"):
                    lbl = f"{ret_ld:.0f} TEU"
                else:
                    lbl = f"{out_ld:.0f} / {ret_ld:.0f}"
                leg_badges_svg.append(
                    f'<g class="leg-badge" data-route="{rcode}" data-leg-idx="{leg_idx}" '
                    f'transform="translate({pmx},{pmy})" pointer-events="none">'
                    f'<polygon points="-4,-3.5 5,0 -4,3.5" fill="{color}" stroke="#FFFFFF" stroke-width="1" '
                    f'transform="rotate({arrow_ang:.1f})"/>'
                    f'<rect x="-26" y="-21" width="52" height="15" rx="7.5" fill="#FFFFFF" fill-opacity="0.95" '
                    f'stroke="{color}" stroke-width="0.9"/>'
                    f'<text x="0" y="-10.8" text-anchor="middle" font-family="\'Plus Jakarta Sans\',sans-serif" '
                    f'font-size="8.5" font-weight="700" fill="{color}">{lbl}</text>'
                    f'</g>'
                )

    # 3. Build Port Nodes & Crisp Labels
    hub_halos_svg: list[str] = []
    ports_svg: list[str] = []
    t3p_badges_svg: list[str] = []

    for pcode in dataset.port_order:
        port = dataset.ports[pcode]
        pp = ev.port_performance[pcode]
        sx, sy = svg_coords[pcode]
        is_hub = pcode in ts_set
        is_3tp = bool(port.is_3tp)

        ts_vol = ev.transship_by_port.get(pcode, 0.0)
        ts_lim = port.transshipment_yard_limit or 0.0
        ts_pct = (100.0 * ts_vol / ts_lim) if ts_lim > 0 else 0.0
        shipped_tot = pp.served_in_teu_wk + pp.served_out_teu_wk
        demand_tot = pp.demand_in_teu_wk + pp.demand_out_teu_wk
        if is_mini:
            mini_badge = " · Hub" if is_hub else (" · 3TP" if is_3tp else "")
            mini_ts_line = (
                f"<br>Transshipment: <b>{ts_vol:.0f}/{ts_lim:.0f} TEU</b> ({ts_pct:.0f}%)"
                if is_hub and ts_lim > 0
                else ""
            )
            tip = html.escape(
                f"<b>{pcode}: {port.name}</b>{mini_badge}<br>"
                f"Singgah: <b>{pp.calls_per_week}x/mgg</b> (min {pp.min_calls_per_week})<br>"
                f"Pemenuhan: <b>{pp.fulfillment_pct:.1f}%</b> ({shipped_tot:.0f}/{demand_tot:.0f} TEU)"
                f"{mini_ts_line}"
            )
        else:
            ts_line = (
                f"<br>Transshipment: <b>{ts_vol:.0f}/{ts_lim:.0f} TEU/mgg</b> ({ts_pct:.0f}%)"
                if is_hub and ts_lim > 0
                else ""
            )
            p_badge = ", Hub Transshipment" if is_hub else (", Prioritas 3TP" if is_3tp else "")
            tip = html.escape(
                f"<b>{pcode}: {port.name}</b>{p_badge}<br>"
                f"Singgah: <b>{pp.calls_per_week}x/mgg</b> (min {pp.min_calls_per_week})<br>"
                f"Pemenuhan: <b>{pp.fulfillment_pct:.1f}%</b> ({shipped_tot:.0f}/{demand_tot:.0f} TEU)"
                f"{ts_line}"
            )

        # Optional subtle Hub Capacity halo ring (toggleable in Layer peta)
        if is_hub and not is_mini:
            halo_col = "#B88B28" if ts_pct >= 92.0 else "#2FB8B7"
            halo_r = 13.5 + min(7.0, ts_pct * 0.065)
            hub_halos_svg.append(
                f'<circle class="layer-hub-halo" cx="{sx}" cy="{sy}" r="{halo_r:.1f}" '
                f'fill="{halo_col}" fill-opacity="0.16" stroke="{halo_col}" '
                f'stroke-opacity="0.52" stroke-width="1.2" stroke-dasharray="3 2.5" pointer-events="none"/>'
            )

        # Crisp Minimalist Port Pin
        if is_mini:
            if is_hub:
                ports_svg.append(
                    f'<g class="port-node" data-port="{pcode}" data-x="{sx}" data-tip="{tip}" style="cursor:pointer;">'
                    f'<circle cx="{sx}" cy="{sy}" r="8.0" fill="#FFFFFF" stroke="#0F2C40" stroke-width="3.0"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="2.8" fill="#0F2C40"/>'
                    f'</g>'
                )
            else:
                ports_svg.append(
                    f'<g class="port-node" data-port="{pcode}" data-x="{sx}" data-tip="{tip}" style="cursor:pointer;">'
                    f'<circle cx="{sx}" cy="{sy}" r="6.0" fill="#FFFFFF" stroke="#22738C" stroke-width="2.6"/>'
                    f'</g>'
                )
            if is_3tp:
                t3p_badges_svg.append(
                    f'<polygon class="layer-3tp" points="{sx+10.5:.1f},{sy-5.5:.1f} {sx+16.0:.1f},{sy+4.2:.1f} {sx+5.0:.1f},{sy+4.2:.1f}" '
                    f'fill="#E8BD55" stroke="#B88B28" stroke-width="0.9" stroke-linejoin="round" pointer-events="none"/>'
                )
        else:
            if is_hub:
                ports_svg.append(
                    f'<g class="port-node" data-port="{pcode}" data-x="{sx}" data-tip="{tip}" style="cursor:pointer;">'
                    f'<circle cx="{sx}" cy="{sy}" r="8.2" fill="#FFFFFF" stroke="#0F2C40" stroke-width="2.8"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="2.8" fill="#0F2C40"/>'
                    f'</g>'
                )
            else:
                ports_svg.append(
                    f'<g class="port-node" data-port="{pcode}" data-x="{sx}" data-tip="{tip}" style="cursor:pointer;">'
                    f'<circle cx="{sx}" cy="{sy}" r="5.6" fill="#FFFFFF" stroke="#22738C" stroke-width="2.3"/>'
                    f'</g>'
                )
            if is_3tp:
                t3p_badges_svg.append(
                    f'<polygon class="layer-3tp" points="{sx+10.5:.1f},{sy-4.5:.1f} {sx+15.5:.1f},{sy+4.0:.1f} {sx+5.5:.1f},{sy+4.0:.1f}" '
                    f'fill="#E8BD55" stroke="#B88B28" stroke-width="0.9" stroke-linejoin="round" pointer-events="none"/>'
                )

        # Clean crisp typography labels with white halo
        if is_mini:
            dx, dy, anchor = _MINI_LABEL_OFFSETS.get(pcode, (0.0, -14.0, "middle"))
            lx, ly = sx + dx, sy + dy
            ports_svg.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
                f'font-family="\'Plus Jakarta Sans\',sans-serif" font-size="18.0" font-weight="800" '
                f'fill="#0F2C40" stroke="#FFFFFF" stroke-width="4.4" paint-order="stroke" '
                f'pointer-events="none">{pcode}</text>'
            )
        else:
            dx, dy, anchor = _PORT_LABEL_OFFSETS.get(pcode, (10.0, -8.0, "start"))
            lx, ly = sx + dx, sy + dy
            ports_svg.append(
                f'<g pointer-events="none">'
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
                f'font-family="\'Plus Jakarta Sans\',sans-serif" font-size="12" font-weight="800" '
                f'fill="#0F2C40" stroke="#FFFFFF" stroke-width="3.2" paint-order="stroke">{pcode}</text>'
                f'<text x="{lx:.1f}" y="{ly+11.5:.1f}" text-anchor="{anchor}" '
                f'font-family="\'Inter\',sans-serif" font-size="8.6" font-weight="500" '
                f'fill="#4F6B7B" stroke="#FFFFFF" stroke-width="2.6" paint-order="stroke">{html.escape(port.name)}</text>'
                f'</g>'
            )

    # 4. Build Mode-Specific Floating Glassmorphic Overlays
    overlays_html = ""
    if mode == "overview":
        n_active = len(active_by_code)
        n_total_routes = len(dataset.routes)
        cand_checked = "checked" if show_inactive_default else ""

        ts_rows = []
        ts_full_labels = []
        for tp in dataset.transshipment_ports:
            vol = ev.transship_by_port.get(tp, 0.0)
            lim = dataset.ports[tp].transshipment_yard_limit or 1.0
            pct = min(100.0, 100.0 * vol / lim)
            bar_col = "linear-gradient(90deg, #B88B28 0%, #E8BD55 100%)" if pct >= 95.0 else "#2FB8B7"
            if pct >= 95.0:
                ts_full_labels.append(f"{tp} penuh")
            pname = html.escape(dataset.ports[tp].name)
            ts_rows.append(
                f'<div class="ts-cell" title="{pname}: {vol:.0f}/{lim:.0f} TEU/mgg">'
                f'  <div class="ts-head">'
                f'    <span class="ts-code">{tp}</span>'
                f'    <span class="ts-val" data-vol="{vol:.0f}" data-lim="{lim:.0f}">{vol:.0f}/{lim:.0f}</span>'
                f'  </div>'
                f'  <div class="ts-track"><div class="ts-fill" style="width:{pct:.1f}%;background:{bar_col};"></div></div>'
                f'</div>'
            )
        # Exception-only badge: show warning ONLY when a hub hits >= 95%
        full_badge = (
            f'<span class="ts-warn">{", ".join(ts_full_labels)}</span>'
            if ts_full_labels
            else ""
        )

        overlays_html = f"""
        <!-- Top-Right Collapsible Layer Peta Trigger & Popover -->
        <div class="ov-layers-wrap" id="layers-wrap">
          <button type="button" class="ov-card ov-layers-btn" id="btn-layers" aria-expanded="false" aria-controls="layers-pop" onclick="toggleLayersMenu(event)">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#22738C" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
            <span>Layer</span>
            <svg class="ov-chev" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="#4E6778" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>
          </button>
          <div class="ov-card ov-layers-pop" id="layers-pop" role="group" aria-label="Layer peta">
            <label class="ly-row">
              <span class="ly-lbl">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#22738C" stroke-width="2"><path d="M4 18c4-10 12-10 16-2"/><circle cx="4" cy="18" r="2"/><circle cx="20" cy="16" r="2"/></svg>
                Rute aktif ({n_active})
              </span>
              <input type="checkbox" id="tg-active" checked onchange="toggleLayer('route-active', this.checked)">
              <span class="sw"></span>
            </label>
            <label class="ly-row">
              <span class="ly-lbl">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#22738C" stroke-width="2"><rect x="3" y="8" width="18" height="12" rx="2"/><path d="M7 8V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v3"/></svg>
                Kapasitas hub
              </span>
              <input type="checkbox" id="tg-hub" checked onchange="toggleHubLayer(this.checked)">
              <span class="sw"></span>
            </label>
            <label class="ly-row">
              <span class="ly-lbl">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#22738C" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/></svg>
                Prioritas 3TP
              </span>
              <input type="checkbox" id="tg-3tp" checked onchange="toggleLayer('layer-3tp', this.checked)">
              <span class="sw"></span>
            </label>
            <label class="ly-row">
              <span class="ly-lbl">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#22738C" stroke-width="2"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>
                Kandidat ({n_total_routes})
              </span>
              <input type="checkbox" id="tg-cand" {cand_checked} onchange="toggleLayer('route-cand', this.checked)">
              <span class="sw"></span>
            </label>
          </div>
        </div>

        <!-- Top-Right Zoom Controls -->
        <div class="ov-zoom">
          <button type="button" onclick="zoomMap(1.22)" title="Perbesar">{_ZOOM_PLUS_SVG}</button>
          <button type="button" onclick="zoomMap(0.82)" title="Perkecil">{_ZOOM_MINUS_SVG}</button>
          <button type="button" onclick="resetZoom()" title="Reset tampilan">{_ZOOM_RESET_SVG}</button>
        </div>

        <!-- Bottom-Left Legend Pill -->
        <div class="ov-card ov-legend">
          <span class="lg-item"><span class="lg-hub"></span> Hub</span>
          <span class="lg-item"><span class="lg-port"></span> Pelabuhan cabang</span>
          <span class="lg-item">{_TRI_3TP_SVG} Prioritas 3TP</span>
        </div>

        <!-- Bottom-Right Compact Horizontal Transshipment Card -->
        <div class="ov-card ov-ts" id="card-ts">
          <div class="ov-ts-head">
            <span class="ov-ts-title">Transshipment <span class="ov-ts-unit">TEU/mgg</span></span>
            {full_badge}
          </div>
          <div class="ts-grid">{''.join(ts_rows)}</div>
        </div>
        """
    elif mode == "solution_detail":
        route_pills = []
        for rcode in sorted(active_by_code.keys()):
            col = _MAP_ROUTE_STYLE.get(rcode, {"color": "#22738C"})["color"]
            dash = _MAP_ROUTE_STYLE.get(rcode, {"dash": ""})["dash"]
            dim_cls = "opacity:0.35;" if (highlight_route != "All Active Routes" and highlight_route != rcode) else ""
            bar_css = f"border-top:2.5px dashed {col};" if dash else f"background:{col};height:3px;border-radius:2px;"
            route_pills.append(
                f'<span class="lg-item" style="{dim_cls}">'
                f'<span style="display:inline-block;width:14px;{bar_css}"></span>'
                f'<b>{rcode}</b></span>'
            )
        overlays_html = f"""
        <div class="ov-zoom" style="right:12px;">
          <button type="button" onclick="zoomMap(1.22)" title="Perbesar">{_ZOOM_PLUS_SVG}</button>
          <button type="button" onclick="zoomMap(0.82)" title="Perkecil">{_ZOOM_MINUS_SVG}</button>
          <button type="button" onclick="resetZoom()" title="Reset tampilan">{_ZOOM_RESET_SVG}</button>
        </div>
        <div class="ov-card ov-legend" style="gap:12px;">
          {''.join(route_pills)}
          <span style="color:#4E6778;font-size:12px;border-left:1px solid #DCE7EC;padding-left:10px;font-weight:400;">
            Skala jarak Tabel D.2 (RMSE {rmse_nm:.1f} nm)
          </span>
        </div>
        <div class="ov-scale">
          <div class="scale-bar"></div>
          <div class="scale-lbl"><span>0</span><span>200 nm</span></div>
        </div>
        """
    elif is_mini:
        overlays_html = f"""
        <div class="ov-zoom ov-zoom-mini">
          <button type="button" onclick="zoomMap(1.24)" title="Perbesar">{_ZOOM_PLUS_SVG}</button>
          <button type="button" onclick="zoomMap(0.81)" title="Perkecil">{_ZOOM_MINUS_SVG}</button>
          <button type="button" onclick="resetZoom()" title="Reset tampilan">{_ZOOM_RESET_SVG}</button>
        </div>
        """

    cand_init_display = "inline" if show_inactive_default else "none"
    mini_footer_html = ""
    svg_h = height_px - 2

    # Exact edge-to-edge archipelago viewBox (TKU -> SRD 100% visible with zero blank outer void)
    init_vb = "0 28 1000 500" if is_mini else "0 0 1000 560"

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8"/>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" rel="stylesheet" media="print" onload="this.media='all'">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    background: transparent;
    font-family: 'Plus Jakarta Sans', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #0F2C40;
  }}
  .map-shell {{
    position: relative;
    width: 100%;
    height: 100%;
    border-radius: {'11px' if is_mini else '13px'};
    overflow: hidden;
    border: 1.5px solid #B7D2DC;
    background: linear-gradient(150deg, #E8F5F8 0%, #DAEFF3 48%, #CBE6EC 100%);
    user-select: none;
  }}
  svg#nusa-svg {{
    width: 100%;
    height: 100%;
    display: block;
    cursor: grab;
  }}
  svg#nusa-svg:active {{ cursor: grabbing; }}
  .route-cand {{ display: {cand_init_display}; }}
  .route-active, .route-hit {{ cursor: pointer; transition: opacity 0.15s ease; }}
  .port-node {{ transform-box: fill-box; transform-origin: center; }}
  .port-node circle {{ transition: transform 0.14s ease; transform-box: fill-box; transform-origin: center; }}
  .port-node:hover circle {{ transform: scale(1.22); }}
  .leg-badge {{ transition: opacity 0.24s cubic-bezier(0.16, 1, 0.3, 1); }}

  /* Floating Glassmorphic Cards */
  .ov-card {{
    position: absolute;
    background: rgba(255, 255, 255, 0.95);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border: 1px solid rgba(212, 229, 236, 0.95);
    border-radius: 12px;
    box-shadow: 0 4px 16px rgba(15, 44, 64, 0.07);
    z-index: 5;
  }}
  .ov-title {{
    font-size: 11px;
    font-weight: 700;
    color: #0F2C40;
    margin-bottom: 5px;
  }}
  /* Collapsible Layer Menu */
  .ov-layers-wrap {{
    position: absolute;
    top: 10px;
    right: 44px;
    z-index: 8;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
  }}
  .ov-layers-btn {{
    position: static;
    height: 28px;
    padding: 0 9px;
    border-radius: 9px;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-family: 'Plus Jakarta Sans', 'Inter', sans-serif;
    font-size: 11.5px;
    font-weight: 600;
    color: #0F2C40;
    cursor: pointer;
    white-space: nowrap;
  }}
  .ov-layers-btn:hover {{ background: rgba(244, 250, 251, 0.98); }}
  .ov-layers-btn .ov-chev {{ transition: transform 0.16s ease; }}
  .ov-layers-btn[aria-expanded="true"] {{
    border-color: #2FB8B7;
    background: #FFFFFF;
  }}
  .ov-layers-btn[aria-expanded="true"] .ov-chev {{ transform: rotate(180deg); }}
  .ov-layers-pop {{
    display: none;
    position: static;
    margin-top: 5px;
    width: 168px;
    padding: 6px 9px;
    border-radius: 10px;
    box-shadow: 0 8px 22px rgba(15, 44, 64, 0.12);
  }}
  .ov-layers-pop.open {{ display: block; }}
  .ly-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 3px 0;
    cursor: pointer;
    font-size: 11px;
    font-weight: 500;
    color: #1A3A4F;
    white-space: nowrap;
  }}
  .ly-lbl {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }}
  .ly-row input {{ display: none; }}
  .sw {{
    width: 24px; height: 13px;
    background: #D6E3E8;
    border-radius: 999px;
    position: relative;
    transition: background 0.18s ease;
    flex-shrink: 0;
  }}
  .sw::after {{
    content: "";
    position: absolute;
    top: 2px; left: 2px;
    width: 9px; height: 9px;
    border-radius: 50%;
    background: #FFFFFF;
    box-shadow: 0 1px 2px rgba(0,0,0,0.2);
    transition: transform 0.18s ease;
  }}
  .ly-row input:checked + .sw {{ background: #22A8A8; }}
  .ly-row input:checked + .sw::after {{ transform: translateX(11px); }}

  /* Zoom Controls */
  .ov-zoom {{
    position: absolute;
    top: 10px;
    right: 10px;
    display: flex;
    flex-direction: column;
    background: rgba(255, 255, 255, 0.95);
    border: 1px solid #D4E5EC;
    border-radius: 9px;
    box-shadow: 0 4px 12px rgba(15, 44, 64, 0.07);
    overflow: hidden;
    z-index: 6;
  }}
  .ov-zoom button {{
    width: 28px; height: 26px;
    border: none;
    background: transparent;
    color: #0F2C40;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    border-bottom: 1px solid #EDF4F6;
  }}
  .ov-zoom button:last-child {{ border-bottom: none; }}
  .ov-zoom button:hover {{ background: #EDF6F8; }}

  /* Bottom-Left Legend Pill */
  .ov-legend {{
    bottom: 10px;
    left: 10px;
    padding: 5px 10px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    gap: 9px;
    font-size: 11px;
    font-weight: 600;
    color: #244559;
    white-space: nowrap;
  }}
  .lg-item {{ display: inline-flex; align-items: center; gap: 4px; }}
  .lg-hub {{
    width: 9px; height: 9px; border-radius: 50%;
    border: 2.2px solid #0F2C40; background: #FFFFFF;
    position: relative; display: inline-block;
  }}
  .lg-hub::after {{
    content: ""; position: absolute; inset: 1.8px;
    border-radius: 50%; background: #0F2C40;
  }}
  .lg-port {{
    width: 8px; height: 8px; border-radius: 50%;
    border: 2px solid #22738C; background: #FFFFFF; display: inline-block;
  }}

  /* Bottom-Right Compact Horizontal Transshipment Card */
  .ov-ts {{
    bottom: 10px;
    right: 10px;
    width: 268px;
    padding: 6px 10px 7px 10px;
    border-radius: 10px;
  }}
  .ov-ts-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    margin-bottom: 5px;
    line-height: 1.1;
  }}
  .ov-ts-title {{
    font-size: 10.5px;
    font-weight: 700;
    color: #0F2C40;
    white-space: nowrap;
  }}
  .ov-ts-unit {{
    font-size: 10px;
    font-weight: 500;
    color: #4E6778;
    font-family: 'Inter', sans-serif;
    margin-left: 3px;
  }}
  .ts-warn {{
    font-size: 10px;
    font-weight: 700;
    color: #B88B28;
    background: #FFF6DB;
    border: 1px solid #FBE8AD;
    border-radius: 999px;
    padding: 0 6px;
    line-height: 1.35;
    white-space: nowrap;
  }}
  .ts-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }}
  .ts-cell {{ min-width: 0; }}
  .ts-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 3px;
    line-height: 1.1;
    margin-bottom: 3px;
  }}
  .ts-code {{ font-size: 10.5px; font-weight: 700; color: #0F2C40; }}
  .ts-val {{ font-weight: 600; color: #4E6778; font-variant-numeric: tabular-nums; font-size: 10px; white-space: nowrap; }}
  .ts-track {{
    height: 4px;
    border-radius: 999px;
    background: #E2EEF2;
    overflow: hidden;
  }}
  .ts-fill {{ height: 100%; border-radius: 999px; transform-origin: left center; }}
  @media (max-width: 560px) {{
    .ov-legend {{ gap: 6px; padding: 4px 8px; font-size: 10px; }}
    .ov-ts {{ width: 222px; padding: 5px 8px 6px 8px; }}
    .ts-grid {{ gap: 5px; }}
  }}

  /* Scale bar (Solution Detail) */
  .ov-scale {{
    position: absolute;
    bottom: 16px;
    right: 16px;
    z-index: 5;
    width: 84px;
  }}
  .scale-bar {{
    height: 4px;
    border-bottom: 2px solid #4F6B7B;
    border-left: 2px solid #4F6B7B;
    border-right: 2px solid #4F6B7B;
  }}
  .scale-lbl {{
    display: flex; justify-content: space-between;
    font-size: 12px; color: #4E6778; margin-top: 2px; font-weight: 600;
  }}

  /* Floating Hover Tooltip */
  #map-tip {{
    position: absolute;
    display: none;
    pointer-events: none;
    z-index: 20;
    width: max-content;
    max-width: 260px;
    background: rgba(15, 44, 64, 0.96);
    color: #FFFFFF;
    padding: 8px 11px;
    border-radius: 9px;
    border: 1px solid rgba(131, 231, 222, 0.30);
    font-family: 'Inter', sans-serif;
    font-size: 12px;
    line-height: 1.45;
    overflow-wrap: break-word;
    box-shadow: 0 8px 22px rgba(15, 44, 64, 0.24);
  }}
  #map-tip.mini-tip {{
    max-width: 206px;
    padding: 6px 9px;
    border-radius: 8px;
    font-size: 10.5px;
    line-height: 1.38;
    box-shadow: 0 6px 16px rgba(15, 44, 64, 0.26);
  }}
  #map-tip b {{ color: #83E7DE; font-family: 'Plus Jakarta Sans', sans-serif; }}
  #map-tip::after {{
    content: "";
    position: absolute;
    width: 8px;
    height: 8px;
    background: rgba(15, 44, 64, 0.96);
    transform: rotate(45deg);
    display: none;
  }}
  #map-tip.mini-tip::after {{
    width: 7px;
    height: 7px;
  }}
  #map-tip[data-side="right"]::after {{
    display: block;
    left: -4.5px;
    top: var(--ay, 50%);
    margin-top: -4px;
    border-left: 1px solid rgba(131, 231, 222, 0.30);
    border-bottom: 1px solid rgba(131, 231, 222, 0.30);
  }}
  #map-tip[data-side="left"]::after {{
    display: block;
    right: -4.5px;
    top: var(--ay, 50%);
    margin-top: -4px;
    border-right: 1px solid rgba(131, 231, 222, 0.30);
    border-top: 1px solid rgba(131, 231, 222, 0.30);
  }}
  #map-tip[data-side="below"]::after {{
    display: block;
    top: -4.5px;
    left: var(--ax, 50%);
    margin-left: -4px;
    border-left: 1px solid rgba(131, 231, 222, 0.30);
    border-top: 1px solid rgba(131, 231, 222, 0.30);
  }}
  #map-tip[data-side="above"]::after {{
    display: block;
    bottom: -4.5px;
    left: var(--ax, 50%);
    margin-left: -4px;
    border-right: 1px solid rgba(131, 231, 222, 0.30);
    border-bottom: 1px solid rgba(131, 231, 222, 0.30);
  }}
  #map-tip.mini-tip[data-side="right"]::after {{ left: -4px; margin-top: -3.5px; }}
  #map-tip.mini-tip[data-side="left"]::after {{ right: -4px; margin-top: -3.5px; }}
  #map-tip.mini-tip[data-side="below"]::after {{ top: -4px; margin-left: -3.5px; }}
  #map-tip.mini-tip[data-side="above"]::after {{ bottom: -4px; margin-left: -3.5px; }}

  .ov-zoom-mini {{ top: 8px; right: 8px; border-radius: 8px; }}
  .ov-zoom-mini button {{ width: 26px; height: 24px; }}

  /* Mini-Map Inline Legend Strip */
  .mini-legend {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 6px;
    padding: 6px 2px 0 2px;
    font-size: 12px;
    color: #0F2C40;
  }}
  .mini-chip {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: #F4FAFB;
    border: 1px solid #DFECF0;
    border-radius: 999px;
    padding: 2px 8px;
    white-space: nowrap;
  }}
</style>
</head>
<body>
  <div class="map-shell" id="map-shell" data-anim-token="{int(anim_token)}">
    <svg id="nusa-svg" viewBox="{init_vb}" preserveAspectRatio="xMidYMid meet">
      <defs>
        <filter id="softBlur" x="-10%" y="-10%" width="120%" height="120%">
          <feGaussianBlur stdDeviation="5"/>
        </filter>
        <filter id="landShadow" x="-8%" y="-8%" width="116%" height="116%">
          <feDropShadow dx="0" dy="1.5" stdDeviation="2.2" flood-color="#1E6075" flood-opacity="0.14"/>
        </filter>
      </defs>
      <g id="viewport">
        {'' if is_mini else _GRATICULE_SVG}
        {_ARCHIPELAGO_ISLANDS_SVG}
        {'' if is_mini else _SEA_LABELS_SVG}
        <g id="layer-candidates">{''.join(inactive_paths_svg)}</g>
        <g id="layer-routes">{''.join(active_paths_svg)}</g>
        <g id="layer-hub-halos">{''.join(hub_halos_svg)}</g>
        <g id="layer-ports">{''.join(ports_svg)}</g>
        <g id="layer-3tp-group">{''.join(t3p_badges_svg)}</g>
        <g id="layer-leg-badges">{''.join(leg_badges_svg)}</g>
      </g>
    </svg>
    {overlays_html}
    <div id="map-tip" class="{'mini-tip' if is_mini else ''}" data-side="none"></div>
  </div>
  {mini_footer_html}

<script>
(function() {{
  const svg = document.getElementById('nusa-svg');
  const shell = document.getElementById('map-shell');
  const tip = document.getElementById('map-tip');
  const animToken = {int(anim_token)};
  const initParts = "{init_vb}".split(' ').map(Number);
  let vb = {{ x: initParts[0], y: initParts[1], w: initParts[2], h: initParts[3] }};

  function applyVB() {{
    svg.setAttribute('viewBox', `${{vb.x.toFixed(1)}} ${{vb.y.toFixed(1)}} ${{vb.w.toFixed(1)}} ${{vb.h.toFixed(1)}}`);
  }}

  function clampVB() {{
    const minX = initParts[0], minY = initParts[1];
    const maxX = initParts[0] + initParts[2] - vb.w;
    const maxY = initParts[1] + initParts[3] - vb.h;
    vb.x = Math.max(minX, Math.min(maxX, vb.x));
    vb.y = Math.max(minY, Math.min(maxY, vb.y));
  }}

  window.zoomMap = function(factor) {{
    const minW = 280;
    const maxW = initParts[2];
    const nw = Math.max(minW, Math.min(maxW, vb.w / factor));
    const nh = nw * (initParts[3] / initParts[2]);
    vb.x += (vb.w - nw) / 2;
    vb.y += (vb.h - nh) / 2;
    vb.w = nw; vb.h = nh;
    clampVB();
    applyVB();
  }};

  window.resetZoom = function() {{
    vb = {{ x: initParts[0], y: initParts[1], w: initParts[2], h: initParts[3] }};
    applyVB();
  }};

  window.toggleLayer = function(cls, show) {{
    document.querySelectorAll('.' + cls).forEach(el => {{
      el.style.display = show ? 'inline' : 'none';
    }});
    if (cls === 'route-active') {{
      document.querySelectorAll('.route-halo, .route-hit').forEach(el => {{
        el.style.display = show ? 'inline' : 'none';
      }});
    }}
  }};

  window.toggleHubLayer = function(show) {{
    toggleLayer('layer-hub-halo', show);
    const card = document.getElementById('card-ts');
    if (card) card.style.display = show ? 'block' : 'none';
  }};

  window.toggleLayersMenu = function(e) {{
    if (e) e.stopPropagation();
    const pop = document.getElementById('layers-pop');
    const btn = document.getElementById('btn-layers');
    if (!pop || !btn) return;
    const isOpen = pop.classList.toggle('open');
    btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
  }};

  const layersPopEl = document.getElementById('layers-pop');
  const layersWrapEl = document.getElementById('layers-wrap');
  if (layersPopEl) {{
    layersPopEl.addEventListener('click', (e) => {{
      e.stopPropagation();
    }});
  }}
  document.addEventListener('click', (e) => {{
    if (!layersPopEl || !layersWrapEl) return;
    if (!layersWrapEl.contains(e.target) && layersPopEl.classList.contains('open')) {{
      layersPopEl.classList.remove('open');
      const btn = document.getElementById('btn-layers');
      if (btn) btn.setAttribute('aria-expanded', 'false');
    }}
  }});

  // Smooth pan via mouse drag + wheel zoom (enabled on all modes including mini)
  const isMini = {"true" if is_mini else "false"};
  const tipPad = isMini ? 6 : 8;
  const tipGap = isMini ? 10 : 12;
  const zoomEl = shell.querySelector('.ov-zoom');
  let activeTipEl = null;

  function hideTip() {{
    activeTipEl = null;
    tip.style.display = 'none';
    tip.setAttribute('data-side', 'none');
  }}

  function clamp(v, lo, hi) {{
    return Math.max(lo, Math.min(hi, v));
  }}

  function getNodeBounds(el, shellRect) {{
    const c = el.querySelector('circle');
    if (c && svg.createSVGPoint) {{
      const ctm = c.getScreenCTM();
      if (ctm) {{
        const cxSvg = parseFloat(c.getAttribute('cx')) || 0;
        const cySvg = parseFloat(c.getAttribute('cy')) || 0;
        const rSvg = (parseFloat(c.getAttribute('r')) || 6) + (parseFloat(c.getAttribute('stroke-width')) || 2.5) / 2;
        const pCenter = svg.createSVGPoint();
        pCenter.x = cxSvg;
        pCenter.y = cySvg;
        const sc = pCenter.matrixTransform(ctm);
        const pEdge = svg.createSVGPoint();
        pEdge.x = cxSvg + rSvg;
        pEdge.y = cySvg;
        const se = pEdge.matrixTransform(ctm);
        const rPx = Math.max(4, Math.hypot(se.x - sc.x, se.y - sc.y) * 1.24);
        const cx = sc.x - shellRect.left;
        const cy = sc.y - shellRect.top;
        return {{
          left: cx - rPx,
          top: cy - rPx,
          right: cx + rPx,
          bottom: cy + rPx,
          cx,
          cy,
        }};
      }}
    }}
    const nr = el.getBoundingClientRect();
    return {{
      left: nr.left - shellRect.left,
      top: nr.top - shellRect.top,
      right: nr.right - shellRect.left,
      bottom: nr.bottom - shellRect.top,
      cx: (nr.left + nr.right) / 2 - shellRect.left,
      cy: (nr.top + nr.bottom) / 2 - shellRect.top,
    }};
  }}

  function overlapArea(a, b) {{
    const ox = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
    const oy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
    return ox * oy;
  }}

  function positionTip(el, clientX, clientY) {{
    const r = shell.getBoundingClientRect();
    const isNode = el.classList.contains('port-node');
    const b = isNode
      ? getNodeBounds(el, r)
      : {{
          left: clientX - r.left - 4,
          top: clientY - r.top - 4,
          right: clientX - r.left + 4,
          bottom: clientY - r.top + 4,
          cx: clientX - r.left,
          cy: clientY - r.top,
        }};

    // Reset anchor before measuring so CSS never shrink-wraps against the right edge
    tip.style.visibility = 'hidden';
    tip.style.display = 'block';
    tip.style.left = '0px';
    tip.style.top = '0px';
    const tipW = tip.offsetWidth;
    const tipH = tip.offsetHeight;
    const maxLeft = Math.max(tipPad, r.width - tipW - tipPad);
    const maxTop = Math.max(tipPad, r.height - tipH - tipPad);

    const candidates = {{
      right: {{ side: 'right', left: b.right + tipGap, top: clamp(b.cy - tipH / 2, tipPad, maxTop) }},
      left:  {{ side: 'left',  left: b.left - tipGap - tipW, top: clamp(b.cy - tipH / 2, tipPad, maxTop) }},
      below: {{ side: 'below', left: clamp(b.cx - tipW / 2, tipPad, maxLeft), top: b.bottom + tipGap }},
      above: {{ side: 'above', left: clamp(b.cx - tipW / 2, tipPad, maxLeft), top: b.top - tipGap - tipH }},
    }};

    const spaceAbove = b.top - tipPad;
    const spaceBelow = r.height - tipPad - b.bottom;
    const horizOrder = b.cx <= r.width / 2 ? ['right', 'left'] : ['left', 'right'];
    const vertOrder = spaceBelow >= spaceAbove ? ['below', 'above'] : ['above', 'below'];
    const order = horizOrder.concat(vertOrder);

    const zoomRect = zoomEl ? zoomEl.getBoundingClientRect() : null;
    const zoomBox = zoomRect
      ? {{
          left: zoomRect.left - r.left,
          top: zoomRect.top - r.top,
          right: zoomRect.right - r.left,
          bottom: zoomRect.bottom - r.top,
        }}
      : null;

    function boxFor(c) {{
      return {{ left: c.left, top: c.top, right: c.left + tipW, bottom: c.top + tipH }};
    }}
    function fitsInside(c) {{
      return c.left >= tipPad && c.top >= tipPad && c.left + tipW <= r.width - tipPad && c.top + tipH <= r.height - tipPad;
    }}
    function clearsNode(c) {{
      const box = boxFor(c);
      const padClear = 1;
      return (
        box.right + padClear <= b.left ||
        box.left - padClear >= b.right ||
        box.bottom + padClear <= b.top ||
        box.top - padClear >= b.bottom
      );
    }}

    const valid = order.map(k => candidates[k]).filter(c => fitsInside(c) && clearsNode(c));
    let best = null;
    if (valid.length > 0) {{
      if (zoomBox) {{
        best = valid.find(c => overlapArea(boxFor(c), zoomBox) === 0) || null;
        if (!best) {{
          for (const c of valid) {{
            if (c.side === 'above' || c.side === 'below') {{
              const shiftedLeft = clamp(zoomBox.left - tipPad - tipW, tipPad, maxLeft);
              const nudged = {{ side: c.side, left: shiftedLeft, top: c.top }};
              if (fitsInside(nudged) && clearsNode(nudged) && overlapArea(boxFor(nudged), zoomBox) === 0) {{
                best = nudged;
                break;
              }}
            }}
          }}
        }}
        if (!best) best = valid[0];
      }} else {{
        best = valid[0];
      }}
    }} else {{
      // Extreme small-container fallback: clamp into shell and minimize overlap with node
      let minArea = Infinity;
      for (const k of order) {{
        const raw = candidates[k];
        const clamped = {{
          side: raw.side,
          left: clamp(raw.left, tipPad, maxLeft),
          top: clamp(raw.top, tipPad, maxTop),
        }};
        const area = overlapArea(boxFor(clamped), b);
        if (area < minArea) {{
          minArea = area;
          best = clamped;
        }}
      }}
    }}

    const finalBox = boxFor(best);
    const arrowMargin = isMini ? 10 : 12;
    if (isNode && clearsNode(best)) {{
      tip.setAttribute('data-side', best.side);
      if (best.side === 'right' || best.side === 'left') {{
        const ay = clamp(b.cy - finalBox.top, arrowMargin, Math.max(arrowMargin, tipH - arrowMargin));
        tip.style.setProperty('--ay', ay.toFixed(1) + 'px');
      }} else {{
        const ax = clamp(b.cx - finalBox.left, arrowMargin, Math.max(arrowMargin, tipW - arrowMargin));
        tip.style.setProperty('--ax', ax.toFixed(1) + 'px');
      }}
    }} else {{
      tip.setAttribute('data-side', 'none');
    }}

    tip.style.left = best.left.toFixed(1) + 'px';
    tip.style.top = best.top.toFixed(1) + 'px';
    tip.style.visibility = 'visible';
  }}

  let dragging = false, startX = 0, startY = 0, startVB = null;
  svg.addEventListener('mousedown', (e) => {{
    dragging = true; startX = e.clientX; startY = e.clientY;
    startVB = {{ ...vb }};
    hideTip();
  }});
  window.addEventListener('mousemove', (e) => {{
    if (!dragging) return;
    const rect = svg.getBoundingClientRect();
    const scale = Math.max(vb.w / rect.width, vb.h / rect.height);
    const dx = (e.clientX - startX) * scale;
    const dy = (e.clientY - startY) * scale;
    vb.x = startVB.x - dx;
    vb.y = startVB.y - dy;
    clampVB();
    applyVB();
  }});
  window.addEventListener('mouseup', () => {{ dragging = false; }});
  svg.addEventListener('wheel', (e) => {{
    e.preventDefault();
    zoomMap(e.deltaY < 0 ? 1.14 : 0.88);
    if (activeTipEl) positionTip(activeTipEl, e.clientX, e.clientY);
  }}, {{ passive: false }});

  // Interactive hover tooltips
  document.querySelectorAll('[data-tip]').forEach(el => {{
    el.addEventListener('mouseenter', (e) => {{
      if (dragging) return;
      activeTipEl = el;
      tip.innerHTML = el.getAttribute('data-tip');
      positionTip(el, e.clientX, e.clientY);
    }});
    el.addEventListener('mousemove', (e) => {{
      if (dragging) return;
      if (!el.classList.contains('port-node')) {{
        positionTip(el, e.clientX, e.clientY);
      }}
    }});
    el.addEventListener('mouseleave', () => {{
      hideTip();
    }});
  }});

  // Initial-load map choreography (runs once after first paint; never replays on zoom/pan or layer toggles)
  (function runInitialMapAnimation() {{
    // cubic-bezier(0.16, 1, 0.3, 1): fast initial sweep, silky deceleration tail
    function easeOutCurve(t) {{
      if (t <= 0) return 0;
      if (t >= 1) return 1;
      const p1x = 0.16, p1y = 1.0, p2x = 0.3, p2y = 1.0;
      const cx = 3 * p1x, bx = 3 * (p2x - p1x) - cx, ax = 1 - cx - bx;
      const cy = 3 * p1y, by = 3 * (p2y - p1y) - cy, ay = 1 - cy - by;
      let u = t;
      for (let i = 0; i < 6; i++) {{
        const xu = ((ax * u + bx) * u + cx) * u - t;
        const dxu = (3 * ax * u + 2 * bx) * u + cx;
        if (Math.abs(xu) < 1e-5 || Math.abs(dxu) < 1e-6) break;
        u = Math.max(0, Math.min(1, u - xu / dxu));
      }}
      return ((ay * u + by) * u + cy) * u;
    }}

    // Pre-hide routes, ports & hub bars BEFORE first paint so there is zero full-drawn flash
    const portNodes = Array.from(svg.querySelectorAll('.port-node')).sort((a, b) => {{
      return (parseFloat(a.getAttribute('data-x') || '0') || 0) -
             (parseFloat(b.getAttribute('data-x') || '0') || 0);
    }});
    portNodes.forEach(node => {{
      node.style.opacity = '0';
      node.style.transform = 'scale(0.55)';
    }});
    const auxNodes = Array.from(svg.querySelectorAll('.layer-hub-halo, .layer-3tp'));
    auxNodes.forEach(el => {{ el.style.opacity = '0'; }});

    const routeMap = new Map();
    svg.querySelectorAll('path.route-active[data-route]').forEach(el => {{
      const rcode = el.getAttribute('data-route') || '';
      if (!routeMap.has(rcode)) routeMap.set(rcode, []);
      routeMap.get(rcode).push(el);
    }});

    const routeGroups = [];
    const sortedRoutes = Array.from(routeMap.keys()).sort();
    const nRoutes = sortedRoutes.length;
    const routeStagger = nRoutes <= 1 ? 0 : Math.min(80, Math.floor(260 / (nRoutes - 1)));
    const routeDur = nRoutes <= 4 ? 720 : 640;

    sortedRoutes.forEach((rcode, rIdx) => {{
      const els = routeMap.get(rcode).sort((a, b) => {{
        return (parseInt(a.getAttribute('data-leg-idx') || '0', 10) || 0) -
               (parseInt(b.getAttribute('data-leg-idx') || '0', 10) || 0);
      }});
      const legs = [];
      let cum = 0;
      els.forEach(el => {{
        const legIdx = el.getAttribute('data-leg-idx') || '0';
        const halo = svg.querySelector(`path.route-halo[data-route="${{rcode}}"][data-leg-idx="${{legIdx}}"]`);
        const badge = svg.querySelector(`.leg-badge[data-route="${{rcode}}"][data-leg-idx="${{legIdx}}"]`);
        const origDash = el.getAttribute('data-dash') || '';
        let len = 1;
        try {{
          len = Math.max(1, el.getTotalLength());
        }} catch (_err) {{
          len = 1;
        }}
        const dashFull = `${{len.toFixed(2)}} ${{len.toFixed(2)}}`;
        el.style.strokeDasharray = dashFull;
        el.style.strokeDashoffset = len.toFixed(2);
        if (halo) {{
          halo.style.strokeDasharray = dashFull;
          halo.style.strokeDashoffset = len.toFixed(2);
        }}
        if (badge) {{
          badge.style.opacity = '0';
        }}
        legs.push({{
          el,
          halo,
          badge,
          origDash,
          len,
          cumStart: cum,
          cumEnd: cum + len,
          done: false
        }});
        cum += len;
      }});
      routeGroups.push({{
        rcode,
        startMs: 100 + rIdx * routeStagger,
        durMs: routeDur,
        totalLen: Math.max(1, cum),
        legs
      }});
    }});

    const tsBars = Array.from(document.querySelectorAll('#card-ts .ts-fill'));
    const tsVals = Array.from(document.querySelectorAll('#card-ts .ts-val')).map(el => ({{
      el,
      origText: el.textContent || '',
      vol: parseFloat(el.getAttribute('data-vol') || '0') || 0,
      lim: parseFloat(el.getAttribute('data-lim') || '0') || 0
    }}));
    const tsStartMs = 60;
    const tsDurMs = 950;
    tsBars.forEach(bar => {{
      bar.style.transform = 'scaleX(0)';
    }});
    tsVals.forEach(item => {{
      item.el.textContent = `0/${{Math.round(item.lim)}}`;
    }});

    const maxRouteEnd = routeGroups.reduce((mx, g) => Math.max(mx, g.startMs + g.durMs), 0);
    const maxTsEnd = (tsBars.length || tsVals.length) ? (tsStartMs + tsDurMs) : 0;
    const totalAnimMs = Math.max(maxRouteEnd, maxTsEnd, 420);
    let finalized = false;

    function finishLeg(leg) {{
      if (leg.done) return;
      leg.done = true;
      leg.el.style.strokeDashoffset = '0';
      if (leg.origDash) {{
        leg.el.style.strokeDasharray = leg.origDash;
      }} else {{
        leg.el.style.removeProperty('stroke-dasharray');
      }}
      if (leg.halo) {{
        leg.halo.style.strokeDashoffset = '0';
        leg.halo.style.removeProperty('stroke-dasharray');
      }}
      if (leg.badge) {{
        leg.badge.style.opacity = '1';
      }}
    }}

    function finalizeAll() {{
      if (finalized) return;
      finalized = true;
      portNodes.forEach(node => {{
        node.style.opacity = '';
        node.style.transform = '';
      }});
      auxNodes.forEach(el => {{ el.style.opacity = ''; }});
      routeGroups.forEach(grp => {{
        grp.legs.forEach(finishLeg);
      }});
      tsBars.forEach(bar => {{
        bar.style.transform = '';
      }});
      tsVals.forEach(item => {{
        item.el.textContent = item.origText;
      }});
      shell.setAttribute('data-anim-done', String(animToken));
    }}

    function startAnimation() {{
      const t0 = performance.now();
      function tick(now) {{
        if (finalized) return;
        const elapsed = now - t0;

        // Step 1: Ports & Hubs pop-in west -> east
        portNodes.forEach((node, idx) => {{
          const delay = idx * 22;
          if (elapsed <= delay) return;
          const pp = Math.min(1, (elapsed - delay) / 240);
          const pe = easeOutCurve(pp);
          node.style.opacity = pe.toFixed(3);
          node.style.transform = pp >= 1 ? '' : `scale(${{(0.55 + 0.45 * pe).toFixed(3)}})`;
        }});
        if (elapsed > 90) {{
          const ap = Math.min(1, (elapsed - 90) / 240);
          const ae = easeOutCurve(ap);
          auxNodes.forEach(el => {{ el.style.opacity = ap >= 1 ? '' : ae.toFixed(3); }});
        }}

        // Step 2: Active routes draw-in west -> east sequentially per route
        for (const grp of routeGroups) {{
          if (elapsed <= grp.startMs) continue;
          const p = Math.min(1, (elapsed - grp.startMs) / grp.durMs);
          const drawn = easeOutCurve(p) * grp.totalLen;
          for (const leg of grp.legs) {{
            if (leg.done) continue;
            if (p >= 1 || drawn >= leg.cumEnd) {{
              finishLeg(leg);
            }} else if (drawn > leg.cumStart) {{
              const rem = Math.max(0, leg.len - (drawn - leg.cumStart));
              const remStr = rem.toFixed(2);
              leg.el.style.strokeDashoffset = remStr;
              if (leg.halo) leg.halo.style.strokeDashoffset = remStr;
            }}
          }}
        }}

        // Step 3: Hub bars & count-up
        if (tsBars.length || tsVals.length) {{
          const tp = Math.max(0, Math.min(1, (elapsed - tsStartMs) / tsDurMs));
          const te = easeOutCurve(tp);
          tsBars.forEach(bar => {{
            bar.style.transform = tp >= 1 ? '' : `scaleX(${{te.toFixed(4)}})`;
          }});
          tsVals.forEach(item => {{
            item.el.textContent = tp >= 1
              ? item.origText
              : `${{Math.round(item.vol * te)}}/${{Math.round(item.lim)}}`;
          }});
        }}

        if (elapsed < totalAnimMs) {{
          requestAnimationFrame(tick);
        }} else {{
          finalizeAll();
        }}
      }}
      requestAnimationFrame(tick);
      setTimeout(finalizeAll, totalAnimMs + 220);
    }}

    // Wait for first paint + minimal settle so routes draw promptly without awkward lag
    requestAnimationFrame(() => {{
      requestAnimationFrame(() => {{
        setTimeout(startAnimation, 35);
      }});
    }});
    // Hard safety net so map can NEVER get stuck hidden
    setTimeout(finalizeAll, totalAnimMs + 900);
  }})();
}})();
</script>
</body>
</html>
"""


def render_nusa_network_map(
    dataset: KPNBDataset,
    ev: NetworkEvaluation,
    *,
    mode: str = "overview",
    show_inactive_default: bool = False,
    direction_filter: str = "Both Directions",
    highlight_route: str = "All Active Routes",
    height_px: int = 470,
    anim_token: int = 0,
) -> None:
    """Render the interactive cartographic archipelago map inside Streamlit."""
    map_html = build_nusa_cartographic_map_html(
        dataset=dataset,
        ev=ev,
        mode=mode,
        show_inactive_default=show_inactive_default,
        direction_filter=direction_filter,
        highlight_route=highlight_route,
        height_px=height_px,
        anim_token=anim_token,
    )
    components.html(map_html, height=height_px, scrolling=False)


# Calibrated non-overlapping route toggle badge anchors (leg_u, leg_w, bezier_t)
_MANUAL_BADGE_ANCHORS: dict[str, tuple[str, str, float]] = {
    "R1": ("BNR", "KRT", 0.50),
    "R2": ("TKU", "TSM", 0.50),
    "R3": ("TSM", "PGD", 0.50),
    "R4": ("BNR", "TRB", 0.50),
    "R5": ("BNR", "TMT", 0.62),
    "R6": ("TSM", "TMT", 0.34),
    "R7": ("LSJ", "KRT", 0.50),
    "R8": ("TKU", "BNR", 0.50),
}

# Clean label offsets (dx, dy) in SVG units for the compact interactive Plotly map
_MANUAL_PORT_LABEL_SHIFT: dict[str, tuple[float, float, str]] = {
    "TKU": (0.0, -19.0, "center"),
    "TSM": (-2.0, 21.0, "center"),
    "BNR": (-20.0, -14.0, "right"),
    "TRB": (18.0, -14.0, "left"),
    "PGD": (-14.0, 19.0, "right"),
    "LSJ": (14.0, 19.0, "left"),
    "KRT": (21.0, 3.0, "left"),
    "TMT": (18.0, -14.0, "left"),
    "SRD": (-4.0, -19.0, "center"),
}


def _extract_svg_group_paths(group_id: str) -> list[str]:
    """Extract normalized SVG path `d` strings from a named group in `_ARCHIPELAGO_ISLANDS_SVG`."""
    m = re.search(rf'<g id="{re.escape(group_id)}"[^>]*>(.*?)</g>', _ARCHIPELAGO_ISLANDS_SVG, flags=re.S)
    if not m:
        return []
    return [" ".join(d.split()) for d in re.findall(r'd="([^"]+)"', m.group(1))]


def _bezier_point_svg(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    curve: float,
    t: float = 0.5,
) -> tuple[float, float]:
    """Evaluate a point along the quadratic Bezier curve in SVG viewBox coordinates."""
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1.0
    cx = mx + (-dy / norm) * curve
    cy = my + (dx / norm) * curve
    px = (1.0 - t) ** 2 * x0 + 2.0 * (1.0 - t) * t * cx + t**2 * x1
    py = (1.0 - t) ** 2 * y0 + 2.0 * (1.0 - t) * t * cy + t**2 * y1
    return round(px, 2), round(py, 2)


def _sample_quad_bezier_svg(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    curve: float,
    n: int = 18,
) -> tuple[list[float], list[float]]:
    """Sample `n` points along the quadratic Bezier curve between two SVG coordinates."""
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1.0
    cx = mx + (-dy / norm) * curve
    cy = my + (dx / norm) * curve
    ts = np.linspace(0.0, 1.0, n)
    xs = ((1.0 - ts) ** 2 * x0 + 2.0 * (1.0 - ts) * ts * cx + ts**2 * x1).tolist()
    ys = ((1.0 - ts) ** 2 * y0 + 2.0 * (1.0 - ts) * ts * cy + ts**2 * y1).tolist()
    return xs, ys


def build_manual_simulator_map_figure(
    dataset: KPNBDataset,
    manual_routes: dict[str, dict],
    *,
    height_px: int = 290,
    newly_enabled_routes: Optional[set[str] | list[str]] = None,
) -> go.Figure:
    """
    Build a crisp Ocean-styled Plotly archipelago map for the Manual Simulator.
    Reuses the exact MDS port coordinates, archipelago island polygons, and Bezier route curves
    from `nusa_map.py`, and attaches clickable route badges (`R1`–`R8`) plus clickable route lines
    so clicking any route toggles it active/inactive via native `st.plotly_chart(..., on_select="rerun")`.
    """
    port_coords_nm, _ = compute_distance_mds_coords(dataset)
    svg_coords = {p: _nm_to_svg(x, y) for p, (x, y) in port_coords_nm.items()}
    ts_set = set(dataset.transshipment_ports)
    newly_enabled_sorted = sorted(
        rc
        for rc in (newly_enabled_routes or ())
        if rc in dataset.routes and bool(manual_routes.get(rc, {}).get("active", False))
    )

    fig = go.Figure()

    # 1. Archipelago backdrop shapes (graticules, bathymetry shelves, white Indonesian-style islands)
    shapes: list[dict] = []
    for gx in (140, 340, 540, 740, 940):
        shapes.append(
            dict(
                type="line",
                x0=gx,
                x1=gx,
                y0=36,
                y1=524,
                line=dict(color="rgba(133, 181, 194, 0.24)", width=0.8),
                layer="below",
            )
        )
    for gy in (120, 280, 440):
        shapes.append(
            dict(
                type="line",
                x0=0,
                x1=1000,
                y0=gy,
                y1=gy,
                line=dict(color="rgba(133, 181, 194, 0.24)", width=0.8),
                layer="below",
            )
        )
    for d_path in _extract_svg_group_paths("bathymetry-shelves"):
        shapes.append(
            dict(
                type="path",
                path=d_path,
                fillcolor="rgba(198, 228, 234, 0.62)",
                line=dict(width=0),
                layer="below",
            )
        )
    for d_path in _extract_svg_group_paths("bathymetry-inner"):
        shapes.append(
            dict(
                type="path",
                path=d_path,
                fillcolor="rgba(216, 239, 243, 0.60)",
                line=dict(width=0),
                layer="below",
            )
        )
    for d_path in _extract_svg_group_paths("archipelago-land"):
        shapes.append(
            dict(
                type="path",
                path=d_path,
                fillcolor="#FFFFFF",
                line=dict(color="#A7CFD9", width=1.15),
                layer="below",
            )
        )

    # Subtle outer nautical frame
    shapes.append(
        dict(
            type="rect",
            x0=0,
            x1=1000,
            y0=36,
            y1=524,
            line=dict(color="#B7D2DC", width=1.5),
            fillcolor="rgba(0,0,0,0)",
            layer="above",
        )
    )

    # 2. Inactive candidate routes underneath (dashed slate lines, clickable to activate)
    route_codes = sorted(dataset.routes.keys())
    for rcode in route_codes:
        rstate = manual_routes.get(rcode, {})
        if bool(rstate.get("active", False)):
            continue
        rspec = dataset.routes[rcode]
        curve = _SVG_ROUTE_CURVE.get(rcode, 0.0)
        seq_str = " → ".join(rspec.outbound_sequence)
        xs_all: list[Optional[float]] = []
        ys_all: list[Optional[float]] = []
        for idx_leg, (u, w) in enumerate(rspec.outbound_legs):
            if u not in svg_coords or w not in svg_coords:
                continue
            lx, ly = _sample_quad_bezier_svg(*svg_coords[u], *svg_coords[w], curve, n=18)
            if idx_leg > 0:
                xs_all.append(None)
                ys_all.append(None)
            xs_all.extend(lx)
            ys_all.extend(ly)
        if xs_all:
            fig.add_trace(
                go.Scatter(
                    name=f"nusa_inact_lane_{rcode}",
                    x=xs_all,
                    y=ys_all,
                    mode="lines",
                    line=dict(color="rgba(122, 151, 166, 0.56)", width=1.8, dash="dot"),
                    customdata=[rcode if v is not None else "" for v in xs_all],
                    hovertemplate=(
                        f"<b>{rcode} · Tidak aktif</b><br>"
                        f"{seq_str}<br>"
                        f"<span style='color:#83E7DE'>Klik untuk mengaktifkan</span><extra></extra>"
                    ),
                    showlegend=False,
                )
            )

    # 3. Active routes on top (white halo + crisp Ocean curve, clickable to deactivate)
    for rcode in route_codes:
        rstate = manual_routes.get(rcode, {})
        if not bool(rstate.get("active", False)):
            continue
        rspec = dataset.routes[rcode]
        st_cfg = _MAP_ROUTE_STYLE.get(rcode, {"color": "#22738C", "dash": "", "width": 2.6})
        color = st_cfg["color"]
        dash_mode = "dash" if st_cfg.get("dash") else "solid"
        base_w = float(st_cfg.get("width", 2.6)) + 0.5
        curve = _SVG_ROUTE_CURVE.get(rcode, 10.0)
        seq_str = " → ".join(rspec.outbound_sequence)
        vtype = rstate.get("vessel", rspec.allowed_vessel_types[0])
        spd = float(rstate.get("speed", 12.0))
        freq = int(rstate.get("freq", 1))
        spd_txt = f"{spd:g}".replace(".", ",")
        cap_teu = dataset.vessels[vtype].capacity_teu if vtype in dataset.vessels else 0

        xs_all = []
        ys_all = []
        for idx_leg, (u, w) in enumerate(rspec.outbound_legs):
            if u not in svg_coords or w not in svg_coords:
                continue
            lx, ly = _sample_quad_bezier_svg(*svg_coords[u], *svg_coords[w], curve, n=20)
            if idx_leg > 0:
                xs_all.append(None)
                ys_all.append(None)
            xs_all.extend(lx)
            ys_all.extend(ly)
        if xs_all:
            # Crisp white halo
            fig.add_trace(
                go.Scatter(
                    name=f"nusa_active_halo_{rcode}",
                    x=xs_all,
                    y=ys_all,
                    mode="lines",
                    line=dict(color="rgba(255, 255, 255, 0.80)", width=base_w + 3.0),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
            # Active shipping lane
            fig.add_trace(
                go.Scatter(
                    name=f"nusa_active_lane_{rcode}",
                    x=xs_all,
                    y=ys_all,
                    mode="lines",
                    line=dict(color=color, width=base_w, dash=dash_mode),
                    customdata=[rcode if v is not None else "" for v in xs_all],
                    hovertemplate=(
                        f"<b>{rcode} · Aktif</b> ({vtype} · {cap_teu} TEU · {spd_txt} kn · {freq}x/mgg)<br>"
                        f"{seq_str}<br>"
                        f"<span style='color:#83E7DE'>Klik untuk menonaktifkan</span><extra></extra>"
                    ),
                    showlegend=False,
                )
            )

    # 4. Port Pins (Hubs, Branch Ports, 3TP Triangles) — customdata="PORT" so clicks don't toggle routes
    hub_x, hub_y, hub_txt = [], [], []
    br_x, br_y, br_txt = [], [], []
    t3p_x, t3p_y, t3p_txt = [], [], []
    annotations: list[dict] = [
        dict(
            x=152,
            y=254,
            text="<i>Selat Semeru</i>",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=9.5, color="rgba(109, 155, 170, 0.78)"),
        ),
        dict(
            x=456,
            y=342,
            text="<i>LAUT BAHARI</i>",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=10.5, color="rgba(93, 143, 158, 0.65)"),
        ),
        dict(
            x=812,
            y=372,
            text="<i>LAUT TIMUR RAYA</i>",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=9.5, color="rgba(93, 143, 158, 0.65)"),
        ),
        dict(
            x=632,
            y=466,
            text="<i>SAMUDRA SELATAN</i>",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=9.5, color="rgba(93, 143, 158, 0.62)"),
        ),
        dict(
            x=392,
            y=110,
            text="P. BONE",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=8.5, color="#8DAAB5"),
        ),
        dict(
            x=706,
            y=316,
            text="P. TIMUR",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=8.5, color="#8DAAB5"),
        ),
        dict(
            x=956,
            y=346,
            text="P. SORINDO",
            showarrow=False,
            captureevents=False,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=8.5, color="#8DAAB5"),
        ),
    ]

    for pcode in dataset.port_order:
        if pcode not in svg_coords:
            continue
        port = dataset.ports[pcode]
        sx, sy = svg_coords[pcode]
        is_hub = pcode in ts_set
        is_3tp = bool(port.is_3tp)
        role_lbl = "Hub transshipment" if is_hub else ("Prioritas 3TP" if is_3tp else "Pelabuhan cabang")
        hover_txt = f"<b>{pcode}: {port.name}</b><br>{role_lbl}"
        if is_hub:
            hub_x.append(sx)
            hub_y.append(sy)
            hub_txt.append(hover_txt)
        else:
            br_x.append(sx)
            br_y.append(sy)
            br_txt.append(hover_txt)
        if is_3tp:
            t3p_x.append(sx + 13.0)
            t3p_y.append(sy + 2.0)
            t3p_txt.append(f"<b>{pcode}</b> · Pelabuhan prioritas 3TP")

        dx, dy, align = _MANUAL_PORT_LABEL_SHIFT.get(pcode, (0.0, -18.0, "center"))
        annotations.append(
            dict(
                x=sx + dx,
                y=sy + dy,
                text=f"<b>{pcode}</b>",
                showarrow=False,
                captureevents=False,
                xanchor=align,
                yanchor="middle",
                font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=10.5, color="#0F2C40"),
                bgcolor="rgba(255, 255, 255, 0.80)",
                borderpad=1.5,
            )
        )

    if br_x:
        fig.add_trace(
            go.Scatter(
                name="nusa_ports_branch",
                x=br_x,
                y=br_y,
                mode="markers",
                marker=dict(size=9.5, color="#FFFFFF", line=dict(color="#22738C", width=2.2)),
                customdata=["PORT"] * len(br_x),
                text=br_txt,
                hovertemplate="%{text}<extra></extra>",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )
    if hub_x:
        fig.add_trace(
            go.Scatter(
                name="nusa_ports_hub",
                x=hub_x,
                y=hub_y,
                mode="markers",
                marker=dict(size=13.5, color="#FFFFFF", line=dict(color="#0F2C40", width=2.6)),
                customdata=["PORT"] * len(hub_x),
                text=hub_txt,
                hovertemplate="%{text}<extra></extra>",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                name="nusa_ports_hub_dot",
                x=hub_x,
                y=hub_y,
                mode="markers",
                marker=dict(size=4.8, color="#0F2C40"),
                hoverinfo="skip",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )
    if t3p_x:
        fig.add_trace(
            go.Scatter(
                name="nusa_ports_3tp",
                x=t3p_x,
                y=t3p_y,
                mode="markers",
                marker=dict(symbol="triangle-up", size=8.5, color="#E8BD55", line=dict(color="#B88B28", width=1.0)),
                customdata=["PORT"] * len(t3p_x),
                text=t3p_txt,
                hovertemplate="%{text}<extra></extra>",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )

    # 5. Interactive Clickable Route Toggle Badges (R1–R8) on the topmost layer
    act_bx, act_by, act_lbl, act_col, act_cd, act_hov = [], [], [], [], [], []
    inact_bx, inact_by, inact_lbl, inact_cd, inact_hov = [], [], [], [], []

    for rcode in route_codes:
        rspec = dataset.routes[rcode]
        rstate = manual_routes.get(rcode, {})
        is_act = bool(rstate.get("active", False))
        curve = _SVG_ROUTE_CURVE.get(rcode, 0.0)

        anchor = _MANUAL_BADGE_ANCHORS.get(rcode)
        if anchor and (anchor[0], anchor[1]) in rspec.outbound_legs and anchor[0] in svg_coords and anchor[1] in svg_coords:
            u, w, t_val = anchor
        elif rspec.outbound_legs:
            u, w = rspec.outbound_legs[0]
            t_val = 0.50
        else:
            continue
        bx, by = _bezier_point_svg(*svg_coords[u], *svg_coords[w], curve, t=t_val)
        seq_str = " → ".join(rspec.outbound_sequence)

        if is_act:
            vtype = rstate.get("vessel", rspec.allowed_vessel_types[0])
            spd = float(rstate.get("speed", 12.0))
            freq = int(rstate.get("freq", 1))
            spd_txt = f"{spd:g}".replace(".", ",")
            st_cfg = _MAP_ROUTE_STYLE.get(rcode, {"color": "#22738C"})
            act_bx.append(bx)
            act_by.append(by)
            act_lbl.append(f"<b>{rcode}</b>")
            act_col.append(st_cfg["color"])
            act_cd.append(rcode)
            act_hov.append(
                f"<b>{rcode} · Aktif</b> (klik untuk nonaktifkan)<br>"
                f"Kelas {vtype} · {spd_txt} kn · {freq}x/mgg<br>{seq_str}"
            )
        else:
            inact_bx.append(bx)
            inact_by.append(by)
            inact_lbl.append(f"<b>{rcode}</b>")
            inact_cd.append(rcode)
            inact_hov.append(
                f"<b>{rcode} · Tidak aktif</b> (klik untuk aktifkan)<br>{seq_str}"
            )

    if inact_bx:
        fig.add_trace(
            go.Scatter(
                name="nusa_inact_badges",
                x=inact_bx,
                y=inact_by,
                mode="markers+text",
                text=inact_lbl,
                textposition="middle center",
                textfont=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=9.5, color="#4E6778"),
                marker=dict(
                    symbol="circle",
                    size=24,
                    color="rgba(255, 255, 255, 0.94)",
                    line=dict(color="#8FAAB8", width=1.6),
                ),
                customdata=inact_cd,
                hovertext=inact_hov,
                hovertemplate="%{hovertext}<extra></extra>",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )

    if act_bx:
        fig.add_trace(
            go.Scatter(
                name="nusa_act_badges",
                x=act_bx,
                y=act_by,
                mode="markers+text",
                text=act_lbl,
                textposition="middle center",
                textfont=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=10, color="#FFFFFF"),
                marker=dict(
                    symbol="circle",
                    size=27,
                    color=act_col,
                    line=dict(color="#FFFFFF", width=2.2),
                ),
                customdata=act_cd,
                hovertext=act_hov,
                hovertemplate="%{hovertext}<extra></extra>",
                selected=dict(marker=dict(opacity=1.0)),
                unselected=dict(marker=dict(opacity=1.0)),
                showlegend=False,
            )
        )

    fig.update_layout(
        height=height_px,
        margin=dict(l=0, r=0, t=0, b=0),
        plot_bgcolor="#DDF0F4",
        paper_bgcolor="#DDF0F4",
        shapes=shapes,
        annotations=annotations,
        xaxis=dict(range=[0, 1000], visible=False, fixedrange=True, showgrid=False, zeroline=False),
        yaxis=dict(range=[524, 36], visible=False, fixedrange=True, showgrid=False, zeroline=False),
        clickmode="event+select",
        dragmode=False,
        hovermode="closest",
        hoverlabel=dict(
            bgcolor="rgba(15, 44, 64, 0.96)",
            bordercolor="rgba(131, 231, 222, 0.35)",
            font=dict(family="Inter, Plus Jakarta Sans, sans-serif", size=12, color="#FFFFFF"),
        ),
        showlegend=False,
        meta={"nusa_manual_map": True, "newly_enabled": newly_enabled_sorted},
    )
    return fig


def _build_manual_route_anim_script(newly_enabled: list[str], anim_seq: int) -> str:
    """Build a zero-height iframe script that animates ONLY newly enabled route paths & badges on the Manual Simulator Plotly map."""
    routes_json = json.dumps(newly_enabled)
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"></head><body>
<script>
(function() {{
  try {{
    const parentWin = window.parent;
    const doc = parentWin && parentWin.document;
    if (!doc) return;

    const newlyEnabled = {routes_json};
    const animSeq = {int(anim_seq)};

    // cubic-bezier(0.16, 1, 0.3, 1): fast initial sweep, silky deceleration tail
    function easeOutCurve(t) {{
      if (t <= 0) return 0;
      if (t >= 1) return 1;
      const p1x = 0.16, p1y = 1.0, p2x = 0.3, p2y = 1.0;
      const cx = 3 * p1x, bx = 3 * (p2x - p1x) - cx, ax = 1 - cx - bx;
      const cy = 3 * p1y, by = 3 * (p2y - p1y) - cy, ay = 1 - cy - by;
      let u = t;
      for (let i = 0; i < 6; i++) {{
        const xu = ((ax * u + bx) * u + cx) * u - t;
        const dxu = (3 * ax * u + 2 * bx) * u + cx;
        if (Math.abs(xu) < 1e-5 || Math.abs(dxu) < 1e-6) break;
        u = Math.max(0, Math.min(1, u - xu / dxu));
      }}
      return ((ay * u + by) * u + cy) * u;
    }}

    function findManualPlot() {{
      const plots = doc.querySelectorAll('.js-plotly-plot');
      for (const p of plots) {{
        const meta = (p._fullLayout && p._fullLayout.meta) || (p.layout && p.layout.meta);
        if (meta && meta.nusa_manual_map) {{
          p.setAttribute('data-nusa-manual-map', '1');
          return p;
        }}
      }}
      return null;
    }}

    function mapScatterGroups(gd) {{
      const fullData = Array.isArray(gd._fullData) ? gd._fullData : [];
      const groups = Array.from(gd.querySelectorAll('.scatterlayer > g.trace.scatter'));
      const byName = new Map();
      let visIdx = 0;
      for (const tr of fullData) {{
        if (!tr || tr.type !== 'scatter' || tr.visible === false || tr.visible === 'legendonly') continue;
        let grp = null;
        if (tr.uid) {{
          grp = gd.querySelector('.scatterlayer > g.trace.scatter.trace' + tr.uid);
        }}
        if (!grp && visIdx < groups.length) {{
          grp = groups[visIdx];
        }}
        visIdx += 1;
        if (grp && tr.name) {{
          byName.set(tr.name, {{ trace: tr, group: grp }});
        }}
      }}
      return byName;
    }}

    function tryRunAnimation(attemptsLeft) {{
      const gd = findManualPlot();
      if (!gd || !Array.isArray(gd._fullData) || gd._fullData.length === 0) {{
        if (attemptsLeft > 0) parentWin.requestAnimationFrame(() => tryRunAnimation(attemptsLeft - 1));
        return;
      }}
      if (!newlyEnabled.length) return;
      if (gd.dataset.nusaManualAnimSeq === String(animSeq)) return;

      const byName = mapScatterGroups(gd);
      const targets = [];
      let allReady = true;

      for (const rcode of newlyEnabled) {{
        const laneEntry = byName.get('nusa_active_lane_' + rcode);
        const haloEntry = byName.get('nusa_active_halo_' + rcode);
        const lanePath = laneEntry && laneEntry.group ? laneEntry.group.querySelector('path.js-line') : null;
        if (!lanePath) {{
          allReady = false;
          break;
        }}
        let laneLen = 0;
        try {{ laneLen = lanePath.getTotalLength(); }} catch (_err) {{ laneLen = 0; }}
        if (!(laneLen > 0)) {{
          allReady = false;
          break;
        }}
        const haloPath = haloEntry && haloEntry.group ? haloEntry.group.querySelector('path.js-line') : null;
        let haloLen = laneLen;
        if (haloPath) {{
          try {{ haloLen = Math.max(1, haloPath.getTotalLength()); }} catch (_err) {{ haloLen = laneLen; }}
        }}
        targets.push({{
          rcode,
          lanePath,
          haloPath,
          laneLen,
          haloLen,
          origLaneDash: lanePath.style.strokeDasharray || '',
          origHaloDash: haloPath ? (haloPath.style.strokeDasharray || '') : '',
          badgePoint: null,
          badgeText: null,
          basePointTf: ''
        }});
      }}

      if (!allReady) {{
        if (attemptsLeft > 0) parentWin.requestAnimationFrame(() => tryRunAnimation(attemptsLeft - 1));
        return;
      }}

      gd.dataset.nusaManualAnimSeq = String(animSeq);

      // Pair midpoint badges for ONLY the newly enabled routes
      const badgeEntry = byName.get('nusa_act_badges');
      if (badgeEntry && badgeEntry.trace && badgeEntry.group) {{
        const cd = Array.isArray(badgeEntry.trace.customdata) ? badgeEntry.trace.customdata : [];
        const pts = badgeEntry.group.querySelectorAll('.points path.point');
        const txts = badgeEntry.group.querySelectorAll('.text .textpoint');
        for (const tgt of targets) {{
          const bIdx = cd.indexOf(tgt.rcode);
          if (bIdx >= 0) {{
            if (pts[bIdx]) {{
              tgt.badgePoint = pts[bIdx];
              tgt.basePointTf = pts[bIdx].getAttribute('transform') || '';
              pts[bIdx].style.opacity = '0';
            }}
            if (txts[bIdx]) {{
              tgt.badgeText = txts[bIdx];
              txts[bIdx].style.opacity = '0';
            }}
          }}
        }}
      }}

      const staggerMs = targets.length <= 1 ? 0 : Math.min(65, Math.floor(200 / (targets.length - 1)));
      const drawDurMs = 850;
      const maxEndMs = (targets.length - 1) * staggerMs + drawDurMs;

      targets.forEach((tgt, idx) => {{
        tgt.startMs = idx * staggerMs;
        tgt.done = false;
        const laneDashFull = `${{tgt.laneLen.toFixed(2)}} ${{tgt.laneLen.toFixed(2)}}`;
        tgt.lanePath.style.strokeDasharray = laneDashFull;
        tgt.lanePath.style.strokeDashoffset = tgt.laneLen.toFixed(2);
        if (tgt.haloPath) {{
          const haloDashFull = `${{tgt.haloLen.toFixed(2)}} ${{tgt.haloLen.toFixed(2)}}`;
          tgt.haloPath.style.strokeDasharray = haloDashFull;
          tgt.haloPath.style.strokeDashoffset = tgt.haloLen.toFixed(2);
        }}
      }});

      let finalized = false;
      function finishTarget(tgt) {{
        if (tgt.done) return;
        tgt.done = true;
        tgt.lanePath.style.strokeDashoffset = '0';
        tgt.lanePath.style.strokeDasharray = tgt.origLaneDash;
        if (tgt.haloPath) {{
          tgt.haloPath.style.strokeDashoffset = '0';
          tgt.haloPath.style.strokeDasharray = tgt.origHaloDash;
        }}
        if (tgt.badgePoint) {{
          tgt.badgePoint.style.opacity = '';
          if (tgt.basePointTf) tgt.badgePoint.setAttribute('transform', tgt.basePointTf);
        }}
        if (tgt.badgeText) {{
          tgt.badgeText.style.opacity = '';
        }}
      }}

      function finalizeAll() {{
        if (finalized) return;
        finalized = true;
        targets.forEach(finishTarget);
      }}

      const t0 = parentWin.performance ? parentWin.performance.now() : performance.now();
      function tick(now) {{
        if (finalized) return;
        const elapsed = now - t0;
        for (const tgt of targets) {{
          if (tgt.done || elapsed <= tgt.startMs) continue;
          const p = Math.min(1, (elapsed - tgt.startMs) / drawDurMs);
          if (p >= 1) {{
            finishTarget(tgt);
          }} else {{
            const e = easeOutCurve(p);
            tgt.lanePath.style.strokeDashoffset = (tgt.laneLen * (1 - e)).toFixed(2);
            if (tgt.haloPath) {{
              tgt.haloPath.style.strokeDashoffset = (tgt.haloLen * (1 - e)).toFixed(2);
            }}
            if (p > 0.42) {{
              const bp = Math.min(1, (p - 0.42) / 0.58);
              const be = easeOutCurve(bp);
              const sc = 0.55 + 0.45 * be;
              if (tgt.badgePoint) {{
                tgt.badgePoint.style.opacity = be.toFixed(3);
                if (tgt.basePointTf) {{
                  tgt.badgePoint.setAttribute('transform', `${{tgt.basePointTf}} scale(${{sc.toFixed(3)}})`);
                }}
              }}
              if (tgt.badgeText) {{
                tgt.badgeText.style.opacity = be.toFixed(3);
              }}
            }}
          }}
        }}
        if (elapsed < maxEndMs) {{
          parentWin.requestAnimationFrame(tick);
        }} else {{
          finalizeAll();
        }}
      }}

      parentWin.requestAnimationFrame(tick);
      parentWin.setTimeout(finalizeAll, maxEndMs + 160);
    }}

    parentWin.requestAnimationFrame(() => tryRunAnimation(90));
  }} catch (_err) {{
    // Fail safely with static map intact
  }}
}})();
</script>
</body></html>"""


def render_manual_simulator_live_map(
    dataset: KPNBDataset,
    manual_routes: dict[str, dict],
    *,
    chart_key: str,
    height_px: int = 290,
    newly_enabled_routes: Optional[set[str] | list[str]] = None,
) -> Optional[str]:
    """
    Render the live interactive archipelago map for the Manual Simulator using native
    Streamlit `st.plotly_chart(..., on_select="rerun", selection_mode="points")`.
    Returns the clicked route code (`R1`–`R8`) if a route badge or lane was clicked, else `None`.
    When `newly_enabled_routes` is non-empty, animates ONLY those newly activated routes
    drawing in west-to-east without flickering already-active routes.
    """
    newly_enabled_list = sorted(
        rc
        for rc in (newly_enabled_routes or ())
        if rc in dataset.routes and bool(manual_routes.get(rc, {}).get("active", False))
    )
    fig = build_manual_simulator_map_figure(
        dataset,
        manual_routes,
        height_px=height_px,
        newly_enabled_routes=newly_enabled_list,
    )
    evt = st.plotly_chart(
        fig,
        width="stretch",
        theme=None,
        key=chart_key,
        on_select="rerun",
        selection_mode="points",
        config={"displayModeBar": False, "scrollZoom": False, "doubleClick": False},
    )

    n_active = sum(1 for rc in dataset.routes if bool(manual_routes.get(rc, {}).get("active", False)))
    n_total = len(dataset.routes)
    tri_svg = '<svg width="10" height="10" viewBox="0 0 12 12" style="vertical-align:-1px;" aria-hidden="true"><polygon points="6,1.2 10.8,9.8 1.2,9.8" fill="#E8BD55" stroke="#B88B28" stroke-width="0.9" stroke-linejoin="round"/></svg>'
    st.markdown(
        '<div data-nusa-manual-map="1" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px 12px;'
        'padding:4px 2px 8px 2px;font-size:var(--fs-sm);color:#4E6778;">'
        '<span>Klik label rute (R1–R8) di peta atau centang di bawah untuk mengaktifkan/menonaktifkan rute.</span>'
        '<span style="display:inline-flex;align-items:center;gap:10px;white-space:nowrap;">'
        f'<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:8px;height:8px;border-radius:50%;background:#0F2C40;display:inline-block;"></span>Aktif ({n_active}/{n_total})</span>'
        '<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:8px;height:8px;border-radius:50%;background:#FFFFFF;border:1.5px solid #8FAAB8;display:inline-block;"></span>Nonaktif</span>'
        '<span style="display:inline-flex;align-items:center;gap:4px;"><span style="width:9px;height:9px;border-radius:50%;border:2px solid #0F2C40;background:#FFFFFF;display:inline-block;"></span>Hub</span>'
        f'<span style="display:inline-flex;align-items:center;gap:3px;">{tri_svg} 3TP</span>'
        '</span></div>',
        unsafe_allow_html=True,
    )

    if newly_enabled_list:
        anim_seq = int(st.session_state.get("_nusa_manual_anim_seq", 0)) + 1
        st.session_state["_nusa_manual_anim_seq"] = anim_seq
        components.html(
            _build_manual_route_anim_script(newly_enabled_list, anim_seq),
            height=1,
            scrolling=False,
        )

    if evt is None:
        return None
    sel = evt.get("selection") if isinstance(evt, dict) else getattr(evt, "selection", None)
    if not sel:
        return None
    points = sel.get("points") if isinstance(sel, dict) else getattr(sel, "points", None)
    if not points:
        return None
    for pt in points:
        cd = pt.get("customdata") if isinstance(pt, dict) else getattr(pt, "customdata", None)
        if isinstance(cd, (list, tuple)) and cd:
            cd = cd[0]
        if isinstance(cd, str) and cd in dataset.routes:
            return cd
    return None

