# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A sheet row's steps in the sheet's own order, with a divide, bit for bit.

Section 11.1.43: ``accumulate(..., order=, divisor=)`` applies multiply, add
and divide to the running value in the order named, each one IEEE operation
-- no fused multiply-add, no reciprocal -- then any floor and cap. The plain
order with no divisor and no bound records ``projection.accumulate`` as
before; any other records ``projection.accumulate_steps``.
"""

from __future__ import annotations

import math
import random

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call, Col, Lit
from gaspatchio.frame.graph.graph_builder import fold

_OPERAND = {"multiply": "multiplier", "add": "addend", "divide": "divisor"}
_COLUMN = {"multiply": "m", "add": "a", "divide": "d"}


def _loop(  # noqa: PLR0913 -- the sheet row, its order and where the floor sits
    initial: float,
    columns: dict[str, list[float]],
    order: tuple[str, ...],
    *,
    reverse: bool,
    floor: float | list[float] | None = None,
    floor_before_last_step: bool = False,
) -> list[float]:
    """Return the sheet's row, period by period, in the sheet's own order.

    ``floor_before_last_step`` is the wrong kernel: it holds the value at the
    floor before the last step instead of after it. A case proves it tells
    the two apart when this loop gives it another answer.
    """
    count = len(next(iter(columns.values())))
    periods = range(count - 1, -1, -1) if reverse else range(count)
    state, out = initial, [0.0] * count
    for t in periods:
        bound = floor[t] if isinstance(floor, list) else floor
        for k, step in enumerate(order):
            if floor_before_last_step and k == len(order) - 1 and bound is not None:
                state = max(state, bound)
            value = columns[_COLUMN[step]][t]
            if step == "multiply":
                state = state * value
            elif step == "add":
                state = state + value
            else:
                state = state / value
        if not floor_before_last_step and bound is not None and state < bound:
            state = bound
        out[t] = state
    return out


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "backward"])
@pytest.mark.parametrize(
    "order",
    [
        ("add", "multiply"),
        ("add", "divide", "multiply"),
        ("multiply", "add", "divide"),
        ("divide", "multiply", "add"),
        ("divide",),
    ],
    ids="-".join,
)
def test_each_sheet_row_matches_the_sheet_s_loop_to_the_bit(
    order: tuple[str, ...], *, reverse: bool
) -> None:
    rng = random.Random(20261208)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 60) for _ in range(150)]
    columns = {
        "m": [[rng.uniform(0.9, 1.1) for _ in range(n)] for n in lengths],
        "a": [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths],
        "d": [[1.0 + rng.uniform(0.0, 0.08) for _ in range(n)] for n in lengths],
    }
    af = ActuarialFrame({**columns, "i": [100.0] * len(lengths)})
    written = {_OPERAND[step]: af[_COLUMN[step]] for step in order}
    af.s = af.a.projection.accumulate(
        initial=af.i, order=order, reverse=reverse, **written
    )
    got = af.collect()["s"].to_list()
    for k, row in enumerate(got):
        policy = {name: values[k] for name, values in columns.items()}
        want = _loop(100.0, policy, order, reverse=reverse)
        assert [x.hex() for x in row] == [x.hex() for x in want], k


def test_the_profit_test_row_is_one_line() -> None:
    """MAX(0, (prev * m + a) / d): (3 - 9) / 2 = -3 floored to 0; then 0.5."""
    af = ActuarialFrame({"m": [[1.0, 1.0]], "a": [[-9.0, 1.0]], "d": [[2.0, 2.0]]})
    af.s = af.a.projection.accumulate(
        initial=3.0,
        multiplier=af.m,
        addend=af.a,
        divisor=af.d,
        order=("multiply", "add", "divide"),
        floor=0.0,
    )
    assert af.collect()["s"].to_list() == [[0.0, 0.5]]


# A floor of 0 cannot tell where the floor sits when the last step scales by a
# positive number: max(0, y) / d is max(0, y / d). A floor of 1 can.
_FLOOR_AFTER_THE_SCALING = {
    # (3 - 9) / 2 = -3, held at 1; (1 + 1) / 2 = 1. Floored before the divide:
    # max(1, -6) / 2 = 0.5, then max(1, 1.5) / 2 = 0.75.
    "multiply-add-divide": (
        ("multiply", "add", "divide"),
        3.0,
        {"m": [1.0, 1.0], "a": [-9.0, 1.0], "d": [2.0, 2.0]},
        [1.0, 1.0],
        [0.5, 0.75],
    ),
    # (1 - 3) / 1 * 0.5 = -1, held at 1; (1 + 3) / 1 * 0.5 = 2. Floored
    # before the multiply: max(1, -2) * 0.5 = 0.5, then max(1, 3.5) * 0.5 = 1.75.
    "add-divide-multiply": (
        ("add", "divide", "multiply"),
        1.0,
        {"a": [-3.0, 3.0], "d": [1.0, 1.0], "m": [0.5, 0.5]},
        [1.0, 2.0],
        [0.5, 1.75],
    ),
}


@pytest.mark.parametrize("case", list(_FLOOR_AFTER_THE_SCALING))
def test_a_floor_is_held_after_the_last_step_not_before_it(case: str) -> None:
    order, initial, columns, after, before = _FLOOR_AFTER_THE_SCALING[case]
    assert _loop(initial, columns, order, reverse=False, floor=1.0) == after
    assert (
        _loop(
            initial,
            columns,
            order,
            reverse=False,
            floor=1.0,
            floor_before_last_step=True,
        )
        == before
    )
    assert after != before  # the case tells the two kernels apart
    af = ActuarialFrame({name: [values] for name, values in columns.items()})
    written = {_OPERAND[step]: af[_COLUMN[step]] for step in order}
    af.s = af.a.projection.accumulate(
        initial=initial, order=order, floor=1.0, **written
    )
    assert af.collect()["s"].to_list() == [after]


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "backward"])
@pytest.mark.parametrize(
    "order",
    [("add", "multiply"), ("add", "divide", "multiply"), ("multiply", "add", "divide")],
    ids="-".join,
)
def test_a_floor_that_binds_off_zero_matches_the_sheet_s_loop_to_the_bit(
    order: tuple[str, ...], *, reverse: bool
) -> None:
    rng = random.Random(20261209)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 60) for _ in range(150)]
    columns = {
        "m": [[rng.uniform(0.9, 1.1) for _ in range(n)] for n in lengths],
        "a": [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths],
        "d": [[1.0 + rng.uniform(0.01, 0.08) for _ in range(n)] for n in lengths],
        "f": [[rng.uniform(40.0, 120.0) for _ in range(n)] for n in lengths],
    }
    af = ActuarialFrame({**columns, "i": [100.0] * len(lengths)})
    written = {_OPERAND[step]: af[_COLUMN[step]] for step in order}
    af.s = af.a.projection.accumulate(
        initial=af.i, order=order, reverse=reverse, floor=af.f, **written
    )
    got = af.collect()["s"].to_list()
    told_apart = 0
    for k, row in enumerate(got):
        policy = {name: values[k] for name, values in columns.items()}
        floor = policy.pop("f")
        want = _loop(100.0, policy, order, reverse=reverse, floor=floor)
        assert [x.hex() for x in row] == [x.hex() for x in want], k
        wrong = _loop(
            100.0,
            policy,
            order,
            reverse=reverse,
            floor=floor,
            floor_before_last_step=True,
        )
        told_apart += want != wrong
    assert told_apart > len(got) // 2, told_apart  # the book tells the kernels apart


def test_a_divide_is_a_division_and_nought_answers_as_ieee_does() -> None:
    af = ActuarialFrame({"a": [[1.0], [-1.0], [0.0]], "d": [[0.0], [0.0], [0.0]]})
    af.s = af.a.projection.accumulate(
        initial=0.0, addend=af.a, divisor=af.d, order=("add", "divide")
    )
    first, second, third = (row[0] for row in af.collect()["s"].to_list())
    assert first == float("inf")
    assert second == float("-inf")
    assert math.isnan(third)  # nought over nought


def test_the_plain_order_still_records_the_plain_recurrence() -> None:
    af = ActuarialFrame({"m": [[1.1]], "a": [[1.0]]})
    af.s = af.a.projection.accumulate(
        initial=1.0, multiplier=af.m, addend=af.a, order=("multiply", "add")
    )
    assert fold(af).op_trees["s@1"] == Call(
        "projection.accumulate", (Lit(1.0), Col("m"), Col("a")), (("reverse", False),)
    )


def test_another_order_records_its_steps_with_one_operand_each() -> None:
    af = ActuarialFrame({"m": [[1.1]], "a": [[1.0]], "d": [[1.04]]})
    af.s = af.a.projection.accumulate(
        initial=1.0,
        addend=af.a,
        divisor=af.d,
        multiplier=af.m,
        order=("add", "divide", "multiply"),
        floor=0.0,
    )
    assert fold(af).op_trees["s@1"] == Call(
        "projection.accumulate_steps",
        (Lit(1.0), Col("a"), Col("d"), Col("m"), Lit(0.0)),
        (("reverse", False), ("steps", "add divide multiply floor")),
    )


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"order": ("add", "multiply"), "addend": None}, r"names 'add' but no addend"),
        ({"divisor": 2.0}, r"divisor=\.\.\. but order=.* does not name 'divide'"),
        ({"order": ("add", "add")}, r"named at most once"),
        ({"order": ("add", "subtract")}, r"one of 'multiply', 'add' and 'divide'"),
        ({"order": ()}, r"at least one is named"),
        ({"order": "add"}, r"takes a tuple or list of operation names"),
    ],
)
def test_an_order_that_cannot_run_is_refused_by_name(
    kwargs: dict[str, object], words: str
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    call: dict[str, object] = {"initial": 0.0, "multiplier": af.m, "addend": af.a}
    call.update(kwargs)
    with pytest.raises((TypeError, ValueError), match=words):
        af.a.projection.accumulate(**call)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("values", "held"),
    [([True, False], "Boolean"), (["a", "b"], "String")],
    ids=["boolean", "text"],
)
def test_a_divisor_that_is_not_a_number_is_refused_naming_it(
    values: list[object], held: str
) -> None:
    af = ActuarialFrame({"a": [[1.0], [1.0]], "d": values})
    with pytest.raises(TypeError, match=rf"divisor.*{held}"):
        af.s = af.a.projection.accumulate(
            initial=0.0, addend=af.a, divisor=af.d, order=("add", "divide")
        )


def test_a_list_of_names_is_read_as_the_same_order_as_a_tuple() -> None:
    """``order`` takes any tuple or list of names; the record is the same."""
    frame = {"m": [[1.1, 0.9]], "a": [[1.0, 2.0]], "d": [[1.04, 1.02]]}
    trees = []
    for order in (("add", "divide", "multiply"), ["add", "divide", "multiply"]):
        af = ActuarialFrame(frame)
        af.s = af.a.projection.accumulate(
            initial=1.0, addend=af.a, divisor=af.d, multiplier=af.m, order=order
        )
        trees.append(fold(af).op_trees["s@1"])
    assert trees[0] == trees[1]


@pytest.mark.parametrize(
    ("order", "operands", "formula"),
    [
        (
            ("add", "divide", "multiply"),
            {"addend": "a", "divisor": "flag", "multiplier": "m"},
            "state[t] = (state[t-1] + addend[t]) / divisor[t] * multiplier[t]",
        ),
        (
            ("multiply", "add", "divide"),
            {"multiplier": "m", "addend": "flag", "divisor": "d"},
            "state[t] = (state[t-1] * multiplier[t] + addend[t]) / divisor[t]",
        ),
        (
            ("add", "multiply"),
            {"addend": "a", "multiplier": "flag"},
            (
                "state[t] = (state[t-1] + addend[t]) * multiplier[t], then held "
                "at or above floor[t]"
            ),
        ),
    ],
)
def test_the_type_refusal_states_the_order_the_call_gave(
    order: tuple[str, ...], operands: dict[str, str], formula: str
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]], "flag": [[True]]})
    written = {name: af[column] for name, column in operands.items()}
    bound = {"floor": 0.0} if order == ("add", "multiply") else {}
    with pytest.raises(TypeError) as refused:
        af.s = af.a.projection.accumulate(initial=0.0, order=order, **bound, **written)
    assert f"accumulate() runs {formula} over numbers" in str(refused.value)


def test_the_plain_recurrence_s_refusal_keeps_its_formula() -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[True]]})
    with pytest.raises(
        TypeError, match=r"state\[t-1\] \* multiplier\[t\] \+ addend\[t\]"
    ):
        af.s = af.a.projection.accumulate(initial=0.0, multiplier=af.m, addend=af.a)


@pytest.mark.parametrize("edge", [2**63 - 1, -(2**63)], ids=["i64-max", "i64-min"])
def test_a_whole_number_divisor_no_double_names_is_refused_where_it_is_written(
    edge: int,
) -> None:
    af = ActuarialFrame({"a": [[1.0]]})
    with pytest.raises(ValueError, match=r"divisor=.*outside \[-2\*\*53, 2\*\*53\]"):
        af.a.projection.accumulate(
            initial=0.0, addend=af.a, divisor=edge, order=("add", "divide")
        )


@pytest.mark.parametrize("edge", [2**63 - 1, -(2**63)], ids=["i64-max", "i64-min"])
def test_a_whole_number_divisor_column_past_2_53_is_refused_when_the_plan_runs(
    edge: int,
) -> None:
    af = ActuarialFrame(
        pl.DataFrame(
            {"a": [[1.0]], "e": [edge]},
            schema={"a": pl.List(pl.Float64), "e": pl.Int64},
        )
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, addend=af.a, divisor=af.e, order=("add", "divide")
    )
    with pytest.raises(Exception, match=r"outside \[-2\*\*53, 2\*\*53\]"):
        af.collect()


@pytest.mark.parametrize("operand", ["multiplier", "addend", "divisor", "floor", "cap"])
@pytest.mark.parametrize("flag", [True, False])
def test_a_flag_written_as_an_operand_is_refused_not_read_as_a_number(
    operand: str, *, flag: bool
) -> None:
    """``divisor=False`` was read as a divisor of nought; every operand refuses it."""
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]]})
    call: dict[str, object] = {
        "initial": 1.0,
        "multiplier": af.m,
        "addend": af.a,
        "divisor": af.d,
        "order": ("multiply", "add", "divide"),
    }
    call[operand] = flag
    with pytest.raises(TypeError, match=rf"accumulate\({operand}={flag}\): a Boolean"):
        af.a.projection.accumulate(**call)  # type: ignore[arg-type]


def test_an_order_with_no_bound_records_its_steps_alone() -> None:
    """The grammar takes arithmetic with no bound: ``add divide multiply``."""
    af = ActuarialFrame({"m": [[1.1]], "a": [[1.0]], "d": [[1.04]]})
    af.s = af.a.projection.accumulate(
        initial=1.0,
        addend=af.a,
        divisor=af.d,
        multiplier=af.m,
        order=("add", "divide", "multiply"),
    )
    tree = fold(af).op_trees["s@1"]
    assert dict(tree.attrs)["steps"] == "add divide multiply"


_ALL_SIX = ("initial", "multiplier", "addend", "divisor", "floor", "cap")


def _a_call(af: ActuarialFrame, operand: str, value: object) -> dict[str, object]:
    """Return a call that takes all six operands, with one replaced."""
    call: dict[str, object] = {
        "initial": 1.0,
        "multiplier": af.m,
        "addend": af.a,
        "divisor": af.d,
        "order": ("multiply", "add", "divide"),
        "floor": -1.0e9,
        "cap": 1.0e9,
    }
    call[operand] = value
    return call


@pytest.mark.parametrize("operand", _ALL_SIX)
@pytest.mark.parametrize("flag", [True, False])
def test_a_flag_in_any_of_the_six_operands_is_refused_at_the_call(
    operand: str, *, flag: bool
) -> None:
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]]})
    with pytest.raises(TypeError, match=rf"accumulate\({operand}={flag}\): a Boolean"):
        af.a.projection.accumulate(**_a_call(af, operand, flag))  # type: ignore[arg-type]


@pytest.mark.parametrize("flag", [True, False])
@pytest.mark.parametrize("operand", ["initial", "multiplier", "addend"])
def test_the_plain_recurrence_refuses_a_flag_too(operand: str, *, flag: bool) -> None:
    """1.0.0 read ``multiplier=True`` as 1.0; from 1.1.0 it is refused."""
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]]})
    call: dict[str, object] = {"initial": 1.0, "multiplier": af.m, "addend": af.a}
    call[operand] = flag
    with pytest.raises(TypeError, match=r"a Boolean is a selection, not an amount"):
        af.a.projection.accumulate(**call)  # type: ignore[arg-type]


@pytest.mark.parametrize("operand", _ALL_SIX)
def test_the_number_a_flag_stood_for_runs(operand: str) -> None:
    """Writing 1.0 where True was meant is the fix, and the call runs."""
    af = ActuarialFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]]})
    value = 0.0 if operand == "floor" else 1.0
    af.s = af.a.projection.accumulate(**_a_call(af, operand, value))  # type: ignore[arg-type]
    assert len(af.collect()["s"].to_list()[0]) == 1
