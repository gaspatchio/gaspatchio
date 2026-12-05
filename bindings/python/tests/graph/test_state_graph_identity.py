# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A state graph's identity, recomputed from the payload the file carries.

A product's fingerprint is its logic: the payload's members, every tree with
the content of what it reads masked (section 17.1). So a reader holding the
payload recomputes it, and a deep validation does: a rate, a clock or a
payment edited after export -- re-sealed or not -- is another product under
the same name, and is refused at its node.

The fingerprints pinned here were recorded from the producer's own compilation
before the canonical form moved into ``frame/graph/fingerprint.py``, at two
earlier commits: the move must not shift any of them. A
flag key read off a clock is in the payload as its number, ``key * 1.0``, so the
number is part of what the identity is taken over.
"""

from __future__ import annotations

import copy
import datetime
import json
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import GraphExporter, document_digest_of, validate_artifact
from gaspatchio.frame.graph.fingerprint import state_graph_fingerprint
from gaspatchio.frame.lowering import artefacts
from gaspatchio.multistate import StateGraph

CLOCKED = "sha256:63f94dc32665db7fa9b97cfce3dfe5747bb5830c942dffb74018ad60e232dbf2"
FORCES = "sha256:1c9738e5901d1916005bcd13d709c1ebff47111a3a4d6238a9729bffd03ad52b"
FLAGGED = "sha256:0333861e19f98707a30ebd7e545dc32e5e2a60770345b36b46a2213fabf7a9e7"
TWO_CLOCKS = "sha256:85d6ce78d44253c60c0a2cfb17cfcfa3e1b9469491bb945a446edb2a8e92aa28"

FLAG_RATES = Table(
    name="identity_flag_key",
    source=pl.DataFrame({"w": [0, 1], "q": [0.25, 0.5]}),
    dimensions={"w": "w"},
    value="q",
)


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _frame() -> ActuarialFrame:
    af = ActuarialFrame(
        {
            "policy_id": [1, 2],
            "inception": [0.1, 0.2],
            "death": [0.01, 0.02],
            "benefit": [100.0, 250.0],
            "premium": [5.0, 9.0],
            "sum_assured": [1000.0, 2000.0],
            "benefit_period": [12, 24],
            "smoker": [True, False],
        }
    )
    return af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=3, frequency="monthly"
    )


def _clocked(af: ActuarialFrame) -> StateGraph:
    """Declare a clock, a capped benefit, a premium and a wildcard death benefit."""
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "dead", af.death)
    g.probability("disabled", "dead", when(on_claim < 2).then(0.25).otherwise(0.3))
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="beginning_of_period",
        name="benefit",
        pattern=when(on_claim < af.benefit_period).then(1.0).otherwise(0.0),
    )
    g.collects(
        af.premium, while_in="active", timing="beginning_of_period", name="premium"
    )
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    return g


def _forces(af: ActuarialFrame) -> StateGraph:
    """Declare four annual forces between two living states and death."""
    g = StateGraph("forces", states=["healthy", "sick", "dead"])
    g.intensity("healthy", "sick", af.inception * 2.0)
    g.intensity("healthy", "dead", af.death)
    g.intensity("sick", "dead", 0.5)
    g.intensity("sick", "healthy", 1.2)
    return g


def _flagged(af: ActuarialFrame) -> StateGraph:
    """Read a flag off the clock in a rate, and one fixed on entry in a pattern."""
    g = StateGraph("flagged", states=["active", "disabled", "dead"])
    g.clock("disabled")
    smoker = g.at_entry("disabled", af.smoker, name="smoker_at_claim")
    g.probability("active", "disabled", af.inception)
    g.probability("disabled", "dead", FLAG_RATES.lookup(w=g.time_in("disabled") >= 2))
    g.pays(
        af.benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=FLAG_RATES.lookup(w=smoker),
    )
    return g


def _two_clocks(af: ActuarialFrame) -> StateGraph:
    """Declare two clocked states, each fixing a value at entry."""
    g = StateGraph("two_clocks", states=["active", "disabled", "retired", "dead"])
    g.clock("retired", ultimate_after=2)
    g.clock("disabled")
    level = g.at_entry("disabled", af.benefit, name="level_at_claim")
    pension = g.at_entry("retired", af.premium, name="pension_at_retirement")
    g.probability("active", "disabled", af.inception)
    g.probability("active", "retired", af.death)
    g.probability("disabled", "dead", 0.25)
    g.probability("retired", "dead", 0.125)
    g.pays(
        1.0, while_in="disabled", timing="end_of_period", name="benefit", pattern=level
    )
    g.pays(
        1.0, while_in="retired", timing="end_of_period", name="pension", pattern=pension
    )
    return g


def _exported(build: Any, profile: str) -> dict[str, Any]:  # noqa: ANN401 -- a builder
    af = _frame()
    g = build(af)
    af.lives = g.occupancy(af, state=g.states[1])
    document: dict[str, Any] = json.loads(GraphExporter(af).export(profile=profile))
    return document


def _product(document: dict[str, Any]) -> dict[str, Any]:
    (node,) = [node for node in document["nodes"] if node["kind"] == "state_graph"]
    return node


def _errors(document: dict[str, Any]) -> list[tuple[str, str]]:
    report = validate_artifact(json.dumps(document), deep=True)
    return [(f.where, f.message) for f in report.findings if f.severity == "error"]


@pytest.mark.parametrize(
    ("build", "pinned"),
    [
        (_clocked, CLOCKED),
        (_forces, FORCES),
        (_flagged, FLAGGED),
        (_two_clocks, TWO_CLOCKS),
    ],
    ids=["clocked", "forces", "flagged", "two_clocks"],
)
@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_the_fingerprint_follows_from_the_payload_alone(
    build: Any,  # noqa: ANN401 -- a builder
    pinned: str,
    profile: str,
) -> None:
    """The payload as exported and with its members reordered give one identity."""
    document = _exported(build, profile)
    payload = _product(document)["state_graph"]
    shuffled = copy.deepcopy(payload)
    shuffled["transitions"].reverse()
    shuffled["payments"].reverse()
    shuffled["entries"].reverse()
    shuffled["clocks"] = dict(reversed(shuffled["clocks"].items()))
    for payment in shuffled["payments"]:
        if "on" in payment:
            payment["on"].reverse()

    assert state_graph_fingerprint(payload) == pinned
    assert state_graph_fingerprint(shuffled) == pinned
    assert _product(document)["id"] == f"state_graph:{pinned[7:19]}"
    assert _errors(document) == []


def _resealed(document: dict[str, Any]) -> dict[str, Any]:
    document["document_digest"] = document_digest_of(document)
    return document


def _a_rate_edited(document: dict[str, Any]) -> None:
    move = _product(document)["state_graph"]["transitions"][-1]
    kind = "intensity" if "intensity" in move else "probability"
    move[kind] = {"op": "lit", "value": 0.0}


def _payment(document: dict[str, Any], name: str) -> dict[str, Any]:
    (payment,) = [
        p for p in _product(document)["state_graph"]["payments"] if p["name"] == name
    ]
    return payment


def _a_pattern_edited(document: dict[str, Any]) -> None:
    _payment(document, "benefit")["pattern"] = None


def _a_clock_pooled(document: dict[str, Any]) -> None:
    _product(document)["state_graph"]["clocks"]["disabled"]["ultimate_after"] = 1


def _the_states_reordered(document: dict[str, Any]) -> None:
    _product(document)["state_graph"]["states"].reverse()


def _a_payment_s_sign_turned(document: dict[str, Any]) -> None:
    payment = _payment(document, "benefit")
    payment["sign"] = -payment["sign"]


def _a_payment_s_timing_moved(document: dict[str, Any]) -> None:
    _payment(document, "benefit")["timing"] = "end_of_period"


def _a_payment_s_move_dropped(document: dict[str, Any]) -> None:
    _payment(document, "death_benefit")["on"].pop()


@pytest.mark.parametrize(
    "edit",
    [
        _a_rate_edited,
        _a_pattern_edited,
        _a_clock_pooled,
        _the_states_reordered,
        _a_payment_s_sign_turned,
        _a_payment_s_timing_moved,
        _a_payment_s_move_dropped,
    ],
    ids=[
        "a_rate",
        "a_payment_pattern",
        "a_clock",
        "the_states",
        "a_payment_sign",
        "a_payment_timing",
        "a_payment_move",
    ],
)
@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_payload_edited_after_export_is_refused_at_its_node(
    edit: Any,  # noqa: ANN401 -- an edit
    profile: str,
) -> None:
    """Re-sealed, another product under one name is refused by the deep reading."""
    document = _exported(_clocked, profile)
    edit(document)
    errors = _errors(_resealed(document))
    node = _product(document)["id"]

    assert [where for where, _ in errors] == [node]
    (message,) = [message for _, message in errors]
    assert message.startswith(
        f"The state graph 'ip' at '{node}' does not hold the product its identity "
        f"names: its payload, taken as section 17.1 takes a product's fingerprint, "
        f"gives sha256:"
    ), message
    assert "Export the model again rather than editing the payload." in message
    assert "__state_graph_" not in message


def _identity_errors(document: dict[str, Any]) -> list[tuple[str, str]]:
    """Return the identity refusals alone: an edit also moves the digests above them."""
    return [
        (where, message)
        for where, message in _errors(document)
        if "does not hold the product its identity names" in message
    ]


def _under_the_id(document: dict[str, Any], node_id: str) -> dict[str, Any]:
    """Return ``document`` with its product's id replaced wherever it is written."""
    text = json.dumps(document).replace(_product(document)["id"], node_id)
    return _resealed(json.loads(text))


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_genuine_product_under_another_s_id_is_refused(profile: str) -> None:
    """A node states one identity, so another product's id is not its own."""
    theirs = _product(_exported(_clocked, profile))["id"]
    document = _under_the_id(_exported(_forces, profile), theirs)

    ((where, message),) = _identity_errors(document)
    assert where == theirs
    assert f"gives {FORCES}" in message
    assert f"an id naming sha256:{theirs.removeprefix('state_graph:')}…" in message


def test_a_call_naming_another_product_is_refused() -> None:
    """In the executable profile the id and the call are each held to the payload."""
    document = _exported(_clocked, "executable")
    _product(document)["expr"]["attrs"]["fingerprint"] = FORCES

    ((where, message),) = _identity_errors(_resealed(document))
    assert where == _product(document)["id"]
    assert f"a call stating {FORCES}" in message
    assert "an id naming" not in message


def test_a_payload_edited_under_both_statements_is_one_refusal_naming_both() -> None:
    """Both statements disagreeing with the payload is one product, refused once."""
    document = _exported(_clocked, "executable")
    _a_rate_edited(document)

    ((_, message),) = _identity_errors(_resealed(document))
    assert "an id naming sha256:63f94dc32665…" in message
    assert f"a call stating {CLOCKED}" in message


def _the_call_removed(node: dict[str, Any]) -> None:
    del node["expr"]


def _the_call_written_null(node: dict[str, Any]) -> None:
    node["expr"] = None


def _a_call_to_something_else(node: dict[str, Any]) -> None:
    node["expr"]["name"] = "lookup"


def _a_call_stating_no_fingerprint(node: dict[str, Any]) -> None:
    del node["expr"]["attrs"]["fingerprint"]


@pytest.mark.parametrize(
    "lose",
    [
        _the_call_removed,
        _the_call_written_null,
        _a_call_to_something_else,
        _a_call_stating_no_fingerprint,
    ],
    ids=["removed", "null", "another_call", "no_fingerprint"],
)
def test_an_executable_node_with_no_call_is_refused(
    lose: Any,  # noqa: ANN401 -- an edit
) -> None:
    """The profile decides whether a call is owed, not whether one is there."""
    document = _exported(_clocked, "executable")
    lose(_product(document))
    node = _product(document)["id"]
    missing = [
        (where, message)
        for where, message in _errors(_resealed(document))
        if "carries no call naming its product" in message
    ]

    assert [where for where, _ in missing] == [node]
    assert "Export the model again rather than editing the file." in missing[0][1]


def test_an_audit_node_owes_no_call() -> None:
    """The audit profile writes no tree, and its id alone states the identity."""
    document = _exported(_clocked, "audit")

    assert _product(document).get("expr") is None
    assert _errors(document) == []


def test_the_shallow_reading_takes_the_payload_as_published() -> None:
    """Recomputing is the deep reading's work, as a compilation's machine is."""
    document = _exported(_clocked, "audit")
    _a_rate_edited(document)

    assert validate_artifact(json.dumps(_resealed(document))).ok


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_flag_key_is_taken_as_the_payload_writes_it(profile: str) -> None:
    """The number written into the payload is the one the fingerprint was taken over."""
    af = _frame()
    g = _flagged(af)
    af.lives = g.occupancy(af, state="disabled")
    document: dict[str, Any] = json.loads(GraphExporter(af).export(profile=profile))
    product = _product(document)["state_graph"]

    keys = [
        product["transitions"][-1]["probability"]["args"][0],
        product["payments"][0]["pattern"]["args"][0],
    ]
    assert [(key["kind"], key["right"]) for key in keys] == [
        ("mul", {"op": "lit", "value": 1.0})
    ] * 2
    assert state_graph_fingerprint(product) == g.fingerprint() == FLAGGED
    assert _errors(document) == []


def _a_flag_key_s_number_taken_out(document: dict[str, Any]) -> None:
    rate = _product(document)["state_graph"]["transitions"][-1]["probability"]
    rate["args"][0] = rate["args"][0]["left"]


def _a_value_at_entry_edited(document: dict[str, Any]) -> None:
    (entry,) = _product(document)["state_graph"]["entries"]
    entry["expr"] = {"op": "lit", "value": True}


@pytest.mark.parametrize(
    "edit",
    [_a_flag_key_s_number_taken_out, _a_value_at_entry_edited],
    ids=["a_flag_key", "a_value_at_entry"],
)
@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_flag_product_edited_after_export_is_refused_at_its_node(
    edit: Any,  # noqa: ANN401 -- an edit
    profile: str,
) -> None:
    """The trees of a flag key and a value at entry are in the identity too."""
    document = _exported(_flagged, profile)
    edit(document)
    errors = _errors(_resealed(document))
    node = _product(document)["id"]

    assert [where for where, _ in errors] == [node]
    assert "does not hold the product its identity names" in errors[0][1]


def _a_force_read_per_period(document: dict[str, Any]) -> None:
    node = _product(document)
    node["state_graph"]["time_axis"]["intensity_basis"] = "per_period"


def test_the_basis_an_intensity_is_quoted_on_is_in_the_identity() -> None:
    """An annual force read as a per-period one is another product."""
    document = _exported(_forces, "audit")
    _a_force_read_per_period(document)
    node = _product(document)["id"]

    assert [where for where, _ in _errors(_resealed(document))] == [node]


def test_what_a_frame_decides_is_not_in_the_identity() -> None:
    """The rest of the axis and the columns read are the frame's, not the product's."""
    payload = _product(_exported(_clocked, "audit"))["state_graph"]
    payload["time_axis"]["frequency"] = "quarterly"
    payload["basis"].reverse()

    assert state_graph_fingerprint(payload) == CLOCKED


def _names_of_two_types(payload: dict[str, Any]) -> None:
    payload["transitions"][0]["from"] = 1


def _clocks_written_as_a_list(payload: dict[str, Any]) -> None:
    payload["clocks"] = []


def _no_transitions(payload: dict[str, Any]) -> None:
    del payload["transitions"]


def _a_move_entering_nowhere(payload: dict[str, Any]) -> None:
    del payload["transitions"][0]["to"]


def _a_tree_no_vocabulary_holds(payload: dict[str, Any]) -> None:
    payload["transitions"][0]["probability"] = {"op": "cell"}


def _a_payment_with_no_pattern(payload: dict[str, Any]) -> None:
    del payload["payments"][0]["pattern"]


MEMBER_MISSING = "a member section 17 writes is missing"
MEMBER_MISWRITTEN = "a member is not of the type section 17 writes it in"
VALUE_MISWRITTEN = "a tree or a value holds what section 17 cannot write"
TOO_DEEP = "a tree is nested deeper than this reading follows"


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [
        (_clocks_written_as_a_list, MEMBER_MISWRITTEN),
        (_no_transitions, MEMBER_MISSING),
        (_a_move_entering_nowhere, MEMBER_MISSING),
        (_a_tree_no_vocabulary_holds, VALUE_MISWRITTEN),
        (_a_payment_with_no_pattern, MEMBER_MISSING),
        (_names_of_two_types, MEMBER_MISWRITTEN),
    ],
    ids=["clocks", "transitions", "a_move", "a_tree", "a_payment", "names"],
)
def test_a_payload_that_cannot_be_read_is_named_at_its_node(
    spoil: Any,  # noqa: ANN401 -- an edit
    reason: str,
) -> None:
    """A payload no product could write is a finding in fixed words, not Python's."""
    document = _exported(_clocked, "executable")
    spoil(_product(document)["state_graph"])
    node = _product(document)["id"]
    unreadable = [
        (where, message)
        for where, message in _errors(_resealed(document))
        if "cannot be read back into a product" in message
    ]

    assert [where for where, _ in unreadable] == [node]
    assert unreadable[0][1].startswith(
        f"The state graph 'ip' at '{node}' cannot be read back into a product "
        f"({reason}), so"
    )
    assert "Export the model again rather than editing the payload." in unreadable[0][1]


def test_a_tree_too_deep_to_read_is_named_at_its_node() -> None:
    """A tree 3,000 deep runs past the call depth reading it takes: one finding."""
    document = _exported(_clocked, "executable")
    (move, *_) = _product(document)["state_graph"]["transitions"]
    depth = 3000
    nested = (
        '{"op":"binop","kind":"add","left":' * depth
        + '{"op":"lit","value":1}'
        + ',"right":{"op":"lit","value":1}}' * depth
    )
    text = json.dumps(document).replace(json.dumps(move["probability"]), nested, 1)
    report = validate_artifact(text, deep=True)

    assert [
        (f.where, TOO_DEEP in f.message)
        for f in report.findings
        if "cannot be read back" in f.message
    ] == [(_product(document)["id"], True)]
