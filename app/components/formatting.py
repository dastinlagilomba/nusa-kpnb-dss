"""Consistent Indonesian Rupiah (Rp) and maritime KPI formatting utilities for NUSA."""

from __future__ import annotations

import math


def fmt_id_num(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format number with Indonesian thousands dot and decimal comma (e.g. 10,83 / 32.902)."""
    if val is None or math.isnan(val) or math.isinf(val):
        return "—"
    raw = f"{val:+,.{decimals}f}" if signed else f"{val:,.{decimals}f}"
    return raw.replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_rp_m(value_idr_m: float, decimals: int = 2, signed: bool = False) -> str:
    """Format an amount in Rp million (e.g. 'Rp 10.83 M')."""
    if value_idr_m is None or math.isnan(value_idr_m) or math.isinf(value_idr_m):
        return "—"
    sign = "+" if signed and value_idr_m > 0 else ""
    return f"Rp {sign}{value_idr_m:,.{decimals}f} M"


def fmt_rp_b(value_idr_m: float, decimals: int = 2, signed: bool = False) -> str:
    """Format an Rp-million figure in Rp billion (e.g. 'Rp 454.28 B' or 'Rp +5.12 B')."""
    if value_idr_m is None or math.isnan(value_idr_m) or math.isinf(value_idr_m):
        return "—"
    val_b = value_idr_m / 1000.0
    if signed:
        return f"Rp {val_b:+,.{decimals}f} B"
    return f"Rp {val_b:,.{decimals}f} B"


def fmt_rp_per_teu(value_idr_m: float, decimals: int = 2, exact_idr: bool = False) -> str:
    """Format cost per TEU in Rp M/TEU or full Rp/TEU."""
    if value_idr_m is None or math.isnan(value_idr_m) or math.isinf(value_idr_m):
        return "—"
    if exact_idr:
        return f"Rp {value_idr_m * 1_000_000:,.0f}/TEU"
    return f"Rp {value_idr_m:,.{decimals}f} M/TEU"


def fmt_rp_jt(value_idr_m: float, decimals: int = 2, signed: bool = False) -> str:
    """Indonesian format for Rp juta (e.g. 'Rp 10,83 jt')."""
    if value_idr_m is None or math.isnan(value_idr_m) or math.isinf(value_idr_m):
        return "—"
    return f"Rp {fmt_id_num(value_idr_m, decimals, signed=signed)} jt"


def fmt_rp_miliar(value_idr_m: float, decimals: int = 1, signed: bool = False) -> str:
    """Indonesian format for Rp miliar (e.g. 'Rp 462,7 M' or '+Rp 0,31 M')."""
    if value_idr_m is None or math.isnan(value_idr_m) or math.isinf(value_idr_m):
        return "—"
    val_b = value_idr_m / 1000.0
    if signed:
        prefix = "+Rp " if val_b >= 0 else "-Rp "
        return f"{prefix}{fmt_id_num(abs(val_b), decimals)} M"
    return f"Rp {fmt_id_num(val_b, decimals)} M"


def fmt_pct(value: float, decimals: int = 1, signed: bool = False) -> str:
    """Format percentage consistently."""
    if value is None or math.isnan(value) or math.isinf(value):
        return "—"
    if signed:
        return f"{value:+.{decimals}f}%"
    return f"{value:.{decimals}f}%"


def fmt_pct_id(value: float, decimals: int = 1, signed: bool = False) -> str:
    """Indonesian percentage with comma decimal (e.g. '48,5%')."""
    if value is None or math.isnan(value) or math.isinf(value):
        return "—"
    return f"{fmt_id_num(value, decimals, signed=signed)}%"


def fmt_co2(tons_per_yr: float) -> str:
    """Format annual CO₂ emissions in ton/yr."""
    if tons_per_yr is None or math.isnan(tons_per_yr):
        return "—"
    return f"{tons_per_yr:,.0f} t/yr"


def fmt_ei(kg_per_teu_km: float) -> str:
    """Format emission intensity in kg CO₂/TEU-km."""
    if kg_per_teu_km is None or math.isnan(kg_per_teu_km):
        return "—"
    return f"{kg_per_teu_km:.3f} kg/TEU-km"
