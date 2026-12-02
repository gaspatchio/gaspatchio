# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ruff: noqa: S101, ANN201, D102
"""Tests for the gspio tutorial CLI commands."""

import subprocess
import sys
from pathlib import Path

TUTORIALS_DIR = (
    Path(__file__).resolve().parent.parent.parent
    / "bindings"
    / "python"
    / "gaspatchio"
    / "tutorials"
)


def run_gspio(*args: str) -> subprocess.CompletedProcess[str]:
    """Run gspio through this interpreter and return the result.

    The installed CLI, run as ``python -m gaspatchio.cli`` by the interpreter
    running the tests, so the test reads the package under test and never
    asks a package manager to resolve -- or build -- the tree it runs in.
    """
    return subprocess.run(  # noqa: S603 -- this interpreter, a fixed argument list
        [sys.executable, "-m", "gaspatchio.cli", *args],
        capture_output=True,
        text=True,
        cwd=TUTORIALS_DIR.parent.parent,  # bindings/python/
        check=False,
    )


class TestTutorialList:
    """Tests for gspio tutorial list."""

    def test_list_shows_all_levels(self):
        result = run_gspio("tutorial", "list")
        assert result.returncode == 0
        for level in range(1, 6):
            assert f"level-{level}" in result.stdout

    def test_list_shows_descriptions(self):
        result = run_gspio("tutorial", "list")
        assert result.returncode == 0
        assert "Hello World" in result.stdout


class TestTutorialInit:
    """Tests for gspio tutorial init."""

    def test_init_copies_model_file(self, tmp_path: Path):
        dest = str(tmp_path / "test-model")
        result = run_gspio("tutorial", "init", "level-1", "--output", dest)
        assert result.returncode == 0
        assert (tmp_path / "test-model" / "model.py").exists()

    def test_init_copies_expected_output(self, tmp_path: Path):
        dest = str(tmp_path / "test-model")
        run_gspio("tutorial", "init", "level-1", "--output", dest)
        assert (tmp_path / "test-model" / "expected_output.txt").exists()

    def test_init_refuses_overwrite(self, tmp_path: Path):
        dest = tmp_path / "test-model"
        dest.mkdir()
        (dest / "model.py").write_text("existing")
        result = run_gspio("tutorial", "init", "level-1", "--output", str(dest))
        assert result.returncode != 0
        assert "already exists" in result.stderr or "already exists" in result.stdout

    def test_init_accepts_short_name(self, tmp_path: Path):
        dest = str(tmp_path / "test-model")
        result = run_gspio("tutorial", "init", "1", "--output", dest)
        assert result.returncode == 0
        assert (tmp_path / "test-model" / "model.py").exists()

    def test_init_rejects_unknown_level(self, tmp_path: Path):
        dest = str(tmp_path / "test-model")
        result = run_gspio("tutorial", "init", "level-99", "--output", dest)
        assert result.returncode != 0


class TestTutorialCheck:
    """Tests for gspio tutorial check."""

    def test_check_level_1_passes(self):
        result = run_gspio("tutorial", "check", "level-1")
        assert result.returncode == 0

    def test_check_rejects_unknown_level(self):
        result = run_gspio("tutorial", "check", "level-99")
        assert result.returncode != 0
