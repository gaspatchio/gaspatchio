# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's rate, lowered on the cells of one layout.

A rate out of a clocked state is a function of the period ``t`` and the periods
``d`` a life has spent in the state (section 17), months on a monthly
projection. It is written as an ordinary operation tree that may read two
leaves only a state graph has -- ``TimeIn`` (``d``) and ``AtEntry`` (a value
fixed when the life entered, read at ``t - d``) -- beside the frame's columns.
Declaring it refused every operation that reads another period or policy, so
what is left acts on one value and the tree can be evaluated once per cell.

It is evaluated per policy as one list over the cells of a layout (see
``cell_layout``): each per-period frame column the tree reads is gathered at the
cells' periods, ``TimeIn`` is the cells' periods in the state, and an
``AtEntry`` is its value gathered at the cells' entry periods. The binding does
this in the lowering context, so the tree is lowered as declared, by the rules
every other formula uses, and a refusal names what the model wrote.
"""

from __future__ import annotations

import keyword
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import polars as pl

from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    Lit,
    TimeIn,
    WhenThen,
    col_refs,
)
from gaspatchio.frame.lowering.context import Bound, CellBinding, LoweringContext
from gaspatchio.frame.lowering.kinds import (
    a_number_refused,
    kind_of,
    refuse_unless_a_number,
)
from gaspatchio.frame.lowering.lookup import flags_read_as_numbers
from gaspatchio.frame.lowering.polars import lower_mask, lower_polars

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from gaspatchio._semantic.ir import OpNode


@dataclass(frozen=True, eq=False)
class CellFrame:
    """The schema a cell-domain tree is typed against, and nothing more.

    The lowering context types an expression from a frame's ``_schema`` and an
    empty plan over it (``_df``), and a projection rule reads ``_projection``.
    A state graph's rate is typed against the frame's columns and the fold's
    index lists, which no frame holds, and reads no projection.

    The view keeps an instance dictionary, as a frame does: the type probe
    reads whether a frame's plan still resolves out of that dictionary
    (``vars``), past a frame's column lookup, and a slotted view has none to
    read. This view's plan is an empty frame over its schema, so it always
    resolves.
    """

    _schema: pl.Schema
    _df: pl.LazyFrame
    _projection: None = None

    @classmethod
    def of(cls, schema: Mapping[str, pl.DataType]) -> CellFrame:
        """Return the view over ``schema``."""
        full = pl.Schema(schema)
        return cls(_schema=full, _df=pl.LazyFrame(schema=full))


def cell_binding(
    tree: OpNode,
    *,
    schema: Mapping[str, pl.DataType],
    period: pl.Expr,
    leaves: Mapping[TimeIn | AtEntry, Bound],
) -> CellBinding:
    """Bind each per-period column ``tree`` reads to its value at the cells' periods.

    ``period`` is the cells' periods, a list of indices into a per-period list.
    A column that holds one value per policy is left unbound: the rules spread
    it across the cells as they spread it across periods. A bound column keeps
    its own name, so a lookup that misses names the key as the model wrote it.

    Args:
        tree: The rate, as declared.
        schema: The frame's columns and their types.
        period: The cells' periods.
        leaves: What ``TimeIn`` and each ``AtEntry`` hold on these cells.

    Returns:
        The binding to lower ``tree`` with.

    """
    columns = {
        name: Bound(pl.col(name).list.gather(period).alias(name), "list")
        for name in col_refs(tree)
        if isinstance(schema.get(name), pl.List)
    }
    return CellBinding(columns=columns, leaves=dict(leaves))


def lower_on_cells(
    tree: OpNode,
    *,
    on: LoweringContext,
    ones: pl.Expr,
    line: str = "a state graph's rate",
) -> pl.Expr:
    """Lower ``tree`` to one list of numbers per policy over ``binding``'s cells.

    The tree is lowered as declared and in value position, so a comparison is
    its 1.0/0.0 indicator (section 11.1.26), as is a stored flag. A value that
    is one number per policy is spread across the cells by ``ones``, a list of
    1.0 per cell. The answer is ``List(Float64)``, the type the fold reads.

    A lookup key read off the clock that is a flag -- a comparison of the
    count, a flag fixed on entry -- is read as its 0 or 1 against a table keyed
    so, and refused by name against one keyed by codes, as the frame reads a
    flag key. The product's record writes that reading into its trees
    (``lookup.flags_written_as_numbers``), so a key it wrote arrives here as a
    number; this reads what it could not write, and refuses by name a flag
    against any other keys.

    A rate is a number. One whose value is text, a date, a date and time, a
    time of day or a duration is refused here, by ``line`` and the value as the
    model wrote it, with the move a rate has (``refuse_unless_a_rate``): read
    as a double, the text "0.25" would be 0.25, a date its count of days and a
    duration its count of microseconds -- a duration of zero a rate of 0 --
    numbers the model never wrote.

    Args:
        tree: The rate, as declared.
        on: The cells it is lowered on: the schema it is typed against (see
            ``CellFrame``), what its columns and leaves hold there, and
            whether any life reaches them (see ``LoweringContext``).
        ones: A list of 1.0 per cell.
        line: What a refusal calls the rate, such as the transition it is for.

    Returns:
        The rate's value at every cell, per policy.

    """
    tree, _ = _read_as_a_rate(tree, on, line)
    expr = lower_mask(tree, on)
    if on.shape_of_expr(expr) != "list":
        expr = ones * expr.cast(pl.Float64)
    return expr.cast(pl.List(pl.Float64))


def lower_as_declared(
    tree: OpNode,
    *,
    on: LoweringContext,
    line: str = "a state graph's rate",
) -> pl.Expr:
    """Lower ``tree`` over ``binding``'s cells as an operand of a larger tree reads it.

    What ``lower_on_cells`` reads, with the same refusals, in its own type and
    shape: neither spread across the cells nor cast, so the value can be
    evaluated once and read back as the same value.

    Args:
        tree: The rate, as declared.
        on: The cells it is lowered on: the schema it is typed against (see
            ``CellFrame``), what its columns and leaves hold there, and
            whether any life reaches them (see ``LoweringContext``).
        line: What a refusal calls the rate, such as the transition it is for.

    Returns:
        The rate's value, one number per policy or one per cell.

    """
    _, expr = _read_as_a_rate(tree, on, line)
    return expr


def _read_as_a_rate(
    tree: OpNode, ctx: LoweringContext, line: str
) -> tuple[OpNode, pl.Expr]:
    """Return ``tree`` as the cells read it and its value, refused unless a number."""
    # A lookup key read off the clock is read as the frame reads a flag key
    # (``lookup.flags_read_as_numbers``): the record has written every key it
    # could, so this is the refusal of one it could not.
    tree = flags_read_as_numbers(tree, ctx)
    # The value's type at the root, before a cast would hide it. A per-period
    # value is judged by its elements (kinds.kind_of).
    expr = lower_polars(tree, ctx)
    refuse_unless_a_rate(line=line, operand=tree, dtype=ctx.dtype_of_expr(expr))
    return tree, expr


# Each kind a rate's value may hold that no rate is: what it is, the count a
# basis may key a rate on instead, how that count is built off the value, the
# unit the count's column is named for, and the name of the column the example
# counts where the rate reads no column of its own.
_NO_RATE: Final[dict[str, tuple[str, str, str, str, str]]] = {
    "duration": (
        "A length of time",
        "the count in the unit the basis keys on",
        "{count} = {value}.polars_native().dt.total_days()",
        "days",
        "waiting",
    ),
    "date": (
        "A date",
        "the count read off it",
        "{count}, the whole years between another date and {value}",
        "years",
        "issued",
    ),
    "datetime": (
        "A date and time",
        "the count read off it",
        "{count}, the whole days between another date and time and {value}",
        "days",
        "issued_at",
    ),
    "time": (
        "A time of day",
        "the count read off it",
        "{count}, the whole hours from midnight to {value}",
        "hours",
        "called_at",
    ),
}


def refuse_unless_a_rate(
    *, line: str, operand: OpNode, dtype: pl.DataType | None, kind: str = "rate"
) -> None:
    """Refuse a rate whose value is not a number, with the move a rate has.

    Text, a date, a date and time, a time of day or a duration is refused as
    the frame refuses one in a numeric call (``kinds.refuse_unless_a_number``),
    by ``line`` and the value as the model wrote it. The frame's move -- write
    the count, and the call over that -- is right for arithmetic and wrong for
    a rate. A length of time or a moment is no rate, and no count of one is:
    a waiting period of 90 days written as the count 90 is a force of 90 a
    year, or a probability outside [0, 1], and 0 days moves no one, silently.
    So for those four kinds the move builds the count as a column of the frame
    and reads the rate off the basis by it: the count finds the rate, and is
    never the rate. Text keeps the frame's move, since the number the text
    stands for is the rate as written.

    Args:
        line: What the refusal calls the rate, such as the transition it is for.
        operand: The rate, as declared.
        dtype: The type of the rate's value, or ``None`` where it is not read.
        kind: What the model calls the value: a rate, or a payment's pattern,
            which has the same move in its own word.

    Raises:
        TypeError: If the rate's value is not a number.

    """
    entry = _NO_RATE.get(str(kind_of(dtype)))
    if dtype is None or entry is None:
        refuse_unless_a_number(line=line, operand=operand, dtype=dtype)
        return
    what, count, built, unit, example = entry
    # A column lends the count its name, spelled as the model can type it; an
    # expression, or a rate that reads several columns, an example, said so.
    name, say = (operand.name, "") if isinstance(operand, Col) else (example, ", say")
    value, column = _spelled_column(name), _spelled_column(f"{name}_{unit}")
    msg = (
        f"{a_number_refused(line=line, operand=operand, dtype=dtype)} {what} is "
        f"not a {kind}, and no count of one is. If the {kind} depends on it, build "
        f"{count} as a column of the frame first -- "
        f"{built.format(count=column, value=value)}{say} -- and read the {kind} off "
        f"the basis by that column, such as table.lookup(key={column}): the count "
        f"finds the {kind} in the basis, and is never the {kind} itself."
    )
    raise TypeError(msg)


def _spelled_column(name: str) -> str:
    """Return the frame column ``name`` as a model types it: ``af.n``, ``af['n m']``."""
    if name.isidentifier() and not keyword.iskeyword(name):
        return f"af.{name}"
    return f"af[{name!r}]"


# How a value reads on a pooled rung: varying with the periods in the state or the
# entry period, the same on every cell of the rung, or a condition settled true
# or false there.
_VARIES: Final = "varies"
_SAME: Final = "same"
_TRUE: Final = "true"
_FALSE: Final = "false"
_COMPARISONS: Final = frozenset({"lt", "le", "gt", "ge", "eq", "ne"})
_MIRRORED: Final = {
    "lt": "gt",
    "le": "ge",
    "gt": "lt",
    "ge": "le",
    "eq": "eq",
    "ne": "ne",
}
_CLIP_ARGS: Final = {"upper": 2, "both": 3}


def pools_exactly(
    tree: OpNode,
    *,
    state: str,
    ultimate_after: int,
    entries: Iterable[str],
) -> bool:
    """Say whether ``tree`` is provably the same on every cell of the pooled rung.

    A clock pooled at ``K`` puts every life ``K`` or more periods into the state
    on one rung that stands for them all, which section 17 calls exact "only
    where nothing the state's rates and payments read -- its count or its
    values at entry -- changes from count K on", and has the producer check
    before it pools. This is the check's static half. It answers ``True`` only
    where the tree's own operations prove it: the tree reads neither the
    state's count nor a value fixed on entry to it, or reads them only under a
    ``when`` whose condition a literal settles from ``K`` on
    (``when(on_claim < 24)`` with ``K = 24``), or through a ``clip`` whose
    upper bound is a literal no greater than ``K``. Anything it cannot prove,
    the kernel checks on the rate's values.

    The tree is taken as the state graph admitted it: the graph's grid check
    has already refused every call that does not act on one value, so a call
    here is the same on every cell wherever its arguments are.

    Args:
        tree: A rate out of ``state``, as declared.
        state: The pooled state.
        ultimate_after: ``K``, where it pools.
        entries: The names of the values fixed on entry to ``state``.

    Returns:
        Whether the rate is the same on every cell of the rung.

    Raises:
        TypeError: If ``entries`` is one name written as a string, which
            would be read letter by letter.

    """
    if isinstance(entries, str):
        msg = (
            f"the values fixed on entry to {state!r} are given as a collection "
            f"of names, such as {{{entries!r}}}, not as one string: {entries!r} "
            f"would be read letter by letter."
        )
        raise TypeError(msg)
    return _past(tree, state, ultimate_after, frozenset(entries)) != _VARIES


def _past(node: OpNode, state: str, k: int, entries: frozenset[str]) -> str:
    """Read ``node`` on the rung pooled at ``k``: varying, the same, or settled."""
    match node:
        case Lit() | Col() | TimeIn() | AtEntry() as leaf:
            return _past_leaf(leaf, state, entries)
        case BinOp() as binop:
            return _past_binop(binop, state, k, entries)
        case Call(name="clip", args=args, attrs=attrs) if _capped(
            args, dict(attrs), state, k
        ):
            return _SAME
        case Call(args=args):
            # The tree has passed the state graph's grid check, so every call
            # acts on one value: the same arguments give the same answer.
            return _joined(tuple(_past(arg, state, k, entries) for arg in args))
        case WhenThen() as when_then:
            return _past_when_then(when_then, state, k, entries)
        case _:
            # A rollforward state or an engine fragment is never in a product's
            # trees, and a stay reads the state's moves, which this tree does not
            # hold: nothing about one is proved here.
            return _VARIES


def _past_leaf(
    leaf: Lit | Col | TimeIn | AtEntry, state: str, entries: frozenset[str]
) -> str:
    """Read a leaf on the rung: only the state's count and its entry values vary."""
    if _is_count(leaf, state) or (isinstance(leaf, AtEntry) and leaf.name in entries):
        return _VARIES
    return _SAME


def _past_binop(node: BinOp, state: str, k: int, entries: frozenset[str]) -> str:
    """Read an operator on the rung: a settled comparison, logic, or arithmetic."""
    settled = _settled_comparison(node.op, node.left, node.right, state, k)
    if settled is not None:
        return settled
    sides = (_past(node.left, state, k, entries), _past(node.right, state, k, entries))
    if node.op in {"and", "or"}:
        return _logical(node.op, *sides)
    return _joined(sides)


def _past_when_then(node: WhenThen, state: str, k: int, entries: frozenset[str]) -> str:
    """Read a ``when`` on the rung: the branch its condition settles, else both."""
    settled = _past(node.cond, state, k, entries)
    if settled == _TRUE:
        return _past(node.then, state, k, entries)
    if settled == _FALSE:
        return _past(node.otherwise, state, k, entries)
    if settled == _VARIES:
        return _VARIES
    branches = (
        _past(node.then, state, k, entries),
        _past(node.otherwise, state, k, entries),
    )
    return _joined(branches)


def _joined(parts: tuple[str, ...]) -> str:
    """Return ``_VARIES`` if any part varies on the rung, else ``_SAME``."""
    return _VARIES if _VARIES in parts else _SAME


def _logical(op: str, left: str, right: str) -> str:
    """Read ``left <op> right`` on the rung, ``op`` being ``and`` or ``or``."""
    absorbing, neutral = (_FALSE, _TRUE) if op == "and" else (_TRUE, _FALSE)
    if absorbing in (left, right):
        return absorbing
    if _VARIES in (left, right):
        return _VARIES
    if left == right == neutral:
        return neutral
    return _SAME


def _settled_comparison(
    op: str, left: OpNode, right: OpNode, state: str, k: int
) -> str | None:
    """Read ``TimeIn(state) <op> c`` on the rung; ``None`` for any other shape.

    On the rung the periods in the state run ``k, k + 1, ...``, so the
    comparison is settled where it holds, or fails, for every one of them.
    """
    if op not in _COMPARISONS:
        return None
    if _is_count(left, state) and (bound := _number(right)) is not None:
        operator = op
    elif _is_count(right, state) and (bound := _number(left)) is not None:
        operator = _MIRRORED[op]
    else:
        return None
    settled = {
        "lt": _FALSE if bound <= k else _VARIES,
        "le": _FALSE if bound < k else _VARIES,
        "gt": _TRUE if bound < k else _VARIES,
        "ge": _TRUE if bound <= k else _VARIES,
        "eq": _FALSE if bound < k else _VARIES,
        "ne": _TRUE if bound < k else _VARIES,
    }
    return settled[operator]


def _capped(
    args: tuple[OpNode, ...], attrs: dict[str, object], state: str, k: int
) -> bool:
    """Say whether a ``clip`` caps ``TimeIn(state)`` at a literal of ``k`` or less."""
    bounds = attrs.get("bounds")
    if not isinstance(bounds, str) or len(args) != _CLIP_ARGS.get(bounds, 0):
        return False
    if not _is_count(args[0], state):
        return False
    upper = _number(args[-1])
    if upper is None or upper > k:
        return False
    if bounds == "both":
        lower = _number(args[1])
        return lower is not None and lower <= upper
    return True


def _is_count(node: OpNode, state: str) -> bool:
    """Say whether ``node`` is ``state``'s own count, ``TimeIn(state)``."""
    return isinstance(node, TimeIn) and node.state == state


def _number(node: OpNode) -> float | None:
    """Return a literal number's value; ``None`` for anything else, a flag included."""
    if not isinstance(node, Lit):
        return None
    value = node.value
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)
