# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A window written through the escape, as 1.0.0 advised, runs for one more release.

1.0.0 declared no window, and its own refusal told modellers to write
``af.x.polars_native().list.head(n)``; its curves page taught
``polars_native().list.tail``. ``list.slice`` is declared now, with ``head``
and ``tail`` as its spellings, so the escape spelling is a second record of a
calculation the vocabulary names. It still runs in this release, recorded as
Polars text exactly as 1.0.0 recorded it, and says once at the line that it
is refused from the next release. Every other covered method is refused as
before.

The expected values are the published 1.0.0 wheel's own output for these
lines on this book.
"""

from __future__ import annotations

import json
import warnings
from typing import TYPE_CHECKING, Any

import pytest

from gaspatchio import ActuarialFrame
from gaspatchio._semantic.ir import EngineNative
from gaspatchio._warning import GaspatchioWarning, SpellingRemovedNextReleaseWarning
from gaspatchio.frame.graph import GraphExporter
from gaspatchio.frame.graph.graph_builder import fold

if TYPE_CHECKING:
    from collections.abc import Callable

# A jagged book: three periods, one, none, five.
_BOOK = {
    "policy_id": [1, 2, 3, 4],
    "x": [[10.0, 20.0, 30.0], [5.0], [], [1.0, 2.0, 3.0, 4.0, 5.0]],
}

_LINES: dict[str, tuple[Callable[[ActuarialFrame], object], list[list[float]]]] = {
    "head": (
        lambda af: af.x.polars_native().list.head(2),
        [[10.0, 20.0], [5.0], [], [1.0, 2.0]],
    ),
    "tail": (
        lambda af: af.x.polars_native().list.tail(2),
        [[20.0, 30.0], [5.0], [], [4.0, 5.0]],
    ),
    "slice": (
        lambda af: af.x.polars_native().list.slice(1, 2),
        [[20.0, 30.0], [], [], [2.0, 3.0]],
    ),
}


def _written(name: str) -> ActuarialFrame:
    af = ActuarialFrame(_BOOK)
    with pytest.warns(SpellingRemovedNextReleaseWarning):
        af.y = _LINES[name][0](af)
    return af


@pytest.mark.parametrize("name", list(_LINES))
def test_the_values_are_1_0_0_s_own(name: str) -> None:
    assert _written(name).collect()["y"].to_list() == _LINES[name][1]


@pytest.mark.parametrize("name", list(_LINES))
def test_it_warns_once_at_the_line_and_never_when_the_plan_runs(name: str) -> None:
    af = ActuarialFrame(_BOOK)
    with warnings.catch_warnings(record=True) as heard:
        warnings.simplefilter("always")
        af.y = _LINES[name][0](af)
        af.collect()
        af.collect()
    said = [
        w for w in heard if issubclass(w.category, SpellingRemovedNextReleaseWarning)
    ]
    assert len(said) == 1, [str(w.message) for w in said]
    assert said[0].filename == __file__  # the modeller's line, not the framework's
    message = str(said[0].message)
    assert "Drop .polars_native() from this line" in message
    assert "from the next release it is refused" in message


def test_the_warning_is_shown_by_default_and_filtered_as_either_class() -> None:
    """A FutureWarning, which Python shows by default outside __main__ too."""
    assert issubclass(SpellingRemovedNextReleaseWarning, FutureWarning)
    assert issubclass(SpellingRemovedNextReleaseWarning, GaspatchioWarning)
    assert not issubclass(SpellingRemovedNextReleaseWarning, DeprecationWarning)


@pytest.mark.parametrize("name", list(_LINES))
def test_the_record_is_polars_text_as_on_1_0_0(name: str) -> None:
    af = _written(name)
    node = fold(af).op_trees["y@1"]
    assert isinstance(node, EngineNative)
    assert node.engine == "polars"
    assert "list.slice" in node.text
    artifact: dict[str, Any] = json.loads(
        GraphExporter(af).export(profile="executable")
    )
    (written,) = [n for n in artifact["nodes"] if n["id"] == "y@1"]
    assert written["tier"] == "engine_native"
    assert written["engines"] == ["polars"]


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
    with warnings.catch_warnings():
        warnings.simplefilter("error", SpellingRemovedNextReleaseWarning)
        with pytest.raises(ValueError, match=rf"{method!r} as you have written it"):
            call(receiver.polars_native())
