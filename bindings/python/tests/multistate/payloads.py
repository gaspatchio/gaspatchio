# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Checking a compiled product against the format it is written in."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

import gaspatchio
from gaspatchio.frame.graph.validate import _state_graph_findings

_SCHEMA = (
    Path(gaspatchio.__file__).parent / "schemas" / "gaspatchio-graph-v0.schema.json"
)

# Stand-ins for the two members the frame decides, written where the product
# meets one: the axis a policy is carried over, and the columns the trees
# read at their roots.
STAND_IN_FRAME_MEMBERS: dict[str, Any] = {
    "time_axis": {
        "periods": None,
        "frequency": "monthly",
        "intensity_basis": "annual",
    },
    "basis": [],
}


def format_breaches(product: dict[str, Any]) -> list[str]:
    """Return what the schema and the validator refuse in ``product`` as a payload."""
    payload = {**product, **STAND_IN_FRAME_MEMBERS}
    schema = json.loads(_SCHEMA.read_text("utf-8"))
    validator = jsonschema.Draft202012Validator(
        {"$ref": "#/$defs/state_graph_payload", "$defs": schema["$defs"]}
    )
    refused = [error.message for error in validator.iter_errors(payload)]
    findings = _state_graph_findings(
        [{"id": "state_graph:test", "state_graph": payload}]
    )
    return refused + [finding.message for finding in findings]


def masked(document: Any) -> Any:  # noqa: ANN401 -- any JSON value
    """Return ``document`` with every ``table_fingerprint`` replaced by ``"masked"``."""
    if isinstance(document, list):
        return [masked(item) for item in document]
    if isinstance(document, dict):
        return {
            key: "masked" if key == "table_fingerprint" else masked(value)
            for key, value in document.items()
        }
    return document


def lookups(document: Any) -> list[dict[str, Any]]:  # noqa: ANN401 -- any JSON value
    """Return the ``attrs`` of every ``lookup`` call in ``document``, in order."""
    if isinstance(document, list):
        return [found for item in document for found in lookups(item)]
    if not isinstance(document, dict):
        return []
    found = [read for value in document.values() for read in lookups(value)]
    if document.get("op") == "call" and document.get("name") == "lookup":
        found.insert(0, document["attrs"])
    return found
