# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A key a core operation does not define is refused, not run without (section 11).

On 1.0.0 this engine's ``accumulate`` lowering read ``reverse`` and nothing
else, so a record carrying ``"floor": 1e9`` beside it ran to an unfloored
balance and said nothing: a file a later version wrote lost part of its
formula on an earlier reader. The engine now refuses the call by name, the
operation, the key and its value, before it lowers anything.
"""

from __future__ import annotations

import pytest

from gaspatchio.engines.format import ATTRIBUTE_KEYS
from gaspatchio_jax.lowerings import LOWERINGS
from tests.test_lowerings_projection import _call, _column, answered, refused

_OPERANDS = {
    "initial": {"dtype": "f64", "values": [0.0]},
    "multiplier": {"dtype": "list[f64]", "values": [[1.0, 1.0, 1.0]]},
    "addend": {"dtype": "list[f64]", "values": [[1.0, 2.0, 3.0]]},
}
_ARGS = [_column("initial"), _column("multiplier"), _column("addend")]


def test_a_floor_on_accumulate_is_refused_by_name() -> None:
    report = refused(
        _call("projection.accumulate", _ARGS, {"reverse": False, "floor": 1e9}),
        _OPERANDS,
        "list[f64]",
    )
    assert "'projection.accumulate'" in report
    assert "'floor' = 1000000000.0" in report


def test_the_same_call_without_it_answers() -> None:
    answers = answered(
        _call("projection.accumulate", _ARGS, {"reverse": False}),
        _OPERANDS,
        "list[f64]",
    )
    assert answers[0] == pytest.approx([1.0, 3.0, 6.0])


def test_an_operation_with_no_keys_refuses_any() -> None:
    report = refused(
        _call("abs", [_column("x")], {"scale": 2}),
        {"x": {"dtype": "f64", "values": [-1.0]}},
        "f64",
    )
    assert "'abs'" in report
    assert "'scale' = 2" in report


def test_every_key_this_engine_reads_is_one_the_table_defines() -> None:
    # A key a lowering here declares, but the table does not, would be refused
    # before the lowering could read it: mortality.at's on_missing and
    # fill_value (11.1.10) were, until this test.
    missing = {}
    for name, (_, capability) in LOWERINGS.items():
        if name not in ATTRIBUTE_KEYS:
            continue
        keys = (
            set(capability.attrs or {})
            | set(capability.attr_bounds or {})
            | set(capability.attrs_required)
            | set(capability.attrs_numeric)
            | set(capability.attrs_folded)
        )
        for stated, (deciding, _) in (capability.attrs_required_when or {}).items():
            keys |= {stated, deciding}
        if keys - ATTRIBUTE_KEYS[name]:
            missing[name] = sorted(keys - ATTRIBUTE_KEYS[name])
    assert missing == {}
