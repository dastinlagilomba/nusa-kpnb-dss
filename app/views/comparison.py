"""Section D: Side-by-Side Configuration Comparison view."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import build_comparison_kpi_charts, build_cost_breakdown_chart
from app.components.kpi_cards import render_page_banner
from app.state import get_available_evaluations, get_dataset, render_active_dataset_status_banner
from kpnb.excel_exporter import build_excel_report_bytes


def render_comparison() -> None:
    ds = get_dataset()
    all_evals = get_available_evaluations()

    render_page_banner(
        "Configuration Comparison",
        "Side-by-side benchmarking of Baseline, Alternative 1, Alternative 2, and Saved Manual Simulations",
    )
    render_active_dataset_status_banner(show_stale_check=True)

    if len(all_evals) < 2:
        st.info(
            "Currently only **Baseline** is evaluated. Run **C. Automatic Optimization** or **D. Manual Configuration & Simulation** "
            "to unlock multi-configuration comparisons."
        )

    selected_names = st.multiselect(
        "Select Configurations to Compare",
        options=list(all_evals.keys()),
        default=list(all_evals.keys()),
    )
    if not selected_names:
        st.warning("Select at least one configuration above.")
        return

    chosen = {name: all_evals[name] for name in selected_names}

    # 1. KPI & Financial Comparison Table
    st.subheader("Executive KPI & Financial Matrix")
    metrics = [
        ("Optimality Status", lambda e: e.diagnostics.optimality_status),
        ("Operational Feasibility", lambda e: "PASS" if e.diagnostics.operationally_feasible else f"FAIL ({len(e.diagnostics.operational_violations)})"),
        ("All 8 KPIs Satisfied", lambda e: "8/8 PASS" if e.all_kpis_pass else f"{sum(e.kpi_pass.values())}/8"),
        ("KPI 1: Cost / TEU (Rp M/TEU, ≤12.2)", lambda e: f"{e.cost_per_teu_idr_m:.4f}"),
        ("KPI 2: Annual Operating Cost (Rp B, ≤489)", lambda e: f"{e.annual_total_cost_idr_m/1000:.2f}"),
        ("  ↳ Fleet Cost (Rp B)", lambda e: f"{e.annual_fleet_cost_idr_m/1000:.2f}"),
        ("  ↳ Fuel Cost (Rp B)", lambda e: f"{e.annual_fuel_cost_idr_m/1000:.2f}"),
        ("  ↳ Port Call Cost (Rp B)", lambda e: f"{e.annual_port_call_cost_idr_m/1000:.2f}"),
        ("  ↳ Handling & Transshipment (Rp B)", lambda e: f"{e.annual_handling_and_ts_cost_idr_m/1000:.2f}"),
        ("Annual Revenue (Rp B)", lambda e: f"{e.annual_revenue_idr_m/1000:.2f}"),
        ("Operating Contribution (Rp B)", lambda e: f"{e.annual_contribution_idr_m/1000:+.2f}"),
        ("Operating Margin (%)", lambda e: f"{e.operating_margin_pct:+.2f}%"),
        ("KPI 3: Total Slot Utilization (%, ≥38%)", lambda e: f"{e.total_slot_util_pct:.2f}%"),
        ("Outbound Slot Utilization (%)", lambda e: f"{e.outbound_slot_util_pct:.2f}%"),
        ("KPI 4: Return Slot Utilization (%, ≥18%)", lambda e: f"{e.return_slot_util_pct:.2f}%"),
        ("KPI 5: Total Demand Fulfillment (%, ≥95%)", lambda e: f"{e.total_demand_fulfillment_pct:.2f}%"),
        ("Weekly Cargo Transported (TEU/wk)", lambda e: f"{e.weekly_shipped_teu:.2f}"),
        ("Annual Fuel Consumption (ton/yr)", lambda e: f"{e.annual_fuel_ton:,.1f}"),
        ("KPI 6: CO₂ Emissions (ton/yr, ≤42,200)", lambda e: f"{e.annual_co2_ton:,.1f}"),
        ("KPI 7: Emission Intensity (kg/TEU-km, ≤0.50)", lambda e: f"{e.emission_intensity_kg_per_teu_km:.4f}"),
        ("KPI 8: Port/Transit Violations (==0)", lambda e: str(e.total_kpi8_violations)),
        ("Fleet Operating (S / M / L)", lambda e: f"{e.fleet.by_type['S'].required}S / {e.fleet.by_type['M'].required}M / {e.fleet.by_type['L'].required}L"),
        ("Fleet Chartered (S / M / L)", lambda e: f"{e.fleet.by_type['S'].chartered}S / {e.fleet.by_type['M'].chartered}M / {e.fleet.by_type['L'].chartered}L"),
        ("Owned Fleet Lay-up (S / M / L)", lambda e: f"{e.fleet.by_type['S'].layup}S / {e.fleet.by_type['M'].layup}M / {e.fleet.by_type['L'].layup}L"),
        ("Transshipment TSM / BNR / KRT (TEU/wk)", lambda e: f"{e.transship_by_port.get('TSM', 0):.1f} / {e.transship_by_port.get('BNR', 0):.1f} / {e.transship_by_port.get('KRT', 0):.1f}"),
    ]
    rows = []
    for lbl, fn in metrics:
        row = {"Indicator": lbl}
        for name, ev in chosen.items():
            row[name] = fn(ev)
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=620)

    # 2. Route-by-Route Structural Diff Matrix
    st.subheader("Route-by-Route Structural Comparison (R1–R8)")
    r_rows = []
    for rcode in sorted(ds.routes.keys()):
        row = {"Route": rcode, "Corridor": "–".join(ds.routes[rcode].outbound_sequence)}
        for name, ev in chosen.items():
            m_map = {m.route_code: m for m in ev.active_modes}
            if rcode in m_map:
                m = m_map[rcode]
                row[name] = f"Type {m.vessel_type} @ {m.speed_kn:g} kn ({m.frequency_per_week}x/wk, N={m.vessels_required})"
            else:
                row[name] = "Inactive"
        r_rows.append(row)
    st.dataframe(pd.DataFrame(r_rows), width="stretch", hide_index=True)

    # 3. Interactive Charts
    st.subheader("Visual Cost & KPI Benchmarks")
    st.plotly_chart(build_cost_breakdown_chart(chosen), width="stretch")
    st.plotly_chart(build_comparison_kpi_charts(chosen), width="stretch")

    # 4. Export
    st.download_button(
        label="Export Comparison Workbook (.xlsx)",
        data=build_excel_report_bytes(ds, chosen),
        file_name="KPNB_Configuration_Comparison.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )
