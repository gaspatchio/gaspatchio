# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A payment to the lives that stay, run here against the core's own run.

A stream declared with ``lives="staying"`` carries the leaf ``stay`` as the
factor of its pattern: the share of the state's lives still in it at the
period's end, one less each move out of the state's probability. Each model
is exported by the core and answered by the core, then run through this
engine and compared by the agreement rule, as every door is
(``test_state_graph_doors.py``). The rates vary by period and by the clock,
so a stay read from the wrong cell, or from forces left unconverted, shows.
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


def _product(kind: str, *, clocked: bool, clock_after: bool = False) -> str:
    """Return the model's body: claims on probabilities or forces, clocked or not.

    ``clock_after`` declares the clock after the payments, which then reads no
    clock: the clock's check of the payment on its grid passes the stay.
    """
    early = clocked and not clock_after
    clock = "g.clock('disabled', ultimate_after=6)" if early else "pass"
    count = "on_claim = g.time_in('disabled').clip(0, 6)" if early else "on_claim = 0"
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
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        lives="staying",
        name="stay",
    )
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        lives="staying",
        name="stay_patterned",
        pattern=0.5 + af.attained_age * 0.01,
    )
    g.pays(0.5 * af.monthly_benefit, on=("disabled", "*"), name="leave")
    {"g.clock('disabled', ultimate_after=6)" if clock_after else "pass"}
    af.stay = g.cashflow(af, "stay", given="active")
    af.stay_patterned = g.cashflow(af, "stay_patterned", given="active")
    af.leave = g.cashflow(af, "leave", given="active")
    af.held = g.held_reserve(af, state="disabled", discount=af.valuation_rate)
    af.stay_open = g.cashflow(
        af, "stay", given="disabled"{", time_in=af.months_on_claim" if clocked else ""}
    )
    return af
"""


PRODUCTS: dict[str, str] = {
    f"{kind}{'_clocked' if clocked else ''}": _product(kind, clocked=clocked)
    for kind in ("probability", "intensity")
    for clocked in (False, True)
} | {"probability_clock_after": _product("probability", clocked=True, clock_after=True)}


@pytest.mark.parametrize("product", list(PRODUCTS))
def test_a_staying_stream_answers_as_the_core_does(
    product: str, tmp_path: Path
) -> None:
    artifact, frame, model, points = _exported(PRODUCTS[product], tmp_path)
    payments = next(
        node["state_graph"]["payments"]
        for node in artifact["nodes"]
        if isinstance(node.get("state_graph"), dict)
    )
    staying = {p["name"]: p["pattern"] for p in payments if p.get("while_in")}
    assert staying["stay"] == {"op": "stay", "state": "disabled"}
    assert staying["stay_patterned"]["left"] == {"op": "stay", "state": "disabled"}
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
