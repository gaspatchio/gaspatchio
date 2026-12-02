# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A valuation's discount in the fold: a number, a rate per policy, or a Curve.

A number or a one-value column is an annual effective rate, converted on the
period's length: a period of h years is discounted by (1 + i) ** -h. A Curve is
read whole, its discount factor at each boundary of the projection, the first
taken as 1, and period k discounted by DF(t_k+1) / DF(t_k). The discount is a
member of the valuation, so two discounts are two folds. Cash and lives read
no discount. Anything else a model might hand over as a discount is refused
by name: a rate per period, a rate of -1 or less, a discount factor read
another way, and any discount on an axis with no length in years.
"""

from __future__ import annotations

import dataclasses
import datetime
import math
from fractions import Fraction
from typing import TYPE_CHECKING

import polars as pl
import pytest
from polars.exceptions import ComputeError

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._semantic.ir import Col, Lit
from gaspatchio.curves import Curve
from gaspatchio.errors import ValidationError
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.ingress import to_node
from gaspatchio.frame.lowering.state_graph_fold import (
    discount_factors,
    discount_of,
    seed_moves,
    stream_expr,
    undiscounted,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    FoldDiscount,
    fold_column,
    is_state_graph_column,
    valuation_reads,
)
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._fold import fold, prepare
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.referee import solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_payments import (
    CASH,
    STREAMS,
    exact,
    read,
    streams,
    three_state,
    three_state_referee,
)
from tests.multistate.test_fold_plan import TOL, gap

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio.multistate._fold import Folded

RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)
LOG_LINEAR = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0],
    rates=[0.03, 0.035, 0.04, 0.042],
    interpolation="log_linear",
)
SMITH_WILSON = Curve.fit_smith_wilson(
    tenors=[1.0, 5.0, 10.0, 20.0], rates=[0.03, 0.035, 0.04, 0.042]
)

# The three-state product at 4% a year on an annual step, v = 1/1.04 = 25/26:
# the recursions of test_fold_payments, each later value discounted a period.
HELD_AT_FOUR = {
    ("active", "benefit"): [Fraction(35875, 140608), Fraction(55, 676), 0, 0],
    ("active", "death"): [
        Fraction(34887, 562432),
        Fraction(2387, 67600),
        Fraction(121, 8125),
        0,
    ],
    ("active", "premium"): [
        Fraction(433, 169),
        Fraction(528, 325),
        Fraction(484, 625),
        0,
    ],
    ("disabled", "benefit"): [0, Fraction(995, 5408), Fraction(183, 1040), 0],
    ("disabled", "death"): [0, Fraction(199, 21632), Fraction(183, 20800), 0],
    ("disabled", "premium"): [0, 0, 0, 0],
}
START_AT_FOUR = {
    "benefit": Fraction(35875, 140608),
    "death": Fraction(34887, 562432),
    "premium": Fraction(433, 169),
}

# The same product on a discount that varies by period, v(t) = 1 / (1.02 + t / 100):
# 1/1.02 over the first year, 1/1.03 over the second, 1/1.04 over the third. With
# a(t) and d(t) the lives of test_fold_payments, and each stream on its own:
#   V_d(t) = v(t) ([benefit] + 0.05 [death] + 0.95 V_d(t+1))
#   V_a(t) = [premium] + v(t) (0.02 [death] + 0.1 V_d(t+1) + 0.88 V_a(t+1))
# The premium, paid at the start, is the only term outside v(t), and the factor
# on t+1's value is period t's own. A flat factor shows neither.
VARYING = Curve.from_zero_rates(
    tenors=[1.0, 2.0, 3.0],
    rates=[0.02, (1.02 * 1.03) ** (1 / 2) - 1, (1.02 * 1.03 * 1.04) ** (1 / 3) - 1],
)
HELD_VARYING = {
    ("active", "benefit"): [Fraction(35875, 136578), Fraction(110, 1339), 0, 0],
    ("active", "death"): [
        Fraction(34783, 546312),
        Fraction(2387, 66950),
        Fraction(121, 8125),
        0,
    ],
    ("active", "premium"): [
        Fraction(13657, 5253),
        Fraction(4202, 2575),
        Fraction(484, 625),
        0,
    ],
    ("disabled", "benefit"): [0, Fraction(995, 5356), Fraction(183, 1040), 0],
    ("disabled", "death"): [0, Fraction(199, 21424), Fraction(183, 20800), 0],
    ("disabled", "premium"): [0, 0, 0, 0],
}
START_VARYING = {
    "benefit": Fraction(35875, 136578),
    "death": Fraction(34783, 546312),
    "premium": Fraction(13657, 5253),
}


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def two_state() -> StateGraph:
    g = StateGraph("two", states=["active", "dead"])
    g.probability("active", "dead", 0.01)
    g.pays(1.0, on=("active", "dead"), name="death")
    return g


def monthly(periods: int) -> ActuarialFrame:
    """Return one policy on a fixed monthly step: boundary k is k / 12 years exactly."""
    return ActuarialFrame(pl.DataFrame({"policy_id": [1]})).projection.set(
        n_periods=periods, steps_per_year=12
    )


def at_the_boundaries(curve: Curve) -> Callable[[int], float]:
    """Return the referee's factor: DF((t+1)/12) / DF(t/12), with DF(0) = 1."""

    def v(t: int) -> float:
        before = 1.0 if t == 0 else float(curve.discount_factor(t / 12))
        return float(curve.discount_factor((t + 1) / 12)) / before

    return v


# --- each payment on its own timing, discounted -------------------------------------


def test_each_payment_is_discounted_on_its_own_timing() -> None:
    """4% a year, annually: a start payment undiscounted, the rest one period."""
    af, g = three_state(steps_per_year=1)
    got = streams(fold(af, g, discount=0.04))
    ref = solve(three_state_referee(1 / 1.04), "active")
    for (state, name), hand in HELD_AT_FOUR.items():
        held = got[f"held {state} {name}"]
        assert gap(held, exact(hand)) <= TOL, (state, name)
        assert gap(held, ref.held[(state, name)]) <= TOL, (state, name)
    for name, hand in START_AT_FOUR.items():
        assert gap([got[f"start {name}"]], [float(hand)]) <= TOL, name
        assert gap([got[f"start {name}"]], [ref.value0[name]]) <= TOL, name


def test_each_payment_is_discounted_by_its_own_period_s_factor() -> None:
    """A discount varying by period, against exact fractions and the referee.

    A flat factor reads the same a period late, and at a factor of one a start
    and an end payment value alike: only a factor that varies, on a product
    paying at the start, at the end and on a move, tells those apart.
    """
    af, g = three_state(steps_per_year=1)
    got = streams(fold(af, g, discount=VARYING))
    ref = solve(
        dataclasses.replace(three_state_referee(1.0), v=lambda t: 1 / (1.02 + t / 100)),
        "active",
    )
    for (state, name), hand in HELD_VARYING.items():
        held = got[f"held {state} {name}"]
        assert gap(held, exact(hand)) <= TOL, (state, name)
        assert gap(held, ref.held[(state, name)]) <= TOL, (state, name)
    for name, hand in START_VARYING.items():
        assert gap([got[f"start {name}"]], [float(hand)]) <= TOL, name
        assert gap([got[f"start {name}"]], [ref.value0[name]]) <= TOL, name
    for name, hand in CASH.items():
        assert gap(got[f"cash {name}"], exact(hand)) <= TOL, name


def test_cash_and_lives_read_no_discount() -> None:
    """The cash is the undiscounted figures, and the lives are the same bits."""
    af, g = three_state(steps_per_year=1)
    discounted, bare = fold(af, g, discount=0.04), fold(af, g)
    got = streams(discounted)
    for name, hand in CASH.items():
        assert gap(got[f"cash {name}"], exact(hand)) <= TOL, name

    def lives_and_cash(folded: Folded) -> dict[str, object]:
        exprs = {
            state: pl.col(folded.occupancy(state))
            for state in ("active", "disabled", "dead")
        }
        exprs |= {
            f"cash {name}": stream_expr(folded.spec, "cashflow", name)
            for name in STREAMS
        }
        return read(folded, **exprs)[1]

    assert lives_and_cash(discounted) == lives_and_cash(bare)


# --- the discount in each form a modeller holds -------------------------------------


@pytest.mark.parametrize(
    "curve",
    [RISING, LOG_LINEAR, SMITH_WILSON],
    ids=["linear", "log-linear", "smith-wilson"],
)
def test_a_curve_is_read_whole_at_the_projection_s_boundaries(curve: Curve) -> None:
    """Thirty years monthly; the referee folds back at DF(t+1) / DF(t), DF(0) = 1.

    Log-linear and Smith-Wilson curves have no spot rate at 0; their factor
    there is 1, as the first boundary's is taken to be.
    """
    af, g = three_state(periods=360)
    got = streams(fold(af, g, discount=curve))
    ref = solve(
        dataclasses.replace(
            three_state_referee(1.0), horizon=360, v=at_the_boundaries(curve)
        ),
        "active",
    )
    for name in STREAMS:
        assert gap([got[f"start {name}"]], [ref.value0[name]]) <= TOL, name
        for state in ("active", "disabled"):
            held = got[f"held {state} {name}"]
            assert gap(held, ref.held[(state, name)]) <= TOL, (state, name)


def test_a_curve_discounts_policies_of_different_terms_each_over_its_own_periods() -> (
    None
):
    """A calendar axis, its periods differing by policy: a death benefit of one."""
    book = policies([55, 60])
    folded = fold(projected(book), two_state(), discount=RISING)
    start = stream_expr(folded.spec, "value0", "death")
    got = folded.plan.select("policy_id", start.alias("start")).collect()
    v = at_the_boundaries(RISING)
    for pid, term, held in zip(
        book["policy_id"], book["term_months"], got["start"], strict=True
    ):
        hand, factor = 0.0, 1.0
        for t in range(term):
            factor *= v(t)
            hand += 0.99**t * 0.01 * factor
        assert gap([held], [hand]) <= TOL, pid


def test_a_curve_s_factors_multiply_to_its_own_30_year_factor_to_the_bit() -> None:
    """The factors are DF(t_k+1) / DF(t_k): over 360 months they are DF(30), exactly.

    The curve is read whole, not a rate read off it: the reserve of a payment
    of 1 at 30 years is the curve's own factor, to the kernel's backward
    fold's rounding.
    """
    af = monthly(360)
    g = StateGraph("certain", states=["active", "dead"])
    g.probability("active", "dead", 0.0)
    g.pays(
        1.0,
        while_in="active",
        timing="end_of_period",
        name="maturity",
        pattern=when(af.month == 359).then(1.0).otherwise(0.0),
    )
    prepared = prepare(af, g, discount=RISING)
    assert prepared.discount is not None
    factors = (
        af._df.select(  # noqa: SLF001 -- the frame's plan
            v=discount_factors(
                discount_of(prepared.discount),
                years=1 / 12,
                on_frame=LoweringContext(frame=af),
            )
        )
        .collect()["v"][0]
        .to_list()
    )
    assert len(factors) == 360
    assert math.prod(factors) == RISING.discount_factor(30.0)
    folded = fold(af, g, discount=RISING)
    start = read(folded, start=stream_expr(folded.spec, "value0", "maturity"))[1]
    assert gap([start["start"]], [RISING.discount_factor(30.0)]) <= 1e-13


def test_the_discount_is_carried_as_the_valuation_s_tree() -> None:
    af = projected(policies([55]))
    g = two_state()
    rate = prepare(af, g, discount=0.04)
    curve = prepare(af, g, discount=RISING)
    assert rate.discount == Lit(0.04)
    assert rate.spec.discount == FoldDiscount("rate", Lit(0.04))
    assert curve.spec.discount is not None
    assert curve.spec.discount.kind == "curve"
    assert prepare(af, g).discount is None
    assert prepare(af, g).spec.discount is None


def test_a_valuation_s_name_carries_its_discount() -> None:
    """Two discounts are two folds; one twice is one; none is the lives' own."""
    af = projected(policies([55]))
    g = two_state()
    named = {
        label: prepare(af, g, discount=discount).spec.column
        for label, discount in (
            ("none", None),
            ("zero", 0.0),
            ("four", 0.04),
            ("five", 0.05),
        )
    }
    assert len(set(named.values())) == 4
    assert all(
        is_state_graph_column(fold_column(name, "occ_0")) for name in named.values()
    )
    assert prepare(af, g, discount=0.04).spec.column == named["four"]
    assert prepare(af, g).spec.column == named["none"]
    assert (
        prepare(af, g, discount=RISING).spec.column
        != prepare(af, g, discount=LOG_LINEAR).spec.column
    )


# --- the discount's forms refused, by name -------------------------------------------


@pytest.mark.parametrize("frequency", ["weekly", "daily"])
@pytest.mark.parametrize("discount", [0.04, RISING], ids=["rate", "curve"])
def test_a_discount_on_an_axis_with_no_length_in_years_is_refused(
    frequency: str, discount: object
) -> None:
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1]})).projection.set(
        start_date=datetime.date(2026, 1, 1), n_periods=10, frequency=frequency
    )
    with pytest.raises(
        ValidationError,
        match=f"A year is no whole number of this projection's '{frequency}' periods",
    ):
        fold(af, two_state(), discount=discount)


def test_a_rate_per_period_is_refused_naming_the_curve() -> None:
    af = projected(policies([55]))
    af.forward = af.month * 0.0 + 0.03
    with pytest.raises(
        ValidationError, match=r"discount=af\.forward holds a value per period"
    ) as caught:
        fold(af, two_state(), discount=af.forward)
    message = str(caught.value)
    assert "Pass the yield curve itself, discount=curve," in message, message
    assert "a spot rate read as the rate over each period overstates" in message


@pytest.mark.parametrize("rate", [-1, -1.5])
def test_a_rate_of_minus_one_or_less_is_refused(rate: float) -> None:
    af = projected(policies([55]))
    with pytest.raises(
        ValidationError,
        match=r"is an annual effective rate, and a rate of -1 or less discounts",
    ):
        fold(af, two_state(), discount=rate)


def test_a_rate_that_is_not_a_finite_number_is_refused() -> None:
    af = projected(policies([55]))
    with pytest.raises(
        ValidationError, match="discount= is nan, which is not a finite"
    ):
        fold(af, two_state(), discount=math.nan)


def test_a_discount_factor_read_another_way_is_refused() -> None:
    """A factor at ten years, one per policy, read as a rate would be 74%."""
    af = projected(policies([55]))
    af.ten = af.issue_age * 0.0 + 10.0
    with pytest.raises(
        ValidationError,
        match=(
            r"reads a discount factor, curve\.discount_factor\(\.\.\.\), and the "
            r"discount is an annual effective rate per policy, or a Curve"
        ),
    ):
        fold(af, two_state(), discount=RISING.discount_factor(af.ten))


def test_a_column_the_frame_lacks_is_refused_as_the_discount_s() -> None:
    af = projected(policies([55]))
    other = projected(policies([55], valuation_rate=[0.04]))
    with pytest.raises(
        ValidationError,
        match=r"discount= reads af\.valuation_rate, which this frame does not have",
    ):
        fold(af, two_state(), discount=other.valuation_rate)


def test_a_rate_that_is_text_is_refused() -> None:
    af = projected(policies([55], basis=["statutory"]))
    with pytest.raises(
        TypeError,
        match=r"^discount=: the value it reads -- the column 'basis' -- is text",
    ):
        fold(af, two_state(), discount=af.basis)


@pytest.mark.parametrize(
    ("second", "said"),
    [
        (-2.0, r"discount=af\.valuation_rate is -2\.0 for one or more policies"),
        (math.nan, r"discount=af\.valuation_rate is nan for one or more policies"),
        (None, r"discount=af\.valuation_rate is missing for one or more policies"),
    ],
)
def test_a_rate_per_policy_the_fold_cannot_read_is_refused_when_the_plan_runs(
    second: float | None, said: str
) -> None:
    af = projected(policies([55, 60], valuation_rate=[0.04, second]))
    folded = fold(af, two_state(), discount=af.valuation_rate)
    with pytest.raises(ComputeError, match=said):
        folded.plan.collect()


def test_a_curve_whose_factor_is_no_positive_number_is_refused_when_the_plan_runs() -> (
    None
):
    """Zero rates falling through -100% between one and two years: no discount there."""
    broken = Curve.from_zero_rates(tenors=[1.0, 2.0], rates=[0.03, -1.5])
    af = monthly(36)
    folded = fold(af, two_state(), discount=broken)
    with pytest.raises(
        ComputeError,
        match=(
            r"discount= \(a Curve, read at the projection's boundaries\) discounts "
            r"period \d+ by nan, which is not a positive finite number"
        ),
    ):
        folded.plan.collect()


def test_a_column_of_discount_factors_is_refused_as_the_formula_is() -> None:
    """A factor at ten years read as a rate would be 67.6%, and it is a plain column."""
    af = projected(policies([55], ten=[10.0]))
    af.df10 = RISING.discount_factor(af.ten)
    with pytest.raises(
        ValidationError, match=r"discount=af\.df10 reads a discount factor"
    ):
        fold(af, two_state(), discount=af.df10)


def test_a_column_of_a_curve_s_factors_by_period_is_refused_naming_the_curve() -> None:
    af = monthly(12)
    af.factors = RISING.discount_factor(af.projection.t_years())
    with pytest.raises(ValidationError, match="Pass the yield curve itself"):
        fold(af, two_state(), discount=af.factors)


def test_a_column_of_a_curve_s_spot_rate_is_a_rate() -> None:
    """A spot rate at a term is one annual effective rate, which the discount is."""
    af = projected(policies([55], ten=[10.0]))
    af.spot = RISING.spot_rate(af.ten)
    assert fold(af, two_state(), discount=af.spot).spec.discount == FoldDiscount(
        "rate", Col("spot")
    )


def test_a_column_written_from_a_factor_as_a_rate_is_judged_as_it_now_stands() -> None:
    """Its live definition is what the frame reads, and a rate is what it now holds."""
    af = projected(policies([55], ten=[10.0]))
    af.df10 = RISING.discount_factor(af.ten)
    af.df10 = af.ten * 0.004
    assert fold(af, two_state(), discount=af.df10).spec.discount is not None


@pytest.mark.parametrize(
    "column",
    [
        pl.Series("held", [[0.03, 0.03]], dtype=pl.Array(pl.Float64, 2)),
        pl.Series("held", [{"rate": 0.03}]),
    ],
    ids=["array", "struct"],
)
def test_a_rate_that_holds_no_number_is_refused_in_the_model_s_words(
    column: pl.Series,
) -> None:
    af = projected(policies([55]).with_columns(column))
    with pytest.raises(
        ValidationError,
        match=r"discount=af\.held holds .*, and the discount is one annual effective",
    ) as refused:
        fold(af, two_state(), discount=af.held)
    assert "col(" not in str(refused.value)


@pytest.mark.parametrize(
    ("ages", "moved"),
    [([55, 60], -12), ([55, 60], 12), ([65, 63], 12)],
    ids=["shorter", "longer", "a policy with no period left"],
)
def test_a_curve_over_a_term_rewritten_after_projecting_goes_back_to_the_projection(
    ages: list[int], moved: int
) -> None:
    """The boundaries read the rewritten term, and the periods the term projected."""
    af = projected(policies(ages))
    af.term_months = af.term_months + moved
    folded = fold(af, two_state(), discount=RISING)
    with pytest.raises(ComputeError, match=r"af\.projection\.set\(\.\.\.\)") as refused:
        folded.plan.collect()
    message = str(refused.value)
    assert "discount= (a Curve" in message, message
    assert "multistate_clock" not in message, message


def test_a_curve_on_a_policy_with_no_period_left_discounts_nothing() -> None:
    af = projected(policies([65, 63]))
    folded = fold(af, two_state(), discount=RISING)
    value = stream_expr(folded.spec, "value0", "death")
    got = folded.plan.select("policy_id", value.alias("start")).collect()
    assert got.filter(pl.col("policy_id") == 1)["start"].to_list() == [0.0]


def test_a_rate_that_is_a_flag_is_refused() -> None:
    """True read as a number is 100% a year."""
    af = projected(policies([55, 60], statutory=[True, False]))
    with pytest.raises(
        ValidationError,
        match=r"discount=af\.statutory is a yes/no flag rather than a rate",
    ):
        fold(af, two_state(), discount=af.statutory)


def test_a_curve_read_at_another_projection_s_boundaries_is_refused() -> None:
    """Of equal number they would discount this frame's periods by another's."""
    af = monthly(12)
    other = monthly(12).projection.set(n_periods=12, steps_per_year=4)
    with pytest.raises(ValidationError, match="the boundaries of another projection"):
        fold(
            af, two_state(), discount=RISING.discount_factor(other.projection.t_years())
        )


def test_a_curve_read_at_this_projection_s_boundaries_is_the_curve() -> None:
    af = monthly(12)
    written = RISING.discount_factor(af.projection.t_years())
    g = two_state()
    assert (
        prepare(af, g, discount=written).spec.column
        == prepare(af, g, discount=RISING).spec.column
    )


# --- a discount that cannot be read is said of the discount ------------------------

SAID_OF_A_TOTAL = "adds up past the largest number"


def annual(step_years: float = 1.0, **columns: list[object]) -> ActuarialFrame:
    """Return one policy for each value of ``columns``, on an annual-or-longer step."""
    rows = len(next(iter(columns.values()), [1]))
    return ActuarialFrame(
        pl.DataFrame({"policy_id": list(range(1, rows + 1)), **columns})
    ).projection.set(n_periods=3, step_years=step_years)


@pytest.mark.parametrize(
    ("rate", "said"),
    [
        (math.nan, r"discount=af\.rate is nan for one or more policies"),
        (math.inf, r"discount=af\.rate is inf for one or more policies"),
        (-math.inf, r"discount=af\.rate is -inf for one or more policies"),
    ],
)
def test_a_rate_that_is_no_finite_number_is_said_of_the_discount_not_of_a_total(
    rate: float, said: str
) -> None:
    """The fold's check on its answer would read NaN and blame a pattern."""
    af = annual(rate=[rate])
    with pytest.raises(ComputeError, match=said) as refused:
        fold(af, two_state(), discount=af.rate).plan.collect()
    assert SAID_OF_A_TOTAL not in str(refused.value)


@pytest.mark.parametrize(
    ("rate", "comes_to"), [(-1 + 1e-15, "comes to inf"), (1e300, "comes to 0.0")]
)
def test_a_rate_whose_factor_leaves_what_a_double_holds_is_said_of_the_discount(
    rate: float, comes_to: str
) -> None:
    """Above -1 and finite, and over thirty years no positive finite factor."""
    af = annual(30.0, rate=[rate])
    with pytest.raises(ComputeError, match=comes_to) as refused:
        fold(af, two_state(), discount=af.rate).plan.collect()
    message = str(refused.value)
    assert "discount=af.rate is" in message, message
    assert SAID_OF_A_TOTAL not in message


@pytest.mark.parametrize("rates", [[0.03, -1.5], [0.03, -1.0]], ids=["below", "at"])
def test_a_curve_with_no_factor_is_said_of_the_discount_not_of_a_total(
    rates: list[float],
) -> None:
    """Spot rates through -100%: a factor that is NaN, or a boundary's of infinity."""
    broken = Curve.from_zero_rates(tenors=[1.0, 2.0], rates=rates)
    with pytest.raises(ComputeError, match="not a positive finite number") as refused:
        fold(monthly(36), two_state(), discount=broken).plan.collect()
    message = str(refused.value)
    assert "discount= (a Curve" in message, message
    assert "is not one" not in message, message
    assert SAID_OF_A_TOTAL not in message


def test_a_finite_discount_compounding_past_a_double_says_the_discount_too() -> None:
    """Every factor finite and the total not: a real overflow, the discount a cause."""
    g = StateGraph("kept", states=["active", "dead"])
    g.probability("active", "dead", 0.0)
    g.pays(1.0, while_in="active", timing="end_of_period", name="annuity")
    with pytest.raises(ComputeError) as refused:
        fold(monthly(2000), g, discount=-0.9999999999).plan.collect()
    message = str(refused.value)
    assert f"what it pays, discounted, {SAID_OF_A_TOTAL}" in message, message
    assert "Correct the scale of the pattern or the discount" in message


def test_a_rate_on_a_policy_with_no_period_left_is_not_read() -> None:
    """A policy at the end of its term discounts nothing, so its rate may be missing."""
    af = projected(policies([65, 55], valuation_rate=[None, 0.04]))
    folded = fold(af, two_state(), discount=af.valuation_rate)
    value = stream_expr(folded.spec, "value0", "death")
    got = folded.plan.select("policy_id", value.alias("start")).collect()
    assert got.filter(pl.col("policy_id") == 1)["start"].to_list() == [0.0]
    assert got.filter(pl.col("policy_id") == 2)["start"].to_list() != [0.0]


# --- the discount's columns are the valuation's own reads ----------------------------


def _claims() -> ActuarialFrame:
    return projected(
        policies(
            [55, 60],
            months_on_claim=[3, 30],
            age_at_claim=[54, 57],
            valuation_rate=[0.04, 0.035],
        )
    )


def _seeded(af: ActuarialFrame) -> dict[str, object]:
    return {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }


def test_a_valuation_reads_its_discount_s_columns_after_its_seeds() -> None:
    af = _claims()
    g = declare(af, ip_tables("fold_discount_reads"))
    rate = prepare(af, g, discount=af.valuation_rate, **_seeded(af)).spec
    curve = prepare(af, g, discount=RISING, **_seeded(af)).spec
    assert valuation_reads(rate) == (
        "months_on_claim",
        "age_at_claim",
        "valuation_rate",
    )
    assert valuation_reads(curve) == ("months_on_claim", "age_at_claim", "term_months")


def test_a_moved_discount_column_is_passed_again_as_the_discount() -> None:
    af = _claims()
    g = declare(af, ip_tables("fold_discount_moves"))
    column = prepare(af, g, discount=af.valuation_rate, **_seeded(af)).spec
    formula = prepare(af, g, discount=af.valuation_rate + 0.01, **_seeded(af)).spec
    curve = prepare(af, g, discount=RISING, **_seeded(af)).spec
    assert seed_moves(column, "valuation_rate", it="that column") == (
        "pass that column as discount="
    )
    assert seed_moves(formula, "valuation_rate", it="that column") == (
        "pass discount= (an expression reading af.valuation_rate) again as the "
        "same expression with the new column in place of 'valuation_rate'"
    )
    assert seed_moves(curve, "term_months", it="that column") == (
        "project the frame again with af.projection.set(...) and pass discount= "
        "the same Curve, which reads the boundaries that projection lays"
    )


@pytest.mark.parametrize("discount", [0.04, RISING], ids=["rate", "curve"])
def test_a_valuation_undiscounted_is_the_one_a_read_of_its_lives_files(
    discount: object,
) -> None:
    af = _claims()
    g = declare(af, ip_tables("fold_discount_bare"))
    held = prepare(af, g, discount=discount, **_seeded(af))
    assert undiscounted(held.spec, held.run) == prepare(af, g, **_seeded(af)).spec


def test_a_discount_written_by_hand_as_a_factor_is_refused_by_the_record() -> None:
    af = projected(policies([55], ten=[10.0]))
    tree = to_node(RISING.discount_factor(af.ten))
    with pytest.raises(ValueError, match="the record was not written by the product"):
        discount_of(tree)
