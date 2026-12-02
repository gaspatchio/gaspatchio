# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph that no life need ever leave is valued as declared.

A finite projection of any chain is well defined: a life stays where the
rates leave it. A sheet that declares moves out of ``dead`` at zero, a
well-sick chain with no exit at all, and a recurrent pair beside a state
that does exit each run, and each answer is held to a plain loop over
the states in exact fractions -- the occupancy forward, the per-life value
backward from 0 at the projection's end -- or, where a clock counts each
stay afresh on re-entry, to the per-cell referee.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.errors.validation import ValidationError
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from tests.multistate.referee import BOP, EOP, RefModel, Sojourn, solve

if TYPE_CHECKING:
    from collections.abc import Sequence

N = 12
H = Fraction(1, 12)
TOL = 1e-12

Moves = dict[tuple[str, str], Fraction]

# The room's sheet: annual rates times one month, and two moves out of
# 'dead' declared at zero on the shipped inputs.
EMPLOYMENT: Moves = {
    ("employed", "unemployed"): Fraction(6, 10) * H,
    ("employed", "dead"): Fraction(5, 100) * H,
    ("unemployed", "employed"): Fraction(8, 100) * H,
    ("unemployed", "dead"): Fraction(6, 100) * H,
    ("dead", "unemployed"): Fraction(0),
    ("dead", "employed"): Fraction(0),
}
EMPLOYMENT_STATES = ["employed", "unemployed", "dead"]

# A recurrent pair and nothing else: no state any life leaves for good.
WELL_SICK: Moves = {
    ("well", "sick"): Fraction(1, 100),
    ("sick", "well"): Fraction(1, 5),
}
WELL_SICK_STATES = ["well", "sick"]


def _occupancy_by_hand(
    moves: Moves, states: list[str], start: str
) -> list[dict[str, Fraction]]:
    """Return x[t][s] for t = 0..N: x[t+1][s] = x[t][s]·stay(s) + Σ_r x[t][r]·p(r→s)."""
    lives = {s: Fraction(int(s == start)) for s in states}
    out = [dict(lives)]
    for _ in range(N):
        lives = {
            s: lives[s] * (1 - sum(p for (a, _), p in moves.items() if a == s))
            + sum(lives[a] * p for (a, b), p in moves.items() if b == s)
            for s in states
        }
        out.append(dict(lives))
    return out


def _value_by_hand(
    moves: Moves,
    states: list[str],
    *,
    bop: dict[str, Fraction],
    eop: dict[str, Fraction],
    v: Fraction | float,
) -> list[dict[str, Fraction | float]]:
    """Return W[t][s], the value per life in s at boundary t, folded back from W[N] = 0.

    W[t][s] = bop(s) + v·(eop(s) + stay(s)·W[t+1][s] + Σ_r p(s→r)·W[t+1][r]).
    """
    values: dict[str, Fraction | float] = dict.fromkeys(states, Fraction(0))
    out = [dict(values)]
    for _ in range(N):
        values = {
            s: bop.get(s, 0)
            + v
            * (
                eop.get(s, 0)
                + (1 - sum(p for (a, _), p in moves.items() if a == s)) * values[s]
                + sum(p * values[b] for (a, b), p in moves.items() if a == s)
            )
            for s in states
        }
        out.append(dict(values))
    return out[::-1]


def _frame() -> ActuarialFrame:
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": [1], "benefit": [100.0], "premium": [10.0]})
    )
    return af.projection.set(n_periods=N, steps_per_year=12)


def _graph(name: str, states: list[str], moves: Moves) -> StateGraph:
    g = StateGraph(name, states=states)
    for (src, dst), rate in moves.items():
        g.probability(src, dst, float(rate))
    return g


def _occupancies(states: list[str], moves: Moves, given: str) -> dict[str, list[float]]:
    af = _frame()
    g = _graph("chain", states, moves)
    for state in states:
        setattr(af, f"occ_{state}", g.occupancy(af, state=state, given=given))
    out = af.collect()
    return {state: out[f"occ_{state}"][0].to_list() for state in states}


def _assert_lines(got: list[float], want: Sequence[Fraction | float]) -> None:
    assert len(got) == len(want)
    for t, (one, other) in enumerate(zip(got, want, strict=True)):
        assert math.isfinite(one), t
        assert one == pytest.approx(float(other), abs=TOL), t


def test_zero_rate_moves_out_of_dead_run() -> None:
    """The sheet declares 'dead' -> 'employed' and 'dead' -> 'unemployed' at zero."""
    got = _occupancies(EMPLOYMENT_STATES, EMPLOYMENT, given="employed")
    by_hand = _occupancy_by_hand(EMPLOYMENT, EMPLOYMENT_STATES, "employed")

    at_twelve = {state: got[state][N] for state in EMPLOYMENT_STATES}
    assert at_twelve == pytest.approx(
        {
            "employed": 0.5273361441857025,
            "unemployed": 0.42160446842933175,
            "dead": 0.051059387384965745,
        },
        abs=TOL,
    )
    for state in EMPLOYMENT_STATES:
        _assert_lines(got[state], [lives[state] for lives in by_hand])


def test_a_closed_recurrent_chain_runs() -> None:
    """Well and sick, each leaving only for the other: every life stays in the book."""
    got = _occupancies(WELL_SICK_STATES, WELL_SICK, given="well")
    by_hand = _occupancy_by_hand(WELL_SICK, WELL_SICK_STATES, "well")

    assert {state: got[state][N] for state in WELL_SICK_STATES} == pytest.approx(
        {"well": 0.9551948338586511, "sick": 0.04480516614134885}, abs=TOL
    )
    for t in range(N + 1):
        assert got["well"][t] + got["sick"][t] == pytest.approx(1.0, abs=TOL), t
    for state in WELL_SICK_STATES:
        _assert_lines(got[state], [lives[state] for lives in by_hand])


def test_a_recurrent_pair_beside_an_exit() -> None:
    """'dead' is absorbing, but only 'healthy' reaches it; the pair it feeds stays.

    Starting healthy, lives die or drift into the well-sick pair and stay there.
    Starting well, no life ever reaches 'dead', which holds 0.0 throughout.
    """
    states = ["healthy", "well", "sick", "dead"]
    moves: Moves = {
        ("healthy", "dead"): Fraction(2, 100),
        ("healthy", "well"): Fraction(5, 100),
        **WELL_SICK,
    }
    for given in ("healthy", "well"):
        got = _occupancies(states, moves, given=given)
        by_hand = _occupancy_by_hand(moves, states, given)
        for state in states:
            _assert_lines(got[state], [lives[state] for lives in by_hand])
        for t in range(N + 1):
            assert sum(got[s][t] for s in states) == pytest.approx(1.0, abs=TOL)
    assert got["dead"] == [0.0] * (N + 1)


@pytest.mark.parametrize("rate", [0.0, 0.04])
def test_a_reserve_on_a_chain_with_no_exit(rate: float) -> None:
    """A benefit at the end of each month sick, a premium at the start of a month well.

    The held reserve in each state is that state's lives times the value per
    life there; the value at the start is the value per life starting well;
    the grid's cells sum, period by period, to the held reserve. Undiscounted,
    the hand values are exact fractions.
    """
    af = _frame()
    g = _graph("chain", WELL_SICK_STATES, WELL_SICK)
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    g.collects(
        af.premium, while_in="well", timing="beginning_of_period", name="premium"
    )
    af.held_sick = g.held_reserve(af, state="sick", discount=rate)
    af.held_well = g.held_reserve(af, state="well", discount=rate)
    af.value_at_start = g.reserve(af, given="well", discount=rate)
    af.benefit_paid = g.cashflow(af, "benefit")
    out = af.collect()

    v: Fraction | float = Fraction(1) if rate == 0.0 else (1 + rate) ** (-1 / 12)
    lives = _occupancy_by_hand(WELL_SICK, WELL_SICK_STATES, "well")
    values = _value_by_hand(
        WELL_SICK,
        WELL_SICK_STATES,
        bop={"well": Fraction(-10)},
        eop={"sick": Fraction(100)},
        v=v,
    )
    for state in WELL_SICK_STATES:
        _assert_lines(
            out[f"held_{state}"][0].to_list(),
            [lives[t][state] * values[t][state] for t in range(N + 1)],
        )
    assert out["value_at_start"][0] == pytest.approx(float(values[0]["well"]), abs=TOL)
    _assert_lines(
        out["benefit_paid"][0].to_list(),
        [100 * lives[t]["sick"] for t in range(N)] + [Fraction(0)],
    )

    # The grid lays a row only for a cell a life can reach: none is sick at 0.
    cells = g.grid(af, of="held_sick").filter(pl.col("state") == "sick")
    summed = dict(cells.group_by("period").agg(pl.col("reserve").sum()).iter_rows())
    _assert_lines(
        [summed.get(t, 0.0) for t in range(N + 1)], out["held_sick"][0].to_list()
    )


@pytest.mark.parametrize("ultimate_after", [None, 3])
@pytest.mark.parametrize(("given", "time_in"), [("well", None), ("sick", 2)])
def test_a_clock_on_a_recurrent_state_counts_each_stay_afresh(
    ultimate_after: int | None, given: str, time_in: int | None
) -> None:
    """Recovery at 30% in a claim's first three months, then 10%; lives fall ill again.

    Each return to 'sick' starts its count at 0, so the fold's cells must
    agree with the referee's, whether the clock keeps every count or pools
    from 3 on, for a life starting well and for a claim two months open.
    """
    af = _frame()
    g = StateGraph("chain", states=WELL_SICK_STATES)
    g.clock("sick", ultimate_after=ultimate_after)
    g.probability("well", "sick", 0.01)
    g.probability("sick", "well", when(g.time_in("sick") < 3).then(0.3).otherwise(0.1))
    g.pays(af.benefit, while_in="sick", timing="end_of_period", name="benefit")
    g.collects(
        af.premium, while_in="well", timing="beginning_of_period", name="premium"
    )
    af.lives = g.occupancy(af, state="sick", given=given, time_in=time_in)
    af.held = g.held_reserve(
        af, state="sick", discount=0.04, given=given, time_in=time_in
    )
    out = af.collect()

    def prob(edge: tuple[str, str], _t: int, d: int | None, _e: int | None) -> float:
        if edge == ("well", "sick"):
            return 0.01
        assert d is not None
        return 0.3 if d < 3 else 0.1

    referee = solve(
        RefModel(
            states=tuple(WELL_SICK_STATES),
            clocks={"sick": ultimate_after},
            edges=(("well", "sick"), ("sick", "well")),
            prob=prob,
            horizon=N,
            v=lambda _t: 1.04 ** (-1 / 12),
            sojourns=(
                Sojourn("benefit", "sick", EOP, lambda _t, _d, _e: 100.0),
                Sojourn("premium", "well", BOP, lambda _t, _d, _e: -10.0),
            ),
        ),
        given,
        time_in or 0,
    )
    _assert_lines(out["lives"][0].to_list(), referee.occupancy["sick"])
    # A reserve of a few hundred: its last place is about 6e-14.
    held = [
        paid + collected
        for paid, collected in zip(
            referee.held[("sick", "benefit")],
            referee.held[("sick", "premium")],
            strict=True,
        )
    ]
    got = out["held"][0].to_list()
    assert len(got) == len(held)
    for t, (one, other) in enumerate(zip(got, held, strict=True)):
        assert one == pytest.approx(other, rel=TOL, abs=TOL), t


def test_validate_accepts_a_chain_no_life_leaves_and_compiles_it() -> None:
    """Nothing about a chain with no absorbing state is refused; it has an identity."""
    for states, moves in (
        (EMPLOYMENT_STATES, EMPLOYMENT),
        (WELL_SICK_STATES, WELL_SICK),
    ):
        g = _graph("chain", states, moves)
        g.validate()
        assert not any(g.is_absorbing(state) for state in states)
        assert compile_product(g).fingerprint.startswith("sha256:")


# --- a state left only at a rate of zero ----------------------------------------

# The clock and payment refusals ask one structural question: does a declared
# move leave the state? A declared exit at any rate, zero included, answers
# yes, so a payment while in the state pays as declared -- here the sum
# assured on every dead life, every period. A sheet that means a benefit on
# death leaves the zero-rate move out, or pays on entry.


def _sheet(*, exit_at: float | None) -> tuple[ActuarialFrame, StateGraph]:
    """'employed' -> 'dead' at 1% a month, and 'dead' -> 'employed' if ``exit_at``."""
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1], "sum_assured": [1000.0]}))
    af = af.projection.set(n_periods=N, steps_per_year=12)
    g = StateGraph("sheet", states=["employed", "dead"])
    g.probability("employed", "dead", 0.01)
    if exit_at is not None:
        g.probability("dead", "employed", exit_at)
    g.pays(af.sum_assured, while_in="dead", timing="end_of_period", name="death")
    return af, g


@pytest.mark.parametrize("zero", [0, 0.0], ids=["int", "float"])
def test_a_payment_while_in_a_state_left_at_zero_pays_as_declared(zero: float) -> None:
    """At the end of month t, 1000 on each of the 1 - 0.99^t lives dead at its start."""
    af, g = _sheet(exit_at=zero)
    g.validate()
    af.paid = g.cashflow(af, "death")
    paid = af.collect()["paid"][0].to_list()

    assert paid[:4] == pytest.approx([0.0, 10.0, 19.9, 29.701], abs=TOL)
    _assert_lines(
        paid,
        [1000 * (1 - Fraction(99, 100) ** t) for t in range(N)] + [Fraction(0)],
    )


def test_a_clock_on_a_state_left_at_zero_is_accepted() -> None:
    _, g = _sheet(exit_at=0.0)
    g.clock("dead")
    g.validate()


def test_a_payment_while_in_a_state_no_move_leaves_is_refused() -> None:
    _, g = _sheet(exit_at=None)
    with pytest.raises(ValidationError) as caught:
        g.validate()
    message = str(caught.value)
    assert "'dead' is absorbing (no edge leaves it)" in message
    assert "on=('*', 'dead')" in message


def test_the_change_log_records_that_a_product_need_not_absorb() -> None:
    """Section 17 dropped the absorbing-state requirement; section 14.1 says so."""
    from pathlib import Path

    spec = (
        Path(__file__).resolve().parents[4] / "spec/graph-artifact/v0-preview.md"
    ).read_text()
    log = spec.split("### 14.1 Change log", 1)[1].split("### 14.2", 1)[0]
    entries = [" ".join(entry.split()) for entry in log.split("\n- `v0-preview")[1:]]
    assert [
        entry
        for entry in entries
        if "(section 17)" in entry and "need not have an absorbing state" in entry
    ]
