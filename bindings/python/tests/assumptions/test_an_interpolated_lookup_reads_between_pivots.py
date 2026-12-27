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


def _line(age: float, rates: list[float]) -> float:
    """Return 11.1.44's answer in its own order, carried on past the ends."""
    i = min(max(sum(1 for a in AGES if a <= age) - 1, 0), len(AGES) - 2)
    if age > AGES[-1]:
        i = len(AGES) - 2
    w = (age - AGES[i]) / (AGES[i + 1] - AGES[i])
    return rates[i] + w * (rates[i + 1] - rates[i])


def test_reads_between_pivots() -> None:
    assert _read(_inc(), [32.5, 42.0], ["F", "M"]) == [_line(32.5, F), _line(42.0, M)]


def test_a_key_on_a_pivot_reads_its_value_exactly() -> None:
    got = _read(_inc(), [30.0, 35.0, 40.0, 45.0], ["F", "F", "F", "F"])
    assert got == F
    got = _read(_inc(), [30.0, 45.0], ["M", "M"], extrapolate="linear")
    assert got == [M[0], M[-1]]


def test_past_the_ends() -> None:
    with pytest.raises(Exception, match=r"age=47\.0"):
        _read(_inc(), [47.0], ["M"])
    assert math.isnan(_read(_inc(), [47.0], ["M"], on_missing="nan")[0])
    assert _read(_inc(), [47.0], ["M"], on_missing=0.5) == [0.5]
    assert _read(_inc(), [47.0], ["M"], extrapolate="flat") == [0.050]
    got = _read(_inc(), [47.0, 28.0], ["M", "F"], extrapolate="linear")
    assert got == [_line(47.0, M), _line(28.0, F)]
    assert _read(_inc(), [28.0], ["F"], extrapolate="flat") == [0.010]


def _per_period(table: Table, **kwargs: object) -> pl.DataFrame:
    ages = [[32 + m / 12 for m in range(12)], [32 + m / 12 for m in range(24)]]
    af = ActuarialFrame(pl.DataFrame({"age": ages, "sex": ["F", "M"]}))
    af.rate = table.lookup(age=af.age, sex=af["sex"], interpolate="age", **kwargs)  # type: ignore[arg-type]
    return af.collect()


def test_a_per_period_key_interpolates_each_period() -> None:
    out = _per_period(_inc())
    for ages, sex, got in zip(out["age"], out["sex"], out["rate"], strict=True):
        rates = F if sex == "F" else M
        assert len(got) == len(ages)
        for age, value in zip(ages, got, strict=True):
            assert value == _line(age, rates)
    af = ActuarialFrame(
        pl.DataFrame({"age": [[32.5, None, 40.0]], "sex": ["F"]}),
    )
    af.rate = _inc(on_missing="nan").lookup(
        age=af.age, sex=af["sex"], interpolate="age"
    )
    got = af.collect()["rate"][0].to_list()
    assert got[0] == _line(32.5, F)
    assert got[1] is not None
    assert math.isnan(got[1])
    assert got[2] == 0.025


def test_key_and_pivot_kinds_mix() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [30, 40], "sex": ["F", "M"]}))
    af.rate = _inc().lookup(age=af.age, sex=af["sex"], interpolate="age")
    assert af.collect()["rate"].to_list() == [0.010, 0.030]
    whole = _inc("inc_whole", ages=[30, 35, 40, 45])
    assert _read(whole, [32.5], ["F"]) == [_line(32.5, F)]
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
    with pytest.raises(Exception, match=r"age=inf"):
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
    assert out["b"][2] == _line(37.5, M)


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


def test_flat_past_the_top_reads_the_stored_end_value() -> None:
    """A pair whose line at weight one is not the end value: 0.001 to 0.01."""
    table = Table(
        name="inc_flat_top",
        source=pl.DataFrame({"age": [40, 45], "rate": [0.001, 0.01]}),
        dimensions={"age": "age"},
        value="rate",
    )
    af = ActuarialFrame(pl.DataFrame({"age": [45.0, 47.0, math.inf]}))
    af.rate = table.lookup(age=af.age, interpolate="age", extrapolate="flat")
    assert af.collect()["rate"].to_list() == [0.01, 0.01, 0.01]


@pytest.mark.parametrize(("on_missing", "missed"), [("nan", math.nan), (0.5, 0.5)])
def test_a_null_key_is_a_miss_under_the_read_s_policy(
    on_missing: str | float, missed: float
) -> None:
    exact = _inc("inc_null_exact", on_missing=on_missing)
    between = _inc("inc_null_between", on_missing=on_missing)
    af = ActuarialFrame(pl.DataFrame({"age": [None, 32.5], "sex": ["F", "F"]}))
    af.exact = exact.lookup(age=af.age, sex=af["sex"])
    af.between = between.lookup(age=af.age, sex=af["sex"], interpolate="age")
    out = af.collect()
    for column in ("exact", "between"):
        got = out[column][0]
        assert got is not None
        assert math.isnan(got) if math.isnan(missed) else got == missed
    periods = ActuarialFrame(
        pl.DataFrame({"age": [[30.0, None], [40.0]], "sex": ["F", "F"]})
    )
    periods.rate = between.lookup(
        age=periods.age, sex=periods["sex"], interpolate="age"
    )
    first, second = periods.collect()["rate"].to_list()
    assert first[0] == 0.010
    assert first[1] is not None
    assert math.isnan(first[1]) if math.isnan(missed) else first[1] == missed
    assert second == [0.025]


def _with_a_blank(name: str, on_missing: str | float) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({"age": [30.0, 35.0, 40.0], "rate": [0.010, None, 0.025]}),
        dimensions={"age": "age"},
        value="rate",
        on_missing=on_missing,
    )


def test_a_key_on_a_pivot_beside_a_blank_cell_reads_its_stored_value() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [30.0, 40.0]}))
    af.rate = _with_a_blank("inc_blank_pivot", "raise").lookup(
        age=af.age, interpolate="age"
    )
    assert af.collect()["rate"].to_list() == [0.010, 0.025]


def test_a_blank_end_is_the_whole_read_s_miss() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [32.5]}))
    af.rate = _with_a_blank("inc_blank_fill", 0.5).lookup(age=af.age, interpolate="age")
    assert af.collect()["rate"].to_list() == [0.5]


def test_a_key_per_policy_beside_a_key_per_period() -> None:
    table = Table(
        name="inc_by_year",
        source=pl.DataFrame(
            {
                "age": [30, 35] * 2,
                "year": [1, 1, 2, 2],
                "rate": [0.010, 0.020, 0.015, 0.030],
            }
        ),
        dimensions={"age": "age", "year": "year"},
        value="rate",
    )
    af = ActuarialFrame(pl.DataFrame({"age": [32.5], "year": [[1, 2]]}))
    af.rate = table.lookup(age=af.age, year=af.year, interpolate="age")
    assert af.collect()["rate"].to_list() == [
        [0.010 + 0.5 * (0.020 - 0.010), 0.015 + 0.5 * (0.030 - 0.015)]
    ]


def test_a_bare_polars_key_is_read_per_policy_and_per_period() -> None:
    """The kernel sees a key's shape when it runs, so a bare key needs no frame."""
    per_policy = pl.DataFrame({"age": [32.5], "sex": ["F"]}).select(
        _inc("inc_bare").lookup(age=pl.col("age"), sex=pl.col("sex"), interpolate="age")
    )
    assert per_policy.to_series().to_list() == [_line(32.5, F)]
    per_period = pl.DataFrame({"age": [[30.0, 32.5]], "sex": ["F"]}).select(
        _inc("inc_bare_periods").lookup(
            age=pl.col("age"), sex=pl.col("sex"), interpolate="age"
        )
    )
    assert per_period.to_series().to_list() == [[0.010, _line(32.5, F)]]


@pytest.mark.parametrize("extrapolate", [None, "flat", "linear"])
def test_small_streamed_morsels_keep_each_policy_s_own_periods(
    extrapolate: str | None,
) -> None:
    """A streamed slice of a list key keeps the whole column's values.

    The kernel rebuilds the ends on each slice's own offsets, so small
    morsels over a jagged book must give every policy its own periods, the
    same as one in-memory collect and the clause's own arithmetic.
    """
    # Keys run from 28 to past the top pivot, 45; every 17th policy has no
    # list at all. The book is built from slices concatenated without a
    # rechunk, so the kernel is handed list offsets that do not start at 0.
    ages: list[list[float] | None] = [
        None if p % 17 == 0 else [28.0 + (p % 11) * 1.75 + m / 4 for m in range(p % 13)]
        for p in range(240)
    ]
    sexes = ["F" if p % 3 else "M" for p in range(240)]
    book = pl.DataFrame(
        {"age": ages, "sex": sexes},
        schema={"age": pl.List(pl.Float64), "sex": pl.String},
    )
    sliced = pl.concat(
        [book.slice(o, 9) for o in range(0, book.height, 9)], rechunk=False
    )
    assert sliced.n_chunks() > 1
    af = ActuarialFrame(sliced)
    af.rate = _inc(f"inc_morsels_{extrapolate}", on_missing="nan").lookup(
        age=af.age, sex=af["sex"], interpolate="age", extrapolate=extrapolate
    )
    with pl.Config(streaming_chunk_size=7):
        streamed = af.collect(engine="streaming")
    held = af.collect(engine="in-memory")
    assert all(
        (a is None and b is None) or _same(a, b)
        for a, b in zip(streamed["rate"], held["rate"], strict=True)
    )
    for row_ages, sex, got in zip(
        streamed["age"], streamed["sex"], streamed["rate"], strict=True
    ):
        if row_ages is None:
            assert got is None
            continue
        rates = F if sex == "F" else M
        assert len(got) == len(row_ages)
        for age, value in zip(row_ages, got, strict=True):
            if extrapolate is None and not 30.0 <= age <= 45.0:
                assert math.isnan(value)
            elif extrapolate == "flat" and not 30.0 <= age <= 45.0:
                assert value == (rates[0] if age < 30.0 else rates[-1])
            else:
                assert value == _line(age, rates)


def _same(left: pl.Series, right: pl.Series) -> bool:
    return all(
        (math.isnan(a) and math.isnan(b)) or a == b
        for a, b in zip(left, right, strict=True)
    )


@pytest.mark.parametrize(
    "key",
    [
        pl.Series("age", ["32.5"]),
        pl.Series("age", [True]),
        pl.Series("age", [["32.5"]]),
        pl.Series("age", [[True]]),
    ],
    ids=["text", "flag", "text-per-period", "flag-per-period"],
)
def test_a_bare_text_or_flag_key_is_refused_never_read_as_a_number(
    key: pl.Series,
) -> None:
    frame = pl.DataFrame({"age": key, "sex": ["F"]})
    with pytest.raises(pl.exceptions.ComputeError, match="not numbers"):
        frame.select(
            _inc(f"inc_bare_{key.dtype}").lookup(
                age=pl.col("age"), sex=pl.col("sex"), interpolate="age"
            )
        )


def test_a_key_past_the_top_of_whole_number_pivots_is_a_miss() -> None:
    """45.5 on ages 30 to 45: no row, so NaN under nan and named under raise."""
    assert math.isnan(_read(_inc("inc_top_nan", on_missing="nan"), [45.5], ["F"])[0])
    with pytest.raises(pl.exceptions.ComputeError, match=r"age=45\.5"):
        _read(_inc("inc_top_raise"), [45.5], ["F"])


def test_a_miss_per_period_names_each_age_as_written() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [[32.5, 33.0]], "sex": ["X"]}))
    af.rate = _inc("inc_miss_periods").lookup(
        age=af.age, sex=af["sex"], interpolate="age"
    )
    with pytest.raises(pl.exceptions.ComputeError) as raised:
        af.collect()
    assert '(age=32.5, sex="X") (age=33.0, sex="X"). ' in str(raised.value)


def test_a_bare_decimal_key_is_read_by_its_value() -> None:
    """A decimal is read as the number it is, as on a frame's column."""
    decimal = pl.Decimal(10, 2)
    per_policy = pl.DataFrame(
        {"age": pl.Series([32.5]).cast(decimal), "sex": ["F"]}
    ).select(
        _inc("inc_bare_decimal").lookup(
            age=pl.col("age"), sex=pl.col("sex"), interpolate="age"
        )
    )
    assert per_policy.to_series().to_list() == [_line(32.5, F)]
    per_period = pl.DataFrame(
        {"age": pl.Series([[30.0, 32.5]]).cast(pl.List(decimal)), "sex": ["F"]}
    ).select(
        _inc("inc_bare_decimal_periods").lookup(
            age=pl.col("age"), sex=pl.col("sex"), interpolate="age"
        )
    )
    assert per_period.to_series().to_list() == [[0.010, _line(32.5, F)]]
