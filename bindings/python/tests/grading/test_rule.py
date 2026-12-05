# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The numbers rule: each value against itself, per policy and in aggregate.

1% at all three levels (ruled 2026-11-15); a value is held to 1% of itself,
with a floor of 1% of its timeline's largest value (ruled 2026-11-16), and
matches to rounding within one part in a million of that largest value. The
cases are the design's planted flaws for the rule.
"""

from __future__ import annotations

import math

import polars as pl
import pytest

from gaspatchio.grading._rule import Aggregate, BookSums, compare


def _joined(
    expected: list[float],
    model: list[float | None],
    *,
    policy: str = "P1",
    variable: str = "reserve",
) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy": [policy] * len(expected),
            "variable": [variable] * len(expected),
            "period": list(range(len(expected))),
            "expected": expected,
            "model": model,
        },
        schema_overrides={"model": pl.Float64, "period": pl.Int64},
    )


def _growing(rate: float, n: int = 24, start: float = 1_000.0) -> list[float]:
    return [start * (1 + rate) ** t for t in range(n)]


def test_every_value_equal_is_a_match() -> None:
    values = _growing(0.02)

    compared = compare(_joined(values, values), {"reserve": max(values)})

    assert (compared.match, compared.within, compared.over) == (24, 0, 0)
    assert compared.policy_failures.is_empty()


def test_a_timeline_one_period_late_fails_where_it_moves_more_than_1pc() -> None:
    values = _growing(0.02)

    compared = compare(_joined(values, [values[0], *values[:-1]]), {})

    assert compared.over > 0


def test_a_timeline_one_period_late_passes_where_it_moves_less_than_1pc() -> None:
    # The named cost: no value matches to rounding, and the first line says so.
    values = _growing(0.005)

    compared = compare(_joined(values, [values[0], *values[:-1]]), {})

    assert compared.over == 0
    assert compared.within == 23  # every value but the first moved
    assert compared.match == 1


def test_a_sign_flipped_fails() -> None:
    values = _growing(0.01)

    compared = compare(_joined(values, [-v for v in values]), {})

    assert compared.over == 24


def test_two_errors_that_cancel_in_the_total_fail_per_value() -> None:
    values = [1_000.0] * 12
    model = [1_030.0, 970.0, *values[2:]]

    compared = compare(_joined(values, model), {})

    assert compared.over == 2
    assert compared.policy_failures.is_empty()


def test_a_two_percent_bias_fails_per_value_and_per_policy() -> None:
    values = _growing(0.01)

    compared = compare(_joined(values, [v * 1.02 for v in values]), {})

    assert compared.over == 24
    assert compared.policy_failures["policy"].to_list() == ["P1"]


def test_a_small_value_out_by_half_fails_under_a_scale_a_hundred_times_it() -> None:
    values = [500.0, *[50_000.0] * 11]
    model = [750.0, *values[1:]]

    compared = compare(_joined(values, model), {})

    assert compared.over == 1
    row = compared.non_matches.row(0, named=True)
    assert (row["policy"], row["variable"], row["period"]) == ("P1", "reserve", 0)
    assert row["scale"] == 50_000.0


def test_a_figure_crossing_zero_out_by_a_cent_passes() -> None:
    values = [1_000.0, 500.0, 0.0, -500.0, -1_000.0]
    model = [1_000.0, 500.0, 0.01, -500.0, -1_000.0]

    compared = compare(_joined(values, model), {})

    assert compared.over == 0


def test_a_half_percent_convention_error_passes_listed_as_within() -> None:
    values = _growing(0.01)

    compared = compare(_joined(values, [v * 1.005 for v in values]), {})

    assert compared.over == 0
    assert compared.within == 24
    assert compared.non_matches.height == 24


@pytest.mark.parametrize("given", [None, math.nan, math.inf])
def test_a_value_the_model_does_not_give_is_missing_and_over(
    given: float | None,
) -> None:
    values = [1_000.0, 1_000.0]

    compared = compare(_joined(values, [values[0], given]), {})

    assert (compared.missing, compared.over) == (1, 1)


def test_an_all_zero_line_is_held_to_rounding_of_the_variable_s_scale() -> None:
    # Ruled 2026-11-19 (item 16, b): a line the source states as zero
    # throughout either matches to rounding or is over; nothing on it is
    # "within", since there is nothing for 1% to be 1% of.
    zero = _joined([0.0, 0.0, 0.0], [0.0, 0.00005, 0.005])

    compared = compare(zero, {"reserve": 100.0})

    assert (compared.match, compared.within, compared.over) == (2, 0, 1)
    assert compared.policy_failures.is_empty()


def test_a_few_units_on_a_zero_line_fail_however_large_the_book() -> None:
    # The case put for a ruling: 3.00 a month where the source says none, on a
    # variable whose largest value is 50,000, was within tolerance.
    compared = compare(_joined([0.0] * 12, [3.0] * 12), {"reserve": 50_000.0})

    assert (compared.within, compared.over) == (0, 12)


def test_a_zero_aggregate_keeps_the_floor() -> None:
    # The aggregate is the product's sum of lines that cancel, not a zero the
    # source states, so item 16 does not hold it to rounding.
    aggregate = Aggregate({"reserve": 100.0})
    aggregate.add(_joined([100.0], [100.0], policy="P1"))
    aggregate.add(_joined([-100.0], [-99.998], policy="P2"))

    checked = aggregate.check()

    assert (checked.within, checked.over) == (1, 0)


def test_an_all_zero_line_with_no_scale_must_give_zero() -> None:
    compared = compare(_joined([0.0, 0.0], [0.0, 1e-9]), {"reserve": 0.0})

    assert compared.over == 1


def test_the_aggregate_over_two_batches_is_one_batch_of_both() -> None:
    first = _joined([100.0, 200.0], [100.0, 204.0], policy="P1")
    second = _joined([300.0, 400.0], [300.0, 400.0], policy="P2")
    split, whole = Aggregate(), Aggregate()

    split.add(first)
    split.add(second)
    whole.add(pl.concat([first, second]))

    assert split.check().non_matches.equals(whole.check().non_matches)
    assert split.policies == whole.policies == 2


def test_the_aggregate_checks_the_book_s_summed_timeline() -> None:
    aggregate = Aggregate()
    aggregate.add(_joined([1_000.0], [1_000.0], policy="P1"))
    aggregate.add(_joined([1_000.0], [1_050.0], policy="P2"))

    assert aggregate.check().over == 1


def test_the_aggregate_leaves_out_a_period_a_policy_gives_no_value_for() -> None:
    aggregate = Aggregate()
    aggregate.add(_joined([100.0, 100.0], [100.0, None], policy="P1"))
    aggregate.add(_joined([100.0, 100.0], [100.0, 900.0], policy="P2"))

    assert aggregate.check().over == 0


def test_one_policy_has_no_aggregate() -> None:
    aggregate = Aggregate()
    aggregate.add(_joined([100.0], [150.0]))

    checked = aggregate.check()

    assert (checked.match, checked.within, checked.over) == (0, 0, 0)


# --- book totals: the model's output summed over every policy -----------------


def _long(rows: list[tuple[str, int | None, float | None]]) -> pl.DataFrame:
    return pl.DataFrame(
        rows,
        schema={"variable": pl.String, "period": pl.Int64, "model": pl.Float64},
        orient="row",
    )


def _totals(rows: list[tuple[str, int | None, float]]) -> pl.DataFrame:
    return pl.DataFrame(
        rows,
        schema={"variable": pl.String, "period": pl.Int64, "value": pl.Float64},
        orient="row",
    )


def _model_at(joined: pl.DataFrame) -> dict[int | None, float | None]:
    return dict(zip(joined["period"], joined["model"], strict=True))


def test_a_book_total_is_the_sum_over_every_policy() -> None:
    sums = BookSums()
    sums.add(_long([("claims", 0, 1.0), ("claims", 1, 2.0)]))
    sums.add(_long([("claims", 0, 10.0), ("claims", 1, 20.0)]))

    joined = sums.joined(
        _totals([("claims", 0, 11.0), ("claims", 1, 22.0)]), every_policy_given=True
    )

    assert joined.columns == ["policy", "variable", "period", "expected", "model"]
    assert joined["policy"].null_count() == joined.height
    assert _model_at(joined) == {0: 11.0, 1: 22.0}


def test_a_shorter_timeline_adds_nothing_past_its_end() -> None:
    sums = BookSums()
    sums.add(_long([("claims", 0, 1.0), ("claims", 1, 2.0), ("claims", 0, 10.0)]))

    joined = sums.joined(
        _totals([("claims", 0, 11.0), ("claims", 1, 2.0)]), every_policy_given=True
    )

    assert _model_at(joined) == {0: 11.0, 1: 2.0}


def test_a_period_past_every_timeline_is_missing() -> None:
    sums = BookSums()
    sums.add(_long([("claims", 0, 1.0)]))

    joined = sums.joined(
        _totals([("claims", 0, 1.0), ("claims", 1, 5.0)]), every_policy_given=True
    )

    assert _model_at(joined) == {0: 1.0, 1: None}


@pytest.mark.parametrize("bad", [None, math.nan, math.inf])
def test_a_value_one_policy_does_not_give_makes_that_total_missing(
    bad: float | None,
) -> None:
    sums = BookSums()
    sums.add(_long([("claims", 0, 1.0), ("claims", 1, 2.0)]))
    sums.add(_long([("claims", 0, 10.0), ("claims", 1, bad)]))

    joined = sums.joined(
        _totals([("claims", 0, 11.0), ("claims", 1, 2.0)]), every_policy_given=True
    )

    assert _model_at(joined) == {0: 11.0, 1: None}


def test_a_policy_not_given_makes_every_total_missing() -> None:
    sums = BookSums()
    sums.add(_long([("claims", 0, 1.0), ("claims", 1, 2.0)]))

    joined = sums.joined(
        _totals([("claims", 0, 1.0), ("claims", 1, 2.0)]), every_policy_given=False
    )

    assert _model_at(joined) == {0: None, 1: None}


def test_a_one_value_variable_s_total_has_no_period() -> None:
    sums = BookSums()
    sums.add(_long([("pv_premium", None, 100.0), ("pv_premium", None, 50.0)]))

    joined = sums.joined(
        _totals([("pv_premium", None, 150.0)]), every_policy_given=True
    )

    assert _model_at(joined) == {None: 150.0}


def test_two_batches_sum_as_one() -> None:
    rows = [("claims", t, float(t + p)) for p in range(4) for t in range(3)]
    together, apart = BookSums(), BookSums()
    together.add(_long(rows))
    apart.add(_long(rows[:5]))
    apart.add(_long(rows[5:]))
    totals = _totals([("claims", t, 0.0) for t in range(3)])

    assert together.joined(totals, every_policy_given=True).equals(
        apart.joined(totals, every_policy_given=True)
    )


def _book(expected: list[float], model: list[float]) -> pl.DataFrame:
    sums = BookSums()
    sums.add(_long([("claims", t, m) for t, m in enumerate(model)]))
    return sums.joined(
        _totals([("claims", t, e) for t, e in enumerate(expected)]),
        every_policy_given=True,
    )


def test_a_total_out_two_percent_is_over() -> None:
    expected = [100.0, 200.0, 300.0]

    compared = compare(_book(expected, [100.0, 204.0, 300.0]), {})

    assert (compared.match, compared.over) == (2, 1)


def test_a_total_within_through_the_floor_can_be_over_on_its_sum() -> None:
    expected = [1_000.0] + [0.0] * 300

    compared = compare(_book(expected, [1_000.0] + [0.04] * 300), {})

    assert (compared.match, compared.within, compared.over) == (1, 300, 0)
    assert compared.policy_failures["variable"].to_list() == ["claims"]


def test_an_all_zero_total_is_held_to_rounding_of_the_policies_scale() -> None:
    # A book total the source states as zero is a stated line: item 16 holds
    # it to rounding of the policies' scale (1e-4 here).
    compared = compare(_book([0.0, 0.0, 0.0], [0.002, 0.00005, 0.0]), {"claims": 100.0})

    assert (compared.match, compared.within, compared.over) == (2, 0, 1)


def test_an_all_zero_total_with_no_scale_must_be_zero() -> None:
    compared = compare(_book([0.0, 0.0], [0.002, 0.0]), {})

    assert compared.over == 1


def test_a_value_failed_on_a_zero_line_is_measured_against_rounding() -> None:
    # Its share says how far beyond rounding it is, so it reads as failing
    # and sorts with the failures, not as 0.6% of a floor it is not held to.
    compared = compare(_joined([0.0, 0.0], [3.0, 0.0]), {"reserve": 50_000.0})

    share = compared.non_matches["share"][0]
    assert share == pytest.approx(3.0 / (1e-6 * 50_000.0))


def test_sums_folded_in_summed_equal_sums_folded_value_by_value() -> None:
    # A slice's totals can be summed for many variables at once and handed
    # over already summed; they fold as if each value had been added.
    rows = [("claims", t, float(t + p)) for p in range(4) for t in range(3)]
    by_value, summed = BookSums(), BookSums()
    by_value.add(_long(rows))
    summed.add_sums(
        pl.DataFrame(
            {
                "variable": ["claims"] * 3,
                "period": [0, 1, 2],
                "model": [6.0, 10.0, 14.0],
                "gaps": [0, 0, 0],
            },
            schema={
                "variable": pl.String,
                "period": pl.Int64,
                "model": pl.Float64,
                "gaps": pl.Int64,
            },
        )
    )
    totals = _totals([("claims", t, 0.0) for t in range(3)])

    assert by_value.joined(totals, every_policy_given=True).equals(
        summed.joined(totals, every_policy_given=True)
    )
