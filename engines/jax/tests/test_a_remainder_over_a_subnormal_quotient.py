# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A remainder and a floored quotient whose quotient is below the least normal double.

11.1.25 states ``a // b`` as ``floor(a / b)`` and ``a % b`` as
``a - b * floor(a / b)``, every step in binary64. Where ``a`` and ``b`` have
opposite signs and ``|a / b|`` is below ``2**-1022``, binary64 holds the
quotient as a subnormal, so its floor is ``-1``: ``-0.5 % 1.7976931348623157e308``
is the divisor. XLA on the CPU flushes that quotient to zero, so the floor was
``0`` and the remainder the dividend. Only a quotient binary64 itself rounds
to zero -- below ``2**-1075``, the halfway tie included -- keeps the dividend.
Each answer here is held to the reference producer's (ruled 2026-11-30).
"""

from __future__ import annotations

import json
import math

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.engines import engine_named
from gaspatchio.engines.protocol import FrameSink
from gaspatchio.frame.graph import GraphExporter

_TIE = -(2.0**-52)  # over 2**1023, the quotient is exactly -2**-1075

_PAIRS = [
    (-0.5, 1.7976931348623157e308),  # a subnormal quotient: the floor is -1
    (-1.0, 5e307),
    (-1e-12, 1e308),  # deep in the subnormals, still -1
    (0.5, -1.7976931348623157e308),  # the signs the other way round
    (1.0, 5e307),  # positive: the floor is 0 either way
    (-1e-20, 1e308),  # binary64 rounds the quotient to -0: the dividend stays
    (_TIE, 2.0**1023),  # the tie rounds to even, which is -0
    (math.nextafter(_TIE, -math.inf), 2.0**1023),  # just past the tie: -1
    (-0.0, 5e307),
    (-7.0, 3.0),  # an ordinary remainder, unmoved
    (-1.0, 4e307),  # a normal quotient, unmoved
]


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "pid": pl.Series(range(len(_PAIRS)), dtype=pl.Int64),
            "a": [a for a, _ in _PAIRS],
            "b": [b for _, b in _PAIRS],
        }
    )


@pytest.mark.parametrize("operator", ["mod", "floordiv"])
def test_a_quotient_below_the_least_normal_double_is_floored_as_binary64_floors_it(
    operator: str,
) -> None:
    af = ActuarialFrame(_book())
    af.answer = af.a % af.b if operator == "mod" else af.a // af.b
    expected = af.collect()["answer"].to_list()
    document = json.loads(GraphExporter(af).export(profile="executable"))

    answered = engine_named("jax").run(document, _book(), FrameSink()).columns

    got = answered["answer"].to_list()
    assert [(value, math.copysign(1.0, value)) for value in got] == [
        (value, math.copysign(1.0, value)) for value in expected
    ]
