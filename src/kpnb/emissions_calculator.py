"""Fuel consumption and CO2 emissions calculator (Appendix 2 Formulas #5, #6, #15)."""

from __future__ import annotations

from dataclasses import dataclass

from kpnb.config import SimulationConfig
from kpnb.data_loader import KPNBDataset


@dataclass(frozen=True)
class RouteFuelEmissions:
    sea_fuel_rate_tpd: float
    port_fuel_rate_tpd: float
    sea_fuel_per_rt_ton: float
    port_fuel_per_rt_ton: float
    fuel_per_rt_ton: float
    annual_fuel_ton: float
    annual_co2_ton: float


def calculate_route_fuel_and_emissions(
    dataset: KPNBDataset,
    vessel_type: str,
    speed_kn: float,
    frequency_per_week: int,
    sea_hours_per_rt: float,
    port_hours_per_rt: float,
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> RouteFuelEmissions:
    """Compute sea/port fuel burn and annual CO2 emissions per Appendix 2 #5 & #6."""
    vessel = dataset.vessels[vessel_type]
    params = dataset.effective_params(sim_cfg)

    sea_rate = vessel.sea_fuel_rate(speed_kn, sim_cfg.fuel_rate_mode)
    port_rate = vessel.fuel_at_port_tpd

    sea_fuel_rt = (sea_hours_per_rt / 24.0) * sea_rate
    port_fuel_rt = (port_hours_per_rt / 24.0) * port_rate
    fuel_rt = sea_fuel_rt + port_fuel_rt

    annual_fuel = fuel_rt * frequency_per_week * params.operating_weeks_per_year
    annual_co2 = annual_fuel * params.co2_emission_factor_ton_per_ton

    return RouteFuelEmissions(
        sea_fuel_rate_tpd=sea_rate,
        port_fuel_rate_tpd=port_rate,
        sea_fuel_per_rt_ton=sea_fuel_rt,
        port_fuel_per_rt_ton=port_fuel_rt,
        fuel_per_rt_ton=fuel_rt,
        annual_fuel_ton=annual_fuel,
        annual_co2_ton=annual_co2,
    )


def calculate_annual_direct_teu_km(
    dataset: KPNBDataset,
    od_shipped: dict[tuple[str, str], float],
    sim_cfg: SimulationConfig = SimulationConfig(),
) -> float:
    """Compute annual direct OD TEU-km denominator for Appendix 2 Formula #15."""
    params = dataset.effective_params(sim_cfg)
    weekly_teu_km = sum(
        od_shipped.get((o, d), 0.0) * dataset.distance_nm[(o, d)] * params.nm_to_km_conversion
        for o, d in dataset.od_pairs
    )
    return weekly_teu_km * params.operating_weeks_per_year


def calculate_emission_intensity(
    annual_co2_ton: float,
    annual_direct_teu_km: float,
) -> float:
    """Compute KPI 7 emission intensity in kg CO2 / TEU-km (Appendix 2 Formula #15)."""
    if annual_direct_teu_km <= 0.0:
        return float("inf")
    return (annual_co2_ton * 1000.0) / annual_direct_teu_km
