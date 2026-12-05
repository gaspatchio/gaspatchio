# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A stream's amount with a gap on a policy the stream pays nothing.

Section 17.2 reads a stream's amount only where the stream pays: whatever the
amount is on a policy it pays nothing, a number, a null, a NaN or an infinity,
is no defect. A claim book valued on claim is the case: its premium, collected
while active, never pays, so a gap in the premium is no input fault. The amount
is carried as a NaN there, whatever type the book holds it in, and refused by
the stream's name only on a policy the stream pays. Only the arithmetic of the
amount is carried: an amount that reads whether a value is there would be
answering a different question on a NaN than on a null, so it is refused at
the door, and its refusal states a move that works.
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
from fractions import Fraction
from typing import Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.engines import engine_named
from gaspatchio.engines.protocol import FrameSink
from gaspatchio.engines.report import EngineRefusal
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import Sum
from gaspatchio_jax.engine import JaxEngine

VALUATION = dt.date(2025, 1, 1)
BAND = 1e-12
_TERM = 3


def _book(values: list[Any], dtype: pl.DataType) -> pl.DataFrame:
    """Return a claim book of two policies, the premium held in ``dtype``."""
    return pl.DataFrame(
        {
            "policy_id": [21, 22],
            "term_months": [_TERM, _TERM],
            "benefit": [100.0, 200.0],
            "premium": values,
        },
        schema_overrides={"premium": dtype},
    )


def _benefit_by_hand(benefit: Fraction) -> list[float]:
    """Return the benefit a claim book pays: survivors of 25% leaving a period."""
    out, lives = [], Fraction(1)
    for _ in range(_TERM):
        out.append(float(lives * benefit))
        lives *= Fraction(3, 4)
    out.append(0.0)
    return out


def _main(amount_of: Any, given: str = "disabled") -> Any:  # noqa: ANN401
    """Return a model: premium collected while active, a benefit while disabled."""

    def main(af: Any) -> Any:  # noqa: ANN401
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("gaps", states=["active", "disabled", "dead"])
        g.probability("active", "disabled", 0.1)
        g.probability("disabled", "dead", 0.25)
        g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="ben")
        g.collects(
            amount_of(af), while_in="active", timing="beginning_of_period", name="prem"
        )
        g.pays(amount_of(af), on=("active", "disabled"), name="lump")
        af.ben_cf = g.cashflow(af, "ben", given=given)
        af.prem_cf = g.cashflow(af, "prem", given=given)
        af.lump_cf = g.cashflow(af, "lump", given=given)
        af.prem_held = g.held_reserve(
            af, state="active", payments=["prem"], given=given, discount=0.0
        )
        af.lump_held = g.held_reserve(
            af, state="active", payments=["lump"], given=given, discount=0.0
        )
        af.prem_value = g.reserve(af, given=given, payments=["prem"], discount=0.0)
        af.lump_value = g.reserve(af, given=given, payments=["lump"], discount=0.0)
        return af

    return main


_LINES = (
    "ben_cf",
    "prem_cf",
    "lump_cf",
    "prem_held",
    "lump_held",
    "prem_value",
    "lump_value",
)


def _hex(frame: pl.DataFrame) -> dict[str, list[list[str] | str]]:
    """Return every line's values, exactly."""
    out: dict[str, list[Any]] = {}
    sorted_frame = frame.sort("policy_id")
    for line in _LINES:
        cells = sorted_frame[line].to_list()
        out[line] = [
            [v.hex() for v in row] if isinstance(row, list) else row.hex()
            for row in cells
        ]
    return out


def _run_both(
    book: pl.DataFrame,
    main: Any,  # noqa: ANN401
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Return one book through Polars and through this engine."""
    af = main(ActuarialFrame(book))
    polars = af.collect()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    answered = engine_named("jax").run(document, book, FrameSink()).columns
    return polars, answered


@pytest.mark.parametrize(
    "dtype",
    [
        pl.Float64,
        pl.Float32,
        pl.Int64,
        pl.Int32,
        pl.Int16,
        pl.Int8,
        pl.UInt32,
        pl.UInt64,
        pl.Boolean,
    ],
    ids=str,
)
def test_a_gap_in_a_bare_amount_a_stream_never_pays_is_no_defect(
    dtype: pl.DataType,
) -> None:
    """Every number type carries a gap on a policy its stream pays nothing."""
    value: Any = True if dtype == pl.Boolean else 5.0 if dtype.is_float() else 5
    book = _book([value, None], dtype)
    polars, answered = _run_both(book, _main(lambda af: af.premium))
    assert _hex(answered) == _hex(polars)
    assert answered.sort("policy_id")["prem_cf"].to_list() == [[0.0, 0.0, 0.0, 0.0]] * 2
    assert answered.sort("policy_id")["ben_cf"].to_list()[1] == pytest.approx(
        _benefit_by_hand(Fraction(200)), abs=BAND
    )


def test_a_decimal_amount_keeps_answering_with_a_gap() -> None:
    """A Decimal column with a gap was already carried: it stays carried."""
    book = _book([decimal.Decimal("5.00"), None], pl.Decimal(10, 2))
    polars, answered = _run_both(book, _main(lambda af: af.premium))
    assert _hex(answered) == _hex(polars)


_ARITHMETIC = {
    "a * 2.0": lambda af: af.premium * 2.0,
    "a * 12.0": lambda af: af.premium * 12.0,
    "2.0 * a": lambda af: 2.0 * af.premium,
    "a + 1.0": lambda af: af.premium + 1.0,
    "a - 1.5": lambda af: af.premium - 1.5,
    "a / 4.0": lambda af: af.premium / 4.0,
    "(a * 2.0) + 1.0": lambda af: (af.premium * 2.0) + 1.0,
    "(a * 2.0) + 1": lambda af: (af.premium * 2.0) + 1,
}


@pytest.mark.parametrize("label", list(_ARITHMETIC))
@pytest.mark.parametrize("dtype", [pl.Float64, pl.Int64, pl.Int32], ids=str)
def test_arithmetic_over_an_amount_with_a_gap_answers_as_polars(
    label: str, dtype: pl.DataType
) -> None:
    """An arithmetic amount carries the gap through, exactly as Polars' null does."""
    book = _book([5.0 if dtype.is_float() else 5, None], dtype)
    polars, answered = _run_both(book, _main(_ARITHMETIC[label]))
    assert _hex(answered) == _hex(polars)
    assert answered.sort("policy_id")["prem_cf"].to_list() == [[0.0, 0.0, 0.0, 0.0]] * 2


def _int_literal(n: int) -> Any:  # noqa: ANN401 -- an amount spelled per case
    return lambda af: af.premium * n


_WHOLE_NUMBER_ARITHMETIC = {
    "a * 2": _int_literal(2),
    "a * 3 + 1": lambda af: af.premium * 3 + 1,
    "a - 1": lambda af: af.premium - 1,
    "a * a": lambda af: af.premium * af.premium,
    "(a * 4 + 1) - a * 4": lambda af: (af.premium * 4 + 1) - af.premium * 4,
}


@pytest.mark.parametrize("label", list(_WHOLE_NUMBER_ARITHMETIC))
def test_a_gap_feeding_whole_number_arithmetic_stays_refused_by_name(
    label: str,
) -> None:
    """A double loses the integer lane: 0.0 where the answer is -0.5."""
    book = _book([2**52 + 1, None], pl.Int64)
    af = _main(_WHOLE_NUMBER_ARITHMETIC[label])(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    said = str(refused.value)
    assert "'premium' carries values that are not there" in said
    assert "give 'premium' a value for every policy in the book" in said


def test_whole_number_arithmetic_with_no_gap_is_untouched() -> None:
    """The refusal is the gap's: an integer amount with no gap stays in its lane."""
    book = _book([5, 6], pl.Int64)
    polars, answered = _run_both(book, _main(_WHOLE_NUMBER_ARITHMETIC["a * 3 + 1"]))
    assert _hex(answered) == _hex(polars)


def test_a_gap_in_a_column_published_stays_a_gap_of_the_book_s_type() -> None:
    """The input node's own column is the book's: Int64 with a null, not a NaN."""
    book = _book([5, None], pl.Int64)
    af = _main(lambda af: af.premium * 2.0)(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    published = engine_named("jax").run(document, book, FrameSink()).columns
    assert published["premium"].dtype == pl.Int64
    assert published.sort("policy_id")["premium"].to_list() == [5, None]


def test_a_float_gap_published_is_a_null_not_a_nan() -> None:
    """A Float64 gap carried as a NaN publishes as the book's null, not the NaN."""
    book = _book([5.0, None], pl.Float64)
    af = _main(lambda af: af.premium)(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    published = engine_named("jax").run(document, book, FrameSink()).columns
    assert published.sort("policy_id")["premium"].to_list() == [5.0, None]


def _recovering(amount_of: Any, *, r: Any, from_month: int = 0) -> Any:  # noqa: ANN401
    """Return a claim-book model where a recovery brings lives back to active.

    ``r`` is each policy's recovery rate, so the premium stream pays exactly the
    policies that recover, from the first period recovery can happen.
    """

    def main(af: Any) -> Any:  # noqa: ANN401
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = StateGraph("recover", states=["active", "disabled", "dead"])
        g.probability("active", "disabled", 0.1)
        g.probability("disabled", "dead", 0.25)
        g.probability(
            "disabled",
            "active",
            when(af.month >= from_month).then(r(af)).otherwise(0.0),
        )
        g.pays(af.benefit, while_in="disabled", timing="end_of_period", name="ben")
        g.collects(
            amount_of(af), while_in="active", timing="beginning_of_period", name="prem"
        )
        af.prem_cf = g.cashflow(af, "prem", given="disabled")
        return af

    return main


def _recovering_cells(frame: pl.DataFrame) -> list[list[str]]:
    return [
        [v.hex() for v in row] for row in frame.sort("policy_id")["prem_cf"].to_list()
    ]


def test_a_gap_on_one_policy_beside_a_policy_the_stream_pays() -> None:
    """One policy paid, the other with its gap and unpaid: the book answers."""
    book = _book([5, None], pl.Int64).with_columns(r=pl.Series([0.5, 0.0]))
    af = _recovering(lambda af: af.premium, r=lambda af: af.r)(ActuarialFrame(book))
    polars = af.collect()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    answered = engine_named("jax").run(document, book, FrameSink()).columns
    assert _recovering_cells(answered) == _recovering_cells(polars)
    cells = answered.sort("policy_id")["prem_cf"].to_list()
    # By hand: on claim at 1; half recover in the first period and pay 5 from
    # the boundary after; a collected stream reads as a negative cash.
    assert cells[0][1] == pytest.approx(-2.5, abs=BAND)
    assert cells[1] == [0.0, 0.0, 0.0, 0.0]


def test_a_gap_on_a_stream_that_pays_only_later_periods() -> None:
    """The stream starts paying later: a gap there is refused, not the earlier 0.0."""
    book = _book([None, 5], pl.Int64).with_columns(r=pl.Series([0.5, 0.5]))
    af = _recovering(lambda af: af.premium, r=lambda af: af.r, from_month=1)(
        ActuarialFrame(book)
    )
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    assert "'prem'" in str(refused.value)


def test_a_gap_on_a_stream_starting_after_this_policy_ends_is_no_defect() -> None:
    """A policy whose term ends before the stream starts pays nothing: no defect."""
    book = _book([5, None], pl.Int64).with_columns(
        r=pl.Series([0.5, 0.5]), term_months=pl.Series([3, 1])
    )
    af = _recovering(lambda af: af.premium, r=lambda af: af.r, from_month=1)(
        ActuarialFrame(book)
    )
    polars = af.collect()
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    answered = engine_named("jax").run(document, book, FrameSink()).columns
    assert _recovering_cells(answered) == _recovering_cells(polars)


@pytest.mark.parametrize(
    ("values", "dtype"),
    [([5, None], pl.Int64), ([5.0, None], pl.Float64)],
    ids=["Int64", "Float64"],
)
def test_a_fold_over_a_gapped_amount_is_refused_by_name(
    values: list[Any], dtype: pl.DataType
) -> None:
    """A total over the column reads every policy: a NaN is not their total."""
    book = _book(values, dtype)
    af = _main(lambda af: af.premium)(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        JaxEngine().aggregate(document, book, [Sum("premium").alias("total")])
    said = str(refused.value)
    assert "folds 'premium'" in said
    assert "give 'premium' a value for every policy in the book" in said


def test_a_key_read_only_with_a_gap_names_a_move_that_works() -> None:
    """The guard advice was dead: a guard reads the column as a value, also refused."""
    table = Table(
        name="age_rates",
        source=pl.DataFrame({"age": [0, 40], "rate": [0.01, 0.04]}),
        dimensions={"age": "age"},
        value="rate",
    )

    def main(af: Any) -> Any:  # noqa: ANN401
        af = af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        af.line = table.lookup(age=af.age)
        return af

    gapped = pl.DataFrame(
        {"policy_id": [1, 2], "term_months": [3, 3], "age": [40, None]},
        schema_overrides={"age": pl.Int64},
    )
    af = main(ActuarialFrame(gapped.with_columns(pl.col("age").fill_null(0))))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, gapped, FrameSink())
    said = str(refused.value)
    assert "give 'age' a value for every policy in the book" in said
    assert "when/then" not in said
    filled = gapped.with_columns(pl.col("age").fill_null(0))
    answered = engine_named("jax").run(document, filled, FrameSink()).columns
    assert answered.sort("policy_id")["line"].to_list() == [0.04, 0.01]


def test_a_gap_on_a_policy_the_stream_pays_is_refused_by_the_stream_s_name() -> None:
    """The gap is a defect exactly where the stream pays, named by its stream."""
    book = _book([5, None], pl.Int64)
    af = _main(lambda af: af.premium, given="active")(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    assert "'prem'" in str(refused.value)


@pytest.mark.parametrize(
    ("values", "words"),
    [
        ([2**53 + 1, None], "beyond 2^53 beside values that are not there"),
        ([2**53 + 1, 6], "mixed.2p53"),
    ],
    ids=["beside a gap", "no gap"],
)
def test_an_integer_past_double_range_on_an_unpaid_policy_stays_refused(
    values: list[Any], words: str
) -> None:
    """A value past 2**53 is refused by name, gap or no gap: it cannot be carried."""
    book = _book(values, pl.Int64)
    af = _main(lambda af: af.premium)(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    said = str(refused.value)
    assert words in said


@pytest.mark.parametrize(
    "written",
    [
        lambda af: af.premium.fill_null(0.0),
        lambda af: af.premium.fill_null(0.0) * 12.0,
        lambda af: when(af.premium.is_null()).then(0.0).otherwise(af.premium),
    ],
    ids=["fill_null", "fill_null * 12.0", "when is_null"],
)
def test_an_amount_that_reads_whether_a_value_is_there_stays_refused(
    written: Any,  # noqa: ANN401
) -> None:
    """Carried as a NaN it would answer wrongly, so the door refuses it."""
    book = _book([5.0, None], pl.Float64)
    af = _main(written)(ActuarialFrame(book))
    document = json.loads(
        GraphExporter(af).export(profile="executable", include_source=False)
    )
    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, book, FrameSink())
    words = str(refused.value)
    assert "premium" in words
    assert "fill_null" not in words


def test_the_refused_null_aware_amount_moves_by_giving_the_book_a_value() -> None:
    """Following the refusal's move, a book with no gap, the same model answers."""
    written = lambda af: af.premium.fill_null(0.0) * 12.0  # noqa: E731
    book = _book([5.0, 0.0], pl.Float64)
    polars, answered = _run_both(book, _main(written))
    assert _hex(answered) == _hex(polars)
