# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A stream paid 1 on a move, valued with other streams, is warned of and valued.

A model counts the lives making a move -- new claims, deaths from claim -- with
``g.pays(1.0, on=(src, dst))`` read back by ``g.cashflow``; the same declaration
is also the textbook unit benefit. ``g.reserve`` and ``g.held_reserve`` value
every declared stream when ``payments=`` is not given, so a count beside other
streams enters the reserve as money. 1.0.0 said nothing. Both reads now warn at
the modeller's line, once, and value exactly what they valued before: naming
the streams in ``payments=`` says which the stream is.
"""

from __future__ import annotations

import datetime
import warnings

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._warning import GaspatchioWarning
from gaspatchio.multistate import StateGraph


def _frame() -> ActuarialFrame:
    book = pl.DataFrame(
        {
            "policy_id": [1, 2],
            "inception": [0.125, 0.05],
            "benefit": [100.0, 50.0],
            "ones": [1.0, 1.0],
        }
    )
    return ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=4, frequency="monthly"
    )


def _product(af: ActuarialFrame) -> StateGraph:
    """Income protection paying a benefit while disabled; no stream on a move yet."""
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", 0.0625)
    g.probability("disabled", "dead", 0.25)
    g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    return g


DOORS = {
    "reserve": lambda g, af, **kw: g.reserve(af, given="active", discount=0.04, **kw),
    "held_reserve": lambda g, af, **kw: g.held_reserve(
        af, state="disabled", discount=0.04, **kw
    ),
}
VERBS = ["pays", "collects"]


def _collected(af: ActuarialFrame, read: object) -> list[object]:
    af.value = read
    return af.collect()["value"].to_list()


def _silently(read: object) -> object:
    """Run ``read()`` with any GaspatchioWarning raised as an error."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", GaspatchioWarning)
        return read()  # type: ignore[operator]


@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("amount", [1, 1.0], ids=["int", "float"])
def test_a_unit_stream_on_a_move_beside_others_is_warned_of(
    door: str, verb: str, amount: float
) -> None:
    af = _frame()
    g = _product(af)
    getattr(g, verb)(amount, on=("disabled", "dead"), name="claims_ended")
    with pytest.warns(GaspatchioWarning) as caught:
        DOORS[door](g, af)
    (warning,) = caught.list
    assert not issubclass(warning.category, FutureWarning)
    assert str(warning.message) == (
        f"g.{door}() was given no payments=, so stream 'claims_ended' "
        f"(g.{verb}(1.0, on=('disabled', 'dead'))) is valued with the product's "
        "other streams. A stream paid 1 on a move may be a count of the lives "
        "making it or a unit benefit. Say which by naming the streams to value in "
        "payments=: payments=['benefit'] if it is a count, "
        "payments=['benefit', 'claims_ended'] if it is a benefit. To count the "
        "lives making a move, read g.movements(af, 'disabled', 'dead') instead; it "
        "is never valued."
    )
    assert warning.filename == __file__


def test_two_unit_streams_are_named_together() -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    g.pays(1.0, on=("active", "disabled"), name="new_claims")
    with pytest.warns(GaspatchioWarning) as caught:
        g.reserve(af, given="active", discount=0.04)
    assert str(caught.list[0].message) == (
        "g.reserve() was given no payments=, so streams 'claims_ended' "
        "(g.pays(1.0, on=('disabled', 'dead'))), 'new_claims' (g.pays(1.0, "
        "on=('active', 'disabled'))) are valued with the product's other streams. "
        "A stream paid 1 on a move may be a count of the lives making it or a unit "
        "benefit. Say which by naming the streams to value in payments=: "
        "payments=['benefit'] if they are counts, "
        "payments=['benefit', 'claims_ended', 'new_claims'] if they are benefits. "
        "To count the lives making a move, read g.movements(af, 'disabled', 'dead') "
        "instead; it is never valued."
    )


@pytest.mark.parametrize("door", sorted(DOORS))
def test_the_value_is_the_one_valued_before(door: str) -> None:
    """The warning changes nothing: every stream is valued, as in 1.0.0."""
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    with pytest.warns(GaspatchioWarning):
        every = DOORS[door](g, af)
    af.every = every
    af.benefit_only = DOORS[door](g, af, payments=["benefit"])
    af.count_only = DOORS[door](g, af, payments=["claims_ended"])
    frame = af.collect()
    for whole, one, other in zip(
        frame["every"].to_list(),
        frame["benefit_only"].to_list(),
        frame["count_only"].to_list(),
        strict=True,
    ):
        if isinstance(whole, list):
            assert whole == pytest.approx(
                [a + b for a, b in zip(one, other, strict=True)], rel=1e-14
            )
            assert whole != pytest.approx(one)
        else:
            assert whole == pytest.approx(one + other, rel=1e-14)
            assert whole != pytest.approx(one)


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_sole_unit_stream_is_valued_as_asked(door: str) -> None:
    """An assurance factor: the value of 1 on the move, the product's one stream."""
    af = _frame()
    g = StateGraph("term", states=["active", "dead"])
    g.probability("active", "dead", 0.01)
    g.pays(1.0, on=("active", "dead"), name="death")
    read = {
        "reserve": lambda: g.reserve(af, given="active", discount=0.04),
        "held_reserve": lambda: g.held_reserve(af, state="active", discount=0.04),
    }[door]
    assert len(_collected(af, _silently(read))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_unit_stream_with_a_pattern_carries_its_own_amount(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="lump_sum", pattern=af.benefit * 10.0)
    assert len(_collected(af, _silently(lambda: DOORS[door](g, af)))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_unit_amount_paid_while_in_a_state_is_not_warned_of(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, while_in="disabled", timing="end_of_period", name="unit_benefit")
    assert len(_collected(af, _silently(lambda: DOORS[door](g, af)))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_an_amount_other_than_one_on_a_move_is_not_warned_of(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(2500.0, on=("active", "dead"), name="death_benefit")
    assert len(_collected(af, _silently(lambda: DOORS[door](g, af)))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_a_column_of_ones_on_a_move_is_not_seen(door: str) -> None:
    # Only a literal amount is seen. A column holding 1.0 for every policy is
    # the same stream, but nothing at declaration says so, and it is valued
    # with the others without a word, as in 1.0.0. Naming the streams in
    # payments= is the way to say which it is.
    af = _frame()
    g = _product(af)
    g.pays(af.ones, on=("disabled", "dead"), name="claims_ended")
    assert len(_collected(af, _silently(lambda: DOORS[door](g, af)))) == 2


@pytest.mark.parametrize("door", sorted(DOORS))
def test_naming_the_streams_is_not_warned_of(door: str) -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    for chosen in (["benefit"], ["benefit", "claims_ended"], ["claims_ended"]):
        _silently(lambda chosen=chosen: DOORS[door](g, af, payments=chosen))


def test_one_warning_per_call_site_and_none_at_collect() -> None:
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("default", GaspatchioWarning)
        for _ in range(3):
            af.value = g.reserve(af, given="active", discount=0.04)
        af.collect()
    assert len([w for w in caught if issubclass(w.category, GaspatchioWarning)]) == 1


def test_the_cash_of_a_count_is_still_read_without_a_word() -> None:
    """``g.cashflow`` names its one stream, so a count is read as it always was."""
    af = _frame()
    g = _product(af)
    g.pays(1.0, on=("disabled", "dead"), name="claims_ended")
    cash = _collected(af, _silently(lambda: g.cashflow(af, "claims_ended")))
    # The lives on claim at each start, [0, 0.125, 0.1953125, ...], times 0.25.
    assert cash[0][:3] == pytest.approx([0.0, 0.03125, 0.048828125])
    assert cash[0][-1] == 0.0
