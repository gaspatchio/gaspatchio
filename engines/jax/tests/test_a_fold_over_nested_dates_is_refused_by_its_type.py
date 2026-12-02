# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The least or the greatest of a run of dates is refused by its type, nested or not.

This engine folds ``min`` and ``max`` over flags, decimals and whole numbers.
A bare date column was refused by its type before anything was compiled. A
run of dates a calculation made -- a ``when`` choosing between two dates, a
reversed run -- carries no type on the record the check reads, so the check
passed it on, and the fold filled a whole-number array from an infinity:
a raw ``OverflowError`` instead of an answer or a refusal. It is now refused
by its type there too, with the engine's own report (ruled 2026-11-30).
"""

from __future__ import annotations

import datetime
import json
from typing import TYPE_CHECKING

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.engines import engine_named
from gaspatchio.engines.protocol import FrameSink
from gaspatchio.engines.report import EngineRefusal
from gaspatchio.frame.graph import GraphExporter

if TYPE_CHECKING:
    from collections.abc import Callable

_DATES = pl.List(pl.Date)


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "pid": pl.Series([1, 2], dtype=pl.Int64),
            "paid": pl.Series(
                [[False, True, True], [True, False, True]], dtype=pl.List(pl.Boolean)
            ),
            "amount": pl.Series([[0.0, 80.0, 120.0], [10.0, 0.0, 5.0]]),
            "period_end": pl.Series(
                [
                    [
                        datetime.date(2024, 1, 31),
                        datetime.date(2024, 2, 29),
                        datetime.date(2024, 3, 31),
                    ]
                ]
                * 2
            ).cast(_DATES),
        }
    )


_FAR = datetime.date(2099, 12, 31)
_NEAR = datetime.date(1900, 1, 1)


@pytest.mark.parametrize(
    "folded",
    [
        lambda af: when(af.paid).then(af.period_end).otherwise(_FAR).list.min(),
        lambda af: when(af.paid).then(af.period_end).otherwise(_NEAR).list.max(),
        lambda af: af.period_end.list.reverse().list.min(),
        lambda af: af.period_end.list.min(),
    ],
    ids=["first claim date", "last claim date", "reversed run", "bare column"],
)
def test_a_fold_over_dates_is_refused_by_its_type(
    folded: Callable[[ActuarialFrame], object],
) -> None:
    af = ActuarialFrame(_book())
    af.answer = folded(af)
    af.collect()
    document = json.loads(GraphExporter(af).export(profile="executable"))

    with pytest.raises(EngineRefusal) as refused:
        engine_named("jax").run(document, _book(), FrameSink())

    assert "date" in refused.value.report.render()


def test_a_fold_over_a_nested_run_of_decimals_still_answers() -> None:
    af = ActuarialFrame(_book())
    af.answer = when(af.paid).then(af.amount).otherwise(0.0).list.max()
    expected = af.collect()["answer"].to_list()
    document = json.loads(GraphExporter(af).export(profile="executable"))

    answered = engine_named("jax").run(document, _book(), FrameSink()).columns

    assert answered["answer"].to_list() == expected
