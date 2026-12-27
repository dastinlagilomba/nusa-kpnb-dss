"""Screen 03: NUSA Manual Simulator (Live Interactive Map + Route Builder + KPI Result Panel)."""

from __future__ import annotations

import html as html_lib

import streamlit as st

from app.components.formatting import fmt_id_num
from app.components.kpi_cards import (
    bump_anim_token,
    format_violations_id,
    render_card_header,
    render_exception_badge,
    render_kpi_donut_ring_svg,
    render_kpi_scorecard_bars_html,
    render_nusa_skeleton,
    render_page_banner,
    render_port_sequence_html,
)
from app.components.nusa_map import render_manual_simulator_live_map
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

_ALERT_ICON_SVG = (
    '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#B45309" '
    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;">'
    '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
    '<line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>'
)


def _routes_signature(routes: dict[str, dict]) -> tuple:
    """Stable hashable snapshot of manual_routes for detecting external loads/resets."""
    return tuple(
        (
            rc,
            bool(routes[rc].get("active", False)),
            str(routes[rc].get("vessel", "")),
            round(float(routes[rc].get("speed", 0.0)), 4),
            int(routes[rc].get("freq", 1)),
        )
        for rc in sorted(routes.keys())
    )


def _bump_manual_sim_rev(ds, *, clear_sim: bool = False) -> None:
    """Force clean widget remount across all route controls & live map after programmatic updates."""
    old_rev = int(st.session_state.get("manual_sim_rev", 0))
    for rc in ds.routes.keys():
        for pref in ("man_act_", "man_v_", "man_s_", "man_f_"):
            st.session_state.pop(f"{pref}{rc}_r{old_rev}", None)
    st.session_state.pop(f"sel_man_fleet_mode_r{old_rev}", None)
    st.session_state.pop(f"man_live_map_r{old_rev}", None)
    st.session_state["manual_sim_rev"] = old_rev + 1
    st.session_state["_manual_sim_synced_sig"] = _routes_signature(st.session_state.manual_routes)
    if clear_sim:
        st.session_state.last_manual_sim = None
        st.session_state.last_manual_sim_dataset_hash = None
        st.session_state.pop("inp_man_save_name", None)


def _presync_widgets_to_manual_routes(ds, rev: int) -> None:
    """Sync active-revision widget values into manual_routes BEFORE rendering the live map."""
    for rcode in sorted(ds.routes.keys()):
        rspec = ds.routes[rcode]
        rstate = st.session_state.manual_routes[rcode]
        k_act = f"man_act_{rcode}_r{rev}"
        k_v = f"man_v_{rcode}_r{rev}"
        k_s = f"man_s_{rcode}_r{rev}"
        k_f = f"man_f_{rcode}_r{rev}"

        if k_act in st.session_state:
            rstate["active"] = bool(st.session_state[k_act])
        if k_v in st.session_state and st.session_state[k_v] in rspec.allowed_vessel_types:
            rstate["vessel"] = st.session_state[k_v]

        vtype_now = (
            rstate["vessel"]
            if rstate["vessel"] in rspec.allowed_vessel_types
            else rspec.allowed_vessel_types[0]
        )
        rstate["vessel"] = vtype_now

        spd_opts_now = [so.speed_kn for so in ds.vessels[vtype_now].speed_options]
        if k_s in st.session_state and float(st.session_state[k_s]) in spd_opts_now:
            rstate["speed"] = float(st.session_state[k_s])
        elif float(rstate["speed"]) not in spd_opts_now:
            rstate["speed"] = float(spd_opts_now[0])

        if k_f in st.session_state and int(st.session_state[k_f]) in ds.allowed_frequencies:
            rstate["freq"] = int(st.session_state[k_f])

    k_fm = f"sel_man_fleet_mode_r{rev}"
    if k_fm in st.session_state:
        st.session_state.manual_fleet_mode = st.session_state[k_fm]


def _render_violations_callout_html(violations_id: list[str]) -> str:
    """Render operational violations as a clean Bahasa Indonesia bulleted callout box (single-line HTML)."""
    n_v = len(violations_id)
    items_html = "".join(
        f'<li style="margin:3px 0;line-height:1.4;">{html_lib.escape(item)}</li>'
        for item in violations_id
    )
    return (
        '<div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:10px 12px;margin:10px 0 10px 0;">'
        '<div style="display:flex;align-items:center;gap:6px;font-family:\'Plus Jakarta Sans\',sans-serif;'
        'font-size:var(--fs-sm);font-weight:700;color:#92400E;margin-bottom:4px;">'
        f'{_ALERT_ICON_SVG}<span>Pelanggaran operasional ({n_v})</span></div>'
        '<ul style="margin:0;padding-left:18px;font-family:\'Inter\',sans-serif;font-size:var(--fs-sm);color:#78350F;">'
        f'{items_html}</ul></div>'
    )


def render_manual_sim(embedded: bool = False) -> None:
    ds = get_dataset()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)
    summary = st.session_state.get("explorer_search_summary")
    opt_rep = st.session_state.get("opt_report")

    top1_ev = None
    if summary is not None and summary.found_count >= 1:
        top1_ev = summary.records[0].evaluation
    elif opt_rep is not None and opt_rep.found_count >= 1 and opt_rep.solutions[0].evaluation is not None:
        top1_ev = opt_rep.solutions[0].evaluation

    ref_top1 = top1_ev if top1_ev is not None else base_ev
    ref_label = "Rencana #1" if top1_ev is not None else "Baseline"

    pending_toast = st.session_state.pop("_manual_sim_toast", None)
    if pending_toast:
        st.toast(pending_toast)

    # Detect external mutations of manual_routes (e.g., Load into Manual Simulator from another view)
    cur_sig = _routes_signature(st.session_state.manual_routes)
    last_sig = st.session_state.get("_manual_sim_synced_sig")
    if last_sig is not None and cur_sig != last_sig:
        _bump_manual_sim_rev(ds, clear_sim=False)

    rev = int(st.session_state.get("manual_sim_rev", 0))
    _presync_widgets_to_manual_routes(ds, rev)

    if not embedded:
        render_page_banner("Manual Simulator", "", breadcrumb="Manual Simulator")
        render_active_dataset_status_banner(show_stale_check=False)

    left_col, right_col = st.columns([1.68, 1.0])

    # =========================================================================
    # LEFT PANEL: LIVE INTERACTIVE MAP + ROUTE & FLEET BUILDER
    # =========================================================================
    with left_col:
        with st.container(border=True):
            h1, h2, h3 = st.columns([1.32, 1.04, 0.96])
            h1.markdown(render_card_header("Rancang jaringan manual"), unsafe_allow_html=True)
            if h2.button(
                "Muat Rencana #1",
                width="stretch",
                disabled=(top1_ev is None),
                help="Salin rute dan kapal dari Rencana #1 terbaik",
                key="btn_man_load_top1",
            ):
                load_modes_into_manual_state(ds, top1_ev.active_modes)
                st.session_state.manual_fleet_mode = "Automatic (Owned-First)"
                loaded_codes = ", ".join(sorted(m.route_code for m in top1_ev.active_modes))
                st.session_state["_manual_sim_toast"] = (
                    f"Konfigurasi Rencana #1 ({loaded_codes}) dimuat ke simulator."
                )
                _bump_manual_sim_rev(ds, clear_sim=True)
                st.rerun()
            if h3.button(
                "Reset Baseline",
                width="stretch",
                help="Kembalikan ke kondisi awal Casebook (R1 + R7)",
                key="btn_man_reset_base",
            ):
                st.session_state.manual_routes = default_manual_route_state(ds)
                st.session_state.manual_fleet_mode = "Automatic (Owned-First)"
                st.session_state["_manual_sim_toast"] = "Dikembalikan ke Baseline Casebook (R1 + R7)."
                _bump_manual_sim_rev(ds, clear_sim=True)
                st.rerun()

            current_active = {
                rc
                for rc, cfg in st.session_state.manual_routes.items()
                if bool(cfg.get("active", False))
            }
            prev_active = st.session_state.get("_ms_prev_active_routes")
            newly_enabled: set[str] = set() if prev_active is None else (current_active - set(prev_active))
            st.session_state["_ms_prev_active_routes"] = set(current_active)

            # Live Interactive Archipelago Map (updates live from checkboxes + click route to toggle)
            clicked_rcode = render_manual_simulator_live_map(
                ds,
                st.session_state.manual_routes,
                chart_key=f"man_live_map_r{rev}",
                height_px=275,
                newly_enabled_routes=newly_enabled,
            )
            if clicked_rcode and clicked_rcode in st.session_state.manual_routes:
                new_active = not bool(st.session_state.manual_routes[clicked_rcode]["active"])
                st.session_state.manual_routes[clicked_rcode]["active"] = new_active
                verb = "diaktifkan" if new_active else "dinonaktifkan"
                st.session_state["_manual_sim_toast"] = f"Rute {clicked_rcode} {verb} dari peta."
                _bump_manual_sim_rev(ds, clear_sim=False)
                st.rerun()

            st.markdown(
                '<div style="display:grid;grid-template-columns:0.68fr 1.6fr 0.92fr 1.08fr 0.88fr 0.52fr 0.72fr;gap:8px;'
                'font-size:var(--fs-sm);font-weight:600;color:#4E6778;padding:4px 0 6px 0;'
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
                    key=f"man_act_{rcode}_r{rev}",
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
                    key=f"man_v_{rcode}_r{rev}",
                )
                rstate["vessel"] = vtype

                spd_opts = [so.speed_kn for so in ds.vessels[vtype].speed_options]
                cur_s = float(rstate["speed"]) if float(rstate["speed"]) in spd_opts else spd_opts[0]
                spd = c_spd.selectbox(
                    f"S {rcode}",
                    options=spd_opts,
                    index=spd_opts.index(cur_s),
                    format_func=lambda s: f"{fmt_id_num(s, 1).replace(',0', '')} kn",
                    disabled=not active,
                    label_visibility="collapsed",
                    key=f"man_s_{rcode}_r{rev}",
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
                    key=f"man_f_{rcode}_r{rev}",
                )
                rstate["freq"] = int(freq)

                if active:
                    try:
                        rm = compute_route_mode(ds, rcode, vtype, float(spd), int(freq), sim_preview_cfg)
                        c_req.markdown(
                            f'<div style="padding-top:8px;font-size:var(--fs-md);font-weight:700;color:#0F2C40;'
                            f'font-variant-numeric:tabular-nums;">{rm.vessels_required}</div>',
                            unsafe_allow_html=True,
                        )
                        tr_col = "#0F2C40" if rm.transit_compliant else "#DC2626"
                        c_tr.markdown(
                            f'<div style="padding-top:8px;font-size:var(--fs-md);font-weight:600;color:{tr_col};'
                            f'white-space:nowrap;font-variant-numeric:tabular-nums;">{fmt_id_num(rm.one_way_transit_days, 1)} hr</div>',
                            unsafe_allow_html=True,
                        )
                    except Exception:
                        c_req.markdown("-")
                        c_tr.markdown("-")
                else:
                    c_req.markdown('<div style="padding-top:8px;color:#4E6778;">-</div>', unsafe_allow_html=True)
                    c_tr.markdown('<div style="padding-top:8px;color:#4E6778;">-</div>', unsafe_allow_html=True)

            st.session_state["_manual_sim_synced_sig"] = _routes_signature(st.session_state.manual_routes)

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
                key=f"sel_man_fleet_mode_r{rev}",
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
                        o_v = col.number_input(
                            f"Milik {vt} (maks {vspec.owned_available})",
                            0,
                            vspec.owned_available,
                            min(cur_fc["owned"], vspec.owned_available),
                            key=f"man_own_{vt}",
                        )
                        c_v = col.number_input(
                            f"Charter {vt} (maks {vspec.max_charter})",
                            0,
                            vspec.max_charter,
                            min(cur_fc["chartered"], vspec.max_charter),
                            key=f"man_cht_{vt}",
                        )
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
                        st.session_state.pop("inp_man_save_name", None)
                        bump_anim_token("manual_sim")

    # =========================================================================
    # RIGHT PANEL: SIMULATION RESULT (DONUT RING + 8-KPI SAFE-ZONE BARS + ID VIOLATIONS)
    # =========================================================================
    with right_col:
        with st.container(border=True):
            sim_res = st.session_state.get("last_manual_sim")
            if sim_res is None:
                st.markdown(render_card_header("Hasil simulasi"), unsafe_allow_html=True)
                st.markdown(
                    render_nusa_skeleton(
                        lines=5,
                        height_px=260,
                        note="Klik rute di peta atau atur kapal dan kecepatan di sebelah kiri, lalu klik RUN SIMULATION untuk menghitung biaya, emisi, dan 8 target KPI.",
                    ),
                    unsafe_allow_html=True,
                )
            else:
                ev = sim_res.evaluation
                n_pass = sum(ev.kpi_pass.values())
                kpi_ok = ev.all_kpis_pass and ev.all_operational_constraints_pass
                con_b = ev.annual_contribution_idr_m / 1000.0
                d_con = con_b - (ref_top1.annual_contribution_idr_m / 1000.0)
                kpi_ex = "" if kpi_ok else render_exception_badge(f"{n_pass}/8 KPI", level="error")

                donut_svg = render_kpi_donut_ring_svg(n_pass, 8, size=56, sw=5, sub_txt="KPI")
                con_col = "#047857" if con_b >= 0 else "#B91C1C"
                con_sign = "+" if con_b >= 0 else "-"
                d_col = "#047857" if d_con >= 0 else "#B91C1C"
                d_sign = "+" if d_con >= 0 else "-"
                active_route_lbl = "+".join(sorted(m.route_code for m in ev.active_modes))

                header_summary_html = (
                    f'{render_card_header("Hasil simulasi", meta=f"Rute {active_route_lbl}" if kpi_ok else "", exception_html=kpi_ex)}'
                    '<div style="background:#F6FAFB;border:1px solid #DCE7EC;border-radius:10px;padding:12px 14px;'
                    'display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;">'
                    '<div style="display:flex;align-items:center;gap:12px;min-width:0;">'
                    f'<div style="flex-shrink:0;">{donut_svg}</div>'
                    '<div style="min-width:0;">'
                    '<div style="font-size:var(--fs-sm);color:#4E6778;">Kontribusi operasi</div>'
                    f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:var(--fs-lg);font-weight:700;'
                    f'font-variant-numeric:tabular-nums;color:{con_col};white-space:nowrap;">'
                    f'{con_sign}Rp {fmt_id_num(abs(con_b), 2)} M</div>'
                    '</div></div>'
                    '<div style="text-align:right;flex-shrink:0;">'
                    f'<div style="font-size:var(--fs-sm);color:#4E6778;">vs {html_lib.escape(ref_label)}</div>'
                    f'<div class="nusa-count" style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:var(--fs-md);font-weight:700;'
                    f'font-variant-numeric:tabular-nums;color:{d_col};white-space:nowrap;">'
                    f'{d_sign}Rp {fmt_id_num(abs(d_con), 2)} M/thn</div>'
                    '</div></div>'
                )
                st.markdown(header_summary_html, unsafe_allow_html=True)

                # 8-KPI horizontal attainment bar chart with safe-zone shading
                scorecard_html = render_kpi_scorecard_bars_html(ev, ds, base_ev=ref_top1, compact=True)
                st.markdown(scorecard_html, unsafe_allow_html=True)

                # Operational violations in plain Bahasa Indonesia bullet points
                violations_id = format_violations_id(ev)
                if violations_id:
                    st.markdown(_render_violations_callout_html(violations_id), unsafe_allow_html=True)
                else:
                    cost_diff_m = abs(ev.annual_total_cost_idr_m - ref_top1.annual_total_cost_idr_m) / 1000.0
                    cmp_dir = "lebih tinggi" if ev.annual_total_cost_idr_m > ref_top1.annual_total_cost_idr_m else "lebih rendah"
                    st.markdown(
                        f'<div style="font-size:var(--fs-sm);color:#4E6778;margin:8px 0 8px 0;">'
                        f'Biaya operasi {cmp_dir} Rp {fmt_id_num(cost_diff_m, 1)} M/thn dibanding {html_lib.escape(ref_label)}.</div>',
                        unsafe_allow_html=True,
                    )

                save_name = st.text_input(
                    "Nama konfigurasi manual",
                    value=f"Manual ({active_route_lbl})",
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
