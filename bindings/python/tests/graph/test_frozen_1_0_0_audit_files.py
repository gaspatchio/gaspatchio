# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Every 1.x build reads and verifies an audit file written by 1.0.0.

The audit-file format is marked ``v0-preview`` and stays so through 1.x: its
fields may grow and its rules may tighten. One promise is made about it all
the same, and this module holds it. An audit file gaspatchio 1.0.0 wrote is
still read, still validates, and still verifies against the files it records,
on every later 1.x build.

The evidence is ``frozen_1_0_0/``: a handful of small models, each with its
policy data, its tables, and the audit and results files 1.0.0 wrote for it,
listed with their sha256 in ``MANIFEST.json``. ``make_frozen.py`` wrote them
once and refuses to write them again.

What a failure here means: a later build cannot read, validate or verify a
file 1.0.0 wrote, so it breaks the 1.0 compatibility promise. The fix is in
the build, never in the fixtures -- a fixture edited or regenerated to make
this pass would hold the build to nothing. Changing the promise itself is the
maintainer's decision, not a test edit.

``verify --model`` rebuilds each model's graph from the files in hand and
compares its fingerprint with the one recorded, so the promise covers the
graph fingerprint too: a 1.x change to how a model is fingerprinted fails
here, and needs that same decision.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.frame.graph import validate_artifact
from gaspatchio.graph import read_artifact

FROZEN = Path(__file__).resolve().parent / "frozen_1_0_0"
MANIFEST: dict[str, Any] = json.loads(
    (FROZEN / "MANIFEST.json").read_text(encoding="utf-8")
)
CASES: dict[str, dict[str, Any]] = MANIFEST["cases"]

# The version the promise is about. Written out rather than read from the
# manifest, so that a manifest naming another version fails instead of
# quietly moving what the promise covers.
PROMISED = "1.0.0"

runner = CliRunner()


def _sha256(path: Path) -> str:
    """Return a file's sha256, hex."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _audit_of(case: str) -> Path:
    """Return the frozen audit file of one case."""
    return FROZEN / case / CASES[case]["audit"]


# --- the fixtures are the bytes 1.0.0 wrote ---------------------------------------


def test_the_set_was_written_by_1_0_0() -> None:
    assert MANIFEST["written_by"] == {"gaspatchio": PROMISED}


@pytest.mark.parametrize("name", sorted(MANIFEST["files"]))
def test_each_frozen_file_is_byte_for_byte_as_written(name: str) -> None:
    """A file that moved is no longer what 1.0.0 wrote; restore it, never re-hash it."""
    assert _sha256(FROZEN / name) == MANIFEST["files"][name], name


@pytest.mark.parametrize("case", sorted(CASES))
def test_every_file_a_case_names_is_in_the_manifest(case: str) -> None:
    entry = CASES[case]
    named = [
        entry[key]
        for key in ("model", "model_points", "audit", "results", "scenarios")
        if entry[key] is not None
    ]

    assert all(f"{case}/{name}" in MANIFEST["files"] for name in named), named


@pytest.mark.parametrize("case", sorted(CASES))
def test_each_audit_file_names_1_0_0_as_its_producer(case: str) -> None:
    document = json.loads(_audit_of(case).read_text(encoding="utf-8"))

    assert document["producer"]["name"] == "gaspatchio"
    assert document["producer"]["version"] == PROMISED
    assert document["profile"] == CASES[case]["profile"]


# --- this build reads them ---------------------------------------------------------


@pytest.mark.parametrize("case", sorted(CASES))
def test_this_build_reads_each_file_and_traces_a_result_column(case: str) -> None:
    column = CASES[case]["column"]
    document = read_artifact(_audit_of(case))

    traced = document.trace(column)
    own = document.latest(column)

    assert traced[-1] == own
    assert len(traced) > 1
    assert set(document.precedents(column)) <= set(traced)


@pytest.mark.parametrize("case", sorted(CASES))
def test_this_build_answers_what_nothing_reads(case: str) -> None:
    """The result column is read by nothing, so it is the reader's to keep."""
    column = CASES[case]["column"]
    document = read_artifact(_audit_of(case))

    kept = document.unused(keep=[column])

    assert document.latest(column) in kept.kept


# --- this build validates them -----------------------------------------------------


@pytest.mark.parametrize("case", sorted(CASES))
def test_each_file_validates_deep(case: str) -> None:
    """Deep recomputes the file's own digests rather than reading them."""
    report = validate_artifact(_audit_of(case), deep=True)

    assert report.ok, report


# --- this build verifies them against the files they record ------------------------


def _verify_options(case: str, folder: Path) -> list[str]:
    """Return ``gspio audit verify``'s options for one case's copied folder."""
    entry = CASES[case]
    options = [
        str(folder / entry["audit"]),
        "--model",
        str(folder / entry["model"]),
        "--model-points",
        str(folder / entry["model_points"]),
        "--results",
        str(folder / entry["results"]),
        "--json",
    ]
    if entry["assumptions"] is not None:
        options += ["--assumptions", str(folder / entry["assumptions"])]
    if entry["scenarios"] is not None:
        options += ["--scenarios", str(folder / entry["scenarios"])]
    return options


@pytest.mark.parametrize("case", sorted(CASES))
def test_each_file_verifies_against_the_files_it_records(
    case: str, tmp_path: Path
) -> None:
    """Every check asked agrees: exit 0, and the deciding lines say ``agree``.

    Run over a copy, so that nothing verify or the rebuilt model writes can
    land in the frozen folder.
    """
    folder = tmp_path / case
    shutil.copytree(FROZEN / case, folder, ignore=shutil.ignore_patterns("__pycache__"))

    result = runner.invoke(app, ["audit", "verify", *_verify_options(case, folder)])

    assert result.exit_code == 0, result.output
    # One check name can carry several lines -- one per assumption table --
    # so each name keeps every outcome it was given.
    outcomes: dict[str, list[str]] = {}
    for check in json.loads(result.stdout)["checks"]:
        outcomes.setdefault(check["name"], []).append(check["outcome"])
    deciding = ["seal", "results", "book", "source_sha", "modules", "graph", "holes"]
    if CASES[case]["scenarios"] is not None:
        deciding.append("scenarios")
    assert {name: outcomes.get(name) for name in deciding} == {
        name: ["agree"] for name in deciding
    }, outcomes
    if CASES[case]["assumptions"] is not None:
        # Every table the audit file records as read from a file agrees. A
        # table it records no file for -- a scenario plan's stacked shock is
        # one -- has nothing to be held against and is not asked; the graph
        # line above is what holds that table's file.
        document = json.loads((folder / CASES[case]["audit"]).read_text("utf-8"))
        from_files = [
            entry for entry in document["assumptions"] if entry.get("source_file")
        ]
        tables = outcomes["assumptions"]
        assert tables.count("agree") >= len(from_files), outcomes
        assert set(tables) <= {"agree", "not_asked"}, outcomes
