# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A mortality read that states a miss policy runs under it (11.1.10).

A ``mortality.at`` node may carry its base's miss policy under ``on_missing``,
read as 11.1.24 states it: ``raise``, ``nan``, or ``fill`` with
``fill_value``. The Polars lowering read the registered table's policy and
ignored the node's, so a file stating ``fill`` raised on a missing key where
it asked for the fill. Where the node states none it runs under ``raise``,
as every consumer of the record reads it.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import Call
from gaspatchio.assumptions import Table
from gaspatchio.frame.lowering import lower_polars
from gaspatchio.mortality import MortalityTable

_BOOK = pl.DataFrame({"age": [40, 99]})


def _read() -> Call:
    mortality = MortalityTable(
        table=Table(
            name="a_mortality_read_states_its_miss_policy",
            source=pl.DataFrame({"age": [40, 41], "qx": [0.01, 0.02]}),
            dimensions={"age": "age"},
            value="qx",
        ),
        age_basis="age_last_birthday",
        structure="aggregate",
    )
    node = mortality.at(age=ActuarialFrame(_BOOK).age)._node  # noqa: SLF001 -- the recorded op-tree
    assert isinstance(node, Call)
    return node


def _stating(**policy: Any) -> Call:  # noqa: ANN401 -- an attribute value
    node = _read()
    return replace(node, attrs=(*node.attrs, *policy.items()))


def _answers(node: Call) -> list[float | None]:
    return _BOOK.select(lower_polars(node).alias("q"))["q"].to_list()


def test_a_stated_fill_answers_the_missing_key_with_it() -> None:
    assert _answers(_stating(on_missing="fill", fill_value=0.5)) == [0.01, 0.5]


def test_a_stated_nan_answers_the_missing_key_with_nan() -> None:
    first, missing = _answers(_stating(on_missing="nan", fill_value=None))
    assert first == 0.01
    assert missing != missing  # noqa: PLR0124 -- NaN is the answer asked for


def test_with_no_stated_policy_a_missing_key_refuses() -> None:
    with pytest.raises(Exception, match="99"):
        _answers(_read())


def test_a_fill_with_no_number_is_refused_by_name() -> None:
    with pytest.raises(TypeError, match="fill_value=None"):
        lower_polars(_stating(on_missing="fill", fill_value=None))
