# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Disabled life reserves on an income protection book, held to three references.

The book is ``ip_basis.model_points(40, seed=7)``: issue ages 27 to 60, three
benefit levels, cover and benefit to age 65, so the policies project 60 to 456
months on the full months-on-claim grid. Each test declares the product in the
frame's own columns, assigns what the model reads -- lives with
``g.occupancy``, a stream with ``g.cashflow``, the reserve held in a state with
``g.held_reserve``, the value at the start with ``g.reserve`` -- and compares
the collected columns, policy by policy and month by month, at a relative
tolerance of 1e-10. No reference shares code with ``gaspatchio.multistate``:

* ``dlr_reference``, the per-model-point claim triangle, for all 40 policies:
  the book on the full grid, folded policy by policy, and pooled after the
  select period, and the probes that show a modelling mistake would be caught;
* ``dlr_closed_form``, the bucket chain written in ordinary columns, select
  buckets unrolled and one ultimate bucket, for the same four columns;
* the per-cell referee (``referee.solve`` on ``ip_ref_model``) for the
  disabled life reserve beside a premium, for recoveries to active, on a curve
  whose rate changes with the term, under a wait and a benefit period, for the
  reserve held in each state with recoveries and a premium, and for claims
  open at valuation. The referee loops over every cell in plain Python, so on
  the book it is held to a spread of it: the 10 policies at issue ages 27, 34,
  43, 51 and 60, solved once per issue age at a unit benefit and scaled by
  each policy's benefit. The open claims are 20 claims of their own, every
  one compared.

These gates retire the prototype branch as the reserve's
reference: they are its gates, read through the lines a model writes. There
is no mode: a policy folds on its own when a column the product reads differs
by policy, which the inert per-policy key below makes true of every policy.
"""

from __future__ import annotations

import functools
import math
from dataclasses import replace
from itertools import pairwise
from typing import TYPE_CHECKING

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.curves import Curve
from gaspatchio.multistate import StateGraph
from tests.multistate import dlr_closed_form, dlr_reference, ip_basis
from tests.multistate.ip_book import ip_tables, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import BOP, EOP, Sojourn, solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_dlr_occupancy import (
    checked_past_the_rung,
    folds_built,
    pooled_at,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from tests.multistate.referee import RefResult

TOL = 1e-10
# A mistake the reconciliation would catch moves some policy-month by more than
# this, four orders of magnitude past the tolerance.
CAUGHT = 1e-6
DISCOUNT = ip_basis.ANNUAL_INTEREST
V = ip_basis.V_MONTHLY
SELECT = ip_basis.SELECT_MONTHS
PREMIUM_SHARE = 0.03
RECOVERY_SHARE = 0.6
# The book's policies at these issue ages are the ones held to the referee.
REFEREE_AGES = (27, 34, 43, 51, 60)
# Claims open at valuation: four claimant ages, five months on claim each.
CLAIMANT_AGES = (27, 40, 52, 60)
MONTHS_ON_CLAIM = (0, 3, 12, 30, 90)
BENEFITS = (3000.0, 5000.0, 8000.0)
# The triangle's four columns, by the name the gates assign each to.
COLUMNS = ("active", "on_claim", "benefit_outgo", "dlr")
# Rates rise with the term, so the factors vary across the curve: the first 12
# factors are alike, and so are those past 30 years.
RISING_CURVE = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)
WAIT_MONTHS = 3
BENEFIT_PERIOD_MONTHS = 24


# --- the basis, the book and the references -------------------------------------


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("dlr_gates")


def gates_book() -> pl.DataFrame:
    """Return the 40 active policies, with a premium, a recovery share and a key.

    The premium is a fixed share of the benefit. The recovery share is the
    part of claim termination that recovers to active where the declaration
    splits it. ``select_months`` is the select period as a column, which a
    rate read on the cells cannot be shown to stop at. ``inert_key`` differs
    by policy and moves no rate: ``declare(..., inert_key=True)`` multiplies
    the incidence rate by ``1.0 + 0.0 * inert_key``.
    """
    return ip_basis.model_points(40, seed=7).with_columns(
        monthly_premium=pl.col("monthly_benefit") * PREMIUM_SHARE,
        recovery_share=pl.lit(RECOVERY_SHARE),
        select_months=pl.lit(SELECT),
        inert_key=pl.col("policy_id").cast(pl.Float64),
    )


@pytest.fixture(scope="module")
def book() -> pl.DataFrame:
    return gates_book()


@pytest.fixture(scope="module")
def triangle(book: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    """Run the claim triangle for every policy of the book."""
    return dlr_reference.run(book)


@pytest.fixture(scope="module")
def closed_form(book: pl.DataFrame) -> dict[int, dict[str, list[float]]]:
    """Run the bucket chain for every policy of the book."""
    return dlr_closed_form.run(book)


# --- comparing ---------------------------------------------------------------------


def month_gap(got: float | None, want: float | None) -> float:
    """Return the relative difference in one month, never NaN.

    Two exactly equal numbers differ by 0. Otherwise a missing or non-finite
    number on either side, or a reference of exactly zero, is an infinite gap.
    """
    if got is None or want is None:
        return math.inf
    if got == want:
        return 0.0
    if not (math.isfinite(got) and math.isfinite(want)) or want == 0:
        return math.inf
    return abs(got - want) / abs(want)


def relative_gap(got: Sequence[float | None], want: Sequence[float | None]) -> float:
    """Return the largest relative difference over the months.

    A different number of months is an infinite gap. No month's gap is NaN, so
    a missing number in any month makes the largest gap infinite.
    """
    if len(got) != len(want):
        return math.inf
    return max((month_gap(x, y) for x, y in zip(got, want, strict=True)), default=0.0)


def collected(af: ActuarialFrame, column: str) -> dict[int, list[float]]:
    """Return ``column`` per policy, from the frame collected."""
    return dict(af.collect().select("policy_id", column).iter_rows())


def gaps(
    got: Mapping[int, Sequence[float]], want: Mapping[int, Sequence[float]]
) -> dict[int, float]:
    """Return the largest relative gap for each policy in ``want``."""
    assert set(want) <= set(got), "every policy in the reference is on the frame"
    return {pid: relative_gap(got[pid], values) for pid, values in want.items()}


def assert_reconciles(found: Mapping[int, float], what: str) -> None:
    """Assert every policy's gap is within the tolerance; a NaN gap is not."""
    assert found, f"{what}: no policy was compared"
    outside = {pid: gap for pid, gap in found.items() if not gap <= TOL}
    listed = ", ".join(f"policy {pid} by {gap:.3e}" for pid, gap in outside.items())
    assert not outside, f"{what} differs from the reference: {listed} relative"


def assert_caught(found: Mapping[int, float], what: str) -> None:
    """Assert a mistake moves a number the run still has, past ``CAUGHT``.

    An infinite or NaN gap is a run that lost a number or a month, which says
    nothing about how far the mistake moved the reserve.
    """
    assert found, f"{what}: no policy was compared"
    lost = {pid: gap for pid, gap in found.items() if not math.isfinite(gap)}
    assert not lost, f"{what} lost a number or a month, not moved one: {lost}"
    worst = max(found.values())
    assert worst > CAUGHT, f"{what} moves the reserve by only {worst:.3e} relative"


def to_the_bit(
    columns: Mapping[str, Mapping[int, Sequence[float]]],
) -> dict[str, dict[int, bytes]]:
    """Return each column's doubles as bytes, so 0.0 and -0.0 are told apart."""
    return {
        column: {
            pid: np.asarray(values, dtype=np.float64).tobytes()
            for pid, values in by_policy.items()
        }
        for column, by_policy in columns.items()
    }


def from_triangle(
    triangle: Mapping[int, Mapping[str, np.ndarray]], column: str
) -> dict[int, list[float]]:
    return {pid: list(answers[column]) for pid, answers in triangle.items()}


# --- the bucket chain against the claim triangle ---------------------------------


def test_the_bucket_chain_reconciles_to_the_claim_triangle(
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
) -> None:
    """Two references that share no code agree before either judges the doors.

    The bucket chain is exact because ultimate termination reads only the
    attained age, common to every claim cohort of a policy at a month.
    """
    for column in COLUMNS:
        found = gaps(
            {pid: answers[column] for pid, answers in closed_form.items()},
            from_triangle(triangle, column),
        )
        assert_reconciles(found, f"the bucket chain's {column}")


# --- the referee, per unit of benefit -----------------------------------------------


@functools.cache
def referee_book_policy(issue_age: int, recovery_share: float | None) -> RefResult:
    """Solve one active policy of unit benefit with the referee, on the full grid."""
    model = ip_ref_model(issue_age, 1.0, None, recovery_share=recovery_share)
    return solve(model, "active")


@functools.cache
def referee_open_claim(issue_age: int, months_on_claim: int) -> float:
    """Value a claim of unit benefit open at valuation with the referee.

    The referee dates the claim's start ``months_on_claim`` months before
    valuation, on its own seeded lane.
    """
    model = ip_ref_model(issue_age, 1.0, None)
    return solve(model, "disabled", months_on_claim).value0["benefit"]


def referee_dlr(
    book: pl.DataFrame, recovery_share: float | None
) -> dict[int, list[float]]:
    """Return the referee's DLR per month for the policies at ``REFEREE_AGES``."""
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    assert set(spread["issue_age"]) == set(REFEREE_AGES)
    want = {}
    for pid, age, benefit in spread.select(
        "policy_id", "issue_age", "monthly_benefit"
    ).iter_rows():
        held = referee_book_policy(age, recovery_share).held[("disabled", "benefit")]
        want[pid] = [benefit * x for x in held]
    return want


def at_unit_amount(_t: int, _d: int | None, _et: int | None) -> float:
    return 1.0


def after_the_wait(_t: int, d: int | None, _et: int | None) -> float:
    """Pay from the month the months on claim reach the wait."""
    return 1.0 if d is not None and d >= WAIT_MONTHS else 0.0


def within_the_benefit_period(_t: int, d: int | None, _et: int | None) -> float:
    """Pay while the months on claim are fewer than the benefit period."""
    return 1.0 if d is not None and d < BENEFIT_PERIOD_MONTHS else 0.0


def level_monthly(_t: int) -> float:
    return V


def referee_spread(
    book: pl.DataFrame,
    *,
    sojourns: tuple[Sojourn, ...],
    v: Callable[[int], float] = level_monthly,
    recovery_share: float | None = None,
) -> dict[int, RefResult]:
    """Solve the policies at ``REFEREE_AGES``, once per issue age, at a unit amount."""
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    assert set(spread["issue_age"]) == set(REFEREE_AGES)
    solved = {
        age: solve(
            replace(
                ip_ref_model(age, 1.0, None, recovery_share=recovery_share),
                v=v,
                sojourns=sojourns,
            ),
            "active",
        )
        for age in REFEREE_AGES
    }
    return {
        pid: solved[age]
        for pid, age in spread.select("policy_id", "issue_age").iter_rows()
    }


def scaled_by_benefit(
    book: pl.DataFrame,
    solved: Mapping[int, RefResult],
    read: Callable[[RefResult], Sequence[float]],
) -> dict[int, list[float]]:
    """Return what ``read`` takes from each solve, scaled by the policy's benefit."""
    benefit = dict(book.select("policy_id", "monthly_benefit").iter_rows())
    return {pid: [benefit[pid] * x for x in read(r)] for pid, r in solved.items()}


def held_for_benefit(solved: RefResult) -> list[float]:
    return solved.held[("disabled", "benefit")]


def held_net_of_premium(solved: RefResult, *, state: str) -> list[float]:
    """Return the benefit's reserve less the premium's, per unit of benefit."""
    return [
        benefit - PREMIUM_SHARE * premium
        for benefit, premium in zip(
            solved.held[(state, "benefit")],
            solved.held[(state, "premium")],
            strict=True,
        )
    ]


# --- the book against the claim triangle and the bucket chain ----------------------


def assign_the_four_columns(af: ActuarialFrame, g: StateGraph) -> None:
    """Assign the triangle's four columns from the product, as a model writes them."""
    af.active = g.occupancy(af, state="active")
    af.on_claim = g.occupancy(af, state="disabled")
    af.benefit_outgo = g.cashflow(af, "benefit")
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)


def reconcile_to_both(
    af: ActuarialFrame,
    triangle: Mapping[int, Mapping[str, np.ndarray]],
    closed_form: Mapping[int, Mapping[str, list[float]]],
) -> dict[str, dict[int, list[float]]]:
    """Hold the four columns to the triangle and the bucket chain; return them."""
    found: dict[str, dict[int, list[float]]] = {}
    for column in COLUMNS:
        got = collected(af, column)
        assert_reconciles(gaps(got, from_triangle(triangle, column)), column)
        assert_reconciles(
            gaps(got, {pid: values[column] for pid, values in closed_form.items()}),
            f"{column} against the bucket chain",
        )
        found[column] = got
    return found


def test_the_book_reconciles_to_the_claim_triangle_and_the_bucket_chain(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
) -> None:
    """Lives active and on claim, benefit outgo and DLR, folded by cohort."""
    af = projected(book)
    assign_the_four_columns(af, declare(af, tables))
    reconcile_to_both(af, triangle, closed_form)


def test_the_book_folded_policy_by_policy_gives_the_cohorts_values_to_the_bit(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A column the incidence reads differs by policy, so every policy folds alone.

    The column moves no rate -- the incidence is multiplied by exactly 1.0 --
    so the 40 folds of one policy each give what the cohorts give, bit for
    bit, and both reconcile to the two references.
    """
    by_cohort = projected(book)
    assign_the_four_columns(by_cohort, declare(by_cohort, tables))
    cohorts = {column: collected(by_cohort, column) for column in COLUMNS}

    built = folds_built(monkeypatch)
    af = projected(book)
    assign_the_four_columns(af, declare(af, tables, inert_key=True))
    alone = reconcile_to_both(af, triangle, closed_form)

    assert built, "no fold was built"
    for _spec, laid in built:
        assert "inert_key" in laid.keys
    assert book.select(pl.col("inert_key").n_unique()).item() == book.height
    assert to_the_bit(alone) == to_the_bit(cohorts)


def test_lives_and_cash_written_after_the_reserve_are_read_off_its_fold(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The reserve's line first: a model of the four columns folds once.

    Lives and cash read no discount, so the discounted fold the reserve lays
    answers them, each from its own state, with the bits a fold of their own
    gives.
    """
    lives_first = projected(book)
    assign_the_four_columns(lives_first, declare(lives_first, tables))
    on_their_own = {column: collected(lives_first, column) for column in COLUMNS}

    built = folds_built(monkeypatch)
    af = projected(book)
    g = declare(af, tables)
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    af.active = g.occupancy(af, state="active")
    af.on_claim = g.occupancy(af, state="disabled")
    af.benefit_outgo = g.cashflow(af, "benefit")
    shared = reconcile_to_both(af, triangle, closed_form)

    assert len(built) == 1
    assert to_the_bit(shared) == to_the_bit(on_their_own)


def test_the_book_reconciles_pooled_after_the_select_period_the_tree_proves(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """From 24 months on claim every rate is ultimate; the rate's own when says so.

    The triangle tracks every month on claim on its own; the product pools them
    into one rung from 24, and lays no cell past the rung to check it.
    """
    built = folds_built(monkeypatch)
    af = projected(book)
    assign_the_four_columns(af, declare(af, tables, ultimate_after=SELECT))
    reconcile_to_both(af, triangle, closed_form)
    assert built
    for spec, laid in built:
        assert pooled_at(spec, "disabled") == SELECT
        assert checked_past_the_rung(spec, laid) == []


def declare_pooled_on_values(
    af: ActuarialFrame, tables: Mapping[str, Table]
) -> StateGraph:
    """Declare the product pooled at 24, its select period ``af.select_months``.

    A column the tree cannot read ahead, so the pool is not provable and the
    kernel checks it on the rates' values, and on the benefit's.
    """
    g = StateGraph("ip", states=["active", "disabled", "lapsed", "dead", "off_claim"])
    g.clock("disabled", ultimate_after=SELECT)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    select = tables["select"].lookup(
        age_at_claim=age_at_claim, claim_month=on_claim.clip(0, SELECT - 1)
    )
    ultimate = tables["ultimate"].lookup(age=af.attained_age)
    g.probability("active", "disabled", tables["ix"].lookup(age=af.attained_age))
    g.probability("active", "lapsed", tables["wx"].lookup(age=af.attained_age))
    g.probability("active", "dead", tables["qx"].lookup(age=af.attained_age))
    g.probability(
        "disabled",
        "off_claim",
        when(on_claim < af.select_months).then(select).otherwise(ultimate),
    )
    g.pays(af.monthly_benefit, while_in="disabled", timing=BOP, name="benefit")
    return g


def test_the_book_reconciles_pooled_where_only_the_values_show_the_pool_exact(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    closed_form: dict[int, dict[str, list[float]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The select period read from a column: the kernel checks the pool on values."""
    built = folds_built(monkeypatch)
    af = projected(book)
    assign_the_four_columns(af, declare_pooled_on_values(af, tables))
    reconcile_to_both(af, triangle, closed_form)
    assert built
    for spec, laid in built:
        assert pooled_at(spec, "disabled") == SELECT
        assert checked_past_the_rung(spec, laid) == ["disabled"]


# --- forward and backward, and the referee's cells ---------------------------------


def premiums_from_triangle(
    book: pl.DataFrame, triangle: Mapping[int, Mapping[str, np.ndarray]]
) -> dict[int, list[float]]:
    """Return the premium income the triangle implies, negative as collected.

    Lives active at the start of each month pay the premium; nothing is paid
    at the horizon, the month cover ends.
    """
    want = {}
    for pid, premium in book.select("policy_id", "monthly_premium").iter_rows():
        active = triangle[pid]["active"]
        paying = np.arange(active.size) < active.size - 1
        want[pid] = list(-premium * active * paying)
    return want


def test_discounted_projected_cashflows_equal_the_reserve_of_an_active_life(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
) -> None:
    """Forward and backward agree: sum_t v^t (benefit(t) - premium(t)) = V_active.

    Benefit and premium are both paid at the start of month ``t``, so each is
    discounted by ``v^t``. A collected stream comes out of ``cashflow``
    negative, so the net cashflow is the sum of the two columns. The forward
    side is the triangle's: its benefit outgo, and its lives active times the
    premium.
    """
    af = projected(book)
    g = declare(af, tables, collects_premium=True)
    af.benefit_cf = g.cashflow(af, "benefit")
    af.premium_cf = g.cashflow(af, "premium")
    af.v_active = g.reserve(af, given="active", discount=DISCOUNT)
    assert_reconciles(
        gaps(collected(af, "benefit_cf"), from_triangle(triangle, "benefit_outgo")),
        "benefit cashflow",
    )
    assert_reconciles(
        gaps(collected(af, "premium_cf"), premiums_from_triangle(book, triangle)),
        "premium cashflow",
    )
    found = {}
    columns = ("policy_id", "benefit_cf", "premium_cf", "v_active")
    for pid, benefit_cf, premium_cf, v_active in (
        af.collect().select(columns).iter_rows()
    ):
        net = np.asarray(benefit_cf) + np.asarray(premium_cf)
        pv = float(np.sum(V ** np.arange(len(net)) * net))
        found[pid] = relative_gap([v_active], [pv])
    assert len(found) == book.height
    assert_reconciles(found, "PV of net cashflows against reserve(given='active')")


def test_dlr_beside_a_premium_is_the_referee_held_reserve_from_its_cells(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """At each month, lives on claim times the value of their future benefits.

    The reserve held in 'disabled' sums the benefit, paid, and the premium,
    collected; a disabled life never returns to active here, so the premium
    holds nothing there and the reserve is the benefit's alone.
    """
    af = projected(book)
    g = declare(af, tables, collects_premium=True)
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    assert_reconciles(gaps(collected(af, "dlr"), referee_dlr(book, None)), "DLR")


def test_dlr_with_recoveries_to_active_matches_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Claim termination split by the frame's recovery share: 0.6 recovers, 0.4 dies.

    A recovered life can disable again, so its later claims are part of the
    reserve held for it while it is on claim.
    """
    af = projected(book)
    g = declare(af, tables, recovers=True)
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    want = referee_dlr(book, RECOVERY_SHARE)
    assert_reconciles(gaps(collected(af, "dlr"), want), "DLR with recoveries")


def test_dlr_on_a_curve_discounts_each_month_at_its_own_factor(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Each month reads its own forward factor, ``DF(t + 1) / DF(t)``.

    At a flat rate every month discounts alike, so a factor read a month late
    or a month early gives the same reserve. On this curve it does not.
    """
    longest = projected(book.top_k(1, by="term_months"))
    longest.df = RISING_CURVE.discount_factor(longest.projection.t_years())
    df = longest.collect()["df"][0].to_list()
    assert df[0] == 1.0
    assert len({round(later / earlier, 9) for earlier, later in pairwise(df)}) > 1

    af = projected(book)
    g = declare(af, tables)
    af.dlr = g.held_reserve(af, state="disabled", discount=RISING_CURVE)
    solved = referee_spread(
        book,
        sojourns=(Sojourn("benefit", "disabled", BOP, at_unit_amount),),
        v=lambda t: df[t + 1] / df[t],
    )
    want = scaled_by_benefit(book, solved, held_for_benefit)
    assert_reconciles(gaps(collected(af, "dlr"), want), "DLR on a curve")


def test_a_wait_before_the_benefit_matches_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Nothing is paid until the months on claim reach the wait, read from a column."""
    book = book.with_columns(wait_months=pl.lit(WAIT_MONTHS))
    af = projected(book)
    g = declare(af, tables, pays_benefit=False)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing=BOP,
        name="benefit",
        pattern=when(g.time_in("disabled") >= af.wait_months).then(1.0).otherwise(0.0),
    )
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    af.benefit_outgo = g.cashflow(af, "benefit")
    solved = referee_spread(
        book, sojourns=(Sojourn("benefit", "disabled", BOP, after_the_wait),)
    )
    want = scaled_by_benefit(book, solved, held_for_benefit)
    assert_reconciles(gaps(collected(af, "dlr"), want), "DLR after a wait")
    paid = scaled_by_benefit(book, solved, lambda r: r.cashflow["benefit"])
    assert_reconciles(gaps(collected(af, "benefit_outgo"), paid), "outgo after a wait")


def test_a_benefit_period_matches_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """The benefit stops as the months on claim reach a period read from a column."""
    book = book.with_columns(benefit_period=pl.lit(BENEFIT_PERIOD_MONTHS))
    af = projected(book)
    g = declare(af, tables, benefit_months=af.benefit_period)
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    af.benefit_outgo = g.cashflow(af, "benefit")
    solved = referee_spread(
        book, sojourns=(Sojourn("benefit", "disabled", BOP, within_the_benefit_period),)
    )
    want = scaled_by_benefit(book, solved, held_for_benefit)
    assert_reconciles(gaps(collected(af, "dlr"), want), "DLR within a benefit period")
    paid = scaled_by_benefit(book, solved, lambda r: r.cashflow["benefit"])
    assert_reconciles(gaps(collected(af, "benefit_outgo"), paid), "outgo in the period")


def test_the_reserve_held_in_each_state_nets_a_recovered_life_s_premium(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """A life on claim that recovers pays premiums again, so both states read one.

    The reserve held is the benefit's less the premium's, in 'active' and in
    'disabled' alike, and the value at the start is the same difference.
    """
    af = projected(book)
    g = declare(af, tables, recovers=True, collects_premium=True)
    af.held_active = g.held_reserve(af, state="active", discount=DISCOUNT)
    af.held_disabled = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    af.value_at_start = g.reserve(af, given="active", discount=DISCOUNT)
    solved = referee_spread(
        book,
        sojourns=(
            Sojourn("benefit", "disabled", BOP, at_unit_amount),
            Sojourn("premium", "active", BOP, at_unit_amount),
        ),
        recovery_share=RECOVERY_SHARE,
    )
    assert all(max(r.held[("disabled", "premium")]) > 0 for r in solved.values())
    for column, state in (("held_active", "active"), ("held_disabled", "disabled")):
        net = functools.partial(held_net_of_premium, state=state)
        want = scaled_by_benefit(book, solved, net)
        assert_reconciles(gaps(collected(af, column), want), f"reserve in {state}")
    at_start = scaled_by_benefit(
        book,
        solved,
        lambda r: [r.value0["benefit"] - PREMIUM_SHARE * r.value0["premium"]],
    )
    assert_reconciles(
        gaps(
            {pid: [v] for pid, v in collected(af, "value_at_start").items()}, at_start
        ),
        "value at the start",
    )


# --- claims open at valuation --------------------------------------------------------


def open_claims() -> pl.DataFrame:
    """Twenty claims open at valuation, each a claimant age and months on claim.

    A claim ``d`` months old started ``d`` months before valuation, so its age
    at claim is the age then: ``age + (-d) // 12``, floor division, as the
    referee dates it. Every age at claim is 19 or more, inside the select
    table. Claims 90 months old at age 60 have 60 months left: seasoned claims
    that run off to expiry. The benefit cycles through the book's three
    levels, so the recombination multiplies a different amount on each.
    """
    claims = [(age, d) for age in CLAIMANT_AGES for d in MONTHS_ON_CLAIM]
    return pl.DataFrame(
        {
            "policy_id": list(range(1, len(claims) + 1)),
            "issue_age": [age for age, _ in claims],
            "monthly_benefit": [
                BENEFITS[i % len(BENEFITS)] for i in range(len(claims))
            ],
            "term_months": [(ip_basis.EXPIRY_AGE - age) * 12 for age, _ in claims],
            "months_on_claim": [d for _, d in claims],
            "age_at_claim": [age + (-d) // 12 for age, d in claims],
        }
    )


def claim_values(tables: Mapping[str, Table], *, seed_offset: int = 0) -> pl.DataFrame:
    """Value each open claim with ``reserve(given="disabled")``.

    ``seed_offset`` adds to the months on claim each claim is seeded at.
    """
    af = projected(open_claims())
    g = declare(af, dict(tables))
    time_in = af.months_on_claim + seed_offset if seed_offset else af.months_on_claim
    af.v_claim = g.reserve(
        af,
        given="disabled",
        time_in=time_in,
        entry={"age_at_claim": af.age_at_claim},
        discount=DISCOUNT,
    )
    return af.collect().select(
        "policy_id", "issue_age", "monthly_benefit", "months_on_claim", "v_claim"
    )


def open_claim_gaps(values: pl.DataFrame) -> dict[int, float]:
    """Return each claim's relative gap from the referee's seed-lane value."""
    found = {}
    for pid, age, benefit, d, v_claim in values.iter_rows():
        want = benefit * referee_open_claim(age, d)
        found[pid] = relative_gap([v_claim], [want])
    return found


def test_claims_open_at_valuation_match_the_referee_seed_lane(
    tables: dict[str, Table],
) -> None:
    """Twenty claims 0, 3, 12, 30 and 90 months old at four claimant ages.

    Each claim runs off on its own diagonal of the grid: select termination by
    its age at claim until 24 months on claim, ultimate by attained age after.
    """
    claims = open_claims()
    assert (claims["months_on_claim"] > claims["term_months"]).any()
    found = open_claim_gaps(claim_values(tables))
    assert len(found) == claims.height
    assert_reconciles(found, "open claim reserve")


# --- the comparison itself --------------------------------------------------------


@pytest.mark.parametrize(
    ("got", "want"),
    [
        ([0.0, 5.0, math.nan, 7.0], [0.0, 5.0, 6.0, 7.0]),
        ([0.0, 5.0, 6.0, 7.0], [0.0, 5.0, math.nan, 7.0]),
        ([0.0, 5.0, math.nan, 7.0], [0.0, 5.0, math.nan, 7.0]),
        ([0.0, 5.0, None, 7.0], [0.0, 5.0, 6.0, 7.0]),
        ([0.0, 5.0, math.inf, 7.0], [0.0, 5.0, 6.0, 7.0]),
    ],
    ids=["engine_nan", "reference_nan", "both_nan", "null", "infinite"],
)
def test_a_missing_number_in_a_later_month_fails_the_comparison(
    got: list[float | None], want: list[float | None]
) -> None:
    """A NaN, null or infinity past the first month fails, wherever it sits."""
    assert relative_gap(got, want) == math.inf
    with pytest.raises(AssertionError, match="policy 1"):
        assert_reconciles({1: relative_gap(got, want)}, "reserve")


def test_a_missing_number_for_a_later_policy_fails_the_comparison() -> None:
    """A NaN gap for a policy past the first fails, whatever its neighbours."""
    with pytest.raises(AssertionError, match="policy 2"):
        assert_reconciles({1: 0.0, 2: math.nan, 3: 1e-16}, "reserve")
    found = {
        1: relative_gap([0.0, 5.0], [0.0, 5.0]),
        2: relative_gap([0.0, math.nan], [0.0, 5.0]),
        3: relative_gap([0.0, 5.0], [0.0, 5.0]),
    }
    with pytest.raises(AssertionError, match="policy 2"):
        assert_reconciles(found, "reserve")


@pytest.mark.parametrize(
    "gap",
    [
        relative_gap([1.0, math.nan], [1.0, 2.0]),
        relative_gap([1.0, None], [1.0, 2.0]),
        relative_gap([1.0], [1.0, 2.0]),
        math.nan,
    ],
    ids=["nan", "null", "another_length", "nan_gap"],
)
def test_a_mistake_that_loses_a_number_does_not_count_as_caught(gap: float) -> None:
    """Only a number that moved shows a mistake; a lost one shows a broken run."""
    with pytest.raises(AssertionError, match="lost a number"):
        assert_caught({1: 0.5, 2: gap}, "a mistake")


def test_the_bits_tell_a_zero_s_sign_apart() -> None:
    """Equal as numbers, different to the bit."""
    assert [0.0] == [-0.0]
    assert to_the_bit({"dlr": {1: [0.0]}}) != to_the_bit({"dlr": {1: [-0.0]}})


# --- probes: each modelling mistake moves the reserve past the tolerance -------------


def mistaken_dlr(
    tables: Mapping[str, Table], book: pl.DataFrame, **mistake: object
) -> dict[int, list[float]]:
    """Return the DLR of the book declared with one mistake, a ``declare`` keyword."""
    af = projected(book)
    g = declare(af, dict(tables), **mistake)
    af.dlr = g.held_reserve(af, state="disabled", discount=DISCOUNT)
    return collected(af, "dlr")


def test_counting_months_on_claim_from_one_would_be_caught(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
) -> None:
    """The clock read one month ahead: the first month on claim counted as month 1.

    Claim termination is then read a month into the select table and goes
    ultimate a month early.
    """
    got = mistaken_dlr(tables, book, months_on_claim_offset=1)
    assert_caught(gaps(got, from_triangle(triangle, "dlr")), "a shifted clock")


def test_paying_the_benefit_at_the_end_of_the_month_would_be_caught(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
) -> None:
    """The benefit declared end of period when the basis pays it at the start."""
    got = mistaken_dlr(tables, book, benefit_timing=EOP)
    assert_caught(gaps(got, from_triangle(triangle, "dlr")), "end-of-period benefit")


def test_one_select_cell_ten_percent_high_would_be_caught(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
) -> None:
    """A transcription slip: age at claim 40, sixth month on claim, 10% high."""
    one_cell_high = ip_basis.ctr_select().with_columns(
        pl.when((pl.col("age_at_claim") == 40) & (pl.col("claim_month") == 5))
        .then(pl.col("ctr") * 1.1)
        .otherwise(pl.col("ctr"))
        .alias("ctr")
    )
    slipped = Table(
        name="dlr_gates_ctr_select_one_cell_high",
        source=one_cell_high,
        dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
        value="ctr",
    )
    got = mistaken_dlr({**tables, "select": slipped}, book)
    assert_caught(gaps(got, from_triangle(triangle, "dlr")), "one select cell 10% high")


def test_seeding_a_claim_one_month_too_old_would_be_caught(
    tables: dict[str, Table],
) -> None:
    """Months on claim at valuation off by one: each claim seeded at ``d + 1``.

    The claims 0, 3 and 12 months old move. Those 30 and 90 months old do not:
    past 24 months termination reads only the attained age, so one month more
    on claim changes nothing.
    """
    values = claim_values(tables, seed_offset=1)
    found = open_claim_gaps(values)
    assert_caught(found, "seeding at d + 1")
    months = dict(values.select("policy_id", "months_on_claim").iter_rows())
    select = {pid: gap for pid, gap in found.items() if months[pid] < SELECT}
    ultimate = {pid: gap for pid, gap in found.items() if months[pid] >= SELECT}
    assert all(gap > CAUGHT for gap in select.values()), select
    assert sorted({months[pid] for pid in ultimate}) == [30, 90]
    assert_reconciles(ultimate, "seeding a claim past the select period at d + 1")
