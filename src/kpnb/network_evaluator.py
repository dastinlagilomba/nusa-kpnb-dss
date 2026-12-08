"""Compatibility shim re-exporting kpi_calculator."""

from kpnb.kpi_calculator import (
    ConstraintDiagnostic,
    FeasibilityDiagnostics,
    LegUtilization,
    NetworkEvaluation,
    PortPerformance,
    evaluate_network_solution,
)

__all__ = [
    "ConstraintDiagnostic",
    "FeasibilityDiagnostics",
    "LegUtilization",
    "NetworkEvaluation",
    "PortPerformance",
    "evaluate_network_solution",
]
