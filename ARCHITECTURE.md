# NUSA — KPNB Shipping Network Decision Support System (System Architecture & Handover Context)

> **Purpose of this document:** Standalone architectural handover context for engineers, designers, or AI agents continuing work on **NUSA — KPNB Shipping Network Decision Support System (LNC 2027)**.

---

## 1. Product Overview & Business Context

**NUSA** is an interactive maritime liner network planning **Decision Support System (DSS)** built for **Konsorsium Pelayaran Nusantara Bahari (KPNB)** based on the official **LNC 2027** casebook (`STUDYCASE LNC 2027.md`).

- **Network scope:**
  - **9 Indonesian ports:** `TKU, TSM, BNR, PGD, LSJ, TRB, KRT, TMT, SRD`
  - **40 active origin–destination (OD) cargo pairs:** `828 TEU/wk` total base weekly demand
  - **3 transshipment hubs:** `TSM` (`110 TEU/wk`), `BNR` (`140 TEU/wk`), `KRT` (`70 TEU/wk`)
  - **3 priority 3TP ports:** `PGD, TMT, SRD` (`≥ 95%` fulfillment floor)
  - **8 candidate pendulum routes:** `R1`–`R8`
  - **3 container vessel classes:** `S = 100 TEU` (3 owned, max 2 charter), `M = 250 TEU` (3 owned, max 3 charter), `L = 500 TEU` (2 owned, max 3 charter)
- **Official Baseline Reference (`R1 + R7`):** `R1` (Class `L`, `14 kn`, `1×/wk`) + `R7` (Class `M`, `12 kn`, `1×/wk`) — **Cost/TEU Rp 14.31 M**, **Annual Cost Rp 531.36 B**, **Revenue Rp 421.46 B**, **Operating Contribution -Rp 109.90 B**, **CO₂ 56,264 t/yr**, **EI 0.711 kg/TEU-km**, **Slot Util 24.8% / 11.2%** (`0/8 KPIs` passed).
- **Mandatory 8 KPIs (Tabel C.1):**
  1. Cost per transported TEU `≤ Rp 12.20 M/TEU`
  2. Annual operating cost `≤ Rp 489.0 B/yr`
  3. Total slot utilization `≥ 38.0%`
  4. Return (westbound) slot utilization `≥ 18.0%`
  5. Demand fulfillment `≥ 95%` overall, `≥ 95%` for priority 3TP ports (`PGD, TMT, SRD`), `≥ 90%` for other ports
  6. Annual CO₂ emissions `≤ 42,200 t/yr`
  7. Emission intensity `≤ 0.50 kg CO₂/TEU-km`
  8. Service compliance: `0` violations on minimum weekly port calls and `≤ 14.5 days` one-way transit time
- **Dual Audience & UX Language:** Built for both operational planners (full Appendix 2 mathematical rigor, editable dataset parameters, 10-objective exact MILP, multi-sheet Excel workbooks) and competition judges / executives (branded **NUSA** Ocean UI, natural Bahasa Indonesia + standard maritime business terms, automatic #1 recommendation on load, zero exposed solver jargon).

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph UI["Frontend Layer — NUSA Ocean SaaS UI (app/)"]
        MAIN["app/main.py\nDark Night Teal Sidebar · 5 Sections · Bantuan Modal"]
        V1["Overview\n(Auto Top-5 #1 Plan · Cartographic Map · S/M/L Ship Icons)"]
        V2["Configuration Explorer\n(Top-20 Ranked Plans + Mini-Map + Manual Simulator)"]
        V3["Solution Detail\n(4 Core Tabs + Route Inspector Cartographic Map)"]
        V4["Sensitivity Analysis\n(What-If Lab Mode A/B + 4 Casebook Stress Tests)"]
        V5["Input Data\n(9 Editable Tabs + Casebook Reference & Excel I/O)"]
        COMP["app/components/\nnusa_map.py · kpi_cards.py · charts.py · formatting.py"]
    end

    subgraph STATE["Session State & Cloud-Safe Caching (app/state.py)"]
        SS["Per-User st.session_state\n(Strict Multi-User Isolation)"]
        CACHE["@st.cache_data Keyed by SHA-256 Hash\n(ttl=7200, max_entries=16)"]
        NAV["Programmatic Navigation\n(_pending_nav_page)"]
    end

    subgraph ENGINE["Operations Research & Calculation Engine (src/kpnb/)"]
        DM["Dataset Governance\ndataset_manager.py · data_loader.py"]
        MATH["Appendix 2 Exact Math Engine\nroute_generator · vessel_calculator\ncost_calculator · emissions_calculator\nkpi_calculator · baseline"]
        OPT["Native HiGHS MILP & Dinkelbach\noptimizer/milp_model.py (_HIGHS_SOLVE_LOCK)\noptimizer/dinkelbach.py · cargo_allocation.py"]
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

## 3. NUSA Design System & UI Architecture

- **Brand Palette (Ocean):**
  - Night Teal `#0F2C40` (dark sidebar, primary actions, hub markers, executive takeaway banner)
  - Peacock `#22738C` (primary theme accent, active trunk routes, branch port borders)
  - Turquoise `#2FB8B7` (KPI progress bars, feeder routes, active tab underlines, layer switches)
  - Seafoam `#83E7DE` (sidebar SVG icon strokes, secondary accents, dark-banner highlights)
  - Ice `#DCF1F3` / Canvas `#F6FAFB` / Border `#DCE7EC`
- **Typography:**
  - Primary: **`Plus Jakarta Sans`** (500–800) with `font-variant-numeric: tabular-nums` across headings, KPI values, hero numbers, navigation, buttons, Plotly titles, and SVG map labels.
  - Secondary: **`Inter`** (400–700) for body copy, dense tables, tooltips, and muted metadata.
- **Navigation Shell (`app/main.py` & `app/components/kpi_cards.py`):**
  - Dark Night Teal sidebar (`min-width: 246px`) with custom SVG anchor logo, 5 uniform 100%-width single-line navigation tiles with inline SVG icons (`Overview`, `Configuration Explorer`, `Solution Detail`, `Sensitivity Analysis`, separator + `Input Data` at bottom), compatible with both Streamlit `<=1.50` (BaseWeb) and `>=1.51` (React Aria) radio DOMs.
  - Interactive `Bantuan & Panduan` (`@st.dialog`) modal and `Reset to Casebook Baseline` button.
- **Interactive Cartographic Archipelago Map (`app/components/nusa_map.py`):**
  - Self-contained HTML/SVG nautical chart rendered via `streamlit.components.v1.html` using exact Classical MDS port positions derived from `Tabel D.2` (`RMSE = 1.02 nm`) layered over detailed Indonesian-style archipelago coastlines, shallow bathymetry contours, nautical graticules, and sea/island typography.
  - Smooth quadratic Bezier shipping lanes with white halo outlines (solid navy/peacock/turquoise + dashed `R8`), minimalist port markers (double-ring Hub, thin-ring Port, amber `▲` 3TP), interactive hover tooltips, `preserveAspectRatio="xMidYMid meet"` (full `TKU`→`SRD` end-to-end view at any screen width), zoom `+/−/⤢` + wheel zoom + drag-pan clamped strictly to map bounds (`0 0 1000 560`).
  - Three calibrated modes:
    - `overview`: full nautical map + floating **LAYER PETA** live JS toggles (*Rute aktif*, *Kapasitas hub*, *Port prioritas 3TP*, *Rute kandidat*) + legend pill + **TRANSSHIPMENT PER MINGGU** capacity card.
    - `solution_detail`: route highlight/dimming synced with Route Inspector & direction filter (*Dua arah / Pergi / Balik*) + directional leg load pills + scale bar.
    - `mini`: compact clean framing for `Configuration Explorer`'s `#1 Winner Card` (crisp small markers, non-overlapping 3-letter codes, single-row inline route chip legend below).
- **Custom Vessel Class Fleet Icons (`app/components/kpi_cards.py`):**
  - `_vessel_class_svg()` renders distinct modern-minimalist container-ship SVG silhouettes scaled by vessel class — **Kelas S** (`Feeder · 100 TEU`), **Kelas M** (`Regional · 250 TEU`), and **Kelas L** (`Mainline · 500 TEU`) — color-coded by ownership (`Milik`, `Charter`, `Lay-up`).

---

## 4. Repository & File Map

### Active Frontend (`app/`)
| Path | Responsibility |
| --- | --- |
| `app/main.py` | Streamlit entry point (`sys.path` auto-bootstrapping without `PYTHONPATH`), NUSA dark sidebar with 5 sections, `Bantuan & Panduan` `@st.dialog` modal, programmatic `_pending_nav_page` routing, status card, and `Reset to Casebook Baseline`. |
| `app/state.py` | Per-session `st.session_state` isolation, immutable baseline loader (`@st.cache_resource`), SHA-256 hash-keyed search cache (`@st.cache_data(ttl=7200, max_entries=16)` for 1 GB cloud RAM safety), active selection management, and `navigate_to()`. |
| `app/views/overview.py` | Screen `01`: Executive homepage. Auto-computes & caches **Top-5** on cold start (`~10–12s`, then instant for 2h), displays Business Goal pills, `#1 Recommendation` card + interactive `overview` cartographic map, 5 KPI track cards vs baseline, Active Routes + KPI Scorecard, Cost Donut + Port Fulfillment + S/M/L Vessel Icon Fleet Grid, and dark Executive Takeaway banner. |
| `app/views/config_explorer.py` | Screens `02–03`: 2-tab view — **Ranked Plans (Top-20)** (business goal selector, `#1 Winner` card with `mini` cartographic map, Top-N Cost/TEU vs CO₂ scatter, searchable ranking table, side-by-side comparison, Excel export) and **Manual Simulator** (embeds `manual_sim.py`). |
| `app/views/solution_detail.py` | Screens `04–07`: 4-tab deep-dive — **1. Overview & Map** (`solution_detail` cartographic map + Route Inspector + baseline comparison), **2. Routes & Fleet** (frequency dot matrix + fleet summary), **3. Financials & Cargo** (cost breakdown + hub transshipment + collapsible 40-pair OD table), **4. KPI Scorecard (8 Target)**. |
| `app/views/scenarios.py` | Screens `08–09`: 2-tab sensitivity suite — **1. What-If Lab** (Mode A *Fixed Configuration* vs Mode B *Re-optimization*, sliders, 3 status tiles, Before-vs-After chart/table, ScenarioLibrary CRUD) and **2. 4 Key Casebook Stress Tests** (*Demand Swings 85/100/115%*, *Fuel Break-Even*, *Return Cargo +50%*, *Tighter Transit Limits*). |
| `app/views/input_data.py` | Screens `10–11`: Bottom sidebar page for editing all dataset categories across 9 tabs (`Demand`, `Ports`, `Fleet`, `Vessels`, `Financial`, `Environmental`, `Constraints`, `KPI Targets`, `Reference & Assumptions`) with validation, Save/Load/Delete library, Reset, and 10-sheet Excel export/import. |
| `app/views/manual_sim.py` | Interactive manual route/vessel/speed/frequency/cargo simulator embedded in `Configuration Explorer`. |
| `app/components/nusa_map.py` | Interactive HTML/SVG cartographic archipelago map component (`build_nusa_cartographic_map_html`, `render_nusa_network_map`) supporting `overview`, `solution_detail`, and `mini` modes. |
| `app/components/kpi_cards.py` | NUSA Ocean CSS (`Plus Jakarta Sans` + `Inter`), uniform full-width dark sidebar styles, page header with Quick Search & dataset pill, KPI track cards, custom S/M/L vessel SVG fleet grid (`_vessel_class_svg`, `render_nusa_fleet_grid_html`), frequency dot matrix, dark executive banner, and footer. |
| `app/components/charts.py` | Plotly visualizations (`Plus Jakarta Sans` + `Inter`) + Classical MDS coordinate solver (`compute_distance_mds_coords`), cost donut, port fulfillment bars, Top-N trade-off scatter, grouped leg utilization, what-if bars, and legacy Plotly map helper. |
| `app/components/formatting.py` | Indonesian formatters (`fmt_id_num`, `fmt_rp_jt`, `fmt_rp_miliar`, `fmt_pct_id`) alongside English KPI helpers (`fmt_rp_m`, `fmt_rp_b`, `fmt_rp_per_teu`, `fmt_pct`, `fmt_co2`, `fmt_ei`). |

> *Note:* Legacy view modules (`auto_optimize.py`, `comparison.py`, `data_assumptions.py`, `network_viz.py`) remain on disk for backward import compatibility while active navigation routes exclusively through the 5 streamlined NUSA views above.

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
| `src/kpnb/optimizer/milp_model.py` | Native **`highspy`** C++ MILP model (`KPNBMILPModel`) with route-mode binaries, 40-OD multi-commodity & transshipment flow conservation, fleet integers, 8 KPI constraints, 9 linear accounting variables, no-good cuts, route-set diversity cuts, and process-wide `_HIGHS_SOLVE_LOCK` + `resetGlobalScheduler(True)` reconciliation for multi-user cloud thread safety. |
| `src/kpnb/optimizer/dinkelbach.py` | Unified exact solver supporting all 5 linear MILP objectives and all 5 fractional objectives via generalized `min`/`max` Dinkelbach iteration with warm-start `λ` propagation. |
| `src/kpnb/cargo_allocation.py` | Fixed-network cargo allocation LP (`highspy`) supporting all 10 objectives and automatic fulfillment-floor fallback diagnostics. |
| `src/kpnb/configuration_explorer.py` | `ConfigurationRecord` (with `objective_value()` and `kpi_compliant`), `SearchSummary`, canonical operating signature deduplication (`compute_configuration_signature`), `run_configuration_search` (`hybrid_bounded` fast Top-N and `exact_milp`), `filter_and_rank_records`, and 5-sheet ranking Excel export. |
| `src/kpnb/manual_simulator.py` | Evaluates arbitrary user-defined routes, fleet overrides, and manual/automatic cargo allocations via `evaluate_network_solution()`. |
| `src/kpnb/scenario_manager.py` | `ScenarioLibrary` (8 protected official LNC 2027 presets + user CRUD), `evaluate_scenario_fixed_and_reopt` (Mode A Fixed vs Mode B Re-Opt), `build_eight_kpi_scorecard_rows`, and 9-sheet `export_solution_and_sensitivity_excel_bytes`. |
| `src/kpnb/scenario_analysis.py` | Official competition deep-dive sweeps: Demand (`85/100/115%`), Fuel Price Break-Even binary search, Return Cargo (`+50%`), and Transit Limits (`14.5→13→12→11d`). |
| `src/kpnb/excel_exporter.py` | Multi-worksheet executive & multi-sweep Excel workbook generator. |

### Deployment, Configuration & Data
- `.streamlit/config.toml`: NUSA Ocean light theme (`primaryColor = "#22738C"`, `backgroundColor = "#F6FAFB"`, `secondaryBackgroundColor = "#EDF4F6"`, `textColor = "#0F2C40"`), `headless = true`, `maxUploadSize = 10`.
- `.python-version`: Pins Python **`3.12`** for Streamlit Community Cloud runtime selection.
- `requirements.txt`: Pure prebuilt Linux wheels (`streamlit`, `plotly`, `pandas`, `numpy`, `highspy`, `openpyxl` — zero `scipy` or OS packages required).
- `DEPLOY.md` & `README.md`: Step-by-step GitHub → Streamlit Community Cloud deployment guide (Bahasa Indonesia) and project overview.
- `data/kpnb_dataset.json` & `data/tables/*.csv`: Canonical immutable LNC 2027 dataset extracted from `STUDYCASE LNC 2027.md`.

---

## 5. Optimization & Calculation Design Details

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

### Distinct Configuration Guarantee & Cold-Start Budget
- Configurations are deduplicated strictly by `compute_configuration_signature()` (active routes, vessel types, speeds, weekly frequencies, and owned/chartered/lay-up fleet counts). Cargo-only reallocations are never counted as distinct configurations.
- `Overview` auto-computes **Top-5** (`per_subproblem_time_limit_sec=3.5`, `total_time_budget_sec=16.0`) on cold wake-up (`~10–12s`) and caches results for 2 hours (`ttl=7200`, `max_entries=16`), so all subsequent concurrent visitors load instantaneously.
- `Configuration Explorer` defaults to **Top-20** via `hybrid_bounded` (~15–20s), with optional `exact_milp` pure iterative no-good-cut certification.

### Distance-Derived Cartographic Route Map
- `compute_distance_mds_coords(dataset)` computes 2D port positions via Classical MDS (`B = -0.5 · J · D² · J`) strictly from the active `9×9` sea-distance matrix (`Tabel D.2`), achieving **RMSE = 1.02 nm** (`99.8%` variance explained) with **zero invented geographic coordinates**. `nusa_map.py` projects these exact MDS coordinates into the `0 0 1000 560` SVG nautical chart.

---

## 6. Verified LNC 2027 Mathematical Reference Benchmarks

Any future refactoring **must preserve** these exact verified outputs on the default LNC 2027 dataset:

| Benchmark | Key Verified Metrics |
| --- | --- |
| **Official Baseline (`R1 + R7`)** | Cost/TEU `14.3116 Rp M/TEU` · Annual Cost `Rp 531.36 B` · Revenue `Rp 421.46 B` · Contribution `-Rp 109.90 B` · CO₂ `56,264 t/yr` · EI `0.711 kg/TEU-km` · Slot Util `24.8% / 11.2%` (`0/8 KPIs`) |
| **`MIN_COST_PER_TEU` (#1 Default)** | `CFG-4EADB1`: `R2(M@10.5,1x), R4(S@9,1x), R7(M@10.5,1x), R8(S@11,1x)` · Fleet `11 ships (5S+6M), 2L lay-up` · Cost/TEU `10.8323 Rp M/TEU` · Annual Cost `Rp 462.73 B` · Revenue `Rp 463.05 B` · Contribution `+Rp 0.31 B` · CO₂ `32,912 t/yr` · EI `0.379 kg/TEU-km` · Fulfillment `99.2%` (`821.5/828 TEU/wk`) · Slot Util `48.8% / 24.1%` · Transshipment `TSM 110/110, BNR 56/140, KRT 60.5/70` · **8/8 KPIs Passed** |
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

## 7. Key Engineering Guardrails & Conventions

1. **No hardcoded results:** All metrics, charts, maps, and recommendations are computed live from `st.session_state.active_dataset` and cached strictly by `compute_dataset_hash(ds)`.
2. **No stale results displayed as current:** Whenever `active_dataset_hash` or `explorer_objective` mismatches `explorer_search_summary`, `Overview` and `Configuration Explorer` hide stale outputs and prompt a refresh.
3. **Strict multi-user session isolation:** All mutable user state (edited datasets, library snapshots, selected plans, sensitivity runs) lives strictly inside `st.session_state`. Never store user state in module globals or shared files on disk.
4. **HiGHS multi-user thread-scheduler safety:** `KPNBMILPModel.solve()` acquires `_HIGHS_SOLVE_LOCK` and reconciles HiGHS's global thread scheduler via `highspy.Highs.resetGlobalScheduler(True)` whenever requested thread count differs from an already-initialized scheduler, preventing HiGHS 1.16+ thread-mismatch failures across concurrent or sequential solves.
5. **Programmatic navigation pattern:** Call `navigate_to("Solution Detail")` (which sets `_pending_nav_page` and calls `st.rerun()`). `app/main.py` applies `_pending_nav_page` to `st.session_state["nav_page"]` *before* `st.radio(..., key="nav_page")` renders.
6. **Cloud-ready boot:** `app/main.py` inserts workspace root and `src/` into `sys.path` automatically so the app runs cleanly on Streamlit Community Cloud without `PYTHONPATH=src`.

---

## 8. Running, Deploying & Testing

### Local Run (Windows PowerShell / Linux / macOS)
```bash
python -m pip install -r requirements.txt
python -m streamlit run app/main.py
```

### Streamlit Community Cloud Deployment
- Repository root contains `app/main.py`, `src/`, `data/`, `.streamlit/config.toml`, `.python-version`, and `requirements.txt` (see `DEPLOY.md` for step-by-step instructions).
- Set **Main file path** to `app/main.py` and Python version to `3.12`.
- After initial deploy, pushing updated files to GitHub (`main` branch) auto-redeploys the live app within ~15–30 seconds.

### Automated Test Suite (`tests/`)
13 test modules cover data integrity, Appendix 2 formulas, official baseline reproduction, multi-user isolation, cloud boot without `PYTHONPATH`, HiGHS thread-scheduler resilience, dynamic data management, all 10 MILP/Dinkelbach objectives, Top-20 explorer, Solution Detail, MDS map, Mode A/B sensitivity, Excel round-trips, and full Streamlit `AppTest` UI workflows:

```bash
# Pre-flight cloud & UI QA suite (16 tests, ~48s)
env -u PYTHONPATH pytest -v \
  tests/test_deployment_readiness.py \
  tests/test_baseline_reproduction.py \
  tests/test_appendix2_formulas.py \
  tests/test_app_and_exports.py \
  tests/test_prompt5_executive_ui_polish.py

# Complete test suite (includes heavy all-10-objectives & multi-sweep MILP tests)
env -u PYTHONPATH pytest -v tests/
```
