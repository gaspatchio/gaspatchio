# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A Struct the model reads and drops does not stop the export; one it keeps does.

The refusal for a raw Struct tells its author the way out: select its fields
as typed columns and keep the raw Struct off the exported frame. A model that
did exactly that was still refused when the Struct arrived through
``with_columns``, because the type was judged at each definition, before the
fold knew whether the definition survived to the frame the model hands back.
What the export judges is the frame the model hands back: a column on it
must have a type the record can name, and a definition no longer on it is
history, recorded as ``unknown`` like any other calculation whose type was
not resolved.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Literal

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, compile_rollforward
from gaspatchio._dtypes import UnmappedDtypeError
from gaspatchio.frame.graph import GraphExporter, validate_artifact

Profile = Literal["audit", "executable"]
PROFILES: tuple[Profile, ...] = ("audit", "executable")


def _with_a_struct() -> ActuarialFrame:
    """Build a Struct through ``with_columns`` and read one field of it."""
    af = ActuarialFrame(pl.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]}))
    af = af.with_columns(
        pl.struct(pl.col("a").alias("x"), pl.col("b").alias("y")).alias("pair")
    )
    af.x = af.pair.polars_native().struct.field("x")
    return af


def _node(artifact: str, node_id: str) -> dict[str, object]:
    found: dict[str, object] = next(
        n for n in json.loads(artifact)["nodes"] if n["id"] == node_id
    )
    return found


@pytest.mark.parametrize("profile", PROFILES)
def test_a_struct_read_into_fields_and_dropped_exports(profile: Profile) -> None:
    """The author did what the refusal asks, so the export goes through."""
    af = _with_a_struct().drop("pair")
    assert af.collect()["x"].to_list() == [1.0, 2.0]

    artifact = GraphExporter(af).export(profile=profile)

    assert validate_artifact(artifact, deep=True).ok
    assert _node(artifact, "pair@1")["dtype"] == "unknown"
    assert _node(artifact, "x@1")["dtype"] == "f64"


@pytest.mark.parametrize("profile", PROFILES)
def test_a_struct_overwritten_by_a_typed_column_exports(profile: Profile) -> None:
    """A Struct superseded under its own name is history, as a dropped one is."""
    af = _with_a_struct()
    af.pair = af.x * 2.0

    artifact = GraphExporter(af).export(profile=profile)

    assert validate_artifact(artifact, deep=True).ok
    assert _node(artifact, "pair@2")["dtype"] == "f64"


@pytest.mark.parametrize("profile", PROFILES)
def test_a_struct_left_on_the_frame_is_refused_by_name(profile: Profile) -> None:
    """A Struct the model hands back is still refused, naming it and the way out."""
    af = _with_a_struct()

    with pytest.raises(UnmappedDtypeError) as refused:
        GraphExporter(af).export(profile=profile)

    assert refused.value.column == "pair"
    assert "Keep the raw Struct off the exported frame" in str(refused.value)


def test_a_rollforward_struct_left_on_the_frame_is_refused_by_name() -> None:
    """The compiled rollforward's raw Struct is refused the same way when kept."""
    af = ActuarialFrame(pl.DataFrame({"fund_init": [100.0], "rate": [0.01]}))
    af = af.projection.set(
        start_date=date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    builder = af.projection.rollforward(states={"fund": af["fund_init"]})
    builder["fund"].grow(af["rate"], label="growth")
    compiled = compile_rollforward(builder)
    af.rf = compiled.plugin_expr()
    af.fund = af.rf.polars_native().struct.field("fund@eop")

    with pytest.raises(UnmappedDtypeError) as refused:
        GraphExporter(af).export(profile="audit")
    assert refused.value.column == "rf"

    artifact = GraphExporter(af.drop("rf")).export(profile="audit")
    assert validate_artifact(artifact, deep=True).ok


def test_the_graph_questions_still_answer_through_a_dropped_struct() -> None:
    """The dropped Struct stays in the lineage: the field still traces to it."""
    af = _with_a_struct().drop("pair")

    assert list(af.graph.precedents("x")) == ["pair@1"]
