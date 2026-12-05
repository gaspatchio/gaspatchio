# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The expected table ``gspio grade`` compares a model's output to.

One row for each value the source model gives: the policy, the model's
output column, the position in that column's timeline (empty for a column
that holds one value a policy), and the number. A row with no policy is a
book total: the source's value for that variable at that period, summed
over the whole book. The writer numbers every timeline itself from 0, so
nobody types a period, and records in the file the source's policy count, the
count its book totals cover, the policy data's id column and who wrote it, so
the report never invents a count or guesses an id. The reader checks a table
before anything runs and hands the grade one batch's rows at a time: a table
of every value of 100,000 policies runs to billions of rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import polars as pl

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence
    from pathlib import Path

__all__ = [
    "ExpectedTable",
    "ExpectedTableRefused",
    "read_expected_table",
    "refuse_policies_the_book_lacks",
    "refuse_totals_over_another_book",
    "the_id_column",
    "write_expected_table",
]

_COLUMNS: Final = ("policy", "variable", "period", "value")
_KEY: Final = "gaspatchio.expected."
# How many offending rows a refusal names before it says how many more.
_NAMED: Final = 5
# How many of the table's rows the duplicate check holds at once. Grouping
# every row at once cost about 130 bytes a row -- 9.5 GB for 72 million --
# so the table is checked a hash slice of its policies at a time.
_ROWS_A_SLICE = 5_000_000


class ExpectedTableRefused(ValueError):  # noqa: N818 -- a refusal, named as the others are
    """An expected table, or its match to the policy data, that cannot be compared."""


@dataclass(frozen=True, slots=True)
class ExpectedTable:
    """A checked expected table: what it holds, and how to read a batch of it.

    Attributes:
        path: The table's file.
        id_column: The policy data's id column the writer recorded, or None.
        source_policies: How many policies the source holds, as the writer
            recorded it; None where no tool stated it.
        tool: The writer's name and version, or None.
        not_stated: How many positions of the writer's timelines the source
            stated nothing at -- a gap or a late start -- and so has no row.
        totals_policies: How many policies the book totals cover, as the
            writer recorded it; None where no tool stated it.
        policies: Every policy the table has rows of its own for, as text;
            the book totals name none.
        variables: Every output column the table names, in a policy's rows
            or a book total.
        scales: For each variable, the largest absolute expected value over
            the policies' own rows: the scale a policy's all-zero timeline
            falls back to, and a book total's too.
        totals: The book-total rows -- ``variable``, ``period`` and
            ``value``, read whole: a few rows a variable.

    """

    path: Path
    id_column: str | None
    source_policies: int | None
    tool: str | None
    not_stated: int
    totals_policies: int | None
    policies: frozenset[str]
    variables: frozenset[str]
    scales: dict[str, float]
    totals: pl.DataFrame

    @property
    def has_totals(self) -> bool:
        """Whether the table holds any book total."""
        return self.totals.height > 0

    def rows_for(self, policies: Collection[str]) -> pl.DataFrame:
        """Return the table's own rows for ``policies``, read with a filter.

        Never the whole table. A book total belongs to no policy, so it is
        never among them.
        """
        wanted = list(policies)
        return (
            _scan(self.path)
            .filter(pl.col("policy").is_in(wanted))
            .collect(engine="streaming")
        )


def write_expected_table(  # noqa: PLR0913 -- the table and what it records of its source
    timelines: pl.DataFrame | Sequence[pl.DataFrame],
    path: Path,
    *,
    id_column: str,
    source_policies: int | None,
    tool: str,
    tool_version: str,
    source_digest: str | None,
    totals_policies: int | None = None,
) -> Path:
    """Write an expected table for ``gspio grade``, with what it knows of its source.

    The one way the product writes the table, so that the count on the
    grade's first line ("12 of 31 policies") comes from the tool that read
    the source and never from whoever runs the grade.

    Args:
        timelines: ``policy``, ``variable`` and ``value``, one row a policy
            and variable. ``value`` is a list -- the variable's timeline,
            numbered from 0 here -- or a number, for a variable that holds
            one value a policy. Where ``value`` is a list, an optional boolean
            ``single`` column marks the variables holding one value (a list of
            one), so both kinds fit one frame. A null inside a timeline is a
            period the source states nothing at: no row is written for it,
            and the count of them is recorded. A NaN or an infinity is
            refused, as is a value with no timeline at all. A null ``policy`` makes the
            row a book total: the source's value for that variable summed
            over the whole book. Several frames are written as one table.
        path: Where the table is written, as parquet.
        id_column: The policy data's column ``policy`` names its policies by.
        source_policies: How many policies the source holds; None where it
            is not known, and the report then says "source count not stated".
        tool: The name of the tool that read the source.
        tool_version: That tool's version.
        source_digest: The source file's digest, where the tool has one.
        totals_policies: How many policies the book totals cover, where the
            table has totals and the tool knows; the grade refuses totals
            over a different number of policies than the policy data holds.

    Returns:
        ``path``.

    Raises:
        ExpectedTableRefused: If the rows are a table the grade would refuse.

    Examples:
        >>> import polars as pl, tempfile, pathlib
        >>> rows = pl.DataFrame(
        ...     {
        ...         "policy": ["P1"],
        ...         "variable": ["reserve"],
        ...         "value": [[100.0, 95.5]],
        ...     }
        ... )
        >>> out = pathlib.Path(tempfile.mkdtemp()) / "expected.parquet"
        >>> _ = write_expected_table(
        ...     rows,
        ...     out,
        ...     id_column="policy_id",
        ...     source_policies=1,
        ...     tool="my-reader",
        ...     tool_version="1",
        ...     source_digest=None,
        ... )
        >>> pl.read_parquet(out)["period"].to_list()
        [0, 1]

    """
    frames = [timelines] if isinstance(timelines, pl.DataFrame) else list(timelines)
    rows = pl.concat([_long(frame) for frame in frames], how="vertical")
    # A null left in ``value`` is one a timeline's list held: a period the
    # source states nothing at. ``_long`` refuses every other null.
    not_stated = rows["value"].null_count()
    rows = rows.drop_nulls("value")
    _check(rows.lazy())
    metadata = {
        f"{_KEY}format": "1",
        f"{_KEY}id_column": id_column,
        f"{_KEY}tool": tool,
        f"{_KEY}tool_version": tool_version,
    }
    if source_policies is not None:
        metadata[f"{_KEY}source_policies"] = str(source_policies)
    if source_digest is not None:
        metadata[f"{_KEY}source_digest"] = source_digest
    if totals_policies is not None:
        metadata[f"{_KEY}totals_policies"] = str(totals_policies)
    if not_stated:
        metadata[f"{_KEY}not_stated"] = str(not_stated)
    rows.write_parquet(path, metadata=metadata)
    return path


def read_expected_table(path: Path) -> ExpectedTable:
    """Read and check an expected table, holding only what describes it.

    Raises:
        ExpectedTableRefused: If the file cannot be read as the four columns,
            or holds no rows, a duplicate, or a value that is missing, not
            finite or not a number.

    """
    lazy = _scan(path)
    _check(lazy)
    own = lazy.filter(pl.col("policy").is_not_null())
    described = (
        own.group_by("variable")
        .agg(pl.col("value").abs().max().alias("scale"))
        .collect(engine="streaming")
    )
    policies = own.select(pl.col("policy").unique()).collect(engine="streaming")
    totals = (
        lazy.filter(pl.col("policy").is_null())
        .select("variable", "period", "value")
        .collect(engine="streaming")
    )
    recorded = _recorded(path)
    count = recorded.get("source_policies")
    totals_count = recorded.get("totals_policies")
    tool = recorded.get("tool")
    return ExpectedTable(
        path=path,
        id_column=recorded.get("id_column"),
        source_policies=None if count is None else int(count),
        tool=None
        if tool is None
        else f"{tool} {recorded.get('tool_version', '')}".strip(),
        not_stated=int(recorded.get("not_stated", "0")),
        totals_policies=None if totals_count is None else int(totals_count),
        policies=frozenset(policies["policy"].to_list()),
        variables=frozenset(described["variable"].to_list())
        | frozenset(totals["variable"].to_list()),
        scales=dict(zip(described["variable"], described["scale"], strict=True)),
        totals=totals,
    )


def the_id_column(
    book: pl.DataFrame, table: ExpectedTable, *, named: str | None = None
) -> str:
    """Return the policy data's column the table's ``policy`` names policies by.

    The column the writer recorded, or the one ``named`` -- ``gspio grade
    --policy-id-column`` -- which a csv needs, having no place to record it.
    Without either -- a csv, or a parquet table not written by
    :func:`write_expected_table` -- the columns that can be an id, whole
    numbers or text with a different value on every row; where several can,
    the one whose values, as text, hold every policy the table names. Never a
    guess: anything else is refused, naming the candidates.

    Raises:
        ExpectedTableRefused: If the recorded or named column is not in the
            policy data, the two disagree, or not exactly one column can be
            the id.

    """
    if named is not None:
        if table.id_column is not None and table.id_column != named:
            msg = (
                f"The table names its policies by {table.id_column!r}, and "
                f"--policy-id-column says {named!r}. Give the one the table was "
                "written against, or leave the option out."
            )
            raise ExpectedTableRefused(msg)
        if named not in book.columns:
            msg = (
                f"--policy-id-column names {named!r}, which the policy data does "
                f"not hold; its columns are {book.columns}."
            )
            raise ExpectedTableRefused(msg)
        return named
    if table.id_column is not None:
        if table.id_column not in book.columns:
            msg = (
                f"The table names its policies by {table.id_column!r}, which the "
                f"policy data does not hold; its columns are {book.columns}."
            )
            raise ExpectedTableRefused(msg)
        return table.id_column
    candidates = [name for name in book.columns if _can_be_an_id(book[name])]
    if len(candidates) == 1:
        return candidates[0]
    holding = [
        name
        for name in candidates
        if table.policies <= set(book[name].cast(pl.String).to_list())
    ]
    if len(holding) == 1:
        return holding[0]
    could = holding or candidates
    msg = (
        "The table does not say which column of the policy data names its "
        f"policies, and {len(could)} could: {could}. Name it with "
        "--policy-id-column, or write the table with "
        "write_expected_table(..., id_column=...), which records it."
        if could
        else "The table does not say which column of the policy data names its "
        "policies, and no column of whole numbers or text has a different value "
        "on every row. Name it with --policy-id-column, or write the table with "
        "write_expected_table(..., id_column=...), which records it."
    )
    raise ExpectedTableRefused(msg)


def refuse_policies_the_book_lacks(
    book: pl.DataFrame, id_column: str, table: ExpectedTable
) -> None:
    """Refuse a table with rows for a policy the policy data does not hold.

    Raises:
        ExpectedTableRefused: Naming the first such policies.

    """
    held = set(book[id_column].cast(pl.String).to_list())
    lacking = sorted(table.policies - held)
    if lacking:
        msg = (
            f"The table has rows for {len(lacking):,} policies the policy data's "
            f"{id_column!r} does not hold: {_some(lacking)}."
        )
        raise ExpectedTableRefused(msg)


def refuse_totals_over_another_book(
    policies_in_data: int, table: ExpectedTable
) -> None:
    """Refuse book totals that cover a different number of policies than the data.

    A total is the source's value summed over its book; set against a model
    run over some other set of policies it is a difference nobody could
    explain. A count on a table with no totals is ignored, and so is a
    count the table does not state.

    Raises:
        ExpectedTableRefused: If the table has totals and states how many
            policies they cover, and that is not ``policies_in_data``.

    """
    if not table.has_totals or table.totals_policies is None:
        return
    if table.totals_policies != policies_in_data:
        msg = (
            f"The table's book totals cover {table.totals_policies:,} policies, "
            f"and the policy data holds {policies_in_data:,}: the totals must be "
            "over the book given."
        )
        raise ExpectedTableRefused(msg)


def _long(frame: pl.DataFrame) -> pl.DataFrame:
    """Return ``frame`` as the four columns, each timeline numbered from 0."""
    missing = [
        name for name in ("policy", "variable", "value") if name not in frame.columns
    ]
    if missing:
        msg = f"The rows to write lack {missing}: they need policy, variable and value."
        raise ExpectedTableRefused(msg)
    keyed = frame.with_columns(
        pl.col("policy").cast(pl.String).replace("", None),
        pl.col("variable").cast(pl.String),
    )
    absent = keyed.filter(pl.col("value").is_null())
    if absent.height:
        named = ", ".join(
            ("book total" if policy is None else f"policy {policy!r}")
            + f", {variable!r}"
            for policy, variable in absent.select("policy", "variable")
            .head(_NAMED)
            .iter_rows()
        )
        msg = (
            f"{absent.height:,} rows to write have no value at all: {named}. A "
            "timeline may leave a period empty, as a null in its list; a row with "
            "nothing in it says nothing the grade can compare."
        )
        raise ExpectedTableRefused(msg)
    if not isinstance(frame.schema["value"], pl.List):
        return keyed.select(
            "policy",
            "variable",
            pl.lit(None, dtype=pl.Int64).alias("period"),
            pl.col("value").cast(pl.Float64),
        )
    single = pl.col("single") if "single" in frame.columns else pl.lit(value=False)
    numbered = keyed.with_columns(
        single.alias("__single"),
        pl.int_ranges(pl.col("value").list.len()).alias("period"),
    ).explode("value", "period", empty_as_null=False)
    return numbered.select(
        "policy",
        "variable",
        pl.when(pl.col("__single"))
        .then(None)
        .otherwise(pl.col("period"))
        .cast(pl.Int64)
        .alias("period"),
        pl.col("value").cast(pl.Float64),
    )


def _scan(path: Path) -> pl.LazyFrame:
    """Return the table as a lazy frame of the four columns, ``policy`` as text.

    A book total has a null ``policy``: a csv's empty field reads as null, and
    a parquet table's ``""`` is made null here, so the two are one thing.
    """
    if not path.is_file():
        msg = f"The expected table {str(path)!r} is not a file."
        raise ExpectedTableRefused(msg)
    try:
        if path.suffix.lower() == ".csv":
            lazy = pl.scan_csv(
                path,
                schema_overrides={
                    "policy": pl.String,
                    "variable": pl.String,
                    "period": pl.Int64,
                    "value": pl.Float64,
                },
            )
        else:
            lazy = pl.scan_parquet(path)
        schema = lazy.collect_schema()
    except (OSError, pl.exceptions.PolarsError) as unread:
        msg = f"The expected table {path.name!r} could not be read: {unread}"
        raise ExpectedTableRefused(msg) from unread
    missing = [name for name in _COLUMNS if name not in schema]
    if missing:
        names = ", ".join(repr(name) for name in missing)
        msg = (
            f"The expected table {path.name!r} has no {names} column: it needs "
            "'policy', 'variable', 'period' and 'value'."
        )
        raise ExpectedTableRefused(msg)
    if not (schema["value"].is_numeric() or schema["value"] == pl.Null):
        msg = (
            f"The expected table's 'value' column holds {schema['value']}; in this "
            "version every expected value is a number."
        )
        raise ExpectedTableRefused(msg)
    return lazy.select(
        pl.col("policy").cast(pl.String).replace("", None),
        pl.col("variable").cast(pl.String),
        pl.col("period").cast(pl.Int64),
        pl.col("value").cast(pl.Float64),
    )


def _check(lazy: pl.LazyFrame) -> None:
    """Refuse a table that cannot be compared, naming the rows that make it so."""
    try:
        counted = lazy.select(
            pl.len().alias("rows"),
            (pl.col("value").is_null() | ~pl.col("value").is_finite())
            .sum()
            .alias("unvalued"),
            (pl.col("period") < 0).sum().alias("negative"),
        ).collect(engine="streaming")
    except pl.exceptions.PolarsError as unread:
        msg = f"The expected table could not be read as numbers: {unread}"
        raise ExpectedTableRefused(msg) from unread
    rows, unvalued, negative = counted.row(0)
    if not rows:
        msg = "The expected table has no rows, so there is nothing to compare."
        raise ExpectedTableRefused(msg)
    if unvalued:
        named = _rows_named(
            lazy.filter(pl.col("value").is_null() | ~pl.col("value").is_finite())
        )
        msg = (
            f"{unvalued:,} rows of the expected table have no value, or one that "
            f"is not finite: {named}. Only the model's side can be missing."
        )
        raise ExpectedTableRefused(msg)
    if negative:
        named = _rows_named(lazy.filter(pl.col("period") < 0))
        msg = f"Periods count from 0, and {negative:,} rows count below it: {named}."
        raise ExpectedTableRefused(msg)
    slices = max(1, -(-rows // _ROWS_A_SLICE))
    repeated = pl.concat(
        [
            lazy.filter(pl.col("policy").hash() % slices == part)
            .group_by("policy", "variable", "period")
            .len()
            .filter(pl.col("len") > 1)
            .collect(engine="streaming")
            for part in range(slices)
        ],
        how="vertical",
    ).sort("policy", "variable", "period", nulls_last=True)
    if repeated.height:
        msg = (
            f"{repeated.height:,} positions of the expected table are given more "
            f"than once: {_rows_named(repeated.lazy())}."
        )
        raise ExpectedTableRefused(msg)


def _rows_named(lazy: pl.LazyFrame) -> str:
    """Name the first few rows of ``lazy`` by policy, variable and period."""
    first = (
        lazy.select("policy", "variable", "period")
        .head(_NAMED)
        .collect(engine="streaming")
    )
    return ", ".join(
        ("book total" if policy is None else f"policy {policy!r}")
        + f", {variable!r}"
        + ("" if period is None else f", period {period}")
        for policy, variable, period in first.iter_rows()
    )


def _recorded(path: Path) -> dict[str, str]:
    """Return what the writer recorded in a parquet table's metadata, by short name."""
    if path.suffix.lower() == ".csv":
        return {}
    metadata = pl.read_parquet_metadata(path)
    return {
        key[len(_KEY) :]: value
        for key, value in metadata.items()
        if key.startswith(_KEY)
    }


def _can_be_an_id(column: pl.Series) -> bool:
    """Whether ``column`` can name policies: whole numbers or text, all distinct."""
    kind = column.dtype
    if not (kind.is_integer() or kind == pl.String):
        return False
    return column.null_count() == 0 and column.n_unique() == column.len()


def _some(values: Sequence[str]) -> str:
    """Name the first few of ``values``, and how many more there are."""
    shown = ", ".join(repr(value) for value in values[:_NAMED])
    more = len(values) - _NAMED
    return shown if more <= 0 else f"{shown} and {more:,} more"
