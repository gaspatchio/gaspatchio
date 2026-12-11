# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Valuing a declared state graph on a projected frame: the checks and the layout.

``prepare`` checks a valuation -- the state the lives start in, the seeds of a
claim already open at valuation, the frame's projection and the columns the
product reads -- files the product under its run, and lays the valuation out
for the fold. ``fold`` is ``prepare`` with the frame's plan folded: the plan
with every column the fold writes on it, one row per policy.

The run is the product's fingerprint, the projection's schedule and a digest
of the identity of every table, curve, schedule and join the product's trees
read. So the same product read against a re-sourced table is a different
run: the fingerprint alone masks content (section 12.6). The valuation is
where the lives start, their seeds, and what the reserve is discounted at. A
call reading the product carries the run as its three attributes and the
valuation as its members, and the valuation is named from those alone
(``frame/lowering/state_graph_fold.py``), every column its fold writes under
that name. So lowering the call names the column the frame folds.
"""

from __future__ import annotations

import json
import numbers
from dataclasses import dataclass
from difflib import get_close_matches
from typing import TYPE_CHECKING, Final, TypeGuard

import numpy as np
import polars as pl

from gaspatchio._semantic.ir import (
    BinOp,
    Call,
    Col,
    EngineNative,
    Lit,
    col_refs,
    walk,
)
from gaspatchio.curves import Curve
from gaspatchio.errors import ValidationError
from gaspatchio.frame.calculations import CalculationRecord, OverwriteRecord
from gaspatchio.frame.lowering.artefacts import register_state_graph, state_graph_for
from gaspatchio.frame.lowering.cell_domain import refuse_unless_a_rate
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.ingress import NATIVE_REFS
from gaspatchio.frame.lowering.kinds import describe, kind_of, written
from gaspatchio.frame.lowering.lookup import is_a_flag_kind
from gaspatchio.frame.lowering.polars import lower_polars
from gaspatchio.frame.lowering.state_graph_fold import (
    HORIZON_COLUMN,
    bases_of,
    discount_kind,
    fold_spec,
    frequency_word,
    materialise,
    occupancy_column,
    period_years_of,
    seed_as_passed,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    FoldEdge,
    FoldPayment,
    FoldSpec,
    FoldStart,
    StateGraphProduct,
)
from gaspatchio.multistate._compile import as_recorded, compile_product
from gaspatchio.multistate.graph import _as_node
from gaspatchio.schedule import Schedule

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.base import ActuarialFrame
    from gaspatchio.frame.calculations import LogEntry
    from gaspatchio.multistate._compile import CompiledProduct
    from gaspatchio.multistate.graph import StateGraph

# The steps a discount factor stays a discount factor through. The list is
# closed on purpose. Every step on it leaves the number where it was, so a
# factor read through one is still the factor the door refuses. A step off it
# moves the number -- a scale, 1 - v, a compounding -- into something the door
# cannot tell from a rate, and a true rate read off a factor, (1 / v) ** (1 / t)
# - 1, is one it must keep answering. These five are operations of the
# vocabulary; multiplying or dividing by a literal one is read off the op-tree's
# operators, and a raw Polars spelling of any of them, or a cast to a float,
# off the engine's own account of it (_through_a_native_step).
_VALUE_PRESERVING_STEPS: Final = frozenset(
    {"round", "to_float", "fill_null", "fill_nan", "clip"}
)


@dataclass(frozen=True, slots=True)
class Prepared:
    """One valuation of one product on one frame, checked and laid out for the fold.

    ``spec`` is what the fold folds, and its ``column`` the valuation's name.
    ``run`` is ``(fingerprint, schedule, bases)``: the product's logic, the
    ``source_sha()`` of the projection it is valued on, and the digest of the
    bases its trees read. A call reading the product carries those three as
    its attributes, and the product is filed under them. ``operands`` are the
    valuation's seeds as a call carries them: ``time_in`` first, then each
    value fixed on entry to ``given``, in the order the product's payload
    writes them. They are empty for lives starting in a state with no clock.
    ``discount`` is the valuation's discount as a call carries it, after the
    seeds -- a rate's tree, or a Curve's discount factor at the projection's
    boundaries -- or ``None`` for none.
    """

    spec: FoldSpec
    run: tuple[str, str, str]
    operands: tuple[OpNode, ...]
    discount: OpNode | None
    # True when each policy's start is read off a column: the call then
    # carries the column and the starts listed as its first two operands, and
    # never a given attribute (section 17.1). ``spec`` is the first start's.
    per_policy: bool = False


@dataclass(frozen=True, slots=True)
class Folded:
    """A frame's plan with one valuation of a product folded onto every policy."""

    plan: pl.LazyFrame
    spec: FoldSpec

    @property
    def column(self) -> str:
        """Name the valuation: every column its fold writes begins with it."""
        return self.spec.column

    def occupancy(self, state: str) -> str:
        """Name the column holding the expected lives in ``state``, per period."""
        return occupancy_column(self.spec, state)


def prepare(  # noqa: PLR0913 -- the frame, the product, each member of the valuation
    af: ActuarialFrame,
    graph: StateGraph,
    *,
    given: object = None,
    starts: object = None,
    time_in: object = None,
    entry: Mapping[str, object] | None = None,
    discount: object = None,
    door: str = "occupancy",
) -> Prepared:
    """Check one valuation of ``graph`` on ``af``, file the product, lay the fold out.

    Each policy is one life starting in ``given`` -- the first state unless
    named -- at the projection's start. A life starting in a clocked state
    starts ``time_in`` periods into it with the values ``entry`` fixed when it
    entered: a claim already open at valuation.

    Args:
        af: A projected frame holding every column the product reads.
        graph: The declared product. It is read now: a line declared on it
            later does not reach this valuation.
        given: The state the lives start in, or a column naming each
            policy's start, read with ``starts``.
        starts: With a column for ``given``, the states a policy may start
            in; ``None`` with a state for ``given``.
        time_in: For a clocked ``given``, the periods each life has already
            spent there -- months on a monthly projection, quarters on a
            quarterly one: a whole-number column, one value per policy, or
            one whole number for every life.
        entry: For a clocked ``given``, each value fixed on entry to it,
            by its ``g.at_entry`` name, one value per policy.
        discount: What the reserve is discounted at. A number or a column of
            one value per policy is an annual effective rate, converted on
            the period's length: 0.04 is 4% a year. A Curve is read whole, its
            discount factor at each boundary of the projection. ``None``
            reads no discount.
        door: The door the valuation is read through, ``"occupancy"`` unless
            another is named, which a refusal names as the model wrote it.

    Returns:
        The fold's layout and the valuation's name, the run the product is
        filed under, and the seeds as a call carries them.

    Raises:
        ValidationError: If the product does not validate; ``af`` has no
            projection or lacks a column the product reads; ``given`` is not
            a state; the seeds are missing, misplaced, of the wrong shape, or
            of another kind than the value at entry each seeds; an intensity
            meets a projection period with no length in years; or the
            discount is a value per period, a rate of -1 or less or not
            finite, a discount factor read any other way than at the
            projection's boundaries, a column the frame lacks, or on a
            projection period with no length in years.
        TypeError: If the discount's value is text, a date or a duration.

    """
    compiled = compile_product(graph)
    _, schedule = _projected(graph, af)
    if starts is not None or not (given is None or isinstance(given, str)):
        return _prepare_per_policy(
            af,
            graph,
            compiled,
            schedule,
            _PerPolicy(given, starts, time_in, entry, discount, door),
        )
    start = _start(graph, given)
    months, seeds = _seeds(graph, start, time_in, entry)
    _check_columns(graph, af.schema, _trees(graph))
    _check_seed_columns(graph, af.schema, months, seeds)
    _check_seed_values(graph, start, months, seeds, LoweringContext(frame=af))
    seeds = _seeds_as_numbers(graph, seeds, LoweringContext(frame=af))
    if any(edge.kind == "intensity" for edge in graph.edges):
        _period_years(graph, schedule, discounted=discount is not None)
    rate = _discount(graph, af, schedule, discount)
    run = register_state_graph(_product(graph, compiled), schedule)
    # The product's own record of what valued it: a tree of its own reading
    # these lives back is its own, not another product's.
    graph._valued.add(run)  # noqa: SLF001 -- the declaration's own record
    spec = fold_spec(
        state_graph_for(*run),
        schedule,
        given=start,
        time_in=months,
        seed_entries=seeds,
        discount=rate,
    )
    operands = (
        () if spec.time_in is None else (spec.time_in, *spec.seed_entries.values())
    )
    return Prepared(spec=spec, run=run, operands=operands, discount=rate)


@dataclass(frozen=True, slots=True)
class _PerPolicy:
    """A valuation's members as a line passed them with a start per policy."""

    given: object
    starts: object
    time_in: object
    entry: Mapping[str, object] | None
    discount: object
    door: str


_START_KINDS: Final = (pl.String, pl.Categorical, pl.Enum)


def _prepare_per_policy(
    af: ActuarialFrame,
    graph: StateGraph,
    compiled: CompiledProduct,
    schedule: Schedule,
    passed: _PerPolicy,
) -> Prepared:
    """Check a valuation reading each policy's start off a column, and lay it out.

    Each listed start is valued by its own fold, and each policy reads its own
    start's answer. ``time_in=`` and ``entry=`` seed the policies starting in a
    clocked state; a policy starting where no clock runs takes none, and its
    values there are never read. The call carries the start column, then the
    starts as a literal sequence, then the seeds -- ``time_in`` first, then
    each value at entry a listed start fixes, by name -- and never a given
    attribute: a reader that does not read the start operand must refuse the
    file rather than value every policy from one state (section 17.1).
    """
    door = f"g.{passed.door}"
    column = _start_column(graph, passed, door)
    listed = _listed_starts(graph, passed.starts, column, door)
    ctx = LoweringContext(frame=af)
    _refuse_a_start_column_not_text(graph, af, column, ctx)
    clocked = [state for state in listed if state in graph.clocks]
    supplied = dict(passed.entry or {})
    names = sorted(
        name for name, spec in graph.entries.items() if spec.state in clocked
    )
    if not clocked:
        if passed.time_in is not None or supplied:
            what = "time_in=" if passed.time_in is not None else "entry="
            msg = (
                f"starts={list(listed)} lists no state with a clock, so {what} has "
                f"no periods in a state to seed: time_in= and entry= place a life "
                f"some periods into a clocked state, a claim already open at "
                f"valuation. List the clocked state such lives start in, or drop "
                f"{what}"
            )
            raise ValidationError(msg, parameter_name=what.removesuffix("="))
        months: OpNode | None = None
        seeds: dict[str, OpNode] = {}
    else:
        unknown = [name for name in supplied if name not in names]
        if unknown:
            known = ", ".join(f"'{name}'" for name in names) or "none"
            msg = (
                f"StateGraph '{graph.name}': entry= names {unknown}, but the values "
                f"fixed on entry to the clocked states starts= lists are {known} "
                f"(declared with g.at_entry(state, ..., name=...)). Give entry= one "
                f"value for each of those."
            )
            raise ValidationError(msg, parameter_name="entry", valid_options=names)
        missing = []
        if passed.time_in is None:
            missing.append(
                f"time_in= (the periods each life has already spent in '{clocked[0]}')"
            )
        missing += [
            f"entry={{'{name}': ...}}" for name in names if name not in supplied
        ]
        if missing:
            states = " and ".join(f"'{state}'" for state in clocked)
            has = "has a clock" if len(clocked) == 1 else "have clocks"
            msg = (
                f"starts= lists {states}, which {has}, so a policy starting there "
                f"starts some periods into the state with the values fixed when it "
                f"entered -- a claim already open at valuation. Missing: "
                f"{'; '.join(missing)}."
            )
            raise ValidationError(msg, parameter_name="time_in")
        months = _months(graph, clocked[0], passed.time_in)
        seeds = {
            name: _as_node(supplied[name], role=f"entry= '{name}'") for name in names
        }
    _check_columns(graph, af.schema, _trees(graph))
    _check_columns(graph, af.schema, [column])
    _check_seed_columns(graph, af.schema, months, seeds)
    for state in clocked:
        own = {n: t for n, t in seeds.items() if graph.entries[n].state == state}
        _check_seed_values(graph, state, months, own, ctx)
    seeds = _seeds_as_numbers(graph, seeds, ctx)
    if any(edge.kind == "intensity" for edge in graph.edges):
        _period_years(graph, schedule, discounted=passed.discount is not None)
    rate = _discount(graph, af, schedule, passed.discount)
    run = register_state_graph(_product(graph, compiled), schedule)
    graph._valued.add(run)  # noqa: SLF001 -- the declaration's own record
    first = listed[0]
    own = {n: t for n, t in seeds.items() if graph.entries[n].state == first}
    spec = fold_spec(
        state_graph_for(*run),
        schedule,
        given=first,
        time_in=months if first in graph.clocks else None,
        seed_entries=own if first in graph.clocks else {},
        discount=rate,
        start=FoldStart(column=column, starts=listed),
    )
    operands: tuple[OpNode, ...] = (
        column,
        Lit(listed),
        *(() if months is None else (months, *seeds.values())),
    )
    return Prepared(
        spec=spec, run=run, operands=operands, discount=rate, per_policy=True
    )


def _start_column(graph: StateGraph, passed: _PerPolicy, door: str) -> OpNode:
    """Return the column naming each policy's start; refuse ``starts=`` without one."""
    if passed.given is None or isinstance(passed.given, str):
        listed = passed.starts if isinstance(passed.starts, list | tuple) else None
        shown = f"starts={list(listed)!r}" if listed is not None else "starts=..."
        example = repr(listed[0]) if listed else "'healthy'"
        msg = (
            f"{door}({shown}) lists the states a policy may start in, which is read "
            f"only with given= a column of each policy's start. Pass "
            f'given=af["<column>"], or drop starts= and name one state, '
            f"given={example}."
        )
        raise ValidationError(msg, parameter_name="starts")
    column = _as_node(passed.given, role="given=")
    if passed.starts is None:
        example = ", ".join(f"'{state}'" for state in graph.states[:2])
        msg = (
            f"{door}({seed_as_passed('given=', column)}) reads each policy's start "
            f"from a column, so it needs starts= listing the states a policy may "
            f"start in -- each is valued on its own. Add starts=[...], such as "
            f"starts=[{example}]."
        )
        raise ValidationError(msg, parameter_name="starts")
    return column


def _listed_starts(
    graph: StateGraph, starts: object, column: OpNode, door: str
) -> tuple[str, ...]:
    """Return ``starts=`` as states of the product, each listed once."""
    del column, door
    if isinstance(starts, str) or not isinstance(starts, list | tuple) or not starts:
        example = ", ".join(f"'{state}'" for state in graph.states[:2])
        msg = (
            f"starts= lists the states a policy may start in, such as "
            f"starts=[{example}]; got {starts!r}."
        )
        raise ValidationError(msg, parameter_name="starts", provided_value=starts)
    listed: list[str] = []
    for state in starts:
        if not (isinstance(state, str) and state in graph.states):
            near = (
                get_close_matches(state, graph.states, n=1, cutoff=0.6)
                if isinstance(state, str)
                else []
            )
            hint = f" — did you mean '{near[0]}'?" if near else "."
            states = ", ".join(f"'{name}'" for name in graph.states)
            msg = (
                f"starts= names {state!r}, which is no state of StateGraph "
                f"'{graph.name}'{hint} Its states are {states}. Fix the spelling, "
                f"or add the state to states=[...] where the graph is created."
            )
            raise ValidationError(
                msg,
                parameter_name="starts",
                provided_value=state,
                valid_options=list(graph.states),
            )
        known = state
        if known in listed:
            msg = f"starts= lists '{known}' twice. List each state once."
            raise ValidationError(msg, parameter_name="starts", provided_value=known)
        listed.append(known)
    return tuple(listed)


def _refuse_a_start_column_not_text(
    graph: StateGraph, af: ActuarialFrame, column: OpNode, ctx: LoweringContext
) -> None:
    """Refuse a start column that does not name its states as text."""
    dtype = ctx.dtype_of_expr(lower_polars(column, ctx))
    if dtype is None or isinstance(dtype, _START_KINDS):
        return
    del af
    known = ", ".join(f"'{state}'" for state in graph.states)
    msg = (
        f"{seed_as_passed('given=', column)} holds {dtype}, but a start is named "
        f"by its state: text, or a categorical or enum of the states {known}. Map "
        f"the column to the state names before valuing the product."
    )
    raise ValidationError(msg, parameter_name="given", provided_value=str(dtype))


def fold(  # noqa: PLR0913 -- the frame, the product, each member of the valuation
    af: ActuarialFrame,
    graph: StateGraph,
    *,
    given: str | None = None,
    time_in: object = None,
    entry: Mapping[str, object] | None = None,
    discount: object = None,
) -> Folded:
    """Return ``af``'s plan with ``graph`` folded onto every policy.

    ``prepare`` with the frame's plan folded by the valuation it lays out.
    The arguments are ``prepare``'s.

    Returns:
        The plan, and the valuation it folds.

    Raises:
        ValidationError: As ``prepare``.
        TypeError: If a rate's value is text, a date, a date and time, a time
            of day or a duration: it is refused by its edge while the plan is
            built, before it could be read as a number.

    """
    prepared = prepare(
        af, graph, given=given, time_in=time_in, entry=entry, discount=discount
    )
    plan, _ = _projected(graph, af)
    return Folded(
        plan=materialise(plan, frame=af, spec=prepared.spec), spec=prepared.spec
    )


def _projected(graph: StateGraph, af: ActuarialFrame) -> tuple[pl.LazyFrame, Schedule]:
    """Return ``af``'s plan and its projection's schedule.

    Refuses a frame no projection has laid, which includes one with no data,
    and a projection that is not a ``Schedule``, whose identity names the run.
    """
    plan = af._df  # noqa: SLF001 -- the frame's plan
    schedule = getattr(af, "_projection", None)
    if plan is None or schedule is None or HORIZON_COLUMN not in af.schema:
        msg = (
            f"StateGraph '{graph.name}' is valued on a projected frame: its rates run "
            f"period by period, and each policy's periods come from the projection. "
            f"Set it with af.projection.set(...) before valuing the product."
        )
        raise ValidationError(msg)
    if not isinstance(schedule, Schedule):
        kind = type(schedule).__name__
        msg = (
            f"StateGraph '{graph.name}' names its run by the projection's schedule, "
            f"the Schedule af.projection.set(...) lays, and this frame's projection "
            f"is a {kind}, which af.projection.set(...) never lays. Set the "
            f"projection with af.projection.set(...) before valuing the product."
        )
        raise ValidationError(msg, parameter_name="af", provided_value=kind)
    return plan, schedule


def _start(graph: StateGraph, given: object) -> str:
    """Return the state the lives start in: ``given``, or the product's first state."""
    if given is None:
        return graph.states[0]
    return graph._require_state(given, parameter="given", argument=True)  # noqa: SLF001


def _seeds(
    graph: StateGraph,
    given: str,
    time_in: object,
    entry: Mapping[str, object] | None,
) -> tuple[OpNode | None, dict[str, OpNode]]:
    """Return the seeds of lives starting in ``given``.

    Refuses seeds for a state with no clock, and seeds missing or misplaced.
    """
    supplied = dict(entry or {})
    if given not in graph.clocks:
        if time_in is not None or supplied:
            passed = "time_in" if time_in is not None else "entry"
            raise ValidationError(
                _seeds_need_a_clock(graph, given, supplied), parameter_name=passed
            )
        return None, {}
    needed = [name for name, spec in graph.entries.items() if spec.state == given]
    unknown = [name for name in supplied if name not in needed]
    if unknown:
        listed = ", ".join(f"'{name}'" for name in needed) or "none"
        msg = (
            f"StateGraph '{graph.name}': entry= names {unknown}, but the values "
            f"fixed on entry to '{given}' are {listed} (declared with "
            f"g.at_entry('{given}', ..., name=...)). Give entry= one value for "
            f"each of those."
        )
        raise ValidationError(msg, parameter_name="entry", valid_options=needed)
    missing = []
    if time_in is None:
        missing.append(
            f"time_in= (the periods each life has already spent in '{given}')"
        )
    missing += [f"entry={{'{name}': ...}}" for name in needed if name not in supplied]
    if missing:
        msg = (
            f"StateGraph '{graph.name}': the lives start in '{given}', which has a "
            f"clock, so each starts some periods into the state with the values "
            f"fixed when it entered -- a claim already open at valuation. "
            f"Missing: {'; '.join(missing)}."
        )
        raise ValidationError(msg, parameter_name="time_in")
    months = _months(graph, given, time_in)
    return months, {
        name: _as_node(supplied[name], role=f"entry= '{name}'") for name in needed
    }


def _seeds_need_a_clock(
    graph: StateGraph, given: str, supplied: Mapping[str, object]
) -> str:
    """Say that seeds were passed for lives starting where no clock runs, given= first.

    The seeds place a life some periods into a clocked state: a claim open at
    valuation. Dropping them would value those claims as lives starting in
    ``given``, which is another valuation. So the move names the clocked
    state they seed as ``given=``: the state owning the values at entry
    passed, or the only clocked state.
    """
    owners = sorted(
        {graph.entries[name].state for name in supplied if name in graph.entries}
    )
    clocked = owners or list(graph.clocks)
    if len(clocked) == 1:
        move = f"pass given='{clocked[0]}' with them, the clocked state they seed"
    elif clocked:
        named = ", ".join(f"'{state}'" for state in clocked)
        move = f"pass given= the clocked state they seed, one of {named}"
    else:
        move = (
            "the product keeps no clock, so no life can start some periods into "
            "a state: give that state its clock with g.clock(...) first"
        )
    return (
        f"StateGraph '{graph.name}': the lives start in '{given}', which has no "
        f"clock, so time_in= and entry= have no periods in the state to seed: "
        f"they place a life some periods into a clocked state, a claim already "
        f"open at valuation. To value those claims, {move}."
    )


def _months(graph: StateGraph, given: str, time_in: object) -> OpNode:
    """Return ``time_in`` as a tree, a number taken as written in whole periods.

    A number starts every life that many periods into ``given``, so it must
    be whole and 0 or more; ``3.0`` is ``3``. Anything else -- a column, an
    expression, a flag, numpy's included -- is read by ``_as_node``, which
    refuses the flag. A column's values are checked when the plan runs,
    where they are first in hand
    (``state_graph_refusal.FoldRefusals.refuse_a_seed_out_of_range``, called
    from ``state_graph_fold._Fold.run``).
    """
    if isinstance(time_in, bool | np.bool_) or not isinstance(time_in, numbers.Real):
        return _as_node(time_in, role="time_in=")
    periods = float(time_in)
    if not periods.is_integer():
        msg = (
            f"StateGraph '{graph.name}': time_in={time_in} is not a whole number of "
            f"periods; pass the periods each life has spent in '{given}' as a whole "
            f"number, such as 3, or af.months_on_claim on a monthly projection."
        )
        raise ValidationError(msg, parameter_name="time_in", provided_value=time_in)
    if periods < 0:
        msg = (
            f"StateGraph '{graph.name}': time_in={time_in} is negative, and a life "
            f"cannot have spent fewer than 0 periods in '{given}'. Pass the periods "
            f"each life has already spent there, 0 or more, such as 3."
        )
        raise ValidationError(msg, parameter_name="time_in", provided_value=time_in)
    whole = int(time_in) if isinstance(time_in, numbers.Integral) else int(periods)
    return Lit(whole)


def _trees(graph: StateGraph) -> Iterator[OpNode]:
    """Yield every tree of the product: rates, values at entry, payment patterns."""
    for edge in graph.edges:
        yield edge.rate
    for spec in graph.entries.values():
        yield spec.expr
    for payment in graph.payments:
        if payment.pattern is not None:
            yield payment.pattern


def _check_columns(
    graph: StateGraph, schema: Mapping[str, object], trees: Iterable[OpNode]
) -> None:
    """Refuse a column the product reads that the frame does not hold."""
    for name in dict.fromkeys(name for tree in trees for name in col_refs(tree)):
        if name not in schema:
            msg = (
                f"StateGraph '{graph.name}' reads af.{name}, which this frame does not "
                f"have. Value the product on the frame its rates were declared on, or "
                f"add af.{name} first."
            )
            raise ValidationError(msg, parameter_name="af", provided_value=name)


def _check_seed_columns(
    graph: StateGraph,
    schema: Mapping[str, object],
    months: OpNode | None,
    seeds: Mapping[str, OpNode],
) -> None:
    """Refuse a column a seed reads that the frame does not hold, naming the seed.

    A seed is the claims' own value at valuation, read by this valuation and
    not by the product. So the move is to add the column, not to value the
    product on another frame.
    """
    passed = [
        *([("time_in", "time_in=", months)] if months is not None else []),
        *(("entry", f"entry= '{name}'", tree) for name, tree in seeds.items()),
    ]
    for parameter, role, tree in passed:
        for name in col_refs(tree):
            if name in schema:
                continue
            column = written(Col(name))
            msg = (
                f"StateGraph '{graph.name}': {role} reads {column}, which this "
                f"frame does not have. Add {column} to the frame first: it is "
                f"the claims' own value at valuation, read by this valuation and "
                f"not by the product."
            )
            raise ValidationError(msg, parameter_name=parameter, provided_value=name)


def _check_seed_values(
    graph: StateGraph,
    given: str,
    months: OpNode | None,
    seeds: Mapping[str, OpNode],
    context: LoweringContext,
) -> None:
    """Refuse a seed that is not one value per policy, or not of its value's kind.

    The periods in the state are one whole number per policy. A value at entry
    is one value per policy, of the kind its declaration holds: on the seed
    lane it stands in for the declared value.
    """
    if months is not None:
        dtype = context.dtype_of_expr(lower_polars(months, context))
        if dtype is not None and (isinstance(dtype, pl.List) or not dtype.is_integer()):
            held = (
                "a value per period" if isinstance(dtype, pl.List) else describe(dtype)
            )
            msg = (
                f"StateGraph '{graph.name}': time_in= is the periods each life "
                f"has spent in '{given}' at valuation, one whole number per policy; "
                f"it holds {held}. Build it as a whole-number column of periods "
                f"first, such as af.months_on_claim on a monthly projection, and "
                f"pass that."
            )
            raise ValidationError(
                msg, parameter_name="time_in", provided_value=str(dtype)
            )
    for name, tree in seeds.items():
        dtype = context.dtype_of_expr(lower_polars(tree, context))
        if isinstance(dtype, pl.List):
            msg = (
                f"StateGraph '{graph.name}': entry= '{name}' is the value fixed "
                f"when each life entered '{given}', one value per policy; it holds "
                f"a value per period. Pass the value as it was at entry, such as "
                f"af.age_at_claim."
            )
            raise ValidationError(msg, parameter_name="entry", provided_value=name)
        _refuse_a_seed_of_another_kind(graph, given, name, (tree, dtype), context)


def _seeds_as_numbers(
    graph: StateGraph, seeds: dict[str, OpNode], context: LoweringContext
) -> dict[str, OpNode]:
    """Return the seeds as a call writes them, a flag for a number as its 0 or 1.

    The product's record holds a value at entry that is a number as declared,
    so a key reading it is no flag there. A seed standing in for it is written
    ``seed * 1.0`` in the call, section 11.1.24's reading, and the product and
    its fingerprint are untouched. A seed for a value at entry that is a flag
    stands as passed: the record reads the key as a number.
    """

    def written(name: str, tree: OpNode) -> OpNode:
        if graph.entries[name].holds_a_flag or not is_a_flag_kind(
            context.dtype_of_expr(lower_polars(tree, context))
        ):
            return tree
        return BinOp(op="mul", left=tree, right=Lit(1.0))

    return {name: written(name, tree) for name, tree in seeds.items()}


def _refuse_a_seed_of_another_kind(
    graph: StateGraph,
    given: str,
    name: str,
    seed: tuple[OpNode, pl.DataType | None],
    context: LoweringContext,
) -> None:
    """Refuse a seed whose kind is not its value at entry's, naming ``entry=``.

    On the seed lane a rate reads the seed wherever it reads ``g.at_entry(given,
    ..., name=name)``; on the cells it reads the value as declared. So a seed
    of another kind -- a duration, text or a date for an age at claim --
    reached the rate on the lane alone, and was refused, if at all, by the
    rate: as the rate's edge, which is as declared and sends the model to the
    wrong line, or as a lookup's miss when the plan ran. It is refused here,
    by ``entry=`` as passed, before the plan is built. The move passes the
    value the declaration computes, never a conversion of the seed, which
    could be a number the declaration does not mean.
    """
    tree, dtype = seed
    declared = context.dtype_of_expr(lower_polars(graph.entries[name].expr, context))
    if dtype is None or declared is None:
        return
    kind, declared_kind = kind_of(dtype), kind_of(declared)
    if kind is None or declared_kind is None or kind == declared_kind:
        return
    msg = (
        f"StateGraph '{graph.name}': {seed_as_passed(f'entry= {name!r}', tree)} holds "
        f"{describe(dtype)}, and the value at entry '{name}' it seeds, declared "
        f"with g.at_entry('{given}', ..., name='{name}'), is {describe(declared)}. "
        f"For a claim open at valuation the seed stands in for that value, and "
        f"every rate that reads '{name}' reads the seed in its place. Pass "
        f"entry= '{name}' the value the declaration computes, as it stood when "
        f"each life entered '{given}' -- {describe(declared)}, in the "
        f"declaration's own unit -- held as a column of the frame."
    )
    raise ValidationError(msg, parameter_name="entry", provided_value=name)


def _period_years(
    graph: StateGraph, schedule: object, *, discounted: bool = False
) -> float:
    """Return a period's length in years: the step an annual force converts on.

    A projection with no length in years is refused by the move and the state
    the model declared, the first annual force in the declaration's order. A
    probability is offered as the other way out only where no discount reads
    the period's length too, since a discount would refuse it just the same.
    """
    years = period_years_of(schedule)
    if years is not None:
        return years
    word = frequency_word(getattr(schedule, "frequency", None))
    forces = [edge for edge in graph.edges if edge.kind == "intensity"]
    which = "its annual intensities"
    if forces:
        first = forces[0]
        which = (
            f"the annual intensity on the edge '{first.src}' -> '{first.dst}', "
            f"out of '{first.src}'"
        )
        others = len(forces) - 1
        if others:
            which += f", and {others} other {_intensities(others)},"
    probability = (
        ""
        if discounted
        else (
            " Declaring the exits with g.probability() instead reads each rate as "
            "the probability of moving within one period, which is a different "
            "number: a force μ over a period of h years moves 1 - exp(-μh) of the "
            "lives."
        )
    )
    msg = (
        f"StateGraph '{graph.name}' converts {which} on the length "
        f"of a period in years, and a year is no whole number of this "
        f"projection's '{word}' periods. Project on a monthly, quarterly, "
        f"semi-annual or annual frequency, or on a fixed step "
        f"(Schedule.fixed_step), where a period has a length in years."
        f"{probability}"
    )
    raise ValidationError(msg, parameter_name="intensity", provided_value=word)


def _intensities(others: int) -> str:
    """Spell the number of other annual forces a refusal counts."""
    return "intensity" if others == 1 else "intensities"


def _discount(
    graph: StateGraph, af: ActuarialFrame, schedule: Schedule, discount: object
) -> OpNode | None:
    """Return the valuation's discount as a call carries it, or ``None`` for none.

    A number or a column is one annual effective rate per policy, converted on
    the period's length as an intensity is. A Curve is taken whole: its
    discount factor at each boundary of the projection,
    ``curve.discount_factor(af.projection.t_years())``. Refused, each by name:
    any discount on an axis with no length in years; a value per period, which
    could be a spot or a forward rate; a discount factor read another way; a
    rate of -1 or less; a curve read at another projection's boundaries; a
    column the frame lacks; and a value that is not a number. A rate per
    policy's own values are checked when the plan runs. A factor is told from
    a rate by how it was made: in the tree passed, or by following a column
    back through the definitions the frame logged, each read at that column's
    own line, under any name and through the value-preserving steps named at
    ``_VALUE_PRESERVING_STEPS``, in the frame's spelling or in raw Polars. What
    the door cannot trace is read as a rate, and is the modeller's to get
    right: a factor that arrived as data, a plain float, one carried past a
    step off the list, such as ``af.df * af.scale`` or ``1 - af.df``, or a raw
    Polars expression of any other shape. A true rate derived from a factor
    reads as what it is.
    """
    if discount is None:
        return None
    if period_years_of(schedule) is None:
        word = frequency_word(getattr(schedule, "frequency", None))
        msg = (
            f"StateGraph '{graph.name}' discounts on the length of a projection "
            f"period in years: an annual effective rate i discounts a period of h "
            f"years by (1 + i) ** -h, and a Curve is read at each boundary's time "
            f"in years. A year is no whole number of this projection's '{word}' "
            f"periods. Project on a monthly, quarterly, semi-annual or annual "
            f"frequency, or on a fixed step (Schedule.fixed_step), where a period "
            f"has a length in years."
        )
        raise ValidationError(msg, parameter_name="discount", provided_value=word)
    tree = (
        _as_node(discount.discount_factor(af.projection.t_years()), role="discount=")
        if isinstance(discount, Curve)
        else _as_node(discount, role="discount=", a_list_is_per_period=True)
    )
    kind = discount_kind(tree)
    if kind == "factor" or (kind == "rate" and _reaches_a_factor(af, tree)):
        raise ValidationError(
            _a_factor_is_no_rate(graph, tree), parameter_name="discount"
        )
    _check_discount_columns(graph, af.schema, tree)
    if kind == "curve":
        _check_the_boundaries_read(graph, schedule, tree)
    else:
        _check_the_rate(graph, af, tree)
    return tree


def _reaches_a_factor(af: ActuarialFrame, tree: OpNode) -> bool:
    """Say whether ``tree`` is a Curve's factor the frame's own lines can show.

    The walk goes through what leaves the value as it stood
    (``_VALUE_PRESERVING_STEPS``) and through a column's definition live at
    that column's own line, so an alias means what it meant when it was
    written, whatever its source was defined as since. A column whose latest
    line is a write past the frame's doors, or that came back through
    ``continue_from=`` changed, has no calculation behind it to follow. A
    curve's spot rate is a rate. A walk stops at the first node that is
    neither a step nor a column, and reads it as a rate.
    """
    log = af._calculations  # noqa: SLF001 -- the frame's own log
    at = len(log)
    node = tree
    while True:
        if discount_kind(node) != "rate":
            return True
        kept = _kept_through_a_step(node)
        if kept is not None:
            node = kept
            continue
        column = _column_read(node)
        if column is None:
            return False
        found = _definition_before(log, column, at)
        if found is None:
            return False
        node, at = found


def _kept_through_a_step(node: OpNode) -> OpNode | None:
    """Return what ``node`` reads through a value-preserving step, or ``None``."""
    match node:
        case Call(name=name, args=(receiver, *_)) if name in _VALUE_PRESERVING_STEPS:
            return receiver
        case BinOp(op="mul" | "div", left=left, right=Lit(value=value)) if _is_one(
            value
        ):
            return left
        case BinOp(op="mul", left=Lit(value=value), right=right) if _is_one(value):
            return right
        case _:
            return None


def _is_one(value: object) -> bool:
    """Say whether a literal is the number one: an int or a float, not a flag."""
    return type(value) in {int, float} and value == 1


def _column_read(node: OpNode) -> str | None:
    """Return the column ``node`` is a plain read of, in either spelling."""
    if isinstance(node, Col):
        return node.name
    if not isinstance(node, EngineNative):
        return None
    account = _native_account(node)
    while not _is_a_column(account):
        account = _through_a_native_step(account)
        if account is None:
            return None
    return account["Column"]


def _native_account(node: EngineNative) -> object:
    """Return the engine's own account of a raw expression, or ``None``.

    The account and never the display, which drops a round's places. A node
    this process no longer holds the expression of, or an expression that
    will not say, is one the door cannot trace.
    """
    held = NATIVE_REFS.get(id(node))
    if held is None or held[0] is not node:
        return None
    try:
        return json.loads(held[1].meta.serialize(format="json"))
    except Exception:  # noqa: BLE001 -- an expression that will not say is not followed
        return None


def _is_a_column(account: object) -> TypeGuard[dict[str, str]]:
    """Say whether an account is a read of one column and nothing else."""
    return isinstance(account, dict) and set(account) == {"Column"}


def _through_a_native_step(account: object) -> object:  # noqa: PLR0911 -- one return per form of the closed list
    """Return what a raw expression reads through a value-preserving step, or ``None``.

    The same list as ``_VALUE_PRESERVING_STEPS``, in the shapes the engine
    writes them, and a name given to the result. Each shape is pinned by a
    test, so an engine that changes one fails there instead of passing a
    factor as a rate. Anything else answers ``None``.
    """
    match account:
        case {"Alias": [inner, _]} | {"RenameAlias": {"expr": inner}}:
            return inner
        case {"Cast": {"expr": inner, "dtype": {"Literal": "Float32" | "Float64"}}}:
            return inner
        case {"Function": {"input": [inner, *_], "function": {"Round": _}}}:
            return inner
        case {"Function": {"input": [inner, *_], "function": {"Clip": _}}}:
            return inner
        case {"Function": {"input": [inner, _], "function": "FillNull"}}:
            return inner
        case {
            "BinaryExpr": {"left": inner, "op": "Multiply" | "TrueDivide", "right": one}
        } if _is_a_native_one(one):
            return inner
        case {"BinaryExpr": {"left": one, "op": "Multiply", "right": inner}} if (
            _is_a_native_one(one)
        ):
            return inner
        case {"Ternary": {"predicate": predicate, "truthy": inner}} if (
            predicate == _fill_nan_predicate(inner)
        ):
            return inner
        case _:
            return None


def _is_a_native_one(account: object) -> bool:
    """Say whether a raw expression's operand is a literal of exactly one."""
    match account:
        case {"Literal": {"Dyn": value} | {"Scalar": value}} if (
            isinstance(value, dict) and len(value) == 1
        ):
            return _is_one(next(iter(value.values())))
        case _:
            return False


def _fill_nan_predicate(column: object) -> dict[str, object]:
    """Return the condition the engine writes ``fill_nan`` of ``column`` under."""

    def test(name: str) -> dict[str, object]:
        return {"Function": {"input": [column], "function": {"Boolean": name}}}

    return {
        "BinaryExpr": {"left": test("IsNotNan"), "op": "Or", "right": test("IsNull")}
    }


def _definition_before(
    log: list[LogEntry], column: str, at: int
) -> tuple[OpNode, int] | None:
    """Return ``column``'s definition live before position ``at``, and where to read on.

    The log before ``at``, newest first: the definition this column held at
    that line. A later position to read from is the first of the call that
    wrote the definition, so a read inside one ``with_columns`` sees every
    column as it stood before the call. ``None`` for a column no calculation
    made, or one last written past the frame's doors.
    """
    for position in range(at - 1, -1, -1):
        entry = log[position]
        if isinstance(entry, OverwriteRecord) and entry.column == column:
            return None
        if isinstance(entry, CalculationRecord) and entry.column == column:
            first = next(
                index
                for index, candidate in enumerate(log)
                if isinstance(candidate, CalculationRecord)
                and candidate.operation_id == entry.operation_id
            )
            return entry.node, first
    return None


def _check_the_boundaries_read(
    graph: StateGraph, schedule: Schedule, tree: OpNode
) -> None:
    """Refuse a curve read at another projection's boundaries, naming the move.

    Read at this projection's own they are the periods the fold discounts;
    another's are other periods, and of equal number they would be read as
    these, silently.
    """
    read = next(
        node
        for node in walk(tree)
        if isinstance(node, Call) and "schedule" in dict(node.attrs)
    )
    if dict(read.attrs)["schedule"] == schedule.source_sha():
        return
    msg = (
        f"StateGraph '{graph.name}': discount= reads a curve at the boundaries of "
        f"another projection, and the fold discounts this frame's own periods. "
        f"Pass the yield curve itself, discount=curve, and the fold reads its "
        f"discount factor at each boundary of this frame's projection."
    )
    raise ValidationError(msg, parameter_name="discount")


def _check_the_rate(graph: StateGraph, af: ActuarialFrame, tree: OpNode) -> None:
    """Refuse a rate that is -1 or less as written, or not one number per policy.

    A flag is a number to Polars, and read as a rate it is 100% a year where
    it is true. A rate per policy's own values are checked when the plan runs.
    """
    if (
        isinstance(tree, Lit)
        and isinstance(tree.value, int | float)
        and tree.value <= -1
    ):
        msg = (
            f"StateGraph '{graph.name}': {seed_as_passed('discount=', tree)} is an "
            f"annual effective rate, and a rate of -1 or less discounts a period of "
            f"h years by (1 + i) ** -h, which is not a positive number. Pass the "
            f"rate as a number above -1: 4% a year is 0.04."
        )
        raise ValidationError(msg, parameter_name="discount", provided_value=tree.value)
    context = LoweringContext(frame=af)
    dtype = context.dtype_of_expr(lower_polars(tree, context))
    if isinstance(dtype, pl.List):
        raise ValidationError(
            _a_rate_per_period(graph, tree),
            parameter_name="discount",
            provided_value=str(dtype),
        )
    if dtype == pl.Boolean:
        msg = (
            f"StateGraph '{graph.name}': {seed_as_passed('discount=', tree)} is a "
            f"yes/no flag rather than a rate, and read as a number it discounts at "
            f"100% a year where it is true. Pass the annual effective rate, such as "
            f"when(...).then(0.04).otherwise(0.03)."
        )
        raise ValidationError(msg, parameter_name="discount", provided_value=str(dtype))
    refuse_unless_a_rate(line="discount=", operand=tree, dtype=dtype)
    if dtype is None or dtype == pl.Null or dtype.is_numeric():
        return
    msg = (
        f"StateGraph '{graph.name}': {seed_as_passed('discount=', tree)} holds "
        f"{describe(dtype)}, and the discount is one annual effective rate per "
        f"policy, a number, or a Curve. Pass one number per policy, or the yield "
        f"curve itself, discount=curve."
    )
    raise ValidationError(msg, parameter_name="discount", provided_value=str(dtype))


def _check_discount_columns(
    graph: StateGraph, schema: Mapping[str, object], tree: OpNode
) -> None:
    """Refuse a column the discount reads that the frame does not hold, naming it."""
    for name in col_refs(tree):
        if name in schema:
            continue
        column = written(Col(name))
        msg = (
            f"StateGraph '{graph.name}': discount= reads {column}, which this frame "
            f"does not have. Add {column} to the frame first: it is the valuation's "
            f"own rate, read by this valuation and not by the product."
        )
        raise ValidationError(msg, parameter_name="discount", provided_value=name)


def _a_rate_per_period(graph: StateGraph, tree: OpNode) -> str:
    """Say why a rate per period is refused, and that the Curve is the move."""
    return (
        f"StateGraph '{graph.name}': {seed_as_passed('discount=', tree)} holds a value "
        f"per period, and the discount is one annual effective rate per policy, or a "
        f"Curve. A rate per period could be each period's spot rate or its forward "
        f"rate, and the two discount differently: a spot rate read as the rate over "
        f"each period overstates a 30-year factor by about 9% on a curve rising from "
        f"3% to 4.2%. Pass the yield curve itself, discount=curve, and the fold reads "
        f"its discount factor at each boundary of the projection; or pass one annual "
        f"rate per policy, such as af.valuation_rate."
    )


def _a_factor_is_no_rate(graph: StateGraph, tree: OpNode) -> str:
    """Say why a discount factor handed over as the discount is refused."""
    return (
        f"StateGraph '{graph.name}': {seed_as_passed('discount=', tree)} reads a "
        f"discount factor, curve.discount_factor(...), and the discount is an annual "
        f"effective rate per policy, or a Curve. A discount factor read as a rate "
        f"discounts by another number altogether. Pass the yield curve itself, "
        f"discount=curve, and the fold reads its discount factor at each boundary of "
        f"the projection."
    )


def _product(graph: StateGraph, compiled: CompiledProduct) -> StateGraphProduct:
    """Lay the declaration out for lowering, every member in the fingerprint's order.

    The moves by the states they leave and enter, the clocks by state and the
    values at entry by name, as the payload writes them: two declarations of
    one product, their lines in two orders, file one product, and a seeded
    valuation lays its values at entry in one order whichever was filed.
    The payments are read off the payload, which writes them by name with a
    wildcard move expanded, and each takes its pattern's tree from its
    declaration. Every tree is the one the payload writes: two declarations
    of one fingerprint hold one tree, and the fold runs what the record says.
    """
    recorded = as_recorded(graph)
    edges = tuple(
        FoldEdge(e.src, e.dst, recorded(e.rate), e.kind)
        for e in sorted(graph.edges, key=lambda edge: (edge.src, edge.dst))
    )
    patterns = {
        payment.name: None if payment.pattern is None else recorded(payment.pattern)
        for payment in graph.payments
    }
    trees: tuple[OpNode, ...] = (
        *(edge.rate for edge in edges),
        *(graph.entries[name].expr for name in sorted(graph.entries)),
        *(pattern for _, pattern in sorted(patterns.items()) if pattern is not None),
    )
    payments = tuple(
        FoldPayment(
            name=line["name"],
            while_in=line.get("while_in"),
            on=tuple((move["from"], move["to"]) for move in line.get("on", ())),
            timing=line["timing"],
            pattern=patterns[line["name"]],
        )
        for line in compiled.product["payments"]
    )
    return StateGraphProduct(
        name=graph.name,
        fingerprint=compiled.fingerprint,
        bases=bases_of(trees),
        states=graph.states,
        clocks={state: graph.clocks[state] for state in sorted(graph.clocks)},
        edges=edges,
        entries={
            name: (graph.entries[name].state, graph.entries[name].expr)
            for name in sorted(graph.entries)
        },
        trees=trees,
        payload=compiled.product,
        payments=payments,
    )
