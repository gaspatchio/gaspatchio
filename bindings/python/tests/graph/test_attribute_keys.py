# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A key a core operation does not define is refused by name (section 11).

An audit file's call carries its configuration as attributes, such as
``reverse`` on ``projection.accumulate``. A reader that met a key it did not
know accepted the file and ignored the key: on 1.0.0 an added ``"floor": 1e9``
on ``projection.accumulate`` validated with no finding, and the JAX engine ran
it to an unfloored balance. A newer file read by an older reader lost part of
its formula and nothing said so.

The key is now refused, naming the operation, the key and its value, in
validation and in both engines' lowering. ``lookup`` keeps the refusal it
already had, in its own words. A call outside the core vocabulary is its
registry's to define and is not judged.
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.attributes import (
    ATTRIBUTE_KEYS,
    undefined_attribute_message,
    undefined_attributes,
)
from gaspatchio._semantic.ir import Call, Col, Lit
from gaspatchio._semantic.vocabulary import VOCABULARY
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.lowering import lower_polars


def _accumulating_model() -> ActuarialFrame:
    frame = ActuarialFrame(pl.DataFrame({"policy_id": ["A"], "cf": [1.0]}))
    af = frame.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )
    af.flow = af.cf.projection.broadcast_to_periods(like=af.month)
    af.fund = af.flow.projection.accumulate(
        initial=0.0, multiplier=1.01, addend=af.flow
    )
    return af


def _calls(tree: Any, name: str) -> list[dict[str, Any]]:  # noqa: ANN401 -- a parsed tree
    found: list[dict[str, Any]] = []
    waiting = [tree]
    while waiting:
        node = waiting.pop()
        if isinstance(node, list):
            waiting.extend(node)
        elif isinstance(node, dict):
            if node.get("op") == "call" and node.get("name") == name:
                found.append(node)
            waiting.extend(v for k, v in node.items() if k != "attrs")
    return found


def test_every_core_call_has_an_entry() -> None:
    calls = {op.identifier for op in VOCABULARY}
    assert set(ATTRIBUTE_KEYS) == calls


def test_a_floor_added_to_accumulate_is_a_finding() -> None:
    artifact: dict[str, Any] = json.loads(
        GraphExporter(_accumulating_model()).export(profile="executable", seal=False)
    )
    (call,) = _calls(artifact["nodes"], "projection.accumulate")
    call.setdefault("attrs", {})["floor"] = 1e9

    findings = [
        f
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    ]

    assert len(findings) == 1, [f.message for f in findings]
    (finding,) = findings
    assert finding.severity == "error"
    assert "'projection.accumulate'" in finding.message
    assert "'floor' = 1000000000.0" in finding.message
    assert finding.where.endswith("/attrs/floor")


def test_each_undefined_key_is_its_own_finding() -> None:
    artifact: dict[str, Any] = json.loads(
        GraphExporter(_accumulating_model()).export(profile="executable", seal=False)
    )
    (call,) = _calls(artifact["nodes"], "projection.accumulate")
    call.setdefault("attrs", {}).update({"floor": 1e9, "cap": 2e9})

    wheres = sorted(
        f.where
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    )

    assert [where.rsplit("/", 1)[1] for where in wheres] == ["cap", "floor"]


def test_a_call_inside_a_rollforward_body_is_judged_too() -> None:
    # A rollforward body holds operand trees of its own, outside any node's
    # expr: a call there is configuration an engine runs like any other.
    from tests.graph.test_validate import (
        _artifact_for_a_model_that_escalated_to_a_rollforward,
    )

    artifact = _artifact_for_a_model_that_escalated_to_a_rollforward()
    (index,) = [i for i, n in enumerate(artifact["nodes"]) if "rollforward" in n]
    increment = artifact["nodes"][index]["rollforward"]["increments"][0]
    increment["operands"][0] = {
        "op": "call",
        "name": "abs",
        "args": [increment["operands"][0]],
        "attrs": {"scale": 2},
    }

    wheres = [
        f.where
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    ]

    assert wheres == [f"/nodes/{index}/rollforward/increments/0/operands/0/attrs/scale"]


def test_a_call_in_a_selection_step_is_judged_too() -> None:
    # A semi or anti join is recorded as a selection step, replayed directly
    # to choose the policies: configuration on it is configuration run.
    from tests.graph.test_selection_record import _VARIANTS, _document

    artifact = _document(_VARIANTS["semi join"])
    (step,) = artifact["selection"]
    step["expr"]["attrs"]["floor"] = 1

    wheres = [
        f.where
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    ]

    assert wheres == ["/selection/0/expr/attrs/floor"]


def test_every_place_the_schema_puts_a_tree_is_judged() -> None:
    # The schema is where a tree may sit. Each holder of an ``expr`` reference
    # must be one the attribute check walks, so a new holder fails here first.
    schema = json.loads(
        (
            Path(__file__).parents[2]
            / "gaspatchio"
            / "schemas"
            / "gaspatchio-graph-v0.schema.json"
        ).read_text()
    )
    holders: set[str] = set()
    waiting: list[tuple[Any, list[str]]] = [(schema, [])]
    while waiting:
        node, at = waiting.pop()
        if isinstance(node, dict):
            if node.get("$ref") == "#/$defs/expr" and at[:2] != ["$defs", "expr"]:
                holders.add(at[1] if at[0] == "$defs" else at[0])
            waiting.extend((value, [*at, key]) for key, value in node.items())
        elif isinstance(node, list):
            waiting.extend((value, [*at, str(i)]) for i, value in enumerate(node))
    assert holders == {
        "node",
        "selection_step",
        "rollforward_body",
        "state_graph_payload",
    }


def test_a_call_shaped_object_in_an_optional_facet_is_not_judged() -> None:
    # Section 6: a reader ignores an optional facet it does not know, so what
    # a third party keeps there cannot make a valid file invalid.
    artifact: dict[str, Any] = json.loads(
        GraphExporter(_accumulating_model()).export(profile="executable", seal=False)
    )
    stranger = {"op": "call", "name": "abs", "attrs": {"scale": 2}}
    artifact.setdefault("facets", {})["acme_notes"] = {"kept": stranger}
    artifact["nodes"][0].setdefault("facets", {})["acme_notes"] = {"kept": stranger}

    assert not [
        f
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    ]


def test_the_file_as_exported_has_no_such_finding() -> None:
    artifact = json.loads(
        GraphExporter(_accumulating_model()).export(profile="executable", seal=False)
    )
    assert not [
        f
        for f in validate_artifact(artifact).findings
        if "does not define" in f.message
    ]


def test_the_polars_lowering_refuses_the_key() -> None:
    call = Call(
        "projection.accumulate",
        (Col("x"), Lit(1.0), Col("x")),
        (("reverse", False), ("floor", 1e9)),
    )
    with pytest.raises(TypeError, match=r"'floor' = 1000000000\.0") as refused:
        lower_polars(call)
    assert "'projection.accumulate'" in str(refused.value)
    assert "It takes 'reverse'." in str(refused.value)


def test_a_call_with_only_its_own_keys_is_not_judged() -> None:
    assert undefined_attributes("round", [("decimals", 2), ("mode", "half_even")]) == []


def test_an_operation_with_no_keys_refuses_any() -> None:
    undefined = undefined_attributes("abs", [("scale", 2)])
    assert undefined == [("scale", 2)]
    assert "takes no attributes" in undefined_attribute_message("abs", undefined)


def test_an_extension_operation_is_its_registry_s_to_define() -> None:
    assert undefined_attributes("acme.smoothing", [("window", 3)]) == []


def test_lookup_keeps_its_own_refusal() -> None:
    call = Call(
        "lookup",
        (Col("age"),),
        (
            ("table", "t"),
            ("table_fingerprint", "sha256:" + "0" * 64),
            ("on_missing", "raise"),
            ("fill_value", None),
            ("ignored", 1),
        ),
    )
    with pytest.raises(
        TypeError, match="lookup does not carry the attribute 'ignored'"
    ):
        lower_polars(call)


_SHIPPED_1_0_0 = Path(__file__).with_name("attribute_keys_1_0_0.json")
_VECTORS = Path(__file__).parents[2] / "gaspatchio" / "schemas" / "vectors"


def _keys_by_call(tree: Any) -> dict[str, set[str]]:  # noqa: ANN401 -- a parsed tree
    found: dict[str, set[str]] = {}
    waiting = [tree]
    while waiting:
        node = waiting.pop()
        if isinstance(node, list):
            waiting.extend(node)
        elif isinstance(node, dict):
            if node.get("op") == "call" and isinstance(node.get("name"), str):
                attrs = node.get("attrs")
                found.setdefault(node["name"], set()).update(
                    attrs if isinstance(attrs, dict) else ()
                )
            waiting.extend(node.values())
    return found


def _outside_the_table(keys: dict[str, set[str]]) -> dict[str, set[str]]:
    return {
        name: given - ATTRIBUTE_KEYS[name]
        for name, given in keys.items()
        if name in ATTRIBUTE_KEYS and given - ATTRIBUTE_KEYS[name]
    }


def test_every_key_gaspatchio_1_0_0_shipped_is_defined() -> None:
    # A fixed record of the last release: every call's keys across the
    # conformance vectors 1.0.0 shipped. A file 1.0.0 wrote is read here, so
    # no key it emitted may be refused.
    shipped = json.loads(_SHIPPED_1_0_0.read_text())
    keys = {name: set(given) for name, given in shipped["keys"].items()}
    assert keys
    assert _outside_the_table(keys) == {}


def test_every_key_the_shipped_kit_carries_is_defined() -> None:
    keys: dict[str, set[str]] = {}
    for bundle in sorted(_VECTORS.glob("*.json")):
        for name, given in _keys_by_call(json.loads(bundle.read_text())).items():
            keys.setdefault(name, set()).update(given)
    assert keys
    assert _outside_the_table(keys) == {}


_SPEC = Path(__file__).parents[4] / "spec" / "graph-artifact" / "v0-preview.md"
_NAME = r"`[a-z_0-9]+`"
# A row states its keys as a run of backticked names, each with its type in
# parentheses, ahead of when the key is written: "always", "conditional", or
# join's "only as". Values a key takes (`half_to_even`) and other operations a
# row mentions (`state_graph`) never stand there.
_STATED = re.compile(
    rf"({_NAME}(?:\s*(?:,|,?\s+and)\s+{_NAME})*)\s+(?:are all\s+)?"
    r"(?:\*\*conditional\*\*|(?:always|conditional|only)\b)"
)
_ROW = re.compile(r"^\| `([^`]+)` \|(.*)\|(.*)\|\s*$")


def _schedule() -> dict[str, set[str]]:
    text = _SPEC.read_text()
    start = text.index("#### 11.1.11 The signature schedule")
    end = text.index("\n#### ", start + 1)
    rows: dict[str, set[str]] = {}
    for line in text[start:end].splitlines():
        row = _ROW.match(line)
        if row is None:
            continue
        name, _operands, cell = row.groups()
        flat = re.sub(r"\([^()]*\)", "", cell)
        keys = {k for run in _STATED.findall(flat) for k in re.findall(_NAME, run)}
        rows[name] = {key.strip("`") for key in keys}
        assert rows[name] or cell.strip() == "none", (
            f"{name}: no key read from {cell!r}"
        )
    return rows


def test_the_table_is_the_signature_schedule_in_both_directions() -> None:
    # 11.1.11 lists each core identifier's keys. A key it lists that the table
    # lacks would refuse a conforming file; a key the table holds that it does
    # not list would be accepted by validation and read by one engine only.
    schedule = _schedule()
    assert schedule
    differs = {
        name: (sorted(ATTRIBUTE_KEYS[name] - keys), sorted(keys - ATTRIBUTE_KEYS[name]))
        for name, keys in schedule.items()
        if ATTRIBUTE_KEYS.get(name) != keys
    }
    assert differs == {}


def test_an_identifier_with_no_schedule_row_takes_no_attribute() -> None:
    # The binary operators are spelled as BinOp nodes and have no row.
    unscheduled = set(ATTRIBUTE_KEYS) - set(_schedule())
    assert unscheduled
    assert {
        name: ATTRIBUTE_KEYS[name] for name in unscheduled if ATTRIBUTE_KEYS[name]
    } == {}
