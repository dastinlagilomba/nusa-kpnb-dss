"""Unified optimization solver facade exposing the HiGHS MILP + Dinkelbach Top-K engine."""

from kpnb.optimizer.dinkelbach import (
    DinkelbachIteration,
    OptimizationResult,
    TopKOptimizationReport,
    solve_kpnb_optimization,
    solve_top_k_configurations,
)
from kpnb.optimizer.milp_model import KPNBMILPModel, ModelDimensions, SubproblemSolveStats

__all__ = [
    "KPNBMILPModel",
    "ModelDimensions",
    "SubproblemSolveStats",
    "DinkelbachIteration",
    "OptimizationResult",
    "TopKOptimizationReport",
    "solve_kpnb_optimization",
    "solve_top_k_configurations",
]
