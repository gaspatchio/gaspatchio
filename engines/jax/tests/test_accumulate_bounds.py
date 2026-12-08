# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A bounded recurrence runs on this engine and gives Polars' own doubles, exactly.

Section 11.1.43's floor and cap are comparisons, and a floor turns a last-place
difference in the value it reads into a jump to the floor. So nothing here is
held to the 1e-12 agreement band: every assertion is to the bit, on the locked
JAX and the current one alike. The bounds are lowered as a compare and a select,
never a maximum, which would leave the sign of a zero and a NaN to the backend;
one test reads the optimised program to hold that.
"""

from __future__ import annotations

import math
import random
import re
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame


def _bits(rows: list[Any]) -> list[Any]:
    return [[float(x).hex() for x in row] for row in rows]


def _book(seed: int) -> pl.DataFrame:
    rng = random.Random(seed)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 40) for _ in range(150)]
    return pl.DataFrame(
        {
            "m": [
                [rng.choice([0.0, 0.97, 1.0, 1.013, 1.25]) for _ in range(n)]
                for n in lengths
            ],
            "a": [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths],
            "f": [[rng.uniform(-10.0, 0.0) for _ in range(n)] for n in lengths],
            "c": [rng.uniform(20.0, 200.0) for _ in lengths],
            "i": [5.0] * len(lengths),
        }
    )


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "backward"])
@pytest.mark.parametrize("bounds", ["floor", "cap", "floor-and-cap"])
def test_a_bounded_run_is_polars_own_answer_to_the_bit(
    bounds: str, *, reverse: bool
) -> None:
    book = _book(20261207)

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        chosen = {
            "floor": {"floor": af.f},
            "cap": {"cap": af.c},
            "floor-and-cap": {"floor": af.f, "cap": af.c},
        }[bounds]
        af.s = af.a.projection.accumulate(
            initial=af.i, multiplier=af.m, addend=af.a, reverse=reverse, **chosen
        )
        return af

    on_polars = build().collect()["s"].to_list()
    on_jax = build().collect(engine="jax")["s"].to_list()
    assert [len(row) for row in on_jax] == [len(row) for row in on_polars]
    assert _bits(on_jax) == _bits(on_polars)


def test_a_zeroized_reserve_on_a_jagged_book_opens_at_each_policy_s_own_end() -> None:
    book = pl.DataFrame({"cf": [[5.0, 1.0, -4.0], [-3.0]], "v": [[0.5] * 3, [0.5]]})

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.reserve = af.cf.projection.accumulate(
            initial=0.0, multiplier=af.v, addend=af.cf, reverse=True, floor=0.0
        )
        return af

    assert build().collect(engine="jax")["reserve"].to_list() == [
        [5.5, 1.0, 0.0],
        [0.0],
    ]


def test_nan_and_negative_zero_are_compared_on_this_engine_too() -> None:
    book = pl.DataFrame(
        {
            "m": [[1.0], [1.0]],
            "a": [[-0.0], [-3.0]],
            "f": [[0.0], [math.nan]],
            "i": [-0.0, 0.0],
        }
    )
    af = ActuarialFrame(book)
    af.s = af.a.projection.accumulate(
        initial=af.i, multiplier=af.m, addend=af.a, floor=af.f
    )
    first, second = af.collect(engine="jax")["s"].to_list()
    assert first[0] == 0.0
    assert math.copysign(1.0, first[0]) == -1.0
    assert second == [-3.0]


def test_a_floor_above_its_cap_is_refused_by_its_check() -> None:
    af = ActuarialFrame(
        pl.DataFrame(
            {"m": [[1.0, 1.0]], "a": [[1.0, 1.0]], "f": [[0.0, 5.0]], "c": [4.0]}
        )
    )
    af.s = af.a.projection.accumulate(
        initial=0.0, multiplier=af.m, addend=af.a, floor=af.f, cap=af.c
    )
    with pytest.raises(Exception, match=r"accumulate_steps\.bounds"):
        af.collect(engine="jax")


def test_a_stepped_recurrence_with_no_per_period_operand_is_refused() -> None:
    """The disjunction a shape list cannot state: one operand per period at least."""
    from gaspatchio.engines.protocol import FrameSink
    from gaspatchio.engines.report import EngineRefusal
    from gaspatchio_jax.engine import JaxEngine
    from tests.conftest import invocation

    tree = {
        "op": "call",
        "name": "projection.accumulate_steps",
        "args": [
            {"op": "lit", "value": 0.0},
            {"op": "col", "name": "m"},
            {"op": "col", "name": "a"},
            {"op": "lit", "value": 0.0},
        ],
        "attrs": {"reverse": False, "steps": "multiply add floor"},
    }
    one = invocation(
        tree,
        {
            "m": {"dtype": "f64", "values": [1.0]},
            "a": {"dtype": "f64", "values": [1.0]},
        },
        "list[f64]",
    )
    with pytest.raises(EngineRefusal, match=r"no per-period operand"):
        JaxEngine().run(one.document, one.inputs, FrameSink())


def test_the_optimised_program_selects_the_bound_and_takes_no_maximum() -> None:
    """The bound is a compare and a select; a maximum would decide -0.0 and NaN."""
    import jax
    import jax.numpy as jnp
    from jax import lax

    from gaspatchio_jax.ieee import multiplied

    def floored(
        carry: jax.Array, cells: tuple[jax.Array, ...]
    ) -> tuple[jax.Array, jax.Array]:
        m, a, f = cells
        x = multiplied(carry, m) + a
        x = jnp.where(x < f, f, x)
        return x, x

    def run(initial: jax.Array, m: jax.Array, a: jax.Array, f: jax.Array) -> jax.Array:
        return lax.scan(floored, initial, (m, a, f))[1]

    shape = jnp.zeros((8, 4))
    text = jax.jit(run).lower(jnp.zeros(4), shape, shape, shape).compile().as_text()
    # Opcodes as HLO prints them, `name = type opcode(operands)`, so a name in
    # the program's metadata -- this test's own, for one -- is not one.
    assert re.search(r"\bselect\(", text)
    assert not re.search(r"\bmaximum\(", text)


_SHEET_ROWS = {
    "add-multiply": ("add", "multiply"),
    "add-divide-multiply": ("add", "divide", "multiply"),
    "multiply-add-divide": ("multiply", "add", "divide"),
    "divide-add": ("divide", "add"),
}


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "backward"])
@pytest.mark.parametrize("row", list(_SHEET_ROWS))
def test_a_sheet_row_in_its_own_order_is_polars_own_answer_to_the_bit(
    row: str, *, reverse: bool
) -> None:
    """Each step one IEEE operation in the named order, on both engines."""
    order = _SHEET_ROWS[row]
    rng = random.Random(20261208)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 60) for _ in range(120)]
    book = pl.DataFrame(
        {
            "m": [[rng.uniform(0.9, 1.1) for _ in range(n)] for n in lengths],
            "a": [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths],
            "d": [[1.0 + rng.uniform(0.0, 0.08) for _ in range(n)] for n in lengths],
            "i": [100.0] * len(lengths),
        }
    )
    operands = {"multiply": "multiplier", "add": "addend", "divide": "divisor"}
    columns = {"multiply": "m", "add": "a", "divide": "d"}

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        written = {operands[step]: af[columns[step]] for step in order}
        af.s = af.a.projection.accumulate(
            initial=af.i, order=order, reverse=reverse, floor=-1.0e9, **written
        )
        return af

    on_polars = build().collect()["s"].to_list()
    on_jax = build().collect(engine="jax")["s"].to_list()
    assert _bits(on_jax) == _bits(on_polars)


@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "backward"])
@pytest.mark.parametrize("row", list(_SHEET_ROWS))
def test_a_floor_that_binds_off_zero_is_polars_own_answer_to_the_bit(
    row: str, *, reverse: bool
) -> None:
    """A floor of 0 cannot show where it is held after a positive scaling.

    max(0, y) / d is max(0, y / d), so these floors sit between 40 and 120,
    where most periods meet them and the two placements disagree.
    """
    order = _SHEET_ROWS[row]
    rng = random.Random(20261209)  # noqa: S311 -- a reproducible book, not a secret
    lengths = [rng.randint(1, 60) for _ in range(120)]
    book = pl.DataFrame(
        {
            "m": [[rng.uniform(0.9, 1.1) for _ in range(n)] for n in lengths],
            "a": [[rng.uniform(-50.0, 50.0) for _ in range(n)] for n in lengths],
            "d": [[1.0 + rng.uniform(0.01, 0.08) for _ in range(n)] for n in lengths],
            "f": [[rng.uniform(40.0, 120.0) for _ in range(n)] for n in lengths],
            "i": [100.0] * len(lengths),
        }
    )
    operands = {"multiply": "multiplier", "add": "addend", "divide": "divisor"}
    columns = {"multiply": "m", "add": "a", "divide": "d"}

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        written = {operands[step]: af[columns[step]] for step in order}
        af.s = af.a.projection.accumulate(
            initial=af.i, order=order, reverse=reverse, floor=af.f, **written
        )
        return af

    on_polars = build().collect()["s"].to_list()
    on_jax = build().collect(engine="jax")["s"].to_list()
    assert _bits(on_jax) == _bits(on_polars)


# Held at 1 after the last step; held there before it, the row would read
# [0.5, 0.75] and [0.5, 1.75] instead.
_FLOOR_AFTER_THE_SCALING = {
    "multiply-add-divide": (
        ("multiply", "add", "divide"),
        3.0,
        {"m": [1.0, 1.0], "a": [-9.0, 1.0], "d": [2.0, 2.0]},
        [1.0, 1.0],
        [0.5, 0.75],
    ),
    "add-divide-multiply": (
        ("add", "divide", "multiply"),
        1.0,
        {"a": [-3.0, 3.0], "d": [1.0, 1.0], "m": [0.5, 0.5]},
        [1.0, 2.0],
        [0.5, 1.75],
    ),
}


@pytest.mark.parametrize("case", list(_FLOOR_AFTER_THE_SCALING))
def test_a_floor_is_held_after_the_last_step_on_this_engine_too(case: str) -> None:
    order, initial, columns, after, before = _FLOOR_AFTER_THE_SCALING[case]
    assert after != before
    operands = {"multiply": "multiplier", "add": "addend", "divide": "divisor"}
    names = {"multiply": "m", "add": "a", "divide": "d"}
    af = ActuarialFrame(pl.DataFrame({k: [v] for k, v in columns.items()}))
    written = {operands[step]: af[names[step]] for step in order}
    af.s = af.a.projection.accumulate(
        initial=initial, order=order, floor=1.0, **written
    )
    assert af.collect(engine="jax")["s"].to_list() == [after]


@pytest.mark.parametrize("edge", [2**63 - 1, -(2**63)], ids=["i64-max", "i64-min"])
@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_whole_number_column_bound_at_a_64_bit_edge_is_refused_as_polars_refuses(
    bound: str, edge: int
) -> None:
    """Both engines refuse it: no double names it, so neither answers a rounding."""
    book = pl.DataFrame(
        {"m": [[1.0]], "a": [[1.0]], "e": [edge]},
        schema={"m": pl.List(pl.Float64), "a": pl.List(pl.Float64), "e": pl.Int64},
    )

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.s = af.a.projection.accumulate(
            initial=0.0, multiplier=af.m, addend=af.a, **{bound: af.e}
        )
        return af

    with pytest.raises(Exception, match=r"2\*\*53"):
        build().collect()
    with pytest.raises(Exception, match=r"2\^53|2\*\*53"):
        build().collect(engine="jax")


@pytest.mark.parametrize("bound", ["floor", "cap"])
def test_a_whole_number_bound_at_2_53_is_polars_own_answer(bound: str) -> None:
    def build() -> ActuarialFrame:
        af = ActuarialFrame(pl.DataFrame({"m": [[1.0, 1.0]], "a": [[1.0, -2.0]]}))
        af.s = af.a.projection.accumulate(
            initial=1.0, multiplier=af.m, addend=af.a, **{bound: 2**53}
        )
        return af

    assert _bits(build().collect(engine="jax")["s"].to_list()) == _bits(
        build().collect()["s"].to_list()
    )


@pytest.mark.parametrize("edge", [2**63 - 1, -(2**63)], ids=["i64-max", "i64-min"])
def test_a_whole_number_divisor_column_at_a_64_bit_edge_is_refused_on_both(
    edge: int,
) -> None:
    book = pl.DataFrame(
        {"a": [[1.0]], "e": [edge]},
        schema={"a": pl.List(pl.Float64), "e": pl.Int64},
    )

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.s = af.a.projection.accumulate(
            initial=0.0, addend=af.a, divisor=af.e, order=("add", "divide")
        )
        return af

    with pytest.raises(Exception, match=r"2\*\*53"):
        build().collect()
    with pytest.raises(Exception, match=r"2\^53|2\*\*53"):
        build().collect(engine="jax")


def test_a_whole_number_divisor_at_2_53_is_polars_own_answer() -> None:
    def build() -> ActuarialFrame:
        af = ActuarialFrame(pl.DataFrame({"a": [[1.0, -2.0]]}))
        af.s = af.a.projection.accumulate(
            initial=1.0, addend=af.a, divisor=2**53, order=("add", "divide")
        )
        return af

    assert _bits(build().collect(engine="jax")["s"].to_list()) == _bits(
        build().collect()["s"].to_list()
    )


_SIX = ("initial", "multiplier", "addend", "divisor", "floor", "cap")


def _six(af: ActuarialFrame, operand: str, value: object) -> dict[str, object]:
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


@pytest.mark.parametrize("operand", _SIX)
@pytest.mark.parametrize("flag", [True, False])
def test_a_flag_operand_never_reaches_this_engine(operand: str, *, flag: bool) -> None:
    """Refused where it is written, so no record this engine reads carries it."""
    af = ActuarialFrame(pl.DataFrame({"m": [[1.0]], "a": [[1.0]], "d": [[2.0]]}))
    with pytest.raises(TypeError, match=r"a Boolean is a selection, not an amount"):
        af.a.projection.accumulate(**_six(af, operand, flag))


@pytest.mark.parametrize("operand", _SIX)
def test_the_number_a_flag_stood_for_is_polars_own_answer(operand: str) -> None:
    book = pl.DataFrame({"m": [[1.0, 0.5]], "a": [[1.0, 2.0]], "d": [[2.0, 4.0]]})
    value = 0.0 if operand == "floor" else 1.0

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        af.s = af.a.projection.accumulate(**_six(af, operand, value))
        return af

    assert _bits(build().collect(engine="jax")["s"].to_list()) == _bits(
        build().collect()["s"].to_list()
    )


@pytest.mark.parametrize("value", [2**53, -(2**53)], ids=["2**53", "-2**53"])
@pytest.mark.parametrize("operand", ["initial", "multiplier", "addend"])
@pytest.mark.parametrize("stepped", [False, True], ids=["plain", "stepped"])
def test_a_whole_number_operand_at_2_53_is_polars_own_answer(
    operand: str, value: int, *, stepped: bool
) -> None:
    book = pl.DataFrame({"m": [[1.0, 0.5]], "a": [[1.0, -2.0]], "d": [[2.0, 4.0]]})

    def build() -> ActuarialFrame:
        af = ActuarialFrame(book)
        call: dict[str, object] = {"initial": 1.0, "multiplier": af.m, "addend": af.a}
        if stepped:
            call |= {
                "divisor": af.d,
                "order": ("multiply", "add", "divide"),
                "floor": -1.0e30,
                "cap": 1.0e30,
            }
        call[operand] = value
        af.s = af.a.projection.accumulate(**call)
        return af

    assert _bits(build().collect(engine="jax")["s"].to_list()) == _bits(
        build().collect()["s"].to_list()
    )
