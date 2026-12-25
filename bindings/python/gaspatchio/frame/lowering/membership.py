# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0
"""Membership of a set, where the value and the members are both numbers.

A whole number beside a decimal is one kind to a formula: ``af.age`` tested
against ``[40.0, 45.0]`` is a question with an answer. Polars 2 refuses the
pair unless one side is converted, where Polars 1 compared both as Float64.
This module makes that conversion, for that pair and no other, so every
other pair Polars refuses is still refused.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl

if TYPE_CHECKING:
    from collections.abc import Sequence


def is_member(
    value: pl.Expr,
    members: Sequence[Any],
    *,
    held: pl.DataType | None = None,
    nulls_equal: bool = False,
) -> pl.Expr:
    """Test ``value`` for membership of the numbers, texts or dates written out.

    Args:
        value: The value to test, one per row (or a list's own element).
        members: The set, as written.
        held: The type ``value`` holds. Without one, a set of numbers is
            settled when Polars plans the query and knows the type.
        nulls_equal: Whether a null is a member of a set that holds one.

    """
    if not any(_is_number(member) for member in members):
        return value.is_in(members, nulls_equal=nulls_equal)
    if held is not None:
        return _tested(value, held, members, nulls_equal=nulls_equal)
    return value.pipe_with_dtype(
        lambda planned, dtype: _tested(planned, dtype, members, nulls_equal=nulls_equal)
    )


def is_member_of_column(
    value: pl.Expr,
    members: pl.Expr,
    *,
    held: pl.DataType | None,
    member: pl.DataType | None,
    nulls_equal: bool = False,
) -> pl.Expr:
    """Test ``value`` for membership of the set each row's ``members`` holds.

    Args:
        value: The value to test, one per row.
        members: The column holding the set.
        held: The type ``value`` holds, or None where it is not known.
        member: The type ``members`` holds, or None where it is not known.
        nulls_equal: Whether a null is a member of a set that holds one.

    """
    element = member.inner if isinstance(member, pl.List) else member
    if isinstance(element, pl.DataType) and held is not None:
        if held.is_float() and _is_exact(element):
            as_float = (
                pl.List(pl.Float64) if isinstance(member, pl.List) else pl.Float64()
            )
            members = members.cast(as_float)
        elif _is_exact(held) and element.is_float():
            value = value.cast(pl.Float64)
    return value.is_in(members, nulls_equal=nulls_equal)


def _tested(
    value: pl.Expr,
    held: pl.DataType,
    members: Sequence[Any],
    *,
    nulls_equal: bool,
) -> pl.Expr:
    if held.is_float() and not any(isinstance(member, float) for member in members):
        members = [float(m) if _is_number(m) else m for m in members]
    elif _is_exact(held) and any(isinstance(member, float) for member in members):
        value = value.cast(pl.Float64)
    return value.is_in(members, nulls_equal=nulls_equal)


def _is_number(member: object) -> bool:
    return isinstance(member, (int, float)) and not isinstance(member, bool)


def _is_exact(dtype: pl.DataType) -> bool:
    """Say whether a type holds whole numbers or fixed-point decimals."""
    return dtype.is_integer() or dtype.is_decimal()
