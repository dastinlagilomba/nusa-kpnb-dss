"""Screens 04-07: NUSA Solution Detail (Overview & Map, Routes & Fleet, Financials & Cargo, KPI Scorecard)."""

from __future__ import annotations

from typing import Optional

import streamlit as st

from app.components.charts import (
    build_nusa_leg_grouped_chart,
    build_nusa_port_fulfillment_chart,
)
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    NUSA_ROUTE_DOT_COLORS,
    _vessel_class_svg,
    get_anim_token,
    render_card_header,
    render_exception_badge,
    render_kv_list,
    render_nusa_freq_matrix_html,
    render_nusa_kpi_track_card,
    render_nusa_stat_strip,
    render_page_banner,
    render_port_sequence_html,
    render_progress_row,
    render_vessel_class_badge,
)
from app.components.nusa_map import render_nusa_network_map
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

_SD_CHECK_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#047857" '
    'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
)

_SD_STAR_SVG = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" style="flex-shrink:0;">'
    '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>'
)

_SD_SHIP_MINI_SVG = (
    '<svg width="16" height="12" viewBox="0 0 24 16" fill="none" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">'
    '<rect x="3.5" y="4.5" width="4" height="5" rx="0.8" fill="#DCF1F3"/>'
    '<rect x="4.5" y="2.5" width="2" height="2" rx="0.4" fill="#DCF1F3"/>'
    '<rect x="8.8" y="6.2" width="5.2" height="3.3" rx="0.7" fill="#83E7DE"/>'
    '<rect x="14.7" y="6.8" width="3.5" height="2.7" rx="0.6" fill="#83E7DE" opacity="0.85"/>'
    '<path d="M2 10.2H21.6L19.4 13.8C19 14.3 18.4 14.6 17.8 14.6H5.2C4.5 14.6 3.9 14.2 3.5 13.6L2 10.2Z" fill="#FFFFFF"/>'
    '</svg>'
)

_SOLUTION_DETAIL_CSS = (
    "<style>"
    ".nusa-sd-wrap{border:1px solid #E4EEF2;border-radius:10px;overflow:hidden;background:#FFFFFF;margin:4px 0 0 0;}"
    ".nusa-sd-scroll{max-height:380px;overflow-y:auto;overflow-x:hidden;border:1px solid #E4EEF2;border-radius:10px;background:#FFFFFF;margin:4px 0 0 0;}"
    ".stMarkdown table.nusa-sd-tbl,table.nusa-sd-tbl{width:100%!important;margin:0!important;border-collapse:collapse!important;border:none!important;table-layout:fixed;}"
    ".stMarkdown table.nusa-sd-tbl thead th,table.nusa-sd-tbl thead th{background:#F6FAFB!important;border:none!important;border-bottom:1.5px solid #DCE7EC!important;padding:9px 10px!important;font-family:'Inter','Plus Jakarta Sans',sans-serif;font-size:var(--fs-sm);font-weight:600;color:#4E6778;text-align:left;white-space:nowrap;vertical-align:middle;}"
    ".nusa-sd-scroll table.nusa-sd-tbl thead th{position:sticky;top:0;z-index:2;}"
    ".stMarkdown table.nusa-sd-tbl tbody td,table.nusa-sd-tbl tbody td{padding:9px 10px!important;border:none!important;border-bottom:1px solid #EEF5F7!important;vertical-align:middle;font-family:'Inter','Plus Jakarta Sans',sans-serif;font-size:var(--fs-sm);color:#0F2C40;background:#FFFFFF;}"
    ".stMarkdown table.nusa-sd-tbl tbody tr:last-child td,table.nusa-sd-tbl tbody tr:last-child td{border-bottom:none!important;}"
    ".stMarkdown table.nusa-sd-tbl tbody tr:hover td,table.nusa-sd-tbl tbody tr:hover td{background:#F8FCFD;}"
    ".stMarkdown table.nusa-sd-tbl tfoot td,table.nusa-sd-tbl tfoot td{padding:9px 10px!important;border:none!important;border-top:1.5px solid #DCE7EC!important;vertical-align:middle;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;color:#0F2C40;background:#F4FAFA!important;}"
    ".stMarkdown table.nusa-sd-tbl th.sd-num,.stMarkdown table.nusa-sd-tbl td.sd-num,table.nusa-sd-tbl th.sd-num,table.nusa-sd-tbl td.sd-num{text-align:right;}"
    ".stMarkdown table.nusa-sd-tbl th.sd-ctr,.stMarkdown table.nusa-sd-tbl td.sd-ctr,table.nusa-sd-tbl th.sd-ctr,table.nusa-sd-tbl td.sd-ctr{text-align:center;}"
    ".stMarkdown table.nusa-sd-tbl tbody tr.sd-row-warn td,table.nusa-sd-tbl tbody tr.sd-row-warn td{background:#FFF6DB!important;}"
    ".stMarkdown table.nusa-sd-tbl tbody tr.sd-row-warn:hover td,table.nusa-sd-tbl tbody tr.sd-row-warn:hover td{background:#FBE8AD!important;}"
    ".stMarkdown table.nusa-sd-tbl tbody tr.sd-row-total td,table.nusa-sd-tbl tbody tr.sd-row-total td{background:#F4FAFA!important;border-top:1.5px solid #DCE7EC!important;border-bottom:none!important;font-weight:700;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp thead th,table.nusa-sd-tbl.nusa-sd-cmp thead th{border-left:1px solid #E8F0F3!important;padding:11px 12px!important;vertical-align:top;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp thead th:first-child,table.nusa-sd-tbl.nusa-sd-cmp thead th:first-child{border-left:none!important;vertical-align:bottom;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp thead th.sd-cmp-plan,table.nusa-sd-tbl.nusa-sd-cmp thead th.sd-cmp-plan{background:#ECF7F8!important;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp tbody td,table.nusa-sd-tbl.nusa-sd-cmp tbody td{border-left:1px solid #EEF5F7!important;padding:10px 12px!important;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp tbody td:first-child,table.nusa-sd-tbl.nusa-sd-cmp tbody td:first-child{border-left:none!important;}"
    ".stMarkdown table.nusa-sd-tbl.nusa-sd-cmp tbody td.sd-cmp-win,table.nusa-sd-tbl.nusa-sd-cmp tbody td.sd-cmp-win{background:#ECFDF5!important;}"
    ".nusa-sd-val{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-md);font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;line-height:1.2rem;}"
    ".nusa-sd-val-sm{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;line-height:1.15rem;}"
    ".nusa-sd-sub{font-size:var(--fs-sm);color:#4E6778;line-height:1.1rem;white-space:nowrap;}"
    ".nusa-sd-delta{display:inline-flex;align-items:center;justify-content:center;gap:4px;padding:3px 9px;border-radius:999px;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap;line-height:1.1rem;}"
    ".nusa-sd-delta-pos{background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;}"
    ".nusa-sd-delta-neg{background:#FEF2F2;color:#B91C1C;border:1px solid #FECACA;}"
    ".nusa-sd-delta-neu{background:#F1F6F8;color:#4E6778;border:1px solid #DCE7EC;}"
    ".nusa-sd-bar-bg{height:5px;background:#E6F0F3;border-radius:999px;overflow:hidden;margin-top:5px;}"
    ".sd-cmp-win .nusa-sd-bar-bg{background:#D1EFE3;}"
    ".nusa-sd-bar-fill{height:5px;border-radius:999px;}"
    ".nusa-sd-inline-bar{display:flex;align-items:center;gap:8px;}"
    ".nusa-sd-inline-track{flex:1;height:6px;background:#E6F0F3;border-radius:999px;overflow:hidden;min-width:44px;}"
    ".nusa-sd-inline-fill{height:6px;border-radius:999px;}"
    ".nusa-sd-seg-wrap{display:flex;align-items:center;gap:8px;}"
    ".nusa-sd-segs{display:inline-flex;align-items:center;gap:3px;flex-wrap:nowrap;}"
    ".nusa-sd-seg{display:inline-block;width:13px;height:13px;border-radius:3px;flex-shrink:0;}"
    ".nusa-sd-layup-badge{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;background:#F8FAFC;border:1px dashed #94A3B8;color:#4E6778;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:600;white-space:nowrap;}"
    ".nusa-sd-dot{display:inline-block;width:9px;height:9px;border-radius:50%;flex-shrink:0;}"
    ".nusa-sd-ts-chip{display:inline-flex;align-items:center;gap:5px;padding:2px 7px 2px 3px;border-radius:6px;background:#F1F6F8;border:1px solid #DCE7EC;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:600;color:#0F2C40;font-variant-numeric:tabular-nums;white-space:nowrap;}"
    ".nusa-sd-ts-hub{display:inline-block;padding:1px 5px;border-radius:4px;background:#0F2C40;color:#FFFFFF;font-weight:700;font-size:var(--fs-sm);line-height:1rem;}"
    ".nusa-sd-footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;padding:9px 12px;background:#F6FAFB;border-top:1px solid #E4EEF2;font-size:var(--fs-sm);color:#4E6778;}"
    ".nusa-sd-legend{display:inline-flex;flex-wrap:wrap;align-items:center;gap:12px;}"
    ".nusa-sd-route-tbl .nusa-port-chip{padding:2px 5px;}"
    ".nusa-sd-var-list{margin:0;padding:0;}"
    ".nusa-sd-hub-grid{display:grid;gap:12px;margin:2px 0 0 0;padding:0;width:100%;box-sizing:border-box;}"
    ".nusa-sd-hub-card{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:12px 14px;min-width:0;box-sizing:border-box;}"
    "@media (max-width:839px){.nusa-sd-hub-grid{grid-template-columns:1fr!important;}}"
    "div[data-testid=\"stMarkdownContainer\"]:has(.nusa-sd-var-list),"
    "div[data-testid=\"stMarkdownContainer\"]:has(.nusa-sd-hub-grid),"
    "div[data-testid=\"stMarkdownContainer\"]:has(.nusa-sd-wrap),"
    "div[data-testid=\"stMarkdownContainer\"]:has(.nusa-sd-scroll){margin-bottom:0!important;}"
    "</style>"
)


def _fmt_qty(val: float) -> str:
    """Format TEU/rate cleanly: integer when whole, 1 decimal comma otherwise."""
    if abs(val - round(val)) < 0.05:
        return fmt_id_num(round(val), 0)
    return fmt_id_num(val, 1)


def _route_code_chips_html(modes) -> str:
    """Render compact color-coded route chips (● R1, ● R7) matching NUSA map colors."""
    chips: list[str] = []
    for m in sorted(modes, key=lambda x: x.route_code):
        rcol = NUSA_ROUTE_DOT_COLORS.get(m.route_code, "#22738C")
        spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")
        tip = f"{m.route_code}: Kelas {m.vessel_type} @ {spd_s} kn ({m.frequency_per_week}x/mgg)"
        chips.append(
            f'<span class="nusa-rchip" title="{tip}">'
            f'<span class="nusa-rdot" style="background:{rcol};"></span>'
            f'<span class="nusa-rchip-code">{m.route_code}</span>'
            f'</span>'
        )
    return f'<div class="nusa-rchip-group">{"".join(chips)}</div>'


def _fleet_mix_str(ev) -> str:
    parts = [
        f"{ev.fleet.by_type[k].required}{k}"
        for k in ("L", "M", "S")
        if k in ev.fleet.by_type and ev.fleet.by_type[k].required > 0
    ]
    return " + ".join(parts) if parts else "—"


def _render_counted_kv_list(rows: list[tuple[str, str, str]]) -> str:
    """Wrap render_kv_list so primary summary values receive nusa-count animation."""
    return render_kv_list(rows).replace('class="nusa-kv-v"', 'class="nusa-kv-v nusa-count"')


def _build_baseline_comparison_html(ds, ev, base_ev, config_id: str) -> str:
    """Tab 1: Rich baseline vs selected plan comparison table matching Configuration Explorer."""
    unserved_base = [p for p in ds.port_order if base_ev.port_performance[p].calls_per_week == 0]
    unserved_cur = [p for p in ds.port_order if ev.port_performance[p].calls_per_week == 0]

    base_ships = sum(fb.required for fb in base_ev.fleet.by_type.values())
    cur_ships = sum(fb.required for fb in ev.fleet.by_type.values())
    base_routes = sorted(m.route_code for m in base_ev.active_modes)
    cur_routes = sorted(m.route_code for m in ev.active_modes)
    base_kpi_pass = sum(base_ev.kpi_pass.values())
    cur_kpi_pass = sum(ev.kpi_pass.values())

    base_cost_b = base_ev.annual_total_cost_idr_m / 1000.0
    cur_cost_b = ev.annual_total_cost_idr_m / 1000.0
    base_con_b = base_ev.annual_contribution_idr_m / 1000.0
    cur_con_b = ev.annual_contribution_idr_m / 1000.0

    # Evaluate improvement flags across the 6 quantitative/outcome metrics
    imp_cost_teu = ev.cost_per_teu_idr_m < base_ev.cost_per_teu_idr_m - 1e-6
    imp_ann_cost = cur_cost_b < base_cost_b - 1e-6
    imp_contrib = cur_con_b > base_con_b + 1e-6
    imp_co2 = ev.annual_co2_ton < base_ev.annual_co2_ton - 1e-6
    imp_fulf = ev.total_demand_fulfillment_pct > base_ev.total_demand_fulfillment_pct + 1e-6
    imp_unserved = len(unserved_cur) < len(unserved_base)

    imp_flags = [imp_cost_teu, imp_ann_cost, imp_contrib, imp_co2, imp_fulf, imp_unserved]
    wins = sum(1 for x in imp_flags if x)
    total_q = len(imp_flags)
    is_same_as_base = (
        base_routes == cur_routes
        and base_ships == cur_ships
        and abs(ev.cost_per_teu_idr_m - base_ev.cost_per_teu_idr_m) < 1e-6
        and abs(cur_cost_b - base_cost_b) < 1e-6
    )

    if is_same_as_base:
        tally_html = '<span class="nusa-cmp-wins">Referensi baseline</span>'
    elif wins >= 4:
        tally_html = (
            '<span class="nusa-cmp-wins nusa-cmp-wins-lead" '
            'style="background:#FFF6DB;color:#B88B28;border:1px solid #FBE8AD;'
            'border-radius:999px;padding:2px 8px;font-weight:700;">'
            f'{_SD_STAR_SVG}{wins}/{total_q} membaik</span>'
        )
    elif wins > 0:
        tally_html = f'<span class="nusa-cmp-wins">{_SD_STAR_SVG}{wins}/{total_q} membaik</span>'
    else:
        tally_html = f'<span class="nusa-cmp-wins">0/{total_q} membaik</span>'

    colgroup = (
        '<colgroup>'
        '<col style="width:24%;">'
        '<col style="width:28%;">'
        '<col style="width:30%;">'
        '<col style="width:18%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Metrik</th>'
        '<th>'
        '<div class="nusa-cmp-plan-top" style="margin-bottom:4px;">'
        '<span class="nusa-cmp-plan-id">Baseline Casebook</span>'
        f'<span class="nusa-cmp-wins">{base_kpi_pass}/8 KPI</span>'
        '</div>'
        f'<div class="nusa-sd-sub">{" + ".join(base_routes)} · {base_ships} kapal</div>'
        '</th>'
        '<th class="sd-cmp-plan">'
        '<div class="nusa-cmp-plan-top" style="margin-bottom:4px;">'
        f'<span class="nusa-cmp-plan-id">Rencana {config_id}</span>'
        f'{tally_html}'
        '</div>'
        f'<div class="nusa-sd-sub">{" + ".join(cur_routes)} · {cur_ships} kapal · {cur_kpi_pass}/8 KPI</div>'
        '</th>'
        '<th class="sd-ctr" style="vertical-align:bottom;">'
        '<div style="font-weight:600;color:#4E6778;">Perubahan</div>'
        '<div class="nusa-sd-sub" style="font-weight:400;">vs baseline</div>'
        '</th>'
        '</tr></thead>'
    )

    rows: list[str] = []

    # Row 1: Rute aktif
    d_routes = len(cur_routes) - len(base_routes)
    if cur_routes == base_routes:
        r_delta_txt = "Sama"
    elif d_routes > 0:
        r_delta_txt = f"+{d_routes} rute"
    elif d_routes < 0:
        r_delta_txt = f"{d_routes} rute"
    else:
        r_delta_txt = "Kombinasi baru"
    rows.append(
        '<tr>'
        '<td><div class="nusa-cmp-metric-lbl">Rute aktif</div><div class="nusa-cmp-metric-unit">Jaringan beroperasi</div></td>'
        f'<td>{_route_code_chips_html(base_ev.active_modes)}</td>'
        f'<td>{_route_code_chips_html(ev.active_modes)}</td>'
        f'<td class="sd-ctr"><span class="nusa-sd-delta nusa-sd-delta-neu">{r_delta_txt}</span></td>'
        '</tr>'
    )

    # Row 2: Kapal beroperasi
    d_ships = cur_ships - base_ships
    s_delta_txt = "Tetap" if d_ships == 0 else f"{d_ships:+d} kapal"
    base_ship_cell = (
        '<div class="nusa-fleet-cell">'
        f'<span class="nusa-fleet-ico" style="background:#4E6778;">{_SD_SHIP_MINI_SVG}</span>'
        f'<div><div class="nusa-sd-val">{base_ships} kapal</div><div class="nusa-sd-sub">{_fleet_mix_str(base_ev)}</div></div>'
        '</div>'
    )
    cur_ship_cell = (
        '<div class="nusa-fleet-cell">'
        f'<span class="nusa-fleet-ico">{_SD_SHIP_MINI_SVG}</span>'
        f'<div><div class="nusa-sd-val">{cur_ships} kapal</div><div class="nusa-sd-sub">{_fleet_mix_str(ev)}</div></div>'
        '</div>'
    )
    rows.append(
        '<tr>'
        '<td><div class="nusa-cmp-metric-lbl">Kapal beroperasi</div><div class="nusa-cmp-metric-unit">Total &amp; komposisi kelas</div></td>'
        f'<td>{base_ship_cell}</td>'
        f'<td>{cur_ship_cell}</td>'
        f'<td class="sd-ctr"><span class="nusa-sd-delta nusa-sd-delta-neu">{s_delta_txt}</span></td>'
        '</tr>'
    )

    def _quant_row(
        label: str,
        unit: str,
        base_txt: str,
        cur_txt: str,
        base_bar_w: float,
        cur_bar_w: float,
        base_bar_col: str,
        cur_bar_col: str,
        cur_txt_col: str,
        base_txt_col: str,
        improved: bool,
        worsened: bool,
        delta_txt: str,
    ) -> str:
        td_cur_cls = ' class="sd-cmp-win"' if improved else ""
        chk = _SD_CHECK_SVG if improved else ""
        d_cls = "nusa-sd-delta-pos" if improved else ("nusa-sd-delta-neg" if worsened else "nusa-sd-delta-neu")
        bw = max(4.0, min(100.0, base_bar_w))
        cw = max(4.0, min(100.0, cur_bar_w))
        return (
            '<tr>'
            f'<td><div class="nusa-cmp-metric-lbl">{label}</div><div class="nusa-cmp-metric-unit">{unit}</div></td>'
            f'<td><div class="nusa-cmp-val-row"><span class="nusa-cmp-val" style="color:{base_txt_col};">{base_txt}</span></div>'
            f'<div class="nusa-sd-bar-bg"><div class="nusa-sd-bar-fill" style="width:{bw:.1f}%;background:{base_bar_col};"></div></div></td>'
            f'<td{td_cur_cls}><div class="nusa-cmp-val-row"><span class="nusa-cmp-val" style="color:{cur_txt_col};">{cur_txt}{chk}</span></div>'
            f'<div class="nusa-sd-bar-bg"><div class="nusa-sd-bar-fill" style="width:{cw:.1f}%;background:{cur_bar_col};"></div></div></td>'
            f'<td class="sd-ctr"><span class="nusa-sd-delta {d_cls}">{delta_txt}</span></td>'
            '</tr>'
        )

    # Row 3: Cost per TEU
    c_max = max(base_ev.cost_per_teu_idr_m, ev.cost_per_teu_idr_m, 1e-9)
    c_pct = 100.0 * (ev.cost_per_teu_idr_m - base_ev.cost_per_teu_idr_m) / max(base_ev.cost_per_teu_idr_m, 1e-9)
    c_worse = ev.cost_per_teu_idr_m > base_ev.cost_per_teu_idr_m + 1e-6
    rows.append(
        _quant_row(
            "Cost per TEU",
            "Rp juta / TEU",
            f"Rp {fmt_id_num(base_ev.cost_per_teu_idr_m, 2)} jt",
            f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt",
            100.0 * base_ev.cost_per_teu_idr_m / c_max,
            100.0 * ev.cost_per_teu_idr_m / c_max,
            "#B9CED7",
            "#2FB8B7" if imp_cost_teu else ("#DC2626" if c_worse else "#22738C"),
            "#0F2C40",
            "#334E60",
            imp_cost_teu,
            c_worse,
            "Tetap" if abs(c_pct) < 0.05 else f"{fmt_id_num(c_pct, 1, signed=True)}%",
        )
    )

    # Row 4: Biaya operasi
    b_max = max(base_cost_b, cur_cost_b, 1e-9)
    b_pct = 100.0 * (cur_cost_b - base_cost_b) / max(base_cost_b, 1e-9)
    b_worse = cur_cost_b > base_cost_b + 1e-6
    rows.append(
        _quant_row(
            "Biaya operasi",
            "Rp miliar / tahun",
            f"Rp {fmt_id_num(base_cost_b, 1)} M",
            f"Rp {fmt_id_num(cur_cost_b, 1)} M",
            100.0 * base_cost_b / b_max,
            100.0 * cur_cost_b / b_max,
            "#B9CED7",
            "#2FB8B7" if imp_ann_cost else ("#DC2626" if b_worse else "#22738C"),
            "#0F2C40",
            "#334E60",
            imp_ann_cost,
            b_worse,
            "Tetap" if abs(b_pct) < 0.05 else f"{fmt_id_num(b_pct, 1, signed=True)}%",
        )
    )

    # Row 5: Kontribusi operasi
    con_diff = cur_con_b - base_con_b
    con_worse = cur_con_b < base_con_b - 1e-6
    con_min = min(base_con_b, cur_con_b)
    con_max = max(base_con_b, cur_con_b)
    con_span = con_max - con_min
    if con_span > 1e-6:
        b_con_w = 24.0 + 70.0 * (base_con_b - con_min) / con_span
        c_con_w = 24.0 + 70.0 * (cur_con_b - con_min) / con_span
    else:
        b_con_w = c_con_w = 64.0
    base_con_s = f"{'+' if base_con_b >= 0 else '-'}Rp {fmt_id_num(abs(base_con_b), 1)} M"
    cur_con_s = f"{'+' if cur_con_b >= 0 else '-'}Rp {fmt_id_num(abs(cur_con_b), 2)} M"
    con_delta_s = (
        "Tetap"
        if abs(con_diff) < 0.05
        else f"{'+' if con_diff >= 0 else '-'}Rp {fmt_id_num(abs(con_diff), 1)} M"
    )
    rows.append(
        _quant_row(
            "Kontribusi operasi",
            "Pendapatan − biaya / thn",
            base_con_s,
            cur_con_s,
            b_con_w,
            c_con_w,
            "#E5A9A9" if base_con_b < 0 else "#B9CED7",
            "#2FB8B7" if cur_con_b >= 0 else ("#B88B28" if imp_contrib else "#DC2626"),
            "#047857" if cur_con_b >= 0 else "#B91C1C",
            "#B91C1C" if base_con_b < 0 else "#047857",
            imp_contrib,
            con_worse,
            con_delta_s,
        )
    )

    # Row 6: Emisi CO₂
    co2_max = max(base_ev.annual_co2_ton, ev.annual_co2_ton, 1e-9)
    co2_pct = 100.0 * (ev.annual_co2_ton - base_ev.annual_co2_ton) / max(base_ev.annual_co2_ton, 1e-9)
    co2_worse = ev.annual_co2_ton > base_ev.annual_co2_ton + 1e-6
    rows.append(
        _quant_row(
            "Emisi CO₂",
            "ton CO₂ / tahun",
            f"{fmt_id_num(base_ev.annual_co2_ton, 0)} t",
            f"{fmt_id_num(ev.annual_co2_ton, 0)} t",
            100.0 * base_ev.annual_co2_ton / co2_max,
            100.0 * ev.annual_co2_ton / co2_max,
            "#B9CED7",
            "#2FB8B7" if imp_co2 else ("#DC2626" if co2_worse else "#22738C"),
            "#0F2C40",
            "#334E60",
            imp_co2,
            co2_worse,
            "Tetap" if abs(co2_pct) < 0.05 else f"{fmt_id_num(co2_pct, 1, signed=True)}%",
        )
    )

    # Row 7: Pemenuhan permintaan
    ful_diff = ev.total_demand_fulfillment_pct - base_ev.total_demand_fulfillment_pct
    ful_worse = ev.total_demand_fulfillment_pct < base_ev.total_demand_fulfillment_pct - 1e-6
    rows.append(
        _quant_row(
            "Pemenuhan permintaan",
            "% demand mingguan",
            f"{fmt_id_num(base_ev.total_demand_fulfillment_pct, 1)}%",
            f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
            base_ev.total_demand_fulfillment_pct,
            ev.total_demand_fulfillment_pct,
            "#B9CED7",
            "#2FB8B7" if imp_fulf else ("#DC2626" if ful_worse else "#22738C"),
            "#0F2C40",
            "#334E60",
            imp_fulf,
            ful_worse,
            "Tetap" if abs(ful_diff) < 0.05 else f"{fmt_id_num(ful_diff, 1, signed=True)} pp",
        )
    )

    # Row 8: Pelabuhan tidak disinggahi
    uns_worse = len(unserved_cur) > len(unserved_base)
    def _unserved_cell_html(ports_list: list[str], show_check: bool = False) -> str:
        if not ports_list:
            chk_h = _SD_CHECK_SVG if show_check else ""
            return f'<span class="nusa-cmp-val" style="color:#047857;">Tidak ada{chk_h}</span>'
        chips = "".join(
            f'<span class="nusa-ex-badge nusa-ex-err" style="margin-right:4px;">{p}</span>'
            for p in ports_list
        )
        return f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:4px;">{chips}</div>'

    fixed_ports = [p for p in unserved_base if p not in unserved_cur]
    new_missed = [p for p in unserved_cur if p not in unserved_base]
    if imp_unserved and fixed_ports and not new_missed:
        uns_delta_txt = f"{', '.join(fixed_ports)} terpenuhi"
        uns_d_cls = "nusa-sd-delta-pos"
    elif imp_unserved:
        uns_delta_txt = f"-{len(unserved_base) - len(unserved_cur)} pelabuhan"
        uns_d_cls = "nusa-sd-delta-pos"
    elif uns_worse:
        uns_delta_txt = f"+{len(unserved_cur) - len(unserved_base)} terlewat"
        uns_d_cls = "nusa-sd-delta-neg"
    else:
        uns_delta_txt = "Tetap"
        uns_d_cls = "nusa-sd-delta-neu"

    td_uns_cls = ' class="sd-cmp-win"' if imp_unserved else ""
    rows.append(
        '<tr>'
        f'<td><div class="nusa-cmp-metric-lbl">Pelabuhan tidak disinggahi</div><div class="nusa-cmp-metric-unit">Cakupan {len(ds.port_order)} pelabuhan</div></td>'
        f'<td>{_unserved_cell_html(unserved_base)}</td>'
        f'<td{td_uns_cls}>{_unserved_cell_html(unserved_cur, show_check=imp_unserved)}</td>'
        f'<td class="sd-ctr"><span class="nusa-sd-delta {uns_d_cls}">{uns_delta_txt}</span></td>'
        '</tr>'
    )

    return f'<div class="nusa-sd-wrap"><table class="nusa-sd-tbl nusa-sd-cmp">{colgroup}{thead}<tbody>{"".join(rows)}</tbody></table></div>'


def _build_routes_modes_table_html(ds, ev, active_sorted) -> str:
    """Tab 2: Visual route & operating mode table consistent with Overview's Rute aktif."""
    max_transit_lim = max(float(ds.kpi_targets.max_one_way_transit_days), 1e-6)
    tot_co2 = max(sum(m.annual_co2_ton for m in active_sorted), 1e-9)
    max_route_co2 = max((m.annual_co2_ton for m in active_sorted), default=1.0) or 1.0
    tot_ships = sum(fb.required for fb in ev.fleet.by_type.values())

    colgroup = (
        '<colgroup>'
        '<col style="width:6.0%;">'
        '<col style="width:28.5%;">'
        '<col style="width:7.5%;">'
        '<col style="width:6.5%;">'
        '<col style="width:4.8%;">'
        '<col style="width:6.8%;">'
        '<col style="width:7.2%;">'
        '<col style="width:9.2%;">'
        '<col style="width:6.5%;">'
        '<col style="width:7.5%;">'
        '<col style="width:9.5%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Rute</th>'
        '<th>Urutan singgah</th>'
        '<th>Kapal</th>'
        '<th class="sd-num">Speed</th>'
        '<th class="sd-ctr">Frek</th>'
        '<th class="sd-num">Jarak</th>'
        '<th class="sd-num">Round Trip</th>'
        '<th class="sd-num">Transit</th>'
        '<th class="sd-num">Armada</th>'
        '<th class="sd-num">BBM</th>'
        '<th class="sd-num">CO₂</th>'
        '</tr></thead>'
    )

    rows_html: list[str] = []
    if not active_sorted:
        rows_html.append('<tr><td colspan="11" class="sd-ctr" style="color:#4E6778;padding:18px!important;">Tidak ada rute aktif pada rencana ini.</td></tr>')
    else:
        for m in active_sorted:
            rcol = NUSA_ROUTE_DOT_COLORS.get(m.route_code, "#22738C")
            cap = ds.vessels[m.vessel_type].capacity_teu
            seq_html = render_port_sequence_html(ds.routes[m.route_code].outbound_sequence, ds.transshipment_ports)
            ship_badge = render_vessel_class_badge(m.vessel_type, "owned")
            spd_s = fmt_id_num(m.speed_kn, 1).replace(",0", "")

            tr_pct = min(100.0, 100.0 * m.one_way_transit_days / max_transit_lim)
            if m.one_way_transit_days > max_transit_lim + 1e-6:
                tr_col = "#DC2626"
                tr_txt_col = "#B91C1C"
            elif tr_pct >= 90.0:
                tr_col = "#B88B28"
                tr_txt_col = "#B88B28"
            else:
                tr_col = "#2FB8B7"
                tr_txt_col = "#0F2C40"

            co2_share_pct = 100.0 * m.annual_co2_ton / tot_co2
            co2_bar_w = max(5.0, min(100.0, 100.0 * m.annual_co2_ton / max_route_co2))

            rows_html.append(
                '<tr>'
                f'<td><span style="display:inline-flex;align-items:center;gap:6px;white-space:nowrap;">'
                f'<span class="nusa-rdot" style="background:{rcol};"></span>'
                f'<b style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:var(--fs-md);color:#0F2C40;">{m.route_code}</b></span></td>'
                f'<td><div style="display:flex;flex-wrap:wrap;align-items:center;gap:2px;">{seq_html}</div></td>'
                f'<td title="Kelas {m.vessel_type} ({cap} TEU)">{ship_badge}<div class="nusa-sd-sub" style="margin-top:2px;">{cap} TEU</div></td>'
                f'<td class="sd-num"><span class="nusa-sd-val-sm">{spd_s} kn</span></td>'
                f'<td class="sd-ctr"><span class="nusa-sd-sub" style="font-weight:600;color:#0F2C40;">{m.frequency_per_week}x</span></td>'
                f'<td class="sd-num"><span class="nusa-sd-val-sm">{fmt_id_num(m.one_way_distance_nm, 0)}</span> <span class="nusa-sd-sub">nm</span></td>'
                f'<td class="sd-num"><span class="nusa-sd-val-sm">{fmt_id_num(m.round_trip_days, 1)}</span> <span class="nusa-sd-sub">hr</span></td>'
                f'<td class="sd-num" title="Batas transit ≤ {fmt_id_num(max_transit_lim, 1)} hari ({fmt_id_num(tr_pct, 0)}%)">'
                f'<div class="nusa-sd-val-sm" style="color:{tr_txt_col};">{fmt_id_num(m.one_way_transit_days, 1)} hr</div>'
                f'<div class="nusa-sd-bar-bg"><div class="nusa-sd-bar-fill" style="width:{tr_pct:.1f}%;background:{tr_col};"></div></div></td>'
                f'<td class="sd-num"><span class="nusa-sd-val-sm">{m.vessels_required}</span> <span class="nusa-sd-sub">kpl</span></td>'
                f'<td class="sd-num"><span class="nusa-sd-val-sm">{fmt_id_num(m.annual_fuel_ton, 0)}</span> <span class="nusa-sd-sub">t</span></td>'
                f'<td class="sd-num" title="{fmt_id_num(co2_share_pct, 1)}% dari total CO₂">'
                f'<div class="nusa-sd-val-sm">{fmt_id_num(m.annual_co2_ton, 0)} t</div>'
                f'<div class="nusa-sd-bar-bg"><div class="nusa-sd-bar-fill" style="width:{co2_bar_w:.1f}%;background:#22738C;"></div></div></td>'
                '</tr>'
            )

    hub_codes = ", ".join(ds.transshipment_ports)
    footer_html = (
        '<div class="nusa-sd-footer">'
        f'<span><b style="color:#0F2C40;">Total: {tot_ships} kapal</b> · {fmt_id_num(ev.annual_fuel_ton, 0)} t BBM/thn · '
        f'{fmt_id_num(ev.annual_co2_ton, 0)} t CO₂/thn · Batas transit ≤ {fmt_id_num(max_transit_lim, 1)} hr</span>'
        '<span class="nusa-sd-legend">'
        f'<span><span class="nusa-port-chip nusa-port-hub" style="margin-right:5px;">HUB</span>Hub transshipment ({hub_codes})</span>'
        '<span><span class="nusa-port-chip" style="margin-right:5px;">PORT</span>Pelabuhan cabang</span>'
        '</span>'
        '</div>'
    )

    return (
        f'<div class="nusa-sd-wrap">'
        f'<table class="nusa-sd-tbl nusa-sd-route-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody></table>'
        f'{footer_html}'
        f'</div>'
    )


def _fleet_units_visual_html(used: int, cap: int, fill_bg: str, fill_bdr: str) -> str:
    """Render segmented ship-slot boxes (when cap <= 8) or progress bar + tabular x/y."""
    if cap <= 0:
        return '<span class="nusa-sd-sub">0/0</span>'
    if cap <= 8:
        boxes = []
        for idx in range(cap):
            if idx < used:
                boxes.append(f'<span class="nusa-sd-seg" style="background:{fill_bg};border:{fill_bdr};"></span>')
            else:
                boxes.append('<span class="nusa-sd-seg" style="background:#F1F6F8;border:1px solid #D5E3E9;"></span>')
        return (
            f'<div class="nusa-sd-seg-wrap">'
            f'<span class="nusa-sd-segs">{"".join(boxes)}</span>'
            f'<span class="nusa-sd-val-sm">{used}/{cap}</span>'
            f'</div>'
        )
    pct = max(0.0, min(100.0, 100.0 * used / cap))
    return (
        f'<div class="nusa-sd-inline-bar">'
        f'<div class="nusa-sd-inline-track"><div class="nusa-sd-inline-fill" style="width:{pct:.1f}%;background:{fill_bg};"></div></div>'
        f'<span class="nusa-sd-val-sm">{used}/{cap}</span>'
        f'</div>'
    )


def _build_fleet_allocation_table_html(ds, ev) -> str:
    """Tab 2: Visual fleet allocation table with vessel icons, segmented unit slots, and cost share bars."""
    tot_fleet_cost_m = max(float(ev.annual_fleet_cost_idr_m), 1e-9)
    colgroup = (
        '<colgroup>'
        '<col style="width:19%;">'
        '<col style="width:16%;">'
        '<col style="width:16%;">'
        '<col style="width:10%;">'
        '<col style="width:11%;">'
        '<col style="width:11%;">'
        '<col style="width:17%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Kelas</th>'
        '<th>Milik Dipakai</th>'
        '<th>Charter</th>'
        '<th class="sd-ctr">Lay-up</th>'
        '<th class="sd-num">Tarif Tetap</th>'
        '<th class="sd-num">Tarif Charter</th>'
        '<th class="sd-num">Biaya Armada</th>'
        '</tr></thead>'
    )

    rows_html: list[str] = []
    tot_own_u = tot_own_a = tot_cht_u = tot_cht_m = tot_lay = 0
    for vt in ("S", "M", "L"):
        fb = ev.fleet.by_type.get(vt)
        if fb is None:
            continue
        vs = ds.vessels[vt]
        tot_own_u += fb.owned_used
        tot_own_a += fb.owned_available
        tot_cht_u += fb.chartered
        tot_cht_m += fb.max_charter
        tot_lay += fb.layup

        ico_status = "owned" if fb.owned_used > 0 else ("charter" if fb.chartered > 0 else "layup")
        cls_cell = (
            '<div style="display:flex;align-items:center;gap:8px;">'
            f'{_vessel_class_svg(vt, ico_status)}'
            f'<div><div class="nusa-sd-val">Kelas {vt}</div><div class="nusa-sd-sub">{vs.capacity_teu} TEU</div></div>'
            '</div>'
        )
        own_cell = _fleet_units_visual_html(fb.owned_used, fb.owned_available, "#0F2C40", "1px solid #0F2C40")
        cht_cell = _fleet_units_visual_html(fb.chartered, fb.max_charter, "#22738C", "1px solid #22738C")
        lay_cell = (
            f'<span class="nusa-sd-layup-badge">{fb.layup} kapal</span>'
            if fb.layup > 0
            else '<span class="nusa-sd-sub">—</span>'
        )

        cost_b = fb.annual_cost_idr_m / 1000.0
        cost_share = 100.0 * fb.annual_cost_idr_m / tot_fleet_cost_m
        bar_w = max(3.0, min(100.0, cost_share)) if fb.annual_cost_idr_m > 0 else 0.0
        bar_col = "#0F2C40" if fb.owned_used + fb.chartered > 0 else "#94A3B8"

        rows_html.append(
            '<tr>'
            f'<td>{cls_cell}</td>'
            f'<td>{own_cell}</td>'
            f'<td>{cht_cell}</td>'
            f'<td class="sd-ctr">{lay_cell}</td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm">Rp {_fmt_qty(vs.owned_fixed_cost_idr_m_per_day)} jt</span><div class="nusa-sd-sub">per hari</div></td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm">Rp {_fmt_qty(vs.charter_cost_idr_m_per_day)} jt</span><div class="nusa-sd-sub">per hari</div></td>'
            f'<td class="sd-num" title="{fmt_id_num(cost_share, 1)}% dari total biaya armada">'
            f'<div style="display:flex;align-items:baseline;justify-content:flex-end;gap:6px;">'
            f'<span class="nusa-sd-val">Rp {fmt_id_num(cost_b, 2)} M</span>'
            f'<span class="nusa-sd-sub">{fmt_id_num(cost_share, 0)}%</span>'
            f'</div>'
            f'<div class="nusa-sd-bar-bg"><div class="nusa-sd-bar-fill" style="width:{bar_w:.1f}%;background:{bar_col};"></div></div>'
            '</td>'
            '</tr>'
        )

    tfoot = (
        '<tfoot><tr>'
        f'<td>Total armada ({ds.params.operating_days_per_year} hari)</td>'
        f'<td>{tot_own_u}/{tot_own_a} milik</td>'
        f'<td>{tot_cht_u}/{tot_cht_m} charter</td>'
        f'<td class="sd-ctr">{tot_lay} lay-up</td>'
        f'<td class="sd-num" colspan="2" style="color:#4E6778;font-weight:500;">Tarif lay-up {100*ds.params.layup_cost_fraction:.0f}% biaya tetap</td>'
        f'<td class="sd-num">Rp {fmt_id_num(ev.annual_fleet_cost_idr_m / 1000.0, 2)} M/thn</td>'
        '</tr></tfoot>'
    )

    return f'<div class="nusa-sd-wrap"><table class="nusa-sd-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody>{tfoot}</table></div>'


def _build_cost_structure_table_html(segs: list[tuple[str, float, str]], tot_c: float) -> str:
    """Tab 3: Crisp visual annual cost structure table tied to the segmented bar colors."""
    colgroup = (
        '<colgroup>'
        '<col style="width:45%;">'
        '<col style="width:23%;">'
        '<col style="width:32%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Komponen</th>'
        '<th class="sd-num">Biaya (Rp M)</th>'
        '<th class="sd-num">Porsi</th>'
        '</tr></thead>'
    )
    rows_html: list[str] = []
    for nm, val, col in segs:
        pct = 100.0 * val / max(tot_c, 1e-9)
        bar_w = max(2.0, min(100.0, pct)) if val > 0 else 0.0
        bar_col = "#7BC1CA" if col.upper() == "#B8E3E8" else col
        rows_html.append(
            '<tr>'
            f'<td><span style="display:inline-flex;align-items:center;gap:8px;">'
            f'<span class="nusa-sd-dot" style="background:{col};"></span>'
            f'<span style="font-weight:500;color:#0F2C40;">{nm}</span></span></td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm">Rp {fmt_id_num(val / 1000.0, 2)} M</span></td>'
            f'<td class="sd-num">'
            f'<div class="nusa-sd-inline-bar">'
            f'<div class="nusa-sd-inline-track"><div class="nusa-sd-inline-fill" style="width:{bar_w:.1f}%;background:{bar_col};"></div></div>'
            f'<span class="nusa-sd-val-sm" style="width:44px;text-align:right;">{fmt_id_num(pct, 1)}%</span>'
            f'</div></td>'
            '</tr>'
        )

    rows_html.append(
        '<tr class="sd-row-total">'
        '<td style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:var(--fs-md);color:#0F2C40;">Total biaya operasi</td>'
        f'<td class="sd-num"><span class="nusa-sd-val">Rp {fmt_id_num(tot_c / 1000.0, 2)} M</span></td>'
        '<td class="sd-num"><span class="nusa-sd-val">100%</span></td>'
        '</tr>'
    )

    return f'<div class="nusa-sd-wrap"><table class="nusa-sd-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody></table></div>'


def _build_od_allocation_table_html(ds, ev, active_rec: ConfigurationRecord) -> tuple[str, int, int]:
    """Tab 3: Scrollable visual OD cargo allocation table with port chips, fulfillment bars, and hub chips."""
    od_dem = ds.get_scenario_demand(active_rec.scenario_name)
    ts_map = active_rec.diagnostics.get("transshipment_by_od_port", {})
    hubs = set(ds.transshipment_ports)

    od_items = []
    unfull = 0
    for o, d in ds.od_pairs:
        dem = float(od_dem.get((o, d), 0.0))
        shp = float(ev.od_shipped.get((o, d), 0.0))
        ful = 100.0 * shp / dem if dem > 0 else 100.0
        if ful < 99.9:
            unfull += 1
        tariff = float(ds.tariff_idr_m.get((o, d), 0.0))
        ts_d = ts_map.get((o, d), {})
        od_items.append((dem, o, d, shp, ful, tariff, ts_d))

    od_items.sort(key=lambda x: x[0], reverse=True)

    colgroup = (
        '<colgroup>'
        '<col style="width:21%;">'
        '<col style="width:14%;">'
        '<col style="width:14%;">'
        '<col style="width:21%;">'
        '<col style="width:13%;">'
        '<col style="width:17%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Asal → Tujuan</th>'
        '<th class="sd-num">Demand (TEU/mgg)</th>'
        '<th class="sd-num">Terangkut (TEU/mgg)</th>'
        '<th class="sd-num">Pemenuhan</th>'
        '<th class="sd-num">Tarif (Rp jt/TEU)</th>'
        '<th>Transshipment</th>'
        '</tr></thead>'
    )

    rows_html: list[str] = []
    for dem, o, d, shp, ful, tariff, ts_d in od_items:
        is_partial = ful < 99.9
        tr_cls = ' class="sd-row-warn"' if is_partial else ""
        od_chips = render_port_sequence_html((o, d), hubs)

        bar_col = "#B88B28" if is_partial else "#2FB8B7"
        ful_txt_col = "#B88B28" if is_partial else "#0F2C40"
        ful_w = max(2.0, min(100.0, ful)) if shp > 0 else 0.0
        ful_lbl = "100%" if ful >= 99.95 else f"{fmt_id_num(ful, 1)}%"

        ts_entries = [(k, v) for k, v in ts_d.items() if v > 0.1]
        if ts_entries:
            ts_html = '<div style="display:flex;flex-wrap:wrap;gap:4px;">' + "".join(
                f'<span class="nusa-sd-ts-chip"><span class="nusa-sd-ts-hub">{k}</span><span>· {v:.0f}</span></span>'
                for k, v in ts_entries
            ) + '</div>'
        else:
            ts_html = '<span class="nusa-sd-sub">Langsung</span>'

        rows_html.append(
            f'<tr{tr_cls}>'
            f'<td><div style="display:inline-flex;align-items:center;">{od_chips}</div></td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm">{_fmt_qty(dem)}</span></td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm" style="color:{ful_txt_col};">{_fmt_qty(shp)}</span></td>'
            f'<td class="sd-num">'
            f'<div class="nusa-sd-inline-bar">'
            f'<div class="nusa-sd-inline-track"><div class="nusa-sd-inline-fill" style="width:{ful_w:.1f}%;background:{bar_col};"></div></div>'
            f'<span class="nusa-sd-val-sm" style="width:44px;text-align:right;color:{ful_txt_col};">{ful_lbl}</span>'
            f'</div></td>'
            f'<td class="sd-num"><span class="nusa-sd-val-sm">Rp {fmt_id_num(tariff, 1)}</span></td>'
            f'<td>{ts_html}</td>'
            '</tr>'
        )

    table_html = (
        f'<div class="nusa-sd-scroll">'
        f'<table class="nusa-sd-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody></table>'
        f'</div>'
    )
    return table_html, len(od_items), unfull


def _lookup_rank_and_objective(rec: ConfigurationRecord) -> tuple[Optional[int], Optional[ObjectiveMode]]:
    summary = st.session_state.get("explorer_search_summary")
    if summary is None:
        return None, None
    for idx, r in enumerate(summary.records, start=1):
        if r.signature == rec.signature or r.config_id == rec.config_id:
            return idx, summary.objective
    return None, summary.objective


def render_solution_detail() -> None:
    """Render NUSA 4-Tab Solution Detail."""
    st.markdown(_SOLUTION_DETAIL_CSS, unsafe_allow_html=True)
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

    rank_pos_init, _ = _lookup_rank_and_objective(rec)
    title_lbl = f"Detail Rencana #{rank_pos_init}" if rank_pos_init else f"Detail Rencana {rec.config_id}"

    render_page_banner(title_lbl, "", breadcrumb="Solution Detail")
    render_active_dataset_status_banner(show_stale_check=True)

    # Top Plan Selector Strip
    with st.container(border=True):
        s1, s2, s3, s4, s5 = st.columns([2.05, 1.05, 0.85, 1.1, 1.2])
        id_options = list(by_id.keys())
        inspect_id = s1.selectbox(
            "Rencana yang diinspeksi",
            options=id_options,
            index=id_options.index(rec.config_id),
            format_func=lambda cid: f"{cid} ({' + '.join(sorted(m.route_code for m in by_id[cid].evaluation.active_modes))}, {sum(by_id[cid].evaluation.kpi_pass.values())}/8 KPI)",
            key="sel_sol_detail_inspect",
        )
        active_rec = by_id[inspect_id]
        ev = active_rec.evaluation
        rank_pos, rank_obj = _lookup_rank_and_objective(active_rec)
        goal_txt = str(OBJECTIVE_METADATA[rank_obj]["label"]) if rank_obj is not None else "Referensi"

        s2.markdown("<div style='height:30px'></div>", unsafe_allow_html=True)
        s2.markdown(
            f'<div style="font-size:var(--fs-sm);color:#4E6778;white-space:nowrap;">Tujuan: <b style="color:#0F2C40;">{goal_txt.replace("Lowest ", "Min ").replace("Highest ", "Max ")}</b></div>',
            unsafe_allow_html=True,
        )

        s3.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        if s3.button("Pin Rencana", width="stretch", key="btn_sol_detail_pin"):
            select_configuration(active_rec)
            save_configuration_record(active_rec)
            st.toast(f"{active_rec.config_id} dikunci sebagai rencana aktif.")
            st.rerun()

        s4.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
        if s4.button("Uji Sensitivity", width="stretch", key="btn_sol_detail_sens"):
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

    # 5-Card Stat Strip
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
                ("Armada aktif", f"{tot_ships} kapal", f"{fleet_mix}, {lay_ships} lay-up", ""),
            ]
        ),
        unsafe_allow_html=True,
    )

    tabs = st.tabs([
        "1  Overview & Map",
        "2  Routes & Fleet",
        "3  Financials & Cargo",
        "4  KPI Scorecard (8 Target)",
    ])

    active_sorted = sorted(ev.active_modes, key=lambda x: x.route_code)

    # -------------------------------------------------------------------------
    # TAB 1: OVERVIEW & MAP + ROUTE INSPECTOR
    # -------------------------------------------------------------------------
    with tabs[0]:
        map_col, insp_col = st.columns([1.65, 1.0])
        active_route_codes = [m.route_code for m in active_sorted]

        with insp_col:
            with st.container(border=True):
                st.markdown(render_card_header("Inspeksi rute"), unsafe_allow_html=True)
                highlight_route = st.selectbox(
                    "Rute yang ditampilkan",
                    options=["All Active Routes"] + active_route_codes,
                    index=1 if active_route_codes else 0,
                    key="sel_sol_map_route",
                )
                direction_filter = st.radio(
                    "Arah pelayaran",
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
                    spd_s = fmt_id_num(insp_mode.speed_kn, 1).replace(",0", "")
                    st.markdown(
                        f"""
                        <div style="font-family:'Plus Jakarta Sans',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;margin-top:4px;">
                            {insp_mode.route_code}: {rspec.outbound_sequence[0]} - {rspec.outbound_sequence[-1]}
                        </div>
                        <div style="font-size:var(--fs-sm);color:#4E6778;margin-bottom:8px;">
                            Pendulum {len(rspec.outbound_sequence)} pelabuhan, {fmt_id_num(insp_mode.one_way_distance_nm, 0)} nm sekali jalan
                        </div>
                        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:10px;">
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Kapal</div><div style="font-weight:700;font-size:var(--fs-md);">{insp_mode.vessel_type} ({cap_teu})</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Speed</div><div class="nusa-count" style="font-weight:700;font-size:var(--fs-md);">{spd_s} kn</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Frekuensi</div><div style="font-weight:700;font-size:var(--fs-md);">{insp_mode.frequency_per_week}x/mgg</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Armada</div><div class="nusa-count" style="font-weight:700;font-size:var(--fs-md);">{insp_mode.vessels_required} kapal</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Round trip</div><div class="nusa-count" style="font-weight:700;font-size:var(--fs-md);">{fmt_id_num(insp_mode.round_trip_days, 1)} hr</div></div>
                            <div style="background:#F6FAFB;border-radius:8px;padding:6px 8px;"><div style="font-size:var(--fs-sm);color:#4E6778;">Transit</div><div class="nusa-count" style="font-weight:700;font-size:var(--fs-md);">{fmt_id_num(insp_mode.one_way_transit_days, 1)} hr</div></div>
                        </div>
                        <div style="font-size:var(--fs-sm);font-weight:600;color:#4E6778;margin-bottom:6px;">
                            Muatan per leg (kapasitas {cap_teu * insp_mode.frequency_per_week} TEU/mgg)
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    out_l = [lu for lu in ev.leg_utilizations if lu.route_code == insp_mode.route_code and lu.direction == "out"]
                    ret_l = {(lu.to_port, lu.from_port): lu for lu in ev.leg_utilizations if lu.route_code == insp_mode.route_code and lu.direction == "ret"}
                    leg_bars_html = []
                    for lu in out_l:
                        rlu = ret_l.get((lu.from_port, lu.to_port))
                        r_load = rlu.load_teu_wk if rlu else 0.0
                        r_pct = rlu.nominal_util_pct if rlu else 0.0
                        leg_bars_html.append(
                            f'<div style="margin-bottom:8px;">'
                            f'<div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);margin-bottom:3px;">'
                            f'<span><b>{lu.from_port} - {lu.to_port}</b> <span style="color:#4E6778;">{lu.distance_nm} nm</span></span>'
                            f'<span style="font-weight:600;color:#0F2C40;font-variant-numeric:tabular-nums;">{lu.load_teu_wk:.0f} / {r_load:.0f} TEU</span></div>'
                            f'<div style="display:flex;align-items:center;gap:6px;font-size:var(--fs-sm);color:#4E6778;">'
                            f'<span style="width:32px;">Pergi</span>'
                            f'<div style="flex:1;height:5px;background:#E6F0F3;border-radius:999px;"><div class="nusa-anim-bar" style="height:5px;width:{min(100,lu.nominal_util_pct):.1f}%;background:#22738C;border-radius:999px;"></div></div>'
                            f'<span style="width:32px;text-align:right;font-weight:600;font-variant-numeric:tabular-nums;">{lu.nominal_util_pct:.0f}%</span></div>'
                            f'<div style="display:flex;align-items:center;gap:6px;font-size:var(--fs-sm);color:#4E6778;margin-top:2px;">'
                            f'<span style="width:32px;">Balik</span>'
                            f'<div style="flex:1;height:5px;background:#E6F0F3;border-radius:999px;"><div class="nusa-anim-bar" style="height:5px;width:{min(100,r_pct):.1f}%;background:#83E7DE;border-radius:999px;"></div></div>'
                            f'<span style="width:32px;text-align:right;font-weight:600;font-variant-numeric:tabular-nums;">{r_pct:.0f}%</span></div></div>'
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
                    anim_token=get_anim_token(),
                )

        with st.container(border=True):
            cmp_legend = (
                f'<span class="nusa-card-meta" style="display:inline-flex;align-items:center;gap:5px;">'
                f'{_SD_CHECK_SVG}<span>Membaik vs baseline</span></span>'
            )
            st.markdown(
                render_card_header("Perbandingan dengan baseline", exception_html=cmp_legend),
                unsafe_allow_html=True,
            )
            st.markdown(
                _build_baseline_comparison_html(ds, ev, base_ev, active_rec.config_id),
                unsafe_allow_html=True,
            )

    # -------------------------------------------------------------------------
    # TAB 2: ROUTES & FLEET
    # -------------------------------------------------------------------------
    with tabs[1]:
        with st.container(border=True):
            st.markdown(
                render_card_header("Rute & mode operasi", meta=f"{len(active_sorted)} dari {len(ds.routes)} kandidat aktif"),
                unsafe_allow_html=True,
            )
            st.markdown(
                _build_routes_modes_table_html(ds, ev, active_sorted),
                unsafe_allow_html=True,
            )

        mid1, mid2 = st.columns([1.45, 1.0])
        with mid1:
            with st.container(border=True):
                st.markdown(render_card_header("Utilisasi per leg", meta="Batas isi 95%"), unsafe_allow_html=True)
                st.plotly_chart(build_nusa_leg_grouped_chart(ev), width="stretch", config={"displayModeBar": False})
        with mid2:
            with st.container(border=True):
                n_call_viol = len(ev.port_call_violations)
                call_ex = render_exception_badge(f"{n_call_viol} pelanggaran", level="error") if n_call_viol > 0 else ""
                st.markdown(
                    render_card_header(
                        "Frekuensi singgah mingguan",
                        meta="Semua terpenuhi" if n_call_viol == 0 else "",
                        exception_html=call_ex,
                    ),
                    unsafe_allow_html=True,
                )
                st.markdown(render_nusa_freq_matrix_html(ds, ev), unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown(render_card_header("Alokasi armada", meta="Owned-first, lalu charter"), unsafe_allow_html=True)
            st.markdown(
                _build_fleet_allocation_table_html(ds, ev),
                unsafe_allow_html=True,
            )

    # -------------------------------------------------------------------------
    # TAB 3: FINANCIALS & CARGO
    # -------------------------------------------------------------------------
    with tabs[2]:
        fin_l, fin_r = st.columns([1.35, 1.0])

        with fin_l:
            with st.container(border=True):
                st.markdown(render_card_header("Struktur biaya tahunan", meta="Rp miliar / tahun"), unsafe_allow_html=True)
                tot_c = max(ev.annual_total_cost_idr_m, 1e-9)
                own_c = sum(fb.owned_used * ds.vessels[k].owned_fixed_cost_idr_m_per_day * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                cht_c = sum(fb.chartered * ds.vessels[k].charter_cost_idr_m_per_day * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                lay_c = sum(fb.layup * ds.vessels[k].owned_fixed_cost_idr_m_per_day * ds.params.layup_cost_fraction * ds.params.operating_days_per_year for k, fb in ev.fleet.by_type.items())
                segs = [
                    ("Armada milik", own_c, "#0F2C40"),
                    ("Charter", cht_c, "#22738C"),
                    ("Lay-up", lay_c, "#4E6778"),
                    ("Bahan bakar", ev.annual_fuel_cost_idr_m, "#2FB8B7"),
                    ("Handling & transshipment", ev.annual_od_handling_cost_idr_m + ev.annual_transshipment_cost_idr_m, "#83E7DE"),
                    ("Port call", ev.annual_port_call_cost_idr_m, "#B8E3E8"),
                ]
                seg_bar = "".join(
                    f'<div style="width:{100*v/tot_c:.2f}%;background:{col};height:14px;" title="{nm}: Rp {fmt_id_num(v/1000.0, 2)} M"></div>'
                    for nm, v, col in segs if v > 0
                )
                st.markdown(
                    f'<div class="nusa-sd-seg-bar" style="display:flex;border-radius:8px;overflow:hidden;margin:4px 0 12px 0;gap:2px;">{seg_bar}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    _build_cost_structure_table_html(segs, tot_c),
                    unsafe_allow_html=True,
                )

        with fin_r:
            with st.container(border=True):
                st.markdown(render_card_header("Laba-rugi operasi"), unsafe_allow_html=True)
                rev_teu = ev.annual_revenue_idr_m / max(ev.weekly_shipped_teu * ds.params.operating_weeks_per_year, 1e-9)
                pl_rows = [
                    ("Pendapatan freight", f"Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 2)} M", ""),
                    ("Biaya operasi", f"-Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 2)} M", ""),
                    ("Kontribusi operasi", f"{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M", "#047857" if con_b >= 0 else "#B91C1C"),
                    ("Operating margin", f"{fmt_id_num(ev.operating_margin_pct, 2, signed=True)}%", "#047857" if ev.operating_margin_pct >= 0 else "#B91C1C"),
                    ("Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", ""),
                    ("Revenue per TEU", f"Rp {fmt_id_num(rev_teu, 2)} jt", ""),
                ]
                st.markdown(_render_counted_kv_list(pl_rows), unsafe_allow_html=True)

                if abs(ev.operating_margin_pct) < 2.0 and ev.annual_fuel_cost_idr_m > 0:
                    be_fuel_pct = 100.0 * ev.annual_contribution_idr_m / ev.annual_fuel_cost_idr_m
                    if be_fuel_pct > 0:
                        st.markdown(
                            f'<div style="background:#FFF6DB;border:1px solid #FBE8AD;border-radius:8px;padding:8px 10px;font-size:var(--fs-sm);color:#0F2C40;margin:10px 0;">'
                            f'<b style="color:#B88B28;">Margin tipis:</b> titik impas hilang jika harga BBM naik <b style="color:#B88B28;">+{fmt_id_num(be_fuel_pct, 2)}%</b>.</div>',
                            unsafe_allow_html=True,
                        )

                st.markdown('<div style="font-size:var(--fs-sm);font-weight:600;color:#4E6778;margin:12px 0 6px 0;">Biaya variabel per rute (BBM + port call, Rp M/thn)</div>', unsafe_allow_html=True)
                max_var = max(((m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m) / 1000.0 for m in active_sorted), default=1.0)
                var_h = "".join(
                    render_progress_row(
                        m.route_code,
                        fmt_id_num((m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m) / 1000.0, 1),
                        100.0 * ((m.annual_fuel_cost_idr_m + m.annual_port_call_cost_idr_m) / 1000.0) / max_var,
                    )
                    for m in active_sorted
                )
                st.markdown(f'<div class="nusa-sd-var-list">{var_h}</div>', unsafe_allow_html=True)

        # Hub transshipment
        with st.container(border=True):
            tot_ts = sum(ev.transship_by_port.values())
            st.markdown(render_card_header("Transshipment di hub", meta=f"{tot_ts:.0f} TEU/mgg dipindah kapal"), unsafe_allow_html=True)
            hub_cards_html: list[str] = []
            for tp in ds.transshipment_ports:
                vol = ev.transship_by_port.get(tp, 0.0)
                lim = ds.ports[tp].transshipment_yard_limit or 1.0
                pct_u = min(100.0, 100.0 * vol / lim)
                warn = pct_u >= 95.0
                bar_c = "#B88B28" if warn else "#2FB8B7"
                val_c = "#B88B28" if warn else "#0F2C40"
                w_pct = max(2.0, min(100.0, pct_u))
                hub_cards_html.append(
                    f'<div class="nusa-sd-hub-card">'
                    f'<div class="nusa-prog-row">'
                    f'<div class="nusa-prog-head">'
                    f'<span><b>{tp}</b> <span style="color:#4E6778;font-weight:400;">{ds.ports[tp].name}</span></span>'
                    f'<span style="font-weight:700;color:{val_c};font-variant-numeric:tabular-nums;">{vol:.0f} / {lim:.0f} TEU ({pct_u:.0f}%)</span>'
                    f'</div>'
                    f'<div class="nusa-prog-track">'
                    f'<div class="nusa-prog-fill" style="width:{w_pct:.1f}%;background:{bar_c};"></div>'
                    f'</div>'
                    f'</div>'
                    f'</div>'
                )
            n_hubs = max(1, len(ds.transshipment_ports))
            st.markdown(
                f'<div class="nusa-sd-hub-grid" style="grid-template-columns:repeat({n_hubs},minmax(0,1fr));">{"".join(hub_cards_html)}</div>',
                unsafe_allow_html=True,
            )

        # OD Allocation
        with st.container(border=True):
            od_html, od_total_cnt, od_unfull = _build_od_allocation_table_html(ds, ev, active_rec)
            st.markdown(
                render_card_header(
                    f"Alokasi muatan ({od_total_cnt} pasangan OD)",
                    meta=f"{od_unfull} pasang di bawah 100%" if od_unfull > 0 else "Semua 100% terpenuhi",
                ),
                unsafe_allow_html=True,
            )
            st.markdown(od_html, unsafe_allow_html=True)

    # -------------------------------------------------------------------------
    # TAB 4: KPI SCORECARD (8 TARGETS)
    # -------------------------------------------------------------------------
    with tabs[3]:
        t = ds.kpi_targets
        n_pass = sum(ev.kpi_pass.values())
        kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
        ring_cls = "" if kpi_ok else "nusa-ring-wrap-fail"
        ring_c = "" if kpi_ok else "nusa-ring-fail"
        fail_ex = render_exception_badge(f"{8 - n_pass} gagal", level="error") if n_pass < 8 else ""

        st.markdown(
            f"""
            <div class="nusa-ring-wrap {ring_cls}" style="justify-content:space-between;">
                <div style="display:flex;align-items:center;gap:12px;">
                    <div class="nusa-ring {ring_c}">{n_pass}/8</div>
                    <div>
                        <div style="font-weight:700;font-size:var(--fs-md);color:#0F2C40;">
                            {'Semua target KPI Tabel C.1 terpenuhi' if kpi_ok else f'{8 - n_pass} dari 8 target KPI belum terpenuhi'}
                        </div>
                        <div style="font-size:var(--fs-sm);color:#4E6778;">
                            {active_rec.feasibility_category}, {ev.total_kpi8_violations} pelanggaran layanan (baseline {sum(base_ev.kpi_pass.values())}/8)
                        </div>
                    </div>
                </div>
                <div>{fail_ex}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        r1 = st.columns(4)
        c_max = max(base_ev.cost_per_teu_idr_m, t.max_cost_per_teu_idr_m, ev.cost_per_teu_idr_m) * 1.1
        r1[0].markdown(
            render_nusa_kpi_track_card(
                "KPI 1 Cost per TEU", fmt_id_num(ev.cost_per_teu_idr_m, 2),
                f"Rp jt/TEU, target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}",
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
                "KPI 2 Biaya operasi tahunan", fmt_id_num(ev.annual_total_cost_idr_m/1000, 1),
                f"Rp miliar, target ≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 1)}",
                "Lolos" if ev.kpi_pass["KPI_2_annual_cost"] else "Gagal", ev.kpi_pass["KPI_2_annual_cost"],
                f"{fmt_id_num(abs(t.max_annual_cost_idr_m - ev.annual_total_cost_idr_m)/1000, 1)} M {'di bawah' if ev.annual_total_cost_idr_m <= t.max_annual_cost_idr_m else 'di atas'} target",
                100 * ev.annual_total_cost_idr_m / b_max, 100 * t.max_annual_cost_idr_m / b_max, 100 * base_ev.annual_total_cost_idr_m / b_max,
                ev.kpi_pass["KPI_2_annual_cost"],
            ),
            unsafe_allow_html=True,
        )
        r1[2].markdown(
            render_nusa_kpi_track_card(
                "KPI 3 Slot util total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%",
                f"target ≥ {fmt_id_num(100*t.min_total_slot_util, 1)}%, base {fmt_id_num(base_ev.total_slot_util_pct, 1)}%",
                "Lolos" if ev.kpi_pass["KPI_3_total_slot_util"] else "Gagal", ev.kpi_pass["KPI_3_total_slot_util"],
                f"{fmt_id_num(ev.total_slot_util_pct - 100*t.min_total_slot_util, 1, signed=True)} pp vs target",
                ev.total_slot_util_pct, 100 * t.min_total_slot_util, base_ev.total_slot_util_pct,
                ev.kpi_pass["KPI_3_total_slot_util"],
            ),
            unsafe_allow_html=True,
        )
        r1[3].markdown(
            render_nusa_kpi_track_card(
                "KPI 4 Slot util arah balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%",
                f"target ≥ {fmt_id_num(100*t.min_return_slot_util, 1)}%, base {fmt_id_num(base_ev.return_slot_util_pct, 1)}%",
                "Lolos" if ev.kpi_pass["KPI_4_return_slot_util"] else "Gagal", ev.kpi_pass["KPI_4_return_slot_util"],
                f"{fmt_id_num(ev.return_slot_util_pct - 100*t.min_return_slot_util, 1, signed=True)} pp vs target",
                min(98, ev.return_slot_util_pct * 2.2), min(95, 100 * t.min_return_slot_util * 2.2), min(95, base_ev.return_slot_util_pct * 2.2),
                ev.kpi_pass["KPI_4_return_slot_util"],
            ),
            unsafe_allow_html=True,
        )

        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        r2 = st.columns(4)
        r2[0].markdown(
            render_nusa_kpi_track_card(
                "KPI 5 Pemenuhan permintaan", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%",
                f"target ≥ {100*t.min_total_demand_fulfillment:.0f}%, base {fmt_id_num(base_ev.total_demand_fulfillment_pct, 1)}%",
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
                "KPI 6 Emisi CO₂", fmt_id_num(ev.annual_co2_ton, 0),
                f"ton/thn, target ≤ {fmt_id_num(t.max_annual_co2_ton, 0)}",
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
                "KPI 7 Intensitas emisi", fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3),
                f"kg CO₂/TEU-km, target ≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}",
                "Lolos" if ev.kpi_pass["KPI_7_emission_intensity"] else "Gagal", ev.kpi_pass["KPI_7_emission_intensity"],
                f"{fmt_id_num(abs(t.max_emission_intensity_kg_per_teu_km - ev.emission_intensity_kg_per_teu_km), 3)} {'di bawah' if ev.emission_intensity_kg_per_teu_km <= t.max_emission_intensity_kg_per_teu_km else 'di atas'} target",
                100 * ev.emission_intensity_kg_per_teu_km / ei_m, 100 * t.max_emission_intensity_kg_per_teu_km / ei_m, 100 * base_ev.emission_intensity_kg_per_teu_km / ei_m,
                ev.kpi_pass["KPI_7_emission_intensity"],
            ),
            unsafe_allow_html=True,
        )
        r2[3].markdown(
            render_nusa_kpi_track_card(
                "KPI 8 Frekuensi & transit", f"{ev.total_kpi8_violations}",
                f"pelanggaran, transit ≤ {fmt_id_num(t.max_one_way_transit_days, 1)} hr",
                "Lolos" if ev.kpi_pass["KPI_8_compliance"] else "Gagal", ev.kpi_pass["KPI_8_compliance"],
                "tepat 0" if ev.total_kpi8_violations == 0 else f"{ev.total_kpi8_violations} pelanggaran",
                8 if ev.total_kpi8_violations == 0 else min(95, ev.total_kpi8_violations * 25), 8, min(95, base_ev.total_kpi8_violations * 25),
                ev.kpi_pass["KPI_8_compliance"],
            ),
            unsafe_allow_html=True,
        )

        # 3-Column Structured Summary reusing render_kv_list
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        sc1, sc2, sc3 = st.columns(3)
        with sc1:
            with st.container(border=True):
                st.markdown(render_card_header("Finansial"), unsafe_allow_html=True)
                st.markdown(
                    _render_counted_kv_list([
                        ("Pendapatan", f"Rp {fmt_id_num(ev.annual_revenue_idr_m/1000, 1)} M", ""),
                        ("Biaya operasi", f"Rp {fmt_id_num(ev.annual_total_cost_idr_m/1000, 1)} M", ""),
                        ("Kontribusi", f"{'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M", "#047857" if con_b >= 0 else "#B91C1C"),
                        ("Cost per TEU", f"Rp {fmt_id_num(ev.cost_per_teu_idr_m, 2)} jt", ""),
                    ]),
                    unsafe_allow_html=True,
                )
        with sc2:
            with st.container(border=True):
                st.markdown(render_card_header("Operasional"), unsafe_allow_html=True)
                st.markdown(
                    _render_counted_kv_list([
                        ("TEU terangkut", f"{ev.weekly_shipped_teu:.0f} / {ev.weekly_demand_teu:.0f} per mgg", ""),
                        ("Slot util total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", ""),
                        ("Slot util pergi", f"{fmt_id_num(ev.outbound_slot_util_pct, 1)}%", ""),
                        ("Slot util balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", ""),
                    ]),
                    unsafe_allow_html=True,
                )
        with sc3:
            with st.container(border=True):
                st.markdown(render_card_header("Lingkungan"), unsafe_allow_html=True)
                st.markdown(
                    _render_counted_kv_list([
                        ("Bahan bakar", f"{fmt_id_num(ev.annual_fuel_ton, 0)} t/thn", ""),
                        ("Emisi CO₂", f"{fmt_id_num(ev.annual_co2_ton, 0)} t/thn", ""),
                        ("Intensitas", f"{fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3)} kg/TEU-km", ""),
                        ("Faktor emisi", f"{fmt_id_num(ds.params.co2_emission_factor_ton_per_ton, 3)} t CO₂/t HFO", ""),
                    ]),
                    unsafe_allow_html=True,
                )

        with st.container(border=True):
            st.markdown(
                render_card_header(
                    "Kinerja per pelabuhan",
                    meta=f"3TP ≥{100*ds.kpi_targets.min_3tp_port_fulfillment:.0f}%, lain ≥{100*ds.kpi_targets.min_other_port_fulfillment:.0f}%",
                ),
                unsafe_allow_html=True,
            )
            st.plotly_chart(build_nusa_port_fulfillment_chart(ds, ev, height=240, show_labels=True), width="stretch", config={"displayModeBar": False}, key="plt_sol_kpi_port")

        with st.expander(f"Utilisasi per leg ({len(ev.leg_utilizations)} leg)", expanded=False):
            st.plotly_chart(build_nusa_leg_grouped_chart(ev), width="stretch", config={"displayModeBar": False}, key="plt_sol_kpi_legs")
