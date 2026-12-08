# NUSA — KPNB Shipping Network Decision Support System (LNC 2027)

**NUSA** (*Nusantara Shipping Network Analytics*) is an interactive maritime network planning and optimization **Decision Support System (DSS)** built for **Konsorsium Pelayaran Nusantara Bahari (KPNB)** based on the official **Logistics National Competition (LNC) 2027** casebook.

Powered by **HiGHS (`highspy`)** Mixed-Integer Linear Programming (MILP), **generalized Dinkelbach exact fractional programming** across 10 business objectives, **Streamlit**, **Plotly**, **Pandas**, and **OpenPyXL**.

---

## Core Capabilities (5-Section Workflow)

1. **Overview (`Ringkasan Jaringan`)** — Automatically computes and presents the #1 recommended LNC 2027 shipping network, interactive 9-port schematic maritime map (`TKU`–`SRD`), transshipment hub yard utilization (`TSM, BNR, KRT`), 5 headline KPI tracks vs baseline, 8/8 KPI scorecard ring, cost donut, port fulfillment, fleet composition, and executive takeaway.
2. **Configuration Explorer** — Generates and ranks up to **Top-20 distinct operating configurations** across 10 cost, financial, operational, and environmental objectives, with a `Cost/TEU vs CO₂` trade-off chart, side-by-side comparison matrix, 5-sheet Excel export, and an optional **Manual Simulator** tab.
3. **Solution Detail** — Complete 4-tab audit of any selected configuration:
   - *1 Overview & Map* (interactive Route Inspector + outbound/return leg load bars + baseline comparison)
   - *2 Routes & Fleet* (mode table, grouped leg utilization, weekly port call matrix, owned/chartered/lay-up fleet allocation)
   - *3 Financials & Cargo* (segmented annual cost structure, operating P&L, hub transshipment yards, 30 OD cargo pairs)
   - *4 KPI Scorecard (8 Target)* (all 8 mandatory Tabel C.1 KPIs with target/baseline range tracks)
4. **Sensitivity Analysis** — Two-mode **What-If Lab** (*Fixed Configuration* vs *Re-optimization* with Before-vs-After table and scenario library) plus a 2×2 Bento suite for the **4 Key Casebook Stress Tests** (Demand 85/100/115%, Fuel Break-Even, Return Cargo +50%, Tighter Transit 14.5→11 days).
5. **Input Data (`Input Data & Asumsi`)** — Full dynamic parameter editing across 9 tabs (9×9 OD Demand Matrix, Ports, Fleet, Vessels, Financial, Environmental, Constraints, KPI Targets, Casebook Reference) with live validation, named dataset library, 10-sheet Excel round-trip import/export, and one-click reset to the immutable LNC 2027 Casebook Baseline.

---

## Verified LNC 2027 Benchmarks

| Plan | Routes | Cost/TEU | Annual Cost | Operating Contribution | CO₂ Emissions | KPIs |
| --- | --- | --- | --- | --- | --- | --- |
| **Official Baseline** | `R1 + R7` | `Rp 14,31 jt` | `Rp 531,4 M` | `-Rp 109,9 M` | `56.264 t/thn` | `0/8` |
| **Recommended #1 (Min Cost/TEU)** | `R2 + R4 + R7 + R8` | `Rp 10,83 jt` | `Rp 462,7 M` | `+Rp 0,31 M` | `32.912 t/thn` | `8/8` |

---

## Cloud & Multi-User Architecture

- **Strict Multi-User Isolation:** All editable datasets, selected plans, manual simulations, and scenario runs live strictly in per-session `st.session_state`.
- **Safe Hash-Keyed Caching:** Immutable casebook loading (`@st.cache_resource`) and deterministic MILP runs (`@st.cache_data(ttl=7200)` keyed by active dataset SHA-256 hash) protect shared cloud CPU/RAM when multiple judges explore concurrently.
- **Zero OS Binaries Needed:** Uses pure prebuilt Linux wheels (`highspy`, `streamlit`, `plotly`, `pandas`, `numpy`, `openpyxl`).
- **No `PYTHONPATH` Required:** `app/main.py` configures `sys.path` automatically for Streamlit Community Cloud.

---

## Quick Start (Local)

```bash
python -m pip install -r requirements.txt
python -m streamlit run app/main.py
```

## Public Cloud Deployment (Streamlit Community Cloud)

See [DEPLOY.md](DEPLOY.md) for the complete 3-step Indonesian deployment guide to publish NUSA publicly on `https://<your-app>.streamlit.app`.

For full system architecture and mathematical documentation, see [ARCHITECTURE.md](ARCHITECTURE.md).
