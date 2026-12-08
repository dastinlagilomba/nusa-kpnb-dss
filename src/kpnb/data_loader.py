"""Immutable typed loader for the canonical KPNB dataset and exact Decimal scenario generator."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Optional

from kpnb.config import FuelRateMode, SimulationConfig

DEFAULT_DATASET_PATH = Path(__file__).resolve().parents[2] / "data" / "kpnb_dataset.json"


def round_half_up_decimal(value: Decimal) -> int:
    """Official LNC rounding rule: round half (.5) strictly upward to nearest integer."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class PortSpec:
    code: str
    name: str
    port_class: str
    region: str
    role: str
    is_3tp: bool
    nominal_productivity_teu_per_hour: int
    handling_cost_idr_m: float
    transshipment_allowed: bool
    transshipment_yard_limit: Optional[float]
    port_call_cost_factor: float
    min_calls_per_week: int
    min_demand_fulfillment_pct: float
    restricted_vessel_types: tuple[str, ...]


@dataclass(frozen=True)
class SpeedOption:
    speed_kn: float
    fuel_at_sea_table_tpd: float
    fuel_at_sea_powerlaw_tpd: float


@dataclass(frozen=True)
class VesselSpec:
    code: str
    name: str
    english_name: str
    capacity_teu: int
    max_speed_kn: float
    reference_speed_kn: float
    reference_fuel_tpd: float
    speed_options: tuple[SpeedOption, ...]
    fuel_at_port_tpd: float
    owned_fixed_cost_idr_m_per_day: float
    charter_cost_idr_m_per_day: float
    owned_fleet_count: int
    max_charter_count: int
    base_port_call_cost_idr_m: float

    def sea_fuel_rate(self, speed_kn: float, mode: FuelRateMode) -> float:
        for opt in self.speed_options:
            if abs(opt.speed_kn - speed_kn) < 1e-9:
                return (
                    opt.fuel_at_sea_powerlaw_tpd
                    if mode == FuelRateMode.POWER_LAW
                    else opt.fuel_at_sea_table_tpd
                )
        raise ValueError(f"Speed {speed_kn} kn is not permitted for vessel type {self.code}")


@dataclass(frozen=True)
class RouteSpec:
    code: str
    name: str
    outbound_sequence: tuple[str, ...]
    allowed_vessel_types: tuple[str, ...]

    @property
    def outbound_legs(self) -> tuple[tuple[str, str], ...]:
        s = self.outbound_sequence
        return tuple((s[i], s[i + 1]) for i in range(len(s) - 1))

    @property
    def return_legs(self) -> tuple[tuple[str, str], ...]:
        s = self.outbound_sequence
        return tuple((s[i], s[i - 1]) for i in range(len(s) - 1, 0, -1))

    @property
    def calls_per_round_trip(self) -> dict[str, int]:
        s = self.outbound_sequence
        return {p: (1 if i in (0, len(s) - 1) else 2) for i, p in enumerate(s)}


@dataclass(frozen=True)
class FinancialEnvParams:
    fuel_price_idr_m_per_ton: float
    co2_emission_factor_ton_per_ton: float
    speed_fuel_exponent: float
    transshipment_surcharge_idr_m: float
    max_slot_utilization_fraction: float
    layup_cost_fraction: float
    operating_weeks_per_year: int
    operating_days_per_year: int
    nm_to_km_conversion: float


@dataclass(frozen=True)
class DemandScenarioMultipliers:
    """Configurable multipliers for the four demand scenarios (default: official LNC 2027 casebook)."""

    low: float = 0.85
    base: float = 1.00
    peak: float = 1.15
    return_plus_50: float = 1.50


@dataclass(frozen=True)
class KPITargets:
    max_cost_per_teu_idr_m: float = 12.2
    max_annual_cost_idr_m: float = 489_000.0
    min_total_slot_util: float = 0.38
    min_return_slot_util: float = 0.18
    min_total_demand_fulfillment: float = 0.95
    min_3tp_port_fulfillment: float = 0.95
    min_other_port_fulfillment: float = 0.90
    max_annual_co2_ton: float = 42_200.0
    max_emission_intensity_kg_per_teu_km: float = 0.50
    max_one_way_transit_days: float = 14.5


@dataclass(frozen=True)
class KPNBDataset:
    port_order: tuple[str, ...]
    ports: dict[str, PortSpec]
    distance_nm: dict[tuple[str, str], int]
    demand_base: dict[tuple[str, str], int]
    tariff_idr_m: dict[tuple[str, str], float]
    vessels: dict[str, VesselSpec]
    port_handling_hours: dict[tuple[str, str], Optional[int]]
    routes: dict[str, RouteSpec]
    allowed_frequencies: tuple[int, ...]
    params: FinancialEnvParams
    kpi_targets: KPITargets
    official_baseline: dict
    scenario_multipliers: DemandScenarioMultipliers = DemandScenarioMultipliers()

    @property
    def od_pairs(self) -> tuple[tuple[str, str], ...]:
        return tuple(self.demand_base.keys())

    @property
    def transshipment_ports(self) -> tuple[str, ...]:
        return tuple(p for p in self.port_order if self.ports[p].transshipment_allowed)

    @property
    def priority_3tp_ports(self) -> tuple[str, ...]:
        return tuple(p for p in self.port_order if self.ports[p].is_3tp)

    def get_scenario_demand(self, scenario_name: str = "base") -> dict[tuple[str, str], float]:
        """Generate exact scenario OD demand using Decimal ROUND_HALF_UP per Bagian D.3."""
        sm = self.scenario_multipliers
        base_mult = Decimal(str(sm.base))
        if scenario_name == "base":
            if base_mult == Decimal("1"):
                return {od: float(q) for od, q in self.demand_base.items()}
            return {
                od: float(round_half_up_decimal(Decimal(q) * base_mult))
                for od, q in self.demand_base.items()
            }
        if scenario_name == "low":
            mult = Decimal(str(sm.low))
            return {
                od: float(round_half_up_decimal(Decimal(q) * mult))
                for od, q in self.demand_base.items()
            }
        if scenario_name == "peak":
            mult = Decimal(str(sm.peak))
            return {
                od: float(round_half_up_decimal(Decimal(q) * mult))
                for od, q in self.demand_base.items()
            }
        if scenario_name == "return_plus_50":
            ret_mult = Decimal(str(sm.return_plus_50))
            out: dict[tuple[str, str], float] = {}
            for (o, d), q in self.demand_base.items():
                if self.is_westbound_return_od(o, d):
                    out[(o, d)] = float(round_half_up_decimal(Decimal(q) * ret_mult))
                else:
                    val = Decimal(q) * base_mult if base_mult != Decimal("1") else Decimal(q)
                    out[(o, d)] = float(round_half_up_decimal(val)) if base_mult != Decimal("1") else float(q)
            return out
        raise ValueError(f"Unknown scenario_name: {scenario_name!r}")

    def is_westbound_return_od(self, o: str, d: str) -> bool:
        """True for westbound return cargo (spokes->BNR/TKU/TSM and BNR->TKU/TSM)."""
        west = {"TKU", "TSM"}
        return (self.ports[o].role == "spoke" and d in (west | {"BNR"})) or (
            o == "BNR" and d in west
        )

    def get_effective_demand(self, sim_cfg: SimulationConfig) -> dict[tuple[str, str], float]:
        """Compute scenario demand applying optional demand_multiplier and return_cargo_multiplier."""
        base = self.get_scenario_demand(sim_cfg.scenario_name)
        d_mult = (
            Decimal(str(sim_cfg.demand_multiplier))
            if sim_cfg.demand_multiplier is not None
            else Decimal("1")
        )
        r_mult = (
            Decimal(str(sim_cfg.return_cargo_multiplier))
            if sim_cfg.return_cargo_multiplier is not None
            else Decimal("1")
        )
        if d_mult == Decimal("1") and r_mult == Decimal("1"):
            return base
        result: dict[tuple[str, str], float] = {}
        for (o, d), q in base.items():
            val = Decimal(str(int(round(q)))) * d_mult
            if self.is_westbound_return_od(o, d):
                val = val * r_mult
            result[(o, d)] = float(round_half_up_decimal(val))
        return result

    def effective_params(self, sim_cfg: SimulationConfig) -> FinancialEnvParams:
        """Return FinancialEnvParams with any SimulationConfig sensitivity overrides applied."""
        p = self.params
        return FinancialEnvParams(
            fuel_price_idr_m_per_ton=(
                sim_cfg.fuel_price_idr_m_per_ton
                if sim_cfg.fuel_price_idr_m_per_ton is not None
                else p.fuel_price_idr_m_per_ton
            ),
            co2_emission_factor_ton_per_ton=(
                sim_cfg.co2_factor_ton_per_ton_fuel
                if sim_cfg.co2_factor_ton_per_ton_fuel is not None
                else p.co2_emission_factor_ton_per_ton
            ),
            speed_fuel_exponent=p.speed_fuel_exponent,
            transshipment_surcharge_idr_m=(
                sim_cfg.transshipment_surcharge_idr_m
                if sim_cfg.transshipment_surcharge_idr_m is not None
                else p.transshipment_surcharge_idr_m
            ),
            max_slot_utilization_fraction=p.max_slot_utilization_fraction,
            layup_cost_fraction=p.layup_cost_fraction,
            operating_weeks_per_year=p.operating_weeks_per_year,
            operating_days_per_year=p.operating_days_per_year,
            nm_to_km_conversion=p.nm_to_km_conversion,
        )

    def effective_yard_limit(self, port_code: str, sim_cfg: SimulationConfig) -> float:
        if port_code in sim_cfg.yard_limit_overrides:
            return float(sim_cfg.yard_limit_overrides[port_code])
        lim = self.ports[port_code].transshipment_yard_limit
        return 0.0 if lim is None else float(lim)

    def effective_max_transit_days(self, sim_cfg: SimulationConfig) -> float:
        if sim_cfg.max_one_way_transit_days is not None:
            return float(sim_cfg.max_one_way_transit_days)
        return self.kpi_targets.max_one_way_transit_days


def load_dataset(path: Path | str = DEFAULT_DATASET_PATH) -> KPNBDataset:
    """Load the canonical KPNB JSON dataset into immutable dataclasses."""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    port_order = tuple(raw["port_order"])
    ports: dict[str, PortSpec] = {}
    for code in port_order:
        p = raw["ports"][code]
        ports[code] = PortSpec(
            code=p["code"],
            name=p["name"],
            port_class=p["port_class"],
            region=p["region"],
            role=p["role"],
            is_3tp=bool(p["is_3tp"]),
            nominal_productivity_teu_per_hour=int(p["nominal_productivity_teu_per_hour"]),
            handling_cost_idr_m=float(p["handling_cost_idr_million_per_teu_move"]),
            transshipment_allowed=bool(p["transshipment_allowed"]),
            transshipment_yard_limit=(
                float(p["transshipment_yard_limit_teu_per_week"])
                if p["transshipment_yard_limit_teu_per_week"] is not None
                else None
            ),
            port_call_cost_factor=float(p["port_call_cost_factor"]),
            min_calls_per_week=int(p["min_calls_per_week"]),
            min_demand_fulfillment_pct=float(p["min_demand_fulfillment_pct"]),
            restricted_vessel_types=tuple(p["restricted_vessel_types"]),
        )

    distance_nm: dict[tuple[str, str], int] = {}
    for o, row in raw["distance_matrix_nm"]["values"].items():
        for d, val in row.items():
            distance_nm[(o, d)] = int(val)

    demand_base: dict[tuple[str, str], int] = {}
    for o in port_order:
        for d in port_order:
            q = raw["demand_matrix_teu_per_week"]["values"].get(o, {}).get(d)
            if q is not None:
                demand_base[(o, d)] = int(q)

    tariff_idr_m: dict[tuple[str, str], float] = {}
    for o in port_order:
        for d in port_order:
            t = raw["freight_tariff_matrix_idr_million_per_teu"]["values"].get(o, {}).get(d)
            if t is not None:
                tariff_idr_m[(o, d)] = float(t)

    fe = raw["financial_and_environmental_parameters"]
    params = FinancialEnvParams(
        fuel_price_idr_m_per_ton=float(fe["fuel_price_idr_million_per_ton"]),
        co2_emission_factor_ton_per_ton=float(fe["co2_emission_factor_ton_per_ton_fuel"]),
        speed_fuel_exponent=float(fe["speed_fuel_exponent"]),
        transshipment_surcharge_idr_m=float(fe["transshipment_surcharge_idr_million_per_teu"]),
        max_slot_utilization_fraction=float(fe["max_slot_utilization_fraction"]),
        layup_cost_fraction=float(fe["layup_cost_fraction_of_owned_fixed"]),
        operating_weeks_per_year=int(fe["operating_weeks_per_year"]),
        operating_days_per_year=int(fe["operating_days_per_year"]),
        nm_to_km_conversion=float(fe["nm_to_km_conversion"]),
    )

    vessels: dict[str, VesselSpec] = {}
    for vcode, v in raw["vessels"]["types"].items():
        v_ref = float(v["reference_speed_kn"])
        f_ref = float(v["reference_fuel_at_sea_ton_per_day"])
        opts = []
        for o in v["speed_options"]:
            spd = float(o["speed_kn"])
            f_pl = f_ref * ((spd / v_ref) ** params.speed_fuel_exponent)
            opts.append(
                SpeedOption(
                    speed_kn=spd,
                    fuel_at_sea_table_tpd=float(o["fuel_at_sea_ton_per_day"]),
                    fuel_at_sea_powerlaw_tpd=f_pl,
                )
            )
        vessels[vcode] = VesselSpec(
            code=v["code"],
            name=v["name"],
            english_name=v["english_name"],
            capacity_teu=int(v["capacity_teu"]),
            max_speed_kn=float(v["max_speed_kn"]),
            reference_speed_kn=v_ref,
            reference_fuel_tpd=f_ref,
            speed_options=tuple(opts),
            fuel_at_port_tpd=float(v["fuel_at_port_ton_per_day"]),
            owned_fixed_cost_idr_m_per_day=float(v["owned_fixed_cost_idr_million_per_day"]),
            charter_cost_idr_m_per_day=float(v["charter_cost_idr_million_per_day"]),
            owned_fleet_count=int(v["owned_fleet_count"]),
            max_charter_count=int(v["max_charter_count"]),
            base_port_call_cost_idr_m=float(v["base_port_call_cost_idr_million"]),
        )

    port_handling_hours: dict[tuple[str, str], Optional[int]] = {}
    for vcode, row in raw["port_handling_time_hours"]["values"].items():
        for pcode, hrs in row.items():
            port_handling_hours[(vcode, pcode)] = None if hrs is None else int(hrs)

    routes: dict[str, RouteSpec] = {}
    for rcode, r in raw["candidate_routes"]["routes"].items():
        routes[rcode] = RouteSpec(
            code=r["code"],
            name=r["name"],
            outbound_sequence=tuple(r["outbound_sequence"]),
            allowed_vessel_types=tuple(r["allowed_vessel_types"]),
        )

    allowed_frequencies = tuple(int(x) for x in raw["candidate_routes"]["allowed_frequencies_per_week"])

    return KPNBDataset(
        port_order=port_order,
        ports=ports,
        distance_nm=distance_nm,
        demand_base=demand_base,
        tariff_idr_m=tariff_idr_m,
        vessels=vessels,
        port_handling_hours=port_handling_hours,
        routes=routes,
        allowed_frequencies=allowed_frequencies,
        params=params,
        kpi_targets=KPITargets(),
        official_baseline=raw["official_baseline"],
    )
