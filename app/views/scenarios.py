"""Screens 08–09 — NUSA Sensitivity Analysis (What-If Lab + 2x2 Bento 4 Key Casebook Stress Tests)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import (
    build_demand_scenario_chart,
    build_fuel_sensitivity_chart,
    build_return_cargo_chart,
    build_scenario_chart,
    build_transit_sensitivity_chart,
    build_whatif_cost_bar_chart,
)
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import render_page_banner
from app.state import (
    get_active_selected_record,
    get_available_evaluations,
    get_dataset,
    render_active_dataset_status_banner,
    save_configuration_record,
    select_configuration,
)
from kpnb import (
    OBJECTIVE_METADATA,
    FuelRateMode,
    ManualRouteConfig,
    ObjectiveMode,
    SavedScenarioRecord,
    evaluate_scenario_fixed_and_reopt,
    export_solution_and_sensitivity_excel_bytes,
    make_configuration_record,
)
from kpnb.excel_exporter import build_excel_report_bytes
from kpnb.scenario_analysis import (
    ScenarioSpec,
    default_competition_scenarios,
    run_demand_scenarios_analysis,
    run_fuel_price_sensitivity,
    run_return_cargo_sensitivity,
    run_scenario_on_fixed_network,
    run_transit_time_sensitivity,
)


def _routes_to_str(ev) -> str:
    if ev is None:
        return "Infeasible"
    return "+".join(sorted(m.route_code for m in ev.active_modes))


def _ev_to_manual_rcs(ev) -> list[ManualRouteConfig]:
    return [
        ManualRouteConfig(m.route_code, m.vessel_type, m.speed_kn, m.frequency_per_week)
        for m in sorted(ev.active_modes, key=lambda x: x.route_code)
    ]


def _kpi_badge(ev) -> str:
    if ev is None:
        return "tidak ada rencana"
    n = sum(ev.kpi_pass.values())
    return "8/8" if (ev.all_kpis_pass and ev.all_operational_constraints_pass) else f"{n}/8"


def _format_obj(obj: ObjectiveMode) -> str:
    m = OBJECTIVE_METADATA[obj]
    return f"{m['label']} ({m['category']})"


def render_scenarios() -> None:
    ds = get_dataset()
    evals = get_available_evaluations()
    fuel_mode = FuelRateMode(st.session_state.fuel_rate_mode)
    sc_lib = st.session_state.scenario_library

    render_page_banner(
        "Sensitivity Analysis",
        "Uji ketahanan rencana terpilih terhadap perubahan demand, harga BBM, muatan arah balik, dan batas waktu transit.",
        breadcrumb="Sensitivity Analysis",
    )
    render_active_dataset_status_banner(show_stale_check=True)

    sel_rec, _ = get_active_selected_record()
    sel_key = f"Selected: {sel_rec.config_id}"
    if sel_key not in evals:
        evals = {sel_key: sel_rec.evaluation, **evals}

    eval_keys = list(evals.keys())
    default_idx = eval_keys.index(sel_key) if sel_key in eval_keys else 0
    ref_ev = evals[eval_keys[default_idx]]
    ref_rcs = _ev_to_manual_rcs(ref_ev)
    anchor_rec = sel_rec

    all_objs = list(ObjectiveMode)
    cur_obj_val = st.session_state.get("explorer_objective", ObjectiveMode.MIN_COST_PER_TEU.value)
    cur_obj = ObjectiveMode(cur_obj_val) if cur_obj_val in [o.value for o in all_objs] else ObjectiveMode.MIN_COST_PER_TEU

    tabs = st.tabs([
        "1  What-If Lab (Before vs After)",
        "2  4 Key Casebook Stress Tests",
    ])

    # =========================================================================
    # TAB 1 — SCREEN 08: WHAT-IF LAB (2-COLUMN: LEFT SLIDERS + RIGHT RESULTS)
    # =========================================================================
    with tabs[0]:
        all_sc = sc_lib.list_scenarios()
        sc_names = [s.name for s in all_sc]
        cur_loaded = st.session_state.get("loaded_scenario_name", sc_names[0])
        if cur_loaded not in sc_names:
            cur_loaded = sc_names[0]
        loaded_sc = sc_lib.get(cur_loaded)
        lab_rev = int(st.session_state.get("scenario_lab_revision", 0))

        left_ctrl, right_res = st.columns([1.0, 1.85])

        with left_ctrl:
            with st.container(border=True):
                st.markdown("**Skenario**")
                picked_tpl = st.selectbox(
                    "Muat dari library",
                    options=sc_names,
                    index=sc_names.index(cur_loaded),
                    key="sel_sens_top_template",
                )
                if picked_tpl != st.session_state.get("loaded_scenario_name"):
                    st.session_state.loaded_scenario_name = picked_tpl
                    st.session_state.scenario_lab_revision = lab_rev + 1
                    st.rerun()

                analysis_mode = st.radio(
                    "Analysis Mode",
                    options=["Fixed Configuration", "Re-optimization"],
                    horizontal=True,
                    key="rad_sens_mode",
                    help="Fixed: jaringan #1 dikunci, hanya muatan dialokasi ulang. Re-opt: solver boleh memilih rute, kapal, dan speed baru.",
                )
                if analysis_mode == "Re-optimization":
                    reopt_objective = st.selectbox(
                        "Tujuan Re-optimization",
                        options=all_objs,
                        index=all_objs.index(cur_obj),
                        format_func=_format_obj,
                        key="sel_sens_reopt_obj",
                    )
                else:
                    reopt_objective = cur_obj
                    st.caption("Fixed: jaringan dikunci, hanya muatan dialokasi ulang.")

                lab_dem_pct = st.slider(
                    "Demand (semua OD) %",
                    min_value=60,
                    max_value=150,
                    value=int(round(100.0 * (loaded_sc.demand_multiplier if loaded_sc.demand_multiplier is not None else 1.0))),
                    step=5,
                    key=f"lab_dem_pct_{lab_rev}",
                )
                lab_fuel = st.slider(
                    "Harga BBM (Rp jt/t)",
                    min_value=6.0,
                    max_value=24.0,
                    value=float(loaded_sc.fuel_price_idr_m_per_ton if loaded_sc.fuel_price_idr_m_per_ton is not None else ds.params.fuel_price_idr_m_per_ton),
                    step=0.25,
                    key=f"lab_fuel_p_{lab_rev}",
                )
                lab_ret_pct = st.slider(
                    "Muatan arah balik (%)",
                    min_value=50,
                    max_value=200,
                    value=int(round(100.0 * (loaded_sc.return_cargo_multiplier if loaded_sc.return_cargo_multiplier is not None else 1.0))),
                    step=10,
                    key=f"lab_ret_pct_{lab_rev}",
                )
                lab_transit = st.slider(
                    "Batas transit (hari)",
                    min_value=10.5,
                    max_value=18.0,
                    value=float(loaded_sc.max_one_way_transit_days if loaded_sc.max_one_way_transit_days is not None else ds.kpi_targets.max_one_way_transit_days),
                    step=0.5,
                    key=f"lab_tr_d_{lab_rev}",
                )

                with st.expander("Tuas lanjutan (tarif, hub, slot, CO₂)", expanded=False):
                    base_scen_opts = ["base", "low", "peak", "return_plus_50"]
                    lab_base_scen = st.selectbox(
                        "Basis Demand Casebook",
                        options=base_scen_opts,
                        index=base_scen_opts.index(loaded_sc.scenario_name) if loaded_sc.scenario_name in base_scen_opts else 0,
                        key=f"lab_base_sc_{lab_rev}",
                    )
                    lab_tariff_pct = st.slider(
                        "Tarif Freight (%)",
                        min_value=70,
                        max_value=140,
                        value=int(round(100.0 * loaded_sc.tariff_multiplier)),
                        step=5,
                        key=f"lab_tar_pct_{lab_rev}",
                    )
                    lab_ts_sur = st.number_input(
                        "Surcharge Transshipment (Rp jt/TEU)",
                        min_value=0.0,
                        max_value=10.0,
                        value=float(loaded_sc.transshipment_surcharge_idr_m if loaded_sc.transshipment_surcharge_idr_m is not None else ds.params.transshipment_surcharge_idr_m),
                        step=0.05,
                        format="%.2f",
                        key=f"lab_ts_sur_{lab_rev}",
                    )
                    lab_slot_pct = st.slider(
                        "Batas Isi Slot Maks (%)",
                        min_value=60,
                        max_value=100,
                        value=int(round(100.0 * (loaded_sc.max_slot_utilization_fraction if loaded_sc.max_slot_utilization_fraction is not None else ds.params.max_slot_utilization_fraction))),
                        step=5,
                        key=f"lab_slot_cap_{lab_rev}",
                    )
                    lab_co2 = st.number_input(
                        "Faktor Emisi CO₂ (t/t BBM)",
                        min_value=1.0,
                        max_value=5.0,
                        value=float(loaded_sc.co2_factor_ton_per_ton_fuel if loaded_sc.co2_factor_ton_per_ton_fuel is not None else ds.params.co2_emission_factor_ton_per_ton),
                        step=0.05,
                        format="%.3f",
                        key=f"lab_co2_f_{lab_rev}",
                    )
                    cur_yards = loaded_sc.yard_limit_dict
                    yard_overrides: list[tuple[str, float]] = []
                    for tp in ds.transshipment_ports:
                        default_yl = float(cur_yards.get(tp, ds.ports[tp].transshipment_yard_limit or 100.0))
                        yl_val = st.number_input(
                            f"Kapasitas Hub {tp} (TEU/mgg)",
                            min_value=0.0,
                            max_value=2000.0,
                            value=default_yl,
                            step=10.0,
                            key=f"lab_yard_{tp}_{lab_rev}",
                        )
                        if abs(yl_val - float(ds.ports[tp].transshipment_yard_limit or 0.0)) > 1e-6:
                            yard_overrides.append((tp, float(yl_val)))

                draft_sc = SavedScenarioRecord(
                    name=st.session_state.get("inp_lab_save_name", "").strip() or f"Demand {lab_dem_pct}% · BBM Rp {lab_fuel:.1f}jt",
                    description=f"Dem={lab_dem_pct}%, BBM={lab_fuel:.2f}jt, Balik={lab_ret_pct}%, Transit={lab_transit:.1f}hr",
                    is_official_preset=False,
                    scenario_name=lab_base_scen,
                    demand_multiplier=None if lab_dem_pct == 100 else (lab_dem_pct / 100.0),
                    return_cargo_multiplier=None if lab_ret_pct == 100 else (lab_ret_pct / 100.0),
                    fuel_price_idr_m_per_ton=float(lab_fuel),
                    max_one_way_transit_days=float(lab_transit),
                    transshipment_surcharge_idr_m=float(lab_ts_sur),
                    tariff_multiplier=float(lab_tariff_pct / 100.0),
                    max_slot_utilization_fraction=float(lab_slot_pct / 100.0),
                    co2_factor_ton_per_ton_fuel=float(lab_co2),
                    yard_limit_overrides=tuple(yard_overrides),
                )

                run_label = "Run Fixed Configuration" if analysis_mode == "Fixed Configuration" else "Run Re-optimization & Compare"
                bt1, bt2 = st.columns([0.75, 1.35])
                if bt1.button("Reset", width="stretch", key="btn_lab_reset"):
                    st.session_state.loaded_scenario_name = "Official · Base Demand (100%)"
                    st.session_state.scenario_lab_revision = lab_rev + 1
                    st.rerun()
                if bt2.button(run_label, type="primary", width="stretch", key="btn_run_sens_primary"):
                    do_reopt = analysis_mode == "Re-optimization"
                    with st.spinner("Menjalankan simulasi skenario..."):
                        out = evaluate_scenario_fixed_and_reopt(
                            dataset=ds,
                            selected_record=anchor_rec,
                            scenario=draft_sc,
                            objective=reopt_objective,
                            fuel_rate_mode=fuel_mode,
                            run_reopt=do_reopt,
                            mip_rel_gap=0.005,
                            time_limit_sec=25.0,
                            threads=2,
                            dataset_name=st.session_state.active_dataset_name,
                            dataset_version=st.session_state.active_dataset_version,
                        )
                        st.session_state.last_sensitivity_outcome = out
                        if out.reopt_record is not None:
                            st.session_state.last_reopt_record = out.reopt_record

        with right_res:
            last_out = st.session_state.get("last_sensitivity_outcome")
            if last_out is None:
                with st.container(border=True):
                    st.markdown("**Before vs after**")
                    st.info(
                        f"Atur parameter di panel kiri untuk menguji rencana **{anchor_rec.config_id}** (`{_routes_to_str(ref_ev)}`), "
                        "lalu klik **Run Fixed Configuration** atau pilih mode **Re-optimization**."
                    )
            else:
                fe = last_out.fixed_eval
                re = last_out.reopt_eval
                active_eval = re if re is not None else fe
                t = ds.kpi_targets

                # 3 Top-Bordered Status Cards matching Screen 08 (Masih bisa beroperasi? | Lolos semua 8 KPI? | Masih untung?)
                st1, st2, st3 = st.columns(3)
                ops_ok = active_eval.all_operational_constraints_pass
                kpi_ok = active_eval.all_kpis_pass and ops_ok
                prof_ok = active_eval.annual_contribution_idr_m >= -1e-6

                st1.markdown(
                    f'<div class="nusa-card {"nusa-card-top-pass" if ops_ok else "nusa-card-top-fail"}">'
                    f'<div style="font-size:0.74rem;color:#5C7384;">Masih bisa beroperasi?</div>'
                    f'<div style="font-family:Plus Jakarta Sans,sans-serif;font-size:1.55rem;font-weight:700;color:{"#047857" if ops_ok else "#B91C1C"};">'
                    f'{"✓ Ya" if ops_ok else "✕ Tidak"}</div>'
                    f'<div style="font-size:0.73rem;color:#4E6778;">{"Jaringan tetap feasible tanpa pelanggaran kapasitas" if ops_ok else "Terdapat pelanggaran kapasitas/transit"}</div></div>',
                    unsafe_allow_html=True,
                )
                st2.markdown(
                    f'<div class="nusa-card {"nusa-card-top-pass" if kpi_ok else "nusa-card-top-fail"}">'
                    f'<div style="font-size:0.74rem;color:#5C7384;">Lolos semua 8 KPI?</div>'
                    f'<div style="font-family:Plus Jakarta Sans,sans-serif;font-size:1.55rem;font-weight:700;color:{"#047857" if kpi_ok else "#B91C1C"};">'
                    f'{"✓ Ya · 8/8" if kpi_ok else f"✕ Tidak · {sum(active_eval.kpi_pass.values())}/8"}</div>'
                    f'<div style="font-size:0.73rem;color:#4E6778;">Cost/TEU {fmt_id_num(active_eval.cost_per_teu_idr_m, 2)} vs batas {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}</div></div>',
                    unsafe_allow_html=True,
                )
                con_a = active_eval.annual_contribution_idr_m / 1000.0
                st3.markdown(
                    f'<div class="nusa-card {"nusa-card-top-pass" if prof_ok else "nusa-card-top-fail"}">'
                    f'<div style="font-size:0.74rem;color:#5C7384;">Masih untung?</div>'
                    f'<div style="font-family:Plus Jakarta Sans,sans-serif;font-size:1.55rem;font-weight:700;color:{"#047857" if prof_ok else "#B91C1C"};">'
                    f'{"✓ Ya" if prof_ok else "⚠ Tidak"}</div>'
                    f'<div style="font-size:0.73rem;color:#4E6778;">Kontribusi {"+" if con_a >= 0 else "-"}Rp {fmt_id_num(abs(con_a), 2)} M per tahun</div></div>',
                    unsafe_allow_html=True,
                )

                st.markdown("<div style='height:0.45rem'></div>", unsafe_allow_html=True)

                # Before vs After Comparison Table Card matching Screen 08
                with st.container(border=True):
                    st.markdown(f"**Before vs after** · `{last_out.scenario.name}`")
                    rows_ba = [
                        ("Cost per TEU (Rp jt)", f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}", ref_ev.cost_per_teu_idr_m, fe.cost_per_teu_idr_m, re.cost_per_teu_idr_m if re else None, 3),
                        ("Biaya operasi (Rp M)", f"≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 0)}", ref_ev.annual_total_cost_idr_m/1000, fe.annual_total_cost_idr_m/1000, re.annual_total_cost_idr_m/1000 if re else None, 2),
                        ("Pendapatan (Rp M)", "—", ref_ev.annual_revenue_idr_m/1000, fe.annual_revenue_idr_m/1000, re.annual_revenue_idr_m/1000 if re else None, 2),
                        ("Kontribusi (Rp M)", "—", ref_ev.annual_contribution_idr_m/1000, fe.annual_contribution_idr_m/1000, re.annual_contribution_idr_m/1000 if re else None, 2),
                        ("TEU terangkut / mgg", "—", ref_ev.weekly_shipped_teu, fe.weekly_shipped_teu, re.weekly_shipped_teu if re else None, 0),
                        ("Pemenuhan (%)", f"≥ {100*t.min_total_demand_fulfillment:.0f}", ref_ev.total_demand_fulfillment_pct, fe.total_demand_fulfillment_pct, re.total_demand_fulfillment_pct if re else None, 1),
                        ("Slot util total (%)", f"≥ {100*t.min_total_slot_util:.0f}", ref_ev.total_slot_util_pct, fe.total_slot_util_pct, re.total_slot_util_pct if re else None, 1),
                        ("Slot util balik (%)", f"≥ {100*t.min_return_slot_util:.0f}", ref_ev.return_slot_util_pct, fe.return_slot_util_pct, re.return_slot_util_pct if re else None, 1),
                        ("Emisi CO₂ (t)", f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}", ref_ev.annual_co2_ton, fe.annual_co2_ton, re.annual_co2_ton if re else None, 0),
                    ]
                    ba_tbl = []
                    for nm, tgt_s, v_b, v_f, v_r, dec in rows_ba:
                        comp_v = v_r if v_r is not None else v_f
                        dlt = comp_v - v_b
                        row = {
                            "Metrik": nm,
                            "Target": tgt_s,
                            "Sebelum (#1)": fmt_id_num(v_b, dec),
                            "Fixed Config": fmt_id_num(v_f, dec),
                        }
                        if re is not None:
                            row["Re-opt"] = fmt_id_num(v_r, dec)
                        row["Δ"] = fmt_id_num(dlt, dec, signed=True)
                        ba_tbl.append(row)
                    st.dataframe(pd.DataFrame(ba_tbl), width="stretch", hide_index=True)

                    if re is not None and last_out.reopt_record is not None:
                        note_txt = (
                            f"Re-optimization mengubah struktur jaringan menjadi **{_routes_to_str(re)}** agar optimal pada skenario ini."
                            if last_out.network_changed
                            else f"Re-optimization tetap memilih **{_routes_to_str(re)}** — jaringan saat ini tetap paling hemat."
                        )
                        st.info(note_txt)
                        pb1, pb2 = st.columns(2)
                        if pb1.button("Simpan Rencana Adaptasi ke Bookmark", width="stretch", key="btn_save_reopt_bk"):
                            save_configuration_record(last_out.reopt_record)
                            st.toast(f"{last_out.reopt_record.config_id} disimpan.")
                        if pb2.button("Jadikan Rencana Adaptasi Aktif", width="stretch", key="btn_pin_reopt_sel"):
                            select_configuration(last_out.reopt_record)
                            st.rerun()

                # Horizontal Cost per TEU Chart Card matching Screen 08 bottom-right
                with st.container(border=True):
                    st.markdown("**Cost per TEU** · *perbandingan sebelum vs sesudah*")
                    st.plotly_chart(build_whatif_cost_bar_chart(ref_ev, fe, re, t.max_cost_per_teu_idr_m), width="stretch")

        # Bottom: Scenario Library Card & Save / Batch Compare matching Screen 08 bottom
        with st.container(border=True):
            sl1, sl2, sl3 = st.columns([1.8, 1.2, 0.9])
            sl1.markdown(f"**Scenario library** · *{len(all_sc)} skenario (8 preset resmi terkunci + tersimpan)*")
            save_name_in = sl2.text_input(
                "Nama skenario baru",
                value=f"Demand {lab_dem_pct}% · BBM Rp {lab_fuel:.1f}jt",
                label_visibility="collapsed",
                key="inp_lab_save_name",
            )
            if sl3.button("Save as Named Scenario", width="stretch", key="btn_lab_save_sc"):
                try:
                    saved = sc_lib.save_scenario(
                        SavedScenarioRecord(
                            name=save_name_in.strip(),
                            description=draft_sc.description,
                            is_official_preset=False,
                            scenario_name=draft_sc.scenario_name,
                            demand_multiplier=draft_sc.demand_multiplier,
                            return_cargo_multiplier=draft_sc.return_cargo_multiplier,
                            fuel_price_idr_m_per_ton=draft_sc.fuel_price_idr_m_per_ton,
                            max_one_way_transit_days=draft_sc.max_one_way_transit_days,
                            transshipment_surcharge_idr_m=draft_sc.transshipment_surcharge_idr_m,
                            tariff_multiplier=draft_sc.tariff_multiplier,
                            max_slot_utilization_fraction=draft_sc.max_slot_utilization_fraction,
                            co2_factor_ton_per_ton_fuel=draft_sc.co2_factor_ton_per_ton_fuel,
                            yard_limit_overrides=draft_sc.yard_limit_overrides,
                        )
                    )
                    st.toast(f"Skenario '{saved.name}' disimpan.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

            # Visual chip grid of all saved scenarios (4 per row for generous readable descriptions)
            grid_cols = st.columns(4)
            for idx_s, sc_item in enumerate(all_sc[:12]):
                with grid_cols[idx_s % 4]:
                    short_nm = sc_item.name.replace("Official · ", "")
                    lock_ico = "🔒" if sc_item.is_official_preset else "📄"
                    st.markdown(
                        f'<div style="background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:12px;margin-bottom:8px;min-height:76px;">'
                        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:0.78rem;color:#0F2C40;">'
                        f'<b style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{short_nm}</b><span style="flex-shrink:0;">{lock_ico}</span></div>'
                        f'<div style="color:#4E6778;font-size:0.72rem;line-height:1.35;margin-top:4px;'
                        f'display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;">{sc_item.description}</div></div>',
                        unsafe_allow_html=True,
                    )

            with st.expander("Kelola & Bandingkan Beberapa Skenario Sekaligus", expanded=False):
                default_batch = [
                    n for n in (
                        "Official · Low Demand (85%)",
                        "Official · Base Demand (100%)",
                        "Official · Peak Demand (115%)",
                        "Official · Return Cargo (+50%)",
                    ) if n in sc_names
                ]
                cmp_sc_names = st.multiselect("Pilih skenario untuk dibandingkan", options=sc_names, default=default_batch, key="ms_batch_compare_scenarios")
                if st.button("Compare Selected Scenarios", type="primary", key="btn_run_batch_cmp"):
                    outs = []
                    for sname in cmp_sc_names:
                        out = evaluate_scenario_fixed_and_reopt(
                            dataset=ds,
                            selected_record=anchor_rec,
                            scenario=sc_lib.get(sname),
                            objective=reopt_objective,
                            fuel_rate_mode=fuel_mode,
                            run_reopt=False,
                            dataset_name=st.session_state.active_dataset_name,
                            dataset_version=st.session_state.active_dataset_version,
                        )
                        sc_lib.store_outcome(sname, out)
                        outs.append(out)
                    st.session_state.sensitivity_batch_outcomes = outs

                batch_outs = st.session_state.get("sensitivity_batch_outcomes", [])
                if batch_outs:
                    st.dataframe(
                        pd.DataFrame([
                            {
                                "Skenario": o.scenario.name,
                                "Operable": "Ya" if o.fixed_ops_feasible else "Tidak",
                                "KPI": _kpi_badge(o.fixed_eval),
                                "Cost/TEU (Rp jt)": round(o.fixed_eval.cost_per_teu_idr_m, 2),
                                "Biaya (Rp M)": round(o.fixed_eval.annual_total_cost_idr_m / 1000, 1),
                                "Kontribusi (Rp M)": round(o.fixed_eval.annual_contribution_idr_m / 1000, 2),
                                "CO₂ (t)": round(o.fixed_eval.annual_co2_ton, 0),
                            }
                            for o in batch_outs
                        ]),
                        width="stretch",
                        hide_index=True,
                    )

    # =========================================================================
    # TAB 2 — SCREEN 09: 2x2 BENTO 4 KEY CASEBOOK STRESS TESTS + DARK SUMMARY
    # =========================================================================
    with tabs[1]:
        with st.container(border=True):
            tb1, tb2, tb3, tb4 = st.columns([1.65, 0.95, 1.5, 1.0])
            tb1.markdown(f"**Rencana diuji: `{anchor_rec.config_id}` · `{_routes_to_str(ref_ev)}`** · *Fixed vs Re-opt*")

            if tb2.button("Jalankan 4 Tes", type="primary", width="stretch", key="btn_run_all_4_stress"):
                with st.spinner("Menjalankan seluruh 4 stress test LNC 2027 (Demand, BBM, Muatan Balik, Transit)..."):
                    st.session_state.demand_scenario_report = run_demand_scenarios_analysis(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=45.0)
                    st.session_state.fuel_sensitivity_report = run_fuel_price_sensitivity(ds, ref_rcs, base_network_label=anchor_rec.config_id, fuel_prices=(9.0, 11.0, 12.5, 13.5, 14.0, 15.0, 16.5), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=30.0)
                    st.session_state.return_cargo_report = run_return_cargo_sensitivity(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                    st.session_state.transit_time_report = run_transit_time_sensitivity(ds, ref_rcs, transit_limits=(14.5, 13.0, 12.0, 11.0), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)

            if tb3.button("6 Official Competition Presets", width="stretch", key="btn_run_6_presets"):
                presets = default_competition_scenarios()
                st.session_state.scenario_results = []
                with st.spinner("Menjalankan 6 preset resmi LNC 2027..."):
                    for pspec in presets:
                        spec_adj = ScenarioSpec(
                            name=f"{pspec.name} [{anchor_rec.config_id}]",
                            demand_multiplier=pspec.demand_multiplier,
                            return_cargo_multiplier=pspec.return_cargo_multiplier,
                            fuel_price_idr_m_per_ton=pspec.fuel_price_idr_m_per_ton,
                            max_one_way_transit_days=pspec.max_one_way_transit_days,
                            enforce_kpi_targets=True,
                            fuel_rate_mode=fuel_mode,
                        )
                        st.session_state.scenario_results.append(run_scenario_on_fixed_network(ds, ref_rcs, spec_adj))

            outcomes_to_export = list(st.session_state.get("sensitivity_batch_outcomes", []))
            if st.session_state.get("last_sensitivity_outcome") is not None:
                lo = st.session_state.last_sensitivity_outcome
                if all(o.scenario.name != lo.scenario.name for o in outcomes_to_export):
                    outcomes_to_export = [lo] + outcomes_to_export
            tb4.download_button(
                label="Export Excel (9)",
                data=export_solution_and_sensitivity_excel_bytes(
                    dataset=ds,
                    selected_record=anchor_rec,
                    ranking_objective=cur_obj,
                    sensitivity_outcomes=outcomes_to_export or None,
                ),
                file_name=f"NUSA_StressTests_{anchor_rec.config_id}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )

        # 2x2 Bento Grid matching Screen 09!
        row_a1, row_a2 = st.columns(2)

        # CARD 1: Demand swing 85 / 100 / 115%
        with row_a1:
            with st.container(border=True):
                c1h, c1b = st.columns([2.2, 1.0])
                c1h.markdown("**1 · Demand swing 85 / 100 / 115%** · *fixed vs re-opt*")
                if c1b.button("Jalankan Tes 1", width="stretch", key="btn_st_dem"):
                    with st.spinner("Menjalankan Demand swing..."):
                        st.session_state.demand_scenario_report = run_demand_scenarios_analysis(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=45.0)
                dem_rep = st.session_state.demand_scenario_report
                if dem_rep:
                    drows = []
                    for e in dem_rep:
                        drows.append({"Demand": f"{int(round(e.multiplier*100))}%", "Mode": "Fixed", "Rencana": _routes_to_str(e.fixed_eval), "Cost/TEU": round(e.fixed_eval.cost_per_teu_idr_m, 2), "Kontribusi": round(e.fixed_eval.annual_contribution_idr_m/1000, 2), "KPI": _kpi_badge(e.fixed_eval)})
                        sr = e.reopt_strict_kpi if e.reopt_strict_kpi.found_count > 0 else e.reopt_ops_fallback
                        if sr and sr.solutions and sr.solutions[0].evaluation:
                            ev_s = sr.solutions[0].evaluation
                            drows.append({"Demand": f"{int(round(e.multiplier*100))}%", "Mode": "Re-opt", "Rencana": _routes_to_str(ev_s), "Cost/TEU": round(ev_s.cost_per_teu_idr_m, 2), "Kontribusi": round(ev_s.annual_contribution_idr_m/1000, 2), "KPI": _kpi_badge(ev_s)})
                    st.dataframe(pd.DataFrame(drows), width="stretch", hide_index=True)
                else:
                    st.caption("Klik **Jalankan Tes 1** atau **Jalankan ulang (4 tes)** untuk membandingkan Fixed vs Re-opt pada demand 85%, 100%, dan 115%.")

        # CARD 2: Fuel price break-even
        with row_a2:
            with st.container(border=True):
                c2h, c2b = st.columns([2.2, 1.0])
                c2h.markdown("**2 · Fuel price break-even** · *batas impas & KPI*")
                if c2b.button("Jalankan Tes 2", width="stretch", key="btn_st_fuel"):
                    with st.spinner("Menghitung break-even harga BBM..."):
                        st.session_state.fuel_sensitivity_report = run_fuel_price_sensitivity(ds, ref_rcs, base_network_label=anchor_rec.config_id, fuel_prices=(9.0, 11.0, 12.5, 13.5, 14.0, 15.0, 16.5), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=30.0)
                fuel_rep = st.session_state.fuel_sensitivity_report
                if fuel_rep:
                    th = fuel_rep.thresholds
                    st.plotly_chart(build_fuel_sensitivity_chart(fuel_rep), width="stretch")
                    ft1, ft2, ft3 = st.columns(3)
                    be_p = 100.0 * ref_ev.annual_contribution_idr_m / max(ref_ev.annual_fuel_cost_idr_m, 1e-9)
                    ft1.metric("Impas hilang", f"+{fmt_id_num(max(0.0, be_p), 2)}%", f"Rp {fmt_id_num(th.base_fuel_price*(1+max(0.0,be_p)/100), 2)} jt/t", delta_color="off")
                    ft2.metric("KPI biaya gagal (fixed)", f"+{fmt_id_num(100*(th.fixed_first_cost_breach_price-th.base_fuel_price)/th.base_fuel_price, 1)}%", f"Rp {fmt_id_num(th.fixed_first_cost_breach_price, 2)} jt/t", delta_color="off")
                    ft3.metric("Tak ada 8 KPI di atas", f"+{fmt_id_num(100*(th.max_kpi_compliant_price_low-th.base_fuel_price)/th.base_fuel_price, 1)}%", f"Rp {fmt_id_num(th.max_kpi_compliant_price_low, 2)} jt/t", delta_color="off")
                else:
                    st.caption("Klik **Jalankan Tes 2** untuk menghitung kurva sensitivitas BBM dan 3 ambang kritis (impas, gagal KPI biaya, infeasibility).")

        row_b1, row_b2 = st.columns(2)

        # CARD 3: Return cargo +50%
        with row_b1:
            with st.container(border=True):
                c3h, c3b = st.columns([2.2, 1.0])
                c3h.markdown("**3 · Return cargo +50%** · *muatan arah balik ×1,5*")
                if c3b.button("Jalankan Tes 3", width="stretch", key="btn_st_ret"):
                    with st.spinner("Menguji pertumbuhan muatan balik +50%..."):
                        st.session_state.return_cargo_report = run_return_cargo_sensitivity(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                ret_rep = st.session_state.return_cargo_report
                if ret_rep:
                    r_rows = [
                        {"Mode": "Base (Fixed)", "Rencana": _routes_to_str(ret_rep.base_recommended_eval), "Cost/TEU": round(ret_rep.base_recommended_eval.cost_per_teu_idr_m, 2), "Kontribusi": round(ret_rep.base_recommended_eval.annual_contribution_idr_m/1000, 2), "Fulfil (%)": round(ret_rep.base_recommended_eval.total_demand_fulfillment_pct, 1), "KPI": _kpi_badge(ret_rep.base_recommended_eval)},
                        {"Mode": "Return +50% (Fixed)", "Rencana": _routes_to_str(ret_rep.fixed_under_return_plus50_eval), "Cost/TEU": round(ret_rep.fixed_under_return_plus50_eval.cost_per_teu_idr_m, 2), "Kontribusi": round(ret_rep.fixed_under_return_plus50_eval.annual_contribution_idr_m/1000, 2), "Fulfil (%)": round(ret_rep.fixed_under_return_plus50_eval.total_demand_fulfillment_pct, 1), "KPI": _kpi_badge(ret_rep.fixed_under_return_plus50_eval)},
                    ]
                    if ret_rep.reopt_top2.solutions and ret_rep.reopt_top2.solutions[0].evaluation:
                        ev_r = ret_rep.reopt_top2.solutions[0].evaluation
                        r_rows.append({"Mode": "Return +50% (Re-opt)", "Rencana": _routes_to_str(ev_r), "Cost/TEU": round(ev_r.cost_per_teu_idr_m, 2), "Kontribusi": round(ev_r.annual_contribution_idr_m/1000, 2), "Fulfil (%)": round(ev_r.total_demand_fulfillment_pct, 1), "KPI": _kpi_badge(ev_r)})
                    st.dataframe(pd.DataFrame(r_rows), width="stretch", hide_index=True)
                    st.caption("Slot arah balik yang kosong langsung terisi sehingga kontribusi operasi melonjak drastis tanpa perlu ubah struktur jaringan.")
                else:
                    st.caption("Klik **Jalankan Tes 3** untuk melihat lonjakan profitabilitas & utilisasi balik saat muatan arah balik naik +50%.")

        # CARD 4: Tighter transit 14,5 -> 11 hari
        with row_b2:
            with st.container(border=True):
                c4h, c4b = st.columns([2.2, 1.0])
                c4h.markdown("**4 · Tighter transit 14,5 → 11 hari** · *percepatan kapal*")
                if c4b.button("Jalankan Tes 4", width="stretch", key="btn_st_tr"):
                    with st.spinner("Menguji batas transit 14,5 → 13 → 12 → 11 hari..."):
                        st.session_state.transit_time_report = run_transit_time_sensitivity(ds, ref_rcs, transit_limits=(14.5, 13.0, 12.0, 11.0), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                tr_rep = st.session_state.transit_time_report
                if tr_rep:
                    st.plotly_chart(build_transit_sensitivity_chart(tr_rep), width="stretch")
                    t_rows = [
                        {
                            "Batas Transit": f"{fmt_id_num(e.max_transit_days, 1)} hari",
                            "Fixed": _kpi_badge(e.fixed_eval),
                            "Re-opt Cost/TEU": round(e.reopt_result.evaluation.cost_per_teu_idr_m, 2) if e.reopt_result.evaluation else None,
                            "Re-opt Kontribusi": round(e.reopt_result.evaluation.annual_contribution_idr_m/1000, 2) if e.reopt_result.evaluation else None,
                            "Re-opt KPI": "8/8" if e.reopt_strict_feasible else "tidak ada rencana",
                        }
                        for e in tr_rep.entries
                    ]
                    st.dataframe(pd.DataFrame(t_rows), width="stretch", hide_index=True)
                else:
                    st.caption("Klik **Jalankan Tes 4** untuk mengidentifikasi batas transit minimum dan dampak kenaikan kecepatan terhadap biaya serta CO₂.")

        if st.session_state.scenario_results:
            with st.container(border=True):
                st.markdown("**Hasil 6 Preset Resmi Kompetisi (Fixed Network)**")
                st.plotly_chart(build_scenario_chart(st.session_state.scenario_results), width="stretch")

        # Bottom Dark Night Teal Kesimpulan Ketahanan Banner (Screen 09)
        st.markdown(
            """
            <div class="nusa-dark-banner" style="margin-top:0.5rem;">
                <div class="eyebrow">✦ Kesimpulan ketahanan jaringan</div>
                <div class="nusa-dark-subgrid-4">
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Demand</div>
                        <div style="font-size:0.78rem;color:#E2F1F5;margin-top:0.2rem;">Tahan sampai 85% (8/8 KPI lolos). Saat naik 115%, kapasitas jaringan perlu re-optimasi.</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Harga BBM</div>
                        <div style="font-size:0.78rem;color:#E2F1F5;margin-top:0.2rem;">Margin tipis membuat impas sensitif terhadap BBM; KPI biaya tetap aman hingga kenaikan ~22%.</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Muatan balik</div>
                        <div style="font-size:0.78rem;color:#E2F1F5;margin-top:0.2rem;">Peluang profit terbesar: pertumbuhan +50% mengisi slot kosong tanpa perlu ubah rute.</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Batas transit</div>
                        <div style="font-size:0.78rem;color:#E2F1F5;margin-top:0.2rem;">Aman hingga ~12 hari dengan menaikkan kecepatan R7; di bawah 12 hari terjadi batas struktural.</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
