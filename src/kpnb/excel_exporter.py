"""Structured multi-worksheet Excel workbook exporter for KPNB Optimization Studio."""

from __future__ import annotations

from io import BytesIO
from typing import Optional

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation
from kpnb.scenario_analysis import ScenarioRunResult

HEADER_FILL = PatternFill(start_color="0B1F3A", end_color="0B1F3A", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
PASS_FILL = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
FAIL_FILL = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")


def _style_worksheet(ws) -> None:
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 12), 42)
        for cell in col_cells[1:]:
            if cell.value in ("PASS", True, "Yes"):
                cell.fill = PASS_FILL
            elif cell.value in ("FAIL", False, "No"):
                cell.fill = FAIL_FILL


def build_excel_report_bytes(
    dataset: KPNBDataset,
    evaluations: dict[str, NetworkEvaluation],
    scenario_results: Optional[list[ScenarioRunResult]] = None,
    demand_report=None,
    fuel_report=None,
    return_report=None,
    transit_report=None,
) -> bytes:
    """
    Build a styled multi-worksheet .xlsx workbook in memory containing:
      - KPI_Summary
      - Cost_Breakdown
      - Route_Configurations
      - Fleet_Allocation
      - Port_Performance
      - Leg_Cargo_Flows
      - OD_Cargo_Allocation
      - Transshipment
      - Feasibility_Diagnostics
      - Scenario_Analysis (if scenario_results provided)
    """
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # 1. KPI Summary & Alternative Comparison
        kpi_rows = []
        for name, ev in evaluations.items():
            kpi_rows.append(
                {
                    "Configuration": name,
                    "Optimality Status": ev.diagnostics.optimality_status,
                    "Operational Feasible": "PASS" if ev.diagnostics.operationally_feasible else "FAIL",
                    "All 8 KPIs Pass": "PASS" if ev.all_kpis_pass else "FAIL",
                    "KPI 1: Cost/TEU (Rp M)": round(ev.cost_per_teu_idr_m, 4),
                    "KPI 2: Annual Cost (Rp B)": round(ev.annual_total_cost_idr_m / 1000.0, 3),
                    "Annual Revenue (Rp B)": round(ev.annual_revenue_idr_m / 1000.0, 3),
                    "Operating Contribution (Rp B)": round(ev.annual_contribution_idr_m / 1000.0, 3),
                    "KPI 3: Total Slot Util (%)": round(ev.total_slot_util_pct, 2),
                    "Outbound Slot Util (%)": round(ev.outbound_slot_util_pct, 2),
                    "KPI 4: Return Slot Util (%)": round(ev.return_slot_util_pct, 2),
                    "KPI 5: Demand Fulfillment (%)": round(ev.total_demand_fulfillment_pct, 2),
                    "Weekly Cargo (TEU/wk)": round(ev.weekly_shipped_teu, 2),
                    "Annual Fuel (ton/yr)": round(ev.annual_fuel_ton, 1),
                    "KPI 6: CO2 Emissions (ton/yr)": round(ev.annual_co2_ton, 1),
                    "KPI 7: Emission Intensity (kg/TEU-km)": round(ev.emission_intensity_kg_per_teu_km, 4),
                    "KPI 8: Violations": ev.total_kpi8_violations,
                }
            )
        pd.DataFrame(kpi_rows).to_excel(writer, sheet_name="KPI_Summary", index=False)

        # 2. Cost Breakdown
        cost_rows = []
        for name, ev in evaluations.items():
            cost_rows.append(
                {
                    "Configuration": name,
                    "Fleet Cost (Rp B)": round(ev.annual_fleet_cost_idr_m / 1000.0, 3),
                    "Fuel Cost (Rp B)": round(ev.annual_fuel_cost_idr_m / 1000.0, 3),
                    "Port Call Cost (Rp B)": round(ev.annual_port_call_cost_idr_m / 1000.0, 3),
                    "OD Handling Cost (Rp B)": round(ev.annual_od_handling_cost_idr_m / 1000.0, 3),
                    "Transshipment Cost (Rp B)": round(ev.annual_transshipment_cost_idr_m / 1000.0, 3),
                    "Total Operating Cost (Rp B)": round(ev.annual_total_cost_idr_m / 1000.0, 3),
                    "Annual Revenue (Rp B)": round(ev.annual_revenue_idr_m / 1000.0, 3),
                    "Operating Contribution (Rp B)": round(ev.annual_contribution_idr_m / 1000.0, 3),
                }
            )
        pd.DataFrame(cost_rows).to_excel(writer, sheet_name="Cost_Breakdown", index=False)

        # 3. Route Configurations
        route_rows = []
        for name, ev in evaluations.items():
            for m in sorted(ev.active_modes, key=lambda x: x.route_code):
                ra = ev.fleet.route_vessel_allocation.get(m.route_code, {})
                route_rows.append(
                    {
                        "Configuration": name,
                        "Route": m.route_code,
                        "Route Name": dataset.routes[m.route_code].name,
                        "Outbound Sequence": " - ".join(dataset.routes[m.route_code].outbound_sequence),
                        "Vessel Type": m.vessel_type,
                        "Speed (kn)": m.speed_kn,
                        "Frequency (RT/wk)": m.frequency_per_week,
                        "One-Way Dist (nm)": m.one_way_distance_nm,
                        "Round-Trip Days": round(m.round_trip_days, 2),
                        "One-Way Transit (d)": round(m.one_way_transit_days, 2),
                        "Transit Compliant": "PASS" if m.transit_compliant else "FAIL",
                        "Required Vessels": m.vessels_required,
                        "Owned Assigned": ra.get("owned", 0),
                        "Chartered Assigned": ra.get("chartered", 0),
                        "Annual Fuel (ton)": round(m.annual_fuel_ton, 1),
                        "Annual CO2 (ton)": round(m.annual_co2_ton, 1),
                        "Port Call Cost (Rp M)": round(m.annual_port_call_cost_idr_m, 2),
                    }
                )
        pd.DataFrame(route_rows).to_excel(writer, sheet_name="Route_Configurations", index=False)

        # 4. Fleet Allocation
        fleet_rows = []
        for name, ev in evaluations.items():
            for k, fb in ev.fleet.by_type.items():
                fleet_rows.append(
                    {
                        "Configuration": name,
                        "Vessel Type": k,
                        "Required": fb.required,
                        "Owned Available": fb.owned_available,
                        "Owned Used": fb.owned_used,
                        "Chartered": fb.chartered,
                        "Max Charter": fb.max_charter,
                        "Lay-up": fb.layup,
                        "Daily Cost (Rp M)": round(fb.daily_cost_idr_m, 2),
                        "Annual Cost (Rp B)": round(fb.annual_cost_idr_m / 1000.0, 3),
                    }
                )
        pd.DataFrame(fleet_rows).to_excel(writer, sheet_name="Fleet_Allocation", index=False)

        # 5. Port Performance
        port_rows = []
        for name, ev in evaluations.items():
            for p, pp in ev.port_performance.items():
                port_rows.append(
                    {
                        "Configuration": name,
                        "Port": p,
                        "3TP Priority": "Yes" if pp.is_3tp else "No",
                        "Demand In+Out (TEU/wk)": round(pp.demand_in_teu_wk + pp.demand_out_teu_wk, 2),
                        "Served In+Out (TEU/wk)": round(pp.served_in_teu_wk + pp.served_out_teu_wk, 2),
                        "Fulfillment (%)": round(pp.fulfillment_pct, 2),
                        "Min Fulfillment (%)": pp.min_fulfillment_pct,
                        "Fulfillment OK": "PASS" if pp.fulfillment_compliant else "FAIL",
                        "Calls/wk": pp.calls_per_week,
                        "Min Calls/wk": pp.min_calls_per_week,
                        "Calls OK": "PASS" if pp.calls_compliant else "FAIL",
                        "Transship (TEU/wk)": round(pp.transship_teu_wk, 2),
                        "Yard Limit (TEU/wk)": pp.transship_limit_teu_wk or 0,
                        "Transship OK": "PASS" if pp.transship_compliant else "FAIL",
                    }
                )
        pd.DataFrame(port_rows).to_excel(writer, sheet_name="Port_Performance", index=False)

        # 6. Leg Cargo Flows
        leg_rows = []
        for name, ev in evaluations.items():
            for lu in ev.leg_utilizations:
                leg_rows.append(
                    {
                        "Configuration": name,
                        "Route": lu.route_code,
                        "Direction": lu.direction,
                        "From": lu.from_port,
                        "To": lu.to_port,
                        "Distance (nm)": lu.distance_nm,
                        "Load (TEU/wk)": round(lu.load_teu_wk, 2),
                        "Nominal Cap (TEU/wk)": lu.nominal_capacity_teu_wk,
                        "Effective 95% Cap (TEU/wk)": lu.effective_capacity_teu_wk,
                        "Nominal Util (%)": round(lu.nominal_util_pct, 2),
                        "Cap Compliant": "PASS" if lu.capacity_compliant else "FAIL",
                    }
                )
        pd.DataFrame(leg_rows).to_excel(writer, sheet_name="Leg_Cargo_Flows", index=False)

        # 7. OD Cargo Allocation
        od_rows = []
        for name, ev in evaluations.items():
            for o, d in dataset.od_pairs:
                dem = float(dataset.demand_base[(o, d)])
                shp = ev.od_shipped.get((o, d), 0.0)
                od_rows.append(
                    {
                        "Configuration": name,
                        "Origin": o,
                        "Destination": d,
                        "Direct Dist (nm)": dataset.distance_nm[(o, d)],
                        "Base Demand (TEU/wk)": dem,
                        "Shipped (TEU/wk)": round(shp, 2),
                        "Tariff (Rp M/TEU)": dataset.tariff_idr_m[(o, d)],
                        "Annual Revenue (Rp M)": round(shp * dataset.tariff_idr_m[(o, d)] * 52, 2),
                    }
                )
        pd.DataFrame(od_rows).to_excel(writer, sheet_name="OD_Cargo_Allocation", index=False)

        # 8. Feasibility Diagnostics
        diag_rows = []
        for name, ev in evaluations.items():
            if not ev.diagnostics.all_violations:
                diag_rows.append(
                    {
                        "Configuration": name,
                        "Category": "none",
                        "Constraint ID": "ALL_COMPLIANT",
                        "Name": "All operational constraints and 8 KPIs satisfied",
                        "Actual": "",
                        "Required Limit": "",
                        "Deviation": 0.0,
                        "Associated Parameter": "—",
                        "Explanation": "No violations detected.",
                    }
                )
            for v in ev.diagnostics.all_violations:
                diag_rows.append(
                    {
                        "Configuration": name,
                        "Category": v.category,
                        "Constraint ID": v.constraint_id,
                        "Name": v.name,
                        "Actual": round(v.actual_value, 4),
                        "Required Limit": f"{v.operator} {round(v.required_limit, 4)} {v.unit}",
                        "Deviation": round(v.deviation, 4),
                        "Associated Parameter": v.associated_parameter,
                        "Explanation": v.explanation,
                    }
                )
        pd.DataFrame(diag_rows).to_excel(writer, sheet_name="Feasibility_Diagnostics", index=False)

        # 9. Scenario Analysis (optional)
        if scenario_results:
            sc_rows = []
            for sr in scenario_results:
                ev = sr.evaluation
                sc_rows.append(
                    {
                        "Scenario": sr.spec.name,
                        "Mode": sr.mode,
                        "Demand Mult": sr.spec.demand_multiplier,
                        "Return Cargo Mult": sr.spec.return_cargo_multiplier,
                        "Fuel Price (Rp M/t)": sr.spec.fuel_price_idr_m_per_ton,
                        "Max Transit (d)": sr.spec.max_one_way_transit_days,
                        "Feasible": "PASS" if sr.feasible else "FAIL",
                        "All 8 KPIs Pass": ("PASS" if ev and ev.all_kpis_pass else "FAIL"),
                        "Solver Status": sr.solver_status,
                        "Cost/TEU (Rp M)": round(ev.cost_per_teu_idr_m, 4) if ev else None,
                        "Annual Cost (Rp B)": round(ev.annual_total_cost_idr_m / 1000.0, 3) if ev else None,
                        "Contribution (Rp B)": round(ev.annual_contribution_idr_m / 1000.0, 3) if ev else None,
                        "Fulfillment (%)": round(ev.total_demand_fulfillment_pct, 2) if ev else None,
                        "Total Util (%)": round(ev.total_slot_util_pct, 2) if ev else None,
                        "Return Util (%)": round(ev.return_slot_util_pct, 2) if ev else None,
                        "CO2 (ton/yr)": round(ev.annual_co2_ton, 1) if ev else None,
                        "EI (kg/TEU-km)": round(ev.emission_intensity_kg_per_teu_km, 4) if ev else None,
                        "Active Routes": (
                            ", ".join(
                                f"{m.route_code}({m.vessel_type}@{m.speed_kn}kn,f={m.frequency_per_week})"
                                for m in sorted(ev.active_modes, key=lambda x: x.route_code)
                            )
                            if ev
                            else "Infeasible"
                        ),
                    }
                )
            pd.DataFrame(sc_rows).to_excel(writer, sheet_name="Scenario_Analysis", index=False)

        if demand_report:
            d_rows = []
            for e in demand_report:
                for mode_lbl, ev_item in [("Fixed Base Config", e.fixed_eval)] + [
                    (f"Re-Opt Strict Alt {s.rank}", s.evaluation)
                    for s in e.reopt_strict_kpi.solutions
                    if s.evaluation
                ]:
                    d_rows.append(
                        {
                            "Scenario": e.label,
                            "Weekly Demand (TEU)": int(e.total_weekly_demand_teu),
                            "Evaluation Mode": mode_lbl,
                            "All 8 KPIs": "PASS" if ev_item.all_kpis_pass else f"FAIL ({sum(ev_item.kpi_pass.values())}/8)",
                            "Cost/TEU (Rp M)": round(ev_item.cost_per_teu_idr_m, 4),
                            "Annual Cost (Rp B)": round(ev_item.annual_total_cost_idr_m / 1000.0, 2),
                            "Revenue (Rp B)": round(ev_item.annual_revenue_idr_m / 1000.0, 2),
                            "Contribution (Rp B)": round(ev_item.annual_contribution_idr_m / 1000.0, 2),
                            "Fuel (t/yr)": round(ev_item.annual_fuel_ton, 1),
                            "CO2 (t/yr)": round(ev_item.annual_co2_ton, 1),
                            "Fulfillment (%)": round(ev_item.total_demand_fulfillment_pct, 2),
                            "Routes": ", ".join(
                                f"{m.route_code}({m.vessel_type}@{m.speed_kn:g},f={m.frequency_per_week})"
                                for m in sorted(ev_item.active_modes, key=lambda x: x.route_code)
                            ),
                        }
                    )
            pd.DataFrame(d_rows).to_excel(writer, sheet_name="Demand_Scenarios", index=False)

        if fuel_report:
            f_rows = []
            for pt in fuel_report.points:
                re_ev = pt.reopt_result.evaluation
                f_rows.append(
                    {
                        "Fuel Price (Rp M/t)": pt.fuel_price_idr_m,
                        "Change vs Base (%)": round(pt.pct_change_vs_base, 1),
                        "Fixed Cost/TEU (Rp M)": round(pt.fixed_eval.cost_per_teu_idr_m, 4),
                        "Fixed Annual Cost (Rp B)": round(pt.fixed_eval.annual_total_cost_idr_m / 1000.0, 2),
                        "Fixed 8 KPIs": "PASS" if pt.fixed_eval.all_kpis_pass else "FAIL",
                        "Re-Opt Strict 8-KPI": "PASS" if pt.reopt_strict_feasible else "FAIL",
                        "Re-Opt Cost/TEU (Rp M)": round(re_ev.cost_per_teu_idr_m, 4) if re_ev else None,
                        "Re-Opt Annual Cost (Rp B)": round(re_ev.annual_total_cost_idr_m / 1000.0, 2) if re_ev else None,
                        "Network Changed": "Yes" if pt.reopt_differs_from_fixed else "No",
                    }
                )
            pd.DataFrame(f_rows).to_excel(writer, sheet_name="Fuel_Sensitivity", index=False)

        if return_report:
            r_rows = []
            for lbl, ev_item in [
                ("Base (100%)", return_report.base_recommended_eval),
                ("Fixed Config (+50% Return)", return_report.fixed_under_return_plus50_eval),
            ] + [
                (f"Re-Opt Alt {s.rank} (+50% Return)", s.evaluation)
                for s in return_report.reopt_top2.solutions
                if s.evaluation
            ]:
                r_rows.append(
                    {
                        "Case": lbl,
                        "Return Util (%)": round(ev_item.return_slot_util_pct, 2),
                        "Total Util (%)": round(ev_item.total_slot_util_pct, 2),
                        "Cost/TEU (Rp M)": round(ev_item.cost_per_teu_idr_m, 4),
                        "Annual Cost (Rp B)": round(ev_item.annual_total_cost_idr_m / 1000.0, 2),
                        "Contribution (Rp B)": round(ev_item.annual_contribution_idr_m / 1000.0, 2),
                        "Fuel (t/yr)": round(ev_item.annual_fuel_ton, 1),
                        "CO2 (t/yr)": round(ev_item.annual_co2_ton, 1),
                        "EI (kg/TEU-km)": round(ev_item.emission_intensity_kg_per_teu_km, 4),
                        "All 8 KPIs": "PASS" if ev_item.all_kpis_pass else "FAIL",
                    }
                )
            pd.DataFrame(r_rows).to_excel(writer, sheet_name="Return_Cargo_Plus50", index=False)

        if transit_report:
            t_rows = []
            for te in transit_report.entries:
                re_ev = te.reopt_result.evaluation
                t_rows.append(
                    {
                        "Max Transit (d)": te.max_transit_days,
                        "Feasible Modes": te.feasible_mode_count,
                        "Infeasible Routes": ", ".join(te.completely_infeasible_routes) or "None",
                        "Fixed Ops Feasible": "PASS" if te.fixed_eval.diagnostics.operationally_feasible else "FAIL",
                        "Re-Opt 8-KPI Feasible": "PASS" if te.reopt_strict_feasible else "FAIL",
                        "Re-Opt Cost/TEU (Rp M)": round(re_ev.cost_per_teu_idr_m, 4) if re_ev else None,
                        "Re-Opt Annual Cost (Rp B)": round(re_ev.annual_total_cost_idr_m / 1000.0, 2) if re_ev else None,
                        "Re-Opt CO2 (t/yr)": round(re_ev.annual_co2_ton, 1) if re_ev else None,
                        "Structure Changed": "Yes" if te.network_structure_changed_vs_base else "No",
                        "Fleet Changed": "Yes" if te.fleet_changed_vs_base else "No",
                        "Re-Opt Routes": (
                            ", ".join(
                                f"{m.route_code}({m.vessel_type}@{m.speed_kn:g},f={m.frequency_per_week})"
                                for m in sorted(re_ev.active_modes, key=lambda x: x.route_code)
                            )
                            if re_ev
                            else "Infeasible"
                        ),
                    }
                )
            pd.DataFrame(t_rows).to_excel(writer, sheet_name="Transit_Time_Sensitivity", index=False)

        for ws in writer.book.worksheets:
            _style_worksheet(ws)

    buf.seek(0)
    return buf.getvalue()
