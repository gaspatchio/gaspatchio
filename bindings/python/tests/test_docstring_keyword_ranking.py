# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""A multi-state question finds ``StateGraph`` among the docstrings, by keyword.

The published ``gspio docs`` index is built by the docs service from this
package's docstrings and serves released versions only, so an unreleased
docstring cannot be asked for live. This rebuilds the docstring part of that
index -- the same parser, the same walk (the package, never ``tests/`` or a
hidden directory), mix's public filter including its exception for a private
base a public class inherits (``_GeneratedProxySurface``), and one text per
chunk: the overview and each fenced example -- and ranks it by BM25.

What this does not check: the CLI's default ranking, which is a vector search
over embeddings (keyword search runs only as the fallback when the embedder is
down); the markdown docs, snippets and models the index also holds; and Lance's
own full-text scorer, which this BM25 only approximates. The live index after
release is the acceptance for those.
"""

from __future__ import annotations

import ast
import math
import os
import re
from collections import Counter
from functools import cache
from pathlib import Path

import pytest

import gaspatchio
from gaspatchio.examples.docstrings.parse import GaspatchioDocstringParser

PACKAGE = Path(gaspatchio.__file__).parent
TOKEN = re.compile(r"[a-z0-9]+")
DEFAULT_RESULTS = 10  # gspio docs --limit


def _is_private(name: str) -> bool:
    dunder = name.startswith("__") and name.endswith("__") and len(name) > 4
    return name.startswith("_") and not dunder


def _base_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    return None


def _public_facing_private_bases(files: list[Path]) -> frozenset[str]:
    """Private classes some public class inherits, followed through private bases."""
    inherited: set[str] = set()
    private_bases_of: dict[str, set[str]] = {}
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, ValueError, OSError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = {n for b in node.bases if (n := _base_name(b)) and _is_private(n)}
            if _is_private(node.name):
                private_bases_of.setdefault(node.name, set()).update(bases)
            else:
                inherited.update(bases)
    frontier = set(inherited)
    while frontier:
        frontier = {
            base
            for name in frontier
            for base in private_bases_of.get(name, set())
            if base not in inherited
        }
        inherited.update(frontier)
    return frozenset(inherited)


def _is_public(object_path: str, reachable: frozenset[str]) -> bool:
    names = object_path.split(".")[1:]  # [0] is the module file stem
    return all(
        not _is_private(name) or (name in reachable and i < len(names) - 1)
        for i, name in enumerate(names)
    )


def _source_files() -> list[Path]:
    files: list[Path] = []
    for directory, subdirectories, names in os.walk(PACKAGE):
        subdirectories[:] = [
            d for d in subdirectories if d != "tests" and not d.startswith(".")
        ]
        files += [Path(directory) / n for n in names if n.endswith(".py")]
    return sorted(files)


@cache
def _indexed_chunks() -> tuple[tuple[str, Counter[str]], ...]:
    parser = GaspatchioDocstringParser()
    files = _source_files()
    reachable = _public_facing_private_bases(files)
    chunks: list[tuple[str, Counter[str]]] = []
    for path in files:
        for doc in parser.process_file(path):
            if not _is_public(doc.object_path, reachable):
                continue
            where = f"{path.relative_to(PACKAGE).as_posix()}::{doc.object_path}"
            overview = "\n\n".join(
                part for part in (doc.short_description, doc.long_description) if part
            )
            texts = [overview or doc.raw_docstring]
            texts += [example.snippet for example in doc.examples]
            chunks += [(where, Counter(TOKEN.findall(t.lower()))) for t in texts]
    return tuple(chunks)


def _ranked(query: str) -> list[str]:
    chunks = _indexed_chunks()
    count = len(chunks)
    mean_length = sum(sum(c.values()) for _, c in chunks) / count
    holding = Counter(term for _, c in chunks for term in c)
    best: dict[str, float] = {}
    for where, terms in chunks:
        length = sum(terms.values())
        score = 0.0
        for term in TOKEN.findall(query.lower()):
            if term not in terms:
                continue
            idf = math.log(1 + (count - holding[term] + 0.5) / (holding[term] + 0.5))
            tf = terms[term]
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * length / mean_length))
        best[where] = max(score, best.get(where, 0.0))
    return sorted(best, key=best.__getitem__, reverse=True)[:DEFAULT_RESULTS]


STATE_GRAPH = "multistate/graph.py::graph.StateGraph"
STATE_GRAPH_MATERIAL = (
    "multistate/",
    "tutorials/patterns/disability-income/",
)


def test_a_method_of_a_private_base_a_public_class_inherits_is_indexed() -> None:
    """Kept as mix keeps it: ``_GeneratedProxySurface.cum_prod`` is indexed."""
    paths = {where.split("::")[1] for where, _ in _indexed_chunks()}
    assert any(p.startswith("_generated_proxy._GeneratedProxySurface.") for p in paths)
    assert "_generated_proxy._GeneratedProxySurface" not in paths


class TestStateGraphDocstringsRankByKeyword:
    """Keyword fallback over docstrings only, not the CLI's default vector ranking.

    Found means among the ten results ``gspio docs`` returns by default. A
    phrase must also put state-graph material first; a door's name need not,
    since a long docstring loses on length to a short one sharing a word
    (``grid`` ranks behind ``Schedule``).
    """

    @pytest.mark.parametrize(
        ("query", "door"),
        [
            ("StateGraph.occupancy", "occupancy"),
            ("StateGraph.cashflow", "cashflow"),
            ("StateGraph.held_reserve", "held_reserve"),
            ("StateGraph.reserve", "reserve"),
            ("StateGraph.grid", "grid"),
        ],
    )
    def test_each_door_is_found_by_name(self, query: str, door: str) -> None:
        ranked = _ranked(query)
        assert f"{STATE_GRAPH}.{door}" in ranked, ranked

    @pytest.mark.parametrize(
        ("query", "expected"),
        [
            ("disabled life reserve", f"{STATE_GRAPH}.held_reserve"),
            ("waiting period", f"{STATE_GRAPH}.clock"),
            ("months on claim", f"{STATE_GRAPH}.time_in"),
        ],
    )
    def test_an_actuarial_phrase_lands_on_state_graph(
        self, query: str, expected: str
    ) -> None:
        ranked = _ranked(query)
        assert expected in ranked, ranked
        assert ranked[0].startswith(STATE_GRAPH_MATERIAL), ranked
