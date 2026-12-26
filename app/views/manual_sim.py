"""Screen 03: NUSA Manual Simulator (Interactive Route Builder + KPI Result Panel)."""

from __future__ import annotations

import streamlit as st

from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    render_card_header,
    render_exception_badge,
    render_nusa_skeleton,
    render_page_banner,
    render_port_sequence_html,
)
from app.state import (
    default_manual_route_state,
    get_active_dataset_hash,
    get_baseline_evaluation,
    get_dataset,
    load_modes_into_manual_state,
    manual_state_to_route_configs,
    navigate_to,
    render_active_dataset_status_banner,
    select_configuration,
)
from kpnb import (
    FuelRateMode,
    ObjectiveMode,
    SimulationConfig,
    compute_route_mode,
    make_configuration_record,
    simulate_manual_configuration,
)


def render_manual_sim(embedded: bool = False) -> None:
    ds = get_dataset()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)
    summary = st.session_state.get("explorer_search_summary")
    ref_top1 = summary.records[0].evaluation if (summary is not None and summary.found_count >= 1) else base_ev
    ref_label = "Rencana #1" if (summary is not None and summary.found_count >= 1) else "Baseline"

    if not embedded:
        render_page_banner("Manual Simulator", "", breadcrumb="Manual Simulator")
        render_active_dataset_status_banner(show_stale_check=False)

    left_col, right_col = st.columns([1.68, 1.0])

    # =========================================================================
    # LEFT PANEL: ROUTE & FLEET BUILDER
    # =========================================================================
    with left_col:
        with st.container(border=True):
            h1, h2, h3 = st.columns([1.45, 0.95, 1.0])
            h1.markdown(render_card_header("Rancang jaringan manual"), unsafe_allow_html=True)
            if h2.button("Muat #1", width="stretch", disabled=(summary is None or summary.found_count < 1), key="btn_man_load_top1"):
                load_modes_into_manual_state(ds, summary.records[0].evaluation.active_modes)
                st.rerun()
            if h3.button("Reset Baseline", width="stretch", key="btn_man_reset_base"):
                st.session_state.manual_routes = default_manual_route_state(ds)
                st.session_state.manual_fleet_mode = "Automatic (Owned-First)"
                st.rerun()

            st.markdown(
                '<div style="display:grid;grid-template-columns:0.68fr 1.6fr 0.92fr 1.08fr 0.88fr 0.52fr 0.72fr;gap:8px;'
                'font-size:var(--fs-sm);font-weight:600;color:#4E6778;padding:6px 0 6px 0;'
                'border-bottom:1px solid #DCE7EC;">'
                '<span>Rute</span><span>Urutan singgah</span><span>Kelas</span><span>Speed</span><span>Frek</span><span>Kapal</span><span>Transit</span></div>',
                unsafe_allow_html=True,
            )

            fuel_mode = FuelRateMode(st.session_state.fuel_rate_mode)
            sim_preview_cfg = SimulationConfig(fuel_rate_mode=fuel_mode)

            for rcode in sorted(ds.routes.keys()):
                rspec = ds.routes[rcode]
                rstate = st.session_state.manual_routes[rcode]
                c_act, c_seq, c_ves, c_spd, c_frq, c_req, c_tr = st.columns([0.68, 1.6, 0.92, 1.08, 0.88, 0.52, 0.72])

                active = c_act.checkbox(
                    rcode,
                    value=bool(rstate["active"]),
                    key=f"man_act_{rcode}",
                )
                rstate["active"] = active

                pills = render_port_sequence_html(rspec.outbound_sequence, ds.transshipment_ports)
                opacity = "1.0" if active else "0.42"
                c_seq.markdown(f'<div style="padding-top:8px;opacity:{opacity};">{pills}</div>', unsafe_allow_html=True)

                allowed_v = list(rspec.allowed_vessel_types)
                cur_v = rstate["vessel"] if rstate["vessel"] in allowed_v else allowed_v[0]
                vtype = c_ves.selectbox(
                    f"V {rcode}",
                    options=allowed_v,
                    index=allowed_v.index(cur_v),
                    disabled=not active,
                    label_visibility="collapsed",
                    key=f"man_v_{rcode}",
                )
                rstate["vessel"] = vtype

                spd_opts = [so.speed_kn for so in ds.vessels[vtype].speed_options]
                cur_s = float(rstate["speed"]) if float(rstate["speed"]) in spd_opts else spd_opts[0]
                spd = c_spd.selectbox(
                    f"S {rcode}",
                    options=spd_opts,
                    index=spd_opts.index(cur_s),
                    format_func=lambda s: f"{fmt_id_num(s, 1).replace(',0','')} kn",
                    disabled=not active,
                    label_visibility="collapsed",
                    key=f"man_s_{rcode}",
                )
                rstate["speed"] = float(spd)

                freq_opts = list(ds.allowed_frequencies)
                cur_f = int(rstate["freq"]) if int(rstate["freq"]) in freq_opts else freq_opts[0]
                freq = c_frq.selectbox(
                    f"F {rcode}",
                    options=freq_opts,
                    index=freq_opts.index(cur_f),
                    format_func=lambda f: f"{f}x",
                    disabled=not active,
                    label_visibility="collapsed",
                    key=f"man_f_{rcode}",
                )
                rstate["freq"] = int(freq)

                if active:
                    try:
                        rm = compute_route_mode(ds, rcode, vtype, float(spd), int(freq), sim_preview_cfg)
                        c_req.markdown(f'<div style="padding-top:8px;font-size:var(--fs-md);font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;">{rm.vessels_required}</div>', unsafe_allow_html=True)
                        tr_col = "#0F2C40" if rm.transit_compliant else "#DC2626"
                        c_tr.markdown(f'<div style="padding-top:8px;font-size:var(--fs-md);font-weight:600;color:{tr_col};white-space:nowrap;font-variant-numeric:tabular-nums;">{fmt_id_num(rm.one_way_transit_days, 1)} hr</div>', unsafe_allow_html=True)
                    except Exception:
                        c_req.markdown("-")
                        c_tr.markdown("-")
                else:
                    c_req.markdown('<div style="padding-top:8px;color:#4E6778;">-</div>', unsafe_allow_html=True)
                    c_tr.markdown('<div style="padding-top:8px;color:#4E6778;">-</div>', unsafe_allow_html=True)

            st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
            opt1, opt2, opt3 = st.columns([1.45, 1.15, 1.0])
            cargo_mode = opt1.selectbox(
                "Alokasi muatan",
                options=[
                    "Automatic Optimal Cargo Flow (Min Cost/TEU)",
                    "Automatic Optimal Cargo Flow (Max Contribution)",
                    "Automatic Optimal Cargo Flow (Max Fulfillment)",
                ],
                format_func=lambda x: {
                    "Automatic Optimal Cargo Flow (Min Cost/TEU)": "Otomatis (Min Cost/TEU)",
                    "Automatic Optimal Cargo Flow (Max Contribution)": "Otomatis (Max Kontribusi)",
                    "Automatic Optimal Cargo Flow (Max Fulfillment)": "Otomatis (Max Pemenuhan)",
                }[x],
                index=0,
                key="sel_man_cargo_mode",
            )
            fleet_mode = opt2.selectbox(
                "Armada",
                options=["Automatic (Owned-First)", "Manual Fleet Override"],
                format_func=lambda x: "Otomatis (Milik dulu)" if x.startswith("Auto") else "Override manual",
                index=0 if st.session_state.manual_fleet_mode == "Automatic (Owned-First)" else 1,
                key="sel_man_fleet_mode",
            )
            st.session_state.manual_fleet_mode = fleet_mode

            opt3.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
            run_clicked = opt3.button("RUN SIMULATION", type="primary", width="stretch", key="btn_manual_run_sim")

            fleet_own_ov = None
            fleet_cht_ov = None
            if fleet_mode == "Manual Fleet Override":
                with st.expander("Override armada milik & charter", expanded=True):
                    fc1, fc2, fc3 = st.columns(3)
                    fleet_own_ov, fleet_cht_ov = {}, {}
                    for col, vt in zip((fc1, fc2, fc3), ("S", "M", "L")):
                        vspec = ds.vessels[vt]
                        cur_fc = st.session_state.manual_fleet_custom.get(vt, {"owned": 0, "chartered": 0})
                        o_v = col.number_input(f"Milik {vt} (maks {vspec.owned_available})", 0, vspec.owned_available, min(cur_fc["owned"], vspec.owned_available), key=f"man_own_{vt}")
                        c_v = col.number_input(f"Charter {vt} (maks {vspec.max_charter})", 0, vspec.max_charter, min(cur_fc["chartered"], vspec.max_charter), key=f"man_cht_{vt}")
                        fleet_own_ov[vt] = int(o_v)
                        fleet_cht_ov[vt] = int(c_v)
                        st.session_state.manual_fleet_custom[vt] = {"owned": int(o_v), "chartered": int(c_v)}

            if run_clicked:
                rcs = manual_state_to_route_configs()
                if not rcs:
                    st.error("Aktifkan minimal 1 rute sebelum menjalankan simulasi.")
                else:
                    obj_map = {
                        "Automatic Optimal Cargo Flow (Min Cost/TEU)": ObjectiveMode.MIN_COST_PER_TEU,
                        "Automatic Optimal Cargo Flow (Max Contribution)": ObjectiveMode.MAX_CONTRIBUTION,
                        "Automatic Optimal Cargo Flow (Max Fulfillment)": ObjectiveMode.MAX_DEMAND_FULFILLMENT,
                    }
                    sim_cfg = SimulationConfig(
                        scenario_name="base",
                        fuel_rate_mode=fuel_mode,
                        enforce_kpi_targets=False,
                        enforce_service_standards=True,
                    )
                    with st.spinner("Menjalankan simulasi..."):
                        res = simulate_manual_configuration(
                            dataset=ds,
                            route_configs=rcs,
                            sim_cfg=sim_cfg,
                            fleet_owned_by_type=fleet_own_ov,
                            fleet_chartered_by_type=fleet_cht_ov,
                            auto_cargo_objective=obj_map[cargo_mode],
                            enforce_fulfillment_floors_in_auto_cargo=True,
                        )
                        st.session_state.last_manual_sim = res
                        st.session_state.last_manual_sim_dataset_hash = get_active_dataset_hash()

    # =========================================================================
    # RIGHT PANEL: SIMULATION RESULT
    # =========================================================================
    with right_col:
        with st.container(border=True):
            sim_res = st.session_state.get("last_manual_sim")
            if sim_res is None:
                st.markdown(render_card_header("Hasil simulasi"), unsafe_allow_html=True)
                st.markdown(
                    render_nusa_skeleton(
                        lines=4,
                        height_px=210,
                        note="Atur rute, kelas kapal, atau kecepatan di sebelah kiri, lalu klik RUN SIMULATION untuk menghitung biaya, emisi, dan 8 target KPI.",
                    ),
                    unsafe_allow_html=True,
                )
            else:
                ev = sim_res.evaluation
                t = ds.kpi_targets
                n_pass = sum(ev.kpi_pass.values())
                kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
                con_b = ev.annual_contribution_idr_m / 1000.0
                d_con = con_b - (ref_top1.annual_contribution_idr_m / 1000.0)
                kpi_ex = "" if kpi_ok else render_exception_badge(f"{n_pass}/8 KPI", level="error")

                st.markdown(
                    f"""
                    {render_card_header("Hasil simulasi", meta=f"{n_pass}/8 KPI" if kpi_ok else "", exception_html=kpi_ex)}
                    <div style="background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:12px 14px;
                                display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                        <div>
                            <div style="font-size:var(--fs-sm);color:#4E6778;">Kontribusi operasi</div>
                            <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:var(--fs-lg);font-weight:700;
                                        font-variant-numeric:tabular-nums;color:{'#047857' if con_b >= 0 else '#B91C1C'};">
                                {'+' if con_b >= 0 else '-'}Rp {fmt_id_num(abs(con_b), 2)} M
                            </div>
                        </div>
                        <div style="text-align:right;">
                            <div style="font-size:var(--fs-sm);color:#4E6778;">vs {ref_label}</div>
                            <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:var(--fs-md);font-weight:700;
                                        font-variant-numeric:tabular-nums;color:{'#047857' if d_con >= 0 else '#B91C1C'};">
                                {'+' if d_con >= 0 else '-'}Rp {fmt_id_num(abs(d_con), 2)} M/thn
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                cards = [
                    ("Cost per TEU", fmt_id_num(ev.cost_per_teu_idr_m, 2), f"≤ {fmt_id_num(t.max_cost_per_teu_idr_m, 2)}", ev.cost_per_teu_idr_m - ref_top1.cost_per_teu_idr_m, "jt", True, ev.kpi_pass["KPI_1_cost_per_teu"]),
                    ("Biaya operasi", fmt_id_num(ev.annual_total_cost_idr_m/1000, 1), f"≤ {fmt_id_num(t.max_annual_cost_idr_m/1000, 0)}", (ev.annual_total_cost_idr_m - ref_top1.annual_total_cost_idr_m)/1000, "M", True, ev.kpi_pass["KPI_2_annual_cost"]),
                    ("Slot util total", f"{fmt_id_num(ev.total_slot_util_pct, 1)}%", f"≥ {fmt_id_num(100*t.min_total_slot_util, 0)}%", ev.total_slot_util_pct - ref_top1.total_slot_util_pct, "pp", False, ev.kpi_pass["KPI_3_total_slot_util"]),
                    ("Slot util balik", f"{fmt_id_num(ev.return_slot_util_pct, 1)}%", f"≥ {fmt_id_num(100*t.min_return_slot_util, 0)}%", ev.return_slot_util_pct - ref_top1.return_slot_util_pct, "pp", False, ev.kpi_pass["KPI_4_return_slot_util"]),
                    ("Pemenuhan", f"{fmt_id_num(ev.total_demand_fulfillment_pct, 1)}%", f"≥ {100*t.min_total_demand_fulfillment:.0f}%", ev.total_demand_fulfillment_pct - ref_top1.total_demand_fulfillment_pct, "pp", False, ev.kpi_pass["KPI_5_demand_fulfillment"]),
                    ("Emisi CO₂", fmt_id_num(ev.annual_co2_ton, 0), f"≤ {fmt_id_num(t.max_annual_co2_ton, 0)}", ev.annual_co2_ton - ref_top1.annual_co2_ton, "t", True, ev.kpi_pass["KPI_6_co2_emissions"]),
                    ("Intensitas", fmt_id_num(ev.emission_intensity_kg_per_teu_km, 3), f"≤ {fmt_id_num(t.max_emission_intensity_kg_per_teu_km, 3)}", ev.emission_intensity_kg_per_teu_km - ref_top1.emission_intensity_kg_per_teu_km, "", True, ev.kpi_pass["KPI_7_emission_intensity"]),
                    ("Frekuensi & transit", f"{ev.total_kpi8_violations}", "0 pelanggaran", float(ev.total_kpi8_violations - ref_top1.total_kpi8_violations), "", True, ev.kpi_pass["KPI_8_compliance"]),
                ]

                grid_html = ['<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px;">']
                for lbl, val, tgt_s, dlt, u, lower_better, ok in cards:
                    dot_c = "#2FB8B7" if ok else "#DC2626"
                    good = (dlt <= 1e-6) if lower_better else (dlt >= -1e-6)
                    d_col = "#047857" if good else "#B91C1C"
                    d_str = f"{fmt_id_num(dlt, 2 if abs(dlt) < 10 else 0, signed=True)} {u}".strip()
                    fail_tag = render_exception_badge("Gagal", level="error") if not ok else ""
                    grid_html.append(
                        f'<div style="background:#FFFFFF;border:1px solid #DCE7EC;border-radius:10px;padding:8px 10px;">'
                        f'<div style="display:flex;justify-content:space-between;align-items:center;font-size:var(--fs-sm);color:#4E6778;">'
                        f'<span><span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:{dot_c};margin-right:6px;vertical-align:middle;"></span>{lbl}</span>'
                        f'{fail_tag}</div>'
                        f'<div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:var(--fs-lg);font-weight:700;color:#0F2C40;font-variant-numeric:tabular-nums;">{val}</div>'
                        f'<div style="font-size:var(--fs-sm);color:#4E6778;">{tgt_s} (<span style="color:{d_col};font-weight:600;">{d_str}</span>)</div>'
                        f'</div>'
                    )
                grid_html.append("</div>")
                st.markdown("".join(grid_html), unsafe_allow_html=True)

                if ev.constraint_violations:
                    st.warning("Pelanggaran: " + "; ".join(ev.constraint_violations[:2]))
                else:
                    cost_diff_m = abs(ev.annual_total_cost_idr_m - ref_top1.annual_total_cost_idr_m) / 1000.0
                    st.caption(
                        f"Biaya operasi {'lebih tinggi' if ev.annual_total_cost_idr_m > ref_top1.annual_total_cost_idr_m else 'lebih rendah'} "
                        f"Rp {fmt_id_num(cost_diff_m, 1)} M/thn dibanding {ref_label}."
                    )

                save_name = st.text_input(
                    "Nama konfigurasi manual",
                    value=f"Manual ({'+'.join(sorted(m.route_code for m in ev.active_modes))})",
                    label_visibility="collapsed",
                    key="inp_man_save_name",
                )
                ab1, ab2 = st.columns(2)
                if ab1.button("Save for Comparison", width="stretch", key="btn_man_save_cmp"):
                    st.session_state.saved_manual_configs[save_name.strip() or "Manual Plan"] = ev
                    st.toast(f"Konfigurasi '{save_name}' disimpan.")
                if ab2.button("Buka Solution Detail", type="primary", width="stretch", key="btn_man_open_detail"):
                    man_rec = make_configuration_record(
                        ev,
                        source="manual",
                        dataset_name=st.session_state.active_dataset_name,
                        dataset_version=st.session_state.active_dataset_version,
                        dataset_hash=get_active_dataset_hash(),
                        label=save_name.strip() or "Manual Simulation",
                        solver_status="Simulasi Manual",
                    )
                    select_configuration(man_rec)
                    navigate_to("Solution Detail")
