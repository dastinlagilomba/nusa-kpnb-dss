# KPNB Dataset — Data Dictionary (LNC 2027)

**Canonical Source:** [`kpnb_dataset.json`](file:///home/antigravity/data/kpnb_dataset.json) (extracted verbatim from [`STUDYCASE LNC 2027.md`](file:///home/antigravity/upload/STUDYCASE%20LNC%202027.md))  
**Tabular Exports:** `/home/antigravity/data/tables/*.csv`

---

## 1. Provenance Legend
- **Official — Synthetic:** Created specifically for the KPNB simulation (Tabel D.11).
- **Official — Assumption:** Calibrated commercial/operational assumptions mandated by the case (Tabel D.11).
- **Official — Constant:** Standard physical/calendar conventions (e.g., `1.852 km/nm`, `52 weeks`, `365 days`).
- **Official — Derived:** Computed via Appendix 2 formulas or public references (e.g., `3.114` IMO HFO factor, baseline KPIs).
- **Audit Derived:** Supplementary metadata added by the audit (never overwrites official values).

---

## 2. Port Data (`ports` / `ports.csv`) — *Tabel D.1 & Bagian D.9*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `code` | `ports.<p>.code` | string | – | Official — Synthetic | 3-letter port identifier (`TKU`, `TSM`, `BNR`, `PGD`, `LSJ`, `TRB`, `KRT`, `TMT`, `SRD`). |
| `name` | `ports.<p>.name` | string | – | Official — Synthetic | Full Indonesian port name. |
| `port_class` | `ports.<p>.port_class` | string | – | Official — Synthetic | Official classification (`Pusat Barat`, `Pusat Tengah (sub-hub)`, `Cabang`, `Cabang Regional`). |
| `region` | `ports.<p>.region` | enum | – | Official — Synthetic | Geographic zone (`west`, `central`, `east`). |
| `role` | `ports.<p>.role` | enum | – | Official — Synthetic | Network hierarchy role (`hub`, `sub_hub`, `spoke`). |
| `is_3tp` | `ports.<p>.is_3tp` | bool | – | Official — Synthetic | True if priority 3TP port (`PGD`, `TMT`, `SRD`), requiring ≥95% demand fulfillment. |
| `nominal_productivity_teu_per_hour` | `ports.<p>.nominal_productivity_teu_per_hour` | int | TEU/hour | Official — Assumption | Informational crane/berth productivity; **not** used in runtime formulas (Tabel D.6 is used instead). |
| `handling_cost_idr_million_per_teu_move` | `ports.<p>.handling_cost_idr_million_per_teu_move` | float | Rp juta/TEU/move | Official — Assumption | Stevedoring/handling cost per single movement (load OR unload). |
| `transshipment_allowed` | `ports.<p>.transshipment_allowed` | bool | – | Official — Assumption | True only at `TSM`, `BNR`, `KRT`. |
| `transshipment_yard_limit_teu_per_week` | `ports.<p>.transshipment_yard_limit_teu_per_week` | int / null | TEU/week | Official — Assumption | Weekly transshipment yard cap (`TSM`: 110, `BNR`: 140, `KRT`: 70; `null` elsewhere). |
| `port_call_cost_factor` | `ports.<p>.port_call_cost_factor` | float | multiplier | Official — Assumption | Port-specific multiplier applied to vessel base port call cost (`0.80`–`1.00`). |
| `min_calls_per_week` | `ports.<p>.min_calls_per_week` | int | calls/week | Official — Assumption | Minimum mandatory weekly vessel calls (`TKU`: 2, `TSM`: 2, `BNR`: 3, spokes: 1). |
| `min_demand_fulfillment_pct` | `ports.<p>.min_demand_fulfillment_pct` | float | % | Official — Assumption | Minimum required `(in + out)` demand fulfillment (`95.0` for 3TP, `90.0` for non-3TP). |
| `restricted_vessel_types` | `ports.<p>.restricted_vessel_types` | list[str] | – | Official — Synthetic | Vessel classes barred from calling (`["L"]` at `TRB` due to shallow draft). |

---

## 3. Distance Matrix (`distance_matrix_nm` / `distance_matrix_nm.csv`) — *Tabel D.2*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `d(i, j)` | `distance_matrix_nm.values.<i>.<j>` | int | nm | Official — Derived | Symmetric sea-lane distance between ports `i` and `j` (`d(i,j) == d(j,i)`, `d(i,i) == 0`). Satisfies triangle inequality globally. |

---

## 4. Origin–Destination Demand Matrix (`demand_matrix_teu_per_week` / `demand_matrix_base_teu_wk.csv`, `od_demand_and_tariff.csv`) — *Tabel D.3*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `D_base(o, d)` | `demand_matrix_teu_per_week.values.<o>.<d>` | int | TEU/week | Official — Synthetic | Weekly laden container demand for 40 active OD pairs (total = `828 TEU/week`). |
| `scenario_multipliers` | `demand_matrix_teu_per_week.scenario_multipliers.<s_id>` | object | multiplier | Official — Assumption | Low (`0.85`, round-half-up → `708 TEU/wk`), Base (`1.00` → `828`), Peak (`1.15`, round-half-up → `953 TEU/wk`). Requires exact decimal arithmetic. |

---

## 5. Freight Tariff Matrix (`freight_tariff_matrix_idr_million_per_teu` / `freight_tariff_matrix_idr_m.csv`) — *Tabel D.4*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `tau(o, d)` | `freight_tariff_matrix_idr_million_per_teu.values.<o>.<d>` | float | Rp juta/TEU | Official — Assumption | Fixed 52-week freight rate per transported TEU, independent of route or transshipment count. |

---

## 6. Fleet Specifications & Costs (`vessels` / `vessels.csv`, `vessel_speed_fuel.csv`) — *Tabel D.5a & D.5b*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `code` | `vessels.types.<k>.code` | string | – | Official — Synthetic | Vessel class code (`S`, `M`, `L`). |
| `capacity_teu` | `vessels.types.<k>.capacity_teu` | int | TEU | Official — Synthetic | Nominal slot capacity (`S`: 100, `M`: 250, `L`: 500). Used in slot utilization denominator; 95% used as leg cap. |
| `max_speed_kn` | `vessels.types.<k>.max_speed_kn` | float | kn | Official — Synthetic | Maximum vessel design speed (`S`: 12, `M`: 14, `L`: 16). |
| `speed_options[].speed_kn` | `vessels.types.<k>.speed_options[].speed_kn` | float | kn | Official — Assumption | 3 discrete permitted operating speeds per vessel type. |
| `speed_options[].fuel_at_sea_ton_per_day` | `vessels.types.<k>.speed_options[].fuel_at_sea_ton_per_day` | float | ton/day | Official — Derived | Official Table D.5a sea fuel rate (printed to 2 decimals). |
| `reference_speed_kn` | `vessels.types.<k>.reference_speed_kn` | float | kn | Audit Derived | Design/middle speed (`10.0`, `12.0`, `12.5`) used in exact power law `f_ref * (v/v_ref)^2.6`. |
| `reference_fuel_at_sea_ton_per_day` | `vessels.types.<k>.reference_fuel_at_sea_ton_per_day` | float | ton/day | Audit Derived | Sea fuel rate at `reference_speed_kn` (`3.00`, `6.00`, `10.50` ton/day). |
| `fuel_at_port_ton_per_day` | `vessels.types.<k>.fuel_at_port_ton_per_day` | float | ton/day | Official — Assumption | Auxiliary fuel burn while berthed (`S`: 1.2, `M`: 2.2, `L`: 3.5). |
| `owned_fixed_cost_idr_million_per_day` | `vessels.types.<k>.owned_fixed_cost_idr_million_per_day` | float | Rp juta/day | Official — Assumption | Daily fixed cost of an active owned vessel (`S`: 32, `M`: 55, `L`: 85). |
| `charter_cost_idr_million_per_day` | `vessels.types.<k>.charter_cost_idr_million_per_day` | float | Rp juta/day | Official — Assumption | Daily time-charter hire cost (`S`: 42, `M`: 70, `L`: 105). |
| `owned_fleet_count` | `vessels.types.<k>.owned_fleet_count` | int | vessels | Official — Synthetic | Owned fleet size (`S`: 3, `M`: 3, `L`: 2; total = 8). |
| `max_charter_count` | `vessels.types.<k>.max_charter_count` | int | vessels | Official — Assumption | Maximum additional charter vessels (`S`: 2, `M`: 3, `L`: 3). |
| `base_port_call_cost_idr_million` | `vessels.types.<k>.base_port_call_cost_idr_million` | float | Rp juta/call | Official — Assumption | Base port call fee before port factor (`S`: 5, `M`: 9, `L`: 15). |

---

## 7. Standard Port Handling Time (`port_handling_time_hours` / `port_handling_time_hours.csv`) — *Tabel D.6*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `h(k, p)` | `port_handling_time_hours.values.<k>.<p>` | int / null | hours/call | Official — Assumption | Standard total berth turnaround time (waiting + berthing + nominal handling) per call of vessel `k` at port `p`. `null` for `(L, TRB)`. |

---

## 8. Candidate Routes (`candidate_routes` / `candidate_routes.csv`) — *Tabel D.7 (mislabeled D.4)*

| Variable Name | JSON Path | Type | Unit | Provenance | Description |
|---|---|---|---|---|---|
| `code` | `candidate_routes.routes.<r>.code` | string | – | Official — Synthetic | Route ID (`R1`–`R8`). |
| `name` | `candidate_routes.routes.<r>.name` | string | – | Official — Synthetic | Descriptive Indonesian route name. |
| `outbound_sequence` | `candidate_routes.routes.<r>.outbound_sequence` | list[str] | port codes | Official — Synthetic | Ordered list of ports on outbound journey; pendulum returns in exact reverse order. |
| `allowed_vessel_types` | `candidate_routes.routes.<r>.allowed_vessel_types` | list[str] | vessel codes | Official — Derived | `["S", "M", "L"]` except `R4` & `R8` (`["S", "M"]` due to `TRB`). |
| `allowed_frequencies_per_week` | `candidate_routes.allowed_frequencies_per_week` | list[int] | RT/week | Official — Assumption | `[1, 2]` round trips per week when route is active. |

---

## 9. Financial, Environmental & Calendar Parameters (`financial_and_environmental_parameters`) — *Tabel D.8*

| Variable Name | JSON Path | Type | Unit | Value | Provenance |
|---|---|---|---|---|---|
| `fuel_price_idr_million_per_ton` | `financial_and_environmental_parameters.fuel_price_idr_million_per_ton` | float | Rp juta/ton | `11.0` | Official — Assumption |
| `co2_emission_factor_ton_per_ton_fuel` | `financial_and_environmental_parameters.co2_emission_factor_ton_per_ton_fuel` | float | ton CO₂/ton fuel | `3.114` | Official — Derived (IMO HFO) |
| `speed_fuel_exponent` | `financial_and_environmental_parameters.speed_fuel_exponent` | float | dimensionless | `2.6` | Official — Assumption |
| `transshipment_surcharge_idr_million_per_teu` | `financial_and_environmental_parameters.transshipment_surcharge_idr_million_per_teu` | float | Rp juta/TEU | `0.50` | Official — Assumption |
| `max_slot_utilization_fraction` | `financial_and_environmental_parameters.max_slot_utilization_fraction` | float | fraction | `0.95` | Official — Assumption |
| `layup_cost_fraction_of_owned_fixed` | `financial_and_environmental_parameters.layup_cost_fraction_of_owned_fixed` | float | fraction | `0.35` | Official — Assumption |
| `operating_weeks_per_year` | `financial_and_environmental_parameters.operating_weeks_per_year` | int | weeks/year | `52` | Official — Constant |
| `operating_days_per_year` | `financial_and_environmental_parameters.operating_days_per_year` | int | days/year | `365` | Official — Constant |
| `nm_to_km_conversion` | `financial_and_environmental_parameters.nm_to_km_conversion` | float | km/nm | `1.852` | Official — Constant |

---

## 10. Operational Constraints & KPIs (`operational_constraints`, `kpis`, `official_baseline`)

- **`operational_constraints`**: Encodes all 8 rules from Bagian D.9 plus the network-wide `95.0%` demand fulfillment requirement from Tabel C.1 (`KPI_5`).
- **`kpis.definitions`**: Structured array of `KPI_1`–`KPI_8` with baseline values, target operators, numerical thresholds, and target notes (Tabel C.1).
- **`official_baseline`**: Official reference results from Tabel B.1, Tabel D.10a, and Tabel D.10b for automated regression testing.
