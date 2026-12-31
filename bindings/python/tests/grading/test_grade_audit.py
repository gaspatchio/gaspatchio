# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio grade --audit``: the four audit checks, run in process.

The grade exports the model's audit file as ``gspio audit export --profile
executable --results`` writes it, twice, and reads the four checks off
``validate_artifact``, ``verify_artifact`` and ``diff_artifacts``. It holds
no copy of any check.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from textwrap import dedent

import polars as pl
import pytest
from typer.testing import CliRunner

from gaspatchio.cli import app
from gaspatchio.frame.graph import (
    REPORT_VERSION,
    SCHEMA_ID,
    VERIFICATION_REPORT_VERSION,
    Check,
    Finding,
    ValidationReport,
    VerificationReport,
)
from gaspatchio.frame.graph.diff import diff_artifacts
from gaspatchio.frame.graph.validate import _A_LEAF_HAS_NONE, _AN_INJECTION_HAS_NONE
from gaspatchio.grading import _audit, write_expected_table
from gaspatchio.grading._audit import (
    audit_the_model,
    check_files,
    check_sealed,
    check_sources,
    export_the_run,
)
from gaspatchio.grading._report import Finding as GradeFinding

runner = CliRunner()

_FIXTURES = Path(__file__).parent / "fixtures"


def _a_case(tmp_path: Path, name: str) -> Path:
    """Copy one fixture case into ``tmp_path`` and return its folder."""
    case = tmp_path / "case"
    shutil.copytree(_FIXTURES / name, case)
    return case


def test_the_grades_export_is_the_export_commands(tmp_path: Path) -> None:
    case = _a_case(tmp_path, "increment-1/01-clean")
    model, data = case / "model.py", case / "policy_data.parquet"
    document = export_the_run(
        model, data, results=tmp_path / "r1.parquet", output=tmp_path / "a1.json"
    )
    ran = runner.invoke(
        app,
        [
            "audit",
            "export",
            str(model),
            str(data),
            "--profile",
            "executable",
            "--results",
            str(tmp_path / "r2.parquet"),
            "-o",
            str(tmp_path / "a2.json"),
        ],
    )
    assert ran.exit_code == 0, ran.output
    report = diff_artifacts(json.loads((tmp_path / "a2.json").read_text()), document)
    assert not report.drift
    assert report.source is None
    before, after = report.compared
    assert before.graph_fingerprint == after.graph_fingerprint


def _validated(*findings: Finding) -> ValidationReport:
    return ValidationReport(
        report_version=REPORT_VERSION,
        schema=SCHEMA_ID,
        sections=("schema", "semantic"),
        findings=findings,
    )


def _verified(*checks: Check) -> VerificationReport:
    return VerificationReport(
        report_version=VERIFICATION_REPORT_VERSION,
        graph_fingerprint="sha256:00",
        document_digest="sha256:00",
        checks=checks,
    )


def _agree(name: str, against: str = "") -> Check:
    return Check(name=name, against=against or name, outcome="agree", detail="")


_FILES_AGREE = tuple(
    _agree(name) for name in ("results", "book", "source_sha", "modules")
)


def test_the_leaf_remark_is_set_aside() -> None:
    leaf = Finding(
        section="semantic",
        severity="warning",
        where="envelope",
        message=f"5 of 7 nodes were read: {_A_LEAF_HAS_NONE[0]}.",
    )
    assert check_sealed(_validated(leaf), _validated()).outcome == "passed"


def test_a_deep_warning_is_not_checked() -> None:
    stood_in = Finding(
        section="semantic",
        severity="warning",
        where="assumptions[name=mortality]",
        message="The payload of mortality was stood in for size.",
    )
    check = check_sealed(_validated(stood_in), _validated())
    assert check.outcome == "not_checked"
    assert "stood in for size" in (check.detail or "")


def test_a_deep_error_fails() -> None:
    edited = Finding(
        section="semantic",
        severity="error",
        where="reserve@1",
        message="reserve@1 recomputes to another local_fingerprint.",
    )
    check = check_sealed(_validated(edited), _validated())
    assert check.outcome == "failed"
    assert check.where == "reserve@1"


def test_not_asked_is_not_passed() -> None:
    report = _verified(
        Check(
            name="holes", against="holes", outcome="not_asked", detail="nothing given"
        ),
        _agree("graph", "graph_fingerprint"),
    )
    assert check_sources(report, None).outcome == "not_checked"


def _a_table(name: str, *, source_file: str | None) -> dict[str, object]:
    entry: dict[str, object] = {"kind": "table", "name": name}
    if source_file is not None:
        entry["source_file"] = source_file
    return entry


def test_a_table_built_from_a_frame_passes_where_the_graph_agrees() -> None:
    document = {"assumptions": [_a_table("lapse", source_file=None)]}
    unasked = Check(
        name="assumptions",
        against="assumptions[name=lapse].fingerprint",
        outcome="not_asked",
        detail="handed it a frame rather than a file's path",
    )
    graph = _agree("graph", "graph_fingerprint")
    assert check_files(_verified(*_FILES_AGREE, graph, unasked), document).outcome == (
        "passed"
    )
    held_open = Check(
        name="graph", against="graph_fingerprint", outcome="indeterminate", detail=""
    )
    assert check_files(
        _verified(*_FILES_AGREE, held_open, unasked), document
    ).outcome == ("not_checked")


def test_a_table_given_by_path_and_not_found_is_named() -> None:
    document = {
        "assumptions": [_a_table("fee_rates", source_file="tables/fee_rates.parquet")]
    }
    missing = Check(
        name="assumptions",
        against="assumptions[name=fee_rates].fingerprint",
        outcome="indeterminate",
        detail="Table fee_rates was not found",
    )
    graph = _agree("graph", "graph_fingerprint")
    check = check_files(_verified(*_FILES_AGREE, graph, missing), document)
    assert check.outcome == "not_checked"
    assert check.where == "fee_rates"


def test_results_that_disagree_fail_files() -> None:
    edited = Check(name="results", against="results", outcome="disagree", detail="x")
    report = _verified(edited, *_FILES_AGREE[1:], _agree("graph"))
    check = check_files(report, {"assumptions": []})
    assert check.outcome == "failed"
    assert check.where == "results"


def test_sources_points_at_the_idiom_line() -> None:
    opaque = Check(
        name="graph",
        against="graph_fingerprint",
        outcome="indeterminate",
        detail="hands the engine a Python function",
    )
    idiom = (
        GradeFinding(
            code="I1",
            name="opaque-step",
            decides=False,
            where="model.py:12",
            message="map_elements",
            theme="idiom",
        ),
    )
    check = check_sources(_verified(_agree("holes"), opaque), idiom)
    assert check.outcome == "not_checked"
    assert check.where == "model.py:12"


_RANDOM = """
    import numpy as np


    def main(af):
        af.noise = af.sum_assured * float(np.random.default_rng().random())
        return af
"""


def _a_model(tmp_path: Path, source: str) -> tuple[Path, Path]:
    model = tmp_path / "model.py"
    model.write_text(dedent(source))
    data = tmp_path / "policy_data.parquet"
    pl.DataFrame(
        {"policy_id": [1, 2, 3], "sum_assured": [100.0, 200.0, 300.0]}
    ).write_parquet(data)
    return model, data


def test_audit_the_model_passes_a_plain_model(tmp_path: Path) -> None:
    case = _a_case(tmp_path, "increment-1/01-clean")
    facts = audit_the_model(
        case / "model.py", case / "policy_data.parquet", folders=[case], idiom=None
    )
    assert [check.outcome for check in facts.checks] == ["passed"] * 4, facts.checks
    assert [check.name for check in facts.checks] == [
        "sealed",
        "files",
        "sources",
        "repeat",
    ]
    assert facts.seconds > 0


_HANDED_OVER_REMARK = Finding(
    section="semantic",
    severity="warning",
    where="envelope",
    message=f"2 of 7 nodes were read: {_AN_INJECTION_HAS_NONE[0]}.",
)


def test_values_handed_over_pass_where_the_graph_agrees_and_are_counted() -> None:
    check = check_sealed(
        _validated(_HANDED_OVER_REMARK), _validated(), handed_over=2, graph_agrees=True
    )
    assert check.outcome == "passed"
    assert check.detail == (
        "2 columns of values handed over at a line, tied by the graph rebuild"
    )


def test_values_handed_over_wait_on_check_3_where_the_graph_does_not() -> None:
    check = check_sealed(
        _validated(_HANDED_OVER_REMARK), _validated(), handed_over=2, graph_agrees=False
    )
    assert check.outcome == "not_checked"
    assert check.because == 3
    assert "2 columns of values" in (check.detail or "")


def test_the_remark_is_not_set_aside_where_no_column_is_counted() -> None:
    # The remark and the count are read apart: where they disagree, nothing
    # says what a pass would rest on.
    check = check_sealed(
        _validated(_HANDED_OVER_REMARK), _validated(), handed_over=0, graph_agrees=True
    )
    assert check.outcome == "not_checked"


def test_an_altered_record_fails_beside_values_handed_over() -> None:
    edited = Finding(
        section="semantic",
        severity="error",
        where="reserve@1",
        message="reserve@1 recomputes to another local_fingerprint.",
    )
    for agrees in (True, False):
        check = check_sealed(
            _validated(_HANDED_OVER_REMARK, edited),
            _validated(),
            handed_over=2,
            graph_agrees=agrees,
        )
        assert check.outcome == "failed"
        assert check.where == "reserve@1"


_OUT_AND_BACK = """
    import numpy as np
    import polars as pl

    from gaspatchio import ActuarialFrame


    def main(af):
        af.loaded = af.sum_assured * 1.1
        values = af.collect()
        draw = np.random.default_rng({seed}).normal(size=values.height)
        values = values.with_columns(pl.Series("shock", draw))
        af = ActuarialFrame(values, continue_from=af)
        af.claims = af.loaded * af.shock
        return af
"""

_A_SERIES_ASSIGNED = """
    import numpy as np
    import polars as pl


    def main(af):
        af.shock = pl.Series(np.random.default_rng(7).normal(size=3))
        af.claims = af.sum_assured * af.shock
        return af
"""

_REGROUPED = """
    import polars as pl

    from gaspatchio import ActuarialFrame


    def main(af):
        af.loaded = af.sum_assured * 1.1
        values = af.collect()
        grouped = values.group_by(
            pl.col("policy_id") > 1, maintain_order=True
        ).agg(pl.col("sum_assured", "loaded").sum())
        grouped = grouped.with_columns(pl.Series("policy_id", [1, 2]))
        af = ActuarialFrame(grouped, continue_from=af)
        af.claims = af.loaded * 0.5
        return af
"""


def test_a_seeded_draw_that_comes_back_passes_and_is_said(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _OUT_AND_BACK.format(seed=7))
    ran = runner.invoke(app, ["grade", str(model), str(data), "--audit"])
    assert (
        "4 of 4 checks · no table recorded · 1 column of values handed over at a "
        "line, tied by the graph rebuild"
    ) in ran.stdout, ran.output


def test_a_series_assigned_passes_and_is_said(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _A_SERIES_ASSIGNED)
    facts = audit_the_model(model, data, folders=[tmp_path], idiom=None)
    assert [check.outcome for check in facts.checks] == ["passed"] * 4, facts.checks
    assert (facts.checks[0].detail or "").startswith("1 column of values")


def test_an_unseeded_draw_is_named_by_check_3(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _OUT_AND_BACK.format(seed=""))
    facts = audit_the_model(model, data, folders=[tmp_path], idiom=None)
    sealed, _, sources, _ = facts.checks
    assert (sealed.outcome, sealed.because) == ("not_checked", 3), facts.checks
    assert sources.outcome == "failed"
    ran = runner.invoke(app, ["grade", str(model), str(data), "--audit"])
    assert ran.stdout.startswith("NO  audit check 3 (sources) failed"), ran.output


def test_a_change_of_rows_outside_comes_back_as_values(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _REGROUPED)
    facts = audit_the_model(model, data, folders=[tmp_path], idiom=None)
    assert [check.outcome for check in facts.checks] == ["passed"] * 4, facts.checks
    assert (facts.checks[0].detail or "").startswith("3 columns of values")


def test_a_second_run_that_drifts_fails(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _RANDOM)
    facts = audit_the_model(model, data, folders=[tmp_path], idiom=None)
    repeat = facts.checks[3]
    # The draw is a literal in noise's formula, so the second run's record
    # has another calculation, and the check names the column.
    assert repeat.outcome == "failed", facts.checks
    assert repeat.where == "noise"


def _no_memory(*_args: object, **_kwargs: object) -> dict[str, object]:
    raise MemoryError


@pytest.fixture
def a_tmpdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the temporary folders at one the test can look inside."""
    folder = tmp_path / "t"
    folder.mkdir()
    monkeypatch.setenv("TMPDIR", str(folder))
    monkeypatch.setattr("tempfile.tempdir", None)
    return folder


def test_a_model_that_raises_is_not_checked_four_times(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, a_tmpdir: Path
) -> None:
    model, data = _a_model(tmp_path, _RANDOM)
    monkeypatch.setattr(_audit, "export_the_run", _no_memory)
    facts = audit_the_model(model, data, folders=[tmp_path], idiom=None)
    assert [check.outcome for check in facts.checks] == ["not_checked"] * 4
    assert "MemoryError" in (facts.reason or "")
    assert not list(a_tmpdir.iterdir())


def test_the_temporary_folder_is_removed(tmp_path: Path, a_tmpdir: Path) -> None:
    model, data = _a_model(tmp_path, _RANDOM)
    audit_the_model(model, data, folders=[tmp_path], idiom=None)
    assert not list(a_tmpdir.iterdir())


# --- the command: --audit, --assumptions and --only audit -----------------


def _grade(*args: str) -> tuple[int, dict[str, object], str]:
    """Run ``gspio grade ... --json``; return the exit, the document and stderr."""
    ran = runner.invoke(app, ["grade", *args, "--json"])
    document = json.loads(ran.stdout) if ran.stdout.strip() else {}
    return ran.exit_code, document, ran.stderr


def _codes(document: dict[str, object], theme: str) -> list[str]:
    return [
        f"{one['code']} {one['name']}"
        for one in document["findings"]  # type: ignore[union-attr]
        if one["theme"] == theme  # type: ignore[index]
    ]


def _idiom_case(tmp_path: Path, name: str) -> tuple[str, str, str]:
    case = _a_case(tmp_path, f"idiom-2/{name}")
    return (
        str(case / "model.py"),
        str(case / "policy_data.parquet"),
        str(case / "expected.parquet"),
    )


def test_the_audit_line_without_audit_says_how_to_ask(tmp_path: Path) -> None:
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    ran = runner.invoke(app, ["grade", model, data, "--expected", expected])
    assert "audit    not checked     not asked for (--audit)" in ran.stdout
    _, document, _ = _grade(model, data, "--expected", expected)
    assert document["themes"]["audit"]["status"] == "not_checked"  # type: ignore[index]


def test_audit_passes_on_a_plain_model(tmp_path: Path) -> None:
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    ran = runner.invoke(app, ["grade", model, data, "--expected", expected, "--audit"])
    assert ran.exit_code == 0, ran.output
    assert "audit    passed          4 of 4 checks" in ran.stdout
    _, document, _ = _grade(model, data, "--expected", expected, "--audit")
    audit = document["themes"]["audit"]  # type: ignore[index]
    assert audit["status"] == "passed"
    assert [one["outcome"] for one in audit["checks"]] == ["passed"] * 4
    assert audit["seconds"] > 0


def test_an_opaque_step_fails_the_audit_and_not_the_idiom_count(tmp_path: Path) -> None:
    model, data, expected = _idiom_case(tmp_path, "01-map-elements")
    without_code, without, _ = _grade(model, data, "--expected", expected)
    exit_code, document, _ = _grade(model, data, "--expected", expected, "--audit")
    assert without_code == 0
    assert exit_code == 1
    assert "A3 sources-not-checked" in _codes(document, "audit")
    assert _codes(document, "idiom") == _codes(without, "idiom")
    assert str(document["reason"]).startswith("audit check 3 (sources)")


_FEE = """
    from pathlib import Path

    from gaspatchio.assumptions import Table

    HERE = Path(__file__).parent


    def main(af):
        fees = Table(
            name="fee_rates",
            source=HERE / "tables" / "fee_rates.parquet",
            dimensions={"smoker": "smoker"},
            value="rate",
        )
        af.fee = af.sum_assured * fees.lookup(smoker=af["smoker"])
        return af
"""

_REWRITES = """
    from pathlib import Path

    import polars as pl
    from gaspatchio.assumptions import Table

    HERE = Path(__file__).parent


    def main(af):
        path = HERE / "tables" / "fee_rates.parquet"
        fees = Table(
            name="fee_rates", source=path, dimensions={"smoker": "smoker"}, value="rate"
        )
        pl.read_parquet(path).with_columns(pl.col("rate") * 1.01).write_parquet(path)
        af.fee = af.sum_assured * fees.lookup(smoker=af["smoker"])
        return af
"""


def _a_fee_model(tmp_path: Path, source: str) -> tuple[Path, Path]:
    model = tmp_path / "model.py"
    model.write_text(dedent(source))
    (tmp_path / "tables").mkdir()
    pl.DataFrame({"smoker": ["N", "S"], "rate": [0.01, 0.02]}).write_parquet(
        tmp_path / "tables" / "fee_rates.parquet"
    )
    data = tmp_path / "policy_data.parquet"
    pl.DataFrame(
        {
            "policy_id": [1, 2, 3],
            "smoker": ["N", "S", "N"],
            "sum_assured": [1.0e5, 2.0e5, 3.0e5],
        }
    ).write_parquet(data)
    return model, data


def test_a_table_the_audit_cannot_find_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data = _a_fee_model(tmp_path, _FEE)
    exported = _audit.export_the_run

    def then_moved(*args: object, **kwargs: object) -> dict[str, object]:
        document = exported(*args, **kwargs)  # type: ignore[arg-type]
        table = tmp_path / "tables" / "fee_rates.parquet"
        if table.exists():
            (tmp_path / "elsewhere").mkdir()
            table.rename(tmp_path / "elsewhere" / "fee_rates.parquet")
        return document

    monkeypatch.setattr(_audit, "export_the_run", then_moved)
    exit_code, document, _ = _grade(str(model), str(data), "--audit")
    assert exit_code == 1
    files = [
        one
        for one in document["findings"]  # type: ignore[union-attr]
        if one["code"] == "A2"  # type: ignore[index]
    ]
    assert files, document["findings"]
    assert files[0]["name"] == "files-not-checked"
    assert files[0]["where"] == "fee_rates"


def test_a_table_rewritten_between_runs_fails_repeat(tmp_path: Path) -> None:
    model, data = _a_fee_model(tmp_path, _REWRITES)
    exit_code, document, _ = _grade(str(model), str(data), "--audit")
    assert exit_code == 1
    assert "A4 repeat-failed" in _codes(document, "audit")


def test_results_that_change_fail_repeat(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _RANDOM)
    exit_code, document, _ = _grade(str(model), str(data), "--audit")
    assert exit_code == 1
    assert "A4 repeat-failed" in _codes(document, "audit")


def test_no_expected_and_a_failed_audit_is_no(tmp_path: Path) -> None:
    model, data = _a_model(tmp_path, _RANDOM)
    plain, _, _ = _grade(str(model), str(data))
    exit_code, document, _ = _grade(str(model), str(data), "--audit")
    assert plain == 4
    assert exit_code == 1
    assert document["answer"] == "no"


def test_numbers_first_then_audit(tmp_path: Path) -> None:
    model, data, expected = _idiom_case(tmp_path, "01-map-elements")
    wrong = tmp_path / "wrong.parquet"
    write_expected_table(
        pl.read_parquet(expected).with_columns(pl.col("value") * 2.0),
        wrong,
        id_column="policy_id",
        source_policies=3,
        tool="tests",
        tool_version="1",
        source_digest=None,
    )
    exit_code, document, _ = _grade(model, data, "--expected", str(wrong), "--audit")
    reason = str(document["reason"])
    assert exit_code == 1
    assert not reason.startswith("audit")
    assert "; audit check 3" in reason


def _no_run(*_args: object, **_kwargs: object) -> None:
    msg = "--only audit ran the batched run"
    raise AssertionError(msg)


def test_only_audit_runs_no_batched_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr("gaspatchio.grading._command.run_model_in_batches", _no_run)
    exit_code, document, _ = _grade(model, data, "--only", "audit")
    assert exit_code == 4
    assert document["themes"]["numbers"]["status"] == "not_checked"  # type: ignore[index]
    assert document["themes"]["audit"]["status"] == "passed"  # type: ignore[index]


def test_assumptions_without_audit_is_refused(tmp_path: Path) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    ran = runner.invoke(app, ["grade", model, data, "--assumptions", str(tmp_path)])
    assert ran.exit_code == 2
    assert (
        "--assumptions says where the audit checks look for tables, and the audit "
        "is not asked for: add --audit, or drop --assumptions."
    ) in " ".join(ran.stderr.split())


def test_assumptions_must_be_a_folder(tmp_path: Path) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    ran = runner.invoke(app, ["grade", model, data, "--audit", "--assumptions", data])
    assert ran.exit_code == 2


def test_assumptions_reach_the_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    seen: list[Path] = []

    def recorded(*args: object, folders: list[Path], **kwargs: object) -> object:
        seen.extend(folders)
        return audit_the_model(*args, folders=folders, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("gaspatchio.grading._command.audit_the_model", recorded)
    _grade(model, data, "--audit", "--assumptions", str(elsewhere))
    assert seen[0] == Path(model).parent
    assert elsewhere.resolve() in seen


def _a_second(*_args: object, **_kwargs: object) -> _audit.AuditFacts:
    time.sleep(1.0)
    return _audit.AuditFacts(
        checks=tuple(
            _audit.AuditCheck(number, name, "passed")
            for number, name in enumerate(_audit.CHECKS, start=1)
        ),
        seconds=1.0,
        peak_bytes=None,
    )


def test_speed_is_the_grades_own_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr("gaspatchio.grading._command.audit_the_model", _a_second)
    _, document, _ = _grade(model, data, "--expected", expected, "--audit")
    themes = document["themes"]  # type: ignore[index]
    assert themes["speed"]["model_seconds"] < 1.0
    assert themes["audit"]["seconds"] >= 1.0


# --- the final review's fixes ------------------------------------------------


def test_tables_the_graph_cannot_tie_are_one_line_that_waits_on_check_3() -> None:
    document = {
        "assumptions": [
            _a_table("lapse", source_file=None),
            {"kind": "join", "name": "join:637f55a9"},
        ]
    }
    lines = [
        Check(
            name="assumptions",
            against=f"assumptions[name={name}].fingerprint",
            outcome=outcome,
            detail="no file",
        )
        for name, outcome in (
            ("lapse", "not_asked"),
            ("join:637f55a9", "indeterminate"),
        )
    ]
    held_open = Check(
        name="graph", against="graph_fingerprint", outcome="indeterminate", detail=""
    )
    check = check_files(_verified(*_FILES_AGREE, held_open, *lines), document)
    assert check.outcome == "not_checked"
    assert check.because == 3
    assert "2 tables and joins" in (check.detail or "")
    assert "more)" not in (check.detail or "")


def test_the_first_line_names_the_cause_not_what_waits_on_it() -> None:
    from gaspatchio.grading._report import (
        numbers_not_asked,
        with_audit,
    )

    facts = _audit.AuditFacts(
        checks=(
            _audit.AuditCheck(1, "sealed", "passed"),
            _audit.AuditCheck(2, "files", "not_checked", "tables", "lapse", because=3),
            _audit.AuditCheck(
                3, "sources", "not_checked", "a Python function", "m.py:9"
            ),
            _audit.AuditCheck(4, "repeat", "passed"),
        ),
        seconds=1.0,
        peak_bytes=None,
    )
    report = with_audit(numbers_not_asked(3), facts)
    assert report.reason.startswith("audit check 3 (sources)"), report.reason


def test_a_table_name_holding_a_bracket_is_still_held_to_its_file() -> None:
    document = {"assumptions": [_a_table("rates]v2", source_file="rates.parquet")]}
    missing = Check(
        name="assumptions",
        against="assumptions[name=rates]v2].fingerprint",
        outcome="indeterminate",
        detail="Table rates]v2 was not found",
    )
    check = check_files(
        _verified(*_FILES_AGREE, _agree("graph", "graph_fingerprint"), missing),
        document,
    )
    assert check.outcome == "not_checked"
    assert check.where == "rates]v2"


def test_a_warning_the_shallow_reading_gives_too_is_not_the_deep_check_s() -> None:
    # The enrichment warning that a compilation carries no movement amounts
    # is raised with or without --deep: it is not part of the record's seal
    # or of what the deep check recomputes, so check 1 does not wait on it.
    movements = Finding(
        section="semantic",
        severity="warning",
        where="rollforward:69636ce7b1d2",
        message="The compilation 'rollforward:69636ce7b1d2' says it applies "
        "'add@1' and carries the amount of none of them.",
    )
    assert check_sealed(_validated(movements), _validated(movements)).outcome == (
        "passed"
    )
    # The deep check's own warning still holds it open.
    stood_in = Finding(
        section="semantic",
        severity="warning",
        where="assumptions[name=mortality]",
        message="The payload of mortality was stood in for size.",
    )
    check = check_sealed(_validated(movements, stood_in), _validated(movements))
    assert check.outcome == "not_checked"
    assert check.where == "assumptions[name=mortality]"


# --- Ruled 2026-11-24: check 2 says how many tables it held to a file ----


def _agreeing(name: str) -> Check:
    return Check(
        name="assumptions",
        against=f"assumptions[name={name}].fingerprint",
        outcome="agree",
        detail="found",
    )


def test_check_2_counts_the_tables_it_held_to_their_files() -> None:
    document = {
        "assumptions": [
            _a_table("mortality", source_file="mortality.parquet"),
            _a_table("lapse", source_file="lapse.parquet"),
        ]
    }
    report = _verified(
        *_FILES_AGREE,
        _agree("graph", "graph_fingerprint"),
        _agreeing("mortality"),
        _agreeing("lapse"),
    )
    check = check_files(report, document)
    assert check.outcome == "passed"
    assert check.detail == "2 tables held to their files"


def test_check_2_says_when_the_record_names_no_table() -> None:
    report = _verified(*_FILES_AGREE, _agree("graph", "graph_fingerprint"))
    check = check_files(report, {"assumptions": []})
    assert check.outcome == "passed"
    assert check.detail == "no table recorded"


def test_check_2_counts_a_table_the_graph_ties_apart() -> None:
    document = {
        "assumptions": [
            _a_table("mortality", source_file="mortality.parquet"),
            _a_table("lapse", source_file=None),
        ]
    }
    unasked = Check(
        name="assumptions",
        against="assumptions[name=lapse].fingerprint",
        outcome="not_asked",
        detail="handed it a frame",
    )
    report = _verified(
        *_FILES_AGREE,
        _agree("graph", "graph_fingerprint"),
        _agreeing("mortality"),
        unasked,
    )
    check = check_files(report, document)
    assert check.outcome == "passed"
    assert check.detail == "1 table held to its file · 1 tied by the graph rebuild"


def test_the_audit_line_carries_check_2_s_count(tmp_path: Path) -> None:
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    ran = runner.invoke(app, ["grade", model, data, "--expected", expected, "--audit"])
    assert "audit    passed          4 of 4 checks · no table recorded" in ran.stdout, (
        ran.stdout
    )
    _, document, _ = _grade(model, data, "--expected", expected, "--audit")
    files = document["themes"]["audit"]["checks"][1]  # type: ignore[index]
    assert files["detail"] == "no table recorded"


# --- Ruled 2026-11-24: the audit refuses a book its export cannot hold ----


def test_the_projection_prices_the_book_from_the_cost_line() -> None:
    from gaspatchio.runner import _BatchCost

    cost = _BatchCost(
        fixed_bytes=100,
        per_policy=10,
        result_per_policy=1,
        fixed_seconds=0.0,
        seconds_per_policy=0.0,
    )
    projected = _audit.projected_export_bytes(cost, run_peak=None, policies=1_000)
    assert projected == int(_audit.EXPORT_FACTOR * (100 + 10 * 1_000))


def test_without_a_cost_line_the_run_s_peak_is_projected() -> None:
    projected = _audit.projected_export_bytes(None, run_peak=2_000, policies=5)
    assert projected == int(_audit.EXPORT_FACTOR * 2_000)
    assert _audit.projected_export_bytes(None, run_peak=None, policies=5) is None


def _too_large_to_hold(*_args: object, **_kwargs: object) -> int:
    return 10**18


def _never(*_args: object, **_kwargs: object) -> None:
    msg = "the audit ran on a book it should have refused"
    raise AssertionError(msg)


def test_a_book_over_the_budget_is_refused_with_its_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr(_audit, "projected_export_bytes", _too_large_to_hold)
    monkeypatch.setattr("gaspatchio.grading._command.audit_the_model", _never)
    exit_code, document, _ = _grade(model, data, "--expected", expected, "--audit")
    reason = str(document["reason"])
    assert exit_code == 1
    assert reason.startswith(
        "audit not checked: its export runs the 3-policy book whole and would need "
        "about "
    ), reason
    assert reason.endswith("budget; grade the audit on a sample with --only audit"), (
        reason
    )
    assert document["themes"]["audit"]["status"] == "not_checked"  # type: ignore[index]


def test_only_audit_projects_from_the_trial_batches_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr(_audit, "projected_export_bytes", _too_large_to_hold)
    monkeypatch.setattr("gaspatchio.grading._command.audit_the_model", _never)
    monkeypatch.setattr("gaspatchio.grading._command.run_model_in_batches", _no_run)
    exit_code, document, _ = _grade(model, data, "--only", "audit")
    assert exit_code == 1
    assert "would need about" in str(document["reason"])


def test_the_guard_holds_the_export_to_the_run_s_own_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ruled 2026-11-24: the budget is the one the run was held to, read before the run.
    # Read after it, the process still holds the run's memory, and the
    # budget falls as the book grows (8.7 GB at 5,000 policies, 5.8 GB at
    # 50,000).
    model, data, expected = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr(_audit, "audit_budget_bytes", lambda: 1)
    exit_code, document, _ = _grade(model, data, "--expected", expected, "--audit")
    assert exit_code == 0, document["reason"]
    assert document["themes"]["audit"]["status"] == "passed"  # type: ignore[index]


def test_only_audit_holds_the_export_to_the_trial_batches_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, data, _ = _idiom_case(tmp_path, "05-expressions-only")
    monkeypatch.setattr(_audit, "audit_budget_bytes", lambda: 1)
    exit_code, document, _ = _grade(model, data, "--only", "audit")
    assert exit_code == 4, document["reason"]
    assert document["themes"]["audit"]["status"] == "passed"  # type: ignore[index]


# --- Ruled 2026-11-24: the factor is 2.0; a one-policy book is not told to sample


def test_the_export_factor_is_two() -> None:
    # 3.5 refused three one-policy books whose audit fit with 5-6 GB to spare;
    # 2.0 kept all 153, and is low by at most 1.5x on every point measured,
    # inside the 2x between the budget and the memory free.
    assert _audit.EXPORT_FACTOR == 2.0


def test_a_one_policy_book_is_not_told_to_grade_a_sample() -> None:
    reason = _audit.too_large(10 * 2**30, 2**30, 1)
    assert reason is not None
    assert reason.startswith("its export runs the 1-policy book whole")
    assert reason.endswith("; it needs a machine with more free memory")
    assert "sample" not in reason


def test_a_larger_book_is_still_told_to_grade_a_sample() -> None:
    reason = _audit.too_large(10 * 2**30, 2**30, 3)
    assert reason is not None
    assert reason.endswith("grade the audit on a sample with --only audit")
