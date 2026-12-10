# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Cohorts a rate does not tell apart are folded with that rate evaluated once.

A book of rating cells differs, cell by cell, only in what some rates read:
here a load on the healthy lives' incidence. Every other rate -- the claim
state's recovery and death on its clock -- reads nothing that differs
between the cells, so it is the same list on every cohort's cells. The fold
evaluates such an input once for the cohorts of one term and lays it beside
each, and folds many of them in one slice. The answers are those of each
cohort evaluated alone, to the bit, on both Polars engines, and a refusal is
said as it was, of the same cohort.
"""

from __future__ import annotations

import datetime
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.multistate import StateGraph

CELLS = 6


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _book(cells: int = CELLS) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": list(range(1, 2 * cells + 1)),
            "load": [1.0 + 0.1 * (i // 2) for i in range(2 * cells)],
            "term": [24, 24] * cells,
            "benefit": [100.0 + i for i in range(2 * cells)],
        }
    )


def _valued(
    book: pl.DataFrame,
    engine: str,
    recovery: Any = None,  # noqa: ANN401
) -> pl.DataFrame:
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )
    af.in_term = when(af.month < af.term).then(1.0).otherwise(0.0)
    g = StateGraph("cells", states=["active", "sick", "dead"])
    g.clock("sick", ultimate_after=6)
    on_claim = g.time_in("sick")
    g.intensity("active", "sick", 0.05 * af.load)
    g.intensity("active", "dead", 0.01 + 0.0 * af.month)
    g.intensity(
        "sick",
        "active",
        recovery if recovery is not None else 0.5 / (1 + on_claim.clip(upper_bound=6)),
    )
    g.intensity("sick", "dead", 0.1 + 0.01 * on_claim.clip(upper_bound=6))
    g.pays(
        af.benefit,
        while_in="sick",
        timing="end_of_period",
        name="benefit",
        pattern=af.in_term,
    )
    g.collects(1.0, while_in="active", timing="beginning_of_period", name="premium")
    af.sick = g.occupancy(af, state="sick")
    af.cash = g.cashflow(af, "benefit")
    af.value = g.reserve(af, given="active", discount=0.03)
    af.held = g.held_reserve(af, state="sick", discount=0.03)
    return af.collect(engine=engine).sort("policy_id")


def _alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(state_graph_fold._Fold, "_shared", lambda *_, **__: None)  # noqa: SLF001


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_the_cells_fold_as_each_alone_to_the_bit(
    engine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[int] = []
    shared = state_graph_fold._Fold._shared  # noqa: SLF001

    def counted(self: Any, *args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        out = shared(self, *args, **kwargs)
        seen.append(0 if out is None else len(out.names))
        return out

    monkeypatch.setattr(state_graph_fold._Fold, "_shared", counted)  # noqa: SLF001
    together = _valued(_book(), engine)
    assert any(seen), "no input was shared"
    _alone(monkeypatch)
    assert together.equals(_valued(_book(), engine))


def test_inputs_the_cells_tell_apart_are_their_own() -> None:
    """The healthy lives' incidence reads the load: no two cells fold alike."""
    out = _valued(_book(), "in-memory")
    sick = [lives[6] for lives in out["sick"].to_list()]
    assert len(set(sick[::2])) == CELLS


def test_a_refusal_in_a_shared_rate_is_said_of_the_same_cohort(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A claim month the table does not hold misses alike, shared or not."""
    table = Table(
        name="recovery_short",
        source=pl.DataFrame({"m": [0, 1, 2], "rate": [0.5, 0.4, 0.3]}),
        dimensions={"m": "m"},
        value="rate",
    )
    g = StateGraph("probe", states=["sick", "dead"])
    g.clock("sick")
    recovery = table.lookup(m=g.time_in("sick"))
    with pytest.raises(pl.exceptions.PolarsError) as shared:
        _valued(_book(), "in-memory", recovery=recovery)
    _alone(monkeypatch)
    with pytest.raises(pl.exceptions.PolarsError) as alone:
        _valued(_book(), "in-memory", recovery=recovery)
    assert str(shared.value) == str(alone.value)


def _a_rate_on_a_key_with_holes(
    load: list[float | None], monkeypatch: pytest.MonkeyPatch, *, alone: bool
) -> pl.DataFrame:
    """Value a book whose load a rate reads, nulls and NaN among its values."""
    if alone:
        _alone(monkeypatch)
    book = pl.DataFrame(
        {
            "policy_id": list(range(1, len(load) + 1)),
            "load": pl.Series(load, dtype=pl.Float64),
        }
    )
    af = ActuarialFrame(book).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=12, frequency="monthly"
    )
    g = StateGraph("holes", states=["active", "sick", "dead"])
    g.clock("sick")
    incidence = (
        when(af.load.is_null())
        .then(0.02)
        .otherwise(when(af.load.is_nan()).then(0.03).otherwise(0.05 * af.load))
    )
    g.intensity("active", "sick", incidence + 0.0 * af.month)
    g.intensity("active", "dead", 0.01 + 0.0 * af.month)
    g.intensity("sick", "active", 0.3 / (1 + g.time_in("sick").clip(upper_bound=6)))
    g.pays(1.0, while_in="sick", timing="end_of_period", name="benefit")
    af.sick = g.occupancy(af, state="sick")
    return af.collect().sort("policy_id")


@pytest.mark.parametrize(
    "load",
    [
        [None, float("nan"), 1.0, None, float("nan"), 1.0],
        [None, None, None],
        [float("nan"), float("nan")],
    ],
    ids=["null-nan-and-a-number", "all-null", "all-nan"],
)
def test_a_key_holding_nulls_and_nans_is_told_apart_as_the_cohorts_are(
    load: list[float | None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A null, a NaN and a number are three cohorts, sharing what they agree on."""
    together = _a_rate_on_a_key_with_holes(load, monkeypatch, alone=False)
    alone = _a_rate_on_a_key_with_holes(load, monkeypatch, alone=True)
    assert together.equals(alone)
    lives = [held[3] for held in together["sick"].to_list()]
    assert len(set(lives)) == len({"null" if v is None else repr(v) for v in load})


def _a_mixed_book(*, missing_class: bool = False) -> pl.DataFrame:
    """Two terms, keys of four types; the load varies in the second term only."""
    rows = 24
    return pl.DataFrame(
        {
            "policy_id": list(range(1, rows + 1)),
            "term": [1] * 8 + [2] * 16,
            "load": [1.0] * 8 + [1.0 + 0.1 * (i % 4) for i in range(16)],
            "cls": ["A", "B"] * 12
            if not missing_class
            else ["A", "B"] * 11 + ["A", "Z"],
            "level": [i % 3 for i in range(rows)],
            "smoker": [i % 5 == 0 for i in range(rows)],
            "age": [40.0 + (i % 6) for i in range(rows)],
            "months": [i % 4 for i in range(rows)],
            "rate": [0.03 + 0.005 * (i % 2) for i in range(rows)],
        }
    )


def _a_mixed_model(
    book: pl.DataFrame, engine: str, monkeypatch: pytest.MonkeyPatch, *, alone: bool
) -> pl.DataFrame:
    """Value ``book`` on cohorts that differ in every way a key can."""
    if alone:
        _alone(monkeypatch)
    classes = Table(
        name="classes_for_shared_inputs",
        source=pl.DataFrame({"cls": ["A", "B"], "scale": [1.0, 1.25]}),
        dimensions={"cls": "cls"},
        value="scale",
    )
    af = ActuarialFrame(book).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_years",
        until_value="term",
        frequency="monthly",
    )
    af.attained = af.age + af.month / 12
    g = StateGraph("mixed", states=["active", "sick", "dead"])
    # The full grid: a rate read at entry differs by when the life entered.
    g.clock("sick")
    on_claim = g.time_in("sick").clip(upper_bound=6)
    age_at_claim = g.at_entry("sick", af.attained, name="age_at_claim")
    g.intensity(
        "active",
        "sick",
        0.02 * af.load * classes.lookup(cls=af["cls"])
        + 0.001 * af.level
        + when(af.smoker).then(0.002).otherwise(0.0),
    )
    g.intensity("active", "dead", 0.01 + 0.0 * af.month)
    g.intensity(
        "sick", "active", 0.3 / (1 + on_claim) / (1 + (age_at_claim - 40) / 100)
    )
    g.intensity("sick", "dead", 0.05 + 0.0 * af.month)
    g.pays(1.0, while_in="sick", timing="end_of_period", name="benefit")
    af.healthy_lives = g.occupancy(af, state="sick")
    af.open_claims = g.reserve(
        af,
        given="sick",
        time_in=af.months,
        entry={"age_at_claim": af.age},
        discount=af.rate,
    )
    return af.collect(engine=engine).sort("policy_id")


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_two_terms_many_slices_seeds_and_a_discount_fold_as_each_alone(
    engine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keys of every type, a seed, a value at entry and a per-policy discount."""
    seen: list[int] = []
    shared = state_graph_fold._Fold._shared  # noqa: SLF001

    def counted(self: Any, *args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        out = shared(self, *args, **kwargs)
        seen.append(0 if out is None else len(out.names))
        return out

    monkeypatch.setattr(state_graph_fold._Fold, "_shared", counted)  # noqa: SLF001
    # More cohorts than one slice holds, whichever budget a group takes.
    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 400)
    monkeypatch.setattr(state_graph_fold, "_SHARED_CELLS_PER_SLICE", 800)
    together = _a_mixed_model(_a_mixed_book(), engine, monkeypatch, alone=False)
    assert any(seen), "no input was shared"
    alone = _a_mixed_model(_a_mixed_book(), engine, monkeypatch, alone=True)
    assert together.equals(alone)


def test_a_refusal_met_while_sharing_is_said_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A class the table does not carry, in a later slice: the same words, cohort."""
    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 400)
    monkeypatch.setattr(state_graph_fold, "_SHARED_CELLS_PER_SLICE", 800)
    book = _a_mixed_book(missing_class=True)
    with pytest.raises(pl.exceptions.PolarsError) as shared:
        _a_mixed_model(book, "in-memory", monkeypatch, alone=False)
    with pytest.raises(pl.exceptions.PolarsError) as alone:
        _a_mixed_model(book, "in-memory", monkeypatch, alone=True)
    assert "'Z'" in str(shared.value), shared.value
    assert str(shared.value) == str(alone.value)


def test_a_rate_reading_across_periods_is_its_row_s_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rate that reads last period's value reads its own row's periods alone.

    Every input is lowered on one row -- a policy's lists over its own cells
    and periods -- so the value on a group's first cohort is the value on any
    slice of it, as it is on any slice the fold has always cut. A shared rate
    that reads across periods is pinned to fold as each cohort alone.
    """

    def valued(*, alone: bool) -> pl.DataFrame:
        if alone:
            _alone(monkeypatch)
        af = ActuarialFrame(_book()).projection.set(
            start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
        )
        af.trend = 1.0 + 0.01 * af.month
        af.trend_before = af.trend.projection.previous_period(fill_value=1.0)
        g = StateGraph("across", states=["active", "sick", "dead"])
        g.clock("sick")
        g.intensity("active", "sick", 0.05 * af.load)
        g.intensity("active", "dead", 0.01 * af.trend_before)
        g.intensity("sick", "active", 0.3 / (1 + g.time_in("sick").clip(upper_bound=6)))
        g.intensity("sick", "dead", 0.02 * af.trend_before)
        af.sick = g.occupancy(af, state="sick")
        return af.collect().sort("policy_id")

    together = valued(alone=False)
    assert together.equals(valued(alone=True))
