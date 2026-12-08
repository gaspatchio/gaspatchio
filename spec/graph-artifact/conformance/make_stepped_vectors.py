# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the cases for a recurrence whose period is named steps, with bounds.

Section 11.1.43 states ``projection.accumulate_steps``: multiply, add and divide
in the sheet's own order, then a floor, a cap or both, each bound a
comparison, and the bounded value is what the next period opens with. A null operand loses the state from
that period on; a floor above its cap is refused.

Every expected answer is worked from that clause by hand, and **none was read
off the producer**: the producer is what these cases test. The operands are
wholes and halves, so every state is exact in a double and every case is
pinned at zero tolerance. Stdlib only, for the same reason. Run from
``bindings/python``::

    .venv/bin/python ../../spec/graph-artifact/conformance/make_stepped_vectors.py
    .venv/bin/python ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import json
from pathlib import Path

VECTORS = (
    Path(__file__).resolve().parents[3] / "bindings/python/gaspatchio/schemas/vectors"
)

CASES: list[dict] = []
STEPPED = ("projection.accumulate_steps",)


def col(name: str) -> dict:
    return {"op": "col", "name": name}


def lit(value: float) -> dict:
    return {"op": "lit", "value": value}


def stepped(steps: str, *operands: dict, reverse: bool = False) -> dict:
    return {
        "op": "call",
        "name": "projection.accumulate_steps",
        "args": list(operands),
        "attrs": {"reverse": reverse, "steps": steps},
    }


def _inputs(inputs: dict) -> dict:
    return {
        name: {"dtype": kind, "values": column}
        for name, (kind, column) in inputs.items()
    }


def add(identifier: str, expr: dict, inputs: dict, expected: list) -> None:
    """Add one value case, pinned at zero tolerance."""
    CASES.append(
        {
            "id": identifier,
            "covers": list(STEPPED),
            "inputs": _inputs(inputs),
            "expr": expr,
            "producer_check": True,
            "expected": {"dtype": "list[f64]", "values": expected},
            "comparison": {"atol": 0.0, "rtol": 0.0},
            "case_kind": "value",
        }
    )


def refuse(identifier: str, expr: dict, inputs: dict, refusal: str) -> None:
    """Add one case every engine refuses, naming why."""
    CASES.append(
        {
            "id": identifier,
            "covers": list(STEPPED),
            "inputs": _inputs(inputs),
            "expr": expr,
            "producer_check": False,
            "case_kind": "portable-domain-refusal",
            "refusal": refusal,
        }
    )


ONES = ("list[f64]", [[1.0, 1.0, 1.0]])

# The clause's own example: 10 - 30 = -20 floored to 0; 0 - 5 floored to 0;
# 0 + 7 = 7. Unbounded it would be [-20, -25, -18].
add(
    "stepped-floor-forward",
    stepped("multiply add floor", lit(10.0), col("m"), col("a"), lit(0.0)),
    {"m": ONES, "a": ("list[f64]", [[-30.0, -5.0, 7.0]])},
    [[0.0, 0.0, 7.0]],
)
# A zeroized reserve, rolled back from zero: period 2 gives -4 and is floored
# to 0, so period 1 reads 0 * 0.5 + 1 = 1 and period 0 reads 1 * 0.5 + 5.
add(
    "stepped-floor-backward",
    stepped(
        "multiply add floor", lit(0.0), col("v"), col("cf"), lit(0.0), reverse=True
    ),
    {
        "v": ("list[f64]", [[0.5, 0.5, 0.5]]),
        "cf": ("list[f64]", [[5.0, 1.0, -4.0]]),
    },
    [[5.5, 1.0, 0.0]],
)
# A cap holds the value at its bound, and the next period opens there.
add(
    "stepped-cap-forward",
    stepped("multiply add cap", lit(90.0), col("m"), col("a"), lit(100.0)),
    {"m": ONES, "a": ("list[f64]", [[5.0, 5.0, 5.0]])},
    [[95.0, 100.0, 100.0]],
)
# Both bounds, the floor first: 5; -15 floored to 0; 30 capped to 10.
add(
    "stepped-floor-and-cap",
    stepped(
        "multiply add floor cap", lit(0.0), col("m"), col("a"), col("f"), lit(10.0)
    ),
    {
        "m": ONES,
        "a": ("list[f64]", [[5.0, -20.0, 30.0]]),
        "f": ("list[f64]", [[0.0, 0.0, 0.0]]),
    },
    [[5.0, 0.0, 10.0]],
)
# A floor given once per policy, repeated along that policy's own periods.
add(
    "stepped-floor-per-policy",
    stepped("multiply add floor", lit(0.0), col("m"), col("a"), col("f")),
    {
        "m": ("list[f64]", [[1.0, 1.0], [1.0, 1.0]]),
        "a": ("list[f64]", [[-5.0, -5.0], [-5.0, -5.0]]),
        "f": ("f64", [0.0, -100.0]),
    },
    [[0.0, 0.0], [-5.0, -10.0]],
)
# A zero multiplier mid-term (q = 1) is an ordinary value, stepped, never
# divided out: 11; 11 * 0 + 1 = 1; 1 + 1 = 2.
add(
    "stepped-zero-multiplier",
    stepped("multiply add floor", lit(10.0), col("m"), col("a"), lit(0.0)),
    {"m": ("list[f64]", [[1.0, 0.0, 1.0]]), "a": ("list[f64]", [[1.0, 1.0, 1.0]])},
    [[11.0, 1.0, 2.0]],
)
# -0.0 is not below a floor of 0.0: it keeps its sign.
add(
    "stepped-negative-zero-kept",
    stepped("multiply add floor", lit(-0.0), col("m"), col("a"), lit(0.0)),
    {"m": ("list[f64]", [[1.0]]), "a": ("list[f64]", [[-0.0]])},
    [[-0.0]],
)
# A null bound loses that period and every later one.
add(
    "stepped-null-floor",
    stepped("multiply add floor", lit(1.0), col("m"), col("a"), col("f")),
    {"m": ONES, "a": ONES, "f": ("list[f64]", [[0.0, None, 0.0]])},
    [[2.0, None, None]],
)
# Under reverse a jagged book: each policy opens at its own last period.
add(
    "stepped-floor-backward-jagged",
    stepped(
        "multiply add floor", lit(0.0), col("v"), col("cf"), lit(0.0), reverse=True
    ),
    {
        "v": ("list[f64]", [[0.5, 0.5, 0.5], [0.5]]),
        "cf": ("list[f64]", [[5.0, 1.0, -4.0], [-3.0]]),
    },
    [[5.5, 1.0, 0.0], [0.0]],
)
# The sheet's own order, each row as the table in 11.1.43 writes it.
# (10 + 1) * 2 = 22; (22 + 2) * 3 = 72.
add(
    "stepped-add-then-multiply",
    stepped("add multiply", lit(10.0), col("a"), col("m")),
    {"a": ("list[f64]", [[1.0, 2.0]]), "m": ("list[f64]", [[2.0, 3.0]])},
    [[22.0, 72.0]],
)
# (100 + 4) / 2 * 0.5 = 26; (26 - 24) / 4 * 2 = 1.
add(
    "stepped-add-divide-multiply",
    stepped("add divide multiply", lit(100.0), col("a"), col("d"), col("m")),
    {
        "a": ("list[f64]", [[4.0, -24.0]]),
        "d": ("list[f64]", [[2.0, 4.0]]),
        "m": ("list[f64]", [[0.5, 2.0]]),
    },
    [[26.0, 1.0]],
)
# (8 * 0.5 + 4) / 2 = 4; (4 * 2 + 0) / 4 = 2.
add(
    "stepped-multiply-add-divide",
    stepped("multiply add divide", lit(8.0), col("m"), col("a"), col("d")),
    {
        "m": ("list[f64]", [[0.5, 2.0]]),
        "a": ("list[f64]", [[4.0, 0.0]]),
        "d": ("list[f64]", [[2.0, 4.0]]),
    },
    [[4.0, 2.0]],
)
# The profit test's row with a floor of 1, MAX(1, (prev * m + a) / d):
# (3 - 9) / 2 = -3 held at 1; (1 + 1) / 2 = 1. The floor is held after the
# divide: held before it, the row would read max(1, -6) / 2 = 0.5, then
# max(1, 0.5 + 1) / 2 = 0.75. A floor of 0 could not tell the two apart,
# since max(0, y) / d is max(0, y / d) for d > 0.
add(
    "stepped-order-then-floor",
    stepped("multiply add divide floor", lit(3.0), col("m"), col("a"), col("d"), lit(1.0)),
    {
        "m": ("list[f64]", [[1.0, 1.0]]),
        "a": ("list[f64]", [[-9.0, 1.0]]),
        "d": ("list[f64]", [[2.0, 2.0]]),
    },
    [[1.0, 1.0]],
)
add(
    "empty-portfolio-projection.accumulate_steps",
    stepped("multiply add floor", lit(0.0), col("m"), col("a"), lit(0.0)),
    {"m": ("list[f64]", []), "a": ("list[f64]", [])},
    [],
)

refuse(
    "stepped-floor-above-cap",
    stepped("multiply add floor cap", lit(0.0), col("m"), col("a"), col("f"), col("c")),
    {
        "m": ("list[f64]", [[1.0]]),
        "a": ("list[f64]", [[1.0]]),
        "f": ("f64", [5.0]),
        "c": ("f64", [4.0]),
    },
    "accumulate-steps-floor-above-cap",
)
# The refusal is the whole invocation's, whatever the opening: a null
# initial answers nulls only where every period's bounds can be met.
refuse(
    "stepped-floor-above-cap-under-a-null-opening",
    stepped("multiply add floor cap", col("i"), col("m"), col("a"), col("f"), col("c")),
    {
        "i": ("f64", [None]),
        "m": ("list[f64]", [[1.0]]),
        "a": ("list[f64]", [[0.0]]),
        "f": ("list[f64]", [[5.0]]),
        "c": ("list[f64]", [[4.0]]),
    },
    "accumulate-steps-floor-above-cap",
)
refuse(
    "stepped-a-step-named-twice",
    stepped("add add", lit(0.0), col("a"), col("a")),
    {"a": ("list[f64]", [[1.0]])},
    "accumulate-steps-grammar",
)
refuse(
    "stepped-steps-outside-the-grammar",
    stepped("floor multiply", lit(0.0), lit(0.0), col("m")),
    {"m": ("list[f64]", [[1.0]])},
    "accumulate-steps-grammar",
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
        "family": "A recurrence with named steps and bounds",
        "cases": CASES,
    }
    (VECTORS / "stepped.json").write_text(
        json.dumps(bundle, indent=2, allow_nan=False) + "\n"
    )
    print("stepped cases", len(CASES))


if __name__ == "__main__":
    main()
