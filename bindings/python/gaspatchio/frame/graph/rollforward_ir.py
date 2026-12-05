# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The compiled state machine itself, projected into the op-tree's terms.

A compiled rollforward is one node in the artifact: its identity, the columns
and running states it reads, the states it declares, and every line that read
it. That is what a reviewer needs in order to *follow* the model. What it
does not say on its own is the machine -- which operation is applied to which
balance, in what order, on what rate, under what rounding.

That is the one calculation in an actuarial model a reader most wants in front
of them. The framework escalates from a closed form to a state machine exactly
when a within-period charge depends on the running balance, so the escalation
is never incidental: a cost of insurance struck on the net amount at risk, a
credited rate held between a floor and a cap, a benefit base ratcheting to a
fund's high-water mark. It is also the one part of a model a second
implementation cannot execute from the node's identity alone -- a fingerprint
is an identity rather than a recipe. So the node carries the recipe too, as
its ``rollforward`` member, in every profile (*No vendor lock-in, by
construction*; *Audit by default, not by request*).

**The body is the machine's identity, not a reading beside it (spec 12.1).** The
compiled fingerprint is the section 12.3 recipe-grammar hash of this body
exactly as published, less its ``schedule`` member
(:func:`gaspatchio.rollforward._canonical.compiled_identity`), so a reader
holding the node recomputes the identity of the machine it is about to run
and refuses a body that does not hash to it. That is why the body rides on
the node in the ``audit`` profile as well as the ``executable`` one: an audit
file that carries an identity it cannot recompute asks its reader to take
the machine on trust. Every field the machine runs on has a place here: the
states and their opening values, the operations in declared order with their
operands and their configuration, the stopping conditions, the batch axes,
and the engine binding that says whether the machine is portable or reaches
into one engine. The schedule the machine runs on is here too, by its own
``source_sha()``, and is the one member the identity leaves out: a reader
re-running the machine needs its period count, and the node's own call names
the same schedule beside the fingerprint (spec 16).

One consequence of that split is worth stating for the reader recovering which
operand is which: an optional expression the operation *was* given travels as
an operand, in the order the operation's own fields declare it, and one it was
not given leaves only its ``settings`` key holding null -- so the field order
that matches an operand to the parameter it fills is the schema's to publish,
not this payload's.

A compilation this process cannot reach leaves its node without the member
rather than with an empty body. The graph still carries its node, its
identity, and everything the record said it reads; what is missing is the
compiled artefact, and the member is nothing but a reading of that.

Being a reading rather than a third representation is what places this file
against the other two modules named for an intermediate representation, which
``spec/graph-artifact/README.md`` separates under "Three modules named for an
intermediate representation": what it answers is what the artifact says about
a compiled machine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from gaspatchio._canonical import short_fingerprint
from gaspatchio._semantic.ir import Call

from .graph_models import (
    ROLLFORWARD_FINGERPRINT_ATTR,
    ROLLFORWARD_NAMESPACE,
    ROLLFORWARD_SCHEDULE_ATTR,
    NodeType,
)
from .op_json import op_node_to_json

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from gaspatchio.rollforward._data import CompiledData
    from gaspatchio.rollforward._ir import IR

    from .graph_builder import CalcGraph
    from .graph_models import GraphNode

__all__ = [
    "compilation_disagreements",
    "compilations_in",
    "machine_body",
    "rollforward_body_for",
    "schedule_disagreements",
]

# What the node's own movement summary restates of each increment the body
# applies, and so what the two are held to agree on.
_SUMMARY_FIELDS: Final[tuple[str, ...]] = (
    "label",
    "operation",
    "target",
    "reads_running_balance",
)


def machine_body(ir: IR) -> dict[str, Any]:
    """Return the compilation body a machine's node publishes as ``rollforward``.

    The one place the body is built: the producer hashes it, less its
    ``schedule``, for the compiled fingerprint, and writes it onto the node
    that fingerprint names, so the two can never come apart.

    Args:
        ir: The machine's IR.

    Returns:
        The body, plain JSON.

    """
    from gaspatchio.rollforward._engine_binding import (  # noqa: PLC0415 — cycle
        derive_engine_binding,
    )

    return {
        "points": list(ir.points),
        "states": _states(ir),
        "increments": _increments(ir),
        "track_increments": ir.track_increments,
        # A set of states, so written in one order: two machines naming the
        # same states in two orders are one machine and one identity.
        "lapse_when_all_non_positive": sorted(ir.lapse_when_all_non_positive),
        "contract_boundary": _contract_boundary(ir),
        "engine_binding": derive_engine_binding(ir),
        "batch_axes": list(ir.batch_axes),
        "schedule": ir.schedule.source_sha(),
    }


def rollforward_body_for(graph: CalcGraph, node: GraphNode) -> dict[str, Any] | None:
    """Return the machine one compilation's node carries, or None.

    The body :func:`machine_body` builds, for the compilation ``node`` stands
    for, and for nothing else: one node, one machine, in every profile.

    Args:
        graph: The folded calculation graph.
        node: Any node of it.

    Returns:
        The body, or None on a node that is not a compiled rollforward and on
        one whose compiled artefact this process cannot reach. None is not an
        empty machine: it is nothing to say, and the node carries no member
        rather than one claiming a state machine that does nothing.

    """
    from gaspatchio.frame.lowering.artefacts import (  # noqa: PLC0415 — import cycle
        rollforward_for,
    )

    if node.kind is not NodeType.ROLLFORWARD:
        return None
    fingerprint, schedule = _run_of(graph, node.id)
    try:
        compiled = rollforward_for(fingerprint, schedule)
    except KeyError:
        _out_of_reach(fingerprint)
        return None
    return machine_body(compiled.ir)


def compilations_in(graph: CalcGraph) -> list[tuple[str, str, CompiledData]]:
    """Return each compilation the graph holds, in the order it minted them.

    One entry per compilation: the id of the node standing for it, the
    identity that node carries, and the compiled artefact behind it. The
    node id travels with the other two rather than being rebuilt by a
    caller: a compilation is identified by its fingerprint, and its id is
    the one thing about it that is positional within an artifact (section
    8.1), so two callers spelling it two ways is a disagreement waiting to
    be found.

    A node whose compiled artefact this process cannot reach is passed over
    with a line in the log rather than a refusal. The alternative is losing
    every other compilation in the model because one was compiled somewhere
    else.
    """
    # The lowering package imports the op-tree, so a module-scope import
    # here would close a cycle.
    from gaspatchio.frame.lowering.artefacts import (  # noqa: PLC0415 — import cycle
        rollforward_for,
    )

    found: list[tuple[str, str, CompiledData]] = []
    for node in graph.nodes.values():
        if node.kind is not NodeType.ROLLFORWARD:
            continue
        fingerprint, schedule = _run_of(graph, node.id)
        try:
            found.append((node.id, fingerprint, rollforward_for(fingerprint, schedule)))
        except KeyError:
            _out_of_reach(fingerprint)
    return found


def _out_of_reach(fingerprint: str) -> None:
    """Log a compilation whose compiled artefact this process does not hold."""
    logger.debug(
        f"No compiled rollforward is registered for {fingerprint!r} in "
        "this process, so the artifact carries that compilation's node "
        "and identity and says nothing about the machine behind it."
    )


def _run_of(graph: CalcGraph, node_id: str) -> tuple[str, str]:
    """Return the identity a compilation's node carries, and its schedule's.

    Both off the node's own tree: the machine's fingerprint, which is what
    identifies the compilation, and the schedule it runs on, which is what
    tells two runs of one machine apart in this process.
    """
    tree = graph.op_trees.get(node_id)
    if isinstance(tree, Call):
        attrs = dict(tree.attrs)
        fingerprint = attrs.get(ROLLFORWARD_FINGERPRINT_ATTR)
        schedule = attrs.get(ROLLFORWARD_SCHEDULE_ATTR)
        if isinstance(fingerprint, str) and isinstance(schedule, str):
            return fingerprint, schedule
    msg = (
        f"The node {node_id!r} gives a compiled rollforward's account of "
        f"itself, but its operation tree is {tree!r} rather than the one "
        f"call carrying a {ROLLFORWARD_FINGERPRINT_ATTR!r} and a "
        f"{ROLLFORWARD_SCHEDULE_ATTR!r}. A compilation is identified by the "
        "first and run on the second, so there is no other way to reach the "
        "machine behind this node."
    )
    raise ValueError(msg)


def _states(ir: IR) -> list[dict[str, Any]]:
    """Return each declared state and the opening value it starts from."""
    # The lowering package imports the op-tree; see ``compilations_in``.
    from gaspatchio.frame.lowering.rules.rollforward import (  # noqa: PLC0415 — cycle
        classify_operand_expression,
    )

    state_names = {state.name for state in ir.states}
    point_names = set(ir.points)
    return [
        {
            "name": state.name,
            "init": op_node_to_json(
                classify_operand_expression(state.init, state_names, point_names)
            ),
        }
        for state in ir.states
    ]


def _increments(ir: IR) -> list[dict[str, Any]]:
    """Return every operation the machine applies, in the order it applies them.

    ``reads_running_balance`` is the framework's own escalation criterion,
    read off the operation rather than guessed: it says whether this
    operation's amount depends on the balance it is changing, which is the
    question that decides whether a rollforward was the right tool at all.
    """
    from gaspatchio.frame.lowering.rules.rollforward import (  # noqa: PLC0415 — cycle
        increments_of,
    )

    return [
        {
            "label": increment.label,
            "operation": increment.operation,
            "target": increment.target.name,
            "reads_running_balance": increment.reads_running_balance,
            "operands": [op_node_to_json(node) for node in increment.operands],
            "settings": dict(increment.settings),
        }
        for increment in increments_of(ir)
    ]


def _contract_boundary(ir: IR) -> dict[str, Any] | None:
    """Return the test that stops the machine, or None where none was set."""
    from gaspatchio.frame.lowering.rules.rollforward import (  # noqa: PLC0415 — cycle
        classify_operand_expression,
    )

    if ir.contract_boundary is None:
        return None
    return op_node_to_json(
        classify_operand_expression(
            ir.contract_boundary,
            {state.name for state in ir.states},
            set(ir.points),
        )
    )


def compilation_disagreements(
    node: Mapping[str, Any], body: Mapping[str, Any]
) -> list[tuple[str, str]]:
    """Return where a node's machine is not the one its identity names.

    Two readings, both from the file alone and in either profile (spec 12.1).
    **The identity**: the compiled fingerprint is the section 12.3
    recipe-grammar hash of the body as published, less its ``schedule``, and
    the node states that identity twice -- the twelve hexadecimal digits of
    its id always, and the ``fingerprint`` of its call wherever it carries
    one. A body that does not hash to what the node states is a machine
    nobody compiled under that name: a floor, an opening value, an operation
    or a rounding edited after export. **The summary**: the node's
    ``increments`` restate, in order, each operation's label, kind, target
    and whether it reads the running balance, and the body applies them; a
    summary that says one thing while the body runs another tells a reader a
    movement that is not the one computed.

    ``audit validate --deep`` reports each as an error, and so refuses the run: the
    execution reading behind ``audit run`` validates deeply before it
    inspects anything.

    Args:
        node: The compilation's node, as the document holds it.
        body: The machine the node carries as its ``rollforward`` member.

    Returns:
        ``(where, message)`` pairs, ``where`` relative to the body; empty
        where the body is the machine its identity names.

    """
    from gaspatchio.rollforward._canonical import (  # noqa: PLC0415 — import cycle
        compiled_identity,
    )

    node_id = str(node.get("id"))
    found: list[tuple[str, str]] = []
    try:
        taken = compiled_identity(body)
    except (TypeError, ValueError) as error:
        message = (
            f"The machine on {node_id!r} holds a value the recipe grammar "
            f"cannot write ({error}), so its identity cannot be taken again "
            "and the machine cannot be checked against the name it runs "
            "under. Export the model again."
        )
        found.append(("", message))
    else:
        stated = _stated_against(node, taken)
        if stated:
            message = (
                f"The machine on {node_id!r} hashes to {taken!r}, and the "
                f"node states {' and '.join(stated)}: the machine this file "
                "would run is not the one its identity names, which every "
                f"digest of {node_id!r} and every line reading it is taken "
                "over. The body was edited after export, or written by a "
                "producer whose compiler disagrees with section 12.1. Export "
                "the model again from its source rather than running this "
                "body."
            )
            found.append(("", message))
    found.extend(_summary_disagreements(node, body))
    return found


def schedule_disagreements(
    node: Mapping[str, Any],
    body: Mapping[str, Any],
    entries: Sequence[Mapping[str, Any]],
) -> list[tuple[str, str]]:
    """Return where a machine's ``schedule`` is not the one its node names.

    The body's ninth member stands outside the compiled identity (spec 12.1):
    the schedule is data the machine runs over, so moving it and resealing
    keeps every digest. What says which schedule the machine runs on is the
    node itself -- the schedule entry its ``reads_assumptions`` names, in
    either profile, and the ``schedule`` attribute of its call wherever it
    carries one -- so the member is held to those, by the same rule the
    execution reading resolves a schedule by: the digest exactly as written.
    A machine run on another schedule has another period count, and every
    line reading it would be valued over periods the model was not.

    Args:
        node: The compilation's node, as the document holds it.
        body: The machine the node carries as its ``rollforward`` member.
        entries: The document's ``assumptions`` entries.

    A node with no call -- every ``audit`` file -- has the one entry as its
    only anchor, so it must name exactly one: naming none, or several, is
    refused too, since the producer always names the one.

    Returns:
        One ``("/schedule", message)`` pair where the member disagrees with
        any schedule the node names, or where a node with no call names no
        one schedule entry; empty where it agrees, or where the member is not
        a digest.

    """
    ran = body.get(ROLLFORWARD_SCHEDULE_ATTR)
    if not isinstance(ran, str):
        return []
    reads = node.get("reads_assumptions") or ()
    entries_named = [
        entry
        for entry in entries
        if entry.get("kind") == "schedule" and entry.get("name") in reads
    ]
    tree = node.get("expr")
    attrs = tree.get("attrs") if isinstance(tree, dict) else None
    called = attrs.get(ROLLFORWARD_SCHEDULE_ATTR) if isinstance(attrs, dict) else None
    if not isinstance(called, str) and len(entries_named) != 1:
        return [
            (
                f"/{ROLLFORWARD_SCHEDULE_ATTR}",
                _no_one_schedule(node, ran, entries_named),
            )
        ]
    named = [
        (
            (
                f"its reads_assumptions names the entry {entry['name']!r} "
                f"({entry.get('fingerprint')})"
            ),
            entry.get("fingerprint"),
        )
        for entry in entries_named
    ]
    if isinstance(called, str):
        named.append(
            (
                f"its call's {ROLLFORWARD_SCHEDULE_ATTR!r} attribute states {called}",
                called,
            )
        )
    against = [said for said, stated in named if stated != ran]
    if not against:
        return []
    message = (
        f"The machine on {node.get('id')!r} runs on the schedule {ran!r} -- "
        f"its {ROLLFORWARD_SCHEDULE_ATTR!r} member -- and the node says "
        f"otherwise: {' and '.join(against)}. The member stands outside the "
        "machine's identity, so no digest in the file moves when it is "
        "edited, and a machine run on another schedule has another period "
        "count: every line reading it would be valued over periods the model "
        "was not. Export the node and its machine from one compilation -- the "
        "model again from its source -- rather than running this body."
    )
    return [(f"/{ROLLFORWARD_SCHEDULE_ATTR}", message)]


def _no_one_schedule(
    node: Mapping[str, Any], ran: str, named: Sequence[Mapping[str, Any]]
) -> str:
    """Return the refusal for a node with no call naming no one schedule entry."""
    if named:
        names = ", ".join(repr(entry.get("name")) for entry in named)
        said = f"names {len(named)} schedule entries ({names})"
    else:
        said = "names no schedule entry"
    return (
        f"The machine on {node.get('id')!r} runs on the schedule {ran!r} -- "
        f"its {ROLLFORWARD_SCHEDULE_ATTR!r} member -- and the node carries no "
        f"call and its reads_assumptions {said}, so nothing in the file says "
        "which schedule the machine runs on. The member stands outside the "
        "machine's identity, so an edit to it moves no digest; a producer "
        "names the one schedule a compilation runs on. Export the model again "
        "from its source rather than running this body."
    )


def _stated_against(node: Mapping[str, Any], taken: str) -> list[str]:
    """Return, as a sentence reads them, what a node states against ``taken``."""
    short = str(node.get("id")).removeprefix(ROLLFORWARD_NAMESPACE)
    tree = node.get("expr")
    attrs = tree.get("attrs") if isinstance(tree, dict) else None
    called = (
        attrs.get(ROLLFORWARD_FINGERPRINT_ATTR) if isinstance(attrs, dict) else None
    )
    return [
        *(
            [f"an id naming sha256:{short}…"]
            if short != short_fingerprint(taken)
            else []
        ),
        *(
            [f"a call stating {called}"]
            if called is not None and called != taken
            else []
        ),
    ]


def _summary_disagreements(
    node: Mapping[str, Any], body: Mapping[str, Any]
) -> list[tuple[str, str]]:
    """Return where the node's movement summary and the body's operations differ."""
    summary = node.get("increments")
    applied = body.get("increments")
    if not isinstance(summary, list) or not isinstance(applied, list):
        return []
    if len(summary) != len(applied):
        message = (
            f"The node {node.get('id')!r} summarises {len(summary)} "
            f"movements and its compilation applies {len(applied)}. The "
            "summary is a restatement of the machine, so the two cannot "
            "differ in a file its producer wrote; export the model again."
        )
        return [("/increments", message)]
    found: list[tuple[str, str]] = []
    for index, (said, done) in enumerate(zip(summary, applied, strict=True)):
        if not isinstance(said, dict) or not isinstance(done, dict):
            continue
        differ = [
            field for field in _SUMMARY_FIELDS if said.get(field) != done.get(field)
        ]
        if said.get("ordinal") != index + 1:
            differ.append("ordinal")
        if differ:
            stated = {field: said.get(field) for field in differ}
            ran = {
                field: (index + 1 if field == "ordinal" else done.get(field))
                for field in differ
            }
            message = (
                f"Movement {index + 1} of {node.get('id')!r} is summarised "
                f"as {stated} and its compilation applies {ran}. The "
                "summary restates the machine, so a reader of the movements "
                "would be told one thing while the machine runs another; "
                "export the model again."
            )
            found.append((f"/increments/{index}", message))
    return found
