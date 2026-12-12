# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Section 12.6's masking of an operation tree, in the standard library alone.

One place, read by ``identity.py`` for the formulas-only fingerprint and by the
reader for a state graph's identity. ``masked`` writes a tree as the producer's
own ``formulas_tree`` writes it: every node rebuilt from its named members, so
a key the format does not name is not hashed, and each content attribute's
value replaced by the text "masked", whatever it held, a null included. A key
the call does not carry stays absent: whether a conditional key is present at
all is part of the tree.
"""

from __future__ import annotations

from typing import Any

# The attributes that name a value object's content, by the identifier
# carrying them; and the families that name it under one key on every member.
# Each family's prefix matches the bare call as well where it has no dot.
_MASKED_BY_NAME: dict[str, tuple[str, ...]] = {
    "lookup": ("table_fingerprint",),
    "lookup.interpolated": ("table_fingerprint",),
    "join": ("right_fingerprint",),
    "mortality.at": ("mortality", "table_fingerprint"),
    "projection_set": ("schedule_source_sha",),
    "injected": ("content", "origin"),
}
_MASKED_BY_PREFIX: tuple[tuple[str, str], ...] = (
    ("curve.", "curve"),
    ("schedule.", "schedule"),
    ("projection_frame.", "schedule"),
    ("rollforward", "schedule"),
    ("state_graph", "schedule"),
    ("state_graph", "bases"),
)
# A projection built from a schedule restates the schedule's start and
# frequency beside its digest, so they go with it, on a call carrying it alone.
_SCHEDULE_FORM = "schedule_source_sha"
_SCHEDULE_RESTATES = ("start", "frequency")


def _masked_keys(name: str, attrs: dict[str, Any]) -> set[str]:
    """Return the keys of a call's attributes that section 12.6 masks."""
    hidden = set(_MASKED_BY_NAME.get(name, ()))
    hidden |= {key for prefix, key in _MASKED_BY_PREFIX if name.startswith(prefix)}
    if _SCHEDULE_FORM in hidden and _SCHEDULE_FORM in attrs:
        hidden |= set(_SCHEDULE_RESTATES)
    return hidden


def masked(tree: dict[str, Any]) -> dict[str, Any]:
    """Return ``tree`` with every content attribute's value replaced by "masked"."""
    kind = tree["op"]
    if kind in {"col", "state"}:
        return {"op": kind, "name": tree["name"]}
    if kind == "lit":
        return {"op": kind, **_literal_member(tree)}
    if kind == "binop":
        return {
            "op": kind,
            "kind": tree["kind"],
            "left": masked(tree["left"]),
            "right": masked(tree["right"]),
        }
    if kind == "when_then":
        return {
            "op": kind,
            **{key: masked(tree[key]) for key in ("cond", "then", "otherwise")},
        }
    if kind == "call":
        attrs = tree.get("attrs", {})
        hidden = _masked_keys(tree["name"], attrs)
        return {
            "op": kind,
            "name": tree["name"],
            "args": [masked(arg) for arg in tree.get("args", [])],
            "attrs": {
                key: "masked" if key in hidden else value
                for key, value in attrs.items()
            },
        }
    if kind == "time_in":
        return {"op": kind, "state": tree["state"]}
    if kind == "at_entry":
        return {"op": kind, "name": tree["name"]}
    if kind == "engine_native":
        return {
            "op": kind,
            "engine": tree["engine"],
            "text": tree["text"],
            "deps": list(tree.get("deps", [])),
        }
    raise ValueError(f"not an operation tree: {kind}")


def _literal_member(tree: dict[str, Any]) -> dict[str, Any]:
    """Return the one member a literal holds its value under."""
    for key in ("date", "values", "value"):
        if key in tree:
            return {key: tree[key]}
    raise ValueError("a literal names no value")
