"""Screens 08-09: NUSA Sensitivity Analysis (What-If Lab + 4 Key Casebook Stress Tests)."""

from __future__ import annotations

from html import escape as _html_escape

import pandas as pd
import streamlit as st

from app.components.charts import (
    build_fuel_sensitivity_chart,
    build_scenario_chart,
    build_transit_sensitivity_chart,
    build_whatif_cost_bar_chart,
)
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    bump_anim_token,
    render_card_header,
    render_nusa_skeleton,
    render_nusa_stat_strip,
    render_page_banner,
)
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
)
from kpnb.scenario_analysis import (
    ScenarioSpec,
    default_competition_scenarios,
    run_demand_scenarios_analysis,
    run_fuel_price_sensitivity,
    run_return_cargo_sensitivity,
    run_scenario_on_fixed_network,
    run_transit_time_sensitivity,
)

_SENS_SCOPED_CSS = (
    "<style>"
    ".nusa-base-rail{margin:-10px 0 14px 0;padding:0 2px;}"
    ".nusa-base-track{position:relative;height:8px;margin-bottom:5px;}"
    ".nusa-base-line{position:absolute;left:0;right:0;top:3px;height:2px;background:#DCE7EC;border-radius:999px;}"
    ".nusa-base-span{position:absolute;top:2.5px;height:3px;border-radius:999px;z-index:1;}"
    ".nusa-base-pin{position:absolute;top:-2px;width:2.5px;height:12px;background:#0F2C40;border-radius:2px;transform:translateX(-50%);z-index:2;}"
    ".nusa-base-pin::after{content:'';position:absolute;top:-3px;left:50%;transform:translateX(-50%);width:5px;height:5px;border-radius:50%;background:#0F2C40;}"
    ".nusa-base-cur{position:absolute;top:0.5px;width:7px;height:7px;border-radius:50%;transform:translateX(-50%);border:1.5px solid #FFFFFF;z-index:3;}"
    ".nusa-base-meta{display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:var(--fs-sm);line-height:1.15rem;}"
    ".nusa-base-def{display:inline-flex;align-items:center;gap:5px;color:#4E6778;white-space:nowrap;}"
    ".nusa-base-def b{color:#0F2C40;font-weight:600;font-variant-numeric:tabular-nums;}"
    ".nusa-base-pin-ico{display:inline-block;width:3px;height:10px;border-radius:2px;background:#0F2C40;flex-shrink:0;}"
    ".nusa-base-same{color:#64748B;font-size:var(--fs-sm);white-space:nowrap;}"
    ".nusa-base-delta{display:inline-flex;align-items:center;padding:1px 7px;border-radius:999px;font-size:var(--fs-sm);font-weight:600;line-height:1.1rem;white-space:nowrap;font-variant-numeric:tabular-nums;}"
    ".nusa-base-delta-info{background:#ECF7F8;color:#165E73;border:1px solid #BFE3E6;}"
    ".nusa-base-delta-warn{background:#FFF6DB;color:#B88B28;border:1px solid #FBE8AD;}"
    "div[data-testid='stHorizontalBlock']:has(.nusa-st-card){align-items:stretch !important;}"
    "div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn'] > div[data-testid='stVerticalBlock'] > div[data-testid='stElementContainer']:only-child:has(.nusa-st-card),"
    "div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn'] > div[data-testid='stVerticalBlock'] > div[data-testid='stElementContainer']:only-child:has(.nusa-st-card) > div[data-testid='stMarkdown'],"
    "div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn'] > div[data-testid='stVerticalBlock'] > div[data-testid='stElementContainer']:only-child:has(.nusa-st-card) > div[data-testid='stMarkdown'] > div,"
    "div[data-testid='stHorizontalBlock'] > div[data-testid='stColumn'] > div[data-testid='stVerticalBlock'] > div[data-testid='stElementContainer']:only-child:has(.nusa-st-card) div[data-testid='stMarkdownContainer']{flex:1 1 auto !important;height:100% !important;width:100% !important;margin:0 !important;padding:0 !important;display:flex !important;flex-direction:column !important;align-items:stretch !important;}"
    ".nusa-st-card{flex:1 1 auto !important;height:100% !important;width:100% !important;margin:0 !important;display:flex;flex-direction:column;justify-content:space-between;min-height:134px;padding:14px 16px !important;box-sizing:border-box;}"
    ".nusa-st-pass{background:#F2FBF7 !important;border:1px solid #BBE7D4 !important;}"
    ".nusa-st-fail{background:#FEF2F2 !important;border:1px solid #FECACA !important;}"
    ".nusa-st-top{display:flex;justify-content:space-between;align-items:center;gap:8px;}"
    ".nusa-st-lbl{font-size:var(--fs-sm);font-weight:600;color:#334E60;line-height:1.1rem;}"
    ".nusa-st-ico{width:26px;height:26px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;}"
    ".nusa-st-ico-pass{background:#047857;}"
    ".nusa-st-ico-fail{background:#DC2626;}"
    ".nusa-st-val{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-lg);font-weight:700;line-height:1.5rem;margin:6px 0 8px 0;font-variant-numeric:tabular-nums;}"
    ".nusa-st-foot{display:flex;flex-direction:column;gap:5px;}"
    ".nusa-st-pill-row{display:flex;align-items:center;flex-wrap:wrap;gap:6px;}"
    ".nusa-st-pill{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;font-size:var(--fs-sm);font-weight:600;line-height:1.1rem;white-space:nowrap;font-variant-numeric:tabular-nums;}"
    ".nusa-st-pill-pass{background:#DCFCE7;color:#047857;border:1px solid #A7F3D0;}"
    ".nusa-st-pill-fail{background:#FEE2E2;color:#B91C1C;border:1px solid #FCA5A5;}"
    ".nusa-st-sub{font-size:var(--fs-sm);color:#4E6778;line-height:1.15rem;}"
    ".nusa-st-dots{display:inline-flex;align-items:center;gap:4px;}"
    ".nusa-st-dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex-shrink:0;}"
    ".nusa-st-dot-ok{background:#059669;}"
    ".nusa-st-dot-bad{background:#DC2626;box-shadow:0 0 0 2px #FECACA;}"
    ".nusa-sens-tbl-wrap{border:1px solid #E4EEF2;border-radius:10px;overflow:hidden;background:#FFFFFF;margin:4px 0 6px 0;}"
    ".stMarkdown table.nusa-sens-tbl,table.nusa-sens-tbl{width:100% !important;margin:0 !important;border-collapse:collapse !important;border:none !important;table-layout:fixed;}"
    ".stMarkdown table.nusa-sens-tbl thead th,table.nusa-sens-tbl thead th{background:#F6FAFB !important;border:none !important;border-bottom:1.5px solid #DCE7EC !important;padding:9px 8px !important;font-family:'Inter','Plus Jakarta Sans',sans-serif;font-size:var(--fs-sm);font-weight:600;color:#4E6778;text-align:left;white-space:nowrap;}"
    ".stMarkdown table.nusa-sens-tbl tbody td,table.nusa-sens-tbl tbody td{padding:9px 8px !important;border:none !important;border-bottom:1px solid #EEF5F7 !important;vertical-align:middle;font-size:var(--fs-sm);color:#0F2C40;background:#FFFFFF;overflow:hidden;}"
    ".stMarkdown table.nusa-sens-tbl tbody tr:last-child td,table.nusa-sens-tbl tbody tr:last-child td{border-bottom:none !important;}"
    ".stMarkdown table.nusa-sens-tbl tbody tr:hover td,table.nusa-sens-tbl tbody tr:hover td{background:#F8FCFD;}"
    ".stMarkdown table.nusa-sens-tbl tbody tr.nusa-sens-best td,table.nusa-sens-tbl tbody tr.nusa-sens-best td{background:#F4FAFA;}"
    ".stMarkdown table.nusa-sens-tbl th.s-num,.stMarkdown table.nusa-sens-tbl td.s-num,table.nusa-sens-tbl th.s-num,table.nusa-sens-tbl td.s-num{text-align:right;}"
    ".stMarkdown table.nusa-sens-tbl th.s-ctr,.stMarkdown table.nusa-sens-tbl td.s-ctr,table.nusa-sens-tbl th.s-ctr,table.nusa-sens-tbl td.s-ctr{text-align:center;}"
    ".nusa-sens-mname{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-weight:600;color:#0F2C40;font-size:var(--fs-sm);line-height:1.2rem;}"
    ".nusa-sens-munit{font-size:var(--fs-sm);color:#64748B;line-height:1.05rem;}"
    ".nusa-sens-val-row{display:inline-flex;align-items:center;justify-content:flex-end;gap:4px;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap;}"
    ".nusa-sens-ref{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:500;color:#4E6778;font-variant-numeric:tabular-nums;white-space:nowrap;}"
    ".nusa-sens-bar{position:relative;height:5px;background:#E6F0F3;border-radius:999px;margin-top:4px;overflow:visible;}"
    ".nusa-sens-bar-fill{position:absolute;top:0;height:5px;border-radius:999px;}"
    ".nusa-sens-bar-ref{position:absolute;top:-2px;width:2px;height:9px;background:#64748B;border-radius:2px;transform:translateX(-50%);z-index:2;}"
    ".nusa-sens-bar-tgt{position:absolute;top:-2px;width:2px;height:9px;background:#0F2C40;border-radius:2px;transform:translateX(-50%);z-index:2;}"
    ".nusa-sens-bar-zero{position:absolute;left:50%;top:-2px;width:1.5px;height:9px;background:#94A3B8;transform:translateX(-50%);z-index:2;}"
    ".nusa-sens-dpill{display:inline-flex;align-items:center;justify-content:center;padding:2px 8px;border-radius:999px;font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:600;line-height:1.1rem;white-space:nowrap;font-variant-numeric:tabular-nums;}"
    ".nusa-sens-dpill-good{background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;}"
    ".nusa-sens-dpill-bad{background:#FEF2F2;color:#B91C1C;border:1px solid #FECACA;}"
    ".nusa-sens-dpill-flat{background:#F1F5F9;color:#64748B;border:1px solid #E2E8F0;}"
    ".nusa-sens-legend{display:flex;flex-wrap:wrap;align-items:center;gap:14px;padding:7px 10px;background:#F8FBFC;border-top:1px solid #EEF5F7;font-size:var(--fs-sm);color:#4E6778;}"
    ".nusa-sl-helper{font-size:var(--fs-sm);color:#4E6778;margin:-4px 0 12px 0;line-height:1.25rem;}"
    ".nusa-sl-head{display:flex;justify-content:space-between;align-items:flex-start;gap:6px;margin-bottom:8px;}"
    ".nusa-sl-name{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;color:#0F2C40;line-height:1.25rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}"
    ".nusa-sl-tags{display:inline-flex;align-items:center;gap:4px;flex-shrink:0;}"
    ".nusa-sl-tag-act{display:inline-flex;align-items:center;padding:1px 7px;border-radius:999px;font-size:var(--fs-sm);font-weight:700;background:#E0F5F5;color:#0F5266;border:1px solid #99DCE0;line-height:1.1rem;}"
    ".nusa-sl-tag-src{font-size:var(--fs-sm);color:#64748B;font-weight:500;line-height:1.1rem;}"
    ".nusa-sl-chips{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:10px;min-height:48px;align-content:flex-start;}"
    ".nusa-sl-chip{display:inline-flex;align-items:center;padding:2px 7px;border-radius:6px;font-size:var(--fs-sm);font-weight:500;line-height:1.1rem;background:#F4F8FA;color:#334E60;border:1px solid #DCE7EC;white-space:nowrap;font-variant-numeric:tabular-nums;}"
    ".nusa-sl-chip-teal{background:#ECF7F8;color:#0F5266;border:1px solid #B7E1E4;font-weight:600;}"
    ".nusa-sl-chip-amber{background:#FFF6DB;color:#B88B28;border:1px solid #FBE8AD;font-weight:600;}"
    "</style>"
)

_SVG_CHECK_WHITE = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
    'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
    '<polyline points="20 6 9 17 4 12"/></svg>'
)
_SVG_X_WHITE = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
    'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
    '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>'
)
_SVG_MINI_CHECK = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#047857" '
    'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<polyline points="20 6 9 17 4 12"/></svg>'
)
_SVG_MINI_ALERT = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="#DC2626" style="flex-shrink:0;">'
    '<circle cx="12" cy="12" r="9"/><path d="M12 7v6" stroke="#FFFFFF" stroke-width="2.4" stroke-linecap="round"/>'
    '<circle cx="12" cy="16.5" r="1.2" fill="#FFFFFF"/></svg>'
)
_SVG_WIN_CIRCLE = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#047857" '
    'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>'
)

_KPI_DOT_SPEC = (
    ("KPI_1_cost_per_teu", "KPI 1", "Biaya/TEU"),
    ("KPI_2_annual_cost", "KPI 2", "Biaya/thn"),
    ("KPI_3_total_slot_util", "KPI 3", "Util Total"),
    ("KPI_4_return_slot_util", "KPI 4", "Util Balik"),
    ("KPI_5_demand_fulfillment", "KPI 5", "Pemenuhan"),
    ("KPI_6_co2_emissions", "KPI 6", "Emisi CO₂"),
    ("KPI_7_emission_intensity", "KPI 7", "Intensitas"),
    ("KPI_8_compliance", "KPI 8", "Kepatuhan"),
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


def _extract_effective_scenario_params(sc_item: SavedScenarioRecord, ds) -> tuple[int, float, int, float]:
    """Return effective (demand_pct, fuel_price, return_pct, transit_days) folding casebook scenario_name cleanly."""
    sm = ds.scenario_multipliers
    base_dem = sm.low if sc_item.scenario_name == "low" else (sm.peak if sc_item.scenario_name == "peak" else 1.0)
    base_ret = sm.return_plus_50 if sc_item.scenario_name == "return_plus_50" else 1.0
    eff_dem = int(round(100.0 * base_dem * (sc_item.demand_multiplier if sc_item.demand_multiplier is not None else 1.0)))
    eff_ret = int(round(100.0 * base_ret * (sc_item.return_cargo_multiplier if sc_item.return_cargo_multiplier is not None else 1.0)))
    eff_fuel = float(
        sc_item.fuel_price_idr_m_per_ton
        if sc_item.fuel_price_idr_m_per_ton is not None
        else ds.params.fuel_price_idr_m_per_ton
    )
    eff_tr = float(
        sc_item.max_one_way_transit_days
        if sc_item.max_one_way_transit_days is not None
        else ds.kpi_targets.max_one_way_transit_days
    )
    return eff_dem, eff_fuel, eff_ret, eff_tr


def _fmt_compact_dec(val: float, max_dec: int = 1) -> str:
    """Format cleanly without trailing .0 when integer (Indonesian comma decimal)."""
    if abs(val - round(val)) < 1e-6:
        return fmt_id_num(val, 0)
    return fmt_id_num(val, max_dec)


def _render_slider_baseline_rail(
    cur_val: float,
    default_val: float,
    min_val: float,
    max_val: float,
    default_label: str,
    delta_label: str,
    is_adverse: bool = False,
) -> str:
    """Render a crisp single-line HTML baseline marker rail with exact proportional tick pin and live delta pill."""
    span = max(max_val - min_val, 1e-9)
    def_pct = max(0.0, min(100.0, (default_val - min_val) / span * 100.0))
    cur_pct = max(0.0, min(100.0, (cur_val - min_val) / span * 100.0))
    is_default = abs(cur_val - default_val) < 1e-6

    shift_html = ""
    if not is_default:
        left_p = min(def_pct, cur_pct)
        width_p = max(abs(cur_pct - def_pct), 0.8)
        col = "#B88B28" if is_adverse else "#22738C"
        shift_html = (
            f'<div class="nusa-base-span" style="left:{left_p:.2f}%;width:{width_p:.2f}%;background:{col};"></div>'
            f'<div class="nusa-base-cur" style="left:{cur_pct:.2f}%;background:{col};box-shadow:0 0 0 1px {col};"></div>'
        )
        badge_cls = "nusa-base-delta nusa-base-delta-warn" if is_adverse else "nusa-base-delta nusa-base-delta-info"
        right_html = f'<span class="{badge_cls}">{_html_escape(delta_label)} dari default</span>'
    else:
        right_html = '<span class="nusa-base-same">Sesuai default</span>'

    return (
        f'<div class="nusa-base-rail">'
        f'<div class="nusa-base-track">'
        f'<div class="nusa-base-line"></div>'
        f'{shift_html}'
        f'<div class="nusa-base-pin" style="left:{def_pct:.2f}%;" title="Default: {_html_escape(default_label)}"></div>'
        f'</div>'
        f'<div class="nusa-base-meta">'
        f'<span class="nusa-base-def"><span class="nusa-base-pin-ico"></span>Default: <b>{_html_escape(default_label)}</b></span>'
        f'{right_html}'
        f'</div>'
        f'</div>'
    )


def _summarize_ops_failure_id(ev) -> str:
    """Return concise Bahasa Indonesia operational violation summary."""
    reasons: list[str] = []
    if ev.transit_time_violations:
        r_str = ", ".join(ev.transit_time_violations[:2])
        reasons.append(f"Transit {r_str} terlewati")
    if ev.port_call_violations:
        reasons.append("Frekuensi pelabuhan kurang")
    if any(not lu.capacity_compliant for lu in ev.leg_utilizations):
        reasons.append("Kapasitas kapal terlampaui")
    if any(not pp.transship_compliant for pp in ev.port_performance.values()):
        reasons.append("Kapasitas yard hub penuh")
    if any(not pp.fulfillment_compliant for pp in ev.port_performance.values()):
        reasons.append("Pemenuhan pelabuhan di bawah minimum")
    if any(fb.chartered > fb.max_charter for fb in ev.fleet.by_type.values()):
        reasons.append("Batas sewa kapal terlewati")
    if not reasons:
        reasons.append("Ada pelanggaran batas operasi")
    return " · ".join(reasons[:2])


def _render_status_card(
    title: str,
    ok: bool,
    headline: str,
    foot_html: str,
    headline_html: str | None = None,
) -> str:
    """Render an unmistakable pass/fail status card (soft tinted surface, uniform border, SVG badge)."""
    card_cls = "nusa-card nusa-st-card nusa-st-pass" if ok else "nusa-card nusa-st-card nusa-st-fail"
    ico_cls = "nusa-st-ico nusa-st-ico-pass" if ok else "nusa-st-ico nusa-st-ico-fail"
    ico_svg = _SVG_CHECK_WHITE if ok else _SVG_X_WHITE
    val_col = "#047857" if ok else "#B91C1C"
    hl_content = headline_html if headline_html is not None else _html_escape(headline)
    return (
        f'<div class="{card_cls}">'
        f'<div>'
        f'<div class="nusa-st-top">'
        f'<span class="nusa-st-lbl">{_html_escape(title)}</span>'
        f'<span class="{ico_cls}">{ico_svg}</span>'
        f'</div>'
        f'<div class="nusa-st-val" style="color:{val_col};">{hl_content}</div>'
        f'</div>'
        f'<div class="nusa-st-foot">{foot_html}</div>'
        f'</div>'
    )


def _build_before_after_table_html(ref_ev, fe, re, t) -> str:
    """Build single-line visual HTML/CSS Sebelum vs sesudah comparison matrix."""
    has_re = re is not None
    if has_re:
        colgroup = (
            '<colgroup>'
            '<col style="width:23%;">'
            '<col style="width:12%;">'
            '<col style="width:15%;">'
            '<col style="width:17%;">'
            '<col style="width:17%;">'
            '<col style="width:16%;">'
            '</colgroup>'
        )
        thead = (
            '<thead><tr>'
            '<th>Metrik</th>'
            '<th class="s-ctr">Target</th>'
            '<th class="s-num">Sebelum (#1)</th>'
            '<th class="s-num">Fixed Config</th>'
            '<th class="s-num">Re-opt</th>'
            '<th class="s-ctr">Perubahan</th>'
            '</tr></thead>'
        )
    else:
        colgroup = (
            '<colgroup>'
            '<col style="width:26%;">'
            '<col style="width:14%;">'
            '<col style="width:17%;">'
            '<col style="width:25%;">'
            '<col style="width:18%;">'
            '</colgroup>'
        )
        thead = (
            '<thead><tr>'
            '<th>Metrik</th>'
            '<th class="s-ctr">Target</th>'
            '<th class="s-num">Sebelum (#1)</th>'
            '<th class="s-num">Fixed Config</th>'
            '<th class="s-ctr">Perubahan</th>'
            '</tr></thead>'
        )

    # (name, unit, tgt_str, tgt_val, v_b, v_f, v_r, dec, better, kpi_key, mode)
    rows_spec = [
        ("Cost per TEU", "Rp jt / TEU", f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}", t.max_cost_per_teu_idr_m, ref_ev.cost_per_teu_idr_m, fe.cost_per_teu_idr_m, re.cost_per_teu_idr_m if has_re else None, 3, "min", "KPI_1_cost_per_teu", "pos"),
        ("Biaya operasi", "Rp M / thn", f"≤ {fmt_id_num(t.max_annual_cost_idr_m / 1000.0, 0)}", t.max_annual_cost_idr_m / 1000.0, ref_ev.annual_total_cost_idr_m / 1000.0, fe.annual_total_cost_idr_m / 1000.0, re.annual_total_cost_idr_m / 1000.0 if has_re else None, 2, "min", "KPI_2_annual_cost", "pos"),
        ("Pendapatan", "Rp M / thn", "—", None, ref_ev.annual_revenue_idr_m / 1000.0, fe.annual_revenue_idr_m / 1000.0, re.annual_revenue_idr_m / 1000.0 if has_re else None, 2, "max", None, "pos"),
        ("Kontribusi", "Rp M / thn", "≥ 0", 0.0, ref_ev.annual_contribution_idr_m / 1000.0, fe.annual_contribution_idr_m / 1000.0, re.annual_contribution_idr_m / 1000.0 if has_re else None, 2, "max", "_profit", "signed"),
        ("TEU terangkut", "TEU / mgg", "—", None, ref_ev.weekly_shipped_teu, fe.weekly_shipped_teu, re.weekly_shipped_teu if has_re else None, 0, "max", None, "pos"),
        ("Pemenuhan", "% permintaan", f"≥ {100.0 * t.min_total_demand_fulfillment:.0f}%", 100.0 * t.min_total_demand_fulfillment, ref_ev.total_demand_fulfillment_pct, fe.total_demand_fulfillment_pct, re.total_demand_fulfillment_pct if has_re else None, 1, "max", "KPI_5_demand_fulfillment", "pct"),
        ("Slot util total", "% kapasitas", f"≥ {100.0 * t.min_total_slot_util:.0f}%", 100.0 * t.min_total_slot_util, ref_ev.total_slot_util_pct, fe.total_slot_util_pct, re.total_slot_util_pct if has_re else None, 1, "max", "KPI_3_total_slot_util", "pct"),
        ("Slot util balik", "% arah balik", f"≥ {100.0 * t.min_return_slot_util:.0f}%", 100.0 * t.min_return_slot_util, ref_ev.return_slot_util_pct, fe.return_slot_util_pct, re.return_slot_util_pct if has_re else None, 1, "max", "KPI_4_return_slot_util", "pct"),
        ("Emisi CO₂", "ton / thn", f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}", t.max_annual_co2_ton, ref_ev.annual_co2_ton, fe.annual_co2_ton, re.annual_co2_ton if has_re else None, 0, "min", "KPI_6_co2_emissions", "pos"),
    ]

    def _is_ok(ev_obj, val: float, kpi_key: str | None) -> bool | None:
        if kpi_key is None:
            return None
        if kpi_key == "_profit":
            return val >= -1e-6
        return bool(ev_obj.kpi_pass.get(kpi_key, True))

    def _render_val_cell(ev_obj, val: float, ref_val: float, tgt_val: float | None, scale_max: float, dec: int, kpi_key: str | None, mode: str) -> str:
        ok_flag = _is_ok(ev_obj, val, kpi_key)
        if mode == "signed":
            val_txt = fmt_id_num(val, dec, signed=True)
            txt_col = "#047857" if val >= -1e-6 else "#B91C1C"
        else:
            val_txt = f"{fmt_id_num(val, dec)}%" if mode == "pct" else fmt_id_num(val, dec)
            txt_col = "#B91C1C" if ok_flag is False else "#0F2C40"

        icon_html = ""
        if ok_flag is True:
            icon_html = _SVG_MINI_CHECK
        elif ok_flag is False:
            icon_html = _SVG_MINI_ALERT

        if mode == "signed":
            abs_max = max(scale_max, 5.0)
            bar_w = min(48.0, abs(val) / abs_max * 48.0)
            bar_left = 50.0 if val >= 0 else (50.0 - bar_w)
            bar_col = "#059669" if val >= -1e-6 else "#DC2626"
            ref_pos = max(4.0, min(96.0, 50.0 + (ref_val / abs_max) * 48.0))
            bar_html = (
                f'<div class="nusa-sens-bar">'
                f'<div class="nusa-sens-bar-fill" style="left:{bar_left:.1f}%;width:{max(bar_w, 2.0):.1f}%;background:{bar_col};"></div>'
                f'<div class="nusa-sens-bar-zero"></div>'
                f'<div class="nusa-sens-bar-ref" style="left:{ref_pos:.1f}%;" title="Sebelum (#1): {fmt_id_num(ref_val, dec, signed=True)}"></div>'
                f'</div>'
            )
        else:
            denom = 100.0 if mode == "pct" else max(scale_max, 1e-6)
            fill_w = max(3.0, min(100.0, val / denom * 100.0))
            ref_pos = max(2.0, min(98.0, ref_val / denom * 100.0))
            bar_col = "#DC2626" if ok_flag is False else "#2FB8B7"
            tgt_tick = ""
            if tgt_val is not None and tgt_val > 0:
                t_pos = max(2.0, min(98.0, tgt_val / denom * 100.0))
                tgt_tick = f'<div class="nusa-sens-bar-tgt" style="left:{t_pos:.1f}%;" title="Target"></div>'
            bar_html = (
                f'<div class="nusa-sens-bar">'
                f'<div class="nusa-sens-bar-fill" style="left:0;width:{fill_w:.1f}%;background:{bar_col};"></div>'
                f'{tgt_tick}'
                f'<div class="nusa-sens-bar-ref" style="left:{ref_pos:.1f}%;" title="Sebelum (#1): {fmt_id_num(ref_val, dec)}"></div>'
                f'</div>'
            )

        return (
            f'<div class="nusa-sens-val-row" style="color:{txt_col};">{icon_html}<span>{val_txt}</span></div>'
            f'{bar_html}'
        )

    body_rows: list[str] = []
    for nm, unit, tgt_s, tgt_v, v_b, v_f, v_r, dec, better, kpi_key, mode in rows_spec:
        if mode == "signed":
            scale_max = max(abs(v_b), abs(v_f), abs(v_r) if v_r is not None else 0.0, 5.0) * 1.15
            ref_txt = fmt_id_num(v_b, dec, signed=True)
        else:
            scale_max = max(v_b, v_f, v_r if v_r is not None else 0.0, tgt_v if tgt_v is not None else 0.0, 1.0) * 1.12
            ref_txt = f"{fmt_id_num(v_b, dec)}%" if mode == "pct" else fmt_id_num(v_b, dec)

        fixed_cell = _render_val_cell(fe, v_f, v_b, tgt_v, scale_max, dec, kpi_key, mode)
        reopt_td = ""
        if has_re and v_r is not None:
            reopt_cell = _render_val_cell(re, v_r, v_b, tgt_v, scale_max, dec, kpi_key, mode)
            reopt_td = f'<td class="s-num">{reopt_cell}</td>'

        comp_v = v_r if (has_re and v_r is not None) else v_f
        dlt = comp_v - v_b
        eps = 0.5 * (10.0 ** (-dec))
        if abs(dlt) < eps:
            delta_pill = '<span class="nusa-sens-dpill nusa-sens-dpill-flat">Tetap</span>'
        else:
            improved = (dlt < 0.0) if better == "min" else (dlt > 0.0)
            p_cls = "nusa-sens-dpill nusa-sens-dpill-good" if improved else "nusa-sens-dpill nusa-sens-dpill-bad"
            d_txt = fmt_id_num(dlt, dec, signed=True)
            if mode == "pct":
                d_txt = f"{d_txt} pp"
            delta_pill = f'<span class="{p_cls}">{d_txt}</span>'

        body_rows.append(
            f'<tr>'
            f'<td><div class="nusa-sens-mname">{nm}</div><div class="nusa-sens-munit">{unit}</div></td>'
            f'<td class="s-ctr"><span style="color:#4E6778;font-variant-numeric:tabular-nums;white-space:nowrap;">{tgt_s}</span></td>'
            f'<td class="s-num"><span class="nusa-sens-ref">{ref_txt}</span></td>'
            f'<td class="s-num">{fixed_cell}</td>'
            f'{reopt_td}'
            f'<td class="s-ctr">{delta_pill}</td>'
            f'</tr>'
        )

    legend = (
        f'<div class="nusa-sens-legend">'
        f'<span style="display:inline-flex;align-items:center;gap:4px;">{_SVG_MINI_CHECK}Memenuhi target</span>'
        f'<span style="display:inline-flex;align-items:center;gap:4px;">{_SVG_MINI_ALERT}Melewati target</span>'
        f'<span style="display:inline-flex;align-items:center;gap:5px;"><span style="display:inline-block;width:2px;height:10px;background:#64748B;border-radius:2px;"></span>Posisi Sebelum (#1)</span>'
        f'<span style="display:inline-flex;align-items:center;gap:5px;"><span style="display:inline-block;width:2px;height:10px;background:#0F2C40;border-radius:2px;"></span>Batas Target</span>'
        f'</div>'
    )
    return (
        f'<div class="nusa-sens-tbl-wrap">'
        f'<table class="nusa-sens-tbl">{colgroup}{thead}<tbody>{"".join(body_rows)}</tbody></table>'
        f'{legend}'
        f'</div>'
    )


def _build_scenario_chips_html(sc_item: SavedScenarioRecord, ds) -> str:
    """Build clean Bahasa Indonesia visual parameter chips for a Scenario library card."""
    eff_dem, eff_fuel, eff_ret, eff_tr = _extract_effective_scenario_params(sc_item, ds)
    def_fuel = float(ds.params.fuel_price_idr_m_per_ton)
    def_tr = float(ds.kpi_targets.max_one_way_transit_days)

    chips: list[tuple[str, str]] = []
    # Demand chip
    if eff_dem > 100:
        chips.append((f"Demand {eff_dem}%", "nusa-sl-chip nusa-sl-chip-amber"))
    elif eff_dem < 100:
        chips.append((f"Demand {eff_dem}%", "nusa-sl-chip nusa-sl-chip-teal"))
    else:
        chips.append(("Demand 100%", "nusa-sl-chip"))

    # Fuel chip
    fuel_lbl = f"BBM Rp {_fmt_compact_dec(eff_fuel, 2)} jt"
    if eff_fuel > def_fuel + 1e-6:
        chips.append((fuel_lbl, "nusa-sl-chip nusa-sl-chip-amber"))
    elif eff_fuel < def_fuel - 1e-6:
        chips.append((fuel_lbl, "nusa-sl-chip nusa-sl-chip-teal"))
    else:
        chips.append((fuel_lbl, "nusa-sl-chip"))

    # Return cargo chip
    if eff_ret > 100:
        chips.append((f"Balik +{eff_ret - 100}%", "nusa-sl-chip nusa-sl-chip-teal"))
    elif eff_ret < 100:
        chips.append((f"Balik {eff_ret}%", "nusa-sl-chip nusa-sl-chip-amber"))
    else:
        chips.append(("Balik 100%", "nusa-sl-chip"))

    # Transit limit chip
    tr_lbl = f"Transit ≤ {_fmt_compact_dec(eff_tr, 1)} hr"
    if eff_tr < def_tr - 1e-6:
        chips.append((tr_lbl, "nusa-sl-chip nusa-sl-chip-amber"))
    elif eff_tr > def_tr + 1e-6:
        chips.append((tr_lbl, "nusa-sl-chip nusa-sl-chip-teal"))
    else:
        chips.append((tr_lbl, "nusa-sl-chip"))

    # Optional non-default advanced overrides
    if abs(float(sc_item.tariff_multiplier) - 1.0) > 1e-6:
        chips.append((f"Tarif {int(round(100.0 * sc_item.tariff_multiplier))}%", "nusa-sl-chip nusa-sl-chip-teal"))
    if (
        sc_item.max_slot_utilization_fraction is not None
        and abs(float(sc_item.max_slot_utilization_fraction) - float(ds.params.max_slot_utilization_fraction)) > 1e-6
    ):
        chips.append((f"Slot ≤ {int(round(100.0 * sc_item.max_slot_utilization_fraction))}%", "nusa-sl-chip nusa-sl-chip-amber"))

    return "".join(f'<span class="{cls}">{_html_escape(lbl)}</span>' for lbl, cls in chips)


def _build_batch_comparison_table_html(batch_outs: list, t, ds) -> str:
    """Build rich single-line HTML/CSS comparison table for Bandingkan beberapa skenario sekaligus."""
    colgroup = (
        '<colgroup>'
        '<col style="width:22%;">'
        '<col style="width:12%;">'
        '<col style="width:11%;">'
        '<col style="width:15%;">'
        '<col style="width:12%;">'
        '<col style="width:15%;">'
        '<col style="width:13%;">'
        '</colgroup>'
    )
    thead = (
        '<thead><tr>'
        '<th>Skenario</th>'
        '<th class="s-ctr">Operasional</th>'
        '<th class="s-ctr">KPI</th>'
        '<th class="s-num">Cost/TEU</th>'
        '<th class="s-num">Biaya / thn</th>'
        '<th class="s-num">Kontribusi</th>'
        '<th class="s-num">Emisi CO₂</th>'
        '</tr></thead>'
    )

    feasible_outs = [o for o in batch_outs if o.fixed_ops_feasible and o.fixed_kpi_compliant]
    pool_for_best = feasible_outs if feasible_outs else batch_outs
    best_cost = min(o.fixed_eval.cost_per_teu_idr_m for o in pool_for_best)
    max_cost_scale = max(max(o.fixed_eval.cost_per_teu_idr_m for o in batch_outs), t.max_cost_per_teu_idr_m) * 1.12
    max_ann_cost = max(max(o.fixed_eval.annual_total_cost_idr_m / 1000.0 for o in batch_outs), t.max_annual_cost_idr_m / 1000.0) * 1.12
    max_abs_con = max(max(abs(o.fixed_eval.annual_contribution_idr_m / 1000.0) for o in batch_outs), 10.0) * 1.15
    co2_tgt = max(float(t.max_annual_co2_ton), 1.0)
    max_co2_scale = max(max(o.fixed_eval.annual_co2_ton for o in batch_outs), co2_tgt) * 1.08

    rows_html: list[str] = []
    for o in batch_outs:
        ev = o.fixed_eval
        short_nm = o.scenario.name.replace("Official · ", "")
        eff_dem, eff_fuel, eff_ret, eff_tr = _extract_effective_scenario_params(o.scenario, ds)
        sub_hint = f"Dem {eff_dem}% · BBM {_fmt_compact_dec(eff_fuel, 1)} jt · Tr ≤{_fmt_compact_dec(eff_tr, 1)} hr"
        if eff_ret != 100:
            sub_hint = f"Dem {eff_dem}% · Balik {'+' if eff_ret > 100 else ''}{eff_ret - 100 if eff_ret > 100 else eff_ret}% · BBM {_fmt_compact_dec(eff_fuel, 1)} jt"

        ops_ok = bool(o.fixed_ops_feasible)
        ops_pill = (
            '<span class="nusa-sens-dpill nusa-sens-dpill-good">✓ Layak</span>'
            if ops_ok
            else '<span class="nusa-sens-dpill nusa-sens-dpill-bad">✕ Gagal</span>'
        )

        n_pass = sum(ev.kpi_pass.values())
        kpi_full_ok = bool(ev.all_kpis_pass and ops_ok)
        kpi_pill_cls = "nusa-sens-dpill nusa-sens-dpill-good" if kpi_full_ok else "nusa-sens-dpill nusa-sens-dpill-bad"
        kpi_bar_w = max(8.0, min(100.0, n_pass / 8.0 * 100.0))
        kpi_bar_col = "#059669" if kpi_full_ok else "#DC2626"
        kpi_cell = (
            f'<span class="{kpi_pill_cls}">{n_pass}/8</span>'
            f'<div class="nusa-sens-bar" style="max-width:68px;margin:4px auto 0 auto;">'
            f'<div class="nusa-sens-bar-fill" style="left:0;width:{kpi_bar_w:.1f}%;background:{kpi_bar_col};"></div>'
            f'</div>'
        )

        cost_v = ev.cost_per_teu_idr_m
        cost_ok = bool(ev.kpi_pass.get("KPI_1_cost_per_teu", cost_v <= t.max_cost_per_teu_idr_m))
        is_best_cost = abs(cost_v - best_cost) < 1e-5 and (o in pool_for_best)
        cost_w = max(4.0, min(100.0, cost_v / max_cost_scale * 100.0))
        cost_tgt_pos = max(4.0, min(96.0, t.max_cost_per_teu_idr_m / max_cost_scale * 100.0))
        cost_col = "#2FB8B7" if cost_ok else "#DC2626"
        cost_txt_col = "#047857" if is_best_cost else ("#0F2C40" if cost_ok else "#B91C1C")
        cost_ico = _SVG_WIN_CIRCLE if is_best_cost else ""
        cost_cell = (
            f'<div class="nusa-sens-val-row" style="color:{cost_txt_col};">{cost_ico}<span>Rp {fmt_id_num(cost_v, 2)} jt</span></div>'
            f'<div class="nusa-sens-bar" title="Target ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)} jt">'
            f'<div class="nusa-sens-bar-fill" style="left:0;width:{cost_w:.1f}%;background:{cost_col};"></div>'
            f'<div class="nusa-sens-bar-tgt" style="left:{cost_tgt_pos:.1f}%;"></div>'
            f'</div>'
        )

        ann_v = ev.annual_total_cost_idr_m / 1000.0
        ann_tgt = t.max_annual_cost_idr_m / 1000.0
        ann_ok = bool(ev.kpi_pass.get("KPI_2_annual_cost", ann_v <= ann_tgt))
        ann_w = max(4.0, min(100.0, ann_v / max_ann_cost * 100.0))
        ann_tpos = max(4.0, min(96.0, ann_tgt / max_ann_cost * 100.0))
        biaya_cell = (
            f'<div class="nusa-sens-val-row" style="color:{"#0F2C40" if ann_ok else "#B91C1C"};">Rp {fmt_id_num(ann_v, 1)} M</div>'
            f'<div class="nusa-sens-bar" title="Target ≤ {fmt_id_num(ann_tgt, 0)} M">'
            f'<div class="nusa-sens-bar-fill" style="left:0;width:{ann_w:.1f}%;background:{"#22738C" if ann_ok else "#DC2626"};"></div>'
            f'<div class="nusa-sens-bar-tgt" style="left:{ann_tpos:.1f}%;"></div>'
            f'</div>'
        )

        con_v = ev.annual_contribution_idr_m / 1000.0
        con_pos = con_v >= -1e-6
        con_col = "#047857" if con_pos else "#B91C1C"
        con_fill_col = "#059669" if con_pos else "#DC2626"
        con_w = min(48.0, abs(con_v) / max_abs_con * 48.0)
        con_left = 50.0 if con_pos else (50.0 - con_w)
        con_sign = "+" if con_pos else "-"
        contrib_cell = (
            f'<div class="nusa-sens-val-row" style="color:{con_col};">{con_sign}Rp {fmt_id_num(abs(con_v), 2)} M</div>'
            f'<div class="nusa-sens-bar">'
            f'<div class="nusa-sens-bar-fill" style="left:{con_left:.1f}%;width:{max(con_w, 2.0):.1f}%;background:{con_fill_col};"></div>'
            f'<div class="nusa-sens-bar-zero"></div>'
            f'</div>'
        )

        co2_v = ev.annual_co2_ton
        co2_ok = bool(ev.kpi_pass.get("KPI_6_co2_emissions", co2_v <= co2_tgt))
        co2_w = max(4.0, min(100.0, co2_v / max_co2_scale * 100.0))
        co2_tpos = max(4.0, min(96.0, co2_tgt / max_co2_scale * 100.0))
        co2_cell = (
            f'<div class="nusa-sens-val-row" style="color:{"#0F2C40" if co2_ok else "#B91C1C"};">{fmt_id_num(co2_v, 0)} t</div>'
            f'<div class="nusa-sens-bar" title="Target ≤ {fmt_id_num(co2_tgt, 0)} t">'
            f'<div class="nusa-sens-bar-fill" style="left:0;width:{co2_w:.1f}%;background:{"#2FB8B7" if co2_ok else "#DC2626"};"></div>'
            f'<div class="nusa-sens-bar-tgt" style="left:{co2_tpos:.1f}%;"></div>'
            f'</div>'
        )

        tr_cls = ' class="nusa-sens-best"' if is_best_cost else ""
        rows_html.append(
            f'<tr{tr_cls}>'
            f'<td><div class="nusa-sens-mname">{_html_escape(short_nm)}</div><div class="nusa-sens-munit">{_html_escape(sub_hint)}</div></td>'
            f'<td class="s-ctr">{ops_pill}</td>'
            f'<td class="s-ctr">{kpi_cell}</td>'
            f'<td class="s-num">{cost_cell}</td>'
            f'<td class="s-num">{biaya_cell}</td>'
            f'<td class="s-num">{contrib_cell}</td>'
            f'<td class="s-num">{co2_cell}</td>'
            f'</tr>'
        )

    legend = (
        f'<div class="nusa-sens-legend">'
        f'<span style="display:inline-flex;align-items:center;gap:4px;">{_SVG_WIN_CIRCLE}Cost/TEU terbaik</span>'
        f'<span style="display:inline-flex;align-items:center;gap:5px;"><span style="display:inline-block;width:2px;height:10px;background:#0F2C40;border-radius:2px;"></span>Batas target KPI (Cost ≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}, Biaya ≤ {fmt_id_num(t.max_annual_cost_idr_m / 1000.0, 0)} M, CO₂ ≤ {fmt_id_num(co2_tgt, 0)} t)</span>'
        f'</div>'
    )
    return (
        f'<div class="nusa-sens-tbl-wrap">'
        f'<table class="nusa-sens-tbl">{colgroup}{thead}<tbody>{"".join(rows_html)}</tbody></table>'
        f'{legend}'
        f'</div>'
    )


def render_scenarios() -> None:
    ds = get_dataset()
    evals = get_available_evaluations()
    fuel_mode = FuelRateMode(st.session_state.fuel_rate_mode)
    sc_lib = st.session_state.scenario_library

    st.markdown(_SENS_SCOPED_CSS, unsafe_allow_html=True)
    render_page_banner("Sensitivity Analysis", "", breadcrumb="Sensitivity Analysis")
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
        "1  What-If Lab",
        "2  4 Key Casebook Stress Tests",
    ])

    # =========================================================================
    # TAB 1: WHAT-IF LAB
    # =========================================================================
    with tabs[0]:
        all_sc = sc_lib.list_scenarios()
        sc_names = [s.name for s in all_sc]

        # Apply any pending scenario load (from Scenario library Muat or Reset) cleanly BEFORE widgets render
        pending_load = st.session_state.pop("_pending_load_scenario", None)
        if pending_load and pending_load in sc_names:
            st.session_state.loaded_scenario_name = pending_load
            st.session_state.sel_sens_top_template = pending_load
            st.session_state.scenario_lab_revision = int(st.session_state.get("scenario_lab_revision", 0)) + 1
            st.session_state.pop("inp_lab_save_name", None)

        cur_loaded = st.session_state.get("loaded_scenario_name", sc_names[0])
        if cur_loaded not in sc_names:
            cur_loaded = sc_names[0]
            st.session_state.loaded_scenario_name = cur_loaded
        if st.session_state.get("sel_sens_top_template") not in sc_names:
            st.session_state.sel_sens_top_template = cur_loaded
        loaded_sc = sc_lib.get(cur_loaded)
        lab_rev = int(st.session_state.get("scenario_lab_revision", 0))

        # Baseline reference defaults from active dataset
        def_dem_pct = 100
        def_fuel = float(ds.params.fuel_price_idr_m_per_ton)
        def_ret_pct = 100
        def_transit = float(ds.kpi_targets.max_one_way_transit_days)

        # Effective slider values for the currently loaded preset (folds casebook low/peak/return_plus_50 cleanly)
        init_dem, init_fuel, init_ret, init_tr = _extract_effective_scenario_params(loaded_sc, ds)
        init_dem = max(60, min(150, init_dem))
        init_fuel = max(6.0, min(24.0, init_fuel))
        init_ret = max(50, min(200, init_ret))
        init_tr = max(10.5, min(18.0, init_tr))

        left_ctrl, right_res = st.columns([1.0, 1.85])

        with left_ctrl:
            with st.container(border=True):
                st.markdown(render_card_header("Parameter skenario"), unsafe_allow_html=True)
                picked_tpl = st.selectbox(
                    "Muat dari library",
                    options=sc_names,
                    key="sel_sens_top_template",
                )
                if picked_tpl != st.session_state.get("loaded_scenario_name"):
                    st.session_state._pending_load_scenario = picked_tpl
                    st.rerun()

                analysis_mode = st.radio(
                    "Analysis Mode",
                    options=["Fixed Configuration", "Re-optimization"],
                    horizontal=True,
                    key="rad_sens_mode",
                    help="Fixed mengunci rute dan armada, hanya muatan yang dialokasi ulang. Re-optimization mengizinkan solver memilih rute, kapal, dan kecepatan baru.",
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

                lab_dem_pct = st.slider(
                    "Demand semua OD (%)",
                    min_value=60,
                    max_value=150,
                    value=init_dem,
                    step=5,
                    key=f"lab_dem_pct_{lab_rev}",
                )
                dem_d = lab_dem_pct - def_dem_pct
                st.markdown(
                    _render_slider_baseline_rail(
                        cur_val=float(lab_dem_pct),
                        default_val=float(def_dem_pct),
                        min_val=60.0,
                        max_val=150.0,
                        default_label=f"{def_dem_pct}%",
                        delta_label=f"{dem_d:+d}%",
                        is_adverse=(dem_d > 0),
                    ),
                    unsafe_allow_html=True,
                )

                lab_fuel = st.slider(
                    "Harga BBM (Rp jt/t)",
                    min_value=6.0,
                    max_value=24.0,
                    value=init_fuel,
                    step=0.25,
                    key=f"lab_fuel_p_{lab_rev}",
                )
                fuel_d = lab_fuel - def_fuel
                st.markdown(
                    _render_slider_baseline_rail(
                        cur_val=float(lab_fuel),
                        default_val=def_fuel,
                        min_val=6.0,
                        max_val=24.0,
                        default_label=f"Rp {fmt_id_num(def_fuel, 2)} jt",
                        delta_label=f"{'+' if fuel_d >= 0 else '-'}Rp {fmt_id_num(abs(fuel_d), 2)} jt",
                        is_adverse=(fuel_d > 0.0),
                    ),
                    unsafe_allow_html=True,
                )

                lab_ret_pct = st.slider(
                    "Muatan arah balik (%)",
                    min_value=50,
                    max_value=200,
                    value=init_ret,
                    step=10,
                    key=f"lab_ret_pct_{lab_rev}",
                )
                ret_d = lab_ret_pct - def_ret_pct
                st.markdown(
                    _render_slider_baseline_rail(
                        cur_val=float(lab_ret_pct),
                        default_val=float(def_ret_pct),
                        min_val=50.0,
                        max_val=200.0,
                        default_label=f"{def_ret_pct}%",
                        delta_label=f"{ret_d:+d}%",
                        is_adverse=(ret_d < 0),
                    ),
                    unsafe_allow_html=True,
                )

                lab_transit = st.slider(
                    "Batas transit (hari)",
                    min_value=10.5,
                    max_value=18.0,
                    value=init_tr,
                    step=0.5,
                    key=f"lab_tr_d_{lab_rev}",
                )
                tr_d = lab_transit - def_transit
                st.markdown(
                    _render_slider_baseline_rail(
                        cur_val=float(lab_transit),
                        default_val=def_transit,
                        min_val=10.5,
                        max_val=18.0,
                        default_label=f"{fmt_id_num(def_transit, 1)} hr",
                        delta_label=f"{fmt_id_num(tr_d, 1, signed=True)} hr",
                        is_adverse=(tr_d < 0.0),
                    ),
                    unsafe_allow_html=True,
                )

                with st.expander("Parameter lanjutan (tarif, hub, slot, CO₂)", expanded=False):
                    base_scen_opts = ["base", "low", "peak", "return_plus_50"]
                    lab_base_scen = st.selectbox(
                        "Basis demand casebook",
                        options=base_scen_opts,
                        index=0,
                        key=f"lab_base_sc_{lab_rev}",
                        help="Preset resmi sudah otomatis tercermin pada slider Demand dan Muatan arah balik di atas.",
                    )
                    lab_tariff_pct = st.slider(
                        "Tarif freight (%)",
                        min_value=70,
                        max_value=140,
                        value=int(round(100.0 * loaded_sc.tariff_multiplier)),
                        step=5,
                        key=f"lab_tar_pct_{lab_rev}",
                    )
                    lab_ts_sur = st.number_input(
                        "Surcharge transshipment (Rp jt/TEU)",
                        min_value=0.0,
                        max_value=10.0,
                        value=float(loaded_sc.transshipment_surcharge_idr_m if loaded_sc.transshipment_surcharge_idr_m is not None else ds.params.transshipment_surcharge_idr_m),
                        step=0.05,
                        format="%.2f",
                        key=f"lab_ts_sur_{lab_rev}",
                    )
                    lab_slot_pct = st.slider(
                        "Batas isi slot maks (%)",
                        min_value=60,
                        max_value=100,
                        value=int(round(100.0 * (loaded_sc.max_slot_utilization_fraction if loaded_sc.max_slot_utilization_fraction is not None else ds.params.max_slot_utilization_fraction))),
                        step=5,
                        key=f"lab_slot_cap_{lab_rev}",
                    )
                    lab_co2 = st.number_input(
                        "Faktor emisi CO₂ (t/t BBM)",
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
                            f"Kapasitas hub {tp} (TEU/mgg)",
                            min_value=0.0,
                            max_value=2000.0,
                            value=default_yl,
                            step=10.0,
                            key=f"lab_yard_{tp}_{lab_rev}",
                        )
                        if abs(yl_val - float(ds.ports[tp].transshipment_yard_limit or 0.0)) > 1e-6:
                            yard_overrides.append((tp, float(yl_val)))

                matches_loaded = (
                    lab_dem_pct == init_dem
                    and abs(lab_fuel - init_fuel) < 1e-6
                    and lab_ret_pct == init_ret
                    and abs(lab_transit - init_tr) < 1e-6
                    and lab_base_scen == "base"
                )
                custom_parts = [f"Demand {lab_dem_pct}%", f"BBM Rp {fmt_id_num(lab_fuel, 1)} jt"]
                if lab_ret_pct != def_ret_pct:
                    custom_parts.append(f"Balik {lab_ret_pct}%")
                if abs(lab_transit - def_transit) > 1e-6:
                    custom_parts.append(f"Transit {fmt_id_num(lab_transit, 1)} hr")
                suggested_save_name = ", ".join(custom_parts)
                default_draft_name = (
                    loaded_sc.name.replace("Official · ", "")
                    if matches_loaded
                    else suggested_save_name
                )
                draft_sc = SavedScenarioRecord(
                    name=default_draft_name,
                    description=f"Demand {lab_dem_pct}%, BBM Rp {fmt_id_num(lab_fuel, 2)} jt, balik {lab_ret_pct}%, transit {fmt_id_num(lab_transit, 1)} hr",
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
                    st.session_state._pending_load_scenario = "Official · Base Demand (100%)"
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
                        bump_anim_token("sens_whatif")

        with right_res:
            last_out = st.session_state.get("last_sensitivity_outcome")
            if last_out is None:
                with st.container(border=True):
                    st.markdown(render_card_header("Perbandingan sebelum vs sesudah", meta=f"{anchor_rec.config_id} ({_routes_to_str(ref_ev)})"), unsafe_allow_html=True)
                    st.markdown(
                        render_nusa_skeleton(
                            lines=4,
                            height_px=260,
                            note=f"Ubah parameter di kiri untuk menguji rencana {anchor_rec.config_id}, lalu jalankan Fixed Configuration atau Re-optimization.",
                        ),
                        unsafe_allow_html=True,
                    )
            else:
                fe = last_out.fixed_eval
                re = last_out.reopt_eval
                active_eval = re if re is not None else fe
                t = ds.kpi_targets

                # 3 Visual Pass/Fail Status Cards (uniform border, soft tinted surface, SVG icon + micro-indicators)
                st1, st2, st3 = st.columns(3)
                ops_ok = bool(active_eval.all_operational_constraints_pass)
                kpi_pass_count = sum(1 for k, _lbl, _nm in _KPI_DOT_SPEC if active_eval.kpi_pass.get(k, False))
                kpi_ok = bool(active_eval.all_kpis_pass and ops_ok)
                prof_ok = bool(active_eval.annual_contribution_idr_m >= -1e-6)

                n_ops_viol = len(active_eval.diagnostics.operational_violations)
                if ops_ok:
                    ops_foot = (
                        '<div class="nusa-st-pill-row"><span class="nusa-st-pill nusa-st-pill-pass nusa-count">0 pelanggaran</span></div>'
                        '<div class="nusa-st-sub">Kapasitas, hub &amp; transit aman</div>'
                    )
                else:
                    ops_reason = _summarize_ops_failure_id(active_eval)
                    ops_foot = (
                        f'<div class="nusa-st-pill-row"><span class="nusa-st-pill nusa-st-pill-fail nusa-count">{max(n_ops_viol, 1)} pelanggaran</span></div>'
                        f'<div class="nusa-st-sub" style="color:#991B1B;">{_html_escape(ops_reason)}</div>'
                    )
                st1.markdown(
                    _render_status_card(
                        title="Masih bisa beroperasi?",
                        ok=ops_ok,
                        headline="Layak beroperasi" if ops_ok else "Tidak layak",
                        foot_html=ops_foot,
                    ),
                    unsafe_allow_html=True,
                )

                dots_html = "".join(
                    f'<span class="nusa-st-dot {"nusa-st-dot-ok" if active_eval.kpi_pass.get(k, False) else "nusa-st-dot-bad"}" '
                    f'title="{lbl} ({nm}): {"Lolos" if active_eval.kpi_pass.get(k, False) else "Gagal"}"></span>'
                    for k, lbl, nm in _KPI_DOT_SPEC
                )
                failed_kpis = [lbl for k, lbl, _nm in _KPI_DOT_SPEC if not active_eval.kpi_pass.get(k, False)]
                if kpi_ok:
                    kpi_foot = (
                        f'<div class="nusa-st-pill-row"><span class="nusa-st-dots">{dots_html}</span></div>'
                        f'<div class="nusa-st-sub">Cost/TEU {fmt_id_num(active_eval.cost_per_teu_idr_m, 2)} (≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)})</div>'
                    )
                else:
                    n_fail = 8 - kpi_pass_count
                    fail_pill = f"{n_fail} KPI gagal" if n_fail > 0 else "Operasional gagal"
                    fail_list = f"Gagal: {', '.join(failed_kpis[:3])}" if failed_kpis else "Pelanggaran batas operasi"
                    kpi_foot = (
                        f'<div class="nusa-st-pill-row"><span class="nusa-st-dots">{dots_html}</span>'
                        f'<span class="nusa-st-pill nusa-st-pill-fail">{fail_pill}</span></div>'
                        f'<div class="nusa-st-sub" style="color:#991B1B;">{_html_escape(fail_list)}</div>'
                    )
                kpi_hl_html = (
                    'Lolos <span class="nusa-count">8/8</span> KPI'
                    if kpi_ok
                    else f'Gagal (<span class="nusa-count">{kpi_pass_count}/8</span> KPI)'
                )
                st2.markdown(
                    _render_status_card(
                        title="Lolos semua 8 KPI?",
                        ok=kpi_ok,
                        headline="Lolos 8/8 KPI" if kpi_ok else f"Gagal ({kpi_pass_count}/8 KPI)",
                        foot_html=kpi_foot,
                        headline_html=kpi_hl_html,
                    ),
                    unsafe_allow_html=True,
                )

                con_a = active_eval.annual_contribution_idr_m / 1000.0
                margin_pct = 100.0 * active_eval.annual_contribution_idr_m / max(active_eval.annual_revenue_idr_m, 1e-9)
                con_sign = "+" if con_a >= 0 else "-"
                if prof_ok:
                    prof_foot = (
                        f'<div class="nusa-st-pill-row"><span class="nusa-st-pill nusa-st-pill-pass nusa-count">{con_sign}Rp {fmt_id_num(abs(con_a), 2)} M/thn</span></div>'
                        f'<div class="nusa-st-sub">Surplus operasi · margin {fmt_id_num(margin_pct, 1)}%</div>'
                    )
                else:
                    prof_foot = (
                        f'<div class="nusa-st-pill-row"><span class="nusa-st-pill nusa-st-pill-fail nusa-count">{con_sign}Rp {fmt_id_num(abs(con_a), 2)} M/thn</span></div>'
                        f'<div class="nusa-st-sub" style="color:#991B1B;">Biaya melebihi pendapatan ({fmt_id_num(margin_pct, 1)}%)</div>'
                    )
                st3.markdown(
                    _render_status_card(
                        title="Masih untung?",
                        ok=prof_ok,
                        headline="Masih untung" if prof_ok else "Defisit / Rugi",
                        foot_html=prof_foot,
                    ),
                    unsafe_allow_html=True,
                )

                st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

                with st.container(border=True):
                    st.markdown(render_card_header("Sebelum vs sesudah", meta=last_out.scenario.name.replace("Official · ", "")), unsafe_allow_html=True)
                    st.markdown(_build_before_after_table_html(ref_ev, fe, re, t), unsafe_allow_html=True)

                    if re is not None and last_out.reopt_record is not None:
                        note_txt = (
                            f"Re-optimization mengubah rute menjadi **{_routes_to_str(re)}** agar optimal pada skenario ini."
                            if last_out.network_changed
                            else f"Re-optimization tetap memilih **{_routes_to_str(re)}** karena masih paling hemat."
                        )
                        st.info(note_txt)
                        pb1, pb2 = st.columns(2)
                        if pb1.button("Simpan adaptasi ke bookmark", width="stretch", key="btn_save_reopt_bk"):
                            save_configuration_record(last_out.reopt_record)
                            st.toast(f"{last_out.reopt_record.config_id} disimpan.")
                        if pb2.button("Jadikan rencana aktif", width="stretch", key="btn_pin_reopt_sel"):
                            select_configuration(last_out.reopt_record)
                            st.rerun()

                with st.container(border=True):
                    st.markdown(render_card_header("Cost per TEU", meta="Sebelum vs sesudah"), unsafe_allow_html=True)
                    st.plotly_chart(build_whatif_cost_bar_chart(ref_ev, fe, re, t.max_cost_per_teu_idr_m), width="stretch", config={"displayModeBar": False})

        # Scenario Library (Interactive Visual Cards)
        with st.container(border=True):
            sl1, sl2, sl3 = st.columns([1.8, 1.2, 0.9])
            sl1.markdown(render_card_header("Scenario library", meta=f"{len(all_sc)} skenario"), unsafe_allow_html=True)
            cur_param_sig = (lab_rev, lab_dem_pct, round(lab_fuel, 2), lab_ret_pct, round(lab_transit, 1))
            if st.session_state.get("_sens_save_name_sig") != cur_param_sig or "inp_lab_save_name" not in st.session_state:
                st.session_state["_sens_save_name_sig"] = cur_param_sig
                st.session_state["inp_lab_save_name"] = suggested_save_name
            save_name_in = sl2.text_input(
                "Nama skenario baru",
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

            st.markdown(
                '<div class="nusa-sl-helper">Pilih preset di bawah untuk langsung mengisi slider parameter, atau simpan skenario kustom kamu.</div>',
                unsafe_allow_html=True,
            )

            shown_sc = all_sc[:12]
            for row_start in range(0, len(shown_sc), 4):
                row_items = shown_sc[row_start : row_start + 4]
                row_cols = st.columns(4)
                for col_offset, sc_item in enumerate(row_items):
                    idx_s = row_start + col_offset
                    with row_cols[col_offset]:
                        with st.container(border=True):
                            short_nm = sc_item.name.replace("Official · ", "")
                            is_active = (sc_item.name == cur_loaded)
                            src_txt = "Resmi" if sc_item.is_official_preset else "Kustom"
                            tags_html = (
                                '<span class="nusa-sl-tag-act">Aktif</span>'
                                if is_active
                                else f'<span class="nusa-sl-tag-src">{src_txt}</span>'
                            )
                            chips_html = _build_scenario_chips_html(sc_item, ds)
                            st.markdown(
                                f'<div class="nusa-sl-head">'
                                f'<span class="nusa-sl-name" title="{_html_escape(short_nm)}">{_html_escape(short_nm)}</span>'
                                f'<span class="nusa-sl-tags">{tags_html}</span>'
                                f'</div>'
                                f'<div class="nusa-sl-chips">{chips_html}</div>',
                                unsafe_allow_html=True,
                            )
                            if st.button("Muat", key=f"btn_load_lib_sc_{idx_s}", width="stretch"):
                                st.session_state._pending_load_scenario = sc_item.name
                                st.rerun()

            with st.expander("Bandingkan beberapa skenario sekaligus", expanded=False):
                default_batch = [
                    n for n in (
                        "Official · Low Demand (85%)",
                        "Official · Base Demand (100%)",
                        "Official · Peak Demand (115%)",
                        "Official · Return Cargo (+50%)",
                    ) if n in sc_names
                ]
                cmp_sc_names = st.multiselect("Pilih skenario", options=sc_names, default=default_batch, key="ms_batch_compare_scenarios")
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
                    bump_anim_token("sens_batch")

                batch_outs = st.session_state.get("sensitivity_batch_outcomes", [])
                if batch_outs:
                    st.markdown(_build_batch_comparison_table_html(batch_outs, ds.kpi_targets, ds), unsafe_allow_html=True)

    # =========================================================================
    # TAB 2: 4 KEY CASEBOOK STRESS TESTS
    # =========================================================================
    with tabs[1]:
        with st.container(border=True):
            tb1, tb2, tb3, tb4 = st.columns([1.65, 0.95, 1.5, 1.0])
            tb1.markdown(
                render_card_header(f"Rencana diuji: {anchor_rec.config_id}", meta=_routes_to_str(ref_ev)),
                unsafe_allow_html=True,
            )

            if tb2.button("Jalankan 4 Tes", type="primary", width="stretch", key="btn_run_all_4_stress"):
                with st.spinner("Menjalankan 4 uji tekanan LNC 2027..."):
                    st.session_state.demand_scenario_report = run_demand_scenarios_analysis(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=45.0)
                    st.session_state.fuel_sensitivity_report = run_fuel_price_sensitivity(ds, ref_rcs, base_network_label=anchor_rec.config_id, fuel_prices=(9.0, 11.0, 12.5, 13.5, 14.0, 15.0, 16.5), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=30.0)
                    st.session_state.return_cargo_report = run_return_cargo_sensitivity(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                    st.session_state.transit_time_report = run_transit_time_sensitivity(ds, ref_rcs, transit_limits=(14.5, 13.0, 12.0, 11.0), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                    bump_anim_token("sens_stress_all")

            if tb3.button("6 Official Competition Presets", width="stretch", key="btn_run_6_presets"):
                presets = default_competition_scenarios()
                st.session_state.scenario_results = []
                with st.spinner("Menjalankan 6 preset resmi..."):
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
                    bump_anim_token("sens_6_presets")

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

        # 2x2 Bento Grid
        row_a1, row_a2 = st.columns(2)

        with row_a1:
            with st.container(border=True):
                c1h, c1b = st.columns([2.2, 1.0])
                c1h.markdown(render_card_header("1. Demand swing (85 / 100 / 115%)"), unsafe_allow_html=True)
                if c1b.button("Jalankan Tes 1", width="stretch", key="btn_st_dem"):
                    with st.spinner("Menjalankan uji demand..."):
                        st.session_state.demand_scenario_report = run_demand_scenarios_analysis(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=45.0)
                        bump_anim_token("sens_stress_1")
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
                    st.markdown(
                        render_nusa_skeleton(lines=3, height_px=112, note="Membandingkan Fixed vs Re-opt pada demand 85%, 100%, dan 115%."),
                        unsafe_allow_html=True,
                    )

        with row_a2:
            with st.container(border=True):
                c2h, c2b = st.columns([2.2, 1.0])
                c2h.markdown(render_card_header("2. Harga BBM break-even"), unsafe_allow_html=True)
                if c2b.button("Jalankan Tes 2", width="stretch", key="btn_st_fuel"):
                    with st.spinner("Menghitung break-even BBM..."):
                        st.session_state.fuel_sensitivity_report = run_fuel_price_sensitivity(ds, ref_rcs, base_network_label=anchor_rec.config_id, fuel_prices=(9.0, 11.0, 12.5, 13.5, 14.0, 15.0, 16.5), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=30.0)
                        bump_anim_token("sens_stress_2")
                fuel_rep = st.session_state.fuel_sensitivity_report
                if fuel_rep:
                    th = fuel_rep.thresholds
                    st.plotly_chart(build_fuel_sensitivity_chart(fuel_rep), width="stretch", config={"displayModeBar": False})
                    be_p = 100.0 * ref_ev.annual_contribution_idr_m / max(ref_ev.annual_fuel_cost_idr_m, 1e-9)
                    st.markdown(
                        render_nusa_stat_strip(
                            [
                                (
                                    "Impas hilang",
                                    f"+{fmt_id_num(max(0.0, be_p), 2)}%",
                                    f"Rp {fmt_id_num(th.base_fuel_price * (1 + max(0.0, be_p) / 100), 2)} jt/t",
                                    "",
                                ),
                                (
                                    "KPI biaya gagal",
                                    f"+{fmt_id_num(100 * (th.fixed_first_cost_breach_price - th.base_fuel_price) / th.base_fuel_price, 1)}%",
                                    f"Rp {fmt_id_num(th.fixed_first_cost_breach_price, 2)} jt/t",
                                    "",
                                ),
                                (
                                    "Batas 8 KPI",
                                    f"+{fmt_id_num(100 * (th.max_kpi_compliant_price_low - th.base_fuel_price) / th.base_fuel_price, 1)}%",
                                    f"Rp {fmt_id_num(th.max_kpi_compliant_price_low, 2)} jt/t",
                                    "",
                                ),
                            ]
                        ),
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        render_nusa_skeleton(lines=3, height_px=112, note="Menghitung titik impas, batas KPI biaya, dan ambang harga BBM."),
                        unsafe_allow_html=True,
                    )

        row_b1, row_b2 = st.columns(2)

        with row_b1:
            with st.container(border=True):
                c3h, c3b = st.columns([2.2, 1.0])
                c3h.markdown(render_card_header("3. Muatan arah balik +50%"), unsafe_allow_html=True)
                if c3b.button("Jalankan Tes 3", width="stretch", key="btn_st_ret"):
                    with st.spinner("Menguji muatan arah balik +50%..."):
                        st.session_state.return_cargo_report = run_return_cargo_sensitivity(ds, ref_rcs, fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                        bump_anim_token("sens_stress_3")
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
                    st.caption("Tambahan muatan balik mengisi slot kosong dan menaikkan kontribusi tanpa mengganti rute.")
                else:
                    st.markdown(
                        render_nusa_skeleton(lines=3, height_px=112, note="Mengukur dampak kenaikan muatan arah balik 1,5x terhadap utilisasi dan laba."),
                        unsafe_allow_html=True,
                    )

        with row_b2:
            with st.container(border=True):
                c4h, c4b = st.columns([2.2, 1.0])
                c4h.markdown(render_card_header("4. Batas transit 14,5 ke 11 hari"), unsafe_allow_html=True)
                if c4b.button("Jalankan Tes 4", width="stretch", key="btn_st_tr"):
                    with st.spinner("Menguji batas transit 14,5 ke 11 hari..."):
                        st.session_state.transit_time_report = run_transit_time_sensitivity(ds, ref_rcs, transit_limits=(14.5, 13.0, 12.0, 11.0), fuel_rate_mode=fuel_mode, mip_rel_gap=0.002, time_limit_sec=40.0)
                        bump_anim_token("sens_stress_4")
                tr_rep = st.session_state.transit_time_report
                if tr_rep:
                    st.plotly_chart(build_transit_sensitivity_chart(tr_rep), width="stretch", config={"displayModeBar": False})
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
                    st.markdown(
                        render_nusa_skeleton(lines=3, height_px=112, note="Menguji batas waktu transit minimum serta dampaknya ke biaya dan CO₂."),
                        unsafe_allow_html=True,
                    )

        if st.session_state.scenario_results:
            with st.container(border=True):
                st.markdown(render_card_header("Hasil 6 preset resmi kompetisi (Fixed Network)"), unsafe_allow_html=True)
                st.plotly_chart(build_scenario_chart(st.session_state.scenario_results), width="stretch", config={"displayModeBar": False})

        # Bottom Summary Banner
        st.markdown(
            '<div class="nusa-dark-banner" style="margin-top:8px;">'
            '<div class="banner-title" style="display:flex;align-items:center;gap:8px;">'
            '<span aria-hidden="true" style="display:inline-block;width:6px;height:6px;background:#E8BD55;border-radius:1px;transform:rotate(45deg);flex-shrink:0;"></span>'
            '<span>Ringkasan ketahanan jaringan</span></div>'
            '<div class="nusa-dark-subgrid-4">'
            '<div class="nusa-dark-subtile">'
            '<div class="lbl">Demand</div>'
            '<div style="font-size:12px;color:#DCECF2;margin-top:4px;line-height:1.4;">Saat demand turun ke 85%, 8/8 KPI tetap terpenuhi. Saat naik ke 115%, jaringan perlu dioptimasi ulang agar kapasitas cukup.</div>'
            '</div>'
            '<div class="nusa-dark-subtile">'
            '<div class="lbl">Harga BBM</div>'
            '<div style="font-size:12px;color:#DCECF2;margin-top:4px;line-height:1.4;">Margin operasi tipis sehingga impas sensitif terhadap BBM, namun target biaya per TEU tetap aman sampai kenaikan sekitar 22%.</div>'
            '</div>'
            '<div class="nusa-dark-subtile">'
            '<div class="lbl">Muatan balik</div>'
            '<div style="font-size:12px;color:#DCECF2;margin-top:4px;line-height:1.4;">Kenaikan +50% langsung mengisi slot kosong arah barat dan menaikkan laba tanpa perlu menambah atau mengubah rute.</div>'
            '</div>'
            '<div class="nusa-dark-subtile">'
            '<div class="lbl">Batas transit</div>'
            '<div style="font-size:12px;color:#DCECF2;margin-top:4px;line-height:1.4;">Masih bisa dicapai hingga 12 hari dengan menaikkan kecepatan R7. Di bawah 12 hari, kecepatan maksimum kapal tidak lagi mencukupi.</div>'
            '</div>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )
