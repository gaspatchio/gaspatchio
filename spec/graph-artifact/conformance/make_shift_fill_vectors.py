# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the cases for a shift filled with a column or with a run of its own.

Section 11.1.19 states the three shifts -- ``projection.previous_period``,
``projection.next_period`` and ``projection.at_period`` -- with a fill that
is a finite numeric literal, a per-policy Float64 operand (a column or an
expression), or a per-period list Float64 operand of the value's own length.
A literal or per-policy fill stands in every position the shift exposes; a
per-period fill stands at each exposed position ``t`` with its own
``fill[t]``. A per-period fill of another length is refused, as two
per-period operands of different lengths are (11.1.18): neither cut nor
padded, at every distance, ``0`` included.

Every case runs over a jagged book -- a run of four periods and a run of
three -- so a policy's exposed positions are its own, and every expected
answer is worked from that clause by hand, **none read off the producer**:
the producer and the engines are what these cases test. The numbers are
halves, wholes and powers of two, so every cell is exact in a double and every
case is pinned at zero tolerance. Stdlib only. Run from ``bindings/python``::

    .venv/bin/python ../../spec/graph-artifact/conformance/make_shift_fill_vectors.py
    .venv/bin/python ../../spec/graph-artifact/conformance/build_kit.py

**Not here.** A null or non-finite fill, a scalar value and a run of Booleans
are outside the entry (11.1.19), so there is no answer to publish for them.
The literal fill has its cases in ``existing-contracts.json`` and
``windows.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

VECTORS = (
    Path(__file__).resolve().parents[3] / "bindings/python/gaspatchio/schemas/vectors"
)

CASES: list[dict] = []

# A run of four periods and a run of three.
RUN = ("list[f64]", [[1.0, 2.0, 4.0, 8.0], [16.0, 32.0, 64.0]])
# One value per policy.
POLICY_FILL = ("f64", [0.5, 0.25])
# One value per period, each run its policy's own length.
PERIOD_FILL = ("list[f64]", [[10.0, 20.0, 30.0, 40.0], [50.0, 60.0, 70.0]])


def col(name: str) -> dict:
    return {"op": "col", "name": name}


def lit(value: float) -> dict:
    return {"op": "lit", "value": value}


def shift(name: str, fill: dict, **attrs: object) -> dict:
    return {
        "op": "call",
        "name": f"projection.{name}",
        "args": [col("x"), fill],
        "attrs": attrs,
    }


def add(
    identifier: str,
    expr: dict,
    inputs: dict,
    expected: list,
) -> None:
    """Add one value case, pinned at zero tolerance."""
    CASES.append(
        {
            "id": identifier,
            "covers": [expr["name"]],
            "inputs": {
                name: {"dtype": kind, "values": column}
                for name, (kind, column) in inputs.items()
            },
            "expr": expr,
            "producer_check": True,
            "expected": {"dtype": "list[f64]", "values": expected},
            "comparison": {"atol": 0.0, "rtol": 0.0},
            "case_kind": "value",
        }
    )


def refuse(identifier: str, expr: dict, inputs: dict) -> None:
    """Add one refusal: a per-period fill whose length is not its run's."""
    CASES.append(
        {
            "id": identifier,
            "covers": [expr["name"]],
            "inputs": {
                name: {"dtype": kind, "values": column}
                for name, (kind, column) in inputs.items()
            },
            "expr": expr,
            "producer_check": True,
            "refusal": "period-count-mismatch",
            "case_kind": "portable-domain-refusal",
            "producer_message": "length",
        }
    )


# --- 11.1.19: a per-policy fill stands in every exposed position ------------

# Prior period: position 0 is exposed, and takes the policy's own fill.
add(
    "shift-column-fill-previous_period",
    shift("previous_period", col("fill")),
    {"x": RUN, "fill": POLICY_FILL},
    [[0.5, 1.0, 2.0, 4.0], [0.25, 16.0, 32.0]],
)
# Following period: each policy's own last position is exposed -- period 3
# of the four-period run, period 2 of the three-period one.
add(
    "shift-column-fill-next_period",
    shift("next_period", col("fill")),
    {"x": RUN, "fill": POLICY_FILL},
    [[2.0, 4.0, 8.0, 0.5], [32.0, 64.0, 0.25]],
)
# Two periods back: positions 0 and 1 are exposed, both the one fill.
add(
    "shift-column-fill-at_period-two-back",
    shift("at_period", col("fill"), relative_period=-2),
    {"x": RUN, "fill": POLICY_FILL},
    [[0.5, 0.5, 1.0, 2.0], [0.25, 0.25, 16.0]],
)
# The fill may be a calculation: twice the policy's own fill column, so 1.0
# and 0.5 stand at position 0.
add(
    "shift-expression-fill-previous_period",
    shift(
        "previous_period",
        {"op": "binop", "kind": "mul", "left": col("fill"), "right": lit(2.0)},
    ),
    {"x": RUN, "fill": POLICY_FILL},
    [[1.0, 1.0, 2.0, 4.0], [0.5, 16.0, 32.0]],
)

# --- 11.1.19: a per-period fill stands with its own fill[t] -----------------

# [fill[0], x[0], ..., x[T-2]]: 10 and 50 at position 0.
add(
    "shift-period-fill-previous_period",
    shift("previous_period", col("fill")),
    {"x": RUN, "fill": PERIOD_FILL},
    [[10.0, 1.0, 2.0, 4.0], [50.0, 16.0, 32.0]],
)
# The last position takes the fill's own last period: 40 for the four-period
# run, 70 for the three-period one -- not the grid's period 3.
add(
    "shift-period-fill-next_period",
    shift("next_period", col("fill")),
    {"x": RUN, "fill": PERIOD_FILL},
    [[2.0, 4.0, 8.0, 40.0], [32.0, 64.0, 70.0]],
)
# Two periods back: positions 0 and 1 take fill[0] and fill[1].
add(
    "shift-period-fill-at_period-two-back",
    shift("at_period", col("fill"), relative_period=-2),
    {"x": RUN, "fill": PERIOD_FILL},
    [[10.0, 20.0, 1.0, 2.0], [50.0, 60.0, 16.0]],
)
# Five periods ahead is past every run's end: every position is exposed, so
# the answer is the fill throughout.
add(
    "shift-period-fill-at_period-past-the-run",
    shift("at_period", col("fill"), relative_period=5),
    {"x": RUN, "fill": PERIOD_FILL},
    [[10.0, 20.0, 30.0, 40.0], [50.0, 60.0, 70.0]],
)
# No distance exposes no position: the run as it was, its fill of its own
# length unused.
add(
    "shift-period-fill-at_period-no-distance",
    shift("at_period", col("fill"), relative_period=0),
    {"x": RUN, "fill": PERIOD_FILL},
    [[1.0, 2.0, 4.0, 8.0], [16.0, 32.0, 64.0]],
)
# A policy with no periods has no position to fill, beside one that has.
add(
    "shift-period-fill-previous_period-empty-run",
    shift("previous_period", col("fill")),
    {
        "x": ("list[f64]", [[1.0, 2.0], []]),
        "fill": ("list[f64]", [[10.0, 20.0], []]),
    },
    [[10.0, 1.0], []],
)

# --- 11.1.19 and 11.1.18: a per-period fill of another length is refused ----

# A fill one period short of the four-period run, the second policy's
# fill its own length: the book is refused, not run a period shy.
refuse(
    "shift-period-fill-previous_period-short",
    shift("previous_period", col("fill")),
    {
        "x": RUN,
        "fill": ("list[f64]", [[10.0, 20.0, 30.0], [50.0, 60.0, 70.0]]),
    },
)
# A fill one period longer is refused as well, rather than cut.
refuse(
    "shift-period-fill-next_period-long",
    shift("next_period", col("fill")),
    {
        "x": RUN,
        "fill": ("list[f64]", [[10.0, 20.0, 30.0, 40.0], [50.0, 60.0, 70.0, 80.0]]),
    },
)
# No distance uses no fill, and a fill of another length is refused there too.
refuse(
    "shift-period-fill-at_period-no-distance-short",
    shift("at_period", col("fill"), relative_period=0),
    {
        "x": RUN,
        "fill": ("list[f64]", [[10.0, 20.0, 30.0, 40.0], [50.0, 60.0]]),
    },
)


def main() -> None:
    """Write the bundle, refusing a duplicate identifier before it ships."""
    ids = [entry["id"] for entry in CASES]
    if len(ids) != len(set(ids)):
        msg = "case identifiers must be unique within the bundle"
        raise ValueError(msg)
    bundle = {
        "schema": "gaspatchio-operation-vectors/v0-preview.1",
        "artifact_schema": "gaspatchio-graph/v0-preview.2",
        "fingerprint_algorithm": "gspv0-preview-3",
        "family": "A shift filled with a column or with a run of its own",
        "cases": CASES,
    }
    (VECTORS / "shift-fills.json").write_text(
        json.dumps(bundle, indent=2, allow_nan=False) + "\n"
    )
    print("shift-fill cases", len(CASES))


if __name__ == "__main__":
    main()
