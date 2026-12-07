# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The one band the current-JAX row compares within, and the helper that applies it.

CI runs this suite twice (``.github/workflows/jax.yml``): the **locked** row on
the JAX this engine's ``uv.lock`` pins, and the **current** row on the newest
JAX release. A newer XLA may round a last place differently, so the ruling is:

- the **locked** row is exact, as it always was: arrays to the bit, Python
  values by ``==``, recorded ratios never exceeded;
- the **current** row lets a *finite* value stand within ``JAX_BAND`` of the
  answer, scaled by ``max(|want|, 1)`` per value. Everything else stays exact:
  NaN and null positions, infinities, the sign of a zero, shapes, dtypes,
  types, field sets and lengths.

The scale is per value and floors at one, so below one the band is absolute:
a value under 1 may move by up to ``JAX_BAND`` itself. A sign flip, or a
nonzero against a zero, smaller than ``JAX_BAND`` passes, and a rate of 1e-4
may move by 1e-8 of itself. Above one it is relative.

A test whose point is an exact boundary -- a floor, a cap, a comparison --
passes ``band=False`` and is held to the bit on both rows: the band would hide
a value that landed on the wrong side.

The row is told, never guessed: CI exports ``JAX_ROW`` (``locked`` or
``current``) to the suite. Unset, the suite is exact -- locked is the default,
so a laptop run is held to the bit unless it asks otherwise.
"""

from __future__ import annotations

import math
import os
from typing import Any, Final

import numpy as np
import pytest

__all__ = [
    "JAX_BAND",
    "assert_agrees",
    "banded",
    "disagreement",
    "ratio_holds",
]

# The house band: how far a finite value may stand from its answer on the
# current-JAX row, as a fraction of max(|want|, 1). Defined here and nowhere else.
JAX_BAND: Final = 1e-12

# The variable CI sets per row, and the values it may take.
ROW_VARIABLE: Final = "JAX_ROW"
_ROWS: Final = ("locked", "current")


def banded() -> bool:
    """Return whether this run is the current-JAX row, which compares in the band.

    Raises:
        ValueError: ``JAX_ROW`` names neither row, so the comparison it asks for
            is unknown and is refused rather than guessed.
    """
    row = os.environ.get(ROW_VARIABLE, "locked")
    if row not in _ROWS:
        message = f"{ROW_VARIABLE}={row!r} names no row: set it to one of {_ROWS}"
        raise ValueError(message)
    return row == "current"


def _within(got: float, want: float) -> bool:
    """Return whether one finite value stands inside the band of its answer."""
    return abs(got - want) <= JAX_BAND * max(abs(want), 1.0)


def _first(checks: list[tuple[bool, str]]) -> str | None:
    """Return the reason of the first check that failed, or None if none did."""
    return next((reason for failed, reason in checks if failed), None)


def _band_of_floats(got: np.ndarray, want: np.ndarray) -> str | None:
    """Hold two float arrays of one shape: finite values in the band, the rest exact."""
    nan = np.isnan(want)
    finite = np.isfinite(want)
    infinite = ~finite & ~nan
    zero = finite & (want == 0.0) & (got == 0.0)
    found = _first(
        [
            (not np.array_equal(np.isnan(got), nan), "NaN positions differ"),
            (
                not np.array_equal(np.isfinite(got), finite),
                "non-finite positions differ",
            ),
            (not np.array_equal(got[infinite], want[infinite]), "infinities differ"),
            (
                not np.array_equal(np.signbit(got[zero]), np.signbit(want[zero])),
                "the sign of a zero differs",
            ),
        ]
    )
    if found is not None:
        return found
    wanted = want[finite].astype(np.float64)
    gap = np.abs(got[finite].astype(np.float64) - wanted)
    allowed = JAX_BAND * np.maximum(np.abs(wanted), 1.0)
    if not np.any(gap > allowed):
        return None
    at = int(np.argmax(gap / allowed))
    return (
        f"a finite value stands outside the band: {gap[at]!r} from "
        f"{wanted[at]!r}, where {JAX_BAND} * max(|want|, 1) allows {allowed[at]!r}"
    )


def _arrays(got: np.ndarray, want: np.ndarray, *, band: bool) -> str | None:
    """Hold two arrays: shape and dtype exact, then bits, or the band on floats."""
    found = _first(
        [
            (got.shape != want.shape, f"shape {got.shape} is not {want.shape}"),
            (got.dtype != want.dtype, f"dtype {got.dtype} is not {want.dtype}"),
        ]
    )
    if found is not None:
        return found
    if got.dtype.kind != "f":
        return None if np.array_equal(got, want) else "values differ"
    if band:
        return _band_of_floats(got, want)
    width = f"i{got.dtype.itemsize}"
    same = bool(np.all(got.view(width) == want.view(width)))
    return None if same else "values differ in their bits"


def _float(got: float, want: float, *, at: str) -> str | None:
    """Hold one float: NaN, infinity and a zero's sign exact, a finite value banded."""
    if not (math.isfinite(want) and math.isfinite(got)):
        same = (math.isnan(want) and math.isnan(got)) or got == want
        return None if same else f"{at}: {got!r} is not {want!r}"
    if got == 0.0 and want == 0.0:
        same = math.copysign(1.0, got) == math.copysign(1.0, want)
        return None if same else f"{at}: the sign of a zero differs"
    return (
        None if _within(got, want) else f"{at}: {got!r} is outside the band of {want!r}"
    )


def _values(got: Any, want: Any, *, at: str) -> str | None:  # noqa: ANN401
    """Walk Python values: structure exact, finite floats within the band."""
    numbers = all(
        isinstance(one, int | float) and not isinstance(one, bool)
        for one in (got, want)
    )
    if numbers and (isinstance(got, float) or isinstance(want, float)):
        # As the exact walk's ``==`` does, a whole number stands for its float.
        return _float(float(got), float(want), at=at)
    if type(got) is not type(want):
        return f"{at}: {type(got).__name__} is not {type(want).__name__}"
    if isinstance(want, dict):
        if set(got) != set(want):
            return f"{at}: fields {sorted(got)} are not {sorted(want)}"
        pairs = [(got[key], one, f"{at}[{key!r}]") for key, one in want.items()]
    elif isinstance(want, list | tuple):
        if len(got) != len(want):
            return f"{at}: length {len(got)} is not {len(want)}"
        pairs = [
            (one, wanted, f"{at}[{index}]")
            for index, (one, wanted) in enumerate(zip(got, want, strict=True))
        ]
    else:
        return None if got == want else f"{at}: {got!r} is not {want!r}"
    return next(
        (
            found
            for one, wanted, where in pairs
            if (found := _values(one, wanted, at=where)) is not None
        ),
        None,
    )


def disagreement(
    got: Any,  # noqa: ANN401 -- arrays, jax arrays and Python values alike
    want: Any,  # noqa: ANN401
    *,
    band: bool | None = None,
) -> str | None:
    """Return why ``got`` does not agree with ``want``, or None where it does.

    ``band`` is the row's own (``banded()``) unless a caller states it. Exact
    is what the suite always meant: an array -- ``want`` a NumPy array -- equal
    in shape, dtype and every bit, and any other value equal by ``==``. In the
    band a finite float may stand within ``JAX_BAND * max(|want|, 1)``; NaN and
    null (``None``) positions, infinities, the sign of a zero, shapes, dtypes,
    types, field sets and lengths stay exact.
    """
    band = banded() if band is None else band
    if isinstance(want, np.ndarray) or hasattr(want, "__array__"):
        return _arrays(np.asarray(got), np.asarray(want), band=band)
    if not band:
        return None if got == want else "values differ"
    return _values(got, want, at="value")


def assert_agrees(
    got: Any,  # noqa: ANN401
    want: Any,  # noqa: ANN401
    what: str,
    *,
    band: bool | None = None,
) -> None:
    """Fail with ``what`` and the reason unless ``got`` agrees with ``want``."""
    found = disagreement(got, want, band=band)
    if found is not None:
        mode = (
            "within the JAX band" if (banded() if band is None else band) else "exactly"
        )
        pytest.fail(f"{what}: does not agree {mode}: {found}")


def ratio_holds(measured: float, recorded: float, *, band: bool | None = None) -> bool:
    """Return whether a measured agreement ratio holds to the one recorded for it.

    Exact (the locked row) is the ratchet as it always read: never above the
    record. In the band (the current row) a finite ratio may stand above the
    record by ``JAX_BAND * max(|recorded|, 1)``.
    """
    band = banded() if band is None else band
    if not band:
        # A NaN ratio holds to nothing: ``not nan > r`` alone would pass it.
        return math.isfinite(measured) and not measured > recorded
    return math.isfinite(measured) and (
        measured <= recorded or _within(measured, recorded)
    )
