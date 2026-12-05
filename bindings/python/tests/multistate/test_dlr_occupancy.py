# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Lives active and on claim on an income protection book, held to two references.

The book and the declaration are the prototype's DLR gates': 40 policies
(``ip_basis.model_points(40, seed=7)``), issue ages 27 to 60, covered to 65, so
60 to 456 months on the full months-on-claim grid, declared as
``test_dlr_declaration.declare`` declares them. The fold's lives in ``active``
and ``disabled`` are held, policy by policy and month by month at a relative
1e-10, to the per-model-point claim triangle (``dlr_reference``) for all 40
policies -- on the full grid, pooled after the select period where the tree
proves the pool, and pooled where only the kernel's check on values shows it --
and to the per-cell referee for recoveries to active and for claims open at
valuation. Neither reference shares code with the fold.
"""

from __future__ import annotations

import functools
import math
from typing import TYPE_CHECKING

import polars as pl
import pytest
from polars.exceptions import ComputeError

from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import state_graph_fold
from gaspatchio.frame.lowering.cell_domain import pools_exactly
from gaspatchio.frame.lowering.state_graph_fold import kernel_kwargs
from gaspatchio.multistate._fold import Folded, fold
from tests.multistate import dlr_reference, ip_basis
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_plan import (
    TOL,
    assert_each_policy_once,
    declare_guarded,
    gap,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    import numpy as np

    from gaspatchio import ActuarialFrame
    from gaspatchio._semantic.ir import OpNode
    from gaspatchio.frame.lowering.context import LoweringContext
    from gaspatchio.frame.lowering.state_graph_fold import FoldSpec
    from gaspatchio.multistate import StateGraph
    from tests.multistate.referee import RefResult

SELECT = ip_basis.SELECT_MONTHS
RECOVERY_SHARE = 0.6
# The book's policies at these issue ages are the ones held to the referee.
REFEREE_AGES = (27, 34, 43, 51, 60)
# Claims open at valuation: four claimant ages, five months on claim each.
CLAIMANT_AGES = (27, 40, 52, 60)
MONTHS_ON_CLAIM = (0, 3, 12, 30, 90)


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("dlr_occupancy")


@pytest.fixture(scope="module")
def book() -> pl.DataFrame:
    return ip_basis.model_points(40, seed=7).with_columns(
        recovery_share=pl.lit(RECOVERY_SHARE),
        select_months=pl.lit(SELECT),
    )


@pytest.fixture(scope="module")
def triangle(book: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    return dlr_reference.run(book)


@functools.cache
def referee(age: int, recovery_share: float | None) -> RefResult:
    """Solve one active policy of unit benefit with the referee, on the full grid."""
    return solve(ip_ref_model(age, 1.0, None, recovery_share=recovery_share), "active")


def lives(folded: Folded, state: str) -> dict[int, list[float]]:
    out = folded.plan.select(
        "policy_id",
        pl.col(folded.occupancy(state)).alias("lives"),
    ).collect()
    assert_each_policy_once(out)
    return dict(zip(out["policy_id"].to_list(), out["lives"].to_list(), strict=True))


def assert_reconciles(
    got: Mapping[int, Sequence[float]], want: Mapping[int, Sequence[float]], what: str
) -> None:
    """Assert every policy in ``want`` is within the tolerance; a NaN gap is not."""
    assert want, f"{what}: no policy was compared"
    outside = {
        pid: found
        for pid, values in want.items()
        if not (found := gap(got[pid], list(values))) <= TOL
    }
    listed = ", ".join(f"policy {pid} by {found:.3e}" for pid, found in outside.items())
    assert not outside, f"{what} differs from the reference: {listed} relative"


def reconcile(
    af: ActuarialFrame,
    g: StateGraph,
    triangle: Mapping[int, Mapping[str, np.ndarray]],
    what: str,
) -> None:
    """Fold ``g`` on ``af`` and hold lives active and on claim to the triangle."""
    folded = fold(af, g)
    for state, column in (("active", "active"), ("disabled", "on_claim")):
        want = {pid: answers[column] for pid, answers in triangle.items()}
        assert_reconciles(lives(folded, state), want, f"{what}: lives in {state}")


def termination_rate(g: StateGraph) -> OpNode:
    (rate,) = [edge.rate for edge in g.edges if edge.src == "disabled"]
    return rate


def folds_built(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[FoldSpec, state_graph_fold._Fold]]:
    """Record every fold a plan builds: the valuation, and how it lays cells out."""
    built: list[tuple[FoldSpec, state_graph_fold._Fold]] = []
    build = state_graph_fold._build  # noqa: SLF001 -- the fold the plan builds

    def recording(
        spec: FoldSpec, *, on_frame: LoweringContext, schema: pl.Schema
    ) -> state_graph_fold._Fold:
        laid = build(spec, on_frame=on_frame, schema=schema)
        built.append((spec, laid))
        return laid

    monkeypatch.setattr(state_graph_fold, "_build", recording)
    return built


def pooled_at(spec: FoldSpec, state: str) -> object:
    """Return the clock the kernel is sent for ``state``: ``K`` when pooled at ``K``."""
    clock = kernel_kwargs(spec)["clock"]
    assert isinstance(clock, list)
    return clock[spec.states.index(state)]


def checked_past_the_rung(spec: FoldSpec, laid: state_graph_fold._Fold) -> list[str]:
    """Return the states whose cells past the rung are laid out, to check the pool."""
    return [
        spec.states[layout.state] for layout in laid.layouts if layout.past_the_rung
    ]


def test_the_book_reconciles_to_the_claim_triangle_on_the_full_grid(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
) -> None:
    af = projected(book)
    reconcile(af, declare(af, tables), triangle, "full grid")


def test_the_book_reconciles_pooled_after_the_select_period_the_tree_proves(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """From 24 months on claim every rate is ultimate; the rate's own when says so.

    The pool is exact, so the full grid would reconcile too: the fold must
    also show it pooled at 24, with no cell past the rung read to check it.
    """
    built = folds_built(monkeypatch)
    af = projected(book)
    g = declare(af, tables, ultimate_after=SELECT)
    assert pools_exactly(
        termination_rate(g),
        state="disabled",
        ultimate_after=SELECT,
        entries={"age_at_claim"},
    )
    reconcile(af, g, triangle, "pooled, proved")
    [(spec, laid)] = built
    assert pooled_at(spec, "disabled") == SELECT
    assert checked_past_the_rung(spec, laid) == []


def test_the_book_reconciles_pooled_where_only_the_values_show_the_pool_exact(
    tables: dict[str, Table],
    book: pl.DataFrame,
    triangle: dict[int, dict[str, np.ndarray]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The select period read from a column, so the kernel checks the pool on values.

    The fold must show it pooled at 24, with the cells past the rung of
    'disabled' laid out for the kernel's check.
    """
    built = folds_built(monkeypatch)
    af = projected(book)
    g = declare_guarded(af, tables)
    assert not pools_exactly(
        termination_rate(g),
        state="disabled",
        ultimate_after=SELECT,
        entries={"age_at_claim"},
    )
    reconcile(af, g, triangle, "pooled, checked on values")
    [(spec, laid)] = built
    assert pooled_at(spec, "disabled") == SELECT
    assert checked_past_the_rung(spec, laid) == ["disabled"]


def test_a_pool_that_hides_select_rates_is_refused_on_the_book(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """A 30-month select period pooled at 24 is refused when the plan runs."""
    af = projected(book.with_columns(select_months=pl.lit(30)))
    folded = fold(af, declare_guarded(af, tables))
    with pytest.raises(ComputeError, match="-- the pooled rung --"):
        folded.plan.collect()


def test_lives_with_recoveries_to_active_match_the_referee(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Termination splits 0.6 to active, 0.4 to dead.

    A recovered life can claim again.
    """
    af = projected(book)
    folded = fold(af, declare(af, tables, recovers=True))
    spread = book.filter(pl.col("issue_age").is_in(REFEREE_AGES))
    assert set(spread["issue_age"]) == set(REFEREE_AGES)
    for state in ("active", "disabled", "dead"):
        want = {
            pid: referee(age, RECOVERY_SHARE).occupancy[state]
            for pid, age in spread.select("policy_id", "issue_age").iter_rows()
        }
        assert_reconciles(
            lives(folded, state), want, f"lives in {state}, with recoveries"
        )


def test_claims_open_at_valuation_run_off_as_the_referee_says(
    tables: dict[str, Table],
) -> None:
    """Twenty claims 0, 3, 12, 30 and 90 months old at four claimant ages.

    Each claim runs off from its own months on claim at valuation.
    """
    claims = [(age, d) for age in CLAIMANT_AGES for d in MONTHS_ON_CLAIM]
    book = policies(
        [age for age, _ in claims],
        months_on_claim=[d for _, d in claims],
        age_at_claim=[age + (-d) // 12 for age, d in claims],
    )
    af = projected(book)
    folded = fold(
        af,
        declare(af, tables),
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    want = {
        pid: solve(ip_ref_model(age, 1.0, None), "disabled", d).occupancy["disabled"]
        for pid, (age, d) in enumerate(claims, start=1)
    }
    assert_reconciles(
        lives(folded, "disabled"), want, "lives on claim, claims open at valuation"
    )


@pytest.mark.parametrize("narrowed", ["select", "incidence"])
def test_claims_open_at_valuation_read_nothing_no_claim_reaches(
    tables: dict[str, Table], narrowed: str
) -> None:
    """The open claims, on a table that stops where no claim is.

    No claim returns to active, so neither 'active' nor the claims' own grid is
    ever reached. A select table holding only the claims' ages at claim, or an
    incidence table that stops below the claimants' ages now, values them as
    the whole basis does.
    """
    claims = [(age, d) for age in CLAIMANT_AGES for d in MONTHS_ON_CLAIM if d]
    at_claim = [age + (-d) // 12 for age, d in claims]
    book = policies(
        [age for age, _ in claims],
        months_on_claim=[d for _, d in claims],
        age_at_claim=at_claim,
    )
    af = projected(book)
    if narrowed == "select":
        stops = Table(
            name="dlr_occupancy_select_at_claim",
            source=ip_basis.ctr_select().filter(pl.col("age_at_claim").is_in(at_claim)),
            dimensions={"age_at_claim": "age_at_claim", "claim_month": "claim_month"},
            value="ctr",
        )
    else:
        stops = Table(
            name="dlr_occupancy_ix_below_claimants",
            source=ip_basis.active_rates().filter(pl.col("age") < min(CLAIMANT_AGES)),
            dimensions={"age": "age"},
            value="ix_m",
        )
    folded = fold(
        af,
        declare(af, {**tables, "select" if narrowed == "select" else "ix": stops}),
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    want = {
        pid: solve(ip_ref_model(age, 1.0, None), "disabled", d).occupancy["disabled"]
        for pid, (age, d) in enumerate(claims, start=1)
    }
    assert_reconciles(
        lives(folded, "disabled"), want, f"lives on claim, {narrowed} table narrowed"
    )


def test_a_state_no_life_has_reached_yet_holds_no_negative_zero(
    tables: dict[str, Table], book: pl.DataFrame
) -> None:
    """Every state of every policy, every period: no lives is +0.0, never -0.0.

    'lapsed', 'dead' and 'disabled' are first reached a period in and
    'off_claim' two, and before then the fold sums no cell at all. -0.0
    equals 0 and passes every tolerance here, but a sign test, a CSV and the
    conformance reader's fold, which counts from +0.0, tell the two apart.
    """
    af = projected(book)
    folded = fold(af, declare(af, tables))
    for state in folded.spec.states:
        negative = {
            pid: [t for t, value in enumerate(values) if math.copysign(1.0, value) < 0]
            for pid, values in lives(folded, state).items()
        }
        signed = {pid: periods[:3] for pid, periods in negative.items() if periods}
        assert not signed, f"lives in {state} carry a negative sign: {signed}"
