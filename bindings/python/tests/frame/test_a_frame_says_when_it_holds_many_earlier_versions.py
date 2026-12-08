# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A frame says once when it is holding many earlier versions of per-period columns.

A model that writes one per-period column over and over keeps each earlier
version whole, so an audit export can show it: one column of memory a pass.
Retention stays the default (ruled 2026-12-08). At ten such versions the
frame says so, once, naming the three ways to hold less.
"""

from __future__ import annotations

import contextlib
import warnings

from gaspatchio import ActuarialFrame
from gaspatchio._warning import GaspatchioWarning

_SAID = "earlier versions of per-period columns"


def _rewritten(versions: int, *, retain: bool = True) -> list[str]:
    """Leave ``versions`` earlier per-period definitions; return what was said.

    The first line writes over the column the data arrived with, which is no
    calculated version, so ``versions`` earlier versions take one line more.
    """
    af = ActuarialFrame({"x": [[1.0, 2.0, 3.0], [4.0]]}, retain_superseded=retain)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(versions + 1):
            af.x = af.x * 1.0001 + 0.5
    return [str(w.message) for w in caught if issubclass(w.category, GaspatchioWarning)]


def _about_retention(said: list[str]) -> list[str]:
    return [message for message in said if _SAID in message]


def test_nine_earlier_versions_say_nothing() -> None:
    assert _about_retention(_rewritten(9)) == []


def test_the_tenth_says_so_once() -> None:
    said = _about_retention(_rewritten(10))
    assert len(said) == 1
    assert "holding 10 earlier versions" in said[0]


def test_twenty_still_say_so_once() -> None:
    assert len(_about_retention(_rewritten(20))) == 1


def test_a_frame_that_declined_retention_says_nothing() -> None:
    assert _about_retention(_rewritten(20, retain=False)) == []


def test_the_message_names_all_three_ways_to_hold_less() -> None:
    (said,) = _about_retention(_rewritten(10))
    assert "af.materialize()" in said
    assert "ActuarialFrame(..., retain_superseded=False)" in said
    assert "gspio audit export --no-retain-superseded" in said


def test_one_value_per_policy_is_not_counted() -> None:
    """A per-policy column rewritten is one value a policy, not a column a period."""
    af = ActuarialFrame({"x": [1.0, 2.0]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(13):
            af.x = af.x * 1.0001 + 0.5
    assert not [w for w in caught if _SAID in str(w.message)]


def test_a_frame_derived_from_one_that_said_so_does_not_say_it_again() -> None:
    af = ActuarialFrame({"x": [[1.0, 2.0, 3.0], [4.0]], "k": [1, 2]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(11):
            af.x = af.x * 1.0001 + 0.5
        af = af.filter(af.k > 0)
        for _ in range(5):
            af.x = af.x * 1.0001 + 0.5
    assert len([w for w in caught if _SAID in str(w.message)]) == 1


def test_the_values_are_what_they_were() -> None:
    """The warning changes nothing a model computes."""
    af = ActuarialFrame({"x": [[1.0, 2.0]]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(11):
            af.x = af.x * 2.0
    assert [w for w in caught if _SAID in str(w.message)]
    assert af.collect()["x"].to_list() == [[2048.0, 4096.0]]


def _said_with_freezes(plan: list[str]) -> list[str]:
    """Run ``plan`` ("w" writes over x, "m" freezes) and return what was said."""
    af = ActuarialFrame({"x": [[1.0, 2.0, 3.0], [4.0]]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for step in plan:
            if step == "m":
                af = af.materialize()
            else:
                af.x = af.x * 1.0001 + 0.5
    return _about_retention([str(w.message) for w in caught])


def test_a_freeze_releases_what_it_settled_so_fewer_are_held() -> None:
    """8 versions, a freeze, then 3 more: three are held, so nothing is said."""
    assert _said_with_freezes(["w"] * 9 + ["m"] + ["w"] * 3) == []


def test_after_a_freeze_only_what_is_held_counts() -> None:
    """After a freeze, ten more versions are what is held, and it is said once."""
    said = _said_with_freezes(["w"] * 9 + ["m"] + ["w"] * 11)
    assert len(said) == 1
    assert "holding 10 earlier versions" in said[0]


def test_a_freeze_after_every_pass_never_says_it() -> None:
    assert _said_with_freezes(["w", "m"] * 40) == []


def test_a_warning_raised_as_an_error_leaves_the_write_whole() -> None:
    """The tenth write is applied and recorded before anything is said."""
    af = ActuarialFrame({"x": [[1.0, 2.0]]})
    for _ in range(10):
        af.x = af.x * 2.0
    with warnings.catch_warnings():
        warnings.simplefilter("error", GaspatchioWarning)
        with contextlib.suppress(GaspatchioWarning):
            af.x = af.x * 2.0
    assert len(af.graph.versions("x")) == 11
    assert af.collect()["x"].to_list() == [[2048.0, 4096.0]]


def test_the_message_says_collect_keeps_them_and_materialize_releases_them() -> None:
    (said,) = _about_retention(_rewritten(10))
    assert "collect() keeps them" in said
    assert "releases the versions" in said
