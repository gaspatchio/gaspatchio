# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""CLI subcommands that put gaspatchio's agent skills into a project.

The skills and the framework knowledge ship inside the wheel, so a machine that
reaches only a package index has them. ``install`` writes them where one coding
agent reads them, and records the version and a digest of every file, so
``status`` can tell a copy an upgrade left behind from one somebody edited.
"""

import hashlib
import json
import os
import shutil
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Any
from uuid import uuid4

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
    report_output_option,
    store_report,
)
from ._shown import shown, terminal_console
from ._version import package_version

console = terminal_console()
err_console = terminal_console(stderr=True)

# The copy scripts/gen_skill_manifests.py writes from skills/ and AGENTS.md.
_PACKAGED = Path(__file__).parent / "_skills"

# Every skill this package ships, or has shipped, is a directory named so. A
# record that names a file anywhere else was not written by this command.
_SKILL_PREFIX = "gaspatchio-"

# An install's own record is about 8 KB, and its longest name about 100
# letters. Past these limits a record is not one this command wrote, and is
# not read through.
_RECORD_LIMIT = 64 * 1024
_NAME_LIMIT = 512
_PART_LIMIT = 255

skills_app = typer.Typer(
    name="skills",
    help="List, install, and check the agent skills this package carries.",
)


class Target(StrEnum):
    """The coding agents the skills can be installed for."""

    CLAUDE = "claude"
    COPILOT = "copilot"
    CURSOR = "cursor"
    AGENTS = "agents"


@dataclass(frozen=True, slots=True)
class _Place:
    """Where one agent reads its skills and its always-loaded instructions."""

    reader: str
    skills: str
    knowledge: str
    record: str
    # Whether the skills folder is this command's alone, or one the project
    # keeps skills of its own in.
    is_ours_alone: bool = False
    front_matter: str = ""
    next_step: str | None = None


_ABOUT = "How to build actuarial models with gaspatchio, and its skills"

_PLACES = {
    Target.CLAUDE: _Place(
        reader="Claude Code",
        skills=".claude/skills",
        knowledge=".claude/rules/gaspatchio.md",
        record=".claude/.gaspatchio-skills.json",
    ),
    # Plain files an instructions file points to, not Copilot's own skills
    # directory: an organisation can switch the skills feature off, and the
    # instructions file is read either way.
    Target.COPILOT: _Place(
        reader="GitHub Copilot",
        skills=".github/instructions/gaspatchio",
        knowledge=".github/instructions/gaspatchio.instructions.md",
        record=".github/.gaspatchio-skills.json",
        is_ours_alone=True,
        front_matter=(
            f'---\nname: gaspatchio\ndescription: {_ABOUT}\napplyTo: "**"\n---\n\n'
        ),
    ),
    Target.CURSOR: _Place(
        reader="Cursor",
        skills=".cursor/skills",
        knowledge=".cursor/rules/gaspatchio.mdc",
        record=".cursor/.gaspatchio-skills.json",
        front_matter=f"---\ndescription: {_ABOUT}\nalwaysApply: true\n---\n\n",
    ),
    Target.AGENTS: _Place(
        reader="Codex and other agents that read AGENTS.md",
        skills=".agents/skills",
        knowledge=".agents/gaspatchio.md",
        record=".agents/.gaspatchio-skills.json",
        next_step=(
            "Add this line to the project's AGENTS.md, which this command never "
            "writes: Before any gaspatchio work, read `.agents/gaspatchio.md`."
        ),
    ),
}


def _directory_option() -> typer.models.OptionInfo:
    """Make the ``--dir`` two commands share: the project they work in."""
    option: typer.models.OptionInfo = typer.Option(
        "--dir",
        help="The project to work in",
        exists=True,
        file_okay=False,
        show_default="the current directory",
    )
    return option


class _UnreadableRecordError(Exception):
    """The record of an install is not one this command wrote."""


def _digest(content: bytes) -> str:
    """Return a text file's sha256, the same under either line ending.

    Git on Windows checks text out with CRLF, and a file nobody has touched
    must not read as edited there.
    """
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def _digest_at(path: Path) -> str | None:
    """Return the digest of the file at ``path``, or None where nothing is there."""
    if path.is_file():
        return _digest(path.read_bytes())
    # Something else in a file's place matches no digest, so reads as edited.
    return "" if path.exists() or path.is_symlink() else None


def _description(skill: Path) -> str:
    """Return the description a skill's front matter gives."""
    for line in (skill / "SKILL.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("description:"):
            return line.removeprefix("description:").strip().strip("\"'")
    return ""


def _the_skills() -> list[dict[str, str]]:
    """Return every packaged skill's name and description, by name."""
    return [
        {"name": skill.name, "description": _description(skill)}
        for skill in sorted(_PACKAGED.iterdir())
        if (skill / "SKILL.md").is_file()
    ]


# The skills are written for a uv project with a network and a copy of the
# tutorials. This says once, for all of them, what to do without each.
_WHERE_A_PROJECT_DIFFERS = """\
## Where this project differs from what a skill assumes

- **No uv, or a project uv does not manage.** Run a command written as
  `uv run gspio ...` or `uv run python ...` without `uv run`, in the
  environment gaspatchio is installed in. Install with `pip`, not `uv sync`.
- **A path under `tutorial/`.** `gspio tutorial list` names the tutorials and
  `gspio tutorial init level-3` copies one into the current directory. The copy
  has no `tutorial/` above it, and what a skill calls `base/` is its top:
  `tutorial/level-3-mini-va/base/` is `level-3-mini-va/`, and its `steps/` are
  in `level-3-mini-va/steps/`.
- **No network.** `gspio docs` and `gspio knowledge` ask a service. Where it
  cannot be reached, read the method's own documentation out of the installed
  package. That is the lookup a skill asks for, so carry on from it:

```bash
python -c "from gaspatchio.assumptions import Table; help(Table.lookup)"
python -c "from gaspatchio import ActuarialFrame as F; \
help(F({'a': [1.0]}).a.projection.cumulative_survival)"
```
"""


def _knowledge(place: _Place) -> str:
    """Return the instructions file one agent loads in every session.

    The index comes first, because some readers stop part-way through a long
    file, and tells the agent to open a skill's file: an agent that does not
    discover skills by itself has only this to find them by.
    """
    index = "\n".join(
        f"- `{place.skills}/{skill['name']}/SKILL.md` — {skill['description']}"
        for skill in _the_skills()
    )
    knowledge = (_PACKAGED / "AGENTS.md").read_text(encoding="utf-8")
    return (
        f"{place.front_matter}"
        "<!-- Written by `gspio skills install`, which replaces it on an upgrade. "
        "Keep the project's own instructions in another file. -->\n\n"
        "# Gaspatchio skills\n\n"
        "Each file below is a set of instructions for one kind of gaspatchio "
        "task. **Before starting a task one of them describes, open that file "
        "and follow it.** Paths are from the project's root; a file a skill "
        "names is relative to that skill's own directory. Where a file names "
        "another skill, or writes `/gaspatchio-...`, open that skill's file from "
        "this list.\n\n"
        f"{index}\n\n"
        f"{_WHERE_A_PROJECT_DIFFERS}\n"
        f"{knowledge}"
    )


def _planned(place: _Place) -> dict[str, bytes]:
    """Return every file an install writes: its path in the project, and content."""
    files = {
        f"{place.skills}/{path.relative_to(_PACKAGED).as_posix()}": path.read_bytes()
        for skill in _the_skills()
        for path in sorted((_PACKAGED / skill["name"]).rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }
    files[place.knowledge] = _knowledge(place).encode()
    return files


def _is_ours(name: str, place: _Place) -> bool:
    """Return whether a recorded path is one an install could have written."""
    path = PurePosixPath(name)
    return name == place.knowledge or (
        "\\" not in name
        and "\0" not in name
        and len(name.encode()) <= _NAME_LIMIT
        and all(len(part.encode()) <= _PART_LIMIT for part in path.parts)
        and ".." not in path.parts
        and name.startswith(f"{place.skills}/{_SKILL_PREFIX}")
    )


def _recorded(root: Path, place: _Place) -> dict[str, Any] | None:
    """Return the record of an install, or None where there is none.

    The record is a file in the project, so anyone may have changed it. A path
    in it can lead to a deletion, so one outside this target's own places
    makes the whole record unreadable.
    """
    path = root / place.record
    if not path.exists() and not path.is_symlink():
        return None
    # Reading a pipe would wait for ever, and a link leads to another's file.
    if path.is_symlink() or not path.is_file():
        raise _UnreadableRecordError(place.record)
    try:
        with path.open("rb") as opened:
            content = opened.read(_RECORD_LIMIT + 1)
        if len(content) > _RECORD_LIMIT:
            raise _UnreadableRecordError(place.record)
        record = json.loads(content.decode("utf-8"))
        version, files = record["gaspatchio"], record["files"]
        readable = isinstance(version, str) and all(
            isinstance(digest, str) and _is_ours(name, place)
            for name, digest in files.items()
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
    ) as why:
        raise _UnreadableRecordError(place.record) from why
    if not readable:
        raise _UnreadableRecordError(place.record)
    return {"gaspatchio": version, "files": files}


def _link_to(root: Path, name: str) -> str | None:
    """Return the first link on the way to ``name`` in the project, or None."""
    parts = PurePosixPath(name).parts
    for depth in range(1, len(parts) + 1):
        step = PurePosixPath(*parts[:depth])
        if (root / step).is_symlink() or (root / step).is_junction():
            return str(step)
    return None


def _links_to(root: Path, names: Iterable[str]) -> list[str]:
    """Return each link on the way to any of ``names``, once."""
    links = (_link_to(root, name) for name in names)
    return list(dict.fromkeys(link for link in links if link))


def _no_place_for(root: Path, name: str) -> str | None:
    """Return why ``name`` cannot be written or removed in the project, or None.

    ``--force`` does not get past these: a link, at the file or at any
    directory above it, leads to a file nobody named, such as the project's own
    AGENTS.md. One that stays inside the project is no safer than one that
    leaves it.
    """
    path = root / name
    if link := _link_to(root, name):
        return f"{link} is a symbolic link"
    if not path.resolve().is_relative_to(root.resolve()):
        return f"{name} leads outside the project, through a symbolic link"
    if path.exists() and not path.is_file():
        return f"{name} is not a file"
    above = next(parent for parent in path.parents if parent.exists())
    if not above.is_dir():
        return f"{name} is inside {above.relative_to(root).as_posix()}, a file"
    return None


def _closed_folder_of(root: Path, name: str) -> str | None:
    """Return why the folder that holds ``name`` takes no change, or None."""
    above = next(parent for parent in (root / name).parents if parent.exists())
    if os.access(above, os.W_OK | os.X_OK):
        return None
    folder = "the project" if above == root else above.relative_to(root).as_posix()
    return f"{folder} is a folder you cannot write to"


def _not_from_the_package(
    root: Path, place: _Place, accounted_for: Iterable[str]
) -> list[str]:
    """Return what is in the skills' folders beyond the files accounted for.

    An agent that finds skills by folder loads an added one like the rest. In
    a folder the project shares, only what carries gaspatchio's prefix is
    looked at; in one that is this command's alone, everything is. A link is
    named and not followed, and a folder that cannot be listed is
    named itself, because nothing can be said of what it holds.
    """
    skills = root / place.skills
    if _link_to(root, place.skills) or not skills.is_dir():
        return []
    unlisted: list[str] = []

    def cannot_list(failed: OSError) -> None:
        unlisted.append(str(failed.filename))

    found: list[Path] = []
    for folder, below, files in os.walk(skills, onerror=cannot_list):
        here = Path(folder)
        if here == skills and not place.is_ours_alone:
            below[:] = [name for name in below if name.startswith(_SKILL_PREFIX)]
            files = [  # noqa: PLW2901 -- a loose file is not in a skill's folder
                name
                for name in files
                if name.startswith(_SKILL_PREFIX) and (here / name).is_symlink()
            ]
        links = [
            name
            for name in below
            if (here / name).is_symlink() or (here / name).is_junction()
        ]
        found += [here / name for name in [*files, *links]]
        # The walk stops at a symbolic link of its own accord, not at a junction.
        below[:] = [name for name in below if name not in links]
    named = {
        path.relative_to(root).as_posix() for path in [*found, *map(Path, unlisted)]
    }
    return sorted(named - set(accounted_for))


def _open_privately(path: str, flags: int) -> int:
    """Open a file so that one it creates is its owner's alone."""
    return os.open(path, flags, 0o600)


def _replace(path: Path, content: bytes) -> None:
    """Put ``content`` at ``path`` as a new file, moved over any file there.

    A file can have a second name, as in a snapshot made of hard links, and
    writing into it would change what the other name holds.
    """
    new = path.with_name(f".{uuid4().hex}.gspio-new")
    replaces = path.exists()
    # Closed to others until it has the mode of the file it replaces.
    opener = _open_privately if replaces else None
    try:
        with open(new, "xb", opener=opener) as file:
            file.write(content)
        if replaces:
            shutil.copymode(path, new)
        os.replace(new, path)  # noqa: PTH105 -- named as the one step that replaces
    finally:
        new.unlink(missing_ok=True)


def _names_of_an_install(root: Path, place: _Place) -> list[str]:
    """Return each path an install has in a project, from this version or before."""
    try:
        record = _recorded(root, place)
    except _UnreadableRecordError:
        record = None
    recorded = record["files"] if record else ()
    return [place.skills, *{**_planned(place), **dict.fromkeys(recorded)}, place.record]


def _refuse_a_report_over_an_install(root: Path, output_file: Path | None) -> None:
    """Refuse an ``--output`` that would replace a file an install wrote.

    Any project's install counts, not only the one worked in: ``list`` takes
    no project, and may be run from a folder inside one.
    """
    if output_file is None:
        return
    report = output_file.resolve()
    for place in _PLACES.values():
        ours = (place.knowledge, place.record)
        if any(
            report.is_relative_to(above / place.skills)
            or report in [above / name for name in ours]
            for above in report.parents
        ):
            why = (
                f"--output {output_file} is where {place.reader}'s skills are "
                "installed. Name a file somewhere else."
            )
            raise _refuse(why)
        above_both = dict.fromkeys([*root.resolve().parents, *report.parents])
        projects = [
            root,
            *(above for above in above_both if os.path.lexists(above / place.record)),
        ]
        places = [
            (project, name)
            for project in projects
            for name in _names_of_an_install(project, place)
        ]
        for project, name in places:
            link = _link_to(project, name)
            if link and report.is_relative_to((project / name).resolve()):
                why = (
                    f"{link} is a symbolic link, and --output {output_file} is "
                    f"where it leads, so it could be one of {place.reader}'s "
                    "skills. Put a folder in the link's place, or name a file "
                    "somewhere else."
                )
                raise _refuse(why)


def _store(report: Mapping[str, object], output_file: Path | None) -> None:
    """Store the report at ``--output``, never into a file with a second name."""
    if output_file is not None and output_file.is_file():
        path = output_file.resolve()
        try:
            if path.stat().st_nlink > 1:
                _replace(path, path.read_bytes())
        except OSError as failed:
            why = f"The report was reached but not stored at {output_file}: {failed}"
            raise _refuse(why) from failed
    store_report(report, output_file)


@dataclass(slots=True)
class _Work:
    """What an install will do for one target, and what stops it."""

    target: Target
    write: dict[str, bytes]
    unchanged: list[str]
    remove: list[str]
    kept: list[str]
    not_from_package: list[str]
    record: str
    blocked: list[str]
    not_ours: list[str]


def _work_for(root: Path, target: Target, *, force: bool) -> _Work:
    """Compare the project with what an install would write, and write nothing."""
    place = _PLACES[target]
    planned = _planned(place)
    not_ours = []
    try:
        record = _recorded(root, place)
    except _UnreadableRecordError:
        record = None
        if not force:
            not_ours.append(place.record)
    before: dict[str, str] = record["files"] if record else {}
    digests = {name: _digest(content) for name, content in planned.items()}
    on_disk = {name: _digest_at(root / name) for name in [*planned, *before]}
    not_ours += [
        name
        for name in planned
        if on_disk[name] not in (None, digests[name], before.get(name)) and not force
    ]
    dropped = [
        name for name in before if name not in planned and on_disk[name] is not None
    ]
    removable = [
        name
        for name in dropped
        if on_disk[name] == before[name] and _no_place_for(root, name) is None
    ]
    write = {n: c for n, c in planned.items() if on_disk[n] != digests[n]}
    # One linked directory stops every file below it, and is said once.
    whys = [_no_place_for(root, name) for name in [*planned, place.record]]
    if not any(whys):
        changed = [*write, *removable, place.record]
        whys = [_closed_folder_of(root, name) for name in changed]
    blocked = list(dict.fromkeys(why for why in whys if why))
    return _Work(
        target=target,
        write=write,
        unchanged=[n for n in planned if on_disk[n] == digests[n]],
        remove=removable,
        kept=[name for name in dropped if name not in removable],
        not_from_package=_not_from_the_package(root, place, [*planned, *before]),
        record=json.dumps(
            {"gaspatchio": package_version(), "target": target, "files": digests},
            indent=2,
        )
        + "\n",
        blocked=blocked,
        not_ours=not_ours,
    )


def _carry_out(root: Path, work: _Work) -> dict[str, Any]:
    """Write one target's files, its record last, and return the report."""
    place = _PLACES[work.target]
    for name, content in work.write.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _replace(path, content)
    for name in work.remove:
        path = root / name
        path.unlink()
        for parent in path.relative_to(root / place.skills).parents[:-1]:
            directory = root / place.skills / parent
            if any(directory.iterdir()):
                break
            directory.rmdir()
    _replace(root / place.record, work.record.encode())
    return {
        "target": str(work.target),
        "reader": place.reader,
        "skills": place.skills,
        "instructions": place.knowledge,
        "written": sorted(work.write),
        "unchanged": len(work.unchanged),
        "removed": work.remove,
        "kept": work.kept,
        "not_from_package": work.not_from_package,
        "next_step": place.next_step,
    }


def _refuse(why: str) -> typer.Exit:
    """Say why nothing was installed, and return the exit to raise."""
    err_console.print(f"[red]{shown(why, lines=True)}[/red]")
    return typer.Exit(code=Status.NO_ANSWER)


def _installed_targets(root: Path) -> list[Target]:
    """Return the targets this project has a record of."""
    records = {target: root / _PLACES[target].record for target in Target}
    return [
        target
        for target, record in records.items()
        if record.exists() or record.is_symlink()
    ]


def _state_of(root: Path, target: Target) -> dict[str, Any]:
    """Return what one target's copy is, beside the one this package carries."""
    place = _PLACES[target]
    report: dict[str, Any] = {
        "target": str(target),
        "reader": place.reader,
        "state": "not installed",
        "installed_version": None,
        "stale": False,
        "edited": [],
        "missing": [],
        "not_from_package": [],
        "linked": [],
    }
    try:
        record = _recorded(root, place)
    except _UnreadableRecordError:
        return report | {"state": "record unreadable"}
    if record is None:
        return report
    now = {name: _digest(content) for name, content in _planned(place).items()}
    files = record["files"]
    linked = _links_to(root, [*now, *files, place.record])
    added = _not_from_the_package(root, place, [*now, *files, *linked])
    on_disk = {name: _digest_at(root / name) for name in files}
    edited = [
        name
        for name, digest in on_disk.items()
        if digest not in (None, files[name], now.get(name))
    ]
    missing = [name for name, digest in on_disk.items() if digest is None]
    stale = record["gaspatchio"] != package_version() or files != now
    found = [
        said
        for said, holds in (
            ("edited", edited),
            ("files missing", missing),
            ("stale", stale),
            ("files not from this package", added),
            ("behind a symbolic link", linked),
        )
        if holds
    ]
    return report | {
        "state": ", ".join(found) or "up to date",
        "installed_version": record["gaspatchio"],
        "stale": stale,
        "edited": edited,
        "missing": missing,
        "not_from_package": added,
        "linked": linked,
    }


@skills_app.command("list", epilog=exits())
def list_skills(
    output_file: Annotated[Path | None, report_output_option()] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """List the agent skills this package carries."""
    with answering(json_output=json_output, consoles=(console,)):
        refuse_an_output_with_no_place(output_file)
        _refuse_a_report_over_an_install(Path(), output_file)
        report = {"gaspatchio": package_version(), "skills": _the_skills()}
        answer(**report)
        if not answering_in_json():
            table = Table(title=f"Gaspatchio {package_version()} skills")
            table.add_column("Skill", style="cyan", no_wrap=True)
            table.add_column("Description")
            for skill in _the_skills():
                table.add_row(shown(skill["name"]), shown(skill["description"]))
            console.print(table)
        console.print(
            "\n[bold]Install:[/bold] gspio skills install --target copilot "
            "(or claude, cursor, agents)\n"
        )
        _store(report, output_file)


@skills_app.command(epilog=exits())
def install(
    target: Annotated[
        list[Target] | None,
        typer.Option(
            "--target",
            "-t",
            help="The coding agent to install for; give it again for another. "
            "Without it, every target already installed here is refreshed",
        ),
    ] = None,
    directory: Annotated[Path, _directory_option()] = Path(),
    force: Annotated[  # noqa: FBT002 -- a flag, as typer reads it
        bool,
        typer.Option(
            "--force",
            "-f",
            help="Replace files that were edited, or that this command did not write",
        ),
    ] = False,
    output_file: Annotated[Path | None, report_output_option()] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """Install the skills and the framework knowledge into a project.

    Writes only files of gaspatchio's own: a project's AGENTS.md, CLAUDE.md
    and copilot-instructions.md are never touched. Every place is checked
    before the first file is written, so an edited file, a link or a folder
    you cannot write to stops the install with nothing written. A disk that
    fills up can still stop it part-way.
    """
    with answering(json_output=json_output, consoles=(console,)):
        _install(target, directory, output_file, force=force)


def _install(
    targets: list[Target] | None,
    root: Path,
    output_file: Path | None,
    *,
    force: bool,
) -> None:
    """Install for each target, or refuse before writing any file."""
    refuse_an_output_with_no_place(output_file)
    _refuse_a_report_over_an_install(root, output_file)
    wanted = list(dict.fromkeys(targets or _installed_targets(root)))
    if not wanted:
        why = (
            "No skills are installed here yet, so there is nothing to refresh. "
            f"Name the coding agent with --target: {', '.join(Target)}."
        )
        raise _refuse(why)
    all_work = [_work_for(root, one, force=force) for one in wanted]
    if blocked := [why for work in all_work for why in work.blocked]:
        listed = "\n".join(f"  {why}" for why in blocked)
        why = f"Nothing was installed. These cannot be written:\n{listed}"
        raise _refuse(why)
    if not_ours := [name for work in all_work for name in work.not_ours]:
        listed = "\n".join(f"  {name}" for name in not_ours)
        why = (
            "Nothing was installed. These files were edited, or were not "
            f"written by gspio skills install:\n{listed}\n"
            "Move your changes to a file of your own, or give --force to "
            "replace them."
        )
        raise _refuse(why)
    try:
        done = [_carry_out(root, work) for work in all_work]
    except OSError as failed:
        why = (
            f"The install stopped part-way: {failed}. Run it again once that is "
            "put right; it carries on from where it stopped."
        )
        raise _refuse(why) from failed
    report = {
        "gaspatchio": package_version(),
        "directory": str(root),
        "targets": done,
    }
    answer(**report)
    for one in done:
        console.print(
            f"[green]{one['reader']}:[/green] {len(one['written'])} files written, "
            f"{one['unchanged']} unchanged, {len(one['removed'])} removed. "
            f"Skills in {one['skills']}, instructions in {one['instructions']}."
        )
        for name in one["kept"]:
            console.print(
                f"[yellow]Kept {shown(name)}: gaspatchio {package_version()} no "
                "longer ships it, and it was edited or is behind a link.[/yellow]"
            )
        for name in one["not_from_package"]:
            console.print(
                f"[yellow]Left {shown(name)}: it is in the skills' folder, and "
                "this package does not ship it.[/yellow]"
            )
        if one["next_step"]:
            console.print(one["next_step"])
    _store(report, output_file)


@skills_app.command(epilog=exits(Status.FINDING))
def status(
    directory: Annotated[Path, _directory_option()] = Path(),
    output_file: Annotated[Path | None, report_output_option()] = None,
    json_output: JsonOutput = False,  # noqa: FBT002 -- a flag, as typer reads it
) -> None:
    """Say whether a project's installed skills are this package's.

    A copy is up to date, stale after an upgrade, edited, or missing files. A
    file in a skill's folder that this package does not ship, or a place
    reached through a symbolic link, is named too.
    """
    with answering(json_output=json_output, consoles=(console,)):
        _status(directory, output_file)


def _status(root: Path, output_file: Path | None) -> None:
    """Report every target, and exit 1 where an installed one needs a hand."""
    refuse_an_output_with_no_place(output_file)
    _refuse_a_report_over_an_install(root, output_file)
    targets = [_state_of(root, target) for target in Target]
    report = {
        "gaspatchio": package_version(),
        "directory": str(root),
        "targets": targets,
    }
    answer(**report)
    if not answering_in_json():
        table = Table(title=f"Gaspatchio {package_version()} skills in this project")
        table.add_column("Target", style="cyan")
        table.add_column("State")
        table.add_column("Installed by")
        for one in targets:
            table.add_row(
                one["target"], one["state"], shown(one["installed_version"] or "")
            )
        console.print(table)
    for one in targets:
        for name in one["edited"]:
            console.print(f"Edited: {shown(name)}")
        for name in one["missing"]:
            console.print(f"Missing: {shown(name)}")
        for name in one["not_from_package"]:
            console.print(f"Not from this package: {shown(name)}")
        for name in one["linked"]:
            console.print(f"A symbolic link: {shown(name)}")
    _store(report, output_file)
    if any(one["state"] not in ("not installed", "up to date") for one in targets):
        console.print(
            "Run gspio skills install to refresh; it stops at an edited file "
            "unless given --force, and at a link. It never removes a file this "
            "package does not ship."
        )
        raise typer.Exit(code=Status.FINDING)
