# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An interpolated lookup is its own record, and each misuse is refused by name.

``Table.lookup(..., interpolate="age")`` reads a rate between a table's pivots
on one numeric key (GSP-294, ruled 2026-12-10 "2 a)"). It is recorded as
``lookup.interpolated`` -- never as extra attributes on ``lookup`` -- so a
reader that predates it refuses the file instead of reading the table exactly.
"""

from __future__ import annotations

import polars as pl
import pytest

from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering.lookup import (
    interpolated_lookup_node,
    lookup_node,
    pivots_of,
)

AGES = [30, 35, 40, 45]
F = [0.010, 0.015, 0.025, 0.040]
M = [0.012, 0.018, 0.030, 0.050]


def _inc(name: str = "inc") -> Table:
    source = pl.DataFrame(
        {
            "age": [float(a) for a in AGES] * 2,
            "sex": ["F"] * 4 + ["M"] * 4,
            "rate": F + M,
        }
    )
    return Table(
        name=name,
        source=source,
        dimensions={"age": "age", "sex": "sex"},
        value="rate",
    )


def _keys() -> dict[str, object]:
    return {"age": pl.col("age"), "sex": pl.col("sex")}


def test_the_record_is_its_own_identifier_with_six_attributes() -> None:
    inc = _inc()
    exact = lookup_node(inc, _keys(), None)
    node = interpolated_lookup_node(
        inc, _keys(), None, interpolate="age", extrapolate="linear"
    )
    assert node.name == "lookup.interpolated"
    assert node.args == exact.args
    assert node.attrs == (
        *exact.attrs,
        ("interpolate", "age"),
        ("extrapolate", "linear"),
    )
    assert set(dict(node.attrs)) == {
        "table",
        "table_fingerprint",
        "on_missing",
        "fill_value",
        "interpolate",
        "extrapolate",
    }


def test_an_exact_read_is_recorded_as_before() -> None:
    inc = _inc()
    exact = lookup_node(inc, _keys(), None)
    assert exact.name == "lookup"
    assert len(exact.args) == 2
    assert tuple(key for key, _ in exact.attrs) == (
        "table",
        "table_fingerprint",
        "on_missing",
        "fill_value",
    )
    assert dict(exact.attrs)["on_missing"] == "raise"
    assert dict(exact.attrs)["fill_value"] is None


def test_extrapolate_absent_is_recorded_as_none() -> None:
    node = interpolated_lookup_node(
        _inc(), _keys(), None, interpolate="age", extrapolate=None
    )
    assert ("extrapolate", None) in node.attrs


def test_the_pivots_are_the_key_column_s_distinct_values() -> None:
    assert pivots_of(_inc(), "age").to_list() == [30.0, 35.0, 40.0, 45.0]


def test_a_key_that_is_not_a_dimension_is_refused() -> None:
    with pytest.raises(
        ValueError, match="is not a dimension of the table 'inc'"
    ) as err:
        _inc().lookup(age=pl.col("age"), sex=pl.col("sex"), interpolate="band")
    assert "age, sex" in str(err.value)


def test_a_text_key_is_refused() -> None:
    with pytest.raises(ValueError, match="holds text"):
        _inc().lookup(age=pl.col("age"), sex=pl.col("sex"), interpolate="sex")


def test_a_table_with_one_pivot_is_refused() -> None:
    one = Table(
        name="inc_one",
        source=pl.DataFrame(
            {"age": [30.0, 30.0], "sex": ["F", "M"], "rate": [0.01, 0.02]}
        ),
        dimensions={"age": "age", "sex": "sex"},
        value="rate",
    )
    with pytest.raises(ValueError, match="has one pivot"):
        one.lookup(age=pl.col("age"), sex=pl.col("sex"), interpolate="age")


def test_extrapolate_without_interpolate_is_refused() -> None:
    with pytest.raises(
        ValueError, match="extrapolate= says what an interpolated read does past"
    ):
        _inc().lookup(age=pl.col("age"), sex=pl.col("sex"), extrapolate="flat")


def test_an_unknown_extrapolate_is_refused() -> None:
    with pytest.raises(ValueError, match="'flat' or 'linear'"):
        _inc().lookup(
            age=pl.col("age"),
            sex=pl.col("sex"),
            interpolate="age",
            extrapolate="nearest",
        )


def test_more_than_one_key_is_refused() -> None:
    with pytest.raises(ValueError, match="one key"):
        _inc().lookup(
            age=pl.col("age"),
            sex=pl.col("sex"),
            interpolate=["age", "dur"],  # type: ignore[arg-type]
        )


def test_uneven_pivots_are_refused_naming_the_combination() -> None:
    uneven = Table(
        name="inc_uneven",
        source=pl.DataFrame(
            {
                "age": [30.0, 35.0, 40.0, 30.0, 40.0],
                "sex": ["F", "F", "F", "M", "M"],
                "rate": [0.01, 0.015, 0.025, 0.012, 0.03],
            }
        ),
        dimensions={"age": "age", "sex": "sex"},
        value="rate",
    )
    with pytest.raises(ValueError, match="the same pivots") as err:
        uneven.lookup(age=pl.col("age"), sex=pl.col("sex"), interpolate="age")
    assert "sex='M'" in str(err.value)
