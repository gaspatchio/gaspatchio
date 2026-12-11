# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A start per policy, and a count of the lives making a move (sections 17.1, 17.3).

A read of a product may take each policy's start off a column, ``given=
af["status"]`` beside the starts the line lists, rather than start every life
in one state. Each policy's answer is then the answer a read naming its own
start gives it: these tests hold every door to the core's own run, and the
column form to the literal form picked row by row, on this engine.

``g.movements`` reads the lives making a move as a count, which is, to the
bit, what a stream paying 1 on the same moves answers through
``g.cashflow``. The models are exported with the core's own ``gspio audit
export --profile executable`` and the references taken with ``gspio run
--every-node``, the way :mod:`tests.test_state_graph_doors` takes them.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import polars as pl
import pytest

import gaspatchio_jax  # noqa: F401 -- turns on 64-bit doubles
from gaspatchio.engines import engine_named
from gaspatchio.engines.compare import compare_results
from gaspatchio.engines.protocol import FrameSink, read_manifest
from tests import test_state_graph_doors as doors
from tests.test_state_graph_doors import (
    BAND,
    BOOK,
    _exported,
    _inspected,
    _reference,
    _refused,
)


@pytest.fixture(autouse=True)
def _core(monkeypatch: pytest.MonkeyPatch) -> None:
    """Export through another checkout's core ``gspio`` where one is named.

    The core venv beside this engine is the default, as for every other
    test here; ``GASPATCHIO_CORE_GSPIO`` names a ``gspio`` that runs this
    tree's core where that venv is not there, as in a worktree.
    """
    named = os.environ.get("GASPATCHIO_CORE_GSPIO")
    if named:
        monkeypatch.setattr(doors, "CORE_GSPIO", Path(named))


# Two policies active at valuation, two on claim: the claims carry their
# periods on claim and their age at claim, the active lives carry neither.
GAPPED: dict[str, list[Any]] = {
    **BOOK,
    "status": ["active", "disabled", "active", "disabled"],
    "months_on_claim": [None, 3, None, 2],
    "age_at_claim": [None, 50.0, None, 45.0],
}

COLUMN = (
    'given=af["status"], starts=["active", "disabled"], '
    'time_in=af.months_on_claim, entry={"age_at_claim": af.age_at_claim}'
)
LITERAL = {
    "active": 'given="active"',
    "disabled": (
        'given="disabled", time_in=af.months_on_claim, '
        'entry={"age_at_claim": af.age_at_claim}'
    ),
    "dead": 'given="dead"',
}

# Each door, written with the start it is valued from in place of {start}.
LINES: dict[str, str] = {
    "occupancy": 'g.occupancy(af, state="disabled", {start})',
    "cashflow": 'g.cashflow(af, "benefit", {start})',
    "held": (
        'g.held_reserve(af, state="disabled", discount=af.valuation_rate, {start})'
    ),
    "value0": "g.reserve(af, discount=0.04, {start})",
    "movements": 'g.movements(af, "active", "disabled", {start})',
    "movements-into": 'g.movements(af, "*", "dead", {start})',
    "movements-out-of": 'g.movements(af, "disabled", "*", {start})',
}


def _body(lines: dict[str, str]) -> str:
    """Return a model body assigning each line to its column."""
    assigned = "".join(f"    af.{name} = {line}\n" for name, line in lines.items())
    return f"\n    af, g = product(af)\n{assigned}    return af\n"


def _column(name: str) -> str:
    """Return a door's name as a column of the model."""
    return name.replace("-", "_")


def _agrees_with_the_core(
    body: str, book: dict[str, list[Any]], workspace: Path
) -> None:
    """Hold every line of one model to the core's own every-node run."""
    artifact, frame, model, points = _exported(body, workspace, book)
    reference = _reference(model, points, workspace)
    result = engine_named("jax").run(artifact, frame, FrameSink(), every_node=True)
    report = compare_results(
        artifact,
        pl.read_parquet(reference),
        result.columns,
        before_manifest=read_manifest(reference),
        after_manifest=result.manifest,
    )
    assert report.missing == ()
    assert report.same_inputs
    disagreeing = [one for one in report.lines if one.verdict != "agree"]
    assert report.verdict == "agree", disagreeing
    measured = [one for one in report.lines if one.max_ratio is not None]
    at = max(measured, key=lambda one: one.max_ratio or 0.0)
    print(  # noqa: T201 -- the measurement is the point of this test
        f"{len(report.lines)} lines, worst ratio {at.max_ratio or 0.0:.6e} "
        f"at {at.node_id}"
    )


def _gap(got: list[Any], wanted: list[Any]) -> float:
    """Return the largest gap between two columns, policy by policy, period by period.

    This engine is held to the core within ``BAND`` everywhere, not to the
    bit: its rounding follows the shapes of the batch it folds, and a literal
    read's answer moves by an ulp when another policy's unused seed does. So
    the column form is held to the literal form within the band, as the
    literal form is held to the core.
    """
    assert len(got) == len(wanted)
    worst = 0.0
    for one, other in zip(got, wanted, strict=True):
        ones = one if isinstance(one, list) else [one]
        others = other if isinstance(other, list) else [other]
        assert len(ones) == len(others)
        for a, b in zip(ones, others, strict=True):
            assert (a is None) == (b is None)
            if a is not None:
                worst = max(worst, abs(a - b))
    return worst


@pytest.mark.parametrize("door", list(LINES))
def test_each_door_read_off_a_start_column_agrees_with_the_core(
    door: str, tmp_path: Path
) -> None:
    """Each policy valued from its own start, the active lives seeded with nothing."""
    line = LINES[door].format(start=COLUMN)
    _agrees_with_the_core(_body({"line": line}), GAPPED, tmp_path)


@pytest.mark.parametrize("door", ["movements", "movements-into", "movements-out-of"])
def test_a_count_naming_one_start_agrees_with_the_core(
    door: str, tmp_path: Path
) -> None:
    line = LINES[door].format(start=LITERAL["active"])
    _agrees_with_the_core(_body({"line": line}), BOOK, tmp_path)


# Every policy carries a seed, so each literal read can be run on every row;
# the column picks a start per policy, among three, one with no clock.
FILLED: dict[str, list[Any]] = {
    **BOOK,
    "status": ["active", "disabled", "dead", "disabled"],
    "months_on_claim": [0, 3, 5, 2],
    "age_at_claim": [40.0, 50.0, 61.0, 45.0],
}
THREE = (
    'given=af["status"], starts=["active", "disabled", "dead"], '
    'time_in=af.months_on_claim, entry={"age_at_claim": af.age_at_claim}'
)


@pytest.mark.parametrize("door", list(LINES))
def test_the_column_form_is_the_literal_form_picked_policy_by_policy(
    door: str, tmp_path: Path
) -> None:
    """Each policy's answer is its own start's, on this engine, within its band.

    One door at a time, beside its three literal forms: each model then
    holds the six folds of one door, as a model valuing a book this way does.
    """
    name = _column(door)
    lines = {f"{name}_col": LINES[door].format(start=THREE)}
    for start, written in LITERAL.items():
        lines[f"{name}_{start}"] = LINES[door].format(start=written)
    artifact, frame, _model, _points = _exported(_body(lines), tmp_path, FILLED)
    columns = engine_named("jax").run(artifact, frame, FrameSink()).columns
    picked = [
        columns[f"{name}_{start}"][row] for row, start in enumerate(FILLED["status"])
    ]
    got = columns[f"{name}_col"].to_list()
    wanted = [one.to_list() if isinstance(one, pl.Series) else one for one in picked]
    gap = _gap(got, wanted)
    print(f"{door}: largest gap to the literal form {gap:.3e}")  # noqa: T201 -- the measurement
    assert gap <= BAND, (door, gap)


def test_a_seed_a_policy_s_start_does_not_read_is_not_read(tmp_path: Path) -> None:
    """The active lives' seeds may be anything, or nothing: the answer is one."""
    lines = {_column(door): line.format(start=COLUMN) for door, line in LINES.items()}
    artifact, _frame, _model, _points = _exported(_body(lines), tmp_path, GAPPED)
    filled = {
        **GAPPED,
        "months_on_claim": [7, 3, 1000, 2],
        "age_at_claim": [-5.0, 50.0, 1e300, 45.0],
    }
    gapped = engine_named("jax").run(artifact, pl.DataFrame(GAPPED), FrameSink())
    other = engine_named("jax").run(artifact, pl.DataFrame(filled), FrameSink())
    for door in LINES:
        name = _column(door)
        gap = _gap(gapped.columns[name].to_list(), other.columns[name].to_list())
        print(f"{door}: largest gap across the seeds {gap:.3e}")  # noqa: T201 -- the measurement
        assert gap <= BAND, (door, gap)


def test_a_count_is_a_unit_stream_s_cash_to_the_bit(tmp_path: Path) -> None:
    """``g.movements`` is ``g.cashflow`` of a stream paying 1 on the same moves."""
    moves = {
        "into_dead": ('"*", "dead"', '("*", "dead")'),
        "new_claims": ('"active", "disabled"', '("active", "disabled")'),
        "out_of_claim": ('"disabled", "*"', '("disabled", "*")'),
    }
    pays = "".join(
        f'    g.pays(1.0, on={pair}, name="{name}")\n'
        for name, (_args, pair) in moves.items()
    )
    lines = {}
    for name, (args, _pair) in moves.items():
        lines[f"{name}_count"] = f"g.movements(af, {args}, {COLUMN})"
        lines[f"{name}_cash"] = f'g.cashflow(af, "{name}", {COLUMN})'
    assigned = "".join(f"    af.{name} = {line}\n" for name, line in lines.items())
    body = f"\n    af, g = product(af)\n{pays}{assigned}    return af\n"
    artifact, frame, _model, _points = _exported(body, tmp_path, GAPPED)
    columns = engine_named("jax").run(artifact, frame, FrameSink()).columns
    for name in moves:
        count = columns[f"{name}_count"].to_list()
        assert count == columns[f"{name}_cash"].to_list(), name
        assert any(value != 0.0 for row in count for value in row), name


# The refusals a book can only show at run time, each with its count.
OCCUPANCY = _body({"line": LINES["occupancy"].format(start=COLUMN)})


@pytest.mark.parametrize(
    ("edit", "check", "said", "count"),
    [
        (
            {"status": [None, "disabled", None, "disabled"]},
            "state_graph.start_missing",
            "given=af.status, starts=['active', 'disabled']",
            2,
        ),
        (
            {"status": ["active", "disabled", "actve", "disabled"]},
            "state_graph.start_unknown",
            "the states of 'ip' are 'active', 'disabled', 'dead'",
            1,
        ),
        (
            {"status": ["active", "dead", "active", "dead"]},
            "state_graph.start_unlisted",
            "starts=['active', 'disabled'] does not list 'dead'",
            2,
        ),
        (
            {"months_on_claim": [None, None, None, 2]},
            "state_graph.start_seed",
            "time_in=af.months_on_claim of the policies starting in 'disabled'",
            1,
        ),
        (
            {"age_at_claim": [None, 50.0, None, None]},
            "state_graph.start_seed",
            "entry= 'age_at_claim' of the policies starting in 'disabled'",
            1,
        ),
    ],
    ids=[
        "a-null-start",
        "a-start-naming-no-state",
        "a-start-the-line-does-not-list",
        "a-claim-with-no-periods-on-claim",
        "a-claim-with-no-age-at-claim",
    ],
)
def test_a_start_no_fold_can_value_is_refused_with_its_count(
    edit: dict[str, list[Any]],
    check: str,
    said: str,
    count: int,
    tmp_path: Path,
) -> None:
    rendered = _refused(OCCUPANCY, GAPPED, {**GAPPED, **edit}, tmp_path)
    line = next(one for one in rendered.splitlines() if check in one)
    assert said in line, rendered
    assert f" · {count} · " in line, rendered


def _door_node(artifact: dict[str, Any]) -> dict[str, Any]:
    """Return the one line of a document that reads its product."""
    return next(
        node
        for node in artifact["nodes"]
        if node["kind"] == "computed"
        and str((node.get("expr") or {}).get("name", "")).startswith("state_graph.")
    )


def _a_move_not_made(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["attrs"].update({"src": "dead", "dst": "active"})


def _every_move(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["attrs"].update({"src": "*", "dst": "*"})


def _a_start_not_declared(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["args"][1]["values"] = ["active", "nowhere"]


def _no_list_of_starts(artifact: dict[str, Any]) -> None:
    del _door_node(artifact)["expr"]["args"][1]


def _a_start_listed_twice(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["args"][1]["values"] = ["active", "active"]


def _given_beside_a_list(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["attrs"]["given"] = "active"


def _a_seed_short(artifact: dict[str, Any]) -> None:
    _door_node(artifact)["expr"]["args"].pop()


@pytest.mark.parametrize(
    ("edit", "sentence", "clause"),
    [
        (_a_move_not_made, "does not make", "17.3"),
        (_every_move, "does not make", "17.3"),
        (_a_start_not_declared, "not each a state", "17.1"),
        (_no_list_of_starts, "no list of starts", "17.1"),
        (_a_start_listed_twice, "not each a state", "17.1"),
        (_given_beside_a_list, "carries the list of starts", "17.1"),
        (_a_seed_short, "carries 3 operands", "17.1"),
    ],
    ids=[
        "a-move-the-product-does-not-make",
        "a-wildcard-on-both-sides",
        "a-listed-start-not-declared",
        "no-list-of-starts",
        "a-start-listed-twice",
        "given-beside-a-list-of-starts",
        "a-seed-short",
    ],
)
def test_a_count_or_a_start_written_by_hand_is_refused_at_inspection(
    edit: Any,  # noqa: ANN401 -- a callable taking the document
    sentence: str,
    clause: str,
    tmp_path: Path,
) -> None:
    body = _body({"line": LINES["movements"].format(start=COLUMN)})
    artifact, _frame, _model, _points = _exported(body, tmp_path, GAPPED)
    artifact = json.loads(json.dumps(artifact))
    edit(artifact)
    findings = _inspected(artifact)
    assert any(sentence in one.what and one.clause == clause for one in findings), (
        findings
    )
