"""Reproducible official KPNB baseline reconstruction (Tabel B.1, D.10a, D.10b)."""

from __future__ import annotations

from collections import defaultdict

from kpnb.config import SimulationConfig
from kpnb.data_loader import KPNBDataset
from kpnb.network_evaluator import NetworkEvaluation, evaluate_network_solution
from kpnb.route_engine import RouteMode, compute_route_mode


def _route_segment(dataset: KPNBDataset, mode: RouteMode, a: str, b: str):
    seq = dataset.routes[mode.route_code].outbound_sequence
    if a not in seq or b not in seq or a == b:
        return None
    ia, ib = seq.index(a), seq.index(b)
    if ia < ib:
        legs = [(mode.route_code, "out", seq[i], seq[i + 1]) for i in range(ia, ib)]
    else:
        legs = [(mode.route_code, "ret", seq[i], seq[i - 1]) for i in range(ia, ib, -1)]
    dist = sum(dataset.distance_nm[(u, w)] for _, _, u, w in legs)
    return legs, dist


def reconstruct_baseline(
    dataset: KPNBDataset,
    sim_cfg: SimulationConfig = SimulationConfig(
        enforce_kpi_targets=False, enforce_service_standards=False
    ),
) -> NetworkEvaluation:
    """Reconstruct official baseline: R1 (L, 14 kn, f=1) and R7 (M, 12 kn, f=1) with max-margin routing."""
    r1 = compute_route_mode(dataset, "R1", "L", 14.0, 1, sim_cfg)
    r7 = compute_route_mode(dataset, "R7", "M", 12.0, 1, sim_cfg)
    active = [r1, r7]
    params = dataset.effective_params(sim_cfg)
    demand = dataset.get_scenario_demand(sim_cfg.scenario_name)

    od_shipped: dict[tuple[str, str], float] = {}
    leg_loads: dict[tuple[str, str, str, str], float] = defaultdict(float)
    ts_loads: dict[str, float] = defaultdict(float)

    for o, d in dataset.od_pairs:
        q = demand[(o, d)]
        tariff = dataset.tariff_idr_m[(o, d)]
        candidates = []
        # Direct paths
        for m in active:
            seg = _route_segment(dataset, m, o, d)
            if seg is not None:
                legs, dist = seg
                cost = dataset.ports[o].handling_cost_idr_m + dataset.ports[d].handling_cost_idr_m
                candidates.append((tariff - cost, -dist, legs, []))
        # 1-transshipment paths
        for tp in dataset.transshipment_ports:
            if tp in (o, d):
                continue
            for m1 in active:
                s1 = _route_segment(dataset, m1, o, tp)
                if s1 is None:
                    continue
                for m2 in active:
                    if m2.route_code == m1.route_code:
                        continue
                    s2 = _route_segment(dataset, m2, tp, d)
                    if s2 is None:
                        continue
                    legs = s1[0] + s2[0]
                    dist = s1[1] + s2[1]
                    cost = (
                        dataset.ports[o].handling_cost_idr_m
                        + dataset.ports[d].handling_cost_idr_m
                        + 2.0 * dataset.ports[tp].handling_cost_idr_m
                        + params.transshipment_surcharge_idr_m
                    )
                    candidates.append((tariff - cost, -dist, legs, [tp]))

        if not candidates:
            od_shipped[(o, d)] = 0.0
            continue
        candidates.sort(key=lambda c: (round(c[0], 9), c[1]), reverse=True)
        best_margin, _, best_legs, best_ts = candidates[0]
        if best_margin < -1e-9:
            od_shipped[(o, d)] = 0.0
            continue
        od_shipped[(o, d)] = q
        for leg in best_legs:
            leg_loads[leg] += q
        for tp in best_ts:
            ts_loads[tp] += q

    return evaluate_network_solution(
        dataset=dataset,
        active_modes=active,
        od_shipped=od_shipped,
        leg_loads=dict(leg_loads),
        transship_by_port=dict(ts_loads),
        sim_cfg=sim_cfg,
    )
