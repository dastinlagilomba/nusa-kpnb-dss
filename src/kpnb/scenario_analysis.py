"""
Comprehensive Scenario & Sensitivity Analysis Engine for KPNB (LNC 2027).

Explicitly separates:
  - Fixed-Configuration Simulation (holding routes/vessels fixed while stress-testing parameters)
  - Re-Optimized Scenario Results (solving the full HiGHS Dinkelbach MILP under new parameters)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from kpnb.config import FuelRateMode, ObjectiveMode, OptimizationConfig, SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation
from kpnb.manual_simulator import ManualRouteConfig, simulate_manual_configuration
from kpnb.optimization_solver import (
    OptimizationResult,
    TopKOptimizationReport,
    solve_kpnb_optimization,
    solve_top_k_configurations,
)
from kpnb.route_generator import enumerate_feasible_modes


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    demand_multiplier: float = 1.0
    return_cargo_multiplier: float = 1.0
    fuel_price_idr_m_per_ton: float = 11.0
    max_one_way_transit_days: float = 14.5
    enforce_kpi_targets: bool = True
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW


@dataclass(frozen=True)
class ScenarioRunResult:
    spec: ScenarioSpec
    mode: str  # "fixed_network" or "reoptimize_milp"
    feasible: bool
    proven_optimal: bool
    solver_status: str
    solve_time_sec: float
    evaluation: Optional[NetworkEvaluation]
    opt_result: Optional[OptimizationResult] = None


# --- Prompt 5 Dedicated Structured Reports ---


@dataclass(frozen=True)
class DemandScenarioEntry:
    scenario_key: str        # "low", "base", "peak"
    label: str               # "Low (85%)", "Base (100%)", "Peak (115%)"
    demand_multiplier: float
    total_weekly_demand_teu: float
    fixed_eval: NetworkEvaluation
    reopt_strict_kpi: TopKOptimizationReport
    reopt_ops_fallback: Optional[TopKOptimizationReport]  # Only populated if strict < 2


@dataclass(frozen=True)
class FuelPricePoint:
    fuel_price_idr_m: float
    pct_change_vs_base: float
    fixed_eval: NetworkEvaluation
    reopt_strict_feasible: bool
    reopt_result: OptimizationResult          # Strict if feasible, else operational-only fallback
    reopt_used_ops_fallback: bool
    reopt_differs_from_fixed: bool


@dataclass(frozen=True)
class FuelThresholdSummary:
    base_fuel_price: float
    fixed_violates_kpi2_price: float          # Analytical exact price where fixed Alt 1 Cost > Rp 489B
    fixed_violates_kpi1_price: float          # Analytical exact price where fixed Alt 1 Cost/TEU > Rp 12.2M
    fixed_first_cost_breach_price: float      # min(kpi2, kpi1)
    fixed_first_cost_breach_kpi: str
    network_switch_price: Optional[float]     # Price where different network beats fixed config (None if never)
    network_switch_note: str
    max_kpi_compliant_price_low: float        # Binary-search lower bound (feasible)
    max_kpi_compliant_price_high: float       # Binary-search upper bound (infeasible)


@dataclass(frozen=True)
class FuelSensitivityReport:
    base_network_label: str
    points: tuple[FuelPricePoint, ...]
    thresholds: FuelThresholdSummary
    total_wall_time_sec: float


@dataclass(frozen=True)
class ReturnCargoReport:
    westbound_od_count: int
    base_westbound_teu_wk: float
    increased_westbound_teu_wk: float
    base_total_demand_teu_wk: float
    increased_total_demand_teu_wk: float
    base_recommended_eval: NetworkEvaluation
    fixed_under_return_plus50_eval: NetworkEvaluation
    reopt_top2: TopKOptimizationReport
    optimal_network_changed: bool
    total_wall_time_sec: float


@dataclass(frozen=True)
class TransitTimeEntry:
    max_transit_days: float
    feasible_mode_count: int
    eliminated_mode_count: int
    completely_infeasible_routes: tuple[str, ...]
    required_min_speeds_by_route: dict[str, dict[str, float]]  # route -> {vessel_type: min_feasible_speed}
    fixed_eval: NetworkEvaluation
    reopt_strict_feasible: bool
    reopt_result: OptimizationResult
    reopt_used_ops_fallback: bool
    network_structure_changed_vs_base: bool
    speed_changed_vs_base: bool
    fleet_changed_vs_base: bool


@dataclass(frozen=True)
class TransitTimeReport:
    entries: tuple[TransitTimeEntry, ...]
    total_wall_time_sec: float


def _route_signature(ev: NetworkEvaluation) -> tuple[tuple[str, str, float, int], ...]:
    return tuple(sorted(m.mode_key for m in ev.active_modes))


def _route_codes_signature(ev: NetworkEvaluation) -> tuple[str, ...]:
    return tuple(sorted(m.route_code for m in ev.active_modes))


def _fleet_signature(ev: NetworkEvaluation) -> tuple[tuple[str, int], ...]:
    return tuple((k, ev.fleet.by_type[k].required) for k in ("S", "M", "L"))


def run_scenario_on_fixed_network(
    dataset: KPNBDataset,
    route_configs: list[ManualRouteConfig],
    spec: ScenarioSpec,
    auto_cargo_objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU,
    enforce_fulfillment_floors: bool = True,
) -> ScenarioRunResult:
    """Evaluate an existing route configuration under modified demand, return cargo, fuel price, or transit limit."""
    t0 = time.perf_counter()
    sim_cfg = SimulationConfig(
        scenario_name="base",
        demand_multiplier=spec.demand_multiplier,
        return_cargo_multiplier=spec.return_cargo_multiplier,
        fuel_price_idr_m_per_ton=spec.fuel_price_idr_m_per_ton,
        max_one_way_transit_days=spec.max_one_way_transit_days,
        fuel_rate_mode=spec.fuel_rate_mode,
        enforce_kpi_targets=spec.enforce_kpi_targets,
        enforce_service_standards=True,
    )
    sim = simulate_manual_configuration(
        dataset=dataset,
        route_configs=route_configs,
        sim_cfg=sim_cfg,
        auto_cargo_objective=auto_cargo_objective,
        enforce_fulfillment_floors_in_auto_cargo=enforce_fulfillment_floors,
    )
    elapsed = time.perf_counter() - t0
    return ScenarioRunResult(
        spec=spec,
        mode="fixed_network",
        feasible=sim.evaluation.diagnostics.operationally_feasible,
        proven_optimal=False,
        solver_status="FixedNetworkEvaluated",
        solve_time_sec=elapsed,
        evaluation=sim.evaluation,
    )


def run_scenario_reoptimization(
    dataset: KPNBDataset,
    spec: ScenarioSpec,
    opt_cfg: OptimizationConfig = OptimizationConfig(
        objective=ObjectiveMode.MIN_COST_PER_TEU, mip_rel_gap=0.0, threads=2, time_limit_sec=60.0
    ),
) -> ScenarioRunResult:
    """Re-optimize the full shipping network via HiGHS Dinkelbach MILP under a scenario specification."""
    sim_cfg = SimulationConfig(
        scenario_name="base",
        demand_multiplier=spec.demand_multiplier,
        return_cargo_multiplier=spec.return_cargo_multiplier,
        fuel_price_idr_m_per_ton=spec.fuel_price_idr_m_per_ton,
        max_one_way_transit_days=spec.max_one_way_transit_days,
        fuel_rate_mode=spec.fuel_rate_mode,
        enforce_kpi_targets=spec.enforce_kpi_targets,
        enforce_service_standards=True,
    )
    res = solve_kpnb_optimization(dataset=dataset, sim_cfg=sim_cfg, opt_cfg=opt_cfg)
    return ScenarioRunResult(
        spec=spec,
        mode="reoptimize_milp",
        feasible=res.feasible,
        proven_optimal=res.proven_optimal,
        solver_status=res.solver_status,
        solve_time_sec=res.total_solve_time_sec,
        evaluation=res.evaluation,
        opt_result=res,
    )


def default_competition_scenarios() -> list[ScenarioSpec]:
    """Preset scenarios directly matching LNC 2027 Bagian D.3 and Pertanyaan Kunci #2–#4."""
    return [
        ScenarioSpec(name="Base Case (100%)", demand_multiplier=1.00, return_cargo_multiplier=1.00, fuel_price_idr_m_per_ton=11.0, max_one_way_transit_days=14.5),
        ScenarioSpec(name="Low Demand (85%)", demand_multiplier=0.85, return_cargo_multiplier=1.00, fuel_price_idr_m_per_ton=11.0, max_one_way_transit_days=14.5),
        ScenarioSpec(name="Peak Demand (115%)", demand_multiplier=1.15, return_cargo_multiplier=1.00, fuel_price_idr_m_per_ton=11.0, max_one_way_transit_days=14.5),
        ScenarioSpec(name="Return Cargo +50% (Q4)", demand_multiplier=1.00, return_cargo_multiplier=1.50, fuel_price_idr_m_per_ton=11.0, max_one_way_transit_days=14.5),
        ScenarioSpec(name="Fuel Shock +25% (Rp 13.75M/t)", demand_multiplier=1.00, return_cargo_multiplier=1.00, fuel_price_idr_m_per_ton=13.75, max_one_way_transit_days=14.5),
        ScenarioSpec(name="Tight Transit ≤ 12.0d (Q2)", demand_multiplier=1.00, return_cargo_multiplier=1.00, fuel_price_idr_m_per_ton=11.0, max_one_way_transit_days=12.0),
    ]


# === 1. DEMAND SCENARIOS (LOW 85%, BASE 100%, PEAK 115%) ===


def run_demand_scenarios_analysis(
    dataset: KPNBDataset,
    fixed_routes: list[ManualRouteConfig],
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    mip_rel_gap: float = 0.0,
    time_limit_sec: float = 60.0,
) -> list[DemandScenarioEntry]:
    """
    Evaluate Low (85%, 708 TEU/wk), Base (100%, 828 TEU/wk), and Peak (115%, 953 TEU/wk)
    with BOTH fixed-configuration simulation and re-optimized Top-2 distinct configurations.
    """
    opt_cfg = OptimizationConfig(
        objective=ObjectiveMode.MIN_COST_PER_TEU,
        mip_rel_gap=mip_rel_gap,
        time_limit_sec=time_limit_sec,
        threads=2,
    )
    entries: list[DemandScenarioEntry] = []
    specs = [
        ("low", "Low Demand (85%)", 0.85),
        ("base", "Base Demand (100%)", 1.00),
        ("peak", "Peak Demand (115%)", 1.15),
    ]
    for key, label, mult in specs:
        tot_dem = sum(dataset.get_scenario_demand(key).values())
        sim_cfg_strict = SimulationConfig(
            scenario_name=key,
            fuel_rate_mode=fuel_rate_mode,
            enforce_kpi_targets=True,
            enforce_service_standards=True,
        )
        # Fixed-configuration simulation
        fixed_sim = simulate_manual_configuration(
            dataset=dataset,
            route_configs=fixed_routes,
            sim_cfg=sim_cfg_strict,
            auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
            enforce_fulfillment_floors_in_auto_cargo=True,
        )
        # Re-optimized Top-2 strict 8-KPI
        reopt_strict = solve_top_k_configurations(dataset, k=2, sim_cfg=sim_cfg_strict, opt_cfg=opt_cfg)
        reopt_ops = None
        if reopt_strict.found_count < 2:
            sim_cfg_ops = SimulationConfig(
                scenario_name=key,
                fuel_rate_mode=fuel_rate_mode,
                enforce_kpi_targets=False,
                enforce_service_standards=True,
            )
            reopt_ops = solve_top_k_configurations(dataset, k=2, sim_cfg=sim_cfg_ops, opt_cfg=opt_cfg)

        entries.append(
            DemandScenarioEntry(
                scenario_key=key,
                label=label,
                demand_multiplier=mult,
                total_weekly_demand_teu=tot_dem,
                fixed_eval=fixed_sim.evaluation,
                reopt_strict_kpi=reopt_strict,
                reopt_ops_fallback=reopt_ops,
            )
        )
    return entries


# === 2. FUEL PRICE SENSITIVITY & EXACT THRESHOLD ANALYSIS ===


def run_fuel_price_sensitivity(
    dataset: KPNBDataset,
    fixed_routes: list[ManualRouteConfig],
    base_network_label: str = "Alternative 1",
    fuel_prices: tuple[float, ...] = (9.0, 11.0, 12.5, 13.5, 14.0, 15.0, 16.5, 18.0),
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    mip_rel_gap: float = 0.001,
    time_limit_sec: float = 45.0,
) -> FuelSensitivityReport:
    """
    Evaluate Fixed-Configuration vs Re-Optimized performance across fuel prices AND identify:
      1. Exact fuel price where fixed recommended config breaches KPI 2 (489B) and KPI 1 (12.2M).
      2. Whether / at what price a different network configuration becomes strictly preferable.
      3. Exact binary-search upper bound above which NO 8-KPI-compliant solution remains.
    """
    t0 = time.perf_counter()
    base_p = dataset.params.fuel_price_idr_m_per_ton
    opt_cfg = OptimizationConfig(
        objective=ObjectiveMode.MIN_COST_PER_TEU,
        mip_rel_gap=mip_rel_gap,
        time_limit_sec=time_limit_sec,
        threads=2,
    )

    # Exact analytical fixed-config thresholds from base evaluation
    base_fixed_sim = simulate_manual_configuration(
        dataset=dataset,
        route_configs=fixed_routes,
        sim_cfg=SimulationConfig(scenario_name="base", fuel_price_idr_m_per_ton=base_p, fuel_rate_mode=fuel_rate_mode),
        auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
        enforce_fulfillment_floors_in_auto_cargo=True,
    )
    ev0 = base_fixed_sim.evaluation
    fixed_sig = _route_signature(ev0)

    # Cost(P) = Cost(P0) + (P - P0) * annual_fuel_ton
    p_kpi2 = base_p + (dataset.kpi_targets.max_annual_cost_idr_m - ev0.annual_total_cost_idr_m) / ev0.annual_fuel_ton
    p_kpi1 = base_p + (dataset.kpi_targets.max_cost_per_teu_idr_m * ev0.annual_shipped_teu - ev0.annual_total_cost_idr_m) / ev0.annual_fuel_ton
    if p_kpi2 <= p_kpi1:
        first_p, first_kpi = p_kpi2, "KPI 2 (Total Annual Cost ≤ Rp 489B)"
    else:
        first_p, first_kpi = p_kpi1, "KPI 1 (Cost/TEU ≤ Rp 12.2M)"

    points: list[FuelPricePoint] = []
    switch_price: Optional[float] = None
    switch_routes_desc = ""

    for fp in sorted(set(fuel_prices)):
        sim_strict = SimulationConfig(
            scenario_name="base",
            fuel_price_idr_m_per_ton=fp,
            fuel_rate_mode=fuel_rate_mode,
            enforce_kpi_targets=True,
            enforce_service_standards=True,
        )
        fixed_ev = simulate_manual_configuration(
            dataset=dataset,
            route_configs=fixed_routes,
            sim_cfg=sim_strict,
            auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
            enforce_fulfillment_floors_in_auto_cargo=True,
        ).evaluation

        reopt = solve_kpnb_optimization(dataset, sim_cfg=sim_strict, opt_cfg=opt_cfg)
        used_fb = False
        if not reopt.feasible:
            used_fb = True
            sim_ops = SimulationConfig(
                scenario_name="base",
                fuel_price_idr_m_per_ton=fp,
                fuel_rate_mode=fuel_rate_mode,
                enforce_kpi_targets=False,
                enforce_service_standards=True,
            )
            reopt = solve_kpnb_optimization(dataset, sim_cfg=sim_ops, opt_cfg=opt_cfg)

        differs = False
        if reopt.evaluation is not None:
            differs = _route_signature(reopt.evaluation) != fixed_sig
            if (
                switch_price is None
                and differs
                and reopt.evaluation.cost_per_teu_idr_m < fixed_ev.cost_per_teu_idr_m - 1e-4
            ):
                switch_price = fp
                switch_routes_desc = ", ".join(
                    f"{m.route_code}({m.vessel_type}@{m.speed_kn:g},f={m.frequency_per_week})"
                    for m in sorted(reopt.evaluation.active_modes, key=lambda x: x.route_code)
                )

        points.append(
            FuelPricePoint(
                fuel_price_idr_m=fp,
                pct_change_vs_base=100.0 * (fp - base_p) / base_p,
                fixed_eval=fixed_ev,
                reopt_strict_feasible=not used_fb,
                reopt_result=reopt,
                reopt_used_ops_fallback=used_fb,
                reopt_differs_from_fixed=differs,
            )
        )

    # Exact binary search for maximum fuel price where ANY 8-KPI-compliant solution exists
    lo, hi = base_p, 22.0
    feas_opt = OptimizationConfig(
        objective=ObjectiveMode.MIN_TOTAL_COST,
        mip_rel_gap=0.005,
        time_limit_sec=25.0,
        threads=2,
    )
    for _ in range(9):  # Precision ~ 11 / 512 ≈ Rp 0.02 M/ton
        mid = round((lo + hi) / 2.0, 3)
        res = solve_kpnb_optimization(
            dataset,
            SimulationConfig(
                scenario_name="base",
                fuel_price_idr_m_per_ton=mid,
                fuel_rate_mode=fuel_rate_mode,
                enforce_kpi_targets=True,
                enforce_service_standards=True,
            ),
            feas_opt,
        )
        if res.feasible:
            lo = mid
        else:
            hi = mid

    switch_note = (
        f"Different configuration ({switch_routes_desc}) becomes strictly cheaper at Rp {switch_price:.2f} M/ton."
        if switch_price is not None
        else f"{base_network_label} already achieves minimum-fuel slow-steaming; no alternate network achieves lower Cost/TEU across the tested fuel range."
    )

    thresholds = FuelThresholdSummary(
        base_fuel_price=base_p,
        fixed_violates_kpi2_price=p_kpi2,
        fixed_violates_kpi1_price=p_kpi1,
        fixed_first_cost_breach_price=first_p,
        fixed_first_cost_breach_kpi=first_kpi,
        network_switch_price=switch_price,
        network_switch_note=switch_note,
        max_kpi_compliant_price_low=lo,
        max_kpi_compliant_price_high=hi,
    )

    return FuelSensitivityReport(
        base_network_label=base_network_label,
        points=tuple(points),
        thresholds=thresholds,
        total_wall_time_sec=time.perf_counter() - t0,
    )


# === 3. RETURN CARGO +50% SENSITIVITY (KEY QUESTION 4) ===


def run_return_cargo_sensitivity(
    dataset: KPNBDataset,
    fixed_routes: list[ManualRouteConfig],
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    mip_rel_gap: float = 0.0,
    time_limit_sec: float = 60.0,
) -> ReturnCargoReport:
    """
    Test +50% return cargo on exact westbound OD cells (spokes->BNR/TKU/TSM and BNR->TKU/TSM).
    Compares Base vs Fixed-Configuration (+50%) vs Re-Optimized Top-2 (+50%).
    """
    t0 = time.perf_counter()
    base_dem = dataset.get_scenario_demand("base")
    ret_dem = dataset.get_scenario_demand("return_plus_50")
    wb_ods = [od for od in dataset.od_pairs if dataset.is_westbound_return_od(od[0], od[1])]

    base_ev = simulate_manual_configuration(
        dataset=dataset,
        route_configs=fixed_routes,
        sim_cfg=SimulationConfig(scenario_name="base", fuel_rate_mode=fuel_rate_mode),
        auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
        enforce_fulfillment_floors_in_auto_cargo=True,
    ).evaluation

    fixed_ret_ev = simulate_manual_configuration(
        dataset=dataset,
        route_configs=fixed_routes,
        sim_cfg=SimulationConfig(scenario_name="return_plus_50", fuel_rate_mode=fuel_rate_mode),
        auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
        enforce_fulfillment_floors_in_auto_cargo=True,
    ).evaluation

    reopt_top2 = solve_top_k_configurations(
        dataset=dataset,
        k=2,
        sim_cfg=SimulationConfig(
            scenario_name="return_plus_50",
            fuel_rate_mode=fuel_rate_mode,
            enforce_kpi_targets=True,
            enforce_service_standards=True,
        ),
        opt_cfg=OptimizationConfig(
            objective=ObjectiveMode.MIN_COST_PER_TEU,
            mip_rel_gap=mip_rel_gap,
            time_limit_sec=time_limit_sec,
            threads=2,
        ),
    )

    changed = False
    if reopt_top2.found_count >= 1 and reopt_top2.solutions[0].evaluation is not None:
        changed = _route_signature(reopt_top2.solutions[0].evaluation) != _route_signature(base_ev)

    return ReturnCargoReport(
        westbound_od_count=len(wb_ods),
        base_westbound_teu_wk=sum(base_dem[od] for od in wb_ods),
        increased_westbound_teu_wk=sum(ret_dem[od] for od in wb_ods),
        base_total_demand_teu_wk=sum(base_dem.values()),
        increased_total_demand_teu_wk=sum(ret_dem.values()),
        base_recommended_eval=base_ev,
        fixed_under_return_plus50_eval=fixed_ret_ev,
        reopt_top2=reopt_top2,
        optimal_network_changed=changed,
        total_wall_time_sec=time.perf_counter() - t0,
    )


# === 4. TRANSIT TIME SENSITIVITY (14.5, 13.0, 12.0, 11.0 DAYS — KEY QUESTION 2) ===


def run_transit_time_sensitivity(
    dataset: KPNBDataset,
    fixed_routes: list[ManualRouteConfig],
    limits_days: tuple[float, ...] = (14.5, 13.0, 12.0, 11.0),
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    mip_rel_gap: float = 0.0,
    time_limit_sec: float = 60.0,
) -> TransitTimeReport:
    """
    Evaluate tightening max one-way transit time (14.5 -> 13 -> 12 -> 11 days).
    Determines infeasible routes, required speeds, fleet changes, structural shifts,
    and Fixed-Configuration vs Re-Optimized cost & emissions impact.
    """
    t0 = time.perf_counter()
    total_possible_modes = len(enumerate_feasible_modes(dataset, enforce_transit_limit=False))
    opt_cfg = OptimizationConfig(
        objective=ObjectiveMode.MIN_COST_PER_TEU,
        mip_rel_gap=mip_rel_gap,
        time_limit_sec=time_limit_sec,
        threads=2,
    )

    entries: list[TransitTimeEntry] = []
    base_ev_145: Optional[NetworkEvaluation] = None

    for lim in limits_days:
        sim_strict = SimulationConfig(
            scenario_name="base",
            max_one_way_transit_days=lim,
            fuel_rate_mode=fuel_rate_mode,
            enforce_kpi_targets=True,
            enforce_service_standards=True,
        )
        feas_modes = enumerate_feasible_modes(dataset, sim_strict, enforce_transit_limit=True)
        by_route: dict[str, list] = {r: [] for r in dataset.routes}
        for m in feas_modes:
            by_route[m.route_code].append(m)

        dead_routes = tuple(sorted(r for r, ms in by_route.items() if not ms))
        req_min_speeds: dict[str, dict[str, float]] = {}
        for r, ms in by_route.items():
            sp_by_v: dict[str, float] = {}
            for m in ms:
                if m.vessel_type not in sp_by_v or m.speed_kn < sp_by_v[m.vessel_type]:
                    sp_by_v[m.vessel_type] = m.speed_kn
            req_min_speeds[r] = sp_by_v

        fixed_ev = simulate_manual_configuration(
            dataset=dataset,
            route_configs=fixed_routes,
            sim_cfg=sim_strict,
            auto_cargo_objective=ObjectiveMode.MIN_COST_PER_TEU,
            enforce_fulfillment_floors_in_auto_cargo=True,
        ).evaluation

        reopt = solve_kpnb_optimization(dataset, sim_cfg=sim_strict, opt_cfg=opt_cfg)
        used_fb = False
        if not reopt.feasible:
            used_fb = True
            sim_ops = SimulationConfig(
                scenario_name="base",
                max_one_way_transit_days=lim,
                fuel_rate_mode=fuel_rate_mode,
                enforce_kpi_targets=False,
                enforce_service_standards=True,
            )
            reopt = solve_kpnb_optimization(dataset, sim_cfg=sim_ops, opt_cfg=opt_cfg)

        if base_ev_145 is None and reopt.evaluation is not None:
            base_ev_145 = reopt.evaluation

        struct_changed = False
        speed_changed = False
        fleet_changed = False
        if base_ev_145 is not None and reopt.evaluation is not None:
            struct_changed = _route_codes_signature(reopt.evaluation) != _route_codes_signature(base_ev_145)
            speed_changed = _route_signature(reopt.evaluation) != _route_signature(base_ev_145)
            fleet_changed = _fleet_signature(reopt.evaluation) != _fleet_signature(base_ev_145)

        entries.append(
            TransitTimeEntry(
                max_transit_days=lim,
                feasible_mode_count=len(feas_modes),
                eliminated_mode_count=total_possible_modes - len(feas_modes),
                completely_infeasible_routes=dead_routes,
                required_min_speeds_by_route=req_min_speeds,
                fixed_eval=fixed_ev,
                reopt_strict_feasible=not used_fb,
                reopt_result=reopt,
                reopt_used_ops_fallback=used_fb,
                network_structure_changed_vs_base=struct_changed,
                speed_changed_vs_base=speed_changed,
                fleet_changed_vs_base=fleet_changed,
            )
        )

    return TransitTimeReport(entries=tuple(entries), total_wall_time_sec=time.perf_counter() - t0)
