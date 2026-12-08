"""Multi-commodity cargo allocation engine for any fixed shipping network configuration."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

import highspy

from kpnb.config import ObjectiveMode, SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.route_generator import RouteMode
from kpnb.vessel_calculator import FleetSummary, allocate_fleet


@dataclass(frozen=True)
class CargoAllocationResult:
    feasible: bool
    solver_status: str
    objective_used: str
    od_shipped: dict[tuple[str, str], float]
    leg_loads: dict[tuple[str, str, str, str], float]
    transship_by_port: dict[str, float]
    commodity_leg_flows: dict[tuple[str, str], dict[tuple[str, str, str, str], float]]
    transshipment_by_od_port: dict[tuple[str, str], dict[str, float]]


def optimize_cargo_for_fixed_network(
    dataset: KPNBDataset,
    active_modes: list[RouteMode],
    sim_cfg: SimulationConfig = SimulationConfig(),
    objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU,
    enforce_fulfillment_floors: bool = False,
    fleet_override: Optional[FleetSummary] = None,
    forbid_same_route_transfer: bool = True,
    enforce_kpi_targets: bool = False,
) -> CargoAllocationResult:
    """
    Solve the exact multi-commodity cargo flow LP (or Dinkelbach LP for MIN_COST_PER_TEU)
    for a fixed set of active routes. Runs in milliseconds using native HiGHS.

    Used by the Manual Simulation Engine when the user specifies routes/vessels/speeds/frequencies
    and requests automatic optimal cargo allocation.
    """
    if not active_modes:
        return CargoAllocationResult(
            feasible=True,
            solver_status="EmptyNetwork",
            objective_used=objective.value,
            od_shipped={od: 0.0 for od in dataset.od_pairs},
            leg_loads={},
            transship_by_port={},
            commodity_leg_flows={},
            transshipment_by_od_port={},
        )

    params = dataset.effective_params(sim_cfg)
    demand = dataset.get_effective_demand(sim_cfg)
    weeks = params.operating_weeks_per_year
    ts_set = set(dataset.transshipment_ports)

    if fleet_override is not None:
        fleet = fleet_override
    else:
        fleet = allocate_fleet(
            dataset,
            [(m.route_code, m.vessel_type, m.vessels_required) for m in active_modes],
            sim_cfg,
        )

    fixed_annual_cost = (
        fleet.annual_fleet_cost_idr_m
        + sum(m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m for m in active_modes)
    )

    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("primal_feasibility_tolerance", 1e-8)

    inf = highspy.kHighsInf
    n_vars = 0

    def add_var(lb: float, ub: float) -> int:
        nonlocal n_vars
        idx = n_vars
        h.addVar(lb, ub)
        n_vars += 1
        return idx

    def add_row(coeffs: dict[int, float], lb: float, ub: float) -> None:
        nz = [(c, v) for c, v in coeffs.items() if abs(v) > 1e-15]
        h.addRow(lb, ub, len(nz), [c for c, _ in nz], [v for _, v in nz])

    mode_by_route = {m.route_code: m for m in active_modes}
    active_route_codes = list(mode_by_route.keys())

    x_idx: dict[tuple[str, str], int] = {}
    t_idx: dict[tuple[tuple[str, str], str], int] = {}
    z_idx: dict[tuple[tuple[str, str], str, str, str, str], int] = {}
    b_idx: dict[tuple[tuple[str, str], str, str, str], int] = {}
    a_idx: dict[tuple[tuple[str, str], str, str, str], int] = {}

    for od in dataset.od_pairs:
        o, d = od
        q_max = demand[od]
        x_idx[od] = add_var(0.0, q_max)
        for tp in dataset.transshipment_ports:
            if tp not in (o, d):
                t_idx[(od, tp)] = add_var(0.0, q_max)

        for rcode in active_route_codes:
            route = dataset.routes[rcode]
            for direction, seq, legs in (
                ("out", route.outbound_sequence, route.outbound_legs),
                ("ret", tuple(reversed(route.outbound_sequence)), route.return_legs),
            ):
                for u, w in legs:
                    z_idx[(od, rcode, direction, u, w)] = add_var(0.0, q_max)
                for p in seq[:-1]:
                    if p == o or (p in ts_set and p != d):
                        b_idx[(od, rcode, direction, p)] = add_var(0.0, q_max)
                for p in seq[1:]:
                    if p == d or (p in ts_set and p != o):
                        a_idx[(od, rcode, direction, p)] = add_var(0.0, q_max)

    c_var_idx = add_var(0.0, inf)  # Annual variable handling + transshipment cost
    q_yr_idx = add_var(0.0, inf)   # Annual shipped TEU
    rev_yr_idx = add_var(0.0, inf) # Annual revenue

    # Flow conservation
    for od in dataset.od_pairs:
        o, d = od
        for rcode in active_route_codes:
            route = dataset.routes[rcode]
            for direction, seq in (
                ("out", route.outbound_sequence),
                ("ret", tuple(reversed(route.outbound_sequence))),
            ):
                for idx_p, port in enumerate(seq):
                    coeffs: dict[int, float] = {}
                    if idx_p > 0:
                        coeffs[z_idx[(od, rcode, direction, seq[idx_p - 1], port)]] = 1.0
                    if idx_p < len(seq) - 1:
                        coeffs[z_idx[(od, rcode, direction, port, seq[idx_p + 1])]] = -1.0
                    if (od, rcode, direction, port) in b_idx:
                        coeffs[b_idx[(od, rcode, direction, port)]] = 1.0
                    if (od, rcode, direction, port) in a_idx:
                        coeffs[a_idx[(od, rcode, direction, port)]] = -1.0
                    if coeffs:
                        add_row(coeffs, 0.0, 0.0)

        # Origin & destination balance
        b_orig = {
            b_idx[(od, rcode, direction, o)]: 1.0
            for rcode in active_route_codes
            for direction in ("out", "ret")
            if (od, rcode, direction, o) in b_idx
        }
        b_orig[x_idx[od]] = -1.0
        add_row(b_orig, 0.0, 0.0)

        a_dest = {
            a_idx[(od, rcode, direction, d)]: 1.0
            for rcode in active_route_codes
            for direction in ("out", "ret")
            if (od, rcode, direction, d) in a_idx
        }
        a_dest[x_idx[od]] = -1.0
        add_row(a_dest, 0.0, 0.0)

        # Transshipment hub balance
        for tp in dataset.transshipment_ports:
            if tp in (o, d):
                continue
            tc = t_idx[(od, tp)]
            a_tp = {
                a_idx[(od, rcode, direction, tp)]: 1.0
                for rcode in active_route_codes
                for direction in ("out", "ret")
                if (od, rcode, direction, tp) in a_idx
            }
            a_tp[tc] = -1.0
            add_row(a_tp, 0.0, 0.0)

            b_tp = {
                b_idx[(od, rcode, direction, tp)]: 1.0
                for rcode in active_route_codes
                for direction in ("out", "ret")
                if (od, rcode, direction, tp) in b_idx
            }
            b_tp[tc] = -1.0
            add_row(b_tp, 0.0, 0.0)

            if forbid_same_route_transfer:
                for rcode in active_route_codes:
                    if tp not in dataset.routes[rcode].outbound_sequence:
                        continue
                    same_r = {tc: -1.0}
                    has_any = False
                    for direction in ("out", "ret"):
                        if (od, rcode, direction, tp) in a_idx:
                            same_r[a_idx[(od, rcode, direction, tp)]] = 1.0
                            has_any = True
                        if (od, rcode, direction, tp) in b_idx:
                            same_r[b_idx[(od, rcode, direction, tp)]] = 1.0
                            has_any = True
                    if has_any:
                        add_row(same_r, -inf, 0.0)

    # Leg capacities (95% effective cap)
    for rcode, mode in mode_by_route.items():
        route = dataset.routes[rcode]
        for direction, legs in (("out", route.outbound_legs), ("ret", route.return_legs)):
            for u, w in legs:
                add_row(
                    {z_idx[(od, rcode, direction, u, w)]: 1.0 for od in dataset.od_pairs},
                    -inf,
                    mode.effective_leg_capacity_teu,
                )

    # Hub yard capacities
    for tp in dataset.transshipment_ports:
        lim = dataset.effective_yard_limit(tp, sim_cfg)
        add_row(
            {t_idx[(od, tp)]: 1.0 for od in dataset.od_pairs if (od, tp) in t_idx},
            -inf,
            lim,
        )

    # Accounting identities
    cv = {c_var_idx: 1.0}
    for od in dataset.od_pairs:
        o, d = od
        cv[x_idx[od]] = -weeks * (dataset.ports[o].handling_cost_idr_m + dataset.ports[d].handling_cost_idr_m)
    for (od, tp), tc in t_idx.items():
        cv[tc] = -weeks * (2.0 * dataset.ports[tp].handling_cost_idr_m + params.transshipment_surcharge_idr_m)
    add_row(cv, 0.0, 0.0)

    qy = {q_yr_idx: 1.0}
    for od in dataset.od_pairs:
        qy[x_idx[od]] = -float(weeks)
    add_row(qy, 0.0, 0.0)

    ry = {rev_yr_idx: 1.0}
    for od in dataset.od_pairs:
        ry[x_idx[od]] = -float(weeks) * dataset.tariff_idr_m[od]
    add_row(ry, 0.0, 0.0)

    # Optional fulfillment floors (when simulating under mandatory service rules or KPI targets)
    if enforce_fulfillment_floors or enforce_kpi_targets:
        tot_dem = sum(demand.values())
        if enforce_kpi_targets:
            add_row(
                {x_idx[od]: 1.0 for od in dataset.od_pairs},
                dataset.kpi_targets.min_total_demand_fulfillment * tot_dem,
                inf,
            )
        for p in dataset.port_order:
            pspec = dataset.ports[p]
            rel_ods = [od for od in dataset.od_pairs if od[0] == p or od[1] == p]
            tot_p = sum(demand[od] for od in rel_ods)
            add_row({x_idx[od]: 1.0 for od in rel_ods}, (pspec.min_demand_fulfillment_pct / 100.0) * tot_p, inf)

    # Optional KPI 1, 2, 3, 4, 7 linear constraints for fixed active_modes
    if enforce_kpi_targets:
        tgt = dataset.kpi_targets
        annual_co2 = sum(m.annual_co2_ton for m in active_modes)
        if annual_co2 > tgt.max_annual_co2_ton + 1e-2:
            return CargoAllocationResult(False, "KPI6_CO2_Infeasible", objective.value, {}, {}, {}, {}, {})
        # KPI 1: fixed_annual_cost + c_var - max_cost_per_teu * q_yr <= 0
        add_row({c_var_idx: 1.0, q_yr_idx: -tgt.max_cost_per_teu_idr_m}, -inf, -fixed_annual_cost)
        # KPI 2: fixed_annual_cost + c_var <= max_annual_cost
        add_row({c_var_idx: 1.0}, -inf, tgt.max_annual_cost_idr_m - fixed_annual_cost)
        # KPI 3: sum d_uw * z >= min_total_slot_util * tot_cap_nm
        tot_cap_nm = sum(m.weekly_nominal_slot_nm_round_trip for m in active_modes)
        add_row(
            {z_idx[(od, r, d_dir, u, w)]: float(dataset.distance_nm[(u, w)]) for (od, r, d_dir, u, w) in z_idx},
            tgt.min_total_slot_util * tot_cap_nm,
            inf,
        )
        # KPI 4: sum_{ret} d_uw * z >= min_return_slot_util * ret_cap_nm
        ret_cap_nm = sum(m.weekly_nominal_slot_nm_one_way for m in active_modes)
        add_row(
            {
                z_idx[(od, r, d_dir, u, w)]: float(dataset.distance_nm[(u, w)])
                for (od, r, d_dir, u, w) in z_idx
                if d_dir == "ret"
            },
            tgt.min_return_slot_util * ret_cap_nm,
            inf,
        )
        # KPI 7: weeks * nm_to_km * sum d_od * x_od >= (1000 * annual_co2) / max_ei
        min_dtkm = (1000.0 * annual_co2) / max(tgt.max_emission_intensity_kg_per_teu_km, 1e-9)
        add_row(
            {
                x_idx[od]: float(weeks) * params.nm_to_km_conversion * float(dataset.distance_nm[od])
                for od in dataset.od_pairs
            },
            min_dtkm,
            inf,
        )

    def set_obj(coeffs: dict[int, float], sense: str) -> None:
        for c in range(n_vars):
            h.changeColCost(c, 0.0)
        for c, v in coeffs.items():
            h.changeColCost(c, float(v))
        h.changeObjectiveSense(
            highspy.ObjSense.kMinimize if sense == "min" else highspy.ObjSense.kMaximize
        )

    # Tiny distance tie-breaker (1e-6 Rp M per TEU-nm) ensures shortest physical routing among equal-cost paths
    dist_tie = {
        z_idx[(od, rcode, direction, u, w)]: 1e-6 * dataset.distance_nm[(u, w)]
        for (od, rcode, direction, u, w) in z_idx
    }

    sol_vec: Optional[list[float]] = None
    status_str = "Unknown"

    if objective == ObjectiveMode.MIN_COST_PER_TEU:
        # Exact Dinkelbach LP: min (fixed_annual_cost + c_var) / q_yr
        set_obj({q_yr_idx: 1.0}, "max")
        h.run()
        info = h.getInfo()
        status_str = h.modelStatusToString(h.getModelStatus())
        if info.primal_solution_status != highspy.SolutionStatus.kSolutionStatusFeasible:
            return CargoAllocationResult(False, status_str, objective.value, {}, {}, {}, {}, {})
        init_sol = list(h.getSolution().col_value)
        if init_sol[q_yr_idx] <= 1e-6:
            sol_vec = init_sol
        else:
            lam = (fixed_annual_cost + init_sol[c_var_idx]) / init_sol[q_yr_idx]
            sol_vec = init_sol
            for _ in range(15):
                obj_c = dict(dist_tie)
                obj_c[c_var_idx] = 1.0
                obj_c[q_yr_idx] = -lam
                set_obj(obj_c, "min")
                h.run()
                status_str = h.modelStatusToString(h.getModelStatus())
                if h.getInfo().primal_solution_status != highspy.SolutionStatus.kSolutionStatusFeasible:
                    break
                cur = list(h.getSolution().col_value)
                q_cur = cur[q_yr_idx]
                if q_cur <= 1e-6:
                    break
                new_lam = (fixed_annual_cost + cur[c_var_idx]) / q_cur
                f_val = (fixed_annual_cost + cur[c_var_idx]) - lam * q_cur
                if new_lam < lam - 1e-9:
                    sol_vec = cur
                    lam = new_lam
                elif f_val >= -1e-6:
                    sol_vec = cur
                    break
                else:
                    break
    elif objective == ObjectiveMode.MAX_OPERATING_MARGIN:
        # Exact Dinkelbach LP: max (rev - fixed - c_var) / rev  <=>  min (fixed + c_var) / rev
        set_obj({rev_yr_idx: 1.0}, "max")
        h.run()
        info = h.getInfo()
        status_str = h.modelStatusToString(h.getModelStatus())
        if info.primal_solution_status != highspy.SolutionStatus.kSolutionStatusFeasible:
            return CargoAllocationResult(False, status_str, objective.value, {}, {}, {}, {}, {})
        init_sol = list(h.getSolution().col_value)
        if init_sol[rev_yr_idx] <= 1e-6:
            sol_vec = init_sol
        else:
            lam = (fixed_annual_cost + init_sol[c_var_idx]) / init_sol[rev_yr_idx]
            sol_vec = init_sol
            for _ in range(15):
                obj_c = dict(dist_tie)
                obj_c[c_var_idx] = 1.0
                obj_c[rev_yr_idx] = -lam
                set_obj(obj_c, "min")
                h.run()
                status_str = h.modelStatusToString(h.getModelStatus())
                if h.getInfo().primal_solution_status != highspy.SolutionStatus.kSolutionStatusFeasible:
                    break
                cur = list(h.getSolution().col_value)
                r_cur = cur[rev_yr_idx]
                if r_cur <= 1e-6:
                    break
                new_lam = (fixed_annual_cost + cur[c_var_idx]) / r_cur
                f_val = (fixed_annual_cost + cur[c_var_idx]) - lam * r_cur
                if new_lam < lam - 1e-9:
                    sol_vec = cur
                    lam = new_lam
                elif f_val >= -1e-6:
                    sol_vec = cur
                    break
                else:
                    break
    elif objective == ObjectiveMode.MAX_CONTRIBUTION:
        obj_c = {c: -v for c, v in dist_tie.items()}
        obj_c[rev_yr_idx] = 1.0
        obj_c[c_var_idx] = -1.0
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective == ObjectiveMode.MAX_REVENUE:
        obj_c = {c: -v for c, v in dist_tie.items()}
        obj_c[rev_yr_idx] = 1.0
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective in (ObjectiveMode.MIN_TOTAL_COST, ObjectiveMode.MIN_CO2_EMISSIONS):
        obj_c = dict(dist_tie)
        obj_c[c_var_idx] = 1.0
        set_obj(obj_c, "min")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective == ObjectiveMode.MAX_DEMAND_FULFILLMENT:
        obj_c = {c: -v for c, v in dist_tie.items()}
        obj_c[q_yr_idx] = 1.0
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective == ObjectiveMode.MAX_TOTAL_SLOT_UTIL:
        obj_c = {
            z_idx[(od, r, d_dir, u, w)]: float(dataset.distance_nm[(u, w)])
            for (od, r, d_dir, u, w) in z_idx
        }
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective == ObjectiveMode.MAX_RETURN_SLOT_UTIL:
        obj_c = {
            z_idx[(od, r, d_dir, u, w)]: float(dataset.distance_nm[(u, w)])
            for (od, r, d_dir, u, w) in z_idx
            if d_dir == "ret"
        }
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    elif objective == ObjectiveMode.MIN_EMISSION_INTENSITY:
        # For fixed active_modes, annual CO2 is constant -> maximizing direct TEU-km minimizes EI exactly
        obj_c = {c: -v for c, v in dist_tie.items()}
        for od in dataset.od_pairs:
            obj_c[x_idx[od]] = float(dataset.distance_nm[od])
        set_obj(obj_c, "max")
        h.run()
        status_str = h.modelStatusToString(h.getModelStatus())
        if h.getInfo().primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible:
            sol_vec = list(h.getSolution().col_value)
    else:
        raise ValueError(f"Unsupported cargo allocation objective: {objective}")

    if sol_vec is None:
        return CargoAllocationResult(False, status_str, objective.value, {}, {}, {}, {}, {})

    od_shipped = {od: max(0.0, float(sol_vec[x_idx[od]])) for od in dataset.od_pairs}
    leg_loads: dict[tuple[str, str, str, str], float] = defaultdict(float)
    comm_flows: dict[tuple[str, str], dict[tuple[str, str, str, str], float]] = defaultdict(dict)
    for (od, rcode, direction, u, w), col in z_idx.items():
        val = float(sol_vec[col])
        if val > 1e-7:
            lk = (rcode, direction, u, w)
            leg_loads[lk] += val
            comm_flows[od][lk] = val

    ts_port: dict[str, float] = defaultdict(float)
    ts_od_port: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for (od, tp), col in t_idx.items():
        val = float(sol_vec[col])
        if val > 1e-7:
            ts_port[tp] += val
            ts_od_port[od][tp] = val

    return CargoAllocationResult(
        feasible=True,
        solver_status=status_str,
        objective_used=objective.value,
        od_shipped=od_shipped,
        leg_loads=dict(leg_loads),
        transship_by_port=dict(ts_port),
        commodity_leg_flows=dict(comm_flows),
        transshipment_by_od_port=dict(ts_od_port),
    )
