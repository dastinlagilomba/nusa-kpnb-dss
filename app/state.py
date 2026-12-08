"""Shared Streamlit session state, dynamic dataset management, and versioned caching."""

from __future__ import annotations

import json
from typing import Optional

import streamlit as st

from kpnb import (
    CASEBOOK_DATASET_NAME,
    ConfigurationRecord,
    DatasetLibrary,
    FuelRateMode,
    KPNBDataset,
    ManualRouteConfig,
    NetworkEvaluation,
    ObjectiveMode,
    OptimizationConfig,
    ScenarioLibrary,
    SearchSummary,
    SimulationConfig,
    TopKOptimizationReport,
    compute_dataset_hash,
    dataset_from_dict,
    dataset_to_canonical_json,
    diff_datasets,
    load_dataset,
    make_configuration_record,
    reconstruct_baseline,
    run_configuration_search,
    solve_top_k_configurations,
)
from kpnb.dataset_manager import assert_valid_dataset


@st.cache_resource(show_spinner=False)
def get_reference_dataset() -> KPNBDataset:
    """Load immutable official LNC 2027 casebook dataset once per server process."""
    return load_dataset()


def get_dataset() -> KPNBDataset:
    """Return the current session's active KPNBDataset (defaults to official LNC 2027 casebook)."""
    if "active_dataset" in st.session_state and st.session_state.active_dataset is not None:
        return st.session_state.active_dataset
    return get_reference_dataset()


def get_active_dataset_hash() -> str:
    """Return the 16-char SHA-256 hash of the current session's active dataset."""
    if "active_dataset_hash" in st.session_state and st.session_state.active_dataset_hash:
        return st.session_state.active_dataset_hash
    return compute_dataset_hash(get_dataset())


def is_active_dataset_modified() -> bool:
    """True if the active dataset differs from the immutable official LNC 2027 casebook."""
    ref_hash = compute_dataset_hash(get_reference_dataset())
    return get_active_dataset_hash() != ref_hash


@st.cache_data(ttl=3600, max_entries=4, show_spinner=False)
def get_reference_baseline_evaluation(
    fuel_mode: str = FuelRateMode.POWER_LAW.value,
) -> NetworkEvaluation:
    """Official immutable LNC 2027 baseline evaluation (R1 L@14 f=1 + R7 M@12 f=1)."""
    ds = get_reference_dataset()
    mode = FuelRateMode(fuel_mode)
    return reconstruct_baseline(
        ds,
        SimulationConfig(
            fuel_rate_mode=mode,
            enforce_kpi_targets=False,
            enforce_service_standards=False,
        ),
    )


@st.cache_data(ttl=3600, max_entries=32, show_spinner=False)
def _eval_baseline_for_dataset_json(
    dataset_hash: str,
    dataset_json: str,
    fuel_mode: str,
) -> tuple[NetworkEvaluation, bool, str]:
    """
    Evaluate the official baseline configuration (R1 L@14 f=1, R7 M@12 f=1) against
    any active dataset. Returns (evaluation, evaluated_on_active, note).
    """
    _ = dataset_hash  # explicit cache discriminator
    ds = dataset_from_dict(json.loads(dataset_json))
    mode = FuelRateMode(fuel_mode)
    try:
        ev = reconstruct_baseline(
            ds,
            SimulationConfig(
                fuel_rate_mode=mode,
                enforce_kpi_targets=False,
                enforce_service_standards=False,
            ),
        )
        return ev, True, ""
    except ValueError as exc:
        # User modified route/vessel/speed rules so R1 L@14 or R7 M@12 is disallowed
        ref_ev = get_reference_baseline_evaluation(fuel_mode)
        return ref_ev, False, f"Original R1+R7 baseline unavailable under edited constraints ({exc}); showing official casebook reference."


def get_baseline_evaluation(fuel_mode: str = FuelRateMode.POWER_LAW.value) -> NetworkEvaluation:
    """Evaluate baseline R1+R7 on the active dataset (exact LNC 2027 parity when unmodified)."""
    if not is_active_dataset_modified():
        return get_reference_baseline_evaluation(fuel_mode)
    ds = get_dataset()
    ev, _, _ = _eval_baseline_for_dataset_json(
        dataset_hash=get_active_dataset_hash(),
        dataset_json=dataset_to_canonical_json(ds),
        fuel_mode=fuel_mode,
    )
    return ev


def get_baseline_evaluation_status(fuel_mode: str = FuelRateMode.POWER_LAW.value) -> tuple[NetworkEvaluation, bool, str]:
    """Return (baseline_evaluation, evaluated_on_active_dataset, note)."""
    if not is_active_dataset_modified():
        return get_reference_baseline_evaluation(fuel_mode), True, ""
    ds = get_dataset()
    return _eval_baseline_for_dataset_json(
        dataset_hash=get_active_dataset_hash(),
        dataset_json=dataset_to_canonical_json(ds),
        fuel_mode=fuel_mode,
    )


@st.cache_data(ttl=3600, max_entries=16, show_spinner=False)
def _run_cached_optimization_by_hash(
    dataset_hash: str,
    dataset_json: str,
    dataset_name: str,
    dataset_version: int,
    fuel_rate_mode: str,
    integer_cargo_flows: bool,
    mip_rel_gap: float,
    time_limit_sec: float,
    objective: str = ObjectiveMode.MIN_COST_PER_TEU.value,
    k: int = 2,
) -> TopKOptimizationReport:
    """
    Deterministic Top-K HiGHS MILP solve strictly keyed by active dataset_hash.
    Never returns stale results when any input parameter or KPI target changes.
    """
    _ = dataset_hash
    ds = dataset_from_dict(json.loads(dataset_json))
    sim_cfg = SimulationConfig(
        scenario_name="base",
        fuel_rate_mode=FuelRateMode(fuel_rate_mode),
        enforce_kpi_targets=True,
        enforce_service_standards=True,
    )
    opt_cfg = OptimizationConfig(
        objective=ObjectiveMode(objective),
        integer_cargo_flows=bool(integer_cargo_flows),
        mip_rel_gap=float(mip_rel_gap),
        time_limit_sec=float(time_limit_sec),
        threads=2,
    )
    return solve_top_k_configurations(
        ds,
        k=int(k),
        sim_cfg=sim_cfg,
        opt_cfg=opt_cfg,
        dataset_name=dataset_name,
        dataset_version=int(dataset_version),
    )


def run_cached_top2_optimization(
    fuel_rate_mode: str,
    integer_cargo_flows: bool,
    mip_rel_gap: float,
    time_limit_sec: float,
    objective: str = ObjectiveMode.MIN_COST_PER_TEU.value,
    k: int = 2,
) -> TopKOptimizationReport:
    """Run deterministic dataset-hash-keyed optimization on the current active dataset."""
    ds = get_dataset()
    ds_hash = get_active_dataset_hash()
    ds_name = st.session_state.get("active_dataset_name", CASEBOOK_DATASET_NAME)
    ds_ver = int(st.session_state.get("active_dataset_version", 1))
    return _run_cached_optimization_by_hash(
        dataset_hash=ds_hash,
        dataset_json=dataset_to_canonical_json(ds),
        dataset_name=ds_name,
        dataset_version=ds_ver,
        fuel_rate_mode=fuel_rate_mode,
        integer_cargo_flows=bool(integer_cargo_flows),
        mip_rel_gap=float(mip_rel_gap),
        time_limit_sec=float(time_limit_sec),
        objective=objective,
        k=int(k),
    )


@st.cache_data(ttl=7200, max_entries=16, show_spinner=False)
def _run_cached_configuration_search_by_hash(
    dataset_hash: str,
    dataset_json: str,
    dataset_name: str,
    dataset_version: int,
    objective: str,
    top_n: int,
    scenario_name: str,
    feasibility_scope: str,
    fuel_rate_mode: str,
    search_mode: str,
    mip_rel_gap: float,
    per_subproblem_time_limit_sec: float,
    total_time_budget_sec: float,
    integer_cargo_flows: bool,
) -> SearchSummary:
    """Dataset-hash-keyed deterministic Top-N Configuration Explorer search."""
    _ = dataset_hash
    ds = dataset_from_dict(json.loads(dataset_json))
    return run_configuration_search(
        dataset=ds,
        objective=ObjectiveMode(objective),
        top_n=int(top_n),
        scenario_name=scenario_name,
        feasibility_scope=feasibility_scope,
        fuel_rate_mode=FuelRateMode(fuel_rate_mode),
        search_mode=search_mode,
        mip_rel_gap=float(mip_rel_gap),
        per_subproblem_time_limit_sec=float(per_subproblem_time_limit_sec),
        total_time_budget_sec=float(total_time_budget_sec),
        integer_cargo_flows=bool(integer_cargo_flows),
        threads=2,
        dataset_name=dataset_name,
        dataset_version=int(dataset_version),
    )


def run_cached_configuration_search(
    objective: ObjectiveMode,
    *,
    top_n: int = 20,
    scenario_name: str = "base",
    feasibility_scope: str = "kpi_compliant_only",
    search_mode: str = "hybrid_bounded",
    mip_rel_gap: float = 0.005,
    per_subproblem_time_limit_sec: float = 5.0,
    total_time_budget_sec: float = 35.0,
    integer_cargo_flows: bool = False,
    bypass_cache: bool = False,
) -> SearchSummary:
    """Run Configuration Explorer search against the latest active dataset."""
    ds = get_dataset()
    ds_hash = get_active_dataset_hash()
    ds_name = st.session_state.get("active_dataset_name", CASEBOOK_DATASET_NAME)
    ds_ver = int(st.session_state.get("active_dataset_version", 1))
    fuel_mode = st.session_state.get("fuel_rate_mode", FuelRateMode.POWER_LAW.value)

    if bypass_cache:
        return run_configuration_search(
            dataset=ds,
            objective=objective,
            top_n=int(top_n),
            scenario_name=scenario_name,
            feasibility_scope=feasibility_scope,
            fuel_rate_mode=FuelRateMode(fuel_mode),
            search_mode=search_mode,
            mip_rel_gap=float(mip_rel_gap),
            per_subproblem_time_limit_sec=float(per_subproblem_time_limit_sec),
            total_time_budget_sec=float(total_time_budget_sec),
            integer_cargo_flows=bool(integer_cargo_flows),
            threads=2,
            dataset_name=ds_name,
            dataset_version=ds_ver,
        )

    return _run_cached_configuration_search_by_hash(
        dataset_hash=ds_hash,
        dataset_json=dataset_to_canonical_json(ds),
        dataset_name=ds_name,
        dataset_version=ds_ver,
        objective=objective.value,
        top_n=int(top_n),
        scenario_name=scenario_name,
        feasibility_scope=feasibility_scope,
        fuel_rate_mode=fuel_mode,
        search_mode=search_mode,
        mip_rel_gap=float(mip_rel_gap),
        per_subproblem_time_limit_sec=float(per_subproblem_time_limit_sec),
        total_time_budget_sec=float(total_time_budget_sec),
        integer_cargo_flows=bool(integer_cargo_flows),
    )


def default_manual_route_state(ds: KPNBDataset) -> dict[str, dict]:
    """Initialize manual simulator to the original KPNB baseline (R1 L@14 f=1, R7 M@12 f=1)."""
    state: dict[str, dict] = {}
    default_freq = ds.allowed_frequencies[0] if ds.allowed_frequencies else 1
    for rcode, rspec in ds.routes.items():
        if (
            rcode == "R1"
            and "L" in rspec.allowed_vessel_types
            and any(abs(o.speed_kn - 14.0) < 1e-9 for o in ds.vessels["L"].speed_options)
            and 1 in ds.allowed_frequencies
        ):
            state[rcode] = {"active": True, "vessel": "L", "speed": 14.0, "freq": 1}
        elif (
            rcode == "R7"
            and "M" in rspec.allowed_vessel_types
            and any(abs(o.speed_kn - 12.0) < 1e-9 for o in ds.vessels["M"].speed_options)
            and 1 in ds.allowed_frequencies
        ):
            state[rcode] = {"active": True, "vessel": "M", "speed": 12.0, "freq": 1}
        else:
            default_v = rspec.allowed_vessel_types[0]
            default_s = ds.vessels[default_v].speed_options[0].speed_kn
            state[rcode] = {"active": False, "vessel": default_v, "speed": default_s, "freq": default_freq}
    return state


def reconcile_manual_routes_with_dataset(ds: KPNBDataset) -> None:
    """Ensure manual route widgets remain valid after vessel, speed, or route edits."""
    cur = st.session_state.get("manual_routes")
    if not cur:
        st.session_state.manual_routes = default_manual_route_state(ds)
        return
    freqs = list(ds.allowed_frequencies) or [1]
    updated: dict[str, dict] = {}
    for rcode, rspec in ds.routes.items():
        row = dict(cur.get(rcode, {}))
        v = row.get("vessel")
        if v not in rspec.allowed_vessel_types:
            v = rspec.allowed_vessel_types[0]
        speeds = [o.speed_kn for o in ds.vessels[v].speed_options]
        spd = row.get("speed")
        if spd not in speeds:
            spd = speeds[0]
        frq = row.get("freq")
        if frq not in freqs:
            frq = freqs[0]
        updated[rcode] = {
            "active": bool(row.get("active", False)),
            "vessel": v,
            "speed": float(spd),
            "freq": int(frq),
        }
    st.session_state.manual_routes = updated


def init_session_state() -> None:
    """Initialize all persistent per-session keys without hardcoding any optimized outputs."""
    ref_ds = get_reference_dataset()
    ref_hash = compute_dataset_hash(ref_ds)

    if "dataset_library" not in st.session_state:
        st.session_state.dataset_library = DatasetLibrary(ref_ds)
    if "active_dataset" not in st.session_state:
        st.session_state.active_dataset = ref_ds
    if "active_dataset_name" not in st.session_state:
        st.session_state.active_dataset_name = CASEBOOK_DATASET_NAME
    if "active_dataset_version" not in st.session_state:
        st.session_state.active_dataset_version = 1
    if "active_dataset_hash" not in st.session_state:
        st.session_state.active_dataset_hash = ref_hash
    if "active_dataset_notes" not in st.session_state:
        st.session_state.active_dataset_notes = "Immutable official LNC 2027 reference dataset (STUDYCASE LNC 2027.md)."
    if "dataset_revision_counter" not in st.session_state:
        st.session_state.dataset_revision_counter = 0

    ds = st.session_state.active_dataset

    if "fuel_rate_mode" not in st.session_state:
        st.session_state.fuel_rate_mode = FuelRateMode.POWER_LAW.value
    if "opt_report" not in st.session_state:
        st.session_state.opt_report = None  # Never hardcoded; populated only when optimizer runs!
    if "optimization_history" not in st.session_state:
        st.session_state.optimization_history = []  # List[TopKOptimizationReport] with full provenance
    if "selected_alt_detail" not in st.session_state:
        st.session_state.selected_alt_detail = None

    # Configuration Explorer & persistent cross-page configuration selection
    if "explorer_search_summary" not in st.session_state:
        st.session_state.explorer_search_summary = None
    if "explorer_search_history" not in st.session_state:
        st.session_state.explorer_search_history = []
    if "explorer_objective" not in st.session_state:
        st.session_state.explorer_objective = ObjectiveMode.MIN_COST_PER_TEU.value
    if "explorer_top_n" not in st.session_state:
        st.session_state.explorer_top_n = 20
    if "explorer_scenario" not in st.session_state:
        st.session_state.explorer_scenario = "base"
    if "explorer_feasibility_scope" not in st.session_state:
        st.session_state.explorer_feasibility_scope = "kpi_compliant_only"
    if "selected_config_id" not in st.session_state:
        st.session_state.selected_config_id = None
    if "selected_config_record" not in st.session_state:
        st.session_state.selected_config_record = None
    if "saved_explorer_configs" not in st.session_state:
        st.session_state.saved_explorer_configs = {}  # config_id -> ConfigurationRecord
    if "scenario_library" not in st.session_state:
        st.session_state.scenario_library = ScenarioLibrary()
    if "last_sensitivity_outcome" not in st.session_state:
        st.session_state.last_sensitivity_outcome = None
    if "last_reopt_record" not in st.session_state:
        st.session_state.last_reopt_record = None
    if "sensitivity_batch_outcomes" not in st.session_state:
        st.session_state.sensitivity_batch_outcomes = []
    if "loaded_scenario_name" not in st.session_state:
        st.session_state.loaded_scenario_name = "Official · Base Demand (100%)"
    if "scenario_lab_revision" not in st.session_state:
        st.session_state.scenario_lab_revision = 0

    if "manual_routes" not in st.session_state:
        st.session_state.manual_routes = default_manual_route_state(ds)
    if "manual_fleet_mode" not in st.session_state:
        st.session_state.manual_fleet_mode = "Automatic (Owned-First)"
    if "manual_fleet_custom" not in st.session_state:
        st.session_state.manual_fleet_custom = {
            k: {"owned": v.owned_fleet_count, "chartered": 0}
            for k, v in ds.vessels.items()
        }
    if "manual_cargo_mode" not in st.session_state:
        st.session_state.manual_cargo_mode = "Automatic Optimal Cargo Flow (Min Cost/TEU)"
    if "manual_enforce_floors" not in st.session_state:
        st.session_state.manual_enforce_floors = False
    if "manual_od_overrides" not in st.session_state:
        st.session_state.manual_od_overrides = {
            f"{o}->{d}": float(q) for (o, d), q in ds.demand_base.items()
        }
    if "last_manual_sim" not in st.session_state:
        st.session_state.last_manual_sim = None
    if "last_manual_sim_dataset_hash" not in st.session_state:
        st.session_state.last_manual_sim_dataset_hash = None
    if "saved_manual_configs" not in st.session_state:
        st.session_state.saved_manual_configs = {}  # name -> NetworkEvaluation
    if "saved_manual_config_meta" not in st.session_state:
        st.session_state.saved_manual_config_meta = {}  # name -> dict(dataset_name, dataset_hash, dataset_version)
    if "scenario_results" not in st.session_state:
        st.session_state.scenario_results = []
    if "scenario_results_dataset_hash" not in st.session_state:
        st.session_state.scenario_results_dataset_hash = None
    if "demand_scenario_report" not in st.session_state:
        st.session_state.demand_scenario_report = None
    if "fuel_sensitivity_report" not in st.session_state:
        st.session_state.fuel_sensitivity_report = None
    if "return_cargo_report" not in st.session_state:
        st.session_state.return_cargo_report = None
    if "transit_time_report" not in st.session_state:
        st.session_state.transit_time_report = None


def apply_active_dataset(
    new_ds: KPNBDataset,
    *,
    name: Optional[str] = None,
    version: Optional[int] = None,
    notes: Optional[str] = None,
    bump_version: bool = True,
) -> str:
    """
    Validate and activate an updated dataset in this user's session.
    Does NOT silently overwrite or alter previously generated optimization/simulation outputs.
    Returns the new dataset hash.
    """
    assert_valid_dataset(new_ds)
    new_hash = compute_dataset_hash(new_ds)
    prev_hash = st.session_state.get("active_dataset_hash")
    ref_hash = compute_dataset_hash(get_reference_dataset())

    st.session_state.active_dataset = new_ds
    st.session_state.active_dataset_hash = new_hash
    st.session_state.dataset_revision_counter = int(st.session_state.get("dataset_revision_counter", 0)) + 1

    if name is not None:
        st.session_state.active_dataset_name = name
    elif new_hash != ref_hash and st.session_state.get("active_dataset_name") == CASEBOOK_DATASET_NAME:
        st.session_state.active_dataset_name = "Working Dataset (Modified)"

    if version is not None:
        st.session_state.active_dataset_version = int(version)
    elif bump_version and new_hash != prev_hash:
        st.session_state.active_dataset_version = int(st.session_state.get("active_dataset_version", 1)) + 1

    if notes is not None:
        st.session_state.active_dataset_notes = notes

    # Keep manual UI widgets compatible without mutating prior simulation/optimization records
    reconcile_manual_routes_with_dataset(new_ds)
    st.session_state.manual_od_overrides = {
        f"{o}->{d}": float(q) for (o, d), q in new_ds.demand_base.items()
    }
    return new_hash


def record_optimization_run(report: TopKOptimizationReport) -> None:
    """Store latest optimization report and append to immutable session run history."""
    st.session_state.opt_report = report
    if report.found_count >= 1:
        st.session_state.selected_alt_detail = 1
    history: list[TopKOptimizationReport] = list(st.session_state.get("optimization_history", []))
    history.insert(0, report)
    st.session_state.optimization_history = history[:25]


def register_explorer_search(summary: SearchSummary) -> None:
    """
    Store Configuration Explorer search summary & history.
    Does NOT silently overwrite an already-selected configuration (selected_config_record).
    """
    st.session_state.explorer_search_summary = summary
    st.session_state.explorer_objective = summary.objective.value
    hist: list[SearchSummary] = list(st.session_state.get("explorer_search_history", []))
    hist.insert(0, summary)
    st.session_state.explorer_search_history = hist[:20]

    # Mirror base-case KPI-compliant raw report into opt_report so Overview stays synchronized
    if summary.raw_report is not None and summary.found_count >= 1:
        record_optimization_run(summary.raw_report)


def select_configuration(record: ConfigurationRecord) -> None:
    """Explicitly select a configuration and persist it across pages & objective changes."""
    st.session_state.selected_config_id = record.config_id
    st.session_state.selected_config_record = record


def save_configuration_record(record: ConfigurationRecord, custom_label: Optional[str] = None) -> None:
    """Bookmark a configuration in the Explorer and mirror it for side-by-side comparison."""
    key = custom_label.strip() if custom_label and custom_label.strip() else record.config_id
    st.session_state.saved_explorer_configs[key] = record
    st.session_state.saved_manual_configs[key] = record.evaluation
    st.session_state.saved_manual_config_meta[key] = {
        "dataset_name": record.dataset_name,
        "dataset_version": record.dataset_version,
        "dataset_hash": record.dataset_hash,
    }


def get_explorer_candidate_pool() -> list[ConfigurationRecord]:
    """
    Return deduplicated candidate pool combining latest Configuration Explorer search results,
    saved configurations, latest manual simulation, and active baseline (for 'All Results' filtering).
    """
    by_sig: dict[str, ConfigurationRecord] = {}
    summary: Optional[SearchSummary] = st.session_state.get("explorer_search_summary")
    if summary is not None:
        for rec in summary.records:
            by_sig[rec.signature] = rec

    # Include saved explorer configs not already in the current search list
    for rec in st.session_state.get("saved_explorer_configs", {}).values():
        if rec.signature not in by_sig:
            by_sig[rec.signature] = rec

    # Include latest manual simulation if present (diagnostic visibility under All Results / Ops Feasible)
    man = st.session_state.get("last_manual_sim")
    if man is not None:
        m_rec = make_configuration_record(
            man.evaluation,
            source="manual",
            dataset_name=st.session_state.active_dataset_name,
            dataset_version=st.session_state.active_dataset_version,
            dataset_hash=st.session_state.get("last_manual_sim_dataset_hash") or get_active_dataset_hash(),
            scenario_name="base",
            label="Manual Simulation (Latest)",
            solver_status="Manual Simulation",
        )
        if m_rec.signature not in by_sig:
            by_sig[m_rec.signature] = m_rec

    return list(by_sig.values())


def reset_to_casebook_baseline(clear_results: bool = False) -> None:
    """
    Restore every dataset parameter and KPI target to the original LNC 2027 casebook baseline.
    Preserves saved user datasets in DatasetLibrary and does not alter prior history unless requested.
    """
    ref_ds = get_reference_dataset()
    apply_active_dataset(
        ref_ds,
        name=CASEBOOK_DATASET_NAME,
        version=1,
        notes="Immutable official LNC 2027 reference dataset (STUDYCASE LNC 2027.md).",
        bump_version=False,
    )
    st.session_state.fuel_rate_mode = FuelRateMode.POWER_LAW.value
    st.session_state.manual_routes = default_manual_route_state(ref_ds)
    st.session_state.manual_fleet_mode = "Automatic (Owned-First)"
    st.session_state.manual_fleet_custom = {
        "S": {"owned": 0, "chartered": 0},
        "M": {"owned": 3, "chartered": 1},
        "L": {"owned": 2, "chartered": 2},
    }
    st.session_state.manual_cargo_mode = "Automatic Optimal Cargo Flow (Min Cost/TEU)"
    st.session_state.manual_enforce_floors = False

    if clear_results:
        st.session_state.last_manual_sim = None
        st.session_state.last_manual_sim_dataset_hash = None
        st.session_state.saved_manual_configs = {}
        st.session_state.saved_manual_config_meta = {}
        st.session_state.scenario_results = []
        st.session_state.scenario_results_dataset_hash = None
        st.session_state.demand_scenario_report = None
        st.session_state.fuel_sensitivity_report = None
        st.session_state.return_cargo_report = None
        st.session_state.transit_time_report = None
        st.session_state.opt_report = None
        st.session_state.optimization_history = []
        st.session_state.selected_alt_detail = None
        st.session_state.explorer_search_summary = None
        st.session_state.explorer_search_history = []
        st.session_state.selected_config_id = None
        st.session_state.selected_config_record = None
        st.session_state.saved_explorer_configs = {}
        st.session_state.last_sensitivity_outcome = None
        st.session_state.last_reopt_record = None
        st.session_state.sensitivity_batch_outcomes = []


def get_active_selected_record() -> tuple[ConfigurationRecord, bool]:
    """
    Return (ConfigurationRecord, is_explicitly_selected).
    Uses selected_config_record if explicitly selected by user; otherwise falls back cleanly
    to Rank #1 of the latest Configuration Explorer search, or the Active Baseline (R1 + R7).
    """
    sel = st.session_state.get("selected_config_record")
    if sel is not None:
        return sel, True

    summary = st.session_state.get("explorer_search_summary")
    if summary is not None and summary.found_count >= 1:
        return summary.records[0], False

    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)
    base_rec = make_configuration_record(
        base_ev,
        source="baseline",
        dataset_name=st.session_state.active_dataset_name,
        dataset_version=st.session_state.active_dataset_version,
        dataset_hash=get_active_dataset_hash(),
        scenario_name="base",
        label="Baseline (R1 + R7)",
        solver_status="Official Baseline Reference",
    )
    return base_rec, False


def reset_to_original_case() -> None:
    """Full reset: restore casebook baseline and clear transient session simulation/optimization runs."""
    reset_to_casebook_baseline(clear_results=True)


def load_modes_into_manual_state(ds: KPNBDataset, modes) -> None:
    """Populate manual controls with a selected configuration's routes (explicit user action only)."""
    active_map = {m.route_code: m for m in modes}
    new_state: dict[str, dict] = {}
    default_freq = ds.allowed_frequencies[0] if ds.allowed_frequencies else 1
    for rcode, rspec in ds.routes.items():
        if rcode in active_map:
            m = active_map[rcode]
            new_state[rcode] = {
                "active": True,
                "vessel": m.vessel_type,
                "speed": m.speed_kn,
                "freq": m.frequency_per_week,
            }
        else:
            dv = rspec.allowed_vessel_types[0]
            ds_spd = ds.vessels[dv].speed_options[0].speed_kn
            new_state[rcode] = {"active": False, "vessel": dv, "speed": ds_spd, "freq": default_freq}
    st.session_state.manual_routes = new_state


def get_available_evaluations() -> dict[str, NetworkEvaluation]:
    """Return ordered dictionary of all currently evaluated configurations across the DSS."""
    evals: dict[str, NetworkEvaluation] = {
        "Baseline (R1 + R7)": get_baseline_evaluation(st.session_state.fuel_rate_mode)
    }
    sel_rec: Optional[ConfigurationRecord] = st.session_state.get("selected_config_record")
    if sel_rec is not None:
        evals[f"Selected: {sel_rec.config_id}"] = sel_rec.evaluation

    summary: Optional[SearchSummary] = st.session_state.get("explorer_search_summary")
    if summary is not None and summary.found_count >= 1:
        for idx, rec in enumerate(summary.records[:5], start=1):
            lbl = f"Rank #{idx}: {rec.config_id}"
            if lbl not in evals:
                evals[lbl] = rec.evaluation
    else:
        rep = st.session_state.opt_report
        if rep is not None:
            for sol in rep.solutions:
                if sol.evaluation is not None:
                    lbl = (
                        "Alternative 1 (Lowest Cost/TEU)"
                        if sol.rank == 1
                        else f"Alternative {sol.rank} (Distinct)"
                    )
                    evals[lbl] = sol.evaluation

    if st.session_state.last_manual_sim is not None:
        evals["Manual Simulation (Latest)"] = st.session_state.last_manual_sim.evaluation
    for name, ev in st.session_state.saved_manual_configs.items():
        evals[f"Saved: {name}"] = ev
    return evals


def manual_state_to_route_configs() -> list[ManualRouteConfig]:
    """Convert current manual_routes session dictionary into ManualRouteConfig list."""
    out: list[ManualRouteConfig] = []
    for rcode in sorted(st.session_state.manual_routes.keys()):
        cfg = st.session_state.manual_routes[rcode]
        if cfg["active"]:
            out.append(
                ManualRouteConfig(
                    route_code=rcode,
                    vessel_type=cfg["vessel"],
                    speed_kn=float(cfg["speed"]),
                    frequency_per_week=int(cfg["freq"]),
                )
            )
    return out


def navigate_to(page_name: str) -> None:
    """Schedule a clean top-level navigation switch executed before sidebar radio renders."""
    st.session_state["_pending_nav_page"] = page_name
    st.rerun()


def render_active_dataset_status_banner(show_stale_check: bool = True) -> None:
    """Show a concise notice only when custom data is active or stored results need refreshing."""
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    ds_name = st.session_state.get("active_dataset_name", CASEBOOK_DATASET_NAME)
    ds_hash = get_active_dataset_hash()
    modified = is_active_dataset_modified()

    if modified:
        n_changes = len(diff_datasets(ref_ds, ds))
        st.info(
            f"Using custom dataset **{ds_name}** ({n_changes} change(s) from LNC 2027 default · "
            f"Weekly Demand: {sum(ds.demand_base.values()):,} TEU · Fuel Price: Rp {ds.params.fuel_price_idr_m_per_ton:.2f} M/ton)."
        )

    if show_stale_check:
        exp_sum = st.session_state.get("explorer_search_summary")
        if exp_sum is not None and exp_sum.dataset_hash != ds_hash:
            st.warning(
                "Your input data has changed since the last plan search. "
                "Re-run **Generate Configurations** to update results for your current inputs."
            )
        elif st.session_state.opt_report is not None:
            prov = getattr(st.session_state.opt_report, "provenance", None)
            if prov is not None and prov.dataset_hash != ds_hash:
                st.warning(
                    "Your input data has changed since the last optimization. "
                    "Re-run **Generate Configurations** to update results for your current inputs."
                )
