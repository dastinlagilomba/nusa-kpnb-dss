"""Vessel requirement, fleet allocation (owned/charter/lay-up), and fleet cost calculator (Appendix 2 #3 & #7)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from kpnb.config import SimulationConfig
from kpnb.data_loader import KPNBDataset


@dataclass(frozen=True)
class FleetTypeBreakdown:
    vessel_type: str
    required: int
    owned_available: int
    owned_used: int
    chartered: int
    max_charter: int
    layup: int
    daily_cost_idr_m: float
    annual_cost_idr_m: float


@dataclass(frozen=True)
class FleetSummary:
    by_type: dict[str, FleetTypeBreakdown]
    total_operating: int
    total_owned_used: int
    total_chartered: int
    total_layup: int
    annual_fleet_cost_idr_m: float
    route_vessel_allocation: dict[str, dict[str, int | str]]


def calculate_required_vessels(round_trip_days: float, frequency_per_week: int) -> int:
    """Compute required vessels for a route per Appendix 2 Formula #3: ceil(T * f / 7)."""
    if frequency_per_week <= 0:
        raise ValueError(f"frequency_per_week must be positive, got {frequency_per_week}")
    return math.ceil(round_trip_days * frequency_per_week / 7.0)


def allocate_fleet(
    dataset: KPNBDataset,
    route_requirements: list[tuple[str, str, int]],
    sim_cfg: SimulationConfig = SimulationConfig(),
    custom_owned_by_type: Optional[dict[str, int]] = None,
    custom_chartered_by_type: Optional[dict[str, int]] = None,
    custom_route_allocation: Optional[dict[str, dict[str, int]]] = None,
) -> FleetSummary:
    """
    Compute fleet deployment (owned active, chartered, lay-up) and 365-day annual fleet cost (Appendix 2 #7).

    Parameters
    ----------
    route_requirements:
        List of (route_code, vessel_type, vessels_required) for active routes.
    custom_owned_by_type / custom_chartered_by_type / custom_route_allocation:
        Optional user-supplied overrides for manual simulation. If omitted, uses optimal owned-first allocation.
    """
    params = dataset.effective_params(sim_cfg)
    req_by_type: dict[str, int] = {k: 0 for k in dataset.vessels}
    for _, vtype, n_req in route_requirements:
        req_by_type[vtype] += n_req

    # If route-level custom allocation is provided, aggregate by type
    if custom_route_allocation is not None:
        agg_own = {k: 0 for k in dataset.vessels}
        agg_cht = {k: 0 for k in dataset.vessels}
        for rcode, vtype, _ in route_requirements:
            if rcode in custom_route_allocation:
                agg_own[vtype] += int(custom_route_allocation[rcode].get("owned", 0))
                agg_cht[vtype] += int(custom_route_allocation[rcode].get("chartered", 0))
        if custom_owned_by_type is None:
            custom_owned_by_type = agg_own
        if custom_chartered_by_type is None:
            custom_chartered_by_type = agg_cht

    by_type: dict[str, FleetTypeBreakdown] = {}
    total_cost = 0.0
    total_op = 0
    total_own = 0
    total_cht = 0
    total_lay = 0

    for k, vspec in dataset.vessels.items():
        req = req_by_type[k]
        if custom_owned_by_type is not None and k in custom_owned_by_type:
            own_used = int(custom_owned_by_type[k])
        else:
            own_used = min(req, vspec.owned_fleet_count)

        if custom_chartered_by_type is not None and k in custom_chartered_by_type:
            cht = int(custom_chartered_by_type[k])
        else:
            cht = max(0, req - own_used)

        lay = max(0, vspec.owned_fleet_count - own_used)
        daily = (
            own_used * vspec.owned_fixed_cost_idr_m_per_day
            + cht * vspec.charter_cost_idr_m_per_day
            + lay * params.layup_cost_fraction * vspec.owned_fixed_cost_idr_m_per_day
        )
        annual = params.operating_days_per_year * daily

        by_type[k] = FleetTypeBreakdown(
            vessel_type=k,
            required=req,
            owned_available=vspec.owned_fleet_count,
            owned_used=own_used,
            chartered=cht,
            max_charter=vspec.max_charter_count,
            layup=lay,
            daily_cost_idr_m=daily,
            annual_cost_idr_m=annual,
        )
        total_cost += annual
        total_op += own_used + cht
        total_own += own_used
        total_cht += cht
        total_lay += lay

    # Route-level allocation (preserve custom override if provided, else deterministic owned-first)
    route_alloc: dict[str, dict[str, int | str]] = {}
    if custom_route_allocation is not None:
        for rcode, vtype, n_req in sorted(route_requirements, key=lambda x: x[0]):
            ov = custom_route_allocation.get(rcode, {})
            own_r = int(ov.get("owned", 0))
            cht_r = int(ov.get("chartered", 0))
            route_alloc[rcode] = {
                "vessel_type": vtype,
                "required": n_req,
                "total": own_r + cht_r,
                "owned": own_r,
                "chartered": cht_r,
            }
    else:
        rem_owned = {k: by_type[k].owned_used for k in dataset.vessels}
        for rcode, vtype, n_req in sorted(route_requirements, key=lambda x: x[0]):
            own_r = min(n_req, rem_owned[vtype])
            cht_r = n_req - own_r
            rem_owned[vtype] -= own_r
            route_alloc[rcode] = {
                "vessel_type": vtype,
                "required": n_req,
                "total": n_req,
                "owned": own_r,
                "chartered": cht_r,
            }

    return FleetSummary(
        by_type=by_type,
        total_operating=total_op,
        total_owned_used=total_own,
        total_chartered=total_cht,
        total_layup=total_lay,
        annual_fleet_cost_idr_m=total_cost,
        route_vessel_allocation=route_alloc,
    )
