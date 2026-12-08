"""Solution comparison and machine-readable JSON serialization for Baseline and Top-K solutions."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation
from kpnb.optimizer.dinkelbach import OptimizationResult, TopKOptimizationReport


def serialize_evaluation(
    dataset: KPNBDataset,
    ev: NetworkEvaluation,
    label: str,
    opt_result: Optional[OptimizationResult] = None,
) -> dict:
    """Serialize a complete NetworkEvaluation (and optional OptimizationResult) to JSON-ready dict."""
    active_routes_list = []
    for m in sorted(ev.active_modes, key=lambda x: x.route_code):
        ra = ev.fleet.route_vessel_allocation.get(m.route_code, {})
        active_routes_list.append(
            {
                "route_code": m.route_code,
                "route_name": dataset.routes[m.route_code].name,
                "outbound_sequence": list(dataset.routes[m.route_code].outbound_sequence),
                "vessel_type": m.vessel_type,
                "speed_kn": m.speed_kn,
                "frequency_per_week": m.frequency_per_week,
                "one_way_distance_nm": m.one_way_distance_nm,
                "round_trip_distance_nm": m.round_trip_distance_nm,
                "round_trip_days": round(m.round_trip_days, 4),
                "one_way_transit_days": round(m.one_way_transit_days, 4),
                "transit_compliant": m.transit_compliant,
                "required_vessels": m.vessels_required,
                "owned_vessels_assigned": int(ra.get("owned", 0)),
                "chartered_vessels_assigned": int(ra.get("chartered", 0)),
                "fuel_per_rt_ton": round(m.fuel_per_rt_ton, 4),
                "annual_fuel_ton": round(m.annual_fuel_ton, 2),
                "annual_co2_ton": round(m.annual_co2_ton, 2),
                "annual_port_call_cost_idr_m": round(m.annual_port_call_cost_idr_m, 3),
                "nominal_leg_capacity_teu_wk": m.nominal_leg_capacity_teu,
                "effective_leg_capacity_teu_wk": m.effective_leg_capacity_teu,
            }
        )

    fleet_section = {
        "total_operating": ev.fleet.total_operating,
        "total_owned_used": ev.fleet.total_owned_used,
        "total_chartered": ev.fleet.total_chartered,
        "total_layup": ev.fleet.total_layup,
        "annual_fleet_cost_idr_m": round(ev.fleet.annual_fleet_cost_idr_m, 3),
        "by_vessel_type": {
            k: {
                "required": fb.required,
                "owned_available": fb.owned_available,
                "owned_used": fb.owned_used,
                "chartered": fb.chartered,
                "max_charter": fb.max_charter,
                "layup": fb.layup,
                "daily_cost_idr_m": round(fb.daily_cost_idr_m, 3),
                "annual_cost_idr_m": round(fb.annual_cost_idr_m, 3),
            }
            for k, fb in ev.fleet.by_type.items()
        },
        "route_vessel_allocation": ev.fleet.route_vessel_allocation,
    }

    od_allocation = [
        {
            "origin": o,
            "destination": d,
            "demand_teu_wk": float(dataset.demand_base[(o, d)]),
            "shipped_teu_wk": round(ev.od_shipped.get((o, d), 0.0), 4),
            "unserved_teu_wk": round(
                max(0.0, float(dataset.demand_base[(o, d)]) - ev.od_shipped.get((o, d), 0.0)), 4
            ),
            "fulfillment_pct": round(
                100.0 * ev.od_shipped.get((o, d), 0.0) / float(dataset.demand_base[(o, d)]), 2
            ),
            "tariff_idr_m_per_teu": dataset.tariff_idr_m[(o, d)],
        }
        for o, d in dataset.od_pairs
    ]

    route_leg_flows = [
        {
            "route_code": lu.route_code,
            "direction": lu.direction,
            "from_port": lu.from_port,
            "to_port": lu.to_port,
            "distance_nm": lu.distance_nm,
            "load_teu_wk": round(lu.load_teu_wk, 4),
            "nominal_capacity_teu_wk": lu.nominal_capacity_teu_wk,
            "effective_capacity_teu_wk": lu.effective_capacity_teu_wk,
            "nominal_util_pct": round(lu.nominal_util_pct, 2),
            "capacity_compliant": lu.capacity_compliant,
        }
        for lu in ev.leg_utilizations
    ]

    transshipment_section = {
        "total_transship_teu_wk": round(sum(ev.transship_by_port.values()), 4),
        "by_port_teu_wk": {
            p: {
                "volume_teu_wk": round(ev.transship_by_port.get(p, 0.0), 4),
                "yard_limit_teu_wk": dataset.ports[p].transshipment_yard_limit,
                "utilization_pct": (
                    round(
                        100.0
                        * ev.transship_by_port.get(p, 0.0)
                        / dataset.ports[p].transshipment_yard_limit,
                        2,
                    )
                    if dataset.ports[p].transshipment_yard_limit
                    else 0.0
                ),
            }
            for p in dataset.transshipment_ports
        },
        "by_od_and_port_teu_wk": (
            {
                f"{o}->{d}": {tp: round(v, 4) for tp, v in tp_map.items()}
                for (o, d), tp_map in opt_result.diagnostics.get("transshipment_by_od_port", {}).items()
            }
            if opt_result is not None
            else {}
        ),
    }

    port_summary = {
        p: {
            "is_3tp": pp.is_3tp,
            "demand_in_teu_wk": pp.demand_in_teu_wk,
            "demand_out_teu_wk": pp.demand_out_teu_wk,
            "served_in_teu_wk": round(pp.served_in_teu_wk, 4),
            "served_out_teu_wk": round(pp.served_out_teu_wk, 4),
            "fulfillment_pct": round(pp.fulfillment_pct, 2),
            "min_fulfillment_pct": pp.min_fulfillment_pct,
            "fulfillment_compliant": pp.fulfillment_compliant,
            "calls_per_week": pp.calls_per_week,
            "min_calls_per_week": pp.min_calls_per_week,
            "calls_compliant": pp.calls_compliant,
            "transship_teu_wk": round(pp.transship_teu_wk, 4),
            "transship_limit_teu_wk": pp.transship_limit_teu_wk,
            "transship_compliant": pp.transship_compliant,
        }
        for p, pp in ev.port_performance.items()
    }

    solver_meta = None
    if opt_result is not None:
        solver_meta = {
            "rank": opt_result.rank,
            "solver_status": opt_result.solver_status,
            "feasible": opt_result.feasible,
            "proven_optimal": opt_result.proven_optimal,
            "objective_mode": opt_result.objective_mode.value,
            "objective_value": round(opt_result.objective_value, 6)
            if opt_result.objective_value is not None
            else None,
            "fractional_lower_bound": round(opt_result.fractional_lower_bound, 6)
            if opt_result.fractional_lower_bound is not None
            else None,
            "fractional_optimality_gap_pct": round(opt_result.fractional_optimality_gap_pct, 6)
            if opt_result.fractional_optimality_gap_pct is not None
            else None,
            "total_solve_time_sec": round(opt_result.total_solve_time_sec, 4),
            "milp_vs_evaluator_cost_diff_idr_m": opt_result.diagnostics.get(
                "milp_vs_eval_cost_diff_idr_m"
            ),
            "milp_vs_evaluator_q_diff_teu": opt_result.diagnostics.get(
                "milp_vs_eval_q_diff_teu"
            ),
            "dinkelbach_iterations": [asdict(it) for it in opt_result.dinkelbach_iterations],
        }

    return {
        "label": label,
        "solver_metadata": solver_meta,
        "active_routes": active_routes_list,
        "fleet": fleet_section,
        "financials": {
            "annual_operating_cost_idr_m": round(ev.annual_total_cost_idr_m, 3),
            "annual_operating_cost_idr_b": round(ev.annual_total_cost_idr_m / 1000.0, 4),
            "cost_per_teu_idr_m": round(ev.cost_per_teu_idr_m, 6),
            "annual_revenue_idr_m": round(ev.annual_revenue_idr_m, 3),
            "annual_revenue_idr_b": round(ev.annual_revenue_idr_m / 1000.0, 4),
            "operating_contribution_idr_m": round(ev.annual_contribution_idr_m, 3),
            "operating_contribution_idr_b": round(ev.annual_contribution_idr_m / 1000.0, 4),
            "cost_components_idr_m": {
                "fleet": round(ev.annual_fleet_cost_idr_m, 3),
                "fuel": round(ev.annual_fuel_cost_idr_m, 3),
                "port_calls": round(ev.annual_port_call_cost_idr_m, 3),
                "od_handling": round(ev.annual_od_handling_cost_idr_m, 3),
                "transshipment": round(ev.annual_transshipment_cost_idr_m, 3),
                "handling_and_transshipment": round(ev.annual_handling_and_ts_cost_idr_m, 3),
            },
        },
        "emissions_and_fuel": {
            "annual_fuel_ton": round(ev.annual_fuel_ton, 2),
            "annual_co2_ton": round(ev.annual_co2_ton, 2),
            "annual_direct_teu_km": round(ev.annual_direct_teu_km, 2),
            "emission_intensity_kg_co2_per_teu_km": round(ev.emission_intensity_kg_per_teu_km, 6),
        },
        "utilization_and_volume": {
            "weekly_demand_teu": ev.weekly_demand_teu,
            "weekly_shipped_teu": round(ev.weekly_shipped_teu, 4),
            "annual_shipped_teu": round(ev.annual_shipped_teu, 2),
            "total_demand_fulfillment_pct": round(ev.total_demand_fulfillment_pct, 2),
            "total_slot_utilization_pct": round(ev.total_slot_util_pct, 2),
            "outbound_slot_utilization_pct": round(ev.outbound_slot_util_pct, 2),
            "return_slot_utilization_pct": round(ev.return_slot_util_pct, 2),
        },
        "kpis": {
            "all_8_kpis_satisfied": ev.all_kpis_pass,
            "statuses": ev.kpi_pass,
            "port_call_violations": list(ev.port_call_violations),
            "transit_time_violations": list(ev.transit_time_violations),
            "total_kpi8_violations": ev.total_kpi8_violations,
        },
        "feasibility_diagnostics": {
            "operationally_feasible": ev.diagnostics.operationally_feasible,
            "kpi_compliant": ev.diagnostics.kpi_compliant,
            "optimality_status": ev.diagnostics.optimality_status,
            "operational_violations": [asdict(v) for v in ev.diagnostics.operational_violations],
            "kpi_violations": [asdict(v) for v in ev.diagnostics.kpi_violations],
        },
        "port_performance": port_summary,
        "transshipment": transshipment_section,
        "od_cargo_allocation": od_allocation,
        "route_leg_flows": route_leg_flows,
    }


def compare_against_baseline(
    baseline_ev: NetworkEvaluation,
    candidate_ev: NetworkEvaluation,
) -> dict:
    """Compute absolute and percentage deltas between a candidate solution and official baseline."""
    def pct_delta(new: float, old: float) -> float:
        return round(100.0 * (new - old) / old, 2) if abs(old) > 1e-12 else 0.0

    return {
        "cost_per_teu_delta_idr_m": round(
            candidate_ev.cost_per_teu_idr_m - baseline_ev.cost_per_teu_idr_m, 4
        ),
        "cost_per_teu_delta_pct": pct_delta(
            candidate_ev.cost_per_teu_idr_m, baseline_ev.cost_per_teu_idr_m
        ),
        "annual_cost_delta_idr_b": round(
            (candidate_ev.annual_total_cost_idr_m - baseline_ev.annual_total_cost_idr_m) / 1000.0, 3
        ),
        "annual_cost_delta_pct": pct_delta(
            candidate_ev.annual_total_cost_idr_m, baseline_ev.annual_total_cost_idr_m
        ),
        "annual_revenue_delta_idr_b": round(
            (candidate_ev.annual_revenue_idr_m - baseline_ev.annual_revenue_idr_m) / 1000.0, 3
        ),
        "contribution_improvement_idr_b": round(
            (candidate_ev.annual_contribution_idr_m - baseline_ev.annual_contribution_idr_m) / 1000.0,
            3,
        ),
        "co2_delta_ton": round(candidate_ev.annual_co2_ton - baseline_ev.annual_co2_ton, 1),
        "co2_delta_pct": pct_delta(candidate_ev.annual_co2_ton, baseline_ev.annual_co2_ton),
        "emission_intensity_delta_pct": pct_delta(
            candidate_ev.emission_intensity_kg_per_teu_km,
            baseline_ev.emission_intensity_kg_per_teu_km,
        ),
        "total_slot_util_delta_pp": round(
            candidate_ev.total_slot_util_pct - baseline_ev.total_slot_util_pct, 2
        ),
        "return_slot_util_delta_pp": round(
            candidate_ev.return_slot_util_pct - baseline_ev.return_slot_util_pct, 2
        ),
        "demand_fulfillment_delta_pp": round(
            candidate_ev.total_demand_fulfillment_pct - baseline_ev.total_demand_fulfillment_pct, 2
        ),
    }


def export_top_k_report_json(
    dataset: KPNBDataset,
    baseline_ev: NetworkEvaluation,
    report: TopKOptimizationReport,
    output_path: Path | str,
) -> dict:
    """Export machine-readable JSON containing Baseline, Top-K solutions, and side-by-side deltas."""
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    sol_entries = []
    for sol in report.solutions:
        assert sol.evaluation is not None
        entry = serialize_evaluation(
            dataset=dataset,
            ev=sol.evaluation,
            label=f"Solution {sol.rank}",
            opt_result=sol,
        )
        entry["comparison_vs_baseline"] = compare_against_baseline(baseline_ev, sol.evaluation)
        sol_entries.append(entry)

    # Structural difference matrix between Solution 1 and Solution 2 (if both exist)
    structural_diff = None
    if len(report.solutions) >= 2:
        s1_modes = {m.route_code: m.mode_key for m in report.solutions[0].evaluation.active_modes}
        s2_modes = {m.route_code: m.mode_key for m in report.solutions[1].evaluation.active_modes}
        all_r = sorted(set(s1_modes) | set(s2_modes))
        diffs = []
        for r in all_r:
            if s1_modes.get(r) != s2_modes.get(r):
                diffs.append(
                    {
                        "route_code": r,
                        "solution_1": s1_modes.get(r),
                        "solution_2": s2_modes.get(r),
                    }
                )
        structural_diff = {
            "distinct_operating_configurations": len(diffs) > 0,
            "differing_routes": diffs,
            "cost_per_teu_gap_idr_m": round(
                report.solutions[1].objective_value - report.solutions[0].objective_value, 6
            ),
            "annual_cost_gap_idr_b": round(
                (
                    report.solutions[1].evaluation.annual_total_cost_idr_m
                    - report.solutions[0].evaluation.annual_total_cost_idr_m
                )
                / 1000.0,
                4,
            ),
            "contribution_gap_idr_b": round(
                (
                    report.solutions[1].evaluation.annual_contribution_idr_m
                    - report.solutions[0].evaluation.annual_contribution_idr_m
                )
                / 1000.0,
                4,
            ),
        }

    payload = {
        "schema_version": "1.0.0",
        "solver": "HiGHS 1.16.1 (highspy) + Exact Dinkelbach Fractional MILP + No-Good Cuts",
        "requested_solutions": report.requested_k,
        "found_solutions": report.found_count,
        "total_wall_time_sec": round(report.total_wall_time_sec, 4),
        "model_dimensions": asdict(report.model_dimensions),
        "baseline": serialize_evaluation(dataset, baseline_ev, label="Official Baseline (R1 + R7)"),
        "top_solutions": sol_entries,
        "solution_1_vs_solution_2": structural_diff,
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    return payload
