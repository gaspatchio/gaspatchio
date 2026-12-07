# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The reference reader's floor and ceil keep the sign of a nought result.

The reader computed them with ``math.floor`` and ``math.ceil``, which answer
a Python integer, and an integer has no negative zero. So ``ceil(-0.5)`` read
as +0, and ``1 / ceil(-0.5)`` as +inf, where IEEE, Polars and the JAX engine
all give -0.0 and -inf. No engine number was wrong; only the reader was. Each
case is read through a division, the way a model would see the sign.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import polars as pl
import pytest

_CONFORMANCE = Path(__file__).resolve().parents[4] / "spec/graph-artifact/conformance"
sys.path.insert(0, str(_CONFORMANCE))
from reader.base import divide  # noqa: E402
from reader.elementary import UNARY_MATH  # noqa: E402

# (operation, operand): each answer is a nought, and the sign is the case.
_NOUGHTS = [
    ("ceil", -0.5),
    ("ceil", -1e-300),
    ("ceil", -0.0),
    ("floor", -0.0),
    ("floor", 0.25),
    ("ceil", 0.0),
]
# And answers that are not nought, which copying the sign must not disturb.
_WHOLE = [
    ("floor", -0.5),
    ("floor", 2.5),
    ("ceil", -1.5),
    ("ceil", 1e300),
    ("floor", -(2.0**60) - 0.5),
]


def _polars(operation: str, value: float) -> float:
    column = pl.col("x")
    step = column.floor() if operation == "floor" else column.ceil()
    return pl.DataFrame({"x": [value]}).select(step)["x"][0]


@pytest.mark.parametrize(("operation", "value"), _NOUGHTS)
def test_a_nought_answer_keeps_the_operand_sign(operation: str, value: float) -> None:
    read = UNARY_MATH[operation](value)
    want = _polars(operation, value)
    assert read == want == 0.0
    # 1 / x is how a model sees the sign: -inf after a negative nought, read
    # through the reader's own division as through the engine's.
    one = pl.DataFrame({"x": [value]}).select(
        1 / (pl.col("x").floor() if operation == "floor" else pl.col("x").ceil())
    )
    assert divide(1.0, read) == one.item()


@pytest.mark.parametrize(("operation", "value"), _WHOLE)
def test_a_whole_answer_is_unchanged(operation: str, value: float) -> None:
    read = UNARY_MATH[operation](value)
    assert read == _polars(operation, value)
    assert read == getattr(math, operation)(value)


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan])
@pytest.mark.parametrize("operation", ["floor", "ceil"])
def test_a_non_finite_operand_is_its_own_answer(operation: str, value: float) -> None:
    read = UNARY_MATH[operation](value)
    assert read is value or (math.isnan(read) and math.isnan(value))
