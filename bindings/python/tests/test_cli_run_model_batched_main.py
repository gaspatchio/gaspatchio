# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A batched ``run -o`` hands ``main()`` batches, and never the whole book.

A model built from a workbook can work eagerly inside ``main()`` -- a sweep
down the sheet that materializes every few periods -- and handed every policy
at once it spends the whole book's memory before the first batch is written.
The file's manifest is stated from the first batch's frame instead, with the
book digested over every policy; a model whose calculation changes with the
rows it is handed runs the book whole, and says so.
"""

from __future__ import annotations

import textwrap
from typing import TYPE_CHECKING

from gaspatchio.engines.protocol import read_manifest
from tests.test_cli_run_model_batched import _PROJECTION, _files, _run

if TYPE_CHECKING:
    from pathlib import Path

_REFUSES_THE_WHOLE_BOOK = """
    def main(af):
        if af.collect().height > 3:
            raise RuntimeError("handed the whole book")
        af.doubled_sum_assured = af.sum_assured * 2.0
        return af
"""

_DEPENDS_ON_ITS_ROWS = """
    def main(af):
        if af.collect().height == 3:
            af.loaded = af.sum_assured * 2.0
        else:
            af.loaded = af.sum_assured * 3.0 + 1.0
        return af
"""


def _said(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


def test_a_batched_run_never_hands_main_the_whole_book(tmp_path: Path) -> None:
    code, points = _files(tmp_path, _REFUSES_THE_WHOLE_BOOK)
    out = tmp_path / "results.parquet"

    result = _run(code, points, "-o", str(out), "--batch-size", "3")

    assert result.exit_code == 0, result.output
    assert out.exists()
    assert "handed the whole book" not in result.output


def test_the_manifest_names_the_whole_book_not_the_first_batch(
    tmp_path: Path,
) -> None:
    code, points = _files(tmp_path, _PROJECTION)
    whole = tmp_path / "whole.parquet"
    batched = tmp_path / "batched.parquet"

    assert _run(code, points, "-o", str(whole), "--batch-size", "100").exit_code == 0
    assert _run(code, points, "-o", str(batched), "--batch-size", "2").exit_code == 0

    assert read_manifest(batched).inputs_digest == read_manifest(whole).inputs_digest


def test_a_model_whose_calculation_depends_on_its_rows_runs_the_book_whole(
    tmp_path: Path,
) -> None:
    code, points = _files(tmp_path, textwrap.dedent(_DEPENDS_ON_ITS_ROWS))
    whole = tmp_path / "whole.parquet"
    out = tmp_path / "results.parquet"

    assert _run(code, points, "-o", str(whole), "--batch-size", "100").exit_code == 0
    result = _run(code, points, "-o", str(out), "--batch-size", "3")

    assert result.exit_code == 0, result.output
    said = _said(result.output)
    assert "states a different calculation" in said
    assert "so the 7-policy book ran as one batch" in said
    assert (
        read_manifest(out).graph_fingerprint == read_manifest(whole).graph_fingerprint
    )
    assert out.read_bytes() == whole.read_bytes()
