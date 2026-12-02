# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's rate, lowered by the core's own rules on a clocked state's cells.

Each rate is declared through ``StateGraph``'s own leaves, lowered over one
list of cells per policy with the leaves bound in the lowering context, and
held cell by cell to the value the formula gives by hand at that cell's
period, months in the state and entry period.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    EngineNative,
    Lit,
    TimeIn,
    WhenThen,
)
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import kinds
from gaspatchio.frame.lowering.cell_domain import (
    CellFrame,
    cell_binding,
    lower_on_cells,
    pools_exactly,
)
from gaspatchio.frame.lowering.cell_layout import grid_cells
from gaspatchio.frame.lowering.context import Bound, LoweringContext
from gaspatchio.frame.lowering.polars import LoweringError, lower_mask
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate.graph import _as_node

if TYPE_CHECKING:
    from collections.abc import Callable

    from gaspatchio._semantic.ir import BinOpKind, OpNode

HORIZON = 24
VALUATION = datetime.date(2026, 1, 1)
AGES = range(20, 80)


def q(age: int, months: int) -> float:
    """Return the test table's rate at an age and a months-on-claim."""
    return 0.01 + age * 1e-4 + months * 1e-3


@pytest.fixture(scope="module")
def af() -> ActuarialFrame:
    frame = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "issue_age": [30, 47],
                "term_months": [HORIZON, HORIZON],
                "load": [1.5, 2.0],
                "benefit_months": [12, 6],
                "code": ["0.25", "0.25"],
                "issued": [datetime.date(2020, 1, 1), datetime.date(2021, 6, 1)],
                "waited": [datetime.timedelta(days=90), datetime.timedelta(0)],
                "issued_at": [
                    datetime.datetime(2020, 1, 1, 9, 30, tzinfo=datetime.UTC),
                    datetime.datetime(2021, 6, 1, 17, 0, tzinfo=datetime.UTC),
                ],
                "called_at": [datetime.time(9, 30), datetime.time(17, 0)],
            }
        )
    )
    frame = frame.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    frame.attained_age = frame.issue_age + frame.month // 12
    frame.rfr = frame.month * 0.001
    frame.band = when(frame.month < 12).then("early").otherwise("late")
    frame.first_year = frame.month < 12
    return frame


@pytest.fixture(scope="module")
def ctr() -> Table:
    return Table(
        name="cell_domain_ctr",
        source=pl.DataFrame(
            {
                "age": [a for a in AGES for _ in range(HORIZON)],
                "duration": [m for _ in AGES for m in range(HORIZON)],
                "q": [q(a, m) for a in AGES for m in range(HORIZON)],
            }
        ),
        dimensions={"age": "age", "duration": "duration"},
        value="q",
    )


@pytest.fixture(scope="module")
def g() -> StateGraph:
    graph = StateGraph("cells", states=["active", "disabled", "dead"])
    graph.clock("disabled")
    return graph


def on_grid(af: ActuarialFrame, tree: OpNode) -> list[list[float]]:
    """Lower ``tree`` on disabled's full grid, first reached at t = 1, per policy."""
    cells = grid_cells(HORIZON, None, 1)

    def listed(values: np.ndarray, name: str) -> pl.Expr:
        return pl.lit(pl.Series(values)).implode().alias(name)

    frame = (
        af.collect()
        .select(
            "policy_id",
            "attained_age",
            "load",
            "benefit_months",
            "rfr",
            "code",
            "issued",
            "waited",
            "issued_at",
            "called_at",
            "band",
            "first_year",
        )
        .with_columns(
            listed(cells.period, "P"),
            listed(cells.months, "D"),
            listed(cells.entry, "E"),
            listed(np.ones(len(cells)), "ONES"),
        )
    )
    leaves = {
        TimeIn("disabled"): Bound(pl.col("D").alias("g.time_in('disabled')"), "list"),
        AtEntry("age_at_claim"): Bound(
            pl.col("attained_age").list.gather(pl.col("E")).alias("age_at_claim"),
            "list",
        ),
    }
    binding = cell_binding(tree, schema=frame.schema, period=pl.col("P"), leaves=leaves)
    expr = lower_on_cells(
        tree,
        on=LoweringContext(frame=CellFrame.of(frame.schema), cells=binding),
        ones=pl.col("ONES"),
    )
    return frame.select(expr.alias("v"))["v"].to_list()


def by_hand(
    af: ActuarialFrame, f: Callable[[dict[str, Any], int, int, int], float]
) -> list[list[float]]:
    """Give ``f(policy, period, months, entry)`` at every cell, per policy."""
    rows = (
        af.collect().select("attained_age", "load", "benefit_months", "rfr").to_dicts()
    )
    cells = grid_cells(HORIZON, None, 1)
    at = list(
        zip(
            cells.period.tolist(),
            cells.months.tolist(),
            cells.entry.tolist(),
            strict=True,
        )
    )
    return [[f(row, p, d, e) for p, d, e in at] for row in rows]


def test_a_select_rate_reads_attained_age_at_the_period_and_the_months_in_the_state(
    af: ActuarialFrame, ctr: Table, g: StateGraph
) -> None:
    tree = _as_node(
        ctr.lookup(age=af.attained_age, duration=g.time_in("disabled")), role="rate"
    )
    assert on_grid(af, tree) == by_hand(
        af, lambda row, p, d, _e: q(row["attained_age"][p], d)
    )


def test_a_value_at_entry_is_read_at_the_period_the_life_entered(
    af: ActuarialFrame, ctr: Table, g: StateGraph
) -> None:
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    tree = _as_node(
        ctr.lookup(age=age_at_claim, duration=g.time_in("disabled")), role="rate"
    )
    assert on_grid(af, tree) == by_hand(
        af, lambda row, _p, d, e: q(row["attained_age"][e], d)
    )


def test_when_chooses_per_cell(af: ActuarialFrame, ctr: Table, g: StateGraph) -> None:
    on_claim = g.time_in("disabled")
    tree = _as_node(
        when(on_claim < 6)
        .then(0.0)
        .otherwise(ctr.lookup(age=af.attained_age, duration=on_claim)),
        role="rate",
    )
    want = by_hand(
        af, lambda row, p, d, _e: 0.0 if d < 6 else q(row["attained_age"][p], d)
    )
    assert on_grid(af, tree) == want


def test_a_comparison_is_its_indicator_in_arithmetic_and_at_the_root(
    af: ActuarialFrame, g: StateGraph
) -> None:
    tree = _as_node((g.time_in("disabled") < af.benefit_months) * 0.5, role="rate")
    half = by_hand(af, lambda row, _p, d, _e: 0.5 if d < row["benefit_months"] else 0.0)
    assert on_grid(af, tree) == half
    root = BinOp("lt", TimeIn("disabled"), Col("benefit_months"))
    whole = by_hand(
        af, lambda row, _p, d, _e: 1.0 if d < row["benefit_months"] else 0.0
    )
    assert on_grid(af, root) == whole


def test_a_clipped_months_in_the_state_keys_the_table(
    af: ActuarialFrame, ctr: Table, g: StateGraph
) -> None:
    on_claim = g.time_in("disabled")
    tree = _as_node(
        ctr.lookup(age=af.attained_age, duration=on_claim.clip(0, 5)), role="rate"
    )
    want = by_hand(af, lambda row, p, d, _e: q(row["attained_age"][p], min(d, 5)))
    assert on_grid(af, tree) == want


def test_arithmetic_spreads_a_policys_value_and_gathers_a_periods(
    af: ActuarialFrame, g: StateGraph
) -> None:
    tree = _as_node(g.time_in("disabled") * af.load + af.rfr, role="rate")
    want = by_hand(af, lambda row, p, d, _e: d * row["load"] + row["rfr"][p])
    assert on_grid(af, tree) == want


def test_a_constant_and_a_policys_value_are_spread_across_the_cells(
    af: ActuarialFrame,
) -> None:
    assert on_grid(af, Lit(0.02)) == by_hand(af, lambda _row, _p, _d, _e: 0.02)
    assert on_grid(af, Col("load")) == by_hand(af, lambda row, _p, _d, _e: row["load"])


def test_a_table_keyed_on_text_refuses_the_months_in_the_state_in_the_models_words(
    af: ActuarialFrame, g: StateGraph
) -> None:
    bands = Table(
        name="cell_domain_bands",
        source=pl.DataFrame({"band": ["early", "late"], "rate": [0.1, 0.2]}),
        dimensions={"band": "band"},
        value="rate",
    )
    tree = _as_node(bands.lookup(band=g.time_in("disabled")), role="rate")
    with pytest.raises((TypeError, ValueError)) as caught:
        on_grid(af, tree)
    message = str(caught.value)
    assert "g.time_in('disabled') holds numbers" in message, message
    assert "__" not in message, message
    assert "pl.col(" not in message, message


def test_a_lookup_that_misses_names_the_key_as_the_model_wrote_it(
    af: ActuarialFrame,
) -> None:
    young = Table(
        name="cell_domain_young",
        source=pl.DataFrame({"age": list(range(30, 41)), "q": [0.01] * 11}),
        dimensions={"age": "age"},
        value="q",
    )
    tree = _as_node(young.lookup(age=af.attained_age), role="rate")
    with pytest.raises(pl.exceptions.PolarsError) as caught:
        on_grid(af, tree)
    message = str(caught.value)
    assert "key column 'attained_age'" in message, message
    assert "__" not in message, message


@pytest.mark.parametrize(
    ("column", "kind", "move"),
    [
        ("code", "text", "Write the number the text stands for"),
        ("issued", "a date", "table.lookup(key=af.issued_years)"),
        ("issued_at", "a date and time", "table.lookup(key=af.issued_at_days)"),
        (
            "waited",
            "a duration",
            "af.waited_days = af.waited.polars_native().dt.total_days()",
        ),
        ("called_at", "a time of day", "table.lookup(key=af.called_at_hours)"),
        ("band", "text", "Write the number the text stands for"),
    ],
    ids=[
        "text per policy",
        "a date per policy",
        "a date and time per policy",
        "a duration per policy, zero for one",
        "a time of day per policy",
        "text per period",
    ],
)
def test_a_rate_that_is_not_a_number_is_refused_in_the_models_words(
    af: ActuarialFrame, column: str, kind: str, move: str
) -> None:
    """A rate is a number, and the move each kind is given values no other rate.

    Text stands for the number it holds, so its move writes that number. A
    length of time or a moment is no rate, and no count of one is: its move
    builds the count as a column and reads the rate off the basis by it,
    never the count as the rate.
    """
    tree = _as_node(af[column], role="rate")
    with pytest.raises(TypeError) as caught:
        on_grid(af, tree)
    message = str(caught.value)
    assert message.startswith("a state graph's rate: "), message
    assert f"-- the column {column!r} -- is {kind}," in message, message
    assert move in message, message
    if kind != "text":
        assert "is not a rate, and no count of one is." in message, message
        assert "and is never the rate itself." in message, message
        assert "over that" not in message, message
    assert "__" not in message, message


def test_a_stored_flag_is_its_indicator(af: ActuarialFrame) -> None:
    want = by_hand(af, lambda _row, p, _d, _e: 1.0 if p < 12 else 0.0)
    assert on_grid(af, _as_node(af.first_year, role="rate")) == want


def test_a_clock_leaf_outside_a_cell_layout_is_still_refused() -> None:
    ctx = LoweringContext(frame=CellFrame.of({"load": pl.Float64}))
    with pytest.raises(LoweringError, match="section 17"):
        lower_mask(TimeIn("disabled"), ctx)


# --- the pooled rung, proved from the rate's own operations ---------------------------

ON_CLAIM = TimeIn("disabled")
AT_CLAIM = AtEntry("age_at_claim")
ULTIMATE = Call("lookup", (Col("attained_age"),), (("table", "ultimate"),))
SELECT = Call(
    "lookup",
    (AT_CLAIM, Call("clip", (ON_CLAIM, Lit(0), Lit(23)), (("bounds", "both"),))),
    (("table", "select"),),
)
# The worked DLR rate: select for 24 months on claim, then ultimate by attained age.
DLR = WhenThen(BinOp("lt", ON_CLAIM, Lit(24)), SELECT, ULTIMATE)


def proved(tree: OpNode, k: int) -> bool:
    return pools_exactly(
        tree, state="disabled", ultimate_after=k, entries={"age_at_claim"}
    )


@pytest.mark.parametrize(("k", "exact"), [(24, True), (30, True), (23, False)])
def test_the_worked_rate_is_proved_exact_from_the_end_of_its_select_period(
    k: int, *, exact: bool
) -> None:
    assert proved(DLR, k) is exact


def test_a_rate_reading_the_count_or_the_entry_past_the_rung_is_not_proved() -> None:
    assert not proved(SELECT, 24)
    assert not proved(Call("lookup", (AT_CLAIM,), ()), 24)
    assert not proved(ON_CLAIM, 24)
    assert proved(ULTIMATE, 24)
    assert proved(Lit(0.02), 24)
    assert proved(Col("load"), 24)


def test_a_count_clipped_at_or_below_the_rung_is_the_same_past_it() -> None:
    both = Call("clip", (ON_CLAIM, Lit(0), Lit(23)), (("bounds", "both"),))
    upper = Call("clip", (ON_CLAIM, Lit(23)), (("bounds", "upper"),))
    lower = Call("clip", (ON_CLAIM, Lit(2)), (("bounds", "lower"),))
    assert proved(both, 23)
    assert proved(upper, 24)
    assert not proved(both, 22)
    assert not proved(lower, 24)


def test_a_condition_is_read_whichever_side_the_count_is_written() -> None:
    mirrored = WhenThen(BinOp("gt", Lit(24), ON_CLAIM), SELECT, ULTIMATE)
    flipped = WhenThen(BinOp("ge", ON_CLAIM, Lit(24)), ULTIMATE, SELECT)
    assert proved(mirrored, 24)
    assert proved(flipped, 24)
    assert not proved(WhenThen(BinOp("ge", ON_CLAIM, Lit(25)), ULTIMATE, SELECT), 24)
    # 24 <= d is d >= 24, which holds on every cell from 24 on.
    at_least = BinOp("le", Lit(24), ON_CLAIM)
    assert proved(WhenThen(at_least, ULTIMATE, SELECT), 24)
    assert not proved(WhenThen(at_least, SELECT, ULTIMATE), 24)


# On the rung pooled at 24 the months on claim run d = 24, 25, 26, ... A comparison
# against a literal holds on all of them ("true"), fails on all of them ("false"),
# or holds on some and fails on others ("varies"). Each row is read off by hand:
# d < 25 holds at 24 and fails at 25; d <= 24 holds at 24 and fails at 25; d > 24
# fails at 24 and holds at 25; d == 24 holds at 24 only; d != 24 fails at 24 only.
@pytest.mark.parametrize(
    ("op", "c", "truth"),
    [
        ("lt", 23, "false"),
        ("lt", 24, "false"),
        ("lt", 25, "varies"),
        ("le", 23, "false"),
        ("le", 24, "varies"),
        ("le", 25, "varies"),
        ("gt", 23, "true"),
        ("gt", 24, "varies"),
        ("gt", 25, "varies"),
        ("ge", 23, "true"),
        ("ge", 24, "true"),
        ("ge", 25, "varies"),
        ("eq", 23, "false"),
        ("eq", 24, "varies"),
        ("eq", 25, "varies"),
        ("ne", 23, "true"),
        ("ne", 24, "varies"),
        ("ne", 25, "varies"),
    ],
)
def test_every_comparison_of_the_count_is_settled_as_it_reads_on_the_rung(
    op: BinOpKind, c: int, truth: str
) -> None:
    condition = BinOp(op, ON_CLAIM, Lit(c))
    # Settled true takes the ultimate branch here and the select branch below,
    # so each answer pins whether the comparison is settled and which way.
    assert proved(WhenThen(condition, ULTIMATE, SELECT), 24) is (truth == "true")
    assert proved(WhenThen(condition, SELECT, ULTIMATE), 24) is (truth == "false")


def test_a_condition_the_tree_cannot_settle_leaves_the_rate_to_the_kernel() -> None:
    offset = WhenThen(
        BinOp("lt", BinOp("add", ON_CLAIM, Lit(3)), Lit(24)), SELECT, ULTIMATE
    )
    by_column = WhenThen(BinOp("lt", ON_CLAIM, Col("select_months")), SELECT, ULTIMATE)
    assert not proved(offset, 24)
    assert not proved(by_column, 24)


def test_and_and_or_settle_as_logic_does() -> None:
    settled_false = BinOp("and", BinOp("lt", ON_CLAIM, Lit(24)), Col("in_force"))
    unsettled = BinOp("or", BinOp("lt", ON_CLAIM, Lit(24)), Col("in_force"))
    assert proved(WhenThen(settled_false, SELECT, ULTIMATE), 24)
    assert not proved(WhenThen(unsettled, SELECT, ULTIMATE), 24)


def test_another_states_clock_and_an_engine_fragment() -> None:
    assert proved(TimeIn("lapsed"), 24)
    assert not proved(EngineNative("polars", "col('x')", ("x",)), 24)


def test_one_entry_name_written_as_a_string_is_refused() -> None:
    # Read as a collection, the string would be its letters, and the entry it
    # names would not be counted as varying.
    with pytest.raises(TypeError, match=r"such as \{'age_at_claim'\}, not as one"):
        pools_exactly(
            AT_CLAIM, state="disabled", ultimate_after=24, entries="age_at_claim"
        )


def test_a_clock_leaf_is_written_in_a_refusal_as_the_model_wrote_it() -> None:
    """A refusal of a kind shows its operands, and writes the move with them.

    The periods in a state are g.time_in(...), as the model wrote them; a value
    at entry has no spelling of its own -- the model holds it under a name of
    its choosing -- so the move writes it as the value it is.
    """
    assert kinds.shown(TimeIn("disabled")) == "g.time_in('disabled')"
    assert kinds.written(TimeIn("disabled")) == "g.time_in('disabled')"
    assert kinds.shown(AtEntry("age_at_claim")) == "the value at entry 'age_at_claim'"
    assert (
        kinds.written(AtEntry("age_at_claim")) == "(the value at entry 'age_at_claim')"
    )


def test_a_table_keyed_on_text_refuses_a_value_at_entry_in_the_models_words(
    af: ActuarialFrame,
) -> None:
    """The value at entry is named as the model wrote it, converted at its column."""
    bands = Table(
        name="cell_domain_entry_bands",
        source=pl.DataFrame({"band": ["early", "late"], "rate": [0.1, 0.2]}),
        dimensions={"band": "band"},
        value="rate",
    )
    graph = StateGraph("entry_key", states=["active", "disabled", "dead"])
    graph.clock("disabled")
    age_at_claim = graph.at_entry("disabled", af.attained_age, name="age_at_claim")
    tree = _as_node(bands.lookup(band=age_at_claim), role="rate")

    with pytest.raises((TypeError, ValueError)) as caught:
        on_grid(af, tree)

    message = str(caught.value)
    assert "the value at entry 'age_at_claim' holds numbers" in message, message
    assert "A value at entry is fixed from a frame column" in message, message
    assert "__" not in message, message
    assert "pl.col(" not in message, message


def test_a_per_period_column_in_a_condition_is_read_at_the_cell_s_period(
    af: ActuarialFrame, g: StateGraph
) -> None:
    on_claim = g.time_in("disabled")
    tree = _as_node(
        when(af.rfr > 0.005).then(on_claim * 0.001).otherwise(0.02), role="rate"
    )
    want = by_hand(
        af, lambda row, p, d, _e: d * 0.001 if row["rfr"][p] > 0.005 else 0.02
    )

    assert on_grid(af, tree) == want
