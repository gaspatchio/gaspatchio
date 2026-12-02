# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The idiom theme: the code a reviewer of the model would ask to have changed.

Two rules in 1.0.0 (decided 2026-11-20), read from the model's source and the
local modules it imports, never by running it. I1 is a step the engine cannot
see into, so the record cannot say what made those numbers. I2 is a loop over
data where a column expression belongs, unless the loop is a recursion the
engine has no primitive for.
"""

from __future__ import annotations

from textwrap import dedent
from typing import TYPE_CHECKING

from gaspatchio.grading._idiom import idiom_findings, scan_the_idiom

if TYPE_CHECKING:
    from pathlib import Path


def _found(tmp_path: Path, source: str, **modules: str) -> list[tuple[str, str, int]]:
    (tmp_path / "model.py").write_text(dedent(source))
    for name, text in modules.items():
        (tmp_path / f"{name}.py").write_text(dedent(text))
    return [
        (one.code, one.file, one.line) for one in idiom_findings(tmp_path / "model.py")
    ]


# --- I2: a loop over data ---------------------------------------------------


def test_a_recursion_swept_by_hand_is_a_loop_over_data(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            af.av = af.month * 0.0
            for _ in range(12):
                af.av = af.av.projection.previous_period() * 1.01 + af.premium
            return af
        """,
    )

    assert found == [("I2", "model.py", 4)]


def test_iter_rows_and_to_list_are_loops_over_data(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        def main(af, frame):
            for row in frame.iter_rows():
                pass
            for status in frame["smoker"].to_list():
                setattr(af, "is_" + status, af.premium)
            return af
        """,
    )

    assert found == [("I2", "model.py", 3), ("I2", "model.py", 5)]


def test_a_loop_over_names_is_not_a_loop_over_data(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            for name in ("a", "b"):
                setattr(af, name + "_x", af.premium * 2)
            return af
        """,
    )

    assert found == []


def test_a_coupled_recursion_is_skipped(tmp_path: Path) -> None:
    # Two states each reading the other's previous period: accumulate cannot
    # write it, so a reviewer has nothing to ask for (1.1.0 friction).
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.fund = af.fund.projection.previous_period() - af.loan * 0.1
                af["loan"] = af.loan.projection.previous_period() + af.fund * 0.05
            return af
        """,
    )

    assert found == []


def test_two_columns_that_do_not_read_each_other_are_not_coupled(
    tmp_path: Path,
) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.av = af.av.projection.previous_period() + af.rate
                af.other = af.other.projection.previous_period() + af.rate
            return af
        """,
    )

    assert found == [("I2", "model.py", 3)]


def test_one_recursion_through_a_named_previous_period_is_a_loop_over_data(
    tmp_path: Path,
) -> None:
    # A column holding the previous period is not a second state: the loop is
    # one column's recursion, and accumulate writes it.
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.av_prev = af.av.projection.previous_period()
                af.av = af.av_prev * 1.01 + af.premium
            return af
        """,
    )

    assert found == [("I2", "model.py", 3)]


def test_the_loop_finding_names_the_unstable_step_as_the_exception(
    tmp_path: Path,
) -> None:
    """I2 says when accumulate is not the answer, so it does not contradict the skills.

    At an explicit Euler step whose multiplier passes -1, accumulate's
    multiply-then-add order parts from the sheet's by percent late on, and the
    reconciliation skill sends the agent to a sweep in the sheet's own order
    (ruled 2026-11-27). The finding still counts that sweep, and says the one
    case where it is the loop the skills ask for.
    """
    (tmp_path / "model.py").write_text(
        dedent(
            """
            def main(af):
                for _ in range(12):
                    prior = af.x.projection.previous_period()
                    af.x = prior + af.h * (af.c - af.mu * prior)
                return af
            """
        )
    )

    (finding,) = idiom_findings(tmp_path / "model.py")

    assert finding.code == "I2"
    assert "projection.accumulate" in finding.message
    assert "unstable step" in finding.message
    assert "in the sheet's own order" in finding.message


def test_one_recursion_through_two_helper_columns_is_a_loop_over_data(
    tmp_path: Path,
) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.av_prev = af.av.projection.previous_period()
                af.growth = af.av_prev * 0.01
                af.av = af.av_prev + af.growth + af.premium
            return af
        """,
    )

    assert found == [("I2", "model.py", 3)]


def test_a_one_way_chain_of_states_is_a_loop_over_data(tmp_path: Path) -> None:
    # sick reads healthy, healthy never reads sick: one accumulate per state,
    # healthy first.
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.healthy = af.healthy.projection.previous_period() * 0.99
                af.sick = (
                    af.sick.projection.previous_period() * 0.9
                    + af.healthy.projection.previous_period() * 0.01
                )
            return af
        """,
    )

    assert found == [("I2", "model.py", 3)]


def test_states_coupled_through_named_previous_periods_are_skipped(
    tmp_path: Path,
) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.fund_prev = af.fund.projection.previous_period()
                af.loan_prev = af.loan.projection.previous_period()
                af.fund = af.fund_prev - af.loan_prev * 0.1
                af.loan = af.loan_prev + af.fund_prev * 0.05
            return af
        """,
    )

    assert found == []


def test_states_reading_only_each_other_s_previous_period_are_skipped(
    tmp_path: Path,
) -> None:
    # a[t] = 0.5 b[t-1], b[t] = a[t-1] + 1: neither is one column's recursion.
    found = _found(
        tmp_path,
        """
        def main(af):
            for _ in range(12):
                af.a = af.b.projection.previous_period() * 0.5
                af.b = af.a.projection.previous_period() + 1.0
            return af
        """,
    )

    assert found == []


def test_a_cycle_over_state_names_from_a_list_is_skipped(tmp_path: Path) -> None:
    # Each state is named by the loop over a list of names, and reads the
    # others: a multi-state sweep, so not a one-column recursion.
    found = _found(
        tmp_path,
        """
        STATES = ["healthy", "sick", "dead"]

        def main(af):
            for _ in range(12):
                for name in STATES:
                    others = [af[other] for other in STATES if other != name]
                    af[name] = (
                        af[name].projection.previous_period()
                        + 0.01 * (others[0] + others[1])
                    )
            return af
        """,
    )

    assert found == []


def test_a_floored_recursion_is_skipped(tmp_path: Path) -> None:
    for floor in ("x.clip(lower_bound=0)", "max(x, 0)", "pl.max_horizontal(x, 0)"):
        found = _found(
            tmp_path,
            f"""
            def main(af):
                for _ in range(12):
                    x = af.av.projection.previous_period() + af.premium
                    af.av = {floor}
                return af
            """,
        )

        assert found == [], floor


def test_a_loop_in_an_imported_local_module_is_found_there(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        from recursion import sweep

        def main(af):
            return sweep(af)
        """,
        recursion="""
        def sweep(af):
            for _ in range(12):
                af.av = af.av.projection.previous_period() + af.premium
            return af
        """,
    )

    assert found == [("I2", "recursion.py", 3)]


# --- I1: a step the engine cannot see into ---------------------------------


def test_each_opaque_call_is_a_step_the_engine_cannot_see_into(
    tmp_path: Path,
) -> None:
    found = _found(
        tmp_path,
        """
        import polars as pl

        def main(af):
            af.a = af.x.map_elements(lambda v: v * 2)
            af.b = af.x.polars_native().map_batches(lambda s: s * 2)
            af.c = af.x.polars_native().rolling_map(sum, window_size=2)
            af.d = pl.map_batches([pl.col("x")], lambda s: s[0])
            return af
        """,
    )

    assert found == [
        ("I1", "model.py", 5),
        ("I1", "model.py", 6),
        ("I1", "model.py", 7),
        ("I1", "model.py", 8),
    ]


def test_an_opaque_step_over_several_columns_names_the_missing_primitive(
    tmp_path: Path,
) -> None:
    (tmp_path / "model.py").write_text(
        dedent(
            """
            import polars as pl

            def kernel(series):
                for k in range(len(series[0])):
                    pass
                return series[0]

            def main(af):
                af.both = pl.map_batches([pl.col("fund"), pl.col("loan")], kernel)
                return af
            """
        )
    )

    found = idiom_findings(tmp_path / "model.py")

    # One cause, one finding: the kernel's own loop is I1's, not I2's.
    assert [(one.code, one.line) for one in found] == [("I1", 10)]
    assert "no coupled-recursion primitive" in found[0].message


def test_expressions_only_have_no_finding(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            af.claims = af.sum_assured * af.mort_rate
            af.av = af.claims.projection.accumulate(initial=0.0, multiplier=1.01)
            return af
        """,
    )

    assert found == []


def test_a_module_that_does_not_parse_is_skipped_not_fatal(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        import helper

        def main(af):
            return af
        """,
        helper="def broken(:\n",
    )

    assert found == []


# --- the branch's review ------------------------------------------------------


def test_a_module_outside_the_model_s_directory_is_not_read(tmp_path: Path) -> None:
    # A symlinked helper, or a relative import above the model, resolves
    # outside it: the scan reads only the model's own files, and says so.
    model = tmp_path / "model"
    shared = tmp_path / "shared"
    model.mkdir()
    shared.mkdir()
    (shared / "helpers.py").write_text(
        "def f(af):\n    for _ in range(3):\n        pass\n"
    )
    (model / "helpers.py").symlink_to(shared / "helpers.py")
    (model / "model.py").write_text(
        "import helpers\nfrom .. import shared\n\ndef main(af):\n    return af\n"
    )

    scan = scan_the_idiom(model / "model.py")

    assert scan.findings == []
    assert ("helpers.py", "outside the model's directory") in scan.not_read


def test_an_entry_that_does_not_parse_is_not_checked(tmp_path: Path) -> None:
    (tmp_path / "model.py").write_text("def main(af:\n")

    scan = scan_the_idiom(tmp_path / "model.py")

    assert scan.findings == []
    assert scan.entry_unread is not None
    assert "does not parse" in scan.entry_unread
    assert "line 1" in scan.entry_unread


def test_a_local_module_that_does_not_parse_is_named(tmp_path: Path) -> None:
    (tmp_path / "model.py").write_text(
        "import helper\n\ndef main(af):\n    return af\n"
    )
    (tmp_path / "helper.py").write_text("def broken(:\n")

    scan = scan_the_idiom(tmp_path / "model.py")

    assert [file for file, _ in scan.not_read] == ["helper.py"]


def test_coupled_states_named_at_run_time_are_skipped(tmp_path: Path) -> None:
    # Multi-state models name each state's column as they go, and read the
    # others by pl.col or a built key: coupling the scan cannot rule out is
    # not called a one-column recursion.
    found = _found(
        tmp_path,
        """
        import polars as pl

        def main(af):
            for t in range(1, 12):
                for s in range(3):
                    af[f"p{s}_at_{t}"] = af[f"p{(s + 1) % 3}_at_{t - 1}"] * 0.9
            for t in range(12):
                af.history = af.history.projection.previous_period() + pl.col("state")
                af.state = af.history * 0.5
            return af
        """,
    )

    assert found == []


def test_a_loop_that_only_names_columns_is_not_a_loop_over_data(
    tmp_path: Path,
) -> None:
    found = _found(
        tmp_path,
        """
        def main(af):
            for s in range(4):
                af[f"p{s}"] = af.premium * 0.25
            return af
        """,
    )

    assert found == []


def test_a_loop_indexing_by_its_count_is_a_loop_over_data(tmp_path: Path) -> None:
    found = _found(
        tmp_path,
        """
        def main(af, rates):
            total = 0.0
            for i in range(len(rates)):
                total = total + rates[i - 1] * 2
            af.total = af.premium * total
            return af
        """,
    )

    assert found == [("I2", "model.py", 4)]


def test_the_opaque_step_s_sentence_promises_no_version_and_guesses_no_recursion(
    tmp_path: Path,
) -> None:
    (tmp_path / "model.py").write_text(
        "import polars as pl\n\ndef main(af):\n"
        "    af.s = pl.map_batches([pl.col('a'), pl.col('b')], lambda s: s[0] + s[1])\n"
        "    return af\n"
    )

    (finding,) = idiom_findings(tmp_path / "model.py")

    assert "1.1" not in finding.message
    assert "if it steps several" in finding.message
    assert "no coupled-recursion primitive" in finding.message
