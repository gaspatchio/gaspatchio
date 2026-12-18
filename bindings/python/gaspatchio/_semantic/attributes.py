# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The attribute keys each core operation defines (section 11).

A call's attributes are its configuration: ``reverse`` on
``projection.accumulate``, ``decimals`` and ``mode`` on ``round``. A reader that
meets a key its operation does not define cannot know what the key asks for,
so it refuses the call by name rather than run the formula without it. That
is what lets a later version add configuration as a key: a reader that
predates the key refuses the file instead of computing something else.

The table covers the core vocabulary only. An extension domain's operations
are defined by whoever registers them, so their keys are not checked here.
It is the signature schedule (11.1.11) as code: ``tests/graph/test_attribute_keys.py``
holds the two equal in both directions, so a key the schedule lists cannot be
refused and a key it does not list cannot be accepted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

ATTRIBUTE_KEYS: Final[Mapping[str, frozenset[str]]] = {
    "abs": frozenset(),
    "add": frozenset(),
    "and": frozenset(),
    "cbrt": frozenset(),
    "ceil": frozenset(),
    "clip": frozenset({"bounds"}),
    "cum_prod": frozenset({"reverse"}),
    "cum_sum": frozenset({"reverse"}),
    "curve.discount_factor": frozenset({"curve"}),
    "curve.spot_rate": frozenset({"curve"}),
    "cut": frozenset({"include_breaks", "left_closed"}),
    "date.date_ranges": frozenset({"closed", "interval"}),
    "date.months_between": frozenset(),
    "date.offset_by": frozenset({"duration"}),
    "date.to_period": frozenset({"freq"}),
    "div": frozenset(),
    "eq": frozenset(),
    "excel.days": frozenset(),
    "excel.edate": frozenset(),
    "excel.eomonth": frozenset(),
    "excel.from_excel_serial": frozenset({"epoch"}),
    "excel.irr": frozenset({"default_guess"}),
    "excel.pv": frozenset({"fv", "typ"}),
    "excel.round": frozenset({"num_digits"}),
    "excel.yearfrac": frozenset({"basis"}),
    "exp": frozenset(),
    "fill_nan": frozenset(),
    "fill_null": frozenset(),
    "finance.compound": frozenset({"periods_per_year", "rate"}),
    "finance.discount": frozenset(),
    "finance.discount_factor": frozenset({"method"}),
    "finance.present_value": frozenset(),
    "finance.to_monthly": frozenset({"method"}),
    "floor": frozenset(),
    "floordiv": frozenset(),
    "ge": frozenset(),
    "gt": frozenset(),
    "is_finite": frozenset(),
    "is_in": frozenset({"nulls_equal"}),
    "is_infinite": frozenset(),
    "is_nan": frozenset(),
    "is_not_nan": frozenset(),
    "is_not_null": frozenset(),
    "is_null": frozenset(),
    "join": frozenset({"how", "on", "on_missing", "right_fingerprint"}),
    "le": frozenset(),
    "list.get": frozenset(),
    "list.reverse": frozenset(),
    "list.slice": frozenset(),
    "log": frozenset(),
    "log10": frozenset(),
    "log1p": frozenset(),
    "lookup": frozenset({"fill_value", "on_missing", "table", "table_fingerprint"}),
    "lookup.interpolated": frozenset(
        {
            "extrapolate",
            "fill_value",
            "interpolate",
            "on_missing",
            "table",
            "table_fingerprint",
        }
    ),
    "lt": frozenset(),
    "max": frozenset(),
    "mean": frozenset(),
    "min": frozenset(),
    "mod": frozenset(),
    "mortality.at": frozenset(
        {
            "age_basis",
            "dimensions",
            "fill_value",
            "mortality",
            "on_missing",
            "select_period",
            "structure",
            "table",
            "table_fingerprint",
        }
    ),
    "mul": frozenset(),
    "ne": frozenset(),
    "norm_cdf": frozenset(),
    "not_": frozenset(),
    "or": frozenset(),
    "pow": frozenset(),
    "projection.accumulate": frozenset({"reverse"}),
    "projection.accumulate_steps": frozenset({"reverse", "steps"}),
    "projection.at_period": frozenset({"relative_period"}),
    "projection.broadcast_to_periods": frozenset(),
    "projection.cumulative_survival": frozenset({"from_survival", "start_at"}),
    "projection.next_period": frozenset(),
    "projection.previous_period": frozenset(),
    "projection.prospective_value": frozenset({"discount_kind", "timing"}),
    "projection.remaining_sum": frozenset(),
    "projection.with_period": frozenset({"period", "value"}),
    "projection_frame.anniversary_mask": frozenset({"schedule"}),
    "projection_frame.period_dates": frozenset({"schedule"}),
    "projection_frame.t_years": frozenset({"schedule"}),
    "projection_frame.year_fractions": frozenset({"schedule"}),
    "projection_set": frozenset(
        {
            "frequency",
            "issue_age_column",
            "n_periods",
            "schedule_source_sha",
            "start",
            "step_years",
            "steps_per_year",
            "until",
            "until_value",
            "valuation_date",
        }
    ),
    "replace": frozenset(),
    "rollforward": frozenset({"fingerprint", "schedule"}),
    "rollforward.increment": frozenset({"fingerprint", "label", "schedule", "shared"}),
    "rollforward.state": frozenset(
        {"fingerprint", "point", "schedule", "shared", "state"}
    ),
    "rollforward.struct": frozenset({"fingerprint", "schedule"}),
    "round": frozenset({"decimals", "mode"}),
    "round_sig_figs": frozenset({"digits"}),
    "schedule.anniversary_mask": frozenset({"schedule"}),
    "schedule.contract_boundary": frozenset({"end_date_column", "schedule"}),
    "schedule.is_in_force": frozenset({"end_date_column", "schedule"}),
    "schedule.per_policy_period_count": frozenset({"schedule"}),
    "schedule.per_policy_period_dates": frozenset({"schedule"}),
    "schedule.period_dates": frozenset({"schedule"}),
    "schedule.year_fractions": frozenset({"schedule"}),
    "sign": frozenset(),
    "sqrt": frozenset(),
    "state_graph": frozenset({"bases", "fingerprint", "schedule"}),
    "state_graph.cashflow": frozenset(
        {"bases", "fingerprint", "given", "payment", "schedule"}
    ),
    "state_graph.held": frozenset(
        {"bases", "fingerprint", "given", "payment", "schedule", "state"}
    ),
    "state_graph.movements": frozenset(
        {"bases", "dst", "fingerprint", "given", "schedule", "src"}
    ),
    "state_graph.occupancy": frozenset(
        {"bases", "fingerprint", "given", "schedule", "state"}
    ),
    "state_graph.value0": frozenset(
        {"bases", "fingerprint", "given", "payment", "schedule"}
    ),
    "str.to_date": frozenset({"exact", "format", "strict"}),
    "sub": frozenset(),
    "sum": frozenset(),
    "to_float": frozenset(),
    "to_integer": frozenset(),
    "to_list": frozenset(),
    "to_text": frozenset(),
}


def undefined_attributes(
    name: str, attrs: Iterable[tuple[str, object]]
) -> list[tuple[str, object]]:
    """Return the attributes a core operation does not define, in call order.

    An identifier outside the core vocabulary returns nothing: its keys are
    its registry's to define.
    """
    defined = ATTRIBUTE_KEYS.get(name)
    if defined is None:
        return []
    return [(key, value) for key, value in attrs if key not in defined]


def undefined_attribute_message(name: str, undefined: list[tuple[str, object]]) -> str:
    """Say which attribute a call carries that its operation does not define."""
    defined = sorted(ATTRIBUTE_KEYS.get(name, ()))
    listed = "; ".join(f"{key!r} = {value!r}" for key, value in undefined)
    noun = "attribute" if len(undefined) == 1 else "attributes"
    takes = (
        f"It takes {', '.join(repr(key) for key in defined)}."
        if defined
        else "It takes no attributes."
    )
    return (
        f"{name!r} carries the {noun} {listed}, which the operation does not "
        f"define, so it is refused rather than run without it. {takes} A file "
        "written by a later version of gaspatchio can carry configuration this "
        "reader does not know; read it with that version."
    )
