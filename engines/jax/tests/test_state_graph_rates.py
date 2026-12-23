# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's forces converted and its discount laid, as the core does both.

Every computation runs under ``jax.jit`` with its arrays as arguments, so XLA
compiles the arithmetic rather than folding it at compile time. A force's
conversion reads an exponential, which XLA and the system's C library round
differently now and then, so it is held to a band and a count; a discount reads
only a power and a division, and those are held to the bit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import jax
import jax.numpy as jnp
import numpy as np
import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio._semantic.ir import Col, Lit
from gaspatchio.curves import Curve
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.state_graph_fold import (
    STATE_GRAPH_PREFIX,
)
from gaspatchio.frame.lowering.state_graph_fold import (
    discount_factors as core_discount_factors,
)
from gaspatchio.frame.lowering.state_graph_spec import FoldDiscount
from gaspatchio_jax.state_graph_fold import (
    Product,
    as_probabilities,
    discount_factors,
    product_of,
)
from tests.agreement_band import assert_agrees

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from gaspatchio._semantic.ir import OpNode

FIXTURE = Path(__file__).parent / "fixtures" / "state_graph_kernel_cases.json"
CASES: list[dict[str, Any]] = json.loads(FIXTURE.read_text("utf-8"))["cases"]
INTENSITY_CASE = next(
    case for case in CASES if case["name"] == "ip_seeded_k24_d30_intensity"
)
BAND = 1e-12
A_MONTH = 1.0 / 12.0
ONES = f"{STATE_GRAPH_PREFIX}ones"
RISING = Curve.from_zero_rates(
    tenors=[1.0, 5.0, 10.0, 30.0], rates=[0.03, 0.035, 0.04, 0.042]
)
# Enough rates that a power rounded another way somewhere shows.
MANY_POLICIES = 200_000

type Edge = tuple[str, str]


def _ulps_apart(got: np.ndarray, want: np.ndarray) -> np.ndarray:
    """Return how many representable doubles lie between each pair of values."""
    return np.abs(got.view(np.int64) - want.view(np.int64))


def _bits(values: jax.Array | np.ndarray) -> list[int]:
    """Return each value's float64 bit pattern, so a sign of zero is a difference."""
    return np.asarray(values, dtype=np.float64).view(np.int64).tolist()


def _edge_of(case: dict[str, Any], e: int) -> Edge:
    kwargs = case["kwargs"]
    names: list[str] = kwargs["state_names"]
    src, dst = kwargs["edges"][e]
    return names[src], names[dst]


def _converted(forces: Mapping[Edge, jax.Array], product: Product) -> dict[Edge, Any]:
    """Return the conversion, compiled with the forces as arguments."""
    held = dict(forces)
    return jax.jit(lambda laid: as_probabilities(laid, product))(held)


def _group(case: dict[str, Any], field: str) -> dict[Edge, jax.Array]:
    """Return one input group's forces, by edge, as the fixture wrote them."""
    prefix = f"{field}_"
    return {
        _edge_of(case, int(key.removeprefix(prefix))): jnp.asarray(values)
        for key, values in case["forces"].items()
        if key.startswith(prefix)
    }


def test_a_product_of_forces_says_so_and_states_its_period() -> None:
    """Exits are read as forces by their source state, on a month's length."""
    payload = INTENSITY_CASE["payload"]
    product = product_of(payload)
    assert product.kinds == {"active": "intensity", "disabled": "intensity"}
    assert product.period_years == A_MONTH
    assert payload["time_axis"]["intensity_basis"] == "annual"


@pytest.mark.parametrize("field", ["edge_grid", "edge_seed"])
def test_a_force_converts_as_the_core_does(
    field: str, record_property: Callable[[str, object], None]
) -> None:
    """Each state's forces, on the income protection product, against the core's."""
    case = INTENSITY_CASE
    product = product_of(case["payload"])
    forces = _group(case, field)
    assert forces
    converted = _converted(forces, product)
    unequal = 0
    compared = 0
    for e, edge in enumerate(product.edges):
        key = f"{field}_{e}"
        if key not in case["forces"]:
            continue
        assert edge == _edge_of(case, e)
        got = np.asarray(converted[edge], dtype=np.float64)
        want = np.asarray(case["row"][key], dtype=np.float64)
        assert np.all(np.abs(got - want) <= BAND * np.abs(want)), edge
        ulps = _ulps_apart(got, want)
        assert ulps.max() <= 1, edge
        unequal += int(np.count_nonzero(ulps))
        compared += ulps.size
    record_property("bit_unequal", unequal)
    record_property("compared", compared)


def test_a_probability_passes_through_the_conversion_unchanged() -> None:
    """Only a state whose exits are forces is converted."""
    product = Product(
        name="two",
        states=("a", "b", "c"),
        clocks={},
        edges=(("a", "b"), ("b", "c")),
        kinds={"a": "probability", "b": "intensity"},
        payments=(),
        entries=(),
        period_years=A_MONTH,
    )
    force = jnp.asarray([0.02, 0.03])
    laid = jnp.asarray([0.1, 0.2])
    converted = _converted({("a", "b"): laid, ("b", "c"): force}, product)
    assert _bits(converted["a", "b"]) == _bits(laid)
    assert _bits(converted["b", "c"]) != _bits(force)


def test_a_zero_total_force_leaves_each_force_as_it_is() -> None:
    """Where the total force is 0 an exit is its own force: no 0/0, no NaN.

    A pair of forces that cancel exactly is sent on as it stands, for the
    core's range check to refuse by its edge.
    """
    product = Product(
        name="zero",
        states=("a", "b", "c"),
        clocks={},
        edges=(("a", "b"), ("a", "c")),
        kinds={"a": "intensity"},
        payments=(),
        entries=(),
        period_years=A_MONTH,
    )
    first = jnp.asarray([0.0, -0.0, 0.02, 0.01])
    second = jnp.asarray([0.0, -0.0, -0.02, 0.03])
    converted = _converted({("a", "b"): first, ("a", "c"): second}, product)

    # Three cells of total force 0, each force handed back bit for bit.
    assert _bits(converted["a", "b"][:3]) == _bits(first[:3])
    assert _bits(converted["a", "c"][:3]) == _bits(second[:3])
    # A cell beside them is converted, on its own total.
    total = 0.01 + 0.03
    share = (1.0 - np.exp(-A_MONTH * total)) / total
    assert float(converted["a", "b"][3]) == pytest.approx(share * 0.01, rel=BAND)
    assert float(converted["a", "c"][3]) == pytest.approx(share * 0.03, rel=BAND)


def _polars_factors(
    kind: Literal["rate", "curve"], tree: OpNode, frame: pl.DataFrame, years: float
) -> np.ndarray:
    """Return the core's own one-period factors for ``frame``'s policies."""
    laid = frame.lazy()
    expr = core_discount_factors(
        FoldDiscount(kind=kind, tree=tree),
        years=years,
        on_frame=LoweringContext(frame=laid),
    )
    return np.asarray(laid.select(v=expr).collect()["v"].to_list(), dtype=np.float64)


def _jax_factors(
    kind: Literal["none", "rate", "curve"],
    value: np.ndarray,
    years: float,
    bucket: int,
) -> np.ndarray:
    """Return the engine's one-period factors, compiled with ``value`` an argument."""
    array = jnp.asarray(value)
    run = jax.jit(
        lambda held: discount_factors(kind, held, period_years=years, bucket=bucket)
    )
    return np.asarray(run(array), dtype=np.float64)


# Monthly is the common case; an annual period is the exponent of -1.0, which
# a compiler free to rewrite a power would turn into a division.
@pytest.mark.parametrize("years", [A_MONTH, 0.25, 0.5, 1.0])
def test_a_number_discounts_as_polars_does(years: float) -> None:
    periods = 3
    rate = 0.04
    policies = 4
    frame = pl.DataFrame(
        {ONES: [[1.0] * periods for _ in range(policies)]},
        schema={ONES: pl.List(pl.Float64)},
    )
    want = _polars_factors("rate", Lit(rate), frame, years)
    got = _jax_factors("rate", np.full(policies, rate), years, periods)
    assert got.shape == (policies, periods)
    assert_agrees(got, want, "factors")


@pytest.mark.parametrize("years", [A_MONTH, 0.25, 0.5, 1.0])
def test_a_rate_per_policy_discounts_as_polars_does(years: float) -> None:
    periods = 2
    rates = np.random.default_rng(13).uniform(-0.05, 0.25, MANY_POLICIES)
    frame = pl.DataFrame(
        {
            ONES: [[1.0] * periods] * MANY_POLICIES,
            "rate": rates,
        },
        schema={ONES: pl.List(pl.Float64), "rate": pl.Float64},
    )
    want = _polars_factors("rate", Col("rate"), frame, years)
    got = _jax_factors("rate", rates, years, periods)
    assert got.shape == (MANY_POLICIES, periods)
    assert_agrees(got, want, "factors")


def test_a_curve_discounts_as_polars_does() -> None:
    """The curve read whole: a factor per boundary, the first read as 1."""
    periods = 360
    boundaries = [
        float(RISING.discount_factor((k + 1) / 12)) for k in range(periods - 1)
    ]
    # Whatever a curve says at the first boundary, the core reads 1 there.
    factors = [0.5, *boundaries, float(RISING.discount_factor(30.0))]
    other = [0.7, *(value * 0.9 for value in factors[1:])]
    frame = pl.DataFrame({"df": [factors, other]}, schema={"df": pl.List(pl.Float64)})
    want = _polars_factors("curve", Col("df"), frame, A_MONTH)
    got = _jax_factors("curve", np.asarray([factors, other]), A_MONTH, periods)
    assert got.shape == (2, periods)
    assert _bits(got) == _bits(want)
    assert np.prod(got[0]) == pytest.approx(RISING.discount_factor(30.0), rel=BAND)


def test_no_discount_is_one_every_period() -> None:
    got = _jax_factors("none", np.zeros(3), A_MONTH, 5)
    assert got.shape == (3, 5)
    assert np.all(got == 1.0)
