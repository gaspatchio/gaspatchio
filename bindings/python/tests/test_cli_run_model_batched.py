# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio run -o`` works through a book in batches and writes the same file.

A book too large to hold as one frame runs a batch of policies at a time,
and the results file it writes is the whole book's: the same bytes, the same
manifest, the same verdict from ``gspio audit verify``, at any batch size. A model
that reads across rows runs whole and says so; a policy that fails in a
later batch fails the run as it would whole, and no file is written.
"""

from __future__ import annotations

import hashlib
import textwrap
from typing import TYPE_CHECKING

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.engines.protocol import read_manifest

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result

runner = CliRunner()

_PROJECTION = """
    import datetime

    import polars as pl

    from gaspatchio.assumptions import Table


    def main(af):
        mortality = Table(
            name="batched_cli_mortality",
            source=pl.DataFrame(
                {
                    "age": list(range(131)),
                    "rate": [0.001 + 0.0002 * age for age in range(131)],
                }
            ),
            dimensions={"age": "age"},
            value="rate",
        )
        af = af.projection.set(
            valuation_date=datetime.date(2025, 1, 1),
            until="maximum_age",
            until_value=100,
            issue_age_column="age",
            frequency="annual",
        )
        af.attained_age = af.age + af.month // 12
        af.mort_rate = mortality.lookup(age=af.attained_age)
        af.survival = af.mort_rate.projection.cumulative_survival()
        af.claims = af.sum_assured * af.mort_rate * af.survival
        return af
"""

_SHARE_OF_THE_BOOK = """
    def main(af):
        af.share = af.sum_assured / af.sum_assured.polars_native().sum()
        return af
"""

# The sixth policy's band is one the table does not hold, so its lookup
# misses: the run fails on that policy, in the third batch of two.
_A_MISSING_BAND = """
    import polars as pl

    from gaspatchio.assumptions import Table


    def main(af):
        loading = Table(
            name="batched_cli_loading",
            source=pl.DataFrame({"band": ["A", "B"], "loading": [1.0, 1.5]}),
            dimensions={"band": "band"},
            value="loading",
        )
        af.loading = loading.lookup(band=af["band"])
        af.loaded_sum_assured = af.sum_assured * af.loading
        return af
"""


def _book() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "policy_id": [1, 2, 3, 4, 5, 6, 7],
            "age": [30, 45, 52, 61, 38, 70, 85],
            "sum_assured": [
                100_000.0,
                250_000.0,
                80_000.0,
                500_000.0,
                120_000.0,
                60_000.0,
                40_000.0,
            ],
            "band": ["A", "B", "A", "B", "A", "Z", "A"],
        }
    )


def _files(tmp_path: Path, model: str) -> tuple[Path, Path]:
    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(model))
    points = tmp_path / "model-points.parquet"
    _book().write_parquet(points)
    return code, points


def _run(code: Path, points: Path, *options: str) -> Result:
    return runner.invoke(app, ["run", str(code), str(points), *options])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _files_beside(path: Path) -> list[str]:
    """Return the files in the destination's directory: no result, no temporary."""
    return sorted(entry.name for entry in path.parent.iterdir() if entry.is_file())


def test_a_batched_results_file_is_byte_identical_to_a_whole_book_one(
    tmp_path: Path,
) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    one_batch = _run(code, points, "-o", str(whole), "--batch-size", "100")
    batches = _run(code, points, "-o", str(batched), "--batch-size", "2")

    assert one_batch.exit_code == 0, one_batch.output
    assert batches.exit_code == 0, batches.output
    assert _sha256(batched) == _sha256(whole)


def test_a_batched_results_file_carries_the_whole_book_manifest(
    tmp_path: Path,
) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    assert _run(code, points, "-o", str(whole)).exit_code == 0
    assert _run(code, points, "-o", str(batched), "--batch-size", "3").exit_code == 0

    expected = read_manifest(whole)
    got = read_manifest(batched)
    assert got.graph_fingerprint == expected.graph_fingerprint
    assert got.inputs_digest == expected.inputs_digest
    assert got.columns == expected.columns
    assert got.dtypes == expected.dtypes
    assert got.row_identity == expected.row_identity


def test_verify_agrees_with_a_batched_results_file(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    audit = tmp_path / "audit.json"
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"
    exported = runner.invoke(
        app,
        [
            "audit",
            "export",
            str(code),
            str(points),
            "-o",
            str(audit),
            "--results",
            str(whole),
        ],
    )
    assert exported.exit_code == 0, exported.output
    assert _run(code, points, "-o", str(batched), "--batch-size", "2").exit_code == 0

    verified = runner.invoke(
        app, ["audit", "verify", str(audit), "--results", str(batched)]
    )

    assert verified.exit_code == 0, verified.output
    assert "agree" in verified.output


def test_a_model_reading_across_rows_says_its_book_ran_whole(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _SHARE_OF_THE_BOOK)
    out = tmp_path / "results.parquet"

    result = _run(code, points, "-o", str(out), "--batch-size", "2")

    assert result.exit_code == 0, result.output
    assert "so the 7-policy book ran as one batch" in " ".join(result.output.split())
    assert out.exists()


def test_a_policy_failing_in_a_later_batch_writes_no_file(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _A_MISSING_BAND)
    whole_out = tmp_path / "whole.parquet"
    batched_out = tmp_path / "batched.parquet"

    whole = _run(code, points, "-o", str(whole_out))
    batched = _run(code, points, "-o", str(batched_out), "--batch-size", "2")

    assert whole.exit_code == 1, whole.output
    assert batched.exit_code == 1, batched.output
    # The error is the whole book's, word for word; the sample of the frame
    # beneath it is the batch the policy failed in, so it shows that policy.
    assert batched.output.split("📊")[0] == whole.output.split("📊")[0]
    assert 'band="Z"' in batched.output
    assert not batched_out.exists()


def test_batch_size_without_a_results_file_is_refused(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _PROJECTION)

    result = _run(code, points, "--batch-size", "2")

    assert result.exit_code == 2, result.output
    assert "--batch-size cuts the book for a results file" in " ".join(
        result.output.replace("│", " ").split()
    )


@pytest.mark.parametrize("value", ["0", "-3", "1.5", "big"])
def test_a_batch_size_that_is_not_one_is_refused(tmp_path: Path, value: str) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"

    result = _run(code, points, "-o", str(out), "--batch-size", value)

    assert result.exit_code == 2, result.output
    said = " ".join(result.output.replace("│", " ").split())
    assert f"{value!r} is not a batch size" in said
    assert not out.exists()


_DOUBLED = """
    def main(af):
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""


def test_a_failed_batch_leaves_no_temporary_file(tmp_path: Path) -> None:
    """A later batch's failure removes the half-written file and its temporary."""
    code, points = _files(tmp_path, _A_MISSING_BAND)
    out = tmp_path / "results.parquet"

    batched = _run(code, points, "-o", str(out), "--batch-size", "2")

    assert batched.exit_code == 1, batched.output
    assert _files_beside(out) == ["model-points.parquet", "model.py"]


def test_a_type_named_from_its_values_takes_the_held_route(tmp_path: Path) -> None:
    """A u64 column holding a value no i64 carries cannot be named before the end.

    The run then holds its batches and writes them once, as it always did,
    and the file is still the same at any batch size. Streamed, a manifest
    read off an empty frame would have named the column i64 and been wrong.
    """
    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(_DOUBLED))
    points = tmp_path / "model-points.parquet"
    _book().with_columns(
        pl.Series("units", [1, 2, 3, 4, 5, 6, 2**63 + 5], dtype=pl.UInt64)
    ).write_parquet(points)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    one_batch = _run(code, points, "-o", str(whole), "--batch-size", "100")
    batches = _run(code, points, "-o", str(batched), "--batch-size", "2")

    assert one_batch.exit_code == 0, one_batch.output
    assert batches.exit_code == 0, batches.output
    for result in (one_batch, batches):
        said = " ".join(result.output.split())
        assert "Saved without a manifest" in said
        assert "'units'" in said
    assert _sha256(batched) == _sha256(whole)
    assert pl.read_parquet(batched).schema["units"] == pl.UInt64
    assert not any(
        key.startswith("gaspatchio") for key in pl.read_parquet_metadata(batched)
    )


def test_the_held_route_is_taken_on_the_first_batch_before_anything_is_written(
    tmp_path: Path,
) -> None:
    from gaspatchio.cli import _ResultsDelivery
    from gaspatchio.runner import ModelRunConfig, run_model_in_batches

    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(_DOUBLED))
    points = tmp_path / "model-points.parquet"
    _book().with_columns(
        pl.Series("units", [1, 2, 3, 4, 5, 6, 2**63 + 5], dtype=pl.UInt64)
    ).write_parquet(points)
    out = tmp_path / "results.parquet"
    config = ModelRunConfig(
        directory=tmp_path, model_points_file=str(points), mode="optimize"
    )
    wide = _ResultsDelivery(out, book=points, told_id_column=None)
    narrow = _ResultsDelivery(
        tmp_path / "narrow.parquet", book=points, told_id_column=None
    )

    run_model_in_batches(config, batch_size=2, deliver=wide)
    _book().write_parquet(points)
    run_model_in_batches(config, batch_size=2, deliver=narrow)

    assert wide.held
    assert not narrow.held
    assert _files_beside(out) == ["model-points.parquet", "model.py"]
    narrow.abandon()


def test_auto_names_how_it_cut_the_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio import runner

    code, points = _files(tmp_path, _PROJECTION)
    whole = tmp_path / "whole.parquet"
    auto = tmp_path / "auto.parquet"
    monkeypatch.setattr(runner, "size_to_budget", lambda *_a, **_k: 3)

    told = _run(code, points, "-o", str(whole), "--batch-size", "100")
    cut = _run(code, points, "-o", str(auto))

    assert told.exit_code == 0, told.output
    assert cut.exit_code == 0, cut.output
    assert "Ran the 7-policy book in 3 batches of up to 3 policies." in " ".join(
        cut.output.split()
    )
    assert "Ran the" not in told.output
    assert _sha256(auto) == _sha256(whole)


def test_one_policy_too_large_for_the_budget_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gaspatchio.scenarios import _auto_batch

    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"
    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", lambda _fraction: 1)

    result = _run(code, points, "-o", str(out))

    assert result.exit_code == 1, result.output
    said = " ".join(result.output.split())
    assert "exceeds the memory budget" in said
    assert "Traceback" not in result.output
    assert not out.exists()
    assert _files_beside(out) == ["model-points.parquet", "model.py"]


# The guard refuses a rebuild over values the batch did not hold, and it
# judges them row by row: policies 1 to 4 keep their values, so the first
# two batches pass and the third is refused, after two were written.
_A_REBUILD_REFUSED_IN_A_LATER_BATCH = """
    import polars as pl

    from gaspatchio import ActuarialFrame


    def main(af):
        mp = af.collect()
        mp = mp.with_columns(
            pl.when(pl.col("policy_id") > 4)
            .then(pl.col("sum_assured") * 0.5)
            .otherwise(pl.col("sum_assured"))
            .alias("sum_assured")
        )
        af = ActuarialFrame(mp)
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""

# A figure of the rows main() is handed -- a count, here -- is a figure of
# the batch, not the book. Nothing reads across rows in the plan, and with
# batches of equal size every batch states the same model.
_A_COUNT_OF_THE_ROWS_IT_IS_HANDED = """
    def main(af):
        n = af.collect().height
        af.expense_pp = af.sum_assured * 0.0 + 14_000.0 / n
        return af
"""


def test_a_read_refused_after_batches_were_written_writes_the_book_once(
    tmp_path: Path,
) -> None:
    code, points = _files(tmp_path, _A_REBUILD_REFUSED_IN_A_LATER_BATCH)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    one_batch = _run(code, points, "-o", str(whole), "--batch-size", "100")
    batches = _run(code, points, "-o", str(batched), "--batch-size", "2")

    assert one_batch.exit_code == 0, one_batch.output
    assert batches.exit_code == 0, batches.output
    assert "so the 7-policy book ran as one batch" in " ".join(batches.output.split())
    assert pl.read_parquet(batched)["policy_id"].to_list() == [1, 2, 3, 4, 5, 6, 7]
    assert _sha256(batched) == _sha256(whole)


@pytest.mark.parametrize("batch_size", ["1", "2", "3"])
def test_a_figure_of_the_rows_main_is_handed_runs_the_book_whole(
    tmp_path: Path, batch_size: str
) -> None:
    code, points = _files(tmp_path, _A_COUNT_OF_THE_ROWS_IT_IS_HANDED)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    one_batch = _run(code, points, "-o", str(whole), "--batch-size", "100")
    batches = _run(code, points, "-o", str(batched), "--batch-size", batch_size)

    assert one_batch.exit_code == 0, one_batch.output
    assert batches.exit_code == 0, batches.output
    assert pl.read_parquet(whole)["expense_pp"].unique().to_list() == [2_000.0]
    assert "so the 7-policy book ran as one batch" in " ".join(batches.output.split())
    assert _sha256(batched) == _sha256(whole)


# A UInt64 column the model makes: the held route, with a manifest, since
# every value fits an i64.
_A_U64_THE_MODEL_MAKES = """
    import polars as pl


    def main(af):
        af.units = af.policy_id.polars_native().cast(pl.UInt64)
        return af
"""


def test_the_held_route_digests_the_whole_book(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _A_U64_THE_MODEL_MAKES)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    assert _run(code, points, "-o", str(whole), "--batch-size", "100").exit_code == 0
    assert _run(code, points, "-o", str(batched), "--batch-size", "2").exit_code == 0

    assert read_manifest(batched).inputs_digest == read_manifest(whole).inputs_digest
    assert _sha256(batched) == _sha256(whole)


# A rebuild over changed book values: refused in a batch, so the book runs
# whole, and its manifest digests the book as the audit does.
_A_REBUILD_OF_EVERY_POLICY = """
    import polars as pl

    from gaspatchio import ActuarialFrame


    def main(af):
        mp = af.collect()
        mp = mp.with_columns(pl.col("sum_assured") * 3.0)
        af = ActuarialFrame(mp)
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""


@pytest.mark.parametrize("batch_size", ["2", "auto"])
def test_a_book_that_ran_whole_keeps_the_audit_s_book_digest(
    tmp_path: Path, batch_size: str
) -> None:
    code, points = _files(tmp_path, _A_REBUILD_OF_EVERY_POLICY)
    audit = tmp_path / "audit.json"
    out = tmp_path / "results.parquet"
    exported = runner.invoke(
        app, ["audit", "export", str(code), str(points), "-o", str(audit)]
    )
    assert exported.exit_code == 0, exported.output
    assert _run(code, points, "-o", str(out), "--batch-size", batch_size).exit_code == 0

    import json

    stated = json.loads(audit.read_text())["book"]["digest"]
    assert read_manifest(out).inputs_digest == stated


_A_CATEGORY_THE_MODEL_MAKES = """
    import polars as pl


    def main(af):
        af.grade = af.band.polars_native().cast(pl.Categorical)
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""


def test_a_type_with_no_neutral_name_still_streams(tmp_path: Path) -> None:
    from gaspatchio.cli import _ResultsDelivery
    from gaspatchio.runner import ModelRunConfig, run_model_in_batches

    _, points = _files(tmp_path, _A_CATEGORY_THE_MODEL_MAKES)
    out = tmp_path / "results.parquet"
    config = ModelRunConfig(
        directory=tmp_path, model_points_file=str(points), mode="optimize"
    )
    delivery = _ResultsDelivery(out, book=points, told_id_column=None)

    run_model_in_batches(config, batch_size=2, deliver=delivery)

    assert not delivery.held
    delivery.abandon()


def test_a_stated_memory_limit_sizes_the_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A jail that hides the cgroup leaves the sizer reading the host's
    # memory, and it sizes batches the cap kills. --memory-limit states the
    # cap: the budget is half of it, less what the process already holds.
    import os

    from gaspatchio.scenarios import _auto_batch, _memory

    monkeypatch.delenv("GASPATCHIO_MEMORY_LIMIT", raising=False)
    monkeypatch.setattr(_memory, "effective_limit", lambda **_k: 64 * 1024**3)
    monkeypatch.setattr(_memory, "current_base_rss", lambda: 0)
    budgets: list[int] = []
    budget = _auto_batch.memory_budget_bytes

    def recorded(fraction: float) -> int:
        budgets.append(budget(fraction))
        return budgets[-1]

    monkeypatch.setattr(_auto_batch, "memory_budget_bytes", recorded)
    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"

    ran = _run(code, points, "-o", str(out), "--memory-limit", "64M")

    assert ran.exit_code == 0, ran.output
    assert budgets
    assert set(budgets) == {32 * 1024**2}
    assert pl.read_parquet(out).height == 7
    assert "GASPATCHIO_MEMORY_LIMIT" not in os.environ


def test_a_memory_limit_without_a_results_file_is_refused(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _PROJECTION)

    ran = _run(code, points, "--memory-limit", "4G")

    assert ran.exit_code != 0
    assert "give -o FILE" in " ".join(ran.output.replace("│", " ").split())


def test_a_memory_limit_with_no_one_meaning_is_refused(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"

    ran = _run(code, points, "-o", str(out), "--memory-limit", "16GB")

    assert ran.exit_code != 0
    assert "16G is the cap" in " ".join(ran.output.replace("│", " ").split())
    assert not out.exists()


def test_a_stated_limit_in_the_environment_with_no_one_meaning_names_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GASPATCHIO_MEMORY_LIMIT", "16GB")
    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"

    ran = _run(code, points, "-o", str(out))

    said = " ".join(ran.output.replace("│", " ").split())
    assert ran.exit_code != 0
    assert "GASPATCHIO_MEMORY_LIMIT='16GB' is not a memory limit" in said
    assert "Traceback" not in said
    assert not out.exists()


@pytest.mark.parametrize("option", [("--memory-limit", "4G"), ("--batch-size", "2")])
def test_a_batch_option_beside_every_node_is_refused(
    tmp_path: Path, option: tuple[str, str]
) -> None:
    # --every-node runs the book whole: a limit or a size beside it would be
    # silently ignored, and a stated limit is there to keep a run alive.
    code, points = _files(tmp_path, _PROJECTION)
    out = tmp_path / "results.parquet"

    ran = _run(code, points, "-o", str(out), "--every-node", *option)

    said = " ".join(ran.output.replace("│", " ").split())
    assert ran.exit_code != 0
    assert f"{option[0]} sizes batches, and --every-node runs the book whole" in said
    assert not out.exists()


def test_a_rehearsal_writes_nothing_and_keeps_nothing(tmp_path: Path) -> None:
    # The auto sizer times what handing a batch on costs by rehearsing a
    # seed's rows, which are not the book's: nothing of them may reach the
    # file, and the delivery must be as it was before.
    from gaspatchio.cli import _ResultsDelivery

    _, points = _files(tmp_path, _DOUBLED)
    out = tmp_path / "results.parquet"
    delivery = _ResultsDelivery(out, book=points, told_id_column=None)

    delivery.rehearse(_book().with_columns(doubled=pl.col("sum_assured") * 2))

    assert _files_beside(out) == ["model-points.parquet", "model.py"]
    assert not delivery.held
    delivery.abandon()


def test_a_fold_s_rehearsal_folds_nothing_into_its_totals() -> None:
    from gaspatchio.scenarios import parse_aggregations
    from gaspatchio.scenarios._aggregated import (
        FoldingTheBatches,
        _extract_outputs,
        _fold_batch,
    )

    spec = [{"kind": "Sum", "alias": "total", "column": "sum_assured"}]
    fresh = FoldingTheBatches(parse_aggregations(spec))
    rehearsed = FoldingTheBatches(parse_aggregations(spec))

    rehearsed.rehearse(_book())
    totals = []
    for folding in (fresh, rehearsed):
        state = (folding._aliases, folding._aggregations, folding._accumulators)  # noqa: SLF001 -- the fold's own state
        _fold_batch(_book(), state[1], state[2])
        totals.append(_extract_outputs(*state))

    assert totals[1] == totals[0]


def test_a_rehearsal_writes_through_the_file_s_own_writer_and_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Encoding into memory left out Polars' write to a path, about seven
    # times the encode on a local disk, and spiked at about 2.4 times the
    # seed's frame outside the writer's reserved rows. A rehearsal now runs
    # the file's own writer, a row group at a time, onto a scratch file
    # beside the destination, and removes it.
    # The grade's trial batches run the same rehearsal (ruled 2026-11-22), so it lives
    # beside the file's writer.
    from gaspatchio import _results_file
    from gaspatchio.cli import _ResultsDelivery

    _, points = _files(tmp_path, _DOUBLED)
    out = tmp_path / "results.parquet"
    written: list[Path] = []

    class Recording(_results_file.ResultsFile):
        def finish(self, metadata: dict[str, str]) -> None:
            super().finish(metadata)
            written.append(self._path)

    monkeypatch.setattr(_results_file, "ResultsFile", Recording)
    delivery = _ResultsDelivery(out, book=points, told_id_column=None)

    delivery.rehearse(_book())

    assert len(written) == 1
    assert written[0].parent == out.parent
    assert not written[0].exists()
    assert _files_beside(out) == ["model-points.parquet", "model.py"]


def test_an_auto_run_leaves_only_its_results_beside_them(tmp_path: Path) -> None:
    code = tmp_path / "model.py"
    code.write_text(textwrap.dedent(_DOUBLED))
    points = tmp_path / "model-points.parquet"
    pl.DataFrame(
        {"policy_id": list(range(1, 1_001)), "sum_assured": [1_000.0] * 1_000}
    ).write_parquet(points)
    auto = tmp_path / "auto.parquet"
    whole = tmp_path / "whole.parquet"

    ran = _run(code, points, "-o", str(auto), "--batch-size", "auto")
    once = _run(code, points, "-o", str(whole), "--batch-size", "100000")

    assert ran.exit_code == 0, ran.output
    assert once.exit_code == 0, once.output
    assert _sha256(auto) == _sha256(whole)
    assert _files_beside(auto) == [
        "auto.parquet",
        "model-points.parquet",
        "model.py",
        "whole.parquet",
    ]


def test_both_deliveries_are_batch_deliveries(tmp_path: Path) -> None:
    # The protocol is checked at run time, so a delivery missing one of its
    # methods would quietly be handed batches as a plain callable is.
    from gaspatchio.cli import _ResultsDelivery
    from gaspatchio.runner import BatchDelivery
    from gaspatchio.scenarios import parse_aggregations
    from gaspatchio.scenarios._aggregated import FoldingTheBatches

    spec = [{"kind": "Sum", "alias": "total", "column": "sum_assured"}]

    assert isinstance(FoldingTheBatches(parse_aggregations(spec)), BatchDelivery)
    assert isinstance(
        _ResultsDelivery(
            tmp_path / "r.parquet", book=tmp_path / "b.parquet", told_id_column=None
        ),
        BatchDelivery,
    )
