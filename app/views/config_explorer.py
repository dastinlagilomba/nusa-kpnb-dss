"""Screens 02-03: NUSA Configuration Explorer (Ranked Plans + Manual Simulator)."""

from __future__ import annotations

import hashlib

import streamlit as st

from app.components.charts import build_topn_tradeoff_scatter
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    bump_anim_token,
    get_anim_token,
    render_card_header,
    render_compact_fleet_badge_html,
    render_exception_badge,
    render_nusa_skeleton,
    render_page_banner,
    render_route_mode_chips_html,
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

_FAMILY_DOT_COLORS = {
    "Hybrid": "#0F2C40",
    "Mainline-Feeder": "#2FB8B7",
    "Alternatif": "#B88B28",
}

_GOLD_DIAMOND_HTML = (
    '<span aria-hidden="true" style="display:inline-block;width:6px;height:6px;'
    'background:#E8BD55;border-radius:1px;transform:rotate(45deg);flex-shrink:0;"></span>'
)

_KPI_CHECK_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#047857" '
    'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<polyline points="20 6 9 17 4 12"/></svg>'
)

_WIN_CHECK_SVG = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#047857" '
    'stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
)

_WIN_STAR_SVG = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" style="flex-shrink:0;">'
    '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>'
)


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


def _render_rank_badge(rank_num: int, muted_pill: bool = False) -> str:
    """Rank badge: #1 gold-rimmed Night Teal pill, #2-#3 soft teal pill, #4+ clean tabular num (or muted pill in compare header)."""
    if rank_num == 1:
        return (
            '<span class="nusa-rank-pill nusa-rank-pill-1" '
            'style="background:#0F2C40;color:#FFFFFF;border:1.5px solid #E8BD55;'
            'box-shadow:0 0 0 2px rgba(232,189,85,0.16);">#1</span>'
        )
    if rank_num in (2, 3):
        return f'<span class="nusa-rank-pill nusa-rank-pill-top">#{rank_num}</span>'
    if muted_pill:
        return f'<span class="nusa-rank-pill nusa-rank-pill-muted">#{rank_num}</span>'
    return f'<span class="nusa-rank-num">#{rank_num}</span>'


def _build_ranking_leaderboard_html(
    filtered_recs: list[ConfigurationRecord],
    ranked_records: list[ConfigurationRecord],
    co2_target_ton: float,
) -> str:
    """Build single-line HTML/CSS leaderboard table with zero horizontal scroll at 1440px."""
    rank_lookup = {r.config_id: i + 1 for i, r in enumerate(ranked_records)}
    base_cost_1 = ranked_records[0].evaluation.cost_per_teu_idr_m
    min_cost_in_view = min(r.evaluation.cost_per_teu_idr_m for r in filtered_recs)
    co2_tgt = max(float(co2_target_ton), 1.0)

    colgroup = (
        '<colgroup>'
        '<col style="width:4.5%;">'
        '<col style="width:31.0%;">'
        '<col style="width:13.5%;">'
        '<col style="width:10.2%;">'
        '<col style="width:9.2%;">'
        '<col style="width:9.6%;">'
        '<col style="width:9.0%;">'
        '<col style="width:7.5%;">'
        '<col style="width:5.5%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th class="r-ctr">#</th>'
        '<th>Rencana</th>'
        '<th>Armada</th>'
        '<th class="r-num">Cost/TEU</th>'
        '<th class="r-num">Biaya / thn</th>'
        '<th class="r-num">Kontribusi</th>'
        '<th class="r-num">Emisi CO₂</th>'
        '<th class="r-num">Pemenuhan</th>'
        '<th class="r-ctr">KPI</th>'
        '</tr></thead>'
    )

    rows_html: list[str] = []
    for r in filtered_recs:
        rank_num = rank_lookup.get(r.config_id, 1)
        evr = r.evaluation
        fam = _classify_family(r)
        fam_col = _FAMILY_DOT_COLORS.get(fam, "#4E6778")

        chips_html = render_route_mode_chips_html(evr.active_modes, include_speed=True)
        plan_cell = (
            f'{chips_html}'
            f'<div class="nusa-rank-sub">'
            f'<span class="nusa-rank-id">{r.config_id}</span>'
            f'<span>·</span>'
            f'<span style="display:inline-flex;align-items:center;gap:4px;">'
            f'<span class="nusa-rdot" style="background:{fam_col};"></span>{fam}</span>'
            f'</div>'
        )

        fleet_cell = render_compact_fleet_badge_html(evr)

        cost_val = evr.cost_per_teu_idr_m
        d_vs_1 = cost_val - base_cost_1
        if rank_num == 1:
            if abs(cost_val - min_cost_in_view) < 1e-6:
                delta_html = '<div class="nusa-rank-delta" style="color:#047857;font-weight:600;">terbaik</div>'
            else:
                delta_html = '<div class="nusa-rank-delta">basis #1</div>'
        elif abs(d_vs_1) < 5e-4:
            delta_html = '<div class="nusa-rank-delta">sama</div>'
        else:
            d_col = "#047857" if d_vs_1 < 0 else "#4E6778"
            delta_html = f'<div class="nusa-rank-delta" style="color:{d_col};">{fmt_id_num(d_vs_1, 3, signed=True)}</div>'
        cost_cell = f'<div class="nusa-rank-val">Rp {fmt_id_num(cost_val, 3)} jt</div>{delta_html}'

        ann_cost_b = evr.annual_total_cost_idr_m / 1000.0
        biaya_cell = f'<div class="nusa-rank-val">Rp {fmt_id_num(ann_cost_b, 1)} M</div>'

        con_b = evr.annual_contribution_idr_m / 1000.0
        con_col = "#047857" if con_b >= 0 else "#B91C1C"
        con_sign = "+" if con_b >= 0 else "-"
        contrib_cell = f'<div class="nusa-rank-val" style="color:{con_col};">{con_sign}Rp {fmt_id_num(abs(con_b), 2)} M</div>'

        co2_ton = evr.annual_co2_ton
        co2_pct = max(4.0, min(100.0, 100.0 * co2_ton / co2_tgt))
        co2_ok = evr.kpi_pass.get("KPI_6_co2_emissions", co2_ton <= co2_tgt)
        co2_bar_col = "#DC2626" if not co2_ok else ("#B88B28" if co2_pct >= 90.0 else "#2FB8B7")
        co2_txt_col = "#0F2C40" if co2_ok else "#B91C1C"
        co2_cell = (
            f'<div class="nusa-rank-val" style="color:{co2_txt_col};">{fmt_id_num(co2_ton, 0)} t</div>'
            f'<div class="nusa-micro-track" title="{fmt_id_num(100.0 * co2_ton / co2_tgt, 1)}% dari target {fmt_id_num(co2_tgt, 0)} t">'
            f'<div class="nusa-micro-fill" style="width:{co2_pct:.1f}%;background:{co2_bar_col};"></div></div>'
        )

        ful_pct = evr.total_demand_fulfillment_pct
        ful_w = max(4.0, min(100.0, ful_pct))
        ful_ok = evr.kpi_pass.get("KPI_5_demand_fulfillment", True)
        ful_bar_col = "#2FB8B7" if ful_ok else "#DC2626"
        ful_txt_col = "#0F2C40" if ful_ok else "#B91C1C"
        ful_cell = (
            f'<div class="nusa-rank-val" style="color:{ful_txt_col};">{fmt_id_num(ful_pct, 1)}%</div>'
            f'<div class="nusa-micro-track">'
            f'<div class="nusa-micro-fill" style="width:{ful_w:.1f}%;background:{ful_bar_col};"></div></div>'
        )

        n_pass = sum(evr.kpi_pass.values())
        kpi_ok = (n_pass == 8) and evr.all_operational_constraints_pass
        kpi_cell = (
            f'<span class="nusa-kpi-ok">{_KPI_CHECK_SVG}8/8</span>'
            if kpi_ok
            else render_exception_badge(f"{n_pass}/8", level="error")
        )

        tr_cls = ' class="nusa-rank-top1"' if rank_num == 1 else ""
        rows_html.append(
            f'<tr{tr_cls}>'
            f'<td class="r-ctr">{_render_rank_badge(rank_num)}</td>'
            f'<td>{plan_cell}</td>'
            f'<td>{fleet_cell}</td>'
            f'<td class="r-num">{cost_cell}</td>'
            f'<td class="r-num">{biaya_cell}</td>'
            f'<td class="r-num">{contrib_cell}</td>'
            f'<td class="r-num">{co2_cell}</td>'
            f'<td class="r-num">{ful_cell}</td>'
            f'<td class="r-ctr">{kpi_cell}</td>'
            f'</tr>'
        )

    return f'<div class="nusa-rank-scroll"><table class="nusa-rank-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody></table></div>'


def _build_comparison_matrix_html(
    chosen_recs: list[ConfigurationRecord],
    ranked_records: list[ConfigurationRecord],
) -> str:
    """Build single-line HTML/CSS visual side-by-side comparison matrix with winner highlights, SVG icons, and micro-bars."""
    rank_lookup = {r.config_id: i + 1 for i, r in enumerate(ranked_records)}

    # (label, unit_sub, getter, best_dir, decimals, prefix, suffix, delta_decimals, delta_unit, is_signed_val)
    metrics_spec = [
        ("Cost per TEU", "Rp jt / TEU", lambda e: e.cost_per_teu_idr_m, "min", 3, "Rp ", " jt", 3, "jt", False),
        ("Biaya operasi", "Rp miliar / thn", lambda e: e.annual_total_cost_idr_m / 1000.0, "min", 2, "Rp ", " M", 2, "M", False),
        ("Kontribusi", "Rp miliar / thn", lambda e: e.annual_contribution_idr_m / 1000.0, "max", 2, "Rp ", " M", 2, "M", True),
        ("Slot util total", "% kapasitas", lambda e: e.total_slot_util_pct, "max", 2, "", "%", 2, "pp", False),
        ("Slot util balik", "% arah balik", lambda e: e.return_slot_util_pct, "max", 2, "", "%", 2, "pp", False),
        ("Pemenuhan", "% permintaan", lambda e: e.total_demand_fulfillment_pct, "max", 2, "", "%", 2, "pp", False),
        ("Emisi CO₂", "ton / tahun", lambda e: e.annual_co2_ton, "min", 0, "", " t", 0, "t", False),
        ("Intensitas emisi", "kg CO₂/TEU-km", lambda e: e.emission_intensity_kg_per_teu_km, "min", 3, "", " kg", 3, "kg", False),
    ]

    # Precompute row values and win counts per selected plan
    n_plans = len(chosen_recs)
    win_counts = [0] * n_plans
    computed_rows = []
    for spec in metrics_spec:
        _, _, getter, best_dir, *_ = spec
        raw_vals = [float(getter(r.evaluation)) for r in chosen_recs]
        best_v = min(raw_vals) if best_dir == "min" else max(raw_vals)
        is_best_flags = [abs(v - best_v) < 1e-6 for v in raw_vals]
        for idx_p, won in enumerate(is_best_flags):
            if won:
                win_counts[idx_p] += 1
        computed_rows.append((spec, raw_vals, best_v, is_best_flags))

    max_wins = max(win_counts) if win_counts else 0
    total_metrics = len(metrics_spec)

    metric_w = 24.0 if n_plans == 2 else (22.0 if n_plans == 3 else 20.0)
    plan_w = (100.0 - metric_w) / max(n_plans, 1)
    colgroup = (
        f'<colgroup><col style="width:{metric_w:.2f}%;">'
        + "".join(f'<col style="width:{plan_w:.2f}%;">' for _ in chosen_recs)
        + '</colgroup>'
    )

    th_cells = ['<th>Metrik</th>']
    for idx_p, r in enumerate(chosen_recs):
        evr = r.evaluation
        rank_num = rank_lookup.get(r.config_id, idx_p + 1)
        wins = win_counts[idx_p]
        is_leader = (wins == max_wins) and (max_wins > 0)
        th_cls = ' class="nusa-cmp-lead"' if is_leader else ""
        wins_cls = "nusa-cmp-wins nusa-cmp-wins-lead" if is_leader else "nusa-cmp-wins"
        wins_style = (
            ' style="background:#FFF6DB;color:#B88B28;border:1px solid #FBE8AD;'
            'border-radius:999px;padding:2px 8px;font-weight:700;"'
            if is_leader
            else ""
        )
        fam = _classify_family(r)
        flt = " + ".join(
            f"{evr.fleet.by_type[k].required}{k}"
            for k in ("L", "M", "S")
            if k in evr.fleet.by_type and evr.fleet.by_type[k].required > 0
        )
        chips_html = render_route_mode_chips_html(evr.active_modes, include_speed=True)
        th_cells.append(
            f'<th{th_cls}>'
            f'<div class="nusa-cmp-plan-top">'
            f'<span class="nusa-cmp-plan-id">{_render_rank_badge(rank_num, muted_pill=True)}<span>{r.config_id}</span></span>'
            f'<span class="{wins_cls}"{wins_style}>{_WIN_STAR_SVG}{wins}/{total_metrics} unggul</span>'
            f'</div>'
            f'{chips_html}'
            f'<div class="nusa-cmp-plan-meta">{fam} · {flt}</div>'
            f'</th>'
        )
    thead = f'<thead><tr>{"".join(th_cells)}</tr></thead>'

    body_rows: list[str] = []
    for spec, raw_vals, best_v, is_best_flags in computed_rows:
        mlbl, munit, _, best_dir, dec, pref, suff, d_dec, d_unit, is_signed_val = spec
        v_min = min(raw_vals)
        v_max = max(raw_vals)
        span = v_max - v_min

        tds = [
            f'<td><div class="nusa-cmp-metric-lbl">{mlbl}</div>'
            f'<div class="nusa-cmp-metric-unit">{munit}</div></td>'
        ]
        for v, is_best in zip(raw_vals, is_best_flags):
            if is_signed_val:
                sign_s = "+" if v >= 0 else "-"
                val_txt = f"{sign_s}{pref}{fmt_id_num(abs(v), dec)}{suff}"
                val_col = "#047857" if v >= 0 else "#B91C1C"
            else:
                val_txt = f"{pref}{fmt_id_num(v, dec)}{suff}"
                val_col = "#0F2C40"

            if span > 1e-9:
                if best_dir == "min":
                    bar_w = 32.0 + 68.0 * (v - v_min) / span
                else:
                    bar_w = 24.0 + 76.0 * (v - v_min) / span
            else:
                bar_w = max(24.0, min(100.0, v)) if suff == "%" else 64.0

            if is_best:
                bar_col = "#2FB8B7" if (not is_signed_val or v >= 0) else "#B88B28"
                val_html = f'<span class="nusa-cmp-val" style="color:{val_col};">{val_txt}{_WIN_CHECK_SVG}</span>'
                delta_html = ""
                td_cls = ' class="nusa-cmp-win"'
            else:
                bar_col = "#E5A9A9" if (is_signed_val and v < 0) else "#B9CED7"
                diff = v - best_v
                delta_s = f"{fmt_id_num(diff, d_dec, signed=True)} {d_unit}"
                val_html = f'<span class="nusa-cmp-val" style="color:{val_col};">{val_txt}</span>'
                delta_html = f'<span class="nusa-cmp-delta">{delta_s}</span>'
                td_cls = ""

            tds.append(
                f'<td{td_cls}>'
                f'<div class="nusa-cmp-val-row">{val_html}{delta_html}</div>'
                f'<div class="nusa-cmp-bar-bg"><div class="nusa-cmp-bar-fill" style="width:{bar_w:.1f}%;background:{bar_col};"></div></div>'
                f'</td>'
            )
        body_rows.append(f'<tr>{"".join(tds)}</tr>')

    return f'<div class="nusa-cmp-wrap"><table class="nusa-cmp-tbl">{colgroup}{thead}<tbody>{"".join(body_rows)}</tbody></table></div>'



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
                    bump_anim_token("config_explorer")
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
                            top1_title_html = (
                                f'<span style="display:inline-flex;align-items:center;gap:7px;">'
                                f'{_GOLD_DIAMOND_HTML}<span>Rencana #1</span></span>'
                            )
                            card_html = (
                                f'{render_card_header(top1_title_html, meta=f"{sum(ev1.kpi_pass.values())}/8 KPI" if top1.kpi_compliant else "", exception_html=top1_ex)}'
                                f'<div style="margin-bottom:10px;">'
                                f'<div><span class="nusa-hero-num">{lead_val}</span>'
                                f'<span class="nusa-hero-unit">{lead_unit}</span></div>'
                                f'{diff_chip}'
                                f'</div>'
                                f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;">{route_chips_html}</div>'
                                f'<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 12px;'
                                f'background:#F6FAFB;border:1px solid #E4EEF2;border-radius:10px;padding:10px 12px;margin-bottom:12px;">'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Cost/TEU</div>'
                                f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.cost_per_teu_idr_m, 2)} jt</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Biaya / thn</div>'
                                f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">Rp {fmt_id_num(ev1.annual_total_cost_idr_m/1000, 1)} M</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Kontribusi</div>'
                                f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);font-variant-numeric:tabular-nums;white-space:nowrap;color:{"#047857" if con1_b >= 0 else "#B91C1C"};">{"+" if con1_b >= 0 else "-"}Rp {fmt_id_num(abs(con1_b), 2)} M</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Emisi CO₂</div>'
                                f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.annual_co2_ton, 0)} t</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Armada</div>'
                                f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;white-space:nowrap;">{fleet_1}</div></div>'
                                f'<div><div style="font-size:var(--fs-sm);color:#4E6778;">Pemenuhan</div>'
                                f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;">{fmt_id_num(ev1.total_demand_fulfillment_pct, 1)}%</div></div>'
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
                                anim_token=get_anim_token(),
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
                picked_rec: ConfigurationRecord = top1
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
                        st.markdown(
                            _build_ranking_leaderboard_html(
                                filtered_recs=filtered_recs,
                                ranked_records=ranked_records,
                                co2_target_ton=ds.kpi_targets.max_annual_co2_ton,
                            ),
                            unsafe_allow_html=True,
                        )

                        rec_by_id = {r.config_id: r for r in filtered_recs}
                        ranked_ids = [r.config_id for r in filtered_recs]
                        rank_lookup = {r.config_id: i + 1 for i, r in enumerate(ranked_records)}
                        sel_rec: ConfigurationRecord | None = st.session_state.get("selected_config_record")
                        default_idx = ranked_ids.index(sel_rec.config_id) if (sel_rec is not None and sel_rec.config_id in ranked_ids) else 0

                        ac1, ac2, ac3, ac4 = st.columns([2.0, 1.15, 1.0, 1.15])
                        pick_id = ac1.selectbox(
                            "Pilih rencana",
                            options=ranked_ids,
                            index=default_idx,
                            format_func=lambda cid: f"#{rank_lookup.get(cid, ranked_ids.index(cid) + 1)} {cid} (Rp {fmt_id_num(rec_by_id[cid].evaluation.cost_per_teu_idr_m, 3)} jt) | {rec_by_id[cid].route_summary}",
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
                        cmp_legend = (
                            f'<span class="nusa-card-meta" style="display:inline-flex;align-items:center;gap:5px;">'
                            f'{_WIN_CHECK_SVG}<span>Terbaik di baris</span></span>'
                        )
                        st.markdown(
                            render_card_header("Perbandingan berdampingan", exception_html=cmp_legend),
                            unsafe_allow_html=True,
                        )
                        cmp_options = [r.config_id for r in ranked_records]
                        cmp_opt_set = set(cmp_options)
                        cmp_rank_lookup = {cid: i + 1 for i, cid in enumerate(cmp_options)}
                        cmp_sig = hashlib.sha1("|".join(cmp_options).encode("utf-8")).hexdigest()[:8]
                        cmp_widget_key = f"ms_explorer_compare_ids_{cmp_sig}"

                        prev_cmp_key = st.session_state.get("_explorer_compare_widget_key")
                        if prev_cmp_key and prev_cmp_key != cmp_widget_key:
                            prev_cmp_ids = st.session_state.pop(prev_cmp_key, None) or []
                            preserved = [cid for cid in prev_cmp_ids if cid in cmp_opt_set]
                            default_cmp_ids = (
                                preserved[:4]
                                if len(preserved) >= 2
                                else cmp_options[: min(3, len(cmp_options))]
                            )
                        else:
                            default_cmp_ids = cmp_options[: min(3, len(cmp_options))]

                        def _format_cmp_option(cid: str) -> str:
                            rk = cmp_rank_lookup.get(cid)
                            return f"#{rk} {cid}" if rk is not None else cid

                        cmp_ids = st.multiselect(
                            "Pilih 2 sampai 4 rencana",
                            options=cmp_options,
                            default=default_cmp_ids,
                            format_func=_format_cmp_option,
                            key=cmp_widget_key,
                        )
                        st.session_state["_explorer_compare_widget_key"] = cmp_widget_key
                        if len(cmp_ids) < 2:
                            st.markdown(
                                '<div style="font-size:var(--fs-sm);color:#4E6778;margin:4px 0;">Pilih minimal 2 rencana untuk membandingkan secara berdampingan.</div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            cmap = {r.config_id: r for r in ranked_records}
                            chosen_recs = [cmap[cid] for cid in cmp_ids[:4]]
                            if len(cmp_ids) > 4:
                                st.caption("Menampilkan 4 rencana pertama dari pilihan Anda.")
                            st.markdown(
                                _build_comparison_matrix_html(chosen_recs, ranked_records),
                                unsafe_allow_html=True,
                            )
                            if st.button("Simpan ke bookmark", key="btn_explorer_save_cfg"):
                                save_configuration_record(picked_rec)
                                st.toast(f"{picked_rec.config_id} disimpan ke bookmark.")

    # =========================================================================
    # TAB 2: MANUAL SIMULATOR
    # =========================================================================
    with tab_manual:
        render_manual_sim(embedded=True)
