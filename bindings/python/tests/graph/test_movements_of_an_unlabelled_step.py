# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An audit export carries the movements of a rollforward whose steps carry no label.

The export reads what each step moved by re-compiling the rollforward with
tracking on. Tracking used to refuse a step with no ``label=``, so a model
written ``.add(af["net_cost"])`` -- the idiom -- exported its steps and not
their amounts (found by an independently built profit-testing model). Ruled
on 2026-11-24: an unlabelled step takes ``{kind}@{ordinal}``.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from textwrap import dedent

import polars as pl

from gaspatchio.grading._audit import export_the_run

_MODEL = """
    from gaspatchio import compile_rollforward
    from gaspatchio.rollforward import RollforwardBuilder
    from gaspatchio.schedule import Schedule

    TERM = 5


    def main(af):
        af = af.projection.set(schedule=Schedule.fixed_step(n_periods=TERM, steps_per_year=1))
        af.zero = af.sum_assured * 0.0
        af.t = af.projection.t_years()
        af.net_cost = af.sum_assured * 0.001 + af.t * 10.0
        af.growth = af.t * 0.0 + 1.0 / 1.05
        b = RollforwardBuilder(
            states={"expected": af["zero"]},
            schedule=Schedule.fixed_step(n_periods=TERM + 1, steps_per_year=1),
        )
        b["expected"].add(af["net_cost"]).grow(af["growth"]).floor(0.0)
        af.reserve = compile_rollforward(b).expr_for("expected")
        return af
"""


def test_an_unlabelled_step_s_movements_are_on_the_file(tmp_path: Path) -> None:
    model = tmp_path / "model.py"
    model.write_text(dedent(_MODEL))
    data = tmp_path / "policy_data.parquet"
    pl.DataFrame({"policy_id": [1, 2], "sum_assured": [1000.0, 2000.0]}).write_parquet(
        data
    )
    with tempfile.TemporaryDirectory() as folder:
        document = export_the_run(
            model,
            data,
            results=Path(folder) / "r.parquet",
            output=Path(folder) / "a.json",
        )
    compilations = [
        node
        for node in document["nodes"]  # type: ignore[union-attr]
        if str(node.get("id", "")).startswith("rollforward:")
    ]
    assert len(compilations) == 1
    assert compilations[0].get("increments") is not None
    assert compilations[0].get("movements") is not None, (
        "the export re-tracked the rollforward and carried no movement amounts"
    )
