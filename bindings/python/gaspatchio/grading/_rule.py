# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The numbers rule ``gspio grade`` applies: each value against itself.

Ruled: the tolerance is 1% per value, per policy and in aggregate
(2026-11-15), and a value is measured against itself with a floor taken
from the size of its policy's figures (2026-11-16). Read exactly as the
grading design's "How a difference is measured":

- a timeline's **scale** is its largest absolute expected value; a line of
  zeros takes the variable's scale over the table, and where that is zero
  too the model must give zero;
- a value **matches** within one part in a million of its scale, is
  **within** tolerance within 1% of the larger of itself and the floor
  (``FLOOR_SHARE`` of its scale), and is **over** it beyond that; a value
  the model does not give -- no row, a null, a NaN, an infinity -- is over;
- a **policy** fails where its signed differences, summed along the line
  over the values the model gives, exceed 1% of the absolute expected
  values summed the same way -- not applied to a line of zeros;
- the **aggregate** is the compared policies' timelines summed at each
  period, checked as one policy, where more than one policy is compared;
  a period a compared policy gives no value for is left out of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import polars as pl

from gaspatchio._grouped import reduce_by_keys

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "FLOOR_SHARE",
    "MATCH",
    "TOLERANCE",
    "Aggregate",
    "BookSums",
    "Compared",
    "compare",
    "largest_first",
]

TOLERANCE: Final = 0.01
"""1%, at every level (ruled 2026-11-15)."""

MATCH: Final = 1e-6
"""Rounding: one part in a million of the line's scale."""

FLOOR_SHARE: Final = 0.01
"""The floor a small value is held to, as a share of its line's scale.

Increment 0 (2026-11-19) left it at 1%: no answer on the 41 graded models
moves with it, and on flaws planted in their timelines 1% catches within
three points of what no floor catches.
"""

_SHARE_DIGITS: Final = 12
"""The significant digits two shares are told apart by when ordering them.

Two lines whose differences sum to the same amount -- a period's opening
and closing value of one quantity -- give shares that differ only in
their last bits, and which last bits depends on the order the sum was
taken in, which a run does not fix. Read to 12 digits they tie, and the
tie is broken by name.
"""

_NON_MATCH_COLUMNS: Final = (
    "policy",
    "variable",
    "period",
    "expected",
    "model",
    "share",
    "scale",
    "class",
)


def _no_shifts() -> pl.DataFrame:
    """Return the shift counts over no values."""
    return pl.DataFrame(
        schema={
            "variable": pl.String,
            "direction": pl.String,
            "compared": pl.Int64,
            "matched": pl.Int64,
        }
    )


@dataclass(frozen=True, slots=True)
class Compared:
    """What the rule found over some values.

    Attributes:
        match: Values that agree to rounding.
        within: Values beyond rounding and within tolerance. Each fails as
            N5 (ruled 2026-11-29), told apart from over by the 1% line.
        over: Values over tolerance, the missing among them. Each fails.
        missing: Values the table expects and the model does not give.
        non_matches: One row for each value that does not match:
            ``policy``, ``variable``, ``period``, ``expected``, ``model``,
            ``share`` (the difference as a share of what it is measured
            against; null where the model gives nothing), ``scale`` and
            ``class`` (``within``, ``over`` or ``missing``).
        policy_failures: ``policy``, ``variable`` and ``share`` for each line
            whose signed total is over tolerance.
        by_variable: ``variable``, ``match``, ``within``, ``over`` and
            ``missing``: the counts for each variable, ``over`` counting the
            missing as :attr:`over` does.
        shifts: ``variable``, ``direction`` (``earlier`` or ``later``),
            ``compared`` and ``matched``: of each variable's values given
            and not matching, how many have a source value one period that
            way on their line, and how many of those match it to rounding
            (ruled 2026-11-26).

    """

    match: int
    within: int
    over: int
    missing: int
    non_matches: pl.DataFrame
    policy_failures: pl.DataFrame
    by_variable: pl.DataFrame
    shifts: pl.DataFrame = field(default_factory=_no_shifts)

    @staticmethod
    def nothing() -> Compared:
        """Return the result over no values."""
        return _classified_totals(_empty_classified())


def compare(
    joined: pl.DataFrame,
    scales: Mapping[str, float],
    *,
    zero_lines_to_rounding: bool = True,
) -> Compared:
    """Apply the rule per value and per policy to ``joined``.

    Args:
        joined: ``policy``, ``variable``, ``period``, ``expected`` and
            ``model`` (null where the model gives nothing), one row a value
            the table expects.
        scales: Each variable's scale over the whole table, for a line whose
            expected values are all zero.
        zero_lines_to_rounding: Whether a line whose expected values are all
            zero -- one the source states as zero throughout -- is held to
            rounding: its values match or are over, never within (ruled
            2026-11-19, item 16). The aggregate, a sum the grade makes, is
            not a stated line and keeps the floor.

    """
    return _classified_totals(
        _classified(joined, scales, zero_lines_to_rounding=zero_lines_to_rounding)
    )


class Aggregate:
    """The compared policies' timelines summed at each period, a batch at a time."""

    def __init__(self, scales: Mapping[str, float] | None = None) -> None:
        """Start with nothing summed; ``scales`` are the table's, for lines of zeros."""
        self._sums: pl.DataFrame | None = None
        self._policies: set[str] = set()
        self._scales = dict(scales or {})

    @property
    def policies(self) -> int:
        """How many policies have been added."""
        return len(self._policies)

    def add(self, joined: pl.DataFrame) -> None:
        """Add a batch's compared values to the sums."""
        self._policies.update(joined["policy"].unique().to_list())
        given = _given(pl.col("model"))
        batch = reduce_by_keys(
            joined.lazy(),
            ["variable", "period"],
            ["expected", "model"],
            pl.col("expected").sum().alias("expected"),
            pl.when(given).then(pl.col("model")).otherwise(0.0).sum().alias("model"),
            (~given).sum().alias("gaps"),
        )
        if self._sums is None:
            self._sums = batch
            return
        self._sums = reduce_by_keys(
            pl.concat([self._sums, batch]).lazy(),
            ["variable", "period"],
            ["expected", "model", "gaps"],
            pl.col("expected", "model", "gaps").sum(),
        )

    def check(self) -> Compared:
        """Apply the rule to the summed timelines as one policy's."""
        if self._sums is None or self.policies < 2:  # noqa: PLR2004 -- one policy is its own aggregate
            return Compared.nothing()
        summed = self._sums.filter(pl.col("gaps") == 0).select(
            pl.lit("all compared policies").alias("policy"),
            "variable",
            "period",
            "expected",
            "model",
        )
        # A summed line of zeros is measured against the variable's scale
        # across the compared policies -- the table's -- as a policy's is.
        return compare(summed, self._scales, zero_lines_to_rounding=False)


class BookSums:
    """The model's output summed over every policy, at each variable and period.

    The book totals' other side, folded a batch at a time: for each
    ``(variable, period)`` the sum of the values the model gives and how many
    it does not (a null, a NaN, an infinity). A policy whose timeline ends
    early adds nothing past its end; a period no policy reaches has no sum.
    """

    def __init__(self) -> None:
        """Start with nothing summed."""
        self._sums: pl.DataFrame | None = None
        self._lacking: set[str] = set()

    def lacks(self, variable: str) -> None:
        """Say that a policy gave no timeline at all for ``variable``.

        Every one of its totals is then missing: a sum short of a policy's
        whole timeline is not the book's.
        """
        self._lacking.add(variable)

    def add(self, long: pl.DataFrame) -> None:
        """Add a batch's values: ``variable``, ``period``, ``model``, one row each."""
        given = _given(pl.col("model"))
        self.add_sums(
            reduce_by_keys(
                long.lazy(),
                ["variable", "period"],
                "model",
                pl.when(given)
                .then(pl.col("model"))
                .otherwise(0.0)
                .sum()
                .alias("model"),
                (~given).sum().cast(pl.Int64).alias("gaps"),
            )
        )

    def add_sums(self, sums: pl.DataFrame) -> None:
        """Add sums already taken: ``variable``, ``period``, ``model`` and ``gaps``.

        ``model`` is the sum of the values given at that period and ``gaps``
        how many were not, as :meth:`add` takes them -- for a delivery that
        sums many variables at once.
        """
        batch = sums.select(
            pl.col("variable").cast(pl.String),
            pl.col("period").cast(pl.Int64),
            pl.col("model").cast(pl.Float64),
            pl.col("gaps").cast(pl.Int64),
        )
        self._sums = (
            batch
            if self._sums is None
            else reduce_by_keys(
                pl.concat([self._sums, batch]).lazy(),
                ["variable", "period"],
                ["model", "gaps"],
                pl.col("model", "gaps").sum(),
            )
        )

    def joined(self, totals: pl.DataFrame, *, every_policy_given: bool) -> pl.DataFrame:
        """Return the book totals with the model's sum beside each, for :func:`compare`.

        The model's total is missing (null) where a policy gave no value at
        that period, where no policy reaches the period, at every period of
        a variable a policy gave no timeline for, and everywhere when
        a policy of the book is missing from the output
        (``every_policy_given`` false): a sum short of a policy is not the
        book's.

        Args:
            totals: ``variable``, ``period`` and ``value``, one row a total.
            every_policy_given: Whether the output held every policy of the
                policy data.

        """
        sums = (
            self._sums
            if self._sums is not None
            else pl.DataFrame(
                schema={
                    "variable": pl.String,
                    "period": pl.Int64,
                    "model": pl.Float64,
                    "gaps": pl.Int64,
                }
            )
        )
        whole = (
            pl.lit(every_policy_given)
            & (pl.col("gaps") == 0)
            & ~pl.col("variable").is_in(sorted(self._lacking))
        )
        return (
            totals.rename({"value": "expected"})
            .join(sums, on=["variable", "period"], how="left", nulls_equal=True)
            .select(
                pl.lit(None, dtype=pl.String).alias("policy"),
                "variable",
                "period",
                "expected",
                pl.when(whole).then(pl.col("model")).alias("model"),
            )
        )


def _given(model: pl.Expr) -> pl.Expr:
    """Whether the model gives a value: not null, not NaN, finite."""
    return model.is_not_null() & model.is_finite()


def _classified(
    joined: pl.DataFrame,
    scales: Mapping[str, float],
    *,
    zero_lines_to_rounding: bool,
) -> pl.DataFrame:
    """Return ``joined`` with each value's scale, share and class."""
    line = ["policy", "variable"]
    variable_scale = pl.col("variable").replace_strict(
        dict(scales), default=0.0, return_dtype=pl.Float64
    )
    own = pl.col("expected").abs().max().over(line)
    scaled = joined.with_columns(
        own.alias("line_scale"),
        pl.when(own > 0).then(own).otherwise(variable_scale).alias("scale"),
    )
    given = _given(pl.col("model"))
    difference = (pl.col("model") - pl.col("expected")).abs()
    held_to_rounding = pl.lit(zero_lines_to_rounding) & (pl.col("line_scale") == 0)
    # A line held to rounding is measured against rounding, so a value it
    # fails reads as far beyond it -- never as a share of a floor it is not
    # held to -- and sorts with the other failures.
    measure = (
        pl.when(held_to_rounding)
        .then(MATCH * pl.col("scale"))
        .otherwise(
            pl.max_horizontal(pl.col("expected").abs(), FLOOR_SHARE * pl.col("scale"))
        )
    )
    return scaled.with_columns(
        pl.when(given & (measure > 0))
        .then(difference / measure)
        .when(given)
        .then(pl.when(difference == 0).then(0.0).otherwise(float("inf")))
        .otherwise(None)
        .alias("share"),
        pl.when(~given)
        .then(pl.lit("missing"))
        .when(difference <= MATCH * pl.col("scale"))
        .then(pl.lit("match"))
        .when(held_to_rounding)
        .then(pl.lit("over"))
        .when(difference <= TOLERANCE * measure)
        .then(pl.lit("within"))
        .otherwise(pl.lit("over"))
        .alias("class"),
    )


def _classified_totals(classified: pl.DataFrame) -> Compared:
    """Count the classes, list the non-matches and fold each line's signed total."""
    counts = dict(classified.group_by("class").len().rows())
    missing = counts.get("missing", 0)
    given = _given(pl.col("model"))
    lines = (
        reduce_by_keys(
            classified.lazy().filter(pl.col("line_scale") > 0),
            ["policy", "variable"],
            ["model", "expected"],
            pl.when(given)
            .then(pl.col("model") - pl.col("expected"))
            .otherwise(0.0)
            .sum()
            .abs()
            .alias("drift"),
            pl.when(given)
            .then(pl.col("expected").abs())
            .otherwise(0.0)
            .sum()
            .alias("size"),
        )
        .filter(pl.col("size") > 0)
        .with_columns((pl.col("drift") / pl.col("size")).alias("share"))
        .filter(pl.col("share") > TOLERANCE)
        .select("policy", "variable", "share")
        .sort("policy", "variable")
    )
    non_matches = (
        classified.filter(pl.col("class") != "match")
        .select(_NON_MATCH_COLUMNS)
        .sort("policy", "variable", "period", nulls_last=True)
    )
    by_variable = (
        classified.group_by("variable")
        .agg(
            (pl.col("class") == "match").sum().alias("match"),
            (pl.col("class") == "within").sum().alias("within"),
            pl.col("class").is_in(["over", "missing"]).sum().alias("over"),
            (pl.col("class") == "missing").sum().alias("missing"),
        )
        .with_columns(pl.col("match", "within", "over", "missing").cast(pl.Int64))
        .sort("variable")
    )
    return Compared(
        shifts=_shifted(classified),
        match=counts.get("match", 0),
        within=counts.get("within", 0),
        over=counts.get("over", 0) + missing,
        missing=missing,
        non_matches=non_matches,
        policy_failures=lines,
        by_variable=by_variable,
    )


def _empty_classified() -> pl.DataFrame:
    """Return a classified frame with no rows."""
    return pl.DataFrame(
        schema={
            "policy": pl.String,
            "variable": pl.String,
            "period": pl.Int64,
            "expected": pl.Float64,
            "model": pl.Float64,
            "line_scale": pl.Float64,
            "scale": pl.Float64,
            "share": pl.Float64,
            "class": pl.String,
        }
    )


_SHIFTS: Final = ((1, "earlier"), (-1, "later"))
"""A row shifted down by one holds the period before; up by one, the period after."""


def _shifted(classified: pl.DataFrame) -> pl.DataFrame:
    """Return each variable's non-matching values held to the source one period out.

    A value given and not matching is compared, in each direction, with
    the source's value one period earlier or later on its own line, where
    the source states one; it matches it to rounding as a value matches
    its own (ruled 2026-11-26). A line's first or last period has nothing
    one period out that way and is not compared in that direction. Only
    lines holding such a value are read, so a model that matches
    throughout pays for none of it.
    """
    line = ["policy", "variable"]
    not_matching = ~pl.col("class").is_in(["match", "missing"])
    ordered = classified.filter(not_matching.any().over(line)).sort(
        "policy", "variable", "period", nulls_last=True
    )
    counted = []
    for step, direction in _SHIFTS:
        beside = pl.col("period").shift(step).over(line) == pl.col("period") - step
        moved = pl.when(beside).then(pl.col("expected").shift(step).over(line))
        counted.append(
            ordered.with_columns(moved.alias("moved"))
            .filter(not_matching & pl.col("moved").is_not_null())
            .group_by("variable")
            .agg(
                pl.len().alias("compared"),
                ((pl.col("model") - pl.col("moved")).abs() <= MATCH * pl.col("scale"))
                .sum()
                .alias("matched"),
            )
            .select(
                "variable",
                pl.lit(direction).alias("direction"),
                pl.col("compared").cast(pl.Int64),
                pl.col("matched").cast(pl.Int64),
            )
        )
    return pl.concat([_no_shifts(), *counted], how="vertical").sort(
        "variable", "direction"
    )


def largest_first(frame: pl.DataFrame, *keys: str) -> pl.DataFrame:
    """Return ``frame`` largest share first, the same order on every run.

    Shares equal to :data:`_SHARE_DIGITS` significant digits are a tie,
    broken by ``keys`` in order, so the line or value a finding names never
    depends on how a sum happened to be taken. A null share sorts last.
    """
    return frame.sort(
        [pl.col("share").round_sig_figs(_SHARE_DIGITS), *keys],
        descending=[True, *(False for _ in keys)],
        nulls_last=True,
    )
