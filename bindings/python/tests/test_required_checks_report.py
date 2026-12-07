# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The viewer and locked-JAX checks report on every pull request.

Both are required on ``main``. A required check that never reports blocks the
merge for good, so neither workflow filters ``pull_request`` by path: a
``changes`` job diffs the pull request instead, and a fixed-name gate job
always reports. These tests hold the shape that makes that true, and hold the
``changes`` job's pathspecs to the ``push`` filter, so the two cannot drift
apart and leave a pull request testing less than a push to ``main`` does.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"

# workflow file -> the gate job's check name, which main's ruleset requires.
GATES = {
    "viewer.yml": "Viewer (required)",
    "jax.yml": "JAX locked (required)",
}


def _trigger_block(text: str, event: str) -> str:
    """Return the lines of one trigger under ``on:``, up to the next trigger."""
    match = re.search(
        rf"^  {event}:\n((?:(?:    .*)?\n)*?)(?=^  \S|^\S)", text, re.MULTILINE
    )
    assert match, f"no `{event}:` trigger"
    return match.group(1)


def _push_paths(text: str) -> list[str]:
    block = _trigger_block(text, "push")
    inline = re.search(r"paths:\s*\[(.*)\]", block)
    if inline:
        return [p.strip().strip("'\"") for p in inline.group(1).split(",")]
    return re.findall(r"^      - '([^']+)'$", block, re.MULTILINE)


def _changes_pathspecs(text: str) -> list[str]:
    return re.findall(r"':\(glob\)([^']+)'", text)


@pytest.mark.parametrize("name", sorted(GATES))
def test_pull_requests_are_not_path_filtered(name: str) -> None:
    """A path-filtered pull_request trigger would leave the gate unreported."""
    text = (WORKFLOWS / name).read_text()
    assert re.search(r"^  pull_request:\n", text, re.MULTILINE), name
    assert _trigger_block(text, "pull_request").strip() == "", (
        f"{name}: pull_request carries a filter, so on a pull request outside "
        "it the required check never reports and the merge is blocked"
    )


@pytest.mark.parametrize("name", sorted(GATES))
def test_the_changes_job_tests_what_a_push_tests(name: str) -> None:
    """The diff's pathspecs are the push filter's paths, in the same order."""
    text = (WORKFLOWS / name).read_text()
    assert _changes_pathspecs(text) == _push_paths(text), (
        f"{name}: the changes job's ':(glob)' pathspecs and the push trigger's "
        "paths differ; move both together"
    )


@pytest.mark.parametrize(("name", "gate"), sorted(GATES.items()))
def test_the_gate_always_reports_under_its_required_name(name: str, gate: str) -> None:
    """The gate has the ruleset's name, runs whatever came before, and is unique.

    Only a pull_request run may carry that name: the ruleset matches a check
    by name alone, and a push to the pull request's branch runs on the branch
    head, not the merge, so its result must not answer for the pull request.
    """
    text = (WORKFLOWS / name).read_text()
    spelled = (
        f"name: ${{{{ github.event_name == 'pull_request' && '{gate}' || "
        f"'{gate.removesuffix(' (required)')} (not a pull request)' }}}}\n"
    )
    assert text.count(f"'{gate}'") == 1, f"{name}: {gate!r} appears more than once"
    assert text.count(spelled) == 1, (
        f"{name}: the gate must be named {gate!r} on a pull_request run only"
    )
    job = text.split(spelled, 1)[1]
    assert re.match(r"\s*needs: \[changes, [a-z-]+\]\n\s*if: always\(\)\n", job), (
        f"{name}: {gate!r} must need the paths job and the tests, and run always()"
    )
