# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""User-facing builder API for the rollforward kernel.

The builder is mutable scaffolding that emits an immutable :class:`IR`
on ``._build()``. Users construct it via ``af.projection.rollforward(...)``
or directly, and chain method calls on state handles to declare
transitions.

Builder semantics:
  - Default points are ``("bop", "eop")`` if not supplied.
  - User-supplied ``points`` must include ``'bop'`` and ``'eop'``; the
    declared order is the partial order the kernel walks.
  - Default ``batch_axes`` is ``("policy",)``.
  - Schedule is required (even for products that don't care about
    calendar discipline — pass an integer-period default Schedule).
  - ``contract_boundary`` accepts a closed-subset boolean :class:`pl.Expr`.
"""

from __future__ import annotations

import decimal
import numbers
import weakref
from typing import TYPE_CHECKING

import polars as pl

from gaspatchio.rollforward._ir import IR, State
from gaspatchio.rollforward._ops import (
    Add,
    Apply,
    Charge,
    DeductNAR,
    Floor,
    Grow,
    GrowCapped,
    Ratchet,
    Round,
    Subtract,
)
from gaspatchio.rollforward._refs import StateRef

if TYPE_CHECKING:
    from collections.abc import Iterable

    from gaspatchio.column.column_proxy import ColumnProxy
    from gaspatchio.column.expression_proxy import ExpressionProxy
    from gaspatchio.rollforward._ops import Op
    from gaspatchio.schedule import Schedule

    # An accepted expression-like input. Anything with ``_to_expr()`` is
    # unwrapped at the boundary; plain ``pl.Expr`` passes through unchanged.
    # TYPE_CHECKING-only — stubtest allowlists this alias by name.
    type ExprLike = pl.Expr | ColumnProxy | ExpressionProxy


def _to_polars_expr(x: object) -> pl.Expr:
    """Coerce ``af['col']`` / ``af['a'] + af['b']`` to a polars expression.

    Pass-through for anything that's already a ``pl.Expr``. Detection is
    structural (looks for ``_to_expr``) to avoid importing the column-proxy
    module here.
    """
    to_expr = getattr(x, "_to_expr", None)
    if callable(to_expr):
        expr = to_expr()
        if isinstance(expr, pl.Expr):
            return expr
    return x  # type: ignore[return-value]


def _amount(value: object, *, parameter: str) -> pl.Expr:
    """Coerce one step's amount to the expression the compiler reads.

    A number is a value and never a column's name, so there is nothing to
    guess: it is the literal ``pl.lit(value)`` would be, and the compiler
    then refuses it by name, since a compiled rollforward reads each amount
    from a column of the frame. A bare string could be a column's name or a
    value, so it is refused here instead of being guessed at.
    """
    if isinstance(value, str):
        msg = (
            f"{parameter}={value!r} is a bare string, which could be a column "
            f'name or a value. For the column, pass af["{value}"] or '
            f'pl.col("{value}"); for a value, pass a column holding the value '
            '-- af["amount"] = 5.0, then af["amount"] -- since a compiled '
            "rollforward reads each amount from a column of the frame."
        )
        raise TypeError(msg)
    if isinstance(value, (numbers.Real, decimal.Decimal)):
        return pl.lit(value)
    return _to_polars_expr(value)


class RollforwardBuilder:
    """Mutable builder that produces an immutable IR on ``._build()``."""

    def __init__(  # noqa: PLR0913 — every kwarg maps to an IR field; collapsing into a config dict would lose call-site readability
        self,
        *,
        states: dict[str, ExprLike | float],
        schedule: Schedule,
        points: Iterable[str] | None = None,
        track_increments: bool = False,
        lapse_when_all_non_positive: Iterable[str] = (),
        contract_boundary: ExprLike | None = None,
        batch_axes: tuple[str, ...] = ("policy",),
    ) -> None:
        # Validate points
        pts = tuple(points) if points is not None else ("bop", "eop")
        if "bop" not in pts or "eop" not in pts:
            msg = "points must include 'bop' and 'eop'"
            raise ValueError(msg)

        # Validate lapse states all exist
        lapse_tuple = tuple(lapse_when_all_non_positive)
        unknown = [s for s in lapse_tuple if s not in states]
        if unknown:
            msg = (
                f"lapse_when_all_non_positive references unknown state(s) {unknown}; "
                f"declared states are {list(states)}"
            )
            raise ValueError(msg)

        self._state_inits: dict[str, pl.Expr] = {
            k: _to_polars_expr(v) for k, v in states.items()
        }
        # The frame the states were read from, borrowed from the first one
        # that knows it -- the same borrow ``Table.lookup`` makes. Held
        # weakly: a compiled rollforward is registered for the life of the
        # process, and must not keep the frame alive with it. The frame
        # accessor ``af.projection.rollforward(...)`` sets it outright.
        self._frame_ref: weakref.ref[object] | None = next(
            (
                weakref.ref(parent)
                for parent in (getattr(v, "_parent", None) for v in states.values())
                if parent is not None
            ),
            None,
        )
        self._points: tuple[str, ...] = pts
        self._schedule = schedule
        self._track_increments = track_increments
        self._lapse_when_all_non_positive = lapse_tuple
        self._contract_boundary = (
            _to_polars_expr(contract_boundary)
            if contract_boundary is not None
            else None
        )
        self._batch_axes: tuple[str, ...] = tuple(batch_axes)

        # Op accumulator — mutated as the user chains transitions
        self._transitions: list[Op] = []

    def __getitem__(self, state_name: str) -> _StateHandle:
        if state_name not in self._state_inits:
            msg = (
                f"unknown state {state_name!r}; "
                f"declared states are {list(self._state_inits)}"
            )
            raise KeyError(msg)
        return _StateHandle(self, state_name)

    def increment(self, label: str) -> IncrementRef:
        if not self._track_increments:
            msg = (
                "increment(): this rollforward was built without "
                "track_increments=True, so the kernel emits no increment "
                "fields. Pass track_increments=True to the builder to get "
                "per-period deltas for every step of the chain."
            )
            raise ValueError(msg)
        return IncrementRef(label=label)

    def _build(self) -> IR:
        states = tuple(
            State(name=name, init=init) for name, init in self._state_inits.items()
        )
        return IR(
            states=states,
            points=self._points,
            transitions=tuple(self._transitions),
            schedule=self._schedule,
            batch_axes=self._batch_axes,
            track_increments=self._track_increments,
            lapse_when_all_non_positive=self._lapse_when_all_non_positive,
            contract_boundary=self._contract_boundary,
        )


class _StateHandle:
    """Mutable proxy returned by ``builder["state_name"]``.

    Holds a reference to the parent builder and the state name; method
    calls (``.add()``, ``.subtract()``, etc.) emit Ops into the builder.
    Returns ``self`` from each emit so calls chain.
    """

    def __init__(
        self,
        builder: RollforwardBuilder,
        state: str,
        window: tuple[str, str] | None = None,
    ) -> None:
        self._b = builder
        self._state = state
        # The .between(...) scope, carried by THIS handle only (gh#101): ops
        # chained from a between() handle land on its end point; a plain
        # b["state"] handle always defaults to eop, as the docs promise.
        self._window = window

    def _target_point(self) -> str:
        if self._window is not None:
            return self._window[1]
        return "eop"

    def add(self, expr: ExprLike, *, label: str | None = None) -> _StateHandle:
        op = Add(
            target=StateRef(state=self._state, point=self._target_point()),
            expr=_amount(expr, parameter="expr"),
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def subtract(self, expr: ExprLike, *, label: str | None = None) -> _StateHandle:
        op = Subtract(
            target=StateRef(state=self._state, point=self._target_point()),
            expr=_amount(expr, parameter="expr"),
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def charge(
        self,
        rate: ExprLike,
        *,
        round_charge: int | None = None,
        label: str | None = None,
    ) -> _StateHandle:
        """Deduct ``rate`` of the running balance.

        Args:
            rate: Charge rate per period, as a fraction of the balance.
            round_charge: Round the computed charge to this many decimals
                before applying it, as Excel's ROUND does -- the charge's
                15-significant-digit decimal, half away from zero, the rule
                ``.excel.round`` applies to a column --
                ``s -= ROUND(s*rate, d)`` — leaving the state to carry its
                sub-unit residue forward, the placement spreadsheets use.
                Contrast ``.round(d)``, which rounds the balance itself and
                discards the residue every period.
            label: Names this charge in the increment breakdown.

        Returns:
            The state handle, for chaining.

        """
        op = Charge(
            target=StateRef(state=self._state, point=self._target_point()),
            rate=_amount(rate, parameter="rate"),
            round_charge=round_charge,
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def grow(
        self,
        rate: ExprLike,
        *,
        round_charge: int | None = None,
        label: str | None = None,
    ) -> _StateHandle:
        """Grow the running balance by ``rate``.

        Args:
            rate: Growth rate per period, as quoted (no schedule ``dt``
                scaling — pre-scale an annual rate to the projection
                frequency yourself).
            round_charge: Round the computed credit before applying it, as
                Excel's ROUND does (its 15-significant-digit decimal, half
                away from zero) — ``s += ROUND(s*rate, d)`` — the spreadsheet
                placement (see ``charge``). A credit of 3% on
                5657268.499999999 is the double 169718.05499999996…, which
                Excel holds as 169718.055000000 and credits as 169718.06.
            label: Names this credit in the increment breakdown.

        Returns:
            The state handle, for chaining.

        """
        op = Grow(
            target=StateRef(state=self._state, point=self._target_point()),
            rate=_amount(rate, parameter="rate"),
            round_charge=round_charge,
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def grow_capped(
        self,
        rate: ExprLike,
        *,
        floor: ExprLike,
        cap: ExprLike,
        label: str | None = None,
    ) -> _StateHandle:
        op = GrowCapped(
            target=StateRef(state=self._state, point=self._target_point()),
            rate=_amount(rate, parameter="rate"),
            floor=_amount(floor, parameter="floor"),
            cap=_amount(cap, parameter="cap"),
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def deduct_nar(  # noqa: PLR0913 — each kwarg is a distinct actuarial assumption; bundling them into a config object would hide the timing convention at the call site
        self,
        coi_rate: ExprLike,
        *,
        death_benefit: ExprLike,
        nar_timing: str = "beginning_of_period",
        coi_discount_rate: ExprLike | None = None,
        credited_rate: ExprLike | None = None,
        corridor_factor: ExprLike | None = None,
        round_charge: int | None = None,
        label: str | None = None,
    ) -> _StateHandle:
        """Charge a cost of insurance on the net amount at risk.

        Args:
            coi_rate: COI rate per unit of net amount at risk, per period.
            death_benefit: The death benefit the amount at risk is measured
                against.
            nar_timing: When the amount at risk is measured.
                ``"beginning_of_period"`` (default) measures it where the
                charge is taken, undiscounted. ``"end_of_period"`` measures it
                against the accumulated balance — the benefit is paid at
                period end — and discounts the charge back, which requires
                both rates below. **The two charge different amounts even at
                flat rates** (at a flat 4%, a 1,000 balance against a 5,000
                benefit at a 1% COI rate ends the first period at 1000.40
                measured at the beginning and 1001.94 at the end), **so choose
                the one the source model uses, and test with rates that vary
                by period.**
            coi_discount_rate: Rate used to discount the COI charge back from
                the benefit payment. Often distinct from the credited rate —
                it is a separate product assumption. ``"end_of_period"`` only.
            credited_rate: Rate the balance accumulates at over the period.
                ``"end_of_period"`` only.
            corridor_factor: The multiple of the account value the death
                benefit must at least equal — the regulatory corridor (IRC
                §7702 and equivalents), keyed by attained age in most tables.
                Supplied, the amount at risk is ``MAX(NARf, NARc)``, which is
                exactly ``death_benefit = MAX(face, y * account_value)``.
                **Omit it only for a policy whose account value can never
                approach its face amount** — without it, a well-funded policy
                produces a negative amount at risk, which is refused.
            round_charge: Round the COI charge to this many decimals before
                applying it, as Excel's ROUND does (its 15-significant-digit
                decimal, half away from zero) —
                ``s -= ROUND(coi, d)`` — leaving the state to carry its
                sub-cent residue forward, which is how spreadsheets place
                their ROUND. Under ``"end_of_period"`` timing the exact
                charge is solved first, then rounded — the rounding does not
                participate in the closed-form solve. Contrast ``.round(d)``,
                which rounds the balance itself.
            label: Names this deduction in the increment breakdown.

        Returns:
            The state handle, for chaining.

        """
        # Rates pass through as-is: Op args must stay bare column references,
        # and the kernel forms 1/(1+i) and 1+i itself.
        op = DeductNAR(
            target=StateRef(state=self._state, point=self._target_point()),
            coi_rate=_amount(coi_rate, parameter="coi_rate"),
            death_benefit=_amount(death_benefit, parameter="death_benefit"),
            nar_timing=nar_timing,
            coi_discount_rate=(
                None
                if coi_discount_rate is None
                else _amount(coi_discount_rate, parameter="coi_discount_rate")
            ),
            credited_rate=(
                None
                if credited_rate is None
                else _amount(credited_rate, parameter="credited_rate")
            ),
            corridor_factor=(
                None
                if corridor_factor is None
                else _amount(corridor_factor, parameter="corridor_factor")
            ),
            round_charge=round_charge,
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def ratchet(
        self,
        *,
        to: ExprLike,
        when: ExprLike | None = None,
        label: str | None = None,
    ) -> _StateHandle:
        op = Ratchet(
            target=StateRef(state=self._state, point=self._target_point()),
            to=_amount(to, parameter="to"),
            when=_amount(when, parameter="when") if when is not None else None,
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def floor(self, value: float) -> _StateHandle:
        op = Floor(
            target=StateRef(state=self._state, point=self._target_point()),
            value=value,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def round(self, decimals: int = 2) -> _StateHandle:
        """Round the running state as Excel's ROUND does.

        Excel rounds the balance's 15-significant-digit decimal, half away
        from zero -- the rule ``.excel.round`` applies to a column, in the
        same code -- so a balance of ``1.5 * 45366.20999999999`` (the double
        ``68049.31499999999…``, held as ``68049.3150000000``) rounds to
        ``68049.32`` at 2 places.

        Args:
            decimals: Places to round to. 2 for currency; negative values round
                to tens, hundreds, and so on.

        Returns:
            The state handle, for chaining.

        Place this where the source model rounds. Rounding inside a recursion is
        not the same as rounding the answer: each rounded balance opens the next
        period, so the difference compounds over the projection.

        This rounds the **balance**. Sheets that round the individual charge —
        ``s -= ROUND(coi, 2)`` with the balance left unrounded — are the
        ``round_charge=`` parameter on ``charge``/``grow``/``deduct_nar``
        instead; the two placements agree only while the balance is an exact
        multiple of the rounding unit.

        """
        op = Round(
            target=StateRef(state=self._state, point=self._target_point()),
            decimals=decimals,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def apply(self, body: ExprLike, *, label: str | None = None) -> _StateHandle:
        """Record a step that sets the balance to ``body`` -- which never runs.

        The rollforward kernel has no evaluation for this step, so
        ``compile_rollforward`` refuses a rollforward that carries one,
        whatever ``body`` is. No named operation sets the balance outright
        yet; to set it to a column, take the balance off and add the column
        -- ``.subtract(pl.col("av@eop")).add(af["value"])`` -- which sets
        any finite balance and books both movements. Any other step is the
        named operation that says what it does -- ``add``, ``subtract``,
        ``charge``, ``grow``, ``grow_capped``, ``deduct_nar``, ``ratchet``,
        ``floor`` or ``round`` -- and where it is arithmetic over columns
        rather than over the running balance, work it out as a column before
        the rollforward and ``add`` or ``subtract`` that column.

        Args:
            body: The value the step would set the balance to.
            label: Names the step, including in the refusal.

        Returns:
            The state handle, for chaining.

        """
        op = Apply(
            target=StateRef(state=self._state, point=self._target_point()),
            body=_amount(body, parameter="body"),
            label=label,
        )
        op.verify()
        self._b._transitions.append(op)
        return self

    def between(self, p1: str, p2: str) -> _StateHandle:
        # Validate points exist
        for p in (p1, p2):
            if p not in self._b._points:
                msg = (
                    f"unknown point {p!r}; declared points are {list(self._b._points)}"
                )
                raise ValueError(msg)
        # Validate p1 precedes p2 in declared order
        if self._b._points.index(p1) >= self._b._points.index(p2):
            msg = f"{p1!r} must precede {p2!r} in declared point order"
            raise ValueError(msg)
        # The window rides on the returned handle, so each chain has its own
        # scope and a later plain b["state"] handle defaults to eop (gh#101).
        return _StateHandle(self._b, self._state, (p1, p2))

    def at(self, point: str) -> StateRef:
        if point not in self._b._points:
            msg = (
                f"unknown point {point!r}; declared points are {list(self._b._points)}"
            )
            raise ValueError(msg)
        return StateRef(state=self._state, point=point)


from dataclasses import dataclass  # noqa: E402


@dataclass(frozen=True)
class IncrementRef:
    """Opaque reference to a labelled per-period delta.

    Resolved by the compiler into the corresponding Struct field name.
    """

    label: str


__all__ = ["IncrementRef", "RollforwardBuilder"]
