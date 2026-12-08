"""Section B: Automatic Optimization view powered live by HiGHS Dinkelbach MILP + No-Good Cuts."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.charts import build_leg_utilization_chart, build_port_performance_chart
from app.components.kpi_cards import (
    render_eight_kpi_cards,
    render_feasibility_diagnostics,
    render_financial_summary_strip,
    render_page_banner,
)
from app.state import (
    get_baseline_evaluation,
    get_dataset,
    load_modes_into_manual_state,
    record_optimization_run,
    render_active_dataset_status_banner,
    run_cached_top2_optimization,
)
from kpnb import (
    FuelRateMode,
    ObjectiveMode,
    OptimizationConfig,
    SimulationConfig,
    solve_top_k_configurations,
)
from kpnb.excel_exporter import build_excel_report_bytes
from kpnb.optimizer.dinkelbach import OptimizationResult


def _render_alternative_card(sol: OptimizationResult, title: str, baseline_ev) -> None:
    ds = get_dataset()
    ev = sol.evaluation
    assert ev is not None

    with st.container(border=True):
        h1, h2 = st.columns([3, 1])
        h1.markdown(f"### {title}")
        if sol.proven_optimal:
            h2.success("PROVEN OPTIMAL")
        else:
            gap_txt = f" (Gap {sol.fractional_optimality_gap_pct:.2f}%)" if sol.fractional_optimality_gap_pct is not None else ""
            h2.warning(f"FEASIBLE INCUMBENT{gap_txt}")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Cost / TEU", f"Rp {ev.cost_per_teu_idr_m:.4f} M", f"{100*(ev.cost_per_teu_idr_m - baseline_ev.cost_per_teu_idr_m)/baseline_ev.cost_per_teu_idr_m:+.1f}% vs Base", delta_color="inverse")
        m2.metric("Annual Cost", f"Rp {ev.annual_total_cost_idr_m/1000:.2f} B", "Limit ≤ Rp 489 B", delta_color="off")
        m3.metric("Operating Contribution", f"Rp {ev.annual_contribution_idr_m/1000:+.2f} B", f"Rev Rp {ev.annual_revenue_idr_m/1000:.2f} B", delta_color="off")
        m4.metric("CO₂ Emissions", f"{ev.annual_co2_ton:,.0f} t/yr", f"EI {ev.emission_intensity_kg_per_teu_km:.4f} kg", delta_color="off")

        # Active route table
        r_rows = []
        for m in sorted(ev.active_modes, key=lambda x: x.route_code):
            ra = ev.fleet.route_vessel_allocation.get(m.route_code, {})
            r_rows.append(
                {
                    "Route": m.route_code,
                    "Corridor": "–".join(ds.routes[m.route_code].outbound_sequence),
                    "Vessel": m.vessel_type,
                    "Speed (kn)": m.speed_kn,
                    "Freq": f"{m.frequency_per_week}x/wk",
                    "RT (d)": round(m.round_trip_days, 2),
                    "1W Transit (d)": round(m.one_way_transit_days, 2),
                    "Vessels (Own/Cht)": f"{m.vessels_required} ({ra.get('owned', 0)}/{ra.get('chartered', 0)})",
                }
            )
        st.dataframe(pd.DataFrame(r_rows), width="stretch", hide_index=True)

        # Fleet & Cargo summary line
        f_str = " · ".join(
            f"**Type {k}:** {fb.owned_used} own, {fb.chartered} cht, {fb.layup} lay-up"
            for k, fb in ev.fleet.by_type.items()
        )
        ts_str = " · ".join(
            f"{p}: {ev.transship_by_port.get(p, 0.0):.1f}/{ds.ports[p].transshipment_yard_limit:.0f}"
            for p in ds.transshipment_ports
        )
        st.markdown(f"**Fleet Composition:** {f_str}")
        st.markdown(
            f"**Cargo Summary:** {ev.weekly_shipped_teu:.2f} / {ev.weekly_demand_teu:.0f} TEU/wk "
            f"({ev.total_demand_fulfillment_pct:.2f}%) · **Transshipment (TEU/wk):** {ts_str}"
        )

        # Compact 8-KPI status row
        kpi_badges = " | ".join(
            f"{'🟢' if ok else '🔴'} {k.replace('_', ' ').replace('KPI ', 'KPI')}"
            for k, ok in ev.kpi_pass.items()
        )
        st.caption(kpi_badges)

        b1, b2 = st.columns(2)
        if b1.button(f"Open Full Details — Alternative {sol.rank}", key=f"open_detail_{sol.rank}", width="stretch"):
            st.session_state.selected_alt_detail = sol.rank
        if b2.button("Load into Manual Simulator", key=f"load_manual_{sol.rank}", width="stretch"):
            load_modes_into_manual_state(ds, ev.active_modes)
            st.toast(f"Loaded Alternative {sol.rank} routes into your session's Manual Simulator.")


def render_auto_optimize() -> None:
    ds = get_dataset()
    base_ev = get_baseline_evaluation(st.session_state.fuel_rate_mode)

    render_page_banner(
        "Automatic Network Optimization",
        "Exact Joint MILP + Dinkelbach Fractional Optimization + No-Good Cuts (Native HiGHS Solver)",
    )
    render_active_dataset_status_banner(show_stale_check=True)

    st.markdown('<span class="section-pill-input">Solver Controls & Parameters</span>', unsafe_allow_html=True)
    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns([1.4, 1.0, 1.1, 0.9, 1.3])
        fuel_mode_lbl = c1.selectbox(
            "Sea Fuel Rate Convention",
            options=[FuelRateMode.POWER_LAW.value, FuelRateMode.TABLE_D5A.value],
            index=0 if st.session_state.fuel_rate_mode == FuelRateMode.POWER_LAW.value else 1,
            format_func=lambda x: "Exact Power Law v^2.6 (Baseline Parity)" if x == "power_law" else "Tabel D.5a Rounded (2 decimals)",
            help="Both modes yield identical Top-2 optimal routes; power_law matches official baseline fuel (18,068 t) to 0.000%.",
        )
        st.session_state.fuel_rate_mode = fuel_mode_lbl

        integer_flows = c2.checkbox(
            "Integer Cargo Flows",
            value=False,
            help="Unchecked (recommended): continuous steady-state TEU/wk matching fractional 237.5 TEU leg cap.",
        )
        mip_gap_choice = c3.selectbox(
            "Target MIP Gap",
            options=[0.0, 0.001, 0.005],
            format_func=lambda g: "0.00% (Prove Global)" if g == 0.0 else f"{g*100:.1f}% (Faster)",
            help="0.00% proves strict global optimality via dual bounds (~20–45s on cloud CPU).",
        )
        time_limit = c4.selectbox(
            "Time Limit / Subproblem",
            options=[30.0, 60.0, 120.0],
            index=1,
            format_func=lambda t: f"{int(t)}s",
            help="Caps HiGHS per-iteration solve time to protect shared cloud resources. Unproven solutions are explicitly flagged.",
        )
        run_clicked = c5.button(
            "RUN OPTIMIZATION (TOP-2)",
            type="primary",
            width="stretch",
        )
        bypass_cache = st.checkbox(
            "Force fresh solver run (bypass shared deterministic cache)",
            value=False,
            help="Cache is keyed by the active dataset's SHA-256 hash so parameter edits always trigger a fresh solve.",
        )

    if run_clicked:
        prog = st.progress(0.05, text="Preparing HiGHS multi-commodity MILP on active dataset...")
        try:
            with st.spinner("Running exact Dinkelbach fractional MILP + no-good cut search on active dataset..."):
                prog.progress(0.30, text="Solving Dinkelbach iterations for Alternative 1 & Alternative 2...")
                if bypass_cache:
                    sim_cfg = SimulationConfig(
                        scenario_name="base",
                        fuel_rate_mode=FuelRateMode(st.session_state.fuel_rate_mode),
                        enforce_kpi_targets=True,
                        enforce_service_standards=True,
                    )
                    opt_cfg = OptimizationConfig(
                        objective=ObjectiveMode.MIN_COST_PER_TEU,
                        integer_cargo_flows=integer_flows,
                        mip_rel_gap=mip_gap_choice,
                        time_limit_sec=time_limit,
                        threads=2,
                    )
                    report = solve_top_k_configurations(
                        ds,
                        k=2,
                        sim_cfg=sim_cfg,
                        opt_cfg=opt_cfg,
                        dataset_name=st.session_state.active_dataset_name,
                        dataset_version=st.session_state.active_dataset_version,
                    )
                else:
                    report = run_cached_top2_optimization(
                        fuel_rate_mode=st.session_state.fuel_rate_mode,
                        integer_cargo_flows=integer_flows,
                        mip_rel_gap=mip_gap_choice,
                        time_limit_sec=time_limit,
                    )
                record_optimization_run(report)
                prog.progress(
                    1.0,
                    text=f"Completed! Found {report.found_count}/2 distinct feasible configurations (solver time: {report.total_wall_time_sec:.2f}s).",
                )
        except Exception as exc:
            prog.empty()
            st.error(
                "The optimization engine encountered an unexpected error while solving. "
                "Please try again with a 0.1% MIP gap or longer time limit. "
                f"(Details: {type(exc).__name__})"
            )
            return

    rep = st.session_state.opt_report
    if rep is None:
        st.info(
            "No live optimization results in your session yet. Click **RUN OPTIMIZATION (TOP-2)** above to execute the HiGHS Dinkelbach MILP solver "
            "on the active dataset and discover the two lowest-cost distinct feasible operating configurations."
        )
        return

    # Use the exact dataset snapshot stored with this run so changing inputs later NEVER mutates displayed run context
    rep_ds = rep.provenance.dataset_snapshot if getattr(rep, "provenance", None) is not None else ds

    if getattr(rep, "provenance", None) is not None:
        prov = rep.provenance
        with st.expander(
            f"Run Provenance: {prov.dataset_name} (v{prov.dataset_version} · hash `{prov.dataset_hash}`) · {prov.timestamp_utc}",
            expanded=False,
        ):
            st.json(
                {
                    "dataset_name": prov.dataset_name,
                    "dataset_version": prov.dataset_version,
                    "dataset_hash": prov.dataset_hash,
                    "timestamp_utc": prov.timestamp_utc,
                    "objective": prov.objective,
                    "fuel_rate_mode": prov.fuel_rate_mode,
                    "input_parameters": prov.input_parameters,
                    "kpi_targets": prov.kpi_targets,
                }
            )

    # Explicit warning if any returned solution did NOT prove global optimality (e.g., hit time limit or >0% MIP gap)
    unproven = [s for s in rep.solutions if not s.proven_optimal]
    if unproven:
        st.warning(
            "One or more solutions reached the configured solver time limit or non-zero MIP gap tolerance "
            "and therefore represent **feasible incumbents, NOT proven global optima**. "
            "Increase the time limit and set Target MIP Gap to `0.00%` to prove global optimality."
        )

    # Solver Execution Telemetry Bar
    st.markdown('<span class="section-pill-output">Solver Telemetry & Optimality Proof</span>', unsafe_allow_html=True)
    t1, t2, t3, t4, t5 = st.columns(5)
    t1.metric("Solver Engine", "HiGHS 1.16.1")
    t2.metric("Feasible Distinct Found", f"{rep.found_count} / {rep.requested_k}")
    t3.metric("Total Execution Time", f"{rep.total_wall_time_sec:.2f} s")
    if rep.found_count >= 1:
        s1 = rep.solutions[0]
        t4.metric("Alt 1 Status", "Proven Optimal" if s1.proven_optimal else s1.solver_status)
        t5.metric("Alt 1 Optimality Gap", f"{s1.fractional_optimality_gap_pct:.4f}%" if s1.fractional_optimality_gap_pct is not None else "N/A")
    else:
        t4.metric("Alt 1 Status", "Infeasible")
        t5.metric("Alt 1 Optimality Gap", "—")

    if rep.found_count == 0:
        st.error("The solver proved that no feasible operating configuration satisfies all constraints and 8 KPIs simultaneously under the selected settings.")
        return

    # Top-2 Result Cards side by side
    cols = st.columns(2)
    with cols[0]:
        _render_alternative_card(
            rep.solutions[0],
            "Alternative 1 — Lowest Cost per TEU",
            base_ev,
        )
    with cols[1]:
        if rep.found_count >= 2:
            _render_alternative_card(
                rep.solutions[1],
                "Alternative 2 — Second-Lowest Distinct Configuration",
                base_ev,
            )
        else:
            st.warning("Only 1 distinct feasible configuration exists under the active constraints. No second configuration was fabricated.")

    # Export Top-2 + Baseline Excel workbook
    export_evals = {"Baseline (R1 + R7)": base_ev}
    for s in rep.solutions:
        if s.evaluation:
            export_evals[f"Alternative {s.rank}"] = s.evaluation
    st.download_button(
        label="Export Optimization Results & Alternative Comparison (.xlsx)",
        data=build_excel_report_bytes(rep_ds, export_evals),
        file_name="KPNB_Top2_Optimization_Results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    # Detailed inspection drawer for selected alternative
    if st.session_state.selected_alt_detail is not None:
        rank = st.session_state.selected_alt_detail
        matches = [s for s in rep.solutions if s.rank == rank]
        if matches:
            sol = matches[0]
            ev = sol.evaluation
            assert ev is not None
            st.divider()
            st.subheader(f"Detailed Configuration & Audit — Alternative {sol.rank}")
            render_financial_summary_strip(ev, baseline_ev=base_ev)
            st.write("")
            render_eight_kpi_cards(ev, baseline_ev=base_ev, kpi_targets=rep_ds.kpi_targets)

            tab1, tab2, tab3, tab4, tab5 = st.tabs([
                "Feasibility & Optimality Audit",
                "Port Performance & Calls",
                "Leg Cargo Flows",
                "OD Cargo Allocation (40 Pairs)",
                "Dinkelbach Iteration Log",
            ])
            with tab1:
                render_feasibility_diagnostics(ev)
                st.caption(
                    f"Independent evaluator parity check: Cost drift = `{sol.diagnostics.get('milp_vs_eval_cost_diff_idr_m', 0):.2e}` Rp M, "
                    f"Volume drift = `{sol.diagnostics.get('milp_vs_eval_q_diff_teu', 0):.2e}` TEU."
                )
            with tab2:
                st.plotly_chart(build_port_performance_chart(ev), width="stretch")
                p_rows = [
                    {
                        "Port": p,
                        "3TP": "Yes" if pp.is_3tp else "No",
                        "Demand (TEU/wk)": round(pp.demand_in_teu_wk + pp.demand_out_teu_wk, 1),
                        "Served (TEU/wk)": round(pp.served_in_teu_wk + pp.served_out_teu_wk, 1),
                        "Fulfillment (%)": round(pp.fulfillment_pct, 2),
                        "Min (%)": pp.min_fulfillment_pct,
                        "Calls/wk": pp.calls_per_week,
                        "Min Calls": pp.min_calls_per_week,
                        "Transship (TEU/wk)": round(pp.transship_teu_wk, 2),
                        "Yard Cap": f"{pp.transship_limit_teu_wk:.0f}" if pp.transship_limit_teu_wk else "—",
                    }
                    for p, pp in ev.port_performance.items()
                ]
                st.dataframe(pd.DataFrame(p_rows), width="stretch", hide_index=True)
            with tab3:
                st.plotly_chart(build_leg_utilization_chart(ev), width="stretch")
                l_rows = [
                    {
                        "Route": l.route_code,
                        "Direction": l.direction.upper(),
                        "Leg": f"{l.from_port} → {l.to_port}",
                        "Dist (nm)": l.distance_nm,
                        "Load (TEU/wk)": round(l.load_teu_wk, 2),
                        "95% Eff Cap": l.effective_capacity_teu_wk,
                        "Nominal Util (%)": round(l.nominal_util_pct, 1),
                    }
                    for l in ev.leg_utilizations
                ]
                st.dataframe(pd.DataFrame(l_rows), width="stretch", hide_index=True)
            with tab4:
                ts_map = sol.diagnostics.get("transshipment_by_od_port", {})
                od_rows = [
                    {
                        "Origin": o,
                        "Destination": d,
                        "Demand (TEU/wk)": rep_ds.demand_base[(o, d)],
                        "Shipped (TEU/wk)": round(ev.od_shipped.get((o, d), 0.0), 2),
                        "Fulfillment (%)": round(100.0 * ev.od_shipped.get((o, d), 0.0) / rep_ds.demand_base[(o, d)], 1) if rep_ds.demand_base[(o, d)] > 0 else 100.0,
                        "Tariff (Rp M/TEU)": rep_ds.tariff_idr_m[(o, d)],
                        "Transshipment Hub(s)": ", ".join(f"{tp} ({v:.1f})" for tp, v in ts_map.get((o, d), {}).items()) or "Direct",
                    }
                    for o, d in rep_ds.od_pairs
                ]
                st.dataframe(pd.DataFrame(od_rows), width="stretch", hide_index=True)
            with tab5:
                it_rows = [
                    {
                        "Iteration": it.iteration,
                        "Lambda In (Rp M/TEU)": round(it.lambda_in, 6),
                        "F(lambda) (Rp M)": round(it.f_lambda_val, 4) if it.f_lambda_val is not None else None,
                        "Dual Bound (Rp M)": round(it.dual_bound, 4) if it.dual_bound is not None else None,
                        "Lambda Out (Rp M/TEU)": round(it.lambda_out, 6) if it.lambda_out is not None else None,
                        "Status": it.solver_status,
                        "Nodes": it.mip_nodes,
                        "Time (s)": round(it.solve_time_sec, 3),
                    }
                    for it in sol.dinkelbach_iterations
                ]
                st.dataframe(pd.DataFrame(it_rows), width="stretch", hide_index=True)
