# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The grid's cells sum to the answer they are named for, on six products.

``g.grid(one, of=...)`` lays out the cells an answer is a sum over. Here every
answer of six products (``grid_products``) is summed back from its grid, for
every model point of each product's book, and two of the products are held
cell by cell to the independent referee (``referee``).

Which claims hold bit for bit, and why the others hold within 1e-12:

- **Occupancy, bit for bit.** The fold sums a state's lives in a period from
  +0.0 over its grid cells in order of periods in the state, then adds the
  starting cohort's lane. The grid lists the cells in that order, the lane
  after them, and the test adds them in the same order.
- **The value at the start, bit for bit.** The answer is the starting cell's
  value: each stream's amount times its unit value, combined paid then
  collected exactly as the door combines them, which is how ``value_net`` is
  formed.
- **Cashflow and held reserve, within 1e-12.** The answer applies a stream's
  amount once to the period's total (``amount * sum_cells(lives * unit)``);
  the grid applies it in each cell (``sum_cells(lives * (amount * unit))``),
  and a held reserve nets its streams per cell where the answer nets them per
  period. The same sum, associated differently, rounds differently in the last
  places. The bound is relative to the sum of the magnitudes summed, which is
  the answer itself wherever the cells share a sign.
- **The referee, within 1e-12.** The referee is a plain-loop fold in Python,
  sharing no code with the kernel; it converts a force with ``math.exp`` and
  adds in its own order. Each cell is compared relative to the largest
  magnitude in its column (one life, or the largest value of the stream), as
  the rounding of a cell is relative to the flows that formed it.
"""

from __future__ import annotations

import math
from functools import cache
from typing import TYPE_CHECKING, Any

import polars as pl
import pytest

from gaspatchio import _shape
from gaspatchio.frame.lowering import artefacts
from tests.multistate import ip_basis
from tests.multistate.grid_products import (
    BOOKS,
    IP_ULTIMATE_AFTER,
    OCCUPATIONS,
    POOLED_ULTIMATE_AFTER,
    PRODUCTS,
    Answer,
    di,
    ip_incidence,
    ip_mortality,
    ip_recovery,
    ip_recovery_select,
    pooled,
    pooled_book,
    pooled_recovery,
    three,
    three_book,
)
from tests.multistate.referee import (
    BOP,
    EOP,
    Cell,
    Edge,
    RefModel,
    Sojourn,
    Transition,
    _backward,
    _forward,
    _start_cell,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from gaspatchio import ActuarialFrame
    from gaspatchio.multistate import StateGraph

TOL = 1e-12
CASES = [
    pytest.param(name, row, id=f"{name}-{row}")
    for name in PRODUCTS
    for row in range(BOOKS[name]().height)
]
REFEREED = [case for case in CASES if case.values[0] in {"ip_reserve", "pooled"}]


@pytest.fixture(autouse=True, scope="module")
def registries() -> Iterator[None]:
    """Leave the state graph registries, and the struct types, as found.

    Each model point's frame is run once and its grids asked of by several
    tests, so the registries are put back when the module is done, not after
    each test.
    """
    held = {
        name: dict(getattr(artefacts, name))
        for name in ("_STATE_GRAPHS", "_STATE_GRAPH_FOLDS")
    }
    structs = dict(_shape._STRUCT_TYPES)  # noqa: SLF001
    yield
    _run.cache_clear()
    for name, value in held.items():
        setattr(artefacts, name, value)
    _shape._STRUCT_TYPES = structs  # noqa: SLF001


@cache
def _run(
    name: str, row: int
) -> tuple[ActuarialFrame, StateGraph, dict[str, Answer], pl.DataFrame]:
    """Run product ``name`` on the book's model point ``row`` alone."""
    mp = BOOKS[name]().slice(row, 1)
    af, g, answers = PRODUCTS[name](mp)
    return af, g, answers, af.collect()


def _of(
    name: str, row: int, kind: str
) -> Iterator[tuple[str, Answer, pl.DataFrame, Any]]:
    """Yield each answer of ``kind``: its column, its kind, its grid and its value."""
    af, g, answers, out = _run(name, row)
    for column, answer in answers.items():
        if answer.kind == kind:
            yield column, answer, g.grid(af, of=column), out[column][0]


def _in_order(cells: pl.DataFrame) -> float:
    """Add a period's lives as the fold does: grid cells from +0.0, then the lane."""
    total = 0.0
    for lives in cells.filter(~pl.col("from_start"))["lives"]:
        total += lives
    for lives in cells.filter(pl.col("from_start"))["lives"]:
        total += lives
    return total


def _within(got: float, want: float, scale: float) -> bool:
    return abs(got - want) <= TOL * max(scale, abs(got), abs(want))


# --- every product, every model point ------------------------------------------------


@pytest.mark.parametrize(("name", "row"), CASES)
def test_lives_sum_to_occupancy(name: str, row: int) -> None:
    """A state's lives summed over its cells are the occupancy, bit for bit."""
    for column, answer, grid, want in _of(name, row, "occupancy"):
        assert grid["period"].max() == len(want) - 1, column
        cells = grid.filter(pl.col("state") == answer.state)
        for t, expected in enumerate(want):
            got = _in_order(cells.filter(pl.col("period") == t))
            assert got.hex() == expected.hex(), (
                f"{column} t={t}: {got!r} vs {expected!r}"
            )


@pytest.mark.parametrize(("name", "row"), CASES)
def test_cell_cashflows_sum_to_the_cashflow(name: str, row: int) -> None:
    """The cells' cash summed over states is the cashflow, within 1e-12."""
    for column, _, grid, want in _of(name, row, "cashflow"):
        by_period = grid.group_by("period").agg(
            pl.col("cashflow").sum().alias("cash"),
            pl.col("cashflow").abs().sum().alias("scale"),
        )
        assert by_period.height == len(want), column
        for t, cash, scale in by_period.sort("period").iter_rows():
            assert _within(cash, want[t], scale), (
                f"{column} t={t}: {cash!r} vs {want[t]!r}"
            )


@pytest.mark.parametrize(("name", "row"), CASES)
def test_cell_reserves_sum_to_the_held_reserve(name: str, row: int) -> None:
    """The state's cell reserves summed are its held reserve, within 1e-12."""
    for column, answer, grid, want in _of(name, row, "held"):
        assert grid["period"].max() == len(want) - 1, column
        by_period = (
            grid.filter(pl.col("state") == answer.state)
            .group_by("period")
            .agg(
                pl.col("reserve").sum().alias("held"),
                pl.col("reserve").abs().sum().alias("scale"),
            )
        )
        held = dict(zip(by_period["period"], by_period["held"], strict=True))
        scale = dict(zip(by_period["period"], by_period["scale"], strict=True))
        for t, expected in enumerate(want):
            got = held.get(t, 0.0)
            assert _within(got, expected, scale.get(t, 0.0)), (
                f"{column} t={t}: {got!r} vs {expected!r}"
            )
        assert (grid["reserve"] == grid["lives"] * grid["value_net"]).all(), column


@pytest.mark.parametrize(("name", "row"), CASES)
def test_the_starting_cell_s_value_is_the_reserve(name: str, row: int) -> None:
    """The cell holding the life at the start is valued at the answer, bit for bit."""
    for column, answer, grid, want in _of(name, row, "value0"):
        start = grid.filter((pl.col("period") == 0) & (pl.col("lives") > 0.0))
        assert start.height == 1, column
        assert start["state"][0] == answer.given, column
        assert start["lives"][0] == 1.0, column
        got = start["value_net"][0]
        assert got.hex() == want.hex(), f"{column}: {got!r} vs {want!r}"


# --- the referee, cell by cell -------------------------------------------------------

_IP_STREAMS = ("benefit", "premium", "death_benefit")
_IP_EDGES: tuple[Edge, ...] = (
    ("active", "disabled"),
    ("active", "dead"),
    ("disabled", "active"),
    ("disabled", "dead"),
)


def _converted(forces: list[float], force: float) -> float:
    """Return an exit's monthly probability from its state's forces, as section 17."""
    total = forces[0]
    for other in forces[1:]:
        total += other
    if total == 0.0:
        return force
    return (1.0 - math.exp(-(1.0 / 12.0) * total)) / total * force


def _ip_referee(mp: dict[str, Any], v: float) -> RefModel:
    """Return ``ip_reserve`` on one model point as a referee model, by formula."""
    issue, sex = int(mp["issue_age"]), str(mp["sex"])
    seed_age = int(mp["age_at_claim"])
    occupation = OCCUPATIONS[str(mp["occ_class"])]
    wait = int(mp["waiting_months"])

    def forces(src: str, t: int, d: int | None, et: int | None) -> list[float]:
        age = issue + t // 12
        if src == "active":
            return [ip_incidence(age) * occupation, ip_mortality(age, sex)]
        assert d is not None
        if d < IP_ULTIMATE_AFTER:
            # A lane cell entered before valuation (t - d <= 0) carries the seed.
            assert et is not None
            at_claim = seed_age if et <= 0 else issue + et // 12
            recovery = ip_recovery_select(at_claim, d)
        else:
            recovery = ip_recovery(age)
        return [recovery, ip_mortality(age, sex) * 3.4]

    def prob(e: Edge, t: int, d: int | None, et: int | None) -> float:
        out = forces(e[0], t, d, et)
        return _converted(out, out[[x for x in _IP_EDGES if x[0] == e[0]].index(e)])

    benefit = float(mp["monthly_benefit"])
    premium = float(mp["monthly_premium"])
    lump = float(mp["sum_assured"])
    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": IP_ULTIMATE_AFTER},
        edges=_IP_EDGES,
        prob=prob,
        horizon=int(mp["term_months"]),
        v=lambda _t: v,
        sojourns=(
            Sojourn(
                "benefit",
                "disabled",
                EOP,
                lambda _t, d, _et: (
                    benefit * (0.0 if d is not None and d < wait else 1.0)
                ),
            ),
            Sojourn("premium", "active", BOP, lambda _t, _d, _et: premium),
        ),
        transitions=(
            Transition("death_benefit", ("active", "dead"), lambda _t: lump),
            Transition("death_benefit", ("disabled", "dead"), lambda _t: lump),
        ),
    )


def _pooled_referee(mp: dict[str, Any], v: float) -> RefModel:
    """Return ``pooled`` on one model point as a referee model."""
    inc, dth = float(mp["inc"]), float(mp["dth"])
    ben, wait = float(mp["ben"]), int(mp["wait"])

    def prob(e: Edge, _t: int, d: int | None, _et: int | None) -> float:
        if e == ("active", "disabled"):
            return inc
        if e == ("disabled", "active"):
            assert d is not None
            return pooled_recovery(d)
        return dth * 2.0 if e[0] == "disabled" else dth

    return RefModel(
        states=("active", "disabled", "dead"),
        clocks={"disabled": POOLED_ULTIMATE_AFTER},
        edges=_IP_EDGES,
        prob=prob,
        horizon=int(mp["term_months"]),
        v=lambda _t: v,
        sojourns=(
            Sojourn(
                "benefit",
                "disabled",
                EOP,
                lambda _t, d, _et: ben * (0.0 if d is not None and d < wait else 1.0),
            ),
        ),
    )


def _refereed(
    name: str, row: int
) -> Iterator[tuple[str, RefModel, str, int, list[str]]]:
    """Yield each refereed answer: column, referee model, start, seed and streams."""
    mp = BOOKS[name]().row(row, named=True)
    if name == "ip_reserve":
        rate = float(mp["valuation_rate"])
        yield (
            "value_at_a_number",
            _ip_referee(mp, 1.04 ** (-1 / 12)),
            "active",
            0,
            list(_IP_STREAMS),
        )
        yield (
            "value_of_running_claims",
            _ip_referee(mp, (1 + rate) ** (-1 / 12)),
            "disabled",
            int(mp["months_on_claim"]),
            list(_IP_STREAMS),
        )
        return
    model = _pooled_referee(mp, 1.03 ** (-1 / 12))
    yield "held", model, "active", 0, ["benefit"]
    yield "held_r", model, "disabled", int(mp["mo"]), ["benefit"]


def _key(cell: Cell, t: int) -> tuple[int, str, int | None, bool]:
    state, d, seed = cell
    return (t, state, d, seed)


def _keyed(
    grid: pl.DataFrame, column: str
) -> dict[tuple[int, str, int | None, bool], float]:
    keys = grid.select("period", "state", "periods_in_state", "from_start").iter_rows()
    return dict(zip(keys, grid[column], strict=True))


@pytest.mark.parametrize(("name", "row"), REFEREED)
def test_every_cell_s_lives_match_the_referee(name: str, row: int) -> None:
    """Each cell's lives are the referee's, keyed on period, state and time in it."""
    af, g, _, _ = _run(name, row)
    for column, model, given, seed, _ in _refereed(name, row):
        fwd = _forward(model, _start_cell(model, given, seed))
        want = {
            _key(c, t): x for t, cells in enumerate(fwd.occ) for c, x in cells.items()
        }
        got = _keyed(g.grid(af, of=column), "lives")
        assert set(want) <= set(got), (
            f"{column}: cells missing {sorted(set(want) - set(got))[:3]}"
        )
        for key, lives in got.items():
            expected = want.get(key, 0.0)
            assert _within(lives, expected, 1.0), (
                f"{column} {key}: {lives!r} vs {expected!r}"
            )


@pytest.mark.parametrize(("name", "row"), REFEREED)
def test_every_cell_s_value_matches_the_referee(name: str, row: int) -> None:
    """Each cell's value per life, stream by stream, is the referee's."""
    af, g, _, _ = _run(name, row)
    for column, model, given, seed, streams in _refereed(name, row):
        fwd = _forward(model, _start_cell(model, given, seed))
        grid = g.grid(af, of=column)
        for stream in streams:
            values = _backward(model, stream, fwd)
            want = {
                _key(c, t): x
                for t, cells in enumerate(values)
                for c, x in cells.items()
            }
            got = _keyed(grid, f"value__{stream}")
            scale = max(abs(x) for x in want.values())
            assert want, f"{column} {stream}: the referee valued no cell"
            for key, expected in want.items():
                assert _within(got[key], expected, scale), (
                    f"{column} {stream} {key}: {got[key]!r} vs {expected!r}"
                )


# --- the edges the products above may not reach --------------------------------------


def test_a_claim_open_past_the_rung_ties_out() -> None:
    """A life 30 months on claim, past the rung at 12, starts pooled and ties out."""
    mp = pooled_book().slice(0, 1).with_columns(mo=pl.lit(30), term_months=pl.lit(36))
    af, g, _ = pooled(mp)
    out = af.collect()

    lives = g.grid(af, of="occ_r")
    lane = lives.filter(pl.col("from_start"))
    assert lane["periods_in_state"].to_list() == [POOLED_ULTIMATE_AFTER] * lane.height
    assert lane["pooled"].all()
    assert lane["period"].to_list() == list(range(37))
    for t, expected in enumerate(out["occ_r"][0]):
        got = _in_order(
            lives.filter((pl.col("state") == "disabled") & (pl.col("period") == t))
        )
        assert got.hex() == expected.hex(), f"t={t}"

    held = g.grid(af, of="held_r").filter(pl.col("state") == "disabled")
    for t, expected in enumerate(out["held_r"][0]):
        cells = held.filter(pl.col("period") == t)["reserve"]
        total, scale = float(cells.sum()), float(cells.abs().sum())
        assert _within(total, expected, scale), f"t={t}"

    start = g.grid(af, of="v0_r").filter(
        (pl.col("period") == 0) & (pl.col("lives") > 0.0)
    )
    assert start.select("state", "periods_in_state", "pooled", "from_start").row(0) == (
        "disabled",
        POOLED_ULTIMATE_AFTER,
        True,
        True,
    )
    assert start["value_net"][0].hex() == out["v0_r"][0].hex()


def test_the_row_s_own_horizon_sets_the_grid() -> None:
    """Two policies with different terms each get a grid to their own last period."""
    book = three_book()
    terms = book["term_months"].to_list()
    rows = [terms.index(7), terms.index(max(terms))]
    lasts = []
    for row in rows:
        af, g, _ = three(book.slice(row, 1))
        grid = g.grid(af, of="held_s")
        lasts.append(grid["period"].max())
        assert lasts[-1] == terms[row]
        assert len(af.collect()["held_s"][0]) == terms[row] + 1
    assert lasts[0] != lasts[1]


def test_rates_vary_by_period() -> None:
    """A rate read at a cell is the table's value at that cell's own age and month."""
    book = BOOKS["di"]()
    row = (
        book["term_months"]
        .to_list()
        .index(next(t for t in book["term_months"] if t >= 120))
    )
    issue = int(book["issue_age"][row])
    af, g, _ = di(book.slice(row, 1))
    grid = g.grid(af, of="held_d")

    def cell(t: int, state: str, d: int | None) -> dict[str, object]:
        at = grid.filter((pl.col("period") == t) & (pl.col("state") == state))
        at = at.filter(
            pl.col("periods_in_state").is_null()
            if d is None
            else pl.col("periods_in_state") == d
        )
        assert at.height == 1, (t, state, d)
        return at.row(0, named=True)

    active = ip_basis.active_rates()
    select = ip_basis.ctr_select()
    ultimate = ip_basis.ctr_ultimate()

    def incidence(age: int) -> float:
        return float(active.filter(pl.col("age") == age)["ix_m"][0])

    # In force at 3 years 1 month: incidence at the issue age plus 3.
    assert cell(37, "active", None)["rate__active__disabled"] == incidence(issue + 3)
    assert cell(37, "active", None)["rate__active__disabled"] != incidence(issue)
    # Five months on a claim that began at month 35, aged issue + 2 at claim.
    on_claim = cell(40, "disabled", 5)
    assert on_claim["entry__age_at_claim"] == issue + 2
    assert (
        on_claim["rate__disabled__off_claim"]
        == select.filter(
            (pl.col("age_at_claim") == issue + 2) & (pl.col("claim_month") == 5)
        )["ctr"][0]
    )
    # Thirty months on claim at month 60: past select, ultimate at attained age.
    assert (
        cell(60, "disabled", 30)["rate__disabled__off_claim"]
        == ultimate.filter(pl.col("age") == issue + 5)["ctr"][0]
    )
