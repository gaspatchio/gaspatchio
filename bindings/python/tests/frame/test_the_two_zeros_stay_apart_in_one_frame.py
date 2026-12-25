# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Two formulas that differ only in the sign of a zero keep their own answers.

Polars 2 merges repeated calculations, and reads an untyped ``0.0`` and
``-0.0`` as the same argument of a compiled function. A frame holding both
``x / 0.0`` and ``x / -0.0`` therefore gave both columns the infinities of
whichever came first, silently. Each formula alone was always right, so every
case here puts the pair in one frame and compares it with each on its own.
"""

from __future__ import annotations

import operator
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when

if TYPE_CHECKING:
    from collections.abc import Callable

_BOOK = pl.DataFrame({"x": [1.5, -1.5], "k": [[1.0, -2.0], [-3.0, 4.0]]})

_FORMULAS = {
    "div": operator.truediv,
    "floordiv": operator.floordiv,
    "when": lambda column, zero: when(column > 0).then(column).otherwise(zero),
    "clip": lambda column, zero: column.clip(zero, 9.0),
}


def _answers(formula: Callable, column: str, zeros: tuple[float, ...]) -> list[str]:
    """Return each zero's column as text, which shows the sign of a zero."""
    af = ActuarialFrame(_BOOK)
    for at, zero in enumerate(zeros):
        af[f"answer_{at}"] = formula(af[column], zero)
    collected = af.collect()
    return [str(collected[f"answer_{at}"].to_list()) for at in range(len(zeros))]


@pytest.mark.parametrize("zeros", [(0.0, -0.0), (-0.0, 0.0)])
@pytest.mark.parametrize("column", ["x", "k"])
@pytest.mark.parametrize("name", list(_FORMULAS))
def test_the_pair_answers_as_each_does_alone(
    name: str, column: str, zeros: tuple[float, float]
) -> None:
    """Sharing a frame changes neither answer, whichever zero comes first."""
    formula = _FORMULAS[name]
    alone = [_answers(formula, column, (zero,))[0] for zero in zeros]
    assert alone[0] != alone[1]
    assert _answers(formula, column, zeros) == alone
