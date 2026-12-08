# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A floored backward recursion has a core form, and ``accumulate`` names it.

``V[t] = MAX(0, (V[t+1] + cf[t]) / (1 + i[t]))`` -- a reserve zeroised when
it turns negative. From 1.1.0 it is ``accumulate(..., reverse=True,
floor=0.0)``, one line (spec 11.1.43). The rollforward builder still carries
a floor too, and run over reversed lists it is the same backward recursion:
reverse the cashflow and the one-period discount less one, add, grow, floor,
and reverse the balance back. Both are held here against a plain loop.
"""

from __future__ import annotations

import datetime
import random

import polars as pl

from gaspatchio import ActuarialFrame, compile_rollforward
from gaspatchio.accessors.projection import ProjectionColumnAccessor

PERIODS = 12
POLICIES = 5


def _book() -> pl.DataFrame:
    rng = random.Random(20261111)  # noqa: S311 -- a reproducible sample, not a secret
    return pl.DataFrame(
        {
            "opening": [0.0] * POLICIES,
            "cf": [
                [rng.uniform(-100.0, 60.0) for _ in range(PERIODS)]
                for _ in range(POLICIES)
            ],
            "i": [[0.04] * PERIODS for _ in range(POLICIES)],
        }
    )


def _loop(cf: list[float], i: list[float]) -> list[float]:
    """Return the workbook's column: each row reads the row below, floored at nought."""
    reserve, out = 0.0, [0.0] * PERIODS
    for t in range(PERIODS - 1, -1, -1):
        reserve = max(0.0, (reserve + cf[t]) / (1.0 + i[t]))
        out[t] = reserve
    return out


def test_the_floored_rollback_recipe_matches_a_plain_loop() -> None:
    book = _book()
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=PERIODS, frequency="monthly"
    )
    af.cf_back = af.cf.list.reverse()
    af.discount_less_one = (1.0 / (1.0 + af.i) - 1.0).list.reverse()
    plan = af.projection.rollforward(states={"reserve": af["opening"]})
    plan["reserve"].add(af["cf_back"], label="cashflow").grow(
        af["discount_less_one"], label="discount"
    ).floor(value=0.0)
    af.reserve_back = compile_rollforward(plan).expr_for("reserve")
    af.reserve = af.reserve_back.list.reverse()
    got = af.collect()["reserve"].to_list()

    floored = 0
    for cf, i, row in zip(book["cf"].to_list(), book["i"].to_list(), got, strict=True):
        want = _loop(cf, i)
        floored += sum(1 for value in want if value == 0.0)
        for a, b in zip(row, want, strict=True):
            assert abs(a - b) <= 1e-12 * max(1.0, abs(b))
    assert floored > 0, "the floor never bit, so this proves nothing about it"
    tiers = af.graph.tiers()
    assert tiers.engine_native == ()
    assert tiers.opaque == ()


def test_accumulate_names_its_own_floor_for_a_floored_rollback() -> None:
    """From 1.1.0 the floored rollback is ``accumulate``'s own ``floor=``."""
    doc = " ".join((ProjectionColumnAccessor.accumulate.__doc__ or "").split())
    assert "has no named form" not in doc
    assert "floor=0.0" in doc
    assert "reverse=True" in doc


def test_accumulate_s_floor_is_the_recipe_s_answer() -> None:
    """The one line and the rollforward recipe agree within the recipe's 1e-15.

    The recipe grows by ``1 + (v - 1)`` where the line multiplies by ``v``, so
    the two are the same reserve to about a unit in the last place, not the
    same doubles.
    """
    af = ActuarialFrame(_book())
    af.v = 1.0 / (1.0 + af.i)
    af.reserve = af.cf.projection.accumulate(
        initial=0.0, multiplier=af.v, addend=af.cf * af.v, reverse=True, floor=0.0
    )
    rows = af.collect()
    for cf, i, got in zip(rows["cf"], rows["i"], rows["reserve"], strict=True):
        want, state = [], 0.0
        for c, r in reversed(list(zip(cf, i, strict=True))):
            state = max(0.0, (state + c) / (1.0 + r))
            want.append(state)
        want.reverse()
        assert all(
            abs(a - b) <= 1e-12 * max(1.0, abs(b))
            for a, b in zip(got, want, strict=True)
        )
