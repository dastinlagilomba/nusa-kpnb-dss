"""Screens 02-03: NUSA Configuration Explorer (Ranked Plans + Manual Simulator)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import build_topn_tradeoff_scatter
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_card_header,
    render_exception_badge,
    render_nusa_skeleton,
    render_page_banner,
)
from app.components.nusa_map import render_nusa_network_map
from app.state import (
    get_active_dataset_hash,
    get_dataset,
    get_explorer_candidate_pool,
    navigate_to,
    register_explorer_search,
    render_active_dataset_status_banner,
    run_cached_configuration_search,
    save_configuration_record,
    select_configuration,
)
from app.views.manual_sim import render_manual_sim
from kpnb import (
    OBJECTIVE_METADATA,
    ConfigurationRecord,
    ObjectiveMode,
    export_ranking_results_to_excel_bytes,
    filter_and_rank_records,
)

SCENARIO_LABELS = {
    "base": "Base Demand (100%)",
    "low": "Low Demand (85%)",
    "peak": "Peak Demand (115%)",
    "return_plus_50": "Muatan Balik (+50%)",
}


def _format_objective_option(obj: ObjectiveMode) -> str:
    meta = OBJECTIVE_METADATA[obj]
    return f"{meta['label']} ({meta['category']})"


def _classify_family(rec: ConfigurationRecord) -> str:
    rcodes = tuple(sorted(m.route_code for m in rec.evaluation.active_modes))
    if rcodes == ("R2", "R4", "R7", "R8"):
        return "Hybrid"
    if rcodes == ("R1", "R2", "R3", "R4"):
        return "Mainline-Feeder"
    return "Alternatif"


def render_config_explorer() -> None:
    """Render NUSA Configuration Explorer."""
    ds = get_dataset()
    ds_hash = get_active_dataset_hash()

    render_page_banner("Configuration Explorer", "", breadcrumb="Configuration Explorer")
    render_active_dataset_status_banner(show_stale_check=False)

    tab_rank, tab_manual = st.tabs(["1  Ranked Plans", "2  Manual Simulator"])

    # =========================================================================
    # TAB 1: RANKED PLANS
    # =========================================================================
    with tab_rank:
        with st.container(border=True):
            all_objectives = list(ObjectiveMode)
            cur_obj_val = st.session_state.get("explorer_objective", ObjectiveMode.MIN_COST_PER_TEU.value)
            cur_obj = (
                ObjectiveMode(cur_obj_val)
                if cur_obj_val in [o.value for o in all_objectives]
                else ObjectiveMode.MIN_COST_PER_TEU
            )

            c1, c2, c3, c4, c5 = st.columns([1.75, 0.62, 1.08, 1.2, 1.48])
            chosen_obj = c1.selectbox(
                "Ranking Objective",
                options=all_objectives,
                index=all_objectives.index(cur_obj),
                format_func=_format_objective_option,
                key="sel_explorer_objective",
            )
            obj_meta = OBJECTIVE_METADATA[chosen_obj]

            top_n = int(
                c2.number_input(
                    "Top-N Results",
                    min_value=1,
                    max_value=50,
                    value=int(st.session_state.get("explorer_top_n", 20)),
                    step=1,
                    key="inp_explorer_top_n",
                )
            )

            scenario_keys = list(SCENARIO_LABELS.keys())
            cur_scen = st.session_state.get("explorer_scenario", "base")
            chosen_scenario = c3.selectbox(
                "Skenario Demand",
                options=scenario_keys,
                index=scenario_keys.index(cur_scen) if cur_scen in scenario_keys else 0,
                format_func=lambda k: SCENARIO_LABELS[k],
                key="sel_explorer_scenario",
            )

            c4.markdown("<div style='height: 28px'></div>", unsafe_allow_html=True)
            only_8_kpi = c4.toggle(
                "Hanya lolos 8/8 KPI",
                value=(st.session_state.get("explorer_feasibility_scope", "kpi_compliant_only") == "kpi_compliant_only"),
                key="tog_explorer_only_8kpi",
            )
            search_scope = "kpi_compliant_only" if only_8_kpi else "all_operationally_feasible"

            c5.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
            generate_clicked = c5.button(
                "Generate Configurations",
                type="primary",
                width="stretch",
                key="btn_generate_configs",
            )

            with st.expander("Pengaturan solver", expanded=False):
                a1, a2 = st.columns([1.6, 0.9])
                mode_lbl = a1.selectbox(
                    "Mode pencarian",
                    options=["Hybrid bounded (cepat)", "Exact MILP (0.00% gap)"],
                    index=0,
                    key="sel_explorer_algo_mode",
                )
                is_strict = mode_lbl.startswith("Exact")
                search_mode = "exact_milp" if is_strict else "hybrid_bounded"

                budget_sec = float(
                    a2.selectbox(
                        "Batas waktu",
                        options=[20, 35, 60],
                        index=1,
                        format_func=lambda s: f"{s} dtk",
                        key="sel_explorer_budget",
                    )
                )

        if generate_clicked:
            st.session_state.explorer_objective = chosen_obj.value
            st.session_state.explorer_top_n = top_n
            st.session_state.explorer_scenario = chosen_scenario
            st.session_state.explorer_feasibility_scope = search_scope

            with st.spinner(f"Mencari hingga {top_n} rencana terbaik..."):
                try:
                    summary = run_cached_configuration_search(
                        objective=chosen_obj,
                        top_n=top_n,
                        scenario_name=chosen_scenario,
                        feasibility_scope=search_scope,
                        search_mode=search_mode,
                        mip_rel_gap=0.0 if is_strict else 0.005,
                        per_subproblem_time_limit_sec=min(budget_sec, 30.0) if is_strict else 5.0,
                        total_time_budget_sec=budget_sec,
                        bypass_cache=False,
                    )
                    register_explorer_search(summary)
                except Exception as exc:
                    st.error(f"Gagal menyusun peringkat ({exc}).")
                    return

        summary = st.session_state.get("explorer_search_summary")
        if summary is None:
            st.markdown(
                render_nusa_skeleton(
                    lines=4,
                    height_px=156,
                    note="Klik Generate Configurations untuk menyusun peringkat rencana jaringan.",
                ),
                unsafe_allow_html=True,
            )
        else:
            if summary.objective != chosen_obj or summary.scenario_name != chosen_scenario or summary.dataset_hash != ds_hash:
                st.warning("Parameter berubah. Klik Generate Configurations untuk memperbarui peringkat.")

            st.markdown(
                f'<div style="font-size:var(--fs-sm);color:#4E6778;margin:4px 0 10px 2px;">'
                f'<b>{summary.found_count}</b> konfigurasi unik ({summary.kpi_compliant_count} lolos 8/8 KPI), selesai dalam {fmt_id_num(summary.execution_time_sec, 1)} dtk.'
                f'</div>',
                unsafe_allow_html=True,
            )

            feas_filter = "KPI-Compliant Only" if only_8_kpi else "All Operationally Feasible"
            pool = get_explorer_candidate_pool()
            ranked_records = filter_and_rank_records(
                pool,
                objective=summary.objective,
                feasibility_filter=feas_filter,
                search_query="",
            )

            if not ranked_records:
                st.warning("Tidak ada konfigurasi yang memenuhi filter ini. Coba matikan opsi Hanya lolos 8/8 KPI.")
            else:
                top1 = ranked_records[0]
                ev1 = top1.evaluation
                s_meta = OBJECTIVE_METADATA[summary.objective]
                fleet_1 = " + ".join(
                    f"{ev1.fleet.by_type[k].required}{k}"
                    for k in ("L", "M", "S")
                    if k in ev1.fleet.by_type and ev1.fleet.by_type[k].required > 0
                )
                con1_b = ev1.annual_contribution_idr_m / 1000.0
                route_dot_cols = {
                    "R1": "#0F2C40",
                    "R2": "#0F2C40",
                    "R3": "#22738C",
                    "R4": "#2FB8B7",
                    "R5": "#1D6F8A",
                    "R6": "#0F2C40",
                    "R7": "#22738C",
                    "R8": "#2FB8B7",
                }
                route_chips_html = "".join(
                    f'<span style="display:inline-flex;align-items:center;gap:5px;background:#F6FAFB;'
                    f'border:1px solid #DCE7EC;border-radius:7px;padding:3px 8px;font-size:var(--fs-sm);'
                    f'font-weight:700;color:#0F2C40;">'
                    f'<span style="width:7px;height:7px;border-radius:50%;background:{route_dot_cols.get(m.route_code, "#22738C")};display:inline-block;"></span>'
                    f'{m.route_code} <span style="font-weight:500;color:#4E6778;">{m.vessel_type}</span></span>'
                    for m in sorted(ev1.active_modes, key=lambda x: x.route_code)
                )

                # Adapt lead metric to active ranking objective
                if summary.objective == ObjectiveMode.MAX_CONTRIBUTION:
                    lead_val = f"{'+' if con1_b >= 0 else '-'}Rp {fmt_id_num(abs(con1_b), 2)} M"
                    lead_unit = "kontribusi / thn"
                elif summary.objective == ObjectiveMode.MIN_CO2_EMISSIONS:
                    lead_val = fmt_id_num(ev1.annual_co2_ton, 0)
                    lead_unit = "t CO₂ / thn"
                elif summary.objective == ObjectiveMode.MIN_EMISSION_INTENSITY:
                    lead_val = fmt_id_num(ev1.emission_intensity_kg_per_teu_km, 3)
                    lead_unit = "kg CO₂/TEU-km"
                elif summary.objective == ObjectiveMode.MAX_REVENUE:
                    lead_val = f"Rp {fmt_id_num(ev1.annual_revenue_idr_m / 1000.0, 1)} M"
                    lead_unit = "pendapatan / thn"
                elif summary.objective == ObjectiveMode.MIN_TOTAL_COST:
                    lead_val = f"Rp {fmt_id_num(ev1.annual_total_cost_idr_m / 1000.0, 1)} M"
                    lead_unit = "biaya / thn"
                elif summary.objective == ObjectiveMode.MAX_DEMAND_FULFILLMENT:
                    lead_val = f"{fmt_id_num(ev1.total_demand_fulfillment_pct, 1)}%"
                    lead_unit = "pemenuhan"
                elif summary.objective == ObjectiveMode.MAX_TOTAL_SLOT_UTIL:
                    lead_val = f"{fmt_id_num(ev1.total_slot_util_pct, 1)}%"
                    lead_unit = "slot util total"
                elif summary.objective == ObjectiveMode.MAX_RETURN_SLOT_UTIL:
                    lead_val = f"{fmt_id_num(ev1.return_slot_util_pct, 1)}%"
                    lead_unit = "slot util balik"
                else:
                    lead_val = f"Rp {fmt_id_num(ev1.cost_per_teu_idr_m, 2)} jt"
                    lead_unit = "/ TEU"

                diff_chip = ""
                if len(ranked_records) >= 2:
                    ev2 = ranked_records[1].evaluation
                    d_cost = (ev1.cost_per_teu_idr_m - ev2.cost_per_teu_idr_m) * 1000.0
                    co2_rel = 100.0 * (ev1.annual_co2_ton - ev2.annual_co2_ton) / max(ev2.annual_co2_ton, 1e-9)
                    cost_s = f"{fmt_id_num(d_cost, 0, signed=True)} rb/TEU"
                    co2_s = f"{fmt_id_num(co2_rel, 1, signed=True)}% CO₂"
                    c_col = "#047857" if d_cost <= 0 else "#4E6778"
                    e_col = "#047857" if co2_rel <= 0 else "#4E6778"
                    diff_chip = (
                        f'<div style="font-size:var(--fs-sm);color:#4E6778;margin-top:2px;">'
                        f'vs #2: <b style="color:{c_col};">{cost_s}</b> · <b style="color:{e_col};">{co2_s}</b></div>'
                    )

                h_l, h_r = st.columns([1.56, 1.0])
                with h_l:
                    with st.container(border=True):
                        wl, wr = st.columns([1.14, 1.12])
                        with wl:
                            top1_ex = "" if top1.kpi_compliant else render_exception_badge(f"{sum(ev1.kpi_pass.values())}/8 KPI", level="error")
                            card_html = (
                                f'{render_card_header("Rencana #1", meta=f"{sum(ev1.kpi_pass.values())}/8 KPI" if top1.kpi_compliant else "", exception_html=top1_ex)}'
                                f'<div style="margin-bottom:10px;">'
                                f'<div><span class="nusa-hero-num">{lead_val}</span>'
                                f'<span class="nusa-hero-unit">{lead_unit}</span></div>'
                                f'{diff_chip}'
                                f'</div>'
                                f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;">{route_chips_html}</div>'
                                f'<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 12px;'
                                f'background:#F6FAFB;border:1px solid #E4EEF2;border-radius:10px;padding:10px 12px;margin-bottom:12px;">'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Cost/TEU</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.cost_per_teu_idr_m, 2)} jt</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Biaya / thn</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.annual_total_cost_idr_m/1000, 1)} M</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Kontribusi</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);font-variant-numeric:tabular-nums;white-space:nowrap;color:{"#047857" if con1_b >= 0 else "#B91C1C"};">{"+" if con1_b >= 0 else "-"}Rp {fmt_id_num(abs(con1_b), 2)} M</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Emisi CO₂</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.annual_co2_ton, 0)} t</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Armada</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;white-space:nowrap;">{fleet_1}</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Pemenuhan</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.total_demand_fulfillment_pct, 1)}%</div></div>'
                                f'</div>'
                            )
                            st.markdown(card_html, unsafe_allow_html=True)
                            wb1, wb2 = st.columns([1.15, 1.0])
                            if wb1.button("Lihat Detail", type="primary", width="stretch", key="btn_exp_top1_detail"):
                                select_configuration(top1)
                                navigate_to("Solution Detail")
                            if wb2.button("Pilih Aktif", width="stretch", key="btn_exp_top1_pin"):
                                select_configuration(top1)
                                st.toast(f"{top1.config_id} dipilih sebagai rencana aktif.")
                                st.rerun()
                        with wr:
                            render_nusa_network_map(
                                ds,
                                ev1,
                                mode="mini",
                                show_inactive_default=False,
                                height_px=286,
                            )

                with h_r:
                    with st.container(border=True):
                        st.markdown(
                            render_card_header(f"Trade-off Top-{len(ranked_records)}", meta="Cost/TEU vs CO₂"),
                            unsafe_allow_html=True,
                        )
                        st.plotly_chart(
                            build_topn_tradeoff_scatter(ranked_records, height=256),
                            width="stretch",
                            config={"displayModeBar": False},
                        )

                # Ranking Table Card
                with st.container(border=True):
                    t_top1, t_top2 = st.columns([2.0, 1.0])
                    t_top1.markdown(render_card_header("Ranking rencana", meta=s_meta["label"]), unsafe_allow_html=True)
                    id_query = t_top2.text_input("Filter", placeholder="Filter rute atau ID (mis. R1, R7)", label_visibility="collapsed", key="inp_explorer_search_id")

                    if id_query.strip():
                        filtered_recs = filter_and_rank_records(pool, objective=summary.objective, feasibility_filter=feas_filter, search_query=id_query)
                    else:
                        filtered_recs = ranked_records

                    if not filtered_recs:
                        st.warning("Tidak ada rencana yang cocok dengan filter.")
                    else:
                        base_val_1 = filtered_recs[0].evaluation.cost_per_teu_idr_m
                        tbl_rows = []
                        for idx_r, r in enumerate(filtered_recs, start=1):
                            evr = r.evaluation
                            d_vs_1 = evr.cost_per_teu_idr_m - base_val_1
                            flt = " + ".join(f"{fb.required}{k}" for k, fb in sorted(evr.fleet.by_type.items()) if fb.required > 0)
                            tbl_rows.append(
                                {
                                    "#": f"#{idx_r}",
                                    "ID": r.config_id,
                                    "Rute & Mode": r.route_summary,
                                    "Family": _classify_family(r),
                                    "Kapal": flt,
                                    "Cost/TEU (Rp jt)": round(evr.cost_per_teu_idr_m, 3),
                                    "Selisih vs #1": "-" if idx_r == 1 else f"{d_vs_1:+.3f}",
                                    "Biaya (Rp M)": round(evr.annual_total_cost_idr_m / 1000.0, 1),
                                    "Kontribusi (Rp M)": round(evr.annual_contribution_idr_m / 1000.0, 2),
                                    "CO₂ (t)": round(evr.annual_co2_ton, 0),
                                    "Fulfil (%)": round(evr.total_demand_fulfillment_pct, 1),
                                    "KPI": f"{sum(evr.kpi_pass.values())}/8",
                                }
                            )
                        st.dataframe(pd.DataFrame(tbl_rows), width="stretch", hide_index=True)

                        rec_by_id = {r.config_id: r for r in filtered_recs}
                        ranked_ids = [r.config_id for r in filtered_recs]
                        sel_rec: ConfigurationRecord | None = st.session_state.get("selected_config_record")
                        default_idx = ranked_ids.index(sel_rec.config_id) if (sel_rec is not None and sel_rec.config_id in ranked_ids) else 0

                        ac1, ac2, ac3, ac4 = st.columns([2.0, 1.15, 1.0, 1.15])
                        pick_id = ac1.selectbox(
                            "Pilih rencana",
                            options=ranked_ids,
                            index=default_idx,
                            format_func=lambda cid: f"#{ranked_ids.index(cid) + 1} {cid} (Rp {fmt_id_num(rec_by_id[cid].evaluation.cost_per_teu_idr_m, 3)} jt) | {rec_by_id[cid].route_summary}",
                            key="sel_explorer_action_cfg",
                        )
                        picked_rec = rec_by_id[pick_id]

                        ac2.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
                        if ac2.button("Select Configuration", type="primary", width="stretch", key="btn_explorer_select_cfg"):
                            select_configuration(picked_rec)
                            st.toast(f"{picked_rec.config_id} dipilih sebagai rencana aktif.")
                            st.rerun()

                        ac3.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
                        if ac3.button("Inspect Full Plan", width="stretch", key="btn_explorer_view_detail"):
                            select_configuration(picked_rec)
                            navigate_to("Solution Detail")

                        xlsx_bytes = export_ranking_results_to_excel_bytes(
                            dataset=ds,
                            records=filtered_recs,
                            search_summary=summary,
                            objective=summary.objective,
                        )
                        ac4.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
                        ac4.download_button(
                            label="Export Excel (5)",
                            data=xlsx_bytes,
                            file_name=f"NUSA_Ranking_{summary.objective.value}.xlsx",
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            width="stretch",
                        )

                # Side-by-Side Comparison
                if len(ranked_records) >= 2:
                    with st.container(border=True):
                        st.markdown(render_card_header("Perbandingan berdampingan", meta="Nilai terbaik ditandai (terbaik)"), unsafe_allow_html=True)
                        cmp_ids = st.multiselect(
                            "Pilih 2 sampai 4 rencana",
                            options=[r.config_id for r in ranked_records],
                            default=[r.config_id for r in ranked_records[: min(3, len(ranked_records))]],
                            key="ms_explorer_compare_ids",
                        )
                        if len(cmp_ids) >= 2:
                            cmap = {r.config_id: r for r in ranked_records}
                            chosen_recs = [cmap[cid] for cid in cmp_ids]
                            metrics_spec = [
                                ("Rute & mode", lambda e: ", ".join(f"{m.route_code} {m.vessel_type} {m.speed_kn:g}" for m in sorted(e.active_modes, key=lambda x: x.route_code)), None),
                                ("Cost per TEU (Rp jt)", lambda e: e.cost_per_teu_idr_m, "min"),
                                ("Biaya operasi (Rp M)", lambda e: e.annual_total_cost_idr_m / 1000.0, "min"),
                                ("Kontribusi (Rp M)", lambda e: e.annual_contribution_idr_m / 1000.0, "max"),
                                ("Slot util total (%)", lambda e: e.total_slot_util_pct, "max"),
                                ("Slot util balik (%)", lambda e: e.return_slot_util_pct, "max"),
                                ("Pemenuhan (%)", lambda e: e.total_demand_fulfillment_pct, "max"),
                                ("Emisi CO₂ (t)", lambda e: e.annual_co2_ton, "min"),
                                ("Intensitas (kg/TEU-km)", lambda e: e.emission_intensity_kg_per_teu_km, "min"),
                            ]
                            c_rows = []
                            for mlbl, fn, best_dir in metrics_spec:
                                row = {"Metrik": mlbl}
                                raw_vals = [fn(r.evaluation) for r in chosen_recs]
                                best_v = None
                                if best_dir == "min":
                                    best_v = min(raw_vals)
                                elif best_dir == "max":
                                    best_v = max(raw_vals)
                                for r, v in zip(chosen_recs, raw_vals):
                                    col_k = f"#{[x.config_id for x in ranked_records].index(r.config_id) + 1} {r.config_id}"
                                    if isinstance(v, str):
                                        row[col_k] = v
                                    else:
                                        s_v = fmt_id_num(v, 3 if "Intensitas" in mlbl or "Cost" in mlbl else (0 if "CO₂" in mlbl else 2))
                                        is_best = best_v is not None and abs(v - best_v) < 1e-6
                                        row[col_k] = f"{s_v} (terbaik)" if is_best else s_v
                                c_rows.append(row)
                            st.dataframe(pd.DataFrame(c_rows), width="stretch", hide_index=True)
                            if st.button("Simpan ke bookmark", key="btn_explorer_save_cfg"):
                                save_configuration_record(picked_rec)
                                st.toast(f"{picked_rec.config_id} disimpan ke bookmark.")

    # =========================================================================
    # TAB 2: MANUAL SIMULATOR
    # =========================================================================
    with tab_manual:
        render_manual_sim(embedded=True)
