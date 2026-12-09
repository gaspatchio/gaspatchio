# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Valuing a declared product on a projected frame: its checks, and the run's name.

``fold`` refuses a valuation it cannot run -- no projection, a column the
product reads that the frame lacks, a seed that is missing or misplaced or not
one whole number per policy, an intensity on a period with no length in years
-- before anything is built. It names the run by the product's logic, the
projection and the identity of every table the product reads, and the
valuation by where the lives start and their seeds. It converts annual forces
on the projection's own period, and reads a rate out of an unclocked state
across periods as the model wrote it.
"""

from __future__ import annotations

import dataclasses
import datetime
import math
import re
import types
from importlib import import_module

import numpy as np
import polars as pl
import pytest

from gaspatchio import ActuarialFrame, _shape, when
from gaspatchio._semantic.ir import (
    AtEntry,
    BinOp,
    Call,
    Col,
    EngineNative,
    Lit,
    OpNode,
    State,
    TimeIn,
    WhenThen,
    walk,
)
from gaspatchio._warning import GaspatchioWarning
from gaspatchio.accessors import projection_frame
from gaspatchio.assumptions import Table
from gaspatchio.curves import Curve
from gaspatchio.errors import ValidationError
from gaspatchio.frame.graph import assumptions
from gaspatchio.frame.lowering import artefacts, state_graph_fold
from gaspatchio.frame.lowering.context import LoweringContext
from gaspatchio.frame.lowering.state_graph_fold import (
    bases_of,
    fold_spec,
    product_reads,
    state_graph_column,
)
from gaspatchio.frame.lowering.state_graph_spec import (
    FoldSpec,
    StateGraphProduct,
    fold_column,
    is_state_graph_column,
    valuation_of,
    valuation_reads,
)
from gaspatchio.multistate import StateGraph, _fold
from gaspatchio.multistate._compile import compile_product
from gaspatchio.multistate._fold import Folded, Prepared, fold, prepare
from gaspatchio.multistate.graph import _off_one_cell
from gaspatchio.scenarios import with_scenarios
from tests.multistate import ip_basis
from tests.multistate.ip_book import VALUATION, ip_tables, policies, projected
from tests.multistate.ip_models import ip_ref_model
from tests.multistate.referee import RefModel, solve
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_plan import TOL, assert_each_policy_once, gap

# The module, not the function the package exports under its name.
fingerprint = import_module("gaspatchio.frame.graph.fingerprint")
NAME = re.compile(r"__state_graph_([0-9a-f]{16})_([0-9a-f]{8})")
CLAIMS = [(55, 3), (60, 30)]
# Annual forces out of each state of the disability product below; recovery
# rises with the months on claim and levels off after a year.
DISABILITY_STATES = ("active", "disabled", "dead")
DISABILITY_MOVES = (
    ("active", "disabled"),
    ("active", "dead"),
    ("disabled", "active"),
    ("disabled", "dead"),
)
RECOVERY_LEVELS_AFTER = 12


@pytest.fixture(autouse=True)
def registries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave the process's state graph registries, and the struct types, as found."""
    for held in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS"):
        monkeypatch.setattr(artefacts, held, dict(getattr(artefacts, held)))
    monkeypatch.setattr(_shape, "_STRUCT_TYPES", dict(_shape._STRUCT_TYPES))  # noqa: SLF001


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("fold_valuation")


@pytest.fixture
def af() -> ActuarialFrame:
    return projected(
        policies(
            [age for age, _ in CLAIMS],
            months_on_claim=[d for _, d in CLAIMS],
            age_at_claim=[age + (-d) // 12 for age, d in CLAIMS],
        )
    )


def lives(folded: Folded, state: str) -> dict[int, list[float]]:
    out = folded.plan.select(
        "policy_id",
        pl.col(folded.occupancy(state)).alias("lives"),
    ).collect()
    assert_each_policy_once(out)
    return dict(zip(out["policy_id"].to_list(), out["lives"].to_list(), strict=True))


def parts(folded: Folded) -> tuple[str, str]:
    match = NAME.fullmatch(folded.column)
    assert match is not None, folded.column
    return match.group(1), match.group(2)


def test_the_fold_values_the_product_policy_by_policy(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    folded = fold(af, declare(af, tables))
    assert folded.occupancy("disabled") == f"{folded.column}_occ_1"
    parts(folded)
    got = lives(folded, "disabled")
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "active").occupancy["disabled"]
        assert gap(got[pid], ref) <= TOL, pid


def test_two_valuations_of_one_product_on_one_frame_are_two_runs(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """Lives starting active, and the same policies as claims open at valuation."""
    g = declare(af, tables)
    active = fold(af, g)
    open_claims = fold(
        af,
        g,
        given="disabled",
        time_in=af.months_on_claim,
        entry={"age_at_claim": af.age_at_claim},
    )
    assert parts(active)[0] == parts(open_claims)[0]
    assert parts(active)[1] != parts(open_claims)[1]
    got = lives(open_claims, "disabled")
    for pid, (age, d) in enumerate(CLAIMS, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "disabled", d).occupancy["disabled"]
        assert gap(got[pid], ref) <= TOL, pid
    assert fold(af, g).column == active.column


def test_a_whole_number_time_in_starts_every_life_that_many_periods_in(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    seed = 3
    folded = fold(
        af,
        declare(af, tables),
        given="disabled",
        time_in=seed,
        entry={"age_at_claim": af.issue_age + (-seed) // 12},
    )
    got = lives(folded, "disabled")
    for pid, (age, _) in enumerate(CLAIMS, start=1):
        ref = solve(ip_ref_model(age, 1.0, None), "disabled", seed)
        assert gap(got[pid], ref.occupancy["disabled"]) <= TOL, pid


def test_one_product_on_two_projections_is_two_runs(tables: dict[str, Table]) -> None:
    """The projection's schedule names the run; where the lives start is unchanged."""
    book = policies([age for age, _ in CLAIMS])
    monthly = projected(book)
    g = declare(monthly, tables)
    on_months = parts(fold(monthly, g))
    on_quarters = parts(fold(projected(book, frequency="quarterly"), g))
    assert on_months[0] != on_quarters[0]
    assert on_months[1] == on_quarters[1]


def test_seeds_that_differ_name_a_different_valuation(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    entry = {"age_at_claim": af.age_at_claim}
    one = fold(af, g, given="disabled", time_in=af.months_on_claim, entry=entry)
    later = fold(af, g, given="disabled", time_in=af.months_on_claim + 1, entry=entry)
    assert parts(one)[1] != parts(later)[1]


def test_a_table_re_sourced_under_its_name_is_a_different_run(
    af: ActuarialFrame,
) -> None:
    """The fingerprint masks content (section 12.6); the run carries it.

    The first declaration is folded before its table is re-sourced: once the
    name holds other rates, a read built over the old ones is refused.
    """
    base = dict(ip_tables("fold_resourced"))
    first = declare(af, base)
    before = fold(af, first)
    heavier = ip_basis.ctr_ultimate().with_columns(pl.col("ctr") * 1.1)
    with pytest.warns(GaspatchioWarning, match="re-registered with different data"):
        base["ultimate"] = Table(
            name="fold_resourced_ctr_ultimate",
            source=heavier,
            dimensions={"age": "age"},
            value="ctr",
        )
    second = declare(af, base)
    assert compile_product(first).fingerprint == compile_product(second).fingerprint
    assert parts(before)[0] != parts(fold(af, second))[0]


def test_the_bases_read_are_every_content_the_fingerprint_masks() -> None:
    """The lowering's copy of the fingerprint's masking tables is those tables."""
    assert state_graph_fold._MASKED_BY_NAME == fingerprint._CONTENT_ATTRIBUTES  # noqa: SLF001
    assert state_graph_fold._MASKED_BY_FAMILY == fingerprint._CONTENT_FAMILIES  # noqa: SLF001
    assert state_graph_fold._SCHEDULE_FORM == fingerprint._SCHEDULE_FORM  # noqa: SLF001
    assert state_graph_fold._SCHEDULE_RESTATES == fingerprint._SCHEDULE_RESTATES  # noqa: SLF001
    attributes = {attribute for _, attribute, _ in assumptions._ARTEFACT_ATTRIBUTES}  # noqa: SLF001
    masked = {key for keys in fingerprint._CONTENT_ATTRIBUTES.values() for key in keys}  # noqa: SLF001
    assert attributes <= masked | {key for _, key in fingerprint._CONTENT_FAMILIES}  # noqa: SLF001


@pytest.mark.parametrize(
    "call",
    [
        Call("lookup", (Col("age"),), (("table", "q"), ("table_fingerprint", "t"))),
        Call("mortality.at", (), (("mortality", "m"), ("table_fingerprint", None))),
        Call("projection_set", (), (("schedule_source_sha", "s"), ("start", "x"))),
        Call("projection_set", (), (("start", "x"), ("frequency", "1M"))),
        Call("curve.spot_rate", (Col("t"),), (("curve", "c"),)),
        Call("rollforward.state", (), (("fingerprint", "f"), ("schedule", "s"))),
        Call("injected", (), (("content", "c"), ("origin", "o"))),
        Call("clip", (Col("t"),), (("bounds", "both"),)),
    ],
)
def test_a_call_s_bases_are_the_attributes_its_fingerprint_masks(call: Call) -> None:
    masked = {
        key
        for key, value in fingerprint.formulas_tree(call).attrs
        if value == fingerprint.FORMULAS_MASK
    }
    held = {key for key, _ in call.attrs}
    assert state_graph_fold._masked(call) & held == masked  # noqa: SLF001


def test_an_unknown_start_is_refused_by_name(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(ValidationError, match="given"):
        fold(af, declare(af, tables), given="retired")


def test_a_frame_with_no_projection_is_refused(tables: dict[str, Table]) -> None:
    projected_af = projected(policies([55]))
    g = declare(projected_af, tables)
    with pytest.raises(ValidationError, match=r"af\.projection\.set"):
        fold(ActuarialFrame(policies([55])), g)


def test_a_projection_that_is_not_a_schedule_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    af._projection = types.SimpleNamespace(frequency="1M")  # noqa: SLF001
    with pytest.raises(ValidationError, match="projection is a SimpleNamespace"):
        fold(af, g)


def test_a_column_the_product_reads_that_the_frame_lacks_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    bare = ActuarialFrame(policies([55]))
    bare = bare.projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="monthly",
    )
    with pytest.raises(ValidationError, match=r"af\.attained_age"):
        fold(bare, g)


def test_seeds_for_a_start_with_no_clock_are_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(ValidationError, match="has no clock") as refused:
        fold(af, declare(af, tables), time_in=af.months_on_claim)
    assert refused.value.context.parameter_name == "time_in"
    message = str(refused.value)
    assert "pass given='disabled' with them" in message
    assert "drop them" not in message


def test_values_at_entry_for_a_start_with_no_clock_are_refused_as_entry(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(ValidationError, match="has no clock") as refused:
        fold(af, declare(af, tables), entry={"age_at_claim": af.age_at_claim})
    assert refused.value.context.parameter_name == "entry"
    assert "pass given='disabled' with them" in str(refused.value)


def test_a_clocked_start_needs_its_seeds(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    with pytest.raises(
        ValidationError, match=r"Missing: time_in=.*entry=\{'age_at_claim'"
    ):
        fold(af, g, given="disabled")
    with pytest.raises(ValidationError, match="'age_at_onset'"):
        fold(
            af,
            g,
            given="disabled",
            time_in=af.months_on_claim,
            entry={"age_at_claim": af.age_at_claim, "age_at_onset": af.age_at_claim},
        )


def test_a_seed_that_is_not_one_whole_number_per_policy_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    entry = {"age_at_claim": af.age_at_claim}
    with pytest.raises(ValidationError, match="one whole number per policy") as refused:
        fold(af, g, given="disabled", time_in=af.months_on_claim * 1.5, entry=entry)
    assert "per policy; it holds a decimal. Build it" in str(refused.value)
    assert "Float64" not in str(refused.value)
    with pytest.raises(ValidationError, match="one whole number per policy") as refused:
        fold(af, g, given="disabled", time_in=af.month, entry=entry)
    assert "per policy; it holds a value per period. Build it" in str(refused.value)
    assert "List(" not in str(refused.value)
    with pytest.raises(ValidationError, match="one value per policy") as refused:
        fold(
            af,
            g,
            given="disabled",
            time_in=af.months_on_claim,
            entry={"age_at_claim": af.attained_age},
        )
    assert "one value per policy; it holds a value per period. Pass" in str(
        refused.value
    )
    assert "List(" not in str(refused.value)
    with pytest.raises(ValidationError, match="time_in= holds a raw polars expression"):
        fold(af, g, given="disabled", time_in=pl.col("months_on_claim"), entry=entry)


def test_a_time_in_that_is_not_a_whole_number_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    entry = {"age_at_claim": af.age_at_claim}
    with pytest.raises(
        ValidationError,
        match=(
            r"time_in=2\.5 is not a whole number of periods; pass the periods each "
            r"life has spent in 'disabled' as a whole number, such as 3, or "
            r"af\.months_on_claim on a monthly projection\."
        ),
    ) as refused:
        fold(af, g, given="disabled", time_in=2.5, entry=entry)
    assert refused.value.context.parameter_name == "time_in"
    with pytest.raises(ValidationError, match="yes/no flag"):
        fold(af, g, given="disabled", time_in=True, entry=entry)


@pytest.mark.parametrize(
    ("schedule", "years"),
    [
        (
            types.SimpleNamespace(frequency="1M", step_years=None, steps_per_year=None),
            1 / 12,
        ),
        (
            types.SimpleNamespace(frequency="3M", step_years=None, steps_per_year=None),
            0.25,
        ),
        (
            types.SimpleNamespace(frequency="1Y", step_years=None, steps_per_year=None),
            1.0,
        ),
        (
            types.SimpleNamespace(frequency=None, step_years=0.5, steps_per_year=None),
            0.5,
        ),
        (
            types.SimpleNamespace(frequency=None, step_years=None, steps_per_year=52),
            1 / 52,
        ),
    ],
)
def test_an_intensity_converts_on_the_period_the_schedule_states(
    schedule: object, years: float
) -> None:
    g = StateGraph("force", states=["active", "dead"])
    assert _fold._period_years(g, schedule) == pytest.approx(years)  # noqa: SLF001


def test_an_intensity_on_a_period_with_no_length_in_years_is_refused() -> None:
    """The move names the conversion, so a probability is never a force retyped."""
    g = StateGraph("force", states=["active", "dead"])
    weekly = types.SimpleNamespace(frequency="1W", step_years=None, steps_per_year=None)
    with pytest.raises(ValidationError, match="'weekly'") as refused:
        _fold._period_years(g, weekly)  # noqa: SLF001
    message = str(refused.value)
    assert "1 - exp(-μh)" in message
    assert "declare the exits as per-period probabilities" not in message


def _intensity_product(clocked: bool = False, edges: int = 2) -> StateGraph:  # noqa: FBT001, FBT002
    g = StateGraph("force", states=["active", "sick", "dead"])
    if clocked:
        g.clock("sick")
    g.intensity("active", "sick", 0.1)
    if edges > 1:
        g.intensity("sick", "dead", 0.2)
    g.pays(1.0, on=("active", "sick"), name="s")
    return g


def _on_axis(frequency: str) -> ActuarialFrame:
    return ActuarialFrame(pl.DataFrame({"policy_id": [1]})).projection.set(
        start_date=datetime.date(2026, 1, 1), n_periods=4, frequency=frequency
    )


@pytest.mark.parametrize("frequency", ["weekly", "daily"])
@pytest.mark.parametrize(
    "door",
    ["occupancy", "occupancy_clocked", "cashflow", "held", "reserve"],
)
def test_an_annual_force_on_an_axis_with_no_length_names_the_move_and_the_state(
    frequency: str, door: str
) -> None:
    """Section 17.1 has the refusal say the move and the state the model declared."""
    g = _intensity_product(clocked=door == "occupancy_clocked")
    af = _on_axis(frequency)
    read = {
        "occupancy": lambda: g.occupancy(af, state="sick"),
        "occupancy_clocked": lambda: g.occupancy(af, state="sick"),
        "cashflow": lambda: g.cashflow(af, "s"),
        "held": lambda: g.held_reserve(
            af, state="active", given="active", discount=0.04, payments=["s"]
        ),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04, payments=["s"]),
    }[door]
    with pytest.raises(
        ValidationError,
        match=(
            rf"the annual intensity on the edge 'active' -> 'sick', out of 'active'"
            rf".* '{frequency}' periods"
        ),
    ) as refused:
        read()
    if door not in {"held", "reserve"}:
        assert "1 - exp(-μh)" in str(refused.value)


def test_an_annual_force_on_one_edge_names_that_edge() -> None:
    g = _intensity_product(edges=1)
    with pytest.raises(
        ValidationError, match=r"the edge 'active' -> 'sick', out of 'active'"
    ) as refused:
        g.occupancy(_on_axis("weekly"), state="sick")
    assert "other intensit" not in str(refused.value)


@pytest.mark.parametrize("door", ["cashflow", "reserve"])
def test_an_annual_force_on_one_edge_names_it_on_a_door_past_occupancy(
    door: str,
) -> None:
    g = _intensity_product(edges=1)
    af = _on_axis("weekly")
    read = {
        "cashflow": lambda: g.cashflow(af, "s"),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04, payments=["s"]),
    }[door]
    with pytest.raises(
        ValidationError, match=r"the edge 'active' -> 'sick', out of 'active'"
    ) as refused:
        read()
    assert "other intensit" not in str(refused.value)


@pytest.mark.parametrize("door", ["held", "reserve"])
def test_a_discounted_force_on_a_weekly_axis_is_not_offered_a_probability(
    door: str,
) -> None:
    """A probability's period has no length in years either: the discount refuses it."""
    g = _intensity_product()
    af = _on_axis("weekly")
    read = {
        "held": lambda: g.held_reserve(
            af, state="active", given="active", discount=0.04, payments=["s"]
        ),
        "reserve": lambda: g.reserve(af, given="active", discount=0.04, payments=["s"]),
    }[door]
    with pytest.raises(ValidationError, match=r"Schedule\.fixed_step") as refused:
        read()
    assert "g.probability" not in str(refused.value), str(refused.value)


def test_an_undiscounted_force_on_a_weekly_axis_is_still_offered_a_probability() -> (
    None
):
    g = _intensity_product()
    with pytest.raises(ValidationError, match=r"g\.probability\(\)"):
        g.occupancy(_on_axis("weekly"), state="sick")


def test_following_the_move_values_the_discounted_force() -> None:
    """Project on a fixed monthly step: the move the refusal still names, by hand."""
    h = 1.0 / 12.0
    hand = sum(
        math.exp(-0.1 * t * h) * (1.0 - math.exp(-0.1 * h)) * 1.04 ** (-(t + 1) * h)
        for t in range(4)
    )
    g = _intensity_product()
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1]})).projection.set(
        n_periods=4, steps_per_year=12
    )
    af.v = g.reserve(af, given="active", discount=0.04, payments=["s"])
    assert af.collect()["v"].to_list() == pytest.approx([hand])
    monthly = _on_axis("monthly")
    monthly.v = g.reserve(monthly, given="active", discount=0.04, payments=["s"])
    assert monthly.collect()["v"].to_list() == pytest.approx([hand])


def test_a_product_with_no_force_on_a_weekly_axis_still_gets_the_discount_refusal() -> (
    None
):
    g = StateGraph("noforce", states=["active", "dead"])
    g.probability("active", "dead", 0.01)
    g.pays(1.0, on=("active", "dead"), name="s")
    with pytest.raises(ValidationError, match="discounts on the length") as refused:
        g.reserve(_on_axis("weekly"), given="active", discount=0.04, payments=["s"])
    assert "annual intensit" not in str(refused.value)


def test_several_annual_forces_name_the_first_and_say_there_are_others() -> None:
    g = _intensity_product(edges=2)
    with pytest.raises(ValidationError, match=r"and 1 other intensity") as refused:
        g.occupancy(_on_axis("weekly"), state="sick")
    assert "'sick' -> 'dead'" not in str(refused.value)


def test_the_clock_counts_periods_and_converts_to_months_as_documented() -> None:
    """A 6-month waiting period, then recovery at 30% a year, on a quarterly axis.

    The clock counts quarters here, so the waiting period reads it in months
    as ``g.clock`` says to, ``on_claim * 3``. By hand: no recovery in the
    first two quarters on claim, then ``1 - 0.7 ** 0.25`` a quarter, so after
    24 months on claim ``0.7 ** 1.5`` are still on claim, as a monthly
    projection gives.
    """
    doc = StateGraph.clock.__doc__ or ""
    assert "``on_claim >= 2``" in doc
    assert "``on_claim * 3``" in doc
    book = pl.DataFrame(
        {
            "policy_id": [1],
            "issue_age": [40],
            "term_months": [60],
            "waiting_period_months": [6],
        }
    )
    af = ActuarialFrame(book).projection.set(
        valuation_date=VALUATION,
        until="term_months",
        until_value="term_months",
        frequency="quarterly",
    )
    recovery = 1 - 0.7**0.25
    g = StateGraph("waiting", states=["disabled", "recovered"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    waited = on_claim * 3 >= af.waiting_period_months
    g.probability("disabled", "recovered", when(waited).then(recovery).otherwise(0.0))
    got = lives(fold(af, g, given="disabled", time_in=0), "disabled")[1]
    hand = [1.0, 1.0, 1.0] + [(1 - recovery) ** n for n in range(1, 19)]
    assert gap(got, hand) <= 1e-12
    assert got[8] == pytest.approx(0.7**1.5, rel=1e-12)


def disability(ultimate_after: int | None) -> StateGraph:
    """Declare disability by annual forces: two exits from each state."""
    g = StateGraph("disability", states=list(DISABILITY_STATES))
    g.clock("disabled", ultimate_after=ultimate_after)
    on_claim = g.time_in("disabled").clip(0, RECOVERY_LEVELS_AFTER)
    g.intensity("active", "disabled", 0.06)
    g.intensity("active", "dead", 0.012)
    g.intensity("disabled", "active", 0.5 + 0.02 * on_claim)
    g.intensity("disabled", "dead", 0.03)
    return g


def disability_ref(age: int, ultimate_after: int | None, years: float) -> RefModel:
    """Build the referee for one policy of ``disability``, on periods of ``years``.

    A life leaves a state within a period with probability ``1 - exp(-h H)``,
    ``H`` the total force out of it and ``h`` the period in years, and each
    exit at force ``λ`` takes ``λ / H`` of those lives.
    """

    def forces(src: str, d: int | None) -> dict[str, float]:
        if src == "active":
            return {"disabled": 0.06, "dead": 0.012}
        recovery = 0.5 + 0.02 * min(d or 0, RECOVERY_LEVELS_AFTER)
        return {"active": recovery, "dead": 0.03}

    def prob(edge: tuple[str, str], _t: int, d: int | None, _et: int | None) -> float:
        src, dst = edge
        out = forces(src, d)
        total = sum(out.values())
        return (1 - math.exp(-years * total)) * out[dst] / total

    return RefModel(
        states=DISABILITY_STATES,
        clocks={"disabled": ultimate_after},
        edges=DISABILITY_MOVES,
        prob=prob,
        horizon=round((ip_basis.EXPIRY_AGE - age) / years),
        v=lambda _t: 1.0,
    )


@pytest.mark.parametrize("ultimate_after", [None, RECOVERY_LEVELS_AFTER])
@pytest.mark.parametrize(
    ("frequency", "years"), [("monthly", 1 / 12), ("quarterly", 0.25)]
)
def test_competing_forces_share_the_lives_leaving_a_state_in_proportion(
    frequency: str, years: float, ultimate_after: int | None
) -> None:
    """Each exit takes its force's share of the lives leaving the state.

    The period's length in years is read off the projection's own schedule.
    """
    ages = [55, 60]
    af = projected(policies(ages), frequency=frequency)
    folded = fold(af, disability(ultimate_after))
    for state in DISABILITY_STATES:
        got = lives(folded, state)
        for pid, age in enumerate(ages, start=1):
            ref = solve(disability_ref(age, ultimate_after, years), "active")
            assert gap(got[pid], ref.occupancy[state]) <= 1e-12, (pid, state)


def test_a_rate_out_of_an_unclocked_state_may_read_the_period_before() -> None:
    """Each period's rate is the last period's q; the first period's is 0.0005.

    Two policies, of 120 and 60 months, each run off over its own periods.
    """
    ages = [55, 60]
    af = projected(policies(ages))
    af.q = 0.001 + af.month * 0.0001
    g = StateGraph("lagged", states=["active", "dead"])
    g.probability("active", "dead", af.q.projection.previous_period(fill_value=0.0005))
    folded = fold(af, g)
    active, dead = lives(folded, "active"), lives(folded, "dead")
    for pid, age in enumerate(ages, start=1):
        periods = (ip_basis.EXPIRY_AGE - age) * 12
        rates = [0.0005] + [0.001 + (t - 1) * 0.0001 for t in range(1, periods)]
        alive, died = [1.0], [0.0]
        for rate in rates:
            died.append(died[-1] + alive[-1] * rate)
            alive.append(alive[-1] * (1 - rate))
        assert gap(active[pid], alive) <= 1e-12, pid
        assert gap(dead[pid], died) <= 1e-12, pid


def test_the_product_is_read_once_and_later_lines_do_not_reach_the_plan(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    folded = fold(af, g)
    before = lives(folded, "disabled")
    g.probability("active", "off_claim", 0.5)
    assert lives(folded, "disabled") == before


@pytest.mark.parametrize("kind", ["probability", "intensity"])
def test_the_order_of_the_declaring_lines_moves_neither_the_name_nor_the_bits(
    kind: str,
) -> None:
    """One product declared in two line orders is one run, to the last bit.

    The fingerprint leaves out the order of the lines, and so does the fold:
    it takes the exits out of a state, and sums the forces into a state's
    total, in one order whatever order they were declared in.
    """
    af = projected(policies([30, 45, 55]))
    af.qx = 0.0004 * 1.09 ** (af.attained_age - 30)
    af.ix = 0.0011 * 1.05 ** (af.attained_age - 30)
    moves = {
        ("active", "dead"): lambda _g: af.qx,
        ("active", "lapsed"): lambda _g: 0.0071,
        ("active", "disabled"): lambda _g: af.ix,
        ("disabled", "active"): lambda g: 0.06 + 0.001 * g.time_in("disabled"),
        ("disabled", "dead"): lambda _g: af.qx * 1.7,
    }

    def declared(order: list[tuple[str, str]]) -> StateGraph:
        g = StateGraph("ip", states=["active", "disabled", "lapsed", "dead"])
        g.clock("disabled")
        for src, dst in order:
            getattr(g, kind)(src, dst, moves[src, dst](g))
        return g

    forward, reversed_ = declared(list(moves)), declared(list(reversed(moves)))
    assert forward.fingerprint() == reversed_.fingerprint()
    one, other = fold(af, forward), fold(af, reversed_)
    assert one.column == other.column
    for state in forward.states:
        assert lives(one, state) == lives(other, state), state


# Mortality by attained age over two years from 60: the third year is never reached.
STALE_Q = {60: 0.01, 61: 0.10, 62: 0.30}


def reprojected(*, quarterly_ages: bool) -> ActuarialFrame:
    """Two years from age 60, projected monthly, then projected again quarterly.

    Attained age is built on the monthly projection, so it holds 25 values
    beside the quarterly projection's 9 boundaries -- unless it is built
    again after the second ``projection.set``.
    """
    book = pl.DataFrame(
        {"policy_id": [1], "issue_age": [60], "term_months": [24], "on_claim": [0]}
    )

    def project(af: ActuarialFrame, frequency: str) -> ActuarialFrame:
        return af.projection.set(
            valuation_date=VALUATION,
            until="term_months",
            until_value="term_months",
            frequency=frequency,
        )

    af = project(ActuarialFrame(book), "monthly")
    af.attained_age = af.issue_age + af.month // 12
    af = project(af, "quarterly")
    if quarterly_ages:
        af.attained_age = af.issue_age + af.month // 12
    return af


def stale_q_product(af: ActuarialFrame, where: str) -> tuple[StateGraph, dict]:
    """Declare a death rate read by attained age where ``where`` says it is read."""
    q = Table(
        name="fold_stale_q",
        source=pl.DataFrame({"age": list(STALE_Q), "q": list(STALE_Q.values())}),
        dimensions={"age": "age"},
        value="q",
    )
    g = StateGraph("stale", states=["active", "disabled", "dead"])
    g.clock("disabled")
    on_claim = g.time_in("disabled")
    if where == "entry":
        at_claim = g.at_entry("disabled", af.attained_age, name="age_at_claim")
        g.probability("disabled", "dead", q.lookup(age=at_claim) + 0.0 * on_claim)
    else:
        g.probability(
            "disabled", "dead", q.lookup(age=af.attained_age) + 0.0 * on_claim
        )
    if where == "unclocked":
        g.probability("active", "dead", q.lookup(age=af.attained_age))
        return g, {}
    g.probability("active", "dead", 0.0)
    if where == "lane":
        return g, {"given": "disabled", "time_in": af.on_claim}
    g.probability("active", "disabled", 1.0)
    return g, {}


@pytest.mark.parametrize("where", ["unclocked", "grid", "lane", "entry"])
def test_a_per_period_column_built_for_another_projection_is_refused(
    where: str,
) -> None:
    """The frame refuses two lists of different lengths side by side; so does the fold.

    Built again after the second projection, the column folds to the hand
    answer: one life aged 60 + (3t)//12 in quarter t, so q is 0.01 for four
    quarters, then 0.10.
    """
    af = reprojected(quarterly_ages=False)
    g, valuation = stale_q_product(af, where)
    plan = fold(af, g, **valuation).plan
    with pytest.raises(pl.exceptions.ShapeError) as caught:
        plan.collect()
    message = str(caught.value)
    assert message.startswith("StateGraph 'stale': af.attained_age holds 25 values"), (
        message
    )
    assert "9 boundaries" in message, message
    assert "after af.projection.set(...)" in message, message
    assert "__" not in message, message
    if where == "entry":
        return
    rebuilt = reprojected(quarterly_ages=True)
    g, valuation = stale_q_product(rebuilt, where)
    state = "active" if where == "unclocked" else "disabled"
    got = lives(fold(rebuilt, g, **valuation), state)[1]
    alive = [1.0] if where != "grid" else [0.0, 1.0]
    for t in range(len(alive) - 1, 8):
        alive.append(alive[-1] * (1 - STALE_Q[60 + 3 * t // 12]))
    assert gap(got, alive) <= 1e-12


def claims(af: ActuarialFrame) -> dict[str, object]:
    """Value the frame's policies as claims open at valuation."""
    return {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {"age_at_claim": af.age_at_claim},
    }


def test_prepare_lays_out_the_valuation_the_fold_folds(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The seeds ride as a call carries them: time_in, then each value at entry."""
    g = declare(af, tables)
    prepared = prepare(af, g, **claims(af))
    assert isinstance(prepared, Prepared)
    assert prepared.spec == fold(af, g, **claims(af)).spec
    assert prepared.operands == (Col("months_on_claim"), Col("age_at_claim"))
    assert prepare(af, g).operands == ()


def test_the_product_is_filed_under_the_three_attributes_a_call_carries(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    fingerprint, schedule, bases = prepare(af, g).run
    product = artefacts.state_graph_for(fingerprint, schedule, bases)
    assert isinstance(product, StateGraphProduct)
    assert fingerprint == product.fingerprint == compile_product(g).fingerprint
    assert schedule == af._projection.source_sha()  # noqa: SLF001
    assert artefacts.schedule_for(schedule).source_sha() == schedule
    assert bases == product.bases == bases_of(product.trees)
    assert bases.startswith("sha256:")
    assert product.payload == compile_product(g).product


def test_a_valuation_s_struct_is_named_from_its_call_alone(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The run's three attributes and the valuation's members lay out the same fold."""
    g = declare(af, tables)
    prepared = prepare(af, g, **claims(af))
    fingerprint, schedule, bases = prepared.run
    product = artefacts.state_graph_for(fingerprint, schedule, bases)
    time_in, *entries = prepared.operands
    names = [
        name for name, (state, _) in product.entries.items() if state == "disabled"
    ]
    seeds = dict(zip(names, entries, strict=True))
    assert prepared.spec.column == state_graph_column(
        product, schedule, given="disabled", time_in=time_in, seed_entries=seeds
    )
    rebuilt = fold_spec(
        product,
        artefacts.schedule_for(schedule),
        given="disabled",
        time_in=time_in,
        seed_entries=seeds,
    )
    assert rebuilt == prepared.spec
    lives = fold_column(prepared.spec.column, "occ_0")
    assert valuation_of(lives) == prepared.spec.column


def test_only_a_column_a_fold_writes_names_its_valuation() -> None:
    """A field of the kernel's answer, under a valuation's name; nothing else."""
    valuation = "__state_graph_0123456789abcdef_01234567"
    for field in ("occ_0", "occ_12", "cf_3", "held_1_0", "v0_2"):
        assert valuation_of(f"{valuation}_{field}") == valuation, field
        assert is_state_graph_column(f"{valuation}_{field}"), field
    for name in (
        valuation,
        f"{valuation}_seed_0",
        f"{valuation}_seed_months",
        f"{valuation}_occ",
        f"{valuation}_held_1",
        f"{valuation}_occ_1_right",
        "__state_graph_periods",
        "__state_graph_grid_1_months",
        "__state_graph_0123456789ABCDEF_01234567_occ_0",
        "__rollforward_0123456789abcdef",
    ):
        assert valuation_of(name) is None, name
        assert not is_state_graph_column(name), name


def test_a_fold_filed_under_its_struct_is_found_by_it(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    prepared = prepare(af, declare(af, tables))
    column = artefacts.register_state_graph_fold(prepared.spec, prepared.run)
    assert column == prepared.spec.column
    assert artefacts.state_graph_fold_for(column) == prepared.spec
    assert artefacts.state_graph_named_by(column) == prepared.run
    lives = fold_column(column, "occ_1")
    assert artefacts.state_graph_fold_for(lives) == prepared.spec
    assert artefacts.state_graph_named_by(lives) == prepared.run
    assert artefacts.has_state_graph_folds()
    assert artefacts.state_graph_named_by("__state_graph_notes") is None
    with pytest.raises(KeyError, match="never laid out in this process"):
        artefacts.state_graph_fold_for("__state_graph_ffffffffffffffff_ffffffff")


def test_a_product_this_process_never_valued_is_refused_with_the_move() -> None:
    with pytest.raises(KeyError, match=r"never valued in this process.*g\.occupancy"):
        artefacts.state_graph_for(
            "sha256:" + "0" * 64, "sha256:" + "1" * 64, "sha256:" + "2" * 64
        )


def test_the_values_at_entry_ride_in_the_payload_s_order(af: ActuarialFrame) -> None:
    """A product declared with its entries reversed seeds in the first one's order."""

    def declared(order: list[str]) -> StateGraph:
        g = StateGraph("two_entries", states=["active", "disabled", "dead"])
        g.clock("disabled")
        values = {
            "age_at_claim": af.attained_age,
            "benefit_at_claim": af.monthly_benefit,
        }
        fixed = {
            name: g.at_entry("disabled", values[name], name=name) for name in order
        }
        g.probability("active", "disabled", 0.01)
        g.probability(
            "disabled",
            "dead",
            0.001 * fixed["age_at_claim"]
            + 0.0 * fixed["benefit_at_claim"]
            + 0.0 * g.time_in("disabled"),
        )
        return g

    seeds = {
        "given": "disabled",
        "time_in": af.months_on_claim,
        "entry": {
            "age_at_claim": af.age_at_claim,
            "benefit_at_claim": af.monthly_benefit,
        },
    }
    first = prepare(af, declared(["age_at_claim", "benefit_at_claim"]), **seeds)
    second = prepare(af, declared(["benefit_at_claim", "age_at_claim"]), **seeds)
    assert first.run == second.run
    assert first.operands == second.operands
    assert first.operands == (
        Col("months_on_claim"),
        Col("age_at_claim"),
        Col("monthly_benefit"),
    )
    assert first.spec.column == second.spec.column
    product = artefacts.state_graph_for(*first.run)
    assert product_reads(product) == (
        "attained_age",
        "monthly_benefit",
        "num_proj_months",
    )
    assert valuation_reads(first.spec) == (
        "months_on_claim",
        "age_at_claim",
        "monthly_benefit",
    )


def test_the_frequency_words_are_the_ones_projection_set_takes() -> None:
    words = state_graph_fold._FREQUENCY_WORDS  # noqa: SLF001
    assert {word: code for code, word in words.items()} == (
        projection_frame._ENGLISH_TO_SCHED_FREQ  # noqa: SLF001
    )
    assert state_graph_fold.frequency_word("3M") == "quarterly"


def test_the_claims_product_reads_each_column_once_then_the_horizon(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    prepared = prepare(af, declare(af, tables), **claims(af))
    product = artefacts.state_graph_for(*prepared.run)
    assert product_reads(product) == ("attained_age", "num_proj_months")
    assert valuation_reads(prepared.spec) == ("months_on_claim", "age_at_claim")


def test_two_products_reading_two_curves_in_swapped_places_are_two_runs() -> None:
    """Dead on 3% and lapse on 10%, then the other way round, in one process.

    One fingerprint and one set of curves: only where each curve is read
    tells the two apart, and each is valued on its own rates.
    """
    af = projected(policies([40, 50]))
    af.tt = af.month / 12.0 + 1.0
    low = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[0.03, 0.03])
    high = Curve.from_zero_rates(tenors=[1.0, 50.0], rates=[0.10, 0.10])

    def declared(dead: Curve, lapse: Curve) -> StateGraph:
        g = StateGraph("swap", states=["active", "lapsed", "dead"])
        g.probability("active", "dead", dead.spot_rate(af.tt))
        g.probability("active", "lapsed", lapse.spot_rate(af.tt))
        return g

    def dead_at_1(folded: Folded) -> float:
        out = folded.plan.select(pl.col(folded.occupancy("dead"))).collect()
        return out.to_series()[0][1]

    first, second = declared(low, high), declared(high, low)
    assert compile_product(first).fingerprint == compile_product(second).fingerprint
    a, b = fold(af, first), fold(af, second)
    assert prepare(af, first).run != prepare(af, second).run
    assert a.column != b.column
    assert dead_at_1(a) == pytest.approx(0.03, abs=1e-12)
    assert dead_at_1(b) == pytest.approx(0.10, abs=1e-12)


def test_a_different_product_under_a_filed_run_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    prepared = prepare(af, declare(af, tables), **claims(af))
    product = artefacts.state_graph_for(*prepared.run)
    schedule = artefacts.schedule_for(prepared.run[1])
    assert artefacts.register_state_graph(product, schedule) == prepared.run
    altered = dataclasses.replace(product, trees=(Lit(0.5), *product.trees[1:]))
    with pytest.raises(
        artefacts.StateGraphConflictError,
        match=(
            r"internal invariant violation: StateGraph 'ip' was filed twice under "
            r"one run .* with trees that differ"
        ),
    ) as refused:
        artefacts.register_state_graph(altered, schedule)
    assert "different places" not in str(refused.value)
    assert artefacts.state_graph_for(*prepared.run) is product


def test_a_different_valuation_under_a_filed_struct_is_refused(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    prepared = prepare(af, declare(af, tables), **claims(af))
    column = artefacts.register_state_graph_fold(prepared.spec, prepared.run)
    assert artefacts.register_state_graph_fold(prepared.spec, prepared.run) == column
    altered = dataclasses.replace(prepared.spec, time_in=Lit(3))
    with pytest.raises(artefacts.StateGraphConflictError, match="valued twice"):
        artefacts.register_state_graph_fold(altered, prepared.run)
    assert artefacts.state_graph_fold_for(column) == prepared.spec


def test_a_negative_time_in_is_refused_where_it_is_written(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(ValidationError, match=r"time_in=-3 is negative") as refused:
        prepare(
            af,
            declare(af, tables),
            given="disabled",
            time_in=-3,
            entry={"age_at_claim": af.age_at_claim},
        )
    assert refused.value.context.parameter_name == "time_in"


def test_a_numpy_flag_passed_as_time_in_is_refused_as_the_flag_it_is(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    with pytest.raises(ValidationError, match="time_in= is True, a yes/no flag"):
        prepare(
            af,
            declare(af, tables),
            given="disabled",
            time_in=np.True_,
            entry={"age_at_claim": af.age_at_claim},
        )


@pytest.mark.parametrize(
    ("months", "ages", "said"),
    [
        (
            [3, None],
            [54, 57],
            r"time_in=af\.months_on_claim is missing for one or more policies",
        ),
        ([3, -2], [54, 57], r"time_in=af\.months_on_claim is -2 for one or more"),
        (
            [3, 30],
            [54, None],
            (
                r"entry= 'age_at_claim' \(af\.age_at_claim\) is missing for one or "
                r"more policies\. It is the value fixed when each life entered "
                r"'disabled', and a rate or a pattern reads it\."
            ),
        ),
    ],
    ids=["missing-months", "negative-months", "missing-age-at-claim"],
)
def test_a_seed_no_life_can_start_from_is_refused_by_its_argument(
    tables: dict[str, Table],
    months: list[int | None],
    ages: list[int | None],
    said: str,
) -> None:
    """Checked before the slice is folded, so the kernel's own words never arrive."""
    af = projected(policies([55, 60], months_on_claim=months, age_at_claim=ages))
    plan = fold(af, declare(af, tables), **claims(af)).plan
    with pytest.raises(pl.exceptions.ComputeError, match=said) as refused:
        plan.collect()
    assert "__" not in str(refused.value)


def test_a_negative_time_in_a_lookup_reads_is_refused_by_the_seed_not_the_lookup() -> (
    None
):
    """A table on the months on claim, 0 to 200: a count of -2 is no row of it.

    The rate reads the clock through the lookup, so the slice would miss the
    table at -2 when it was folded, and the refusal would be the lookup's,
    with the -2 inside a sample of the keys it missed. The seed is checked
    before the slice is folded, so it is refused as time_in= passed it. The
    table holds every count the other claim reaches, so the -2 is the only
    miss.
    """
    af = projected(policies([55, 60], months_on_claim=[3, -2]))
    by_month = Table(
        name="fold_seed_by_month",
        source=pl.DataFrame({"m": list(range(201)), "q": [0.02] * 201}),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("open", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability("disabled", "dead", by_month.lookup(m=g.time_in("disabled")))
    plan = fold(af, g, given="disabled", time_in=af.months_on_claim).plan
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        plan.collect()
    message = str(refused.value)
    assert message.startswith(
        "StateGraph 'open': time_in=af.months_on_claim is -2 for one or more policies"
    ), message
    assert "Lookup" not in message, message
    assert "Keys it missed" not in message, message
    assert "__" not in message, message


def test_a_time_in_too_large_to_count_on_from_is_refused_not_wrapped(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """2**63 - 1 periods on claim would wrap: a select rate read as an ultimate one."""
    big = 2**63 - 1
    plan = fold(
        af,
        declare(af, tables),
        given="disabled",
        time_in=big,
        entry={"age_at_claim": af.age_at_claim},
    ).plan
    with pytest.raises(
        pl.exceptions.ComputeError,
        match=rf"time_in={big} is {big} for one or more policies, too large to count",
    ):
        plan.collect()


def test_a_column_only_a_seed_reads_is_refused_as_the_seed_s(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    bare = projected(policies([55, 60]))
    with pytest.raises(
        ValidationError,
        match=r"time_in= reads af\.months_on_claim, which this frame does not have",
    ) as refused:
        prepare(bare, declare(bare, tables), **claims(af))
    assert "Add af.months_on_claim to the frame first" in str(refused.value)
    assert refused.value.context.parameter_name == "time_in"


def test_a_state_passed_by_keyword_is_refused_in_the_keyword_s_words(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    g = declare(af, tables)
    with pytest.raises(
        ValidationError,
        match=r"given='disabld' names no state of StateGraph 'ip' — did you mean "
        r"given='disabled'\?",
    ):
        prepare(af, g, given="disabld")
    with pytest.raises(ValidationError, match=r"state='diabled' names no state"):
        g._require_state("diabled", parameter="state", argument=True)  # noqa: SLF001


def test_seeds_on_a_product_with_no_clock_ask_for_one(af: ActuarialFrame) -> None:
    g = StateGraph("plain", states=["active", "dead"])
    g.probability("active", "dead", 0.01)
    with pytest.raises(ValidationError, match=r"keeps no clock.*g\.clock"):
        prepare(af, g, time_in=3)


@pytest.mark.parametrize(
    ("seed", "held"),
    [
        ("waiting", "a duration"),
        ("code", "text"),
        ("claimed", "a date"),
        ("claimed_at", "a date and time"),
    ],
    ids=["a duration", "text", "a date", "a date and time"],
)
def test_a_seed_of_another_kind_than_its_value_at_entry_is_refused_as_entry(
    tables: dict[str, Table], seed: str, held: str
) -> None:
    """The age at claim is declared a whole number; the seed passed for it is not.

    On the seed lane every rate reading the age at claim reads the seed in its
    place, so a seed of another kind reached the rate alone: refused by the
    table's key, or missing it when the plan ran, in the rate's words -- the
    wrong line. It is refused by entry= as passed, before the plan is built,
    with a move that passes the declared value and converts nothing.
    """
    af = projected(
        policies(
            [55, 60],
            months_on_claim=[3, 30],
            waiting=[datetime.timedelta(days=90), datetime.timedelta(days=900)],
            code=["54", "57"],
            claimed=[datetime.date(2025, 10, 1), datetime.date(2023, 7, 1)],
            claimed_at=[
                datetime.datetime(2025, 10, 1, 9, 30, tzinfo=datetime.UTC),
                datetime.datetime(2023, 7, 1, 17, 0, tzinfo=datetime.UTC),
            ],
        )
    )
    with pytest.raises(ValidationError) as refused:
        prepare(
            af,
            declare(af, tables),
            given="disabled",
            time_in=af.months_on_claim,
            entry={"age_at_claim": af[seed]},
        )
    message = str(refused.value)
    assert message.startswith(
        f"StateGraph 'ip': entry= 'age_at_claim' (af.{seed}) holds {held}, and the "
        "value at entry 'age_at_claim' it seeds, declared with "
        "g.at_entry('disabled', ..., name='age_at_claim'), is a whole number."
    ), message
    assert "Pass entry= 'age_at_claim' the value the declaration computes" in message
    assert "the rate on" not in message, message
    assert "over that" not in message, message
    assert "__" not in message, message
    assert refused.value.context.parameter_name == "entry"


def test_a_seed_passed_as_an_expression_is_named_by_what_it_reads() -> None:
    """time_in= was passed a formula, not a column: the refusal names its column."""
    af = projected(policies([55, 60], months_on_claim=[3, -2], age_at_claim=[54, 57]))
    by_month = Table(
        name="fold_seed_expression_by_month",
        source=pl.DataFrame({"m": list(range(201)), "q": [0.02] * 201}),
        dimensions={"m": "m"},
        value="q",
    )
    g = StateGraph("open", states=["disabled", "dead"])
    g.clock("disabled")
    g.probability("disabled", "dead", by_month.lookup(m=g.time_in("disabled")))
    plan = fold(af, g, given="disabled", time_in=af.months_on_claim + 0).plan
    with pytest.raises(pl.exceptions.ComputeError) as refused:
        plan.collect()
    message = str(refused.value)
    assert message.startswith(
        "StateGraph 'open': time_in= (an expression reading af.months_on_claim) "
        "is -2 for one or more policies"
    ), message
    assert "(the expression)" not in message, message


def test_a_seed_of_another_kind_passed_as_an_expression_is_bracketed_once(
    tables: dict[str, Table],
) -> None:
    af = projected(policies([55, 60], months_on_claim=[3, 30], code=["54", "57"]))
    with pytest.raises(ValidationError) as refused:
        prepare(
            af,
            declare(af, tables),
            given="disabled",
            time_in=af.months_on_claim,
            entry={
                "age_at_claim": when(af.months_on_claim > 0)
                .then(af.code)
                .otherwise(af.code)
            },
        )
    message = str(refused.value)
    assert message.startswith(
        "StateGraph 'ip': entry= 'age_at_claim' (an expression reading "
        "af.months_on_claim, af.code) holds text"
    ), message
    assert "((" not in message, message


def test_a_frame_widened_onto_scenarios_is_valued_on_the_projection_it_was_laid_on(
    af: ActuarialFrame, tables: dict[str, Table]
) -> None:
    """The frame with_scenarios builds keeps the projection's schedule.

    So the run a read after the widening names is the run the projected frame
    names: one product, one schedule, the same bases.
    """
    g = declare(af, tables)
    widened = with_scenarios(af, ["BASE", "UP"])

    assert widened._projection is af._projection  # noqa: SLF001 -- the fact under test
    assert (
        prepare(widened, g, **claims(widened)).run == prepare(af, g, **claims(af)).run
    )


# --- a rate out of a state with no clock is read where lives are --------------


def _occupancy(af: ActuarialFrame, g: StateGraph, state: str) -> list[float]:
    folded = fold(af, g)
    (lives,) = (
        folded.plan.select(pl.col(folded.occupancy(state)))
        .collect()
        .to_series()
        .to_list()
    )
    return lives


def _stops_at(last_age: int, name: str) -> Table:
    ages = list(range(18, last_age + 1))
    return Table(
        name=name,
        source=pl.DataFrame({"age": ages, "q": [0.02] * len(ages)}),
        dimensions={"age": "age"},
        value="q",
    )


def _expiring(table: Table, *, clocked: bool) -> tuple[ActuarialFrame, StateGraph]:
    af = projected(policies([64]))  # issued at 64, expiring at 65
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    if clocked:
        g.clock("disabled")
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", table.lookup(age=af.attained_age))
    return af, g


def test_a_table_to_the_last_exposed_age_values_the_unclocked_product() -> None:
    """Age 65 is the last boundary, which no period reads; the table stops at 64."""
    af, g = _expiring(_stops_at(64, "fold_to_64"), clocked=False)
    active, disabled, hand = 1.0, 0.0, [0.0]
    for _ in range(12):
        active, disabled = active * 0.949, disabled * 0.98 + active * 0.05
        hand.append(disabled)

    lives = _occupancy(af, g, "disabled")

    assert gap(lives, hand) <= TOL
    clocked_af, clocked_g = _expiring(_stops_at(64, "fold_to_64_c"), clocked=True)
    assert gap(lives, _occupancy(clocked_af, clocked_g, "disabled")) <= TOL


def test_an_unclocked_rate_is_read_from_the_period_its_state_is_first_reached() -> None:
    """'ill' is reached from period 1, and the table holds no key for month 0."""
    af = projected(policies([55]))
    af.k = when(af.month == 0).then(99).otherwise(1)
    keyed = Table(
        name="fold_keyed_from_one",
        source=pl.DataFrame({"k": [1], "q": [0.05]}),
        dimensions={"k": "k"},
        value="q",
    )
    g = StateGraph("later", states=["active", "ill", "dead"])
    g.probability("active", "ill", 0.1)
    g.probability("active", "dead", 0.01)
    g.probability("ill", "dead", keyed.lookup(k=af.k))

    lives = _occupancy(af, g, "ill")

    assert gap(lives[:4], [0.0, 0.1, 0.184, 0.25401]) <= TOL


def test_a_table_to_the_last_age_reached_by_the_only_state_values_it() -> None:
    af = projected(policies([64]))
    g = StateGraph("expiry", states=["active", "dead"])
    g.probability(
        "active", "dead", _stops_at(64, "fold_expiry").lookup(age=af.attained_age)
    )

    lives = _occupancy(af, g, "active")

    assert gap(lives, [0.98**t for t in range(13)]) <= TOL


def test_a_rate_reading_across_periods_still_reads_every_boundary() -> None:
    """A previous period is read off the whole run, so the table must cover it."""
    af = projected(policies([64]))
    rate = _stops_at(64, "fold_across").lookup(age=af.attained_age)
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability("disabled", "dead", rate.projection.previous_period(fill_value=0.02))

    with pytest.raises(pl.exceptions.PolarsError, match="key column 'attained_age'"):
        _occupancy(af, g, "disabled")


def test_a_one_value_lookup_that_misses_where_lives_are_is_said_of_its_edge() -> None:
    """A table to 61 for lives reaching 64: the miss is in the periods read.

    The rate acts on one value, so it is read at the periods the fold reads
    alone -- the keys shown end at 64, the last age a life is exposed at, not
    at 65 -- and the refusal opens with the edge it is the rate on. Pins what
    the one-value reading already does.
    """
    af = projected(policies([58, 60], code=["x", "y"]))
    g = StateGraph("ip", states=["active", "disabled", "dead"])
    g.probability("active", "disabled", 0.05)
    g.probability("active", "dead", 0.001)
    g.probability(
        "disabled", "dead", _stops_at(61, "fold_to_61").lookup(age=af.attained_age)
    )

    with pytest.raises(
        pl.exceptions.PolarsError,
        match=r"the rate on 'disabled' -> 'dead': Lookup on table 'fold_to_61'",
    ) as caught:
        _occupancy(af, g, "disabled")

    assert "(attained_age=[58, 58, … 64])" in str(caught.value), caught.value


def test_a_one_value_force_to_the_last_exposed_age_values_the_product() -> None:
    """An annual force of 0.02 from a table stopping at 64, for a life issued at 64.

    Converted on the month, the force leaves exp(-0.02 t / 12) of the lives in
    'active' after t months; age 65, the last boundary, is never read. Pins
    what the one-value reading already does for an intensity.
    """
    af = projected(policies([64]))
    g = StateGraph("expiry", states=["active", "dead"])
    g.intensity(
        "active", "dead", _stops_at(64, "fold_force_to_64").lookup(age=af.attained_age)
    )

    lives = _occupancy(af, g, "active")

    assert gap(lives, [math.exp(-0.02 * t / 12) for t in range(13)]) <= TOL


# The fold's test of a rate acting on one value repeats the declaration's test
# of a tree on a clocked state's grid, which lowering may not import. Each tree
# is held to both, and to what it is: a rate that acts on one value, or not.
_X = Col("x")
_TREES_ON_ONE_VALUE: list[tuple[str, OpNode, bool]] = [
    ("a constant", Lit(0.02), True),
    ("a column", _X, True),
    ("a lookup", Call("lookup", (Col("attained_age"),)), True),
    ("an exp", Call("exp", (BinOp("mul", Lit(-1.0), _X),)), True),
    ("a clip", Call("clip", (_X,)), True),
    ("arithmetic", BinOp("add", _X, Lit(1.0)), True),
    (
        "a when",
        WhenThen(BinOp("gt", Col("rfr"), Lit(0.005)), _X, Lit(0.02)),
        True,
    ),
    ("the periods in a state", TimeIn("disabled"), True),
    ("a value at entry", AtEntry("age_at_claim"), True),
    ("a previous period", Call("projection.previous_period", (_X,)), False),
    ("a next period", Call("projection.next_period", (_X,)), False),
    ("a shift", Call("projection.at_period", (_X,)), False),
    ("a running total", Call("cum_sum", (_X,)), False),
    ("a running product", Call("cum_prod", (_X,)), False),
    ("a survival", Call("projection.cumulative_survival", (_X,)), False),
    ("an accumulation", Call("projection.accumulate", (_X,)), False),
    ("a remaining sum", Call("projection.remaining_sum", (_X,)), False),
    ("a policy's mean", BinOp("mul", Lit(0.0005), Call("mean", (_X,))), False),
    ("a call the vocabulary does not name", Call("shift", (_X,)), False),
    (
        "a window, written raw",
        EngineNative("polars", "col('x').rolling_mean(3)", ("x",)),
        False,
    ),
    (
        "a when on the previous period",
        WhenThen(
            BinOp("gt", Call("projection.previous_period", (_X,)), Lit(0.0)),
            _X,
            Lit(0.02),
        ),
        False,
    ),
    ("a rollforward's state", State("av"), False),
]


@pytest.mark.parametrize(
    ("tree", "one_value"),
    [(tree, one_value) for _, tree, one_value in _TREES_ON_ONE_VALUE],
    ids=[name for name, _, _ in _TREES_ON_ONE_VALUE],
)
def test_the_fold_and_the_declaration_agree_on_what_acts_on_one_value(
    tree: OpNode, *, one_value: bool
) -> None:
    on_the_grid = all(_off_one_cell(node) is None for node in walk(tree))

    assert state_graph_fold._acts_on_one_value(tree) is one_value  # noqa: SLF001
    assert on_the_grid is one_value


@dataclasses.dataclass(frozen=True)
class _Tenth:
    """A kind of node the IR does not have yet: one a later release might add."""


def test_a_kind_of_node_neither_test_knows_is_read_across_periods(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A node added to the IR and its walk, but not to these tests, is not trusted.

    Read across periods, a rate keeps the frame's whole run and a tree is
    refused on a clocked state's grid, rather than evaluated cell by cell.
    """
    tenth = _Tenth()
    monkeypatch.setattr(state_graph_fold, "walk", lambda node: iter((node,)))

    assert state_graph_fold._acts_on_one_value(tenth) is False  # noqa: SLF001
    assert _off_one_cell(tenth) is not None


def test_a_list_a_node_unknown_to_the_fold_reads_is_held_to_the_projection() -> None:
    """A raw window reads its list period by period, so its count is held."""
    window = EngineNative("polars", "col('history').rolling_mean(3)", ("history",))
    schema = {"history": pl.List(pl.Float64), "load": pl.Float64}

    held = state_graph_fold._read_by_position(  # noqa: SLF001
        window, LoweringContext(frame=None), schema
    )

    assert held == {"history"}


def test_lives_refuses_a_fold_that_returns_a_policy_twice() -> None:
    """Keyed by policy, a second row would silently replace the first."""
    spec = FoldSpec(
        name="twice",
        states=("active",),
        clocks={},
        edges=(),
        entries={},
        given="active",
        time_in=None,
        seed_entries={},
        period_years=None,
        column="s",
    )
    twice = Folded(
        plan=pl.LazyFrame(
            {
                "policy_id": [1, 1],
                "s_occ_0": [[1.0], [0.5]],
            }
        ),
        spec=spec,
    )

    with pytest.raises(AssertionError, match=r"returned a policy twice: \[1\]"):
        lives(twice, "active")
