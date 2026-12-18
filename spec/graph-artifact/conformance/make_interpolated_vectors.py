# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Write the cases for a read between a table's pivots (11.1.44).

Section 11.1.44 states ``lookup.interpolated``: the straight line between the
two pivots either side of the key, the stored value exactly on a pivot, and
past the ends a miss, the end pivot's value or the end segment carried on, as
``extrapolate`` says. Every expected answer is worked from that clause, in the
clause's own order of operations -- ``v_lo + w * (v_hi - v_lo)`` in doubles --
and **none was read off the producer**, which is what these cases test. So
every value case is pinned at zero tolerance. Stdlib only. Run from
``bindings/python``::

    .venv/bin/python ../../spec/graph-artifact/conformance/make_interpolated_vectors.py
    .venv/bin/python ../../spec/graph-artifact/conformance/make_boundary_review.py
    .venv/bin/python ../../spec/graph-artifact/conformance/build_kit.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from reader.tables import table_identity  # noqa: E402

VECTORS = HERE.parents[2] / "bindings/python/gaspatchio/schemas/vectors"
SCHEMA = "gaspatchio-operation-vectors/v0-preview.1"
ARTIFACT = "gaspatchio-graph/v0-preview.2"
TOKEN = "gspv0-preview-3"
NAN = {"nonfinite": "nan"}

AGES = [30.0, 35.0, 40.0, 45.0]
RATES = {"F": [0.010, 0.015, 0.025, 0.040], "M": [0.012, 0.018, 0.030, 0.050]}


def payload(
    ages: dict[str, list[float]], rates: dict[str, list] | None = None
) -> dict:
    # In the producer's canonical row order (12.3): by the key columns, in
    # name order, so the payload's identity is the one the producer writes.
    rates = RATES if rates is None else rates
    rows = sorted(
        (
            [age, sex, rate]
            for sex in ("F", "M")
            for age, rate in zip(ages[sex], rates[sex], strict=False)
        ),
        key=lambda row: (row[0], row[1]),
    )
    return {
        "dimensions": ["age", "sex"],
        "value": "rate",
        "columns": [
            {"name": "age", "dtype": "f64"},
            {"name": "sex", "dtype": "str"},
            {"name": "rate", "dtype": "f64"},
        ],
        "rows": rows,
    }


EVEN = payload({"F": AGES, "M": AGES})
UNEVEN = payload({"F": AGES, "M": [30.0, 40.0, 45.0]})
# A pair whose line at weight one is not the end value: 0.001 + 1.0 * (0.01 -
# 0.001) is 0.010000000000000002, so a read past the top under "flat" that
# drew the line rather than reading the end pivot would not answer 0.01.
FLAT_TOP = payload(
    {"F": [40.0, 45.0], "M": [40.0, 45.0]},
    {"F": [0.001, 0.01], "M": [0.1, 0.0003]},
)
# A blank answer cell at 35: a key on 30 or 40 reads its own pivot; a key
# between 30 and 40 has a blank end, which is the whole read's miss.
BLANK = payload(
    {"F": [30.0, 35.0, 40.0], "M": [30.0, 35.0, 40.0]},
    {"F": [0.010, None, 0.025], "M": [0.012, 0.018, 0.030]},
)
NAMES = {
    id(EVEN): "conformance_incidence",
    id(UNEVEN): "conformance_incidence_uneven",
    id(FLAT_TOP): "conformance_incidence_flat_top",
    id(BLANK): "conformance_incidence_blank",
}


def by_hand(age: float, sex: str, extrapolate: str | None) -> float | None:
    """Return 11.1.44's answer, or None for a miss."""
    rates = RATES[sex]
    if age < AGES[0] or age > AGES[-1]:
        if extrapolate is None:
            return None
        if extrapolate == "flat":
            return rates[0] if age < AGES[0] else rates[-1]
    i = min(max(sum(1 for p in AGES if p <= age) - 1, 0), len(AGES) - 2)
    lo, hi = AGES[i], AGES[i + 1]
    if age == lo:
        return rates[i]
    if age == hi:
        return rates[i + 1]
    w = (age - lo) / (hi - lo)
    return rates[i] + w * (rates[i + 1] - rates[i])


def expected(
    table: dict, age: float, sex: str, extrapolate: str | None
) -> float | None:
    """Return 11.1.44's answer over ``table``, or None for a miss."""
    if table is EVEN:
        return by_hand(age, sex, extrapolate)
    held = {row[0]: row[2] for row in table["rows"] if row[1] == sex}
    pivots = sorted(held)
    if age < pivots[0] or age > pivots[-1]:
        if extrapolate is None:
            return None
        if extrapolate == "flat":
            age = min(max(age, pivots[0]), pivots[-1])
    if age in held:
        return held[age]
    i = min(max(sum(1 for p in pivots if p <= age) - 1, 0), len(pivots) - 2)
    lo, hi = pivots[i], pivots[i + 1]
    if held[lo] is None or held[hi] is None:
        return None
    return held[lo] + (age - lo) / (hi - lo) * (held[hi] - held[lo])


def read(
    name: str, table: dict, on_missing: str, fill: float | None, extrapolate: str | None
) -> dict:
    return {
        "op": "call",
        "name": "lookup.interpolated",
        "args": [{"op": "col", "name": "age"}, {"op": "col", "name": "sex"}],
        "attrs": {
            "table": name,
            "table_fingerprint": table_identity(table),
            "on_missing": on_missing,
            "fill_value": fill,
            "interpolate": "age",
            "extrapolate": extrapolate,
        },
    }


CASES: list[dict] = []


def case(  # noqa: PLR0913 - one case's own parts
    identifier: str,
    ages: list,
    sexes: list[str],
    *,
    extrapolate: str | None = None,
    on_missing: str = "raise",
    fill: float | None = None,
    table: dict = EVEN,
    refusal: tuple[str, str] | None = None,
) -> None:
    name = NAMES[id(table)]
    listed = bool(ages) and isinstance(ages[0], list)
    entry: dict = {
        "id": identifier,
        "covers": ["lookup.interpolated"],
        "inputs": {
            "age": {"dtype": "list[f64]" if listed else "f64", "values": ages},
            "sex": {"dtype": "str", "values": sexes},
        },
        "expr": read(name, table, on_missing, fill, extrapolate),
        "producer_check": True,
        "assumptions": [
            {
                "kind": "table",
                "name": name,
                "fingerprint": table_identity(table),
                "payload": table,
            }
        ],
    }
    if refusal is not None:
        entry["case_kind"] = "portable-domain-refusal"
        entry["refusal"], entry["producer_message"] = refusal
        CASES.append(entry)
        return

    def answer(age: object, sex: str) -> object:
        if isinstance(age, dict):
            return NAN
        got = expected(table, float(age), sex, extrapolate)
        if got is None:
            return NAN if on_missing == "nan" else fill
        return got

    values = [
        [answer(age, sex) for age in row] if listed else answer(row, sex)
        for row, sex in zip(ages, sexes, strict=True)
    ]
    entry["case_kind"] = "value"
    entry["expected"] = {"dtype": "list[f64]" if listed else "f64", "values": values}
    entry["comparison"] = {"atol": 0.0, "rtol": 0.0}
    CASES.append(entry)


def cases() -> list[dict]:
    case("interpolated-between-pivots", [32.5, 42.0, 37.5], ["F", "M", "M"])
    case("interpolated-on-each-pivot", AGES * 2, ["F"] * 4 + ["M"] * 4)
    case(
        "interpolated-on-the-end-pivots-under-linear",
        [30.0, 45.0],
        ["F", "M"],
        extrapolate="linear",
    )
    for extrapolate in ("flat", "linear"):
        case(
            f"interpolated-past-each-end-{extrapolate}",
            [28.0, 47.0, 26.0, 50.0],
            ["F", "F", "M", "M"],
            extrapolate=extrapolate,
        )
    case(
        "interpolated-past-each-end-a-miss-under-nan",
        [28.0, 47.0, 32.5],
        ["F", "M", "F"],
        on_missing="nan",
    )
    case(
        "interpolated-past-each-end-a-miss-under-fill",
        [28.0, 47.0, 32.5],
        ["F", "M", "F"],
        on_missing="fill",
        fill=0.5,
    )
    case(
        "interpolated-past-each-end-a-miss-under-raise",
        [47.0],
        ["M"],
        refusal=("lookup-missing-key", "has missing keys"),
    )
    case(
        "interpolated-per-period-key",
        [[30.0, 31.25, 32.5, 33.75], [44.0, 45.0], []],
        ["F", "M", "F"],
    )
    case("empty-portfolio-lookup.interpolated", [], [])
    case(
        "interpolated-flat-past-the-top-reads-the-stored-end-value",
        [47.0, 45.0, 47.0, 50.0],
        ["F", "F", "M", "M"],
        extrapolate="flat",
        table=FLAT_TOP,
    )
    case(
        "interpolated-on-a-pivot-beside-a-blank-cell",
        [30.0, 40.0, 35.0],
        ["F", "F", "M"],
        table=BLANK,
    )
    case(
        "interpolated-beside-a-blank-cell-under-fill",
        [32.5, 37.5, 32.5],
        ["F", "F", "M"],
        on_missing="fill",
        fill=0.5,
        table=BLANK,
    )
    case(
        "interpolated-uneven-pivots-refused",
        [32.5],
        ["F"],
        table=UNEVEN,
        refusal=("interpolated-uneven-pivots", "the same pivots"),
    )
    return CASES


def main() -> None:
    document = {
        "schema": SCHEMA,
        "artifact_schema": ARTIFACT,
        "fingerprint_algorithm": TOKEN,
        "family": "A read between a table's pivots on one key (11.1.44)",
        "cases": cases(),
    }
    (VECTORS / "interpolated.json").write_text(json.dumps(document, indent=2) + "\n")


if __name__ == "__main__":
    main()
