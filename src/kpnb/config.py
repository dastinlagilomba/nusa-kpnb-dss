"""Configuration dataclasses and objective definitions for KPNB simulation and MILP optimization."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class FuelRateMode(str, Enum):
    """Convention for vessel sea fuel consumption rate."""

    POWER_LAW = "power_law"  # Exact f_ref * (v / v_ref)^2.6 (reproduces official baseline to 0.000%)
    TABLE_D5A = "table_d5a"  # Literal 2-decimal printed values in Tabel D.5a


class ObjectiveMode(str, Enum):
    """Supported optimization and configuration ranking objectives (all mathematically exact)."""

    # Cost-oriented objectives
    MIN_COST_PER_TEU = "min_cost_per_teu"                # min C_total / Q_annual (Dinkelbach fractional MILP)
    MIN_TOTAL_COST = "min_total_cost"                    # min C_total (linear MILP)

    # Financial objectives
    MAX_CONTRIBUTION = "max_contribution"                # max (Rev_annual - C_total) (linear MILP)
    MAX_REVENUE = "max_revenue"                          # max Rev_annual (linear MILP)
    MAX_OPERATING_MARGIN = "max_operating_margin"        # max (Rev - C_total) / Rev (Dinkelbach fractional MILP)

    # Operational objectives
    MAX_TOTAL_SLOT_UTIL = "max_total_slot_util"          # max Total laden TEU-nm / Nominal slot-nm (Dinkelbach)
    MAX_RETURN_SLOT_UTIL = "max_return_slot_util"        # max Return laden TEU-nm / Return slot-nm (Dinkelbach)
    MAX_DEMAND_FULFILLMENT = "max_demand_fulfillment"    # max Shipped TEU / Total demand (linear MILP)

    # Environmental objectives
    MIN_CO2_EMISSIONS = "min_co2_emissions"              # min Annual CO2 ton/yr (linear MILP)
    MIN_EMISSION_INTENSITY = "min_emission_intensity"    # min (1000 * CO2) / Direct TEU-km (Dinkelbach)


OBJECTIVE_METADATA: dict[ObjectiveMode, dict[str, object]] = {
    ObjectiveMode.MIN_COST_PER_TEU: {
        "label": "Lowest Cost per Transported TEU",
        "category": "Cost",
        "direction": "min",
        "unit": "Rp M/TEU",
        "is_fractional": True,
        "formula": "min Annual Operating Cost / Annual Shipped TEU",
    },
    ObjectiveMode.MIN_TOTAL_COST: {
        "label": "Lowest Annual Operating Cost",
        "category": "Cost",
        "direction": "min",
        "unit": "Rp M/yr",
        "is_fractional": False,
        "formula": "min Total Annual Operating Cost (Fleet + Fuel + Calls + Handling + Transshipment)",
    },
    ObjectiveMode.MAX_CONTRIBUTION: {
        "label": "Highest Annual Operating Contribution",
        "category": "Financial",
        "direction": "max",
        "unit": "Rp M/yr",
        "is_fractional": False,
        "formula": "max (Annual Freight Revenue − Annual Operating Cost)",
    },
    ObjectiveMode.MAX_REVENUE: {
        "label": "Highest Annual Revenue",
        "category": "Financial",
        "direction": "max",
        "unit": "Rp M/yr",
        "is_fractional": False,
        "formula": "max Annual Freight Revenue (52 × Σ x_od × tariff_od)",
    },
    ObjectiveMode.MAX_OPERATING_MARGIN: {
        "label": "Highest Operating Margin",
        "category": "Financial",
        "direction": "max",
        "unit": "%",
        "is_fractional": True,
        "formula": "max 100 × (Annual Revenue − Annual Operating Cost) / Annual Revenue",
    },
    ObjectiveMode.MAX_TOTAL_SLOT_UTIL: {
        "label": "Highest Total Slot Utilization",
        "category": "Operational",
        "direction": "max",
        "unit": "%",
        "is_fractional": True,
        "formula": "max 100 × Σ(load × d_leg) / Σ(nominal_cap × d_leg)",
    },
    ObjectiveMode.MAX_RETURN_SLOT_UTIL: {
        "label": "Highest Return Slot Utilization",
        "category": "Operational",
        "direction": "max",
        "unit": "%",
        "is_fractional": True,
        "formula": "max 100 × Σ_ret(load × d_leg) / Σ_ret(nominal_cap × d_leg)",
    },
    ObjectiveMode.MAX_DEMAND_FULFILLMENT: {
        "label": "Highest Demand Fulfillment",
        "category": "Operational",
        "direction": "max",
        "unit": "%",
        "is_fractional": False,
        "formula": "max 100 × (Annual Shipped TEU / Annual Total Demand TEU)",
    },
    ObjectiveMode.MIN_CO2_EMISSIONS: {
        "label": "Lowest Annual CO₂ Emissions",
        "category": "Environmental",
        "direction": "min",
        "unit": "ton/yr",
        "is_fractional": False,
        "formula": "min Annual Operational CO₂ Emissions (ton/year)",
    },
    ObjectiveMode.MIN_EMISSION_INTENSITY: {
        "label": "Lowest Emission Intensity",
        "category": "Environmental",
        "direction": "min",
        "unit": "kg CO₂/TEU-km",
        "is_fractional": True,
        "formula": "min (1000 × Annual CO₂) / Annual Direct OD TEU-km",
    },
}


@dataclass(frozen=True)
class SimulationConfig:
    """Operational and economic parameters (overrideable for sensitivity analysis)."""

    scenario_name: str = "base"  # "base", "low", "peak", "return_plus_50"
    demand_multiplier: Optional[float] = None                 # Optional override scaling all OD demand
    return_cargo_multiplier: Optional[float] = None           # Optional override scaling westbound return OD demand
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW
    fuel_price_idr_m_per_ton: Optional[float] = None          # Default: 11.0 from dataset
    co2_factor_ton_per_ton_fuel: Optional[float] = None       # Default: 3.114 from dataset
    transshipment_surcharge_idr_m: Optional[float] = None     # Default: 0.50 from dataset
    max_one_way_transit_days: Optional[float] = None          # Default: 14.5 from dataset
    yard_limit_overrides: dict[str, float] = field(default_factory=dict)
    enforce_kpi_targets: bool = True                          # Enforce all 8 mandatory KPI constraints
    enforce_service_standards: bool = True                    # Enforce min calls, transit, fulfillment


@dataclass(frozen=True)
class OptimizationConfig:
    """MILP solver and Dinkelbach fractional optimization settings."""

    objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU
    integer_cargo_flows: bool = False          # Continuous by default (fractional 237.5 TEU leg cap)
    forbid_same_route_transfer: bool = True    # Prevent artificial unloading & re-boarding same route
    dinkelbach_tol: float = 1e-6               # Tolerance on F(lambda)
    dinkelbach_max_iter: int = 20
    mip_rel_gap: float = 0.0                   # 0.0 proves 0.00% global optimality
    mip_abs_gap: float = 1e-6
    time_limit_sec: float = 120.0
    threads: int = 0                           # 0 = HiGHS default
    verbose: bool = False
