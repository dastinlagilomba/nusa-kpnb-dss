"""Interactive Plotly charts and 9-port Nusantara Bahari maritime network visualizer."""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation
from kpnb.scenario_analysis import ScenarioRunResult

def compute_distance_mds_coords(dataset: KPNBDataset) -> tuple[dict[str, tuple[float, float]], float]:
    """
    Derive 2D relative schematic port coordinates strictly from the official symmetric
    distance matrix (Tabel D.2) via Classical Multidimensional Scaling (MDS).
    No geographic lat/lon coordinates are invented; pairwise Euclidean distances match
    Tabel D.2 to ~1.0 nm RMSE (99.8% variance explained).
    """
    ports = list(dataset.port_order)
    n = len(ports)
    D = np.array([[float(dataset.distance_nm[(o, d)]) for d in ports] for o in ports], dtype=float)
    D2 = D ** 2
    J = np.eye(n) - np.ones((n, n)) / n
    B = -0.5 * J @ D2 @ J
    vals, vecs = np.linalg.eigh(B)
    idx = np.argsort(vals)[::-1][:2]
    coords = vecs[:, idx] * np.sqrt(np.maximum(vals[idx], 0.0))

    # Anchor westernmost hub TKU at (0, 0) and orient TKU -> SRD along +x
    if "TKU" in ports:
        coords = coords - coords[ports.index("TKU")]
    if "SRD" in ports:
        srd = coords[ports.index("SRD")]
        ang = math.atan2(float(srd[1]), float(srd[0]))
        c_a, s_a = math.cos(-ang), math.sin(-ang)
        rot = np.array([[c_a, -s_a], [s_a, c_a]])
        coords = coords @ rot.T
    # Keep northern branch (TRB) above southern branch (PGD/LSJ) consistently
    if "TRB" in ports and "PGD" in ports:
        if coords[ports.index("TRB"), 1] < coords[ports.index("PGD"), 1]:
            coords[:, 1] *= -1.0

    D_hat = np.linalg.norm(coords[:, None, :] - coords[None, :, :], axis=-1)
    rmse_nm = float(np.sqrt(np.mean((D - D_hat) ** 2)))
    return {p: (float(coords[i, 0]), float(coords[i, 1])) for i, p in enumerate(ports)}, rmse_nm


ROUTE_COLORS: dict[str, str] = {
    "R1": "#0F2C40",  # Night Teal
    "R2": "#0F2C40",  # Night Teal
    "R3": "#22738C",  # Peacock
    "R4": "#2FB8B7",  # Turquoise
    "R5": "#1B5E75",  # Deep Peacock
    "R6": "#52B7B8",  # Soft Turquoise
    "R7": "#22738C",  # Peacock
    "R8": "#3BC3C2",  # Bright Turquoise
}

# Schematic curvature offsets (in nautical-mile units) so overlapping pendulum legs remain legible
ROUTE_CURVE_OFFSET: dict[str, float] = {
    "R1": 28.0,
    "R2": -34.0,
    "R3": -28.0,
    "R4": 38.0,
    "R5": 42.0,
    "R6": -48.0,
    "R7": -22.0,
    "R8": 20.0,
}

# Stylized illustrative archipelago silhouettes layered behind exact Tabel D.2 MDS port nodes
_ILLUSTRATIVE_ISLANDS: list[tuple[list[float], list[float]]] = [
    ([-160, -90, 40, 210, 390, 560, 620, 480, 280, 110, -40, -160], [-195, -55, -18, -32, -78, -95, -155, -210, -215, -195, -185, -195]),
    ([640, 740, 880, 1080, 1270, 1340, 1210, 1040, 860, 710, 640], [105, 195, 225, 230, 205, 145, 118, 128, 98, 102, 105]),
    ([780, 960, 1120, 1310, 1380, 1240, 1020, 820, 780], [-145, -138, -158, -172, -215, -225, -210, -195, -145]),
    ([1470, 1590, 1740, 1890, 1960, 1840, 1680, 1530, 1470], [-62, -28, 15, 58, 18, -42, -88, -108, -62]),
    ([2260, 2370, 2530, 2560, 2480, 2330, 2260], [18, 72, 95, -135, -165, -92, 18]),
]


def _curved_segment(x0: float, y0: float, x1: float, y1: float, curve_nm: float, n: int = 24):
    """Generate smooth quadratic Bezier arc between two schematic port nodes (in nm units)."""
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / norm, dx / norm
    cx = mx + nx * curve_nm
    cy = my + ny * curve_nm
    t = np.linspace(0.0, 1.0, n)
    xs = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
    ys = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
    return xs, ys


def build_network_map(
    dataset: KPNBDataset,
    ev: NetworkEvaluation,
    show_inactive: bool = True,
    direction_filter: str = "Both Directions",
    highlight_route: str = "All Active Routes",
    compact: bool = False,
) -> go.Figure:
    """
    Interactive 9-port NUSA maritime network diagram positioned strictly via Classical MDS
    from the official Tabel D.2 sea-lane distance matrix, layered over soft illustrative islands.
    """
    port_coords, rmse_nm = compute_distance_mds_coords(dataset)
    fig = go.Figure()

    active_by_code = {m.route_code: m for m in ev.active_modes}
    leg_lookup = {
        (lu.route_code, lu.direction, lu.from_port, lu.to_port): lu for lu in ev.leg_utilizations
    }

    max_x = max(x for x, _ in port_coords.values())

    # 0. Soft stylized illustrative archipelago silhouettes (purely visual backdrop)
    for ix, iy in _ILLUSTRATIVE_ISLANDS:
        fig.add_trace(
            go.Scatter(
                x=ix,
                y=iy,
                mode="lines",
                fill="toself",
                fillcolor="rgba(255, 255, 255, 0.88)",
                line=dict(color="rgba(147, 194, 205, 0.55)", width=1.1),
                hoverinfo="skip",
                showlegend=False,
            )
        )
    if not compact:
        fig.add_annotation(x=660, y=15, text="<i>LAUT BAHARI</i>", showarrow=False, font=dict(size=10, color="rgba(34, 115, 140, 0.42)"))
        fig.add_annotation(x=1560, y=-158, text="<i>SAMUDRA SELATAN</i>", showarrow=False, font=dict(size=9.5, color="rgba(34, 115, 140, 0.38)"))

    # 1. Inactive candidate routes (subtle dashed slate)
    if show_inactive:
        for rcode, rspec in dataset.routes.items():
            if rcode in active_by_code:
                continue
            curve = ROUTE_CURVE_OFFSET.get(rcode, 0.0)
            xs_all, ys_all = [], []
            for u, w in rspec.outbound_legs:
                x0, y0 = port_coords[u]
                x1, y1 = port_coords[w]
                xs, ys = _curved_segment(x0, y0, x1, y1, curve)
                xs_all.extend(list(xs) + [None])
                ys_all.extend(list(ys) + [None])
            fig.add_trace(
                go.Scatter(
                    x=xs_all,
                    y=ys_all,
                    mode="lines",
                    name=f"{rcode} (Inactive)",
                    line=dict(color="rgba(148, 163, 184, 0.45)", width=1.6, dash="dot"),
                    hoverinfo="text",
                    text=f"<b>{rcode} — {rspec.name}</b><br>Status: Inactive<br>Sequence: {' → '.join(rspec.outbound_sequence)}",
                    legendgroup="inactive",
                )
            )

    # 2. Active routes with cargo flow intensity & directional indicators
    for rcode in sorted(active_by_code.keys()):
        m = active_by_code[rcode]
        rspec = dataset.routes[rcode]
        color = ROUTE_COLORS.get(rcode, "#0D9488")
        is_dim = highlight_route != "All Active Routes" and highlight_route != rcode
        opacity = 0.22 if is_dim else 0.92
        base_curve = ROUTE_CURVE_OFFSET.get(rcode, 20.0)

        first_leg_trace = True
        for u, w in rspec.outbound_legs:
            x0, y0 = port_coords[u]
            x1, y1 = port_coords[w]
            lu_out = leg_lookup.get((rcode, "out", u, w))
            lu_ret = leg_lookup.get((rcode, "ret", w, u))
            out_ld = lu_out.load_teu_wk if lu_out else 0.0
            ret_ld = lu_ret.load_teu_wk if lu_ret else 0.0
            out_ut = lu_out.nominal_util_pct if lu_out else 0.0
            ret_ut = lu_ret.nominal_util_pct if lu_ret else 0.0

            if direction_filter == "Outbound (Eastbound)":
                disp_ld = out_ld
            elif direction_filter == "Return (Westbound)":
                disp_ld = ret_ld
            else:
                disp_ld = max(out_ld, ret_ld)

            width = 2.4 + min(5.5, (disp_ld / 260.0) * 5.0)
            xs, ys = _curved_segment(x0, y0, x1, y1, base_curve)
            mid = len(xs) // 2

            hover = (
                f"<b>{rcode}: {u} ↔ {w}</b> ({dataset.distance_nm[(u, w)]} nm)<br>"
                f"Sequence: {' → '.join(rspec.outbound_sequence)}<br>"
                f"Vessel: <b>Type {m.vessel_type}</b> ({dataset.vessels[m.vessel_type].capacity_teu} TEU) · "
                f"Speed: <b>{m.speed_kn} kn</b> · Freq: <b>{m.frequency_per_week}x/wk</b><br>"
                f"Outbound ({u}→{w}): <b>{out_ld:.1f} TEU/wk</b> ({out_ut:.1f}% nom.)<br>"
                f"Return ({w}→{u}): <b>{ret_ld:.1f} TEU/wk</b> ({ret_ut:.1f}% nom.)<br>"
                f"Effective Cap: {m.effective_leg_capacity_teu:.1f} TEU/wk"
            )

            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=ys,
                    mode="lines",
                    name=f"{rcode}: {m.vessel_type}@{m.speed_kn:g}kn ({m.frequency_per_week}x/wk)",
                    legendgroup=rcode,
                    showlegend=first_leg_trace,
                    line=dict(color=color, width=width),
                    opacity=opacity,
                    hoverinfo="text",
                    hovertext=hover,
                )
            )
            first_leg_trace = False

            if not is_dim:
                arrow_sym = "triangle-right" if direction_filter != "Return (Westbound)" else "triangle-left"
                lbl_txt = (
                    f"{out_ld:.0f}→"
                    if direction_filter == "Outbound (Eastbound)"
                    else (f"←{ret_ld:.0f}" if direction_filter == "Return (Westbound)" else f"{out_ld:.0f}→ / ←{ret_ld:.0f}")
                )
                fig.add_trace(
                    go.Scatter(
                        x=[xs[mid]],
                        y=[ys[mid]],
                        mode="markers+text" if highlight_route == rcode else "markers",
                        marker=dict(symbol=arrow_sym, size=9, color=color, line=dict(color="#FFFFFF", width=1)),
                        text=[lbl_txt] if highlight_route == rcode else None,
                        textposition="top center",
                        textfont=dict(size=9, color=color),
                        hoverinfo="text",
                        hovertext=hover,
                        showlegend=False,
                        legendgroup=rcode,
                    )
                )

    # 3. Transshipment hub halos (TSM, BNR, KRT or active dataset hubs)
    ts_x, ts_y, ts_sizes, ts_hover = [], [], [], []
    for tp in dataset.transshipment_ports:
        x, y = port_coords[tp]
        vol = ev.transship_by_port.get(tp, 0.0)
        lim = dataset.ports[tp].transshipment_yard_limit or 1.0
        util = 100.0 * vol / lim
        ts_x.append(x)
        ts_y.append(y)
        ts_sizes.append(34 + min(18, util * 0.18))
        ts_hover.append(
            f"<b>Transshipment Point: {tp}</b><br>"
            f"Transship Volume: <b>{vol:.1f} / {lim:.0f} TEU/wk</b> ({util:.1f}% yard used)"
        )
    if ts_x:
        fig.add_trace(
            go.Scatter(
                x=ts_x,
                y=ts_y,
                mode="markers",
                name="Transshipment Point (TSM / BNR / KRT)",
                marker=dict(
                    size=ts_sizes,
                    color="rgba(13, 148, 136, 0.14)",
                    line=dict(color="#0D9488", width=2, dash="dash"),
                ),
                hoverinfo="text",
                hovertext=ts_hover,
            )
        )

    # 4. All 9 Port nodes grouped by role/3TP status
    role_groups = [
        ("Main / West Hub", lambda p: dataset.ports[p].role in ("hub", "main_hub"), "square", "#0B1F3A", 18),
        ("Central Sub-Hub", lambda p: dataset.ports[p].role == "sub_hub", "diamond", "#0D9488", 20),
        ("Priority 3TP Spoke", lambda p: dataset.ports[p].is_3tp and dataset.ports[p].role not in ("hub", "main_hub", "sub_hub"), "star", "#B88B28", 20),
        ("Spoke / Regional Port", lambda p: dataset.ports[p].role not in ("hub", "main_hub", "sub_hub") and not dataset.ports[p].is_3tp, "circle", "#2563EB", 15),
    ]
    for gname, pred, sym, col, sz in role_groups:
        px, py, ptxt, phov = [], [], [], []
        for p in dataset.port_order:
            if not pred(p):
                continue
            pspec = dataset.ports[p]
            pp = ev.port_performance[p]
            x, y = port_coords[p]
            px.append(x)
            py.append(y)
            ts_tag = f" [TS:{pp.transship_teu_wk:.0f}]" if pspec.transshipment_allowed and pp.transship_teu_wk > 0.1 else ""
            ptxt.append(f"<b>{p}</b>{ts_tag}")
            phov.append(
                f"<b>{p} — {pspec.name}</b> ({pspec.port_class})<br>"
                f"3TP Priority: <b>{'Yes' if pspec.is_3tp else 'No'}</b> (min {pspec.min_demand_fulfillment_pct:.0f}%)<br>"
                f"Demand Fulfillment: <b>{pp.fulfillment_pct:.1f}%</b> ({pp.served_in_teu_wk+pp.served_out_teu_wk:.1f}/{pp.demand_in_teu_wk+pp.demand_out_teu_wk:.0f} TEU/wk)<br>"
                f"Port Calls: <b>{pp.calls_per_week}/wk</b> (min {pp.min_calls_per_week}/wk)<br>"
                f"Transshipment: <b>{pp.transship_teu_wk:.1f}</b> / {pp.transship_limit_teu_wk or 'Not Allowed'} TEU/wk"
                + (f"<br><i>Restricted vessels: {', '.join(pspec.restricted_vessel_types)}</i>" if pspec.restricted_vessel_types else "")
            )
        if px:
            fig.add_trace(
                go.Scatter(
                    x=px,
                    y=py,
                    mode="markers+text",
                    name=gname,
                    marker=dict(symbol=sym, size=sz, color=col, line=dict(color="#FFFFFF", width=2)),
                    text=ptxt,
                    textposition="bottom center",
                    textfont=dict(size=11, color="#0F172A"),
                    hoverinfo="text",
                    hovertext=phov,
                )
            )

    min_y = min(y for _, y in port_coords.values()) - 100.0
    max_y = max(y for _, y in port_coords.values()) + 100.0
    fig.update_layout(
        title=dict(
            text=(
                "Peta Jaringan (Schematic · Ilustratif)"
                if compact
                else "Peta Jaringan Maritim NUSA (Schematic · Posisi dari jarak Tabel D.2 · peta ilustratif)"
            ),
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=12 if compact else 13, color="#0F2C40"),
            x=0.0,
        ),
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", color="#0F2C40"),
        height=330 if compact else 440,
        margin=dict(l=8, r=8, t=34 if compact else 40, b=8 if compact else 18),
        plot_bgcolor="#E3F4F6",
        paper_bgcolor="#FFFFFF",
        xaxis=dict(
            title=None if compact else "Jarak Laut Barat → Timur (nm dari TKU · Tabel D.2)",
            range=[-140, max_x + 150],
            showgrid=True,
            showticklabels=not compact,
            gridcolor="rgba(34, 115, 140, 0.08)",
            zeroline=False,
        ),
        yaxis=dict(
            title=None,
            range=[min_y, max_y],
            showgrid=False,
            showticklabels=False,
            zeroline=False,
        ),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.05 if compact else -0.15,
            xanchor="left",
            x=0,
            font=dict(size=9.5 if compact else 10),
        ),
        hovermode="closest",
    )
    return fig


def build_cost_breakdown_chart(evals: dict[str, NetworkEvaluation]) -> go.Figure:
    """Stacked annual operating cost breakdown with Revenue line overlay."""
    names = list(evals.keys())
    components = [
        ("Fleet (365d)", [e.annual_fleet_cost_idr_m / 1000.0 for e in evals.values()], "#0B1F3A"),
        ("Fuel (52wk)", [e.annual_fuel_cost_idr_m / 1000.0 for e in evals.values()], "#0D9488"),
        ("Port Calls", [e.annual_port_call_cost_idr_m / 1000.0 for e in evals.values()], "#38BDF8"),
        ("OD Handling", [e.annual_od_handling_cost_idr_m / 1000.0 for e in evals.values()], "#E8BD55"),
        ("Transshipment", [e.annual_transshipment_cost_idr_m / 1000.0 for e in evals.values()], "#8B5CF6"),
    ]
    fig = go.Figure()
    for lbl, vals, col in components:
        fig.add_trace(go.Bar(name=lbl, x=names, y=vals, marker_color=col))
    fig.add_trace(
        go.Scatter(
            name="Annual Revenue",
            x=names,
            y=[e.annual_revenue_idr_m / 1000.0 for e in evals.values()],
            mode="markers+lines+text",
            marker=dict(size=10, color="#10B981", symbol="diamond"),
            line=dict(color="#10B981", width=2.5, dash="dash"),
            text=[f"Rp {e.annual_revenue_idr_m/1000:.1f}B" for e in evals.values()],
            textposition="top center",
        )
    )
    fig.add_hline(y=489.0, line_dash="dot", line_color="#EF4444", annotation_text="KPI 2 Max Cost (Rp 489B)")
    fig.update_layout(
        barmode="stack",
        height=390,
        yaxis_title="Rp Billion / Year",
        margin=dict(l=30, r=20, t=35, b=40),
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig


def build_port_performance_chart(ev: NetworkEvaluation) -> go.Figure:
    """Two-panel chart: Port Demand Fulfillment % and Weekly Port Call Frequency."""
    ports = list(ev.port_performance.keys())
    ful = [ev.port_performance[p].fulfillment_pct for p in ports]
    min_ful = [ev.port_performance[p].min_fulfillment_pct for p in ports]
    ful_colors = ["#10B981" if ev.port_performance[p].fulfillment_compliant else "#EF4444" for p in ports]

    calls = [ev.port_performance[p].calls_per_week for p in ports]
    min_calls = [ev.port_performance[p].min_calls_per_week for p in ports]
    call_colors = ["#0D9488" if ev.port_performance[p].calls_compliant else "#EF4444" for p in ports]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Port Demand Fulfillment (%)", "Weekly Port Call Frequency (calls/wk)"),
        horizontal_spacing=0.10,
    )
    fig.add_trace(
        go.Bar(x=ports, y=ful, marker_color=ful_colors, name="Fulfillment %", text=[f"{v:.1f}%" for v in ful], textposition="outside"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Scatter(x=ports, y=min_ful, mode="markers", marker=dict(symbol="line-ew", size=18, line=dict(color="#0F172A", width=3)), name="Min Required %"),
        row=1, col=1,
    )
    fig.add_trace(
        go.Bar(x=ports, y=calls, marker_color=call_colors, name="Weekly Calls", text=calls, textposition="outside"),
        row=1, col=2,
    )
    fig.add_trace(
        go.Scatter(x=ports, y=min_calls, mode="markers", marker=dict(symbol="line-ew", size=18, line=dict(color="#0F172A", width=3)), name="Min Required Calls"),
        row=1, col=2,
    )
    fig.update_yaxes(range=[0, 115], row=1, col=1)
    fig.update_yaxes(range=[0, max(calls + min_calls) + 2], row=1, col=2)
    fig.update_layout(height=360, margin=dict(l=25, r=20, t=45, b=30), showlegend=False, plot_bgcolor="#FFFFFF")
    return fig


def build_leg_utilization_chart(ev: NetworkEvaluation) -> go.Figure:
    """Bar chart comparing every active leg's load vs 95% effective slot limit."""
    if not ev.leg_utilizations:
        return go.Figure()
    df = pd.DataFrame(
        [
            {
                "Leg": f"{l.route_code} {l.direction.upper()} {l.from_port}→{l.to_port}",
                "Load": l.load_teu_wk,
                "Cap95": l.effective_capacity_teu_wk,
                "Dir": "Outbound" if l.direction == "out" else "Return",
                "Util": l.nominal_util_pct,
                "OK": l.capacity_compliant,
            }
            for l in ev.leg_utilizations
        ]
    )
    fig = go.Figure()
    for d_name, col in (("Outbound", "#0B1F3A"), ("Return", "#0D9488")):
        sub = df[df["Dir"] == d_name]
        fig.add_trace(
            go.Bar(
                name=f"{d_name} Load (TEU/wk)",
                x=sub["Leg"],
                y=sub["Load"],
                marker_color=["#EF4444" if not ok else col for ok in sub["OK"]],
                hovertemplate="%{x}<br>Load: %{y:.1f} TEU/wk<extra></extra>",
            )
        )
    fig.add_trace(
        go.Scatter(
            name="95% Effective Cap",
            x=df["Leg"],
            y=df["Cap95"],
            mode="markers",
            marker=dict(symbol="line-ew", size=14, line=dict(color="#DC2626", width=2.5)),
        )
    )
    fig.update_layout(
        height=370,
        yaxis_title="TEU / Week",
        margin=dict(l=30, r=20, t=30, b=90),
        xaxis_tickangle=-40,
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig


def build_comparison_kpi_charts(evals: dict[str, NetworkEvaluation]) -> go.Figure:
    """2x2 KPI side-by-side comparison grid across configurations."""
    names = list(evals.keys())
    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=(
            "Cost per TEU (Rp M/TEU, ≤ 12.2)",
            "CO₂ Emissions (ton/yr, ≤ 42,200)",
            "Slot Utilization: Total (≥38%) & Return (≥18%)",
            "Emission Intensity (kg CO₂/TEU-km, ≤ 0.50)",
        ),
        vertical_spacing=0.18,
        horizontal_spacing=0.10,
    )
    fig.add_trace(
        go.Bar(x=names, y=[e.cost_per_teu_idr_m for e in evals.values()], marker_color="#0B1F3A", name="Cost/TEU"),
        row=1, col=1,
    )
    fig.add_hline(y=12.2, line_dash="dot", line_color="#EF4444", row=1, col=1)

    fig.add_trace(
        go.Bar(x=names, y=[e.annual_co2_ton for e in evals.values()], marker_color="#0D9488", name="CO₂ (t/yr)"),
        row=1, col=2,
    )
    fig.add_hline(y=42200, line_dash="dot", line_color="#EF4444", row=1, col=2)

    fig.add_trace(
        go.Bar(x=names, y=[e.total_slot_util_pct for e in evals.values()], marker_color="#2563EB", name="Total Util %"),
        row=2, col=1,
    )
    fig.add_trace(
        go.Bar(x=names, y=[e.return_slot_util_pct for e in evals.values()], marker_color="#B88B28", name="Return Util %"),
        row=2, col=1,
    )
    fig.add_hline(y=38.0, line_dash="dot", line_color="#2563EB", row=2, col=1)
    fig.add_hline(y=18.0, line_dash="dot", line_color="#B88B28", row=2, col=1)

    fig.add_trace(
        go.Bar(x=names, y=[e.emission_intensity_kg_per_teu_km for e in evals.values()], marker_color="#7C3AED", name="EI (kg/TEU-km)"),
        row=2, col=2,
    )
    fig.add_hline(y=0.50, line_dash="dot", line_color="#EF4444", row=2, col=2)

    fig.update_layout(height=580, barmode="group", margin=dict(l=30, r=20, t=45, b=40), plot_bgcolor="#FFFFFF", showlegend=False)
    return fig


_NUSA_FONT = "Plus Jakarta Sans, Inter, sans-serif"
_NUSA_HOVER = dict(
    bgcolor="rgba(15, 44, 64, 0.95)",
    bordercolor="#2FB8B7",
    align="left",
    namelength=-1,
    font=dict(family=_NUSA_FONT, size=11, color="#FFFFFF"),
)


def _fmt_id_chart(val: float, decimals: int = 2) -> str:
    """Format numeric value with Indonesian thousands (.) and decimal (,) separators."""
    return f"{val:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _empty_nusa_figure(height: int, message: str = "Belum ada data untuk ditampilkan") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(family=_NUSA_FONT, size=12, color="#64748B"),
    )
    fig.update_layout(
        height=height,
        margin=dict(l=20, r=20, t=20, b=20),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
    )
    return fig


def _style_nusa_subplot_titles(fig: go.Figure, size: int = 11) -> None:
    for ann in fig.layout.annotations:
        ann.font = dict(family=_NUSA_FONT, size=size, color="#0F2C40")


def _short_demand_label(label: str, demand_teu: float) -> str:
    low = label.lower()
    if "low" in low or "85" in low:
        head = "Rendah (85%)"
    elif "peak" in low or "115" in low:
        head = "Puncak (115%)"
    elif "base" in low or "100" in low:
        head = "Normal (100%)"
    else:
        head = label
    return f"{head}<br>({_fmt_id_chart(demand_teu, 0)} TEU)"


def build_scenario_chart(results: list[ScenarioRunResult]) -> go.Figure:
    """Plot Cost/TEU and Kontribusi across evaluated scenarios (Ocean Teal × Golden Sand)."""
    valid = [r for r in (results or []) if r is not None and r.evaluation is not None]
    if not valid:
        return _empty_nusa_figure(320, "Belum ada hasil evaluasi skenario")

    def _status_color_and_label(r: ScenarioRunResult) -> tuple[str, str]:
        ev = r.evaluation
        if ev.all_kpis_pass:
            return "#2FB8B7", "Lolos 8/8 KPI"
        if not r.feasible or not ev.diagnostics.operationally_feasible:
            return "#B91C1C", "Tak layak"
        return "#B88B28", "Peringatan KPI"

    names: list[str] = []
    bar_colors: list[str] = []
    hover_data: list[list[str]] = []
    cpts: list[float] = []
    contribs: list[float] = []

    for r in valid:
        ev = r.evaluation
        col, status_lbl = _status_color_and_label(r)
        short_name = r.spec.name.split(" [")[0]
        mode_lbl = "Fixed" if r.mode == "fixed_network" else "Re-opt"
        names.append(f"{short_name}<br>({mode_lbl})")
        bar_colors.append(col)
        cpts.append(ev.cost_per_teu_idr_m)
        con_b = ev.annual_contribution_idr_m / 1000.0
        contribs.append(con_b)
        hover_data.append(
            [
                r.spec.name,
                mode_lbl,
                status_lbl,
                _fmt_id_chart(ev.cost_per_teu_idr_m, 2),
                f"{'+' if con_b >= 0 else ''}{_fmt_id_chart(con_b, 2)}",
            ]
        )

    bar_text_colors = ["#0F2C40" if col == "#2FB8B7" else "#FFFFFF" for col in bar_colors]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            name="Cost/TEU (Rp jt)",
            x=names,
            y=cpts,
            marker=dict(color=bar_colors, cornerradius=4),
            text=[_fmt_id_chart(v, 2) for v in cpts],
            textposition="inside",
            insidetextanchor="end",
            textfont=dict(family=_NUSA_FONT, size=10.5, color=bar_text_colors),
            customdata=hover_data,
            hovertemplate=(
                "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                "Status: %{customdata[2]}<br>"
                "Cost/TEU: <b>Rp %{customdata[3]} jt</b><br>"
                "Kontribusi: <b>Rp %{customdata[4]} M/thn</b>"
                "<extra></extra>"
            ),
            showlegend=False,
        ),
        secondary_y=False,
    )
    for lbl, col in (("Lolos 8/8", "#2FB8B7"), ("Peringatan", "#B88B28"), ("Tak layak", "#B91C1C")):
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=lbl,
                marker=dict(symbol="square", size=9, color=col),
                hoverinfo="skip",
            ),
            secondary_y=False,
        )
    fig.add_trace(
        go.Scatter(
            name="Kontribusi (Rp M/thn)",
            x=names,
            y=contribs,
            mode="lines+markers",
            marker=dict(size=8, color="#0F2C40", line=dict(color="#FFFFFF", width=1.4)),
            line=dict(color="#0F2C40", width=2.4),
            customdata=hover_data,
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Kontribusi: <b>Rp %{customdata[4]} M/thn</b>"
                "<extra></extra>"
            ),
        ),
        secondary_y=True,
    )
    fig.add_hline(
        y=12.2,
        line_dash="dash",
        line_color="#B91C1C",
        line_width=1.4,
        annotation_text="Target KPI 1 (12,2)",
        annotation_position="top right",
        annotation_font=dict(family=_NUSA_FONT, size=10, color="#B91C1C"),
        annotation_bgcolor="rgba(255,255,255,0.88)",
        secondary_y=False,
    )

    y1_max = max(max(cpts), 12.2) * 1.24
    c_min, c_max = min(contribs), max(contribs)
    c_span = max(c_max - c_min, 20.0)
    fig.update_yaxes(
        title_text="Cost/TEU (Rp jt)",
        title_font=dict(family=_NUSA_FONT, size=11, color="#64748B"),
        range=[0, y1_max],
        showgrid=True,
        gridcolor="#EEF5F7",
        zeroline=False,
        tickfont=dict(size=10.5, color="#64748B"),
        secondary_y=False,
    )
    fig.update_yaxes(
        title_text="Kontribusi (Rp M/thn)",
        title_font=dict(family=_NUSA_FONT, size=11, color="#64748B"),
        range=[min(c_min - c_span * 0.22, -5.0 if c_min < 0 else c_min - c_span * 0.18), c_max + c_span * 0.24],
        showgrid=False,
        zeroline=c_min < 0,
        zerolinecolor="#94A3B8",
        zerolinewidth=1.0,
        tickfont=dict(size=10.5, color="#64748B"),
        secondary_y=True,
    )
    fig.update_xaxes(showgrid=False, tickfont=dict(size=10, color="#0F2C40"))
    fig.update_layout(
        height=320,
        margin=dict(l=46, r=48, t=46, b=52),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hoverlabel=_NUSA_HOVER,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.06,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10.5, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig


def build_demand_scenario_chart(entries) -> go.Figure:
    """Compare Fixed vs Re-opt #1 & #2 across Low (85%), Base (100%), Peak (115%)."""
    valid_entries = [e for e in (entries or []) if e is not None]
    if not valid_entries:
        return _empty_nusa_figure(250, "Belum ada hasil uji demand")

    labels = [_short_demand_label(e.label, e.total_weekly_demand_teu) for e in valid_entries]

    def _pick_reopt(entry, idx: int):
        strict = getattr(entry, "reopt_strict_kpi", None)
        if strict is not None and getattr(strict, "found_count", 0) > idx and len(strict.solutions) > idx:
            ev = strict.solutions[idx].evaluation
            if ev is not None:
                return ev
        fb = getattr(entry, "reopt_ops_fallback", None)
        if fb is not None and getattr(fb, "found_count", 0) > idx and len(fb.solutions) > idx:
            return fb.solutions[idx].evaluation
        return None

    fixed_evs = [getattr(e, "fixed_eval", None) for e in valid_entries]
    alt1_evs = [_pick_reopt(e, 0) for e in valid_entries]
    alt2_evs = [_pick_reopt(e, 1) for e in valid_entries]

    fixed_cpt = [ev.cost_per_teu_idr_m if ev is not None else None for ev in fixed_evs]
    alt1_cpt = [ev.cost_per_teu_idr_m if ev is not None else None for ev in alt1_evs]
    alt2_cpt = [ev.cost_per_teu_idr_m if ev is not None else None for ev in alt2_evs]

    fixed_con = [ev.annual_contribution_idr_m / 1000.0 if ev is not None else None for ev in fixed_evs]
    alt1_con = [ev.annual_contribution_idr_m / 1000.0 if ev is not None else None for ev in alt1_evs]
    alt2_con = [ev.annual_contribution_idr_m / 1000.0 if ev is not None else None for ev in alt2_evs]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Cost/TEU (Rp jt, ≤ 12,20)", "Kontribusi (Rp M/thn)"),
        horizontal_spacing=0.13,
    )

    series_spec = (
        ("Fixed", "#94A3B8", fixed_cpt, fixed_con),
        ("Re-opt #1", "#2FB8B7", alt1_cpt, alt1_con),
        ("Re-opt #2", "#0F2C40", alt2_cpt, alt2_con),
    )
    for idx, (s_name, col, cpt_vals, con_vals) in enumerate(series_spec):
        fig.add_trace(
            go.Bar(
                name=s_name,
                x=labels,
                y=cpt_vals,
                marker=dict(color=col, cornerradius=3),
                legendgroup=s_name,
                hovertemplate=f"<b>%{{x}}</b><br>{s_name}: Rp %{{y:.2f}} jt/TEU<extra></extra>",
            ),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Bar(
                name=s_name,
                x=labels,
                y=con_vals,
                marker=dict(color=col, cornerradius=3),
                legendgroup=s_name,
                showlegend=False,
                hovertemplate=f"<b>%{{x}}</b><br>{s_name}: Rp %{{y:.2f}} M/thn<extra></extra>",
            ),
            row=1,
            col=2,
        )

    fig.add_hline(
        y=12.2,
        line_dash="dot",
        line_color="#B91C1C",
        line_width=1.4,
        annotation_text="12,20",
        annotation_position="top right",
        annotation_font=dict(family=_NUSA_FONT, size=10, color="#B91C1C"),
        annotation_bgcolor="rgba(255,255,255,0.88)",
        row=1,
        col=1,
    )
    fig.add_hline(y=0.0, line_dash="solid", line_color="#64748B", line_width=1.0, row=1, col=2)

    all_cpt = [v for v in (fixed_cpt + alt1_cpt + alt2_cpt) if v is not None]
    y1_max = max(max(all_cpt) if all_cpt else 12.2, 12.2) * 1.24

    fig.update_yaxes(
        title_text="Rp jt/TEU",
        title_font=dict(size=10.5, color="#64748B"),
        range=[0, y1_max],
        showgrid=True,
        gridcolor="#EEF5F7",
        zeroline=False,
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="Rp M/thn",
        title_font=dict(size=10.5, color="#64748B"),
        showgrid=True,
        gridcolor="#EEF5F7",
        zeroline=False,
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=2,
    )
    fig.update_xaxes(showgrid=False, tickfont=dict(size=10, color="#0F2C40"))
    _style_nusa_subplot_titles(fig, size=11)
    fig.update_layout(
        barmode="group",
        height=250,
        margin=dict(l=44, r=14, t=58, b=38),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hoverlabel=_NUSA_HOVER,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.18,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10.5, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig


def build_fuel_sensitivity_chart(report) -> go.Figure:
    """Plot Fixed vs Re-opt Biaya Tahunan and Cost/TEU with exact threshold markers."""
    points = list(getattr(report, "points", ()) or ()) if report is not None else []
    if not points:
        return _empty_nusa_figure(265, "Belum ada data sensitivitas harga BBM")

    prices = [pt.fuel_price_idr_m for pt in points]
    fix_cost = [
        pt.fixed_eval.annual_total_cost_idr_m / 1000.0 if getattr(pt, "fixed_eval", None) is not None else None
        for pt in points
    ]
    re_cost = [
        pt.reopt_result.evaluation.annual_total_cost_idr_m / 1000.0
        if getattr(pt, "reopt_result", None) is not None and pt.reopt_result.evaluation is not None
        else None
        for pt in points
    ]
    fix_cpt = [
        pt.fixed_eval.cost_per_teu_idr_m if getattr(pt, "fixed_eval", None) is not None else None
        for pt in points
    ]
    re_cpt = [
        pt.reopt_result.evaluation.cost_per_teu_idr_m
        if getattr(pt, "reopt_result", None) is not None and pt.reopt_result.evaluation is not None
        else None
        for pt in points
    ]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Biaya Tahunan (Rp M, ≤ 489)", "Cost/TEU (Rp jt, ≤ 12,2)"),
        horizontal_spacing=0.13,
    )
    fig.add_trace(
        go.Scatter(
            name="Fixed",
            x=prices,
            y=fix_cost,
            mode="lines+markers",
            line=dict(color="#64748B", width=2.2, dash="dash"),
            marker=dict(size=6, color="#64748B"),
            legendgroup="fixed",
            hovertemplate="Fixed: Rp %{y:.1f} M/thn<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            name="Re-opt",
            x=prices,
            y=re_cost,
            mode="lines+markers",
            line=dict(color="#2FB8B7", width=2.6),
            marker=dict(size=7, symbol="diamond", color="#2FB8B7", line=dict(color="#FFFFFF", width=1.0)),
            legendgroup="reopt",
            hovertemplate="Re-opt: Rp %{y:.1f} M/thn<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_hline(
        y=489.0,
        line_dash="dot",
        line_color="#B91C1C",
        line_width=1.4,
        annotation_text="Batas 489",
        annotation_position="top left",
        annotation_font=dict(family=_NUSA_FONT, size=9.5, color="#B91C1C"),
        annotation_bgcolor="rgba(255,255,255,0.88)",
        row=1,
        col=1,
    )

    th = getattr(report, "thresholds", None)
    max_ok_p = getattr(th, "max_kpi_compliant_price_low", None) if th is not None else None
    if max_ok_p is not None:
        fig.add_vline(
            x=max_ok_p,
            line_dash="dashdot",
            line_color="#B88B28",
            line_width=1.5,
            annotation_text=f"Batas 8 KPI ({_fmt_id_chart(max_ok_p, 2)})",
            annotation_position="bottom right",
            annotation_font=dict(family=_NUSA_FONT, size=9.5, color="#B88B28"),
            annotation_bgcolor="rgba(255,255,255,0.90)",
            row=1,
            col=1,
        )

    fig.add_trace(
        go.Scatter(
            name="Fixed",
            x=prices,
            y=fix_cpt,
            mode="lines+markers",
            line=dict(color="#64748B", width=2.2, dash="dash"),
            marker=dict(size=6, color="#64748B"),
            legendgroup="fixed",
            showlegend=False,
            hovertemplate="Fixed: Rp %{y:.2f} jt/TEU<extra></extra>",
        ),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Scatter(
            name="Re-opt",
            x=prices,
            y=re_cpt,
            mode="lines+markers",
            line=dict(color="#2FB8B7", width=2.6),
            marker=dict(size=7, symbol="diamond", color="#2FB8B7", line=dict(color="#FFFFFF", width=1.0)),
            legendgroup="reopt",
            showlegend=False,
            hovertemplate="Re-opt: Rp %{y:.2f} jt/TEU<extra></extra>",
        ),
        row=1,
        col=2,
    )
    fig.add_hline(
        y=12.2,
        line_dash="dot",
        line_color="#B91C1C",
        line_width=1.4,
        annotation_text="Batas 12,2",
        annotation_position="top left",
        annotation_font=dict(family=_NUSA_FONT, size=9.5, color="#B91C1C"),
        annotation_bgcolor="rgba(255,255,255,0.88)",
        row=1,
        col=2,
    )

    fix_kpi2_p = getattr(th, "fixed_violates_kpi2_price", None) if th is not None else None
    if fix_kpi2_p is not None:
        fig.add_vline(
            x=fix_kpi2_p,
            line_dash="dot",
            line_color="#B91C1C",
            line_width=1.5,
            annotation_text=f"KPI 2 gagal ({_fmt_id_chart(fix_kpi2_p, 2)})",
            annotation_position="bottom left",
            annotation_font=dict(family=_NUSA_FONT, size=9.5, color="#B91C1C"),
            annotation_bgcolor="rgba(255,255,255,0.90)",
            row=1,
            col=2,
        )

    fig.update_xaxes(
        title_text="Harga BBM (Rp jt/t)",
        title_font=dict(size=10.5, color="#64748B"),
        showgrid=False,
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=1,
    )
    fig.update_xaxes(
        title_text="Harga BBM (Rp jt/t)",
        title_font=dict(size=10.5, color="#64748B"),
        showgrid=False,
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=2,
    )
    fig.update_yaxes(
        title_text="Rp M/thn",
        title_font=dict(size=10.5, color="#64748B"),
        showgrid=True,
        gridcolor="#EEF5F7",
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="Rp jt/TEU",
        title_font=dict(size=10.5, color="#64748B"),
        showgrid=True,
        gridcolor="#EEF5F7",
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=2,
    )
    _style_nusa_subplot_titles(fig, size=11)
    fig.update_layout(
        height=265,
        margin=dict(l=46, r=16, t=58, b=44),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hovermode="x unified",
        hoverlabel=_NUSA_HOVER,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.18,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10.5, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig


def build_return_cargo_chart(report) -> go.Figure:
    """Compare Dasar vs Fixed (+50%) vs Re-opt #1 & #2 (+50%) untuk muatan arah balik."""
    if report is None:
        return _empty_nusa_figure(250, "Belum ada hasil uji muatan arah balik")

    series: list[tuple[str, NetworkEvaluation]] = []
    base_ev = getattr(report, "base_recommended_eval", None)
    if base_ev is not None:
        series.append(("Dasar<br>(100%)", base_ev))
    fix_ev = getattr(report, "fixed_under_return_plus50_eval", None)
    if fix_ev is not None:
        series.append(("Fixed<br>(+50%)", fix_ev))
    reopt_top2 = getattr(report, "reopt_top2", None)
    if reopt_top2 is not None and getattr(reopt_top2, "solutions", None):
        for idx, lbl in ((0, "Re-opt #1<br>(+50%)"), (1, "Re-opt #2<br>(+50%)")):
            if getattr(reopt_top2, "found_count", 0) > idx and len(reopt_top2.solutions) > idx:
                ev_s = reopt_top2.solutions[idx].evaluation
                if ev_s is not None:
                    series.append((lbl, ev_s))

    if not series:
        return _empty_nusa_figure(250, "Belum ada hasil evaluasi muatan balik")

    names = [s[0] for s in series]
    tot_util = [e.total_slot_util_pct for _, e in series]
    ret_util = [e.return_slot_util_pct for _, e in series]
    cpts = [e.cost_per_teu_idr_m for _, e in series]
    cons = [e.annual_contribution_idr_m / 1000.0 for _, e in series]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Utilisasi Slot (%)", "Cost/TEU & Kontribusi"),
        specs=[[{"secondary_y": False}, {"secondary_y": True}]],
        horizontal_spacing=0.14,
    )
    fig.add_trace(
        go.Bar(
            name="Slot total",
            x=names,
            y=tot_util,
            marker=dict(color="#0F2C40", cornerradius=3),
            hovertemplate="<b>%{x}</b><br>Slot total: %{y:.1f}%<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            name="Arah balik",
            x=names,
            y=ret_util,
            marker=dict(color="#2FB8B7", cornerradius=3),
            hovertemplate="<b>%{x}</b><br>Arah balik: %{y:.1f}%<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Bar(
            name="Cost/TEU (Rp jt)",
            x=names,
            y=cpts,
            marker=dict(color="#22738C", cornerradius=3),
            hovertemplate="<b>%{x}</b><br>Cost/TEU: Rp %{y:.2f} jt<extra></extra>",
        ),
        row=1,
        col=2,
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            name="Kontribusi (Rp M)",
            x=names,
            y=cons,
            mode="lines+markers+text",
            text=[f"{'+' if v >= 0 else ''}{_fmt_id_chart(v, 1)}" for v in cons],
            textposition="top center",
            textfont=dict(family=_NUSA_FONT, size=9.5, color="#B88B28"),
            line=dict(color="#B88B28", width=2.5),
            marker=dict(size=8, color="#B88B28", line=dict(color="#FFFFFF", width=1.4)),
            hovertemplate="<b>%{x}</b><br>Kontribusi: Rp %{y:.2f} M/thn<extra></extra>",
        ),
        row=1,
        col=2,
        secondary_y=True,
    )

    u_max = max(max(tot_util + ret_util), 45.0) * 1.20
    c_min, c_max = min(cons), max(cons)
    c_span = max(c_max - c_min, 20.0)
    fig.update_yaxes(
        range=[0, u_max],
        ticksuffix="%",
        showgrid=True,
        gridcolor="#EEF5F7",
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="Rp jt/TEU",
        title_font=dict(size=10, color="#64748B"),
        range=[0, max(max(cpts), 12.2) * 1.24],
        showgrid=True,
        gridcolor="#EEF5F7",
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=2,
        secondary_y=False,
    )
    fig.update_yaxes(
        title_text="Rp M/thn",
        title_font=dict(size=10, color="#64748B"),
        range=[min(c_min - c_span * 0.25, 0.0), c_max + c_span * 0.35],
        showgrid=False,
        tickfont=dict(size=10, color="#64748B"),
        row=1,
        col=2,
        secondary_y=True,
    )
    fig.update_xaxes(showgrid=False, tickfont=dict(size=9.5, color="#0F2C40"))
    _style_nusa_subplot_titles(fig, size=11)
    fig.update_layout(
        barmode="group",
        height=250,
        margin=dict(l=40, r=44, t=58, b=38),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hoverlabel=_NUSA_HOVER,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.18,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig


def build_transit_sensitivity_chart(report) -> go.Figure:
    """Plot Re-opt Cost/TEU dan emisi CO2 pada batas transit 14,5 -> 13 -> 12 -> 11 hari."""
    entries = list(getattr(report, "entries", ()) or ()) if report is not None else []
    if not entries:
        return _empty_nusa_figure(250, "Belum ada hasil uji batas transit")

    labels = [f"≤ {_fmt_id_chart(e.max_transit_days, 1)} hr" for e in entries]
    re_cpt: list[Optional[float]] = []
    re_co2: list[Optional[float]] = []
    bar_cols: list[str] = []
    bar_texts: list[str] = []
    status_notes: list[str] = []

    for e in entries:
        ev = e.reopt_result.evaluation if getattr(e, "reopt_result", None) is not None else None
        cpt = ev.cost_per_teu_idr_m if ev is not None else None
        co2 = ev.annual_co2_ton if ev is not None else None
        re_cpt.append(cpt)
        re_co2.append(co2)
        if not e.reopt_strict_feasible or ev is None:
            bar_cols.append("#B91C1C")
            status_notes.append("Tak layak (KPI/fisik)")
        elif e.speed_changed_vs_base:
            bar_cols.append("#B88B28")
            status_notes.append("Layak ketat (naik laju)")
        else:
            bar_cols.append("#2FB8B7")
            status_notes.append("Layak (laju sama)")
        bar_texts.append(_fmt_id_chart(cpt, 2) if cpt is not None else "")

    bar_text_colors = ["#0F2C40" if col == "#2FB8B7" else "#FFFFFF" for col in bar_cols]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            name="Cost/TEU Re-opt",
            x=labels,
            y=re_cpt,
            marker=dict(color=bar_cols, cornerradius=4),
            text=bar_texts,
            textposition="inside",
            insidetextanchor="end",
            textfont=dict(family=_NUSA_FONT, size=10, color=bar_text_colors),
            customdata=status_notes,
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Status: %{customdata}<br>"
                "Cost/TEU: <b>Rp %{y:.2f} jt</b>"
                "<extra></extra>"
            ),
            showlegend=False,
        ),
        secondary_y=False,
    )
    for lbl, col in (("Layak", "#2FB8B7"), ("Naik laju", "#B88B28"), ("Tak layak", "#B91C1C")):
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                name=lbl,
                marker=dict(symbol="square", size=9, color=col),
                hoverinfo="skip",
            ),
            secondary_y=False,
        )

    valid_co2 = [v for v in re_co2 if v is not None]
    y2_low: Optional[float] = None
    y2_high: Optional[float] = None
    if valid_co2:
        co2_min, co2_max = min(valid_co2), max(valid_co2)
        co2_span = max(co2_max - co2_min, 8000.0)
        y2_low = max(0.0, co2_min - co2_span * 0.42)
        y2_high = co2_max + co2_span * 1.25
        y2_range = max(y2_high - y2_low, 1.0)
        fig.add_trace(
            go.Scatter(
                name="Emisi CO₂ (t/thn)",
                x=labels,
                y=re_co2,
                mode="lines+markers",
                line=dict(color="#0F2C40", width=2.4),
                marker=dict(size=7.5, symbol="diamond", color="#0F2C40", line=dict(color="#FFFFFF", width=1.2)),
                hovertemplate="<b>%{x}</b><br>Emisi CO₂: <b>%{y:,.0f} ton/thn</b><extra></extra>",
            ),
            secondary_y=True,
        )
        for lbl, v in zip(labels, re_co2):
            if v is None:
                continue
            norm_y = (v - y2_low) / y2_range
            fig.add_annotation(
                x=lbl,
                y=v,
                yref="y2",
                text=f"{_fmt_id_chart(v / 1000.0, 1)} rb",
                showarrow=False,
                yshift=-18 if norm_y > 0.35 else 18,
                font=dict(family=_NUSA_FONT, size=9.5, color="#0F2C40"),
                bgcolor="rgba(255,255,255,0.92)",
                bordercolor="rgba(15,44,64,0.18)",
                borderwidth=1,
                borderpad=2,
            )

    fig.add_hline(
        y=12.2,
        line_dash="dot",
        line_color="#B91C1C",
        line_width=1.4,
        annotation_text="KPI 1: 12,2",
        annotation_position="top left",
        annotation_font=dict(family=_NUSA_FONT, size=9.5, color="#B91C1C"),
        annotation_bgcolor="rgba(255,255,255,0.88)",
        secondary_y=False,
    )

    valid_cpt = [v for v in re_cpt if v is not None]
    y1_max = max(max(valid_cpt) if valid_cpt else 12.2, 12.2) * 1.24
    for lbl, cpt in zip(labels, re_cpt):
        if cpt is None:
            fig.add_annotation(
                x=lbl,
                y=y1_max * 0.14,
                text="Tak layak",
                showarrow=False,
                font=dict(family=_NUSA_FONT, size=10, color="#B91C1C"),
                bgcolor="rgba(185,28,28,0.08)",
                bordercolor="#B91C1C",
                borderwidth=1,
                borderpad=3,
            )

    fig.update_yaxes(
        title_text="Cost/TEU (Rp jt)",
        title_font=dict(size=10.5, color="#64748B"),
        range=[0, y1_max],
        showgrid=True,
        gridcolor="#EEF5F7",
        zeroline=False,
        tickfont=dict(size=10, color="#64748B"),
        secondary_y=False,
    )
    if valid_co2 and y2_low is not None and y2_high is not None:
        fig.update_yaxes(
            title_text="Emisi CO₂ (t/thn)",
            title_font=dict(size=10.5, color="#64748B"),
            range=[y2_low, y2_high],
            showgrid=False,
            tickfont=dict(size=10, color="#64748B"),
            secondary_y=True,
        )
    else:
        fig.update_yaxes(showgrid=False, showticklabels=False, secondary_y=True)

    fig.update_xaxes(showgrid=False, tickfont=dict(size=10, color="#0F2C40"))
    fig.update_layout(
        height=250,
        margin=dict(l=46, r=52, t=44, b=34),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hoverlabel=_NUSA_HOVER,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.06,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig


def build_vessel_fuel_curve_chart(
    dataset: KPNBDataset,
    show_co2: bool = False,
    height: int = 260,
) -> go.Figure:
    """Plot kurva konsumsi BBM laut (atau emisi CO2) terhadap kecepatan kapal per kelas S/M/L."""
    if dataset is None or not getattr(dataset, "vessels", None):
        return _empty_nusa_figure(height, "Data armada tidak tersedia")

    alpha = dataset.params.speed_fuel_exponent
    factor = dataset.params.co2_emission_factor_ton_per_ton if show_co2 else 1.0
    unit_short = "t CO₂/hr" if show_co2 else "t/hr"
    y_title = "Emisi CO₂ di Laut (ton CO₂/hari)" if show_co2 else "Konsumsi BBM di Laut (ton/hari)"

    vessel_palette = (("S", "#2FB8B7"), ("M", "#22738C"), ("L", "#0F2C40"))
    fig = go.Figure()
    first_ref = True

    for code, col in vessel_palette:
        vessel = dataset.vessels.get(code)
        if vessel is None or not vessel.speed_options:
            continue

        opt_speeds = [opt.speed_kn for opt in vessel.speed_options]
        opt_vals = [opt.fuel_at_sea_powerlaw_tpd * factor for opt in vessel.speed_options]
        v_ref = vessel.reference_speed_kn
        f_ref = vessel.reference_fuel_tpd
        v_min = min(min(opt_speeds), v_ref)
        v_max = max(max(opt_speeds), v_ref)

        # Include exact discrete speed options & reference speed so unified hover aligns cleanly
        v_grid = np.unique(np.concatenate([np.linspace(v_min, v_max, 41), opt_speeds, [v_ref]]))
        y_grid = (f_ref * (v_grid / v_ref) ** alpha) * factor

        fig.add_trace(
            go.Scatter(
                x=v_grid,
                y=y_grid,
                mode="lines",
                name=f"Kurva {code}",
                legendgroup=code,
                showlegend=False,
                line=dict(color=col, width=2.0, dash="dash"),
                hovertemplate=f"<b>Kelas {code}</b> (pangkat): %{{y:.2f}} {unit_short}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=opt_speeds,
                y=opt_vals,
                mode="markers",
                name=f"Kelas {code} ({vessel.capacity_teu} TEU)",
                legendgroup=code,
                marker=dict(size=9, color=col, line=dict(color="#FFFFFF", width=1.6)),
                hovertemplate=f"<b>Opsi {code}</b> (%{{x:.1f}} kn): %{{y:.2f}} {unit_short}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[v_ref],
                y=[f_ref * factor],
                mode="markers",
                name="Titik referensi",
                legendgroup="ref",
                showlegend=first_ref,
                marker=dict(
                    size=16,
                    color="rgba(232, 189, 85, 0.20)",
                    line=dict(color="#B88B28", width=2.2),
                ),
                hoverinfo="skip",
            )
        )
        first_ref = False

    fig.update_layout(
        height=height,
        margin=dict(l=50, r=18, t=42, b=40),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family=_NUSA_FONT, size=11, color="#0F2C40"),
        hovermode="x unified",
        hoverlabel=_NUSA_HOVER,
        xaxis=dict(
            title=dict(text="Kecepatan Layanan (kn)", font=dict(size=10.5, color="#64748B")),
            showgrid=True,
            gridcolor="#EEF5F7",
            zeroline=False,
            ticksuffix=" kn",
            tickfont=dict(size=10, color="#64748B"),
        ),
        yaxis=dict(
            title=dict(text=y_title, font=dict(size=10.5, color="#64748B")),
            showgrid=True,
            gridcolor="#EEF5F7",
            zeroline=False,
            tickfont=dict(size=10, color="#64748B"),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.06,
            xanchor="center",
            x=0.5,
            font=dict(family=_NUSA_FONT, size=10.5, color="#0F2C40"),
            bgcolor="rgba(255,255,255,0)",
        ),
    )
    return fig



def build_sensitivity_profitability_emissions_chart(outcomes: list) -> go.Figure:
    """
    3-panel sensitivity visualization comparing Mode A (Fixed-Configuration Simulation)
    vs Mode B (Re-Optimized Result) across Annual Cost, Operating Contribution (Profitability),
    and Annual CO2 Emissions.
    """
    labels = [o.scenario.name.replace("Official · ", "") for o in outcomes]
    fix_cost = [o.fixed_eval.annual_total_cost_idr_m / 1000.0 for o in outcomes]
    re_cost = [o.reopt_eval.annual_total_cost_idr_m / 1000.0 if o.reopt_eval else None for o in outcomes]
    fix_con = [o.fixed_eval.annual_contribution_idr_m / 1000.0 for o in outcomes]
    re_con = [o.reopt_eval.annual_contribution_idr_m / 1000.0 if o.reopt_eval else None for o in outcomes]
    fix_co2 = [o.fixed_eval.annual_co2_ton / 1000.0 for o in outcomes]
    re_co2 = [o.reopt_eval.annual_co2_ton / 1000.0 if o.reopt_eval else None for o in outcomes]

    fig = make_subplots(
        rows=1,
        cols=3,
        subplot_titles=(
            "Annual Operating Cost (Rp B/yr)",
            "Operating Contribution / Profitability (Rp B/yr)",
            "Annual CO₂ Emissions (k ton/yr)",
        ),
        horizontal_spacing=0.08,
    )
    fig.add_trace(
        go.Bar(name="Mode A · Fixed Config", x=labels, y=fix_cost, marker_color="#64748B", legendgroup="fixed"),
        row=1,
        col=1,
    )
    if any(v is not None for v in re_cost):
        fig.add_trace(
            go.Bar(name="Mode B · Re-Optimized", x=labels, y=re_cost, marker_color="#0D9488", legendgroup="reopt"),
            row=1,
            col=1,
        )

    fig.add_trace(
        go.Bar(name="Mode A · Fixed Config", x=labels, y=fix_con, marker_color="#64748B", showlegend=False, legendgroup="fixed"),
        row=1,
        col=2,
    )
    if any(v is not None for v in re_con):
        fig.add_trace(
            go.Bar(name="Mode B · Re-Optimized", x=labels, y=re_con, marker_color="#0D9488", showlegend=False, legendgroup="reopt"),
            row=1,
            col=2,
        )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#EF4444", row=1, col=2)

    fig.add_trace(
        go.Bar(name="Mode A · Fixed Config", x=labels, y=fix_co2, marker_color="#64748B", showlegend=False, legendgroup="fixed"),
        row=1,
        col=3,
    )
    if any(v is not None for v in re_co2):
        fig.add_trace(
            go.Bar(name="Mode B · Re-Optimized", x=labels, y=re_co2, marker_color="#0D9488", showlegend=False, legendgroup="reopt"),
            row=1,
            col=3,
        )

    fig.update_layout(
        barmode="group",
        height=400,
        margin=dict(l=30, r=20, t=55, b=70),
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.10, xanchor="left", x=0),
    )
    return fig


def build_kpi_delta_comparison_chart(evals: dict[str, NetworkEvaluation]) -> go.Figure:
    """Multi-metric KPI comparison bar chart across selected, saved, and re-optimized configurations."""
    names = list(evals.keys())
    palette = ["#0B1F3A", "#0D9488", "#2563EB", "#B88B28", "#7C3AED", "#DB2777"]
    fig = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=(
            "Cost / TEU (Rp M/TEU)",
            "Operating Contribution (Rp B/yr)",
            "Total & Return Slot Utilization (%)",
            "Annual CO₂ Emissions (k ton/yr)",
        ),
        vertical_spacing=0.18,
        horizontal_spacing=0.10,
    )
    for idx, (lbl, ev) in enumerate(evals.items()):
        col = palette[idx % len(palette)]
        fig.add_trace(
            go.Bar(name=lbl, x=[lbl], y=[ev.cost_per_teu_idr_m], marker_color=col, legendgroup=lbl, text=[f"{ev.cost_per_teu_idr_m:.2f}"], textposition="outside"),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Bar(name=lbl, x=[lbl], y=[ev.annual_contribution_idr_m / 1000.0], marker_color=col, showlegend=False, legendgroup=lbl, text=[f"{ev.annual_contribution_idr_m/1000:+.2f}"], textposition="outside"),
            row=1,
            col=2,
        )
        fig.add_trace(
            go.Bar(name=lbl, x=["Total Util", "Return Util"], y=[ev.total_slot_util_pct, ev.return_slot_util_pct], marker_color=col, showlegend=False, legendgroup=lbl),
            row=2,
            col=1,
        )
        fig.add_trace(
            go.Bar(name=lbl, x=[lbl], y=[ev.annual_co2_ton / 1000.0], marker_color=col, showlegend=False, legendgroup=lbl, text=[f"{ev.annual_co2_ton/1000:.1f}k"], textposition="outside"),
            row=2,
            col=2,
        )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#94A3B8", row=1, col=2)
    fig.update_layout(
        barmode="group",
        height=520,
        margin=dict(l=30, r=20, t=55, b=40),
        plot_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.06, xanchor="left", x=0),
    )
    return fig




# =============================================================================
# NUSA OCEAN-PALETTE CHART COMPONENTS (Screens 01, 02, 05, 07, 08)
# =============================================================================


def build_cost_donut_chart(ev: NetworkEvaluation) -> go.Figure:
    """NUSA Ocean donut chart for Komposisi biaya."""
    fleet_b = ev.annual_fleet_cost_idr_m / 1000.0
    fuel_b = ev.annual_fuel_cost_idr_m / 1000.0
    hand_b = (ev.annual_od_handling_cost_idr_m + ev.annual_transshipment_cost_idr_m) / 1000.0
    port_b = ev.annual_port_call_cost_idr_m / 1000.0
    tot_b = ev.annual_total_cost_idr_m / 1000.0

    labels = ["Armada (milik + charter)", "Bahan bakar", "Handling & transshipment", "Port call"]
    values = [fleet_b, fuel_b, hand_b, port_b]
    colors = ["#0F2C40", "#22738C", "#2FB8B7", "#83E7DE"]

    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.64,
            marker=dict(colors=colors, line=dict(color="#FFFFFF", width=2)),
            textinfo="none",
            hovertemplate="<b>%{label}</b><br>Rp %{value:.1f} M/thn (%{percent})<extra></extra>",
        )
    )
    fig.add_annotation(
        text=f"<b>{tot_b:.1f}</b><br><span style='font-size:12px;color:#4E6778'>Rp M/thn</span>",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=20, color="#0F2C40"),
    )
    fig.update_layout(
        height=210,
        margin=dict(l=4, r=4, t=4, b=4),
        paper_bgcolor="#FFFFFF",
        showlegend=False,
    )
    return fig


def build_nusa_port_fulfillment_chart(
    dataset: KPNBDataset,
    ev: NetworkEvaluation,
    height: int = 215,
    show_labels: bool = False,
) -> go.Figure:
    """9-port fulfillment bar chart (3TP in Peacock, standard in Turquoise)."""
    ports = list(dataset.port_order)
    vals = [ev.port_performance[p].fulfillment_pct for p in ports]
    colors = ["#22738C" if dataset.ports[p].is_3tp else "#2FB8B7" for p in ports]
    texts = [f"{v:.1f}" for v in vals] if show_labels else None

    fig = go.Figure(
        go.Bar(
            x=ports,
            y=vals,
            marker=dict(color=colors, cornerradius=5),
            text=texts,
            textposition="outside" if show_labels else None,
            textfont=dict(size=12, color="#0F2C40"),
            hovertemplate="<b>%{x}</b><br>Pemenuhan: %{y:.1f}%<extra></extra>",
        )
    )
    fig.add_hline(y=100.0 * dataset.kpi_targets.min_3tp_port_fulfillment, line_dash="dot", line_color="#0F2C40", line_width=1.2)
    fig.add_hline(y=100.0 * dataset.kpi_targets.min_other_port_fulfillment, line_dash="dot", line_color="#4E6778", line_width=1.0)
    fig.update_layout(
        height=height,
        margin=dict(l=14, r=10, t=22 if show_labels else 10, b=24),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=12, color="#0F2C40"),
        yaxis=dict(range=[75 if show_labels else 0, 108], showgrid=True, gridcolor="#EEF5F7", ticksuffix="%"),
        xaxis=dict(showgrid=False),
        showlegend=False,
    )
    return fig


def build_topn_tradeoff_scatter(records: list, height: int = 256) -> go.Figure:
    """Trade-off Top-N scatter (Cost/TEU vs CO2) colored by route family."""
    family_colors = {
        "Hybrid": "#0F2C40",
        "Mainline-Feeder": "#2FB8B7",
        "Lainnya": "#B88B28",
    }

    def _classify_family(rec) -> str:
        rcodes = tuple(sorted(m.route_code for m in rec.evaluation.active_modes))
        if rcodes == ("R2", "R4", "R7", "R8"):
            return "Hybrid"
        if rcodes == ("R1", "R2", "R3", "R4"):
            return "Mainline-Feeder"
        return "Lainnya"

    def _short_routes_and_fleet(rec) -> str:
        ev = rec.evaluation
        r_txt = ", ".join(sorted(m.route_code for m in ev.active_modes))
        f_txt = "+".join(
            f"{ev.fleet.by_type[k].required}{k}"
            for k in ("L", "M", "S")
            if k in ev.fleet.by_type and ev.fleet.by_type[k].required > 0
        )
        return f"{r_txt} ({f_txt})"

    def _fmt_id(val: float, decimals: int) -> str:
        return f"{val:.{decimals}f}".replace(".", ",")

    all_x = [r.evaluation.cost_per_teu_idr_m for r in records]
    all_y = [r.evaluation.annual_co2_ton / 1000.0 for r in records]
    x_min, x_max = (min(all_x), max(all_x)) if all_x else (10.5, 11.5)
    y_min, y_max = (min(all_y), max(all_y)) if all_y else (32.0, 42.0)
    x_span = max(x_max - x_min, 0.12)
    y_span = max(y_max - y_min, 2.5)
    x_range = [x_min - x_span * 0.16, x_max + x_span * 0.16]
    y_range = [y_min - y_span * 0.18, y_max + y_span * 0.24]

    fig = go.Figure()

    if records:
        r1 = records[0].evaluation
        fig.add_trace(
            go.Scatter(
                x=[r1.cost_per_teu_idr_m],
                y=[r1.annual_co2_ton / 1000.0],
                mode="markers",
                marker=dict(
                    size=22,
                    color="rgba(232, 189, 85, 0.24)",
                    line=dict(color="#E8BD55", width=2.0),
                ),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    for fam, col in family_colors.items():
        pts = [(idx + 1, r) for idx, r in enumerate(records) if _classify_family(r) == fam]
        if not pts:
            continue
        fig.add_trace(
            go.Scatter(
                x=[r.evaluation.cost_per_teu_idr_m for _, r in pts],
                y=[r.evaluation.annual_co2_ton / 1000.0 for _, r in pts],
                mode="markers+text",
                name=fam,
                text=[f"<b>#{rank}</b>" if rank == 1 else (f"#{rank}" if rank <= 3 else "") for rank, _ in pts],
                textposition="top center",
                textfont=dict(size=11, color="#0F2C40"),
                marker=dict(
                    size=[13 if rank == 1 else (10 if rank <= 3 else 8.5) for rank, _ in pts],
                    color=col,
                    line=dict(color="#FFFFFF", width=1.6),
                ),
                hovertemplate=(
                    "<b>#%{customdata[0]} · %{customdata[1]}</b><br>"
                    "%{customdata[2]}<br>"
                    "<b>Rp %{customdata[3]} jt/TEU</b><br>"
                    "<b>%{customdata[4]} rb t CO₂</b>"
                    "<extra></extra>"
                ),
                customdata=[
                    [
                        rank,
                        fam,
                        _short_routes_and_fleet(r),
                        _fmt_id(r.evaluation.cost_per_teu_idr_m, 2),
                        _fmt_id(r.evaluation.annual_co2_ton / 1000.0, 1),
                    ]
                    for rank, r in pts
                ],
            )
        )

    fig.update_layout(
        height=height,
        margin=dict(l=44, r=12, t=34, b=38),
        plot_bgcolor="#FAFDFE",
        paper_bgcolor="#FFFFFF",
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=11, color="#0F2C40"),
        hovermode="closest",
        hoverdistance=14,
        hoverlabel=dict(
            bgcolor="rgba(15, 44, 64, 0.95)",
            bordercolor="#2FB8B7",
            align="left",
            namelength=0,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=11, color="#FFFFFF"),
        ),
        xaxis=dict(
            title=dict(text="Cost/TEU (Rp jt)", font=dict(size=11, color="#4E6778"), standoff=6),
            range=x_range,
            nticks=5,
            showgrid=True,
            gridcolor="#E6F0F4",
            showline=True,
            linewidth=1.2,
            linecolor="#BDD4DF",
            mirror=True,
            zeroline=False,
            showspikes=False,
            tickfont=dict(size=11, color="#4E6778"),
        ),
        yaxis=dict(
            title=dict(text="CO₂ (rb t/thn)", font=dict(size=11, color="#4E6778"), standoff=6),
            range=y_range,
            nticks=5,
            showgrid=True,
            gridcolor="#E6F0F4",
            showline=True,
            linewidth=1.2,
            linecolor="#BDD4DF",
            mirror=True,
            zeroline=False,
            showspikes=False,
            tickfont=dict(size=11, color="#4E6778"),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color="#244559"),
            bgcolor="rgba(255,255,255,0)",
            borderwidth=0,
            itemsizing="constant",
            itemwidth=30,
            tracegroupgap=6,
        ),
    )
    return fig


def build_nusa_leg_grouped_chart(ev: NetworkEvaluation) -> go.Figure:
    """Grouped Outbound vs Return leg utilization chart."""
    out_legs = [lu for lu in ev.leg_utilizations if lu.direction == "out"]
    ret_map = {(lu.route_code, lu.to_port, lu.from_port): lu for lu in ev.leg_utilizations if lu.direction == "ret"}

    x_labels, out_vals, ret_vals = [], [], []
    for lu in out_legs:
        x_labels.append(f"{lu.route_code}<br>{lu.from_port}-{lu.to_port}")
        out_vals.append(lu.nominal_util_pct)
        rlu = ret_map.get((lu.route_code, lu.from_port, lu.to_port))
        ret_vals.append(rlu.nominal_util_pct if rlu else 0.0)

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Pergi (barat ke timur)", x=x_labels, y=out_vals, marker=dict(color="#22738C", cornerradius=4)))
    fig.add_trace(go.Bar(name="Balik (timur ke barat)", x=x_labels, y=ret_vals, marker=dict(color="#83E7DE", cornerradius=4)))
    fig.add_hline(
        y=95.0,
        line_dash="dot",
        line_color="#B88B28",
        annotation_text="Batas 95%",
        annotation_position="top right",
        annotation_font=dict(color="#B88B28", size=11),
    )
    fig.update_layout(
        barmode="group",
        height=275,
        margin=dict(l=30, r=12, t=28, b=48),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=12, color="#0F2C40"),
        yaxis=dict(range=[0, 108], ticksuffix="%", gridcolor="#EEF5F7"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=12)),
    )
    return fig


def build_whatif_cost_bar_chart(
    base_ev: NetworkEvaluation,
    fixed_ev: NetworkEvaluation,
    reopt_ev: Optional[NetworkEvaluation],
    target_cost_teu: float,
) -> go.Figure:
    """Horizontal Cost per TEU comparison bar chart with target line."""
    labels = ["Sebelum", "Fixed config"]
    vals = [base_ev.cost_per_teu_idr_m, fixed_ev.cost_per_teu_idr_m]
    colors = ["#94A3B8", "#2FB8B7"]
    if reopt_ev is not None:
        labels.append("Re-opt")
        vals.append(reopt_ev.cost_per_teu_idr_m)
        colors.append("#22738C")

    fig = go.Figure(
        go.Bar(
            y=labels[::-1],
            x=vals[::-1],
            orientation="h",
            marker=dict(color=colors[::-1], cornerradius=6),
            text=[f"Rp {v:.2f} jt  " for v in vals[::-1]],
            textposition="inside",
            insidetextanchor="end",
            textfont=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=12, color="#FFFFFF"),
        )
    )
    fig.add_vline(x=target_cost_teu, line_dash="dash", line_color="#DC2626", annotation_text=f"batas {target_cost_teu:.2f}", annotation_position="top")
    fig.update_layout(
        height=165 if reopt_ev else 135,
        margin=dict(l=12, r=20, t=28, b=16),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", size=12, color="#0F2C40"),
        xaxis=dict(range=[0, max(max(vals), target_cost_teu) * 1.14], showgrid=True, gridcolor="#EEF5F7"),
        yaxis=dict(showgrid=False),
        showlegend=False,
    )
    return fig
