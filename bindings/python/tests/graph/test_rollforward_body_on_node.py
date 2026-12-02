# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The compiled state machine in the file: the operations, not only the identity.

A compilation's node carries its identity, what it reads, the states it
declares and every line that read it. That is enough to follow a model and not
enough to run one, or to check one: the fingerprint on the node is an
identity, and a reader holding it cannot get from there to "the cost of
insurance is struck on the net amount at risk, before the credited rate,
rounded to the cent".

The node's ``rollforward`` member closes that gap, in every profile, and it is
written once: the compiled identity is a hash of it, so the file that states
the identity carries what the identity is a hash of. The models below are the
shapes that make the gap matter: a universal-life account value charged on the
amount at risk while a benefit base ratchets to its high-water mark, a fund
whose opening value is worked out into a column first, and a machine that
stops when the contract does.
"""

from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest
from typer.testing import CliRunner

import gaspatchio
from gaspatchio import ActuarialFrame
from gaspatchio._identity import canonical_bytes
from gaspatchio._semantic.ir import (
    BinOp,
    Call,
    Col,
    EngineNative,
    Lit,
    State,
    WhenThen,
)
from gaspatchio.cli import app
from gaspatchio.frame.graph import GraphExporter, fold, local_fingerprint
from gaspatchio.frame.graph.artifact import DOCUMENT_DIGEST_FIELD, document_digest_of
from gaspatchio.frame.graph.graph_models import ROLLFORWARD_FINGERPRINT_ATTR, NodeType
from gaspatchio.frame.graph.op_json import op_node_from_json, op_node_to_json
from gaspatchio.frame.graph.rollforward_ir import (
    compilations_in,
    machine_body,
    rollforward_body_for,
)
from gaspatchio.frame.graph.validate import validate_artifact
from gaspatchio.frame.lowering import artefacts
from gaspatchio.rollforward import compile_rollforward
from gaspatchio.rollforward._canonical import compiled_identity

if TYPE_CHECKING:
    from gaspatchio._semantic.ir import OpNode

# Long enough for the anniversary ratchet to fire twice, short enough to stay
# out of the way: nothing here executes the kernel, it reads what was compiled.
_PERIODS = 24


def _timeline(frame: ActuarialFrame) -> ActuarialFrame:
    """Return ``frame`` with the projection timeline these machines run on."""
    return frame.projection.set(
        start_date=datetime.date(2025, 1, 31),
        n_periods=_PERIODS,
        frequency="monthly",
    )


def _the_multistate_ratchet_pattern() -> tuple[ActuarialFrame, dict[str, Any]]:
    """Return a universal-life account value beside the benefit base it drives.

    The account value is credited, then charged a cost of insurance on the net
    amount at risk; the benefit base ratchets on each anniversary to the fund's
    own end-of-period balance. Both reads are of a running balance no column on
    the frame holds, which is the whole reason the model escalated to a state
    machine at all.
    """
    anniversary = [(period + 1) % 12 == 0 for period in range(_PERIODS)]
    frame = ActuarialFrame(
        {
            "av_init": [100_000.0],
            "gmdb_init": [100_000.0],
            "credited_rate": [[0.003] * _PERIODS],
            "coi_rate": [[0.0004] * _PERIODS],
            "death_benefit": [[250_000.0] * _PERIODS],
            "anniversary": [anniversary],
        }
    )
    frame = _timeline(frame)
    builder = frame.projection.rollforward(
        states={
            "account_value": frame["av_init"],
            "benefit_base": frame["gmdb_init"],
        },
        track_increments=True,
    )
    builder["account_value"].grow(frame["credited_rate"], label="interest").deduct_nar(
        frame["coi_rate"], death_benefit=frame["death_benefit"], label="coi"
    )
    builder["benefit_base"].ratchet(
        to=pl.col("account_value@eop"),
        when=frame["anniversary"],
        label="gmdb_ratchet",
    )
    compiled = compile_rollforward(builder)
    frame.fund = compiled.expr_for("account_value")
    frame.gmdb = compiled.expr_for("benefit_base")
    return frame, machine_body(compiled.ir)


def _the_loaded_opening_value_pattern(
    batch_axes: tuple[str, ...] = ("policy",),
) -> tuple[ActuarialFrame, dict[str, Any]]:
    """Return a fund opening at a loaded premium and stopping at surrender.

    The loaded premium is arithmetic over two columns, and a state opens at
    one column or one number, so it is worked out as a column of the frame
    first and the state opens at that column. It stops at a boundary that is
    a column like any other.

    ``batch_axes`` is a parameter because ``canonical_form()`` folds a field
    left at its engine default out of the identity, and this is the one such
    field: a machine at every default names fewer keys than a compiled
    identity can move on. A caller checking that every field has a place in
    the record asks for a second axis, so that the conditional key is there
    to be checked.
    """
    frame = ActuarialFrame(
        {
            "av_init": [100_000.0],
            "load": [0.95],
            "fund_return": [[0.01] * _PERIODS],
            "surrendered": [[False] * _PERIODS],
        }
    )
    frame = _timeline(frame)
    frame.av_open = frame.av_init * frame.load
    builder = frame.projection.rollforward(
        states={"fund_value": frame.av_open},
        lapse_when_all_non_positive=("fund_value",),
        contract_boundary=frame["surrendered"],
        batch_axes=batch_axes,
    )
    builder["fund_value"].grow(frame["fund_return"], label="growth").round(decimals=2)
    compiled = compile_rollforward(builder)
    frame.fund = compiled.expr_for("fund_value")
    return frame, machine_body(compiled.ir)


def _a_fund_rounded_to(decimals: int) -> dict[str, Any]:
    """Return the machine for a fund rounded inside the recursion to ``decimals``."""
    frame = ActuarialFrame({"av_init": [100_000.0], "fund_return": [[0.01] * _PERIODS]})
    frame = _timeline(frame)
    builder = frame.projection.rollforward(states={"fund_value": frame["av_init"]})
    builder["fund_value"].grow(frame["fund_return"]).round(decimals=decimals)
    return machine_body(compile_rollforward(builder).ir)


def _increment(compilation: dict[str, Any], label: str) -> dict[str, Any]:
    """Return the one operation of ``compilation`` carrying ``label``."""
    found = [
        increment
        for increment in compilation["increments"]
        if increment["label"] == label
    ]
    assert found, (
        f"{label!r} is not in {[i['label'] for i in compilation['increments']]}"
    )
    return found[0]


# --- what the machine actually applies ---------------------------------------


def test_the_body_carries_the_increments_the_kernel_actually_applies() -> None:
    """Every operation, in the order the kernel applies them, under its own name."""
    _, compilation = _the_multistate_ratchet_pattern()

    labels = [increment["label"] for increment in compilation["increments"]]

    assert labels == ["interest", "coi", "gmdb_ratchet"]
    assert [increment["operation"] for increment in compilation["increments"]] == [
        "Grow",
        "DeductNAR",
        "Ratchet",
    ]


def test_a_charge_on_the_net_amount_at_risk_shows_the_balance_it_reads() -> None:
    """The account-value term is in the calculation and in no argument.

    ``coi_rate * (death_benefit - account_value)``: the kernel takes that third
    term off the balance it is carrying, so a record listing only the arguments
    would say the charge reads a rate and a benefit and nothing else -- true of
    the call, false of the calculation.
    """
    _, compilation = _the_multistate_ratchet_pattern()
    coi = _increment(compilation, "coi")

    assert coi["reads_running_balance"] is True
    assert {"op": "state", "name": "account_value@eop"} in coi["operands"]


def test_a_ratchet_shows_the_other_balance_it_is_measured_against() -> None:
    """A cross-state read is a state operand, not a column nothing supplies.

    ``pl.col("account_value@eop")`` is a column name by convention only: the
    kernel resolves it against the live state vector and no frame ever holds
    it.
    """
    _, compilation = _the_multistate_ratchet_pattern()
    ratchet = _increment(compilation, "gmdb_ratchet")

    assert {"op": "state", "name": "account_value@eop"} in ratchet["operands"]
    assert {"op": "col", "name": "anniversary"} in ratchet["operands"]
    assert ratchet["target"] == "benefit_base@eop"


def test_an_operation_that_takes_a_flat_amount_claims_no_balance_read() -> None:
    """A withdrawal of six thousand is six thousand whatever the balance is."""
    frame = ActuarialFrame(
        {"av_init": [50_000.0], "withdrawal": [[6_000.0] * _PERIODS]}
    )
    frame = _timeline(frame)
    builder = frame.projection.rollforward(states={"fund_value": frame["av_init"]})
    builder["fund_value"].subtract(frame["withdrawal"], label="withdrawal")

    compilation = machine_body(compile_rollforward(builder).ir)
    (drawdown,) = compilation["increments"]

    assert drawdown["reads_running_balance"] is False
    assert drawdown["operands"] == [{"op": "col", "name": "withdrawal"}]


def _movement_records(
    operation: str, amount: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the audit summary and executable record of one movement."""
    frame = ActuarialFrame(
        {
            "av_init": [50_000.0],
            "base_init": [50_000.0],
            "amount": [[100.0] * _PERIODS],
        }
    )
    frame = _timeline(frame)
    builder = frame.projection.rollforward(
        states={"av": frame["av_init"], "base": frame["base_init"]}
    )
    getattr(builder["av"], operation)(pl.col(amount), label="movement")
    compiled = compile_rollforward(builder)
    frame.result = compiled.expr_for("av")

    artifact = json.loads(GraphExporter(frame).export())
    (compilation,) = [
        node for node in artifact["nodes"] if node["kind"] == "rollforward"
    ]
    (summary,) = compilation["increments"]
    (executable,) = machine_body(compiled.ir)["increments"]
    return summary, executable


@pytest.mark.parametrize("operation", ["add", "subtract"])
@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        pytest.param("amount", False, id="input"),
        pytest.param("av@bop", True, id="own-bop"),
        pytest.param("av@eop", True, id="own-eop"),
        pytest.param("base@bop", False, id="other-bop"),
        pytest.param("base@eop", False, id="other-eop"),
    ],
)
def test_explicit_amount_metadata_agrees_across_both_records(
    operation: str, amount: str, *, expected: bool
) -> None:
    """Add and Subtract read their classified amount, at either point.

    Apply would be the third, and no artifact carries one: the kernel has no
    evaluation for it, so ``compile_rollforward`` refuses it before there is
    a compilation to describe (``tests/rollforward/test_kernel_multi_state.py``).
    """
    summary, executable = _movement_records(operation, amount)
    expected_operand = {
        "op": "state" if "@" in amount else "col",
        "name": amount,
    }

    assert summary["reads_running_balance"] is expected
    assert executable["reads_running_balance"] is expected
    assert executable["operands"] == [expected_operand]
    assert {
        "label": summary["label"],
        "operation": summary["operation"],
        "target": summary["target"],
        "reads_running_balance": summary["reads_running_balance"],
    } == {
        key: executable[key]
        for key in ("label", "operation", "target", "reads_running_balance")
    }


def test_implicit_balance_metadata_keeps_the_charge_operand_tree() -> None:
    """Charge still appends its target state because its shape consumes it."""
    summary, executable = _movement_records("charge", "amount")

    assert summary["reads_running_balance"] is True
    assert executable["reads_running_balance"] is True
    assert executable["operands"] == [
        {"op": "col", "name": "amount"},
        {"op": "state", "name": "av@eop"},
    ]


def test_a_state_carries_the_value_it_opens_from() -> None:
    """Where the recursion starts is half of what makes it reproducible."""
    _, compilation = _the_multistate_ratchet_pattern()

    assert compilation["states"] == [
        {"name": "account_value", "init": {"op": "col", "name": "av_init"}},
        {"name": "benefit_base", "init": {"op": "col", "name": "gmdb_init"}},
    ]


def test_an_opening_value_worked_out_first_travels_as_its_column() -> None:
    """A loaded premium opens the fund as the column it was worked out into.

    The arithmetic is on that column's own line, where the record states it
    in the tree's terms; the machine reads one column, and says so.
    """
    _, compilation = _the_loaded_opening_value_pattern()
    (fund,) = compilation["states"]

    assert fund["init"] == {"op": "col", "name": "av_open"}


def test_an_expression_the_tree_did_not_build_reaches_no_machine() -> None:
    """An opening value, an operation and the boundary are all refused.

    An operation's expression and the stopping test go through the
    compiler's single-column check, and an opening value through the
    classifier the record reads it with; each refuses a compound expression,
    naming where it was. So "no part of a machine carries an engine-native
    node" is a property of the compiler rather than a reading of the
    machines above.
    """
    frame = ActuarialFrame(
        {
            "av_init": [100_000.0],
            "load": [0.95],
            "fund_return": [[0.01] * _PERIODS],
            "surrendered": [[False] * _PERIODS],
            "matured": [[False] * _PERIODS],
        }
    )
    frame = _timeline(frame)

    at_the_opening = frame.projection.rollforward(
        states={"fund_value": pl.col("av_init") * pl.col("load")}
    )
    at_the_opening["fund_value"].grow(frame["fund_return"], label="growth")
    with pytest.raises(
        NotImplementedError, match=r"opening value of state 'fund_value'"
    ):
        compile_rollforward(at_the_opening)

    on_an_operation = frame.projection.rollforward(
        states={"fund_value": frame["av_init"]}
    )
    on_an_operation["fund_value"].grow(
        pl.col("fund_return") * pl.col("load"), label="growth"
    )
    with pytest.raises(
        NotImplementedError, match=r"Grow\.rate is an expression over 2 of them"
    ):
        compile_rollforward(on_an_operation)

    on_the_boundary = frame.projection.rollforward(
        states={"fund_value": frame["av_init"]},
        contract_boundary=(pl.col("surrendered") | pl.col("matured")),
    )
    on_the_boundary["fund_value"].grow(frame["fund_return"], label="growth")
    with pytest.raises(
        NotImplementedError,
        match=r"contract_boundary is an expression over 2 of them",
    ):
        compile_rollforward(on_the_boundary)


def test_the_stopping_conditions_travel_with_the_machine() -> None:
    """A machine that stops and one that runs on are two different machines."""
    _, compilation = _the_loaded_opening_value_pattern()

    assert compilation["lapse_when_all_non_positive"] == ["fund_value"]
    assert compilation["contract_boundary"] == {"op": "col", "name": "surrendered"}


def test_two_machines_differing_only_in_a_rounding_precision_are_two_records() -> None:
    """Rounding inside the recursion compounds, so the precision is the model.

    Neither precision is an expression, so a record carrying only the
    operations' expressions would print these two identically while the
    compiler gives them two identities.
    """
    to_the_cent = _a_fund_rounded_to(2)
    to_the_pound = _a_fund_rounded_to(0)

    assert to_the_cent != to_the_pound
    assert to_the_cent["increments"][-1]["settings"] == {"decimals": 2}
    assert to_the_pound["increments"][-1]["settings"] == {"decimals": 0}


def test_an_optional_assumption_the_operation_was_not_given_is_stated_absent() -> None:
    """Operands are positional, so a missing one has to be named somewhere.

    The cost of insurance under the beginning-of-period convention takes no
    discount rate and no credited rate. Saying so is what stops a reader
    counting three operands and having to work out which three they are.
    """
    _, compilation = _the_multistate_ratchet_pattern()
    coi = _increment(compilation, "coi")

    assert coi["settings"] == {
        "nar_timing": "beginning_of_period",
        "coi_discount_rate": None,
        "credited_rate": None,
        "corridor_factor": None,
        "round_charge": None,
    }


def test_every_field_the_compiled_identity_covers_has_a_place_in_the_record() -> None:
    """The compiled identity is the published body, less its schedule, and only that.

    The guard that keeps the projection complete now holds by construction:
    the fingerprint is the section 12.3 recipe-grammar hash of the body the
    record carries, less the ``schedule`` member (spec 12.1), so a field folded
    into the identity with nowhere in this record to land cannot exist. It
    runs on a machine with a second batch axis so that every field is in the
    body with a value of its own. The schedule the machine runs on is in the
    record too, and is outside the identity: the fingerprint is the machine
    alone (spec 16).
    """
    frame, compilation = _the_loaded_opening_value_pattern(
        batch_axes=("policy", "scenario")
    )
    ((_, fingerprint, held),) = compilations_in(fold(frame))
    body = machine_body(held.ir)
    compiled = artefacts.rollforward_for(fingerprint, body["schedule"])

    assert compiled.canonical_form() == {
        key: value for key, value in compilation.items() if key != "schedule"
    }
    assert compiled.canonical_form()["batch_axes"] == ["policy", "scenario"]
    assert "schedule" in compilation
    assert compiled_identity(body) == fingerprint == compiled.fingerprint()


# --- where the machine rides: on its own node, in every profile --------------
#
# The shipped single-state fund pattern, exported as ``gspio audit export``
# exports it. A reviewer holding the audit file is the reader the identity is
# for: the machine is hashed into the ``rollforward:`` id, so a file that can
# recompute that id has to carry what it is a hash of.

_PATTERNS = Path(gaspatchio.__file__).parent / "tutorials/patterns/rollforward-patterns"
_FUND = _PATTERNS / "01_single_state_fund.py"
_FUND_POINTS = _PATTERNS / "01_model_points.parquet"

# The fund's identities as they stood before the machine moved onto its node.
# The move relocates the body byte for byte, and the compiled fingerprint is a
# hash of that body, so neither the node's id nor the model's fingerprint has
# any reason to change; a change here is a reshaped body, not a relocated one.
_FUND_COMPILATION_ID = "rollforward:8aca2606070b"
_FUND_GRAPH_FINGERPRINT = (
    "sha256:4fd738969520c067f80d69474ef2e848bb5950ddefadde1c7843ae2ce7e48c98"
)


def _fund_document(profile: str) -> dict[str, Any]:
    """Export the shipped fund pattern in ``profile``, in this process."""
    book = pl.read_parquet(_FUND_POINTS)
    spec = importlib.util.spec_from_file_location("single_state_fund", _FUND)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    frame = module.main(ActuarialFrame(book))
    document: dict[str, Any] = json.loads(
        GraphExporter(frame, data_columns=book.columns).export(profile=profile)
    )
    document["_compiled"] = [
        machine_body(compiled.ir) for _, _, compiled in compilations_in(fold(frame))
    ]
    return document


def _compilation_node(document: dict[str, Any]) -> dict[str, Any]:
    """Return the one compiled rollforward a document holds."""
    (node,) = [node for node in document["nodes"] if node["kind"] == "rollforward"]
    return node


def _sealed(document: dict[str, Any]) -> dict[str, Any]:
    """Return ``document`` sealed again over what it now says."""
    document.pop("_compiled", None)
    document.pop(DOCUMENT_DIGEST_FIELD, None)
    document[DOCUMENT_DIGEST_FIELD] = document_digest_of(document)
    return document


def test_the_audit_profile_carries_the_body() -> None:
    """The reviewer's file holds the machine its identity is a hash of."""
    document = _fund_document("audit")
    (compiled,) = document.pop("_compiled")

    assert _compilation_node(document)["rollforward"] == compiled
    assert document["facets"] == {}
    assert document["facets_used"] == ["gaspatchio_column_transformation"]


def test_executable_carries_it_once() -> None:
    """On the node and nowhere else: the recipe is written once."""
    document = _fund_document("executable")
    (compiled,) = document.pop("_compiled")

    assert _compilation_node(document)["rollforward"] == compiled
    assert document["facets"] == {}
    assert document["facets_used"] == ["gaspatchio_column_transformation"]
    # A member only the machine has, so its count is the count of machines.
    assert json.dumps(document).count('"lapse_when_all_non_positive"') == 1


def test_the_identity_is_recomputed_from_the_node_in_audit() -> None:
    """The body less its schedule hashes to the id, and to the call's fingerprint."""
    audit = _compilation_node(_fund_document("audit"))
    executable = _compilation_node(_fund_document("executable"))
    body = audit["rollforward"]
    without_schedule = {key: value for key, value in body.items() if key != "schedule"}

    taken = "sha256:" + hashlib.sha256(canonical_bytes(without_schedule)).hexdigest()

    assert taken == compiled_identity(body)
    assert audit["id"] == "rollforward:" + taken.removeprefix("sha256:")[:12]
    assert executable["expr"]["attrs"][ROLLFORWARD_FINGERPRINT_ATTR] == taken


def test_an_edited_body_fails_deep_validation_in_audit() -> None:
    """A relabelled movement, resealed, keeps every identity and is still refused."""
    document = _fund_document("audit")
    node = _compilation_node(document)
    node["rollforward"]["increments"][0]["label"] = "investment_return"
    document = _sealed(document)

    report = validate_artifact(document, deep=True)
    errors = [finding for finding in report.findings if finding.severity == "error"]

    assert not report.ok
    assert f"/nodes/{node['id']}/rollforward" in [finding.where for finding in errors]


def test_an_unreachable_compilation_leaves_no_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A machine compiled somewhere else is not named here with an empty body."""
    frame, _ = _the_multistate_ratchet_pattern()
    monkeypatch.setattr(artefacts, "_ROLLFORWARDS", {})

    document: dict[str, Any] = json.loads(GraphExporter(frame).export())
    node = _compilation_node(document)

    assert "rollforward" not in node
    assert validate_artifact(document).ok


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_a_node_without_its_machine_is_named_by_a_deep_reading(profile: str) -> None:
    """An identity read as published is said to be, not passed in silence."""
    document = _fund_document(profile)
    node = _compilation_node(document)
    del node["rollforward"]
    document = _sealed(document)

    report = validate_artifact(document, deep=True)
    named = [
        finding
        for finding in report.findings
        if "rollforward" in finding.where or "rollforward" in finding.message
    ]

    assert report.ok
    (warning,) = named
    assert warning.severity == "warning"
    assert warning.where == node["id"]
    assert "read as published rather than recomputed" in warning.message
    assert "out of reach of the process that wrote the file" in warning.message
    assert "export the model again" in warning.message


def _written_before_the_machine_rode_on_its_node(
    document: dict[str, Any],
) -> dict[str, Any]:
    """Return the document in the earlier shape: its machine in an envelope facet."""
    node = _compilation_node(document)
    body = node.pop("rollforward")
    fingerprint = node["expr"]["attrs"][ROLLFORWARD_FINGERPRINT_ATTR]
    document["facets"]["gaspatchio_rollforward_ir"] = {
        "_producer": "https://gaspatchio.dev/spec/graph-artifact/v0-preview.3",
        "_schemaURL": (
            "https://gaspatchio.dev/schemas/facets/"
            "gaspatchio_rollforward_ir-v0-preview.1.json"
        ),
        "compilations": {fingerprint: body},
    }
    document["facets_used"] = sorted(
        [*document["facets_used"], "gaspatchio_rollforward_ir"]
    )
    return document


@pytest.mark.parametrize("edited", [False, True], ids=["untouched", "floor-edited"])
def test_a_file_carrying_the_retired_facet_is_refused_by_name(*, edited: bool) -> None:
    """The reviewer's repro: an earlier executable, its floor edited and resealed.

    Nothing reads the facet now, so the edited machine was checked by
    nothing and the file came back conforming. It is refused, naming the
    facet and the move, whether or not anything in it was edited.
    """
    document = _written_before_the_machine_rode_on_its_node(
        _fund_document("executable")
    )
    if edited:
        (body,) = document["facets"]["gaspatchio_rollforward_ir"][
            "compilations"
        ].values()
        (floor,) = [i for i in body["increments"] if i["operation"] == "Floor"]
        floor["settings"]["value"] = 1e9
    document = _sealed(document)

    report = validate_artifact(document, deep=True)
    errors = [finding for finding in report.findings if finding.severity == "error"]

    assert not report.ok
    (refusal,) = errors
    assert refusal.where == "/facets/gaspatchio_rollforward_ir"
    assert "'gaspatchio_rollforward_ir'" in refusal.message
    assert "Export the model again with this gaspatchio" in refusal.message
    assert not any(
        f.severity == "warning" and "rollforward:" in f.where for f in report.findings
    )


@pytest.mark.parametrize(
    "init",
    [
        {"op": "lit", "value": True},
        {"op": "lit", "value": "1000"},
        {"op": "lit", "values": [1000.0]},
        {"op": "lit", "date": "2024-01-31"},
        {"op": "state", "name": "av@bop"},
    ],
    ids=["flag", "text", "values", "date", "running-value"],
)
def test_the_schema_holds_an_opening_to_a_column_or_one_number(
    init: dict[str, Any],
) -> None:
    """Section 16: a state opens at one column or at one finite number."""
    document = _fund_document("audit")
    _compilation_node(document)["rollforward"]["states"][0]["init"] = init
    document = _sealed(document)

    report = validate_artifact(document)

    assert any(
        finding.section == "schema"
        and finding.severity == "error"
        and "/rollforward/states/0/init" in finding.where
        for finding in report.findings
    ), [(f.section, f.where, f.message[:80]) for f in report.findings]


def test_the_schema_admits_an_opening_at_one_number() -> None:
    document = _fund_document("audit")
    _compilation_node(document)["rollforward"]["states"][0]["init"] = {
        "op": "lit",
        "value": 1000.0,
    }
    document = _sealed(document)

    report = validate_artifact(document)

    assert not [f for f in report.findings if f.section == "schema"]


def test_the_member_is_refused_off_a_rollforward_node() -> None:
    """A machine on a node whose kind does not claim one is a schema refusal."""
    document = _fund_document("audit")
    body = _compilation_node(document)["rollforward"]
    (line,) = [node for node in document["nodes"] if node["id"] == "av@1"]
    assert line["kind"] == "computed"
    line["rollforward"] = body
    document = _sealed(document)

    report = validate_artifact(document)

    assert not report.ok
    assert any(
        finding.section == "schema" and finding.severity == "error"
        for finding in report.findings
    )


def test_identities_did_not_move(tmp_path: Path) -> None:
    """The move relocates the body; no id and no model fingerprint moves with it."""
    for profile in ("audit", "executable"):
        out = tmp_path / f"fund.{profile}.json"
        result = CliRunner().invoke(
            app,
            [
                "audit",
                "export",
                str(_FUND),
                str(_FUND_POINTS),
                "-o",
                str(out),
                "--profile",
                profile,
            ],
        )
        assert result.exit_code == 0, result.output
        document: dict[str, Any] = json.loads(out.read_text())

        assert _compilation_node(document)["id"] == _FUND_COMPILATION_ID
        assert document["graph_fingerprint"] == _FUND_GRAPH_FINGERPRINT


# --- one node, one machine ---------------------------------------------------


def test_the_machine_is_the_one_its_node_names() -> None:
    """The body on a node hashes to that node's own id, not to a key beside it."""
    frame, _ = _the_multistate_ratchet_pattern()
    graph = fold(frame)
    (node,) = [n for n in graph.nodes.values() if n.kind is NodeType.ROLLFORWARD]

    body = rollforward_body_for(graph, node)

    assert body is not None
    assert node.id == f"rollforward:{compiled_identity(body)[7:19]}"


def test_a_model_with_no_state_machine_carries_nothing_to_say() -> None:
    """Nothing to say is not an empty machine, so no node carries one at all."""
    frame = ActuarialFrame({"sum_assured": [100.0], "death_rate": [0.01]})
    frame.death_claims = frame.sum_assured * frame.death_rate
    graph = fold(frame)

    assert all(
        rollforward_body_for(graph, node) is None for node in graph.nodes.values()
    )
    document: dict[str, Any] = json.loads(GraphExporter(frame).export())
    assert all("rollforward" not in node for node in document["nodes"])


def test_an_exported_executable_artifact_carries_the_machine_it_compiled() -> None:
    """The whole path, from a model with a state machine to the file itself.

    What a consumer opens is a file, and what it has to find there is the
    machine on the node its call names -- with the operations the machine
    applies and the configuration each one takes still on them.

    ``nar_timing`` is the sentence this record exists for: a cost of
    insurance struck on the balance the period opened at is a different
    charge from one struck after the period's credit, and a reader holding
    only the compiled fingerprint could not tell which one ran.
    """
    frame, _ = _the_multistate_ratchet_pattern()

    artifact: dict[str, Any] = json.loads(
        GraphExporter(frame).export(profile="executable")
    )

    (node,) = [n for n in artifact["nodes"] if n["kind"] == "rollforward"]
    machine = node["rollforward"]
    assert artifact["facets"] == {}
    assert artifact["facets_required"] == []
    assert node["expr"]["attrs"][ROLLFORWARD_FINGERPRINT_ATTR] == compiled_identity(
        machine
    )
    assert [increment["label"] for increment in machine["increments"]] == [
        "interest",
        "coi",
        "gmdb_ratchet",
    ]
    assert all("settings" in increment for increment in machine["increments"])
    assert machine["increments"][1]["settings"]["nar_timing"] == "beginning_of_period"


def test_both_profiles_carry_one_machine() -> None:
    """A reviewer and an engine read one body: a profile adds trees, not a recipe."""
    frame, _ = _the_multistate_ratchet_pattern()

    audit, executable = (
        json.loads(GraphExporter(frame).export(profile=profile))
        for profile in ("audit", "executable")
    )

    (in_audit,) = [n for n in audit["nodes"] if n["kind"] == "rollforward"]
    (in_executable,) = [n for n in executable["nodes"] if n["kind"] == "rollforward"]
    assert in_audit["rollforward"] == in_executable["rollforward"]
    assert "expr" not in in_audit


# --- the encoding both the body and the executable profile are written in -----


_EVERY_NODE_TYPE: list[OpNode] = [
    Col("sum_assured"),
    Lit(30),
    Lit(0.05),
    Lit(value=True),
    Lit("annuity"),
    Lit((0.0, 18.0, 65.0)),
    BinOp("mul", Col("sum_assured"), Col("death_rate")),
    Call("at_period", args=(Col("reserve"),), attrs=(("offset", -1),)),
    Call("rollforward", args=(), attrs=(("fingerprint", "sha256:7be2aa10"),)),
    WhenThen(Col("is_anniversary"), Col("step_up"), Lit(0.0)),
    State("account_value@eop"),
    EngineNative(engine="polars", text='[(col("a")) * (2.0)]', deps=("a",)),
]


@pytest.mark.parametrize("node", _EVERY_NODE_TYPE, ids=lambda node: type(node).__name__)
def test_a_tree_written_out_and_read_back_is_the_same_tree(node: OpNode) -> None:
    """Through JSON and back, including the identity the artifact stamps on it."""
    written = op_node_to_json(node)
    parsed = op_node_from_json(json.loads(json.dumps(written)))

    assert parsed == node
    assert op_node_to_json(parsed) == written
    assert local_fingerprint(parsed) == local_fingerprint(node)


def test_the_body_round_trips_to_the_same_canonical_bytes() -> None:
    """Parsing the file back gives the same trees, so the same identity."""
    _, compilation = _the_multistate_ratchet_pattern()

    for increment in compilation["increments"]:
        for operand in increment["operands"]:
            parsed = op_node_from_json(operand)
            assert op_node_to_json(parsed) == operand
            assert local_fingerprint(parsed) == local_fingerprint(
                op_node_from_json(op_node_to_json(parsed))
            )


def test_a_literal_band_and_one_boundary_of_it_are_two_documents() -> None:
    """The sequence form is named apart, so neither collapses into the other."""
    assert op_node_to_json(Lit((18.0,))) == {"op": "lit", "values": [18.0]}
    assert op_node_to_json(Lit(18.0)) == {"op": "lit", "value": 18.0}


def test_a_node_type_this_vocabulary_does_not_hold_is_refused() -> None:
    """Seven node types, and a document naming an eighth was written elsewhere.

    Matched on the offending name rather than on one of the seven: the
    refusal lists all seven, so ``engine_native`` is in every unknown-node
    message and would pass this whether or not the message named what it met.
    """
    with pytest.raises(ValueError, match="matrix"):
        op_node_from_json({"op": "matrix", "name": "x"})


@pytest.mark.parametrize(
    "tree",
    [
        pytest.param({"op": "time_in", "state": "disabled"}, id="time_in"),
        pytest.param({"op": "at_entry", "name": "age_at_claim"}, id="at_entry"),
    ],
)
def test_a_state_graph_leaf_in_a_node_tree_is_told_where_it_belongs(
    tree: dict[str, object],
) -> None:
    """A leaf section 17 defines is misplaced in a node's tree, not foreign to it.

    So the refusal names the leaf, the section and the payload it stands in,
    rather than sending the reader after a schema some other producer wrote.
    """
    with pytest.raises(ValueError, match=str(tree["op"])) as refused:
        op_node_from_json(tree)

    message = str(refused.value)
    assert "section 17" in message
    assert "state_graph payload" in message
    assert "different vocabulary" not in message


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"op": "lit", "value": 1, "values": [1]}, id="value and values"),
        pytest.param(
            {"op": "lit", "value": 1, "date": "2024-01-01"}, id="value and date"
        ),
        pytest.param(
            {"op": "lit", "values": [1], "date": "2024-01-01"}, id="values and date"
        ),
    ],
)
def test_a_literal_carrying_two_forms_at_once_is_refused(
    payload: dict[str, object],
) -> None:
    """One is a value, one a sequence and one a calendar day: exactly one.

    Any two of them together are two literals written as one node, and the
    document would have to be read by guessing which the producer meant.
    """
    with pytest.raises(ValueError, match="exactly one of"):
        op_node_from_json(payload)


def test_an_operator_outside_the_closed_vocabulary_is_refused() -> None:
    """Seven arithmetic, six comparison, two logical, and nothing else."""
    with pytest.raises(ValueError, match="closed"):
        op_node_from_json(
            {
                "op": "binop",
                "kind": "nand",
                "left": {"op": "col", "name": "a"},
                "right": {"op": "col", "name": "b"},
            }
        )


def test_a_declared_read_that_is_not_a_column_name_is_refused() -> None:
    """The refusal names ``deps``, the field a reader has to go and fix."""
    with pytest.raises(TypeError, match="'deps' carries 3"):
        op_node_from_json(
            {
                "op": "engine_native",
                "engine": "polars",
                "text": 'col("a") * 2.0',
                "deps": [3],
            }
        )


def test_a_call_configured_twice_over_is_refused_rather_than_half_written() -> None:
    """A JSON object holds a key once, so the second would displace the first."""
    with pytest.raises(ValueError, match="twice"):
        op_node_to_json(
            Call("at_period", args=(), attrs=(("offset", -1), ("offset", 1)))
        )
