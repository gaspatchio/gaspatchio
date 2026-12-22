# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: Tests for gspio tutorial list/init/check.
# ABOUTME: Covers sequential levels and the patterns/ collections (gh#94).
"""Tests for the gspio tutorial subcommands."""

import os
import runpy
import subprocess
import sys
from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal
from typer.testing import CliRunner

from gaspatchio.tutorial_cli import get_tutorials_dir, tutorial_app

runner = CliRunner()

LEVELS = (
    "level-1-hello-world",
    "level-2-assumptions",
    "level-3-mini-va",
    "level-4-lifelib",
    "level-5-scenarios",
)
INLINE_LEVELS = LEVELS[:3]


def _run(copy: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run Python in a tutorial copy, on the gaspatchio these tests import."""
    package_root = str(get_tutorials_dir().parent.parent)
    return subprocess.run(  # noqa: S603 -- the tutorials' own scripts
        [sys.executable, *args],
        cwd=copy,
        env={**os.environ, "PYTHONPATH": package_root},
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


@pytest.fixture(scope="module")
def copies(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Every level, copied by the command into one directory, by default name."""
    home = tmp_path_factory.mktemp("course")
    before = Path.cwd()
    os.chdir(home)
    try:
        for level in LEVELS:
            result = runner.invoke(tutorial_app, ["init", level])
            assert result.exit_code == 0, result.output
    finally:
        os.chdir(before)
    return {level: home / level for level in LEVELS}


class TestTutorialList:
    """Tests for `gspio tutorial list`."""

    def test_list_shows_levels(self):
        """The five sequential levels are listed."""
        result = runner.invoke(tutorial_app, ["list"])
        assert result.exit_code == 0
        assert "level-1" in result.output
        assert "level-5" in result.output

    def test_list_shows_rollforward_patterns(self):
        """The patterns collections are listed, not just the levels (gh#94)."""
        result = runner.invoke(tutorial_app, ["list"])
        assert result.exit_code == 0
        assert "rollforward" in result.output


class TestTutorialInit:
    """Tests for `gspio tutorial init`."""

    def test_init_level_copies_base(self, tmp_path: Path):
        """A level init copies the level's base/ contents."""
        dest = tmp_path / "level-one"
        result = runner.invoke(tutorial_app, ["init", "level-1", "--output", str(dest)])
        assert result.exit_code == 0
        assert (dest / "model.py").exists()

    def test_init_pattern_by_bare_name(self, tmp_path: Path):
        """A pattern init resolves the bare collection name (gh#94)."""
        dest = tmp_path / "rf-patterns"
        result = runner.invoke(
            tutorial_app, ["init", "rollforward-patterns", "--output", str(dest)]
        )
        assert result.exit_code == 0
        assert (dest / "01_single_state_fund.py").exists()
        assert (dest / "02_multistate_ratchet.py").exists()
        assert (dest / "03_lapse_stop.py").exists()
        assert (dest / "README.md").exists()

    def test_init_pattern_by_full_path(self, tmp_path: Path):
        """A pattern init also resolves the patterns/-prefixed name (gh#94)."""
        dest = tmp_path / "rf-patterns-full"
        result = runner.invoke(
            tutorial_app,
            ["init", "patterns/rollforward-patterns", "--output", str(dest)],
        )
        assert result.exit_code == 0
        assert (dest / "01_single_state_fund.py").exists()

    def test_unknown_name_error_names_patterns(self):
        """The unknown-name error lists patterns among the available targets."""
        result = runner.invoke(tutorial_app, ["init", "no-such-tutorial"])
        assert result.exit_code != 0
        assert "rollforward-patterns" in result.output


class TestTutorialCheck:
    """Tests for `gspio tutorial check`."""

    def test_check_pattern_runs_all_scripts(self):
        """Checking a pattern collection runs its numbered scripts (gh#94).

        The scripts assert internally against closed-form expectations, so a
        clean exit is a real verification, not just a smoke run.
        """
        result = runner.invoke(tutorial_app, ["check", "rollforward-patterns"])
        assert result.exit_code == 0
        assert "PASS" in result.output


class TestACopyIsTheWholeLevel:
    """A copied level holds what the level teaches with, and all of it runs."""

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_copy_has_the_model_the_readme_and_the_steps(
        self, copies: dict[str, Path], level: str
    ) -> None:
        """The base model is on top, and the level's own files are beside it."""
        source = get_tutorials_dir() / level
        copy = copies[level]
        assert (copy / "model.py").is_file()
        assert (copy / "README.md").is_file()
        assert not (copy / "base").exists()
        assert not (copy / "stress").exists()

        def steps(root: Path) -> set[Path]:
            return {
                p.relative_to(root)
                for p in (root / "steps").rglob("*")
                if "__pycache__" not in p.parts
            }

        assert steps(copy) >= steps(source)

    def test_a_pattern_defaults_to_its_own_name(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A pattern's folder is its bare name, without ``patterns/``."""
        monkeypatch.chdir(tmp_path)
        result = runner.invoke(tutorial_app, ["init", "disability-income"])
        assert result.exit_code == 0, result.output
        assert (tmp_path / "disability-income" / "README.md").is_file()

    @pytest.mark.parametrize("level", LEVELS)
    def test_every_script_in_the_copy_runs(
        self, copies: dict[str, Path], level: str
    ) -> None:
        """The base model and each step run from the copied folder."""
        copy = copies[level]
        scripts = [
            copy / "model.py",
            *sorted((copy / "steps").glob("*/model.py")),
            *sorted((copy / "steps").glob("*/run_scenarios.py")),
        ]
        failed = {
            str(script.relative_to(copy)): done.stderr[-2000:]
            for script in scripts
            if (done := _run(copy, str(script.relative_to(copy)))).returncode
        }
        assert not failed, failed

    def test_the_reconciliations_run_in_a_copy(self, copies: dict[str, Path]) -> None:
        """Level 3's step and level 4's script both find level 4's reference."""
        step = "steps/06-reconcile/reconcile.py"
        fixed = _run(copies["level-3-mini-va"], step, "--model", "fixed")
        assert fixed.returncode == 0, fixed.stdout + fixed.stderr
        full = _run(copies["level-4-lifelib"], "reconcile.py")
        assert full.returncode == 0, full.stdout + full.stderr

    @pytest.mark.parametrize("level", LEVELS)
    def test_the_readme_names_files_the_copy_has(
        self, copies: dict[str, Path], level: str
    ) -> None:
        """Every script a README says to run is where the README says it is."""
        copy = copies[level]
        named = [
            word
            for readme in [copy / "README.md", *copy.glob("steps/*/README.md")]
            for line in readme.read_text(encoding="utf-8").splitlines()
            if line.startswith(("uv run python ", "uv run gspio run "))
            for word in line.split()
            if word.endswith(".py")
        ]
        assert named
        assert [name for name in named if not (copy / name).is_file()] == []


class TestThePointsFiles:
    """Levels 1 to 3 list their policies, and hold them as a file for gspio."""

    @pytest.mark.parametrize("level", INLINE_LEVELS)
    def test_the_file_is_the_policies_the_model_lists(self, level: str) -> None:
        """A change to the inline policies has to be made in the file too."""
        base = get_tutorials_dir() / level / "base"
        inline = runpy.run_path(str(base / "model.py"), run_name="read")["MODEL_POINTS"]
        assert_frame_equal(
            pl.read_parquet(base / "model_points.parquet"), pl.DataFrame(inline)
        )

    @pytest.mark.parametrize("level", INLINE_LEVELS)
    def test_the_readmes_audit_command_works(
        self, copies: dict[str, Path], level: str
    ) -> None:
        """The export command is in the README, and writes both files."""
        copy = copies[level]
        command = (
            "audit export model.py model_points.parquet "
            "-o model.audit.json --html model.html"
        )
        assert f"uv run gspio {command}" in (copy / "README.md").read_text(
            encoding="utf-8"
        )
        done = _run(copy, "-m", "gaspatchio.cli", *command.split())
        assert done.returncode == 0, done.stdout + done.stderr
        assert (copy / "model.audit.json").is_file()
        assert (copy / "model.html").is_file()
