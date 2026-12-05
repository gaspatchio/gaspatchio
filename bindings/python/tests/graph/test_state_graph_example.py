# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Section 17's state graph example, written by this producer from a model valuing it.

Section 17 stands one example artifact behind each payload section it
reserves. The state graph's was written by hand while no line of this
package valued a reserve; it is now an emission: the disability income
product below -- three states, a clock on 'disabled' with age at claim fixed
on entry, a select recovery rate, a benefit capped by its benefit period, a
premium collected while active and a death benefit on either move into
'dead' -- declared on a projected book of two policies, read for its lives on
claim and for its value at the start, and exported at the ``audit`` profile.

The model is a function in this module rather than data beside the file, so
that it cannot drift from the file it produced, as the conformance corpus's
is (``tests/graph/test_conformance_corpus.py``). An emission's ``created_at``
and seal move with every run, as its producer block moves with every release,
so the file is held to a fresh emission whole but for those three, never byte
for byte. After a deliberate change to the model, the byte grammar or the
payload, or to this module's text, write it again with::

    .venv/bin/python -m tests.graph.test_state_graph_example
"""

from __future__ import annotations

import datetime
import json
import sys
from functools import cache
from pathlib import Path
from typing import Any, cast

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table
from gaspatchio.frame.graph import (
    DOCUMENT_DIGEST_FIELD,
    GraphExporter,
    document_digest_of,
    validate_artifact,
)
from gaspatchio.frame.graph.validate import _payload_digest
from gaspatchio.multistate import StateGraph

# The repository this checkout is, so that the published file names paths
# inside it rather than on the machine that wrote it.
_REPOSITORY = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPOSITORY / "spec" / "graph-artifact" / "conformance"))
from reader.state_graph import _fingerprint  # noqa: E402
from reference import verify  # noqa: E402

_EXAMPLE = Path(__file__).parent / "goldens" / "state_graph_example.json"
# What writes the file again, named in the failure that asks for it.
_REGENERATION = ".venv/bin/python -m tests.graph.test_state_graph_example"
# The ages the book reaches: issued at 45 and 47, two years of cover.
_AGES = [45, 46, 47, 48, 49]
_VALUATION = datetime.date(2026, 1, 1)
# A policy's boundaries: 24 months of cover and the one it ends on.
_BOUNDARIES = 25
# The disability reserve of the two policies, from an exact reference outside
# this package: 60-digit decimals written from the model's text and section
# 17's prose, with the published tables' rows and none of the payload's trees.
# It walks the cells forward and recurses back, and both agree to 1e-45 with
# every path enumerated over eleven periods. The first pair is the book below;
# the second is that book with the first policy's benefit period at 24 months.
_CAPPED_RESERVES = [-819.66359413411225, -1229.49781878606283]
_UNCAPPED_RESERVES = [-791.15882603243544, -1229.49781878606283]
# How far doubles summing 25 periods at these amounts stand from the reference.
_READER_TOLERANCE = 1e-10
# Mortality by age: one row per age in ``_AGES``, female then male.
_MORTALITY = [
    0.0011, 0.0016,
    0.0012, 0.0017,
    0.0013, 0.0019,
    0.0014, 0.0021,
    0.0016, 0.0023,
]  # fmt: skip
# Select recovery: one row per age at claim, for claim months 0, 1 and 2.
_SELECT_RECOVERY = [
    0.62, 0.41, 0.30,
    0.60, 0.40, 0.29,
    0.58, 0.38, 0.28,
    0.56, 0.37, 0.27,
    0.54, 0.36, 0.26,
]  # fmt: skip


def _table(name: str, keys: dict[str, list[Any]], rates: list[float]) -> Table:
    return Table(
        name=name,
        source=pl.DataFrame({**keys, "rate": rates}),
        dimensions={key: key for key in keys},
        value="rate",
    )


@cache
def _bases() -> dict[str, Table]:
    """Register the product's five bases once per process, under the example's names."""
    claim_months = [0, 1, 2]
    return {
        "di_incidence": _table(
            "di_incidence", {"age": _AGES}, [0.0041, 0.0046, 0.0052, 0.0058, 0.0065]
        ),
        "di_occ_loading": _table(
            "di_occ_loading",
            {"occ_class": ["manual", "professional", "skilled"]},
            [1.6, 0.8, 1.0],
        ),
        "di_mortality": _table(
            "di_mortality",
            {
                "age": [age for age in _AGES for _ in ("F", "M")],
                "sex": ["F", "M"] * len(_AGES),
            },
            _MORTALITY,
        ),
        "di_recovery_select": _table(
            "di_recovery_select",
            {
                "age_at_claim": [age for age in _AGES for _ in claim_months],
                "claim_month": claim_months * len(_AGES),
            },
            _SELECT_RECOVERY,
        ),
        "di_recovery": _table(
            "di_recovery", {"age": _AGES}, [0.050, 0.048, 0.046, 0.044, 0.042]
        ),
    }


def the_example_model() -> ActuarialFrame:
    """Return the model section 17's state graph example is an emission of."""
    tables = _bases()
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "issue_age": [45, 47],
                "sex": ["F", "M"],
                "occ_class": ["manual", "skilled"],
                "benefit_period_months": [12, 60],
                "monthly_benefit": [1000.0, 2500.0],
                "monthly_premium": [45.0, 80.0],
                "sum_assured": [50_000.0, 90_000.0],
                "term_months": [24, 24],
            }
        )
    )
    af = af.projection.set(
        valuation_date=_VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    af.attained_age = af.issue_age + af.month // 12
    g = StateGraph("disability_income_3state", states=["active", "disabled", "dead"])
    g.clock("disabled", ultimate_after=None)
    on_claim = g.time_in("disabled")
    age_at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
    mortality = tables["di_mortality"].lookup(age=af.attained_age, sex=af.sex)
    g.intensity(
        "active",
        "disabled",
        tables["di_incidence"].lookup(age=af.attained_age)
        * tables["di_occ_loading"].lookup(occ_class=af.occ_class),
    )
    g.intensity("active", "dead", mortality)
    g.intensity(
        "disabled",
        "active",
        when(on_claim < 3)
        .then(
            tables["di_recovery_select"].lookup(
                age_at_claim=age_at_claim, claim_month=on_claim.clip(0, 2)
            )
        )
        .otherwise(tables["di_recovery"].lookup(age=af.attained_age)),
    )
    g.intensity("disabled", "dead", mortality * 3.4)
    g.pays(
        af.monthly_benefit,
        while_in="disabled",
        timing="end_of_period",
        name="benefit",
        pattern=when(on_claim < af.benefit_period_months).then(1.0).otherwise(0.0),
    )
    g.collects(
        af.monthly_premium,
        while_in="active",
        timing="beginning_of_period",
        name="premium",
    )
    g.pays(af.sum_assured, on=("*", "dead"), name="death_benefit")
    af.on_claim = g.occupancy(af, state="disabled")
    af.disability_reserve = g.reserve(af, given="active", discount=0.04)
    return af


def exported() -> dict[str, Any]:
    """Return the model's ``audit`` artifact, in the form the example is published in.

    The source is withheld and the library versions with it, as the corpus's
    are: the example's subject is the payload, not this module's text or one
    machine's build.
    """
    return cast(
        "dict[str, Any]",
        json.loads(
            GraphExporter(the_example_model()).export(
                source_root=_REPOSITORY, include_source=False, versions="withheld"
            )
        ),
    )


def _published() -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(_EXAMPLE.read_text("utf-8")))


def _product(document: dict[str, Any]) -> dict[str, Any]:
    (node,) = [node for node in document["nodes"] if node["kind"] == "state_graph"]
    return node


def _digests(document: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {
        node["id"]: (node["local_fingerprint"], node["fingerprint"])
        for node in document["nodes"]
    }


def test_the_published_example_is_what_this_producer_writes() -> None:
    """Every digest, and the payload member for member, as an emission writes them."""
    fresh, published = exported(), _published()

    assert fresh["graph_fingerprint"] == published["graph_fingerprint"], (
        f"{_EXAMPLE.name} is not what the model in this module exports. Write it "
        f"again with `{_REGENERATION}` from bindings/python."
    )
    assert fresh["formulas_fingerprint"] == published["formulas_fingerprint"]
    assert _digests(fresh) == _digests(published)
    assert _product(fresh)["state_graph"] == _product(published)["state_graph"]


def test_the_example_is_still_the_artifact_this_producer_writes() -> None:
    """Not only the digests: everything the file says, the producer still says.

    No digest is taken over an edge, a formula, a source location or the book,
    so a file holding every digest could still be a published account of a
    producer nobody runs any more.

    Three fields are excluded, as they are for the conformance corpus, and none
    is a fact about the model: the timestamp moves on every regeneration, the
    producer block on every release, and the seal is taken with the timestamp
    inside it. The source's digest and every source location are held with the
    rest, so a change to this module's text asks for the file to be written
    again.
    """
    fresh, published = exported(), _published()

    for artifact in (fresh, published):
        del artifact["created_at"]
        del artifact["producer"]
        del artifact[DOCUMENT_DIGEST_FIELD]

    assert fresh == published, (
        f"{_EXAMPLE.name} is no longer what this producer writes. If the change "
        f"that caused this was deliberate, regenerate the file with "
        f"`{_REGENERATION}` from bindings/python."
    )


def test_the_payload_writes_its_members_in_the_order_section_17_states() -> None:
    """States as declared; every other member in an order the lines cannot move.

    The model declares the moves active -> disabled, active -> dead,
    disabled -> active, disabled -> dead and the payments benefit, premium,
    death_benefit; the payload writes the moves by the name of the state left
    and then the name of the state entered, and the payments by name.
    """
    payload = _product(_published())["state_graph"]

    assert list(payload) == [
        "name",
        "states",
        "transitions",
        "clocks",
        "entries",
        "payments",
        "time_axis",
        "basis",
    ]
    assert payload["states"] == ["active", "disabled", "dead"]
    assert [(move["from"], move["to"]) for move in payload["transitions"]] == [
        ("active", "dead"),
        ("active", "disabled"),
        ("disabled", "active"),
        ("disabled", "dead"),
    ]
    assert list(payload["clocks"]) == ["disabled"]
    assert [entry["name"] for entry in payload["entries"]] == ["age_at_claim"]
    assert [payment["name"] for payment in payload["payments"]] == [
        "benefit",
        "death_benefit",
        "premium",
    ]
    (death,) = [p for p in payload["payments"] if p["name"] == "death_benefit"]
    assert death["on"] == [
        {"from": "active", "to": "dead"},
        {"from": "disabled", "to": "dead"},
    ]
    assert payload["time_axis"] == {
        "periods": "num_proj_months",
        "frequency": "monthly",
        "intensity_basis": "annual",
    }
    assert payload["basis"] == [
        "issue_age",
        "sex",
        "occ_class",
        "benefit_period_months",
    ]


def test_the_example_holds_under_the_deep_reading_and_its_seal_holds() -> None:
    """Every fingerprint, every inlined base's and the seal, taken again."""
    published = _published()
    report = validate_artifact(published, deep=True)

    assert [f.message for f in report.findings if f.severity == "error"] == []
    assert published[DOCUMENT_DIGEST_FIELD] == document_digest_of(published)


def test_the_reserve_reads_the_product_and_the_amounts_it_multiplies() -> None:
    """The amounts are the policies' own columns, read by the valuing line.

    The value at the start is struck for every stream the product declares:
    the benefit and the death benefit paid, the premium collected.
    """
    published = _published()
    product = _product(published)["id"]
    (reserve,) = [n for n in published["nodes"] if n["id"] == "disability_reserve@1"]
    (lives,) = [n for n in published["nodes"] if n["id"] == "on_claim@1"]

    assert product.startswith("state_graph:")
    assert len(product.removeprefix("state_graph:")) == 12
    assert reserve["reads"] == [
        "monthly_benefit",
        product,
        "sum_assured",
        "monthly_premium",
    ]
    extracts = reserve["extracts"]
    assert {
        (e["compilation"], e["quantity"], e.get("state"), e["payment"])
        for e in (extracts if isinstance(extracts, list) else [extracts])
    } == {
        (product, "value0", None, "benefit"),
        (product, "value0", None, "death_benefit"),
        (product, "value0", None, "premium"),
    }
    assert lives["reads"] == [product]


def _value_at_start(key: str, payment: str) -> dict[str, Any]:
    """Return section 17.2's value at the start of one stream, at 4% a year."""
    return {
        "op": "call",
        "name": "state_graph.value0",
        "args": [{"op": "lit", "value": 0.04}],
        "attrs": {
            "fingerprint": key,
            "schedule": "unread",
            "bases": "unread",
            "given": "active",
            "payment": payment,
        },
    }


def _at_amount(column: str, key: str, payment: str) -> dict[str, Any]:
    return {
        "op": "binop",
        "kind": "mul",
        "left": {"op": "col", "name": column},
        "right": _value_at_start(key, payment),
    }


@pytest.mark.parametrize(
    ("benefit_periods", "reserves"),
    [
        pytest.param([12, 60], _CAPPED_RESERVES, id="policy_1_capped_at_12_months"),
        pytest.param([24, 60], _UNCAPPED_RESERVES, id="neither_cap_reached_in_the_run"),
    ],
)
def test_a_reader_outside_this_package_reaches_the_reference_reserve(
    benefit_periods: list[int], reserves: list[float]
) -> None:
    """The published payload and tables value the book, with no producer in the room.

    The standard library reader takes the file's payload and inlined tables
    and a book typed here, and writes the line as the model does: the benefit
    and the death benefit at their amounts, less the premium at its amount.
    The expected numbers are not this package's answer, and an ``audit``
    artifact carries none of its own. The second case is the same file with
    the first policy's benefit period at 24 months, which the run never
    reaches, so a pattern read wrongly, or not at all, misses one of the two.
    """
    published = _published()
    product = _product(published)
    key = _fingerprint(product["state_graph"])
    assert key.removeprefix("sha256:").startswith(
        product["id"].removeprefix("state_graph:")
    )
    horizon = range(_BOUNDARIES)
    case = {
        "id": "state-graph-example-reserve",
        "case_kind": "value",
        "inputs": {
            "attained_age": {
                "dtype": "list[i64]",
                "values": [
                    [45 + t // 12 for t in horizon],
                    [47 + t // 12 for t in horizon],
                ],
            },
            "sex": {"dtype": "str", "values": ["F", "M"]},
            "occ_class": {"dtype": "str", "values": ["manual", "skilled"]},
            "benefit_period_months": {"dtype": "i64", "values": benefit_periods},
            "num_proj_months": {"dtype": "i64", "values": [_BOUNDARIES, _BOUNDARIES]},
            "monthly_benefit": {"dtype": "f64", "values": [1000.0, 2500.0]},
            "monthly_premium": {"dtype": "f64", "values": [45.0, 80.0]},
            "sum_assured": {"dtype": "f64", "values": [50_000.0, 90_000.0]},
        },
        "assumptions": published["assumptions"],
        "compilations": {key: product["state_graph"]},
        "expr": {
            "op": "binop",
            "kind": "sub",
            "left": {
                "op": "binop",
                "kind": "add",
                "left": _at_amount("monthly_benefit", key, "benefit"),
                "right": _at_amount("sum_assured", key, "death_benefit"),
            },
            "right": _at_amount("monthly_premium", key, "premium"),
        },
        "expected": {"dtype": "f64", "values": reserves},
        "comparison": {"atol": _READER_TOLERANCE, "rtol": 0.0},
    }

    assert verify(case) == []


def test_every_base_the_example_inlines_rehashes_to_its_declared_digest() -> None:
    """Each inlined base re-hashes to its fingerprint; each rate names its table's.

    The five tables and the projection's schedule are inlined, each in the form
    its digest is taken over, and every lookup inside the payload states the
    fingerprint of the table entry it names.
    """
    published = _published()
    entries = {entry["name"]: entry for entry in published["assumptions"]}
    inlined = [
        entry
        for entry in published["assumptions"]
        if isinstance(entry.get("payload"), dict) and "omitted" not in entry["payload"]
    ]

    assert {entry["kind"] for entry in inlined} == {"schedule", "table"}
    for entry in inlined:
        taken, _ = _payload_digest(entry["kind"], entry["payload"])
        assert taken == entry["fingerprint"], entry["name"]
    payload = _product(published)["state_graph"]
    lookups = [
        node["attrs"]
        for move in payload["transitions"]
        for node in _calls(move.get("intensity") or move.get("probability"))
        if node.get("name") == "lookup"
    ]
    assert {attrs["table"] for attrs in lookups} == {
        "di_incidence",
        "di_occ_loading",
        "di_mortality",
        "di_recovery_select",
        "di_recovery",
    }
    for attrs in lookups:
        assert attrs["table_fingerprint"] == entries[attrs["table"]]["fingerprint"]


def _calls(tree: object) -> list[dict[str, Any]]:
    """Return every call written anywhere inside an operation tree."""
    if isinstance(tree, list):
        return [call for child in tree for call in _calls(child)]
    if not isinstance(tree, dict):
        return []
    found = [call for child in tree.values() for call in _calls(child)]
    if tree.get("op") == "call":
        found.append(tree)
    return found


def _write_the_example() -> None:
    """Write the example from the model above -- regeneration, in one place."""
    written = json.dumps(exported(), indent=2, ensure_ascii=False)
    _EXAMPLE.write_text(f"{written}\n", "utf-8")


if __name__ == "__main__":
    _write_the_example()
