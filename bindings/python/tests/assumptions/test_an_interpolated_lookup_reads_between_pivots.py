# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Polars reads an interpolated lookup between its pivots (11.1.44, GSP-294).

A key between two pivots reads the straight line between their values; a key
on a pivot reads its stored value exactly; past the ends the read misses under
its own ``on_missing`` unless ``extrapolate=`` says otherwise. A miss is said of
the key the model wrote, never of the pivot the exact read was handed.
"""

from __future__ import annotations

import math

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

AGES = [30, 35, 40, 45]
F = [0.010, 0.015, 0.025, 0.040]
M = [0.012, 0.018, 0.030, 0.050]


def _inc(
    name: str = "inc_between",
    *,
    on_missing: str | float = "raise",
    ages: list[int] | list[float] | None = None,
) -> Table:
    ages = AGES if ages is None else ages
    return Table(
        name=name,
        source=pl.DataFrame(
            {"age": list(ages) * 2, "sex": ["F"] * 4 + ["M"] * 4, "rate": F + M}
        ),
        dimensions={"age": "age", "sex": "sex"},
        value="rate",
        on_missing=on_missing,
    )


def _read(
    table: Table,
    ages: list[float],
    sexes: list[str],
    *,
    extrapolate: str | None = None,
    on_missing: str | float | None = None,
) -> list[float]:
    af = ActuarialFrame(pl.DataFrame({"age": ages, "sex": sexes}))
    af.rate = table.lookup(
        age=af.age,
        sex=af["sex"],
        interpolate="age",
        extrapolate=extrapolate,
        on_missing=on_missing,
    )
    return af.collect()["rate"].to_list()


def test_reads_between_pivots() -> None:
    got = _read(_inc(), [32.5, 42.0], ["F", "M"])
    assert abs(got[0] - 0.0125) < 1e-15
    assert abs(got[1] - (0.030 + 0.4 * 0.020)) < 1e-15


def test_a_key_on_a_pivot_reads_its_value_exactly() -> None:
    got = _read(_inc(), [30.0, 35.0, 40.0, 45.0], ["F", "F", "F", "F"])
    assert got == F
    got = _read(_inc(), [30.0, 45.0], ["M", "M"], extrapolate="linear")
    assert got == [M[0], M[-1]]


def test_past_the_ends() -> None:
    with pytest.raises(Exception, match=r"47") as err:
        _read(_inc(), [47.0], ["M"])
    assert "45" not in str(err.value).split("Missed keys")[1][:40]
    assert math.isnan(_read(_inc(), [47.0], ["M"], on_missing="nan")[0])
    assert _read(_inc(), [47.0], ["M"], on_missing=0.5) == [0.5]
    assert _read(_inc(), [47.0], ["M"], extrapolate="flat") == [0.050]
    got = _read(_inc(), [47.0, 28.0], ["M", "F"], extrapolate="linear")
    assert abs(got[0] - (0.050 + 0.4 * 0.020)) < 1e-15
    assert abs(got[1] - (0.010 - 0.4 * 0.005)) < 1e-15
    assert _read(_inc(), [28.0], ["F"], extrapolate="flat") == [0.010]


def _per_period(table: Table, **kwargs: object) -> pl.DataFrame:
    ages = [[32 + m / 12 for m in range(12)], [32 + m / 12 for m in range(24)]]
    af = ActuarialFrame(pl.DataFrame({"age": ages, "sex": ["F", "M"]}))
    af.rate = table.lookup(age=af.age, sex=af["sex"], interpolate="age", **kwargs)  # type: ignore[arg-type]
    return af.collect()


def _scalar(age: float, rates: list[float]) -> float:
    i = min(max(sum(1 for a in AGES if a <= age) - 1, 0), len(AGES) - 2)
    w = (age - AGES[i]) / (AGES[i + 1] - AGES[i])
    return rates[i] + w * (rates[i + 1] - rates[i])


def test_a_per_period_key_interpolates_each_period() -> None:
    out = _per_period(_inc())
    for ages, sex, got in zip(out["age"], out["sex"], out["rate"], strict=True):
        rates = F if sex == "F" else M
        assert len(got) == len(ages)
        for age, value in zip(ages, got, strict=True):
            assert abs(value - _scalar(age, rates)) < 1e-15
    af = ActuarialFrame(
        pl.DataFrame({"age": [[32.5, None, 40.0]], "sex": ["F"]}),
    )
    af.rate = _inc(on_missing="nan").lookup(
        age=af.age, sex=af["sex"], interpolate="age"
    )
    got = af.collect()["rate"][0].to_list()
    assert abs(got[0] - 0.0125) < 1e-15
    assert got[1] is None or math.isnan(got[1])
    assert got[2] == 0.025


def test_key_and_pivot_kinds_mix() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [30, 40], "sex": ["F", "M"]}))
    af.rate = _inc().lookup(age=af.age, sex=af["sex"], interpolate="age")
    assert af.collect()["rate"].to_list() == [0.010, 0.030]
    whole = _inc("inc_whole", ages=[30, 35, 40, 45])
    assert abs(_read(whole, [32.5], ["F"])[0] - 0.0125) < 1e-15
    nan_whole = _inc("inc_whole_nan", ages=[30, 35, 40, 45], on_missing="nan")
    assert math.isnan(_read(nan_whole, [47.5], ["F"])[0])
    with pytest.raises(Exception, match=r"47\.5"):
        _read(whole, [47.5], ["F"])


def test_a_nan_key_is_refused() -> None:
    with pytest.raises(Exception, match="NaN") as err:
        _read(_inc(on_missing="nan"), [float("nan")], ["F"])
    assert "age" in str(err.value)


def test_an_infinite_key() -> None:
    inf = float("inf")
    assert math.isnan(_read(_inc(on_missing="nan"), [inf], ["F"])[0])
    with pytest.raises(Exception, match="inf"):
        _read(_inc(), [inf], ["F"])
    assert _read(_inc(), [inf, -inf], ["F", "F"], extrapolate="flat") == [0.040, 0.010]
    for key in (inf, -inf):
        with pytest.raises(Exception, match="infinite") as err:
            _read(_inc(), [key], ["F"], extrapolate="linear")
        assert 'extrapolate="flat"' in str(err.value)


def test_a_miss_between_pivots_names_the_key_as_written() -> None:
    with pytest.raises(Exception, match=r"32\.5") as err:
        _read(_inc(), [32.5], ["X"])
    message = str(err.value)
    assert 'sex="X"' in message
    assert "30.0" not in message
    assert "35.0" not in message


def test_one_table_read_both_ways() -> None:
    inc = _inc()
    af = ActuarialFrame(
        pl.DataFrame({"age": [30.0, 35.0, 37.5], "sex": ["F", "F", "M"]})
    )
    af.b = inc.lookup(age=af.age, sex=af["sex"], interpolate="age")
    af.a = inc.lookup(age=af.age.clip(30.0, 35.0), sex=af["sex"])
    out = af.collect()
    assert out["a"][:2].to_list() == out["b"][:2].to_list()
    assert abs(out["b"][2] - (0.018 + 0.5 * 0.012)) < 1e-15


def test_streaming_and_in_memory_agree() -> None:
    ages = [[28.0 + m / 4 for m in range(80)], [31.0 + m / 3 for m in range(40)]]
    af = ActuarialFrame(pl.DataFrame({"age": ages, "sex": ["F", "M"]}))
    af.rate = _inc(on_missing="nan").lookup(
        age=af.age, sex=af["sex"], interpolate="age", extrapolate="linear"
    )
    assert af.collect(engine="streaming").equals(af.collect(engine="in-memory"))


def test_a_flag_key_on_the_exact_dimension_reads_as_its_number() -> None:
    table = Table(
        name="inc_by_smoker",
        source=pl.DataFrame(
            {
                "age": [30, 35] * 2,
                "smoker": [0, 0, 1, 1],
                "rate": [0.010, 0.020, 0.015, 0.030],
            }
        ),
        dimensions={"age": "age", "smoker": "smoker"},
        value="rate",
    )
    af = ActuarialFrame(pl.DataFrame({"age": [32.5, 32.5], "cigs": [0, 10]}))
    af.rate = table.lookup(age=af.age, smoker=af.cigs > 0, interpolate="age")
    got = af.collect()["rate"].to_list()
    assert abs(got[0] - 0.015) < 1e-15
    assert abs(got[1] - 0.0225) < 1e-15
