"""Screen 01: NUSA Overview (Ringkasan Jaringan)."""

from __future__ import annotations

import streamlit as st

from app.components.charts import (
    build_cost_donut_chart,
    build_nusa_port_fulfillment_chart,
)
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_card_header,
    render_exception_badge,
    render_nusa_fleet_grid_html,
    render_nusa_kpi_track_card,
    render_nusa_skeleton,
    render_nusa_stat_strip,
    render_page_banner,
    render_port_sequence_html,
    render_vessel_class_badge,
)
from app.components.nusa_map import render_nusa_network_map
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

ROUTE_DOT_COLORS = {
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

    render_page_banner("Ringkasan Jaringan", "", breadcrumb="Overview")

    all_objectives = list(ObjectiveMode)
    cur_obj_val = st.session_state.get("explorer_objective", ObjectiveMode.MIN_COST_PER_TEU.value)
    try:
        cur_obj = ObjectiveMode(cur_obj_val)
    except ValueError:
        cur_obj = ObjectiveMode.MIN_COST_PER_TEU

    # Auto-compute Top-5 for fast cold-start on unmodified Casebook baseline
    summary = st.session_state.get("explorer_search_summary")
    scenario_active = st.session_state.get("explorer_scenario", "base")
    if summary is None and not modified and cur_obj == ObjectiveMode.MIN_COST_PER_TEU:
        with st.spinner("Menghitung rekomendasi jaringan..."):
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

    # 1. Objective & Action Strip
    g1, g2, g3, g4 = st.columns([2.1, 1.25, 0.85, 0.95])
    with g1:
        chosen_obj = st.selectbox(
            "Ranking Objective",
            options=all_objectives,
            index=all_objectives.index(cur_obj),
            format_func=_format_objective_option,
            key="sel_overview_objective",
            help="Tujuan utama untuk mengurutkan rencana terbaik.",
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
        with st.spinner(f"Menghitung rencana terbaik untuk {obj_meta['label']}..."):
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
        st.markdown("<div style='height: 30px'></div>", unsafe_allow_html=True)
        if has_fresh:
            st.markdown(
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">{summary.found_count} rencana dievaluasi</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(render_exception_badge("Perlu hitung ulang", level="warn"), unsafe_allow_html=True)

    with g3:
        st.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
        if st.button("Hitung ulang", width="stretch", key="btn_ov_recalc"):
            _run_overview_search(bypass=False)

    with g4:
        st.markdown("<div style='height: 24px'></div>", unsafe_allow_html=True)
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

    # Freshness gate with unified skeleton
    if not has_fresh:
        with st.container(border=True):
            st.markdown(
                render_nusa_skeleton(
                    lines=3,
                    height_px=108,
                    note=f"Tujuan ({obj_meta['label']}) atau dataset ({ds_name}) berubah. Jalankan optimasi untuk memperbarui rekomendasi #1.",
                ),
                unsafe_allow_html=True,
            )
            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            q1, q2, q3 = st.columns([1.4, 1.1, 1.1])
            if q1.button("Generate Configurations", type="primary", width="stretch", key="btn_ov_generate"):
                _run_overview_search(bypass=False)
            if q2.button("Buka Configuration Explorer", width="stretch", key="btn_ov_open_explorer_empty"):
                navigate_to("Configuration Explorer")
            if q3.button("Edit Input Data", width="stretch", key="btn_ov_update_data_empty"):
                navigate_to("Input Data")

        st.markdown("##### Kondisi baseline (R1 + R7)")
        st.markdown(
            render_nusa_stat_strip(
                [
                    ("Cost per TEU", f"Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt", "baseline", ""),
                    ("Biaya operasi", f"Rp {fmt_id_num(base_ev.annual_total_cost_idr_m / 1000, 1)} M", "per tahun", ""),
                    ("Kontribusi", f"-Rp {fmt_id_num(abs(base_ev.annual_contribution_idr_m) / 1000, 1)} M", "defisit operasi", "#B91C1C"),
                    ("Emisi CO₂", f"{fmt_id_num(base_ev.annual_co2_ton, 0)} t", "per tahun", ""),
                ]
            ),
            unsafe_allow_html=True,
        )
        return

    # =========================================================================
    # 2. HERO 2-COLUMN SPLIT: PLAN #1 SUMMARY + INTERACTIVE MAP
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
            kpi_ex = "" if kpi_ok else render_exception_badge(f"{n_pass}/8 KPI", level="error")
            delta_col = "#047857" if cost_delta_pct <= 0 else "#B91C1C"

            def _svg_donut(pct: float, main_txt: str, stroke_col: str, size: int = 54, sw: int = 5, sub_txt: str = "") -> str:
                r = (size - sw) / 2.0
                c = 2.0 * 3.14159265 * r
                clamped = max(0.0, min(100.0, float(pct)))
                dash = c * clamped / 100.0
                cx = size / 2.0
                if sub_txt:
                    text_els = (
                        f'<text x="{cx:.1f}" y="{cx - 4:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-family="Plus Jakarta Sans, Inter, sans-serif" font-size="14" font-weight="800" fill="#0F2C40">{main_txt}</text>'
                        f'<text x="{cx:.1f}" y="{cx + 11:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-family="Inter, sans-serif" font-size="11" font-weight="600" fill="#4E6778">{sub_txt}</text>'
                    )
                else:
                    text_els = (
                        f'<text x="{cx:.1f}" y="{cx:.1f}" text-anchor="middle" dominant-baseline="central" '
                        f'font-family="Plus Jakarta Sans, Inter, sans-serif" font-size="12" font-weight="700" fill="#0F2C40">{main_txt}</text>'
                    )
                return (
                    f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="display:block;flex-shrink:0;">'
                    f'<circle cx="{cx:.1f}" cy="{cx:.1f}" r="{r:.1f}" fill="none" stroke="#E2EEF2" stroke-width="{sw}"/>'
                    f'<circle cx="{cx:.1f}" cy="{cx:.1f}" r="{r:.1f}" fill="none" stroke="{stroke_col}" stroke-width="{sw}" '
                    f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {c:.1f}" transform="rotate(-90 {cx:.1f} {cx:.1f})"/>'
                    f'{text_els}</svg>'
                )

            # Visual metrics for Hero Snapshot
            kpi_ring_col = "#2FB8B7" if kpi_ok else "#B91C1C"
            kpi_ring_svg = _svg_donut(100.0 * n_pass / 8.0, f"{n_pass}/8", kpi_ring_col, size=64, sw=6, sub_txt="KPI")

            bar_scale = max(base_ev.cost_per_teu_idr_m, ev.cost_per_teu_idr_m, t.max_cost_per_teu_idr_m, 1.0) * 1.06
            base_w = min(100.0, 100.0 * base_ev.cost_per_teu_idr_m / bar_scale)
            plan_w = min(100.0, 100.0 * ev.cost_per_teu_idr_m / bar_scale)
            tgt_w = min(98.0, 100.0 * t.max_cost_per_teu_idr_m / bar_scale)

            co2_delta_pct = (
                100.0 * (ev.annual_co2_ton - base_ev.annual_co2_ton) / base_ev.annual_co2_ton
                if base_ev.annual_co2_ton > 0
                else 0.0
            )
            co2_ring_pct = min(100.0, abs(co2_delta_pct)) if co2_delta_pct < 0 else 100.0
            co2_ring_col = "#22738C" if co2_delta_pct <= 0 else "#B91C1C"
            co2_center = f"{fmt_id_num(co2_delta_pct, 0, signed=True)}%"

            total_avail_ships = sum(fb.owned_available + fb.max_charter for fb in ev.fleet.by_type.values()) or 1
            fleet_parts = [f"{ev.fleet.by_type[vt].required}{vt}" for vt in ("L", "M", "S") if ev.fleet.by_type[vt].required > 0]
            fleet_short = " · ".join(fleet_parts) if fleet_parts else "0"

            fulf_ring_svg = _svg_donut(ev.total_demand_fulfillment_pct, f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", "#2FB8B7", size=54, sw=5)
            co2_ring_svg = _svg_donut(co2_ring_pct, co2_center, co2_ring_col, size=54, sw=5)
            fleet_ring_svg = _svg_donut(100.0 * total_ships / total_avail_ships, f"{total_ships}", "#0F2C40", size=54, sw=5)

            route_chips = []
            for m in active_sorted:
                rcol = ROUTE_DOT_COLORS.get(m.route_code, "#22738C")
                spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")
                route_chips.append(
                    f'<div class="nusa-hero-route-chip">'
                    f'<span style="display:inline-flex;align-items:center;gap:6px;font-weight:700;color:#0F2C40;">'
                    f'<span style="width:8px;height:8px;border-radius:50%;background:{rcol};display:inline-block;"></span>{m.route_code}</span>'
                    f'<span style="color:#4E6778;font-variant-numeric:tabular-nums;white-space:nowrap;">{m.vessel_type} · {spd_s} kn</span>'
                    f'</div>'
                )

            hero_html = (
                f'{render_card_header("Rencana #1", exception_html=kpi_ex)}'
                f'<div class="nusa-hero-top">'
                f'<div>'
                f'<div><span class="nusa-hero-num">{fmt_id_num(ev.cost_per_teu_idr_m, 2)}</span>'
                f'<span class="nusa-hero-unit">Rp jt / TEU</span></div>'
                f'<div style="margin-top:4px;font-size:var(--fs-sm);color:#4E6778;">'
                f'<span style="font-weight:700;color:{delta_col};">{fmt_id_num(cost_delta_pct, 1, signed=True)}%</span> dari baseline</div>'
                f'</div>'
                f'{kpi_ring_svg}'
                f'</div>'
                f'<div class="nusa-hero-comp">'
                f'<div class="nusa-hero-comp-head"><span>Biaya per TEU</span><span>Target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}</span></div>'
                f'<div class="nusa-hero-bars">'
                f'<div class="nusa-hero-bar-row">'
                f'<span style="color:#4E6778;">Baseline</span>'
                f'<div class="nusa-hero-bar-track">'
                f'<div class="nusa-hero-bar-fill" style="width:{base_w:.1f}%;background:#CBD5E1;"></div>'
                f'<div class="nusa-hero-bar-tgt" style="left:{tgt_w:.1f}%;"></div>'
                f'</div>'
                f'<span style="text-align:right;color:#4E6778;font-variant-numeric:tabular-nums;">Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)}</span>'
                f'</div>'
                f'<div class="nusa-hero-bar-row">'
                f'<span style="font-weight:700;color:#0F2C40;">Rencana #1</span>'
                f'<div class="nusa-hero-bar-track">'
                f'<div class="nusa-hero-bar-fill" style="width:{plan_w:.1f}%;background:linear-gradient(90deg,#0F2C40 0%,#2FB8B7 100%);"></div>'
                f'<div class="nusa-hero-bar-tgt" style="left:{tgt_w:.1f}%;"></div>'
                f'</div>'
                f'<span style="text-align:right;font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;">Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)}</span>'
                f'</div>'
                f'</div></div>'
                f'<div class="nusa-hero-gauges">'
                f'<div class="nusa-hero-gauge">{fulf_ring_svg}<span class="nusa-hero-gauge-lbl">Pemenuhan</span></div>'
                f'<div class="nusa-hero-gauge">{co2_ring_svg}<span class="nusa-hero-gauge-lbl">Emisi CO₂</span></div>'
                f'<div class="nusa-hero-gauge">{fleet_ring_svg}<span class="nusa-hero-gauge-lbl">Kapal ({fleet_short})</span></div>'
                f'</div>'
                f'<div style="display:flex;justify-content:space-between;align-items:center;font-size:var(--fs-sm);color:#4E6778;margin-bottom:6px;">'
                f'<span style="font-weight:600;color:#0F2C40;">Rute aktif</span><span>{len(active_sorted)} dari {len(ds.routes)}</span></div>'
                f'<div class="nusa-hero-routes">{"".join(route_chips)}</div>'
            )
            st.markdown(hero_html, unsafe_allow_html=True)

            b1, b2 = st.columns([1.45, 1.0])
            if b1.button("View Full Configuration", type="primary", width="stretch", key="btn_ov_view_full"):
                select_configuration(top_rec)
                navigate_to("Solution Detail")
            if b2.button("Bandingkan", width="stretch", key="btn_ov_explorer"):
                navigate_to("Configuration Explorer")

    with hero_r:
        render_nusa_network_map(
            ds,
            ev,
            mode="overview",
            show_inactive_default=False,
            direction_filter="Both Directions",
            highlight_route="All Active Routes",
            height_px=476,
        )

    # =========================================================================
    # 3. 5-CARD KPI UTAMA VS BASELINE
    # =========================================================================
    st.markdown("<div style='height: 8px'></div>", unsafe_allow_html=True)
    st.markdown("**KPI utama vs baseline**")
    k1, k2, k3, k4, k5 = st.columns(5)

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

    ful_diff = ev.total_demand_fulfillment_pct - base_ev.total_demand_fulfillment_pct
    k5.markdown(
        render_nusa_kpi_track_card(
            title="Pemenuhan permintaan",
            value_str=f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
            unit_str=f"{ev.weekly_shipped_teu:.0f} / {ev.weekly_demand_teu:.0f} TEU per minggu",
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
    # 4. MIDDLE 2-COLUMN: RUTE AKTIF + 8-KPI SCORECARD
    # =========================================================================
    st.markdown("<div style='height: 8px'></div>", unsafe_allow_html=True)
    mid_l, mid_r = st.columns([1.45, 1.0])

    with mid_l:
        with st.container(border=True):
            header_html = render_card_header(
                "Rute aktif",
                meta=f"{len(active_sorted)} dari {len(ds.routes)} rute, transit ≤ {fmt_id_num(t.max_one_way_transit_days, 1)} hr",
            )
            col_head_html = (
                '<div class="nusa-route-grid nusa-route-head">'
                '<div>Rute</div>'
                '<div>Urutan singgah</div>'
                '<div>Kapal</div>'
                '<div>Kecepatan</div>'
                '<div>Frek</div>'
                '<div>Armada</div>'
                '<div>Transit</div>'
                '</div>'
            )
            rows_html = []
            for m in active_sorted:
                rcol = ROUTE_DOT_COLORS.get(m.route_code, "#22738C")
                pills = render_port_sequence_html(ds.routes[m.route_code].outbound_sequence, ds.transshipment_ports)
                ship_badge = render_vessel_class_badge(m.vessel_type, "owned")
                tr_pct = min(100.0, 100.0 * m.one_way_transit_days / max(t.max_one_way_transit_days, 1e-6))
                tr_col = "#D97706" if tr_pct >= 90.0 else "#2FB8B7"
                spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")
                rows_html.append(
                    f'<div class="nusa-route-grid nusa-route-row">'
                    f'<div><span style="display:inline-block;width:7px;height:7px;background:{rcol};border-radius:50%;vertical-align:middle;margin-right:6px;"></span><b>{m.route_code}</b></div>'
                    f'<div>{pills}</div>'
                    f'<div>{ship_badge}</div>'
                    f'<div style="font-weight:600;font-variant-numeric:tabular-nums;">{spd_s} kn</div>'
                    f'<div style="color:#4E6778;">{m.frequency_per_week}x/mgg</div>'
                    f'<div style="font-weight:600;font-variant-numeric:tabular-nums;">{m.vessels_required} kapal</div>'
                    f'<div><div style="font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;">{fmt_id_num(m.one_way_transit_days, 1)} hr</div>'
                    f'<div style="height:4px;background:#E6F0F3;border-radius:999px;margin-top:3px;">'
                    f'<div style="height:4px;width:{tr_pct:.1f}%;background:{tr_col};border-radius:999px;"></div></div></div>'
                    f'</div>'
                )

            layup_types = ", ".join(
                f"{ev.fleet.by_type[vt].layup} kelas {vt}" for vt in ("L", "M", "S") if ev.fleet.by_type[vt].layup > 0
            )
            layup_sub = layup_types if layup_types else "Tidak ada"
            hub_codes = ", ".join(ds.transshipment_ports)

            summary_html = (
                f'<div>'
                f'<div class="nusa-route-summary">'
                f'<div class="nusa-route-sum-tile">'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">Armada aktif</div>'
                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;margin-top:2px;">{total_ships} kapal</div>'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">{own_ships} milik · {cht_ships} charter</div>'
                f'</div>'
                f'<div class="nusa-route-sum-tile">'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">Kapal lay-up</div>'
                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;margin-top:2px;">{lay_ships} kapal</div>'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">{layup_sub}</div>'
                f'</div>'
                f'<div class="nusa-route-sum-tile">'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">Transit terlama</div>'
                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;margin-top:2px;">{fmt_id_num(max_transit, 1)} hari</div>'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">Batas ≤ {fmt_id_num(t.max_one_way_transit_days, 1)} hari</div>'
                f'</div>'
                f'</div>'
                f'<div class="nusa-route-legend">'
                f'<span><span class="nusa-port-chip nusa-port-hub" style="margin-right:6px;">HUB</span>Hub transshipment ({hub_codes})</span>'
                f'<span><span class="nusa-port-chip" style="margin-right:6px;">PORT</span>Pelabuhan cabang</span>'
                f'</div>'
                f'</div>'
            )

            st.markdown(
                f'<div class="nusa-route-wrap">'
                f'<div>{header_html}{col_head_html}{"".join(rows_html)}</div>'
                f'{summary_html}'
                f'</div>',
                unsafe_allow_html=True,
            )

    with mid_r:
        with st.container(border=True):
            ring_cls = "" if kpi_ok else "nusa-ring-wrap-fail"
            ring_c = "" if kpi_ok else "nusa-ring-fail"
            base_pass = sum(base_ev.kpi_pass.values())
            sc_ex = "" if kpi_ok else render_exception_badge(f"{8 - n_pass} gagal", level="error")

            cost_sc = max(ev.cost_per_teu_idr_m, t.max_cost_per_teu_idr_m, base_ev.cost_per_teu_idr_m, 1.0) * 1.06
            ann_sc = max(ev.annual_total_cost_idr_m, t.max_annual_cost_idr_m, base_ev.annual_total_cost_idr_m, 1.0) * 1.06
            tot_u_sc = max(65.0, ev.total_slot_util_pct * 1.15, 100.0 * t.min_total_slot_util * 1.25)
            ret_u_sc = max(35.0, ev.return_slot_util_pct * 1.15, 100.0 * t.min_return_slot_util * 1.25)
            co2_sc = max(ev.annual_co2_ton, t.max_annual_co2_ton, base_ev.annual_co2_ton, 1.0) * 1.06
            ei_sc = max(ev.emission_intensity_kg_per_teu_km, t.max_emission_intensity_kg_per_teu_km, base_ev.emission_intensity_kg_per_teu_km, 0.1) * 1.06

            # (label, target_str, actual_str, actual_bar_pct, target_tick_pct, passed)
            kpi_bars = [
                ("Cost per TEU", f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}", fmt_id_num(ev.cost_per_teu_idr_m, 2), 100.0 * ev.cost_per_teu_idr_m / cost_sc, 100.0 * t.max_cost_per_teu_idr_m / cost_sc, ev.kpi_pass["KPI_1_cost_per_teu"]),
                ("Biaya operasi tahunan", f"≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)}", fmt_id_num(ev.annual_total_cost_idr_m/1000, 1), 100.0 * ev.annual_total_cost_idr_m / ann_sc, 100.0 * t.max_annual_cost_idr_m / ann_sc, ev.kpi_pass["KPI_2_annual_cost"]),
                ("Slot util total", f"≥ {fmt_id_num(100*t.min_total_slot_util, 1)}%", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", 100.0 * ev.total_slot_util_pct / tot_u_sc, 100.0 * (100.0 * t.min_total_slot_util) / tot_u_sc, ev.kpi_pass["KPI_3_total_slot_util"]),
                ("Slot util arah balik", f"≥ {fmt_id_num(100*t.min_return_slot_util, 1)}%", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", 100.0 * ev.return_slot_util_pct / ret_u_sc, 100.0 * (100.0 * t.min_return_slot_util) / ret_u_sc, ev.kpi_pass["KPI_4_return_slot_util"]),
                ("Pemenuhan permintaan", f"≥ {100*t.min_total_demand_fulfillment:.0f}%", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", ev.total_demand_fulfillment_pct, 100.0 * t.min_total_demand_fulfillment, ev.kpi_pass["KPI_5_demand_fulfillment"]),
                ("Emisi CO₂", f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}", fmt_id_num(ev.annual_co2_ton, 0), 100.0 * ev.annual_co2_ton / co2_sc, 100.0 * t.max_annual_co2_ton / co2_sc, ev.kpi_pass["KPI_6_co2_emissions"]),
                ("Intensitas emisi", f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}", fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3), 100.0 * ev.emission_intensity_kg_per_teu_km / ei_sc, 100.0 * t.max_emission_intensity_kg_per_teu_km / ei_sc, ev.kpi_pass["KPI_7_emission_intensity"]),
                ("Frekuensi & transit", f"0 (≤{fmt_id_num(t.max_one_way_transit_days, 1)} hr)", f"{ev.total_kpi8_violations}", 100.0 if ev.total_kpi8_violations == 0 else min(100.0, 25.0 * ev.total_kpi8_violations), 99.0 if ev.total_kpi8_violations == 0 else 4.0, ev.kpi_pass["KPI_8_compliance"]),
            ]

            bar_rows_html = []
            for lbl, tgt_s, act_s, act_w, tgt_x, ok in kpi_bars:
                bar_c = "#2FB8B7" if ok else "#DC2626"
                val_c = "#0F2C40" if ok else "#B91C1C"
                aw = max(3.0, min(100.0, act_w))
                tx = max(2.0, min(98.5, tgt_x))
                bar_rows_html.append(
                    f'<div class="nusa-sc-row">'
                    f'<div class="nusa-sc-head">'
                    f'<span style="color:#0F2C40;font-weight:500;">{lbl}</span>'
                    f'<span><span style="color:#4E6778;margin-right:6px;">{tgt_s}</span>'
                    f'<b style="font-family:\'Plus Jakarta Sans\',sans-serif;color:{val_c};font-variant-numeric:tabular-nums;">{act_s}</b></span>'
                    f'</div>'
                    f'<div class="nusa-sc-track">'
                    f'<div class="nusa-sc-fill" style="width:{aw:.1f}%;background:{bar_c};"></div>'
                    f'<div class="nusa-sc-tgt" style="left:{tx:.1f}%;"></div>'
                    f'</div></div>'
                )

            sc_html = (
                f'{render_card_header("KPI scorecard", meta=f"Baseline {base_pass}/8" if kpi_ok else "", exception_html=sc_ex)}'
                f'<div class="nusa-ring-wrap {ring_cls}" style="padding:10px 12px;margin-bottom:8px;">'
                f'<div class="nusa-ring {ring_c}" style="width:42px;height:42px;">{n_pass}/8</div>'
                f'<div><div style="font-weight:700;font-size:var(--fs-md);color:#0F2C40;">'
                f'{"Semua target Tabel C.1 terpenuhi" if kpi_ok else f"{8 - n_pass} target KPI belum terpenuhi"}</div>'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;">Baseline memenuhi {base_pass} dari 8 target</div></div></div>'
                f'{"".join(bar_rows_html)}'
                f'<div style="font-size:var(--fs-sm);color:#4E6778;margin-top:8px;">Garis vertikal menandai batas target Tabel C.1.</div>'
            )
            st.markdown(sc_html, unsafe_allow_html=True)

    # =========================================================================
    # 5. 3-COLUMN ANALYTICS ROW
    # =========================================================================
    st.markdown("<div style='height: 8px'></div>", unsafe_allow_html=True)
    an1, an2, an3 = st.columns([1.15, 1.15, 0.95])

    with an1:
        with st.container(border=True):
            st.markdown(render_card_header("Komposisi biaya", meta="Rp miliar / tahun"), unsafe_allow_html=True)
            dc1, dc2 = st.columns([1.05, 1.1])
            with dc1:
                st.plotly_chart(build_cost_donut_chart(ev), width="stretch", config={"displayModeBar": False})
            with dc2:
                st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
                items_c = [
                    ("#0F2C40", "Armada", ev.annual_fleet_cost_idr_m / 1000.0),
                    ("#22738C", "Bahan bakar", ev.annual_fuel_cost_idr_m / 1000.0),
                    ("#2FB8B7", "Handling & TS", (ev.annual_od_handling_cost_idr_m + ev.annual_transshipment_cost_idr_m) / 1000.0),
                    ("#83E7DE", "Port call", ev.annual_port_call_cost_idr_m / 1000.0),
                ]
                leg_h = "".join(
                    f'<div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);padding:5px 0;">'
                    f'<span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{col};margin-right:6px;"></span>{nm}</span>'
                    f'<b style="font-family:\'Plus Jakarta Sans\',sans-serif;font-variant-numeric:tabular-nums;">{fmt_id_num(val, 1)}</b></div>'
                    for col, nm, val in items_c
                )
                st.markdown(leg_h, unsafe_allow_html=True)

    with an2:
        with st.container(border=True):
            st.markdown(
                render_card_header(
                    "Pemenuhan per pelabuhan",
                    meta=f"3TP ≥{100*t.min_3tp_port_fulfillment:.0f}%, lain ≥{100*t.min_other_port_fulfillment:.0f}%",
                ),
                unsafe_allow_html=True,
            )
            st.plotly_chart(build_nusa_port_fulfillment_chart(ds, ev, height=205), width="stretch", config={"displayModeBar": False})

    with an3:
        with st.container(border=True):
            st.markdown(render_card_header("Komposisi armada"), unsafe_allow_html=True)
            st.markdown(render_nusa_fleet_grid_html(ev), unsafe_allow_html=True)

    # =========================================================================
    # 6. BOTTOM ROW: SUMMARY BANNER + QUICK NAVIGATION
    # =========================================================================
    st.markdown("<div style='height: 8px'></div>", unsafe_allow_html=True)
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
        hub_note = (
            f" Hub {max_hub[0]} sudah terpakai {fmt_id_num(max_hub[1], 1)}%, sehingga ketahanannya terhadap kenaikan demand perlu diuji di Sensitivity Analysis."
            if max_hub[1] >= 85.0
            else ""
        )
        st.markdown(
            f"""
            <div class="nusa-dark-banner">
                <div class="banner-title">Ringkasan rekomendasi</div>
                <div class="body-txt">
                    Mengoperasikan {len(active_sorted)} rute ({routes_txt}) dengan {total_ships} kapal menurunkan biaya per TEU dari Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt menjadi Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt ({fmt_id_num(cost_delta_pct, 1, signed=True)}%). Kontribusi operasi berbalik menjadi {'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M/thn dengan emisi CO₂ turun {fmt_id_num(abs(co2_pct), 1)}% dan seluruh pelabuhan 3TP memenuhi target.{hub_note}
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
                        <div class="sub">kg CO₂/TEU-km ({fmt_id_num(ei_pct, 1, signed=True)}%)</div>
                    </div>
                    <div class="nusa-dark-subtile">
                        <div class="lbl">Pelanggaran layanan</div>
                        <div class="val">{ev.total_kpi8_violations}</div>
                        <div class="sub">Baseline: {base_ev.total_kpi8_violations} pelanggaran</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with bot_r:
        with st.container(border=True):
            st.markdown(render_card_header("Langkah berikutnya"), unsafe_allow_html=True)
            if st.button("Bandingkan Top-20 rencana", width="stretch", key="btn_ov_next_exp"):
                navigate_to("Configuration Explorer")
            if st.button("Inspeksi rute, biaya & KPI", width="stretch", key="btn_ov_next_sol"):
                select_configuration(top_rec)
                navigate_to("Solution Detail")
            if st.button("Uji demand, BBM & transit", width="stretch", key="btn_ov_next_sens"):
                select_configuration(top_rec)
                navigate_to("Sensitivity Analysis")
