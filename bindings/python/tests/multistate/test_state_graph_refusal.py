# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What the fold refuses is said by one module, from one record of what it laid out.

The fold lays a valuation's plan out (``state_graph_fold.py``); what that plan
refuses, and how each refusal is said in the model's words, is
``state_graph_refusal.py``'s. Every refusal the fold raised before the two
were parted is raised still, word for word, and the fold's own tests hold
them (``test_fold_plan.py``, ``test_fold.py``, ``test_state_graph_door.py``).
These hold the seam: the record the fold hands over, and the names the two
modules share.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from gaspatchio._semantic.ir import Col, Lit
from gaspatchio.frame.lowering import state_graph_fold, state_graph_refusal
from gaspatchio.frame.lowering.state_graph_refusal import FoldRefusals, line_of, said_of
from gaspatchio.frame.lowering.state_graph_spec import FoldEdge
from tests.multistate.ip_book import ip_tables, policies, projected
from tests.multistate.test_dlr_declaration import declare
from tests.multistate.test_fold_plan import spec_of

if TYPE_CHECKING:
    import polars as pl

    from gaspatchio.assumptions import Table
    from gaspatchio.frame.lowering.context import LoweringContext
    from gaspatchio.frame.lowering.state_graph_spec import FoldSpec


@pytest.fixture(scope="module")
def tables() -> dict[str, Table]:
    return ip_tables("state_graph_refusal")


def test_the_fold_hands_its_refusals_one_record_of_what_it_laid_out(
    tables: dict[str, Table], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Claims open at valuation: two seeds, one clocked state's cells."""
    af = projected(policies([55, 60], months_on_claim=[3, 30], age_at_claim=[54, 57]))
    built: list[state_graph_fold._Fold] = []
    build = state_graph_fold._build  # noqa: SLF001 -- the fold the plan builds

    def recording(
        spec: FoldSpec, *, on_frame: LoweringContext, schema: pl.Schema
    ) -> state_graph_fold._Fold:
        laid = build(spec, on_frame=on_frame, schema=schema)
        built.append(laid)
        return laid

    monkeypatch.setattr(state_graph_fold, "_build", recording)
    spec = spec_of(
        declare(af, tables),
        given="disabled",
        time_in=Col("months_on_claim"),
        entry={"age_at_claim": Col("age_at_claim")},
    )
    state_graph_fold.materialise(af._df, frame=af, spec=spec)  # noqa: SLF001

    (laid,) = built
    refusals = laid.refusals
    assert isinstance(refusals, FoldRefusals)
    assert refusals.name == "ip"
    assert refusals.spec is laid.spec
    assert refusals.keys == laid.keys
    assert [(seed.written, seed.entry, seed.periods) for seed in refusals.seeds] == [
        ("time_in=af.months_on_claim", None, True),
        ("entry= 'age_at_claim' (af.age_at_claim)", "age_at_claim", False),
    ]
    assert set(refusals.grid_months) == {"disabled"}


def test_the_fold_keeps_no_sentence_of_a_refusal() -> None:
    """Every refusal the fold says is said by the refusal module, and only there."""
    moved = (
        "_Culprit",
        "_Seed",
        "_Group",
        "_FAULT",
        "_LOOKUP_MISS",
        "_MISS_MOVE",
        "_NO_FRAME_ROW",
        "_refused_by",
        "_kind",
        "_one_refused",
        "_clock_cap",
        "_keyed_on_the_clock",
        "_pool_provable",
        "_own_words",
        "_spelled",
        "_said_of",
        "_line",
        "_and_joined",
        "_shown",
    )
    assert [name for name in moved if hasattr(state_graph_fold, name)] == []
    for method in ("_refusal", "_said", "_refuse_another_length"):
        assert not hasattr(state_graph_fold._Fold, method), method  # noqa: SLF001


def test_a_rate_is_named_as_the_model_declared_its_move() -> None:
    edge = FoldEdge("active", "dead", Lit(0.01), "probability")
    assert line_of(edge) == "the rate on 'active' -> 'dead'"


def _raised_in(what: str, message: str) -> None:
    with said_of(what):
        raise TypeError(message)


def test_a_refusal_of_a_kind_is_said_of_its_rate_once() -> None:
    """A refusal that already names a rate keeps its one opening."""
    with pytest.raises(TypeError, match=r"^the rate on 'a' -> 'b': already named$"):
        _raised_in("the value at entry 'x'", "the rate on 'a' -> 'b': already named")


def test_a_refusal_s_own_words_are_kept_and_polars_wrapping_cut() -> None:
    wrapped = (
        "the plugin failed with message: the rate on 'active' -> 'dead' at t=1 is "
        "1.5, outside [0, 1]\n\nThis error occurred in the following expression:\n"
        'col("__state_graph_grid_1_period")'
    )
    assert state_graph_refusal._own_words(wrapped) == (  # noqa: SLF001
        "the rate on 'active' -> 'dead' at t=1 is 1.5, outside [0, 1]"
    )
