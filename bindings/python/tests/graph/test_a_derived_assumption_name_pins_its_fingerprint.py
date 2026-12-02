# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""A base named after its contents is held to them by the deep reading (GSP-261).

A schedule or a curve states no name of its own, so the exporter names it
``<kind>:<first eight digits of its fingerprint>``. That name is what a reviewer
reads off the page and searches for, and it is only worth reading if it still
belongs to the fingerprint beside it. Before this, deep validation re-hashed the
payload against the fingerprint and never looked at the name, so an audit file
could carry one schedule's values under another schedule's name and pass.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

import polars as pl

from gaspatchio import ActuarialFrame
from gaspatchio.curves import Curve
from gaspatchio.frame.graph import (
    DOCUMENT_DIGEST_FIELD,
    GraphExporter,
    document_digest_of,
    validate_artifact,
)
from gaspatchio.schedule import Schedule

_PERIODS = 12


def _artifact(start: datetime.date, rates: list[float]) -> dict[str, Any]:
    """Return the artifact of a model reading one schedule and one curve."""
    af = ActuarialFrame(pl.DataFrame({"policy_id": [1, 2]}))
    af = af.projection.set(
        schedule=Schedule.from_calendar_grid(
            start_date=start, n_periods=_PERIODS, frequency="1M"
        )
    )
    af.years_elapsed = af.projection.t_years()
    curve = Curve.from_zero_rates(tenors=[1.0, 2.0, 3.0], rates=rates)
    af.spot_rate = curve.spot_rate(af.years_elapsed)
    artifact: dict[str, Any] = json.loads(GraphExporter(af).export())
    return artifact


def _entry(artifact: dict[str, Any], kind: str) -> tuple[int, dict[str, Any]]:
    """Return the one entry of ``kind`` and its index in the directory."""
    (found,) = [
        (index, entry)
        for index, entry in enumerate(artifact["assumptions"])
        if entry["kind"] == kind
    ]
    return found


def _swapped(kind: str) -> tuple[dict[str, Any], str, str, int]:
    """Return a resealed artifact carrying another base's contents under its name.

    Every mention of the original fingerprint is moved to the other one, and
    the other base's payload goes in beside it, so the payload re-hashes to
    the fingerprint and every node agrees with the directory. The name is the
    only thing left that remembers which base this was.
    """
    original = _artifact(datetime.date(2026, 1, 31), [0.02, 0.025, 0.03])
    other = _artifact(datetime.date(2026, 2, 28), [0.03, 0.035, 0.04])
    _, kept = _entry(original, kind)
    _, moved = _entry(other, kind)
    swapped: dict[str, Any] = json.loads(
        json.dumps(original).replace(kept["fingerprint"], moved["fingerprint"])
    )
    index, entry = _entry(swapped, kind)
    entry["payload"] = moved["payload"]
    swapped[DOCUMENT_DIGEST_FIELD] = document_digest_of(swapped)
    return swapped, kept["name"], moved["fingerprint"], index


def test_a_schedule_carrying_another_schedules_contents_under_its_name_is_refused() -> (
    None
):
    """The swap GSP-261 reported: the digests all agree and the name does not."""
    swapped, name, fingerprint, index = _swapped("schedule")
    report = validate_artifact(swapped, deep=True)

    assert not report.ok
    (refusal,) = [
        f
        for f in report.findings
        if f.severity == "error" and f.where == f"/assumptions/{index}"
    ]
    assert name in refusal.message
    assert fingerprint in refusal.message


def test_a_curve_named_after_its_contents_is_held_to_them_too() -> None:
    """Every kind whose name is formed from its fingerprint gets the same check."""
    swapped, name, _, index = _swapped("curve")
    report = validate_artifact(swapped, deep=True)

    assert not report.ok
    assert any(
        f.severity == "error"
        and f.where == f"/assumptions/{index}"
        and name in f.message
        for f in report.findings
    )


def test_an_untouched_artifact_still_validates_deeply() -> None:
    """The names the exporter forms are the names the check expects."""
    artifact = _artifact(datetime.date(2026, 1, 31), [0.02, 0.025, 0.03])

    assert validate_artifact(artifact, deep=True).ok


def test_the_shallow_reading_does_not_make_the_check() -> None:
    """Holding a name to its digest is a deep finding, beside the payload re-hash."""
    swapped, _, _, _ = _swapped("schedule")

    assert validate_artifact(swapped).ok
