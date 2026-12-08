"""Native HiGHS MILP model for joint KPNB shipping network design and multi-commodity cargo flow."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import threading
from typing import Optional

import highspy

from kpnb.config import OptimizationConfig, SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation, evaluate_network_solution
from kpnb.route_generator import RouteMode, enumerate_feasible_modes

# Serialize HiGHS MILP solves & global thread-scheduler resets for multi-user cloud safety
_HIGHS_SOLVE_LOCK = threading.RLock()


@dataclass(frozen=True)
class ModelDimensions:
    num_binary_vars: int
    num_integer_vars: int
    num_continuous_vars: int
    num_total_vars: int
    num_constraints: int
    num_nonzeros: int


@dataclass(frozen=True)
class SubproblemSolveStats:
    model_status: str
    feasible: bool
    proven_optimal: bool
    objective_value: Optional[float]
    dual_bound: Optional[float]
    mip_gap: Optional[float]
    solve_time_sec: float
    simplex_iterations: int
    mip_nodes: int


class KPNBMILPModel:
    """
    Exact MILP representation of the KPNB liner network design + multi-commodity flow problem.

    Built directly in highspy (in-memory C++ HiGHS instance) to support:
      - Fast objective coefficient updates during Dinkelbach fractional iterations
      - Incremental no-good cuts for enumerating Top-K distinct operating configurations
      - Exact solver status, MIP gap, dual bound, and optimality proof extraction
    """

    def __init__(
        self,
        dataset: KPNBDataset,
        sim_cfg: SimulationConfig = SimulationConfig(),
        opt_cfg: OptimizationConfig = OptimizationConfig(),
    ) -> None:
        self.dataset = dataset
        self.sim_cfg = sim_cfg
        self.opt_cfg = opt_cfg
        self.params = dataset.effective_params(sim_cfg)
        self.demand = dataset.get_effective_demand(sim_cfg)

        self.modes: list[RouteMode] = enumerate_feasible_modes(
            dataset=dataset,
            sim_cfg=sim_cfg,
            enforce_transit_limit=sim_cfg.enforce_service_standards,
        )
        self.modes_by_route: dict[str, list[int]] = defaultdict(list)
        for idx, m in enumerate(self.modes):
            self.modes_by_route[m.route_code].append(idx)

        self.h = highspy.Highs()
        self._configure_solver()

        # Variable index registries
        self.y_idx: dict[int, int] = {}                                    # mode_idx -> col
        self.n_own_idx: dict[str, int] = {}                                # vtype -> col
        self.n_cht_idx: dict[str, int] = {}                                # vtype -> col
        self.n_lay_idx: dict[str, int] = {}                                # vtype -> col
        self.x_idx: dict[tuple[str, str], int] = {}                        # od -> col
        self.z_idx: dict[tuple[tuple[str, str], str, str, str, str], int] = {}  # (od, r, dir, u, w) -> col
        self.b_idx: dict[tuple[tuple[str, str], str, str, str], int] = {}  # (od, r, dir, p) -> col
        self.a_idx: dict[tuple[tuple[str, str], str, str, str], int] = {}  # (od, r, dir, p) -> col
        self.t_idx: dict[tuple[tuple[str, str], str], int] = {}            # (od, ts_port) -> col
        self.c_total_idx: int = -1
        self.q_annual_idx: int = -1
        self.rev_annual_idx: int = -1
        self.co2_annual_idx: int = -1
        self.direct_teu_km_idx: int = -1
        self.tot_load_nm_idx: int = -1
        self.tot_cap_nm_idx: int = -1
        self.ret_load_nm_idx: int = -1
        self.ret_cap_nm_idx: int = -1

        self._num_vars = 0
        self._num_binary = 0
        self._num_integer = 0
        self._num_continuous = 0
        self._num_rows = 0
        self._num_nz = 0

        self._build_variables()
        self._build_constraints()

    def _configure_solver(self) -> None:
        self.h.setOptionValue("output_flag", bool(self.opt_cfg.verbose))
        self.h.setOptionValue("mip_rel_gap", float(self.opt_cfg.mip_rel_gap))
        self.h.setOptionValue("mip_abs_gap", float(self.opt_cfg.mip_abs_gap))
        self.h.setOptionValue("time_limit", float(self.opt_cfg.time_limit_sec))
        if self.opt_cfg.threads > 0:
            self.h.setOptionValue("threads", int(self.opt_cfg.threads))
        # Tight feasibility/integrality tolerances for exact KPI verification
        self.h.setOptionValue("primal_feasibility_tolerance", 1e-8)
        self.h.setOptionValue("mip_feasibility_tolerance", 1e-8)

    def _add_var(self, lb: float, ub: float, vtype: str = "C") -> int:
        idx = self._num_vars
        self.h.addVar(lb, ub)
        if vtype == "B":
            self.h.changeColIntegrality(idx, highspy.HighsVarType.kInteger)
            self._num_binary += 1
        elif vtype == "I":
            self.h.changeColIntegrality(idx, highspy.HighsVarType.kInteger)
            self._num_integer += 1
        else:
            self._num_continuous += 1
        self._num_vars += 1
        return idx

    def _add_row(self, coeffs: dict[int, float], lb: float, ub: float) -> int:
        nz = [(col, val) for col, val in coeffs.items() if abs(val) > 1e-15]
        cols = [c for c, _ in nz]
        vals = [v for _, v in nz]
        self.h.addRow(lb, ub, len(cols), cols, vals)
        row_idx = self._num_rows
        self._num_rows += 1
        self._num_nz += len(cols)
        return row_idx

    def _build_variables(self) -> None:
        inf = highspy.kHighsInf

        # 1. Binary route-mode selection variables y_{r,m}
        for m_idx in range(len(self.modes)):
            self.y_idx[m_idx] = self._add_var(0.0, 1.0, "B")

        # 2. Integer fleet composition variables per vessel type k in {S, M, L}
        for k, vspec in self.dataset.vessels.items():
            self.n_own_idx[k] = self._add_var(0.0, float(vspec.owned_fleet_count), "I")
            self.n_cht_idx[k] = self._add_var(0.0, float(vspec.max_charter_count), "I")
            self.n_lay_idx[k] = self._add_var(0.0, float(vspec.owned_fleet_count), "I")

        # 3. Commodity flow variables for all 40 active OD pairs
        cargo_vtype = "I" if self.opt_cfg.integer_cargo_flows else "C"
        ts_set = set(self.dataset.transshipment_ports)

        for od in self.dataset.od_pairs:
            o, d = od
            q_max = self.demand[od]
            self.x_idx[od] = self._add_var(0.0, q_max, cargo_vtype)

            # Transshipment variables t^\omega_p for p in P_TS \ {o, d}
            for p in self.dataset.transshipment_ports:
                if p not in (o, d):
                    self.t_idx[(od, p)] = self._add_var(0.0, q_max, cargo_vtype)

            # Directed half-route leg flows z, boarding b, alighting a
            for rcode, route in self.dataset.routes.items():
                if not self.modes_by_route[rcode]:
                    continue
                for direction, seq, legs in (
                    ("out", route.outbound_sequence, route.outbound_legs),
                    ("ret", tuple(reversed(route.outbound_sequence)), route.return_legs),
                ):
                    for u, w in legs:
                        self.z_idx[(od, rcode, direction, u, w)] = self._add_var(0.0, q_max, cargo_vtype)
                    # Boarding allowed at ports except final port of half-route, only if p==o or (p in P_TS and p!=d)
                    for p in seq[:-1]:
                        if p == o or (p in ts_set and p != d):
                            self.b_idx[(od, rcode, direction, p)] = self._add_var(0.0, q_max, cargo_vtype)
                    # Alighting allowed at ports except first port of half-route, only if p==d or (p in P_TS and p!=o)
                    for p in seq[1:]:
                        if p == d or (p in ts_set and p != o):
                            self.a_idx[(od, rcode, direction, p)] = self._add_var(0.0, q_max, cargo_vtype)

        # 4. Aggregate accounting variables (exact linear definitions)
        self.c_total_idx = self._add_var(0.0, inf, "C")
        self.q_annual_idx = self._add_var(0.0, inf, "C")
        self.rev_annual_idx = self._add_var(0.0, inf, "C")
        self.co2_annual_idx = self._add_var(0.0, inf, "C")
        self.direct_teu_km_idx = self._add_var(0.0, inf, "C")
        self.tot_load_nm_idx = self._add_var(0.0, inf, "C")
        self.tot_cap_nm_idx = self._add_var(0.0, inf, "C")
        self.ret_load_nm_idx = self._add_var(0.0, inf, "C")
        self.ret_cap_nm_idx = self._add_var(0.0, inf, "C")

    def _build_constraints(self) -> None:
        inf = highspy.kHighsInf
        p = self.params
        weeks = p.operating_weeks_per_year
        days = p.operating_days_per_year
        ts_set = set(self.dataset.transshipment_ports)

        # (C1) At most one operating mode per candidate route
        for rcode in self.dataset.routes:
            m_indices = self.modes_by_route[rcode]
            if m_indices:
                self._add_row({self.y_idx[i]: 1.0 for i in m_indices}, -inf, 1.0)

        # (C2) Fleet composition conservation & requirement linking per vessel type
        for k, vspec in self.dataset.vessels.items():
            # n_own[k] + n_lay[k] == owned_fleet_count
            self._add_row(
                {self.n_own_idx[k]: 1.0, self.n_lay_idx[k]: 1.0},
                float(vspec.owned_fleet_count),
                float(vspec.owned_fleet_count),
            )
            # n_own[k] + n_cht[k] - sum_{m: k(m)=k} N_{r,m} y_m == 0
            coeffs = {self.n_own_idx[k]: 1.0, self.n_cht_idx[k]: 1.0}
            for m_idx, m in enumerate(self.modes):
                if m.vessel_type == k:
                    coeffs[self.y_idx[m_idx]] = -float(m.vessels_required)
            self._add_row(coeffs, 0.0, 0.0)

        # (C3) Multi-commodity half-route flow conservation
        for od in self.dataset.od_pairs:
            o, d = od
            for rcode, route in self.dataset.routes.items():
                if not self.modes_by_route[rcode]:
                    continue
                for direction, seq in (
                    ("out", route.outbound_sequence),
                    ("ret", tuple(reversed(route.outbound_sequence))),
                ):
                    for idx_p, port in enumerate(seq):
                        coeffs: dict[int, float] = {}
                        if idx_p > 0:
                            prev_p = seq[idx_p - 1]
                            coeffs[self.z_idx[(od, rcode, direction, prev_p, port)]] = 1.0
                        if idx_p < len(seq) - 1:
                            next_p = seq[idx_p + 1]
                            coeffs[self.z_idx[(od, rcode, direction, port, next_p)]] = -1.0
                        if (od, rcode, direction, port) in self.b_idx:
                            coeffs[self.b_idx[(od, rcode, direction, port)]] = 1.0
                        if (od, rcode, direction, port) in self.a_idx:
                            coeffs[self.a_idx[(od, rcode, direction, port)]] = -1.0
                        if coeffs:
                            self._add_row(coeffs, 0.0, 0.0)

            # (C4) Origin loading balance: sum b(o) - x_od == 0
            b_origin = {
                self.b_idx[(od, rcode, direction, o)]: 1.0
                for rcode in self.dataset.routes
                for direction in ("out", "ret")
                if (od, rcode, direction, o) in self.b_idx
            }
            b_origin[self.x_idx[od]] = -1.0
            self._add_row(b_origin, 0.0, 0.0)

            # (C5) Destination unloading balance: sum a(d) - x_od == 0
            a_dest = {
                self.a_idx[(od, rcode, direction, d)]: 1.0
                for rcode in self.dataset.routes
                for direction in ("out", "ret")
                if (od, rcode, direction, d) in self.a_idx
            }
            a_dest[self.x_idx[od]] = -1.0
            self._add_row(a_dest, 0.0, 0.0)

            # (C6) Transshipment hub conservation: sum a(tp) == t_od,tp and sum b(tp) == t_od,tp
            for tp in self.dataset.transshipment_ports:
                if tp in (o, d):
                    continue
                t_col = self.t_idx[(od, tp)]
                a_tp = {
                    self.a_idx[(od, rcode, direction, tp)]: 1.0
                    for rcode in self.dataset.routes
                    for direction in ("out", "ret")
                    if (od, rcode, direction, tp) in self.a_idx
                }
                a_tp[t_col] = -1.0
                self._add_row(a_tp, 0.0, 0.0)

                b_tp = {
                    self.b_idx[(od, rcode, direction, tp)]: 1.0
                    for rcode in self.dataset.routes
                    for direction in ("out", "ret")
                    if (od, rcode, direction, tp) in self.b_idx
                }
                b_tp[t_col] = -1.0
                self._add_row(b_tp, 0.0, 0.0)

                # Optional: forbid unloading from route r and re-boarding the SAME route r at hub tp
                if self.opt_cfg.forbid_same_route_transfer:
                    for rcode in self.dataset.routes:
                        if tp not in self.dataset.routes[rcode].outbound_sequence:
                            continue
                        same_r: dict[int, float] = {t_col: -1.0}
                        has_any = False
                        for direction in ("out", "ret"):
                            if (od, rcode, direction, tp) in self.a_idx:
                                same_r[self.a_idx[(od, rcode, direction, tp)]] = 1.0
                                has_any = True
                            if (od, rcode, direction, tp) in self.b_idx:
                                same_r[self.b_idx[(od, rcode, direction, tp)]] = 1.0
                                has_any = True
                        if has_any:
                            self._add_row(same_r, -inf, 0.0)

        # (C7) Leg capacity constraints (95% effective slot cap) & route activation coupling
        for rcode, route in self.dataset.routes.items():
            m_indices = self.modes_by_route[rcode]
            if not m_indices:
                continue
            for direction, legs in (("out", route.outbound_legs), ("ret", route.return_legs)):
                for u, w in legs:
                    coeffs = {
                        self.z_idx[(od, rcode, direction, u, w)]: 1.0
                        for od in self.dataset.od_pairs
                    }
                    for m_idx in m_indices:
                        coeffs[self.y_idx[m_idx]] = -self.modes[m_idx].effective_leg_capacity_teu
                    self._add_row(coeffs, -inf, 0.0)

        # (C8) Transshipment yard limits at TSM (110), BNR (140), KRT (70)
        for tp in self.dataset.transshipment_ports:
            yard_lim = self.dataset.effective_yard_limit(tp, self.sim_cfg)
            coeffs = {
                self.t_idx[(od, tp)]: 1.0
                for od in self.dataset.od_pairs
                if (od, tp) in self.t_idx
            }
            self._add_row(coeffs, -inf, yard_lim)

        # (C9) Accounting identities: C_total, Q_annual, Rev_annual
        # C_total - [Fleet + Fuel + PortCalls + Handling + Transshipment] == 0
        c_coeffs: dict[int, float] = {self.c_total_idx: 1.0}
        for k, vspec in self.dataset.vessels.items():
            c_coeffs[self.n_own_idx[k]] = -days * vspec.owned_fixed_cost_idr_m_per_day
            c_coeffs[self.n_cht_idx[k]] = -days * vspec.charter_cost_idr_m_per_day
            c_coeffs[self.n_lay_idx[k]] = (
                -days * p.layup_cost_fraction * vspec.owned_fixed_cost_idr_m_per_day
            )
        for m_idx, m in enumerate(self.modes):
            c_coeffs[self.y_idx[m_idx]] = -(m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m)
        for od in self.dataset.od_pairs:
            o, d = od
            h_od = self.dataset.ports[o].handling_cost_idr_m + self.dataset.ports[d].handling_cost_idr_m
            c_coeffs[self.x_idx[od]] = -weeks * h_od
        for (od, tp), t_col in self.t_idx.items():
            ts_unit = 2.0 * self.dataset.ports[tp].handling_cost_idr_m + p.transshipment_surcharge_idr_m
            c_coeffs[t_col] = -weeks * ts_unit
        self._add_row(c_coeffs, 0.0, 0.0)

        # Q_annual - 52 * sum x_od == 0
        q_coeffs = {self.q_annual_idx: 1.0}
        for od in self.dataset.od_pairs:
            q_coeffs[self.x_idx[od]] = -float(weeks)
        self._add_row(q_coeffs, 0.0, 0.0)

        # Rev_annual - 52 * sum tariff_od * x_od == 0
        rev_coeffs = {self.rev_annual_idx: 1.0}
        for od in self.dataset.od_pairs:
            rev_coeffs[self.x_idx[od]] = -float(weeks) * self.dataset.tariff_idr_m[od]
        self._add_row(rev_coeffs, 0.0, 0.0)

        # CO2_annual - sum E_m * y_m == 0
        co2_def = {self.co2_annual_idx: 1.0}
        for m_idx, m in enumerate(self.modes):
            co2_def[self.y_idx[m_idx]] = -m.annual_co2_ton
        self._add_row(co2_def, 0.0, 0.0)

        # Direct_TEU_km - weeks * nm_to_km * sum d_od * x_od == 0
        dtkm_def = {self.direct_teu_km_idx: 1.0}
        for od in self.dataset.od_pairs:
            dtkm_def[self.x_idx[od]] = -float(weeks) * p.nm_to_km_conversion * float(self.dataset.distance_nm[od])
        self._add_row(dtkm_def, 0.0, 0.0)

        # Tot_load_nm - sum_{all legs} d_uw * z == 0
        tload_def = {self.tot_load_nm_idx: 1.0}
        rload_def = {self.ret_load_nm_idx: 1.0}
        for (od, rcode, direction, u, w), z_col in self.z_idx.items():
            d_uw = float(self.dataset.distance_nm[(u, w)])
            tload_def[z_col] = -d_uw
            if direction == "ret":
                rload_def[z_col] = -d_uw
        self._add_row(tload_def, 0.0, 0.0)
        self._add_row(rload_def, 0.0, 0.0)

        # Tot_cap_nm & Ret_cap_nm exact linear definitions
        tcap_def = {self.tot_cap_nm_idx: 1.0}
        rcap_def = {self.ret_cap_nm_idx: 1.0}
        for m_idx, m in enumerate(self.modes):
            tcap_def[self.y_idx[m_idx]] = -m.weekly_nominal_slot_nm_round_trip
            rcap_def[self.y_idx[m_idx]] = -m.weekly_nominal_slot_nm_one_way
        self._add_row(tcap_def, 0.0, 0.0)
        self._add_row(rcap_def, 0.0, 0.0)

        # (C10) Service standards (Bagian D.9)
        if self.sim_cfg.enforce_service_standards:
            # Minimum weekly port calls (KPI 8)
            for port_code in self.dataset.port_order:
                min_calls = float(self.dataset.ports[port_code].min_calls_per_week)
                call_coeffs = {
                    self.y_idx[m_idx]: float(m.weekly_calls_by_port[port_code])
                    for m_idx, m in enumerate(self.modes)
                    if port_code in m.weekly_calls_by_port
                }
                self._add_row(call_coeffs, min_calls, inf)

            # Per-port demand fulfillment (>=95% for 3TP, >=90% for other ports)
            for port_code in self.dataset.port_order:
                pspec = self.dataset.ports[port_code]
                rel_ods = [od for od in self.dataset.od_pairs if od[0] == port_code or od[1] == port_code]
                tot_port_dem = sum(self.demand[od] for od in rel_ods)
                min_port_teu = (pspec.min_demand_fulfillment_pct / 100.0) * tot_port_dem
                self._add_row({self.x_idx[od]: 1.0 for od in rel_ods}, min_port_teu, inf)

        # (C11) Eight Mandatory KPI Targets (Tabel C.1)
        if self.sim_cfg.enforce_kpi_targets:
            tgt = self.dataset.kpi_targets

            # KPI 1: Cost per TEU <= 12.2 Rp juta/TEU  <=>  C_total - 12.2 * Q_annual <= 0
            self._add_row(
                {self.c_total_idx: 1.0, self.q_annual_idx: -tgt.max_cost_per_teu_idr_m},
                -inf,
                0.0,
            )

            # KPI 2: Total Annual Operating Cost <= 489,000 Rp juta
            self._add_row({self.c_total_idx: 1.0}, -inf, tgt.max_annual_cost_idr_m)

            # KPI 3: Total Slot Utilization >= 38% (linearized exact form)
            u_tot: dict[int, float] = {}
            for (od, rcode, direction, u, w), z_col in self.z_idx.items():
                u_tot[z_col] = float(self.dataset.distance_nm[(u, w)])
            for m_idx, m in enumerate(self.modes):
                u_tot[self.y_idx[m_idx]] = -tgt.min_total_slot_util * m.weekly_nominal_slot_nm_round_trip
            self._add_row(u_tot, 0.0, inf)

            # KPI 4: Return Slot Utilization >= 18% (linearized exact form)
            u_ret: dict[int, float] = {}
            for (od, rcode, direction, u, w), z_col in self.z_idx.items():
                if direction == "ret":
                    u_ret[z_col] = float(self.dataset.distance_nm[(u, w)])
            for m_idx, m in enumerate(self.modes):
                u_ret[self.y_idx[m_idx]] = -tgt.min_return_slot_util * m.weekly_nominal_slot_nm_one_way
            self._add_row(u_ret, 0.0, inf)

            # KPI 5: Total Network Demand Fulfillment >= 95%
            tot_dem = sum(self.demand.values())
            self._add_row(
                {self.x_idx[od]: 1.0 for od in self.dataset.od_pairs},
                tgt.min_total_demand_fulfillment * tot_dem,
                inf,
            )

            # KPI 6: Annual CO2 Emissions <= 42,200 ton/year
            co2_coeffs = {self.y_idx[m_idx]: m.annual_co2_ton for m_idx, m in enumerate(self.modes)}
            self._add_row(co2_coeffs, -inf, tgt.max_annual_co2_ton)

            # KPI 7: Emission Intensity <= 0.50 kg CO2 / TEU-km (linearized exact form)
            # 1000 * sum E_m y_m - 0.50 * 52 * 1.852 * sum d_direct_od * x_od <= 0
            ei_coeffs: dict[int, float] = {
                self.y_idx[m_idx]: 1000.0 * m.annual_co2_ton for m_idx, m in enumerate(self.modes)
            }
            scale = tgt.max_emission_intensity_kg_per_teu_km * weeks * p.nm_to_km_conversion
            for od in self.dataset.od_pairs:
                ei_coeffs[self.x_idx[od]] = -scale * self.dataset.distance_nm[od]
            self._add_row(ei_coeffs, -inf, 0.0)

    @property
    def dimensions(self) -> ModelDimensions:
        return ModelDimensions(
            num_binary_vars=self._num_binary,
            num_integer_vars=self._num_integer,
            num_continuous_vars=self._num_continuous,
            num_total_vars=self._num_vars,
            num_constraints=self._num_rows,
            num_nonzeros=self._num_nz,
        )

    def set_time_limit(self, seconds: float) -> None:
        """Update HiGHS per-solve time limit dynamically (for bounded Top-N budgets)."""
        self.h.setOptionValue("time_limit", max(0.05, float(seconds)))

    def set_mip_rel_gap(self, mip_rel_gap: float) -> None:
        """Update HiGHS relative MIP gap tolerance dynamically."""
        self.h.setOptionValue("mip_rel_gap", max(0.0, float(mip_rel_gap)))

    def set_linear_objective(self, coeffs: dict[int, float], sense: str = "min") -> None:
        """Reset all objective coefficients and set specified linear objective."""
        for col in range(self._num_vars):
            self.h.changeColCost(col, 0.0)
        for col, val in coeffs.items():
            self.h.changeColCost(col, float(val))
        obj_sense = (
            highspy.ObjSense.kMinimize if sense == "min" else highspy.ObjSense.kMaximize
        )
        self.h.changeObjectiveSense(obj_sense)

    def add_no_good_cut(self, active_mode_indices: set[int]) -> int:
        """
        Exclude a specific route-mode configuration y* from the feasible set:
            sum_{i in A} y_i - sum_{i not in A} y_i <= |A| - 1
        Guarantees any new solution differs in route activation, vessel type, speed, or frequency.
        """
        coeffs = {
            self.y_idx[i]: (1.0 if i in active_mode_indices else -1.0)
            for i in range(len(self.modes))
        }
        return self._add_row(coeffs, -highspy.kHighsInf, float(len(active_mode_indices) - 1))

    def add_route_set_exclusion_cut(self, active_route_codes: set[str]) -> int:
        """
        Exclude an entire active route-set topology (regardless of vessel/speed/frequency)
        to discover structurally distinct network architectures (e.g., R1+R2+R3+R4 vs R2+R4+R7+R8).
        """
        coeffs: dict[int, float] = {}
        for rcode, m_indices in self.modes_by_route.items():
            w = 1.0 if rcode in active_route_codes else -1.0
            for i in m_indices:
                coeffs[self.y_idx[i]] = w
        return self._add_row(coeffs, -highspy.kHighsInf, float(len(active_route_codes) - 1))

    def solve(self) -> tuple[SubproblemSolveStats, Optional[list[float]]]:
        """Run HiGHS on the current MILP and return exact status, gap, timing, and solution vector."""
        import time

        with _HIGHS_SOLVE_LOCK:
            req_threads = int(self.opt_cfg.threads) if self.opt_cfg.threads > 0 else 0
            if (
                req_threads > 0
                and hasattr(highspy.Highs, "getThreadSchedulerNumThreads")
                and hasattr(highspy.Highs, "resetGlobalScheduler")
            ):
                active_threads = int(highspy.Highs.getThreadSchedulerNumThreads())
                if active_threads > 0 and active_threads != req_threads:
                    highspy.Highs.resetGlobalScheduler(True)

            t0 = time.perf_counter()
            self.h.run()
            elapsed = time.perf_counter() - t0
            status = self.h.getModelStatus()
            info = self.h.getInfo()
            status_str = self.h.modelStatusToString(status)

            has_primal = info.primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible
            proven_opt = status == highspy.HighsModelStatus.kOptimal
            sol_values = list(self.h.getSolution().col_value) if has_primal else None

        stats = SubproblemSolveStats(
            model_status=status_str,
            feasible=has_primal,
            proven_optimal=proven_opt,
            objective_value=float(info.objective_function_value) if has_primal else None,
            dual_bound=float(info.mip_dual_bound) if has_primal else None,
            mip_gap=float(info.mip_gap) if has_primal else None,
            solve_time_sec=elapsed,
            simplex_iterations=int(info.simplex_iteration_count),
            mip_nodes=int(info.mip_node_count),
        )
        return stats, sol_values

    def extract_solution(
        self,
        sol_values: list[float],
        optimality_status: str = "feasible_incumbent",
    ) -> tuple[set[int], NetworkEvaluation, dict]:
        """
        Decode primal solution into RouteModes, OD flows, leg loads, and hub transshipments,
        then independently evaluate via kpi_calculator (zero solver-evaluator drift).
        """
        active_indices: set[int] = set()
        active_modes: list[RouteMode] = []
        for m_idx, m in enumerate(self.modes):
            if sol_values[self.y_idx[m_idx]] > 0.5:
                active_indices.add(m_idx)
                active_modes.append(m)

        od_shipped = {
            od: max(0.0, float(sol_values[self.x_idx[od]])) for od in self.dataset.od_pairs
        }

        leg_loads: dict[tuple[str, str, str, str], float] = defaultdict(float)
        commodity_leg_flows: dict[tuple[str, str], dict[tuple[str, str, str, str], float]] = defaultdict(dict)
        for (od, rcode, direction, u, w), col in self.z_idx.items():
            val = float(sol_values[col])
            if val > 1e-7:
                leg_key = (rcode, direction, u, w)
                leg_loads[leg_key] += val
                commodity_leg_flows[od][leg_key] = val

        ts_by_port: dict[str, float] = defaultdict(float)
        ts_by_od_port: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        for (od, tp), col in self.t_idx.items():
            val = float(sol_values[col])
            if val > 1e-7:
                ts_by_port[tp] += val
                ts_by_od_port[od][tp] = val

        evaluation = evaluate_network_solution(
            dataset=self.dataset,
            active_modes=active_modes,
            od_shipped=od_shipped,
            leg_loads=dict(leg_loads),
            transship_by_port=dict(ts_by_port),
            sim_cfg=self.sim_cfg,
            optimality_status=optimality_status,
        )

        # Verify consistency between MILP accounting variables and independent evaluator
        c_milp = float(sol_values[self.c_total_idx])
        q_milp = float(sol_values[self.q_annual_idx])
        rev_milp = float(sol_values[self.rev_annual_idx])
        diagnostics = {
            "milp_vs_eval_cost_diff_idr_m": abs(c_milp - evaluation.annual_total_cost_idr_m),
            "milp_vs_eval_q_diff_teu": abs(q_milp - evaluation.annual_shipped_teu),
            "milp_vs_eval_rev_diff_idr_m": abs(rev_milp - evaluation.annual_revenue_idr_m),
            "commodity_leg_flows": dict(commodity_leg_flows),
            "transshipment_by_od_port": dict(ts_by_od_port),
        }
        return active_indices, evaluation, diagnostics
