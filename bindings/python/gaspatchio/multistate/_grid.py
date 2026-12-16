# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The cells behind one answer of a state graph, for one policy, as a long table.

``g.grid(one, of="dlr")`` finds the answer ``of`` names in the frame's own
calculation log -- the line a door of this product wrote -- and reads the
valuation off it: where the lives start, their seeds, the discount, the
streams and their amounts. It lays that valuation out as the answer's fold
lays it (``state_graph_fold.fold_cells``) and folds the one row through the
plugin that hands back the cells the fold sums, then lays each cell out as a
row: its period, state and periods in the state, its lives, the probabilities
the fold read there, the values fixed at entry, and, for a valued answer, each
stream's value per life and the reserve the cell holds.

Before it hands the table back it sums it to the answer it names -- the lives,
the cash or the reserve in each period, or the value at the starting cell --
and refuses a table that does not tie out, rather than show cells that
disagree with the column.

Which cells are shown is the fold's own reach rule: a cell a life can reach
from where the lives start, within the periods it has been reachable for. A
reached cell that holds no lives -- behind a move whose rate is 0 -- is shown
with its zero, since the fold read its rates there; a cell no life can reach
is omitted. The starting cohort of a life that starts in a clocked state --
the fold's seed lane -- is its own rows, ``from_start`` true, at its own
periods in the state, which run ahead of every claim the projection opens; on
a pooled rung, which both can reach, each keeps its own row, as the fold keeps
each its own lives, rates and values.
"""

from __future__ import annotations

import keyword
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, NoReturn, Protocol, cast

import numpy as np
import polars as pl

from gaspatchio._semantic.ir import BinOp, Call, Lit, col_refs
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.calculations import CalculationRecord, OverwriteRecord
from gaspatchio.frame.lowering.artefacts import state_graph_for
from gaspatchio.frame.lowering.columns import column_reference
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.polars import lower_polars
from gaspatchio.frame.lowering.rules.state_graph import _run, _valuations
from gaspatchio.frame.lowering.state_graph_fold import (
    HORIZON_COLUMN,
    FoldCells,
    fold_cells,
    product_reads,
    seed_as_passed,
    staying,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    PAYMENT_READS,
    STATE_GRAPH_DOORS,
    discount_reads,
    seed_reads,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from numpy.typing import NDArray

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.base import ActuarialFrame
    from gaspatchio.frame.calculation_log import _RunLaid
    from gaspatchio.frame.lowering.state_graph_spec import FoldSpec
    from gaspatchio.multistate.graph import StateGraph


class _FrameLog(Protocol):
    """What the moved-input check reads of the frame: its log, and its own judgement."""

    _calculations: Sequence[object]
    _state_graph_runs: Mapping[str, _RunLaid]

    def _keeps_its_values(self, record: CalculationRecord, at: int) -> bool: ...


_OCCUPANCY: Final = "state_graph.occupancy"
_CASHFLOW: Final = "state_graph.cashflow"
_HELD: Final = "state_graph.held"
_VALUE0: Final = "state_graph.value0"
_DOORS: Final = (
    "g.occupancy(af, state=...), g.cashflow(af, payment), "
    "g.held_reserve(af, state=..., discount=...) or g.reserve(af, given=..., "
    "discount=...)"
)
# A table that sums to within this share of the terms it adds up ties out. The
# fold and the table add the same numbers in different orders, so the two may
# differ in the last bits; a table read off other inputs differs by far more.
_TIES: Final = 1e-10
_ANSWER: Final = "answer"


@dataclass(frozen=True, slots=True)
class _Term:
    """One stream an answer values: its name, its sign and its amount's tree."""

    stream: str
    sign: int
    amount: OpNode


@dataclass(frozen=True, slots=True)
class _Answer:
    """What ``of=`` names: its column, the door's call, and the streams it values."""

    column: str
    call: Call
    terms: tuple[_Term, ...]

    @property
    def door(self) -> str:
        """Return the identifier of the door's call: ``state_graph.held``, say."""
        return self.call.name

    @property
    def valued(self) -> bool:
        """Say whether the answer values its streams: a held reserve or a value0."""
        return self.door in {_HELD, _VALUE0}


def _cells_behind(graph: StateGraph, af: ActuarialFrame, of: str) -> pl.DataFrame:
    """Return the cells behind the answer ``of`` names, for ``af``'s one row.

    The table and the refusals ``StateGraph.grid`` documents. Refusals come
    first: the frame, the name, the row count (one count collected), then
    what ``of`` names. Then the row is collected once, beside the fold's
    inputs, and folded through the cells plugin.
    """
    _require_frame(graph, af)
    _require_name(graph, of)
    plan = af._df  # noqa: SLF001 -- the frame's plan
    rows = 0 if plan is None else int(plan.select(pl.len()).collect().item())
    if plan is None or rows != 1:
        _refuse_rows(of, rows)
    answer, at = _answer_named(graph, af, of)
    run = _run(answer.call)
    spec = _own_valuation(plan, answer.call, run, af)
    _refuse_inputs_gone(plan, answer, spec, run)
    _refuse_inputs_moved(af, answer, at, spec, run)
    on_frame = LoweringContext(frame=af)
    beside: dict[str, pl.Expr] = {_ANSWER: column_reference(answer.column)}
    for i, term in enumerate(answer.terms):
        beside[f"amount_{i}"] = lower_polars(term.amount, on_frame)
    for name, (_, tree) in state_graph_for(*run).entries.items():
        beside[f"entry_{name}"] = lower_polars(tree, on_frame)
    for name, tree in spec.seed_entries.items():
        beside[f"seed_{name}"] = lower_polars(tree, on_frame)
    folded = fold_cells(plan, frame=af, spec=spec, beside=beside)
    grid = _Decoded(graph, folded, answer).table()
    _tie_out(graph, grid, folded, answer)
    return grid


def _own_valuation(
    plan: pl.LazyFrame, call: Call, run: tuple[str, str, str], af: ActuarialFrame
) -> FoldSpec:
    """Return the fold behind the one policy's answer: of its own start.

    A call naming ``given`` reads one fold. A call reading each policy's start
    off a column reads one fold per start it lists, and the policy's answer
    is its own start's, so its cells are that fold's. A start the call does
    not list, or none, is refused as the plan refuses it when it runs.
    """
    folds = _valuations(call, run)
    first = folds[0]
    if first.start is None:
        return first
    start = (
        plan.select(lower_polars(first.start.column, LoweringContext(frame=af)))
        .collect()
        .item()
    )
    for spec in folds:
        if spec.given == start:
            return spec
    listed = ", ".join(f"'{state}'" for state in first.start.starts)
    if start is None:
        msg = (
            f"1 policy has no start in "
            f"{seed_as_passed('given=', first.start.column)}: every policy starts "
            f"in one of starts=[{listed}]. Fill the column, or filter those "
            f"policies out first."
        )
    else:
        msg = (
            f"starts=[{listed}] does not list {start!r}, which 1 policy starts "
            f"in: list it in starts=, or correct the book."
        )
    raise ValidationError(msg, parameter_name="of", provided_value=start)


# --- what of= names ---------------------------------------------------------------


def _require_frame(graph: StateGraph, af: object) -> None:
    """Refuse an ``af`` that is not a frame."""
    # The frame imports the expression layer this module builds on.
    from gaspatchio.frame.base import ActuarialFrame  # noqa: PLC0415 -- cycle

    if isinstance(af, ActuarialFrame):
        return
    msg = (
        f"g.grid(af, of=...) shows the cells behind one answer of StateGraph "
        f"'{graph.name}' for one policy, and af= is the frame holding that "
        f"answer for that one policy; got {type(af).__name__}. Pass the frame "
        f"the model returned for it."
    )
    raise ValidationError(msg, parameter_name="af", provided_value=type(af).__name__)


def _require_name(graph: StateGraph, of: object) -> None:
    """Refuse an ``of=`` that is not a column's name."""
    if isinstance(of, str) and of:
        return
    msg = (
        f"g.grid(af, of=...) names, as text, the column an answer of StateGraph "
        f"'{graph.name}' was assigned to -- of='dlr' for af.dlr = "
        f"g.held_reserve(...); got {of!r}."
    )
    raise ValidationError(msg, parameter_name="of", provided_value=of)


def _refuse_rows(of: str, rows: int) -> NoReturn:
    """Refuse a frame of other than one row, saying how many arrived."""
    held = "no rows" if rows == 0 else f"{rows:,} rows"
    msg = (
        f"g.grid(af, of={of!r}) shows the cells behind one policy's answer, and "
        f"the frame holds {held}. A row is one policy, or one policy under one "
        f"scenario. Run the model on that policy's model point alone -- "
        f"af, g = model(ActuarialFrame(mp.filter(pl.col('policy_id') == 42))), "
        f"with model returning the graph beside the frame -- and pass that "
        f"frame, with one scenario on a scenario axis. "
        f"af.filter(af.policy_id == 42) works too, but narrows af itself, and "
        f"a filter written after the model has run still folds the whole book "
        f"first."
    )
    raise ValidationError(msg, parameter_name="af", provided_value=rows)


def _answer_named(
    graph: StateGraph, af: ActuarialFrame, of: str
) -> tuple[_Answer, int]:
    """Return the answer ``of`` names and its place in the log, or refuse it.

    A refusal names the column and the doors.
    """
    try:
        node_id = af.graph.latest(of)
    except ValueError:
        _refuse_not_an_answer(graph, of, "names no column of the frame")
    log = af._calculations  # noqa: SLF001 -- the frame's own log
    at = next(
        (
            i
            for i in range(len(log) - 1, -1, -1)
            if isinstance(entry := log[i], CalculationRecord)
            and f"{entry.column}@{entry.ordinal}" == node_id
        ),
        None,
    )
    record = None if at is None else log[at]
    if at is None or not isinstance(record, CalculationRecord):
        _refuse_not_an_answer(
            graph, of, "is data the frame arrived with, which no line assigned"
        )
    answer = _door_written(record.column, record.node)
    if answer is None:
        _refuse_not_an_answer(
            graph,
            of,
            "is not one, as the door wrote it: a column built from an answer, "
            "or from anything else, is not an answer",
        )
    fingerprint = dict(answer.call.attrs).get("fingerprint")
    if fingerprint != graph.fingerprint():
        other = state_graph_for(*_run(answer.call)).name
        msg = (
            f"g.grid(af, of={of!r}): {_spelled(record.column)} is an answer of "
            f"StateGraph '{other}', and this graph is StateGraph '{graph.name}', "
            f"another product (fingerprint {str(fingerprint)[:15]}... against "
            f"{graph.fingerprint()[:15]}...). Ask the graph whose answer it is: "
            f"its own .grid(af, of={of!r})."
        )
        raise ValidationError(msg, parameter_name="of", provided_value=of)
    wrong = _streams_written(graph, answer)
    if wrong is not None:
        _refuse_not_an_answer(graph, of, f"is not one, as a door writes it: {wrong}")
    return answer, at


def _refuse_inputs_moved(
    af: ActuarialFrame,
    answer: _Answer,
    at: int,
    spec: FoldSpec,
    run: tuple[str, str, str],
) -> None:
    """Refuse an answer one of whose inputs was written again after it was valued.

    The answer's fold read its inputs as they stood where it went on the
    plan, and the line multiplied each stream by its amount as it stood
    there. The cells are folded from the frame as it stands, so a column
    either read written again since -- other than to itself
    (``af.x = af.x``) -- would give cells of other inputs than the column's.
    """
    frame = cast("_FrameLog", af)
    log = frame._calculations  # noqa: SLF001 -- the frame's own log
    laid = frame._state_graph_runs.get(spec.column)  # noqa: SLF001 -- where the fold went on
    product = state_graph_for(*run)
    folded = {*product_reads(product), *seed_reads(spec), *discount_reads(spec)}
    amounts = {name for term in answer.terms for name in col_refs(term.amount)}
    start = at if laid is None else min(laid.position, at)
    for i in range(start, len(log)):
        entry = log[i]
        reads = folded | (amounts if i > at else set())
        if not isinstance(entry, CalculationRecord | OverwriteRecord):
            continue
        if entry.column not in reads or i == at:
            continue
        if isinstance(entry, CalculationRecord) and frame._keeps_its_values(entry, i):  # noqa: SLF001 -- the frame's own judgement of a rewrite
            continue
        moved = _spelled(entry.column)
        msg = (
            f"g.grid(af, of={answer.column!r}): {moved} was written again after "
            f"{_spelled(answer.column)} was valued, so the frame no longer holds "
            f"the inputs that column was valued on, and its cells would be "
            f"folded from the later ones. Ask for the grid before {moved} is "
            f"written again, or value the product again on a new column after "
            f"it and ask for that column's cells."
        )
        raise ValidationError(msg, parameter_name="of", provided_value=answer.column)


def _refuse_inputs_gone(
    plan: pl.LazyFrame, answer: _Answer, spec: FoldSpec, run: tuple[str, str, str]
) -> None:
    """Refuse a frame that no longer holds a column the answer's cells are folded from.

    The grid folds the valuation again from the frame's columns as they
    stand, so a ``select`` or ``drop`` after the valuation that left out one
    of them leaves nothing to fold. The refusal names each such column as the
    model wrote it, and what reads it.
    """
    product = state_graph_for(*run)
    reads: dict[str, str] = {answer.column: "the answer itself"}
    for name in product_reads(product):
        reads.setdefault(
            name,
            "the projection's horizon"
            if name == HORIZON_COLUMN
            else "the product's rates, patterns or values at entry",
        )
    for name in seed_reads(spec):
        reads.setdefault(name, "the valuation's seeds")
    for name in discount_reads(spec):
        reads.setdefault(name, "the discount")
    for term in answer.terms:
        for name in col_refs(term.amount):
            reads.setdefault(name, f"the amount of '{term.stream}'")
    held = set(plan.collect_schema().names())
    gone = [name for name in reads if name not in held]
    if not gone:
        return
    named = "; ".join(f"{_spelled(name)}, read by {reads[name]}" for name in gone)
    msg = (
        f"g.grid(af, of={answer.column!r}) folds {_spelled(answer.column)} "
        f"again from the frame's own columns, and the frame no longer holds "
        f"{len(gone)} of them: {named}. A select(...) or drop(...) after the "
        f"valuation left them out. Ask for the grid of the frame before that "
        f"select or drop -- have the model hand back the frame and the graph "
        f"before it trims its outputs -- or keep these columns in it."
    )
    raise ValidationError(msg, parameter_name="af", provided_value=gone)


def _refuse_not_an_answer(graph: StateGraph, of: str, why: str) -> NoReturn:
    """Refuse an ``of=`` that names no answer, naming the column and the doors."""
    msg = (
        f"g.grid(af, of={of!r}) shows the cells behind a column one of "
        f"StateGraph '{graph.name}''s doors assigned -- {_DOORS} -- and "
        f"{_spelled(of)} {why}. Name the column one door call assigned, "
        f"af.<name> = g.<door>(af, ...), and nothing else. A column that "
        f"chooses between answers or combines them -- when(...).then(af.a)"
        f".otherwise(af.b), af.a + af.b -- has no cells of its own: read it "
        f"through each answer's own column, of='a' and of='b'."
    )
    raise ValidationError(
        msg,
        parameter_name="of",
        provided_value=of,
        valid_options=sorted(STATE_GRAPH_DOORS.values()),
    )


def _door_written(column: str, node: OpNode) -> _Answer | None:
    """Return ``node`` as a door writes an answer, or ``None`` where it is not one.

    A door writes the lives as its call alone, and a stream's cash, held
    reserve or value at the start as each stream's amount times its call, the
    paid streams summed less the collected ones (``graph._recombined``):
    every call the same but for its stream. Anything else -- a column built
    from an answer among them -- is not an answer.
    """
    if isinstance(node, Call):
        return _Answer(column, node, ()) if node.name == _OCCUPANCY else None
    terms = _terms(node)
    if not terms:
        return None
    first = terms[0][2]
    same = {key: value for key, value in first.attrs if key != "payment"}
    for _, _, call in terms:
        attrs = dict(call.attrs)
        if (
            call.name != first.name
            or call.args != first.args
            or not isinstance(attrs.pop("payment", None), str)
            or attrs != same
        ):
            return None
    if first.name == _CASHFLOW and len(terms) > 1:
        return None
    return _Answer(
        column,
        first,
        tuple(
            _Term(str(dict(call.attrs)["payment"]), sign, amount)
            for sign, amount, call in terms
        ),
    )


def _streams_written(graph: StateGraph, answer: _Answer) -> str | None:
    """Say how the answer's streams differ from one door's line, or ``None``.

    One door call values each stream once, with its declared sign and amount,
    the paid ones by name and then the collected ones by name. Two answers
    added together value a stream twice, or put a paid stream after a
    collected one, and are refused. A sum of reads of different valuations
    differs in its calls, which ``_door_written`` refuses. A sum of reads of
    disjoint paid streams under one valuation, in name order, is the very
    tree the door writes for those streams, and is that answer.
    """
    names = [term.stream for term in answer.terms]
    twice = next((name for name in names if names.count(name) > 1), None)
    if twice is not None:
        return (
            f"it values the stream '{twice}' {names.count(twice)} times, and a "
            f"door values each stream once -- answers added together are not an "
            f"answer"
        )
    declared = {payment.name: payment for payment in graph.payments}
    for term in answer.terms:
        payment = declared.get(term.stream)
        if payment is None or payment.sign != term.sign:
            return f"its stream '{term.stream}' is not one this graph declares"
        if payment.amount != term.amount:
            return f"the stream '{term.stream}' is multiplied by another amount"
    paid = sorted(term.stream for term in answer.terms if term.sign > 0)
    collected = sorted(term.stream for term in answer.terms if term.sign < 0)
    if names != [*paid, *collected]:
        return (
            "its streams are not in the order one door writes them -- answers "
            "added together are not an answer"
        )
    return None


def _terms(node: OpNode) -> list[tuple[int, OpNode, Call]] | None:
    """Return ``node`` as signed ``amount * call`` terms, as a door writes a line."""
    match node:
        case BinOp(op="mul", left=amount, right=Call() as call):
            return [(1, amount, call)] if call.name in PAYMENT_READS else None
        case BinOp(op="sub", left=Lit(value=zero), right=right) if (
            isinstance(zero, float) and zero == 0.0
        ):
            last = _terms(right)
            if last is None or len(last) != 1 or last[0][0] != 1:
                return None
            return [(-1, last[0][1], last[0][2])]
        case BinOp(op="add" | "sub" as op, left=left, right=right):
            head, last = _terms(left), _terms(right)
            if head is None or last is None or len(last) != 1 or last[0][0] != 1:
                return None
            return [*head, (1 if op == "add" else -1, last[0][1], last[0][2])]
    return None


def _spelled(name: str) -> str:
    """Return how a model names the column ``name``: ``af.name`` or ``af['name']``."""
    if name.isidentifier() and not keyword.iskeyword(name):
        return f"af.{name}"
    return f"af[{name!r}]"


# --- the cells, laid out as rows --------------------------------------------------


class _Decoded:
    """One row's fold, laid out cell by cell in the column contract."""

    def __init__(self, graph: StateGraph, folded: FoldCells, answer: _Answer) -> None:
        self.graph = graph
        self.folded = folded
        self.answer = answer
        self.spec = folded.spec
        self.horizon = folded.horizon or 0
        self.lists = folded.lists
        # A stream paid only to the lives that stay, or mid-period on the
        # mean of the lives at the start and those staying, shows each
        # cell's stay.
        streams = {term.stream for term in answer.terms}
        self.shows_stay = any(
            staying(part.payment.pattern)[0] is not None
            or part.payment.timing == "mid_period"
            for part in folded.parts
            if part.payment.name in streams
        )

    def _beside(self, name: str) -> object:
        """Return the policy's value of a column collected beside the fold."""
        return self.folded.beside.get_column(name)[0]

    def columns(self) -> dict[str, pl.DataType | None]:
        """Return the table's columns in order, each typed (``None``: as built)."""
        columns: dict[str, pl.DataType | None] = {
            "period": pl.Int64(),
            "state": pl.String(),
            "periods_in_state": pl.Int64(),
            "pooled": pl.Boolean(),
            "from_start": pl.Boolean(),
            "lives": pl.Float64(),
        }
        for edge in self.graph.edges:
            columns[f"rate__{edge.src}__{edge.dst}"] = pl.Float64()
        if self.shows_stay:
            columns["stay"] = pl.Float64()
        for name in self.graph.entries:
            columns[f"entry__{name}"] = None
        if self.answer.door == _CASHFLOW:
            columns["cashflow"] = pl.Float64()
        if self.answer.valued:
            for term in self.answer.terms:
                columns[f"value__{term.stream}"] = pl.Float64()
            columns["value_net"] = pl.Float64()
            columns["reserve"] = pl.Float64()
        return columns

    def _entry_dtype(self, name: str) -> pl.DataType:
        """Return the type of a value at entry, where no row holds one."""
        dtype = self.folded.beside.schema[f"entry_{name}"]
        inner = dtype.inner if isinstance(dtype, pl.List) else dtype
        return inner() if isinstance(inner, type) else inner

    def table(self) -> pl.DataFrame:
        """Return every reached cell as a row, in the contract's order and sort."""
        columns = self.columns()
        blocks: list[pl.DataFrame] = []
        if self.folded.horizon is not None:
            blocks = [self._state(state) for state in self.spec.states]
            if self.lists["lives__lane"].size:
                blocks.append(self._lane())
        blocks = [block for block in blocks if block.height]
        if not blocks:
            return pl.DataFrame(
                schema={
                    name: dtype or self._entry_dtype(name.removeprefix("entry__"))
                    for name, dtype in columns.items()
                }
            )
        # The table is eager and built here, so it is sorted and typed as a
        # DataFrame, column by column: no expression of the model's is involved.
        rank = {state: i for i, state in enumerate(self.graph.states)}
        frame = pl.concat(blocks, how="diagonal_relaxed")
        ranks = frame.get_column("state").replace_strict(rank, return_dtype=pl.Int64)
        frame = frame.with_columns(ranks.alias("_rank")).sort(
            ["period", "_rank", "periods_in_state", "from_start"], maintain_order=True
        )
        return pl.DataFrame(
            [
                (
                    frame.get_column(name)
                    if dtype is None
                    else frame.get_column(name).cast(dtype)
                )
                if name in frame.columns
                else pl.Series(
                    name,
                    [None] * frame.height,
                    dtype=dtype or self._entry_dtype(name.removeprefix("entry__")),
                )
                for name, dtype in columns.items()
            ]
        )

    # --- one state's grid, and the starting cohort's lane -------------------------

    def _pooled(self, state: str, d: NDArray[np.int64]) -> NDArray[np.bool_]:
        """Say which cells are past ``ultimate_after``: ``d >= K`` on the model's clock.

        The model's own ``K``, whether or not the fold pooled this policy:
        where no life goes past the rung within its horizon, the fold lays
        the full grid, which holds the same lives.
        """
        k = self.spec.clocks.get(state)
        return d >= k if k is not None else np.zeros(d.size, dtype=bool)

    def _reached(
        self, s: int
    ) -> tuple[NDArray[np.int64], NDArray[np.int64], NDArray[np.int64]]:
        """Return the positions, periods and periods in state of ``s``'s reached cells.

        The kernel's own rule: none before the state's first period, then
        ``d = 0 ..= t - first``, capped at a pooled rung by the layout itself.
        """
        t, d = _layout(self.folded.clocks[s], self.horizon + 1)
        first = self.folded.first[s]
        if first is None:
            none = np.zeros(0, dtype=np.int64)
            return none, none, none
        pos = np.flatnonzero((t >= first) & (d <= t - first))
        return pos, t[pos], d[pos]

    def _state(self, state: str) -> pl.DataFrame:
        """Return the reached cells of ``state``'s grid."""
        s = self.spec.states.index(state)
        pos, t, d = self._reached(s)
        lives = self.lists[f"lives__{s}"][pos]
        columns: dict[str, object] = {
            "period": t,
            "state": [state] * t.size,
            "periods_in_state": None if state not in self.spec.clocks else d,
            "pooled": self._pooled(state, d),
            "from_start": np.zeros(t.size, dtype=bool),
            "lives": lives,
        }
        columns |= self._rates(s, pos, t, lane=False)
        columns |= self._entries(state, t, d)
        self._add_answer(
            columns,
            values=self._values(s, pos, lane=False),
            cash=self._cash(s, pos, t, lives, lane=False),
            lives=lives,
        )
        return _frame(columns, t.size)

    def _lane(self) -> pl.DataFrame:
        """Return the starting cohort's cells: a life already in ``given`` at the start.

        The fold keeps it apart from the lives that enter ``given`` later,
        each period at its own periods in the state, capped at a pooled rung;
        there it shares the rung's cell with them, as its own row.
        """
        given = self.spec.given
        s = self.spec.states.index(given)
        clock = self.folded.clocks[s]
        t = np.arange(self.horizon + 1, dtype=np.int64)
        d = self.folded.seed + t
        if clock > 0:
            d = np.minimum(d, clock)
        lives = self.lists["lives__lane"]
        columns: dict[str, object] = {
            "period": t,
            "state": [given] * t.size,
            "periods_in_state": d,
            "pooled": self._pooled(given, d),
            "from_start": np.ones(t.size, dtype=bool),
            "lives": lives,
        }
        columns |= self._rates(s, t, t, lane=True)
        columns |= {
            f"entry__{name}": pl.Series([self._beside(f"seed_{name}")] * t.size)
            for name in self.spec.seed_entries
        }
        self._add_answer(
            columns,
            values=self._values(s, t, lane=True),
            cash=self._cash(s, t, t, lives, lane=True),
            lives=lives,
        )
        return _frame(columns, t.size)

    # --- what each cell read and holds ---------------------------------------------

    def _rates(
        self, s: int, at: NDArray[np.int64], t: NDArray[np.int64], *, lane: bool
    ) -> dict[str, object]:
        """Return each move out of state ``s``'s probability at the cells, by column.

        The lists the kernel was sent, read at each cell's own position: on
        the state's cells or periods, or on the starting cohort's lane by
        period. Null at the last boundary, where nothing moves.
        """
        read = t < self.horizon
        out: dict[str, object] = {}
        for e, edge in enumerate(self.spec.edges):
            if edge.src != self.spec.states[s]:
                continue
            sent = self.lists[f"edge_lane_{e}" if lane else f"edge_{e}"]
            values = np.full(t.size, np.nan)
            values[read] = sent[at[read]]
            out[f"rate__{edge.src}__{edge.dst}"] = pl.Series(values).fill_nan(None)
        if self.shows_stay:
            out["stay"] = pl.Series(self._stay(s, at, t, lane=lane)).fill_nan(None)
        return out

    def _stay(
        self, s: int, at: NDArray[np.int64], t: NDArray[np.int64], *, lane: bool
    ) -> NDArray[np.float64]:
        """Return the share of the cells' lives still in ``s`` at the period's end.

        As the fold moves the lives: one less each move's probability, in the
        product's order of its moves. NaN at the last boundary.
        """
        read = t < self.horizon
        stay = np.full(t.size, np.nan)
        stay[read] = 1.0
        for e, edge in enumerate(self.spec.edges):
            if edge.src == self.spec.states[s]:
                sent = self.lists[f"edge_lane_{e}" if lane else f"edge_{e}"]
                stay[read] = stay[read] - sent[at[read]]
        return stay

    def _cash(
        self,
        s: int,
        at: NDArray[np.int64],
        t: NDArray[np.int64],
        lives: NDArray[np.float64],
        *,
        lane: bool,
    ) -> list[NDArray[np.float64]]:
        """Return each payment's cash at a unit amount in the cells, as the fold does.

        A payment while in state ``s`` is the lives times its pattern, and a
        mid-period one the lives times the mean of 1 and the stay times its
        pattern; one on a move out of it, the lives times the move's
        probability times the pattern in the period. Nothing is paid at the
        last boundary.
        """
        read = np.flatnonzero(t < self.horizon)
        moves = {(edge.src, edge.dst): e for e, edge in enumerate(self.spec.edges)}
        out: list[NDArray[np.float64]] = []
        for p, part in enumerate(self.folded.parts):
            cash = np.zeros(t.size)
            if part.state == self.spec.states[s] and part.move is None:
                pattern = self.lists[f"pay_lane_{p}" if lane else f"pay_{p}"]
                paid = pattern[at[read]]
                if part.payment.timing == "mid_period":
                    stay = self._stay(s, at, t, lane=lane)[read]
                    paid = (0.5 * (1.0 + stay)) * paid
                cash[read] = lives[read] * paid
            elif part.state == self.spec.states[s] and part.move is not None:
                e = moves[part.move]
                sent = self.lists[f"edge_lane_{e}" if lane else f"edge_{e}"]
                pattern = self.lists[f"pay_{p}"]
                cash[read] = lives[read] * sent[at[read]] * pattern[t[read]]
            out.append(cash)
        return out

    def _values(
        self, s: int, at: NDArray[np.int64], *, lane: bool
    ) -> list[NDArray[np.float64]]:
        """Return each payment's value per life at a unit amount, in the cells."""
        where = "lane" if lane else str(s)
        return [
            self.lists[f"value__{p}__{where}"][at]
            for p in range(len(self.folded.parts))
        ]

    def _entries(
        self, state: str, t: NDArray[np.int64], d: NDArray[np.int64]
    ) -> dict[str, object]:
        """Return each value fixed on entry to ``state``, at each cell's entry.

        The period the cell's lives entered, ``t - d``: on a pooled rung
        ``t - K``, the latest entry that reaches it, as the fold reads it.
        """
        out: dict[str, object] = {}
        for name, (owner, _) in self.spec.entries.items():
            if owner != state:
                continue
            held = self._beside(f"entry_{name}")
            out[f"entry__{name}"] = (
                held.gather(t - d)
                if isinstance(held, pl.Series)
                else pl.Series([held] * t.size)
            )
        return out

    # --- the answer's own columns --------------------------------------------------

    def _add_answer(
        self,
        columns: dict[str, object],
        *,
        values: Sequence[NDArray[np.float64]],
        cash: Sequence[NDArray[np.float64]],
        lives: NDArray[np.float64],
    ) -> None:
        """Add the cash, or each stream's value, their net and the reserve, as asked."""
        if self.answer.door == _CASHFLOW:
            columns["cashflow"] = self._recombined(self._streams(cash))
            return
        if not self.answer.valued:
            return
        streams = self._streams(values)
        for term, value in zip(self.answer.terms, streams, strict=True):
            columns[f"value__{term.stream}"] = value
        net = self._recombined(streams)
        columns["value_net"] = net
        columns["reserve"] = lives * net

    def _streams(
        self, per_part: Sequence[NDArray[np.float64]]
    ) -> list[NDArray[np.float64]]:
        """Return each term's stream at its amount, summed over the stream's parts.

        A stream paid on several moves is the sum of its parts in the kernel's
        order, as its read is. Where the stream is 0.0 it pays nothing and its
        amount is not read: the term is 0.0 (section 17.2).
        """
        out: list[NDArray[np.float64]] = []
        for i, term in enumerate(self.answer.terms):
            parts = [
                values
                for values, part in zip(per_part, self.folded.parts, strict=True)
                if part.payment.name == term.stream
            ]
            unit = parts[0]
            for values in parts[1:]:
                unit = unit + values
            amount = self._beside(f"amount_{i}")
            scale = np.nan if amount is None else float(amount)  # type: ignore[arg-type]
            out.append(np.where(unit == 0.0, 0.0, scale * unit))
        return out

    def _recombined(self, terms: Sequence[NDArray[np.float64]]) -> NDArray[np.float64]:
        """Return the paid terms summed less the collected ones, as the line does."""
        signs = [term.sign for term in self.answer.terms]
        total = terms[0] if signs[0] > 0 else 0.0 - terms[0]
        for sign, term in zip(signs[1:], terms[1:], strict=True):
            total = total + term if sign > 0 else total - term
        return np.asarray(total, dtype=np.float64)


def _layout(clock: int, periods: int) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    """Return each cell's period and periods in the state, in the kernel's layout.

    Over ``periods`` periods: one cell a period with no clock (``-1``),
    ``t + 1`` at period ``t`` on the full grid (``0``), ``K + 1`` pooled at
    ``K``.
    """
    steps = np.arange(periods, dtype=np.int64)
    if clock < 0:
        return steps, np.zeros(periods, dtype=np.int64)
    if clock == 0:
        widths = steps + 1
        t = np.repeat(steps, widths)
        starts = np.repeat(np.cumsum(widths) - widths, widths)
        return t, np.arange(t.size, dtype=np.int64) - starts
    rungs = np.arange(clock + 1, dtype=np.int64)
    return np.repeat(steps, clock + 1), np.tile(rungs, periods)


def _frame(columns: Mapping[str, object], rows: int) -> pl.DataFrame:
    """Return ``columns`` as a frame of ``rows`` rows, a ``None`` column null."""
    return pl.DataFrame(
        [
            pl.Series(name, [None] * rows, dtype=pl.Int64)
            if values is None
            else (
                values.alias(name)
                if isinstance(values, pl.Series)
                else pl.Series(name, cast("Sequence[object]", values))
            )
            for name, values in columns.items()
        ]
    )


# --- the table ties out to the answer -------------------------------------------


def _tie_out(
    graph: StateGraph, grid: pl.DataFrame, folded: FoldCells, answer: _Answer
) -> None:
    """Refuse a table that does not sum to the answer it names.

    The lives in the answer's state, the cash, or the reserve held there,
    summed over each period's cells, against the column period by period; the
    value at the starting cell against the value at the start. Within
    ``_TIES`` of the gross the answer is formed from (``_gross``), which allows
    for the order the terms are added in and nothing more.

    Raises:
        RuntimeError: If the table does not tie out. The cells are folded from
            the answer's own inputs, so this is an internal fault.

    """
    if folded.horizon is None:
        return
    column = folded.beside.get_column(_ANSWER)[0]
    attrs = dict(answer.call.attrs)
    if answer.door == _VALUE0:
        start = grid.filter(
            (grid.get_column("period") == 0)
            & (grid.get_column("state") == folded.spec.given)
        )
        got = start.get_column("value_net").to_numpy().astype(np.float64)
        want = np.asarray([column], dtype=np.float64)
        scale = _gross(start, answer, per_life=True)
    else:
        quantity, state = {
            _OCCUPANCY: ("lives", attrs.get("state")),
            _CASHFLOW: ("cashflow", None),
            _HELD: ("reserve", attrs.get("state")),
        }[answer.door]
        rows = grid if state is None else grid.filter(grid.get_column("state") == state)
        periods = rows.get_column("period").to_numpy()
        values = rows.get_column(quantity).to_numpy().astype(np.float64)
        want = np.asarray(column.to_numpy(), dtype=np.float64)
        got = np.zeros(want.size)
        scale = np.zeros(want.size)
        np.add.at(got, periods, values)
        np.add.at(scale, periods, _gross(rows, answer, per_life=False))
    if got.size == want.size and bool(
        np.all(np.abs(got - want) <= _TIES * np.maximum(scale, np.abs(want)))
    ):
        return
    msg = (
        f"internal invariant violation: the cells behind {_spelled(answer.column)} "
        f"for StateGraph '{graph.name}' sum to {got.tolist()}, and the column "
        f"holds {want.tolist()}. The cells are folded from the answer's own "
        f"inputs, so the two agree to the last few bits."
    )
    raise RuntimeError(msg)


def _gross(
    rows: pl.DataFrame, answer: _Answer, *, per_life: bool
) -> NDArray[np.float64]:
    """Return each row's gross: the magnitudes the answer's sum is formed from.

    The lives, or the cash, are their own terms. A valued answer nets its
    streams, paid less collected, so a reserve near zero is a small
    difference of large values, and its rounding is relative to those
    values: each stream's value per life, in magnitude, summed, and times the
    lives for a held reserve.
    """
    if not answer.valued:
        quantity = "lives" if answer.door == _OCCUPANCY else "cashflow"
        return np.abs(rows.get_column(quantity).to_numpy().astype(np.float64))
    gross = np.zeros(rows.height)
    for term in answer.terms:
        value = rows.get_column(f"value__{term.stream}").to_numpy()
        gross = gross + np.abs(value.astype(np.float64))
    if per_life:
        return gross
    return gross * np.abs(rows.get_column("lives").to_numpy().astype(np.float64))
