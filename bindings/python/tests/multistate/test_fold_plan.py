# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The state-graph fold as a lazy plan, held to the per-cell referee policy by policy.

The product is laid out for the fold by hand here, as the valuation does it
(``gaspatchio.multistate._fold``): these tests hold the plan itself -- its
cohorts, its slices, its join back in row order, the kernel and the pooled
check -- to the referee, which loops over every cell in plain Python.
"""

from __future__ import annotations

import datetime
import math
import numbers
from typing import TYPE_CHECKING

import polars as pl
import pytest
from polars.exceptions import ComputeError

from gaspatchio import _shape, when
from gaspatchio._semantic.ir import Col
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.frame.lowering.state_graph_fold import (
    FoldEdge,
    FoldSpec,
    kernel_kwargs,
    materialise,
    occupancy_column,
)
from gaspatchio.frame.lowering.state_graph_refusal import in_the_fold_s_words
from gaspatchio.frame.lowering.state_graph_spec import fold_columns
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._fold import fold
from tests.multistate import ip_basis
from tests.multistate.collected import collected
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import RefModel, solve
from tests.multistate.test_dlr_declaration import declare

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from gaspatchio import ActuarialFrame
    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.lowering.cell_layout import CellIndex

TOL = 1e-10
COLUMN = "__state_graph_0123456789abcdef_01234567"
IP_STATES = ("active", "disabled", "lapsed", "dead", "off_claim")


def spec_of(
    graph: StateGraph,
    *,
    given: str | None = None,
    time_in: OpNode | None = None,
    entry: Mapping[str, OpNode] | None = None,
    period_years: float | None = None,
) -> FoldSpec:
    """Lay ``graph`` out for the fold by hand, as the valuation does."""
    return FoldSpec(
        name=graph.name,
        states=graph.states,
        clocks=dict(graph.clocks),
        edges=tuple(FoldEdge(e.src, e.dst, e.rate, e.kind) for e in graph.edges),
        entries={name: (spec.state, spec.expr) for name, spec in graph.entries.items()},
        given=given or graph.states[0],
        time_in=time_in,
        seed_entries=dict(entry or {}),
        period_years=period_years,
        column=COLUMN,
    )


def lives(
    af: ActuarialFrame, spec: FoldSpec, *, engine: str = "in-memory"
) -> dict[int, dict[str, list[float]]]:
    """Fold ``spec`` on ``af``; return each policy's lives per state and period."""
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    fields = [
        pl.col(occupancy_column(spec, state)).alias(state) for state in spec.states
    ]
    out = plan.select("policy_id", *fields).collect(engine=engine)
    assert_each_policy_once(out)
    return {
        row["policy_id"]: {s: row[s] for s in spec.states} for row in out.to_dicts()
    }


def assert_each_policy_once(out: pl.DataFrame) -> None:
    """Assert the fold returned each policy once, as a join that fanned out would not.

    Keyed by policy, a second row would silently replace the first.
    """
    twice = out.filter(pl.col("policy_id").is_duplicated())["policy_id"].unique()
    assert twice.is_empty(), (
        f"the fold returned a policy twice: {twice.sort().to_list()}"
    )


def _finite(value: object) -> bool:
    return isinstance(value, numbers.Real) and math.isfinite(value)


def gap(got: Sequence[float], want: Sequence[float]) -> float:
    """Return the largest relative difference, cell by cell.

    A length mismatch is infinite, and so is any cell of either side that is not
    a finite number -- NaN, infinite or missing: ``max`` alone passes over a NaN
    anywhere but the first cell, so a fold gone NaN after month 0 would pass.
    """
    if len(got) != len(want) or not all(map(_finite, (*got, *want))):
        return math.inf
    return max(
        (abs(x - y) / abs(y) if y else abs(x) for x, y in zip(got, want, strict=True)),
        default=0.0,
    )


def test_the_gap_is_infinite_where_a_cell_is_not_a_finite_number() -> None:
    assert gap([1.0, 0.7, 0.5], [1.0, 0.7, 0.5]) == 0.0
    assert gap([1.0, math.nan, 0.5], [1.0, 0.7, 0.5]) == math.inf
    assert gap([1.0, 0.7, 0.5], [1.0, math.nan, 0.5]) == math.inf
    assert gap([1.0, 0.7, math.inf], [1.0, 0.7, math.inf]) == math.inf
    assert gap([1.0, 0.7], [1.0, 0.7, 0.5]) == math.inf


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("fold_plan")


def declare_guarded(af: ActuarialFrame, tables: Mapping[str, Table]) -> StateGraph:
    """Declare the IP product pooled at 24, its select period ``af.select_months``.

    A column the tree cannot read ahead, so the pool is not provable and the
    kernel checks it on the rates' values.
    """
    g = StateGraph("ip", states=list(IP_STATES))
    g.clock("disabled", ultimate_after=ip_basis.SELECT_MONTHS)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    select = tables["select"].lookup(
        age_at_claim=age_at_claim,
        claim_month=on_claim.clip(0, ip_basis.SELECT_MONTHS - 1),
    )
    ultimate = tables["ultimate"].lookup(age=af.attained_age)
    g.probability("active", "disabled", tables["ix"].lookup(age=af.attained_age))
    g.probability("active", "lapsed", tables["wx"].lookup(age=af.attained_age))
    g.probability("active", "dead", tables["qx"].lookup(age=af.attained_age))
    g.probability(
        "disabled",
        "off_claim",
        when(on_claim < af.select_months).then(select).otherwise(ultimate),
    )
    return g


@pytest.mark.parametrize("k", [None, 24])
def test_lives_in_each_state_match_the_referee_policy_by_policy(
    tables: dict[str, Table], k: int | None
) -> None:
    af = projected(policies([55, 60]))
    folded = lives(af, spec_of(declare(af, tables, ultimate_after=k)))
    for pid, age in ((1, 55), (2, 60)):
        ref = solve(ip_ref_model(age, 1.0, k), "active").occupancy
        for state in IP_STATES:
            assert gap(folded[pid][state], ref[state]) <= TOL, (pid, state)


def test_the_plan_is_lazy_and_types_each_column_it_writes(
    tables: dict[str, Table],
) -> None:
    af = projected(policies([55, 60]))
    spec = spec_of(declare(af, tables))
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    assert isinstance(plan, pl.LazyFrame)
    schema = plan.collect_schema()
    assert {name: schema[name] for name in fold_columns(spec)} == fold_columns(spec)
    assert COLUMN not in schema
    # One branch: the fold is one expression over the plan, and nothing is
    # joined back onto a second reading of it.
    explained = plan.explain()
    assert explained.count("python_udf()") == 1, explained
    assert "JOIN" not in explained, explained
    assert "CACHE" not in explained, explained


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_rows_keep_their_order_and_each_cohort_folds_once(
    tables: dict[str, Table], engine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Six policies, two cohorts, in shuffled order."""
    ages = [60, 55, 60, 55, 55, 60]
    af = projected(policies(ages))
    seen: list[int] = []
    run = state_graph_fold._Fold.run  # noqa: SLF001 -- counting the cohorts it receives

    def counting(self: state_graph_fold._Fold, cohorts: pl.DataFrame) -> pl.DataFrame:
        seen.append(cohorts.height)
        return run(self, cohorts)

    monkeypatch.setattr(state_graph_fold._Fold, "run", counting)  # noqa: SLF001
    folded = lives(af, spec_of(declare(af, tables)), engine=engine)
    assert seen == [2]
    assert list(folded) == list(range(1, 7))
    for pid, age in enumerate(ages, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "active").occupancy
        assert gap(folded[pid]["disabled"], ref["disabled"]) <= TOL, pid


def test_folding_a_slice_at_a_time_gives_what_the_whole_cohort_frame_gives(
    tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """One policy per slice, six horizons."""
    af = projected(policies([60, 55, 58, 57, 56, 59]))
    spec = spec_of(declare(af, tables))
    whole = lives(af, spec)
    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 1)
    assert lives(af, spec) == whole
    assert lives(af, spec, engine="streaming") == whole


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_each_valuation_of_a_product_folds_once_however_many_follow_it(
    tables: dict[str, Table], engine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Five valuations of one product, each folded once, each as it is alone.

    Each fold reads the plan the folds before it laid and joins its answer
    back onto that plan, so the plan is read twice; were it not held once,
    every fold would run again for each fold after it -- the first of five,
    eight times.
    """
    discounts = (0.01, 0.02, 0.03, 0.04, 0.05)
    seen: list[str] = []
    run = state_graph_fold._Fold.run  # noqa: SLF001 -- counting the folds it runs

    def counting(self: state_graph_fold._Fold, cohorts: pl.DataFrame) -> pl.DataFrame:
        seen.append(self.spec.column)
        return run(self, cohorts)

    # Before the lines are written: each plan holds the fold it runs.
    monkeypatch.setattr(state_graph_fold._Fold, "run", counting)  # noqa: SLF001
    af = projected(policies([55, 60]))
    g = declare(af, tables)
    for at, discount in enumerate(discounts):
        setattr(af, f"value_{at}", g.reserve(af, given="active", discount=discount))
    together = af.collect(engine=engine)
    assert len(seen) == len(discounts), seen
    assert len(set(seen)) == len(discounts)
    for at, discount in enumerate(discounts):
        alone = projected(policies([55, 60]))
        alone.value = declare(alone, tables).reserve(
            alone, given="active", discount=discount
        )
        assert together[f"value_{at}"].equals(
            alone.collect(engine=engine)["value"].alias(f"value_{at}")
        ), discount


def loaded_ref(age: int, load: float) -> RefModel:
    """Build the referee for one policy of ``loaded``: incidence scaled by ``load``."""

    def prob(edge: tuple[str, str], _t: int, d: int | None, _et: int | None) -> float:
        if edge == ("active", "disabled"):
            return load * 0.002
        if edge == ("active", "dead"):
            return 0.001
        return 0.01 + (d or 0) * 0.0001

    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": None},
        edges=(("active", "disabled"), ("active", "dead"), ("disabled", "dead")),
        prob=prob,
        horizon=(ip_basis.EXPIRY_AGE - age) * 12,
        v=lambda _t: 1.0,
    )


def loaded(af: ActuarialFrame) -> StateGraph:
    """Declare a product whose incidence reads each policy's ``load``."""
    g = StateGraph("loaded", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.load * 0.002)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.01 + g.time_in("disabled") * 0.0001)
    return g


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_slicing_a_horizon_of_several_cohorts_folds_each_policy_as_its_own(
    engine: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Four policies share a horizon in three cohorts; one row per slice."""
    ages = [55, 55, 55, 60, 55]
    loads = [1.0, 2.0, 3.0, 1.5, 2.0]
    af = projected(policies(ages, load=loads))
    spec = spec_of(loaded(af))
    whole = lives(af, spec, engine=engine)
    for pid, (age, load) in enumerate(zip(ages, loads, strict=True), start=1):
        ref = solve(loaded_ref(age, load), "active").occupancy
        for state in spec.states:
            assert gap(whole[pid][state], ref[state]) <= TOL, (pid, state)
    assert whole[1] != whole[2]
    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 1)
    assert lives(af, spec, engine=engine) == whole


CLAIM_STATES = ("active", "disabled", "critically_ill", "dead")


def two_claims(af: ActuarialFrame) -> StateGraph:
    """Declare two claim states clocked alike, each first reached a period in."""
    g = StateGraph("two_claims", states=list(CLAIM_STATES))
    g.clock("disabled")
    g.clock("critically_ill")
    g.probability("active", "disabled", af.issue_age * 0.00004)
    g.probability("active", "critically_ill", 0.001)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", 0.01 + g.time_in("disabled") * 0.0001)
    g.probability("critically_ill", "dead", 0.02 + g.time_in("critically_ill") * 0.0002)
    return g


def two_claims_ref(age: int) -> RefModel:
    """Build the referee for one policy of ``two_claims``."""
    from_active = {"disabled": age * 0.00004, "critically_ill": 0.001, "dead": 0.001}

    def prob(edge: tuple[str, str], _t: int, d: int | None, _et: int | None) -> float:
        src, dst = edge
        if src == "active":
            return from_active[dst]
        if src == "disabled":
            return 0.01 + (d or 0) * 0.0001
        return 0.02 + (d or 0) * 0.0002

    return RefModel(
        states=CLAIM_STATES,
        clocks={"disabled": None, "critically_ill": None},
        edges=(
            ("active", "disabled"),
            ("active", "critically_ill"),
            ("active", "dead"),
            ("disabled", "dead"),
            ("critically_ill", "dead"),
        ),
        prob=prob,
        horizon=(ip_basis.EXPIRY_AGE - age) * 12,
        v=lambda _t: 1.0,
    )


def test_states_clocked_alike_share_one_laying_out_of_their_cells_per_horizon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both claim states ask for the same cells; each horizon lays them out once.

    Nothing is kept once the fold returns: running the plan again lays them
    out again.
    """
    ages = [55, 60]
    af = projected(policies(ages))
    laid: list[int] = []
    grid_cells = state_graph_fold.grid_cells

    def counting(
        horizon: int, ultimate_after: int | None, first: int | None
    ) -> CellIndex:
        laid.append(horizon)
        return grid_cells(horizon, ultimate_after, first)

    monkeypatch.setattr(state_graph_fold, "grid_cells", counting)
    spec = spec_of(two_claims(af))
    folded = lives(af, spec)
    assert sorted(laid) == [60, 120]
    for pid, age in enumerate(ages, start=1):
        ref = solve(two_claims_ref(age), "active").occupancy
        for state in CLAIM_STATES:
            assert gap(folded[pid][state], ref[state]) <= TOL, (pid, state)
    assert lives(af, spec) == folded
    assert sorted(laid) == [60, 60, 120, 120]


def test_a_policy_with_no_periods_answers_the_life_where_it_starts(
    tables: dict[str, Table],
) -> None:
    """The second policy is 65 at valuation, so it runs no period."""
    af = projected(policies([55, 65]))
    folded = lives(af, spec_of(declare(af, tables)))
    assert folded[2] == {
        state: [1.0 if state == "active" else 0.0] for state in IP_STATES
    }
    ref = solve(ip_ref_model(55, 1.0, None), "active").occupancy
    assert gap(folded[1]["active"], ref["active"]) <= TOL


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_policy_the_projection_lays_one_boundary_answers_its_starting_lives(
    tables: dict[str, Table], engine: str
) -> None:
    """The second policy's term is 0, so the projection lays it one boundary.

    Its lives are the life where it starts, as long as its month; the rest of
    the book is valued as it is on its own. (A null term is refused at set(),
    GitHub #189.)
    """
    book = policies([55, 60]).with_columns(term_months=pl.Series([120, 0]))
    af = projected(book)
    folded = lives(af, spec_of(declare(af, tables)), engine=engine)
    months = af._df.select("policy_id", pl.col("month").list.len()).collect()  # noqa: SLF001 -- the frame's plan
    boundaries = dict(months.iter_rows())
    assert boundaries[2] == 1
    for state in IP_STATES:
        assert folded[2][state] == [1.0 if state == "active" else 0.0], state
        assert len(folded[2][state]) == boundaries[2], state
    alone = projected(book.filter(pl.col("policy_id") == 1))
    assert folded[1] == lives(alone, spec_of(declare(alone, tables)), engine=engine)[1]


def test_a_null_a_rate_reads_is_refused_when_the_plan_runs_naming_the_edge() -> None:
    """The second policy's load is missing."""
    af = projected(policies([55, 60], load=[1.0, None]))
    g = StateGraph("loaded", states=["active", "dead"])
    g.probability("active", "dead", af.load * 0.01)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    assert "'active' -> 'dead'" in message, message
    assert "null for one policy" in message, message
    assert "__" not in message, message
    assert "af.load=null" in message, message
    assert "multistate_clock" not in message, message


@pytest.mark.parametrize(
    ("frequency", "years"), [("monthly", 1 / 12), ("quarterly", 0.25)]
)
def test_an_annual_force_converts_on_the_period_the_projection_lays(
    frequency: str, years: float
) -> None:
    af = projected(policies([55]), frequency=frequency)
    g = StateGraph("force", states=["active", "dead"])
    g.intensity("active", "dead", 0.12)
    got = lives(af, spec_of(g, period_years=years))[1]["active"]
    assert gap(got, [math.exp(-0.12 * years * t) for t in range(len(got))]) <= 1e-12


def test_a_force_of_zero_leaves_every_life_where_it_is() -> None:
    af = projected(policies([55]))
    g = StateGraph("waiting", states=["active", "dead"])
    g.intensity("active", "dead", when(af.month < 6).then(0.0).otherwise(0.12))
    got = lives(af, spec_of(g, period_years=1 / 12))[1]["active"]
    assert got[:7] == [1.0] * 7
    assert all(math.isfinite(x) for x in got)


@pytest.mark.parametrize("where", ["unclocked", "grid", "lane"])
def test_a_negative_force_its_sibling_cancels_is_refused_naming_its_edge(
    where: str,
) -> None:
    """Forces ``0.02 - adj`` and ``adj - 0.02`` out of one state total exactly 0.

    A force is never negative. Cancelled by its sibling to a total of 0 it is
    refused all the same, as it is beside any other total, rather than read
    as no one moving.
    """
    af = projected(policies([55, 60], adj=[0.03, 0.06], on_claim=[3, 3]))
    src = "active" if where == "unclocked" else "disabled"
    g = StateGraph("cancelled", states=["active", "disabled", "lapsed", "dead"])
    g.clock("disabled")
    if src == "disabled":
        g.intensity("active", "disabled", 0.1)
        g.intensity("active", "dead", 0.01)
    g.intensity(src, "lapsed", 0.02 - af.adj)
    g.intensity(src, "dead", af.adj - 0.02)
    seeds = {"given": "disabled", "time_in": Col("on_claim")} if where == "lane" else {}
    spec = spec_of(g, period_years=1 / 12, **seeds)  # type: ignore[arg-type]
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    assert f"the rate on '{src}' -> 'lapsed' at t=" in message, message
    assert "multistate_clock" not in message, message
    assert "is an annual force, declared with g.intensity()" in message, message
    assert "(1 - exp(-h H)) λ / H" in message, message
    assert "outside [0, 1]" in message, message
    assert "__" not in message, message


def test_a_pool_the_tree_cannot_prove_is_checked_on_values(
    tables: dict[str, Table],
) -> None:
    """With the select period 24 the pool at 24 is exact, and the check says so."""
    af = projected(policies([55, 60], select_months=[24, 24]))
    folded = lives(af, spec_of(declare_guarded(af, tables)))
    for pid, age in ((1, 55), (2, 60)):
        ref = solve(ip_ref_model(age, 1.0, 24), "active").occupancy
        assert gap(folded[pid]["disabled"], ref["disabled"]) <= TOL, pid


def test_a_pool_its_rates_do_not_stand_for_is_refused_when_the_plan_runs(
    tables: dict[str, Table],
) -> None:
    """With the select period 30, pooling at 24 hides six months of select rates."""
    af = projected(policies([55, 60], select_months=[30, 30]))
    plan = materialise(af._df, frame=af, spec=spec_of(declare_guarded(af, tables)))  # noqa: SLF001
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert "'disabled' pools every life 24 or more periods" in message, message
    assert "'disabled' -> 'off_claim'" in message, message
    assert "-- the pooled rung --" in message, message
    assert "The rate on 'disabled' -> 'off_claim' is not" in message, message
    assert "cap the periods in the state at 24" in message, message
    assert "multistate_clock" not in message, message
    assert "__" not in message, message
    cap = "For 'disabled' that cap is g.time_in('disabled').clip(upper_bound=24)."
    assert cap in message, message
    assert "af.select_months=30" in message, message


def test_a_table_that_stops_at_the_rung_is_refused_naming_the_pool_and_cap() -> None:
    """Termination by months on claim, 0 to 24, month 24 the ultimate rate.

    Pooled at 24, the rung reads month 24, but the uncapped count is not proved
    to pool, so the check reads months past it, which the table does not hold.
    """
    af = projected(policies([55]))
    ctr = Table(
        name="fold_plan_ctr_0_to_24",
        source=pl.DataFrame(
            {
                "m": list(range(25)),
                "q": [0.02 + 0.25 * math.exp(-m / 5) for m in range(24)] + [0.01],
            }
        ),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("claims", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=24)
    g.probability("active", "disabled", 0.01)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", ctr.lookup(m=g.time_in("disabled")))
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    first = message.splitlines()[0]
    assert first.startswith(
        "StateGraph 'claims': the rate on 'disabled' -> 'dead' past the rung pooled "
        "at 24: Lookup on table 'fold_plan_ctr_0_to_24' has missing keys"
    ), message
    assert "ultimate_after=24" in message, message
    assert "g.time_in('disabled').clip(upper_bound=24)" in message, message
    assert "on_missing" not in message, message
    assert "__" not in message, message


def test_a_claim_open_at_valuation_runs_off_on_its_seed_lane(
    tables: dict[str, Table],
) -> None:
    claims = [(40, 0), (40, 12), (52, 30), (60, 3)]
    book = policies(
        [age for age, _ in claims],
        months_on_claim=[d for _, d in claims],
        age_at_claim=[age + (-d) // 12 for age, d in claims],
    )
    af = projected(book)
    spec = spec_of(
        declare(af, tables),
        given="disabled",
        time_in=Col("months_on_claim"),
        entry={"age_at_claim": Col("age_at_claim")},
    )
    folded = lives(af, spec)
    for pid, (age, d) in enumerate(claims, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "disabled", d).occupancy
        for state in IP_STATES:
            assert gap(folded[pid][state], ref[state]) <= TOL, (pid, state)


def test_a_life_starting_in_a_clocked_state_with_no_time_in_it_starts_at_zero() -> None:
    """With no time in the state given, the lane counts from 0, as a stated 0 does."""
    af = projected(policies([55, 60], zero=[0, 0]))
    by_month = Table(
        name="fold_plan_by_month",
        source=pl.DataFrame(
            {"m": list(range(121)), "q": [0.01 + m / 2000 for m in range(121)]}
        ),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("claim", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability(
        "disabled", "dead", by_month.lookup(m=g.time_in("disabled").clip(0, 120))
    )
    stated = lives(af, spec_of(g, time_in=Col("zero")))
    assert lives(af, spec_of(g)) == stated
    assert stated[1]["disabled"][:3] == pytest.approx([1.0, 0.99, 0.99 * (1 - 0.0105)])


def test_values_at_entry_seed_a_lane_with_no_time_in_given(
    tables: dict[str, Table],
) -> None:
    """A claim's age at entry is staged whether or not its months are given."""
    claims = [(40, 0), (60, 0)]
    book = policies(
        [age for age, _ in claims],
        months_on_claim=[d for _, d in claims],
        age_at_claim=[age for age, _ in claims],
    )
    af = projected(book)
    graph = declare(af, tables)
    entry: dict[str, OpNode] = {"age_at_claim": Col("age_at_claim")}
    unstated = lives(af, spec_of(graph, given="disabled", entry=entry))
    stated = spec_of(
        graph, given="disabled", time_in=Col("months_on_claim"), entry=entry
    )
    assert unstated == lives(af, stated)
    for pid, (age, d) in enumerate(claims, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "disabled", d).occupancy
        assert gap(unstated[pid]["disabled"], ref["disabled"]) <= TOL, pid


# Open claims whose seed lane passes the rung pooled at 24: 20 months on claim
# crosses it at the fourth period, 30 starts past it.
OPEN_CLAIMS = [(50, 20), (52, 30)]


def open_claims(select_months: int) -> ActuarialFrame:
    """Project the open claims, each life's select period ``select_months``."""
    return projected(
        policies(
            [age for age, _ in OPEN_CLAIMS],
            months_on_claim=[d for _, d in OPEN_CLAIMS],
            age_at_claim=[age + (-d) // 12 for age, d in OPEN_CLAIMS],
            select_months=[select_months] * len(OPEN_CLAIMS),
        )
    )


def on_claim_spec(af: ActuarialFrame, tables: Mapping[str, Table]) -> FoldSpec:
    """Lay the guarded product out for lives that start on claim."""
    return spec_of(
        declare_guarded(af, tables),
        given="disabled",
        time_in=Col("months_on_claim"),
        entry={"age_at_claim": Col("age_at_claim")},
    )


def test_a_pool_the_tree_cannot_prove_is_checked_on_the_seed_lane(
    tables: dict[str, Table],
) -> None:
    """With the select period 24 a claim's lane past the rung reads the rung's rate."""
    af = open_claims(24)
    folded = lives(af, on_claim_spec(af, tables))
    for pid, (age, d) in enumerate(OPEN_CLAIMS, start=1):
        ref = solve(ip_ref_model(age, 1.0, 24), "disabled", d).occupancy
        for state in IP_STATES:
            assert gap(folded[pid][state], ref[state]) <= TOL, (pid, state)


def test_a_pool_its_lane_rates_do_not_stand_for_is_refused_naming_the_lane(
    tables: dict[str, Table],
) -> None:
    """With the select period 30 a lane past the rung still reads select rates."""
    af = open_claims(30)
    plan = materialise(af._df, frame=af, spec=on_claim_spec(af, tables))  # noqa: SLF001
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    assert "on the seed lane" in message, message
    assert "'disabled' -> 'off_claim'" in message, message
    assert "__" not in message, message
    assert "time_in=" in message, message
    assert "multistate_clock" not in message, message


def test_a_rate_where_no_life_can_reach_is_never_read() -> None:
    """A table covering only the months a life can be on claim is enough."""
    af = projected(policies([60]))
    horizon = 60
    reachable = Table(
        name="fold_plan_reachable",
        source=pl.DataFrame(
            {"m": list(range(horizon - 1)), "q": [0.05] * (horizon - 1)}
        ),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("reach", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("disabled", "dead", reachable.lookup(m=g.time_in("disabled")))
    got = lives(af, spec_of(g))[1]
    assert len(got["disabled"]) == horizon + 1
    assert sum(got[s][-1] for s in g.states) == pytest.approx(1.0, abs=1e-12)


# Claims open at valuation, on a product with no way back into active: issue age
# and months on claim. A claim's age at claim is its age less a year.
NO_RETURN_CLAIMS = [(55, 3), (60, 10)]


def at_claim_ages(ages: Sequence[int], *, name: str, months: int = 200) -> Table:
    """Termination by age at claim and months on claim, 0.02 throughout.

    It holds only the ages ``ages`` at claim, not the claimants' ages now.
    """
    return Table(
        name=name,
        source=pl.DataFrame(
            [{"age": a, "m": m, "q": 0.02} for a in ages for m in range(months)]
        ),
        dimensions={"age": "age", "m": "m"},
        value="q",
    )


def no_return(active_rate: object, ultimate_after: int | None) -> StateGraph:
    """Declare claims that end only in death, the active rate as given."""
    g = StateGraph("no_return", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=ultimate_after)
    g.probability("active", "disabled", active_rate)  # type: ignore[arg-type]
    g.probability("active", "dead", 0.001)
    return g


@pytest.mark.parametrize("what", ["null", "table_stops"])
def test_a_rate_out_of_a_state_no_life_reaches_is_never_read(what: str) -> None:
    """No claim ever returns to active, so nothing an active rate reads is read.

    A load missing for every claim, or an incidence table that stops below the
    claimants' ages, values the claims as a constant 0.02 a month says:
    ``0.98 ** t`` still on claim.
    """
    ages = [age for age, _ in NO_RETURN_CLAIMS]
    af = projected(
        policies(
            ages,
            load=[None, None],
            months_on_claim=[d for _, d in NO_RETURN_CLAIMS],
        )
    )
    to_50 = Table(
        name="fold_plan_ix_to_50",
        source=pl.DataFrame({"age": list(range(18, 51)), "ix": [0.001] * 33}),
        dimensions={"age": "age"},
        value="ix",
    )
    rate = af.load * 0.01 if what == "null" else to_50.lookup(age=af.attained_age)
    g = no_return(rate, None)
    g.probability("disabled", "dead", 0.02)
    got = lives(af, spec_of(g, given="disabled", time_in=Col("months_on_claim")))
    for pid, age in enumerate(ages, start=1):
        periods = (ip_basis.EXPIRY_AGE - age) * 12
        assert gap(got[pid]["disabled"], [0.98**t for t in range(periods + 1)]) <= TOL
        assert not any(got[pid]["active"]), pid


@pytest.mark.parametrize("ultimate_after", [None, 24], ids=["full_grid", "pooled"])
def test_a_clocked_state_no_life_returns_to_is_never_read(
    ultimate_after: int | None,
) -> None:
    """Open claims with no way back: the claims' own grid is never reached.

    The table holds the claims' ages at claim, not their ages now, which a cell
    no life reaches would read as an age at claim. Pooled at 24, a rate keyed
    on the uncapped months is not provable, so its cells past the rung are sent
    too, and are as unread.
    """
    ages = [age for age, _ in NO_RETURN_CLAIMS]
    af = projected(
        policies(
            ages,
            months_on_claim=[d for _, d in NO_RETURN_CLAIMS],
            age_at_claim=[age - 1 for age in ages],
        )
    )
    termination = at_claim_ages([age - 1 for age in ages], name="fold_plan_at_claim")
    g = no_return(0.01, ultimate_after)
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability(
        "disabled",
        "dead",
        termination.lookup(age=age_at_claim, m=g.time_in("disabled")),
    )
    spec = spec_of(
        g,
        given="disabled",
        time_in=Col("months_on_claim"),
        entry={"age_at_claim": Col("age_at_claim")},
    )
    got = lives(af, spec)
    for pid, age in enumerate(ages, start=1):
        periods = (ip_basis.EXPIRY_AGE - age) * 12
        assert gap(got[pid]["disabled"], [0.98**t for t in range(periods + 1)]) <= TOL


def ill_and_dead(active: list[float], ill_rate: Sequence[float]) -> list[float]:
    """Return lives ill by hand: in at 0.1 a period from active, out at ``ill_rate``."""
    ill = [0.0]
    for t, rate in enumerate(ill_rate):
        ill.append(ill[-1] * (1 - rate) + active[t] * 0.1)
    return ill


def test_a_rate_out_of_a_state_reached_later_is_read_from_then_on() -> None:
    """'ill' is first reachable at period 1, so its rate at period 0 is never read.

    A rate missing at period 0 is answered; one missing at period 2, where a
    life is ill, is refused by its edge.
    """
    af = projected(policies([55]))
    af.r = when(af.month == 0).then(None).otherwise(0.05 + 0.0 * af.month)
    af.late = when(af.month == 2).then(None).otherwise(0.05 + 0.0 * af.month)
    g = StateGraph("later", states=["active", "ill", "dead"])
    g.probability("active", "ill", 0.1)
    g.probability("active", "dead", 0.01)
    g.probability("ill", "dead", af.r)
    got = lives(af, spec_of(g))[1]
    periods = len(got["ill"]) - 1
    active = [0.89**t for t in range(periods + 1)]
    assert gap(got["active"], active) <= TOL
    assert gap(got["ill"], ill_and_dead(active, [0.05] * periods)) <= TOL
    g = StateGraph("later", states=["active", "ill", "dead"])
    g.probability("active", "ill", 0.1)
    g.probability("active", "dead", 0.01)
    g.probability("ill", "dead", af.late)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert "'ill' -> 'dead'" in message, message
    assert "null for one policy" in message, message


@pytest.mark.parametrize("clocked", [False, True], ids=["unclocked", "clocked"])
def test_a_state_reached_only_after_a_policys_last_period_is_never_read(
    clocked: bool,  # noqa: FBT001 -- the parametrised case
) -> None:
    """A month of cover at 64 beside two years at 40: 'ill' is first reached at 1.

    The policy of one period never reaches 'ill', so its rate there -- missing,
    or read from a table that stops at 63 -- is never read; the other policy
    is valued as it is alone.
    """
    book = policies([40, 64]).with_columns(term_months=pl.Series([24, 1]))
    af = projected(book)
    g = StateGraph("brief", states=["active", "ill", "dead"])
    g.probability("active", "ill", 0.1)
    g.probability("active", "dead", 0.01)
    if clocked:
        g.clock("ill")
        to_63 = at_claim_ages(list(range(18, 64)), name="fold_plan_to_63")
        g.probability(
            "ill", "dead", to_63.lookup(age=af.attained_age, m=g.time_in("ill"))
        )
    else:
        af.r = when(af.attained_age >= 64).then(None).otherwise(0.02 + 0.0 * af.month)
        g.probability("ill", "dead", af.r)
    got = lives(af, spec_of(g))
    for pid, periods in ((1, 24), (2, 1)):
        active = [0.89**t for t in range(periods + 1)]
        assert gap(got[pid]["active"], active) <= TOL, pid
        assert gap(got[pid]["ill"], ill_and_dead(active, [0.02] * periods)) <= TOL, pid


@pytest.mark.parametrize(
    "shift", [None, 2, -1], ids=["never", "two periods late", "a period early"]
)
@pytest.mark.parametrize("clocked", [False, True], ids=["unclocked", "clocked"])
def test_a_reach_the_plan_and_the_kernel_disagree_on_is_refused_as_a_fault(
    monkeypatch: pytest.MonkeyPatch,
    clocked: bool,  # noqa: FBT001 -- the parametrised case
    shift: int | None,
) -> None:
    """'ill' is first reached at period 1; a plan that laid it out otherwise is refused.

    Laid out as never reached, or as reached two periods late, the cells of
    'ill' a life does reach would hold rates laid out for other cells: with a
    rate that moves by period, answered wrongly rather than refused. Laid out
    a period early, a rate would be evaluated where no life is. The kernel
    walks the edges itself and refuses the disagreement as a fault in the
    plan, naming the state and both first periods, before it reads a cell.
    """
    af = projected(policies([55]))
    af.q = 0.001 + af.month * 0.002
    g = StateGraph("disagree", states=["active", "ill", "dead"])
    if clocked:
        g.clock("ill")
    g.probability("active", "ill", 0.2)
    g.probability("ill", "dead", (af.q + 0.0 * g.time_in("ill")) if clocked else af.q)
    first_periods = state_graph_fold.first_periods

    def misread(*args: object, **kwargs: object) -> dict[str, int | None]:
        first = first_periods(*args, **kwargs)  # type: ignore[arg-type]
        ill = first["ill"]
        assert ill is not None
        return {**first, "ill": None if shift is None else ill + shift}

    monkeypatch.setattr(state_graph_fold, "first_periods", misread)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    said = "at no period" if shift is None else f"from period {1 + shift}"
    assert "internal invariant violation" in message, message
    assert f"expects a life on the grid of 'ill' {said}," in message, message
    assert "bring one there from period 1" in message, message


def test_the_kernel_is_sent_each_states_first_period_as_the_plan_lays_it_out(
    tables: dict[str, Table],
) -> None:
    """Active lives reach 'disabled', 'lapsed' and 'dead' a period in, 'off_claim' two.

    Claims open at valuation start on the seed lane, and no edge leads back
    into 'disabled', so its grid is never reached, nor is any state but
    'off_claim', a period in.
    """
    af = projected(policies([55]))
    g = declare(af, tables)
    assert kernel_kwargs(spec_of(g))["first_periods"] == [0, 1, 1, 1, 2]
    open_claims = spec_of(g, given="disabled")
    assert kernel_kwargs(open_claims)["first_periods"] == [None, None, None, None, 1]


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_rate_whose_table_misses_where_a_life_reaches_names_the_key_as_written(
    engine: str,
) -> None:
    """The table covers 30 months on claim; a life is on claim up to 58 months."""
    af = projected(policies([60]))
    short = Table(
        name="fold_plan_short",
        source=pl.DataFrame({"m": list(range(30)), "q": [0.05] * 30}),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("short", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.1)
    g.probability("disabled", "dead", short.lookup(m=g.time_in("disabled")))
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect(engine=engine)
    message = str(caught.value)
    assert "__" not in message, message
    assert message.startswith(
        "StateGraph 'short': the rate on 'disabled' -> 'dead': Lookup on table "
        "'fold_plan_short'"
    ), message
    assert "for key column 'g.time_in('disabled')'" in message, message
    assert "The table's 'm' runs to 29." in message, message
    assert "g.time_in('disabled').clip(upper_bound=29)" in message, message
    assert "on_missing" not in message, message
    assert "af.num_proj_months=61" in message, message


# Each state's exits, in the order the fold lowers them: the fingerprint's.
EXITS = {"active": ("dead", "disabled"), "disabled": ("active", "dead")}


@pytest.mark.parametrize(
    "held", [0, 1], ids=["on the exit lowered first", "on the exit lowered last"]
)
@pytest.mark.parametrize("kind", ["probability", "intensity"])
@pytest.mark.parametrize("src", ["active", "disabled"], ids=["unclocked", "clocked"])
def test_a_rate_that_is_text_is_refused_when_the_plan_is_built_naming_the_edge(
    src: str, kind: str, held: int
) -> None:
    """Read as a number, the text "0.01" would be a rate the model never wrote.

    An intensity is converted with every force out of its state, so the exit
    lowered first reads the text on the exit lowered last as well: either way
    the refusal names the edge the text is on, not a sum the model never wrote.
    """
    af = projected(policies([55], code=["0.01"]))
    g = StateGraph("coded", states=["active", "disabled", "dead"])
    g.clock("disabled")
    declared = g.probability if kind == "probability" else g.intensity
    dst = EXITS[src][held]
    for state, exits in EXITS.items():
        for to in exits:
            declared(state, to, af.code if (state, to) == (src, dst) else 0.01)
    spec = spec_of(g, period_years=1 / 12 if kind == "intensity" else None)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith(f"the rate on '{src}' -> '{dst}': "), message
    assert "-- the column 'code' -- is text," in message, message
    assert "__" not in message, message


@pytest.mark.parametrize(
    "waiting",
    [datetime.timedelta(days=90), datetime.timedelta(0)],
    ids=["ninety days", "zero"],
)
@pytest.mark.parametrize(
    "held", [0, 1], ids=["on the exit lowered first", "on the exit lowered last"]
)
@pytest.mark.parametrize("kind", ["probability", "intensity"])
@pytest.mark.parametrize("src", ["active", "disabled"], ids=["unclocked", "clocked"])
def test_a_rate_that_is_a_duration_is_refused_when_the_plan_is_built_naming_the_edge(
    src: str, kind: str, held: int, waiting: datetime.timedelta
) -> None:
    """Read as a number, ninety days would be its count of microseconds.

    A duration of zero is refused too: read as a number it would be a rate of
    0, a move the model never wrote as one. The move keys the rate on the
    count of days, never the count as the rate: followed through a column as
    the rate, 90 days would be a force of 90 a year.
    """
    af = projected(policies([55], waiting=[waiting]))
    g = StateGraph("waited", states=["active", "disabled", "dead"])
    g.clock("disabled")
    declared = g.probability if kind == "probability" else g.intensity
    dst = EXITS[src][held]
    for state, exits in EXITS.items():
        for to in exits:
            declared(state, to, af.waiting if (state, to) == (src, dst) else 0.01)
    spec = spec_of(g, period_years=1 / 12 if kind == "intensity" else None)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith(f"the rate on '{src}' -> '{dst}': "), message
    assert "-- the column 'waiting' -- is a duration," in message, message
    assert "A length of time is not a rate, and no count of one is." in message
    assert "af.waiting_days = af.waiting.polars_native().dt.total_days()" in message
    assert "such as table.lookup(key=af.waiting_days):" in message, message
    assert "over that" not in message, message
    assert "__" not in message, message


def test_an_error_polars_raises_in_the_fold_names_the_product() -> None:
    """A rate read from a list of lists, one per period, fails in Polars' words."""
    af = projected(policies([55], nested=[[[0.01]] * 121]))
    g = StateGraph("nested", states=["active", "dead"])
    g.probability("active", "dead", af.nested)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(pl.exceptions.InvalidOperationError) as caught:
        collected(plan)
    message = str(caught.value)
    assert message.startswith(
        "StateGraph 'nested': the rate on 'active' -> 'dead': "
    ), message
    assert "__" not in message, message


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_list_too_short_for_the_projection_is_refused_in_the_models_words(
    engine: str,
) -> None:
    """Five values beside a projection of 121 boundaries: no period past 4 is held."""
    af = projected(policies([55], short=[[0.01] * 5]))
    g = StateGraph("shortlist", states=["active", "dead"])
    g.probability("active", "dead", af.short)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(pl.exceptions.ShapeError) as caught:
        collected(plan, engine=engine)
    message = str(caught.value)
    assert message.startswith("StateGraph 'shortlist': af.short holds 5 values"), (
        message
    )
    assert "121 boundaries" in message, message
    assert "__" not in message, message


@pytest.mark.parametrize("mode", ["enhanced", "off"])
@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_refusal_the_fold_raises_reaches_the_model_in_the_fold_s_words(
    engine: str, mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The frame's collect says what the fold raised, and nothing beneath it.

    The fold runs inside an expression of the plan, and the in-memory engine
    raises an error from one again with the expression written beneath it, by
    the fold's working columns. The frame cuts that back under every error
    mode, as the streaming engine raises it.
    """
    monkeypatch.setenv("AF_ERROR_MODE", mode)
    af = projected(policies([55], short=[[0.01] * 5]))
    g = StateGraph("shortlist", states=["active", "dead"])
    g.probability("active", "dead", af.short)
    af.lives = g.occupancy(af, state="active")
    alone = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(pl.exceptions.ShapeError) as said:
        collected(alone, engine="streaming")
    with pytest.raises(pl.exceptions.ShapeError) as caught:
        af.collect(engine=engine)
    assert str(caught.value) == str(said.value)
    assert "This error occurred" not in str(caught.value), str(caught.value)


def test_an_error_the_fold_did_not_raise_keeps_what_the_engine_wrote() -> None:
    """Only the fold's own words are cut back; any other error is left whole."""
    written = "something else\n\nThis error occurred in the following expression:\n\tx"
    error = pl.exceptions.ComputeError(written)
    in_the_fold_s_words(error)
    assert str(error) == written


def test_each_valuation_is_one_expression_the_plan_holds_once(
    tables: dict[str, Table],
) -> None:
    """Six valuations, six folds: no fold is laid beside a second reading of the plan.

    A fold joined back onto the plan it read its cohorts from read that plan
    twice, so each fold doubled the plan the next one read, and typing it --
    as each line assigned does -- grew as 2**n.
    """
    af = projected(policies([55, 60]))
    g = declare(af, tables)
    for at in range(6):
        setattr(af, f"v{at}", g.reserve(af, given="active", discount=0.01 * (at + 1)))
    plan = af._df  # noqa: SLF001 -- the frame's plan
    assert plan is not None
    written = plan.explain(optimized=False)
    assert written.count("python_udf()") == 6, written
    assert "JOIN" not in written, written


def test_a_valuation_no_line_reads_is_not_folded(tables: dict[str, Table]) -> None:
    """A selection above the folds keeps only the fold whose columns it reads."""
    af = projected(policies([55, 60]))
    g = declare(af, tables)
    af.kept = g.reserve(af, given="active", discount=0.01)
    af.dropped = g.reserve(af, given="active", discount=0.02)
    plan = af._df  # noqa: SLF001 -- the frame's plan
    assert plan is not None
    explained = plan.select("policy_id", "kept").explain()
    assert explained.count("python_udf()") == 1, explained


def test_nothing_is_collected_while_the_plan_is_built(
    tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Building the plan reads schemas only; the frame's rows are read when it runs."""
    af = open_claims(24)
    spec = on_claim_spec(af, tables)
    calls: list[str] = []

    def refused(*_args: object, **_kwargs: object) -> None:
        calls.append("collect")

    monkeypatch.setattr(pl.LazyFrame, "collect", refused)
    monkeypatch.setattr(pl, "collect_all", refused)
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    assert isinstance(plan, pl.LazyFrame)
    assert calls == []


def test_an_empty_book_folds_to_no_rows(tables: dict[str, Table]) -> None:
    af = projected(policies([55]))
    spec = spec_of(declare(af, tables))
    plan = materialise(af._df.filter(pl.lit(value=False)), frame=af, spec=spec)  # noqa: SLF001
    out = plan.collect()
    assert out.height == 0
    assert {name: out.schema[name] for name in fold_columns(spec)} == fold_columns(spec)


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_lookup_that_misses_in_a_rate_names_the_edge_and_finds_the_policies(
    engine: str,
) -> None:
    """Three policies of one horizon, one of an occupation class the table lacks.

    The lookup's own refusal names the table and the key, but neither the rate
    it is in nor the policies: the batch it was handed is not the frame. The
    fold names the rate, and halves the cohorts down to the one it refuses,
    said by the value the model would filter the frame on. A fill on a miss
    would value a rate the basis never wrote, so none is offered.
    """
    af = projected(policies([60, 60, 60], occ=["A", "B", "C"]))
    by_class = Table(
        name="fold_plan_by_class",
        source=pl.DataFrame({"occ": ["A", "B"], "q": [0.001, 0.002]}),
        dimensions={"occ": "occ"},
        value="q",
    )
    g = StateGraph("classed", states=["active", "dead"])
    g.probability("active", "dead", by_class.lookup(occ=af.occ))
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect(engine=engine)
    message = str(caught.value)
    assert message.splitlines()[0] == (
        "StateGraph 'classed': the rate on 'active' -> 'dead': Lookup on table "
        "'fold_plan_by_class' has missing keys (or NaN-valued entries) for key "
        "column 'occ'."
    ), message
    assert "af.occ='C'" in message, message
    assert "af.occ='A'" not in message, message
    assert "af.occ='B'" not in message, message
    assert 'Keys it missed (first 3 distinct): (occ="C").' in message, message
    assert "on_missing" not in message, message
    assert "__" not in message, message
    assert "multistate_clock" not in message, message


def test_one_policy_a_rate_cannot_read_is_found_among_its_horizon_by_its_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Four policies of one horizon folded in one slice, the third with no load.

    The kernel refuses the null by the rate's edge, for one policy of the
    batch it was handed, and cannot say which. The fold halves the slice down
    to the cohort it refuses and says its values; folded a cohort at a time,
    it says the same.
    """
    af = projected(policies([50, 50, 50, 50], load=[1.0, 2.0, None, 1.5]))
    g = StateGraph("loaded", states=["active", "dead"])
    g.probability("active", "dead", 0.00002 * af.issue_age * af.load)

    def refused() -> str:
        plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
        with pytest.raises(ComputeError) as caught:
            collected(plan)
        return str(caught.value)

    whole = refused()
    assert whole.splitlines()[0] == (
        "StateGraph 'loaded': a value of the rate on 'active' -> 'dead' is null for "
        "one policy"
    ), whole
    assert "af.issue_age=50" in whole, whole
    assert "af.load=null" in whole, whole
    assert "af.load=1.0" not in whole, whole
    assert "No frame row is named" not in whole, whole
    assert "__" not in whole, whole
    monkeypatch.setattr(state_graph_fold, "_CELLS_PER_SLICE", 1)
    assert refused() == whole


def test_another_plugins_refusal_in_a_rate_names_the_rate_and_the_policies() -> None:
    """A clip's bound read per policy is null for one of two claims of one horizon.

    The clip's own refusal names neither the product nor the rate it is in.
    """
    af = projected(policies([55, 55], cap=[12.0, None]))
    g = StateGraph("capped", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability(
        "disabled",
        "dead",
        0.001 * (g.time_in("disabled") * 1.0).clip(upper_bound=af.cap),
    )
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    assert message.splitlines()[0] == (
        "StateGraph 'capped': the rate on 'disabled' -> 'dead': the upper bound of a "
        "clip is null for one policy"
    ), message
    assert "af.cap=null" in message, message
    assert "__" not in message, message


def test_a_table_on_the_clock_that_stops_short_on_the_lane_offers_the_cap() -> None:
    """Claims open 3 and 25 months, a table of months on claim 0 to 39.

    On the seed lane the count passes the table's last row. The fold names the
    lane, offers the cap where the table stops -- if the rate is the same from
    there on -- and finds the claim by its time_in=, as the valuation passed it.
    """
    af = projected(policies([55, 55], months_on_claim=[3, 25]))
    to_39 = Table(
        name="fold_plan_to_39",
        source=pl.DataFrame({"m": list(range(40)), "q": [0.02] * 40}),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("open", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability("disabled", "dead", to_39.lookup(m=g.time_in("disabled")))
    spec = spec_of(g, given="disabled", time_in=Col("months_on_claim"))
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    assert message.startswith(
        "StateGraph 'open': the rate on 'disabled' -> 'dead' on the seed lane: Lookup "
        "on table 'fold_plan_to_39'"
    ), message
    assert "the rate is the same from 39 periods on" in message, message
    assert "g.time_in('disabled').clip(upper_bound=39)" in message, message
    assert "time_in=3 (as passed with time_in=)" in message, message
    assert "__" not in message, message


@pytest.mark.parametrize("where", ["grid", "lane"])
def test_a_value_at_entry_a_lookup_misses_is_named_as_the_model_passed_it(
    where: str,
) -> None:
    """An age at claim the table lacks: fixed at entry on the grid, seeded on the lane.

    On the cells the key is the value at entry the product declares. On the
    seed lane it is the value the valuation passed with entry=, and the claim
    is found by it.
    """
    if where == "grid":
        af = projected(policies([55, 59]))
    else:
        af = projected(
            policies([55, 55], age_at_claim=[50, 17], months_on_claim=[3, 4])
        )
    to_59 = Table(
        name="fold_plan_ages_18_to_59",
        source=pl.DataFrame({"a": list(range(18, 60)), "q": [0.02] * 42}),
        dimensions={"a": "a"},
        value="q",
    )
    g = StateGraph("entered", states=["active", "disabled", "dead"])
    g.clock("disabled")
    at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "dead", to_59.lookup(a=at_claim))
    seeds = (
        {}
        if where == "grid"
        else {
            "given": "disabled",
            "time_in": Col("months_on_claim"),
            "entry": {"age_at_claim": Col("age_at_claim")},
        }
    )
    spec = spec_of(g, **seeds)  # type: ignore[arg-type]
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    key = (
        "the value at entry 'age_at_claim'"
        if where == "grid"
        else "entry= 'age_at_claim'"
    )
    assert f"for key column '{key}'." in message.splitlines()[0], message
    if where == "lane":
        assert "on the seed lane" in message.splitlines()[0], message
        assert "entry={'age_at_claim': 17} (as passed with entry=)" in message, message
        assert "time_in=4" in message, message
    assert "__" not in message, message


@pytest.mark.parametrize("refusal", ["lookup", "clip"])
def test_a_refusal_in_a_force_is_said_of_its_force_or_of_the_forces_together(
    refusal: str,
) -> None:
    """Forces out of 'disabled' to 'dead', 0.02, and to 'lapsed', the one refused.

    Each exit's probability reads every force out of its state, so the exit
    to 'dead', lowered first, is refused by its sibling's input. A lookup that
    missed names its table, and the one force reading it is named; a clip's
    null bound names nothing that tells the forces apart, so they are named
    together.
    """
    af = projected(policies([60, 60, 60], occ=["A", "B", "C"], cap=[12.0, 6.0, None]))
    by_class = Table(
        name="fold_plan_force_by_class",
        source=pl.DataFrame({"occ": ["A", "B"], "q": [0.01, 0.02]}),
        dimensions={"occ": "occ"},
        value="q",
    )
    g = StateGraph("forced", states=["active", "disabled", "lapsed", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.intensity("active", "disabled", 0.1)
    g.intensity("disabled", "dead", 0.02)
    lapse = (
        by_class.lookup(occ=af.occ) + 0.0 * on_claim
        if refusal == "lookup"
        else 0.001 * (on_claim * 1.0).clip(upper_bound=af.cap)
    )
    g.intensity("disabled", "lapsed", lapse)
    plan = materialise(af._df, frame=af, spec=spec_of(g, period_years=1 / 12))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    named = (
        "the rate on 'disabled' -> 'lapsed'"
        if refusal == "lookup"
        else "the forces on 'disabled' -> 'dead' and 'disabled' -> 'lapsed', "
        "converted together"
    )
    assert message.startswith(f"StateGraph 'forced': {named}: "), message
    assert "__" not in message, message


@pytest.mark.parametrize(
    "months", [-2, None, 2**63 - 2], ids=["negative", "null", "too large to count past"]
)
def test_a_count_at_valuation_no_life_starts_from_names_time_in_and_its_state(
    months: int | None,
) -> None:
    """Two claims open at valuation, the second's months on claim not a count.

    The kernel would name the count but neither the state it is in nor the
    argument the valuation passed it with. The fold refuses the count before
    the kernel is called, naming the argument as passed, the value and the
    state, so the kernel's own words never arrive.
    """
    af = projected(policies([55, 55], months_on_claim=[3, months]))
    g = StateGraph("open", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability("disabled", "dead", 0.01 + 0.0 * g.time_in("disabled"))
    spec = spec_of(g, given="disabled", time_in=Col("months_on_claim"))
    plan = materialise(af._df, frame=af, spec=spec)  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    value = "missing" if months is None else str(months)
    assert message.startswith(
        f"StateGraph 'open': time_in=af.months_on_claim is {value} for one or more "
        "policies"
    ), message
    assert "periods in 'disabled'" in message, message
    assert "the count of periods in the state at valuation" not in message, message
    assert "__" not in message, message
    assert "multistate_clock" not in message, message


@pytest.mark.parametrize("order", [0, 1], ids=["first fault first", "second first"])
@pytest.mark.parametrize("where", ["kernel", "plugin"])
def test_a_rate_refused_two_ways_names_a_policy_refused_the_way_it_says(
    where: str, order: int
) -> None:
    """Two policies of one horizon, each refusing the same rate for its own reason.

    The kernel: one load missing, one so large the rate passes 1. A plugin on
    the cells: one class the table lacks, one clip bound missing. Whichever
    refusal is said, the policies named are ones refused that way.
    """
    if where == "kernel":
        loads = [500.0, None]
        af = projected(policies([60, 60], load=loads[::-1] if order else loads))
        g = StateGraph("twice", states=["active", "dead"])
        g.probability("active", "dead", af.load * 0.01)
    else:
        occ, cap = ["A", "C"], [None, 12.0]
        af = projected(
            policies(
                [55, 55],
                occ=occ[::-1] if order else occ,
                cap=cap[::-1] if order else cap,
            )
        )
        by_class = Table(
            name="fold_plan_twice_by_class",
            source=pl.DataFrame({"occ": ["A", "B"], "q": [0.001, 0.002]}),
            dimensions={"occ": "occ"},
            value="q",
        )
        g = StateGraph("twice", states=["active", "disabled", "dead"])
        g.clock("disabled")
        g.probability("active", "disabled", 0.01)
        g.probability(
            "disabled",
            "dead",
            by_class.lookup(occ=af.occ)
            * (g.time_in("disabled") * 1.0).clip(upper_bound=af.cap),
        )
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    message = str(caught.value)
    first, held = message.splitlines()[0], message.splitlines()[-1]
    if "is null for one policy" in first and where == "kernel":
        assert "af.load=null" in held, message
        assert "af.load=500.0" not in held, message
    elif "Lookup on table" in first:
        assert "af.occ='C'" in held, message
        assert "af.cap=null" not in held, message
    elif "clip is null" in first:
        assert "af.cap=null" in held, message
        assert "af.occ='C'" not in held, message
    else:
        assert "outside [0, 1]" in first, message
        assert "af.load=500.0" in held, message
    assert "__" not in message, message


@pytest.mark.parametrize(
    ("occ", "months", "capped"),
    [("C", 70, False), ("A", 30, True)],
    ids=["another key missed", "the count passed the table"],
)
def test_a_cap_is_offered_on_a_two_key_table_only_where_the_count_missed(
    occ: str,
    months: int,
    capped: bool,  # noqa: FBT001 -- the parametrised case
) -> None:
    """Termination by class and months on claim; a life is on claim up to 59 months.

    A class the table lacks is no reason to cap the count: the move is the
    lookup's own. A count past the table's last month is, and the class may
    miss too, so both moves are given.
    """
    af = projected(policies([60], occ=[occ]))
    by_class_and_month = Table(
        name=f"fold_plan_occ_m_{months}",
        source=pl.DataFrame(
            {
                "occ": ["A"] * months + ["B"] * months,
                "m": list(range(months)) * 2,
                "q": [0.01] * (2 * months),
            }
        ),
        dimensions={"occ": "occ", "m": "m"},
        value="q",
    )
    g = StateGraph("two_keys", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability(
        "disabled",
        "dead",
        by_class_and_month.lookup(occ=af.occ, m=g.time_in("disabled")),
    )
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert "A lookup's keys must each be in the table" in message, message
    cap = f"g.time_in('disabled').clip(upper_bound={months - 1})"
    assert (cap in message) is capped, message
    assert "__" not in message, message


@pytest.mark.parametrize("last", [69, 29], ids=["only below", "below and above"])
def test_a_count_below_the_tables_first_row_is_offered_no_cap(last: int) -> None:
    """A table of months on claim from 1: a claim's first period, month 0, misses.

    Capping the count where the table stops cannot reach a month below its
    first row, so no cap is offered.
    """
    af = projected(policies([60]))
    from_1 = Table(
        name=f"fold_plan_from_1_to_{last}",
        source=pl.DataFrame({"m": list(range(1, last + 1)), "q": [0.02] * last}),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("from_one", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "dead", from_1.lookup(m=g.time_in("disabled")))
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert "clip(upper_bound=" not in message, message
    assert "A lookup's keys must each be in the table" in message, message
    assert "__" not in message, message


def test_a_per_period_key_that_misses_is_said_as_a_sample_not_as_the_keys() -> None:
    """Attained age runs to 64 against a table of ages 18 to 59.

    The lookup samples a refused policy's list of ages by its first, second
    and last values, 55, 55 and 65 -- ages the table may hold. They are said
    as a sample, not as the keys that missed.
    """
    af = projected(policies([55, 40]))
    to_59 = Table(
        name="fold_plan_attained_18_59",
        source=pl.DataFrame({"a": list(range(18, 60)), "q": [0.001] * 42}),
        dimensions={"a": "a"},
        value="q",
    )
    g = StateGraph("ages", states=["active", "dead"])
    g.probability("active", "dead", to_59.lookup(a=af.attained_age))
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert "Keys it missed" not in message, message
    assert "the keys above" not in message, message
    assert "first 3 distinct" in message, message
    assert "per-period" in message, message
    assert "not in the table" in message, message
    assert "__" not in message, message


def test_policies_told_apart_only_per_period_are_said_to_be_among_those_named() -> None:
    """Two policies equal on every value but one per period, missing at month 5."""
    af = projected(policies([55, 55], pid=[1, 2]))
    af.y = when((af.pid == 2) & (af.month == 5)).then(None).otherwise(0.01)
    g = StateGraph("per_period", states=["active", "dead"])
    g.probability("active", "dead", af.y * 1.0)
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(ComputeError) as caught:
        collected(plan)
    held = str(caught.value).splitlines()[-1]
    assert held.startswith("The policies it refuses are among those holding"), held
    assert "af.y" in held, held
    assert "include every one" not in held, held


def test_a_slice_that_cannot_be_laid_out_is_said_of_the_product(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The index lists a slice is laid out with are refused, as no model can make them.

    The refusal is said of the product, without the expression Polars wraps
    it in, as every refusal raised on a slice is.
    """
    af = projected(policies([55]))
    g = StateGraph("unlaid", states=["active", "dead"])
    g.probability("active", "dead", 0.01)
    index_columns = state_graph_fold._Fold._index_columns  # noqa: SLF001 -- breaking the lay-out

    def broken(
        self: state_graph_fold._Fold, horizon: int, cells: Sequence[CellIndex]
    ) -> list[pl.Expr]:
        laid = index_columns(self, horizon, cells)
        return [*laid, pl.lit("x").cast(pl.Int64, strict=True).alias("unlaid")]

    monkeypatch.setattr(state_graph_fold._Fold, "_index_columns", broken)  # noqa: SLF001
    plan = materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    with pytest.raises(pl.exceptions.InvalidOperationError) as caught:
        collected(plan)
    message = str(caught.value)
    assert message.startswith("StateGraph 'unlaid': "), message
    assert "This error occurred" not in message, message
    assert "Error originated" not in message, message


@pytest.mark.parametrize("form", ["comparison", "arithmetic", "at_entry"])
def test_a_kind_refusal_inside_a_clocked_rate_names_the_rate_and_the_clock(
    form: str,
) -> None:
    """The periods on claim, or the age at claim, set against a text column.

    Refused while the plan is built, in the engine's words for two kinds that do
    not meet; the clock's leaf is written as the model wrote it, so the move
    is one the model can type, and the rate is named before it.
    """
    af = projected(policies([55], code=["x"]))
    g = StateGraph("coded", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.01)
    rates = {
        "comparison": when(on_claim < af.code).then(0.01).otherwise(0.02),
        "arithmetic": 0.001 * (on_claim + af.code),
        "at_entry": when(at_claim < af.code).then(0.01).otherwise(0.02),
    }
    g.probability("disabled", "dead", rates[form])
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    leaf = (
        "(the value at entry 'age_at_claim')"
        if form == "at_entry"
        else "g.time_in('disabled')"
    )
    symbol = "+" if form == "arithmetic" else "<"
    assert message.startswith(
        f"the rate on 'disabled' -> 'dead': {leaf} {symbol} af.code: "
    ), message
    if form == "comparison":
        assert "g.time_in('disabled').to_text() < af.code" in message, message
    assert "(the expression)" not in message, message
    assert "__" not in message, message


@pytest.mark.parametrize(
    "held", [0, 1], ids=["on the force lowered first", "on the force lowered last"]
)
def test_a_kind_refusal_inside_a_force_names_the_force_it_is_in(held: int) -> None:
    """Text added to a number in one of two forces out of 'active'.

    Each force is converted with every force out of its state, so the force
    lowered first reads its sibling's arithmetic too: the refusal names the
    force the arithmetic is written in, whichever is lowered first.
    """
    af = projected(policies([55], code=["x"]))
    g = StateGraph("forced", states=["active", "lapsed", "dead"])
    dst = ("dead", "lapsed")[held]
    for to in ("dead", "lapsed"):
        g.intensity("active", to, af.issue_age + af.code if to == dst else 0.01)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g, period_years=1 / 12))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith(
        f"the rate on 'active' -> '{dst}': af.issue_age + af.code: "
    ), message
    assert "__" not in message, message


@pytest.mark.parametrize(
    ("column", "value", "kind", "key", "built"),
    [
        (
            "issued",
            datetime.date(2020, 1, 1),
            "a date",
            "af.issued_years",
            (
                "build the count read off it as a column of the frame first -- "
                "af.issued_years, the whole years between another date "
                "and af.issued -- and read the rate off the basis by that column"
            ),
        ),
        (
            "issued_at",
            datetime.datetime(2020, 1, 1, 9, 30, tzinfo=datetime.UTC),
            "a date and time",
            "af.issued_at_days",
            (
                "build the count read off it as a column of the frame first -- "
                "af.issued_at_days, the whole days between another date "
                "and time and af.issued_at -- and read the rate off the basis by "
                "that column"
            ),
        ),
        (
            "called_at",
            datetime.time(9, 30),
            "a time of day",
            "af.called_at_hours",
            (
                "build the count read off it as a column of the frame first -- "
                "af.called_at_hours, the whole hours from midnight to af.called_at "
                "-- and read the rate off the basis by that column"
            ),
        ),
    ],
    ids=["a date", "a date and time", "a time of day"],
)
@pytest.mark.parametrize("src", ["active", "disabled"], ids=["unclocked", "clocked"])
def test_a_rate_that_is_a_date_or_a_time_is_refused_with_the_move_a_rate_has(  # noqa: PLR0913, PLR0917 -- the edge, and the column, its value, kind, key and move
    src: str, column: str, value: object, kind: str, key: str, built: str
) -> None:
    """A moment is no rate, and no count read off one is.

    Refused by its edge, on the frame and on the cells alike; the move builds
    the count as a column of the frame and reads the rate off the basis by
    it, so the count finds the rate and is never the rate.
    """
    af = projected(policies([55], **{column: [value]}))
    g = StateGraph("dated", states=["active", "disabled", "dead"])
    g.clock("disabled")
    dst = EXITS[src][0]
    for state, exits in EXITS.items():
        for to in exits:
            g.probability(state, to, af[column] if (state, to) == (src, dst) else 0.01)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith(f"the rate on '{src}' -> '{dst}': "), message
    assert f"-- the column {column!r} -- is {kind}," in message, message
    assert "is not a rate, and no count of one is." in message, message
    assert f"such as table.lookup(key={key}):" in message, message
    assert built in message, message
    assert "over that" not in message, message
    assert "__" not in message, message


def test_the_move_a_duration_rate_is_given_values_the_basis_when_followed() -> None:
    """Ninety days as a force was 90 a year; the move reads the force off the basis.

    The refusal's move, typed as it is written: the count of days as a column
    of the frame, and a table keyed on it that gives the force. Each policy
    then runs off at the table's force, never at its count of days.
    """
    waiting = [datetime.timedelta(days=90), datetime.timedelta(0)]
    af = projected(policies([55, 40], waiting=waiting))
    g = StateGraph("waited", states=["active", "dead"])
    g.intensity("active", "dead", af.waiting)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g, period_years=1 / 12))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert "af.waiting_days = af.waiting.polars_native().dt.total_days()" in message
    assert "such as table.lookup(key=af.waiting_days):" in message, message
    af.waiting_days = af.waiting.polars_native().dt.total_days()
    table = Table(
        name="fold_plan_force_by_days_waited",
        source=pl.DataFrame({"days": [0, 90], "force": [0.012, 0.024]}),
        dimensions={"key": "days"},
        value="force",
    )
    g = StateGraph("waited", states=["active", "dead"])
    g.intensity("active", "dead", table.lookup(key=af.waiting_days))
    got = lives(af, spec_of(g, period_years=1 / 12))
    for policy, force in ((1, 0.024), (2, 0.012)):
        stays = math.exp(-force / 12)
        assert got[policy]["active"][:3] == pytest.approx(
            [1.0, stays, stays**2], rel=1e-12
        )


@pytest.mark.parametrize(
    ("column", "rate", "built", "key"),
    [
        (
            "class",
            lambda af: af["class"],
            "-- af.class_days = af['class'].polars_native().dt.total_days() --",
            "af.class_days",
        ),
        (
            "wait days",
            lambda af: af["wait days"],
            (
                "-- af['wait days_days'] = af['wait days'].polars_native()"
                ".dt.total_days() --"
            ),
            "af['wait days_days']",
        ),
        (
            "waiting",
            lambda af: af.waiting * 2,
            "-- af.waiting_days = af.waiting.polars_native().dt.total_days(), say --",
            "af.waiting_days",
        ),
    ],
    ids=["a keyword's column", "a column that is no identifier", "an expression"],
)
def test_a_duration_rate_is_given_a_count_the_model_can_type(
    column: str, rate: Callable[[ActuarialFrame], object], built: str, key: str
) -> None:
    """The count is named for the rate's own column, as the model can type it.

    A column a model reads as af['class'] or af['wait days'] is spelled so in
    the move, and its count is named for it; only a rate that is an
    expression falls back to an example, and the move says it is one.
    """
    af = projected(policies([55], **{column: [datetime.timedelta(days=90)]}))
    g = StateGraph("waited", states=["active", "dead"])
    g.probability("active", "dead", rate(af))
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith("the rate on 'active' -> 'dead': "), message
    assert built in message, message
    assert f"such as table.lookup(key={key}):" in message, message
    assert "__" not in message, message


def test_a_kind_refusal_in_a_value_at_entry_names_the_value_not_a_rate() -> None:
    """Text added to a number in the age at claim, beside a rate that reads none.

    The value at entry is lowered for every rate out of its state, so its
    refusal is said of the value at entry as the model named it, never of
    whichever rate out of the state was lowered first.
    """
    af = projected(policies([55], code=["x"]))
    g = StateGraph("entered", states=["active", "disabled", "dead"])
    g.clock("disabled")
    at_claim = g.at_entry("disabled", af.issue_age + af.code, name="age_at_claim")
    g.probability("active", "disabled", 0.01)
    g.probability("disabled", "active", 0.02)
    g.probability("disabled", "dead", when(at_claim > 50).then(0.01).otherwise(0.02))
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert message.startswith(
        "the value at entry 'age_at_claim': af.issue_age + af.code: "
        "the column 'code' is text,"
    ), message
    assert "the rate on" not in message, message
    assert "'disabled' -> " not in message, message
    assert "__" not in message, message


_CLOCK_AGAINST_A_DATE = (
    "the comparison sets {first} against {second}, and there is no order or "
    "equality between the two. Polars would answer only by converting one into "
    "the other's type, a conversion the formula never wrote, so the line is "
    "refused. A date is a moment, not a count: build the count you mean off it "
    "as a column of the frame first -- af.months_since_issue, say, counted from "
    "af.issued in the clock's own unit, the projection's periods, and measured "
    "to the point the rate means: the valuation date, or each period's own "
    "date -- and compare {leaf} with that column: {line}."
)


@pytest.mark.parametrize(
    ("form", "opening", "first", "second", "leaf", "line"),
    [
        (
            "the clock first",
            "g.time_in('disabled') < af.issued",
            "a whole number",
            "a date",
            "g.time_in('disabled')",
            "g.time_in('disabled') < af.months_since_issue",
        ),
        (
            "the date first",
            "af.issued > g.time_in('disabled')",
            "a date",
            "a whole number",
            "g.time_in('disabled')",
            "af.months_since_issue > g.time_in('disabled')",
        ),
        (
            "the value at entry first",
            "(the value at entry 'age_at_claim') < af.issued",
            "a whole number",
            "a date",
            "(the value at entry 'age_at_claim')",
            "(the value at entry 'age_at_claim') < af.months_since_issue",
        ),
    ],
    ids=["the clock first", "the date first", "the value at entry first"],
)
def test_a_clock_compared_with_a_date_keeps_the_clock_in_its_move(  # noqa: PLR0913, PLR0917 -- the form, and the message's six parts
    form: str, opening: str, first: str, second: str, leaf: str, line: str
) -> None:
    """The periods on claim set against the date of issue, in either order.

    A date is a moment, and no count of periods: the move builds the count off
    the date as a column first and compares the clock with it, as the model
    wrote the clock. Followed literally, the rate still reads the periods in
    the state; a move that set a date in the clock's place would not.
    """
    af = projected(policies([55], issued=[datetime.date(2020, 1, 1)]))
    g = StateGraph("dated", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    at_claim = g.at_entry("disabled", af.issue_age, name="age_at_claim")
    g.probability("active", "disabled", 0.01)
    conditions = {
        "the clock first": on_claim < af.issued,
        "the date first": af.issued > on_claim,
        "the value at entry first": at_claim < af.issued,
    }
    g.probability("disabled", "dead", when(conditions[form]).then(0.01).otherwise(0.02))
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    want = _CLOCK_AGAINST_A_DATE.format(
        first=first, second=second, leaf=leaf, line=line
    )
    assert message == f"the rate on 'disabled' -> 'dead': {opening}: {want}", message


def test_an_expression_of_the_clock_compared_with_a_date_keeps_the_clock() -> None:
    """The clock inside arithmetic, set against a date: the move still keeps it."""
    af = projected(policies([55], issued=[datetime.date(2020, 1, 1)]))
    g = StateGraph("dated", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", 0.01)
    rate = when(g.time_in("disabled") + 1 < af.issued).then(0.01).otherwise(0.02)
    g.probability("disabled", "dead", rate)
    with pytest.raises(TypeError) as caught:
        materialise(af._df, frame=af, spec=spec_of(g))  # noqa: SLF001 -- the frame's plan
    message = str(caught.value)
    assert (
        "and compare the side that reads g.time_in('disabled') with that column "
        "in place of af.issued."
    ) in message, message
    assert "date(2025, 6, 1)" not in message, message


# --- what is read period by period is held to the projection's count ---------


def test_a_list_a_rate_reduces_to_one_value_is_not_held_to_the_projection() -> None:
    """Three values of history, a 121-boundary projection: the rate reads their mean."""
    af = projected(policies([55], history=[[1.0, 2.0, 3.0]]))
    g = StateGraph("ip", states=["active", "dead"])
    g.probability("active", "dead", 0.0005 * af.history.list.mean())

    lives = _lives_of(af, g, "active")

    assert gap(lives[:3], [1.0, 0.999, 0.998001]) <= TOL


def test_a_list_read_period_by_period_is_still_held_to_the_projection() -> None:
    af = projected(policies([55], history=[[0.001, 0.002, 0.003]]))
    g = StateGraph("ip", states=["active", "dead"])
    g.probability("active", "dead", af.history * 1.0)

    with pytest.raises(
        pl.exceptions.ShapeError, match=r"af\.history holds 3 values"
    ) as refused:
        _lives_of(af, g, "active")
    # Both diagnoses carry a move: a history is read as one value per policy.
    assert str(refused.value).endswith(
        "If it holds something other than a value per period -- a history, a "
        "set of values per policy -- a rate reads it only as one value per "
        "policy: write in the rate the value the basis takes from it, "
        "af.history.list.mean() or af.history.list.get(0), say, and the fold "
        "reads the list whole, whatever its length."
    ), str(refused.value)


def test_a_value_at_entry_a_list_reduces_to_is_read_whole() -> None:
    """The age at claim is a history's mean, 2: claims end at 0.001 times it.

    A tenth of the active lives fall ill each month and none die, so the lives
    on claim are 0.1 after a month, and 0.1 x 0.998 + 0.9 x 0.1 after two.
    """
    af = projected(policies([55], history=[[1.0, 2.0, 3.0]]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    level = g.at_entry("disabled", af.history.list.mean(), name="level")
    g.probability("active", "disabled", 0.1)
    g.probability("disabled", "dead", 0.001 * level)

    lives = _lives_of(af, g, "disabled")

    assert gap(lives[:3], [0.0, 0.1, 0.1898]) <= TOL


def test_one_rate_reads_a_list_reduced_and_another_period_by_period() -> None:
    """0.001 a month read per period, plus 0.0005 times the history's mean of 2."""
    af = projected(policies([55], history=[[1.0, 2.0, 3.0]]))
    af.qx = af.month * 0 + 0.001
    g = StateGraph("ip", states=["active", "dead"])
    g.probability("active", "dead", af.qx + 0.0005 * af.history.list.mean())

    lives = _lives_of(af, g, "active")

    assert gap(lives[:3], [1.0, 0.998, 0.996004]) <= TOL


def _lives_of(af: ActuarialFrame, g: StateGraph, state: str) -> list[float]:
    folded = fold(af, g)
    out = collected(
        folded.plan.select("policy_id", pl.col(folded.occupancy(state)).alias("v"))
    )
    assert_each_policy_once(out)
    (lives,) = out["v"].to_list()
    return lives
