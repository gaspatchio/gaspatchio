# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product no life need ever leave, on this engine, against Polars and by hand.

A finite projection of any chain is well defined: a life stays where the rates
leave it. Two chains are exported with the core's own ``gspio audit export``:
a sheet that declares the moves out of ``dead`` at zero, and a well-sick pair
with no exit at all that pays a benefit while sick and collects a premium
while well. Each is run through this engine at every node and held to the
core's answers by the agreement rule, and its lives to a plain loop over the
states in exact fractions.
"""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.protocol import FrameSink, read_manifest
from tests.test_state_graph_doors import _exported, _reference

if TYPE_CHECKING:
    from pathlib import Path

H = Fraction(1, 12)
EMPLOYMENT = {
    ("employed", "unemployed"): Fraction(6, 10) * H,
    ("employed", "dead"): Fraction(5, 100) * H,
    ("unemployed", "employed"): Fraction(8, 100) * H,
    ("unemployed", "dead"): Fraction(6, 100) * H,
    ("dead", "unemployed"): Fraction(0),
    ("dead", "employed"): Fraction(0),
}
WELL_SICK = {("well", "sick"): Fraction(1, 100), ("sick", "well"): Fraction(1, 5)}

# Two policies of uneven terms, so a padded period read at all shows.
BOOK: dict[str, list[Any]] = {
    "policy_id": [1, 2],
    "term_months": [12, 7],
    "benefit": [100.0, 80.0],
    "premium": [10.0, 8.0],
}


def _body(states: list[str], moves: dict[tuple[str, str], Fraction], lines: str) -> str:
    declared = "\n".join(
        f"    g.probability({src!r}, {dst!r}, {float(rate)!r})"
        for (src, dst), rate in moves.items()
    )
    return f"""
    af = af.projection.set(
        valuation_date=datetime.date(2026, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = StateGraph("chain", states={states!r})
{declared}
{lines}
    return af
"""


CHAINS: dict[str, tuple[list[str], dict[tuple[str, str], Fraction], str, str]] = {
    "moves-out-of-dead-at-zero": (
        ["employed", "unemployed", "dead"],
        EMPLOYMENT,
        "employed",
        """
    af.occ_employed = g.occupancy(af, state="employed")
    af.occ_unemployed = g.occupancy(af, state="unemployed")
    af.occ_dead = g.occupancy(af, state="dead")
""",
    ),
    "well-sick-with-no-exit": (
        ["well", "sick"],
        WELL_SICK,
        "well",
        """
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    g.collects(
        af.premium, while_in="well", timing="beginning_of_period", name="premium"
    )
    af.occ_well = g.occupancy(af, state="well")
    af.occ_sick = g.occupancy(af, state="sick")
    af.benefit_paid = g.cashflow(af, "benefit")
    af.held_sick = g.held_reserve(af, state="sick", discount=0.04)
    af.held_well = g.held_reserve(af, state="well", discount=0.04)
    af.value_at_start = g.reserve(af, given="well", discount=0.04)
""",
    ),
}


def _by_hand(
    moves: dict[tuple[str, str], Fraction], states: list[str], start: str, n: int
) -> list[dict[str, Fraction]]:
    lives = {s: Fraction(int(s == start)) for s in states}
    out = [dict(lives)]
    for _ in range(n):
        lives = {
            s: lives[s] * (1 - sum(p for (a, _), p in moves.items() if a == s))
            + sum(lives[a] * p for (a, b), p in moves.items() if b == s)
            for s in states
        }
        out.append(dict(lives))
    return out


@pytest.mark.parametrize("chain", list(CHAINS))
def test_a_chain_with_no_absorbing_state_runs(chain: str, tmp_path: Path) -> None:
    states, moves, given, lines = CHAINS[chain]
    artifact, frame, model, points = _exported(
        _body(states, moves, lines), tmp_path, BOOK
    )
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
    assert report.same_inputs
    disagreeing = [one for one in report.lines if one.verdict != "agree"]
    assert report.verdict == "agree", disagreeing

    # Every node's answer is keyed by its id; the line a column holds is its live node.
    live = {node.get("column"): node["id"] for node in artifact["nodes"]}
    for policy, term in enumerate(BOOK["term_months"]):
        by_hand = _by_hand(moves, states, given, term)
        for state in states:
            got = result.columns[live[f"occ_{state}"]].to_list()[policy]
            assert got == pytest.approx(
                [float(lives[state]) for lives in by_hand], abs=1e-12
            ), (policy, state)
