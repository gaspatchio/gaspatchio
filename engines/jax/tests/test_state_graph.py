# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Every value-bearing node of a state-graph reserve, against Polars.

The committed models in ``tests/models/state_graph`` are one income protection
product written two ways and a third on forces low enough to amplify a
last-place difference in ``exp``. Each is run through this engine at every
node and compared, node by node, with the core's own answers:

- ``ip-reserve``: annual forces with a pooled clock, held to the agreement rule
  of section 11.1.12, because a force converts through ``1 - exp`` and the two
  engines' ``exp`` differ in the last place. The ratchet is the worst line
  ``agreement.json`` records.
- ``ip-reserve-full``: monthly probabilities with a full clock, where nothing
  converts and nothing merges, held to the bit on the CPU.
- ``ip-low-force``: the same doors on forces below 0.01 a year in total.

**The reference is taken fresh, and the command is named.** From
``bindings/python`` through the **core** venv's ``gspio``::

    gspio run --every-node <model.py> <book.parquet> -o <file>

The artifacts come from ``tests/models/export.py``, the book with them.
"""

from __future__ import annotations

import json
import subprocess
from typing import TYPE_CHECKING, Any

import jax
import numpy as np
import polars as pl
import pytest
from polars.testing import assert_frame_equal

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.protocol import VALUE_BEARING, FrameSink, read_manifest
from tests.agreement_band import assert_agrees, banded, ratio_holds
from tests.conftest import PROJECT
from tests.helpers import measured_for_bits
from tests.models.export import STATE_GRAPHS

if TYPE_CHECKING:
    from pathlib import Path

    from gaspatchio.engines.protocol import EngineResult

MODELS = PROJECT / "tests/models/state_graph"
CORE = PROJECT.parents[1] / "bindings/python"
CORE_GSPIO = CORE / ".venv/bin/gspio"

# What each model's artifact carries, stated so that a model that quietly
# shrank fails here rather than passing on a smaller set.
NODES = {"ip-reserve": 31, "ip-reserve-full": 31, "ip-low-force": 26}

# The agreement rule's own band, section 11.1.12.
BAND = 1e-12


def _artifact(model: str) -> dict[str, Any]:
    """Return one committed executable artifact."""
    read: dict[str, Any] = json.loads(
        (MODELS / f"{model}.artifact.json").read_text(encoding="utf-8")
    )
    return read


def _book() -> pl.DataFrame:
    """Return the model points every model reads."""
    return pl.read_parquet(MODELS / "book.parquet")


def _value_bearing(artifact: dict[str, Any]) -> set[str]:
    """Return every node id an ``every-node`` result is required to carry."""
    return {
        str(node["id"])
        for node in artifact["nodes"]
        if node.get("kind") in VALUE_BEARING
    }


def _recorded(model: str) -> dict[str, Any]:
    """Return what ``agreement.json`` records as this model's worst line."""
    read: dict[str, dict[str, dict[str, Any]]] = json.loads(
        (PROJECT / "agreement.json").read_text(encoding="utf-8")
    )
    return read["models"][f"state-graph-{model}"]


@pytest.fixture(scope="module")
def references(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Return each model's fresh every-node Polars answers, by node id."""
    written = tmp_path_factory.mktemp("state_graph")
    for model, source in STATE_GRAPHS.items():
        out = written / f"{model}.parquet"
        finished = subprocess.run(  # noqa: S603 -- the core's own venv and our own models
            [
                str(CORE_GSPIO),
                "run",
                "--every-node",
                str(MODELS / source),
                str(MODELS / "book.parquet"),
                "-o",
                str(out),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=900,
            cwd=CORE,
        )
        assert finished.returncode == 0, finished.stdout + finished.stderr
        assert out.exists()
    return {model: written / f"{model}.parquet" for model in STATE_GRAPHS}


@pytest.fixture(scope="module")
def runs() -> dict[str, EngineResult]:
    """Return each model's every-node run on this engine, once for the module."""
    return {
        model: engine_named("jax").run(
            _artifact(model), _book(), FrameSink(), every_node=True
        )
        for model in STATE_GRAPHS
    }


def _agreement(
    model: str, references: dict[str, Path], runs: dict[str, EngineResult]
) -> Any:  # noqa: ANN401 -- the core's comparison report, used by attribute
    """Return the comparison of one model, its result and its reference."""
    return compare_results(
        _artifact(model),
        pl.read_parquet(references[model]),
        runs[model].columns,
        before_manifest=read_manifest(references[model]),
        after_manifest=runs[model].manifest,
    )


@pytest.mark.parametrize("model", ["ip-reserve", "ip-low-force"])
def test_every_node_agrees(
    model: str, references: dict[str, Path], runs: dict[str, EngineResult]
) -> None:
    """Every line within the rule's band, and no line worse than the record."""
    report = _agreement(model, references, runs)
    assert report.missing == ()
    assert report.same_inputs
    disagreeing = [one for one in report.lines if one.verdict != "agree"]
    assert report.verdict == "agree", disagreeing
    measured = [one for one in report.lines if one.max_ratio is not None]
    at = max(measured, key=lambda one: one.max_ratio or 0.0)
    worst = at.max_ratio or 0.0
    print(  # noqa: T201 -- the measurement is the point of this test
        f"{model}: {len(report.lines)} lines ({len(measured)} with a ratio), "
        f"scope {report.scope}, rows by {report.rows_matched_by}, worst ratio "
        f"{worst:.6e} at {at.node_id} (max_abs {at.max_abs:.6e}, scale {at.scale:.6e})"
    )
    assert worst < BAND
    recorded = _recorded(model)
    # Which line is worst is a last-place matter, so only the locked row pins it.
    assert banded() or at.node_id == recorded["node"], (at.node_id, recorded["node"])
    # Never above the record on the locked row; within the JAX band of it on
    # the current row (tests/agreement_band.py).
    assert ratio_holds(worst, recorded["ratio"]), (worst, recorded["ratio"])


def _float_bits(column: pl.Series) -> np.ndarray | None:
    """Return a column's float64 bit patterns in order, or None if it holds none."""
    flat = (
        column.explode(empty_as_null=False)
        if isinstance(column.dtype, pl.List)
        else column
    )
    if not flat.dtype.is_float():
        return None
    return flat.cast(pl.Float64).to_numpy().view(np.int64)


@pytest.mark.parametrize("model", ["ip-reserve-full"])
@measured_for_bits
def test_every_node_is_bit_equal_on_probability_edges(
    model: str, references: dict[str, Path], runs: dict[str, EngineResult]
) -> None:
    """With nothing to convert and nothing to merge, the fold is Polars' to the bit.

    To the bit on the locked row; within the JAX band on the current one.
    """
    if jax.default_backend() != "cpu":
        pytest.skip("the bit-for-bit claim is the CPU's")
    reference = pl.read_parquet(references[model])
    result = runs[model]
    columns = sorted(_value_bearing(_artifact(model)))
    if banded():
        for name in columns:
            assert_agrees(
                result.columns[name].to_list(), reference[name].to_list(), name
            )
        report = _agreement(model, references, runs)
        assert report.verdict == "agree"
        return
    assert_frame_equal(
        reference.select(columns),
        result.columns.select(columns),
        check_dtypes=False,
        check_exact=True,
    )
    # An exact frame comparison still takes -0.0 for +0.0; "to the bit" does not.
    for name in columns:
        wanted, got = _float_bits(reference[name]), _float_bits(result.columns[name])
        if wanted is not None and got is not None:
            assert np.array_equal(wanted, got), name
    report = _agreement(model, references, runs)
    assert report.verdict == "agree"
    measured = [one for one in report.lines if one.max_ratio is not None]
    worst = max((one.max_ratio or 0.0 for one in measured), default=0.0)
    print(  # noqa: T201 -- the measurement is the point of this test
        f"{model}: {len(report.lines)} lines, worst ratio {worst:.6e}"
    )
    assert worst == 0.0
    assert _recorded(model)["ratio"] == 0.0


@pytest.mark.parametrize("model", list(STATE_GRAPHS))
def test_the_computed_set_is_pinned(
    model: str, references: dict[str, Path], runs: dict[str, EngineResult]
) -> None:
    """The compared set is the artifact's value-bearing nodes, on both sides."""
    artifact = _artifact(model)
    manifest = read_manifest(references[model])
    expected_ids = _value_bearing(artifact)
    assert set(runs[model].manifest.columns) == expected_ids
    assert set(manifest.columns) == expected_ids
    assert len(expected_ids) == NODES[model]
    # The parent, which is a state machine and not a value, is never on either side.
    assert not [one for one in expected_ids if one.startswith("state_graph:")]
