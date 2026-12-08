# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The grade's idiom theme: the code a reviewer of the model would ask to have changed.

Read from the model's source -- the entry file and the local modules it
imports -- and never by running it, so ``--only idiom`` answers in the time
it takes to parse a few files. Two rules in 1.0.0 (decided 2026-11-20), each
of which met its bar on the 154 graded models before it was built:

- **I1, a step the engine cannot see into** -- ``map_elements``,
  ``map_batches``, ``apply``, ``rolling_map``, ``map_rows``, ``map_groups``.
  The record cannot say what made those numbers (*Audit by default*). It is a
  finding even where gaspatchio has nothing to write it with yet.
- **I2, a loop over data** -- a ``for`` over ``range``, ``iter_rows`` or a
  column's ``to_list``, where a column expression belongs (*Optimize for the
  laptop*). A loop that is a recursion the engine has no primitive for -- two
  states reading each other, or a floor -- is not a finding: a reviewer
  cannot ask for what the product does not have. A column that only holds
  another's value in the same period is that state under a second name, and a
  chain of states that never reads back is one accumulate per state, so
  neither makes a loop coupled (ruled 2026-11-26). Probability moving between
  states, with recovery or with rates keyed on the state, is a ``StateGraph``.
  The finding names the one loop the skills ask for: a sweep matching a
  source's unstable step in its own order, which it still counts (ruled
  2026-11-27).

A module that will not parse, or is imported by a route a reading cannot
follow (``importlib``, ``exec``), is not read: the scan says what it found,
not that there is nothing else.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["IdiomFinding", "IdiomScan", "idiom_findings", "scan_the_idiom"]

_OPAQUE: Final = frozenset(
    {"map_elements", "map_batches", "apply", "rolling_map", "map_rows", "map_groups"}
)
_OVER_DATA: Final = frozenset({"iter_rows", "to_list"})
_FLOORS: Final = frozenset({"clip", "max", "min", "max_horizontal", "min_horizontal"})
# What a loop over a count reads the data by: a projection's shift, or a
# value picked out by the count.
_SHIFTS: Final = frozenset(
    {"previous_period", "next_period", "at_period", "shift", "get"}
)
# The shifts that read a column at another period.
_PERIOD_SHIFTS: Final = _SHIFTS - {"get"}


@dataclass(frozen=True, slots=True)
class IdiomFinding:
    """One place in the model's source a reviewer would ask to have changed."""

    code: str
    file: str
    line: int
    message: str


@dataclass(frozen=True, slots=True)
class IdiomScan:
    """What the scan found, and what it could not read.

    Attributes:
        findings: The findings, by file reached and then by line.
        not_read: Each local module not read, with why: outside the model's
            directory, or not parsing.
        entry_unread: Why the model's own file could not be read, or None.

    """

    findings: list[IdiomFinding]
    not_read: list[tuple[str, str]]
    entry_unread: str | None


def idiom_findings(entry: Path) -> list[IdiomFinding]:
    """Return the idiom findings in ``entry`` and the local modules it imports."""
    return scan_the_idiom(entry).findings


def scan_the_idiom(entry: Path) -> IdiomScan:
    """Scan ``entry`` and the local modules it imports; say what was not read.

    Only files inside ``entry``'s directory are read: a symlink or a
    relative import that leads outside it is named as not read, never
    followed. A file is named relative to ``entry``'s directory.
    """
    root = entry.parent.resolve()
    found: list[IdiomFinding] = []
    not_read: list[tuple[str, str]] = []
    seen: set[Path] = set()
    waiting = [entry]
    entry_unread: str | None = None
    while waiting:
        path = waiting.pop(0)
        name = _named(path, root)
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if not resolved.is_relative_to(root):
            not_read.append((name, "outside the model's directory"))
            continue
        tree, why = _parsed(resolved)
        if tree is None:
            if path is entry:
                entry_unread = f"{name} {why}"
            else:
                not_read.append((name, why))
            continue
        found.extend(_in(tree, name))
        waiting.extend(_local_imports(tree, path.parent, root))
    return IdiomScan(findings=found, not_read=not_read, entry_unread=entry_unread)


def _named(path: Path, root: Path) -> str:
    """Name ``path`` relative to the model's directory, as written, not resolved."""
    absolute = path if path.is_absolute() else path.absolute()
    try:
        return absolute.relative_to(root).as_posix()
    except ValueError:
        return absolute.as_posix()


def _parsed(path: Path) -> tuple[ast.Module | None, str]:
    """Parse ``path``; return its tree, or None and why it could not be read."""
    try:
        source = path.read_bytes()
    except OSError as unread:
        return None, f"could not be read ({unread.strerror})"
    try:
        # From bytes, so the file's own encoding declaration is honoured.
        return ast.parse(source, filename=str(path)), ""
    except SyntaxError as broken:
        return None, f"does not parse (line {broken.lineno})"
    except (ValueError, RecursionError, MemoryError) as broken:
        return None, f"could not be read ({type(broken).__name__})"


def _local_imports(tree: ast.Module, here: Path, root: Path) -> list[Path]:
    """Return the files of the modules ``tree`` imports that sit beside the model."""
    names: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend((alias.name, 0) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            names.append((base, node.level))
            names.extend(
                (f"{base}.{alias.name}" if base else alias.name, node.level)
                for alias in node.names
            )
    found: list[Path] = []
    for name, level in names:
        start = here if level else root
        for _ in range(max(0, level - 1)):
            start = start.parent
        parts = [part for part in name.split(".") if part]
        if not parts:
            continue
        target = start.joinpath(*parts)
        found.extend(
            candidate
            for candidate in (target.with_suffix(".py"), target / "__init__.py")
            if candidate.is_file()
        )
    return found


def _in(tree: ast.Module, name: str) -> list[IdiomFinding]:
    """Return one file's findings, by line."""
    handed = _functions_handed_to_the_engine(tree)
    found: list[IdiomFinding] = []
    for node, enclosing in _with_the_function_around(tree):
        if isinstance(node, ast.Call) and _called(node) in _OPAQUE:
            found.append(_opaque(node, name))
        elif (
            isinstance(node, ast.For)
            and enclosing not in handed
            and _over_data(node)
            and not _a_recursion_without_a_primitive(node)
        ):
            found.append(_loop(node, name))
    return sorted(found, key=lambda finding: (finding.line, finding.code))


def _with_the_function_around(tree: ast.Module) -> list[tuple[ast.AST, str | None]]:
    """Return every node with the name of the nearest function it sits in."""
    found: list[tuple[ast.AST, str | None]] = []
    waiting: list[tuple[ast.AST, str | None]] = [(tree, None)]
    while waiting:
        node, enclosing = waiting.pop()
        found.append((node, enclosing))
        inner = (
            node.name
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            else enclosing
        )
        waiting.extend((child, inner) for child in ast.iter_child_nodes(node))
    return found


def _functions_handed_to_the_engine(tree: ast.Module) -> set[str]:
    """Return the names of the functions an opaque call hands to the engine."""
    handed: set[str] = set()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _called(node) in _OPAQUE):
            continue
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
            for part in ast.walk(argument):
                if isinstance(part, ast.Name):
                    handed.add(part.id)
                elif isinstance(part, ast.Attribute):
                    handed.add(part.attr)
    return handed


def _called(node: ast.Call) -> str | None:
    """Return the name a call is made by: its attribute, or its bare name."""
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return None


def _over_data(loop: ast.For) -> bool:
    """Whether a ``for`` loops over rows, a column's values, or a count of them.

    A loop over a count is over data where its body reads data by it -- a
    projection's shift, or a value picked out by the count. One that only
    names columns by it (``af[f"p{s}"] = ...``) is not.
    """
    over = loop.iter
    if not isinstance(over, ast.Call):
        return False
    if isinstance(over.func, ast.Attribute) and over.func.attr in _OVER_DATA:
        return True
    if not (isinstance(over.func, ast.Name) and over.func.id == "range"):
        return False
    counter = {node.id for node in ast.walk(loop.target) if isinstance(node, ast.Name)}
    for node in ast.walk(loop):
        if isinstance(node, ast.Call) and _called(node) in _SHIFTS:
            return True
        if (
            isinstance(node, ast.Subscript)
            and not _holds_text(node.slice)
            and {part.id for part in ast.walk(node.slice) if isinstance(part, ast.Name)}
            & counter
        ):
            return True
    return False


def _holds_text(node: ast.expr) -> bool:
    """Whether an expression builds text -- a column's name, not a position."""
    return any(
        isinstance(part, ast.JoinedStr)
        or (isinstance(part, ast.Constant) and isinstance(part.value, str))
        for part in ast.walk(node)
    )


def _a_recursion_without_a_primitive(loop: ast.For) -> bool:
    """Whether a loop is coupled -- states reading each other -- or floored."""
    for node in ast.walk(loop):
        if isinstance(node, ast.Call) and _called(node) in _FLOORS:
            return True
    if _names_columns_as_it_goes(loop):
        return True
    return _states_read_each_other(_assignments(loop))


def _states_read_each_other(assignments: list[tuple[str, ast.expr]]) -> bool:
    """Whether the columns a loop assigns hold two states that read each other.

    Two columns reading each other in the same period are coupled: no one
    accumulate writes that. Otherwise a column that reads one other column
    in the same period (``af.av = af.av_prev * 1.01``) is that column under a
    second name, not a second state, and is folded into it. What is coupled
    is then a cycle left between two states. A state that reads an earlier
    one but is never read back is a chain, one accumulate per state in order.
    Probability moving between states, with recovery or with rates keyed on
    the state, is a ``StateGraph``.
    """
    assigned = {column for column, _ in assignments}
    if len(assigned) < 2:  # noqa: PLR2004 -- coupling takes two
        return False
    now: dict[str, set[str]] = {column: set() for column in assigned}
    ever: dict[str, set[str]] = {column: set() for column in assigned}
    for column, value in assignments:
        now[column] |= _columns_read(value, now_only=True) & assigned
        ever[column] |= _columns_read(value) & assigned
    if _a_cycle(now):
        return True
    state = {column: column for column in assigned}

    def _state_of(column: str) -> str:
        while state[column] != column:
            column = state[column]
        return column

    folded = True
    while folded:
        folded = False
        for column in sorted(assigned):
            own = _state_of(column)
            others = {_state_of(other) for other in now[column]} - {own}
            if (
                len(others) == 1
                and {_state_of(o) for o in ever[column]} - {own} == others
            ):
                state[own] = next(iter(others))
                folded = True
    between: dict[str, set[str]] = {_state_of(column): set() for column in assigned}
    for column, read in ever.items():
        between[_state_of(column)] |= {_state_of(other) for other in read}
    return _a_cycle(between)


def _a_cycle(reads: dict[str, set[str]]) -> bool:
    """Whether two or more columns read each other, directly or through others."""
    for start, read in reads.items():
        waiting = list(read - {start})
        reached: set[str] = set()
        while waiting:
            column = waiting.pop()
            if column == start:
                return True
            if column in reached:
                continue
            reached.add(column)
            waiting.extend(reads.get(column, set()))
    return False


def _names_columns_as_it_goes(loop: ast.For) -> bool:
    """Whether a loop assigns and reads columns by names built at run time.

    Then which column reads which cannot be told from the source, and a
    multi-state sweep looks just like one column's recursion: the loop is
    not called one, since precision comes before recall.
    """
    names = _names_walked(loop)
    writes = False
    reads = False
    for node in ast.walk(loop):
        if isinstance(node, ast.Assign) and any(
            _built_key(target, names) for target in node.targets
        ):
            writes = True
        elif isinstance(node, ast.Call) and _called(node) == "setattr":
            writes = writes or (
                len(node.args) == 3  # noqa: PLR2004 -- setattr(obj, name, value)
                and not isinstance(node.args[1], ast.Constant)
            )
        if _built_key(node, names) and not _assigned_to(node, loop):
            reads = True
        elif isinstance(node, ast.Call) and _called(node) in {"col", "getattr"}:
            named = node.args[0 if _called(node) == "col" else 1 : 2]
            reads = reads or any(not isinstance(arg, ast.Constant) for arg in named)
    return writes and reads


def _names_walked(loop: ast.For) -> frozenset[str]:
    """Return the names an inner loop binds to each item of a list it walks.

    ``for name in STATES`` and ``[af[other] for other in STATES]`` bind a
    column's name, not a position: a ``range`` counts, ``iter_rows`` and
    ``to_list`` walk data, and ``enumerate`` binds its count first.
    """
    bound: set[str] = set()
    for node in ast.walk(loop):
        if node is loop or not isinstance(node, (ast.For, ast.comprehension)):
            continue
        target: ast.expr = node.target
        if isinstance(node.iter, ast.Call):
            called = _called(node.iter)
            if called == "range" or called in _OVER_DATA:
                continue
            if called == "enumerate" and isinstance(target, ast.Tuple):
                target = ast.Tuple(elts=target.elts[1:])
        bound.update(part.id for part in ast.walk(target) if isinstance(part, ast.Name))
    return frozenset(bound)


def _built_key(node: ast.AST, names: frozenset[str] = frozenset()) -> bool:
    """Whether a subscript names a frame's column by a key built at run time.

    A key that builds text (``af[f"p{s}"]``), or a name an inner loop takes
    from a list of names (``af[name]``).
    """
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and not isinstance(node.slice, ast.Constant)
        and (
            _holds_text(node.slice)
            or (isinstance(node.slice, ast.Name) and node.slice.id in names)
        )
    )


def _assigned_to(node: ast.AST, loop: ast.For) -> bool:
    """Whether ``node`` is the target of an assignment inside ``loop``."""
    return any(
        isinstance(statement, ast.Assign) and node in statement.targets
        for statement in ast.walk(loop)
    )


def _columns_assigned(loop: ast.For) -> set[str]:
    """Return the names of the frame columns a loop's body assigns."""
    return {column for column, _ in _assignments(loop)}


def _assignments(loop: ast.For) -> list[tuple[str, ast.expr]]:
    """Return each column a loop's body assigns, with the expression it is given.

    ``frame.X = ...``, ``frame["X"] = ...`` and ``setattr(frame, "X", ...)``,
    on whatever name the frame has.
    """
    found: list[tuple[str, ast.expr]] = []
    for node in ast.walk(loop):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                column = _column_named(target)
                if column is not None:
                    found.append((column, node.value))
        elif (
            isinstance(node, ast.Call)
            and _called(node) == "setattr"
            and len(node.args) == 3  # noqa: PLR2004 -- setattr(obj, name, value)
            and isinstance(node.args[1], ast.Constant)
            and isinstance(node.args[1].value, str)
        ):
            found.append((node.args[1].value, node.args[2]))
    return found


def _column_named(target: ast.expr) -> str | None:
    """Return the column an assignment's target names, if it names one."""
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        return target.attr
    if (
        isinstance(target, ast.Subscript)
        and isinstance(target.value, ast.Name)
        and isinstance(target.slice, ast.Constant)
        and isinstance(target.slice.value, str)
    ):
        return target.slice.value
    return None


def _columns_read(value: ast.expr, *, now_only: bool = False) -> set[str]:
    """Return the frame columns an expression reads: by attribute, key or ``col``.

    With ``now_only``, only those it reads in the same period: a read inside
    a projection shift (``af.av.projection.previous_period()``) is left out.
    """
    read: set[str] = set()
    waiting: list[ast.AST] = [value]
    while waiting:
        node = waiting.pop()
        if now_only and isinstance(node, ast.Call) and _called(node) in _PERIOD_SHIFTS:
            continue
        waiting.extend(ast.iter_child_nodes(node))
        column = _column_named(node) if isinstance(node, ast.expr) else None
        if column is not None:
            read.add(column)
        if (
            isinstance(node, ast.Call)
            and _called(node) == "col"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            read.add(node.args[0].value)
    return read


def _opaque(node: ast.Call, name: str) -> IdiomFinding:
    """Return the I1 finding for an opaque call."""
    return IdiomFinding(
        "I1",
        name,
        node.lineno,
        f"a step the engine cannot see into: {_called(node)} hands values to "
        "Python, so the calculation record cannot say what made these numbers -- "
        "write it as column expressions; if it steps several states together as "
        "one recursion, gaspatchio has no coupled-recursion primitive for it yet, "
        "and the record stays blind here until it has",
    )


def _loop(node: ast.For, name: str) -> IdiomFinding:
    """Return the I2 finding for a loop over data."""
    return IdiomFinding(
        "I2",
        name,
        node.lineno,
        "a loop over data, where a column expression belongs: a recursion of one "
        "column is projection.accumulate, a chain of states that never read back "
        "is one accumulate per state in order, probability moving between states "
        "with recovery or rates keyed on the state is a StateGraph, a sum over "
        "periods is a cumulative "
        "sum, and a row at a time is a column of all of them at once. The one "
        "exception is a sweep matching a source's unstable step (a multiplier past "
        "-1) in the sheet's own order, which accumulate's order cannot reproduce",
    )
