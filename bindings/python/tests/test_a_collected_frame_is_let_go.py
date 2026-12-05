# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A frame that was collected and let go is gone, and its values with it.

The note a collect leaves -- so a later frame can say which columns this one
calculated -- must not keep the frame alive. A run that collects once per
batch would otherwise hold every batch's values until the process ends.
"""

from __future__ import annotations

import datetime
import gc
import weakref

import polars as pl

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.base import _COMPUTED_VALUES


def _a_projected_frame() -> ActuarialFrame:
    af = ActuarialFrame(
        pl.DataFrame({"policy_id": [1, 2], "age": [40, 50], "q": [0.01, 0.02]})
    )
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="maximum_age",
        until_value=45,
        issue_age_column="age",
        frequency="annual",
    )
    loading = Table(
        name="let_go_loading",
        source=pl.DataFrame({"age": list(range(131)), "loading": [1.0] * 131}),
        dimensions={"age": "age"},
        value="loading",
    )
    af.attained_age = af.age + af.month // 12
    af.loading = loading.lookup(age=af.attained_age)
    af.qx = af.q * af.loading
    af.survival = af.qx.projection.cumulative_survival()
    af.older = when(af.age > 45).then(af.survival).otherwise(0.0)
    af.reserve = af.older.projection.previous_period()
    return af


def test_a_collected_frame_is_let_go_with_its_values() -> None:
    gc.collect()
    noted_before = len(_COMPUTED_VALUES._noted)  # noqa: SLF001 -- the registry under test
    af = _a_projected_frame()
    af.collect()
    values = weakref.ref(af._collected_values)  # noqa: SLF001 -- what the note holds
    frame = weakref.ref(af)

    del af
    gc.collect()

    assert frame() is None
    assert values() is None
    assert len(_COMPUTED_VALUES._noted) == noted_before  # noqa: SLF001
