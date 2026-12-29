# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: gspio skills puts the packaged agent skills into a project, and says
# ABOUTME: whether a copy there is current, stale after an upgrade, or edited.
"""``gspio skills``: list, install and status, for each coding agent.

What an install must never do is lose something a person wrote: an edited
skill, the project's own instructions, or a file a link or a doctored record
leads to.
"""

import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaspatchio import skills_cli
from gaspatchio.cli import app

runner = CliRunner()

_BINDINGS = Path(__file__).resolve().parents[1]
_PACKAGED = _BINDINGS / "gaspatchio" / "_skills"
_SKILLS = sorted(path.parent.name for path in _PACKAGED.glob("*/SKILL.md"))

# target: (where its skills go, its instructions file, its record)
_LAYOUT = {
    "claude": (
        ".claude/skills",
        ".claude/rules/gaspatchio.md",
        ".claude/.gaspatchio-skills.json",
    ),
    "copilot": (
        ".github/instructions/gaspatchio",
        ".github/instructions/gaspatchio.instructions.md",
        ".github/.gaspatchio-skills.json",
    ),
    "cursor": (
        ".cursor/skills",
        ".cursor/rules/gaspatchio.mdc",
        ".cursor/.gaspatchio-skills.json",
    ),
    "agents": (
        ".agents/skills",
        ".agents/gaspatchio.md",
        ".agents/.gaspatchio-skills.json",
    ),
}
_TARGETS = sorted(_LAYOUT)


def _install(project: Path, *args: str) -> tuple[int, str]:
    result = runner.invoke(app, ["skills", "install", "--dir", str(project), *args])
    return result.exit_code, result.output


def _state(project: Path, target: str) -> tuple[int, dict]:
    result = runner.invoke(app, ["skills", "status", "--dir", str(project), "--json"])
    targets = {one["target"]: one for one in json.loads(result.stdout)["targets"]}
    return result.exit_code, targets[target]


def _files(project: Path) -> dict[str, bytes]:
    return {
        path.relative_to(project).as_posix(): path.read_bytes()
        for path in project.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("target", _TARGETS)
def test_install_writes_the_skills_where_the_agent_reads_them(
    tmp_path: Path, target: str
) -> None:
    skills, instructions, record = _LAYOUT[target]

    code, said = _install(tmp_path, "--target", target)

    assert code == 0, said
    packaged = {
        f"{skills}/{name}": content
        for name, content in _files(_PACKAGED).items()
        if "/" in name and "__pycache__" not in name
    }
    written = _files(tmp_path)
    assert set(written) == {*packaged, instructions, record}
    assert {name: written[name] for name in packaged} == packaged
    assert _state(tmp_path, target)[1]["state"] == "up to date"


@pytest.mark.parametrize("target", _TARGETS)
def test_the_instructions_carry_the_knowledge_and_lead_to_every_skill(
    tmp_path: Path, target: str
) -> None:
    """An agent that discovers no skills by itself has only this file to go by."""
    _install(tmp_path, "--target", target)

    text = (tmp_path / _LAYOUT[target][1]).read_text(encoding="utf-8")

    listed = re.findall(r"^- `(\S+/SKILL\.md)` — \S", text, flags=re.MULTILINE)
    assert [Path(path).parent.name for path in listed] == _SKILLS
    assert all((tmp_path / path).is_file() for path in listed)
    assert (_PACKAGED / "AGENTS.md").read_text(encoding="utf-8") in text
    assert text.index("SKILL.md") < text.index("## Principles")


def test_the_front_matter_loads_the_instructions_in_every_session(
    tmp_path: Path,
) -> None:
    _install(tmp_path, "--target", "copilot", "--target", "cursor")

    copilot = (tmp_path / _LAYOUT["copilot"][1]).read_text(encoding="utf-8")
    cursor = (tmp_path / _LAYOUT["cursor"][1]).read_text(encoding="utf-8")

    assert '\napplyTo: "**"\n' in copilot.split("---\n")[1].join("\n\n")
    assert "\nalwaysApply: true\n" in cursor.split("---\n")[1].join("\n\n")


def test_copilot_loads_one_instructions_file_and_the_skills_stay_plain(
    tmp_path: Path,
) -> None:
    """Copilot applies any ``*.instructions.md`` below the directory."""
    _install(tmp_path, "--target", "copilot")

    assert [path.name for path in tmp_path.rglob("*.instructions.md")] == [
        "gaspatchio.instructions.md"
    ]
    assert not (tmp_path / ".github" / "skills").exists()


@pytest.mark.parametrize("target", _TARGETS)
def test_the_project_s_own_instructions_are_never_touched(
    tmp_path: Path, target: str
) -> None:
    own = [
        "AGENTS.md",
        "CLAUDE.md",
        ".github/copilot-instructions.md",
        ".claude/skills/ours/SKILL.md",
        ".cursor/rules/ours.mdc",
    ]
    for name in own:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("ours")

    code, said = _install(tmp_path, "--target", target, "--force")

    assert code == 0, said
    assert [(tmp_path / name).read_text() for name in own] == ["ours"] * len(own)


def test_agents_says_the_line_to_add_to_agents_md(tmp_path: Path) -> None:
    _, said = _install(tmp_path, "--target", "agents")

    assert "read `.agents/gaspatchio.md`" in " ".join(said.split())
    assert not (tmp_path / "AGENTS.md").exists()


def test_the_record_holds_the_version_and_a_digest_of_every_file(
    tmp_path: Path,
) -> None:
    _install(tmp_path, "--target", "claude")

    files = _files(tmp_path)
    record = json.loads(files.pop(_LAYOUT["claude"][2]))

    assert record["gaspatchio"] == skills_cli.package_version()
    assert record["files"] == {
        name: hashlib.sha256(content).hexdigest() for name, content in files.items()
    }


def test_an_edited_file_is_reported_and_kept_until_forced(tmp_path: Path) -> None:
    _install(tmp_path, "--target", "claude", "--target", "cursor")
    name = ".claude/skills/gaspatchio-model-building/SKILL.md"
    (tmp_path / name).write_text("mine")
    (tmp_path / ".cursor/rules/gaspatchio.mdc").unlink()
    before = _files(tmp_path)

    status, state = _state(tmp_path, "claude")
    code, said = _install(tmp_path)

    assert (status, state["state"], state["edited"]) == (1, "edited", [name])
    assert code == 2
    assert name in said
    # Refused for one target, so not even the other's missing file is written.
    assert _files(tmp_path) == before

    code, said = _install(tmp_path, "--force")

    assert code == 0, said
    assert _state(tmp_path, "claude")[1]["state"] == "up to date"
    assert _state(tmp_path, "cursor")[1]["state"] == "up to date"


def test_a_file_already_there_that_it_did_not_write_is_kept(tmp_path: Path) -> None:
    theirs = tmp_path / ".claude/rules/gaspatchio.md"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("our own notes on gaspatchio")

    code, said = _install(tmp_path, "--target", "claude")

    assert code == 2
    assert ".claude/rules/gaspatchio.md" in said
    assert list(_files(tmp_path)) == [".claude/rules/gaspatchio.md"]


def _as_an_older_version(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Install as a version that shipped one more file and other words."""
    shipped = skills_cli._planned

    def older(place: skills_cli._Place) -> dict[str, bytes]:
        return shipped(place) | {
            place.knowledge: b"older words",
            f"{place.skills}/gaspatchio-retired/references/old.md": b"old",
        }

    with monkeypatch.context() as then:
        then.setattr(skills_cli, "_planned", older)
        then.setattr(skills_cli, "package_version", lambda: "1.0.0")
        assert _install(project, "--target", "claude")[0] == 0


def test_an_upgrade_makes_a_copy_stale_and_install_refreshes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _as_an_older_version(tmp_path, monkeypatch)
    retired = tmp_path / ".claude/skills/gaspatchio-retired"
    assert retired.is_dir()

    status, state = _state(tmp_path, "claude")
    assert (status, state["state"]) == (1, "stale")
    assert state["installed_version"] == "1.0.0"

    # No --target: what is installed here is what is refreshed.
    code, said = _install(tmp_path)

    assert code == 0, said
    assert _state(tmp_path, "claude")[0] == 0
    assert not retired.exists()
    assert (tmp_path / ".claude/skills").is_dir()


def test_an_edited_file_no_longer_shipped_is_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _as_an_older_version(tmp_path, monkeypatch)
    retired = tmp_path / ".claude/skills/gaspatchio-retired/references/old.md"
    retired.write_text("mine now")

    code, said = _install(tmp_path)

    assert code == 0, said
    assert retired.read_text() == "mine now"
    assert "gaspatchio-retired/references/old.md" in "".join(said.split())


def test_a_windows_checkout_is_not_an_edit(tmp_path: Path) -> None:
    _install(tmp_path, "--target", "copilot")
    for path in (tmp_path / ".github/instructions").rglob("*.md"):
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    assert _state(tmp_path, "copilot")[0] == 0


def test_missing_files_are_a_finding(tmp_path: Path) -> None:
    _install(tmp_path, "--target", "agents")
    (tmp_path / ".agents/gaspatchio.md").unlink()

    code, state = _state(tmp_path, "agents")

    assert (code, state["state"]) == (1, "files missing")
    assert state["missing"] == [".agents/gaspatchio.md"]


def test_nothing_installed_is_nothing_to_report_and_nothing_to_refresh(
    tmp_path: Path,
) -> None:
    assert _state(tmp_path, "copilot") == (
        0,
        {
            "target": "copilot",
            "reader": "GitHub Copilot",
            "state": "not installed",
            "installed_version": None,
            "stale": False,
            "edited": [],
            "missing": [],
        },
    )

    code, said = _install(tmp_path)

    assert code == 2
    assert "claude, copilot, cursor, agents" in " ".join(said.split())


@pytest.mark.parametrize(
    "named",
    [
        "../victim.md",
        ".claude/skills/gaspatchio-x/../../../victim.md",
        ".claude/skills/ours/SKILL.md",
        "victim.md",
        "/victim.md",
    ],
)
def test_a_doctored_record_never_deletes_a_file(tmp_path: Path, named: str) -> None:
    """A record can come with a cloned project, and lists what may be removed."""
    project = tmp_path / "project"
    project.mkdir()
    _install(project, "--target", "claude")
    victims = [
        tmp_path / "victim.md",
        project / "victim.md",
        project / ".claude/skills/ours/SKILL.md",
    ]
    for victim in victims:
        victim.parent.mkdir(exist_ok=True)
        victim.write_text("keep")
    record = project / _LAYOUT["claude"][2]
    doctored = json.loads(record.read_text())
    doctored["files"][named] = hashlib.sha256(b"keep").hexdigest()
    record.write_text(json.dumps(doctored))

    code, state = _state(project, "claude")
    assert (code, state["state"]) == (1, "record unreadable")
    assert _install(project)[0] == 2
    assert _install(project, "--force")[0] == 0
    assert [victim.read_text() for victim in victims] == ["keep"] * 3


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"gaspatchio": 1, "files": {}}'])
def test_a_record_that_does_not_read_is_replaced_only_when_forced(
    tmp_path: Path, text: str
) -> None:
    _install(tmp_path, "--target", "claude")
    record = tmp_path / _LAYOUT["claude"][2]
    record.write_text(text)

    assert _install(tmp_path)[0] == 2
    assert record.read_text() == text
    assert _install(tmp_path, "--force")[0] == 0
    assert _state(tmp_path, "claude")[0] == 0


@pytest.mark.parametrize("link", ["file", "directory", "dangling"])
def test_a_link_is_never_written_through(tmp_path: Path, link: str) -> None:
    """Not under --force either: it would write a file nobody named."""
    project = tmp_path / "project"
    (project / ".claude/rules").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    own = project / "AGENTS.md"
    own.write_text("ours")
    if link == "directory":
        (project / ".claude/skills").symlink_to(outside)
    else:
        to = own if link == "file" else outside / "new.md"
        (project / ".claude/rules/gaspatchio.md").symlink_to(to)

    code, said = _install(project, "--target", "claude", "--force")

    assert code == 2, said
    assert "symbolic link" in " ".join(said.split())
    assert own.read_text() == "ours"
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("force", [(), ("--force",)])
def test_a_linked_directory_never_leads_a_removal_elsewhere(
    tmp_path: Path, force: tuple[str, ...]
) -> None:
    """The link stays inside the project, and the record matches the file."""
    source = tmp_path / "src/main.py"
    source.parent.mkdir()
    source.write_text("x")
    _install(tmp_path, "--target", "claude")
    linked = tmp_path / ".claude/skills/gaspatchio-old"
    linked.symlink_to("../../src")
    record = tmp_path / _LAYOUT["claude"][2]
    doctored = json.loads(record.read_text())
    named = ".claude/skills/gaspatchio-old/main.py"
    doctored["files"][named] = hashlib.sha256(b"x").hexdigest()
    record.write_text(json.dumps(doctored))

    code, said = _install(tmp_path, *force)

    assert code == 0, said
    assert source.read_text() == "x"
    assert linked.is_symlink()
    assert "gaspatchio-old/main.py" in "".join(said.split())


@pytest.mark.parametrize(
    "linked", [".claude", ".claude/skills", f".claude/skills/{_SKILLS[0]}"]
)
def test_a_linked_directory_inside_the_project_is_never_written_through(
    tmp_path: Path, linked: str
) -> None:
    source = tmp_path / "src"
    source.mkdir()
    link = tmp_path / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(source)

    code, said = _install(tmp_path, "--target", "claude", "--force")

    assert code == 2, said
    assert " ".join(said.split()).count(f"{linked} is a symbolic link") == 1
    assert list(source.iterdir()) == []


@pytest.mark.parametrize("command", ["install", "status"])
@pytest.mark.parametrize(
    "report",
    [
        f".claude/skills/{_SKILLS[0]}/SKILL.md",
        f".claude/skills/{_SKILLS[0]}/report.json",
        *_LAYOUT["claude"][1:3],
    ],
)
def test_a_report_never_replaces_an_installed_file(
    tmp_path: Path, command: str, report: str
) -> None:
    _install(tmp_path, "--target", "claude")
    before = _files(tmp_path)

    asked = [
        "skills",
        command,
        "--dir",
        str(tmp_path),
        "--output",
        str(tmp_path / report),
    ]
    result = CliRunner().invoke(app, asked)

    assert result.exit_code == 2, result.output
    assert "Name a file somewhere else" in " ".join(result.output.split())
    assert _files(tmp_path) == before


def test_a_listing_never_replaces_an_installed_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``list`` takes no project, so it is held to the one it is run in."""
    _install(tmp_path, "--target", "claude")
    before = _files(tmp_path)
    monkeypatch.chdir(tmp_path)

    asked = ["skills", "list", "--output", _LAYOUT["claude"][1]]
    result = CliRunner().invoke(app, asked)

    assert result.exit_code == 2, result.output
    assert _files(tmp_path) == before


def test_the_index_covers_a_project_without_uv_a_checkout_or_a_network(
    tmp_path: Path,
) -> None:
    """Each command and path the section gives is one that works."""
    _install(tmp_path, "--target", "copilot")
    text = (tmp_path / _LAYOUT["copilot"][1]).read_text()
    section = text.split("## Where this project differs")[1].split("\n## ")[0]

    lookups = [ln for ln in section.splitlines() if ln.startswith("python -c")]
    assert len(lookups) == 2
    for lookup in lookups:
        told = subprocess.run(  # noqa: S603 -- the command the section gives
            [sys.executable, *shlex.split(lookup)[1:]],
            capture_output=True,
            text=True,
            check=True,
        )
        assert "Examples" in told.stdout or "Args" in told.stdout

    copied = tmp_path / "level-3-mini-va"
    result = CliRunner().invoke(
        app, ["tutorial", "init", "level-3", "--output", str(copied)]
    )
    assert result.exit_code == 0, result.output
    assert f"`{copied.name}/`" in section
    assert (copied / "model.py").is_file()
    assert (copied / "steps").is_dir()
    assert not (copied / "base").exists()


def test_a_project_reached_through_a_link_installs(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    project = tmp_path / "project"
    project.symlink_to("real")

    assert _install(project, "--target", "claude")[0] == 0
    assert _state(project, "claude")[0] == 0


def test_a_file_where_a_directory_belongs_is_refused(tmp_path: Path) -> None:
    (tmp_path / ".claude").write_text("a file")

    code, said = _install(tmp_path, "--target", "claude", "--force")

    assert code == 2, said
    assert (tmp_path / ".claude").read_text() == "a file"


def test_a_file_that_cannot_be_written_is_a_refusal_not_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(_path: Path, _content: bytes) -> int:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", full)

    code, said = _install(tmp_path, "--target", "claude")

    assert code == 2
    assert "No space left on device" in " ".join(said.split())
    assert not (tmp_path / _LAYOUT["claude"][2]).exists()


def test_git_ignores_no_packaged_skill_file() -> None:
    """Maturin leaves out of a wheel what git ignores, and says nothing."""
    files = [str(path) for path in _PACKAGED.rglob("*") if path.is_file()]
    kept = [path for path in files if "__pycache__" not in path]

    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", *kept],
        cwd=_BINDINGS,
        capture_output=True,
        text=True,
        check=False,
    )

    assert ignored.returncode == 1, ignored.stdout + ignored.stderr
