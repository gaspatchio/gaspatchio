# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Mortality-specific Literal types + validation helpers."""

from __future__ import annotations

from numbers import Integral, Real
from typing import Literal

AgeBasis = Literal["age_last_birthday", "age_nearest_birthday"]
"""The age definition a mortality table's rates were built on.

``"age_last_birthday"`` or ``"age_nearest_birthday"``. A ``MortalityTable``
records it so two tables on different bases never pass for the same
calculation; ``.at(age_basis=...)`` checks a lookup against it.
"""

Structure = Literal["aggregate", "select_ultimate", "joint"]
"""How a mortality table is keyed, which decides what ``.at(...)`` needs.

``"aggregate"`` needs ``age``; ``"select_ultimate"`` needs ``age`` and
``duration``, with duration held at the table's ``select_period``; ``"joint"``
needs two ages, ``age_1`` and ``age_2``. Any other dimension the table
carries, such as gender, is passed by name.
"""

_VALID_AGE_BASES: frozenset[str] = frozenset(
    {"age_last_birthday", "age_nearest_birthday"}
)
_VALID_STRUCTURES: frozenset[str] = frozenset({"aggregate", "select_ultimate", "joint"})


def validate_age_basis(value: str) -> None:
    """Raise ValueError if `value` is not a recognised age basis."""
    if value not in _VALID_AGE_BASES:
        msg = f"unknown age_basis {value!r}; expected one of {sorted(_VALID_AGE_BASES)}"
        raise ValueError(msg)


def validate_structure(value: str) -> None:
    """Raise ValueError if `value` is not a recognised structure."""
    if value not in _VALID_STRUCTURES:
        msg = (
            f"unknown structure {value!r}; expected one of {sorted(_VALID_STRUCTURES)}"
        )
        raise ValueError(msg)


def _whole_number(value: object) -> int | None:
    """Return ``value`` as an int where it is a whole number, else None.

    ``5.0`` is five, and so is a NumPy 5; ``5.5``, NaN and True are not a
    number of durations.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        number = float(value)
        return int(number) if number.is_integer() else None
    return None


def validate_select_period(structure: str, select_period: object) -> int | None:
    """Enforce the structure <-> select_period coupling, and return the period.

    select_period is required for structure='select_ultimate' and
    forbidden for the other structures. It is a whole number of durations,
    and comes back as an int however it was written, because the read that
    holds a duration at it, and the record of that read, take only an int.
    """
    if structure == "select_ultimate":
        if select_period is None:
            msg = "select_period is required when structure='select_ultimate'"
            raise ValueError(msg)
        period = _whole_number(select_period)
        if period is None or period < 1:
            msg = (
                "select_period must be a positive integer, the last duration the "
                f"table holds select rates for; got {select_period!r}"
            )
            raise ValueError(msg)
        return period
    if select_period is not None:
        msg = (
            f"select_period only valid for structure='select_ultimate'; "
            f"got structure={structure!r}"
        )
        raise ValueError(msg)
    return None


__all__ = [
    "AgeBasis",
    "Structure",
    "validate_age_basis",
    "validate_select_period",
    "validate_structure",
]
