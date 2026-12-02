# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The line or value a finding names is the same on every run.

A period's opening and closing value of one quantity can lean by the same
amount in total, so their shares differ only in the last bits a sum's
order leaves. N2 named one on one run and the other on the next. Shares
equal to twelve digits are a tie, broken by policy and then variable.
"""

from __future__ import annotations

from dataclasses import replace

import polars as pl

from gaspatchio.grading._rule import largest_first

from .test_grade_report import _codes, _report, _totals

_SHARE = 0.05


def _lines(first: str, second: str, *, nudge: float) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy": ["1", "1"],
            "variable": [first, second],
            "share": [_SHARE, _SHARE * (1 + nudge)],
        }
    )


def test_n2_names_the_same_line_whichever_share_the_sum_left_larger() -> None:
    named = set()
    for first, second in [("av_open", "av_close"), ("av_close", "av_open")]:
        for nudge in (2**-50, -(2**-50)):
            totals = replace(
                _totals([100.0, 200.0, 300.0]),
                policy_failures=_lines(first, second, nudge=nudge),
            )
            named.add(_codes(_report(totals))["N2"].where)

    assert named == {"av_close, policy 1"}


def test_a_share_larger_beyond_the_last_digits_still_comes_first() -> None:
    lines = _lines("av_close", "av_open", nudge=1e-6)

    assert largest_first(lines, "policy", "variable")["variable"][0] == "av_open"


def test_values_tied_on_their_share_come_in_policy_variable_period_order() -> None:
    values = pl.DataFrame(
        {
            "policy": ["2", "1", "1", None],
            "variable": ["claims", "reserve", "claims", "claims"],
            "period": [0, 3, 3, 1],
            "share": [0.004, 0.004 * (1 + 2**-50), 0.004, None],
        }
    )

    ordered = largest_first(values, "policy", "variable", "period")

    assert ordered.select("policy", "variable").rows() == [
        ("1", "claims"),
        ("1", "reserve"),
        ("2", "claims"),
        (None, "claims"),
    ]
