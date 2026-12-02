# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""An error the framework re-raises keeps its type and every field it carries.

Three doors put a sentence of their own in front of what a model's line
raised: setting a column, a select, and a declared method on a column proxy.
Each rebuilt the error from the new message alone. An error built from more
than a message -- a ``LoweringError`` is built from the refusing node and the
reason -- then reached the user as a ``TypeError`` about the constructor's
arguments, and one built with keywords -- a ``ValidationError``'s context and
the line it points at -- arrived with them emptied.
"""

from __future__ import annotations

import re

import polars as pl
import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._authoring.emit import deferred
from gaspatchio._semantic.ir import Call, Col
from gaspatchio.errors import SourceLocation, ValidationError
from gaspatchio.frame.lowering.polars import LoweringError

_WHERE = SourceLocation(
    file_path="model.py",
    line_number=12,
    function_name="main",
    source_line="af.x = rate",
)


def test_a_validation_error_setting_a_column_keeps_its_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AF_ERROR_MODE", "enhanced")
    af = ActuarialFrame({"a": [1.0]})

    def refuse(_frame: ActuarialFrame, _value: object) -> pl.Expr:
        error = ValidationError(
            "a probability is between 0 and 1.",
            parameter_name="rate",
            provided_value=1.5,
            valid_options=["0.0 to 1.0"],
        )
        error.source_location = _WHERE
        raise error

    monkeypatch.setattr(ActuarialFrame, "_convert_to_expr", refuse)

    with pytest.raises(ValidationError) as caught:
        af["x"] = 1.5

    error = caught.value
    assert str(error).startswith(
        "Error setting column 'x': a probability is between 0 and 1."
    )
    assert error.context.parameter_name == "rate"
    assert error.context.provided_value == 1.5
    assert error.context.valid_options == ["0.0 to 1.0"]
    assert error.source_location == _WHERE


def test_a_declared_method_on_an_unknown_call_keeps_its_refusal() -> None:
    """A fold along the periods asks its receiver's shape, which lowers it.

    The unknown call's ``LoweringError`` is what that raises, and the
    method's own re-raise rebuilt it from its message alone.
    """
    af = ActuarialFrame(pl.DataFrame({"attained_age": [40, 41]}))
    typo = Call("test.typo", (Col("attained_age"),))
    with pytest.raises(LoweringError, match=re.escape("call 'test.typo'")) as caught:
        deferred(typo, af).cum_prod()
    assert str(caught.value).startswith("Error calling gaspatchio method 'cum_prod'")
    assert caught.value.node == typo
    assert caught.value.proxy_info["method"] == "cum_prod"  # type: ignore[attr-defined]
