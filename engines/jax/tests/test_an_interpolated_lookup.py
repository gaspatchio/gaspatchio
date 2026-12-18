# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The JAX engine reads ``lookup.interpolated`` as Polars does (11.1.44).

Between pivots, on a pivot, past each end under each ``extrapolate``, per
policy and per period: the same numbers as the Polars rule. A miss names the
key the model wrote; a NaN key, and an infinite key under ``"linear"``, are
refused by 11.1.44.
"""

from __future__ import annotations

import math

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

F = [0.010, 0.015, 0.025, 0.040]
M = [0.012, 0.018, 0.030, 0.050]


def _inc(name: str, *, on_missing: str | float = "raise") -> Table:
    return Table(
        name=name,
        source=pl.DataFrame(
            {
                "age": [30, 35, 40, 45] * 2,
                "sex": ["F"] * 4 + ["M"] * 4,
                "rate": F + M,
            }
        ),
        dimensions={"age": "age", "sex": "sex"},
        value="rate",
        on_missing=on_missing,
    )


def _frame(
    table: Table, ages: list, sexes: list[str], extrapolate: str | None = None
) -> ActuarialFrame:
    af = ActuarialFrame(pl.DataFrame({"age": ages, "sex": sexes}))
    af.rate = table.lookup(
        age=af.age, sex=af["sex"], interpolate="age", extrapolate=extrapolate
    )
    return af


@pytest.mark.parametrize("extrapolate", [None, "flat", "linear"])
def test_jax_equals_polars_per_policy(extrapolate: str | None) -> None:
    table = _inc(f"jax_inc_{extrapolate}", on_missing="nan")
    ages = [28.0, 30.0, 32.5, 35.0, 42.0, 45.0, 47.0]
    af = _frame(table, ages, ["F", "M", "F", "M", "M", "F", "M"], extrapolate)
    polars = af.collect()["rate"].to_list()
    jax = af.collect(engine="jax")["rate"].to_list()
    for one, other in zip(polars, jax, strict=True):
        assert (math.isnan(one) and math.isnan(other)) or one == other


def test_jax_equals_polars_per_period() -> None:
    table = _inc("jax_inc_periods", on_missing="nan")
    ages = [[32 + m / 12 for m in range(12)], [40 + m / 4 for m in range(24)]]
    af = _frame(table, ages, ["F", "M"], "linear")
    polars = af.collect()["rate"].to_list()
    jax = af.collect(engine="jax")["rate"].to_list()
    assert jax == polars


def test_a_key_on_a_pivot_reads_its_value_exactly() -> None:
    af = _frame(_inc("jax_inc_pivots"), [30.0, 35.0, 40.0, 45.0], ["F"] * 4)
    assert af.collect(engine="jax")["rate"].to_list() == F


def test_a_miss_between_pivots_names_the_key_as_written() -> None:
    af = _frame(_inc("jax_inc_miss"), [32.5], ["X"])
    with pytest.raises(Exception, match=r"32\.5") as err:
        af.collect(engine="jax")
    assert "age=30" not in str(err.value)


def test_a_miss_past_the_end_names_the_key() -> None:
    af = _frame(_inc("jax_inc_past"), [47.0], ["M"])
    with pytest.raises(Exception, match=r"age=47"):
        af.collect(engine="jax")


def test_a_nan_key_is_refused_by_the_clause() -> None:
    af = _frame(_inc("jax_inc_nan", on_missing="nan"), [float("nan")], ["F"])
    with pytest.raises(Exception, match=r"11\.1\.44") as err:
        af.collect(engine="jax")
    assert "NaN" in str(err.value)


def test_an_infinite_key() -> None:
    inf = float("inf")
    nan_table = _inc("jax_inc_inf_nan", on_missing="nan")
    assert math.isnan(_frame(nan_table, [inf], ["F"]).collect(engine="jax")["rate"][0])
    flat = _frame(_inc("jax_inc_inf_flat"), [inf, -inf], ["F", "F"], "flat")
    assert flat.collect(engine="jax")["rate"].to_list() == [0.040, 0.010]
    with pytest.raises(Exception, match=r"age=inf"):
        _frame(_inc("jax_inc_inf_raise"), [inf], ["F"]).collect(engine="jax")
    with pytest.raises(Exception, match="infinite") as err:
        _frame(_inc("jax_inc_inf_linear"), [inf], ["F"], "linear").collect(engine="jax")
    assert 'extrapolate="flat"' in str(err.value)


def test_a_state_graph_rate_between_pivots_agrees_with_polars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Section 17's cells carry the read on JAX as on Polars, value for value."""
    import datetime

    from gaspatchio import _shape
    from gaspatchio.frame.lowering import artefacts
    from gaspatchio.multistate import StateGraph

    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001
    table = Table(
        name="jax_sg_recovery",
        source=pl.DataFrame({"dur": [0, 6, 12, 24], "r": [0.30, 0.20, 0.10, 0.05]}),
        dimensions={"dur": "dur"},
        value="r",
    )
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "q": [0.01, 0.02]})
    ).projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=18, frequency="monthly"
    )
    g = StateGraph("jax_sg_recovery", states=["sick", "active", "dead"])
    g.clock("sick")
    rate = table.lookup(dur=g.time_in("sick"), interpolate="dur", extrapolate="flat")
    g.probabilities_in_order("sick", [{"dead": af.q}, {"active": rate}])
    af.back = g.occupancy(af, state="active", given="sick", time_in=0)
    assert af.collect(engine="jax")["back"].to_list() == af.collect()["back"].to_list()
