# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""What every ``gspio`` command promises its caller, stated once.

A pipeline step branches on a command's exit status, an agent parses its
``--json``, and a person reads its help. Each command used to say these in its
own words: four spellings of the file it writes, a ``-j`` that meant JSON on
one command and a jurisdiction on another, and a 1 that meant "the model
raised" here and "nothing to compare" there. This module is the one place the
statuses, the ``--json`` and ``-o`` options and the help's account of them
are written; ``tests/test_cli_contract.py`` walks every command and holds it
to them.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from enum import IntEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Final, NoReturn, TextIO

import typer
from rich.markup import escape
from typer.core import TyperGroup

from ._output_target import no_place_for_a_file
from ._shown import stderr_consoles, terminal_console

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from rich.console import Console

    # The click typer carries inside it: the type its Group's own make_context and
    # invoke take and return, which a typer.Context only narrows.
    from typer._click.core import Context as ClickContext


class Status(IntEnum):
    """What a command's exit status says, the same on every command."""

    ANSWERED = 0
    FINDING = 1
    NO_ANSWER = 2
    NOTHING_SELECTED = 3
    UNDECIDED = 4


# The sentence the help states for each status. A status a command can return
# is listed in its help with this sentence, so a caller reads one meaning
# whichever command it called.
_MEANS: Final[dict[Status, str]] = {
    Status.ANSWERED: "answered, nothing to report",
    Status.FINDING: (
        "answered with a finding: the model raised, the file is refused, "
        "something moved, or a check disagrees"
    ),
    Status.NO_ANSWER: (
        "no answer: a usage error, an input that could not be read, nowhere "
        "to write, or something missing it needs"
    ),
    Status.NOTHING_SELECTED: "the policies asked for name nothing in the book",
    Status.UNDECIDED: "undecided: what is in hand cannot answer the question",
}


def exits(*statuses: Status) -> str:
    """Return the help epilog listing the statuses a command can return.

    ``ANSWERED`` and ``NO_ANSWER`` are always listed: every command can
    answer, and every command can be given a usage error.
    """
    told = sorted({Status.ANSWERED, Status.NO_ANSWER, *statuses})
    lines = [f"{int(status)} {_MEANS[status]}" for status in told]
    return "Exit status: " + "; ".join(lines) + "."


JsonOutput = Annotated[
    bool,
    typer.Option(
        "--json",
        "-j",
        help="Print what the text says as one JSON document on stdout",
        rich_help_panel="Output Options",
    ),
]


def an_output_option(what: str) -> typer.models.OptionInfo:
    """Return the ``-o/--output`` option, its help naming ``what`` it writes."""
    option: typer.models.OptionInfo = typer.Option(
        "--output",
        "-o",
        help=what,
        rich_help_panel="Output Options",
    )
    return option


def report_output_option() -> typer.models.OptionInfo:
    """Return ``-o/--output`` for a command whose product is a report."""
    return an_output_option("Also store the report --json prints in this file")


ReportOutput = Annotated["Path | None", report_output_option()]


def say_json(payload: Mapping[str, object]) -> None:
    """Print ``payload`` as the one JSON document on stdout."""
    sys.stdout.write(json.dumps(payload, indent=2, default=str) + "\n")
    sys.stdout.flush()


# The document the command running now answers with under --json; None where
# it was not asked for. A context variable rather than a parameter, so that
# the helpers a command calls state their part of the answer where they
# reach it, without every signature between them carrying it.
_ANSWER: ContextVar[dict[str, object] | None] = ContextVar("_ANSWER", default=None)


def answer(**fields: object) -> None:
    """State ``fields`` on the JSON document the command answers with, if any."""
    current = _ANSWER.get()
    if current is not None:
        current.update(fields)


def answering_in_json() -> bool:
    """Return whether the command running now answers with one JSON document."""
    return _ANSWER.get() is not None


@contextmanager
def answering(*, json_output: bool, consoles: Sequence[Console] = ()) -> Iterator[None]:
    """Answer with one JSON document on stdout under ``--json``, and nothing else.

    Without ``--json`` this does nothing. With it, everything the command
    would have printed on stdout -- the consoles' lines, a model's own
    ``print``, a table -- is held back, and on the way out the one document
    is printed: the fields the command stated through :func:`answer`, and
    ``said``, the lines a person would have read. stderr is untouched, so
    every notice and refusal reaches it as before.

    Whatever ends the command, the document is printed. Where it ends with a
    non-zero status -- a refusal by its exit status, a usage error, a model
    that raised, a traceback -- the document also states ``status`` and
    ``error``, the sentences said on stderr (:data:`ERROR_KEY`), beside the
    fields the command had reached, so a caller never reads a refusal as an
    answer.

    ``consoles`` stop wrapping while their lines are held, so a sentence is
    one line of ``said`` whatever the terminal's width.
    """
    if not json_output:
        yield
        return
    fields: dict[str, object] = {}
    held = io.StringIO()
    wrapping = [(console, console.soft_wrap) for console in consoles]
    for console, _ in wrapping:
        console.soft_wrap = True
    token = _ANSWER.set(fields)
    try:
        with _teeing_stderr() as told, contextlib.redirect_stdout(held):
            try:
                yield
            except BaseException as failure:  # noqa: BLE001 -- re-raised below, once said
                status = exit_status_of(failure)
                error = what_was_said(told.getvalue(), failure) if status else None
                ended: BaseException | None = failure
            else:
                status, error, ended = 0, None, None
        _say_the_answer(fields, held, status=status, error=error)
        if ended is not None:
            raise ended
    finally:
        _ANSWER.reset(token)
        for console, soft_wrap in wrapping:
            console.soft_wrap = soft_wrap


def _say_the_answer(
    fields: dict[str, object],
    held: io.StringIO,
    *,
    status: int = 0,
    error: list[str] | None = None,
) -> None:
    """Print the fields and the lines held back as the one document."""
    said = [line.rstrip() for line in held.getvalue().splitlines() if line.strip()]
    document: dict[str, object] = {**fields, "said": said}
    if status:
        document |= {"status": status, ERROR_KEY: error or []}
    say_json(document)


# --- one document whatever happens ------------------------------------------

# The key a document answering with a non-zero status lists, beside
# ``status``, the sentences the command said on stderr under: a refusal, a
# model's failure, a usage error. One key on every command, so a caller reads
# why from one place whichever command it called.
ERROR_KEY: Final = "error"

# Rich styling, which a console writes where the terminal takes colour.
_STYLING: Final = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def exit_status_of(failure: BaseException | None) -> int:
    """Return the exit status ``failure`` ends the command with; 0 for none.

    A usage error and an exit carry their own; a ``SystemExit`` its code;
    an interrupt 130, as a shell counts it; anything else -- a traceback --
    exits 1, as Python does.
    """
    if failure is None:
        return 0
    if isinstance(failure, SystemExit):
        code = failure.code
        if code is None:
            return 0
        return code if isinstance(code, int) else 1
    if isinstance(failure, KeyboardInterrupt):
        return 130
    code = getattr(failure, "exit_code", None)
    return code if isinstance(code, int) else 1


def what_was_said(told: str, failure: BaseException | None) -> list[str]:
    """Return the sentences said on stderr, with the failure's own where it has one.

    A usage error is printed after the command has ended, and a traceback
    after that, so neither is in ``told``: the one is its message, the other
    its type and message.
    """
    lines = [
        line.rstrip() for line in _STYLING.sub("", told).splitlines() if line.strip()
    ]
    if failure is None or isinstance(failure, SystemExit):
        return lines
    message = getattr(failure, "format_message", None)
    if callable(message):
        lines.append(str(message()))
    elif not hasattr(failure, "exit_code"):
        lines.append(f"{type(failure).__name__}: {failure}".rstrip(": "))
    return lines


# How wide a stderr console draws while its sentences are being kept: wide
# enough that no sentence a command says is wrapped across lines, so each is
# one entry of ``error``. A console wraps a long path by folding it mid-word,
# and a sentence put back together from its wrapped lines would carry a space
# inside the path.
_UNWRAPPED: Final = 10_000

# The spaces a padded renderable fills its line out to that width with, before
# any styling that closes the line: nobody reads them, on stderr or in the
# document.
_PADDING: Final = re.compile(r" +((?:\x1b\[[0-9;]*m)*)$", re.MULTILINE)


class _Tee(io.TextIOBase):
    """A stream that writes to stderr and keeps a copy of what it wrote."""

    def __init__(self, stream: TextIO, copy: io.StringIO) -> None:
        self._stream = stream
        self._copy = copy

    def write(self, text: str) -> int:
        """Write ``text`` to stderr, less line padding, and keep a copy."""
        text = _PADDING.sub(r"\1", text)
        self._copy.write(text)
        return self._stream.write(text)

    def flush(self) -> None:
        """Flush stderr."""
        self._stream.flush()

    def isatty(self) -> bool:
        """Return whether stderr is a terminal, so styling reaches it as before."""
        return self._stream.isatty()

    def fileno(self) -> int:
        """Return stderr's descriptor."""
        return self._stream.fileno()

    @property
    def encoding(self) -> str:  # type: ignore[override]
        """Return stderr's encoding."""
        return getattr(self._stream, "encoding", "utf-8")


@contextmanager
def _teeing_stderr() -> Iterator[io.StringIO]:
    """Keep a copy of what is said on stderr, every console's sentence on one line."""
    copy = io.StringIO()
    stream = sys.stderr
    consoles = [(console, console._width) for console in stderr_consoles()]  # noqa: SLF001 -- restored as it was, unset included
    for console, _ in consoles:
        console.width = _UNWRAPPED
    sys.stderr = _Tee(stream, copy)
    try:
        yield copy
    finally:
        sys.stderr = stream
        for console, width in consoles:
            console._width = width  # noqa: SLF001 -- see above


def asks_for_json(args: Sequence[str]) -> bool:
    """Return whether a command line asks for ``--json``, before any of it is parsed.

    Read off the raw arguments, so that a line Click refuses before the
    command body runs still answers in a document. ``--help`` prints help.
    """
    told: list[str] = []
    for arg in args:
        if arg == "--":
            break
        told.append(arg)
    return "--help" not in told and ("--json" in told or "-j" in told)


def _settle(out: str, status: int, error: list[str]) -> None:
    """Write what the command printed as one document, stating a non-zero status."""
    try:
        document: object = json.loads(out) if out.strip() else None
    except ValueError:
        document = _NOT_JSON
    if status == 0:
        if document is None:
            say_json({"said": []})
        elif document is _NOT_JSON:
            say_json({"said": _lines(out)})
        else:
            sys.stdout.write(out)
            sys.stdout.flush()
        return
    if isinstance(document, dict):
        if "status" in document:
            sys.stdout.write(out)
            sys.stdout.flush()
            return
        say_json({**document, "status": status, ERROR_KEY: error})
        return
    stated: dict[str, object] = {"status": status, ERROR_KEY: error}
    if document is not None:
        stated["said"] = _lines(out)
    say_json(stated)


_NOT_JSON: Final = object()


def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


_ASKED_FOR_JSON: Final = "gaspatchio.answers_in_json"


class OneDocumentGroup(TyperGroup):
    """The ``gspio`` group: under ``--json``, one document on stdout whatever happens.

    It sees the whole of every subcommand's parse and run, so a usage error
    Click raises before a command body starts, a refusal by exit status, a
    traceback, and a command that answers without :func:`answering` all
    leave one JSON document on stdout. Where the command printed its own,
    that document is kept, with ``status`` and ``error`` added on a non-zero
    status; where it printed none, one is written stating them. Without
    ``--json`` it does nothing.
    """

    def make_context(
        self,
        info_name: str | None,
        args: list[str],
        parent: ClickContext | None = None,
        **extra: Any,  # noqa: ANN401 -- Click's own keyword arguments
    ) -> ClickContext:
        """Parse the root's own options, answering in one document if that fails."""
        asked = asks_for_json(args)
        try:
            ctx = super().make_context(info_name, args, parent=parent, **extra)
        except BaseException as failure:
            status = exit_status_of(failure)
            if asked and status:
                _settle("", status, what_was_said("", failure))
            raise
        ctx.meta[_ASKED_FOR_JSON] = asked
        return ctx

    def invoke(self, ctx: ClickContext) -> Any:  # noqa: ANN401 -- Click's own result
        """Run the subcommand, its stdout settled into one document under ``--json``."""
        if not ctx.meta.get(_ASKED_FOR_JSON):
            return super().invoke(ctx)
        held = io.StringIO()
        with _teeing_stderr() as told:
            try:
                with contextlib.redirect_stdout(held):
                    result = super().invoke(ctx)
            except BaseException as failure:
                status = exit_status_of(failure)
                _settle(
                    held.getvalue(), status, what_was_said(told.getvalue(), failure)
                )
                raise
        _settle(held.getvalue(), 0, [])
        return result


# Refusals go to stderr, so stdout carries the command's own document alone.
_err_console = terminal_console(stderr=True)


def refuse_an_output_with_no_place(output: Path | None) -> None:
    """Refuse ``-o`` naming a path no file can be written at, before any work.

    A directory that does not exist, a directory that is a file, or a path
    that is itself a directory: no command creates a directory for its
    output, so each is a usage error, status 2, named by the flag.
    """
    if output is None:
        return
    why = no_place_for_a_file("--output", output)
    if why is not None:
        _err_console.print(f"[red]{escape(why)}[/red]")
        raise typer.Exit(Status.NO_ANSWER)


def refuse_one_file_named_twice(
    outputs: Sequence[tuple[str, Path | None]],
    inputs: Sequence[tuple[str, Path | str | None]] = (),
) -> None:
    """Refuse, before any work, two outputs on one file, or an output over an input.

    ``audit export -o d.json --xlsx d.json`` wrote the audit file and then
    the workbook over it, and exited 0; ``audit sheet a.json -o a.json``
    wrote a workbook over the audit file it read. One file cannot hold two
    things, and a command that writes over what it reads destroys its own
    evidence, so either is a usage error, status 2, in one sentence naming
    both flags.

    Args:
        outputs: Each file the command would write, by the flag that named it.
        inputs: Each file it reads, by the argument or flag that named it. A
            ``git:REV:path`` operand is a committed file, not one on disk,
            and is passed over.

    """
    from ._git_operand import is_git_operand  # noqa: PLC0415 -- one check, on one path

    def where(path: Path | str) -> Path:
        return Path(path).expanduser().resolve()

    written: list[tuple[str, Path, Path]] = [
        (flag, Path(path), where(path)) for flag, path in outputs if path is not None
    ]
    for at, (flag, path, place) in enumerate(written):
        for other, _, elsewhere in written[:at]:
            if place == elsewhere:
                _refuse_by_name(
                    f"{other} and {flag} both name {path.name}: one file cannot "
                    "hold both, so nothing was written. Give each its own file."
                )
        for named, read in inputs:
            if read is None or (isinstance(read, str) and is_git_operand(read)):
                continue
            if where(read) == place:
                _refuse_by_name(
                    f"{flag} names {path.name}, which is {named}, the file this "
                    "command reads: writing it would replace its own input, so "
                    "nothing was written. Name another file."
                )


def _refuse_by_name(why: str) -> NoReturn:
    """Say ``why`` on stderr and exit with no answer."""
    _err_console.print(f"[red]{escape(why)}[/red]")
    raise typer.Exit(Status.NO_ANSWER)


def store_report(report: Mapping[str, object] | str, output: Path | None) -> None:
    """Store what ``--json`` prints at ``-o``, where one was told.

    ``report`` is the document, or its JSON text where the command already
    holds it as text. A path that will not take the file costs the storing,
    said on stderr with status 2.
    """
    if output is None:
        return
    refuse_an_output_with_no_place(output)
    text = (
        report if isinstance(report, str) else json.dumps(report, indent=2, default=str)
    )
    try:
        output.write_text(text + "\n", encoding="utf-8")
    except OSError as error:
        _err_console.print(
            f"[red]The report was reached but not stored at {escape(str(output))}:"
            f"[/red] {escape(str(error))}"
        )
        raise typer.Exit(Status.NO_ANSWER) from None
