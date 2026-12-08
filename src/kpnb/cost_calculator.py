"""Financial cost and revenue calculator (Appendix 2 Formulas #6–#9, #11–#12)."""

from __future__ import annotations

from dataclasses import dataclass

from kpnb.config import SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.route_generator import RouteMode
from kpnb.vessel_calculator import FleetSummary


@dataclass(frozen=True)
class CostRevenueBreakdown:
    annual_fleet_cost_idr_m: float
    annual_fuel_cost_idr_m: float
    annual_port_call_cost_idr_m: float
    annual_od_handling_cost_idr_m: float
    annual_transshipment_cost_idr_m: float
    annual_handling_and_ts_cost_idr_m: float
    annual_total_cost_idr_m: float
    annual_revenue_idr_m: float
    annual_contribution_idr_m: float
    cost_per_teu_idr_m: float


def calculate_annual_port_call_cost(active_modes: list[RouteMode]) -> float:
    """Sum annual port call costs across active routes (Appendix 2 Formula #8)."""
    return sum(m.annual_port_call_cost_idr_m for m in active_modes)


def calculate_annual_fuel_cost(active_modes: list[RouteMode]) -> float:
    """Sum annual fuel costs across active routes (Appendix 2 Formula #6)."""
    return sum(m.annual_fuel_cost_idr_m for m in active_modes)


def calculate_annual_handling_and_ts_cost(
    dataset: KPNBDataset,
    od_shipped: dict[tuple[str, str], float],
    transship_by_port: dict[str, float],
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> tuple[float, float, float]:
    """
    Compute (annual_od_handling, annual_transshipment, annual_total_handling_and_ts)
    in Rp million/year per Appendix 2 Formula #9.
    """
    params = dataset.effective_params(sim_cfg)
    weeks = params.operating_weeks_per_year

    weekly_od_handling = sum(
        od_shipped.get((o, d), 0.0)
        * (dataset.ports[o].handling_cost_idr_m + dataset.ports[d].handling_cost_idr_m)
        for o, d in dataset.od_pairs
    )
    weekly_ts = sum(
        transship_by_port.get(p, 0.0)
        * (2.0 * dataset.ports[p].handling_cost_idr_m + params.transshipment_surcharge_idr_m)
        for p in dataset.port_order
    )
    ann_od = weekly_od_handling * weeks
    ann_ts = weekly_ts * weeks
    return ann_od, ann_ts, ann_od + ann_ts


def calculate_annual_revenue(
    dataset: KPNBDataset,
    od_shipped: dict[tuple[str, str], float],
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> float:
    """Compute annual freight revenue in Rp million/year (Appendix 2 Formula #11)."""
    weeks = dataset.effective_params(sim_cfg).operating_weeks_per_year
    return sum(od_shipped.get(od, 0.0) * dataset.tariff_idr_m[od] for od in dataset.od_pairs) * weeks


def calculate_cost_revenue_breakdown(
    dataset: KPNBDataset,
    active_modes: list[RouteMode],
    fleet: FleetSummary,
    od_shipped: dict[tuple[str, str], float],
    transship_by_port: dict[str, float],
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> CostRevenueBreakdown:
    """Compute complete financial breakdown and KPI 1 (Cost per TEU)."""
    weeks = dataset.effective_params(sim_cfg).operating_weeks_per_year
    fleet_cost = fleet.annual_fleet_cost_idr_m
    fuel_cost = calculate_annual_fuel_cost(active_modes)
    call_cost = calculate_annual_port_call_cost(active_modes)
    ann_od_h, ann_ts_h, ann_hand_ts = calculate_annual_handling_and_ts_cost(
        dataset, od_shipped, transship_by_port, sim_cfg
    )
    total_cost = fleet_cost + fuel_cost + call_cost + ann_hand_ts
    revenue = calculate_annual_revenue(dataset, od_shipped, sim_cfg)
    contribution = revenue - total_cost

    annual_teu = sum(od_shipped.get(od, 0.0) for od in dataset.od_pairs) * weeks
    cost_per_teu = total_cost / annual_teu if annual_teu > 0.0 else float("inf")

    return CostRevenueBreakdown(
        annual_fleet_cost_idr_m=fleet_cost,
        annual_fuel_cost_idr_m=fuel_cost,
        annual_port_call_cost_idr_m=call_cost,
        annual_od_handling_cost_idr_m=ann_od_h,
        annual_transshipment_cost_idr_m=ann_ts_h,
        annual_handling_and_ts_cost_idr_m=ann_hand_ts,
        annual_total_cost_idr_m=total_cost,
        annual_revenue_idr_m=revenue,
        annual_contribution_idr_m=contribution,
        cost_per_teu_idr_m=cost_per_teu,
    )
