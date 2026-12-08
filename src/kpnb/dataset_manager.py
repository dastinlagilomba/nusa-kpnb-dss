"""Dynamic dataset management, validation, versioning, saved library, and Excel import/export."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Optional

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from kpnb.data_loader import (
    DemandScenarioMultipliers,
    FinancialEnvParams,
    KPNBDataset,
    KPITargets,
    PortSpec,
    RouteSpec,
    SpeedOption,
    VesselSpec,
)

CASEBOOK_DATASET_NAME = "LNC 2027 Casebook Baseline"
DATASET_SCHEMA_VERSION = "2.0"


class DatasetValidationError(ValueError):
    """Raised when a modified or imported KPNBDataset violates domain or operational rules."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


@dataclass(frozen=True)
class DatasetChange:
    """Single detected difference between the official LNC 2027 casebook and an active dataset."""

    category: str
    parameter: str
    casebook_value: str
    active_value: str
    unit: str = ""


@dataclass(frozen=True)
class DatasetSnapshot:
    """Versioned immutable snapshot of a named working or baseline dataset."""

    name: str
    version: int
    dataset_hash: str
    created_at_utc: str
    updated_at_utc: str
    is_casebook_baseline: bool
    notes: str
    dataset: KPNBDataset


@dataclass(frozen=True)
class OptimizationProvenance:
    """Full audit metadata linking an optimization run to the exact input dataset used."""

    dataset_name: str
    dataset_version: int
    dataset_hash: str
    timestamp_utc: str
    objective: str
    fuel_rate_mode: str
    kpi_targets: dict[str, float]
    input_parameters: dict[str, Any]
    dataset_snapshot: KPNBDataset


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dataset_to_dict(ds: KPNBDataset) -> dict[str, Any]:
    """Serialize any KPNBDataset into a deterministic JSON-compatible dictionary."""
    return {
        "schema_version": DATASET_SCHEMA_VERSION,
        "port_order": list(ds.port_order),
        "ports": {
            code: {
                "code": p.code,
                "name": p.name,
                "port_class": p.port_class,
                "region": p.region,
                "role": p.role,
                "is_3tp": bool(p.is_3tp),
                "nominal_productivity_teu_per_hour": int(p.nominal_productivity_teu_per_hour),
                "handling_cost_idr_m": float(p.handling_cost_idr_m),
                "transshipment_allowed": bool(p.transshipment_allowed),
                "transshipment_yard_limit": (
                    float(p.transshipment_yard_limit)
                    if p.transshipment_yard_limit is not None
                    else None
                ),
                "port_call_cost_factor": float(p.port_call_cost_factor),
                "min_calls_per_week": int(p.min_calls_per_week),
                "min_demand_fulfillment_pct": float(p.min_demand_fulfillment_pct),
                "restricted_vessel_types": list(p.restricted_vessel_types),
            }
            for code in ds.port_order
            for p in [ds.ports[code]]
        },
        "distance_nm": {
            o: {d: int(ds.distance_nm[(o, d)]) for d in ds.port_order}
            for o in ds.port_order
        },
        "demand_base": {
            f"{o}->{d}": int(q)
            for (o, d), q in sorted(ds.demand_base.items())
        },
        "tariff_idr_m": {
            f"{o}->{d}": float(t)
            for (o, d), t in sorted(ds.tariff_idr_m.items())
        },
        "vessels": {
            k: {
                "code": v.code,
                "name": v.name,
                "english_name": v.english_name,
                "capacity_teu": int(v.capacity_teu),
                "max_speed_kn": float(v.max_speed_kn),
                "reference_speed_kn": float(v.reference_speed_kn),
                "reference_fuel_tpd": float(v.reference_fuel_tpd),
                "speed_options": [
                    {
                        "speed_kn": float(opt.speed_kn),
                        "fuel_at_sea_table_tpd": float(opt.fuel_at_sea_table_tpd),
                        "fuel_at_sea_powerlaw_tpd": float(opt.fuel_at_sea_powerlaw_tpd),
                    }
                    for opt in v.speed_options
                ],
                "fuel_at_port_tpd": float(v.fuel_at_port_tpd),
                "owned_fixed_cost_idr_m_per_day": float(v.owned_fixed_cost_idr_m_per_day),
                "charter_cost_idr_m_per_day": float(v.charter_cost_idr_m_per_day),
                "owned_fleet_count": int(v.owned_fleet_count),
                "max_charter_count": int(v.max_charter_count),
                "base_port_call_cost_idr_m": float(v.base_port_call_cost_idr_m),
            }
            for k in sorted(ds.vessels.keys())
            for v in [ds.vessels[k]]
        },
        "port_handling_hours": {
            k: {
                p: (None if ds.port_handling_hours.get((k, p)) is None else int(ds.port_handling_hours[(k, p)]))
                for p in ds.port_order
            }
            for k in sorted(ds.vessels.keys())
        },
        "routes": {
            r: {
                "code": spec.code,
                "name": spec.name,
                "outbound_sequence": list(spec.outbound_sequence),
                "allowed_vessel_types": list(spec.allowed_vessel_types),
            }
            for r in sorted(ds.routes.keys())
            for spec in [ds.routes[r]]
        },
        "allowed_frequencies": [int(x) for x in ds.allowed_frequencies],
        "params": {
            "fuel_price_idr_m_per_ton": float(ds.params.fuel_price_idr_m_per_ton),
            "co2_emission_factor_ton_per_ton": float(ds.params.co2_emission_factor_ton_per_ton),
            "speed_fuel_exponent": float(ds.params.speed_fuel_exponent),
            "transshipment_surcharge_idr_m": float(ds.params.transshipment_surcharge_idr_m),
            "max_slot_utilization_fraction": float(ds.params.max_slot_utilization_fraction),
            "layup_cost_fraction": float(ds.params.layup_cost_fraction),
            "operating_weeks_per_year": int(ds.params.operating_weeks_per_year),
            "operating_days_per_year": int(ds.params.operating_days_per_year),
            "nm_to_km_conversion": float(ds.params.nm_to_km_conversion),
        },
        "kpi_targets": {
            "max_cost_per_teu_idr_m": float(ds.kpi_targets.max_cost_per_teu_idr_m),
            "max_annual_cost_idr_m": float(ds.kpi_targets.max_annual_cost_idr_m),
            "min_total_slot_util": float(ds.kpi_targets.min_total_slot_util),
            "min_return_slot_util": float(ds.kpi_targets.min_return_slot_util),
            "min_total_demand_fulfillment": float(ds.kpi_targets.min_total_demand_fulfillment),
            "min_3tp_port_fulfillment": float(ds.kpi_targets.min_3tp_port_fulfillment),
            "min_other_port_fulfillment": float(ds.kpi_targets.min_other_port_fulfillment),
            "max_annual_co2_ton": float(ds.kpi_targets.max_annual_co2_ton),
            "max_emission_intensity_kg_per_teu_km": float(ds.kpi_targets.max_emission_intensity_kg_per_teu_km),
            "max_one_way_transit_days": float(ds.kpi_targets.max_one_way_transit_days),
        },
        "scenario_multipliers": {
            "low": float(ds.scenario_multipliers.low),
            "base": float(ds.scenario_multipliers.base),
            "peak": float(ds.scenario_multipliers.peak),
            "return_plus_50": float(ds.scenario_multipliers.return_plus_50),
        },
        "official_baseline": ds.official_baseline,
    }


def dataset_from_dict(data: dict[str, Any]) -> KPNBDataset:
    """Reconstruct a KPNBDataset from a dictionary created by dataset_to_dict."""
    port_order = tuple(data["port_order"])
    ports: dict[str, PortSpec] = {}
    for code in port_order:
        p = data["ports"][code]
        ports[code] = PortSpec(
            code=str(p["code"]),
            name=str(p["name"]),
            port_class=str(p["port_class"]),
            region=str(p["region"]),
            role=str(p["role"]),
            is_3tp=bool(p["is_3tp"]),
            nominal_productivity_teu_per_hour=int(p["nominal_productivity_teu_per_hour"]),
            handling_cost_idr_m=float(p["handling_cost_idr_m"]),
            transshipment_allowed=bool(p["transshipment_allowed"]),
            transshipment_yard_limit=(
                float(p["transshipment_yard_limit"])
                if p.get("transshipment_yard_limit") is not None
                else None
            ),
            port_call_cost_factor=float(p["port_call_cost_factor"]),
            min_calls_per_week=int(p["min_calls_per_week"]),
            min_demand_fulfillment_pct=float(p["min_demand_fulfillment_pct"]),
            restricted_vessel_types=tuple(str(x) for x in p.get("restricted_vessel_types", [])),
        )

    distance_nm: dict[tuple[str, str], int] = {}
    for o, row in data["distance_nm"].items():
        for d, val in row.items():
            distance_nm[(o, d)] = int(val)

    demand_base: dict[tuple[str, str], int] = {}
    for k, q in data["demand_base"].items():
        o, d = k.split("->")
        demand_base[(o, d)] = int(q)

    tariff_idr_m: dict[tuple[str, str], float] = {}
    for k, t in data["tariff_idr_m"].items():
        o, d = k.split("->")
        tariff_idr_m[(o, d)] = float(t)

    vessels: dict[str, VesselSpec] = {}
    for k, v in data["vessels"].items():
        opts = tuple(
            SpeedOption(
                speed_kn=float(o["speed_kn"]),
                fuel_at_sea_table_tpd=float(o["fuel_at_sea_table_tpd"]),
                fuel_at_sea_powerlaw_tpd=float(o["fuel_at_sea_powerlaw_tpd"]),
            )
            for o in v["speed_options"]
        )
        vessels[k] = VesselSpec(
            code=str(v["code"]),
            name=str(v["name"]),
            english_name=str(v["english_name"]),
            capacity_teu=int(v["capacity_teu"]),
            max_speed_kn=float(v["max_speed_kn"]),
            reference_speed_kn=float(v["reference_speed_kn"]),
            reference_fuel_tpd=float(v["reference_fuel_tpd"]),
            speed_options=opts,
            fuel_at_port_tpd=float(v["fuel_at_port_tpd"]),
            owned_fixed_cost_idr_m_per_day=float(v["owned_fixed_cost_idr_m_per_day"]),
            charter_cost_idr_m_per_day=float(v["charter_cost_idr_m_per_day"]),
            owned_fleet_count=int(v["owned_fleet_count"]),
            max_charter_count=int(v["max_charter_count"]),
            base_port_call_cost_idr_m=float(v["base_port_call_cost_idr_m"]),
        )

    port_handling_hours: dict[tuple[str, str], Optional[int]] = {}
    for k, row in data["port_handling_hours"].items():
        for p, hrs in row.items():
            port_handling_hours[(k, p)] = None if hrs is None else int(hrs)

    routes: dict[str, RouteSpec] = {}
    for rcode, r in data["routes"].items():
        routes[rcode] = RouteSpec(
            code=str(r["code"]),
            name=str(r["name"]),
            outbound_sequence=tuple(str(x) for x in r["outbound_sequence"]),
            allowed_vessel_types=tuple(str(x) for x in r["allowed_vessel_types"]),
        )

    p = data["params"]
    params = FinancialEnvParams(
        fuel_price_idr_m_per_ton=float(p["fuel_price_idr_m_per_ton"]),
        co2_emission_factor_ton_per_ton=float(p["co2_emission_factor_ton_per_ton"]),
        speed_fuel_exponent=float(p["speed_fuel_exponent"]),
        transshipment_surcharge_idr_m=float(p["transshipment_surcharge_idr_m"]),
        max_slot_utilization_fraction=float(p["max_slot_utilization_fraction"]),
        layup_cost_fraction=float(p["layup_cost_fraction"]),
        operating_weeks_per_year=int(p["operating_weeks_per_year"]),
        operating_days_per_year=int(p["operating_days_per_year"]),
        nm_to_km_conversion=float(p["nm_to_km_conversion"]),
    )

    t = data["kpi_targets"]
    kpi_targets = KPITargets(
        max_cost_per_teu_idr_m=float(t["max_cost_per_teu_idr_m"]),
        max_annual_cost_idr_m=float(t["max_annual_cost_idr_m"]),
        min_total_slot_util=float(t["min_total_slot_util"]),
        min_return_slot_util=float(t["min_return_slot_util"]),
        min_total_demand_fulfillment=float(t["min_total_demand_fulfillment"]),
        min_3tp_port_fulfillment=float(t["min_3tp_port_fulfillment"]),
        min_other_port_fulfillment=float(t["min_other_port_fulfillment"]),
        max_annual_co2_ton=float(t["max_annual_co2_ton"]),
        max_emission_intensity_kg_per_teu_km=float(t["max_emission_intensity_kg_per_teu_km"]),
        max_one_way_transit_days=float(t["max_one_way_transit_days"]),
    )

    sm_raw = data.get("scenario_multipliers", {})
    sm = DemandScenarioMultipliers(
        low=float(sm_raw.get("low", 0.85)),
        base=float(sm_raw.get("base", 1.00)),
        peak=float(sm_raw.get("peak", 1.15)),
        return_plus_50=float(sm_raw.get("return_plus_50", 1.50)),
    )

    return KPNBDataset(
        port_order=port_order,
        ports=ports,
        distance_nm=distance_nm,
        demand_base=demand_base,
        tariff_idr_m=tariff_idr_m,
        vessels=vessels,
        port_handling_hours=port_handling_hours,
        routes=routes,
        allowed_frequencies=tuple(int(x) for x in data["allowed_frequencies"]),
        params=params,
        kpi_targets=kpi_targets,
        official_baseline=data.get("official_baseline", {}),
        scenario_multipliers=sm,
    )


def _normalize_floats(obj: Any, ndigits: int = 10) -> Any:
    if isinstance(obj, float):
        return round(obj, ndigits)
    if isinstance(obj, dict):
        return {k: _normalize_floats(v, ndigits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_normalize_floats(v, ndigits) for v in obj]
    return obj


def dataset_to_canonical_json(ds: KPNBDataset) -> str:
    """Canonical sorted JSON string used for deterministic caching and round-trip transport."""
    payload = dataset_to_dict(ds)
    payload.pop("official_baseline", None)  # Immutable reference metadata, not an active input
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def compute_dataset_hash(ds: KPNBDataset) -> str:
    """Deterministic 16-character SHA-256 fingerprint of all active dataset parameters & KPIs."""
    payload = dataset_to_dict(ds)
    payload.pop("official_baseline", None)
    norm_json = json.dumps(_normalize_floats(payload, 10), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(norm_json.encode("utf-8")).hexdigest()[:16]


def validate_dataset(ds: KPNBDataset) -> list[str]:
    """Validate every operational, financial, environmental, and KPI rule on a KPNBDataset."""
    errors: list[str] = []

    if not ds.port_order:
        errors.append("Dataset must define at least one port.")
        return errors

    # 1. Ports & Distance Matrix
    for code in ds.port_order:
        if code not in ds.ports:
            errors.append(f"Port {code} listed in port_order is missing from ports.")
            continue
        p = ds.ports[code]
        if p.nominal_productivity_teu_per_hour <= 0:
            errors.append(f"Port {code}: nominal productivity must be > 0 TEU/hr.")
        if p.handling_cost_idr_m < 0:
            errors.append(f"Port {code}: handling cost cannot be negative.")
        if p.port_call_cost_factor <= 0:
            errors.append(f"Port {code}: port call cost multiplier must be > 0.")
        if p.min_calls_per_week < 0:
            errors.append(f"Port {code}: minimum calls/week cannot be negative.")
        if not (0.0 <= p.min_demand_fulfillment_pct <= 100.0):
            errors.append(f"Port {code}: minimum demand fulfillment must be between 0% and 100%.")
        if p.transshipment_allowed:
            if p.transshipment_yard_limit is None or p.transshipment_yard_limit < 0:
                errors.append(
                    f"Port {code}: transshipment is enabled, so yard capacity limit must be >= 0 TEU/wk."
                )

    for o in ds.port_order:
        for d in ds.port_order:
            dist = ds.distance_nm.get((o, d))
            if dist is None:
                errors.append(f"Missing sea-lane distance for {o}->{d}.")
            elif o == d and dist != 0:
                errors.append(f"Diagonal distance {o}->{d} must be 0 nm (got {dist}).")
            elif o != d and dist <= 0:
                errors.append(f"Off-diagonal distance {o}->{d} must be > 0 nm (got {dist}).")
            elif ds.distance_nm.get((d, o)) != dist:
                errors.append(f"Distance matrix is asymmetric for {o}<->{d}.")

    # 2. Demand, Tariffs, and Scenario Multipliers
    if not ds.demand_base:
        errors.append("OD demand matrix cannot be empty.")
    total_demand = 0
    for (o, d), q in ds.demand_base.items():
        if o == d:
            errors.append(f"OD pair {o}->{d} cannot have identical origin and destination.")
        if o not in ds.ports or d not in ds.ports:
            errors.append(f"OD pair {o}->{d} references an unknown port.")
        if q < 0:
            errors.append(f"OD demand {o}->{d} cannot be negative (got {q}).")
        total_demand += max(0, q)
        if (o, d) not in ds.tariff_idr_m:
            errors.append(f"OD pair {o}->{d} is missing a freight tariff.")
        elif ds.tariff_idr_m[(o, d)] < 0:
            errors.append(f"Freight tariff for {o}->{d} cannot be negative.")
    if total_demand <= 0:
        errors.append("Total weekly OD demand must be strictly greater than 0 TEU/week.")

    for (o, d), t in ds.tariff_idr_m.items():
        if t < 0:
            errors.append(f"Freight tariff for {o}->{d} cannot be negative (got {t}).")

    sm = ds.scenario_multipliers
    for label, mult in (
        ("Low", sm.low),
        ("Base", sm.base),
        ("Peak", sm.peak),
        ("Return Cargo", sm.return_plus_50),
    ):
        if mult <= 0:
            errors.append(f"Demand scenario multiplier '{label}' must be > 0 (got {mult}).")

    # 3. Fleet & Vessel Specifications
    if not ds.vessels:
        errors.append("Dataset must define at least one vessel type.")
    total_available_vessels = 0
    for k, v in ds.vessels.items():
        if v.capacity_teu <= 0:
            errors.append(f"Vessel {k}: capacity must be > 0 TEU.")
        if v.max_speed_kn <= 0:
            errors.append(f"Vessel {k}: maximum speed must be > 0 knots.")
        if v.reference_speed_kn <= 0 or v.reference_fuel_tpd <= 0:
            errors.append(f"Vessel {k}: reference speed and reference sea fuel must be > 0.")
        if not v.speed_options:
            errors.append(f"Vessel {k}: must have at least one permitted speed option.")
        seen_speeds: set[float] = set()
        for opt in v.speed_options:
            if opt.speed_kn <= 0:
                errors.append(f"Vessel {k}: speed option {opt.speed_kn} kn must be > 0.")
            if opt.speed_kn > v.max_speed_kn + 1e-9:
                errors.append(
                    f"Vessel {k}: permitted speed {opt.speed_kn} kn exceeds max speed {v.max_speed_kn} kn."
                )
            if opt.fuel_at_sea_table_tpd <= 0 or opt.fuel_at_sea_powerlaw_tpd <= 0:
                errors.append(f"Vessel {k} @ {opt.speed_kn} kn: sea fuel consumption must be > 0 t/day.")
            r_spd = round(opt.speed_kn, 6)
            if r_spd in seen_speeds:
                errors.append(f"Vessel {k}: duplicate speed option {opt.speed_kn} kn.")
            seen_speeds.add(r_spd)
        if v.fuel_at_port_tpd < 0:
            errors.append(f"Vessel {k}: port fuel consumption cannot be negative.")
        if v.owned_fixed_cost_idr_m_per_day < 0 or v.charter_cost_idr_m_per_day < 0:
            errors.append(f"Vessel {k}: daily owned and charter costs cannot be negative.")
        if v.owned_fleet_count < 0 or v.max_charter_count < 0:
            errors.append(f"Vessel {k}: owned count and max charter count cannot be negative.")
        if v.base_port_call_cost_idr_m < 0:
            errors.append(f"Vessel {k}: base port call cost cannot be negative.")
        total_available_vessels += v.owned_fleet_count + v.max_charter_count

    if total_available_vessels <= 0:
        errors.append("Total available fleet (owned + max charter across all vessel types) must be >= 1.")

    # 4. Port Handling Times & Routes / Operational Constraints
    for (k, p), hrs in ds.port_handling_hours.items():
        if hrs is not None and hrs <= 0:
            errors.append(f"Berth handling time for Vessel {k} at Port {p} must be > 0 hours (or blank if restricted).")

    if not ds.allowed_frequencies or any(f <= 0 for f in ds.allowed_frequencies):
        errors.append("Allowed route frequencies must be positive integers (e.g., 1, 2).")

    for rcode, r in ds.routes.items():
        if len(r.outbound_sequence) < 2:
            errors.append(f"Route {rcode}: must visit at least 2 ports.")
        if not r.allowed_vessel_types:
            errors.append(f"Route {rcode}: must allow at least one vessel type.")
        for vtype in r.allowed_vessel_types:
            if vtype not in ds.vessels:
                errors.append(f"Route {rcode}: references unknown vessel type {vtype}.")
                continue
            for p in r.outbound_sequence:
                if vtype in ds.ports[p].restricted_vessel_types:
                    errors.append(
                        f"Route {rcode}: allows Vessel {vtype}, but Port {p} restricts Vessel {vtype}. "
                        f"Either remove {vtype} from {rcode} or lift the restriction at {p}."
                    )
                if ds.port_handling_hours.get((vtype, p)) is None:
                    errors.append(
                        f"Route {rcode}: allows Vessel {vtype}, but handling time for ({vtype}, {p}) is blank. "
                        f"Set a positive handling time in Port Data or disallow {vtype} on {rcode}."
                    )

    # 5. Financial & Environmental Parameters
    fp = ds.params
    if fp.fuel_price_idr_m_per_ton < 0:
        errors.append("Fuel price cannot be negative.")
    if fp.co2_emission_factor_ton_per_ton < 0:
        errors.append("CO2 emission factor cannot be negative.")
    if fp.speed_fuel_exponent <= 0:
        errors.append("Speed-fuel exponent must be > 0.")
    if fp.transshipment_surcharge_idr_m < 0:
        errors.append("Transshipment surcharge cannot be negative.")
    if not (0.0 < fp.max_slot_utilization_fraction <= 1.0):
        errors.append("Maximum slot utilization limit must be in (0%, 100%].")
    if not (0.0 <= fp.layup_cost_fraction <= 1.0):
        errors.append("Lay-up cost percentage must be between 0% and 100%.")
    if fp.operating_weeks_per_year <= 0 or fp.operating_days_per_year <= 0:
        errors.append("Operating weeks/year and days/year must be positive integers.")
    if fp.nm_to_km_conversion <= 0:
        errors.append("Nautical mile to km conversion factor must be > 0.")

    # 6. Eight KPI Targets
    kt = ds.kpi_targets
    if kt.max_cost_per_teu_idr_m <= 0:
        errors.append("KPI 1 (Max Cost/TEU) must be > 0.")
    if kt.max_annual_cost_idr_m <= 0:
        errors.append("KPI 2 (Max Annual Cost) must be > 0.")
    if not (0.0 <= kt.min_total_slot_util <= 1.0):
        errors.append("KPI 3 (Min Total Slot Utilization) must be between 0% and 100%.")
    if not (0.0 <= kt.min_return_slot_util <= 1.0):
        errors.append("KPI 4 (Min Return Slot Utilization) must be between 0% and 100%.")
    if not (0.0 <= kt.min_total_demand_fulfillment <= 1.0):
        errors.append("KPI 5 (Min Network Demand Fulfillment) must be between 0% and 100%.")
    if not (0.0 <= kt.min_3tp_port_fulfillment <= 1.0):
        errors.append("KPI 5 (Min 3TP Port Fulfillment) must be between 0% and 100%.")
    if not (0.0 <= kt.min_other_port_fulfillment <= 1.0):
        errors.append("KPI 5 (Min Other Port Fulfillment) must be between 0% and 100%.")
    if kt.max_annual_co2_ton <= 0:
        errors.append("KPI 6 (Max Annual CO2) must be > 0.")
    if kt.max_emission_intensity_kg_per_teu_km <= 0:
        errors.append("KPI 7 (Max Emission Intensity) must be > 0.")
    if kt.max_one_way_transit_days <= 0:
        errors.append("KPI 8 (Max One-Way Transit Time) must be > 0 days.")

    return errors


def assert_valid_dataset(ds: KPNBDataset) -> None:
    errors = validate_dataset(ds)
    if errors:
        raise DatasetValidationError(errors)


def apply_kpi_target_updates(
    ds: KPNBDataset,
    new_targets: KPITargets,
    sync_port_floors: bool = True,
) -> KPNBDataset:
    """
    Update KPITargets and optionally synchronize port-level min_demand_fulfillment_pct
    whenever 3TP or Other-port KPI 5 targets change.
    """
    new_ports = dict(ds.ports)
    if sync_port_floors:
        changed_3tp = abs(new_targets.min_3tp_port_fulfillment - ds.kpi_targets.min_3tp_port_fulfillment) > 1e-9
        changed_other = abs(new_targets.min_other_port_fulfillment - ds.kpi_targets.min_other_port_fulfillment) > 1e-9
        for code, p in ds.ports.items():
            if p.is_3tp and changed_3tp:
                new_ports[code] = replace(p, min_demand_fulfillment_pct=round(100.0 * new_targets.min_3tp_port_fulfillment, 4))
            elif (not p.is_3tp) and changed_other:
                new_ports[code] = replace(p, min_demand_fulfillment_pct=round(100.0 * new_targets.min_other_port_fulfillment, 4))
    updated = replace(ds, ports=new_ports, kpi_targets=new_targets)
    assert_valid_dataset(updated)
    return updated


def recompute_vessel_speed_options(
    speed_fuel_rows: list[tuple[float, float]],
    prev_vessel: VesselSpec,
    new_ref_speed: float,
    new_ref_fuel: float,
    prev_exponent: float,
    new_exponent: float,
    recalc_from_powerlaw: bool = False,
) -> tuple[SpeedOption, ...]:
    """
    Build updated SpeedOption tuple while preserving exact casebook power-law parity
    for untouched rows and applying direct user fuel edits to BOTH modes immediately.
    """
    prev_by_speed = {round(opt.speed_kn, 6): opt for opt in prev_vessel.speed_options}
    ref_changed = (
        abs(new_ref_speed - prev_vessel.reference_speed_kn) > 1e-9
        or abs(new_ref_fuel - prev_vessel.reference_fuel_tpd) > 1e-9
        or abs(new_exponent - prev_exponent) > 1e-9
    )

    out: list[SpeedOption] = []
    for spd, fuel_input in sorted(speed_fuel_rows, key=lambda x: x[0]):
        spd_f = float(spd)
        fuel_f = float(fuel_input)
        prev_opt = prev_by_speed.get(round(spd_f, 6))
        pl_calc = new_ref_fuel * ((spd_f / new_ref_speed) ** new_exponent)

        if recalc_from_powerlaw:
            out.append(
                SpeedOption(
                    speed_kn=spd_f,
                    fuel_at_sea_table_tpd=round(pl_calc, 2),
                    fuel_at_sea_powerlaw_tpd=pl_calc,
                )
            )
        elif prev_opt is not None and abs(fuel_f - prev_opt.fuel_at_sea_table_tpd) <= 1e-9:
            # User did not directly edit this row's sea fuel cell
            out.append(
                SpeedOption(
                    speed_kn=spd_f,
                    fuel_at_sea_table_tpd=round(pl_calc, 2) if ref_changed else prev_opt.fuel_at_sea_table_tpd,
                    fuel_at_sea_powerlaw_tpd=pl_calc if ref_changed else prev_opt.fuel_at_sea_powerlaw_tpd,
                )
            )
        else:
            # User explicitly edited or added this speed's sea fuel rate -> honor in both modes
            out.append(
                SpeedOption(
                    speed_kn=spd_f,
                    fuel_at_sea_table_tpd=fuel_f,
                    fuel_at_sea_powerlaw_tpd=fuel_f,
                )
            )
    return tuple(out)


def diff_kpi_targets(reference: KPITargets, current: KPITargets) -> list[dict[str, Any]]:
    """Return structured Official vs Active comparison rows for all 8 KPIs."""
    specs = [
        ("KPI 1", "Max Cost per Transported TEU", "Rp M/TEU", "<=", reference.max_cost_per_teu_idr_m, current.max_cost_per_teu_idr_m, 2),
        ("KPI 2", "Max Total Annual Operating Cost", "Rp B/yr", "<=", reference.max_annual_cost_idr_m / 1000.0, current.max_annual_cost_idr_m / 1000.0, 2),
        ("KPI 3", "Min Total Laden Slot Utilization", "%", ">=", 100.0 * reference.min_total_slot_util, 100.0 * current.min_total_slot_util, 2),
        ("KPI 4", "Min Return-Leg Slot Utilization", "%", ">=", 100.0 * reference.min_return_slot_util, 100.0 * current.min_return_slot_util, 2),
        ("KPI 5a", "Min Network Demand Fulfillment", "%", ">=", 100.0 * reference.min_total_demand_fulfillment, 100.0 * current.min_total_demand_fulfillment, 2),
        ("KPI 5b", "Min 3TP Priority Port Fulfillment", "%", ">=", 100.0 * reference.min_3tp_port_fulfillment, 100.0 * current.min_3tp_port_fulfillment, 2),
        ("KPI 5c", "Min Other Port Fulfillment", "%", ">=", 100.0 * reference.min_other_port_fulfillment, 100.0 * current.min_other_port_fulfillment, 2),
        ("KPI 6", "Max Annual Operational CO₂", "ton/yr", "<=", reference.max_annual_co2_ton, current.max_annual_co2_ton, 1),
        ("KPI 7", "Max Emission Intensity", "kg CO₂/TEU-km", "<=", reference.max_emission_intensity_kg_per_teu_km, current.max_emission_intensity_kg_per_teu_km, 3),
        ("KPI 8", "Max One-Way Transit Time", "days", "<=", reference.max_one_way_transit_days, current.max_one_way_transit_days, 2),
    ]
    rows: list[dict[str, Any]] = []
    for code, name, unit, op, ref_v, cur_v, dec in specs:
        modified = abs(cur_v - ref_v) > 1e-6
        rows.append(
            {
                "KPI": code,
                "Indicator": name,
                "Rule": op,
                "Official Casebook": round(ref_v, dec),
                "Active Target": round(cur_v, dec),
                "Delta": round(cur_v - ref_v, dec),
                "Unit": unit,
                "Status": "User Modified" if modified else "Official Casebook",
                "is_modified": modified,
            }
        )
    return rows


def diff_datasets(reference: KPNBDataset, current: KPNBDataset) -> list[DatasetChange]:
    """Enumerate all parameter differences between the official casebook and an active dataset."""
    changes: list[DatasetChange] = []

    # Demand & Scenario Multipliers
    all_ods = sorted(set(reference.demand_base.keys()) | set(current.demand_base.keys()))
    for o, d in all_ods:
        rq = reference.demand_base.get((o, d), 0)
        cq = current.demand_base.get((o, d), 0)
        if rq != cq:
            changes.append(DatasetChange("Demand", f"OD Demand {o}->{d}", str(rq), str(cq), "TEU/wk"))

    for fld, lbl in (
        ("low", "Low Demand Multiplier"),
        ("base", "Base Demand Multiplier"),
        ("peak", "Peak Demand Multiplier"),
        ("return_plus_50", "Return Cargo Multiplier"),
    ):
        rv = getattr(reference.scenario_multipliers, fld)
        cv = getattr(current.scenario_multipliers, fld)
        if abs(rv - cv) > 1e-9:
            changes.append(DatasetChange("Demand", lbl, f"{rv:.3f}x", f"{cv:.3f}x", "multiplier"))

    # Tariffs
    for o, d in sorted(set(reference.tariff_idr_m.keys()) | set(current.tariff_idr_m.keys())):
        rt = reference.tariff_idr_m.get((o, d))
        ct = current.tariff_idr_m.get((o, d))
        if rt is None or ct is None or abs(rt - ct) > 1e-9:
            changes.append(
                DatasetChange("Financial", f"Tariff {o}->{d}", f"{rt}", f"{ct}", "Rp M/TEU")
            )

    # Ports & Handling Hours
    for pcode in current.port_order:
        rp = reference.ports[pcode]
        cp = current.ports[pcode]
        for fld, lbl, unit in (
            ("name", "Port Name", ""),
            ("port_class", "Port Class", ""),
            ("region", "Region", ""),
            ("role", "Role", ""),
            ("is_3tp", "3TP Flag", ""),
            ("nominal_productivity_teu_per_hour", "Nominal Productivity", "TEU/hr"),
            ("handling_cost_idr_m", "Handling Cost", "Rp M/move"),
            ("transshipment_allowed", "Transshipment Allowed", ""),
            ("transshipment_yard_limit", "Transshipment Cap", "TEU/wk"),
            ("port_call_cost_factor", "Call Cost Factor", "x"),
            ("min_calls_per_week", "Min Calls/wk", "calls/wk"),
            ("min_demand_fulfillment_pct", "Min Fulfillment", "%"),
            ("restricted_vessel_types", "Restricted Vessels", ""),
        ):
            rv, cv = getattr(rp, fld), getattr(cp, fld)
            if rv != cv:
                changes.append(DatasetChange("Ports", f"{pcode} · {lbl}", str(rv), str(cv), unit))

    for k in sorted(current.vessels.keys()):
        for pcode in current.port_order:
            rh = reference.port_handling_hours.get((k, pcode))
            ch = current.port_handling_hours.get((k, pcode))
            if rh != ch:
                changes.append(
                    DatasetChange("Ports", f"Handling Time ({k} @ {pcode})", str(rh), str(ch), "hours")
                )

    # Fleet & Vessels
    for k in sorted(current.vessels.keys()):
        rv = reference.vessels[k]
        cv = current.vessels[k]
        for cat, fld, lbl, unit in (
            ("Fleet", "owned_fleet_count", "Owned Count", "vessels"),
            ("Fleet", "max_charter_count", "Max Charter", "vessels"),
            ("Fleet", "owned_fixed_cost_idr_m_per_day", "Owned Fixed Cost", "Rp M/day"),
            ("Fleet", "charter_cost_idr_m_per_day", "Charter Rate", "Rp M/day"),
            ("Vessels", "capacity_teu", "Capacity", "TEU"),
            ("Vessels", "max_speed_kn", "Max Speed", "kn"),
            ("Vessels", "reference_speed_kn", "Ref Speed", "kn"),
            ("Vessels", "reference_fuel_tpd", "Ref Sea Fuel", "t/day"),
            ("Vessels", "fuel_at_port_tpd", "Port Fuel", "t/day"),
            ("Vessels", "base_port_call_cost_idr_m", "Base Call Cost", "Rp M"),
        ):
            a, b = getattr(rv, fld), getattr(cv, fld)
            if a != b:
                changes.append(DatasetChange(cat, f"Type {k} · {lbl}", str(a), str(b), unit))

        r_opts = [(o.speed_kn, round(o.fuel_at_sea_table_tpd, 4), round(o.fuel_at_sea_powerlaw_tpd, 4)) for o in rv.speed_options]
        c_opts = [(o.speed_kn, round(o.fuel_at_sea_table_tpd, 4), round(o.fuel_at_sea_powerlaw_tpd, 4)) for o in cv.speed_options]
        if r_opts != c_opts:
            changes.append(
                DatasetChange(
                    "Vessels",
                    f"Type {k} · Speed/Fuel Options",
                    ", ".join(f"{s}kn:{f:.2f}" for s, f, _ in r_opts),
                    ", ".join(f"{s}kn:{f:.2f}" for s, f, _ in c_opts),
                    "kn / t/day",
                )
            )

    # Routes & Frequencies
    if reference.allowed_frequencies != current.allowed_frequencies:
        changes.append(
            DatasetChange(
                "Constraints",
                "Allowed Weekly Frequencies",
                str(list(reference.allowed_frequencies)),
                str(list(current.allowed_frequencies)),
                "x/wk",
            )
        )
    for rcode in sorted(current.routes.keys()):
        rr = reference.routes[rcode]
        cr = current.routes[rcode]
        if rr.allowed_vessel_types != cr.allowed_vessel_types:
            changes.append(
                DatasetChange(
                    "Constraints",
                    f"Route {rcode} Allowed Vessels",
                    ", ".join(rr.allowed_vessel_types),
                    ", ".join(cr.allowed_vessel_types),
                    "",
                )
            )

    # Financial & Environmental Params
    for cat, fld, lbl, unit in (
        ("Financial", "fuel_price_idr_m_per_ton", "Fuel Price", "Rp M/ton"),
        ("Financial", "transshipment_surcharge_idr_m", "Transshipment Surcharge", "Rp M/TEU"),
        ("Fleet", "layup_cost_fraction", "Lay-up Cost Fraction", "fraction"),
        ("Financial", "operating_weeks_per_year", "Operating Weeks/Year", "weeks"),
        ("Financial", "operating_days_per_year", "Operating Days/Year", "days"),
        ("Environmental", "co2_emission_factor_ton_per_ton", "CO₂ Emission Factor", "t CO₂/t HFO"),
        ("Environmental", "speed_fuel_exponent", "Speed-Fuel Exponent", ""),
        ("Environmental", "nm_to_km_conversion", "nm-to-km Factor", "km/nm"),
        ("Constraints", "max_slot_utilization_fraction", "Max Slot Utilization", "fraction"),
    ):
        a, b = getattr(reference.params, fld), getattr(current.params, fld)
        if abs(float(a) - float(b)) > 1e-9:
            changes.append(DatasetChange(cat, lbl, str(a), str(b), unit))

    # KPI Targets
    for row in diff_kpi_targets(reference.kpi_targets, current.kpi_targets):
        if row["is_modified"]:
            changes.append(
                DatasetChange(
                    "KPI Targets",
                    f"{row['KPI']} · {row['Indicator']}",
                    str(row["Official Casebook"]),
                    str(row["Active Target"]),
                    row["Unit"],
                )
            )

    return changes


def build_optimization_provenance(
    ds: KPNBDataset,
    dataset_name: str,
    dataset_version: int,
    objective: str,
    fuel_rate_mode: str,
) -> OptimizationProvenance:
    """Capture an immutable audit snapshot of the exact input dataset used by an optimization run."""
    return OptimizationProvenance(
        dataset_name=dataset_name,
        dataset_version=int(dataset_version),
        dataset_hash=compute_dataset_hash(ds),
        timestamp_utc=utc_now_iso(),
        objective=str(objective),
        fuel_rate_mode=str(fuel_rate_mode),
        kpi_targets={
            "max_cost_per_teu_idr_m": ds.kpi_targets.max_cost_per_teu_idr_m,
            "max_annual_cost_idr_m": ds.kpi_targets.max_annual_cost_idr_m,
            "min_total_slot_util": ds.kpi_targets.min_total_slot_util,
            "min_return_slot_util": ds.kpi_targets.min_return_slot_util,
            "min_total_demand_fulfillment": ds.kpi_targets.min_total_demand_fulfillment,
            "min_3tp_port_fulfillment": ds.kpi_targets.min_3tp_port_fulfillment,
            "min_other_port_fulfillment": ds.kpi_targets.min_other_port_fulfillment,
            "max_annual_co2_ton": ds.kpi_targets.max_annual_co2_ton,
            "max_emission_intensity_kg_per_teu_km": ds.kpi_targets.max_emission_intensity_kg_per_teu_km,
            "max_one_way_transit_days": ds.kpi_targets.max_one_way_transit_days,
        },
        input_parameters={
            "total_weekly_demand_teu": int(sum(ds.demand_base.values())),
            "od_pair_count": len(ds.demand_base),
            "fuel_price_idr_m_per_ton": ds.params.fuel_price_idr_m_per_ton,
            "co2_emission_factor_ton_per_ton": ds.params.co2_emission_factor_ton_per_ton,
            "transshipment_surcharge_idr_m": ds.params.transshipment_surcharge_idr_m,
            "max_slot_utilization_fraction": ds.params.max_slot_utilization_fraction,
            "layup_cost_fraction": ds.params.layup_cost_fraction,
            "fleet_owned": {k: v.owned_fleet_count for k, v in ds.vessels.items()},
            "fleet_max_charter": {k: v.max_charter_count for k, v in ds.vessels.items()},
            "scenario_multipliers": {
                "low": ds.scenario_multipliers.low,
                "base": ds.scenario_multipliers.base,
                "peak": ds.scenario_multipliers.peak,
                "return_plus_50": ds.scenario_multipliers.return_plus_50,
            },
        },
        dataset_snapshot=ds,
    )


class DatasetLibrary:
    """
    Per-session dataset repository preserving the immutable LNC 2027 Casebook Baseline
    and managing user-saved named scenarios/working datasets.
    """

    def __init__(self, reference_dataset: KPNBDataset) -> None:
        now = utc_now_iso()
        self._reference = reference_dataset
        self._records: dict[str, DatasetSnapshot] = {
            CASEBOOK_DATASET_NAME: DatasetSnapshot(
                name=CASEBOOK_DATASET_NAME,
                version=1,
                dataset_hash=compute_dataset_hash(reference_dataset),
                created_at_utc=now,
                updated_at_utc=now,
                is_casebook_baseline=True,
                notes="Immutable official LNC 2027 reference dataset (STUDYCASE LNC 2027.md).",
                dataset=reference_dataset,
            )
        }

    @property
    def reference_dataset(self) -> KPNBDataset:
        return self._reference

    def list_datasets(self) -> list[DatasetSnapshot]:
        """Return Casebook Baseline first, followed by saved user datasets alphabetically."""
        base = self._records[CASEBOOK_DATASET_NAME]
        others = sorted(
            (r for k, r in self._records.items() if k != CASEBOOK_DATASET_NAME),
            key=lambda x: x.name.lower(),
        )
        return [base, *others]

    def get(self, name: str) -> DatasetSnapshot:
        if name not in self._records:
            raise KeyError(f"Saved dataset '{name}' not found.")
        return self._records[name]

    def save_dataset(self, name: str, dataset: KPNBDataset, notes: str = "") -> DatasetSnapshot:
        clean = name.strip()
        if not clean:
            raise ValueError("Dataset name cannot be blank.")
        if clean.lower() == CASEBOOK_DATASET_NAME.lower():
            raise ValueError(
                f"'{CASEBOOK_DATASET_NAME}' is protected and cannot be overwritten. Choose a different name."
            )
        assert_valid_dataset(dataset)
        now = utc_now_iso()
        prev = self._records.get(clean)
        version = (prev.version + 1) if prev is not None else 1
        created = prev.created_at_utc if prev is not None else now
        snap = DatasetSnapshot(
            name=clean,
            version=version,
            dataset_hash=compute_dataset_hash(dataset),
            created_at_utc=created,
            updated_at_utc=now,
            is_casebook_baseline=False,
            notes=notes.strip(),
            dataset=dataset,
        )
        self._records[clean] = snap
        return snap

    def duplicate_dataset(self, source_name: str, new_name: str) -> DatasetSnapshot:
        src = self.get(source_name)
        clean = new_name.strip()
        if not clean:
            raise ValueError("New dataset name cannot be blank.")
        if clean.lower() == CASEBOOK_DATASET_NAME.lower():
            raise ValueError(f"Cannot duplicate using protected name '{CASEBOOK_DATASET_NAME}'.")
        if clean in self._records:
            raise ValueError(f"A dataset named '{clean}' already exists.")
        now = utc_now_iso()
        snap = DatasetSnapshot(
            name=clean,
            version=1,
            dataset_hash=src.dataset_hash,
            created_at_utc=now,
            updated_at_utc=now,
            is_casebook_baseline=False,
            notes=f"Duplicated from '{src.name}' (v{src.version}). {src.notes}".strip(),
            dataset=src.dataset,
        )
        self._records[clean] = snap
        return snap

    def rename_dataset(self, old_name: str, new_name: str) -> DatasetSnapshot:
        if old_name not in self._records:
            raise KeyError(f"Dataset '{old_name}' not found.")
        if self._records[old_name].is_casebook_baseline:
            raise ValueError(f"'{CASEBOOK_DATASET_NAME}' is protected and cannot be renamed.")
        clean = new_name.strip()
        if not clean:
            raise ValueError("New dataset name cannot be blank.")
        if clean.lower() == CASEBOOK_DATASET_NAME.lower():
            raise ValueError(f"Cannot rename to protected name '{CASEBOOK_DATASET_NAME}'.")
        if clean in self._records and clean != old_name:
            raise ValueError(f"A dataset named '{clean}' already exists.")
        old = self._records.pop(old_name)
        renamed = replace(old, name=clean, updated_at_utc=utc_now_iso())
        self._records[clean] = renamed
        return renamed

    def delete_dataset(self, name: str) -> None:
        if name not in self._records:
            raise KeyError(f"Dataset '{name}' not found.")
        if self._records[name].is_casebook_baseline:
            raise ValueError(f"'{CASEBOOK_DATASET_NAME}' is protected and cannot be deleted.")
        del self._records[name]


# ---------------------------------------------------------------------------
# Excel Dataset Export & Import (Round-Trip Validated Multi-Sheet Workbook)
# ---------------------------------------------------------------------------

def _style_sheet(ws) -> None:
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
        ws.column_dimensions[col_ltr].width = min(max(max_len + 3, 11), 38)


def export_dataset_to_excel_bytes(
    ds: KPNBDataset,
    name: str = CASEBOOK_DATASET_NAME,
    version: int = 1,
    notes: str = "",
) -> bytes:
    """Export a KPNBDataset into a structured, human-readable, round-trip importable .xlsx workbook."""
    buf = BytesIO()
    ds_hash = compute_dataset_hash(ds)

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # 1. Metadata
        pd.DataFrame(
            [
                {"Field": "dataset_name", "Value": name},
                {"Field": "dataset_version", "Value": int(version)},
                {"Field": "dataset_hash", "Value": ds_hash},
                {"Field": "exported_at_utc", "Value": utc_now_iso()},
                {"Field": "schema_version", "Value": DATASET_SCHEMA_VERSION},
                {"Field": "notes", "Value": notes},
                {"Field": "allowed_frequencies", "Value": ",".join(str(x) for x in ds.allowed_frequencies)},
            ]
        ).to_excel(writer, sheet_name="Metadata", index=False)

        # 2. Financial, Environmental & Demand Scenario Parameters
        fp = ds.params
        sm = ds.scenario_multipliers
        pd.DataFrame(
            [
                {"Parameter": "fuel_price_idr_m_per_ton", "Value": fp.fuel_price_idr_m_per_ton, "Unit": "Rp M/ton", "Category": "Financial"},
                {"Parameter": "transshipment_surcharge_idr_m", "Value": fp.transshipment_surcharge_idr_m, "Unit": "Rp M/TEU", "Category": "Financial"},
                {"Parameter": "layup_cost_fraction", "Value": fp.layup_cost_fraction, "Unit": "fraction", "Category": "Fleet"},
                {"Parameter": "operating_weeks_per_year", "Value": fp.operating_weeks_per_year, "Unit": "weeks/yr", "Category": "Financial"},
                {"Parameter": "operating_days_per_year", "Value": fp.operating_days_per_year, "Unit": "days/yr", "Category": "Financial"},
                {"Parameter": "co2_emission_factor_ton_per_ton", "Value": fp.co2_emission_factor_ton_per_ton, "Unit": "t CO2/t HFO", "Category": "Environmental"},
                {"Parameter": "speed_fuel_exponent", "Value": fp.speed_fuel_exponent, "Unit": "exponent", "Category": "Environmental"},
                {"Parameter": "nm_to_km_conversion", "Value": fp.nm_to_km_conversion, "Unit": "km/nm", "Category": "Environmental"},
                {"Parameter": "max_slot_utilization_fraction", "Value": fp.max_slot_utilization_fraction, "Unit": "fraction", "Category": "Constraints"},
                {"Parameter": "scenario_mult_low", "Value": sm.low, "Unit": "multiplier", "Category": "Demand"},
                {"Parameter": "scenario_mult_base", "Value": sm.base, "Unit": "multiplier", "Category": "Demand"},
                {"Parameter": "scenario_mult_peak", "Value": sm.peak, "Unit": "multiplier", "Category": "Demand"},
                {"Parameter": "scenario_mult_return_plus_50", "Value": sm.return_plus_50, "Unit": "multiplier", "Category": "Demand"},
            ]
        ).to_excel(writer, sheet_name="Financial_Env_Params", index=False)

        # 3. KPI Targets
        kt = ds.kpi_targets
        pd.DataFrame(
            [
                {"Parameter": "max_cost_per_teu_idr_m", "Value": kt.max_cost_per_teu_idr_m, "Unit": "Rp M/TEU"},
                {"Parameter": "max_annual_cost_idr_m", "Value": kt.max_annual_cost_idr_m, "Unit": "Rp M/yr"},
                {"Parameter": "min_total_slot_util", "Value": kt.min_total_slot_util, "Unit": "fraction"},
                {"Parameter": "min_return_slot_util", "Value": kt.min_return_slot_util, "Unit": "fraction"},
                {"Parameter": "min_total_demand_fulfillment", "Value": kt.min_total_demand_fulfillment, "Unit": "fraction"},
                {"Parameter": "min_3tp_port_fulfillment", "Value": kt.min_3tp_port_fulfillment, "Unit": "fraction"},
                {"Parameter": "min_other_port_fulfillment", "Value": kt.min_other_port_fulfillment, "Unit": "fraction"},
                {"Parameter": "max_annual_co2_ton", "Value": kt.max_annual_co2_ton, "Unit": "ton/yr"},
                {"Parameter": "max_emission_intensity_kg_per_teu_km", "Value": kt.max_emission_intensity_kg_per_teu_km, "Unit": "kg CO2/TEU-km"},
                {"Parameter": "max_one_way_transit_days", "Value": kt.max_one_way_transit_days, "Unit": "days"},
            ]
        ).to_excel(writer, sheet_name="KPI_Targets", index=False)

        # 4. Ports
        pd.DataFrame(
            [
                {
                    "code": p.code,
                    "name": p.name,
                    "port_class": p.port_class,
                    "region": p.region,
                    "role": p.role,
                    "is_3tp": bool(p.is_3tp),
                    "nominal_productivity_teu_per_hour": p.nominal_productivity_teu_per_hour,
                    "handling_cost_idr_m": p.handling_cost_idr_m,
                    "transshipment_allowed": bool(p.transshipment_allowed),
                    "transshipment_yard_limit": p.transshipment_yard_limit,
                    "port_call_cost_factor": p.port_call_cost_factor,
                    "min_calls_per_week": p.min_calls_per_week,
                    "min_demand_fulfillment_pct": p.min_demand_fulfillment_pct,
                    "restricted_vessel_types": ",".join(p.restricted_vessel_types),
                }
                for code in ds.port_order
                for p in [ds.ports[code]]
            ]
        ).to_excel(writer, sheet_name="Ports", index=False)

        # 5. Port Handling Hours
        h_rows = []
        for k in sorted(ds.vessels.keys()):
            row: dict[str, Any] = {"vessel_type": k}
            for pcode in ds.port_order:
                row[pcode] = ds.port_handling_hours.get((k, pcode))
            h_rows.append(row)
        pd.DataFrame(h_rows).to_excel(writer, sheet_name="Port_Handling_Hours", index=False)

        # 6. Vessels & Fleet
        pd.DataFrame(
            [
                {
                    "code": v.code,
                    "name": v.name,
                    "english_name": v.english_name,
                    "capacity_teu": v.capacity_teu,
                    "max_speed_kn": v.max_speed_kn,
                    "reference_speed_kn": v.reference_speed_kn,
                    "reference_fuel_tpd": v.reference_fuel_tpd,
                    "fuel_at_port_tpd": v.fuel_at_port_tpd,
                    "owned_fixed_cost_idr_m_per_day": v.owned_fixed_cost_idr_m_per_day,
                    "charter_cost_idr_m_per_day": v.charter_cost_idr_m_per_day,
                    "owned_fleet_count": v.owned_fleet_count,
                    "max_charter_count": v.max_charter_count,
                    "base_port_call_cost_idr_m": v.base_port_call_cost_idr_m,
                }
                for k in sorted(ds.vessels.keys())
                for v in [ds.vessels[k]]
            ]
        ).to_excel(writer, sheet_name="Vessels_Fleet", index=False)

        # 7. Vessel Speed Options
        spd_rows = []
        for k in sorted(ds.vessels.keys()):
            for opt in ds.vessels[k].speed_options:
                spd_rows.append(
                    {
                        "vessel_type": k,
                        "speed_kn": opt.speed_kn,
                        "fuel_at_sea_table_tpd": opt.fuel_at_sea_table_tpd,
                        "fuel_at_sea_powerlaw_tpd": opt.fuel_at_sea_powerlaw_tpd,
                    }
                )
        pd.DataFrame(spd_rows).to_excel(writer, sheet_name="Vessel_Speed_Options", index=False)

        # 8. Routes & Constraints
        pd.DataFrame(
            [
                {
                    "code": r.code,
                    "name": r.name,
                    "outbound_sequence": ",".join(r.outbound_sequence),
                    "allowed_vessel_types": ",".join(r.allowed_vessel_types),
                }
                for rcode in sorted(ds.routes.keys())
                for r in [ds.routes[rcode]]
            ]
        ).to_excel(writer, sheet_name="Routes_Constraints", index=False)

        # 9. OD Demand & Tariffs
        pd.DataFrame(
            [
                {
                    "origin": o,
                    "destination": d,
                    "weekly_demand_teu": ds.demand_base[(o, d)],
                    "freight_tariff_idr_m": ds.tariff_idr_m[(o, d)],
                    "direct_distance_nm": ds.distance_nm[(o, d)],
                }
                for o, d in ds.od_pairs
            ]
        ).to_excel(writer, sheet_name="OD_Demand_Tariffs", index=False)

        # 10. Distance Matrix
        dist_rows = []
        for o in ds.port_order:
            r_dict: dict[str, Any] = {"origin": o}
            for d in ds.port_order:
                r_dict[d] = ds.distance_nm[(o, d)]
            dist_rows.append(r_dict)
        pd.DataFrame(dist_rows).to_excel(writer, sheet_name="Distance_Matrix", index=False)

        for ws in writer.book.worksheets:
            _style_sheet(ws)

    return buf.getvalue()


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in {"true", "1", "yes", "y"}


def import_dataset_from_excel_bytes(
    raw_bytes: bytes,
    reference_ds: KPNBDataset,
) -> tuple[KPNBDataset, dict[str, Any]]:
    """
    Parse and strictly validate a previously exported KPNB dataset Excel workbook.
    Returns (KPNBDataset, metadata_dict) or raises DatasetValidationError.
    """
    required_sheets = {
        "Metadata",
        "Financial_Env_Params",
        "KPI_Targets",
        "Ports",
        "Port_Handling_Hours",
        "Vessels_Fleet",
        "Vessel_Speed_Options",
        "Routes_Constraints",
        "OD_Demand_Tariffs",
        "Distance_Matrix",
    }
    try:
        wb = openpyxl.load_workbook(BytesIO(raw_bytes), data_only=True)
    except Exception as exc:
        raise DatasetValidationError([f"Unable to read Excel workbook: {exc}"]) from exc

    missing = required_sheets - set(wb.sheetnames)
    if missing:
        raise DatasetValidationError(
            [f"Imported workbook is missing required worksheet(s): {', '.join(sorted(missing))}"]
        )

    sheets = pd.read_excel(BytesIO(raw_bytes), sheet_name=None, engine="openpyxl")

    try:
        # 1. Metadata
        meta_df = sheets["Metadata"]
        meta_map = {str(r["Field"]).strip(): r["Value"] for _, r in meta_df.iterrows()}
        freq_raw = str(meta_map.get("allowed_frequencies", "1,2"))
        allowed_frequencies = tuple(int(x.strip()) for x in freq_raw.split(",") if x.strip())

        # 2. Financial / Environmental / Scenario params
        p_df = sheets["Financial_Env_Params"]
        pmap = {str(r["Parameter"]).strip(): float(r["Value"]) for _, r in p_df.iterrows()}
        params = FinancialEnvParams(
            fuel_price_idr_m_per_ton=pmap["fuel_price_idr_m_per_ton"],
            co2_emission_factor_ton_per_ton=pmap["co2_emission_factor_ton_per_ton"],
            speed_fuel_exponent=pmap["speed_fuel_exponent"],
            transshipment_surcharge_idr_m=pmap["transshipment_surcharge_idr_m"],
            max_slot_utilization_fraction=pmap["max_slot_utilization_fraction"],
            layup_cost_fraction=pmap["layup_cost_fraction"],
            operating_weeks_per_year=int(round(pmap["operating_weeks_per_year"])),
            operating_days_per_year=int(round(pmap["operating_days_per_year"])),
            nm_to_km_conversion=pmap["nm_to_km_conversion"],
        )
        sm = DemandScenarioMultipliers(
            low=pmap.get("scenario_mult_low", 0.85),
            base=pmap.get("scenario_mult_base", 1.00),
            peak=pmap.get("scenario_mult_peak", 1.15),
            return_plus_50=pmap.get("scenario_mult_return_plus_50", 1.50),
        )

        # 3. KPI Targets
        k_df = sheets["KPI_Targets"]
        kmap = {str(r["Parameter"]).strip(): float(r["Value"]) for _, r in k_df.iterrows()}
        kpi_targets = KPITargets(
            max_cost_per_teu_idr_m=kmap["max_cost_per_teu_idr_m"],
            max_annual_cost_idr_m=kmap["max_annual_cost_idr_m"],
            min_total_slot_util=kmap["min_total_slot_util"],
            min_return_slot_util=kmap["min_return_slot_util"],
            min_total_demand_fulfillment=kmap["min_total_demand_fulfillment"],
            min_3tp_port_fulfillment=kmap["min_3tp_port_fulfillment"],
            min_other_port_fulfillment=kmap["min_other_port_fulfillment"],
            max_annual_co2_ton=kmap["max_annual_co2_ton"],
            max_emission_intensity_kg_per_teu_km=kmap["max_emission_intensity_kg_per_teu_km"],
            max_one_way_transit_days=kmap["max_one_way_transit_days"],
        )

        # 4. Ports
        ports_df = sheets["Ports"]
        port_order = tuple(str(x).strip() for x in ports_df["code"].tolist())
        ports: dict[str, PortSpec] = {}
        for _, r in ports_df.iterrows():
            code = str(r["code"]).strip()
            rv = r.get("restricted_vessel_types", "")
            restricted = (
                tuple(x.strip() for x in str(rv).split(",") if x.strip())
                if pd.notna(rv) and str(rv).strip() not in ("", "nan", "None")
                else ()
            )
            ylim = r.get("transshipment_yard_limit")
            ports[code] = PortSpec(
                code=code,
                name=str(r["name"]).strip(),
                port_class=str(r["port_class"]).strip(),
                region=str(r["region"]).strip(),
                role=str(r["role"]).strip(),
                is_3tp=_parse_bool(r["is_3tp"]),
                nominal_productivity_teu_per_hour=int(round(float(r["nominal_productivity_teu_per_hour"]))),
                handling_cost_idr_m=float(r["handling_cost_idr_m"]),
                transshipment_allowed=_parse_bool(r["transshipment_allowed"]),
                transshipment_yard_limit=None if pd.isna(ylim) else float(ylim),
                port_call_cost_factor=float(r["port_call_cost_factor"]),
                min_calls_per_week=int(round(float(r["min_calls_per_week"]))),
                min_demand_fulfillment_pct=float(r["min_demand_fulfillment_pct"]),
                restricted_vessel_types=restricted,
            )

        # 5. Port Handling Hours
        h_df = sheets["Port_Handling_Hours"]
        port_handling_hours: dict[tuple[str, str], Optional[int]] = {}
        for _, r in h_df.iterrows():
            vcode = str(r["vessel_type"]).strip()
            for pcode in port_order:
                val = r.get(pcode)
                port_handling_hours[(vcode, pcode)] = None if pd.isna(val) else int(round(float(val)))

        # 6 & 7. Vessels & Speed Options
        spd_df = sheets["Vessel_Speed_Options"]
        speeds_by_v: dict[str, list[SpeedOption]] = {}
        for _, r in spd_df.iterrows():
            vk = str(r["vessel_type"]).strip()
            speeds_by_v.setdefault(vk, []).append(
                SpeedOption(
                    speed_kn=float(r["speed_kn"]),
                    fuel_at_sea_table_tpd=float(r["fuel_at_sea_table_tpd"]),
                    fuel_at_sea_powerlaw_tpd=float(r["fuel_at_sea_powerlaw_tpd"]),
                )
            )

        v_df = sheets["Vessels_Fleet"]
        vessels: dict[str, VesselSpec] = {}
        for _, r in v_df.iterrows():
            vk = str(r["code"]).strip()
            opts = tuple(sorted(speeds_by_v.get(vk, []), key=lambda x: x.speed_kn))
            vessels[vk] = VesselSpec(
                code=vk,
                name=str(r["name"]).strip(),
                english_name=str(r["english_name"]).strip(),
                capacity_teu=int(round(float(r["capacity_teu"]))),
                max_speed_kn=float(r["max_speed_kn"]),
                reference_speed_kn=float(r["reference_speed_kn"]),
                reference_fuel_tpd=float(r["reference_fuel_tpd"]),
                speed_options=opts,
                fuel_at_port_tpd=float(r["fuel_at_port_tpd"]),
                owned_fixed_cost_idr_m_per_day=float(r["owned_fixed_cost_idr_m_per_day"]),
                charter_cost_idr_m_per_day=float(r["charter_cost_idr_m_per_day"]),
                owned_fleet_count=int(round(float(r["owned_fleet_count"]))),
                max_charter_count=int(round(float(r["max_charter_count"]))),
                base_port_call_cost_idr_m=float(r["base_port_call_cost_idr_m"]),
            )

        # 8. Routes
        r_df = sheets["Routes_Constraints"]
        routes: dict[str, RouteSpec] = {}
        for _, r in r_df.iterrows():
            rc = str(r["code"]).strip()
            seq = tuple(x.strip() for x in str(r["outbound_sequence"]).split(",") if x.strip())
            av = tuple(x.strip() for x in str(r["allowed_vessel_types"]).split(",") if x.strip())
            routes[rc] = RouteSpec(
                code=rc,
                name=str(r["name"]).strip(),
                outbound_sequence=seq,
                allowed_vessel_types=av,
            )

        # 9. OD Demand & Tariffs
        od_df = sheets["OD_Demand_Tariffs"]
        demand_base: dict[tuple[str, str], int] = {}
        tariff_idr_m: dict[tuple[str, str], float] = {}
        for _, r in od_df.iterrows():
            o = str(r["origin"]).strip()
            d = str(r["destination"]).strip()
            demand_base[(o, d)] = int(round(float(r["weekly_demand_teu"])))
            tariff_idr_m[(o, d)] = float(r["freight_tariff_idr_m"])

        # 10. Distance Matrix
        dm_df = sheets["Distance_Matrix"]
        distance_nm: dict[tuple[str, str], int] = {}
        for _, r in dm_df.iterrows():
            o = str(r["origin"]).strip()
            for d in port_order:
                distance_nm[(o, d)] = int(round(float(r[d])))

    except KeyError as exc:
        raise DatasetValidationError([f"Missing required column or parameter key in Excel file: {exc}"]) from exc
    except Exception as exc:
        raise DatasetValidationError([f"Error parsing imported Excel dataset: {exc}"]) from exc

    ds = KPNBDataset(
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
        kpi_targets=kpi_targets,
        official_baseline=reference_ds.official_baseline,
        scenario_multipliers=sm,
    )
    assert_valid_dataset(ds)

    meta_out = {
        "name": str(meta_map.get("dataset_name", "Imported Dataset")).strip() or "Imported Dataset",
        "notes": "" if pd.isna(meta_map.get("notes", "")) else str(meta_map.get("notes", "")).strip(),
        "source_hash": str(meta_map.get("dataset_hash", "")).strip(),
    }
    return ds, meta_out
