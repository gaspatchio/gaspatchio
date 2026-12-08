# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A mortality read states its base's miss policy where it is not raise (11.1.10).

A ``mortality.at`` read carries ``on_missing`` where its base answers a miss
with a NaN or a fill -- ``fill_value`` beside a fill -- and carries neither
key over a base that raises, so that record is unchanged. A read that states
no policy runs under ``raise`` on every engine, whatever table is registered
under the name, so a record written before the policy travelled refuses a
miss on a NaN or fill base.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph.graph_builder import fold
from gaspatchio.frame.lowering import lower_polars
from gaspatchio.mortality import MortalityTable

_BOOK = pl.DataFrame({"age": [40, 99]})
_RATES = pl.DataFrame({"age": [40, 41], "qx": [0.01, 0.02]})


def _mortality(name: str, on_missing: Any) -> MortalityTable:  # noqa: ANN401 -- a policy
    return MortalityTable(
        table=Table(
            name=name,
            source=_RATES,
            dimensions={"age": "age"},
            value="qx",
            on_missing=on_missing,
        ),
        age_basis="age_last_birthday",
        structure="aggregate",
    )


def _read(on_missing: Any, name: str) -> tuple[ActuarialFrame, Call]:  # noqa: ANN401
    af = ActuarialFrame(_BOOK)
    af.q = _mortality(name, on_missing).at(age=af.age)
    tree = fold(af).op_trees["q@1"]
    assert isinstance(tree, Call)
    return af, tree


def test_a_raise_base_writes_no_policy_so_its_record_is_unchanged() -> None:
    _, tree = _read("raise", "a_raise_base_states_nothing")
    keys = [key for key, _ in tree.attrs]
    assert "on_missing" not in keys
    assert "fill_value" not in keys
    assert keys == [
        "mortality",
        "structure",
        "age_basis",
        "dimensions",
        "table",
        "table_fingerprint",
    ]


def test_a_nan_base_writes_nan_and_no_fill() -> None:
    af, tree = _read("nan", "a_nan_base_states_nan")
    attrs = dict(tree.attrs)
    assert attrs["on_missing"] == "nan"
    assert "fill_value" not in attrs
    first, missing = af.collect()["q"].to_list()
    assert first == 0.01
    assert missing != missing  # noqa: PLR0124 -- NaN is the answer asked for


def test_a_fill_base_writes_the_fill_and_its_number() -> None:
    af, tree = _read(0.5, "a_fill_base_states_its_fill")
    attrs = dict(tree.attrs)
    assert attrs["on_missing"] == "fill"
    assert attrs["fill_value"] == 0.5
    assert af.collect()["q"].to_list() == [0.01, 0.5]


def test_a_record_that_states_no_policy_refuses_on_a_nan_base() -> None:
    """A record written before the policy travelled: its read now raises."""
    _, tree = _read("nan", "a_nan_base_read_by_an_older_record")
    older = replace(
        tree,
        attrs=tuple(
            (key, value)
            for key, value in tree.attrs
            if key not in {"on_missing", "fill_value"}
        ),
    )
    with pytest.raises(Exception, match="99"):
        _BOOK.select(lower_polars(older).alias("q"))
