# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Section 17's occupancy: the expected lives in one state, period by period.

The call names a ``state_graph`` payload in the case's compilations by its
fingerprint, the state the lives start in (``given``) and the state read
(``state``). Each policy is one life, folded forward over its own periods: a
state with no clock is one cell, and a clocked state holds one cell per count
of periods a life has spent in it. Each period, every cell's exits are
evaluated through the reader's own evaluator -- a frame column at the cell's
period, the cell's count and its values at entry put in as literals -- so a
lookup, a when_then and a clip read as they read on a column. A rate out of a
state with no clock is read where a life is: one that acts on one value is
evaluated at each period a life is in the state, so a table it looks up need
cover only those periods (section 17.1), and one that reads across periods is
evaluated on the policy's whole columns and read at the period. A value at
entry is evaluated on the policy's whole columns and read at the period the
life entered. A column holding a value per period stays one when a single
period is read, one cell long, so a null in a condition takes the list's
branch (section 11.1.28) and is refused, not read as the otherwise.

Every count is kept on its own, whatever ``ultimate_after`` says. Pooling at K
is exact only where the producer has checked that it is, so the full grid
reaches the same lives, and a pooled answer that did not would fail here.

A life already in a clocked ``given`` at valuation -- a claim open at
valuation -- starts as many periods in as the call's first operand says, with
the values at entry its other operands give, on a lane of its own: a claim
open at valuation never shares a cell with one the projection opened.

The payments are valued on this same fold, by ``state_graph_values``: the walk
keeps every period's cells and chances for its fold back. Occupancy reads none
of them, but each payment is checked here, since the product is read whole.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable

from masking import masked

from .shared import Column, DomainRefusal

Evaluate = Callable[[dict, dict], Column]

# The calls section 11.1 marks as acting on one value: the only ones a
# clocked state's trees may make. Every operator acts on one value too. On a
# grid of counts a value has no single neighbour, so an operation that reads
# another one has no meaning there and is refused rather than given one.
_ONE_VALUE_CALLS = frozenset(
    """abs cbrt ceil clip curve.discount_factor curve.spot_rate cut
    date.months_between date.offset_by date.to_period excel.days excel.edate
    excel.eomonth excel.from_excel_serial excel.pv excel.round excel.yearfrac
    exp fill_nan fill_null finance.compound finance.discount
    finance.present_value finance.to_monthly floor is_finite is_in is_infinite
    is_nan is_not_nan is_not_null is_null log log10 log1p lookup
    lookup.interpolated mortality.at
    norm_cdf not_ replace round round_sig_figs sign sqrt str.to_date to_float
    to_integer to_text""".split()
)
# The calls that write a list out after their value: the set ``is_in`` tests
# against, the two sides ``replace`` maps between, the breakpoints and labels
# ``cut`` bands by. Each is named once for every period, and the call still acts
# on one value, so long as every list is written as the clause writes it. Every
# other literal list holds a value per period. ``cut`` and ``replace`` take
# nothing but those literals on a cell; a set read from a column under ``is_in``
# is left as this reader reads it.
_NAMES_LISTS = frozenset({"cut", "is_in", "replace"})
_ONLY_NAMED_LISTS = frozenset({"cut", "replace"})
_CELL_DOMAIN = {"col", "lit", "binop", "call", "when_then", "time_in", "at_entry"}
_CELL_LEAVES = {"time_in", "at_entry"}
_KINDS = ("intensity", "probability")
# The months in one period of each calendar axis, in either spelling of the
# cadence (section 11.1.37). A week and a day have no length in years section
# 17 states.
_MONTHS = {
    "monthly": 1,
    "1M": 1,
    "quarterly": 3,
    "3M": 3,
    "semi-annual": 6,
    "6M": 6,
    "annual": 12,
    "1Y": 12,
}
# Exits that sum to 1 can leave a stay of -1e-17 by rounding alone.
_STAY_TOLERANCE = 1e-12
# The timings a payment is made at; a payment on a move is made at the end.
_TIMINGS = ("beginning_of_period", "end_of_period", "mid_period")


def occupancy_value(
    tree: dict,
    inputs: dict[str, Column],
    compilations: dict,
    evaluate: Evaluate,
) -> Column:
    """Return the expected lives in ``attrs.state`` at t = 0..T, per policy.

    ``evaluate(tree, columns)`` is the reader's own evaluator over other
    columns, under the case's tables. A policy whose projection lays no
    boundary answers an empty list.
    """
    product = _product(tree, compilations)
    _check_columns(product, tree, inputs)
    state = _read_state(tree["attrs"], product)
    boundaries = _boundaries(product["time_axis"], inputs)
    years = _period_years(product)
    start_of = starts(tree, product, inputs, evaluate, list(tree.get("args") or []))
    answer = []
    for row in range(len(boundaries.values)):
        count = boundaries.values[row]
        if type(count) is not int or count < 0:
            raise DomainRefusal("state-graph-horizon")
        # Every policy's seeds are held to its start, a policy with no
        # period among them: a valuation it cannot hold is refused, not
        # answered with no lives.
        start = start_of(row)
        if count == 0:
            answer.append([])
            continue
        policy = {
            name: Column(column.dtype, [column.values[row]])
            for name, column in inputs.items()
        }
        fold = _Fold(product, policy, count - 1, years, evaluate)
        answer.append(fold.lives(start)[state])
    return Column("list[f64]", answer)


def _product(tree: dict, compilations: dict) -> dict:
    """Return the payload the call names, refusing one this reader cannot read."""
    product = compilations.get(tree["attrs"].get("fingerprint"))
    if product is None:
        raise DomainRefusal("compilation-missing")
    states = product.get("states")
    moves = product.get("transitions")
    clocks = product.get("clocks") or {}
    entries = product.get("entries") or []
    if (
        not isinstance(states, list)
        or len(states) < 2
        or len(set(states)) != len(states)
        or not isinstance(moves, list)
        or not moves
        or not isinstance(clocks, dict)
        or not isinstance(entries, list)
        or not isinstance(product.get("time_axis"), dict)
    ):
        raise DomainRefusal("state-graph-capability")
    kinds: dict[str, str] = {}
    # Section 17 carries one entry per declared move; a second would be
    # summed with the first, a meaning the product never declared.
    declared: set[tuple[str, str]] = set()
    for move in moves:
        named = [kind for kind in _KINDS if kind in move]
        if (
            len(named) != 1
            or not _is_tree(move[named[0]])
            or move.get("from") not in states
            or move.get("to") not in states
            or move["from"] == move["to"]
            or (move["from"], move["to"]) in declared
        ):
            raise DomainRefusal("state-graph-capability")
        declared.add((move["from"], move["to"]))
        if kinds.setdefault(move["from"], named[0]) != named[0]:
            raise DomainRefusal("state-graph-mixed-exits")
    names = [entry.get("name") for entry in entries]
    if (
        any(name not in states for name in clocks)
        or any(entry.get("state") not in clocks for entry in entries)
        or any(not isinstance(entry.get("expr"), dict) for entry in entries)
        or len(set(names)) != len(names)
    ):
        raise DomainRefusal("state-graph-capability")
    owners = {entry["name"]: entry["state"] for entry in entries}
    for entry in entries:
        _refuse_cell_leaves(entry["expr"])
    for move in moves:
        rate = move[kinds[move["from"]]]
        if move["from"] in clocks:
            _check_cell_domain(rate, move["from"], owners)
        else:
            _refuse_cell_leaves(rate)
    _check_payments(product, owners)
    _check_identity(product, tree["attrs"]["fingerprint"])
    return product


def _check_identity(product: dict, fingerprint: str) -> None:
    """Refuse a payload that does not hash to the fingerprint the call files it under.

    A shape is checked first, so what is not the product at all is named as
    that. A payload that cannot be hashed has no identity to reach, and is
    refused with the one that hashes elsewhere.
    """
    try:
        recomputed = _fingerprint(product)
    except (AttributeError, KeyError, TypeError, ValueError) as unhashable:
        raise DomainRefusal("state-graph-payload-identity") from unhashable
    if recomputed != fingerprint:
        raise DomainRefusal("state-graph-payload-identity")


def _fingerprint(product: dict) -> str:
    """Return a product's identity, recomputed from its payload (section 17.1).

    Taken over the members a declaration fixes, each tree masked as section
    12.6 masks it, and each list in the order section 17 writes it -- moves by
    the states they leave and enter, values at entry and payments by name --
    whatever order the payload holds. The canonical JSON is sorted-key,
    compact and ASCII, under ``sha256:``.
    """

    def move(written: dict) -> tuple[str, str]:
        return (written["from"], written["to"])

    def rate(written: dict) -> dict:
        kind = "intensity" if "intensity" in written else "probability"
        return {
            "from": written["from"],
            "to": written["to"],
            kind: masked(written[kind]),
        }

    def payment(written: dict) -> dict:
        out = {"name": written["name"], "sign": written["sign"]}
        if "while_in" in written:
            out["while_in"] = written["while_in"]
        else:
            out["on"] = [
                {"from": src, "to": dst}
                for src, dst in sorted(move(one) for one in written["on"])
            ]
        out["timing"] = written["timing"]
        pattern = written["pattern"]
        out["pattern"] = None if pattern is None else masked(pattern)
        return out

    form = {
        "kind": "state_graph",
        "name": product["name"],
        "states": list(product["states"]),
        "intensity_basis": product["time_axis"]["intensity_basis"],
        "clocks": {
            state: {"ultimate_after": clock["ultimate_after"]}
            for state, clock in product["clocks"].items()
        },
        "transitions": [rate(one) for one in sorted(product["transitions"], key=move)],
        "entries": [
            {
                "state": entry["state"],
                "name": entry["name"],
                "expr": masked(entry["expr"]),
            }
            for entry in sorted(product["entries"], key=lambda entry: entry["name"])
        ],
        "payments": [
            payment(one)
            for one in sorted(product["payments"], key=lambda one: one["name"])
        ],
    }
    data = json.dumps(
        form, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _is_tree(value: object) -> bool:
    """Say whether ``value`` is an operation tree: an object naming its operation."""
    return isinstance(value, dict) and "op" in value


def _check_columns(product: dict, call: dict, inputs: dict[str, Column]) -> None:
    """Refuse a rate, an entry, a pattern or an operand reading a column not given."""
    trees = [
        move.get("intensity", move.get("probability"))
        for move in product["transitions"]
    ]
    trees += [entry["expr"] for entry in product.get("entries") or []]
    trees += [
        payment["pattern"]
        for payment in product.get("payments") or []
        if isinstance(payment.get("pattern"), dict)
    ]
    trees += [arg for arg in call.get("args") or [] if isinstance(arg, dict)]
    for tree in trees:
        for node in _walk(tree):
            if node.get("op") == "col" and node.get("name") not in inputs:
                raise DomainRefusal("state-graph-capability")


def _walk(tree: dict, *, values_only: bool = False):
    """Yield every node of ``tree``, the tree itself first.

    With ``values_only``, a list a call names is left out: it is the call's own
    wording rather than a value the tree reads.
    """
    yield tree
    for key in ("left", "right", "cond", "then", "otherwise"):
        if isinstance(tree.get(key), dict):
            yield from _walk(tree[key], values_only=values_only)
    for position, argument in enumerate(tree.get("args") or []):
        if not isinstance(argument, dict):
            continue
        if values_only and _is_a_named_list(tree, position, argument):
            continue
        yield from _walk(argument, values_only=values_only)


def _is_a_named_list(call: dict, position: int, argument: dict) -> bool:
    """Say whether ``argument`` is a list ``call`` names, written as its clause writes it."""
    return (
        call.get("op") == "call"
        and call.get("name") in _NAMES_LISTS
        and position > 0
        and _is_list_literal(argument)
        and _names_its_lists(call)
    )


def _is_list_literal(node: dict) -> bool:
    """Say whether ``node`` is a literal list of single values."""
    values = node.get("values")
    return (
        node.get("op") == "lit"
        and isinstance(values, list)
        and not any(isinstance(value, (dict, list)) for value in values)
    )


def _names_its_lists(call: dict) -> bool:
    """Say whether every operand after a call's value is the literal its clause writes.

    A set and whether nulls match; the old values and as many new ones, or one
    new value for them all; breakpoints that are numbers and one more label than
    breakpoints, on a side that is stated and with no breakpoint in the answer.
    """
    args = call.get("args") or []
    attrs = call.get("attrs") or {}
    if any(not isinstance(argument, dict) for argument in args):
        return False
    if call.get("name") == "is_in":
        return (
            len(args) == 2
            and _is_list_literal(args[1])
            and isinstance(attrs.get("nulls_equal"), bool)
        )
    if len(args) != 3 or not _is_list_literal(args[1]):
        return False
    if call.get("name") == "replace":
        return (
            _is_list_literal(args[2])
            and len(args[2]["values"]) == len(args[1]["values"])
        ) or (args[2].get("op") == "lit" and "value" in args[2])
    return (
        call.get("name") == "cut"
        and _is_list_literal(args[2])
        and all(type(point) in (int, float) for point in args[1]["values"])
        and all(isinstance(label, str) for label in args[2]["values"])
        and len(args[2]["values"]) == len(args[1]["values"]) + 1
        and isinstance(attrs.get("left_closed"), bool)
        and attrs.get("include_breaks") is False
    )


def _check_cell_domain(tree: dict, state: str, owners: dict[str, str]) -> None:
    """Refuse a clocked state's rate that is not a tree of one cell.

    Only operations that act on one value, columns, literals, a when_then,
    and the state's own count and values at entry. A literal list holds a value
    per period, which no cell has, unless it is a list an operation names, and a
    ``cut`` or ``replace`` reads nothing but the literals its clause writes.
    """
    for node in _walk(tree, values_only=True):
        op = node.get("op")
        if (
            op not in _CELL_DOMAIN
            or (op == "call" and node.get("name") not in _ONE_VALUE_CALLS)
            or (
                op == "call"
                and node.get("name") in _ONLY_NAMED_LISTS
                and not _names_its_lists(node)
            )
            or (op == "lit" and "values" in node)
            or (op == "time_in" and node.get("state") != state)
            or (op == "at_entry" and owners.get(node.get("name")) != state)
        ):
            raise DomainRefusal("state-graph-cell-domain")


def _refuse_cell_leaves(tree: dict) -> None:
    """Refuse a count or a value at entry in a tree read per period, with no cell."""
    if any(node.get("op") in _CELL_LEAVES for node in _walk(tree)):
        raise DomainRefusal("state-graph-cell-domain")


def _check_payments(product: dict, owners: dict[str, str]) -> None:
    """Refuse a payment this reader cannot read, or one section 17 does not write.

    Each is one stream, named once: paid ``while_in`` a declared state or
    ``on`` a non-empty list of declared moves, at one of the three timings and
    always the end on a move, with a sign of 1 or -1 and a pattern that is null
    or a tree. A pattern on a clocked state is a cell-domain tree of that
    state; anywhere else it reads no count and no value at entry.
    """
    payments = product.get("payments", [])
    if not isinstance(payments, list):
        raise DomainRefusal("state-graph-capability")
    declared = [(move["from"], move["to"]) for move in product["transitions"]]
    clocks = product.get("clocks") or {}
    names: list[object] = []
    for payment in payments:
        if not isinstance(payment, dict):
            raise DomainRefusal("state-graph-capability")
        sign, state, on = payment.get("sign"), payment.get("while_in"), payment.get("on")
        timing, pattern = payment.get("timing"), payment.get("pattern")
        if (
            not isinstance(payment.get("name"), str)
            or not payment["name"]
            or type(sign) is not int
            or sign not in (1, -1)
            or timing not in _TIMINGS
            or (pattern is not None and not _is_tree(pattern))
            or (state is None) == (on is None)
            or (state is not None and state not in product["states"])
        ):
            raise DomainRefusal("state-graph-capability")
        if on is not None and (
            not isinstance(on, list)
            or not on
            or timing != "end_of_period"
            or any(
                not isinstance(move, dict)
                or (move.get("from"), move.get("to")) not in declared
                for move in on
            )
        ):
            raise DomainRefusal("state-graph-capability")
        names.append(payment["name"])
        if pattern is None:
            continue
        if state is not None and state in clocks:
            _check_cell_domain(pattern, state, owners)
        else:
            _refuse_cell_leaves(pattern)
    if len(set(names)) != len(names):
        raise DomainRefusal("state-graph-capability")


def _acts_on_one_value(tree: dict) -> bool:
    """Say whether every node of ``tree`` acts on one value (section 11.1).

    A literal list holds a value per period, so it is read across them, unless
    it is a list an operation names.
    """
    return all(
        node.get("op") in _CELL_DOMAIN
        and (node.get("op") != "call" or node.get("name") in _ONE_VALUE_CALLS)
        and "values" not in node
        for node in _walk(tree, values_only=True)
    )


def _read_state(attrs: dict, product: dict) -> str:
    """Return the state read, a declared state."""
    state = attrs.get("state")
    if state not in product["states"]:
        raise DomainRefusal("state-graph-valuation")
    return state


def starts(
    tree: dict,
    product: dict,
    inputs: dict[str, Column],
    evaluate: Evaluate,
    operands: list[dict],
) -> Callable[[int], tuple[tuple, dict[str, tuple[object, str]]]]:
    """Return each policy's start: its cell and its values at entry, by row.

    A call with a ``given`` attribute starts every policy there, seeded by
    ``operands``. A call with none reads each policy's start off its first
    operand, a column of state names, among the starts its second operand
    lists; the seeds follow -- the periods already spent, then each value
    fixed on entry to a listed clocked state, in the order ``entries`` lists
    them -- and each policy reads only those of its own start (section 17.1,
    *A start per policy*). A policy whose start is missing or not listed, and
    one starting in a clocked state with a seed missing, is refused: it is
    never valued from another state.
    """
    attrs = tree["attrs"]
    if "given" in attrs:
        given = attrs["given"]
        # A read naming one start carries no list of starts: one carrying
        # both does not say where its lives start.
        if given not in product["states"] or any(map(_is_list_literal, operands)):
            raise DomainRefusal("state-graph-valuation")
        seeds = [evaluate(arg, inputs) for arg in operands]
        _check_seeds(product, given, seeds)
        return lambda row: _start(product, given, seeds, row)
    if len(operands) < 2 or not _is_list_literal(operands[1]):
        raise DomainRefusal("state-graph-valuation")
    listed = operands[1]["values"]
    if (
        not listed
        or len(set(listed)) != len(listed)
        or any(state not in product["states"] for state in listed)
    ):
        raise DomainRefusal("state-graph-valuation")
    column = evaluate(operands[0], inputs)
    clocks = product.get("clocks") or {}
    clocked = [state for state in listed if state in clocks]
    named = [
        (entry["name"], entry["state"])
        for entry in product.get("entries") or []
        if entry["state"] in clocked
    ]
    seeds = [evaluate(arg, inputs) for arg in operands[2:]]
    wanted = 1 + len(named) if clocked else 0
    if (
        column.listed
        or len(seeds) != wanted
        or any(seed.listed for seed in seeds)
    ):
        raise DomainRefusal("state-graph-valuation")

    def start(row: int) -> tuple[tuple, dict[str, tuple[object, str]]]:
        state = column.values[row]
        if state not in listed:
            raise DomainRefusal("state-graph-valuation")
        if state not in clocks:
            return (state, None, False), {}
        count = seeds[0].values[row]
        if type(count) is not int or count < 0:
            raise DomainRefusal("state-graph-valuation")
        values = {}
        for (name, owner), seed in zip(named, seeds[1:], strict=True):
            if owner != state:
                continue
            if seed.values[row] is None:
                raise DomainRefusal("state-graph-valuation")
            values[name] = (seed.values[row], seed.inner)
        return (state, count, True), values

    return start


def _boundaries(axis: dict, inputs: dict[str, Column]) -> Column:
    """Return the column ``time_axis.periods`` names: each policy's boundaries."""
    name = axis.get("periods")
    column = inputs.get(name) if isinstance(name, str) else None
    if column is None or column.listed:
        raise DomainRefusal("state-graph-axis-capability")
    return column


def _period_years(product: dict) -> float | None:
    """Return a period's length in the unit a force is quoted per; None for none.

    A force is read as constant through a period, so an exit at force λ out of
    a state of total force H takes (1 - exp(-H h)) λ / H of its lives, with h
    this length: a twelfth of a year for an annual force on a monthly axis,
    the step itself on a fixed step, one period for a per-period force.
    """
    if not any("intensity" in move for move in product["transitions"]):
        return None
    axis = product["time_axis"]
    basis = axis.get("intensity_basis")
    if basis == "per_period":
        return 1.0
    years = _axis_years(axis)
    if basis != "annual" or years is None:
        raise DomainRefusal("state-graph-axis-capability")
    return years


def _axis_years(axis: dict) -> float | None:
    """Return the length of one period of ``axis`` in years; None where it has none.

    A calendar month, quarter, half-year or year; a fixed step as written, in
    years or as steps a year. A week and a day have no length in years that
    section 17 states, and nor does an axis the vocabulary does not name.
    """
    frequency = axis.get("frequency")
    step_years = axis.get("step_years")
    steps_per_year = axis.get("steps_per_year")
    if isinstance(frequency, str) and frequency in _MONTHS:
        return _MONTHS[frequency] / 12
    if frequency is None and _positive(step_years) and steps_per_year is None:
        return float(step_years)
    if frequency is None and step_years is None and _whole(steps_per_year, 1):
        return 1.0 / float(steps_per_year)
    return None


def _positive(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def _whole(value: object, least: int) -> bool:
    return type(value) is int and value >= least


def _seeded(product: dict, given: str) -> list[str]:
    """Return the values at entry a life starting in ``given`` is seeded with."""
    return [
        entry["name"]
        for entry in product.get("entries") or []
        if entry["state"] == given
    ]


def _check_seeds(product: dict, given: str, seeds: list[Column]) -> None:
    """Refuse operands that are not ``given``'s seeds, one value per policy each."""
    clocked = given in (product.get("clocks") or {})
    wanted = 1 + len(_seeded(product, given)) if clocked else 0
    if len(seeds) != wanted or any(seed.listed for seed in seeds):
        raise DomainRefusal("state-graph-valuation")


def _start(
    product: dict, given: str, seeds: list[Column], row: int
) -> tuple[tuple, dict[str, tuple[object, str]]]:
    """Return the cell one policy's life starts in, and its seeded values at entry."""
    if not seeds:
        return (given, None, False), {}
    count = seeds[0].values[row]
    if type(count) is not int or count < 0:
        raise DomainRefusal("state-graph-valuation")
    values = {
        name: (seed.values[row], seed.inner)
        for name, seed in zip(_seeded(product, given), seeds[1:])
    }
    return (given, count, True), values


class _Fold:
    """One policy's life, folded over its periods on every cell it can reach."""

    def __init__(
        self,
        product: dict,
        policy: dict[str, Column],
        horizon: int,
        years: float | None,
        evaluate: Evaluate,
    ) -> None:
        self.product = product
        self.policy = policy
        self.horizon = horizon
        self.years = years
        self.evaluate = evaluate
        self.clocks = product.get("clocks") or {}
        self.entries = {entry["name"]: entry for entry in product.get("entries") or []}
        # Each state's exits in the order the fingerprint writes moves in,
        # by (from, to): the order the producer sums a state's forces in.
        self.exits: dict[str, list[tuple[str, str, dict]]] = {}
        for move in sorted(product["transitions"], key=lambda m: m["to"]):
            kind = "intensity" if "intensity" in move else "probability"
            self.exits.setdefault(move["from"], []).append(
                (move["to"], kind, move[kind])
            )
        self.whole: dict[int, Column] = {}
        # Each period's chances out of each cell the walk visits, for a value
        # folded back over the same cells; the values at entry the life
        # started with; and each tree read at one period, once.
        self.made: dict[tuple[int, tuple], list[tuple[str, float]]] = {}
        self.seeded: dict = {}
        self.read: dict[tuple[int, int], float] = {}

    def walk(self, start: tuple) -> list[dict[tuple, float]]:
        """Return the lives on each cell at t = 0..T, from one life at ``start``.

        Each period's chances out of each cell are kept (``made``), so a value
        folded back reads the very chances the lives moved by.
        """
        cell, self.seeded = start
        cells = {cell: 1.0}
        walked = [cells]
        for t in range(self.horizon):
            moved: dict[tuple, float] = {}
            for (state, d, lane), mass in cells.items():
                chances = self.chances(state, d, lane, t, self.seeded)
                self.made[t, (state, d, lane)] = chances
                stay = 1.0
                for target, chance in chances:
                    stay -= chance
                    entered = self.entered(target)
                    moved[entered] = moved.get(entered, 0.0) + mass * chance
                if stay < -_STAY_TOLERANCE:
                    raise DomainRefusal("state-graph-rate-domain")
                kept = self.kept((state, d, lane))
                moved[kept] = moved.get(kept, 0.0) + mass * stay
            cells = moved
            walked.append(cells)
        return walked

    def lives(self, start: tuple) -> dict[str, list[float]]:
        """Return each state's expected lives at t = 0..T.

        A state's cells are added left to right from +0.0. ``sum`` of floats is
        compensated on CPython 3.12 and later and is not on 3.11, so the same
        reader would answer differently by interpreter.
        """
        walked = self.walk(start)
        return {
            state: [_lives_in(cells, state) for cells in walked]
            for state in self.product["states"]
        }

    def entered(self, target: str) -> tuple:
        """Return the cell a life moving into ``target`` enters: count 0 if clocked."""
        return (target, 0 if target in self.clocks else None, False)

    def kept(self, cell: tuple) -> tuple:
        """Return the cell a life staying in ``cell`` is in a period later."""
        state, d, lane = cell
        return (state, None if d is None else d + 1, lane)

    def chances(
        self, state: str, d: int | None, lane: bool, t: int, seeded: dict
    ) -> list[tuple[str, float]]:
        """Return each exit's chance of being made in period ``t`` from one cell."""
        exits = self.exits.get(state, [])
        rates = [
            (target, self.rate(tree, state, d, lane, t, seeded))
            for target, _, tree in exits
        ]
        if exits and exits[0][1] == "intensity":
            total = rates[0][1]
            for _, force in rates[1:]:
                total = total + force
            rates = [
                (
                    target,
                    force
                    if total == 0.0
                    else (1.0 - math.exp(-self.years * total)) / total * force,
                )
                for target, force in rates
            ]
        for _, chance in rates:
            if not 0.0 <= chance <= 1.0:
                raise DomainRefusal("state-graph-rate-domain")
        return rates

    def rate(
        self, tree: dict, state: str, d: int | None, lane: bool, t: int, seeded: dict
    ) -> float:
        """Return one exit's rate, or a pattern, at one cell in period ``t``.

        Out of a state with no clock a tree reads no count: one that acts on one
        value is evaluated at period ``t`` alone, so a table it looks up is read
        only where a life is (section 17.1); one that reads across periods is
        evaluated on the policy's whole columns and read at ``t``.
        """
        if d is None:
            if not _acts_on_one_value(tree):
                return _number(self.at(self.on_policy(tree), t))
            key = (id(tree), t)
            if key not in self.read:
                self.read[key] = self.at_one_period(tree, tree, t)
            return self.read[key]
        values = (
            seeded
            if lane
            else {
                name: (
                    self.at(self.on_policy(entry["expr"]), t - d),
                    self.inner(entry["expr"]),
                )
                for name, entry in self.entries.items()
                if entry["state"] == state
            }
        )
        return self.at_one_period(_with_cell_values(tree, d, values), tree, t)

    def at_one_period(self, tree: dict, written: dict, t: int) -> float:
        """Return ``tree`` as a number at period ``t``, on the columns ``written`` reads.

        The answer holds one cell if the tree read a column holding a value
        per period, and a null one if a condition selected nothing.
        """
        answer = self.evaluate(tree, self.period(written, t))
        value = answer.values[0]
        if answer.listed and value is not None:
            value = value[0]
        return _number(value)

    def on_policy(self, tree: dict) -> Column:
        """Return ``tree`` evaluated on the policy's whole columns, once."""
        key = id(tree)
        if key not in self.whole:
            self.whole[key] = self.evaluate(tree, self.policy)
        return self.whole[key]

    def inner(self, tree: dict) -> str:
        return self.on_policy(tree).inner

    def at(self, column: Column, t: int) -> object:
        """Return a one-row column's value at period ``t``."""
        value = column.values[0]
        if not column.listed:
            return value
        if value is None:
            raise DomainRefusal("state-graph-rate-domain")
        if len(value) != self.horizon + 1:
            raise DomainRefusal("state-graph-period-count")
        return value[t]

    def period(self, tree: dict, t: int) -> dict[str, Column]:
        """Return the policy's columns ``tree`` reads, each at period ``t``.

        A column holding a value per period stays one, a list of one cell, so
        every operation reads it under the null policy of its shape (section
        11.1.27). The horizon's own column stands among them, so a tree reading
        no column still has a policy to evaluate on.
        """
        read = {node["name"] for node in _walk(tree) if node.get("op") == "col"}
        name = self.product["time_axis"]["periods"]
        found = {name: self.policy[name]}
        for column_name in read:
            column = self.policy[column_name]
            found[column_name] = (
                Column(column.dtype, [[self.at(column, t)]])
                if column.listed
                else column
            )
        return found


def _lives_in(cells: dict[tuple, float], state: str) -> float:
    """Return the lives on ``state``'s cells: a left fold, in the walk's order."""
    total = 0.0
    for (held_in, _, _), mass in cells.items():
        if held_in == state:
            total += mass
    return total


def _with_cell_values(tree: object, d: int, values: dict) -> object:
    """Return ``tree`` with the cell's count and values at entry as literals."""
    if isinstance(tree, list):
        return [_with_cell_values(item, d, values) for item in tree]
    if not isinstance(tree, dict):
        return tree
    if tree.get("op") == "time_in":
        return {"op": "lit", "value": d}
    if tree.get("op") == "at_entry":
        value, inner = values[tree["name"]]
        if inner == "date" and value is not None:
            return {"op": "lit", "date": value}
        return {"op": "lit", "value": value}
    return {key: _with_cell_values(item, d, values) for key, item in tree.items()}


def _number(value: object) -> float:
    """Return a rate as the double it is; a flag reads as its 0 or 1."""
    if value is None or isinstance(value, str):
        raise DomainRefusal("state-graph-rate-domain")
    return float(value)
