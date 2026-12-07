# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The current-JAX band: exact on the locked row, 1e-12 of scale on the current.

Each test states the row it means, so the suite reads the same on either CI row
and on a laptop that sets neither.
"""

from __future__ import annotations

import numpy as np
import pytest

from tests.agreement_band import (
    JAX_BAND,
    assert_agrees,
    banded,
    disagreement,
    ratio_holds,
)

# A difference well inside the band at a value of 1000, and one well outside it.
SCALE = 1000.0
INSIDE = SCALE * JAX_BAND / 4
OUTSIDE = SCALE * JAX_BAND * 4


def _row(monkeypatch: pytest.MonkeyPatch, row: str | None) -> None:
    if row is None:
        monkeypatch.delenv("JAX_ROW", raising=False)
    else:
        monkeypatch.setenv("JAX_ROW", row)


def test_the_house_band_is_one_e_minus_twelve() -> None:
    assert JAX_BAND == 1e-12


@pytest.mark.parametrize(
    ("row", "expected"), [(None, False), ("locked", False), ("current", True)]
)
def test_the_row_is_read_from_ci_and_locked_is_the_default(
    monkeypatch: pytest.MonkeyPatch,
    row: str | None,
    expected: bool,  # noqa: FBT001
) -> None:
    _row(monkeypatch, row)
    assert banded() is expected


def test_a_row_ci_never_names_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _row(monkeypatch, "newest")
    with pytest.raises(ValueError, match="names no row"):
        banded()


def test_the_locked_row_is_exact_to_the_bit() -> None:
    want = np.array([SCALE, 0.0, np.nan])
    assert disagreement(want.copy(), want, band=False) is None
    assert (
        disagreement(want + np.array([INSIDE, 0.0, 0.0]), want, band=False) is not None
    )
    assert disagreement(np.array([SCALE, -0.0, np.nan]), want, band=False) is not None


def test_the_locked_row_reads_python_values_by_equality() -> None:
    assert disagreement([[1.0, None]], [[1.0, None]], band=False) is None
    assert disagreement([SCALE + INSIDE], [SCALE], band=False) is not None


def test_the_default_is_the_row_s_own(monkeypatch: pytest.MonkeyPatch) -> None:
    want = np.array([SCALE])
    _row(monkeypatch, None)
    assert disagreement(want + INSIDE, want) is not None
    _row(monkeypatch, "current")
    assert disagreement(want + INSIDE, want) is None


def test_the_current_row_takes_a_difference_inside_the_band() -> None:
    want = np.array([SCALE, 0.5, -SCALE])
    got = want + np.array([INSIDE, JAX_BAND / 4, -INSIDE])
    assert disagreement(got, want, band=True) is None
    assert disagreement([SCALE + INSIDE, None], [SCALE, None], band=True) is None


def test_the_band_is_scaled_by_the_value_with_a_floor_of_one() -> None:
    # At a value below one the band is 1e-12 absolute, not 1e-12 of the value.
    assert (
        disagreement(np.array([1e-6 + JAX_BAND / 2]), np.array([1e-6]), band=True)
        is None
    )
    assert (
        disagreement(np.array([1e-6 + JAX_BAND * 2]), np.array([1e-6]), band=True)
        is not None
    )


def test_the_current_row_refuses_a_difference_outside_the_band() -> None:
    want = np.array([SCALE])
    found = disagreement(want + OUTSIDE, want, band=True)
    assert found is not None
    assert "outside the band" in found
    assert disagreement([SCALE + OUTSIDE], [SCALE], band=True) is not None
    with pytest.raises(pytest.fail.Exception, match="within the JAX band"):
        assert_agrees(want + OUTSIDE, want, "a line", band=True)


@pytest.mark.parametrize(
    ("got", "want", "reason"),
    [
        (np.array([np.nan, 1.0]), np.array([1.0, 1.0]), "NaN positions"),
        (np.array([1.0, 1.0]), np.array([1.0, np.nan]), "NaN positions"),
        (np.array([np.inf]), np.array([-np.inf]), "infinities"),
        (np.array([np.inf]), np.array([1.0]), "non-finite positions"),
        (np.array([-0.0]), np.array([0.0]), "sign of a zero"),
        (np.array([1.0, 2.0]), np.array([1.0]), "shape"),
        (np.array([[1.0, 2.0]]), np.array([1.0, 2.0]), "shape"),
        (np.array([1.0], dtype=np.float32), np.array([1.0]), "dtype"),
        (np.array([1]), np.array([1.0]), "dtype"),
    ],
)
def test_the_current_row_keeps_everything_but_finite_values_exact(
    got: np.ndarray, want: np.ndarray, reason: str
) -> None:
    found = disagreement(got, want, band=True)
    assert found is not None
    assert reason in found


@pytest.mark.parametrize(
    ("got", "want"),
    [
        ([None, 1.0], [1.0, 1.0]),  # a null where a value stood
        ([1.0, 1.0], [1.0, None]),  # a value where a null stood
        ([float("nan")], [1.0]),  # a NaN where a value stood
        ([1.0], [float("nan")]),  # a value where a NaN stood
        ([[1.0, 2.0]], [[1.0]]),  # a period count
        (["1"], [1.0]),  # a type
        ([-0.0], [0.0]),  # the sign of a zero
        ({"a": 1.0}, {"a": 1.0, "b": 2.0}),  # a field set
    ],
)
def test_the_current_row_keeps_python_structure_exact(
    got: object, want: object
) -> None:
    assert disagreement(got, want, band=True) is not None


def test_the_current_row_still_agrees_on_matching_nans_and_nulls() -> None:
    want = np.array([np.nan, SCALE, np.inf])
    assert (
        disagreement(np.array([np.nan, SCALE + INSIDE, np.inf]), want, band=True)
        is None
    )
    assert (
        disagreement(
            [[float("nan"), None, SCALE]], [[float("nan"), None, SCALE]], band=True
        )
        is None
    )


def test_the_ratchet_is_never_exceeded_on_the_locked_row() -> None:
    assert ratio_holds(0.0, 0.0, band=False)
    assert ratio_holds(1e-17, 2e-17, band=False)
    assert not ratio_holds(3e-17, 0.0, band=False)


def test_the_ratchet_takes_the_band_on_the_current_row() -> None:
    assert ratio_holds(3e-17, 0.0, band=True)
    assert ratio_holds(1e-13, 2.8e-17, band=True)
    assert not ratio_holds(2e-12, 0.0, band=True)
    assert not ratio_holds(float("nan"), 0.0, band=True)


def test_a_nan_ratio_never_holds_on_either_row() -> None:
    assert not ratio_holds(float("nan"), 1e-16, band=False)
    assert not ratio_holds(float("nan"), 1e-16, band=True)


def test_a_whole_number_stands_for_its_float_on_either_row() -> None:
    assert disagreement(1, 1.0, band=False) is None
    assert disagreement(1, 1.0, band=True) is None
    assert disagreement([1, 2], [1.0, 2.0], band=True) is None
    flag = True
    assert disagreement(flag, 1.0, band=True) is not None
