# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A mortality read over a NaN or fill base answers the same on both engines.

The read carries its base's miss policy where it is not raise (11.1.10), so
this engine, which reads only the record, answers a missing age the way the
base asked -- as Polars does -- instead of refusing it.
"""

from __future__ import annotations

from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from gaspatchio.mortality import MortalityTable

_BOOK = pl.DataFrame({"policy_id": [1, 2, 3], "age": [40, 99, 41]})


def _model(on_missing: Any, name: str) -> ActuarialFrame:  # noqa: ANN401 -- a policy
    mortality = MortalityTable(
        table=Table(
            name=name,
            source=pl.DataFrame({"age": [40, 41], "qx": [0.01, 0.02]}),
            dimensions={"age": "age"},
            value="qx",
            on_missing=on_missing,
        ),
        age_basis="age_last_birthday",
        structure="aggregate",
    )
    af = ActuarialFrame(_BOOK)
    af.q = mortality.at(age=af.age)
    af.claim = af.q * 1000.0
    return af


def _bits(values: list[float]) -> list[str]:
    return [float(value).hex() for value in values]


@pytest.mark.parametrize(
    ("on_missing", "name"),
    [("nan", "a_nan_base_on_both_engines"), (0.5, "a_fill_base_on_both_engines")],
    ids=["nan", "fill"],
)
def test_a_missing_age_is_answered_alike_on_both_engines(
    on_missing: Any,  # noqa: ANN401 -- a policy
    name: str,
) -> None:
    on_polars = _model(on_missing, name).collect()
    on_jax = _model(on_missing, name).collect(engine="jax")
    for column in ("q", "claim"):
        assert _bits(on_jax[column].to_list()) == _bits(on_polars[column].to_list())


def test_a_raise_base_refuses_the_missing_age_on_both_engines() -> None:
    with pytest.raises(Exception, match="99"):
        _model("raise", "a_raise_base_on_polars").collect()
    with pytest.raises(Exception, match=r"(?i)miss|99"):
        _model("raise", "a_raise_base_on_jax").collect(engine="jax")
