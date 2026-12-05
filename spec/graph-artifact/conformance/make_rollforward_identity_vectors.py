# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the cases that hold a compiled rollforward to the identity it is filed under.

A compiled machine rides on its ``rollforward:`` node as the node's
``rollforward`` member, and its fingerprint is the section 12.3 recipe hash
of that body less its ``schedule`` (section 12.1). A reader holding only the
file recomputes it, so a machine edited under its published key is refused
rather than run. Four cases:

- ``rollforward-opens-at-a-number`` (``rollforward.json``): a fund opening at
  1000 for every policy, written ``{"op": "lit", "value": 1000.0}``, grown 1%
  a month for two months: 1000 * 1.01 = 1010, then 1010 * 1.01 = 1020.1.
  Worked by hand, not read off the producer.
- ``rollforward-payload-change`` (``integrity.json``): that machine with its
  growth read as a charge and the key it was filed under kept. Run, it would
  report 990 and 980.1; the identity refuses it first.
- ``rollforward-schedule-change`` (``integrity.json``): that machine moved
  onto the same two months re-dated to April, a schedule the case publishes
  too, under the call that names January. The schedule is outside the
  identity, so the body still reaches its key; run, it would report 1010 and
  1020.1 over months the model was not projected on. The call and the machine
  naming two schedules is refused first.
- ``compilation-extra-body-field`` (``boundaries.json``), restated: a body
  carrying a member the closed schema does not hold is not a capability the
  reader lacks but an edit no identity covers, refused by identity.

Stdlib only; each case is checked against the kit's reader before it is
written. Run from ``bindings/python``::

    .venv/bin/python ../../spec/graph-artifact/conformance/make_rollforward_identity_vectors.py
    .venv/bin/python ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VECTORS = HERE.parents[2] / "bindings/python/gaspatchio/schemas/vectors"

# Only this kit's own directory, so the reader below is the one that ships.
sys.path.insert(0, str(HERE))

from reader.rollforward import compiled_identity  # noqa: E402
from reference import verify  # noqa: E402

IDENTITY_CODE = "rollforward-payload-identity"

# The two-month calendar every published rollforward case runs over.
SCHEDULE = {
    "kind": "from_calendar_grid",
    "n_periods": 2,
    "frequency": "1M",
    "calendar": "NullCalendar",
    "convention": "Unadjusted",
    "day_count": "OneTwelfth",
    "anchor": "month_end",
    "start_date": "2024-01-31",
}
SCHEDULE_SHA = "sha256:ffbf3d15686aa2cca7cd2d58d559e66ac07ecf278e175f68625c24a18430bc18"
# The same two months, re-dated to April.
APRIL = {**SCHEDULE, "start_date": "2024-04-30"}
SCHEDULE_CODE = "rollforward-schedule-disagrees"
OPENING = {"op": "lit", "value": 1000.0}
FUND = {"op": "state", "name": "fund@eop"}
RATE = {"op": "col", "name": "rate"}


def number_case() -> dict:
    """Return a fund opening at one number for every policy, grown 1% a month."""
    body = {
        "points": ["bop", "eop"],
        "states": [{"name": "fund", "init": OPENING}],
        "increments": [
            {
                "label": "growth",
                "operation": "Grow",
                "target": "fund@eop",
                "reads_running_balance": True,
                "operands": [RATE, FUND],
                "settings": {"round_charge": None},
            }
        ],
        "track_increments": False,
        "lapse_when_all_non_positive": [],
        "contract_boundary": None,
        "engine_binding": "portable",
        "batch_axes": ["policy"],
        "schedule": SCHEDULE_SHA,
    }
    fingerprint = compiled_identity(body)
    return {
        "id": "rollforward-opens-at-a-number",
        "covers": ["rollforward.state"],
        "inputs": {"rate": {"dtype": "list[f64]", "values": [[0.01, 0.01]]}},
        "expr": {
            "op": "call",
            "name": "rollforward.state",
            "args": [OPENING, RATE, FUND],
            "attrs": {
                "fingerprint": fingerprint,
                "schedule": SCHEDULE_SHA,
                "state": "fund",
                "point": "eop",
                "shared": True,
            },
        },
        "producer_check": True,
        "case_kind": "value",
        "expected": {"dtype": "list[f64]", "values": [[1010.0, 1020.1]]},
        "comparison": {"atol": 1e-12, "rtol": 1e-12},
        "assumptions": [
            {"kind": "schedule", "source_sha": SCHEDULE_SHA, "payload": SCHEDULE}
        ],
        "compilations": {fingerprint: body},
        "producer_build": {
            "states": {"fund": 1000.0},
            "steps": [
                {
                    "state": "fund",
                    "method": "grow",
                    "operand": "rate",
                    "label": "growth",
                }
            ],
            "schedule": SCHEDULE,
            "track_increments": False,
        },
        "structural_covers": ["rollforward"],
    }


def payload_change_case(of: dict) -> dict:
    """Return ``of`` with its growth read as a charge, under the key it had."""
    case = copy.deepcopy(of)
    (body,) = case["compilations"].values()
    body["increments"][0]["operation"] = "Charge"
    case["id"] = "rollforward-payload-change"
    case["case_kind"] = "integrity-mutation"
    case["producer_check"] = False
    case["refusal"] = IDENTITY_CODE
    del case["expected"], case["comparison"], case["producer_build"]
    return case


def schedule_change_case(of: dict) -> dict:
    """Return ``of`` with its machine moved onto April, the call naming January."""
    case = copy.deepcopy(of)
    april = recipe_sha(APRIL)
    (body,) = case["compilations"].values()
    body["schedule"] = april
    case["assumptions"].append(
        {"kind": "schedule", "source_sha": april, "payload": APRIL}
    )
    case["id"] = "rollforward-schedule-change"
    case["case_kind"] = "integrity-mutation"
    case["producer_check"] = False
    case["refusal"] = SCHEDULE_CODE
    del case["expected"], case["comparison"], case["producer_build"]
    return case


def recipe_sha(recipe: dict) -> str:
    """Return a recipe's section 12.3 digest: sorted-key, compact, ASCII JSON."""
    data = json.dumps(
        recipe, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    return "sha256:" + hashlib.sha256(data).hexdigest()


def restated_extra_member(bundle: dict) -> dict:
    """Return ``compilation-extra-body-field`` restated as the edit it is."""
    (case,) = [
        case for case in bundle["cases"] if case["id"] == "compilation-extra-body-field"
    ]
    case = copy.deepcopy(case)
    case["case_kind"] = "integrity-mutation"
    case["refusal"] = IDENTITY_CODE
    return case


def _write(name: str, added: list[dict]) -> None:
    """Write ``added`` into a bundle: a case by id where it stands, a new one last."""
    path = VECTORS / name
    bundle = json.loads(path.read_text("utf-8"))
    by_id = {case["id"]: case for case in added}
    kept = [by_id.pop(case["id"], case) for case in bundle["cases"]]
    bundle["cases"] = kept + list(by_id.values())
    path.write_text(json.dumps(bundle, indent=2, allow_nan=False) + "\n", "utf-8")


def main() -> None:
    """Replace these cases in their bundles, each checked against the reader first."""
    opens = number_case()
    changed = payload_change_case(opens)
    moved = schedule_change_case(opens)
    boundaries = json.loads((VECTORS / "boundaries.json").read_text("utf-8"))
    extra = restated_extra_member(boundaries)
    for case in (opens, changed, moved, extra):
        failures = verify(case)
        if failures:
            msg = f"{case['id']}: the reference reader disagrees: {failures}"
            raise ValueError(msg)
    _write("rollforward.json", [opens])
    _write("integrity.json", [changed, moved])
    _write("boundaries.json", [extra])


if __name__ == "__main__":
    main()
