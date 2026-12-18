# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A frame's schema is filtered once per plan, and each read is the caller's own.

The frame keeps the schema it filtered until its plan changes, so a model of
a few state graphs does not test thousands of hidden columns on every read.
A caller that changes the schema it was handed changes nothing a later read
sees, and a changed plan is read afresh.
"""

from __future__ import annotations

import polars as pl

from gaspatchio import ActuarialFrame


def test_changing_a_schema_read_changes_no_later_read() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [40], "sum_assured": [100.0]}))
    read = af.schema
    read.pop("age")
    read["invented"] = pl.Int64()
    assert af.schema == pl.Schema({"age": pl.Int64(), "sum_assured": pl.Float64()})
    assert af.schema is not af.schema


def test_a_changed_plan_is_read_afresh() -> None:
    af = ActuarialFrame(pl.DataFrame({"age": [40]}))
    assert list(af.schema) == ["age"]
    af.next_age = af.age + 1
    assert list(af.schema) == ["age", "next_age"]
