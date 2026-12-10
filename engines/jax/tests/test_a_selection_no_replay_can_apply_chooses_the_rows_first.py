# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A recorded filter on a table rate is refused with a move that works.

A file written before the export refused it (1.0.0 wrote such files) carries a
selection no replay can apply: a filter on a rate read from an assumption
table (#243, #266). This engine refuses it at the selection, and its move
was to export the artifact again -- which the export now refuses itself. The
move is to choose the rows before the model runs, on the model points.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import polars as pl

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter, artifact
from gaspatchio_jax.plan import ExecutionPlan

if TYPE_CHECKING:
    import pytest

_BOOK = pl.DataFrame(
    {"policy_id": [1, 2, 3], "age": [42, 40, 41], "sum_assured": [100.0, 200.0, 300.0]}
)
_RATES = pl.DataFrame({"age": [40, 41, 42], "qx": [0.01, 0.02, 0.03]})


def _written_before_the_refusal(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Return the executable file 1.0.0 wrote for a model filtering on a table rate."""
    rates = Table(
        name="rates_for_a_jax_replay_266",
        source=_RATES,
        dimensions={"age": "age"},
        value="qx",
    )
    af = ActuarialFrame(_BOOK)
    af = af.filter(rates.lookup(age=af.age) > 0.015)
    af.claim = af.sum_assured * 2.0
    monkeypatch.setattr(artifact, "selection_no_replay_can_make", lambda *_: None)
    document: dict[str, Any] = json.loads(
        GraphExporter(af).export(profile="executable")  # type: ignore[arg-type]
    )
    monkeypatch.undo()
    return document


def test_the_move_is_to_choose_the_rows_before_the_model_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = _written_before_the_refusal(monkeypatch)

    refusals = ExecutionPlan.stage_inspect(document).tree_refusals
    (selection,) = [one for one in refusals if one.where == "/selection"]

    assert "chooses rows on a rate read from the assumption table" in selection.what
    assert "choose the rows before the model runs" in selection.move
    assert "export the artifact again" not in selection.move
