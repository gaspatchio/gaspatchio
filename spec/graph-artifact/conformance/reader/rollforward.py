# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Independent BOP/EOP execution over the stated compilation subset."""

from __future__ import annotations

import calendar
import hashlib
import json
import math
from datetime import date

from .finance import recipe_for
from .shared import Column, DomainRefusal

_FIELDS = {
    "points",
    "states",
    "increments",
    "track_increments",
    "lapse_when_all_non_positive",
    "contract_boundary",
    "engine_binding",
    "batch_axes",
    "schedule",
}

# What one operand of an admitted operation is, and the column types each
# admits. A rate is a number; a gate is a test; neither takes the other's.
AMOUNT, LIFT, GATE, BALANCE = "amount", "lift", "gate", "balance"
_NUMERIC = ("f64", "list[f64]")
_PREDICATE = ("bool", "list[bool]")


def compiled_identity(body: dict) -> str:
    """Return a compiled machine's identity, recomputed from its body (section 12.1).

    The section 12.3 recipe grammar over the members a published body holds,
    less its ``schedule``, which is the data the machine runs over and not an
    operation it applies. Taken over the members the format defines and no
    others, so a member the closed schema does not hold is an edit no
    identity covers. The canonical JSON is sorted-key, compact and ASCII,
    under ``sha256:``.
    """
    form = {key: body[key] for key in sorted(_FIELDS - {"schedule"})}
    data = json.dumps(
        form, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _check_identity(body: dict, fingerprint: str) -> None:
    """Refuse a body that does not hash to the fingerprint the call files it under.

    Checked before anything the body says is read: a machine edited under its
    published key would otherwise run, and report a wrong balance as a right
    one. A body missing a member, holding one the closed schema does not, or
    holding a value the grammar cannot write, has no identity to reach, and
    is refused with the one that hashes elsewhere.
    """
    try:
        recomputed = compiled_identity(body)
    except (AttributeError, KeyError, TypeError, ValueError) as unhashable:
        raise DomainRefusal("rollforward-payload-identity") from unhashable
    if recomputed != fingerprint or set(body) != _FIELDS:
        raise DomainRefusal("rollforward-payload-identity")


def _check_schedule(body: dict, tree: dict) -> None:
    """Refuse a machine run on another schedule than the call names (section 16).

    The ``schedule`` member stands outside the identity, so a body moved onto
    another schedule still reaches its key: the call's own ``schedule`` is
    what says which axis the machine runs over, and a call and machine naming
    two have no single period count.
    """
    if body["schedule"] != tree["attrs"].get("schedule"):
        raise DomainRefusal("rollforward-schedule-disagrees")


def compilation_for(tree: dict, compilations: dict) -> dict:
    body = compilations.get(tree["attrs"]["fingerprint"])
    if body is None:
        raise DomainRefusal("compilation-missing")
    _check_identity(body, tree["attrs"]["fingerprint"])
    _check_schedule(body, tree)
    required = {
        "points": ["bop", "eop"],
        "engine_binding": "portable",
        "batch_axes": ["policy"],
        "contract_boundary": None,
        "lapse_when_all_non_positive": [],
    }
    if any(body[key] != value for key, value in required.items()):
        raise DomainRefusal("rollforward-capability")
    tracking = tree["name"] == "rollforward.increment"
    if body["track_increments"] is not tracking:
        raise DomainRefusal("rollforward-tracking-capability")
    return body


def machine_periods(body: dict, assumptions: list[dict]) -> int:
    recipe = recipe_for("schedule", body["schedule"], assumptions)
    if recipe["kind"] == "fixed_step":
        # 16.1's second form: a fixed step supplies T and nothing else.
        periods = recipe["n_periods"]
        if (
            set(recipe)
            not in (
                {"kind", "n_periods", "step_years"},
                {"kind", "n_periods", "steps_per_year"},
            )
            or type(periods) is not int
            or periods < 0
        ):
            raise DomainRefusal("rollforward-schedule-capability")
        return periods
    required = {
        "kind": "from_calendar_grid",
        "frequency": "1M",
        "calendar": "NullCalendar",
        "convention": "Unadjusted",
        "day_count": "OneTwelfth",
        "anchor": "month_end",
    }
    if any(recipe.get(key) != value for key, value in required.items()):
        raise DomainRefusal("rollforward-schedule-capability")
    start = date.fromisoformat(recipe["start_date"])
    periods = recipe["n_periods"]
    if (
        start.day != calendar.monthrange(start.year, start.month)[1]
        or type(periods) is not int
        or periods < 0
    ):
        raise DomainRefusal("rollforward-schedule-capability")
    return periods


def state_reference(name: str, states: set[str]) -> tuple[str, str]:
    parts = name.split("@")
    if len(parts) != 2 or parts[0] not in states or parts[1] not in {"bop", "eop"}:
        raise DomainRefusal("rollforward-state-reference")
    return parts[0], parts[1]


def column_binding(
    operand: dict, inputs: dict[str, Column], periods: int, dtypes: tuple[str, ...]
) -> None:
    if operand.get("op") != "col" or operand.get("name") not in inputs:
        raise DomainRefusal("rollforward-column-binding")
    column = inputs[operand["name"]]
    if column.dtype not in dtypes:
        raise DomainRefusal("rollforward-column-type")
    for row in column.values:
        if column.listed and (row is None or len(row) != periods):
            raise DomainRefusal("rollforward-period-count")
        cells = row if column.listed else [row]
        if any(value is None or not math.isfinite(value) for value in cells):
            raise DomainRefusal("rollforward-nonfinite-input")


def floor_bound(settings: dict) -> float | None:
    # A floor's lower bound is configuration and not an amount, so it travels
    # in the settings rather than as an operand. None is "no such bound".
    value = settings.get("value")
    if set(settings) != {"value"} or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def operation_contract(operation: dict, states: set[str]) -> tuple[str, ...]:
    # Returns what each operand is, positionally: an amount the operation
    # applies, the state a ratchet lifts to, the test that gates it, or the
    # running balance the operation's own shape consumes.
    target, point = state_reference(operation["target"], states)
    if point != "eop":
        raise DomainRefusal("rollforward-target-point")
    name, operands, settings = (
        operation["operation"],
        operation["operands"],
        operation["settings"],
    )
    balance = {"op": "state", "name": f"{target}@eop"}
    if name in {"Add", "Subtract"} and len(operands) == 1 and settings == {}:
        return (AMOUNT,)
    if (
        name in {"Charge", "Grow"}
        and len(operands) == 2
        and settings == {"round_charge": None}
        and operands[1] == balance
    ):
        return (AMOUNT, BALANCE)
    if name == "Floor" and operands == [balance] and floor_bound(settings) is not None:
        return (BALANCE,)
    if (
        name == "Ratchet"
        and len(operands) == 3
        and settings == {}
        and operands[0].get("op") == "state"
        and operands[1].get("op") == "col"
        and operands[2] == balance
    ):
        return (LIFT, GATE, BALANCE)
    raise DomainRefusal("rollforward-operation-capability")


def increment_keys(body: dict) -> list[str]:
    # The kernel's name for each movement: the author's label, or the reserved
    # {kind}@{ordinal} where the step carries none, which is the only name a
    # chain holding two structural steps can tell them apart by.
    return [
        operation["label"]
        if operation["label"] is not None
        else f"{operation['operation'].lower()}@{ordinal}"
        for ordinal, operation in enumerate(body["increments"], 1)
    ]


def opening_value(init: dict) -> float | None:
    """Return the number a state opens at, or None where it opens at a column.

    Section 16.1: a state opens at a named column or at one finite number
    for every policy.
    """
    if init.get("op") != "lit":
        return None
    value = init.get("value")
    if (
        set(init) != {"op", "value"}
        or isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise DomainRefusal("rollforward-column-binding")
    return float(value)


def validate_machine(body: dict, inputs: dict[str, Column], periods: int) -> set[str]:
    states = [state["name"] for state in body["states"]]
    if (
        not states
        or any(not name for name in states)
        or len(states) != len(set(states))
    ):
        raise DomainRefusal("rollforward-duplicate-or-empty-state")
    for state in body["states"]:
        if opening_value(state["init"]) is None:
            column_binding(state["init"], inputs, periods, ("f64",))
    keys = increment_keys(body)
    if len(keys) != len(set(keys)):
        raise DomainRefusal("rollforward-ambiguous-label")
    for operation in body["increments"]:
        roles = operation_contract(operation, set(states))
        for role, operand in zip(roles, operation["operands"]):
            if role == GATE:
                column_binding(operand, inputs, periods, _PREDICATE)
            elif operand["op"] == "state":
                state_reference(operand["name"], set(states))
            else:
                column_binding(operand, inputs, periods, _NUMERIC)
    return set(states)


def extraction_contract(tree: dict, body: dict, states: set[str]) -> None:
    attrs = tree["attrs"]
    if tree["name"] == "rollforward.state":
        if attrs["state"] not in states or attrs["point"] != "eop":
            raise DomainRefusal("rollforward-extraction-missing")
    elif increment_keys(body).count(attrs["label"]) != 1:
        raise DomainRefusal("rollforward-extraction-missing")


def operand_value(
    operand: dict,
    inputs: dict[str, Column],
    states: dict,
    opening: dict,
    row: int,
    period: int,
) -> float:
    if operand["op"] == "state":
        state, point = operand["name"].split("@")
        return (opening if point == "bop" else states)[state]
    column = inputs[operand["name"]]
    return column.values[row][period] if column.listed else column.values[row]


def update_state(operation: dict, before: float, operands: list) -> float:
    name = operation["operation"]
    if name == "Add":
        return before + operands[0]
    if name == "Subtract":
        return before - operands[0]
    if name == "Charge":
        return before * (1 - operands[0])
    if name == "Grow":
        return before * (1 + operands[0])
    if name == "Floor":
        return max(before, float(operation["settings"]["value"]))
    return max(before, operands[0]) if operands[1] else before


def run_period(
    body: dict, inputs: dict[str, Column], states: dict, row: int, period: int
) -> dict:
    opening, deltas = dict(states), {}
    for key, operation in zip(increment_keys(body), body["increments"]):
        target = operation["target"].split("@")[0]
        values = [
            operand_value(operand, inputs, states, opening, row, period)
            for operand in operation["operands"]
        ]
        before = states[target]
        states[target] = update_state(operation, before, values)
        if not math.isfinite(states[target]):
            raise DomainRefusal("rollforward-nonfinite-state")
        deltas[key] = states[target] - before
    return deltas


def opening(init: dict, inputs: dict[str, Column], row: int) -> float:
    """Return what one policy's state opens at: its column's value, or the number."""
    number = opening_value(init)
    return inputs[init["name"]].values[row] if number is None else number


def rollforward_value(
    tree: dict, inputs: dict[str, Column], assumptions: list[dict], compilations: dict
) -> Column:
    body = compilation_for(tree, compilations)
    periods = machine_periods(body, assumptions)
    declared = validate_machine(body, inputs, periods)
    extraction_contract(tree, body, declared)
    output = []
    for row in range(len(next(iter(inputs.values())).values)):
        states = {
            state["name"]: opening(state["init"], inputs, row)
            for state in body["states"]
        }
        result = []
        for period in range(periods):
            deltas = run_period(body, inputs, states, row, period)
            selected = (
                states[tree["attrs"]["state"]]
                if tree["name"] == "rollforward.state"
                else deltas[tree["attrs"]["label"]]
            )
            result.append(selected)
        output.append(result)
    return Column("list[f64]", output)
