"""Screens 04–07 — NUSA Solution Detail (4 Core Tabs: Overview & Map, Routes & Fleet, Financials & Cargo, KPI Scorecard)."""

from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from app.components.charts import (
    build_nusa_leg_grouped_chart,
    build_nusa_port_fulfillment_chart,
)
from app.components.nusa_map import render_nusa_network_map
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_nusa_freq_matrix_html,
    render_nusa_kpi_track_card,
    render_page_banner,
    render_port_sequence_html,
)
from app.state import (
    get_active_selected_record,
    get_baseline_evaluation,
    get_dataset,
    get_explorer_candidate_pool,
    navigate_to,
    render_active_dataset_status_banner,
    save_configuration_record,
    select_configuration,
)
from kpnb import (
    OBJECTIVE_METADATA,
    ConfigurationRecord,
    ObjectiveMode,
    export_solution_and_sensitivity_excel_bytes,
    make_configuration_record,
)


def _lookup_rank_and_objective(rec: ConfigurationRecord) -> tuple[Optional[int], Optional[ObjectiveMode]]:
    summary = st.session_state.get("explorer_search_summary")
    if summary is None:
        return None, None
    for idx, r in enumerate(summary.records, start=1):
        if r.signature == rec.signature or r.config_id == rec.config_id:
            return idx, summary.objective
    return None, summary.objective


def render_solution_detail() -> None:
    """Render NUSA 4-Tab Solution Detail matching Screens 04–07."""
    ds = get_dataset()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)

    rec, _ = get_active_selected_record()
    pool = get_explorer_candidate_pool()
    by_id: dict[str, ConfigurationRecord] = {rec.config_id: rec}
    for r in pool:
        by_id.setdefault(r.config_id, r)
    reopt_rec: Optional[ConfigurationRecord] = st.session_state.get("last_reopt_record")
    if reopt_rec is not None:
        by_id.setdefault(reopt_rec.config_id, reopt_rec)
    base_rec = make_configuration_record(
        base_ev,
        source="baseline",
        dataset_name=st.session_state.active_dataset_name,
        dataset_version=st.session_state.active_dataset_version,
        dataset_hash=st.session_state.active_dataset_hash,
        scenario_name="base",
        label="Baseline Casebook (R1 + R7)",
        solver_status="Baseline Casebook",
    )
    by_id.setdefault(base_rec.config_id, base_rec)

    rank_pos_init, rank_obj_init = _lookup_rank_and_objective(rec)
    title_lbl = f"Detail Rencana #{rank_pos_init}" if rank_pos_init else f"Detail Rencana {rec.config_id}"

    render_page_banner(
        title_lbl,
        "Inspeksi lengkap rute aktif, alokasi kapal, arus muatan, struktur biaya, dan 8 target KPI.",
        breadcrumb="Solution Detail",
    )
    render_active_dataset_status_banner(show_stale_check=True)

    # Persistent Top Plan Selector Strip (shared across Screens 04–07)
    with st.container(border=True):
        s1, s2, s3, s4, s5 = st.columns([2.05, 1.05, 0.85, 1.1, 1.2])
        id_options = list(by_id.keys())
        inspect_id = s1.selectbox(
            "Rencana yang Diinspeksi",
            options=id_options,
            index=id_options.index(rec.config_id),
            format_func=lambda cid: f"{cid} · {' + '.join(sorted(m.route_code for m in by_id[cid].evaluation.active_modes))} ({sum(by_id[cid].evaluation.kpi_pass.values())}/8 KPI)",
            key="sel_sol_detail_inspect",
        )
        active_rec = by_id[inspect_id]
        ev = active_rec.evaluation
        rank_pos, rank_obj = _lookup_rank_and_objective(active_rec)
        goal_txt = str(OBJECTIVE_METADATA[rank_obj]["label"]) if rank_obj is not None else "Referensi"

        s2.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        s2.markdown(f'<span class="nusa-pill nusa-pill-ice">Goal: {goal_txt.replace("Lowest ", "Min ").replace("Highest ", "Max ")}</span>', unsafe_allow_html=True)

        s3.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        if s3.button("Pin Rencana", width="stretch", key="btn_sol_detail_pin"):
            select_configuration(active_rec)
            save_configuration_record(active_rec)
            st.toast(f"{active_rec.config_id} dikunci sebagai rencana aktif.")
            st.rerun()

        s4.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        if s4.button("→ Uji Sensitivity", width="stretch", key="btn_sol_detail_sens"):
            select_configuration(active_rec)
            navigate_to("Sensitivity Analysis")

        cmp_evals_export: dict[str, object] = {f"Selected ({active_rec.config_id})": ev}
        if active_rec.config_id != base_rec.config_id:
            cmp_evals_export["Baseline (R1 + R7)"] = base_ev
        for s_name, s_ev in st.session_state.saved_manual_configs.items():
            cmp_evals_export[f"Saved: {s_name}"] = s_ev
        if reopt_rec is not None and reopt_rec.config_id != active_rec.config_id:
            cmp_evals_export[f"Adapted ({reopt_rec.config_id})"] = reopt_rec.evaluation

        batch_outs = list(st.session_state.get("sensitivity_batch_outcomes") or [])
        last_out = st.session_state.get("last_sensitivity_outcome")
        if last_out is not None and all(o.scenario.name != last_out.scenario.name for o in batch_outs):
            batch_outs = [last_out] + batch_outs

        xlsx_bytes = export_solution_and_sensitivity_excel_bytes(
            dataset=ds,
            selected_record=active_rec,
            ranking_position=rank_pos,
            ranking_objective=rank_obj,
            comparison_evals=cmp_evals_export,
            sensitivity_outcomes=batch_outs or None,
        )
        s5.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        s5.download_button(
            label="Export Excel (9)",
            data=xlsx_bytes,
            file_name=f"NUSA_Plan_{active_rec.config_id}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            width="stretch",
        )

    # Persistent 5-Card Zero-Truncation Headline Stat Strip (Apple HIG + Carbon Productive)
    from app.components.kpi_cards import render_nusa_stat_strip

    con_b = ev.annual_contribution_idr_m / 1000.0
    tot_ships = sum(fb.required for fb in ev.fleet.by_type.values())
    lay_ships = sum(fb.layup for fb in ev.fleet.by_type.values())
    fleet_mix = " + ".join(f"{fb.required}{k}" for k, fb in sorted(ev.fleet.by_type.items()) if fb.required > 0)
    st.markdown(
        render_nusa_stat_strip(
            [
                ("Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", "per TEU terangkut", ""),
                ("Biaya operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m / 1000, 1)} M", "per tahun (52 mgg)", ""),
                ("Kontribusi", f"{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M", f"margin {fmt_id_num(ev.operating_margin_pct, 2, signed=True)}%", "#047857" if con_b >= 0 else "#B91C1C"),
                ("TEU terangkut", f"{ev.weekly_shipped_teu:.0f} TEU/mgg", f"dari {ev.weekly_demand_teu:.0f} TEU ({fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%)", ""),
                ("Armada aktif", f"{tot_ships} kapal", f"{fleet_mix} · {lay_ships} lay-up", ""),
            ]
        ),
        unsafe_allow_html=True,
    )

    # =========================================================================
    # 4 CORE NUSA TABS (Screens 04, 05, 06, 07)
    # =========================================================================
    tabs = st.tabs([
        "1  Overview & Map",
        "2  Routes & Fleet",
        "3  Financials & Cargo",
        "4  KPI Scorecard (8 Target)",
    ])

    active_sorted = sorted(ev.active_modes, key=lambda x: x.route_code)

    # -------------------------------------------------------------------------
    # TAB 1 — SCREEN 04: OVERVIEW & MAP + ROUTE INSPECTOR + BASELINE COMPARE
    # -------------------------------------------------------------------------
    with tabs[0]:
        map_col, insp_col = st.columns([1.65, 1.0])

        active_route_codes = [m.route_code for m in active_sorted]

        with insp_col:
            with st.container(border=True):
                st.markdown('<div class="nusa-eyebrow" style="margin-bottom:0.35rem;">ROUTE INSPECTOR</div>', unsafe_allow_html=True)
                highlight_route = st.selectbox(
                    "Select Route to Inspect",
                    options=["All Active Routes"] + active_route_codes,
                    index=1 if active_route_codes else 0,
                    key="sel_sol_map_route",
                )
                direction_filter = st.radio(
                    "Arah Pelayaran",
                    options=["Both Directions", "Outbound (Eastbound)", "Inbound (Westbound)"],
                    format_func=lambda x: {"Both Directions": "Dua arah", "Outbound (Eastbound)": "Pergi (timur)", "Inbound (Westbound)": "Balik (barat)"}[x],
                    horizontal=True,
                    key="sel_sol_map_dir",
                )

                insp_mode = (
                    next((m for m in active_sorted if m.route_code == highlight_route), None)
                    if highlight_route != "All Active Routes"
                    else (active_sorted[0] if active_sorted else None)
                )
                if insp_mode is not None:
                    rspec = ds.routes[insp_mode.route_code]
                    cap_teu = ds.vessels[insp_mode.vessel_type].capacity_teu
                    st.markdown(
                        f"""
                        <div style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;font-size:1.12rem;color:#0F2C40;margin-top:0.25rem;">
                            {insp_mode.route_code} · {rspec.outbound_sequence[0]} → {rspec.outbound_sequence[-1]}
                        </div>
                        <div style="font-size:0.74rem;color:#5C7384;margin-bottom:0.55rem;">
                            Pendulum {len(rspec.outbound_sequence)} pelabuhan · {fmt_id_num(insp_mode.one_way_distance_nm, 0)} nm sekali jalan
                        </div>
                        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:0.4rem;margin-bottom:0.65rem;">
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Kapal</div><div style="font-weight:700;font-size:0.86rem;">{insp_mode.vessel_type} · {cap_teu} TEU</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Speed</div><div style="font-weight:700;font-size:0.86rem;">{fmt_id_num(insp_mode.speed_kn, 1).replace(',0','')} kn</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Frekuensi</div><div style="font-weight:700;font-size:0.86rem;">{insp_mode.frequency_per_week}×/mgg</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Armada</div><div style="font-weight:700;font-size:0.86rem;">{insp_mode.vessels_required} kapal</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Round trip</div><div style="font-weight:700;font-size:0.86rem;">{fmt_id_num(insp_mode.round_trip_days, 1)} hari</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:0.4rem 0.55rem;"><div style="font-size:0.68rem;color:#4E6778;">Transit</div><div style="font-weight:700;font-size:0.86rem;">{fmt_id_num(insp_mode.one_way_transit_days, 1)} hari</div></div>
                        </div>
                        <div style="font-size:0.69rem;font-weight:700;color:#5C7384;letter-spacing:0.05em;margin-bottom:0.35rem;">
                            MUATAN PER LEG (TEU/MGG · KAPASITAS {cap_teu * insp_mode.frequency_per_week})
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    # Dual horizontal leg load bars (Pergi Peacock vs Balik Seafoam) matching Screen 04!
                    out_l = [lu for lu in ev.leg_utilizations if lu.route_code == insp_mode.route_code and lu.direction == "out"]
                    ret_l = {(lu.to_port, lu.from_port): lu for lu in ev.leg_utilizations if lu.route_code == insp_mode.route_code and lu.direction == "ret"}
                    leg_bars_html = []
                    for lu in out_l:
                        rlu = ret_l.get((lu.from_port, lu.to_port))
                        r_load = rlu.load_teu_wk if rlu else 0.0
                        r_pct = rlu.nominal_util_pct if rlu else 0.0
                        leg_bars_html.append(
                            f'<div style="margin-bottom:0.5rem;">'
                            f'<div style="display:flex;justify-content:space-between;font-size:0.75rem;margin-bottom:2px;">'
                            f'<span><b>{lu.from_port} → {lu.to_port}</b> <span style="color:#4E6778;">{lu.distance_nm} nm</span></span>'
                            f'<span style="font-weight:600;color:#0F2C40;">{lu.load_teu_wk:.0f} / {r_load:.0f} TEU</span></div>'
                            f'<div style="display:flex;align-items:center;gap:6px;font-size:0.70rem;color:#5C7384;">'
                            f'<span style="width:28px;">Pergi</span>'
                            f'<div style="flex:1;height:5px;background:#E6F0F3;border-radius:999px;"><div style="height:5px;width:{min(100,lu.nominal_util_pct):.1f}%;background:#22738C;border-radius:999px;"></div></div>'
                            f'<span style="width:28px;text-align:right;font-weight:600;">{lu.nominal_util_pct:.0f}%</span></div>'
                            f'<div style="display:flex;align-items:center;gap:6px;font-size:0.70rem;color:#5C7384;margin-top:2px;">'
                            f'<span style="width:28px;">Balik</span>'
                            f'<div style="flex:1;height:5px;background:#E6F0F3;border-radius:999px;"><div style="height:5px;width:{min(100,r_pct):.1f}%;background:#83E7DE;border-radius:999px;"></div></div>'
                            f'<span style="width:28px;text-align:right;font-weight:600;">{r_pct:.0f}%</span></div></div>'
                        )
                    st.markdown("".join(leg_bars_html), unsafe_allow_html=True)

        with map_col:
            with st.container(border=True):
                show_inactive = st.checkbox("Tampilkan rute kandidat lain", value=False, key="chk_sol_map_inactive")
                render_nusa_network_map(
                    dataset=ds,
                    ev=ev,
                    mode="solution_detail",
                    show_inactive_default=show_inactive,
                    direction_filter=direction_filter,
                    highlight_route=highlight_route,
                    height_px=470,
                )

        # Bottom: Bandingkan dengan baseline (Screen 04)
        with st.container(border=True):
            st.markdown("**Bandingkan dengan baseline**")
            unserved_ports_base = [p for p in ds.port_order if base_ev.port_performance[p].calls_per_week == 0]
            unserved_ports_cur = [p for p in ds.port_order if ev.port_performance[p].calls_per_week == 0]
            cmp_tbl = pd.DataFrame([
                {"Metrik": "Rute aktif", "Baseline Casebook": " + ".join(sorted(m.route_code for m in base_ev.active_modes)), f"Rencana Terpilih ({active_rec.config_id})": " + ".join(active_route_codes)},
                {"Metrik": "Kapal beroperasi", "Baseline Casebook": f"{sum(fb.required for fb in base_ev.fleet.by_type.values())} kapal", f"Rencana Terpilih ({active_rec.config_id})": f"{tot_ships} kapal"},
                {"Metrik": "Cost per TEU", "Baseline Casebook": f"Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt", f"Rencana Terpilih ({active_rec.config_id})": f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt"},
                {"Metrik": "Biaya operasi", "Baseline Casebook": f"Rp {fmt_id_num(base_ev.annual_total_cost_idr_m/1000, 1)} M", f"Rencana Terpilih ({active_rec.config_id})": f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M"},
                {"Metrik": "Kontribusi operasi", "Baseline Casebook": f"{'+' if base_ev.annual_contribution_idr_m >= 0 else '-'}Rp {fmt_id_num(abs(base_ev.annual_contribution_idr_m)/1000, 1)} M", f"Rencana Terpilih ({active_rec.config_id})": f"{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M"},
                {"Metrik": "Emisi CO₂", "Baseline Casebook": f"{fmt_id_num(base_ev.annual_co2_ton, 0)} t", f"Rencana Terpilih ({active_rec.config_id})": f"{fmt_id_num(ev.annual_co2_ton, 0)} t"},
                {"Metrik": "Pemenuhan permintaan", "Baseline Casebook": f"{fmt_id_num(base_ev.total_demand_fulfillment_pct, 1)}%", f"Rencana Terpilih ({active_rec.config_id})": f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%"},
                {"Metrik": "Pelabuhan tidak disinggahi", "Baseline Casebook": ", ".join(unserved_ports_base) or "tidak ada", f"Rencana Terpilih ({active_rec.config_id})": ", ".join(unserved_ports_cur) or "tidak ada"},
            ])
            st.dataframe(cmp_tbl, width="stretch", hide_index=True)

    # -------------------------------------------------------------------------
    # TAB 2 — SCREEN 05: ROUTES & FLEET
    # -------------------------------------------------------------------------
    with tabs[1]:
        with st.container(border=True):
            st.markdown(f"**Rute & mode operasi** · *{len(active_sorted)} dari {len(ds.routes)} kandidat aktif*")
            r_rows = []
            for m in active_sorted:
                cap = ds.vessels[m.vessel_type].capacity_teu
                r_rows.append(
                    {
                        "Rute": m.route_code,
                        "Urutan Singgah": " → ".join(ds.routes[m.route_code].outbound_sequence),
                        "Kapal": f"{m.vessel_type} · {cap} TEU",
                        "Speed": f"{fmt_id_num(m.speed_kn, 1).replace(',0','')} kn",
                        "Frek/mgg": f"{m.frequency_per_week}×",
                        "Jarak (nm)": m.one_way_distance_nm,
                        "Round Trip (hr)": round(m.round_trip_days, 1),
                        "Transit (hr)": round(m.one_way_transit_days, 1),
                        "Kapal Butuh": m.vessels_required,
                        "BBM (t/thn)": round(m.annual_fuel_ton, 0),
                        "CO₂ (t/thn)": round(m.annual_co2_ton, 0),
                    }
                )
            st.dataframe(pd.DataFrame(r_rows), width="stretch", hide_index=True)
            st.caption(f"Total: **{tot_ships} kapal beroperasi** · **{fmt_id_num(ev.annual_fuel_ton, 0)} t BBM/thn** · **{fmt_id_num(ev.annual_co2_ton, 0)} t CO₂/thn** · Batas transit ≤ {fmt_id_num(ds.kpi_targets.max_one_way_transit_days, 1)} hari.")

        mid1, mid2 = st.columns([1.45, 1.0])
        with mid1:
            with st.container(border=True):
                st.markdown("**Utilisasi per leg** · *muatan ÷ kapasitas · batas isi 95%*")
                st.plotly_chart(build_nusa_leg_grouped_chart(ev), width="stretch")
        with mid2:
            with st.container(border=True):
                n_call_viol = len(ev.port_call_violations)
                st.markdown(
                    f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">'
                    f'<span style="font-weight:700;font-size:0.93rem;color:#0F2C40;">Frekuensi singgah per minggu</span>'
                    f'<span class="nusa-pill {"nusa-pill-pass" if n_call_viol == 0 else "nusa-pill-fail"}">{n_call_viol} pelanggaran</span></div>',
                    unsafe_allow_html=True,
                )
                st.markdown(render_nusa_freq_matrix_html(ds, ev), unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("**Alokasi armada** · *owned-first, lalu charter*")
            f_rows = []
            for vt in ("S", "M", "L"):
                fb = ev.fleet.by_type.get(vt)
                if fb is None:
                    continue
                vs = ds.vessels[vt]
                f_rows.append(
                    {
                        "Kelas": f"Kelas {vt} ({vs.capacity_teu} TEU)",
                        "Milik Dipakai": f"{fb.owned_used}/{fb.owned_available}",
                        "Charter / Maks": f"{fb.chartered}/{fb.max_charter}",
                        "Lay-up": fb.layup,
                        "Biaya Tetap (Rp jt/hr)": vs.owned_fixed_cost_idr_m_per_day,
                        "Charter (Rp jt/hr)": vs.charter_cost_idr_m_per_day,
                        "Biaya Armada (Rp M/thn)": round(fb.annual_cost_idr_m / 1000.0, 2),
                    }
                )
            st.dataframe(pd.DataFrame(f_rows), width="stretch", hide_index=True)
            st.caption(f"Total biaya armada tahunan (365 hari, lay-up {100*ds.params.layup_cost_fraction:.0f}%): **Rp {fmt_id_num(ev.annual_fleet_cost_idr_m / 1000, 2)} M/thn**.")

    # -------------------------------------------------------------------------
    # TAB 3 — SCREEN 06: FINANCIALS & CARGO
    # -------------------------------------------------------------------------
    with tabs[2]:
        fin_l, fin_r = st.columns([1.35, 1.0])

        with fin_l:
            with st.container(border=True):
                st.markdown("**Struktur biaya tahunan** · *Rp miliar / tahun*")
                tot_c = max(ev.annual_total_cost_idr_m, 1e-9)
                # Segmented horizontal bar matching Screen 06
                own_c = sum(fb.owned_used * ds.vessels[k].owned_fixed_cost_idr_m_per_day * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                cht_c = sum(fb.chartered * ds.vessels[k].charter_cost_idr_m_per_day * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                lay_c = sum(fb.layup * ds.vessels[k].owned_fixed_cost_idr_m_per_day * ds.params.layup_cost_fraction * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                segs = [
                    ("Armada milik", own_c, "#0F2C40"),
                    ("Charter", cht_c, "#22738C"),
                    ("Lay-up", lay_c, "#4E6778"),
                    ("Bahan bakar", ev.annual_fuel_cost_idr_m, "#2FB8B7"),
                    ("Handling & transshipment", ev.annual_od_handling_cost_idr_m + ev.annual_transshipment_cost_idr_m, "#83E7DE"),
                    ("Port call", ev.annual_port_call_cost_idr_m, "#B7DFE4"),
                ]
                seg_bar = "".join(
                    f'<div style="width:{100*v/tot_c:.2f}%;background:{col};height:14px;" title="{nm}: Rp {v/1000:.2f}M"></div>'
                    for nm, v, col in segs if v > 0
                )
                st.markdown(
                    f'<div style="display:flex;border-radius:8px;overflow:hidden;margin:0.35rem 0 0.7rem 0;gap:2px;">{seg_bar}</div>',
                    unsafe_allow_html=True,
                )
                fin_tbl = pd.DataFrame([
                    {"Komponen": nm, "Rencana (Rp M)": round(v / 1000.0, 2), "Porsi (%)": round(100.0 * v / tot_c, 1)}
                    for nm, v, _ in segs
                ] + [{"Komponen": "Total biaya operasi", "Rencana (Rp M)": round(tot_c / 1000.0, 2), "Porsi (%)": 100.0}])
                st.dataframe(fin_tbl, width="stretch", hide_index=True)

        with fin_r:
            with st.container(border=True):
                st.markdown("**Laba-rugi operasi**")
                rev_teu = ev.annual_revenue_idr_m / max(ev.weekly_shipped_teu * ds.params.operating_weeks_per_year, 1e-9)
                pl_rows = [
                    ("Pendapatan freight", f"Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 2)} M", "#0F2C40"),
                    ("Biaya operasi", f"-Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 2)} M", "#0F2C40"),
                    ("Kontribusi operasi", f"{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M", "#047857" if con_b >= 0 else "#B91C1C"),
                    ("Operating margin", f"{fmt_id_num(ev.operating_margin_pct, 2, signed=True)}%", "#047857" if ev.operating_margin_pct >= 0 else "#B91C1C"),
                    ("Cost per TEU terangkut", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", "#0F2C40"),
                    ("Revenue per TEU", f"Rp {fmt_id_num(rev_teu, 2)} jt", "#0F2C40"),
                ]
                pl_html = "".join(
                    f'<div style="display:flex;justify-content:space-between;padding:0.32rem 0;border-bottom:1px solid #F1F6F8;font-size:0.83rem;">'
                    f'<span style="color:#5C7384;">{k}</span><b style="font-family:Plus Jakarta Sans,sans-serif;color:{c};">{v}</b></div>'
                    for k, v, c in pl_rows
                )
                st.markdown(pl_html, unsafe_allow_html=True)

                if abs(ev.operating_margin_pct) < 2.0 and ev.annual_fuel_cost_idr_m > 0:
                    be_fuel_pct = 100.0 * ev.annual_contribution_idr_m / ev.annual_fuel_cost_idr_m
                    if be_fuel_pct > 0:
                        st.markdown(
                            f'<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:9px;padding:0.45rem 0.65rem;font-size:0.75rem;color:#92400E;margin:0.6rem 0;">'
                            f'Margin tipis: impas hilang bila harga BBM naik <b>+{fmt_id_num(be_fuel_pct, 2)}%</b>.</div>',
                            unsafe_allow_html=True,
                        )

                # Biaya variabel (BBM + port call) per rute
                st.markdown('<div style="font-size:0.70rem;font-weight:700;color:#5C7384;margin:0.55rem 0 0.3rem 0;">BIAYA VARIABEL PER RUTE (BBM + PORT CALL · RP M/THN)</div>', unsafe_allow_html=True)
                max_var = max(((m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m) / 1000.0 for m in active_sorted), default=1.0)
                var_h = "".join(
                    f'<div style="display:flex;align-items:center;gap:8px;font-size:0.77rem;margin-bottom:5px;">'
                    f'<b style="width:26px;">{m.route_code}</b>'
                    f'<div style="flex:1;height:7px;background:#E6F0F3;border-radius:999px;"><div style="height:7px;width:{100*((m.annual_fuel_cost_idr_m+m.annual_port_call_cost_idr_m)/1000)/max_var:.1f}%;background:#2FB8B7;border-radius:999px;"></div></div>'
                    f'<span style="font-family:Plus Jakarta Sans,sans-serif;font-weight:700;width:44px;text-align:right;">{fmt_id_num((m.annual_fuel_cost_idr_m+m.annual_port_call_cost_idr_m)/1000, 1)}</span></div>'
                    for m in active_sorted
                )
                st.markdown(var_h, unsafe_allow_html=True)

        # Middle: Transshipment di hub (TSM, BNR, KRT)
        with st.container(border=True):
            tot_ts = sum(ev.transship_by_port.values())
            st.markdown(f"**Transshipment di hub** · *{tot_ts:.0f} TEU/mgg dipindah kapal*")
            h_cols = st.columns(max(1, len(ds.transshipment_ports)))
            for col, tp in zip(h_cols, ds.transshipment_ports):
                vol = ev.transship_by_port.get(tp, 0.0)
                lim = ds.ports[tp].transshipment_yard_limit or 1.0
                pct_u = min(100.0, 100.0 * vol / lim)
                bar_c = "#D97706" if pct_u >= 92.0 else "#2FB8B7"
                col.markdown(
                    f'<div style="background:#F6FAFB;border:1px solid #E2EEF2;border-radius:10px;padding:0.65rem 0.8rem;">'
                    f'<div style="font-size:0.80rem;"><b>{tp}</b> <span style="color:#4E6778;">{ds.ports[tp].name}</span></div>'
                    f'<div style="font-family:Plus Jakarta Sans,sans-serif;font-size:1.32rem;font-weight:700;color:#0F2C40;margin:0.15rem 0;">'
                    f'{vol:.0f} <span style="font-size:0.8rem;font-weight:500;color:#4E6778;">/ {lim:.0f} TEU/mgg ({pct_u:.0f}%)</span></div>'
                    f'<div style="height:6px;background:#DCE7EC;border-radius:999px;"><div style="height:6px;width:{pct_u:.1f}%;background:{bar_c};border-radius:999px;"></div></div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # Bottom: Alokasi muatan 30 pasangan OD (sorted by demand descending)
        with st.container(border=True):
            od_dem = ds.get_scenario_demand(active_rec.scenario_name)
            ts_map = active_rec.diagnostics.get("transshipment_by_od_port", {})
            od_rows = []
            unfull = 0
            for o, d in ds.od_pairs:
                dem = float(od_dem.get((o, d), 0.0))
                shp = float(ev.od_shipped.get((o, d), 0.0))
                ful = 100.0 * shp / dem if dem > 0 else 100.0
                if ful < 99.9:
                    unfull += 1
                ts_d = ts_map.get((o, d), {})
                od_rows.append(
                    {
                        "Asal → Tujuan": f"{o} → {d}",
                        "Demand (TEU/mgg)": round(dem, 1),
                        "Terangkut (TEU/mgg)": round(shp, 1),
                        "Pemenuhan (%)": round(ful, 1),
                        "Tarif (Rp jt/TEU)": round(ds.tariff_idr_m.get((o, d), 0.0), 2),
                        "Transshipment": ", ".join(f"{k} ({v:.0f})" for k, v in ts_d.items() if v > 0.1) or "langsung",
                    }
                )
            od_df = pd.DataFrame(od_rows).sort_values("Demand (TEU/mgg)", ascending=False)
            st.markdown(f"**Alokasi muatan {len(od_rows)} pasangan OD** · *{unfull} pasang tidak penuh · diurutkan demand terbesar*")
            st.dataframe(od_df, width="stretch", hide_index=True)

    # -------------------------------------------------------------------------
    # TAB 4 — SCREEN 07: KPI SCORECARD (8 TARGETS + 2x4 VISUAL RANGE CARDS)
    # -------------------------------------------------------------------------
    with tabs[3]:
        t = ds.kpi_targets
        n_pass = sum(ev.kpi_pass.values())
        kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
        ring_cls = "" if kpi_ok else "nusa-ring-wrap-fail"
        ring_c = "" if kpi_ok else "nusa-ring-fail"

        st.markdown(
            f"""
            <div class="nusa-ring-wrap {ring_cls}" style="justify-content:space-between;">
                <div style="display:flex;align-items:center;gap:0.85rem;">
                    <div class="nusa-ring {ring_c}">{n_pass}/8</div>
                    <div>
                        <div style="font-weight:700;font-size:0.98rem;color:#0F2C40;">
                            {'Feasible · semua KPI Tabel C.1 terpenuhi' if kpi_ok else f'Perhatian · {8 - n_pass} dari 8 KPI belum terpenuhi'}
                        </div>
                        <div style="font-size:0.78rem;color:#5C7384;">
                            Kategori: <b>{active_rec.feasibility_category}</b> · {ev.total_kpi8_violations} pelanggaran frekuensi & transit · baseline {sum(base_ev.kpi_pass.values())}/8
                        </div>
                    </div>
                </div>
                <div>
                    <span class="nusa-pill nusa-pill-pass">{n_pass} lolos</span>
                    <span class="nusa-pill {'nusa-pill-gray' if n_pass == 8 else 'nusa-pill-fail'}" style="margin-left:4px;">{8 - n_pass} gagal</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # 2x4 Visual KPI Scorecard Cards matching Screen 07
        r1 = st.columns(4)
        c_max = max(base_ev.cost_per_teu_idr_m, t.max_cost_per_teu_idr_m, ev.cost_per_teu_idr_m) * 1.1
        r1[0].markdown(
            render_nusa_kpi_track_card(
                "KPI 1 · Cost per TEU", fmt_id_num(ev.cost_per_teu_idr_m, 2),
                f"Rp jt/TEU · target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}",
                "Lolos" if ev.kpi_pass["KPI_1_cost_per_teu"] else "Gagal", ev.kpi_pass["KPI_1_cost_per_teu"],
                f"{fmt_id_num(abs(t.max_cost_per_teu_idr_m - ev.cost_per_teu_idr_m), 2)} {'di bawah' if ev.cost_per_teu_idr_m <= t.max_cost_per_teu_idr_m else 'di atas'} target",
                100 * ev.cost_per_teu_idr_m / c_max, 100 * t.max_cost_per_teu_idr_m / c_max, 100 * base_ev.cost_per_teu_idr_m / c_max,
                ev.kpi_pass["KPI_1_cost_per_teu"],
            ),
            unsafe_allow_html=True,
        )
        b_max = max(base_ev.annual_total_cost_idr_m, t.max_annual_cost_idr_m, ev.annual_total_cost_idr_m) * 1.1
        r1[1].markdown(
            render_nusa_kpi_track_card(
                "KPI 2 · Biaya operasi tahunan", fmt_id_num(ev.annual_total_cost_idr_m/1000, 1),
                f"Rp miliar · target ≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)}",
                "Lolos" if ev.kpi_pass["KPI_2_annual_cost"] else "Gagal", ev.kpi_pass["KPI_2_annual_cost"],
                f"{fmt_id_num(abs(t.max_annual_cost_idr_m - ev.annual_total_cost_idr_m)/1000, 1)} M {'di bawah' if ev.annual_total_cost_idr_m <= t.max_annual_cost_idr_m else 'di atas'} target",
                100 * ev.annual_total_cost_idr_m / b_max, 100 * t.max_annual_cost_idr_m / b_max, 100 * base_ev.annual_total_cost_idr_m / b_max,
                ev.kpi_pass["KPI_2_annual_cost"],
            ),
            unsafe_allow_html=True,
        )
        r1[2].markdown(
            render_nusa_kpi_track_card(
                "KPI 3 · Slot utilization total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%",
                f"target ≥ {fmt_id_num(100*t.min_total_slot_util, 1)}% · base {fmt_id_num(base_ev.total_slot_util_pct, 1)}%",
                "Lolos" if ev.kpi_pass["KPI_3_total_slot_util"] else "Gagal", ev.kpi_pass["KPI_3_total_slot_util"],
                f"{fmt_id_num(ev.total_slot_util_pct - 100*t.min_total_slot_util, 1, signed=True)} pp vs target",
                ev.total_slot_util_pct, 100 * t.min_total_slot_util, base_ev.total_slot_util_pct,
                ev.kpi_pass["KPI_3_total_slot_util"],
            ),
            unsafe_allow_html=True,
        )
        r1[3].markdown(
            render_nusa_kpi_track_card(
                "KPI 4 · Slot utilization arah balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%",
                f"target ≥ {fmt_id_num(100*t.min_return_slot_util, 1)}% · base {fmt_id_num(base_ev.return_slot_util_pct, 1)}%",
                "Lolos" if ev.kpi_pass["KPI_4_return_slot_util"] else "Gagal", ev.kpi_pass["KPI_4_return_slot_util"],
                f"{fmt_id_num(ev.return_slot_util_pct - 100*t.min_return_slot_util, 1, signed=True)} pp vs target",
                min(98, ev.return_slot_util_pct * 2.2), min(95, 100 * t.min_return_slot_util * 2.2), min(95, base_ev.return_slot_util_pct * 2.2),
                ev.kpi_pass["KPI_4_return_slot_util"],
            ),
            unsafe_allow_html=True,
        )

        st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
        r2 = st.columns(4)
        r2[0].markdown(
            render_nusa_kpi_track_card(
                "KPI 5 · Pemenuhan permintaan", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
                f"target ≥ {100*t.min_total_demand_fulfillment:.0f}% · base {fmt_id_num(base_ev.total_demand_fulfillment_pct, 1)}%",
                "Lolos" if ev.kpi_pass["KPI_5_demand_fulfillment"] else "Gagal", ev.kpi_pass["KPI_5_demand_fulfillment"],
                f"{fmt_id_num(ev.total_demand_fulfillment_pct - 100*t.min_total_demand_fulfillment, 1, signed=True)} pp vs target",
                ev.total_demand_fulfillment_pct, 100 * t.min_total_demand_fulfillment, base_ev.total_demand_fulfillment_pct,
                ev.kpi_pass["KPI_5_demand_fulfillment"],
            ),
            unsafe_allow_html=True,
        )
        co2_m = max(base_ev.annual_co2_ton, t.max_annual_co2_ton, ev.annual_co2_ton) * 1.1
        r2[1].markdown(
            render_nusa_kpi_track_card(
                "KPI 6 · Emisi CO₂", fmt_id_num(ev.annual_co2_ton, 0),
                f"ton/thn · target ≤ {fmt_id_num(t.max_annual_co2_ton, 0)}",
                "Lolos" if ev.kpi_pass["KPI_6_co2_emissions"] else "Gagal", ev.kpi_pass["KPI_6_co2_emissions"],
                f"{fmt_id_num(abs(t.max_annual_co2_ton - ev.annual_co2_ton), 0)} t {'di bawah' if ev.annual_co2_ton <= t.max_annual_co2_ton else 'di atas'} target",
                100 * ev.annual_co2_ton / co2_m, 100 * t.max_annual_co2_ton / co2_m, 100 * base_ev.annual_co2_ton / co2_m,
                ev.kpi_pass["KPI_6_co2_emissions"],
            ),
            unsafe_allow_html=True,
        )
        ei_m = max(base_ev.emission_intensity_kg_per_teu_km, t.max_emission_intensity_kg_per_teu_km, ev.emission_intensity_kg_per_teu_km) * 1.1
        r2[2].markdown(
            render_nusa_kpi_track_card(
                "KPI 7 · Intensitas emisi", fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3),
                f"kg CO₂/TEU-km · target ≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}",
                "Lolos" if ev.kpi_pass["KPI_7_emission_intensity"] else "Gagal", ev.kpi_pass["KPI_7_emission_intensity"],
                f"{fmt_id_num(abs(t.max_emission_intensity_kg_per_teu_km - ev.emission_intensity_kg_per_teu_km), 3)} {'di bawah' if ev.emission_intensity_kg_per_teu_km <= t.max_emission_intensity_kg_per_teu_km else 'di atas'} target",
                100 * ev.emission_intensity_kg_per_teu_km / ei_m, 100 * t.max_emission_intensity_kg_per_teu_km / ei_m, 100 * base_ev.emission_intensity_kg_per_teu_km / ei_m,
                ev.kpi_pass["KPI_7_emission_intensity"],
            ),
            unsafe_allow_html=True,
        )
        r2[3].markdown(
            render_nusa_kpi_track_card(
                "KPI 8 · Frekuensi & transit", f"{ev.total_kpi8_violations}",
                f"pelanggaran · transit ≤ {fmt_id_num(t.max_one_way_transit_days, 1)} hr",
                "Lolos" if ev.kpi_pass["KPI_8_compliance"] else "Gagal", ev.kpi_pass["KPI_8_compliance"],
                "tepat 0" if ev.total_kpi8_violations == 0 else f"{ev.total_kpi8_violations} pelanggaran",
                8 if ev.total_kpi8_violations == 0 else min(95, ev.total_kpi8_violations * 25), 8, min(95, base_ev.total_kpi8_violations * 25),
                ev.kpi_pass["KPI_8_compliance"],
            ),
            unsafe_allow_html=True,
        )

        # 3-Column Summary (Finansial | Operasional | Lingkungan) matching Screen 07
        st.markdown("<div style='height:0.55rem'></div>", unsafe_allow_html=True)
        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            with st.container(border=True):
                st.markdown("**Finansial**")
                st.caption(
                    f"Pendapatan: **Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 1)} M**  \n"
                    f"Biaya operasi: **Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M**  \n"
                    f"Kontribusi: **{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M**  \n"
                    f"Cost per TEU: **Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt**"
                )
        with sc2:
            with st.container(border=True):
                st.markdown("**Operasional**")
                st.caption(
                    f"TEU terangkut: **{ev.weekly_shipped_teu:.0f} / {ev.weekly_demand_teu:.0f} per mgg**  \n"
                    f"Slot util total: **{fmt_id_num(ev.total_slot_util_pct, 1)}%**  \n"
                    f"Slot util pergi: **{fmt_id_num(ev.outbound_slot_util_pct, 1)}%**  \n"
                    f"Slot util balik: **{fmt_id_num(ev.return_slot_util_pct, 1)}%**"
                )
        with sc3:
            with st.container(border=True):
                st.markdown("**Lingkungan**")
                st.caption(
                    f"BBM: **{fmt_id_num(ev.annual_fuel_ton, 0)} t/thn**  \n"
                    f"Emisi CO₂: **{fmt_id_num(ev.annual_co2_ton, 0)} t/thn**  \n"
                    f"Intensitas: **{fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3)} kg/TEU-km**  \n"
                    f"Faktor emisi: **{fmt_id_num(ds.params.co2_emission_factor_ton_per_ton, 3)} t CO₂/t HFO**"
                )

        with st.container(border=True):
            st.markdown(
                f"**Kinerja per pelabuhan** · *pemenuhan (%) vs standar 3TP ≥{100*ds.kpi_targets.min_3tp_port_fulfillment:.0f}% & lainnya ≥{100*ds.kpi_targets.min_other_port_fulfillment:.0f}%*"
            )
            st.plotly_chart(build_nusa_port_fulfillment_chart(ds, ev, height=240, show_labels=True), width="stretch", key="plt_sol_kpi_port")

        with st.expander(f"Utilisasi per leg ({len(ev.leg_utilizations)} leg)", expanded=False):
            st.plotly_chart(build_nusa_leg_grouped_chart(ev), width="stretch", key="plt_sol_kpi_legs")
