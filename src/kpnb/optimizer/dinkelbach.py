"""Exact Linear & Generalized Dinkelbach Fractional MILP Solver + Top-N No-Good Cut Engine."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from kpnb.config import OBJECTIVE_METADATA, ObjectiveMode, OptimizationConfig, SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.dataset_manager import (
    CASEBOOK_DATASET_NAME,
    OptimizationProvenance,
    build_optimization_provenance,
)
from kpnb.network_evaluator import NetworkEvaluation
from kpnb.optimizer.milp_model import KPNBMILPModel, ModelDimensions, SubproblemSolveStats


@dataclass(frozen=True)
class DinkelbachIteration:
    iteration: int
    lambda_in: float
    f_lambda_val: Optional[float]
    dual_bound: Optional[float]
    lambda_out: Optional[float]
    solver_status: str
    mip_gap: Optional[float]
    solve_time_sec: float
    mip_nodes: int


@dataclass(frozen=True)
class OptimizationResult:
    rank: int
    feasible: bool
    proven_optimal: bool
    solver_status: str
    objective_mode: ObjectiveMode
    objective_value: Optional[float]               # Metric value in objective's native display unit
    fractional_lower_bound: Optional[float]        # Certified dual bound on objective (LB for min, UB for max)
    fractional_optimality_gap_pct: Optional[float] # Certified % gap on objective
    total_solve_time_sec: float
    dinkelbach_iterations: tuple[DinkelbachIteration, ...]
    active_mode_indices: frozenset[int]
    evaluation: Optional[NetworkEvaluation]
    diagnostics: dict


@dataclass(frozen=True)
class TopKOptimizationReport:
    requested_k: int
    found_count: int
    model_dimensions: ModelDimensions
    solutions: tuple[OptimizationResult, ...]
    total_wall_time_sec: float
    provenance: Optional[OptimizationProvenance] = None
    search_completeness: str = "bounded_milp"      # "exhaustive" | "exact_top_n" | "bounded_milp"
    terminated_reason: str = "requested_k_reached" # "requested_k_reached" | "space_exhausted" | "time_budget_reached"


def extract_objective_value(ev: NetworkEvaluation, mode: ObjectiveMode) -> float:
    """Return the exact calculated metric value corresponding to an ObjectiveMode."""
    if mode == ObjectiveMode.MIN_COST_PER_TEU:
        return ev.cost_per_teu_idr_m
    if mode == ObjectiveMode.MIN_TOTAL_COST:
        return ev.annual_total_cost_idr_m
    if mode == ObjectiveMode.MAX_CONTRIBUTION:
        return ev.annual_contribution_idr_m
    if mode == ObjectiveMode.MAX_REVENUE:
        return ev.annual_revenue_idr_m
    if mode == ObjectiveMode.MAX_OPERATING_MARGIN:
        return ev.operating_margin_pct
    if mode == ObjectiveMode.MAX_TOTAL_SLOT_UTIL:
        return ev.total_slot_util_pct
    if mode == ObjectiveMode.MAX_RETURN_SLOT_UTIL:
        return ev.return_slot_util_pct
    if mode == ObjectiveMode.MAX_DEMAND_FULFILLMENT:
        return ev.total_demand_fulfillment_pct
    if mode == ObjectiveMode.MIN_CO2_EMISSIONS:
        return ev.annual_co2_ton
    if mode == ObjectiveMode.MIN_EMISSION_INTENSITY:
        return ev.emission_intensity_kg_per_teu_km
    raise ValueError(f"Unsupported objective mode: {mode}")


def _fractional_spec(model: KPNBMILPModel, mode: ObjectiveMode) -> dict:
    """
    Build exact numerator/denominator linear expression coefficients, optimization sense,
    initial lambda, denominator bounds [D_min, D_max], and display scale factor for any
    of the 5 fractional objectives.
    """
    weeks = float(model.params.operating_weeks_per_year)
    nm_to_km = float(model.params.nm_to_km_conversion)
    max_annual_teu = sum(model.demand.values()) * weeks
    min_ful = (
        model.dataset.kpi_targets.min_total_demand_fulfillment
        if model.sim_cfg.enforce_kpi_targets
        else 0.05
    )

    if mode == ObjectiveMode.MIN_COST_PER_TEU:
        # min C_total / Q_annual  (unit: Rp M/TEU)
        return {
            "num": {model.c_total_idx: 1.0},
            "den": {model.q_annual_idx: 1.0},
            "sense": "min",
            "init_lam": float(model.dataset.kpi_targets.max_cost_per_teu_idr_m),
            "d_min": max(min_ful * max_annual_teu, 1.0),
            "d_max": max(max_annual_teu, 1.0),
            "display_scale": 1.0,
            "tol": max(model.opt_cfg.dinkelbach_tol, 1e-6),
        }

    if mode == ObjectiveMode.MAX_OPERATING_MARGIN:
        # max (Rev_annual - C_total) / Rev_annual  (display_scale = 100 -> %)
        max_rev = weeks * sum(model.demand[od] * model.dataset.tariff_idr_m[od] for od in model.dataset.od_pairs)
        return {
            "num": {model.rev_annual_idx: 1.0, model.c_total_idx: -1.0},
            "den": {model.rev_annual_idx: 1.0},
            "sense": "max",
            "init_lam": 0.0,
            "d_min": max(min_ful * max_rev * 0.5, 1.0),
            "d_max": max(max_rev, 1.0),
            "display_scale": 100.0,
            "tol": max(model.opt_cfg.dinkelbach_tol, 1e-4),
        }

    if mode == ObjectiveMode.MAX_TOTAL_SLOT_UTIL:
        # max Tot_load_nm / Tot_cap_nm  (display_scale = 100 -> %)
        min_cap = min((m.weekly_nominal_slot_nm_round_trip for m in model.modes), default=1.0)
        max_cap = sum(
            max(model.modes[i].weekly_nominal_slot_nm_round_trip for i in idxs)
            for idxs in model.modes_by_route.values()
            if idxs
        )
        return {
            "num": {model.tot_load_nm_idx: 1.0},
            "den": {model.tot_cap_nm_idx: 1.0},
            "sense": "max",
            "init_lam": float(model.dataset.kpi_targets.min_total_slot_util),
            "d_min": max(min_cap, 1.0),
            "d_max": max(max_cap, 1.0),
            "display_scale": 100.0,
            "tol": max(model.opt_cfg.dinkelbach_tol, 1e-4),
        }

    if mode == ObjectiveMode.MAX_RETURN_SLOT_UTIL:
        # max Ret_load_nm / Ret_cap_nm  (display_scale = 100 -> %)
        min_cap = min((m.weekly_nominal_slot_nm_one_way for m in model.modes), default=1.0)
        max_cap = sum(
            max(model.modes[i].weekly_nominal_slot_nm_one_way for i in idxs)
            for idxs in model.modes_by_route.values()
            if idxs
        )
        return {
            "num": {model.ret_load_nm_idx: 1.0},
            "den": {model.ret_cap_nm_idx: 1.0},
            "sense": "max",
            "init_lam": float(model.dataset.kpi_targets.min_return_slot_util),
            "d_min": max(min_cap, 1.0),
            "d_max": max(max_cap, 1.0),
            "display_scale": 100.0,
            "tol": max(model.opt_cfg.dinkelbach_tol, 1e-4),
        }

    if mode == ObjectiveMode.MIN_EMISSION_INTENSITY:
        # min (1000 * CO2_annual) / Direct_TEU_km  (unit: kg CO2/TEU-km)
        max_dtkm = weeks * nm_to_km * sum(
            model.demand[od] * float(model.dataset.distance_nm[od]) for od in model.dataset.od_pairs
        )
        return {
            "num": {model.co2_annual_idx: 1000.0},
            "den": {model.direct_teu_km_idx: 1.0},
            "sense": "min",
            "init_lam": float(model.dataset.kpi_targets.max_emission_intensity_kg_per_teu_km),
            "d_min": max(min_ful * max_dtkm * 0.5, 1.0),
            "d_max": max(max_dtkm, 1.0),
            "display_scale": 1.0,
            "tol": max(model.opt_cfg.dinkelbach_tol, 1e-4),
        }

    raise ValueError(f"Objective {mode} is not a fractional objective.")


def _eval_linear_expr(coeffs: dict[int, float], sol_vec: list[float]) -> float:
    return sum(c * sol_vec[idx] for idx, c in coeffs.items())


def _combine_dinkelbach_coeffs(
    num: dict[int, float],
    den: dict[int, float],
    lam: float,
) -> dict[int, float]:
    out = dict(num)
    for col, coeff in den.items():
        out[col] = out.get(col, 0.0) - lam * coeff
    return out


def _solve_single_fractional_dinkelbach(
    model: KPNBMILPModel,
    rank: int,
    initial_lambda: Optional[float] = None,
    deadline: Optional[float] = None,
) -> OptimizationResult:
    """
    Generalized Exact Dinkelbach Fractional MILP Solver for both min and max ratios:
      min_{u in F} N(u) / D(u)   or   max_{u in F} N(u) / D(u)   (D(u) > 0)

    Maintains rigorous certified global dual bounds and never claims proven optimality
    unless HiGHS proves the fixed-lambda subproblem optimal AT the candidate's own ratio
    with dual bound confirming zero further improvement.
    """
    t0 = time.perf_counter()
    opt_cfg = model.opt_cfg
    mode = opt_cfg.objective
    spec = _fractional_spec(model, mode)

    num_c: dict[int, float] = spec["num"]
    den_c: dict[int, float] = spec["den"]
    sense: str = spec["sense"]
    d_min: float = spec["d_min"]
    d_max: float = spec["d_max"]
    scale: float = spec["display_scale"]
    tol: float = spec["tol"]

    lam = float(initial_lambda) if initial_lambda is not None else float(spec["init_lam"])

    history: list[DinkelbachIteration] = []
    best_sol_vec: Optional[list[float]] = None
    best_lam: Optional[float] = None
    best_dual_bound_ratio: Optional[float] = None
    proven_opt = False
    last_status = "Unknown"

    for it in range(1, opt_cfg.dinkelbach_max_iter + 1):
        if deadline is not None:
            rem = deadline - time.perf_counter()
            if rem <= 0.15:
                if best_sol_vec is None:
                    last_status = "Time limit"
                break
            model.set_time_limit(min(opt_cfg.time_limit_sec, rem))

        obj_coeffs = _combine_dinkelbach_coeffs(num_c, den_c, lam)
        model.set_linear_objective(obj_coeffs, sense=sense)
        stats, sol_vec = model.solve()
        last_status = stats.model_status

        if not stats.feasible or sol_vec is None:
            history.append(
                DinkelbachIteration(
                    iteration=it,
                    lambda_in=lam * scale,
                    f_lambda_val=None,
                    dual_bound=None,
                    lambda_out=None,
                    solver_status=stats.model_status,
                    mip_gap=None,
                    solve_time_sec=stats.solve_time_sec,
                    mip_nodes=stats.mip_nodes,
                )
            )
            if best_sol_vec is None:
                return OptimizationResult(
                    rank=rank,
                    feasible=False,
                    proven_optimal=False,
                    solver_status=stats.model_status,
                    objective_mode=mode,
                    objective_value=None,
                    fractional_lower_bound=None,
                    fractional_optimality_gap_pct=None,
                    total_solve_time_sec=time.perf_counter() - t0,
                    dinkelbach_iterations=tuple(history),
                    active_mode_indices=frozenset(),
                    evaluation=None,
                    diagnostics={},
                )
            break

        n_val = _eval_linear_expr(num_c, sol_vec)
        d_val = _eval_linear_expr(den_c, sol_vec)
        if d_val <= 1e-9:
            break
        new_lam = n_val / d_val
        f_val = stats.objective_value if stats.objective_value is not None else (n_val - lam * d_val)

        # Certified global dual bound on the ratio N(u)/D(u)
        if stats.dual_bound is not None:
            if sense == "min":
                # For all u: N(u) - lam*D(u) >= DB  =>  N/D >= lam + DB/D
                iter_bound = lam + (
                    stats.dual_bound / max(d_min, 1e-9)
                    if stats.dual_bound <= 0.0
                    else stats.dual_bound / max(d_max, 1e-9)
                )
                if best_dual_bound_ratio is None or iter_bound > best_dual_bound_ratio:
                    best_dual_bound_ratio = iter_bound
            else:
                # For all u: N(u) - lam*D(u) <= DB  =>  N/D <= lam + DB/D
                iter_bound = lam + (
                    stats.dual_bound / max(d_min, 1e-9)
                    if stats.dual_bound >= 0.0
                    else stats.dual_bound / max(d_max, 1e-9)
                )
                if best_dual_bound_ratio is None or iter_bound < best_dual_bound_ratio:
                    best_dual_bound_ratio = iter_bound

        history.append(
            DinkelbachIteration(
                iteration=it,
                lambda_in=lam * scale,
                f_lambda_val=f_val,
                dual_bound=stats.dual_bound,
                lambda_out=new_lam * scale,
                solver_status=stats.model_status,
                mip_gap=stats.mip_gap,
                solve_time_sec=stats.solve_time_sec,
                mip_nodes=stats.mip_nodes,
            )
        )

        is_better = (
            best_lam is None
            or (sense == "min" and new_lam < best_lam - 1e-12)
            or (sense == "max" and new_lam > best_lam + 1e-12)
        )
        if is_better:
            best_lam = new_lam
            best_sol_vec = sol_vec

        # Strict Dinkelbach global optimality proof:
        # Must check BOTH: (1) HiGHS proved subproblem optimal with dual bound confirming <=0 / >=0,
        # AND (2) we did not start on the wrong side of the optimal ratio (checked via abs(best_lam - lam) or f_val sign).
        strict_gap_zero = opt_cfg.mip_rel_gap <= 1e-12
        if sense == "min":
            verified_at_best = (best_lam is not None) and (abs(lam - best_lam) <= 1e-7 or f_val <= tol)
            if stats.proven_optimal and strict_gap_zero and verified_at_best and f_val >= -tol:
                if stats.dual_bound is None or stats.dual_bound >= -tol:
                    proven_opt = True
                    best_dual_bound_ratio = best_lam
                    break
            # If MIP gap tolerance > 0 was requested and F(lam) is already within tolerance at best_lam, stop
            if stats.proven_optimal and not strict_gap_zero and verified_at_best and f_val >= -tol:
                break
            if not stats.proven_optimal:
                if new_lam < lam - 1e-9:
                    lam = new_lam
                    continue
                break
            if abs(new_lam - lam) <= 1e-9:
                if strict_gap_zero and (stats.dual_bound is None or stats.dual_bound >= -tol):
                    proven_opt = True
                    best_dual_bound_ratio = best_lam
                break
            lam = new_lam
        else:
            verified_at_best = (best_lam is not None) and (abs(lam - best_lam) <= 1e-7 or f_val >= -tol)
            if stats.proven_optimal and strict_gap_zero and verified_at_best and f_val <= tol:
                if stats.dual_bound is None or stats.dual_bound <= tol:
                    proven_opt = True
                    best_dual_bound_ratio = best_lam
                    break
            if stats.proven_optimal and not strict_gap_zero and verified_at_best and f_val <= tol:
                break
            if not stats.proven_optimal:
                if new_lam > lam + 1e-9:
                    lam = new_lam
                    continue
                break
            if abs(new_lam - lam) <= 1e-9:
                if strict_gap_zero and (stats.dual_bound is None or stats.dual_bound <= tol):
                    proven_opt = True
                    best_dual_bound_ratio = best_lam
                break
            lam = new_lam

    if best_sol_vec is None or best_lam is None:
        return OptimizationResult(
            rank=rank,
            feasible=False,
            proven_optimal=False,
            solver_status=last_status,
            objective_mode=mode,
            objective_value=None,
            fractional_lower_bound=None,
            fractional_optimality_gap_pct=None,
            total_solve_time_sec=time.perf_counter() - t0,
            dinkelbach_iterations=tuple(history),
            active_mode_indices=frozenset(),
            evaluation=None,
            diagnostics={},
        )

    opt_tag = "proven_optimal" if proven_opt else "feasible_incumbent"
    active_indices, evaluation, diagnostics = model.extract_solution(
        best_sol_vec, optimality_status=opt_tag
    )
    obj_val = extract_objective_value(evaluation, mode)

    if proven_opt:
        gap_pct = 0.0
        bound_out = obj_val
    elif best_dual_bound_ratio is not None:
        bound_scaled = best_dual_bound_ratio * scale
        if sense == "min":
            bound_out = min(bound_scaled, obj_val)
            gap_pct = (
                max(0.0, 100.0 * (obj_val - bound_out) / abs(obj_val))
                if abs(obj_val) > 1e-9
                else None
            )
        else:
            bound_out = max(bound_scaled, obj_val)
            gap_pct = (
                max(0.0, 100.0 * (bound_out - obj_val) / max(abs(bound_out), abs(obj_val), 1e-9))
                if max(abs(bound_out), abs(obj_val)) > 1e-9
                else None
            )
    else:
        bound_out = None
        gap_pct = None

    return OptimizationResult(
        rank=rank,
        feasible=True,
        proven_optimal=proven_opt,
        solver_status="Optimal (Dinkelbach proven)" if proven_opt else f"Feasible ({last_status})",
        objective_mode=mode,
        objective_value=obj_val,
        fractional_lower_bound=bound_out,
        fractional_optimality_gap_pct=gap_pct,
        total_solve_time_sec=time.perf_counter() - t0,
        dinkelbach_iterations=tuple(history),
        active_mode_indices=frozenset(active_indices),
        evaluation=evaluation,
        diagnostics=diagnostics,
    )


def _solve_single_linear_mode(
    model: KPNBMILPModel,
    rank: int,
    deadline: Optional[float] = None,
) -> OptimizationResult:
    """Solve any of the 5 exact linear MILP objectives."""
    t0 = time.perf_counter()
    mode = model.opt_cfg.objective

    if deadline is not None:
        rem = deadline - time.perf_counter()
        if rem <= 0.15:
            return OptimizationResult(
                rank=rank,
                feasible=False,
                proven_optimal=False,
                solver_status="Time limit",
                objective_mode=mode,
                objective_value=None,
                fractional_lower_bound=None,
                fractional_optimality_gap_pct=None,
                total_solve_time_sec=time.perf_counter() - t0,
                dinkelbach_iterations=(),
                active_mode_indices=frozenset(),
                evaluation=None,
                diagnostics={},
            )
        model.set_time_limit(min(model.opt_cfg.time_limit_sec, rem))

    scale_dual = 1.0
    if mode == ObjectiveMode.MIN_TOTAL_COST:
        model.set_linear_objective({model.c_total_idx: 1.0}, sense="min")
    elif mode == ObjectiveMode.MAX_CONTRIBUTION:
        model.set_linear_objective({model.rev_annual_idx: 1.0, model.c_total_idx: -1.0}, sense="max")
    elif mode == ObjectiveMode.MAX_REVENUE:
        model.set_linear_objective({model.rev_annual_idx: 1.0}, sense="max")
    elif mode == ObjectiveMode.MAX_DEMAND_FULFILLMENT:
        model.set_linear_objective({model.q_annual_idx: 1.0}, sense="max")
        tot_annual_dem = sum(model.demand.values()) * float(model.params.operating_weeks_per_year)
        scale_dual = 100.0 / tot_annual_dem if tot_annual_dem > 0 else 1.0
    elif mode == ObjectiveMode.MIN_CO2_EMISSIONS:
        model.set_linear_objective({model.co2_annual_idx: 1.0}, sense="min")
    else:
        raise ValueError(f"Unsupported linear objective mode: {mode}")

    stats, sol_vec = model.solve()
    if not stats.feasible or sol_vec is None:
        return OptimizationResult(
            rank=rank,
            feasible=False,
            proven_optimal=False,
            solver_status=stats.model_status,
            objective_mode=mode,
            objective_value=None,
            fractional_lower_bound=None,
            fractional_optimality_gap_pct=None,
            total_solve_time_sec=time.perf_counter() - t0,
            dinkelbach_iterations=(),
            active_mode_indices=frozenset(),
            evaluation=None,
            diagnostics={},
        )

    strict_opt = bool(stats.proven_optimal and model.opt_cfg.mip_rel_gap <= 1e-12)
    opt_tag = "proven_optimal" if strict_opt else "feasible_incumbent"
    active_indices, evaluation, diagnostics = model.extract_solution(
        sol_vec, optimality_status=opt_tag
    )
    obj_val = extract_objective_value(evaluation, mode)
    dual_scaled = (stats.dual_bound * scale_dual) if stats.dual_bound is not None else None
    gap_pct = 0.0 if strict_opt else ((100.0 * stats.mip_gap) if stats.mip_gap is not None else None)

    return OptimizationResult(
        rank=rank,
        feasible=True,
        proven_optimal=strict_opt,
        solver_status="Optimal" if strict_opt else f"Feasible ({stats.model_status})",
        objective_mode=mode,
        objective_value=obj_val,
        fractional_lower_bound=dual_scaled,
        fractional_optimality_gap_pct=gap_pct,
        total_solve_time_sec=time.perf_counter() - t0,
        dinkelbach_iterations=(),
        active_mode_indices=frozenset(active_indices),
        evaluation=evaluation,
        diagnostics=diagnostics,
    )


def solve_kpnb_optimization(
    dataset: KPNBDataset,
    sim_cfg: SimulationConfig = SimulationConfig(),
    opt_cfg: OptimizationConfig = OptimizationConfig(),
) -> OptimizationResult:
    """Solve for the single best feasible KPNB operating configuration."""
    report = solve_top_k_configurations(dataset, k=1, sim_cfg=sim_cfg, opt_cfg=opt_cfg)
    if report.found_count == 0:
        return OptimizationResult(
            rank=1,
            feasible=False,
            proven_optimal=False,
            solver_status="Infeasible",
            objective_mode=opt_cfg.objective,
            objective_value=None,
            fractional_lower_bound=None,
            fractional_optimality_gap_pct=None,
            total_solve_time_sec=report.total_wall_time_sec,
            dinkelbach_iterations=(),
            active_mode_indices=frozenset(),
            evaluation=None,
            diagnostics={},
        )
    return report.solutions[0]


def solve_top_k_configurations(
    dataset: KPNBDataset,
    k: int = 2,
    sim_cfg: SimulationConfig = SimulationConfig(),
    opt_cfg: OptimizationConfig = OptimizationConfig(),
    dataset_name: str = CASEBOOK_DATASET_NAME,
    dataset_version: int = 1,
    total_time_budget_sec: Optional[float] = None,
) -> TopKOptimizationReport:
    """
    Find up to k DISTINCT feasible operating configurations for ANY of the 10 supported
    objectives using iterative no-good cuts over binary route-mode decisions.

    Each successive solution is forced to differ in at least one material operating decision
    (route activation, vessel type, sailing speed, or sailing frequency). Cargo-only
    reallocations are never counted as distinct operating configurations.
    """
    t0 = time.perf_counter()
    deadline = (t0 + float(total_time_budget_sec)) if total_time_budget_sec is not None else None
    provenance = build_optimization_provenance(
        ds=dataset,
        dataset_name=dataset_name,
        dataset_version=dataset_version,
        objective=opt_cfg.objective.value,
        fuel_rate_mode=sim_cfg.fuel_rate_mode.value,
    )
    model = KPNBMILPModel(dataset=dataset, sim_cfg=sim_cfg, opt_cfg=opt_cfg)
    solutions: list[OptimizationResult] = []
    is_fractional = bool(OBJECTIVE_METADATA[opt_cfg.objective]["is_fractional"])

    terminated_reason = "requested_k_reached"
    exhausted_proven = False
    prev_ratio: Optional[float] = None
    display_scale = (
        100.0
        if opt_cfg.objective
        in (
            ObjectiveMode.MAX_OPERATING_MARGIN,
            ObjectiveMode.MAX_TOTAL_SLOT_UTIL,
            ObjectiveMode.MAX_RETURN_SLOT_UTIL,
        )
        else 1.0
    )

    for rank in range(1, k + 1):
        if deadline is not None and (deadline - time.perf_counter()) <= 0.15:
            terminated_reason = "time_budget_reached"
            break

        if is_fractional:
            res = _solve_single_fractional_dinkelbach(
                model,
                rank=rank,
                initial_lambda=prev_ratio,
                deadline=deadline,
            )
        else:
            res = _solve_single_linear_mode(model, rank=rank, deadline=deadline)

        if not res.feasible:
            if "infeasible" in res.solver_status.lower():
                terminated_reason = "space_exhausted"
                exhausted_proven = True
            elif "time" in res.solver_status.lower():
                terminated_reason = "time_budget_reached"
            else:
                terminated_reason = "solver_no_further_solution"
            break

        solutions.append(res)
        if is_fractional and res.objective_value is not None:
            prev_ratio = float(res.objective_value) / display_scale
        if rank < k:
            model.add_no_good_cut(set(res.active_mode_indices))

    all_proven = bool(solutions) and all(s.proven_optimal for s in solutions)
    if exhausted_proven and (not solutions or all_proven):
        completeness = "exhaustive"
    elif len(solutions) == k and all_proven:
        completeness = "exact_top_n"
    else:
        completeness = "bounded_milp"

    return TopKOptimizationReport(
        requested_k=k,
        found_count=len(solutions),
        model_dimensions=model.dimensions,
        solutions=tuple(solutions),
        total_wall_time_sec=time.perf_counter() - t0,
        provenance=provenance,
        search_completeness=completeness,
        terminated_reason=terminated_reason,
    )
