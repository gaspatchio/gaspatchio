# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Prepare the same lookup meaning for public table reads and mortality lowering."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    Lit,
    TimeIn,
    WhenThen,
    cell_leaves,
    non_finite_literal_message,
)
from gaspatchio.frame.lowering.artefacts import (
    register_table,
    table_for,
    table_named,
    table_schema,
)
from gaspatchio.frame.lowering.context import context_for_operands
from gaspatchio.frame.lowering.ingress import to_node
from gaspatchio.frame.lowering.kinds import describe, shown, written

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from collections.abc import Set as AbstractSet

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.assumptions._data import TableData
    from gaspatchio.frame.lowering.context import LoweringContext

# The two values a flag is read as, as a table holds them.
_FLAG_VALUES: frozenset[float] = frozenset({0.0, 1.0})
# The operators whose answer is a flag whatever their operands hold: a
# comparison, and the logic joining two. On the cells a flag key written with
# one is known to be a flag without typing it.
_FLAG_OPERATORS: frozenset[str] = frozenset(
    {"lt", "le", "gt", "ge", "eq", "ne", "and", "or"}
)
# The calls whose answer is a flag whatever they read: the negation, the six
# tests of a value that is not there and membership of a set.
_FLAG_CALLS: frozenset[str] = frozenset(
    {
        "not_",
        "is_finite",
        "is_in",
        "is_infinite",
        "is_nan",
        "is_not_nan",
        "is_not_null",
        "is_null",
    }
)
# How a refusal writes a comparison back as the model wrote it.
_COMPARED: dict[str, str] = {
    "lt": "<",
    "le": "<=",
    "gt": ">",
    "ge": ">=",
    "eq": "==",
    "ne": "!=",
}


def lookup_node(
    table: TableData,
    dimensions: Mapping[str, object],
    on_missing: str | float | None = None,
    *,
    ctx: LoweringContext | None = None,
) -> Call:
    """Pin the table identity and validated operands in one semantic read.

    A key that is a flag, against a dimension the table holds as numbers, is
    read as its 0 or 1 -- as a flag is in arithmetic -- and the record says
    so: the operand is written ``key * 1.0``, so the document is a numeric
    query every engine and reader answers alike. A dimension whose keys are
    not 0 and 1 is refused, naming its keys, since a flag there would read
    as a code it was never meant as.
    """
    inputs, miss_mode, miss_fill = table._lookup_inputs(dimensions, on_missing)  # noqa: SLF001 - shared table data contract
    fingerprint = register_table(table)
    if miss_fill is not None and not math.isfinite(miss_fill):
        msg = non_finite_literal_message(miss_fill, " as lookup's 'fill_value'")
        raise ValueError(msg)
    key_columns, _ = table_schema(table.name, fingerprint)
    operands = [to_node(arg) for arg in inputs]
    if ctx is not None and len(key_columns) == len(operands):
        operands = [
            _a_flag_read_as_its_number(table, column, operand, ctx)
            for column, operand in zip(key_columns, operands, strict=True)
        ]
    return Call(
        name="lookup",
        args=tuple(operands),
        attrs=(
            ("table", table.name),
            ("table_fingerprint", fingerprint),
            ("on_missing", miss_mode),
            ("fill_value", miss_fill),
        ),
    )


# The two reads of an assumption table by its keys: the exact read (11.1.24)
# and the read between pivots (11.1.44). Both carry the table's name and
# fingerprint and take one operand per key column, so wherever a key on the
# cells is written as a number, or a refusal names the table a rate reads,
# the two are treated alike.
TABLE_READS: frozenset[str] = frozenset({"lookup", "lookup.interpolated"})
# What an interpolated read does past its first or last pivot, when asked.
EXTRAPOLATIONS: tuple[str, ...] = ("flat", "linear")
# How many differing combinations an uneven-pivots refusal lists.
_UNEVEN_SHOWN = 5


def check_interpolation_arguments(
    table_name: str, interpolate: object, extrapolate: object
) -> None:
    """Refuse an ``interpolate=`` or ``extrapolate=`` the read cannot mean.

    Raises:
        ValueError: If more than one key is named, if ``extrapolate=`` comes
            without ``interpolate=``, or if it is neither ``"flat"`` nor
            ``"linear"``.

    """
    if interpolate is not None and not isinstance(interpolate, str):
        msg = (
            f"interpolate= names one key of the table {table_name!r} to read "
            f"between its pivots; it was given {interpolate!r}. An interpolated "
            "read interpolates on one key, the others exact: pass that one "
            'dimension\'s name as text, as interpolate="age".'
        )
        raise ValueError(msg)
    if extrapolate is None:
        return
    if interpolate is None:
        msg = (
            f"extrapolate= says what an interpolated read does past its first "
            f"or last pivot, and this read of the table {table_name!r} reads "
            "the table exactly. Name the key to read between pivots as well, "
            'as interpolate="age", or drop extrapolate=.'
        )
        raise ValueError(msg)
    if extrapolate not in EXTRAPOLATIONS:
        msg = (
            f"extrapolate= is 'flat' or 'linear' (it was given {extrapolate!r}): "
            "'flat' holds the end pivot's value past the table, 'linear' carries "
            "the end segment's line on. Leave it out for a miss under the read's "
            "on_missing."
        )
        raise ValueError(msg)


def interpolated_lookup_node(  # noqa: PLR0913 - the read's own arguments
    table: TableData,
    dimensions: Mapping[str, object],
    on_missing: str | float | None,
    *,
    interpolate: str,
    extrapolate: str | None,
    ctx: LoweringContext | None = None,
) -> Call:
    """Record a read between a table's pivots on one numeric key (11.1.44).

    The operands and the first four attributes are exactly those
    ``lookup_node`` gives the same read; ``interpolate`` records the processed
    key column read between its pivots and ``extrapolate`` what the read does
    past them. It is its own identifier, so a reader that predates it never
    reads it as an exact lookup: 1.0.0 refuses the file through its formulas
    fingerprint, which it cannot reproduce over an identifier it does not know.

    Raises:
        ValueError: As ``check_interpolation_arguments``, and if the key is
            not a dimension of the table, holds anything but numbers, has
            one pivot, or has different pivots under different combinations
            of the other keys.

    """
    check_interpolation_arguments(table.name, interpolate, extrapolate)
    column = _interpolated_column(table, interpolate)
    pivots_of(table, column)
    exact = lookup_node(table, dimensions, on_missing, ctx=ctx)
    return Call(
        name="lookup.interpolated",
        args=exact.args,
        attrs=(
            *exact.attrs,
            ("interpolate", column),
            ("extrapolate", extrapolate),
        ),
    )


def _interpolated_column(table: TableData, interpolate: str) -> str:
    """Return the processed key column a dimension name reads, if it is numeric."""
    columns = table._reconstruction_dimensions()  # noqa: SLF001 - shared table data contract
    column = columns.get(interpolate)
    if column is None:
        msg = (
            f"interpolate={interpolate!r} is not a dimension of the table "
            f"{table.name!r}, whose dimensions are {', '.join(columns)}. Name "
            "the one numeric dimension to read between its pivots."
        )
        raise ValueError(msg)
    held = None if table._df is None else table._df.schema.get(column)  # noqa: SLF001 - shared table data contract
    if held is not None and (
        held == pl.String or isinstance(held, (pl.Categorical, pl.Enum))
    ):
        msg = (
            f"interpolate={interpolate!r} names a key of the table "
            f"{table.name!r} that holds text, and a read between two labels "
            "has no meaning. Interpolate on a numeric dimension, and read this "
            "one exactly."
        )
        raise ValueError(msg)
    if held is not None and not held.is_numeric():
        msg = (
            f"interpolate={interpolate!r} names a key of the table "
            f"{table.name!r} that holds {held}, not numbers. Interpolate on a "
            "numeric dimension, and read this one exactly."
        )
        raise ValueError(msg)
    return column


def pivots_of(table: TableData, column: str) -> pl.Series:
    """Return the sorted distinct pivots of a processed key column.

    The pivots must be the same under every combination of the table's other
    keys: one line between two pivots is drawn per combination, and a
    combination missing a pivot would draw a different line from the others
    without the model saying so.

    Raises:
        ValueError: If the column has one pivot, or the pivots differ between
            combinations of the other keys.

    """
    frame = table._df  # noqa: SLF001 - shared table data contract
    if frame is None:
        msg = "Table data not processed. This should not happen."
        raise RuntimeError(msg)
    pivots = frame.get_column(column).drop_nulls().unique().sort()
    if pivots.len() < 2:  # noqa: PLR2004 - a line needs two ends
        msg = (
            f"The key {column!r} of the table {table.name!r} has one pivot "
            f"({pivots.to_list()}), and a read between pivots needs two. Read "
            "it exactly, without interpolate=."
        )
        raise ValueError(msg)
    others = [c for c in frame.columns if c not in {column, table._value}]  # noqa: SLF001 - shared table data contract
    if not others:
        return pivots
    held = frame.group_by(others, maintain_order=True).agg(
        pl.col(column).drop_nulls().unique().sort().alias("pivots")
    )
    uneven = held.filter(pl.col("pivots") != pl.lit(pivots.implode()))
    if uneven.is_empty():
        return pivots
    shown = [
        ", ".join(f"{c}={row[c]!r}" for c in others) + f" holds {row['pivots']}"
        for row in uneven.head(_UNEVEN_SHOWN).iter_rows(named=True)
    ]
    more = uneven.height - len(shown)
    msg = (
        f"An interpolated read of the table {table.name!r} on {column!r} needs "
        f"the same pivots under every combination of its other keys, and they "
        f"differ: the table holds {pivots.to_list()} in all, and "
        + "; ".join(shown)
        + (f"; and {more} more" if more > 0 else "")
        + ". Give every combination the same pivots, or read the table exactly."
    )
    raise ValueError(msg)


def _a_flag_read_as_its_number(
    table: TableData,
    column: str,
    operand: OpNode,
    ctx: LoweringContext,
    *,
    on_the_cells: bool = False,
) -> OpNode:
    """Return a flag key written as its 0 or 1, or the key as it stands.

    A key read off a state graph's clock -- the periods in a state, or a
    value fixed on entry -- has no kind on the frame: it is a value of one
    cell of the product's grid, read where the state graph folds its rates
    (section 17), and a line computed on the frame refuses it by name. On the
    frame it is left as written, and the product's record writes it as a
    number (``flags_written_as_numbers``). What the record leaves as declared
    comes back here ``on_the_cells`` (``flags_read_as_numbers``): a comparison
    is a flag there without being typed, and a flag against a dimension held
    as anything but numbers is refused, since it finds no key.

    One such key stays out of the record: a key declared where its column held
    a number and valued where it holds a flag. The payload is written with no
    frame, so it holds the key as declared, and a reader refuses that document
    with ``lookup-key-type``. It is read here as its 0 or 1, so the answer is
    right, and it is not refused on the frame.
    """
    if cell_leaves(operand) and not on_the_cells:
        return operand
    held = None if table._df is None else table._df.schema.get(column)  # noqa: SLF001 - shared table data contract
    if held is None:
        return operand
    if not held.is_numeric():
        if on_the_cells and _holds_a_flag(operand, ctx, on_the_cells=True):
            raise TypeError(_a_flag_against_another_kind(table, column, operand, held))
        return operand
    if not _holds_a_flag(operand, ctx, on_the_cells=on_the_cells):
        return operand
    keys = _keys_held(table, column)
    if not set(keys.to_list()) <= _FLAG_VALUES:
        raise TypeError(
            _a_flag_against_codes(
                table, column, operand, keys, on_the_cells=on_the_cells
            )
        )
    return BinOp(op="mul", left=operand, right=Lit(1.0))


def _keys_held(table: TableData, column: str) -> pl.Series:
    """Return the distinct keys a table holds in ``column``, in order."""
    return table._df.get_column(column).drop_nulls().unique().sort()  # type: ignore[union-attr]  # noqa: SLF001 - shared table data contract


def _holds_a_flag(operand: OpNode, ctx: LoweringContext, *, on_the_cells: bool) -> bool:
    """Say whether a key holds a flag: true or false, per policy or per period."""
    from gaspatchio.frame.lowering.polars import lower_arg  # noqa: PLC0415 - cycle

    if on_the_cells and (
        (isinstance(operand, BinOp) and operand.op in _FLAG_OPERATORS)
        or (isinstance(operand, Call) and operand.name == "not_")
    ):
        return True
    return is_a_flag_kind(ctx.dtype_of_expr(lower_arg(operand, ctx)[0]))


def is_a_flag_kind(dtype: pl.DataType | None) -> bool:
    """Say whether a column of ``dtype`` holds flags, per policy or per period."""
    inner = dtype.inner if isinstance(dtype, pl.List) else dtype
    return inner == pl.Boolean


def a_value_holds_a_flag(value: object, node: OpNode) -> bool:
    """Say whether a declared value holds a flag, on the frame it came from.

    The rule the cells read a key by, asked on the frame, where a column's kind
    is known. A value that holds no frame is judged by how it is written. One
    that cannot be typed is no flag here: declaring it stands, and it is refused
    where the product is valued, in words that name the value at entry.

    Args:
        value: The value as the model passed it.
        node: Its tree.

    Returns:
        Whether the value answers true or false.

    """
    ctx = context_for_operands([value])
    if ctx is None:
        return reads_as_a_flag(node, entries=frozenset())
    try:
        return _holds_a_flag(node, ctx, on_the_cells=True)
    except (TypeError, ValueError, pl.exceptions.PolarsError):
        return False


def reads_as_a_flag(
    key: OpNode,
    *,
    entries: AbstractSet[str],
    columns: AbstractSet[str] = frozenset(),
) -> bool:
    """Say whether ``key`` is a flag, from how it is written and what it reads.

    Nothing here needs a frame: a comparison, the logic joining two, the
    negation, a test of a value and a written true or false are flags by what
    they are; a ``when()`` is one where each branch is, a column in a branch
    being one if the ``when()`` noted it held flags where it was read; a value at
    entry is one if it is named among those that hold flags.

    Args:
        key: A lookup's key.
        entries: The values at entry that hold flags.
        columns: The columns a ``when()`` around ``key`` noted as flags.

    Returns:
        Whether the key answers true or false.

    """
    match key:
        case BinOp(op=op):
            flag = op in _FLAG_OPERATORS
        case Call(name=name):
            flag = name in _FLAG_CALLS
        case Lit(value=value):
            flag = isinstance(value, bool)
        case Col(name=name):
            flag = name in columns
        case AtEntry(name=name):
            flag = name in entries
        case WhenThen(then=then, otherwise=otherwise, flag_columns=noted):
            flag = reads_as_a_flag(
                then, columns=columns | noted, entries=entries
            ) and reads_as_a_flag(otherwise, columns=columns | noted, entries=entries)
        case _:
            flag = False
    return flag


def flags_written_as_numbers(tree: OpNode, *, entries: AbstractSet[str]) -> OpNode:
    """Return a tree as a product's record writes it, its flag keys as numbers.

    Section 11.1.24: a flag against a dimension the table holds as numbers is
    read as its 0 or 1, and the record says so, ``key * 1.0``, so the document
    is a numeric query every engine and reader answers alike. A key on the
    frame is written so where the model reads the table (``lookup_node``). A
    key read off a state graph's clock is written here, with the product, as
    no frame is needed to know it is a flag (``reads_as_a_flag``).

    A flag against any other dimension is left as declared: valuing the product
    lowers every tree, and ``flags_read_as_numbers`` refuses it there by name,
    so no published record holds it. So is a key whose table this process never
    filed, which the lookup rule refuses in its own words. The table is found
    by the content the record names, so one re-sourced under its name since
    leaves the record as it stands.

    Args:
        tree: A rate, a payment pattern or a value at entry, as declared.
        entries: The values at entry that hold flags.

    Returns:
        The tree, each flag key read off the clock written ``key * 1.0``; the
        tree as declared where it holds none.

    """

    def written(lookup: Call, args: tuple[OpNode, ...]) -> tuple[OpNode, ...]:
        flags = [
            reads_as_a_flag(arg, entries=entries) and bool(cell_leaves(arg))
            for arg in args
        ]
        if not any(flags):
            return args
        keyed = _keyed_by_flags(lookup, len(args))
        return tuple(
            BinOp(op="mul", left=arg, right=Lit(1.0)) if flag and within else arg
            for arg, flag, within in zip(args, flags, keyed, strict=True)
        )

    return _each_lookup_keyed(tree, written)


def _keyed_by_flags(lookup: Call, count: int) -> tuple[bool, ...]:
    """Say of each of ``count`` keys whether its dimension holds numbers within 0, 1."""
    attrs = dict(lookup.attrs)
    name, fingerprint = attrs.get("table"), attrs.get("table_fingerprint")
    if not isinstance(name, str) or not isinstance(fingerprint, str):
        return (False,) * count
    try:
        table = table_for(fingerprint)
        key_columns, _ = table_schema(name, fingerprint)
    except KeyError:
        return (False,) * count
    if len(key_columns) != count or table._df is None:  # noqa: SLF001 - shared table data contract
        return (False,) * count
    held = table._df.schema  # noqa: SLF001 - shared table data contract
    return tuple(
        column in held
        and held[column].is_numeric()
        and set(_keys_held(table, column).to_list()) <= _FLAG_VALUES
        for column in key_columns
    )


def flags_read_as_numbers(tree: OpNode, ctx: LoweringContext) -> OpNode:
    """Return a tree read on a state graph's cells, its flag keys read as 0 or 1.

    ``lookup_node`` reads a flag key as its 0 or 1 against a dimension the
    table holds as numbers -- a table keyed true and false holds 1.0 and 0.0
    -- and refuses one against codes other than 0 and 1. A key read off a
    state graph's clock has no kind on the frame, so it was left as written,
    and the record writes it as a number with the product
    (``flags_written_as_numbers``). The fold reads the record's trees, so such
    a key arrives here already a number, and is not converted twice, as is one
    the model wrote so (``(g.time_in('disabled') >= 3) * 1.0``).

    What the cells still decide is what the record could not: a flag against a
    dimension that does not hold 0 and 1, which the record left as declared and
    which is refused here, and a key only the valuing frame shows to be a flag,
    which is read by the same rule (see ``_a_flag_read_as_its_number``). Every
    other key, and every other node, is left as written.

    Args:
        tree: A rate or a payment pattern, as the record holds it.
        ctx: The lowering context over the cells it is read on.

    Returns:
        The tree, each flag key read off the clock written ``key * 1.0``.

    Raises:
        TypeError: If a flag key read off the clock meets a dimension whose
            keys are numbers other than 0 and 1, or are not numbers.

    """
    return _each_lookup_keyed(
        tree, lambda lookup, args: _keys_read_on_the_cells(lookup, args, ctx)
    )


def _each_lookup_keyed(
    tree: OpNode,
    keys: Callable[[Call, tuple[OpNode, ...]], tuple[OpNode, ...]],
) -> OpNode:
    """Return ``tree`` with ``keys`` applied to every lookup keyed off the clock."""
    rebuilt: OpNode
    if isinstance(tree, BinOp):
        rebuilt = BinOp(
            op=tree.op,
            left=_each_lookup_keyed(tree.left, keys),
            right=_each_lookup_keyed(tree.right, keys),
        )
    elif isinstance(tree, WhenThen):
        rebuilt = replace(
            tree,
            cond=_each_lookup_keyed(tree.cond, keys),
            then=_each_lookup_keyed(tree.then, keys),
            otherwise=_each_lookup_keyed(tree.otherwise, keys),
        )
    elif isinstance(tree, Call):
        args = tuple(_each_lookup_keyed(arg, keys) for arg in tree.args)
        if tree.name in TABLE_READS and any(cell_leaves(arg) for arg in args):
            args = keys(tree, args)
        rebuilt = Call(tree.name, args, tree.attrs)
    else:
        return tree
    # The tree as declared where nothing in it was a flag key on the clock.
    return tree if rebuilt == tree else rebuilt


def _keys_read_on_the_cells(
    lookup: Call, args: tuple[OpNode, ...], ctx: LoweringContext
) -> tuple[OpNode, ...]:
    """Return a lookup's keys with each flag read off the clock as its 0 or 1.

    A record the lookup rule would refuse -- a table this process never
    filed, a key count its table does not take -- is left for the rule to
    refuse in its own words.
    """
    attrs = dict(lookup.attrs)
    name, fingerprint = attrs.get("table"), attrs.get("table_fingerprint")
    if not isinstance(name, str) or not isinstance(fingerprint, str):
        return args
    try:
        table = table_named(name, fingerprint)
        key_columns, _ = table_schema(name, fingerprint)
    except (KeyError, ValueError):
        return args
    if len(key_columns) != len(args):
        return args
    return tuple(
        _a_flag_read_as_its_number(table, column, arg, ctx, on_the_cells=True)
        if cell_leaves(arg)
        else arg
        for column, arg in zip(key_columns, args, strict=True)
    )


def _dimension_named(table: TableData, column: str) -> str:
    """Return the dimension a key column is read under, as the table names it."""
    from gaspatchio.assumptions._dimensions import DataDimension  # noqa: PLC0415

    return next(
        (
            name
            for name, dim in table._dimensions.items()  # noqa: SLF001 - shared table data contract
            if isinstance(dim, DataDimension)
            and (dim.rename_to or dim.column) == column
        ),
        column,
    )


def _flag_said(operand: OpNode) -> tuple[str, str | None]:
    """Return a flag read on the cells as a refusal says it, and as code if it has one.

    A comparison of the clock, a column or a number with another is written
    back as the model wrote it, ``g.time_in('disabled') >= 1``; the periods in
    a state as ``g.time_in('disabled')``. A value fixed on entry has no
    spelling of its own -- the model holds it under a name of its choosing --
    so it is said by its name and written as no code.
    """
    if (
        isinstance(operand, BinOp)
        and operand.op in _COMPARED
        and isinstance(operand.left, TimeIn | Col | Lit)
        and isinstance(operand.right, TimeIn | Col | Lit)
    ):
        code = (
            f"{written(operand.left)} {_COMPARED[operand.op]} {written(operand.right)}"
        )
        return code, code
    if isinstance(operand, TimeIn):
        return written(operand), written(operand)
    if isinstance(operand, AtEntry):
        return shown(operand), None
    return "the key", None


def _a_flag_against_codes(
    table: TableData,
    column: str,
    operand: OpNode,
    keys: pl.Series,
    *,
    on_the_cells: bool = False,
) -> str:
    """Word the refusal of a flag against a dimension keyed by other numbers."""
    dimension = _dimension_named(table, column)
    listed = ", ".join(f"{key:g}" for key in keys.head(6).to_list())
    more = ", ..." if keys.len() > 6 else ""  # noqa: PLR2004 - a quotation
    if on_the_cells:
        said, code = _flag_said(operand)
        key = (
            f"when({code}).then(2).otherwise(1)"
            if code is not None
            else f"a when() on {said} that answers the code for true and for false"
        )
        return (
            f"Table {table.name!r} cannot be looked up on dimension {dimension!r} "
            f"with a flag: {said} is true or false, which reads as 1 or 0, and "
            f"this table's keys are {listed}{more}. A flag against keys that are "
            "not 0 and 1 would read as a code it was never meant as (a 1/2 smoker "
            "code would answer true as the non-smoker's row). The key is read on "
            "the state graph's cells, where no column of the model points holds "
            f"it, so write the code the table means in the rate itself: look the "
            f"table up by {key}, with the codes the table uses."
        )
    named = f"af.{operand.name}" if isinstance(operand, Col) else "the key"
    return (
        f"Table {table.name!r} cannot be looked up on dimension {dimension!r} "
        f"with a flag: {named} is true or false, which reads as 1 or 0, and "
        f"this table's keys are {listed}{more}. A flag against keys that are "
        "not 0 and 1 would read as a code it was never meant as (a 1/2 smoker "
        "code would answer true as the non-smoker's row). Write the key the "
        "table means while setting up the model points: "
        f"pl.when(pl.col({(operand.name if isinstance(operand, Col) else 'key')!r}))"
        ".then(2).otherwise(1), with the codes the table uses."
    )


def _a_flag_against_another_kind(
    table: TableData, column: str, operand: OpNode, held: pl.DataType
) -> str:
    """Word the refusal of a flag read on the cells against keys of another kind."""
    dimension = _dimension_named(table, column)
    said, code = _flag_said(operand)
    key = (
        f"when({code}).then(...).otherwise(...)"
        if code is not None
        else f"a when() on {said}"
    )
    return (
        f"Table {table.name!r} cannot be looked up on dimension {dimension!r} "
        f"with a flag: {said} is true or false, and this table holds the "
        f"dimension's keys as {describe(held)}, so no key would ever match. The "
        "key is read on the state graph's cells, where no column of the model "
        "points holds it, so write the key the table means in the rate itself: "
        f"look the table up by {key}, answering the table's own key for true and "
        "for false."
    )
