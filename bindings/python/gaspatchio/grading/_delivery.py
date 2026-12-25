# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The delivery ``gspio grade`` hands the batched run: each batch, compared.

The grade runs the model as ``gspio run -o`` does, in batches sized to the
machine, and holds neither the book's results nor the whole table. Each
batch's output is matched to the table's rows for its policies by the id
column -- never by position, since a model may sort or filter -- and the
rule's counts, the largest differences and the aggregate's sums are kept. A
run that falls back to one batch says so through :meth:`Grading.restart`,
and everything is counted again from the start.
"""

from __future__ import annotations

import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio._grouped import reduce_by_keys
from gaspatchio._results_file import rehearse_a_write

from ._rule import Aggregate, BookSums, Compared, compare, largest_first

if TYPE_CHECKING:
    from gaspatchio.frame.base import ActuarialFrame
    from gaspatchio.runner import ModelRunResult

    from ._expected import ExpectedTable

__all__ = ["KEPT", "GradeTotals", "Grading", "OutputRefused"]

KEPT = 10_000
"""How many non-matching values are kept: the largest, by their share.

Missing values are kept apart, as many again, so that a run missing more
than this many still names its largest difference.
"""

_VALUES_A_GROUP = 20_000_000
"""How many values of a slice the totals sum at once.

Summed together they take about 8 bytes a value, where one variable's
exploded rows took about 170; a group this size holds about 160 MB.
"""

_NAMED = 5
"""How many policies the output lacks a report names."""

_POLICIES_A_SLICE = 2_000
"""How many policies are compared at once.

Matching a batch to its table rows and classifying each value held about
31 to 36 times the batch's output at once (2.3 GB for a 72 MB batch), which
the sizer's batches, sized to the run alone, do not leave room for.
"""


class OutputRefused(ValueError):  # noqa: N818 -- a refusal, named as the others are
    """A model output that cannot be matched to the expected table."""


@dataclass(frozen=True, slots=True)
class GradeTotals:
    """What the comparison found over the whole run.

    Attributes:
        match: Values that agree to rounding.
        within: Values beyond rounding and within tolerance.
        over: Values over tolerance, the missing among them.
        missing: Values the table expects and the model does not give.
        non_matches: The largest :data:`KEPT` non-matching values, largest
            share first (a missing value first of all).
        policy_failures: Lines whose signed total is over tolerance.
        by_variable: The counts for each variable compared.
        aggregate: The rule over the compared policies' summed timelines.
        compared_ids: The policies compared, as text.
        variables: The output columns compared.
        output_columns: How many columns the model's output holds.
        book_totals: The rule over the table's book totals, each against
            the model's output summed over every policy run; nothing where
            the table holds none.
        has_book_totals: Whether the table holds book totals.
        not_given: The first few of the policy data's policies the output
            held no row for, where the table holds book totals: why every
            total is missing.
        not_given_count: How many such policies there are.
        shifts: Of each variable's values given and not matching, how many
            were held to the source one period earlier and later, and how
            many of those match it to rounding (:attr:`Compared.shifts`).

    """

    match: int
    within: int
    over: int
    missing: int
    non_matches: pl.DataFrame
    policy_failures: pl.DataFrame
    by_variable: pl.DataFrame
    aggregate: Compared
    compared_ids: frozenset[str]
    variables: frozenset[str]
    output_columns: int
    book_totals: Compared = field(default_factory=Compared.nothing)
    has_book_totals: bool = False
    not_given: tuple[str, ...] = ()
    not_given_count: int = 0
    shifts: pl.DataFrame = field(default_factory=lambda: Compared.nothing().shifts)

    @property
    def compared(self) -> int:
        """How many values were compared."""
        return self.match + self.within + self.over


class Grading:
    """Compare each batch the batched run hands over to its rows of the table."""

    def __init__(
        self,
        table: ExpectedTable | None,
        id_column: str | None,
        *,
        book_ids: frozenset[str] | None = None,
        rehearse_beside: Path | None = None,
    ) -> None:
        """Take the checked table and the policy data's id column; None for no table.

        ``book_ids`` are the policy data's ids, as text. A book total is the
        sum over every one of them, so where the output lacks one the
        model's totals are missing; without them, the totals are summed
        over whatever policies the run gave. ``rehearse_beside`` is where a
        trial batch's scratch results file goes, beside a file of that name;
        the system's temporary directory where not given.
        """
        self._table = table
        self._id = id_column
        self._book_ids = book_ids
        self._rehearse_beside = rehearse_beside or (
            Path(tempfile.gettempdir()) / "gspio-grade.parquet"
        )
        # The comparison's own clock, for the speed line: every batch
        # compared and the result, across a restart -- time spent is spent.
        # A seed's rehearsal is not on it; the sizer times that as its own.
        self.comparison_seconds = 0.0
        self.restart()

    def restart(self) -> None:
        """Forget every batch compared: the whole book follows, as one batch."""
        self._opened = False
        self._counts = [0, 0, 0, 0]
        self._largest: pl.DataFrame | None = None
        self._missing: pl.DataFrame | None = None
        self._failures: list[pl.DataFrame] = []
        self._by_variable: pl.DataFrame | None = None
        self._shifts: pl.DataFrame | None = None
        self._aggregate = Aggregate(None if self._table is None else self._table.scales)
        self._book = BookSums()
        self._ids: set[str] = set()
        self._seen: set[str] = set()
        self._output_ids: set[str] = set()
        self._variables: set[str] = set()
        self._output_columns = 0

    def open(self, frame: ActuarialFrame) -> None:
        """Take the first batch's frame; nothing is decided from it."""
        del frame
        self._opened = True

    def __call__(self, ran: ModelRunResult) -> None:
        """Compare one batch's output to its rows of the table, on the clock."""
        started = time.perf_counter()
        try:
            self._compare(ran)
        finally:
            self.comparison_seconds += time.perf_counter() - started

    def _compare(self, ran: ModelRunResult) -> None:
        """Compare one batch's output to its rows of the table."""
        self._opened = True
        if ran.result is None or self._table is None or self._id is None:
            return
        output = ran.result
        self._output_columns = len(output.columns)
        _refuse_an_output_without(output, self._id)
        lacking = sorted(self._table.variables - set(output.columns))
        if lacking:
            msg = (
                f"The table expects {lacking}, which the model's output does not "
                f"hold; its columns are {output.columns}."
            )
            raise OutputRefused(msg)
        if self._id in output.columns:
            ids = set(output[self._id].cast(pl.String).to_list())
            again = sorted(ids & self._seen)
            if again:
                shown = ", ".join(repr(one) for one in again[:5])
                msg = (
                    f"The model's output holds policy {shown} more than once, in "
                    "two batches, so a policy, a variable and a period would name "
                    "several values: the expected table needs one row of output "
                    "for each policy."
                )
                raise OutputRefused(msg)
        for start in range(0, max(1, output.height), _POLICIES_A_SLICE):
            piece = output.slice(start, _POLICIES_A_SLICE)
            joined = self._joined(piece)
            if joined is not None:
                self._add(joined)
            del joined
            self._sum(piece, self._book)
        given = output[self._id].cast(pl.String).to_list()
        self._seen.update(given)
        self._output_ids.update(given)

    def _sum(self, output: pl.DataFrame, book: BookSums) -> None:
        """Add every policy's values of the variables the book totals name.

        Summed many variables at once, in groups of up to
        :data:`_VALUES_A_GROUP` values: one at a time cost a grade a median
        2.2 times its run, and 16.8 times at 3,641 variables, in the time
        each variable's own pass takes. A group whose timelines are not one
        length on every policy is summed a variable at a time, as before.
        """
        assert self._table is not None  # noqa: S101 -- checked by the callers
        totals = self._table.totals
        if totals.is_empty() or output.is_empty():
            return
        timelines: list[str] = []
        singles: list[str] = []
        for variable in sorted(set(totals["variable"].to_list())):
            if not _timeline(output, variable, totals):
                singles.append(variable)
                continue
            if output[variable].has_nulls():
                book.lacks(variable)
            timelines.append(variable)
        if singles:
            book.add_sums(_summed(output, singles, timeline=False))
        for group in _groups(output, timelines):
            if _one_length(output, group):
                book.add_sums(_summed(output, group, timeline=True))
                continue
            keyed = output.with_columns(
                output[str(self._id)].cast(pl.String).alias("policy")
            )
            for variable in group:
                book.add(
                    _long(keyed, variable, totals).select("variable", "period", "model")
                )

    def _add(self, joined: pl.DataFrame) -> None:
        """Fold a batch's compared values into the run's totals."""
        assert self._table is not None  # noqa: S101 -- checked by the callers
        compared = compare(joined, self._table.scales)
        self._counts = [
            self._counts[0] + compared.match,
            self._counts[1] + compared.within,
            self._counts[2] + compared.over,
            self._counts[3] + compared.missing,
        ]
        self._keep_the_largest(compared.non_matches)
        if not compared.policy_failures.is_empty():
            self._failures.append(compared.policy_failures)
        self._by_variable = (
            compared.by_variable
            if self._by_variable is None
            else pl.concat([self._by_variable, compared.by_variable])
            .group_by("variable")
            .agg(pl.col("match", "within", "over", "missing").sum())
            .sort("variable")
        )
        self._shifts = (
            compared.shifts
            if self._shifts is None
            else pl.concat([self._shifts, compared.shifts])
            .group_by("variable", "direction")
            .agg(pl.col("compared", "matched").sum())
            .sort("variable", "direction")
        )
        self._aggregate.add(joined)
        self._ids.update(joined["policy"].unique().to_list())
        self._variables.update(joined["variable"].unique().to_list())

    def rehearse(self, rows: pl.DataFrame) -> None:
        """Write a seed's rows as ``gspio run -o`` would, to scratch, and keep nothing.

        The book's projected time is ``run -o``'s (ruled 2026-11-22), so a trial batch
        is priced by what handing it on costs there: the results file's own
        writer over its rows (:func:`~gaspatchio._results_file.rehearse_a_write`),
        not this comparison. The grade's batches are then the size ``run
        -o`` would cut; the run's totals are not touched.
        """
        rehearse_a_write(rows, self._rehearse_beside)

    def result(self) -> GradeTotals:
        """Return what the comparison found over every batch compared, on the clock."""
        started = time.perf_counter()
        try:
            return self._result()
        finally:
            self.comparison_seconds += time.perf_counter() - started

    def _result(self) -> GradeTotals:
        """Return what the comparison found over every batch compared.

        A policy the table holds and no batch's output does -- one the model
        dropped -- is compared here, every value it expects missing. So are
        the book totals: each against the model's output summed over every
        policy run, and missing throughout where the output lacked one of
        the policy data's policies.
        """
        book = self._book_totals()
        not_given = (
            sorted(self._book_ids - self._output_ids)
            if self._book_ids is not None
            and self._table is not None
            and self._table.has_totals
            else []
        )
        self._compare_the_policies_no_output_held()
        match, within, over, missing = self._counts
        empty = Compared.nothing()
        return GradeTotals(
            match=match,
            within=within,
            over=over,
            missing=missing,
            non_matches=pl.concat(
                [
                    empty.non_matches,
                    *(
                        kept
                        for kept in (self._largest, self._missing)
                        if kept is not None
                    ),
                ],
                how="vertical",
            ),
            policy_failures=pl.concat(self._failures)
            if self._failures
            else empty.policy_failures,
            by_variable=self._by_variable
            if self._by_variable is not None
            else empty.by_variable,
            aggregate=self._aggregate.check(),
            compared_ids=frozenset(self._ids),
            variables=frozenset(self._variables),
            output_columns=self._output_columns,
            book_totals=book,
            has_book_totals=self._table is not None and self._table.has_totals,
            not_given=tuple(not_given[:_NAMED]),
            not_given_count=len(not_given),
            shifts=self._shifts if self._shifts is not None else empty.shifts,
        )

    def _book_totals(self) -> Compared:
        """Compare the table's book totals with the model's sums over the run."""
        if self._table is None or not self._table.has_totals or not self._opened:
            return Compared.nothing()
        every_policy_given = (
            self._book_ids is None or self._book_ids <= self._output_ids
        )
        return compare(
            self._book.joined(
                self._table.totals, every_policy_given=every_policy_given
            ),
            self._table.scales,
        )

    def _compare_the_policies_no_output_held(self) -> None:
        """Count every value of a policy the model gave no row for as missing."""
        if self._table is None or not self._opened:
            return
        dropped = sorted(self._table.policies - self._seen)
        if not dropped:
            return
        self._seen.update(dropped)
        for start in range(0, len(dropped), _POLICIES_A_SLICE):
            rows = self._table.rows_for(dropped[start : start + _POLICIES_A_SLICE])
            self._add(
                rows.rename({"value": "expected"}).with_columns(
                    pl.lit(None, dtype=pl.Float64).alias("model")
                )
            )

    def _joined(self, output: pl.DataFrame) -> pl.DataFrame | None:
        """Return the batch's table rows with the model's value beside each, or None."""
        assert self._table is not None  # noqa: S101 -- checked by the callers
        assert self._id is not None  # noqa: S101
        _refuse_an_output_without(output, self._id)
        ids = output[self._id].cast(pl.String)
        repeated = ids.filter(ids.is_duplicated()).unique().sort().to_list()
        if repeated:
            shown = ", ".join(repr(one) for one in repeated[:5])
            msg = (
                f"The model's output holds policy {shown} more than once, so a "
                "policy, a variable and a period would name several values: the "
                "expected table needs one row of output for each policy."
            )
            raise OutputRefused(msg)
        rows = self._table.rows_for(ids.to_list())
        if rows.is_empty():
            return None
        # Only the policies the table has rows for are reshaped: the rest of
        # the batch is run and not compared.
        keyed = output.with_columns(ids.alias("policy")).filter(
            pl.col("policy").is_in(rows["policy"].unique().to_list())
        )
        long = pl.concat(
            [
                _long(keyed, variable, rows)
                for variable in sorted(set(rows["variable"].to_list()))
            ],
            how="vertical",
        )
        return rows.rename({"value": "expected"}).join(
            long, on=["policy", "variable", "period"], how="left", nulls_equal=True
        )

    def _keep_the_largest(self, non_matches: pl.DataFrame) -> None:
        """Keep the :data:`KEPT` largest differences, and as many missing values."""
        given = non_matches.filter(pl.col("class") != "missing")
        missing = non_matches.filter(pl.col("class") == "missing")
        together = (
            given
            if self._largest is None
            else pl.concat([self._largest, given], how="vertical")
        )
        self._largest = largest_first(together, "policy", "variable", "period").head(
            KEPT
        )
        if self._missing is None or self._missing.height < KEPT:
            gathered = (
                missing
                if self._missing is None
                else pl.concat([self._missing, missing], how="vertical")
            )
            self._missing = gathered.head(KEPT)


def _refuse_an_output_without(output: pl.DataFrame, id_column: str | None) -> None:
    """Refuse an output that does not carry the policy data's id column."""
    if id_column is not None and id_column not in output.columns:
        msg = (
            f"The model's output has no {id_column!r} column, so its rows cannot "
            f"be matched to the table's policies: keep {id_column!r} in what "
            "main() returns."
        )
        raise OutputRefused(msg)


def _long(output: pl.DataFrame, variable: str, rows: pl.DataFrame) -> pl.DataFrame:
    """Return ``variable``'s values as ``policy``, ``variable``, ``period``, ``model``.

    Raises:
        OutputRefused: If the table gives a period for a column that holds one
            value a policy, or none for a timeline.

    """
    timeline = _timeline(output, variable, rows)
    if not timeline:
        return output.select(
            "policy",
            pl.lit(variable).alias("variable"),
            pl.lit(None, dtype=pl.Int64).alias("period"),
            pl.col(variable).cast(pl.Float64).alias("model"),
        )
    return (
        output.select(
            "policy",
            pl.col(variable).cast(pl.List(pl.Float64)).alias("model"),
            pl.int_ranges(pl.col(variable).list.len()).alias("period"),
        )
        .explode("model", "period", empty_as_null=False)
        .select(
            "policy",
            pl.lit(variable).alias("variable"),
            pl.col("period").cast(pl.Int64),
            "model",
        )
    )


def _timeline(output: pl.DataFrame, variable: str, rows: pl.DataFrame) -> bool:
    """Return whether the model's ``variable`` is a timeline the table's rows fit.

    Raises:
        OutputRefused: If it holds no numbers, or the table gives a period for
            a column that holds one value a policy, or none for a timeline.

    """
    kind = output.schema[variable]
    timeline = isinstance(kind, pl.List)
    inner = kind.inner if isinstance(kind, pl.List) else kind
    if not (inner.is_numeric() or inner == pl.Null):
        msg = (
            f"The model's {variable!r} holds {kind}, and the table expects numbers "
            "of it: in this version every compared value is a number."
        )
        raise OutputRefused(msg)
    periods = rows.filter(pl.col("variable") == variable)["period"]
    given = periods.null_count() < periods.len()
    absent = periods.null_count() > 0
    if timeline and absent:
        msg = (
            f"The table gives {variable!r} with no period, but the model's "
            f"{variable!r} is a timeline: give each value its period, from 0."
        )
        raise OutputRefused(msg)
    if not timeline and given:
        msg = (
            f"The table gives {variable!r} a period, but the model's {variable!r} "
            "holds one value for each policy: leave its period empty."
        )
        raise OutputRefused(msg)
    return timeline


def _groups(output: pl.DataFrame, timelines: list[str]) -> list[list[str]]:
    """Return ``timelines`` in groups of up to :data:`_VALUES_A_GROUP` values each."""
    groups: list[list[str]] = []
    held = 0
    for variable in timelines:
        values = int(output[variable].list.len().sum() or 0)
        if not groups or held + values > _VALUES_A_GROUP:
            groups.append([])
            held = 0
        groups[-1].append(variable)
        held += values
    return groups


def _one_length(output: pl.DataFrame, group: list[str]) -> bool:
    """Whether every policy's timelines in ``group`` are one length, none missing."""
    if len(group) == 1:
        return not output[group[0]].has_nulls()
    lengths = [pl.col(variable).list.len() for variable in group]
    return bool(
        output.select(
            pl.all_horizontal(
                [length.is_not_null() & (length == lengths[0]) for length in lengths]
            ).all()
        ).item()
    )


def _summed(output: pl.DataFrame, group: list[str], *, timeline: bool) -> pl.DataFrame:
    """Return ``group``'s sums at each period: variable, period, model and gaps.

    The group's columns are named apart while summed, so a model column
    called ``period`` cannot meet the period's own.
    """
    named = {variable: f"__total_{at}" for at, variable in enumerate(group)}
    if timeline:
        wide = output.select(
            *[pl.col(v).cast(pl.List(pl.Float64)).alias(n) for v, n in named.items()],
            pl.int_ranges(pl.col(group[0]).list.len()).alias("__period"),
        ).explode(*named.values(), "__period", empty_as_null=False)
    else:
        wide = output.select(
            *[pl.col(v).cast(pl.Float64).alias(n) for v, n in named.items()],
            pl.lit(None, dtype=pl.Int64).alias("__period"),
        )
    summed = reduce_by_keys(
        wide.lazy(),
        ["__period"],
        list(named.values()),
        *[pl.col(n).filter(_given(n)).sum().alias(n) for n in named.values()],
        *[(~_given(n)).sum().alias(f"{n}__gaps") for n in named.values()],
    )
    return pl.concat(
        [
            summed.select(
                pl.lit(v).alias("variable"),
                pl.col("__period").cast(pl.Int64).alias("period"),
                pl.col(n).alias("model"),
                pl.col(f"{n}__gaps").cast(pl.Int64).alias("gaps"),
            )
            for v, n in named.items()
        ],
        how="vertical",
    )


def _given(column: str) -> pl.Expr:
    """Whether the model gives a value in ``column``: not null, not NaN, finite."""
    return pl.col(column).is_not_null() & pl.col(column).is_finite()
