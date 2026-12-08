"""Scenario Management Library, Mode A (Fixed) vs Mode B (Re-Opt) Sensitivity Engine, and DSS Excel Exporter."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from io import BytesIO
from typing import Any, Optional

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from kpnb.config import (
    OBJECTIVE_METADATA,
    FuelRateMode,
    ObjectiveMode,
    OptimizationConfig,
    SimulationConfig,
)
from kpnb.configuration_explorer import (
    ConfigurationRecord,
    get_violated_kpi_labels,
    make_configuration_record,
)
from kpnb.data_loader import KPNBDataset
from kpnb.dataset_manager import compute_dataset_hash, utc_now_iso
from kpnb.kpi_calculator import NetworkEvaluation
from kpnb.manual_simulator import ManualRouteConfig, simulate_manual_configuration
from kpnb.optimizer.dinkelbach import extract_objective_value, solve_kpnb_optimization


@dataclass(frozen=True)
class SavedScenarioRecord:
    """Named operational/economic scenario definition with optional cached Fixed vs Re-Opt results."""

    name: str
    description: str
    is_official_preset: bool
    scenario_name: str = "base"                                  # "base", "low", "peak", "return_plus_50"
    demand_multiplier: Optional[float] = None                    # Additional scale on all OD demand
    return_cargo_multiplier: Optional[float] = None              # Additional scale on westbound return cargo
    fuel_price_idr_m_per_ton: Optional[float] = None             # Override fuel price (Rp M/ton)
    max_one_way_transit_days: Optional[float] = None             # Override max 1-way transit limit (days)
    transshipment_surcharge_idr_m: Optional[float] = None        # Override transshipment surcharge (Rp M/TEU)
    tariff_multiplier: float = 1.0                               # Optional freight tariff scaling (1.0 = base)
    max_slot_utilization_fraction: Optional[float] = None        # Optional override on leg slot cap fraction
    co2_factor_ton_per_ton_fuel: Optional[float] = None          # Optional CO2 factor override
    yard_limit_overrides: tuple[tuple[str, float], ...] = ()     # Immutable sorted (port, limit) pairs
    created_at_utc: str = ""
    updated_at_utc: str = ""

    @property
    def yard_limit_dict(self) -> dict[str, float]:
        return {p: float(v) for p, v in self.yard_limit_overrides}


@dataclass(frozen=True)
class ScenarioComparisonOutcome:
    """Result of running Mode A (Fixed Selected Config) and optional Mode B (Re-Optimized) for one scenario."""

    scenario: SavedScenarioRecord
    selected_config_id: str
    objective_used: ObjectiveMode
    # Mode A — Fixed Configuration Simulation
    fixed_eval: NetworkEvaluation
    fixed_ops_feasible: bool
    fixed_kpi_compliant: bool
    fixed_financially_attractive: bool
    fixed_violated_kpis: tuple[str, ...]
    # Mode B — Re-Optimization (optional)
    reopt_eval: Optional[NetworkEvaluation]
    reopt_record: Optional[ConfigurationRecord]
    reopt_strict_kpi_feasible: bool
    reopt_proven_optimal: bool
    reopt_solver_status: str
    reopt_gap_pct: Optional[float]
    reopt_wall_time_sec: float
    network_changed: Optional[bool]
    modified_dataset: KPNBDataset


def build_official_casebook_scenarios() -> list[SavedScenarioRecord]:
    """Return the 8 protected official LNC 2027 casebook scenarios (demand, return cargo, transit limits)."""
    now = utc_now_iso()
    return [
        SavedScenarioRecord(
            name="Official · Base Demand (100%)",
            description="Official LNC 2027 base demand (828 TEU/wk, Rp 11.0M/t fuel, 14.5d transit).",
            is_official_preset=True,
            scenario_name="base",
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Low Demand (85%)",
            description="Official LNC 2027 Low Demand scenario (85% via Decimal ROUND_HALF_UP = 708 TEU/wk).",
            is_official_preset=True,
            scenario_name="low",
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Peak Demand (115%)",
            description="Official LNC 2027 Peak Demand scenario (115% via Decimal ROUND_HALF_UP = 953 TEU/wk).",
            is_official_preset=True,
            scenario_name="peak",
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Return Cargo (+50%)",
            description="Official LNC 2027 Return Cargo growth (+50% on 20 westbound OD pairs = 933 TEU/wk).",
            is_official_preset=True,
            scenario_name="return_plus_50",
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Transit Limit 14.5 Days",
            description="Baseline service standard: max one-way transit <= 14.5 days.",
            is_official_preset=True,
            scenario_name="base",
            max_one_way_transit_days=14.5,
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Transit Limit 13.0 Days",
            description="Tighter transit service standard: max one-way transit <= 13.0 days.",
            is_official_preset=True,
            scenario_name="base",
            max_one_way_transit_days=13.0,
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Transit Limit 12.0 Days",
            description="Strict transit service standard: max one-way transit <= 12.0 days.",
            is_official_preset=True,
            scenario_name="base",
            max_one_way_transit_days=12.0,
            created_at_utc=now,
            updated_at_utc=now,
        ),
        SavedScenarioRecord(
            name="Official · Transit Limit 11.0 Days",
            description="Extreme transit service standard: max one-way transit <= 11.0 days.",
            is_official_preset=True,
            scenario_name="base",
            max_one_way_transit_days=11.0,
            created_at_utc=now,
            updated_at_utc=now,
        ),
    ]


class ScenarioLibrary:
    """
    Per-session Scenario Management repository supporting Save, Load, Duplicate, Rename, Delete,
    and comparison while protecting all Official LNC 2027 Casebook presets.
    """

    def __init__(self) -> None:
        self._scenarios: dict[str, SavedScenarioRecord] = {
            sc.name: sc for sc in build_official_casebook_scenarios()
        }
        self._outcomes: dict[str, ScenarioComparisonOutcome] = {}

    def list_scenarios(self) -> list[SavedScenarioRecord]:
        officials = [s for s in self._scenarios.values() if s.is_official_preset]
        customs = sorted(
            (s for s in self._scenarios.values() if not s.is_official_preset),
            key=lambda x: x.name.lower(),
        )
        return officials + customs

    def get(self, name: str) -> SavedScenarioRecord:
        if name not in self._scenarios:
            raise KeyError(f"Scenario '{name}' not found.")
        return self._scenarios[name]

    def get_outcome(self, name: str) -> Optional[ScenarioComparisonOutcome]:
        return self._outcomes.get(name)

    def store_outcome(self, name: str, outcome: ScenarioComparisonOutcome) -> None:
        self._outcomes[name] = outcome

    def save_scenario(self, scenario: SavedScenarioRecord) -> SavedScenarioRecord:
        clean = scenario.name.strip()
        if not clean:
            raise ValueError("Scenario name cannot be blank.")
        existing = self._scenarios.get(clean)
        if existing is not None and existing.is_official_preset:
            raise ValueError(f"Official preset '{clean}' is protected and cannot be overwritten.")
        now = utc_now_iso()
        saved = replace(
            scenario,
            name=clean,
            is_official_preset=False,
            created_at_utc=existing.created_at_utc if existing is not None else now,
            updated_at_utc=now,
        )
        self._scenarios[clean] = saved
        return saved

    def duplicate_scenario(self, source_name: str, new_name: str) -> SavedScenarioRecord:
        src = self.get(source_name)
        clean = new_name.strip()
        if not clean:
            raise ValueError("New scenario name cannot be blank.")
        if clean in self._scenarios:
            raise ValueError(f"A scenario named '{clean}' already exists.")
        now = utc_now_iso()
        dup = replace(
            src,
            name=clean,
            is_official_preset=False,
            description=(f"Duplicated from '{src.name}'. {src.description}").strip(),
            created_at_utc=now,
            updated_at_utc=now,
        )
        self._scenarios[clean] = dup
        return dup

    def rename_scenario(self, old_name: str, new_name: str) -> SavedScenarioRecord:
        src = self.get(old_name)
        if src.is_official_preset:
            raise ValueError(f"Official preset '{old_name}' is protected and cannot be renamed.")
        clean = new_name.strip()
        if not clean:
            raise ValueError("New scenario name cannot be blank.")
        if clean in self._scenarios and clean != old_name:
            raise ValueError(f"A scenario named '{clean}' already exists.")
        del self._scenarios[old_name]
        renamed = replace(src, name=clean, updated_at_utc=utc_now_iso())
        self._scenarios[clean] = renamed
        if old_name in self._outcomes:
            self._outcomes[clean] = self._outcomes.pop(old_name)
        return renamed

    def delete_scenario(self, name: str) -> None:
        src = self.get(name)
        if src.is_official_preset:
            raise ValueError(f"Official preset '{name}' is protected and cannot be deleted.")
        del self._scenarios[name]
        self._outcomes.pop(name, None)


def build_modified_dataset_for_scenario(
    dataset: KPNBDataset,
    sc: SavedScenarioRecord,
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    enforce_kpi_targets: bool = True,
) -> tuple[KPNBDataset, SimulationConfig]:
    """
    Apply scenario parameter modifications cleanly so Mode A (Fixed) and Mode B (Re-Opt)
    run on the exact same modified dataset and SimulationConfig.
    """
    ds_eff = dataset
    if abs(float(sc.tariff_multiplier) - 1.0) > 1e-9:
        ds_eff = replace(
            ds_eff,
            tariff_idr_m={od: float(t) * float(sc.tariff_multiplier) for od, t in ds_eff.tariff_idr_m.items()},
        )
    if sc.max_slot_utilization_fraction is not None:
        ds_eff = replace(
            ds_eff,
            params=replace(
                ds_eff.params,
                max_slot_utilization_fraction=float(sc.max_slot_utilization_fraction),
            ),
        )
    sim_cfg = SimulationConfig(
        scenario_name=sc.scenario_name,
        demand_multiplier=sc.demand_multiplier,
        return_cargo_multiplier=sc.return_cargo_multiplier,
        fuel_rate_mode=fuel_rate_mode,
        fuel_price_idr_m_per_ton=sc.fuel_price_idr_m_per_ton,
        co2_factor_ton_per_ton_fuel=sc.co2_factor_ton_per_ton_fuel,
        transshipment_surcharge_idr_m=sc.transshipment_surcharge_idr_m,
        max_one_way_transit_days=sc.max_one_way_transit_days,
        yard_limit_overrides=sc.yard_limit_dict,
        enforce_kpi_targets=enforce_kpi_targets,
        enforce_service_standards=True,
    )
    return ds_eff, sim_cfg


def evaluate_scenario_fixed_and_reopt(
    dataset: KPNBDataset,
    selected_record: ConfigurationRecord,
    scenario: SavedScenarioRecord,
    objective: ObjectiveMode = ObjectiveMode.MIN_COST_PER_TEU,
    *,
    fuel_rate_mode: FuelRateMode = FuelRateMode.POWER_LAW,
    run_reopt: bool = True,
    mip_rel_gap: float = 0.005,
    time_limit_sec: float = 25.0,
    threads: int = 2,
    dataset_name: str = "Working Dataset",
    dataset_version: int = 1,
) -> ScenarioComparisonOutcome:
    """
    Execute Mode A (Fixed Configuration Simulation on selected_record) and optionally
    Mode B (Re-Optimization under the selected ranking objective on the exact same modified dataset).
    """
    import time

    ds_eff, sim_cfg_fixed = build_modified_dataset_for_scenario(
        dataset, scenario, fuel_rate_mode=fuel_rate_mode, enforce_kpi_targets=True
    )

    fixed_rcs = [
        ManualRouteConfig(m.route_code, m.vessel_type, m.speed_kn, m.frequency_per_week)
        for m in sorted(selected_record.evaluation.active_modes, key=lambda x: x.route_code)
    ]
    # Preserve exact owned/chartered fleet assignment from selected configuration
    own_by_t = {k: fb.owned_used for k, fb in selected_record.evaluation.fleet.by_type.items()}
    cht_by_t = {k: fb.chartered for k, fb in selected_record.evaluation.fleet.by_type.items()}

    # Mode A: keep route & fleet configuration unchanged; re-optimize cargo flows for modified demand/costs
    sim_res = simulate_manual_configuration(
        dataset=ds_eff,
        route_configs=fixed_rcs,
        sim_cfg=sim_cfg_fixed,
        fleet_owned_by_type=own_by_t,
        fleet_chartered_by_type=cht_by_t,
        auto_cargo_objective=objective,
        enforce_fulfillment_floors_in_auto_cargo=True,
    )
    fixed_ev = sim_res.evaluation
    fixed_ops_ok = bool(fixed_ev.all_operational_constraints_pass)
    fixed_kpi_ok = bool(fixed_ev.all_kpis_pass and fixed_ops_ok)
    fixed_fin_ok = bool(fixed_ev.annual_contribution_idr_m >= -1e-6)
    fixed_viols = tuple(get_violated_kpi_labels(fixed_ev))

    reopt_ev: Optional[NetworkEvaluation] = None
    reopt_rec: Optional[ConfigurationRecord] = None
    reopt_strict = False
    reopt_proven = False
    reopt_status = "Not Run (Mode A Only)"
    reopt_gap: Optional[float] = None
    reopt_time = 0.0
    net_changed: Optional[bool] = None

    if run_reopt:
        t0 = time.perf_counter()
        opt_cfg = OptimizationConfig(
            objective=objective,
            mip_rel_gap=float(mip_rel_gap),
            time_limit_sec=float(time_limit_sec),
            dinkelbach_max_iter=8,
            threads=int(threads),
        )
        res = solve_kpnb_optimization(ds_eff, sim_cfg=sim_cfg_fixed, opt_cfg=opt_cfg)
        if res.feasible and res.evaluation is not None:
            reopt_strict = True
        else:
            # Transparent operational-feasibility fallback when strict 8-KPI is proven infeasible
            _, sim_cfg_ops = build_modified_dataset_for_scenario(
                dataset, scenario, fuel_rate_mode=fuel_rate_mode, enforce_kpi_targets=False
            )
            res = solve_kpnb_optimization(ds_eff, sim_cfg=sim_cfg_ops, opt_cfg=opt_cfg)
            reopt_strict = False

        reopt_time = time.perf_counter() - t0
        reopt_status = res.solver_status + ("" if reopt_strict else " (Strict 8-KPI Infeasible -> Ops Fallback)")
        reopt_proven = bool(res.proven_optimal)
        reopt_gap = res.fractional_optimality_gap_pct

        if res.feasible and res.evaluation is not None:
            reopt_ev = res.evaluation
            reopt_rec = make_configuration_record(
                reopt_ev,
                source="optimizer",
                dataset_name=f"{dataset_name} [{scenario.name}]",
                dataset_version=dataset_version,
                dataset_hash=compute_dataset_hash(ds_eff),
                scenario_name=scenario.scenario_name,
                label=f"Re-Opt ({scenario.name})",
                generated_for_objective=objective.value,
                proven_optimal=res.proven_optimal,
                solver_status=reopt_status,
                optimality_gap_pct=res.fractional_optimality_gap_pct,
                diagnostics=res.diagnostics,
            )
            net_changed = reopt_rec.signature != selected_record.signature

    return ScenarioComparisonOutcome(
        scenario=scenario,
        selected_config_id=selected_record.config_id,
        objective_used=objective,
        fixed_eval=fixed_ev,
        fixed_ops_feasible=fixed_ops_ok,
        fixed_kpi_compliant=fixed_kpi_ok,
        fixed_financially_attractive=fixed_fin_ok,
        fixed_violated_kpis=fixed_viols,
        reopt_eval=reopt_ev,
        reopt_record=reopt_rec,
        reopt_strict_kpi_feasible=reopt_strict,
        reopt_proven_optimal=reopt_proven,
        reopt_solver_status=reopt_status,
        reopt_gap_pct=reopt_gap,
        reopt_wall_time_sec=reopt_time,
        network_changed=net_changed,
        modified_dataset=ds_eff,
    )


def build_eight_kpi_scorecard_rows(dataset: KPNBDataset, ev: NetworkEvaluation) -> list[dict[str, Any]]:
    """Build structured 8-KPI scorecard rows showing Actual, Target, Status, and Difference from Target."""
    t = dataset.kpi_targets
    rows = [
        {
            "KPI": "KPI 1",
            "Indicator": "Cost per Transported TEU",
            "Actual": round(ev.cost_per_teu_idr_m, 4),
            "Target": f"<= {t.max_cost_per_teu_idr_m:.2f}",
            "Difference from Target": f"{ev.cost_per_teu_idr_m - t.max_cost_per_teu_idr_m:+.4f}",
            "Unit": "Rp M/TEU",
            "Status": "Achieved" if ev.kpi_pass["KPI_1_cost_per_teu"] else "Violated",
        },
        {
            "KPI": "KPI 2",
            "Indicator": "Total Annual Operating Cost",
            "Actual": round(ev.annual_total_cost_idr_m / 1000.0, 2),
            "Target": f"<= {t.max_annual_cost_idr_m / 1000.0:.2f}",
            "Difference from Target": f"{(ev.annual_total_cost_idr_m - t.max_annual_cost_idr_m) / 1000.0:+.2f}",
            "Unit": "Rp B/yr",
            "Status": "Achieved" if ev.kpi_pass["KPI_2_annual_cost"] else "Violated",
        },
        {
            "KPI": "KPI 3",
            "Indicator": "Total Laden Slot Utilization",
            "Actual": round(ev.total_slot_util_pct, 2),
            "Target": f">= {100.0 * t.min_total_slot_util:.1f}",
            "Difference from Target": f"{ev.total_slot_util_pct - 100.0 * t.min_total_slot_util:+.2f}",
            "Unit": "%",
            "Status": "Achieved" if ev.kpi_pass["KPI_3_total_slot_util"] else "Violated",
        },
        {
            "KPI": "KPI 4",
            "Indicator": "Return-Leg Slot Utilization",
            "Actual": round(ev.return_slot_util_pct, 2),
            "Target": f">= {100.0 * t.min_return_slot_util:.1f}",
            "Difference from Target": f"{ev.return_slot_util_pct - 100.0 * t.min_return_slot_util:+.2f}",
            "Unit": "%",
            "Status": "Achieved" if ev.kpi_pass["KPI_4_return_slot_util"] else "Violated",
        },
        {
            "KPI": "KPI 5",
            "Indicator": "Network & Port Demand Fulfillment",
            "Actual": round(ev.total_demand_fulfillment_pct, 2),
            "Target": f">= {100.0 * t.min_total_demand_fulfillment:.0f}% (3TP>={100.0*t.min_3tp_port_fulfillment:.0f}%, oth>={100.0*t.min_other_port_fulfillment:.0f}%)",
            "Difference from Target": f"{ev.total_demand_fulfillment_pct - 100.0 * t.min_total_demand_fulfillment:+.2f} pp (net)",
            "Unit": "%",
            "Status": "Achieved" if ev.kpi_pass["KPI_5_demand_fulfillment"] else "Violated",
        },
        {
            "KPI": "KPI 6",
            "Indicator": "Operational CO₂ Emissions",
            "Actual": round(ev.annual_co2_ton, 1),
            "Target": f"<= {t.max_annual_co2_ton:,.0f}",
            "Difference from Target": f"{ev.annual_co2_ton - t.max_annual_co2_ton:+,.1f}",
            "Unit": "ton/yr",
            "Status": "Achieved" if ev.kpi_pass["KPI_6_co2_emissions"] else "Violated",
        },
        {
            "KPI": "KPI 7",
            "Indicator": "Emission Intensity",
            "Actual": round(ev.emission_intensity_kg_per_teu_km, 4),
            "Target": f"<= {t.max_emission_intensity_kg_per_teu_km:.3f}",
            "Difference from Target": f"{ev.emission_intensity_kg_per_teu_km - t.max_emission_intensity_kg_per_teu_km:+.4f}",
            "Unit": "kg CO₂/TEU-km",
            "Status": "Achieved" if ev.kpi_pass["KPI_7_emission_intensity"] else "Violated",
        },
        {
            "KPI": "KPI 8",
            "Indicator": "Port Call Frequency & Transit Compliance",
            "Actual": int(ev.total_kpi8_violations),
            "Target": f"0 violations (<= {t.max_one_way_transit_days:.1f}d)",
            "Difference from Target": f"{ev.total_kpi8_violations:+d}",
            "Unit": "violations",
            "Status": "Achieved" if ev.kpi_pass["KPI_8_compliance"] else "Violated",
        },
    ]
    return rows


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
        ws.column_dimensions[col_ltr].width = min(max(max_len + 3, 12), 46)


def export_solution_and_sensitivity_excel_bytes(
    dataset: KPNBDataset,
    selected_record: ConfigurationRecord,
    *,
    ranking_position: Optional[int] = None,
    ranking_objective: Optional[ObjectiveMode] = None,
    comparison_evals: Optional[dict[str, NetworkEvaluation]] = None,
    sensitivity_outcomes: Optional[list[ScenarioComparisonOutcome]] = None,
) -> bytes:
    """
    Build a comprehensive, organized Excel workbook covering:
      1. Selected_Configuration
      2. Eight_KPI_Scorecard
      3. Route_Configuration
      4. Fleet_Allocation
      5. Cargo_Allocation
      6. Financial_Breakdown
      7. Operational_Environmental
      8. Configuration_Comparison (if provided)
      9. Sensitivity_Scenario_Comparison (if provided)
    """
    ev = selected_record.evaluation
    buf = BytesIO()

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # 1. Selected Configuration Summary
        obj_lbl = (
            str(OBJECTIVE_METADATA[ranking_objective]["label"])
            if ranking_objective is not None
            else (selected_record.generated_for_objective or "Manual / Reference")
        )
        pd.DataFrame(
            [
                {"Field": "Configuration ID", "Value": selected_record.config_id},
                {"Field": "Label", "Value": selected_record.label},
                {"Field": "Source", "Value": selected_record.source.title()},
                {"Field": "Ranking Position", "Value": f"#{ranking_position}" if ranking_position else "Not ranked in current search"},
                {"Field": "Ranking Objective", "Value": obj_lbl},
                {"Field": "Dataset Name", "Value": selected_record.dataset_name},
                {"Field": "Dataset Version", "Value": f"v{selected_record.dataset_version}"},
                {"Field": "Dataset Hash", "Value": selected_record.dataset_hash},
                {"Field": "Scenario", "Value": selected_record.scenario_name},
                {"Field": "Operational Feasibility", "Value": "Feasible" if ev.all_operational_constraints_pass else "Infeasible"},
                {"Field": "KPI Compliance Status", "Value": selected_record.feasibility_category},
                {"Field": "Solver Status", "Value": selected_record.solver_status},
                {"Field": "Operating Signature", "Value": selected_record.signature},
                {"Field": "Exported At (UTC)", "Value": utc_now_iso()},
            ]
        ).to_excel(writer, sheet_name="Selected_Configuration", index=False)

        # 2. Eight KPI Scorecard
        pd.DataFrame(build_eight_kpi_scorecard_rows(dataset, ev)).to_excel(
            writer, sheet_name="Eight_KPI_Scorecard", index=False
        )

        # 3. Route Configuration
        r_rows = []
        for m in sorted(ev.active_modes, key=lambda x: x.route_code):
            ra = ev.fleet.route_vessel_allocation.get(m.route_code, {})
            r_rows.append(
                {
                    "Route": m.route_code,
                    "Route Sequence": " – ".join(dataset.routes[m.route_code].outbound_sequence),
                    "Vessel": m.vessel_type,
                    "Speed (kn)": m.speed_kn,
                    "Frequency (/wk)": m.frequency_per_week,
                    "Required Vessels": m.vessels_required,
                    "Owned Assigned": ra.get("owned", 0),
                    "Chartered Assigned": ra.get("chartered", 0),
                    "Round-Trip Duration (days)": round(m.round_trip_days, 2),
                    "One-Way Transit Time (days)": round(m.one_way_transit_days, 2),
                    "Annual Fuel (ton)": round(m.annual_fuel_ton, 1),
                    "Annual CO2 (ton)": round(m.annual_co2_ton, 1),
                }
            )
        pd.DataFrame(r_rows).to_excel(writer, sheet_name="Route_Configuration", index=False)

        # 4. Fleet Allocation
        f_rows = []
        for k, fb in sorted(ev.fleet.by_type.items()):
            own_util = (100.0 * fb.owned_used / fb.owned_available) if fb.owned_available > 0 else 0.0
            f_rows.append(
                {
                    "Vessel Type": k,
                    "Owned Available": fb.owned_available,
                    "Owned in Operation": fb.owned_used,
                    "Chartered Vessels": fb.chartered,
                    "Max Charter": fb.max_charter,
                    "Owned in Lay-Up": fb.layup,
                    "Total Operating": fb.required,
                    "Owned Fleet Utilization (%)": round(own_util, 1),
                    "Daily Fleet Cost (Rp M/day)": round(fb.daily_cost_idr_m, 2),
                    "Annual Fleet Cost (Rp B/yr)": round(fb.annual_cost_idr_m / 1000.0, 3),
                }
            )
        pd.DataFrame(f_rows).to_excel(writer, sheet_name="Fleet_Allocation", index=False)

        # 5. Cargo Allocation
        od_dem = dataset.get_scenario_demand(selected_record.scenario_name)
        ts_map = selected_record.diagnostics.get("transshipment_by_od_port", {})
        c_rows = []
        for o, d in dataset.od_pairs:
            dem = float(od_dem.get((o, d), 0.0))
            shp = float(ev.od_shipped.get((o, d), 0.0))
            c_rows.append(
                {
                    "Origin": o,
                    "Destination": d,
                    "Weekly Demand (TEU/wk)": round(dem, 2),
                    "Weekly Transported (TEU/wk)": round(shp, 2),
                    "Unserved Demand (TEU/wk)": round(max(0.0, dem - shp), 2),
                    "Fulfillment (%)": round(100.0 * shp / dem, 2) if dem > 0 else 100.0,
                    "Tariff (Rp M/TEU)": dataset.tariff_idr_m.get((o, d), 0.0),
                    "Annual Revenue (Rp M)": round(shp * dataset.tariff_idr_m.get((o, d), 0.0) * dataset.params.operating_weeks_per_year, 2),
                    "Transshipped at TSM": round(ts_map.get((o, d), {}).get("TSM", 0.0), 2),
                    "Transshipped at BNR": round(ts_map.get((o, d), {}).get("BNR", 0.0), 2),
                    "Transshipped at KRT": round(ts_map.get((o, d), {}).get("KRT", 0.0), 2),
                }
            )
        pd.DataFrame(c_rows).to_excel(writer, sheet_name="Cargo_Allocation", index=False)

        # 6. Financial Breakdown
        pd.DataFrame(
            [
                {"Line Item": "Annual Freight Revenue", "Amount (Rp M/yr)": round(ev.annual_revenue_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_revenue_idr_m / 1000.0, 3)},
                {"Line Item": "Annual Fleet Cost (Owned + Charter + Lay-up)", "Amount (Rp M/yr)": round(ev.annual_fleet_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_fleet_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Annual Fuel Cost", "Amount (Rp M/yr)": round(ev.annual_fuel_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_fuel_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Annual Port Call Cost", "Amount (Rp M/yr)": round(ev.annual_port_call_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_port_call_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Annual OD Cargo Handling Cost", "Amount (Rp M/yr)": round(ev.annual_od_handling_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_od_handling_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Annual Transshipment Handling & Surcharge", "Amount (Rp M/yr)": round(ev.annual_transshipment_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_transshipment_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Total Annual Operating Cost", "Amount (Rp M/yr)": round(ev.annual_total_cost_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_total_cost_idr_m / 1000.0, 3)},
                {"Line Item": "Annual Operating Contribution (Revenue - Cost)", "Amount (Rp M/yr)": round(ev.annual_contribution_idr_m, 2), "Amount (Rp B/yr)": round(ev.annual_contribution_idr_m / 1000.0, 3)},
                {"Line Item": "Operating Margin (%)", "Amount (Rp M/yr)": round(ev.operating_margin_pct, 3) if not math.isinf(ev.operating_margin_pct) else None, "Amount (Rp B/yr)": "%"},
                {"Line Item": "Cost per Transported TEU (Rp M/TEU)", "Amount (Rp M/yr)": round(ev.cost_per_teu_idr_m, 4), "Amount (Rp B/yr)": "Rp M/TEU"},
            ]
        ).to_excel(writer, sheet_name="Financial_Breakdown", index=False)

        # 7. Operational & Environmental Performance (Port-by-port)
        p_rows = []
        for pcode, pp in ev.port_performance.items():
            p_rows.append(
                {
                    "Port": pcode,
                    "3TP": "Yes" if pp.is_3tp else "No",
                    "Demand In+Out (TEU/wk)": round(pp.demand_in_teu_wk + pp.demand_out_teu_wk, 2),
                    "Served In+Out (TEU/wk)": round(pp.served_in_teu_wk + pp.served_out_teu_wk, 2),
                    "Fulfillment (%)": round(pp.fulfillment_pct, 2),
                    "Min Fulfillment (%)": pp.min_fulfillment_pct,
                    "Weekly Calls": pp.calls_per_week,
                    "Min Calls/wk": pp.min_calls_per_week,
                    "Transship Volume (TEU/wk)": round(pp.transship_teu_wk, 2),
                    "Transship Yard Cap (TEU/wk)": pp.transship_limit_teu_wk or 0,
                }
            )
        pd.DataFrame(p_rows).to_excel(writer, sheet_name="Operational_Environmental", index=False)

        # 8. Optional Configuration Comparison
        if comparison_evals:
            cmp_rows = []
            for lbl, cev in comparison_evals.items():
                cmp_rows.append(
                    {
                        "Configuration": lbl,
                        "Feasibility": cev.feasibility_category,
                        "Cost/TEU (Rp M)": round(cev.cost_per_teu_idr_m, 4),
                        "Annual Cost (Rp B)": round(cev.annual_total_cost_idr_m / 1000.0, 2),
                        "Annual Revenue (Rp B)": round(cev.annual_revenue_idr_m / 1000.0, 2),
                        "Operating Contribution (Rp B)": round(cev.annual_contribution_idr_m / 1000.0, 2),
                        "Operating Margin (%)": round(cev.operating_margin_pct, 2) if not math.isinf(cev.operating_margin_pct) else None,
                        "Total Slot Util (%)": round(cev.total_slot_util_pct, 2),
                        "Return Slot Util (%)": round(cev.return_slot_util_pct, 2),
                        "Demand Fulfillment (%)": round(cev.total_demand_fulfillment_pct, 2),
                        "Annual Fuel (t/yr)": round(cev.annual_fuel_ton, 1),
                        "Annual CO2 (t/yr)": round(cev.annual_co2_ton, 1),
                        "Emission Intensity (kg/TEU-km)": round(cev.emission_intensity_kg_per_teu_km, 4),
                        "KPI 8 Violations": cev.total_kpi8_violations,
                        "KPIs Passed": f"{sum(cev.kpi_pass.values())}/8",
                    }
                )
            pd.DataFrame(cmp_rows).to_excel(writer, sheet_name="Configuration_Comparison", index=False)

        # 9. Optional Sensitivity & Scenario Comparison
        if sensitivity_outcomes:
            s_rows = []
            for out in sensitivity_outcomes:
                fe = out.fixed_eval
                s_rows.append(
                    {
                        "Scenario": out.scenario.name,
                        "Analysis Mode": f"Mode A · Fixed Configuration ({out.selected_config_id})",
                        "Objective": str(OBJECTIVE_METADATA[out.objective_used]["label"]),
                        "Ops Feasible": "PASS" if out.fixed_ops_feasible else "FAIL",
                        "KPI Compliance": "8/8 PASS" if out.fixed_kpi_compliant else f"FAIL ({sum(fe.kpi_pass.values())}/8)",
                        "Financially Attractive": "Yes (Positive Contrib)" if out.fixed_financially_attractive else "No (Negative Contrib)",
                        "Cost/TEU (Rp M)": round(fe.cost_per_teu_idr_m, 4),
                        "Annual Cost (Rp B)": round(fe.annual_total_cost_idr_m / 1000.0, 2),
                        "Annual Revenue (Rp B)": round(fe.annual_revenue_idr_m / 1000.0, 2),
                        "Operating Contribution (Rp B)": round(fe.annual_contribution_idr_m / 1000.0, 2),
                        "Annual CO2 (t/yr)": round(fe.annual_co2_ton, 1),
                        "Total Util (%)": round(fe.total_slot_util_pct, 2),
                        "Violated KPIs": ", ".join(out.fixed_violated_kpis) or "None",
                    }
                )
                if out.reopt_eval is not None:
                    re = out.reopt_eval
                    re_viols = get_violated_kpi_labels(re)
                    s_rows.append(
                        {
                            "Scenario": out.scenario.name,
                            "Analysis Mode": f"Mode B · Re-Optimized ({out.reopt_record.config_id if out.reopt_record else 'MILP'})",
                            "Objective": str(OBJECTIVE_METADATA[out.objective_used]["label"]),
                            "Ops Feasible": "PASS" if re.all_operational_constraints_pass else "FAIL",
                            "KPI Compliance": "8/8 PASS" if re.all_kpis_pass else f"FAIL ({sum(re.kpi_pass.values())}/8)",
                            "Financially Attractive": "Yes (Positive Contrib)" if re.annual_contribution_idr_m >= -1e-6 else "No (Negative Contrib)",
                            "Cost/TEU (Rp M)": round(re.cost_per_teu_idr_m, 4),
                            "Annual Cost (Rp B)": round(re.annual_total_cost_idr_m / 1000.0, 2),
                            "Annual Revenue (Rp B)": round(re.annual_revenue_idr_m / 1000.0, 2),
                            "Operating Contribution (Rp B)": round(re.annual_contribution_idr_m / 1000.0, 2),
                            "Annual CO2 (t/yr)": round(re.annual_co2_ton, 1),
                            "Total Util (%)": round(re.total_slot_util_pct, 2),
                            "Violated KPIs": ", ".join(re_viols) or "None",
                        }
                    )
            pd.DataFrame(s_rows).to_excel(writer, sheet_name="Sensitivity_Scenario_Comparison", index=False)

        for ws in writer.book.worksheets:
            _style_sheet(ws)

    return buf.getvalue()
