# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An interpolated read in the audit record (11.1.44).

The export validates, the node is ``lookup.interpolated`` with its six
attributes, and the model's fingerprint moves when the read's meaning does --
``extrapolate`` -- and, as an exact read's does, when the table's name does.
"""

from __future__ import annotations

import json
from typing import Any

import polars as pl

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter, validate_artifact


def _model(
    name: str = "inc_record", extrapolate: str | None = "flat"
) -> ActuarialFrame:
    table = Table(
        name=name,
        source=pl.DataFrame({"age": [30, 35, 40], "rate": [0.010, 0.015, 0.025]}),
        dimensions={"age": "age"},
        value="rate",
    )
    frame = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2], "age": [32.5, 41.0]}))
    frame.incidence = table.lookup(
        age=frame.age, interpolate="age", extrapolate=extrapolate
    )
    return frame


def _artifact(frame: ActuarialFrame) -> dict[str, Any]:
    exported: dict[str, Any] = json.loads(
        GraphExporter(frame).export(profile="executable")
    )
    return exported


def _read(artifact: dict[str, Any]) -> dict[str, Any]:
    pending: list[object] = [node.get("expr") for node in artifact["nodes"]]
    while pending:
        part = pending.pop()
        if isinstance(part, list):
            pending.extend(part)
        elif isinstance(part, dict):
            if part.get("name") == "lookup.interpolated":
                return part
            pending.extend(part.values())
    msg = "no lookup.interpolated node in the artifact"
    raise AssertionError(msg)


def test_the_export_validates_and_records_the_read() -> None:
    artifact = _artifact(_model())
    assert validate_artifact(artifact, deep=True).ok
    attrs = _read(artifact)["attrs"]
    assert attrs["interpolate"] == "age"
    assert attrs["extrapolate"] == "flat"
    assert set(attrs) == {
        "table",
        "table_fingerprint",
        "on_missing",
        "fill_value",
        "interpolate",
        "extrapolate",
    }


def test_the_fingerprint_moves_with_extrapolate() -> None:
    flat = _model("inc_fp", "flat").graph.fingerprint()
    linear = _model("inc_fp", "linear").graph.fingerprint()
    assert flat != linear
    assert _model("inc_fp", "flat").graph.fingerprint() == flat


def test_the_fingerprint_moves_with_the_table_s_name_as_an_exact_read_does() -> None:
    # 12: the table's name is half the read's identity, as on lookup.
    assert (
        _model("inc_fp").graph.fingerprint()
        != _model("inc_fp_renamed").graph.fingerprint()
    )
