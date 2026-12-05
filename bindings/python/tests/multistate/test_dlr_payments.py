# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Each payment on the income protection book, held to two references.

The book and the declaration are the prototype's DLR gates': 40 policies
(``ip_basis.model_points(40, seed=7)``), issue ages 27 to 60, covered to 65,
declared as ``test_dlr_declaration.declare`` declares them, the benefit paid at
the start of each month on claim. Its cash is held to the claim triangle's
outgo (``dlr_reference``), and its reserve on claim to the triangle's reserve,
every policy, on the full grid and pooled after the select period both ways.
Every stream's cash, its reserve in each state and its value at start are held
to the per-cell referee for recoveries with a premium, for claims open at
valuation, and for a benefit period on the clock. Neither reference shares
code with the fold. Relative tolerance 1e-10, as the lives are held.
"""

from __future__ import annotations

import dataclasses
import functools
import math
from typing import TYPE_CHECKING

import polars as pl
import pytest
from polars.exceptions import ComputeError

from gaspatchio import _shape, when
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.state_graph_fold import stream_expr
from gaspatchio.multistate._fold import fold
from tests.multistate import dlr_reference, ip_basis
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import BOP, Sojourn, Transition, solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_dlr_occupancy import (
    assert_reconciles,
    checked_past_the_rung,
    folds_built,
)
from tests.multistate.test_fold_plan import (
    TOL,
    assert_each_policy_once,
    declare_guarded,
    gap,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import numpy as np

    from gaspatchio import ActuarialFrame
    from gaspatchio.assumptions import Table
    from gaspatchio.frame.lowering.state_graph_spec import Quantity
    from gaspatchio.multistate import StateGraph
    from gaspatchio.multistate._fold import Folded
    from tests.multistate.referee import RefModel

SELECT = ip_basis.SELECT_MONTHS
RECOVERY_SHARE = 0.6
REFEREE_AGES = (27, 34, 43, 51, 60)
CLAIMANT_AGES = (27, 40, 52, 60)
MONTHS_ON_CLAIM = (0, 3, 12, 30, 90)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("dlr_payments")


@pytest.fixture(scope="module")
def book() -> pl.DataFrame:
    return ip_basis.model_points(40, seed=7).with_columns(
        recovery_share=pl.lit(RECOVERY_SHARE),
        select_months=pl.lit(SELECT),
        monthly_premium=pl.col("monthly_benefit") * 0.03,
    )


@pytest.fixture(scope="module")
def triangle(book: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    """Return the claim triangle at the basis' own discount: outgo is undiscounted."""
    return dlr_reference.run(book)


@pytest.fixture(scope="module")
def undiscounted(book: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    """Return the claim triangle folded back at a discount of one."""
    return dlr_reference.run(book, v=1.0)


def _guarded(af: ActuarialFrame, tables: Mapping[str, Table]) -> StateGraph:
    """Pooled at 24 with the select period read from a column, the benefit paid."""
    g = declare_guarded(af, tables)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
    )
    return g


DECLARATIONS: dict[str, Callable[[ActuarialFrame, dict[str, Table]], StateGraph]] = {
    "full grid": declare,
    "pooled, proved": functools.partial(declare, ultimate_after=SELECT),
    "pooled, checked on values": _guarded,
}


def stream(
    folded: Folded, quantity: Quantity, payment: str, *, state: str | None = None
) -> dict[int, object]:
    """Return one stream's ``quantity`` at a unit amount, by policy."""
    out = folded.plan.select(
        "policy_id",
        stream_expr(folded.spec, quantity, payment, state=state).alias("value"),
    ).collect()
    assert_each_policy_once(out)
    return dict(zip(out["policy_id"].to_list(), out["value"].to_list(), strict=True))


def benefits(book: pl.DataFrame) -> dict[int, float]:
    """Return each policy's monthly benefit: what the benefit stream multiplies."""
    return dict(
        zip(book["policy_id"].to_list(), book["monthly_benefit"].to_list(), strict=True)
    )


def scaled(
    unit: Mapping[int, Sequence[float]], amounts: Mapping[int, float]
) -> dict[int, list[float]]:
    """Return each policy's unit values times its amount: the stream as paid."""
    return {pid: [amounts[pid] * x for x in values] for pid, values in unit.items()}


def referee(  # noqa: PLR0913 -- the referee model's knobs, as the declaration's
    age: int,
    *,
    k: int | None = None,
    recovery_share: float | None = None,
    benefit_months: int | None = None,
    premium: bool = False,
    ended: bool = False,
    v: float = 1.0,
) -> RefModel:
    """Return one policy of unit benefit as the referee states it, with its payments.

    The benefit at the start of each month on claim, for ``benefit_months``
    months if given; a premium at the start of each month active; a payment
    when a claim ends (``ended``); every month discounted by ``v``.
    """
    model = ip_ref_model(age, 1.0, k, recovery_share=recovery_share)

    def benefit(_t: int, d: int | None, _et: int | None) -> float:
        paid = benefit_months is None or (d is not None and d < benefit_months)
        return 1.0 if paid else 0.0

    sojourns = (Sojourn("benefit", "disabled", BOP, benefit),)
    if premium:
        sojourns += (Sojourn("premium", "active", BOP, lambda _t, _d, _et: 1.0),)
    transitions = (
        (Transition("ended", ("disabled", "off_claim"), lambda _t: 1.0),)
        if ended
        else ()
    )
    return dataclasses.replace(
        model, sojourns=sojourns, transitions=transitions, v=lambda _t: v
    )


@pytest.mark.parametrize("declared", DECLARATIONS)
def test_the_benefit_s_cash_is_the_triangle_s_outgo(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    declared: str,
) -> None:
    af = projected(book)
    folded = fold(af, DECLARATIONS[declared](af, tables))
    cash = scaled(stream(folded, "cashflow", "benefit"), benefits(book))
    want = {pid: answers["benefit_outgo"] for pid, answers in triangle.items()}
    assert_reconciles(cash, want, f"{declared}: the benefit's cash")


@pytest.mark.parametrize("declared", DECLARATIONS)
def test_the_reserve_on_claim_undiscounted_is_the_triangle_s(
    tables: dict[str, Table],
    book: pl.DataFrame,
    undiscounted: dict[int, dict[str, np.ndarray]],
    declared: str,
) -> None:
    af = projected(book)
    folded = fold(af, DECLARATIONS[declared](af, tables))
    held = scaled(stream(folded, "held", "benefit", state="disabled"), benefits(book))
    want = {pid: answers["dlr"] for pid, answers in undiscounted.items()}
    assert_reconciles(held, want, f"{declared}: the reserve on claim, undiscounted")


def test_every_stream_with_recoveries_and_a_premium_matches_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Termination splits 0.6 to active, 0.4 to dead; a recovered life pays again."""
    af = projected(book)
    folded = fold(af, declare(af, tables, recovers=True, collects_premium=True))
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    solved = {
        pid: solve(referee(age, recovery_share=RECOVERY_SHARE, premium=True), "active")
        for pid, age in spread.select("policy_id", "issue_age").iter_rows()
    }
    for name in ("benefit", "premium"):
        assert_reconciles(
            stream(folded, "cashflow", name),
            {pid: ref.cashflow[name] for pid, ref in solved.items()},
            f"the cash of {name}",
        )
        start = stream(folded, "value0", name)
        assert_reconciles(
            {pid: [start[pid]] for pid in solved},
            {pid: [ref.value0[name]] for pid, ref in solved.items()},
            f"the value at start of {name}",
        )
        for state in ("active", "disabled", "dead"):
            assert_reconciles(
                stream(folded, "held", name, state=state),
                {pid: ref.held[(state, name)] for pid, ref in solved.items()},
                f"the reserve of {name} held in {state}",
            )


def test_claims_open_at_valuation_pay_on_claim_and_when_it_ends(
    tables: dict[str, Table],
) -> None:
    """Twenty claims, a payment on each claim's end beside the benefit.

    The move out of 'disabled' is made from the claim's first month: lives
    that start on claim are on the seed lane from period 0, so a payment on
    the move is read from period 0, though no life ever reaches the claim's
    own grid.
    """
    claims = [(age, d) for age in CLAIMANT_AGES for d in MONTHS_ON_CLAIM]
    book = policies(
        [age for age, _ in claims],
        months_on_claim=[d for _, d in claims],
        age_at_claim=[age + (-d) // 12 for age, d in claims],
    )
    af = projected(book)
    g = declare(af, tables)
    g.pays(1.0, on=("disabled", "off_claim"), name="ended")
    folded = fold(
        af,
        g,
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    solved = {
        pid: solve(referee(age, ended=True), "disabled", d)
        for pid, (age, d) in enumerate(claims, start=1)
    }
    for name in ("benefit", "ended"):
        assert_reconciles(
            stream(folded, "cashflow", name),
            {pid: ref.cashflow[name] for pid, ref in solved.items()},
            f"open claims: the cash of {name}",
        )
        assert_reconciles(
            stream(folded, "held", name, state="disabled"),
            {pid: ref.held[("disabled", name)] for pid, ref in solved.items()},
            f"open claims: the reserve of {name} on claim",
        )
        start = stream(folded, "value0", name)
        assert_reconciles(
            {pid: [start[pid]] for pid in solved},
            {pid: [ref.value0[name]] for pid, ref in solved.items()},
            f"open claims: the value at start of {name}",
        )


# --- a pattern on the clock, and a pooled rung ------------------------------------


@pytest.mark.parametrize("pooled", [None, SELECT])
def test_a_benefit_period_on_the_clock_matches_the_referee(
    tables: dict[str, Table], pooled: int | None
) -> None:
    """Paid for the first 24 months on claim, read from a column, full and pooled."""
    af = projected(policies(REFEREE_AGES, benefit_period_months=[SELECT] * 5))
    g = declare(
        af, tables, ultimate_after=pooled, benefit_months=af.benefit_period_months
    )
    folded = fold(af, g)
    cash = stream(folded, "cashflow", "benefit")
    held = stream(folded, "held", "benefit", state="disabled")
    for pid, age in enumerate(REFEREE_AGES, start=1):
        ref = solve(referee(age, k=pooled, benefit_months=SELECT), "active")
        assert gap(cash[pid], ref.cashflow["benefit"]) <= TOL, pid
        assert gap(held[pid], ref.held[("disabled", "benefit")]) <= TOL, pid


def test_a_pattern_the_tree_cannot_read_ahead_is_checked_past_the_rung(
    tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rates prove the pool at 24; the benefit period, a column, does not.

    So 'disabled' is laid out past its rung for the kernel to hold the
    pattern there to the rung: the rates alone would not ask for it.
    """
    built = folds_built(monkeypatch)
    af = projected(policies([55], benefit_period_months=[SELECT]))
    g = declare(
        af, tables, ultimate_after=SELECT, benefit_months=af.benefit_period_months
    )
    fold(af, g)
    [(spec, laid)] = built
    assert checked_past_the_rung(spec, laid) == ["disabled"]


def test_a_pattern_written_to_settle_on_the_rung_is_not_checked(
    tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``g.time_in('disabled') < 24`` pooled at 24: every count from 24 is past it."""
    built = folds_built(monkeypatch)
    af = projected(policies([55]))
    fold(af, declare(af, tables, ultimate_after=SELECT, benefit_months=SELECT))
    [(spec, laid)] = built
    assert checked_past_the_rung(spec, laid) == []


def test_a_benefit_period_past_the_pooled_rung_is_refused_naming_the_pattern(
    tables: dict[str, Table],
) -> None:
    """Paid for 30 months, pooled at 24: one rung cannot stand for months 24 to 30."""
    af = projected(policies([55], benefit_period_months=[30]))
    g = declare(
        af, tables, ultimate_after=SELECT, benefit_months=af.benefit_period_months
    )
    folded = fold(af, g)
    with pytest.raises(ComputeError) as caught:
        folded.plan.collect()
    message = str(caught.value)
    assert message.startswith("StateGraph 'ip': 'disabled' pools every life 24 "), (
        message
    )
    assert "The pattern of 'benefit' is not: at t=" in message, message
    assert (
        "For 'disabled' that cap is g.time_in('disabled').clip(upper_bound=24)."
        in message
    ), message


# --- a policy with nothing left to value ------------------------------------------


def test_a_policy_with_no_period_left_is_paid_nothing_and_worth_nothing(
    tables: dict[str, Table],
) -> None:
    """The second policy is 65 at valuation: one boundary, no period.

    Its cash and its reserve are one 0.0, at its one boundary, and its value
    at start is 0.0; the first policy is valued as the referee values it.
    """
    af = projected(policies([55, 65]))
    folded = fold(af, declare(af, tables))
    held = stream(folded, "held", "benefit", state="disabled")
    assert stream(folded, "cashflow", "benefit")[2] == [0.0]
    assert held[2] == [0.0]
    assert stream(folded, "value0", "benefit")[2] == 0.0
    assert (
        gap(held[1], solve(referee(55), "active").held[("disabled", "benefit")]) <= TOL
    )


def test_an_empty_book_values_no_policy(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    af = projected(book.head(0))
    folded = fold(af, declare(af, tables))
    assert stream(folded, "cashflow", "benefit") == {}
    assert stream(folded, "held", "benefit", state="disabled") == {}
    assert stream(folded, "value0", "benefit") == {}


def test_a_claim_past_its_benefit_period_is_worth_nothing_and_never_negative(
    tables: dict[str, Table],
) -> None:
    """Four claims 30 months old, the benefit paid for 24: nothing is left to pay.

    Every period's cash, every boundary's reserve and the value at start are
    +0.0 -- not NaN, not -0.0 -- and the referee pays nothing either.
    """
    af = projected(
        policies(
            CLAIMANT_AGES,
            months_on_claim=[30] * len(CLAIMANT_AGES),
            age_at_claim=[age + (-30) // 12 for age in CLAIMANT_AGES],
        )
    )
    folded = fold(
        af,
        declare(af, tables, benefit_months=SELECT),
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )

    def nothing(value: float) -> bool:
        return value == 0.0 and math.copysign(1.0, value) > 0

    for values in stream(folded, "cashflow", "benefit").values():
        assert values, values
        assert all(map(nothing, values)), values
    for values in stream(folded, "held", "benefit", state="disabled").values():
        assert values, values
        assert all(map(nothing, values)), values
    assert all(map(nothing, stream(folded, "value0", "benefit").values()))
    for age in CLAIMANT_AGES:
        ref = solve(referee(age, benefit_months=SELECT), "disabled", 30)
        assert not any(ref.cashflow["benefit"]), age


# --- at a discount: 4% a year, monthly ----------------------------------------------

V_MONTHLY = ip_basis.V_MONTHLY


@pytest.mark.parametrize("declared", DECLARATIONS)
def test_the_reserve_on_claim_at_four_percent_is_the_triangle_s(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    declared: str,
) -> None:
    """The DLR itself: (1.04) ** (-1/12) a month, every policy, full and pooled."""
    af = projected(book)
    folded = fold(af, DECLARATIONS[declared](af, tables), discount=0.04)
    held = scaled(stream(folded, "held", "benefit", state="disabled"), benefits(book))
    want = {pid: answers["dlr"] for pid, answers in triangle.items()}
    assert_reconciles(held, want, f"{declared}: the reserve on claim at 4%")


def test_every_stream_at_four_percent_matches_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    af = projected(book)
    folded = fold(
        af, declare(af, tables, recovers=True, collects_premium=True), discount=0.04
    )
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    solved = {
        pid: solve(
            referee(age, recovery_share=RECOVERY_SHARE, premium=True, v=V_MONTHLY),
            "active",
        )
        for pid, age in spread.select("policy_id", "issue_age").iter_rows()
    }
    for name in ("benefit", "premium"):
        start = stream(folded, "value0", name)
        assert_reconciles(
            {pid: [start[pid]] for pid in solved},
            {pid: [ref.value0[name]] for pid, ref in solved.items()},
            f"the value at start of {name} at 4%",
        )
        for state in ("active", "disabled", "dead"):
            assert_reconciles(
                stream(folded, "held", name, state=state),
                {pid: ref.held[(state, name)] for pid, ref in solved.items()},
                f"the reserve of {name} held in {state} at 4%",
            )


def test_claims_open_at_valuation_at_four_percent_match_the_referee(
    tables: dict[str, Table],
) -> None:
    claims = [(age, d) for age in CLAIMANT_AGES for d in MONTHS_ON_CLAIM]
    af = projected(
        policies(
            [age for age, _ in claims],
            months_on_claim=[d for _, d in claims],
            age_at_claim=[age + (-d) // 12 for age, d in claims],
        )
    )
    folded = fold(
        af,
        declare(af, tables),
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
        discount=0.04,
    )
    solved = {
        pid: solve(referee(age, v=V_MONTHLY), "disabled", d)
        for pid, (age, d) in enumerate(claims, start=1)
    }
    assert_reconciles(
        stream(folded, "held", "benefit", state="disabled"),
        {pid: ref.held[("disabled", "benefit")] for pid, ref in solved.items()},
        "open claims: the reserve on claim at 4%",
    )
    start = stream(folded, "value0", "benefit")
    assert_reconciles(
        {pid: [start[pid]] for pid in solved},
        {pid: [ref.value0["benefit"]] for pid, ref in solved.items()},
        "open claims: the value at start at 4%",
    )


def test_a_rate_per_policy_discounts_each_policy_at_its_own_rate(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """A statutory rate by issue age: 3.5% under 40, 3% from 40."""
    af = projected(book)
    af.valuation_rate = when(af.issue_age < 40).then(0.035).otherwise(0.03)
    folded = fold(af, declare(af, tables), discount=af.valuation_rate)
    held = stream(folded, "held", "benefit", state="disabled")
    start = stream(folded, "value0", "benefit")
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    for pid, age in spread.select("policy_id", "issue_age").iter_rows():
        rate = 0.035 if age < 40 else 0.03
        ref = solve(referee(age, v=(1 + rate) ** (-1 / 12)), "active")
        assert gap(held[pid], ref.held[("disabled", "benefit")]) <= TOL, pid
        assert gap([start[pid]], [ref.value0["benefit"]]) <= TOL, pid
