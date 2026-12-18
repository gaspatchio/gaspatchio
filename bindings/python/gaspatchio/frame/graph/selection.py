# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Which book columns a recorded selection step reads, and what no replay can make.

A replay of an artifact applies the model's recorded selection to the book
before it projects (section 7.6): ``gspio audit run`` on any engine, and the
frame's own engine door, value exactly the policies the model valued. That is
only possible where a step decides on what the book holds. This module reads a
step's ``reads`` back through the document's nodes to the book columns they
stand for -- an arriving column, or one renamed on the way in -- and says by
name what a replay cannot do: a predicate outside the core vocabulary, and a
predicate over a column the model calculates. The exporter asks it before it
writes an executable document, and the replay asks it again before it reads a
row, so the two refuse the same steps in the same words.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from .graph_models import NodeType, Provenance

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

__all__ = [
    "SelectionRefusedError",
    "book_reads",
    "selection_no_replay_can_make",
    "stream_read",
]

# The one tier a replay applies a predicate under.
_CORE: Final[str] = "core"


class SelectionRefusedError(ValueError):
    """A recorded selection step a replay cannot apply to the book, named.

    ``step`` is the step's id; the message names its line where the document
    states one, says what stands in the way and ends with the move.
    """

    def __init__(self, step: str, message: str) -> None:
        """Hold the step's id beside the sentence."""
        super().__init__(message)
        self.step = step


def _named(step: Mapping[str, Any]) -> str:
    """Return how a refusal names one step: its id, and its line where known."""
    where = step.get("source_location")
    ident = str(step.get("id") or "a selection step")
    return f"{ident} ({where})" if isinstance(where, str) else ident


def book_reads(
    step: Mapping[str, Any], nodes: Mapping[str, Mapping[str, Any]]
) -> dict[str, str]:
    """Return, for each column the step's tree names, the book column it stands for.

    A read binds to the definition its column held when the step was taken.
    An arriving column is the book's own; a column renamed on the way in is
    the arriving column under another name, followed back through the rename
    record. Anything else -- a calculated column, a column handed over at a
    line, a hole -- is not on the book at all, and a step reading one cannot
    be applied to the book before the projection.

    Raises:
        SelectionRefusedError: Naming the step and the column it reads.

    """
    mapping: dict[str, str] = {}
    for read in step.get("reads") or ():
        node = nodes.get(str(read))
        if node is None:
            msg = (
                f"{_named(step)} reads {read!r}, which no node of this document "
                "is. Export the model again."
            )
            raise SelectionRefusedError(str(step.get("id")), msg)
        name = node.get("column")
        arrived = _arriving_column(node, nodes)
        if not isinstance(name, str) or arrived is None:
            msg = (
                f"{_named(step)} chooses rows on "
                f"{_read_named(step, str(read), nodes)}, "
                "which the model calculates rather than reads from the book. "
                "A replay applies "
                "the recorded selection to the book before it projects, so the "
                "condition must read columns the book holds. Filter on the "
                "model-point columns the value is calculated from, or keep the "
                "rows and mask the cash flows with when(...)."
            )
            raise SelectionRefusedError(str(step.get("id")), msg)
        mapping[name] = arrived
    return mapping


def _read_named(
    step: Mapping[str, Any], read: str, nodes: Mapping[str, Mapping[str, Any]]
) -> str:
    """Return how a refusal names one read, in the words the author wrote it in.

    A compiled rollforward's node id is its fingerprint, and so is a declared
    product's: neither is a word the author wrote. The step's tree names the
    state it reads from that run -- a ``rollforward.state`` call, or a call
    reading a product -- its lives, a stream's cash, a reserve held, a value
    at the start -- whose fingerprint the id abbreviates -- and a product's
    node carries the name it was declared under. So the refusal leads with
    ``'av'``, or with the lives in ``'disabled'``, or the reserve held there
    for ``'benefit'``, of StateGraph ``'ip'``, and keeps the id beside it.
    """
    kind, _, short = read.partition(":")
    if not short:
        return repr(read)
    if kind == "rollforward":
        states = _states_read(step, "rollforward.state", short)
        if not states:
            return repr(read)
        noun = "state" if len(states) == 1 else "states"
        return f"the rollforward {noun} {_listed(states)} ({read})"
    if kind == "state_graph":
        payload = (nodes.get(read) or {}).get("state_graph")
        name = payload.get("name") if isinstance(payload, dict) else None
        if not isinstance(name, str):
            return repr(read)
        said = _quantities_read(step, short)
        # A raw Polars chain on a read leaves only a column the fold wrote, which
        # says nothing the model wrote; the valuation is what holds of any of them.
        named = _joined(said) if said else "the valuation"
        return f"{named} of StateGraph {name!r} ({read})"
    return repr(read)


def _calls_read(
    step: Mapping[str, Any], short: str
) -> Iterator[tuple[str, Mapping[str, Any]]]:
    """Yield the name and attributes of each call the step's tree reads from one run.

    ``short`` is the start of the run's fingerprint, as its node id carries
    it; the calls come in the order the tree first reads them.
    """
    pending: list[object] = [step.get("expr")]
    while pending:
        part = pending.pop()
        if isinstance(part, list):
            pending.extend(reversed(part))
            continue
        if not isinstance(part, dict):
            continue
        attrs = part.get("attrs")
        if isinstance(attrs, dict):
            fingerprint = str(attrs.get("fingerprint", "")).rpartition(":")[2]
            if fingerprint.startswith(short):
                yield str(part.get("name")), attrs
        pending.extend(reversed([v for k, v in part.items() if k != "attrs"]))


def _states_read(step: Mapping[str, Any], call: str, short: str) -> list[str]:
    """Return the states the step's tree reads through ``call`` from one run.

    Each state is listed once, in the order the tree first reads it.
    """
    states: list[str] = []
    for name, attrs in _calls_read(step, short):
        state = attrs.get("state")
        if name == call and isinstance(state, str) and state not in states:
            states.append(state)
    return states


def _quantities_read(step: Mapping[str, Any], short: str) -> list[str]:
    """Return what the step's tree reads of one product, as the model wrote it.

    The lives in the states it reads, together, first; then each stream a
    line values -- its cash, a reserve held in a state, its value at the start
    -- once each, in the order the tree first reads them.
    """
    states = _states_read(step, "state_graph.occupancy", short)
    said = [f"the lives in {_listed(states)}"] if states else []
    for name, attrs in _calls_read(step, short):
        stream = stream_read(name, attrs)
        if stream is not None and stream not in said:
            said.append(stream)
    return said


def stream_read(name: str, attrs: Mapping[str, Any]) -> str | None:
    """Say which value of a stream a call reads, or None for any other call."""
    payment, state = attrs.get("payment"), attrs.get("state")
    if not isinstance(payment, str):
        return None
    if name == "state_graph.cashflow":
        return f"the cash of {payment!r}"
    if name == "state_graph.value0":
        return f"the value at the start of {payment!r}"
    if name == "state_graph.held" and isinstance(state, str):
        return f"the reserve held in {state!r} for {payment!r}"
    return None


def _joined(phrases: Sequence[str]) -> str:
    """Return ``phrases`` joined as a sentence lists them, unquoted."""
    return (
        phrases[0]
        if len(phrases) == 1
        else ", ".join(phrases[:-1]) + f" and {phrases[-1]}"
    )


def _listed(states: Sequence[str]) -> str:
    """Return ``states`` quoted and joined as a sentence lists them."""
    quoted = [repr(state) for state in states]
    return (
        quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + f" and {quoted[-1]}"
    )


def _arriving_column(
    node: Mapping[str, Any], nodes: Mapping[str, Mapping[str, Any]]
) -> str | None:
    """Return the book column a node stands for, or None where it stands for none."""
    seen: set[str] = set()
    while True:
        kind, provenance = node.get("kind"), node.get("provenance")
        if kind == NodeType.INPUT.value and provenance == Provenance.MODEL_POINTS.value:
            column = node.get("column")
            return column if isinstance(column, str) else None
        reads: Sequence[object] = node.get("reads") or ()
        if (
            kind != NodeType.COMPUTED.value
            or provenance != Provenance.RENAME.value
            or len(reads) != 1
            or str(reads[0]) in seen
        ):
            return None
        seen.add(str(reads[0]))
        upstream = nodes.get(str(reads[0]))
        if upstream is None:
            return None
        node = upstream


def selection_no_replay_can_make(
    steps: Sequence[Mapping[str, Any]], nodes: Sequence[Mapping[str, Any]]
) -> str | None:
    """Return why a replay could not apply these steps to the book, or None.

    The first step that stands in the way decides: a predicate whose tree is
    not core (an engine's own expression text, or an identifier the
    vocabulary does not list), one that reads an assumption table
    (:func:`_table_read`), or one that reads a column the book does not hold
    (:func:`book_reads`).
    """
    by_id = {str(node["id"]): node for node in nodes if "id" in node}
    for step in steps:
        tier = step.get("tier")
        if tier != _CORE:
            return (
                f"{_named(step)} chooses rows with a condition outside the core "
                f"vocabulary (tier {tier!r}): a replay of the executable "
                "artifact applies the recorded selection itself, and no engine "
                "can apply a condition the format does not define. Write the "
                "condition from the frame's columns -- af.filter(af.status == "
                '"IF") -- or with comparisons, &, |, ~, is_in and the null tests '
                "in Polars, or select the model points before the run."
            )
        read = _table_read(step)
        if read is not None:
            table, keys = read
            on = f" -- {' and '.join(map(_as_written, keys))} --" if keys else ","
            return (
                f"{_named(step)} chooses rows on a rate read from the assumption "
                f"table {table!r}: a replay of the executable artifact applies "
                "the recorded selection to the book before it projects, and the "
                "file carries a table only for the calculations that read it, so "
                "no replay can apply this condition. Filter on the model-point "
                f"columns the rate is looked up by{on} or keep the rows and mask "
                "the cash flows with when(...), or select the model points before "
                "the run."
            )
        try:
            book_reads(step, by_id)
        except SelectionRefusedError as refused:
            return str(refused)
    return None


def _table_read(step: Mapping[str, Any]) -> tuple[str, list[str]] | None:
    """Return the first assumption table the step's tree reads and its keys, or None.

    A call that reads a table -- a ``lookup``, a ``mortality.at`` -- names it
    in its ``table`` attribute; the first one the tree reads is named, beside
    the columns its operands read, in their order: the columns the rate is
    looked up by.
    """
    pending: list[object] = [step.get("expr")]
    while pending:
        part = pending.pop()
        if isinstance(part, list):
            pending.extend(reversed(part))
            continue
        if not isinstance(part, dict):
            continue
        attrs = part.get("attrs")
        if part.get("op") == "call" and isinstance(attrs, dict):
            table = attrs.get("table")
            if isinstance(table, str):
                return table, _columns_read(part.get("args"))
        pending.extend(reversed([v for k, v in part.items() if k != "attrs"]))
    return None


def _columns_read(args: object) -> list[str]:
    """Return the columns a table read is keyed on, when each key is one as written.

    A key the model calculated -- ``af.issue_age + 1`` -- is not a column the
    model points can be filtered on as it stands, and naming the column inside
    it would hide the calculation. So the move names keys only when every key
    is a plain column or a value written in place, and none when any is not.
    """
    keys = args if isinstance(args, list) else [args]
    found: list[str] = []
    for key in keys:
        if not isinstance(key, dict):
            return []
        if key.get("op") == "lit":
            continue
        name = key.get("name")
        if key.get("op") != "col" or not isinstance(name, str):
            return []
        if name not in found:
            found.append(name)
    return found


def _as_written(column: str) -> str:
    """Return a column as a model reads it whatever its name: ``af["age"]``.

    Brackets, because they always read the column: a dot does not, for a
    name the frame keeps for itself -- an accessor such as ``date``, a method
    such as ``product``, or an underscore name -- and which names those are
    is the frame's to say, not the file's.
    """
    return f"af[{column!r}]"
