"""Screens 02–03 — NUSA Configuration Explorer (Ranked Plans Top-20 + Manual Simulator)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import build_topn_tradeoff_scatter
from app.components.nusa_map import render_nusa_network_map
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import render_page_banner
from app.state import (
    get_active_dataset_hash,
    get_baseline_evaluation,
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
    build_ranking_table_dataframe,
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
    """Render NUSA Configuration Explorer matching Screens 02 & 03."""
    ds = get_dataset()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)
    ds_hash = get_active_dataset_hash()

    render_page_banner(
        "Configuration Explorer",
        "Bandingkan hingga Top-20 konfigurasi jaringan pelayaran terbaik berdasarkan tujuan bisnis pilihan.",
        breadcrumb="Configuration Explorer",
    )
    render_active_dataset_status_banner(show_stale_check=False)

    tab_rank, tab_manual = st.tabs(["1  Ranked Plans", "2  Manual Simulator"])

    # =========================================================================
    # TAB 1: SCREEN 02 — RANKED PLANS (TOP-20 + TRADE-OFF + COMPARISON)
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

            with st.expander("Advanced options · solver settings", expanded=False):
                a1, a2 = st.columns([1.6, 0.9])
                mode_lbl = a1.selectbox(
                    "Search mode",
                    options=["Hybrid bounded · cepat", "Exact MILP (0.00% gap)"],
                    index=0,
                    key="sel_explorer_algo_mode",
                )
                is_strict = mode_lbl.startswith("Exact")
                search_mode = "exact_milp" if is_strict else "hybrid_bounded"

                budget_sec = float(
                    a2.selectbox(
                        "Batas waktu solver",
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

            with st.spinner(f"Mencari hingga {top_n} rencana terbaik untuk '{obj_meta['label']}'..."):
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
                    st.error(f"Gagal menghasilkan peringkat ({exc}).")
                    return

        summary = st.session_state.get("explorer_search_summary")
        if summary is None:
            st.info("Klik **Generate Configurations** di atas untuk menampilkan peringkat rencana terbaik.")
        else:
            if summary.objective != chosen_obj or summary.scenario_name != chosen_scenario or summary.dataset_hash != ds_hash:
                st.warning("Tujuan bisnis, skenario, atau dataset berubah. Klik **Generate Configurations** untuk memperbarui peringkat.")

            # Compact green status ribbon (matches Screen 02)
            st.markdown(
                f"""
                <div style="display:flex;flex-wrap:wrap;gap:0.75rem;align-items:center;background:#F2FAF7;
                            border:1px solid #C6EFE0;border-radius:10px;padding:0.45rem 0.85rem;margin-bottom:0.75rem;font-size:0.78rem;color:#0F2C40;">
                    <span class="nusa-pill nusa-pill-pass">✓ Selesai {fmt_id_num(summary.execution_time_sec, 1)} dtk</span>
                    <span><b>{summary.found_count}</b> konfigurasi unik ditampilkan</span>
                    <span>· <b>{summary.kpi_compliant_count}</b> lolos 8/8 KPI</span>
                    <span style="color:#5C7384;">· Completeness: <b>{summary.search_completeness.replace('_', ' ')}</b></span>
                </div>
                """,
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
                st.warning("Belum ada konfigurasi yang memenuhi filter saat ini. Coba matikan filter 'Hanya lolos 8/8 KPI'.")
            else:
                # 2-Column Hero Row: Left = #1 Winner Card + Mini Map | Right = Trade-off Top-20 Scatter
                top1 = ranked_records[0]
                ev1 = top1.evaluation
                s_meta = OBJECTIVE_METADATA[summary.objective]
                routes_1 = ", ".join(sorted(m.route_code for m in ev1.active_modes))
                fleet_1 = " + ".join(f"{fb.required}{k}" for k, fb in sorted(ev1.fleet.by_type.items()) if fb.required > 0)
                con1_b = ev1.annual_contribution_idr_m / 1000.0
                diff_note = ""
                if len(ranked_records) >= 2:
                    ev2 = ranked_records[1].evaluation
                    d_cost = (ev2.cost_per_teu_idr_m - ev1.cost_per_teu_idr_m) * 1000.0
                    co2_rel = 100.0 * (ev2.annual_co2_ton - ev1.annual_co2_ton) / max(ev2.annual_co2_ton, 1e-9)
                    diff_note = (
                        f" Selisihnya dengan #2 ({_classify_family(ranked_records[1])}) adalah "
                        f"Rp {fmt_id_num(abs(d_cost), 0)} ribu/TEU dengan emisi {fmt_id_num(abs(co2_rel), 1)}% "
                        f"{'lebih rendah' if co2_rel >= 0 else 'lebih tinggi'}."
                    )

                h_l, h_r = st.columns([1.56, 1.0])
                with h_l:
                    with st.container(border=True, height=376):
                        wl, wr = st.columns([1.14, 1.12])
                        with wl:
                            st.markdown(
                                f"""
                                <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:8px;">
                                    <span class="nusa-pill nusa-pill-dark">#1</span>
                                    <span style="font-size:0.69rem;font-weight:700;color:#22738C;letter-spacing:0.04em;">
                                        PEMENANG · {s_meta['label'].upper()}
                                    </span>
                                    <span class="nusa-pill {'nusa-pill-pass' if top1.kpi_compliant else 'nusa-pill-fail'}">
                                        {sum(ev1.kpi_pass.values())}/8 KPI
                                    </span>
                                </div>
                                <div style="font-size:0.875rem;font-weight:600;color:#0F2C40;line-height:1.45;margin-bottom:12px;">
                                    Jalankan <b>{routes_1}</b> dengan armada <b>{fleet_1}</b>.
                                    Biaya per TEU <b>Rp {fmt_id_num(ev1.cost_per_teu_idr_m, 3)} jt</b>.{diff_note}
                                </div>
                                <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 12px;
                                            background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;
                                            padding:12px;margin-bottom:12px;">
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Cost/TEU</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.cost_per_teu_idr_m, 2)} jt</div>
                                    </div>
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Biaya / thn</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.annual_total_cost_idr_m/1000, 1)} M</div>
                                    </div>
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Kontribusi</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;font-variant-numeric:tabular-nums;white-space:nowrap;color:{'#047857' if con1_b >= 0 else '#B91C1C'};">{'+' if con1_b >= 0 else '-'}Rp {fmt_id_num(abs(con1_b), 2)} M</div>
                                    </div>
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Emisi CO₂</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.annual_co2_ton, 0)} t</div>
                                    </div>
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Armada aktif</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;color:#0F2C40;white-space:nowrap;">{fleet_1}</div>
                                    </div>
                                    <div>
                                        <div style="font-size:0.69rem;color:#4E6778;font-weight:600;">Pemenuhan</div>
                                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:0.92rem;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.total_demand_fulfillment_pct, 1)}%</div>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                            wb1, wb2 = st.columns([1.15, 1.0])
                            if wb1.button("Lihat Detail →", type="primary", width="stretch", key="btn_exp_top1_detail"):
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
                                height_px=328,
                            )

                with h_r:
                    with st.container(border=True, height=376):
                        st.markdown(
                            '<div style="display:flex;justify-content:space-between;align-items:center;">'
                            f'<span style="font-weight:700;font-size:0.94rem;color:#0F2C40;">Trade-off Top-{len(ranked_records)}</span>'
                            '<span style="font-size:0.75rem;color:#4E6778;">Cost/TEU vs CO₂</span></div>',
                            unsafe_allow_html=True,
                        )
                        st.plotly_chart(
                            build_topn_tradeoff_scatter(ranked_records, height=290),
                            width="stretch",
                            config={"displayModeBar": False},
                        )

                # Ranking Table Card
                with st.container(border=True):
                    t_top1, t_top2 = st.columns([2.0, 1.0])
                    t_top1.markdown(f"**Ranking rencana** · *Diurutkan berdasarkan {s_meta['label']}*")
                    id_query = t_top2.text_input("Filter", placeholder="Filter rute/ID (mis. R1, R7)...", label_visibility="collapsed", key="inp_explorer_search_id")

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
                            flt = " · ".join(f"{fb.required}{k}" for k, fb in sorted(evr.fleet.by_type.items()) if fb.required > 0)
                            tbl_rows.append(
                                {
                                    "#": f"#{idx_r}",
                                    "ID": r.config_id,
                                    "Rute & Mode": r.route_summary,
                                    "Family": _classify_family(r),
                                    "Kapal": flt,
                                    "Cost/TEU (Rp jt)": round(evr.cost_per_teu_idr_m, 3),
                                    "Δ vs #1": "—" if idx_r == 1 else f"{d_vs_1:+.3f}",
                                    "Biaya (Rp M)": round(evr.annual_total_cost_idr_m / 1000.0, 1),
                                    "Kontribusi (Rp M)": round(evr.annual_contribution_idr_m / 1000.0, 2),
                                    "CO₂ (t)": round(evr.annual_co2_ton, 0),
                                    "Fulfil (%)": round(evr.total_demand_fulfillment_pct, 1),
                                    "KPI": f"{sum(evr.kpi_pass.values())}/8",
                                }
                            )
                        st.dataframe(pd.DataFrame(tbl_rows), width="stretch", hide_index=True)

                        # Plan Action Strip
                        rec_by_id = {r.config_id: r for r in filtered_recs}
                        ranked_ids = [r.config_id for r in filtered_recs]
                        sel_rec: ConfigurationRecord | None = st.session_state.get("selected_config_record")
                        default_idx = ranked_ids.index(sel_rec.config_id) if (sel_rec is not None and sel_rec.config_id in ranked_ids) else 0

                        ac1, ac2, ac3, ac4 = st.columns([2.0, 1.15, 1.0, 1.15])
                        pick_id = ac1.selectbox(
                            "Pilih Rencana untuk Aksi",
                            options=ranked_ids,
                            index=default_idx,
                            format_func=lambda cid: f"#{ranked_ids.index(cid) + 1} · {cid} — Rp {fmt_id_num(rec_by_id[cid].evaluation.cost_per_teu_idr_m, 3)} jt | {rec_by_id[cid].route_summary}",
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

                # Side-by-Side Comparison (#1 vs #2 vs #3 with ★ best markers matching Screen 02!)
                if len(ranked_records) >= 2:
                    with st.container(border=True):
                        st.markdown("**Perbandingan berdampingan** — ★ terbaik di baris ini")
                        cmp_ids = st.multiselect(
                            "Pilih 2–4 rencana untuk dibandingkan",
                            options=[r.config_id for r in ranked_records],
                            default=[r.config_id for r in ranked_records[: min(3, len(ranked_records))]],
                            key="ms_explorer_compare_ids",
                        )
                        if len(cmp_ids) >= 2:
                            cmap = {r.config_id: r for r in ranked_records}
                            chosen_recs = [cmap[cid] for cid in cmp_ids]
                            metrics_spec = [
                                ("Rute & mode", lambda e: ", ".join(f"{m.route_code} {m.vessel_type}·{m.speed_kn:g}" for m in sorted(e.active_modes, key=lambda x: x.route_code)), None),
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
                                    col_k = f"#{[x.config_id for x in ranked_records].index(r.config_id) + 1} · {r.config_id}"
                                    if isinstance(v, str):
                                        row[col_k] = v
                                    else:
                                        s_v = fmt_id_num(v, 3 if "Intensitas" in mlbl or "Cost" in mlbl else (0 if "CO₂" in mlbl else 2))
                                        is_best = best_v is not None and abs(v - best_v) < 1e-6
                                        row[col_k] = f"{s_v} ★" if is_best else s_v
                                c_rows.append(row)
                            st.dataframe(pd.DataFrame(c_rows), width="stretch", hide_index=True)
                            if st.button("Simpan rencana terpilih ke bookmark", key="btn_explorer_save_cfg"):
                                save_configuration_record(picked_rec)
                                st.toast(f"{picked_rec.config_id} disimpan ke bookmark.")

    # =========================================================================
    # TAB 2: SCREEN 03 — MANUAL SIMULATOR (OPTIONAL)
    # =========================================================================
    with tab_manual:
        render_manual_sim(embedded=True)
