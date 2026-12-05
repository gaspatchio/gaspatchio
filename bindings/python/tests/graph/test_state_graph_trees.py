# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's clocked trees, read the way section 17 says they are read.

A rate out of a clocked state, and the pattern of a payment made while in
one, are evaluated on that state's months-in-state grid. Two leaves exist
only there, and only operations that act on one value mean the same thing on
a grid as on a list. Both rules are static, so ``gspio audit validate`` reads them
off the document: no data can satisfy either by coincidence.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from gaspatchio.frame.graph.validate import validate_artifact

if TYPE_CHECKING:
    from collections.abc import Callable

_EXAMPLE = Path(__file__).parent / "goldens" / "state_graph_example.json"
# The product's id is its fingerprint's first twelve digits: read off the file.
_PRODUCT = next(
    node["id"]
    for node in json.loads(_EXAMPLE.read_text("utf-8"))["nodes"]
    if node["kind"] == "state_graph"
)
_RESERVE = "disability_reserve@1"
_TIME_IN_DISABLED = {"op": "time_in", "state": "disabled"}


def _example() -> dict[str, Any]:
    artifact: dict[str, Any] = json.loads(_EXAMPLE.read_text("utf-8"))
    return artifact


def _payload(artifact: dict[str, Any]) -> dict[str, Any]:
    (node,) = [n for n in artifact["nodes"] if n["id"] == _PRODUCT]
    payload: dict[str, Any] = node["state_graph"]
    return payload


def _semantic(artifact: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (finding.where, finding.message)
        for finding in validate_artifact(artifact).findings
        if finding.section == "semantic" and finding.severity == "error"
    ]


def test_the_example_reads_its_clock_only_where_the_section_allows() -> None:
    """A select table keyed on months on claim and age at claim, read right."""
    artifact = _example()

    assert validate_artifact(artifact).ok
    assert not [m for _, m in _semantic(artifact) if "time_in" in m or "at_entry" in m]


def test_a_clocked_rate_may_be_a_probability() -> None:
    """The grid rules hold for either member a rate sits in."""
    artifact = _example()
    transitions = _payload(artifact)["transitions"]
    for transition in transitions[2:]:
        transition["probability"] = transition.pop("intensity")

    assert validate_artifact(artifact).ok


def _rate(index: int, tree: dict[str, Any]) -> Callable[[dict[str, Any]], None]:
    def damage(artifact: dict[str, Any]) -> None:
        _payload(artifact)["transitions"][index]["intensity"] = tree

    return damage


def _pattern(index: int, tree: dict[str, Any]) -> Callable[[dict[str, Any]], None]:
    def damage(artifact: dict[str, Any]) -> None:
        _payload(artifact)["payments"][index]["pattern"] = tree

    return damage


def _entry_reads_the_clock(artifact: dict[str, Any]) -> None:
    _payload(artifact)["entries"][0]["expr"] = _TIME_IN_DISABLED


def _column_reads_the_clock(artifact: dict[str, Any]) -> None:
    (reserve,) = [n for n in artifact["nodes"] if n["id"] == _RESERVE]
    reserve["expr"] = _TIME_IN_DISABLED


def _entry_declared_twice(artifact: dict[str, Any]) -> None:
    entries = _payload(artifact)["entries"]
    entries.append(copy.deepcopy(entries[0]))


def _clock_inside_a_lookup_key(artifact: dict[str, Any]) -> None:
    # The recovery rate's select key: the clock inside clip, inside lookup,
    # inside when_then, swapped for another state's clock.
    recovery = _payload(artifact)["transitions"][2]["intensity"]
    recovery["then"]["args"][1]["args"][0] = {"op": "time_in", "state": "active"}


def _entry_of_another_clocked_state(artifact: dict[str, Any]) -> None:
    # A second clocked state with an entry of its own, read on the grid of
    # the first.
    payload = _payload(artifact)
    payload["clocks"]["active"] = {"ultimate_after": None}
    payload["entries"].append(
        {
            "state": "active",
            "name": "age_at_issue",
            "expr": {"op": "col", "name": "issue_age"},
        }
    )
    payload["transitions"][3]["intensity"] = {"op": "at_entry", "name": "age_at_issue"}


_ENGINE_NATIVE = {
    "op": "engine_native",
    "engine": "polars",
    "text": "pl.col('attained_age').shift(1)",
    "deps": ["attained_age"],
}


def _deeply(tree: dict[str, Any], levels: int) -> dict[str, Any]:
    for _ in range(levels):
        tree = {
            "op": "when_then",
            "cond": {"op": "lit", "value": True},
            "then": tree,
            "otherwise": {"op": "lit", "value": 0.0},
        }
    return tree


_LAG = {
    "op": "call",
    "name": "projection.previous_period",
    "args": [{"op": "col", "name": "attained_age"}, {"op": "lit", "value": 0}],
}


@pytest.mark.parametrize(
    ("damage", "where", "said"),
    [
        pytest.param(
            _rate(3, _LAG),
            _PRODUCT,
            ["'projection.previous_period'", "'disabled'"],
            id="a_lag_in_a_clocked_rate",
        ),
        pytest.param(
            _pattern(
                0, {"op": "call", "name": "acme.smooth", "args": [_TIME_IN_DISABLED]}
            ),
            _PRODUCT,
            ["'acme.smooth'", "'benefit'"],
            id="an_operation_outside_the_vocabulary",
        ),
        pytest.param(
            _rate(
                1,
                {
                    "op": "binop",
                    "kind": "mul",
                    "left": {"op": "lit", "value": 0.01},
                    "right": _TIME_IN_DISABLED,
                },
            ),
            _PRODUCT,
            ["'active' has no clock"],
            id="a_clock_read_off_its_grid",
        ),
        pytest.param(
            _rate(3, {"op": "time_in", "state": "active"}),
            _PRODUCT,
            [
                "time_in('active')",
                "grid of 'disabled'",
                "no count of a stay in another state",
            ],
            id="another_states_clock",
        ),
        pytest.param(
            _clock_inside_a_lookup_key,
            _PRODUCT,
            ["time_in('active')", "grid of 'disabled'"],
            id="a_clock_inside_a_lookup_key",
        ),
        pytest.param(
            _rate(3, {"op": "at_entry", "name": "age_at_onset"}),
            _PRODUCT,
            ["'age_at_onset'", "declares no entry"],
            id="a_value_at_entry_nobody_fixed",
        ),
        pytest.param(
            _pattern(1, _TIME_IN_DISABLED),
            _PRODUCT,
            ["a payment on a move", "from the frame's columns alone"],
            id="a_move_payment_reading_the_clock",
        ),
        pytest.param(
            _entry_reads_the_clock,
            _PRODUCT,
            ["the value at entry 'age_at_claim'", "from the frame's columns alone"],
            id="an_entry_reading_the_clock",
        ),
        pytest.param(
            _column_reads_the_clock,
            _RESERVE,
            ["time_in('disabled')", "its own operation tree"],
            id="a_column_reading_the_clock",
        ),
        pytest.param(
            _rate(3, {"op": "state", "name": "fund@eop"}),
            _PRODUCT,
            ["a rollforward state"],
            id="a_rollforward_state_on_the_grid",
        ),
        pytest.param(
            _entry_declared_twice,
            _PRODUCT,
            ["'age_at_claim' twice"],
            id="an_entry_declared_twice",
        ),
        pytest.param(
            _rate(3, _deeply({"op": "time_in", "state": "active"}, 70)),
            _PRODUCT,
            ["time_in('active')"],
            id="deep_nesting",
        ),
        pytest.param(
            _entry_of_another_clocked_state,
            _PRODUCT,
            [
                "at_entry('age_at_issue')",
                "fixed on entry to 'active'",
                "grid of 'disabled'",
            ],
            id="a_value_at_entry_to_another_clocked_state",
        ),
        pytest.param(
            _rate(3, _ENGINE_NATIVE),
            _PRODUCT,
            ["an engine-native fragment", "'disabled'"],
            id="an_engine_native_fragment_on_the_grid",
        ),
        pytest.param(
            _pattern(2, _TIME_IN_DISABLED),
            _PRODUCT,
            ["the payment 'premium'", "'active' has no clock"],
            id="a_payment_in_an_unclocked_state_reading_the_clock",
        ),
    ],
)
def test_a_tree_that_reads_its_grid_wrongly_is_refused(
    damage: Callable[[dict[str, Any]], None], where: str, said: list[str]
) -> None:
    """Each wrong reading is refused, at the node that holds it, by name."""
    artifact = _example()
    damage(artifact)

    found = [message for at, message in _semantic(artifact) if at == where]
    assert any(all(part in message for part in said) for message in found), found


def test_findings_within_one_tree_come_out_in_document_order() -> None:
    """A tree's refusals read top to bottom, in the order it is written.

    A producer fixing a long rate works down it; a list that starts at the
    last operand sends them to the bottom of the tree first.
    """
    artifact = _example()
    smooth = {"op": "call", "name": "acme.smooth", "args": [_TIME_IN_DISABLED]}
    _rate(3, {"op": "binop", "kind": "mul", "left": _LAG, "right": smooth})(artifact)

    named = [
        name
        for _, message in _semantic(artifact)
        for name in ("'projection.previous_period'", "'acme.smooth'")
        if name in message
    ]

    assert named == ["'projection.previous_period'", "'acme.smooth'"]


def test_a_stray_key_on_a_payload_leaf_is_named_where_it_sits() -> None:
    """The schema closes the payload's trees too, and the finding says why.

    ``oneOf`` refuses a ``time_in`` carrying a key it does not declare as
    "not valid under any of the given schemas", which names no key; the
    finding names the kind, the key and the leaf's place in the document.
    """
    artifact = _example()
    (index,) = [i for i, n in enumerate(artifact["nodes"]) if n["id"] == _PRODUCT]
    recovery = _payload(artifact)["transitions"][2]["intensity"]
    recovery["cond"]["left"] = {"op": "time_in", "state": "disabled", "months": 3}

    leaf = f"/nodes/{index}/state_graph/transitions/2/intensity/cond/left"

    named = [
        finding
        for finding in validate_artifact(artifact).findings
        if "carries the key" in finding.message
    ]

    assert [(finding.section, finding.where) for finding in named] == [
        ("schema", f"{leaf}/months")
    ]
    assert "'time_in'" in named[0].message
    assert "'months'" in named[0].message


def _column_tree(tree: dict[str, Any]) -> Callable[[dict[str, Any]], None]:
    def damage(artifact: dict[str, Any]) -> None:
        (reserve,) = [n for n in artifact["nodes"] if n["id"] == _RESERVE]
        reserve["expr"] = tree

    return damage


def _move_out_of(index: int, source: object) -> Callable[[dict[str, Any]], None]:
    def damage(artifact: dict[str, Any]) -> None:
        _payload(artifact)["transitions"][index]["from"] = source

    return damage


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(
            _column_tree({"op": ["time_in"]}), id="a_column_tree_op_that_is_a_list"
        ),
        pytest.param(
            _rate(3, {"op": ["time_in"]}), id="a_clocked_rate_op_that_is_a_list"
        ),
        pytest.param(
            _pattern(0, {"op": ["time_in"]}), id="a_clocked_pattern_op_that_is_a_list"
        ),
        pytest.param(
            _rate(3, {"op": "at_entry", "name": ["age_at_claim"]}),
            id="an_entry_name_that_is_a_list",
        ),
        pytest.param(
            _rate(3, {"op": "call", "name": ["lookup"], "args": []}),
            id="a_call_name_that_is_a_list",
        ),
        pytest.param(_move_out_of(3, ["disabled"]), id="a_move_out_of_a_list"),
    ],
)
def test_a_tree_of_the_wrong_kind_comes_back_as_a_report(
    damage: Callable[[dict[str, Any]], None],
) -> None:
    """A member of the wrong JSON kind is the schema's to name, not a crash.

    The validator answers with a report, whatever arrives. A grid reading
    that fell over on a defect the schema layer already names would report
    the shape of the validator rather than the state of the artifact.
    """
    artifact = _example()
    damage(artifact)

    report = validate_artifact(artifact)

    assert not report.ok
    assert any(finding.section == "schema" for finding in report.findings)
