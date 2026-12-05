# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001

"""Write the frozen set of audit files gaspatchio 1.0.0 wrote, once.

The audit-file format is marked ``v0-preview`` and stays so through 1.x. The
one compatibility promise made about it is that every 1.x build reads and
verifies an audit file written by 1.0.0. These files are that evidence: each
case is a small model with its policy data and tables, the audit file
``gspio audit export`` wrote for it, and the results file it wrote beside it.
``tests/graph/test_frozen_1_0_0_audit_files.py`` reads, validates and verifies
every one of them with whatever build is under test.

**Written once.** The set is the bytes 1.0.0 wrote, so this script refuses to
run where any of it already exists, and refuses to run on any gaspatchio but
1.0.0. A later build never regenerates it: a later build that cannot read or
verify these files has broken the promise, and the fix belongs in the build.

**Where it is exported.** Each case is written to a directory outside any
repository and exported there, so the audit file states no git revision and
every path in it is written against the model's own directory. The finished
files are then copied here. Run from ``bindings/python`` with an interpreter
whose ``gaspatchio`` is this tree::

    PYTHONPATH=. .venv/bin/python tests/graph/frozen_1_0_0/make_frozen.py

The cases, each exercising a distinct part of the record:

- ``projection_table`` -- a monthly projection reading a mortality table from
  a parquet file by its path, with ``cumulative_survival``, ``previous_period``
  and a ``when`` branch.
- ``rollforward_fund`` -- a compiled rollforward: a fund grown, charged and
  floored, the machine carried on its node.
- ``scenario_plan`` -- a scenario plan (``--scenarios``): a base and a shocked
  mortality scenario over one model, the plan's run script recorded.
- ``executable_reserve`` -- the ``executable`` profile: every computed node
  carries its operation tree, here a discounted prospective reserve.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

import gaspatchio
from gaspatchio._version import package_version

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "MANIFEST.json"
# bindings/python: the tree whose gaspatchio writes the set.
TREE = HERE.parents[2]

# The version this set records it was written by. The promise is about files
# 1.0.0 wrote, so a set stamped with any other version would hold no build to
# it.
VERSION = "1.0.0"

# Every model file opens with the same lines: the licence header the
# repository's files carry, and a file-wide waiver of ruff's namespace-package
# rule, because a model sits in a folder of its own with no package marker,
# as a user's model does. The text is part of each file's recorded hash, so a
# formatter or linter run over the tests must find nothing to change in it.
_HEADER = """\
# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: INP001
"""

_PROJECTION_MODEL = (
    _HEADER
    + '''
"""Monthly expected claims and premiums over two years, from a mortality file."""

import datetime
from pathlib import Path

from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table

HERE = Path(__file__).resolve().parent

MORTALITY = Table(
    name="frozen_mortality",
    source=HERE / "assumptions" / "frozen_mortality.parquet",
    dimensions={"age": "age"},
    value="qx",
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Project each policy's survivors, claims and premiums month by month."""
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=24, frequency="monthly"
    )
    af.attained_age = af.age + af.month // 12
    af.qx_annual = MORTALITY.lookup(age=af.attained_age)
    af.qx_monthly = 1 - (1 - af.qx_annual) ** (1 / 12)
    af.in_force = af.qx_monthly.projection.cumulative_survival(
        rate_timing="beginning_of_period"
    )
    af.in_force_prev = af.in_force.projection.previous_period(fill_value=1.0)
    af.deaths = af.in_force_prev - af.in_force
    af.claims = af.sum_assured * af.deaths
    af.premium = (
        when(af.month == 0)
        .then(af.annual_premium)
        .otherwise(af.annual_premium / 12 * af.in_force)
    )
    af.net_cf = af.premium - af.claims
    return af
'''
)

_ROLLFORWARD_MODEL = (
    _HEADER
    + '''
"""A fund rolled forward: grown by its return, charged, and floored at zero."""

import datetime

from gaspatchio import ActuarialFrame, compile_rollforward


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Roll each policy's fund forward over six months."""
    af = af.projection.set(
        start_date=datetime.date(2025, 1, 31), n_periods=6, frequency="monthly"
    )
    fund = af.projection.rollforward(states={"av": af["av_init"]})
    (
        fund["av"]
        .grow(af["fund_return"], label="fund_return")
        .charge(af["me_charge"], label="me_charge")
        .floor(value=0.0)
    )
    af.av = compile_rollforward(fund).expr_for("av")
    af.fee = af.av * af.me_charge
    return af
'''
)

_PLAN_MODEL = (
    _HEADER
    + '''
"""Expected claims from a mortality file, the model a scenario plan runs."""

from pathlib import Path

from gaspatchio import ActuarialFrame
from gaspatchio.assumptions import Table

HERE = Path(__file__).resolve().parent

MORTALITY = Table(
    name="frozen_plan_mortality",
    source=HERE / "assumptions" / "frozen_plan_mortality.parquet",
    dimensions={"age": "age"},
    value="qx",
)


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Price each policy's expected claims for the year."""
    af.qx = MORTALITY.lookup(age=af.age)
    af.claims = af.sum_assured * af.qx
    return af
'''
)

_PLAN_RUN = (
    _HEADER
    + '''
"""The scenario plan: the base mortality, and mortality shocked up by a fifth."""

import frozen_plan_model

from gaspatchio.scenarios import MultiplicativeShock, ScenarioRun, Sum

SCENARIO_RUN = ScenarioRun(
    shocks={
        "BASE": [],
        "MORT_UP": [MultiplicativeShock(factor=1.2, table="frozen_plan_mortality")],
    },
    aggregations=(Sum("claims").alias("claims").over("scenario_id"),),
)
MODEL_FN = frozen_plan_model.main
'''
)

_EXECUTABLE_MODEL = (
    _HEADER
    + '''
"""An annual term reserve, exported with the calculation itself in the record."""

import datetime

from gaspatchio import ActuarialFrame, when


def main(af: ActuarialFrame) -> ActuarialFrame:
    """Value each policy's future claims less premiums, year by year."""
    af = af.projection.set(
        start_date=datetime.date(2025, 12, 31), n_periods=5, frequency="annual"
    )
    af.qx = af.qx_base * 1.05 ** (af.month // 12)
    af.in_force = af.qx.projection.cumulative_survival(
        rate_timing="beginning_of_period"
    )
    af.claims = af.sum_assured * af.qx * af.in_force
    af.premium = (
        when(af.month < 60).then(af.annual_premium * af.in_force).otherwise(0.0)
    )
    af.net_outgo = af.claims - af.premium
    af.reserve = af.net_outgo.projection.prospective_value(
        discount_rate=0.03, timing="end_of_period"
    )
    return af
'''
)


@dataclass(frozen=True)
class Case:
    """One frozen case: its files, how it was exported, and how to check it."""

    name: str
    model: str
    model_text: str
    book: pl.DataFrame
    column: str
    tables: dict[str, pl.DataFrame] = field(default_factory=dict)
    beside: dict[str, str] = field(default_factory=dict)
    scenarios: str | None = None
    profile: str = "audit"


def _cases() -> list[Case]:
    """Return the cases, with made-up rates and a handful of policies each."""
    ages = list(range(30, 61))
    return [
        Case(
            name="projection_table",
            model="frozen_projection.py",
            model_text=_PROJECTION_MODEL,
            book=pl.DataFrame(
                {
                    "policy_id": ["P-001", "P-002", "P-003"],
                    "age": [35, 42, 50],
                    "sum_assured": [100_000.0, 250_000.0, 75_000.0],
                    "annual_premium": [240.0, 610.0, 455.0],
                }
            ),
            column="net_cf",
            tables={
                "frozen_mortality.parquet": pl.DataFrame(
                    {"age": ages, "qx": [0.0008 * 1.09 ** (a - 30) for a in ages]}
                )
            },
        ),
        Case(
            name="rollforward_fund",
            model="frozen_rollforward.py",
            model_text=_ROLLFORWARD_MODEL,
            book=pl.DataFrame(
                {
                    "policy_id": ["F-001", "F-002"],
                    "av_init": [50_000.0, 120_000.0],
                    "fund_return": [
                        [0.004, -0.012, 0.007, 0.002, -0.003, 0.009],
                        [0.006, 0.001, -0.020, 0.011, 0.004, -0.001],
                    ],
                    "me_charge": [[0.0012] * 6, [0.0010] * 6],
                }
            ),
            column="fee",
        ),
        Case(
            name="scenario_plan",
            model="frozen_plan_model.py",
            model_text=_PLAN_MODEL,
            book=pl.DataFrame(
                {
                    "policy_id": ["S-001", "S-002"],
                    "age": [40, 55],
                    "sum_assured": [200_000.0, 90_000.0],
                }
            ),
            column="claims",
            tables={
                "frozen_plan_mortality.parquet": pl.DataFrame(
                    {"age": ages, "qx": [0.0010 * 1.08 ** (a - 30) for a in ages]}
                )
            },
            beside={"frozen_plan_run.py": _PLAN_RUN},
            scenarios="frozen_plan_run.py",
        ),
        Case(
            name="executable_reserve",
            model="frozen_executable.py",
            model_text=_EXECUTABLE_MODEL,
            book=pl.DataFrame(
                {
                    "policy_id": ["E-001", "E-002"],
                    "qx_base": [0.0021, 0.0047],
                    "sum_assured": [150_000.0, 60_000.0],
                    "annual_premium": [380.0, 330.0],
                }
            ),
            column="reserve",
            profile="executable",
        ),
    ]


_BOOK = "book.parquet"
_AUDIT = "model.audit.json"
_RESULTS = "model.results.parquet"


def _write_inputs(case: Case, folder: Path) -> None:
    """Write the model, the files beside it, its tables and its policy data."""
    folder.mkdir(parents=True)
    (folder / case.model).write_text(case.model_text, encoding="utf-8")
    for name, text in case.beside.items():
        (folder / name).write_text(text, encoding="utf-8")
    if case.tables:
        (folder / "assumptions").mkdir()
    for name, table in case.tables.items():
        table.write_parquet(folder / "assumptions" / name)
    case.book.write_parquet(folder / _BOOK)


def _export(case: Case, folder: Path) -> None:
    """Run ``gspio audit export`` over the case, from the case's own folder.

    A process of its own, because a model registers its tables as it runs,
    and a registration made in this process would outlive the export.
    """
    command = [
        sys.executable,
        "-m",
        "gaspatchio.cli",
        "audit",
        "export",
        case.model,
        _BOOK,
        "--output",
        _AUDIT,
        "--results",
        _RESULTS,
        "--policies",
        ":10",
        "--profile",
        case.profile,
    ]
    if case.scenarios is not None:
        command += ["--scenarios", case.scenarios]
    # The child runs in the case's folder, so a relative PYTHONPATH would point
    # it somewhere else; this tree goes first on its path, absolute.
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(TREE), env.get("PYTHONPATH")) if part
    )
    done = subprocess.run(  # noqa: S603 -- this interpreter, this package's own command
        command, cwd=folder, env=env, check=False, capture_output=True, text=True
    )
    if done.returncode != 0:
        msg = (
            f"{case.name}: export exited {done.returncode}\n{done.stdout}{done.stderr}"
        )
        raise SystemExit(msg)


def _sha256(path: Path) -> str:
    """Return a file's sha256, hex."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _entry(case: Case) -> dict[str, object]:
    """Return what the test needs to know to check one case."""
    return {
        "model": case.model,
        "model_points": _BOOK,
        "audit": _AUDIT,
        "results": _RESULTS,
        "assumptions": "assumptions" if case.tables else None,
        "scenarios": case.scenarios,
        "profile": case.profile,
        "column": case.column,
    }


def _refuse_unless_fresh() -> None:
    """Stop unless this tree is 1.0.0 and no part of the set has been written yet."""
    # The export runs in a child process that imports gaspatchio the way this
    # one did, so the package imported here must be this tree's own: a venv
    # borrowed from another checkout would otherwise write the set with that
    # checkout's code under this tree's name.
    imported = Path(gaspatchio.__file__).resolve().parent
    if imported != TREE / "gaspatchio":
        msg = (
            f"gaspatchio was imported from {imported}, not from this tree "
            f"({TREE}). Put {TREE} first on PYTHONPATH and run again."
        )
        raise SystemExit(msg)
    tree = tomllib.loads((TREE / "pyproject.toml").read_text("utf-8"))
    stated = {package_version(), tree["project"]["version"]}
    if stated != {VERSION}:
        msg = (
            f"This gaspatchio states {', '.join(sorted(stated))}; the frozen set "
            f"records files {VERSION} wrote, so only {VERSION} may write it."
        )
        raise SystemExit(msg)
    existing = [MANIFEST, *(HERE / case.name for case in _cases())]
    there = [path.name for path in existing if path.exists()]
    if there:
        msg = (
            f"The frozen set is written once and is already here ({', '.join(there)}). "
            "A build that cannot read or verify it is what needs fixing."
        )
        raise SystemExit(msg)


def main() -> None:
    """Export every case outside any repository, then copy the files here."""
    _refuse_unless_fresh()
    files: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="gaspatchio-frozen-") as scratch:
        for case in _cases():
            folder = Path(scratch) / case.name
            _write_inputs(case, folder)
            _export(case, folder)
            shutil.copytree(
                folder,
                HERE / case.name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
    for path in sorted(HERE.glob("*/**/*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files[path.relative_to(HERE).as_posix()] = _sha256(path)
    manifest = {
        "written_by": {"gaspatchio": VERSION},
        "cases": {case.name: _entry(case) for case in _cases()},
        "files": files,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
