# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A grouped sum of doubles goes through ``reduce_by_keys``, so its bits repeat.

Polars adds a group's doubles in whatever order its threads finish. This reads
the package's source for a sum, or anything built on one, written directly in a
``group_by``. It sees a sum spelled inside the ``agg`` call, not one built
earlier and passed in by name.
"""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

import gaspatchio

PACKAGE = Path(gaspatchio.__file__).parent
ADDS = {"sum", "mean", "std", "var", "product", "dot", "cum_sum"}

# Each of these adds whole numbers or yes/no answers, which have no last digit
# to lose. A sum of doubles never belongs here: send it through the helper.
COUNTS = {
    "frame/lowering/state_graph_refusal.py": 1,
    "grading/_delivery.py": 2,
    "grading/_report.py": 1,
    "grading/_rule.py": 2,
}


def _on_a_group_by(call: ast.Call) -> bool:
    return any(
        isinstance(node, ast.Attribute) and node.attr == "group_by"
        for node in ast.walk(call.func)
    )


def _adds(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ADDS
    )


def _direct_sums(source: str) -> int:
    """Count the ``group_by`` calls in ``source`` that add values themselves."""
    found = 0
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr == "agg" and _on_a_group_by(node):
            inside = [*node.args, *(keyword.value for keyword in node.keywords)]
            found += any(_adds(part) for arg in inside for part in ast.walk(arg))
        elif node.func.attr in ADDS:
            on = node.func.value
            found += (
                isinstance(on, ast.Call)
                and isinstance(on.func, ast.Attribute)
                and on.func.attr == "group_by"
            )
    return found


def test_the_scan_sees_both_spellings() -> None:
    """The guard is only worth having if it can fail."""
    assert _direct_sums('df.group_by("k").agg(pl.col("v").sum())') == 1
    assert _direct_sums('df.group_by("k").agg(total=pl.col("v").mean())') == 1
    assert _direct_sums('df.group_by("k").sum()') == 1
    assert _direct_sums('df.group_by("k").agg(pl.len()).sort("k")') == 0


def test_no_new_grouped_sum_skips_the_helper() -> None:
    """A new direct sum either moves to ``reduce_by_keys`` or adds whole numbers."""
    found = Counter(
        {
            path.relative_to(PACKAGE).as_posix(): _direct_sums(
                path.read_text(encoding="utf-8")
            )
            for path in PACKAGE.rglob("*.py")
            if path.relative_to(PACKAGE).parts[0] not in {"tutorials", "_skills"}
        }
    )
    assert +found == Counter(COUNTS), (
        "A grouped sum of doubles must use gaspatchio._grouped.reduce_by_keys. "
        "If this one adds whole numbers, record it in COUNTS."
    )
