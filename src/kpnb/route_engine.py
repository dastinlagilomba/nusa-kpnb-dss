"""Compatibility shim re-exporting route_generator and vessel_calculator."""

from kpnb.route_generator import (
    RouteMode,
    calculate_one_way_transit_time,
    calculate_round_trip_time,
    calculate_route_distances,
    compute_route_mode,
    enumerate_feasible_modes,
)
from kpnb.vessel_calculator import (
    FleetSummary,
    FleetTypeBreakdown,
    allocate_fleet,
    calculate_required_vessels,
)


def compute_fleet_summary(dataset, active_modes, sim_cfg=None):
    from kpnb.config import SimulationConfig

    cfg = sim_cfg if sim_cfg is not None else SimulationConfig()
    reqs = [(m.route_code, m.vessel_type, m.vessels_required) for m in active_modes]
    return allocate_fleet(dataset, reqs, cfg)


__all__ = [
    "RouteMode",
    "FleetSummary",
    "FleetTypeBreakdown",
    "calculate_route_distances",
    "calculate_round_trip_time",
    "calculate_one_way_transit_time",
    "calculate_required_vessels",
    "compute_route_mode",
    "enumerate_feasible_modes",
    "allocate_fleet",
    "compute_fleet_summary",
]
