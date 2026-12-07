# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's fold, held bit for bit to the kernel's on the CPU.

Every case is the kernel's own laid-out inputs, committed with the answer the
kernel gave them. The fold here runs from those inputs under ``jax.jit`` --
every array an argument, so XLA compiles the arithmetic rather than folding it
at compile time -- and every output is compared on its float64 bit patterns,
so a sign of zero is a difference. On CI's current-JAX row a finite value may
stand within ``tests.agreement_band.JAX_BAND`` of the kernel's instead; NaN
positions, the sign of a zero, shapes and dtypes stay exact there too.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jax
import jax.numpy as jnp
import numpy as np
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio_jax.cells import CellPlan, cell_plan
from gaspatchio_jax.state_graph_fold import (
    CHECKS,
    FoldInputs,
    FoldOutputs,
    KernelPayment,
    Product,
    fold,
    product_of,
    unguarded,
)
from tests.agreement_band import assert_agrees
from tests.helpers import measured_for_bits

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURE = Path(__file__).parent / "fixtures" / "state_graph_kernel_cases.json"
CASES: list[dict[str, Any]] = json.loads(FIXTURE.read_text("utf-8"))["cases"]
BY_NAME = {case["name"]: case for case in CASES}
WITH_PAYLOAD = [case["name"] for case in CASES if case["payload"] is not None]
NO_CLOCK = -1
FULL = 0
# A bucket wider than the row: the row's own values, then padding.
PADDED_BY = 7
# How far the unguarded body may stand from the kernel, against the value's scale.
BAND = 1e-12


def _given(case: dict[str, Any]) -> str:
    kwargs = case["kwargs"]
    return str(kwargs["state_names"][kwargs["given"]])


def _product_of_kwargs(case: dict[str, Any]) -> Product:
    """Return the product a kernel-only case declares: it has no payload."""
    kwargs = case["kwargs"]
    names: list[str] = kwargs["state_names"]
    edges = [(names[a], names[b]) for a, b in kwargs["edges"]]
    payments = []
    for name, paid in zip(kwargs["payment_names"], kwargs["payments"], strict=True):
        if paid["kind"] == "sojourn":
            payments.append(
                KernelPayment(name, names[paid["state"]], None, paid["timing"])
            )
        else:
            src, dst = edges[paid["edge"]]
            payments.append(KernelPayment(name, src, (src, dst), "end_of_period"))
    return Product(
        name=case["name"],
        states=tuple(names),
        clocks={
            state: None if clock == FULL else clock
            for state, clock in zip(names, kwargs["clock"], strict=True)
            if clock != NO_CLOCK
        },
        edges=tuple(edges),
        kinds=dict.fromkeys((src for src, _ in edges), "probability"),
        payments=tuple(payments),
        entries=(),
        period_years=1.0 / 12.0,
    )


def _product(case: dict[str, Any]) -> Product:
    if case["payload"] is None:
        return _product_of_kwargs(case)
    return product_of(case["payload"])


def _width(clock: int, bucket: int) -> int:
    """Return how many cells of periods-in-state one state holds at ``bucket``."""
    if clock == NO_CLOCK:
        return 1
    if clock == FULL or clock >= bucket:
        return bucket + 1
    return clock + 1


def _kernel_index(clock: int, t: int, d: int) -> int:
    if clock == NO_CLOCK:
        return t
    if clock == FULL:
        return t * (t + 1) // 2 + d
    return t * (clock + 1) + d


def _cells_at(clock: int, t: int) -> int:
    if clock == NO_CLOCK:
        return 1
    return t + 1 if clock == FULL else clock + 1


def _dense(
    values: list[float], clock: int, horizon: int, bucket: int, *, fill: float
) -> np.ndarray:
    """Lay one kernel list out as ``[bucket, cells]``, padded with ``fill``."""
    width = _width(clock, bucket)
    out = np.full((bucket, width), fill, dtype=np.float64)
    for t in range(horizon):
        for d in range(min(_cells_at(clock, t), width)):
            out[t, d] = values[_kernel_index(clock, t, d)]
    return out


def _padded(values: list[float], bucket: int, *, fill: float) -> np.ndarray:
    out = np.full(bucket, fill, dtype=np.float64)
    out[: len(values)] = values
    return out


def _source_of(case: dict[str, Any], e: int) -> int:
    source: int = case["kwargs"]["edges"][e][0]
    return source


def _row_arrays(
    case: dict[str, Any], bucket: int, *, fill: float = np.nan
) -> dict[str, Any]:
    """Return one row of the case, laid at ``bucket``'s width, ready to stack."""
    kwargs = case["kwargs"]
    row = case["row"]
    horizon: int = row["horizon"]
    names: list[str] = kwargs["state_names"]
    clocks: list[int] = kwargs["clock"]
    edges = [(names[a], names[b]) for a, b in kwargs["edges"]]
    probabilities = {}
    lane = {}
    for e, (src, dst) in enumerate(edges):
        probabilities[src, dst] = _dense(
            row[f"edge_grid_{e}"],
            clocks[_source_of(case, e)],
            horizon,
            bucket,
            fill=fill,
        )
        if row[f"edge_seed_{e}"]:
            lane[src, dst] = _padded(row[f"edge_seed_{e}"], bucket, fill=fill)
    patterns: dict[int, np.ndarray] = {}
    lane_patterns: dict[int, np.ndarray] = {}
    for p, paid in enumerate(kwargs["payments"]):
        if paid["kind"] == "sojourn":
            patterns[p] = _dense(
                row[f"pay_grid_{p}"], clocks[paid["state"]], horizon, bucket, fill=fill
            )
            if row[f"pay_seed_{p}"]:
                lane_patterns[p] = _padded(row[f"pay_seed_{p}"], bucket, fill=fill)
        else:
            patterns[p] = _padded(row[f"pay_grid_{p}"], bucket, fill=fill)
    return {
        "probabilities": probabilities,
        "lane": lane,
        "patterns": patterns,
        "lane_patterns": lane_patterns,
        "discount": _padded(row["v"], bucket, fill=fill),
        "seed": row["seed_d"],
        "periods": horizon,
    }


def _plans(case: dict[str, Any], bucket: int) -> dict[str, CellPlan]:
    kwargs = case["kwargs"]
    plans = {}
    for state, clock, first in zip(
        kwargs["state_names"], kwargs["clock"], kwargs["first_periods"], strict=True
    ):
        if clock == NO_CLOCK:
            continue
        plans[state] = cell_plan(
            horizon=bucket,
            ultimate_after=None if clock == FULL else clock,
            first=first,
        )
    return plans


def _stacked(rows: list[dict[str, Any]], member: str) -> Any:  # noqa: ANN401
    first = rows[0][member]
    if isinstance(first, dict):
        return {
            key: jnp.asarray(np.stack([row[member][key] for row in rows]))
            for key in first
        }
    return jnp.asarray(np.stack([np.asarray(row[member]) for row in rows]))


def _inputs_of(
    rows: list[dict[str, Any]], case: dict[str, Any], bucket: int
) -> FoldInputs:
    return FoldInputs(
        probabilities=_stacked(rows, "probabilities"),
        lane=_stacked(rows, "lane"),
        patterns=_stacked(rows, "patterns"),
        discount=_stacked(rows, "discount"),
        seed=jnp.asarray(
            np.array([row["seed"] for row in rows], dtype=np.int64),
        ),
        periods=jnp.asarray(
            np.array([row["periods"] for row in rows], dtype=np.int64),
        ),
        plans=_plans(case, bucket),
        given=_given(case),
        lane_patterns=_stacked(rows, "lane_patterns"),
    )


def _inputs(case: dict[str, Any]) -> FoldInputs:
    """Return the case's own row, alone, at its own horizon."""
    bucket: int = case["row"]["horizon"]
    return _inputs_of([_row_arrays(case, bucket)], case, bucket)


_ARRAYS = (
    "probabilities",
    "lane",
    "patterns",
    "discount",
    "seed",
    "periods",
    "lane_patterns",
    "past_probabilities",
    "past_lane",
    "past_patterns",
    "past_lane_patterns",
)


def _jitted(
    inputs: FoldInputs,
    product: Product,
    body: Callable[[FoldInputs, Product], FoldOutputs] = fold,
) -> FoldOutputs:
    """Return ``body``'s outputs with every array an argument of one ``jax.jit``."""

    def run(arrays: dict[str, Any]) -> tuple[Any, ...]:
        outputs = body(replace(inputs, **arrays), product)
        return (
            outputs.occupancy,
            outputs.cash,
            outputs.held,
            outputs.value0,
            outputs.flags,
        )

    arrays = {name: getattr(inputs, name) for name in _ARRAYS}
    occupancy, cash, held, value0, flags = jax.jit(run)(arrays)
    return FoldOutputs(occupancy, cash, held, value0, flags)


def _assert_same_bits(got: Any, want: Any, what: str) -> None:  # noqa: ANN401
    """Hold ``got`` to the committed answer: to the bit, or in the current-JAX band.

    The answer is read from JSON and carries no dtype, so it is read as float64;
    what the fold returned keeps its own, which the helper holds exactly.
    """
    assert_agrees(np.asarray(got), np.asarray(want, dtype=np.float64), what)


def _assert_is_the_kernel_s(
    case: dict[str, Any],
    outputs: FoldOutputs,
    *,
    row: int = 0,
) -> None:
    """Hold every output of ``row`` to the case's answer, bit for bit."""
    kwargs = case["kwargs"]
    answer = case["answer"]
    horizon: int = case["row"]["horizon"]
    names: list[str] = kwargs["state_names"]
    paid = range(len(kwargs["payments"]))
    until = horizon + 1
    for i, state in enumerate(names):
        got = outputs.occupancy[state][row, :until]
        _assert_same_bits(got, answer[f"occ_{i}"], f"{case['name']} occ_{i}")
        for k in paid:
            got = outputs.held[k, state][row, :until]
            _assert_same_bits(
                got, answer[f"held_{i}_{k}"], f"{case['name']} held_{i}_{k}"
            )
    for k in paid:
        got = outputs.cash[k][row, :until]
        _assert_same_bits(got, answer[f"cf_{k}"], f"{case['name']} cf_{k}")
        got = outputs.value0[k][row]
        _assert_same_bits(got, answer[f"v0_{k}"], f"{case['name']} v0_{k}")


def _flags_of(outputs: FoldOutputs, check: str) -> np.ndarray:
    return np.asarray(outputs.flags)[:, CHECKS.index(check)]


@pytest.mark.parametrize("name", WITH_PAYLOAD)
def test_product_of_matches_the_kernel_s_kwargs(name: str) -> None:
    """The payload's rules give the kernel its order of edges and payments."""
    case = BY_NAME[name]
    kwargs = case["kwargs"]
    names = kwargs["state_names"]
    product = product_of(case["payload"])
    edges = [(names[a], names[b]) for a, b in kwargs["edges"]]

    assert product.name == case["payload"]["name"]
    assert list(product.states) == list(names)
    assert list(product.edges) == edges
    clocks = [
        -1 if s not in product.clocks else (product.clocks[s] or 0)
        for s in product.states
    ]
    assert clocks == kwargs["clock"]
    paid = []
    for name_, part in zip(kwargs["payment_names"], kwargs["payments"], strict=True):
        if part["kind"] == "sojourn":
            paid.append((name_, names[part["state"]], None, part["timing"]))
        else:
            paid.append(
                (name_, edges[part["edge"]][0], edges[part["edge"]], "end_of_period")
            )
    assert [(p.name, p.state, p.move, p.timing) for p in product.payments] == paid
    assert product.entries == tuple(
        entry["name"] for entry in case["payload"]["entries"]
    )
    assert product.period_years == 1.0 / 12.0
    assert set(product.kinds) == {src for src, _ in edges}


@pytest.mark.parametrize("name", [case["name"] for case in CASES])
@measured_for_bits
def test_the_fold_is_the_kernel_s_to_the_bit(name: str) -> None:
    case = BY_NAME[name]

    outputs = _jitted(_inputs(case), _product(case))

    _assert_is_the_kernel_s(case, outputs)
    assert not np.any(outputs.flags)


@pytest.mark.parametrize("name", [case["name"] for case in CASES])
def test_a_padded_row_folds_to_its_own_values(name: str) -> None:
    """A bucket's padding and a longer neighbour leave a row's own values alone."""
    case = BY_NAME[name]
    product = _product(case)
    horizon: int = case["row"]["horizon"]
    bucket = horizon + PADDED_BY
    own = _row_arrays(case, bucket)
    alone = _row_arrays(case, horizon)
    neighbour = _held_on(alone, bucket, case)

    outputs = _jitted(
        _inputs_of([own, neighbour], case, bucket),
        product,
    )

    _assert_is_the_kernel_s(case, outputs)
    assert not np.any(np.asarray(outputs.flags)[0])
    for field in (outputs.occupancy, outputs.cash, outputs.held):
        for values in field.values():
            _assert_same_bits(
                values[0, horizon + 1 :],
                np.zeros(PADDED_BY),
                f"{name} past the row's own periods",
            )


def _held_on(
    alone: dict[str, Any], bucket: int, case: dict[str, Any]
) -> dict[str, Any]:
    """Return a neighbour running all of ``bucket``: the row, its last value held."""
    kwargs = case["kwargs"]
    names = kwargs["state_names"]
    clocks = dict(zip(names, kwargs["clock"], strict=True))

    def widened(values: np.ndarray, width: int) -> np.ndarray:
        t = np.minimum(np.arange(bucket), values.shape[0] - 1)
        d = np.minimum(np.arange(width), values.shape[1] - 1)
        return values[np.ix_(t, d)]

    def held(values: np.ndarray) -> np.ndarray:
        return values[np.minimum(np.arange(bucket), values.shape[0] - 1)]

    def source(edge: tuple[str, str]) -> int:
        return _width(clocks[edge[0]], bucket)

    patterns = {}
    for p, values in alone["patterns"].items():
        paid = kwargs["payments"][p]
        if paid["kind"] == "sojourn":
            patterns[p] = widened(
                values, _width(kwargs["clock"][paid["state"]], bucket)
            )
        else:
            patterns[p] = held(values)
    return {
        "probabilities": {
            edge: widened(values, source(edge))
            for edge, values in alone["probabilities"].items()
        },
        "lane": {edge: held(values) for edge, values in alone["lane"].items()},
        "patterns": patterns,
        "lane_patterns": {p: held(v) for p, v in alone["lane_patterns"].items()},
        "discount": held(alone["discount"]),
        "seed": alone["seed"],
        "periods": bucket,
    }


def _reached(case: dict[str, Any], bucket: int) -> dict[str, np.ndarray]:
    """Return each state's reach, ``[bucket, cells]``, by the kernel's rule."""
    kwargs = case["kwargs"]
    reached = {}
    for state, clock, first in zip(
        kwargs["state_names"], kwargs["clock"], kwargs["first_periods"], strict=True
    ):
        mask = np.zeros((bucket, _width(clock, bucket)), dtype=bool)
        if first is not None:
            for t in range(first, bucket):
                top = t - first
                top = 0 if clock == NO_CLOCK else top
                if clock > FULL:
                    top = min(top, clock)
                mask[t, : top + 1] = True
        reached[state] = mask
    return reached


@pytest.mark.parametrize("name", [case["name"] for case in CASES])
def test_nan_at_an_unreached_cell_does_not_reach_a_value(name: str) -> None:
    """What no life can reach is never read, so a NaN there cannot leak."""
    case = BY_NAME[name]
    horizon: int = case["row"]["horizon"]
    row = _row_arrays(case, horizon)
    reached = _reached(case, horizon)
    names = case["kwargs"]["state_names"]
    given = _given(case)
    seeded = case["kwargs"]["clock"][names.index(given)] != NO_CLOCK
    row["probabilities"] = {
        edge: np.where(reached[edge[0]], values, np.nan)
        for edge, values in row["probabilities"].items()
    }
    for p, paid in enumerate(case["kwargs"]["payments"]):
        if paid["kind"] == "sojourn":
            state = names[paid["state"]]
            row["patterns"][p] = np.where(reached[state], row["patterns"][p], np.nan)
            continue
        src = names[case["kwargs"]["edges"][paid["edge"]][0]]
        read = reached[src].any(axis=1) | (seeded and src == given)
        row["patterns"][p] = np.where(read, row["patterns"][p], np.nan)

    outputs = _jitted(_inputs_of([row], case, horizon), _product(case))

    _assert_is_the_kernel_s(case, outputs)
    assert not np.any(outputs.flags)


@pytest.mark.parametrize("name", ["signed_zero_stay", "signed_zero_pattern"])
def test_signed_zero_cases_publish_what_the_kernel_does(name: str) -> None:
    """A stay of -1e-17 on no lives, and a -0.0 pattern, sign no zero published."""
    case = BY_NAME[name]

    outputs = _jitted(_inputs(case), _product(case))

    _assert_is_the_kernel_s(case, outputs)
    published = [
        *outputs.occupancy.values(),
        *outputs.cash.values(),
        *outputs.held.values(),
    ]
    held_positive = [
        np.asarray(values)[0][np.asarray(values)[0] == 0.0] for values in published
    ]
    assert not any(np.any(np.signbit(values)) for values in held_positive)


@pytest.mark.parametrize(
    ("name", "width"),
    [("ip_k24", 25), ("ip_short_k24_at_the_horizon", 25), ("ip_full", 37)],
)
def test_both_grids_and_a_short_policy(name: str, width: int) -> None:
    """A rung below the horizon, a rung at it, and no rung, on the kernel's bits."""
    case = BY_NAME[name]
    inputs = _inputs(case)

    assert inputs.probabilities["disabled", "off_claim"].shape == (
        1,
        case["row"]["horizon"],
        width,
    )
    _assert_is_the_kernel_s(case, _jitted(inputs, _product(case)))


def _band(got: Any, want: Any) -> tuple[float, float]:  # noqa: ANN401
    worst = float(np.max(np.abs(np.asarray(got) - np.asarray(want)), initial=0.0))
    scale = float(np.max(np.abs(np.asarray(want)), initial=0.0))
    return worst, scale


@pytest.mark.parametrize("name", [case["name"] for case in CASES])
def test_the_unguarded_body_agrees_in_the_band(name: str) -> None:
    """Free to fuse and to sum pairwise, and still within the band, and unsigned."""
    case = BY_NAME[name]
    answer = case["answer"]
    horizon: int = case["row"]["horizon"]
    names = case["kwargs"]["state_names"]
    outputs = _jitted(_inputs(case), _product(case), unguarded)

    fields = [
        (f"occ_{i}", outputs.occupancy[state][0]) for i, state in enumerate(names)
    ]
    for k in range(len(case["kwargs"]["payments"])):
        fields.append((f"cf_{k}", outputs.cash[k][0]))
        fields.append((f"v0_{k}", outputs.value0[k][0][None]))
        fields.extend(
            (f"held_{i}_{k}", outputs.held[k, state][0])
            for i, state in enumerate(names)
        )
    for field, values in fields:
        got = np.asarray(values)[: horizon + 1]
        want = np.asarray(answer[field], dtype=np.float64).reshape(got.shape)
        worst, scale = _band(got, want)
        assert worst <= BAND * max(scale, 1.0), (field, worst, scale)
        signed = (got == 0.0) & np.signbit(got) & ~np.signbit(want)
        assert not np.any(signed), (field, got)
    assert not np.any(outputs.flags)


def _two_rows(case: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    horizon: int = case["row"]["horizon"]
    return _row_arrays(case, horizon), _row_arrays(case, horizon)


def test_a_failed_check_is_flagged_for_its_row_only() -> None:
    """A probability above 1 in one row sets that row's flag, not its neighbour's."""
    case = BY_NAME["three_varying"]
    fine, broken = _two_rows(case)
    broken["probabilities"]["active", "dead"] = broken["probabilities"][
        "active", "dead"
    ].copy()
    broken["probabilities"]["active", "dead"][1, 0] = 1.5

    outputs = _jitted(
        _inputs_of([fine, broken], case, case["row"]["horizon"]), _product(case)
    )

    assert _flags_of(outputs, "probability").tolist() == [False, True]
    assert _flags_of(outputs, "exits").tolist() == [False, True]
    assert _flags_of(outputs, "pool").tolist() == [False, False]


def test_a_nan_rate_on_a_reached_cell_is_flagged() -> None:
    case = BY_NAME["three_varying"]
    fine, broken = _two_rows(case)
    broken["probabilities"]["active", "dead"] = broken["probabilities"][
        "active", "dead"
    ].copy()
    broken["probabilities"]["active", "dead"][2, 0] = float("nan")

    outputs = _jitted(
        _inputs_of([fine, broken], case, case["row"]["horizon"]), _product(case)
    )

    assert _flags_of(outputs, "probability").tolist() == [False, True]


def test_exits_summing_past_one_are_flagged_but_a_rounding_stay_is_not() -> None:
    case = BY_NAME["three_varying"]
    fine, broken = _two_rows(case)
    active_dead = broken["probabilities"]["active", "dead"].copy()
    active_disabled = broken["probabilities"]["active", "disabled"].copy()
    active_dead[3, 0] = 0.6
    active_disabled[3, 0] = 0.6
    broken["probabilities"] = {
        **broken["probabilities"],
        ("active", "dead"): active_dead,
        ("active", "disabled"): active_disabled,
    }
    # The kernel's own signed-zero case holds a stay of -1e-17 and passes.
    rounding = _jitted(
        _inputs(BY_NAME["signed_zero_stay"]),
        _product_of_kwargs(BY_NAME["signed_zero_stay"]),
    )

    outputs = _jitted(
        _inputs_of([fine, broken], case, case["row"]["horizon"]), _product(case)
    )

    assert _flags_of(outputs, "exits").tolist() == [False, True]
    assert _flags_of(outputs, "probability").tolist() == [False, False]
    assert not np.any(rounding.flags)


def _past_rung_of(case: dict[str, Any], cells: np.ndarray) -> FoldInputs:
    inputs = _inputs(case)
    tail = cell_plan(
        horizon=case["row"]["horizon"],
        ultimate_after=24,
        first=case["kwargs"]["first_periods"][1],
        past_the_rung=True,
    )
    return replace(
        inputs,
        past_plans={"disabled": tail},
        past_probabilities={
            ("disabled", "off_claim"): jnp.asarray(cells)[None, :],
        },
    )


def _fixture_tail(case: dict[str, Any]) -> np.ndarray:
    return np.asarray(case["row"]["past_edge_grid_3"], dtype=np.float64)


def _fails_the_pool_check(inputs: FoldInputs, case: dict[str, Any]) -> list[bool]:
    outputs = _jitted(inputs, _product(case))
    return _flags_of(outputs, "pool").tolist()


def test_the_pool_check_passes_the_rung_it_is_built_on() -> None:
    case = BY_NAME["ip_k24"]

    assert _fails_the_pool_check(_past_rung_of(case, _fixture_tail(case)), case) == [
        False
    ]


def test_a_rate_moved_off_the_rung_at_a_reached_cell_is_flagged() -> None:
    """The kernel refuses this; a pool check that never fires must not pass."""
    case = BY_NAME["ip_k24"]
    moved = _fixture_tail(case)
    moved[1] += 1e-9

    assert _fails_the_pool_check(_past_rung_of(case, moved), case) == [True]


def test_a_nan_past_the_rung_at_a_reached_cell_is_flagged() -> None:
    case = BY_NAME["ip_k24"]
    moved = _fixture_tail(case)
    moved[1] = float("nan")

    assert _fails_the_pool_check(_past_rung_of(case, moved), case) == [True]


def test_a_rate_past_the_rung_no_life_reaches_is_not_read() -> None:
    """Cell (K+1, K+1) comes first; no life reaches it, so NaN there is no matter."""
    case = BY_NAME["ip_k24"]
    moved = _fixture_tail(case)
    moved[0] = float("nan")

    assert _fails_the_pool_check(_past_rung_of(case, moved), case) == [False]


def test_a_rate_past_the_rung_beyond_a_row_s_own_periods_is_not_read() -> None:
    case = BY_NAME["ip_k24"]
    moved = _fixture_tail(case)
    moved[-2] += 1e-9  # (35, 34): the last cell reached at period 35
    inputs = _past_rung_of(case, moved)

    short = replace(inputs, periods=jnp.asarray([34]))

    assert _fails_the_pool_check(short, case) == [False]
    assert _fails_the_pool_check(inputs, case) == [True]


def test_the_pool_check_holds_the_lane_to_the_rung() -> None:
    """A seeded lane past the rung compares only where the count has passed it."""
    case = BY_NAME["ip_seeded_k24_d30_intensity"]
    inputs = _inputs(case)
    edge = ("disabled", "dead")
    lane = np.asarray(inputs.lane[edge][0])
    assert case["row"]["seed_d"] == 30  # past the rung of 24 from the first period

    held = replace(
        inputs,
        past_lane={edge: jnp.asarray(lane)[None, :]},
    )
    assert _fails_the_pool_check(held, case) == [False]

    moved_cells = lane.copy()
    moved_cells[3] += 1e-9
    moved = replace(inputs, past_lane={edge: jnp.asarray(moved_cells)[None, :]})
    assert _fails_the_pool_check(moved, case) == [True]


def test_the_pool_check_skips_a_lane_cell_below_the_rung() -> None:
    case = BY_NAME["ip_seeded_k24_d30_intensity"]
    inputs = _inputs(case)
    edge = ("disabled", "dead")
    lane = np.asarray(inputs.lane[edge][0]).copy()
    young = replace(inputs, seed=jnp.asarray([0]))
    lane[0] += 1e-9  # period 0 of a claim with no time in the state is below the rung

    assert _fails_the_pool_check(
        replace(young, past_lane={edge: jnp.asarray(lane)[None, :]}), case
    ) == [False]


def test_the_pool_check_holds_a_pattern_to_the_rung() -> None:
    case = BY_NAME["ip_k24"]
    inputs = _past_rung_of(case, _fixture_tail(case))
    tail_periods = inputs.past_plans["disabled"].period
    rung = np.asarray(inputs.patterns[0])[0, tail_periods, 24]

    held = replace(inputs, past_patterns={0: jnp.asarray(rung)[None, :]})
    assert _fails_the_pool_check(held, case) == [False]

    moved_cells = rung.copy()
    moved_cells[1] += 1e-9
    moved = replace(inputs, past_patterns={0: jnp.asarray(moved_cells)[None, :]})
    assert _fails_the_pool_check(moved, case) == [True]
