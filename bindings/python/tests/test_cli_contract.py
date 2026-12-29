# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Every ``gspio`` command keeps the one contract (GSP-264).

The names are 1.0.0's; every command takes ``--json`` and ``-o/--output``;
its help states the exit statuses it can return, in the one table's words,
and calls the file an audit file.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import pytest
import typer
from typer.testing import CliRunner

from gaspatchio._cli_contract import JsonOutput, Status, exits
from gaspatchio.cli import app

if TYPE_CHECKING:
    from collections.abc import Iterator

_THE_NAMES = {
    "run",
    "grade",
    "describe",
    "docs",
    "knowledge",
    "audit export",
    "audit validate",
    "audit verify",
    "audit diff",
    "audit sheet",
    "audit run",
    "audit compare",
    "audit trace",
    "audit precedents",
    "audit dependents",
    "audit affected",
    "audit unused",
    "audit holes",
    "audit tiers",
    "tutorial list",
    "tutorial init",
    "tutorial check",
    "skills list",
    "skills install",
    "skills status",
}


# Typer carries its own copy of Click, so the tree is read by what its
# objects hold rather than by Click's classes.
def _commands(group: Any, prefix: str = "") -> Iterator[tuple[str, Any]]:  # noqa: ANN401 -- Typer's own Click
    """Yield every command a person can see, with its full name."""
    for name, command in group.commands.items():
        if command.hidden:
            continue
        full = f"{prefix}{name}"
        if hasattr(command, "commands"):
            yield from _commands(command, f"{full} ")
        else:
            yield full, command


def _the_commands() -> dict[str, Any]:
    return dict(_commands(typer.main.get_command(app)))


def test_the_commands_are_1_0_0_s() -> None:
    assert set(_the_commands()) == _THE_NAMES


def _options(command: Any) -> dict[str, Any]:  # noqa: ANN401 -- Typer's own Click
    return {
        opt: param
        for param in command.params
        if param.param_type_name == "option"
        for opt in param.opts
    }


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_every_command_takes_output(name: str) -> None:
    options = _options(_the_commands()[name])

    assert "--output" in options
    assert "-o" in options
    assert options["-o"] is options["--output"]


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_every_command_takes_json(name: str) -> None:
    options = _options(_the_commands()[name])

    assert "--json" in options
    assert "-j" in options
    assert options["-j"] is options["--json"]


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_every_command_states_its_exit_statuses(name: str) -> None:
    epilog = _the_commands()[name].epilog or ""

    assert epilog.startswith("Exit status: 0 answered, nothing to report;")
    assert "2 no answer:" in epilog


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_help_calls_the_file_an_audit_file(name: str) -> None:
    command = _the_commands()[name]
    texts = [command.help or "", command.short_help or ""]
    texts += [getattr(p, "help", None) or "" for p in command.params]
    said = " ".join(texts).lower()

    assert "calculation graph" not in said
    assert "artifact" not in said


def _stated_statuses(epilog: str) -> list[Status]:
    return [Status(int(n)) for n in re.findall(r"(?:^Exit status: |; )(\d) ", epilog)]


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_every_epilog_is_the_table_s_own_words(name: str) -> None:
    """An epilog lists statuses of the table in its words, and nothing else."""
    epilog = _the_commands()[name].epilog or ""

    assert epilog == exits(*_stated_statuses(epilog))


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_only_the_epilog_states_the_exit_statuses(name: str) -> None:
    """Help that restates the statuses in other words drifts from the table."""
    command = _the_commands()[name]
    texts = [command.help or "", command.short_help or ""]
    texts += [getattr(p, "help", None) or "" for p in command.params]
    said = " ".join(" ".join(texts).lower().split())

    assert "exit status" not in said
    assert "exits 0" not in said
    assert "exit code" not in said


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_every_json_option_is_the_contract_s(name: str) -> None:
    contract = JsonOutput.__metadata__[0]

    assert _options(_the_commands()[name])["--json"].help == contract.help


@pytest.mark.parametrize("name", sorted(_THE_NAMES))
def test_help_names_the_audit_file_in_its_metavars(name: str) -> None:
    """An argument is shown as AUDIT_FILE or FILE, never ARTIFACT."""
    shown = CliRunner().invoke(app, [*name.split(), "--help"], terminal_width=200)

    assert shown.exit_code == 0, shown.output
    assert "ARTIFACT" not in shown.output
