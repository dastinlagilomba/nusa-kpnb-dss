"""Multi-criteria Configuration Explorer, Top-N MILP search orchestrator, and Excel exporter."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from io import BytesIO
from typing import Iterable, Optional

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kpnb.cargo_allocation import optimize_cargo_for_fixed_network
from kpnb.config import (
    OBJECTIVE_METADATA,
    FuelRateMode,
    ObjectiveMode,
    OptimizationConfig,
    SimulationConfig,
)
from kpnb.data_loader import KPNBDataset
from kpnb.dataset_manager import CASEBOOK_DATASET_NAME, compute_dataset_hash, utc_now_iso
from kpnb.kpi_calculator import NetworkEvaluation, evaluate_network_solution
from kpnb.optimizer.dinkelbach import (
    TopKOptimizationReport,
    extract_objective_value,
    solve_top_k_configurations,
)
from kpnb.route_generator import RouteMode, enumerate_feasible_modes
from kpnb.vessel_calculator import allocate_fleet

KPI_SHORT_LABELS: dict[str, str] = {
    "KPI_1_cost_per_teu": "KPI 1 (Cost/TEU)",
    "KPI_2_annual_cost": "KPI 2 (Annual Cost)",
    "KPI_3_total_slot_util": "KPI 3 (Total Util)",
    "KPI_4_return_slot_util": "KPI 4 (Return Util)",
    "KPI_5_demand_fulfillment": "KPI 5 (Demand Fulfill)",
    "KPI_6_co2_emissions": "KPI 6 (CO₂)",
    "KPI_7_emission_intensity": "KPI 7 (Emission Int.)",
    "KPI_8_compliance": "KPI 8 (Calls/Transit)",
}


def compute_configuration_signature(ev: NetworkEvaluation) -> str:
    """
    Canonical operating-decision signature used to guarantee distinct configurations.
    Depends strictly on material operating decisions:
      - Active routes, vessel types, sailing speeds, weekly frequencies
      - Owned, chartered, and lay-up fleet assignments per vessel type
    Cargo-only reallocations yield the exact same signature and are never counted as distinct.
    """
    route_part = "|".join(
        f"{m.route_code}:{m.vessel_type}@{m.speed_kn:.3f}x{m.frequency_per_week}"
        for m in sorted(ev.active_modes, key=lambda x: x.route_code)
    )
    fleet_part = "|".join(
        f"{k}:o{fb.owned_used}c{fb.chartered}l{fb.layup}"
        for k, fb in sorted(ev.fleet.by_type.items())
    )
    return f"R[{route_part}]#F[{fleet_part}]"


def compute_config_id(signature: str, source: str = "optimizer") -> str:
    """Deterministic human-readable configuration ID derived from its operating signature."""
    if source == "baseline":
        return "CFG-BASE"
    digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:6].upper()
    prefix = "MAN" if source == "manual" else "CFG"
    return f"{prefix}-{digest}"


def format_route_plan(ev: NetworkEvaluation) -> str:
    if not ev.active_modes:
        return "No active routes"
    return ", ".join(
        f"{m.route_code}({m.vessel_type}@{m.speed_kn:g},{m.frequency_per_week}x)"
        for m in sorted(ev.active_modes, key=lambda x: x.route_code)
    )


def format_fleet_plan(ev: NetworkEvaluation) -> str:
    parts = []
    for k, fb in sorted(ev.fleet.by_type.items()):
        if fb.required > 0 or fb.owned_available > 0:
            parts.append(f"{k}:{fb.owned_used}o/{fb.chartered}c/{fb.layup}l")
    return " · ".join(parts)


def get_violated_kpi_labels(ev: NetworkEvaluation) -> list[str]:
    return [KPI_SHORT_LABELS.get(k, k) for k, ok in ev.kpi_pass.items() if not ok]


@dataclass(frozen=True)
class ConfigurationRecord:
    """Complete immutable record of one distinct shipping network configuration."""

    config_id: str
    label: str
    source: str                                  # "optimizer" | "manual" | "baseline"
    signature: str
    route_summary: str
    fleet_summary: str
    evaluation: NetworkEvaluation
    dataset_name: str
    dataset_version: int
    dataset_hash: str
    scenario_name: str
    generated_for_objective: Optional[str]
    proven_optimal: bool
    solver_status: str
    optimality_gap_pct: Optional[float]
    diagnostics: dict
    timestamp_utc: str

    @property
    def feasibility_category(self) -> str:
        return self.evaluation.feasibility_category

    @property
    def is_valid_alternative(self) -> bool:
        """Never treat an operationally infeasible configuration as a valid alternative."""
        return bool(self.evaluation.all_operational_constraints_pass)

    @property
    def kpi_compliant(self) -> bool:
        """True iff both operational constraints and all 8 active KPI targets pass."""
        return bool(self.evaluation.all_operational_constraints_pass and self.evaluation.all_kpis_pass)

    @property
    def violated_kpis(self) -> tuple[str, ...]:
        return tuple(get_violated_kpi_labels(self.evaluation))

    def objective_value(self, objective: ObjectiveMode) -> float:
        """Return the exact mathematical metric value for the given ranking objective."""
        return float(extract_objective_value(self.evaluation, objective))


@dataclass(frozen=True)
class SearchSummary:
    """Transparent audit report for a Top-N Configuration Explorer search."""

    objective: ObjectiveMode
    scenario_name: str
    feasibility_scope: str                       # "kpi_compliant_only" | "all_operationally_feasible"
    requested_n: int
    found_count: int
    kpi_compliant_count: int
    ops_feasible_noncompliant_count: int
    proven_optimal_count: int
    solver_status: str
    optimality_status: str
    max_optimality_gap_pct: Optional[float]
    execution_time_sec: float
    search_method: str
    search_completeness: str                     # "exhaustive" | "exact_top_n" | "bounded_milp"
    search_limitation_note: str
    terminated_reason: str
    dataset_name: str
    dataset_version: int
    dataset_hash: str
    timestamp_utc: str
    records: tuple[ConfigurationRecord, ...]
    raw_report: Optional[TopKOptimizationReport] = None


def make_configuration_record(
    ev: NetworkEvaluation,
    *,
    source: str,
    dataset_name: str,
    dataset_version: int,
    dataset_hash: str,
    scenario_name: str = "base",
    label: Optional[str] = None,
    generated_for_objective: Optional[str] = None,
    proven_optimal: bool = False,
    solver_status: str = "Manual Simulation",
    optimality_gap_pct: Optional[float] = None,
    diagnostics: Optional[dict] = None,
    timestamp_utc: Optional[str] = None,
) -> ConfigurationRecord:
    sig = compute_configuration_signature(ev)
    cid = compute_config_id(sig, source=source)
    return ConfigurationRecord(
        config_id=cid,
        label=label or cid,
        source=source,
        signature=sig,
        route_summary=format_route_plan(ev),
        fleet_summary=format_fleet_plan(ev),
        evaluation=ev,
        dataset_name=dataset_name,
        dataset_version=int(dataset_version),
        dataset_hash=dataset_hash,
        scenario_name=scenario_name,
        generated_for_objective=generated_for_objective,
        proven_optimal=bool(proven_optimal),
        solver_status=solver_status,
        optimality_gap_pct=optimality_gap_pct,
        diagnostics=diagnostics or {},
        timestamp_utc=timestamp_utc or utc_now_iso(),
    )


def _sort_key_for_objective(rec: ConfigurationRecord, objective: ObjectiveMode) -> tuple:
    """Sort valid records strictly by objective metric (infeasible always pushed last)."""
    ev = rec.evaluation
    direction = str(OBJECTIVE_METADATA[objective]["direction"])
    val = extract_objective_value(ev, objective)
    if math.isnan(val) or math.isinf(val):
        primary = float("inf")
    else:
        primary = val if direction == "min" else -val
    infeasible_rank = 0 if ev.all_operational_constraints_pass else 1
    return (infeasible_rank, primary, ev.cost_per_teu_idr_m, rec.config_id)


def _quick_modes_feasible(
    dataset: KPNBDataset,
    modes: list[RouteMode],
    sim_cfg: SimulationConfig,
    enforce_kpi: bool,
) -> bool:
    """Fast O(1) pre-screen: min port calls, fleet limits, and (if KPI-only) KPI 6 CO2 cap."""
    if not modes:
        return False
    # Check min weekly port calls
    for pcode in dataset.port_order:
        min_c = dataset.ports[pcode].min_calls_per_week
        if min_c > 0:
            calls = sum(m.weekly_calls_by_port.get(pcode, 0) for m in modes)
            if calls < min_c:
                return False
    # Check CO2 limit early if KPI-compliant only
    if enforce_kpi:
        if sum(m.annual_co2_ton for m in modes) > dataset.kpi_targets.max_annual_co2_ton + 1e-2:
            return False
    # Check fleet availability (owned + max charter)
    fleet = allocate_fleet(
        dataset,
        [(m.route_code, m.vessel_type, m.vessels_required) for m in modes],
        sim_cfg,
    )
    for fb in fleet.by_type.values():
        if fb.owned_used > fb.owned_available or fb.chartered > fb.max_charter:
            return False
    return True


def _expand_exact_lp_neighborhood(
    dataset: KPNBDataset,
    seed_records: list[ConfigurationRecord],
    objective: ObjectiveMode,
    sim_cfg: SimulationConfig,
    enforce_kpi: bool,
    target_count: int,
    seen_sigs: set[str],
    dataset_name: str,
    dataset_version: int,
    dataset_hash: str,
    timestamp_utc: str,
    max_candidates_eval: int = 160,
    deadline: Optional[float] = None,
) -> list[ConfigurationRecord]:
    """
    Deterministic breadth-first neighborhood exploration around exact MILP seeds.
    Every neighbor is solved with the exact objective-specific multi-commodity cargo LP
    and verified through evaluate_network_solution (never approximate KPIs).
    """
    import time

    all_modes = enumerate_feasible_modes(dataset, sim_cfg=sim_cfg, enforce_transit_limit=True)
    modes_by_route: dict[str, list[RouteMode]] = {}
    for m in all_modes:
        modes_by_route.setdefault(m.route_code, []).append(m)
    for rc in modes_by_route:
        modes_by_route[rc].sort(key=lambda x: (x.vessel_type, x.speed_kn, x.frequency_per_week))

    # Candidate route-mode tuples queue seeded from MILP solutions
    def _plan_key(modes_list: list[RouteMode]) -> tuple:
        return tuple(sorted(m.mode_key for m in modes_list))

    visited_plans: set[tuple] = set()
    frontier: list[list[RouteMode]] = []
    for rec in seed_records:
        mlist = sorted(rec.evaluation.active_modes, key=lambda x: x.route_code)
        pk = _plan_key(mlist)
        if pk not in visited_plans:
            visited_plans.add(pk)
            frontier.append(mlist)

    new_records: list[ConfigurationRecord] = []
    evals_done = 0
    cursor = 0

    while cursor < len(frontier) and len(seen_sigs) < target_count and evals_done < max_candidates_eval:
        if deadline is not None and time.perf_counter() >= deadline:
            break
        base_modes = frontier[cursor]
        cursor += 1
        base_by_route = {m.route_code: m for m in base_modes}

        neighbors: list[list[RouteMode]] = []
        # 1. Single-route speed / vessel / frequency perturbation on each active route
        for rc, cur_m in base_by_route.items():
            for alt_m in modes_by_route.get(rc, []):
                if alt_m.mode_key == cur_m.mode_key:
                    continue
                cand = [alt_m if m.route_code == rc else m for m in base_modes]
                neighbors.append(cand)

        # 2. Add one inactive route (lowest-CO2 / slowest mode first per vessel type)
        for rc, mlist in modes_by_route.items():
            if rc in base_by_route:
                continue
            seen_v: set[str] = set()
            for alt_m in sorted(mlist, key=lambda x: (x.annual_co2_ton, x.annual_fuel_cost_idr_m)):
                if alt_m.vessel_type in seen_v:
                    continue
                seen_v.add(alt_m.vessel_type)
                neighbors.append(base_modes + [alt_m])

        # 3. Drop one active route (if still satisfies min port calls)
        if len(base_modes) > 2:
            for rc in base_by_route:
                neighbors.append([m for m in base_modes if m.route_code != rc])

        for cand_modes in neighbors:
            if len(seen_sigs) >= target_count or evals_done >= max_candidates_eval:
                break
            if deadline is not None and time.perf_counter() >= deadline:
                break
            pk = _plan_key(cand_modes)
            if pk in visited_plans:
                continue
            visited_plans.add(pk)

            if not _quick_modes_feasible(dataset, cand_modes, sim_cfg, enforce_kpi=enforce_kpi):
                continue

            evals_done += 1
            cargo = optimize_cargo_for_fixed_network(
                dataset=dataset,
                active_modes=cand_modes,
                sim_cfg=sim_cfg,
                objective=objective,
                enforce_fulfillment_floors=True,
                enforce_kpi_targets=enforce_kpi,
            )
            if not cargo.feasible:
                continue

            ev = evaluate_network_solution(
                dataset=dataset,
                active_modes=cand_modes,
                od_shipped=cargo.od_shipped,
                leg_loads=cargo.leg_loads,
                transship_by_port=cargo.transship_by_port,
                sim_cfg=sim_cfg,
                optimality_status="feasible_incumbent",
            )
            if not ev.all_operational_constraints_pass:
                continue
            if enforce_kpi and not ev.all_kpis_pass:
                continue

            sig = compute_configuration_signature(ev)
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)

            rec = make_configuration_record(
                ev,
                source="optimizer",
                dataset_name=dataset_name,
                dataset_version=dataset_version,
                dataset_hash=dataset_hash,
                scenario_name=sim_cfg.scenario_name,
                generated_for_objective=objective.value,
                proven_optimal=False,
                solver_status="Exact-LP Neighbor (MILP Seeded)",
                optimality_gap_pct=None,
                diagnostics={
                    "commodity_leg_flows": cargo.commodity_leg_flows,
                    "transshipment_by_od_port": cargo.transshipment_by_od_port,
                    "generation_stage": "stage2_exact_lp_neighborhood",
                },
                timestamp_utc=timestamp_utc,
            )
            new_records.append(rec)
            # Allow multi-hop expansion from valid discovered configurations
            if len(frontier) < 25:
                frontier.append(sorted(cand_modes, key=lambda x: x.route_code))

    return new_records


def run_configuration_search(
    dataset: KPNBDataset,
    objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU,
    *,
    top_n: int = 20,
    scenario_name: str = "base",
    feasibility_scope: str = "kpi_compliant_only",
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    search_mode: str = "hybrid_bounded",  # "hybrid_bounded" | "exact_milp"
    mip_rel_gap: float = 0.005,
    per_subproblem_time_limit_sec: float = 5.0,
    total_time_budget_sec: float = 35.0,
    dinkelbach_max_iter: int = 8,
    integer_cargo_flows: bool = False,
    threads: int = 2,
    dataset_name: str = CASEBOOK_DATASET_NAME,
    dataset_version: int = 1,
) -> SearchSummary:
    """
    Execute a mathematically valid Top-N search specifically for the requested ranking objective
    on the active dataset and scenario.

    Modes:
      - 'hybrid_bounded' (recommended for Top-20 interactive speed): Stage 1 runs exact HiGHS MILP
        with no-good cuts to discover optimal/near-optimal structural seeds; Stage 2 expands valid
        distinct neighbors around those seeds using the exact objective-specific multi-commodity LP.
      - 'exact_milp': Pure iterative no-good-cut HiGHS MILP (no heuristic neighborhood expansion);
        set mip_rel_gap=0.0 to prove strict global Top-N optimality or exhaustive enumeration.
    """
    import time

    t_start = time.perf_counter()
    overall_deadline = t_start + float(total_time_budget_sec)

    enforce_kpi = feasibility_scope == "kpi_compliant_only"
    sim_cfg = SimulationConfig(
        scenario_name=scenario_name,
        fuel_rate_mode=fuel_rate_mode,
        enforce_kpi_targets=enforce_kpi,
        enforce_service_standards=True,
    )

    if search_mode == "hybrid_bounded":
        milp_k = min(int(top_n), 4 if bool(OBJECTIVE_METADATA[objective]["is_fractional"]) else 6)
        milp_budget = max(8.0, float(total_time_budget_sec) * 0.72)
        sub_tl = max(float(per_subproblem_time_limit_sec), 5.0)
    else:
        milp_k = int(top_n)
        milp_budget = float(total_time_budget_sec)
        sub_tl = float(per_subproblem_time_limit_sec)

    opt_cfg = OptimizationConfig(
        objective=objective,
        integer_cargo_flows=bool(integer_cargo_flows),
        mip_rel_gap=float(mip_rel_gap),
        time_limit_sec=sub_tl,
        dinkelbach_max_iter=int(dinkelbach_max_iter),
        threads=int(threads),
    )

    rep = solve_top_k_configurations(
        dataset=dataset,
        k=milp_k,
        sim_cfg=sim_cfg,
        opt_cfg=opt_cfg,
        dataset_name=dataset_name,
        dataset_version=dataset_version,
        total_time_budget_sec=milp_budget,
    )

    ds_hash = rep.provenance.dataset_hash if rep.provenance is not None else compute_dataset_hash(dataset)
    ts = rep.provenance.timestamp_utc if rep.provenance is not None else utc_now_iso()

    # Stage 1 records (strictly operationally feasible & deduplicated by operating signature)
    seen_sigs: set[str] = set()
    records: list[ConfigurationRecord] = []
    for sol in rep.solutions:
        if sol.evaluation is None or not sol.evaluation.all_operational_constraints_pass:
            continue
        sig = compute_configuration_signature(sol.evaluation)
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        records.append(
            make_configuration_record(
                sol.evaluation,
                source="optimizer",
                dataset_name=dataset_name,
                dataset_version=dataset_version,
                dataset_hash=ds_hash,
                scenario_name=scenario_name,
                generated_for_objective=objective.value,
                proven_optimal=sol.proven_optimal,
                solver_status=sol.solver_status,
                optimality_gap_pct=sol.fractional_optimality_gap_pct,
                diagnostics=sol.diagnostics,
                timestamp_utc=ts,
            )
        )

    milp_seed_count = len(records)
    used_stage2 = False

    # Optional Structural Diversity Seed in hybrid_bounded mode:
    # Exclude the Rank-1 route topology to seed Stage 2 with a genuinely different route architecture (e.g., R1+R2+R3+R4).
    if (
        search_mode == "hybrid_bounded"
        and records
        and len(records) < int(top_n)
        and rep.terminated_reason != "space_exhausted"
        and (overall_deadline - time.perf_counter()) > 4.0
    ):
        from kpnb.optimizer.dinkelbach import (
            _solve_single_fractional_dinkelbach,
            _solve_single_linear_mode,
        )
        from kpnb.optimizer.milp_model import KPNBMILPModel

        div_budget = min(6.0, max(2.5, (overall_deadline - time.perf_counter()) * 0.45))
        div_opt_cfg = OptimizationConfig(
            objective=objective,
            integer_cargo_flows=bool(integer_cargo_flows),
            mip_rel_gap=max(float(mip_rel_gap), 0.005),
            time_limit_sec=div_budget,
            dinkelbach_max_iter=3,
            threads=int(threads),
        )
        div_model = KPNBMILPModel(dataset=dataset, sim_cfg=sim_cfg, opt_cfg=div_opt_cfg)
        seen_topologies: set[frozenset[str]] = set()
        for r_seed in records:
            topo = frozenset(m.route_code for m in r_seed.evaluation.active_modes)
            if topo not in seen_topologies:
                seen_topologies.add(topo)
                div_model.add_route_set_exclusion_cut(set(topo))
        div_deadline = time.perf_counter() + div_budget
        div_res = (
            _solve_single_fractional_dinkelbach(div_model, rank=len(records) + 1, deadline=div_deadline)
            if bool(OBJECTIVE_METADATA[objective]["is_fractional"])
            else _solve_single_linear_mode(div_model, rank=len(records) + 1, deadline=div_deadline)
        )
        if div_res.feasible and div_res.evaluation is not None and div_res.evaluation.all_operational_constraints_pass:
            sig = compute_configuration_signature(div_res.evaluation)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                records.append(
                    make_configuration_record(
                        div_res.evaluation,
                        source="optimizer",
                        dataset_name=dataset_name,
                        dataset_version=dataset_version,
                        dataset_hash=ds_hash,
                        scenario_name=scenario_name,
                        generated_for_objective=objective.value,
                        proven_optimal=div_res.proven_optimal,
                        solver_status=div_res.solver_status,
                        optimality_gap_pct=div_res.fractional_optimality_gap_pct,
                        diagnostics=div_res.diagnostics,
                        timestamp_utc=ts,
                    )
                )
                milp_seed_count = len(records)

    # Stage 2: Exact-LP Neighborhood Expansion (ONLY in hybrid_bounded mode when < top_n & not proven exhausted)
    if (
        search_mode == "hybrid_bounded"
        and records
        and len(records) < int(top_n)
        and rep.terminated_reason != "space_exhausted"
    ):
        extra = _expand_exact_lp_neighborhood(
            dataset=dataset,
            seed_records=records,
            objective=objective,
            sim_cfg=sim_cfg,
            enforce_kpi=enforce_kpi,
            target_count=int(top_n),
            seen_sigs=seen_sigs,
            dataset_name=dataset_name,
            dataset_version=dataset_version,
            dataset_hash=ds_hash,
            timestamp_utc=ts,
            max_candidates_eval=max(160, int(top_n) * 8),
            deadline=overall_deadline,
        )
        if extra:
            used_stage2 = True
            records.extend(extra)

    records.sort(key=lambda r: _sort_key_for_objective(r, objective))
    records = records[: int(top_n)]

    total_elapsed = time.perf_counter() - t_start
    kpi_ok = sum(1 for r in records if r.feasibility_category == "KPI-Compliant")
    ops_noncomp = sum(1 for r in records if r.feasibility_category == "Operationally Feasible (KPI-Noncompliant)")
    proven_cnt = sum(1 for r in records if r.proven_optimal)
    gaps = [r.optimality_gap_pct for r in records if r.optimality_gap_pct is not None]
    max_gap = max(gaps) if gaps else None

    if (not used_stage2) and rep.search_completeness == "exhaustive":
        completeness = "exhaustive"
        search_method = "Exhaustive MILP Enumeration (Iterative No-Good Cuts)"
        opt_status = "Proven Exhaustive" if records else "Proven Infeasible (0 feasible configurations)"
        limitation = (
            f"HiGHS proved that exactly {len(records)} distinct feasible operating configuration(s) exist "
            f"under the active constraints and scenario."
        )
    elif (not used_stage2) and rep.search_completeness == "exact_top_n" and len(records) == int(top_n):
        completeness = "exact_top_n"
        search_method = "Exact Top-N MILP (Iterative No-Good Cuts)"
        opt_status = f"Proven Globally Best {len(records)} (0.00% gap)"
        limitation = (
            f"All {len(records)} returned configurations are proven globally optimal in sequence (0.00% gap). "
            "Additional feasible configurations beyond rank N may exist in the full search space."
        )
    elif used_stage2:
        completeness = "hybrid_bounded"
        search_method = "Hybrid MILP + Exact-LP Neighborhood Search (Bounded)"
        gap_txt = f"MILP seed max gap {max_gap:.2f}%" if max_gap is not None else "bounded MILP seeds"
        opt_status = f"Hybrid Bounded ({milp_seed_count} MILP seeds + {len(records) - milp_seed_count} Exact-LP neighbors; {gap_txt})"
        limitation = (
            f"Hybrid search combined {milp_seed_count} HiGHS MILP seed(s) with exact objective-specific LP "
            f"evaluation of neighboring operating plans to return {len(records)} distinct configurations in {total_elapsed:.1f}s. "
            "Every returned configuration is 100% mathematically verified by the Appendix 2 evaluator, but this "
            "hybrid search is NOT proven exhaustive of the entire discrete space; switch to 'Strict Exact Top-N MILP' "
            "(0.00% gap) to certify strict global Top-N optimality."
        )
    else:
        completeness = "bounded_milp"
        search_method = "Bounded MILP Search (Iterative No-Good Cuts)"
        if not records:
            opt_status = f"No feasible solution found ({rep.terminated_reason})"
            limitation = (
                "No feasible configuration was found within the current time/gap budget. "
                "This does NOT prove infeasibility unless solver status is explicitly 'Infeasible'; "
                "try increasing the time budget or relaxing KPI constraints."
            )
        else:
            gap_txt = f"max certified gap {max_gap:.2f}%" if max_gap is not None else "gap bound unavailable"
            opt_status = f"Bounded Feasible ({proven_cnt}/{len(records)} proven optimal; {gap_txt})"
            limitation = (
                f"Bounded MILP stopped due to '{rep.terminated_reason}' (MIP gap target {mip_rel_gap*100:.2f}%, "
                f"total budget {total_time_budget_sec:.0f}s). Results are valid distinct MILP solutions, "
                "NOT an exhaustive enumeration of the entire feasible space."
            )

    solver_status = (
        "No feasible configuration found"
        if not records
        else (
            "Optimal"
            if (not used_stage2 and proven_cnt == len(records))
            else (
                f"Hybrid Feasible ({milp_seed_count} MILP + {len(records) - milp_seed_count} Exact-LP)"
                if used_stage2
                else f"Feasible ({proven_cnt}/{len(records)} optimal; {rep.terminated_reason})"
            )
        )
    )

    return SearchSummary(
        objective=objective,
        scenario_name=scenario_name,
        feasibility_scope=feasibility_scope,
        requested_n=int(top_n),
        found_count=len(records),
        kpi_compliant_count=kpi_ok,
        ops_feasible_noncompliant_count=ops_noncomp,
        proven_optimal_count=proven_cnt,
        solver_status=solver_status,
        optimality_status=opt_status,
        max_optimality_gap_pct=max_gap,
        execution_time_sec=total_elapsed,
        search_method=search_method,
        search_completeness=completeness,
        search_limitation_note=limitation,
        terminated_reason="requested_n_reached" if len(records) >= int(top_n) else rep.terminated_reason,
        dataset_name=dataset_name,
        dataset_version=int(dataset_version),
        dataset_hash=ds_hash,
        timestamp_utc=ts,
        records=tuple(records),
        raw_report=rep,
    )


def filter_and_rank_records(
    records: Iterable[ConfigurationRecord],
    objective: ObjectiveMode,
    *,
    feasibility_filter: str = "KPI-Compliant Only",
    search_query: str = "",
) -> list[ConfigurationRecord]:
    """Filter configurations by feasibility tier and ID/route query, then rank strictly by objective."""
    q = search_query.strip().lower()
    filtered: list[ConfigurationRecord] = []
    for rec in records:
        cat = rec.feasibility_category
        if feasibility_filter == "KPI-Compliant Only" and cat != "KPI-Compliant":
            continue
        if feasibility_filter == "All Operationally Feasible" and not rec.is_valid_alternative:
            continue
        if q:
            hay = f"{rec.config_id} {rec.label} {rec.route_summary} {rec.source}".lower()
            if q not in hay:
                continue
        filtered.append(rec)

    filtered.sort(key=lambda r: _sort_key_for_objective(r, objective))
    return filtered


def build_ranking_table_dataframe(
    records: list[ConfigurationRecord],
    objective: ObjectiveMode,
) -> pd.DataFrame:
    """Build a structured ranking DataFrame with core recommended + optional extended metrics."""
    rows = []
    for idx, rec in enumerate(records, start=1):
        ev = rec.evaluation
        viol_str = ", ".join(rec.violated_kpis) if rec.violated_kpis else "None"
        if not ev.all_operational_constraints_pass:
            kpi_status = "Operationally Infeasible (Not Valid)"
        elif ev.all_kpis_pass:
            kpi_status = "KPI-Compliant (8/8)"
        else:
            kpi_status = f"Ops Feasible · KPI Fail ({sum(ev.kpi_pass.values())}/8)"

        rows.append(
            {
                "Rank": idx,
                "Configuration ID": rec.config_id,
                "Source": rec.source.title(),
                "Cost/TEU (Rp M)": round(ev.cost_per_teu_idr_m, 4),
                "Annual Cost (Rp B)": round(ev.annual_total_cost_idr_m / 1000.0, 2),
                "Operating Contribution (Rp B)": round(ev.annual_contribution_idr_m / 1000.0, 2),
                "Annual Revenue (Rp B)": round(ev.annual_revenue_idr_m / 1000.0, 2),
                "Operating Margin (%)": round(ev.operating_margin_pct, 2) if not math.isinf(ev.operating_margin_pct) else None,
                "CO₂ (ton/yr)": round(ev.annual_co2_ton, 1),
                "Emission Intensity (kg/TEU-km)": round(ev.emission_intensity_kg_per_teu_km, 4),
                "Total Utilization (%)": round(ev.total_slot_util_pct, 2),
                "Return Utilization (%)": round(ev.return_slot_util_pct, 2),
                "Demand Fulfillment (%)": round(ev.total_demand_fulfillment_pct, 2),
                "KPI Status": kpi_status,
                "Violated KPIs": viol_str,
                "Active Routes": rec.route_summary,
                "Fleet (Own/Cht/Lay)": rec.fleet_summary,
                "Solver Status": rec.solver_status,
                "Gap (%)": round(rec.optimality_gap_pct, 3) if rec.optimality_gap_pct is not None else None,
                "Objective Metric": round(extract_objective_value(ev, objective), 4),
            }
        )
    return pd.DataFrame(rows)


def _style_worksheet(ws) -> None:
    hdr_fill = PatternFill(start_color="0B1F3A", end_color="0B1F3A", fill_type="solid")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    for cell in ws[1]:
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for col_idx in range(1, ws.max_column + 1):
        col_ltr = get_column_letter(col_idx)
        max_len = max(
            (len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, ws.max_row + 1)),
            default=10,
        )
        ws.column_dimensions[col_ltr].width = min(max(max_len + 3, 12), 44)


def export_ranking_results_to_excel_bytes(
    dataset: KPNBDataset,
    records: list[ConfigurationRecord],
    search_summary: Optional[SearchSummary],
    objective: ObjectiveMode,
) -> bytes:
    """Export ranked configurations, operating plans, fleet assignments, and search metadata to .xlsx."""
    buf = BytesIO()
    rank_df = build_ranking_table_dataframe(records, objective)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # 1. Search Metadata
        meta_rows = [
            {"Field": "Ranking Objective", "Value": str(OBJECTIVE_METADATA[objective]["label"])},
            {"Field": "Objective Formula", "Value": str(OBJECTIVE_METADATA[objective]["formula"])},
            {"Field": "Exported Configurations", "Value": len(records)},
            {"Field": "Exported At (UTC)", "Value": utc_now_iso()},
        ]
        if search_summary is not None:
            meta_rows.extend(
                [
                    {"Field": "Dataset Name", "Value": search_summary.dataset_name},
                    {"Field": "Dataset Version", "Value": search_summary.dataset_version},
                    {"Field": "Dataset Hash", "Value": search_summary.dataset_hash},
                    {"Field": "Scenario", "Value": search_summary.scenario_name},
                    {"Field": "Feasibility Scope", "Value": search_summary.feasibility_scope},
                    {"Field": "Requested Top-N", "Value": search_summary.requested_n},
                    {"Field": "Found Count", "Value": search_summary.found_count},
                    {"Field": "Search Method", "Value": search_summary.search_method},
                    {"Field": "Solver Status", "Value": search_summary.solver_status},
                    {"Field": "Optimality Status", "Value": search_summary.optimality_status},
                    {"Field": "Execution Time (s)", "Value": round(search_summary.execution_time_sec, 3)},
                    {"Field": "Limitation / Completeness Note", "Value": search_summary.search_limitation_note},
                ]
            )
        pd.DataFrame(meta_rows).to_excel(writer, sheet_name="Search_Metadata", index=False)

        # 2. Ranked Configurations
        rank_df.to_excel(writer, sheet_name="Ranked_Configurations", index=False)

        # 3. Route Operating Plans
        route_rows = []
        for idx, rec in enumerate(records, start=1):
            ev = rec.evaluation
            for m in sorted(ev.active_modes, key=lambda x: x.route_code):
                ra = ev.fleet.route_vessel_allocation.get(m.route_code, {})
                route_rows.append(
                    {
                        "Rank": idx,
                        "Configuration ID": rec.config_id,
                        "Route": m.route_code,
                        "Corridor": "–".join(dataset.routes[m.route_code].outbound_sequence),
                        "Vessel Type": m.vessel_type,
                        "Speed (kn)": m.speed_kn,
                        "Frequency (/wk)": m.frequency_per_week,
                        "RT Days": round(m.round_trip_days, 2),
                        "1W Transit (d)": round(m.one_way_transit_days, 2),
                        "Vessels Req": m.vessels_required,
                        "Owned Assigned": ra.get("owned", 0),
                        "Chartered Assigned": ra.get("chartered", 0),
                        "Annual Fuel (t)": round(m.annual_fuel_ton, 1),
                        "Annual CO2 (t)": round(m.annual_co2_ton, 1),
                    }
                )
        pd.DataFrame(route_rows).to_excel(writer, sheet_name="Route_Plans", index=False)

        # 4. Fleet Assignments
        fleet_rows = []
        for idx, rec in enumerate(records, start=1):
            for k, fb in sorted(rec.evaluation.fleet.by_type.items()):
                fleet_rows.append(
                    {
                        "Rank": idx,
                        "Configuration ID": rec.config_id,
                        "Vessel Type": k,
                        "Required": fb.required,
                        "Owned Used": fb.owned_used,
                        "Owned Avail": fb.owned_available,
                        "Chartered": fb.chartered,
                        "Max Charter": fb.max_charter,
                        "Lay-up": fb.layup,
                        "Annual Fleet Cost (Rp B)": round(fb.annual_cost_idr_m / 1000.0, 3),
                    }
                )
        pd.DataFrame(fleet_rows).to_excel(writer, sheet_name="Fleet_Plans", index=False)

        # 5. KPI & Operational Violations
        viol_rows = []
        for idx, rec in enumerate(records, start=1):
            diags = rec.evaluation.diagnostics.all_violations
            if not diags:
                viol_rows.append(
                    {
                        "Rank": idx,
                        "Configuration ID": rec.config_id,
                        "Category": "None",
                        "Constraint": "All operational constraints & 8 KPIs satisfied",
                        "Actual": "",
                        "Limit": "",
                        "Explanation": "Fully compliant.",
                    }
                )
            else:
                for d in diags:
                    viol_rows.append(
                        {
                            "Rank": idx,
                            "Configuration ID": rec.config_id,
                            "Category": d.category,
                            "Constraint": d.name,
                            "Actual": round(d.actual_value, 4),
                            "Limit": f"{d.operator} {d.required_limit:.4f} {d.unit}".strip(),
                            "Explanation": d.explanation,
                        }
                    )
        pd.DataFrame(viol_rows).to_excel(writer, sheet_name="KPI_Violations", index=False)

        for ws in writer.book.worksheets:
            _style_worksheet(ws)

    return buf.getvalue()
