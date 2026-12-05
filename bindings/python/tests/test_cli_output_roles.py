# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""-o/--output writes what each command makes; export's second output is --results."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.frame.graph import validate_artifact

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


@pytest.fixture
def model_and_book(tmp_path: Path) -> tuple[Path, Path]:
    model = tmp_path / "model.py"
    model.write_text("def main(af):\n    af.result = af.amount * 2\n    return af\n")
    book = tmp_path / "book.parquet"
    pl.DataFrame({"policy_id": ["P-1", "P-2"], "amount": [2.0, 3.0]}).write_parquet(
        book
    )
    return model, book


# ``run`` over the whole book, and ``run --policies ID`` over one policy.
_ONE_POLICY = pytest.mark.parametrize(
    "one_policy", [False, True], ids=["run", "run --policies"]
)


@_ONE_POLICY
@pytest.mark.parametrize("flag", ["--output", "-o"])
def test_model_commands_write_result_values(
    tmp_path: Path, model_and_book: tuple[Path, Path], flag: str, *, one_policy: bool
) -> None:
    model, book = model_and_book
    output = tmp_path / "results.parquet"
    arguments = ["run", str(model), str(book)]
    if one_policy:
        arguments += ["--policies", "P-2", "--policy-id-column", "policy_id"]
    result = runner.invoke(app, [*arguments, "--mode", "optimize", flag, str(output)])
    assert result.exit_code == 0, result.output
    values = pl.read_parquet(output).sort("policy_id")
    assert values["result"].to_list() == ([6.0] if one_policy else [4.0, 6.0])


@_ONE_POLICY
@pytest.mark.parametrize(
    ("flag", "value"),
    [("--first-n", "0"), ("--last-n", "0"), ("--rows", "0"), ("--start-at", "-1")],
)
def test_shared_display_options_preserve_their_bounds(
    model_and_book: tuple[Path, Path], flag: str, value: str, *, one_policy: bool
) -> None:
    model, book = model_and_book
    arguments = ["run", str(model), str(book)]
    if one_policy:
        arguments += ["--policies", "P-1"]
    result = runner.invoke(app, [*arguments, flag, value])
    assert result.exit_code == 2, result.output
    assert flag in result.output
    assert "Invalid value" in result.output


@pytest.mark.parametrize("artifact_flag", ["--output", "-o"])
def test_export_keeps_artifact_and_results_distinct_and_linked(
    tmp_path: Path,
    model_and_book: tuple[Path, Path],
    artifact_flag: str,
) -> None:
    model, book = model_and_book
    artifact, output = tmp_path / "audit.json", tmp_path / "results.parquet"
    result = runner.invoke(
        app,
        [
            "audit",
            "export",
            str(model),
            str(book),
            "--policies",
            "all",
            artifact_flag,
            str(artifact),
            "--results",
            str(output),
        ],
    )
    assert result.exit_code == 0, result.output
    values = pl.read_parquet(output).sort("policy_id")
    assert values["result"].to_list() == [4.0, 6.0]
    document = json.loads(artifact.read_text())
    assert document["model"]["results"]["path"] == "results.parquet"
    assert validate_artifact(artifact.read_text(), deep=True).ok


@pytest.mark.parametrize(
    "command",
    [("run",), ("audit", "export"), ("audit", "run")],
    ids=["run", "audit export", "audit run"],
)
def test_help_names_result_role_and_execution_choice(command: tuple[str, ...]) -> None:
    result = runner.invoke(app, [*command, "--help"])
    assert result.exit_code == 0
    assert "--output" in result.output
    words = " ".join(result.output.replace("\u2502", " ").split())
    if command == ("run",):
        assert "Diagnostics:" in words
        assert "Polars" in words
    elif command == ("audit", "export"):
        assert "--results" in words
    else:
        assert "JAX device selection" in words
