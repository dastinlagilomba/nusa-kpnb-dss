"""Screen 01 — NUSA Overview (Ringkasan Jaringan)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import (
    build_cost_donut_chart,
    build_network_map,
    build_nusa_port_fulfillment_chart,
)
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_nusa_fleet_grid_html,
    render_nusa_kpi_track_card,
    render_page_banner,
    render_port_sequence_html,
)
from app.state import (
    get_active_dataset_hash,
    get_available_evaluations,
    get_baseline_evaluation,
    get_dataset,
    is_active_dataset_modified,
    navigate_to,
    register_explorer_search,
    run_cached_configuration_search,
    select_configuration,
)
from kpnb import (
    CASEBOOK_DATASET_NAME,
    OBJECTIVE_METADATA,
    ObjectiveMode,
)
from kpnb.excel_exporter import build_excel_report_bytes

ROUTE_BAR_COLORS = {
    "R1": "#0F2C40",
    "R2": "#0F2C40",
    "R3": "#22738C",
    "R4": "#2FB8B7",
    "R5": "#1B5E75",
    "R6": "#52B7B8",
    "R7": "#22738C",
    "R8": "#3BC3C2",
}


def _format_objective_option(obj: ObjectiveMode) -> str:
    meta = OBJECTIVE_METADATA[obj]
    return f"{meta['label']} ({meta['category']})"


def render_overview() -> None:
    ds = get_dataset()
    ds_hash = get_active_dataset_hash()
    ds_name = st.session_state.get("active_dataset_name", CASEBOOK_DATASET_NAME)
    modified = is_active_dataset_modified()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)

    render_page_banner(
        "Ringkasan Jaringan",
        "Rekomendasi rencana jaringan pelayaran terbaik untuk KPNB dibandingkan kondisi operasional saat ini.",
        breadcrumb="Overview",
    )

    all_objectives = list(ObjectiveMode)
    cur_obj_val = st.session_state.get("explorer_objective", ObjectiveMode.MIN_COST_PER_TEU.value)
    try:
        cur_obj = ObjectiveMode(cur_obj_val)
    except ValueError:
        cur_obj = ObjectiveMode.MIN_COST_PER_TEU

    # Dynamically compute & cache #1 LNC 2027 recommendation on initial visit (Top-5 for fast cloud cold-start)
    summary = st.session_state.get("explorer_search_summary")
    scenario_active = st.session_state.get("explorer_scenario", "base")
    if summary is None and not modified and cur_obj == ObjectiveMode.MIN_COST_PER_TEU:
        with st.spinner("Menghitung rekomendasi jaringan terbaik untuk Casebook LNC 2027..."):
            init_sum = run_cached_configuration_search(
                objective=ObjectiveMode.MIN_COST_PER_TEU,
                top_n=5,
                scenario_name="base",
                feasibility_scope="kpi_compliant_only",
                search_mode="hybrid_bounded",
                mip_rel_gap=0.005,
                per_subproblem_time_limit_sec=3.5,
                total_time_budget_sec=16.0,
                bypass_cache=False,
            )
            register_explorer_search(init_sum)
            if init_sum.found_count >= 1 and st.session_state.get("selected_config_record") is None:
                select_configuration(init_sum.records[0])
            summary = init_sum

    # 1. Business Goal & Action Strip
    g1, g2, g3, g4 = st.columns([2.1, 1.25, 0.85, 0.95])
    with g1:
        chosen_obj = st.selectbox(
            "Ranking Objective",
            options=all_objectives,
            index=all_objectives.index(cur_obj),
            format_func=_format_objective_option,
            key="sel_overview_objective",
            help="Pilih tujuan bisnis utama untuk menentukan rencana rekomendasi #1.",
        )
        if chosen_obj.value != st.session_state.explorer_objective:
            st.session_state.explorer_objective = chosen_obj.value

    obj_meta = OBJECTIVE_METADATA[chosen_obj]
    has_fresh = (
        summary is not None
        and summary.found_count >= 1
        and summary.dataset_hash == ds_hash
        and summary.objective == chosen_obj
    )

    def _run_overview_search(bypass: bool = False) -> None:
        top_n = int(st.session_state.get("explorer_top_n", 15))
        scope = st.session_state.get("explorer_feasibility_scope", "kpi_compliant_only")
        with st.spinner(f"Mencari rencana terbaik untuk tujuan '{obj_meta['label']}'..."):
            new_sum = run_cached_configuration_search(
                objective=chosen_obj,
                top_n=top_n,
                scenario_name=scenario_active,
                feasibility_scope=scope,
                search_mode="hybrid_bounded",
                mip_rel_gap=0.005,
                per_subproblem_time_limit_sec=5.0,
                total_time_budget_sec=30.0,
                bypass_cache=bypass,
            )
            register_explorer_search(new_sum)
            if new_sum.found_count >= 1:
                select_configuration(new_sum.records[0])
        st.rerun()

    with g2:
        st.markdown("<div style='height: 1.75rem'></div>", unsafe_allow_html=True)
        if has_fresh:
            st.markdown(
                f'<span class="nusa-pill nusa-pill-pass">● Terbaru · {summary.found_count} rencana dievaluasi</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="nusa-pill nusa-pill-warn">● Perlu hitung ulang untuk tujuan/data ini</span>',
                unsafe_allow_html=True,
            )

    with g3:
        st.markdown("<div style='height: 1.55rem'></div>", unsafe_allow_html=True)
        if st.button("Hitung ulang", width="stretch", key="btn_ov_recalc"):
            _run_overview_search(bypass=False)

    with g4:
        st.markdown("<div style='height: 1.55rem'></div>", unsafe_allow_html=True)
        evals = get_available_evaluations()
        xlsx_bytes = build_excel_report_bytes(
            dataset=ds,
            evaluations=evals,
            scenario_results=st.session_state.scenario_results or None,
        )
        st.download_button(
            label="Export Excel",
            data=xlsx_bytes,
            file_name="NUSA_KPNB_Executive_Report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            width="stretch",
        )

    # Freshness gate: never display stale results as current when goal or dataset changed
    if not has_fresh:
        with st.container(border=True):
            st.info(
                f"Tujuan bisnis (**{obj_meta['label']}**) atau dataset aktif (**{ds_name}**) telah berubah. "
                "Klik **Generate Configurations** untuk menghitung rencana #1 terbaru."
            )
            q1, q2, q3 = st.columns([1.4, 1.1, 1.1])
            if q1.button("Generate Configurations", type="primary", width="stretch", key="btn_ov_generate"):
                _run_overview_search(bypass=False)
            if q2.button("Buka Configuration Explorer", width="stretch", key="btn_ov_open_explorer_empty"):
                navigate_to("Configuration Explorer")
            if q3.button("Edit Input Data", width="stretch", key="btn_ov_update_data_empty"):
                navigate_to("Input Data")

        st.markdown("##### Referensi Operasional Saat Ini (Baseline Casebook: R1 + R7)")
        b_c1, b_c2, b_c3, b_c4 = st.columns(4)
        b_c1.metric("Cost per TEU", f"Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt")
        b_c2.metric("Biaya Operasi", f"Rp {fmt_id_num(base_ev.annual_total_cost_idr_m / 1000, 1)} M/thn")
        b_c3.metric("Kontribusi Operasi", f"-Rp {fmt_id_num(abs(base_ev.annual_contribution_idr_m) / 1000, 1)} M/thn")
        b_c4.metric("Emisi CO₂", f"{fmt_id_num(base_ev.annual_co2_ton, 0)} t/thn")
        return

    # =========================================================================
    # 2. HERO 2-COLUMN SPLIT: LEFT PLAN #1 SUMMARY + RIGHT INTERACTIVE NUSA MAP
    # =========================================================================
    top_rec = summary.records[0]
    ev = top_rec.evaluation
    t = ds.kpi_targets
    n_pass = sum(ev.kpi_pass.values())
    kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
    active_sorted = sorted(ev.active_modes, key=lambda x: x.route_code)
    total_ships = sum(fb.required for fb in ev.fleet.by_type.values())
    own_ships = sum(fb.owned_used for fb in ev.fleet.by_type.values())
    cht_ships = sum(fb.chartered for fb in ev.fleet.by_type.values())
    lay_ships = sum(fb.layup for fb in ev.fleet.by_type.values())
    max_transit = max((m.one_way_transit_days for m in active_sorted), default=0.0)
    cost_delta_pct = (
        100.0 * (ev.cost_per_teu_idr_m - base_ev.cost_per_teu_idr_m) / base_ev.cost_per_teu_idr_m
        if base_ev.cost_per_teu_idr_m > 0
        else 0.0
    )

    hero_l, hero_r = st.columns([1.05, 1.55])

    with hero_l:
        with st.container(border=True):
            badge_cls = "nusa-pill-pass" if kpi_ok else "nusa-pill-fail"
            badge_txt = f"{n_pass}/8 KPI lolos" if kpi_ok else f"{n_pass}/8 KPI"
            st.markdown(
                f"""
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.35rem;">
                    <span class="nusa-eyebrow">RENCANA #1 · REKOMENDASI</span>
                    <span class="nusa-pill {badge_cls}">{badge_txt}</span>
                </div>
                <div>
                    <span class="nusa-hero-num">{fmt_id_num(ev.cost_per_teu_idr_m, 2)}</span>
                    <span class="nusa-hero-unit">Rp jt / TEU</span>
                </div>
                <div style="margin:0.35rem 0 0.75rem 0;">
                    <span class="nusa-pill {'nusa-pill-pass' if cost_delta_pct <= 0 else 'nusa-pill-fail'}">{fmt_id_num(cost_delta_pct, 1, signed=True)}%</span>
                    <span style="font-size:0.75rem;color:#5C7384;margin-left:4px;">
                        vs baseline Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt · target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}
                    </span>
                </div>
                <div style="font-size:0.71rem;font-weight:700;color:#5C7384;letter-spacing:0.05em;margin-bottom:0.35rem;">
                    RUTE AKTIF · {len(active_sorted)} DARI {len(ds.routes)}
                </div>
                """,
                unsafe_allow_html=True,
            )

            # Compact active route list
            route_list_html = []
            for m in active_sorted:
                rcol = ROUTE_BAR_COLORS.get(m.route_code, "#22738C")
                seq = "–".join(ds.routes[m.route_code].outbound_sequence)
                route_list_html.append(
                    f'<div style="display:flex;align-items:center;justify-content:space-between;padding:0.25rem 0;'
                    f'border-bottom:1px solid #F1F6F8;font-size:0.80rem;">'
                    f'<div><span style="display:inline-block;width:12px;height:3px;background:{rcol};border-radius:2px;vertical-align:middle;margin-right:6px;"></span>'
                    f'<b style="color:#0F2C40;">{m.route_code}</b> '
                    f'<span style="color:#5C7384;font-size:0.75rem;margin-left:4px;">{seq}</span></div>'
                    f'<span class="nusa-pill nusa-pill-ice">{m.vessel_type} · {fmt_id_num(m.speed_kn, 1).replace(",0","")} kn</span>'
                    f'</div>'
                )
            st.markdown("".join(route_list_html), unsafe_allow_html=True)

            # 2x2 Mini Stat Grid
            st.markdown(
                f"""
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.45rem;margin:0.7rem 0;">
                    <div style="background:#F6FAFB;border-radius:9px;padding:0.45rem 0.65rem;">
                        <div style="font-size:0.71rem;color:#5C7384;">Armada aktif</div>
                        <div style="font-family:'Barlow Semi Condensed',sans-serif;font-weight:700;font-size:1.05rem;color:#0F2C40;">{total_ships} kapal</div>
                    </div>
                    <div style="background:#F6FAFB;border-radius:9px;padding:0.45rem 0.65rem;">
                        <div style="font-size:0.71rem;color:#5C7384;">Transit maks</div>
                        <div style="font-family:'Barlow Semi Condensed',sans-serif;font-weight:700;font-size:1.05rem;color:#0F2C40;">{fmt_id_num(max_transit, 1)} hari</div>
                    </div>
                    <div style="background:#F6FAFB;border-radius:9px;padding:0.45rem 0.65rem;">
                        <div style="font-size:0.71rem;color:#5C7384;">Slot util total</div>
                        <div style="font-family:'Barlow Semi Condensed',sans-serif;font-weight:700;font-size:1.05rem;color:#0F2C40;">{fmt_id_num(ev.total_slot_util_pct, 1)}%</div>
                    </div>
                    <div style="background:#F6FAFB;border-radius:9px;padding:0.45rem 0.65rem;">
                        <div style="font-size:0.71rem;color:#5C7384;">Backhaul util</div>
                        <div style="font-family:'Barlow Semi Condensed',sans-serif;font-weight:700;font-size:1.05rem;color:#0F2C40;">{fmt_id_num(ev.return_slot_util_pct, 1)}%</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            # Nearest alternatives (#2, #3)
            if summary.found_count >= 2:
                alt_html = ['<div style="font-size:0.70rem;font-weight:700;color:#5C7384;letter-spacing:0.05em;margin-bottom:0.2rem;">ALTERNATIF TERDEKAT</div>']
                for idx_a, alt_r in enumerate(summary.records[1:3], start=2):
                    routes_short = "+".join(sorted(m.route_code for m in alt_r.evaluation.active_modes))
                    alt_html.append(
                        f'<div style="display:flex;justify-content:space-between;font-size:0.78rem;padding:0.12rem 0;color:#3B5263;">'
                        f'<span><b>#{idx_a}</b> {alt_r.config_id} <span style="color:#8CA0AE;">({routes_short})</span></span>'
                        f'<b style="font-family:Barlow Semi Condensed,sans-serif;color:#0F2C40;">{fmt_id_num(alt_r.evaluation.cost_per_teu_idr_m, 2)}</b>'
                        f'</div>'
                    )
                st.markdown("".join(alt_html), unsafe_allow_html=True)

            st.markdown("<div style='height:0.45rem'></div>", unsafe_allow_html=True)
            b1, b2 = st.columns([1.45, 1.0])
            if b1.button("View Full Configuration", type="primary", width="stretch", key="btn_ov_view_full"):
                select_configuration(top_rec)
                navigate_to("Solution Detail")
            if b2.button("Bandingkan", width="stretch", key="btn_ov_explorer"):
                navigate_to("Configuration Explorer")

    with hero_r:
        with st.container(border=True):
            m_top1, m_top2 = st.columns([2.2, 1.0])
            m_top1.markdown("**Peta Jaringan Maritim KPNB (9 Pelabuhan)**")
            show_cand = m_top2.checkbox("Tampilkan rute kandidat", value=False, key="chk_ov_map_cand")

            fig_map = build_network_map(
                ds,
                ev,
                show_inactive=show_cand,
                direction_filter="Both Directions",
                highlight_route="All Active Routes",
                compact=True,
            )
            st.plotly_chart(fig_map, width="stretch")

            # Transshipment per minggu bar strip (matches Screen 01 bottom-right overlay!)
            ts_cards = []
            for tp in ds.transshipment_ports:
                vol = ev.transship_by_port.get(tp, 0.0)
                lim = ds.ports[tp].transshipment_yard_limit or 1.0
                pct_u = min(100.0, 100.0 * vol / lim)
                bar_col = "#D97706" if pct_u >= 92.0 else "#2FB8B7"
                ts_cards.append(
                    f'<div style="flex:1;background:#F6FAFB;border:1px solid #E2EEF2;border-radius:9px;padding:0.42rem 0.65rem;">'
                    f'<div style="display:flex;justify-content:space-between;font-size:0.74rem;margin-bottom:4px;">'
                    f'<span><b>{tp}</b> <span style="color:#6B8292;">{ds.ports[tp].name.split()[0]}</span></span>'
                    f'<b style="font-family:Barlow Semi Condensed,sans-serif;color:#0F2C40;">{vol:.0f}/{lim:.0f} TEU</b></div>'
                    f'<div style="height:5px;background:#DCE7EC;border-radius:999px;overflow:hidden;">'
                    f'<div style="height:5px;width:{pct_u:.1f}%;background:{bar_col};border-radius:999px;"></div></div></div>'
                )
            st.markdown(
                f'<div style="font-size:0.70rem;font-weight:700;color:#5C7384;letter-spacing:0.04em;margin:0.15rem 0 0.3rem 0;">TRANSSHIPMENT PER MINGGU (KAPASITAS YARD HUB)</div>'
                f'<div style="display:flex;gap:0.5rem;">{"".join(ts_cards)}</div>',
                unsafe_allow_html=True,
            )

    # =========================================================================
    # 3. 5-CARD KPI UTAMA VS BASELINE (WITH VISUAL RANGE TRACKS)
    # =========================================================================
    st.markdown("<div style='height: 0.45rem'></div>", unsafe_allow_html=True)
    st.markdown("**KPI utama vs baseline**")
    k1, k2, k3, k4, k5 = st.columns(5)

    # 1) Cost per TEU
    c_max = max(base_ev.cost_per_teu_idr_m, t.max_cost_per_teu_idr_m, ev.cost_per_teu_idr_m) * 1.1
    k1.markdown(
        render_nusa_kpi_track_card(
            title="Cost per TEU",
            value_str=fmt_id_num(ev.cost_per_teu_idr_m, 2),
            unit_str="Rp juta / TEU",
            delta_badge=f"{fmt_id_num(cost_delta_pct, 1, signed=True)}%",
            delta_positive=(ev.cost_per_teu_idr_m <= base_ev.cost_per_teu_idr_m),
            target_line=f"target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}",
            actual_pct=100.0 * ev.cost_per_teu_idr_m / c_max,
            target_pct=100.0 * t.max_cost_per_teu_idr_m / c_max,
            baseline_pct=100.0 * base_ev.cost_per_teu_idr_m / c_max,
            passed=ev.kpi_pass["KPI_1_cost_per_teu"],
        ),
        unsafe_allow_html=True,
    )

    # 2) Biaya operasi
    ann_b = ev.annual_total_cost_idr_m / 1000.0
    base_b = base_ev.annual_total_cost_idr_m / 1000.0
    tgt_b = t.max_annual_cost_idr_m / 1000.0
    ann_pct = 100.0 * (ann_b - base_b) / base_b if base_b > 0 else 0.0
    b_max = max(base_b, tgt_b, ann_b) * 1.1
    k2.markdown(
        render_nusa_kpi_track_card(
            title="Biaya operasi",
            value_str=fmt_id_num(ann_b, 1),
            unit_str="Rp miliar / tahun",
            delta_badge=f"{fmt_id_num(ann_pct, 1, signed=True)}%",
            delta_positive=(ann_b <= base_b),
            target_line=f"target ≤ {fmt_id_num(tgt_b, 0)}",
            actual_pct=100.0 * ann_b / b_max,
            target_pct=100.0 * tgt_b / b_max,
            baseline_pct=100.0 * base_b / b_max,
            passed=ev.kpi_pass["KPI_2_annual_cost"],
        ),
        unsafe_allow_html=True,
    )

    # 3) Kontribusi operasi
    con_b = ev.annual_contribution_idr_m / 1000.0
    base_con_b = base_ev.annual_contribution_idr_m / 1000.0
    swing_b = con_b - base_con_b
    k3.markdown(
        render_nusa_kpi_track_card(
            title="Kontribusi operasi",
            value_str=f"{'+' if con_b >= 0 else '-'}{fmt_id_num(abs(con_b), 2)}",
            unit_str="Rp miliar / tahun",
            delta_badge=f"+{fmt_id_num(swing_b, 1)} M" if swing_b >= 0 else f"{fmt_id_num(swing_b, 1)} M",
            delta_positive=(con_b >= 0),
            target_line="impas tercapai" if con_b >= 0 else "defisit operasi",
            actual_pct=min(92.0, max(12.0, 50.0 + con_b * 1.8)),
            target_pct=50.0,
            baseline_pct=12.0,
            passed=(con_b >= 0),
        ),
        unsafe_allow_html=True,
    )

    # 4) Emisi CO2
    co2_pct = 100.0 * (ev.annual_co2_ton - base_ev.annual_co2_ton) / base_ev.annual_co2_ton if base_ev.annual_co2_ton > 0 else 0.0
    co2_max = max(base_ev.annual_co2_ton, t.max_annual_co2_ton, ev.annual_co2_ton) * 1.1
    k4.markdown(
        render_nusa_kpi_track_card(
            title="Emisi CO₂",
            value_str=fmt_id_num(ev.annual_co2_ton, 0),
            unit_str="ton / tahun",
            delta_badge=f"{fmt_id_num(co2_pct, 1, signed=True)}%",
            delta_positive=(ev.annual_co2_ton <= base_ev.annual_co2_ton),
            target_line=f"target ≤ {fmt_id_num(t.max_annual_co2_ton, 0)}",
            actual_pct=100.0 * ev.annual_co2_ton / co2_max,
            target_pct=100.0 * t.max_annual_co2_ton / co2_max,
            baseline_pct=100.0 * base_ev.annual_co2_ton / co2_max,
            passed=ev.kpi_pass["KPI_6_co2_emissions"],
        ),
        unsafe_allow_html=True,
    )

    # 5) Pemenuhan permintaan
    ful_diff = ev.total_demand_fulfillment_pct - base_ev.total_demand_fulfillment_pct
    k5.markdown(
        render_nusa_kpi_track_card(
            title="Pemenuhan permintaan",
            value_str=f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
            unit_str=f"{ev.weekly_shipped_teu:.0f} dari {ev.weekly_demand_teu:.0f} TEU / minggu",
            delta_badge=f"{fmt_id_num(ful_diff, 1, signed=True)} pp",
            delta_positive=(ev.total_demand_fulfillment_pct >= 100.0 * t.min_total_demand_fulfillment),
            target_line=f"target ≥ {100.0 * t.min_total_demand_fulfillment:.0f}%",
            actual_pct=ev.total_demand_fulfillment_pct,
            target_pct=100.0 * t.min_total_demand_fulfillment,
            baseline_pct=base_ev.total_demand_fulfillment_pct,
            passed=ev.kpi_pass["KPI_5_demand_fulfillment"],
        ),
        unsafe_allow_html=True,
    )

    # =========================================================================
    # 4. MIDDLE 2-COLUMN: RUTE AKTIF TABLE + COMPACT 8-KPI SCORECARD RING
    # =========================================================================
    st.markdown("<div style='height: 0.55rem'></div>", unsafe_allow_html=True)
    mid_l, mid_r = st.columns([1.45, 1.0])

    with mid_l:
        with st.container(border=True):
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.5rem;">'
                f'<span style="font-weight:700;font-size:0.98rem;color:#0F2C40;">Rute aktif '
                f'<span class="nusa-pill nusa-pill-gray" style="margin-left:6px;">{len(active_sorted)} dari {len(ds.routes)} rute kandidat</span></span>'
                f'<span style="font-size:0.75rem;color:#5C7384;">Batas transit ≤ {fmt_id_num(t.max_one_way_transit_days, 1)} hari</span></div>',
                unsafe_allow_html=True,
            )
            rows_html = []
            for m in active_sorted:
                rcol = ROUTE_BAR_COLORS.get(m.route_code, "#22738C")
                cap = ds.vessels[m.vessel_type].capacity_teu
                pills = render_port_sequence_html(ds.routes[m.route_code].outbound_sequence, ds.transshipment_ports)
                tr_pct = min(100.0, 100.0 * m.one_way_transit_days / max(t.max_one_way_transit_days, 1e-6))
                tr_col = "#D97706" if tr_pct >= 90.0 else "#2FB8B7"
                rows_html.append(
                    f'<div style="display:grid;grid-template-columns:0.45fr 2.4fr 0.9fr 0.55fr 0.6fr 0.6fr 0.95fr;align-items:center;gap:0.35rem;'
                    f'padding:0.48rem 0;border-bottom:1px solid #EEF5F7;font-size:0.80rem;">'
                    f'<div><span style="display:inline-block;width:3px;height:18px;background:{rcol};border-radius:2px;vertical-align:middle;margin-right:6px;"></span><b>{m.route_code}</b></div>'
                    f'<div>{pills}</div>'
                    f'<div><span class="nusa-pill nusa-pill-ice">{m.vessel_type} · {cap} TEU</span></div>'
                    f'<div style="font-weight:600;">{fmt_id_num(m.speed_kn, 1).replace(",0","")} kn</div>'
                    f'<div style="color:#5C7384;">{m.frequency_per_week}×/mgg</div>'
                    f'<div style="font-weight:600;">{m.vessels_required} kapal</div>'
                    f'<div><div style="font-weight:700;font-size:0.78rem;color:#0F2C40;">{fmt_id_num(m.one_way_transit_days, 1)} hr</div>'
                    f'<div style="height:4px;background:#E6F0F3;border-radius:999px;margin-top:2px;">'
                    f'<div style="height:4px;width:{tr_pct:.1f}%;background:{tr_col};border-radius:999px;"></div></div></div>'
                    f'</div>'
                )
            st.markdown("".join(rows_html), unsafe_allow_html=True)
            st.markdown(
                f'<div style="display:flex;gap:1.1rem;font-size:0.75rem;color:#5C7384;padding-top:0.55rem;">'
                f'<span><b>{total_ships} kapal beroperasi:</b> {own_ships} milik · {cht_ships} charter</span>'
                f'<span><b>{lay_ships} kapal lay-up</b></span>'
                f'<span><b>Transit terlama:</b> {fmt_id_num(max_transit, 1)} hari</span></div>',
                unsafe_allow_html=True,
            )

    with mid_r:
        with st.container(border=True):
            ring_cls = "" if kpi_ok else "nusa-ring-wrap-fail"
            ring_c = "" if kpi_ok else "nusa-ring-fail"
            base_pass = sum(base_ev.kpi_pass.values())
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">'
                f'<span style="font-weight:700;font-size:0.98rem;color:#0F2C40;">KPI scorecard</span>'
                f'<span class="nusa-pill {"nusa-pill-pass" if kpi_ok else "nusa-pill-fail"}">{n_pass}/8 lolos</span></div>'
                f'<div class="nusa-ring-wrap {ring_cls}">'
                f'<div class="nusa-ring {ring_c}">{n_pass}/8</div>'
                f'<div><div style="font-weight:700;font-size:0.86rem;color:#0F2C40;">'
                f'{"Semua target Tabel C.1 terpenuhi" if kpi_ok else "Sebagian target KPI belum terpenuhi"}</div>'
                f'<div style="font-size:0.75rem;color:#5C7384;">Baseline saat ini hanya lolos {base_pass} dari 8 KPI</div></div></div>',
                unsafe_allow_html=True,
            )

            kpi_lines = [
                ("Cost per TEU", f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}", fmt_id_num(ev.cost_per_teu_idr_m, 2), ev.kpi_pass["KPI_1_cost_per_teu"]),
                ("Biaya operasi tahunan", f"≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)}", fmt_id_num(ev.annual_total_cost_idr_m/1000, 1), ev.kpi_pass["KPI_2_annual_cost"]),
                ("Slot utilization total", f"≥ {fmt_id_num(100*t.min_total_slot_util, 1)}", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", ev.kpi_pass["KPI_3_total_slot_util"]),
                ("Slot utilization arah balik", f"≥ {fmt_id_num(100*t.min_return_slot_util, 1)}", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", ev.kpi_pass["KPI_4_return_slot_util"]),
                ("Pemenuhan permintaan", f"≥ {100*t.min_total_demand_fulfillment:.0f}%", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", ev.kpi_pass["KPI_5_demand_fulfillment"]),
                ("Emisi CO₂", f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}", fmt_id_num(ev.annual_co2_ton, 0), ev.kpi_pass["KPI_6_co2_emissions"]),
                ("Intensitas emisi", f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}", fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3), ev.kpi_pass["KPI_7_emission_intensity"]),
                ("Kepatuhan frekuensi & transit", f"0 · ≤{fmt_id_num(t.max_one_way_transit_days, 1)} hr", f"{ev.total_kpi8_violations}", ev.kpi_pass["KPI_8_compliance"]),
            ]
            line_html = []
            for lbl, tgt_s, act_s, ok in kpi_lines:
                icon = '<span style="color:#10B981;font-weight:700;">✓</span>' if ok else '<span style="color:#DC2626;font-weight:700;">✕</span>'
                line_html.append(
                    f'<div style="display:flex;justify-content:space-between;align-items:center;padding:0.24rem 0;'
                    f'border-bottom:1px solid #F1F6F8;font-size:0.79rem;">'
                    f'<span>{icon} &nbsp;{lbl}</span>'
                    f'<span><span style="color:#8CA0AE;font-size:0.73rem;margin-right:8px;">{tgt_s}</span>'
                    f'<b style="font-family:Barlow Semi Condensed,sans-serif;color:#0F2C40;">{act_s}</b></span></div>'
                )
            st.markdown("".join(line_html), unsafe_allow_html=True)

    # =========================================================================
    # 5. 3-COLUMN ANALYTICS ROW: KOMPOSISI BIAYA | PEMENUHAN PORT | ARMADA
    # =========================================================================
    st.markdown("<div style='height: 0.45rem'></div>", unsafe_allow_html=True)
    an1, an2, an3 = st.columns([1.15, 1.15, 0.95])

    with an1:
        with st.container(border=True):
            st.markdown(
                '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.2rem;">'
                '<span style="font-weight:700;font-size:0.93rem;color:#0F2C40;">Komposisi biaya</span>'
                '<span style="font-size:0.72rem;color:#6B8292;">Rp miliar / tahun</span></div>',
                unsafe_allow_html=True,
            )
            dc1, dc2 = st.columns([1.05, 1.1])
            with dc1:
                st.plotly_chart(build_cost_donut_chart(ev), width="stretch")
            with dc2:
                st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)
                items_c = [
                    ("#0F2C40", "Armada", ev.annual_fleet_cost_idr_m / 1000.0),
                    ("#22738C", "Bahan bakar", ev.annual_fuel_cost_idr_m / 1000.0),
                    ("#2FB8B7", "Handling & TS", (ev.annual_od_handling_cost_idr_m + ev.annual_transshipment_cost_idr_m) / 1000.0),
                    ("#83E7DE", "Port call", ev.annual_port_call_cost_idr_m / 1000.0),
                ]
                leg_h = "".join(
                    f'<div style="display:flex;justify-content:space-between;font-size:0.78rem;padding:0.24rem 0;">'
                    f'<span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{col};margin-right:6px;"></span>{nm}</span>'
                    f'<b style="font-family:Barlow Semi Condensed,sans-serif;">{fmt_id_num(val, 1)}</b></div>'
                    for col, nm, val in items_c
                )
                st.markdown(leg_h, unsafe_allow_html=True)

    with an2:
        with st.container(border=True):
            st.markdown(
                '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.15rem;">'
                '<span style="font-weight:700;font-size:0.93rem;color:#0F2C40;">Pemenuhan per pelabuhan</span>'
                '<span style="font-size:0.72rem;color:#6B8292;">3TP ≥95% · lainnya ≥85%</span></div>',
                unsafe_allow_html=True,
            )
            st.plotly_chart(build_nusa_port_fulfillment_chart(ds, ev, height=205), width="stretch")

    with an3:
        with st.container(border=True):
            st.markdown(
                '<div style="font-weight:700;font-size:0.93rem;color:#0F2C40;margin-bottom:0.45rem;">Komposisi armada</div>',
                unsafe_allow_html=True,
            )
            st.markdown(render_nusa_fleet_grid_html(ev), unsafe_allow_html=True)

    # =========================================================================
    # 6. BOTTOM ROW: DARK NIGHT TEAL EXECUTIVE TAKEAWAY + LANGKAH BERIKUTNYA
    # =========================================================================
    st.markdown("<div style='height: 0.45rem'></div>", unsafe_allow_html=True)
    bot_l, bot_r = st.columns([1.85, 1.0])

    with bot_l:
        routes_txt = ", ".join(m.route_code for m in active_sorted)
        rev_diff = (ev.annual_revenue_idr_m - base_ev.annual_revenue_idr_m) / 1000.0
        ei_pct = 100.0 * (ev.emission_intensity_kg_per_teu_km - base_ev.emission_intensity_kg_per_teu_km) / base_ev.emission_intensity_kg_per_teu_km
        max_hub = max(
            ((tp, 100.0 * ev.transship_by_port.get(tp, 0.0) / (ds.ports[tp].transshipment_yard_limit or 1.0)) for tp in ds.transshipment_ports),
            key=lambda x: x[1],
            default=("TSM", 0.0),
        )
        st.markdown(
            f"""
            <div class="nusa-dark-banner">
                <div class="eyebrow">✦ Executive takeaway</div>
                <div class="body-txt">
                    Dengan <b>{len(active_sorted)} rute aktif ({routes_txt})</b> dan total <b>{total_ships} kapal</b>,
                    biaya per TEU turun dari <b>Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt</b> menjadi
                    <b>Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt</b> ({fmt_id_num(cost_delta_pct, 1, signed=True)}%).
                    Kontribusi operasi membaik menjadi <b>{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M/thn</b>,
                    emisi CO₂ turun <b>{fmt_id_num(abs(co2_pct), 1)}%</b>, dan seluruh pelabuhan prioritas 3TP terlayani sesuai target.
                    <div style="font-size:0.78rem;color:#FDE68A;margin-top:0.4rem;">
                        Catatan kapasitas hub: <b>{max_hub[0]}</b> terpakai {fmt_id_num(max_hub[1], 1)}% dari kapasitas transshipment — uji ketahanannya di Sensitivity Analysis.
                    </div>
                </div>
                <div class="nusa-dark-subgrid">
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Pendapatan</div>
                        <div class="val">Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 1)} M</div>
                        <div class="sub">{fmt_id_num(rev_diff, 1, signed=True)} M vs baseline</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Intensitas emisi</div>
                        <div class="val">{fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3)}</div>
                        <div class="sub">kg CO₂/TEU-km · {fmt_id_num(ei_pct, 1, signed=True)}%</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Pelanggaran layanan</div>
                        <div class="val">{ev.total_kpi8_violations}</div>
                        <div class="sub">baseline: {base_ev.total_kpi8_violations} pelanggaran</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with bot_r:
        with st.container(border=True):
            st.markdown("**Langkah berikutnya**")
            if st.button("Configuration Explorer — Bandingkan Top-20 alternatif", width="stretch", key="btn_ov_next_exp"):
                navigate_to("Configuration Explorer")
            if st.button("Solution Detail — Rute, armada, biaya & KPI lengkap", width="stretch", key="btn_ov_next_sol"):
                select_configuration(top_rec)
                navigate_to("Solution Detail")
            if st.button("Sensitivity Analysis — Uji demand, harga BBM & transit", width="stretch", key="btn_ov_next_sens"):
                select_configuration(top_rec)
                navigate_to("Sensitivity Analysis")
