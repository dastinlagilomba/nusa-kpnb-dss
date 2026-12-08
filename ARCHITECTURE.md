# KPNB Shipping Network Decision Support System — System Architecture & Handover Context

> **Purpose of this document:** Standalone architectural context for engineers, designers, or AI agents continuing work on the **KPNB | Shipping Network Decision Support System (LNC 2027)**.

---

## 1. Product Overview & Business Context

The application is an interactive maritime network planning **Decision Support System (DSS)** built for **Konsorsium Pelayaran Nusantara Bahari (KPNB)** based on the official **LNC 2027** casebook (`STUDYCASE LNC 2027.md`).

- **Network scope:** 9 Indonesian ports (`TKU, TSM, BNR, PGD, LSJ, TRB, KRT, TMT, SRD`), 30 origin–destination (OD) cargo pairs (`828 TEU/wk` base demand), 3 transshipment hubs (`TSM, BNR, KRT`), 8 candidate pendulum routes (`R1`–`R8`), and 3 container vessel classes (`S = 200 TEU`, `M = 400 TEU`, `L = 700 TEU`).
- **Official Baseline Reference:** `R1` (Type `L`, `14 kn`, `1x/wk`) + `R7` (Type `M`, `12 kn`, `1x/wk`) — **Cost/TEU Rp 14.31 M**, **Annual Cost Rp 531.4 B**, **Operating Contribution Rp -109.9 B**, **CO₂ 56,264 t/yr** (fails 7 of 8 KPIs).
- **Mandatory 8 KPIs (Tabel C.1):**
  1. Cost per transported TEU `≤ Rp 12.20 M/TEU`
  2. Annual operating cost `≤ Rp 489.0 B/yr`
  3. Total slot utilization `≥ 45.0%`
  4. Return (westbound) slot utilization `≥ 25.0%`
  5. Demand fulfillment `≥ 95%` overall, `≥ 95%` for priority 3TP ports (`PGD, LSJ, TRB, TMT, SRD`), `≥ 85%` for other ports
  6. Annual CO₂ emissions `≤ 45,000 t/yr`
  7. Emission intensity `≤ 0.450 kg CO₂/TEU-km`
  8. Service compliance: `0` violations on minimum weekly port calls and `≤ 14.5 days` one-way transit time
- **Target audience:** Dual audience — operational planners (full mathematical depth, editable parameters, multi-objective MILP, Excel workbooks) and competition judges / executives (minimalist SaaS UI, plain business English, instant #1 recommendation on load, zero exposed solver jargon).

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph UI["Frontend Layer — Streamlit Minimalist SaaS (app/)"]
        MAIN["app/main.py\n5-Section Sidebar & Routing"]
        V1["Overview\n(Auto #1 Plan + Map)"]
        V2["Configuration Explorer\n(Ranked Plans + Optional Manual Sim)"]
        V3["Solution Detail\n(4 Core Tabs + 9-Port Schematic Map)"]
        V4["Sensitivity Analysis\n(What-If Lab + 4 Casebook Stress Tests)"]
        V5["Input Data\n(9 Editable Tabs + Casebook Reference)"]
        COMP["app/components/\ncharts.py · kpi_cards.py · formatting.py"]
    end

    subgraph STATE["Session State & Deterministic Caching (app/state.py)"]
        SS["Per-User st.session_state\n(Strict Multi-User Isolation)"]
        CACHE["@st.cache_data Keyed by\nDataset SHA-256 Hash"]
        NAV["Programmatic Navigation\n(_pending_nav_page)"]
    end

    subgraph ENGINE["Operations Research & Calculation Engine (src/kpnb/)"]
        DM["Dataset Governance\ndataset_manager.py · data_loader.py"]
        MATH["Appendix 2 Exact Math Engine\nroute_generator · vessel_calculator\ncost_calculator · emissions_calculator\nkpi_calculator · baseline"]
        OPT["Exact HiGHS MILP & Dinkelbach\noptimizer/milp_model.py\noptimizer/dinkelbach.py\ncargo_allocation.py"]
        EXP["Top-N Multi-Criteria Explorer\nconfiguration_explorer.py"]
        SENS["Sensitivity & Scenario Engine\nscenario_manager.py · scenario_analysis.py"]
        XLS["Multi-Sheet Excel Exporters\nexcel_exporter.py · scenario_manager.py"]
    end

    subgraph DATA["Immutable Casebook Baseline (data/)"]
        JSON["data/kpnb_dataset.json"]
        CSV["data/tables/*.csv"]
    end

    MAIN --> V1 & V2 & V3 & V4 & V5
    V1 & V2 & V3 & V4 & V5 --> COMP
    V1 & V2 & V3 & V4 & V5 --> STATE
    STATE --> DM & EXP & SENS & XLS
    EXP --> OPT & MATH
    SENS --> OPT & MATH
    OPT --> MATH
    DM --> JSON
```

---

## 3. Repository & File Map

### Active Frontend (`app/`)
| Path | Responsibility |
| --- | --- |
| `app/main.py` | Streamlit entry point (`sys.path` auto-bootstrapping without requiring `PYTHONPATH`), 5-section sidebar navigation (`Overview`, `Configuration Explorer`, `Solution Detail`, `Sensitivity Analysis`, `Input Data`), programmatic page switch handling, minimal 2-row status card, and `Reset to Casebook Baseline`. |
| `app/state.py` | Per-session `st.session_state` initialization (strict multi-user isolation), immutable reference dataset loader (`@st.cache_resource`), SHA-256 hash-keyed optimization caching (`@st.cache_data`), active configuration selection (`get_active_selected_record`), programmatic navigation (`navigate_to`), and conditional custom-data status notice. |
| `app/views/overview.py` | Executive homepage. Dynamically computes & caches the #1 recommended LNC 2027 plan on initial visit, displays Business Goal switcher, 5 headline KPIs vs baseline, plain-English executive takeaway, Active Routes table, compact 9-port schematic map preview, and direct navigation buttons. Strictly hides stale results if goal or dataset changes. |
| `app/views/config_explorer.py` | 2-tab view: **Ranked Plans** (business goal selector, Top-N generator, plain-English #1 Winner box, clean ranking table, side-by-side comparison expander, Excel export; solver settings tucked in collapsed *Advanced Options*) and **Manual Simulator (Optional)** (embeds `manual_sim.py`). |
| `app/views/solution_detail.py` | 4-tab plan deep-dive: **1. Overview & Map** (interactive 9-port schematic map with route inspector & direction filter + comparison expander), **2. Routes & Fleet**, **3. Financials & Cargo** (cost breakdown + hub transshipment + collapsible 30-pair OD table), **4. KPI Scorecard (8 Targets)** (color-coded scorecard + operational/environmental summary + expandable port/leg charts). |
| `app/views/scenarios.py` | 2-tab stress-testing suite: **1. What-If Lab (Before vs After)** with two-mode toggle (`Fixed Configuration` vs `Re-optimization`), 4 primary sliders + expandable advanced levers, 3 plain status tiles (*Still Operable?*, *Passes All 8 KPIs?*, *Still Profitable?*), Before-vs-After table/chart, and Scenario Library CRUD expander; **2. 4 Key Casebook Stress Tests** (`Demand Swings 85/100/115%`, `Fuel Price Break-Even`, `Return Cargo +50%`, `Tighter Transit Limits 14.5→11d` + 6-preset sweep). |
| `app/views/input_data.py` | Bottom sidebar page for editing all dataset categories across 9 tabs (`Demand`, `Ports`, `Fleet`, `Vessels`, `Financial`, `Environmental`, `Constraints`, `KPI Targets`, `Reference & Assumptions`), with validation, Save/Load/Delete library, Reset to Casebook Baseline, and 10-sheet Excel export/import. |
| `app/views/manual_sim.py` | Interactive manual route/vessel/speed/frequency/cargo simulator; rendered inside `Configuration Explorer`'s optional second tab (`embedded=True`). |
| `app/components/kpi_cards.py` | Minimalist Professional SaaS CSS (`#FFFFFF` / `#F8FAFC` surfaces, Deep Navy `#0F2942`, Muted Teal `#0D7A72`), hairline headers, context tiles, 5-metric executive strip, KPI cards, and 3-tier diagnostic component. |
| `app/components/formatting.py` | Unified Indonesian Rupiah (`fmt_rp_m`, `fmt_rp_b`, `fmt_rp_per_teu`) and maritime KPI (`fmt_pct`, `fmt_co2`, `fmt_ei`) formatters. |
| `app/components/charts.py` | Plotly visualizations including Classical MDS distance-derived 9-port schematic network map (`compute_distance_mds_coords`, `build_network_map` with `compact` mode), cost breakdown, port performance, leg utilization, and sensitivity charts. |

> *Note:* Legacy view modules (`auto_optimize.py`, `comparison.py`, `data_assumptions.py`, `network_viz.py`) remain untouched on disk for backward import safety, while active navigation routes exclusively through the 5 streamlined views above.

### Core Engine (`src/kpnb/`)
| Path | Responsibility |
| --- | --- |
| `src/kpnb/config.py` | Core enums (`FuelRateMode`, `ObjectiveMode` — all 10 objectives, `OBJECTIVE_METADATA`), `SimulationConfig`, and `OptimizationConfig`. |
| `src/kpnb/data_loader.py` | Immutable dataclasses (`KPNBDataset`, `PortSpec`, `VesselSpec`, `RouteSpec`, `FinancialEnvParams`, `KPITargets`, `DemandScenarioMultipliers`) and loader for `data/kpnb_dataset.json`. |
| `src/kpnb/dataset_manager.py` | `DatasetLibrary` (protects immutable LNC 2027 Casebook), `validate_dataset`, `compute_dataset_hash` (10-decimal float normalization for exact Excel round-trip stability), `diff_datasets`, `OptimizationProvenance`, and 10-sheet Excel export/import. |
| `src/kpnb/route_generator.py` | Generates all feasible `(route, vessel_type, speed, frequency)` operating modes enforcing dynamic vessel restrictions (e.g., `TRB` depth limit) and transit constraints. |
| `src/kpnb/vessel_calculator.py` | Exact Appendix 2 round-trip time, one-way transit time, required vessels (`ceil`), sea/port fuel rates (`power_law` cubic + `table_d5`), and owned-first/charter/lay-up fleet allocation. |
| `src/kpnb/cost_calculator.py` | Exact 365-day fleet cost + 52-week fuel, port call, OD handling, and transshipment costs, plus revenue and operating contribution (`Revenue − Cost`). |
| `src/kpnb/emissions_calculator.py` | Annual CO₂ (`3.114 t/t HFO`), annual direct TEU-km (`1.852 km/nm`), and emission intensity (`kg CO₂/TEU-km`). |
| `src/kpnb/kpi_calculator.py` | Single shared `evaluate_network_solution()` producing `NetworkEvaluation` with `operating_margin_pct`, 3-tier `feasibility_category`, port/leg metrics, and `FeasibilityDiagnostics`. |
| `src/kpnb/baseline.py` | Reconstructs the official LNC 2027 baseline (`R1 L@14 f=1 + R7 M@12 f=1`). |
| `src/kpnb/optimizer/milp_model.py` | Exact HiGHS MILP (`scipy.optimize.milp`) with route-mode binaries, multi-commodity OD/transshipment flow conservation, fleet integers, 8 KPI constraints, 6 exact linear accounting variables, no-good cuts, and route-set diversity cuts. |
| `src/kpnb/optimizer/dinkelbach.py` | Unified exact solver supporting all 5 linear MILP objectives and all 5 fractional objectives via generalized `min`/`max` Dinkelbach iteration with warm-start `λ` propagation. |
| `src/kpnb/cargo_allocation.py` | Fixed-network cargo allocation LP supporting all 10 objectives and automatic fulfillment-floor fallback diagnostics. |
| `src/kpnb/configuration_explorer.py` | `ConfigurationRecord` (with `objective_value()` and `kpi_compliant`), `SearchSummary`, canonical operating signature deduplication (`compute_configuration_signature`), `run_configuration_search` (`hybrid_bounded` fast Top-N and `exact_milp`), `filter_and_rank_records`, and 5-sheet ranking Excel export. |
| `src/kpnb/manual_simulator.py` | Evaluates arbitrary user-defined routes, fleet overrides, and manual/automatic cargo allocations via the exact same `evaluate_network_solution()` engine. |
| `src/kpnb/scenario_manager.py` | `ScenarioLibrary` (8 protected official LNC 2027 presets + user CRUD), `evaluate_scenario_fixed_and_reopt` (Mode A Fixed vs Mode B Re-Opt), `build_eight_kpi_scorecard_rows`, and 9-sheet `export_solution_and_sensitivity_excel_bytes`. |
| `src/kpnb/scenario_analysis.py` | Official competition deep-dive sweeps: Demand (`85/100/115%`), Fuel Price Break-Even binary search, Return Cargo (`+50%`), and Transit Limits (`14.5→13→12→11d`). |
| `src/kpnb/excel_exporter.py` | Multi-worksheet executive & multi-sweep Excel workbook generator. |

### Configuration & Data
- `.streamlit/config.toml`: Minimalist Professional SaaS theme (`primaryColor = "#0F2942"`, `backgroundColor = "#FFFFFF"`, `secondaryBackgroundColor = "#F8FAFC"`, `textColor = "#0F172A"`), `headless = true`, `maxUploadSize = 10`.
- `data/kpnb_dataset.json` & `data/tables/*.csv`: Canonical immutable LNC 2027 dataset extracted from `STUDYCASE LNC 2027.md`.

---

## 4. Optimization & Calculation Design Details

### 10 Supported Ranking Objectives (`ObjectiveMode`)
| Category | Objective | Mathematical Definition | Solver Formulation |
| --- | --- | --- | --- |
| Cost | `MIN_COST_PER_TEU` | `Annual Operating Cost / Annual Shipped TEU` | Exact Dinkelbach Fractional MILP (min) |
| Cost | `MIN_TOTAL_COST` | `Annual Operating Cost (Rp B/yr)` | Exact Linear MILP (min) |
| Financial | `MAX_CONTRIBUTION` | `Annual Revenue − Annual Operating Cost` | Exact Linear MILP (max) |
| Financial | `MAX_REVENUE` | `Annual Freight Revenue (Rp B/yr)` | Exact Linear MILP (max) |
| Financial | `MAX_OPERATING_MARGIN` | `(Revenue − Cost) / Revenue` | Exact Dinkelbach Fractional MILP (max) |
| Operational | `MAX_TOTAL_SLOT_UTIL` | `Σ(load × nm) / Σ(capacity × nm)` | Exact Dinkelbach Fractional MILP (max) |
| Operational | `MAX_RETURN_SLOT_UTIL` | `Σ(return load × nm) / Σ(return cap × nm)` | Exact Dinkelbach Fractional MILP (max) |
| Operational | `MAX_DEMAND_FULFILLMENT` | `Total Shipped TEU / Total Demand TEU` | Exact Linear MILP (max) |
| Environmental | `MIN_CO2_EMISSIONS` | `Annual CO₂ Emissions (ton/yr)` | Exact Linear MILP (min) |
| Environmental | `MIN_EMISSION_INTENSITY` | `Annual CO₂ (kg) / Annual Direct TEU-km` | Exact Dinkelbach Fractional MILP (min) |

### Distinct Configuration Guarantee
- Configurations are deduplicated strictly by `compute_configuration_signature()` (active routes, vessel types, speeds, weekly frequencies, and owned/chartered/lay-up fleet counts). Cargo-only reallocations are never counted as distinct configurations.
- `hybrid_bounded` search generates exact HiGHS MILP seeds (including route-family diversity cuts) and expands local neighbors with exact objective-specific cargo LP (~15–20s for Top-20), while `exact_milp` runs pure iterative no-good-cut MILP. Completeness is always tracked transparently in `SearchSummary`.

### Distance-Derived Schematic Route Map
- `compute_distance_mds_coords(dataset)` computes 2D schematic port positions via Classical MDS (`B = -0.5 · J · D² · J`) strictly from the active `9×9` sea-distance matrix (`Tabel D.2`), achieving **RMSE = 1.0 nm** (`99.8%` variance explained) with **zero invented geographic coordinates**.

---

## 5. Verified LNC 2027 Mathematical Reference Benchmarks

Any future refactoring **must preserve** these exact verified outputs on the default LNC 2027 dataset:

| Benchmark | Key Verified Metrics |
| --- | --- |
| **Official Baseline (`R1 + R7`)** | Cost/TEU `14.3118 Rp M/TEU` · Annual Cost `Rp 531.4 B` · Revenue `Rp 421.5 B` · Contribution `Rp -109.9 B` · CO₂ `56,264 t/yr` · EI `0.711 kg/TEU-km` · Slot Util `24.8% / 11.2%` |
| **`MIN_COST_PER_TEU` (#1 Default)** | `R2(M@10.5,1x), R4(S@9,1x), R7(M@10.5,1x), R8(S@11,1x)` · Cost/TEU `10.8323 Rp M/TEU` · Annual Cost `Rp 462.73 B` · Contribution `+Rp 0.31 B` · **8/8 KPIs Passed** |
| **`MIN_TOTAL_COST`** | Annual Cost `Rp 454.28 B` (8/8 KPIs) |
| **`MAX_CONTRIBUTION`** | Operating Contribution `+Rp 5.12 B` (8/8 KPIs) |
| **`MAX_REVENUE`** | Annual Revenue `Rp 470.26 B` (`R1+R2+R3+R4`, 8/8 KPIs) |
| **`MAX_OPERATING_MARGIN`** | Operating Margin `+1.096%` (8/8 KPIs) |
| **`MAX_TOTAL_SLOT_UTIL`** | Total Slot Utilization `52.04%` (8/8 KPIs) |
| **`MAX_RETURN_SLOT_UTIL`** | Return Slot Utilization `28.68%` (8/8 KPIs) |
| **`MAX_DEMAND_FULFILLMENT`** | Total Demand Fulfillment `100.00%` (8/8 KPIs) |
| **`MIN_CO2_EMISSIONS`** | Annual CO₂ `32,912 t/yr` (8/8 KPIs) |
| **`MIN_EMISSION_INTENSITY`** | Emission Intensity `0.374 kg CO₂/TEU-km` (8/8 KPIs) |

---

## 6. Key Engineering Guardrails & Conventions

1. **No hardcoded results:** All metrics, charts, and recommendations are computed live from `st.session_state.active_dataset` and cached strictly by `compute_dataset_hash(ds)`.
2. **No stale results displayed as current:** Whenever `active_dataset_hash` or `explorer_objective` mismatches `explorer_search_summary`, `Overview` and `Configuration Explorer` flag refresh required instead of misrepresenting old results.
3. **Strict multi-user session isolation:** All mutable user state (edited datasets, library snapshots, selected plans, sensitivity runs) lives strictly inside `st.session_state`. Never store user state in module globals or shared files on disk.
4. **Programmatic navigation pattern:** Call `navigate_to("Solution Detail")` (which writes `_pending_nav_page` and triggers `st.rerun()`). `app/main.py` applies `_pending_nav_page` to `st.session_state["nav_page"]` *before* `st.radio(..., key="nav_page")` renders.
5. **Cloud-ready boot:** `app/main.py` inserts workspace root and `src/` into `sys.path` automatically so the app runs cleanly on Streamlit Community Cloud without `PYTHONPATH=src`.

---

## 7. Running & Testing

### Local Run (Windows PowerShell / Linux / macOS)
```bash
python -m pip install -r requirements.txt
python -m streamlit run app/main.py
```

### Streamlit Community Cloud Deployment
- Repository root contains `app/main.py`, `src/`, `data/`, `.streamlit/config.toml`, and `requirements.txt`.
- Set **Main file path** to `app/main.py`.

### Automated Test Suite (`tests/`)
13 test modules cover data integrity, Appendix 2 formulas, official baseline reproduction, multi-user isolation, dynamic data management, all 10 MILP/Dinkelbach objectives, Top-20 explorer, Solution Detail, MDS schematic map, Mode A/B sensitivity, Excel round-trips, and full Streamlit `AppTest` UI workflows:

```bash
# Fast core + full UI & mathematical invariance QA (~2 min)
env -u PYTHONPATH pytest -v \
  tests/test_baseline_reproduction.py \
  tests/test_appendix2_formulas.py \
  tests/test_deployment_readiness.py \
  tests/test_app_and_exports.py \
  tests/test_prompt2_data_management.py \
  tests/test_prompt4_solution_detail_and_sensitivity.py \
  tests/test_prompt5_executive_ui_polish.py

# Complete test suite (includes heavy all-10-objectives & multi-sweep MILP tests)
env -u PYTHONPATH pytest -v tests/
```
