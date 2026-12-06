# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: F811 -- the fixtures test_grid declares are taken by name

"""``g.grid(one, of=...)`` shows the cells behind one answer, for one policy.

The table is one row per period, state and periods in the state, read off the
answer's own fold: the lives in each cell, the probabilities the fold read
there, the values fixed at entry, and for a valued answer each stream's value
per life and the reserve the cell holds. ``of=`` names a column a door of this
graph assigned, and the frame holds one row; anything else is refused, naming
what arrived. Asking records nothing on the frame and moves no fingerprint.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio.errors.validation import ValidationError
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph
from gaspatchio.scenarios import with_scenarios
from tests.multistate.test_grid import (  # noqa: F401 -- the fixtures are used by name
    CLAIM_STATES,
    af,
    claim_graph,
    tables,
    termination,
)

if TYPE_CHECKING:
    from gaspatchio.assumptions import Table
    from gaspatchio.column.expression_proxy import ExpressionProxy

# The ties the next task holds every product to; here, the products below.
TOL = 1e-12
CONTRACT = [
    "period",
    "state",
    "periods_in_state",
    "pooled",
    "from_start",
    "lives",
]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def ip_example(n_periods: int = 3, **columns: pl.Series) -> ActuarialFrame:
    """Return ``g.held_reserve``'s example frame: one policy, three months."""
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1],
                "inception": [0.125],
                "death": [0.0625],
                "benefit": [100.0],
                "premium": [10.0],
                **columns,
            }
        )
    )
    return frame.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=n_periods, frequency="monthly"
    )


def ip_graph(frame: ActuarialFrame, name: str = "ip") -> StateGraph:
    """Return ``g.held_reserve``'s example product, declared on ``frame``."""
    g = StateGraph(name, states=["active", "disabled", "dead"])
    g.probability("active", "disabled", frame.inception)
    g.probability("disabled", "dead", 0.25)
    g.probability("active", "dead", frame.death)
    g.pays(frame.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    g.collects(
        frame.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    return g


@pytest.fixture
def example() -> tuple[ActuarialFrame, StateGraph]:
    """Return the example frame with its four answers, and its product."""
    frame = ip_example()
    g = ip_graph(frame)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    frame.on_claim = g.occupancy(frame, state="disabled")
    frame.premium_paid = g.cashflow(frame, "premium")
    frame.value_at_start = g.reserve(frame, given="active", discount=0.04)
    return frame, g


def clocked(
    frame: ActuarialFrame,
    tables: dict[str, Table],
    *,
    ultimate_after: int | None = None,
    recovers: bool = False,
) -> StateGraph:
    """Return income protection clocked on claim, a benefit and a premium on it.

    ``recovers`` adds a move back from claim, so a claim the projection
    opens can reach the grid of lives that started on claim.
    """
    if ultimate_after is None and not recovers:
        g = claim_graph(frame, tables, lambda _af, ctr: ctr)
    else:
        g = StateGraph("ip", states=CLAIM_STATES)
        g.clock("disabled", ultimate_after=ultimate_after)
        ctr = termination(g, frame, tables)
        g.probability("active", "disabled", tables["ix"].lookup(age=frame.attained_age))
        g.probability("active", "dead", tables["qx"].lookup(age=frame.attained_age))
        g.probability("disabled", "off_claim", ctr)
        if recovers:
            g.probability("disabled", "active", ctr * 0.5)
    g.pays(
        frame.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
    )
    g.collects(
        frame.load, while_in="active", timing="beginning_of_period", name="premium"
    )
    return g


def projected(frame: ActuarialFrame, n_periods: int = 6) -> ActuarialFrame:
    return frame.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=n_periods, frequency="monthly"
    )


def held_ties_out(cells: pl.DataFrame, column: list[float], state: str) -> None:
    """Assert the reserve in ``state``'s cells sums to ``column`` in every period."""
    by_period = (
        cells.filter(pl.col("state") == state)
        .group_by("period")
        .agg(pl.col("reserve").sum())
        .sort("period")
    )
    got = np.zeros(len(column))
    got[by_period.get_column("period").to_numpy()] = by_period.get_column(
        "reserve"
    ).to_numpy()
    want = np.asarray(column)
    assert np.allclose(got, want, rtol=TOL, atol=TOL * np.abs(want).max()), (got, want)


def no_cell_twice(cells: pl.DataFrame) -> None:
    keys = ["period", "state", "periods_in_state", "from_start"]
    assert cells.select(keys).is_duplicated().sum() == 0, cells


# --- the table's shape --------------------------------------------------------------


def test_the_grid_is_one_row_per_period_state_and_time_in_state(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    frame = projected(af)
    g = clocked(frame, tables)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    one = frame.filter(frame.attained_age == 40)
    cells = g.grid(one, of="dlr")
    assert cells.columns == [
        *CONTRACT,
        "rate__active__disabled",
        "rate__active__dead",
        "rate__disabled__off_claim",
        "entry__age_at_claim",
        "value__benefit",
        "value__premium",
        "value_net",
        "reserve",
    ]
    assert dict(cells.schema) | {"entry__age_at_claim": pl.Int64} == {
        "period": pl.Int64,
        "state": pl.String,
        "periods_in_state": pl.Int64,
        "pooled": pl.Boolean,
        "from_start": pl.Boolean,
        "lives": pl.Float64,
        "rate__active__disabled": pl.Float64,
        "rate__active__dead": pl.Float64,
        "rate__disabled__off_claim": pl.Float64,
        "entry__age_at_claim": pl.Int64,
        "value__benefit": pl.Float64,
        "value__premium": pl.Float64,
        "value_net": pl.Float64,
        "reserve": pl.Float64,
    }
    no_cell_twice(cells)
    # Sorted by period, the states as declared, periods in the state, the lane.
    rank = {state: i for i, state in enumerate(CLAIM_STATES)}
    order = cells.with_columns(
        pl.col("state").replace_strict(rank, return_dtype=pl.Int64).alias("r")
    )
    assert order.equals(order.sort(["period", "r", "periods_in_state", "from_start"]))
    assert not cells.get_column("from_start").any()
    # The full grid on claim: d = 0 ..= t - 1 at period t, each reached cell once.
    on_claim = cells.filter(pl.col("state") == "disabled")
    assert on_claim.height == sum(range(1, 7))
    assert on_claim.get_column("pooled").not_().all()
    # The reserve is the lives times the net value, and ties out to the column.
    assert (
        cells.get_column("reserve")
        == cells.get_column("lives") * cells.get_column("value_net")
    ).all()
    held_ties_out(cells, one.collect().get_column("dlr").item().to_list(), "disabled")
    # A rate is the one the fold read in that cell, and none at the last boundary.
    ctr = on_claim.filter(pl.col("period") < 6).get_column("rate__disabled__off_claim")
    assert ctr.null_count() == 0
    assert set(ctr.to_list()) == {0.2, 0.15}
    assert (
        on_claim.filter(pl.col("period") == 6)
        .get_column("rate__disabled__off_claim")
        .null_count()
        == 6
    )
    # The value at entry is the attained age in the period the claim began.
    assert on_claim.get_column("entry__age_at_claim").unique().to_list() == [40]


def test_an_unclocked_state_has_one_cell_a_period(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    cells = g.grid(frame, of="dlr")
    assert cells.get_column("periods_in_state").null_count() == cells.height
    assert cells.group_by("period", "state").len().get_column("len").max() == 1
    # Dead and disabled are first reached a period in; active at the start.
    assert cells.filter(pl.col("period") == 0).get_column("state").to_list() == [
        "active"
    ]
    assert cells.height == 1 + 3 * 3
    # The table g.grid's docstring prints.
    on_claim = cells.filter(pl.col("state") == "disabled").select(
        "period", "lives", "value__benefit", "reserve"
    )
    assert on_claim.get_column("period").to_list() == [1, 2, 3]
    for column, printed in (
        ("lives", [0.125, 0.1953125, 0.229004]),
        ("value__benefit", [174.185034, 99.673694, 0.0]),
        ("reserve", [21.773129, 19.467518, 0.0]),
    ):
        assert on_claim.get_column(column).to_list() == pytest.approx(
            printed, abs=1e-6
        ), column


def test_the_value_columns_are_absent_for_an_occupancy_answer(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    cells = g.grid(frame, of="on_claim")
    assert cells.columns == [
        *CONTRACT,
        "rate__active__disabled",
        "rate__disabled__dead",
        "rate__active__dead",
    ]
    lives = cells.filter(pl.col("state") == "disabled").get_column("lives").to_list()
    assert lives == frame.collect().get_column("on_claim").item().to_list()[1:]


def test_a_cashflow_answer_has_its_cashflow(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    cells = g.grid(frame, of="premium_paid")
    assert cells.columns == [
        *CONTRACT,
        "rate__active__disabled",
        "rate__disabled__dead",
        "rate__active__dead",
        "cashflow",
    ]
    paid = cells.group_by("period").agg(pl.col("cashflow").sum()).sort("period")
    assert paid.get_column("cashflow").to_list() == (
        frame.collect().get_column("premium_paid").item().to_list()
    )
    # Only the active lives pay the premium, and nothing is paid at the end.
    assert (
        cells.filter(pl.col("state") != "active").get_column("cashflow") == 0.0
    ).all()


def test_a_value_at_the_start_is_the_starting_cell_s_net_value(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    cells = g.grid(frame, of="value_at_start")
    start = cells.filter(pl.col("period") == 0)
    assert start.get_column("state").to_list() == ["active"]
    assert start.get_column("value_net").item() == pytest.approx(
        frame.collect().get_column("value_at_start").item(), rel=TOL
    )


def test_the_pooled_cell_appears_once_and_says_so(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    frame = projected(af)
    g = clocked(frame, tables, ultimate_after=2)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    one = frame.filter(frame.attained_age == 41)
    cells = g.grid(one, of="dlr")
    no_cell_twice(cells)
    on_claim = cells.filter(pl.col("state") == "disabled")
    pooled = on_claim.filter(pl.col("pooled"))
    assert pooled.get_column("periods_in_state").unique().to_list() == [2]
    # First reached at t = 3: a claim opened in period 0 is 2 periods in.
    assert pooled.get_column("period").to_list() == [3, 4, 5, 6]
    assert on_claim.get_column("periods_in_state").max() == 2
    held_ties_out(cells, one.collect().get_column("dlr").item().to_list(), "disabled")


def test_a_life_starting_on_claim_past_the_pool_keeps_its_own_row_there(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Five months on claim, pooled at two: the starting cohort starts on the rung.

    A move back from claim lets a claim the projection opens reach the rung
    too, from period 4. The fold keeps the two apart, and so does the table:
    two rows on the rung, the starting cohort's ``from_start``.
    """
    frame = projected(af, n_periods=8)
    g = clocked(frame, tables, ultimate_after=2, recovers=True)
    entry = {"age_at_claim": frame.attained_age}
    frame.dlr = g.held_reserve(
        frame,
        state="disabled",
        discount=0.04,
        given="disabled",
        time_in=5,
        entry=entry,
    )
    frame.on_claim = g.occupancy(
        frame, state="disabled", given="disabled", time_in=5, entry=entry
    )
    one = frame.filter(frame.attained_age == 40)
    cells = g.grid(one, of="dlr")
    no_cell_twice(cells)
    on_claim = cells.filter(pl.col("state") == "disabled")
    start = on_claim.filter(pl.col("period") == 0)
    assert start.select("periods_in_state", "pooled", "from_start", "lives").rows() == [
        (2, True, True, 1.0)
    ]
    rung = on_claim.filter(pl.col("pooled"))
    assert rung.filter(pl.col("from_start")).get_column("period").to_list() == list(
        range(9)
    )
    assert rung.filter(~pl.col("from_start")).get_column("period").to_list() == [
        4,
        5,
        6,
        7,
        8,
    ]
    assert (
        cells.get_column("reserve")
        == cells.get_column("lives") * cells.get_column("value_net")
    ).all()
    held_ties_out(cells, one.collect().get_column("dlr").item().to_list(), "disabled")
    lives = g.grid(one, of="on_claim")
    summed = (
        lives.filter(pl.col("state") == "disabled")
        .group_by("period")
        .agg(pl.col("lives").sum())
        .sort("period")
    )
    want = one.collect().get_column("on_claim").item().to_list()
    assert summed.get_column("lives").to_list() == pytest.approx(want, rel=TOL)


def test_a_pool_the_seed_reads_apart_shows_each_cohort_its_own_row() -> None:
    """The starting cohort's age at claim is 45 and every claim opened since 40.

    Termination reads the age at claim past the rung, so the two leave the
    pooled cell at different rates and hold different values there. Each is
    its own row with its own rate, value at entry and value, and the reserve
    is the lives times the net value on every row.
    """
    frame = ip_example(n_periods=8, attained_age=pl.Series([40]))
    g = StateGraph("ip", states=CLAIM_STATES)
    g.clock("disabled", ultimate_after=2)
    age = g.at_entry("disabled", frame.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.1)
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "off_claim", 0.1 + (age - 40) * 0.01)
    g.probability("disabled", "active", 0.05)
    g.pays(frame.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    frame.dlr = g.held_reserve(
        frame,
        state="disabled",
        discount=0.04,
        given="disabled",
        time_in=5,
        entry={"age_at_claim": frame.attained_age + 5},
    )
    cells = g.grid(frame, of="dlr")
    no_cell_twice(cells)
    held_ties_out(cells, frame.collect().get_column("dlr").item().to_list(), "disabled")
    assert (
        cells.get_column("reserve")
        == cells.get_column("lives") * cells.get_column("value_net")
    ).all()
    rung = cells.filter(pl.col("pooled") & pl.col("period").is_between(4, 7))
    assert rung.select("period", "from_start").rows() == [
        (t, lane) for t in range(4, 8) for lane in (False, True)
    ]
    projected_since = rung.filter(~pl.col("from_start"))
    from_start = rung.filter(pl.col("from_start"))
    assert (
        projected_since.get_column("rate__disabled__off_claim").to_list() == [0.1] * 4
    )
    assert (
        from_start.get_column("rate__disabled__off_claim").to_list()
        == [0.1 + 5 * 0.01] * 4
    )
    assert projected_since.get_column("entry__age_at_claim").to_list() == [40] * 4
    assert from_start.get_column("entry__age_at_claim").to_list() == [45] * 4
    # In the last period only the benefit at its end is left, the same for both.
    apart = projected_since.get_column("value_net") != from_start.get_column(
        "value_net"
    )
    assert apart.to_list() == [True, True, True, False]


def test_a_life_starting_on_claim_is_shown_at_its_own_time_in_state(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    frame = projected(af)
    g = clocked(frame, tables)
    frame.dlr = g.held_reserve(
        frame,
        state="disabled",
        discount=0.04,
        given="disabled",
        time_in=3,
        entry={"age_at_claim": frame.attained_age},
    )
    one = frame.filter(frame.attained_age == 41)
    cells = g.grid(one, of="dlr")
    no_cell_twice(cells)
    # No move back from claim: the lane is the only claim, three months in at t = 0.
    on_claim = cells.filter(pl.col("state") == "disabled")
    assert on_claim.get_column("periods_in_state").to_list() == list(range(3, 10))
    assert on_claim.get_column("entry__age_at_claim").unique().to_list() == [41]
    held_ties_out(cells, one.collect().get_column("dlr").item().to_list(), "disabled")


def test_a_policy_s_cells_run_to_its_own_horizon() -> None:
    """Two terms valued together; each policy's cells stop at its own last boundary."""
    for pid, term in ((1, 3), (2, 5)):
        frame = ActuarialFrame(
            pl.DataFrame(
                {
                    "policy_id": [1, 2],
                    "term_months": [3, 5],
                    "inception": [0.125, 0.125],
                    "death": [0.0625, 0.0625],
                    "benefit": [100.0, 100.0],
                    "premium": [10.0, 10.0],
                }
            )
        ).projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="term_months",
            until_value="term_months",
            frequency="monthly",
        )
        g = ip_graph(frame)
        frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
        # The frame filters itself: it is this policy's alone from here.
        one = frame.filter(frame.policy_id == pid)
        cells = g.grid(one, of="dlr")
        assert cells.get_column("period").max() == term
        held_ties_out(
            cells, one.collect().get_column("dlr").item().to_list(), "disabled"
        )


def test_a_zero_term_has_one_cell_as_its_answer_has_one_boundary() -> None:
    """A term of 0 lays one boundary and no periods, so one cell holds nothing.

    The life sits whole in its starting state at the one boundary, and with no
    period to run there is nothing to value: the answer and every value are 0.
    (A null term is refused at set(), GitHub #189.)
    """
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1],
                "term_months": pl.Series([0], dtype=pl.Int64),
                "inception": [0.125],
                "death": [0.0625],
                "benefit": [100.0],
                "premium": [10.0],
            }
        )
    ).projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    g = ip_graph(frame)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    assert frame.collect().get_column("dlr").item().to_list() == [0.0]
    cells = g.grid(frame, of="dlr")
    assert cells.columns[: len(CONTRACT)] == CONTRACT
    assert cells.to_dicts() == [
        {
            "period": 0,
            "state": "active",
            "periods_in_state": None,
            "pooled": False,
            "from_start": False,
            "lives": 1.0,
            "rate__active__disabled": None,
            "rate__disabled__dead": None,
            "rate__active__dead": None,
            "value__benefit": 0.0,
            "value__premium": 0.0,
            "value_net": 0.0,
            "reserve": 0.0,
        }
    ]


# --- what is refused ----------------------------------------------------------------


def test_more_than_one_row_is_refused_with_the_count(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    frame = projected(af)
    g = clocked(frame, tables)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    with pytest.raises(ValidationError) as caught:
        g.grid(frame, of="dlr")
    message = str(caught.value)
    assert "2 rows" in message, message
    assert "filter" in message, message


def test_one_policy_under_two_scenarios_is_refused_with_the_count() -> None:
    wide = with_scenarios(ip_example(), ["BASE", "UP"])
    g = ip_graph(wide)
    wide.dlr = g.held_reserve(wide, state="disabled", discount=0.04)
    with pytest.raises(ValidationError) as caught:
        g.grid(wide.filter(wide.policy_id == 1), of="dlr")
    message = str(caught.value)
    assert "2 rows" in message, message
    assert "scenario" in message, message


def test_no_rows_is_refused(example: tuple[ActuarialFrame, StateGraph]) -> None:
    frame, g = example
    with pytest.raises(ValidationError) as caught:
        g.grid(frame.filter(frame.policy_id == 99), of="dlr")
    message = str(caught.value)
    assert "no rows" in message, message
    assert "filter" in message, message


DOORS = ("g.occupancy", "g.cashflow", "g.held_reserve", "g.reserve")


def test_a_column_built_from_an_answer_is_refused(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    frame.twice = frame.dlr * 2
    frame.dlr_alias = frame.dlr
    frame.chosen = when(frame.policy_id == 1).then(frame.dlr).otherwise(frame.dlr * 0)
    for column in ("twice", "dlr_alias", "chosen"):
        with pytest.raises(ValidationError) as caught:
            g.grid(frame, of=column)
        message = str(caught.value)
        assert f"af.{column}" in message, message
        for door in DOORS:
            assert door in message, (door, message)
        # The move is to read each answer's own column, never this one again.
        assert "one door call assigned" in message, message
        assert "through each answer's own column" in message, message
        assert "such as of='dlr'" not in message, message


def test_another_graph_s_answer_is_refused(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    other = ip_graph(frame, name="other")
    frame.other_dlr = other.held_reserve(frame, state="disabled", discount=0.04)
    with pytest.raises(ValidationError) as caught:
        g.grid(frame, of="other_dlr")
    message = str(caught.value)
    assert "af.other_dlr" in message, message
    assert "'other'" in message, message
    assert "'ip'" in message, message


def test_a_column_that_is_data_is_refused(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    for column in ("benefit", "no_such_column"):
        with pytest.raises(ValidationError) as caught:
            g.grid(frame, of=column)
        message = str(caught.value)
        assert f"af.{column}" in message, message
        for door in DOORS:
            assert door in message, (door, message)


def test_a_null_rate_is_refused_as_the_answer_refuses_it() -> None:
    """A null the product reads stops the fold; the grid says what the answer says."""
    frame = ip_example(inception=pl.Series([None], dtype=pl.Float64))
    g = ip_graph(frame)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    with pytest.raises(pl.exceptions.PolarsError) as answered:
        frame.collect()
    with pytest.raises(pl.exceptions.PolarsError) as gridded:
        g.grid(frame, of="dlr")
    assert str(gridded.value) == str(answered.value)
    assert "'active' -> 'disabled'" in str(gridded.value)


# --- asking changes nothing -----------------------------------------------------------


def test_asking_for_the_grid_records_nothing(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    frame, g = example
    before = (frame.graph.fingerprint(), g.fingerprint(), frame.columns)
    log = len(frame._calculations)  # noqa: SLF001 -- the frame's own log
    for of in ("dlr", "on_claim", "premium_paid", "value_at_start"):
        g.grid(frame, of=of)
    assert (frame.graph.fingerprint(), g.fingerprint(), frame.columns) == before
    assert len(frame._calculations) == log  # noqa: SLF001 -- the frame's own log


@pytest.mark.parametrize("moved", ["inception", "benefit"])
def test_an_input_written_again_after_the_answer_is_refused(moved: str) -> None:
    """The answer was valued on the input as it stood; the cells would read it anew.

    ``inception`` is a rate the fold reads, ``benefit`` an amount the line
    multiplies by. A column neither reads moves nothing.
    """
    frame = ip_example()
    g = ip_graph(frame)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    frame.unread = frame.premium * 2
    assert g.grid(frame, of="dlr").height == 10
    setattr(frame, moved, getattr(frame, moved) * 2)
    with pytest.raises(ValidationError) as caught:
        g.grid(frame, of="dlr")
    message = str(caught.value)
    assert f"af.{moved} was written again after af.dlr was valued" in message, message


def test_a_frame_selected_down_to_its_outputs_is_refused_naming_what_it_lost(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    """A model that ends in ``af.select([...])`` keeps the answer, not its inputs.

    The refusal names the columns the model wrote, never the fold's own, and
    the move.
    """
    frame, g = example
    frame.select(["policy_id", "dlr", "benefit"])
    with pytest.raises(ValidationError) as caught:
        g.grid(frame, of="dlr")
    message = str(caught.value)
    for gone in ("af.inception", "af.death", "af.premium", "af.num_proj_months"):
        assert gone in message, message
    assert "af.benefit," not in message, message
    assert "__state_graph" not in message, message
    assert "before that select or drop" in message, message


@pytest.mark.parametrize(
    ("dropped", "read_by"),
    [
        ("inception", "the product's rates"),
        ("premium", "the amount of 'premium'"),
        ("num_proj_months", "the projection's horizon"),
    ],
)
def test_a_frame_with_an_input_dropped_is_refused_naming_it(
    example: tuple[ActuarialFrame, StateGraph], dropped: str, read_by: str
) -> None:
    """``af.drop(...)`` of a column the answer reads is refused, naming it."""
    frame, g = example
    frame.drop(dropped)
    with pytest.raises(ValidationError) as caught:
        g.grid(frame, of="dlr")
    message = str(caught.value)
    assert f"no longer holds 1 of them: af.{dropped}, read by {read_by}" in message
    assert "__state_graph" not in message, message


def test_a_frame_that_keeps_every_input_answers_after_a_select(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    """A selection that keeps what the answer reads leaves the grid as it was."""
    frame, g = example
    before = g.grid(frame, of="dlr")
    frame.select(["dlr", "inception", "death", "benefit", "premium", "num_proj_months"])
    assert g.grid(frame, of="dlr").equals(before)


# --- answers added together are not an answer -----------------------------------------


def test_an_answer_added_to_itself_is_refused(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    """Twice the reserve is not a reserve, whichever streams each reads."""
    frame, g = example

    def held(payments: list[str] | None = None) -> ExpressionProxy:
        return g.held_reserve(frame, state="disabled", discount=0.04, payments=payments)

    frame.twice = held() + held()
    frame.benefit_twice = held(["benefit"]) + held(["benefit"])
    for column, said in (
        ("twice", "is not one, as the door wrote it"),
        ("benefit_twice", "values the stream 'benefit' 2 times"),
    ):
        with pytest.raises(ValidationError) as caught:
            g.grid(frame, of=column)
        message = str(caught.value)
        assert f"af.{column}" in message, message
        assert said in message, message
        for door in DOORS:
            assert door in message, (door, message)


def test_answers_of_two_door_calls_added_together_are_refused(
    example: tuple[ActuarialFrame, StateGraph],
) -> None:
    """A stream paid plus a stream collected, read by two lines; and two states."""
    frame, g = example
    frame.paid_then_collected = g.held_reserve(
        frame, state="disabled", discount=0.04, payments=["benefit"]
    ) + g.held_reserve(frame, state="disabled", discount=0.04, payments=["premium"])
    frame.collected_then_paid = g.held_reserve(
        frame, state="disabled", discount=0.04, payments=["premium"]
    ) + g.held_reserve(frame, state="disabled", discount=0.04, payments=["benefit"])
    frame.two_states = g.cashflow(frame, "benefit") + g.held_reserve(
        frame, state="active", discount=0.04, payments=["benefit"]
    )
    frame.two_discounts = g.held_reserve(
        frame, state="disabled", discount=0.04, payments=["benefit"]
    ) + g.held_reserve(frame, state="disabled", discount=0.05, payments=["benefit"])
    for column in (
        "paid_then_collected",
        "collected_then_paid",
        "two_states",
        "two_discounts",
    ):
        with pytest.raises(ValidationError) as caught:
            g.grid(frame, of=column)
        message = str(caught.value)
        assert f"af.{column}" in message, message
        for door in DOORS:
            assert door in message, (door, message)


def test_paid_streams_read_apart_and_added_are_the_door_s_own_tree() -> None:
    """Two paid streams read by two lines are, node for node, one line reading both.

    The operation tree records no line a term came from, and this sum is the
    tree ``g.held_reserve(..., payments=[both])`` writes. It is that answer,
    and its cells tie out to it.
    """
    frame = ip_example(lump=pl.Series([1000.0]))
    g = ip_graph(frame)
    g.pays(frame.lump, on=("active", "dead"), name="death_benefit")

    def held(payments: list[str]) -> ExpressionProxy:
        return g.held_reserve(frame, state="active", discount=0.04, payments=payments)

    frame.summed = held(["benefit"]) + held(["death_benefit"])
    frame.both = held(["benefit", "death_benefit"])
    log = {record.column: record.node for record in frame._calculation_records()}  # noqa: SLF001 -- the frame's own log
    assert log["summed"] == log["both"]
    cells = g.grid(frame, of="summed")
    held_ties_out(
        cells, frame.collect().get_column("summed").item().to_list(), "active"
    )


# --- each cell's rate and value at entry, against its own formula -------------


def moving_product(
    periods: int, ultimate_after: int | None
) -> tuple[ActuarialFrame, StateGraph]:
    """Return a claim product whose rates move by period, months on claim and age.

    Inception is ``0.01 + 0.002 t``; the age fixed at claim is ``40 + 0.5 t``
    in the period the claim began; termination is ``0.05 + 0.01 min(d, 2)``,
    plus ``0.001 (age at claim - 40)`` on the full grid, where nothing pools.
    """
    frame = ip_example(n_periods=periods, age_seed=pl.Series([47.0]))
    frame.inc = 0.01 + frame.month * 0.002
    frame.age = 40.0 + frame.month * 0.5
    g = StateGraph("ip", states=CLAIM_STATES)
    g.clock("disabled", ultimate_after=ultimate_after)
    age = g.at_entry("disabled", frame.age, name="age_at_claim")
    on_claim = g.time_in("disabled")
    termination = 0.05 + on_claim.clip(0, 2) * 0.01
    if ultimate_after is None:
        termination = termination + (age - 40) * 0.001
    g.probability("active", "disabled", frame.inc)
    g.probability("active", "dead", 0.01)
    g.probability("disabled", "off_claim", termination)
    g.probability("disabled", "active", 0.02)
    g.pays(frame.benefit, while_in="disabled", timing="end_of_period", name="benefit")
    return frame, g


@pytest.mark.parametrize(
    ("ultimate_after", "seed"),
    [(None, None), (2, None), (None, 3), (2, 3)],
    ids=["full", "pooled", "seeded", "seeded-pooled"],
)
def test_every_cell_reads_its_own_period_time_in_state_and_entry(
    ultimate_after: int | None, seed: int | None
) -> None:
    """Rates and values at entry that move by period, time in state and entry.

    Inception moves by period, the age fixed at claim by the period the claim
    began, termination by the months on claim and, on the full grid, the age
    at claim. Every row's rates and value at entry are its own formula at its
    own period ``t``, periods in the state ``d`` and entry period ``t - d``;
    the starting cohort's value at entry is its seed.
    """
    periods = 6
    frame, g = moving_product(periods, ultimate_after)
    seeds: dict[str, object] = (
        {}
        if seed is None
        else {
            "given": "disabled",
            "time_in": seed,
            "entry": {"age_at_claim": frame.age_seed},
        }
    )
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04, **seeds)  # type: ignore[arg-type]
    cells = g.grid(frame, of="dlr")
    no_cell_twice(cells)
    held_ties_out(cells, frame.collect().get_column("dlr").item().to_list(), "disabled")

    def expected(row: dict[str, object]) -> dict[str, object]:
        t, d, state = row["period"], row["periods_in_state"], row["state"]
        assert isinstance(t, int)
        out: dict[str, object] = {
            "rate__active__disabled": None,
            "rate__active__dead": None,
            "rate__disabled__off_claim": None,
            "rate__disabled__active": None,
            "entry__age_at_claim": None,
        }
        if state == "disabled":
            assert isinstance(d, int)
            entered = 47.0 if row["from_start"] else 40.0 + (t - d) * 0.5
            out["entry__age_at_claim"] = entered
            if t < periods:
                rate = 0.05 + min(d, 2) * 0.01
                if ultimate_after is None:
                    rate = rate + (entered - 40) * 0.001
                out["rate__disabled__off_claim"] = rate
                out["rate__disabled__active"] = 0.02
        if state == "active" and t < periods:
            out["rate__active__disabled"] = 0.01 + t * 0.002
            out["rate__active__dead"] = 0.01
        return out

    rows = cells.to_dicts()
    for row in rows:
        want = expected(row)
        assert {key: row[key] for key in want} == want, row
    on_claim_rows = [row for row in rows if row["state"] == "disabled"]
    lane = [row for row in on_claim_rows if row["from_start"]]
    if seed is None:
        assert not lane
    else:
        k = ultimate_after
        assert [row["periods_in_state"] for row in lane] == [
            seed + t if k is None else min(seed + t, k) for t in range(periods + 1)
        ]
    if ultimate_after is not None:
        assert max(row["periods_in_state"] for row in on_claim_rows) == ultimate_after


# --- pooled is the model's ultimate_after --------------------------------------


@pytest.mark.parametrize("periods", [3, 6])
def test_pooled_is_the_model_s_ultimate_after_on_any_horizon(
    af: ActuarialFrame, tables: dict[str, Table], periods: int
) -> None:
    """Over 3 periods no claim goes past the rung, so the fold lays the full grid.

    The cell two months on claim at period 3 is past ``ultimate_after=2``
    either way, and says so on both horizons.
    """
    frame = projected(af, n_periods=periods)
    g = clocked(frame, tables, ultimate_after=2)
    frame.dlr = g.held_reserve(frame, state="disabled", discount=0.04)
    one = frame.filter(frame.attained_age == 40)
    cells = g.grid(one, of="dlr").filter(pl.col("state") == "disabled")
    cell = cells.filter((pl.col("period") == 3) & (pl.col("periods_in_state") == 2))
    assert cell.get_column("pooled").to_list() == [True]
    assert (
        cells.get_column("pooled") == (cells.get_column("periods_in_state") >= 2)
    ).all()


def test_a_starting_cohort_past_the_rung_on_the_last_boundary_says_pooled(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Pooled at 2 over 3 periods, the starting cohort ends 3 periods on claim.

    No life goes past the rung inside the horizon, so the fold lays the full
    grid, and the lane reaches 3 periods on claim at the last boundary: past
    ``ultimate_after``, and so pooled.
    """
    frame = projected(af, n_periods=3)
    g = clocked(frame, tables, ultimate_after=2)
    frame.dlr = g.held_reserve(
        frame,
        state="disabled",
        discount=0.04,
        given="disabled",
        time_in=0,
        entry={"age_at_claim": frame.attained_age},
    )
    one = frame.filter(frame.attained_age == 40)
    lane = g.grid(one, of="dlr").filter(pl.col("from_start"))
    assert lane.select("periods_in_state", "pooled").rows() == [
        (0, False),
        (1, False),
        (2, True),
        (3, True),
    ]
