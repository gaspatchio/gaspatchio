# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's trees, lowered on its cells.

Every test is held to hand values, and the ones that can be are also held,
bit for bit, to the inputs the kernel's cases were laid out with. Those rows
come from the core tests' reference model of the same product, cell by cell,
so they say what each of these trees should answer on each cell.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from functools import reduce
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines.format import (
    AtEntry,
    Col,
    OpNode,
    TimeIn,
    payload_tree_from_json,
)
from gaspatchio_jax.cells import (
    CellLeaves,
    CellPlan,
    cell_plan,
    gathered,
    lane_leaves,
    lane_plan,
    leaves_on_the_grid,
    lower_on_cells,
)
from gaspatchio_jax.checks import FlagBook, recording
from gaspatchio_jax.plan import ExecutionPlan, LoweringContext
from gaspatchio_jax.typed import DomainRefused, Value
from tests.conftest import PROJECT, entry, invocation

if TYPE_CHECKING:
    from types import ModuleType

    import jax
    import polars as pl

    from gaspatchio_jax.horizon import Horizon

CORE = PROJECT.parents[1] / "bindings/python"
FIXTURE = Path(__file__).parent / "fixtures/state_graph_kernel_cases.json"
CASES: dict[str, dict[str, Any]] = {
    case["name"]: case
    for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
}
IP_CASES = (
    "ip_full",
    "ip_k24",
    "ip_recoveries_full",
    "ip_recoveries_k24",
    "ip_seeded_full_d5",
    "ip_short_k24_at_the_horizon",
    "ip_seeded_k24_d30_intensity",
)
# The ages the fixture's income protection cases start at, as its dumper
# states them; their rows read the basis at these ages.
ISSUE_AGE = {"ip_short_k24_at_the_horizon": 63}
DEFAULT_ISSUE_AGE = 62
RECOVERY_SHARE = 0.4
TIME_IN_DISABLED: dict[str, Any] = {"op": "time_in", "state": "disabled"}


def _basis() -> ModuleType:
    """Return the core tests' synthetic income protection basis."""
    spec = importlib.util.spec_from_file_location(
        "ip_basis", CORE / "tests/multistate/ip_basis.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BASIS = _basis()


def _table(
    name: str, frame: pl.DataFrame, keys: list[str], value: str
) -> dict[str, Any]:
    """Return one assumptions entry from a Polars frame of the basis."""
    dtype = {"Int64": "i64", "Float64": "f64"}
    columns = [{"name": key, "dtype": dtype[str(frame[key].dtype)]} for key in keys]
    columns.append({"name": value, "dtype": "f64"})
    return entry(
        "table",
        {
            "dimensions": sorted(keys),
            "value": value,
            "columns": columns,
            "rows": [list(row) for row in frame.select([*keys, value]).rows()],
        },
        name,
    )


def _tables() -> list[dict[str, Any]]:
    """Return the case's tables, sealed under this document's own digests."""
    active = BASIS.active_rates()
    return [
        _table("kernel_cases_qx", active, ["age"], "qx_m"),
        _table("kernel_cases_ix", active, ["age"], "ix_m"),
        _table("kernel_cases_wx", active, ["age"], "wx_m"),
        _table(
            "kernel_cases_ctr_select",
            BASIS.ctr_select(),
            ["age_at_claim", "claim_month"],
            "ctr",
        ),
        _table("kernel_cases_ctr_ultimate", BASIS.ctr_ultimate(), ["age"], "ctr"),
    ]


def _with_our_digests(tree: object, tables: list[dict[str, Any]]) -> Any:  # noqa: ANN401
    """Return a payload tree whose table reads carry the digests of ``tables``.

    The fixture's trees carry the digests of the tables the core registered.
    The tests re-seal the same rows here, and the engine resolves a table by
    its whole digest.
    """
    if isinstance(tree, list):
        return [_with_our_digests(member, tables) for member in tree]
    if not isinstance(tree, dict):
        return tree
    copied = {key: _with_our_digests(value, tables) for key, value in tree.items()}
    attrs = copied.get("attrs")
    if isinstance(attrs, dict) and "table_fingerprint" in attrs:
        ours = next(one for one in tables if one["name"] == attrs["table"])
        attrs["table_fingerprint"] = ours["fingerprint"]
    return copied


def _context(
    columns: dict[str, dict[str, Any]],
    assumptions: list[dict[str, Any]] | None = None,
) -> LoweringContext:
    """Return a lowering context on one tiny document reading ``columns``."""
    reads = [{"op": "col", "name": name} for name in columns]
    expr = reduce(
        lambda left, right: {
            "op": "binop",
            "kind": "add",
            "left": left,
            "right": right,
        },
        reads,
    )
    one = invocation(expr, columns, "list[f64]", assumptions=assumptions)
    plan = ExecutionPlan.stage_inspect(one.document)
    inputs = plan.stage_validate_inputs(one.inputs)
    record = plan.records["answer@1"]
    return LoweringContext(plan, record, inputs.columns, inputs.dictionary, inputs.rows)


def _flagged(book: FlagBook) -> set[str]:
    """Return every check raised in ``book`` over at least one cell."""
    return {one.name for one in book.entries if bool(np.any(np.asarray(one.mask)))}


def _bits(cells: jax.Array | np.ndarray) -> np.ndarray:
    """Return an array's float64 bit patterns."""
    return np.asarray(cells, dtype=np.float64).view(np.int64)


def _one_axis(column: Value) -> Horizon:
    """Return a per-period column's own axis."""
    assert column.horizon is not None
    return column.horizon


def _grid_of(
    ctx: LoweringContext, plan: CellPlan, on: str, **entries: Value
) -> CellLeaves:
    """Return the leaves of ``plan``, on the axis of the column ``on``."""
    axis = _one_axis(ctx.column(on))
    return leaves_on_the_grid(plan=plan, periods=axis, boundaries=axis, entries=entries)


def _column(values: list[list[float]]) -> dict[str, Any]:
    return {"dtype": "list[f64]", "values": values}


def test_time_in_is_the_months_on_each_cell() -> None:
    """The months a life has been in the state, cell by cell, by hand."""
    ctx = _context({"f": _column([[10.0, 20.0, 30.0]])})
    full = cell_plan(horizon=3, ultimate_after=None, first=0)
    with recording():
        cells = lower_on_cells(TimeIn("disabled"), _grid_of(ctx, full, "f"), ctx)
    # Periods and months in the grid's order: 0/0, 1/0, 1/1, 2/0, 2/1, 2/2.
    assert np.asarray(cells).tolist() == [[0.0, 0.0, 1.0, 0.0, 1.0, 2.0]]

    # First reachable at period 1: a life is on (1,0), (2,0), (2,1), and the
    # three cells it is not on read the first cell it is.
    later = cell_plan(horizon=3, ultimate_after=None, first=1)
    assert later.reached.tolist() == [False, True, False, True, True, False]
    with recording():
        cells = lower_on_cells(TimeIn("disabled"), _grid_of(ctx, later, "f"), ctx)
    assert np.asarray(cells).tolist() == [[0.0, 0.0, 0.0, 0.0, 1.0, 0.0]]

    # A clock pooled at 1: two rungs each period, the second a shared one.
    pooled = cell_plan(horizon=3, ultimate_after=1, first=0)
    assert pooled.months.tolist() == [0, 0, 0, 1, 0, 1]
    assert pooled.reached.tolist() == [True, False, True, True, True, True]


def test_the_cells_past_the_rung_are_the_pool_check_s() -> None:
    """Cells past a rung pooled at 1, over four periods: every one (t, d>=2)."""
    past = cell_plan(horizon=4, ultimate_after=1, first=0, past_the_rung=True)
    assert past.period.tolist() == [2, 3, 3]
    assert past.months.tolist() == [2, 2, 3]
    assert past.reached.tolist() == [True, True, True]


def test_a_frame_list_is_read_at_each_cell_s_period() -> None:
    """A per-period column is that column at each cell's own period."""
    ctx = _context({"f": _column([[10.0, 20.0, 30.0]])})
    plan = cell_plan(horizon=3, ultimate_after=None, first=0)
    leaves = _grid_of(ctx, plan, "f")
    with recording():
        cells = lower_on_cells(Col("f"), leaves, ctx)
    assert np.asarray(cells).tolist() == [[10.0, 20.0, 20.0, 30.0, 30.0, 30.0]]


def _a_full_grid(ctx: LoweringContext, on: str, periods: int) -> CellLeaves:
    """Return the leaves of a full grid over ``periods``, on ``on``'s axis."""
    plan = cell_plan(horizon=periods, ultimate_after=None, first=0)
    return _grid_of(ctx, plan, on)


def test_a_column_shorter_than_the_cells_read_is_refused_by_name() -> None:
    """A list of another length than the boundaries is another projection's."""
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0, 4.0]]), "short": _column([[0.1, 0.2]])}
    )
    with pytest.raises(DomainRefused) as caught, recording():
        lower_on_cells(Col("short"), _a_full_grid(ctx, "f", 4), ctx)
    assert "the column 'short' holds 2 values" in caught.value.what
    assert "lays 4 boundaries" in caught.value.what
    assert "af.projection.set(...)" in caught.value.move


def test_a_value_at_entry_shorter_than_the_cells_read_is_refused_by_name() -> None:
    """The same read through a value fixed on entry, said of that value."""
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0, 4.0]]), "short": _column([[40.0, 41.0]])}
    )
    plan = cell_plan(horizon=4, ultimate_after=None, first=0)
    with pytest.raises(DomainRefused) as caught, recording():
        _grid_of(ctx, plan, "f", age_at_claim=ctx.column("short"))
    assert "the value at entry 'age_at_claim' holds 2 values" in caught.value.what


def test_a_column_of_the_boundaries_is_read_one_value_past_the_cells() -> None:
    """Three periods read four boundaries: a column holds one value each."""
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0, 4.0]]), "long": _column([[5.0, 6.0, 7.0, 8.0]])}
    )
    with recording() as book:
        cells = lower_on_cells(Col("long"), _a_full_grid(ctx, "f", 3), ctx)
    assert np.asarray(cells).tolist() == [[5.0, 6.0, 6.0, 7.0, 7.0, 7.0]]
    assert _flagged(book) == set()


def test_a_column_longer_than_the_boundaries_is_refused_by_name() -> None:
    """A list running past the boundaries is another projection's too."""
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0]]), "long": _column([[5.0, 6.0, 7.0, 8.0]])}
    )
    with pytest.raises(DomainRefused) as caught, recording():
        lower_on_cells(Col("long"), _a_full_grid(ctx, "f", 3), ctx)
    assert "the column 'long' holds 4 values" in caught.value.what
    assert "lays 3 boundaries" in caught.value.what


def test_a_list_read_on_a_clocked_state_is_told_to_build_a_column_first() -> None:
    """A reduction is refused on the grid, so the advice cannot be to write one."""
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0]]), "long": _column([[5.0, 6.0, 7.0, 8.0]])}
    )
    with pytest.raises(DomainRefused) as caught, recording():
        lower_on_cells(Col("long"), _a_full_grid(ctx, "f", 3), ctx)
    move = caught.value.move
    assert "as a column of the frame first" in move, move
    assert "the list is read whole" not in move, move


def test_a_list_read_with_no_clock_keeps_the_advice_to_reduce_it_where_it_is_read() -> (
    None
):
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0]]), "long": _column([[5.0, 6.0, 7.0, 8.0]])}
    )
    leaves = _a_full_grid(ctx, "f", 3)
    with pytest.raises(DomainRefused) as caught, recording():
        gathered(
            ctx.column("long"),
            leaves.plan.period,
            leaves.axis,
            own_cells=leaves.own_cells,
            boundaries=leaves.boundaries,
            written="the column 'long'",
            on_a_clock=False,
        )
    move = caught.value.move
    assert ".list.mean() or .list.get(0), say, and the list is read whole" in move
    assert "as a column of the frame first" not in move


def test_an_unreached_cell_past_a_column_is_not_refused() -> None:
    """Only a cell a policy is on is held to the column's periods.

    The state is first reached at period 3 and the policy stops at 2, so no
    cell is the policy's, though the fallback of them all reads period 3.
    """
    ctx = _context({"short": _column([[0.1, 0.2]])})
    plan = cell_plan(horizon=4, ultimate_after=None, first=3)
    assert plan.period.max() == 3
    with recording() as book:
        lower_on_cells(Col("short"), _grid_of(ctx, plan, "short"), ctx)
    assert _flagged(book) == set()


def test_a_short_column_in_a_batch_the_program_was_not_built_on_is_flagged() -> None:
    """The arrays carry the check, for a batch reusing a compiled program.

    A program is compiled once per shape, on the first batch's counts. Here
    the host counts say the column is long enough, as that batch's did, and
    the counts the program reads say it is not.
    """
    ctx = _context(
        {"f": _column([[1.0, 2.0, 3.0, 4.0]]), "short": _column([[0.1, 0.2]])}
    )
    short = ctx.column("short")
    held = _one_axis(short)
    built_on = replace(held, lengths=np.array([4], dtype=np.int64))
    plan = cell_plan(horizon=4, ultimate_after=None, first=0)
    leaves = _grid_of(ctx, plan, "f")
    with recording() as book:
        gathered(
            replace(short, horizon=built_on),
            plan.period,
            leaves.axis,
            own_cells=leaves.own_cells,
            boundaries=leaves.boundaries,
            written="the column 'short'",
        )
    assert _flagged(book) == {"state_graph.length"}


def test_a_one_value_per_policy_answer_is_spread_to_the_cells() -> None:
    """A value that is one number per policy holds that number at every cell."""
    ctx = _context(
        {"f": _column([[10.0, 20.0, 30.0]]), "s": {"dtype": "f64", "values": [4.0]}}
    )
    leaves = _grid_of(ctx, cell_plan(horizon=3, ultimate_after=None, first=0), "f")
    with recording():
        cells = lower_on_cells(Col("s"), leaves, ctx)
    assert np.asarray(cells).tolist() == [[4.0] * 6]


def test_at_entry_is_read_at_the_entry_period() -> None:
    """A value at entry is the column at the cell's entry period, ``t - d``."""
    ctx = _context({"age": _column([[40.0, 41.0, 42.0]])})
    plan = cell_plan(horizon=3, ultimate_after=None, first=0)
    with recording():
        leaves = _grid_of(ctx, plan, "age", age_at_claim=ctx.column("age"))
        cells = lower_on_cells(AtEntry("age_at_claim"), leaves, ctx)
    # entries (0,0)=0, (1,0)=1, (1,1)=0, (2,0)=2, (2,1)=1, (2,2)=0
    assert np.asarray(cells).tolist() == [[40.0, 41.0, 40.0, 42.0, 41.0, 40.0]]


def test_at_entry_of_an_unnamed_value_is_refused_by_name() -> None:
    """A value at entry no state declared says which it is, by its own name."""
    ctx = _context({"age": _column([[40.0, 41.0, 42.0]])})
    plan = cell_plan(horizon=3, ultimate_after=None, first=0)
    with recording():
        leaves = _grid_of(ctx, plan, "age", age_at_claim=ctx.column("age"))
        with pytest.raises(DomainRefused, match="age_at_onset"):
            lower_on_cells(AtEntry("age_at_onset"), leaves, ctx)


def _on_the_lane(
    ctx: LoweringContext,
    *,
    seed: int,
    capped: bool,
    clock: int | None,
    entries: dict[str, jax.Array],
) -> CellLeaves:
    """Return the leaves of a lane the length of the context's column ``f``."""
    axis = _one_axis(ctx.column("f"))
    return lane_leaves(
        plan=lane_plan(axis.bucket),
        periods=axis,
        boundaries=axis,
        seed=np.array([seed], dtype=np.int64),
        entries=entries,
        clock=clock,
        capped=capped,
    )


def test_the_lane_s_months_are_the_period_plus_the_seed() -> None:
    """A life that starts in the state counts on from its seed."""
    ctx = _context({"f": _column([[1.0, 2.0, 3.0, 4.0]])})
    leaves = _on_the_lane(ctx, seed=23, capped=True, clock=24, entries={})
    with recording():
        cells = np.asarray(lower_on_cells(TimeIn("disabled"), leaves, ctx))
    # Clipped at the rung for the fold.
    assert cells[0, :4].tolist() == [23.0, 24.0, 24.0, 24.0]

    leaves = _on_the_lane(ctx, seed=23, capped=False, clock=24, entries={})
    with recording():
        cells = np.asarray(lower_on_cells(TimeIn("disabled"), leaves, ctx))
    # Left unclipped for the pool check, which reads the cells past the rung.
    assert cells[0, :4].tolist() == [23.0, 24.0, 25.0, 26.0]


def test_an_at_entry_on_the_lane_is_the_seeded_value() -> None:
    """An ``AtEntry`` read on the lane is what the life was seeded with."""
    ctx = _context({"f": _column([[1.0, 2.0]])})
    leaves = _on_the_lane(
        ctx,
        seed=5,
        capped=True,
        clock=None,
        entries={"age_at_claim": np.array([55.0])},
    )
    with recording():
        cells = np.asarray(lower_on_cells(AtEntry("age_at_claim"), leaves, ctx))
    assert cells[0, :2].tolist() == [55.0, 55.0]


def _case_tree(tree_json: dict[str, Any], tables: list[dict[str, Any]]) -> OpNode:
    return payload_tree_from_json(_with_our_digests(tree_json, tables))


def _rate_of(payload: dict[str, Any], src: str, dst: str) -> dict[str, Any]:
    """Return one transition's tree, probability or intensity, from the payload."""
    move = next(
        one for one in payload["transitions"] if (one["from"], one["to"]) == (src, dst)
    )
    tree: dict[str, Any] = move.get("probability") or move["intensity"]
    return tree


def _case_context(age: int, horizon: int) -> LoweringContext:
    """Return a one-policy context with the case's frame and tables."""
    tables = _tables()
    return _context(
        {
            "attained_age": {
                "dtype": "list[i64]",
                "values": [[age + t // 12 for t in range(horizon)]],
            },
            "recovery_share": {"dtype": "f64", "values": [RECOVERY_SHARE]},
            "issue_age": {"dtype": "i64", "values": [age]},
        },
        tables,
    )


def _entries_on(
    case: dict[str, Any], ctx: LoweringContext, tables: list[dict[str, Any]]
) -> dict[str, Value]:
    """Return every value at entry, as lowered on the frame."""
    return {
        one["name"]: ctx.lower(_case_tree(one["expr"], tables))
        for one in case["payload"]["entries"]
    }


@pytest.mark.parametrize("name", IP_CASES)
def test_a_lookup_is_read_on_cells(name: str) -> None:
    """A rate that reads tables on the grid, its clock and its value at entry.

    The fixture's rows are the reference model's numbers for these cells, so
    a reached cell is held to them bit for bit: an intensity's cells to the
    forces it read, a probability's to the row. An
    unreached cell in the fixture holds the rate at its own (t, d), not the
    layout's fallback, and is not compared.
    """
    case = CASES[name]
    age = ISSUE_AGE.get(name, DEFAULT_ISSUE_AGE)
    kwargs, row, horizon = case["kwargs"], case["row"], case["row"]["horizon"]
    tables = _tables()
    ctx = _case_context(age, horizon)
    k_setting = kwargs["clock"][kwargs["state_names"].index("disabled")]
    k = None if k_setting == 0 else k_setting
    first = kwargs["first_periods"][kwargs["state_names"].index("disabled")]
    entries = _entries_on(case, ctx, tables)
    axis = _one_axis(ctx.column("attained_age"))
    with recording() as book:
        grid = leaves_on_the_grid(
            plan=cell_plan(horizon=axis.bucket, ultimate_after=k, first=first),
            periods=axis,
            boundaries=axis,
            entries=entries,
        )
        for e, (src, dst) in enumerate(map(tuple, kwargs["edges"])):
            source, target = kwargs["state_names"][src], kwargs["state_names"][dst]
            if source != "disabled":
                continue
            cells = np.asarray(
                lower_on_cells(
                    _case_tree(_rate_of(case["payload"], source, target), tables),
                    grid,
                    ctx,
                )
            )[0]
            want = np.asarray(case.get("forces", row)[f"edge_grid_{e}"])
            mine = cells[: want.size]
            reached = grid.plan.reached[: want.size]
            assert np.array_equal(_bits(mine[reached]), _bits(want[reached]))
    assert _flagged(book) == set()


def test_a_lookup_past_the_rung_is_the_fixture_s() -> None:
    """The pool check's cells past the rung read the same tree the same way."""
    case = CASES["ip_k24"]
    kwargs = case["kwargs"]
    row, horizon = case["row"], case["row"]["horizon"]
    tables = _tables()
    ctx = _case_context(DEFAULT_ISSUE_AGE, horizon)
    entries = _entries_on(case, ctx, tables)
    axis = _one_axis(ctx.column("attained_age"))
    first = kwargs["first_periods"][kwargs["state_names"].index("disabled")]
    with recording() as book:
        past = leaves_on_the_grid(
            plan=cell_plan(
                horizon=axis.bucket, ultimate_after=24, first=first, past_the_rung=True
            ),
            periods=axis,
            boundaries=axis,
            entries=entries,
        )
        cells = np.asarray(
            lower_on_cells(
                _case_tree(_rate_of(case["payload"], "disabled", "off_claim"), tables),
                past,
                ctx,
            )
        )[0]
    want = np.asarray(row["past_edge_grid_3"])
    # The fixture lays the 66 cells past the rung over the case's 36 periods,
    # and the bucket holds more than those.
    held = past.plan.period < horizon
    assert np.array_equal(_bits(cells[held]), _bits(want))
    assert _flagged(book) == set()


@pytest.mark.parametrize("name", ["ip_seeded_full_d5", "ip_seeded_k24_d30_intensity"])
def test_a_rate_on_the_seed_lane_is_the_fixture_s(name: str) -> None:
    """A seeded life's rate on its lane, its count held at the rung.

    Against the fixture's own: the seeded age at claim is the one the
    fixture's rows read, ``issue age + (-seed) // 12``.
    """
    case = CASES[name]
    kwargs, row = case["kwargs"], case["row"]
    age = DEFAULT_ISSUE_AGE
    tables = _tables()
    k_setting = kwargs["clock"][kwargs["state_names"].index("disabled")]
    ctx = _case_context(age, row["horizon"])
    axis = _one_axis(ctx.column("attained_age"))
    lane = lane_leaves(
        plan=lane_plan(axis.bucket),
        periods=axis,
        boundaries=axis,
        seed=np.array([row["seed_d"]], dtype=np.int64),
        entries={
            "age_at_claim": np.array([age + (-row["seed_d"]) // 12], dtype=np.int64)
        },
        clock=None if k_setting == 0 else k_setting,
    )
    with recording() as book:
        cells = np.asarray(
            lower_on_cells(
                _case_tree(_rate_of(case["payload"], "disabled", "active"), tables),
                lane,
                ctx,
            )
        )[0]
    e = [tuple(edge) for edge in kwargs["edges"]].index(
        (kwargs["state_names"].index("disabled"), kwargs["state_names"].index("active"))
    )
    want = np.asarray(case.get("forces", row)[f"edge_seed_{e}"])
    assert np.array_equal(_bits(cells[: want.size]), _bits(want))
    assert _flagged(book) == set()


def test_an_unreached_cell_reads_the_fallback_not_a_miss() -> None:
    """A table stopping at the last reachable duration answers with no refusal.

    The cells a life cannot be on (``months`` past the last reachable one)
    would each be a key the table does not carry; at their fallback they are
    not. Read by hand here, and the cell that would have missed is named.
    """
    tree = {
        "op": "call",
        "name": "lookup",
        "args": [TIME_IN_DISABLED],
        "attrs": {
            "table": "by_months",
            "table_fingerprint": "unset",
            "on_missing": "raise",
            "fill_value": None,
        },
    }
    keys = [{"name": "months", "dtype": "i64"}, {"name": "rate", "dtype": "f64"}]
    table = entry(
        "table",
        {
            "dimensions": ["months"],
            "value": "rate",
            "columns": keys,
            # Months 0..2 only: a life is on at most two periods after period 1.
            "rows": [[0, 0.1], [1, 0.2], [2, 0.3]],
        },
        "by_months",
    )
    ctx = _context({"f": _column([[0.0] * 4])}, [table])
    plan = cell_plan(horizon=4, ultimate_after=None, first=1)
    # Without a fallback, the cell (3,3) at d=3 would have keyed the table
    # past its last row.
    assert not plan.reached.tolist()[-1]
    leaves = _grid_of(ctx, plan, "f")
    with recording() as book:
        cells = lower_on_cells(
            payload_tree_from_json(_with_our_digests(tree, [table])), leaves, ctx
        )
    assert _flagged(book) == set()
    assert np.asarray(cells)[0, plan.reached].tolist() == [0.1, 0.1, 0.2, 0.1, 0.2, 0.3]


def test_a_table_starting_at_the_first_reachable_age_answers_at_entry() -> None:
    """A value at entry at an unreached cell reads the fallback's entry period.

    A life first reaches the state at period 1, so no claim starts at age 40.
    The table starts at 41: the unreached cells' own entry period would key it
    below its first row.
    """
    tree = {
        "op": "call",
        "name": "lookup",
        "args": [{"op": "at_entry", "name": "age_at_claim"}],
        "attrs": {
            "table": "by_age_at_claim",
            "table_fingerprint": "unset",
            "on_missing": "raise",
            "fill_value": None,
        },
    }
    table = entry(
        "table",
        {
            "dimensions": ["age"],
            "value": "rate",
            "columns": [
                {"name": "age", "dtype": "i64"},
                {"name": "rate", "dtype": "f64"},
            ],
            "rows": [[41, 0.1], [42, 0.2], [43, 0.3]],
        },
        "by_age_at_claim",
    )
    ctx = _context(
        {"attained_age": {"dtype": "list[i64]", "values": [[40, 41, 42, 43]]}}, [table]
    )
    plan = cell_plan(horizon=4, ultimate_after=None, first=1)
    with recording() as book:
        leaves = _grid_of(
            ctx, plan, "attained_age", age_at_claim=ctx.column("attained_age")
        )
        cells = lower_on_cells(
            payload_tree_from_json(_with_our_digests(tree, [table])), leaves, ctx
        )
    assert _flagged(book) == set()
    # Reached, in order: entered at period 1; at 2 and 1; at 3, 2 and 1.
    assert np.asarray(cells)[0, plan.reached].tolist() == [0.1, 0.2, 0.1, 0.3, 0.2, 0.1]


def test_a_shorter_policy_s_padded_periods_are_not_cells_of_its_grid() -> None:
    """A lookup that misses on padding is not a miss.

    The first policy's own periods stop at two and the bucket is longer; its
    ``attained_age`` is padding at the cells past them. The table covers the
    second policy's ages only, so a read of padding would miss.
    """
    tree = {
        "op": "call",
        "name": "lookup",
        "args": [{"op": "col", "name": "attained_age"}],
        "attrs": {
            "table": "by_age",
            "table_fingerprint": "unset",
            "on_missing": "raise",
            "fill_value": None,
        },
    }
    table = entry(
        "table",
        {
            "dimensions": ["age"],
            "value": "rate",
            "columns": [
                {"name": "age", "dtype": "i64"},
                {"name": "rate", "dtype": "f64"},
            ],
            "rows": [[40 + t, 0.01 * (t + 1)] for t in range(4)],
        },
        "by_age",
    )
    ctx = _context(
        {
            "attained_age": {
                "dtype": "list[i64]",
                "values": [[40, 41], [40, 41, 42, 43]],
            },
        },
        [table],
    )
    axis = _one_axis(ctx.column("attained_age"))
    plan = cell_plan(horizon=axis.bucket, ultimate_after=None, first=0)
    leaves = leaves_on_the_grid(plan=plan, periods=axis, boundaries=axis, entries={})
    with recording() as book:
        cells = np.asarray(
            lower_on_cells(
                payload_tree_from_json(_with_our_digests(tree, [table])), leaves, ctx
            )
        )
    assert _flagged(book) == set()
    # The first policy's three cells over its own periods read by hand.
    assert cells[0, :3].tolist() == [0.01, 0.02, 0.02]
    assert cells[1, :3].tolist() == [0.01, 0.02, 0.02]


def test_time_in_outside_a_cell_tree_is_refused_by_name() -> None:
    """A clock leaf with no cell to read names what the model wrote."""
    ctx = _context({"f": _column([[1.0, 2.0]])})
    plan = ctx._plan  # noqa: SLF001 -- the lowering a node reaches
    with pytest.raises(DomainRefused) as caught:
        plan.lower(TimeIn("disabled"), ctx)
    assert "g.time_in('disabled')" in caught.value.what
    assert "read only inside a rate, pattern or value at entry" in caught.value.what

    with pytest.raises(DomainRefused) as caught:
        plan.lower(AtEntry("age_at_claim"), ctx)
    assert "age_at_claim" in caught.value.what


def test_the_cell_binding_is_only_for_the_one_tree() -> None:
    """A cell tree's binding does not leak into whatever is lowered next."""
    ctx = _context({"f": _column([[1.0, 2.0]])})
    plan = cell_plan(horizon=2, ultimate_after=None, first=0)
    leaves = _grid_of(ctx, plan, "f")
    with recording():
        lower_on_cells(TimeIn("disabled"), leaves, ctx)
    assert ctx.cells is None
    with pytest.raises(DomainRefused):
        ctx.lower(TimeIn("disabled"))
