"""Backward-compatible shim forwarding to the dedicated Input Data & Parameters view."""

from __future__ import annotations

from app.views.input_data import render_input_data


def render_data_assumptions() -> None:
    render_input_data()
