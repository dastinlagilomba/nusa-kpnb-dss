"""KPI calculator and structured Feasibility Diagnostics engine (Appendix 2 #10–#16 & Tabel C.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from kpnb.config import SimulationConfig
from kpnb.cost_calculator import calculate_cost_revenue_breakdown
from kpnb.data_loader import KPNBDataset
from kpnb.emissions_calculator import calculate_annual_direct_teu_km, calculate_emission_intensity
from kpnb.route_generator import RouteMode
from kpnb.vessel_calculator import FleetSummary, allocate_fleet


@dataclass(frozen=True)
class ConstraintDiagnostic:
    """Structured diagnostic record for any violated operational constraint or KPI target."""

    category: str             # "operational" or "kpi"
    constraint_id: str        # e.g., "OPS_PORT_CALLS_TKU", "KPI_1_COST_PER_TEU"
    name: str
    unit: str
    actual_value: float
    required_limit: float
    operator: str             # "<=", ">=", "=="
    deviation: float          # Positive magnitude of violation (how far outside the bound)
    associated_parameter: str # Which decision/configuration parameter drives this violation
    explanation: str


@dataclass(frozen=True)
class FeasibilityDiagnostics:
    """Explicit separation of Operational Feasibility, KPI Compliance, and Solver Optimality."""

    operationally_feasible: bool
    kpi_compliant: bool
    optimality_status: str    # "proven_optimal" | "feasible_incumbent" | "manual_simulation" | "infeasible"
    operational_violations: tuple[ConstraintDiagnostic, ...]
    kpi_violations: tuple[ConstraintDiagnostic, ...]

    @property
    def all_violations(self) -> tuple[ConstraintDiagnostic, ...]:
        return self.operational_violations + self.kpi_violations


@dataclass(frozen=True)
class PortPerformance:
    port_code: str
    is_3tp: bool
    demand_in_teu_wk: float
    demand_out_teu_wk: float
    served_in_teu_wk: float
    served_out_teu_wk: float
    fulfillment_pct: float
    min_fulfillment_pct: float
    fulfillment_compliant: bool
    calls_per_week: int
    min_calls_per_week: int
    calls_compliant: bool
    transship_teu_wk: float
    transship_limit_teu_wk: Optional[float]
    transship_compliant: bool


@dataclass(frozen=True)
class LegUtilization:
    route_code: str
    direction: str  # "out" or "ret"
    from_port: str
    to_port: str
    distance_nm: int
    load_teu_wk: float
    nominal_capacity_teu_wk: float
    effective_capacity_teu_wk: float
    nominal_util_pct: float
    capacity_compliant: bool


@dataclass(frozen=True)
class NetworkEvaluation:
    """Complete independent evaluation of a KPNB network & cargo flow solution."""

    active_modes: tuple[RouteMode, ...]
    fleet: FleetSummary

    # Financial (Rp million/year)
    annual_revenue_idr_m: float
    annual_fleet_cost_idr_m: float
    annual_fuel_cost_idr_m: float
    annual_port_call_cost_idr_m: float
    annual_od_handling_cost_idr_m: float
    annual_transshipment_cost_idr_m: float
    annual_handling_and_ts_cost_idr_m: float
    annual_total_cost_idr_m: float
    annual_contribution_idr_m: float

    # Volume & Utilization
    weekly_demand_teu: float
    weekly_shipped_teu: float
    annual_shipped_teu: float
    total_demand_fulfillment_pct: float
    total_slot_util_pct: float
    outbound_slot_util_pct: float
    return_slot_util_pct: float

    # Fuel & Emissions
    annual_fuel_ton: float
    annual_co2_ton: float
    annual_direct_teu_km: float
    emission_intensity_kg_per_teu_km: float

    # Primary KPI
    cost_per_teu_idr_m: float

    # Detailed breakdowns
    port_performance: dict[str, PortPerformance]
    leg_utilizations: tuple[LegUtilization, ...]
    od_shipped: dict[tuple[str, str], float]
    transship_by_port: dict[str, float]

    # Compliance flags & diagnostics
    port_call_violations: tuple[str, ...]
    transit_time_violations: tuple[str, ...]
    total_kpi8_violations: int
    kpi_pass: dict[str, bool]
    all_kpis_pass: bool
    all_operational_constraints_pass: bool
    diagnostics: FeasibilityDiagnostics
    constraint_violations: tuple[str, ...] = field(default_factory=tuple)

    @property
    def operating_margin_pct(self) -> float:
        """Operating Margin (%) = 100 * (Annual Revenue - Annual Operating Cost) / Annual Revenue."""
        if self.annual_revenue_idr_m <= 1e-9:
            return float("-inf")
        return 100.0 * self.annual_contribution_idr_m / self.annual_revenue_idr_m

    @property
    def feasibility_category(self) -> str:
        """Three-tier operational/KPI feasibility classification."""
        if not self.all_operational_constraints_pass:
            return "Operationally Infeasible"
        if self.all_kpis_pass:
            return "KPI-Compliant"
        return "Operationally Feasible (KPI-Noncompliant)"


def evaluate_network_solution(
    dataset: KPNBDataset,
    active_modes: list[RouteMode],
    od_shipped: dict[tuple[str, str], float],
    leg_loads: dict[tuple[str, str, str, str], float],
    transship_by_port: dict[str, float],
    sim_cfg: SimulationConfig = SimulationConfig(),
    fleet_override: Optional[FleetSummary] = None,
    optimality_status: str = "manual_simulation",
    tol: float = 1e-5,
) -> NetworkEvaluation:
    """
    Single shared calculation & diagnostic engine used by BOTH the MILP optimizer
    and the manual simulator. Recomputes every financial, emissions, utilization,
    and KPI metric strictly from Appendix 2 formulas.
    """
    params = dataset.effective_params(sim_cfg)
    demand = dataset.get_effective_demand(sim_cfg)
    targets = dataset.kpi_targets
    max_transit = dataset.effective_max_transit_days(sim_cfg)
    weeks = params.operating_weeks_per_year

    # Fleet allocation (auto owned-first unless explicit FleetSummary supplied by manual sim)
    if fleet_override is not None:
        fleet = fleet_override
    else:
        route_reqs = [(m.route_code, m.vessel_type, m.vessels_required) for m in active_modes]
        fleet = allocate_fleet(dataset, route_reqs, sim_cfg)

    # Financials (cost_calculator)
    fin = calculate_cost_revenue_breakdown(
        dataset=dataset,
        active_modes=active_modes,
        fleet=fleet,
        od_shipped=od_shipped,
        transship_by_port=transship_by_port,
        sim_cfg=sim_cfg,
    )

    # Fuel & Emissions (emissions_calculator)
    annual_fuel_ton = sum(m.annual_fuel_ton for m in active_modes)
    annual_co2_ton = sum(m.annual_co2_ton for m in active_modes)
    annual_direct_teu_km = calculate_annual_direct_teu_km(dataset, od_shipped, sim_cfg)
    emission_intensity = calculate_emission_intensity(annual_co2_ton, annual_direct_teu_km)

    # Volume & Demand Fulfillment
    weekly_demand = sum(demand.values())
    weekly_shipped = sum(od_shipped.get(od, 0.0) for od in dataset.od_pairs)
    annual_shipped = weekly_shipped * weeks
    total_fulfillment_pct = 100.0 * weekly_shipped / weekly_demand if weekly_demand > 0 else 0.0

    ops_diags: list[ConstraintDiagnostic] = []
    kpi_diags: list[ConstraintDiagnostic] = []

    # --- 1. Operational Constraints Audit ---
    # 1a. Duplicate route activation check
    seen_routes: set[str] = set()
    for m in active_modes:
        if m.route_code in seen_routes:
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_DUPLICATE_ROUTE_{m.route_code}",
                    name=f"Single configuration per route ({m.route_code})",
                    unit="modes/route",
                    actual_value=2.0,
                    required_limit=1.0,
                    operator="<=",
                    deviation=1.0,
                    associated_parameter=f"active_routes[{m.route_code}]",
                    explanation=f"Route {m.route_code} is activated more than once; each route may use only one vessel type, speed, and frequency.",
                )
            )
        seen_routes.add(m.route_code)

    # 1b. Fleet availability, owned limit, charter limit, and route vessel shortage checks
    for k, fb in fleet.by_type.items():
        if fb.owned_used > fb.owned_available:
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_OWNED_LIMIT_{k}",
                    name=f"Owned vessel availability (Type {k})",
                    unit="vessels",
                    actual_value=float(fb.owned_used),
                    required_limit=float(fb.owned_available),
                    operator="<=",
                    deviation=float(fb.owned_used - fb.owned_available),
                    associated_parameter=f"fleet_assignment[owned][{k}]",
                    explanation=f"Assigned {fb.owned_used} owned Type {k} vessels, exceeding KPNB's owned fleet of {fb.owned_available}.",
                )
            )
        if fb.chartered > fb.max_charter:
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_CHARTER_LIMIT_{k}",
                    name=f"Maximum charter limit (Type {k})",
                    unit="vessels",
                    actual_value=float(fb.chartered),
                    required_limit=float(fb.max_charter),
                    operator="<=",
                    deviation=float(fb.chartered - fb.max_charter),
                    associated_parameter=f"vessel_type={k} / route frequencies & speeds",
                    explanation=f"Requires {fb.chartered} chartered Type {k} vessels (total needed {fb.required}), exceeding charter market cap of {fb.max_charter}.",
                )
            )
        if fb.owned_used + fb.chartered < fb.required:
            shortage = fb.required - (fb.owned_used + fb.chartered)
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_FLEET_SHORTAGE_{k}",
                    name=f"Assigned fleet coverage (Type {k})",
                    unit="vessels",
                    actual_value=float(fb.owned_used + fb.chartered),
                    required_limit=float(fb.required),
                    operator=">=",
                    deviation=float(shortage),
                    associated_parameter=f"fleet_assignment[{k}]",
                    explanation=f"Assigned {fb.owned_used + fb.chartered} Type {k} vessels, short by {shortage} vessels required to maintain route schedules.",
                )
            )

    # 1c. One-way transit time per active route (Appendix 2 #4)
    transit_violations: list[str] = []
    for m in active_modes:
        if m.one_way_transit_days > max_transit + tol:
            transit_violations.append(m.route_code)
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_TRANSIT_{m.route_code}",
                    name=f"Max one-way transit time ({m.route_code})",
                    unit="days",
                    actual_value=m.one_way_transit_days,
                    required_limit=max_transit,
                    operator="<=",
                    deviation=m.one_way_transit_days - max_transit,
                    associated_parameter=f"{m.route_code}: vessel={m.vessel_type}, speed={m.speed_kn} kn",
                    explanation=(
                        f"Route {m.route_code} ({m.vessel_type} @ {m.speed_kn} kn) has one-way transit time "
                        f"{m.one_way_transit_days:.2f} d > {max_transit:.1f} d limit. Increase sailing speed or use a faster/smaller vessel class."
                    ),
                )
            )

    # 1d. Leg capacities (95% effective slot cap) & Slot Utilization (Appendix 2 #10 & #13)
    out_teu_nm = 0.0
    ret_teu_nm = 0.0
    out_cap_nm = 0.0
    ret_cap_nm = 0.0
    leg_utils: list[LegUtilization] = []

    for m in active_modes:
        route = dataset.routes[m.route_code]
        for direction, legs in (("out", route.outbound_legs), ("ret", route.return_legs)):
            for u, w in legs:
                d_nm = dataset.distance_nm[(u, w)]
                ld = leg_loads.get((m.route_code, direction, u, w), 0.0)
                cap_ok = ld <= m.effective_leg_capacity_teu + tol
                if not cap_ok:
                    ops_diags.append(
                        ConstraintDiagnostic(
                            category="operational",
                            constraint_id=f"OPS_LEG_CAP_{m.route_code}_{direction}_{u}_{w}",
                            name=f"Leg capacity {m.route_code} ({direction}) {u}->{w}",
                            unit="TEU/week",
                            actual_value=ld,
                            required_limit=m.effective_leg_capacity_teu,
                            operator="<=",
                            deviation=ld - m.effective_leg_capacity_teu,
                            associated_parameter=f"{m.route_code}: vessel={m.vessel_type}, freq={m.frequency_per_week}/wk, cargo_flow",
                            explanation=(
                                f"Leg {u}->{w} on {m.route_code} ({direction}) carries {ld:.2f} TEU/wk, "
                                f"exceeding 95% effective slot limit ({m.effective_leg_capacity_teu:.1f} TEU/wk). "
                                f"Upgrade vessel size, raise frequency, or reroute cargo."
                            ),
                        )
                    )
                leg_utils.append(
                    LegUtilization(
                        route_code=m.route_code,
                        direction=direction,
                        from_port=u,
                        to_port=w,
                        distance_nm=d_nm,
                        load_teu_wk=ld,
                        nominal_capacity_teu_wk=m.nominal_leg_capacity_teu,
                        effective_capacity_teu_wk=m.effective_leg_capacity_teu,
                        nominal_util_pct=100.0 * ld / m.nominal_leg_capacity_teu,
                        capacity_compliant=cap_ok,
                    )
                )
                if direction == "out":
                    out_teu_nm += ld * d_nm
                    out_cap_nm += m.nominal_leg_capacity_teu * d_nm
                else:
                    ret_teu_nm += ld * d_nm
                    ret_cap_nm += m.nominal_leg_capacity_teu * d_nm

    out_util_pct = 100.0 * out_teu_nm / out_cap_nm if out_cap_nm > 0 else 0.0
    ret_util_pct = 100.0 * ret_teu_nm / ret_cap_nm if ret_cap_nm > 0 else 0.0
    tot_util_pct = (
        100.0 * (out_teu_nm + ret_teu_nm) / (out_cap_nm + ret_cap_nm)
        if (out_cap_nm + ret_cap_nm) > 0
        else 0.0
    )

    # 1e. Port-level call frequency, demand fulfillment, and transshipment yard capacity
    port_perf: dict[str, PortPerformance] = {}
    port_call_violations: list[str] = []
    all_port_ful_ok = True

    for p in dataset.port_order:
        pspec = dataset.ports[p]
        d_out = sum(demand[(o, d)] for o, d in dataset.od_pairs if o == p)
        d_in = sum(demand[(o, d)] for o, d in dataset.od_pairs if d == p)
        s_out = sum(od_shipped.get((o, d), 0.0) for o, d in dataset.od_pairs if o == p)
        s_in = sum(od_shipped.get((o, d), 0.0) for o, d in dataset.od_pairs if d == p)
        ful_pct = 100.0 * (s_out + s_in) / (d_out + d_in) if (d_out + d_in) > 0 else 100.0
        ful_ok = ful_pct + 1e-4 >= pspec.min_demand_fulfillment_pct
        if not ful_ok:
            all_port_ful_ok = False
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_PORT_FULFILLMENT_{p}",
                    name=f"Minimum demand fulfillment at {p}" + (" (3TP)" if pspec.is_3tp else ""),
                    unit="%",
                    actual_value=ful_pct,
                    required_limit=pspec.min_demand_fulfillment_pct,
                    operator=">=",
                    deviation=pspec.min_demand_fulfillment_pct - ful_pct,
                    associated_parameter=f"port={p} route coverage & cargo allocation",
                    explanation=(
                        f"Port {p} fulfills {ful_pct:.2f}% ({s_out + s_in:.1f}/{d_out + d_in:.0f} TEU/wk) "
                        f"below its {'3TP ' if pspec.is_3tp else ''}minimum of {pspec.min_demand_fulfillment_pct:.0f}%."
                    ),
                )
            )

        calls = sum(m.weekly_calls_by_port.get(p, 0) for m in active_modes)
        calls_ok = calls >= pspec.min_calls_per_week
        if not calls_ok:
            port_call_violations.append(p)
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_PORT_CALLS_{p}",
                    name=f"Minimum weekly port calls at {p}",
                    unit="calls/week",
                    actual_value=float(calls),
                    required_limit=float(pspec.min_calls_per_week),
                    operator=">=",
                    deviation=float(pspec.min_calls_per_week - calls),
                    associated_parameter=f"active_routes serving {p} & frequencies",
                    explanation=(
                        f"Port {p} receives {calls} calls/wk, below the required minimum of {pspec.min_calls_per_week} calls/wk. "
                        f"Activate an additional route calling at {p} or increase route frequency to 2x/wk."
                    ),
                )
            )

        ts_vol = transship_by_port.get(p, 0.0)
        ts_lim = dataset.effective_yard_limit(p, sim_cfg) if pspec.transshipment_allowed else 0.0
        ts_ok = (ts_vol <= ts_lim + tol) if pspec.transshipment_allowed else (ts_vol <= tol)
        if not ts_ok:
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_TRANSSHIP_YARD_{p}",
                    name=f"Transshipment yard capacity at {p}",
                    unit="TEU/week",
                    actual_value=ts_vol,
                    required_limit=ts_lim,
                    operator="<=",
                    deviation=ts_vol - ts_lim,
                    associated_parameter=f"transshipment[{p}] / hub-spoke routing",
                    explanation=(
                        f"Port {p} transships {ts_vol:.2f} TEU/wk vs permitted limit {ts_lim:.1f} TEU/wk. "
                        f"{'Transshipment is prohibited at this port.' if not pspec.transshipment_allowed else 'Shift cargo to direct routes or alternate hubs (TSM/BNR/KRT).'}"
                    ),
                )
            )

        port_perf[p] = PortPerformance(
            port_code=p,
            is_3tp=pspec.is_3tp,
            demand_in_teu_wk=d_in,
            demand_out_teu_wk=d_out,
            served_in_teu_wk=s_in,
            served_out_teu_wk=s_out,
            fulfillment_pct=ful_pct,
            min_fulfillment_pct=pspec.min_demand_fulfillment_pct,
            fulfillment_compliant=ful_ok,
            calls_per_week=calls,
            min_calls_per_week=pspec.min_calls_per_week,
            calls_compliant=calls_ok,
            transship_teu_wk=ts_vol,
            transship_limit_teu_wk=ts_lim if pspec.transshipment_allowed else None,
            transship_compliant=ts_ok,
        )

    # 1f. OD demand bounds
    for od in dataset.od_pairs:
        s = od_shipped.get(od, 0.0)
        if s < -tol or s > demand[od] + tol:
            ops_diags.append(
                ConstraintDiagnostic(
                    category="operational",
                    constraint_id=f"OPS_OD_BOUND_{od[0]}_{od[1]}",
                    name=f"OD cargo bound {od[0]}->{od[1]}",
                    unit="TEU/week",
                    actual_value=s,
                    required_limit=demand[od] if s > demand[od] else 0.0,
                    operator="<=" if s > demand[od] else ">=",
                    deviation=abs(s - (demand[od] if s > demand[od] else 0.0)),
                    associated_parameter=f"od_shipped[{od[0]}->{od[1]}]",
                    explanation=f"Allocated {s:.2f} TEU/wk on {od[0]}->{od[1]}, outside valid demand [0, {demand[od]:.1f}].",
                )
            )

    # --- 2. Eight Mandatory KPIs Audit (Tabel C.1) ---
    total_kpi8_violations = len(port_call_violations) + len(transit_violations)

    kpi_pass = {
        "KPI_1_cost_per_teu": fin.cost_per_teu_idr_m <= targets.max_cost_per_teu_idr_m + tol,
        "KPI_2_annual_cost": fin.annual_total_cost_idr_m <= targets.max_annual_cost_idr_m + 1e-2,
        "KPI_3_total_slot_util": tot_util_pct + 1e-4 >= 100.0 * targets.min_total_slot_util,
        "KPI_4_return_slot_util": ret_util_pct + 1e-4 >= 100.0 * targets.min_return_slot_util,
        "KPI_5_demand_fulfillment": (
            (total_fulfillment_pct + 1e-4 >= 100.0 * targets.min_total_demand_fulfillment)
            and all_port_ful_ok
        ),
        "KPI_6_co2_emissions": annual_co2_ton <= targets.max_annual_co2_ton + 1e-2,
        "KPI_7_emission_intensity": (
            emission_intensity <= targets.max_emission_intensity_kg_per_teu_km + tol
        ),
        "KPI_8_compliance": total_kpi8_violations == 0,
    }

    if not kpi_pass["KPI_1_cost_per_teu"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_1_COST_PER_TEU",
                name="KPI 1: Cost per transported TEU",
                unit="Rp juta/TEU",
                actual_value=fin.cost_per_teu_idr_m,
                required_limit=targets.max_cost_per_teu_idr_m,
                operator="<=",
                deviation=fin.cost_per_teu_idr_m - targets.max_cost_per_teu_idr_m,
                associated_parameter="fleet sizing, sailing speeds, and cargo volume dilution",
                explanation=f"Cost/TEU is Rp {fin.cost_per_teu_idr_m:.2f}M vs target <= Rp {targets.max_cost_per_teu_idr_m:.1f}M (+Rp {fin.cost_per_teu_idr_m - targets.max_cost_per_teu_idr_m:.2f}M/TEU).",
            )
        )
    if not kpi_pass["KPI_2_annual_cost"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_2_ANNUAL_COST",
                name="KPI 2: Total annual operating cost",
                unit="Rp miliar/year",
                actual_value=fin.annual_total_cost_idr_m / 1000.0,
                required_limit=targets.max_annual_cost_idr_m / 1000.0,
                operator="<=",
                deviation=(fin.annual_total_cost_idr_m - targets.max_annual_cost_idr_m) / 1000.0,
                associated_parameter="charter fleet count, vessel sizes, and sailing speeds",
                explanation=f"Annual operating cost is Rp {fin.annual_total_cost_idr_m/1000:.2f}B vs target <= Rp {targets.max_annual_cost_idr_m/1000:.1f}B.",
            )
        )
    if not kpi_pass["KPI_3_total_slot_util"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_3_TOTAL_SLOT_UTIL",
                name="KPI 3: Total laden slot utilization",
                unit="%",
                actual_value=tot_util_pct,
                required_limit=100.0 * targets.min_total_slot_util,
                operator=">=",
                deviation=100.0 * targets.min_total_slot_util - tot_util_pct,
                associated_parameter="vessel capacity vs route cargo demand (oversized vessels / excess frequency)",
                explanation=f"Total laden slot utilization is {tot_util_pct:.2f}% vs target >= {100.0 * targets.min_total_slot_util:.1f}%.",
            )
        )
    if not kpi_pass["KPI_4_return_slot_util"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_4_RETURN_SLOT_UTIL",
                name="KPI 4: Return-leg laden slot utilization",
                unit="%",
                actual_value=ret_util_pct,
                required_limit=100.0 * targets.min_return_slot_util,
                operator=">=",
                deviation=100.0 * targets.min_return_slot_util - ret_util_pct,
                associated_parameter="vessel capacity on low-return corridors (especially eastern long-haul legs)",
                explanation=f"Return-leg slot utilization is {ret_util_pct:.2f}% vs target >= {100.0 * targets.min_return_slot_util:.1f}%.",
            )
        )
    if not kpi_pass["KPI_5_demand_fulfillment"]:
        dev_tot = max(0.0, 100.0 * targets.min_total_demand_fulfillment - total_fulfillment_pct)
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_5_DEMAND_FULFILLMENT",
                name="KPI 5: Network & per-port demand fulfillment",
                unit="%",
                actual_value=total_fulfillment_pct,
                required_limit=100.0 * targets.min_total_demand_fulfillment,
                operator=">=",
                deviation=dev_tot,
                associated_parameter="route connectivity, leg capacity, and hub yard limits",
                explanation=(
                    f"Total fulfillment is {total_fulfillment_pct:.2f}% (target >= 95.0%); "
                    f"per-port standards compliant: {all_port_ful_ok}."
                ),
            )
        )
    if not kpi_pass["KPI_6_co2_emissions"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_6_CO2_EMISSIONS",
                name="KPI 6: Annual operational CO2 emissions",
                unit="ton CO2/year",
                actual_value=annual_co2_ton,
                required_limit=targets.max_annual_co2_ton,
                operator="<=",
                deviation=annual_co2_ton - targets.max_annual_co2_ton,
                associated_parameter="sailing speeds (v^2.6 fuel curve) and vessel sizes",
                explanation=f"Annual CO2 is {annual_co2_ton:,.1f} ton vs target <= {targets.max_annual_co2_ton:,.0f} ton. Slow-steam or downsize mainliners.",
            )
        )
    if not kpi_pass["KPI_7_emission_intensity"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_7_EMISSION_INTENSITY",
                name="KPI 7: Emission intensity",
                unit="kg CO2/TEU-km",
                actual_value=emission_intensity,
                required_limit=targets.max_emission_intensity_kg_per_teu_km,
                operator="<=",
                deviation=emission_intensity - targets.max_emission_intensity_kg_per_teu_km,
                associated_parameter="fuel burn per TEU-km (speed, vessel class, and transported volume)",
                explanation=f"Emission intensity is {emission_intensity:.4f} kg/TEU-km vs target <= {targets.max_emission_intensity_kg_per_teu_km:.2f}.",
            )
        )
    if not kpi_pass["KPI_8_compliance"]:
        kpi_diags.append(
            ConstraintDiagnostic(
                category="kpi",
                constraint_id="KPI_8_COMPLIANCE",
                name="KPI 8: Port call frequency & transit time compliance",
                unit="violations",
                actual_value=float(total_kpi8_violations),
                required_limit=0.0,
                operator="==",
                deviation=float(total_kpi8_violations),
                associated_parameter=(
                    f"ports={list(port_call_violations)}, routes={list(transit_violations)}"
                ),
                explanation=(
                    f"{len(port_call_violations)} port call violations ({', '.join(port_call_violations) or 'none'}) "
                    f"and {len(transit_violations)} transit time violations ({', '.join(transit_violations) or 'none'})."
                ),
            )
        )

    ops_feasible = len(ops_diags) == 0
    kpi_compliant = all(kpi_pass.values())
    diag_bundle = FeasibilityDiagnostics(
        operationally_feasible=ops_feasible,
        kpi_compliant=kpi_compliant,
        optimality_status=optimality_status,
        operational_violations=tuple(ops_diags),
        kpi_violations=tuple(kpi_diags),
    )

    return NetworkEvaluation(
        active_modes=tuple(active_modes),
        fleet=fleet,
        annual_revenue_idr_m=fin.annual_revenue_idr_m,
        annual_fleet_cost_idr_m=fin.annual_fleet_cost_idr_m,
        annual_fuel_cost_idr_m=fin.annual_fuel_cost_idr_m,
        annual_port_call_cost_idr_m=fin.annual_port_call_cost_idr_m,
        annual_od_handling_cost_idr_m=fin.annual_od_handling_cost_idr_m,
        annual_transshipment_cost_idr_m=fin.annual_transshipment_cost_idr_m,
        annual_handling_and_ts_cost_idr_m=fin.annual_handling_and_ts_cost_idr_m,
        annual_total_cost_idr_m=fin.annual_total_cost_idr_m,
        annual_contribution_idr_m=fin.annual_contribution_idr_m,
        weekly_demand_teu=weekly_demand,
        weekly_shipped_teu=weekly_shipped,
        annual_shipped_teu=annual_shipped,
        total_demand_fulfillment_pct=total_fulfillment_pct,
        total_slot_util_pct=tot_util_pct,
        outbound_slot_util_pct=out_util_pct,
        return_slot_util_pct=ret_util_pct,
        annual_fuel_ton=annual_fuel_ton,
        annual_co2_ton=annual_co2_ton,
        annual_direct_teu_km=annual_direct_teu_km,
        emission_intensity_kg_per_teu_km=emission_intensity,
        cost_per_teu_idr_m=fin.cost_per_teu_idr_m,
        port_performance=port_perf,
        leg_utilizations=tuple(leg_utils),
        od_shipped=dict(od_shipped),
        transship_by_port=dict(transship_by_port),
        port_call_violations=tuple(port_call_violations),
        transit_time_violations=tuple(transit_violations),
        total_kpi8_violations=total_kpi8_violations,
        kpi_pass=kpi_pass,
        all_kpis_pass=kpi_compliant,
        all_operational_constraints_pass=ops_feasible,
        diagnostics=diag_bundle,
        constraint_violations=tuple(d.explanation for d in ops_diags),
    )
