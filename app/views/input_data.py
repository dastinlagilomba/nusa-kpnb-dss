"""Input Data & Parameters — Comprehensive Dynamic Data Management & Casebook Baseline."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import streamlit as st

from app.components.kpi_cards import render_page_banner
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
    KPITargets,
    apply_kpi_target_updates,
    diff_datasets,
    diff_kpi_targets,
    export_dataset_to_excel_bytes,
    import_dataset_from_excel_bytes,
)
from kpnb.dataset_manager import assert_valid_dataset, recompute_vessel_speed_options


def _show_validation_error(exc: Exception) -> None:
    if isinstance(exc, DatasetValidationError):
        st.error("Validasi gagal, perubahan tidak diterapkan:")
        for err in exc.errors:
            st.markdown(f"- {err}")
    else:
        st.error(f"Perubahan tidak dapat diterapkan: {exc}")


def _render_dataset_governance_bar() -> None:
    """Top control strip: active dataset status, Reset, Save, Library Manager, Excel Export/Import."""
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    lib = st.session_state.dataset_library
    ds_name = st.session_state.active_dataset_name
    ds_ver = st.session_state.active_dataset_version
    modified = is_active_dataset_modified()
    changes = diff_datasets(ref_ds, ds) if modified else []

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([2.0, 1.0, 1.05, 1.35])
        with c1:
            if modified:
                st.markdown(f"**Custom Dataset: {ds_name}**")
                st.caption(f"{len(changes)} parameter berbeda dari Casebook LNC 2027.")
            else:
                st.markdown("**Casebook LNC 2027**")
                st.caption("Data acuan resmi aktif. Ubah tab di bawah untuk menguji asumsi baru.")
        with c2:
            st.markdown(
                f'<div class="nusa-stat-card" style="padding:10px 12px;min-height:74px;">'
                f'<div class="nusa-stat-lbl">Demand mingguan</div>'
                f'<div class="nusa-stat-val">{sum(ds.demand_base.values()):,} TEU</div>'
                f'<div class="nusa-stat-sub">Default {sum(ref_ds.demand_base.values()):,} TEU</div></div>',
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f'<div class="nusa-stat-card" style="padding:10px 12px;min-height:74px;">'
                f'<div class="nusa-stat-lbl">Harga BBM (HFO)</div>'
                f'<div class="nusa-stat-val">Rp {ds.params.fuel_price_idr_m_per_ton:.2f} jt</div>'
                f'<div class="nusa-stat-sub">Default Rp {ref_ds.params.fuel_price_idr_m_per_ton:.1f} jt/t</div></div>',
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
            st.caption(
                f"v{sel_snap.version}, hash {sel_snap.dataset_hash}"
                + (" (Referensi resmi terkunci)" if sel_snap.is_casebook_baseline else "")
            )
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
                ch_df = pd.DataFrame(
                    [
                        {
                            "Kategori": c.category,
                            "Parameter": c.parameter,
                            "Default Casebook": c.casebook_value,
                            "Nilai Aktif": c.active_value,
                            "Satuan": c.unit,
                        }
                        for c in changes
                    ]
                )
                st.dataframe(ch_df, width="stretch", hide_index=True)


def _render_tab_a_demand(rev: int) -> None:
    from app.components.kpi_cards import render_nusa_stat_strip

    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Permintaan mingguan & pengali skenario")

    m1, m2, m3, m4 = st.columns(4)
    mult_low = m1.number_input(
        f"Low demand (default {ref_ds.scenario_multipliers.low:.2f}x)",
        min_value=0.05,
        max_value=5.0,
        value=float(ds.scenario_multipliers.low),
        step=0.05,
        format="%.2f",
        key=f"inp_mult_low_{rev}",
    )
    mult_base = m2.number_input(
        f"Base demand (default {ref_ds.scenario_multipliers.base:.2f}x)",
        min_value=0.05,
        max_value=5.0,
        value=float(ds.scenario_multipliers.base),
        step=0.05,
        format="%.2f",
        key=f"inp_mult_base_{rev}",
    )
    mult_peak = m3.number_input(
        f"Peak demand (default {ref_ds.scenario_multipliers.peak:.2f}x)",
        min_value=0.05,
        max_value=5.0,
        value=float(ds.scenario_multipliers.peak),
        step=0.05,
        format="%.2f",
        key=f"inp_mult_peak_{rev}",
    )
    mult_ret = m4.number_input(
        f"Muatan balik (default {ref_ds.scenario_multipliers.return_plus_50:.2f}x)",
        min_value=0.05,
        max_value=5.0,
        value=float(ds.scenario_multipliers.return_plus_50),
        step=0.05,
        format="%.2f",
        key=f"inp_mult_ret_{rev}",
    )

    st.markdown("#### Matriks permintaan OD (TEU/minggu)")
    v_left, v_right = st.columns([1.8, 1.2])
    with v_left:
        edit_mode = st.radio(
            "Tampilan editor",
            options=["Matriks 9x9 Origin-Destination", "Tabel pasangan OD"],
            horizontal=True,
            key=f"rad_demand_view_{rev}",
        )
    with v_right:
        tot_dem = sum(ds.demand_base.values())
        ref_tot = sum(ref_ds.demand_base.values())
        st.markdown(
            f'<div style="text-align:right;padding-top:26px;font-size:var(--fs-sm);color:#4E6778;">'
            f'Total <b style="color:#0F2C40;">{tot_dem:,} TEU/mgg</b> (casebook {ref_tot:,}), {len(ds.od_pairs)} pasangan OD</div>',
            unsafe_allow_html=True,
        )

    if edit_mode.startswith("Tabel"):
        od_rows = []
        for o, d in ds.od_pairs:
            def_q = ref_ds.demand_base.get((o, d), 0)
            cur_q = ds.demand_base[(o, d)]
            od_rows.append(
                {
                    "Origin": o,
                    "Destination": d,
                    "Direction": "Westbound (Return)" if ds.is_westbound_return_od(o, d) else "Eastbound / Intra-Hub",
                    "Default (TEU/wk)": def_q,
                    "Weekly Demand (TEU/wk)": cur_q,
                    "Delta vs Default": cur_q - def_q,
                }
            )
        edited_od = st.data_editor(
            pd.DataFrame(od_rows),
            width="stretch",
            hide_index=True,
            disabled=["Origin", "Destination", "Direction", "Default (TEU/wk)", "Delta vs Default"],
            column_config={
                "Weekly Demand (TEU/wk)": st.column_config.NumberColumn(
                    "Weekly Demand (TEU/wk)",
                    min_value=0,
                    max_value=10000,
                    step=1,
                    format="%d",
                ),
            },
            key=f"ed_od_table_{rev}",
        )
        new_demand_map = {
            (str(r["Origin"]), str(r["Destination"])): int(round(float(r["Weekly Demand (TEU/wk)"])))
            for _, r in edited_od.iterrows()
        }
    else:
        mat_data = {
            d: [int(ds.demand_base.get((o, d), 0)) for o in ds.port_order]
            for d in ds.port_order
        }
        mat_df = pd.DataFrame(mat_data, index=list(ds.port_order))
        edited_mat = st.data_editor(
            mat_df,
            width="stretch",
            key=f"ed_od_matrix_{rev}",
        )
        new_demand_map = dict(ds.demand_base)
        for o in ds.port_order:
            for d in ds.port_order:
                val = int(round(float(edited_mat.loc[o, d])))
                if (o, d) in ds.demand_base:
                    new_demand_map[(o, d)] = val
                elif val > 0:
                    new_demand_map[(o, d)] = val

    preview_sm = DemandScenarioMultipliers(
        low=float(mult_low),
        base=float(mult_base),
        peak=float(mult_peak),
        return_plus_50=float(mult_ret),
    )
    preview_ds = replace(ds, demand_base=new_demand_map, scenario_multipliers=preview_sm)
    st.markdown(
        render_nusa_stat_strip(
            [
                ("Preview Low", f"{int(sum(preview_ds.get_scenario_demand('low').values())):,} TEU", "per minggu", ""),
                ("Preview Base", f"{int(sum(preview_ds.get_scenario_demand('base').values())):,} TEU", "per minggu", ""),
                ("Preview Peak", f"{int(sum(preview_ds.get_scenario_demand('peak').values())):,} TEU", "per minggu", ""),
                ("Preview Return", f"{int(sum(preview_ds.get_scenario_demand('return_plus_50').values())):,} TEU", "per minggu", ""),
            ]
        ),
        unsafe_allow_html=True,
    )

    if st.button("Apply Demand Data Changes", type="primary", key=f"btn_apply_demand_{rev}"):
        try:
            apply_active_dataset(preview_ds)
            st.success("Matriks permintaan dan pengali skenario diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_b_ports(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Data pelabuhan")

    p_rows = []
    for code in ds.port_order:
        p = ds.ports[code]
        p_rows.append(
            {
                "Code": p.code,
                "Name": p.name,
                "Class": p.port_class,
                "Region": p.region,
                "Role": p.role,
                "3TP Priority": bool(p.is_3tp),
                "Nominal Prod (TEU/hr)": int(p.nominal_productivity_teu_per_hour),
                "Handling Cost (Rp M/move)": float(p.handling_cost_idr_m),
                "Call Cost Mult (x)": float(p.port_call_cost_factor),
                "Min Calls/wk": int(p.min_calls_per_week),
                "Min Fulfill (%)": float(p.min_demand_fulfillment_pct),
                "Transship Allowed": bool(p.transshipment_allowed),
                "Yard Cap (TEU/wk)": float(p.transshipment_yard_limit) if p.transshipment_yard_limit is not None else 0.0,
            }
        )

    edited_ports = st.data_editor(
        pd.DataFrame(p_rows),
        width="stretch",
        hide_index=True,
        disabled=["Code"],
        column_config={
            "Role": st.column_config.SelectboxColumn("Role", options=["main_hub", "hub", "spoke"]),
            "Nominal Prod (TEU/hr)": st.column_config.NumberColumn("Nominal Prod (TEU/hr)", min_value=1, max_value=500, step=1),
            "Handling Cost (Rp M/move)": st.column_config.NumberColumn("Handling Cost (Rp M/move)", min_value=0.0, max_value=50.0, step=0.05, format="%.2f"),
            "Call Cost Mult (x)": st.column_config.NumberColumn("Call Cost Mult (x)", min_value=0.1, max_value=10.0, step=0.05, format="%.2f"),
            "Min Calls/wk": st.column_config.NumberColumn("Min Calls/wk", min_value=0, max_value=14, step=1),
            "Min Fulfill (%)": st.column_config.NumberColumn("Min Fulfill (%)", min_value=0.0, max_value=100.0, step=1.0, format="%.1f"),
            "Yard Cap (TEU/wk)": st.column_config.NumberColumn(
                "Yard Cap (TEU/wk)",
                min_value=0.0,
                max_value=5000.0,
                step=10.0,
                format="%.0f",
                help="Active only when Transship Allowed is checked.",
            ),
        },
        key=f"ed_ports_table_{rev}",
    )

    st.markdown("#### Waktu sandar per singgah (jam, Tabel D.6)")
    st.caption("Kosongkan sel jika kelas kapal dilarang bersandar di pelabuhan tersebut (contoh: kelas L di TRB).")
    h_rows = []
    for k in ("S", "M", "L"):
        row = {"Vessel Type": k}
        for pcode in ds.port_order:
            val = ds.port_handling_hours.get((k, pcode))
            row[pcode] = float(val) if val is not None else None
        h_rows.append(row)
    edited_hours = st.data_editor(
        pd.DataFrame(h_rows),
        width="stretch",
        hide_index=True,
        disabled=["Vessel Type"],
        key=f"ed_handling_hours_{rev}",
    )

    with st.expander("View Official Casebook Default Port Values (Tabel D.1 & D.6)", expanded=False):
        def_rows = [
            {
                "Code": p.code,
                "Handling (Rp M)": p.handling_cost_idr_m,
                "Call Mult": p.port_call_cost_factor,
                "Min Calls": p.min_calls_per_week,
                "Min Fulfill %": p.min_demand_fulfillment_pct,
                "Transship": "Yes" if p.transshipment_allowed else "No",
                "Yard Cap": f"{p.transshipment_yard_limit:.0f}" if p.transshipment_yard_limit else "—",
                "Hrs (S/M/L)": "/".join(
                    str(ref_ds.port_handling_hours[(k, p.code)]) if ref_ds.port_handling_hours[(k, p.code)] is not None else "—"
                    for k in ("S", "M", "L")
                ),
            }
            for p in ref_ds.ports.values()
        ]
        st.dataframe(pd.DataFrame(def_rows), width="stretch", hide_index=True)

    if st.button("Apply Port Data Changes", type="primary", key=f"btn_apply_ports_{rev}"):
        try:
            new_ports = {}
            for _, r in edited_ports.iterrows():
                code = str(r["Code"])
                old_p = ds.ports[code]
                ts_ok = bool(r["Transship Allowed"])
                ycap = float(r["Yard Cap (TEU/wk)"]) if ts_ok else None
                new_ports[code] = replace(
                    old_p,
                    name=str(r["Name"]).strip(),
                    port_class=str(r["Class"]).strip(),
                    region=str(r["Region"]).strip(),
                    role=str(r["Role"]).strip(),
                    is_3tp=bool(r["3TP Priority"]),
                    nominal_productivity_teu_per_hour=int(round(float(r["Nominal Prod (TEU/hr)"]))),
                    handling_cost_idr_m=float(r["Handling Cost (Rp M/move)"]),
                    port_call_cost_factor=float(r["Call Cost Mult (x)"]),
                    min_calls_per_week=int(round(float(r["Min Calls/wk"]))),
                    min_demand_fulfillment_pct=float(r["Min Fulfill (%)"]),
                    transshipment_allowed=ts_ok,
                    transshipment_yard_limit=ycap,
                )

            new_hours = {}
            for _, r in edited_hours.iterrows():
                vk = str(r["Vessel Type"])
                for pcode in ds.port_order:
                    v = r[pcode]
                    new_hours[(vk, pcode)] = None if pd.isna(v) else int(round(float(v)))

            candidate = replace(ds, ports=new_ports, port_handling_hours=new_hours)
            apply_active_dataset(candidate)
            st.success("Port characteristics, handling costs, transshipment limits, and berth hours updated.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_c_fleet(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Data armada & biaya harian")

    f_rows = []
    for k in ("S", "M", "L"):
        v = ds.vessels[k]
        rv = ref_ds.vessels[k]
        f_rows.append(
            {
                "Type": k,
                "Class": v.name,
                "Default Owned": rv.owned_fleet_count,
                "Owned Count (vessels)": v.owned_fleet_count,
                "Default Max Charter": rv.max_charter_count,
                "Max Charter (vessels)": v.max_charter_count,
                "Default Owned Cost (Rp M/d)": rv.owned_fixed_cost_idr_m_per_day,
                "Owned Fixed Cost (Rp M/day)": v.owned_fixed_cost_idr_m_per_day,
                "Default Charter Rate (Rp M/d)": rv.charter_cost_idr_m_per_day,
                "Charter Rate (Rp M/day)": v.charter_cost_idr_m_per_day,
            }
        )

    edited_fleet = st.data_editor(
        pd.DataFrame(f_rows),
        width="stretch",
        hide_index=True,
        disabled=["Type", "Class", "Default Owned", "Default Max Charter", "Default Owned Cost (Rp M/d)", "Default Charter Rate (Rp M/d)"],
        column_config={
            "Owned Count (vessels)": st.column_config.NumberColumn("Owned Count (vessels)", min_value=0, max_value=50, step=1),
            "Max Charter (vessels)": st.column_config.NumberColumn("Max Charter (vessels)", min_value=0, max_value=50, step=1),
            "Owned Fixed Cost (Rp M/day)": st.column_config.NumberColumn("Owned Fixed Cost (Rp M/day)", min_value=0.0, max_value=5000.0, step=5.0, format="%.1f"),
            "Charter Rate (Rp M/day)": st.column_config.NumberColumn("Charter Rate (Rp M/day)", min_value=0.0, max_value=5000.0, step=5.0, format="%.1f"),
        },
        key=f"ed_fleet_table_{rev}",
    )

    c1, c2 = st.columns([1.2, 2.0])
    layup_pct = c1.number_input(
        f"Biaya lay-up (% biaya tetap milik, default {100.0*ref_ds.params.layup_cost_fraction:.0f}%)",
        min_value=0.0,
        max_value=100.0,
        value=round(100.0 * ds.params.layup_cost_fraction, 2),
        step=1.0,
        format="%.1f",
        key=f"inp_layup_pct_{rev}",
    )
    c2.markdown(
        f'<div style="padding-top:28px;font-size:var(--fs-sm);color:#4E6778;">'
        f'Total tersedia: <b style="color:#0F2C40;">{sum(int(r["Owned Count (vessels)"]) for _, r in edited_fleet.iterrows())} kapal milik</b>, '
        f'maks <b style="color:#0F2C40;">{sum(int(r["Max Charter (vessels)"]) for _, r in edited_fleet.iterrows())} charter</b>.</div>',
        unsafe_allow_html=True,
    )

    if st.button("Apply Fleet Data Changes", type="primary", key=f"btn_apply_fleet_{rev}"):
        try:
            new_vessels = dict(ds.vessels)
            for _, r in edited_fleet.iterrows():
                k = str(r["Type"])
                new_vessels[k] = replace(
                    ds.vessels[k],
                    owned_fleet_count=int(round(float(r["Owned Count (vessels)"]))),
                    max_charter_count=int(round(float(r["Max Charter (vessels)"]))),
                    owned_fixed_cost_idr_m_per_day=float(r["Owned Fixed Cost (Rp M/day)"]),
                    charter_cost_idr_m_per_day=float(r["Charter Rate (Rp M/day)"]),
                )
            new_params = replace(ds.params, layup_cost_fraction=float(layup_pct) / 100.0)
            apply_active_dataset(replace(ds, vessels=new_vessels, params=new_params))
            st.success("Data armada diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_d_vessels(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Spesifikasi kapal")

    v_rows = []
    for k in ("S", "M", "L"):
        v = ds.vessels[k]
        rv = ref_ds.vessels[k]
        v_rows.append(
            {
                "Type": k,
                "Default Cap (TEU)": rv.capacity_teu,
                "Capacity (TEU)": v.capacity_teu,
                "Default Max Spd (kn)": rv.max_speed_kn,
                "Max Speed (kn)": v.max_speed_kn,
                "Ref Speed (kn)": v.reference_speed_kn,
                "Ref Sea Fuel (t/day)": v.reference_fuel_tpd,
                "Fuel at Port (t/day)": v.fuel_at_port_tpd,
                "Default Call Cost (Rp M)": rv.base_port_call_cost_idr_m,
                "Base Port Call Cost (Rp M)": v.base_port_call_cost_idr_m,
            }
        )

    edited_vessels = st.data_editor(
        pd.DataFrame(v_rows),
        width="stretch",
        hide_index=True,
        disabled=["Type", "Default Cap (TEU)", "Default Max Spd (kn)", "Default Call Cost (Rp M)"],
        column_config={
            "Capacity (TEU)": st.column_config.NumberColumn("Capacity (TEU)", min_value=10, max_value=20000, step=10),
            "Max Speed (kn)": st.column_config.NumberColumn("Max Speed (kn)", min_value=5.0, max_value=30.0, step=0.5, format="%.1f"),
            "Ref Speed (kn)": st.column_config.NumberColumn("Ref Speed (kn)", min_value=5.0, max_value=30.0, step=0.5, format="%.1f"),
            "Ref Sea Fuel (t/day)": st.column_config.NumberColumn("Ref Sea Fuel (t/day)", min_value=0.5, max_value=200.0, step=0.5, format="%.2f"),
            "Fuel at Port (t/day)": st.column_config.NumberColumn("Fuel at Port (t/day)", min_value=0.0, max_value=50.0, step=0.1, format="%.2f"),
            "Base Port Call Cost (Rp M)": st.column_config.NumberColumn("Base Port Call Cost (Rp M)", min_value=0.0, max_value=1000.0, step=1.0, format="%.1f"),
        },
        key=f"ed_vessel_specs_{rev}",
    )

    st.markdown("#### Pilihan kecepatan & konsumsi BBM di laut (ton/hari)")
    spd_rows = []
    for k in ("S", "M", "L"):
        for opt in ds.vessels[k].speed_options:
            spd_rows.append(
                {
                    "Vessel Type": k,
                    "Permitted Speed (kn)": opt.speed_kn,
                    "Sea Fuel (t/day)": opt.fuel_at_sea_table_tpd,
                    "Power-Law Exact (t/day)": round(opt.fuel_at_sea_powerlaw_tpd, 4),
                }
            )
    edited_speeds = st.data_editor(
        pd.DataFrame(spd_rows),
        width="stretch",
        hide_index=True,
        num_rows="dynamic",
        disabled=["Power-Law Exact (t/day)"],
        column_config={
            "Vessel Type": st.column_config.SelectboxColumn("Vessel Type", options=["S", "M", "L"], required=True),
            "Permitted Speed (kn)": st.column_config.NumberColumn("Permitted Speed (kn)", min_value=4.0, max_value=30.0, step=0.5, format="%.1f", required=True),
            "Sea Fuel (t/day)": st.column_config.NumberColumn("Sea Fuel (t/day)", min_value=0.5, max_value=250.0, step=0.1, format="%.2f", required=True),
        },
        key=f"ed_vessel_speeds_{rev}",
    )
    recalc_pl = st.checkbox(
        f"Recalculate all speed rows' sea fuel from Reference Speed/Fuel using exponent α = {ds.params.speed_fuel_exponent:.2f}",
        value=False,
        key=f"chk_recalc_pl_{rev}",
        help="Check this if you changed Reference Speed or Reference Sea Fuel and want every speed option recomputed via f_ref * (v / v_ref)^α.",
    )

    if st.button("Apply Vessel Specification Changes", type="primary", key=f"btn_apply_vessels_{rev}"):
        try:
            rows_by_v: dict[str, list[tuple[float, float]]] = {"S": [], "M": [], "L": []}
            for _, sr in edited_speeds.iterrows():
                if pd.isna(sr["Vessel Type"]) or pd.isna(sr["Permitted Speed (kn)"]) or pd.isna(sr["Sea Fuel (t/day)"]):
                    continue
                vk = str(sr["Vessel Type"]).strip()
                rows_by_v.setdefault(vk, []).append((float(sr["Permitted Speed (kn)"]), float(sr["Sea Fuel (t/day)"])))

            new_vessels = dict(ds.vessels)
            for _, r in edited_vessels.iterrows():
                k = str(r["Type"])
                prev_v = ds.vessels[k]
                new_ref_spd = float(r["Ref Speed (kn)"])
                new_ref_fuel = float(r["Ref Sea Fuel (t/day)"])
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
                    capacity_teu=int(round(float(r["Capacity (TEU)"]))),
                    max_speed_kn=float(r["Max Speed (kn)"]),
                    reference_speed_kn=new_ref_spd,
                    reference_fuel_tpd=new_ref_fuel,
                    speed_options=new_opts,
                    fuel_at_port_tpd=float(r["Fuel at Port (t/day)"]),
                    base_port_call_cost_idr_m=float(r["Base Port Call Cost (Rp M)"]),
                )
            apply_active_dataset(replace(ds, vessels=new_vessels))
            st.success("Vessel specifications, speed options, sea/port fuel rates, and port call costs updated.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_e_financial(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Parameter finansial & tarif freight")

    f1, f2, f3, f4 = st.columns(4)
    fuel_price = f1.number_input(
        f"Harga BBM (Rp jt/t, default {ref_ds.params.fuel_price_idr_m_per_ton:.1f})",
        min_value=0.0,
        max_value=100.0,
        value=float(ds.params.fuel_price_idr_m_per_ton),
        step=0.5,
        format="%.2f",
        key=f"inp_fin_fuel_{rev}",
    )
    ts_surcharge = f2.number_input(
        f"Surcharge TS (Rp jt/TEU, default {ref_ds.params.transshipment_surcharge_idr_m:.2f})",
        min_value=0.0,
        max_value=20.0,
        value=float(ds.params.transshipment_surcharge_idr_m),
        step=0.05,
        format="%.2f",
        key=f"inp_fin_ts_{rev}",
    )
    op_weeks = f3.number_input(
        f"Minggu operasi/thn (default {ref_ds.params.operating_weeks_per_year})",
        min_value=1,
        max_value=53,
        value=int(ds.params.operating_weeks_per_year),
        step=1,
        key=f"inp_fin_weeks_{rev}",
    )
    op_days = f4.number_input(
        f"Hari operasi/thn (default {ref_ds.params.operating_days_per_year})",
        min_value=1,
        max_value=366,
        value=int(ds.params.operating_days_per_year),
        step=1,
        key=f"inp_fin_days_{rev}",
    )

    st.markdown("#### Matriks tarif freight (Rp jt/TEU, Tabel D.4)")
    tar_rows = []
    for o, d in ds.od_pairs:
        def_t = ref_ds.tariff_idr_m.get((o, d), ds.tariff_idr_m[(o, d)])
        cur_t = ds.tariff_idr_m[(o, d)]
        tar_rows.append(
            {
                "Origin": o,
                "Destination": d,
                "Direct Distance (nm)": ds.distance_nm[(o, d)],
                "Default Tariff (Rp M/TEU)": def_t,
                "Active Tariff (Rp M/TEU)": cur_t,
                "Delta (Rp M/TEU)": round(cur_t - def_t, 2),
            }
        )
    edited_tar = st.data_editor(
        pd.DataFrame(tar_rows),
        width="stretch",
        hide_index=True,
        disabled=["Origin", "Destination", "Direct Distance (nm)", "Default Tariff (Rp M/TEU)", "Delta (Rp M/TEU)"],
        column_config={
            "Active Tariff (Rp M/TEU)": st.column_config.NumberColumn(
                "Active Tariff (Rp M/TEU)",
                min_value=0.0,
                max_value=200.0,
                step=0.25,
                format="%.2f",
            ),
        },
        key=f"ed_tariff_table_{rev}",
    )

    if st.button("Apply Financial Parameter Changes", type="primary", key=f"btn_apply_financial_{rev}"):
        try:
            new_tar = dict(ds.tariff_idr_m)
            for _, r in edited_tar.iterrows():
                new_tar[(str(r["Origin"]), str(r["Destination"]))] = float(r["Active Tariff (Rp M/TEU)"])
            new_params = replace(
                ds.params,
                fuel_price_idr_m_per_ton=float(fuel_price),
                transshipment_surcharge_idr_m=float(ts_surcharge),
                operating_weeks_per_year=int(op_weeks),
                operating_days_per_year=int(op_days),
            )
            apply_active_dataset(replace(ds, params=new_params, tariff_idr_m=new_tar))
            st.success("Parameter finansial dan tarif diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_f_environmental(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Parameter lingkungan & konsumsi BBM")

    e1, e2, e3 = st.columns(3)
    co2_factor = e1.number_input(
        f"Faktor emisi CO₂ (t/t BBM, default {ref_ds.params.co2_emission_factor_ton_per_ton:.3f})",
        min_value=0.0,
        max_value=10.0,
        value=float(ds.params.co2_emission_factor_ton_per_ton),
        step=0.01,
        format="%.3f",
        key=f"inp_env_co2_{rev}",
    )
    speed_exp = e2.number_input(
        f"Eksponen kecepatan-BBM α (default {ref_ds.params.speed_fuel_exponent:.2f})",
        min_value=0.5,
        max_value=5.0,
        value=float(ds.params.speed_fuel_exponent),
        step=0.1,
        format="%.2f",
        key=f"inp_env_exp_{rev}",
    )
    nm_km = e3.number_input(
        f"Konversi km/nm (default {ref_ds.params.nm_to_km_conversion:.3f})",
        min_value=0.5,
        max_value=5.0,
        value=float(ds.params.nm_to_km_conversion),
        step=0.001,
        format="%.3f",
        key=f"inp_env_nm_{rev}",
    )

    fuel_conv = st.selectbox(
        "Metode perhitungan BBM laut",
        options=[FuelRateMode.POWER_LAW.value, FuelRateMode.TABLE_D5A.value],
        index=0 if st.session_state.fuel_rate_mode == FuelRateMode.POWER_LAW.value else 1,
        format_func=lambda x: "Exact Power Law f_ref*(v/v_ref)^α (sesuai baseline 18.068 t)" if x == "power_law" else "Nilai pembulatan Tabel D.5a (2 desimal)",
        key=f"sel_env_fuel_mode_{rev}",
    )
    propagate_exp = st.checkbox(
        "Hitung ulang konsumsi BBM laut saat eksponen α diubah",
        value=True,
        key=f"chk_env_prop_exp_{rev}",
    )

    if st.button("Apply Environmental Parameter Changes", type="primary", key=f"btn_apply_env_{rev}"):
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
            st.success("Parameter lingkungan diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_g_constraints(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()

    st.subheader("Batasan operasional jaringan")

    c1, c2, c3 = st.columns(3)
    max_transit = c1.number_input(
        f"Batas transit sekali jalan (hari, default {ref_ds.kpi_targets.max_one_way_transit_days:.1f})",
        min_value=1.0,
        max_value=60.0,
        value=float(ds.kpi_targets.max_one_way_transit_days),
        step=0.5,
        format="%.1f",
        key=f"inp_con_transit_{rev}",
    )
    max_slot_pct = c2.number_input(
        f"Batas isi slot per leg (%, default {100.0*ref_ds.params.max_slot_utilization_fraction:.0f}%)",
        min_value=10.0,
        max_value=100.0,
        value=round(100.0 * ds.params.max_slot_utilization_fraction, 1),
        step=1.0,
        format="%.1f",
        key=f"inp_con_slot_{rev}",
    )
    freq_options = [1, 2, 3]
    allowed_freqs = c3.multiselect(
        f"Frekuensi mingguan diizinkan (default {list(ref_ds.allowed_frequencies)})",
        options=freq_options,
        default=[f for f in ds.allowed_frequencies if f in freq_options] or [1, 2],
        key=f"ms_con_freqs_{rev}",
    )

    st.markdown("#### Allowed Route–Vessel Combinations (R1–R8)")
    rv_rows = []
    for rcode in sorted(ds.routes.keys()):
        r = ds.routes[rcode]
        rr = ref_ds.routes[rcode]
        rv_rows.append(
            {
                "Route": r.code,
                "Corridor": "–".join(r.outbound_sequence),
                "Default Allowed": ", ".join(rr.allowed_vessel_types),
                "Allow S": "S" in r.allowed_vessel_types,
                "Allow M": "M" in r.allowed_vessel_types,
                "Allow L": "L" in r.allowed_vessel_types,
            }
        )
    edited_rv = st.data_editor(
        pd.DataFrame(rv_rows),
        width="stretch",
        hide_index=True,
        disabled=["Route", "Corridor", "Default Allowed"],
        key=f"ed_con_routes_{rev}",
    )

    st.markdown("#### Port Draft Restrictions, Transshipment & Service Requirements")
    pr_rows = []
    for pcode in ds.port_order:
        p = ds.ports[pcode]
        pr_rows.append(
            {
                "Port": p.code,
                "Ban S": "S" in p.restricted_vessel_types,
                "Ban M": "M" in p.restricted_vessel_types,
                "Ban L": "L" in p.restricted_vessel_types,
                "Transship Allowed": bool(p.transshipment_allowed),
                "Yard Cap (TEU/wk)": float(p.transshipment_yard_limit) if p.transshipment_yard_limit is not None else 0.0,
                "Min Calls/wk": int(p.min_calls_per_week),
                "Min Fulfill (%)": float(p.min_demand_fulfillment_pct),
            }
        )
    edited_pr = st.data_editor(
        pd.DataFrame(pr_rows),
        width="stretch",
        hide_index=True,
        disabled=["Port"],
        column_config={
            "Yard Cap (TEU/wk)": st.column_config.NumberColumn("Yard Cap (TEU/wk)", min_value=0.0, max_value=5000.0, step=10.0, format="%.0f"),
            "Min Calls/wk": st.column_config.NumberColumn("Min Calls/wk", min_value=0, max_value=14, step=1),
            "Min Fulfill (%)": st.column_config.NumberColumn("Min Fulfill (%)", min_value=0.0, max_value=100.0, step=1.0, format="%.1f"),
        },
        key=f"ed_con_ports_{rev}",
    )

    st.markdown("#### Fleet Availability Limits (Synced with Fleet Data Tab)")
    fl_cols = st.columns(3)
    fl_edits = {}
    for idx, k in enumerate(("S", "M", "L")):
        v = ds.vessels[k]
        rv = ref_ds.vessels[k]
        with fl_cols[idx]:
            own_k = st.number_input(
                f"Type {k} Owned Fleet (vessels)",
                min_value=0,
                max_value=50,
                value=int(v.owned_fleet_count),
                step=1,
                help=f"Casebook default: {rv.owned_fleet_count} owned Type {k} vessels.",
                key=f"inp_con_own_{k}_{rev}",
            )
            cht_k = st.number_input(
                f"Type {k} Max Charter (vessels)",
                min_value=0,
                max_value=50,
                value=int(v.max_charter_count),
                step=1,
                help=f"Casebook default: max {rv.max_charter_count} chartered Type {k} vessels.",
                key=f"inp_con_cht_{k}_{rev}",
            )
            st.caption(f"Default: `{rv.owned_fleet_count} own / {rv.max_charter_count} max cht`")
            fl_edits[k] = (int(own_k), int(cht_k))

    if st.button("Apply Operational Constraint Changes", type="primary", key=f"btn_apply_constraints_{rev}"):
        try:
            new_routes = dict(ds.routes)
            for _, r in edited_rv.iterrows():
                rc = str(r["Route"])
                av = tuple(k for k in ("S", "M", "L") if bool(r[f"Allow {k}"]))
                new_routes[rc] = replace(ds.routes[rc], allowed_vessel_types=av)

            new_ports = dict(ds.ports)
            for _, r in edited_pr.iterrows():
                pc = str(r["Port"])
                bans = tuple(k for k in ("S", "M", "L") if bool(r[f"Ban {k}"]))
                ts_ok = bool(r["Transship Allowed"])
                ycap = float(r["Yard Cap (TEU/wk)"]) if ts_ok else None
                new_ports[pc] = replace(
                    ds.ports[pc],
                    restricted_vessel_types=bans,
                    transshipment_allowed=ts_ok,
                    transshipment_yard_limit=ycap,
                    min_calls_per_week=int(round(float(r["Min Calls/wk"]))),
                    min_demand_fulfillment_pct=float(r["Min Fulfill (%)"]),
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
            st.success("Operational constraints updated on active dataset.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)


def _render_tab_h_kpi_targets(rev: int) -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    kt = ds.kpi_targets
    rkt = ref_ds.kpi_targets

    st.subheader("Target 8 KPI wajib (Tabel C.1)")

    kpi_diff_rows = diff_kpi_targets(rkt, kt)
    n_mod_kpi = sum(1 for r in kpi_diff_rows if r["is_modified"])
    if n_mod_kpi > 0:
        st.warning(f"{n_mod_kpi} target KPI sedang diubah dari nilai Casebook LNC 2027.")
    else:
        st.caption("Semua 8 target KPI sesuai dengan Casebook LNC 2027 (Tabel C.1).")

    disp_df = pd.DataFrame(
        [{k: v for k, v in row.items() if k != "is_modified"} for row in kpi_diff_rows]
    )
    st.dataframe(disp_df, width="stretch", hide_index=True)

    st.markdown("#### Ubah target KPI")
    col_l, col_r = st.columns(2)
    with col_l:
        k1 = st.number_input(
            f"KPI 1 Maks Cost per TEU (Rp jt, default ≤ {rkt.max_cost_per_teu_idr_m:.2f})",
            min_value=1.0,
            max_value=100.0,
            value=float(kt.max_cost_per_teu_idr_m),
            step=0.1,
            format="%.2f",
            key=f"inp_kpi1_{rev}",
        )
        k2_b = st.number_input(
            f"KPI 2 Maks Biaya Operasi (Rp M/thn, default ≤ {rkt.max_annual_cost_idr_m/1000.0:.1f})",
            min_value=10.0,
            max_value=5000.0,
            value=round(kt.max_annual_cost_idr_m / 1000.0, 2),
            step=5.0,
            format="%.2f",
            key=f"inp_kpi2_{rev}",
        )
        k3_pct = st.number_input(
            f"KPI 3 Min Slot Util Total (%, default ≥ {100.0*rkt.min_total_slot_util:.1f}%)",
            min_value=0.0,
            max_value=100.0,
            value=round(100.0 * kt.min_total_slot_util, 2),
            step=1.0,
            format="%.1f",
            key=f"inp_kpi3_{rev}",
        )
        k4_pct = st.number_input(
            f"KPI 4 Min Slot Util Arah Balik (%, default ≥ {100.0*rkt.min_return_slot_util:.1f}%)",
            min_value=0.0,
            max_value=100.0,
            value=round(100.0 * kt.min_return_slot_util, 2),
            step=1.0,
            format="%.1f",
            key=f"inp_kpi4_{rev}",
        )
        k5_tot = st.number_input(
            f"KPI 5a Min Pemenuhan Total (%, default ≥ {100.0*rkt.min_total_demand_fulfillment:.0f}%)",
            min_value=0.0,
            max_value=100.0,
            value=round(100.0 * kt.min_total_demand_fulfillment, 2),
            step=1.0,
            format="%.1f",
            key=f"inp_kpi5a_{rev}",
        )

    with col_r:
        k5_3tp = st.number_input(
            f"KPI 5b Min Pemenuhan 3TP (%, default ≥ {100.0*rkt.min_3tp_port_fulfillment:.0f}%)",
            min_value=0.0,
            max_value=100.0,
            value=round(100.0 * kt.min_3tp_port_fulfillment, 2),
            step=1.0,
            format="%.1f",
            key=f"inp_kpi5b_{rev}",
        )
        k5_oth = st.number_input(
            f"KPI 5c Min Pemenuhan Pelabuhan Lain (%, default ≥ {100.0*rkt.min_other_port_fulfillment:.0f}%)",
            min_value=0.0,
            max_value=100.0,
            value=round(100.0 * kt.min_other_port_fulfillment, 2),
            step=1.0,
            format="%.1f",
            key=f"inp_kpi5c_{rev}",
        )
        k6 = st.number_input(
            f"KPI 6 Maks Emisi CO₂ (t/thn, default ≤ {rkt.max_annual_co2_ton:,.0f})",
            min_value=1000.0,
            max_value=500_000.0,
            value=float(kt.max_annual_co2_ton),
            step=500.0,
            format="%.0f",
            key=f"inp_kpi6_{rev}",
        )
        k7 = st.number_input(
            f"KPI 7 Maks Intensitas Emisi (kg/TEU-km, default ≤ {rkt.max_emission_intensity_kg_per_teu_km:.2f})",
            min_value=0.05,
            max_value=5.0,
            value=float(kt.max_emission_intensity_kg_per_teu_km),
            step=0.01,
            format="%.3f",
            key=f"inp_kpi7_{rev}",
        )
        k8 = st.number_input(
            f"KPI 8 Maks Waktu Transit (hari, default ≤ {rkt.max_one_way_transit_days:.1f})",
            min_value=1.0,
            max_value=60.0,
            value=float(kt.max_one_way_transit_days),
            step=0.5,
            format="%.1f",
            key=f"inp_kpi8_{rev}",
        )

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
            st.success("Target KPI diperbarui.")
            st.rerun()
        except Exception as exc:
            _show_validation_error(exc)

    if b2.button("Restore Official Casebook KPI Targets Only", width="stretch", key=f"btn_restore_kpis_{rev}"):
        updated = apply_kpi_target_updates(ds, rkt, sync_port_floors=True)
        apply_active_dataset(updated)
        st.toast("Target 8 KPI dikembalikan ke nilai Casebook LNC 2027.")
        st.rerun()


def _render_tab_i_reference() -> None:
    ds = get_dataset()
    ref_ds = get_reference_dataset()
    ref_base = get_reference_baseline_evaluation(st.session_state.fuel_rate_mode)
    act_base, ok_on_active, note = get_baseline_evaluation_status(st.session_state.fuel_rate_mode)

    st.subheader("Referensi baseline & matriks jarak")
    st.caption("Konfigurasi baseline resmi (R1 kapal L di 14 kn 1x/mgg, R7 kapal M di 12 kn 1x/mgg) dijaga tetap sebagai pembanding.")

    b_rows = [
        {
            "Metric": "Cost per Transported TEU (Rp M/TEU)",
            "Official Casebook Reference": round(ref_base.cost_per_teu_idr_m, 4),
            "Baseline on Active Dataset": round(act_base.cost_per_teu_idr_m, 4),
        },
        {
            "Metric": "Total Annual Operating Cost (Rp B/yr)",
            "Official Casebook Reference": round(ref_base.annual_total_cost_idr_m / 1000.0, 2),
            "Baseline on Active Dataset": round(act_base.annual_total_cost_idr_m / 1000.0, 2),
        },
        {
            "Metric": "Annual Freight Revenue (Rp B/yr)",
            "Official Casebook Reference": round(ref_base.annual_revenue_idr_m / 1000.0, 2),
            "Baseline on Active Dataset": round(act_base.annual_revenue_idr_m / 1000.0, 2),
        },
        {
            "Metric": "Annual Fuel Burn (ton/yr)",
            "Official Casebook Reference": round(ref_base.annual_fuel_ton, 1),
            "Baseline on Active Dataset": round(act_base.annual_fuel_ton, 1),
        },
        {
            "Metric": "Annual CO₂ Emissions (ton/yr)",
            "Official Casebook Reference": round(ref_base.annual_co2_ton, 1),
            "Baseline on Active Dataset": round(act_base.annual_co2_ton, 1),
        },
        {
            "Metric": "Emission Intensity (kg CO₂/TEU-km)",
            "Official Casebook Reference": round(ref_base.emission_intensity_kg_per_teu_km, 4),
            "Baseline on Active Dataset": round(act_base.emission_intensity_kg_per_teu_km, 4),
        },
        {
            "Metric": "Total / Return Slot Utilization (%)",
            "Official Casebook Reference": f"{ref_base.total_slot_util_pct:.1f}% / {ref_base.return_slot_util_pct:.1f}%",
            "Baseline on Active Dataset": f"{act_base.total_slot_util_pct:.1f}% / {act_base.return_slot_util_pct:.1f}%",
        },
        {
            "Metric": "Weekly Shipped / Demand Fulfillment",
            "Official Casebook Reference": f"{ref_base.weekly_shipped_teu:.0f} TEU/wk ({ref_base.total_demand_fulfillment_pct:.1f}%)",
            "Baseline on Active Dataset": f"{act_base.weekly_shipped_teu:.0f} TEU/wk ({act_base.total_demand_fulfillment_pct:.1f}%)",
        },
    ]
    if note:
        st.info(note)
    st.dataframe(pd.DataFrame(b_rows), width="stretch", hide_index=True)

    st.markdown("#### Matriks jarak laut (nm, Tabel D.2)")
    dist_df = pd.DataFrame(
        {d: [ds.distance_nm[(o, d)] for o in ds.port_order] for d in ds.port_order},
        index=list(ds.port_order),
    )
    st.dataframe(dist_df, width="stretch")

    with st.expander("Rumus Lampiran 2 & catatan audit (D-01 sampai D-06)", expanded=False):
        st.markdown(
            """
1. **Distance:** $L(r) = \\sum_{(u,w) \\in E_r^{\\text{out}}} d_{uw}$, $L_{\\text{RT}}(r) = 2 L(r)$.
2. **Round-trip Duration (days):** $T(r,k,v) = [2 L(r)/v + \\sum_p n_r(p) h(k,p)] / 24$.
3. **Required Vessels:** $N(r) = \\lceil T(r) \\cdot f / 7 \\rceil$ (dedicated per route).
4. **One-way Transit Time (days):** $T_{\\text{1w}}(r,k,v) = [L(r)/v + \\sum_{p \\in S_r} h(k,p)] / 24 \\le T_{\\max}$.
5. **Fuel & CO₂:** $F_{\\text{RT}} = (2L/v/24)\\phi_{\\text{sea}}(k,v) + (\\sum n_r(p)h(k,p)/24)\\phi_{\\text{port}}(k)$; Annual $= F_{\\text{RT}} \\cdot f \\cdot W$.
6. **Fleet Cost:** $D_{\\text{yr}} \\sum_k [n^{\\text{own}}_k c^{\\text{own}}_k + n^{\\text{cht}}_k c^{\\text{cht}}_k + \\lambda_{\\text{lay}} n^{\\text{lay}}_k c^{\\text{own}}_k]$.
7. **Port Calls, Handling & Transshipment:** Base call cost $\\times \\alpha_p$; OD moves + transshipment $2 c_h(\\text{hub}) + s_{\\text{ts}}$.
8. **KPI 1-8:** Computed dynamically from the active dataset's parameters and active KPI targets.
            """
        )
        issues_df = pd.DataFrame(
            [
                {"ID": "D-01", "Location": "Tabel D.5a & D.10a", "Audit Note": "Power-law sea fuel matches baseline fuel (18,068 t) & CO₂ (56,264 t) to 0.000%; Tabel D.5a rounds to 2 decimals (+1.54 t/yr)."},
                {"ID": "D-02", "Location": "Lampiran 2 #15", "Audit Note": "Denominator includes factor 52 inside brackets to reproduce baseline 0.711 kg CO₂/TEU-km."},
                {"ID": "D-03", "Location": "Bagian D.3 (Peak)", "Audit Note": "Exact Decimal ROUND_HALF_UP reproduces 708 (Low) and 953 (Peak) TEU/wk exactly."},
                {"ID": "D-04", "Location": "Bagian D.9 vs C.1", "Audit Note": "KPI 5 enforces network total floor AND per-port 3TP / other floors simultaneously."},
                {"ID": "D-05", "Location": "Lampiran 2 #13", "Audit Note": "Slot utilization denominator uses nominal 100% vessel capacity split by route-leg direction."},
                {"ID": "D-06", "Location": "Editorial", "Audit Note": "Casebook table caption typos have zero mathematical impact."},
            ]
        )
        st.dataframe(issues_df, width="stretch", hide_index=True)

    _ = ref_ds


def render_input_data() -> None:
    """Render Input Data & Asumsi page."""
    render_page_banner("Input Data & Asumsi", "", breadcrumb="Input Data")

    _render_dataset_governance_bar()

    rev = int(st.session_state.get("dataset_revision_counter", 0))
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
