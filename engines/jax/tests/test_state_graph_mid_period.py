# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A payment made mid-period, run here against the core's own run.

A stream declared with ``timing="mid_period"`` is paid on the mean of the
lives in its state at the period's start and those still in it at its end,
and discounted half a period by the square root of the period's discount
factor. Each model is exported by the core and answered by the core, then run
through this engine and compared by the agreement rule, as every door is
(``test_state_graph_doors.py``). The rates vary by period and by the clock,
and the discount by policy, so a stay read from the wrong cell, or a discount
taken a whole period or none, shows.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.protocol import FrameSink, read_manifest
from tests.test_state_graph_doors import _exported, _reference

if TYPE_CHECKING:
    from pathlib import Path


def _product(kind: str, *, clocked: bool) -> str:
    """Return the model's body: claims on probabilities or forces, clocked or not."""
    clock = "g.clock('disabled', ultimate_after=6)" if clocked else "pass"
    count = "on_claim = g.time_in('disabled').clip(0, 6)" if clocked else "on_claim = 0"
    return f"""
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = (af.issue_age + af.month // 12).to_float()
    g = StateGraph("claims", states=["active", "disabled", "dead"])
    {clock}
    {count}
    g.{kind}("active", "disabled", 0.01 + af.attained_age * 2e-4)
    g.{kind}("active", "dead", 0.001 + af.attained_age * 3e-5)
    g.{kind}("disabled", "active", 0.3 + 0.02 * on_claim)
    g.{kind}("disabled", "dead", 0.02 + af.attained_age * 1e-4)
    g.pays(af.monthly_benefit, while_in="disabled", timing="mid_period", name="mid")
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="mid_period",
        name="mid_patterned",
        pattern=0.5 + af.attained_age * 0.01,
    )
    g.collects(
        0.1 * af.monthly_benefit, while_in="active", timing="mid_period", name="in"
    )
    af.mid = g.cashflow(af, "mid", given="active")
    af.mid_patterned = g.cashflow(af, "mid_patterned", given="active")
    af.premium = g.cashflow(af, "in", given="active")
    af.held = g.held_reserve(af, state="disabled", discount=af.valuation_rate)
    af.value = g.reserve(af, given="active", discount=af.valuation_rate)
    af.mid_open = g.cashflow(
        af, "mid", given="disabled"{", time_in=af.months_on_claim" if clocked else ""}
    )
    af.held_open = g.held_reserve(
        af,
        state="disabled",
        discount=af.valuation_rate,
        given="disabled"{", time_in=af.months_on_claim" if clocked else ""},
    )
    return af
"""


PRODUCTS: dict[str, str] = {
    f"{kind}{'_clocked' if clocked else ''}": _product(kind, clocked=clocked)
    for kind in ("probability", "intensity")
    for clocked in (False, True)
}


@pytest.mark.parametrize("product", list(PRODUCTS))
def test_a_mid_period_stream_answers_as_the_core_does(
    product: str, tmp_path: Path
) -> None:
    artifact, frame, model, points = _exported(PRODUCTS[product], tmp_path)
    payments = next(
        node["state_graph"]["payments"]
        for node in artifact["nodes"]
        if isinstance(node.get("state_graph"), dict)
    )
    assert {p["timing"] for p in payments} == {"mid_period"}
    reference = _reference(model, points, tmp_path)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.missing == ()
    disagreeing = [one for one in report.lines if one.verdict != "agree"]
    assert report.verdict == "agree", disagreeing
