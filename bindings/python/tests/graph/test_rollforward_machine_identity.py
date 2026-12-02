# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The machine a file runs is the one its identity names (spec 12.1).

An artifact carries a compiled rollforward's state machine on the
compilation's own node, as its ``rollforward`` member, in every profile. The
compiled fingerprint is the section 12.3 recipe-grammar hash of that body
exactly as published, less its ``schedule`` member, so a reader holding the
file recomputes it. Before this, the identity was taken over engine renderings the
file does not hold: a floor edited to a billion, or a charge read as a growth,
resealed, kept every identity, passed ``validate --deep`` and replayed a
different number.

The model is the shipped single-state fund pattern: grow by 1%, charge 0.1%,
floor at nought. Its first period is ``100,000 x 1.01 x 0.999 = 100,899.0``;
the charge read as a growth would be 101,101.0 and the floor of a billion
1,000,000,000.0.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, compile_rollforward
from gaspatchio._identity import canonical_bytes
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.artifact import document_digest_of
from gaspatchio.frame.graph.execution import inspect_execution

_BOOK = pl.DataFrame(
    {
        "policy_id": ["VA-0001"],
        "av_init": [100_000.0],
        "fund_return": [[0.01] * 3],
        "me_charge": [[0.001] * 3],
    }
)


def _fund(af: ActuarialFrame) -> ActuarialFrame:
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    b = af.projection.rollforward(states={"av": af["av_init"]})
    (
        b["av"]
        .grow(af["fund_return"], label="fund_return")
        .charge(af["me_charge"], label="me_charge")
        .floor(value=0.0)
    )
    af.av = compile_rollforward(b).expr_for("av")
    return af


def _document(profile: str = "executable") -> dict[str, Any]:
    af = _fund(ActuarialFrame(_BOOK))
    assert af.collect()["av"][0][0] == pytest.approx(100_899.0, rel=1e-15)
    document: dict[str, Any] = json.loads(
        GraphExporter(af, data_columns=_BOOK.columns).export(profile=profile)
    )
    return document


def _the_node(document: dict[str, Any]) -> dict[str, Any]:
    (node,) = [n for n in document["nodes"] if n["id"].startswith("rollforward:")]
    return node


def _the_compilation(document: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    node = _the_node(document)
    return node["id"], node["rollforward"]


def _resealed(document: dict[str, Any]) -> dict[str, Any]:
    document.pop("document_digest", None)
    document["document_digest"] = document_digest_of(document)
    return document


def _errors(document: dict[str, Any]) -> list[str]:
    report = validate_artifact(document, deep=True)
    return [f.where for f in report.findings if f.severity == "error"]


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_the_identity_is_the_recipe_hash_of_the_published_body(profile: str) -> None:
    """A reader recomputes the compiled fingerprint from the file alone."""
    document = _document(profile)
    node_id, body = _the_compilation(document)
    without_schedule = {k: v for k, v in body.items() if k != "schedule"}
    taken = "sha256:" + hashlib.sha256(canonical_bytes(without_schedule)).hexdigest()
    assert node_id == "rollforward:" + taken[7:19]
    if profile == "executable":
        assert _the_node(document)["expr"]["attrs"]["fingerprint"] == taken
    assert validate_artifact(document, deep=True).ok
    assert _errors(document) == []


@pytest.mark.parametrize(
    "edit",
    ["floor of a billion", "charge read as a growth", "opening value re-pointed"],
)
def test_an_edited_machine_is_refused_by_validate_and_by_the_run(edit: str) -> None:
    """Every identity stays as it was, the body moves, and both readers refuse."""
    document = _document()
    node_id, body = _the_compilation(document)
    increments = body["increments"]
    if edit == "floor of a billion":
        increments[2]["settings"]["value"] = 1e9
    elif edit == "charge read as a growth":
        increments[1]["operation"] = "Grow"
    else:
        body["states"][0]["init"] = {"op": "col", "name": "fund_return"}
    document = _resealed(document)

    where = f"/nodes/{node_id}/rollforward"
    assert where in _errors(document)
    assert not validate_artifact(document, deep=True).ok

    # ``audit run`` reads through the execution inspection, which validates
    # deeply first and inspects nothing a failed reading leaves standing.
    inspection = inspect_execution(document)
    assert not inspection.validation.ok
    assert where in [f.where for f in inspection.validation.findings]


def test_a_summary_that_disagrees_with_the_body_is_refused() -> None:
    """The node's movement summary is held to the machine it restates."""
    document = _document()
    node_id, _ = _the_compilation(document)
    _the_node(document)["increments"][1]["operation"] = "Grow"
    document = _resealed(document)

    where = f"/nodes/{node_id}/rollforward/increments/1"
    assert where in _errors(document)
    assert not inspect_execution(document).validation.ok


def test_an_edited_machine_in_an_audit_file_is_refused_too() -> None:
    """The audit profile carries the machine, so nothing in it is read on trust."""
    document = _document(profile="audit")
    node_id, body = _the_compilation(document)
    body["increments"][2]["settings"]["value"] = 1e9
    document = _resealed(document)

    report = validate_artifact(document, deep=True)
    assert not report.ok
    assert f"/nodes/{node_id}/rollforward" in _errors(document)
    assert all("read as published" not in f.message for f in report.findings)


def test_an_unedited_copy_of_the_machine_passes_untouched() -> None:
    """Reordering nothing and resealing moves nothing: the check is not a seal check."""
    document = _resealed(copy.deepcopy(_document()))
    assert _errors(document) == []


# A schedule digest the model's machine does not run on, published nowhere in
# the file: what a body edited onto another axis would carry.
_ANOTHER_SCHEDULE = (
    "sha256:3b0e6f1d2a4c5b6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6"
)


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_machine_moved_onto_another_schedule_is_refused(profile: str) -> None:
    """The ``schedule`` member is outside the identity, so it is held to the node.

    The fingerprint leaves the schedule out by design (spec 12.1), so moving
    the member and resealing keeps every digest; only the node's own naming
    of its schedule -- the assumptions entry its ``reads_assumptions`` names,
    and in ``executable`` the call's ``schedule`` attribute -- says which
    schedule the machine runs on. A deep reading holds the member to it.
    """
    document = _document(profile)
    node_id, body = _the_compilation(document)
    stated = body["schedule"]
    (entry,) = [
        e
        for e in document["assumptions"]
        if e["kind"] == "schedule"
        and e["name"] in _the_node(document)["reads_assumptions"]
    ]
    assert entry["fingerprint"] == stated
    assert validate_artifact(document, deep=True).ok

    body["schedule"] = _ANOTHER_SCHEDULE
    document = _resealed(document)

    report = validate_artifact(document, deep=True)
    assert not report.ok
    where = f"/nodes/{node_id}/rollforward/schedule"
    (finding,) = [f for f in report.findings if f.where == where]
    assert finding.severity == "error"
    assert node_id in finding.message
    assert _ANOTHER_SCHEDULE in finding.message
    assert stated in finding.message
    assert entry["name"] in finding.message
    # ``audit run`` reads through the same refusal before it inspects.
    inspection = inspect_execution(document)
    assert not inspection.validation.ok
    assert where in [f.where for f in inspection.validation.findings]


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_machine_on_its_own_schedule_is_not_refused_by_the_schedule(
    profile: str,
) -> None:
    """Resealing an unedited file leaves the member agreeing with its node."""
    document = _resealed(_document(profile))
    node_id, _ = _the_compilation(document)
    report = validate_artifact(document, deep=True)
    assert report.ok
    assert f"/nodes/{node_id}/rollforward/schedule" not in _errors(document)


def test_an_audit_machine_whose_node_names_no_schedule_is_refused() -> None:
    """With no call to fall back on, the node's one schedule entry is the anchor.

    An ``audit`` file writes no call, so the schedule entry its
    ``reads_assumptions`` names is the only thing in the file that says which
    schedule the machine runs on. The producer always names one; a node
    naming none leaves the member held to nothing, so an edited member and an
    emptied list, resealed, would pass. The deep reading refuses the node.
    """
    document = _document("audit")
    node_id, body = _the_compilation(document)
    body["schedule"] = _ANOTHER_SCHEDULE
    _the_node(document)["reads_assumptions"] = []
    document = _resealed(document)

    report = validate_artifact(document, deep=True)
    assert not report.ok
    where = f"/nodes/{node_id}/rollforward/schedule"
    (finding,) = [f for f in report.findings if f.where == where]
    assert finding.severity == "error"
    assert node_id in finding.message
    assert "names no schedule entry" in finding.message
    assert "Export the model again" in finding.message


def test_an_executable_machine_is_held_to_its_call_when_its_node_names_no_entry() -> (
    None
):
    """Where the node carries its call, the call's schedule is the anchor."""
    document = _document("executable")
    node_id, body = _the_compilation(document)
    _the_node(document)["reads_assumptions"] = []
    where = f"/nodes/{node_id}/rollforward/schedule"
    assert where not in _errors(_resealed(copy.deepcopy(document)))

    body["schedule"] = _ANOTHER_SCHEDULE
    (finding,) = [
        f
        for f in validate_artifact(_resealed(document), deep=True).findings
        if f.where == where
    ]
    assert "its call's 'schedule' attribute states" in finding.message


def test_the_schedule_refusal_names_the_entry_and_its_digest() -> None:
    """The entry is named by its name and the digest it holds, in that order."""
    document = _document("audit")
    node_id, body = _the_compilation(document)
    stated = body["schedule"]
    (name,) = _the_node(document)["reads_assumptions"]
    body["schedule"] = _ANOTHER_SCHEDULE
    (finding,) = [
        f
        for f in validate_artifact(_resealed(document), deep=True).findings
        if f.where == f"/nodes/{node_id}/rollforward/schedule"
    ]
    assert f"its reads_assumptions names the entry {name!r} ({stated})" in (
        finding.message
    )
