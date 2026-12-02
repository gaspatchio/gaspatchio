# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# The fixtures are test_cli_output_option's, imported by name, so each test
# naming one as a parameter is pytest's injection rather than a redefinition.
# ruff: noqa: F811

"""Under ``--json`` stdout is one document whatever happens (GSP-264).

An agent reads a command's stdout as JSON and branches on its exit status. A
refusal, a model that raised, a usage error Click caught before the command
body ran, and a command that fails with a traceback each used to leave either
nothing on stdout or a document indistinguishable from success. Every outcome
now answers with one document: on a non-zero status it states ``status`` and
``error``, the sentences said on stderr, beside whatever the command had
reached; on status 0 it is the command's document as before.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from gaspatchio import cli
from gaspatchio._cli_contract import Status
from gaspatchio.api.client import APIConnectionError
from gaspatchio.cli import app
from gaspatchio.frame.graph.html_export import ViewerNotInstalledError
from tests.test_cli_artifact import _stored, _valuation
from tests.test_cli_output_option import made  # noqa: F401 -- the fixture, by name

runner = CliRunner()

_BINDINGS = Path(__file__).resolve().parents[1]


def _one_document(stdout: str) -> dict[str, Any]:
    """Return stdout read as exactly one JSON object, or fail."""
    document = json.loads(stdout)
    assert isinstance(document, dict), stdout
    return document


def _refused(stdout: str, status: int) -> dict[str, Any]:
    """Return the one document, having checked it states the status and why."""
    document = _one_document(stdout)
    assert document["status"] == status, document
    assert document["error"], document
    assert all(isinstance(line, str) for line in document["error"])
    return document


def _said(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def _model(f: dict[str, Path]) -> list[str]:
    return [str(f["model"]), str(f["book"])]


@pytest.fixture
def bad_model(tmp_path: Path) -> Path:
    model = tmp_path / "bad.py"
    model.write_text(
        "def main(af, params=None):\n"
        "    print('about to fail')\n"
        "    raise ValueError('boom in model')\n"
    )
    return model


# --- a refusal inside the command's own answer -----------------------------


def test_run_policies_naming_several_states_the_refusal(
    made: dict[str, Path],
) -> None:
    result = runner.invoke(app, ["run", *_model(made), "--policies", ":2", "--json"])

    assert result.exit_code == Status.NO_ANSWER, result.output
    document = _refused(result.stdout, Status.NO_ANSWER)
    assert "names 2 policies" in _said(document["error"])
    assert document["model"] == str(made["model"])


def test_run_policies_naming_nothing_states_status_3(made: dict[str, Path]) -> None:
    result = runner.invoke(app, ["run", *_model(made), "--policies", "Z", "--json"])

    assert result.exit_code == Status.NOTHING_SELECTED, result.output
    document = _refused(result.stdout, Status.NOTHING_SELECTED)
    assert "Policy 'Z' is not in the book" in _said(document["error"])


def test_a_model_that_raised_states_the_failure(
    made: dict[str, Path], bad_model: Path
) -> None:
    result = runner.invoke(app, ["run", str(bad_model), str(made["book"]), "--json"])

    assert result.exit_code == Status.FINDING, result.output
    document = _refused(result.stdout, Status.FINDING)
    assert "boom in model" in _said(document["error"])


def test_a_usage_error_inside_the_command_body_is_one_document(
    made: dict[str, Path],
) -> None:
    result = runner.invoke(app, ["run", *_model(made), "--batch-size", "2", "--json"])

    assert result.exit_code == Status.NO_ANSWER, result.output
    document = _refused(result.stdout, Status.NO_ANSWER)
    assert "--batch-size" in _said(document["error"])


def test_an_option_clash_is_one_document(made: dict[str, Path], tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "run",
            *_model(made),
            "--every-node",
            "--batch-size",
            "2",
            "-o",
            str(tmp_path / "r.parquet"),
            "-j",
        ],
    )

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "--every-node" in _said(_refused(result.stdout, Status.NO_ANSWER)["error"])


def test_audit_export_naming_nothing_states_status_3(
    made: dict[str, Path], tmp_path: Path
) -> None:
    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            *_model(made),
            "-o",
            str(tmp_path / "a.json"),
            "--policies",
            "ZZ",
            "--json",
        ],
    )

    assert result.exit_code == Status.NOTHING_SELECTED, result.output
    _refused(result.stdout, Status.NOTHING_SELECTED)


def test_success_states_no_status(made: dict[str, Path]) -> None:
    result = runner.invoke(app, ["run", *_model(made), "--json"])

    assert result.exit_code == 0, result.output
    document = _one_document(result.stdout)
    assert "status" not in document
    assert "error" not in document


# --- a usage error Click catches before the command body runs ---------------


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "no_such_model.py", "no_such_book.parquet"],
        ["run", "--no-such-flag", "m.py", "d.parquet"],
        ["audit", "validate", "no_such.json"],
        ["audit", "trace"],
        ["describe", "no_such.parquet"],
        ["tutorial", "check", "level-9"],
        ["knowledge", "csm", "eu"],
        ["run-model", "m.py", "d.parquet"],
        ["audit", "no-such-question", "a.json"],
    ],
    ids=[
        "missing model",
        "unknown option",
        "missing audit file",
        "missing argument",
        "missing data file",
        "unknown tutorial",
        "extra argument",
        "an old name",
        "unknown subcommand",
    ],
)
@pytest.mark.parametrize("flag", ["--json", "-j"])
def test_a_usage_error_is_one_document(argv: list[str], flag: str) -> None:
    result = runner.invoke(app, [*argv, flag])

    assert result.exit_code == Status.NO_ANSWER, result.output
    _refused(result.stdout, Status.NO_ANSWER)


# --- commands that do not answer through the shared helper -------------------


@pytest.mark.parametrize(
    ("command", "method"),
    [(["docs", "q"], "search_docs"), (["knowledge", "q"], "search_knowledge")],
    ids=["docs", "knowledge"],
)
def test_a_service_out_of_reach_is_one_document(
    command: list[str], method: str
) -> None:
    client = MagicMock()
    getattr(client, method).side_effect = APIConnectionError("API unavailable")

    with patch("gaspatchio.cli.KnowledgeAPIClient", return_value=client):
        result = runner.invoke(app, [*command, "--json"])

    assert result.exit_code == Status.NO_ANSWER, result.output
    document = _refused(result.stdout, Status.NO_ANSWER)
    assert "API unavailable" in _said(document["error"])


def test_a_report_with_a_finding_states_its_status_beside_its_own_fields(
    tmp_path: Path,
) -> None:
    before = _stored(tmp_path / "before.json", _valuation())
    after = _stored(tmp_path / "after.json", _valuation(rate=0.002))

    result = runner.invoke(app, ["audit", "diff", str(before), str(after), "--json"])

    assert result.exit_code == Status.FINDING, result.output
    stated = _one_document(result.stdout)
    assert stated["status"] == Status.FINDING
    assert "drift" in stated
    assert "error" in stated


def test_a_command_that_fails_with_a_traceback_is_one_document(
    made: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*_args: object, **_kwargs: object) -> None:
        msg = "something nobody foresaw"
        raise RuntimeError(msg)

    monkeypatch.setattr(cli, "build_describe_response", fails)

    result = runner.invoke(app, ["describe", str(made["book"]), "--json"])

    assert result.exit_code == 1
    document = _refused(result.stdout, 1)
    assert "something nobody foresaw" in _said(document["error"])


def test_a_traceback_inside_the_shared_answer_keeps_what_was_reached(
    made: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*_args: object, **_kwargs: object) -> None:
        msg = "something nobody foresaw"
        raise RuntimeError(msg)

    monkeypatch.setattr(cli, "run_model_func", fails)

    result = runner.invoke(app, ["run", *_model(made), "--json"])

    assert result.exit_code == 1
    document = _refused(result.stdout, 1)
    assert document["model"] == str(made["model"])
    assert "something nobody foresaw" in _said(document["error"])


# --- what was written before a later step failed ---------------------------


def test_audit_export_states_the_audit_file_it_wrote_before_the_page_failed(
    made: dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_viewer(*_args: object, **_kwargs: object) -> str:
        msg = 'the page needs the viewer extra: pip install "gaspatchio[viewer]".'
        raise ViewerNotInstalledError(msg)

    monkeypatch.setattr(cli, "render_html", no_viewer)
    written = tmp_path / "e.json"

    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            *_model(made),
            "-o",
            str(written),
            "--html",
            str(tmp_path / "e.html"),
            "--json",
        ],
    )

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert written.is_file()
    document = _refused(result.stdout, Status.NO_ANSWER)
    assert document["output"] == str(written)
    assert document["nodes"] > 0
    assert document["html"] is None


# --- in a process of its own --------------------------------------------------


def _in_a_process(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(_BINDINGS), environment.get("PYTHONPATH", "")]
    ).rstrip(os.pathsep)
    return subprocess.run(  # noqa: S603 -- this interpreter, a fixed argument list
        [sys.executable, "-m", "gaspatchio.cli", *argv],
        capture_output=True,
        text=True,
        cwd=cwd,
        env=environment,
        check=False,
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "{model}", "{book}", "--batch-size", "2", "--json"],
        ["run", "{bad}", "{book}", "--json"],
        ["tutorial", "check", "level-9", "--json"],
    ],
    ids=["usage error", "model raised", "unknown tutorial"],
)
def test_one_document_in_a_process(
    made: dict[str, Path], bad_model: Path, tmp_path: Path, argv: list[str]
) -> None:
    files = {"model": made["model"], "book": made["book"], "bad": bad_model}

    finished = _in_a_process([a.format(**files) for a in argv], tmp_path)

    assert finished.returncode != 0, finished.stdout
    _refused(finished.stdout, finished.returncode)


def test_a_human_refusal_is_unchanged(made: dict[str, Path]) -> None:
    """Without --json nothing here prints a document."""
    result = runner.invoke(app, ["run", *_model(made), "--policies", ":2"])

    assert result.exit_code == Status.NO_ANSWER
    assert result.stdout == ""
    assert "names 2 policies" in " ".join(result.stderr.split())
