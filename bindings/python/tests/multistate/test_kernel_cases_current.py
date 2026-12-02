# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The kernel's own cases, committed as data for the JAX engine's fold to meet.

The engine's venv holds the core as a wheel, without these tests, so its fold
is held to a committed file instead: every case laid out here and folded by
the kernel. These tests fold each committed row again and hold the file's
answer to the kernel, and hold the committed inputs to what the cases lay out
today. Floats are compared by their written form, where ``==`` would call
``-0.0`` and ``+0.0`` one number and the signed-zero cases exist to tell them
apart.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import pytest
from polars.exceptions import ComputeError

from gaspatchio import _shape
from gaspatchio.frame.lowering import artefacts
from tests.multistate.dump_kernel_cases import FIXTURE, dump, fold_row

MAX_BYTES = 400_000
REGENERATE = "Regenerate it with .venv/bin/python -m tests.multistate.dump_kernel_cases"
# What a case feeds the kernel; the kernel's answer to them is checked by folding.
INPUTS = ("kwargs", "row", "payload", "forces")
# Past the rung at K, cell (K+1, K+1) comes first and no life reaches it: a life
# entering at its first period, 1, has K+1 periods in the state only at K+2.
FIRST_REACHED_PAST_THE_RUNG = 1


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


def _exactly(value: Any) -> str:  # noqa: ANN401 -- any JSON value
    """Write ``value`` so that two floats compare equal only with the same bits."""
    return json.dumps(value, sort_keys=True)


def _committed() -> list[dict[str, Any]]:
    assert FIXTURE.exists(), f"{FIXTURE} is missing: {REGENERATE}"
    cases: list[dict[str, Any]] = json.loads(FIXTURE.read_text("utf-8"))["cases"]
    return cases


def test_every_committed_row_folds_to_its_committed_answer() -> None:
    """The kernel's arithmetic is IEEE on every platform, so this holds on all."""
    for case in _committed():
        answer = fold_row(case["kwargs"], case["row"])
        if _exactly(answer) != _exactly(case["answer"]):
            pytest.fail(f"case '{case['name']}': the kernel now answers otherwise")


@pytest.mark.skipif(
    sys.platform != "linux",
    reason=(
        "the cases' inputs pass through the platform's exp and pow, so another "
        "platform's C library can lay them out a bit apart from the committed file"
    ),
)
def test_the_committed_inputs_are_what_the_cases_lay_out_today() -> None:
    committed = _committed()
    fresh = dump()["cases"]

    assert [case["name"] for case in committed] == [case["name"] for case in fresh]
    for got, want in zip(fresh, committed, strict=True):
        assert set(got) == set(want), got["name"]
        for member in INPUTS:
            if _exactly(got.get(member)) != _exactly(want.get(member)):
                pytest.fail(
                    f"case '{got['name']}': {member} is not what the committed "
                    f"file holds. {REGENERATE}"
                )


def test_the_pool_check_compares_the_committed_cells_with_the_rung() -> None:
    """A rate moved off the rung at a cell a life reaches is refused by the kernel."""
    pooled = [
        (case, name)
        for case in _committed()
        for name, values in case["row"].items()
        if name.startswith("past_") and values
    ]
    assert len(pooled) == 1, [name for _, name in pooled]
    case, name = pooled[0]
    moved = list(case["row"][name])
    moved[FIRST_REACHED_PAST_THE_RUNG] += 1e-9

    with pytest.raises(ComputeError, match="the pooled rung"):
        fold_row(case["kwargs"], {**case["row"], name: moved})


def test_the_committed_cases_stay_small_enough_to_keep_in_the_repository() -> None:
    assert FIXTURE.stat().st_size < MAX_BYTES
