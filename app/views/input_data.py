"""Input Data & Asumsi — Editor Dinamis & Referensi Resmi Casebook LNC 2027."""

from __future__ import annotations

import html
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pandas as pd
import streamlit as st

from app.components.charts import build_vessel_fuel_curve_chart
from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_card_header,
    render_nusa_stat_strip,
    render_page_banner,
    render_port_sequence_html,
    render_vessel_class_badge,
)
from app.state import (
    apply_active_dataset,
    get_active_dataset_hash,
    get_baseline_evaluation_status,
    get_dataset,
    get_reference_baseline_evaluation,
    get_reference_dataset,
    is_active_dataset_modified,
    reset_to_casebook_baseline,
)
from kpnb import (
    CASEBOOK_DATASET_NAME,
    DatasetValidationError,
    DemandScenarioMultipliers,
    FuelRateMode,
    KPNBDataset,
    KPITargets,
    apply_kpi_target_updates,
    diff_datasets,
    diff_kpi_targets,
    export_dataset_to_excel_bytes,
    import_dataset_from_excel_bytes,
)
from kpnb.data_loader import round_half_up_decimal
from kpnb.dataset_manager import recompute_vessel_speed_options

_INPUT_SCOPED_CSS = (
    "<style>"
    ".inp-pill{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;"
    "font-size:var(--fs-sm);font-weight:600;line-height:1.15rem;white-space:nowrap;border:1px solid transparent;}"
    ".inp-pill-edit{background:#ECF7F8;color:#0F5266;border-color:#BFE3E6;}"
    ".inp-pill-lock{background:#F4F7F9;color:#4E6778;border-color:#DCE7EC;}"
    ".inp-pill-mod{background:#FFF6DB;color:#B88B28;border-color:#FBE8AD;}"
    ".inp-pill-ok{background:#ECFDF5;color:#047857;border-color:#A7F3D0;}"
    ".inp-pill-ban{background:#FEF2F2;color:#B91C1C;border-color:#FECACA;}"
    ".inp-pill-hub{background:#0F2C40;color:#FFFFFF;border-color:#0F2C40;padding:1px 6px;border-radius:5px;font-weight:700;}"
    ".inp-pill-3tp{background:#FFF6DB;color:#B88B28;border-color:#FBE8AD;padding:1px 6px;border-radius:5px;font-weight:700;}"
    ".inp-pill-spoke{background:#EEF5F7;color:#334E60;border-color:#DCE7EC;padding:1px 6px;border-radius:5px;font-weight:600;}"
    ".inp-tag-sm{display:inline-block;padding:0 4px;border-radius:4px;font-size:var(--fs-sm);line-height:1.05rem;font-weight:700;margin-left:3px;vertical-align:middle;}"
    ".inp-tag-hub{background:#0F2C40;color:#FFFFFF;}"
    ".inp-tag-3tp{background:#FFF6DB;color:#B88B28;border:1px solid #FBE8AD;}"
    ".inp-def-hint{display:flex;justify-content:space-between;align-items:center;gap:6px;"
    "font-size:var(--fs-sm);color:#4E6778;margin:-6px 0 10px 0;line-height:1.1rem;}"
    ".inp-def-mod{color:#B88B28;font-weight:600;}"
    ".inp-card-subhead{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;"
    "margin:8px 0 8px 0;padding-top:10px;border-top:1px solid #EEF5F7;}"
    ".inp-card-subtitle{font-size:var(--fs-md);font-weight:700;color:#0F2C40;}"
    ".inp-meta-note{font-size:var(--fs-sm);color:#4E6778;line-height:1.2rem;}"
    ".inp-gov-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px;}"
    ".inp-gov-title{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-md);font-weight:700;color:#0F2C40;}"
    ".inp-stat-box{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:10px 12px;"
    "height:100%;min-height:80px;display:flex;flex-direction:column;justify-content:center;}"
    ".inp-stat-lbl{font-size:var(--fs-sm);font-weight:600;color:#4E6778;margin-bottom:2px;}"
    ".inp-stat-val{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-lg);font-weight:700;"
    "color:#0F2C40;line-height:1.45rem;font-variant-numeric:tabular-nums;white-space:nowrap;}"
    ".inp-stat-sub{font-size:var(--fs-sm);color:#4E6778;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}"
    ".inp-tbl-wrap{width:100%;overflow-x:auto;border:1px solid #DCE7EC;border-radius:10px;background:#FFFFFF;}"
    ".inp-tbl{width:100%;border-collapse:collapse;font-size:var(--fs-sm);font-variant-numeric:tabular-nums;}"
    ".inp-tbl th{background:#F4F7F9;color:#334E60;font-weight:700;text-align:left;padding:8px 10px;"
    "border-bottom:1px solid #DCE7EC;white-space:nowrap;}"
    ".inp-tbl th.num,.inp-tbl td.num{text-align:right;}"
    ".inp-tbl td{padding:7px 10px;border-bottom:1px solid #EEF5F7;color:#0F2C40;vertical-align:middle;}"
    ".inp-tbl tr:last-child td{border-bottom:none;}"
    ".inp-tbl tr:hover td{background:#F6FAFB;}"
    ".inp-tbl tr.inp-row-mod td{background:#FFFDF5;}"
    ".inp-hmap-wrap{width:100%;overflow-x:auto;border:1px solid #DCE7EC;border-radius:10px;background:#FFFFFF;}"
    ".inp-hmap{width:100%;border-collapse:collapse;font-size:var(--fs-sm);font-variant-numeric:tabular-nums;table-layout:fixed;}"
    ".inp-hmap th{background:#F4F7F9;color:#0F2C40;font-weight:700;padding:6px 4px;border-bottom:1px solid #DCE7EC;"
    "border-right:1px solid #EEF5F7;text-align:center;white-space:nowrap;}"
    ".inp-hmap th.row-hdr{text-align:left;padding:6px 8px;width:108px;}"
    ".inp-hmap th.tot-hdr{width:62px;background:#DCF1F3;color:#0F2C40;}"
    ".inp-hmap td{padding:6px 4px;border-bottom:1px solid #EEF5F7;border-right:1px solid #EEF5F7;text-align:center;}"
    ".inp-hmap td.row-hdr{background:#F4F7F9;text-align:left;padding:6px 8px;font-weight:700;color:#0F2C40;white-space:nowrap;}"
    ".inp-hmap td.diag{background:#F4F7F9;color:#7E9FB0;}"
    ".inp-hmap td.tot{background:#ECF7F8;color:#0F2C40;font-weight:700;}"
    ".inp-hmap tr:last-child td{border-bottom:none;}"
    ".inp-hmap td:last-child,.inp-hmap th:last-child{border-right:none;}"
    ".inp-bar-track{position:relative;width:100%;height:10px;border-radius:999px;background:#EEF5F7;overflow:visible;}"
    ".inp-bar-fill{height:100%;border-radius:999px;}"
    ".inp-bar-marker{position:absolute;top:-3px;width:2px;height:16px;background:#0F2C40;border-radius:1px;}"
    ".inp-stack-track{display:flex;width:100%;height:12px;border-radius:999px;background:#EEF5F7;overflow:hidden;gap:1px;}"
    ".inp-scen-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:8px 0 4px 0;}"
    ".inp-scen-item{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:9px 11px;}"
    ".inp-scen-top{display:flex;justify-content:space-between;align-items:baseline;gap:4px;margin-bottom:5px;}"
    ".inp-scen-lbl{font-size:var(--fs-sm);font-weight:600;color:#334E60;}"
    ".inp-scen-val{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-md);font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;}"
    ".inp-role-grid{display:grid;grid-template-columns:1.25fr 1.75fr;gap:12px;align-items:center;margin-bottom:12px;}"
    ".inp-role-pills{display:flex;flex-wrap:wrap;gap:6px;align-items:center;}"
    ".inp-yard-list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;}"
    ".inp-yard-item{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:8px;padding:7px 10px;}"
    ".inp-vhead{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;}"
    ".inp-vname{font-size:var(--fs-sm);color:#4E6778;font-weight:500;}"
    ".inp-eff-strip{display:flex;justify-content:space-between;align-items:center;gap:6px;padding:7px 10px;"
    "background:#F6FAFB;border:1px solid #DCE7EC;border-radius:8px;margin:4px 0 10px 0;font-size:var(--fs-sm);}"
    ".inp-formula-box{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:10px 12px;margin:8px 0 12px 0;"
    "font-size:var(--fs-sm);color:#334E60;line-height:1.5;}"
    ".inp-formula-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#0F2C40;font-weight:600;}"
    ".inp-rv-hdr{display:flex;align-items:center;padding:7px 8px;background:#F4F7F9;border:1px solid #DCE7EC;"
    "border-radius:8px;font-size:var(--fs-sm);font-weight:700;color:#334E60;margin-bottom:4px;}"
    ".inp-rv-line{border-bottom:1px solid #EEF5F7;margin:2px 0 6px 0;}"
    ".inp-route-pill{display:inline-flex;align-items:center;gap:5px;font-family:'Plus Jakarta Sans','Inter',sans-serif;"
    "font-weight:700;font-size:var(--fs-sm);color:#0F2C40;background:#EEF5F7;border:1px solid #DCE7EC;"
    "border-radius:6px;padding:2px 7px;}"
    ".inp-route-dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex-shrink:0;}"
    ".inp-kpi-top{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;}"
    ".inp-kpi-id{display:inline-flex;align-items:center;padding:2px 8px;border-radius:6px;background:#0F2C40;color:#FFFFFF;"
    "font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-sm);font-weight:700;white-space:nowrap;}"
    ".inp-kpi-dir{font-size:var(--fs-sm);font-weight:600;color:#22738C;background:#ECF7F8;border:1px solid #BFE3E6;"
    "border-radius:6px;padding:1px 7px;white-space:nowrap;}"
    ".inp-kpi-title{font-family:'Plus Jakarta Sans','Inter',sans-serif;font-size:var(--fs-md);font-weight:700;color:#0F2C40;}"
    ".inp-kpi-meta{display:flex;justify-content:space-between;align-items:baseline;font-size:var(--fs-sm);color:#4E6778;margin:4px 0 6px 0;}"
    ".inp-ro-banner{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;"
    "background:#F4F7F9;border:1px solid #DCE7EC;border-radius:10px;padding:10px 14px;margin-bottom:12px;}"
    ".inp-alert-sand{background:#FFF6DB;border:1px solid #FBE8AD;color:#0F2C40;border-radius:10px;padding:9px 12px;"
    "font-size:var(--fs-sm);margin-bottom:10px;}"
    ".inp-fgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-bottom:12px;}"
    ".inp-fitem{background:#F6FAFB;border:1px solid #DCE7EC;border-radius:8px;padding:8px 10px;font-size:var(--fs-sm);color:#334E60;line-height:1.4;}"
    "@media (max-width:1024px){.inp-scen-grid{grid-template-columns:repeat(2,minmax(0,1fr));}"
    ".inp-role-grid,.inp-fgrid{grid-template-columns:1fr;}}"
    "</style>"
)

_ROUTE_DOT_COLORS: dict[str, str] = {
    "R1": "#0F2C40",
    "R2": "#0F2C40",
    "R3": "#22738C",
    "R4": "#2FB8B7",
    "R5": "#1B5E75",
    "R6": "#52B7B8",
    "R7": "#22738C",
    "R8": "#3BC3C2",
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _pill_edit(label: str = "✎ Dapat diedit") -> str:
    return f'<span class="inp-pill inp-pill-edit">{_esc(label)}</span>'


def _pill_lock(label: str = "🔒 Referensi terkunci") -> str:
    return f'<span class="inp-pill inp-pill-lock">{_esc(label)}</span>'


def _pill_mod(label: str = "Diubah") -> str:
    return f'<span class="inp-pill inp-pill-mod">{_esc(label)}</span>'


def _pill_ok(label: str) -> str:
    return f'<span class="inp-pill inp-pill-ok">{_esc(label)}</span>'


def _pill_ban(label: str = "Dilarang") -> str:
    return f'<span class="inp-pill inp-pill-ban">{_esc(label)}</span>'


def _def_hint(default_text: str, is_modified: bool) -> str:
    pill = _pill_mod("Diubah") if is_modified else ""
    cls = "inp-def-mod" if is_modified else ""
    return f'<div class="inp-def-hint"><span class="{cls}">Default: {_esc(default_text)}</span>{pill}</div>'


def _port_hdr_label(ds: KPNBDataset, code: str, compact: bool = False) -> str:
    p = ds.ports[code]
    tags = ""
    if p.transshipment_allowed:
        tags += '<span class="inp-tag-sm inp-tag-hub">HUB</span>'
    if p.is_3tp:
        tags += '<span class="inp-tag-sm inp-tag-3tp">3TP</span>'
    if compact:
        return f"<div>{_esc(code)}</div>{tags}" if tags else _esc(code)
    return f"{_esc(code)}{tags}"


def _teal_heat_style(val: float, max_val: float) -> str:
    if max_val <= 0 or val <= 0:
        return "background:#F6FAFB;color:#7E9FB0;"
    ratio = max(0.0, min(1.0, val / max_val))
    if ratio < 0.16:
        return "background:#ECF7F8;color:#0F2C40;"
    if ratio < 0.34:
        return "background:#DCF1F3;color:#0F2C40;font-weight:600;"
    if ratio < 0.56:
        return "background:#83E7DE;color:#0F2C40;font-weight:600;"
    if ratio < 0.78:
        return "background:#2FB8B7;color:#0F2C40;font-weight:700;"
    if ratio < 0.90:
        return "background:#22738C;color:#FFFFFF;font-weight:700;"
    return "background:#0F2C40;color:#FFFFFF;font-weight:700;"


def _show_validation_error(exc: Exception) -> None:
    if isinstance(exc, DatasetValidationError):
        st.error("Validasi gagal, perubahan tidak diterapkan:")
        for err in exc.errors:
            st.markdown(f"- {err}")
    else:
        st.error(f"Perubahan tidak dapat diterapkan: {exc}")


def _sync_pending_drafts(rev: int) -> None:
    """Clear staged bulk-scale drafts whenever active dataset revision advances."""
    if st.session_state.get("_pending_demand_rev") != rev:
        st.session_state["_pending_demand_rev"] = rev
        st.session_state.pop("_pending_demand_map", None)
        st.session_state["_pending_demand_ver"] = 0
    if st.session_state.get("_pending_tariff_rev") != rev:
        st.session_state["_pending_tariff_rev"] = rev
        st.session_state.pop("_pending_tariff_map", None)
        st.session_state["_pending_tariff_ver"] = 0


def _clear_pending_demand(rev: int) -> None:
    st.session_state["_pending_demand_rev"] = rev
    st.session_state.pop("_pending_demand_map", None)
    st.session_state["_pending_demand_ver"] = int(st.session_state.get("_pending_demand_ver", 0)) + 1


def _clear_pending_tariff(rev: int) -> None:
    st.session_state["_pending_tariff_rev"] = rev
    st.session_state.pop("_pending_tariff_map", None)
    st.session_state["_pending_tariff_ver"] = int(st.session_state.get("_pending_tariff_ver", 0)) + 1


def _render_od_heatmap_html(ds: KPNBDataset, demand_map: dict[tuple[str, str], int]) -> str:
    ports = list(ds.port_order)
    vals = [int(demand_map.get((o, d), 0)) for o in ports for d in ports if o != d]
    max_q = max(vals) if vals else 0

    head_cells = ['<th class="row-hdr">Asal ↓ / Tujuan →</th>']
    for d in ports:
        head_cells.append(f"<th>{_port_hdr_label(ds, d, compact=True)}</th>")
    head_cells.append('<th class="tot-hdr">Total</th>')

    body_rows: list[str] = []
    for o in ports:
        row_sum = sum(int(demand_map.get((o, d), 0)) for d in ports if d != o)
        cells = [f'<td class="row-hdr">{_port_hdr_label(ds, o)}</td>']
        for d in ports:
            if o == d:
                cells.append('<td class="diag">—</td>')
            else:
                q = int(demand_map.get((o, d), 0))
                txt = str(q) if q > 0 else "·"
                cells.append(f'<td style="{_teal_heat_style(q, max_q)}" title="{_esc(o)} → {_esc(d)}: {q} TEU/mgg">{txt}</td>')
        cells.append(f'<td class="tot">{fmt_id_num(row_sum, 0)}</td>')
        body_rows.append(f'<tr>{"".join(cells)}</tr>')

    tot_cells = ['<td class="row-hdr" style="background:#DCF1F3;">Total</td>']
    grand_tot = 0
    for d in ports:
        col_sum = sum(int(demand_map.get((o, d), 0)) for o in ports if o != d)
        grand_tot += col_sum
        tot_cells.append(f'<td class="tot">{fmt_id_num(col_sum, 0)}</td>')
    tot_cells.append(f'<td class="tot" style="background:#0F2C40;color:#FFFFFF;">{fmt_id_num(grand_tot, 0)}</td>')
    body_rows.append(f'<tr>{"".join(tot_cells)}</tr>')

    return (
        f'<div class="inp-hmap-wrap"><table class="inp-hmap">'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'</table></div>'
    )


def _render_distance_heatmap_html(ds: KPNBDataset) -> str:
    ports = list(ds.port_order)
    vals = [int(ds.distance_nm.get((o, d), 0)) for o in ports for d in ports if o != d]
    max_d = max(vals) if vals else 0

    head_cells = ['<th class="row-hdr">Pelabuhan</th>']
    for d in ports:
        head_cells.append(f"<th>{_port_hdr_label(ds, d, compact=True)}</th>")

    body_rows: list[str] = []
    for o in ports:
        cells = [f'<td class="row-hdr">{_port_hdr_label(ds, o)}</td>']
        for d in ports:
            if o == d:
                cells.append('<td class="diag">0</td>')
            else:
                dist = int(ds.distance_nm.get((o, d), 0))
                cells.append(
                    f'<td style="{_teal_heat_style(dist, max_d)}" title="{_esc(o)} – {_esc(d)}: {fmt_id_num(dist, 0)} nm">'
                    f'{fmt_id_num(dist, 0)}</td>'
                )
        body_rows.append(f'<tr>{"".join(cells)}</tr>')

    return (
        f'<div class="inp-hmap-wrap"><table class="inp-hmap">'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'</table></div>'
    )


def _render_berth_matrix_html(ds: KPNBDataset) -> str:
    ports = list(ds.port_order)
    all_h = [float(v) for v in ds.port_handling_hours.values() if v is not None]
    max_h = max(all_h) if all_h else 1.0

    head_cells = ['<th class="row-hdr">Kelas</th>']
    for pcode in ports:
        head_cells.append(f"<th>{_port_hdr_label(ds, pcode, compact=True)}</th>")

    body_rows: list[str] = []
    for k in ("S", "M", "L"):
        cells = [f'<td class="row-hdr">{render_vessel_class_badge(k, "owned")}</td>']
        for pcode in ports:
            h = ds.port_handling_hours.get((k, pcode))
            if h is None:
                cells.append(f'<td style="background:#FEF2F2;">{_pill_ban("Dilarang")}</td>')
            else:
                pct = max(10.0, min(100.0, (float(h) / max_h) * 100.0))
                bar_col = "#0F2C40" if k == "L" else ("#22738C" if k == "M" else "#2FB8B7")
                cells.append(
                    f'<td><div style="font-weight:700;color:#0F2C40;margin-bottom:3px;">{fmt_id_num(float(h), 0)} j</div>'
                    f'<div class="inp-bar-track" style="height:6px;">'
                    f'<div class="inp-bar-fill" style="width:{pct:.1f}%;background:{bar_col};"></div>'
                    f'</div></td>'
                )
        body_rows.append(f'<tr>{"".join(cells)}</tr>')

    return (
        f'<div class="inp-hmap-wrap"><table class="inp-hmap">'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'</table></div>'
    )


def _render_dataset_governance_bar() -> None:
    """Top governance card: status, Golden Sand modified count, Reset, Save, Library CRUD, Excel I/O."""
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    lib = st.session_state.dataset_library
    ds_name = st.session_state.active_dataset_name
    ds_ver = st.session_state.active_dataset_version
    ds_hash = get_active_dataset_hash()
    modified = is_active_dataset_modified()
    changes = diff_datasets(ref_ds, ds) if modified else []

    tot_dem = sum(ds.demand_base.values())
    ref_dem = sum(ref_ds.demand_base.values())
    dem_mod = tot_dem != ref_dem
    fuel_mod = abs(ds.params.fuel_price_idr_m_per_ton - ref_ds.params.fuel_price_idr_m_per_ton) > 1e-6

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2.05, 1.0, 1.05, 1.3])
        with c1:
            if modified:
                badge = _pill_mod(f"{len(changes)} diubah")
                title = f"Custom: {_esc(ds_name)}"
                meta = f"v{ds_ver} · hash #{_esc(ds_hash[:8])} · Berbeda dari Casebook LNC 2027"
            else:
                badge = _pill_lock("🔒 Referensi resmi")
                title = "Casebook LNC 2027"
                meta = f"v{ds_ver} · hash #{_esc(ds_hash[:8])} · Data acuan aktif siap disimulasikan"
            st.markdown(
                f'<div style="padding:4px 0;">'
                f'<div class="inp-gov-head"><span class="inp-gov-title">{title}</span>{badge}</div>'
                f'<div class="inp-meta-note">{meta}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c2:
            val_col = "#B88B28" if dem_mod else "#0F2C40"
            sub_txt = f"Default {fmt_id_num(ref_dem, 0)} TEU" + (" · diubah" if dem_mod else "")
            st.markdown(
                f'<div class="inp-stat-box">'
                f'<div class="inp-stat-lbl">Demand mingguan</div>'
                f'<div class="inp-stat-val" style="color:{val_col};">{fmt_id_num(tot_dem, 0)} TEU</div>'
                f'<div class="inp-stat-sub">{_esc(sub_txt)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c3:
            val_col = "#B88B28" if fuel_mod else "#0F2C40"
            sub_txt = f"Default Rp {fmt_id_num(ref_ds.params.fuel_price_idr_m_per_ton, 1)} jt/t" + (" · diubah" if fuel_mod else "")
            st.markdown(
                f'<div class="inp-stat-box">'
                f'<div class="inp-stat-lbl">Harga BBM (HFO)</div>'
                f'<div class="inp-stat-val" style="color:{val_col};">Rp {fmt_id_num(ds.params.fuel_price_idr_m_per_ton, 2)} jt</div>'
                f'<div class="inp-stat-sub">{_esc(sub_txt)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c4:
            if st.button(
                "Reset ke Baseline",
                type="secondary",
                width="stretch",
                help="Kembalikan semua tabel, parameter, dan target KPI ke Casebook LNC 2027.",
                key="btn_reset_casebook_top",
            ):
                reset_to_casebook_baseline(clear_results=False)
                st.toast("Semua input dikembalikan ke Casebook LNC 2027.")
                st.rerun()

            xlsx_bytes = export_dataset_to_excel_bytes(
                ds=ds,
                name=ds_name,
                version=ds_ver,
                notes=st.session_state.active_dataset_notes,
            )
            safe_fname = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in ds_name).strip("_") or "kpnb_dataset"
            st.download_button(
                "Export Excel (.xlsx)",
                data=xlsx_bytes,
                file_name=f"{safe_fname}_v{ds_ver}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                help="Unduh seluruh input dataset dan target KPI dalam format Excel.",
            )

        p1, p2, p3 = st.columns(3)

        with p1.expander("Simpan dataset aktif", expanded=False):
            save_name = st.text_input(
                "Nama dataset",
                value="" if ds_name == CASEBOOK_DATASET_NAME else ds_name,
                placeholder="Mis. Skenario BBM Tinggi 2027",
                help="Simpan input aktif sebagai dataset kerja. Baseline resmi tidak bisa ditimpa.",
                key="inp_save_ds_name",
            )
            save_notes = st.text_input(
                "Catatan (opsional)",
                value=st.session_state.active_dataset_notes if modified else "",
                placeholder="Ringkasan asumsi...",
                key="inp_save_ds_notes",
            )
            if st.button("Save Dataset", type="primary", width="stretch", key="btn_save_current_ds"):
                try:
                    snap = lib.save_dataset(save_name, ds, notes=save_notes)
                    apply_active_dataset(
                        snap.dataset,
                        name=snap.name,
                        version=snap.version,
                        notes=snap.notes,
                        bump_version=False,
                    )
                    st.success(f"Dataset '{snap.name}' (v{snap.version}) disimpan.")
                    st.rerun()
                except Exception as exc:
                    _show_validation_error(exc)

        with p2.expander(f"Kelola dataset tersimpan ({len(lib.list_datasets())})", expanded=False):
            all_snaps = lib.list_datasets()
            snap_names = [s.name for s in all_snaps]
            selected_ds_name = st.selectbox(
                "Pilih dataset",
                options=snap_names,
                key="sel_manage_saved_ds",
            )
            sel_snap = lib.get(selected_ds_name)
            lock_note = " · Referensi resmi terkunci" if sel_snap.is_casebook_baseline else ""
            st.caption(f"v{sel_snap.version} · hash {sel_snap.dataset_hash}{lock_note}")
            if sel_snap.notes:
                st.caption(f"Catatan: {sel_snap.notes}")

            b_load, b_dup = st.columns(2)
            if b_load.button("Muat dataset", width="stretch", key="btn_load_saved_ds"):
                apply_active_dataset(
                    sel_snap.dataset,
                    name=sel_snap.name,
                    version=sel_snap.version,
                    notes=sel_snap.notes,
                    bump_version=False,
                )
                st.toast(f"Dataset '{sel_snap.name}' diaktifkan.")
                st.rerun()

            dup_name = st.text_input(
                "Nama baru (duplikat / ubah nama)",
                placeholder="Masukkan nama baru...",
                key="inp_dup_rename_ds_name",
            )
            if b_dup.button("Duplikat", width="stretch", key="btn_dup_saved_ds"):
                try:
                    new_snap = lib.duplicate_dataset(selected_ds_name, dup_name)
                    st.success(f"Diduplikasi menjadi '{new_snap.name}'.")
                    st.rerun()
                except Exception as exc:
                    _show_validation_error(exc)

            if not sel_snap.is_casebook_baseline:
                b_ren, b_del = st.columns(2)
                if b_ren.button("Ubah nama", width="stretch", key="btn_rename_saved_ds"):
                    try:
                        renamed = lib.rename_dataset(selected_ds_name, dup_name)
                        if st.session_state.active_dataset_name == selected_ds_name:
                            st.session_state.active_dataset_name = renamed.name
                        st.success(f"Nama diubah menjadi '{renamed.name}'.")
                        st.rerun()
                    except Exception as exc:
                        _show_validation_error(exc)

                confirm_del = st.checkbox(
                    f"Konfirmasi hapus permanen '{selected_ds_name}'",
                    value=False,
                    key=f"chk_confirm_delete_{selected_ds_name}",
                )
                if b_del.button(
                    "Hapus dataset",
                    width="stretch",
                    disabled=not confirm_del,
                    key="btn_delete_saved_ds",
                ):
                    try:
                        lib.delete_dataset(selected_ds_name)
                        if st.session_state.active_dataset_name == selected_ds_name:
                            st.session_state.active_dataset_name = "Working Dataset (Unsaved)"
                        st.success(f"'{selected_ds_name}' dihapus.")
                        st.rerun()
                    except Exception as exc:
                        _show_validation_error(exc)

        with p3.expander("Impor dari Excel (.xlsx)", expanded=False):
            uploaded = st.file_uploader(
                "Unggah file Excel dataset KPNB",
                type=["xlsx"],
                key="upload_dataset_xlsx",
                help="Gunakan template hasil Export Excel (.xlsx).",
            )
            import_save_chk = st.checkbox(
                "Simpan juga ke daftar dataset tersimpan",
                value=True,
                key="chk_import_save_lib",
            )
            if uploaded is not None and st.button("Validasi & Impor", type="primary", width="stretch", key="btn_import_xlsx"):
                try:
                    imp_ds, meta = import_dataset_from_excel_bytes(uploaded.getvalue(), ref_ds)
                    imp_name = meta["name"]
                    if imp_name.lower() == CASEBOOK_DATASET_NAME.lower():
                        imp_name = "Imported Casebook Copy"
                    ver = 1
                    if import_save_chk:
                        snap = lib.save_dataset(imp_name, imp_ds, notes=meta.get("notes", ""))
                        imp_name = snap.name
                        ver = snap.version
                    apply_active_dataset(
                        imp_ds,
                        name=imp_name,
                        version=ver,
                        notes=meta.get("notes", ""),
                        bump_version=False,
                    )
                    st.success(f"'{imp_name}' (v{ver}) berhasil diimpor dan diaktifkan.")
                    st.rerun()
                except Exception as exc:
                    _show_validation_error(exc)

        if changes:
            with st.expander(f"Lihat {len(changes)} perubahan dibanding Casebook LNC 2027", expanded=False):
                rows_html = []
                for ch in changes:
                    unit_s = _esc(ch.unit) if ch.unit else "—"
                    rows_html.append(
                        f'<tr class="inp-row-mod">'
                        f'<td><span class="inp-pill inp-pill-lock">{_esc(ch.category)}</span></td>'
                        f'<td style="font-weight:600;">{_esc(ch.parameter)}</td>'
                        f'<td class="num" style="color:#4E6778;">{_esc(ch.casebook_value)}</td>'
                        f'<td class="num"><span class="inp-pill inp-pill-mod">{_esc(ch.active_value)}</span></td>'
                        f'<td style="color:#4E6778;">{unit_s}</td>'
                        f'</tr>'
                    )
                tbl_html = (
                    '<div class="inp-tbl-wrap"><table class="inp-tbl">'
                    '<thead><tr><th>Kategori</th><th>Parameter</th><th class="num">Default Casebook</th>'
                    '<th class="num">Nilai Aktif</th><th>Satuan</th></tr></thead>'
                    f'<tbody>{"".join(rows_html)}</tbody></table></div>'
                )
                st.markdown(tbl_html, unsafe_allow_html=True)


def _render_tab_a_demand(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    dver = int(st.session_state.get("_pending_demand_ver", 0))
    pending_map: dict[tuple[str, str], int] | None = st.session_state.get("_pending_demand_map")
    base_map = dict(pending_map) if pending_map is not None else dict(ds.demand_base)
    has_draft = pending_map is not None and any(base_map.get(k, 0) != ds.demand_base.get(k, 0) for k in set(base_map) | set(ds.demand_base))

    # Card 1: Scenario Multipliers + live 4-scenario volume bar
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Pengali skenario permintaan",
                meta="Low · Base · Peak · Muatan balik",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        m_specs = [
            ("Low", "low", "inp_mult_low", ds.scenario_multipliers.low, ref_ds.scenario_multipliers.low),
            ("Base", "base", "inp_mult_base", ds.scenario_multipliers.base, ref_ds.scenario_multipliers.base),
            ("Peak", "peak", "inp_mult_peak", ds.scenario_multipliers.peak, ref_ds.scenario_multipliers.peak),
            ("Balik", "return_plus_50", "inp_mult_ret", ds.scenario_multipliers.return_plus_50, ref_ds.scenario_multipliers.return_plus_50),
        ]
        m_cols = st.columns(4)
        m_vals: dict[str, float] = {}
        for idx, (lbl, fld, key_pref, cur_v, def_v) in enumerate(m_specs):
            with m_cols[idx]:
                val = st.number_input(
                    f"Pengali {lbl}",
                    min_value=0.05,
                    max_value=5.0,
                    value=float(cur_v),
                    step=0.05,
                    format="%.2f",
                    key=f"{key_pref}_{rev}",
                )
                is_mod = abs(float(val) - float(def_v)) > 1e-6
                st.markdown(_def_hint(f"{fmt_id_num(def_v, 2)}x", is_mod), unsafe_allow_html=True)
                m_vals[fld] = float(val)

        preview_sm = DemandScenarioMultipliers(
            low=m_vals["low"],
            base=m_vals["base"],
            peak=m_vals["peak"],
            return_plus_50=m_vals["return_plus_50"],
        )
        tmp_ds = replace(ds, demand_base=base_map, scenario_multipliers=preview_sm)
        scen_bars = []
        scen_totals = {
            "low": int(sum(tmp_ds.get_scenario_demand("low").values())),
            "base": int(sum(tmp_ds.get_scenario_demand("base").values())),
            "peak": int(sum(tmp_ds.get_scenario_demand("peak").values())),
            "return_plus_50": int(sum(tmp_ds.get_scenario_demand("return_plus_50").values())),
        }
        ref_totals = {
            s: int(sum(ref_ds.get_scenario_demand(s).values()))
            for s in ("low", "base", "peak", "return_plus_50")
        }
        max_sc = max(list(scen_totals.values()) + list(ref_totals.values()) + [1])
        bar_meta = [
            ("low", "Low", "#83E7DE"),
            ("base", "Base", "#2FB8B7"),
            ("peak", "Peak", "#22738C"),
            ("return_plus_50", "Balik", "#0F2C40"),
        ]
        for sc_key, sc_lbl, sc_col in bar_meta:
            q_now = scen_totals[sc_key]
            q_ref = ref_totals[sc_key]
            w_pct = max(4.0, min(100.0, (q_now / max_sc) * 100.0))
            ref_pct = max(0.0, min(100.0, (q_ref / max_sc) * 100.0))
            fill_c = "#E8BD55" if q_now != q_ref else sc_col
            delta_s = f' <span class="inp-def-mod">({q_now - q_ref:+d})</span>' if q_now != q_ref else ""
            scen_bars.append(
                f'<div class="inp-scen-item">'
                f'<div class="inp-scen-top"><span class="inp-scen-lbl">{sc_lbl}</span>'
                f'<span class="inp-scen-val">{fmt_id_num(q_now, 0)} TEU</span></div>'
                f'<div class="inp-bar-track">'
                f'<div class="inp-bar-fill" style="width:{w_pct:.1f}%;background:{fill_c};"></div>'
                f'<div class="inp-bar-marker" style="left:calc({ref_pct:.1f}% - 1px);" title="Casebook {q_ref} TEU"></div>'
                f'</div>'
                f'<div class="inp-meta-note" style="margin-top:4px;">Casebook {fmt_id_num(q_ref, 0)} TEU/mgg{delta_s}</div>'
                f'</div>'
            )
        st.markdown(f'<div class="inp-scen-grid">{"".join(scen_bars)}</div>', unsafe_allow_html=True)

    # Card 2: 9x9 OD Flow Heatmap + Editor Permintaan
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Peta arus permintaan OD 9×9 (TEU/mgg)",
                meta=f"{len(ds.od_pairs)} pasangan OD aktif · Total {fmt_id_num(sum(base_map.values()), 0)} TEU/mgg",
                exception_html=_pill_lock("🔒 Ringkasan visual"),
            ),
            unsafe_allow_html=True,
        )
        st.markdown(_render_od_heatmap_html(ds, base_map), unsafe_allow_html=True)

        editor_badge = (_pill_mod("Draf belum diterapkan") + " " + _pill_edit()) if has_draft else _pill_edit()
        st.markdown(
            f'<div class="inp-card-subhead">'
            f'<span class="inp-card-subtitle">Editor Permintaan</span>'
            f'<span style="display:inline-flex;gap:6px;align-items:center;">{editor_badge}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

        tb_left, tb_b1, tb_b2, tb_b3 = st.columns([2.1, 0.72, 0.92, 0.72])
        with tb_left:
            edit_mode = st.radio(
                "Tampilan editor",
                options=["Matriks 9×9", "Tabel 40 Pasangan OD"],
                horizontal=True,
                label_visibility="collapsed",
                key=f"rad_demand_view_{rev}",
            )
        with tb_b1:
            if st.button("-10%", width="stretch", key=f"btn_dem_m10_{rev}_{dver}", help="Skalakan permintaan -10% (pratinjau sebelum Apply)."):
                scaled = {
                    k: int(round_half_up_decimal(Decimal(str(v)) * Decimal("0.9")))
                    for k, v in base_map.items()
                }
                st.session_state["_pending_demand_map"] = scaled
                st.session_state["_pending_demand_rev"] = rev
                st.session_state["_pending_demand_ver"] = dver + 1
                st.rerun()
        with tb_b2:
            if st.button("Default 100%", width="stretch", key=f"btn_dem_def_{rev}_{dver}", help="Kembalikan draf ke permintaan Casebook LNC 2027."):
                st.session_state["_pending_demand_map"] = dict(ref_ds.demand_base)
                st.session_state["_pending_demand_rev"] = rev
                st.session_state["_pending_demand_ver"] = dver + 1
                st.rerun()
        with tb_b3:
            if st.button("+10%", width="stretch", key=f"btn_dem_p10_{rev}_{dver}", help="Skalakan permintaan +10% (pratinjau sebelum Apply)."):
                scaled = {
                    k: int(round_half_up_decimal(Decimal(str(v)) * Decimal("1.1")))
                    for k, v in base_map.items()
                }
                st.session_state["_pending_demand_map"] = scaled
                st.session_state["_pending_demand_rev"] = rev
                st.session_state["_pending_demand_ver"] = dver + 1
                st.rerun()

        if edit_mode.startswith("Tabel"):
            c_orig, c_dest, c_dir, c_val, c_diff = "🔒 Asal", "🔒 Tujuan", "🔒 Arah", "✎ Permintaan (TEU/mgg)", "🔒 Selisih"
            od_rows = []
            for o, d in ds.od_pairs:
                def_q = int(ref_ds.demand_base.get((o, d), 0))
                cur_q = int(base_map.get((o, d), 0))
                od_rows.append(
                    {
                        c_orig: o,
                        c_dest: d,
                        c_dir: "Balik (Barat)" if ds.is_westbound_return_od(o, d) else "Pergi / Hub",
                        c_val: cur_q,
                        c_diff: cur_q - def_q,
                    }
                )
            edited_od = st.data_editor(
                pd.DataFrame(od_rows),
                width="stretch",
                hide_index=True,
                disabled=[c_orig, c_dest, c_dir, c_diff],
                column_config={
                    c_val: st.column_config.NumberColumn(c_val, min_value=0, max_value=10000, step=1, format="%d"),
                    c_diff: st.column_config.NumberColumn(c_diff, format="%+d"),
                },
                key=f"ed_od_table_{rev}_{dver}",
            )
            new_demand_map = dict(base_map)
            for _, r in edited_od.iterrows():
                new_demand_map[(str(r[c_orig]), str(r[c_dest]))] = int(round(float(r[c_val])))
        else:
            c_row = "🔒 Asal"
            col_map = {d: f"✎ {d}" for d in ds.port_order}
            mat_rows = []
            for o in ds.port_order:
                row: dict[str, Any] = {c_row: o}
                for d in ds.port_order:
                    row[col_map[d]] = int(base_map.get((o, d), 0))
                mat_rows.append(row)
            col_cfg = {
                col_map[d]: st.column_config.NumberColumn(col_map[d], min_value=0, max_value=10000, step=1, format="%d")
                for d in ds.port_order
            }
            edited_mat = st.data_editor(
                pd.DataFrame(mat_rows),
                width="stretch",
                hide_index=True,
                disabled=[c_row],
                column_config=col_cfg,
                key=f"ed_od_matrix_{rev}_{dver}",
            )
            new_demand_map = dict(ds.demand_base)
            for _, r in edited_mat.iterrows():
                o = str(r[c_row])
                for d in ds.port_order:
                    val = int(round(float(r[col_map[d]])))
                    if (o, d) in ds.demand_base or val > 0:
                        new_demand_map[(o, d)] = val

        tot_new = sum(new_demand_map.values())
        tot_ref = sum(ref_ds.demand_base.values())
        delta_txt = f" ({tot_new - tot_ref:+d} vs Casebook)" if tot_new != tot_ref else " (sesuai Casebook)"
        preview_ds = replace(ds, demand_base=new_demand_map, scenario_multipliers=preview_sm)

        a_left, a_right = st.columns([1.4, 2.0])
        with a_left:
            if st.button("Apply Demand Data Changes", type="primary", width="stretch", key=f"btn_apply_demand_{rev}"):
                try:
                    apply_active_dataset(preview_ds)
                    _clear_pending_demand(rev + 1)
                    st.success("Matriks permintaan dan pengali skenario diperbarui.")
                    st.rerun()
                except Exception as exc:
                    _show_validation_error(exc)
        with a_right:
            st.markdown(
                f'<div class="inp-meta-note" style="padding-top:10px;text-align:right;">'
                f'Total siap diterapkan: <b style="color:#0F2C40;">{fmt_id_num(tot_new, 0)} TEU/mgg</b>{_esc(delta_txt)}</div>',
                unsafe_allow_html=True,
            )


def _render_tab_b_ports(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    hub_ts_ports = [p for p in ds.ports.values() if p.transshipment_allowed]
    p3tp_ports = [p for p in ds.ports.values() if p.is_3tp]
    other_ports = [p for p in ds.ports.values() if not p.transshipment_allowed and not p.is_3tp]
    max_yard = max([float(p.transshipment_yard_limit or 0.0) for p in hub_ts_ports] + [1.0])

    # Card 1: Port role summary strip + hub yard cap bars + clean data editor
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Profil & kapasitas pelabuhan",
                meta="Tabel D.1",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        yard_cards = []
        for hp in hub_ts_ports:
            yc = float(hp.transshipment_yard_limit or 0.0)
            w_pct = max(8.0, min(100.0, (yc / max_yard) * 100.0))
            yard_cards.append(
                f'<div class="inp-yard-item">'
                f'<div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);margin-bottom:4px;">'
                f'<b style="color:#0F2C40;">{_esc(hp.code)}</b>'
                f'<span style="color:#334E60;font-variant-numeric:tabular-nums;">{fmt_id_num(yc, 0)} TEU/mgg</span>'
                f'</div>'
                f'<div class="inp-bar-track" style="height:6px;">'
                f'<div class="inp-bar-fill" style="width:{w_pct:.1f}%;background:#22738C;"></div>'
                f'</div></div>'
            )
        st.markdown(
            f'<div class="inp-role-grid">'
            f'<div class="inp-role-pills">'
            f'<span class="inp-pill inp-pill-hub">{len(hub_ts_ports)} Hub TS</span>'
            f'<span class="inp-pill inp-pill-3tp">{len(p3tp_ports)} Prioritas 3TP</span>'
            f'<span class="inp-pill inp-pill-spoke">{len(other_ports)} Lainnya</span>'
            f'</div>'
            f'<div class="inp-yard-list">{"".join(yard_cards)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        pc_code = "🔒 Kode"
        pc_name = "✎ Nama"
        pc_cls = "✎ Kelas"
        pc_reg = "✎ Wilayah"
        pc_role = "✎ Peran"
        pc_3tp = "✎ 3TP"
        pc_prod = "✎ Prod (TEU/j)"
        pc_hand = "✎ Handling (Rp jt)"
        pc_mult = "✎ Faktor Call"
        pc_minc = "✎ Min Call"
        pc_minf = "✎ Min Penuh (%)"
        pc_ts = "✎ TS"
        pc_yard = "✎ Yard TS"

        p_rows = []
        for code in ds.port_order:
            p = ds.ports[code]
            p_rows.append(
                {
                    pc_code: p.code,
                    pc_name: p.name,
                    pc_cls: p.port_class,
                    pc_reg: p.region,
                    pc_role: p.role,
                    pc_3tp: bool(p.is_3tp),
                    pc_prod: int(p.nominal_productivity_teu_per_hour),
                    pc_hand: float(p.handling_cost_idr_m),
                    pc_mult: float(p.port_call_cost_factor),
                    pc_minc: int(p.min_calls_per_week),
                    pc_minf: float(p.min_demand_fulfillment_pct),
                    pc_ts: bool(p.transshipment_allowed),
                    pc_yard: float(p.transshipment_yard_limit) if p.transshipment_yard_limit is not None else 0.0,
                }
            )

        role_opts = sorted({"hub", "sub_hub", "spoke", "main_hub"} | {p.role for p in ds.ports.values()})
        edited_ports = st.data_editor(
            pd.DataFrame(p_rows),
            width="stretch",
            hide_index=True,
            disabled=[pc_code],
            column_config={
                pc_role: st.column_config.SelectboxColumn(pc_role, options=role_opts),
                pc_prod: st.column_config.NumberColumn(pc_prod, min_value=1, max_value=500, step=1),
                pc_hand: st.column_config.NumberColumn(pc_hand, min_value=0.0, max_value=50.0, step=0.05, format="%.2f"),
                pc_mult: st.column_config.NumberColumn(pc_mult, min_value=0.1, max_value=10.0, step=0.05, format="%.2f"),
                pc_minc: st.column_config.NumberColumn(pc_minc, min_value=0, max_value=14, step=1),
                pc_minf: st.column_config.NumberColumn(pc_minf, min_value=0.0, max_value=100.0, step=1.0, format="%.1f"),
                pc_yard: st.column_config.NumberColumn(
                    pc_yard,
                    min_value=0.0,
                    max_value=5000.0,
                    step=10.0,
                    format="%.0f",
                    help="Aktif hanya jika TS dicentang.",
                ),
            },
            key=f"ed_ports_table_{rev}",
        )

    # Card 2: Visual 3x9 Berth-Time Matrix + Editor
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Waktu sandar per singgah (jam)",
                meta="Tabel D.6",
                exception_html=_pill_lock("🔒 Ringkasan visual"),
            ),
            unsafe_allow_html=True,
        )
        st.markdown(_render_berth_matrix_html(ds), unsafe_allow_html=True)

        st.markdown(
            f'<div class="inp-card-subhead">'
            f'<span class="inp-card-subtitle">Edit waktu sandar (kosongkan sel jika dilarang bersandar)</span>'
            f'{_pill_edit()}'
            f'</div>',
            unsafe_allow_html=True,
        )
        hc_cls = "🔒 Kelas"
        h_col_map = {pcode: f"✎ {pcode}" for pcode in ds.port_order}
        h_rows = []
        for k in ("S", "M", "L"):
            row: dict[str, Any] = {hc_cls: k}
            for pcode in ds.port_order:
                val = ds.port_handling_hours.get((k, pcode))
                row[h_col_map[pcode]] = float(val) if val is not None else None
            h_rows.append(row)
        h_col_cfg = {
            h_col_map[pcode]: st.column_config.NumberColumn(h_col_map[pcode], min_value=1, max_value=120, step=1, format="%.0f")
            for pcode in ds.port_order
        }
        edited_hours = st.data_editor(
            pd.DataFrame(h_rows),
            width="stretch",
            hide_index=True,
            disabled=[hc_cls],
            column_config=h_col_cfg,
            key=f"ed_handling_hours_{rev}",
        )

    with st.expander("Referensi Casebook LNC 2027 (Tabel D.1 & D.6)", expanded=False):
        st.markdown(_pill_lock("🔒 Referensi terkunci · Hanya baca"), unsafe_allow_html=True)
        ref_rows = []
        for p in ref_ds.ports.values():
            hrs = " / ".join(
                str(ref_ds.port_handling_hours[(k, p.code)]) if ref_ds.port_handling_hours[(k, p.code)] is not None else "✕"
                for k in ("S", "M", "L")
            )
            yc_s = fmt_id_num(p.transshipment_yard_limit, 0) if p.transshipment_yard_limit else "—"
            ts_badge = _pill_ok("Ya") if p.transshipment_allowed else '<span style="color:#7E9FB0;">Tidak</span>'
            role_txt = _esc(p.role)
            ref_rows.append(
                f'<tr>'
                f'<td style="font-weight:700;">{_port_hdr_label(ref_ds, p.code)}</td>'
                f'<td>{_esc(p.name)}</td>'
                f'<td>{role_txt}</td>'
                f'<td class="num">{fmt_id_num(p.handling_cost_idr_m, 2)}</td>'
                f'<td class="num">{fmt_id_num(p.port_call_cost_factor, 2)}x</td>'
                f'<td class="num">{p.min_calls_per_week}</td>'
                f'<td class="num">{fmt_id_num(p.min_demand_fulfillment_pct, 0)}%</td>'
                f'<td>{ts_badge}</td>'
                f'<td class="num">{yc_s}</td>'
                f'<td class="num" style="white-space:nowrap;">{_esc(hrs)}</td>'
                f'</tr>'
            )
        ref_html = (
            '<div class="inp-tbl-wrap" style="margin-top:8px;"><table class="inp-tbl">'
            '<thead><tr><th>Kode</th><th>Nama</th><th>Peran</th><th class="num">Handling (Rp jt)</th>'
            '<th class="num">Call</th><th class="num">Min Call</th><th class="num">Min %</th>'
            '<th>TS</th><th class="num">Yard</th><th class="num">Jam (S/M/L)</th></tr></thead>'
            f'<tbody>{"".join(ref_rows)}</tbody></table></div>'
        )
        st.markdown(ref_html, unsafe_allow_html=True)

    if st.button("Apply Port Data Changes", type="primary", key=f"btn_apply_ports_{rev}"):
        try:
            new_ports = {}
            for _, r in edited_ports.iterrows():
                code = str(r[pc_code])
                old_p = ds.ports[code]
                ts_ok = bool(r[pc_ts])
                ycap = float(r[pc_yard]) if ts_ok else None
                new_ports[code] = replace(
                    old_p,
                    name=str(r[pc_name]).strip(),
                    port_class=str(r[pc_cls]).strip(),
                    region=str(r[pc_reg]).strip(),
                    role=str(r[pc_role]).strip(),
                    is_3tp=bool(r[pc_3tp]),
                    nominal_productivity_teu_per_hour=int(round(float(r[pc_prod]))),
                    handling_cost_idr_m=float(r[pc_hand]),
                    port_call_cost_factor=float(r[pc_mult]),
                    min_calls_per_week=int(round(float(r[pc_minc]))),
                    min_demand_fulfillment_pct=float(r[pc_minf]),
                    transshipment_allowed=ts_ok,
                    transshipment_yard_limit=ycap,
                )

            new_hours = {}
            for _, r in edited_hours.iterrows():
                vk = str(r[hc_cls])
                for pcode in ds.port_order:
                    v = r[h_col_map[pcode]]
                    new_hours[(vk, pcode)] = None if pd.isna(v) else int(round(float(v)))

            candidate = replace(ds, ports=new_ports, port_handling_hours=new_hours)
            apply_active_dataset(candidate)
            st.success("Profil pelabuhan, biaya handling, batas transshipment, dan waktu sandar diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_c_fleet(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    cols = st.columns(3)
    fleet_edits: dict[str, tuple[int, int, float, float]] = {}

    for idx, k in enumerate(("S", "M", "L")):
        v = ds.vessels[k]
        rv = ref_ds.vessels[k]
        with cols[idx]:
            with st.container(border=True):
                cls_mod = (
                    v.owned_fleet_count != rv.owned_fleet_count
                    or v.max_charter_count != rv.max_charter_count
                    or abs(v.owned_fixed_cost_idr_m_per_day - rv.owned_fixed_cost_idr_m_per_day) > 1e-6
                    or abs(v.charter_cost_idr_m_per_day - rv.charter_cost_idr_m_per_day) > 1e-6
                )
                hdr_pill = _pill_mod("Diubah") if cls_mod else _pill_edit()
                st.markdown(
                    f'<div class="inp-vhead">'
                    f'<div style="display:flex;align-items:center;gap:8px;">'
                    f'{render_vessel_class_badge(k, "owned")}'
                    f'<span class="inp-vname">{_esc(v.name)}</span>'
                    f'</div>{hdr_pill}</div>',
                    unsafe_allow_html=True,
                )

                own_k = st.number_input(
                    "Kapal milik",
                    min_value=0,
                    max_value=50,
                    value=int(v.owned_fleet_count),
                    step=1,
                    key=f"inp_flt_own_{k}_{rev}",
                )
                st.markdown(_def_hint(f"{rv.owned_fleet_count} kapal", int(own_k) != rv.owned_fleet_count), unsafe_allow_html=True)

                cht_k = st.number_input(
                    "Maks charter",
                    min_value=0,
                    max_value=50,
                    value=int(v.max_charter_count),
                    step=1,
                    key=f"inp_flt_cht_{k}_{rev}",
                )
                st.markdown(_def_hint(f"{rv.max_charter_count} kapal", int(cht_k) != rv.max_charter_count), unsafe_allow_html=True)

                tot_k = int(own_k) + int(cht_k)
                own_pct = (int(own_k) / tot_k * 100.0) if tot_k > 0 else 0.0
                cht_pct = (int(cht_k) / tot_k * 100.0) if tot_k > 0 else 0.0
                teu_max = tot_k * v.capacity_teu
                st.markdown(
                    f'<div style="margin:2px 0 12px 0;">'
                    f'<div style="display:flex;justify-content:space-between;font-size:var(--fs-sm);color:#334E60;margin-bottom:4px;">'
                    f'<span><b style="color:#0F2C40;">{int(own_k)}</b> milik · <b style="color:#B88B28;">{int(cht_k)}</b> charter</span>'
                    f'<span style="font-variant-numeric:tabular-nums;">{fmt_id_num(teu_max, 0)} TEU</span>'
                    f'</div>'
                    f'<div class="inp-stack-track">'
                    f'<div style="width:{own_pct:.1f}%;background:#0F2C40;height:100%;"></div>'
                    f'<div style="width:{cht_pct:.1f}%;background:#E8BD55;height:100%;"></div>'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )

                own_cost = st.number_input(
                    "Biaya tetap milik (Rp jt/hr)",
                    min_value=0.0,
                    max_value=5000.0,
                    value=float(v.owned_fixed_cost_idr_m_per_day),
                    step=5.0,
                    format="%.1f",
                    key=f"inp_flt_ocost_{k}_{rev}",
                )
                st.markdown(
                    _def_hint(f"Rp {fmt_id_num(rv.owned_fixed_cost_idr_m_per_day, 1)} jt/hr", abs(float(own_cost) - rv.owned_fixed_cost_idr_m_per_day) > 1e-6),
                    unsafe_allow_html=True,
                )

                cht_cost = st.number_input(
                    "Tarif charter (Rp jt/hr)",
                    min_value=0.0,
                    max_value=5000.0,
                    value=float(v.charter_cost_idr_m_per_day),
                    step=5.0,
                    format="%.1f",
                    key=f"inp_flt_ccost_{k}_{rev}",
                )
                st.markdown(
                    _def_hint(f"Rp {fmt_id_num(rv.charter_cost_idr_m_per_day, 1)} jt/hr", abs(float(cht_cost) - rv.charter_cost_idr_m_per_day) > 1e-6),
                    unsafe_allow_html=True,
                )

                fleet_edits[k] = (int(own_k), int(cht_k), float(own_cost), float(cht_cost))

    # Card 2: Lay-up % + live fleet capacity summary strip
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Biaya lay-up & ringkasan kapasitas armada",
                meta="Pratinjau langsung dari input di atas",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        c1, c2 = st.columns([1.0, 2.3])
        with c1:
            layup_pct = st.number_input(
                "Biaya lay-up (% biaya tetap milik)",
                min_value=0.0,
                max_value=100.0,
                value=round(100.0 * ds.params.layup_cost_fraction, 2),
                step=1.0,
                format="%.1f",
                key=f"inp_layup_pct_{rev}",
            )
            def_lay = 100.0 * ref_ds.params.layup_cost_fraction
            st.markdown(_def_hint(f"{fmt_id_num(def_lay, 0)}%", abs(float(layup_pct) - def_lay) > 1e-4), unsafe_allow_html=True)
        with c2:
            tot_own = sum(fleet_edits[k][0] for k in ("S", "M", "L"))
            tot_cht = sum(fleet_edits[k][1] for k in ("S", "M", "L"))
            own_teu = sum(fleet_edits[k][0] * ds.vessels[k].capacity_teu for k in ("S", "M", "L"))
            max_teu = sum((fleet_edits[k][0] + fleet_edits[k][1]) * ds.vessels[k].capacity_teu for k in ("S", "M", "L"))
            st.markdown(
                render_nusa_stat_strip(
                    [
                        ("Kapal milik", f"{tot_own} unit", f"{fmt_id_num(own_teu, 0)} TEU slot", ""),
                        ("Maks charter", f"{tot_cht} unit", "tambahan opsional", "#B88B28"),
                        ("Potensi armada", f"{tot_own + tot_cht} unit", "milik + charter", "#22738C"),
                        ("Kapasitas maks", f"{fmt_id_num(max_teu, 0)} TEU", "total armada aktif", ""),
                    ]
                ),
                unsafe_allow_html=True,
            )

    if st.button("Apply Fleet Data Changes", type="primary", key=f"btn_apply_fleet_{rev}"):
        try:
            new_vessels = dict(ds.vessels)
            for k in ("S", "M", "L"):
                ok, ck, oc, cc = fleet_edits[k]
                new_vessels[k] = replace(
                    ds.vessels[k],
                    owned_fleet_count=ok,
                    max_charter_count=ck,
                    owned_fixed_cost_idr_m_per_day=oc,
                    charter_cost_idr_m_per_day=cc,
                )
            new_params = replace(ds.params, layup_cost_fraction=float(layup_pct) / 100.0)
            apply_active_dataset(replace(ds, vessels=new_vessels, params=new_params))
            st.success("Data armada dan biaya harian diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_d_vessels(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    cols = st.columns(3)
    spec_edits: dict[str, tuple[int, float, float, float, float, float]] = {}

    for idx, k in enumerate(("S", "M", "L")):
        v = ds.vessels[k]
        rv = ref_ds.vessels[k]
        with cols[idx]:
            with st.container(border=True):
                spec_mod = (
                    v.capacity_teu != rv.capacity_teu
                    or abs(v.max_speed_kn - rv.max_speed_kn) > 1e-6
                    or abs(v.reference_speed_kn - rv.reference_speed_kn) > 1e-6
                    or abs(v.reference_fuel_tpd - rv.reference_fuel_tpd) > 1e-6
                    or abs(v.fuel_at_port_tpd - rv.fuel_at_port_tpd) > 1e-6
                    or abs(v.base_port_call_cost_idr_m - rv.base_port_call_cost_idr_m) > 1e-6
                )
                hdr_pill = _pill_mod("Diubah") if spec_mod else _pill_edit()
                st.markdown(
                    f'<div class="inp-vhead">'
                    f'<div style="display:flex;align-items:center;gap:8px;">'
                    f'{render_vessel_class_badge(k, "owned")}'
                    f'<span class="inp-vname">{_esc(v.name)}</span>'
                    f'</div>{hdr_pill}</div>',
                    unsafe_allow_html=True,
                )

                r1c1, r1c2 = st.columns(2)
                with r1c1:
                    cap = st.number_input(
                        "Kapasitas (TEU)",
                        min_value=10,
                        max_value=20000,
                        value=int(v.capacity_teu),
                        step=10,
                        key=f"inp_vs_cap_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"{rv.capacity_teu} TEU", int(cap) != rv.capacity_teu), unsafe_allow_html=True)
                with r1c2:
                    max_spd = st.number_input(
                        "Kecepatan maks (kn)",
                        min_value=5.0,
                        max_value=30.0,
                        value=float(v.max_speed_kn),
                        step=0.5,
                        format="%.1f",
                        key=f"inp_vs_maxspd_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"{fmt_id_num(rv.max_speed_kn, 1)} kn", abs(float(max_spd) - rv.max_speed_kn) > 1e-6), unsafe_allow_html=True)

                r2c1, r2c2 = st.columns(2)
                with r2c1:
                    ref_spd = st.number_input(
                        "Kecepatan acuan (kn)",
                        min_value=5.0,
                        max_value=30.0,
                        value=float(v.reference_speed_kn),
                        step=0.5,
                        format="%.1f",
                        key=f"inp_vs_refspd_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"{fmt_id_num(rv.reference_speed_kn, 1)} kn", abs(float(ref_spd) - rv.reference_speed_kn) > 1e-6), unsafe_allow_html=True)
                with r2c2:
                    ref_fuel = st.number_input(
                        "BBM laut acuan (t/hr)",
                        min_value=0.5,
                        max_value=200.0,
                        value=float(v.reference_fuel_tpd),
                        step=0.5,
                        format="%.2f",
                        key=f"inp_vs_reffuel_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"{fmt_id_num(rv.reference_fuel_tpd, 2)} t", abs(float(ref_fuel) - rv.reference_fuel_tpd) > 1e-6), unsafe_allow_html=True)

                r3c1, r3c2 = st.columns(2)
                with r3c1:
                    port_fuel = st.number_input(
                        "BBM di pelabuhan (t/hr)",
                        min_value=0.0,
                        max_value=50.0,
                        value=float(v.fuel_at_port_tpd),
                        step=0.1,
                        format="%.2f",
                        key=f"inp_vs_portfuel_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"{fmt_id_num(rv.fuel_at_port_tpd, 2)} t", abs(float(port_fuel) - rv.fuel_at_port_tpd) > 1e-6), unsafe_allow_html=True)
                with r3c2:
                    call_cost = st.number_input(
                        "Port call dasar (Rp jt)",
                        min_value=0.0,
                        max_value=1000.0,
                        value=float(v.base_port_call_cost_idr_m),
                        step=1.0,
                        format="%.1f",
                        key=f"inp_vs_callcost_{k}_{rev}",
                    )
                    st.markdown(_def_hint(f"Rp {fmt_id_num(rv.base_port_call_cost_idr_m, 1)} jt", abs(float(call_cost) - rv.base_port_call_cost_idr_m) > 1e-6), unsafe_allow_html=True)

                eff_ratio = (float(ref_fuel) / max(1, int(cap))) * 100.0
                ref_eff = (rv.reference_fuel_tpd / max(1, rv.capacity_teu)) * 100.0
                eff_col = "#B88B28" if abs(eff_ratio - ref_eff) > 1e-4 else "#22738C"
                st.markdown(
                    f'<div class="inp-eff-strip">'
                    f'<span style="color:#4E6778;">Efisiensi di {fmt_id_num(float(ref_spd), 1)} kn</span>'
                    f'<span style="font-weight:700;color:{eff_col};font-variant-numeric:tabular-nums;">'
                    f'{fmt_id_num(eff_ratio, 2)} t BBM / 100 TEU</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                spec_edits[k] = (
                    int(cap),
                    float(max_spd),
                    float(ref_spd),
                    float(ref_fuel),
                    float(port_fuel),
                    float(call_cost),
                )

    # Card 2: Fuel curve chart + dynamic speed-fuel editor
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Kurva kecepatan & konsumsi BBM laut",
                meta="Tabel D.5a · t BBM/hari",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        left_c, right_c = st.columns([1.15, 1.0])
        with left_c:
            fig_fuel = build_vessel_fuel_curve_chart(ds, show_co2=False, height=290)
            st.plotly_chart(fig_fuel, width="stretch", config={"displayModeBar": False}, key=f"plt_vessel_fuel_{rev}")
        with right_c:
            sc_cls, sc_spd, sc_fuel, sc_pl = "✎ Kelas", "✎ Kecepatan (kn)", "✎ BBM Laut (t/hr)", "🔒 Power-Law (t/hr)"
            spd_rows = []
            for k in ("S", "M", "L"):
                for opt in ds.vessels[k].speed_options:
                    spd_rows.append(
                        {
                            sc_cls: k,
                            sc_spd: opt.speed_kn,
                            sc_fuel: opt.fuel_at_sea_table_tpd,
                            sc_pl: round(opt.fuel_at_sea_powerlaw_tpd, 4),
                        }
                    )
            edited_speeds = st.data_editor(
                pd.DataFrame(spd_rows),
                width="stretch",
                hide_index=True,
                num_rows="dynamic",
                disabled=[sc_pl],
                column_config={
                    sc_cls: st.column_config.SelectboxColumn(sc_cls, options=["S", "M", "L"], required=True),
                    sc_spd: st.column_config.NumberColumn(sc_spd, min_value=4.0, max_value=30.0, step=0.5, format="%.1f", required=True),
                    sc_fuel: st.column_config.NumberColumn(sc_fuel, min_value=0.5, max_value=250.0, step=0.1, format="%.2f", required=True),
                    sc_pl: st.column_config.NumberColumn(sc_pl, format="%.4f"),
                },
                key=f"ed_vessel_speeds_{rev}",
            )
            recalc_pl = st.checkbox(
                f"Hitung ulang semua BBM laut dari kecepatan & BBM acuan (α = {fmt_id_num(ds.params.speed_fuel_exponent, 2)})",
                value=False,
                key=f"chk_recalc_pl_{rev}",
                help="Centang jika kecepatan acuan atau BBM acuan diubah agar seluruh baris dihitung ulang dengan f_ref × (v / v_ref)^α.",
            )

    if st.button("Apply Vessel Specification Changes", type="primary", key=f"btn_apply_vessels_{rev}"):
        try:
            rows_by_v: dict[str, list[tuple[float, float]]] = {"S": [], "M": [], "L": []}
            for _, sr in edited_speeds.iterrows():
                if pd.isna(sr[sc_cls]) or pd.isna(sr[sc_spd]) or pd.isna(sr[sc_fuel]):
                    continue
                vk = str(sr[sc_cls]).strip()
                rows_by_v.setdefault(vk, []).append((float(sr[sc_spd]), float(sr[sc_fuel])))

            new_vessels = dict(ds.vessels)
            for k in ("S", "M", "L"):
                prev_v = ds.vessels[k]
                cap, max_spd, new_ref_spd, new_ref_fuel, port_fuel, call_cost = spec_edits[k]
                new_opts = recompute_vessel_speed_options(
                    speed_fuel_rows=rows_by_v.get(k, []),
                    prev_vessel=prev_v,
                    new_ref_speed=new_ref_spd,
                    new_ref_fuel=new_ref_fuel,
                    prev_exponent=ds.params.speed_fuel_exponent,
                    new_exponent=ds.params.speed_fuel_exponent,
                    recalc_from_powerlaw=recalc_pl,
                )
                new_vessels[k] = replace(
                    prev_v,
                    capacity_teu=cap,
                    max_speed_kn=max_spd,
                    reference_speed_kn=new_ref_spd,
                    reference_fuel_tpd=new_ref_fuel,
                    speed_options=new_opts,
                    fuel_at_port_tpd=port_fuel,
                    base_port_call_cost_idr_m=call_cost,
                )
            apply_active_dataset(replace(ds, vessels=new_vessels))
            st.success("Spesifikasi kapal, kurva kecepatan, konsumsi BBM, dan biaya port call diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_e_financial(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    tver = int(st.session_state.get("_pending_tariff_ver", 0))
    pending_tar: dict[tuple[str, str], float] | None = st.session_state.get("_pending_tariff_map")
    base_tar = dict(pending_tar) if pending_tar is not None else dict(ds.tariff_idr_m)
    has_draft = pending_tar is not None and any(
        abs(base_tar.get(k, 0.0) - ds.tariff_idr_m.get(k, 0.0)) > 1e-6 for k in ds.od_pairs
    )

    # Card 1: 4 visual financial parameter tiles
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Parameter finansial global",
                meta="Biaya bahan bakar, transshipment, dan kalender operasi",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            fuel_price = st.number_input(
                "Harga BBM (Rp jt/t)",
                min_value=0.0,
                max_value=100.0,
                value=float(ds.params.fuel_price_idr_m_per_ton),
                step=0.5,
                format="%.2f",
                key=f"inp_fin_fuel_{rev}",
            )
            st.markdown(
                _def_hint(f"Rp {fmt_id_num(ref_ds.params.fuel_price_idr_m_per_ton, 1)} jt/t", abs(float(fuel_price) - ref_ds.params.fuel_price_idr_m_per_ton) > 1e-6),
                unsafe_allow_html=True,
            )
        with f2:
            ts_surcharge = st.number_input(
                "Surcharge TS (Rp jt/TEU)",
                min_value=0.0,
                max_value=20.0,
                value=float(ds.params.transshipment_surcharge_idr_m),
                step=0.05,
                format="%.2f",
                key=f"inp_fin_ts_{rev}",
            )
            st.markdown(
                _def_hint(f"Rp {fmt_id_num(ref_ds.params.transshipment_surcharge_idr_m, 2)} jt", abs(float(ts_surcharge) - ref_ds.params.transshipment_surcharge_idr_m) > 1e-6),
                unsafe_allow_html=True,
            )
        with f3:
            op_weeks = st.number_input(
                "Minggu operasi/thn",
                min_value=1,
                max_value=53,
                value=int(ds.params.operating_weeks_per_year),
                step=1,
                key=f"inp_fin_weeks_{rev}",
            )
            st.markdown(
                _def_hint(f"{ref_ds.params.operating_weeks_per_year} mgg", int(op_weeks) != ref_ds.params.operating_weeks_per_year),
                unsafe_allow_html=True,
            )
        with f4:
            op_days = st.number_input(
                "Hari operasi/thn",
                min_value=1,
                max_value=366,
                value=int(ds.params.operating_days_per_year),
                step=1,
                key=f"inp_fin_days_{rev}",
            )
            st.markdown(
                _def_hint(f"{ref_ds.params.operating_days_per_year} hr", int(op_days) != ref_ds.params.operating_days_per_year),
                unsafe_allow_html=True,
            )

    # Card 2: Tariff summary strip + quick adjuster + table editor
    with st.container(border=True):
        tar_badge = (_pill_mod("Draf belum diterapkan") + " " + _pill_edit()) if has_draft else _pill_edit()
        st.markdown(
            render_card_header(
                "Matriks tarif freight (Rp jt/TEU)",
                meta="Tabel D.4",
                exception_html=tar_badge,
            ),
            unsafe_allow_html=True,
        )
        t_vals = [float(base_tar[(o, d)]) for o, d in ds.od_pairs]
        t_avg = sum(t_vals) / len(t_vals) if t_vals else 0.0
        t_max = max(t_vals) if t_vals else 0.0
        t_min = min(t_vals) if t_vals else 0.0

        s_left, s_b1, s_b2, s_b3 = st.columns([2.4, 0.68, 0.88, 0.68])
        with s_left:
            st.markdown(
                render_nusa_stat_strip(
                    [
                        ("Rata-rata", f"Rp {fmt_id_num(t_avg, 2)} jt", f"{len(t_vals)} pasangan OD", ""),
                        ("Tertinggi", f"Rp {fmt_id_num(t_max, 2)} jt", "tarif maks", "#22738C"),
                        ("Terendah", f"Rp {fmt_id_num(t_min, 2)} jt", "tarif min", ""),
                    ]
                ),
                unsafe_allow_html=True,
            )
        with s_b1:
            st.markdown('<div style="height:32px;"></div>', unsafe_allow_html=True)
            if st.button("-10%", width="stretch", key=f"btn_tar_m10_{rev}_{tver}", help="Turunkan semua tarif 10% (pratinjau)."):
                st.session_state["_pending_tariff_map"] = {k: round(float(v) * 0.9, 2) for k, v in base_tar.items()}
                st.session_state["_pending_tariff_rev"] = rev
                st.session_state["_pending_tariff_ver"] = tver + 1
                st.rerun()
        with s_b2:
            st.markdown('<div style="height:32px;"></div>', unsafe_allow_html=True)
            if st.button("Default", width="stretch", key=f"btn_tar_def_{rev}_{tver}", help="Kembalikan draf tarif ke Casebook LNC 2027."):
                st.session_state["_pending_tariff_map"] = dict(ref_ds.tariff_idr_m)
                st.session_state["_pending_tariff_rev"] = rev
                st.session_state["_pending_tariff_ver"] = tver + 1
                st.rerun()
        with s_b3:
            st.markdown('<div style="height:32px;"></div>', unsafe_allow_html=True)
            if st.button("+10%", width="stretch", key=f"btn_tar_p10_{rev}_{tver}", help="Naikkan semua tarif 10% (pratinjau)."):
                st.session_state["_pending_tariff_map"] = {k: round(float(v) * 1.1, 2) for k, v in base_tar.items()}
                st.session_state["_pending_tariff_rev"] = rev
                st.session_state["_pending_tariff_ver"] = tver + 1
                st.rerun()

        tc_orig = "🔒 Asal"
        tc_dest = "🔒 Tujuan"
        tc_dist = "🔒 Jarak (nm)"
        tc_ref = "🔒 Acuan"
        tc_act = "✎ Tarif Aktif (Rp jt/TEU)"
        tc_diff = "🔒 Selisih"

        tar_rows = []
        for o, d in ds.od_pairs:
            def_t = float(ref_ds.tariff_idr_m.get((o, d), base_tar[(o, d)]))
            cur_t = float(base_tar[(o, d)])
            tar_rows.append(
                {
                    tc_orig: o,
                    tc_dest: d,
                    tc_dist: int(ds.distance_nm[(o, d)]),
                    tc_ref: def_t,
                    tc_act: cur_t,
                    tc_diff: round(cur_t - def_t, 2),
                }
            )
        edited_tar = st.data_editor(
            pd.DataFrame(tar_rows),
            width="stretch",
            hide_index=True,
            disabled=[tc_orig, tc_dest, tc_dist, tc_ref, tc_diff],
            column_config={
                tc_dist: st.column_config.NumberColumn(tc_dist, format="%d"),
                tc_ref: st.column_config.NumberColumn(tc_ref, format="%.2f"),
                tc_act: st.column_config.NumberColumn(tc_act, min_value=0.0, max_value=200.0, step=0.25, format="%.2f"),
                tc_diff: st.column_config.NumberColumn(tc_diff, format="%+.2f"),
            },
            key=f"ed_tariff_table_{rev}_{tver}",
        )

    if st.button("Apply Financial Parameter Changes", type="primary", key=f"btn_apply_financial_{rev}"):
        try:
            new_tar = dict(ds.tariff_idr_m)
            for _, r in edited_tar.iterrows():
                new_tar[(str(r[tc_orig]), str(r[tc_dest]))] = float(r[tc_act])
            new_params = replace(
                ds.params,
                fuel_price_idr_m_per_ton=float(fuel_price),
                transshipment_surcharge_idr_m=float(ts_surcharge),
                operating_weeks_per_year=int(op_weeks),
                operating_days_per_year=int(op_days),
            )
            apply_active_dataset(replace(ds, params=new_params, tariff_idr_m=new_tar))
            _clear_pending_tariff(rev + 1)
            st.success("Parameter finansial dan tarif freight diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_f_environmental(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    left_c, right_c = st.columns([1.0, 1.15])
    with left_c:
        with st.container(border=True):
            st.markdown(
                render_card_header(
                    "Parameter emisi & konsumsi BBM",
                    exception_html=_pill_edit(),
                ),
                unsafe_allow_html=True,
            )
            co2_factor = st.number_input(
                "Faktor Emisi CO₂ (t CO₂/t BBM)",
                min_value=0.0,
                max_value=10.0,
                value=float(ds.params.co2_emission_factor_ton_per_ton),
                step=0.01,
                format="%.3f",
                key=f"inp_env_co2_{rev}",
            )
            st.markdown(
                _def_hint(f"{fmt_id_num(ref_ds.params.co2_emission_factor_ton_per_ton, 3)} t/t", abs(float(co2_factor) - ref_ds.params.co2_emission_factor_ton_per_ton) > 1e-6),
                unsafe_allow_html=True,
            )

            e2a, e2b = st.columns(2)
            with e2a:
                speed_exp = st.number_input(
                    "Eksponen α",
                    min_value=0.5,
                    max_value=5.0,
                    value=float(ds.params.speed_fuel_exponent),
                    step=0.1,
                    format="%.2f",
                    key=f"inp_env_exp_{rev}",
                )
                st.markdown(
                    _def_hint(f"{fmt_id_num(ref_ds.params.speed_fuel_exponent, 2)}", abs(float(speed_exp) - ref_ds.params.speed_fuel_exponent) > 1e-6),
                    unsafe_allow_html=True,
                )
            with e2b:
                nm_km = st.number_input(
                    "Konversi km/nm",
                    min_value=0.5,
                    max_value=5.0,
                    value=float(ds.params.nm_to_km_conversion),
                    step=0.001,
                    format="%.3f",
                    key=f"inp_env_nm_{rev}",
                )
                st.markdown(
                    _def_hint(f"{fmt_id_num(ref_ds.params.nm_to_km_conversion, 3)} km", abs(float(nm_km) - ref_ds.params.nm_to_km_conversion) > 1e-6),
                    unsafe_allow_html=True,
                )

            fuel_conv = st.selectbox(
                "Metode BBM laut",
                options=[FuelRateMode.POWER_LAW.value, FuelRateMode.TABLE_D5A.value],
                index=0 if st.session_state.fuel_rate_mode == FuelRateMode.POWER_LAW.value else 1,
                format_func=lambda x: "Power Law tepat f_ref·(v/v_ref)^α (baseline 18.068 t)" if x == "power_law" else "Pembulatan Tabel D.5a (2 desimal)",
                key=f"sel_env_fuel_mode_{rev}",
            )
            propagate_exp = st.checkbox(
                "Hitung ulang konsumsi BBM laut saat eksponen α diubah",
                value=True,
                key=f"chk_env_prop_exp_{rev}",
            )

            st.markdown(
                '<div class="inp-formula-box">'
                '<div><b>Hukum pangkat BBM:</b> <span class="inp-formula-code">f(v) = f_ref × (v / v_ref)^α</span></div>'
                '<div><b>Emisi harian:</b> <span class="inp-formula-code">CO₂(v) = f(v) × e_CO₂</span> (t CO₂/hari)</div>'
                '<div><b>Intensitas:</b> <span class="inp-formula-code">EI = (CO₂ × 1.000) / (TEU × km × 52)</span></div>'
                '</div>',
                unsafe_allow_html=True,
            )

            if st.button("Apply Environmental Parameter Changes", type="primary", width="stretch", key=f"btn_apply_env_{rev}"):
                try:
                    st.session_state.fuel_rate_mode = fuel_conv
                    new_vessels = dict(ds.vessels)
                    if propagate_exp and abs(float(speed_exp) - ds.params.speed_fuel_exponent) > 1e-9:
                        for k, v in ds.vessels.items():
                            new_opts = recompute_vessel_speed_options(
                                speed_fuel_rows=[(o.speed_kn, o.fuel_at_sea_table_tpd) for o in v.speed_options],
                                prev_vessel=v,
                                new_ref_speed=v.reference_speed_kn,
                                new_ref_fuel=v.reference_fuel_tpd,
                                prev_exponent=ds.params.speed_fuel_exponent,
                                new_exponent=float(speed_exp),
                                recalc_from_powerlaw=True,
                            )
                            new_vessels[k] = replace(v, speed_options=new_opts)
                    new_params = replace(
                        ds.params,
                        co2_emission_factor_ton_per_ton=float(co2_factor),
                        speed_fuel_exponent=float(speed_exp),
                        nm_to_km_conversion=float(nm_km),
                    )
                    apply_active_dataset(replace(ds, params=new_params, vessels=new_vessels))
                    st.success("Parameter lingkungan dan faktor emisi diperbarui.")
                    st.rerun()
                except Exception as exc:
                    _show_validation_error(exc)

    with right_c:
        with st.container(border=True):
            st.markdown(
                render_card_header(
                    "Kurva emisi CO₂ menurut kecepatan",
                    meta="t CO₂/hari per kapal",
                    exception_html=_pill_lock("🔒 Pratinjau kurva"),
                ),
                unsafe_allow_html=True,
            )
            preview_vessels = dict(ds.vessels)
            if propagate_exp and abs(float(speed_exp) - ds.params.speed_fuel_exponent) > 1e-9:
                try:
                    for k, v in ds.vessels.items():
                        new_opts = recompute_vessel_speed_options(
                            speed_fuel_rows=[(o.speed_kn, o.fuel_at_sea_table_tpd) for o in v.speed_options],
                            prev_vessel=v,
                            new_ref_speed=v.reference_speed_kn,
                            new_ref_fuel=v.reference_fuel_tpd,
                            prev_exponent=ds.params.speed_fuel_exponent,
                            new_exponent=float(speed_exp),
                            recalc_from_powerlaw=True,
                        )
                        preview_vessels[k] = replace(v, speed_options=new_opts)
                except Exception:
                    preview_vessels = dict(ds.vessels)
            preview_env_ds = replace(
                ds,
                vessels=preview_vessels,
                params=replace(
                    ds.params,
                    co2_emission_factor_ton_per_ton=float(co2_factor),
                    speed_fuel_exponent=float(speed_exp),
                    nm_to_km_conversion=float(nm_km),
                ),
            )
            fig_co2 = build_vessel_fuel_curve_chart(preview_env_ds, show_co2=True, height=270)
            st.plotly_chart(fig_co2, width="stretch", config={"displayModeBar": False}, key=f"plt_env_co2_{rev}")

            co2_strip = []
            for k in ("S", "M", "L"):
                v = preview_env_ds.vessels[k]
                co2_ref = v.reference_fuel_tpd * float(co2_factor)
                co2_strip.append(
                    f'<div class="inp-yard-item" style="text-align:center;">'
                    f'<div style="margin-bottom:3px;">{render_vessel_class_badge(k, "owned")}</div>'
                    f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-weight:700;font-size:var(--fs-md);color:#0F2C40;font-variant-numeric:tabular-nums;">'
                    f'{fmt_id_num(co2_ref, 1)} t/hr</div>'
                    f'<div class="inp-meta-note">di {fmt_id_num(v.reference_speed_kn, 1)} kn</div>'
                    f'</div>'
                )
            st.markdown(f'<div class="inp-yard-list" style="margin-top:8px;">{"".join(co2_strip)}</div>', unsafe_allow_html=True)


def _render_tab_g_constraints(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    hub_ports = tuple(p.code for p in ds.ports.values() if p.transshipment_allowed)

    # Card 1: 3 Global Operational Constraint tiles
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Batasan operasional global",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            max_transit = st.number_input(
                "Batas Transit Sekali Jalan (hari)",
                min_value=1.0,
                max_value=60.0,
                value=float(ds.kpi_targets.max_one_way_transit_days),
                step=0.5,
                format="%.1f",
                key=f"inp_con_transit_{rev}",
            )
            st.markdown(
                _def_hint(f"{fmt_id_num(ref_ds.kpi_targets.max_one_way_transit_days, 1)} hari", abs(float(max_transit) - ref_ds.kpi_targets.max_one_way_transit_days) > 1e-6),
                unsafe_allow_html=True,
            )
        with c2:
            max_slot_pct = st.number_input(
                "Batas Slot per Leg (%)",
                min_value=10.0,
                max_value=100.0,
                value=round(100.0 * ds.params.max_slot_utilization_fraction, 1),
                step=1.0,
                format="%.1f",
                key=f"inp_con_slot_{rev}",
            )
            def_slot = 100.0 * ref_ds.params.max_slot_utilization_fraction
            st.markdown(_def_hint(f"{fmt_id_num(def_slot, 0)}%", abs(float(max_slot_pct) - def_slot) > 1e-4), unsafe_allow_html=True)
        with c3:
            freq_options = [1, 2, 3]
            allowed_freqs = st.multiselect(
                "Frekuensi Diizinkan (x/mgg)",
                options=freq_options,
                default=[f for f in ds.allowed_frequencies if f in freq_options] or [1, 2],
                key=f"ms_con_freqs_{rev}",
            )
            cur_f = tuple(sorted(int(f) for f in allowed_freqs))
            def_f = tuple(sorted(ref_ds.allowed_frequencies))
            st.markdown(_def_hint(str(list(def_f)), cur_f != def_f), unsafe_allow_html=True)

    # Card 2: Interactive Visual Route-Vessel Matrix (R1-R8)
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Kombinasi rute–kapal yang diizinkan (R1–R8)",
                meta="Centang kelas kapal yang boleh melayani setiap koridor",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        hc = st.columns([0.55, 3.25, 0.62, 0.62, 0.62, 1.05])
        hc[0].markdown('<div style="font-size:var(--fs-sm);font-weight:700;color:#334E60;padding:4px 0;">Rute</div>', unsafe_allow_html=True)
        hc[1].markdown('<div style="font-size:var(--fs-sm);font-weight:700;color:#334E60;padding:4px 0;">Urutan Pelabuhan (Hub & Cabang)</div>', unsafe_allow_html=True)
        for ci, vk in enumerate(("S", "M", "L"), start=2):
            hc[ci].markdown(f'<div style="text-align:center;">{render_vessel_class_badge(vk, "owned")}</div>', unsafe_allow_html=True)
        hc[5].markdown('<div style="font-size:var(--fs-sm);font-weight:700;color:#334E60;text-align:right;padding:4px 0;">Status</div>', unsafe_allow_html=True)
        st.markdown('<div style="border-bottom:1px solid #DCE7EC;margin:4px 0 8px 0;"></div>', unsafe_allow_html=True)

        route_vessel_edits: dict[str, tuple[str, ...]] = {}
        sorted_rcodes = sorted(ds.routes.keys())
        for ri, rcode in enumerate(sorted_rcodes):
            r = ds.routes[rcode]
            rr = ref_ds.routes[rcode]
            dot_c = _ROUTE_DOT_COLORS.get(rcode, "#22738C")
            rc = st.columns([0.55, 3.25, 0.62, 0.62, 0.62, 1.05])
            rc[0].markdown(
                f'<div style="padding-top:4px;"><span class="inp-route-pill"><span class="inp-route-dot" style="background:{dot_c};"></span>{_esc(r.code)}</span></div>',
                unsafe_allow_html=True,
            )
            rc[1].markdown(
                f'<div style="padding-top:3px;">{render_port_sequence_html(r.outbound_sequence, hub_ports=hub_ports)}</div>',
                unsafe_allow_html=True,
            )
            picked: list[str] = []
            for ci, vk in enumerate(("S", "M", "L"), start=2):
                with rc[ci]:
                    pad_l, pad_m, pad_r = st.columns([0.35, 0.6, 0.15])
                    _ = (pad_l, pad_r)
                    chk = pad_m.checkbox(
                        f"Izinkan {vk} di {rcode}",
                        value=vk in r.allowed_vessel_types,
                        label_visibility="collapsed",
                        key=f"chk_rv_{rcode}_{vk}_{rev}",
                    )
                    if chk:
                        picked.append(vk)
            av_tup = tuple(picked)
            def_tup = tuple(k for k in ("S", "M", "L") if k in rr.allowed_vessel_types)
            route_vessel_edits[rcode] = av_tup
            if av_tup != def_tup:
                rc[5].markdown(f'<div style="text-align:right;padding-top:3px;">{_pill_mod("Diubah")}</div>', unsafe_allow_html=True)
            else:
                rc[5].markdown(
                    f'<div style="text-align:right;padding-top:5px;font-size:var(--fs-sm);color:#4E6778;">Default: {_esc(", ".join(def_tup))}</div>',
                    unsafe_allow_html=True,
                )
            if ri < len(sorted_rcodes) - 1:
                st.markdown('<div class="inp-rv-line"></div>', unsafe_allow_html=True)

    # Card 3: Port draft / TS / service editor + synced fleet limits tiles
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Batasan draft, transshipment & layanan pelabuhan",
                exception_html=_pill_edit(),
            ),
            unsafe_allow_html=True,
        )
        prc_p = "🔒 Pelabuhan"
        prc_bs = "✎ Larang S"
        prc_bm = "✎ Larang M"
        prc_bl = "✎ Larang L"
        prc_ts = "✎ TS Diizinkan"
        prc_yc = "✎ Yard TS (TEU)"
        prc_mc = "✎ Min Call/mgg"
        prc_mf = "✎ Min Penuh (%)"

        pr_rows = []
        for pcode in ds.port_order:
            p = ds.ports[pcode]
            pr_rows.append(
                {
                    prc_p: p.code,
                    prc_bs: "S" in p.restricted_vessel_types,
                    prc_bm: "M" in p.restricted_vessel_types,
                    prc_bl: "L" in p.restricted_vessel_types,
                    prc_ts: bool(p.transshipment_allowed),
                    prc_yc: float(p.transshipment_yard_limit) if p.transshipment_yard_limit is not None else 0.0,
                    prc_mc: int(p.min_calls_per_week),
                    prc_mf: float(p.min_demand_fulfillment_pct),
                }
            )
        edited_pr = st.data_editor(
            pd.DataFrame(pr_rows),
            width="stretch",
            hide_index=True,
            disabled=[prc_p],
            column_config={
                prc_yc: st.column_config.NumberColumn(prc_yc, min_value=0.0, max_value=5000.0, step=10.0, format="%.0f"),
                prc_mc: st.column_config.NumberColumn(prc_mc, min_value=0, max_value=14, step=1),
                prc_mf: st.column_config.NumberColumn(prc_mf, min_value=0.0, max_value=100.0, step=1.0, format="%.1f"),
            },
            key=f"ed_con_ports_{rev}",
        )

        st.markdown(
            f'<div class="inp-card-subhead">'
            f'<span class="inp-card-subtitle">Batas ketersediaan armada (sinkron dengan tab Fleet)</span>'
            f'{_pill_edit()}'
            f'</div>',
            unsafe_allow_html=True,
        )
        fl_cols = st.columns(3)
        fl_edits: dict[str, tuple[int, int]] = {}
        for idx, k in enumerate(("S", "M", "L")):
            v = ds.vessels[k]
            rv = ref_ds.vessels[k]
            with fl_cols[idx]:
                fl_mod = v.owned_fleet_count != rv.owned_fleet_count or v.max_charter_count != rv.max_charter_count
                fl_badge = _pill_mod("Diubah") if fl_mod else f'<span class="inp-meta-note">Default {rv.owned_fleet_count} / {rv.max_charter_count}</span>'
                st.markdown(
                    f'<div class="inp-vhead" style="margin-bottom:4px;">'
                    f'{render_vessel_class_badge(k, "owned")}'
                    f'{fl_badge}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                fc1, fc2 = st.columns(2)
                own_k = fc1.number_input(
                    "Milik",
                    min_value=0,
                    max_value=50,
                    value=int(v.owned_fleet_count),
                    step=1,
                    key=f"inp_con_own_{k}_{rev}",
                )
                cht_k = fc2.number_input(
                    "Maks charter",
                    min_value=0,
                    max_value=50,
                    value=int(v.max_charter_count),
                    step=1,
                    key=f"inp_con_cht_{k}_{rev}",
                )
                fl_edits[k] = (int(own_k), int(cht_k))

    if st.button("Apply Operational Constraint Changes", type="primary", key=f"btn_apply_constraints_{rev}"):
        try:
            new_routes = {
                rc: replace(ds.routes[rc], allowed_vessel_types=route_vessel_edits[rc])
                for rc in ds.routes
            }
            new_ports = dict(ds.ports)
            for _, r in edited_pr.iterrows():
                pc = str(r[prc_p])
                bans = tuple(
                    k for k, col in (("S", prc_bs), ("M", prc_bm), ("L", prc_bl)) if bool(r[col])
                )
                ts_ok = bool(r[prc_ts])
                ycap = float(r[prc_yc]) if ts_ok else None
                new_ports[pc] = replace(
                    ds.ports[pc],
                    restricted_vessel_types=bans,
                    transshipment_allowed=ts_ok,
                    transshipment_yard_limit=ycap,
                    min_calls_per_week=int(round(float(r[prc_mc]))),
                    min_demand_fulfillment_pct=float(r[prc_mf]),
                )

            new_vessels = {
                k: replace(ds.vessels[k], owned_fleet_count=fl_edits[k][0], max_charter_count=fl_edits[k][1])
                for k in ds.vessels
            }
            new_params = replace(ds.params, max_slot_utilization_fraction=float(max_slot_pct) / 100.0)
            new_kpi = replace(ds.kpi_targets, max_one_way_transit_days=float(max_transit))
            candidate = replace(
                ds,
                routes=new_routes,
                ports=new_ports,
                vessels=new_vessels,
                allowed_frequencies=tuple(sorted(int(f) for f in allowed_freqs)),
                params=new_params,
                kpi_targets=new_kpi,
            )
            apply_active_dataset(candidate)
            st.success("Batasan operasional jaringan diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _kpi_comp_bar_html(active_val: float, default_val: float, max_scale: float, unit_fmt: str) -> str:
    denom = max(max_scale, active_val, default_val, 1e-6)
    act_pct = max(2.0, min(100.0, (active_val / denom) * 100.0))
    def_pct = max(2.0, min(98.0, (default_val / denom) * 100.0))
    is_mod = abs(active_val - default_val) > max(1e-6, abs(default_val) * 1e-6)
    fill_c = "#E8BD55" if is_mod else "#2FB8B7"
    return (
        f'<div class="inp-kpi-meta">'
        f'<span>Aktif: <b style="color:{"#B88B28" if is_mod else "#0F2C40"};">{_esc(unit_fmt)}</b></span>'
        f'<span>Acuan C.1</span>'
        f'</div>'
        f'<div class="inp-bar-track" style="margin-bottom:10px;">'
        f'<div class="inp-bar-fill" style="width:{act_pct:.1f}%;background:{fill_c};"></div>'
        f'<div class="inp-bar-marker" style="left:calc({def_pct:.1f}% - 1px);" title="Casebook C.1"></div>'
        f'</div>'
    )


def _render_tab_h_kpi_targets(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    kt = ds.kpi_targets
    rkt = ref_ds.kpi_targets

    kpi_diff_rows = diff_kpi_targets(rkt, kt)
    n_mod_kpi = sum(1 for r in kpi_diff_rows if r["is_modified"])
    n_kpi_groups_mod = len(
        {
            "KPI 5" if r["KPI"].startswith("KPI 5") else r["KPI"]
            for r in kpi_diff_rows
            if r["is_modified"]
        }
    )

    with st.container(border=True):
        badge_html = (
            _pill_mod(f"{n_kpi_groups_mod} target diubah ({n_mod_kpi} indikator)")
            if n_mod_kpi > 0
            else _pill_ok("8/8 sesuai Tabel C.1")
        )
        st.markdown(
            f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">'
            f'<div><span class="inp-gov-title">Target 8 KPI wajib (Tabel C.1)</span>'
            f'<div class="inp-meta-note">Ubah ambang batas langsung pada kartu di bawah. Garis gelap menunjukkan nilai acuan Casebook C.1.</div></div>'
            f'<div style="display:flex;gap:6px;align-items:center;">{badge_html}{_pill_edit()}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    # Row 1: KPI 1 | KPI 2
    r1l, r1r = st.columns(2)
    with r1l:
        with st.container(border=True):
            mod = abs(kt.max_cost_per_teu_idr_m - rkt.max_cost_per_teu_idr_m) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 1</span><span class="inp-kpi-title">Biaya per TEU</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≤ Maks</span></div></div>',
                unsafe_allow_html=True,
            )
            k1 = st.number_input(
                "Batas Rp jt/TEU",
                min_value=1.0,
                max_value=100.0,
                value=float(kt.max_cost_per_teu_idr_m),
                step=0.1,
                format="%.2f",
                key=f"inp_kpi1_{rev}",
            )
            st.markdown(
                _kpi_comp_bar_html(float(k1), rkt.max_cost_per_teu_idr_m, rkt.max_cost_per_teu_idr_m * 1.4, f"Rp {fmt_id_num(float(k1), 2)} jt"),
                unsafe_allow_html=True,
            )
            st.markdown(_def_hint(f"≤ Rp {fmt_id_num(rkt.max_cost_per_teu_idr_m, 2)} jt/TEU", abs(float(k1) - rkt.max_cost_per_teu_idr_m) > 1e-6), unsafe_allow_html=True)
    with r1r:
        with st.container(border=True):
            cur_b = kt.max_annual_cost_idr_m / 1000.0
            ref_b = rkt.max_annual_cost_idr_m / 1000.0
            mod = abs(cur_b - ref_b) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 2</span><span class="inp-kpi-title">Total Biaya Operasi</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≤ Maks</span></div></div>',
                unsafe_allow_html=True,
            )
            k2_b = st.number_input(
                "Batas Rp miliar/thn",
                min_value=10.0,
                max_value=5000.0,
                value=round(cur_b, 2),
                step=5.0,
                format="%.2f",
                key=f"inp_kpi2_{rev}",
            )
            st.markdown(
                _kpi_comp_bar_html(float(k2_b), ref_b, ref_b * 1.4, f"Rp {fmt_id_num(float(k2_b), 1)} M"),
                unsafe_allow_html=True,
            )
            st.markdown(_def_hint(f"≤ Rp {fmt_id_num(ref_b, 1)} M/thn", abs(float(k2_b) - ref_b) > 1e-6), unsafe_allow_html=True)

    # Row 2: KPI 3 | KPI 4
    r2l, r2r = st.columns(2)
    with r2l:
        with st.container(border=True):
            mod = abs(kt.min_total_slot_util - rkt.min_total_slot_util) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 3</span><span class="inp-kpi-title">Utilisasi Slot Total</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≥ Min</span></div></div>',
                unsafe_allow_html=True,
            )
            k3_pct = st.number_input(
                "Batas minimum (%)",
                min_value=0.0,
                max_value=100.0,
                value=round(100.0 * kt.min_total_slot_util, 2),
                step=1.0,
                format="%.1f",
                key=f"inp_kpi3_{rev}",
            )
            ref_k3 = 100.0 * rkt.min_total_slot_util
            st.markdown(_kpi_comp_bar_html(float(k3_pct), ref_k3, 100.0, f"{fmt_id_num(float(k3_pct), 1)}%"), unsafe_allow_html=True)
            st.markdown(_def_hint(f"≥ {fmt_id_num(ref_k3, 1)}%", abs(float(k3_pct) - ref_k3) > 1e-4), unsafe_allow_html=True)
    with r2r:
        with st.container(border=True):
            mod = abs(kt.min_return_slot_util - rkt.min_return_slot_util) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 4</span><span class="inp-kpi-title">Utilisasi Slot Arah Balik</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≥ Min</span></div></div>',
                unsafe_allow_html=True,
            )
            k4_pct = st.number_input(
                "Batas minimum arah balik (%)",
                min_value=0.0,
                max_value=100.0,
                value=round(100.0 * kt.min_return_slot_util, 2),
                step=1.0,
                format="%.1f",
                key=f"inp_kpi4_{rev}",
            )
            ref_k4 = 100.0 * rkt.min_return_slot_util
            st.markdown(_kpi_comp_bar_html(float(k4_pct), ref_k4, 100.0, f"{fmt_id_num(float(k4_pct), 1)}%"), unsafe_allow_html=True)
            st.markdown(_def_hint(f"≥ {fmt_id_num(ref_k4, 1)}%", abs(float(k4_pct) - ref_k4) > 1e-4), unsafe_allow_html=True)

    # Row 3: KPI 5 (5a/5b/5c grouped) | KPI 6
    r3l, r3r = st.columns(2)
    with r3l:
        with st.container(border=True):
            mod5 = (
                abs(kt.min_total_demand_fulfillment - rkt.min_total_demand_fulfillment) > 1e-6
                or abs(kt.min_3tp_port_fulfillment - rkt.min_3tp_port_fulfillment) > 1e-6
                or abs(kt.min_other_port_fulfillment - rkt.min_other_port_fulfillment) > 1e-6
            )
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 5</span><span class="inp-kpi-title">Pemenuhan Permintaan (5a/5b/5c)</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod5 else ""}<span class="inp-kpi-dir">≥ Min</span></div></div>',
                unsafe_allow_html=True,
            )
            k5_tot = st.number_input(
                "5a · Total jaringan (%)",
                min_value=0.0,
                max_value=100.0,
                value=round(100.0 * kt.min_total_demand_fulfillment, 2),
                step=1.0,
                format="%.1f",
                key=f"inp_kpi5a_{rev}",
            )
            ref_5a = 100.0 * rkt.min_total_demand_fulfillment
            st.markdown(_kpi_comp_bar_html(float(k5_tot), ref_5a, 100.0, f"{fmt_id_num(float(k5_tot), 1)}%"), unsafe_allow_html=True)

            k5_col1, k5_col2 = st.columns(2)
            with k5_col1:
                k5_3tp = st.number_input(
                    "5b · Prioritas 3TP (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=round(100.0 * kt.min_3tp_port_fulfillment, 2),
                    step=1.0,
                    format="%.1f",
                    key=f"inp_kpi5b_{rev}",
                )
                ref_5b = 100.0 * rkt.min_3tp_port_fulfillment
                st.markdown(_def_hint(f"≥ {fmt_id_num(ref_5b, 0)}%", abs(float(k5_3tp) - ref_5b) > 1e-4), unsafe_allow_html=True)
            with k5_col2:
                k5_oth = st.number_input(
                    "5c · Pelabuhan lain (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=round(100.0 * kt.min_other_port_fulfillment, 2),
                    step=1.0,
                    format="%.1f",
                    key=f"inp_kpi5c_{rev}",
                )
                ref_5c = 100.0 * rkt.min_other_port_fulfillment
                st.markdown(_def_hint(f"≥ {fmt_id_num(ref_5c, 0)}%", abs(float(k5_oth) - ref_5c) > 1e-4), unsafe_allow_html=True)
    with r3r:
        with st.container(border=True):
            mod = abs(kt.max_annual_co2_ton - rkt.max_annual_co2_ton) > 1e-3
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 6</span><span class="inp-kpi-title">Emisi CO₂ Tahunan</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≤ Maks</span></div></div>',
                unsafe_allow_html=True,
            )
            k6 = st.number_input(
                "Batas ton CO₂/thn",
                min_value=1000.0,
                max_value=500_000.0,
                value=float(kt.max_annual_co2_ton),
                step=500.0,
                format="%.0f",
                key=f"inp_kpi6_{rev}",
            )
            st.markdown(
                _kpi_comp_bar_html(float(k6), rkt.max_annual_co2_ton, rkt.max_annual_co2_ton * 1.4, f"{fmt_id_num(float(k6), 0)} t"),
                unsafe_allow_html=True,
            )
            st.markdown(_def_hint(f"≤ {fmt_id_num(rkt.max_annual_co2_ton, 0)} t CO₂/thn", abs(float(k6) - rkt.max_annual_co2_ton) > 1e-3), unsafe_allow_html=True)
            st.markdown(
                '<div class="inp-formula-box" style="margin-top:16px;margin-bottom:0;">'
                '<b>Catatan audit D-04:</b> KPI 5 menegakkan batas total jaringan (5a) sekaligus batas per pelabuhan 3TP (5b) dan non-3TP (5c) secara bersamaan.</div>',
                unsafe_allow_html=True,
            )

    # Row 4: KPI 7 | KPI 8
    r4l, r4r = st.columns(2)
    with r4l:
        with st.container(border=True):
            mod = abs(kt.max_emission_intensity_kg_per_teu_km - rkt.max_emission_intensity_kg_per_teu_km) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 7</span><span class="inp-kpi-title">Intensitas Emisi</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≤ Maks</span></div></div>',
                unsafe_allow_html=True,
            )
            k7 = st.number_input(
                "Batas kg CO₂/TEU-km",
                min_value=0.05,
                max_value=5.0,
                value=float(kt.max_emission_intensity_kg_per_teu_km),
                step=0.01,
                format="%.3f",
                key=f"inp_kpi7_{rev}",
            )
            st.markdown(
                _kpi_comp_bar_html(float(k7), rkt.max_emission_intensity_kg_per_teu_km, rkt.max_emission_intensity_kg_per_teu_km * 1.6, f"{fmt_id_num(float(k7), 3)} kg"),
                unsafe_allow_html=True,
            )
            st.markdown(_def_hint(f"≤ {fmt_id_num(rkt.max_emission_intensity_kg_per_teu_km, 2)} kg/TEU-km", abs(float(k7) - rkt.max_emission_intensity_kg_per_teu_km) > 1e-6), unsafe_allow_html=True)
    with r4r:
        with st.container(border=True):
            mod = abs(kt.max_one_way_transit_days - rkt.max_one_way_transit_days) > 1e-6
            st.markdown(
                f'<div class="inp-kpi-top"><div style="display:flex;align-items:center;gap:8px;">'
                f'<span class="inp-kpi-id">KPI 8</span><span class="inp-kpi-title">Waktu Transit Sekali Jalan</span></div>'
                f'<div style="display:flex;gap:5px;">{_pill_mod("Diubah") if mod else ""}<span class="inp-kpi-dir">≤ Maks</span></div></div>',
                unsafe_allow_html=True,
            )
            k8 = st.number_input(
                "Batas hari",
                min_value=1.0,
                max_value=60.0,
                value=float(kt.max_one_way_transit_days),
                step=0.5,
                format="%.1f",
                key=f"inp_kpi8_{rev}",
            )
            st.markdown(
                _kpi_comp_bar_html(float(k8), rkt.max_one_way_transit_days, rkt.max_one_way_transit_days * 1.6, f"{fmt_id_num(float(k8), 1)} hr"),
                unsafe_allow_html=True,
            )
            st.markdown(_def_hint(f"≤ {fmt_id_num(rkt.max_one_way_transit_days, 1)} hari", abs(float(k8) - rkt.max_one_way_transit_days) > 1e-6), unsafe_allow_html=True)

    sync_ports = st.checkbox(
        "Sinkronkan batas minimum per pelabuhan saat KPI 5b atau 5c diubah",
        value=True,
        key=f"chk_sync_kpi5_ports_{rev}",
    )
    b1, b2 = st.columns(2)
    if b1.button("Apply KPI Target Changes", type="primary", width="stretch", key=f"btn_apply_kpis_{rev}"):
        try:
            new_kt = KPITargets(
                max_cost_per_teu_idr_m=float(k1),
                max_annual_cost_idr_m=float(k2_b) * 1000.0,
                min_total_slot_util=float(k3_pct) / 100.0,
                min_return_slot_util=float(k4_pct) / 100.0,
                min_total_demand_fulfillment=float(k5_tot) / 100.0,
                min_3tp_port_fulfillment=float(k5_3tp) / 100.0,
                min_other_port_fulfillment=float(k5_oth) / 100.0,
                max_annual_co2_ton=float(k6),
                max_emission_intensity_kg_per_teu_km=float(k7),
                max_one_way_transit_days=float(k8),
            )
            updated = apply_kpi_target_updates(ds, new_kt, sync_port_floors=sync_ports)
            apply_active_dataset(updated)
            st.success("Target 8 KPI diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)

    if b2.button("Pulihkan Target Casebook", width="stretch", key=f"btn_restore_kpis_{rev}"):
        updated = apply_kpi_target_updates(ds, rkt, sync_port_floors=True)
        apply_active_dataset(updated)
        st.toast("Target 8 KPI dikembalikan ke nilai Casebook LNC 2027.")
        st.rerun()


def _render_tab_i_reference() -> None:
    ds = get_dataset()
    ref_base = get_reference_baseline_evaluation(st.session_state.fuel_rate_mode)
    act_base, _, note = get_baseline_evaluation_status(st.session_state.fuel_rate_mode)

    st.markdown(
        f'<div class="inp-ro-banner">'
        f'<div><b style="color:#0F2C40;">Referensi Baseline Resmi (R1 L@14 kn 1x/mgg + R7 M@12 kn 1x/mgg)</b>'
        f'<div class="inp-meta-note">Dijaga tetap sebagai pembanding lintas skenario. Seluruh data pada tab ini bersifat baca saja.</div></div>'
        f'{_pill_lock("🔒 Referensi Terkunci · Hanya Baca")}'
        f'</div>',
        unsafe_allow_html=True,
    )
    if note:
        st.markdown(f'<div class="inp-alert-sand">{_esc(note)}</div>', unsafe_allow_html=True)

    # Card 1: Official Baseline vs Active comparison HTML table with micro-bars & delta pills
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Perbandingan Baseline Resmi vs Dataset Aktif",
                exception_html=_pill_lock(),
            ),
            unsafe_allow_html=True,
        )
        metrics = [
            ("Biaya per TEU (Rp jt/TEU)", ref_base.cost_per_teu_idr_m, act_base.cost_per_teu_idr_m, 2, "Rp "),
            ("Total Biaya Operasi (Rp M/thn)", ref_base.annual_total_cost_idr_m / 1000.0, act_base.annual_total_cost_idr_m / 1000.0, 2, "Rp "),
            ("Pendapatan Freight (Rp M/thn)", ref_base.annual_revenue_idr_m / 1000.0, act_base.annual_revenue_idr_m / 1000.0, 2, "Rp "),
            ("Konsumsi BBM (t/thn)", ref_base.annual_fuel_ton, act_base.annual_fuel_ton, 1, ""),
            ("Emisi CO₂ (t/thn)", ref_base.annual_co2_ton, act_base.annual_co2_ton, 1, ""),
            ("Intensitas Emisi (kg CO₂/TEU-km)", ref_base.emission_intensity_kg_per_teu_km, act_base.emission_intensity_kg_per_teu_km, 3, ""),
            ("Utilisasi Slot Total (%)", ref_base.total_slot_util_pct, act_base.total_slot_util_pct, 1, ""),
            ("Utilisasi Slot Arah Balik (%)", ref_base.return_slot_util_pct, act_base.return_slot_util_pct, 1, ""),
            ("Volume Terangkut (TEU/mgg)", ref_base.weekly_shipped_teu, act_base.weekly_shipped_teu, 0, ""),
        ]
        m_rows = []
        for lbl, rv, av, dec, pref in metrics:
            diff = av - rv
            is_mod = abs(diff) > max(1e-6, abs(rv) * 1e-4)
            max_v = max(abs(rv), abs(av), 1e-6)
            w_pct = max(4.0, min(100.0, (abs(av) / (max_v * 1.1)) * 100.0))
            r_pct = max(4.0, min(96.0, (abs(rv) / (max_v * 1.1)) * 100.0))
            bar_c = "#E8BD55" if is_mod else "#2FB8B7"
            dpill = _pill_mod(fmt_id_num(diff, dec, signed=True)) if is_mod else '<span style="color:#4E6778;">Sama</span>'
            m_rows.append(
                f'<tr class="{"inp-row-mod" if is_mod else ""}">'
                f'<td style="font-weight:600;">{_esc(lbl)}</td>'
                f'<td class="num" style="color:#4E6778;">{pref}{fmt_id_num(rv, dec)}</td>'
                f'<td class="num" style="font-weight:700;">{pref}{fmt_id_num(av, dec)}</td>'
                f'<td style="min-width:140px;">'
                f'<div class="inp-bar-track" style="height:8px;">'
                f'<div class="inp-bar-fill" style="width:{w_pct:.1f}%;background:{bar_c};"></div>'
                f'<div class="inp-bar-marker" style="left:calc({r_pct:.1f}% - 1px);"></div>'
                f'</div></td>'
                f'<td class="num">{dpill}</td>'
                f'</tr>'
            )
        comp_html = (
            '<div class="inp-tbl-wrap"><table class="inp-tbl">'
            '<thead><tr><th>Metrik</th><th class="num">Casebook Resmi</th><th class="num">Dataset Aktif</th>'
            '<th>Perbandingan</th><th class="num">Selisih</th></tr></thead>'
            f'<tbody>{"".join(m_rows)}</tbody></table></div>'
        )
        st.markdown(comp_html, unsafe_allow_html=True)

    # Card 2: Color-coded 9x9 Distance Heatmap (nm)
    with st.container(border=True):
        st.markdown(
            render_card_header(
                "Matriks jarak laut (nm)",
                meta="Tabel D.2 · Simetris 9×9",
                exception_html=_pill_lock(),
            ),
            unsafe_allow_html=True,
        )
        st.markdown(_render_distance_heatmap_html(ds), unsafe_allow_html=True)

    with st.expander("Rumus Lampiran 2 & catatan audit (D-01 sampai D-06)", expanded=False):
        formulas = [
            ("1. Jarak Rute", "L(r) = Σ d(u,w);  L_RT(r) = 2 × L(r)"),
            ("2. Durasi Pulang-Pergi", "T(r,k,v) = [2L(r)/v + Σ n_r(p)·h(k,p)] / 24 hari"),
            ("3. Jumlah Kapal Wajib", "N(r) = ⌈T(r) × f / 7⌉ (khusus per rute)"),
            ("4. Transit Sekali Jalan", "T_1w(r,k,v) = [L(r)/v + Σ h(k,p)] / 24 ≤ T_maks"),
            ("5. BBM & Emisi CO₂", "F_RT = (2L/v/24)·φ_laut(k,v) + (Σ n·h/24)·φ_pel(k); Tahunan = F_RT × f × W"),
            ("6. Biaya Armada", "D_thn × Σ [n_own·c_own + n_cht·c_cht + λ_lay·n_lay·c_own]"),
            ("7. Port Call & TS", "Biaya call dasar × faktor_p; muatan TS = 2·c_h(hub) + surcharge_TS"),
            ("8. KPI 1–8", "Dihitung dinamis dari parameter & target KPI pada dataset aktif"),
        ]
        f_items = "".join(
            f'<div class="inp-fitem"><div style="font-weight:700;color:#0F2C40;margin-bottom:2px;">{_esc(t)}</div>'
            f'<div class="inp-formula-code">{_esc(eq)}</div></div>'
            for t, eq in formulas
        )
        st.markdown(f'<div class="inp-fgrid">{f_items}</div>', unsafe_allow_html=True)

        issues = [
            ("D-01", "Tabel D.5a & D.10a", "Power-law BBM laut mereproduksi baseline (18.068 t BBM, 56.264 t CO₂) akurat 0,000%; Tabel D.5a membulatkan 2 desimal (+1,54 t/thn)."),
            ("D-02", "Lampiran 2 #15", "Penyebut menyertakan faktor 52 di dalam kurung untuk mereproduksi intensitas baseline 0,711 kg CO₂/TEU-km."),
            ("D-03", "Bagian D.3 (Peak)", "Aturan Decimal ROUND_HALF_UP tepat mereproduksi 708 (Low) dan 953 (Peak) TEU/mgg."),
            ("D-04", "Bagian D.9 vs C.1", "KPI 5 menegakkan batas total jaringan sekaligus batas per pelabuhan 3TP dan non-3TP."),
            ("D-05", "Lampiran 2 #13", "Penyebut utilisasi slot memakai kapasitas nominal 100% kapal per arah leg rute."),
            ("D-06", "Editorial", "Typo keterangan judul tabel pada Casebook tidak memengaruhi perhitungan matematis."),
        ]
        i_rows = "".join(
            f'<tr>'
            f'<td><span class="inp-pill inp-pill-lock">{_esc(cid)}</span></td>'
            f'<td style="font-weight:600;white-space:nowrap;">{_esc(loc)}</td>'
            f'<td style="color:#334E60;">{_esc(desc)}</td>'
            f'</tr>'
            for cid, loc, desc in issues
        )
        audit_html = (
            '<div class="inp-tbl-wrap"><table class="inp-tbl">'
            '<thead><tr><th>ID</th><th>Lokasi</th><th>Catatan Audit</th></tr></thead>'
            f'<tbody>{i_rows}</tbody></table></div>'
        )
        st.markdown(audit_html, unsafe_allow_html=True)


def render_input_data() -> None:
    """Render Input Data & Asumsi page (zero animations, Ocean Teal × Golden Sand)."""
    st.markdown(_INPUT_SCOPED_CSS, unsafe_allow_html=True)
    render_page_banner("Input Data & Asumsi", "", breadcrumb="Input Data")

    rev = int(st.session_state.get("dataset_revision_counter", 0))
    _sync_pending_drafts(rev)

    _render_dataset_governance_bar()

    tabs = st.tabs(
        [
            "1  Demand",
            "2  Ports",
            "3  Fleet",
            "4  Vessels",
            "5  Financial",
            "6  Environmental",
            "7  Constraints",
            "8  KPI Targets",
            "9  Reference & Assumptions",
        ]
    )

    with tabs[0]:
        _render_tab_a_demand(rev)
    with tabs[1]:
        _render_tab_b_ports(rev)
    with tabs[2]:
        _render_tab_c_fleet(rev)
    with tabs[3]:
        _render_tab_d_vessels(rev)
    with tabs[4]:
        _render_tab_e_financial(rev)
    with tabs[5]:
        _render_tab_f_environmental(rev)
    with tabs[6]:
        _render_tab_g_constraints(rev)
    with tabs[7]:
        _render_tab_h_kpi_targets(rev)
    with tabs[8]:
        _render_tab_i_reference()
