# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What the state-graph fold refuses, said in the model's words.

The fold (``state_graph_fold.py``) lays a valuation's plan out; this module
says what that plan refuses. A seed no life can start from, and a per-period
column built for another projection, are refused before a slice folds. A
refusal raised while a slice folds is said of what raised it: each rate's and
pattern's inputs are evaluated alone until one is refused, which names the
rate's edge or the pattern's stream and where it was read -- the state's cells,
the seed lane, or past a pooled rung -- and the slice is halved down to one
cohort it refuses, whose values are said as the model names them, to filter the
frame on. The kernel holds a rate to [0, 1] and a pattern to nothing, so a
pattern that is not a finite number where a life is paid it is refused on the
fold's answer, by the stream and the period it first shows in.

The fold hands each valuation's refusals one record of what it laid out
(:class:`FoldRefusals`), and this module reads nothing of the fold's but
that record: the fold imports this module, and never the other way round.
"""

from __future__ import annotations

import keyword
import math
import re
import traceback
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

import polars as pl

from gaspatchio._dtypes import I64_MAX
from gaspatchio._semantic.ir import Call, TimeIn, walk
from gaspatchio.frame.lowering.lookup import TABLE_READS
from gaspatchio.frame.lowering.state_graph_spec import (
    COHORT_POLICIES,
    KernelPayment,
    kernel_payments,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.lowering.state_graph_spec import FoldEdge, FoldSpec

# What Polars 1.42 wraps a refusal raised in an expression in: the plugin's
# opening, and each heading it appends the failing expression under. A slice is
# folded eagerly, so no query plan is appended after them.
_PLUGIN_PREFIX: Final = "the plugin failed with message: "
_POLARS_CONTEXT: Final = (
    "This error occurred in the following expression:",
    "Error originated in expression:",
)
# What the kernel opens a refusal of the plan's own making with: inputs its
# contract excludes, which no model can cause. A model's refusal has no prefix.
_FAULT: Final = "multistate_clock: "
# A lookup that missed, and the keys it sampled, as its refusal says them
# (core/src/assumptions/miss_message.rs). Read in any case: the wording's
# capitals are the extension's, and a capital that moves must not lose the keys.
_LOOKUP_MISS: Final = re.compile(
    r"Lookup on table '(?P<table>.+?)' has missing keys", re.IGNORECASE
)
_MISSED_KEYS: Final = re.compile(
    r"Missed keys \((?P<first>first \d+ distinct)\):(?P<keys>.*?)\. The engine",
    re.IGNORECASE,
)
# What a plugin's refusal says when it cannot name the row it refused
# (core/src/polars_functions/slices.rs); the fold names the policies instead.
_NO_FRAME_ROW: Final = (
    "No frame row is named: the engine hands this calculation a batch of rows "
    "at a time, and a row counted within a batch is not the frame's."
)
# A number in a refusal's first line: a period, a count, a value refused. A
# digit inside a name -- the table 'q1', the state 'year_2' -- is part of the
# name, not a number the refusal quotes, so two refusals naming two such names
# are two kinds.
_NUMBER: Final = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e[-+]?\d+)?(?!\w)")
# The groups a rate is read in past a pooled rung, only to check the pool.
_PAST: Final = frozenset({"past", "past_lane"})
# The move for a lookup's keys that miss, where the keys it sampled are its
# own values, and where they are not: none sampled, or a per-period key's.
_MISS_MOVE: Final = (
    "A lookup's keys must each be in the table: extend the table to the keys "
    "above, or correct the values the key is read from."
)
_MISS_MOVE_UNSHOWN: Final = (
    "A lookup's keys must each be in the table: extend the table to every value "
    "its keys take in the periods the fold reads, or correct the values the keys "
    "are read from."
)
# What a refusal that already names a rate, a value at entry or a pattern opens with.
_NAMED: Final = ("the rate on '", "the value at entry '", "the pattern of '")

# Where a rate's or a pattern's input is read: its state's cells or periods, the
# seed lane, or past a pooled rung, on the cells or on the lane.
type Group = Literal["grid", "lane", "past", "past_lane"]


@dataclass(frozen=True, slots=True)
class Seed:
    """One seed the fold stages, named as the model passed it.

    ``column`` is the staged column; ``written`` is how a refusal names it,
    ``time_in=af.months_on_claim`` or ``entry= 'age_at_claim' (af.age_at_claim)``;
    ``entry`` names the value at entry it seeds, and is ``None`` for the
    periods a life has already spent in its state.
    """

    column: str
    written: str
    entry: str | None

    @property
    def periods(self) -> bool:
        """Return whether the seed counts the periods a life has spent in its state."""
        return self.entry is None


@dataclass(frozen=True, slots=True, eq=False)
class _Culprit:
    """The kernel's input a refused slice traces to, refused again on its own.

    ``source`` is the move whose rate the input is, or the payment whose pattern
    it is; ``group`` where it is read, and ``error`` the refusal it raises alone.
    """

    source: FoldEdge | KernelPayment
    group: Group
    expr: pl.Expr
    error: pl.exceptions.PolarsError


@dataclass(frozen=True, slots=True, eq=False)
class FoldRefusals:
    """What one valuation's fold refuses, and the record it says it from.

    ``spec`` is the valuation as the fold lays it out, its edges in the
    fingerprint's order. ``keys`` are the columns the cohorts are grouped
    on, and ``per_period_keys`` those of them a rate or a pattern reads period
    by period; ``read_by_patterns_alone`` names, for each of those no rate or
    value at entry reads so, the pattern that does. ``inputs`` returns each of
    the kernel's inputs over a horizon, in its order, each with the move or the
    payment it is read for (``_Args.inputs`` in the fold). ``grid_months``
    names, per clocked state, the index list of its cells' periods in the
    state, and ``lane_months`` is each period's count on the seed lane before
    any pooled rung caps it. ``seeds`` are the seeds the fold stages, as passed.
    ``read_on_cells`` are the per-period keys a tree on a clocked state's grid
    reads, where a reduction such as a list's mean is refused.
    """

    spec: FoldSpec
    keys: tuple[str, ...]
    per_period_keys: frozenset[str]
    read_by_patterns_alone: Mapping[str, str]
    inputs: Callable[
        [int | None], tuple[tuple[FoldEdge | KernelPayment, Group, pl.Expr], ...]
    ]
    grid_months: Mapping[str, str]
    lane_months: pl.Expr
    seeds: tuple[Seed, ...]
    read_on_cells: frozenset[str] = frozenset()
    # How the line passed each policy's start, ``given=af["start"]``, when it
    # reads the start off a column (``None`` otherwise).
    start_written: str | None = None

    @property
    def name(self) -> str:
        """Return the product's name, as every refusal opens with it."""
        return self.spec.name

    def own_start(
        self, cohorts: pl.DataFrame, column: str
    ) -> tuple[pl.DataFrame, pl.DataFrame]:
        """Return the cohorts starting in this fold's state, and the rest.

        A fold of one listed start values the policies starting there; every
        other policy is valued by the fold of its own start. So a policy with
        no start, one naming no state of the product, or one starting in a
        state the line does not list, would be valued by no fold: each is
        refused with how many policies it holds. So is a policy starting in a
        clocked state with no seed: it has no periods in the state, or no value
        fixed on entry, to start from. A policy starting in a state with no
        clock is not read for seeds, which it does not take.
        """
        start = self.spec.start
        if start is None:
            return cohorts, cohorts.clear()
        counts = (
            cohorts.group_by(column, maintain_order=True)
            .agg(pl.col(COHORT_POLICIES).sum())
            .rows()
        )
        listed = ", ".join(f"'{state}'" for state in start.starts)
        missing = sum(int(n) for value, n in counts if value is None)
        if missing:
            msg = (
                f"{_policies(missing)} no start in {self.start_written}: every "
                f"policy starts in one of starts=[{listed}]. Fill the column, or "
                f"filter those policies out first.\n{self._located([(None, None)])}"
            )
            raise pl.exceptions.ComputeError(msg)
        unknown = [(v, int(n)) for v, n in counts if v not in self.spec.states]
        if unknown:
            value, n = unknown[0]
            near = get_close_matches(value, self.spec.states, n=1, cutoff=0.6)
            hint = f" — did you mean '{near[0]}'?" if near else "."
            known = ", ".join(f"'{state}'" for state in self.spec.states)
            msg = (
                f"{_policies(n, verb=('start', 'starts'))} in '{value}', which is "
                f"no state of StateGraph '{self.name}'{hint} Its states are "
                f"{known}. Fix the spelling, or add the state to states=[...] "
                f"where the graph is created."
            )
            raise pl.exceptions.ComputeError(msg)
        held = dict(counts)
        unlisted = [
            (state, int(held[state]))
            for state in self.spec.states
            if state in held and state not in start.starts
        ]
        if len(unlisted) == 1:
            state, n = unlisted[0]
            msg = (
                f"starts=[{listed}] does not list '{state}', which "
                f"{_policies(n, verb=('start', 'starts'))} in: list it in starts=, "
                f"or correct the book.\n{self._located([(state, None)])}"
            )
            raise pl.exceptions.ComputeError(msg)
        if unlisted:
            named = [f"'{state}' ({_policies(n, verb=None)})" for state, n in unlisted]
            msg = (
                f"starts=[{listed}] does not list {', '.join(named[:-1])} or "
                f"{named[-1]}: list them in starts=, or correct the book.\n"
                f"{self._located([(state, None) for state, _ in unlisted])}"
            )
            raise pl.exceptions.ComputeError(msg)
        given = self.spec.given
        mine = cohorts.filter(pl.col(column) == given)
        for seed in self.seeds:
            if seed.column not in mine.columns:
                continue
            n = int(mine.filter(pl.col(seed.column).is_null())[COHORT_POLICIES].sum())
            if not n:
                continue
            what = (
                f"time_in= (the periods already spent in '{given}')"
                if seed.periods
                else f"entry= '{seed.entry}' (fixed on entry to '{given}')"
            )
            msg = (
                f"{_policies(n, verb=None)} starting in '{given}' "
                f"{'have' if n > 1 else 'has'} no {what}: a policy starting in a "
                f"clocked state needs one. Fill the column for those policies.\n"
                f"{self._located([(given, seed.column)])}"
            )
            raise pl.exceptions.ComputeError(msg)
        return mine, cohorts.filter(pl.col(column) != given)

    def refuse_a_seed_out_of_range(self, rows: pl.DataFrame, count: int | None) -> None:
        """Refuse a seed no life can start from, naming it as the model passed it.

        A claim open at valuation starts some periods into its state, with
        the values fixed when it entered. A seed a rate or a pattern reads
        must be there for every policy. The periods in the state must be 0 or
        more, and leave room to count on through the policy's boundaries
        without passing the largest whole number the fold holds. An "unknown"
        sentinel such as 2**63 - 1 would otherwise wrap, and fold a select
        rate as an ultimate one. Checked here, where a column's values are
        first in hand, before the slice is folded.
        """
        given = self.spec.given
        for seed in self.seeds:
            if seed.column not in rows.columns:
                continue
            values = rows.get_column(seed.column)
            if values.null_count():
                meaning = (
                    f"It is each life's count of periods in '{given}' at "
                    f"valuation, one whole number per policy."
                    if seed.periods
                    else f"It is the value fixed when each life entered "
                    f"'{given}', and a rate or a pattern reads it."
                )
                msg = (
                    f"StateGraph '{self.name}': {seed.written} is missing for one "
                    f"or more policies. {meaning} Supply it for every policy."
                )
                raise pl.exceptions.ComputeError(msg)
            if not seed.periods:
                continue
            lowest, highest = values.min(), values.max()
            if isinstance(lowest, int) and lowest < 0:
                msg = (
                    f"StateGraph '{self.name}': {seed.written} is {lowest} for one "
                    f"or more policies, and a life cannot have spent fewer than 0 "
                    f"periods in '{given}'. Count the periods each life has spent "
                    f"there, 0 or more."
                )
                raise pl.exceptions.ComputeError(msg)
            if (
                count is not None
                and isinstance(highest, int)
                and highest > I64_MAX - count
            ):
                msg = (
                    f"StateGraph '{self.name}': {seed.written} is {highest} for "
                    f"one or more policies, too large to count on from: the fold "
                    f"counts the periods in '{given}' on from it through the "
                    f"policy's {count} boundaries, past the largest whole number "
                    f"it holds. A value standing for 'unknown' is not a count of "
                    f"periods; supply each life's periods in the state."
                )
                raise pl.exceptions.ComputeError(msg)

    def refuse_another_length(
        self, rows: pl.DataFrame, count: int, kernel: pl.Expr
    ) -> None:
        """Refuse a per-period column that does not hold one value per boundary.

        The fold reads a per-period column at each period it runs, the first
        ``count - 1`` of the ``count`` boundaries its projection lays. One of
        another length was built for another projection -- before
        ``projection.set`` laid the frame out again, or read in with the
        data -- and read by position it would put one projection's values in
        another's periods. The frame refuses such a list beside its own
        per-period columns, and so does the fold. A missing list is left to
        the refusal of a missing value, which names the edge that reads it,
        and a column only an unread rate reads is not held to it. A list a
        rate reduces to one value per policy -- its mean, its total -- is read
        whole, and is not held to the count either, so a list that is not a
        value per period is sent there: to the one value the basis takes from
        it, which the modeller chooses. A column only a pattern reads is said
        of that pattern.
        """
        read = set(kernel.meta.root_names())
        for key in (key for key in self.keys if key in self.per_period_keys & read):
            lengths = rows.get_column(key).list.len().drop_nulls()
            other = lengths.filter(lengths != count)
            if other.is_empty():
                continue
            column = _spelled(key)
            pattern = self.read_by_patterns_alone.get(key)
            reader, within = (
                ("a rate", "the rate") if pattern is None else (pattern, "the pattern")
            )
            advice = _what_to_write_for_a_list(
                column, reader, within, on_cells=key in self.read_on_cells
            )
            msg = (
                f"StateGraph '{self.name}': {column} holds {other[0]} values for "
                f"a policy whose projection lays {count} boundaries. "
                f"{reader[0].upper()}{reader[1:]} reads "
                f"a per-period column period by period, one value per boundary, so "
                f"a list of another length would put one projection's values in "
                f"another's periods: it was built for another projection -- before "
                f"af.projection.set(...) laid the frame out again, or read in with "
                f"the data -- or it is not a value per period at all. If it was "
                f"built for another projection, build {column} again after "
                f"af.projection.set(...), or project a fresh frame and build it "
                f"there. {advice}"
            )
            raise pl.exceptions.ShapeError(msg)

    def refuse_a_pattern_not_finite(self, folded: pl.DataFrame) -> None:
        """Refuse a pattern that is NaN or infinite where a life is paid it.

        The kernel holds a rate to [0, 1] and a pattern to nothing, and it reads
        a pattern at the cells a life can reach alone, so a value that is not
        finite in its answer came from a value read there: a ratio's 0/0, say.
        NaN or infinity where no life can be never reaches the answer, and is
        not refused.

        Each payment's value at the start is the one number looked at, so the
        check costs a float per cohort. It holds the rest of the answer as well.
        The backward fold only adds and multiplies, and a value that is not
        finite stays so through both, by 0 too: 0 x NaN and 0 x infinity are
        NaN. Every cell it writes reads into the one before it on a path back
        to the starting cell, whatever the probability on the path or the lives
        in the cell. So no cash or reserve is left NaN or infinite under a
        finite value at the start.

        The cash of the refused payment says which period. Where no period's
        cash shows it, the pattern is finite and the total passed what a double
        holds, which is said so. A discount reaches here only compounded: one
        that is not a finite number was refused as the discount before the
        fold ran, so a finite one has carried the total there.
        """
        answer = pl.col(self.spec.column).struct
        parts = kernel_payments(self.spec)
        if not parts:
            return
        finite = folded.select(
            answer.field(f"v0_{k}").is_finite().all().alias(f"{k}")
            for k in range(len(parts))
        ).row(0)
        k = next((k for k, held in enumerate(finite) if not held), None)
        if k is None:
            return
        cohort = folded.filter(~answer.field(f"v0_{k}").is_finite()).head(1)
        start = cohort.select(answer.field(f"v0_{k}")).item()
        cash = cohort.select(answer.field(f"cf_{k}")).item().to_list()
        period = next(
            (t for t, paid in enumerate(cash) if not math.isfinite(paid)), None
        )
        pattern = pattern_line(parts[k])
        discounted, or_the_discount = (
            ("", "")
            if self.spec.discount is None
            else (", discounted,", " or the discount")
        )
        if period is None:
            first = (
                f"{pattern}: the value at the start comes to {_not_finite(start)}, "
                f"though no period's cash does: what it pays{discounted} adds up "
                f"past the largest number the fold holds."
            )
            move = (
                f"Correct the scale of the pattern{or_the_discount} where it is "
                f"computed."
            )
        else:
            first = (
                f"{pattern} at t={period} is not a finite number: the cash it "
                f"comes to in that period is {_not_finite(cash[period])}."
            )
            move = (
                "A pattern is a finite number in every period a life can be paid "
                "it. A ratio of two columns gives NaN at 0/0 and infinity at x/0: "
                "correct the value where it is computed."
            )
        msg = f"StateGraph '{self.name}': {first}\n{move}\n{self._held_by(cohort)}"
        raise pl.exceptions.ComputeError(msg)

    def of_the_index_lists(
        self, error: pl.exceptions.PolarsError
    ) -> pl.exceptions.PolarsError:
        """Return a refusal of the index lists a slice is laid out with.

        The index lists are the fold's own, which no model can refuse; if
        they are, the refusal is said of the product alone, without the
        expression Polars wraps it in.
        """
        return type(error)(f"StateGraph '{self.name}': {_own_words(str(error))}")

    def of_a_slice(
        self,
        laid: pl.DataFrame,
        kernel: pl.Expr,
        reading: int | None,
        error: pl.exceptions.PolarsError,
    ) -> pl.exceptions.PolarsError:
        """Return a slice's refusal, said of the rate or pattern and its policies.

        Each rate's and pattern's inputs are evaluated alone, in the kernel's
        order, and the first refused names its rate or pattern and where it was
        read; its own refusal is the one said, whichever input the engine
        happened to report. When none is refused alone, the kernel refused, and
        its sentence already names the rate or the pattern. The slice is then
        halved until one cohort is left that the refused expression still
        refuses the way it is said to (``_one_refused``), and its values are
        said as the model names them, to filter the frame on. A fault in the
        plan the kernel reports is no policy's, and passes as the kernel said it.
        """
        own = _own_words(str(error))
        if own.startswith(_FAULT):
            return type(error)(own)
        culprit = self._culprit(laid, reading)
        if culprit is not None:
            error = culprit.error
            own = _own_words(str(error))
        refused = kernel if culprit is None else culprit.expr
        cohort = _one_refused(laid, refused, _kind(error))
        return type(error)(self._said(own, culprit, cohort))

    def _culprit(self, laid: pl.DataFrame, reading: int | None) -> _Culprit | None:
        """Return the first of the kernel's inputs refused on its own, or ``None``."""
        for source, group, expr in self.inputs(reading):
            refused = _refused_by(laid, expr)
            if refused is not None:
                return _Culprit(source, group, expr, refused)
        return None

    def _said(
        self, own: str, culprit: _Culprit | None, cohort: pl.DataFrame | None
    ) -> str:
        """Write the refusal: the rate, its own words, the moves and the policies.

        The first line adds only the product, the rate and where it was read
        to the refusal's own first line, so it holds nothing that varies with
        the batch the engine handed the fold; the policies are on the last.
        Where they are named, a plugin's sentence that no row can be named is
        dropped.
        """
        first, _, rest = own.partition("\n")
        if cohort is not None:
            rest = "\n".join(
                line
                for line in rest.replace(_NO_FRAME_ROW, "").splitlines()
                if line.strip()
            )
        named = "" if culprit is None else f"{self._rate(culprit, first)}: "
        lines = [f"StateGraph '{self.name}': {named}{_stopped(first)}"]
        missed = _LOOKUP_MISS.match(first)
        if culprit is not None and missed is not None:
            counts = self._counts_read(culprit, cohort)
            lines.extend(
                self._missed(missed.group("table"), rest, culprit, first, counts)
            )
        elif rest:
            lines.append(rest)
        lines.extend(self._moves(first, culprit))
        if cohort is not None:
            lines.append(self._held_by(cohort))
        return "\n".join(lines)

    def _blamed(self, edge: FoldEdge, first: str) -> FoldEdge | None:
        """Return the move whose rate raised the refusal; ``None`` if several may have.

        A force's input is the probability the fold converts it to, which
        reads every force out of its state, so a refusal raised in it may be a
        sibling's. A lookup that missed names its table, and the one force
        that reads it is blamed; anything else is said of the forces together.
        """
        forces = [
            force
            for force in self.spec.edges
            if force.src == edge.src and force.kind == "intensity"
        ]
        if edge.kind != "intensity" or len(forces) == 1:
            return edge
        missed = _LOOKUP_MISS.match(first)
        if missed is None:
            return None
        table = missed.group("table")
        reading = [force for force in forces if _reads(force.rate, table)]
        return reading[0] if len(reading) == 1 else None

    def _rate(self, culprit: _Culprit, first: str) -> str:
        """Name the rate or the pattern an input was refused in, and where read."""
        source = culprit.source
        if isinstance(source, KernelPayment):
            named = pattern_line(source)
        else:
            blamed = self._blamed(source, first)
            if blamed is None:
                forces = [
                    f"'{force.src}' -> '{force.dst}'"
                    for force in self.spec.edges
                    if force.src == source.src
                ]
                named = f"the forces on {_and_joined(forces)}, converted together"
            else:
                named = line_of(blamed)
        k = self.spec.clocks.get(_source_state(source))
        where: dict[Group, str] = {
            "grid": "",
            "lane": " on the seed lane",
            "past": f" past the rung pooled at {k}",
            "past_lane": f" on the seed lane past the rung pooled at {k}",
        }
        return f"{named}{where[culprit.group]}"

    def _missed(
        self,
        table: str,
        rest: str,
        culprit: _Culprit,
        first: str,
        counts: tuple[int, int] | None,
    ) -> list[str]:
        """Say what a lookup in a rate or pattern missed, and the move, for its batch's.

        The lookup's own paragraph speaks of the batch it was handed, and
        offers on_missing=, which there would hand the fold a NaN it
        refuses or a constant the basis never wrote; the keys it sampled
        stay. A per-period key is sampled by the first, second and last of a
        policy's values, which may all be in the table, so a sample holding
        one is said as a sample, not as the keys that missed.

        A key that is the clock itself has a move a column has not: cap the
        count where the table stops, if the value is the same from there. It
        is offered only where the count is known to pass the table's last row
        and to miss nowhere below it (``_clock_cap``); beside it, a table with
        other keys keeps the lookup's own move, as they may miss too. Read past
        a pooled rung, the move is the pool's (``_moves``).
        """
        sampled = _MISSED_KEYS.search(rest)
        said: list[str] = []
        shown = sampled is not None and "=[" not in sampled.group("keys")
        if sampled is not None:
            keys, qualifier = sampled.group("keys"), sampled.group("first")
            said.append(
                f"Keys it missed ({qualifier}):{keys}."
                if shown
                else f"Keys of the policies it refused ({qualifier}), each "
                f"per-period key shown only by its first, second and last values:"
                f"{keys}. Some of a per-period key's values "
                f"are not in the table, not necessarily those shown."
            )
        if culprit.group not in _PAST:
            move = _MISS_MOVE if shown else _MISS_MOVE_UNSHOWN
            read = self._read_on_the_clock(culprit, first)
            capped = (
                None
                if read is None
                else _clock_cap(*read, table, counts, what=_what(culprit.source))
            )
            if capped is None:
                said.append(move)
            else:
                cap, alone = capped
                said.extend([cap] if alone else [move, cap])
        return [" ".join(said)] if said else []

    def _read_on_the_clock(
        self, culprit: _Culprit, first: str
    ) -> tuple[str, OpNode] | None:
        """Return the state and the tree a refused lookup may key on the clock in.

        A rate's, where one move is blamed; a pattern's, where it is paid while
        in a state. A pattern on a move reads no clock.
        """
        source = culprit.source
        if isinstance(source, KernelPayment):
            pattern = source.payment.pattern
            if source.move is not None or pattern is None:
                return None
            return source.state, pattern
        blamed = self._blamed(source, first)
        return None if blamed is None else (blamed.src, blamed.rate)

    def _counts_read(
        self, culprit: _Culprit, cohort: pl.DataFrame | None
    ) -> tuple[int, int] | None:
        """Return the fewest and most periods in its state ``culprit`` reads.

        On the cells they are the cells' own counts; on the seed lane, the
        periods from the life's time_in= on, capped at a pooled rung, for the
        one refused cohort. ``None`` where no one cohort is refused, no count
        is laid out to read, or the input is a pattern on a move.
        """
        if cohort is None:
            return None
        source = culprit.source
        if isinstance(source, KernelPayment) and source.move is not None:
            return None
        state = _source_state(source)
        if culprit.group == "grid":
            column = self.grid_months.get(state)
            if column is None or column not in cohort.columns:
                return None
            counts = pl.col(column)
        elif culprit.group == "lane":
            counts = self.lane_months
            k = self.spec.clocks.get(state)
            if k is not None:
                counts = counts.list.eval(pl.element().clip(upper_bound=k))
        else:
            return None
        low, high = cohort.select(
            counts.list.min(), counts.list.max().alias("most")
        ).row(0)
        if low is None or high is None:
            return None
        return int(low), int(high)

    def _moves(self, first: str, culprit: _Culprit | None) -> list[str]:
        """Return the moves the refusal's own words do not give, for this product.

        Read past a pooled rung only to check the pool, a rate or pattern is
        refused where the valuation itself reads nothing, so the move is the pool's.
        The kernel's refusal of a pooled rung gives the cap in general words;
        this product's spelling of it is added. A force refused as outside
        [0, 1] was refused as the probability the fold converts it to.
        """
        if culprit is not None:
            state = _source_state(culprit.source)
            k = self.spec.clocks.get(state)
            if culprit.group in _PAST and k is not None:
                return [_pool_provable(state, k, what=_what(culprit.source))]
            return []
        moves = [
            f"For '{state}' that cap is g.time_in('{state}').clip(upper_bound={k})."
            for state, k in self.spec.clocks.items()
            if k is not None and first.startswith(f"'{state}' pools every life {k} ")
        ]
        if first.endswith("outside [0, 1]"):
            moves.extend(
                self._converted(edge) if edge.kind == "intensity" else _a_share(edge)
                for edge in self.spec.edges
                if f"rate on '{edge.src}' -> '{edge.dst}' at t=" in first
            )
        moves.extend(
            _shared_lives(state)
            for state in self.spec.states
            if first.startswith(f"the exits from '{state}' at t=")
            and ", above 1 (edges " in first
        )
        return moves

    def _converted(self, edge: FoldEdge) -> str:
        """Say that a force was refused as the probability the fold converts it to."""
        years = self.spec.period_years
        here = "" if years is None else f" ({years:.6g} here)"
        return (
            f"'{edge.src}' -> '{edge.dst}' is an annual force, declared with "
            f"g.intensity(), and the value refused is the per-period probability "
            f"the fold converts it to, (1 - exp(-h H)) λ / H: λ the force, H the "
            f"total of the forces out of '{edge.src}' and h a period in years"
            f"{here}, or λ itself where H is 0. It is outside [0, 1] only where a "
            f"force out of '{edge.src}' is negative or not a finite number: find "
            f"that force where it is computed, and correct it."
        )

    def _held_by(self, cohort: pl.DataFrame) -> str:
        """Say the values one refused cohort holds, as the model names its inputs.

        A cohort is the policies equal on every input the fold reads. Its
        per-policy values are said as the model writes them -- a column as
        af.name, the seeds as time_in= and entry= -- for the frame to be
        filtered on. A per-period column is named only, so where the fold
        reads one, the policies holding those values may include some it does
        not refuse: the refused ones are among them, told apart by it.
        """
        row = cohort.row(0, named=True)
        held = _and_joined(
            [
                self._value(key, row[key])
                for key in self.keys
                if key not in self.per_period_keys
            ]
        )
        per_period = [_spelled(key) for key in self.keys if key in self.per_period_keys]
        if not per_period:
            return (
                f"The policies it refuses include every one holding {held}; filter "
                f"the frame on those values to find them."
            )
        return (
            f"The policies it refuses are among those holding {held}; filter the "
            f"frame on those values, then tell the ones refused from the others by "
            f"{_and_joined(per_period)}, which they read per period."
        )

    def _located(self, starts: list[tuple[str | None, str | None]]) -> str:
        """Say which policies a start refusal is about, as the frame holds them.

        Each pair is a start, ``None`` for a missing one, and the seed column
        that is missing beside it, or ``None``. Said in the words every fold
        refusal locates its policies with, by the values a filter is written
        with: the start column as the model passed it, and a seed as the
        valuation was passed it.
        """
        written = (self.start_written or "").removeprefix("given=")
        held = " or ".join(
            f"{written}={_shown(start)}"
            + ("" if seed is None else f" and {self._value(seed, None)}")
            for start, seed in starts
        )
        return (
            f"The policies it refuses include every one holding {held}; filter "
            f"the frame on those values to find them."
        )

    def _value(self, key: str, value: object) -> str:
        """Say one input's value as the model writes it: af.load=1.5, time_in=3.

        A seed is said as the valuation was passed it, which may be no column
        of the frame.
        """
        shown = _shown(value)
        seed = next((seed for seed in self.seeds if seed.column == key), None)
        if seed is None:
            return f"{_spelled(key)}={shown}"
        if seed.entry is None:
            return f"time_in={shown} (as passed with time_in=)"
        return f"entry={{'{seed.entry}': {shown}}} (as passed with entry=)"


def refuse_a_rate_out_of_range(
    name: str, rates: pl.Series, written: str, *, period_years: float
) -> None:
    """Refuse a rate per policy the fold cannot discount a period on.

    Missing, not finite or -1 or less, or so near -1, or so large, that its
    factor over a period leaves what a double holds. ``name`` is the
    product's, ``rates`` each policy's rate as the fold holds it, ``written``
    the discount as the model passed it, and ``period_years`` a period's length.
    """
    if rates.null_count():
        msg = (
            f"StateGraph '{name}': {written} is missing for one or more "
            f"policies. It is each policy's annual effective rate, which its "
            f"reserve is discounted at; supply it for every policy."
        )
        raise pl.exceptions.ComputeError(msg)
    out = rates.filter(~rates.is_finite() | (rates <= -1.0))
    if not out.is_empty():
        msg = (
            f"StateGraph '{name}': {written} is {_shown(out[0])} for one or "
            f"more policies, and an annual effective rate i discounts a period of "
            f"h years by (1 + i) ** -h, a positive finite factor only where i is "
            f"a finite number above -1. Correct the rate where it is computed: 4% "
            f"a year is 0.04."
        )
        raise pl.exceptions.ComputeError(msg)
    factors = (1.0 + rates) ** -period_years
    gone = ~factors.is_finite() | (factors <= 0.0)
    if not gone.any():
        return
    msg = (
        f"StateGraph '{name}': {written} is {_shown(rates.filter(gone)[0])} for "
        f"one or more policies, and (1 + i) ** -h over a period of {period_years:.6g} "
        f"years comes to {_shown(factors.filter(gone)[0])}, which is not a "
        f"positive finite number. Correct the rate where it is computed: 4% a "
        f"year is 0.04."
    )
    raise pl.exceptions.ComputeError(msg)


def refuse_a_factor_out_of_range(
    name: str, factors: pl.Series, written: str, *, period_years: float, periods: int
) -> None:
    """Refuse a curve that does not give a positive finite factor for each period.

    ``factors`` holds each policy's one-period factors, and ``periods`` the
    number its projection runs: a column the boundaries read, written after
    the projection was laid, lays another number. ``period_years`` is a
    period's length, to say where on the curve a factor was read.
    """
    laid = factors.list.len().drop_nulls()
    other = laid.filter(laid != periods)
    if not other.is_empty():
        msg = (
            f"StateGraph '{name}': {written} lays {other[0]} periods for a policy "
            f"whose projection runs {periods}: a column the projection's boundaries "
            f"read was written after af.projection.set(...) laid them. Write it "
            f"before projecting, or project the frame again with "
            f"af.projection.set(...), and pass discount= the same Curve."
        )
        raise pl.exceptions.ComputeError(msg)
    out = (
        factors.rename("v")
        .to_frame()
        .with_row_index("row")
        .explode("v", empty_as_null=False)
        .with_columns(period=pl.int_range(pl.len()).over("row"))
        .filter(~(pl.col("v").is_finite() & (pl.col("v") > 0)).fill_null(value=False))
    )
    if out.is_empty():
        return
    first = out.row(0, named=True)
    period, value = first["period"], first["v"]
    msg = (
        f"StateGraph '{name}': {written} discounts period {period} by "
        f"{_shown(value)}, which is not a positive finite number: the curve's "
        f"discount factor at the period's start or end, about "
        f"{period * period_years:.6g} and {(period + 1) * period_years:.6g} years "
        f"in, is not a positive finite number. Extend or extrapolate the curve to "
        f"every boundary the projection lays, or project a shorter horizon."
    )
    raise pl.exceptions.ComputeError(msg)


def line_of(edge: FoldEdge) -> str:
    """Name ``edge``'s rate for a refusal, as the model declared the move."""
    return f"the rate on '{edge.src}' -> '{edge.dst}'"


def pattern_line(part: KernelPayment) -> str:
    """Name a payment's pattern for a refusal, as the model named its stream."""
    return f"the pattern of '{part.payment.name}'"


@contextmanager
def said_of(what: str) -> Iterator[None]:
    """Name ``what`` -- a rate, a value at entry, a pattern -- in a refusal of a kind.

    A comparison of a number with text, arithmetic over a date: the engine's
    refusal names the operands as the model wrote them, but not the rate or
    the value at entry that holds them, and it is raised while the fold
    builds its plan, far from the line that declared it. One that already
    names either -- a rate's own number check, a sibling force's, a value at
    entry lowered for the rate -- is left as it is, so no two openings stack.
    Only a refusal is named so: an error a ``raise`` in this package wrote. A
    fault in code -- Python's own TypeError, or a library's -- passes as it
    was raised, its traceback whole, since wearing a rate's opening would
    send a maintainer to the model rather than to the code.
    """
    try:
        yield
    except TypeError as error:
        if str(error).startswith(_NAMED) or not _a_refusal(error):
            raise
        msg = f"{what}: {error}"
        raise TypeError(msg) from None
    except ValueError as error:
        # A refusal of a shape -- a calendar operation over a value held per
        # period -- is a plain ValueError. One that carries more than its
        # words, as a lowering's own error does, is left whole.
        if type(error) is not ValueError or str(error).startswith(_NAMED):
            raise
        if not _a_refusal(error):
            raise
        msg = f"{what}: {error}"
        raise ValueError(msg) from None


# The package a refusal is raised in, to tell a refusal from a fault.
_PACKAGE: Final = Path(__file__).resolve().parents[2]


def _a_refusal(error: BaseException) -> bool:
    """Say whether ``error`` was raised by a ``raise`` statement in this package."""
    # A TypeError a builtin raises on the ``raise`` line itself reads as a
    # refusal: a C call leaves no frame of its own, so the last frame is that
    # line. Same-line C calls are the one exposure; a fault in Python code ends
    # in a frame of its own, and a fault on any other line is not on a ``raise``.
    frames = traceback.extract_tb(error.__traceback__)
    if not frames:
        return False
    last = frames[-1]
    return Path(last.filename).resolve().is_relative_to(_PACKAGE) and (
        last.line or ""
    ).lstrip().startswith("raise")


def _stopped(sentence: str) -> str:
    """Return the fold's own sentence closed with a full stop, where a move follows it.

    A rate outside [0, 1] and exits that sum above 1 are said by the fold
    with no stop, and a line saying what to write instead follows each. Every
    other refusal's first line is the engine's own, as it was.
    """
    stops = sentence.endswith("outside [0, 1]") or (
        sentence.startswith("the exits from ") and sentence.endswith("sum to at most 1")
    )
    return f"{sentence}." if stops else sentence


def _a_share(edge: FoldEdge) -> str:
    """Say what a probability refused outside [0, 1] is, and the move."""
    return (
        f"'{edge.src}' -> '{edge.dst}' is a probability, declared with "
        f"g.probability(): the share of the lives in '{edge.src}' at the period's "
        f"start that move to '{edge.dst}' in it, so it lies in [0, 1]. Correct it "
        f"where it is computed; a rate stated per year rather than per period is "
        f"a force, declared with g.intensity()."
    )


def _shared_lives(state: str) -> str:
    """Say the moves for exits from one state whose probabilities sum above 1."""
    return (
        f"Correct the probabilities out of '{state}' where they are computed. "
        f"Where each applies to the lives the ones before it leave, declare them "
        f"in that order with g.probabilities_in_order('{state}', [...]), which "
        f"composes them so they cannot sum above 1; where they are annual forces "
        f"that compete, declare each with g.intensity()."
    )


# What the fold last raised, as it said it. The fold runs inside an expression
# of the plan, and the in-memory engine raises an error from one again with
# the expression it failed in written beneath: here, the fold's struct of the
# columns it reads, by their working names. The frame cuts that back to the
# fold's own words (``in_the_fold_s_words``); the streaming engine raises the
# fold's error as it was.
_SAID: Final[deque[str]] = deque(maxlen=32)


@contextmanager
def said_by_the_fold() -> Iterator[None]:
    """Remember the words of whatever the fold raises, as it raised them."""
    try:
        yield
    except Exception as error:
        _SAID.append(str(error))
        raise


def in_the_fold_s_words(error: BaseException) -> None:
    """Cut the expression the engine wrote beneath a refusal the fold raised.

    Only an error whose message is one the fold raised, with nothing after it
    but the engine's heading and the expression beneath it, is cut; any other
    is left as it is.
    """
    if len(error.args) != 1 or not isinstance(error.args[0], str):
        return
    text = error.args[0]
    for said in reversed(_SAID):
        if text == said or not text.startswith(said):
            continue
        if text[len(said) :].lstrip().startswith(_POLARS_CONTEXT):
            error.args = (said,)
            return


@contextmanager
def folds_in_their_own_words() -> Iterator[None]:
    """Collect a plan holding folds, a refusal one raises in its own words.

    For a collect outside the frame's own, which says a fold's refusal so
    already: a door that folds a row of the frame's plan.
    """
    try:
        yield
    except Exception as error:
        in_the_fold_s_words(error)
        raise


def _own_words(message: str) -> str:
    """Return a refusal raised on a slice without what Polars wraps it in.

    Polars opens a plugin's refusal with ``the plugin failed with message:``
    and closes any refusal with the expression it failed in, which names the
    fold's index lists, columns the model never wrote. Both are cut; the
    sentence the plugin or Polars wrote is kept, for
    :meth:`FoldRefusals.of_a_slice` to say of the product, the rate and the
    policies.
    """
    cut = min(
        (at for marker in _POLARS_CONTEXT if (at := message.find(marker)) >= 0),
        default=len(message),
    )
    return message[:cut].rstrip().removeprefix(_PLUGIN_PREFIX)


def _what_to_write_for_a_list(
    column: str, reader: str, within: str, *, on_cells: bool
) -> str:
    """Return the move for a list that is not a value per period.

    A tree off a clock's grid may reduce the list where it is read. On a
    clocked state's grid a reduction is refused, so the value is built first
    as a column of the frame and the tree reads that.
    """
    reduced = f"{column}.list.mean() or {column}.list.get(0), say"
    if on_cells:
        return (
            f"If it holds something other than a value per period -- a history, "
            f"a set of values per policy -- {reader} reads it only as one value "
            f"per policy: write in {within} the value the basis takes from it, "
            f"built first as a column of the frame, af.<name> = {reduced}, and "
            f"read that column in {within}."
        )
    return (
        f"If it holds something other than a value per period -- "
        f"a history, a set of values per policy -- {reader} reads it only "
        f"as one value per policy: write in {within} the value the basis "
        f"takes from it, {reduced}, "
        f"and the fold reads the list whole, whatever its length."
    )


def _spelled(column: str) -> str:
    """Return the frame column ``column`` as a model writes it, such as ``af.name``."""
    if column.isidentifier() and not keyword.iskeyword(column):
        return f"af.{column}"
    return f"af[{column!r}]"


def _refused_by(frame: pl.DataFrame, expr: pl.Expr) -> pl.exceptions.PolarsError | None:
    """Return the refusal ``expr`` raises evaluated alone on ``frame``, or ``None``."""
    try:
        frame.select(expr)
    except pl.exceptions.PolarsError as error:
        return error
    return None


def _kind(error: pl.exceptions.PolarsError) -> tuple[type, str]:
    """Return what a refusal says, apart from its numbers: its type, its first line.

    Two refusals of one kind -- a null, a value outside [0, 1], a lookup's
    miss -- differ only in the periods, counts and values they quote.
    """
    first = _own_words(str(error)).partition("\n")[0]
    return type(error), _NUMBER.sub("#", first)


def _one_refused(
    frame: pl.DataFrame, expr: pl.Expr, said: tuple[type, str]
) -> pl.DataFrame | None:
    """Return one row of ``frame`` that ``expr`` refuses as ``said``, by halving.

    The fold's inputs and its kernel answer row by row, so a refusal of the
    whole is a refusal of some row: each halving keeps a half refused the
    way the refusal is said (``_kind``), so the cohort named is refused for
    the reason given, not for another one beside it. A half refused only
    otherwise is kept where neither is refused so, and ``frame`` is refused
    when this is called. ``None`` where neither half is refused -- a refusal
    no one cohort raises -- which is said without one.
    """
    rows = frame
    while rows.height > 1:
        half = rows.height // 2
        kept: pl.DataFrame | None = None
        for part in (rows.slice(0, half), rows.slice(half)):
            refused = _refused_by(part, expr)
            if refused is None:
                continue
            if _kind(refused) == said:
                kept = part
                break
            if kept is None:
                kept = part
        if kept is None:
            return None
        rows = kept
    return rows


def _reads(tree: OpNode, table: str) -> bool:
    """Say whether ``tree`` looks a value up in the table named ``table``."""
    return any(
        isinstance(node, Call)
        and node.name in TABLE_READS
        and dict(node.attrs).get("table") == table
        for node in walk(tree)
    )


def _clock_cap(
    state: str,
    tree: OpNode,
    table: str,
    counts: tuple[int, int] | None,
    *,
    what: str,
) -> tuple[str, bool] | None:
    """Return the cap where ``table`` stops, if the clock is what missed above it.

    ``tree`` is the rate or pattern -- ``what`` -- read in ``state``, and
    ``counts`` the fewest and most periods in the state the refused cohort
    reads. The cap is offered only where the most passes the table's last
    row on the clock and every count from the fewest to that row is in the
    table, so a count that misses below it, or in a gap, is never told to
    cap. With the cap is whether the clock is the lookup's one key. ``None``
    where no lookup on ``table`` in the tree keys on the count itself.
    """
    keyed = None if counts is None else _keyed_on_the_clock(state, tree, table)
    if counts is None or keyed is None:
        return None
    low, high = counts
    column, held, alone = keyed
    last = _whole(max(held))
    if not isinstance(last, int) or high <= last:
        return None
    if any(float(m) not in held for m in range(low, last + 1)):
        return None
    cap = (
        f"The table's {column!r} runs to {last}. Where a life spends more periods "
        f"in '{state}' than that and the {what} is the same from {last} periods on, "
        f"cap the count where the table stops: "
        f"g.time_in('{state}').clip(upper_bound={last}); otherwise extend the "
        f"table to every period a life can spend in '{state}'."
    )
    return cap, alone


def _keyed_on_the_clock(
    state: str, tree: OpNode, table: str
) -> tuple[str, frozenset[float], bool] | None:
    """Return the clock's column in ``table``, the values it holds, and if it is alone.

    Only a key that is the count itself, ``g.time_in(state)`` as written, is
    capped where the table's rows on that dimension stop: a key computed from
    the count -- months on a quarterly axis, an offset -- stops in another
    unit, and no cap is offered for it. ``None`` where no lookup on ``table``
    in ``tree`` keys on the count so, or its rows cannot be read.
    """
    from gaspatchio.frame.lowering.artefacts import (  # noqa: PLC0415 -- read on a refusal only
        table_for,
        table_schema,
    )

    for node in walk(tree):
        if not (isinstance(node, Call) and node.name in TABLE_READS):
            continue
        attrs = dict(node.attrs)
        fingerprint = attrs.get("table_fingerprint")
        if attrs.get("table") != table or not isinstance(fingerprint, str):
            continue
        try:
            keys, _value = table_schema(table, fingerprint)
            rows = table_for(fingerprint)._df  # noqa: SLF001 -- the table's rows
        except KeyError:
            return None
        for column, key in zip(keys, node.args, strict=True):
            if key == TimeIn(state) and isinstance(rows, pl.DataFrame):
                held = rows.get_column(column).drop_nulls().to_list()
                if held:
                    return column, frozenset(map(float, held)), len(keys) == 1
    return None


def _pool_provable(state: str, k: int, *, what: str) -> str:
    """Say why a rate or pattern is read past a rung, and how to prove the pool."""
    return (
        f"'{state}' pools every life {k} or more periods in the state on one rung "
        f"(ultimate_after={k}), and nothing in the {what} shows it the same there, so "
        f"it is also read past {k} periods in the state, only to check that the "
        f"pool is exact -- and it is refused there. If the {what} is the same from "
        f"{k} periods on, make the pool provable from the {what} itself: cap the "
        f"count, g.time_in('{state}').clip(upper_bound={k}), or compare it only "
        f"with numbers written into the {what} that every count from {k} on meets "
        f"alike, as g.time_in('{state}') < {k} does. If it is not the same, pool "
        f"from a later period, or drop ultimate_after for the full grid."
    )


def _source_state(source: FoldEdge | KernelPayment) -> str:
    """Return the state an input is read in: a rate's source, a payment's state."""
    return source.state if isinstance(source, KernelPayment) else source.src


def _what(source: FoldEdge | KernelPayment) -> str:
    """Say what an input is, for a refusal's move: a rate, or a pattern."""
    return "pattern" if isinstance(source, KernelPayment) else "rate"


def _and_joined(items: Sequence[str]) -> str:
    """Join ``items`` as a sentence lists them: ``a``, ``a and b``, ``a, b and c``."""
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def _whole(value: object) -> object:
    """Return a whole number held as a double as the whole number it is."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _not_finite(value: float) -> str:
    """Return a value that is not finite as a rate's refusal says one: ``NaN``."""
    return "NaN" if math.isnan(value) else str(value)


# A list a refusal quotes longer than this is shown by its ends and its length.
_SHOWN_VALUES: Final = 3


def _shown(value: object) -> str:
    """Return a cohort's value as a filter would be written with it.

    A list longer than three values -- a history a rate reduces to one value
    per policy -- is shown by its first two values, its last and its length,
    as the lookup's own sampler shows a per-period key.
    """
    if value is None:
        return "null"
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, list | tuple) and len(value) > _SHOWN_VALUES:
        first, second, last = (_shown(one) for one in (value[0], value[1], value[-1]))
        return f"[{first}, {second}, ..., {last}] ({len(value)} values)"
    return str(value)


def _policies(n: int, *, verb: tuple[str, str] | None = ("have", "has")) -> str:
    """Count policies as a refusal says it: ``3 policies have``, ``1 policy has``.

    ``verb`` is the plural and singular of the verb that follows, or ``None``
    for the count alone.
    """
    noun = "policy" if n == 1 else "policies"
    if verb is None:
        return f"{n} {noun}"
    return f"{n} {noun} {verb[1] if n == 1 else verb[0]}"
