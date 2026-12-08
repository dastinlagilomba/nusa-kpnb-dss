"""Candidate route generator and voyage kinematics calculator (Appendix 2 Formulas #1–#4, #8, #16)."""

from __future__ import annotations

from dataclasses import dataclass

from kpnb.config import SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.emissions_calculator import calculate_route_fuel_and_emissions
from kpnb.vessel_calculator import calculate_required_vessels


@dataclass(frozen=True)
class RouteMode:
    """Precomputed exact parameters for one valid (route, vessel, speed, frequency) combination."""

    route_code: str
    vessel_type: str
    speed_kn: float
    frequency_per_week: int

    # Appendix 2 #1–#4
    one_way_distance_nm: int
    round_trip_distance_nm: int
    sea_hours_per_rt: float
    port_hours_per_rt: float
    round_trip_days: float
    vessels_required: int
    one_way_sea_hours: float
    one_way_port_hours: float
    one_way_transit_days: float
    transit_compliant: bool

    # Appendix 2 #5–#6, #8
    sea_fuel_rate_tpd: float
    fuel_per_rt_ton: float
    annual_fuel_ton: float
    annual_fuel_cost_idr_m: float
    annual_co2_ton: float
    port_call_cost_per_rt_idr_m: float
    annual_port_call_cost_idr_m: float

    # Capacity & Slot Supply (Appendix 2 #10, #13, #16)
    nominal_leg_capacity_teu: float
    effective_leg_capacity_teu: float
    weekly_nominal_slot_nm_one_way: float
    weekly_nominal_slot_nm_round_trip: float
    weekly_calls_by_port: dict[str, int]

    @property
    def mode_key(self) -> tuple[str, str, float, int]:
        return (self.route_code, self.vessel_type, self.speed_kn, self.frequency_per_week)


def calculate_route_distances(dataset: KPNBDataset, route_code: str) -> tuple[int, int]:
    """Compute (one_way_distance_nm, round_trip_distance_nm) per Appendix 2 Formula #1."""
    route = dataset.routes[route_code]
    one_way = sum(dataset.distance_nm[(u, w)] for u, w in route.outbound_legs)
    return one_way, 2 * one_way


def calculate_round_trip_time(
    dataset: KPNBDataset,
    route_code: str,
    vessel_type: str,
    speed_kn: float,
) -> tuple[float, float, float]:
    """Compute (sea_hours_rt, port_hours_rt, round_trip_days) per Appendix 2 Formula #2."""
    route = dataset.routes[route_code]
    _, rt_dist = calculate_route_distances(dataset, route_code)
    calls_rt = route.calls_per_round_trip
    port_hrs_rt = 0.0
    for p in route.outbound_sequence:
        h = dataset.port_handling_hours[(vessel_type, p)]
        if h is None:
            raise ValueError(f"Vessel {vessel_type} cannot call at port {p} on route {route_code}")
        port_hrs_rt += calls_rt[p] * h
    sea_hrs_rt = rt_dist / speed_kn
    rt_days = (sea_hrs_rt + port_hrs_rt) / 24.0
    return sea_hrs_rt, port_hrs_rt, rt_days


def calculate_one_way_transit_time(
    dataset: KPNBDataset,
    route_code: str,
    vessel_type: str,
    speed_kn: float,
) -> tuple[float, float, float]:
    """Compute (one_way_sea_hours, one_way_port_hours, one_way_transit_days) per Appendix 2 Formula #4."""
    route = dataset.routes[route_code]
    one_way_dist, _ = calculate_route_distances(dataset, route_code)
    one_way_port_hrs = 0.0
    for p in route.outbound_sequence:
        h = dataset.port_handling_hours[(vessel_type, p)]
        if h is None:
            raise ValueError(f"Vessel {vessel_type} cannot call at port {p} on route {route_code}")
        one_way_port_hrs += h
    one_way_sea_hrs = one_way_dist / speed_kn
    return one_way_sea_hrs, one_way_port_hrs, (one_way_sea_hrs + one_way_port_hrs) / 24.0


def compute_route_mode(
    dataset: KPNBDataset,
    route_code: str,
    vessel_type: str,
    speed_kn: float,
    frequency_per_week: int,
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> RouteMode:
    """Build a complete precomputed RouteMode using Appendix 2 formulas #1–#8 & #16."""
    route = dataset.routes[route_code]
    if vessel_type not in route.allowed_vessel_types:
        raise ValueError(f"Vessel type {vessel_type} is not permitted on route {route_code}")
    if frequency_per_week not in dataset.allowed_frequencies:
        raise ValueError(f"Frequency {frequency_per_week} is not in {dataset.allowed_frequencies}")
    for p in route.outbound_sequence:
        if vessel_type in dataset.ports[p].restricted_vessel_types:
            raise ValueError(
                f"Vessel type {vessel_type} is restricted at port {p} on route {route_code}"
            )

    vessel = dataset.vessels[vessel_type]
    params = dataset.effective_params(sim_cfg)
    max_transit = dataset.effective_max_transit_days(sim_cfg)

    one_way_dist, rt_dist = calculate_route_distances(dataset, route_code)
    sea_hrs_rt, port_hrs_rt, rt_days = calculate_round_trip_time(
        dataset, route_code, vessel_type, speed_kn
    )
    n_vessels = calculate_required_vessels(rt_days, frequency_per_week)
    ow_sea_hrs, ow_port_hrs, ow_transit_days = calculate_one_way_transit_time(
        dataset, route_code, vessel_type, speed_kn
    )
    transit_ok = ow_transit_days <= max_transit + 1e-9

    fe = calculate_route_fuel_and_emissions(
        dataset=dataset,
        vessel_type=vessel_type,
        speed_kn=speed_kn,
        frequency_per_week=frequency_per_week,
        sea_hours_per_rt=sea_hrs_rt,
        port_hours_per_rt=port_hrs_rt,
        sim_cfg=sim_cfg,
    )
    annual_fuel_cost = fe.annual_fuel_ton * params.fuel_price_idr_m_per_ton

    calls_rt = route.calls_per_round_trip
    call_cost_rt = sum(
        calls_rt[p] * vessel.base_port_call_cost_idr_m * dataset.ports[p].port_call_cost_factor
        for p in route.outbound_sequence
    )
    annual_call_cost = call_cost_rt * frequency_per_week * params.operating_weeks_per_year

    nom_cap = float(vessel.capacity_teu * frequency_per_week)
    eff_cap = params.max_slot_utilization_fraction * nom_cap
    slot_nm_1w = nom_cap * one_way_dist
    slot_nm_rt = nom_cap * rt_dist
    weekly_calls = {p: calls_rt[p] * frequency_per_week for p in route.outbound_sequence}

    return RouteMode(
        route_code=route_code,
        vessel_type=vessel_type,
        speed_kn=speed_kn,
        frequency_per_week=frequency_per_week,
        one_way_distance_nm=one_way_dist,
        round_trip_distance_nm=rt_dist,
        sea_hours_per_rt=sea_hrs_rt,
        port_hours_per_rt=port_hrs_rt,
        round_trip_days=rt_days,
        vessels_required=n_vessels,
        one_way_sea_hours=ow_sea_hrs,
        one_way_port_hours=ow_port_hrs,
        one_way_transit_days=ow_transit_days,
        transit_compliant=transit_ok,
        sea_fuel_rate_tpd=fe.sea_fuel_rate_tpd,
        fuel_per_rt_ton=fe.fuel_per_rt_ton,
        annual_fuel_ton=fe.annual_fuel_ton,
        annual_fuel_cost_idr_m=annual_fuel_cost,
        annual_co2_ton=fe.annual_co2_ton,
        port_call_cost_per_rt_idr_m=call_cost_rt,
        annual_port_call_cost_idr_m=annual_call_cost,
        nominal_leg_capacity_teu=nom_cap,
        effective_leg_capacity_teu=eff_cap,
        weekly_nominal_slot_nm_one_way=slot_nm_1w,
        weekly_nominal_slot_nm_round_trip=slot_nm_rt,
        weekly_calls_by_port=weekly_calls,
    )


def enumerate_feasible_modes(
    dataset: KPNBDataset,
    sim_cfg: SimulationConfig = SimulationConfig(),
    enforce_transit_limit: bool = True,
) -> list[RouteMode]:
    """Generate all valid (route, vessel, speed, frequency) combinations respecting restrictions."""
    modes: list[RouteMode] = []
    for rcode, route in dataset.routes.items():
        for vtype in route.allowed_vessel_types:
            if any(
                vtype in dataset.ports[p].restricted_vessel_types
                or dataset.port_handling_hours.get((vtype, p)) is None
                for p in route.outbound_sequence
            ):
                continue
            for opt in dataset.vessels[vtype].speed_options:
                for freq in dataset.allowed_frequencies:
                    m = compute_route_mode(dataset, rcode, vtype, opt.speed_kn, freq, sim_cfg)
                    if not enforce_transit_limit or m.transit_compliant:
                        modes.append(m)
    return modes
