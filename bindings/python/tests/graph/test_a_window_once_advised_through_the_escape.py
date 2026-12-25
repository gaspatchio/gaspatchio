# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A window written through the escape is refused, and the direct spelling agrees.

1.0.0 declared no window, and its own refusal told modellers to write
``af.x.polars_native().list.head(n)``; its curves page taught
``polars_native().list.tail``. 1.1 declared ``list.slice``, with ``head`` and
``tail`` as its spellings, ran the escape spelling for one more release and
warned at the line that the next would refuse it. It is refused now, as every
other method the vocabulary names is, and the refusal says what to write.

The expected values are the published 1.0.0 wheel's own output for the escape
spelling on this book, so a model that follows the refusal keeps its numbers.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from gaspatchio import ActuarialFrame

if TYPE_CHECKING:
    from collections.abc import Callable

# A jagged book: three periods, one, none, five.
_BOOK = {
    "policy_id": [1, 2, 3, 4],
    "x": [[10.0, 20.0, 30.0], [5.0], [], [1.0, 2.0, 3.0, 4.0, 5.0]],
}

_LINES: dict[str, tuple[Callable[[Any], Any], list[list[float]]]] = {
    "head": (lambda x: x.list.head(2), [[10.0, 20.0], [5.0], [], [1.0, 2.0]]),
    "tail": (lambda x: x.list.tail(2), [[20.0, 30.0], [5.0], [], [4.0, 5.0]]),
    "slice": (lambda x: x.list.slice(1, 2), [[20.0, 30.0], [], [], [2.0, 3.0]]),
}


@pytest.mark.parametrize("name", list(_LINES))
def test_the_escape_spelling_is_refused_and_says_what_to_write(name: str) -> None:
    af = ActuarialFrame(_BOOK)
    with pytest.raises(ValueError, match=rf"'list\.{name}' as you have") as refused:
        _LINES[name][0](af.x.polars_native())
    message = str(refused.value)
    assert f"af.<column>.list.{name}(...)" in message
    assert "Drop .polars_native() from this line" in message


@pytest.mark.parametrize("name", list(_LINES))
def test_the_direct_spelling_gives_the_values_the_escape_gave(name: str) -> None:
    af = ActuarialFrame(_BOOK)
    af.y = _LINES[name][0](af.x)
    assert af.collect()["y"].to_list() == _LINES[name][1]


@pytest.mark.parametrize(
    ("method", "call"),
    [
        ("round", lambda native: native.round(2)),
        ("list.sum", lambda native: native.list.sum()),
    ],
)
def test_every_other_covered_method_is_still_refused(
    method: str, call: Callable[[Any], object]
) -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0]], "v": [1.234]})
    receiver = af.v if method == "round" else af.x
    with pytest.raises(ValueError, match=rf"{method!r} as you have written it"):
        call(receiver.polars_native())
