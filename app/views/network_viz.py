"""Section F: Interactive 9-Port Maritime Network Visualization view."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import build_leg_utilization_chart, build_network_map
from app.components.kpi_cards import render_page_banner
from app.state import get_available_evaluations, get_dataset, render_active_dataset_status_banner


def render_network_viz() -> None:
    ds = get_dataset()
    evals = get_available_evaluations()

    render_page_banner(
        "Interactive Shipping Network Visualization",
        "Nine-port Nusantara Bahari maritime topology · Active vs Inactive routes · Cargo flows · Hub transshipment",
    )
    render_active_dataset_status_banner(show_stale_check=True)

    c1, c2, c3, c4 = st.columns([1.8, 1.3, 1.3, 1.1])
    chosen_name = c1.selectbox(
        "Configuration to Visualize",
        options=list(evals.keys()),
        index=1 if len(evals) > 1 else 0,
    )
    ev = evals[chosen_name]
    active_codes = sorted(m.route_code for m in ev.active_modes)

    highlight = c2.selectbox(
        "Highlight Route",
        options=["All Active Routes"] + active_codes,
    )
    direction_filter = c3.selectbox(
        "Cargo Flow Direction",
        options=["Both Directions", "Outbound (Eastbound)", "Return (Westbound)"],
    )
    show_inactive = c4.checkbox("Show Inactive Routes", value=True)

    fig = build_network_map(
        dataset=ds,
        ev=ev,
        show_inactive=show_inactive,
        direction_filter=direction_filter,
        highlight_route=highlight,
    )
    st.plotly_chart(fig, width="stretch")

    # Transshipment hub yard utilization cards
    st.subheader("Permitted Transshipment Hub Load (TSM · BNR · KRT)")
    hc = st.columns(3)
    for col, tp in zip(hc, ds.transshipment_ports):
        vol = ev.transship_by_port.get(tp, 0.0)
        lim = ds.ports[tp].transshipment_yard_limit or 1.0
        pct = min(1.0, vol / lim)
        with col:
            st.metric(
                f"{tp} — {ds.ports[tp].name}",
                f"{vol:.1f} / {lim:.0f} TEU/wk",
                f"{100*vol/lim:.1f}% yard utilization",
                delta_color="off",
            )
            st.progress(pct)

    # Active vs Inactive Route Roster & Leg Load Chart
    col_l, col_r = st.columns([1.1, 1.4])
    with col_l:
        st.subheader("Active & Inactive Candidate Routes")
        active_map = {m.route_code: m for m in ev.active_modes}
        rows = []
        for rcode in sorted(ds.routes.keys()):
            rspec = ds.routes[rcode]
            if rcode in active_map:
                m = active_map[rcode]
                rows.append(
                    {
                        "Route": rcode,
                        "Status": "ACTIVE",
                        "Vessel": m.vessel_type,
                        "Speed": f"{m.speed_kn:.1f} kn",
                        "Freq": f"{m.frequency_per_week}x/wk",
                        "Vessels": m.vessels_required,
                        "1W Transit": f"{m.one_way_transit_days:.2f} d",
                    }
                )
            else:
                rows.append(
                    {
                        "Route": rcode,
                        "Status": "Inactive",
                        "Vessel": "—",
                        "Speed": "—",
                        "Freq": "—",
                        "Vessels": 0,
                        "1W Transit": "—",
                    }
                )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    with col_r:
        st.subheader("Directed Leg Cargo Flows vs 95% Effective Capacity")
        st.plotly_chart(build_leg_utilization_chart(ev), width="stretch")
