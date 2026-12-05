# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# The fixtures are test_cli_output_option's, imported by name, so each test
# naming one as a parameter is pytest's injection rather than a redefinition.
# ruff: noqa: F811

"""One file, one output: no command writes over its other output or input (GSP-264).

``audit export -o d.json --xlsx d.json`` wrote the audit file and then a
workbook over it, and exited 0; ``audit sheet a.json -o a.json`` wrote a
workbook over the audit file it read. Each is refused before any work, status
2, in one sentence naming both flags. And ``-o -`` is not stdout on any
command: it used to write a file called ``-``.
"""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from gaspatchio._cli_contract import Status
from gaspatchio.cli import app
from tests.test_cli_output_option import (  # noqa: F401 -- the fixtures, by name
    _command_lines,
    folding,
    made,
    the_api,
)

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


def _said(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


@pytest.fixture
def copied(made: dict[str, Path], tmp_path: Path) -> dict[str, Path]:
    """Copy the module's files, so a command writing over one spoils no other test."""
    out: dict[str, Path] = {}
    for name, path in made.items():
        target = tmp_path / path.name
        if path.is_dir():
            shutil.copytree(path, target)
        else:
            shutil.copy2(path, target)
        out[name] = target
    return out


def _cases(
    f: dict[str, Path], t: Path
) -> dict[str, tuple[list[str], Path, tuple[str, str]]]:
    """Return each refused line, the file left as it was, and the two names."""
    model = [str(f["model"]), str(f["book"])]
    audit = str(f["audit"])
    return {
        "export -o and --xlsx": (
            [
                "audit",
                "export",
                *model,
                "-o",
                str(t / "d.json"),
                "--xlsx",
                str(t / "d.json"),
            ],
            t / "d.json",
            ("--output", "--xlsx"),
        ),
        "export -o and --results": (
            [
                "audit",
                "export",
                *model,
                "-o",
                str(t / "c.json"),
                "--results",
                str(t / "c.json"),
            ],
            t / "c.json",
            ("--output", "--results"),
        ),
        "export -o and --html": (
            [
                "audit",
                "export",
                *model,
                "-o",
                str(t / "h.json"),
                "--html",
                str(t / "h.json"),
            ],
            t / "h.json",
            ("--output", "--html"),
        ),
        "export over its data": (
            ["audit", "export", *model, "-o", str(f["book"])],
            f["book"],
            ("--output", "MODEL_POINTS_PATH"),
        ),
        "diff -o and --html": (
            ["audit", "diff", audit, audit, "-o", str(t / "x"), "--html", str(t / "x")],
            t / "x",
            ("--output", "--html"),
        ),
        "sheet over its audit file": (
            ["audit", "sheet", audit, "-o", audit],
            f["audit"],
            ("--output", "AUDIT_FILE"),
        ),
        "trace over its audit file": (
            ["audit", "trace", audit, "death_claims", "-o", audit],
            f["audit"],
            ("--output", "AUDIT_FILE"),
        ),
        "validate over its audit file": (
            ["audit", "validate", audit, "-o", audit],
            f["audit"],
            ("--output", "AUDIT_FILE"),
        ),
        "verify over its results": (
            [
                "audit",
                "verify",
                audit,
                "--results",
                str(f["reference"]),
                "-o",
                str(f["reference"]),
            ],
            f["reference"],
            ("--output", "--results"),
        ),
        "compare over its after": (
            [
                "audit",
                "compare",
                audit,
                str(f["reference"]),
                str(f["book"]),
                "-o",
                str(f["book"]),
            ],
            f["book"],
            ("--output", "AFTER_PATH"),
        ),
        "run over its model": (
            ["run", *model, "-o", str(f["model"])],
            f["model"],
            ("--output", "CODE_PATH"),
        ),
        "describe over its file": (
            ["describe", str(f["book"]), "-o", str(f["book"])],
            f["book"],
            ("--output", "FILE_PATH"),
        ),
        "audit run over its inputs": (
            [
                "audit",
                "run",
                str(f["executable"]),
                str(f["inputs"]),
                "--engine",
                "folding",
                "-o",
                str(f["inputs"]),
            ],
            f["inputs"],
            ("--output", "INPUTS_PATH"),
        ),
    }


@pytest.mark.usefixtures("folding")
@pytest.mark.parametrize(
    "case",
    [
        "export -o and --xlsx",
        "export -o and --results",
        "export -o and --html",
        "export over its data",
        "diff -o and --html",
        "sheet over its audit file",
        "trace over its audit file",
        "validate over its audit file",
        "verify over its results",
        "compare over its after",
        "run over its model",
        "describe over its file",
        "audit run over its inputs",
    ],
)
def test_one_file_named_twice_is_refused_before_any_work(
    copied: dict[str, Path], tmp_path: Path, case: str
) -> None:
    argv, kept, (first, second) = _cases(copied, tmp_path)[case]
    before = kept.read_bytes() if kept.exists() else None

    result = runner.invoke(app, argv)

    assert result.exit_code == Status.NO_ANSWER, result.output
    said = _said(result.stderr)
    assert first in said
    assert second in said
    assert "nothing was written" in said
    after = kept.read_bytes() if kept.exists() else None
    assert after == before


@pytest.mark.usefixtures("folding", "the_api")
@pytest.mark.parametrize("name", sorted(_command_lines()))
def test_dash_is_not_stdout(
    made: dict[str, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    command_line, _ = _command_lines()[name]
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, command_line(made, "-"))

    assert result.exit_code == Status.NO_ANSWER, result.output
    assert "--json for stdout" in _said(result.stderr)
    assert not (tmp_path / "-").exists()
