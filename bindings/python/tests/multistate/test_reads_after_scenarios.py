# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A product read after ``with_scenarios``: each scenario valued on its own rates.

The scenario axis widens one model: every policy stands once per scenario,
on the same projection. So a state graph read on the widened frame is
valued on the schedule the frame was projected on, and a rate shocked per
scenario reaches the fold for that scenario's rows alone.

The book: two policies, inception 0.1 and 0.2 a month, death 0.01 and 0.02,
a benefit of 100 paid at the start of each month on claim, three monthly
periods. 'UP' doubles the inception. By hand, the lives on claim at each
boundary are, for policy 1, ``[0, 0.1, 0.164, 0.20221]`` in 'BASE' and
``[0, 0.2, 0.308, 0.35582]`` in 'UP'; for policy 2, ``[0, 0.2, 0.306,
0.35118]`` and ``[0, 0.4, 0.532, 0.53356]``. A month's benefit is 100 times
the lives on claim at its start, nothing at the horizon; undiscounted, the
value at the start is their sum: 26.4, 50.8, 50.6 and 93.2, 221.0 in all.
"""

from __future__ import annotations

import datetime
import json
import math
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, compile_rollforward, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import (
    MultiplicativeShock,
    ScenarioRun,
    Sum,
    as_scenario_model,
    for_each_scenario,
    run_aggregated,
    run_to_parquet,
    with_scenarios,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from gaspatchio.column.expression_proxy import ExpressionProxy

TOL = 1e-12
LIVES = {
    (1, "BASE"): [0.0, 0.1, 0.164, 0.20221],
    (1, "UP"): [0.0, 0.2, 0.308, 0.35582],
    (2, "BASE"): [0.0, 0.2, 0.306, 0.35118],
    (2, "UP"): [0.0, 0.4, 0.532, 0.53356],
}
# The reserve held on claim at each boundary: the benefit paid then, and at
# each later start the survivors of those lives stay on claim (0.75 a month).
HELD = {
    (1, "BASE"): [0.0, 17.5, 16.4, 0.0],
    (1, "UP"): [0.0, 35.0, 30.8, 0.0],
    (2, "BASE"): [0.0, 35.0, 30.6, 0.0],
    (2, "UP"): [0.0, 70.0, 53.2, 0.0],
}
VALUE_AT_START = {
    (1, "BASE"): 26.4,
    (1, "UP"): 50.8,
    (2, "BASE"): 50.6,
    (2, "UP"): 93.2,
}


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2],
            "inception": [0.1, 0.2],
            "death": [0.01, 0.02],
            "benefit": [100.0, 100.0],
        }
    )


def projected(af: ActuarialFrame) -> ActuarialFrame:
    return af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )


def declare(af: ActuarialFrame, inception: ExpressionProxy) -> StateGraph:
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit, while_in="disabled", timing="beginning_of_period", name="benefit"
    )
    return g


def valued(af: ActuarialFrame) -> ActuarialFrame:
    """Widen the projected book onto two scenarios and read the product on it."""
    wide = with_scenarios(af, ["BASE", "UP"])
    wide.shock = when(wide.scenario_id == "UP").then(2.0).otherwise(1.0)
    wide.inc_s = wide.inception * wide.shock
    g = declare(wide, wide.inc_s)
    wide.on_claim = g.occupancy(wide, state="disabled")
    wide.benefit_cf = g.cashflow(wide, "benefit")
    wide.held_on_claim = g.held_reserve(wide, state="disabled", discount=0.0)
    wide.value_at_start = g.reserve(wide, given="active", discount=0.0)
    return wide


def model(af: ActuarialFrame) -> ActuarialFrame:
    """Project, widen and read: the model a batch runner runs."""
    return valued(projected(af))


def by_row(out: pl.DataFrame, column: str) -> dict[tuple[int, str], object]:
    return {
        (pid, scenario): value
        for pid, scenario, value in out.select(
            "policy_id", "scenario_id", column
        ).iter_rows()
    }


def gap(got: Sequence[float], want: Sequence[float]) -> float:
    if len(got) != len(want):
        return math.inf
    return max(abs(x - y) / max(abs(y), 1.0) for x, y in zip(got, want, strict=True))


def test_each_scenario_s_policies_are_valued_on_its_own_rates() -> None:
    out = valued(projected(ActuarialFrame(book()))).collect()
    lives = by_row(out, "on_claim")
    held = by_row(out, "held_on_claim")
    cash = by_row(out, "benefit_cf")
    start = by_row(out, "value_at_start")

    assert set(lives) == set(LIVES)
    for row, want in LIVES.items():
        assert gap(lives[row], want) <= TOL, row
        assert gap(cash[row], [100.0 * x for x in want[:-1]] + [0.0]) <= TOL, row
        assert gap(held[row], HELD[row]) <= TOL, row
        assert abs(start[row] - VALUE_AT_START[row]) <= TOL * VALUE_AT_START[row], row


def test_a_table_keyed_by_scenario_shocks_the_rate_its_scenario_reads() -> None:
    """A stressed basis looked up by the scenario's own name, not a when()."""
    shocks = Table(
        name="reads_after_scenarios_shock",
        source=pl.DataFrame({"scenario_id": ["BASE", "UP"], "factor": [1.0, 2.0]}),
        dimensions={"scenario_id": "scenario_id"},
        value="factor",
    )
    wide = with_scenarios(projected(ActuarialFrame(book())), ["BASE", "UP"])
    wide.inc_s = wide.inception * shocks.lookup(scenario_id=wide.scenario_id)
    wide.on_claim = declare(wide, wide.inc_s).occupancy(wide, state="disabled")
    lives = by_row(wide.collect(), "on_claim")

    for row, want in LIVES.items():
        assert gap(lives[row], want) <= TOL, row


def test_a_read_before_the_scenarios_and_one_after_both_answer() -> None:
    af = projected(ActuarialFrame(book()))
    af.before = declare(af, af.inception).occupancy(af, state="disabled")
    out = valued(af).collect()
    before = by_row(out, "before")

    for pid in (1, 2):
        assert gap(before[(pid, "BASE")], LIVES[(pid, "BASE")]) <= TOL
        assert gap(before[(pid, "UP")], LIVES[(pid, "BASE")]) <= TOL
    assert gap(by_row(out, "on_claim")[(1, "UP")], LIVES[(1, "UP")]) <= TOL


def test_an_input_written_again_after_widening_is_still_refused() -> None:
    """The record of what the product read follows the frame across the cross-join."""
    af = projected(ActuarialFrame(book()))
    g = declare(af, af.inception)
    af.before = g.occupancy(af, state="disabled")
    wide = with_scenarios(af, ["BASE", "UP"])
    wide.inception = wide.inception * 2.0

    with pytest.raises(
        ValueError,
        match=r"reads StateGraph 'ip_s' whose input 'inception' was written again",
    ):
        wide.again = g.occupancy(wide, state="disabled")


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_the_widened_model_exports_and_its_shock_reaches_the_product(
    profile: str,
) -> None:
    wide = valued(projected(ActuarialFrame(book())))
    text = GraphExporter(wide).export(profile=profile)
    report = validate_artifact(text, deep=True)
    document = json.loads(text)
    (product,) = [n["id"] for n in document["nodes"] if n["kind"] == "state_graph"]

    assert [f.message for f in report.findings if f.severity == "error"] == []
    reached = set(wide.graph.affected("inc_s@1"))
    assert {
        product,
        "on_claim@1",
        "benefit_cf@1",
        "held_on_claim@1",
        "value_at_start@1",
    } <= reached


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_batch_runner_values_what_the_whole_book_does(batch_size: int) -> None:
    total = run_aggregated(
        model,
        book(),
        [Sum("value_at_start").alias("value_at_start")],
        batch_size=batch_size,
    ).value_at_start
    assert total == pytest.approx(221.0, rel=TOL)


def test_a_run_written_to_parquet_values_every_scenario(tmp_path: Path) -> None:
    run_to_parquet(model, book(), tmp_path, batch_size=1)
    written = pl.read_parquet(sorted(tmp_path.glob("*.parquet")))
    assert not [c for c in written.columns if c.startswith("__")]
    assert by_row(written, "value_at_start") == pytest.approx(VALUE_AT_START, rel=TOL)


# --- a fold taken off the plan goes on again by the frame's own rules ----------

TAKES_THE_FOLD_OFF: dict[str, Callable[[ActuarialFrame], ActuarialFrame]] = {
    "a selection keeping part of it": lambda af: af.select(pl.exclude("^.*_1$")),
    "a selection taking all of it": lambda af: af.select(*af.columns),
    "materialize": lambda af: af.materialize(),
}


def open_claims(af: ActuarialFrame, g: StateGraph) -> ExpressionProxy:
    return g.occupancy(
        af, state="disabled", given="disabled", time_in=af.months_on_claim
    )


def claims_frame() -> tuple[ActuarialFrame, StateGraph]:
    af = projected(
        ActuarialFrame(book().with_columns(months_on_claim=pl.Series([1, 2])))
    )
    g = StateGraph("ip_s", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability("disabled", "dead", af.death)
    return af, g


def written_from_its_own_lives(af: ActuarialFrame, g: StateGraph) -> None:
    """Write the seed from the valuation's lives: the fold holds that while it stays."""
    five = when(open_claims(af, g).list.max() >= 0.0).then(5).otherwise(5)
    af.months_on_claim = af.months_on_claim + five


@pytest.mark.parametrize("route", list(TAKES_THE_FOLD_OFF))
def test_a_fold_taken_off_before_the_widening_goes_on_again_after_it(
    route: str,
) -> None:
    af = projected(ActuarialFrame(book()))
    g = declare(af, af.inception)
    af.before = g.occupancy(af, state="disabled")
    wide = with_scenarios(TAKES_THE_FOLD_OFF[route](af), ["BASE", "UP"])

    wide.after = g.occupancy(wide, state="disabled")
    out = wide.collect()

    assert not [c for c in out.columns if c.startswith("__")]
    after = by_row(out, "after")
    assert set(after) == set(LIVES)
    for (pid, scenario), got in after.items():
        assert gap(got, LIVES[(pid, "BASE")]) <= TOL, (pid, scenario)


@pytest.mark.parametrize("route", list(TAKES_THE_FOLD_OFF))
def test_a_seed_written_from_its_lives_stays_a_move_across_the_widening(
    route: str,
) -> None:
    """Widen first or last, a fold going on again would answer over the later seed."""
    af, g = claims_frame()
    af.x = open_claims(af, g)
    written_from_its_own_lives(af, g)
    wide = with_scenarios(TAKES_THE_FOLD_OFF[route](af), ["BASE", "UP"])

    with pytest.raises(ValueError, match="whose input 'months_on_claim'"):
        wide.y = open_claims(wide, g)


@pytest.mark.parametrize("route", list(TAKES_THE_FOLD_OFF))
def test_a_seed_written_from_its_lives_is_held_until_the_fold_goes_on_again(
    route: str,
) -> None:
    af, g = claims_frame()
    af.x = open_claims(af, g)
    written_from_its_own_lives(af, g)
    wide = with_scenarios(af, ["BASE", "UP"])
    wide.y = open_claims(wide, g)
    wide = TAKES_THE_FOLD_OFF[route](wide)

    with pytest.raises(ValueError, match="whose input 'months_on_claim'"):
        wide.z = open_claims(wide, g)


# --- a column shock reaches the fold through a scenario plan ------------------
#
# A column read only inside a product is read: no line of the model names it,
# and the plan's rewrite reaches it through the fold. Each model below values a
# book of two lives, undiscounted, and the shock moves one column of that book.
# The lives on claim in month t, for a life taken on at i and dying at d out of
# 'active', leaving 'disabled' at e, are
#     D1 is i, and D2 is D1 * (1 - e) + (1 - i - d) * i,
# and a benefit of 100 paid at the start of each month on claim is worth 100
# times their sum at the start, nothing being paid at the horizon.


def shocked_book() -> pl.DataFrame:
    return book().with_columns(
        share=pl.lit(0.5),
        leaving=pl.lit(0.25),
        open_level=pl.Series([0.25, 0.1]),
        unread=pl.lit(1.0),
    )


def on_a_rate(af: ActuarialFrame) -> ActuarialFrame:
    """Value a book whose inception rate is read by the edge into 'disabled' alone."""
    af = projected(af)
    af.value_at_start = declare(af, af.inception).reserve(
        af, given="active", discount=0.0
    )
    return af


def on_a_pattern(af: ActuarialFrame) -> ActuarialFrame:
    """Value a book whose share of the benefit is read by the pattern alone."""
    af = projected(af)
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=af.share,
    )
    af.value_at_start = g.reserve(af, given="active", discount=0.0)
    return af


def on_a_value_at_entry(af: ActuarialFrame) -> ActuarialFrame:
    """Value a book fixing its rate of leaving 'disabled' on entry, read only there."""
    af = projected(af)
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability(
        "disabled", "dead", g.at_entry("disabled", af.leaving, name="leaving_at_claim")
    )
    g.pays(
        af.benefit, while_in="disabled", timing="beginning_of_period", name="benefit"
    )
    af.value_at_start = g.reserve(af, given="active", discount=0.0)
    return af


def on_a_seed(af: ActuarialFrame) -> ActuarialFrame:
    """Value claims open at valuation, whose rate of leaving only the seed reads."""
    af = projected(af)
    g = StateGraph("ip_s", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability(
        "disabled", "dead", g.at_entry("disabled", af.leaving, name="leaving_at_claim")
    )
    g.pays(
        af.benefit, while_in="disabled", timing="beginning_of_period", name="benefit"
    )
    af.value_at_start = g.reserve(
        af,
        given="disabled",
        time_in=0,
        entry={"leaving_at_claim": af.open_level},
        discount=0.0,
    )
    return af


def run_shocked(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame],
    column: str,
    *,
    batch_size: int | str = 2,
    frame: ActuarialFrame | None = None,
) -> dict[str, float]:
    plan = ScenarioRun(
        shocks={"BASE": [], "UP": [MultiplicativeShock(1.5, column=column)]},
        aggregations=(
            Sum("value_at_start").alias("value_at_start").over("scenario_id"),
        ),
    )
    book_frame = ActuarialFrame(shocked_book()) if frame is None else frame
    ran = plan.run(book_frame, model_fn, batch_size=batch_size)  # type: ignore[arg-type]
    return dict(ran.aggregations["value_at_start"].iter_rows())


def by_hand(
    *, inception_times: float = 1.0, leaving: float = 0.25, share: float = 1.0
) -> float:
    """Value both lives at the start, by the sum in this section's note."""
    total = 0.0
    for inception, death in ((0.1, 0.01), (0.2, 0.02)):
        taken_on = inception * inception_times
        first = taken_on
        second = first * (1.0 - leaving) + (1.0 - taken_on - death) * taken_on
        total += 100.0 * share * (first + second)
    return total


def seeded_by_hand(*levels: float) -> float:
    """Value two claims open at valuation: 100 at each start, three months on claim."""
    return sum(100.0 * (1.0 + (1.0 - e) + (1.0 - e) ** 2) for e in levels)


@pytest.mark.parametrize(
    ("model_fn", "column", "base", "up"),
    [
        pytest.param(
            on_a_rate, "inception", by_hand(), by_hand(inception_times=1.5), id="rate"
        ),
        pytest.param(
            on_a_pattern, "share", by_hand(share=0.5), by_hand(share=0.75), id="pattern"
        ),
        pytest.param(
            on_a_value_at_entry,
            "leaving",
            by_hand(),
            by_hand(leaving=0.375),
            id="value_at_entry",
        ),
        pytest.param(
            on_a_seed,
            "open_level",
            seeded_by_hand(0.25, 0.1),
            seeded_by_hand(0.375, 0.15),
            id="seed",
        ),
    ],
)
@pytest.mark.parametrize("batch_size", [1, 2, "auto"])
def test_a_column_only_a_product_reads_is_shocked_through_the_fold(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame],
    column: str,
    base: float,
    up: float,
    batch_size: int | str,
) -> None:
    ran = run_shocked(model_fn, column, batch_size=batch_size)

    assert ran["BASE"] == pytest.approx(base, rel=1e-10, abs=1e-10)
    assert ran["UP"] == pytest.approx(up, rel=1e-10, abs=1e-10)
    assert up != pytest.approx(base, rel=1e-10)


def test_the_hand_answers_are_the_book_s() -> None:
    """The sum in the note, written out once, against the module's own figures."""
    assert by_hand() == pytest.approx(26.4 + 50.6, rel=TOL)
    assert by_hand(inception_times=2.0) == pytest.approx(50.8 + 93.2, rel=TOL)
    assert by_hand(leaving=0.5) == pytest.approx(23.9 + 45.6, rel=TOL)
    assert seeded_by_hand(0.25, 0.1) == pytest.approx(231.25 + 271.0, rel=TOL)


@pytest.mark.parametrize(
    "model_fn", [on_a_rate, on_a_pattern, on_a_value_at_entry, on_a_seed]
)
def test_a_column_no_product_reads_stays_refused_in_the_same_words(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame],
) -> None:
    with pytest.raises(ValueError, match="would equal BASE") as refused:
        run_shocked(model_fn, "unread")

    message = str(refused.value)
    assert message.startswith(
        "Scenario 'UP' shocks model-point column 'unread', but no line of the model "
        "reads it and no aggregation folds it, so the scenario would equal BASE."
    ), message
    assert "Read the column where the model uses the number" in message, message


def test_a_fold_laid_before_the_plan_does_not_count_as_a_read_of_the_shock() -> None:
    """The fold holds the column as it stood, so the scenario would equal BASE."""
    af = projected(ActuarialFrame(shocked_book()))
    af.value_at_start = declare(af, af.inception).reserve(
        af, given="active", discount=0.0
    )

    with pytest.raises(ValueError, match="would equal BASE"):
        run_shocked(lambda frame: frame, "inception", frame=af)


def test_a_fold_laid_before_the_plan_and_read_again_in_the_model_is_refused() -> None:
    af = projected(ActuarialFrame(shocked_book()))
    g = declare(af, af.inception)
    af.before = g.reserve(af, given="active", discount=0.0)

    def reads_it_again(frame: ActuarialFrame) -> ActuarialFrame:
        frame.value_at_start = g.reserve(frame, given="active", discount=0.0)
        return frame

    with pytest.raises(ValueError, match="whose input 'inception' was written again"):
        run_shocked(reads_it_again, "inception", frame=af)


def test_a_book_projected_before_the_plan_is_valued_on_that_projection() -> None:
    def reads_the_product(frame: ActuarialFrame) -> ActuarialFrame:
        frame.value_at_start = declare(frame, frame.inception).reserve(
            frame, given="active", discount=0.0
        )
        return frame

    ran = run_shocked(
        reads_the_product,
        "inception",
        frame=projected(ActuarialFrame(shocked_book())),
    )

    assert ran["BASE"] == pytest.approx(by_hand(), rel=1e-10)
    assert ran["UP"] == pytest.approx(by_hand(inception_times=1.5), rel=1e-10)


def test_a_model_projecting_a_projected_book_projects_it_again() -> None:
    """The widened frame knows its stamps are the projection's, as the book did."""
    ran = run_shocked(
        on_a_rate, "inception", frame=projected(ActuarialFrame(shocked_book()))
    )

    assert ran["BASE"] == pytest.approx(by_hand(), rel=1e-10)
    assert ran["UP"] == pytest.approx(by_hand(inception_times=1.5), rel=1e-10)


# --- a column counts as read only where the valuation read can move on it ------


def with_a_pattern(af: ActuarialFrame) -> StateGraph:
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=af.share,
    )
    return g


def lives_only(af: ActuarialFrame) -> ActuarialFrame:
    """Read the lives alone: no stream's pattern is valued."""
    af = projected(af)
    lives = with_a_pattern(af).occupancy(af, state="disabled")
    af.value_at_start = lives.list.sum()
    return af


def one_stream_of_two(af: ActuarialFrame) -> ActuarialFrame:
    """Read the cash of one stream: the other stream's pattern is valued by nothing."""
    af = projected(af)
    g = declare(af, af.inception)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="bonus",
        pattern=af.share,
    )
    af.value_at_start = g.cashflow(af, "benefit").list.sum()
    return af


def lives_only_beside_a_value_at_entry(af: ActuarialFrame) -> ActuarialFrame:
    """Read the lives alone, where a value at entry feeds only a pattern."""
    af = projected(af)
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.clock("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=g.at_entry("disabled", af.share, name="share_at_claim"),
    )
    af.value_at_start = g.occupancy(af, state="disabled").list.sum()
    return af


def claims_already_open(af: ActuarialFrame) -> ActuarialFrame:
    """Value lives starting in 'disabled': 'active' is behind them."""
    af = projected(af)
    af.value_at_start = declare(af, af.inception).reserve(
        af, given="disabled", discount=0.0
    )
    return af


def lives_still_active(af: ActuarialFrame) -> ActuarialFrame:
    """Read the lives in 'active': what leaves 'disabled' never comes back to them."""
    af = projected(af)
    g = StateGraph("ip_s", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", af.leaving)
    af.value_at_start = g.occupancy(af, state="active").list.sum()
    return af


@pytest.mark.parametrize(
    ("model_fn", "column"),
    [
        pytest.param(lives_only, "share", id="the lives, beside a pattern"),
        pytest.param(one_stream_of_two, "share", id="another stream's pattern"),
        pytest.param(
            lives_only_beside_a_value_at_entry,
            "share",
            id="a value at entry only a pattern reads",
        ),
        pytest.param(claims_already_open, "inception", id="a rate behind the start"),
        pytest.param(claims_already_open, "death", id="another rate behind the start"),
        pytest.param(lives_still_active, "leaving", id="a rate past the state read"),
        pytest.param(on_a_seed, "leaving", id="a value at entry no move enters"),
    ],
)
def test_a_column_the_valuation_cannot_reach_is_refused_in_the_same_words(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame], column: str
) -> None:
    with pytest.raises(ValueError, match="would equal BASE") as refused:
        run_shocked(model_fn, column)

    assert str(refused.value).startswith(
        f"Scenario 'UP' shocks model-point column {column!r}, but no line of the "
        "model reads it and no aggregation folds it, so the scenario would equal BASE."
    ), str(refused.value)
    # And so it would: the book moved by hand values to the very same number.
    moved = shocked_book().with_columns(pl.col(column) * 1.5)
    value = "value_at_start"
    assert (
        model_fn(ActuarialFrame(moved)).collect()[value].to_list()
        == model_fn(ActuarialFrame(shocked_book())).collect()[value].to_list()
    )


def test_a_raw_chain_on_a_fold_keeps_its_working_column_out_of_the_refusal() -> None:
    def a_raw_chain(af: ActuarialFrame) -> ActuarialFrame:
        af = projected(af)
        reserve = declare(af, af.inception).reserve(af, given="active", discount=0.0)
        af.value_at_start = reserve.polars_native().list.reverse()
        return af

    with pytest.raises(ValueError, match="would equal BASE") as refused:
        run_shocked(a_raw_chain, "unread")

    message = str(refused.value)
    assert "__state_graph" not in message, message
    assert "'benefit' (at" in message, message
    assert "'inception' (at" in message, message


def test_a_stream_a_line_reads_counts_its_own_pattern() -> None:
    def the_other_stream(af: ActuarialFrame) -> ActuarialFrame:
        af = projected(af)
        g = declare(af, af.inception)
        g.pays(
            af.benefit,
            while_in="disabled",
            timing="beginning_of_period",
            name="bonus",
            pattern=af.share,
        )
        af.value_at_start = g.cashflow(af, "bonus").list.sum()
        return af

    ran = run_shocked(the_other_stream, "share")

    # The horizon's boundary pays nothing, so the cash sums to the value at start.
    assert ran["BASE"] == pytest.approx(by_hand(share=0.5), rel=1e-10)
    assert ran["UP"] == pytest.approx(by_hand(share=0.75), rel=1e-10)


def test_a_value_at_entry_a_read_pattern_uses_is_shocked_through_the_fold() -> None:
    def a_share_fixed_at_claim(af: ActuarialFrame) -> ActuarialFrame:
        af = projected(af)
        g = StateGraph("ip_s", states=["active", "disabled", "dead"])
        g.clock("disabled")
        g.probability("active", "disabled", af.inception)
        g.probability("active", "dead", af.death)
        g.probability("disabled", "dead", 0.25)
        g.pays(
            af.benefit,
            while_in="disabled",
            timing="beginning_of_period",
            name="benefit",
            pattern=g.at_entry("disabled", af.share, name="share_at_claim"),
        )
        af.value_at_start = g.reserve(af, given="active", discount=0.0)
        return af

    ran = run_shocked(a_share_fixed_at_claim, "share")

    assert ran["BASE"] == pytest.approx(by_hand(share=0.5), rel=1e-10)
    assert ran["UP"] == pytest.approx(by_hand(share=0.75), rel=1e-10)


def test_a_rate_past_the_state_held_moves_the_reserve_held_there() -> None:
    """The reserve held in 'disabled' runs forward from it: its exit is read."""

    def held_on_claim(af: ActuarialFrame) -> ActuarialFrame:
        af = projected(af)
        g = StateGraph("ip_s", states=["active", "disabled", "dead"])
        g.probability("active", "disabled", af.inception)
        g.probability("active", "dead", af.death)
        g.probability("disabled", "dead", af.leaving)
        g.pays(
            af.benefit,
            while_in="disabled",
            timing="beginning_of_period",
            name="benefit",
        )
        af.value_at_start = g.held_reserve(af, state="disabled", discount=0.0).list.get(
            1
        )
        return af

    ran = run_shocked(held_on_claim, "leaving")

    # At the first boundary the lives on claim are the inceptions, and each is
    # owed 100 now and 100 (1 - e) next month.
    assert ran["BASE"] == pytest.approx(0.3 * 100.0 * 1.75, rel=1e-10)
    assert ran["UP"] == pytest.approx(0.3 * 100.0 * 1.625, rel=1e-10)


# --- each scenario's record, where a rate reads the axis itself ----------------

# One figure per scenario whatever the batch: each batch size checks against it.
AXIS_DIGESTS: dict[str, dict[str, str]] = {}


def reads_the_axis_inline(af: ActuarialFrame) -> ActuarialFrame:
    """Dispatch on the scenario inside a rate, with nothing shocked."""
    af = projected(af)
    stressed = when(af["scenario_id"] == "UP").then(af.inception * 2.0)
    af.value_at_start = declare(af, stressed.otherwise(af.inception)).reserve(
        af, given="active", discount=0.0
    )
    return af


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_rate_reading_the_axis_gives_each_scenario_its_own_identity(
    batch_size: int, tmp_path: Path
) -> None:
    plan = ScenarioRun(
        shocks={"BASE": [], "UP": []},
        aggregations=(
            Sum("value_at_start").alias("value_at_start").over("scenario_id"),
        ),
    )
    ran = plan.run(
        ActuarialFrame(book()),
        reads_the_axis_inline,
        batch_size=batch_size,
        audit=tmp_path / f"{batch_size}.audit.json",
    )
    assert dict(ran.aggregations["value_at_start"].iter_rows()) == pytest.approx(
        {"BASE": 77.0, "UP": 144.0}, rel=1e-10
    )
    record = json.loads((tmp_path / f"{batch_size}.audit.json").read_text())
    digests = record["graph_fingerprint_by_scenario"]

    assert all(digests.values()), digests
    assert digests["BASE"] != digests["UP"]
    assert digests == AXIS_DIGESTS.setdefault("every batch size", digests)


# --- what else stands on the schedule a widened frame now holds ----------------


def widened_book(frequency: str = "monthly") -> ActuarialFrame:
    return with_scenarios(
        ActuarialFrame(book()).projection.set(
            start_date=datetime.date(2025, 1, 31), n_periods=3, frequency=frequency
        ),
        ["BASE", "UP"],
    )


def test_a_widened_weekly_frame_refuses_a_period_method_on_one_value_per_policy() -> (
    None
):
    """No 'month' column says so here: the schedule the frame holds does."""
    wide = widened_book("weekly")

    assert wide._projection is not None  # noqa: SLF001 -- the fact under test
    assert "month" not in wide.columns
    with pytest.raises(ValueError, match="one value per policy, not one per period"):
        wide.previous = wide.inception.projection.previous_period()


def test_t_years_answers_on_a_widened_frame() -> None:
    wide = widened_book()
    wide.t = wide.projection.t_years()
    years = by_row(wide.collect(), "t")

    assert set(years) == set(LIVES)
    for row, got in years.items():
        assert gap(got, [0.0, 1.0 / 12.0, 2.0 / 12.0, 3.0 / 12.0]) <= TOL, row


def test_a_rollforward_answers_on_a_widened_frame() -> None:
    wide = with_scenarios(
        projected(
            ActuarialFrame(
                book().with_columns(
                    av=pl.Series([100.0, 100.0]), growth=pl.Series([0.01, 0.02])
                )
            )
        ),
        ["BASE", "UP"],
    )
    builder = wide.projection.rollforward(states={"av": wide["av"]})
    builder["av"].grow(wide["growth"], label="growth")
    wide.balance = compile_rollforward(builder).expr_for("av")
    balances = by_row(wide.collect(), "balance")

    assert set(balances) == set(LIVES)
    for scenario in ("BASE", "UP"):
        assert gap(balances[(1, scenario)], [101.0, 102.01, 103.0301]) <= TOL
        assert gap(balances[(2, scenario)], [102.0, 104.04, 106.1208]) <= TOL


def test_a_second_projection_on_a_widened_frame_replaces_the_axis() -> None:
    wide = widened_book()
    wide = wide.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=2, frequency="monthly"
    )
    wide.on_claim = declare(wide, wide.inception).occupancy(wide, state="disabled")
    lives = by_row(wide.collect(), "on_claim")

    assert set(lives) == set(LIVES)
    for (pid, scenario), got in lives.items():
        assert gap(got, LIVES[(pid, "BASE")][:3]) <= TOL, (pid, scenario)


def test_for_each_scenario_reads_a_product_after_the_widening() -> None:
    def valued_in_a_batch(af: ActuarialFrame) -> ActuarialFrame:
        af.shock = when(af.scenario_id == "UP").then(2.0).otherwise(1.0)
        af.inc_s = af.inception * af.shock
        af.value_at_start = declare(af, af.inc_s).reserve(
            af, given="active", discount=0.0
        )
        return af

    ran = for_each_scenario(
        projected(ActuarialFrame(book())),
        ["BASE", "UP"],
        as_scenario_model(valued_in_a_batch),
        aggregations=[Sum("value_at_start").alias("total").over("scenario_id")],
        batch_size=1,
    )

    assert dict(ran.aggregations["total"].iter_rows()) == pytest.approx(
        {"BASE": 77.0, "UP": 144.0}, rel=1e-10
    )
