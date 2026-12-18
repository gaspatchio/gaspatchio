# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A declared product's lives, read on a frame: one fold per valuation, put on once.

The frame puts a valuation's fold on its plan where a read of it is first
assigned, as it puts a compiled rollforward's struct there, and every later
read of the same valuation reads that one fold. The fold reads the product's
inputs as they stood at that first read. So a read written after one of them
was written again is refused, naming the input and both lines. The fold's
columns are the frame's own working:
- no result, schema, batch file or graph shows it;
- a column of the model's own cannot take its prefix;
- a run cut into batches reads the fold as the per-policy step it is.
"""

from __future__ import annotations

import datetime
import json
import re
import sys
import warnings
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
import polars.selectors as cs
import pytest

from gaspatchio import ActuarialFrame, _shape, compile_rollforward, when
from gaspatchio.curves import Curve
from gaspatchio.frame import _across_rows
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import artefacts, state_graph_fold, value_reads
from gaspatchio.frame.lowering.state_graph_fold import occupancy_column, stream_expr
from gaspatchio.frame.lowering.state_graph_spec import (
    STATE_GRAPH_PREFIX,
    fold_column,
    fold_columns,
    is_state_graph_column,
)
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._fold import Prepared, fold, prepare
from gaspatchio.scenarios import Sum, run_aggregated, run_to_parquet, with_scenarios
from tests.multistate.ip_book import VALUATION, ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.occupancy_reads import read
from tests.multistate.referee import solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_plan import TOL, gap

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from gaspatchio.assumptions import Table
    from gaspatchio.column.expression_proxy import ExpressionProxy
    from gaspatchio.frame.lowering.context import LoweringContext
    from gaspatchio.frame.lowering.state_graph_spec import FoldSpec

CLAIMS = [(55, 3), (60, 30)]
PREFIX = STATE_GRAPH_PREFIX
RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the filed types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("state_graph_door")


def book() -> pl.DataFrame:
    return policies(
        [age for age, _ in CLAIMS],
        months_on_claim=[d for _, d in CLAIMS],
        age_at_claim=[age + (-d) // 12 for age, d in CLAIMS],
    )


@pytest.fixture
def af() -> ActuarialFrame:
    return projected(book())


def referee(age: int) -> dict[str, list[float]]:
    """Return each state's lives for one active policy, by the per-cell referee."""
    return solve(ip_ref_model(age, 1.0, None), "active").occupancy


def lives(out: pl.DataFrame, column: str) -> dict[int, list[float]]:
    return dict(zip(out["policy_id"].to_list(), out[column].to_list(), strict=True))


def counted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Count the folds the frame lays on its plan, by the valuation each one folds."""
    laid: list[str] = []
    real = state_graph_fold.materialise

    def counting(
        plan: pl.LazyFrame, *, frame: object, spec: FoldSpec, **rest: object
    ) -> pl.LazyFrame:
        laid.append(spec.column)
        return real(plan, frame=frame, spec=spec, **rest)

    monkeypatch.setattr(state_graph_fold, "materialise", counting)
    return laid


@pytest.mark.parametrize("engine", ["in-memory", "streaming"])
def test_a_read_assigned_answers_the_referee_policy_by_policy(
    af: ActuarialFrame, tables: dict[str, Table], engine: str
) -> None:
    """collect() on both engines answers the per-cell referee."""
    af.on_claim = read(af, declare(af, tables), state="disabled")
    got = lives(af.collect(engine=engine), "on_claim")
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        assert gap(got[pid], referee(age)["disabled"]) <= TOL, pid


def test_two_reads_of_one_valuation_lay_one_fold_on(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reading again with nothing moved reuses the fold the first read laid on."""
    laid = counted(monkeypatch)
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    af.active = read(af, g, state="active")
    af.on_claim_again = read(af, g, state="disabled")
    assert len(laid) == 1
    assert list(af._state_graph_runs) == laid  # noqa: SLF001
    out = af.collect()
    assert out["on_claim_again"].to_list() == out["on_claim"].to_list()
    got = lives(out, "active")
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        assert gap(got[pid], referee(age)["active"]) <= TOL, pid


def _moved(af: ActuarialFrame) -> int:
    """Write attained age again a year lower, and return the line that wrote it."""
    af.attained_age = (af.issue_age - 1) + af.month // 12
    return sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above


@pytest.mark.parametrize("route", ["on the plan", "after materialize"])
def test_a_read_after_an_input_of_the_product_moved_is_refused(
    af: ActuarialFrame, tables: dict[str, Table], route: str
) -> None:
    """The second read would answer for the earlier attained age.

    On the plan, the fold there ran over the earlier attained age. After
    materialize() its columns are gone, and a second fold would run over
    the later one, a run the graph's one node for the product does not have.
    """
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    if route == "after materialize":
        af = af.materialize()
    moved = _moved(af)

    with pytest.raises(
        ValueError, match="input 'attained_age' was written again"
    ) as refused:
        af.later = read(af, g, state="disabled")

    message = str(refused.value)
    here = Path(__file__).name
    assert "This line reads StateGraph 'ip' whose input 'attained_age'" in message
    assert f"{here}:{moved}" in message
    assert "after the frame first valued the product at" in message
    assert f"{here}:{first}" in message
    assert "write this line before 'attained_age' is written again" in message
    assert "declare the product's rates on that column" in message
    assert PREFIX not in message
    assert "later" not in af.columns


def _seeded(af: ActuarialFrame) -> dict[str, object]:
    """Value the frame's policies as claims open at valuation."""
    return {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }


def test_a_read_after_a_seed_moved_is_refused_with_the_seed_s_move(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The months on claim are passed as time_in=, which the product never reads.

    The move for later values is a valuation of its own: the later values
    under a name of their own, passed as time_in=. Declaring the product's
    rates on that column would read a per-policy constant where the rate
    reads g.time_in('disabled'), which values another basis.
    """
    g = declare(af, tables)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    af.months_on_claim = af.months_on_claim + 1
    with pytest.raises(ValueError, match="input 'months_on_claim'") as refused:
        af.later = read(af, g, state="disabled", **_seeded(af))
    message = str(refused.value)
    assert "This line reads StateGraph 'ip' whose input 'months_on_claim'" in message
    assert (
        "For a run over the later values, write them under a name of their own "
        "and pass that column as time_in=, which values the claims afresh as a "
        "valuation of its own, or write 'months_on_claim' before the frame first "
        "values the product."
    ) in message, message
    assert "declare the product's rates" not in message, message
    assert PREFIX not in message


def test_a_read_after_a_column_both_read_moved_is_refused_with_both_moves(
    af: ActuarialFrame,
) -> None:
    """The issue age is read by a rate of the product and passed as entry=."""
    g = StateGraph("both", states=["active", "disabled", "dead"])
    g.clock("disabled")
    at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.01 + 0.0 * af.issue_age)
    g.probability("disabled", "dead", 0.02 + 0.0 * at_claim)
    seeded = {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.issue_age},
    }
    af.open_claims = read(af, g, state="disabled", **seeded)
    af.issue_age = af.issue_age + 1
    with pytest.raises(ValueError, match="input 'issue_age'") as refused:
        af.later = read(af, g, state="disabled", **seeded)
    message = str(refused.value)
    assert (
        "write them under a name of their own and both declare the product's "
        "rates on that column and pass it as entry= 'age_at_claim', since the "
        "product and this valuation both read it, or write 'issue_age' before"
    ) in message, message


def test_a_read_after_a_formula_seed_s_column_moved_keeps_the_formula(
    tables: dict[str, Table],
) -> None:
    """time_in= was passed the days on claim in months, not the column itself.

    Passing the later column as time_in= would read days as months, another
    basis. The move passes the same expression over the later column.
    """
    af = projected(policies([55, 60], days_on_claim=[90, 900], age_at_claim=[54, 57]))
    g = declare(af, tables)

    def seeded() -> dict[str, object]:
        return {
            "given": "disabled",
            "time_in": af.days_on_claim // 30,
            "entry": {"age_at_claim": af.age_at_claim},
        }

    af.open_claims = read(af, g, state="disabled", **seeded())
    af.days_on_claim = af.days_on_claim + 30
    with pytest.raises(ValueError, match="input 'days_on_claim'") as refused:
        af.later = read(af, g, state="disabled", **seeded())
    message = str(refused.value)
    assert (
        "For a run over the later values, write them under a name of their own "
        "and pass time_in= (an expression reading af.days_on_claim) again as the "
        "same expression with the new column in place of 'days_on_claim', which "
        "values the claims afresh as a valuation of its own, or write "
        "'days_on_claim' before the frame first values the product."
    ) in message, message
    assert "pass that column" not in message, message


def test_a_read_after_a_column_both_read_through_a_formula_moved_keeps_it(
    af: ActuarialFrame,
) -> None:
    """The issue age is read by a rate, and passed as entry= one year less."""
    g = StateGraph("both", states=["active", "disabled", "dead"])
    g.clock("disabled")
    at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    g.probability("active", "disabled", 0.01 + 0.0 * af.issue_age)
    g.probability("disabled", "dead", 0.02 + 0.0 * at_claim)

    def seeded() -> dict[str, object]:
        return {
            "given": "disabled",
            "time_in": af.months_on_claim,
            "entry": {"age_at_claim": af.issue_age - 1},
        }

    af.open_claims = read(af, g, state="disabled", **seeded())
    af.issue_age = af.issue_age + 1
    with pytest.raises(ValueError, match="input 'issue_age'") as refused:
        af.later = read(af, g, state="disabled", **seeded())
    message = str(refused.value)
    assert (
        "write them under a name of their own and both declare the product's "
        "rates on that column and pass entry= 'age_at_claim' (an expression "
        "reading af.issue_age) again as the same expression with the new column "
        "in place of 'issue_age', since the product and this valuation both read "
        "it, or write 'issue_age' before"
    ) in message, message
    assert "pass that column" not in message, message
    assert "pass it as" not in message, message


def test_a_column_the_valuation_does_not_read_moves_freely(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """A pin: the benefit is the amount, outside the product, so its move is no move."""
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    af.monthly_benefit = af.monthly_benefit * 2.0
    af.later = read(af, g, state="disabled")
    out = af.collect()
    assert out["later"].to_list() == out["on_claim"].to_list()


def test_a_valuation_first_read_after_a_move_is_laid_fresh(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """A pin: the claims' seed moved, then lives starting active are read first.

    That valuation reads no seed, and the product does not read the months
    on claim, so nothing either reads moved after it was first read: its fold
    is laid over the inputs as they stand.
    """
    g = declare(af, tables)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    af.months_on_claim = af.months_on_claim + 1
    af.active_lives = read(af, g, state="disabled")
    assert len(af._state_graph_runs) == 2  # noqa: SLF001
    out = af.collect()
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        got = dict(zip(out["policy_id"], out["active_lives"], strict=True))[pid]
        assert gap(got, referee(age)["disabled"]) <= TOL, pid


# --- one product, two valuations: the product is bound once ------------------

# Two income protection policies on a three-month projection. A claim's
# exit reads the death rate too: four times it in a claim's first month,
# twice it after.
_TWO_CLAIMS = pl.DataFrame(
    {
        "policy_id": [1, 2],
        "inception": [0.125, 0.0625],
        "death": [0.0625, 0.03125],
        "months_on_claim": [1, 0],
    }
)


def _claims_frame(
    book: ActuarialFrame | None = None,
) -> tuple[ActuarialFrame, StateGraph]:
    af = (book or ActuarialFrame(_TWO_CLAIMS)).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability(
        "disabled",
        "dead",
        when(on_claim < 1).then(af.death * 4).otherwise(af.death * 2),
    )
    return af, g


def _open_claims(af: ActuarialFrame, g: StateGraph) -> ExpressionProxy:
    return g.occupancy(
        af, state="disabled", given="disabled", time_in=af.months_on_claim
    )


def _refused_for_the_moved_death(
    refused: pytest.ExceptionInfo[ValueError], *, first: int, moved: int
) -> None:
    message = str(refused.value)
    here = Path(__file__).name
    assert "This line reads StateGraph 'ip' whose input 'death'" in message, message
    assert f"{here}:{moved} after the frame first valued the product at" in message
    assert f"{here}:{first}. A frame" in message, message
    assert "A frame values a product, in every valuation of it," in message, message
    assert (
        "declare the product's rates on that column in a StateGraph of their own"
    ) in message, message
    assert "time_in=" not in message, message
    assert PREFIX not in message, message


def test_open_claims_first_read_after_a_product_input_moved_are_refused() -> None:
    """Active lives are valued, the death rate is doubled, then open claims are read.

    The open claims are a valuation of their own, first read after the move.
    But the product is one node of the calculation graph, bound to the death
    rate where its first valuation was read: folding the claims over the
    doubled rate would answer for a definition the record does not bind.
    """
    af, g = _claims_frame()
    af.active_lives = g.occupancy(af, state="active")
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af.death = af.death * 2.0
    moved = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    with pytest.raises(ValueError, match="input 'death' was written again") as refused:
        af.open_claims = _open_claims(af, g)

    _refused_for_the_moved_death(refused, first=first, moved=moved)
    assert "open_claims" not in af.columns


def test_active_lives_first_read_after_a_product_input_moved_are_refused() -> None:
    """The reverse order: open claims are valued first, then the active lives."""
    af, g = _claims_frame()
    af.open_claims = _open_claims(af, g)
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af.death = af.death * 2.0
    moved = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    with pytest.raises(ValueError, match="input 'death' was written again") as refused:
        af.active_lives = g.occupancy(af, state="active")

    _refused_for_the_moved_death(refused, first=first, moved=moved)
    assert "active_lives" not in af.columns


# The open claims over the death rate as the book holds it. Policy 1 is past
# its claim's first month, so 0.125 of its claims end each month; policy 2's
# first month ends 0.125 of them, and 0.0625 each month after.
_OPEN_CLAIMS = {
    1: [1.0, 0.875, 0.765625, 0.669921875],
    2: [1.0, 0.875, 0.8203125, 0.76904296875],
}


def _read_again(af: ActuarialFrame, g: StateGraph, which: str) -> ExpressionProxy:
    """Read the open claims, a valuation of their own, or the active lives again."""
    if which == "a new valuation":
        return _open_claims(af, g)
    return g.occupancy(af, state="active")


@pytest.mark.parametrize("read_again", ["a new valuation", "the same valuation"])
def test_a_move_whose_own_line_reads_the_product_s_lives_is_still_a_move(
    read_again: str,
) -> None:
    """The death rate is written again by a line that also reads the active lives.

    A rollforward's state written over its opening balance holds the run, so
    a write reading the run is no move there. A product's input is never held
    that way: the product's one node binds the death rate where it was first
    valued, and a line defining the death rate from the product's own lives
    is a later definition. A valuation read after it would answer for the
    earlier rate while reading as if it used this one.
    """
    af, g = _claims_frame()
    af.active_lives = g.occupancy(af, state="active")
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af.death = af.death * 2.0 + g.occupancy(af, state="active") * 0.0
    moved = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    later = _read_again(af, g, read_again)
    with pytest.raises(ValueError, match="input 'death' was written again") as refused:
        af.later = later

    _refused_for_the_moved_death(refused, first=first, moved=moved)
    assert "later" not in af.columns


@pytest.mark.parametrize("read_again", ["a new valuation", "the same valuation"])
def test_a_filter_on_the_lives_is_the_product_s_first_read(read_again: str) -> None:
    """The policies are chosen on the active lives, then the death rate moves.

    A filter defines no column, but it valued the product: the frame folded
    the active lives there, over the death rate as it stood. The product is
    bound from that read, so a valuation read after the move -- a new one, or
    the active lives again -- is refused, naming the filter's line.
    """
    af, g = _claims_frame()
    af = af.filter(g.occupancy(af, state="active").list.get(1) > 0.0)
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af.death = af.death * 2.0
    moved = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    later = _read_again(af, g, read_again)
    with pytest.raises(ValueError, match="input 'death' was written again") as refused:
        af.later = later

    _refused_for_the_moved_death(refused, first=first, moved=moved)
    assert "later" not in af.columns


def test_a_filter_on_a_valuation_binds_its_seeds_there() -> None:
    """The policies are chosen on the open claims, then the months on claim move.

    The months are the valuation's own seed, bound where it was first read:
    at the filter. Reading the open claims again would answer for the months
    as the filter read them.
    """
    af, g = _claims_frame()
    af = af.filter(_open_claims(af, g).list.get(1) > 0.0)
    first = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    af.months_on_claim = af.months_on_claim + 1
    moved = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above

    with pytest.raises(ValueError, match="input 'months_on_claim'") as refused:
        af.open_claims = _open_claims(af, g)

    message = str(refused.value)
    here = Path(__file__).name
    assert "This line reads StateGraph 'ip' whose input 'months_on_claim'" in message
    assert f"{here}:{moved} after the frame first valued the product at" in message
    assert f"{here}:{first}. A frame folds each valuation" in message, message
    assert PREFIX not in message, message


@pytest.mark.parametrize("read_again", ["a new valuation", "the same valuation"])
def test_a_filter_on_the_lives_with_no_move_after_still_answers(
    read_again: str,
) -> None:
    af, g = _claims_frame()
    af = af.filter(g.occupancy(af, state="active").list.get(1) > 0.0)
    if read_again == "a new valuation":
        af.open_claims = _open_claims(af, g)
    else:
        af = af.filter(_open_claims(af, g).list.get(1) > 0.0)
        af.open_claims = _open_claims(af, g)
    assert lives(af.collect(), "open_claims") == _OPEN_CLAIMS


@pytest.mark.parametrize("rewrite", ["bare", "times one"])
def test_a_rewrite_of_a_product_input_that_keeps_its_values_is_no_move(
    rewrite: str,
) -> None:
    """A pin: the death rate written again as itself, or times one, binds as before."""
    af, g = _claims_frame()
    af.active_lives = g.occupancy(af, state="active")
    if rewrite == "bare":
        af.death = af.death
    else:
        af.death = af.death * 1
    af.open_claims = _open_claims(af, g)

    assert lives(af.collect(), "open_claims") == _OPEN_CLAIMS
    document = json.loads(GraphExporter(af).export(include_source=False))
    (product,) = [n for n in document["nodes"] if n["kind"] == "state_graph"]
    assert "death" in product["reads"], product["reads"]
    assert validate_artifact(document, deep=True).ok


def test_two_products_reading_one_input_are_each_bound_where_first_valued() -> None:
    """A pin: a second product first valued after the death rate moved reads the move.

    Each product is its own node, bound where it was first valued. The first
    was valued over the death rate as the book holds it; the second, read
    after the rate doubled, over the doubled rate. Only the first is refused
    a valuation after the move.
    """
    af, first = _claims_frame()
    second = StateGraph("ip2", states=["active", "dead"])
    second.probability("active", "dead", af.death)
    af.first_active = first.occupancy(af, state="active")
    af.death = af.death * 2.0
    af.second_active = second.occupancy(af, state="active")

    out = lives(af.collect(), "second_active")
    for pid, survive in ((1, 0.875), (2, 0.9375)):
        assert out[pid] == pytest.approx([survive**k for k in range(4)], rel=1e-15)
    assert "second_active@1" in af.graph.affected("death@1")
    with pytest.raises(ValueError, match="StateGraph 'ip' whose input 'death'"):
        af.first_claims = _open_claims(af, first)


def _third(af: ActuarialFrame, g: StateGraph) -> ActuarialFrame:
    af.open_claims = _open_claims(af, g)
    af.death = af.death * 2.0
    return af


def _and_back(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af.death = af.death * 2.0
    af.death = af.death / 2.0
    return af


def _successor_after(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af.death = af.death * 2.0
    return af.filter(pl.col("policy_id") > 0)


def _successor_before(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af = af.filter(pl.col("policy_id") > 0)
    af.death = af.death * 2.0
    return af


def _batch(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    return af.with_columns((pl.col("death") * 2.0).alias("death"))


def _materialized_before(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af = af.materialize()
    af.death = af.death * 2.0
    return af


def _materialized_after(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af.death = af.death * 2.0
    return af.materialize()


def _by_name(af: ActuarialFrame, _: StateGraph) -> ActuarialFrame:
    af["death"] = af["death"] * 2.0
    return af


@pytest.mark.parametrize(
    "move",
    [
        _third,
        _and_back,
        _successor_after,
        _successor_before,
        _batch,
        _materialized_before,
        _materialized_after,
        _by_name,
    ],
)
def test_every_route_to_a_moved_product_input_is_refused(
    move: Callable[[ActuarialFrame, StateGraph], ActuarialFrame],
) -> None:
    """A pin: each way of writing the death rate again after the active lives."""
    af, g = _claims_frame()
    af.active_lives = g.occupancy(af, state="active")
    af = move(af, g)
    with pytest.raises(ValueError, match="StateGraph 'ip' whose input 'death' was"):
        af.later_claims = g.occupancy(
            af, state="disabled", given="disabled", time_in=af.months_on_claim + 1
        )


def _claims_model(book: ActuarialFrame) -> ActuarialFrame:
    af, g = _claims_frame(book)
    af.active_lives = g.occupancy(af, state="active")
    af.death = af.death * 2.0
    af.open_claims = _open_claims(af, g)
    return af


def test_a_moved_product_input_is_refused_in_a_run_cut_into_batches(
    tmp_path: Path,
) -> None:
    """A pin: each batch is its own frame, and refuses as the whole book does."""
    with pytest.raises(ValueError, match="StateGraph 'ip' whose input 'death' was"):
        run_to_parquet(_claims_model, _TWO_CLAIMS, tmp_path, batch_size=1)


def test_a_seed_only_the_later_valuation_reads_moves_freely() -> None:
    """The months on claim move after the active lives are valued.

    The product does not read them, and the open claims are first read after
    the move, so they are valued from the months as they now stand: policy 1
    two months on claim, policy 2 one. Past a claim's first month it ends at
    twice the death rate each month.
    """
    af, g = _claims_frame()
    af.active_lives = g.occupancy(af, state="active")
    af.months_on_claim = af.months_on_claim + 1
    af.open_claims = _open_claims(af, g)

    claims = lives(af.collect(), "open_claims")

    # 0.125 of policy 1's claims end each month, 0.0625 of policy 2's.
    assert claims[1] == [1.0, 0.875, 0.765625, 0.669921875]
    assert claims[2] == [1.0, 0.9375, 0.87890625, 0.823974609375]


def test_a_rewrite_that_keeps_the_values_is_no_move(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    af.attained_age = af.attained_age
    af.later = read(af, g, state="disabled")
    out = af.collect()
    assert out["later"].to_list() == out["on_claim"].to_list()


def test_the_fold_s_columns_are_in_no_result_schema_or_graph(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    (valuation,) = af._state_graph_runs  # noqa: SLF001
    written = list(fold_columns(artefacts.state_graph_fold_for(valuation)))
    assert [c for c in plan.collect_schema().names() if c.startswith(PREFIX)] == written
    assert not [c for c in af.collect().columns if c.startswith(PREFIX)]
    profiled, _ = af.profile()
    assert not [c for c in profiled.columns if c.startswith(PREFIX)]
    assert not [c for c in af.schema if c.startswith(PREFIX)]
    assert not [c for c in af.columns if c.startswith(PREFIX)]
    assert not [c for c in af.max().to_frame.columns if c.startswith(PREFIX)]
    assert af.graph.holes() == []


def test_a_scenario_axis_carries_the_fold_and_leaves_its_struct_behind(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    widened = with_scenarios(af, ["BASE", "UP"])
    assert widened._state_graph_runs == af._state_graph_runs  # noqa: SLF001
    assert not [c for c in widened.columns if c.startswith(PREFIX)]
    out = widened.collect()
    assert out.height == 2 * len(CLAIMS)
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        for got in out.filter(pl.col("policy_id") == pid)["on_claim"].to_list():
            assert gap(got, referee(age)["disabled"]) <= TOL, pid


def test_a_read_is_typed_before_it_is_assigned(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """A method chained on the read finds its period axis before the frame folds."""
    occupancy = read(af, declare(af, tables), state="disabled")
    dtype = _shape._resolve_expr_output_dtype(af, occupancy._expr)  # noqa: SLF001
    assert dtype == pl.List(pl.Float64)


def test_a_refusal_raised_when_the_fold_runs_is_the_fold_s_own(
    af: ActuarialFrame,
) -> None:
    """The error path replays a rollforward's opening only: the fold's words arrive."""
    g = StateGraph("over", states=["active", "dead"])
    g.probability("active", "dead", af.issue_age * 0.0 + 1.5)
    af.dead = read(af, g, state="dead")
    with pytest.raises(
        pl.exceptions.ComputeError, match=r"'active' -> 'dead' at t=0 is 1\.5"
    ) as refused:
        af.collect()
    assert PREFIX not in str(refused.value)


def test_a_read_after_a_line_that_broke_the_plan_names_that_line(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    af.band = pl.col("nope") * 2.0
    line = sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above
    with pytest.raises(pl.exceptions.PolarsError) as raised:
        af.on_claim = read(af, g, state="disabled")
    assert f"{Path(__file__).name}:{line}" in str(raised.value)
    notes = getattr(raised.value, "__notes__", ())
    assert any(
        "The read of g.occupancy(...) on StateGraph 'ip' was not valued" in note
        for note in notes
    ), notes


def test_a_read_of_a_valuation_is_no_read_of_its_schedule(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    occupancy = read(af, declare(af, tables), state="disabled")
    assert value_reads.value_read_of(occupancy._node) is None  # noqa: SLF001


@pytest.mark.parametrize("seeded", [False, True], ids=["active lives", "open claims"])
def test_the_batch_guard_reads_the_fold_as_the_frame_s_own_step(
    af: ActuarialFrame, tables: dict[str, Table], *, seeded: bool
) -> None:
    valuation = _seeded(af) if seeded else {}
    af.on_claim = read(af, declare(af, tables), state="disabled", **valuation)
    af.later = af.on_claim * 2.0
    assert _across_rows._read_the_plan(af._df) is None  # noqa: SLF001


def _across(frame: pl.DataFrame) -> pl.DataFrame:
    """Add the whole frame's benefit to every row: a step across rows."""
    return frame.with_columns(pl.col("monthly_benefit").sum().alias("book_benefit"))


def _shared(af: ActuarialFrame, *, read_first: bool) -> ActuarialFrame:
    """Read the lives on claim or not, then lay a step across rows above them."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    if read_first:
        af.on_claim = read(
            af, declare(af, ip_tables("state_graph_door")), state="disabled"
        )
    plan = af._df  # noqa: SLF001 -- a write past the frame's own doors
    af._df = plan.map_batches(  # noqa: SLF001
        _across, schema={**plan.collect_schema(), "book_benefit": pl.Float64}
    )
    af = with_scenarios(af, ["BASE"])
    af.share = af.monthly_benefit / af["book_benefit"]
    return af


def test_a_step_across_rows_above_a_fold_is_refused_in_a_batch() -> None:
    """The fold is exempt from the batch guard; a step laid above it is not.

    Each batch of one policy would answer its own benefit as the book's, so
    the shares would sum to 2 where the whole book's sum to 1. The run is
    refused, in the same words as the model with no read.
    """
    refusals: dict[bool, str] = {}
    for read_first in (False, True):
        with pytest.raises(
            ValueError, match=r"runs a step that is not read here \(OpaquePython\)"
        ) as refused:
            run_aggregated(
                partial(_shared, read_first=read_first),
                book(),
                [Sum("share").alias("share")],
                batch_size=1,
            )
        refusals[read_first] = str(refused.value)
    assert refusals[True] == refusals[False]


def _valued(af: ActuarialFrame) -> ActuarialFrame:
    """Project the book, read its lives on claim, widen it onto two scenarios."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    af.on_claim = read(af, declare(af, ip_tables("state_graph_door")), state="disabled")
    af = with_scenarios(af, ["BASE", "UP"])
    af.claims = (af.on_claim * af.monthly_benefit).list.sum()
    return af


def _by_hand() -> float:
    """Return each policy's summed lives on claim, a unit benefit, two scenarios."""
    return 2 * sum(sum(referee(age)["disabled"]) for age, _ in CLAIMS)


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_run_cut_into_batches_values_what_the_whole_book_does(
    batch_size: int,
) -> None:
    """A batch of one policy folds that policy as the whole book folds it."""
    whole = _valued(ActuarialFrame(book())).collect()["claims"].sum()
    assert whole == pytest.approx(_by_hand(), rel=TOL)
    total = run_aggregated(
        _valued, book(), [Sum("claims").alias("claims")], batch_size=batch_size
    ).claims
    assert total == pytest.approx(_by_hand(), rel=TOL)


def test_a_run_written_to_parquet_writes_no_working_column(tmp_path: Path) -> None:
    run_to_parquet(_valued, book(), tmp_path, batch_size=1)
    written = pl.read_parquet(sorted(tmp_path.glob("*.parquet")))
    assert not [c for c in written.columns if c.startswith("__")]
    assert written["claims"].sum() == pytest.approx(_by_hand(), rel=TOL)


# --- one laying per valuation, however often a line reads it ----------------------


def _three_states() -> tuple[ActuarialFrame, StateGraph]:
    """Two policies over three months; active falls ill or dies, a claim ends in death.

    By hand, policy 1 (falls ill at 0.1, dies at 0.01 a month, a claim ends
    at 0.25): active [1, 0.89, 0.7921, 0.704969], disabled [0, 0.1, 0.164,
    0.20221], dead [0, 0.01, 0.0439, 0.092821]. Policy 2 (0.2 and 0.02):
    active [1, 0.78, 0.6084, 0.474552], disabled [0, 0.2, 0.306, 0.35118],
    dead [0, 0.02, 0.0856, 0.174268]. A life starting on claim:
    [1, 0.75, 0.5625, 0.421875] on claim.
    """
    af = ActuarialFrame(
        {"policy_id": [1, 2], "inception": [0.1, 0.2], "death": [0.01, 0.02]}
    )
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", 0.25)
    return af, g


_ONE_LINE: dict[
    str,
    tuple[
        Callable[[StateGraph, ActuarialFrame], ExpressionProxy],
        dict[int, list[float]],
    ],
] = {
    "one read": (
        lambda g, af: g.occupancy(af, state="disabled"),
        {1: [0.0, 0.1, 0.164, 0.20221], 2: [0.0, 0.2, 0.306, 0.35118]},
    ),
    "one read, one level down": (
        lambda g, af: 1.0 - g.occupancy(af, state="active"),
        {1: [0.0, 0.11, 0.2079, 0.295031], 2: [0.0, 0.22, 0.3916, 0.525448]},
    ),
    "one read, three levels down": (
        lambda g, af: 1.0 + 0.5 * (1.0 - g.occupancy(af, state="active")),
        {1: [1.0, 1.055, 1.10395, 1.1475155], 2: [1.0, 1.11, 1.1958, 1.262724]},
    ),
    "two reads recombined": (
        lambda g, af: (
            2.0 * g.occupancy(af, state="disabled")
            - 3.0 * g.occupancy(af, state="active")
        ),
        {
            1: [-3.0, -2.47, -2.0483, -1.710487],
            2: [-3.0, -1.94, -1.2132, -0.721296],
        },
    ),
    "three reads summed": (
        lambda g, af: (
            g.occupancy(af, state="disabled")
            + g.occupancy(af, state="active")
            + g.occupancy(af, state="dead")
        ),
        {1: [1.0, 1.0, 1.0, 1.0], 2: [1.0, 1.0, 1.0, 1.0]},
    ),
}


@pytest.mark.parametrize("line", list(_ONE_LINE))
def test_a_line_reading_one_valuation_lays_its_fold_once(
    line: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """However many times one line reads a valuation, its fold goes on once.

    A line can name a valuation several times, and the frame lays it once,
    with no second copy riding the plan beside it.
    """
    laid = counted(monkeypatch)
    af, g = _three_states()
    build, by_hand = _ONE_LINE[line]

    af.x = build(g, af)

    assert len(laid) == 1
    plan = af._df  # noqa: SLF001 -- the fold rides the plan
    assert plan is not None
    assert not [c for c in plan.collect_schema().names() if c.endswith("_right")]
    got = lives(af.collect(), "x")
    for pid, want in by_hand.items():
        assert gap(got[pid], want) <= TOL, pid


def test_two_valuations_read_on_one_line_lay_two_folds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lives starting active and lives starting on claim are two valuations."""
    laid = counted(monkeypatch)
    af, g = _three_states()

    af.x = g.occupancy(af, state="active") + g.occupancy(
        af, state="disabled", given="disabled"
    )

    assert len(laid) == 2
    assert len(set(laid)) == 2
    got = lives(af.collect(), "x")
    assert gap(got[1], [2.0, 1.64, 1.3546, 1.126844]) <= TOL
    assert gap(got[2], [2.0, 1.53, 1.1709, 0.896427]) <= TOL


def test_two_valuations_on_one_line_lay_in_the_order_the_line_reads_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The fold a line reads first goes on the plan first."""
    laid = counted(monkeypatch)

    af, g = _three_states()
    af.x = g.occupancy(af, state="active") + g.occupancy(
        af, state="disabled", given="disabled"
    )
    active_first = list(laid)
    laid.clear()

    af, g = _three_states()
    af.x = g.occupancy(af, state="disabled", given="disabled") + g.occupancy(
        af, state="active"
    )

    assert len(active_first) == 2
    assert laid == active_first[::-1]


def test_a_later_line_reading_the_valuation_again_lays_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    laid = counted(monkeypatch)
    af, g = _three_states()

    af.x = 1.0 + 0.5 * (1.0 - g.occupancy(af, state="active"))
    af.y = g.occupancy(af, state="disabled") + g.occupancy(af, state="dead")

    assert len(laid) == 1
    out = af.collect()
    by_hand = {1: [0.0, 0.11, 0.2079, 0.295031], 2: [0.0, 0.22, 0.3916, 0.525448]}
    got = lives(out, "y")
    for pid, want in by_hand.items():
        assert gap(got[pid], want) <= TOL, pid


# --- one hidden column per field of the fold --------------------------------------


def test_a_line_reading_one_state_gathers_only_that_state_s_column(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the column a line reads is gathered onto every policy.

    One struct of every field put onto each policy cost a reserve's dozen
    fields four times what the one a line read costs (100,000 policies over
    480 months: 15.7 s against 3.6 s). Each field is gathered onto the rows
    in an expression of its own, so the optimiser keeps the one a line reads,
    and the fold reads only its keys.
    """
    keys: list[tuple[str, ...]] = []
    build = state_graph_fold._build  # noqa: SLF001 -- the fold the plan builds

    def recording(
        spec: FoldSpec, *, on_frame: LoweringContext, schema: pl.Schema
    ) -> state_graph_fold._Fold:
        laid = build(spec, on_frame=on_frame, schema=schema)
        keys.append(laid.grouping)
        return laid

    monkeypatch.setattr(state_graph_fold, "_build", recording)
    af.on_claim = read(af, declare(af, tables), state="disabled")
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None

    (read_on,) = keys
    explained = plan.select("policy_id", "on_claim").explain()
    assert explained.count(".gather(") == 1, explained
    (fold,) = [line for line in explained.splitlines() if "python_udf()" in line]
    assert re.findall(r'col\("([^"]+)"\)', fold) == list(read_on), fold


def _handed_back(columns: list[pl.Series]) -> pl.Series:
    """Hand the struct back: a stand-in for a function over it."""
    return columns[0]


def _function_named(name: str) -> pl.LazyFrame:
    """Write a function of one struct of columns under ``name``, as the fold is."""
    return pl.LazyFrame({"k": [1, 2]}).with_columns(
        pl.map_batches(
            [pl.struct("k")], _handed_back, return_dtype=pl.Struct({"k": pl.Int64})
        ).alias(name)
    )


def test_the_batch_guard_knows_the_fold_by_the_valuation_it_names(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The fold is a function of one struct, named as a valuation filed here.

    The guard exempts that shape, and reads any other function -- one named
    as a valuation no line here filed, or as a column -- as the read across
    rows it may be.
    """
    af.on_claim = read(af, declare(af, tables), state="disabled")
    (valuation,) = af._state_graph_runs  # noqa: SLF001
    assert _across_rows._read_the_plan(af._df) is None  # noqa: SLF001
    assert _across_rows._read_the_plan(_function_named(valuation)) is None  # noqa: SLF001

    for name in ("__state_graph_ffffffffffffffff_ffffffff", "k2"):
        assert _across_rows._read_the_plan(_function_named(name)) is not None, name  # noqa: SLF001


def test_the_batch_guard_takes_each_product_s_fold_and_only_its_own_fields() -> None:
    """Two products' valuations fold apart, each gathered from its own answer."""
    af, g = _three_states()
    af.x = g.occupancy(af, state="active")
    af.y = g.occupancy(af, state="disabled", given="disabled")
    other = StateGraph("other", states=["active", "dead"])
    other.probability("active", "dead", af.death)
    af.z = other.occupancy(af, state="active")
    plan = af._df  # noqa: SLF001 -- the plan the batch guard reads
    assert plan is not None
    assert _across_rows._read_the_plan(plan) is None  # noqa: SLF001

    (first, _, another) = af._state_graph_runs  # noqa: SLF001
    ours, theirs = (
        list(fold_columns(artefacts.state_graph_fold_for(valuation)))
        for valuation in (first, another)
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        written = json.loads(
            _across_rows._without_tables(plan.serialize(format="json"))  # noqa: SLF001
        )
    (field,) = (
        expression
        for expression in _expressions(written)
        if expression.get("Alias", [None, None])[1] == ours[0]
    )
    assert _across_rows._the_fold_s_own(field)  # noqa: SLF001
    field["Alias"][1] = theirs[0]
    assert not _across_rows._the_fold_s_own(field)  # noqa: SLF001


def _expressions(node: object) -> Iterator[dict[str, Any]]:
    """Yield every expression a ``with_columns`` step of a written plan writes."""
    if isinstance(node, dict):
        for kind, body in node.items():
            if kind == "HStack" and isinstance(body, dict):
                yield from body["exprs"]
            yield from _expressions(body)
    elif isinstance(node, list):
        for child in node:
            yield from _expressions(child)


# --- a read with no name of its own is refused at the frame's doors ----------------


_ON_CLAIM = _ONE_LINE["one read"][1]
_DOUBLED = {1: [0.0, 0.2, 0.328, 0.40442], 2: [0.0, 0.4, 0.612, 0.70236]}

_UNNAMED: dict[
    str, tuple[Callable[[ActuarialFrame, ExpressionProxy], ActuarialFrame], str]
] = {
    "selected beside a column": (
        lambda af, read: af.select(af.policy_id, read),
        "select(..., <new_column>=<expression>)",
    ),
    "selected alone": (
        lambda af, read: af.select(read),
        "select(..., <new_column>=<expression>)",
    ),
    "selected doubled": (
        lambda af, read: af.select(af.policy_id, read * 2.0),
        "select(..., <new_column>=<expression>)",
    ),
    "selected a period back": (
        lambda af, read: af.select(af.policy_id, read.projection.previous_period()),
        "select(..., <new_column>=<expression>)",
    ),
    "written to the frame": (
        lambda af, read: af.with_columns(read),
        "af.<new_column> = <expression>",
    ),
}


@pytest.mark.parametrize("line", list(_UNNAMED))
def test_a_read_given_no_name_is_refused_in_the_model_s_words(
    line: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The frame cannot say which column the answer is: the model says.

    The column a read reads is the frame's own working, so a read with no
    name would vanish from the result, and an alias chosen for it could land
    on a column of the model's. The refusal names the product and the move,
    and neither the working column nor the field of the kernel's answer.
    """
    laid = counted(monkeypatch)
    write, move = _UNNAMED[line]
    af, g = _three_states()

    with pytest.raises(ValueError, match="no name of its own") as refused:
        write(af, g.occupancy(af, state="disabled"))

    said = "\n".join([str(refused.value), *getattr(refused.value, "__notes__", [])])
    assert "the lives in 'disabled' of StateGraph 'ip'" in said
    assert move in said
    assert PREFIX not in said
    assert "occ_" not in said

    af.x = g.occupancy(af, state="disabled")
    got = lives(af.collect(), "x")
    for pid, want in _ON_CLAIM.items():
        assert gap(got[pid], want) <= TOL, pid
    assert len(laid) == 1


def _a_fold_column_by_name(af: ActuarialFrame, read: ExpressionProxy) -> ActuarialFrame:
    """Hand ``select`` a Polars expression, which has an ``.alias`` of its own."""
    af.x = read
    (valuation,) = af._state_graph_runs  # noqa: SLF001
    written = fold_columns(artefacts.state_graph_fold_for(valuation))
    return af.select(af.policy_id, pl.col(next(iter(written))))


@pytest.mark.parametrize(
    "write",
    [
        lambda af, read: af.select(af.policy_id, read),
        lambda af, read: af.with_columns(read),
        _a_fold_column_by_name,
    ],
    ids=["select", "with_columns", "a Polars expression"],
)
def test_the_refusal_s_advice_names_no_column_of_its_own(
    write: Callable[[ActuarialFrame, ExpressionProxy], ActuarialFrame],
) -> None:
    """A concrete name in the advice, followed literally, could overwrite it."""
    af, g = _three_states()

    with pytest.raises(ValueError, match="no name of its own") as refused:
        write(af, g.occupancy(af, state="disabled"))

    said = str(refused.value)
    assert "<new_column>" in said
    assert not re.search(r"lives=|af\.lives|alias\(.lives", said), said


def test_a_column_named_for_a_state_keeps_its_values() -> None:
    """A model's own ``disabled`` is never written over by a read of the state."""
    af, g = _three_states()
    af.disabled = af.policy_id * 7

    with pytest.raises(ValueError, match="no name of its own"):
        af.with_columns(g.occupancy(af, state="disabled"))

    assert af.collect()["disabled"].to_list() == [7, 14]


def test_a_line_named_for_a_model_column_it_reads_keeps_that_refusal() -> None:
    """Polars names ``af.inception * read`` after ``inception``: a column it reads."""
    af, g = _three_states()

    with pytest.raises(ValueError, match='overwrite the column "inception"') as refused:
        af.with_columns(af.inception * g.occupancy(af, state="disabled"))

    assert PREFIX not in str(refused.value)
    assert af.collect()["inception"].to_list() == [0.1, 0.2]


_NAMED: dict[
    str,
    tuple[
        Callable[[ActuarialFrame, ExpressionProxy], ActuarialFrame],
        str,
        dict[int, list[float]],
    ],
] = {
    "a keyword": (
        lambda af, read: af.select(af.policy_id, lives=read),
        "lives",
        _ON_CLAIM,
    ),
    "a raw alias, selected": (
        lambda af, read: af.select(af.policy_id, read.polars_native().alias("lives")),
        "lives",
        _ON_CLAIM,
    ),
    "a raw alias, written": (
        lambda af, read: af.with_columns(read.polars_native().alias("lives")),
        "lives",
        _ON_CLAIM,
    ),
}


@pytest.mark.parametrize("line", list(_NAMED))
def test_a_read_with_a_name_of_its_own_runs(line: str) -> None:
    write, column, by_hand = _NAMED[line]
    af, g = _three_states()

    got = lives(write(af, g.occupancy(af, state="disabled")).collect(), column)

    for pid, want in by_hand.items():
        assert gap(got[pid], want) <= TOL, pid


def test_a_line_led_by_a_literal_takes_the_name_polars_gives_a_literal() -> None:
    """No name the model chose, and none the fold's: the line runs under ``literal``."""
    af, g = _three_states()

    out = af.select(af.policy_id, 2.0 * g.occupancy(af, state="disabled")).collect()

    assert out.columns == ["policy_id", "literal"]
    got = lives(out, "literal")
    for pid, want in _DOUBLED.items():
        assert gap(got[pid], want) <= TOL, pid


def test_a_read_a_filter_chooses_on_writes_no_column() -> None:
    af, g = _three_states()

    out = af.filter(g.occupancy(af, state="disabled").list.max() > 0.3).collect()

    assert out["policy_id"].to_list() == [2]


def test_a_read_after_materialize_is_assigned_as_any_other() -> None:
    af, g = _three_states()
    af.x = g.occupancy(af, state="disabled")
    af = af.materialize()

    af.y = g.occupancy(af, state="active")

    got = lives(af.collect(), "y")
    assert gap(got[1], [1.0, 0.89, 0.7921, 0.704969]) <= TOL
    assert gap(got[2], [1.0, 0.78, 0.6084, 0.474552]) <= TOL


# --- a selection reaches each of a fold's columns by its own name -------------------


_ACTIVE = {1: [1.0, 0.89, 0.7921, 0.704969], 2: [1.0, 0.78, 0.6084, 0.474552]}
_MODEL_COLUMNS = (
    "policy_id",
    "inception",
    "death",
    "projection_start_date",
    "projection_end_date",
    "num_proj_months",
    "month",
    "x",
)

_KEEPS_PART_OF_A_FOLD: dict[
    str,
    tuple[Callable[[ActuarialFrame], ActuarialFrame], str, dict[int, list[float]]],
] = {
    "all but the columns ending _1": (
        lambda af: af.select(pl.exclude("^.*_1$")),
        "disabled",
        _ON_CLAIM,
    ),
    "the columns ending _1, and the model's": (
        lambda af: af.select(pl.col("^.*_1$"), *_MODEL_COLUMNS),
        "active",
        _ACTIVE,
    ),
}


@pytest.mark.parametrize("keeps", list(_KEEPS_PART_OF_A_FOLD))
def test_a_fold_a_selection_kept_part_of_counts_as_gone(
    keeps: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What is left comes off and the fold goes on again, whole and once.

    A regex or a type matches each of a fold's columns by its own name, so a
    selection can keep some and lose the rest. Reusing what is left would
    read a column no longer on the plan; laying the fold beside it would
    join a second copy of every column that stayed.
    """
    laid = counted(monkeypatch)
    keep, state, by_hand = _KEEPS_PART_OF_A_FOLD[keeps]
    af, g = _three_states()
    af.rate_1 = af.death * 2.0
    af.x = g.occupancy(af, state="disabled")
    af = keep(af)

    af.y = g.occupancy(af, state=state)

    assert len(laid) == 2
    assert len(set(laid)) == 1
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    written = list(fold_columns(artefacts.state_graph_fold_for(laid[0])))
    held = [c for c in plan.collect_schema().names() if c.startswith(PREFIX)]
    assert sorted(held) == sorted(written)
    assert not [c for c in plan.collect_schema().names() if c.endswith("_right")]
    assert _across_rows._read_the_plan(plan) is None  # noqa: SLF001
    out = af.collect()
    for pid, want in by_hand.items():
        assert gap(lives(out, "y")[pid], want) <= TOL, pid
    for pid, want in _ON_CLAIM.items():
        assert gap(lives(out, "x")[pid], want) <= TOL, pid


# --- a selection cannot carry a fold's columns into a calculation --------------------


_EVERY_LIST = pl.col(pl.List(pl.Float64))
_ALL_THE_LISTS = pl.concat_list(_EVERY_LIST).list.sum()
_ENDING_1 = pl.col("^.*_1$")
_X = {1: [0.0, 0.1, 0.164, 0.20221], 2: [0.0, 0.2, 0.306, 0.35118]}
_X_TOTALS = {1: 0.46621, 2: 0.85718}


def _with_a_fold() -> tuple[ActuarialFrame, StateGraph]:
    """Return a frame holding a read of the lives, and a model column ending ``_1``."""
    af, g = _three_states()
    af.rate_1 = af.death * 2.0
    af.x = g.occupancy(af, state="disabled")
    return af, g


def _refused_in_the_model_s_words(refused: pytest.ExceptionInfo[ValueError]) -> None:
    message = str(refused.value)
    assert "selection of columns" in message, message
    assert "StateGraph 'ip'" in message, message
    assert "Name the columns" in message, message
    assert PREFIX not in message, message
    assert "occ_" not in message, message


def _nothing_was_written(af: ActuarialFrame, *written: str) -> None:
    out = af.collect()
    assert out.columns == af.columns
    assert not set(written) & set(out.columns)
    assert out["policy_id"].to_list() == [1, 2]
    for pid, want in _X.items():
        assert gap(lives(out, "x")[pid], want) <= TOL, pid


_SUMS_OVER_A_SELECTION: dict[str, Callable[[ActuarialFrame], object]] = {
    "assigned": lambda af: setattr(af, "total", _ALL_THE_LISTS),
    "assigned by key": lambda af: af.__setitem__("total", _ALL_THE_LISTS),
    "selected": lambda af: af.select(af.policy_id, _ALL_THE_LISTS.alias("total")),
    "selected by keyword": lambda af: af.select(af.policy_id, total=_ALL_THE_LISTS),
    "selected in a list": lambda af: af.select([_ALL_THE_LISTS.alias("total")]),
    "written": lambda af: af.with_columns(_ALL_THE_LISTS.alias("total")),
    "written with no name": lambda af: af.with_columns(_ALL_THE_LISTS),
    "inside a when": lambda af: setattr(
        af, "total", when(_ALL_THE_LISTS > 4.3).then(1.0).otherwise(0.0)
    ),
    "beside a read the line names": lambda af: setattr(
        af,
        "total",
        pl.col("x") + _ALL_THE_LISTS,
    ),
}


@pytest.mark.parametrize("door", list(_SUMS_OVER_A_SELECTION))
def test_a_calculation_cannot_reach_a_fold_through_a_selection(door: str) -> None:
    """A sum by type would take in the fold's columns: refused, and nothing written.

    Each of a fold's fields is a list column, so a line summing the frame's
    list columns by type gets 4.0 too much, with no error.
    """
    af, _ = _with_a_fold()

    with pytest.raises(ValueError, match="selection of columns") as refused:
        _SUMS_OVER_A_SELECTION[door](af)

    _refused_in_the_model_s_words(refused)
    _nothing_was_written(af, "total")


_SWEEPS: dict[str, pl.Expr] = {
    "a copy under one name": _ENDING_1.alias("k"),
    "a sum across columns": pl.sum_horizontal(_ENDING_1).alias("k"),
    "renamed with a suffix": _ENDING_1.name.suffix("_out"),
    "renamed with a prefix": _ENDING_1.name.prefix("a_"),
    "calculated and prefixed": (_ENDING_1 * 2).name.prefix("a_"),
    "doubled, a model's column beside": _ENDING_1 * 2,
    "doubled, by type": _EVERY_LIST * 2,
    "doubled, only a fold's": pl.col(rf"^{PREFIX}.*_occ_1$") * 2,
    "every column": pl.sum_horizontal(pl.all()).alias("k"),
    "all but one": pl.struct(pl.exclude("policy_id")).alias("k"),
    "a polars selector": pl.struct(cs.list()).alias("k"),
    "selectors combined": pl.struct(cs.list() | cs.numeric()).alias("k"),
    "a partition": pl.col("death").sum().over(_EVERY_LIST).alias("k"),
    "a sort inside a line": pl.col("death").sort_by(_EVERY_LIST).alias("k"),
}


@pytest.mark.parametrize("sweep", list(_SWEEPS))
@pytest.mark.parametrize("door", ["select", "with_columns"])
def test_each_spelling_of_a_selection_is_refused_in_the_model_s_words(
    sweep: str, door: str
) -> None:
    af, _ = _with_a_fold()

    with pytest.raises(ValueError, match="selection of columns") as refused:
        getattr(af, door)(_SWEEPS[sweep])

    _refused_in_the_model_s_words(refused)
    _nothing_was_written(af, "k", "a_rate_1", "rate_1_out")


@pytest.mark.parametrize("line", ["held as it is", "doubled"])
def test_a_column_proxy_spelled_as_a_regex_is_a_selection(line: str) -> None:
    af, _ = _with_a_fold()
    regex = af[f"^{PREFIX}.*_occ_1$"]

    with pytest.raises(ValueError, match="selection of columns") as refused:
        af.k = regex if line == "held as it is" else regex * 2.0

    _refused_in_the_model_s_words(refused)
    _nothing_was_written(af, "k")


def test_the_refusal_names_the_model_s_columns_the_selection_reaches() -> None:
    af, _ = _with_a_fold()
    af.y = af.month * 1.0

    with pytest.raises(ValueError, match="reaches x, y") as refused:
        af.total = _ALL_THE_LISTS

    assert PREFIX not in str(refused.value)


def _a_model_list_and_no_fold() -> tuple[ActuarialFrame, ExpressionProxy]:
    """Return a frame holding a list column and no fold, and a read not yet laid."""
    af, g = _three_states()
    af.y = af.month * 1.0
    return af, g.occupancy(af, state="disabled")


def test_a_selection_is_read_after_every_read_on_its_line_is_laid() -> None:
    """A read later in one call lays the fold the selection then expands over."""
    af, read = _a_model_list_and_no_fold()
    with pytest.raises(ValueError, match="selection of columns") as refused:
        af.with_columns(
            _ALL_THE_LISTS.alias("total"), read.polars_native().alias("lives")
        )
    _refused_in_the_model_s_words(refused)

    af, read = _a_model_list_and_no_fold()
    with pytest.raises(ValueError, match="selection of columns") as refused:
        af.select(_ALL_THE_LISTS.alias("total"), lives=read)
    _refused_in_the_model_s_words(refused)


_CHOOSES_OVER_A_SELECTION: dict[str, Callable[[ActuarialFrame], object]] = {
    "a filter on a sum": lambda af: af.filter(_ALL_THE_LISTS > 4.3),
    "a filter across columns": lambda af: af.filter(
        pl.any_horizontal(_EVERY_LIST.list.max() > 0.999)
    ),
    "a filter by key alone": lambda af: af.filter(_EVERY_LIST),
    "a sort on a sum": lambda af: af.sort(_ALL_THE_LISTS),
    "a sort by type": lambda af: af.sort(_EVERY_LIST.list.sum()),
    "a sort by a regex": lambda af: af.sort("^.*_1$"),
    "a sort naming two keys": lambda af: af.sort(["policy_id", "^.*_1$"]),
    "a sort on a tuple of keys": lambda af: af.sort(("^.*_1$",), descending=True),
    "a sort on an iterator of keys": lambda af: af.sort(iter(["^.*_1$"])),
    "a sort on a set of keys": lambda af: af.sort({"^.*_1$"}),
}


@pytest.mark.parametrize("line", list(_CHOOSES_OVER_A_SELECTION))
def test_a_line_choosing_or_ordering_policies_cannot_reach_a_fold(line: str) -> None:
    """Which policies are valued, and their order, are not answers a fold may move."""
    af, _ = _with_a_fold()

    with pytest.raises(ValueError, match="selection of columns") as refused:
        _CHOOSES_OVER_A_SELECTION[line](af)

    _refused_in_the_model_s_words(refused)
    _nothing_was_written(af)


def _a_date(af: ActuarialFrame) -> pl.Expr:
    af.opened = pl.lit(datetime.date(2030, 1, 1))
    return pl.col("opened") + pl.duration(days=_ALL_THE_LISTS * 100)


def _a_balance_opening_on_a_selection(af: ActuarialFrame) -> None:
    af.balance = compile_rollforward(
        af.projection.rollforward(states={"av": _ALL_THE_LISTS})
    ).expr_for("av")


_READS_THROUGH_ANOTHER_DOOR: dict[str, Callable[[ActuarialFrame], object]] = {
    "a horizon": lambda af: af.projection.set(
        valuation_date=datetime.date(2025, 1, 31),
        until="term_years",
        until_value=(_ALL_THE_LISTS + 1).cast(pl.Int64),
        frequency="monthly",
    ),
    "a date moved on": lambda af: af.date.add_duration(
        _a_date(af), "1y", new_col_name="moved"
    ),
    "a timeline": lambda af: af.date.create_timeline(
        "opened", _a_date(af), freq="1y", new_col_name="moved"
    ),
}


@pytest.mark.parametrize("door", list(_READS_THROUGH_ANOTHER_DOOR))
def test_every_door_taking_an_expression_refuses_a_selection_over_a_fold(
    door: str,
) -> None:
    """Each of these took the fold's columns in without a word."""
    af, _ = _with_a_fold()

    with pytest.raises(ValueError, match="selection of columns") as refused:
        _READS_THROUGH_ANOTHER_DOOR[door](af)

    _refused_in_the_model_s_words(refused)


def test_a_balance_opening_on_a_selection_over_a_fold_is_refused() -> None:
    """A state opens at one column or one number, so a selection never compiles.

    The compiler refuses any expression as an opening value before the
    selection could reach the frame, and in the model's words: it names the
    state, not a fold's columns.
    """
    af, _ = _with_a_fold()

    with pytest.raises(NotImplementedError, match="opening value of state 'av'") as r:
        _a_balance_opening_on_a_selection(af)

    message = str(r.value)
    assert PREFIX not in message, message
    assert "occ_" not in message, message
    _nothing_was_written(af)


_KEYS_ONE_AT_A_TIME: dict[str, Callable[[], object]] = {
    "a list": lambda: ["policy_id"],
    "a tuple": lambda: ("policy_id",),
    "an iterator": lambda: iter(["policy_id"]),
    "a generator": lambda: (key for key in ["policy_id"]),
    "a set": lambda: {"policy_id"},
}


@pytest.mark.parametrize("keys", list(_KEYS_ONE_AT_A_TIME))
def test_a_sort_reads_its_keys_and_still_has_them_to_sort_by(keys: str) -> None:
    """Reading a one-shot iterator for a selection leaves the sort its keys."""
    af, _ = _with_a_fold()

    sorted_af = af.sort(_KEYS_ONE_AT_A_TIME[keys](), descending=True)

    assert sorted_af.collect()["policy_id"].to_list() == [2, 1]


@pytest.mark.parametrize("position", [-8, -9, -10, 11, 12])
def test_a_position_a_fold_moved_is_refused(position: int) -> None:
    """A fold's columns sit among the model's, so a position counts them too.

    Past them, a position lands on another of the model's columns, or on one
    the model does not hold enough columns to have: a wrong number either
    way, whichever column it lands on.
    """
    af, _ = _with_a_fold()
    af.y = af.month * 1.0
    af.z = af.month * 2.0
    af.w = af.month * 3.0

    with pytest.raises(ValueError, match="selection of columns") as refused:
        af.total = pl.nth(position).list.sum()

    _refused_in_the_model_s_words(refused)
    assert "total" not in af.columns


_POSITIONS_A_FOLD_LEFT_ALONE: dict[str, tuple[pl.Expr, list[float]]] = {
    "before the fold": (pl.nth(1) * 2.0, [0.2, 0.4]),
    "the first": (pl.first() * 2.0, [2.0, 4.0]),
    "the last": (pl.last().list.sum(), [0.46621, 0.85718]),
    "the last, by a negative position": (
        pl.nth(-1).list.sum(),
        [0.46621, 0.85718],
    ),
}


@pytest.mark.parametrize("position", list(_POSITIONS_A_FOLD_LEFT_ALONE))
def test_a_position_the_fold_did_not_move_runs(position: str) -> None:
    af, _ = _with_a_fold()
    expression, want = _POSITIONS_A_FOLD_LEFT_ALONE[position]

    af.total = expression

    assert af.collect()["total"].to_list() == pytest.approx(want)


def test_a_column_a_position_hands_back_is_no_calculation() -> None:
    af, _ = _with_a_fold()
    af.y = af.month * 1.0
    af.z = af.month * 2.0
    af.w = af.month * 3.0

    out = af.select("policy_id", pl.nth(-8)).collect()

    assert out.columns == ["policy_id", "rate_1"]


_HANDED_BACK: dict[str, Callable[[ActuarialFrame], ActuarialFrame]] = {
    "every column": lambda af: af.select(pl.all()),
    "all but one": lambda af: af.select(pl.exclude("inception")),
    "by name": lambda af: af.select(*af.columns),
    "a regex keeping columns": lambda af: af.select(_ENDING_1, "x", "policy_id"),
    "a type keeping columns": lambda af: af.select(_EVERY_LIST, "policy_id"),
}


@pytest.mark.parametrize("line", list(_HANDED_BACK))
def test_a_selection_handing_columns_back_is_no_calculation(line: str) -> None:
    af, _ = _with_a_fold()

    out = _HANDED_BACK[line](af).collect()

    assert out.columns == af.columns
    assert not [c for c in out.columns if c.startswith(PREFIX)]
    for pid, want in _X.items():
        assert gap(lives(out, "x")[pid], want) <= TOL, pid


def _x_and_rate_1(out: pl.DataFrame, column: str) -> None:
    got = dict(zip(out["policy_id"].to_list(), out[column].to_list(), strict=True))
    for pid, want in _X_TOTALS.items():
        assert got[pid] == pytest.approx(want + pid * 0.02), pid


_NAMED_LINES: dict[str, Callable[[ActuarialFrame], ActuarialFrame]] = {
    "the columns by name": lambda af: af.with_columns(
        (pl.col("x").list.sum() + pl.col("rate_1")).alias("total")
    ),
    "a regex reaching only the model's": lambda af: af.with_columns(
        (pl.col("x").list.sum() + pl.col("^rate_1$")).alias("total")
    ),
    "a type reaching only the model's": lambda af: af.select(
        "policy_id",
        total=pl.col("x").list.sum() + pl.sum_horizontal(cs.by_name("rate_1")),
    ),
}


@pytest.mark.parametrize("line", list(_NAMED_LINES))
def test_a_line_naming_its_columns_runs(line: str) -> None:
    af, _ = _with_a_fold()

    _x_and_rate_1(_NAMED_LINES[line](af).collect(), "total")


def test_a_read_the_line_names_is_not_swept() -> None:
    """A read named beside a selection runs where the selection misses the fold."""
    af, g = _with_a_fold()
    read = g.occupancy(af, state="disabled")
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    column = next(c for c in plan.collect_schema().names() if c.endswith("_occ_1"))
    rate = pl.sum_horizontal(cs.by_name("rate_1"))

    af.by_proxy = read.list.sum() + rate
    af.by_name = pl.col(column).list.sum() + rate
    af.doubled = read * 2.0

    out = af.collect()
    _x_and_rate_1(out, "by_proxy")
    _x_and_rate_1(out, "by_name")
    for pid, want in _DOUBLED.items():
        assert gap(lives(out, "doubled")[pid], want) <= TOL, pid


def _a_read_beside_a_regex() -> tuple[ActuarialFrame, pl.Expr]:
    """Name one read, and sum a regex reaching it and a model's list column."""
    af, g = _three_states()
    af.cf_1 = af.month * 1.0
    read = g.occupancy(af, state="disabled")
    return af, read.list.sum() + pl.concat_list(_ENDING_1).list.sum()


def _both_states_read() -> tuple[ActuarialFrame, pl.Expr]:
    """Name every state of a two-state product, and sum the lists by type."""
    af = ActuarialFrame({"policy_id": [1, 2], "death": [0.01, 0.02]})
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    g = StateGraph("ip", states=["alive", "dead"])
    g.probability("alive", "dead", af.death)
    af.y = af.month * 1.0
    alive = g.occupancy(af, state="alive").list.sum()
    dead = g.occupancy(af, state="dead").list.sum()
    return af, alive + dead + _ALL_THE_LISTS


def _every_state_read() -> tuple[ActuarialFrame, pl.Expr]:
    """Name every state of a three-state product, and sum the lists by type."""
    af, g = _three_states()
    af.y = af.month * 1.0
    active = g.occupancy(af, state="active").list.sum()
    disabled = g.occupancy(af, state="disabled").list.sum()
    dead = g.occupancy(af, state="dead").list.sum()
    return af, active + disabled + dead + _ALL_THE_LISTS


def _the_only_column_reached_is_named() -> tuple[ActuarialFrame, pl.Expr]:
    """Name one fold column, and reach exactly that column through a regex."""
    af, _ = _with_a_fold()
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    column = next(c for c in plan.collect_schema().names() if c.endswith("_occ_1"))
    return af, pl.col(column).list.sum() + pl.col(f"^{column}$").list.sum()


_NAMED_AND_SWEPT: dict[str, Callable[[], tuple[ActuarialFrame, pl.Expr]]] = {
    "one read beside a regex": _a_read_beside_a_regex,
    "both states of two": _both_states_read,
    "every state of three": _every_state_read,
    "the only column reached": _the_only_column_reached_is_named,
}


@pytest.mark.parametrize("line", list(_NAMED_AND_SWEPT))
def test_a_read_the_line_names_does_not_excuse_a_selection_reaching_it(
    line: str,
) -> None:
    """Named and selected, a fold's column is counted twice, so the line is refused."""
    af, total = _NAMED_AND_SWEPT[line]()

    with pytest.raises(ValueError, match="selection of columns") as refused:
        af.total = total

    _refused_in_the_model_s_words(refused)
    assert "total" not in af.columns
    assert "total" not in af.collect().columns


def test_a_selection_that_cannot_be_read_is_polars_to_refuse() -> None:
    """Asking for a column the frame does not hold is no question about the fold."""
    af, _ = _with_a_fold()

    with pytest.raises(pl.exceptions.ColumnNotFoundError):
        af.select(k=pl.sum_horizontal(pl.col("rate_1", "no_such_column")))


_SELECTIONS_WITH_NO_FOLD: dict[str, pl.Expr] = {
    "a sum by type": _ALL_THE_LISTS,
    "a sum over a regex": pl.sum_horizontal(pl.col("^.*_1$")),
}


@pytest.mark.parametrize("line", list(_SELECTIONS_WITH_NO_FOLD))
@pytest.mark.parametrize("declared", [False, True], ids=["no product", "not read"])
def test_a_model_holding_no_fold_selects_as_it_always_did(
    line: str, *, declared: bool
) -> None:
    af, _ = (
        _three_states()
        if declared
        else (
            ActuarialFrame({"policy_id": [1, 2]}).projection.set(
                start_date=datetime.date(2025, 1, 31),
                n_periods=3,
                frequency="monthly",
            ),
            None,
        )
    )
    af.y = af.month * 1.0
    af.rate_1 = af.policy_id * 0.5
    af.rate_2_1 = af.policy_id * 2.0

    af.total = _SELECTIONS_WITH_NO_FOLD[line]

    want = [6.0, 6.0] if line == "a sum by type" else [2.5, 5.0]
    assert af.collect()["total"].to_list() == want


def test_a_rename_over_a_selection_names_no_working_column() -> None:
    """The frame's other working columns stay out of the refusal's advice too."""
    af = ActuarialFrame({"policy_id": [1, 2], "rate": [0.25, 0.5]})
    af.fee = af.rate * 2.0
    af.fee = af.fee * 2.0

    with pytest.raises(ValueError, match="a_fee") as refused:
        af.select((pl.col(pl.Float64) * 2).name.prefix("a_"))

    message = str(refused.value)
    assert "__" not in message, message


# --- a held seed write and a fold laid again -----------------------------------------


def _reads_the_seed_it_writes(af: ActuarialFrame, g: StateGraph) -> int:
    """Write a valuation's seed from its own lives, and return the line that did."""
    r = g.occupancy(af, state="dead", given="disabled", time_in=af.months_on_claim)
    five = when(r.list.max() >= 0.0).then(5).otherwise(5)
    af.months_on_claim = af.months_on_claim + five
    return sys._getframe().f_lineno - 1  # noqa: SLF001 -- the line above


_TAKES_THE_FOLD_OFF: dict[str, Callable[[ActuarialFrame], ActuarialFrame]] = {
    "a selection keeping part of it": lambda af: af.select(pl.exclude("^.*_1$")),
    "a selection taking all of it": lambda af: af.select(*af.columns),
    "materialize": lambda af: af.materialize(),
}


@pytest.mark.parametrize("route", list(_TAKES_THE_FOLD_OFF))
def test_a_fold_laid_again_is_refused_over_a_seed_written_from_its_lives(
    route: str,
) -> None:
    """The fold would answer over the later seed; the frame's first read did not.

    A seed written from the valuation's own lives holds the fold while the
    fold stays on the plan. Once it has to go on again it would be folded
    over the seed as it now stands, and one valuation would answer two ways.
    """
    af, g = _claims_frame()
    af.rate_1 = af.death * 2.0
    af.x = _open_claims(af, g)
    moved = _reads_the_seed_it_writes(af, g)
    af = _TAKES_THE_FOLD_OFF[route](af)

    with pytest.raises(ValueError, match="whose input 'months_on_claim'") as refused:
        af.y = g.occupancy(
            af, state="dead", given="disabled", time_in=af.months_on_claim
        )

    message = str(refused.value)
    assert "This line reads StateGraph 'ip'" in message, message
    assert f"{Path(__file__).name}:{moved} after the frame first" in message, message
    assert "A frame folds each valuation of a product once" in message, message
    assert PREFIX not in message, message


def test_a_seed_written_from_its_lives_holds_while_the_fold_stays() -> None:
    """No selection, no second laying: the read answers from the fold as first read."""
    af, g = _claims_frame()
    af.x = _open_claims(af, g)
    _reads_the_seed_it_writes(af, g)

    af.y = _open_claims(af, g)

    out = af.collect()
    assert out["y"].to_list() == out["x"].to_list()


def test_a_held_write_after_the_fold_was_laid_again_is_still_a_move() -> None:
    """The second laying is judged from where the first left off."""
    af, g = _claims_frame()
    af.rate_1 = af.death * 2.0
    af.x = _open_claims(af, g)
    af = af.select(pl.exclude("^.*_1$"))
    af.y = _open_claims(af, g)
    _reads_the_seed_it_writes(af, g)
    af = af.materialize()

    with pytest.raises(ValueError, match="whose input 'months_on_claim'"):
        af.z = _open_claims(af, g)


def test_a_fold_laid_again_over_a_seed_unwritten_is_laid() -> None:
    af, g = _claims_frame()
    af.rate_1 = af.death * 2.0
    af.x = _open_claims(af, g)
    af = af.select(pl.exclude("^.*_1$"))

    af.y = _open_claims(af, g)

    out = af.collect()
    assert out["y"].to_list() == out["x"].to_list()


# --- a discounted fold, and the lives it answers -------------------------------------


def _lay(af: ActuarialFrame, prepared: Prepared) -> None:
    """Lay a discounted valuation's fold where a line first reads it.

    No line reads a discounted fold before the reserve's own lines exist, so
    the valuation is filed as its call's lowering files it, and the frame is
    handed the read as an assigned line hands it over.
    """
    artefacts.register_state_graph_fold(prepared.spec, prepared.run)
    af._ensure_state_graph_folds(  # noqa: SLF001 -- the frame's door, as an assigned line reaches it
        [fold_column(prepared.spec.column, "occ_0")]
    )


def test_a_discounted_fold_answers_the_lives_with_no_second_fold(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reserve's fold laid first: the lives read after it are its own, bit for bit.

    Lives fold forward and read no discount, so the discounted fold holds the
    undiscounted valuation's lives exactly.
    """
    laid = counted(monkeypatch)
    g = declare(af, tables)
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    assert laid == [held.spec.column]
    alone = projected(book())
    alone.open_claims = read(
        alone, declare(alone, tables), state="disabled", **_seeded(alone)
    )
    got = af.collect()["open_claims"].to_list()
    assert got == alone.collect()["open_claims"].to_list()


def test_lives_read_before_the_reserve_cost_one_more_fold(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The cost of sharing one way: a discount-free fold laid first stays its own."""
    laid = counted(monkeypatch)
    g = declare(af, tables)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    assert laid == [prepare(af, g, **_seeded(af)).spec.column, held.spec.column]


def test_two_discounts_fold_twice_and_the_first_answers_the_lives(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    laid = counted(monkeypatch)
    g = declare(af, tables)
    four = prepare(af, g, discount=0.04, **_seeded(af))
    five = prepare(af, g, discount=0.05, **_seeded(af))
    _lay(af, four)
    _lay(af, five)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    assert laid == [four.spec.column, five.spec.column]


def test_one_line_reading_the_lives_and_a_reserve_lays_the_reserve_s_fold_only(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever order the line names them in, the discounted fold is laid first."""
    laid = counted(monkeypatch)
    g = declare(af, tables)
    bare = prepare(af, g, **_seeded(af))
    held = prepare(af, g, discount=0.04, **_seeded(af))
    artefacts.register_state_graph_fold(bare.spec, bare.run)
    artefacts.register_state_graph_fold(held.spec, held.run)
    af._ensure_state_graph_folds(  # noqa: SLF001 -- one line naming both
        [
            fold_column(bare.spec.column, "occ_0"),
            fold_column(held.spec.column, "occ_0"),
        ]
    )
    assert laid == [held.spec.column]


def test_a_read_after_the_discount_s_column_moved_is_refused_with_its_move(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The valuation rate is passed as discount=, which the product never reads.

    The move for later values is a valuation of its own, at the later rate.
    """
    g = declare(af, tables)
    af.valuation_rate = af.issue_age * 0.0 + 0.04
    held = prepare(af, g, discount=af.valuation_rate, **_seeded(af))
    _lay(af, held)
    af.valuation_rate = af.valuation_rate + 0.01
    with pytest.raises(ValueError, match="input 'valuation_rate'") as refused:
        _lay(af, held)
    message = str(refused.value)
    assert (
        "For a run over the later values, write them under a name of their own "
        "and pass that column as discount=, which values the product afresh at the "
        "later rate as a valuation of its own, or write 'valuation_rate' before the "
        "frame first values the product."
    ) in message, message
    assert "declare the product's rates" not in message, message
    assert PREFIX not in message


def _alone() -> pl.DataFrame:
    """Return the open claims' lives on a frame that read nothing else."""
    alone = projected(book())
    g = declare(alone, ip_tables("state_graph_door"))
    alone.open_claims = read(alone, g, state="disabled", **_seeded(alone))
    return alone.collect()


def test_a_reserve_read_undiscounted_after_a_discounted_fold_lays_its_own(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The discounted fold answers the lives and the cash, and no reserve."""
    laid = counted(monkeypatch)
    g = declare(af, tables)
    bare = prepare(af, g, **_seeded(af)).spec
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    reserve = stream_expr(bare, "held", "benefit", state="disabled")
    af._ensure_state_graph_folds(reserve.meta.root_names())  # noqa: SLF001
    assert laid == [held.spec.column, bare.column]
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    got = plan.select(reserve.alias("reserve")).collect()["reserve"].to_list()
    alone = projected(book())
    folded = fold(alone, declare(alone, tables), **_seeded(alone))
    assert (
        got
        == folded.plan.select(reserve.alias("reserve")).collect()["reserve"].to_list()
    )
    assert af.collect()["open_claims"].to_list() == _alone()["open_claims"].to_list()


def test_the_lives_it_answers_are_bound_where_the_discounted_fold_was_laid(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """They were valued there, over the seed as it stood, so a later seed is a move."""
    g = declare(af, tables)
    _lay(af, prepare(af, g, discount=0.04, **_seeded(af)))
    af.months_on_claim = af.months_on_claim + 1
    with pytest.raises(ValueError, match="input 'months_on_claim'") as refused:
        af.open_claims = read(af, g, state="disabled", **_seeded(af))
    assert "values the claims afresh" in str(refused.value)


def test_a_moved_discount_leaves_the_lives_it_answered_to_be_read(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Lives read no discount, so the rate moving moves nothing they hold."""
    g = declare(af, tables)
    af.valuation_rate = af.issue_age * 0.0 + 0.04
    _lay(af, prepare(af, g, discount=af.valuation_rate, **_seeded(af)))
    af.valuation_rate = af.valuation_rate + 0.01
    af.open_claims = read(af, g, state="disabled", **_seeded(af))
    assert af.collect()["open_claims"].to_list() == _alone()["open_claims"].to_list()


def test_a_read_after_a_curve_s_column_moved_is_sent_to_project_again(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    held = prepare(af, g, discount=RISING, **_seeded(af))
    _lay(af, held)
    af.term_months = af.term_months + 12
    with pytest.raises(ValueError, match="input 'term_months'") as refused:
        _lay(af, held)
    message = str(refused.value)
    assert "project the frame again with af.projection.set(...)" in message, message
    assert "values the product afresh there" in message, message
    assert "later rate" not in message, message


def _with_the_lives_on(af: ActuarialFrame, tables: dict[str, Table]) -> Prepared:
    """Lay a discounted fold, read the lives it answers, and return the valuation."""
    af.rate_1 = af.issue_age * 2.0
    g = declare(af, tables)
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    af.x = read(af, g, state="disabled", **_seeded(af))
    return held


@pytest.mark.parametrize("route", list(_TAKES_THE_FOLD_OFF))
def test_lives_a_discounted_fold_answered_go_on_again_as_their_own_fold(
    route: str,
    af: ActuarialFrame,
    tables: dict[str, Table],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the fold gone the lives fold alone, once, and answer what they answered."""
    laid = counted(monkeypatch)
    held = _with_the_lives_on(af, tables)
    bare = prepare(af, declare(af, tables), **_seeded(af)).spec
    af = _TAKES_THE_FOLD_OFF[route](af)
    af.y = read(af, declare(af, tables), state="disabled", **_seeded(af))
    assert laid == [held.spec.column, bare.column]
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    names = plan.collect_schema().names()
    assert not [c for c in names if c.endswith("_right")]
    assert _across_rows._read_the_plan(plan) is None  # noqa: SLF001
    _lay(af, held)
    assert laid == [held.spec.column, bare.column, held.spec.column]
    out = af.collect()
    assert out["y"].to_list() == out["x"].to_list()
    assert out["y"].to_list() == _alone()["open_claims"].to_list()


@pytest.mark.parametrize("route", list(_TAKES_THE_FOLD_OFF))
@pytest.mark.parametrize("reading", ["the lives", "the reserve"])
def test_a_seed_written_from_lives_it_answered_is_a_move_when_the_fold_goes_on_again(
    route: str, reading: str, af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Either fold would start from the later seed, and the first read did not."""
    held = _with_the_lives_on(af, tables)
    g = declare(af, tables)
    lives_read = read(af, g, state="dead", **_seeded(af))
    five = when(lives_read.list.max() >= 0.0).then(5).otherwise(5)
    af.months_on_claim = af.months_on_claim + five
    af = _TAKES_THE_FOLD_OFF[route](af)

    def read_it_again() -> None:
        if reading == "the lives":
            af.y = read(af, g, state="disabled", **_seeded(af))
        else:
            _lay(af, held)

    with pytest.raises(ValueError, match="input 'months_on_claim'") as refused:
        read_it_again()
    assert PREFIX not in str(refused.value)


def test_a_seed_written_from_lives_it_answered_holds_while_the_fold_stays(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    _with_the_lives_on(af, tables)
    g = declare(af, tables)
    lives_read = read(af, g, state="dead", **_seeded(af))
    five = when(lives_read.list.max() >= 0.0).then(5).otherwise(5)
    af.months_on_claim = af.months_on_claim + five
    af.y = read(af, g, state="disabled", **_seeded(af))
    out = af.collect()
    assert out["y"].to_list() == out["x"].to_list()


def test_the_discounted_fold_can_go_on_again_with_the_lives_it_answered_still_there(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A selection takes the reserve's columns only: one more laying, of the reserve."""
    laid = counted(monkeypatch)
    held = _with_the_lives_on(af, tables)
    af = af.select(pl.exclude(f"^{held.spec.column}_.*$"))
    af.y = read(af, declare(af, tables), state="disabled", **_seeded(af))
    assert laid == [held.spec.column]
    _lay(af, held)
    assert laid == [held.spec.column, held.spec.column]
    out = af.collect()
    assert out["y"].to_list() == out["x"].to_list()


def test_a_selection_cannot_reach_the_lives_a_discounted_fold_answered(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """They are a fold's columns like any other, under the valuation's own name."""
    g = declare(af, tables)
    bare = prepare(af, g, **_seeded(af)).spec
    _lay(af, prepare(af, g, discount=0.04, **_seeded(af)))
    answered = [c for c in af._df.collect_schema().names() if c.startswith(bare.column)]  # noqa: SLF001
    assert answered
    assert all(map(is_state_graph_column, answered))
    with pytest.raises(
        ValueError, match="reaches the valuation of StateGraph 'ip'"
    ) as refused:
        af.with_columns(
            pl.sum_horizontal(pl.col(f"^{bare.column}_occ_.*$").list.sum()).alias(
                "total"
            )
        )
    assert PREFIX not in str(refused.value)


def test_a_read_of_the_lives_it_answered_given_no_name_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    bare = prepare(af, g, **_seeded(af)).spec
    _lay(af, prepare(af, g, discount=0.04, **_seeded(af)))
    with pytest.raises(
        ValueError, match="reads the lives in 'disabled' of StateGraph 'ip'"
    ) as refused:
        af.with_columns(pl.col(occupancy_column(bare, "disabled")))
    assert PREFIX not in str(refused.value)


def _valued_at_four(af: ActuarialFrame) -> ActuarialFrame:
    """Project the book, lay a discounted fold, read the lives it answers, widen."""
    af = af.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    g = declare(af, ip_tables("state_graph_door"))
    _lay(af, prepare(af, g, discount=0.04))
    af.on_claim = read(af, g, state="disabled")
    af = with_scenarios(af, ["BASE", "UP"])
    af.claims = (af.on_claim * af.monthly_benefit).list.sum()
    return af


@pytest.mark.parametrize("batch_size", [1, 2])
def test_a_run_cut_into_batches_reads_the_lives_off_a_discounted_fold(
    batch_size: int,
) -> None:
    """The step that shares the fold is a plain step, per policy, above the fold's."""
    total = run_aggregated(
        _valued_at_four, book(), [Sum("claims").alias("claims")], batch_size=batch_size
    ).claims
    assert total == pytest.approx(_by_hand(), rel=TOL)


def test_a_run_written_to_parquet_from_a_shared_fold_writes_no_working_column(
    tmp_path: Path,
) -> None:
    run_to_parquet(_valued_at_four, book(), tmp_path, batch_size=1)
    written = pl.read_parquet(sorted(tmp_path.glob("*.parquet")))
    assert not [c for c in written.columns if c.startswith("__")]
    assert written["claims"].sum() == pytest.approx(_by_hand(), rel=TOL)


# --- a seed is held by its own valuation's lives, and a discount never is ------------


def _rate_written_from(af: ActuarialFrame, held: Prepared) -> ActuarialFrame:
    """Write the valuation's rate 1% up, in a line reading the valuation's own value."""
    read_of_it = pl.col(fold_column(held.spec.column, "v0_0"))
    return af.with_columns(
        (pl.col("valuation_rate") + 0.01 + read_of_it * 0.0).alias("valuation_rate")
    )


def test_a_discount_written_from_the_valuation_s_own_value_is_a_move(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The fold stays at the earlier rate, so holding the write would answer at it.

    A seed so written holds, because no read expects the lives to start again
    from it. A rate is no start: the line after it reads as if it discounts at
    the later rate.
    """
    g = declare(af, tables)
    af.valuation_rate = af.issue_age * 0.0 + 0.04
    held = prepare(af, g, discount=af.valuation_rate, **_seeded(af))
    _lay(af, held)
    af = _rate_written_from(af, held)
    with pytest.raises(ValueError, match="input 'valuation_rate'") as refused:
        _lay(af, held)
    message = str(refused.value)
    assert (
        "pass that column as discount=, which values the product afresh at the "
        "later rate as a valuation of its own"
    ) in message, message
    assert PREFIX not in message, message


def test_a_seed_written_from_a_discounted_valuation_s_lives_still_holds(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """A seed holds as it did: the discount's scan judges the discount's columns."""
    g = declare(af, tables)
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    lives = pl.col(fold_column(held.spec.column, "occ_1"))
    af = af.with_columns(
        (pl.col("months_on_claim") + lives.list.len() * 0 + 5).alias("months_on_claim")
    )
    _lay(af, held)


def test_a_column_a_seed_and_the_discount_both_read_is_judged_for_the_discount(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Held as the seed, it still moves the rate."""
    g = declare(af, tables)
    rate = af.months_on_claim * 0.001
    held = prepare(af, g, discount=rate, **_seeded(af))
    _lay(af, held)
    lives = pl.col(fold_column(held.spec.column, "occ_1"))
    af = af.with_columns(
        (pl.col("months_on_claim") + lives.list.len() * 0 + 5).alias("months_on_claim")
    )
    with pytest.raises(ValueError, match="input 'months_on_claim'"):
        _lay(af, held)


def test_the_cash_a_discounted_fold_answers_is_the_undiscounted_valuation_s(
    af: ActuarialFrame, tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cash reads no discount, so it comes off the one fold, bit for bit."""
    laid = counted(monkeypatch)
    g = declare(af, tables)
    bare = prepare(af, g, **_seeded(af)).spec
    held = prepare(af, g, discount=0.04, **_seeded(af))
    _lay(af, held)
    cash = stream_expr(bare, "cashflow", "benefit")
    af._ensure_state_graph_folds(cash.meta.root_names())  # noqa: SLF001
    assert laid == [held.spec.column]
    plan = af._df  # noqa: SLF001 -- the fold's columns ride the plan
    assert plan is not None
    alone = projected(book())
    folded = fold(alone, declare(alone, tables), **_seeded(alone))
    assert (
        plan.select(cash.alias("cash")).collect()["cash"].to_list()
        == folded.plan.select(cash.alias("cash")).collect()["cash"].to_list()
    )
