# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""CLI subcommands for managing gaspatchio tutorials.

Provides list, init, and check commands so users can get started
with tutorials regardless of how gaspatchio was installed.
"""

import builtins
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.table import Table

from ._cli_contract import (
    JsonOutput,
    Status,
    answer,
    answering,
    answering_in_json,
    exits,
    refuse_an_output_with_no_place,
    store_report,
)
from ._shown import shown, terminal_console
from .tutorials import get_tutorials_dir

console = terminal_console()
err_console = terminal_console(stderr=True)

# The file every copy carries, saying this command made it. ``--force``
# deletes a directory only while this file is in it: the one directory it
# can know is a tutorial copy is one it wrote itself.
_MARKER = ".gspio-tutorial"

# How many of a refused directory's entries the refusal names.
_ENTRIES_NAMED = 3

tutorial_app = typer.Typer(
    name="tutorial",
    help="List, initialize, and check gaspatchio tutorials.",
)

# Level metadata: (directory_name, short_description)
LEVELS: list[tuple[str, str]] = [
    (
        "level-1-hello-world",
        "Hello World — term life portfolio, column arithmetic, when/then",
    ),
    (
        "level-2-assumptions",
        "Assumptions — mortality/lapse table lookups, multi-dimension tables",
    ),
    (
        "level-3-mini-va",
        "Mini Variable Annuity — account values, guarantees, dynamic lapse",
    ),
    (
        "level-4-lifelib",
        "Reconciled Lifelib — production model reconciled to 0.0000% vs lifelib",
    ),
    (
        "level-5-scenarios",
        "Scenarios — parameter shocks, sensitivity analysis, stress testing",
    ),
]

# Pattern collections: (directory_name, short_description). Worked API patterns,
# not sequential levels — they live under patterns/, have no base/ subdirectory,
# and hold numbered self-asserting scripts instead of a single model.py.
PATTERNS: list[tuple[str, str]] = [
    (
        "patterns/rollforward-patterns",
        "Rollforward — stateful recursion: fund growth, GMDB ratchet, lapse stop",
    ),
    (
        "patterns/disability-income",
        "Disability income — a state graph reconciled cell by cell to a triangle",
    ),
]


def _is_pattern(dir_name: str) -> bool:
    """Return True if a resolved directory name is a pattern collection."""
    return dir_name.startswith("patterns/")


def _resolve_level(name: str) -> str:
    """Normalize a tutorial name to its directory name.

    Accepts 'level-1', '1', 'level-1-hello-world', a pattern collection name
    ('rollforward-patterns'), or its full path ('patterns/rollforward-patterns').

    Parameters
    ----------
    name : str
        User-provided tutorial identifier.

    Returns
    -------
    str
        The canonical directory name (e.g. 'level-1-hello-world' or
        'patterns/rollforward-patterns').

    Raises
    ------
    typer.BadParameter
        If the name cannot be resolved to a known tutorial.

    """
    # Exact match
    for dir_name, _ in LEVELS + PATTERNS:
        if name == dir_name:
            return dir_name

    # Pattern collections by bare name: 'rollforward-patterns'
    for dir_name, _ in PATTERNS:
        if dir_name == f"patterns/{name}":
            return dir_name

    # Short forms: 'level-1' or '1'
    stripped = name.removeprefix("level-")
    for dir_name, _ in LEVELS:
        if dir_name.startswith(f"level-{stripped}-"):
            return dir_name

    levels = ", ".join(f"level-{i + 1}" for i in range(len(LEVELS)))
    patterns = ", ".join(d.removeprefix("patterns/") for d, _ in PATTERNS)
    msg = f"Unknown tutorial: '{name}'. Available: {levels}, {patterns}"
    raise typer.BadParameter(msg)


def _check_pattern(pattern_dir: Path, dir_name: str) -> dict[str, Any]:
    """Run every numbered script in a pattern collection, and return the report.

    The scripts assert internally against closed-form or hand-computed
    expectations, so a clean exit is a real check. The first script that
    fails ends the run, and the report says which.
    """
    scripts = sorted(pattern_dir.glob("[0-9][0-9]_*.py"))
    if not scripts:
        err_console.print(
            f"[red]No numbered scripts found in {shown(pattern_dir)}[/red]"
        )
        raise typer.Exit(code=Status.NO_ANSWER)

    ran: builtins.list[dict[str, Any]] = []
    for script in scripts:
        result = subprocess.run(  # noqa: S603
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            cwd=str(pattern_dir),
            check=False,
        )
        passed = result.returncode == 0
        ran.append({"script": script.name, "passed": passed})
        if not passed:
            ran[-1]["stderr"] = result.stderr
            console.print(
                f"[red]FAIL: {shown(script.name)}[/red]\n"
                f"{shown(result.stderr, lines=True)}"
            )
            break
        console.print(f"[green]PASS: {script.name}[/green]")

    verdict = "pass" if all(one["passed"] for one in ran) else "fail"
    return {"tutorial": dir_name, "verdict": verdict, "scripts": ran}


def _the_tutorials() -> builtins.list[dict[str, Any]]:
    """Return every tutorial: its name, directory, description and readiness."""
    tutorials_dir = get_tutorials_dir()
    found: builtins.list[dict[str, Any]] = [
        {
            "name": "-".join(dir_name.split("-")[:2]),
            "directory": dir_name,
            "kind": "level",
            "description": description,
            "ready": (tutorials_dir / dir_name / "base").exists(),
        }
        for dir_name, description in LEVELS
    ]
    found += [
        {
            "name": dir_name.removeprefix("patterns/"),
            "directory": dir_name,
            "kind": "pattern",
            "description": description,
            "ready": (tutorials_dir / dir_name).exists(),
        }
        for dir_name, description in PATTERNS
    ]
    return found


@tutorial_app.command(epilog=exits())
def list(  # noqa: A001
    output_file: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Save the list as JSON to this path",
            rich_help_panel="Output Options",
        ),
    ] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """List available tutorial levels."""
    with answering(json_output=json_output, consoles=(console,)):
        _list(output_file)


def _list(output_file: Path | None) -> None:
    """List the tutorials, and store the list where -o names a file."""
    refuse_an_output_with_no_place(output_file)
    tutorials = _the_tutorials()
    answer(tutorials=tutorials)
    table = Table(title="Gaspatchio Tutorials")
    table.add_column("Level", style="cyan")
    table.add_column("Description")
    table.add_column("Status")
    for one in tutorials:
        status = "[green]ready[/green]" if one["ready"] else "[red]missing[/red]"
        table.add_row(one["name"], one["description"], status)

    # Under --json the list is the document's own field; the table would be
    # the same rows drawn in box characters.
    if not answering_in_json():
        console.print(table)
    console.print("\n[bold]Get started:[/bold] gspio tutorial init level-1")
    console.print(
        "[bold]API patterns:[/bold] gspio tutorial init rollforward-patterns\n"
    )
    store_report({"tutorials": tutorials}, output_file)


def _no_place_for_a_tutorial(dest: Path, resolved: Path, *, force: bool) -> str | None:
    """Return why a tutorial cannot be copied to ``dest``, or None where it can.

    A destination inside a file has no directory to be made in, and a file
    given with ``--force`` would be deleted as though it were a tutorial's
    directory. Both raised a traceback; every other destination is created,
    parents included, or refused for existing without ``--force``.
    """
    if dest.name == "-":
        return (
            "--output - would make a directory called '-', so nothing was "
            "written: give a directory path; --output - does not mean stdout "
            "here -- use --json for stdout."
        )
    blocker = next((parent for parent in resolved.parents if parent.exists()), None)
    if blocker is not None and not blocker.is_dir():
        return (
            f"--output names {dest}, which is inside {blocker}, a file rather "
            "than a directory, so nothing was written. Name a destination "
            "that is not inside a file."
        )
    if force and resolved.exists() and not resolved.is_dir():
        return (
            f"--output names {dest}, which is a file, so nothing was written: "
            "--force replaces a tutorial's directory, never a file. Name a "
            "directory, or one that does not exist yet."
        )
    if force and resolved.is_dir():
        return _not_a_tutorial_copy(dest, resolved)
    return None


def _not_a_tutorial_copy(dest: Path, resolved: Path) -> str | None:
    """Return why ``--force`` must not delete the directory ``dest``, or None.

    ``--force`` deletes the destination before it copies, so it replaces a
    directory only where nothing can be lost by it: one that is empty, or a
    copy this command made, which carries the ``.gspio-tutorial`` marker it
    writes. Telling a tutorial copy apart by what it holds -- a ``model.py``
    and a ``data/`` -- would also match a model of the user's own. Even a
    marked copy is kept where it now holds ``.git``, a repository's history,
    or where it is the directory the command was run from, or holds it.
    """
    entries = sorted(entry.name for entry in resolved.iterdir())
    if not entries:
        return None
    kept = "so nothing was deleted or written"
    if ".git" in entries:
        return (
            f"--output names {dest}, which holds .git, a repository's history, "
            f"{kept}: --force never replaces a repository. Name a new --output."
        )
    here = Path.cwd().resolve()
    if resolved == here or resolved in here.parents:
        return (
            f"--output names {dest}, which is the directory this command runs in "
            f"or holds it, {kept}. Name a new --output."
        )
    if _MARKER not in entries:
        named = ", ".join(entries[:_ENTRIES_NAMED])
        more = len(entries) - _ENTRIES_NAMED
        held = f"{named} and {more} more" if more > 0 else named
        return (
            f"--output names {dest}, which gspio tutorial init did not make: it "
            f"holds {held}, and no {_MARKER} marker, {kept}. --force replaces "
            "only an empty directory or a tutorial copy this command made. Name "
            f"a new --output, or empty {dest} yourself if nothing in it is needed."
        )
    return None


@tutorial_app.command(epilog=exits())
def init(
    level: Annotated[
        str,
        typer.Argument(
            help="Tutorial level (e.g. 'level-1', '1', 'level-1-hello-world')"
        ),
    ],
    dest: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="The directory to copy the tutorial into. Default: one named "
            "for the tutorial, such as level-1-hello-world",
            rich_help_panel="Output Options",
        ),
    ] = None,
    force: Annotated[  # noqa: FBT002
        bool,
        typer.Option(
            "--force",
            "-f",
            help="Replace the destination if it is empty or a tutorial copy "
            "this command made; any other directory is refused",
        ),
    ] = False,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """Copy a tutorial into your working directory."""
    with answering(json_output=json_output, consoles=(console,)):
        _init(level, dest, force=force)


def _inside_its_own_source(dest: Path, resolved: Path, source: Path) -> str | None:
    """Return why ``source`` cannot be copied to a place inside it, or None.

    The copy would meet the directory it is writing and copy that too, one
    level deeper each time.
    """
    if not resolved.is_relative_to(source.resolve()):
        return None
    return (
        f"--output names {dest}, which is inside {source}, the tutorial being "
        "copied, so nothing was written. Name a directory outside it."
    )


def _copy_the_tutorial(tutorial_dir: Path, dest: Path, *, is_pattern: bool) -> None:
    """Copy a pattern as it stands, or a level with its base model on top.

    A level's ``base/`` lands at the top of the copy, so ``model.py`` is the
    first thing in it, and everything else the level has -- its README, its
    steps, level 4's reconciliation -- lands beside it. ``stress/`` stays
    behind: it holds this repository's own scale probes, not a lesson.
    """
    shutil.copytree(
        tutorial_dir,
        dest,
        ignore=shutil.ignore_patterns("__pycache__")
        if is_pattern
        else shutil.ignore_patterns("__pycache__", "base", "stress"),
        dirs_exist_ok=True,
    )
    if not is_pattern:
        shutil.copytree(
            tutorial_dir / "base",
            dest,
            ignore=shutil.ignore_patterns("__pycache__"),
            dirs_exist_ok=True,
        )


def _init(level: str, dest: Path | None, *, force: bool) -> None:
    """Copy one tutorial to ``dest``, refusing a destination it cannot use."""
    dir_name = _resolve_level(level)
    if dest is None:
        dest = Path(Path(dir_name).name)
    tutorials_dir = get_tutorials_dir()
    # A level's model is in its base/; a pattern collection is the directory.
    source = (
        tutorials_dir / dir_name
        if _is_pattern(dir_name)
        else tutorials_dir / dir_name / "base"
    )

    if not source.exists():
        err_console.print(f"[red]Tutorial source not found: {shown(source)}[/red]")
        raise typer.Exit(code=Status.NO_ANSWER)

    dest_resolved = dest.resolve()
    # Scaffolding is this command's job, so the destination and any directory
    # above it are created. A destination that cannot be copied to is
    # refused by name rather than met with a traceback.
    refusal = _inside_its_own_source(
        dest, dest_resolved, tutorials_dir / dir_name
    ) or _no_place_for_a_tutorial(dest, dest_resolved, force=force)
    if refusal is not None:
        err_console.print(f"[red]{shown(refusal)}[/red]")
        raise typer.Exit(code=Status.NO_ANSWER)

    if dest_resolved.exists() and not force:
        err_console.print(
            f"[red]Destination already exists: {shown(dest_resolved)}[/red]"
        )
        err_console.print(
            "Use --force to replace it, if it is empty or a copy this command made."
        )
        raise typer.Exit(code=Status.NO_ANSWER)

    # An empty directory is copied into rather than deleted and made again,
    # so a shell standing in it is still standing in it afterwards.
    if dest_resolved.exists() and force and any(dest_resolved.iterdir()):
        shutil.rmtree(dest_resolved)

    _copy_the_tutorial(
        tutorials_dir / dir_name, dest_resolved, is_pattern=_is_pattern(dir_name)
    )
    (dest_resolved / _MARKER).write_text(
        f"Copied by gspio tutorial init {dir_name}. gspio tutorial init --force "
        "replaces this directory only while this file is in it.\n",
        encoding="utf-8",
    )
    answer(tutorial=dir_name, output=str(dest_resolved))
    console.print(f"[green]Tutorial copied to: {shown(dest_resolved)}[/green]\n")
    console.print("[bold]Next steps:[/bold]")
    console.print(f"  cd {shown(dest)}")
    if _is_pattern(dir_name):
        scripts = sorted(source.glob("[0-9][0-9]_*.py"))
        first = f"uv run python {scripts[0].name}   # then " if scripts else ""
        console.print(f"  {first}see README.md\n")
    else:
        console.print("  uv run python model.py   # then see README.md\n")


@tutorial_app.command("check", epilog=exits(Status.FINDING))
def check(
    level: Annotated[str, typer.Argument(help="Tutorial level to check")],
    output_file: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Save the report as JSON to this path",
            rich_help_panel="Output Options",
        ),
    ] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """Run a tutorial model and check its output matches the expected output."""
    with answering(json_output=json_output, consoles=(console,)):
        _check(level, output_file)


def _check(level: str, output_file: Path | None) -> None:
    """Check one tutorial, store its report where -o names a file, exit 1 on a fail."""
    dir_name = _resolve_level(level)
    refuse_an_output_with_no_place(output_file)
    tutorials_dir = get_tutorials_dir()

    report = (
        _check_pattern(tutorials_dir / dir_name, dir_name)
        if _is_pattern(dir_name)
        else _check_level(tutorials_dir / dir_name / "base", dir_name)
    )
    answer(**report)
    store_report(report, output_file)
    if report["verdict"] != "pass":
        raise typer.Exit(code=Status.FINDING)


def _check_level(base_dir: Path, dir_name: str) -> dict[str, Any]:
    """Run a level's model, compare its output with the expected, return the report."""
    expected_file = base_dir / "expected_output.txt"
    if not expected_file.exists():
        err_console.print(f"[red]No expected_output.txt found for {dir_name}[/red]")
        raise typer.Exit(code=Status.NO_ANSWER)

    model_file = base_dir / "model.py"
    if not model_file.exists():
        err_console.print(f"[red]No model.py found for {dir_name}[/red]")
        raise typer.Exit(code=Status.NO_ANSWER)

    expected = expected_file.read_text().strip()

    result = subprocess.run(  # noqa: S603
        [sys.executable, str(model_file)],
        capture_output=True,
        text=True,
        cwd=str(base_dir),
        check=False,
    )
    report: dict[str, Any] = {"tutorial": dir_name, "expected": expected}

    if result.returncode != 0:
        console.print(
            f"[red]Model failed to run:[/red]\n{shown(result.stderr, lines=True)}"
        )
        return {**report, "verdict": "failed to run", "stderr": result.stderr}

    actual = result.stdout.strip()
    report["actual"] = actual

    if actual == expected:
        console.print(f"[green]PASS: {dir_name} output matches expected[/green]")
        return {**report, "verdict": "pass"}

    console.print(f"[red]FAIL: {dir_name} output does not match expected[/red]\n")
    console.print("[bold]Expected:[/bold]")
    console.print(expected, markup=False, highlight=False)
    console.print("\n[bold]Actual:[/bold]")
    console.print(actual, markup=False, highlight=False)
    return {**report, "verdict": "fail"}


@tutorial_app.command(
    "verify",
    hidden=True,
    add_help_option=False,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def _verify_renamed() -> None:
    """Name the new spelling, gspio tutorial check LEVEL, and run nothing."""
    err_console.print(
        "[red]gspio tutorial verify is now gspio tutorial check LEVEL.[/red]"
    )
    raise typer.Exit(Status.NO_ANSWER)
