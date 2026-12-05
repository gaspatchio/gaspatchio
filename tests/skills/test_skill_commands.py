# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Every ``gspio`` command a skill tells an agent to run is one the CLI runs.

GSP-264 renamed the commands. The old names are hidden stubs that run
nothing and exit 2, so a skill still naming one sends an agent to a command
that refuses. This reads every ``gspio ...`` invocation in ``skills/`` and the
root ``AGENTS.md`` -- fenced code, inline code, Python strings and argument
lists -- and checks it against the Typer app itself:

- the command path resolves to a visible command, never a hidden stub;
- every ``--long`` or ``-x`` option on the line is a parameter of that command.

Placeholders (``MODEL``, ``<file>``, ``...``), quoting, pipes and redirections
are tolerated, and so is a command under a ``# WRONG`` comment in a code block:
it shows a mistake on purpose. A bare prose mention ("gspio run-model prints
...") is held only to the first rule: a word naming a hidden command fails, an
English word passes.
"""

from __future__ import annotations

import ast
import re
import shlex
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import typer

from gaspatchio.cli import app

ROOT = Path(__file__).resolve().parent.parent.parent
SKILLS_DIR = ROOT / "skills"
SOURCES = (*sorted(SKILLS_DIR.rglob("*.md")), *sorted(SKILLS_DIR.rglob("*.py")))
SOURCES = (*SOURCES, ROOT / "AGENTS.md")

# Where an invocation starts: the program name, however it is reached.
_PROGRAM = re.compile(r"(?:^|(?<=[\s/`'\"(\[]))(?:gspio|gaspatchio\.cli)[ \t]+")
# A token that ends the command: a shell operator, a redirection or a comment.
_END = re.compile(r"^(?:\||\|\||&&|&|;|#.*|\d?>.*|<<?[^A-Za-z].*|\$\(.*)$")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_INLINE_CODE_WRAPPED = re.compile(r"`([^`]+)`")
_HELP = frozenset({"--help"})


@dataclass(frozen=True, slots=True)
class Invocation:
    """One ``gspio`` command as written, and whether it is prose or code."""

    where: str
    text: str
    is_code: bool


@cache
def _root() -> Any:  # noqa: ANN401 -- Click's command type is vendored and untyped
    return typer.main.get_command(app)


def _is_placeholder(token: str) -> bool:
    """Return whether ``token`` stands for something the reader fills in."""
    bare = token.strip("\"'`.,:;)(")
    return (
        not bare
        or bare in {"...", "…"}
        or bare.startswith(("<", "[", "{", "$"))
        or (bare.isupper() and bare.replace("_", "").isalpha())
        or "…" in bare
        or bare.endswith("...")
    )


def _tokens(text: str) -> list[str]:
    """Split ``text`` as a shell would, falling back to whitespace."""
    try:
        tokens = shlex.split(text, posix=True)
    except ValueError:
        tokens = text.split()
    taken = []
    for token in tokens:
        if _END.match(token):
            break
        taken.append(token)
    return taken


def _options_of(command: Any) -> set[str]:  # noqa: ANN401
    names = set(_HELP)
    for param in command.params:
        names.update(getattr(param, "opts", ()))
        names.update(getattr(param, "secondary_opts", ()))
    return {name for name in names if name.startswith("-")}


def _is_option(token: str) -> bool:
    return (
        token.startswith("-")
        and token not in {"-", "--"}
        and not re.match(r"^-\d", token)
        and bool(re.match(r"^--?[A-Za-z]", token))
    )


@dataclass(frozen=True, slots=True)
class Walked:
    """How far an invocation's words reach into the command tree."""

    command: Any  # Click's command type is vendored and untyped
    path: tuple[str, ...]
    rest: tuple[str, ...]
    problem: str | None = None


def _walk(tokens: list[str], *, is_code: bool) -> Walked | None:
    """Follow the words naming a command; ``None`` where they cannot be followed.

    A placeholder in command position (``gspio audit <question>``) cannot be
    followed, and neither can an English word after ``gspio`` in prose.
    """
    command, path, rest = _root(), ("gspio",), tuple(tokens)
    while rest and hasattr(command, "commands") and not _is_option(rest[0]):
        if _is_placeholder(rest[0]):
            return None
        word = rest[0].strip("\"'`.,:;)(")
        sub = command.commands.get(word)
        named = " ".join([*path, word])
        if sub is None:
            if not is_code:
                return None
            return Walked(command, path, rest, f"`{named}` is not a gspio command")
        if getattr(sub, "hidden", False):
            problem = f"`{named}` is a renamed command that refuses"
            return Walked(command, path, rest, problem)
        command, path, rest = sub, (*path, word), rest[1:]
    return Walked(command, path, rest)


def _problems(invocation: Invocation) -> list[str]:
    """Return what is wrong with one invocation, or nothing."""
    is_code = invocation.is_code
    tokens = _tokens(invocation.text) if is_code else invocation.text.split()
    walked = _walk(tokens, is_code=is_code)
    if walked is None:
        return []
    if walked.problem is not None:
        return [walked.problem]
    if not is_code:
        return []
    known = _options_of(walked.command)
    named = " ".join(walked.path)
    return [
        f"`{named}` has no option {token.split('=', 1)[0]}"
        for token in walked.rest
        if _is_option(token) and token.split("=", 1)[0] not in known
    ]


def _from_text(where: str, text: str, *, is_code: bool) -> list[Invocation]:
    # A backtick closes the command: a comment in a code block quoting one.
    return [
        Invocation(where, text[match.end() :].split("`", 1)[0], is_code=is_code)
        for match in _PROGRAM.finditer(text)
    ]


def _from_prose(path: Path, paragraph: list[tuple[int, str]]) -> list[Invocation]:
    """Return the invocations in one paragraph, inline code read across its lines."""
    found: list[Invocation] = []
    starts = []
    text = ""
    for number, line in paragraph:
        starts.append((len(text), number))
        text += line.strip() + " "

    def where(offset: int) -> str:
        line = next(number for start, number in reversed(starts) if start <= offset)
        return f"{path.relative_to(ROOT)}:{line}"

    for span in _INLINE_CODE_WRAPPED.finditer(text):
        found += _from_text(where(span.start()), span.group(1), is_code=True)
    prose = _INLINE_CODE_WRAPPED.sub(lambda span: " " * len(span.group(0)), text)
    for match in _PROGRAM.finditer(prose):
        found.append(
            Invocation(where(match.start()), prose[match.end() :], is_code=False)
        )
    return found


def _from_markdown(path: Path) -> list[Invocation]:
    found: list[Invocation] = []
    fenced = False
    pending = ""
    pending_at = 0
    paragraph: list[tuple[int, str]] = []
    wrong = False
    lines = path.read_text("utf-8").splitlines()
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith(("```", "~~~")):
            found += _from_prose(path, paragraph)
            paragraph = []
            fenced = not fenced
            wrong = False
            continue
        if not fenced:
            if line.strip():
                paragraph.append((number, line))
            else:
                found += _from_prose(path, paragraph)
                paragraph = []
            continue
        if line.lstrip().startswith("#"):
            wrong = "WRONG" in line  # the next commands show a mistake on purpose
        if not pending:
            pending_at = number
        joined = pending + line
        if wrong or "WRONG" in joined:
            pending = ""
            continue
        if joined.rstrip().endswith("\\"):
            pending = joined.rstrip()[:-1] + " "
            continue
        pending = ""
        where = f"{path.relative_to(ROOT)}:{pending_at}"
        found += _from_text(where, joined, is_code=True)
    found += _from_prose(path, paragraph)
    return found


def _strings_of(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else "X"
            for part in node.values
        )
    return None


def _from_python(path: Path) -> list[Invocation]:
    found: list[Invocation] = []
    tree = ast.parse(path.read_text("utf-8"))
    for node in ast.walk(tree):
        where = f"{path.relative_to(ROOT)}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            words = [_strings_of(element) for element in node.elts]
            if words[0] in {"gspio", "gaspatchio.cli"}:
                text = shlex.join(
                    word if word is not None else "X" for word in words[1:]
                )
                found.append(Invocation(where, text, is_code=True))
            continue
        text = _strings_of(node)
        if text is None:
            continue
        flat = " ".join(text.split())
        for span in _INLINE_CODE.findall(flat):
            found += _from_text(where, span, is_code=True)
        found += _from_text(where, _INLINE_CODE.sub(" ", flat), is_code=False)
    return found


def _invocations() -> list[Invocation]:
    found: list[Invocation] = []
    for path in SOURCES:
        if path.suffix == ".py":
            found += _from_python(path)
        else:
            found += _from_markdown(path)
    return list(dict.fromkeys(found))


def test_the_sources_name_gspio_commands() -> None:
    """The scan finds the commands the skills teach: an empty one proves nothing."""
    texts = [invocation.text for invocation in _invocations() if invocation.is_code]
    assert len(texts) > 50, f"only {len(texts)} gspio invocations found"
    assert any(text.startswith("run ") for text in texts)


def test_every_gspio_command_a_skill_names_runs() -> None:
    """Each command path is a visible command, and each option is one of its own."""
    failures = [
        f"{invocation.where}: {problem}  [{invocation.text.strip()[:80]}]"
        for invocation in _invocations()
        for problem in _problems(invocation)
    ]
    assert not failures, "\n".join(
        [f"{len(failures)} gspio commands a skill names would not run:", *failures]
    )


def test_a_renamed_command_is_caught() -> None:
    """The check names an old command, an old option, and passes the new spelling."""
    old = Invocation("x", "run-single-policy model.py mp.parquet 1", is_code=True)
    gone = Invocation(
        "x", "run model.py mp.parquet --output-file r.parquet", is_code=True
    )
    prose = Invocation("x", "calc-graph writes the file", is_code=False)
    new = Invocation(
        "x", "run MODEL DATA --policies 1 -o r.parquet | head -5 2>&1", is_code=True
    )
    question = Invocation("x", "audit <question> FILE --whatever", is_code=True)
    assert _problems(old)
    assert _problems(gone)
    assert _problems(prose)
    assert not _problems(new)
    assert not _problems(question)
