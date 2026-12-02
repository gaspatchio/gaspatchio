# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A declared product on the wire: its payload, the tables it reads, and validate.

The product's node carries section 17's payload and no other node does:
- the declaration's members, as the product was declared;
- the axis it was valued on;
- the columns at the roots of what its trees read.

A table the product's trees read is a table the model reads, wherever the
model reads nothing else of it. So it is in the document's directory, in
the product node's reads_assumptions, and in the graph fingerprint
validate recomputes. The formulas digest masks the schedule and the bases
the product's calls carry. validate holds a column's lives to a state the
product declares.
"""

from __future__ import annotations

import datetime
import json
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape
from gaspatchio.curves import Curve
from gaspatchio.frame.graph import GraphExporter, validate_artifact
from gaspatchio.frame.graph.artifact import _AXIS_COLUMNS
from gaspatchio.frame.graph.execution import inspect_execution
from gaspatchio.frame.graph.fingerprint import (
    _assumption_fingerprints,
    content_attributes,
)
from gaspatchio.frame.graph.graph_builder import fold as fold_graph
from gaspatchio.frame.graph.graph_models import Provenance
from gaspatchio.frame.lowering import artefacts
from gaspatchio.frame.lowering.state_graph_fold import time_axis_of
from gaspatchio.multistate import StateGraph
from gaspatchio.multistate._compile import compile_product
from gaspatchio.schedule import Schedule
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.occupancy_reads import read
from tests.multistate.test_dlr_declaration import declare

if TYPE_CHECKING:
    from gaspatchio.assumptions import Table

CLAIMS = [(55, 3), (60, 30)]


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("state_graph_export")


@pytest.fixture
def af() -> ActuarialFrame:
    return projected(
        policies(
            [age for age, _ in CLAIMS],
            months_on_claim=[d for _, d in CLAIMS],
            age_at_claim=[age + (-d) // 12 for age, d in CLAIMS],
        )
    )


def claims(af: ActuarialFrame) -> dict[str, object]:
    return {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }


def exported(af: ActuarialFrame, profile: str = "audit") -> dict[str, Any]:
    return json.loads(GraphExporter(af).export(profile=profile, include_source=False))


def products(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [node for node in document["nodes"] if node["kind"] == "state_graph"]


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_the_product_s_node_carries_its_payload_and_validates(
    af: ActuarialFrame, tables: dict[str, Table], profile: str
) -> None:
    g = declare(af, tables)
    af.on_claim = read(af, g, state="disabled")
    document = exported(af, profile)

    (product,) = products(document)
    payload = product["state_graph"]
    declared = {k: v for k, v in payload.items() if k not in {"time_axis", "basis"}}
    assert declared == compile_product(g).product
    assert payload["time_axis"] == {
        "periods": "num_proj_months",
        "frequency": "monthly",
        "intensity_basis": "annual",
    }
    assert payload["basis"] == ["issue_age"]
    assert (product["column"], product["version"], product["provenance"]) == (
        None,
        None,
        None,
    )
    assert product["reads"] == ["attained_age@1", "num_proj_months@1"]
    assert not [
        n
        for n in document["nodes"]
        if n["kind"] != "state_graph" and "state_graph" in n
    ]
    report = validate_artifact(document, deep=True)
    assert report.ok, report.findings


def test_a_table_read_only_inside_the_product_is_in_every_table_walk(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The directory, the node's names and the recomputed fingerprint agree."""
    af.on_claim = read(af, declare(af, tables), state="disabled")
    names = {table.name for table in tables.values()}
    contents = {table._registered_sha for table in tables.values()}  # noqa: SLF001
    document = exported(af)

    directory = {
        entry["name"]: entry["fingerprint"]
        for entry in document["assumptions"]
        if entry["kind"] == "table"
    }
    assert set(directory) == names
    assert set(directory.values()) == contents
    (product,) = products(document)
    assert names <= set(product["reads_assumptions"])
    (reading,) = [n for n in document["nodes"] if n["id"] == "on_claim@1"]
    assert reading["reads_assumptions"] == []
    assert _assumption_fingerprints(fold_graph(af)) == contents
    report = validate_artifact(document, deep=True)
    assert report.ok, report.findings


def test_two_valuations_export_one_product_and_validate(
    tables: dict[str, Table],
) -> None:
    """One product, a node per column, its fingerprint unmoved as lines swap."""

    def document(open_claims_first: bool) -> dict[str, Any]:  # noqa: FBT001
        af = projected(
            policies(
                [age for age, _ in CLAIMS],
                months_on_claim=[d for _, d in CLAIMS],
                age_at_claim=[age + (-d) // 12 for age, d in CLAIMS],
            )
        )
        g = declare(af, tables)
        lines: list[tuple[str, str, dict[str, object]]] = [
            ("open_on_claim", "disabled", claims(af)),
            ("open_dead", "dead", claims(af)),
            ("active", "active", {}),
            ("on_claim", "disabled", {}),
        ]
        for column, state, valuation in lines if open_claims_first else lines[::-1]:
            af[column] = read(af, g, state=state, **valuation)
        return exported(af)

    one, other = document(open_claims_first=True), document(open_claims_first=False)
    for written in (one, other):
        report = validate_artifact(written, deep=True)
        assert report.ok, report.findings
        assert len([n for n in written["nodes"] if n.get("extracts")]) == 4
    (first,), (second,) = products(one), products(other)
    assert first["fingerprint"] == second["fingerprint"]


def test_a_column_holding_lives_in_a_state_the_product_lacks_is_found(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    document = exported(af)
    (reading,) = [n for n in document["nodes"] if n.get("extracts")]
    reading["extracts"]["state"] = "retired"
    report = validate_artifact(document)
    messages = [f.message for f in report.findings if f.severity == "error"]
    assert any(
        "the lives in 'retired'" in m and "declares no such state" in m
        for m in messages
    ), messages


def test_a_column_holding_lives_it_does_not_read_is_found_as_lives(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    document = exported(af)
    (reading,) = [n for n in document["nodes"] if n.get("extracts")]
    reading["reads"] = []
    report = validate_artifact(document)
    messages = [f.message for f in report.findings if f.severity == "error"]
    assert any(
        "holds the lives in 'disabled' of the state graph" in m
        and "is not among what it reads: nothing" in m
        for m in messages
    ), messages


def test_lineage_reaches_the_lives_from_a_table_the_product_reads(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    af.on_claim = read(af, declare(af, tables), state="disabled")
    assert "on_claim@1" in af.graph.affected(assumption=tables["ix"].name)


def test_the_executable_record_binds_each_read_its_trees_name(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The reading node binds the product and its seeds, as its tree names them."""
    af.open_on_claim = read(af, declare(af, tables), state="disabled", **claims(af))
    inspection = inspect_execution(exported(af, "executable"))
    assert inspection.validation.ok, inspection.validation.findings
    mismatched = [f for f in inspection.findings if f.code == "read_binding_mismatch"]
    assert mismatched == [], mismatched


def test_a_model_holding_a_product_round_trips_through_validate_and_execution(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Exported, written out, read back: valid, and every read bound as its tree names.

    Neither the product's node nor a column reading its lives -- from the
    start of the run or from open claims -- meets a schema refusal or a
    binding mismatch.
    """
    g = declare(af, tables)
    af.active = read(af, g, state="active")
    af.open_on_claim = read(af, g, state="disabled", **claims(af))
    document = json.loads(json.dumps(exported(af, "executable")))
    (product,) = products(document)

    report = validate_artifact(document, deep=True)
    assert report.ok, report.findings
    inspection = inspect_execution(document)
    assert inspection.validation.ok, inspection.validation.findings
    concerned = {product["id"], "active@1", "open_on_claim@1"}
    assert concerned <= set(inspection.reachable)
    mismatched = [f for f in inspection.findings if f.code == "read_binding_mismatch"]
    assert mismatched == [], mismatched
    # The product's trees are a calculation an engine can run, every read of
    # its lives is in the vocabulary, and every base they name is on the file.
    on_the_reads = [
        (f.where, f.code)
        for f in inspection.findings
        if f.where.removeprefix("/nodes/").partition("/")[0] in concerned
    ]
    assert on_the_reads == []


def test_a_table_a_rate_reads_is_asked_for_at_the_rate_that_reads_it(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """With the tables left out of the file, each tree says which one it needs."""
    af.active = read(af, declare(af, tables), state="active")
    document = json.loads(
        GraphExporter(af).export(
            profile="executable", include_tables=False, include_source=False
        )
    )
    (product,) = products(document)
    inspection = inspect_execution(document)
    assert inspection.validation.ok, inspection.validation.findings

    at_the_trees = {
        f.where.removeprefix(f"/nodes/{product['id']}/state_graph")
        for f in inspection.findings
        if f.code == "missing_payload" and "/state_graph/" in f.where
    }
    rates = product["state_graph"]["transitions"]
    assert at_the_trees == {
        f"/transitions/{index}/probability" for index in range(len(rates))
    }


def _swapped_curves_document(
    *, dead_rate: float, lapse_rate: float
) -> tuple[dict[str, Any], list[list[float]]]:
    """Export a model valuing dead on one flat curve and lapse on another.

    Returned with the lives in 'dead' each policy holds, as the model values them.
    """
    af = projected(policies([40, 50]))
    af.tt = af.month / 12.0 + 1.0
    dead = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[dead_rate, dead_rate])
    lapse = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[lapse_rate, lapse_rate])
    g = StateGraph("swap", states=["active", "lapsed", "dead"])
    g.probability("active", "dead", dead.spot_rate(af.tt))
    g.probability("active", "lapsed", lapse.spot_rate(af.tt))
    af.dead = read(af, g, state="dead")
    return exported(af), af.collect()["dead"].to_list()


def test_two_products_reading_curves_in_swapped_places_are_two_models() -> None:
    """Dead on 3% and lapse on 10%, against the same two curves swapped.

    The two products share a fingerprint, a node id and a set of bases, and
    value differently: one audit stamp on both would be a wrong identity.
    Each model stands alone, in a graph and an export of its own, and its
    graph fingerprint is its own -- the product's node carries the digest of
    which basis each tree reads, and the node's fingerprint moves with it.
    """
    one, valued_one = _swapped_curves_document(dead_rate=0.03, lapse_rate=0.10)
    other, valued_other = _swapped_curves_document(dead_rate=0.10, lapse_rate=0.03)
    assert valued_one != valued_other
    for written in (one, other):
        report = validate_artifact(written, deep=True)
        assert report.ok, report.findings
    (first,), (second,) = products(one), products(other)
    assert first["id"] == second["id"]
    assert one["assumptions"] == other["assumptions"]
    read_by_edge = [
        [
            edge["probability"]["attrs"]["curve"]
            for edge in node["state_graph"]["transitions"]
        ]
        for node in (first, second)
    ]
    assert read_by_edge[0] == read_by_edge[1][::-1] != read_by_edge[1]
    assert one["formulas_fingerprint"] == other["formulas_fingerprint"]
    assert first["local_fingerprint"] != second["local_fingerprint"]
    assert first["fingerprint"] != second["fingerprint"]
    assert one["graph_fingerprint"] != other["graph_fingerprint"]


def test_the_basis_reaches_the_columns_a_per_policy_axis_is_stamped_from() -> None:
    """A rate keyed on each policy's own start date reads its inception date.

    Two policies of one age, incepted in 2010 and 2020, on an axis from each
    one's inception: a rate read off the start year values them differently,
    so the columns the payload names must tell them apart. The start date
    the projection stamped is followed back to the inception column it was
    stamped from; only the axis itself -- the horizon and the period index --
    ends the walk.
    """
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "issue_age": [40, 40],
                "incep": [datetime.date(2010, 1, 1), datetime.date(2020, 1, 1)],
            }
        )
    ).projection.set(
        schedule=Schedule.from_inception(
            inception_column="incep", n_periods=24, frequency="1M"
        )
    )
    af.start_year = af.projection_start_date.polars_native().dt.year()
    af.q = (af.start_year - 2000) * 0.001
    g = StateGraph("by_start", states=["active", "dead"])
    g.probability("active", "dead", af.q)
    af.dead = read(af, g, state="dead")
    first, second = af.collect()["dead"].to_list()
    assert first[1] != second[1]

    document = exported(af)
    (product,) = products(document)
    assert product["state_graph"]["basis"] == ["incep"]
    report = validate_artifact(document, deep=True)
    assert report.ok, report.findings


@pytest.mark.parametrize(
    ("axis", "index"),
    [
        (
            {
                "start_date": datetime.date(2026, 1, 1),
                "n_periods": 4,
                "frequency": "monthly",
            },
            {"month"},
        ),
        (
            {
                "start_date": datetime.date(2026, 1, 1),
                "n_periods": 4,
                "frequency": "quarterly",
            },
            {"month"},
        ),
        ({"n_periods": 4, "step_years": 0.25}, {"step"}),
        ({"n_periods": 4, "steps_per_year": 4}, {"step", "month"}),
        (
            {
                "schedule": Schedule.from_inception(
                    inception_column="incep", n_periods=4, frequency="1M"
                )
            },
            set(),
        ),
        (
            {
                "valuation_date": datetime.date(2026, 1, 1),
                "until": "term_months",
                "until_value": "term_months",
                "frequency": "monthly",
            },
            {"month"},
        ),
    ],
    ids=[
        "monthly",
        "quarterly",
        "step-years",
        "steps-per-year",
        "from-inception",
        "per-policy",
    ],
)
def test_the_axis_the_basis_stops_at_is_what_the_frame_stamps(
    axis: dict[str, Any], index: set[str]
) -> None:
    """The horizon and the period index are stamped as the axis; dates are not."""
    af = ActuarialFrame(
        pl.DataFrame(
            {
                "policy_id": [1, 2],
                "incep": [datetime.date(2010, 1, 1), datetime.date(2020, 1, 1)],
                "term_months": [3, 4],
            }
        )
    ).projection.set(**axis)
    stamped = {
        node.data.column
        for node in fold_graph(af).nodes.values()
        if node.data.provenance is Provenance.PROJECTION
    }
    on_the_axis = stamped & _AXIS_COLUMNS
    assert on_the_axis == {"num_proj_months", *index}
    assert stamped - _AXIS_COLUMNS <= {"projection_start_date", "projection_end_date"}


def test_the_formulas_digest_masks_what_the_product_s_calls_carry_as_data() -> None:
    assert content_attributes("state_graph") == {"schedule", "bases"}
    assert content_attributes("state_graph.occupancy") == {"schedule", "bases"}


@pytest.mark.parametrize(
    ("schedule", "axis"),
    [
        (
            Schedule.from_calendar_grid(
                start_date=datetime.date(2026, 1, 31), n_periods=4, frequency="3M"
            ),
            {"frequency": "quarterly"},
        ),
        (
            Schedule.fixed_step(n_periods=10, step_years=0.1),
            {"frequency": None, "step_years": 0.1},
        ),
        (
            Schedule.fixed_step(n_periods=12, steps_per_year=12),
            {"frequency": None, "steps_per_year": 12},
        ),
    ],
    ids=["quarterly", "step-years", "steps-per-year"],
)
def test_the_time_axis_states_the_projection_s_period(
    schedule: Schedule, axis: dict[str, object]
) -> None:
    assert time_axis_of(schedule) == {
        "periods": "num_proj_months",
        "intensity_basis": "annual",
        **axis,
    }


@pytest.mark.parametrize("profile", ["audit", "executable"])
def test_only_the_engine_s_own_text_names_the_fold_s_working_column(
    af: ActuarialFrame, tables: dict[str, Table], profile: str
) -> None:
    """A reader is never shown the fold's working column, save in the engine's text.

    ``lowered`` is the engine's rendering of what ran, off the wire unless
    the export is asked for it, and it reads the fold's working column as the
    engine does, as it reads a compiled rollforward's struct. Every other
    field of the document names the product by its node and the lives by
    their state.
    """
    af.on_claim = read(af, declare(af, tables), state="disabled")
    exporter = GraphExporter(af)
    assert "__state_graph_" not in exporter.export(
        profile=profile, include_source=False
    )
    lowered = exporter.export(
        profile=profile, include_source=False, include_lowered=True
    )
    assert "__state_graph_" in lowered
