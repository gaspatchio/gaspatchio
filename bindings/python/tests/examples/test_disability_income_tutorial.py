# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The disability income tutorial agrees with its independent numpy reference.

The reference, ``reference_triangle.py``, was written from the product
statement in the tutorial's README alone. These tests pin the agreement the
README states: the six per-policy answers for every policy, and the cells
behind the disabled life reserve for four policies, each within ``1e-10``
relative.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

import gaspatchio
from gaspatchio import ActuarialFrame
from gaspatchio.multistate import _grid
from gaspatchio.runner import ModelRunConfig, load_model_from_path, run_single_policy
from gaspatchio.tutorial_cli import tutorial_app

if TYPE_CHECKING:
    from gaspatchio.multistate import StateGraph

TUTORIAL = Path(gaspatchio.__file__).parent / "tutorials/patterns/disability-income"
STEPS = sorted(TUTORIAL.glob("[0-9][0-9]_*.py"))
RECONCILE = TUTORIAL / "06_reconcile_with_the_grid.py"
ANSWERS = ("active", "on_claim", "premium_income", "benefit_outgo", "dlr", "alr")
RTOL = 1e-10


@pytest.fixture(scope="module")
def model_points() -> pl.DataFrame:
    return pl.read_parquet(TUTORIAL / "model_points.parquet")


@pytest.fixture(scope="module")
def reference(model_points: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]:
    run = load_model_from_path(TUTORIAL / "reference_triangle.py", "run")
    return run(model_points)


def test_six_steps_ship() -> None:
    assert [step.name[:2] for step in STEPS] == ["01", "02", "03", "04", "05", "06"]


@pytest.mark.parametrize("step", STEPS, ids=lambda step: step.stem)
@pytest.mark.parametrize("policy_id", ["9", "20"])
def test_every_step_runs_one_policy(step: Path, policy_id: str) -> None:
    config = ModelRunConfig(
        directory=TUTORIAL,
        model_file=step.name,
        model_points_file="model_points.parquet",
    )
    result = run_single_policy(config, policy_id)
    assert result.status == "success", result.error_message
    assert result.result is not None
    assert result.result.height > 0


def test_the_fixture_has_policies_on_claim_and_rates_that_move(
    model_points: pl.DataFrame,
) -> None:
    assert model_points.height >= 20
    open_claims = model_points.filter(pl.col("status") == "disabled")
    months = sorted(open_claims["months_on_claim"])
    assert len(months) >= 3
    assert months[-1] > 24  # one claim beyond the select period

    # Not a flat basis: every table varies along each of its keys.
    assumptions = load_model_from_path(TUTORIAL / "assumptions.py", "active_rates")()
    for rate in ("mortality", "lapse", "incidence"):
        assert assumptions[rate].n_unique() == assumptions.height
    select = load_model_from_path(TUTORIAL / "assumptions.py", "termination_select")()
    assert (
        select.group_by("age_at_claim")
        .agg(pl.col("termination").n_unique())["termination"]
        .min()
        == select["months_on_claim"].n_unique()
    )
    assert (
        select.group_by("months_on_claim")
        .agg(pl.col("termination").n_unique())["termination"]
        .min()
        == select["age_at_claim"].n_unique()
    )


def test_rates_vary_by_period_in_the_grid() -> None:
    cells = _cells(9)
    on_claim = cells.filter(pl.col("state") == "disabled")
    assert on_claim["rate__disabled__exited"].drop_nulls().n_unique() > 100
    incidence = cells.filter(pl.col("state") == "active")["rate__active__disabled"]
    assert incidence.drop_nulls().n_unique() > 10  # one per attained age reached


@pytest.mark.parametrize(
    "step", ["05_reserves.py", RECONCILE.name], ids=lambda step: step[:2]
)
def test_totals_agree_with_the_reference(
    step: str,
    model_points: pl.DataFrame,
    reference: dict[int, dict[str, np.ndarray]],
) -> None:
    main = load_model_from_path(TUTORIAL / step, "main")
    out = main(ActuarialFrame(model_points)).collect()
    assert out.height == model_points.height
    for row in out.iter_rows(named=True):
        expected = reference[row["policy_id"]]
        for answer in ANSWERS:
            np.testing.assert_allclose(
                np.asarray(row[answer]),
                expected[answer],
                rtol=RTOL,
                atol=0.0,
                err_msg=f"policy {row['policy_id']}, {answer}",
            )


@pytest.mark.parametrize("policy_id", [9, 20, 21, 23])
def test_grid_cells_agree_with_the_triangle(
    policy_id: int, reference: dict[int, dict[str, np.ndarray]]
) -> None:
    """Policy 9 is active at valuation; 20, 21 and 23 are on claim at 1, 10, 37 months."""
    cells = _cells(policy_id).filter(pl.col("state") == "disabled")
    ref = reference[policy_id]
    reached = ~np.isnan(ref["V"])

    t = cells["period"].to_numpy()
    d = cells["periods_in_state"].to_numpy()
    assert sorted(zip(t.tolist(), d.tolist(), strict=True)) == sorted(
        zip(*(axis.tolist() for axis in np.nonzero(reached)), strict=True)
    ), "the grid and the triangle reach different cells"
    assert cells["from_start"].all() == (policy_id != 9)
    assert not cells["pooled"].any()

    np.testing.assert_allclose(cells["lives"], ref["D"][t, d], rtol=RTOL, atol=0.0)
    np.testing.assert_allclose(cells["value_net"], ref["V"][t, d], rtol=RTOL, atol=0.0)
    np.testing.assert_allclose(
        cells["value__benefit"], ref["V"][t, d], rtol=RTOL, atol=0.0
    )
    rate = cells["rate__disabled__exited"].fill_null(np.nan).to_numpy()
    np.testing.assert_allclose(rate, ref["rate"][t, d], rtol=RTOL, atol=0.0)


@pytest.mark.parametrize("step", STEPS, ids=lambda step: step.stem)
def test_every_step_runs_as_a_script_and_prints_nothing(step: Path) -> None:
    ran = subprocess.run(  # noqa: S603 -- the interpreter running this test
        [sys.executable, str(step)],
        cwd=str(TUTORIAL),
        capture_output=True,
        text=True,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    assert ran.stdout == ""


def test_step_six_join_shows_no_gap() -> None:
    join = load_model_from_path(RECONCILE, "cells_against_reference")
    joined = join(22)
    assert joined["lives"].null_count() == 0
    assert joined["ref_lives"].null_count() == 0
    assert joined["lives_gap"].abs().max() <= RTOL * joined["ref_lives"].abs().max()


def test_tutorial_init_copies_a_directory_that_runs(tmp_path: Path) -> None:
    dest = tmp_path / "di"
    result = CliRunner().invoke(
        tutorial_app, ["init", "disability-income", "--output", str(dest)]
    )
    assert result.exit_code == 0, result.output
    assert (dest / "README.md").exists()
    assert (dest / "reference_triangle.py").exists()
    assert not (dest / "__init__.py").exists()
    ran = subprocess.run(  # noqa: S603 -- the interpreter running this test
        [sys.executable, str(dest / RECONCILE.name)],
        cwd=str(dest),
        capture_output=True,
        text=True,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr[-2000:]
    assert ran.stdout == ""


def _cells(policy_id: int) -> pl.DataFrame:
    """Return the disabled life reserve's cells for one policy, run alone."""
    model = load_model_from_path(RECONCILE, "model")
    mp = pl.read_parquet(TUTORIAL / "model_points.parquet").filter(
        pl.col("policy_id") == policy_id
    )
    af, g = model(ActuarialFrame(mp))
    answer = "dlr_open" if mp["status"].item() == "disabled" else "dlr_new"
    return g.grid(af, of=answer)


def _alr_through_zero(month: int) -> tuple[ActuarialFrame, StateGraph]:
    """Return policy 9 valued with the benefit that makes its ALR 0.0 at ``month``.

    The active life reserve is the benefits' value less the premiums': with
    the premium kept, the benefit is chosen so the two cancel at ``month``.
    Both streams are of the order of 1e4 there, and their difference is 0.0.
    """
    model = load_model_from_path(RECONCILE, "model")
    mp = pl.read_parquet(TUTORIAL / "model_points.parquet").filter(
        pl.col("policy_id") == 9
    )

    def alr(benefit: float, premium: float) -> tuple[ActuarialFrame, StateGraph]:
        return model(
            ActuarialFrame(
                mp.with_columns(
                    monthly_benefit=pl.lit(benefit), monthly_premium=pl.lit(premium)
                )
            )
        )

    per_benefit = alr(1.0, 0.0)[0].collect()["alr_new"][0][month]
    per_premium = alr(0.0, 1.0)[0].collect()["alr_new"][0][month]
    premium = float(mp["monthly_premium"].item())
    return alr(-premium * per_premium / per_benefit, premium)


@pytest.mark.parametrize("month", [12, 200])
def test_an_active_life_reserve_through_zero_ties_out(month: int) -> None:
    """A held reserve that crosses zero answers: the tie-out is held to its streams."""
    af, g = _alr_through_zero(month)
    assert abs(af.collect()["alr_new"][0][month]) < 1e-9

    cells = g.grid(af, of="alr_new").filter(pl.col("state") == "active")
    at = cells.filter(pl.col("period") == month)
    assert abs(at["reserve"].item()) < 1e-9
    assert abs(at["value__benefit"].item()) > 1e3  # a small difference of large values


def test_the_tie_out_refuses_a_cell_a_millionth_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One cell's reserve 1e-6 relative out is still refused, on the same policy."""
    af, g = _alr_through_zero(12)
    laid = _grid._Decoded.table  # noqa: SLF001 -- the table the tie-out checks

    def one_cell_out(decoded: _grid._Decoded) -> pl.DataFrame:
        table = laid(decoded)
        cell = (pl.col("period") == 5) & (pl.col("state") == "active")
        assert table.filter(cell).height == 1
        return table.with_columns(
            reserve=pl.when(cell)
            .then(pl.col("reserve") * (1.0 + 1e-6))
            .otherwise(pl.col("reserve"))
        )

    monkeypatch.setattr(_grid._Decoded, "table", one_cell_out)  # noqa: SLF001
    with pytest.raises(RuntimeError, match="internal invariant violation"):
        g.grid(af, of="alr_new")
