"""Manual configuration simulator sharing the exact validated Appendix 2 calculation engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from kpnb.cargo_allocation import CargoAllocationResult, optimize_cargo_for_fixed_network
from kpnb.config import ObjectiveMode, SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.kpi_calculator import NetworkEvaluation, evaluate_network_solution
from kpnb.route_generator import RouteMode, compute_route_mode
from kpnb.vessel_calculator import allocate_fleet


@dataclass(frozen=True)
class ManualRouteConfig:
    """User-defined configuration for a single active shipping route."""

    route_code: str
    vessel_type: str
    speed_kn: float
    frequency_per_week: int
    owned_vessels: Optional[int] = None      # Optional manual owned vessel count on this route
    chartered_vessels: Optional[int] = None  # Optional manual chartered vessel count on this route


@dataclass(frozen=True)
class ManualCargoInput:
    """Optional user-defined cargo allocation (bypassing automatic LP cargo routing)."""

    od_shipped: dict[tuple[str, str], float]
    leg_loads: dict[tuple[str, str, str, str], float]
    transship_by_port: dict[str, float]


@dataclass(frozen=True)
class ManualSimulationResult:
    """Complete result from manual configuration simulation."""

    route_configs: tuple[ManualRouteConfig, ...]
    cargo_mode: str  # "automatic_lp" or "manual"
    cargo_allocation: Optional[CargoAllocationResult]
    evaluation: NetworkEvaluation


def simulate_manual_configuration(
    dataset: KPNBDataset,
    route_configs: list[ManualRouteConfig],
    sim_cfg: SimulationConfig = SimulationConfig(),
    fleet_owned_by_type: Optional[dict[str, int]] = None,
    fleet_chartered_by_type: Optional[dict[str, int]] = None,
    manual_cargo: Optional[ManualCargoInput] = None,
    auto_cargo_objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU,
    enforce_fulfillment_floors_in_auto_cargo: bool = False,
) -> ManualSimulationResult:
    """
    Evaluate ANY user-defined KPNB shipping network configuration using the EXACT SAME
    underlying route, vessel, fuel/emission, cost, and KPI calculation modules as the optimizer.

    Supports:
      - Active routes with user-specified vessel type, speed, and weekly frequency
      - Optional custom owned/chartered fleet assignment (per route or per vessel type)
      - Manual cargo flows OR automatic optimal multi-commodity cargo allocation via HiGHS LP
      - Full separation of Operational Feasibility, KPI Compliance, and Optimality Status
    """
    active_modes: list[RouteMode] = []
    custom_route_alloc: dict[str, dict[str, int]] = {}
    has_route_fleet_override = False

    for rc in route_configs:
        mode = compute_route_mode(
            dataset=dataset,
            route_code=rc.route_code,
            vessel_type=rc.vessel_type,
            speed_kn=rc.speed_kn,
            frequency_per_week=rc.frequency_per_week,
            sim_cfg=sim_cfg,
        )
        active_modes.append(mode)
        if rc.owned_vessels is not None or rc.chartered_vessels is not None:
            has_route_fleet_override = True
            own_r = int(rc.owned_vessels or 0)
            cht_r = int(rc.chartered_vessels or 0)
            custom_route_alloc[rc.route_code] = {"owned": own_r, "chartered": cht_r}

    # Fleet allocation (auto owned-first unless custom override supplied)
    route_reqs = [(m.route_code, m.vessel_type, m.vessels_required) for m in active_modes]
    fleet = allocate_fleet(
        dataset=dataset,
        route_requirements=route_reqs,
        sim_cfg=sim_cfg,
        custom_owned_by_type=fleet_owned_by_type,
        custom_chartered_by_type=fleet_chartered_by_type,
        custom_route_allocation=custom_route_alloc if has_route_fleet_override else None,
    )

    cargo_alloc_res: Optional[CargoAllocationResult] = None
    if manual_cargo is not None:
        cargo_mode = "manual"
        od_shipped = manual_cargo.od_shipped
        leg_loads = manual_cargo.leg_loads
        ts_by_port = manual_cargo.transship_by_port
    else:
        cargo_mode = "automatic_lp"
        cargo_alloc_res = optimize_cargo_for_fixed_network(
            dataset=dataset,
            active_modes=active_modes,
            sim_cfg=sim_cfg,
            objective=auto_cargo_objective,
            enforce_fulfillment_floors=enforce_fulfillment_floors_in_auto_cargo,
            fleet_override=fleet,
        )
        if not cargo_alloc_res.feasible and enforce_fulfillment_floors_in_auto_cargo:
            # Retry without fulfillment floor so the user still gets diagnostic visibility
            cargo_alloc_res = optimize_cargo_for_fixed_network(
                dataset=dataset,
                active_modes=active_modes,
                sim_cfg=sim_cfg,
                objective=auto_cargo_objective,
                enforce_fulfillment_floors=False,
                fleet_override=fleet,
            )
        od_shipped = cargo_alloc_res.od_shipped
        leg_loads = cargo_alloc_res.leg_loads
        ts_by_port = cargo_alloc_res.transship_by_port

    evaluation = evaluate_network_solution(
        dataset=dataset,
        active_modes=active_modes,
        od_shipped=od_shipped,
        leg_loads=leg_loads,
        transship_by_port=ts_by_port,
        sim_cfg=sim_cfg,
        fleet_override=fleet,
        optimality_status="manual_simulation",
    )

    return ManualSimulationResult(
        route_configs=tuple(route_configs),
        cargo_mode=cargo_mode,
        cargo_allocation=cargo_alloc_res,
        evaluation=evaluation,
    )
