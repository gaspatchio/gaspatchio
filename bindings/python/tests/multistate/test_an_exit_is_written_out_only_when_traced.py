# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product with many forces out of a state declares in time, and says the same.

An intensity's exit is a probability converted from every force out of its
state, so written out it reads all of them: a state of k exits written out
exit by exit reads each force k times. The fold reads each exit from the
forces laid once, and lowers an exit as written only where a refusal is
traced on it. These tests hold that what the exits as written were read for
is unchanged: the keys the cohorts are told apart on, the columns each input
reads, every refusal, and the answers.
"""

from __future__ import annotations

import datetime
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.frame.lowering.state_graph_spec import STATE_GRAPH_PREFIX
from gaspatchio.multistate import StateGraph

SICK = [f"sick_{i}" for i in range(6)]
EXITS_PER_STATE = 3


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _frame(**extra: list[object]) -> ActuarialFrame:
    book = pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "age": [40, 55, 63],
            "scale": [1.0, 0.8, 1.2],
            "cap": [3, 3, 3],
            **extra,
        }
    )
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=18, frequency="monthly"
    )
    af.attained = af.age + af.month / 12
    return af


def _graph(af: ActuarialFrame, *, orphan: Any = None) -> StateGraph:  # noqa: ANN401
    """Active and six sick states, each left by three forces; one state never entered.

    Each sick state is clocked, pooled after three periods, with a force on its
    clock capped at a column holding 3: the same on the rung, which no tree
    can prove, so its exits are read on its cells, on the cells past the rung
    and, out of the state the lives start in, on the seed lane.
    """
    g = StateGraph("forces", states=["active", *SICK, "recovered", "orphan", "dead"])
    g.intensity("active", "sick_0", 0.05 * af.scale)
    g.intensity("active", "dead", 0.001 * af.attained)
    for i, state in enumerate(SICK):
        g.clock(state, ultimate_after=3)
        on_claim = g.time_in(state).clip(upper_bound=af.cap)
        onward = SICK[i + 1] if i + 1 < len(SICK) else "recovered"
        g.intensity(state, onward, 0.3 + 0.01 * i + 0.02 * on_claim)
        g.intensity(state, "active", 0.2 + 0.005 * af.attained)
        g.intensity(state, "dead", 0.002 * (i + 1) * af.scale)
    g.intensity("orphan", "active", 0.1 if orphan is None else orphan)
    g.intensity("orphan", "dead", 0.01 * af.scale)
    g.pays(10.0, while_in="sick_2", timing="end_of_period", name="benefit")
    g.pays(1.0, on=("*", "dead"), name="death")
    return g


def _valued(af: ActuarialFrame, g: StateGraph, given: str) -> pl.DataFrame:
    start: dict[str, Any] = {"given": given}
    if given in g.clocks:
        start["time_in"] = 1
    for state in g.states:
        af[f"lives_{state}"] = g.occupancy(af, state=state, **start)
    af.cash = g.cashflow(af, "benefit", **start)
    af.value = g.reserve(af, discount=0.03, **start)
    return af.collect().select(
        "policy_id", *(f"lives_{s}" for s in g.states), "cash", "value"
    )


def _args(monkeypatch: pytest.MonkeyPatch, given: str) -> list[Any]:
    seen: list[Any] = []
    run = state_graph_fold._Fold.run  # noqa: SLF001

    def noted(self: Any, cohorts: pl.DataFrame) -> pl.DataFrame:  # noqa: ANN401
        seen.append(self.args)
        return run(self, cohorts)

    monkeypatch.setattr(state_graph_fold._Fold, "run", noted)  # noqa: SLF001
    af = _frame()
    _valued(af, _graph(af), given)
    return seen


def _read(names: list[str]) -> list[str]:
    return [name for name in names if not name.startswith(STATE_GRAPH_PREFIX)]


@pytest.mark.parametrize("given", ["active", "sick_1"])
def test_an_exit_its_forces_are_laid_for_is_written_out_only_when_asked(
    monkeypatch: pytest.MonkeyPatch, given: str
) -> None:
    """Every staged exit waits, and stands in for what it reads as written."""
    valuations = _args(monkeypatch, given)
    assert all(args.deferred for args in valuations)
    for args in valuations:
        staged = {(stage.group, e) for stage in args.stages for e in stage.exits}
        assert set(args.deferred) <= staged

        written = args.written()
        assert not written.deferred
        assert args.written() is written

        as_written = _read(written.kernel().meta.root_names())
        standing_in = _read(args.kernel(as_written=False).meta.root_names())
        assert list(dict.fromkeys(standing_in)) == list(dict.fromkeys(as_written))
        for (source, group, expr), (held, where, stand_in) in zip(
            written.inputs(None), args.inputs(None, as_written=False), strict=True
        ):
            assert (source, group) == (held, where)
            assert set(_read(expr.meta.root_names())) == set(
                _read(stand_in.meta.root_names())
            )


def test_the_answers_are_those_of_the_exits_as_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no exit laid from its forces, every exit is written out and folded so."""
    af = _frame()
    staged = _valued(af, _graph(af), "sick_1")
    monkeypatch.setattr(state_graph_fold._Stager, "_lay", lambda *_, **__: None)  # noqa: SLF001
    monkeypatch.setattr(state_graph_fold._Stager, "_typed", lambda *_, **__: None)  # noqa: SLF001
    af = _frame()
    assert _valued(af, _graph(af), "sick_1").equals(staged)


def test_a_force_out_of_a_state_no_life_reaches_is_refused_as_written() -> None:
    """A text force beside the orphan's other exit is refused by its own move."""
    af = _frame(code=["a", "b", "c"])
    g = _graph(af, orphan=af.code)
    with pytest.raises(
        TypeError, match=r"the rate on 'orphan' -> 'active': the value it reads"
    ) as refused:
        af.lives = g.occupancy(af, state="active")
    assert "-- the column 'code' -- is text," in str(refused.value)


def test_a_force_beside_others_is_refused_by_its_own_move() -> None:
    """The conversion reads every force out of the state; the text one is named."""
    af = _frame(code=["a", "b", "c"])
    g = StateGraph("text", states=["active", "lapsed", "sick", "dead"])
    g.intensity("active", "dead", 0.01 * af.scale)
    g.intensity("active", "lapsed", af.code)
    g.intensity("active", "sick", 0.05 * af.scale)
    with pytest.raises(
        TypeError, match=r"the rate on 'active' -> 'lapsed': the value it reads"
    ) as refused:
        af.lives = g.occupancy(af, state="active")
    assert "-- the column 'code' -- is text," in str(refused.value)


def test_a_move_declared_after_a_read_is_valued_by_the_next() -> None:
    """A product compiled for one read is compiled again once a line is added."""
    af = _frame()
    g = StateGraph("grows", states=["active", "lapsed", "dead"])
    g.probability("active", "dead", 0.01 * af.scale)
    before = g.fingerprint()
    af.lives = g.occupancy(af, state="active")
    assert g.fingerprint() == before
    g.probability("active", "lapsed", 0.05)
    assert g.fingerprint() != before
    af.lives_after = g.occupancy(af, state="active")
    out = af.collect()
    for once, twice, scale in zip(
        out["lives"].to_list(),
        out["lives_after"].to_list(),
        [1.0, 0.8, 1.2],
        strict=True,
    ):
        assert once[1] == pytest.approx(1 - 0.01 * scale)
        assert twice[1] == pytest.approx(1 - 0.01 * scale - 0.05)
