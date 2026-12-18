# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A recorded filter whose condition reads an assumption table is refused when written.

A replay applies the recorded selection to the book itself, before it
projects, and the file carries a table only for the calculations that read
it: a filter on a looked-up rate cannot be applied by any replay (#243). The
executable export refuses to write such a file, and ``validate --deep``
refuses one written before it did, in the same words, naming the step, its
line and the table, with the move. The audit record still carries the step.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, MortalityTable
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter, artifact, validate_artifact

if TYPE_CHECKING:
    from collections.abc import Callable

_BOOK = pl.DataFrame(
    {"policy_id": [1, 2, 3], "age": [42, 40, 41], "sum_assured": [100.0, 200.0, 300.0]}
)
_RATES = pl.DataFrame({"age": [40, 41, 42], "qx": [0.01, 0.02, 0.03]})

_MOVE = (
    "Filter on the model-point columns the rate is looked up by -- af['age'] -- "
    "or keep the rows and mask the cash flows with when(...), or select the "
    "model points before the run."
)


def _table(name: str) -> Table:
    return Table(name=name, source=_RATES, dimensions={"age": "age"}, value="qx")


def _on_a_lookup(af: ActuarialFrame) -> ActuarialFrame:
    return af.filter(_table("rates_for_a_filter_243").lookup(age=af.age) > 0.015)


def _on_a_mortality_read(af: ActuarialFrame) -> ActuarialFrame:
    mortality = MortalityTable(
        table=_table("mortality_for_a_filter_243"),
        age_basis="age_last_birthday",
        structure="aggregate",
    )
    return af.filter(mortality.at(age=af.age) > 0.015)


def _document(
    select: Callable[[ActuarialFrame], ActuarialFrame], profile: str
) -> dict[str, Any]:
    af = select(ActuarialFrame(_BOOK))
    af.claim = af.sum_assured * 2.0
    return json.loads(GraphExporter(af).export(profile=profile))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("select", "table"),
    [
        (_on_a_lookup, "rates_for_a_filter_243"),
        (_on_a_mortality_read, "mortality_for_a_filter_243"),
    ],
)
def test_the_executable_export_refuses_a_filter_on_a_table_rate(
    select: Callable[[ActuarialFrame], ActuarialFrame], table: str
) -> None:
    with pytest.raises(ValueError, match="no replay can apply") as refused:
        _document(select, "executable")
    said = str(refused.value)
    assert said.startswith("selection:1 (")
    assert "test_a_filter_on_a_table_rate_is_refused_when_written.py:" in said
    assert f"chooses rows on a rate read from the assumption table {table!r}" in said
    assert said.endswith(_MOVE)


def test_the_audit_record_still_carries_the_step() -> None:
    step = _document(_on_a_lookup, "audit")["selection"][0]
    assert step["expr"]["left"]["name"] == "lookup"
    assert step["expr"]["left"]["attrs"]["table"] == "rates_for_a_filter_243"


def test_a_file_written_before_the_refusal_is_refused_by_validate_deep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The file 1.0.0 wrote validates as it did; deep validation now refuses it."""
    monkeypatch.setattr(artifact, "selection_no_replay_can_make", lambda *_: None)
    document = _document(_on_a_lookup, "executable")
    monkeypatch.undo()

    deep = validate_artifact(document, deep=True)
    refusals = [f for f in deep.findings if f.where == "/selection"]
    assert not deep.ok
    assert len(refusals) == 1
    assert "assumption table 'rates_for_a_filter_243'" in refusals[0].message
    assert refusals[0].message.endswith(_MOVE)
    assert not [
        f for f in validate_artifact(document).findings if f.where == "/selection"
    ]


def test_a_filter_on_the_book_s_own_columns_still_exports() -> None:
    document = _document(lambda af: af.filter(af.age >= 41), "executable")
    assert document["selection"][0]["reads"] == ["age"]
    assert validate_artifact(document, deep=True).ok


@pytest.mark.parametrize(
    ("where", "value"),
    [("step", 5), ("step", [5]), ("node", 5)],
    ids=["step-reads-a-number", "step-reads-a-number-id", "node-reads-a-number"],
)
def test_a_malformed_document_is_reported_by_deep_validation_not_raised(
    where: str, value: object
) -> None:
    """A core selection beside ``reads`` that is not a list of ids returns findings.

    The replay check walks a step's reads and a renamed column's reads back to
    the book; a document whose members are not the shapes section 7 states is
    reported by the schema layer, and deep validation answers instead of
    raising.
    """
    document = _document(lambda af: af.filter(af.age >= 41), "executable")
    if where == "step":
        document["selection"][0]["reads"] = value
    else:
        document["nodes"][0]["reads"] = value
    deep = validate_artifact(document, deep=True)
    assert not deep.ok


def test_the_move_names_the_columns_this_table_is_looked_up_by() -> None:
    """The move names the table's own keys, never a column the book may lack."""
    book = pl.DataFrame({"policy_id": [1, 2], "band": ["A", "B"], "sa": [1.0, 2.0]})
    rates = Table(
        name="rates_by_band_for_a_filter_266",
        source=pl.DataFrame({"band": ["A", "B"], "qx": [0.01, 0.02]}),
        dimensions={"band": "band"},
        value="qx",
    )
    af = ActuarialFrame(book)
    af = af.filter(rates.lookup(band=af["band"]) > 0.015)
    af.claim = af.sa * 2.0

    with pytest.raises(ValueError, match="no replay can apply") as refused:
        GraphExporter(af).export(profile="executable")  # type: ignore[arg-type]
    said = str(refused.value)
    assert "looked up by -- af['band'] -- or keep the rows" in said, said
    assert "age" not in said, said


def test_a_calculated_key_is_not_named_as_a_column() -> None:
    """A key the model calculated keeps its formula: no column is named for it."""
    af = ActuarialFrame(_BOOK)
    af = af.filter(
        _table("rates_by_a_calculated_age_266").lookup(age=af.age + 1) > 0.015
    )
    af.claim = af.sum_assured * 2.0

    with pytest.raises(ValueError, match="no replay can apply") as refused:
        GraphExporter(af).export(profile="executable")  # type: ignore[arg-type]
    said = str(refused.value)
    assert "the rate is looked up by, or keep the rows" in said, said
    assert "--" not in said.split("looked up by")[1], said


def test_a_key_the_frame_keeps_a_name_for_is_named_in_brackets() -> None:
    """``af.date`` reads the date accessor, so the move names ``af['date']``."""
    book = pl.DataFrame({"policy_id": [1, 2], "date": [40, 41], "sa": [1.0, 2.0]})
    rates = Table(
        name="rates_by_a_date_named_key_266",
        source=pl.DataFrame({"date": [40, 41], "qx": [0.01, 0.02]}),
        dimensions={"date": "date"},
        value="qx",
    )
    af = ActuarialFrame(book)
    af = af.filter(rates.lookup(date=af["date"]) > 0.015)
    af.claim = af.sa * 2.0

    with pytest.raises(ValueError, match="no replay can apply") as refused:
        GraphExporter(af).export(profile="executable")  # type: ignore[arg-type]
    assert "looked up by -- af['date'] -- or keep the rows" in str(refused.value)
