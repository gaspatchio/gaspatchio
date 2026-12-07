# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the cases for a window of each policy's own list.

Section 11.1.42 states ``list.slice``: the answer is positions ``max(p, 0)``
up to ``min(q, T)`` of the operand, where ``p`` is the offset, counted back
from the policy's own length ``T`` when negative, and ``q`` is ``p`` plus the
length, or ``T`` with none. A null list, offset or length answers null; a
negative length is refused.

Every expected answer is worked from that clause by hand, and **none was read
off the producer**: the producer is what these cases test. Values are moved,
never combined, so every case is pinned at zero tolerance. Stdlib only, for
the same reason. Run from ``bindings/python``::

    .venv/bin/python ../../spec/graph-artifact/conformance/make_slice_vectors.py
    .venv/bin/python ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import json
from pathlib import Path

VECTORS = (
    Path(__file__).resolve().parents[3] / "bindings/python/gaspatchio/schemas/vectors"
)

CASES: list[dict] = []
SLICE = ("list.slice",)


def col(name: str) -> dict:
    return {"op": "col", "name": name}


def lit(value: object) -> dict:
    return {"op": "lit", "value": value}


def sliced(operand: dict, *counts: dict) -> dict:
    return {"op": "call", "name": "list.slice", "args": [operand, *counts], "attrs": {}}


def add(identifier: str, expr: dict, inputs: dict, expected: tuple[str, list]) -> None:
    """Add one value case, pinned at zero tolerance."""
    dtype, values = expected
    CASES.append(
        {
            "id": identifier,
            "covers": list(SLICE),
            "inputs": {
                name: {"dtype": kind, "values": column}
                for name, (kind, column) in inputs.items()
            },
            "expr": expr,
            "producer_check": True,
            "expected": {"dtype": dtype, "values": values},
            "comparison": {"atol": 0.0, "rtol": 0.0},
            "case_kind": "value",
        }
    )


def refuse(identifier: str, expr: dict, inputs: dict, refusal: str) -> None:
    """Add one case every engine refuses, naming why."""
    CASES.append(
        {
            "id": identifier,
            "covers": list(SLICE),
            "inputs": {
                name: {"dtype": kind, "values": column}
                for name, (kind, column) in inputs.items()
            },
            "expr": expr,
            "producer_check": False,
            "case_kind": "portable-domain-refusal",
            "refusal": refusal,
        }
    )


JAGGED = {"x": ("list[f64]", [[10.0, 20.0, 30.0, 40.0], [5.0, 6.0], [7.0], []])}

# The first n periods: a policy shorter than the window keeps what it has.
add(
    "list-slice-head",
    sliced(col("x"), lit(0), lit(3)),
    JAGGED,
    ("list[f64]", [[10.0, 20.0, 30.0], [5.0, 6.0], [7.0], []]),
)
# A window in the middle, and one that starts past the end: an empty list.
add(
    "list-slice-window",
    sliced(col("x"), lit(1), lit(2)),
    JAGGED,
    ("list[f64]", [[20.0, 30.0], [6.0], [], []]),
)
# No length: every period from the offset to the policy's own end.
add(
    "list-slice-to-the-end",
    sliced(col("x"), lit(2)),
    JAGGED,
    ("list[f64]", [[30.0, 40.0], [], [], []]),
)
# The last n periods, slice(-n, n), counted from each policy's own length.
add(
    "list-slice-tail",
    sliced(col("x"), lit(-2), lit(2)),
    JAGGED,
    ("list[f64]", [[30.0, 40.0], [5.0, 6.0], [7.0], []]),
)
# A window that starts before the first period keeps only its part inside:
# for T = 4, offset -6 and length 3 is [-2, 1), so position 0 alone.
add(
    "list-slice-cut-at-the-start",
    sliced(col("x"), lit(-6), lit(3)),
    JAGGED,
    ("list[f64]", [[10.0], [], [], []]),
)
# A length of nought is an empty window, not a null.
add(
    "list-slice-nought",
    sliced(col("x"), lit(1), lit(0)),
    JAGGED,
    ("list[f64]", [[], [], [], []]),
)
# A per-policy offset and length: each policy its own window.
add(
    "list-slice-per-policy",
    sliced(col("x"), col("o"), col("n")),
    {
        **JAGGED,
        "o": ("i64", [3, -1, 0, 0]),
        "n": ("i64", [1, 5, 1, 2]),
    },
    ("list[f64]", [[40.0], [6.0], [7.0], []]),
)
# A book of no policies answers a column of none.
add(
    "empty-portfolio-list.slice",
    sliced(col("x"), lit(1)),
    {"x": ("list[f64]", [])},
    ("list[f64]", []),
)
# A length to the edge of 64 bits: the end p + length is past 2**63 - 1, and
# the window is cut to the list rather than wrapped to an empty one.
add(
    "list-slice-length-at-the-64-bit-edge",
    sliced(col("x"), lit(1), col("n")),
    {
        "x": ("list[f64]", [[1.0, 2.0, 3.0], [4.0, 5.0]]),
        "n": ("i64", [2**63 - 1, 2**63 - 1]),
    },
    ("list[f64]", [[2.0, 3.0], [5.0]]),
)
# A null period inside the window moves with it; nothing is combined.
add(
    "list-slice-null-period",
    sliced(col("x"), lit(1)),
    {"x": ("list[f64]", [[1.0, None, 3.0]])},
    ("list[f64]", [[None, 3.0]]),
)
# A null list, a null offset and a null length each answer null.
add(
    "list-slice-null-operands",
    sliced(col("x"), col("o"), col("n")),
    {
        "x": ("list[f64]", [None, [1.0, 2.0], [1.0, 2.0]]),
        "o": ("i64", [0, None, 0]),
        "n": ("i64", [1, 1, None]),
    },
    ("list[f64]", [None, None, None]),
)
# The element type is the operand's (section 10).
add(
    "list-slice-i64",
    sliced(col("x"), lit(1), lit(2)),
    {"x": ("list[i64]", [[1, 2, 3, 4]])},
    ("list[i64]", [[2, 3]]),
)
add(
    "list-slice-date",
    sliced(col("x"), lit(-1)),
    {"x": ("list[date]", [["2025-01-31", "2025-02-28"]])},
    ("list[date]", [["2025-02-28"]]),
)

refuse(
    "list-slice-negative-length",
    sliced(col("x"), lit(0), col("n")),
    {"x": ("list[f64]", [[1.0, 2.0]]), "n": ("i64", [-1])},
    "list-slice-negative-length",
)
refuse(
    "list-slice-decimal-offset",
    sliced(col("x"), lit(1.0)),
    {"x": ("list[f64]", [[1.0, 2.0]])},
    "list-slice-count-type",
)
refuse(
    "list-slice-per-policy-operand",
    sliced(col("x"), lit(0)),
    {"x": ("f64", [1.0])},
    "list-slice-shape",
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
        "family": "A window of each policy's own list",
        "cases": CASES,
    }
    (VECTORS / "slicing.json").write_text(
        json.dumps(bundle, indent=2, allow_nan=False) + "\n"
    )
    print("slicing cases", len(CASES))


if __name__ == "__main__":
    main()
