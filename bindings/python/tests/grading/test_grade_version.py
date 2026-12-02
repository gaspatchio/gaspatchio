# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The grade's report names the gaspatchio it ran on (ruled 2026-11-29).

A grade is read against the build that made it: two builds may grade one
model differently, and the report is all a reader has. So the text and
the JSON both say which gaspatchio graded, and the first line, which
carries the answer, stays as it was.
"""

from __future__ import annotations

import json

from gaspatchio._version import package_version
from gaspatchio.grading._report import numbers_not_asked

from .test_grade_report import _report, _totals


def test_the_json_names_the_gaspatchio_that_graded() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    document = json.loads(json.dumps(report.document()))

    assert document["gaspatchio_version"] == package_version()
    assert document["format"] == "preview"


def test_the_text_names_the_gaspatchio_that_graded_after_the_themes() -> None:
    lines = _report(_totals([100.0, 200.0, 300.0])).text().splitlines()

    audit = next(i for i, line in enumerate(lines) if line.startswith("audit"))
    assert lines[audit + 1] == f"{'version':<9}gaspatchio {package_version()}"


def test_the_first_line_does_not_carry_the_version() -> None:
    report = _report(_totals([100.0, 200.0, 300.0]))

    assert package_version() not in report.first_line()
    assert report.text().splitlines()[0] == report.first_line()


def test_a_grade_with_nothing_compared_still_names_its_gaspatchio() -> None:
    report = numbers_not_asked(3)

    assert report.document()["gaspatchio_version"] == package_version()
    assert f"gaspatchio {package_version()}" in report.text()
